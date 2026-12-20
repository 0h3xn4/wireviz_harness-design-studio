# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""File > Export project… (HF8 N10, R-HFF-58):

- HF8-20: the window has its focus in the list of harnesses when the list is read (the list is
  disabled while it is read, and the focus was nowhere or on Close: the first Tab went to the
  folder field, where a typed letter changes the project folder). HF7-25 gave the list the focus
  only while it was not read yet.
- HF8-23: a harness ticked for a PDF its last export did not write, which the person unticked,
  stays unticked when the other PDF tick changes (it was ticked again, and exported).
- HF8-24: ticked for the overview only, a harness whose filled plan the export keeps as it is
  (HF6-03, the bench work is never written over) says in Why that the plan will not name the
  overview, and its result line says so after the export.

Each test fails before the fix, but the one that the focus goes back to the folder field (it
guards the fix of HF8-20). All values are EXAMPLE data (tests/fixtures/project)."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from test_export_gui import _write_results  # the plan as a person fills it in

from hds.gui import strings as S
from hds.gui.main_window import MainWindow
from hds.gui.project_export_dialog import ProjectExportDialog
from hds.project_export import KEPT_PLAN_NO_OVERVIEW, export_item, list_project

ROOT = Path(__file__).resolve().parents[2]
PROJECT = ROOT / "tests" / "fixtures" / "project"
needs_dot = pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz dot is missing")
NAMES = ["W001.yml", "W002.yml", "W003.yml", "W004.yml"]


@pytest.fixture
def project(tmp_path: Path) -> Path:
    folder = tmp_path / "project"
    shutil.copytree(PROJECT, folder)
    listing = list_project(folder)
    for item in listing.items:  # every harness current, none with an overview or a PDF
        export_item(item, config=listing.config)
    return folder


def _dialog(window: MainWindow, folder: Path) -> ProjectExportDialog:
    dialog = window.show_export_project()
    dialog._timer.stop()
    dialog.folder.edit.setText(str(folder))
    dialog._timer.stop()
    dialog.refresh(wait=True)
    return dialog


def _ticked(dialog: ProjectExportDialog) -> list[str]:
    return [i.file for i in dialog.chosen()]


def _why(dialog: ProjectExportDialog, name: str) -> str:
    return dialog.table.item(NAMES.index(name), ProjectExportDialog.COL_WHY).text()


# ---- HF8-20: the focus when the list is read ----------------------------------------------------
@needs_dot
def test_the_list_has_the_focus_when_it_is_read(window: MainWindow, project: Path) -> None:
    window.window_project = lambda: project  # type: ignore[method-assign]
    dialog = window.show_export_project()  # the folder is set: it is read 400 ms later
    dialog._timer.stop()
    dialog.refresh(wait=True)
    assert dialog.table.rowCount() == 4 and dialog.table.isEnabled()
    assert dialog.focusWidget() is dialog.table  # before: Close (Qt moved it off the list)
    assert dialog.focusWidget() is not dialog.folder.edit
    dialog.close()
    dialog = window.show_export_project()  # open again: the list is read at once
    assert dialog.busy
    # a window manager activates the window while the list is disabled: Qt puts the focus on
    # Close, the one button left (openbox)
    dialog.close_button.setFocus()
    dialog.wait()
    assert dialog.table.rowCount() == 4
    assert dialog.focusWidget() is dialog.table  # before: nowhere
    dialog.close()


@needs_dot
def test_the_focus_goes_back_to_the_folder_field_after_typing(
    window: MainWindow, project: Path
) -> None:
    dialog = window.show_export_project()
    dialog.folder.edit.setFocus()
    dialog.folder.edit.setText(str(project))
    dialog._timer.stop()
    dialog.refresh(wait=True)  # the field is disabled while the folder is read
    assert dialog.focusWidget() is dialog.folder.edit  # the person goes on typing there
    dialog.close()


# ---- HF8-23: an untick of a harness ticked for a PDF stays ---------------------------------------
@needs_dot
def test_a_harness_the_person_unticked_stays_unticked(window: MainWindow, project: Path) -> None:
    dialog = _dialog(window, project)
    dialog.overview_option.tick.setChecked(True)
    assert _ticked(dialog) == NAMES  # ticked for the overview they lack
    dialog.set_ticked(["W001.yml", "W003.yml", "W004.yml"])  # the person unticks W002
    dialog.pdf_option.tick.setChecked(True)
    assert _ticked(dialog) == ["W001.yml", "W003.yml", "W004.yml"]  # before: W002 again
    assert _why(dialog, "W002.yml") == f"{S.PEXP_NO_PDF}; {S.PEXP_NO_OVERVIEW}"  # still says why
    dialog.pdf_option.tick.setChecked(False)
    assert _ticked(dialog) == ["W001.yml", "W003.yml", "W004.yml"]
    assert dialog.export_button.text() == "Export 3 harnesses"
    dialog.set_ticked(NAMES)  # ticked again by hand: it is ticked for the PDF again too
    dialog.pdf_option.tick.setChecked(True)
    assert _ticked(dialog) == NAMES
    dialog.overview_option.tick.setChecked(False)
    dialog.pdf_option.tick.setChecked(False)
    assert _ticked(dialog) == []  # ticked only for the PDFs: unticked with them
    dialog.refresh(wait=True)  # a new list: the PDF ticks tick every harness that lacks them
    dialog.overview_option.tick.setChecked(True)
    assert _ticked(dialog) == NAMES


# ---- HF8-24: a kept plan does not name the overview ----------------------------------------------
@needs_dot
def test_an_overview_only_export_says_the_kept_plan_does_not_name_it(
    window: MainWindow, project: Path
) -> None:
    _write_results(project / "W002.ods", ["PASS", "PASS"])
    filled = (project / "W002.ods").read_bytes()
    dialog = _dialog(window, project)
    assert S.PEXP_KEPT_NO_OVERVIEW not in _why(dialog, "W002.yml")  # nothing asked yet
    dialog.overview_option.tick.setChecked(True)
    assert S.PEXP_KEPT_NO_OVERVIEW in _why(dialog, "W002.yml")  # said before the export
    assert S.PEXP_KEPT_NO_OVERVIEW not in _why(dialog, "W001.yml")  # its plan is written again
    dialog.set_ticked(["W002.yml"])
    done = dialog.export(wait=True)
    assert done is not None and [d.item.file for d in done] == ["W002.yml"]
    note = KEPT_PLAN_NO_OVERVIEW.format(file="W002.overview.pdf")
    assert any(line.startswith("W002.yml: wrote") and note in line for line in dialog._lines)
    assert note in dialog.summary.toPlainText()
    assert (project / "W002.ods").read_bytes() == filled  # the bench work stays
    assert (project / "W002.overview.pdf").is_file()
