# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""R-PERF-80 (LAG2-03): Enter in the Name field of the Inspector. A connector rename builds the
panel once (it was built twice: once for the change, once for the new selection), and the pin
table of a big connector sizes its columns from its widest texts only, to the same widths as Qt.
EXAMPLE data only."""

from __future__ import annotations

import random

import pytest
from PySide6.QtWidgets import QLineEdit

from hds.gui.cell_table import MANY_ROWS, CellModel, CellTable
from hds.gui.commands import DocStore, conn_id
from hds.gui.inspector import Inspector
from hds.yaml_writer import HarnessDoc


def _two_connectors(doc: HarnessDoc) -> None:
    doc.add_connector("J1", "1-3")
    doc.add_connector("J2", "1-3")
    doc.add_wire(("J1", "1"), ("J2", "1"))


def _enter(inspector: Inspector, key: str, text: str) -> None:
    editor = inspector.editors[key]
    assert isinstance(editor, QLineEdit)
    editor.setText(text)
    editor.setModified(True)
    editor.editingFinished.emit()


@pytest.mark.parametrize("selected", [False, True])
def test_a_connector_rename_builds_the_inspector_once(
    store: DocStore, monkeypatch: pytest.MonkeyPatch, selected: bool
) -> None:
    ins = Inspector(store)
    store.apply("set-up", _two_connectors)
    store.select([conn_id("J1")])
    built: list[list[str]] = []
    real = Inspector._read_selection  # once for each build of the panel

    def counted(self: Inspector) -> object:
        built.append(list(self.store.selection))
        return real(self)

    monkeypatch.setattr(Inspector, "_read_selection", counted)
    if selected:  # the new name is the selection already: the panel is built for it
        store._selection = [conn_id("P7")]
    _enter(ins, "id", "P7")
    assert set(store.doc.connectors) == {"P7", "J2"}
    assert built == [[conn_id("P7")]]
    assert ins.title.text().endswith("P7")
    editor = ins.editors["id"]
    assert isinstance(editor, QLineEdit) and editor.text() == "P7"


def test_an_edit_of_another_field_shows_the_new_value(store: DocStore) -> None:
    ins = Inspector(store)
    store.apply("set-up", _two_connectors)
    store.select([conn_id("J1")])
    _enter(ins, "type", "EXAMPLE plug")
    assert store.doc.connectors["J1"]["type"] == "EXAMPLE plug"
    editor = ins.editors["type"]
    assert isinstance(editor, QLineEdit) and editor.text() == "EXAMPLE plug"
    _enter(ins, "id", "P7")  # a rename after it: the panel of P7, with its type
    editor = ins.editors["type"]
    assert isinstance(editor, QLineEdit) and editor.text() == "EXAMPLE plug"
    assert not ins._renaming


@pytest.mark.parametrize("shown", [False, True])
@pytest.mark.parametrize("count", [MANY_ROWS - 1, MANY_ROWS, 600, 1300, 2500])
def test_the_columns_of_a_big_table_are_as_wide_as_qt_makes_them(
    qtbot: object, count: int, shown: bool
) -> None:
    """Qt measures all rows of a hidden table, and up to 1,000 rows around the rows in view of a
    shown one: the widths are Qt's in both, also scrolled to the middle."""
    pick = random.Random(count)
    model = CellModel(["Pin", "Pin label", "Function", "Notes"])
    rows = [
        [
            str(n + 1),
            "".join(pick.choice("AbcWIil_9 ") for _ in range(pick.randrange(0, 24))),
            pick.choice(["", "PWR", "CAN_H", "MMMMMMMM", "iiiiiiiiiiiiii"]),
            "",
        ]
        for n in range(count)
    ]
    rows[-1][2] = "W" * 40  # the widest, past the first 1,000 rows
    model.set_rows(rows, hints={(3, 3): "to fill in (EXAMPLE)"})
    table = CellTable(model, "Pins (EXAMPLE)")
    qtbot.addWidget(table)  # type: ignore[attr-defined]
    if shown:
        table.resize(500, 300)
        table.show()
        qtbot.waitExposed(table)  # type: ignore[attr-defined]

    def same() -> None:
        for column in range(model.columnCount()):
            expected = super(CellTable, table).sizeHintForColumn(column)
            assert table.sizeHintForColumn(column) == expected, (count, column)

    same()
    table.scrollTo(model.index(count // 2, 0))
    same()
    model.set_rows([*rows[:-1], [*rows[-1][:1], "W" * 60, "", ""]])
    same()
