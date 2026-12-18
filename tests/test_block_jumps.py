# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Line jumps in the block diagram (`hds.block_outputs.jumped`): where two interface lines cross,
one of them jumps over the other with a small half circle, in the canvas, the SVG and the PNG
alike (they draw the same shapes), for right-angle and straight lines.

What a person relies on: a crossing never looks like a junction of two links (one line always
jumps, and the jump is not hidden under a line label), the jump is where the reader expects it
(the horizontal run jumps over the vertical one; a solid line over a dashed one, whose gaps
could swallow the jump), and lines that only meet at a block get no jump."""

from __future__ import annotations

import math
import re
from dataclasses import replace
from pathlib import Path

import pytest

from hds.block_outputs import (
    JUMP,
    JUMP_STEPS,
    Line,
    Text,
    drawing,
    item_key,
    jumped,
    layout,
    svg,
    text_width,
)
from hds.block_outputs.jumps import _crossings
from hds.block_outputs.router import _lines
from hds.blocks import FILE_NAME, RIGHT_ANGLE, STRAIGHT, Block, Box, Diagram, Interface, load_blocks

ROOT = Path(__file__).resolve().parents[1]
SATELLITE = ROOT / "src" / "hds" / "examples" / FILE_NAME

Point = tuple[float, float]


def _cross(kind_level: str = "data", kind_upright: str = "data") -> Diagram:
    """Four blocks in a cross: A-B level, C-D upright; the two lines cross in the middle."""
    return Diagram(
        blocks=(
            Block("A", "egse", box=Box(0, 200, 150, 56)),
            Block("B", "egse", box=Box(600, 200, 150, 56)),
            Block("C", "egse", box=Box(300, 0, 150, 56)),
            Block("D", "egse", box=Box(300, 400, 150, 56)),
        ),
        interfaces=(
            Interface("IF-1", "C", "D", "Upright", kind_upright),
            Interface("IF-2", "A", "B", "Level", kind_level),
        ),
        lines=RIGHT_ANGLE,
    )


def _drawn(d: Diagram) -> dict[str, tuple[Point, ...]]:
    return {
        s.key.split(":", 1)[1]: s.points
        for s in drawing(d).shapes
        if isinstance(s, Line) and s.key is not None
    }


def _distance(point: Point, points: tuple[Point, ...] | list[Point]) -> float:
    """The distance from `point` to the polyline `points`."""
    best = math.inf
    for p, q in zip(points, points[1:], strict=False):
        dx, dy = q[0] - p[0], q[1] - p[1]
        t = ((point[0] - p[0]) * dx + (point[1] - p[1]) * dy) / ((dx * dx + dy * dy) or 1.0)
        t = min(1.0, max(0.0, t))
        best = min(best, math.dist(point, (p[0] + t * dx, p[1] + t * dy)))
    return best


def test_the_level_line_jumps_over_the_upright_one() -> None:
    d = _cross()
    lines = _drawn(d)
    level, upright = lines["IF-2"], lines["IF-1"]
    assert len(upright) == 2  # the upright line runs straight through
    assert len(level) > 2
    # the jump bulges to the top of the page by JUMP, right above the crossing
    x = upright[0][0]
    y = level[0][1]
    top = min(level, key=lambda p: p[1])
    assert top[1] == pytest.approx(y - JUMP) and top[0] == pytest.approx(x)
    assert _distance((x, y), level) == pytest.approx(JUMP, abs=0.2)  # (a polyline)
    # the ends stay where they were (the port tabs of the canvas sit on them)
    dx, dy = drawing(d).origin
    ((_, route, _),) = [line for line in _lines(d, layout(d)) if line[0].id == "IF-2"]
    assert len(route) == 2
    assert {level[0], level[-1]} == {(x + dx, y + dy) for x, y in route}


def test_the_svg_draws_the_jump() -> None:
    text = svg(_cross())
    points = re.findall(r'<polyline points="([^"]+)"', text)
    counts = [len(p.split()) for p in points]  # the two lines, and the line of the legend
    assert sorted(counts) == [2, 2, 2 + JUMP_STEPS + 1]


def test_a_solid_line_jumps_over_a_dashed_one() -> None:
    d = _cross(kind_level="discrete", kind_upright="power")  # discrete: dashed; power: solid
    lines = _drawn(d)
    assert len(lines["IF-2"]) == 2  # the dashed level line runs through
    assert len(lines["IF-1"]) > 2  # the solid upright one jumps, to the left of the page
    x = lines["IF-1"][0][0]
    assert min(p[0] for p in lines["IF-1"]) == pytest.approx(x - JUMP)


def test_lines_that_only_meet_at_a_block_get_no_jump() -> None:
    d = Diagram(
        blocks=(
            Block("A", "egse", box=Box(0, 0, 150, 56)),
            Block("B", "egse", box=Box(400, 0, 150, 56)),
            Block("C", "egse", box=Box(400, 300, 150, 56)),
        ),
        interfaces=(
            Interface("IF-1", "A", "B", "One", "data"),
            Interface("IF-2", "A", "C", "Two", "data"),
            Interface("IF-3", "B", "C", "Three", "power"),
        ),
    )
    for style in (STRAIGHT, RIGHT_ANGLE):
        lines = [pts for _, pts, _ in _lines(replace(d, lines=style), layout(d))]
        assert jumped(lines) == [list(p) for p in lines], style


def test_lines_that_cross_nothing_keep_their_points() -> None:
    assert jumped([[(0.0, 0.0), (10.0, 0.0)], [(0.0, 5.0), (10.0, 5.0)]]) == [
        [(0.0, 0.0), (10.0, 0.0)],
        [(0.0, 5.0), (10.0, 5.0)],
    ]


@pytest.mark.parametrize("style", [STRAIGHT, RIGHT_ANGLE])
def test_every_crossing_of_the_example_has_a_jump_that_no_label_hides(style: str) -> None:
    d = replace(load_blocks(SATELLITE), lines=style)
    routes = _lines(d, layout(d))
    crossings = _crossings([pts for _, pts, _ in routes])
    assert crossings  # the example has crossing lines in both styles
    dr = drawing(d)
    dx, dy = dr.origin
    lines = {s.key: s.points for s in dr.shapes if isinstance(s, Line) and s.key}
    labels = [s for s in dr.shapes if isinstance(s, Text) and s.back is not None]
    for (a, _, _, _), (b, _, _, _), (x, y) in crossings:
        at = (x + dx, y + dy)
        one, two = (lines[item_key("interface", routes[n][0].id)] for n in (a, b))
        # exactly one of the two lines leaves the crossing point: it jumps
        assert (_distance(at, one) > 2.0) != (_distance(at, two) > 2.0), (style, at)
        for t in labels:
            half = text_width(t.text, t.size) / 2 + 3.0
            inside = abs(at[0] - t.x) < half and abs(at[1] - t.y) < t.size * 0.75
            assert not inside, (style, t.text, at)


def test_the_canvas_and_the_files_give_the_same_bytes_every_time() -> None:
    d = replace(load_blocks(SATELLITE), lines=RIGHT_ANGLE)
    assert svg(d) == svg(replace(d))
