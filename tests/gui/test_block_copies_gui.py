# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Add copies… of the block diagram editor (roadmap R38, 5.3 REQ-EDIT-03): the window asks for
the number of copies and the two name patterns, shows the names it will add and lists the links
of the block, each with a tick, before anything is added; a name that cannot be used is said
under the names and Add stays off. The copies and their links are one undo step, written at
once, selected, and the status bar names them. The names are EXAMPLE data."""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QDialogButtonBox

from hds.block_edit import placed
from hds.blocks import FILE_NAME, Diagram, load_blocks
from hds.gui import strings as S
from hds.gui.block_dialogs import CopiesDialog
from hds.gui.block_editor import BlockEditor
from hds.gui.main_window import MainWindow

SMALL = """\
format: 1
title: Copies (EXAMPLE)
subsystems:
  Avionics: {x: 0, y: 0, width: 400, height: 200}
blocks:
  OBC: {type: flight, models: [FM, EM], subsystem: Avionics, x: 30, y: 60, width: 150, height: 60}
  PCDU: {type: flight, models: [FM], x: 600, y: 60, width: 150, height: 60}
  SCOE: {type: egse, x: 600, y: 300, width: 150, height: 60}
interfaces:
- {id: IF-1, from: OBC, to: PCDU, name: 28 V power, type: power}
- {id: IF-2, from: SCOE, to: OBC, name: TM/TC, type: data}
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
    QApplication.processEvents()
    return window


def _on_disk(folder: Path) -> Diagram:
    return placed(load_blocks(folder / FILE_NAME))


def _add_button(dialog: CopiesDialog) -> object:
    return dialog.buttons.button(QDialogButtonBox.StandardButton.Ok)


def test_the_window_shows_the_names_and_the_links_before_it_adds_anything(
    folder: Path, qtbot: object
) -> None:
    window = _open(folder, qtbot)
    dialog = CopiesDialog(window.diagram, "OBC", window)
    qtbot.addWidget(dialog)  # type: ignore[attr-defined]
    # one copy by default, named after 5.3 (ID-R); the patterns are fields, not a fixed list
    assert dialog.count.value() == 1 and dialog.count.maximum() == 9
    assert dialog.first.text() == "{name}-R" and dialog.following.text() == "{name}-{n}"
    assert not dialog.following.isEnabled()  # only one copy: the next pattern is not used
    assert dialog.names() == ["OBC-R"] and "OBC-R" in dialog.preview.text()
    dialog.count.setValue(3)
    assert dialog.following.isEnabled()
    assert dialog.names() == ["OBC-R", "OBC-3", "OBC-4"]
    assert "OBC-R, OBC-3, OBC-4" in dialog.preview.text()
    # each link of the block with a tick, all ticked; what stays with the block is said
    assert [t.text() for t in dialog.ticks.values()] == [
        "IF-1 28 V power (power) to PCDU",
        "IF-2 TM/TC (data) from SCOE",
    ]
    assert all(t.checkState() == Qt.CheckState.Checked for t in dialog.ticks.values())
    dialog.ticks["IF-1"].setCheckState(Qt.CheckState.Unchecked)
    assert dialog.links() == ["IF-2"]
    assert dialog.note.text() == S.BLK_COPIES_NOT_COPIED
    # a name that cannot be used: said under the names, Add is off until it is put right
    dialog.following.setText("{name}-B")
    assert not _add_button(dialog).isEnabled()  # type: ignore[attr-defined]
    assert "OBC-B is given twice" in dialog.problem.text() and not dialog.problem.isHidden()
    dialog.following.setText("{name} {unit}")
    assert not _add_button(dialog).isEnabled()  # type: ignore[attr-defined]
    dialog.following.setText("Wheel {n}")
    assert _add_button(dialog).isEnabled()  # type: ignore[attr-defined]
    assert dialog.names() == ["OBC-R", "Wheel 3", "Wheel 4"] and dialog.problem.isHidden()
    # a block without links says so instead of an empty list
    lone = CopiesDialog(window.diagram.remove("IF-1").remove("IF-2"), "OBC", window)
    qtbot.addWidget(lone)  # type: ignore[attr-defined]
    assert not lone.ticks and lone.links() == []


def test_add_copies_is_one_undo_step_written_at_once_and_selected(
    folder: Path, qtbot: object
) -> None:
    window = _open(folder, qtbot)
    asked: list[str] = []

    def answer(block: str) -> tuple[list[str], list[str]]:
        asked.append(block)
        return ["OBC-R", "OBC-3"], ["IF-1", "IF-2"]

    window.ask_copies = answer  # type: ignore[method-assign]
    # the action needs exactly one block selected
    window.canvas.select(["block:PCDU", "block:OBC"])
    assert not window.actions_["copies"].isEnabled()
    window.canvas.select(["interface:IF-1"])
    assert not window.actions_["copies"].isEnabled()
    window.canvas.select(["block:OBC"])
    assert window.actions_["copies"].isEnabled()
    # in the menu of a block (right click) and in Add of the Diagram menu
    assert window.actions_["copies"] in window.canvas.item_actions
    assert window.actions_["copies"] in window.add_menu.actions()
    assert window.add_copies() == ["OBC-R", "OBC-3"] and asked == ["OBC"]
    d = window.diagram
    for name in ("OBC-R", "OBC-3"):
        block = d.block(name)
        assert block is not None and block.models == ("FM", "EM")
        assert block.subsystem == "Avionics"
    assert [d.interface(i).ends for i in ("IF-3", "IF-4", "IF-5", "IF-6")] == [  # type: ignore[union-attr]
        ("OBC-R", "PCDU"),
        ("SCOE", "OBC-R"),
        ("OBC-3", "PCDU"),
        ("SCOE", "OBC-3"),
    ]
    assert window.canvas.selected == ["block:OBC-R", "block:OBC-3"]
    assert window.last_message == S.BLK_COPIES_ADDED.format(names="OBC-R, OBC-3", n=4, block="OBC")
    assert "Ctrl+Z" in window.last_message
    assert not window.is_modified() and _on_disk(folder) == window.diagram
    assert window.undo_stack.undoText() == S.BLK_UNDO_COPIES.format(
        block="OBC", names="OBC-R, OBC-3"
    )
    window.undo_stack.undo()
    assert window.diagram.block("OBC-R") is None and len(window.diagram.interfaces) == 2
    assert _on_disk(folder) == window.diagram
    # Cancel adds nothing
    window.ask_copies = lambda _b: None  # type: ignore[method-assign]
    before = window.diagram
    assert window.add_copies("OBC") == [] and window.diagram == before


def test_a_read_only_diagram_adds_no_copy(folder: Path, qtbot: object) -> None:
    first = _open(folder, qtbot, lock=True)
    second = _open(folder, qtbot, lock=True)
    assert second.read_only
    second.ask_copies = lambda _b: (["OBC-R"], [])  # type: ignore[method-assign]
    assert second.add_copies("OBC") == []
    assert _on_disk(folder).block("OBC-R") is None
    second.close_editor()
    first.close_editor()


def test_ctrl_z_of_the_main_window_takes_the_copies_away(folder: Path, qtbot: object) -> None:
    main = MainWindow()
    qtbot.addWidget(main)  # type: ignore[attr-defined]
    editor = main.show_block_diagram(folder)
    assert editor is not None
    editor.ask_copies = lambda _b: (["PCDU-R"], ["IF-1"])  # type: ignore[method-assign]
    assert editor.add_copies("PCDU") == ["PCDU-R"]
    main.undo()
    assert editor.diagram.block("PCDU-R") is None and _on_disk(folder).block("PCDU-R") is None
