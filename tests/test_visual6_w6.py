# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Visual audit 6, batch W6: what the circled number of the connection overview counts
(VIS6-04, decision D1).

The circled number of a box is the No. of its connector type in the list *used Connectors* of
the harness plan (R100/R102: the item of the AIT template), not the BOM Id of the PDF for print
that goes out with it: W201 SAS_OUT is ③ on the overview and Id 2 in the BOM. The numbering
stays; the legend now says what the number is. EXAMPLE data (the flatsat example)."""

from __future__ import annotations

from pathlib import Path

from hds.adapter import load_harness
from hds.block_outputs import Text, text_width
from hds.overview import ITEM_NOTE, item_note, overview
from hds.overview_pdf import page_drawing

FLATSAT = Path(__file__).resolve().parents[1] / "src" / "hds" / "examples" / "flatsat"


def _texts(name: str) -> str:
    """The texts of the A3 overview page of harness `name`, one after the other (a legend line
    may wrap over two lines of the legend)."""
    view = load_harness(FLATSAT / f"{name}.yml", None, FLATSAT / "config")
    d, _scale = page_drawing(overview(view), "A3")
    texts = [s for s in d.shapes if isinstance(s, Text)]
    assert all(s.x + text_width(s.text, s.size) <= d.width + 1e-6 for s in texts)
    return " ".join(s.text for s in texts)


def test_the_legend_says_what_the_circled_number_counts() -> None:
    view = load_harness(FLATSAT / "W201.yml", None, FLATSAT / "config")
    ov = overview(view)
    assert any(n.item is not None for n in ov.nodes)
    note = item_note(ov)
    assert note == ITEM_NOTE.format(plan="W201.ods")
    assert "not the BOM Id" in note and "used Connectors" in note
    assert note in _texts("W201")


def test_every_flatsat_overview_with_numbers_has_the_line() -> None:
    for path in sorted(FLATSAT.glob("W*.yml")):
        view = load_harness(path, None, FLATSAT / "config")
        ov = overview(view)
        has = any(n.item is not None for n in ov.nodes)
        assert (item_note(ov) is not None) == has, path.stem
        if has:
            assert item_note(ov) in _texts(path.stem), path.stem
