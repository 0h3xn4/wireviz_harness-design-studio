# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Visual audit 6, batch W1: Help > User manual shows the whole text of every page (VIS6-01)
and the contents show the page names whole or in a tooltip (VIS6-14)."""

from __future__ import annotations

import time

import pytest
from PySide6.QtGui import QFont, QFontMetrics
from PySide6.QtWidgets import QApplication, QTreeWidgetItem

from hds import manual
from hds.gui.manual_window import PAGE_CHARS, ManualWindow


def _settle(seconds: float = 0.2) -> None:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QApplication.processEvents()


@pytest.fixture
def window(qtbot: object) -> ManualWindow:
    m = ManualWindow()
    qtbot.addWidget(m)  # type: ignore[attr-defined]
    m.resize(1000, 700)
    m.show()
    _settle()
    return m


def _empty_blocks(m: ManualWindow) -> list[str]:
    """The text blocks of the page that the layout gives no height: they are not drawn."""
    doc = m.page.document()
    layout = doc.documentLayout()
    empty = []
    block = doc.begin()
    while block.isValid():
        if block.text().strip() and layout.blockBoundingRect(block).height() == 0:
            empty.append(block.text()[:60])
        block = block.next()
    return empty


@pytest.mark.parametrize("chapter", [c.file for c in manual.CHAPTERS])
def test_every_text_block_of_every_page_is_laid_out(window: ManualWindow, chapter: str) -> None:
    """VIS6-01: 434 of 668 text blocks of Getting started had no height after the page was set
    (also the command line, sidecar, block diagram format and examples pages)."""
    assert window.show_topic(chapter)
    _settle()
    assert _empty_blocks(window) == []


def test_the_text_stays_laid_out_after_the_window_is_resized(window: ManualWindow) -> None:
    """A new width fits the pictures again: that changes formats too."""
    assert window.show_topic("GETTING_STARTED.md")
    _settle()
    window.resize(760, 600)
    _settle()
    assert _empty_blocks(window) == []


def _items(m: ManualWindow) -> list[QTreeWidgetItem]:
    tree = m.contents
    found: list[QTreeWidgetItem] = []
    stack = [tree.topLevelItem(i) for i in range(tree.topLevelItemCount())]
    while stack:
        item = stack.pop()
        found.append(item)
        stack.extend(item.child(i) for i in range(item.childCount()))
    return found


def test_every_page_name_of_the_contents_has_its_whole_name_as_tooltip(
    window: ManualWindow,
) -> None:
    """VIS6-14: "Part B: the command l…", "Rename a block, a co…" were cut with no tooltip."""
    items = _items(window)
    assert len(items) > len(manual.CHAPTERS)
    for item in items:
        assert item.toolTip(0) == item.text(0)
    window.search.setText("export")
    _settle()
    hits = _items(window)
    assert hits and all(item.toolTip(0) == item.text(0) for item in hits)


def test_the_contents_show_each_chapter_and_part_name_whole(window: ManualWindow) -> None:
    """VIS6-14: at the first size the chapters and their parts are not cut, while the page
    keeps room for PAGE_CHARS characters."""
    tree = window.contents
    contents, page = window.split.sizes()
    assert page >= PAGE_CHARS * window.page.fontMetrics().averageCharWidth()
    bold = QFont(tree.font())
    bold.setBold(True)
    room = tree.viewport().width()
    for i in range(tree.topLevelItemCount()):
        top = tree.topLevelItem(i)
        need = QFontMetrics(bold).horizontalAdvance(top.text(0)) + tree.indentation()
        assert need <= room, top.text(0)
        for j in range(top.childCount()):
            child = top.child(j).text(0)
            need = tree.fontMetrics().horizontalAdvance(child) + 2 * tree.indentation()
            assert need <= room, child
