# SPDX-License-Identifier: AGPL-3.0-or-later
"""Use the original Basic Memory local client and lifecycle. No network listener."""

import os
import re
import sqlite3
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

from ledger import Excerpts, Shelf, data, local, need, norm, now, plain, read, sha, view
from retrieval import (
    CANDIDATES,
    CHINESE,
    POOL,
    Lexicon,
    code_like,
    code_pattern,
    standalone,
)

VERSION = "1.1.0"
MODEL = "bge-small-en-v1.5"
REPO = "Qdrant/bge-small-en-v1.5-onnx-Q"
REV = "aa8f8b060edb00e03bfdd08813a2949946c8ba55"
# Public digests for the pinned Qdrant snapshot. This also covers the tokenizer.
MODEL_FILES = {
    "config.json": "13582bcf2effc85b7bf3d3f5532e686bc1c9ce86bb009d10f0ec33cbe92299dd",
    "model_optimized.onnx": "51f1bd0addd6e859e42c2c8021a5e5461385bb676a649f4b269aa445449f2431",
    "ort_config.json": "99881c45e073696289224931dd48694398bc6bcd1fe7cb7018bca1e0cc00e1fc",
    "special_tokens_map.json": "5d5b662e421ea9fac075174bb0688ee0d9431699900b90662acd44b2a350503a",
    "tokenizer_config.json": "0b29c7bfc889e53b36d9dd3e686dd4300f6525110eaa98c76a5dafceb2029f53",
    "tokenizer.json": "d241a60d5e8f04cc1b2b3e9ef7a4921b27bf526d9f6050ab90f9267a1f9e5c66",
    "vocab.txt": "07eced375cec144d27c900241f3e339478dec958f92fddbc551f295c992038a3",
}


def separate(home, root):
    need(
        not home.is_relative_to(root) and not root.is_relative_to(home),
        "Keep the library and local runtime in separate, non-nested directories.",
    )


def default_home():
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
        default = base / "Better Personal RAG"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
        default = base / "better-personal-rag"
    return Path(os.environ.get("BPR_HOME") or default)


def runtime_python(home):
    return home / "engine" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def state_dir(home, root, uid):
    # Two independent copies at different mount points never share a writable database.
    return home / "db" / sha(data([5, uid, os.path.normcase(str(root))]).encode())[:20]


def snapshot(home):
    return home / "model" / ("models--" + REPO.replace("/", "--")) / "snapshots" / REV


def prepared(home):
    folder = snapshot(home)
    main = folder.parents[1] / "refs" / "main"
    return (
        main.is_file()
        and main.read_bytes() == REV.encode("ascii")
        and all((folder / f).is_file() for f in MODEL_FILES)
    )


def verify_model(home):
    import hashlib

    need(prepared(home), "Incomplete pinned model. Run prepare first.")
    for name, expected in MODEL_FILES.items():
        with (snapshot(home) / name).open("rb") as stream:
            need(
                hashlib.file_digest(stream, "sha256").hexdigest() == expected,
                "Model verification failed for " + name + ". Use a fresh --home and run prepare.",
            )


def native_stats(state):
    db = state / "memory.db"
    if not db.is_file():
        return {}
    import contextlib

    with contextlib.closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True, timeout=5)) as c:
        n = c.execute("SELECT count(*) FROM entity").fetchone()[0]
        k, r, ready = c.execute(
            "SELECT count(*), count(distinct entity_id), sum(embedding_status='ready' and vector_index='sqlite-vec' and embedding_model=?) FROM search_vector_chunks",
            ("FastEmbedEmbeddingProvider:" + MODEL + ":384",),
        ).fetchone()
        return dict(
            documents=n,
            chunks=k,
            indexed_notes=r,
            ready=ready or 0,
            vectors=c.execute("SELECT count(*) FROM search_vector_embeddings_rowids").fetchone()[0]
            if k
            else 0,
            db_bytes=db.stat().st_size,
        )


def healthy(stats, size):
    return (
        stats.get("documents") == stats.get("indexed_notes") == size
        and stats.get("ready") == stats.get("vectors") == stats.get("chunks")
        and (size == 0 or stats["chunks"] > 0)
    )


@contextmanager
def exclusive(p):
    try:
        f = p.open("xb")
    except FileExistsError:
        raise ValueError(
            "Check for a running writer or an interrupted write before touching the lock " + str(p)
        ) from None
    try:
        with f:
            f.write(data({"pid": os.getpid(), "created": now()}).encode())
            f.flush()
        yield
    finally:
        p.unlink(missing_ok=True)


