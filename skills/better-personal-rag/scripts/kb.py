# SPDX-License-Identifier: AGPL-3.0-or-later
"""Local CLI. Run with python -I -B for isolated imports."""

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import engine
from ledger import Excerpts, identifier, load, loads, need, plain, read, string, view

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve()
VERSION = "1.3.1"


def brief_row(row):
    if "body" in row:
        # A second look after recall. Keep unabridged text, provenance,
        # speaker, timestamps and adoption evidence, including false/unknown.
        omit = {"title", "agent_summary", "summary_by", "aliases", "file", "topic"}
        return {
            k: v
            for k, v in row.items()
            if k not in omit
            and (v not in (None, []) or k in ("event_at", "active_adoptions", "attachments"))
        }
    keep = (
        "id title project revision type status speaker speaker_name event_at recorded_at "
        "version active adoption agent_summary timeline_warning"
    ).split()
    item = {k: row[k] for k in keep if k in row}
    for k in ("supersedes", "superseded_by", "adopts", "active_adoptions"):
        if row.get(k):
            item[k] = row[k]
    item["match"] = {
        k: v for k, v in row["match"].items() if k in ("via", "review_required", "matched_file")
    }
    return item


def emit(value, brief=False):
    if brief:
        if isinstance(value, list):
            value = [brief_row(r) for r in value]
        elif "body" in value:
            value = brief_row(value)
        elif "items" in value:
            value = {
                "engine": value["engine"],
                "items": [
                    {"results": [brief_row(r) for r in item["results"]]} for item in value["items"]
                ],
            }
        print(json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False))
    else:
        print(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False))


def options(p):
    p.add_argument(
        "words", nargs="*", help="Short English question, identifier or Chinese keywords"
    )
    p.add_argument(
        "--term",
        action="append",
        default=[],
        help="Extra keyword or original identifier. Repeatable.",
    )
    p.add_argument("--speaker", help="user, agent, source, other, unknown or a speaker name")
    p.add_argument("--kind", help="Record type such as decision, suggestion or summary")
    p.add_argument("--as-of", help="State at a date or ISO timestamp")
    for f in ("project", "focus", "on", "to"):
        p.add_argument("--" + f)
    p.add_argument("--from", dest="start")
    p.add_argument("--time", choices=["event", "recorded"], default="event")
    p.add_argument(
        "--tz",
        default="+08:00",
        help="Day boundary for dates, e.g. Z or --tz=-05:00 (default +08:00)",
    )
    p.add_argument("--limit", type=int, default=4)
    p.add_argument("--exact", action="store_true", help="Case-sensitive original body match")
    p.add_argument(
        "--all",
        action="store_true",
        help="Include other record types, including quotes and suggestions",
    )
    p.add_argument(
        "--unconfirmed",
        action="store_true",
        help="Agent suggestions without a current explicit approval",
    )
    for f in ("history", "unknown"):
        p.add_argument("--" + f, action="store_true")
    p.add_argument("--mode", choices=["auto", "hybrid", "vector", "fts", "literal"], default="auto")
    p.add_argument("--min-similarity", type=float)


