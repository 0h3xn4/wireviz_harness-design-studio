# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""VAL2-03 and VAL2-11: the texts of the harness PDF read as they are meant.

VAL2-03: an upright drawing on A4 got its BOM beside it in a column a few mm wide, whose words
and numbers were cut letter by letter ("1.5" over three lines, read as 1 or 5 m; validation part
2, Poppler pdftotext). A side where a table would cut is no option now: the table goes below the
drawing, or on a page of its own at the full width.

VAL2-11: the figure beside the scale of the drawing is the height of the drawing's text, not the
title frame's 2.5 mm. All values are EXAMPLE data."""

from __future__ import annotations

from pathlib import Path

import pytest
from test_harness_pdf import Pdf, _frame, grey_png

from hds.harness_pdf import percent, sheet_pdf, write_sheet
from hds.print_sheet import mm

BOM = [
    ["Id", "Description", "Qty", "Unit", "Designators"],
    ["1", "Cable, 2 x 20 AWG", "1.5", "m", "W1"],
    ["2", "Connector, D-sub, female, 3 pins", "2", "", "J1, J2"],
]


def test_a_bom_beside_a_tall_drawing_never_cuts_a_number_or_a_word() -> None:
    # the upright drawing of validation part 2 (rankdir TB): 636 x 911 px, on A4 with a limit
    data, _, _ = sheet_pdf(grey_png((636, 911)), BOM, _frame(), "A4", min_text_mm=3.0)
    pdf = Pdf(data)
    texts = [t for page in range(len(pdf.pages)) for t in pdf.texts(page)]
    for cell in ("1.5", "Designators", "J1, J2", "Cable, 2 x 20 AWG"):
        assert cell in texts, (cell, texts)
    assert "." not in texts and "Cab" not in texts


def test_the_figure_beside_the_scale_is_the_text_of_the_drawing(tmp_path: Path) -> None:
    """VAL2-11: the figure beside "drawing 57 %" read 2.5 mm on every page, the fixed 7 pt of the
    title frame, so it never warned. Now it is the text of the drawing as it prints."""
    png = grey_png((1600, 800))  # 1200 x 600 pt at 96 dpi: 14 pt text
    done = write_sheet(tmp_path / "W9.pdf", png, BOM, _frame(), "A3", 14.0)
    assert done.drawing_mm is not None
    want = f"drawing text {done.drawing_mm:.1f} mm"
    assert done.drawing_mm == pytest.approx(mm(14.0 * done.scale))
    assert want in done.summary() and "smallest text" not in done.summary()
    page = Pdf((tmp_path / "W9.pdf").read_bytes()).text(0)
    assert f"drawing {percent(done.scale)} · {want}" in page
    assert "smallest text 2.5 mm" not in page
