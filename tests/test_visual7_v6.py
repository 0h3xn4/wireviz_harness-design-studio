# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Visual audit 7, batch V6: the connection overview PDF. The signal names under each line print
at least 2 mm high on every sheet (VIS7-12, decision D3), and the legend line on the circled
number names the plan list in quotes (VIS7-13).

All values are EXAMPLE data (the flatsat example)."""

from __future__ import annotations

from pathlib import Path

import pytest

from hds.adapter import load_harness
from hds.block_outputs import PDF_DPI, Rect, Text, cap_height
from hds.overview import SUB_SIZE, item_note, layout, overview
from hds.overview_pdf import SUB_MIN_MM, page_drawing

FLATSAT = Path(__file__).resolve().parents[1] / "src" / "hds" / "examples" / "flatsat"
HARNESSES = ("W101", "W104", "W201", "W203")


def _overview(name: str):  # type: ignore[no-untyped-def]
    return overview(load_harness(FLATSAT / f"{name}.yml", None, FLATSAT / "config"))


def _mm(size: float, scale: float) -> float:
    return cap_height(size) * scale / PDF_DPI * 25.4


@pytest.mark.parametrize("paper", ["A4", "A3"])
@pytest.mark.parametrize("name", HARNESSES)
def test_the_signals_under_a_line_print_at_least_2_mm(name: str, paper: str) -> None:
    """VIS7-12: on A4 the signals of W101 and W104 printed with capitals of about 1.5 mm."""
    ov = _overview(name)
    d, scale = page_drawing(ov, paper, "Connection overview")
    subs = {g.sub for g in ov.groups if g.sub}
    sizes = [s.size for s in d.shapes if isinstance(s, Text) and s.text in subs]
    assert sizes
    assert min(_mm(size, scale) for size in sizes) >= SUB_MIN_MM - 0.01


@pytest.mark.parametrize("paper", ["A4", "A3"])
@pytest.mark.parametrize("name", HARNESSES)
def test_larger_signals_keep_their_labels_apart(name: str, paper: str) -> None:
    """VIS7-12: the larger signals get their room; no two label backgrounds overlap."""
    d, _scale = page_drawing(_overview(name), paper, "Connection overview")
    backs = [s for s in d.shapes if isinstance(s, Rect) and (s.key or "").startswith("group:")]
    for i, a in enumerate(backs):
        for b in backs[i + 1 :]:
            apart = (
                a.x + a.width <= b.x
                or b.x + b.width <= a.x
                or a.y + a.height <= b.y
                or b.y + b.height <= a.y
            )
            assert apart, (name, paper, a, b)


def test_the_screen_layout_keeps_its_sizes() -> None:
    """VIS7-12: only the PDF page grows its signals; the Workbench view keeps SUB_SIZE."""
    lay = layout(_overview("W101"))
    assert lay.sub_size == SUB_SIZE


def test_the_circled_number_note_names_the_list_in_quotes() -> None:
    """VIS7-13: "No. of the connector type in the list used Connectors of the harness plan
    W201.ods" read garbled."""
    note = item_note(_overview("W201"))
    assert note == (
        'number in a circle = No. in the list "used Connectors" of the harness plan W201.ods '
        "(not the BOM Id of the PDF for print)"
    )
