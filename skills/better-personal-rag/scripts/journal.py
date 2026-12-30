# SPDX-License-Identifier: AGPL-3.0-or-later
"""Plain Markdown for the optional notes window. No bindings, indexing service or sidecars."""

import codecs
import os
import re
import stat
import tempfile
import unicodedata
from collections import Counter
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import folder
from ledger import need, sha

INVALID = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
DEVICE = re.compile(r"(?i)^(?:con|prn|aux|nul|conin\$|conout\$|(?:com|lpt)[0-9¹²³]) *(?:\.|$)")
TAG = re.compile(r"(?<![\w/#])#([^\W_][\w-]{0,49})(?![\w-])")
WIKI = re.compile(r"\[\[([^][|\n]{1,180})(?:\|[^][\n]{1,180})?\]\]")
INLINE = re.compile(r"\x60[^\x60\n]*\x60")
FENCE = re.compile(r"^ {0,3}(\x60{3,}|~{3,})")
HEADING = re.compile(r"^ {0,3}#{1,6}\s+")


class Conflict(ValueError):
    """The selected note changed on disk. Leave both versions intact."""


@dataclass(frozen=True, slots=True)
class Page:
    name: str
    text: str
    digest: str = ""
    newline: str = "\n"
    bom: bool = False


@dataclass(frozen=True, slots=True)
class Card:
    title: str
    preview: str
    modified: float
    tags: tuple
    links: tuple


def safe_line(line):
    return not folder.SENSITIVE.search(unicodedata.normalize("NFKC", line))


def headline(text, fallback=""):
    first = text[:300].split("\n", 1)[0].strip()
    title = HEADING.sub("", first).strip()
    return title[:100] if title and safe_line(title) else fallback


def analyze(text, name, modified):
    tags, links = {}, {}
    fence = preview = ""
    title = headline(text, Path(name).stem)
    for i, line in enumerate(text.split("\n")):
        if m := FENCE.match(line):
            marker = m[1]
            if not fence:
                fence = marker
            elif marker.startswith(fence) and not line[m.end():].strip():
                fence = ""
            continue
        if fence or not line.strip() or len(line) > 4096:
            continue
        if i and not preview and safe_line(line[:300]):
            preview = line.strip()[:120]
        line = INLINE.sub("", line)
        for match in WIKI.finditer(line):
            if len(links) < 200 and safe_line(match[1]):
                links[match[1].strip()] = None
        for match in TAG.finditer(line):
            if len(tags) < 100 and safe_line(match[1]):
                tags[match[1].casefold()] = None
    return Card(title, preview, modified, tuple(tags), tuple(links))


def aliases(cards):
    # Resolve references only against known pages. Never open a path from note text.
    result = {}
    for name, card in cards.items():
        path = Path(name)
        for key in (name, path.with_suffix("").as_posix(), path.stem, path.name, card.title):
            key = key.casefold()
            result[key] = name if result.get(key, name) == name else None
    return result


def related(cards, name):
    names = aliases(cards)
    outgoing = {}
    incoming = []
    for other, card in cards.items():
        for target in card.links:
            dest = names.get(target.casefold())
            if not dest or dest == other:
                continue
            if other == name:
                outgoing[dest] = None
            if dest == name:
                incoming.append(other)
                break
    return list(outgoing), incoming


def valid(part):
    return (part and len(part) <= 255 and not INVALID.search(part) and not DEVICE.match(part)
            and not part.endswith((" ", ".")) and not folder.excluded(part))


def stem_for(text):
    stem = INVALID.sub(" ", headline(text))
    stem = " ".join(stem.split()).strip(" .")[:55].rstrip(" .")
    return stem if valid(stem + ".md") and stem else "Note"


def _replace(temp, path):
    if os.name == "nt":
        # ReplaceFile preserves the destination's ACL, unlike a delete and rename.
        import ctypes
        if not ctypes.windll.kernel32.ReplaceFileW(str(path), str(temp), None, 0, None, None):
            raise ctypes.WinError()
    else:
        os.replace(temp, path)


def _create(temp, path, raw):
    if os.name == "nt":
        os.rename(temp, path)  # Windows refuses an existing destination.
        return
    try:
        os.link(temp, path)
    except FileExistsError:
        raise
    except OSError:
        # FAT volumes may not support links. Use exclusive creation there too.
        with open(path, "xb", opener=_private) as out:
            try:
                out.write(raw)
                out.flush()
                os.fsync(out.fileno())
            except OSError:
                if os.path.samestat(path.lstat(), os.fstat(out.fileno())):
                    path.unlink()
                raise


