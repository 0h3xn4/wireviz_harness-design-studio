# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The tick *Connection overview (PDF)* with its paper in File > Export project… (roadmap R121),
as in File > Export… (R102, R116) and `export --project --overview-pdf --paper`. Human factors:
the person exports the whole project for the cable maker and takes it that the overview PDFs
went with it, as from one harness; the bench then works from the WireViz drawing alone. So a
current harness whose last export wrote no overview (or no PDF for print, when that is ticked)
is ticked too and says why.

All values are EXAMPLE data (tests/fixtures/project), not a real design."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import pytest

from hds.gui import project_export_dialog as module
from hds.gui import strings as S
from hds.gui.main_window import MainWindow
from hds.gui.pdf_option import OVERVIEW_PAPER_KEY, OverviewOption
from hds.gui.project_export_dialog import ProjectExportDialog
from hds.gui.recent import settings
from hds.project_export import export_item, list_project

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


def test_the_window_has_the_overview_tick_with_its_paper(window: MainWindow) -> None:
    """Fails before R121: the Export project window had the PDF for print only."""
    settings().setValue(OVERVIEW_PAPER_KEY, "A2")  # the paper chosen in the Export window
    dialog = window.show_export_project()
    option = dialog.overview_option
    assert isinstance(option, OverviewOption)
    assert option.tick.text() == S.EXPORT_OVERVIEW
    assert not option.pdf  # the tick is off when the window opens, as in Export
    assert option.paper == "A2"  # one remembered paper for both windows
    option.paper_box.setCurrentText("A1")
    assert settings().value(OVERVIEW_PAPER_KEY) == "A1"
    layout = dialog.box
    order = [layout.indexOf(w) for w in (dialog.table, dialog.pdf_option, option, dialog.outcome)]
    assert order == sorted(order)  # under the PDF for print, above the result line


@needs_dot
def test_current_harnesses_without_an_overview_are_ticked_and_say_why(
    window: MainWindow, project: Path
) -> None:
    dialog = _dialog(window, project)
    assert _ticked(dialog) == []
    assert S.PEXP_ALL_CURRENT.format(total=4, es="es") in dialog.outcome.text()
    dialog.overview_option.tick.setChecked(True)
    assert _ticked(dialog) == NAMES
    assert _why(dialog, "W001.yml") == S.PEXP_NO_OVERVIEW
    line = dialog.outcome.text()
    why = S.PEXP_LACKS_WHAT.format(what="connection overview")
    assert S.PEXP_LACKS.format(n=4, es="es", are="are", why=why) in line
    assert dialog.export_button.text() == "Export 4 harnesses"
    dialog.overview_option.tick.setChecked(False)
    assert _ticked(dialog) == []  # ticked only for the overview: unticked with it
    assert _why(dialog, "W001.yml") == ""
    assert "ticked too" not in dialog.outcome.text()


@needs_dot
def test_the_person_s_own_ticks_stay_when_a_pdf_tick_changes(
    window: MainWindow, project: Path
) -> None:
    (project / "W002.yml").write_text(
        (project / "W002.yml").read_text(encoding="utf-8") + "# changed\n", encoding="utf-8"
    )
    dialog = _dialog(window, project)
    assert _ticked(dialog) == ["W002.yml"]
    dialog.set_ticked([])  # the person unticks the stale one
    dialog.pdf_option.tick.setChecked(True)
    assert _ticked(dialog) == ["W001.yml", "W003.yml", "W004.yml"]  # stale W002 stays unticked
    assert _why(dialog, "W003.yml") == S.PEXP_NO_PDF
    dialog.overview_option.tick.setChecked(True)
    assert _why(dialog, "W003.yml") == f"{S.PEXP_NO_PDF}; {S.PEXP_NO_OVERVIEW}"
    assert "the last export wrote no PDF for print or connection overview" in dialog.outcome.text()
    dialog.set_ticked(["W001.yml", "W002.yml", "W003.yml", "W004.yml"])
    dialog.pdf_option.tick.setChecked(False)
    assert _ticked(dialog) == NAMES  # still asked for the overview; W002 ticked by hand


@needs_dot
def test_the_export_writes_the_overview_on_its_paper(
    window: MainWindow, project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    dialog = _dialog(window, project)
    dialog.overview_option.tick.setChecked(True)
    dialog.overview_option.paper_box.setCurrentText("A4")
    got: list[dict[str, Any]] = []
    real = module.export_item

    def spy(item, **kw):  # type: ignore[no-untyped-def]
        got.append(kw)
        return real(item, **kw)

    monkeypatch.setattr(module, "export_item", spy)
    done = dialog.export(wait=True)
    assert done is not None and [d.item.file for d in done] == NAMES
    assert not any(d.failed for d in done)
    assert all(k["overview_pdf"] is True and k["overview_paper"] == "A4" for k in got)
    for name in NAMES:
        assert (project / f"{Path(name).stem}.overview.pdf").is_file()
    # listed again after the export: every overview is there now, nothing is ticked
    assert _ticked(dialog) == []
    assert _why(dialog, "W001.yml") == ""
    dialog.overview_option.tick.setChecked(False)
    dialog.overview_option.tick.setChecked(True)
    assert _ticked(dialog) == []  # the overviews are in the provenance files now
