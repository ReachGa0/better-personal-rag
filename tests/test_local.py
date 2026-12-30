# SPDX-License-Identifier: AGPL-3.0-or-later
"""Offline regression tests. Only temporary folders are written. No model required."""

import asyncio
import copy
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import uuid
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/better-personal-rag/scripts"))
import engine
import intake
import kb
import ledger as L
import retrieval
import bpr as setup
import warm


def args(*items):
    return kb.parser().parse_args(["recall", *items])


def draft():
    return dict(
        project="文本示例",
        topic="去除结尾换行",
        title="文本行保留尾部空格",
        title_en="Preserve spaces before a line break",
        summary_en="Remove only the newline and preserve trailing spaces in a plain text field.",
        revision="test-1",
        aliases=["尾部空格"],
        applies="输入为 LF 行尾。",
        steps=["精确删除换行。"],
        level="软件测试",
        observed="两个空格均保留。",
        limits="不适用于二进制文件。",
        event_at="2025-03-02",
        time_basis="示范日期",
        expected_version=0,
        proof=[dict(file="report.txt", first=1, last=1)],
        example=dict(file="trim.py", first=1, last=1, usage="传入以换行结束的字符串。"),
    )


def dialogue(i, kind, speaker, quote, at="2025-03-03T00:30:00+08:00"):
    return dict(
        project="测试对话",
        id=i,
        revision="v1",
        title="导出格式",
        title_en="Selecting an export format",
        summary_en="The discussion concerned a proposed export file format.",
        type=kind,
        expected_version=0,
        recorder="测试",
        message=dict(
            quote=quote,
            origin="示范材料",
            locator="第 1 行",
            source_id="source-" + i,
            speaker=speaker,
            speaker_name=speaker,
            event_at=at,
            time_basis="模拟记录",
        ),
    )


class TemporaryVault(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="Better Personal RAG ")
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name).resolve()
        self.root = self.dir / "移动 介质"
        self.root.mkdir()
        self.base = self.dir / "work"
        self.base.mkdir()
        self.draft = self.base / "draft.json"
        self.proof = self.base / "report.txt"
        self.proof.write_text("two trailing spaces preserved\n", "utf8")
        (self.base / "trim.py").write_text(
            "assert 'x  \\n'.removesuffix('\\n') == 'x  '  # RUN_077\n", "utf8"
        )
        self.uid = setup.initialize(self.root)["library_id"]
        self.shelf = L.Shelf(self.root, self.uid)

    def put(self, x):
        self.draft.write_text(L.data(x), "utf-8")

    def preview(self, x, manual=False):
        self.put(x)
        return intake.prepare(self.root, self.base, self.draft, manual, self.uid)[0]

    def commit(self, x, manual=False):
        info = self.preview(x, manual)
        return intake.persist(self.root, self.base, self.draft, manual, self.uid, info["token"])

    def recall(self, *words):
        m, rows = self.shelf.refresh()
        lex = retrieval.Lexicon(rows)
        return asyncio.run(engine.query(None, self.root, m, lex, args(*words), self.shelf.excerpts))

    def cli(self, *words, stdin=None):
        cmd = [
            sys.executable,
            "-I",
            "-B",
            "-X",
            "utf8",
            str(kb.HERE),
            "--home",
            str(self.dir / "not-configured"),
            "--library",
            str(self.root),
            *words,
        ]
        return subprocess.run(cmd, capture_output=True, input=stdin, timeout=30)


