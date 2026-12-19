# SPDX-License-Identifier: GPL-3.0-only
"""UX audit, area Wires (UX-WIRES-01..11): the Wires tab keyboard flow, Connect pins, Find, the
Pin table window and the Pin matrix."""

from __future__ import annotations

from typing import Any

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLineEdit, QWidget

from hds.gui.commands import DocStore, cable_id, conn_id, pin_id, wire_id
from hds.gui.edit_dialogs import ConnectDialog, ConnectPinsDialog, FindDialog
from hds.gui.pin_matrix_tab import PinMatrixTab
from hds.gui.pin_table import PinTableDialog
from hds.gui.wires_table import WiresTable
from hds.wires_io import COLUMNS
from hds.yaml_writer import HarnessDoc

TAB = Qt.Key.Key_Tab
ENTER = Qt.Key.Key_Return


def _setup(store: DocStore) -> None:
    def build(d: HarnessDoc) -> None:
        d.add_connector("J1", "1-10")
        d.add_connector("J2", "1-10")

    store.apply("Set up", build)
    store.undo_stack.clear()


@pytest.fixture
def table(qtbot: Any, store: DocStore) -> WiresTable:
    _setup(store)
    t = WiresTable(store)
    qtbot.addWidget(t)
    t.resize(1000, 500)
    t.show()
    t.activateWindow()
    t.view.setFocus()
    QApplication.processEvents()
    return t


def _type(qtbot: Any, t: WiresTable, row: int, column: str, text: str, key: Qt.Key) -> None:
    """Type `text` over the cell (the first key opens the editor), then press `key`."""
    index = t.model.index(row, COLUMNS.index(column))
    if t.view.state() == t.view.State.EditingState and t.view.currentIndex() == index:
        editor = _editor(t)  # Tab opened this cell already
        editor.selectAll()
        qtbot.keyClicks(editor, text)
    else:
        t.view.setCurrentIndex(index)
        qtbot.keyClick(t.view, text[0])
        editor = _editor(t)
        qtbot.keyClicks(editor, text[1:])
    qtbot.keyClick(editor, key)
    QApplication.processEvents()


def _editor(t: WiresTable) -> QLineEdit:
    """The open editor of the current cell (found without the focus of the window, which a
    window manager may give late)."""
    editor = t.view.indexWidget(t.view.currentIndex())
    assert isinstance(editor, QLineEdit)
    return editor


def _focus(t: WiresTable) -> object:
    """The widget with the focus in the window of `t` (also while the window is not active)."""
    return t.window().focusWidget()


def _cursor(t: WiresTable) -> tuple[int, int]:
    index = t.view.currentIndex()
    return index.row(), index.column()


# ---- UX-WIRES-01, -10: the new line ------------------------------------------------------------
@pytest.mark.parametrize("key", [TAB, ENTER])
def test_after_a_typed_wire_the_cursor_is_on_the_new_line_in_from(
    qtbot: Any, table: WiresTable, store: DocStore, key: Qt.Key
) -> None:
    messages: list[str] = []
    store.message.connect(messages.append)
    new = table.model.rowCount() - 1
    _type(qtbot, table, new, "From", "J1:1", TAB)
    _type(qtbot, table, new, "To", "J2:1", key)
    assert len(store.wires()) == 1
    assert _cursor(table) == (table.model.rowCount() - 1, 0)  # the new line, From
    assert _focus(table) is table.view
    assert messages[-1] == "Added wire W1:1: J1:1 - J2:1."
    # the next wire is typed at once, with no click
    _type(qtbot, table, _cursor(table)[0], "From", "J1:2", TAB)
    _type(qtbot, table, table.model.rowCount() - 1, "To", "J2:2", ENTER)
    assert len(store.wires()) == 2


# ---- UX-WIRES-06: a typed pair that has a wire already ------------------------------------------
def test_a_typed_pair_that_has_a_wire_names_and_selects_that_wire(
    qtbot: Any, table: WiresTable, store: DocStore
) -> None:
    messages: list[str] = []
    store.message.connect(messages.append)
    for _ in range(2):
        new = table.model.rowCount() - 1
        _type(qtbot, table, new, "From", "J1:3", TAB)
        _type(qtbot, table, new, "To", "J2:3", ENTER)
    assert len(store.wires()) == 1  # the row is that wire (as in a paste), not a second one
    assert messages[-1].startswith("J1:3 - J2:3 has the wire W1:1 already: nothing changed.")
    assert store.selection == [wire_id("W1", 1)]
    assert _cursor(table) == (table.model.rowCount() - 1, 0)


