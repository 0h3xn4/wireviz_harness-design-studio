# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The quick lines of a moved block (`quick_lines`, LAG4-01): the lines of the links asked for,
made as the drawing makes them but around the lines kept from before, in place of routing
every line again. They are made only for the System tab while its drawing follows; the drawing
itself never uses them. All values are EXAMPLE data."""

from __future__ import annotations

from pathlib import Path

from hds.block_outputs import drawing, layout, quick_lines
from hds.block_outputs.routes import _lines
from hds.blocks import blocks_from_text

PLAN = """\
format: 1
title: Quick lines (EXAMPLE)
lines: {lines}
blocks:
  OBC: {{type: flight, models: [FM], x: 40, y: 40, width: 160, height: 80}}
  PCDU: {{type: flight, models: [FM], x: 400, y: 40, width: 160, height: 80}}
  Payload: {{type: flight, models: [FM], x: 40, y: 300, width: 160, height: 80}}
  Camera: {{type: flight, models: [FM], x: 400, y: 300, width: 160, height: 80}}
  Radio: {{type: flight, models: [FM], x: 220, y: 520, width: 160, height: 80}}
interfaces:
- {{id: IF-1, from: OBC, to: PCDU, name: 28 V power, type: power}}
- {{id: IF-2, from: OBC, to: Payload, name: RS422 data, type: data}}
- {{id: IF-3, from: PCDU, to: Camera, name: 28 V camera, type: power}}
- {{id: IF-4, from: Payload, to: Camera, name: SpaceWire, type: data}}
- {{id: IF-5, from: Payload, to: Camera, name: SpaceWire B, type: data}}
- {{id: IF-6, from: OBC, to: Radio, name: RS422 radio, type: data}}
- {{id: IF-7, from: Radio, to: Camera, name: Sync, type: data{route}}}
"""


def _diagram(lines: str, route: str = ""):  # type: ignore[no-untyped-def]
    text = PLAN.format(lines=lines, route=route)
    return blocks_from_text(Path("system.blocks.yaml"), text)


def _inside(p: tuple[float, float], box: object) -> bool:
    x, y, w, h = box.x, box.y, box.width, box.height  # type: ignore[attr-defined]
    return x + 0.5 < p[0] < x + w - 0.5 and y + 0.5 < p[1] < y + h - 0.5


def test_nothing_asked_nothing_made() -> None:
    d = _diagram("right-angle")
    kept = {i.id: pts for i, pts, _ in _lines(d, layout(d))}
    assert quick_lines(d, layout(d), kept, ()) == {}


def test_straight_lines_are_the_lines_of_the_drawing() -> None:
    """R-PERF-125: straight lines route nothing: each is the line of a fresh drawing."""
    d = _diagram("straight").move(["Payload"], 60.0, 40.0)
    boxes = layout(d)
    fresh = {i.id: pts for i, pts, _ in _lines(d, boxes)}
    ids = {"IF-2", "IF-4", "IF-5"}
    assert quick_lines(d, boxes, {}, ids) == {k: fresh[k] for k in ids}


def test_a_line_with_a_route_of_the_file_is_the_line_of_the_drawing() -> None:
    route = ", route: [[300, 560], [300, 450], [480, 450]]"
    d = _diagram("right-angle", route).move(["Radio"], 20.0, 0.0)
    boxes = layout(d)
    fresh = {i.id: pts for i, pts, _ in _lines(d, boxes)}
    kept = {i.id: pts for i, pts, _ in _lines(_diagram("right-angle", route), layout(d))}
    assert quick_lines(d, boxes, kept, {"IF-7"})["IF-7"] == fresh["IF-7"]


def test_right_angle_lines_of_a_moved_block_end_on_its_new_box_and_keep_off_the_blocks() -> None:
    """R-PERF-125: the right-angle lines of the moved block go from the edge of one box to the
    edge of the other, in runs along the axes, through no block; the two links of one pair of
    blocks are spread apart; only the links asked for are made."""
    before = _diagram("right-angle")
    kept = {i.id: pts for i, pts, _ in _lines(before, layout(before))}
    d = before.move(["Payload"], 60.0, 40.0)
    boxes = layout(d)
    ids = {"IF-2", "IF-4", "IF-5"}
    quick = quick_lines(d, boxes, kept, ids)
    assert set(quick) == ids
    for iid, pts in quick.items():
        i = d.interface(iid)
        assert i is not None
        a, b = boxes[i.from_block], boxes[i.to_block]
        assert {_edge(pts[0], a), _edge(pts[0], b)} & {True}
        assert {_edge(pts[-1], a), _edge(pts[-1], b)} & {True}
        for p, q in zip(pts, pts[1:], strict=False):
            assert p[0] == q[0] or p[1] == q[1]  # along an axis
        for box in boxes.values():
            if box in (a, b) or any(box is boxes[s.name] for s in d.subsystems):
                continue
            for p, q in zip(pts, pts[1:], strict=False):
                for t in (0.25, 0.5, 0.75):
                    assert not _inside((p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])), box)
    assert quick["IF-4"] != quick["IF-5"]


def _edge(p: tuple[float, float], box: object) -> bool:
    x, y, w, h = box.x, box.y, box.width, box.height  # type: ignore[attr-defined]
    on_x = x - 0.5 <= p[0] <= x + w + 0.5 and min(abs(p[1] - y), abs(p[1] - y - h)) < 0.5
    on_y = y - 0.5 <= p[1] <= y + h + 0.5 and min(abs(p[0] - x), abs(p[0] - x - w)) < 0.5
    return on_x or on_y


def test_the_drawing_of_a_diagram_is_the_same_after_quick_lines() -> None:
    """R-PERF-126: making quick lines leaves the drawing as it is (nothing shared is kept)."""
    d = _diagram("right-angle").move(["Payload"], 60.0, 40.0)
    first = drawing(d)
    kept = {i.id: pts for i, pts, _ in _lines(_diagram("right-angle"), layout(d))}
    quick_lines(d, layout(d), kept, {"IF-2", "IF-4", "IF-5"})
    assert drawing(d) == first
