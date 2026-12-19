# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Help > User manual (F1, roadmap R75): one window with a search box, the contents and the page;
F1 opens the part about the tab or window the person is in; links inside the manual go there and
Back goes back; the pictures fit the page."""

from __future__ import annotations

import importlib
import inspect
import pkgutil
import time
from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QKeySequence, QShortcut, QTextCursor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

import hds.gui
from hds import manual
from hds.gui.main_window import MainWindow
from hds.gui.manual_window import (
    TAB_TOPICS,
    WINDOW_TOPICS,
    HelpKey,
    ManualWindow,
    window_topic,
)

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs"


def _settle(seconds: float = 0.3) -> None:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QApplication.processEvents()


def _top_heading(m: ManualWindow) -> str:
    """The text of the heading nearest above the top of the page in view."""
    cursor = m.page.cursorForPosition(m.page.viewport().rect().topLeft())
    block = cursor.block()
    while block.isValid() and block.blockFormat().headingLevel() == 0:
        block = block.previous()
    return block.text()


def test_every_f1_topic_is_a_section_of_the_manual() -> None:
    anchors = {
        c.file: manual.anchors(c.file, (DOCS / c.file).read_text(encoding="utf-8"))
        for c in manual.CHAPTERS
    }
    for name, (file, anchor) in {**TAB_TOPICS, **WINDOW_TOPICS}.items():
        assert file in anchors, name
        assert not anchor or anchor in anchors[file], (name, anchor)


def test_every_window_of_the_f1_table_is_a_class_of_the_workbench() -> None:
    classes: set[str] = set()
    for info in pkgutil.iter_modules(hds.gui.__path__, "hds.gui."):
        module = importlib.import_module(info.name)
        classes |= {
            n for n, c in inspect.getmembers(module, inspect.isclass) if c.__module__ == info.name
        }
    missing = sorted(set(WINDOW_TOPICS) - classes)
    assert not missing, missing


def test_f1_on_each_tab_opens_its_part(window: MainWindow, tmp_path: Path) -> None:
    assert window.help_topic() == TAB_TOPICS["start"]  # the start card
    window.tabs.setCurrentWidget(window.system)
    assert window.help_topic() == TAB_TOPICS["system_empty"]  # no project yet: plan it
    window.create_project_diagram(tmp_path)
    assert window.help_topic() == TAB_TOPICS["system"]
    for page, key in (
        (window.wires, "wires"),
        (window.pin_matrix, "pin_matrix"),
        (window.preview, "preview"),
    ):
        window.tabs.setCurrentWidget(page)
        assert window.help_topic() == TAB_TOPICS[key]
    window.tabs.setCurrentWidget(window.harness_page)
    dialog = window.add_connector()
    dialog.pins.setText("1-3")
    assert dialog.submit() == "J1"  # a harness on the canvas: Part A
    assert window.help_topic() == TAB_TOPICS["harness"]
    m = window.show_manual()
    assert m.current == TAB_TOPICS["harness"]


def test_the_manual_opens_at_the_section_and_is_one_window(window: MainWindow) -> None:
    m = window.show_manual(("GETTING_STARTED.md", "add-a-connector-from-the-library"))
    m.resize(1000, 700)
    _settle()
    assert m.isVisible() and not m.isModal()
    assert _top_heading(m) == "Add a connector from the library"
    item = m.contents.currentItem()
    assert item is not None and item.text(0) == "Add a connector from the library"
    again = window.show_manual(("CLI.md", ""))
    assert again is m and m.current == ("CLI.md", "")
    _settle()
    assert _top_heading(m) == "Command line reference"


def test_links_go_inside_the_manual_and_back_comes_back(window: MainWindow) -> None:
    m = window.show_manual(("QUICK_START.md", ""))
    assert not m.back_button.isEnabled()
    m.page.anchorClicked.emit(QUrl("GETTING_STARTED.md#part-a-the-workbench"))
    assert m.current == ("GETTING_STARTED.md", "part-a-the-workbench")
    m.page.anchorClicked.emit(QUrl("#export"))
    assert m.current == ("GETTING_STARTED.md", "export")
    assert m.back_button.isEnabled()
    m.go_back()
    m.go_back()
    assert m.current[0] == "QUICK_START.md" and not m.back_button.isEnabled()
    assert m.forward_button.isEnabled()
    m.go_forward()
    assert m.current[0] == "GETTING_STARTED.md"


def test_the_search_lists_the_sections_with_every_word(window: MainWindow) -> None:
    m = window.show_manual()
    m.search.setText("library connector")
    tops = [m.contents.topLevelItem(i) for i in range(m.contents.topLevelItemCount())]
    assert tops and all(t is not None and t.childCount() for t in tops)
    first = tops[0].child(0)  # type: ignore[union-attr]
    assert first.text(0) == "Add a connector from the library"
    assert "Sections with all the words" in m.status.text()
    QTest.keyClick(m.search, Qt.Key.Key_Return)
    assert m.current == ("GETTING_STARTED.md", "add-a-connector-from-the-library")
    assert m.page.textCursor().selectedText().lower() == "library"
    m.search.setText("zzqx-no-such-word")
    assert m.contents.topLevelItemCount() == 0 and "No section holds" in m.status.text()
    m.search.clear()
    assert m.contents.topLevelItemCount() == len(manual.CHAPTERS)


def test_the_pictures_fit_the_page(window: MainWindow) -> None:
    m = window.show_manual(("GETTING_STARTED.md", "start-the-workbench"))
    m.resize(700, 600)
    _settle()
    room = m.page.viewport().width()
    assert m.page._pictures
    for position, _image in m.page._pictures:
        cursor = QTextCursor(m.page.document())
        cursor.setPosition(position)
        cursor.setPosition(position + 1, QTextCursor.MoveMode.KeepAnchor)
        assert 0 < cursor.charFormat().toImageFormat().width() <= room


def _f1(window: MainWindow, widget: QWidget) -> bool:
    """F1 as the window in front gets it: the focus comes to the widget, then the F1 shortcut of
    its window fires (offscreen, the main window stays the active window, so a key sent through
    Qt would take its shortcut instead). False when the window has no F1 of its own."""
    keys = window.findChildren(HelpKey)
    assert len(keys) == 1
    keys[0].focus_changed(None, widget)
    shortcut = HelpKey.shortcut(widget.window())
    if shortcut is None:
        return False
    assert shortcut.context() == Qt.ShortcutContext.WindowShortcut
    assert shortcut.key() == QKeySequence(Qt.Key.Key_F1)
    shortcut.activated.emit()
    return True


def test_f1_in_another_window_opens_its_part(window: MainWindow) -> None:
    config = window.show_config()
    assert _f1(window, config.folder.edit)
    m = window.dialogs.get("help")
    assert isinstance(m, ManualWindow)
    assert m.current == WINDOW_TOPICS["ConfigDialog"] == window_topic(config)
    assert not _f1(window, m.search)  # F1 in the manual: it stays where it is
    assert m.current == WINDOW_TOPICS["ConfigDialog"]
    window.show_manual(("CLI.md", ""))
    assert not _f1(window, window.canvas)  # the main window has its own F1 (the menu entry)
    assert m.current == ("CLI.md", "")
    other = MainWindow()  # the windows of another main window are not this one's
    try:
        assert not _f1(window, other.show_about())
    finally:
        other.close()
        other.deleteLater()


def test_each_window_gets_one_f1_and_the_program_no_filter(window: MainWindow) -> None:
    """F1 is a shortcut of each window, added once when the window first has the focus; not a
    filter of the application, which would be called for every event of the program."""
    config = window.show_config()
    assert HelpKey.shortcut(config) is None
    assert _f1(window, config.folder.edit)
    assert _f1(window, config.folder.edit)
    shortcuts = [s for s in config.findChildren(QShortcut) if s.objectName() == HelpKey.NAME]
    assert len(shortcuts) == 1


def test_a_window_with_no_part_opens_the_quick_start(window: MainWindow) -> None:
    about = window.show_about()
    assert window_topic(about) == (manual.FIRST, "")


def test_a_missing_manual_says_where_the_text_is(tmp_path: Path, qtbot: object) -> None:
    m = ManualWindow(None, tmp_path / "nothing")
    qtbot.addWidget(m)  # type: ignore[attr-defined]
    assert "not installed" in m.page.toPlainText() and "PDF" in m.status.text()
    assert not m.show_topic(manual.FIRST)
