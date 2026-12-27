# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Fold a subsystem on the System tab (roadmap R59): Fold, Unfold and Unfold all in the Diagram
menu and the menu of a frame, the Folded tick of the side panel, a double-click on the box, one
undo step each, saved at once; what a folded frame holds cannot be hit or selected, and Find and
a link to show unfold the frame that hides the item."""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication, QMenu

from hds.block_outputs import svg
from hds.blocks import FILE_NAME, load_blocks
from hds.gui import strings as S
from hds.gui.block_editor import BlockEditor

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = ROOT / "src" / "hds" / "examples" / FILE_NAME


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    out = tmp_path / "project"
    out.mkdir()
    (out / FILE_NAME).write_text(EXAMPLE.read_text(encoding="utf-8"), encoding="utf-8")
    return out


def _open(folder: Path, qtbot: object) -> BlockEditor:
    editor = BlockEditor(folder, lock_files=False)
    qtbot.addWidget(editor)  # type: ignore[attr-defined]
    editor.load()
    editor.show()
    QApplication.processEvents()
    return editor


def _drawn(editor: BlockEditor, qtbot: object) -> None:
    """Wait for the drawing of the last change: a drawing that took longer than
    `BACKGROUND_AFTER_S` (a busy test runner) makes the next one in the worker (LAG-01)."""
    qtbot.waitUntil(lambda: not editor.canvas.drawing_follows())  # type: ignore[attr-defined]


def _folded(folder: Path) -> list[str]:
    return [s.name for s in load_blocks(folder / FILE_NAME).subsystems if s.folded]


def test_fold_and_unfold_are_one_undo_step_each_and_saved(folder: Path, qtbot: object) -> None:
    editor = _open(folder, qtbot)
    editor.canvas.select(["subsystem:Avionics"])
    assert editor.actions_["fold"].isEnabled() and not editor.actions_["unfold"].isEnabled()
    editor.actions_["fold"].trigger()
    assert _folded(folder) == ["Avionics"]  # saved at once
    _drawn(editor, qtbot)
    assert editor.undo_stack.undoText() == S.BLK_UNDO_FOLD.format(names="Avionics")
    assert editor.canvas.selected == ["subsystem:Avionics"]  # the box stays selected
    assert not editor.actions_["fold"].isEnabled() and editor.actions_["unfold"].isEnabled()
    # the canvas draws what the export draws
    assert svg(editor.diagram) == svg(load_blocks(folder / FILE_NAME))
    assert not editor.canvas.items_of("block:OBC")
    assert editor.canvas.items_of("subsystem:Avionics")
    editor.actions_["unfold"].trigger()
    assert _folded(folder) == []
    _drawn(editor, qtbot)
    assert editor.canvas.items_of("block:OBC")
    editor.undo_stack.undo()
    assert _folded(folder) == ["Avionics"]
    editor.undo_stack.undo()
    assert _folded(folder) == []


def test_the_menus_offer_fold(folder: Path, qtbot: object) -> None:
    editor = _open(folder, qtbot)
    menu = QMenu()
    editor.fill_menu(menu)
    # one Fold submenu, so that the Diagram menu fits a laptop screen (VIS2-11)
    assert editor.fold_menu.menuAction() in menu.actions()
    assert editor.fold_menu.title() == S.BLK_MENU_FOLD
    texts = [a.text() for a in editor.fold_menu.actions()]
    for key in ("fold", "unfold", "unfold_all"):
        assert S.BLK_ACTIONS[key][0] in texts
        assert not editor.actions_[key].icon().isNull()
    frame = [a.objectName() for a in editor.canvas.frame_actions]
    assert "block_action_fold" in frame and "block_action_unfold" in frame


def test_hidden_items_cannot_be_hit_or_selected(folder: Path, qtbot: object) -> None:
    editor = _open(folder, qtbot)
    obc = editor.diagram.block("OBC")
    assert obc is not None and obc.box is not None
    from PySide6.QtCore import QPointF

    centre = QPointF(*obc.box.centre)  # the scene works in the units of the file
    assert editor.canvas.block_at(centre) == "OBC"
    assert editor.fold(["Avionics"])
    assert editor.canvas.block_at(centre) is None
    assert editor.canvas.block_near(centre) != "OBC"
    assert not editor.canvas.has("block:OBC")
    assert editor.canvas.has("interface:IF-1")  # drawn to the box
    assert not editor.canvas.has("interface:IF-6")  # OBC-Transceiver: inside, not drawn
    editor.canvas.select(["block:OBC", "subsystem:Avionics"])
    QApplication.processEvents()
    editor._show(editor.diagram, None)
    assert editor.canvas.selected == ["subsystem:Avionics"]
    editor.canvas.select(["interface:IF-1"])
    assert editor.canvas.bend_link() is None  # no bend points of a hidden route


def test_the_side_panel_tick_and_a_double_click_fold_and_unfold(
    folder: Path, qtbot: object
) -> None:
    editor = _open(folder, qtbot)
    editor.canvas.select(["subsystem:Power"])
    tick = editor.properties.sub_folded
    assert tick.isVisibleTo(editor.properties) and not tick.isChecked()
    tick.setChecked(True)
    assert _folded(folder) == ["Power"]
    editor.canvas.select(["subsystem:Power"])
    assert editor.properties.sub_folded.isChecked()
    editor.canvas.unfold_requested.emit("Power")  # a double-click on the box
    assert _folded(folder) == []


def test_unfold_all_and_its_message(folder: Path, qtbot: object) -> None:
    editor = _open(folder, qtbot)
    assert not editor.unfold_all()
    assert editor.last_message == S.BLK_NOTHING_FOLDED
    editor.fold(["Avionics", "Power"])
    assert sorted(_folded(folder)) == ["Avionics", "Power"]
    assert "Folded" in editor.check_text() and "Avionics" in editor.check_text()
    assert editor.unfold_all()
    assert _folded(folder) == []
    assert not editor.fold([])
    assert editor.last_message == S.BLK_SELECT_FRAMES


def test_find_unfolds_the_frame_that_hides_the_item(folder: Path, qtbot: object) -> None:
    editor = _open(folder, qtbot)
    editor.fold(["Avionics"])
    editor.fold(["Spacecraft"])
    shown = editor.show_keys(["block:OBC"])
    assert shown == ["block:OBC"]
    assert _folded(folder) == []  # both frames that hid it
    assert editor.canvas.selected == ["block:OBC"]
    assert "Spacecraft" in editor.last_message
    editor.undo_stack.undo()
    assert sorted(_folded(folder)) == ["Avionics", "Spacecraft"]


def test_a_link_to_show_unfolds_its_ends(folder: Path, qtbot: object) -> None:
    editor = _open(folder, qtbot)
    editor.fold(["Avionics"])
    editor.select_interfaces(["IF-6"])  # OBC-Transceiver, inside Avionics
    assert _folded(folder) == []
    assert editor.canvas.selected == ["interface:IF-6"]
