# SPDX-License-Identifier: AGPL-3.0-or-later
"""Portable Markdown ledger. The portable storage schema is version 4."""

import hashlib
import json
import os
import re
import stat
import unicodedata
import uuid
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from urllib.parse import quote, unquote

ROLES = {
    "用户提问": "用户",
    "用户要求": "用户",
    "用户决定": "用户",
    "用户更正": "用户",
    "用户陈述": "用户",
    "Agent建议": "Agent",
    "Agent归纳": "Agent",
    "Agent说明": "Agent",
    "他人发言": "第三方",
    "资料摘记": "资料",
    "来源待核": "未知",
}
COMMIT = {"用户要求", "用户决定", "用户更正"}
NAMES = {
    "用户": "用户",
    "user": "用户",
    "本人": "用户",
    "我": "用户",
    "agent": "Agent",
    "ai": "Agent",
    "助手": "Agent",
    "assistant": "Agent",
    "source": "资料",
    "资料": "资料",
    "文档": "资料",
    "材料": "资料",
    "第三方": "第三方",
    "other": "第三方",
    "unknown": "未知",
    "未知": "未知",
}
KIND_ALIASES = {
    "question": "用户提问",
    "request": "用户要求",
    "decision": "用户决定",
    "correction": "用户更正",
    "statement": "用户陈述",
    "suggestion": "Agent建议",
    "summary": "Agent归纳",
    "explanation": "Agent说明",
    "third-party": "他人发言",
    "source": "资料摘记",
    "unknown": "来源待核",
}
DEFAULT_TYPES = {"资料摘记", "Agent归纳"}
DATE = re.compile(r"\d{4}-\d\d-\d\d")
INSTANT = re.compile(
    r"\d{4}-\d\d-\d\dT(?:[01]\d|2[0-3]):[0-5]\d(?::[0-5]\d(?:\.\d{1,6})?)?(?:Z|[+-]\d\d:[0-5]\d)"
)
ORIGINAL = "\n\n## 原文与依据\n\n"
TOP = "## Retrieval summary · Agent\n\n"
BAD_NAME = re.compile(r"^(?:con|aux|nul|prn|com\d|lpt\d|node_modules|vendor)(?:\.|$)", re.I)
UTC = timezone.utc


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def string(s):
    return isinstance(s, str) and s.strip() and not re.search(r"[\x00-\x1f\x7f]", s)


def norm(s):
    return " ".join(unicodedata.normalize("NFKC", s).casefold().split())


def sha(b):
    return hashlib.sha256(b).hexdigest()


