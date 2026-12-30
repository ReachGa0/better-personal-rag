# SPDX-License-Identifier: AGPL-3.0-or-later
"""Read-only lookup in a caller-selected folder of unregistered Markdown notes."""

import os
import re
import stat
import unicodedata
from bisect import insort
from collections import Counter
from pathlib import Path

from intake import CREDENTIAL, EXCLUDED_SOURCE, RESTRICTED, SENSITIVE
from ledger import need, plain, string

MAX_BYTES = 2 * 1024 * 1024
UNSAFE = re.compile(
    r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u202a-\u202e\u2066-\u2069\ud800-\udfff]"
    r"|-----BEGIN [^\n]{0,80}PRIVATE KEY",
    re.I,
)


def linked_or_hidden(info):
    return stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & (
        stat.FILE_ATTRIBUTE_REPARSE_POINT | stat.FILE_ATTRIBUTE_HIDDEN | stat.FILE_ATTRIBUTE_OFFLINE
    )


def excluded(name):
    name = unicodedata.normalize("NFKC", name)
    return (
        not string(name) or UNSAFE.search(name) or name.startswith(".") or name.casefold() == "node_modules"
        or EXCLUDED_SOURCE.search(name) or SENSITIVE.search(name)
    )


def managed(path):
    for filename in ("vault.json", ".v4-write.lock"):
        try:
            (path / filename).lstat()
        except FileNotFoundError:
            continue
        return True
    return False


def selected(folder, *, library=False):
    need(string(folder), "Name a folder of Markdown notes.")
    path = Path(folder).absolute()
    try:
        # Check every component before resolving, including parents of the chosen root.
        for part in (*reversed(path.parents), path):
            plain(part, True)
        root = path.resolve(strict=True)
        need(root != root.parent and not excluded(root.name), "Invalid folder.")
        need(not linked_or_hidden(root.lstat()), "Hidden folder.")
        inside = any(managed(p) for p in (root, *root.parents) if not library or p != root)
    except (OSError, ValueError, RuntimeError):
        raise ValueError("Choose a readable, non-hidden notes folder without links.") from None
    need(not inside, "Managed library detected. Use --library PATH recall instead.")
    return root


def documents(root, skipped):
    pending = [root]
    while pending:
        directory = pending.pop()
        try:
            info = directory.lstat()
            if linked_or_hidden(info) or not stat.S_ISDIR(info.st_mode):
                skipped["excluded"] += 1
                continue
            if managed(directory):
                skipped["managed"] += 1
                continue
            with os.scandir(directory) as entries:
                for entry in entries:
                    if excluded(entry.name):
                        skipped["excluded"] += 1
                        continue
                    try:
                        info = entry.stat(follow_symlinks=False)
                    except OSError:
                        skipped["unreadable"] += 1
                        continue
                    if linked_or_hidden(info):
                        skipped["excluded"] += 1
                    elif stat.S_ISDIR(info.st_mode):
                        pending.append(Path(entry.path))
                    elif entry.name.lower().endswith((".md", ".markdown")):
                        yield Path(entry.path)
        except OSError:
            if directory == root:
                raise ValueError("Could not scan the selected folder.") from None
            skipped["unreadable"] += 1


def read_note(path, skipped, *, snapshot=False):
    # Inspect the actual descriptor as well as the directory entry. Limit the read
    # even if the file grows between the size check and the read.
    try:
        info = path.lstat()
        if linked_or_hidden(info) or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            skipped["excluded"] += 1
            return
        if info.st_size > MAX_BYTES:
            skipped["oversize"] += 1
            return
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
        with os.fdopen(os.open(path, flags | getattr(os, "O_BINARY", 0)), "rb") as source:
            opened = os.fstat(source.fileno())
            if not os.path.samestat(info, opened) or opened.st_nlink != 1:
                skipped["changed"] += 1
                return
            raw = source.read(info.st_size + 1)
            final = os.fstat(source.fileno())
        if (len(raw) != info.st_size or final.st_size != info.st_size
                or final.st_mtime_ns != info.st_mtime_ns or final.st_nlink != 1):
            skipped["changed"] += 1
            return
        text = raw.decode("utf-8-sig")
    except (OSError, UnicodeError):
        skipped["unreadable"] += 1
        return
    if UNSAFE.search(text) or RESTRICTED.search(text):
        skipped["excluded"] += 1
        return
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return (text, raw, final) if snapshot else text


def excerpt(line, position):
    # A credential label may be far outside the excerpt. Check it before cropping.
    # Keep the broader checks (e.g. email addresses) on a bounded window.
    if len(line) > 238 and CREDENTIAL.search(unicodedata.normalize("NFKC", line)):
        return None
    start = max(0, min(position - 40, len(line) - 238))
    end = start + 238
    if SENSITIVE.search(unicodedata.normalize("NFKC", line[max(0, start - 120):end + 120])):
        return None
    return ("…" if start else "") + line[start:end] + ("…" if end < len(line) else "")


def match_note(name, text, terms, brief):
    if any(not (term.search(name) or term.search(text)) for term, _ in terms):
        return None
    hit = dict(file=name, line=None)
    best = (0, 0, False)
    for i, line in enumerate(text.split("\n"), 1):
        found = []
        for term, whole in terms:
            if match := term.search(line):
                bounded = whole.search(line)
                found.append((bounded is not None, (bounded or match).start()))
        if not found:
            continue
        score = (
            len(found),
            sum(complete for complete, _ in found),
            bool(re.match(r"^ {0,3}#{1,6}\s", line)),
        )
        if score > best:
            best = score
            hit["line"] = i
            if not brief:
                hit["excerpt"] = excerpt(line, min(pos for _, pos in found))
            if best == (len(terms), len(terms), True):
                break
    return (-best[0], -best[1], -best[2], name.casefold(), name), hit


def search(o, brief, *, hide_credentials=False):
    need(1 <= o.limit <= 50, "Use a limit between 1 and 50.")
    need(
        1 <= len(o.terms) <= 6 and all(string(t) and len(t) <= 180 for t in o.terms),
        "Supply one to six nonblank terms of at most 180 characters each.",
    )
    root = selected(o.folder)
    flags = 0 if o.exact else re.I
    terms = []
    for t in dict.fromkeys(o.terms):
        literal = re.escape(t)
        # Prefer ERR_42 over ERR_420, including next to Chinese characters.
        whole = r"(?<![A-Za-z0-9_])" + literal + r"(?![A-Za-z0-9_])"
        terms.append((re.compile(literal, flags), re.compile(whole, flags)))
    results = []
    skipped = Counter()
    scanned = matched = 0
    for path in documents(root, skipped):
        text = read_note(path, skipped)
        if text is None:
            continue
        scanned += 1
        match = match_note(path.relative_to(root).as_posix(), text, terms, brief)
        if match and hide_credentials:
            # Only inspect candidates, before counting a hit. A filtered match must
            # not change any counter a caller could use to infer its presence.
            normalized = unicodedata.normalize("NFKC", text)
            if CREDENTIAL.search(normalized) or RESTRICTED.search(normalized) or UNSAFE.search(normalized):
                continue
        if match:
            matched += 1
            insort(results, match)
            if len(results) > o.limit:
                results.pop()
    return dict(
        engine="folder/literal", verified=False, scanned=scanned, skipped=skipped,
        matched=matched, results=[row for _, row in results],
    )
