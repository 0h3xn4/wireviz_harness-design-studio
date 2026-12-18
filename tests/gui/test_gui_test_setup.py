# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""R-BLD-31 to R-BLD-33: the set-up of the GUI tests keeps three causes of random failures on
Windows CI out of the tests: the start-up `dot -V` of a main window that fell into the first wait
of a test, a key press that went to a table because Qt did not (yet) have its window as the
active window, and the closed windows of earlier tests that a later wait deleted all at once."""

from __future__ import annotations

import warnings
from typing import Any

import pytest
from conftest import delete_closed_widgets, make_active  # the conftest of tests/gui
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QTableWidget, QVBoxLayout, QWidget

from hds.gui import graphviz_check
from hds.gui.main_window import MainWindow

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
