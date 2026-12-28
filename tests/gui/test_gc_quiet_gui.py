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
import weakref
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
    _gone_now(qtbot)  # the editor goes (`deleteLater`): then its objects are collected
    qtbot.waitUntil(lambda: gq.frozen() == 0, timeout=5000)


class _Node:
    """An object of a closed project: it is held only by a reference cycle."""

    def __init__(self) -> None:
        self.me = self


def _gone_now(qtbot: Any) -> None:
    """Run the `deleteLater` of the editor (processEvents alone does not)."""
    from PySide6.QtCore import QCoreApplication, QEvent

    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)


def test_a_closed_project_is_collected_once_its_editor_went(qtbot: Any) -> None:
    """R-CHKI-02: the objects of a closed project that are held only by reference cycles are
    collected once its editor is gone, before the next project's objects leave the passes;
    thawed while the editor still waited, they were frozen with the next project and stayed in
    memory for good (20 switches between two projects of 150 harnesses: 266 MB to 1.5 GB)."""
    import weakref

    from PySide6.QtCore import QObject

    automatic = gc.isenabled()
    gc.disable()  # only the collections of `gc_quiet` (a full pass is rare in a session)
    try:
        editor = QObject()
        node = _Node()
        gq.freeze_soon(gq.FROM_HARNESSES + 1)  # the open project leaves the passes
        qtbot.waitUntil(lambda: gq.frozen() > 0, timeout=gq.QUIET_MS * 10)
        alive = weakref.ref(node)
        gq.thaw_when_gone(editor)  # the project closes
        assert gq.frozen() > 0  # its editor still waits for `deleteLater`
        del node  # its objects are garbage once the editor is gone
        editor.deleteLater()
        del editor
        _gone_now(qtbot)
        qtbot.waitUntil(lambda: gq.frozen() == 0 and alive() is None, timeout=5000)
        again = _Node()
        held = weakref.ref(again)
        del again
        gq.freeze_soon(gq.FROM_HARNESSES + 1)  # the next project: no pass of its own
        qtbot.waitUntil(lambda: gq.frozen() > 0, timeout=gq.QUIET_MS * 10)
        assert held() is not None
    finally:
        if automatic:
            gc.enable()


def test_a_project_frozen_before_its_editor_went_is_collected_first(qtbot: Any) -> None:
    """R-CHKI-02: when the next project freezes before the closed editor went, the closed
    project is put back and collected first, not frozen with it for good."""
    from PySide6.QtCore import QObject

    editor = QObject()
    gq.freeze_soon(gq.FROM_HARNESSES + 1)
    qtbot.waitUntil(lambda: gq.frozen() > 0, timeout=gq.QUIET_MS * 10)
    gq.thaw_when_gone(editor)
    gq.freeze_soon(gq.FROM_HARNESSES + 1)
    qtbot.waitUntil(lambda: not gq._closing[0], timeout=gq.QUIET_MS * 10)
    assert gq.frozen() > 0
    editor.deleteLater()
    _gone_now(qtbot)


def test_the_reader_moves_what_it_read_out_of_the_passes(
    tmp_path: Path, qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-PERF-124: the reader of the harnesses of a big project in the background moves what it
    read out of the passes as it reads (every `FREEZE_EVERY` harnesses and at its end), after a
    pass over the young objects, so that a full pass while it reads does not go through them (a
    pass held the window 160-240 ms after a 400-harness project opened, LAG4-03); the garbage of
    the reading is not kept; the views and the status are those read in the window; the objects
    go back into the passes when the project closes. A small project is left as it was."""
    import hds.gui.harness_reading as hr
    from hds import block_edit
    from hds.block_verify import link_status, verify
    from hds.blocks import load_blocks
    from hds.connection_list import load_views

    folder = tmp_path / "project"
    shutil.copytree(PROJECT, folder)
    monkeypatch.setattr(hr, "IN_WINDOW", 0)  # read beside
    monkeypatch.setattr(hr, "FREEZE_EVERY", 2)
    gq.freeze_read(gq.FROM_HARNESSES)
    assert gq.frozen() == 0  # a small project
    monkeypatch.setattr(gq, "FROM_HARNESSES", 2)  # the example project has 3 harnesses here
    freezes: list[int] = []
    real_freeze = gc.freeze

    def counted() -> None:
        freezes.append(1)
        real_freeze()

    monkeypatch.setattr(gc, "freeze", counted)
    tab = SystemTab()
    qtbot.addWidget(tab)
    tab.set_folder(folder)
    editor = tab.editor
    assert editor is not None
    qtbot.waitUntil(lambda: editor.status is not None, timeout=20000)
    assert len(freezes) >= 3 and gq.frozen() > 0  # after 2 harnesses, the reading, the compare
    diagram = block_edit.placed(load_blocks(folder / "system.blocks.yaml"))
    assert editor.status == link_status(verify(diagram, load_views(folder)), None, None)
    tab.set_folder(None)
    _gone_now(qtbot)
    qtbot.waitUntil(lambda: gq.frozen() == 0, timeout=5000)
    garbage = _Node()  # a cycle of the reading, dropped just before the reader freezes
    gone = weakref.ref(garbage)
    del garbage
    gq.freeze_read(3)
    assert gone() is None  # collected, not frozen
