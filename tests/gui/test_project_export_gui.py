# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""File > Export project… (roadmap R88, `hds.gui.project_export_dialog`): the harnesses of a
folder with the state of their outputs, the stale ones ticked, one summary at the end; open
harnesses with unsaved changes are skipped and named; changed outputs and filled-in plans are
replaced only after one question (HF3-04, HF4-01).

All values are EXAMPLE data (tests/fixtures/project), not a real design."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from PySide6.QtCore import Qt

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


def _dialog(window: MainWindow, folder: Path) -> ProjectExportDialog:
    dialog = window.show_export_project()
    dialog._timer.stop()
    dialog.folder.edit.setText(str(folder))
    dialog._timer.stop()
    dialog.refresh(wait=True)
    return dialog


def _ticked(dialog: ProjectExportDialog) -> list[str]:
    return [i.file for i in dialog.chosen()]


def test_the_file_menu_entry(window: MainWindow) -> None:
    act = window.actions_["export_project"]
    assert act.text() == "Export project…"
    assert act.isEnabled()  # with the empty workspace too: it reads a folder
    act.trigger()
    dialog = window.dialogs["export_project"]
    assert isinstance(dialog, ProjectExportDialog)
    assert dialog.isVisible() and not dialog.isModal()
    assert dialog.folder.edit.text() == ""
    assert not dialog.export_button.isEnabled()


@needs_dot
def test_the_stale_harnesses_are_ticked_and_exported(window: MainWindow, project: Path) -> None:
    _export_all(project)
    (project / "W002.yml").write_text(
        (project / "W002.yml").read_text(encoding="utf-8") + "# changed\n", encoding="utf-8"
    )
    dialog = _dialog(window, project)
    assert dialog.table.rowCount() == 4
    assert [dialog.table.item(n, 0).text() for n in range(4)] == NAMES
    assert _ticked(dialog) == ["W002.yml"]
    assert dialog.table.item(1, 1).text() == "stale"
    assert dialog.export_button.text() == "Export 1 harness"
    stamp = (project / "W001.svg").stat().st_mtime_ns
    messages: list[str] = []
    window.store.message.connect(messages.append)
    done = dialog.export(wait=True)
    assert done is not None and [d.item.file for d in done] == ["W002.yml"]
    assert (project / "W001.svg").stat().st_mtime_ns == stamp  # current: not written again
    lines = dialog.summary.toPlainText().splitlines()
    assert "W001.yml: current, skipped" in lines
    assert any(line.startswith("W002.yml: wrote ") for line in lines)
    assert lines[0].startswith("W002.yml: wrote ")  # what was written before the skipped
    summary = messages[-1]
    assert summary.startswith("Exported 1 of 4 harnesses; 3 current, skipped")
    assert dialog.outcome.text().startswith(summary)  # above the list, also after it is read again
    assert _ticked(dialog) == []  # listed again after the export: all current now
    assert dialog.table.item(1, 1).text() == "current"


@needs_dot
def test_an_unsaved_open_harness_is_skipped_and_named(window: MainWindow, project: Path) -> None:
    assert window.open_file(project / "W001.yml")
    assert window.store.apply("change", lambda doc: doc.add_splice("S9", "solder") or True)
    dialog = window.show_export_project()
    assert dialog.folder.folder() == project  # the folder of the open harness
    dialog._timer.stop()
    dialog.refresh(wait=True)
    row = NAMES.index("W001.yml")
    cell = dialog.table.item(row, 0)
    assert not (cell.flags() & Qt.ItemFlag.ItemIsUserCheckable)
    assert dialog.table.item(row, 1).text() == S.PEXP_STATE_UNSAVED
    assert S.PEXP_UNSAVED.format(name="W001.yml") in dialog.outcome.text()
    assert _ticked(dialog) == ["W002.yml", "W003.yml", "W004.yml"]  # never exported
    dialog.set_ticked(["W003.yml"])
    dialog.export(wait=True)
    assert not (project / "W001.svg").exists()
    lines = dialog.summary.toPlainText().splitlines()
    assert lines[0] == S.PEXP_UNSAVED_LINE.format(name="W001.yml")
    # the result line counts; the names are in the summary box (VIS3-05)
    assert "1 not exported, unsaved changes;" in dialog.outcome.text()
    assert "2 not chosen" in dialog.outcome.text()
    assert "W002.yml" not in dialog.outcome.text()
    assert "W001.yml" in dialog.summary.toPlainText()
    assert S.PEXP_NEED_AGAIN.format(n=2, need="need") in dialog.outcome.text()  # ticked again
    assert "are ticked." not in dialog.outcome.text()


