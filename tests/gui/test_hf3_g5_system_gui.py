# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The System tab after the human factors audit HF3 (batch G5):

- HF3-07: a number field refuses "1,200" (1.2 or 1200?) instead of reading 1.2, takes a value
  with the unit of the field ("12.5 W"), and a refused text stays in the field, marked, so that
  the old value is not taken for the new one.
- HF3-08: Fields… asks whether a change of a field that other types have too acts on this type
  only or on all of them, and the question before writing names the values kept as typed.
- HF3-22: a change in the Types window that leaves the diagram as it is keeps the undo steps;
  one that rewrites the diagram says that they went.
- HF3-23: the port questions name the check that reports a harness left on a removed connector,
  the System tab Check lists it, and Undo and Redo say what they did in the status bar.

Each test fails on 6.28.0. All values are EXAMPLE data."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

from hds.blocks import FILE_NAME, load_blocks
from hds.gui import strings as S
from hds.gui.block_editor import BlockEditor
from hds.gui.block_fields import FieldsDialog, parse_value
from hds.gui.types_dialog import TypesDialog
from hds.vocabulary import FieldDef, load_types

FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"
TYPES = {
    "block_types": {
        "flight": {
            "fields": [
                {"name": "Part number"},
                {"name": "Power", "unit": "W", "kind": "number", "sum": True},
            ]
        },
        "egse": {"fields": [{"name": "Power", "unit": "W", "kind": "number", "sum": True}]},
    },
}
DIAGRAM = """\
format: 1
subsystems:
  Avionics: {x: 0, y: 0, width: 500, height: 200}
blocks:
  OBC: {type: flight, models: [FM], subsystem: Avionics, fields: {Power: 5},
    x: 30, y: 60, width: 150, height: 60}
  TRX: {type: flight, models: [FM], subsystem: Avionics, x: 300, y: 60, width: 150, height: 60}
  Bench supply: {type: egse, fields: {Power: 300}, x: 30, y: 300, width: 150, height: 60}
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


def _type(rows: object, name: str, text: str) -> None:
    edit = rows.edits[name]  # type: ignore[attr-defined]
    edit.setText(text)
    edit.editingFinished.emit()


def _fields(w: BlockEditor, qtbot: object) -> tuple[TypesDialog, FieldsDialog, list[list[str]]]:
    dialog = w.show_types()
    assert isinstance(dialog, TypesDialog)
    qtbot.addWidget(dialog)  # type: ignore[attr-defined]
    asked: list[list[str]] = []
    dialog.confirm = lambda lines: asked.append(lines) or True  # type: ignore[method-assign]
    dialog.select("flight")
    fields = dialog.show_fields()
    assert isinstance(fields, FieldsDialog)
    qtbot.addWidget(fields)  # type: ignore[attr-defined]
    return dialog, fields, asked


# ---- HF3-07 -----------------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("text", "says"),
    [
        ("1,200", "1,200: is it 1.2 or 1200? Type 1.2 or 1200"),
        ("-2,500", "is it -2.5 or -2500?"),
        ("1.200,5", "is it 1200.5 or 1.2005?"),
        ("6.5 kW", "give a number in W"),
    ],
)
def test_a_number_that_may_be_grouped_is_refused_with_its_two_readings(
    text: str, says: str
) -> None:
    with pytest.raises(ValueError, match=r".*") as got:
        parse_value(text, True, "W")
    assert says in str(got.value)


def test_a_decimal_comma_and_the_unit_of_the_field_are_taken() -> None:
    assert parse_value("12,5", True, "W") == 12.5
    assert parse_value("0,125", True) == 0.125  # no thousands group starts with 0
    assert parse_value("1,2345", True) == 1.2345
    assert parse_value("12.5 W", True, "W") == 12.5 and parse_value("3W", True, "W") == 3
    assert parse_value("1,200", False) == "1,200"  # a text field keeps what was typed


def test_a_refused_value_stays_in_the_field_marked_until_another_item(
    folder: Path, qtbot: object
) -> None:
    w = _window(folder, qtbot)
    _select(w, "block:OBC")
    rows = w.properties.block_fields
    _type(rows, "Power", "1,200")
    assert "is it 1.2 or 1200?" in w.last_message
    assert rows.edits["Power"].text() == "1,200"  # what was typed, not the old 5
    assert rows.edits["Power"].property("refused") is True
    assert "1.2 or 1200" in rows.edits["Power"].toolTip()
    saved = load_blocks(folder / FILE_NAME).block("OBC")
    assert saved is not None and ("Power", 5) in saved.fields  # nothing written
    _type(rows, "Part number", "OBC-1")  # another field: the refused text stays
    assert rows.edits["Power"].text() == "1,200"
    _type(rows, "Power", "1200")
    assert rows.edits["Power"].property("refused") is False
    assert ("Power", 1200) in load_blocks(folder / FILE_NAME).block("OBC").fields  # type: ignore[union-attr]
    _type(rows, "Power", "lots")
    _select(w, "block:TRX")
    _select(w, "block:OBC")  # another item shown: the value of the diagram again
    assert rows.edits["Power"].text() == "1200" and not rows.edits["Power"].property("refused")


# ---- HF3-08 -----------------------------------------------------------------------------------
def test_fields_asks_this_type_or_all_and_names_the_values(folder: Path, qtbot: object) -> None:
    w = _window(folder, qtbot)
    _dialog, fields, asked = _fields(w, qtbot)
    fields.table.selectRow(1)
    scopes: list[tuple[str, list[str]]] = []
    fields.ask_scope = lambda name, others: scopes.append((name, others)) or False  # type: ignore[method-assign]
    fields.ask_field = lambda old: FieldDef("Power", "kW", True, True)  # type: ignore[method-assign]
    assert fields.edit()
    assert scopes == [("Power", ["egse"])]
    assert (
        "Unit of Power (flight): W -> kW. 1 block holds a value, kept as typed: OBC 5"
        in (asked[-1])
    )
    assert any(
        line.startswith("Note: 1 other block types have a field Power") for line in asked[-1]
    )
    units = {t.key: f.unit for t in load_types(folder / "config").block_types for f in t.fields}
    assert units["egse"] == "W"
    # all types: the egse field changes too
    fields.table.selectRow(1)
    fields.ask_scope = lambda name, others: True  # type: ignore[method-assign]
    fields.ask_field = lambda old: FieldDef("Power", "mW", True, True)  # type: ignore[method-assign]
    assert fields.edit()
    assert (
        "Unit of Power (egse): W -> mW. 1 block holds a value, kept as typed: Bench supply 300"
        in (asked[-1])
    )
    units = {
        t.key: f.unit
        for t in load_types(folder / "config").block_types
        for f in t.fields
        if f.name == "Power"
    }
    assert units == {"flight": "mW", "egse": "mW"}
    # cancelled: nothing written
    fields.table.selectRow(1)
    fields.ask_scope = lambda name, others: None  # type: ignore[method-assign]
    fields.ask_text = lambda *_a: "Power draw"  # type: ignore[method-assign]
    before = len(asked)
    assert not fields.rename() and len(asked) == before
    fields.ask_scope = lambda name, others: True  # type: ignore[method-assign]
    assert fields.rename()
    d = load_blocks(folder / FILE_NAME)
    assert [k for b in d.blocks for k, _v in b.fields if k.startswith("Power")] == [
        "Power draw",
        "Power draw",
    ]


# ---- HF3-22 -----------------------------------------------------------------------------------
def test_a_types_change_that_keeps_the_diagram_keeps_the_undo_steps(
    folder: Path, qtbot: object
) -> None:
    w = _window(folder, qtbot)
    _select(w, "block:TRX")
    _type(w.properties.block_fields, "Power", "7")
    assert w.undo_stack.count() == 1
    _dialog, fields, _asked = _fields(w, qtbot)
    fields.ask_field = lambda _old: FieldDef("Supplier")  # type: ignore[method-assign]
    assert fields.add()  # a new field: the diagram is the same
    assert w.undo_stack.count() == 1 and w.actions_["undo"].isEnabled()
    assert "Supplier" in w.properties.block_fields.labels()
    w.undo()
    assert load_blocks(folder / FILE_NAME).block("TRX").fields == ()  # type: ignore[union-attr]
    assert w.last_message == S.UNDONE.format(what=S.BLK_UNDO_EDIT.format(name="TRX"))
    w.redo()
    assert w.last_message.startswith("Redone:")
    # a rename that rewrites the diagram: the steps go, and the status bar says so
    fields.table.selectRow(0)
    fields.ask_scope = lambda name, others: False  # type: ignore[method-assign]
    fields.ask_text = lambda *_a: "PN"  # type: ignore[method-assign]
    assert fields.rename()  # Part number: no value, the diagram stays: still kept
    assert w.undo_stack.count() == 1
    fields.table.selectRow(1)
    fields.ask_text = lambda *_a: "Power draw"  # type: ignore[method-assign]
    assert fields.rename()
    assert w.undo_stack.count() == 0 and w.last_message == S.BLK_UNDO_CLEARED_TYPES


# ---- HF3-23 -----------------------------------------------------------------------------------
def test_port_questions_name_the_harness_check_and_the_stale_check_records() -> None:
    assert "no check reports it" not in S.BLK_PORT_BUILT_TEXT
    assert "library drift" in S.BLK_PORT_BUILT_TEXT and "System tab Check" in S.BLK_PORT_BUILT_TEXT
    assert "no check reports it" not in S.CARRY_WHY_PORT
    assert "checked_by" in S.CARRY_WHY_PORT and "stale" in S.CARRY_WHY_PORT


def test_check_lists_a_harness_on_a_connector_the_device_lost(
    tmp_path: Path, qtbot: object
) -> None:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)
    w = BlockEditor(folder, lock_files=False)
    qtbot.addWidget(w)  # type: ignore[attr-defined]
    w.load()
    w.read_harnesses(force=True)
    w.canvas.ports = w.ports()
    assert "a connector that the device" not in w.check_text()
    built = [p for p in w.canvas.ports["PCDU"] if p.harnesses and p.device]
    port = built[0]
    w.ask_port_built = lambda _p, _t: True  # type: ignore[method-assign]
    w.ask_remove_device = lambda *_a: True  # type: ignore[method-assign]
    w.warn_files = lambda _t: None  # type: ignore[method-assign]
    assert w.remove_port("PCDU", port.connector)
    assert "Undo brings it back" in w.last_message or "Removed" in w.last_message
    harness = port.harnesses[0].removesuffix(".yml")
    text = w.check_text()
    assert f"plugs into PCDU {port.connector}, a connector that the device" in text
    assert harness in text and "library drift" in text
    w.undo()  # the status bar says what Undo did, not "Removed port … Undo brings it back"
    assert w.last_message.startswith("Undone: ") and port.connector in w.last_message
    assert "a connector that the device" not in w.check_text()
