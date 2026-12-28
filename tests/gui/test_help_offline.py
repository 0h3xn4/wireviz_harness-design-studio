# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""REQ-OFFLINE-04: the help of the Workbench loads nothing remote. About is plain text in the
program. The user manual (F1, roadmap R75) draws its Markdown pages with no HTML, reads pictures
from the package only, and never opens a link: a web address is copied to the clipboard."""

from __future__ import annotations

import re

from PySide6.QtCore import QUrl
from PySide6.QtGui import QGuiApplication, QImage, QKeySequence, QTextDocument
from PySide6.QtWidgets import QLabel, QPlainTextEdit, QTextBrowser, QTextEdit

from hds import manual
from hds.gui.dialogs import TextDialog, about_text
from hds.gui.main_window import MainWindow
from hds.gui.manual_window import ManualWindow, Page

REMOTE = re.compile(
    r"(https?|ftp|file|wss?)://|www\.|<\s*(img|a|link|script|iframe)\b|src\s*=", re.I
)
IMAGE = QTextDocument.ResourceType.ImageResource.value


def test_the_about_text_names_nothing_remote(window: MainWindow) -> None:
    assert not REMOTE.search(about_text()), REMOTE.search(about_text())
    about = window.show_about()
    assert isinstance(about, TextDialog)
    assert isinstance(about.text, QPlainTextEdit)  # plain text: Qt reads no HTML in it
    assert about.text.isReadOnly() and not about.text.document().toHtml().count("<a ")
    assert not REMOTE.search(about.text.text()), about.text.text()
    assert not about.findChildren(QTextBrowser) and not about.findChildren(QTextEdit)
    for label in about.findChildren(QLabel):
        assert not REMOTE.search(label.text()), label.text()


def test_f1_opens_the_user_manual(window: MainWindow) -> None:
    keys = {
        a.shortcut().toString(): a.text()
        for a in window.findChildren(type(window.menuBar().actions()[0]))
        if not a.shortcut().isEmpty()
    }
    f1 = QKeySequence(QKeySequence.StandardKey.HelpContents).toString()
    assert keys.get(f1) == "User manual"
    window.actions_["help"].trigger()
    assert isinstance(window.dialogs["help"], ManualWindow)


def test_the_manual_never_opens_a_link(window: MainWindow) -> None:
    """A click on a web address copies it and says so; the page is no text browser, so Qt has
    no link to open (W422-01: a read-only text field)."""
    m = window.show_manual()
    assert not isinstance(m.page, QTextBrowser)
    QGuiApplication.clipboard().setText("")
    m.follow(QUrl("https://github.com/wireviz/WireViz"))
    assert QGuiApplication.clipboard().text() == "https://github.com/wireviz/WireViz"
    assert "Copied https://github.com/wireviz/WireViz" in m.status.text()
    assert "opens no web page" in m.status.text()
    shown = m.current
    m.follow(QUrl("../README.md"))  # a file of the source that is not a page
    assert m.current == shown and "not a page of this manual" in m.status.text()


def test_a_page_reads_no_html_and_no_remote_picture(qtbot: object) -> None:
    page = Page(manual.HELP_DIR)
    qtbot.addWidget(page)  # type: ignore[attr-defined]
    page.set_markdown(
        'Text <b>bold</b> <img src="https://example.org/x.png">\n\n'
        "![remote](https://example.org/y.png)\n\n![local](images/home-screen.png)\n"
    )
    text = page.toPlainText()
    assert "<b>bold</b>" in text and "<img" in text  # raw HTML shows as text
    assert page.loadResource(IMAGE, QUrl("https://example.org/y.png")) is None
    assert page.loadResource(IMAGE, QUrl("file:///etc/images/x.png")) is None
    assert page.loadResource(IMAGE, QUrl("/etc/images/x.png")) is None
    assert page.loadResource(IMAGE, QUrl("../secret.png")) is None
    local = page.loadResource(IMAGE, QUrl("images/home-screen.png"))
    assert isinstance(local, QImage) and not local.isNull()
    assert len(page._pictures) == 1  # only the picture of the package is drawn
