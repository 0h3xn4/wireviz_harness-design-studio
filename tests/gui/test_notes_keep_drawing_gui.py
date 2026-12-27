# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""A change on the System tab that no shape shows (the notes or requirements of a block) keeps
the drawing on the canvas instead of drawing the diagram again (LAG3-04: with right-angle lines
400 links were drawn again for 9 s after an edit of the notes of a block). The scene is the one
a fresh drawing gives. All values are EXAMPLE data."""

from __future__ import annotations

import shutil
import threading
from pathlib import Path
from typing import Any

import pytest
from PySide6.QtWidgets import QApplication, QGraphicsPathItem

from hds.blocks import FILE_NAME
from hds.gui.block_canvas_items import KEY, TextItem
from hds.gui.block_editor import BlockEditor
from hds.gui.main_window import MainWindow
from hds.gui.theme import current_theme

ROOT = Path(__file__).resolve().parents[2]
PROJECT = ROOT / "tests" / "fixtures" / "project"
PLAN = """\
format: 1
title: Notes test (EXAMPLE)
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
    """Everything the canvas shows, item by item in drawing order (as test_lag_background)."""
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
    blocks.canvas.finish_drawing()
    return blocks


def _fresh(blocks: BlockEditor) -> list[tuple[Any, ...]]:
    """The scene of the diagram of now from a fresh drawing in the window thread."""
    blocks.canvas.slow = False
    blocks.canvas._request = None
    blocks._draw(list(blocks.canvas.selected))
    assert not blocks.canvas.drawing_follows()
    return scene_state(blocks)


def _note(blocks: BlockEditor, text: str) -> None:
    blocks.canvas.select(["block:OBC"], emit=True)
    QApplication.processEvents()
    blocks.properties.block_notes.setText(text)
    blocks.properties.block_notes.editingFinished.emit()
    QApplication.processEvents()


def test_a_note_on_a_slow_canvas_draws_nothing_again(system: BlockEditor) -> None:
    """R-PERF-89: with the canvas slow (a big diagram), a new note of a block starts no drawing
    in the worker; the note is in the diagram and the file, the scene is a fresh drawing's."""
    canvas = system.canvas
    canvas.slow = True
    canvas.select(["block:OBC"], emit=True)
    QApplication.processEvents()
    before = scene_state(system)
    _note(system, "Checked at the bench (EXAMPLE)")
    obc = system.diagram.block("OBC")
    assert obc is not None and obc.notes == "Checked at the bench (EXAMPLE)"
    assert "Checked at the bench" in system.path.read_text(encoding="utf-8")
    assert not canvas.drawing_follows()  # nothing drawn again
    assert canvas.selected == ["block:OBC"]
    assert scene_state(system) == before
    assert before == _fresh(system)


def test_a_note_while_a_drawing_follows_waits_for_it(system: BlockEditor) -> None:
    """R-PERF-89: a note while the drawing of a moved block is on its way starts no other
    drawing; the drawing on its way is shown and it is the fresh drawing of the diagram."""
    canvas = system.canvas
    canvas.slow = True
    canvas.select(["block:PCDU"], emit=True)
    canvas.move_selection(40, 0)
    assert canvas.drawing_follows()
    wanted = canvas._request
    _note(system, "Moved for the harness (EXAMPLE)")
    assert canvas._request is wanted  # still the drawing of the move
    canvas.finish_drawing()
    assert not canvas.drawing_follows()
    obc = system.diagram.block("OBC")
    assert obc is not None and obc.notes == "Moved for the harness (EXAMPLE)"
    shown = scene_state(system)
    assert shown == _fresh(system)


def test_a_moved_block_is_still_drawn_again(system: BlockEditor) -> None:
    """R-PERF-89: a change that a shape shows is drawn as before."""
    canvas = system.canvas
    canvas.slow = True
    canvas.select(["block:OBC"], emit=True)
    canvas.move_selection(20, 0)
    assert canvas.drawing_follows()
    canvas.finish_drawing()
    assert scene_state(system) == _fresh(system)


def test_a_new_theme_restyles_a_kept_drawing(system: BlockEditor) -> None:
    """R-PERF-89: the theme still changes the colours of the scene (made again from the drawing
    it shows) and they are the colours of a fresh drawing."""
    theme, app = current_theme(), QApplication.instance()
    assert isinstance(app, QApplication)
    start = theme.mode
    before = scene_state(system)
    try:
        theme.apply(app, "dark" if theme.name != "dark" else "light")
        QApplication.processEvents()
        system.canvas.finish_drawing()
        restyled = scene_state(system)
        assert restyled != before
        assert restyled == _fresh(system)
    finally:
        theme.apply(app, start)
        QApplication.processEvents()


def test_the_drawing_worker_lets_the_window_paint_first(
    system: BlockEditor, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-PERF-90: while the main window handles an event (its paint), the drawing of a slow
    canvas waits between two lines or labels; it is shown once the window is free, and it is
    the fresh drawing (LAG3-01)."""
    from hds.gui import fill_count

    canvas = system.canvas
    canvas.slow = True
    monkeypatch.setattr(fill_count, "BUSY_CAP_S", 60.0)
    canvas.select(["block:Radio"], emit=True)
    fill_count.window_waits()
    fill_count.window_busy()
    try:
        canvas.move_selection(0, 40)
        canvas._ask()  # the worker starts now (it waits for the rest of the change otherwise)
        assert canvas.drawing_follows()
        held = threading.Event()
        assert not held.wait(0.3)
        job = canvas._drawing._job
        assert job is not None and not canvas._drawing._made  # it waits for the window
    finally:
        fill_count.window_free()
    canvas.finish_drawing()
    assert not canvas.drawing_follows()
    assert scene_state(system) == _fresh(system)
