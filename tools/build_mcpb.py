# SPDX-License-Identifier: AGPL-3.0-or-later
"""Build a portable MCP bundle from an explicit list of public files."""

import hashlib
import json
import os
import stat
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skills/better-personal-rag/scripts"
MODULES = "engine folder intake kb ledger mcp_stdio readonly retrieval".split()


def contents(path):
    for part in (*path.relative_to(ROOT).parents, path.relative_to(ROOT)):
        info = (ROOT / part).lstat()
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError("Refusing linked input.")
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise ValueError("Expected an independent regular file.")
    return path.read_bytes().replace(b"\r\n", b"\n")


def build(output):
    if output.resolve().is_relative_to(ROOT) or output.suffix != ".mcpb" or os.path.lexists(output):
        raise SystemExit("Choose a new .mcpb outside the repository.")
    files = {
        "manifest.json": contents(ROOT / "mcpb/manifest.json"),
        "LICENSE": contents(ROOT / "LICENSE"),
        "server/main.py": contents(ROOT / "mcpb/main.py"),
        **{f"server/{n}.py": contents(SCRIPTS / f"{n}.py") for n in MODULES},
    }
    version = json.loads(files["manifest.json"])["version"]
    if f'VERSION = "{version}"'.encode() not in files["server/kb.py"].splitlines():
        raise SystemExit("Bundle version mismatch.")
    with zipfile.ZipFile(output, "x") as archive:
        for name, body in sorted(files.items()):
            item = zipfile.ZipInfo(name)
            item.create_system = 3
            item.external_attr = 0o100644 << 16
            archive.writestr(item, body, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    print(output.name, output.stat().st_size, hashlib.sha256(output.read_bytes()).hexdigest())


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Supply a new .mcpb path.")
    build(Path(sys.argv[1]))
