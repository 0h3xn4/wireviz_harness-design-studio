# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""R-BLD-31 to R-BLD-33: the set-up of the GUI tests keeps three causes of random failures on
Windows CI out of the tests: the start-up `dot -V` of a main window that fell into the first wait
of a test, a key press that went to a table because Qt did not (yet) have its window as the
active window, and the closed windows of earlier tests that a later wait deleted all at once.

R-BLD-54, R-BLD-56, R-BLD-57: and three that a test left to the next one in its process: a Shift
that Qt still counted as held (a row selected then was no row), the system clipboard owned by a
test process that answered no messages (another process waited for it in `QClipboard.clear()`),
and Qt objects in a reference cycle, freed by the cycle collector in any thread."""

from __future__ import annotations

import gc
import sys
import warnings
from typing import Any

import pytest
from conftest import (  # the conftest of tests/gui (its folder is on sys.path)
    delete_closed_widgets,
    leave_the_clipboard,
    make_active,
    release_held_keys,
)
from PySide6.QtCore import QObject, Qt, QTimer
from PySide6.QtGui import QGuiApplication, QKeySequence, QShortcut
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QLineEdit,
    QTableWidget,
    QVBoxLayout,
    QWidget,
)

from hds.gui import graphviz_check
from hds.gui.commands import DocStore
from hds.gui.main_window import MainWindow
from hds.gui.wires_table import WiresTable
from hds.yaml_writer import HarnessDoc

START_CHECK_MS = 300  # the delay of the check in the program (main_window.GRAPHVIZ_CHECK_MS)


# ---- R-BLD-31: the start-up check of Graphviz is answered in the set-up -------------------------
def test_the_graphviz_check_of_a_new_window_is_done_before_the_test_starts(
    window: MainWindow, qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked: list[float] = []
    monkeypatch.setattr(graphviz_check, "dot_available", lambda **_kw: asked.append(1) or True)
    # a wait of the test, for a timer due after the check of the program: no `dot` call in it
    later: list[bool] = []
    QTimer.singleShot(START_CHECK_MS + 200, lambda: later.append(True))
    qtbot.waitUntil(lambda: bool(later), timeout=5000)
    assert asked == []
    assert window.check_graphviz() and asked == [1]  # the check itself still runs when asked


# ---- R-BLD-32: a key press reaches the shortcut of the window it is meant for -------------------
class _Undoable(QDialog):
    """A window with a table and a Ctrl+Z shortcut of the window, as the device window has."""

    def __init__(self) -> None:
        super().__init__()
        self.undone = 0
        self.table = QTableWidget(2, 2, self)
        QVBoxLayout(self).addWidget(self.table)
        for sequence in QKeySequence.keyBindings(QKeySequence.StandardKey.Undo):
            QShortcut(sequence, self, self._undo)

    def _undo(self) -> None:
        self.undone += 1


def test_a_key_press_reaches_the_window_when_the_system_refuses_to_activate_it(
    qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    other = QDialog()  # the window of another test process has the foreground
    target = _Undoable()
    qtbot.addWidget(other)
    qtbot.addWidget(target)
    target.show()
    other.show()
    with warnings.catch_warnings():  # stands in for the system: the other window is active
        warnings.simplefilter("ignore", DeprecationWarning)
        QApplication.setActiveWindow(other)
    # the system says no to the activation (Windows: a process without the last input)
    monkeypatch.setattr(target, "activateWindow", lambda: None)
    target.activateWindow()
    assert QApplication.activeWindow() is not target
    QTest.keyClick(target.table, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
    assert target.undone == 0  # what failed on CI: the key went to the table
    make_active(qtbot, target.table, timeout_ms=200)
    assert QApplication.activeWindow() is target
    QTest.keyClick(target.table, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
    assert target.undone == 1


# ---- R-BLD-33: the windows of a test are deleted when it ends ----------------------------------
def test_a_closed_window_is_deleted_when_the_test_ends() -> None:
    gone: list[bool] = []
    widget = QWidget()
    widget.destroyed.connect(lambda: gone.append(True))
    widget.show()
    widget.close()
    widget.deleteLater()  # as the `window` fixture and `qtbot.addWidget` do at the end
    QApplication.processEvents()
    assert gone == []  # processEvents() deletes nothing: a later event loop would, all at once
    delete_closed_widgets()  # what each GUI test does when it ends
    assert gone == [True]


# ---- R-BLD-54: no test starts with a key held down -----------------------------------------------
NO_KEY = Qt.KeyboardModifier.NoModifier
SHIFT = Qt.KeyboardModifier.ShiftModifier


def _shift_tab(qtbot: Any) -> None:
    """What a keyboard test before did: Shift+Tab in a widget of its own, closed at its end."""
    field = QLineEdit()
    qtbot.addWidget(field)
    field.show()
    QTest.keyClick(field, Qt.Key.Key_Backtab, SHIFT)
    field.close()


def _wires(qtbot: Any) -> WiresTable:
    store = DocStore()

    def build(d: HarnessDoc) -> None:
        d.add_connector("J1", "1-10")
        d.add_connector("J2", "1-10")

    store.apply("Set up", build)
    table = WiresTable(store)
    qtbot.addWidget(table)
    table.resize(1000, 500)
    table.show()
    assert not table.paste_text("J9:1\tJ2:1\n")  # a row that waits: there is no connector J9
    return table


def test_a_shift_click_leaves_shift_held_and_a_row_selected_then_is_none(qtbot: Any) -> None:
    """The cause of test_waiting_rows_can_be_deleted failing on the xcb jobs: the click ends with
    the release of Shift, which carries Shift, and Qt counts it as held until the next key."""
    _shift_tab(qtbot)
    assert QGuiApplication.keyboardModifiers() == SHIFT
    table = _wires(qtbot)
    table.view.selectRow(0)
    assert table.view.selectionModel().selectedRows() == []
    release_held_keys()  # and this test leaves no Shift to the next one


def test_after_the_release_a_waiting_row_is_selected_and_deleted(qtbot: Any) -> None:
    _shift_tab(qtbot)
    release_held_keys()
    assert QGuiApplication.keyboardModifiers() == NO_KEY
    table = _wires(qtbot)
    table.view.selectRow(0)
    assert [i.row() for i in table.view.selectionModel().selectedRows()] == [0]
    table.view.setFocus()
    QTest.keyClick(table.view, Qt.Key.Key_Delete)
    assert table.model.waiting == [] and table.model.rowCount() == 1


def test_every_gui_test_starts_with_no_held_key(request: pytest.FixtureRequest) -> None:
    assert "_no_held_keys" in request.fixturenames
    assert QGuiApplication.keyboardModifiers() == NO_KEY
    release_held_keys()  # with no key held it changes nothing
    assert QGuiApplication.keyboardModifiers() == NO_KEY


# ---- R-BLD-56: a test leaves the system clipboard with no owner ----------------------------------
@pytest.mark.skipif(sys.platform != "win32", reason="the clipboard owner is a Windows notion")
def test_the_clipboard_has_no_owner_after_a_test_let_it_go() -> None:
    import ctypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.GetClipboardOwner.restype = ctypes.c_void_p
    clipboard = QGuiApplication.clipboard()  # this test holds the clipboard lock
    clipboard.setText("R-BLD-56")
    clipboard.clear()
    assert user32.GetClipboardOwner()  # the window of Qt that emptied it owns it
    leave_the_clipboard()  # what each test with the clipboard does before it lets the lock go
    assert not user32.GetClipboardOwner()
    assert clipboard.text() == ""


def test_leaving_the_clipboard_keeps_it_usable() -> None:
    clipboard = QGuiApplication.clipboard()
    clipboard.clear()
    leave_the_clipboard()
    clipboard.setText("R-BLD-56")
    assert clipboard.text() == "R-BLD-56"


# ---- R-BLD-57: no test starts with Qt objects left for the cycle collector ----------------------
def _live_qt_garbage() -> list[QObject]:
    """The Qt objects that only the cycle collector would free now, with their C++ part alive."""
    import shiboken6

    flags = gc.get_debug()
    gc.set_debug(gc.DEBUG_SAVEALL)
    try:
        gc.collect()
        found = [o for o in gc.garbage if isinstance(o, QObject) and shiboken6.isValid(o)]
    finally:
        gc.garbage.clear()
        gc.set_debug(flags)
    gc.collect()
    return found


def test_a_store_in_a_reference_cycle_is_garbage_for_the_cycle_collector() -> None:
    """What the `store` fixture left after 236 tests: a DocStore (and its undo stack) that only
    the cycle collector frees, in whatever thread it runs next."""
    store = DocStore()
    store.cycle = store  # type: ignore[attr-defined]
    del store
    assert any(isinstance(o, DocStore) for o in _live_qt_garbage())


def test_every_gui_test_starts_with_no_qt_object_left_for_the_cycle_collector() -> None:
    assert _live_qt_garbage() == []
