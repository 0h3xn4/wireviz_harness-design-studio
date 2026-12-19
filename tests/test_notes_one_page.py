# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The Notes sheet of the plan prints on one A4 page when it is only a little taller than a page
(R116, the rest of visual audit 4 VIS4-18): the flatsat W104 legend ran its last lines onto a
second page. It shrinks down to 80 % at most; a longer sheet stays one page wide and takes the
pages it needs. The independent check of the plan accepts that scale. EXAMPLE data only."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from hds.adapter import load_harness
from hds.ods import verify_plan, write_plan
from hds.ods.fit import height_mm
from hds.ods.layout53 import (
    NOTES_LEAST_SCALE,
    PORTRAIT_HEIGHT_MM,
    front_sheets,
    one_page_scale,
    portrait_scale,
)
from hds.ods.odf import Cell, Style

FLATSAT = Path(__file__).resolve().parents[1] / "src" / "hds" / "examples" / "flatsat"
WIDTHS = (6.0, 120.0, 40.0)


def _rows(n: int) -> list[list[Cell | None]]:
    return [[None, Cell(f"line {k}", Style())] for k in range(n)]


def _tall(n: int) -> float:
    return n * height_mm(1)


def test_a_short_sheet_prints_one_page_wide_at_its_width_scale() -> None:
    assert one_page_scale(_rows(10), WIDTHS, ()) == portrait_scale(WIDTHS) == 100


def test_a_sheet_a_little_taller_than_a_page_shrinks_onto_one_page() -> None:
    n = int(PORTRAIT_HEIGHT_MM / height_mm(1) * 1.1)  # 10 % too tall
    scale = one_page_scale(_rows(n), WIDTHS, ())
    assert NOTES_LEAST_SCALE <= scale < 100
    assert _tall(n) * scale / 100 <= PORTRAIT_HEIGHT_MM


def test_a_much_longer_sheet_keeps_its_width_scale_and_takes_more_pages() -> None:
    n = int(PORTRAIT_HEIGHT_MM / height_mm(1) * 2)  # two pages: shrinking would be unreadable
    assert one_page_scale(_rows(n), WIDTHS, ()) == 100


def test_stored_heights_of_wrapped_rows_count() -> None:
    rows = _rows(3)
    assert one_page_scale(rows, WIDTHS, (0.0, 0.0, 0.0)) == 100
    tall = (PORTRAIT_HEIGHT_MM * 1.05, 0.0, 0.0)
    assert NOTES_LEAST_SCALE <= one_page_scale(rows, WIDTHS, tall) < 100


@pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz dot is missing")
def test_the_flatsat_w104_notes_print_on_one_page_and_the_check_accepts_it(
    tmp_path: Path,
) -> None:
    """Fails before R116: the Notes sheet of W104 printed at 100 % and its legend ran onto a
    second page (VIS4-18 rest)."""
    view = load_harness(FLATSAT / "W104.yml", None, FLATSAT / "config")
    sheet = next(s for s, _o in front_sheets(view) if s.name == "Notes")
    assert not sheet.page.landscape
    assert NOTES_LEAST_SCALE <= sheet.page.scale < portrait_scale(sheet.widths)
    out = write_plan(view, tmp_path / "W104.ods")
    assert verify_plan(out, view) == []
