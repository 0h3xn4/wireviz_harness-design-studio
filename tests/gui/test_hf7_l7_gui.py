# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Human factors audit 7, batch L7 (R-HFF-37, R-HFF-38): screen reader and menus.

- HF7-12 (D7): typing the first letters in an open menu goes to the first entry that starts with
  them ("Ex" to Export…), without running it and without opening a submenu; Enter runs it.
- HF7-24: a status message is announced each time it is shown, also when it repeats.
- HF7-25: the focus stops have a name (Ctrl+2 with no harness, the Preview pane, the revision
  box of Changed since…, the Inspector's scroll area after a file is open), and Export project…
  opens with the focus in its list.

Each test fails before the fix. All values are EXAMPLE data (a copy of the flatsat example)."""

from __future__ import annotations

import shutil
import subprocess
import types
from pathlib import Path
from typing import Any

import pytest
from conftest import make_active  # the conftest of tests/gui (its folder is on sys.path)
from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtGui import QAccessible, QAccessibleAnnouncementEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QComboBox, QInputDialog, QMenu, QScrollArea, QWidget

from hds.gui import a11y
from hds.gui import strings as S
from hds.gui.a11y import unnamed
from hds.gui.main_window import MainWindow

FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    root = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, root, ignore=shutil.ignore_patterns("inputs"))
    return root


def _menu(window: MainWindow, title: str) -> QMenu:
    for action in window.menuBar().actions():
        menu = action.menu()
        if isinstance(menu, QMenu) and action.text().replace("&", "") == title:
            return menu
    raise AssertionError(f"no menu {title}")


def _open(menu: QMenu, qtbot: Any) -> None:
    menu.popup(QPoint(10, 10))
    qtbot.waitUntil(menu.isVisible)


def _type(menu: QMenu, qtbot: Any, text: str) -> None:
    make_active(qtbot, menu)  # right before the keys, no processEvents between (Windows)
    QTest.keyClicks(menu, text)


def _plain(action: Any) -> str:
    return str(action.text()).replace("&", "") if action is not None else ""


# ---- HF7-12 (D7): type-ahead in an open menu -----------------------------------------------------
def test_ex_in_the_file_menu_goes_to_export(window: MainWindow, qtbot: Any, flatsat: Path) -> None:
    assert window.open_file(flatsat / "W201.yml")  # Export… is greyed with no harness
    menu = _menu(window, "File")
    triggered: list[str] = []
    menu.triggered.connect(lambda a: triggered.append(a.text()))
    _open(menu, qtbot)
    _type(menu, qtbot, "Ex")
    assert _plain(menu.activeAction()) == S.ACTIONS["export"][0].replace("&", "")
    assert triggered == []  # made active, not run
    menu.close()


def test_typed_letters_go_to_an_entry_and_open_no_submenu(
    window: MainWindow, qtbot: Any, flatsat: Path
) -> None:
    assert window.open_project(flatsat)
    menu = window.diagram_menu
    _open(menu, qtbot)  # aboutToShow fills it
    subs = [a.menu() for a in menu.actions() if a.menu() is not None]
    assert subs
    _type(menu, qtbot, "Ne")
    active = _plain(menu.activeAction())
    assert active.lower().startswith("ne"), active
    assert not any(isinstance(m, QMenu) and m.isVisible() for m in subs)
    # a submenu entry ("Highlight") is made active and stays closed: Right opens it. The menu
    # opened again starts a new search (no fixed wait for the pause)
    menu.close()
    qtbot.waitUntil(lambda: not menu.isVisible())
    _open(menu, qtbot)
    subs = [a.menu() for a in menu.actions() if a.menu() is not None]  # filled again
    _type(menu, qtbot, "Hi")
    assert _plain(menu.activeAction()) == "Highlight"
    assert not any(isinstance(m, QMenu) and m.isVisible() for m in subs)
    menu.close()


def test_the_same_letter_again_goes_to_the_next_entry(qtbot: Any, window: MainWindow) -> None:
    menu = QMenu()
    qtbot.addWidget(menu)
    for text in ("Open…", "E&xport…", "Export project…", "Exit"):
        menu.addAction(text)
    menu.actions()[2].setEnabled(False)  # a greyed entry is passed over
    _open(menu, qtbot)
    _type(menu, qtbot, "e")
    assert menu.activeAction() is menu.actions()[1]
    _type(menu, qtbot, "e")
    assert menu.activeAction() is menu.actions()[3]
    _type(menu, qtbot, "e")
    assert menu.activeAction() is menu.actions()[1]
    menu.close()


def test_enter_runs_the_entry_that_typing_went_to(qtbot: Any, window: MainWindow) -> None:
    menu = QMenu()
    qtbot.addWidget(menu)
    ran: list[str] = []
    for text in ("Open example…", "Export…"):
        menu.addAction(text, lambda t=text: ran.append(t))
    _open(menu, qtbot)
    _type(menu, qtbot, "ex")
    assert ran == []
    QTest.keyClick(menu, Qt.Key.Key_Return)
    assert ran == ["Export…"]


# ---- HF7-24: a repeated status message is said again ---------------------------------------------
def test_a_repeated_status_message_is_announced_again(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    sent: list[Any] = []
    spy = types.SimpleNamespace(
        Event=QAccessible.Event,
        AnnouncementPoliteness=QAccessible.AnnouncementPoliteness,
        updateAccessibility=sent.append,
    )
    monkeypatch.setattr(a11y, "QAccessible", spy)
    text = "Select exactly two blocks to link them (EXAMPLE)."
    window.show_message(text)
    window.show_message(text)
    said = [e.message() for e in sent if isinstance(e, QAccessibleAnnouncementEvent)]
    assert said == [text, text]


# ---- HF7-25: names and first focus ---------------------------------------------------------------
def _focus_named(window: MainWindow) -> QWidget:
    widget = window.focusWidget()
    assert widget is not None
    assert widget.accessibleName().strip(), type(widget).__name__
    return widget


def test_ctrl_2_with_no_harness_lands_on_a_named_control(window: MainWindow, flatsat: Path) -> None:
    assert window.open_project(flatsat)
    assert window.store.is_empty
    window.go_to_tab(window.harness_page)
    widget = _focus_named(window)
    assert widget is window.start_card.recent_list  # the project just opened: Enter opens it
    window.start_card.recent_list.clear()  # no recent work: the first button of the card
    window.go_to_tab(window.system)
    window.go_to_tab(window.harness_page)
    widget = _focus_named(window)
    assert window.start_card.isAncestorOf(widget)


def test_the_preview_pane_has_a_name(window: MainWindow) -> None:
    window.go_to_tab(window.preview)
    widget = _focus_named(window)
    assert widget is window.preview or window.preview.isAncestorOf(widget)
    assert window.preview.accessibleDescription() == window.preview.message_label.text()


@pytest.mark.skipif(shutil.which("git") is None, reason="Git is not installed")
def test_the_revision_box_of_changed_since_has_a_name(window: MainWindow, flatsat: Path) -> None:
    for args in (["init", "-q"], ["add", "."], ["commit", "-q", "-m", "EXAMPLE"], ["tag", "v1"]):
        subprocess.run(
            ["git", "-c", "user.name=EXAMPLE", "-c", "user.email=example@example.invalid", *args],
            cwd=flatsat,
            check=True,
            capture_output=True,
        )
    assert window.open_project(flatsat)
    editor = window.system.editor
    assert editor is not None
    names: list[str] = []

    def look() -> None:
        box = QApplication.activeModalWidget()
        if not isinstance(box, QInputDialog):
            QTimer.singleShot(20, look)
            return
        names.extend(c.accessibleName() for c in box.findChildren(QComboBox))
        names.extend(w.accessibleName() for w in unnamed(box))  # the field stops of the box
        box.reject()

    QTimer.singleShot(0, look)
    assert editor.ask_revision(S.BLK_HL_CHANGED_TITLE) is None
    assert names, "no revision box"
    assert all(n.strip() for n in names), names


def test_export_project_opens_with_the_focus_in_its_list(window: MainWindow, flatsat: Path) -> None:
    assert window.open_project(flatsat)
    dialog = window.show_export_project()
    assert dialog.focusWidget() is dialog.table
    assert dialog.table.accessibleName()
    dialog.close()


def test_the_inspector_area_is_not_named_by_the_window_title(
    window: MainWindow, flatsat: Path
) -> None:
    assert window.open_file(flatsat / "W201.yml")
    area = window.inspector.scroll_area
    assert isinstance(area, QScrollArea)
    assert area.accessibleName() == S.INSPECTOR_NAME
    assert "Untitled" not in area.accessibleName()
    # every scroll area that takes focus is named by its owner, none by the window title
    stops = Qt.FocusPolicy.TabFocus
    names = [
        a.accessibleName() for a in window.findChildren(QScrollArea) if a.focusPolicy() & stops
    ]
    assert names and all(n.strip() for n in names), names
    assert not any("Harness Design Studio" in n for n in names), names
