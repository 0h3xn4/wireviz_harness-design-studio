# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""R142: the tick *Label list (.csv)* in File > Export… and File > Export project… (R-CLBL-16).

Human factors: the bench prints the labels of a harness on a label printer. Typed again from the
Labels sheet, a `J2` becomes a `J12` and a wrong label goes on a connector, a wrong mating at
integration. The tick writes the list the printer software imports; it is remembered, so a bench
that prints from it gets it every time; the window names the labels left out (not filled in) and
an old list that an export without the tick left in the folder.

All names are EXAMPLE values (the flatsat example, tests/fixtures/project), not a real design."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from hds.gui import export_dialog
from hds.gui import strings as S
from hds.gui.main_window import MainWindow
from hds.gui.pdf_option import LABELS_KEY, LabelsOption
from hds.gui.project_export_dialog import ProjectExportDialog
from hds.gui.recent import settings
from hds.project_export import export_item, list_project

ROOT = Path(__file__).resolve().parents[2]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"
PROJECT = ROOT / "tests" / "fixtures" / "project"
needs_dot = pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz dot is missing")
NAMES = ["W001.yml", "W002.yml", "W003.yml", "W004.yml"]


def test_the_export_window_has_the_remembered_tick(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder, ignore=shutil.ignore_patterns("inputs"))
    window.open_file(folder / "W201.yml")
    got: dict[str, object] = {}

    def fake(yml: Path, out: Path, **kwargs: object) -> export_dialog.ExportResult:
        got.update(kwargs)
        return export_dialog.ExportResult(out, yml.stem)

    monkeypatch.setattr(export_dialog, "export_harness", fake)
    monkeypatch.setattr(export_dialog.ExportDialog, "_open_errors", lambda self: 0)
    dialog = window.show_export()
    option = dialog.labels_option
    assert isinstance(option, LabelsOption)
    assert option.text() == S.EXPORT_LABELS and not option.isChecked()  # off at first
    assert "--labels" in option.toolTip() and "as text" in option.toolTip()  # HF9-14
    layout = dialog.box
    order = [layout.indexOf(w) for w in (dialog.overview_option, option, dialog.state)]
    assert order == sorted(order)  # under the overview tick
    dialog.folder.edit.setText(str(tmp_path / "out"))
    dialog.export(wait=True)
    assert got["labels"] is False
    option.setChecked(True)
    assert settings().value(LABELS_KEY) in (True, "true")
    dialog.export(wait=True)
    assert got["labels"] is True
    assert LabelsOption().isChecked()  # remembered for the next window


@needs_dot
def test_the_export_window_names_the_list_and_what_it_left_out(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import yaml

    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder, ignore=shutil.ignore_patterns("inputs"))
    meta = folder / "W201.meta.yaml"
    data = yaml.safe_load(meta.read_text(encoding="utf-8"))
    data["harness"].pop("label", None)
    meta.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    window.open_file(folder / "W201.yml")
    monkeypatch.setattr(export_dialog.ExportDialog, "_open_errors", lambda self: 0)
    dialog = window.show_export()
    out = tmp_path / "out"
    dialog.folder.edit.setText(str(out))
    dialog.labels_option.setChecked(True)
    result = dialog.export(wait=True)
    assert result is not None and result.labels is not None
    text = dialog.outcome.text()
    n = len(result.labels.rows)
    assert S.EXPORT_LABELS_DONE.format(name="W201.labels.csv", n=n, s="s") in text
    assert result.labels.note("W201.labels.csv") in text  # the harness label is not filled in
    dialog.labels_option.setChecked(False)
    again = dialog.export(wait=True)
    assert again is not None and again.old_labels and again.old_labels in dialog.outcome.text()


@pytest.fixture
def project(tmp_path: Path) -> Path:
    folder = tmp_path / "project"
    shutil.copytree(PROJECT, folder)
    listing = list_project(folder)
    for item in listing.items:  # every harness current, none with a label list
        export_item(item, config=listing.config)
    return folder