def atomic(p, b):
    temp = p.with_name("." + uuid.uuid4().hex + ".tmp")
    try:
        with temp.open("xb") as w:
            w.write(b)
            w.flush()
            os.fsync(w.fileno())
        os.replace(temp, p)
    finally:
        temp.unlink(missing_ok=True)


def env(home, root, state):
    for k in list(os.environ):
        if k.startswith(("BASIC_MEMORY_", "LOGFIRE_", "HF_", "FASTEMBED_")):
            os.environ.pop(k)
    # The isolated configuration contains one local Markdown project. External cloud
    # credentials, other projects and settings must never enter this invocation.
    os.environ.update(
        BASIC_MEMORY_FORCE_LOCAL="true",
        BASIC_MEMORY_CONFIG_DIR=str(state),
        BASIC_MEMORY_HOME=str(root / "notes"),
        BASIC_MEMORY_DEFAULT_PROJECT="main",
        BASIC_MEMORY_NO_PROMOS="1",
        BASIC_MEMORY_AUTO_UPDATE="false",
        BASIC_MEMORY_LOG_LEVEL="ERROR",
        BASIC_MEMORY_INDEX_CHANGES="false",
        BASIC_MEMORY_READ_ONLY="true",
        BASIC_MEMORY_SEMANTIC_EMBEDDING_THREADS="3",
        BASIC_MEMORY_ENSURE_FRONTMATTER_ON_SYNC="false",
        BASIC_MEMORY_LOGFIRE_ENABLED="false",
        BASIC_MEMORY_LOGFIRE_SEND_TO_LOGFIRE="false",
        BASIC_MEMORY_DATABASE_BACKEND="sqlite",
        BASIC_MEMORY_RERANKER_ENABLED="false",
        BASIC_MEMORY_SEMANTIC_EMBEDDING_PROVIDER="fastembed",
        BASIC_MEMORY_SEMANTIC_EMBEDDING_MODEL=MODEL,
        BASIC_MEMORY_SEMANTIC_EMBEDDING_DIMENSIONS="384",
        BASIC_MEMORY_SEMANTIC_EMBEDDING_CACHE_DIR=str(home / "model"),
        FASTEMBED_CACHE_PATH=str(home / "model"),
        HF_HOME=str(home / "hf"),
        HF_HUB_OFFLINE="1",
        HF_HUB_DISABLE_TELEMETRY="1",
        HF_HUB_DISABLE_IMPLICIT_TOKEN="1",
        LOGFIRE_IGNORE_NO_CONFIG="1",
        DO_NOT_TRACK="1",
        TOKENIZERS_PARALLELISM="false",
    )
    config = state / "config.json"
    if config.exists():
        c = read(plain(config))
        project = c.get("projects", {}).get("main", {})
        need(
            set(c.get("projects", {})) == {"main"}
            and project.get("mode") == "local"
            and Path(project["path"]).resolve() == root / "notes"
            and not c.get("database_url")
            and not c.get("semantic_embedding_document_prefix")
            and not c.get("semantic_embedding_query_prefix"),
            "Index configuration does not match the library. Use a fresh local index.",
        )
    if (state / "memory.db").exists():
        plain(state / "memory.db")


def fingerprint(root):
    return sha(plain(root / "vault.json").read_bytes())


def checked_file(root, m, f):
    b = local(root, f).read_bytes()
    need(sha(b) == m["files"][f], "Fingerprint mismatch for " + f)
    return b


def short(r, detail=False):
    keys = "id title project revision type status speaker speaker_name event_at time_basis recorded_at valid_from valid_until series version supersedes superseded_by adopts adopted_by active_adoptions active acceptance file examples source timeline_warning"
    out = {k: r[k] for k in keys.split() if k in r}
    out["agent_summary"] = r["summary"]
    if r["type"] == "Agent建议" and "active_adoptions" in r:
        out["adoption"] = (
            "Later revision has unknown timing. Verify the chain."
            if r.get("timeline_warning")
            else "Read the linked user statement to verify the accepted scope."
            if r["active_adoptions"]
            else (
                "No current approval. See the historical link."
                if r["adopted_by"]
                else "No approval on record."
            )
        )
    if detail:
        out.update(
            {
                k: r.get(k)
                for k in [
                    "body",
                    "aliases",
                    "verbatim",
                    "recorder",
                    "intent_quote",
                    "topic",
                    "summary_by",
                ]
            }
        )
    return out


