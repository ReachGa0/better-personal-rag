# SPDX-License-Identifier: AGPL-3.0-or-later
"""Optional local Markdown desk. Plain text only. Nothing is written until Save."""

import os
import queue
import re
import sys
import threading
import tkinter as tk
from collections import Counter
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, font, messagebox
from types import SimpleNamespace

if __name__ == "__main__" and not getattr(sys, "frozen", False):
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import desktop
import folder
import journal
import launcher
from launcher import tr

INK, BODY, MUTED = "#142540", "#344761", "#60728c"
BLUE, ACTIVE, TINT = "#235bdd", "#1748ba", "#e8f0ff"
PAPER, RAIL, EDGE = "#ffffff", "#f2f6fc", "#e2e8f1"
TEAL, RUST = "#007966", "#a65124"
TAGS = (BLUE, TEAL, "#8053b0", RUST)
FONT = "Segoe UI" if os.name == "nt" else ("Helvetica Neue" if sys.platform == "darwin" else "DejaVu Sans")
KEY = "Command" if sys.platform == "darwin" else "Control"
SHORT = "⌘" if KEY == "Command" else "Ctrl+"

# Small icons use the same 24-unit grid on high-DPI screens.
STROKES = {
    "plus": [(5, 12, 19, 12), (12, 5, 12, 19)],
    "folder": [(2, 19, 2, 5, 9, 5, 11, 8, 22, 8, 22, 19, 2, 19), (3, 11, 21, 11)],
    "clock": [(12, 6, 12, 12, 16, 14)],
    "calendar": [(3, 6, 21, 6, 21, 21, 3, 21, 3, 6), (7, 3, 7, 8), (17, 3, 17, 8),
                 (3, 11, 21, 11), (9, 16, 15, 16)],
    "note": [(4, 3, 15, 3, 20, 8, 20, 21, 4, 21, 4, 3), (14, 3, 14, 9, 20, 9),
             (8, 12, 15, 12), (8, 16, 13, 16)],
    "search": [(15, 15, 21, 21)],
    "check": [(4, 12, 10, 18, 20, 6)],
    "back": [(9, 7, 4, 12, 9, 17), (4, 12, 20, 12)],
    "down": [(6, 10, 12, 16, 18, 10)],
    "reload": [(20, 4, 20, 10, 14, 10), (4, 20, 4, 14, 10, 14)],
    "link": [(9, 8, 11, 8, 16, 3, 20, 3, 22, 6, 22, 9, 17, 14, 15, 14),
             (9, 14, 15, 8), (9, 9, 7, 9, 2, 14, 2, 18, 5, 21, 9, 21, 14, 16, 14, 14)],
    "lock": [(6, 10, 6, 8, 7, 5, 10, 3, 14, 3, 17, 5, 18, 8, 18, 10),
             (4, 10, 20, 10, 20, 21, 4, 21, 4, 10), (12, 14, 12, 17)],
}


def icon(c, kind, x, y, size, color):
    r = size / 24

    def points(*coords):
        return [(y if i % 2 else x) + (v - 12) * r for i, v in enumerate(coords)]

    def stroke(*coords, fill=color, weight=1.9):
        c.create_line(*points(*coords), fill=fill, width=max(1, r * weight),
                      capstyle="round", joinstyle="round")

    if kind == "logo":
        stroke(1.5, 15, 12, 20.5, 22.5, 15, fill="#1644c8", weight=2.7)
        stroke(1.5, 10.5, 12, 16, 22.5, 10.5, fill="#2464f6", weight=2.7)
        c.create_polygon(*points(0, 6.5, 12, 0.5, 24, 6.5, 12, 12.5), fill="#367dff")
        c.create_polygon(*points(1, 6, 12, 1, 23, 6, 12, 7), fill="#78cfff")
    if kind in ("clock", "search"):
        c.create_oval(*points(2.5, 2.5, 17 if kind == "search" else 21.5,
                              17 if kind == "search" else 21.5), outline=color, width=max(1, r * 2))
    if kind == "reload":
        for start in (20, 200):
            c.create_arc(*points(4, 4, 20, 20), start=start, extent=140, outline=color,
                         style="arc", width=max(1, r * 2))
    for coords in STROKES.get(kind, ()):
        stroke(*coords)


def tile(c, x, y, w, h, r, fill):
    c.create_polygon(x+r, y, x+w-r, y, x+w, y, x+w, y+r, x+w, y+h-r, x+w, y+h,
                     x+w-r, y+h, x+r, y+h, x, y+h, x, y+h-r, x, y+r, x, y,
                     fill=fill, smooth=True, splinesteps=16)


def trim(face, text, pixels):
    if pixels <= 0:
        return ""
    if face.measure(text) <= pixels:
        return text
    lo, hi = 0, len(text)
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if face.measure(text[:mid] + "…") > pixels:
            hi = mid
        else:
            lo = mid
    return text[:lo] + "…"


