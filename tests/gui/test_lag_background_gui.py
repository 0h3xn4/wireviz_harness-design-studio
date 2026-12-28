# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The drawing of a big block diagram in a worker (speed audit R220, LAG-01, LAG-10): a diagram
whose drawing took longer than BACKGROUND_AFTER_S is drawn in a worker next time, so that the
window answers meanwhile (300 to 400 links, or right-angle lines: 1 to 10 s per change). The
canvas then shows the drawing of the newest change, the same items as a drawing in the window
thread, with the selection of now; once a drawing is quick again, the canvas draws in the window
thread again. The devices and values are EXAMPLE data."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QGraphicsPathItem

import hds.gui.block_canvas_base as canvas_base
from hds.blocks import FILE_NAME, Diagram
from hds.gui.block_canvas_items import KEY, TextItem
from hds.gui.block_editor import BlockEditor
from hds.gui.main_window import MainWindow

ROOT = Path(__file__).resolve().parents[2]
PROJECT = ROOT / "tests" / "fixtures" / "project"
PLAN = """\
format: 1
title: Background test (EXAMPLE)
lines: right-angle
blocks:
  OBC: {type: flight, models: [FM], x: 40, y: 40, width: 160, height: 80}
  PCDU: {type: flight, models: [FM], x: 400, y: 40, width: 160, height: 80}
  Payload: {type: flight, models: [FM], x: 40, y: 300, width: 160, height: 80}
  Radio: {type: flight, models: [FM], x: 400, y: 300, width: 160, height: 80}
interfaces:
- {id: IF-1, from: OBC, to: PCDU, name: 28 V power, type: power}
- {id: IF-2, from: OBC, to: Payload, name: RS422 data, type: data}
- {id: IF-3, from: Payload, to: PCDU, name: 28V power, type: power}
- {id: IF-4, from: Radio, to: OBC, name: UART, type: data}
"""


def scene_state(editor: BlockEditor) -> list[tuple[Any, ...]]:
    """Everything the System tab canvas shows, item by item in drawing order, to compare."""
    out: list[tuple[Any, ...]] = []
    for item in sorted(editor.canvas.scene().items(), key=lambda i: i.zValue()):
        common = (item.zValue(), item.opacity(), item.toolTip(), item.data(KEY))
        if isinstance(item, QGraphicsPathItem):
            path = item.path()
            points = tuple(
                (round(path.elementAt(k).x, 3), round(path.elementAt(k).y, 3))
                for k in range(path.elementCount())
            )
            pen = item.pen()
            look = (pen.color().name(), pen.widthF(), tuple(pen.dashPattern()))
            out.append(("path", points, look, item.brush().color().name(), *common))
        elif isinstance(item, TextItem):
            pos = (round(item.pos().x(), 3), round(item.pos().y(), 3))
            out.append(("text", item.text, item.font.bold(), item.colour.name(), pos, *common))
        else:
            out.append((type(item).__name__, *common))
    return out


@pytest.fixture
def system(window: MainWindow, tmp_path: Path) -> BlockEditor:
    folder = tmp_path / "project"
    shutil.copytree(PROJECT, folder)
    (folder / FILE_NAME).write_text(PLAN, encoding="utf-8")
    assert window.open_file(folder / "W001.yml")
    blocks = window.show_block_diagram()
    assert blocks is not None
    QApplication.processEvents()
    return blocks


def _drawn_here(blocks: BlockEditor) -> list[tuple[Any, ...]]:
    """The scene of the diagram of now drawn in the window thread (to compare)."""
    blocks.canvas.slow = False
    blocks.canvas._request = None  # a fresh drawing, not the one shown (LAG3-04)
    blocks._draw(list(blocks.canvas.selected))
    assert not blocks.canvas.drawing_follows()
    return scene_state(blocks)


def test_a_slow_diagram_is_drawn_in_the_worker(system: BlockEditor) -> None:
    """R-PERF-48: with the canvas slow, a moved block is drawn in the worker: the diagram and
    the selection change at once, the items when the drawing comes, and they are the items of
    a drawing in the window thread."""
    canvas = system.canvas
    canvas.select(["block:OBC"])
    canvas.slow = True
    before = scene_state(system)
    canvas.move_selection(40, 20)
    obc = system.diagram.block("OBC")
    assert obc is not None and obc.box is not None and (obc.box.x, obc.box.y) == (80, 60)
    assert canvas.selected == ["block:OBC"]
    assert canvas.drawing_follows()
    # the block is at its new place at once, and its lines with it (quick lines, LAG4-01); the
    # line of the blocks that stay is the line of before until the new drawing comes
    lines = [t for t in scene_state(system) if t[-1] == "interface:IF-3"]
    assert lines and lines == [t for t in before if t[-1] == "interface:IF-3"]
    assert set(canvas.quick_lines_shown()) == {"IF-1", "IF-2", "IF-4"}
    assert scene_state(system) != before
    assert canvas.viewport().cursor().shape() == Qt.CursorShape.BusyCursor  # it follows
    canvas.finish_drawing()
    assert not canvas.drawing_follows()
    assert canvas.viewport().cursor().shape() == Qt.CursorShape.ArrowCursor
    background = scene_state(system)
    assert background != before
    assert canvas.selected == ["block:OBC"]
    assert background == _drawn_here(system)