@needs_dot
def test_a_filled_in_plan_is_replaced_only_after_the_question(
    window: MainWindow, project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _export_all(project)
    (project / "W003.svg").write_text("<svg/>", encoding="utf-8")  # changed by hand
    dialog = _dialog(window, project)
    assert _ticked(dialog) == ["W003.yml"]
    asked: list[list[str]] = []

    def answer(choice: str):  # type: ignore[no-untyped-def]
        def ask(items):  # type: ignore[no-untyped-def]
            asked.append([i.file for i in items])
            return choice

        return ask

    monkeypatch.setattr(dialog, "ask_replace", answer("cancel"))
    assert dialog.export(wait=True) is None
    assert asked == [["W003.yml"]]
    assert dialog.outcome.text() == S.PEXP_CANCELLED
    assert (project / "W003.svg").read_text(encoding="utf-8") == "<svg/>"
    monkeypatch.setattr(dialog, "ask_replace", answer("others"))
    dialog.set_ticked(["W003.yml", "W004.yml"])
    done = dialog.export(wait=True)
    assert done is not None and [d.item.file for d in done] == ["W004.yml"]
    assert (project / "W003.svg").read_text(encoding="utf-8") == "<svg/>"
    monkeypatch.setattr(dialog, "ask_replace", answer("replace"))
    dialog.set_ticked(["W003.yml"])
    done = dialog.export(wait=True)
    assert done is not None and not done[0].failed
    assert (project / "W003.svg").read_text(encoding="utf-8") != "<svg/>"


def test_a_folder_without_harnesses_says_why(window: MainWindow, tmp_path: Path) -> None:
    dialog = _dialog(window, tmp_path)
    assert dialog.table.rowCount() == 0
    assert "There is no .yml file" in dialog.outcome.text()
    assert not dialog.export_button.isEnabled()


# ---- visual audit 3, batch X3 ----------------------------------------------------------------
@needs_dot
def test_rows_that_will_ask_are_marked_and_the_root_folder_is_named(
    window: MainWindow, project: Path
) -> None:
    """VIS3-17: a guarded row has the warning icon and says why; "." reads "(project folder)";
    VIS3-16: "Export 1 harness", not "harness(es)"."""
    _export_all(project)
    (project / "W003.svg").write_text("<svg/>", encoding="utf-8")  # changed by hand
    dialog = _dialog(window, project)
    row = NAMES.index("W003.yml")
    state = dialog.table.item(row, ProjectExportDialog.COL_STATE)
    assert not state.icon().isNull()
    assert S.PEXP_GUARDED_TIP in state.toolTip()
    other = dialog.table.item(NAMES.index("W001.yml"), ProjectExportDialog.COL_STATE)
    assert other.icon().isNull()
    folder = dialog.table.item(row, ProjectExportDialog.COL_FOLDER)
    assert folder.text() == S.PEXP_ROOT
    assert dialog.export_button.text() == "Export 1 harness"
    assert "(es)" not in dialog.outcome.text() and "is not current and is ticked" in (
        dialog.outcome.text()
    )


@needs_dot
def test_the_window_fits_its_rows_and_never_lays_text_over_the_list(
    window: MainWindow, project: Path
) -> None:
    """VIS3-04: the list shows all its rows; VIS3-03: after an export the window cannot be made
    so low that the result line or the summary box lies over the list."""
    dialog = _dialog(window, project)
    table = dialog.table
    last = table.visualItemRect(table.item(table.rowCount() - 1, 0))
    assert table.viewport().rect().contains(last)  # every row shows without scrolling
    dialog.set_ticked(["W001.yml"])
    dialog.export(wait=True)
    dialog.resize(dialog.width(), 100)  # as low as the person can drag it
    for _ in range(3):
        window.repaint()
    from PySide6.QtWidgets import QApplication

    QApplication.processEvents()
    geo = [w.geometry() for w in (table, dialog.outcome, dialog.summary, dialog.export_button)]
    for i, a in enumerate(geo):
        for b in geo[i + 1 :]:
            assert not a.intersects(b)
    assert dialog.summary.height() < dialog.summary.fontMetrics().lineSpacing() * 8
