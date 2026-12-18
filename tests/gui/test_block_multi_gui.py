# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Several blocks or links selected on the System tab (roadmap R69, `hds.gui.block_multi`).

The side panel shows the values the selected items share; a value that differs shows "several
values" and is never written unless the person types or chooses one; a change is made on each
item in one undo step and the status bar names each changed item and each one left as it is.
Each test fails on 6.31.0 (the panel only said how many items were selected). All values are
EXAMPLE data."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from hds.blocks import FILE_NAME, load_blocks
from hds.gui import strings as S
from hds.gui.block_editor import BlockEditor
from hds.gui.block_multi import SEVERAL, SeveralPage

TYPES = {
    "block_types": {
        "flight": {"fields": [{"name": "Power", "unit": "W", "kind": "number", "sum": True}]}
    },
    "interface_types": {"data": {"fields": [{"name": "Data rate", "kind": "number"}]}},
}
DIAGRAM = """\
format: 1
subsystems:
  Avionics: {x: 0, y: 0, width: 500, height: 200}
blocks:
  OBC: {type: flight, models: [FM], subsystem: Avionics, fields: {Power: 5},
    x: 30, y: 60, width: 150, height: 60}
  PCDU: {type: flight, models: [FM, EM], fields: {Power: 7}, notes: Main bus,
    x: 600, y: 60, width: 150, height: 60}
  CCS: {type: egse, x: 600, y: 300, width: 150, height: 60}
interfaces:
- {id: IF-1, from: OBC, to: PCDU, name: 28 V power, type: power, reqs: [REQ-PWR-010]}
- {id: IF-2, from: OBC, to: CCS, name: TM/TC, type: data, reqs: [REQ-PWR-010, REQ-TM-001]}
"""


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    out = tmp_path / "project"
    (out / "config").mkdir(parents=True)
    (out / FILE_NAME).write_text(DIAGRAM, encoding="utf-8")
    (out / "config" / "types.json").write_text(json.dumps(TYPES), encoding="utf-8")
    return out


def _window(folder: Path, qtbot: object) -> BlockEditor:
    window = BlockEditor(folder, lock_files=False)
    qtbot.addWidget(window)  # type: ignore[attr-defined]
    window.load()
    window.show()
    QApplication.processEvents()
    return window


def _page(editor: BlockEditor, keys: list[str]) -> SeveralPage:
    editor.canvas.select(keys)
    page = editor.properties.several_page
    assert editor.properties.pages.currentWidget() is page
    return page


def _visible(page: SeveralPage, widget: object) -> bool:
    return bool(page.form.isRowVisible(widget))  # type: ignore[arg-type]


BLOCKS = ["block:OBC", "block:PCDU", "block:CCS"]


def test_the_panel_shows_what_the_selected_blocks_share(folder: Path, qtbot: object) -> None:
    editor = _window(folder, qtbot)
    page = _page(editor, BLOCKS)
    assert page.counts.text() == S.MULTI_COUNTS.format(n=3, kinds="3 blocks")
    # the types differ: "(several values)" first and chosen; the subsystems differ too
    assert page.type.currentData() == SEVERAL
    assert page.type.currentText() == S.MULTI_SEVERAL_CHOICE
    assert page.subsystem.currentData() == SEVERAL
    # FM: each block that can have models has it (the EGSE has none); EM: only some
    assert page.models["FM"].checkState() == Qt.CheckState.Checked
    assert page.models["EM"].checkState() == Qt.CheckState.PartiallyChecked
    assert page.models["QM"].checkState() == Qt.CheckState.Unchecked
    assert page.reqs_now.text() == S.MULTI_REQS_NONE
    assert page.notes.text() == "" and page.notes.placeholderText() == S.MULTI_SEVERAL
    # the types differ, so their own fields are not shown
    assert page.fields.edits == {}
    for w in (page.type, page.models_box, page.subsystem, page.req_box):
        assert _visible(page, w)
    assert not _visible(page, page.mixed)
    # two flight units: the same type, models FM ticked for both, their Power differs
    page = _page(editor, ["block:OBC", "block:PCDU"])
    assert page.type.currentData() == "flight"
    assert page.models["FM"].checkState() == Qt.CheckState.Checked
    assert list(page.fields.edits) == ["Power"]
    assert page.fields.edits["Power"].text() == ""
    assert page.fields.edits["Power"].placeholderText() == S.MULTI_SEVERAL


