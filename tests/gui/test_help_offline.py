# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""REQ-OFFLINE-04: the Getting started (F1) and About texts of the Workbench load nothing remote.
They are plain text in the program: no URL, no HTML, no image, no link that Qt could open."""

from __future__ import annotations

import re

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QLabel, QTextBrowser, QTextEdit

from hds.gui.dialogs import GETTING_STARTED, TextDialog, about_text
from hds.gui.main_window import MainWindow

REMOTE = re.compile(
    r"(https?|ftp|file|wss?)://|www\.|<\s*(img|a|link|script|iframe)\b|src\s*=", re.I
)


def test_the_help_texts_name_nothing_remote() -> None:
    for text in (GETTING_STARTED, about_text()):
        assert not REMOTE.search(text), REMOTE.search(text)


def test_the_text_dialogs_show_plain_text_without_links(window: MainWindow) -> None:
    help_dialog = window.show_getting_started()
    about = window.show_about()
    for dialog in (help_dialog, about):
        assert isinstance(dialog, TextDialog)
        assert dialog.text.textFormat() == Qt.TextFormat.PlainText  # Qt reads no HTML in it
        assert not dialog.text.openExternalLinks()
        assert not dialog.findChildren(QTextBrowser) and not dialog.findChildren(QTextEdit)
        for label in dialog.findChildren(QLabel):
            assert not REMOTE.search(label.text()), label.text()
    assert help_dialog.text.text() == GETTING_STARTED


def test_f1_opens_the_getting_started_text(window: MainWindow) -> None:
    keys = {
        a.shortcut().toString(): a.text()
        for a in window.findChildren(type(window.menuBar().actions()[0]))
        if not a.shortcut().isEmpty()
    }
    assert keys.get(QKeySequence(QKeySequence.StandardKey.HelpContents).toString()) == (
        "Getting started"
    )
