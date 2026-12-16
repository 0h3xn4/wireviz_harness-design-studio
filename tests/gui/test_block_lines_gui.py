# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Right-angle or straight lines on the System tab (`lines` of `system.blocks.yaml`): the choice
is in the Properties of the diagram (Lines), in the Diagram menu and in the menu of a right-click
on empty ground (Right-angle lines); it is one undo step, written at once like every change, and
the canvas draws what `blocks export` draws. A new diagram starts with right-angle lines; a file
without the key keeps its straight lines until the person changes them."""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication, QGraphicsPathItem

from hds.block_outputs import drawing
from hds.blocks import FILE_NAME, RIGHT_ANGLE, STRAIGHT, load_blocks
from hds.gui import strings as S
from hds.gui.block_editor import BlockEditor
from hds.gui.main_window import MainWindow

SMALL = """\
format: 1
title: Small (EXAMPLE)
blocks:
  OBC: {type: flight, models: [FM], x: 0, y: 0, width: 150, height: 60}
  PCDU: {type: flight, models: [FM], x: 400, y: 200, width: 150, height: 60}
interfaces:
- {id: IF-1, from: OBC, to: PCDU, name: 28 V power, type: power}
"""


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    out = tmp_path / "project"
    out.mkdir()
    (out / FILE_NAME).write_text(SMALL, encoding="utf-8")
    return out


def _open(folder: Path, qtbot: object, lock: bool = False) -> BlockEditor:
    editor = BlockEditor(folder, lock_files=lock)
    qtbot.addWidget(editor)  # type: ignore[attr-defined]
    editor.load()
    editor.resize(1200, 700)
    editor.show()
    QApplication.processEvents()
    return editor


def _line_points(editor: BlockEditor) -> list[tuple[float, float]]:
    (item,) = [
        i for i in editor.canvas.items_of("interface:IF-1") if isinstance(i, QGraphicsPathItem)
    ]
    path = item.path()
    return [(path.elementAt(k).x, path.elementAt(k).y) for k in range(path.elementCount())]


def test_an_old_file_keeps_straight_lines_and_the_choices_say_so(
    folder: Path, qtbot: object
) -> None:
    editor = _open(folder, qtbot)
    assert editor.diagram.lines == STRAIGHT
    assert not editor.actions_["right_angle"].isChecked()
    assert editor.properties.lines.currentData() == STRAIGHT
    assert editor.properties.lines.isVisibleTo(editor.properties)  # nothing selected
    assert len(_line_points(editor)) == 2  # one straight run, corner to corner
    assert (folder / FILE_NAME).read_text(encoding="utf-8") == SMALL  # nothing written


def test_lines_in_the_properties_draws_right_angle_and_is_one_undo_step(
    folder: Path, qtbot: object
) -> None:
    editor = _open(folder, qtbot)
    box = editor.properties.lines
    box.setCurrentIndex(box.findData(RIGHT_ANGLE))
    box.activated.emit(box.currentIndex())
    assert editor.diagram.lines == RIGHT_ANGLE
    assert load_blocks(folder / FILE_NAME).lines == RIGHT_ANGLE  # written at once
    assert editor.actions_["right_angle"].isChecked()
    pts = _line_points(editor)
    assert len(pts) > 2
    assert all(p[0] == q[0] or p[1] == q[1] for p, q in zip(pts, pts[1:], strict=False))
    # the canvas shows what blocks export draws
    d = drawing(editor.diagram)
    dx, dy = d.origin
    (line,) = [s for s in d.shapes if getattr(s, "key", None) == "interface:IF-1"][:1]
    assert pts == [(x - dx, y - dy) for x, y in line.points]  # type: ignore[union-attr]
    assert editor.undo_stack.undoText() == S.BLK_UNDO_LINES[RIGHT_ANGLE]
    editor.undo_stack.undo()
    assert load_blocks(folder / FILE_NAME).lines == STRAIGHT
    assert box.currentData() == STRAIGHT and not editor.actions_["right_angle"].isChecked()
    assert len(_line_points(editor)) == 2


def test_the_menu_entry_ticks_and_unticks_right_angle_lines(folder: Path, qtbot: object) -> None:
    editor = _open(folder, qtbot)
    act = editor.actions_["right_angle"]
    assert act.isCheckable() and act.text() == S.BLK_ACTIONS["right_angle"][0]
    assert act in editor.canvas.ground_actions  # right-click on empty ground
    act.trigger()
    assert act.isChecked() and load_blocks(folder / FILE_NAME).lines == RIGHT_ANGLE
    assert editor.properties.lines.currentData() == RIGHT_ANGLE
    act.trigger()
    assert not act.isChecked() and load_blocks(folder / FILE_NAME).lines == STRAIGHT
    editor.refresh_types()  # the ground menu is made again with the types: the entry stays
    assert act in editor.canvas.ground_actions


def test_the_diagram_menu_holds_right_angle_lines(tmp_path: Path, qtbot: object) -> None:
    main = MainWindow()
    qtbot.addWidget(main)  # type: ignore[attr-defined]
    blank = tmp_path / "blank"
    blank.mkdir()
    main.show_block_diagram(blank)
    main.system.note_button.click()  # Create diagram
    editor = main.system.editor
    assert editor is not None
    # a new diagram starts with right-angle lines
    assert editor.diagram.lines == RIGHT_ANGLE
    assert load_blocks(blank / FILE_NAME).lines == RIGHT_ANGLE
    main.diagram_menu.aboutToShow.emit()
    entries = [a for a in main.diagram_menu.actions() if not a.isSeparator()]
    (entry,) = [a for a in entries if a.text() == S.BLK_ACTIONS["right_angle"][0]]
    assert entry.isChecked()


def test_a_read_only_diagram_does_not_change_its_lines(folder: Path, qtbot: object) -> None:
    first = _open(folder, qtbot, lock=True)
    second = _open(folder, qtbot, lock=True)
    assert second.read_only
    act = second.actions_["right_angle"]
    assert not act.isEnabled() and not second.properties.isEnabled()
    assert not second.set_lines(RIGHT_ANGLE)
    assert not act.isChecked() and load_blocks(folder / FILE_NAME).lines == STRAIGHT
    second.close_editor()
    first.close_editor()


CROSS = """\
format: 1
lines: right-angle
blocks:
  A: {type: egse, x: 0, y: 200, width: 150, height: 56}
  B: {type: egse, x: 600, y: 200, width: 150, height: 56}
  C: {type: egse, x: 300, y: 0, width: 150, height: 56}
  D: {type: egse, x: 300, y: 400, width: 150, height: 56}
interfaces:
- {id: IF-1, from: A, to: B, name: Level, type: data}
- {id: IF-2, from: C, to: D, name: Upright, type: data}
"""


def test_where_two_lines_cross_the_canvas_draws_the_jump(folder: Path, qtbot: object) -> None:
    """Two crossing lines: the level one jumps over the upright one on the canvas, exactly as
    in the exported picture (tests/test_block_jumps.py), so a crossing is no junction."""
    (folder / FILE_NAME).write_text(CROSS, encoding="utf-8")
    editor = _open(folder, qtbot)
    pts = _line_points(editor)
    assert len(pts) > 2  # the half circle of the jump
    d = drawing(editor.diagram)
    dx, dy = d.origin
    (line,) = [s for s in d.shapes if getattr(s, "key", None) == "interface:IF-1"][:1]
    want = [(x - dx, y - dy) for x, y in line.points]  # type: ignore[union-attr]
    assert len(pts) == len(want)
    assert all(p == pytest.approx(w) for p, w in zip(pts, want, strict=True))
    (upright,) = [
        i for i in editor.canvas.items_of("interface:IF-2") if isinstance(i, QGraphicsPathItem)
    ]
    assert upright.path().elementCount() == 2  # the upright line runs through
