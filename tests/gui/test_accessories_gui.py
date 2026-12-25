# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The accessories of the selected connector or cable in the Inspector (roadmap R6, REQ-ACC-01):
one table "Accessories" (type, subtype, quantity, unit, multiplier and the part fields of the
WireViz `additional_components`), each edit or paste one undo step, written as pure WireViz.
EXAMPLE data only."""

from __future__ import annotations

import pytest
import yaml
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox, QStyleOptionViewItem, QWidget

from hds.gui import strings as S
from hds.gui.commands import DocStore, cable_id, conn_id, pin_id, wire_id
from hds.gui.inspector import Inspector
from hds.gui.inspector_fields import ACCESSORY_COLUMNS
from hds.yaml_writer import ACCESSORY_COLUMN_KEYS, ACCESSORY_KEYS, QTY_MULTIPLIERS, HarnessDoc


def _harness(doc: HarnessDoc) -> None:
    doc.add_connector("J1", "1-4")
    doc.add_connector("J2", "1-4")
    doc.add_wire(("J1", "1"), ("J2", "1"), cable="C1", colour="WH")
    doc.add_wire(("J1", "2"), ("J2", "2"), cable="C1", colour="GN")


@pytest.fixture
def ins(store: DocStore) -> Inspector:
    inspector = Inspector(store)
    store.apply("set-up", _harness)
    return inspector


def _cell(ins: Inspector, row: int, key: str, text: str) -> bool:
    assert ins.accessories is not None
    model = ins.accessories.cells
    index = model.index(row, ACCESSORY_COLUMN_KEYS.index(key))
    return model.setData(index, text, Qt.ItemDataRole.EditRole)


def _rows(ins: Inspector) -> list[list[str]]:
    assert ins.accessories is not None
    return ins.accessories.cells.rows


def test_a_connector_and_a_cable_have_the_table(store: DocStore, ins: Inspector) -> None:
    for item in (conn_id("J1"), cable_id("C1")):
        store.select([item])
        assert ins.accessories is not None
        assert ins.accessories.objectName() == "inspector_accessories"
        assert ins.accessories.cells.headers == list(ACCESSORY_COLUMNS)
        assert _rows(ins) == [[""] * len(ACCESSORY_COLUMN_KEYS)]  # the empty row adds one
    for item in (pin_id("J1", "1"), wire_id("C1", 1)):
        store.select([item])
        assert ins.accessories is None
    store.select([])  # the harness
    assert ins.accessories is None


def test_each_edit_is_one_undo_step_and_pure_wireviz(store: DocStore, ins: Inspector) -> None:
    store.select([conn_id("J1")])
    count = store.undo_stack.count()
    assert _cell(ins, 0, "type", "Backshell")
    assert _cell(ins, 0, "mpn", "BS-EX-9")
    assert _cell(ins, 1, "type", "Contact")
    assert _cell(ins, 1, "qty_multiplier", "pincount")
    assert store.undo_stack.count() == count + 4
    assert store.undo_stack.undoText() == S.UNDO_SET_ACCESSORY.format(
        column=S.ACCESSORY_COLUMNS[ACCESSORY_KEYS.index("qty_multiplier")].lower(), name="J1"
    )
    assert _rows(ins)[0][:1] == ["Backshell"] and _rows(ins)[1][4] == "pincount"
    assert _rows(ins)[-1] == [""] * len(ACCESSORY_COLUMN_KEYS)
    data = yaml.safe_load(store.doc.to_yaml())
    assert data["connectors"]["J1"]["additional_components"] == [
        {"type": "Backshell", "mpn": "BS-EX-9"},
        {"type": "Contact", "qty_multiplier": "pincount"},
    ]
    store.doc.check()  # upstream WireViz reads it
    store.undo_stack.undo()
    assert "qty_multiplier" not in store.doc.accessories("connector", "J1")[1]
    assert _rows(ins)[1][4] == ""
    assert _cell(ins, 1, "type", "")  # an empty type removes the accessory
    assert [r[0] for r in _rows(ins)] == ["Backshell", ""]


def test_a_refused_value_says_why_and_changes_nothing(store: DocStore, ins: Inspector) -> None:
    store.select([cable_id("C1")])
    assert _cell(ins, 0, "type", "Sleeve")
    messages: list[str] = []
    store.message.connect(messages.append)
    count = store.undo_stack.count()
    assert not _cell(ins, 0, "qty", "two")
    assert not _cell(ins, 1, "mpn", "X")  # a new row starts with its type
    assert store.undo_stack.count() == count
    assert len(messages) == 2 and "quantity" in messages[0] and "type" in messages[1]
    assert _rows(ins)[0][2] == "" and _rows(ins)[1] == [""] * len(ACCESSORY_COLUMN_KEYS)


def test_the_multiplier_is_a_choice_of_the_words_of_its_kind(
    store: DocStore, ins: Inspector
) -> None:
    column = ACCESSORY_KEYS.index("qty_multiplier")
    for item, part in ((conn_id("J1"), "connector"), (cable_id("C1"), "cable")):
        store.select([item])
        table = ins.accessories
        assert table is not None
        tip = table.cells.headerData(column, Qt.Orientation.Horizontal, Qt.ItemDataRole.ToolTipRole)
        assert all(word in tip for word in QTY_MULTIPLIERS[part])
        delegate = table.itemDelegateForColumn(column)
        assert delegate is not None
        host = QWidget()  # the parent of the editor: it lives while the test reads it
        editor = delegate.createEditor(host, QStyleOptionViewItem(), table.cells.index(0, 0))
        assert isinstance(editor, QComboBox)
        words = [editor.itemText(i) for i in range(editor.count())]
        assert words == ["", *QTY_MULTIPLIERS[part]]


def test_a_paste_from_a_spreadsheet_is_one_undo_step(store: DocStore, ins: Inspector) -> None:
    store.select([cable_id("C1")])
    assert ins.accessories is not None
    ins.accessories.setCurrentIndex(ins.accessories.cells.index(0, 0))
    count = store.undo_stack.count()
    assert ins.accessories.paste_text("Sleeve\tbraided\t1\t\tlength\nLabel\t\t2\tpcs\n")
    assert store.undo_stack.count() == count + 1
    assert store.doc.accessories("cable", "C1") == [
        {"type": "Sleeve", "subtype": "braided", "qty": 1, "qty_multiplier": "length"},
        {"type": "Label", "qty": 2, "unit": "pcs"},
    ]
    assert len(_rows(ins)) == 3


def test_the_part_column_writes_the_sidecar_for_the_mass_budget(
    store: DocStore, ins: Inspector
) -> None:
    """R146: the last column Part is the sidecar part_id of the accessory (its mass counts in
    the budget); the .yml stays pure WireViz, and removing the row takes its part along."""
    store.select([cable_id("C1")])
    assert ins.accessories is not None
    column = ACCESSORY_COLUMN_KEYS.index("part_id")
    assert column == len(ACCESSORY_KEYS) and ACCESSORY_COLUMNS[column] == "Part"
    model = ins.accessories.cells
    tip = model.headerData(column, Qt.Orientation.Horizontal, Qt.ItemDataRole.ToolTipRole)
    assert tip == S.ACCESSORY_PART_TIP and "mass" in tip
    assert _cell(ins, 0, "type", "Sleeving")
    assert _cell(ins, 1, "type", "Tie")
    count = store.undo_stack.count()
    assert _cell(ins, 0, "part_id", "SLV-EX")
    assert _cell(ins, 1, "part_id", "TIE-EX")
    assert store.undo_stack.count() == count + 2
    assert store.undo_stack.undoText() == S.UNDO_SET_ACCESSORY.format(column="part", name="C1")
    assert [r[column] for r in _rows(ins)] == ["SLV-EX", "TIE-EX", ""]
    assert "part_id" not in store.doc.to_yaml()
    assert store.doc.meta.to_dict()["accessories"] == {
        "C1": {"1": {"part_id": "SLV-EX"}, "2": {"part_id": "TIE-EX"}}
    }
    assert _cell(ins, 0, "type", "")  # remove Sleeving: Tie and its part move up
    assert [r[column] for r in _rows(ins)] == ["TIE-EX", ""]
    store.undo_stack.undo()
    assert [r[column] for r in _rows(ins)] == ["SLV-EX", "TIE-EX", ""]
