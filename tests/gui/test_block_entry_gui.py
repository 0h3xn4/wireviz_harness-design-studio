# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The block diagram is easy to find: Block diagram on the toolbar, on the start card, in the
File menu and Ctrl+Shift+B; File > Open, Open recent and the command line open a
`system.blocks.yaml` on the System tab, where it is edited; the tooltip says what a click opens;
opening a harness whose folder has a diagram says so; the button shows the diagram with the
interfaces of the harness selected. The devices and values are EXAMPLE data."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QFileDialog, QToolButton

from hds.blocks import FILE_NAME
from hds.gui import strings as S
from hds.gui.app import create_window
from hds.gui.main_window import MainWindow
from hds.gui.start_card import FOLDER_ROLE, NAME_ROLE
from hds.gui.window_actions import COMPACT_TOOLS

ROOT = Path(__file__).resolve().parents[2]
PROJECT = ROOT / "tests" / "fixtures" / "project"

PLAN = """\
format: 1
title: Entry test (EXAMPLE)
blocks:
  OBC: {type: flight, models: [FM]}
  Payload: {type: flight, models: [FM]}
  PCDU: {type: flight, models: [FM]}
interfaces:
- {id: IF-1, from: OBC, to: Payload, name: Data link, type: data}
- {id: IF-2, from: Payload, to: PCDU, name: Power line, type: power}
"""


@pytest.fixture
def project(tmp_path: Path) -> Path:
    folder = tmp_path / "project"
    shutil.copytree(PROJECT, folder)
    meta = folder / "W003.meta.yaml"
    meta.write_text("harness: {kind: FM, implements: [IF-2]}\n" + meta.read_text("utf-8"), "utf-8")
    (folder / FILE_NAME).write_text(PLAN, encoding="utf-8")
    return folder


def test_block_diagram_is_on_the_toolbar_with_its_own_icon(window: MainWindow) -> None:
    act = window.actions_["block_diagram"]
    button = window.toolbar.widgetForAction(act)
    assert isinstance(button, QToolButton) and button.isVisibleTo(window)
    assert button.text() == "Block diagram"
    assert act.shortcut().toString() == "Ctrl+Shift+B"
    assert act in window.menuBar().actions()[0].menu().actions()  # File > Block diagram…
    # its own icon: not the icon of the Harness tab
    from hds.gui.main_window import TAB_ICONS
    from hds.gui.window_actions import ACTION_ICONS

    assert ACTION_ICONS["block_diagram"] == "blocks"
    assert "blocks" not in TAB_ICONS
    # the last button to lose its text on a narrow screen
    assert COMPACT_TOOLS[-1] == "block_diagram"


def test_the_start_card_opens_a_project_on_the_system_tab(
    window: MainWindow, project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    button = window.start_card.blocks_button
    # the text and key of the File menu (Block diagram…, Ctrl+Shift+B)
    assert button.isVisibleTo(window) and button.accessibleName() == S.START_BLOCKS
    assert button.text().endswith("Ctrl+Shift+B")
    assert window.actions_["block_diagram"].toolTip() == S.BLOCKS_TIP_CHOOSE
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *a, **k: str(project))
    button.click()
    assert window.tabs.currentWidget() is window.system
    assert window.system.folder == project.resolve() and window.system.has_diagram
    assert window.system.editor is not None  # edited right on the tab, no second window
    assert window.store.is_empty  # the Workbench has no harness yet
    # the diagram is on the recent list now, named by its folder
    assert window.recent.files()[0] == (project / FILE_NAME).resolve()
    item = window.start_card.recent_list.item(0)
    assert item.data(NAME_ROLE) == f"Block diagram: {project.name}"
    assert item.data(FOLDER_ROLE) == str(project.resolve())
    # the toolbar button shows the diagram of the project again
    assert window.actions_["block_diagram"].toolTip() == S.BLOCKS_TIP_OPEN.format(
        folder=project.resolve()
    )
    editor = window.system.editor
    window.tabs.setCurrentWidget(window.harness_page)
    window.actions_["block_diagram"].trigger()
    assert window.tabs.currentWidget() is window.system and window.system.editor is editor


def test_the_start_card_cancel_opens_nothing(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *a, **k: "")
    window.start_card.blocks_button.click()
    assert window.system.editor is None and window.system.folder is None
    assert window.tabs.currentWidget() is window.harness_page


