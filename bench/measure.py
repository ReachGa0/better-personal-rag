# SPDX-License-Identifier: AGPL-3.0-or-later
"""Benchmark a generated corpus. No private library or external service is needed."""

import argparse
import hashlib
import json
import math
import os
import queue
import platform
import random
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/better-personal-rag/scripts"))
sys.path.insert(1, str(Path(__file__).resolve().parent))
import engine
import warm
from ledger import load, need, read

HERE = Path(__file__).resolve().parent
PACKAGE = HERE.parent


def ms(start):
    return round(1000 * (time.perf_counter() - start), 3)


def describe(times):
    n = len(times)
    if not n:
        return {}
    return dict(
        n=n,
        p50_ms=round(statistics.median(times), 2),
        p95_ms=sorted(times)[math.ceil(n * 0.95) - 1],
        mean_ms=round(statistics.mean(times), 2),
        samples_ms=times,
    )


def score(rows, targets):
    need(len(rows) == len(targets), "unexpected response count")
    ranks = [
        (row.index(t) + 1 if t in row else 0) if t else (-1 if row else None)
        for row, t in zip(rows, targets, strict=True)
    ]
    pos = [r for r, t in zip(ranks, targets, strict=True) if t]
    neg = len(ranks) - len(pos)
    need(bool(pos), "no answerable questions")
    return dict(
        answerable=len(pos),
        top1=pos.count(1),
        top3=sum(1 <= r <= 3 for r in pos),
        no_hits=sum(not row for row, t in zip(rows, targets, strict=True) if t),
        mrr4=round(sum((1 / r if 0 < r <= 4 else 0) for r in pos) / len(pos), 4),
        negatives=neg,
        empty_neg=ranks.count(None),
        ranks=ranks,
    )


class Worker:
    def __init__(self, root, home, uid, count, temp):
        self.src = PACKAGE / "skills" / "better-personal-rag" / "scripts"
        self.root = root
        self.home = home
        self.temp = temp
        self.uid = uid
        self.count = count
        self.prefix = ["-I", "-B", "-X", "utf8"]
        self.events = []
        self.expected = 0
        self.live = queue.Queue()
        self.proc = None
        self.summary = dict(queries={}, timing={})

    def cli(self, *args, timeout=900):
        cmd = [
            sys.executable,
            *self.prefix,
            str(self.src / "kb.py"),
            "--library",
            str(self.root),
            "--home",
            str(self.home),
        ]
        t = time.perf_counter()
        res = subprocess.run(
            [*cmd, *map(str, args)], encoding="utf-8", capture_output=True, timeout=timeout
        )
        wall = ms(t)
        if res.returncode:
            raise RuntimeError(res.stderr[-1000:])
        return json.loads(res.stdout), wall

    def pipe(self):
        for line in self.proc.stdout:
            if line.startswith(warm.MARK):
                stamp = json.loads(line[len(warm.MARK) :])
                self.events.append(stamp)
                self.live.put(stamp)
            elif line.strip():
                print(line[:200], flush=True)
        self.live.put(None)

    def start(self, questions, cold):
        st, _ = self.cli("check")
        need(st["prewarm"] == "off", "already warm, stop the other test first")
        need(st["library_id"] == self.uid, "wrong library")
        need(st["runtime_ready"], "prepare the stock engine first")
        if not st["index_current"]:
            print("Building index", flush=True)
            _, self.summary["initial_index_ms"] = self.cli("index", timeout=10800)
            st, _ = self.cli("check")
            need(st["index_current"], "index not ready")
        self.summary["index"] = st["index"]
        if cold:
            samples = [self.cli("recall", *q)[1] for q in questions[:cold]]
            self.summary["timing"]["cold_single"] = describe(samples)
        args = [
            str(engine.runtime_python(self.home)),
            *self.prefix,
            "-u",
            str(self.src / "warm.py"),
            str(self.root),
            self.uid,
            str(self.home),
            str(os.getpid()),
        ]
        t = time.perf_counter()
        self.proc = subprocess.Popen(
            args,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            encoding="utf8",
        )
        threading.Thread(target=self.pipe, daemon=True).start()
        first = self.live.get(timeout=900)
        need(
            first and first.get("stage") == "ready" and first.get("notes") == self.count, str(first)
        )
        self.summary["startup_ms"] = ms(t)
        self.summary["ready_worker_mib"] = self.rss()
        print(
            "Ready",
            self.summary["startup_ms"],
            "ms",
            self.summary["ready_worker_mib"],
            "MiB",
            flush=True,
        )

    def rss(self):
        try:
            import psutil

            p = psutil.Process(self.proc.pid)
            return round(
                sum(x.memory_info().rss for x in [p, *p.children(recursive=True)]) / 1048576, 1
            )
        except (ImportError, OSError):
            return None

    def stop(self):
        if not self.proc:
            return
        self.summary["rss_after_mib"] = self.rss() if self.proc.poll() is None else None
        self.proc.stdin.close()
        code = self.proc.wait(timeout=180)
        if code:
            raise RuntimeError("unhealthy worker exit " + str(code))
        self.summary["served"] = self.events[-1].get("queries", -1) if self.events else -1
        need(self.summary["served"] == self.expected, "not all requests used the warm session")
        st, _ = self.cli("check")
        need(st["prewarm"] == "off" and st["index_current"], "unclean stop")
        self.summary["clean_exit"] = True

    def single(self, q):
        results, wall = self.cli("recall", *q)
        self.expected += 1
        return [r["id"] for r in results], wall

    def batch(self, queries):
        file = self.temp / "queries.json"
        file.write_text(json.dumps(queries, ensure_ascii=False), encoding="utf-8")
        report, wall = self.cli("batch", file)
        self.expected += len(queries)
        need(report["index"]["documents"] == self.count, "wrong index count")
        rows = [[r["id"] for r in x["results"]] for x in report["items"]]
        return rows, wall, [x["ms"] for x in report["items"]]