# ---- UX-WIRES-02: correcting a red row keeps the cursor -----------------------------------------
def test_correcting_one_of_two_red_rows_keeps_the_cursor(
    qtbot: Any, table: WiresTable, store: DocStore
) -> None:
    table.paste_text("From\tTo\nJ1:1\tJ2:1\nJ1:99\tJ2:2\nJ1:98\tJ2:3\n")
    assert table.waiting_rows() == 3
    _type(qtbot, table, 1, "From", "J1:2", ENTER)
    assert table.waiting_rows() == 3  # one red row is left
    assert _cursor(table) == (1, 0)
    assert _focus(table) is table.view
    _type(qtbot, table, 2, "From", "J1:3", ENTER)
    assert table.waiting_rows() == 0 and len(store.wires()) == 3
    assert _cursor(table) == (table.model.rowCount() - 1, 0)  # all went in: the new line
    assert _focus(table) is table.view


def test_a_corrected_red_row_keeps_the_focus_in_an_inactive_window(
    qtbot: Any, table: WiresTable, store: DocStore
) -> None:
    """The flaky run of the test above, made certain: under xcb the window manager may activate
    the window late, and Qt then gave the focus to the filter box after Enter (the editor did not
    `hasFocus()`). Another window is active here on purpose; the keys still stay in the table."""
    other = QWidget()
    qtbot.addWidget(other)
    other.show()
    other.activateWindow()
    QApplication.processEvents()
    table.paste_text("From\tTo\nJ1:1\tJ2:1\nJ1:99\tJ2:2\nJ1:98\tJ2:3\n")
    _type(qtbot, table, 1, "From", "J1:2", ENTER)
    assert table.waiting_rows() == 3
    assert _cursor(table) == (1, 0)
    assert _focus(table) is table.view
    table.view.setCurrentIndex(table.model.index(2, COLUMNS.index("From")))
    qtbot.keyClick(table.view, "J")
    qtbot.keyClick(_editor(table), Qt.Key.Key_Escape)  # Esc too: back to the table
    QApplication.processEvents()
    assert _focus(table) is table.view
    _type(qtbot, table, 2, "From", "J1:3", ENTER)
    assert table.waiting_rows() == 0 and len(store.wires()) == 3
    assert _focus(table) is table.view


# ---- UX-WIRES-03: a refused text is offered again ----------------------------------------------
def test_a_refused_edit_opens_the_cell_again_with_the_typed_text(
    qtbot: Any, table: WiresTable, store: DocStore
) -> None:
    table.paste_text("From\tTo\nJ1:1\tJ2:1\n")
    _type(qtbot, table, 0, "From", "J1:99", ENTER)
    assert store.wires()[0].from_pin == "1"  # refused
    editor = _editor(table)
    assert editor.text() == "J1:99"
    assert _cursor(table) == (0, 0)
    editor.setText("J1:9")
    qtbot.keyClick(editor, ENTER)
    QApplication.processEvents()  # the delegate commits on Enter in a queued call
    assert store.wires()[0].from_pin == "9"


# ---- UX-WIRES-04: a selected cable selects its rows ----------------------------------------------
def test_a_selected_cable_selects_all_its_rows(table: WiresTable, store: DocStore) -> None:
    table.paste_text("From\tTo\tCable\nJ1:1\tJ2:1\tC1\nJ1:2\tJ2:2\tC2\nJ1:3\tJ2:3\tC1\n")
    store.select([cable_id("C1")])
    rows = sorted(i.row() for i in table.view.selectionModel().selectedRows())
    assert rows == [r for r, (cable, _) in enumerate(table.model.ids) if cable == "C1"]
    assert len(rows) == 2


# ---- UX-WIRES-05, -06, -09: Connect pins ------------------------------------------------------
def test_enter_in_connect_pins_adds_and_the_focus_goes_back_to_from_pins(
    qtbot: Any, store: DocStore
) -> None:
    _setup(store)
    store.select([conn_id("J1"), conn_id("J2")])
    d = ConnectPinsDialog(store)
    qtbot.addWidget(d)
    d.present()
    QApplication.processEvents()
    assert d.focusWidget() is d.from_pins
    d.from_pins.setText("1-4")
    d.to_pins.setText("10-7")
    qtbot.keyClick(d.to_pins, ENTER)
    assert len(store.wires()) == 4
    assert d.focusWidget() is d.from_pins
    messages: list[str] = []
    store.message.connect(messages.append)
    d.from_pins.setText("1")
    d.to_pins.setText("10")
    assert d.outcome.text() == "1 wire to add."
    qtbot.keyClick(d.from_pins, ENTER)
    assert len(store.wires()) == 5
    assert messages[-1] == (
        "Added 1 wire between J1 and J2. Parallel to a wire that was there: J1:1 - J2:10."
    )


