# SPDX-License-Identifier: AGPL-3.0-or-later
"""On-demand local search. No server, file associations or saved settings."""

import os
import queue
import sys
import threading
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from launcher import GREEN, MUTED, TEXT, TITLE, notify_error, tr
from readonly import SPEAKERS, Scope

KINDS = {
    "用户提问": "User question", "用户要求": "User request", "用户决定": "User decision",
    "用户更正": "User correction", "用户陈述": "User statement", "Agent建议": "Agent suggestion",
    "Agent归纳": "Agent summary", "Agent说明": "Agent explanation", "他人发言": "Third-party statement",
    "资料摘记": "Source note", "来源待核": "Unknown source",
}


def lines(result):
    """Render data as plain selectable text, never as links, markup or commands."""
    for row in result["results"]:
        if "file" in row:
            suffix = ":" + str(row["line"]) if row["line"] else ""
            yield row["file"] + suffix, row.get("excerpt")
        else:
            date = row["event_at"] or tr("undated", "事件时间未知")
            kind = tr(KINDS[row["type"]], row["type"])
            label = f'{row["id"]}  ·  {kind}  ·  v{row["version"]}  ·  {date.replace("T", " ")}'
            yield label, row.get("agent_summary")


class Window:
    def __init__(self, win):
        import tkinter as tk
        from tkinter import font, ttk

        self.win, self.scope, self.busy = win, None, False
        self.done = queue.SimpleQueue()
        win.title(TITLE + tr(" · Search", " · 搜索"))
        bg = "#f5f9ff"
        win.configure(bg=bg)
        unit = font.nametofont("TkDefaultFont").metrics("linespace")
        family = font.nametofont("TkDefaultFont").actual("family")
        win.minsize(30 * unit, 19 * unit)
        win.rowconfigure(5, weight=1)
        win.columnconfigure(0, weight=1)
        self.path = tk.StringVar()
        self.status = tk.StringVar()
        self.term = tk.StringVar()
        self.as_of = tk.StringVar()
        self.role = tk.StringVar()
        style = ttk.Style(win)
        if "clam" in style.theme_names():
            style.theme_use("clam")
        style.configure("TButton", padding=(10, 6), foreground="#1143bb", relief="flat",
                        background="#e2edff", borderwidth=0)
        style.map("TButton", background=[("active", "#d2e3ff")])
        style.configure("Go.TButton", background="#195ae8", foreground="white", padding=(12, 8))
        style.map("Go.TButton", background=[("disabled", MUTED), ("active", "#1143bb")])
        for name in ("TEntry", "TCombobox"):
            style.configure(name, padding=4, bordercolor="#c2d2e9", lightcolor="white",
                            darkcolor="white", fieldbackground="white")
            style.map(name, bordercolor=[("focus", "#195ae8")])

        def bar(row):
            frame = tk.Frame(win, bg=bg)
            frame.grid(row=row, padx=unit, pady=(unit // 2, 0), sticky="ew")
            return frame

        title = bar(0)
        tk.Label(title, text=tr("Search notes", "搜索笔记"), bg=bg, fg=TEXT,
                 font=(family, 16, "bold")).pack(side="left")
        tk.Label(title, text=tr("Local  ·  Read only", "本机检索  ·  只读"),
                 fg=GREEN, bg=bg, font=(family, 10, "bold")).pack(side="right")
        source = bar(1)
        self.pick = ttk.Button(source, text=tr("Notes folder…", "笔记文件夹…"),
                               command=lambda: self.choose(False))
        self.archive = ttk.Button(source, text=tr("BPR library…", "BPR 知识库…"),
                                  command=lambda: self.choose(True))
        self.pick.pack(side="left", padx=(0, 6))
        self.archive.pack(side="left")
        self.location = tk.Entry(source, textvariable=self.path, state="readonly", readonlybackground=bg,
                                 relief="flat", fg=MUTED, exportselection=False)
        self.location.pack(side="left", fill="x", expand=True, padx=8)

        search = bar(2)
        self.query = ttk.Entry(search, font=(family, 12), exportselection=False, textvariable=self.term)
        self.query.pack(side="left", expand=True, fill="x", ipady=2, padx=(0, 8))
        self.query.bind("<Return>", self.search)
        self.submit = ttk.Button(search, text=tr("Search", "搜索"), style="Go.TButton", command=self.search)
        self.submit.pack(side="left")
        self.filters = bar(3)
        labels = tr(("All speakers", "User", "Agent", "Source", "Other", "Unknown"),
                    ("全部说话人", "用户", "Agent", "资料", "第三方", "未知"))
        self.speaker = ttk.Combobox(self.filters, state="readonly", values=labels, width=14,
                                    textvariable=self.role, exportselection=False)
        self.speaker.pack(side="left")
        tk.Label(self.filters, bg=bg, fg=MUTED,
                 text=tr("As of (YYYY-MM-DD)", "截至日期（YYYY-MM-DD）")).pack(side="left", padx=8)
        self.date = ttk.Entry(self.filters, width=13, exportselection=False, textvariable=self.as_of)
        self.date.bind("<Return>", self.search)
        self.date.pack(side="left")
        tk.Label(bar(4), textvariable=self.status, bg=bg, fg=MUTED, anchor="w").pack(fill="x")
        paper = tk.Frame(win, bg="white")
        paper.grid(row=5, column=0, padx=unit, pady=(6, 0), sticky="nsew")
        scroll = ttk.Scrollbar(paper)
        scroll.pack(side="right", fill="y")
        self.view = tk.Text(paper, width=76, height=13, bg="white", fg=TEXT, relief="flat",
                            wrap="word", font=(family, 11), padx=unit, pady=unit, exportselection=False,
                            yscrollcommand=scroll.set, state="disabled")
        self.view.pack(fill="both", expand=True)
        scroll.configure(command=self.view.yview)
        self.view.tag_configure("location", foreground=GREEN, font=(family, 11, "bold"), spacing3=4)
        self.hint = tk.Label(win, bg=bg, fg=MUTED, anchor="w")
        self.hint.grid(row=6, padx=unit, pady=unit // 2, sticky="ew")
        win.bind("<Escape>", self.clear)
        self.use(None)
        for field in (self.term, self.role, self.as_of):
            field.trace_add("write", self.changed)

    def changed(self, *_):
        if self.scope and not self.busy:
            self.render(tr("Press Enter to search.", "按回车搜索。"))

    def choose(self, library):
        from tkinter import filedialog

        path = filedialog.askdirectory(parent=self.win, mustexist=True)
        if path:
            self.use(path, library)

    def use(self, path, library=False):
        self.scope = None
        self.path.set("")
        self.clear()
        self.filters.grid_remove()
        self.query.configure(state="disabled")
        self.pick.focus_set()
        self.submit.configure(state="disabled")
        self.hint.configure(text=tr("Enter a word or phrase. Esc clears the search.",
                                    "输入一个关键词或短语。按 Esc 清空搜索。"))
        if path is None:
            return
        try:
            self.scope = Scope(path, library=library, excerpts=True, screen=True)
        except Exception:
            self.status.set(tr("Check the folder and source type, then select again.",
                               "请核对文件夹和类型，重新选择。"))
            return
        self.path.set(str(self.scope.root))
        self.win.after_idle(lambda: self.location.xview_moveto(1))
        if library:
            self.filters.grid()
            self.hint.configure(text=tr("Agent summaries only. Verify decisions against the original.",
                                        "预览为 Agent 归纳，判断用户决定时请核对原文。"))
        else:
            self.hint.configure(text=tr("Unverified notes. Open the source in your editor to check.",
                                        "普通笔记未经核验，请在编辑器中检查原文。"))
        self.submit.configure(state="normal")
        self.query.configure(state="normal")
        self.clear()

    def clear(self, event=None):
        if self.busy:
            return
        self.term.set("")
        self.speaker.current(0)
        self.as_of.set("")
        if self.scope:
            self.query.focus_set()
        self.render(tr("Enter a word or phrase. Press Enter to search.", "输入关键词或短语，按回车搜索。")
                    if self.scope else tr("Choose a notes folder or library to begin.", "请先选择笔记文件夹或知识库。"))

    def render(self, message, rows=()):
        self.status.set(message)
        self.view.configure(state="normal")
        self.view.delete("1.0", "end")
        for label, detail in rows:
            self.view.insert("end", label + "\n", "location")
            if detail:
                self.view.insert("end", detail + "\n")
            self.view.insert("end", "\n")
        self.view.configure(state="disabled")
        self.view.yview_moveto(0)

    def enabled(self, enabled):
        self.busy = not enabled
        for control in (self.pick, self.archive, self.submit, self.query, self.date):
            control.configure(state="normal" if enabled else "disabled")
        self.speaker.configure(state="readonly" if enabled else "disabled")

    def search(self, event=None):
        if self.busy or not self.scope:
            return
        args = dict(query=self.query.get().strip(), limit=10)
        if not 1 <= len(args["query"]) <= 180:
            return self.render(tr("Enter 1 to 180 characters.", "请输入 1 至 180 个字符。"))
        if self.speaker.current() > 0:
            args["speaker"] = SPEAKERS[self.speaker.current() - 1]
        if date := self.date.get().strip():
            args["as_of"] = date
        self.enabled(False)
        self.render(tr("Searching…", "搜索中…"))

        def work():
            try:
                self.done.put(self.scope.search(args))
            except Exception:
                self.done.put(None)

        threading.Thread(target=work, daemon=True).start()
        self.win.after(40, self.finish)

    def finish(self):
        try:
            result = self.done.get_nowait()
        except queue.Empty:
            return self.win.after(40, self.finish)
        self.enabled(True)
        self.query.focus_set()
        if result is None:
            return self.render(tr("Check the date, drive and source. Reopen if changed.",
                                  "请检查日期、磁盘和来源。如有变动，请重新选择。"))
        n = len(result["results"])
        msg = tr(f"{n} shown  ·  up to 10", f"显示 {n} 条  ·  最多 10 条")
        if "scanned" in result:
            total, skipped = result["matched"], sum(result["skipped"].values())
            msg = tr(f"{n} of {total} matches  ·  {skipped} skipped",
                     f"命中 {total} 篇，显示 {n} 篇  ·  跳过 {skipped} 项")
        self.render(msg, lines(result))


def run(path=None, library=False, *, workspace=None):
    try:
        import tkinter as tk
    except ImportError:
        raise ValueError(tr("Install Python with Tk, or use search.", "需要带 Tk 的 Python，或使用 search。")) from None

    class LocalTk(tk.Tk):
        def readprofile(self, *args):
            pass  # Do not load Tcl/Python startup files from a profile or the working directory.

    if os.name == "nt":
        import ctypes

        ctypes.windll.user32.SetProcessDPIAware()
    try:
        win = LocalTk()
    except tk.TclError:
        raise ValueError(tr("A desktop with Tk is required.", "需要可用的桌面和 Tk。")) from None
    app = workspace(win, path) if workspace else Window(win)
    if path is not None and not workspace:
        app.use(path, library)
    win.mainloop()


if __name__ == "__main__":
    try:
        run()
    except Exception:
        notify_error(tr("Could not open the search window.", "无法打开搜索窗口。"))
        sys.exit(1)
