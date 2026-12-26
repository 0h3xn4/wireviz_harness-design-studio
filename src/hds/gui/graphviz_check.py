# SPDX-License-Identifier: GPL-3.0-only
"""Tell whether Graphviz `dot` is installed. WireViz needs it to draw the diagram.

`dot -V` runs as the drawings do (`hds.dot_limit.run_limited`): with a time limit and no second
wait for its pipes (CHKH-13), so a `dot` that does not answer cannot hold the start of the
Workbench. `hds.dot_limit` and `hds.git_show` (the local `git show` of `diff`) are the only hds
modules that start a process; `tests/test_offline.py` checks it."""

from __future__ import annotations

import shutil

from hds import dot_limit
from hds.gui.strings import GRAPHVIZ_MISSING

#: One line for the user when `dot` is missing.
INSTALL_HINT = GRAPHVIZ_MISSING


def dot_available(timeout: float = 5.0) -> bool:
    """True when `dot -V` runs and ends without an error within `timeout` seconds."""
    exe = shutil.which("dot")
    if exe is None:
        return False
    try:
        done = dot_limit.run_limited([exe, "-V"], timeout)
    except (OSError, ValueError, dot_limit.DotStopped):
        return False
    return bool(done.returncode == 0)
