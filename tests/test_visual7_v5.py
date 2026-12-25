# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Visual audit 7, batch V5: the block diagram pictures. In a highlight picture the text of a
faint item stays readable on paper while its lines, fills and icons fade (VIS7-10, decision D1),
and a short link between two neighbour blocks keeps its line in sight, with its label tied to
it by a thin leader when the label had to go off the line (VIS7-11).

All values are EXAMPLE data (the example and the flatsat projects)."""

from __future__ import annotations

import math
import re
import shutil
from pathlib import Path

import pytest

from hds.block_outputs import (
    FAINT_PALE,
    FAINT_TEXT_CONTRAST,
    INK,
    LEADER_WIDTH,
    MUTED,
    PAPER,
    Faint,
    Line,
    Rect,
    Text,
    contrast,
    drawing,
    faint_text,
)
from hds.block_verify import link_status, verify
from hds.blocks.files import load_blocks
from hds.connection_list import load_views

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "tests" / "fixtures" / "blocks" / "example.highlight-power.svg"
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"


# ---- VIS7-10 ------------------------------------------------------------------------------------
@pytest.mark.parametrize("colour", [INK, MUTED, "#2f6fd0", "#c0392b", "#2b8a3e", "#868e96"])
def test_faint_text_keeps_its_contrast_on_paper(colour: str) -> None:
    """VIS7-10: "CAN bus: W104" printed at 1.7:1 on white, which a reviewer cannot read."""
    least = min(FAINT_TEXT_CONTRAST, contrast(colour, PAPER))  # never darker than it is
    assert contrast(faint_text(colour), PAPER) >= least - 0.01


def test_a_light_colour_and_a_word_stay() -> None:
    assert faint_text("#d0d0d0") == "#d0d0d0"  # lighter than the least already: as it is
    assert faint_text("none") == "none"
    assert contrast("#000000", "#ffffff") == pytest.approx(21.0)


def test_every_text_of_the_golden_highlight_picture_reads_at_3_to_1() -> None:
    """VIS7-10: in `example.highlight-power.svg` each text, faint or not, has at least 3:1
    against the paper."""
    svg = GOLDEN.read_text(encoding="utf-8")
    fills = re.findall(r'<text [^>]*fill="(#[0-9a-f]{6})"', svg)
    assert fills
    assert min(contrast(f, PAPER) for f in fills) >= 3.0


def test_lines_and_fills_of_faint_items_still_fade() -> None:
    """VIS7-10: only the text keeps its contrast; the strokes and fills fade as before."""
    folder = ROOT / "src" / "hds" / "examples" / "project"
    diagram = load_blocks(folder / "system.blocks.yaml")
    faint = Faint(frozenset(), "highlight: EXAMPLE", "EXAMPLE")  # every item faint
    d = drawing(diagram, None, None, None, faint)
    keys = faint.keys
    faded = [s for s in d.shapes if s.key is not None and s.key not in keys]
    assert faded
    for s in faded:
        if isinstance(s, Text):
            assert contrast(s.colour, PAPER) >= 3.0, s.text
    lines = [s for s in faded if isinstance(s, Line)]
    assert lines and all(contrast(s.colour, PAPER) < FAINT_TEXT_CONTRAST for s in lines)
    assert FAINT_PALE == 0.6


# ---- VIS7-11 ------------------------------------------------------------------------------------
@pytest.fixture(scope="module")
def flatsat_drawing(tmp_path_factory: pytest.TempPathFactory):  # type: ignore[no-untyped-def]
    folder = tmp_path_factory.mktemp("v5") / "flatsat"
    shutil.copytree(FLATSAT, folder)
    diagram = load_blocks(folder / "system.blocks.yaml")
    return drawing(diagram, link_status(verify(diagram, load_views(folder))))


def _line_of(d, key: str) -> Line:  # type: ignore[no-untyped-def]
    return next(
        s for s in d.shapes if isinstance(s, Line) and s.key == key and s.width > LEADER_WIDTH
    )


def test_the_port_names_of_a_short_link_leave_its_line_in_sight(flatsat_drawing) -> None:  # type: ignore[no-untyped-def]
    """VIS7-11: the white backgrounds of "J1" and "OUT" covered the whole BOB-BATSIM line."""
    d = flatsat_drawing
    key = "interface:IF-13"
    line = _line_of(d, key)
    on_line = [s for s in d.shapes if isinstance(s, Text) and s.key == key and s.back == PAPER]
    names = [s for s in on_line if s.text in ("J1", "OUT")]
    assert names == []  # both names sit inside their blocks
    assert math.dist(line.points[0], line.points[-1]) > 0


def test_the_label_off_a_short_link_has_a_leader_to_it(flatsat_drawing) -> None:  # type: ignore[no-untyped-def]
    """VIS7-11: "Battery line: W202" floated 15 mm above the line, next to the label of the
    PCDU-BOB line; a thin line now ties it to its own line."""
    d = flatsat_drawing
    key = "interface:IF-13"
    line = _line_of(d, key)
    leaders = [
        s for s in d.shapes if isinstance(s, Line) and s.key == key and s.width == LEADER_WIDTH
    ]
    assert len(leaders) == 1
    start = leaders[0].points[0]
    (x0, y0), (x1, y1) = line.points[0], line.points[-1]
    assert min(x0, x1) - 0.5 <= start[0] <= max(x0, x1) + 0.5
    assert min(y0, y1) - 0.5 <= start[1] <= max(y0, y1) + 0.5
    label = next(s for s in d.shapes if isinstance(s, Text) and s.key == key and ":" in s.text)
    assert label.text.startswith("Battery line: W202")


def test_a_long_link_gets_no_leader(flatsat_drawing) -> None:  # type: ignore[no-untyped-def]
    """VIS7-11: only a label off a line shorter than the label is tied to it."""
    d = flatsat_drawing
    leaders = [s for s in d.shapes if isinstance(s, Line) and s.width == LEADER_WIDTH and s.key]
    assert {s.key for s in leaders} <= {"interface:IF-13"}
    assert not [s for s in d.shapes if isinstance(s, Rect) and s.key == "leader"]
