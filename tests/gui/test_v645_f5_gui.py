# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""File > Export project… can be stopped (V645-S-06): Stop, shown only while an export runs,
finishes the harnesses that are being exported and starts no other; closing the window does the
same. Before, the window had no Stop and the export went on unseen after Close. A second export
into the same folder is refused with a plain line (V645-S-05).

All values are EXAMPLE data (tests/fixtures/project), not a real design."""

from __future__ import annotations

import contextvars
import shutil
import threading
from pathlib import Path
from typing import Any

import pytest

import hds.gui.project_export_dialog as dialog_mod
from hds.export import export_lock
from hds.gui import strings as S
from hds.gui.main_window import MainWindow
from hds.gui.project_export_dialog import ProjectExportDialog
from hds.project_export import ItemDone

ROOT = Path(__file__).resolve().parents[2]
PROJECT = ROOT / "tests" / "fixtures" / "project"


@pytest.fixture
def project(tmp_path: Path) -> Path:
    folder = tmp_path / "project"
    shutil.copytree(PROJECT, folder)
    return folder


def _dialog(window: MainWindow, folder: Path) -> ProjectExportDialog:
    dialog = window.show_export_project()
    dialog._timer.stop()
    dialog.folder.edit.setText(str(folder))
    dialog._timer.stop()
    dialog.refresh(wait=True)
    return dialog


class _Gate:
    """A stand-in for `export_item` that holds the first harness until it is let go."""

    def __init__(self) -> None:
        self.entered = threading.Event()
        self.go = threading.Event()
        self.calls: list[str] = []

    def __call__(self, item: Any, **_options: Any) -> ItemDone:
        self.calls.append(item.file)
        self.entered.set()
        assert self.go.wait(30)
        return ItemDone(item, skipped=True)


@pytest.mark.parametrize("how", ["stop", "close"])
def test_stop_starts_no_other_harness(
    window: MainWindow, project: Path, monkeypatch: pytest.MonkeyPatch, qtbot: Any, how: str
) -> None:
    dialog = _dialog(window, project)
    assert not dialog.stop_button.isVisible()
    dialog.set_ticked(["W001.yml", "W002.yml", "W003.yml", "W004.yml"])
    gate = _Gate()
    monkeypatch.setattr(dialog_mod, "export_item", gate)
    real = dialog_mod.export_items
    monkeypatch.setattr(
        dialog_mod, "export_items", lambda items, **kw: real(items, threads=1, **kw)
    )
    dialog.export()
    assert gate.entered.wait(10)
    assert dialog.stop_button.isVisible() and dialog.stop_button.isEnabled()
    assert dialog.stop_button.text() == S.PEXP_STOP
    if how == "stop":
        dialog.stop_button.click()
        assert dialog.stop_button.text() == S.PEXP_STOPPING_BUTTON
        assert not dialog.stop_button.isEnabled()
        assert S.PEXP_STOPPING in dialog.outcome.text()
    else:
        dialog.close_button.click()
        assert not dialog.isVisible()
    gate.go.set()
    dialog.wait()
    assert gate.calls == ["W001.yml"]
    assert [d.stopped for d in dialog.results] == [False, True, True, True]
    assert not dialog.stop_button.isVisible()
    text = dialog.summary.toPlainText()
    assert "W002.yml: not exported, stopped before its turn" in text
    assert "3 not exported, stopped" in dialog._summary


def test_a_second_export_into_the_folder_is_refused(
    window: MainWindow, project: Path, qtbot: Any
) -> None:
    dialog = _dialog(window, project)
    dialog.set_ticked(["W001.yml"])
    taken, release = threading.Event(), threading.Event()

    def hold() -> None:
        with export_lock(project):
            taken.set()
            release.wait(30)

    files = sorted(p.name for p in project.iterdir())  # before the other export holds its lock
    thread = threading.Thread(target=lambda: contextvars.Context().run(hold))
    thread.start()
    try:
        assert taken.wait(10)
        dialog.export(wait=True)
        assert "Another export writes into" in dialog.outcome.text()
        assert sorted(p.name for p in project.iterdir() if p.name != ".hds-export.lock") == files
        assert not dialog.stop_button.isVisible()
    finally:
        release.set()
        thread.join(10)
