# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""UI polish (POL-01..08, audit/polish): the toolbar shows the tools of the current tab, Undo
and Redo are an icon pair, the Preview zoom has the icons and keys of the menu, and different
commands have different icons. The devices and values are EXAMPLE data."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication, QToolButton

from hds.blocks import FILE_NAME
from hds.gui.main_window import MainWindow
from hds.gui.window_actions import HARNESS_TOOLS

ROOT = Path(__file__).resolve().parents[2]
PROJECT = ROOT / "tests" / "fixtures" / "project"

PLAN = """\
format: 1
title: Polish test (EXAMPLE)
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


def _shown(window: MainWindow) -> list[str]:
    """The texts of the toolbar buttons that show, left to right."""
    bar = window.toolbar
    out: list[tuple[int, str]] = []
    for act in bar.actions():
        button = bar.widgetForAction(act)
        if isinstance(button, QToolButton) and act.isVisible() and button.isVisible():
            out.append((button.x(), button.text()))
    return [t for _x, t in sorted(out)]


def _visible_separators(window: MainWindow) -> int:
    return sum(1 for a in window.toolbar.actions() if a.isSeparator() and a.isVisible())


def test_the_system_tab_shows_no_harness_tools(window: MainWindow, project: Path) -> None:
    """POL-01: on the System tab Undo, Redo and Check stay (they act on the diagram), at the
    right of the tab bar since VIS10-02; the harness tools, Export and Block diagram step aside
    with the toolbar and come back."""
    assert window.open_file(project / "W001.yml")
    QApplication.processEvents()
    harness = _shown(window)
    assert harness[:4] == ["Undo", "Redo", "Check", "Export"]
    assert len(harness) == 10 and _visible_separators(window) == 3
    window.tabs.setCurrentWidget(window.system)
    QApplication.processEvents()
    # the toolbar steps aside: Undo, Redo and Check are at the right of the tab bar (VIS10-02)
    assert not window.toolbar.isVisible()
    tools = [b.defaultAction().text().replace("&", "") for b in window.tab_corner.buttons()]
    assert all(b.isVisible() for b in window.tab_corner.buttons())
    assert [t.split()[0] for t in tools] == ["Undo", "Redo", "Check"]
    # the actions stay in the menus, with their keys
    insert = next(a.menu() for a in window.menuBar().actions() if a.text() == "&Insert")
    assert window.actions_["add_connector"] in insert.actions()  # type: ignore[union-attr]
    assert window.actions_["add_connector"].shortcut().toString() == "Ctrl+K"
    window.tabs.setCurrentWidget(window.harness_page)
    QApplication.processEvents()
    assert _shown(window) == harness
    assert _visible_separators(window) == 3
    # the buttons that came back have their accessible names again
    for key in HARNESS_TOOLS:
        button = window.toolbar.widgetForAction(window.actions_[key])
        assert isinstance(button, QToolButton) and button.accessibleName(), key


def test_the_diagram_toolbar_does_not_repeat_undo_redo_check(
    window: MainWindow, project: Path
) -> None:
    """POL-01: Undo, Redo and Check of the diagram are in the Workbench toolbar and the Diagram
    menu, not a second time in the toolbar of the diagram."""
    assert window.open_file(project / "W001.yml")
    window.tabs.setCurrentWidget(window.system)
    QApplication.processEvents()
    editor = window.system.editor
    assert editor is not None
    tools = editor.toolbar.actions()
    for key in ("undo", "redo", "check"):
        assert editor.actions_[key] not in tools, key
    window._fill_diagram_menu()  # the Diagram menu has Check; Undo and Redo are in the Edit
    in_menu = window.diagram_menu.actions()  # menu, which acts on the diagram (VIS7-03)
    assert editor.actions_["check"] in in_menu
    for key in ("undo", "redo"):
        assert editor.actions_[key] not in in_menu, key
    # the Workbench's Undo acts on the diagram there
    assert window._undo_stack() is editor.undo_stack


def test_the_preview_zoom_uses_the_icons_and_keys_of_the_menu(window: MainWindow) -> None:
    """POL-07: flat icon buttons; the tooltip has the name and the key."""
    for key, keys in (("zoom_in", "Ctrl++"), ("zoom_out", "Ctrl+-"), ("fit", "Ctrl+0")):
        button = window.preview.zoom_buttons[key]
        assert isinstance(button, QToolButton)
        assert button.property("ghost") is True
        assert button.icon().cacheKey() != 0 and not button.icon().isNull()
        action = window.actions_[key]
        assert action.text() in button.toolTip() and keys in button.toolTip()
        assert action.shortcut().toString() == keys


def test_different_commands_have_different_icons() -> None:
    """POL-08: a command of the diagram that is not the same command as one of the harness has
    an icon of its own (Link is not Wire, Export list is not Check against ICD …)."""
    from hds.gui.block_editor_actions import ICONS
    from hds.gui.icons import ICONS as SHAPES
    from hds.gui.window_actions import ACTION_ICONS, TAB_ACTIONS

    same = {"open_harness"}  # opens a file, as File > Open does
    # Tab and Shift+Tab: the same walk on the System tab and on the Harness tab (R86, R109)
    same |= {"next_block", "previous_block"}
    for key, name in ICONS.items():
        if key.startswith("add_") and key != "add_subsystem":
            continue  # the type swatches
        if key in ACTION_ICONS or key in same:
            continue
        # View > a tab shows the icon of its tab, as the tab bar does (R35)
        clash = [k for k, n in ACTION_ICONS.items() if n == name and k not in TAB_ACTIONS]
        assert not clash, (key, clash)
        assert name in SHAPES


def test_find_command_lists_filters_and_runs_menu_commands(
    window: MainWindow, project: Path, qtbot: object
) -> None:
    """POL-05: every menu command, by its path; words in any order; Enter runs it."""
    from hds.gui.command_search import CommandSearch, commands

    assert window.open_file(project / "W001.yml")
    act = window.actions_["find_command"]
    assert act.shortcut().toString() == "Ctrl+Shift+P"
    paths = {c.path: c for c in commands(window.menuBar())}
    assert "Insert › Add connector" in paths and "View › Zoom in" in paths
    assert "File › Import › Harness from the tool format…" in paths
    assert paths["Insert › Add connector"].keys == "Ctrl+K"
    search = window.show_command_search()
    assert isinstance(search, CommandSearch) and search.isVisible()
    search.text.setText("connector ADD")  # any order, any case
    shown = [it.text(0) for it in search._items()]
    assert "Insert › Add connector" in shown and all("onnector" in t for t in shown)
    window.canvas.zoom_in()
    QApplication.processEvents()
    before = window.canvas.transform().m11()
    search.text.setText("view fit")
    assert [it.text(0) for it in search._items()] == ["View › Fit to window"]
    assert search._items()[0].text(1) == "Ctrl+0"
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    QTest.keyClick(search.text, Qt.Key.Key_Return)
    QApplication.processEvents()
    QApplication.processEvents()
    assert not search.isVisible()
    assert window.canvas.transform().m11() != before  # Fit to window ran
    search = window.show_command_search()
    search.text.setText("nothing like this")
    assert not search._items() and search.note.text()


def test_find_command_does_not_run_a_greyed_out_command(window: MainWindow) -> None:
    """POL-05: Export is greyed out in an empty window, so it is greyed out in the list too."""
    search = window.show_command_search()
    search.text.setText("export")
    items = {it.text(0): it for it in search._items()}
    export = items["File › Export…"]
    from PySide6.QtCore import Qt

    assert not export.flags() & Qt.ItemFlag.ItemIsEnabled
    assert not search.run_item(export)
    assert search.isVisible() and "export" not in window.dialogs


def test_selection_text_names_each_kind() -> None:
    from hds.gui.status_fields import selection_text, zoom_text

    assert selection_text([]) == ""
    assert selection_text(["conn:J1"]) == "1 connector selected"
    keys = ["conn:J1", "conn:J2", "wire:W1:1", "wire:W1:2", "wire:W1:3", "pin:J1:4"]
    assert selection_text(keys) == "2 connectors, 3 wires, 1 pin selected"
    assert selection_text(["block:OBC", "interface:IF-1"]) == "1 block, 1 interface selected"
    assert zoom_text(1.0) == "100 %" and zoom_text(0.456) == "46 %"


def test_the_status_bar_shows_selection_zoom_and_mode(window: MainWindow, project: Path) -> None:
    """POL-06: the selection, the zoom and the mode are always in view; empty fields hide."""
    fields = window.status_fields
    assert not fields.selection.isVisibleTo(window) and not fields.zoom.isVisibleTo(window)
    assert window.open_file(project / "W001.yml")
    window.tabs.setCurrentWidget(window.harness_page)
    QApplication.processEvents()
    conns = list(window.store.doc.connectors)[:2]
    window.store.select([f"conn:{c}" for c in conns])
    QApplication.processEvents()
    assert fields.selection.text() == "2 connectors selected"
    window.canvas.resetTransform()
    QApplication.processEvents()
    window._update_status_fields()
    assert fields.zoom.text() == "100 %" and fields.zoom.isVisibleTo(window)
    window.canvas.zoom_in()
    window.canvas.viewport().repaint()
    QApplication.processEvents()
    QApplication.processEvents()
    assert fields.zoom.text() != "100 %"
    window.actions_["wire"].trigger()
    QApplication.processEvents()
    assert fields.mode.text() == "Wire mode (Esc ends it)" and fields.mode.isVisibleTo(window)
    window.actions_["wire"].trigger()  # off again
    QApplication.processEvents()
    assert not fields.mode.isVisibleTo(window)
    # the System tab: the selection and the zoom of the diagram, Link mode
    window.tabs.setCurrentWidget(window.system)
    QApplication.processEvents()
    editor = window.system.editor
    assert editor is not None
    editor.canvas.select(["block:OBC", "block:PCDU"])
    QApplication.processEvents()
    assert fields.selection.text() == "2 blocks selected"
    editor.actions_["link"].setChecked(True)
    QApplication.processEvents()
    assert fields.mode.text() == "Link mode (Esc ends it)"
    editor.actions_["link"].setChecked(False)
    QApplication.processEvents()
    assert not fields.mode.isVisibleTo(window)
    # the Wires tab has no zoom
    window.tabs.setCurrentWidget(window.wires)
    QApplication.processEvents()
    assert not fields.zoom.isVisibleTo(window)
