# SPDX-License-Identifier: GPL-3.0-only
"""Tell whether Graphviz `dot` can draw. WireViz needs it to draw the diagram.

`dot -Tsvg` runs on an empty input as the drawings do (`hds.dot_limit.run_limited`): with a time
limit and no second wait for its pipes (CHKH-13), so a `dot` that does not answer cannot hold the
start of the Workbench. Asking for a format (not `dot -V`) loads the plug-ins of Graphviz, so a
`dot` that runs but finds none (in a folder whose name it cannot read on Windows, PATHS-02) is
found at the start, and the text says why (`hds.dot_names`). `hds.dot_limit` and `hds.git_show`
(the local `git show` of `diff`) are the only hds modules that start a process;
`tests/test_offline.py` checks it. The check of the start runs in a worker (`StartChecks`,
WIN42-02), as the check of the Preview runs in the worker of its drawing."""

from __future__ import annotations

import shutil
from collections.abc import Callable

from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, Signal

from hds import dot_limit, dot_names
from hds.gui.strings import GRAPHVIZ_MISSING, START_DOT_NO_ANSWER, START_NO_DOT

#: One line for the user when `dot` is missing.
INSTALL_HINT = GRAPHVIZ_MISSING


# What `state` found (DOTSTOP-04)
READY = "ready"  # dot answered and can draw SVG
MISSING = "missing"  # no dot on the PATH, it cannot start, or it failed (no plug-ins)
NO_ANSWER = "no_answer"  # dot started but did not answer in time, also on a second try


def state(timeout: float = 5.0) -> str:
    """Whether `dot` runs and knows the SVG format (its plug-ins load) within `timeout` seconds:
    READY, MISSING or NO_ANSWER. A `dot` stopped at the limit is asked once more: on Windows a
    `dot` that has done its work can hang while its process exits (DOTSTOP-01), and that says
    nothing about whether Graphviz is installed (DOTSTOP-04)."""
    exe = shutil.which("dot")
    if exe is None:
        return MISSING
    exe = dot_names.readable_dot(exe)  # a folder Graphviz cannot read: by its short name (R217)
    for _ in range(2):
        try:
            done = dot_limit.run_limited([exe, "-Tsvg"], timeout)
        except (OSError, ValueError):
            return MISSING
        except dot_limit.DotStopped:
            continue
        return READY if done.returncode == 0 else MISSING
    return NO_ANSWER


def dot_available(timeout: float = 5.0) -> bool:
    """True when the drawings can try `dot`: it is there and runs. A `dot` that did not answer
    the check (`state` is NO_ANSWER) counts too: every drawing has its own time limit, tries a
    stopped `dot` once more and says so itself (R200, R226)."""
    return state(timeout) != MISSING


class Checked:
    """The check of the Preview: `dot_available` once per `dot` (the program on the PATH), not
    before every drawing (DOTSTOP-04: each check is one more `dot` that can hang). A `dot` that
    was not found or failed is checked again at the next drawing, so a Graphviz installed while
    the Workbench runs is found; another `dot` on the PATH is checked anew."""

    def __init__(self) -> None:
        self._seen: str | None = None  # the path of the dot that passed

    def available(self, timeout: float = 5.0) -> bool:
        exe = shutil.which("dot")
        if exe is not None and exe == self._seen:
            return True
        ok = dot_available(timeout=timeout)
        self._seen = exe if ok else None
        return ok


def folder_text() -> str:
    """Why the `dot` on the PATH cannot draw when its folder has letters that Graphviz cannot
    read on Windows (R217); "" when that is not the case."""
    return dot_names.folder_problem(shutil.which("dot")) or ""


def problem_text() -> str:
    """The text for the user when `dot_available()` is False: the folder, else INSTALL_HINT."""
    return folder_text() or INSTALL_HINT


def start_text(found: str, timeout: float) -> str:
    """The text of the home screen for the result `found` of `state` ("" when READY): a `dot`
    that did not answer is not called missing (DOTSTOP-04)."""
    if found == READY:
        return ""
    if found == NO_ANSWER:
        return START_DOT_NO_ANSWER.format(seconds=f"{timeout:g}")
    return folder_text() or START_NO_DOT


class _Relay(QObject):
    done = Signal(int, str, str)  # the number of the check, what `state` found, the card's text


class _Check(QRunnable):
    def __init__(self, relay: _Relay, number: int, timeout: float) -> None:
        super().__init__()
        self.relay, self.number, self.timeout = relay, number, timeout

    def run(self) -> None:
        try:
            found = state(timeout=self.timeout)  # looked up now: the tests put their own in
            text = start_text(found, self.timeout)
        except Exception:  # noqa: BLE001  nothing to say on the card; the drawings say it
            return
        try:
            self.relay.done.emit(self.number, found, text)
        except RuntimeError:  # the window was closed meanwhile: nobody waits for it
            pass


class StartChecks(QObject):
    """The check of the start in a worker (WIN42-02): a `dot` that does not answer took two
    tries of 2 s each in the window thread, and the Workbench froze for 4 s on every start.
    `done(number, found, text)` comes in the window thread; the number tells a newer check
    from an older one. One check at a time."""

    def __init__(self, parent: QObject, done: Callable[[int, str, str], None]) -> None:
        super().__init__(parent)
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(1)
        self._relay = _Relay(self)
        self._relay.done.connect(done, Qt.ConnectionType.QueuedConnection)

    def start(self, number: int, timeout: float) -> None:
        self._pool.start(_Check(self._relay, number, timeout))

    def wait(self) -> None:
        """Wait for the check on its way (the tests; the end of the program)."""
        self._pool.waitForDone()
