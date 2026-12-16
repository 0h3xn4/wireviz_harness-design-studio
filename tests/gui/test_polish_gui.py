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
from hds.gui.main_window import HARNESS_TOOLS, MainWindow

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
    """POL-01: on the System tab the toolbar keeps Undo, Redo and Check (they act on the
    diagram); the harness tools, Export and Block diagram step aside and come back."""
    assert window.open_file(project / "W001.yml")
    QApplication.processEvents()
    harness = _shown(window)
    assert harness[:4] == ["Undo", "Redo", "Check", "Export"]
    assert len(harness) == 10 and _visible_separators(window) == 3
    window.tabs.setCurrentWidget(window.system)
    QApplication.processEvents()
    assert _shown(window) == ["Undo", "Redo", "Check"]
    assert _visible_separators(window) == 1
    # the actions stay in the menus, with their keys
    edit = next(a.menu() for a in window.menuBar().actions() if a.text() == "&Edit")
    assert window.actions_["add_connector"] in edit.actions()  # type: ignore[union-attr]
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
    window._fill_diagram_menu()  # the Diagram menu still has them
    in_menu = window.diagram_menu.actions()
    for key in ("undo", "redo", "check"):
        assert editor.actions_[key] in in_menu, key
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
    from hds.gui.block_editor import ICONS
    from hds.gui.icons import ICONS as SHAPES
    from hds.gui.main_window import ACTION_ICONS

    same = {"open_harness"}  # opens a file, as File > Open does
    for key, name in ICONS.items():
        if key.startswith("add_") and key != "add_subsystem":
            continue  # the type swatches
        if key in ACTION_ICONS or key in same:
            continue
        clash = [k for k, n in ACTION_ICONS.items() if n == name]
        assert not clash, (key, clash)
        assert name in SHAPES
