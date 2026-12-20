# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Visual audit 6, batch W3: the Export project window fits the screen when it opens and after
an export (VIS6-03), its summary names the connection overview (VIS6-08), Why keeps stretching
after a PDF tick (VIS6-09), and the intro of the Export window is not cut in a small window
(VIS6-11).

All values are EXAMPLE data (tests/fixtures/project and the flatsat example)."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication, QHeaderView, QLabel

from hds.gui.export_dialog import ExportDialog
from hds.gui.main_window import MainWindow
from hds.gui.project_export_dialog import FRAME_ROOM, ProjectExportDialog
from hds.project_export import export_item, list_project

ROOT = Path(__file__).resolve().parents[2]
PROJECT = ROOT / "tests" / "fixtures" / "project"
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"
needs_dot = pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz dot is missing")


def _pump(times: int = 10) -> None:
    for _ in range(times):
        QApplication.processEvents()


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)
    return folder


@pytest.fixture
def project(tmp_path: Path) -> Path:
    folder = tmp_path / "project"
    shutil.copytree(PROJECT, folder)
    return folder


def _room(dialog: ProjectExportDialog) -> int:
    screen = dialog.screen()
    assert screen is not None
    return screen.availableGeometry().height()


# ---- VIS6-03 ------------------------------------------------------------------------------------
def test_export_project_opened_from_the_main_window_is_not_taller_than_the_screen(
    window: MainWindow, flatsat: Path
) -> None:
    """VIS6-03: opened from the main window with a harness open, the window was 1,283 px high
    on an 800 px screen while it read the folder (its least height was taken at a width of
    100 px before the first show), then snapped to 627."""
    assert window.open_file(flatsat / "W201.yml")
    dialog = window.show_export_project()
    _pump()
    assert dialog.listing is None  # still reading: the timer has not fired yet
    assert dialog.height() <= _room(dialog) - FRAME_ROOM
    assert dialog.minimumHeight() <= _room(dialog) - FRAME_ROOM


@pytest.fixture
def nine(project: Path) -> Path:
    """The example project with nine harnesses: a summary of eight lines and more."""
    for n in range(5, 10):
        source = f"W00{(n - 1) % 4 + 1}"
        for suffix in (".yml", ".meta.yaml"):
            shutil.copyfile(project / f"{source}{suffix}", project / f"W00{n}{suffix}")
    return project


@needs_dot
def test_after_an_export_the_window_still_fits_a_low_screen(window: MainWindow, nine: Path) -> None:
    """VIS6-03: after an export the least height was 803-819 px on a 768 px laptop screen, so
    the Export and Close buttons lay below the screen edge."""
    dialog = window.show_export_project()
    dialog._timer.stop()
    dialog.folder.edit.setText(str(nine))
    dialog._timer.stop()
    dialog.refresh(wait=True)
    dialog.pdf_option.tick.setChecked(True)
    dialog.overview_option.tick.setChecked(True)
    assert dialog.export(wait=True)
    _pump()
    assert dialog.summary.isVisible()
    assert dialog.minimumHeight() <= _room(dialog) - FRAME_ROOM
    dialog.resize(dialog.width(), 420)
    _pump()
    assert dialog.height() <= _room(dialog) - FRAME_ROOM
    # nothing lies over the list: the summary and the buttons stay below it
    assert dialog.summary.geometry().top() >= dialog.table.geometry().bottom()


# ---- VIS6-08 ------------------------------------------------------------------------------------
@needs_dot
def test_the_summary_line_names_the_overview_pdf(project: Path) -> None:
    """VIS6-08: with Connection overview (PDF) ticked each line said only "wrote 9 files; PDF
    A3 landscape, …"; the Export window names the overview."""
    listing = list_project(project)
    item = listing.items[0]
    done = export_item(item, config=listing.config, overview_pdf=True, overview_paper="A4")
    assert done.result is not None and done.result.overview is not None
    line = done.line(project)
    assert "; overview A4, 1 page" in line, line
    plain = export_item(item, config=listing.config, every=True)
    assert "overview" not in plain.line(project)


# ---- VIS6-09 ------------------------------------------------------------------------------------
@needs_dot
def test_why_keeps_stretching_after_a_pdf_tick(window: MainWindow, project: Path) -> None:
    """VIS6-09: after a PDF tick was changed Why shrank to its text and a blank band filled the
    rest of the header."""
    listing = list_project(project)
    for item in listing.items:
        export_item(item, config=listing.config)
    dialog = window.show_export_project()
    dialog._timer.stop()
    dialog.folder.edit.setText(str(project))
    dialog._timer.stop()
    dialog.refresh(wait=True)
    _pump()
    header = dialog.table.horizontalHeader()
    for on in (True, False, True):
        dialog.overview_option.tick.setChecked(on)
        _pump()
        why = ProjectExportDialog.COL_WHY
        assert header.sectionResizeMode(why) == QHeaderView.ResizeMode.Stretch
        right = header.sectionPosition(why) + header.sectionSize(why)
        assert right >= header.viewport().width() - 1, (right, header.viewport().width())


# ---- VIS6-11 ------------------------------------------------------------------------------------
@needs_dot
def test_the_intro_of_the_export_window_is_whole_in_a_small_window(
    window: MainWindow, flatsat: Path
) -> None:
    """VIS6-11: made small (520 x 380) the intro was 56 px high where it needs 64: its last line
    was cut through the middle."""
    assert window.open_file(flatsat / "W201.yml")
    dialog = window.show_export()
    assert isinstance(dialog, ExportDialog)
    _pump()
    dialog.folder.edit.setText(str(flatsat / "out"))
    dialog.pdf_option.tick.setChecked(True)
    dialog.overview_option.tick.setChecked(True)
    assert dialog.export(wait=True) is not None
    _pump(30)
    assert dialog.outcome.text()  # the result of the export, many lines
    dialog.resize(520, 380)
    _pump()
    labels = [
        label
        for label in dialog.findChildren(QLabel)
        if label.isVisible() and label.wordWrap() and label.text()
    ]
    assert labels
    for label in labels:
        if dialog.result_area.isAncestorOf(label):
            continue  # the result scrolls
        assert label.height() >= label.heightForWidth(label.width()), label.text()[:40]
