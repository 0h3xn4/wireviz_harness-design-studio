# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Visual audit 7, batch V3: the device windows. The New device window made small keeps its note
and a whole table row (VIS7-05), the KiCad import and Devices lists have table-high rows
(VIS7-06), and the Devices window shows the library folder without `config/..` (VIS7-07).

All values are EXAMPLE data (the flatsat example)."""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Any

import pytest
from PySide6.QtWidgets import QApplication, QTableView, QTreeWidget

from hds.gui.device_window_base import plain_folder
from hds.gui.dialogs import NoteLabel
from hds.gui.main_window import MainWindow

FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"


def _pump(times: int = 10) -> None:
    for _ in range(times):
        QApplication.processEvents()


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)
    return folder


def _devices(window: MainWindow, flatsat: Path) -> Any:
    assert window.open_file(flatsat / "W201.yml")
    _pump()
    devices = window.show_devices()
    _pump()
    return devices


def test_the_new_device_window_made_small_keeps_its_note_and_two_rows(
    window: MainWindow, flatsat: Path
) -> None:
    """VIS7-05: at 520 x 380 the note stopped mid-line and the connector table showed half a
    row, the pin table none."""
    new = _devices(window, flatsat).new_device()
    _pump()
    new.resize(520, 380)
    _pump()
    notes = [n for n in new.findChildren(NoteLabel) if n.isVisible() and n.text()]
    assert notes
    for note in notes:
        assert note.height() >= note.heightForWidth(note.width()), note.text()[:40]
    for table in (new.connector_table, new.pin_table):
        row = table.verticalHeader().defaultSectionSize()
        inside = table.viewport().height()
        assert inside >= 2 * row, (table.accessibleName(), inside, row)


def test_the_device_lists_have_the_rows_of_a_table(window: MainWindow, flatsat: Path) -> None:
    """VIS7-06: the KiCad import and Devices lists drew 16 px rows with the tick boxes touching
    the next row; the New device tables of the same task have 30 px rows."""
    devices = _devices(window, flatsat)
    kicad = devices.import_netlist(flatsat / "inputs" / "OBC-board.net")
    assert kicad is not None
    _pump()
    table = QTableView()
    table_row = table.verticalHeader().defaultSectionSize()
    trees = [kicad.connectors, kicad.pins, devices.device_list, devices.connectors]
    for tree in trees:
        assert isinstance(tree, QTreeWidget)
        item = tree.topLevelItem(0)
        if item is None:
            continue
        assert tree.visualItemRect(item).height() >= table_row, tree.accessibleName()
    assert kicad.connectors.topLevelItemCount() > 0
    kicad.close()


def test_the_library_folder_is_shown_without_config_dot_dot(
    window: MainWindow, flatsat: Path
) -> None:
    """VIS7-07: the folder field read `…/config/../library`."""
    devices = _devices(window, flatsat)
    shown = devices.folder.edit.text()
    assert ".." not in Path(shown).parts, shown
    assert os.path.samefile(shown, flatsat / "library")


def test_a_linked_config_folder_keeps_the_real_library(tmp_path: Path) -> None:
    """VIS7-07: `config/..` of a config folder that is a link is not the folder beside the link
    on Linux; the folder that the system opens is shown then, never another one."""
    real = tmp_path / "team" / "config"
    real.mkdir(parents=True)
    (tmp_path / "team" / "library").mkdir()
    project = tmp_path / "project"
    project.mkdir()
    try:
        (project / "config").symlink_to(real, target_is_directory=True)
    except OSError:
        pytest.skip("no symbolic links here")
    given = project / "config" / ".." / "library"
    shown = plain_folder(given)
    assert ".." not in shown.parts
    # the place the system opens: on Linux `..` of the link is beside its target (team), on
    # Windows `..` is taken away by name first (project, no library there)
    assert shown.exists() == given.exists()
    if given.exists():
        assert os.path.samefile(shown, given)
    assert plain_folder(tmp_path / "x" / ".." / "new") == tmp_path / "new"  # not made yet