def parser(register=None):
    p = argparse.ArgumentParser(
        description="Better Personal RAG | Portable Markdown memory for AI agents"
    )
    p.add_argument("--library", type=Path, help="Library folder (separate from the checkout)")
    p.add_argument(
        "--home", type=Path, help="Local runtime, model and index folder (default BPR_HOME)"
    )
    p.add_argument("--brief", action="store_true", help="Compact JSON or locations only for search")
    sub = p.add_subparsers(dest="cmd", required=True)
    search = sub.add_parser(
        "search",
        help="Search an existing Markdown folder, read-only",
        description="Read local UTF-8 .md and .markdown files up to 2 MiB each. "
        "No binding or index. Use --brief before search to omit excerpts.",
    )
    search.add_argument("folder", help="Explicit folder to scan, including subfolders")
    search.add_argument("terms", nargs="+", help="1–6 literals required across the path and text")
    search.add_argument("--limit", type=int, default=5, help="Maximum notes to return (1–50)")
    search.add_argument("--exact", action="store_true", help="Match case as typed")
    notes = sub.add_parser("notes", help="Write and find plain Markdown notes in a desktop window (Tk)")
    notes.add_argument("folder", nargs="?", help="Plain notes folder, or choose one in the window")
    gui = sub.add_parser("gui", help="Open the optional read-only search window (Tk)")
    gui.add_argument("folder", nargs="?", help="Notes folder, or use --library PATH before gui")
    mcp = sub.add_parser("mcp", allow_abbrev=False,
                         help="Read-only MCP search over stdio, one explicit root")
    mcp.add_argument("folder", nargs="?", help="Notes folder, or use --library PATH before mcp")
    mcp.add_argument("--excerpts", action="store_true",
                     help="Allow short note excerpts or Agent summaries to reach the MCP client")
    for name in ("status", "check"):
        sub.add_parser(name, help="Verify files and display runtime and index status")
    sub.add_parser("index", help="Refresh the semantic index").add_argument(
        "--full", action="store_true"
    )
    sub.add_parser("chain", help="Review a version chain").add_argument("id")
    show = sub.add_parser("show", help="Read records and verify their sources")
    show.add_argument("id", nargs="+", help="One to six distinct record IDs in the requested order")
    show.add_argument(
        "--evidence",
        action="store_true",
        help="Include registered small text attachments for the selected notes",
    )
    options(sub.add_parser("recall", help="Find current records by query and filters"))
    group = sub.add_parser(
        "batch", help="Run multiple queries in one call"
    ).add_mutually_exclusive_group(required=True)
    group.add_argument("requests", nargs="?", help="UTF-8 JSON file, or - for stdin")
    group.add_argument("--json", help="JSON array of recall argument arrays")
    for name in ("preview", "save", "manual-preview", "manual-save"):
        sp = sub.add_parser(
            name,
            help=("Save a reviewed" if name.endswith("save") else "Preview a")
            + (" manual record" if name.startswith("manual") else " verified summary"),
        )
        sp.add_argument("draft", type=Path)
        sp.add_argument("--root", type=Path, required=True)
        if name.endswith("save"):
            sp.add_argument("--token", required=True)
    if register:
        register(sub)
    return p


def config(o):
    cfg = HERE.parents[1] / "library.local.json"
    if os.path.lexists(cfg):
        c = read(plain(cfg))
        need(c.get("schema") == 4, "Incompatible binding. Use bpr.py to activate.")
    else:
        c = {}
    need(
        o.library or c.get("path"),
        "Select a library with --library PATH or activate the installed skill.",
    )
    path = o.library or Path(c["path"])
    need(
        path.is_dir() and (path / "vault.json").is_file(),
        "Library unavailable. Check --library and the drive. No other library was searched.",
    )
    root = plain(path.absolute(), True).resolve()
    uid = None if o.library else c.get("library_id")
    if c and not o.library:
        need(uid, "Missing library ID in the local binding.")
    home = (o.home or Path(c.get("home", engine.default_home()))).resolve()
    engine.separate(home, root)
    return root, uid, home


def lookup_ids(action, value):
    if isinstance(value, list):
        need(
            action in ("show", "evidence") and 1 <= len(value) <= 6, "show accepts one to six IDs."
        )
        keys = [identifier(i) for i in value]
        need(len(keys) == len(set(keys)), "Combine duplicate IDs before calling show.")
        return keys[0] if len(keys) == 1 else keys
    return identifier(value)


