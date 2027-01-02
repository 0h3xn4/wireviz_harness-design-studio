# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The findings of the check of the published 6.42.2 with NVDA and Orca (W422-01 to W422-05).

W422-01: the page of the User manual was a `QTextBrowser`, which Qt gives screen readers as a
label with no caret: NVDA said only "Page of the manual", Orca "Page of the manual label", and
the arrows read nothing. Now it is a read-only text field with a caret, read line by line; Tab
and Shift+Tab still select the links of the page and Enter follows one.

W422-02: NVDA read a wrapped paragraph of About again at each Down arrow (Qt's UI Automation
line is the text between two line breaks). On Windows each line longer than the field is broken
into the lines the field shows.

W422-03: the space on each empty line of About (WIN42-05, for NVDA) made Orca silent there. It is
put on Windows only.

W422-04: Orca said only the name of About when it opened, not its first line (the version). The
line at the caret is said once the window is active (Linux).

W422-05: a box connector or a Kind chosen in Propose harnesses made the drop-downs again; the
used one was deleted with the focus on it, and NVDA heard the proposal table first. The same
questions and rows now keep their drop-downs."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import pytest
from conftest import make_active  # the conftest of tests/gui (its folder is on sys.path)
from PySide6.QtCore import Qt
from PySide6.QtGui import QAccessible, QTextCursor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QComboBox, QTextBrowser, QWidget

from hds import manual
from hds.gui import dialogs, text_view
from hds.gui.block_editor import BlockEditor
from hds.gui.dialogs import TextDialog, about_text
from hds.gui.main_window import MainWindow
from hds.gui.manual_window import ManualWindow
from hds.gui.proposal_dialog import ProposePanel
from hds.gui.text_view import TextView, shown_text
from hds.proposal import Proposal

ROOT = Path(__file__).resolve().parents[2]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"


# ---- W422-01: the page of the manual is read line by line ---------------------------------------
@pytest.fixture
def book(qtbot: Any) -> ManualWindow:
    m = ManualWindow(None)
    qtbot.addWidget(m)
    m.show()
    qtbot.waitExposed(m)
    assert m.show_topic(manual.FIRST, "")
    return m


def test_w422_01_the_page_is_a_read_only_text_field_with_a_caret(book: ManualWindow) -> None:
    page = book.page
    assert not isinstance(page, QTextBrowser)  # Qt gives a text browser the role of a label
    assert page.isReadOnly()
    assert page.textInteractionFlags() & Qt.TextInteractionFlag.TextSelectableByKeyboard
    face = QAccessible.queryAccessibleInterface(page)
    assert face is not None
    assert face.role() == QAccessible.Role.EditableText  # NVDA: edit, Orca: read only text
    assert face.state().readOnly
    assert face.textInterface() is not None
    assert face.textInterface().characterCount() > 1000


def test_w422_01_the_arrows_move_the_caret_from_the_section_shown(
    book: ManualWindow, qtbot: Any
) -> None:
    page = book.page
    assert page.textCursor().position() == 0  # the caret at the top of the chapter
    assert page.textCursor().block().text() == "Quick start"
    make_active(qtbot, page)
    page.setFocus(Qt.FocusReason.TabFocusReason)
    QTest.keyClick(page, Qt.Key.Key_Down)
    assert page.textCursor().block().text().startswith("Harness Design Studio has two ways in")
    QTest.keyClick(page, Qt.Key.Key_Down)
    assert page.textCursor().position() > len("Quick start") + 1  # one screen line further
    anchor = next(s.anchor for s in book.sections if s.title == "The start card")
    assert book.show_topic(manual.FIRST, anchor)
    assert page.textCursor().block().text() == "The start card"  # the caret at the section
    assert not page.textCursor().hasSelection()


