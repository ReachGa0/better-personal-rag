# SPDX-License-Identifier: AGPL-3.0-or-later
"""Optional Tk smoke test. Run on a desktop with test folders, never on a real library."""

import sys
import tempfile
import time
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/better-personal-rag/scripts"))
import launcher
import workbench


class TestWindow(tk.Tk):
    def readprofile(self, *args):
        pass


class DeskTests(unittest.TestCase):
    def test_shortcuts_navigation_and_safe_save(self):
        with tempfile.TemporaryDirectory() as temp:
            self.directory = Path(temp).resolve()
            (self.directory / "source.md").write_bytes("# 茶\n\nInfuse for a minute. #tea".encode())
            self.errors = []
            win = self.win = TestWindow()
            win.report_callback_exception = lambda kind, error, tb: self.errors.append(error)
            with (patch("tkinter.messagebox.showerror", side_effect=AssertionError("dialog")),
                  patch("tkinter.messagebox.askyesnocancel", return_value=None),
                  patch("tkinter.messagebox.askyesno", return_value=False),
                  patch.object(launcher, "ZH", True)):
                try:
                    desk = self.desk = workbench.Desk(win)
                    desk.language()
                    self.assertFalse(launcher.ZH)
                    desk.choose(self.directory)
                    self.pump()
                    self.assertEqual(desk.info.cget("text"), "1 note")
                    desk.term.set("#tea")
                    self.assertEqual(desk.rows, ["source.md"])
                    desk.term.set("")
                    desk.open_name("source.md")
                    self.shortcut("k")
                    self.assertEqual(desk.editor.get("1.0", "end-1c"), desk.doc.text)
                    self.assertEqual(win.focus_get(), desk.query)
                    self.assertFalse(desk.dirty)
                    desk.term.set("minute")
                    desk.query.event_generate("<Return>")
                    self.pump()
                    desk.open_row()
                    self.assertTrue(desk.editor.tag_ranges("found"))
                    self.shortcut("n")
                    self.assertEqual(desk.doc.name, "")
                    desk.editor.insert("insert", "# Two\n[[茶]] #tea")
                    self.pump()
                    desk.home()  # cancelled
                    self.assertTrue(desk.dirty)
                    self.shortcut("s")
                    self.assertEqual((self.directory / "Two.md").read_text("utf8"), "# Two\n[[茶]] #tea")
                    self.assertEqual(len(desk.refbar.winfo_children()), 1)
                    desk.open_name("source.md")
                    self.assertEqual(len(desk.refbar.winfo_children()), 1)
                    desk.editor.insert("end", " edit")
                    self.pump()
                    source = self.directory / "source.md"
                    source.write_bytes(b"changed")
                    self.assertFalse(desk.save())
                    self.assertEqual(source.read_bytes(), b"changed")
                    self.assertTrue(desk.dirty)
                    with patch("tkinter.messagebox.askyesno", return_value=True):
                        self.assertTrue(desk.save())
                    self.assertNotEqual(desk.doc.name, "source.md")
                    desk.today()
                    self.assertEqual(len(list(self.directory.iterdir())), 3)
                    for i in range(240):
                        name = f"{i}.md"
                        desk.cards[name] = workbench.journal.analyze(f"#topic{i:03}", name, i)
                    desk.draw_nav()
                    self.pump()
                    self.assertLess(len(desk.nav.find_all()), 180)
                    desk.nav.yview_moveto(1)
                    self.pump()
                    self.assertIn("topic239", [desk.nav.itemcget(x, "text") for x in desk.nav.find_all()
                                               if desk.nav.type(x) == "text"])
                    desk.home()
                    self.assertIsNone(desk.book)
                    self.assertFalse(desk.rows or desk.hits)
                    self.pump()
                finally:
                    win.destroy()

    def shortcut(self, key):
        self.desk.editor.focus_force()
        self.pump()
        self.desk.editor.event_generate(f"<{workbench.KEY}-{key}>")
        self.pump()

    def pump(self):
        limit = time.monotonic() + 15
        self.win.update()
        while self.desk.busy:
            self.assertLess(time.monotonic(), limit)
            time.sleep(.01)
            self.win.update()
        self.assertEqual(self.errors, [])


if __name__ == "__main__":
    unittest.main()
