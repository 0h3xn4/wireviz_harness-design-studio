# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The line labels of the block diagram (`hds.block_outputs.drawing`) never cover a block or
another label, in the canvas, the SVG and the PNG alike (they draw the same shapes).

What a person relies on: the name and the models of every block and every label stay readable,
and a label reads as the label of its own line. A short line between two blocks side by side has
no room for its label on the line, so the label goes just above or below it, off the blocks
("Battery line: W202" covered BOB and BATSIM in the flatsat example with right-angle lines,
6.23.0). A label that cannot sit on its line goes to the side where no other line runs between
it and its line ("RS422 data nominal" sat above the redundant line and touched "RS422 data
redundant" in the satellite example)."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from hds.block_outputs import Rect, Text, drawing, layout, text_width
from hds.block_outputs.jumps import _crossing
from hds.block_outputs.placement import folded_view
from hds.block_outputs.routes import _lines
from hds.block_verify import link_status, verify
from hds.blocks import (
    FILE_NAME,
    LINE_STYLES,
    MODELS,
    RIGHT_ANGLE,
    Block,
    Box,
    Diagram,
    Interface,
    load_blocks,
)
from hds.connection_list import load_views

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "src" / "hds" / "examples"
DIAGRAMS = {
    "satellite": EXAMPLES / FILE_NAME,
    "project": EXAMPLES / "project" / FILE_NAME,
    "flatsat": EXAMPLES / "flatsat" / FILE_NAME,
}


def _labels_on_blocks(diagram: Diagram, **kwargs: object) -> list[tuple[str, str]]:
    """The line labels that cover a block: (label, block key)."""
    d = drawing(diagram, **kwargs)  # type: ignore[arg-type]
    names = {i.label for i in diagram.interfaces}
    rects = [s for s in d.shapes if isinstance(s, Rect) and (s.key or "").startswith("block:")]
    out = []
    for t in d.shapes:
        if not isinstance(t, Text) or not (t.key or "").startswith("interface:"):
            continue
        if t.text.split(": ")[0] not in names and t.text not in names:
            continue  # a box connector name at a line end (inside its block on purpose)
        half, high = text_width(t.text, t.size) / 2, t.size * 1.5 / 2
        for r in rects:
            if (
                t.x - half < r.x + r.width
                and r.x < t.x + half
                and t.y - high < r.y + r.height
                and r.y < t.y + high
            ):
                out.append((t.text, str(r.key)))
    return out


def _labels(diagram: Diagram, **kwargs: object) -> list[Text]:
    d = drawing(diagram, **kwargs)  # type: ignore[arg-type]
    names = {i.label for i in diagram.interfaces}
    return [
        t
        for t in d.shapes
        if isinstance(t, Text)
        and (t.key or "").startswith("interface:")
        and t.text.split(": ")[0] in names
    ]


def _labels_on_labels(diagram: Diagram, **kwargs: object) -> list[tuple[str, str]]:
    """The pairs of line labels whose boxes (as drawn, with the paper behind them) overlap."""
    out = []
    labels = _labels(diagram, **kwargs)
    for n, a in enumerate(labels):
        for b in labels[n + 1 :]:
            half = (text_width(a.text, a.size) + text_width(b.text, b.size)) / 2 + 6.0
            if abs(a.x - b.x) < half and abs(a.y - b.y) < a.size * 1.5:
                out.append((a.text, b.text))
    return out


Point = tuple[float, float]


def _nearest(points: list[Point], c: Point) -> Point:
    best: Point = points[0]
    for p, q in zip(points, points[1:], strict=False):
        dx, dy = q[0] - p[0], q[1] - p[1]
        length = dx * dx + dy * dy
        t = 0.0 if not length else ((c[0] - p[0]) * dx + (c[1] - p[1]) * dy) / length
        t = min(max(t, 0.0), 1.0)
        at = (p[0] + dx * t, p[1] + dy * t)
        if (at[0] - c[0]) ** 2 + (at[1] - c[1]) ** 2 < (best[0] - c[0]) ** 2 + (
            best[1] - c[1]
        ) ** 2:
            best = at
    return best


def _labels_across_lines(diagram: Diagram, **kwargs: object) -> list[tuple[str, str]]:
    """The labels with another line between them and their own line: (label, other line)."""
    d = drawing(diagram, **kwargs)  # type: ignore[arg-type]
    ox, oy = d.origin
    # the lines as drawn: a folded subsystem is one box with the links to its inside merged
    shown = folded_view(diagram, kwargs.get("status"))[0]  # type: ignore[arg-type]
    lines = {i.id: (i.label, list(pts)) for i, pts, _ in _lines(shown, layout(diagram))}
    out = []
    for t in _labels(diagram, **kwargs):
        own = str(t.key).split(":", 1)[1]
        centre = (t.x - ox, t.y - oy)
        foot = _nearest(lines[own][1], centre)
        for iid, (label, pts) in lines.items():
            if iid == own:
                continue
            for r, s in zip(pts, pts[1:], strict=False):
                if _crossing(foot, centre, r, s) is not None:
                    out.append((t.text, label))
    return out


def test_the_label_of_a_short_line_between_two_blocks_goes_off_the_blocks() -> None:
    near = (
        Block("BOB", "egse", box=Box(0, 0, 150, 70)),
        Block("BATSIM", "egse", box=Box(165, 0, 150, 70)),
    )
    d = Diagram(
        blocks=near, interfaces=(Interface("IF-1", "BATSIM", "BOB", "Battery line", "power"),)
    )
    for style in LINE_STYLES:
        assert _labels_on_blocks(replace(d, lines=style)) == [], style


@pytest.mark.parametrize("name", sorted(DIAGRAMS))
@pytest.mark.parametrize("style", LINE_STYLES)
def test_no_label_of_an_example_covers_a_block(name: str, style: str) -> None:
    path = DIAGRAMS[name]
    d = replace(load_blocks(path), lines=style)
    assert _labels_on_blocks(d) == []
    for sub in d.subsystems:
        assert _labels_on_blocks(d, subsystem=sub.name) == [], sub.name
    views = load_views(path.parent)
    if not views:
        return
    result = verify(d, views)
    for model in (None, *MODELS):
        assert _labels_on_blocks(d, status=link_status(result, model)) == [], model


@pytest.mark.parametrize("name", sorted(DIAGRAMS))
@pytest.mark.parametrize("style", LINE_STYLES)
def test_no_label_of_an_example_covers_another_label(name: str, style: str) -> None:
    path = DIAGRAMS[name]
    d = replace(load_blocks(path), lines=style)
    assert _labels_on_labels(d) == []
    for sub in d.subsystems:
        assert _labels_on_labels(d, subsystem=sub.name) == [], sub.name
    views = load_views(path.parent)
    result = verify(d, views)
    for model in (None, *MODELS) if views else ():
        assert _labels_on_labels(d, status=link_status(result, model)) == [], model


@pytest.mark.parametrize("name", sorted(DIAGRAMS))
@pytest.mark.parametrize("style", LINE_STYLES)
def test_no_other_line_runs_between_a_label_and_its_line(name: str, style: str) -> None:
    path = DIAGRAMS[name]
    d = replace(load_blocks(path), lines=style)
    assert _labels_across_lines(d) == []
    views = load_views(path.parent)
    result = verify(d, views)
    for model in (None, *MODELS) if views else ():
        assert _labels_across_lines(d, status=link_status(result, model)) == [], model


def test_labels_of_two_crowded_parallel_lines_go_to_their_own_sides() -> None:
    """Two parallel lines crossed by a third near their middle: neither label sits across the
    other line."""
    a, b = Block("A", "egse", box=Box(0, 0, 150, 80)), Block("B", "egse", box=Box(300, 0, 150, 80))
    c, e = (
        Block("C", "egse", box=Box(150, -200, 150, 60)),
        Block("E", "egse", box=Box(150, 260, 150, 60)),
    )
    d = Diagram(
        blocks=(a, b, c, e),
        interfaces=(
            Interface("IF-1", "A", "B", "Data nominal link", "data"),
            Interface("IF-2", "A", "B", "Data redundant link", "data"),
            Interface("IF-3", "C", "E", "Power", "power"),
        ),
    )
    assert _labels_on_labels(d) == []
    assert _labels_across_lines(d) == []


def test_the_flatsat_battery_line_label_sits_beside_its_short_line() -> None:
    """The label goes just above or below the short line, not far away from it."""
    path = DIAGRAMS["flatsat"]
    d = load_blocks(path)
    status = link_status(verify(d, load_views(path.parent)), None)
    dr = drawing(d, status)
    dx, dy = dr.origin
    bob, batsim = (d.block(n) for n in ("BOB", "BATSIM"))
    assert bob is not None and batsim is not None and bob.box and batsim.box
    (label,) = [
        s for s in dr.shapes if isinstance(s, Text) and s.text.startswith("Battery line: W202")
    ]
    gap = (bob.box.x + bob.box.width + batsim.box.x) / 2 + dx
    assert abs(label.x - gap) < text_width(label.text, label.size)
    top, bottom = bob.box.y + dy, bob.box.y + bob.box.height + dy
    assert top - 3 * label.size <= label.y <= bottom + 3 * label.size


def test_the_labels_of_the_outer_lines_of_a_bundle_go_beside_it() -> None:
    """VIS2-14: with every subsystem of the flatsat example folded, four parallel lines run
    from one frame to the other and each label was written across its neighbours. The labels
    of the two outer lines now sit beside the bundle (no other line through them); the others
    stay where the old rules put them. Straight lines are drawn as before."""
    from hds.block_edit import fold
    from hds.block_outputs.labels import _run_in_box, _text_box

    d = replace(load_blocks(DIAGRAMS["flatsat"]), lines=RIGHT_ANGLE)
    d = fold(d, [s.name for s in d.subsystems])
    drawn = drawing(d)
    ox, oy = drawn.origin
    lines = {i.id: list(pts) for i, pts, _ in _lines(d, layout(d))}
    xs = sorted({round(pts[len(pts) // 2][0]) for pts in lines.values()})
    assert len(xs) >= 3  # a bundle of parallel lines
    free = 0
    for t in _labels(d):
        own = str(t.key).split(":", 1)[1]
        box = _text_box(t.x - ox, t.y - oy, text_width(t.text, t.size), t.size)
        crossed = [
            iid
            for iid, pts in lines.items()
            if iid != own
            and any(_run_in_box(r, s, box) for r, s in zip(pts, pts[1:], strict=False))
        ]
        free += not crossed
    assert free >= 2  # before the fix: none