class Button(tk.Canvas):
    """Focusable flat button, also usable with Return or Space."""

    def __init__(self, parent, desk, text, action, *, width=100, height=34, symbol="", style="plain",
                 align="center", size=10, weight="bold", base=None):
        self.d, self.text, self.action, self.symbol, self.style = desk, text, action, symbol, style
        self.face, self.align = desk.face(size, weight), align
        self.bg = base or parent.cget("bg")
        super().__init__(parent, width=desk.p(width), height=desk.p(height), bg=self.bg, bd=0,
                         cursor="hand2", takefocus=1, highlightthickness=0)
        self.hover = False
        self.bind("<Configure>", self.paint)
        self.bind("<Enter>", lambda e: self.over(True))
        self.bind("<Leave>", lambda e: self.over(False))
        self.bind("<FocusIn>", self.paint)
        self.bind("<FocusOut>", self.paint)
        for event in ("<ButtonRelease-1>", "<Return>", "<space>"):
            self.bind(event, self.invoke)

    def invoke(self, event=None):
        if (event is None or event.keysym in ("Return", "space") or
                0 <= event.x < self.winfo_width() and 0 <= event.y < self.winfo_height()):
            self.action()
        return "break"

    def over(self, value):
        self.hover = value
        self.paint()

    def set(self, text, style=None, symbol=None):
        self.text = text
        if style:
            self.style = style
        if symbol is not None:
            self.symbol = symbol
        self.paint()

    def paint(self, *_):
        p = self.d.p
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if w < 2:
            return
        hover = self.hover or self.focus_get() == self
        bg, fg = {
            "primary": (ACTIVE if hover else BLUE, PAPER),
            "soft": ("#dae7ff" if hover else TINT, ACTIVE),
            "saved": ("#d6f4e9" if hover else "#e8f7f1", TEAL),
            "plain": ("#e2ebfb" if hover else self.bg, ACTIVE if hover else BODY),
        }[self.style]
        tile(self, 0, 0, w, h, p(9), bg)
        if self.focus_get() == self:
            self.create_rectangle(2, 2, w-2, h-2, dash=(2, 3), outline=fg)
        gap = p(24) if self.symbol and self.text else p(17) if self.symbol else 0
        text = trim(self.face, self.text, w-gap-p(10 if len(self.text) <= 5 else 17))
        x = p(12) if self.align == "left" else (w - self.face.measure(text) - gap) / 2
        if self.symbol:
            icon(self, self.symbol, x+p(8), h/2, p(17), fg)
        self.create_text(x+gap, h/2, anchor="w", text=text, fill=fg, font=self.face)


def canvas(parent, **kw):
    return tk.Canvas(parent, bd=0, highlightthickness=0, **kw)


def rule(parent, **kw):
    tk.Frame(parent, bg=EDGE, height=1, width=1).pack(**kw)


def wheel(event):
    if event.num in (4, 5):
        return -1 if event.num == 4 else 1
    return -1 if event.delta > 0 else 1


def local_date(stamp):
    return datetime.fromtimestamp(stamp).strftime(tr("%b %d", "%m/%d"))


class Scroll(tk.Canvas):
    """A draggable thumb for both text and virtual note lists."""

    def __init__(self, parent, desk, move):
        self.d, self.move, self.pos, self.span = desk, move, 0, 1
        super().__init__(parent, bg=parent["bg"], width=desk.p(11), bd=0, highlightthickness=0)
        self.bind("<Configure>", self.draw)
        self.bind("<Button-1>", self.press)
        self.bind("<B1-Motion>", self.drag)
        self.bind("<Enter>", lambda e: self.itemconfigure("bar", fill=MUTED))
        self.bind("<Leave>", lambda e: self.itemconfigure("bar", fill="#b9c9df"))

    def update_bar(self, low, high):
        self.pos, self.span = float(low), float(high) - float(low)
        self.draw()

    def draw(self, *_):
        self.delete("all")
        self.configure(cursor="hand2" if self.span < 1 else "")
        if self.span < 1:
            h = self.winfo_height()
            self.height = min(h, max(self.d.p(20), self.span*h))
            self.y = (h-self.height) * self.pos / (1-self.span)
            self.create_line(self.winfo_width()/2, self.y+2, self.winfo_width()/2, self.y+self.height-2,
                             fill="#b9c9df", width=self.d.p(4), capstyle="round", tags="bar")

    def press(self, event):
        if self.span < 1:
            dist = event.y - self.y
            self.grip = dist if 0 <= dist <= self.height else self.height/2
            self.drag(event)

    def drag(self, event):
        if self.span < 1 and hasattr(self, "grip"):
            frac = (event.y-self.grip)/max(1, self.winfo_height()-self.height)
            self.move("moveto", min(1, max(0, frac)) * (1-self.span))


