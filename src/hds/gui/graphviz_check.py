# SPDX-License-Identifier: GPL-3.0-only
"""Tell whether Graphviz `dot` can draw. WireViz needs it to draw the diagram.

`dot -Tsvg` runs on an empty input as the drawings do (`hds.dot_limit.run_limited`): with a time
limit and no second wait for its pipes (CHKH-13), so a `dot` that does not answer cannot hold the
start of the Workbench. Asking for a format (not `dot -V`) loads the plug-ins of Graphviz, so a
`dot` that runs but finds none (in a folder whose name it cannot read on Windows, PATHS-02) is
found at the start, and the text says why (`hds.dot_names`). `hds.dot_limit` and `hds.git_show`
(the local `git show` of `diff`) are the only hds modules that start a process;
`tests/test_offline.py` checks it."""

from __future__ import annotations

import shutil

from hds import dot_limit, dot_names
from hds.gui.strings import GRAPHVIZ_MISSING

#: One line for the user when `dot` is missing.
INSTALL_HINT = GRAPHVIZ_MISSING


def dot_available(timeout: float = 5.0) -> bool:
    """True when `dot` runs and knows the SVG format (its plug-ins load) within `timeout`
    seconds."""
    exe = shutil.which("dot")
    if exe is None:
        return False
    exe = dot_names.readable_dot(exe)  # a folder Graphviz cannot read: by its short name (R217)
    try:
        done = dot_limit.run_limited([exe, "-Tsvg"], timeout)
    except (OSError, ValueError, dot_limit.DotStopped):
        return False
    return bool(done.returncode == 0)


def folder_text() -> str:
    """Why the `dot` on the PATH cannot draw when its folder has letters that Graphviz cannot
    read on Windows (R217); "" when that is not the case."""
    return dot_names.folder_problem(shutil.which("dot")) or ""


def problem_text() -> str:
    """The text for the user when `dot_available()` is False: the folder, else INSTALL_HINT."""
    return folder_text() or INSTALL_HINT