def test_connect_by_signal_names_says_one_wire(qtbot: Any, store: DocStore) -> None:
    def build(d: HarnessDoc) -> None:
        d.add_connector("J1", "1-2")
        d.add_connector("J2", "1-2")
        d.set_signal("J1", "1", "CLK")
        d.set_signal("J2", "1", "CLK")

    store.apply("Set up", build)
    d = ConnectDialog(store, "J1", "J2")
    qtbot.addWidget(d)
    assert d.outcome.text() == "1 wire to add."


# ---- UX-WIRES-07: Find steps through the matches -------------------------------------------------
def test_enter_in_find_shows_the_next_match(qtbot: Any, store: DocStore) -> None:
    _setup(store)
    d = FindDialog(store)
    qtbot.addWidget(d)
    shown: list[list[str]] = []
    d.show_items.connect(shown.append)
    d.present()
    d.text.setText("J1:")
    assert d.results.count() == 10
    qtbot.keyClick(d.text, ENTER)
    qtbot.keyClick(d.text, ENTER)
    assert shown == [[pin_id("J1", 1)], [pin_id("J1", 2)]]
    qtbot.keyClick(d.text, ENTER, Qt.KeyboardModifier.ShiftModifier)
    assert shown[-1] == [pin_id("J1", 1)]
    qtbot.keyClick(d.text, Qt.Key.Key_Up)  # wraps to the last one, not shown yet
    assert d.results.currentRow() == 9 and len(shown) == 3
    qtbot.keyClick(d.text, Qt.Key.Key_Down)
    assert d.results.currentRow() == 0


# ---- UX-WIRES-08: undo in the Pin table window ---------------------------------------------------
def test_ctrl_z_in_the_pin_table_window_undoes_the_document(qtbot: Any, store: DocStore) -> None:
    _setup(store)
    d = PinTableDialog(store, "J1")
    qtbot.addWidget(d)
    d.present()
    d.activateWindow()
    d.table.setFocus()
    QApplication.processEvents()
    assert d.edit_cell(0, 1, "VBAT")
    assert store.doc.signals("J1").get("1") == "VBAT"
    # the keys of the platform (Ctrl+Y redoes on Windows, Ctrl+Shift+Z under X11)
    undo = QKeySequence.keyBindings(QKeySequence.StandardKey.Undo)[0]
    redo = QKeySequence.keyBindings(QKeySequence.StandardKey.Redo)[0]
    keys = {sc.key().toString(): sc for sc in d.findChildren(QShortcut)}
    assert undo.toString() in keys and redo.toString() in keys
    if d.isActiveWindow():  # the keys reach a window shortcut of the active window only
        QTest.keySequence(d.table, undo)
    else:  # an X server without a window manager may give the window no focus
        keys[undo.toString()].activated.emit()
    assert store.doc.signals("J1").get("1") is None
    if d.isActiveWindow():
        QTest.keySequence(d.table, redo)
    else:
        keys[redo.toString()].activated.emit()
    assert store.doc.signals("J1").get("1") == "VBAT"
    # a key without a modifier: under X11 the modifiers of the last key stay for the next test
    QTest.keyClick(d.table, Qt.Key.Key_Escape)


# ---- UX-WIRES-11: Pin matrix rows without a wire -------------------------------------------------
def test_a_pin_matrix_row_without_a_wire_selects_its_pin(qtbot: Any, store: DocStore) -> None:
    _setup(store)
    store.apply("wire", lambda d: d.add_wire(("J1", "1"), ("J2", "1")))
    tab = PinMatrixTab(store)
    qtbot.addWidget(tab)
    tab.show()
    tab.refresh()
    shown: list[list[str]] = []
    tab.show_items.connect(shown.append)
    rows = tab.model.matrix.rows
    free = next(r for r, x in enumerate(rows) if x.kind == "pin" and x.wire is None)
    heading = next(r for r, x in enumerate(rows) if x.kind == "heading")
    wired = next(r for r, x in enumerate(rows) if x.wire is not None)
    assert tab.activate(free) and tab.activate(heading) and tab.activate(wired)
    assert shown[0][0].startswith("pin:J1:")
    assert shown[1] == [conn_id(rows[heading].connector)]
    assert shown[2] == [wire_id("W1", 1)]
