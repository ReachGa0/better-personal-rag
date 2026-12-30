# SPDX-License-Identifier: AGPL-3.0-or-later
"""Package only the desktop app from a clean Windows x64 Python.org 3.14 environment."""

import hashlib
import importlib.metadata
import os
import platform
import struct
import subprocess
import sys
import tempfile
import zipfile
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skills/better-personal-rag/scripts"
APP = "Better Personal RAG"


def icon():
    """Rasterize the three layers of the application mark at native icon sizes."""
    def chunk(name, data):
        return struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data))

    images = []
    entries = bytearray()
    sizes = (16, 24, 32, 48, 64, 128)
    offset = 6 + 16 * len(sizes)
    for n in sizes:
        data = bytearray()
        for y in range(n):
            data.append(0)
            for x in range(n):
                u, v = abs((x + .5) * 32 / n - 16), (y + .5) * 32 / n
                pixel = (0, 0, 0, 0)
                if u <= 15:
                    for baseline, color in [(22, (22, 68, 200)), (16, (36, 100, 246)), (10, (54, 125, 255))]:
                        if abs(v - baseline) + u / 2 < 8:
                            pixel = (*color, 255)
                    if abs(v - 9) + u / 2 < 7 and v < 9:
                        pixel = (89, 167, 255, 255)
                data.extend(pixel)
        png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">2I5B", n, n, 8, 6, 0, 0, 0))
               + chunk(b"IDAT", zlib.compress(data, 9)) + chunk(b"IEND", b""))
        entries.extend(struct.pack("<4B2H2I", n, n, 0, 0, 1, 32, len(png), offset))
        images.append(png)
        offset += len(png)
    return struct.pack("<HHH", 0, 1, len(sizes)) + entries + b"".join(images)


def main(destination):
    if os.name != "nt" or platform.machine().lower() not in ("amd64", "x86_64") or sys.maxsize < 2**32:
        raise SystemExit("Use x64 Python on Windows.")
    if destination.is_relative_to(ROOT) or destination.suffix.lower() != ".zip" or destination.exists():
        raise SystemExit("Choose a new ZIP file outside the repository.")
    with tempfile.TemporaryDirectory(prefix="bpr-build-") as name:
        tmp = Path(name)
        logo = tmp / "logo.ico"
        logo.write_bytes(icon())
        args = [sys.executable, "-I", "-B", "-m", "PyInstaller", "--onedir", "--windowed", "--noupx",
                "--log-level", "WARN", "--name", APP, "--icon", logo, "--paths", SCRIPTS]
        # This offline target has no TLS client, installer, local model or network interface.
        for mod in ("ssl", "_ssl", "_hashlib", "basic_memory", "fastembed", "pip", "setuptools"):
            args += ["--exclude-module", mod]
        subprocess.run([*args, SCRIPTS / "workbench.py"], cwd=tmp, check=True,
                       env=dict(os.environ, PYINSTALLER_CONFIG_DIR=str(tmp / "cache")))
        program = tmp / "dist" / APP
        python = Path(sys.base_prefix)
        dist = importlib.metadata.distribution("pyinstaller")
        boot = next(dist.locate_file(f) for f in dist.files if str(f).endswith("licenses/COPYING.txt"))
        licenses = {
            "LICENSE.txt": ROOT / "LICENSE",
            "licenses/Python.txt": python / "LICENSE.txt",
            "licenses/Tcl-Tk.txt": python / "tcl/tk8.6/license.terms",
            "licenses/PyInstaller.txt": boot,
        }
        for key, path in licenses.items():
            target = program / key
            target.parent.mkdir(exist_ok=True)
            target.write_bytes(path.read_bytes())
        (program / "Read me - 使用说明.txt").write_text(
            "Better Personal RAG  ·  Windows x64  ·  AGPL-3.0-or-later\n"
            "Extract the whole ZIP. Keep the _internal folder beside the EXE.\n"
            "Open a local folder. Ctrl+N creates a draft. Ctrl+S saves a Markdown file.\n"
            "Ctrl+K then Enter searches saved text. Close before removing a drive.\n"
            "Store your notes separately. They are plain text and are not encrypted.\n\n"
            "解压整个 ZIP，保留 EXE 旁的 _internal 文件夹。双击 Better Personal RAG.exe。\n"
            "打开独立的笔记文件夹。Ctrl+N 新建，Ctrl+S 保存，Ctrl+K 输入关键词后回车搜全文。\n"
            "笔记为明文，请单独备份。移除移动硬盘前先关闭窗口。\n\n"
            "Source and documentation  ·  源码与文档\n"
            "https://github.com/ReachGa0/better-personal-rag\n"
            f"CPython {platform.python_version()}  ·  PyInstaller {dist.version}\n",
            encoding="utf-8-sig")
        with zipfile.ZipFile(destination, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
            for path in sorted(program.rglob("*")):
                # Windows 10 and 11 always load the system UCRT. Never bundle SDK copies.
                if path.name.lower().startswith("api-ms-win-") or path.name.lower() == "ucrtbase.dll":
                    continue
                if path.suffix.lower() in (".pyd", ".dll"):
                    if not any((d / path.name).is_file() and (d / path.name).read_bytes() == path.read_bytes()
                               for d in (python, python / "DLLs")):
                        raise RuntimeError("Unverified runtime dependency: " + path.name)
                if path.is_file():
                    archive.write(path, path.relative_to(program.parent))
        print(destination.name, destination.stat().st_size, hashlib.sha256(destination.read_bytes()).hexdigest())


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Supply a new output ZIP path.")
    main(Path(sys.argv[1]).resolve())
