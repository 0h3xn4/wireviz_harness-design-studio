# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""File > Project report… (roadmap R22): one window, the project folder and where to save, and the
Workbench writes the project report of `hds.project_report` (status, interfaces, box pins,
connection list, trace matrix, block diagram check) as one `.ods` file. It works without an open
harness, keeps no path, and changes no harness.

All values are EXAMPLE data (tests/fixtures/project), not a real design."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from PySide6.QtWidgets import QFileDialog

from hds.gui import recent
from hds.gui import strings as S
from hds.gui.main_window import MainWindow
from hds.gui.report_dialog import ProjectReportDialog
from hds.project_report import read_report

ROOT = Path(__file__).resolve().parents[2]
PROJECT = ROOT / "tests" / "fixtures" / "project"


@pytest.fixture
def project(tmp_path: Path) -> Path:
    folder = tmp_path / "project"
    shutil.copytree(PROJECT, folder)
    return folder


def _files(folder: Path) -> dict[str, bytes]:
    return {p.name: p.read_bytes() for p in sorted(folder.iterdir()) if p.is_file()}


def _text(label_text: str) -> str:
    """A label text without the zero-width spaces that let a long path break."""
    return label_text.replace("​", "")


def test_the_file_menu_has_the_entry_after_export(window: MainWindow) -> None:
    file_menu = next(m for m in window.menuBar().actions() if m.text() == S.MENU_FILE).menu()
    assert file_menu is not None
    keys = [a.objectName() for a in file_menu.actions() if not a.isSeparator()]
    # File > Export project… (R88) sits between the export of one harness and the report
    assert keys[keys.index("action_export") + 1] == "action_export_project"
    assert keys[keys.index("action_export") + 2] == "action_project_report"
    act = window.actions_["project_report"]
    assert act.text() == "Project report…"
    assert act.isEnabled()  # with the empty workspace too: it reads a folder, not the harness


def test_without_an_open_harness_the_folder_is_empty(window: MainWindow) -> None:
    window.actions_["project_report"].trigger()
    dialog = window.dialogs["project_report"]
    assert isinstance(dialog, ProjectReportDialog)
    assert dialog.isVisible() and not dialog.isModal()
    assert dialog.folder.edit.text() == ""
    assert dialog.write() is None
    assert _text(dialog.outcome.text()) == S.CHOOSE_A_FOLDER


def test_the_save_dialog_starts_in_the_folder_and_cancel_writes_nothing(
    window: MainWindow, project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert window.open_file(project / "W001.yml")
    before = _files(project)
    asked: list[tuple[object, ...]] = []

    def cancel(*args: object, **_kwargs: object) -> tuple[str, str]:
        asked.append(args)
        return "", ""

    monkeypatch.setattr(QFileDialog, "getSaveFileName", cancel)
    dialog = window.show_project_report()
    assert dialog.folder.folder() == project  # the folder of the open harness
    dialog.write_button.click()
    assert len(asked) == 1
    _parent, title, start, filters = asked[0]
    assert title == S.REPORT_SAVE_TITLE
    assert start == str(project / "project-project-report.ods")
    assert "*.ods" in str(filters)
    assert _text(dialog.outcome.text()) == S.REPORT_CANCELLED
    assert _files(project) == before


def test_write_report_writes_the_ods_and_shows_the_summary(
    window: MainWindow, project: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert window.open_file(project / "W002.yml")
    before = _files(project)
    chosen = tmp_path / "out" / "report"  # no suffix: .ods is added
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: (str(chosen), ""))
    dialog = window.show_project_report()
    messages: list[str] = []
    window.store.message.connect(messages.append)
    written = dialog.write(wait=True)
    target = chosen.with_name("report.ods")
    assert written == target and target.is_file()
    assert target.read_bytes() == read_report(project).ods()  # the core report, byte for byte
    assert _files(project) == before  # no harness and no sidecar is written
    assert _text(dialog.outcome.text()) == S.REPORT_WROTE.format(path=target)
    assert dialog.summary.isVisible() and dialog.summary.isReadOnly()
    assert dialog.summary.toPlainText().splitlines() == [
        S.REPORT_LINE.format(part=part, result=result)
        for part, result in read_report(project).lines()
    ]
    assert messages[-1] == S.REPORT_WROTE.format(path=target)
    assert dialog.write_button.isEnabled() and dialog.write_button.text() == S.REPORT_WRITE


def test_unsaved_changes_of_a_harness_in_the_folder_are_named(
    window: MainWindow, project: Path, tmp_path: Path
) -> None:
    assert window.open_file(project / "W001.yml")
    dialog = window.show_project_report()
    assert not dialog.unsaved.isVisible()
    assert window.store.apply("change", lambda doc: doc.add_splice("S9", "solder") or True)
    dialog.check_folder()
    assert dialog.unsaved.isVisible()
    assert _text(dialog.unsaved.text()) == S.REPORT_UNSAVED.format(name="W001.yml")
    other = tmp_path / "other"
    other.mkdir()
    dialog.folder.edit.setText(str(other))  # another folder: the open harness is not in it
    assert not dialog.unsaved.isVisible()


def test_a_folder_that_cannot_be_reported_says_why(window: MainWindow, tmp_path: Path) -> None:
    dialog = window.show_project_report()
    empty = tmp_path / "empty"
    empty.mkdir()
    dialog.folder.edit.setText(str(empty))
    assert dialog.write(tmp_path / "r.ods", wait=True) is None
    text = _text(dialog.outcome.text())
    assert text.startswith(S.REPORT_STOPPED.format(error="")) and "no .yml file" in text
    assert not dialog.summary.isVisible()
    assert not (tmp_path / "r.ods").exists()
    dialog.folder.edit.setText(str(tmp_path / "missing"))
    assert dialog.write(tmp_path / "r.ods") is None
    assert _text(dialog.outcome.text()) == S.REPORT_NO_FOLDER.format(folder=tmp_path / "missing")


def test_the_report_keeps_no_path(window: MainWindow, project: Path, tmp_path: Path) -> None:
    """Rule 7: no remembered path. A new harness fills in its own folder again."""
    dialog = window.show_project_report()
    dialog.folder.edit.setText(str(project))
    assert dialog.write(tmp_path / "a.ods", wait=True) == tmp_path / "a.ods"
    other = tmp_path / "other"
    shutil.copytree(PROJECT, other)
    assert window.open_file(other / "W003.yml")
    window.show_project_report()
    assert dialog.folder.folder() == other
    settings = recent.SETTINGS_FILE
    assert not settings.exists() or "a.ods" not in settings.read_text(encoding="utf-8")
