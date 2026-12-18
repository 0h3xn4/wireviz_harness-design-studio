# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""HF4-01 in the Workbench: File > Project report… does not write over a report whose *Mate* or
*Chain test* sheet a person filled in without asking; Replace keeps the old file as
`<stem>.results-<date>.ods`.

All values are EXAMPLE data (the flatsat example), not a real design."""

from __future__ import annotations

import importlib.util
import shutil
from pathlib import Path

import pytest

from hds.example_copy import EXAMPLES
from hds.gui import strings as S
from hds.gui.main_window import MainWindow
from hds.gui.report_dialog import ProjectReportDialog
from hds.mate_sheet import bench_records

_SPEC = importlib.util.spec_from_file_location(
    "hf4_bench_sheets", Path(__file__).parents[1] / "test_hf4_bench_sheets.py"
)
assert _SPEC is not None and _SPEC.loader is not None
_HELPERS = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_HELPERS)
fill = _HELPERS.fill  # what a person does in LibreOffice: write one cell


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    root = tmp_path / "flatsat"
    shutil.copytree(EXAMPLES / "flatsat", root)
    return root


def _dialog(window: MainWindow, folder: Path) -> ProjectReportDialog:
    dialog = window.show_project_report()
    dialog.folder.edit.setText(str(folder))
    return dialog


def test_report_asks_before_replacing_filled_in_bench_rows(
    window: MainWindow, flatsat: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    out = tmp_path / "report.ods"
    dialog = _dialog(window, flatsat)
    asked: list[str] = []
    monkeypatch.setattr(dialog, "confirm", lambda t, text, g: asked.append(text) or False)
    assert dialog.write(out, wait=True) == out
    assert asked == []  # a new file: no question
    fill(out, "Mate", "Measured", "27.9 V")
    before = out.read_bytes()
    assert dialog.write(out, wait=True) is None
    assert len(asked) == 1
    assert "report.ods holds 1 filled-in bench row(s)" in asked[0]
    assert "report.results-" in asked[0]
    assert dialog.outcome.text().replace("\u200b", "") == S.REPORT_CANCELLED
    assert out.read_bytes() == before
    assert not list(tmp_path.glob("report.results-*"))


def test_report_replace_keeps_a_copy(
    window: MainWindow, flatsat: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    out = tmp_path / "report.ods"
    dialog = _dialog(window, flatsat)
    assert dialog.write(out, wait=True) == out
    fill(out, "Mate", "Checked by", "AB")
    before = out.read_bytes()
    monkeypatch.setattr(dialog, "confirm", lambda *_a: True)
    assert dialog.write(out, wait=True) == out
    copies = list(tmp_path.glob("report.results-*.ods"))
    assert len(copies) == 1 and copies[0].read_bytes() == before
    assert bench_records(out) == 0
    assert f"Kept the old report as {copies[0].name}" in dialog.outcome.text().replace("\u200b", "")
