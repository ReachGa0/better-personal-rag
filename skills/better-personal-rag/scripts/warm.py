# SPDX-License-Identifier: AGPL-3.0-or-later
"""Manual local session. Short-lived JSON jobs in the host's private cache.
No network listener, executable inputs, supplied file paths or archival API.
"""

import os
import re
import sys
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from ledger import data, need, plain, read

CONTROL = "bpr.session"
LOCK = "bpr.session.lock"
MARK = "@bpr@"


@contextmanager
def lease(path, probe=False):
    # An OS lock is released even if Windows closes the program unexpectedly.
    f = path.open("rb" if probe else "a+b")
    try:
        f.seek(0)
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
        except PermissionError:
            yield False
        else:
            yield True
    finally:
        f.close()


def status(state):
    if not (state / LOCK).is_file():
        return "off"
    with lease(state / LOCK, probe=True) as free:
        if free:
            return "off"
    return "ready" if (state / CONTROL).is_file() else "starting_or_stopping"


def as_args(q):
    # Re-parse with the CLI's recall-only parser. Never forward global options.
    args = []
    for k, v in vars(q).items():
        if k in ("library", "home", "cmd", "words", "term") or v is None or v is False:
            continue
        flag = "--" + ("from" if k == "start" else k.replace("_", "-"))
        args.append(flag if v is True else flag + "=" + str(v))
    return args + ["--term=" + t for t in q.term] + ["--"] + q.words


def send(path, obj):
    # Publish only complete messages. All names are generated locally.
    tmp = path.with_name(uuid.uuid4().hex + ".tmp")
    try:
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(data(obj))
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def request(state, tasks, full=False):
    until = time.monotonic() + 60
    while True:
        phase = status(state)
        if phase == "off":
            return None
        if phase == "ready":
            break
        need(time.monotonic() < until, "Worker still starting or stopping. Retry shortly.")
        time.sleep(0.1)
    if not tasks:
        msg = {"index": bool(full)}
    elif isinstance(tasks[0], dict):
        msg = {"lookup": tasks[0]}
    elif isinstance(tasks[0], str):
        msg = {"readback": tasks[0]}
    else:
        msg = {"recall": [as_args(q) for q in tasks]}
    try:
        session = read(plain(state / CONTROL))["session"]
        need(re.fullmatch("[0-9a-f]{32}", session), "Session version mismatch. Restart the worker.")
        box = plain(state / ("bpr.jobs." + session), True)
        job = box / uuid.uuid4().hex
        src = job.with_suffix(".in")
        out = job.with_suffix(".out")
        try:
            send(src, msg)
            start = time.monotonic()
            while not out.is_file():
                elapsed = time.monotonic() - start
                if elapsed > 0.5:
                    need(status(state) == "ready" or out.is_file(), "Worker stopped. Retry.")
                    need(elapsed < 600, "Query timed out. Check the worker.")
                time.sleep(0.009 if elapsed < 1 else 0.06)
            response = read(plain(out))
        finally:
            src.unlink(missing_ok=True)
            out.unlink(missing_ok=True)
    except PermissionError:
        # A caller with read-only access to the cache cannot submit a job.
        # Let the ordinary one-shot path apply its own filesystem checks.
        return None
    except FileNotFoundError:
        if status(state) == "off":
            return None
        raise ValueError("Worker exiting. Retry shortly.") from None
    need("ok" in response, response.get("error", "Worker request failed."))
    return response["ok"]


def notify(**values):
    print(MARK + data(values), flush=True)


def working_set(parent):
    try:
        import psutil

        me = psutil.Process()
        group = [me]
        for p in me.parents()[:3]:
            group.append(p)
            if p.pid == parent:
                break
        if group[-1].pid != parent:
            group = [me]
        return round(sum(p.memory_info().rss for p in group) / 1048576)
    except Exception:
        return None


@contextmanager
def changes(box, closed):
    # Windows waits for directory changes without polling the vault or database.
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes as w

        k = ctypes.windll.kernel32
        find = k.FindFirstChangeNotificationW
        find.restype = w.HANDLE
        h = w.HANDLE(find(str(box), False, 1))
        if h.value and h.value != w.HANDLE(-1).value:

            def wait():
                if k.WaitForSingleObject(h, 240) == 0:
                    k.FindNextChangeNotification(h)

            try:
                yield wait
            finally:
                k.FindCloseChangeNotification(h)
            return
    yield lambda: closed.wait(0.06)


