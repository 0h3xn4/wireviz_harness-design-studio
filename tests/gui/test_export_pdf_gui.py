# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The tick *PDF for print* of the Export and Export project windows (roadmap R91): off by
default, it writes `<harness>.pdf` on the chosen paper and says its pages and smallest text; the
choice is remembered for the next time (QSettings)."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from hds.gui import strings as S
from hds.gui.main_window import MainWindow
from hds.gui.pdf_option import PAPER_KEY, PDF_KEY, PdfOption
from hds.gui.recent import settings

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
needs_dot = pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz dot is missing")


def _bench(folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    for name in ("bench.yml", "bench.meta.yaml"):
        shutil.copy(FIXTURES / name, folder / name)
    return folder / "bench.yml"


def test_the_tick_is_off_by_default_and_remembered(qtbot: object) -> None:
    first = PdfOption()
    assert not first.pdf and first.paper == "A3"
    assert first.tick.text() == S.EXPORT_PDF
    first.tick.setChecked(True)
    first.paper_box.setCurrentText("A4")
    assert settings().value(PDF_KEY) in (True, "true") and settings().value(PAPER_KEY) == "A4"
    again = PdfOption()
    assert again.pdf and again.paper == "A4"
    assert [again.paper_box.itemText(i) for i in range(again.paper_box.count())] == [
        "A0",
        "A1",
        "A2",
        "A3",
        "A4",
    ]  # A1 and A0 for a drawing of many wires (R104 TPL-17)


@needs_dot
def test_the_export_window_writes_the_pdf_when_ticked(window: MainWindow, tmp_path: Path) -> None:
    window.open_file(_bench(tmp_path / "h"))
    dialog = window.show_export()
    dialog.folder.edit.setText(str(tmp_path / "out"))
    assert not dialog.pdf_option.pdf
    result = dialog.export(wait=True)
    assert result is not None and result.sheet is None
    assert not (tmp_path / "out" / "bench.pdf").exists()
    dialog.pdf_option.tick.setChecked(True)
    dialog.pdf_option.paper_box.setCurrentText("A4")
    result = dialog.export(wait=True)
    assert result is not None and result.sheet is not None
    assert (tmp_path / "out" / "bench.pdf").is_file() and result.sheet.paper == "A4"
    text = dialog.outcome.text()
    assert "PDF for print: bench.pdf, A4 " in text and "smallest text" in text
    assert "% of its natural size" in text  # how far the drawing was shrunk (VIS4-01)


@needs_dot
def test_the_project_export_window_has_the_tick(window: MainWindow, tmp_path: Path) -> None:
    _bench(tmp_path / "p")
    dialog = window.show_export_project()
    assert isinstance(dialog.pdf_option, PdfOption) and not dialog.pdf_option.pdf
