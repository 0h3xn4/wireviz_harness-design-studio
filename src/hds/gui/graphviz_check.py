# SPDX-License-Identifier: GPL-3.0-only
"""Tell whether Graphviz `dot` is installed. WireViz needs it to draw the diagram.

This module and `hds.git_show` (the local `git show` of `diff`) are the only hds modules that
start a process; `tests/test_offline.py` checks it."""

from __future__ import annotations

import shutil
import subprocess
import sys

#: One line for the user when `dot` is missing.
INSTALL_HINT = (
    "Graphviz is not installed, so there is no preview. Install it "
    "(Ubuntu: sudo apt install graphviz; Windows: winget install graphviz), then start again."
)


def dot_available(timeout: float = 5.0) -> bool:
    """True when `dot -V` runs and ends without an error within `timeout` seconds."""
    exe = shutil.which("dot")
    if exe is None:
        return False
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0
    try:
        done = subprocess.run(  # noqa: S603 - a fixed local command, no shell
            [exe, "-V"],
            capture_output=True,
            timeout=timeout,
            check=False,
            creationflags=flags,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return done.returncode == 0