def ensure_evidence(root, m, r, rows=None, *, preview=False):
    """Verify the bytes which justify the result, including decisions and versions."""
    excerpts = []
    remaining = 32 * 1024
    pending = [r]
    seen = set()
    while pending:
        note = pending.pop()
        i = note["id"]
        if i in seen:
            continue
        seen.add(i)
        for f in [note["file"], *(s["file"] for s in note["source"]), *note.get("examples", [])]:
            buf = checked_file(root, m, f)
            # Only attachments of the requested page, never those of related
            # decisions or revisions. Transcript text is already in the body.
            if preview and note is r and f != r["file"] and not note.get("verbatim"):
                part = {"file": f}
                if len(buf) > min(remaining, 16 * 1024):
                    part["skipped"] = "Above the text preview limit"
                else:
                    try:
                        text = buf.decode("utf-8-sig")
                        need(
                            not re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", text),
                            "Control characters",
                        )
                    except ValueError:
                        part["skipped"] = "Not plain UTF-8 text"
                    else:
                        part["text"] = text
                        remaining -= len(buf)
                excerpts.append(part)
        if rows is not None:
            links = [
                note["supersedes"],
                note["superseded_by"],
                *note["adopts"],
                *note["adopted_by"],
            ]
            pending.extend(rows[x] for x in links if x and x not in seen)
    return excerpts


def lookup(root, m, ids, action, i):
    multiple = isinstance(i, list)
    keys = i if multiple else [i]
    for key in keys:
        need(key in ids, "Unknown record " + key)
    need(action in ("show", "evidence", "chain"), "Invalid operation")
    from kb import parser

    # Resolve visibility once for the whole request. Preserve the caller's
    # order and never expose attachments from other versions implicitly.
    history = view(ids, parser().parse_args(["recall", "--all", "--history"]))
    if action == "chain":
        ensure_evidence(root, m, ids[i], ids)
        series = ids[i]["series"]
        return [
            short(x)
            for x in sorted(
                (x for x in history if x["series"] == series), key=lambda x: x["version"]
            )
        ]
    current = {row["id"]: row for row in history if row["id"] in keys}
    out = []
    for key in keys:
        item = short(current[key], True)
        attachments = ensure_evidence(root, m, ids[key], ids, preview=action == "evidence")
        if action == "evidence":
            item["attachments"] = attachments
        out.append(item)
    return out if multiple else out[0]


def exact_hits(root, m, scope, terms, strict=False, *, lex=None, excerpts=None):
    lex = lex or Lexicon({r["id"]: r for r in scope})
    hits = lex.literals(scope, terms, strict)
    codes = [(t, norm(t), code_pattern(norm(t))) for t in terms if standalone(t)]
    if strict or not codes:
        return hits
    # Transcript originals are not an extra search route into a different speaker.
    snippets = excerpts or Excerpts()
    for r in scope:
        if r["id"] in hits or r.get("verbatim"):
            continue
        files = [s["file"] for s in r["source"] if not s.get("source_id")] + r.get("examples", [])
        for f in files:
            if f not in snippets.text:
                b = checked_file(root, m, f)
                snippets.add(f, b)
                if f not in snippets.text:
                    text = norm(b.decode("utf-8-sig", "replace"))
                else:
                    text = snippets.text[f]
            else:
                text = snippets.text[f]
            q = next((t for t, term, pat in codes if term in text and pat.search(text)), None)
            if q:
                hits[r["id"]] = {"via": "attachment", "term": q, "matched_file": f}
                break
    return hits


def finish(root, m, scope, matches, o, ids=None):
    byid = scope if isinstance(scope, dict) else {r["id"]: r for r in scope}
    keys = list(matches)
    if o.focus:
        keys.sort(key=lambda i: norm(byid[i]["project"]) != norm(o.focus))

    out = []
    for i in keys[: o.limit]:
        r = byid[i]
        ensure_evidence(root, m, r, ids)
        out.append(dict(short(r), match=matches[i]))
    return out


def chinese_terms_only(text):
    """Keep Chinese lookups cheap, but allow a Chinese label inside an English question."""
    han = CHINESE.findall(text)
    if not han:
        return False
    words = re.findall(r"\b[A-Za-z]{2,}\b", text)
    return len(words) < 5 or sum(map(len, words)) <= 2 * sum(map(len, han))


