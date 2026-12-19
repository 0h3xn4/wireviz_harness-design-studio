# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Each tab from the View menu, by a key and by Find command (roadmap R35, REQ-REACH-02 of 5.3):
View > System, Harness, Wires, Pin matrix and Preview with Ctrl+1 to Ctrl+5 in the order of the
tabs. Each entry shows its tab and puts the keyboard focus into it, so that the next key acts
there. The devices and values are EXAMPLE data."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import pytest
from PySide6.QtWidgets import QApplication
from pytestqt.exceptions import TimeoutError as QtTimeoutError

from hds.blocks import FILE_NAME
from hds.gui import strings as S
from hds.gui.main_window import MainWindow
from hds.gui.window_actions import TAB_ACTIONS

ROOT = Path(__file__).resolve().parents[2]
PROJECT = ROOT / "tests" / "fixtures" / "project"

PLAN = """\
format: 1
title: Tab keys test (EXAMPLE)
blocks:
  OBC: {type: flight, models: [FM]}
  PCDU: {type: flight, models: [FM]}
interfaces:
- {id: IF-1, from: OBC, to: PCDU, name: 28 V power, type: power}
"""


@pytest.fixture
def project(tmp_path: Path) -> Path:
    folder = tmp_path / "project"
    shutil.copytree(PROJECT, folder)
    (folder / FILE_NAME).write_text(PLAN, encoding="utf-8")
    return folder


def _view_entries(window: MainWindow) -> list[tuple[str, str]]:
    """The text and keys of each entry of the View menu (separators as ("", ""))."""
    for top in window.menuBar().actions():
        if top.text() == S.MENU_VIEW:
            menu = top.menu()
            assert menu is not None
            return [(a.text(), a.shortcut().toString()) for a in menu.actions()]
    raise AssertionError("no View menu")


def test_the_view_menu_names_each_tab_with_its_key(window: MainWindow) -> None:
    labels = [window.tabs.tabText(n) for n in range(window.tabs.count())]
    assert labels == [S.SYS_TAB, *S.TABS]
    entries = _view_entries(window)
    assert entries[:5] == [(label, f"Ctrl+{n}") for n, label in enumerate(labels, start=1)]
    assert entries[5] == ("", "")  # then the connection overview (R102), then the zoom
    assert entries[6][0] == S.ACTIONS["connection_overview"][0] and entries[7] == ("", "")
    assert [t for t, _k in entries[8:11]] == ["Zoom in", "Zoom out", "Fit to window"]
    assert entries[11:] == [("", ""), (S.ACTIONS["arrange"][0], "Ctrl+Shift+A")]  # R104 TPL-20
    for n, key in enumerate(TAB_ACTIONS):
        act = window.actions_[key]
        assert act.toolTip() == S.TAB_ACTION_TIP.format(tab=labels[n])
        assert not act.icon().isNull()


def test_no_other_command_has_the_tab_keys(window: MainWindow) -> None:
    """Ctrl+1 to Ctrl+5 are free in the Workbench and in the block diagram of the System tab."""
    from PySide6.QtGui import QAction

    keys = {f"Ctrl+{n}" for n in range(1, 6)}
    owners = [
        a.objectName()
        for a in window.findChildren(QAction)
        if any(s.toString() in keys for s in a.shortcuts())
    ]
    assert sorted(owners) == sorted(f"action_{k}" for k in TAB_ACTIONS)


def _wait_for_the_diagram(window: MainWindow, qtbot: Any) -> None:
    """Wait until the Preview shows the diagram; else fail with what the Preview shows and does
    (R119: one CI run waited 20 s for it and said no more)."""
    pane = window.preview
    try:
        qtbot.waitUntil(pane.svg_widget.isVisible, timeout=20000)
    except QtTimeoutError:
        pytest.fail(
            f"no diagram after 20 s: message {pane.message_label.text()!r} "
            f"(shown: {pane.message_label.isVisible()}), busy {pane.busy}, "
            f"drawn before {bool(pane.last_svg)}, warnings {pane.warnings!r}, "
            f"preview visible {pane.isVisible()}, current tab {window.tabs.currentWidget()!r}"
        )


def test_each_key_shows_its_tab_and_takes_the_focus_there(
    window: MainWindow, project: Path, qtbot: object
) -> None:
    assert window.open_file(project / "W001.yml")
    QApplication.processEvents()
    want = {
        "tab_system": (window.system, lambda: window.system.canvas),
        "tab_harness": (window.harness_page, lambda: window.canvas),
        "tab_wires": (window.wires, lambda: window.wires.view),
        "tab_pin_matrix": (window.pin_matrix, lambda: window.pin_matrix.view),
        "tab_preview": (window.preview, lambda: window.preview.svg_widget),
    }
    for key in TAB_ACTIONS:
        window.tabs.tabBar().setFocus()  # the focus on the tab bar, as after a click on a tab
        window.actions_[key].trigger()  # Ctrl+1 to Ctrl+5 (a real key press needs an active
        QApplication.processEvents()  # window, which a CI X server without a manager lacks)
        page, target = want[key]
        assert window.tabs.currentWidget() is page, key
        if page is window.preview:  # the diagram is drawn in the background, then it shows
            _wait_for_the_diagram(window, qtbot)
        # the widget that holds the focus of the window (hasFocus needs an active window)
        assert target() is not None and window.focusWidget() is target(), key
    # back to the Harness tab from the Preview: the canvas holds the focus, so W, Delete and
    # Ctrl+C act on it at once (UX-CANVAS-01)
    window.actions_["tab_harness"].trigger()
    QApplication.processEvents()
    assert window.focusWidget() is window.canvas


def test_an_empty_window_goes_to_the_start_card_and_the_system_note(window: MainWindow) -> None:
    window.actions_["tab_system"].trigger()
    QApplication.processEvents()
    assert window.tabs.currentWidget() is window.system
    assert window.system.canvas is None  # no project: the note and its button
    assert window.focusWidget() is window.system.note_button
    window.actions_["tab_harness"].trigger()
    QApplication.processEvents()
    assert window.tabs.currentWidget() is window.harness_page
    assert window.harness_page.currentWidget() is window.start_card
    held = window.focusWidget()
    assert held is not None
    assert held is window.start_card or window.start_card.isAncestorOf(held)


def test_find_command_finds_each_tab(window: MainWindow) -> None:
    from hds.gui.command_search import commands

    paths = {c.path: c.keys for c in commands(window.menuBar())}
    for n, label in enumerate([S.SYS_TAB, *S.TABS], start=1):
        assert paths[f"View › {label}"] == f"Ctrl+{n}"
    search = window.show_command_search()
    search.text.setText("wires")
    assert "View › Wires" in [it.text(0) for it in search._items()]
    assert search.run_item(next(it for it in search._items() if it.text(0) == "View › Wires"))
    QApplication.processEvents()
    assert window.tabs.currentWidget() is window.wires