def test_the_newest_change_is_drawn(system: BlockEditor) -> None:
    """Changes that come while the worker draws replace each other: the canvas shows the
    drawing of the last one."""
    canvas = system.canvas
    canvas.select(["block:PCDU"])
    canvas.slow = True
    for _ in range(3):
        canvas.move_selection(20, 0)
    canvas.finish_drawing()
    pcdu = system.diagram.block("PCDU")
    assert pcdu is not None and pcdu.box is not None and pcdu.box.x == 460
    assert scene_state(system) == _drawn_here(system)


def test_the_canvas_draws_in_the_window_again_once_quick(
    system: BlockEditor, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A drawing longer than BACKGROUND_AFTER_S makes the next ones in the worker; once the
    last DRAWINGS_SEEN drawings were quicker, the canvas draws in the window thread again."""
    canvas = system.canvas
    monkeypatch.setattr(canvas_base, "BACKGROUND_AFTER_S", 0.0)

    def draw_again() -> None:  # drawn again, not the drawing shown (LAG3-04)
        canvas._request = None
        system._draw(None)

    draw_again()
    assert canvas.slow
    monkeypatch.setattr(canvas_base, "BACKGROUND_AFTER_S", 60.0)
    draw_again()
    assert canvas.drawing_follows()
    canvas.finish_drawing()
    assert not canvas.slow
    draw_again()
    assert not canvas.drawing_follows()


def test_a_canvas_stays_slow_until_the_drawings_are_clearly_quick(system: BlockEditor) -> None:
    """R-PERF-61: a drawing a little under BACKGROUND_AFTER_S keeps a slow canvas drawing in the
    worker (on Windows the Enter of a 400-link diagram went back to the window thread and held
    it 0.4 s); once the last DRAWINGS_SEEN drawings took less than QUICK_AGAIN of it, the canvas
    draws in the window thread again."""
    canvas = system.canvas
    limit = canvas_base.BACKGROUND_AFTER_S
    # Start from a quick canvas: on a slow runner the fixture's first real drawing can take
    # longer than the limit and leave the canvas slow before the test begins.
    canvas.slow = False
    canvas._times = []
    for seconds in (limit * 0.9, limit * 0.9, limit * 0.9):
        canvas._took(seconds)
    assert not canvas.slow  # quick drawings: the window thread
    canvas._took(limit * 1.1)
    assert canvas.slow
    for seconds in (limit * 0.9, limit * 0.9, limit * 0.9):
        canvas._took(seconds)
        assert canvas.slow  # a little under the limit: still in the worker
    for _ in range(canvas_base.DRAWINGS_SEEN):
        canvas._took(limit * canvas_base.QUICK_AGAIN * 0.9)
    assert not canvas.slow


def test_a_drawing_of_an_older_state_stops(qapp: QApplication) -> None:
    """R-PERF-58: the drawing that is being made stops at its next line or label when a newer
    change comes (it took the time of the window for nothing); nothing is shown for it, and the
    newest request is drawn after it."""
    import threading

    from hds.block_outputs import Drawing, stop_point
    from hds.gui.block_drawing_job import DrawingJobs, DrawingRequest

    running = threading.Event()

    class Endless(DrawingRequest):
        def draw(self) -> Drawing:  # a drawing that only ends when it is stopped
            running.set()
            while True:
                stop_point()

    jobs = DrawingJobs()
    shown: list[object] = []
    jobs.drawn.connect(lambda request, d, seconds: shown.append(request))
    old = Endless(Diagram(), None, None, "")
    jobs.ask(old)
    assert running.wait(10)
    new = DrawingRequest(Diagram(), None, None, "")
    jobs.stop()
    jobs.ask(new)
    jobs.finish()
    assert shown == [new]
    assert not jobs.busy()


def test_a_window_deleted_before_its_drawing_starts_asks_for_nothing(
    qtbot: Any, tmp_path: Path
) -> None:
    """The start of the worker waits for the next turn of the event loop; a window closed and
    deleted in between (the canvas with its worker pool) drops that start: it ran on the
    deleted pool ("Internal C++ object (QThreadPool) already deleted", a Windows runner after a
    test with a slow canvas, PR 881)."""
    from PySide6.QtCore import QEvent
    from shiboken6 import isValid

    folder = tmp_path / "project"
    shutil.copytree(PROJECT, folder)
    (folder / FILE_NAME).write_text(PLAN, encoding="utf-8")
    win = MainWindow()
    win.show()
    assert win.open_file(folder / "W001.yml")
    blocks = win.show_block_diagram()
    assert blocks is not None
    QApplication.processEvents()
    canvas = blocks.canvas
    canvas.select(["block:OBC"])
    canvas.slow = True
    canvas.move_selection(40, 20)
    assert canvas._waiting is not None  # the worker starts in the next turn
    win.ask_unsaved = lambda: "discard"  # type: ignore[method-assign]
    win.close()
    win.deleteLater()
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    assert not isValid(canvas)
    QApplication.processEvents()  # the start of the worker ran here
