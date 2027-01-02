# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""V645-B-06: a line label keeps off the edge of a subsystem frame where its line has room for
it, and stays on its line where it has none (no label far away with a leader). EXAMPLE data:
the project that the blank walk of the 6.45 check made (a camera and a recorder in Payload, a
power unit below it)."""

from __future__ import annotations

from pathlib import Path

from hds.block_outputs import Line, Rect, Text, drawing
from hds.block_outputs.base import LinkStatus, text_width
from hds.block_outputs.labels import LEADER_WIDTH
from hds.blocks import FILE_NAME, load_blocks

PLAN = """\
format: 1
lines: right-angle
subsystems:
  Payload: {x: -98, y: -56, width: 386, height: 100}
blocks:
  CAMERA: {type: flight, models: [FM, EM], subsystem: Payload, x: -80, y: -30, width: 160,
    height: 56}
  PSU: {type: flight, models: [FM, EM], x: -80, y: 60, width: 160, height: 56}
  DREC: {type: flight, models: [FM], subsystem: Payload, x: 110, y: -30, width: 160, height: 56}
interfaces:
- {id: IF-1, from: PSU, to: CAMERA, name: 28 V camera power, type: power}
- {id: IF-2, from: CAMERA, to: DREC, name: Image data, type: data}
"""
STATUS = {
    "IF-1": LinkStatus("open", "FM not built yet; EM not built yet"),
    "IF-2": LinkStatus("done", "W001"),
}


def _across(shapes: tuple[object, ...]) -> list[str]:
    """The line labels whose box (their back) crosses an edge of a frame."""
    frames = [s for s in shapes if isinstance(s, Rect) and (s.key or "").startswith("subsystem")]
    out = []
    for t in shapes:
        if not (isinstance(t, Text) and t.anchor == "middle" and t.back):
            continue
        half, high = text_width(t.text, t.size) / 2 + 3.0, t.size * 0.75
        x0, x1, y0, y1 = t.x - half, t.x + half, t.y - high, t.y + high
        for f in frames:
            inside = f.x < x0 and x1 < f.x + f.width and f.y < y0 and y1 < f.y + f.height
            apart = x1 < f.x or f.x + f.width < x0 or y1 < f.y or f.y + f.height < y0
            if not inside and not apart:
                out.append(t.text)
    return out


def test_a_label_keeps_off_a_frame_edge_where_its_line_has_room(tmp_path: Path) -> None:
    """The plan: "28 V camera power" sat across the bottom edge of Payload; it fits inside the
    frame between CAMERA and the edge, on its line."""
    (tmp_path / FILE_NAME).write_text(PLAN, encoding="utf-8")
    shapes = drawing(load_blocks(tmp_path / FILE_NAME)).shapes
    assert _across(shapes) == []
    label = next(s for s in shapes if isinstance(s, Text) and s.text == "28 V camera power")
    line = next(s for s in shapes if isinstance(s, Line) and s.key == "interface:IF-1")
    assert label.x == line.points[0][0]  # on its own (upright) line


def test_a_label_with_no_room_off_the_edges_stays_on_its_line(tmp_path: Path) -> None:
    """With the state after it the label is as wide as the frame: every place near its short
    line meets an edge. It stays on its line, as before, and does not go far away with a
    leader."""
    (tmp_path / FILE_NAME).write_text(PLAN, encoding="utf-8")
    shapes = drawing(load_blocks(tmp_path / FILE_NAME), STATUS).shapes
    label = next(s for s in shapes if isinstance(s, Text) and s.text.startswith("28 V"))
    line = next(s for s in shapes if isinstance(s, Line) and s.key == "interface:IF-1")
    assert label.x == line.points[0][0]
    ys = [p[1] for p in line.points]
    assert min(ys) <= label.y <= max(ys)
    leaders = [s.key for s in shapes if isinstance(s, Line) and s.width == LEADER_WIDTH]
    assert "interface:IF-1" not in leaders
