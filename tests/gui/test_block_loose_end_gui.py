# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""A link let go on empty ground of the block diagram (roadmap R37, 5.3 REQ-GUI-28 "a cable
dropped on empty ground is a saved loose end"): the loose end is a new plain block there, with
the link to it, as one undo step, written at once; the new block is selected with the cursor in
its Name and the status bar names both. Esc, a read-only diagram and a drop on the block itself
add nothing; a drop a few pixels beside a block goes to that block. The names are EXAMPLE data."""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtWidgets import QApplication

from hds.block_edit import placed
from hds.blocks import FILE_NAME, Diagram, load_blocks
from hds.gui import strings as S
from hds.gui.block_editor import BlockEditor
from hds.gui.main_window import MainWindow

SMALL = """\
format: 1
title: Loose ends (EXAMPLE)
subsystems:
  Avionics: {x: 0, y: 0, width: 400, height: 200}
blocks:
  OBC: {type: flight, models: [FM, EM], subsystem: Avionics, x: 30, y: 60, width: 150, height: 60}
  PCDU: {type: flight, models: [FM], x: 600, y: 60, width: 150, height: 60}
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
    window = BlockEditor(folder, lock_files=lock)
    qtbot.addWidget(window)  # type: ignore[attr-defined]
    window.load()
    window.resize(1300, 800)
    window.show()
    window.canvas.resetTransform()
    window.canvas.centerOn(375, 200)
    QApplication.processEvents()
    return window


def _vp(window: BlockEditor, x: float, y: float) -> QPoint:
    return window.canvas.mapFromScene(QPointF(x, y))


def _press_and_move(
    qtbot: object, window: BlockEditor, a: tuple[float, float], b: tuple[float, float]
) -> QPoint:
    vp = window.canvas.viewport()
    start, end = _vp(window, *a), _vp(window, *b)
    qtbot.mousePress(vp, Qt.MouseButton.LeftButton, pos=start)  # type: ignore[attr-defined]
    for i in range(1, 6):
        qtbot.mouseMove(vp, start + (end - start) * (i / 5))  # type: ignore[attr-defined]
    return end


def _drag(
    qtbot: object, window: BlockEditor, a: tuple[float, float], b: tuple[float, float]
) -> None:
    end = _press_and_move(qtbot, window, a, b)
    qtbot.mouseRelease(window.canvas.viewport(), Qt.MouseButton.LeftButton, pos=end)  # type: ignore[attr-defined]


def _on_disk(folder: Path) -> Diagram:
    return placed(load_blocks(folder / FILE_NAME))


def test_a_link_let_go_on_empty_ground_adds_a_named_block_and_the_link(
    folder: Path, qtbot: object
) -> None:
    window = _open(folder, qtbot)
    window.link_type.setCurrentIndex(window.link_type.findData("data"))
    # from the bottom edge of PCDU down to empty ground: the outline of the new block shows
    end = _press_and_move(qtbot, window, (675, 117), (675, 400))
    assert window.canvas._ghosts and window.canvas._target is None
    qtbot.mouseRelease(window.canvas.viewport(), Qt.MouseButton.LeftButton, pos=end)  # type: ignore[attr-defined]
    block = window.diagram.block("Unit")
    assert block is not None and block.type == "flight" and block.models == ()
    assert block.subsystem is None and block.library is None
    assert block.box is not None
    assert abs(block.box.centre[0] - 675) <= 10 and abs(block.box.centre[1] - 400) <= 10
    iface = window.diagram.interface("IF-2")
    assert iface is not None and iface.ends == ("PCDU", "Unit") and iface.type == "data"
    # the person sees the new block at once: selected, the cursor in its Name, the status bar
    assert window.canvas.selected == ["block:Unit"]
    props = window.properties
    assert props.pages.currentWidget() is props.block_page
    assert window.last_message == S.BLK_ADDED_LINKED.format(name="Unit", id="IF-2", block="PCDU")
    assert "Ctrl+Z" in window.last_message
    # written at once, as every change
    assert not window.is_modified()
    assert _on_disk(folder) == window.diagram
    # one undo step takes the block and the link away together
    assert window.undo_stack.undoText() == "Add Unit linked to PCDU"
    window.undo_stack.undo()
    assert window.diagram.block("Unit") is None and window.diagram.interface("IF-2") is None
    assert _on_disk(folder) == placed(load_blocks(folder / (FILE_NAME + ".bak")))
    window.undo_stack.redo()
    assert window.diagram.block("Unit") is not None and window.diagram.interface("IF-2")


def test_a_loose_end_in_a_frame_goes_into_the_frame_and_names_follow(
    folder: Path, qtbot: object
) -> None:
    window = _open(folder, qtbot)
    # Link mode: from anywhere on PCDU into the empty part of the Avionics frame
    window.actions_["link"].setChecked(True)
    _drag(qtbot, window, (675, 90), (300, 160))
    window.actions_["link"].setChecked(False)
    unit = window.diagram.block("Unit")
    assert unit is not None and unit.subsystem == "Avionics"
    # a second loose end gets the next free name
    _drag(qtbot, window, (675, 117), (1000, 500))
    assert window.diagram.block("Unit 2") is not None
    assert window.diagram.interface("IF-3").ends == ("PCDU", "Unit 2")  # type: ignore[union-attr]


def test_esc_the_block_itself_and_a_near_miss_add_no_block(folder: Path, qtbot: object) -> None:
    window = _open(folder, qtbot)
    before = window.diagram
    # Esc during the drag: nothing
    end = _press_and_move(qtbot, window, (675, 117), (675, 400))
    qtbot.keyClick(window.canvas, Qt.Key.Key_Escape)  # type: ignore[attr-defined]
    qtbot.mouseRelease(window.canvas.viewport(), Qt.MouseButton.LeftButton, pos=end)  # type: ignore[attr-defined]
    assert window.diagram == before
    # let go on the block it started from: nothing
    _drag(qtbot, window, (675, 117), (680, 95))
    assert window.diagram == before
    # let go a few pixels beside OBC: the link goes to OBC, no new block
    _drag(qtbot, window, (675, 117), (186, 90))
    assert window.diagram.block("Unit") is None
    iface = window.diagram.interface("IF-2")
    assert iface is not None and iface.ends == ("PCDU", "OBC")


def test_a_read_only_diagram_adds_no_block(folder: Path, qtbot: object) -> None:
    first = _open(folder, qtbot, lock=True)
    second = _open(folder, qtbot, lock=True)
    assert second.read_only and not second.canvas.editable
    _drag(qtbot, second, (675, 117), (675, 400))
    assert second.diagram.block("Unit") is None and _on_disk(folder).block("Unit") is None
    # the function refuses too (the status bar says why)
    assert second.link_to_ground("PCDU", None, 675, 400) is None
    assert _on_disk(folder).block("Unit") is None
    second.close_editor()
    first.close_editor()


def test_ctrl_z_of_the_main_window_takes_both_away(folder: Path, qtbot: object) -> None:
    main = MainWindow()
    qtbot.addWidget(main)  # type: ignore[attr-defined]
    editor = main.show_block_diagram(folder)
    assert editor is not None
    assert editor.link_to_ground("OBC", None, 1000, 500) == "Unit"
    assert len(editor.diagram.interfaces) == 2
    main.undo()
    assert editor.diagram.block("Unit") is None and len(editor.diagram.interfaces) == 1
    assert _on_disk(folder).block("Unit") is None
