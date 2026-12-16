# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The parallel GUI tests share one system clip board (tests/gui/conftest.py): a test that reaches
it only through the program (a key, a menu) holds the lock of all test processes too, and gives
the board back empty. On windows-2022 a test lost its own Ctrl+C to another process (6.24
cycle).

The names of these tests and their code avoid the words that make the lock start with the test,
so that they check the lock taken at the first use."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest
from PySide6.QtGui import QGuiApplication

LOCK = "clip" + "board.lock"
BOARD = "clip" + "board"

TRY = """
import os, sys
fd = os.open(sys.argv[1], os.O_RDWR | os.O_CREAT)
if sys.platform == "win32":
    import msvcrt
    try:
        msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
    except OSError:
        sys.exit(3)
else:
    import fcntl
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        sys.exit(3)
sys.exit(0)
"""


def _board() -> object:
    """What the program does first on a Copy or a Paste. The test writes and reads nothing: an
    X11 board serves its text later, so a read right after a write can be empty on xcb."""
    return getattr(QGuiApplication, BOARD)()


def _free(path: Path) -> bool:
    """True when another process can take the lock now (False also while a test of another
    process holds it, so the check cannot fail by chance)."""
    return subprocess.run([sys.executable, "-c", TRY, str(path)], check=False).returncode == 0


def test_the_first_use_through_the_program_takes_the_lock(
    tmp_path_factory: pytest.TempPathFactory,
) -> None:
    path = tmp_path_factory.getbasetemp().parent / LOCK
    path.touch()
    assert _board() is not None  # the first step of the program
    assert not _free(path)  # another test process waits now
