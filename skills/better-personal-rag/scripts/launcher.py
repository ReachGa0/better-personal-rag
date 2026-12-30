# SPDX-License-Identifier: AGPL-3.0-or-later
"""Manual warm-up panel. Closing the window closes the worker's lifetime pipe."""

import argparse
import json
import os
import queue
import subprocess
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import engine
import kb
import warm

VERSION = "v" + kb.VERSION
TITLE = f"Better Personal RAG · {VERSION}"
BG = "#f2f5f6"
TEXT = "#162f3c"
MUTED = "#536c78"
GREEN = "#076b59"
BLUE = "#225e9c"
RED = "#a4382d"


def chinese_ui():
    language = os.getenv("BPR_LANG", "").strip().lower()
    if language in ("en", "zh"):
        return language == "zh"
    if os.name == "nt":
        import ctypes

        # Look at the user's Windows display language, not regional formats.
        return ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF == 0x04
    language = os.getenv("LC_ALL") or os.getenv("LC_MESSAGES") or os.getenv("LANG", "")
    return language.lower().startswith("zh")


ZH = chinese_ui()


def tr(en, zh):
    return zh if ZH else en


def notify_error(reason):
    if os.name == "nt":
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, str(reason), TITLE, 0x10)
    else:
        print(reason, file=sys.stderr)


def window_title(root, uid, home):
    # Distinguish two copies of the same library on different volumes.
    state = engine.state_dir(home, root, uid)
    return f"{TITLE} · {root.drive or '/'} · {state.name[:8]}"


def focus_existing(title):
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes as w

        api = ctypes.windll.user32
        api.FindWindowW.restype = w.HWND
        hwnd = api.FindWindowW(None, title)
        if hwnd:
            handle = w.HWND(hwnd)
            if api.IsIconic(handle):
                # Use the same restore path as the taskbar. Forcing ShowWindow
                # from a second process can leave Tk with a zero-sized client.
                api.SendMessageTimeoutW(handle, 0x0112, 0xF120, 0, 2, 1500, None)
            api.SetForegroundWindow(handle)
            return
    notify_error(
        tr("This library is already open. Check the taskbar.", "这个库已经打开，请查看任务栏。")
    )


