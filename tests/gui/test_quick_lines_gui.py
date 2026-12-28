# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""While the drawing of a big block diagram follows from the worker, the lines of a moved block
show at once at its new place (LAG4-01: with 400 right-angle links the drawing of a move took 12 s
on a Windows runner, while the lines of the dropped block stayed at its old place). These quick
lines are only on the scene: once the drawing comes, the scene is the drawing of the diagram,
the same as before; a picture exported and the file saved meanwhile are made from the diagram.
All values are EXAMPLE data."""

from __future__ import annotations

import math
import shutil
from pathlib import Path

import pytest
from PySide6.QtCore import QPointF
from PySide6.QtWidgets import QApplication, QGraphicsPathItem

from hds.block_outputs import Line, write_drawing
from hds.blocks import FILE_NAME, load_blocks
from hds.gui.block_canvas_base import BlockCanvasBase
from hds.gui.block_canvas_items import KEY
from hds.gui.block_drawing_job import DrawingRequest
from hds.gui.block_editor import BlockEditor
from hds.gui.main_window import MainWindow

PROJECT = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "project"
PLAN = """\
format: 1
title: Quick lines (EXAMPLE)
lines: right-angle
blocks:
  OBC: {type: flight, models: [FM], x: 40, y: 40, width: 160, height: 80}
  PCDU: {type: flight, models: [FM], x: 400, y: 40, width: 160, height: 80}
  Payload: {type: flight, models: [FM], x: 40, y: 300, width: 160, height: 80}
  Camera: {type: flight, models: [FM], x: 400, y: 300, width: 160, height: 80}
interfaces:
- {id: IF-1, from: OBC, to: PCDU, name: 28 V power, type: power}
- {id: IF-2, from: OBC, to: Payload, name: RS422 data, type: data}
- {id: IF-3, from: PCDU, to: Camera, name: 28 V camera, type: power}
- {id: IF-4, from: Payload, to: Camera, name: SpaceWire, type: data}
"""


@pytest.fixture
def system(window: MainWindow, tmp_path: Path) -> BlockEditor:
    folder = tmp_path / "project"
    shutil.copytree(PROJECT, folder)
    (folder / FILE_NAME).write_text(PLAN, encoding="utf-8")
    assert window.open_file(folder / "W001.yml")
    blocks = window.show_block_diagram()
    assert blocks is not None
    QApplication.processEvents()
    blocks.canvas.finish_drawing()
    return blocks


def _path_points(item: QGraphicsPathItem) -> list[tuple[float, float]]:
    path = item.path()
    return [(path.elementAt(k).x, path.elementAt(k).y) for k in range(path.elementCount())]


def _on_edge(p: tuple[float, float], x: float, y: float, w: float, h: float) -> bool:
    inside = x - 0.5 <= p[0] <= x + w + 0.5 and y - 0.5 <= p[1] <= y + h + 0.5
    near = min(abs(p[0] - x), abs(p[0] - x - w), abs(p[1] - y), abs(p[1] - y - h))
    return inside and near < 0.5


def _away(p: tuple[float, float], a: tuple[float, float], b: tuple[float, float]) -> float:
    """How far the point `p` is from the run from `a` to `b` (along an axis or not)."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    t = 0.0 if dx == dy == 0 else ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (dx * dx + dy * dy)
    t = min(1.0, max(0.0, t))
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)


def _visible(canvas: object, key: str) -> list[QGraphicsPathItem]:
    return [
        item
        for item in canvas.scene().items()  # type: ignore[attr-defined]
        if item.data(KEY) == key and item.isVisible() and isinstance(item, QGraphicsPathItem)
    ]


def _scene(canvas: object) -> list[tuple[object, ...]]:
    """What the scene shows: each visible item with its key, kind, place and outline."""
    out = []
    for item in canvas.scene().items():  # type: ignore[attr-defined]
        if not item.isVisible():
            continue
        outline = _path_points(item) if isinstance(item, QGraphicsPathItem) else []
        out.append((str(item.data(KEY)), type(item).__name__, item.pos().toTuple(), outline))
    return sorted(out, key=repr)


