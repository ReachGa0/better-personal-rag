# SPDX-License-Identifier: AGPL-3.0-or-later
"""Entry point for the optional, location-only Python bundle."""

import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from mcp_stdio import serve
from readonly import Scope


def configured_source():
    source = os.environ.pop("BPR_MCPB_SOURCE", "")
    mode = os.environ.pop("BPR_MCPB_MANAGED", "false")
    if len(sys.argv) != 1 or mode not in ("false", "true"):
        raise ValueError
    path = Path(source)
    if (not path.is_absolute() or ".." in path.parts or source.startswith(("//", "\\\\"))
            or "${" in source or path == path.parent):
        raise ValueError
    # Do not let a broad picker selection include a profile or this extension.
    home, install = Path.home().resolve(), HERE.parent
    if home.is_relative_to(path) or install.is_relative_to(path) or path.is_relative_to(install):
        raise ValueError
    if path.parent == home and path.name.casefold() in {"desktop", "documents", "downloads"}:
        raise ValueError
    return Scope(path, library=mode == "true")


if __name__ == "__main__":
    try:
        scope = configured_source()
    except Exception:
        sys.exit("Choose one dedicated local folder and check the managed library setting.")
    serve(scope)
