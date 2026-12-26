# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Human factors audit 8, batch N5 (R-HFF-50): the type-ahead of an open menu.

- HF8-05: typed letters that match no enabled entry (a mistyped word, or the word of a greyed
  entry such as *Undo* with nothing to undo) do not jump to an unrelated entry: no entry is
  active, a tip at the menu says that nothing matched (or that the entry is greyed now), and
  Enter runs nothing. Before, `undo` + Enter in the Edit menu ran *Delete*.
- HF8-06: a letter typed in an open menu goes to the menu, never to the canvas behind it (`b`
  added a block, `l` turned on link mode, `w` wire mode), so *Insert > Wire* and *View > Wires*
  are reached by `w`.

The keys go the real way: QTest key events on an open menu, with the canvas focused behind it.
EXAMPLE data only (the flatsat example and invented menus)."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import pytest
from conftest import make_active  # the conftest of tests/gui (its folder is on sys.path)
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMainWindow, QMenu, QMenuBar, QToolTip
from shiboken6 import delete

from hds.gui import menu_search
from hds.gui import strings as S
from hds.gui.main_window import MainWindow

FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)
    return folder


def _menu(window: MainWindow, title: str) -> QMenu:
    for action in window.menuBar().actions():
        menu = action.menu()
        if isinstance(menu, QMenu) and action.text().replace("&", "") == title:
            return menu
    raise AssertionError(f"no menu {title}")


def _open(menu: QMenu, qtbot: Any) -> None:
    """Open `menu`: a menu of the menu bar from the menu bar, as Alt and its letter do (an open
    menu sends a key it does not take on to the menu bar), any other menu as a popup."""
    bar = menu.parentWidget()
    if isinstance(bar, QMainWindow):
        bar = bar.menuBar()
    if isinstance(bar, QMenuBar) and menu.menuAction() in bar.actions():
        bar.setActiveAction(menu.menuAction())
    else:
        menu.popup(QPoint(10, 10))
    qtbot.waitUntil(menu.isVisible)
    qtbot.waitUntil(lambda: QApplication.activePopupWidget() is menu)


def _close(menu: QMenu, qtbot: Any) -> None:
    menu.close()
    qtbot.waitUntil(lambda: not menu.isVisible())


def _plain(action: Any) -> str:
    return action.text().replace("&", "") if action is not None else ""


def _keys(menu: QMenu, text: str) -> None:
    for ch in text:
        QTest.keyClick(menu, ch)


def _system(window: MainWindow, flatsat: Path, qtbot: Any) -> Any:
    assert window.open_project(flatsat)
    window.go_to_tab(window.system)
    editor = window.system.editor
    assert editor is not None
    make_active(qtbot, window)
    editor.canvas.setFocus()
    qtbot.waitUntil(lambda: QApplication.focusWidget() is editor.canvas)
    return editor


def _harness(window: MainWindow, flatsat: Path, qtbot: Any) -> None:
    assert window.open_file(flatsat / "W101.yml")
    window.go_to_tab(window.harness_page)
    make_active(qtbot, window)
    window.canvas.setFocus()
    qtbot.waitUntil(lambda: QApplication.focusWidget() is window.canvas)


# ---- HF8-06: the letters go to the menu, not to the canvas ---------------------------------------
@pytest.mark.parametrize("title", ["Diagram", "Edit"])
def test_b_in_an_open_menu_adds_no_block(
    window: MainWindow, qtbot: Any, flatsat: Path, title: str
) -> None:
    editor = _system(window, flatsat, qtbot)
    before = len(editor.diagram.blocks)
    text = (flatsat / "system.blocks.yaml").read_bytes()
    menu = window.diagram_menu if title == "Diagram" else _menu(window, title)
    _open(menu, qtbot)
    QTest.keyClick(menu, "b")
    QApplication.processEvents()
    assert len(editor.diagram.blocks) == before
    assert (flatsat / "system.blocks.yaml").read_bytes() == text
    assert editor.undo_stack.count() == 0
    # (not whether the menu is still open: on Windows a parallel test process that takes the
    # foreground closes it)
    _close(menu, qtbot)


def test_l_in_an_open_menu_turns_on_no_link_mode(
    window: MainWindow, qtbot: Any, flatsat: Path
) -> None:
    editor = _system(window, flatsat, qtbot)
    menu = window.diagram_menu
    _open(menu, qtbot)
    QTest.keyClick(menu, "l")
    QApplication.processEvents()
    assert not editor.canvas.link_mode
    _close(menu, qtbot)


