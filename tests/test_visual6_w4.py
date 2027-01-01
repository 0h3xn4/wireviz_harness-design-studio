# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Visual audit 6, batch W4: the PDF for print (`export --pdf`).

- VIS6-07 (decision D2): a drawing split over several sheets gets the narrow title frame (more
  columns, a long value over two of them), so that on A4 the frame no longer takes a third of
  each sheet: W201 of the flatsat example was 6 A4 sheets.
- VIS6-18 (decision D3): one wording for the print scale in the title frame: "Print at 100 %
  (actual size) · drawing 58 % · smallest text 2.5 mm" (it said "at 100 %" beside a result line
  that said the drawing was at 57 %).
- VIS6-19 (decision D4): a drawing shrinks (never below the larger of the team limit and 3 mm of
  text) to keep the BOM and the leads table on sheet 1: W104 on A3 took a second sheet, 90 %
  empty, for six table rows.

All values are EXAMPLE data (the flatsat example)."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from test_harness_pdf import Pdf  # the reader of the PDF of the harness tests

from hds import export as ex
from hds.adapter import load_harness
from hds.harness_pdf import percent
from hds.print_sheet import (
    LEAST_TEXT_MM,
    drawing_size,
    mm,
    place_drawing,
    title_frame,
)

FLATSAT = Path(__file__).resolve().parents[1] / "src" / "hds" / "examples" / "flatsat"
needs_dot = pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz dot is missing")


@pytest.fixture(scope="module")
def flatsat(tmp_path_factory: pytest.TempPathFactory) -> Path:
    folder = tmp_path_factory.mktemp("w4") / "fs"
    shutil.copytree(FLATSAT, folder)
    return folder


def _export(folder: Path, name: str, paper: str) -> tuple[ex.ExportResult, Pdf]:
    out = folder / f"out-{name}-{paper}"
    result = ex.export_harness(
        folder / f"{name}.yml", out, config_dir=folder / "config", pdf=True, paper=paper
    )
    assert result.ok and result.sheet is not None
    return result, Pdf((out / f"{name}.pdf").read_bytes())


# ---- VIS6-07 ------------------------------------------------------------------------------------
@needs_dot
def test_w201_on_a4_takes_fewer_sheets_with_a_lower_title_frame(flatsat: Path) -> None:
    """VIS6-07: the A4 frame had two columns and six rows (65 mm of 190 mm) on each of the 6
    sheets of W201 (3 x 2 parts); a lower frame leaves room for the 118 mm drawing in one row:
    3 drawing sheets and the BOM on a fourth."""
    result, pdf = _export(flatsat, "W201", "A4")
    sheet = result.sheet
    assert sheet is not None
    assert sheet.drawing_sheets == 3 and sheet.down == 1, (sheet.across, sheet.down)
    assert sheet.pages <= 4, sheet.pages
    view = load_harness(flatsat / "W201.yml", config_dir=flatsat / "config")
    frame, _ = title_frame(view)
    size, dpi, font = drawing_size(view)
    placement = place_drawing("A4", frame, size, dpi, font, sheet.min_text_mm)
    assert placement.split
    assert mm(placement.layout.strip_h) <= 40.0
    # every field of the frame is printed whole (nothing cut with "…"), on every sheet
    for page in range(len(pdf.pages)):
        text = pdf.text(page)
        assert "…" not in text, text
        for name, value in frame.cells:
            assert value in text, (page, name, value)


@needs_dot
def test_a_drawing_on_one_sheet_keeps_its_frame(flatsat: Path) -> None:
    """The narrow frame is for a split drawing only: W101 on A3 keeps the frame it had."""
    view = load_harness(flatsat / "W101.yml", config_dir=flatsat / "config")
    frame, _ = title_frame(view)
    size, dpi, font = drawing_size(view)
    placement = place_drawing("A3", frame, size, dpi, font, 2.0)
    assert not placement.split and not placement.layout.narrow


# ---- VIS6-18 ------------------------------------------------------------------------------------
@needs_dot
def test_the_print_cell_says_actual_size_and_the_drawing_scale(flatsat: Path) -> None:
    result, pdf = _export(flatsat, "W201", "A3")
    sheet = result.sheet
    assert sheet is not None and sheet.pages == 1
    words = (
        f"Print at 100 % (actual size) · drawing {percent(sheet.scale)} · "
        f"drawing text {sheet.drawing_mm:.1f} mm"  # VAL2-11: the drawing's, not the frame's
    )
    assert words in pdf.text(0), pdf.text(0)
    assert "at 100 %;" not in pdf.text(0)


# ---- VIS6-19 ------------------------------------------------------------------------------------
@needs_dot
def test_the_tables_of_w104_stay_on_sheet_1_of_a3(flatsat: Path) -> None:
    """VIS6-19: the drawing at 95 % left 25 mm; the BOM (3 rows) and the leads table (3 rows)
    went to a second sheet, 90 % empty."""
    result, pdf = _export(flatsat, "W104", "A3")
    sheet = result.sheet
    assert sheet is not None
    assert sheet.pages == 1, (sheet.pages, sheet.scale)
    assert sheet.drawing_mm is not None
    assert sheet.drawing_mm >= max(LEAST_TEXT_MM, sheet.min_text_mm or 0.0) - 0.05
    text = pdf.text(0)
    assert "Qty" in text or "Id" in text  # the BOM is on page 1


@needs_dot
def test_the_team_limit_keeps_the_drawing_size_and_the_second_sheet(flatsat: Path) -> None:
    """The drawing never shrinks below the team limit: with `pdf_min_text_mm` at the text height
    the drawing has now, the tables go to sheet 2 as before."""
    plan = flatsat / "config" / "plan.json"
    before = plan.read_text(encoding="utf-8")
    try:
        import json

        data = json.loads(before)
        data["pdf_min_text_mm"] = 4.7
        plan.write_text(json.dumps(data), encoding="utf-8")
        result, _pdf = _export(flatsat, "W104", "A3")
    finally:
        plan.write_text(before, encoding="utf-8")
    sheet = result.sheet
    assert sheet is not None
    assert sheet.pages == 2
    assert sheet.drawing_mm is not None and sheet.drawing_mm >= 4.7 - 0.05