def test_a_model_is_added_to_each_block_in_one_undo_step(folder: Path, qtbot: object) -> None:
    editor = _window(folder, qtbot)
    page = _page(editor, BLOCKS)
    steps = editor.undo_stack.count()
    page.models["EM"].click()  # a square: a click adds it to each block
    d = editor.diagram
    assert d.block("OBC").models == ("FM", "EM")  # type: ignore[union-attr]
    assert d.block("PCDU").models == ("FM", "EM")  # type: ignore[union-attr]
    assert d.block("CCS").models == ()  # type: ignore[union-attr]  # an EGSE has no models
    assert editor.undo_stack.count() == steps + 1
    assert editor.last_message == (
        "Model EM added on 1 block: OBC. Left as they are (their type has no models): CCS."
    )
    assert page.models["EM"].checkState() == Qt.CheckState.Checked
    # the file has it at once
    assert load_blocks(folder / FILE_NAME).block("OBC").models == ("FM", "EM")  # type: ignore[union-attr]
    # a click on a ticked model takes it away from each block
    page = editor.properties.several_page
    assert page.models["FM"].checkState() == Qt.CheckState.Checked
    page.models["FM"].click()
    assert editor.diagram.block("PCDU").models == ("EM",)  # type: ignore[union-attr]
    assert "Model FM taken away on 2 blocks: OBC, PCDU." == editor.last_message
    # one Ctrl+Z takes one change back on all blocks
    editor.undo_stack.undo()
    assert editor.diagram.block("PCDU").models == ("FM", "EM")  # type: ignore[union-attr]
    assert editor.diagram.block("OBC").models == ("FM", "EM")  # type: ignore[union-attr]
    editor.undo_stack.undo()
    assert editor.diagram.block("OBC").models == ("FM",)  # type: ignore[union-attr]
    assert editor.canvas.selected == BLOCKS


def test_several_values_are_never_written_unless_typed(folder: Path, qtbot: object) -> None:
    """HF: one block had another value on purpose; leaving the field keeps it."""
    editor = _window(folder, qtbot)
    page = _page(editor, ["block:OBC", "block:PCDU"])
    steps = editor.undo_stack.count()
    page.notes.editingFinished.emit()  # left without typing
    page.fields.edits["Power"].editingFinished.emit()
    page.type.activated.emit(0)  # "(several values)" chosen again
    assert editor.undo_stack.count() == steps
    assert editor.diagram.block("PCDU").notes == "Main bus"  # type: ignore[union-attr]
    assert dict(editor.diagram.block("OBC").fields) == {"Power": 5}  # type: ignore[union-attr]
    # typed: each block gets the value, in one undo step
    edit = page.fields.edits["Power"]
    edit.setText("6.5")
    edit.setModified(True)
    edit.editingFinished.emit()
    d = editor.diagram
    assert dict(d.block("OBC").fields) == {"Power": 6.5}  # type: ignore[union-attr]
    assert dict(d.block("PCDU").fields) == {"Power": 6.5}  # type: ignore[union-attr]
    assert editor.last_message == "Power [W] set on 2 blocks: OBC, PCDU."
    page = editor.properties.several_page
    assert page.fields.edits["Power"].text() == "6.5"
    page.notes.setText("Bus units")
    page.notes.setModified(True)
    page.notes.editingFinished.emit()
    assert editor.diagram.block("OBC").notes == "Bus units"  # type: ignore[union-attr]
    assert editor.diagram.block("PCDU").notes == "Bus units"  # type: ignore[union-attr]
    assert editor.undo_stack.count() == steps + 2
    # a refused number changes nothing and says why
    edit = page.fields.edits["Power"]
    edit.setText("much")
    edit.setModified(True)
    edit.editingFinished.emit()
    assert editor.undo_stack.count() == steps + 2
    assert "Power" in editor.last_message