def metadata_scope(o, scoped, ids):
    """Push small sets or exact facets into the stock search. Results remain
    restricted by the authoritative time/version view in query().
    """
    if len(scoped) == len(ids):
        return {}
    if len(scoped) <= 150:
        return {"id": {"$in": [r["id"] for r in scoped]}}
    # Large $in lists are slow in SQLite. Prefer a short exact predicate,
    # even if the caller will still have to exclude a few expired versions.
    fields = []
    if o.project:
        fields.append("project")
    if o.speaker:
        fields.extend(("speaker", "speaker_name"))
    if o.kind or o.unconfirmed or len(scoped) * 4 <= len(ids) * 3:
        fields.append("type")
    if o.on or o.start or o.to:
        fields.append(o.time + "_at")
    filters = {}
    for name in fields:
        group = {r[name] for r in scoped}
        if len(group) == 1 and None not in group:
            filters[name] = next(iter(group))
        elif name == "type" and 1 < len(group) <= 4:
            filters[name] = {"$in": sorted(group)}
    if not filters and len(scoped) <= 400 and 4 * len(scoped) < len(ids):
        filters["id"] = {"$in": [r["id"] for r in scoped]}
    return filters


async def query(client, root, m, lex, o, excerpts):
    ids = lex.rows
    if isinstance(o, str):
        row = ids[o]
        response = await client.search({"permalink": row["permalink"], "entity_types": ["entity"]})
        need(
            any(r.file_path == o + ".md" for r in response.results),
            "Basic Memory could not find the new record by permalink.",
        )
        ensure_evidence(root, m, row, ids)
        return [short(row)]
    if isinstance(o, dict):
        return lookup(root, m, ids, o["action"], o["id"])
    scoped, byid, allowed = lex.selection(o)
    if not scoped:
        return []
    terms = o.term + o.words

    def exact(terms, strict=False):
        return exact_hits(root, m, scoped, terms, strict, lex=lex, excerpts=excerpts)

    if not terms:
        matches = {i: {"via": "metadata"} for i in byid}
    elif o.exact or o.mode == "literal":
        matches = exact(terms, o.exact)
    else:
        matches = {}
        weak = {}
        direct = o.term + [
            w
            for w in o.words
            if client is None or standalone(w) or CHINESE.search(w) or re.fullmatch(r"[\w./-]+", w)
        ]
        # A primary standalone identifier is a hard condition. A broad hint
        # must not mask its absence or the location of an attachment hit.
        pinned = bool(o.words) and all(standalone(w) for w in o.words)
        if pinned:
            direct = o.words
        if direct and o.mode == "auto":
            for i, how in exact(direct).items():
                term = norm(how["term"])
                if o.words and how["term"] not in o.words:
                    how["review_required"] = True
                if how["via"] == "attachment":
                    weak[i] = how
                elif (
                    term in lex.docs[i][0] or term in lex.aliases[i] or re.search("[a-z0-9]", term)
                ):
                    matches[i] = how
                else:
                    weak[i] = how
        searched = False
        for q in o.words:
            if o.mode == "auto":
                if standalone(q):
                    continue
                if CHINESE.search(q):
                    if not matches and not weak and o.min_similarity is None:
                        for i, h in lex.chinese(q, byid, o.limit).items():
                            weak.setdefault(i, h)
                    if chinese_terms_only(q):
                        continue
                if code_like(q) or re.fullmatch(r"[\w./-]+", q):
                    continue
            if client is None:
                continue
            searched = True
            mode = "vector" if o.mode == "auto" else o.mode
            auto = mode == "vector" and o.mode == "auto" and o.min_similarity is None
            req = {"text": q, "entity_types": ["entity"], "retrieval_mode": mode}
            if o.min_similarity is not None:
                req["min_similarity"] = o.min_similarity
            elif auto:
                req["min_similarity"] = POOL
            filters = metadata_scope(o, scoped, ids)
            if filters:
                req["metadata_filters"] = filters
            page = 1
            raw = {}
            size = max(o.limit, CANDIDATES) if auto else 50
            while True:
                result = await client.search(req, page=page, page_size=size)
                for hit in result.results:
                    i = allowed.get(hit.file_path)
                    if i is None:
                        continue
                    raw.setdefault(i, hit.score)
                if len(result.results) < size or len(raw) >= size or page * size >= len(ids):
                    break
                page += 1
            if auto:
                hits = await lex.refine(q, o.term, raw, byid, size)
            else:
                hits = {
                    i: {"via": "bm-" + mode, "term": q, "score": round(s, 6)}
                    for i, s in raw.items()
                }
            for i, how in hits.items():
                if auto and CHINESE.search(q):
                    how["review_required"] = True
                matches.setdefault(i, how)
        if (
            o.mode == "auto"
            and not pinned
            and not matches
            and not weak
            and o.min_similarity is None
            and not searched
        ):
            for hint in o.term:
                if CHINESE.search(hint):
                    for i, h in lex.chinese(hint, byid, o.limit).items():
                        weak.setdefault(i, h)
        for i, v in weak.items():
            matches.setdefault(i, v)
    return finish(root, m, byid, matches, o, ids)


