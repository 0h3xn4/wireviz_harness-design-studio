# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Started with a harness file of a big project, the window answers (LAG4-03: the installed
6.41.1 stopped for 0.4 to 1.1 s right after the harness of a 400-harness project showed). The
System tab, hidden behind the Harness tab, keeps its drawing until it shows, and then shows the
drawing it would have shown before; a drawing in the worker lets the window thread go first while
it handles any event, not only those of the main window; what waits for the drawing gets it at
once. All values are EXAMPLE data."""

from __future__ import annotations

import shutil
import threading
import time
from pathlib import Path

import pytest
from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtWidgets import QApplication

import hds.gui.block_file_commands as bfc
import hds.gui.fill_count as fc
from hds.gui.block_drawing_job import DrawingRequest
from hds.gui.main_window import MainWindow

PROJECT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "project"


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    out = tmp_path / "project"
    shutil.copytree(PROJECT, out)
    return out


def _opened(window: MainWindow, folder: Path, monkeypatch: pytest.MonkeyPatch) -> MainWindow:
    monkeypatch.setattr(bfc, "FIRST_BESIDE", 0)  # every diagram is big: drawn in the worker
    assert window.open_file(folder / "W001.yml")
    QApplication.processEvents()
    return window


def _settled(window: MainWindow, qtbot: object) -> None:
    editor = window.system.editor
    assert editor is not None
    qtbot.waitUntil(  # type: ignore[attr-defined]
        lambda: not editor.reading_harnesses() and not editor.canvas.drawing_follows(),
        timeout=20000,
    )


def test_a_hidden_system_tab_draws_when_it_shows(
    window: MainWindow, folder: Path, qtbot: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-PERF-122: while the Harness tab shows, the System tab gives no drawing to the worker
    (the scene does not show the newest state); once it shows, its drawing comes, and it is
    the drawing that the window thread makes of the same diagram and status."""
    asked: list[DrawingRequest] = []
    _opened(window, folder, monkeypatch)
    editor = window.system.editor
    assert editor is not None and window.tabs.currentWidget() is not window.system
    canvas = editor.canvas
    real_ask = canvas._drawing.ask
    monkeypatch.setattr(canvas._drawing, "ask", lambda r: asked.append(r) or real_ask(r))
    for _ in range(5):
        QApplication.processEvents()
    assert canvas.drawing_follows() and not asked
    assert canvas._shown is None or canvas._shown[0] is not canvas._request
    window.tabs.setCurrentWidget(window.system)
    _settled(window, qtbot)
    assert asked and asked[-1] is canvas._request
    assert canvas.has("interface:" + editor.diagram.interfaces[0].id)
    shown = canvas._shown
    assert shown is not None and shown[0] is canvas._request
    request = canvas._request
    fresh = DrawingRequest(editor.diagram, request.status, request.marks, request.boundary)
    assert shown[1] == fresh.draw()


def test_what_waits_for_the_drawing_of_a_hidden_tab_gets_it(
    window: MainWindow, folder: Path, qtbot: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-PERF-122: `finish_drawing` (a picture, a test) makes the drawing of a hidden tab at once,
    and showing the tab then draws nothing again."""
    _opened(window, folder, monkeypatch)
    editor = window.system.editor
    assert editor is not None
    canvas = editor.canvas
    assert canvas.drawing_follows()
    canvas.finish_drawing()
    assert not canvas.drawing_follows()
    assert canvas.has("interface:" + editor.diagram.interfaces[0].id)
    asked: list[DrawingRequest] = []
    monkeypatch.setattr(canvas._drawing, "ask", asked.append)
    window.tabs.setCurrentWidget(window.system)
    for _ in range(5):
        QApplication.processEvents()
    assert not asked


def test_a_canvas_that_is_not_in_a_shown_window_draws_as_before(
    folder: Path, qtbot: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-PERF-122: only a hidden tab of a shown window keeps its drawing: a System tab made
    before its window shows (or alone) draws in the worker at once, as before."""
    from hds.gui.block_editor import BlockEditor

    monkeypatch.setattr(bfc, "FIRST_BESIDE", 0)
    editor = BlockEditor(folder, lock_files=False)
    qtbot.addWidget(editor)  # type: ignore[attr-defined]
    editor.load()
    assert editor.canvas.drawing_follows()
    with qtbot.waitSignal(editor.canvas.drawn, timeout=20000):  # type: ignore[attr-defined]
        pass


def test_the_worker_lets_the_window_thread_go_first_while_it_is_awake(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-PERF-123: the window thread is awake from the `awake` of its event dispatcher until its
    `aboutToBlock` (any event, not only those of the main window); a drawing in the worker waits
    meanwhile (at most `BUSY_CAP_S` of one wake), and goes on when the window waits for it."""
    assert fc._watched  # the main window follows the dispatcher of its thread
    seen: list[float] = []
    idle: list[float] = []
    loop = QEventLoop()
    stop = threading.Event()

    def sample() -> None:  # from another thread, while the window thread waits for its timers
        while not stop.is_set():
            idle.append(fc._awake[0])
            time.sleep(0.002)

    QTimer.singleShot(100, lambda: seen.append(fc._awake[0]))
    QTimer.singleShot(250, loop.quit)
    sampler = threading.Thread(target=sample)
    sampler.start()
    loop.exec()
    stop.set()
    sampler.join()
    assert seen and seen[0] > 0.0  # a timer of the window thread runs while it is awake
    assert 0.0 in idle  # it waited for the next timer in between
    monkeypatch.setattr(fc, "_used_at", [0.0])
    monkeypatch.setattr(fc, "_busy", [0, 0.0])
    monkeypatch.setattr(fc, "_awake", [time.monotonic()])
    calls: list[int] = []

    def stopped() -> bool:
        calls.append(1)
        return len(calls) > 3

    assert fc.after_window(stopped)  # waited while awake, until the drawing was wanted no more
    assert len(calls) == 4
    fc._awake[0] = time.monotonic() - fc.BUSY_CAP_S - 0.01  # awake too long: no more waiting
    assert not fc.after_window(lambda: False)
    fc._awake[0] = time.monotonic()
    fc.window_waits()  # the window waits for the worker
    assert not fc.after_window(lambda: False)
