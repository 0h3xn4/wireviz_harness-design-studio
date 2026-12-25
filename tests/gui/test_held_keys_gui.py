# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""No GUI test inherits a key that an earlier test left held down (R-BLD-54).

Qt keeps the modifiers of the last key event, and a QTest click of Shift+Tab ends with the
release of Shift, which still carries Shift: Qt counted Shift as held in the next test of the
same process. `QTableView.selectRow()` then selected no row, and
test_waiting_rows_can_be_deleted (tests/gui/test_wires_paste_and_fanout.py) failed on the xcb
CI job now and then, after a keyboard test such as test_harness_keys_gui.py. Every GUI test now
starts with `release_held_keys` (tests/gui/conftest.py)."""

from __future__ import annotations

from typing import Any

import pytest
from conftest import release_held_keys  # the conftest of tests/gui (its folder is on sys.path)
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QLineEdit

from hds.gui.commands import DocStore
from hds.gui.wires_table import WiresTable
from hds.yaml_writer import HarnessDoc

NO_KEY = Qt.KeyboardModifier.NoModifier
SHIFT = Qt.KeyboardModifier.ShiftModifier


def _shift_tab(qtbot: Any) -> None:
    """What a keyboard test before does: Shift+Tab in a widget of its own, closed at its end."""
    field = QLineEdit()
    qtbot.addWidget(field)
    field.show()
    QTest.keyClick(field, Qt.Key.Key_Backtab, SHIFT)
    field.close()


def _table(qtbot: Any) -> WiresTable:
    store = DocStore()

    def build(d: HarnessDoc) -> None:
        d.add_connector("J1", "1-10")
        d.add_connector("J2", "1-10")

    store.apply("Set up", build)
    table = WiresTable(store)
    qtbot.addWidget(table)
    table.resize(1000, 500)
    table.show()
    return table


def test_a_shift_click_leaves_shift_held_in_qt(qtbot: Any) -> None:
    """The cause: after the click Qt still counts Shift as held, and a row selected then is no
    row at all."""
    _shift_tab(qtbot)
    assert QGuiApplication.keyboardModifiers() == SHIFT
    table = _table(qtbot)
    assert not table.paste_text("J9:1\tJ2:1\n")  # a row that waits: no connector J9
    table.view.selectRow(0)
    assert table.view.selectionModel().selectedRows() == []
    release_held_keys()  # this test leaves no Shift to the next one either


def test_after_the_release_a_waiting_row_is_selected_and_deleted(qtbot: Any) -> None:
    _shift_tab(qtbot)
    release_held_keys()
    assert QGuiApplication.keyboardModifiers() == NO_KEY
    table = _table(qtbot)
    assert not table.paste_text("J9:1\tJ2:1\n")
    table.view.selectRow(0)
    assert [i.row() for i in table.view.selectionModel().selectedRows()] == [0]
    table.view.setFocus()
    QTest.keyClick(table.view, Qt.Key.Key_Delete)
    assert table.model.waiting == [] and table.model.rowCount() == 1


def test_the_release_without_a_held_key_changes_nothing() -> None:
    release_held_keys()
    assert QGuiApplication.keyboardModifiers() == NO_KEY


def test_every_gui_test_starts_with_no_held_key(request: pytest.FixtureRequest) -> None:
    assert "_no_held_keys" in request.fixturenames
    assert QGuiApplication.keyboardModifiers() == NO_KEY