def run(home, root, uid, requests, force=False, serve=None, cancelled=None):
    """Use one stock Basic Memory client per command or manual warm session."""
    from importlib.metadata import version

    need(version("basic-memory") == VERSION, "Expected Basic Memory " + VERSION)
    verify_model(home)
    state = state_dir(home, root, uid)
    state.mkdir(parents=True, exist_ok=True)
    version_file = state / "bpr.index"
    shelf = Shelf(root, uid)
    shelf.refresh(force=True)
    initial = shelf.digest
    os.chdir(state)
    env(home, root, state)
    from basic_memory.cli.commands.command_utils import run_with_cleanup
    from basic_memory.mcp.async_client import get_client
    from basic_memory.mcp.clients import ProjectClient, SearchClient

    async def work():
        from warm import lease

        if cancelled and cancelled():
            return
        async with get_client() as c:
            pc = ProjectClient(c)
            p = await pc.resolve_project("main")
            need(
                Path(p.path).resolve() == root / "notes",
                "Basic Memory path does not match the bound library.",
            )
            client = SearchClient(c, p.external_id)

            async def execute(tasks, full=False, first=False):
                with lease(state / "bpr.busy.lock") as owner:
                    need(owner, "Local index busy. Retry shortly.")
                    ts = time.perf_counter()
                    old = shelf.manifest["files"]
                    previous = shelf.digest
                    manifest, rows = shelf.refresh(force=not first and (full or not tasks))
                    original = shelf.digest
                    if first:
                        need(initial == original, "Library changed during startup. Retry.")
                    stats = native_stats(state)
                    change = None
                    stamp = version_file.read_text("ascii") if version_file.is_file() else None
                    if full or stamp != original or not healthy(stats, len(rows)):
                        append_only = (
                            stamp == previous
                            and previous is not None
                            and all(manifest["files"].get(f) == value for f, value in old.items())
                        )
                        rebuild = (
                            full
                            or not stamp
                            or not healthy(stats, stats.get("documents", -1))
                            or (
                                stamp != original
                                and not append_only
                                and stats.get("documents", 0) >= len(rows)
                            )
                        )
                        change = await pc.index(
                            p.external_id, force_full=rebuild, run_in_background=False
                        )
                        stats = native_stats(state)
                        need(
                            healthy(stats, len(rows)),
                            "Incomplete index. Run index --full after checking the library. "
                            + str(stats),
                        )
                        need(
                            fingerprint(root) == original
                            and not (root / ".v4-write.lock").exists(),
                            "Library changed during indexing. Retry.",
                        )
                        manifest, rows = shelf.refresh()
                        need(shelf.digest == original, "Library changed during indexing. Retry.")
                        atomic(version_file, original.encode("ascii"))
                    if shelf.search is None:
                        shelf.search = Lexicon(rows)
                    if first and serve is not None and rows:
                        hit = await client.search(
                            {
                                "text": "project experience and examples",
                                "entity_types": ["entity"],
                                "retrieval_mode": "vector",
                                "min_similarity": 0.0,
                            },
                            page_size=1,
                        )
                        need(hit.results, "Prewarm found no indexed notes. Check the vector index.")
                    elapsed = round((time.perf_counter() - ts) * 1000, 2)
                    items = []
                    unique = {}
                    for opt in tasks:
                        t = time.perf_counter()
                        if isinstance(opt, (str, dict)):
                            key = data(opt)
                        else:
                            key = data(
                                {
                                    k: v
                                    for k, v in vars(opt).items()
                                    if k not in ("library", "home", "cmd")
                                }
                            )
                        if key not in unique:
                            unique[key] = await query(
                                client, root, manifest, shelf.search, opt, shelf.excerpts
                            )
                        items.append(
                            {
                                "ms": round((time.perf_counter() - t) * 1000, 2),
                                "results": unique[key],
                            }
                        )
                    need(
                        not (root / ".v4-write.lock").exists() and fingerprint(root) == original,
                        "Library changed during search. Retry.",
                    )
                    return {
                        "engine": "basic-memory " + VERSION,
                        "model": MODEL,
                        "index": stats,
                        "changes": change,
                        "cache": {
                            "checked_files": shelf.changed,
                            "inventory": len(shelf.entries),
                            "prepare_ms": elapsed,
                            "unique_requests": len(unique),
                        },
                        "items": items,
                    }

            if cancelled and cancelled():
                return
            report = await execute(requests, force, first=True)
            if serve is None:
                return report
            return await serve(execute, report)

    return run_with_cleanup(work())