class Panel:
    def __init__(self, win, root, uid, home):
        import tkinter as tk

        self.win = win
        self.root, self.uid, self.home = root, uid, home
        self.proc = None
        self.closing = False
        self.phase = "off"
        self.messages = queue.Queue()
        self.error = ""
        self.queries = 0
        win.title(window_title(root, uid, home))
        win.configure(bg=BG)
        self.icon = tk.PhotoImage(width=32, height=32)
        self.icon.put(GREEN, to=(0, 0, 32, 32))
        for x in range(5, 27):
            if x in (15, 16):
                continue
            offset = abs(x - 16) // 4
            color = "#9de0c9" if x < 16 else "#ffffff"
            self.icon.put(color, to=(x, 10 - offset, x + 1, 25 - offset))
        win.iconphoto(True, self.icon)
        win.resizable(False, False)
        win.protocol("WM_DELETE_WINDOW", self.close)
        scale = max(1, win.winfo_fpixels("1i") / 96)

        def px(n):
            return round(n * scale)

        font = tr("Segoe UI", "Microsoft YaHei UI") if os.name == "nt" else "TkDefaultFont"

        def label(parent, text, size, bold=False, color=TEXT, **kw):
            return tk.Label(
                parent,
                text=text,
                font=(font, -px(size), "bold" if bold else "normal"),
                bg=parent["bg"],
                fg=color,
                padx=0,
                pady=0,
                bd=0,
                anchor="w",
                **kw,
            )

        def box(parent, bg=None, **kw):
            return tk.Frame(parent, bg=bg or parent["bg"], bd=0, **kw)

        # Use the actual font metrics to size the non-resizable window.
        win.columnconfigure(0, minsize=px(480))
        frame = box(win)
        frame.grid(row=0, column=0, sticky="ew")
        top = box(frame)
        top.pack(fill="x", padx=px(24), pady=(px(21), px(18)))
        mark = tk.Canvas(top, bg=GREEN, width=px(40), height=px(40), highlightthickness=0)
        mark.pack(side="left", padx=(0, px(12)))
        for sign in (-1, 1):
            mark.create_polygon(
                *[
                    px(a)
                    for a in (
                        20 + sign * 1.3,
                        13,
                        20 + sign * 11,
                        10,
                        20 + sign * 11,
                        27,
                        20 + sign * 1.3,
                        30,
                    )
                ],
                fill="#ffffff" if sign == 1 else "#9de0c9",
            )
        label(top, "Better Personal RAG", 21, True).pack(side="left")
        label(top, VERSION, 12, True, MUTED).pack(side="left", padx=(px(9), 0), pady=(px(6), 0))
        label(top, "Basic Memory", 13, False, MUTED).pack(side="right")
        body = box(frame, "white", highlightthickness=1, highlightbackground="#dfe7e9")
        body.pack(fill="x", padx=px(24))
        line = box(body)
        line.pack(fill="x", padx=px(18), pady=(px(15), px(4)))
        self.dot = label(line, "●", 15, True, BLUE)
        self.dot.pack(side="left", padx=(0, px(8)))
        self.head = label(line, tr("Warming up", "正在预热"), 18, True)
        self.head.pack(side="left")
        self.clock = label(line, "", 13, False, MUTED)
        self.clock.pack(side="right")
        self.desc = label(body, "", 13, False, MUTED, wraplength=px(390), justify="left", height=2)
        self.desc.pack(padx=px(19), fill="x")
        box(body, "#e6edef", height=1).pack(fill="x", padx=px(19), pady=px(10))
        row = box(body)
        row.pack(fill="x", padx=px(19), pady=(0, px(14)))
        self.metrics = []
        titles = tr(("Notes", "Queries", "Est. memory"), ("知识页", "本次检索", "内存估算"))
        for col, title in enumerate(titles):
            row.columnconfigure(col, weight=1, uniform="metric")
            group = box(row)
            group.grid(row=0, column=col, sticky="ew")
            label(group, title, 12, False, MUTED).pack(anchor="w")
            value = label(group, "—", 17, True)
            value.pack(anchor="w", pady=(px(3), 0))
            self.metrics.append(value)
        actions = box(frame)
        actions.pack(fill="x", padx=px(24), pady=(px(17), px(11)))

        def button(text, command, bg, fg, hover):
            return tk.Button(
                actions,
                text=text,
                command=command,
                font=(font, -px(14), "bold"),
                bd=0,
                bg=bg,
                fg=fg,
                activebackground=hover,
                activeforeground=fg,
                relief="flat",
                cursor="hand2",
                highlightthickness=0,
                pady=px(8),
                disabledforeground=MUTED,
            )

        self.primary = button(tr("Minimize", "最小化"), win.iconify, GREEN, "white", "#065343")
        self.secondary = button(tr("Stop", "停止预热"), self.stop, "#e0e9eb", TEXT, "#d3e1e4")
        actions.columnconfigure((0, 1), weight=1, uniform="buttons")
        self.primary.grid(row=0, column=0, sticky="ew", padx=(0, px(6)))
        self.secondary.grid(row=0, column=1, sticky="ew", padx=(px(6), 0))
        self.hint = label(frame, "", 12, False, MUTED, wraplength=px(430), justify="left")
        self.hint.pack(anchor="w", padx=px(24), pady=(0, px(17)))
        win.bind("<Escape>", lambda event: win.iconify())
        win.after(60, self.start)
        win.after(120, self.tick)

    def show(self, phase, title, description, color, values=None):
        self.phase = phase
        self.dot.config(fg=color)
        self.head.config(text=title)
        self.desc.config(text=description)
        if values:
            for widget, value in zip(self.metrics, values, strict=True):
                widget.config(text=value)
        running = phase in ("starting", "ready")
        enabled = "disabled" if phase == "stopping" else "normal"
        self.primary.config(
            text=tr("Minimize", "最小化") if running else tr("Restart", "重新启动"),
            command=self.win.iconify if running else self.start,
            state=enabled,
        )
        self.secondary.config(
            text=tr("Stop and free memory", "停止并释放内存") if running else tr("Exit", "退出"),
            command=self.stop if running else self.close,
            state=enabled,
        )
        if phase == "stopping":
            self.primary.config(text=tr("Stopping…", "正在停止…"), bg="#e0e9eb")
        else:
            self.primary.config(bg=GREEN)
        self.hint.config(
            text=tr(
                "Minimize to keep running. Close to stop the model.",
                "最小化后继续运行，关闭窗口会停止模型。",
            )
            if running
            else tr(
                "Agents can still run one-off queries after you exit.",
                "关闭后，Agent 仍可按需单次查询。",
            )
        )

    def start(self):
        if self.proc or self.closing:
            return
        self.hint.unbind("<Button-1>")
        self.hint.config(cursor="")
        self.error = ""
        self.queries = 0
        self.messages = queue.Queue()
        self.clock.config(text="")
        self.since = time.monotonic()
        self.show(
            "starting",
            tr("Warming up", "正在预热"),
            tr(
                "Checking notes and loading the English search model. First launch may take longer.",
                "正在核对知识页并加载英文检索模型，首次启动可能稍久。",
            ),
            BLUE,
            ["—"] * 3,
        )
        try:
            exe = engine.runtime_python(self.home)
            kb.need(
                (self.root / "vault.json").is_file(),
                tr(
                    "Library offline. Reconnect it and try again.",
                    "知识库不在线，请重新接入后重试。",
                ),
            )
            if not (exe.is_file() and engine.prepared(self.home)):
                script = kb.HERE.parents[3] / "bpr.py"
                command = f'python -I -B -X utf8 "{script if script.is_file() else script.name}"'
                raise ValueError(
                    tr(
                        "Local engine missing. Run this from the project folder.",
                        "本机引擎未准备好。请在项目目录中运行以下命令。",
                    )
                    + f'\n{command} --library "{self.root}" --home "{self.home}" prepare'
                )
            cmd = [
                str(exe),
                "-I",
                "-B",
                "-X",
                "utf8",
                "-u",
                str(Path(__file__).with_name("warm.py")),
                str(self.root),
                self.uid,
                str(self.home),
                str(os.getpid()),
            ]
            self.proc = subprocess.Popen(
                cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                encoding="utf-8",
                errors="replace",
                cwd=self.home,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )

            def monitor(p, messages):
                for line in p.stdout:
                    if line.startswith(warm.MARK):
                        try:
                            messages.put(json.loads(line[len(warm.MARK) :]))
                        except ValueError:
                            continue
                messages.put(dict(stage="exit", code=p.wait()))

            threading.Thread(target=monitor, args=(self.proc, self.messages), daemon=True).start()
        except Exception as e:
            self.fail(str(e))

    def fail(self, reason):
        self.error = reason
        self.clock.config(text="")
        summary = reason.partition("\n")[0]
        limit = 46 if ZH else 85
        self.show(
            "error",
            tr("Session failed", "启动未完成"),
            summary[:limit] + ("…" if len(summary) > limit else ""),
            RED,
            ["—"] * 3,
        )
        if summary != reason or len(summary) > limit:
            self.hint.config(text=tr("Click for details", "点击此处查看完整原因"), cursor="hand2")
            self.hint.bind("<Button-1>", lambda e: notify_error(self.error))

    def tick(self):
        while not self.messages.empty():
            event = self.messages.get_nowait()
            stage = event["stage"]
            if stage == "exit":
                stopping = self.phase == "stopping"
                self.proc.stdout.close()
                self.proc.stdin.close()
                self.proc = None
                if self.closing:
                    self.win.destroy()
                    return
                if stopping and not event["code"]:
                    self.clock.config(text="")
                    self.show(
                        "off",
                        tr("Stopped", "模型已停止"),
                        tr(
                            "Restart whenever you need the model again.",
                            "检索进程已退出。需要时可以重新启动。",
                        ),
                        MUTED,
                        ["—", str(self.queries), tr("Released", "已释放")],
                    )
                else:
                    self.fail(
                        self.error
                        or tr(
                            "Search stopped unexpectedly. Check the library and local engine.",
                            "检索进程意外退出，请检查知识库和本机环境。",
                        )
                    )
            elif stage == "error":
                self.error = event["reason"]
            elif stage == "ready" and self.phase in ("starting", "ready"):
                if self.phase == "starting":
                    elapsed = time.monotonic() - self.since
                    self.clock.config(text=tr("Ready in %.1f s", "预热 %.1f 秒") % elapsed)
                self.queries = event["queries"]
                mem = (str(event["mib"]) + " MiB") if event.get("mib") else "—"
                if event["notes"]:
                    desc = tr("Agents can search library %s.", "Agent 可检索库 %s。") % self.uid[:8]
                else:
                    desc = tr(
                        "Empty library. Add a note to start searching.",
                        "空库已就绪。首次写入后可直接检索。",
                    )
                values = [str(event["notes"]), str(self.queries), mem]
                self.show("ready", tr("Ready", "已就绪"), desc, GREEN, values)
        if self.phase == "starting":
            self.clock.config(text=tr("%.0f s", "%.0f 秒") % (time.monotonic() - self.since))
        self.win.after(250 if self.phase in ("starting", "stopping") else 650, self.tick)

    def stop(self):
        if not self.proc or self.phase == "stopping":
            return
        self.clock.config(text="")
        self.show(
            "stopping",
            tr("Stopping", "正在停止"),
            tr("Finishing the current task and releasing memory.", "正在完成当前操作并释放内存。"),
            BLUE,
        )
        self.proc.stdin.close()

    def close(self):
        self.closing = True
        if self.proc:
            self.stop()
        else:
            self.win.destroy()