def test_the_lines_of_a_moved_block_show_at_once(system: BlockEditor) -> None:
    """R-PERF-125: a move of a slow diagram draws the lines of the moved block at once, from its
    new place (each end on the edge of the box of its block), in place of their old lines; the
    other lines stay as they were. The drawing that comes is the drawing of the diagram, and
    the scene is then the scene of a canvas that draws it at once."""
    canvas = system.canvas
    before = {key: _visible(canvas, key) for key in ("interface:IF-1", "interface:IF-3")}
    canvas.slow = True
    canvas.select(["block:Payload"])
    canvas.move_selection(0, 120)
    assert canvas.drawing_follows()
    quick = canvas.quick_lines_shown()
    assert set(quick) == {"IF-2", "IF-4"}
    boxes = {b.name: b.box for b in canvas.diagram.blocks}
    for iid, pts in quick.items():
        i = canvas.diagram.interface(iid)
        assert i is not None
        ends = [boxes[i.from_block], boxes[i.to_block]]
        for p in (pts[0], pts[-1]):
            assert any(_on_edge(p, b.x, b.y, b.width, b.height) for b in ends if b is not None)
        shown = _visible(canvas, f"interface:{iid}")
        assert shown and all(_path_points(item) == list(pts) for item in shown)
        hidden = BlockCanvasBase.items_of(canvas, f"interface:{iid}")  # the items of before
        assert hidden and all(not item.isVisible() for item in hidden)
        assert canvas.items_of(f"interface:{iid}") == shown  # what shows stands for the link
    for key, items in before.items():  # the lines of the blocks that stay are the same items
        assert _visible(canvas, key) == items
    canvas.finish_drawing()
    QApplication.processEvents()
    assert not canvas.drawing_follows()
    assert canvas.quick_lines_shown() == {}
    request = DrawingRequest(canvas.diagram, canvas.status, canvas.marks, canvas.boundary)
    assert canvas._shown is not None and canvas._shown[1] == request.draw()
    after = _scene(canvas)
    canvas._request = None  # the same diagram again: drawn here at once, from nothing
    canvas.slow = False
    canvas._kept = {}
    canvas.show_diagram(
        canvas.diagram, canvas.selected, canvas.status, canvas.ports, canvas.lit, canvas.marks
    )
    assert not canvas.drawing_follows()
    assert _scene(canvas) == after


def test_a_second_move_routes_around_the_quick_lines_and_keeps_them(system: BlockEditor) -> None:
    """R-PERF-125: a second move while the drawing still follows keeps the quick lines of the
    first block and draws those of the second; the drawing then shows the diagram."""
    canvas = system.canvas
    canvas.slow = True
    canvas.select(["block:Payload"])
    canvas.move_selection(0, 120)
    first = canvas.quick_lines_shown()
    canvas.select(["block:PCDU"])
    canvas.move_selection(80, 0)
    assert canvas.drawing_follows()
    second = canvas.quick_lines_shown()
    assert set(second) == {"IF-1", "IF-2", "IF-3", "IF-4"}
    assert second["IF-4"] == first["IF-4"]  # Payload to Camera: neither end moved again
    assert canvas._shown is not None
    for iid in second:
        key = f"interface:{iid}"
        lines = [s for s in canvas._shown[1].shapes if isinstance(s, Line) and s.key == key]
        assert len(_visible(canvas, key)) == len(lines)
    canvas.finish_drawing()
    QApplication.processEvents()
    assert canvas.quick_lines_shown() == {}
    assert all(item.isVisible() for item in canvas.scene().items())


def test_an_export_and_the_file_meanwhile_never_take_the_quick_lines(
    system: BlockEditor, tmp_path: Path
) -> None:
    """R-PERF-126: a picture exported while the quick lines show is the picture of the
    diagram, byte for byte, as `blocks export` writes it; the file saved holds the new place of
    the block and the same links as before (no route, nothing of the quick lines)."""
    canvas = system.canvas
    canvas.slow = True
    canvas.select(["block:Payload"])
    canvas.move_selection(0, 120)
    assert canvas.quick_lines_shown()
    out = system.export_picture(tmp_path / "now.svg")
    assert out is not None
    expected = write_drawing(system.diagram, tmp_path / "expected.svg", system.picture_status())
    assert out.read_bytes() == expected.read_bytes()
    saved = load_blocks(system.folder / FILE_NAME)
    payload = saved.block("Payload")
    assert payload is not None and payload.box is not None and payload.box.y == 420
    assert [(i.id, i.route) for i in saved.interfaces] == [(f"IF-{k}", ()) for k in range(1, 5)]
    assert canvas.quick_lines_shown()  # still shown: the export did not touch the scene
    canvas.finish_drawing()


def test_a_selected_quick_line_glows_and_its_old_line_takes_no_click(system: BlockEditor) -> None:
    """R-PERF-125 (PR919-03): a moved link selected while its quick line shows glows on the quick
    line (also when it was selected before the move), and a click on its old, hidden line does
    not pick it; the quick line does."""
    canvas = system.canvas
    old = [_path_points(i) for i in _visible(canvas, "interface:IF-4")]
    canvas.slow = True
    canvas.select(["interface:IF-4", "block:Payload"])
    canvas.move_selection(240, 200)
    assert canvas.drawing_follows()
    quick = canvas.quick_lines_shown()["IF-4"]
    glows = [m for m in canvas.overlay if isinstance(m, QGraphicsPathItem)]
    assert glows and any(_path_points(m) == list(quick) for m in glows)
    assert not any(_path_points(m) in old for m in glows)

    def far(p: tuple[float, float]) -> bool:  # from every run of the quick line
        return all(_away(p, a, b) > 10 for a, b in zip(quick, quick[1:], strict=False))

    mids = [  # points along the old line, every 5 units
        (a[0] + (b[0] - a[0]) * k / 20, a[1] + (b[1] - a[1]) * k / 20)
        for path in old
        for a, b in zip(path, path[1:], strict=False)
        for k in range(1, 20)
    ]
    lone = next(p for p in mids if far(p))
    mid = QPointF(*lone)
    assert canvas.key_at(mid) != "interface:IF-4"
    a, b = quick[len(quick) // 2 - 1], quick[len(quick) // 2]
    assert canvas.key_at(QPointF((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)) == "interface:IF-4"
    canvas.finish_drawing()