def test_type_and_subsystem_are_chosen_for_all(folder: Path, qtbot: object) -> None:
    editor = _window(folder, qtbot)
    page = _page(editor, ["block:PCDU", "block:CCS"])
    page.subsystem.activated.emit(page.subsystem.findData("Avionics"))
    d = editor.diagram
    assert d.block("PCDU").subsystem == "Avionics"  # type: ignore[union-attr]
    assert d.block("CCS").subsystem == "Avionics"  # type: ignore[union-attr]
    assert editor.last_message == "Moved into Avionics on 2 blocks: PCDU, CCS."
    page = editor.properties.several_page
    index = page.type.findData("egse")
    page.type.activated.emit(index)
    d = editor.diagram
    assert d.block("PCDU").type == "egse"  # type: ignore[union-attr]
    assert d.block("PCDU").models == ()  # type: ignore[union-attr]  # an EGSE has no models
    assert editor.last_message.endswith("on 1 block: PCDU.")
    # links: the type of each link
    page = _page(editor, ["interface:IF-1", "interface:IF-2"])
    assert page.type.currentData() == SEVERAL
    assert not _visible(page, page.models_box) and not _visible(page, page.subsystem)
    page.type.activated.emit(page.type.findData("data"))
    assert editor.diagram.interface("IF-1").type == "data"  # type: ignore[union-attr]
    page = editor.properties.several_page
    assert list(page.fields.edits) == ["Data rate"]  # now one type: its fields


def test_blocks_and_links_share_requirement_ids_and_notes(folder: Path, qtbot: object) -> None:
    editor = _window(folder, qtbot)
    page = _page(editor, ["block:OBC", "interface:IF-1", "interface:IF-2"])
    assert page.counts.text() == S.MULTI_COUNTS.format(n=3, kinds="1 block, 2 links")
    assert _visible(page, page.mixed)
    assert not _visible(page, page.type) and not _visible(page, page.models_box)
    assert _visible(page, page.req_box) and _visible(page, page.reqs_now)
    assert page.reqs_now.text() == "Some: REQ-PWR-010, REQ-TM-001"
    steps = editor.undo_stack.count()
    page.req_id.setText("REQ-SYS-001")
    page.req_add.click()
    d = editor.diagram
    assert d.block("OBC").reqs == ("REQ-SYS-001",)  # type: ignore[union-attr]
    assert d.interface("IF-2").reqs == ("REQ-PWR-010", "REQ-TM-001", "REQ-SYS-001")  # type: ignore[union-attr]
    assert editor.last_message == ("Requirement ID REQ-SYS-001 added on 3 items: OBC, IF-1, IF-2.")
    page = editor.properties.several_page
    assert page.req_id.text() == ""
    assert page.reqs_now.text().startswith("All: REQ-SYS-001")
    page.req_id.setText("REQ-PWR-010")
    page.req_remove.click()
    d = editor.diagram
    assert d.interface("IF-1").reqs == ("REQ-SYS-001",)  # type: ignore[union-attr]
    assert d.interface("IF-2").reqs == ("REQ-TM-001", "REQ-SYS-001")  # type: ignore[union-attr]
    assert editor.last_message == "Requirement ID REQ-PWR-010 taken away on 2 links: IF-1, IF-2."
    assert editor.undo_stack.count() == steps + 2
    # nothing to change, an empty field and a refused list say so
    page = editor.properties.several_page
    page.req_id.setText("REQ-PWR-010")
    page.req_remove.click()
    assert editor.last_message == S.MULTI_NOTHING
    page.req_id.setText("")
    page.req_add.click()
    assert editor.last_message == S.MULTI_REQ_EMPTY
    page.req_id.setText("A, A")
    page.req_add.click()
    assert "in the list twice" in editor.last_message
    assert editor.undo_stack.count() == steps + 2


def test_with_a_subsystem_only_the_notes_are_shown(folder: Path, qtbot: object) -> None:
    editor = _window(folder, qtbot)
    page = _page(editor, ["subsystem:Avionics", "block:OBC"])
    for w in (page.type, page.models_box, page.subsystem, page.req_box, page.reqs_now):
        assert not _visible(page, w)
    page.notes.setText("Checked 2026")
    page.notes.setModified(True)
    page.notes.editingFinished.emit()
    assert editor.diagram.subsystem("Avionics").notes == "Checked 2026"  # type: ignore[union-attr]
    assert editor.diagram.block("OBC").notes == "Checked 2026"  # type: ignore[union-attr]
    assert editor.last_message == "Notes set on 2 items: Avionics, OBC."