def test_file_open_and_open_recent_open_a_project(
    window: MainWindow, project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = project / FILE_NAME
    filters: list[str] = []

    def chosen(*args: object, **_k: object) -> tuple[str, str]:
        filters.append(str(args[3]))
        return str(path), ""

    monkeypatch.setattr(QFileDialog, "getOpenFileName", chosen)
    assert window.open_file()
    assert "system.blocks.yaml" in filters[0]
    assert window.tabs.currentWidget() is window.system
    assert window.system.folder == project.resolve()
    assert window.store.path is None  # not opened as a harness
    # Open recent: the File menu names it as a block diagram and shows it again
    window.tabs.setCurrentWidget(window.harness_page)
    menu_texts = [a.text() for a in window.recent_menu.actions()]
    assert menu_texts[0] == f"&1 Block diagram  ({project.resolve()})"
    window.recent_menu.actions()[0].trigger()
    assert window.tabs.currentWidget() is window.system


def test_the_command_line_opens_a_project(project: Path, qtbot: object) -> None:
    win = create_window(project / FILE_NAME)
    try:
        assert win.tabs.currentWidget() is win.system and win.system.has_diagram
        assert win.store.path is None
    finally:
        win.ask_unsaved = lambda: "discard"  # type: ignore[method-assign]
        win.close()
        win.deleteLater()
        QApplication.processEvents()


def test_an_unsaved_harness_stays_when_a_project_opens(window: MainWindow, project: Path) -> None:
    window.add_splice()
    asked: list[bool] = []
    window.confirm_discard = lambda: asked.append(True) or False  # type: ignore[method-assign]
    assert window.open_file(project / FILE_NAME)
    assert asked == [] and not window.store.is_empty
    assert window.system.folder == project.resolve()


def test_opening_a_harness_says_that_its_project_has_a_diagram(
    window: MainWindow, project: Path, tmp_path: Path
) -> None:
    assert window.open_file(project / "W001.yml")
    assert S.HAS_BLOCKS in window.statusBar().currentMessage()
    assert window.actions_["block_diagram"].toolTip() == S.BLOCKS_TIP_OPEN.format(folder=project)
    lone = tmp_path / "lone"
    lone.mkdir()
    shutil.copy(project / "W001.yml", lone / "W001.yml")
    assert window.open_file(lone / "W001.yml")
    assert S.HAS_BLOCKS not in window.statusBar().currentMessage()
    assert window.actions_["block_diagram"].toolTip() == S.BLOCKS_TIP_START.format(folder=lone)


def test_the_button_selects_the_interfaces_of_the_open_harness(
    window: MainWindow, project: Path
) -> None:
    assert window.open_file(project / "W003.yml")
    act = window.actions_["block_diagram"]
    assert act.toolTip() == S.BLOCKS_TIP_SELECT.format(folder=project, ids="IF-2")
    act.trigger()
    assert window.tabs.currentWidget() is window.system
    editor = window.system.editor
    assert editor is not None and editor.selected_interfaces() == ["IF-2"]


def test_a_first_save_turns_start_into_open(
    window: MainWindow, project: Path, tmp_path: Path
) -> None:
    lone = tmp_path / "lone"
    lone.mkdir()
    shutil.copy(project / "W001.yml", lone / "W001.yml")
    assert window.open_file(lone / "W001.yml")
    act = window.actions_["block_diagram"]
    assert act.toolTip() == S.BLOCKS_TIP_START.format(folder=lone)
    act.trigger()  # the System tab offers Create diagram; nothing is written yet
    tab = window.system
    assert window.tabs.currentWidget() is tab and not tab.has_diagram
    assert tab.note_button.text() == S.SYS_CREATE and not (lone / FILE_NAME).exists()
    assert window.recent.files()[0] == (lone / "W001.yml").resolve()  # no file yet: not listed
    tab.note_button.click()  # Create diagram writes the file
    assert (lone / FILE_NAME).is_file() and tab.has_diagram
    assert act.toolTip() == S.BLOCKS_TIP_OPEN.format(folder=lone)
    assert window.recent.files()[0] == (lone / FILE_NAME).resolve()


def test_a_long_file_name_keeps_the_block_diagram_text(window: MainWindow, tmp_path: Path) -> None:
    window.add_splice()
    assert window.save_as(tmp_path / "CONNECTOR_TO_THE_ONBOARD_COMPUTER_J00011.yml")
    QApplication.processEvents()
    bar = window.toolbar
    button = bar.widgetForAction(window.actions_["block_diagram"])
    assert isinstance(button, QToolButton)
    assert button.toolButtonStyle() == Qt.ToolButtonStyle.ToolButtonTextBesideIcon
    assert window.file_label.shown_text() == window.file_label.text()  # the name is whole