def commands(o, items=None):
    if items is None and o.cmd == "recall":
        tasks = [o]
    elif items is not None or o.cmd == "batch":
        if items is None:
            if o.json is not None:
                items = loads(o.json)
            elif o.requests == "-":
                o.stdin = sys.stdin.buffer.read(8388609)
                need(len(o.stdin) <= 8388608, "Batch exceeds 8 MiB.")
                items = loads(o.stdin.decode("utf-8-sig"))
            else:
                items = read(plain(Path(o.requests)))
        need(
            isinstance(items, list) and 0 < len(items) <= 512,
            "A batch must have 1 to 512 requests.",
        )
        need(
            all(isinstance(v, list) and all(isinstance(s, str) for s in v) for v in items),
            "Supply an array of argument arrays.",
        )
        p = argparse.ArgumentParser()
        options(p)
        tasks = [p.parse_args(args) for args in items]
    else:
        return []
    for q in tasks:
        need(
            1 <= q.limit <= 50 and len(q.words + q.term) <= 6,
            "Use up to six terms and a limit between 1 and 50.",
        )
        need(
            all(string(w) and len(w) <= 350 for w in q.words + q.term),
            "Use nonempty terms of at most 350 characters.",
        )
        need(
            q.min_similarity is None or 0 <= q.min_similarity <= 1,
            "Similarity must be between 0 and 1.",
        )
        need(q.words or q.term or not q.exact, "--exact requires a search term.")
        need(
            q.words or q.mode in ("auto", "literal") or q.exact,
            "Specify a query for this search mode.",
        )
        view({}, q)
    return tasks


