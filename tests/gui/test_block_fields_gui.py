# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Your own fields of blocks and links on the System tab (roadmap R48, `hds.gui.block_fields`).

The side panel of a block or a link shows one row per own field of its type; a typed value is
saved at once and is one undo step; a number field refuses a text and says why; a value of a
field that its type does not list shows marked and is taken out by clearing it. The side panel
of a subsystem and of the diagram shows the sums. **Fields…** of the Types window adds, changes,
renames and removes the fields of a type, and a rename or removal reaches the diagram. Find
finds a value. Each test fails on 6.27.0 (no fields). All values are EXAMPLE data."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

from hds.blocks import FILE_NAME, load_blocks
from hds.gui import strings as S
from hds.gui.block_editor import BlockEditor
from hds.gui.block_fields import FieldsDialog, parse_value
from hds.gui.lookup import find_in_diagram
from hds.gui.types_dialog import TypesDialog
from hds.vocabulary import FieldDef, load_types

TYPES = {
    "block_types": {
        "flight": {
            "fields": [
                {"name": "Part number"},
                {"name": "Power", "unit": "W", "kind": "number", "sum": True},
            ]
        }
    },
    "interface_types": {
        "data": {"fields": [{"name": "Data rate", "unit": "Mbit/s", "kind": "number"}]}
    },
}
DIAGRAM = """\
format: 1
subsystems:
  Avionics: {x: 0, y: 0, width: 500, height: 200}
blocks:
  OBC: {type: flight, models: [FM], subsystem: Avionics, fields: {Power: 5, Colour: red},
    x: 30, y: 60, width: 150, height: 60}
  TRX: {type: flight, models: [FM], subsystem: Avionics, x: 300, y: 60, width: 150, height: 60}
interfaces:
- {id: IF-1, from: OBC, to: TRX, name: TM/TC, type: data}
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


def _select(w: BlockEditor, key: str) -> None:
    w.canvas.select([key])
    QApplication.processEvents()


def _type(w: BlockEditor, rows: object, name: str, text: str) -> None:
    edit = rows.edits[name]  # type: ignore[attr-defined]
    edit.setText(text)
    edit.editingFinished.emit()
    QApplication.processEvents()


def test_the_side_panel_shows_the_fields_of_the_type(folder: Path, qtbot: object) -> None:
    w = _window(folder, qtbot)
    _select(w, "block:OBC")
    rows = w.properties.block_fields
    assert rows.labels() == ["Part number", "Power [W]", S.FIELD_UNKNOWN.format(name="Colour")]
    assert [e.text() for e in rows.edits.values()] == ["", "5", "red"]
    assert rows.edits["Power"].placeholderText() == S.FIELD_NUMBER_PLACEHOLDER
    _select(w, "interface:IF-1")
    assert w.properties.if_fields.labels() == ["Data rate [Mbit/s]"]
    _select(w, "subsystem:Avionics")
    assert w.properties.sub_sums.text() == "Power at least 5 W"
    _select(w, "block:TRX")  # the same fields: the rows stay, the values change
    assert w.properties.block_fields.labels() == ["Part number", "Power [W]"]


def test_a_typed_value_is_saved_at_once_and_undone_in_one_step(folder: Path, qtbot: object) -> None:
    w = _window(folder, qtbot)
    _select(w, "block:TRX")
    _type(w, w.properties.block_fields, "Power", "12,5")
    _type(w, w.properties.block_fields, "Part number", "0042")
    saved = load_blocks(folder / FILE_NAME).block("TRX")
    assert saved is not None and saved.fields == (("Power", 12.5), ("Part number", "0042"))
    _select(w, "subsystem:Avionics")
    assert w.properties.sub_sums.text() == "Power 17.5 W"
    _select(w, "interface:IF-1")
    _type(w, w.properties.if_fields, "Data rate", "2")
    assert load_blocks(folder / FILE_NAME).interface("IF-1").fields == (("Data rate", 2),)  # type: ignore[union-attr]
    w.undo_stack.undo()
    assert load_blocks(folder / FILE_NAME).interface("IF-1").fields == ()  # type: ignore[union-attr]


def test_a_number_field_refuses_a_text_and_a_cleared_value_goes(
    folder: Path, qtbot: object
) -> None:
    w = _window(folder, qtbot)
    _select(w, "block:OBC")
    _type(w, w.properties.block_fields, "Power", "lots")
    assert "give a number" in w.last_message
    # the typed text stays, marked (HF3-07); the diagram keeps its value
    assert w.properties.block_fields.edits["Power"].text() == "lots"
    assert w.properties.block_fields.edits["Power"].property("refused") is True
    assert load_blocks(folder / FILE_NAME).block("OBC").fields[0] == ("Power", 5)  # type: ignore[union-attr]
    _type(w, w.properties.block_fields, "Colour", "")  # the unknown field goes
    assert load_blocks(folder / FILE_NAME).block("OBC").fields == (("Power", 5),)  # type: ignore[union-attr]
    assert w.properties.block_fields.labels() == ["Part number", "Power [W]"]
    assert parse_value(" 3 ", True) == 3 and parse_value("", True) is None
    with pytest.raises(ValueError):
        parse_value("1e999", True)


def test_the_types_window_edits_the_fields_of_a_type(folder: Path, qtbot: object) -> None:
    w = _window(folder, qtbot)
    dialog = w.show_types()
    assert isinstance(dialog, TypesDialog)
    qtbot.addWidget(dialog)  # type: ignore[attr-defined]
    asked: list[list[str]] = []
    dialog.confirm = lambda lines: asked.append(lines) or True  # type: ignore[method-assign]
    dialog.select("flight")
    fields = dialog.show_fields()
    assert isinstance(fields, FieldsDialog)
    qtbot.addWidget(fields)  # type: ignore[attr-defined]
    assert fields.table.rowCount() == 2 and fields.table.item(1, 1).text() == "W"
    # add
    fields.ask_field = lambda _old: FieldDef("Supplier")  # type: ignore[method-assign]
    assert fields.add()
    assert [f.name for f in load_types(folder / "config").block_fields("flight")][-1] == "Supplier"
    _select(w, "block:TRX")
    assert "Supplier" in w.properties.block_fields.labels()  # the side panel follows
    # rename: the value of OBC follows
    fields.table.selectRow(1)
    fields.ask_text = lambda *_a: "Power draw"  # type: ignore[method-assign]
    assert fields.rename()
    assert f"{FILE_NAME}: 1 value of Power renamed" in asked[-1]
    assert load_blocks(folder / FILE_NAME).block("OBC").fields[0] == ("Power draw", 5)  # type: ignore[union-attr]
    assert w.diagram.block("OBC").fields[0] == ("Power draw", 5)  # type: ignore[union-attr]
    # remove: asks about the values first
    fields.table.selectRow(1)
    fields.ask_drop = lambda _n, _used: False  # type: ignore[method-assign]
    assert not fields.remove()
    fields.ask_drop = lambda _n, _used: True  # type: ignore[method-assign]
    assert fields.remove()
    assert load_blocks(folder / FILE_NAME).block("OBC").fields == (("Colour", "red"),)  # type: ignore[union-attr]
    # Fields… is only for block and interface types
    dialog.section.setCurrentIndex(dialog.section.findData("models"))
    assert not dialog.fields_button.isEnabled() and dialog.show_fields() is None


def test_the_field_form_offers_a_sum_for_a_number_field(folder: Path, qtbot: object) -> None:
    from hds.gui.block_fields import FieldForm

    form = FieldForm(None)
    qtbot.addWidget(form)  # type: ignore[attr-defined]
    form.name.setText("Mass")
    form.unit.setText("kg")
    form.number.setChecked(True)
    form.sum.setChecked(True)
    assert form.field() == FieldDef("Mass", "kg", True, True)
    form.number.setChecked(False)  # a text field is never added up
    assert not form.sum.isEnabled() and form.field() == FieldDef("Mass", "kg")
    assert form.sum.text() == S.FIELD_IS_SUM
    links = FieldForm(None, links=True)  # an interface type: added up over the links (R60)
    qtbot.addWidget(links)  # type: ignore[attr-defined]
    assert not links.sum.isHidden() and links.sum.text() == S.FIELD_IS_LINK_SUM


def test_find_finds_a_field_value(folder: Path, qtbot: object) -> None:
    w = _window(folder, qtbot)
    found = find_in_diagram(w.diagram, "red")
    assert [f.item for f in found] == ["block:OBC"] and "Colour red" in found[0].text