SUITE = ["cases", "hard", "holdout", "python", "python-check", "python-blind"]


def questions(fixtures, ablation):
    """Use only the question and its human-readable translation at query time."""
    groups, targets = {}, []
    methods = {"skill": []}
    if ablation:
        methods.update(english=[], vector=[], chinese=[])
    for path in fixtures:
        fixture = read(path)
        start = len(targets)
        for q in fixture["queries"]:
            text = q.get("agent_en") or q["en"]
            methods["skill"].append([text, "--term", q["zh"]])
            if ablation:
                methods["english"].append([text])
                methods["vector"].append([text, "--mode", "vector", "--min-similarity", "0.65"])
                methods["chinese"].append([q["zh"]])
            if fixture.get("source") == "cpython":
                symbol = q["symbol"]
                target = (
                    "py-" + hashlib.sha256(symbol.encode()).hexdigest()[:16] if symbol else None
                )
            else:
                target = q["target"]
            targets.append(target)
        groups[path.stem] = dict(
            start=start, stop=len(targets), sha256=hashlib.sha256(path.read_bytes()).hexdigest()
        )
    return groups, targets, methods


def environment(home):
    """Report public dependency versions and aggregate sizes only, never host identifiers."""
    from corpus import PACKAGES

    code = """from importlib import metadata
import json,sys
versions={}
for name in sys.argv[1:]:
    try:
        versions[name] = metadata.version(name)
    except metadata.PackageNotFoundError:
        continue
print(json.dumps(dict(python=sys.version.split()[0],packages=versions)))"""
    args = [
        engine.runtime_python(home),
        "-I",
        "-B",
        "-c",
        code,
        "basic-memory",
        "fastembed",
        "onnxruntime",
        "sqlite-vec",
        *PACKAGES,
    ]
    info = json.loads(subprocess.check_output(args, timeout=30))
    info["model_bytes"] = sum(
        (engine.snapshot(home) / name).stat().st_size for name in engine.MODEL_FILES
    )
    info["venv_bytes"] = sum(
        p.stat().st_size for p in (home / "engine").rglob("*") if p.is_file() and not p.is_symlink()
    )
    return info


