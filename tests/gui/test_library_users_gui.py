# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Where a library entry is used, and its update in every harness, in the Library window (R68,
R-LIB-75 to R-LIB-77): the Used in line under the preview, and Update harnesses of the
project… with its ticks.

The flatsat devices, harnesses and values are EXAMPLE data, not a real design."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from hds.gui import strings as S
from hds.gui.library_users import ProjectUpdateDialog
from hds.gui.library_window import LibraryWindow
from hds.gui.main_window import MainWindow
from hds.library import add_entry, load_library
from hds.yaml_writer import HarnessDoc

FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def fs(tmp_path: Path) -> Path:
    """The flatsat example; W102 also has a connector of the entry OBC:J1 (as W101 has)."""
    folder = tmp_path / "fs"
    shutil.copytree(FLATSAT, folder)
    doc = HarnessDoc.load(folder / "W102.yml")
    add_entry(doc, load_library(folder / "library").find("OBC:J1"), "OBC_J1")
    doc.save(folder / "W102.yml")
    return folder


def _open(window: MainWindow, path: Path) -> None:
    window.open_file(path)
    window.activateWindow()
    window.tabs.setCurrentWidget(window.harness_page)
    QApplication.processEvents()


def _library(window: MainWindow, entry: str = "OBC:J1") -> LibraryWindow:
    dialog = window.show_library()
    QApplication.processEvents()
    assert isinstance(dialog, LibraryWindow)
    assert dialog.library is not None
    assert dialog.select_entry(entry, "connector")
    return dialog


def _replace(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def _icd_change(fs: Path) -> None:
    """The part number of OBC:J1 changes in the library."""
    _replace(fs / "library" / "OBC.yml", "pn: FS-DS09-F\n", "pn: FS-DS09-G\n")


def _edit_here(path: Path) -> None:
    _replace(
        path,
        "  OBC_J1:\n    type: D-sub 9\n    subtype: female",
        "  OBC_J1:\n    type: D-sub 9\n    subtype: male",
    )


def _rows(dialog: ProjectUpdateDialog) -> dict[str, tuple[bool, bool, str]]:
    """Per harness: ticked, can be ticked, note."""
    out = {}
    for i in range(dialog.harnesses.topLevelItemCount()):
        row = dialog.harnesses.topLevelItem(i)
        assert row is not None
        out[row.text(0)] = (
            row.checkState(0) == Qt.CheckState.Checked,
            bool(row.flags() & Qt.ItemFlag.ItemIsUserCheckable),
            row.text(3),
        )
    return out


# ---- R-LIB-75: Used in -------------------------------------------------------------------------
def test_used_in_lists_the_harnesses_of_the_project(window: MainWindow, fs: Path) -> None:
    _open(window, fs / "W104.yml")
    dialog = _library(window)
    assert dialog.used.isVisibleTo(dialog)
    assert dialog.used.text() == (
        "Used in 2 harnesses of fs: W101 OBC_J1 (same); W102 OBC_J1 (same)"
    )
    assert dialog.project_button.isEnabled()
    _icd_change(fs)
    _edit_here(fs / "W102.yml")
    dialog.refresh()
    dialog.select_entry("OBC:J1", "connector")
    assert dialog.used.text() == (
        "Used in 2 harnesses of fs (1 changed here): W101 OBC_J1 (library changed); "
        "W102 OBC_J1 (library changed and changed here)"
    )
    dialog.select_entry("OBC", "device")  # a device: no Used in line
    assert not dialog.used.isVisibleTo(dialog)
    assert not dialog.project_button.isVisibleTo(dialog)


def test_used_in_without_a_project_says_how_to_get_one(window: MainWindow, fs: Path) -> None:
    dialog = window.show_library()
    assert isinstance(dialog, LibraryWindow)
    dialog.folder.edit.setText(str(fs / "library"))
    QApplication.processEvents()
    assert dialog.select_entry("OBC:J1", "connector")
    assert dialog.used.text() == S.USED_NO_PROJECT
    assert not dialog.project_button.isEnabled()


# ---- R-LIB-76: Update harnesses of the project… ------------------------------------------------
def test_a_harness_changed_here_starts_unticked(window: MainWindow, fs: Path) -> None:
    _open(window, fs / "W104.yml")
    _icd_change(fs)
    _edit_here(fs / "W102.yml")
    before = (fs / "W102.yml").read_bytes()
    update = _library(window).show_project_update()
    assert update is not None
    assert _rows(update) == {
        "W101": (True, True, ""),
        "W102": (False, True, S.UPDATE_PROJECT_EDITED),
    }
    assert (fs / "W101.yml.bak").exists() is False
    done = update.update_ticked()
    assert done == ["W101"]
    assert "pn: FS-DS09-G" in (fs / "W101.yml").read_text(encoding="utf-8")
    assert (fs / "W101.yml.bak").is_file()
    assert (fs / "W102.yml").read_bytes() == before
    assert update.outcome.text().startswith("Updated 1 harness(es) from OBC:J1: W101.")
    assert _rows(update) == {"W102": (False, True, S.UPDATE_PROJECT_EDITED)}
    update.set_ticked("W102", True)  # its own tick overwrites the edit
    assert update.update_ticked() == ["W102"]
    assert "subtype: female" in (fs / "W102.yml").read_text(encoding="utf-8").split("OBC_J1:")[1]
    assert update.outcome.text().startswith("Updated 1 harness(es)")
    assert not update.update_button.isEnabled()


def test_the_open_harness_is_updated_in_one_undo_step(window: MainWindow, fs: Path) -> None:
    _open(window, fs / "W101.yml")
    _icd_change(fs)
    update = _library(window).show_project_update()
    assert update is not None
    count = window.store.undo_stack.count()
    assert update.update_ticked() == ["W101", "W102"]
    assert window.store.doc.connectors["OBC_J1"]["pn"] == "FS-DS09-G"
    assert window.store.undo_stack.count() == count + 1
    assert window.store.is_saved
    assert "pn: FS-DS09-G" in (fs / "W101.yml").read_text(encoding="utf-8")
    window.store.undo_stack.undo()
    assert window.store.doc.connectors["OBC_J1"]["pn"] == "FS-DS09-F"


def test_the_open_harness_with_unsaved_edits_is_skipped(window: MainWindow, fs: Path) -> None:
    _open(window, fs / "W101.yml")
    window.store.apply("name", lambda doc: doc.set_signal("OBC_J1", "2", "SPARE_2"))
    _icd_change(fs)
    before = (fs / "W101.yml").read_bytes()
    library = _library(window)
    assert "W101 OBC_J1 (library changed)" in library.used.text()
    update = library.show_project_update()
    assert update is not None
    assert _rows(update)["W101"] == (False, False, S.UPDATE_PROJECT_UNSAVED)
    update.set_ticked("W101", True)  # cannot be ticked
    assert update.ticked() == ["W102"]
    assert update.update_ticked() == ["W102"]
    assert (fs / "W101.yml").read_bytes() == before
    assert window.store.doc.connectors["OBC_J1"]["pn"] == "FS-DS09-F"


def test_nothing_to_update_says_so(window: MainWindow, fs: Path) -> None:
    _open(window, fs / "W104.yml")
    update = _library(window).show_project_update()
    assert update is not None
    assert update.harnesses.topLevelItemCount() == 0
    assert update.outcome.text() == S.UPDATE_PROJECT_NOTHING.format(folder="fs", entry="OBC:J1")
    assert not update.update_button.isEnabled()
