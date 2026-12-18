# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Align, spread and same size on the System tab (roadmap R58): the Align submenu of the Diagram
menu and of the menu of a block, one undo step each, written at once, a word in the status bar
when too few blocks are selected or nothing changes, and no block changes its subsystem."""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication, QMenu

from hds.block_edit import ALIGNS, SPREADS, placed
from hds.blocks import FILE_NAME, Diagram, load_blocks
from hds.gui import strings as S
from hds.gui.block_editor import BlockEditor
from hds.gui.block_editor_actions import ICONS
from hds.gui.icons import ICONS as PATHS

SMALL = """\
format: 1
title: Small (EXAMPLE)
subsystems:
  Avionics: {x: 0, y: 0, width: 400, height: 200}
blocks:
  OBC: {type: flight, models: [FM, EM], subsystem: Avionics, x: 30, y: 60, width: 150, height: 60}
  PCDU: {type: flight, models: [FM], x: 600, y: 60, width: 150, height: 60}
  Payload: {type: flight, models: [FM], x: 640, y: 300, width: 200, height: 80}
  PSU: {type: egse, x: 1200, y: 500, width: 150, height: 60}
interfaces:
- {id: IF-1, from: OBC, to: PCDU, name: 28 V power, type: power}
"""

KEYS = (
    *(f"align_{h}" for h in ALIGNS),
    *(f"spread_{h}" for h in SPREADS),
    "same_size",
)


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
    QApplication.processEvents()
    return window


def _on_disk(folder: Path) -> Diagram:
    return placed(load_blocks(folder / FILE_NAME))


def _right(window: BlockEditor, name: str) -> float:
    box = window.diagram.block(name).box  # type: ignore[union-attr]
    assert box is not None
    return box.x + box.width


def test_the_align_submenu_holds_every_command_in_both_menus(folder: Path, qtbot: object) -> None:
    window = _open(folder, qtbot)
    keys = [k for k in window.ALIGN_MENU if k is not None]
    assert sorted(keys) == sorted(KEYS)
    assert [a for a in window.align_menu.actions() if not a.isSeparator()] == [
        window.actions_[k] for k in keys
    ]
    for k in KEYS:  # each has a name, a tip and an icon
        act = window.actions_[k]
        assert act.text() == S.BLK_ACTIONS[k][0] and act.toolTip()
        assert ICONS[k] in PATHS
    menu = QMenu()
    window.fill_menu(menu)
    assert window.align_menu.menuAction() in menu.actions()
    assert window.actions_["align_left"] not in menu.actions()  # in the submenu, not twice
    assert window.align_menu.menuAction() in window.canvas.item_actions
    assert window.align_menu.title() == S.BLK_MENU_ALIGN


def test_align_right_is_one_undo_step_written_at_once(folder: Path, qtbot: object) -> None:
    window = _open(folder, qtbot)
    before = window.diagram
    window.canvas.select(["block:PCDU", "block:Payload", "block:OBC"])
    window.actions_["align_right"].trigger()
    assert _right(window, "OBC") == _right(window, "PCDU") == _right(window, "Payload") == 840
    assert window.diagram.parent_of("OBC") == "Avionics"  # its frame grew; it stayed in it
    assert window.diagram.parent_of("PCDU") is None
    assert _on_disk(window.folder) == window.diagram
    assert window.undo_stack.undoText() == S.BLK_UNDO_ALIGN
    # the selection stays, so that a second command acts on the same blocks
    assert set(window.canvas.selected) == {"block:PCDU", "block:Payload", "block:OBC"}
    window.undo_stack.undo()
    assert window.diagram == before and _on_disk(window.folder) == before


def test_spread_and_same_size_from_the_menu(folder: Path, qtbot: object) -> None:
    window = _open(folder, qtbot)
    window.canvas.select(["block:PCDU", "block:Payload", "block:PSU"])
    window.actions_["spread_down"].trigger()
    pcdu, payload, psu = (window.diagram.block(n).box for n in ("PCDU", "Payload", "PSU"))  # type: ignore[union-attr]
    assert pcdu is not None and payload is not None and psu is not None
    assert pcdu.y == 60 and psu.y == 500
    assert abs((payload.y - (pcdu.y + pcdu.height)) - (psu.y - (payload.y + payload.height))) <= 10
    assert window.undo_stack.undoText() == S.BLK_UNDO_SPREAD
    window.canvas.select(["block:Payload", "block:PCDU", "block:PSU"])
    window.actions_["same_size"].trigger()
    for n in ("PCDU", "PSU"):
        box = window.diagram.block(n).box  # type: ignore[union-attr]
        assert box is not None and (box.width, box.height) == (200, 80)
    assert window.undo_stack.undoText() == S.BLK_UNDO_SAME_SIZE
    assert _on_disk(window.folder) == window.diagram


def test_too_few_blocks_or_nothing_to_change_says_so(folder: Path, qtbot: object) -> None:
    window = _open(folder, qtbot)
    before = window.diagram
    window.canvas.select(["block:PCDU"])
    assert not window.align("left")
    assert window.last_message == S.BLK_ALIGN_FEW
    window.canvas.select(["block:PCDU", "block:PSU"])
    assert not window.spread("across")
    assert window.last_message == S.BLK_SPREAD_FEW
    window.canvas.select(["interface:IF-1", "block:PSU"])
    assert not window.same_size()
    assert window.last_message == S.BLK_SAME_SIZE_FEW
    window.canvas.select(["block:PCDU", "block:OBC"])
    assert not window.align("top")  # both at y 60 already
    assert window.last_message == S.BLK_TIDY_ALREADY
    assert window.diagram == before and not window.undo_stack.canUndo()


def test_a_read_only_diagram_offers_no_align(folder: Path, qtbot: object) -> None:
    first = _open(folder, qtbot, lock=True)
    second = _open(folder, qtbot, lock=True)
    assert second.read_only
    second.canvas.select(["block:PCDU", "block:Payload"])
    first.canvas.select(["block:PCDU", "block:Payload"])
    assert not any(second.actions_[k].isEnabled() for k in KEYS)
    assert all(first.actions_[k].isEnabled() for k in KEYS)
    second.canvas.select(["block:PCDU", "block:Payload"])
    assert not second.align("right")
    assert second.diagram == first.diagram
    second.close_editor()
    first.close_editor()
