# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Design > Requirements… (example gap G5): the known requirement IDs of the project
(`config/requirements.csv`) made and changed in the Workbench. Each change is saved at once;
a change the file cannot take changes nothing; a file that cannot be read is never written.

The requirement IDs and titles here are EXAMPLE data."""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

from hds.gui import strings as S
from hds.gui.main_window import MainWindow
from hds.gui.requirements_dialog import RequirementsDialog
from hds.reqs import load_requirements


@pytest.fixture
def config(tmp_path: Path) -> Path:
    folder = tmp_path / "config"
    folder.mkdir()
    (folder / "requirements.csv").write_text(
        "id;title\nREQ-EX-001;Power (EXAMPLE)\nREQ-EX-002;Data, fast (EXAMPLE)\n", encoding="utf-8"
    )
    return folder


def _open(window: MainWindow) -> RequirementsDialog:
    window.actions_["requirements"].trigger()
    QApplication.processEvents()
    dialog = window.dialogs["requirements"]
    assert isinstance(dialog, RequirementsDialog) and dialog.isVisible() and not dialog.isModal()
    return dialog


def test_the_list_is_shown_and_each_change_is_saved_at_once(
    window: MainWindow, config: Path
) -> None:
    window.set_config_dir(config)
    dialog = _open(window)
    assert dialog.table.cells.rows == [
        ["REQ-EX-001", "Power (EXAMPLE)"],
        ["REQ-EX-002", "Data, fast (EXAMPLE)"],
        ["", ""],
    ]
    assert dialog.edit(2, 0, "REQ-EX-003")
    assert dialog.edit(2, 1, "Thermal (EXAMPLE)")
    text = (config / "requirements.csv").read_text(encoding="utf-8")
    assert text.splitlines()[0] == "id;title"  # the separator of the file stays
    known = load_requirements(config)
    assert known is not None and known.ids == ("REQ-EX-001", "REQ-EX-002", "REQ-EX-003")
    assert known.title("REQ-EX-003") == "Thermal (EXAMPLE)"
    assert (config / "requirements.csv.bak").is_file()
    assert dialog.outcome.text() == S.REQS_SAVED.format(n=3, file="requirements.csv")
    assert dialog.edit(0, 0, "")  # clear the ID: the row goes
    known = load_requirements(config)
    assert known is not None and known.ids == ("REQ-EX-002", "REQ-EX-003")


def test_a_paste_from_a_spreadsheet_with_its_heading_row(window: MainWindow, config: Path) -> None:
    window.set_config_dir(config)
    dialog = _open(window)
    block = [["ID", "Title"], ["REQ-EX-010", "One (EXAMPLE)"], ["REQ-EX-011", "Two (EXAMPLE)"]]
    assert dialog.paste(2, 0, block)
    known = load_requirements(config)
    assert known is not None and known.ids[-2:] == ("REQ-EX-010", "REQ-EX-011")


def test_a_change_the_file_cannot_take_changes_nothing(window: MainWindow, config: Path) -> None:
    window.set_config_dir(config)
    dialog = _open(window)
    before = (config / "requirements.csv").read_bytes()
    assert not dialog.edit(2, 0, "REQ-EX-001")  # twice
    assert "REQ-EX-001 is on row 1" in dialog.outcome.text()
    assert not dialog.edit(0, 0, "REQ,1")  # a comma
    assert not dialog.edit(2, 1, "a title without an ID")
    assert dialog.outcome.text() == S.REQS_NOT_SAVED.format(error=S.REQS_ID_FIRST)
    assert (config / "requirements.csv").read_bytes() == before
    assert dialog.table.cells.rows[0] == ["REQ-EX-001", "Power (EXAMPLE)"]


def test_a_file_that_cannot_be_read_is_not_written(window: MainWindow, config: Path) -> None:
    bad = b"name,title\nREQ-1,x\n"
    (config / "requirements.csv").write_bytes(bad)
    window.set_config_dir(config)
    dialog = _open(window)
    assert not dialog.table.isEnabled() and "heading row" in dialog.outcome.text()
    assert not dialog.edit(0, 0, "REQ-2")
    assert (config / "requirements.csv").read_bytes() == bad


def test_without_a_config_folder_the_first_requirement_makes_it(
    window: MainWindow, tmp_path: Path
) -> None:
    path = tmp_path / "W1.yml"
    window.store.save(path)
    assert window.config_dir is None
    dialog = _open(window)
    assert dialog.config_dir == tmp_path / "config"
    assert dialog.file_label.text().startswith(S.REQS_NEW_FILE.format(file="")[:6])
    assert dialog.edit(0, 0, "REQ-EX-001")
    assert (tmp_path / "config" / "requirements.csv").is_file()
    assert window.config_dir == tmp_path / "config"  # the rules read it now