def main():
    parser = argparse.ArgumentParser(description=TITLE)
    parser.add_argument("--home", type=Path)
    parser.add_argument("--library", type=Path)
    o = parser.parse_args()
    if os.name == "nt":
        import ctypes

        ctypes.windll.user32.SetProcessDPIAware()
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("BetterPersonalRAG.Desktop")
    try:
        import tkinter as tk
        from tkinter import filedialog
    except ImportError:
        message = tr("Use Python 3.11 or newer with Tk.", "需要带 Tk 的 Python 3.11 或更高版本。")
        raise ValueError(message) from None

    if o.library is None:
        # A broken or unreadable binding must fail closed, never trigger another choice.
        try:
            (kb.HERE.parents[1] / "library.local.json").lstat()
        except FileNotFoundError:
            picker = tk.Tk()
            picker.withdraw()
            try:
                chosen = filedialog.askdirectory(
                    parent=picker,
                    mustexist=True,
                    title=tr(
                        "Choose the folder containing vault.json for this session",
                        "选择含 vault.json 的知识库目录，仅本次使用",
                    ),
                )
            finally:
                picker.destroy()
            if not chosen:
                return
            o.library = Path(chosen)
    root, uid, home = kb.config(o)
    actual = kb.read(kb.plain(root / "vault.json"))["library_id"]
    kb.need(
        o.library is not None or uid == actual,
        tr("The library ID does not match the binding.", "知识库标识与本机绑定不符。"),
    )
    uid = actual
    state = engine.state_dir(home, root, uid)
    state.mkdir(parents=True, exist_ok=True)
    with warm.lease(state / "bpr.window.lock") as owner:
        if not owner:
            focus_existing(window_title(root, uid, home))
            return
        win = tk.Tk()
        panel = Panel(win, root, uid, home)
        try:
            win.mainloop()
        finally:
            if panel.proc:
                panel.proc.stdin.close()
                panel.proc.wait(timeout=90)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        notify_error(e)
        sys.exit(1)