def run(root, home, fixtures, ablation, runs, batches, cold, seed=517):
    before = engine.fingerprint(root)
    manifest, ids = load(root)
    groups, targets, methods = questions(fixtures, ablation)
    qs = methods["skill"]
    need(
        0 < len(qs) <= 512 and min(runs, batches, cold) >= 0 and cold <= len(qs),
        "Invalid trial counts",
    )
    need(
        all(not t or t in ids for t in targets),
        "Missing targets. Use the matching corpus and CPython 3.12.",
    )
    order = list(range(len(qs)))
    random.Random(seed).shuffle(order)
    hashes = json.dumps(
        manifest["files"], ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode()
    report = dict(
        pages=len(ids),
        files=len(manifest["files"]),
        files_sha256=hashlib.sha256(hashes).hexdigest(),
        python=platform.python_version(),
        os=platform.system(),
        seed=seed,
        engine=engine.VERSION,
        model=engine.MODEL,
        model_revision=engine.REV,
        runtime=environment(home),
        fixtures=groups,
    )
    with tempfile.TemporaryDirectory(prefix="bpr-bench-") as d:
        w = Worker(root, home, manifest["library_id"], len(ids), Path(d))
        report.update(results=w.summary)
        try:
            w.start([qs[i] for i in order], cold)
            w.single(qs[order[-1]])
            for name, group in methods.items():
                rows, wall, internal = w.batch(group)
                result = score(rows, targets)
                print(name, {k: v for k, v in result.items() if k != "ranks"}, wall, flush=True)
                result.update(batch_ms=wall, inside=describe(internal))
                w.summary["queries"][name] = result
                if name == "skill":
                    reference = rows
                result["by_fixture"] = {}
                for fixture, info in groups.items():
                    section = slice(info["start"], info["stop"])
                    detail = score(rows[section], targets[section])
                    detail.pop("ranks")
                    result["by_fixture"][fixture] = detail
            single, batch = [], []
            for j in range(runs):
                i = order[j % len(qs)]
                matches, elapsed = w.single(qs[i])
                need(matches == reference[i], f"Single query differs from batch at {i}")
                single.append(elapsed)
            for j in range(batches):
                indices = [order[(j * 9 + i) % len(qs)] for i in range(9)]
                rows, elapsed, _ = w.batch([qs[i] for i in indices])
                need(rows == [reference[i] for i in indices], f"Repeated batch differs at {j}")
                batch.append(elapsed)
            for name, times in (("single", single), ("batch9", batch)):
                if times:
                    w.summary["timing"][name] = describe(times)
                    print(
                        name,
                        "p50",
                        statistics.median(times),
                        "p95",
                        describe(times)["p95_ms"],
                        flush=True,
                    )
        finally:
            w.stop()
    need(before == engine.fingerprint(root) and manifest == load(root)[0], "Input data changed")
    report["input_unchanged"] = True
    return report


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("library", type=Path, help="Disposable directory generated by bench/corpus.py")
    choice = ap.add_mutually_exclusive_group()
    choice.add_argument("--fixture", type=Path, default=HERE / "cases.json")
    choice.add_argument("--suite", action="store_true", help="All six sets on one --mixed corpus")
    ap.add_argument("--home", type=Path, default=engine.default_home())
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--runs", type=int, default=60, help="Timed single-query subprocesses")
    ap.add_argument("--batches", type=int, default=20, help="Timed nine-query subprocesses")
    ap.add_argument(
        "--cold", type=int, default=0, help="Additional one-shot searches before prewarming"
    )
    ap.add_argument(
        "--ablation",
        action="store_true",
        help="Also test English-only, stock vectors and raw Chinese",
    )
    a = ap.parse_args()
    need(
        not a.out.exists() and not a.out.resolve().is_relative_to(a.library.resolve()),
        "Choose a new report outside the corpus",
    )
    fixtures = [HERE / (name + ".json") for name in SUITE] if a.suite else [a.fixture]
    result = run(
        a.library.resolve(), a.home.resolve(), fixtures, a.ablation, a.runs, a.batches, a.cold
    )
    with a.out.open("x", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
        f.write("\n")


if __name__ == "__main__":
    main()
