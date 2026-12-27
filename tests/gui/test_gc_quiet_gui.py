# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The objects of a big open project leave the passes of Python's cycle collector once the window
is quiet (LAG2-05, roadmap R225: a full pass over the 670,000 objects of a project of 400
harnesses held the interpreter 160-220 ms, in whichever thread allocated, and the window stopped
with it: the "190 ms pause" after an Enter on Windows). They go back when the project closes; a
small project is left as it was. All values are EXAMPLE data."""

from __future__ import annotations

import gc
import shutil
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

import hds.gui.gc_quiet as gq
from hds.gui.system_tab import SystemTab

PROJECT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "project"


@pytest.fixture(autouse=True)
def thawed() -> Iterator[None]:
    """Each test starts and ends with every object in the collector's passes."""
    gc.unfreeze()
    yield
    gq.thaw()


def test_a_big_project_leaves_the_passes_when_the_window_is_quiet(qtbot: Any) -> None:
    """R-PERF-71: after the head of a project of more than `FROM_HARNESSES` harnesses changed
    and the window was quiet for `QUIET_MS`, the objects that exist are out of the passes, and a
    full pass no longer goes through them; `thaw` puts them back."""
    before = len(gc.get_objects())
    gq.freeze_soon(gq.FROM_HARNESSES + 1)
    assert gq.frozen() == 0  # not before the window is quiet
    qtbot.waitUntil(lambda: gq.frozen() > 0, timeout=gq.QUIET_MS * 10)
    assert gq.frozen() >= before // 2
    assert len(gc.get_objects()) < before // 2  # a full pass looks at fewer objects
    gq.thaw()
    assert gq.frozen() == 0


def test_a_small_project_is_left_as_it_was(qtbot: Any) -> None:
    """R-PERF-71: the System tab of a project of at most `FROM_HARNESSES` harnesses (the example
    project has 14) moves nothing out of the passes."""
    fired: list[bool] = []
    gq.freeze_soon(gq.FROM_HARNESSES)
    gq.freeze_soon(14)
    from PySide6.QtCore import QTimer

    QTimer.singleShot(gq.QUIET_MS * 2, lambda: fired.append(True))
    qtbot.waitUntil(lambda: bool(fired), timeout=gq.QUIET_MS * 10)
    assert gq.frozen() == 0


def test_the_system_tab_freezes_a_big_project_and_thaws_it_when_it_closes(
    tmp_path: Path, qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-PERF-71: the System tab asks for it each time its head changes, with the number of
    harnesses it read; when the project closes, the objects go back into the passes."""
    folder = tmp_path / "project"
    shutil.copytree(PROJECT, folder)
    monkeypatch.setattr(gq, "FROM_HARNESSES", 2)  # the example project has 3 harnesses here
    tab = SystemTab()
    qtbot.addWidget(tab)
    tab.set_folder(folder)
    assert tab.editor is not None and len(tab.editor.views or ()) == 3
    qtbot.waitUntil(lambda: gq.frozen() > 0, timeout=gq.QUIET_MS * 10)
    tab.set_folder(None)
    assert gq.frozen() == 0
