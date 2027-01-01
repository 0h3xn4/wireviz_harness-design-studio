# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Validation finding VAL3-11: a button whose text changes after the Workbench named it kept its
first accessible name, so a screen reader said another command than the one shown (Orca said
"Open project" on the empty System tab that shows "Create diagram"; WCAG 2.5.3 Label in Name).
The name now changes with the text: the empty System tab, Make writable / Edit anyway on the
System tab, and Write / Writing of the project report."""

from __future__ import annotations

import os
import shutil
import stat
from pathlib import Path

from PySide6.QtWidgets import QApplication

from hds.blocks import FILE_NAME
from hds.gui import strings as S
from hds.gui.a11y import visible_name
from hds.gui.block_editor import BlockEditor
from hds.gui.main_window import MainWindow
from hds.gui.report_dialog import ProjectReportDialog

ROOT = Path(__file__).resolve().parents[2]
PROJECT = ROOT / "tests" / "fixtures" / "project"
SMALL = """\
format: 1
title: Small (EXAMPLE)
blocks:
  OBC: {type: flight, models: [FM], x: 30, y: 60, width: 150, height: 60}
  PCDU: {type: flight, models: [FM], x: 600, y: 60, width: 150, height: 60}
interfaces:
- {id: IF-1, from: OBC, to: PCDU, name: 28 V power, type: power}
"""


def test_the_empty_system_tab_says_create_diagram(window: MainWindow, tmp_path: Path) -> None:
    tab = window.system
    assert tab.note_button.accessibleName() == visible_name(tab.note_button)  # no folder yet
    lone = tmp_path / "lone"
    lone.mkdir()
    shutil.copy(PROJECT / "W001.yml", lone / "W001.yml")
    assert window.open_file(lone / "W001.yml")
    window.actions_["block_diagram"].trigger()
    assert window.tabs.currentWidget() is tab and not tab.has_diagram
    assert tab.note_button.text() == S.SYS_CREATE
    assert tab.note_button.accessibleName() == S.SYS_CREATE
    assert not (lone / FILE_NAME).exists()


def test_make_writable_and_edit_anyway_are_said_as_shown(tmp_path: Path, qtbot: object) -> None:
    folder = tmp_path / "project"
    folder.mkdir()
    path = folder / FILE_NAME
    path.write_text(SMALL, encoding="utf-8")
    os.chmod(path, stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)
    editor = BlockEditor(folder, lock_files=False)
    qtbot.addWidget(editor)  # type: ignore[attr-defined]
    editor.load()
    editor.show()
    QApplication.processEvents()
    button = editor.edit_anyway_button
    assert button.text() == S.SYS_MAKE_WRITABLE
    assert button.accessibleName() == visible_name(button) == S.SYS_MAKE_WRITABLE


def test_the_report_button_is_said_as_shown_while_it_writes(window: MainWindow) -> None:
    window.actions_["project_report"].trigger()
    dialog = window.dialogs["project_report"]
    assert isinstance(dialog, ProjectReportDialog)
    button = dialog.write_button
    dialog._busy(True)
    assert button.accessibleName() == visible_name(button) == S.REPORT_BUSY.rstrip("…")
    dialog._busy(False)
    assert button.accessibleName() == visible_name(button)
