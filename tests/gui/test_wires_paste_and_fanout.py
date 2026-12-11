# SPDX-License-Identifier: GPL-3.0-only
"""The Wires table (paste, new line, cell edits, selection) and fan-out on the canvas."""

from __future__ import annotations

from typing import Any

import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication

from hds.gui.commands import DocStore
from hds.gui.harness_canvas import HarnessCanvas
from hds.gui.theme import current_theme
from hds.gui.wires_table import BAD, WiresTable
from hds.wires_io import COLUMNS
from hds.yaml_writer import HarnessDoc

HEADER = "\t".join(COLUMNS)


def connectors(store: DocStore, pins: str = "1-10") -> None:
    def build(d: HarnessDoc) -> None:
        d.add_connector("J1", pins)
        d.add_connector("J2", pins)
        d.add_splice("S1")

    store.apply("Set up", build)
    store.undo_stack.clear()


@pytest.fixture
def table(qtbot: Any, store: DocStore) -> WiresTable:
    connectors(store)
    t = WiresTable(store)
    qtbot.addWidget(t)
    t.resize(1000, 500)
    t.show()
    return t


def cell(t: WiresTable, row: int, column: str, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
    return t.model.data(t.model.index(row, COLUMNS.index(column)), role)


def set_cell(t: WiresTable, row: int, column: str, text: str) -> bool:
    return t.model.setData(t.model.index(row, COLUMNS.index(column)), text)


def ten_rows() -> str:
    lines = [HEADER]
    for n in range(1, 11):
        colour = "RD" if n % 2 else "BK"
        lines.append(f"J1:{n}\tJ2:{n}\t\tSIG_{n}\t{colour}\t0.5 mm2\t1.5\t\t")
    return "\n".join(lines) + "\n"


# ---- paste --------------------------------------------------------------------------------------
def test_paste_ten_rows_is_one_undo_step(table: WiresTable, store: DocStore) -> None:
    assert table.paste_text(ten_rows())
    wires = store.doc.wires()
    assert len(wires) == 10
    assert store.undo_stack.count() == 1
    assert table.model.rowCount() == 11  # 10 wires and the new line
    assert cell(table, 0, "From") == "J1:1" and cell(table, 0, "Signal") == "SIG_1"
    assert cell(table, 1, "Colour") == "BK"
    assert table.model.waiting == []
    store.undo_stack.undo()
    assert store.doc.wires() == [] and table.model.rowCount() == 1


def test_paste_without_header_uses_the_column_order(table: WiresTable, store: DocStore) -> None:
    assert table.paste_text("J1:1\tJ2:1\nJ1:2\tS1\n")
    assert [(w.from_pin, w.to_connector) for w in store.doc.wires()] == [
        ("1", "J2"),
        ("2", "S1"),
    ]


def test_bad_row_is_red_and_nothing_is_applied(table: WiresTable, store: DocStore) -> None:
    messages: list[str] = []
    store.message.connect(messages.append)
    text = f"{HEADER}\nJ1:1\tJ2:1\nJ9:1\tJ2:2\nJ1:3\tJ2:3\t\t\tXX\n"
    assert not table.paste_text(text)
    assert store.doc.wires() == [] and store.undo_stack.count() == 0
    model = table.model
    assert model.rowCount() == 4  # 3 waiting rows and the new line
    assert [model.kind(r) for r in range(4)] == ["waiting", "waiting", "waiting", "new"]
    red = current_theme().color(BAD)
    assert cell(table, 1, "From", Qt.ItemDataRole.BackgroundRole).color() == red
    assert "no connector J9" in cell(table, 1, "To", Qt.ItemDataRole.ToolTipRole)
    assert "colour" in cell(table, 2, "From", Qt.ItemDataRole.ToolTipRole)
    assert cell(table, 0, "From", Qt.ItemDataRole.BackgroundRole).color() != red
    assert cell(table, 0, "From", Qt.ItemDataRole.ToolTipRole) is None
    assert "2 rows with a problem" in messages[-1]

    # correct the cells: the rows are tried again and go in as one step
    assert set_cell(table, 1, "From", "J1:2")
    assert store.doc.wires() == []
    assert set_cell(table, 2, "Colour", "GN")
    assert len(store.doc.wires()) == 3 and store.undo_stack.count() == 1
    assert model.waiting == [] and model.problems == {}


def test_waiting_rows_can_be_deleted(qtbot: Any, table: WiresTable, store: DocStore) -> None:
    assert not table.paste_text("J9:1\tJ2:1\n")
    table.view.selectRow(0)
    table.view.setFocus()
    qtbot.keyClick(table.view, Qt.Key.Key_Delete)
    assert table.model.waiting == [] and table.model.rowCount() == 1


def test_paste_of_text_that_is_no_list(table: WiresTable, store: DocStore) -> None:
    messages: list[str] = []
    store.message.connect(messages.append)
    assert not table.paste_text("   \n")
    assert not table.paste_text("From\tTo\tColor\tWeird\nJ1:1\tJ2:1\t\t\n")
    assert "Unknown column" in messages[-1]
    assert store.undo_stack.count() == 0


def test_ctrl_v_pastes_the_clipboard(qtbot: Any, table: WiresTable, store: DocStore) -> None:
    QGuiApplication.clipboard().setText(ten_rows())
    table.view.setFocus()
    qtbot.keyClick(table.view, Qt.Key.Key_V, Qt.KeyboardModifier.ControlModifier)
    assert len(store.doc.wires()) == 10 and store.undo_stack.count() == 1
    table.view.selectRow(0)
    qtbot.keyClick(table.view, Qt.Key.Key_C, Qt.KeyboardModifier.ControlModifier)
    copied = QGuiApplication.clipboard().text().splitlines()
    assert copied[0] == HEADER.replace("Signal", "Wire label")  # as the tab shows it (AUD-22)
    assert copied[1].startswith("J1:1\tJ2:1\tW1\tSIG_1\tRD")


# ---- typing -------------------------------------------------------------------------------------
def test_new_line_adds_a_wire_when_from_and_to_are_given(
    table: WiresTable, store: DocStore
) -> None:
    assert cell(table, 0, "From") == "new wire: J1:1"  # a grey hint, not a value
    assert cell(table, 0, "From", Qt.ItemDataRole.EditRole) == ""
    assert set_cell(table, 0, "From", "J1:4")
    assert store.doc.wires() == []
    assert set_cell(table, 0, "To", "S1")
    w = store.doc.wires()
    assert [(x.from_connector, x.from_pin, x.to_connector, x.to_pin) for x in w] == [
        ("J1", "4", "S1", "1")
    ]
    assert store.undo_stack.count() == 1
    assert table.model.rowCount() == 2 and cell(table, 1, "To") == ""


def test_new_line_with_a_bad_end_is_red(table: WiresTable, store: DocStore) -> None:
    set_cell(table, 0, "From", "J1:99")
    set_cell(table, 0, "To", "J2:1")
    assert store.doc.wires() == []
    assert "no pin 99" in cell(table, 0, "From", Qt.ItemDataRole.ToolTipRole)
    set_cell(table, 0, "From", "J1:9")
    assert len(store.doc.wires()) == 1
    assert cell(table, 1, "From", Qt.ItemDataRole.ToolTipRole) is None


def test_cell_edits_change_the_wire(table: WiresTable, store: DocStore) -> None:
    store.apply("w", lambda d: d.add_wire(("J1", "1"), ("J2", "1")))
    n = store.undo_stack.count()
    assert set_cell(table, 0, "Colour", "rd")
    assert set_cell(table, 0, "Signal", "PWR")
    assert set_cell(table, 0, "Length", "2.5 m")
    assert set_cell(table, 0, "Gauge", "24 AWG")
    assert set_cell(table, 0, "Part", "WIRE-EXAMPLE")
    assert set_cell(table, 0, "To", "J2:7")
    f = store.doc.wire_fields("W1", 1)
    assert (f["colour"], f["signal"], f["length"], f["gauge"]) == ("RD", "PWR", 2.5, "24 AWG")
    assert f["part_id"] == "WIRE-EXAMPLE"
    assert store.doc.wires()[0].to_pin == "7"
    assert store.undo_stack.count() == n + 6
    assert cell(table, 0, "To") == "J2:7"


def test_cell_edit_errors_change_nothing(table: WiresTable, store: DocStore) -> None:
    messages: list[str] = []
    store.message.connect(messages.append)
    store.apply("w", lambda d: d.add_wire(("J1", "1"), ("J2", "1")))
    n = store.undo_stack.count()
    set_cell(table, 0, "Colour", "XX")
    set_cell(table, 0, "To", "J7:1")
    set_cell(table, 0, "From", "J2:1")
    assert store.undo_stack.count() == n
    assert "no connector J7" in messages[-2] and "same pin" in messages[-1]


def test_cable_cell_moves_the_wire(table: WiresTable, store: DocStore) -> None:
    store.apply("w", lambda d: d.add_wire(("J1", "1"), ("J2", "1"), colour="RD", gauge="0.5 mm2"))
    set_cell(table, 0, "Cable", "C1")
    w = store.doc.wires()[0]
    assert w.cable == "C1" and "W1" not in store.doc.cables
    assert store.doc.wire_fields("C1", 1)["colour"] == "RD"


# ---- selection ----------------------------------------------------------------------------------
def test_selection_is_shared_with_the_store(qtbot: Any, table: WiresTable, store: DocStore) -> None:
    assert table.paste_text(ten_rows())
    store.select(["wire:W3:1", "conn:J1"])
    rows = sorted(i.row() for i in table.view.selectionModel().selectedRows())
    assert rows == [2]
    rect = table.view.visualRect(table.model.index(5, 1))
    qtbot.mouseClick(table.view.viewport(), Qt.MouseButton.LeftButton, pos=rect.center())
    assert store.selection == ["wire:W6:1"]
    rect = table.view.visualRect(table.model.index(7, 1))
    qtbot.mouseClick(
        table.view.viewport(),
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.ControlModifier,
        rect.center(),
    )
    assert store.selection == ["wire:W6:1", "wire:W8:1"]
    store.undo_stack.undo()  # the wires are gone: so is the selection
    assert store.selection == []


# ---- fan-out on the canvas ----------------------------------------------------------------------
def _drag(qtbot: Any, view: HarnessCanvas, a: QPointF, b: QPointF) -> None:
    vp = view.viewport()

    def at(p: QPointF) -> QPoint:
        return view.mapFromScene(p)

    qtbot.mousePress(vp, Qt.MouseButton.LeftButton, pos=at(a))
    for i in range(1, 5):
        qtbot.mouseMove(vp, at(a + (b - a) * (i / 4)))
    qtbot.mouseRelease(vp, Qt.MouseButton.LeftButton, pos=at(b))
    QApplication.processEvents()


def test_fan_out_from_one_pin_to_three_pins(qtbot: Any, store: DocStore) -> None:
    connectors(store, "1-4")
    view = HarnessCanvas(store)
    table = WiresTable(store)
    qtbot.addWidget(view)
    qtbot.addWidget(table)
    view.resize(1100, 700)
    view.show()
    qtbot.waitExposed(view)
    view.fit()
    for pin in ("1", "2", "3"):
        src = view.pin_dot("J1", "1").scenePos()  # the dot has wires after the first drag
        _drag(qtbot, view, src, view.pin_dot("J2", pin, -1).scenePos())
    at_pin = store.doc.wires_at("J1", "1")
    assert sorted(w.to_pin for w in at_pin) == ["1", "2", "3"]
    assert len({w.cable for w in at_pin}) == 3
    assert store.undo_stack.count() == 3  # one step per wire
    assert table.model.rowCount() == 4
    assert [cell(table, r, "From") for r in range(3)] == ["J1:1"] * 3
    store.undo_stack.undo()
    assert len(store.doc.wires_at("J1", "1")) == 2
