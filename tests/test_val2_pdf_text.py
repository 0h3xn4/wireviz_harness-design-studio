# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""VAL2-03 and VAL2-11: the texts of the harness PDF read as they are meant.

VAL2-03: an upright drawing on A4 got its BOM beside it in a column a few mm wide, whose words
and numbers were cut letter by letter ("1.5" over three lines, read as 1 or 5 m; validation part
2, Poppler pdftotext). A side where a table would cut is no option now: the table goes below the
drawing, or on a page of its own at the full width. All values are EXAMPLE data."""

from __future__ import annotations

from test_harness_pdf import Pdf, _frame, grey_png

from hds.harness_pdf import sheet_pdf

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
