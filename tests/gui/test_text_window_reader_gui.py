# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""A11Y4-09: the text of About (and of any `TextDialog`) is a read-only text field with the
focus and a caret, whose lines a screen reader reads with the arrows and again at will. As a
label in a scroll area it was heard once, when the window opened, and the arrows said nothing
(the credits and the disclaimer are about 1,900 characters)."""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QAccessible
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from hds.gui.dialogs import TextDialog, about_text
from hds.gui.main_window import MainWindow


def test_the_about_text_is_a_text_field_with_the_focus_and_a_caret(
    window: MainWindow, qtbot: Any
) -> None:
    about = window.show_about()
    QApplication.processEvents()
    assert isinstance(about, TextDialog)
    view = about.text
    # the focus widget of About itself: QApplication.focusWidget() is None while another test
    # process has the foreground on Windows (the parallel processes take it from one another)
    qtbot.waitUntil(lambda: about.focusWidget() is view, timeout=3000)
    assert view.accessibleName() == about.windowTitle()
    assert view.textInteractionFlags() & Qt.TextInteractionFlag.TextSelectableByKeyboard
    face = QAccessible.queryAccessibleInterface(view)
    assert face is not None and face.textInterface() is not None  # a label has none
    assert face.textInterface().characterCount() == len(view.toPlainText())
    QTest.keyClick(view, Qt.Key.Key_Down)
    QTest.keyClick(view, Qt.Key.Key_Down)
    assert view.textCursor().blockNumber() == 2  # the caret moves line by line
    QTest.keyClick(view, Qt.Key.Key_End, Qt.KeyboardModifier.ControlModifier)
    assert view.textCursor().atEnd()
    last = about_text().rstrip().splitlines()[-1]
    assert view.text().endswith(last)
    # on Windows the shown text breaks the last line into screen lines (W422-02)
    assert " ".join(view.toPlainText().split()).endswith(" ".join(last.split()))
    about.close()


def test_the_text_cannot_be_changed_and_fits_a_laptop(qtbot: Any) -> None:
    d = TextDialog("About hds", about_text())
    qtbot.addWidget(d)
    d.present()
    d.adjustSize()
    QApplication.processEvents()
    view = d.text
    assert view.isReadOnly()
    shown = view.toPlainText()
    QTest.keyClicks(view, "x")
    assert view.toPlainText() == shown
    assert view.text() == about_text()
    assert d.height() <= 900 and d.width() <= 1440
    assert not view.verticalScrollBar().isVisible()  # all of it shows at 100 %
    d.close()
