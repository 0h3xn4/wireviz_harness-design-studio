# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""File > Changes in the project since… (roadmap R181): one window with the project folder, the
revision (the tags offered, the newest first), List changes, the list of `hds.project_diff` and
Export…. It reads the saved files and Git, and writes only the export. EXAMPLE values only."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
from PySide6.QtGui import QGuiApplication

from hds.gui import strings as S
from hds.gui.main_window import MainWindow
from hds.gui.project_diff_dialog import ProjectDiffDialog

EXAMPLES = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples"

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="Git is not installed")


def git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=EXAMPLE", "-c", "user.email=example@example.invalid", *args],
        cwd=repo,
        check=True,
        capture_output=True,
    )


def _project(tmp_path: Path) -> Path:
    """W001 and W002 of the example project, committed and tagged `v1` then `v2`."""
    repo = tmp_path / "repo"
    folder = repo / "harnesses"
    folder.mkdir(parents=True)
    for name in ("W001.yml", "W001.meta.yaml", "W002.yml", "W002.meta.yaml"):
        shutil.copyfile(EXAMPLES / "project" / name, folder / name)
    git(repo, "init", "-q")
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", "v1")
    git(repo, "tag", "v1")
    git(repo, "commit", "-q", "--allow-empty", "-m", "v2")
    git(repo, "tag", "v2")
    return folder


def _plain(text: str) -> str:
    return text.replace("\u200b", "")


def test_the_file_menu_has_the_entry_after_the_retest_list(window: MainWindow) -> None:
    file_menu = next(m for m in window.menuBar().actions() if m.text() == S.MENU_FILE).menu()
    assert file_menu is not None
    keys = [a.objectName() for a in file_menu.actions() if not a.isSeparator()]
    assert keys[keys.index("action_retest") + 1] == "action_project_diff"
    assert window.actions_["project_diff"].text() == "Changes in the project since…"


def test_the_window_lists_the_changes_and_exports_them(window: MainWindow, tmp_path: Path) -> None:
    folder = _project(tmp_path)
    yml = folder / "W001.yml"
    yml.write_text(yml.read_text(encoding="utf-8").replace("subtype: male", "subtype: female"))
    assert window.open_file(yml)
    window.actions_["project_diff"].trigger()
    dialog = window.dialogs["project_diff"]
    assert isinstance(dialog, ProjectDiffDialog) and dialog.isVisible() and not dialog.isModal()
    assert dialog.folder.folder() == folder
    assert [dialog.rev.itemText(i) for i in range(dialog.rev.count())] == ["v2", "v1"]
    assert dialog.rev.currentText() == "v2"  # the newest tag
    assert not dialog.summary.isVisible() and not dialog.export_button.isEnabled()
    dialog.rev.setEditText("v1")
    found = dialog.list_changes()
    assert found is not None
    assert _plain(dialog.outcome.text()).startswith(
        "Since v1: 0 added, 0 removed, 0 renamed, 1 changed, 1 unchanged."
    )
    assert "Changed without a new change register row: W001.yml" in _plain(dialog.outcome.text())
    listed = dialog.summary.toPlainText()
    assert dialog.summary.isVisible() and "changed: W001.yml" in listed
    assert "subtype: male -> female" in listed
    before = sorted(p.name for p in folder.iterdir())
    out = dialog.export(tmp_path / "changes.ods")
    assert out is not None and out.is_file()
    assert sorted(p.name for p in folder.iterdir()) == before  # only the export is written
    assert _plain(dialog.outcome.text()) == f"Wrote changes.ods in {tmp_path}."
    assert dialog.copy_button.isVisible() and dialog.copy_path() == str(out)
    assert QGuiApplication.clipboard().text() == str(out)


def test_nothing_changed_and_an_unsaved_harness_are_said(
    window: MainWindow, tmp_path: Path
) -> None:
    folder = _project(tmp_path)
    assert window.open_file(folder / "W002.yml")
    dialog = window.show_project_diff()
    assert isinstance(dialog, ProjectDiffDialog) and not dialog.unsaved.isVisible()
    assert window.store.apply("change", lambda doc: doc.add_splice("S9", "solder") or True)
    dialog.rev.setEditText("v1")
    assert dialog.list_changes() is not None  # the saved files: the splice is not in them
    assert _plain(dialog.outcome.text()) == "Nothing changed in harnesses since v1."
    assert dialog.unsaved.isVisible()
    assert _plain(dialog.unsaved.text()) == S.PDIFF_UNSAVED.format(name="W002.yml")
    assert dialog.export_button.isEnabled()


def test_a_folder_outside_git_or_no_revision_says_what_to_do(
    window: MainWindow, tmp_path: Path
) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    shutil.copyfile(EXAMPLES / "signal_pair.yml", outside / "W1.yml")
    dialog = window.show_project_diff()
    assert isinstance(dialog, ProjectDiffDialog)
    dialog.folder.edit.setText("")
    assert dialog.list_changes() is None
    assert dialog.outcome.text() == S.CHOOSE_A_FOLDER
    dialog.folder.edit.setText(str(outside))
    assert dialog.list_changes() is None
    assert _plain(dialog.outcome.text()) == S.PDIFF_NOT_IN_GIT.format(folder=outside)
    folder = _project(tmp_path)
    dialog.folder.edit.setText(str(folder))
    assert dialog.fill_tags() == ["v2", "v1"]
    dialog.rev.setEditText("")
    assert dialog.list_changes() is None
    assert dialog.outcome.text() == S.PDIFF_NO_REV
    dialog.rev.setEditText("no-such-tag")
    assert dialog.list_changes() is None
    assert _plain(dialog.outcome.text()).startswith("The changes cannot be listed: ")
    assert not dialog.export_button.isEnabled() and dialog.export(tmp_path / "x.ods") is None
    assert not list(tmp_path.glob("*.ods"))