@pytest.mark.parametrize(("title", "entry"), [("Insert", "Wire"), ("View", "Wires")])
def test_w_goes_to_wire_and_wires(
    window: MainWindow, qtbot: Any, flatsat: Path, title: str, entry: str
) -> None:
    _harness(window, flatsat, qtbot)
    menu = _menu(window, title)
    _open(menu, qtbot)
    QTest.keyClick(menu, "w")
    assert _plain(menu.activeAction()) == entry
    assert not window.canvas.wire_mode
    _close(menu, qtbot)


def test_a_shared_start_reaches_both_entries(qtbot: Any, window: MainWindow) -> None:
    # "Wires" comes first: "wire" goes to the entry of that very name, "wires" to the longer one
    menu = QMenu()
    qtbot.addWidget(menu)
    for text in ("Wires", "&Wire", "Wire colours…"):
        menu.addAction(text)
    _open(menu, qtbot)
    _keys(menu, "wire")
    assert menu.activeAction() is menu.actions()[1]
    _keys(menu, "s")
    assert menu.activeAction() is menu.actions()[0]
    _close(menu, qtbot)


# ---- HF8-05: a no-match jumps nowhere ------------------------------------------------------------
def test_undo_with_nothing_to_undo_deletes_nothing(
    window: MainWindow, qtbot: Any, flatsat: Path
) -> None:
    _harness(window, flatsat, qtbot)
    QTest.keyClick(window.canvas, Qt.Key.Key_Tab)  # a connector selected
    assert window.actions_["delete"].isEnabled()
    assert not window.actions_["undo"].isEnabled()
    wires = len(window.store.wires())
    menu = _menu(window, "Edit")
    _open(menu, qtbot)
    _keys(menu, "undo")
    active, tip = menu.activeAction(), QToolTip.text()
    QTest.keyClick(menu, Qt.Key.Key_Return)
    QApplication.processEvents()
    assert len(window.store.wires()) == wires  # before: Delete ran, the wires at it went too
    assert not window.actions_["undo"].isEnabled()  # nothing ran, so nothing to undo
    assert active is None
    assert tip == S.MENU_SEARCH_GREYED.format(typed="undo", entry="Undo")
    if menu.isVisible():
        _close(menu, qtbot)


def test_a_mistyped_word_stays_on_no_entry(qtbot: Any, window: MainWindow) -> None:
    menu = QMenu()
    qtbot.addWidget(menu)
    ran: list[str] = []
    for text in ("Cut", "Next connector", "Delete", "Open…"):
        menu.addAction(text, lambda t=text: ran.append(t))
    _open(menu, qtbot)
    _keys(menu, "ne")
    assert menu.activeAction() is menu.actions()[1]
    _keys(menu, "d")  # "ned": no entry; before, a new search from "d" went to Delete
    assert menu.activeAction() is None
    assert QToolTip.text() == S.MENU_SEARCH_NONE.format(typed="ned")
    _keys(menu, "o")  # the search goes on from "ned", not from "o" (Open…)
    assert menu.activeAction() is None
    QTest.keyClick(menu, Qt.Key.Key_Return)
    assert ran == []
    _close(menu, qtbot)


def test_a_greyed_entry_is_named_and_not_passed_to_the_next(qtbot: Any, window: MainWindow) -> None:
    menu = QMenu()
    qtbot.addWidget(menu)
    for text in ("Export…", "Export project…", "Exit"):
        menu.addAction(text)
    menu.actions()[0].setEnabled(False)
    _open(menu, qtbot)
    _keys(menu, "export")  # the whole name of the greyed Export…, not Export project…
    assert menu.activeAction() is None
    assert QToolTip.text() == S.MENU_SEARCH_GREYED.format(typed="export", entry="Export…")
    _close(menu, qtbot)


def test_after_the_pause_a_new_search_starts(
    qtbot: Any, window: MainWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    menu = QMenu()
    qtbot.addWidget(menu)
    for text in ("Cut", "Delete"):
        menu.addAction(text)
    _open(menu, qtbot)
    _keys(menu, "cx")
    assert menu.activeAction() is None
    monkeypatch.setattr(menu_search, "PAUSE_S", 0.0)
    _keys(menu, "d")
    assert menu.activeAction() is menu.actions()[1]
    _close(menu, qtbot)


def test_a_menu_polished_after_the_search_went_gets_no_type_ahead(
    qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-BLD-58: at the exit of Python the C++ side of the search goes before Qt stops polishing
    menus; a menu polished then gets no type-ahead and no error (seen on Windows CI)."""
    gone = menu_search.MenuSearch()
    delete(gone)
    monkeypatch.setattr(menu_search, "_SEARCH", gone)
    menu = QMenu()
    qtbot.addWidget(menu)
    menu_search.type_ahead(
        menu
    )  # an error here was "Internal C++ object (MenuSearch) already deleted"