class NotesWorkspace(unittest.TestCase):
    """Only synthetic folders. No Tk display needed for the disk/metadata contract."""

    def setUp(self):
        import journal
        self.j = journal
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.root = self.base / "field notes"
        self.root.mkdir()
        self.book = journal.Book(self.root)

    def put(self, name, text):
        path = self.root / name
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(text.encode())
        return path

    def test_add_edit_and_move_preserve_only_markdown(self):
        first = self.book.save(self.book.new(), "# 学习笔记\n\nhello #学习")
        self.assertEqual(first.name, "学习笔记.md")
        second = self.book.save(self.book.new(), "# 学习笔记\n\nnext")
        self.assertNotEqual(first.name, second.name)
        updated = self.book.save(first, "New title\n")
        self.assertEqual(updated.name, first.name)
        self.assertEqual((self.root / first.name).read_bytes(), b"New title\n")
        moved = self.base / "on another drive"
        self.root.rename(moved)
        self.assertEqual({p.name for p in moved.iterdir()}, {first.name, second.name})
        self.assertEqual(self.j.Book(moved).open(first.name).text, "New title\n")

    def test_scan_first_batch_is_detached_and_can_be_cancelled(self):
        for n in range(40):
            self.put(f"n{n}.md", f"# Entry {n}\n\n#tag")
        reports = []
        cards = self.book.scan(progress=lambda n, part: reports.append((n, part)))
        self.assertEqual(len(cards), 40)
        count, early = reports[0]
        self.assertLess(count, 40)
        self.assertEqual(count, len(early))
        self.assertEqual(set(early) & set(cards), set(early))
        self.assertIsNone(self.book.scan(cancel=lambda: True))

    def test_bom_line_ending_spaces_and_external_conflicts(self):
        path = self.put("nested/log.markdown", "\ufeff# A\r\nx  \r\n")
        doc = self.book.open("nested/log.markdown")
        self.assertEqual(doc.text, "# A\nx  \n")
        doc = self.book.save(doc, doc.text + "end")
        self.assertEqual(path.read_bytes(), "\ufeff# A\r\nx  \r\nend".encode())
        info = path.stat()
        path.write_bytes(path.read_bytes().replace(b"end", b"new"))
        os.utime(path, ns=(info.st_atime_ns, info.st_mtime_ns))
        with self.assertRaises(self.j.Conflict):
            self.book.save(doc, "another version")
        self.assertTrue(path.read_bytes().endswith(b"new"))
        path.unlink()
        with self.assertRaises(self.j.Conflict):
            self.book.save(doc, "no resurrection")
        self.assertFalse(path.exists())

    def test_today_no_clobber(self):
        old = self.book.today("2026-01-12")
        self.assertFalse(list(self.root.iterdir()))
        day = self.book.save(self.book.today("2026-01-12"), "# Day\n日记")
        self.assertEqual(day.name, "2026-01-12.md")
        self.assertEqual(self.book.today("2026-01-12").text, day.text)
        with self.assertRaises(self.j.Conflict):
            self.book.save(old, "# Another day")
        self.assertEqual(len(list(self.root.iterdir())), 1)

    def test_filenames_are_portable_and_not_paths(self):
        for t in ["../out", "CON", "PRN.md", "LPT3", "a:b/../c", ".hidden", "NUL", "😀" * 105]:
            doc = self.book.save(self.book.new(), "# " + t + "\n")
            self.assertEqual(Path(doc.name).name, doc.name)
            self.assertNotRegex(doc.name, r"(?i)^(?:con|prn|lpt3|nul)\.|^\.|[\\/:*?<>|]")
            self.assertLess(len(doc.name.encode()), 241)
            self.assertEqual(doc.text, self.book.open(doc.name).text)
        for bad in ["../out.md", "D:/out.md", "/out.md", r"..\out.md", "a:out.md",
                    "b.txt", ".git/b.md", ".hidden.md", "node_modules/hello.md"]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.book.open(bad)

    def test_skip_sensitive_managed_and_unreadable_items(self):
        self.put("ok.md", "# Good\n#tag")
        self.put("locked/memo.md", "never")
        self.put("locked/vault.json", "{}")
        self.put("nested/.hidden.md", "abc")
        self.put("bad.md", "password=" + "FAKE" * 3)
        self.put("internal.md", "confidential")
        self.put("empty.md", "")
        self.put("nontext.md", "a\0b")
        self.put("email.md", "example@example.invalid")
        notes = self.book.scan()
        self.assertEqual(set(notes), {"ok.md", "empty.md", "email.md"})
        self.assertNotIn("example@", repr(notes))
        with self.assertRaises(ValueError):
            self.book.open("locked/memo.md")
        with self.assertRaises(ValueError):
            self.book.save(self.book.new(), "password=" + "FAKE" * 3)
        original = self.book.open("ok.md")
        self.put("vault.json", "{}")
        with self.assertRaises(ValueError):
            self.book.save(original, "no")
        with self.assertRaises(ValueError):
            self.j.Book(self.root)

    def test_replacement_links_and_hardlinks_are_refused(self):
        path = self.put("a.md", "# unchanged")
        doc = self.book.open("a.md")
        path.rename(self.base / "other.md")
        try:
            os.link(self.base / "other.md", path)
        except OSError:
            self.skipTest("Hard links unavailable")
        self.assertFalse(self.book.scan())
        with self.assertRaises(ValueError):
            self.book.save(doc, "new")
        self.assertEqual((self.base / "other.md").read_text("utf8"), "# unchanged")
        self.root.rename(self.base / "old")
        self.root.mkdir()
        with self.assertRaises(ValueError):
            self.book.save(self.book.new(), "no")
        self.assertFalse(list(self.root.iterdir()))

    def test_tags_links_and_ambiguous_titles(self):
        self.put("A.md", "# Alpha\n#阅读 #reading #阅读 [[Beta]] [[目录/另一页.md|别名]]\n"
                + chr(96) + "#skip [[skip]]" + chr(96) + "\n~~~\n#also-skip [[skip]]\n~~~")
        self.put("B.md", "# Beta")
        self.put("目录/另一页.md", "Other")
        self.put("C.md", "# Third\n[[Alpha]] [[../outside]]")
        notes = self.book.scan()
        self.assertEqual(notes["A.md"].tags, ("阅读", "reading"))
        self.assertEqual(self.j.related(notes, "A.md"), (["B.md", "目录/另一页.md"], ["C.md"]))
        self.put("D.md", "# Beta")
        self.assertEqual(self.j.related(self.book.scan(), "A.md")[0], ["目录/另一页.md"])

    def test_failed_commit_keeps_original_and_no_staging_files(self):
        self.put("paper.md", "one")
        doc = self.book.open("paper.md")
        with mock.patch.object(self.j, "_replace", side_effect=OSError("busy")):
            with self.assertRaises(OSError):
                self.book.save(doc, "two")
        self.assertEqual(self.book.open("paper.md").text, "one")
        self.assertEqual(len(list(self.root.iterdir())), 1)

    def test_oversize_and_non_text_no_write(self):
        for value in ["x" * (2 * 1024 * 1024 + 1), "a\0b", "   "]:
            with self.assertRaises(ValueError):
                self.book.save(self.book.new(), value)
        self.assertFalse(list(self.root.iterdir()))

    def test_switching_out_subfolder_refuses_writes(self):
        original = self.put("nested/log.md", "# Old")
        page = self.book.open("nested/log.md")
        before = self.root / "nested"
        moved = self.base / "moved"
        before.rename(moved)
        try:
            if os.name == "nt":
                import _winapi
                _winapi.CreateJunction(str(moved), str(before))
            else:
                before.symlink_to(moved, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("Directory symlinks unavailable")
        with self.assertRaises(ValueError):
            self.book.save(page, "# New")
        with self.assertRaises(ValueError):
            self.book.new("nested")
        self.assertEqual(original.read_bytes(), b"# Old")

    def test_new_content_race_does_not_overwrite(self):
        original = self.j._create
        def concurrent_write(stage, path, raw):
            path.write_bytes(b"other")
            return original(stage, path, raw)
        with mock.patch.object(self.j, "_create", side_effect=concurrent_write):
            with self.assertRaises(self.j.Conflict):
                self.book.save(self.book.new(), "Collision")
        self.assertEqual((self.root / "Collision.md").read_bytes(), b"other")
        self.assertEqual(len(list(self.root.iterdir())), 1)

    def test_link_resolution_never_opens_an_unlisted_file(self):
        self.put("Known.md", "# Known\n[[../outside]] [[file:folder]] [[missing]] [[https://example.invalid]]")
        self.put("Reference.md", "[[Known]] [[Known]]")
        self.put("nested/notes.md", "explanatory example")
        cards = self.book.scan()
        self.assertEqual(self.j.related(cards, "Known.md"), ([], ["Reference.md"]))
        self.assertEqual(self.j.related(cards, "Reference.md"), (["Known.md"], []))

    def test_workbench_does_not_follow_a_binding(self):
        with mock.patch.object(kb, "config", side_effect=AssertionError("no skill profile")):
            for option in ("--home", "--library"):
                with self.assertRaises(ValueError):
                    kb.main(kb.parser().parse_args([option, str(self.root), "notes"]))
            with mock.patch.dict(sys.modules, {"workbench": mock.Mock()}) as mods:
                kb.main(kb.parser().parse_args(["notes", str(self.root)]))
                mods["workbench"].start.assert_called_once_with(str(self.root))

    def test_retained_markdown_has_no_duplicate_tag_or_code_links(self):
        self.put("subfolder/Read.md", "# Entry\n[[Subfolder/read]] #test #Test\n~~~python\n#test123\n~~~")
        notes = self.book.scan()
        self.assertEqual(notes["subfolder/Read.md"].tags, ("test",))
        self.assertEqual(self.j.related(notes, "subfolder/Read.md"), ([], []))

    def test_snapshot_refuses_modified_target_during_staging(self):
        path = self.put("a.md", "old")
        old = self.book.open("a.md")
        real = os.fsync
        def edit(fd):
            real(fd)
            path.write_bytes(b"other")
        with mock.patch("os.fsync", edit), self.assertRaises(self.j.Conflict):
            self.book.save(old, "ours")
        self.assertEqual(path.read_bytes(), b"other")
        self.assertEqual(list(self.root.iterdir()), [path])


class FolderSearch(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="Search ")
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.notes = self.base / "My notes"
        self.notes.mkdir()

    def search(self, *terms, root=None, flags=(), ok=True):
        cmd = [
            sys.executable, "-I", "-B", "-X", "utf8", str(setup.ROOT / "bpr.py"),
            *flags, "search", str(self.notes if root is None else root), *terms,
        ]
        r = subprocess.run(cmd, cwd=self.base, capture_output=True, timeout=30)
        if not ok:
            self.assertNotEqual(r.returncode, 0)
            self.assertFalse(r.stdout)
            return r.stderr.decode("utf8")
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_in_place_without_a_library_or_sidecars(self):
        sub = self.notes / "草稿"
        sub.mkdir()
        path = sub / "Export.MD"
        original = "# CSV\r\n\r\n保留空行，使用 UTF-8。\r\n".encode("utf-8-sig")
        path.write_bytes(original)
        before = path.stat().st_mtime_ns
        result = self.search("保留空行")
        self.assertIs(result["verified"], False)
        self.assertEqual(result["results"], [
            {"file": "草稿/Export.MD", "line": 3, "excerpt": "保留空行，使用 UTF-8。"}
        ])
        self.assertEqual(path.read_bytes(), original)
        self.assertEqual(path.stat().st_mtime_ns, before)
        self.assertEqual(set(self.base.rglob("*")), {self.notes, sub, path})

    def test_search_stays_out_of_managed_and_private_folders(self):
        vault = self.notes / "Managed"
        vault.mkdir()
        setup.initialize(vault, True)
        for rel in ("keep.markdown", ".draft.md", ".git/file.md", "node_modules/page.md",
                    "Credentials.md", "private/log.md", "other.txt"):
            path = self.notes / rel
            path.parent.mkdir(exist_ok=True)
            path.write_text("CSV", "utf8")
        result = self.search("CSV")
        self.assertEqual([x["file"] for x in result["results"]], ["keep.markdown"])
        self.assertEqual(result["scanned"], 1)
        self.assertEqual(result["skipped"]["managed"], 1)
        self.assertNotIn("log.md", json.dumps(result))
        for bad in (vault, vault / "notes", self.notes / ".git", self.notes / "missing",
                    "", self.notes.anchor, self.notes / "keep.markdown"):
            with self.subTest(root=bad):
                error = self.search("CSV", root=bad, ok=False)
                self.assertNotIn(str(self.base), error)
        self.search("CSV", flags=("--library", str(vault)), ok=False)
        self.search("CSV", flags=("--home", str(self.base / "runtime")), ok=False)
        self.assertFalse((self.base / "runtime").exists())
        self.assertFalse((self.notes / "missing").exists())

    def test_links_cannot_expand_the_scope(self):
        outside = self.base / "other"
        (outside / "nested").mkdir(parents=True)
        original = outside / "nested" / "data.md"
        original.write_text("CSV from another folder", "utf8")
        (self.notes / "alias.md").hardlink_to(original)
        alias = self.notes / "shortcut"
        if os.name == "nt":
            import _winapi

            _winapi.CreateJunction(str(outside), str(alias))
        else:
            alias.symlink_to(outside, target_is_directory=True)
            (self.notes / "file.md").symlink_to(original)
            os.mkfifo(self.notes / "pipe.md")
        self.assertEqual(self.search("CSV")["scanned"], 0)
        self.search("CSV", root=alias, ok=False)
        self.search("CSV", root=alias / "nested", ok=False)

    def test_unreadable_and_unsuitable_files_do_not_hide_good_matches(self):
        for name, content in {
            "ok.md": b"CSV",
            "raw.md": b"CSV\x00payload",
            "bad.md": b"\xffCSV",
            "big.md": b"CSV" + b"." * (2 * 1024 * 1024),
            "blocked.md": b"# Internal use only\nCSV",
        }.items():
            (self.notes / name).write_bytes(content)
        report = self.search("CSV")
        self.assertEqual(report["scanned"], 1)
        self.assertEqual([r["file"] for r in report["results"]], ["ok.md"])
        self.assertEqual(report["skipped"]["oversize"], 1)
        self.assertEqual(sum(report["skipped"].values()), 4)
        self.assertNotIn("payload", json.dumps(report))

    def test_discovery_is_bounded_and_does_not_imply_a_decision(self):
        (self.notes / "idea.md").write_text("# Idea\nAgent: consider CSV export", "utf8")
        (self.notes / "params.md").write_text("csv api_key=FAKE_TEST_VALUE", "utf8")
        (self.notes / "long.md").write_text("a" * 3000 + " csv " + "z" * 3000, "utf8")
        report = self.search("cSv")
        self.assertEqual(report["matched"], 3)
        rows = {r["file"]: r for r in report["results"]}
        self.assertFalse(report["verified"])
        self.assertNotIn("speaker", rows["idea.md"])
        self.assertIn("csv", rows["long.md"]["excerpt"])
        self.assertLessEqual(len(rows["long.md"]["excerpt"]), 240)
        self.assertIsNone(rows["params.md"]["excerpt"])
        self.assertNotIn("FAKE_TEST_VALUE", json.dumps(report))
        brief = self.search("csv", flags=("--brief",))
        self.assertEqual(len(brief["results"]), 3)
        self.assertTrue(all(set(r) == {"file", "line"} for r in brief["results"]))
        self.assertNotIn("consider", json.dumps(brief))

    def test_cropping_cannot_remove_a_credential_label_and_expose_its_value(self):
        note = self.notes / "setup.md"
        note.write_text("api_key=" + "FICTITIOUS" * 72 + " csv_example", "utf8")
        report = self.search("csv_example")
        self.assertEqual(report["results"], [{"file": "setup.md", "line": 1, "excerpt": None}])

    def test_multiple_terms_rank_and_locate_each_note_once(self):
        for name, content in {
            "a.md": "Other\nExport CSV\n在下一行提到 空行",
            "b.md": "CSV preserves 空行\n# CSV 空行\n# CSV 空行",
            "c.md": "Export CSV 空行",
            "csv-空行.md": "Nothing else",
            "d.md": "CSV only",
        }.items():
            (self.notes / name).write_text(content, "utf8")
        report = self.search("csv", "空行", "--limit", "2")
        self.assertEqual(report["matched"], 4)
        self.assertEqual([(r["file"], r["line"]) for r in report["results"]],
                         [("b.md", 2), ("c.md", 1)])
        rows = self.search("csv", "空行")["results"]
        self.assertEqual(rows[2]["file"], "a.md")
        self.assertEqual(rows[3], {"file": "csv-空行.md", "line": None})
        self.assertEqual(self.search("csv", "空行", "--exact")["results"], rows[3:])
        self.assertEqual(self.search(".*")["results"], [])

    def test_current_content_and_code_identifiers(self):
        broad = self.notes / "001.md"
        broad.write_text("# ERR_420 in a different project", "utf8")
        path = self.notes / "bug.md"
        path.write_text("ERR_421\nFirst fix for ERR_42", "utf8")
        first = self.search("err_42", "--limit", "1")
        self.assertEqual(first["results"][0]["excerpt"], "First fix for ERR_42")
        path.write_text("Now ERR_50", "utf8")
        self.assertEqual(self.search("ERR_50")["results"][0]["line"], 1)
        path.rename(self.notes / "resolved.md")
        self.assertEqual(self.search("ERR_50")["results"][0]["file"], "resolved.md")
        (self.notes / "resolved.md").unlink()
        self.assertEqual(self.search("ERR_50")["matched"], 0)

    def test_rejects_empty_or_unbounded_queries_and_library_filters(self):
        for args in ((), (" ",), ("a\nb",), ("x" * 181,), tuple("abcdefg"),
                     ("x", "--limit", "0"), ("x", "--limit", "51"),
                     ("x", "--speaker", "user"), ("x", "--as-of", "2025-01-01")):
            with self.subTest(args=args):
                self.search(*args, ok=False)
        self.assertEqual(self.search("absent")["results"], [])

    @unittest.skipUnless(os.name == "nt", "Windows file attributes")
    def test_windows_hidden_entries_are_not_results(self):
        import ctypes

        hide = ctypes.windll.kernel32.SetFileAttributesW
        folder = self.notes / "old"
        folder.mkdir()
        (folder / "note.md").write_text("CSV", "utf8")
        file = self.notes / "note.md"
        file.write_text("CSV", "utf8")
        for p in (file, folder):
            self.assertTrue(hide(str(p), p.lstat().st_file_attributes | 2))
        self.assertEqual(self.search("CSV")["scanned"], 0)
        self.search("CSV", root=folder, ok=False)


class ReadOnlyInterfaces(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="BPR interfaces ")
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.notes = self.base / "Field notes"
        self.notes.mkdir()
        self.note = self.notes / "记录.md"
        self.note.write_text("title\nCSV 笔记 demo-sentinel\n", "utf8")
        self.library = self.base / "Library"
        self.library.mkdir()
        setup.initialize(self.library, demo=True)

    def talk(self, *args, messages, ok=True):
        cmd = [sys.executable, "-I", "-B", "-X", "utf8", str(setup.ROOT / "bpr.py"), *args]
        raw = b"".join((m if isinstance(m, bytes) else json.dumps(m).encode()) + b"\n" for m in messages)
        home = self.base / "unused"
        r = subprocess.run(cmd, cwd=self.base, input=raw, capture_output=True, timeout=30,
                           env=dict(os.environ, BPR_HOME=str(home)))
        self.assertFalse(home.exists())
        self.assertNotIn(str(self.base).encode(), r.stdout + r.stderr)
        self.assertNotIn(b"Traceback", r.stderr)
        if not ok:
            self.assertNotEqual(r.returncode, 0)
            self.assertFalse(r.stdout)
            return
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(r.stderr)
        return [L.loads(line) for line in r.stdout.splitlines()]

    @staticmethod
    def request(method, params=None, i=1):
        return dict(jsonrpc="2.0", id=i, method=method, params=params or {})

    def handshake(self):
        return [self.request("initialize", dict(protocolVersion="2025-11-25", capabilities={},
                                               clientInfo=dict(name="test", version="1"))),
                dict(jsonrpc="2.0", method="notifications/initialized")]

    def call(self, **args):
        return self.request("tools/call", dict(name="search_notes", arguments=args), 3)

    def bundle(self):
        output = self.base / "notes.mcpb"
        subprocess.run([sys.executable, "-I", "-B", setup.ROOT / "tools/build_mcpb.py", output],
                       check=True, cwd=self.base, stdout=subprocess.PIPE, timeout=20)
        install = self.base / "Bundle 移动"
        with zipfile.ZipFile(output) as z:
            self.assertEqual(set(z.namelist()), {"LICENSE", "manifest.json"} | {
                f"server/{name}.py" for name in
                "main engine folder intake kb ledger mcp_stdio readonly retrieval".split()
            })
            self.assertEqual(len(z.namelist()), 11)
            z.extractall(install)
        manifest = L.read(install / "manifest.json")
        self.assertEqual(manifest["version"], kb.VERSION)
        choice = manifest["user_config"]["source"]
        self.assertTrue(choice["required"])
        self.assertNotIn("default", choice)
        self.assertEqual(choice["type"], "directory")
        self.assertIs(manifest["user_config"]["managed"]["default"], False)
        self.assertEqual([t["name"] for t in manifest["tools"]], ["search_notes"])
        return install, manifest["server"]["mcp_config"]

    def test_bundle_opens_only_selected_folder(self):
        install, config = self.bundle()
        (self.notes / "extra.md").write_text("CSV\nＡＰＩ＿ＫＥＹ＝FAKE_TEST_VALUE\n", "utf8")
        (self.notes / "hidden.md").write_text("Ｃｏｎｆｉｄｅｎｔｉａｌ CSV", "utf8")
        (self.notes / "fake＠example.org.md").write_text("CSV", "utf8")
        for index, authority in enumerate(("://reader:FAKE_TEST_VALUE@", "：／／reader：FAKE_TEST_VALUE＠")):
            link = "https" + authority + "example.invalid/"
            (self.notes / f"link-{index}.md").write_text("CSV\n" + link, "utf8")
        args = [s.replace("${__dirname}", str(install)) for s in config["args"]]
        env = {k: v.replace("${user_config.source}", str(self.notes)).replace(
            "${user_config.managed}", "false") for k, v in config["env"].items()}
        msgs = self.handshake() + [self.request("tools/list", i=2), self.call(query="CSV"),
                                   self.call(query="CSV", excerpts=True),
                                   self.call(query="CSV", root=str(self.base)),
                                   self.call(query="FAKE_TEST_VALUE"), self.call(query="no_such_marker")]
        run = subprocess.run([sys.executable, *args], cwd=self.base, env=dict(os.environ, **env),
                             input=b"".join(json.dumps(m).encode() + b"\n" for m in msgs),
                             capture_output=True, timeout=20)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertFalse(run.stderr)
        self.assertNotIn(b"demo-sentinel", run.stdout)
        self.assertNotIn(str(self.base).encode(), run.stdout)
        init, listing, match, extra, redirect, sensitive, absent = [
            L.loads(line)["result"] for line in run.stdout.splitlines()
        ]
        self.assertFalse(sensitive["isError"])
        self.assertEqual(sensitive, absent)
        self.assertEqual(init["serverInfo"]["version"], kb.VERSION)
        tool, = listing["tools"]
        self.assertTrue(tool["annotations"]["readOnlyHint"])
        self.assertEqual(L.loads(match["content"][0]["text"])["results"], [{"file": "记录.md", "line": 2}])
        self.assertTrue(extra["isError"] and redirect["isError"])
        self.assertFalse(list(install.rglob("*.pyc")))

    def test_bundle_rejects_ambiguous_sources(self):
        install, config = self.bundle()
        args = [s.replace("${__dirname}", str(install)) for s in config["args"]]
        # Treat the entire synthetic profile as out of scope.
        parent = self.base / "Users"
        home = parent / "tester"
        broad = home / "Documents"
        broad.mkdir(parents=True)
        for value, mode in [
            ("", "false"), (self.notes.name, "false"), ("${user_config.source}", "false"),
            (self.notes / "..", "false"), (self.base.anchor, "false"),
            (self.library, "false"), (self.library / "notes", "false"), (self.notes, "true"),
            (self.notes, "maybe"), (self.base / "absent", "false"), (home, "false"),
            (parent, "false"), (broad, "false"), (install, "false"), (install / "server", "false"),
        ]:
            with self.subTest(source=str(value), mode=mode):
                env = dict(os.environ, HOME=str(home), USERPROFILE=str(home),
                           BPR_MCPB_SOURCE=str(value), BPR_MCPB_MANAGED=mode)
                r = subprocess.run([sys.executable, *args], cwd=self.base, env=env, input=b"",
                                   capture_output=True, timeout=20)
                self.assertNotEqual(r.returncode, 0)
                self.assertEqual(r.stdout, b"")
                self.assertNotIn(b"Traceback", r.stderr)
                self.assertNotIn(str(self.base).encode(), r.stderr)

    def test_bundle_managed_history_and_relocation(self):
        install, config = self.bundle()
        moved = install.rename(self.base / "Second install")
        out = self.base / "rebuild.mcpb"
        subprocess.run([sys.executable, "-I", "-B", setup.ROOT / "tools/build_mcpb.py", out],
                       check=True, stdout=subprocess.PIPE, timeout=20)
        self.assertEqual(out.read_bytes(), (self.base / "notes.mcpb").read_bytes())
        library = self.library.rename(self.base / "Moved 示范")
        args = [s.replace("${__dirname}", str(moved)) for s in config["args"]]
        env = {k: v.replace("${user_config.source}", str(library)).replace(
            "${user_config.managed}", "true") for k, v in config["env"].items()}
        calls = self.handshake() + [self.call(query="CSV", speaker="user"),
                                    self.call(query="CSV", speaker="user", as_of="2025-01-03"),
                                    self.call(query="CSV", speaker="agent")]
        snapshots = {p: p.read_bytes() for p in library.rglob("*") if p.is_file()}
        r = subprocess.run([sys.executable, *args], cwd=self.base, env=dict(os.environ, **env),
                           input=b"".join(json.dumps(m).encode() + b"\n" for m in calls),
                           capture_output=True, timeout=20)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(r.stderr)
        rows = [L.loads(L.loads(item)["result"]["content"][0]["text"])["results"][0]
                for item in r.stdout.splitlines()[1:]]
        self.assertEqual([a["id"] for a in rows], ["demo-v2", "demo-v1", "demo-proposal"])
        self.assertEqual([a["speaker"] for a in rows], ["用户", "用户", "Agent"])
        self.assertFalse(any({"body", "file", "title", "speaker_name", "source", "agent_summary"}
                             & row.keys() for row in rows))
        self.assertEqual({p: p.read_bytes() for p in library.rglob("*") if p.is_file()}, snapshots)

    def test_stdio_legacy_locations_only(self):
        messages = self.handshake() + [self.request("tools/list", i=2), self.call(query="笔记")]
        init, listing, hit = self.talk("mcp", self.notes, messages=messages)
        self.assertEqual(init["result"]["protocolVersion"], "2025-11-25")
        tool, = listing["result"]["tools"]
        self.assertEqual(tool["name"], "search_notes")
        self.assertTrue(tool["annotations"]["readOnlyHint"])
        self.assertEqual(set(tool["inputSchema"]["properties"]), {"query", "limit"})
        self.assertNotIn("demo-sentinel", L.data(hit))
        result = L.loads(hit["result"]["content"][0]["text"])
        self.assertFalse(result["verified"])
        self.assertEqual(result["results"], [{"file": "记录.md", "line": 2}])
        self.assertEqual(list(self.notes.iterdir()), [self.note])

    def test_discovery_and_explicit_excerpts(self):
        meta = {"io.modelcontextprotocol/protocolVersion": "2026-07-28",
                "io.modelcontextprotocol/clientInfo": dict(name="test", version="2"),
                "io.modelcontextprotocol/clientCapabilities": {}}
        call = self.call(query="csv", limit=1)
        call["params"]["_meta"] = meta
        messages = [self.request("server/discover", dict(_meta=meta)),
                    self.request("tools/list", dict(_meta=meta), 2), call,
                    self.request("tools/list", dict(_meta={"io.modelcontextprotocol/protocolVersion": "9"}))]
        info, listing, hit, bad = self.talk("mcp", self.notes, "--excerpts", messages=messages)
        self.assertEqual(listing["result"]["cacheScope"], "private")
        self.assertEqual(listing["result"]["ttlMs"], 0)
        self.assertIn("2026-07-28", info["result"]["supportedVersions"])
        self.assertEqual(hit["result"]["resultType"], "complete")
        self.assertIn("demo-sentinel", L.data(hit))
        self.assertEqual(bad["error"]["code"], -32022)

    def test_no_paths_writes_or_client_side_opt_in(self):
        for args in [("mcp",), ("mcp", self.library), ("--library", self.notes, "mcp"),
                     ("--library", self.library, "mcp", self.notes), ("--home", self.base, "mcp", self.notes)]:
            self.talk(*args, messages=[], ok=False)
        bad = [self.request("resources/read"), self.request("tools/call", dict(name="save")),
               self.call(query="CSV", folder="../"), self.call(query="CSV", excerpts=True),
               self.call(query="CSV", speaker="user"), self.call(query="CSV", limit=True),
               self.call(query="CSV", limit=11), self.call(query=["a"]), self.call(query=" "),
               self.call(query="x" * 181), self.call(query="a\x00b"), self.call(query="\ud800")]
        output = self.talk("mcp", self.notes, messages=self.handshake() + bad + [self.call(query="CSV")])
        self.assertEqual(len(output), len(bad) + 2)
        for item in output[1:-1]:
            self.assertTrue("error" in item or item["result"]["isError"])
        self.assertNotIn("demo-sentinel", L.data(output))
        self.assertIn("记录.md", L.data(output[-1]))

    def test_bad_frames_are_bounded_and_recover(self):
        bad = [b"\xff", b'{"id":1,"id":2}', b"[" * 2000, b"x" * 90000, b"[]"]
        answers = self.talk("mcp", self.notes, messages=bad + [self.request("ping", i="ok")])
        self.assertEqual(len(answers), len(bad) + 1)
        self.assertTrue(all("error" in r for r in answers[:-1]))
        self.assertEqual(answers[-1]["id"], "ok")
        self.assertIn("result", answers[-1])

    def test_no_tool_calls_before_legacy_handshake_or_from_notifications(self):
        init, ready = self.handshake()
        call = self.call(query="CSV")
        notification = {k: v for k, v in call.items() if k != "id"}
        data = self.talk("mcp", self.notes, messages=[call, init, call, ready, notification, call])
        self.assertEqual(len(data), 4)
        self.assertIn("error", data[0])
        self.assertIn("error", data[2])
        self.assertIn("记录.md", L.data(data[3]))

    def test_previews_do_not_bypass_exclusions_or_speaker_scope(self):
        self.note.write_text("CSV api_key=FAKE_TEST_VALUE\n", "utf8")
        (self.notes / "private.md").write_text("CSV should-stay-out", "utf8")
        (self.notes / "other.md").write_text("Confidential CSV do-not-quote", "utf8")
        call = self.handshake() + [self.call(query="CSV")]
        result = self.talk("mcp", self.notes, "--excerpts", messages=call)[-1]
        self.assertEqual(L.loads(result["result"]["content"][0]["text"])["results"],
                         [dict(file="记录.md", line=1, excerpt=None)])
        call = self.handshake() + [self.call(query="CSV", speaker="agent")]
        result = self.talk("--library", self.library, "mcp", "--excerpts", messages=call)[-1]
        row, = L.loads(result["result"]["content"][0]["text"])["results"]
        self.assertEqual(row["type"], "Agent建议")
        self.assertNotIn("agent_summary", row)
        self.assertNotIn("body", row)
        self.assertNotIn("speaker_name", row)
        self.assertNotIn("I suggest", L.data(row))
        call = self.handshake() + [self.call(query="CSV", speaker="user"),
                                   self.call(query="signature", speaker="source")]
        _, user, note = self.talk("--library", self.library, "mcp", "--excerpts", messages=call)
        self.assertNotIn("BOM", L.data(user))
        self.assertNotIn("agent_summary", L.data(user))
        self.assertIn("agent_summary", L.data(note))

    def test_library_speaker_as_of_and_privacy(self):
        calls = [self.call(query="CSV", speaker="user"),
                 self.call(query="CSV", speaker="user", as_of="2025-01-03"),
                 self.call(query="CSV", speaker="agent")]
        data = self.talk("--library", self.library, "mcp", messages=self.handshake() + calls)
        rows = [L.loads(r["result"]["content"][0]["text"])["results"][0] for r in data[1:]]
        self.assertEqual([r["id"] for r in rows], ["demo-v2", "demo-v1", "demo-proposal"])
        self.assertEqual([r["speaker"] for r in rows], ["用户", "用户", "Agent"])
        self.assertEqual(rows[0]["version"], 2)
        self.assertNotIn("Demo user", L.data(data))
        self.assertNotIn("title", L.data(rows))
        self.assertNotIn("summary", L.data(rows))
        self.assertNotIn("source", L.data(rows))
        self.assertNotIn("BOM", L.data(rows))

    def test_removed_or_replaced_roots_and_stale_results(self):
        import readonly

        scope = readonly.Scope(self.notes, excerpts=True)
        self.assertIn("demo-sentinel", L.data(scope.search(dict(query="CSV"))))
        self.note.write_text("edited", "utf8")
        self.assertEqual(scope.search(dict(query="CSV"))["results"], [])
        self.notes.rename(self.base / "moved")
        self.notes.mkdir()
        with self.assertRaises(ValueError):
            scope.search(dict(query="CSV"))
        scope = readonly.Scope(self.library, library=True)
        lock = self.library / ".v4-write.lock"
        lock.touch()
        with self.assertRaises(ValueError):
            scope.search(dict(query="CSV"))
        lock.unlink()
        (self.library / "notes/demo-v2.md").write_text("damaged", "utf8")
        with self.assertRaises(ValueError):
            scope.search(dict(query="CSV"))

    def test_session_reuses_parsed_records_but_rechecks_evidence_and_identity(self):
        import readonly

        scope = readonly.Scope(self.library, library=True)
        query = dict(query="CSV", speaker="user")
        with mock.patch.object(L, "load", wraps=L.load) as full:
            self.assertEqual(scope.search(query)["results"][0]["id"], "demo-v2")
            old = scope.search(dict(query, as_of="2025-01-03"))
            self.assertEqual(old["results"][0]["id"], "demo-v1")
            self.assertEqual(full.call_count, 1)
        evidence = self.library / "资料/示范/原件/demo-v2.md"
        info, original = evidence.stat(), evidence.read_bytes()
        evidence.write_bytes(original.replace(b"CSV", b"TSV"))
        os.utime(evidence, ns=(info.st_atime_ns, info.st_mtime_ns))
        with self.assertRaises(ValueError):
            scope.search(query)
        evidence.write_bytes(original)
        self.assertEqual(scope.search(query)["results"][0]["id"], "demo-v2")
        manifest = self.library / "vault.json"
        manifest.write_text(L.data(dict(L.read(manifest), library_id=str(uuid.uuid4()))), "utf8")
        with self.assertRaises(ValueError):
            scope.search(query)

    def test_desktop_uses_plain_locations_and_explicit_previews(self):
        import desktop
        import readonly

        scope = readonly.Scope(self.notes, excerpts=True)
        rows = desktop.lines(scope.search({"query": "CSV"}))
        self.assertEqual(list(rows), [("记录.md:2", "CSV 笔记 demo-sentinel")])
        scope = readonly.Scope(self.library, library=True, excerpts=True, screen=True)
        label, summary = next(desktop.lines(scope.search(dict(query="CSV", speaker="user"))))
        self.assertIn("demo-v2", label)
        self.assertTrue("用户决定" in label or "User decision" in label)
        self.assertEqual(set(desktop.KINDS), set(L.ROLES))
        self.assertTrue(summary)
        self.assertNotIn("Demo user", label + summary)


class Portability(TemporaryVault):
    def test_empty_and_idempotent_init(self):
        self.assertEqual(self.recall(), [])
        with self.assertRaises(ValueError):
            setup.initialize(self.root, True)
        self.assertEqual(L.load(self.root)[0]["library_id"], self.uid)

    def test_init_preserves_nonempty_folder(self):
        keep = self.base / "keep.txt"
        keep.write_text("demo", encoding="utf8")
        with self.assertRaises(ValueError):
            setup.initialize(self.base, True)
        self.assertEqual(keep.read_text("utf8"), "demo")
        self.assertFalse((self.base / ".gitignore").exists())
        self.assertFalse((self.base / "vault.json").exists())

    def test_demo_is_separate(self):
        other = self.dir / "demo"
        other.mkdir()
        info = setup.initialize(other, True)
        self.assertNotEqual(info["library_id"], self.uid)
        self.assertEqual(len(L.load(other)[1]), 5)
        self.assertEqual(len(L.load(self.root)[1]), 0)

    def test_unbound_library_never_substituted(self):
        o = kb.parser().parse_args(["--library", str(self.dir / "missing"), "check"])
        with self.assertRaises(ValueError):
            kb.config(o)

    def test_project_directory_case_is_stable(self):
        (self.root / "资料" / "DemoCase").mkdir()
        for name in ("democase", "ＤｅｍｏＣａｓｅ"):
            with self.assertRaisesRegex(ValueError, "项目目录"):
                self.preview(dict(draft(), project=name))
        self.commit(dict(draft(), project="DemoCase"))
        for alternate in ("democase", "DEMOCASE"):
            x = dialogue("different", "用户陈述", "用户", "这是一条模拟发言。")
            with self.assertRaisesRegex(ValueError, "项目目录"):
                self.preview(dict(x, project=alternate), True)
            with self.assertRaisesRegex(ValueError, "项目目录"):
                self.preview(dict(draft(), project=alternate, topic="不同主题"))
        self.assertEqual(len(L.load(self.root)[1]), 1)
        self.commit(dict(draft(), project="DemoCase", topic="不同主题"))
        self.assertEqual(len(L.load(self.root)[1]), 2)

    def test_missing_extra_and_swapped_drive(self):
        self.shelf.refresh()
        path = self.root / "notes" / "untracked.md"
        path.write_text("unregistered", "utf8")
        with self.assertRaises(ValueError):
            self.shelf.refresh()
        path.unlink()
        v = self.root / "vault.json"
        old = v.read_bytes()
        v.write_text(L.data(dict(L.loads(old.decode()), library_id=str(uuid.uuid4()))), "utf8")
        with self.assertRaises(ValueError):
            self.shelf.refresh()
        v.unlink()
        with self.assertRaises(ValueError):
            self.shelf.refresh()
        v.write_bytes(old)
        self.assertEqual(self.shelf.refresh()[1], {})

    def test_directory_separation_and_custom_rule(self):
        for path in (self.dir, self.root, self.root / "db"):
            with self.assertRaises(ValueError):
                engine.separate(path, self.root)
            o = kb.parser().parse_args(["--library", str(self.root), "--home", str(path), "check"])
            with self.assertRaises(ValueError):
                kb.config(o)
        engine.separate(self.base, self.root)
        custom = self.dir / "custom skills/better-personal-rag/SKILL.md"
        origin = "prefix\r\n".encode()
        for initial in (origin, setup.update_rule(origin)):
            updated = setup.update_rule(initial, custom)
            self.assertIn(custom.as_posix().encode(), updated)
            self.assertTrue(updated.startswith(origin))
            self.assertEqual(setup.update_rule(updated, custom), updated)
            other = self.dir / "second loc/skills/better-personal-rag/SKILL.md"
            moved = setup.update_rule(updated, other)
            self.assertIn(other.as_posix().encode(), moved)
            self.assertNotIn(custom.as_posix().encode(), moved)
            self.assertEqual(setup.update_rule(moved), setup.update_rule(origin))

    def test_local_index_damage_does_not_hide_vault_health(self):
        self.commit(draft())
        state = engine.state_dir(self.dir / "not-configured", self.root, self.uid)
        state.mkdir(parents=True)
        (state / "memory.db").write_bytes(b"broken SQLite file" * 17)
        for name in ("status", "check"):
            result = self.cli(name)
            self.assertEqual(result.returncode, 0, result.stderr)
            status = json.loads(result.stdout)
            self.assertEqual(status["check"], "ok")
            self.assertFalse(status["index_current"])
            self.assertTrue(status["index_error"])
            self.assertEqual(status["index_dir"], str(state))
        self.assertEqual((state / "memory.db").read_bytes(), b"broken SQLite file" * 17)

    def test_move_preserves_examples_and_separates_indexes(self):
        uid = self.commit(draft())["id"]
        before = L.load(self.root)
        moved = shutil.copytree(self.root, self.dir / "another position 新")
        self.assertEqual(before, L.load(moved))
        self.assertNotEqual(
            engine.state_dir(self.base, moved, self.uid),
            engine.state_dir(self.base, self.root, self.uid),
        )
        self.root = moved
        hit = json.loads(self.cli("show", uid, "--evidence").stdout)
        self.assertIn("RUN_077", hit["attachments"][1]["text"])
        self.assertEqual(json.loads(self.cli("recall", "RUN_077").stdout)[0]["id"], uid)
        self.assertEqual(before, L.load(moved))


class AgentIntegration(TemporaryVault):
    def test_cli_batch_utf8(self):
        self.commit(draft())
        batch = [["尾部空格"], ["--speaker", "用户"], ["--term", "RUN_077"]]
        for cmd, stdin in [
            (("batch", "-"), L.data(batch).encode()),
            (("batch", "--json", L.data(batch)), None),
        ]:
            run = self.cli(*cmd, stdin=stdin)
            self.assertEqual(run.returncode, 0, run.stderr)
            items = json.loads(run.stdout)["items"]
            self.assertEqual([len(r["results"]) for r in items], [1, 0, 1])
            self.assertEqual(items[2]["results"][0]["match"]["via"], "attachment")

    def test_cli_read_only_without_model(self):
        self.commit(draft())
        run = self.cli("recall", "preserve trailing spaces")
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("向量检索", run.stderr.decode())
        self.assertEqual(len(json.loads(run.stdout)), 1)
        self.assertNotEqual(self.cli("recall", "test", "--mode", "vector").returncode, 0)

    def test_brief_output_and_verified_excerpts(self):
        i = self.commit(draft())["id"]
        large = self.cli("recall", "尾部空格")
        small = self.cli("--brief", "recall", "尾部空格")
        self.assertEqual(json.loads(large.stdout)[0]["id"], json.loads(small.stdout)[0]["id"])
        self.assertLess(len(small.stdout), len(large.stdout))
        self.assertNotIn("source", json.loads(small.stdout)[0])
        self.assertEqual(json.loads(small.stdout)[0]["speaker"], "Agent")
        self.assertNotIn("attachments", json.loads(self.cli("show", i).stdout))
        extras = json.loads(self.cli("show", i, "--evidence").stdout)["attachments"]
        self.assertEqual(len(extras), 2)
        self.assertIn("RUN_077", extras[1]["text"])
        res = self.cli(
            "--brief", "batch", "--json", json.dumps([["RUN_077"], ["--speaker", "用户"]])
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        items = json.loads(res.stdout)["items"]
        self.assertEqual(items[0]["results"][0]["id"], i)
        self.assertEqual(items[1]["results"], [])
        self.assertNotEqual(
            self.cli(
                "--brief", "save", "missing", "--token", "x", "--root", str(self.base)
            ).returncode,
            0,
        )

    def test_read_group_in_order_and_abort_on_missing_or_bad_attachment(self):
        a = self.commit(draft())["id"]
        b = self.commit(dict(draft(), topic="另一段示例"))["id"]
        both = self.cli("show", b, a, "--evidence")
        self.assertEqual(both.returncode, 0, both.stderr)
        self.assertEqual(
            json.loads(both.stdout),
            [json.loads(self.cli("show", i, "--evidence").stdout) for i in (b, a)],
        )
        self.assertTrue(
            all("attachments" not in x for x in json.loads(self.cli("show", a, b).stdout))
        )
        for requested in ((a, "missing"), (a, a), tuple("abcdefg")):
            result = self.cli("show", *requested)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(result.stdout)
        with self.assertRaises(ValueError):
            kb.lookup_ids("chain", [a, b])
        with self.assertRaises(ValueError):
            kb.lookup_ids("show", [a, "../b"])
        r = L.load(self.root)[1][a]
        (self.root / r["examples"][0]).write_bytes(b"altered")
        result = self.cli("show", b, a, "--evidence")
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(result.stdout)

    def test_explicit_excerpt_is_bounded_and_never_follows_a_revision(self):
        first = self.commit(draft())["id"]
        second = self.commit(
            dict(
                draft(),
                expected_version=1,
                supersedes=first,
                limits="Change for another environment.",
            )
        )["id"]
        m, ids = L.load(self.root)
        target = ids[second]["examples"][0]
        for content in [b"z" * 16385, b"\xffbinary", b"x\x00y"]:
            (self.root / target).write_bytes(content)
            m["files"][target] = L.sha(content)
            out = engine.lookup(self.root, m, ids, "evidence", second)
            self.assertEqual(len(out["attachments"]), 2)
            self.assertNotIn("text", out["attachments"][1])
            self.assertIn("skipped", out["attachments"][1])
            self.assertFalse(any(first in v["file"] for v in out["attachments"]))
        (self.root / target).write_bytes(b"changed")
        with self.assertRaises(ValueError):
            engine.lookup(self.root, m, ids, "evidence", second)

    def test_brief_show_keeps_originals_scope_and_boundaries(self):
        one = self.commit(draft())["id"]
        x = dialogue("pick", "用户决定", "用户", "决定导出为 PDF。")
        x["intent_quote"] = "决定导出为 PDF。"
        two = self.commit(x, True)["id"]
        full = self.cli("show", one, two, "--evidence")
        brief = self.cli("--brief", "show", one, two, "--evidence")
        self.assertEqual(brief.returncode, 0, brief.stderr)
        self.assertLess(len(brief.stdout), len(full.stdout))
        both = json.loads(brief.stdout)
        self.assertEqual([r["id"] for r in both], [one, two])
        for x, y in zip(json.loads(full.stdout), both, strict=True):
            for k in (
                "body",
                "source",
                "attachments",
                "speaker",
                "type",
                "active",
                "event_at",
                "version",
            ):
                self.assertEqual(x[k], y[k])
            self.assertNotIn("agent_summary", y)
            self.assertNotIn("title", y)
        self.assertEqual(both[1]["intent_quote"], "决定导出为 PDF。")
        self.assertTrue(both[1]["verbatim"])
        self.assertEqual(both[1], json.loads(self.cli("--brief", "show", two, "--evidence").stdout))
        self.assertNotIn("attachments", json.loads(self.cli("--brief", "show", one).stdout))
        result = self.cli("--brief", "show", two, "absent")
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(result.stdout)

    def test_offline_skill_hints(self):
        lib = self.dir / "sample"
        lib.mkdir()
        setup.initialize(lib, True)
        self.root = lib
        q = [
            ["Why is the first header of a UTF-8 CSV malformed?", "--term", "首列列名有隐藏字符"],
            ["Sort exported frames by numeric suffix", "--term", "按序号排序", "--focus", "示范"],
        ]
        batch = self.cli("batch", "--json", json.dumps(q))
        self.assertEqual(batch.returncode, 0, batch.stderr)
        items = json.loads(batch.stdout)["items"]
        self.assertEqual([x["results"][0]["id"] for x in items], ["demo-utf8", "demo-sort"])
        self.assertTrue(all(x["results"][0]["match"]["review_required"] for x in items))
        self.assertFalse(self.recall("--term", "按序号排序", "--speaker", "用户"))

    def test_command_boundaries(self):
        for field in ("project", "focus", "kind", "speaker", "on", "from", "to", "as-of"):
            for v in ("", "  "):
                with self.subTest(field=field), self.assertRaises(ValueError):
                    kb.commands(None, [["--" + field, v]])
        for bad in [
            [],
            [1],
            [["x", "--limit", "0"]],
            [["--exact"]],
            [["--kind", "decsion"]],
            [["a"]] * 513,
            [["x" * 351]],
            [["--mode", "fts"]],
        ]:
            with self.assertRaises(ValueError):
                kb.commands(None, bad)
        with self.assertRaises(ValueError):
            L.loads('{"id":1,"id":2}')
        with self.assertRaises(ValueError):
            L.stamp("2025-01-01T12:00:00")

    def test_setup_rule_preserves_surrounding_text(self):
        old = ("other\r\n" + setup.BLOCK.replace("\n", "\r\n") + "\r\nend").encode()
        self.assertEqual(setup.update_rule(old), old)
        for bad in (
            setup.START.encode(),
            old.replace(b"Before handing", b"Customized before handing"),
        ):
            with self.assertRaises(ValueError):
                setup.update_rule(bad)

    def test_offline_save_and_recall(self):
        self.put(draft())
        paths = [str(self.draft), "--root", str(self.base)]
        preview = json.loads(self.cli("preview", *paths).stdout)
        out = self.cli("save", *paths, "--token", preview["token"])
        self.assertEqual(out.returncode, 0, out.stderr)
        info = json.loads(out.stdout)
        self.assertEqual(info["state"], "saved_local")
        self.assertTrue(info["index_pending"])
        self.assertEqual(info["readback"]["id"], self.recall("RUN_077")[0]["id"])
        self.assertEqual(info["readback"]["speaker"], "Agent")
        self.assertEqual(info["readback"]["recorder"], "Agent")
        self.assertEqual(self.recall("--speaker", "user"), [])

    def test_bpr_public_cli(self):
        lib = self.dir / "public demo"

        def run(*args):
            cmd = [
                sys.executable,
                "-I",
                "-B",
                str(setup.ROOT / "bpr.py"),
                "--home",
                str(self.dir / "runtime"),
                *map(str, args),
            ]
            return subprocess.run(cmd, capture_output=True, timeout=30)

        self.assertNotEqual(run("init").returncode, 0)
        self.assertNotEqual(run("--library", setup.ROOT, "init").returncode, 0)
        self.assertFalse(lib.exists())
        result = run("--library", lib, "init", "--demo")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((lib / ".gitignore").read_text("utf8").splitlines()[-1], "*")
        result = run(
            "--library", lib, "--brief", "recall", "--speaker", "user", "--on", "2025-01-05"
        )
        self.assertEqual(json.loads(result.stdout)[0]["id"], "demo-v2")
        self.assertNotEqual(run("--library", lib, "init").returncode, 0)

    def test_offline_activation_preview_rebind_and_rollback(self):
        profile = self.dir / "profile"
        skills = self.dir / "custom add-ons"
        home = self.dir / "engine-home"
        profile.mkdir()
        rule = profile / "AGENTS.md"
        original = b"Local rules\r\n"
        rule.write_bytes(original)

        def run(*args):
            cmd = [
                sys.executable,
                "-I",
                "-B",
                str(setup.ROOT / "bpr.py"),
                "--library",
                str(self.root),
                "--home",
                str(home),
                *args,
                "--codex-home",
                str(profile),
                "--skills-dir",
                str(skills),
            ]
            return subprocess.run(cmd, capture_output=True, timeout=30)

        preview = json.loads(run("activate").stdout)
        self.assertEqual(preview["library_id"], self.uid)
        self.assertEqual(Path(preview["library"]), self.root)
        self.assertEqual(Path(preview["home"]), home)
        entry = skills / "better-personal-rag/scripts/kb.py"
        self.assertEqual(Path(preview["kb_script"]), entry)
        self.assertEqual(rule.read_bytes(), original)
        self.assertFalse(skills.exists())
        applied = run("activate", "--apply")
        self.assertEqual(applied.returncode, 0, applied.stderr)
        receipt = applied.stdout.decode().split("rollback receipt: ")[1].splitlines()[0]
        cfg = skills / "better-personal-rag/library.local.json"
        self.assertEqual(L.read(cfg)["library_id"], self.uid)
        binding = cfg.read_bytes()
        (self.base / "note.md").write_text("Typographic example X-37", "utf8")
        # An explicit folder lookup must not even depend on an available bound drive.
        offline = self.dir / "disconnected"
        self.root.rename(offline)
        try:
            found = subprocess.run(
                [sys.executable, "-I", "-B", str(entry), "--brief", "search", str(self.base), "X-37"],
                capture_output=True, timeout=30,
            )
            self.assertEqual(found.returncode, 0, found.stderr)
            self.assertEqual(json.loads(found.stdout)["results"], [{"file": "note.md", "line": 1}])
            self.assertEqual(cfg.read_bytes(), binding)
        finally:
            offline.rename(self.root)
        result = subprocess.run(
            [sys.executable, "-I", "-B", str(entry), "status"], capture_output=True, timeout=30
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["library_id"], self.uid)
        for guide in cfg.parent.rglob("*.md"):
            self.assertNotIn('"$HOME/.agents/skills/', guide.read_text("utf8"))
        self.assertTrue(rule.read_bytes().startswith(original))
        self.assertIn((skills / "better-personal-rag/SKILL.md").as_posix(), rule.read_text("utf8"))
        self.assertEqual(run("activate", "--apply").returncode, 0)
        first = self.root
        self.root = shutil.copytree(first, self.dir / "other mount")
        moved = run("activate", "--apply")
        self.assertEqual(moved.returncode, 0, moved.stderr)
        rebind = moved.stdout.decode().split("rollback receipt: ")[1].splitlines()[0]
        self.assertEqual(Path(L.read(cfg)["path"]), self.root)
        wrong = self.dir / "different library"
        wrong.mkdir()
        setup.initialize(wrong)
        self.root = wrong
        self.assertNotEqual(run("activate", "--apply").returncode, 0)
        self.assertEqual(L.read(cfg)["library_id"], self.uid)
        self.root = first
        self.assertEqual(run("rollback", rebind, "--apply").returncode, 0)
        self.assertEqual(Path(L.read(cfg)["path"]), first)
        self.assertEqual(run("rollback", receipt).returncode, 0)
        self.assertTrue(cfg.exists())
        modified = rule.read_bytes()
        rule.write_bytes(modified + b"\nNew manual rule\n")
        self.assertNotEqual(run("rollback", receipt, "--apply").returncode, 0)
        self.assertTrue(cfg.exists())
        rule.write_bytes(modified)
        self.assertEqual(run("rollback", receipt, "--apply").returncode, 0)
        self.assertEqual(rule.read_bytes(), original)
        self.assertFalse(cfg.exists())
        self.assertFalse((entry.parent / "folder.py").exists())

    def test_skill_examples_and_role_mapping(self):
        refs = setup.SKILL / "references"

        def example(name):
            text = (refs / (name + ".md")).read_text("utf8")
            return json.loads(re.search(r"\x60{3}json\s*\n(.*?)\n\x60{3}", text, re.S)[1])

        checks = self.base / "checks"
        checks.mkdir()
        (checks / "counts.txt").write_text(
            "input 4: one match\ninput 5: one match\ninput 6: one match\n", "utf8"
        )
        (checks / "bins.py").write_text(
            "bins = [(0,5),(5,10)]\nfor n in (4,5,6):\n    hits=sum(a<=n<b for a,b in bins)\n    assert hits==1\n",
            "utf8",
        )
        for name, manual, kind in [("capture", False, "summary"), ("provenance", True, "question")]:
            rec = self.commit(example(name), manual)
            self.assertEqual(self.recall("--kind", kind)[0]["id"], rec["id"])
        self.assertFalse(self.recall("--kind", "decision"))
        english = dict(draft(), title=draft()["title_en"])
        record = self.commit(english)
        self.assertEqual(L.load(self.root)[1][record["id"]]["title"], english["title"])
        self.assertEqual(set(L.KIND_ALIASES.values()), set(L.ROLES))
        self.assertEqual({x["speaker"] for x in self.recall("--all")}, {"用户", "Agent"})


class Retrieval(TemporaryVault):
    def test_incremental_reuse(self):
        self.commit(draft())
        before = self.shelf.refresh()[1]
        self.assertIs(self.shelf.refresh()[1], before)
        self.assertEqual(self.shelf.changed, 0)
        self.commit(dict(draft(), topic="另一个测试主题"))
        self.assertEqual(len(self.shelf.refresh()[1]), 2)
        self.assertEqual(len(before), 1)
        self.assertEqual(self.shelf.changed, 3)
        self.assertEqual(self.shelf.refresh(force=True), L.load(self.root))

    def test_no_nearby_part_or_quantity(self):
        self.commit(dict(draft(), aliases=["AA-21-B", "12 ms", "FW-21.3", "7.2毫秒", "A12"]))
        for q in ("AA-21", "2 ms", "FW-21", "2毫秒", "A1"):
            with self.subTest(q=q):
                self.assertFalse(self.recall(q))
                self.assertFalse(self.recall(q, "--mode", "literal"))
                self.assertFalse(self.recall(q, "--term", "尾部空格"))
        for q in ("AA-21-B", "12 ms", "FW-21.3", "7.2毫秒", "A12"):
            self.assertEqual(len(self.recall(q)), 1)

    def test_identifiers_and_quantities(self):
        self.commit(dict(draft(), aliases=["CLOCK_861", "1200 KB", "12 ms timeout"]))
        rows = L.load(self.root)[1]
        i = next(iter(rows))
        lex = retrieval.Lexicon(rows)
        strong = {i: 0.93}
        self.assertFalse(lex.rank("Why did CLOCK_86 fail?", [], strong, rows, 4))
        self.assertFalse(lex.rank("What is the limit for 200 KB storage?", [], strong, rows, 4))
        self.assertTrue(lex.rank("What is the 12ms timeout?", [], strong, rows, 4))
        self.assertTrue(lex.rank("What is the delay?", ["12 毫秒"], strong, rows, 4))
        self.assertFalse(self.recall("CLOCK_86"))
        self.assertEqual([r["id"] for r in self.recall("CLOCK_861")], [i])

    def test_conditional_lexical_candidate_has_no_invented_cosine(self):
        self.commit(draft())
        i = self.commit(
            dict(
                draft(),
                topic="核对本地记录",
                title="检查语言和编码",
                title_en="Inspect character encoding",
                summary_en="A character encoding mismatch may corrupt strings.",
            )
        )["id"]
        rows = L.load(self.root)[1]
        lex = retrieval.Lexicon(rows)
        j = next(k for k in rows if k != i)
        text = "Unexpected character encoding mismatch"
        extras = ["语言和编码突然改变"]
        out = lex.rank(text, extras, {j: 0.535}, rows, 4)
        self.assertEqual(list(out), [i])
        self.assertTrue(out[i]["review_required"])
        self.assertEqual(out[i]["via"], "term-review")
        self.assertNotIn("score", out[i])
        self.assertFalse(lex.rank(text, extras, {j: 0.535}, {j: rows[j]}, 4))
        self.assertFalse(lex.rank(text, ["CLOCK_80"], {j: 0.535}, rows, 4))

    def test_near_topic_is_not_a_numeric_answer(self):
        self.commit(draft())
        rows = L.load(self.root)[1]
        i = next(iter(rows))
        lex = retrieval.Lexicon(rows)
        self.assertFalse(lex.rank("What is the price of this text editor?", [], {i: 0.69}, rows, 4))
        self.assertFalse(lex.rank("What version is this?", [], {}, rows, 4))

    def test_passage_review_is_scoped_bounded_and_reuses_vectors(self):
        rows = {
            str(i): {
                "id": str(i),
                "title": "Thread pool helpers",
                "body": "Wait for tasks to finish " + str(i),
                "summary": "Wait for tasks to finish.",
            }
            for i in range(4)
        }
        lex = retrieval.Lexicon(rows)
        raw = {str(i): 0.71 - i * 0.005 for i in range(4)}
        batches = []

        async def embed(texts):
            batches.append(len(texts))
            return [
                [1.0, 0.0] if j == 0 or t.endswith("2") else [0.0, 1.0] for j, t in enumerate(texts)
            ]

        lex.embed = embed
        for _ in range(2):
            out = asyncio.run(lex.refine("How can I wait until tasks finish?", [], raw, rows, 4))
            self.assertEqual(list(out), ["2"])
            self.assertTrue(out["2"]["review_required"])
            self.assertEqual(out["2"]["via"], "passage-review")
        self.assertEqual(batches, [5, 1])
        self.assertEqual(asyncio.run(lex.refine("CLOCK_999 failed", [], raw, rows, 4)), {})
        self.assertEqual(batches, [5, 1])

    def test_named_passage_qualification_and_reuse(self):
        self.assertEqual(
            retrieval.named_passage("pkg.ShortName.save_as / save as", "Save."),
            "pkg Short Name save as. Save.",
        )
        self.assertIsNone(retrieval.named_passage("中文 / English", "Test."))
        rows = {
            str(i): {
                "id": str(i),
                "title": "pkg.Renderer.draw_" + str(i),
                "summary": "Render lines.",
                "body": "Render lines using current style " + str(i),
            }
            for i in range(6)
        }
        lex = retrieval.Lexicon(rows)
        raw = {i: 0.7 for i in rows}
        calls = []

        async def embed(texts):
            calls.append(len(texts))
            return [[1.0, 0.0]] + [[0.67, 0.742] for v in texts[1:]]

        lex.embed = embed
        out = asyncio.run(lex.refine("Render lines using current style", [], raw, rows, 4))
        self.assertTrue(out)
        self.assertTrue(all(row["review_required"] for row in out.values()))
        self.assertFalse(
            asyncio.run(
                lex.refine(
                    "Render lines using current style with ABC unsupported glyphs", [], raw, rows, 4
                )
            )
        )
        self.assertEqual(calls, [11, 1])

    def test_mixed_english_question_preserves_chinese_literal_search(self):
        i = self.commit(draft())["id"]
        query = "How do I preserve trailing spaces in a 文本 field?"
        self.assertFalse(engine.chinese_terms_only(query))
        self.assertTrue(engine.chinese_terms_only("CSV 的 UTF-8 末尾空格怎么处理"))
        self.assertTrue(engine.chinese_terms_only("保留文字"))
        m, ids = self.shelf.refresh()
        lex = retrieval.Lexicon(ids)
        client = mock.Mock()
        hit = mock.Mock(file_path=i + ".md", score=0.87)
        client.search = mock.AsyncMock(return_value=mock.Mock(results=[hit]))

        def search(*q):
            return asyncio.run(
                engine.query(client, self.root, m, lex, args(*q), self.shelf.excerpts)
            )

        self.assertEqual(search("尾部空格")[0]["id"], i)
        self.assertEqual(search("尾部空格", "--mode", "literal")[0]["id"], i)
        self.assertFalse(search(query, "--exact"))
        self.assertFalse(search(query, "--speaker", "用户"))
        client.search.assert_not_awaited()
        row = search(query)[0]
        self.assertEqual(row["id"], i)
        self.assertEqual(row["match"]["term"], query)
        self.assertTrue(row["match"]["review_required"])
        self.assertEqual(client.search.call_args.args[0]["text"], query)

    def test_filters_before_and_after_search(self):
        self.commit(draft())
        self.assertEqual(len(self.recall("--on", "2025-03-02", "--speaker", "agent")), 1)
        self.assertFalse(self.recall("--on", "2025-03-03"))
        self.assertFalse(self.recall("RUN_077", "--speaker", "用户"))
        self.assertFalse(self.recall("RUN_077", "--project", "其他项目"))
        self.assertFalse(
            self.recall("--from", "2025-03-02T09:00:00+08:00", "--to", "2025-03-02T10:00:00+08:00")
        )
        for words in [
            ["--on", "2025-02-29"],
            ["--history", "--as-of", "2025-03-02"],
            ["--tz", "+15:00"],
            ["--unknown", "--on", "2025-03-01"],
        ]:
            with self.assertRaises(ValueError):
                self.recall(*words)

    def test_attachment_identifier_cannot_be_masked_by_a_hint(self):
        self.commit(draft())

        self.assertFalse(self.recall("RUN_07", "--term", "尾部空格"))

        how = self.recall("RUN_077", "--term", "尾部空格")[0]["match"]
        self.assertEqual(how["via"], "attachment")
        self.assertIn("示例/", how["matched_file"])
        candidate = self.recall("Which CPU is required for RUN_998?", "--term", "尾部空格")

        self.assertTrue(not candidate or candidate[0]["match"]["review_required"])

    def test_exact_original_preserves_units_case_and_boundaries(self):
        self.commit(dialogue("sample", "用户陈述", "用户", "AA-21-B uses 2 MW.  A  gap."), True)
        for term in ["AA-21", "2 mW", "2 ＭＷ", "A gap", "aa-21-b"]:
            self.assertFalse(self.recall(term, "--exact", "--speaker", "user"), term)
        for term in ["AA-21-B", "2 MW", "A  gap"]:
            self.assertEqual(
                self.recall(term, "--exact", "--speaker", "user")[0]["match"]["via"], "original"
            )

    def test_warm_hint_matches_offline(self):
        self.commit(draft())
        m, rows = self.shelf.refresh()
        q = args("nonsense", "--term", "空格尾部")
        lex = retrieval.Lexicon(rows)

        def find(client):
            return asyncio.run(engine.query(client, self.root, m, lex, q, self.shelf.excerpts))

        self.assertTrue(find(None))
        self.assertEqual(find(None), find(object()))


class Attribution(TemporaryVault):
    def test_revision_expiry_and_history(self):
        v1 = self.commit(draft())["id"]
        x = dict(
            draft(),
            limits="修订后的限制。",
            expected_version=1,
            supersedes=v1,
            valid_from="2025-03-04",
            valid_until="2025-03-06",
        )
        v2 = self.commit(x)["id"]
        self.assertEqual(self.recall("--as-of", "2025-03-03")[0]["id"], v1)
        self.assertEqual(self.recall("--as-of", "2025-03-04")[0]["id"], v2)
        self.assertEqual(kb.brief_row(self.recall("--as-of", "2025-03-04")[0])["supersedes"], v1)
        self.assertNotIn("superseded_by", kb.brief_row(self.recall("--as-of", "2025-03-03")[0]))
        self.assertFalse(self.recall("--as-of", "2025-03-06"))
        self.assertEqual(len(self.recall("--history")), 2)
        self.assertEqual(
            [r["id"] for r in engine.lookup(self.root, *L.load(self.root), "chain", v1)], [v1, v2]
        )

        with self.assertRaises(ValueError):
            self.preview(dict(x, limits="过时的写入。"))

    def test_undated_is_not_backfilled(self):
        self.commit(dict(draft(), event_at=None, time_basis="没有可核日期"))
        self.assertEqual(len(self.recall("--unknown")), 1)
        self.assertFalse(self.recall("--as-of", "2025-03-04"))

        self.assertFalse(self.recall("--time", "recorded", "--as-of", "2025-03-04"))

    def test_scope_clock_boundary_without_edit(self):
        self.commit(dict(draft(), valid_until="2030-05-01T10:00:00Z"))
        lex = retrieval.Lexicon(L.load(self.root)[1])
        bound = L.stamp("2030-05-01T10:00:00Z")
        opt = args()
        with (
            mock.patch.object(retrieval.time, "time", return_value=bound - 1),
            mock.patch.object(retrieval, "view", return_value=["first"]) as call,
        ):
            self.assertEqual(lex.scope(opt), ["first"])
            self.assertEqual(lex.scope(opt), ["first"])
            self.assertEqual(call.call_count, 1)
        with (
            mock.patch.object(retrieval.time, "time", return_value=bound),
            mock.patch.object(retrieval, "view", return_value=[]),
        ):
            self.assertEqual(lex.scope(opt), [])

    def test_no_opposition_withdrawal_or_trial_as_approval(self):
        self.commit(dialogue("idea", "Agent建议", "Agent", "建议采用双缓存。", "2025-03-01"), True)

        def linked(quote, ident="proposed"):
            x = dialogue(ident, "用户决定", "用户", quote, "2025-03-03")
            x.update(intent_quote=quote, acceptance="双缓存", adopts=["idea"])
            return x

        for quote in (
            "我反对采用双缓存。",
            "撤销采用双缓存的决定。",
            "作废采用双缓存的决定。",
            "若测试通过，就采用双缓存。",
            "同意双缓存试运行一周。",
            "测试通过后再采用双缓存。",
            "同意先等测试通过后再采用双缓存。",
            "撤回我同意采用双缓存的决定。",
            "同意采用双缓存，但仅限试点。",
        ):
            with self.subTest(quote=quote), self.assertRaises(ValueError):
                self.preview(linked(quote), True)
        self.commit(linked("我同意采用双缓存。", "yes"), True)
        wrong = linked("撤销采用双缓存的决定。", "revoked")
        wrong.update(supersedes="yes", expected_version=1)
        with self.assertRaises(ValueError):
            self.preview(wrong, True)
        del wrong["adopts"], wrong["acceptance"]
        wrong["message"]["event_at"] = None
        self.commit(wrong, True)
        self.assertEqual([r["id"] for r in self.recall("--unconfirmed")], ["idea"])
        history = self.recall("--kind", "Agent建议", "--as-of", "2025-04-01")[0]
        self.assertIn("timeline_warning", history)
        self.assertIn("timeline_warning", kb.brief_row(history))
        self.assertFalse(history["active_adoptions"])
        ambiguous = self.recall("--unconfirmed", "--as-of", "2025-04-01")[0]
        self.assertEqual(ambiguous["adopted_by"], ["yes"])
        self.assertIn("timeline_warning", ambiguous)
        self.assertEqual(
            self.recall("--unconfirmed", "--as-of", "2099-01-01", "--time", "recorded")[0]["id"],
            "idea",
        )

    def test_one_action_and_ordered_dates_before_linking(self):
        s = dialogue("one", "Agent建议", "Agent", "建议采用示例甲。", "2025-01-05")
        self.commit(dict(s, valid_until="2025-01-08"), True)

        def link(q, when="2025-01-06"):
            x = dialogue("approval", "用户决定", "用户", q, when)
            return dict(x, adopts=["one"], intent_quote=q, acceptance="示例甲")

        for q in (
            "同意停止示例甲。",
            "同意示例甲以外的全部方案。",
            "同意示例乙，示例甲另议。",
            "同意示例甲，需经老师审批。",
            "同意删除示例甲。",
        ):
            with self.subTest(q=q), self.assertRaises(ValueError):
                self.preview(link(q), True)
        for at in ("2025-01-05T00:01:00+08:00", "2025-01-05", "2025-01-08"):
            with self.subTest(at=at), self.assertRaises(ValueError):
                self.preview(link("同意采用示例甲。", at), True)
        self.assertEqual(self.preview(link("同意采用示例甲。"), True)["state"], "preview")
        for n, text in enumerate(
            (
                "建议避免采用示例甲。",
                "我建议移除示例甲。",
                "建议推迟示例甲。",
                "建议暂时考虑示例甲。",
            )
        ):
            i = "other-" + str(n)
            self.commit(dialogue(i, "Agent建议", "Agent", text, "2025-01-05"), True)
            with self.subTest(text=text), self.assertRaises(ValueError):
                self.preview(dict(link("同意采用示例甲。"), adopts=[i]), True)
        self.assertEqual(
            len(self.recall("--unconfirmed", "--limit", "10", "--as-of", "2025-01-07")), 5
        )
        self.assertEqual(
            len(self.recall("--unconfirmed", "--limit", "10", "--as-of", "2025-01-08")), 4
        )

    def test_no_retroactive_adoption(self):
        self.commit(dialogue("idea", "Agent建议", "Agent", "建议采用双缓存。", "2025-03-01"), True)
        x = dialogue("yes", "用户决定", "用户", "我同意采用双缓存。", "2025-03-03")
        x.update(intent_quote="同意采用双缓存", acceptance="双缓存", adopts=["idea"])
        for start in ("2025-02-10", "2025-03-02"):
            with self.assertRaises(ValueError):
                self.preview(dict(x, valid_from=start), True)
        with self.assertRaises(ValueError):
            self.preview(dict(x, message=dict(x["message"], event_at=None)), True)
        self.commit(x, True)
        rows = L.load(self.root)[1]
        rows["yes"]["valid_from"] = "2025-02-10"
        self.assertEqual(L.view(rows, args("--all", "--as-of", "2025-02-15")), [])
        self.assertEqual(
            [r["id"] for r in L.view(rows, args("--unconfirmed", "--as-of", "2025-03-02"))],
            ["idea"],
        )
        self.assertEqual(L.view(rows, args("--unconfirmed", "--as-of", "2025-03-03")), [])

    def test_preserve_case_sensitive_decisions(self):
        self.commit(
            dialogue("power", "Agent建议", "Agent", "建议把功率设为 2 MW。", "2025-03-01"), True
        )
        for suffix in ("mW", "mw", "ＭＷ", "MW"):
            text = "同意把功率设为 2 " + suffix + "。"
            x = dialogue("decision", "用户决定", "用户", text, "2025-03-02")
            x.update(intent_quote=text, acceptance="把功率设为 2", adopts=["power"])
            if suffix == "MW":
                self.commit(x, True)
            else:
                with self.assertRaises(ValueError):
                    self.preview(x, True)
        for prefix in ("不再同意", "不同意", "不再批准", "取消授权"):
            text = prefix + "把功率设为 2 MW。"
            y = dialogue("new", "用户更正", "用户", text, "2025-03-03")
            with self.assertRaisesRegex(ValueError, "chain"):
                self.preview(dict(y, intent_quote=text), True)

    def test_scoped_adoption_then_explicit_withdrawal(self):
        self.commit(dialogue("pdf", "Agent建议", "Agent", "我建议把报表导出为 PDF。"), True)
        self.commit(dialogue("cloud", "Agent建议", "Agent", "我建议同步到云端。"), True)
        for quote, ideas in [
            ("同意把报表导出为 PDF。", ["pdf", "cloud"]),
            ("同意把报表导出为 PDF。", ["cloud"]),
            ("只要团队完成校验，我就同意把报表导出为 PDF。", ["pdf"]),
            ("同意把报表导出为 PDF，先试行一周。", ["pdf"]),
        ]:
            x = dialogue("bad", "用户决定", "用户", quote, "2025-03-04")
            x.update(intent_quote="同意把报表导出为 PDF", acceptance="导出为 PDF", adopts=ideas)
            with self.assertRaises(ValueError):
                self.preview(x, True)
        x = dialogue("yes", "用户决定", "用户", "同意把报表导出为 PDF。", "2025-03-04")
        x.update(intent_quote="同意把报表导出为 PDF", acceptance="导出为 PDF", adopts=["pdf"])
        self.commit(x, True)
        x = dialogue("reverse", "用户更正", "用户", "撤回导出为 PDF 的决定。", "2025-03-05")
        x.update(intent_quote="撤回导出为 PDF 的决定")
        with self.assertRaises(ValueError):
            self.preview(x, True)
        x.update(expected_version=1, supersedes="yes", type="用户决定")
        self.commit(x, True)

        def pending(at):
            return {r["id"] for r in self.recall("--unconfirmed", "--as-of", at)}

        self.assertEqual(pending("2025-03-04"), {"cloud"})
        self.assertEqual(pending("2025-03-05"), {"cloud", "pdf"})

    def test_adoption_and_roles(self):
        self.commit(dialogue("idea", "Agent建议", "Agent", "建议明天导出。"), True)
        self.commit(dialogue("ask", "用户提问", "用户", "能导出吗？"), True)
        self.assertEqual(self.recall(), [])
        self.assertEqual(self.recall("--unconfirmed")[0]["id"], "idea")
        self.assertEqual(
            self.recall("--speaker", "用户", "--on", "2025-03-02", "--tz=-05:00")[0]["id"], "ask"
        )
        x = dialogue("yes", "用户决定", "用户", "我同意明天导出。", "2025-03-04")
        x.update(intent_quote="同意明天导出", acceptance="明天导出", adopts=["idea"])
        self.commit(x, True)
        self.assertFalse(self.recall("--unconfirmed"))
        self.assertEqual(self.recall("--as-of", "2025-03-03", "--unconfirmed")[0]["id"], "idea")
        r = self.recall("--kind", "Agent建议")[0]
        self.assertEqual((r["speaker"], r["active_adoptions"]), ("Agent", ["yes"]))

    def test_qualified_instructions_and_plain_assembly_notes(self):
        for text in ("请检查文件是否完整。", "请验证导出的报表能否在旧版软件中打开。"):
            x = dialogue("check", "用户要求", "用户", text)
            self.assertEqual(self.preview(dict(x, intent_quote=text), True)["state"], "preview")
        for text in ("仅限组装测试", "仅供组件开发使用"):
            self.proof.write_text(text, "utf8")
            self.assertEqual(self.preview(draft())["state"], "preview")
        question = "请问是否可以检查文件。"
        with self.assertRaises(ValueError):
            self.preview(
                dict(dialogue("ask", "用户要求", "用户", question), intent_quote=question), True
            )

    def test_no_assumed_acceptance(self):
        for q in (
            "能否启用自动归档",
            "要不要把报表导出为 PDF",
            "我在想要不要选 PDF。",
            "Should we use this",
        ):
            x = dialogue("ask", "用户决定", "用户", q)
            with self.assertRaisesRegex(ValueError, "用户提问"):
                self.preview(dict(x, intent_quote=q), True)
            self.assertEqual(self.preview(dict(x, type="用户提问"), True)["state"], "preview")
        self.commit(dialogue("idea", "Agent建议", "Agent", "建议明天导出。"), True)
        for quote in ("我同意明天导出吗？", "我没有同意明天导出。", "如果时间允许就同意明天导出。"):
            x = dialogue("no", "用户决定", "用户", quote)
            x.update(intent_quote="同意明天导出", acceptance="明天导出", adopts=["idea"])
            with self.assertRaises(ValueError):
                self.preview(x, True)
        with self.assertRaises(ValueError):
            self.preview(dialogue("wrong", "Agent建议", "用户", "这是一句提问吗？"), True)

    def test_immutable_original_quotation(self):
        self.commit(dialogue("question", "用户提问", "用户", "是这个吗？"), True)
        m, ids = L.load(self.root)
        r = copy.deepcopy(ids["question"])
        r["body"] = "换一句话"
        raw = {
            ref["file"]: L.transcript((self.root / ref["file"]).read_bytes()) for ref in r["source"]
        }
        with self.assertRaises(ValueError):
            L.verify_voice(r, raw)

    def test_demo_permissions_and_time(self):
        lib = self.dir / "story"
        lib.mkdir()
        setup.initialize(lib, True)
        self.root = lib
        self.shelf = L.Shelf(lib, L.load(lib)[0]["library_id"])
        self.assertEqual(self.recall("--speaker", "user")[0]["id"], "demo-v2")
        self.assertEqual(
            {x["id"] for x in self.recall("--speaker", "source")}, {"demo-sort", "demo-utf8"}
        )
        self.assertEqual(self.recall("--kind", "suggestion")[0]["speaker"], "Agent")
        self.assertEqual(
            self.recall("--as-of", "2025-01-03", "--kind", "decision")[0]["id"], "demo-v1"
        )
        self.assertEqual(self.recall("--as-of", "2025-01-03", "--unconfirmed"), [])
        self.assertEqual(self.recall("--kind", "suggestion")[0]["active_adoptions"], [])
        self.assertEqual(self.recall("--unconfirmed")[0]["id"], "demo-proposal")

    def test_backdated_withdrawal_and_undated_proposal(self):
        self.commit(
            dialogue("idea", "Agent建议", "Agent", "I suggest exporting PNG.", "2025-05-01"), True
        )
        x = dialogue("yes", "用户决定", "用户", "I approve exporting PNG.", "2025-05-02")
        x.update(
            intent_quote="I approve exporting PNG.", adopts=["idea"], acceptance="exporting PNG"
        )
        self.commit(x, True)
        y = dialogue("no", "用户决定", "用户", "I withdraw the previous approval.", "2025-05-10")
        y.update(
            intent_quote="I withdraw the previous approval.",
            expected_version=1,
            supersedes="yes",
            valid_from="2025-05-01",
        )
        self.commit(y, True)
        self.assertFalse(self.recall("--as-of", "2025-05-03", "--unconfirmed"))
        self.assertEqual(self.recall("--as-of", "2025-05-11", "--unconfirmed")[0]["id"], "idea")
        z = dialogue("changed", "Agent建议", "Agent", "I suggest exporting JPEG.", None)
        z.update(expected_version=1, supersedes="idea")
        self.commit(z, True)
        result = self.recall("--as-of", "2025-05-03", "--unconfirmed")[0]
        self.assertTrue(result["timeline_warning"])
        self.assertFalse(result["active_adoptions"])


class CaptureSafety(TemporaryVault):
    def test_preview_read_only_and_save_idempotent(self):
        x = draft()
        old = engine.fingerprint(self.root)
        info = self.preview(x)
        self.assertEqual(old, engine.fingerprint(self.root))
        self.assertEqual(info["version"], 1)
        saved = self.commit(x)
        self.assertEqual(saved["id"], info["id"])
        self.assertEqual(self.preview(x)["state"], "unchanged")
        self.assertEqual(len(self.recall()), 1)
        self.assertEqual(self.recall()[0]["type"], "Agent归纳")

    def test_token_bound_to_proof_and_root(self):
        info = self.preview(draft())
        b = self.proof.read_bytes()
        self.proof.write_bytes(b"!" + b)
        with self.assertRaises(ValueError):
            intake.persist(self.root, self.base, self.draft, False, self.uid, info["token"])
        self.proof.write_bytes(b)
        other = self.dir / "copy"
        other.mkdir()
        uid = setup.initialize(other)["library_id"]
        with self.assertRaises(ValueError):
            intake.persist(other, self.base, self.draft, False, uid, info["token"])
        self.assertEqual(self.recall(), [])

    def test_commit_refuses_names_changed_on_disk(self):
        with mock.patch.object(intake, "inventory", return_value={"unexpected": None}):
            with self.assertRaisesRegex(ValueError, "实际文件名"):
                self.commit(draft())
        self.assertEqual(L.load(self.root)[0]["files"], {})

    def test_rollback_on_interrupted_commit(self):
        info = self.preview(draft())
        with mock.patch.object(intake, "atomic", side_effect=OSError("simulated interruption")):
            with self.assertRaises(OSError):
                intake.persist(self.root, self.base, self.draft, False, self.uid, info["token"])
        self.assertEqual(L.load(self.root)[0]["files"], {})
        self.assertFalse((self.root / ".v4-write.lock").exists())

    def test_hard_link_refused(self):
        self.commit(draft())
        f = next((self.root / "notes").glob("*.md"))
        try:
            os.link(f, self.base / "second.md")
        except OSError:
            self.skipTest("hardlinks unavailable")
        with self.assertRaises(ValueError):
            L.load(self.root)

    def test_busy_and_stale_lease(self):
        self.shelf.refresh()
        with engine.exclusive(self.root / ".v4-write.lock"):
            with self.assertRaises(ValueError):
                self.shelf.refresh()
            with self.assertRaises(ValueError):
                self.commit(draft())
        path = self.dir / "session.lock"
        with warm.lease(path) as acquired:
            self.assertTrue(acquired)
            with warm.lease(path) as other:
                self.assertFalse(other)
        with warm.lease(path) as again:
            self.assertTrue(again)

    def test_forged_mtime_returned_page_proof_and_example(self):
        self.commit(draft())
        m, rows = self.shelf.refresh()
        r = next(iter(rows.values()))
        for f in m["files"]:
            p = self.root / f
            original = p.read_bytes()
            st = p.stat()
            try:
                p.write_bytes(original[:-1] + b"!")
                os.utime(p, ns=(st.st_atime_ns, st.st_mtime_ns))
                with self.assertRaises(ValueError):
                    engine.ensure_evidence(self.root, m, r, rows)
                with self.assertRaises(ValueError):
                    L.load(self.root)
            finally:
                p.write_bytes(original)
            self.assertEqual(len(self.recall()), 1)

    def test_sensitive_markings_and_attribution(self):
        for text in (
            "仅供内部使用",
            "请勿外传",
            "仅供组内使用",
            "INTERNAL USE ONLY",
            "Do not distribute",
        ):
            self.proof.write_text("ordinary information\n" + text + "\n", "utf-8")
            with self.assertRaises(ValueError):
                self.preview(draft())
        self.proof.write_text("User: Can we ship?\nAssistant: Wait.", "utf-8")
        with self.assertRaises(ValueError):
            self.preview(draft())
        self.proof.write_text("https://example.invalid/docs", "utf-8")
        self.assertEqual(self.preview(draft())["state"], "preview")
        for fields in [
            {"steps": ["用户已最终确定该方案"]},
            {"steps": ["用户说采用双缓存"]},
            {"summary_en": "The user has chosen to retain only this approach."},
        ]:
            with self.assertRaises(ValueError):
                self.preview(dict(draft(), **fields))

    def test_fullwidth_secret_fields_and_internal_markers(self):
        for text in (
            "密码：FAKE_ONLY_123",
            "密钥：FAKE_DEMO",
            "ｐａｓｓｗｏｒｄ＝test",
            "令牌：模拟内容",
        ):
            self.proof.write_text(text, "utf-8")
            with self.assertRaises(ValueError):
                self.preview(draft())
        for text in ("内部资料", "禁止转发", "请勿转发"):
            self.proof.write_text("safe line\n" + text, "utf-8")
            with self.assertRaises(ValueError):
                self.preview(draft())
        self.proof.write_text("ＵＴＦ－８：全角文字", "utf-8")
        saved = self.preview(draft())
        self.assertIn("ＵＴＦ－８：全角文字\n", saved["files"].values())

    @unittest.skipUnless(os.name == "nt", "Windows hidden attributes")
    def test_windows_hidden_proof_file_and_folder(self):
        import ctypes

        change = ctypes.windll.kernel32.SetFileAttributesW
        folder = self.base / "sample"
        folder.mkdir()
        report = folder / "report.txt"
        report.write_bytes(self.proof.read_bytes())
        x = dict(draft(), proof=[dict(file="sample/report.txt", first=1, last=1)])
        for p in (report, folder):
            prior = p.lstat().st_file_attributes
            self.assertTrue(change(str(p), prior | 2))
            try:
                with self.assertRaisesRegex(ValueError, "隐藏"):
                    self.preview(x)
            finally:
                self.assertTrue(change(str(p), prior))
        self.assertEqual(self.preview(x)["state"], "preview")

    def test_plain_token_or_structured_dialogue(self):
        for x in (
            "> 用户说：同意。",
            "> 用户：同意启用。",
            "**User:** approve testing",
            "## **助手**：测试",
            "本测试仅供本组成员查看",
            "以下材料仅限本组查看",
            "[用户] 把模板改成蓝色。",
            "【助手】 上一版已修复。",
            "token=FAKE_SAMPLE_1234567890123456",
            "https://demo.invalid/path?token=DUMMY_PLAIN_TEXT",
            "session_id=DUMMY_123456",
            "未公开资料，不得分享。",
            "仅供实验室成员查阅",
            '{"role":"user","content":"答复模板改成蓝色。"}',
        ):
            self.proof.write_text(x, "utf8")
            with self.subTest(x=x), self.assertRaises(ValueError):
                self.preview(draft())

    def test_auto_capture_boundaries(self):
        for patch in [
            dict(speaker="用户"),
            dict(adopts=["idea"]),
            dict(observed="用户决定采用本方法"),
            dict(project="../outside"),
            dict(title="example@example.invalid"),
            dict(observed="仅限组内"),
            dict(proof=[dict(file="../outside.txt", first=1, last=2)]),
            dict(revision="file:///test"),
            dict(event_at="2099-12-31"),
            dict(steps=[]),
            dict(expected_version=1, supersedes="absent"),
        ]:
            with self.subTest(patch=patch):
                with self.assertRaises((ValueError, OSError)):
                    self.preview(dict(draft(), **patch))
        self.assertEqual(self.recall(), [])

    def test_restricted_source_file(self):
        for content in ["仅限组内\n", "user: a quotation\n", "\x00binary\n"]:
            self.proof.write_text(content, "utf8")
            with self.assertRaises(ValueError):
                self.preview(draft())

    def test_short_write_does_not_leave_corrupt_vault(self):
        details = self.preview(draft())
        actual_open = Path.open

        def partial(path, *args, **kwargs):
            stream = actual_open(path, *args, **kwargs)
            if args and args[0] == "xb" and path.suffix == ".md":
                raw = stream.write

                def fail(b):
                    raw(b[:10])
                    raise OSError("out of space")

                stream.write = fail
            return stream

        with mock.patch.object(Path, "open", partial):
            with self.assertRaisesRegex(OSError, "out of space"):
                intake.persist(self.root, self.base, self.draft, False, self.uid, details["token"])
        self.assertEqual(L.load(self.root)[0]["files"], {})
        self.assertFalse((self.root / ".v4-write.lock").exists())
        self.commit(draft())


if __name__ == "__main__":
    unittest.main()