def cleanup(box):
    # Only bounded, generated names in our own local session directory.
    if not re.fullmatch(r"bpr\.jobs\.[0-9a-f]{32}", box.name):
        return
    try:
        plain(box, True)
        for f in box.iterdir():
            if re.fullmatch(r"[0-9a-f]{32}\.(in|out|tmp)", f.name) and f.is_file():
                f.unlink(missing_ok=True)
        box.rmdir()
    except (OSError, ValueError):
        pass


def worker():
    import argparse
    import asyncio
    import threading

    import engine
    import kb

    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    p.add_argument("uid")
    p.add_argument("home", type=Path)
    p.add_argument("parent", type=int)
    a = p.parse_args()
    root, home = a.root.resolve(), a.home.resolve()
    engine.separate(home, root)
    need(
        Path(sys.prefix).resolve() == (home / "engine").resolve(),
        "Start the worker with the dedicated local engine.",
    )
    state = engine.state_dir(home, root, a.uid)
    state.mkdir(parents=True, exist_ok=True)
    control = state / CONTROL
    closed = threading.Event()

    def watch():
        try:
            sys.stdin.buffer.read(1)
        finally:
            closed.set()

    threading.Thread(target=watch, daemon=True).start()

    async def serve(execute, initial):
        if closed.is_set():
            return
        session = uuid.uuid4().hex
        box = state / ("bpr.jobs." + session)
        box.mkdir(mode=0o700)
        jobs = 0

        def refresh(result):
            notify(
                stage="ready",
                queries=jobs,
                notes=result["index"]["documents"],
                mib=working_set(a.parent),
            )

        async def handle(msg):
            nonlocal jobs
            need(isinstance(msg, dict), "Invalid request")
            full = False
            if set(msg) == {"recall"} and isinstance(msg["recall"], list):
                try:
                    tasks = kb.commands(None, msg["recall"])
                except SystemExit:
                    raise ValueError("Invalid query arguments") from None
            elif set(msg) == {"readback"} and isinstance(msg["readback"], str):
                tasks = [msg["readback"]]
            elif set(msg) == {"lookup"}:
                q = msg["lookup"]
                need(
                    isinstance(q, dict)
                    and set(q) == {"action", "id"}
                    and q["action"] in ("show", "chain", "evidence"),
                    "Unexpected query format",
                )
                tasks = [{"action": q["action"], "id": kb.lookup_ids(q["action"], q["id"])}]
            elif set(msg) == {"index"} and type(msg["index"]) is bool:
                tasks = []
                full = msg["index"]
            else:
                raise ValueError("The worker only accepts lookup, indexing and readback requests.")
            report = await execute(tasks, full)
            if "recall" in msg:
                jobs += len(tasks)
            refresh(report)
            return report

        try:
            with changes(box, closed) as wait:
                engine.atomic(control, data(dict(session=session, pid=os.getpid())).encode())
                refresh(initial)
                while not closed.is_set():
                    pending = [
                        f
                        for f in plain(box, True).iterdir()
                        if re.fullmatch(r"[0-9a-f]{32}\.in", f.name)
                    ]
                    if not pending:
                        await asyncio.to_thread(wait)
                        continue
                    for f in pending:
                        if closed.is_set():
                            break
                        try:
                            need(plain(f).stat().st_size <= 8 * 1024 * 1024, "Batch exceeds 8 MiB.")
                            msg = read(f)
                            f.unlink()
                            reply = {"ok": await handle(msg)}
                        except Exception as e:
                            reply = {"error": str(e)[:1000]}
                            f.unlink(missing_ok=True)
                        send(plain(box, True) / f.with_suffix(".out").name, reply)
        finally:
            # Allow the last caller to consume its completed reply before cleanup.
            for _ in range(25):
                if not any(box.glob("*.out")):
                    break
                await asyncio.sleep(0.02)
            control.unlink(missing_ok=True)
            cleanup(box)

    with lease(state / LOCK) as owner:
        need(owner, "This library is already warm. Use the original session.")
        control.unlink(missing_ok=True)
        for old in state.glob("bpr.jobs.*"):
            cleanup(old)
        try:
            if not closed.is_set():
                engine.run(home, root, a.uid, [], serve=serve, cancelled=closed.is_set)
        finally:
            control.unlink(missing_ok=True)


if __name__ == "__main__":
    try:
        worker()
    except Exception as exc:
        notify(stage="error", reason=str(exc)[:360])
        if os.environ.get("BPR_DEBUG") == "1":
            raise
        sys.exit(1)