def _dialog(window: MainWindow, folder: Path) -> ProjectExportDialog:
    dialog = window.show_export_project()
    dialog._timer.stop()
    dialog.folder.edit.setText(str(folder))
    dialog._timer.stop()
    dialog.refresh(wait=True)
    return dialog


def _why(dialog: ProjectExportDialog, name: str) -> str:
    return dialog.table.item(NAMES.index(name), ProjectExportDialog.COL_WHY).text()


@needs_dot
def test_the_project_window_ticks_harnesses_without_a_list(
    window: MainWindow, project: Path
) -> None:
    dialog = _dialog(window, project)
    option = dialog.labels_option
    assert isinstance(option, LabelsOption) and option.text() == S.EXPORT_LABELS
    assert [i.file for i in dialog.chosen()] == []
    option.setChecked(True)
    assert [i.file for i in dialog.chosen()] == NAMES
    assert _why(dialog, "W001.yml") == S.PEXP_NO_LABELS
    why = S.PEXP_LACKS_WHAT.format(what="label list")
    assert S.PEXP_LACKS.format(n=4, es="es", are="are", why=why) in dialog.outcome.text()
    dialog.pdf_option.tick.setChecked(True)
    dialog.overview_option.tick.setChecked(True)
    assert _why(dialog, "W001.yml") == f"{S.PEXP_NO_PDF}; {S.PEXP_NO_OVERVIEW}; {S.PEXP_NO_LABELS}"
    what = "PDF for print, connection overview or label list"
    assert S.PEXP_LACKS_WHAT.format(what=what) in dialog.outcome.text()
    dialog.pdf_option.tick.setChecked(False)
    dialog.overview_option.tick.setChecked(False)
    done = dialog.export(wait=True)
    assert done is not None and len(done) == 4
    assert all((project / n.replace(".yml", ".labels.csv")).is_file() for n in NAMES)
    dialog.refresh(wait=True)
    assert [i.file for i in dialog.chosen()] == []  # each has its list now


def test_the_whys_of_one_and_two_ticks_read_as_before() -> None:
    """The why of one or two ticks keeps the words of R121."""
    names = S.PEXP_LACKS_NAMES
    both = "the last export wrote no PDF for print or connection overview"
    assert S.PEXP_LACKS_WHAT.format(what=" or ".join(names[:2])) == both
    assert S.PEXP_LACKS_WHAT.format(what=names[0]) == "the last export wrote no PDF for print"


@needs_dot
def test_the_project_window_names_left_out_labels_and_an_old_list(
    window: MainWindow, project: Path
) -> None:
    """LBL-02: Export project shows what Export shows: the list with its count, the labels it left
    out, and the old list it renamed (R-CLBL-18)."""
    dialog = _dialog(window, project)
    dialog.labels_option.setChecked(True)
    done = dialog.export(wait=True)
    assert done is not None
    text = dialog.summary.toPlainText()
    for d in done:
        assert d.result is not None and d.result.labels is not None
        n = len(d.result.labels.rows)
        assert f"label list {n} label" in text
        note = d.result.labels.note(f"{d.item.stem}.labels.csv")
        if note:
            assert note in text
    yml = project / "W001.yml"
    yml.write_text(yml.read_text(encoding="utf-8") + "# changed\n", encoding="utf-8")
    dialog.labels_option.setChecked(False)
    dialog.refresh(wait=True)
    dialog.set_ticked(["W001.yml"])
    again = dialog.export(wait=True)
    assert again is not None
    result = again[0].result
    assert result is not None and result.old_labels
    assert result.old_labels in dialog.summary.toPlainText()
    # the old list stays (D3) and W001 is not called current beside it (HF9-06)
    assert (project / "W001.labels.csv").is_file()
    assert "W001.yml" in [i.file for i in dialog.chosen()]
    assert "old: W001.labels.csv" in _why(dialog, "W001.yml")
    assert S.PEXP_ALL_CURRENT.format(total=4, es="es") not in dialog.outcome.text()
