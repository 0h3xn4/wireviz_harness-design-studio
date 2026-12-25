# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""R161 check pass, batch G6: the plan sheets on paper (W201 of the flatsat, printed with
LibreOffice in the check pass).

- CHK-C01: the text cells of Production, Pinout, Review, Test, Workmanship, Requirements and
  Provenance were cut at the edge of their column (`S1.OUT1 (spl`, `EX-CRIMP-20 w`). Every text
  cell of a body wraps now, its row has its height, and a column grows to its longest word (a
  label or a part number does not break), so nothing is cut.
- CHK-C02: the note line and the band rows ran off the page; they span the table and wrap.
- CHK-C03: the far connector heads of the Pin matrix were cut; they wrap, and the heading row
  has the height of its tallest heading.
- CHK-C04: the bordered cells had no padding (`2500|S1` read as `2500S1`)."""

from __future__ import annotations

from pathlib import Path

import pytest

from hds.adapter import load_harness
from hds.ods import verify_plan, write_plan
from hds.ods.fit import CELL_PAD_MM, PADDING_MM, text_mm, word_mm
from hds.ods.odf import Cell, Sheet
from hds.ods.plan import BAND, CELL, FAR, FILL, HEAD, NOTE, WIDEN_MAX_MM, plan_workbook
from hds.ods.plan.base import colour_style

FLATSAT = Path(__file__).resolve().parents[1] / "src" / "hds" / "examples" / "flatsat"
SHEETS = (
    "Production", "Pin matrix", "Cut list", "BOM", "Budget", "Pinout", "Labels", "Test",
    "Workmanship", "Requirements", "Review", "Provenance", "Start here",
)  # fmt: skip


@pytest.fixture(scope="module")
def sheets() -> dict[str, Sheet]:
    wb = plan_workbook(load_harness(FLATSAT / "W201.yml"))
    return {s.name: s for s in wb.sheets if s.name in SHEETS}


def _cells(sheet: Sheet) -> list[tuple[int, int, Cell]]:
    return [
        (r, c, cell)
        for r, row in enumerate(sheet.rows)
        for c, cell in enumerate(row)
        if cell is not None and isinstance(cell.value, str) and cell.value
    ]


def test_no_text_is_cut_at_the_edge_of_its_column(sheets: dict[str, Sheet]) -> None:
    for name, sheet in sheets.items():
        for r, c, cell in _cells(sheet):
            if r == 0:  # the title runs on over the empty cells after it
                continue
            width = sum(sheet.widths[c : c + cell.span])
            pad = 2 * cell.style.padding_mm
            if cell.style.wrap:
                longest = max(word_mm(w, cell.style.bold) for w in cell.value.split())
                assert longest + pad <= width + 0.01 or width >= WIDEN_MAX_MM, (
                    f"{name} {r + 1}/{c + 1}: the word of {cell.value!r} breaks in {width} mm"
                )
            elif cell.style.border:  # a plain label runs on over the empty cell after it
                need = text_mm(cell.value, cell.style.bold) + PADDING_MM + pad
                assert need <= width + 0.01, f"{name} {r + 1}/{c + 1}: {cell.value!r} is cut"


def test_wrapped_rows_have_their_height(sheets: dict[str, Sheet]) -> None:
    production = sheets["Production"]
    tall = [h for h in production.heights if h]
    assert tall, "a row of wrapped cells has its height stored"
    pinout = sheets["Pinout"]
    long = [
        r for r, row in enumerate(pinout.rows) for cell in row
        if cell is not None and cell.value == "Solar array section input, contact 2"
    ]  # fmt: skip
    assert long and all(pinout.heights[r] > 4.6 for r in long)  # two lines, not one


def test_the_note_and_the_bands_span_the_table(sheets: dict[str, Sheet]) -> None:
    production = sheets["Production"]
    note = production.rows[1][0]
    assert note is not None and note.style == NOTE and note.style.wrap
    assert note.span == len(production.widths)
    bands = [row[0] for row in production.rows if len(row) == 1 and row[0] is not None]
    bands = [b for b in bands if b.style == BAND]
    assert bands and all(b.span == len(production.widths) and b.style.wrap for b in bands)
    not_connected = [row[-1] for row in production.rows if row and row[-1] is not None]
    run_on = [c for c in not_connected if c.value == "not connected"]
    assert run_on and all(c.span > 1 for c in run_on)  # not cut by the grid lines after it


def test_the_far_heads_of_the_pin_matrix_wrap(sheets: dict[str, Sheet]) -> None:
    matrix = sheets["Pin matrix"]
    far = [cell for _, _, cell in _cells(matrix) if cell.style == FAR]
    assert far and all(cell.style.wrap for cell in far)
    head_row = next(r for r, row in enumerate(matrix.rows) if row and row[0] == Cell("Pin", HEAD))
    assert matrix.heights[head_row] > 4.6  # "Length [mm] (end to end)" takes its lines


def test_the_bordered_cells_keep_their_padding() -> None:
    for style in (CELL, FILL, HEAD, FAR, colour_style("RD")):
        assert style.padding_mm == CELL_PAD_MM


def test_the_plan_check_passes_and_the_print_holds(tmp_path: Path) -> None:
    view = load_harness(FLATSAT / "W201.yml")
    out = write_plan(view, tmp_path / "W201.ods")
    assert verify_plan(out, view) == []
