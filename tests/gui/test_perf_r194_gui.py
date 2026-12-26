# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The windows of roadmap R194 for PERF-01 and PERF-02: File > Project report… says which part
and which harness it reads while it writes, and File > Changes in the project since… lists in a
worker thread, so the Workbench answers while it reads Git and the harnesses, and says how far
it is. EXAMPLE values only."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
from PySide6.QtWidgets import QFileDialog

from hds.gui import strings as S
from hds.gui.main_window import MainWindow
from hds.gui.project_diff_dialog import ProjectDiffDialog
from hds.gui.report_dialog import ProjectReportDialog

ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = ROOT / "src" / "hds" / "examples"


def _plain(text: str) -> str:
    return text.replace("\u200b", "")


def test_the_report_window_says_each_part_and_harness_it_reads(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-PERF-27 (PERF-01): while the report is written, the window says under its line which
    part it reads and which harness of how many, then the result as before."""
    folder = tmp_path / "project"
    shutil.copytree(EXAMPLES / "project", folder)
    n = len(list(folder.glob("*.yml")))
    target = tmp_path / "report.ods"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: (str(target), ""))
    shown: list[tuple[str, str]] = []
    real = ProjectReportDialog._step

    def step(self: ProjectReportDialog, part: str, k: int, total: int) -> None:
        real(self, part, k, total)
        shown.append((_plain(self.outcome.text()), self.progress.text()))

    monkeypatch.setattr(ProjectReportDialog, "_step", step)
    assert window.open_file(folder / "W001.yml")
    dialog = window.show_project_report()
    assert dialog.progress.say is False  # not said aloud for every harness
    assert dialog.write(wait=True) == target and target.is_file()
    running = S.REPORT_RUNNING.format(folder=folder)
    assert {o for o, _ in shown} == {running}  # the line said aloud once
    lines = [t for _, t in shown]
    assert S.REPORT_STEPS["status"].format(k=1, n=n) in lines
    assert S.REPORT_STEPS["to fill in"].format(k=n, n=n) in lines
    assert lines[-1] == S.REPORT_STEPS["write"]
    assert S.REPORT_STEPS["status"].format(k=2, n=150) == "Checking harness 2 of 150…"
    assert _plain(dialog.outcome.text()) == S.REPORT_WROTE.format(path=target)
    assert not dialog.progress.text() and dialog.progress.isHidden()
    dialog._step("status", 3, 9)  # not busy: a late step changes nothing
    assert not dialog.progress.text()


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=EXAMPLE", "-c", "user.email=example@example.invalid", *args],
        cwd=repo,
        check=True,
        capture_output=True,
    )


@pytest.mark.skipif(shutil.which("git") is None, reason="Git is not installed")
def test_the_changes_are_listed_in_the_background_with_progress(
    window: MainWindow, tmp_path: Path, qtbot: object
) -> None:
    """R-PERF-29 (PERF-02): List changes starts the list in a worker thread and returns at
    once; the fields and the button are greyed and the window says how far it is, then the list
    is the one of `read_project_diff`. Export… still waits for a list it makes itself."""
    from hds.project_diff import read_project_diff

    repo = tmp_path / "repo"
    folder = repo / "harnesses"
    shutil.copytree(EXAMPLES / "project", folder)
    _git(repo, "init", "-q")
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", "v1 (EXAMPLE)")
    _git(repo, "tag", "v1")
    yml = folder / "W001.yml"
    yml.write_text(yml.read_text(encoding="utf-8").replace("subtype: male", "subtype: female"))
    assert window.open_file(yml)
    window.actions_["project_diff"].trigger()
    dialog = window.dialogs["project_diff"]
    assert isinstance(dialog, ProjectDiffDialog)
    dialog.rev.setEditText("v1")
    shown: list[str] = []
    dialog.progress.setText = lambda text: shown.append(text)  # type: ignore[method-assign]
    dialog.list_button.click()  # the list comes later; the window answers meanwhile
    assert dialog.busy and not dialog.list_button.isEnabled()
    assert not dialog.rev.isEnabled() and not dialog.folder.isEnabled()
    assert _plain(dialog.outcome.text()).startswith(S.PDIFF_BUSY.format(rev="v1"))
    assert dialog.list_changes() is None  # one list at a time
    qtbot.waitUntil(lambda: not dialog.busy, timeout=30000)  # type: ignore[attr-defined]
    n = len(list(folder.glob("*.yml")))
    assert S.PDIFF_STEPS["now"].format(k=n, n=n) in shown
    assert S.PDIFF_STEPS["then"].format(rev="v1") == "Reading v1 from Git…" and shown[-1] == ""
    assert S.PDIFF_STEPS["compare"] in shown
    found = dialog.found
    assert found is not None and found.to_dict() == read_project_diff(folder, "v1").to_dict()
    assert _plain(dialog.outcome.text()).startswith("Since v1: ")
    assert dialog.export_button.isEnabled() and dialog.rev.isEnabled()
    assert dialog.export(tmp_path / "changes.ods") == tmp_path / "changes.ods"


@pytest.mark.skipif(shutil.which("git") is None, reason="Git is not installed")
def test_a_revision_that_cannot_be_read_is_said_after_the_background_list(
    window: MainWindow, tmp_path: Path
) -> None:
    """R-PERF-29: an error of the worker (a revision Git does not know) is shown in the window
    as before, and the fields are free again."""
    repo = tmp_path / "repo"
    folder = repo / "harnesses"
    folder.mkdir(parents=True)
    shutil.copyfile(EXAMPLES / "project" / "W001.yml", folder / "W001.yml")
    _git(repo, "init", "-q")
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", "v1 (EXAMPLE)")
    assert window.open_file(folder / "W001.yml")
    window.actions_["project_diff"].trigger()
    dialog = window.dialogs["project_diff"]
    assert isinstance(dialog, ProjectDiffDialog)
    dialog.rev.setEditText("no-such-tag")
    assert dialog.list_changes() is None
    assert not dialog.busy and dialog.found is None
    assert _plain(dialog.outcome.text()).startswith(S.PDIFF_CANNOT.format(error=""))
    assert dialog.rev.isEnabled() and not dialog.export_button.isEnabled()
