# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""R130 (visual audit 5 follow-up): the class marks of the overview PDF pin faces.

Since the marks are at least MARK_MIN_MM high (VIS5-15), a mark at the lower right of its pin
touched the rim of the next pin on dense A4 faces (W101, W104, W107, W204 ... of the flatsat) and
was read as the mark of that pin. Now a mark stays clear of every other pin, of its own pin's
number and of the other marks; it is never smaller than the floor; and a mark with no room at its
pin sits beside the face with a leader from its pin.

EXAMPLE data only (flatsat and invented pins)."""

from __future__ import annotations

import math
from pathlib import Path

import pytest

from hds.adapter import load_harness
from hds.block_outputs import PAPER, PDF_DPI, Line, Rect, Text, cap_height, text_width
from hds.overview import CLASS_MARKS, POWER, overview
from hds.overview_pdf import (
    MARK_MIN_MM,
    OVERVIEW_PAPERS,
    PIN_R,
    _Pin,
    mark_frame,
    page_drawing,
    place_marks,
)

ROOT = Path(__file__).resolve().parents[1]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"
TOUCH = 1.1  # half the strokes of a pin (1.2) and a mark frame (1.0): closer, they touch
HARNESSES = sorted(p.stem for p in FLATSAT.glob("W*.yml"))

Box = tuple[float, float, float, float]


def _gap(px: float, py: float, r: Box) -> float:
    x, y, w, h = r
    return math.hypot(px - min(max(px, x), x + w), py - min(max(py, y), y + h))


def _meet(a: Box, b: Box) -> bool:
    return a[0] < b[0] + b[2] and b[0] < a[0] + a[2] and a[1] < b[1] + b[3] and b[1] < a[1] + a[3]


def _shapes(name: str, paper: str):  # type: ignore[no-untyped-def]
    view = load_harness(FLATSAT / f"{name}.yml", None, FLATSAT / "config")
    d, scale = page_drawing(overview(view), paper)
    shapes = list(d.shapes)
    # the pins: circles with a plain number at their centre (a face may be drawn larger on a
    # small sheet, R158: its pins are then larger than PIN_R; the item circles hold bold numbers)
    plain = {(round(s.x, 6), round(s.y, 6)) for s in shapes if isinstance(s, Text) and not s.bold}
    pins = [s for s in shapes if isinstance(s, Rect) and s.radius >= PIN_R - 1e-9
            and math.isclose(s.width, 2 * s.radius) and math.isclose(s.height, 2 * s.radius)
            and (round(s.x + s.radius, 6), round(s.y + s.radius, 6)) in plain]  # fmt: skip
    centres = {(round(p.x + p.radius, 6), round(p.y + p.radius, 6)) for p in pins}
    numbers = [
        s for s in shapes if isinstance(s, Text) and (round(s.x, 6), round(s.y, 6)) in centres
    ]
    marks = [
        (shapes[k - 1], s)
        for k, s in enumerate(shapes)
        if isinstance(s, Text) and s.bold and s.text in CLASS_MARKS.values()
        and isinstance(shapes[k - 1], Rect) and shapes[k - 1].fill == PAPER
    ]  # fmt: skip
    leaders = [s for s in shapes if isinstance(s, Line) and len(s.points) == 2
               and s.width < 1.0]  # fmt: skip
    letters = {id(t) for _f, t in marks}
    others = [s for s in shapes if isinstance(s, Text) and id(s) not in letters and s.text
              and (round(s.x, 6), round(s.y, 6)) not in centres]  # fmt: skip
    return pins, numbers, marks, leaders, scale, others


def _text_box(t: Text) -> Box:
    w = text_width(t.text, t.size)
    x = t.x - w / 2 if t.anchor == "middle" else t.x
    return (x, t.y - t.size * 0.5, w, t.size)


@pytest.mark.parametrize("paper", ["A4", "A3", "A2"])
@pytest.mark.parametrize("name", HARNESSES)
def test_a_class_mark_touches_no_other_pin(name: str, paper: str) -> None:
    pins, numbers, marks, leaders, scale, others = _shapes(name, paper)
    frames = [(f.x, f.y, f.width, f.height) for f, _t in marks]
    for (_frame, text), box in zip(marks, frames, strict=True):
        near = [p for p in pins if _gap(p.x + p.radius, p.y + p.radius, box) < p.radius + TOUCH]
        # at its pin (it touches that one rim only) or beside the face with a leader
        assert len(near) <= 1, (name, paper, text.text, box)
        if not near:
            ends = [ln for ln in leaders if _gap(*ln.points[1], box) < 0.01]
            assert ends, (name, paper, text.text, box)
            start = ends[0].points[0]
            assert any(
                math.isclose(
                    math.hypot(start[0] - p.x - p.radius, start[1] - p.y - p.radius), p.radius
                )
                for p in pins
            )
        # never over a pin number, never over another mark
        for n in numbers:
            half_w, half_h = text_width(n.text, n.size) / 2, cap_height(n.size) / 2
            assert not _meet(box, (n.x - half_w, n.y - half_h, 2 * half_w, 2 * half_h)), (
                name, paper, text.text, n.text)  # fmt: skip
        assert sum(_meet(box, other) for other in frames) == 1, (name, paper, text.text)
        # nor over any other text of the page (the face titles, the labels, the legend)
        for t in others:
            assert not _meet(box, _text_box(t)), (name, paper, text.text, t.text)
        # and never below the floor of 2 mm (cap height on the paper)
        assert text.size * scale * cap_height(1.0) / PDF_DPI * 25.4 >= MARK_MIN_MM - 0.01
    assert marks


def test_w101_on_a4_was_the_case_of_the_audit() -> None:
    """Before: 10 touches of a neighbour rim by the marks of W101 on A4."""
    pins, _numbers, marks, _leaders, _scale, _others = _shapes("W101", "A4")
    assert len(marks) == 8
    for frame, _text in marks:
        box = (frame.x, frame.y, frame.width, frame.height)
        assert sum(_gap(p.x + p.radius, p.y + p.radius, box) < p.radius + TOUCH for p in pins) <= 1


def test_a_face_too_dense_for_the_floor_puts_its_marks_beside_it_with_a_leader() -> None:
    """A 3 x 3 grid at one pitch: the middle pin has no corner free at 11 units: its mark goes
    out of the face with a leader; the others stay at their pins."""
    p = 22.0
    pins = [_Pin(x * p, y * p, (4.0, 3.0), POWER) for y in range(3) for x in range(3)]
    spots = place_marks(pins, 11.0, 11.0)
    assert len(spots) == 9
    middle = spots[4]
    assert middle.leader is not None
    (sx, sy), _end = middle.leader
    assert math.isclose(math.hypot(sx - p, sy - p), PIN_R)
    frame = mark_frame(middle.cx, middle.cy, POWER, middle.size)
    for q in pins:
        assert _gap(q.cx, q.cy, frame) >= PIN_R + 1.0
    assert all(s.size >= 11.0 for s in spots)  # never below the floor


def test_a_sparse_face_keeps_the_mark_at_the_lower_right() -> None:
    pins = [_Pin(0.0, 0.0, (4.0, 3.0), POWER)]
    [spot] = place_marks(pins, 7.48)
    assert spot.leader is None and spot.cx > 0 and spot.cy > 0


def test_the_papers_are_the_ones_of_the_pdf() -> None:
    assert {"A4", "A3", "A2"} <= set(OVERVIEW_PAPERS)
