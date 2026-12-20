# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Redundant pairs on the System tab (roadmap R72): Diagram > Mark as redundant pair with two
links selected (also in the menu of a link), Take redundant pair apart, the field Redundant with
in the Properties of a link, and the tick of Add copies… (off by default). Each change is one
undo step, written at once. The names are EXAMPLE data."""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication, QMenu

from hds.block_edit import placed
from hds.blocks import FILE_NAME, Diagram, load_blocks
from hds.gui import strings as S
from hds.gui.block_dialogs import CopiesDialog
from hds.gui.block_editor import BlockEditor

SMALL = """\
format: 1
title: Redundant pairs (EXAMPLE)
blocks:
  OBC-A: {type: flight, models: [FM], x: 30, y: 60, width: 150, height: 60}
  OBC-B: {type: flight, models: [FM], x: 30, y: 260, width: 150, height: 60}
  PCDU: {type: flight, models: [FM], x: 600, y: 160, width: 150, height: 60}
interfaces:
- {id: IF-1, from: PCDU, to: OBC-A, name: 28 V power nominal, type: power}
- {id: IF-2, from: PCDU, to: OBC-B, name: 28 V power redundant, type: power}
- {id: IF-3, from: OBC-A, to: OBC-B, name: Cross strap, type: data}
"""


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    out = tmp_path / "project"
    out.mkdir()
    (out / FILE_NAME).write_text(SMALL, encoding="utf-8")
    return out


def _open(folder: Path, qtbot: object) -> BlockEditor:
    window = BlockEditor(folder, lock_files=False)
    qtbot.addWidget(window)  # type: ignore[attr-defined]
    window.load()
    window.resize(1300, 800)
    window.show()
    QApplication.processEvents()
    return window


def _on_disk(folder: Path) -> Diagram:
    return placed(load_blocks(folder / FILE_NAME))


def test_mark_as_redundant_pair_needs_two_links_and_is_one_undo_step(
    folder: Path, qtbot: object
) -> None:
    window = _open(folder, qtbot)
    mark, apart = window.actions_["redundant_pair"], window.actions_["unpair"]
    # in the Diagram menu (its Link submenu, HF8-14) and in the menu of a link
    menu = QMenu()
    window.fill_menu(menu)
    assert window.link_menu.menuAction() in menu.actions()
    assert {mark, apart} <= set(window.link_menu.actions())
    assert {mark, apart} <= set(window.canvas.link_actions)
    assert mark.text() == S.BLK_ACTIONS["redundant_pair"][0]
    window.canvas.select(["interface:IF-1"])
    assert not mark.isEnabled() and not apart.isEnabled()
    window.canvas.select(["interface:IF-1", "block:PCDU"])
    assert not mark.isEnabled()
    window.canvas.select(["interface:IF-1", "interface:IF-2"])
    assert mark.isEnabled() and not apart.isEnabled()
    assert window.mark_redundant()
    assert window.diagram.redundant_partners("IF-2") == ("IF-1",)
    assert _on_disk(folder).interface("IF-1").redundant_with == "IF-2"  # type: ignore[union-attr]
    assert window.last_message == S.BLK_REDUNDANT_DONE.format(a="IF-1", b="IF-2")
    assert window.undo_stack.undoText() == S.BLK_UNDO_REDUNDANT.format(a="IF-1", b="IF-2")
    assert apart.isEnabled()
    # a second time: said, nothing changes
    assert not window.mark_redundant()
    assert window.last_message == S.BLK_REDUNDANT_ALREADY.format(a="IF-1", b="IF-2")
    window.undo_stack.undo()
    assert window.diagram.redundant_pairs() == () and _on_disk(folder).redundant_pairs() == ()
    window.undo_stack.redo()
    # take it apart: one undo step too
    window.canvas.select(["interface:IF-2"])
    assert apart.isEnabled()
    assert window.unpair()
    assert window.diagram.redundant_pairs() == () and _on_disk(folder).redundant_pairs() == ()
    assert window.last_message == S.BLK_UNPAIR_DONE.format(ids="IF-2")
    assert not window.unpair()
    assert window.last_message == S.BLK_UNPAIR_SELECT
    window.canvas.select(["interface:IF-1"])
    assert not window.mark_redundant()
    assert window.last_message == S.BLK_REDUNDANT_SELECT


def test_redundant_with_in_the_properties_of_a_link(folder: Path, qtbot: object) -> None:
    window = _open(folder, qtbot)
    props = window.properties
    window.canvas.select(["interface:IF-1"])
    box = props.if_redundant
    assert box.currentData() == "" and box.currentText() == S.BLK_REDUNDANT_NONE
    # every other link to choose from, with its name and blocks
    assert [box.itemData(n) for n in range(box.count())] == ["", "IF-2", "IF-3"]
    assert box.itemText(1) == "IF-2 28 V power redundant (PCDU - OBC-B)"
    assert props.if_redundant_also.isHidden()
    box.setCurrentIndex(box.findData("IF-2"))
    box.activated.emit(box.currentIndex())
    assert window.diagram.redundant_partners("IF-1") == ("IF-2",)
    assert _on_disk(folder).redundant_partners("IF-2") == ("IF-1",)
    # the partner shows it too (read both ways)
    window.canvas.select(["interface:IF-2"])
    assert props.if_redundant.currentData() == "IF-1"
    # a link in two pairs (a hand-made file) says the others under the field
    window.apply(lambda d: d.mark_redundant("IF-3", "IF-2"), "pair", ["interface:IF-2"])
    window.canvas.select(["interface:IF-2"])
    assert props.if_redundant.currentData() == "IF-1"
    assert not props.if_redundant_also.isHidden()
    assert props.if_redundant_also.text() == S.BLK_REDUNDANT_ALSO.format(ids="IF-3")
    # none: the link is in no pair any more, one undo step
    box = props.if_redundant
    box.setCurrentIndex(0)
    box.activated.emit(0)
    assert window.diagram.redundant_partners("IF-2") == ()
    assert window.undo_stack.undoText() == S.BLK_UNDO_UNPAIR.format(ids="IF-2")
    window.undo_stack.undo()
    assert window.diagram.redundant_partners("IF-2") == ("IF-1", "IF-3")


def test_add_copies_marks_the_copied_links_only_when_ticked(folder: Path, qtbot: object) -> None:
    window = _open(folder, qtbot)
    dialog = CopiesDialog(window.diagram, "PCDU", window)
    qtbot.addWidget(dialog)  # type: ignore[attr-defined]
    assert not dialog.redundant_tick.isHidden() and not dialog.redundant_tick.isChecked()
    assert dialog.redundant_tick.text() == S.BLK_COPIES_REDUNDANT
    assert not dialog.redundant()
    dialog.redundant_tick.setChecked(True)
    assert dialog.redundant()
    window.ask_copies = lambda _b: (["PCDU-R"], ["IF-1"], True)  # type: ignore[method-assign]
    assert window.add_copies("PCDU") == ["PCDU-R"]
    new = window.diagram.interface("IF-4")
    assert new is not None and new.ends == ("PCDU-R", "OBC-A") and new.redundant_with == "IF-1"
    assert _on_disk(folder).redundant_partners("IF-1") == ("IF-4",)
    # the two-value answer of before still works and marks nothing
    window.ask_copies = lambda _b: (["OBC-R"], ["IF-3"])  # type: ignore[method-assign]
    assert window.add_copies("OBC-A") == ["OBC-R"]
    assert window.diagram.interface("IF-5").redundant_with is None  # type: ignore[union-attr]


def test_highlight_redundant_pairs(folder: Path, qtbot: object) -> None:
    from hds.gui.block_highlight import REDUNDANT, Highlight, lit

    window = _open(folder, qtbot)
    act = window.actions_["highlight_redundant"]
    window.fill_highlight_menu()
    assert act in window.highlight_menu.actions()
    assert act.text() == S.BLK_ACTIONS["highlight_redundant"][0]
    # no pair yet: nothing stays but the frames
    assert lit(window.diagram, Highlight(REDUNDANT)).links == 0
    window.apply(lambda d: d.mark_redundant("IF-1", "IF-2"), "pair", [])
    act.trigger()
    assert window.highlight == Highlight(REDUNDANT)
    got = window.lit_items
    assert got is not None
    assert got.keys == {
        "interface:IF-1",
        "interface:IF-2",
        "block:PCDU",
        "block:OBC-A",
        "block:OBC-B",
    }
    assert window.highlight_text() == S.BLK_HL_STATE_LINKS.format(
        what=S.BLK_HL_REDUNDANT_SHORT, n=2, total=3
    )
    window.fill_highlight_menu()
    assert act.isChecked()
