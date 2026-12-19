# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""HF5 batch J6, the Export project window:

- HF5-12: a harness that got unsaved edits after the list was read (the window is not modal)
  is left out at Export and named, and the rows follow when the window is active again;
- HF5-18: the line above the list never says that all outputs are current while a harness
  cannot be read or is open with unsaved changes: "The outputs of 2 of 4 harnesses are current.
  Cannot be read, so not exported: W004.yml."

All values are EXAMPLE data (tests/fixtures/project), not a real design."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from PySide6.QtCore import QEvent, Qt
from PySide6.QtWidgets import QApplication

from hds.gui import strings as S
from hds.gui.main_window import MainWindow
from hds.gui.project_export_dialog import ProjectExportDialog
from hds.project_export import export_item, list_project

ROOT = Path(__file__).resolve().parents[2]
PROJECT = ROOT / "tests" / "fixtures" / "project"
needs_dot = pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz dot is missing")
NAMES = ["W001.yml", "W002.yml", "W003.yml", "W004.yml"]


@pytest.fixture
def project(tmp_path: Path) -> Path:
    folder = tmp_path / "project"
    shutil.copytree(PROJECT, folder)
    return folder


def _export_all(project: Path) -> None:
    listing = list_project(project)
    for item in listing.items:
        export_item(item, config=listing.config)


def _dialog(window: MainWindow) -> ProjectExportDialog:
    dialog = window.show_export_project()
    dialog._timer.stop()
    dialog.refresh(wait=True)
    return dialog


def _edit(window: MainWindow) -> None:
    assert window.store.apply("change", lambda doc: doc.add_splice("S9", "solder") or True)
    assert not window.store.is_saved


@needs_dot
def test_an_edit_after_the_list_is_left_out_at_export(window: MainWindow, project: Path) -> None:
    _export_all(project)
    assert window.open_file(project / "W001.yml")
    (project / "W001.yml").touch()
    text = (project / "W002.yml").read_text(encoding="utf-8")
    (project / "W002.yml").write_text(text + "# changed\n", encoding="utf-8")
    dialog = _dialog(window)
    assert dialog._unsaved is None
    dialog.set_ticked(["W001.yml", "W002.yml"])
    svg = (project / "W001.svg").read_bytes()
    _edit(window)  # the window stays open: an edit in the Workbench, no Save
    done = dialog.export(wait=True)
    assert done is not None and [d.item.file for d in done] == ["W002.yml"]
    assert (project / "W001.svg").read_bytes() == svg  # the old file was not exported
    lines = dialog.summary.toPlainText().splitlines()
    assert lines[0] == S.PEXP_UNSAVED_LINE.format(name="W001.yml")
    assert "1 not exported, unsaved changes" in dialog.outcome.text()


@needs_dot
def test_only_an_unsaved_harness_ticked_exports_nothing(window: MainWindow, project: Path) -> None:
    assert window.open_file(project / "W001.yml")
    dialog = _dialog(window)
    dialog.set_ticked(["W001.yml"])
    _edit(window)
    assert dialog.export(wait=True) is None
    assert not (project / "W001.svg").exists()
    assert dialog.outcome.text() == (
        S.PEXP_CANCELLED + " " + S.PEXP_UNSAVED.format(name="W001.yml")
    )


def test_the_rows_follow_when_the_window_is_active_again(window: MainWindow, project: Path) -> None:
    assert window.open_file(project / "W001.yml")
    dialog = _dialog(window)
    assert [i.file for i in dialog.chosen()] == NAMES  # never exported: all ticked
    dialog.set_ticked(["W001.yml", "W003.yml"])
    _edit(window)
    QApplication.sendEvent(dialog, QEvent(QEvent.Type.WindowActivate))
    row = NAMES.index("W001.yml")
    assert not (dialog.table.item(row, 0).flags() & Qt.ItemFlag.ItemIsUserCheckable)
    assert dialog.table.item(row, 1).text() == S.PEXP_STATE_UNSAVED
    assert [i.file for i in dialog.chosen()] == ["W003.yml"]  # the other tick is kept
    assert S.PEXP_UNSAVED.format(name="W001.yml") in dialog.outcome.text()
    # saved again: the row can be ticked again, and is, as it needs an export
    assert window.save()
    QApplication.sendEvent(dialog, QEvent(QEvent.Type.WindowActivate))
    assert [i.file for i in dialog.chosen()] == ["W001.yml", "W003.yml"]
    assert S.PEXP_UNSAVED.format(name="W001.yml") not in dialog.outcome.text()


@needs_dot
def test_all_current_is_said_only_when_all_are(window: MainWindow, project: Path) -> None:
    _export_all(project)
    (project / "W004.yml").write_text("connectors: [not, a, harness\n", encoding="utf-8")
    assert window.open_file(project / "W001.yml")
    _edit(window)
    dialog = _dialog(window)
    line = dialog.outcome.text()
    assert S.PEXP_ALL_CURRENT.format(total=4, es="es") not in line
    assert S.PEXP_SOME_CURRENT.format(n=2, total=4, es="es") in line
    assert S.PEXP_CANNOT_READ.format(names="W004.yml") in line
    assert S.PEXP_UNSAVED.format(name="W001.yml") in line
    # with all of them current, the line says so
    window.store.undo_stack.undo()
    assert window.store.is_saved
    (project / "W004.yml").write_text(
        (PROJECT / "W004.yml").read_text(encoding="utf-8"), encoding="utf-8"
    )
    dialog.refresh(wait=True)
    assert dialog.outcome.text() == S.PEXP_ALL_CURRENT.format(total=4, es="es")