def test_w422_01_with_a_screen_reader_on_windows_the_arrows_step_by_paragraph(
    book: ManualWindow, qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from hds.gui import manual_window

    page = book.page
    monkeypatch.setattr(manual_window, "WINDOWS", True)
    monkeypatch.setattr(manual_window, "screen_reader_running", lambda: False)
    assert not page.by_paragraph()  # no screen reader: by screen line, as elsewhere
    monkeypatch.setattr(manual_window, "screen_reader_running", lambda: True)
    assert page.by_paragraph()
    make_active(qtbot, page)
    page.setFocus(Qt.FocusReason.TabFocusReason)
    blocks = []
    for _ in range(4):
        QTest.keyClick(page, Qt.Key.Key_Down)
        c = page.textCursor()
        assert c.positionInBlock() == 0
        blocks.append(c.blockNumber())
    assert blocks == sorted(set(blocks)) and len(blocks) == 4  # one paragraph at each Down
    para = page.textCursor().block().text()
    QTest.keyClick(page, Qt.Key.Key_Up)
    assert page.textCursor().blockNumber() == blocks[-2]
    QTest.keyClick(page, Qt.Key.Key_Down, Qt.KeyboardModifier.ShiftModifier)
    assert page.textCursor().hasSelection()  # Shift selects, as by line
    assert page.textCursor().block().text() == para
    monkeypatch.setattr(manual_window, "WINDOWS", False)  # Linux: Orca gets the screen line
    assert not page.by_paragraph()


def test_w422_01_a_step_by_paragraph_goes_over_a_whole_table(
    book: ManualWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    from hds.gui import manual_window

    monkeypatch.setattr(manual_window, "WINDOWS", True)
    monkeypatch.setattr(manual_window, "screen_reader_running", lambda: True)
    page = book.page
    doc = page.document()
    at = doc.find("Below the list, the card says")
    assert not at.isNull()
    page.put_caret(at.block().position())
    page.step_paragraph(down=True)
    c = page.textCursor()
    assert c.currentTable() is None  # over the table of the start card
    assert c.block().text().startswith("When the folder has all three")
    page.step_paragraph(down=False)  # one step back over the table too
    c = page.textCursor()
    assert c.currentTable() is None and c.block().text().startswith("Below the list")


def link_text(page: Any, link: tuple[int, int, str]) -> str:
    """The text of a link of the page (the help pages are made again in each release)."""
    cursor = QTextCursor(page.document())
    cursor.setPosition(link[0])
    cursor.setPosition(link[1], QTextCursor.MoveMode.KeepAnchor)
    return cursor.selectedText()


def test_w422_01_tab_selects_the_links_and_enter_follows_one(
    book: ManualWindow, qtbot: Any
) -> None:
    page = book.page
    links = page._links()
    assert len(links) >= 3
    make_active(qtbot, page)
    page.setFocus(Qt.FocusReason.TabFocusReason)
    QTest.keyClick(page, Qt.Key.Key_Tab)
    assert QApplication.focusWidget() is page
    c = page.textCursor()
    assert (c.selectionStart(), c.selectionEnd()) == links[0][:2]
    assert c.selectedText() == link_text(page, links[0]) and page.link_at_cursor() == links[0][2]
    QTest.keyClick(page, Qt.Key.Key_Tab)
    assert page.link_at_cursor() == links[1][2]
    QTest.keyClick(page, Qt.Key.Key_Backtab, Qt.KeyboardModifier.ShiftModifier)
    assert page.link_at_cursor() == links[0][2]
    part_d = "GETTING_STARTED.md#part-d-make-the-tool-fit-your-team"  # on another page
    for _ in range([link[2] for link in links].index(part_d)):
        QTest.keyClick(page, Qt.Key.Key_Tab)
    assert page.link_at_cursor() == part_d
    QTest.keyClick(page, Qt.Key.Key_Return)
    assert book.current == ("GETTING_STARTED.md", "part-d-make-the-tool-fit-your-team")
    assert page.textCursor().block().text().startswith("Part D")
    assert QApplication.focusWidget() is page


def test_w422_01_tab_after_the_last_link_leaves_the_page(book: ManualWindow, qtbot: Any) -> None:
    page = book.page
    last = page._links()[-1]
    cursor = QTextCursor(page.document())
    cursor.setPosition(last[0])
    cursor.setPosition(last[1], QTextCursor.MoveMode.KeepAnchor)
    page.setTextCursor(cursor)
    make_active(qtbot, page)
    page.setFocus(Qt.FocusReason.TabFocusReason)
    QTest.keyClick(page, Qt.Key.Key_Tab)
    assert QApplication.focusWidget() is not page  # the keyboard is never caught on the page
    assert not page.textCursor().hasSelection()


def test_w422_01_a_click_on_a_link_follows_it(book: ManualWindow, qtbot: Any) -> None:
    page = book.page
    start, _end, href = page._links()[0]
    cursor = QTextCursor(page.document())
    cursor.setPosition(start + 2)
    page.ensureCursorVisible()
    at = page.cursorRect(cursor).center()
    assert page.anchorAt(at) == href
    with qtbot.waitSignal(page.anchorClicked) as clicked:
        QTest.mouseClick(page.viewport(), Qt.MouseButton.LeftButton, pos=at)
    assert clicked.args[0].toString() == href
    assert book.current[1] == href.lstrip("#")  # a place on the same page


def test_w422_01_tab_into_a_scrolled_page_reads_the_lines_in_view(
    book: ManualWindow, qtbot: Any
) -> None:
    page = book.page
    book.resize(900, 500)
    bar = page.verticalScrollBar()
    bar.setValue(bar.maximum() // 2)  # scrolled with the wheel or the bar: the caret is above
    make_active(qtbot, book.contents)
    book.contents.setFocus(Qt.FocusReason.TabFocusReason)
    page.setFocus(Qt.FocusReason.TabFocusReason)
    assert page.viewport().rect().intersects(page.cursorRect())
    assert page.textCursor().position() > 0


def test_w422_01_the_caret_comes_into_view_wherever_the_page_is_scrolled(
    book: ManualWindow, qtbot: Any
) -> None:
    """The top edge of the view often falls between two lines or left of a table (the words of
    Quick start); the caret went to the line above, out of view, on a third of the scroll values
    of Quick start (gui (windows-2022) of release PR 975)."""
    page = book.page
    book.resize(900, 500)
    bar = page.verticalScrollBar()
    out = []
    for value in range(0, bar.maximum(), 11):
        page.put_caret(0)
        bar.setValue(value)
        page.caret_to_view()
        if not page.viewport().rect().intersects(page.cursorRect()):
            out.append(value)
    assert not out


def test_w422_01_enter_on_a_link_says_where_it_went_on_linux(
    book: ManualWindow, qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from hds.gui import manual_window

    said: list[str] = []
    monkeypatch.setattr(manual_window, "WINDOWS", False)
    monkeypatch.setattr(manual_window, "announce", lambda _w, text: said.append(text))
    page = book.page
    make_active(qtbot, page)
    page.setFocus(Qt.FocusReason.TabFocusReason)
    QTest.keyClick(page, Qt.Key.Key_Tab)  # the first link of the page
    first = link_text(page, page._links()[0])
    assert first
    QTest.keyClick(page, Qt.Key.Key_Return)
    assert said == [first]


# ---- W422-02 and W422-03: the lines of About on Windows and on Linux ----------------------------
def test_w422_02_a_long_line_is_broken_into_the_lines_shown_on_windows() -> None:
    def fits(line: str) -> bool:
        return len(line.rstrip()) <= 10

    assert shown_text("aaa bbb ccc ddd", windows=True, fits=fits) == "aaa bbb \nccc ddd"
    assert shown_text("aaa\n\nbbb", windows=True, fits=fits) == "aaa\n \nbbb"
    assert shown_text("averyveryverylongword x", windows=True, fits=fits) == (
        "averyveryverylongword \nx"  # a word longer than a line stays whole
    )
    assert shown_text("aaa bbb ccc ddd", windows=False, fits=fits) == "aaa bbb ccc ddd"
    broken = shown_text(about_text(), windows=True, fits=lambda line: len(line) <= 72)
    assert "".join(broken.split()) == "".join(about_text().split())  # no word lost or added


def test_w422_02_each_line_of_about_is_one_screen_line_on_windows(
    qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(text_view, "WINDOWS", True)
    d = TextDialog("About hds", about_text())
    qtbot.addWidget(d)
    d.present()
    d.adjustSize()
    qtbot.waitExposed(d)
    doc = d.text.document()
    assert doc.blockCount() > len(about_text().split("\n"))  # the long paragraphs were broken
    wrapped = [
        doc.findBlockByNumber(n).text()
        for n in range(doc.blockCount())
        if doc.findBlockByNumber(n).layout().lineCount() > 1
    ]
    assert wrapped == []  # UI Automation's line is the screen line
    assert d.text.text() == about_text()


def test_w422_03_empty_lines_stay_empty_on_linux(
    qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(text_view, "WINDOWS", False)
    view = TextView("t", "a\n\nb")
    qtbot.addWidget(view)
    assert view.toPlainText() == "a\n\nb"  # Orca says "blank" for an empty line
    monkeypatch.setattr(text_view, "WINDOWS", True)
    view.setText("a\n\nb")
    assert view.toPlainText() == "a\n \nb"  # NVDA says "blank" for a line of one space


# ---- W422-04: About says its first line when it opens (Linux) ------------------------------------
def test_w422_04_about_says_its_first_line_once_when_it_opens(
    window: MainWindow, qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    said: list[str] = []
    monkeypatch.setattr(dialogs, "WINDOWS", False)
    monkeypatch.setattr(dialogs, "announce", lambda _w, text: said.append(text))
    about = window.show_about()
    make_active(qtbot, about.text)
    qtbot.waitUntil(lambda: bool(said), timeout=3000)
    assert said == [about_text().split("\n")[0]]  # Harness Design Studio <version>
    make_active(qtbot, window)
    make_active(qtbot, about.text)  # back to About: Orca reads the field itself
    QApplication.processEvents()
    assert len(said) == 1
    about.close()


def test_w422_04_nothing_more_is_said_on_windows(
    qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    said: list[str] = []
    monkeypatch.setattr(dialogs, "WINDOWS", True)
    monkeypatch.setattr(dialogs, "announce", lambda _w, text: said.append(text))
    d = TextDialog("About hds", about_text())
    qtbot.addWidget(d)
    d.present()
    make_active(qtbot, d.text)
    QApplication.processEvents()
    assert said == []  # NVDA reads the whole text when the window opens


# ---- W422-05: the used drop-down of Propose harnesses stays ------------------------------------
@pytest.fixture
def plan(tmp_path: Path) -> Path:
    folder = tmp_path / "flatsat"
    folder.mkdir()
    shutil.copy(FLATSAT / "system.blocks.yaml", folder)
    shutil.copytree(FLATSAT / "config", folder / "config")
    (folder / "config" / "proposal.json").unlink()
    shutil.copytree(FLATSAT / "library", folder / "library")
    return folder


def _settled(qtbot: Any, panel: ProposePanel) -> Proposal:
    panel.jobs.wait()
    qtbot.waitUntil(lambda: not panel.working.text())
    assert panel.proposal is not None
    return panel.proposal


def _panel(qtbot: Any, folder: Path) -> ProposePanel:
    blocks = BlockEditor(folder, lock_files=False)
    qtbot.addWidget(blocks)
    blocks.load()
    blocks.read_harnesses()
    facts = blocks.proposal_facts()
    assert facts is not None
    panel = ProposePanel(folder, blocks.diagram, facts, ["Flatsat", "Bench"], "Flatsat")
    qtbot.addWidget(panel)
    panel.show()
    qtbot.waitExposed(panel)
    panel.model_box.setCurrentIndex(0)  # every model not built yet: rows with a Kind box too
    _settled(qtbot, panel)
    return panel


def _moves(log: list[QWidget | None]) -> Any:
    def moved(_old: QWidget | None, new: QWidget | None) -> None:
        log.append(new)

    return moved


def test_w422_05_a_box_connector_choice_moves_the_focus_nowhere(qtbot: Any, plan: Path) -> None:
    panel = _panel(qtbot, plan)
    box = next(
        b
        for n in range(panel.asks.rowCount())
        if isinstance(b := panel.asks.cellWidget(n, 2), QComboBox)
        and b.accessibleName().endswith("IF-6 PCDU")
    )
    make_active(qtbot, box)
    box.setFocus(Qt.FocusReason.TabFocusReason)
    log: list[QWidget | None] = []
    moved = _moves(log)
    QApplication.instance().focusChanged.connect(moved)  # type: ignore[union-attr]
    try:
        box.setCurrentIndex(box.findData("J5"))  # as Alt+Down, Down, Enter do
        _settled(qtbot, panel)
        QApplication.processEvents()
    finally:
        QApplication.instance().focusChanged.disconnect(moved)  # type: ignore[union-attr]
    assert log == []  # NVDA heard the proposal table and the questions table first
    assert QApplication.focusWidget() is box and box.currentData() == "J5"
    assert panel.ports[("IF-6", "PCDU")] == "J5"


def test_w422_05_a_kind_choice_moves_the_focus_nowhere(qtbot: Any, plan: Path) -> None:
    panel = _panel(qtbot, plan)
    p = panel.proposal
    assert p is not None
    n = next(k for k, r in enumerate(p.rows) if r.links == ("IF-11",))
    box = panel.table.cellWidget(n, panel.COL_KIND)
    assert isinstance(box, QComboBox) and box.currentData() == "Bench"
    make_active(qtbot, box)
    box.setFocus(Qt.FocusReason.TabFocusReason)
    log: list[QWidget | None] = []
    moved = _moves(log)
    QApplication.instance().focusChanged.connect(moved)  # type: ignore[union-attr]
    try:
        box.setCurrentIndex(box.findData("Flatsat"))
        p = _settled(qtbot, panel)
        QApplication.processEvents()
    finally:
        QApplication.instance().focusChanged.disconnect(moved)  # type: ignore[union-attr]
    assert log == []
    assert QApplication.focusWidget() is box and box.currentData() == "Flatsat"
    row = next(k for k, r in enumerate(p.rows) if r.links == ("IF-11",))
    kind = panel.table.item(row, 1)
    assert kind is not None and kind.text() == "Flatsat"  # the cells follow the new proposal


def test_w422_05_other_questions_make_the_drop_downs_again(qtbot: Any, plan: Path) -> None:
    panel = _panel(qtbot, plan)
    before = {k: b for k, b in panel._ask_boxes.items()}
    panel.model_box.setCurrentIndex(panel.model_box.count() - 1)  # other links to propose
    _settled(qtbot, panel)
    keys = [(a.link, a.block) for a in panel.proposal.asks]  # type: ignore[union-attr]
    assert list(panel._ask_boxes) == keys
    assert panel.asks.rowCount() == len(keys)
    for n, key in enumerate(keys):
        assert panel.asks.cellWidget(n, 2) is panel._ask_boxes[key]
    if keys != list(before):
        assert set(panel._ask_boxes.values()).isdisjoint(before.values())
