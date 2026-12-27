# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Workbench fixes of the R211 Windows first-use walk (R212): WALKWIN-03 (R-WALK-18: Changes in
the project since… after Git came) and WALKWIN-04, -05 (R-WALK-19: a file given at start opens
after the window shows; the folder in the title with the separator of the system)."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path, PureWindowsPath

import pytest
from PySide6.QtWidgets import QApplication

from hds.gui import app as gui_app
from hds.gui import strings as S
from hds.gui.main_window import MainWindow, folder_text
from hds.gui.project_diff_dialog import ProjectDiffDialog

EXAMPLES = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples"


# ---- R-WALK-18: WALKWIN-03 -------------------------------------------------------------------
def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=EXAMPLE", "-c", "user.email=example@example.invalid", *args],
        cwd=repo, check=True, capture_output=True,
    )  # fmt: skip


@pytest.mark.skipif(shutil.which("git") is None, reason="Git is not installed")
def test_changes_since_keeps_no_git_refusal_when_it_opens_again(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path / "sat"
    folder.mkdir()
    shutil.copyfile(EXAMPLES / "project" / "W001.yml", folder / "W001.yml")
    dialog = ProjectDiffDialog(window.store, lambda: folder, window)
    real_which = shutil.which
    monkeypatch.setattr(shutil, "which", lambda name: None if name == "git" else real_which(name))
    dialog.present()
    assert dialog.list_changes() is None
    assert dialog.outcome.text() == S.PDIFF_NO_GIT
    assert "close the Workbench and start it again" in S.PDIFF_NO_GIT  # Windows keeps the PATH
    dialog.close()
    # Git is there now and the folder is tagged CDR; the window is opened again
    monkeypatch.setattr(shutil, "which", real_which)
    _git(folder, "init", "-q")
    _git(folder, "add", ".")
    _git(folder, "commit", "-q", "-m", "CDR")
    _git(folder, "tag", "CDR")
    dialog.present()
    QApplication.processEvents()
    assert dialog.rev.currentText() == "CDR"
    assert dialog.outcome.text() == ""  # not "Git is not installed" under the tag
    assert dialog.list_changes() is not None
    dialog.close()


def test_every_git_missing_message_says_to_restart_after_an_install() -> None:
    for text in (S.PDIFF_NO_GIT, S.CHG_NO_GIT, S.BLK_NO_GIT):
        assert text.endswith(
            "If you installed Git just now, close the Workbench and start it again: a running "
            "program keeps the PATH that it started with."
        )


# ---- R-WALK-19: WALKWIN-04, WALKWIN-05 -------------------------------------------------------
def test_a_file_given_at_start_opens_after_the_window_shows(
    monkeypatch: pytest.MonkeyPatch, bench_yml: Path, qtbot: object
) -> None:
    # the file opens once the program runs (LAG2-01): `exec` runs what waits, once
    monkeypatch.setattr(
        type(QApplication.instance()), "exec", lambda *a: QApplication.processEvents() or 0
    )
    seen: list[bool] = []
    windows: list[MainWindow] = []
    real_open = MainWindow.open_file

    def spy(self: MainWindow, path: object) -> object:
        seen.append(self.isVisible())  # the autosave or YAML-word question needs its window
        windows.append(self)
        return real_open(self, path)  # type: ignore[arg-type]

    monkeypatch.setattr(MainWindow, "open_file", spy)
    assert gui_app.main([str(bench_yml)]) == 0
    assert seen == [True]
    assert windows[0].store.path == bench_yml
    windows[0].ask_unsaved = lambda: "discard"  # type: ignore[method-assign]
    windows[0].close()


def test_the_title_folder_uses_the_separator_of_the_system() -> None:
    win = PureWindowsPath(r"C:\Users\EXAMPLE\Documents\sat\harness-1.yml")
    assert folder_text(win) == r"Documents\sat"
    assert folder_text(Path("/home/EXAMPLE/Documents/sat/harness-1.yml")) == str(
        Path("Documents", "sat")
    )
    assert folder_text(PureWindowsPath(r"C:\harness-1.yml")) == "C:\\"