def data(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def obj(pairs):
    d = {}
    for k, v in pairs:
        need(k not in d, "Duplicate field " + k)
        d[k] = v
    return d


def loads(s):
    return json.loads(s, object_pairs_hook=obj)


def read(p):
    return loads(p.read_text("utf-8-sig"))


def now():
    return datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def zone(s):
    if s == "Z":
        return UTC
    need(re.fullmatch(r"[+-]\d\d:[0-5]\d", s), "Specify the timezone as ±HH:MM or Z.")
    n = int(s[1:3]) * 60 + int(s[4:])
    need(n <= 840, "Invalid timezone offset.")
    return timezone(timedelta(minutes=n if s[0] == "+" else -n))


@lru_cache(maxsize=16384)
def stamp(s, z="+08:00", end=False):
    need(string(s), "Missing timestamp.")
    if DATE.fullmatch(s):
        dt = datetime.combine(date.fromisoformat(s), datetime.min.time(), tzinfo=zone(z))
        if end:
            dt += timedelta(days=1, microseconds=-1)
    else:
        need(INSTANT.fullmatch(s), "Expected a date or ISO timestamp with time zone. Got " + s)
        zone("Z" if s.endswith("Z") else s[-6:])
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
    return dt.timestamp()


def component(s):
    need(
        string(s)
        and s == s.strip()
        and not s.startswith(".")
        and not s.endswith(".")
        and not re.search(r'[/\\:*?"<>|#%()\[\]]', s)
        and not BAD_NAME.match(s),
        "Nonportable path component " + repr(s),
    )
    return s


def identifier(s):
    need(string(s) and re.fullmatch("[a-zA-Z0-9][a-zA-Z0-9_.-]{0,95}", s), "Invalid ID")
    return component(s)


def plain(p, folder=False):
    try:
        info = p.lstat()
    except FileNotFoundError:
        raise ValueError("Missing file " + str(p)) from None
    need(
        not (getattr(info, "st_file_attributes", 0) & 0x400)
        and (
            stat.S_ISDIR(info.st_mode)
            if folder
            else stat.S_ISREG(info.st_mode) and info.st_nlink == 1
        ),
        "Expected a regular, independent file or folder without links or reparse points " + str(p),
    )
    return p


def local(root, relative):
    parts = relative.split("/")
    p = root
    for i, t in enumerate(parts):
        p = p / component(t)
        plain(p, i < len(parts) - 1)
    need(p.resolve().is_relative_to(root.resolve()), "Path escapes its root.")
    return p


def encode(h, body):
    return (
        "---\n"
        + "".join(k + ": " + data(v) + "\n" for k, v in h.items())
        + "---\n\n"
        + body.strip()
        + "\n"
    ).encode()


def parse(b):
    t = b.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
    need(t.startswith("---\n") and "\n---\n" in t, "Missing Markdown front matter.")
    head, body = t[4:].split("\n---\n", 1)
    fields = []
    for ln in head.splitlines():
        if not ln.strip() or ln.startswith("#"):
            continue
        key, sep, value = ln.partition(":")
        need(sep and re.fullmatch("[a-z][a-z0-9_]*", key), "Use one property per line.")
        fields.append((key, loads(value)))
    return obj(fields), body.strip()


def mdlink(label, path):
    return "[" + label + "](" + quote(path, safe="/._-") + ")"


def note(h, summary, body):
    need(
        string(summary) and len(re.findall("[a-zA-Z]{2,}", summary)) >= 4 and len(summary) <= 800,
        "Provide an English retrieval summary of at least four words and at most 800 characters.",
    )
    need(isinstance(body, str) and body.strip(), "Missing original or record body.")
    h = {
        **h,
        "permalink": "records/" + h["id"].lower().replace("_", "-").replace(".", "-"),
        "summary_by": "Agent",
    }
    return encode(h, TOP + summary + ORIGINAL + body)


def unpack(b):
    h, body = parse(b)
    s, sep, original = body.partition(ORIGINAL)
    need(
        s.startswith(TOP) and sep and original and h["summary_by"] == "Agent",
        "Missing separation between the retrieval summary and original.",
    )
    return dict(h, summary=s[len(TOP) :], body=original, file="notes/" + h["id"] + ".md")


def transcript(b):
    if not b.startswith((b"---\n", b"---\r\n")):
        return None
    header = b.replace(b"\r\n", b"\n").split(b"\n---\n", 1)[0]
    if b'doc_type: "' + "原话".encode() + b'"' not in header:
        return None
    h, t = parse(b)
    for k in (
        "source_id",
        "origin",
        "locator",
        "speaker",
        "speaker_name",
        "recorder",
        "time_basis",
    ):
        need(string(h[k]), "Quotation missing " + k)
    need(h["speaker"] in {"用户", "Agent", "第三方", "未知"} and t, "Missing speaker or quotation.")
    need(INSTANT.fullmatch(h["recorded_at"]), "Recording timestamp requires a timezone.")
    stamp(h["recorded_at"])
    if h["event_at"] is not None:
        stamp(h["event_at"])
    return {**h, "body": t}


def verify_voice(r, raws):
    sp, kind = r["speaker"], r["type"]
    need(ROLES.get(kind) == sp, "Speaker and record type disagree.")
    name = norm(r["speaker_name"])
    need(
        NAMES.get(name, "Agent" if name == "codex" else sp) == sp,
        "Name conflicts with speaker role.",
    )
    if sp == "用户":
        need(r["status"] == kind[2:], "User record type and status disagree.")
    elif sp == "未知":
        need(r["status"] == "待核实", "Unknown sources require unverified status.")
    else:
        need(
            not re.search("用户.{0,3}(?:同意|采纳|要求|决定|确认)", r["status"]),
            "Only a user record may assert adoption.",
        )
    if kind == "Agent建议":
        need(r["status"] == "建议", "A suggestion must retain its original status.")
    if sp in ("用户", "第三方") or kind == "Agent建议":
        need(r["verbatim"] is True, "Verbatim evidence required.")
    if r.get("verbatim"):
        need(len(r["source"]) == 1, "A quotation must have exactly one source.")
        src = raws.get(r["source"][0]["file"])
        need(
            src
            and all(
                src[k] == r[k]
                for k in ("body", "speaker", "speaker_name", "event_at", "time_basis")
            ),
            "Speaker, words or time differ from the registered source.",
        )
    intent = r.get("intent_quote")
    if kind in COMMIT:
        need(
            string(intent)
            and intent in r["body"]
            and not re.search("[?？]", r["body"])
            and not re.search(r"[吗么呢][。！!]?\s*$", r["body"]),
            "Quote the actual decision. A question cannot establish consent.",
        )
    else:
        need(not intent, "This record type cannot assert intent_quote.")
    a = r.get("acceptance")
    if r["adopts"]:
        need(
            kind in COMMIT and string(a) and a in intent,
            "The accepted scope must be a continuous excerpt of the user statement.",
        )
        neg = r"未|没|不|拒|否|取消|暂缓|搁置|撤回|再说|再议|待定|考虑|试试|试用|如果|假设|暂时|或许|可能|仅供|是否|再看看|先别|别用|放弃|\b(?:not|no|never|decline|reject|maybe|if|trial|don.t|won.t)\b"
        positive = r"同意|采纳|采用|批准|接受|确定|就按|就做|加进去|落实|按此|决定|确认执行|\b(?:approve|accept|adopt|agreed?|proceed)\b"
        need(
            not re.search(neg, r["body"], re.I) and re.search(positive, intent, re.I),
            "Possible refusal, trial or ambiguity. Preserve the quote without adoption.",
        )
    else:
        need(not a, "An acceptance scope requires a linked proposal.")


def validate(rows, raws, names):
    ids, chains, used, origin, links = {}, {}, set(), {}, set()
    source_ids = [r["source_id"] for r in raws.values()]
    need(len(set(source_ids)) == len(source_ids), "Duplicate quotation source ID.")
    for r in rows:
        for k in (
            "id",
            "series",
            "project",
            "title",
            "revision",
            "type",
            "status",
            "recorder",
            "time_basis",
            "speaker",
            "speaker_name",
        ):
            need(string(r[k]), "Record missing " + k)
        i = identifier(r["id"])
        identifier(r["series"])
        component(r["project"])
        need(i not in ids and i not in source_ids, "Duplicate ID " + i)
        need(r["permalink"] not in links, "Duplicate permalink.")
        links.add(r["permalink"])
        ids[i] = r
        chains.setdefault(r["series"], []).append(r)
        need(type(r["version"]) is int and r["version"] > 0, "Invalid version.")
        need(
            INSTANT.fullmatch(r["recorded_at"]),
            "Use a precise recorded_at timestamp including timezone.",
        )
        for k in ("recorded_at", "event_at", "valid_from", "valid_until", "as_of"):
            if r.get(k) is not None:
                stamp(r[k])
        start = r["valid_from"] or r["event_at"]
        if r["valid_until"] and start:
            need(stamp(start) < stamp(r["valid_until"]), "Empty or reversed validity interval.")
        need(
            isinstance(r["adopts"], list) and len(set(r["adopts"])) == len(r["adopts"]),
            "Duplicate adoption ID.",
        )
        need(
            isinstance(r.get("aliases", []), list) and all(string(x) for x in r.get("aliases", [])),
            "Invalid aliases.",
        )
        need(isinstance(r["source"], list) and r["source"], "Missing source.")
        seen = set()
        for ref in r["source"]:
            f = ref["file"]
            need(
                f in names and "/原件/" in f and f not in seen and string(ref["locator"]),
                "Unknown or duplicate source " + f,
            )
            seen.add(f)
            used.add(f)
            src = raws.get(f)
            if src:
                need(ref["locator"] == src["locator"], "Quotation location mismatch.")
                for k in ("origin", "source_id"):
                    need(ref.get(k, src[k]) == src[k], "Quotation source mismatch.")
                    ref[k] = src[k]
            org = ref["origin"]
            need(
                string(org) and not re.match(r"^(?:[A-Za-z]:[\\/]|file:|[/\\])", org),
                "Absolute source paths are not permitted.",
            )
            if ref.get("date") is not None:
                stamp(ref["date"])
            desc = (org, ref.get("date"))
            need(origin.setdefault(f, desc) == desc, "Conflicting origins for the same file.")
        for f in r.get("examples", []):
            need(f in names and "/示例/" in f, "Missing example " + f)
            used.add(f)
        verify_voice(r, raws)
        if not r.get("verbatim"):
            prose = re.sub(r"\x60\x60\x60[\s\S]*?\x60\x60\x60|\x60[^\x60\n]*\x60", "", r["body"])
            for m in re.finditer(r"\]\(([^)#]+)(?:#[^)]*)?\)", prose):
                url = unquote(m[1])
                if re.match(r"^(?:https?:|mailto:)", url):
                    continue
                import posixpath

                target = posixpath.normpath(posixpath.join("notes", url))
                need(target in names, "Broken or out-of-scope link " + url)
        r.update(adopted_by=[], superseded_by=None)
    for series, group in chains.items():
        prev = None
        for n, r in enumerate(sorted(group, key=lambda x: x["version"]), 1):
            need(
                n == r["version"] and r["supersedes"] == (prev["id"] if prev else None),
                "Version conflict or branch in " + series,
            )
            if prev:
                need(
                    all(prev[k] == r[k] for k in ("project", "type", "speaker", "speaker_name")),
                    "Revisions must preserve role, speaker, project and type.",
                )
                need(
                    stamp(prev["recorded_at"]) <= stamp(r["recorded_at"]),
                    "Recording time cannot move backwards.",
                )
                prev["superseded_by"] = r["id"]
            prev = r
    for r in rows:
        for i in r["adopts"]:
            a = ids.get(i)
            need(
                a and a["type"] == "Agent建议" and r["project"] == a["project"],
                "Invalid adoption target.",
            )
            if a["event_at"] and r["event_at"]:
                need(
                    stamp(r["event_at"], end=True) >= stamp(a["event_at"]),
                    "Adoption predates the suggestion.",
                )
            a["adopted_by"].append(r["id"])
    need(used == {f for f in names if f.startswith("资料/")}, "Unreferenced source or example.")
    return ids


def inventory(root):
    """Use directory metadata to locate changes. Never follow a reparse point."""
    files = {}
    stack = ["notes", "资料"]
    for folder in stack:
        plain(root / folder, True)
    while stack:
        folder = stack.pop()
        with os.scandir(root / folder) as listing:
            for ent in listing:
                name = folder + "/" + ent.name
                s = ent.stat(follow_symlinks=False)
                need(
                    not (getattr(s, "st_file_attributes", 0) & 0x400)
                    and not stat.S_ISLNK(s.st_mode),
                    "Links are not allowed inside the library " + name,
                )
                if stat.S_ISDIR(s.st_mode):
                    need(
                        folder.count("/") < 2 and folder != "notes",
                        "Unexpected directory structure " + name,
                    )
                    stack.append(name)
                elif ent.name not in (".DS_Store", "Thumbs.db", "desktop.ini"):
                    need(stat.S_ISREG(s.st_mode), "Unsupported file type " + name)
                    files[name] = (s.st_mtime_ns, s.st_size, s.st_ctime_ns, s.st_ino, s.st_nlink)
    return files


def _mirror(row):
    # Validation reconstructs graph edges and normalizes reference attributes.
    # Mutating an older accepted snapshot would make failed reloads unsafe.
    return dict(row, source=[dict(x) for x in row["source"]])


def load(
    root,
    extra=None,
    full=True,
    expect=None,
    *,
    entries=None,
    reused=None,
    collect=None,
    excerpts=None,
):
    plain(root, True)
    m = read(plain(root / "vault.json"))
    need(
        m["schema"] == 4 and str(uuid.UUID(m["library_id"])) == m["library_id"],
        "Unsupported library. Expected storage schema 4.",
    )
    if expect:
        need(
            m["library_id"] == expect,
            "Library ID changed. Verify the drive and rebind deliberately.",
        )
    files = m["files"]
    if full:
        actual = set(inventory(root) if entries is None else entries)
        need(
            set(files) == actual,
            "Unregistered or missing files " + str(sorted(set(files) ^ actual)[:4]),
        )
    extra = extra or {}
    need(not files.keys() & extra.keys(), "Refusing to overwrite an existing file.")
    names = set(files) | set(extra)
    need(
        len(names) == len({norm(f) for f in names}),
        "File names collide after Unicode or case normalization.",
    )
    rows = []
    raws = {}
    for f in sorted(names):
        for t in f.split("/"):
            component(t)
        page = f.startswith("notes/")
        need(
            (page and f.count("/") == 1 and f.endswith(".md"))
            or (
                f.startswith("资料/") and f.count("/") == 3 and f.split("/")[2] in ("原件", "示例")
            ),
            "Invalid manifest path.",
        )
        if not full and not page and not (f.endswith(".md") and "/原件/" in f):
            continue
        if reused is not None and f in reused:
            old = reused[f]
            if page:
                rows.append(_mirror(old))
            elif old is not None:
                raws[f] = old
            if collect is not None:
                collect[f] = old
            continue
        # A full scan has checked every directory. Recheck file type and
        # hardlinks when opening a changed file, even on the Windows fast path.
        b = extra[f] if f in extra else (plain(root / f) if full else local(root, f)).read_bytes()
        if f in files:
            need(sha(b) == files[f], "Fingerprint mismatch. Keep existing versions immutable " + f)
        cached = None
        if page:
            r = unpack(b)
            need(f == r["file"], "Record ID and filename disagree.")
            rows.append(r)
            cached = r
        elif "/原件/" in f and f.endswith(".md"):
            src = transcript(b)
            if src:
                raws[f] = src
            cached = src
        if collect is not None:
            collect[f] = cached
        if excerpts is not None and not page and cached is None:
            excerpts.add(f, b)
    ids = validate(rows, raws, names)
    m["files"] = {**files, **{k: sha(v) for k, v in extra.items()}}
    return m, ids


class Excerpts:
    """Batch identifiers may occur only in code or in the attached proof."""

    LIMIT = 8 * 1024 * 1024

    def __init__(self):
        self.text = {}
        self.used = 0

    def add(self, name, b):
        if len(b) > 2 * 1024 * 1024 or b"\0" in b:
            self.text[name] = ""
            return
        if self.used + len(b) <= self.LIMIT:
            text = norm(b.decode("utf-8-sig", "replace"))
            self.used += len(b)
            self.text[name] = text


class Shelf:
    """One process, one bound root. Never trust cached bytes as final evidence."""

    def __init__(self, root, uid):
        self.root = root
        self.uid = uid
        self.digest = None
        self.entries = {}
        self.parsed = {}
        self.manifest = {"files": {}}
        self.rows = {}
        self.search = None
        self.excerpts = Excerpts()
        self.changed = 0

    def refresh(self, force=False):
        root = plain(self.root, True)
        need(not (root / ".v4-write.lock").exists(), "Write in progress. Retry shortly.")
        content = plain(root / "vault.json").read_bytes()
        digest = sha(content)
        entries = inventory(root)
        if not force and self.digest == digest:
            # Touched files, including attachments, must still match their hashes.
            need(self.entries.keys() == entries.keys(), "File inventory changed. Run check.")
            self.changed = 0
            if self.entries != entries:
                for f, s in entries.items():
                    if self.entries.get(f) != s:
                        need(
                            sha(local(root, f).read_bytes()) == self.manifest["files"][f],
                            "Fingerprint mismatch for " + f,
                        )
                        self.changed += 1
                self.entries = entries
            return self.manifest, self.rows
        current = loads(content.decode("utf-8-sig"))
        need(current["library_id"] == self.uid, "Library ID changed. Ignoring the cache.")
        identical = {}
        previous = self.manifest["files"]
        if not force:
            for f, s in entries.items():
                if (
                    self.entries.get(f) == s
                    and previous.get(f) == current["files"].get(f)
                    and f in self.parsed
                ):
                    identical[f] = self.parsed[f]
        collected = {}
        excerpts = Excerpts()
        for f in identical:
            if f in self.excerpts.text:
                excerpts.text[f] = self.excerpts.text[f]
                excerpts.used += entries[f][1] if self.excerpts.text[f] else 0
        manifest, rows = load(
            root,
            expect=self.uid,
            entries=entries,
            reused=identical,
            collect=collected,
            excerpts=excerpts,
        )
        need(
            current == manifest
            and sha(plain(root / "vault.json").read_bytes()) == digest
            and not (root / ".v4-write.lock").exists(),
            "Library changed during read. Retry.",
        )
        self.manifest, self.rows, self.parsed = manifest, rows, collected
        self.entries, self.digest = entries, digest
        self.changed = len(entries) - len(identical)
        self.excerpts = excerpts
        self.search = None
        return manifest, rows


def view(ids, o):
    z = o.tz
    zone(z)
    for key in ("project", "focus", "kind", "speaker", "on", "start", "to", "as_of"):
        value = getattr(o, key)
        need(value is None or string(value), "Empty filter " + key)
    need(
        not (o.on and (o.start or o.to)) and (not o.on or DATE.fullmatch(o.on)),
        "Use --on with a single date and no additional range.",
    )
    need(
        not (o.unknown and (o.on or o.start or o.to)),
        "--unknown cannot be combined with a date range.",
    )
    need(not (o.history and o.as_of), "Choose either --history or --as-of.")
    a, b = o.on or o.start, o.on or o.to
    lo = stamp(a, z) if a else float("-inf")
    hi = stamp(b, z, True) if b else float("inf")
    need(lo <= hi, "Reversed date range.")
    at = stamp(o.as_of, z, True) if o.as_of else datetime.now(UTC).timestamp()
    sp = norm(o.speaker or "")
    role = NAMES.get(sp)
    kind = KIND_ALIASES.get(norm(o.kind or ""), o.kind)
    if kind:
        stored = {norm(v): v for v in ROLES}
        kind = stored.get(norm(kind))
        need(kind, "Unknown --kind. Use a stored type or one of: " + ", ".join(KIND_ALIASES))

    def started(r):
        if o.as_of and o.time == "recorded" and stamp(r["recorded_at"]) > at:
            return False
        # Backdated effect must never put a speaker's future words in an earlier view.
        if (
            (r["verbatim"] or r["adopts"])
            and r["event_at"]
            and stamp(r["event_at"], z, bool(o.as_of)) > at
        ):
            return False
        s = r["valid_from"] or r["event_at"]
        if not s:
            return not o.as_of or o.time == "recorded"
        return stamp(s, z, bool(o.as_of and not r["valid_from"])) <= at

    known = {i: r for i, r in ids.items() if started(r)}
    heads = {}
    for r in known.values():
        heads[r["series"]] = max(heads.get(r["series"], 0), r["version"])
    active = {
        i
        for i, r in known.items()
        if r["version"] == heads[r["series"]]
        and (not r["valid_until"] or stamp(r["valid_until"], z) > at)
    }
    uncertain = set()
    if o.as_of and o.time == "event":
        uncertain = {
            r["series"]
            for r in ids.values()
            if not r["event_at"]
            and not r["valid_from"]
            and r["version"] > heads.get(r["series"], 0)
        }
    result = []
    for i, item in ids.items():
        if not o.history and i not in active:
            continue
        if o.project and norm(o.project) != norm(item["project"]):
            continue
        if sp and (role != item["speaker"] if role else sp != norm(item["speaker_name"])):
            continue
        if kind and norm(kind) != norm(item["type"]):
            continue
        if not (o.all or sp or o.kind or o.unconfirmed) and item["type"] not in DEFAULT_TYPES:
            continue
        t = item[o.time + "_at"]
        if (a or b) and (not t or stamp(t, z) < lo or stamp(t, z, True) > hi):
            continue
        if o.unknown and t:
            continue
        r = item.copy()
        if o.as_of:
            r["adopted_by"] = [x for x in r["adopted_by"] if x in known]
            r["adopts"] = [x for x in r["adopts"] if x in known]
            if not r["adopts"]:
                r["acceptance"] = None
            if uncertain and (
                r["series"] in uncertain
                or any(ids[x]["series"] in uncertain for x in r["adopted_by"])
            ):
                r["timeline_warning"] = (
                    "An undated revision exists. Check chain and --time recorded before inferring adoption."
                )
            if r["superseded_by"] not in known:
                r["superseded_by"] = None
        accepted = [x for x in r["adopted_by"] if x in active and ids[x]["series"] not in uncertain]
        if item["series"] in uncertain:
            accepted = []
        if o.unconfirmed and (r["type"] != "Agent建议" or accepted):
            continue
        r["active_adoptions"] = accepted
        r["active"] = i in active
        result.append(r)
    return sorted(
        result,
        key=lambda r: (
            stamp(r[o.time + "_at"], z) if r[o.time + "_at"] else float("-inf"),
            r["version"],
        ),
        reverse=True,
    )