class Desk:
    def __init__(self, win, path=None):
        self.win = win
        self.win.title(launcher.TITLE)
        self.win.configure(bg=PAPER)
        self.win.protocol("WM_DELETE_WINDOW", self.close)
        self.scale = max(0.85, float(win.tk.call("tk", "scaling")) * .75)
        self.faces = {}
        families = set(font.families(win))
        self.zh_font = next((f for f in ("Microsoft YaHei UI", "PingFang SC", "Noto Sans CJK SC",
                                         "Microsoft YaHei") if f in families), FONT)
        self.callbacks = []
        self.jobs = queue.SimpleQueue()
        self.serial, self.busy = 0, False
        self.cancel = threading.Event()
        self.waiting = None
        self.book = self.doc = None
        self.highlight_job = None
        win.minsize(min(self.p(884), win.winfo_screenwidth()-32), min(self.p(540), win.winfo_screenheight()-92))
        w = min(self.p(1180), win.winfo_screenwidth() - 32)
        h = min(self.p(756), win.winfo_screenheight() - 92)
        win.geometry(f"{w}x{h}")
        self.logo = tk.PhotoImage(width=32, height=32)
        for cy, col in ((22, "#1644c8"), (16, "#2464f6"), (10, "#367dff")):
            for x in range(1, 31):
                y = abs(x-16)//2
                self.logo.put(col, to=(x, cy-7+y, x+1, cy+8-y))
        self.win.iconphoto(True, self.logo)
        self.home()
        if path is not None:
            self.choose(path)
        self.poll_id = self.win.after(35, self.poll)

    def p(self, value):
        return round(value * self.scale)

    def face(self, size=10, weight="normal", family=None):
        family = family or tr(FONT, self.zh_font)
        key = size, weight, family
        if key not in self.faces:
            self.faces[key] = font.Font(root=self.win, family=family, size=size, weight=weight)
        return self.faces[key]

    def label(self, parent, text, size=10, color=MUTED, bold=False, **kw):
        return tk.Label(parent, text=text, fg=color, bg=parent["bg"], bd=0, padx=0, pady=0,
                        font=self.face(size, "bold" if bold else "normal"), **kw)

    def reset(self):
        self.cancel.set()
        self.cancel = threading.Event()
        if self.highlight_job:
            self.win.after_cancel(self.highlight_job)
            self.highlight_job = None
        for key, cmd in self.callbacks:
            self.win.unbind(key, cmd)
        self.callbacks.clear()
        if hasattr(self, "body"):
            self.body.destroy()
        self.body = tk.Frame(self.win, bg=PAPER)
        self.body.pack(fill="both", expand=True)
        self.serial += 1
        self.waiting = None
        self.book = self.doc = None
        self.cards, self.hits, self.rows, self.nav_rows = {}, {}, [], []
        self.term = self.filter = None
        self.dirty = False

    def brand(self, parent):
        c = canvas(parent, bg=parent["bg"], width=self.p(174), height=self.p(35))
        icon(c, "logo", self.p(16), self.p(18), self.p(29), BLUE)
        c.create_text(self.p(39), self.p(17), text="Better Personal RAG", anchor="w",
                      fill=INK, font=self.face(10, "bold", FONT))
        return c

    def home(self):
        if not self.leave():
            return
        self.reset()
        p, root = self.p, self.body
        root.configure(bg=RAIL)
        head = tk.Frame(root, bg=RAIL)
        head.pack(fill="x", padx=p(32), pady=p(22))
        self.brand(head).pack(side="left")
        Button(head, self, tr("简体中文", "English"), self.language, width=90).pack(side="right")
        card = tk.Frame(root, bg=PAPER, highlightbackground=EDGE, highlightthickness=1)
        card.place(relx=.5, rely=.5, anchor="center", width=p(792), height=p(398))
        art = canvas(card, bg="#e4edff", width=p(307))
        art.pack(side="right", fill="y")
        self.illustration(art)
        intro = tk.Frame(card, bg=PAPER)
        intro.pack(side="left", padx=p(42), fill="x", expand=True)
        self.label(intro, tr("Your Markdown notes", "你的 Markdown 笔记"), 22, INK, True).pack(anchor="w")
        self.label(intro, tr("Write in a local folder. Open an empty one to start,\nor choose a collection you already have.",
                             "选一个空文件夹，写下第一篇笔记。\n也可以打开已有的笔记目录，接着写。"),
                   11, BODY, justify="left").pack(anchor="w", pady=(p(12), p(28)))
        self.open_button = Button(intro, self, tr("Open a notes folder", "打开笔记文件夹"), self.choose,
                                  symbol="folder", height=46, style="primary", size=11)
        self.open_button.pack(fill="x")
        Button(intro, self, tr("Read-only search", "只读搜索"), self.readonly,
               symbol="search", height=42, style="soft").pack(fill="x", pady=p(10))
        self.label(intro, tr("Search Markdown or a managed library without editing.",
                             "只读模式可查普通笔记和正式知识库。"), 9).pack(anchor="w", pady=(p(3), 0))
        self.label(root, tr("Local files   /   No account   /   Nothing saved until you choose Save",
                            "文件留在本地    ·    无需账号    ·    点击保存才会写入"), 10).pack(side="bottom", pady=p(22))

    def illustration(self, c):
        p = self.p
        def pts(*values):
            return [p(v) for v in values]
        for x in range(18, 300, 20):
            for y in range(18, 390, 20):
                c.create_oval(*pts(x, y, x+2, y+2), fill="#becff1", outline="")
        for offset, color in [(48, "#1a4cbf"), (24, "#4085fc"), (0, "#fff")]:
            c.create_polygon(*pts(34, 172+offset, 151, 103+offset, 272, 167+offset, 155, 238+offset),
                             fill=color)
        for a, b in [(111, 165), (133, 178), (155, 190), (176, 201)]:
            c.create_line(*pts(a, b, a+55, b-32), fill="#bbd5fc", width=p(4), capstyle="round")
        c.create_line(*pts(91, 153, 145, 121), width=p(7), fill=BLUE, capstyle="round")
        c.create_polygon(*pts(137, 99, 162, 84, 191, 100, 191, 161, 176, 142, 162, 146, 162, 112),
                         fill="#fdaf46")
        c.create_polygon(*pts(137, 99, 162, 84, 191, 100, 162, 115), fill="#ffd68a")

    def language(self):
        launcher.ZH = not launcher.ZH
        self.home()

    def readonly(self):
        win = tk.Toplevel(self.win, bg=PAPER)
        desktop.Window(win)

    def choose(self, path=None):
        if not self.leave():
            return
        path = path or filedialog.askdirectory(parent=self.win, mustexist=True)
        if not path:
            return
        try:
            book = journal.Book(path)
        except (OSError, ValueError):
            return self.error(tr("Choose a local Markdown folder. Use read-only search for a managed library.",
                                 "请选择普通笔记文件夹。查看正式知识库请用只读搜索。"))
        self.reset()
        self.book = book
        self.filter = ("recent", "")
        self.offset = 0
        self.build()
        self.refresh()

    def build(self):
        p, root = self.p, self.body
        left = tk.Frame(root, bg=RAIL, width=p(201))
        left.pack(side="left", fill="y")
        left.pack_propagate(False)
        self.brand(left).pack(anchor="w", padx=p(16), pady=(p(18), p(21)))
        Button(left, self, tr("New note", "新建笔记"), self.new, style="primary", height=40,
               symbol="plus", size=11).pack(fill="x", padx=p(15))
        footer = tk.Frame(left, bg=RAIL)
        footer.pack(side="bottom", fill="x", padx=p(14), pady=p(14))
        Button(footer, self, tr("Search only", "只读搜索"), self.readonly, symbol="search",
               align="left").pack(fill="x")
        Button(footer, self, tr("Switch folder", "切换文件夹"), self.home, symbol="back",
               align="left").pack(fill="x")
        rule(left, side="bottom", fill="x", padx=p(18))
        self.nav = canvas(left, bg=RAIL, cursor="hand2", yscrollincrement=p(19), takefocus=1)
        self.nav.pack(fill="both", expand=True, pady=(p(16), p(8)))
        nav_scroll = Scroll(self.nav, self, self.nav.yview)
        nav_scroll.place(relx=1, rely=0, relheight=1, anchor="ne")

        def moved(low, high):
            nav_scroll.update_bar(low, high)
            self.paint_nav()

        self.nav.configure(yscrollcommand=moved)
        self.nav.bind("<Button-1>", self.pick_filter)
        self.nav.bind("<Configure>", self.draw_nav)
        self.nav.bind("<Motion>", self.nav_cursor)
        for ev in ("<MouseWheel>", "<Button-4>", "<Button-5>", "<Down>", "<Up>"):
            self.nav.bind(ev, lambda e: self.nav.yview_scroll(
                (1 if e.keysym == "Down" else -1) if e.keysym in ("Up", "Down") else 2*wheel(e), "units"))
        rule(root, side="left", fill="y")
        middle = tk.Frame(root, bg="#fbfcff", width=p(290))
        middle.pack(side="left", fill="y")
        middle.pack_propagate(False)
        rule(root, side="left", fill="y")
        top = tk.Frame(middle, bg=middle["bg"])
        top.pack(fill="x", padx=p(17), pady=(p(18), p(12)))
        Button(top, self, "", self.refresh, symbol="reload", width=35).pack(side="right")
        self.section = self.label(top, "", 14, INK, True)
        self.section.pack(side="left")
        bar = tk.Frame(middle, bg=PAPER, highlightthickness=1, highlightbackground="#ccd6e7")
        bar.pack(fill="x", padx=p(15), pady=(0, p(10)))
        glass = canvas(bar, bg=PAPER, width=p(34), height=p(37), cursor="xterm")
        glass.pack(side="left")
        icon(glass, "search", p(18), p(19), p(17), MUTED)
        self.key_hint = self.label(bar, SHORT+"K", 9, cursor="hand2")
        self.key_hint.pack(side="right", padx=(p(3), p(7)))
        self.term = tk.StringVar()
        self.query = tk.Entry(bar, bd=0, bg=PAPER, fg=INK, insertbackground=BLUE,
                              exportselection=False, font=self.face(10), textvariable=self.term)
        self.query.pack(side="left", fill="x", expand=True, padx=(0, p(2)))
        self.prompt = self.label(bar, tr("Search notes", "搜索笔记"), 10, cursor="xterm")
        for item in (self.prompt, glass):
            item.bind("<Button-1>", lambda e: self.search_focus())
        self.key_hint.bind("<Button-1>", lambda e: self.escape() if self.term.get() else self.search_focus())
        self.query.bind("<FocusIn>", lambda e: bar.configure(highlightbackground=BLUE))
        self.query.bind("<FocusOut>", lambda e: bar.configure(highlightbackground="#ccd6e7"))
        self.query.bind("<Return>", self.find)
        self.query.bind("<Down>", lambda e: self.focus_list())
        self.term.trace_add("write", self.filter_text)
        self.info = self.label(middle, "", 9)
        self.info.pack(fill="x", padx=p(19), pady=(0, p(4)), anchor="w")
        ref = tk.Frame(middle, bg=middle["bg"])
        ref.pack(fill="both", expand=True)
        self.row_scroll = Scroll(ref, self, self.move_list)
        self.row_scroll.pack(side="right", fill="y")
        self.listing = canvas(ref, bg=middle["bg"], takefocus=1)
        self.listing.pack(fill="both", expand=True, pady=p(3))
        self.listing.bind("<Configure>", self.draw_rows)
        self.listing.bind("<Button-1>", self.pick)
        self.listing.bind("<Motion>", self.list_cursor)
        self.listing.bind("<Return>", self.open_row)
        self.listing.bind("<FocusIn>", self.draw_rows)
        self.listing.bind("<FocusOut>", self.draw_rows)
        for ev in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.listing.bind(ev, self.scroll)
        for key in ("Up", "Down", "Home", "End", "Next", "Prior"):
            self.listing.bind("<" + key + ">", self.step)
        self.cursor = 0
        self.editor_panel()
        for key, action in [(f"<{KEY}-n>", self.new), (f"<{KEY}-s>", self.save),
                            (f"<{KEY}-k>", self.search_focus), ("<F5>", self.refresh),
                            ("<Escape>", self.escape)]:
            # Text's class bindings can delete the rest of a line on Ctrl+K.
            # Run our shortcut before the Tk class, not just on the toplevel.
            def handler(event, fn=action):
                return self.key(fn)
            self.callbacks.append((key, self.win.bind(key, handler)))
            for field in (self.query, self.editor):
                if key != "<Escape>":
                    field.bind(key, handler)
        self.draw_nav()
        self.filter_text()
        self.blank()

    def key(self, fn):
        fn()
        return "break"

    def search_focus(self):
        self.query.focus_set()
        self.query.selection_range(0, "end")

    def escape(self):
        self.term.set("")
        if self.doc:
            self.editor.focus_set()

    def draw_nav(self, *_):
        # Keep a compact list of filters. Render just the visible labels, even with thousands of tags.
        rows = [
            (("recent", ""), tr("Recent", "最近编辑"), "clock", None),
            (("today", ""), tr("Today", "今日笔记"), "calendar", None),
            (("all", ""), tr("All notes", "全部笔记"), "note", len(self.cards)),
        ]
        dirs = Counter(Path(n).parent.as_posix() for n in self.cards)
        if dirs:
            rows.append((None, tr("Folders", "文件夹"), "", None))
            for name in sorted(dirs, key=str.casefold):
                label = self.book.root.name if name == "." else name
                rows.append((("folder", name), label, "folder", dirs[name]))
        tags = Counter(t for card in self.cards.values() for t in card.tags)
        if tags:
            rows.append((None, tr("Tags", "标签"), "", None))
            for i, (tag, n) in enumerate(sorted(tags.items(), key=lambda row: (-row[1], row[0]))):
                rows.append((("tag", tag), tag, TAGS[i % len(TAGS)], n))
        self.nav_rows = rows
        height = len(rows)*self.p(36) + self.p(8)
        self.nav.configure(scrollregion=(0, 0, self.p(201), max(height, self.nav.winfo_height())))
        self.paint_nav()

    def paint_nav(self):
        p, c = self.p, self.nav
        c.delete("all")
        face, small = self.face(10), self.face(9)
        selected = self.filter if not self.term.get() else None
        step = p(36)
        first = max(0, int(c.canvasy(0) - p(2)) // step)
        last = min(len(self.nav_rows), first + c.winfo_height() // step + 2)
        for i in range(first, last):
            key, label, glyph, count = self.nav_rows[i]
            y = p(2) + i*step
            center = y+p(17)
            if key is None:
                c.create_text(p(24), y+p(20), anchor="w", text=label, font=self.face(9, "bold"), fill=MUTED)
                continue
            chosen = key == selected
            if chosen:
                tile(c, p(13), y, p(175), p(34), p(8), "#dee9ff")
            ink = ACTIVE if chosen else BODY
            if key[0] == "tag":
                c.create_text(p(32), center, text="#", fill=glyph, font=self.face(11, "bold"))
            else:
                icon(c, glyph, p(32), center, p(17), ink)
            bold = self.face(10, "bold") if chosen else face
            c.create_text(p(49), center, anchor="w", font=bold, fill=ink,
                          text=trim(bold, label, p(123 if count is None else 92)))
            if count is not None:
                c.create_text(p(176), center, anchor="e", text=str(count), fill=ink if chosen else MUTED,
                              font=small)

    def nav_item(self, event):
        i = int((self.nav.canvasy(event.y) - self.p(2)) // self.p(36))
        return self.nav_rows[i][0] if 0 <= i < len(self.nav_rows) else None

    def nav_cursor(self, event):
        self.nav.configure(cursor="hand2" if self.nav_item(event) else "")

    def pick_filter(self, event):
        key = self.nav_item(event)
        if not key:
            return
        if key[0] == "today":
            return self.today()
        self.filter = key
        self.term.set("")

    def filter_text(self, *_):
        term = self.term.get().strip()
        if self.term.get():
            self.prompt.place_forget()
            self.key_hint.configure(text="Esc")
        else:
            self.prompt.place(x=self.p(34), rely=.5, anchor="w")
            self.key_hint.configure(text=SHORT+"K")
        self.hits = {}
        self.paint_nav()
        self.refresh_rows()
        if term:
            self.info.configure(text=tr("Press Enter for full text", "按回车搜索全文"), fg=BLUE)

    def refresh_rows(self):
        term = self.term.get().strip().casefold()
        kind, value = self.filter
        cards = self.cards
        rows = list(cards)
        if term:
            heading = tr("Search", "搜索")
            if self.hits:
                rows = list(self.hits)
            else:
                rows = [n for n, c in cards.items()
                        if term in (n+" "+c.title).casefold()
                        or any(term in "#"+tag for tag in c.tags)]
        elif kind == "all":
            heading = tr("All notes", "全部笔记")
            rows.sort(key=lambda n: cards[n].title.casefold())
        else:
            heading = tr("Recent", "最近编辑")
            if kind == "folder":
                heading = self.book.root.name if value == "." else value
                rows = [n for n in rows if Path(n).parent.as_posix() == value]
            elif kind == "tag":
                heading = "#" + value
                rows = [n for n in rows if value in cards[n].tags]
            rows.sort(key=lambda n: -cards[n].modified)
        self.rows = rows
        self.section.configure(text=trim(self.face(14, "bold"), heading, self.p(211)))
        count = len(rows)
        self.info.configure(text=tr("1 note" if count == 1 else f"{count} notes", f"{count} 篇笔记"),
                            anchor="w", fg=MUTED)
        self.cursor, self.offset = 0, 0
        self.draw_rows()

    def visible(self):
        return max(1, self.listing.winfo_height() // self.p(99))

    def draw_rows(self, *_):
        p, c = self.p, self.listing
        c.delete("all")
        w = c.winfo_width()
        if w <= 12:
            return
        visible = self.visible()
        self.offset = max(0, min(self.offset, len(self.rows)-visible))
        focus = c.focus_get() == c
        for i, name in enumerate(self.rows[self.offset:self.offset+visible+1]):
            card = self.cards[name]
            y = p(99)*i
            current = self.doc and name == self.doc.name
            if current or (focus and self.offset+i == self.cursor):
                tile(c, p(10), y, w-p(20), p(95), p(10), TINT if current else RAIL)
                if current:
                    tile(c, p(10), y+p(19), p(3), p(56), p(2), BLUE)
                if focus and self.offset+i == self.cursor:
                    c.create_rectangle(p(11), y+1, w-p(11), y+p(94), outline=BLUE, dash=(2, 3))
            else:
                c.create_line(p(23), y+p(97), w-p(23), y+p(97), fill=EDGE)
            face = self.face(11, "bold")
            c.create_text(p(24), y+p(23), anchor="w", fill=ACTIVE if current else INK, font=face,
                          text=trim(face, card.title, w-p(47)))
            view = self.hits.get(name, {}).get("excerpt") or card.preview or name
            c.create_text(p(24), y+p(48), anchor="w", font=self.face(10), fill=BODY,
                          text=trim(self.face(10), view.strip(), w-p(47)))
            small = self.face(9)
            c.create_text(w-p(23), y+p(73), anchor="e", fill=MUTED, font=small,
                          text=local_date(card.modified))
            label = "   ".join("#"+k for k in card.tags[:2]) or Path(name).parent.as_posix()
            if label == ".":
                label = tr("Markdown", "本地文稿")
            c.create_text(p(24), y+p(73), anchor="w", font=small, fill=TEAL if card.tags else MUTED,
                          text=trim(small, label, w-p(109)))
        total = max(len(self.rows), visible)
        self.row_scroll.update_bar(self.offset/total, (self.offset+visible)/total)
        if not self.rows:
            c.create_text(w/2, p(50), text=tr("No notes here", "这里暂无笔记"),
                          font=self.face(10), fill=MUTED)

    def move_list(self, _, fraction):
        self.offset = round(fraction*len(self.rows))
        self.draw_rows()

    def scroll(self, event):
        self.offset += wheel(event)
        self.draw_rows()

    def list_cursor(self, event):
        valid = self.offset + event.y//self.p(99) < len(self.rows)
        self.listing.configure(cursor="hand2" if valid else "")

    def pick(self, event):
        self.cursor = self.offset + event.y//self.p(99)
        self.open_row()

    def focus_list(self):
        self.listing.focus_set()
        self.cursor = self.offset
        self.draw_rows()
        return "break"

    def open_row(self, *_):
        if 0 <= self.cursor < len(self.rows):
            self.open_name(self.rows[self.cursor])
        return "break"

    def step(self, event):
        count = len(self.rows)
        move = {"Up": -1, "Down": 1, "Home": -count, "End": count,
                "Prior": -self.visible(), "Next": self.visible()}
        self.cursor = max(0, min(self.cursor + move[event.keysym], count-1))
        self.offset = min(self.cursor, max(self.cursor-self.visible()+1, self.offset))
        self.draw_rows()
        return "break"

    def editor_panel(self):
        p = self.p
        panel = tk.Frame(self.body, bg=PAPER)
        panel.pack(side="left", fill="both", expand=True)
        top = tk.Frame(panel, bg=PAPER)
        top.pack(fill="x", padx=p(24), pady=p(18))
        self.primary = Button(top, self, tr("Save", "保存"), self.save, width=94, style="primary")
        self.primary.pack(side="right")
        mark = canvas(top, bg=PAPER, width=p(29), height=p(34))
        icon(mark, "folder", p(11), p(17), p(17), MUTED)
        mark.pack(side="left")
        self.breadcrumb = self.label(top, "", 10, anchor="w")
        self.breadcrumb.pack(side="left", fill="x", expand=True, padx=(0, p(9)))
        self.breadcrumb.bind("<Configure>", self.show_path)
        rule(panel, fill="x")
        self.paper = tk.Frame(panel, bg=PAPER)
        foot = tk.Frame(panel, bg=PAPER)
        foot.pack(side="bottom", fill="x", padx=p(26), pady=p(13))
        self.state = self.label(foot, "", 9)
        self.state.pack(side="right")
        self.label(foot, tr("Local Markdown", "本地 Markdown"), 9, TEAL).pack(side="left")
        rule(panel, side="bottom", fill="x")
        self.empty = tk.Frame(panel, bg=PAPER)
        self.empty.place(relx=.5, rely=.48, anchor="center")
        image = canvas(self.empty, bg=PAPER, width=p(154), height=p(117))
        image.pack()
        tile(image, p(26), p(14), p(81), p(78), p(13), "#d7e6ff")
        tile(image, p(44), p(23), p(82), p(78), p(13), BLUE)
        for i, width in enumerate([41, 50, 32]):
            image.create_line(p(60), p(46+14*i), p(60+width), p(46+14*i),
                              fill=PAPER, width=p(4), capstyle="round")
        self.empty_text = self.label(self.empty, "", 16, INK, True)
        self.empty_text.pack(pady=p(10))
        self.label(self.empty, tr("Choose a note or start a new one.", "选中一篇笔记，或写下新的内容。")).pack()
        Button(self.empty, self, tr("New note", "新建笔记"), self.new, symbol="plus", style="primary",
               width=155, height=40).pack(pady=p(24))
        toolbar = tk.Frame(self.paper, bg=PAPER)
        toolbar.pack(fill="x", padx=p(26), pady=(p(10), p(2)))
        for label, before, after in [("H1", "# ", ""), ("H2", "## ", ""), ("B", "**", "**"),
                                     ("</>", chr(96), chr(96)), ("☐", "- [ ] ", ""), ("[[ ]]", "[[", "]]")]:
            Button(toolbar, self, label, lambda a=before, b=after: self.wrap(a, b),
                   width=48, height=30).pack(side="left")
        self.refbar = tk.Frame(self.paper, bg=PAPER)
        self.refbar.pack(side="bottom", fill="x", padx=p(32), pady=(0, p(12)))
        self.editor = tk.Text(self.paper, width=1, height=1, fg=INK, bg=PAPER, wrap="word",
                              insertbackground=BLUE, insertwidth=p(2), font=self.face(12), undo=True,
                              autoseparators=True, maxundo=128, exportselection=False, highlightthickness=0,
                              bd=0, padx=p(4), pady=p(6), spacing1=p(4), spacing2=p(4), spacing3=p(3),
                              selectbackground="#cdddff", selectforeground=INK)
        bar = Scroll(self.paper, self, self.editor.yview)
        bar.pack(side="right", fill="y", pady=p(9), padx=(0, p(3)))
        self.editor.configure(yscrollcommand=bar.update_bar)
        self.editor.pack(fill="both", expand=True, padx=(p(29), p(17)), pady=p(10))
        t = self.editor
        t.tag_configure("h1", font=self.face(21, "bold"), spacing3=p(12), foreground=INK)
        t.tag_configure("h2", font=self.face(15, "bold"), spacing1=p(14), spacing3=p(5))
        t.tag_configure("marker", foreground="#8499b9")
        t.tag_configure("tag", foreground=TEAL)
        t.tag_configure("wiki", foreground=BLUE, underline=True)
        t.tag_configure("code", background=RAIL, foreground="#895129", font=self.face(11))
        t.tag_configure("bold", font=self.face(12, "bold"))
        t.tag_configure("found", background="#ffe6a3")
        t.tag_raise("sel")
        t.tag_bind("wiki", "<Enter>", lambda e: t.configure(cursor="hand2"))
        t.tag_bind("wiki", "<Leave>", lambda e: t.configure(cursor="xterm"))
        t.tag_bind("wiki", "<ButtonRelease-1>", self.follow)
        t.bind("<<Modified>>", self.modified)
        t.bind(f"<{KEY}-b>", lambda e: self.key(lambda: self.wrap("**", "**")))
        t.bind(f"<{KEY}-a>", self.select_all)
        t.bind("<Tab>", lambda e: self.key(lambda: t.insert("insert", "    ")))
        t.bind("<Escape>", lambda e: self.key(self.escape if self.term.get() else self.search_focus))

    def select_all(self, _):
        self.editor.tag_add("sel", "1.0", "end-1c")
        return "break"

    def wrap(self, before, after):
        t = self.editor
        if not self.doc:
            return
        chosen = t.tag_ranges("sel")
        pos = t.index("sel.first" if chosen else "insert")
        t.edit_separator()
        if not after:
            t.insert(pos + " linestart", before)
        else:
            t.insert(t.index("sel.last" if chosen else "insert"), after)
            t.insert(pos, before)
            if not chosen:
                t.mark_set("insert", f"{pos}+{len(before)}c")
        t.edit_separator()
        t.focus_set()

    def show_path(self, *_):
        name = self.doc.name if self.doc else ""
        title = self.book.root.name
        if self.doc:
            title += "   /   " + (name if name and not name.endswith("/") else tr("New note", "新笔记"))
        width = self.breadcrumb.winfo_width()
        self.breadcrumb.configure(text=trim(self.face(10), title, width))

    def status(self):
        self.show_path()
        if self.doc is None:
            return
        if self.dirty or not self.doc.digest:
            self.primary.set(tr("Save", "保存"), "primary", "")
        else:
            self.primary.set(tr("Saved", "已保存"), "saved", "check")
        count = len(self.editor.get("1.0", "end-1c"))
        self.state.configure(text=tr("1 character" if count == 1 else f"{count:,} characters",
                                     f"{count:,} 字符"))

    def modified(self, *_):
        t = self.editor
        if not t.edit_modified():
            return
        t.edit_modified(False)
        if self.doc is None:
            return
        self.dirty = t.get("1.0", "end-1c") != self.doc.text
        self.status()
        if self.highlight_job:
            self.win.after_cancel(self.highlight_job)
        self.highlight_job = self.win.after(230, self.highlight)

    def highlight(self):
        self.highlight_job = None
        if not self.doc:
            return
        t = self.editor
        for tag in ("h1", "h2", "marker", "tag", "wiki", "code", "bold", "found"):
            t.tag_remove(tag, "1.0", "end")
        text = t.get("1.0", "end-1c")
        # No parser, embedded images, HTML or executable links. Keep large files responsive.
        if len(text) > 96000:
            return
        fence = ""
        bold = re.compile(r"\*\*[^*\n]+\*\*")
        budget = 1000
        for i, line in enumerate(text.split("\n"), 1):
            if match := journal.FENCE.match(line):
                if not fence:
                    fence = match[1]
                elif match[1].startswith(fence) and not line[match.end():].strip():
                    fence = ""
                continue
            if fence or not line or len(line) > 4096:
                continue
            if match := journal.HEADING.match(line):
                t.tag_add("h1" if match[0].lstrip().startswith("# ") else "h2", f"{i}.0", f"{i}.end")
                t.tag_add("marker", f"{i}.0", f"{i}.{match.end()}")
            for pattern, tag in ((journal.INLINE, "code"), (journal.WIKI, "wiki"),
                                 (journal.TAG, "tag"), (bold, "bold")):
                for m in pattern.finditer(line):
                    if tag != "code" and "code" in t.tag_names(f"{i}.0+{m.start()}c"):
                        continue
                    t.tag_add(tag, f"{i}.0+{m.start()}c", f"{i}.0+{m.end()}c")
                    budget -= 1
                    if budget <= 0:
                        return

    def follow(self, event):
        t = self.editor
        if t.tag_ranges("sel"):
            return
        at = t.index(f"@{event.x},{event.y}")
        region = t.tag_prevrange("wiki", at+"+1c")
        if not region or not t.compare(at, "<", region[1]):
            return
        m = journal.WIKI.match(t.get(*region))
        target = journal.aliases(self.cards).get(m[1].strip().casefold()) if m else None
        if target:
            self.open_name(target)
        else:
            self.error(tr("No unique note matches this link. Try the relative filename.",
                          "找不到唯一对应的笔记。请尝试填写相对文件名。"))

    def links(self):
        for child in self.refbar.winfo_children():
            child.destroy()
        if not self.doc or not self.doc.digest:
            return
        outgoing, incoming = journal.related(self.cards, self.doc.name)
        for label, group in [(tr("Linked", "引用"), outgoing), (tr("Backlinks", "反向链接"), incoming)]:
            if group:
                btn = Button(self.refbar, self, f"{label}  {len(group)}", lambda: None,
                             symbol="link", style="soft", width=135, height=32, size=9)
                btn.action = lambda b=btn, names=group: self.popup(b, names)
                btn.pack(side="left", padx=(0, self.p(9)))

    def popup(self, button, names):
        menu = tk.Menu(button, tearoff=False)
        for name in names:
            menu.add_command(label=name, command=lambda n=name: self.open_name(n))
        try:
            menu.tk_popup(button.winfo_rootx(), button.winfo_rooty()+button.winfo_height())
        finally:
            menu.grab_release()
            menu.destroy()

    def blank(self):
        self.doc = None
        self.dirty = False
        self.paper.pack_forget()
        self.editor.delete("1.0", "end")
        self.editor.edit_reset()
        self.editor.edit_modified(False)
        self.empty.place(relx=.5, rely=.48, anchor="center")
        self.empty_text.configure(text=tr("Your notebook", "你的笔记本"))
        self.primary.pack_forget()
        self.state.configure(text=tr("Folder open", "文件夹已打开"))
        self.show_path()

    def display(self, page, line=None):
        self.empty.place_forget()
        self.paper.pack(fill="both", expand=True)
        self.primary.pack(side="right", before=self.breadcrumb)
        self.doc = page
        self.dirty = False
        t = self.editor
        t.delete("1.0", "end")
        t.insert("1.0", page.text)
        t.tag_remove("sel", "1.0", "end")
        t.edit_reset()
        t.edit_modified(False)
        t.configure(cursor="xterm")
        if self.highlight_job:
            self.win.after_cancel(self.highlight_job)
        self.highlight()
        at = ("1.0" if page.digest else "end-1c")
        if line:
            at = f"{line}.0"
            t.tag_add("found", at, f"{line}.end")
        t.mark_set("insert", at)
        t.focus_set()
        self.status()
        self.links()
        self.draw_rows()
        self.win.update_idletasks()
        t.see(at)

    def open_name(self, name):
        if not self.leave():
            return
        try:
            page = self.book.open(name)
        except (OSError, ValueError):
            return self.error(tr("This file was moved, filtered or cannot be read. Refresh the folder.",
                                 "该文件已移动、被过滤或无法读取。请刷新文件夹。"))
        self.display(page, self.hits.get(name, {}).get("line"))

    def new(self):
        if not self.leave():
            return
        kind, value = self.filter
        subdir = value if kind == "folder" and value != "." and not self.term.get() else ""
        try:
            doc = self.book.new(subdir)
        except (OSError, ValueError):
            return self.error(tr("Reopen the notes folder.", "请重新打开笔记文件夹。"))
        self.display(doc)
        self.state.configure(text=tr("First line becomes the title", "首行作为标题"))

    def today(self):
        if self.leave():
            try:
                self.display(self.book.today())
            except (OSError, ValueError):
                self.error(tr("Today's note cannot be opened.", "今日笔记无法打开。"))

    def leave(self):
        if not self.doc or self.editor.get("1.0", "end-1c") == self.doc.text:
            return True
        answer = messagebox.askyesnocancel(
            tr("Unsaved changes", "尚未保存"),
            tr("Save changes before leaving this note?", "离开这篇笔记前要保存修改吗？"), parent=self.win)
        return self.save() if answer else answer is False

    def save(self):
        if not self.doc:
            return False
        text = self.editor.get("1.0", "end-1c")
        if self.doc.digest and text == self.doc.text:
            return True
        try:
            try:
                page = self.book.save(self.doc, text)
            except journal.Conflict:
                if not messagebox.askyesno(
                    tr("Another version on disk", "文件已变动"),
                    tr("The original was changed or removed. Keep it untouched and save your text as a new note?",
                       "原文件已修改或移除。保留磁盘现状，将当前文字另存成一篇新笔记吗？"),
                    parent=self.win, default="no"):
                    return False
                page = self.book.save(self.book.new(), text)
        except (ValueError, OSError):
            self.error(tr("Your changes are still here. Check the folder, permissions and available space. "
                          "Use nonempty UTF-8 text up to 2 MiB without credentials or restricted markings.",
                          "修改还在窗口里。请检查目录、写入权限与磁盘空间。内容需为非空 UTF-8 文本，"
                          "不超过 2 MiB，不含凭据或受限标记。"))
            return False
        self.doc = page
        self.dirty = False
        self.cards[page.name] = journal.analyze(page.text, page.name, datetime.now().timestamp())
        self.status()
        self.filter = ("recent", "")
        self.draw_nav()
        self.term.set("")
        self.links()
        if self.busy:
            self.scan()
        return True

    def refresh(self):
        if not self.leave():
            return
        if self.doc and self.doc.digest:
            try:
                self.display(self.book.open(self.doc.name))
            except (OSError, ValueError):
                self.blank()
        else:
            self.blank()
        self.scan()

    def scan(self):
        self.info.configure(text=tr("Reading folder…", "正在读取文件夹…"))
        serial, book, cancel = self.serial, self.book, self.cancel

        def report(count, first):
            self.jobs.put((serial, "progress", (count, first), self.progress))

        self.enqueue("scan", lambda: book.scan(report, cancel.is_set), self.scanned)

    def progress(self, data):
        count, first = data
        if first and not self.cards:
            self.cards = first
            self.draw_nav()
            self.refresh_rows()
        if not self.term.get():
            self.info.configure(text=tr(f"Reading folder…  {count:,}", f"已读取 {count:,} 篇…"))

    def scanned(self, cards):
        self.cards = cards
        self.draw_nav()
        self.hits = {}
        self.refresh_rows()
        self.links()
        if self.term.get().strip():
            self.find()

    def find(self, *_):
        term = self.term.get().strip()
        if not term:
            return "break"
        if len(term) > 180 or folder.UNSAFE.search(term):
            self.info.configure(text=tr("Use up to 180 characters.", "请输入不超过 180 个字符的短语。"), fg=RUST)
            return "break"
        book = self.book

        def search():
            book.check()
            opts = SimpleNamespace(folder=str(book.root), terms=[term], limit=50, exact=False)
            result = folder.search(opts, brief=False)
            book.check()
            return result

        def show(result):
            if self.term.get().strip() != term:
                return
            self.hits = {r["file"]: r for r in result["results"] if r["file"] in self.cards}
            self.refresh_rows()
            if not self.hits:
                self.rows = []
                self.draw_rows()
            count = len(self.hits)
            self.info.configure(text=tr(f"Full text  ·  {count} shown  ·  up to 50",
                                        f"全文命中  ·  显示 {count} 篇  ·  最多 50 篇"))
            if self.query.focus_get() == self.query and count:
                self.focus_list()

        self.info.configure(text=tr("Searching files…", "正在检索文件…"))
        self.enqueue("find", search, show)
        return "break"

    def enqueue(self, kind, work, show):
        task = self.serial, kind, work, show
        if self.busy:
            if not self.waiting or kind == "scan" or self.waiting[1] != "scan":
                self.waiting = task
        else:
            self.launch(task)

    def launch(self, task):
        serial, kind, work, show = task
        self.busy = True

        def run():
            try:
                result = work()
            except Exception:
                result = None
            self.jobs.put((serial, kind, result, show))

        threading.Thread(target=run, daemon=True).start()

    def poll(self):
        try:
            serial, kind, result, show = self.jobs.get_nowait()
        except queue.Empty:
            pass
        else:
            if kind == "progress":
                if serial == self.serial:
                    show(result)
                self.poll_id = self.win.after(1, self.poll)
                return
            self.busy = False
            if self.waiting:
                task, self.waiting = self.waiting, None
                if serial == self.serial and kind == "scan" and task[1] == "find" and result is not None:
                    self.cards = result
                    self.draw_nav()
                self.launch(task)
            elif serial == self.serial:
                if result is not None:
                    show(result)
                else:
                    self.info.configure(text=tr("Folder unavailable. Reopen it.", "请检查并重新打开文件夹。"), fg=RUST)
        self.poll_id = self.win.after(80 if not self.busy else 35, self.poll)

    def error(self, text):
        messagebox.showerror(tr("Notes", "笔记"), text, parent=self.win)

    def close(self):
        if self.leave():
            self.cancel.set()
            self.win.after_cancel(self.poll_id)
            if self.highlight_job:
                self.win.after_cancel(self.highlight_job)
            self.win.destroy()


def start(path=None):
    desktop.run(path, workspace=Desk)


if __name__ == "__main__":
    try:
        if len(sys.argv) > 2:
            raise ValueError("Select only one folder.")
        start(sys.argv[1] if len(sys.argv) == 2 else None)
    except Exception:
        launcher.notify_error(tr("Could not open Notes.", "无法打开笔记窗口。"))
        sys.exit(1)