def main(o=None):
    if o is None:
        o = parser().parse_args()
    brief = vars(o).pop("brief")
    if o.cmd == "notes":
        need(o.library is None and o.home is None and not brief,
             "Notes takes a plain folder only. Use gui to search a managed library.")
        try:
            from workbench import start
        except ImportError:
            raise ValueError("Notes needs Python with Tk. Offline search is still available.") from None
        return start(o.folder)
    if o.cmd in ("mcp", "gui"):
        need(o.home is None and not brief, "These interfaces take no --home or --brief.")
        need(o.library is None or o.folder is None, "Choose a notes folder or --library PATH.")
        if o.cmd == "gui":
            from desktop import run

            return run(o.library or o.folder, o.library is not None)
        from mcp_stdio import serve
        from readonly import Scope

        need(o.library or o.folder, "Specify a notes folder or use --library PATH mcp.")
        try:
            scope = Scope(o.library or o.folder, library=o.library is not None, excerpts=o.excerpts)
        except Exception:
            raise ValueError("MCP search root unavailable. Check the path and library mode.") from None
        return serve(scope)
    if o.cmd == "search":
        from folder import search

        need(o.library is None and o.home is None, "Use search without --library or --home.")
        emit(search(o, brief), brief)
        return
    need(
        not brief or o.cmd in ("recall", "batch", "show"),
        "Use --brief with search, recall, batch or show.",
    )
    action = "evidence" if getattr(o, "evidence", False) else o.cmd
    root, uid, home = config(o)
    requests = commands(o)
    need(
        not (root / ".v4-write.lock").exists(),
        "Library busy or interrupted. Check the write lock before retrying.",
    )
    local_only = requests and all(
        not (q.words or q.term)
        or q.exact
        or q.mode == "literal"
        or (
            q.mode == "auto"
            and all(
                engine.standalone(w) or engine.chinese_terms_only(w) or re.fullmatch(r"[\w./-]+", w)
                for w in q.words
            )
        )
        for q in requests
    )
    home_id = uid or read(plain(root / "vault.json"))["library_id"]
    state = engine.state_dir(home, root, home_id)
    if o.cmd in ("index", "show", "chain") or requests:
        import warm

        if o.cmd in ("show", "chain"):
            o.id = lookup_ids(action, o.id)
            requests = [{"action": action, "id": o.id}]
        report = None
        if warm.status(state) == "ready" or (not local_only and o.cmd not in ("show", "chain")):
            report = warm.request(state, requests, getattr(o, "full", False))
        if report is not None:
            emit(
                report["items"][0]["results"] if o.cmd in ("recall", "show", "chain") else report,
                brief,
            )
            return
    python = engine.runtime_python(home)
    ready = python.exists() and engine.prepared(home)
    if o.cmd in ("status", "check", "show", "chain"):
        original = engine.fingerprint(root)
        m, ids = load(root, expect=home_id)
        need(
            engine.fingerprint(root) == original and not (root / ".v4-write.lock").exists(),
            "Library changed during verification. Retry.",
        )
    if o.cmd in ("status", "check"):
        import warm

        index_error = None
        try:
            st = engine.native_stats(state)
            synced = (
                (state / "bpr.index").exists()
                and plain(state / "bpr.index").read_text("ascii") == engine.fingerprint(root)
                and engine.healthy(st, len(ids))
            )
        except (engine.sqlite3.Error, OSError, ValueError) as e:
            st, synced = {}, False
            index_error = (
                "Notes and attachments passed verification. Stop prewarming, move the unreadable local index_dir aside and run index again. "
                + str(e)[:200]
            )
        emit(
            dict(
                library=str(root),
                library_id=home_id,
                check="ok",
                records=len(ids),
                series=len({r["series"] for r in ids.values()}),
                sources=sum("/原件/" in f for f in m["files"]),
                examples=sum("/示例/" in f for f in m["files"]),
                runtime_ready=ready,
                home=str(home),
                index_current=synced,
                index_dir=str(state),
                index_error=index_error,
                index=st,
                prewarm=warm.status(state),
            )
        )
        return
    if o.cmd in ("show", "chain"):
        emit(engine.lookup(root, m, ids, action, o.id), brief)
        return
    if o.cmd.endswith("preview"):
        from intake import prepare

        emit(
            prepare(
                root, plain(o.root, True).resolve(), o.draft, o.cmd.startswith("manual-"), home_id
            )[0]
        )
        return
    if local_only or (
        requests and not ready and all(q.mode in ("auto", "literal") or q.exact for q in requests)
    ):
        import asyncio

        original = engine.fingerprint(root)
        m, ids = load(root, expect=home_id)
        if not local_only:
            print(
                "No local model. Using literal and Chinese term search only. 未运行向量检索",
                file=sys.stderr,
            )

        async def offline():
            lex = engine.Lexicon(ids)
            excerpts = Excerpts()
            return [
                {"results": await engine.query(None, root, m, lex, q, excerpts)} for q in requests
            ]

        out = asyncio.run(offline())
        need(
            engine.fingerprint(root) == original and not (root / ".v4-write.lock").exists(),
            "Library changed during the query. Retry.",
        )
        emit(
            out[0]["results"]
            if o.cmd == "recall"
            else {"engine": "metadata/literal", "items": out},
            brief,
        )
        return
    need(
        ready or o.cmd.endswith("save"),
        "Run bpr.py --library PATH prepare to enable semantic search.",
    )
    if ready and Path(sys.prefix).resolve() != (home / "engine").resolve():
        # Never import code from the library via a stored data path.
        rc = subprocess.run(
            [str(python), "-I", "-B", "-X", "utf8", str(HERE), *sys.argv[1:]],
            input=getattr(o, "stdin", None),
        ).returncode
        raise SystemExit(rc)
    if o.cmd.endswith("save"):
        import warm
        from intake import persist

        state = persist(
            root,
            plain(o.root, True).resolve(),
            o.draft,
            o.cmd.startswith("manual-"),
            home_id,
            o.token,
        )
        if state["state"] == "unchanged":
            emit(state)
            return
        try:
            if not ready:
                m, ids = load(root, expect=home_id)
                item = engine.lookup(root, m, ids, "show", state["id"])
                emit(dict(state, state="saved_local", readback=item, index_pending=True))
                return
            report = warm.request(engine.state_dir(home, root, home_id), [state["id"]])
            if report is None:
                report = engine.run(home, root, home_id, [state["id"]])
            emit(
                dict(
                    state,
                    state="saved",
                    readback=report["items"][0]["results"][0],
                    index=report["index"],
                )
            )
        except Exception as e:
            emit(
                dict(
                    state,
                    state="committed_index_pending",
                    error=str(e),
                    recovery="Already saved. Run check, index --full, show and recall. Do not write again.",
                )
            )
            raise SystemExit(3) from None
        return
    report = engine.run(home, root, home_id, requests, getattr(o, "full", False))
    emit(report["items"][0]["results"] if o.cmd == "recall" else report, brief)


if __name__ == "__main__":
    if os.name != "nt":
        os.umask(0o077)
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8", errors="replace")
    try:
        main()
    except Exception as e:
        if os.environ.get("BPR_DEBUG") == "1":
            raise
        print("BPR · " + type(e).__name__ + " · " + str(e), file=sys.stderr)
        sys.exit(1)