def _private(path, flags):
    return os.open(path, flags, 0o600)


def permitted(text):
    return not folder.CREDENTIAL.search(unicodedata.normalize("NFKC", text))


class Book:
    def __init__(self, root):
        self.root = folder.selected(str(root))
        self.identity = self.root.stat()

    def check(self):
        root = folder.selected(str(self.root))
        need(os.path.samestat(self.identity, root.stat()), "Folder changed.")

    def _path(self, name):
        self.check()
        parts = name.split("/")
        need(all(valid(s) for s in parts) and name.lower().endswith((".md", ".markdown")),
             "Invalid note path.")
        path = self.root.joinpath(*parts)
        need(path.is_relative_to(self.root), "Outside folder.")
        if len(parts) > 1:
            need(folder.selected(str(path.parent)) == path.parent, "Folder changed.")
        return path

    def scan(self, progress=None, cancel=None):
        self.check()
        skipped, cards = Counter(), {}
        for path in folder.documents(self.root, skipped):
            if cancel and cancel():
                return None
            name = path.relative_to(self.root).as_posix()
            if not all(valid(s) for s in name.split("/")):
                continue
            note = folder.read_note(path, skipped, snapshot=True)
            if note is not None and permitted(note[0]):
                cards[name] = analyze(note[0], name, note[2].st_mtime)
                n = len(cards)
                if progress and (n == 12 or n % 256 == 0):
                    self.check()
                    progress(n, cards.copy() if n == 12 else None)
        self.check()
        return cards

    def open(self, name):
        path = self._path(name)
        note = folder.read_note(path, Counter(), snapshot=True)
        need(note is not None and permitted(note[0]), "This note cannot be opened.")
        text, raw, _ = note
        nl = re.search(rb"\r\n?|\n", raw)
        return Page(name, text, sha(raw), nl[0].decode() if nl else "\n", raw.startswith(codecs.BOM_UTF8))

    def new(self, subdir=""):
        parent = subdir + "/" if subdir else ""
        self._path(parent + "note.md")
        return Page(parent, "")

    def today(self, day=None):
        day = date.fromisoformat(day or date.today().isoformat()).isoformat()
        name = day + ".md"
        return self.open(name) if os.path.lexists(self._path(name)) else Page(name, "# " + day + "\n\n")

    def available(self, text, parent):
        stem = stem_for(text)
        for i in range(1, 10001):
            name = parent + stem + (f" {i}" if i > 1 else "") + ".md"
            if not os.path.lexists(self._path(name)):
                return name
        raise Conflict("Please choose another title.")

    def _verify(self, path, page):
        if not page.digest:
            if os.path.lexists(path):
                raise Conflict("Name taken.")
            return
        note = folder.read_note(path, Counter(), snapshot=True)
        if note is None or sha(note[1]) != page.digest:
            raise Conflict("Changed or deleted.")
        mode = stat.S_IMODE(note[2].st_mode)
        need(mode & 0o222 and os.access(path, os.W_OK), "Read-only file.")
        return mode & 0o777

    def save(self, page, text):
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        need(text.strip() and len(text) <= folder.MAX_BYTES, "Empty or too long.")
        raw = (codecs.BOM_UTF8 if page.bom else b"") + text.replace("\n", page.newline).encode()
        need(len(raw) <= folder.MAX_BYTES and not folder.UNSAFE.search(text)
             and not folder.RESTRICTED.search(text) and permitted(text), "Cannot save this content.")
        name = page.name
        if not name or name.endswith("/"):
            name = self.available(text, name)
        path = self._path(name)
        parent = path.parent.stat()
        self._verify(path, page)
        fd, tmp = tempfile.mkstemp(prefix=".bpr-", suffix=".tmp", dir=path.parent)
        temp = Path(tmp)
        identity = os.fstat(fd)
        try:
            with os.fdopen(fd, "wb") as out:
                out.write(raw)
                out.flush()
                os.fsync(out.fileno())
            path = self._path(name)
            need(os.path.samestat(parent, path.parent.stat()) and os.path.samestat(identity, temp.lstat()),
                 "Directory changed.")
            mode = self._verify(path, page)
            if page.digest:
                if os.name != "nt":
                    temp.chmod(mode)
                _replace(temp, path)
            else:
                try:
                    _create(temp, path, raw)
                except FileExistsError as e:
                    raise Conflict("Name taken.") from e
        finally:
            try:
                if os.path.samestat(identity, temp.lstat()):
                    temp.unlink()
            except FileNotFoundError:
                pass
        return Page(name, text, sha(raw), page.newline, page.bom)
