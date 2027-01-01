# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Where the labels of the lines of the block diagram go, and the box connector names at the
ends of a built line (R30)."""

from __future__ import annotations

import functools
import itertools
import math
import threading
from bisect import bisect_left
from collections import Counter, OrderedDict
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from typing import NamedTuple

from hds.block_outputs.base import (
    ICON_LEFT,
    NAME_SIZE,
    OPEN,
    PAPER,
    PROBLEM,
    SMALL_SIZE,
    STATE_STYLE,
    Line,
    Lines,
    LinkStatus,
    Point,
    Shape,
    Text,
    _face,
    _line_look,
    _models_line,
    item_key,
    stop_point,
    text_width,
)
from hds.block_outputs.jumps import _crossing, _segment_cells
from hds.blocks import Box, Diagram, Interface
from hds.vocabulary import SHIPPED, Types


def _along(points: Sequence[tuple[float, float]], where: float) -> tuple[float, float]:
    """The point at the part `where` (0 to 1) of the length of the polyline."""
    lengths = [math.dist(p, q) for p, q in zip(points, points[1:], strict=False)]
    half = sum(lengths) * where
    for (p, q), length in zip(zip(points, points[1:], strict=False), lengths, strict=True):
        if half <= length and length > 0:
            t = half / length
            return p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t
        half -= length
    return points[0]


def _overlaps(a: Box, b: Box) -> bool:
    return (
        a.x < b.x + b.width
        and b.x < a.x + a.width
        and a.y < b.y + b.height
        and b.y < a.y + a.height
    )


class _Boxes(list[Box]):
    """Boxes, also in a grid of `_CELL` cells (LAG-01): `meets` looks only at the boxes in the
    cells of a box (the end names of a 150-link diagram asked 400,000 pairs per drawing)."""

    def __init__(self) -> None:
        super().__init__()
        self.cells: dict[tuple[int, int], list[Box]] = {}

    def append(self, box: Box) -> None:
        super().append(box)
        for cell in _box_cells(box):
            self.cells.setdefault(cell, []).append(box)

    def meets(self, box: Box) -> bool:
        """True when `box` overlaps one of the boxes (`_overlaps`)."""
        cells = self.cells
        return any(
            _overlaps(box, other) for cell in _box_cells(box) for other in cells.get(cell, ())
        )


def _box_cells(box: Box) -> list[tuple[int, int]]:
    """The cells of `_CELL` that `box` reaches into, a little more (rounding)."""
    x0, x1 = math.floor((box.x - 1.0) / _CELL), math.floor((box.x + box.width + 1.0) / _CELL)
    y0, y1 = math.floor((box.y - 1.0) / _CELL), math.floor((box.y + box.height + 1.0) / _CELL)
    return [(i, j) for i in range(x0, x1 + 1) for j in range(y0, y1 + 1)]


def _covered(a: Box, b: Box) -> float:
    """The area that the boxes `a` and `b` have in common."""
    w = min(a.x + a.width, b.x + b.width) - max(a.x, b.x)
    h = min(a.y + a.height, b.y + b.height) - max(a.y, b.y)
    return max(w, 0.0) * max(h, 0.0)


def _heading(points: Sequence[tuple[float, float]], where: float) -> tuple[float, float]:
    """The unit direction of the run of the polyline at the part `where` (0 to 1) of its
    length ((0, 0) for a line of no length)."""
    lengths = [math.dist(p, q) for p, q in zip(points, points[1:], strict=False)]
    half = sum(lengths) * where
    last = (0.0, 0.0)
    for (p, q), length in zip(zip(points, points[1:], strict=False), lengths, strict=True):
        if length > 0:
            last = ((q[0] - p[0]) / length, (q[1] - p[1]) / length)
            if half <= length:
                return last
        half -= length
    return last


def _run_in_box(p: tuple[float, float], q: tuple[float, float], box: Box) -> bool:
    """True when some part of the run `p`-`q` lies inside `box` (Liang-Barsky clipping)."""
    t0, t1 = 0.0, 1.0
    dx, dy = q[0] - p[0], q[1] - p[1]
    for edge_p, edge_q in (
        (-dx, p[0] - box.x),
        (dx, box.x + box.width - p[0]),
        (-dy, p[1] - box.y),
        (dy, box.y + box.height - p[1]),
    ):
        if abs(edge_p) < 1e-12:
            if edge_q < 0:
                return False
            continue
        t = edge_q / edge_p
        if edge_p < 0:
            t0 = max(t0, t)
        else:
            t1 = min(t1, t)
        if t0 > t1:
            return False
    return t1 - t0 > 1e-9


def _foot(points: Sequence[tuple[float, float]], c: tuple[float, float]) -> tuple[float, float]:
    """The point of the polyline nearest to `c`."""
    best = points[0]
    for p, q in zip(points, points[1:], strict=False):
        dx, dy = q[0] - p[0], q[1] - p[1]
        length = dx * dx + dy * dy
        t = 0.0 if not length else ((c[0] - p[0]) * dx + (c[1] - p[1]) * dy) / length
        t = min(max(t, 0.0), 1.0)
        at = (p[0] + dx * t, p[1] + dy * t)
        if math.dist(at, c) < math.dist(best, c):
            best = at
    return best


PARALLEL_SIN = 0.02  # runs at a smaller angle than this (its sine, about 1 degree) are parallel


Place = tuple[float, float, float]  # of a label: part along its line, shift right, shift down


_CELL = 32.0  # the side of a cell of `_Index` (about two label heights)

_Run = tuple[Point, Point]
_Edges = tuple[float, float, float, float]  # of a box: left, top, right (x + width), bottom
_Cell = tuple[int, int]


def _cell_range(lo: float, hi: float) -> range:
    return range(math.floor(lo / _CELL), math.floor(hi / _CELL) + 1)


class _Index:
    """What a label keeps off, by the cells of a square grid: the boxes of `taken` (in their
    order; boxes added to `taken` later are added at the next `sync`) and the runs of the lines
    (each with the number of its line, in the cells it passes through, `_segment_cells`). A test
    of a place of `_label_place` looks only at the boxes and runs in the cells that the place
    touches: every box and run that touches the place is there, so it decides exactly as a test
    of every box and run does, and it sums the boxes it covers in the order of `taken`. While
    `reading`, the cells looked at are noted in `box_reads` and `run_reads` (what a place of a
    label depends on, `_placed`) (LAG-01)."""

    def __init__(self, taken: list[Box], lines: Sequence[Sequence[Point]]) -> None:
        self.taken = taken
        self.edges: list[_Edges] = []  # of each box of `taken`
        self.cells: dict[_Cell, list[int]] = {}  # the numbers of the boxes, rising
        self.cell_edges: dict[_Cell, list[_Edges]] = {}  # their edges, in the same order
        self.runs: list[tuple[int, Point, Point]] = [
            (n, r, s) for n, pts in enumerate(lines) for r, s in zip(pts, pts[1:], strict=False)
        ]
        self.run_points: list[_Run] = [(r, s) for _, r, s in self.runs]
        # the number of the first run of each line, and the number of runs at the end: the runs
        # of a line follow each other
        self.line_runs: list[int] = [0]
        for pts in lines:
            self.line_runs.append(self.line_runs[-1] + max(len(pts) - 1, 0))
        self.run_cells: dict[_Cell, list[int]] = {}
        for k, (_, r, s) in enumerate(self.runs):
            if not k % 64:
                stop_point()  # (a drawing in the Workbench worker that a newer change replaced)
            for cell in _segment_cells(r, s, _CELL):
                self.run_cells.setdefault(cell, []).append(k)
        self.reading = False
        self.box_reads: set[_Cell] = set()
        self.run_reads: set[_Cell] = set()
        self.below: dict[int, dict[_Cell, list[_Edges]]] = {}  # `_below`
        self.after: dict[int, dict[_Cell, list[_Edges]]] = {}  # `_from`
        self.sync()

    def sync(self) -> None:
        edges, cells, cell_edges = self.edges, self.cells, self.cell_edges
        after = list(self.after.items())
        for k in range(len(edges), len(self.taken)):
            if not k % 1024:
                stop_point()
            b = self.taken[k]
            e = (b.x, b.y, b.x + b.width, b.y + b.height)
            edges.append(e)
            for cx in _cell_range(e[0], e[2]):
                for cy in _cell_range(e[1], e[3]):
                    cell = (cx, cy)
                    found = cells.get(cell)
                    if found is None:
                        cells[cell] = [k]
                        cell_edges[cell] = [e]
                    else:
                        found.append(k)
                        cell_edges[cell].append(e)
                    for lo, grid in after:
                        if k >= lo:
                            grid.setdefault(cell, []).append(e)

    def free(self, e: _Edges, lo: int, hi: int) -> bool:
        """No box number `lo` to `hi` - 1 of `taken` overlaps the box `e` (`_overlaps`). The
        boxes of the first `hi` and the boxes from `lo` on are kept in cells of their own
        (`_below`, `_from`), so a test looks only at those boxes (SPD-06)."""
        x0, y0, x1, y1 = e
        floor, size = math.floor, _CELL
        cols = range(floor(x0 / size), floor(x1 / size) + 1)
        rows = range(floor(y0 / size), floor(y1 / size) + 1)
        here = [(cx, cy) for cx in cols for cy in rows]
        if self.reading:
            self.box_reads.update(here)
        return self.free_here(e, here, lo, hi)

    def free_here(self, e: _Edges, here: list[_Cell], lo: int, hi: int) -> bool:
        """`free`, with the cells of `e`, noting nothing."""
        x0, y0, x1, y1 = e
        grid = self._grid(lo, hi)
        if grid is None:
            return self._free_between(e, here, lo, hi)
        get = grid.get
        for cell in here:
            boxes = get(cell)
            if boxes:
                for bx0, by0, bx1, by1 in boxes:
                    if x0 < bx1 and bx0 < x1 and y0 < by1 and by0 < y1:
                        return False
        return True

    def _grid(self, lo: int, hi: int) -> dict[_Cell, list[_Edges]] | None:
        """The edges of the boxes `lo` to `hi` - 1 by cell (None: look them up by number)."""
        count = len(self.edges)
        if lo <= 0:
            return self.cell_edges if hi >= count else self._below(hi)
        return self._from(lo) if hi >= count else None

    def free_all(self, boxes: Sequence[_Edges], lo: int, hi: int) -> list[bool]:
        """`free` of each box, without noting the cells looked at. The boxes of the same left
        and right edges (the places of a label above and below its line) look at the boxes of
        their common cells once, as do the boxes of the same top and bottom (beside its line):
        the test of a box is the test of `free` (SPD-06)."""
        out = [True] * len(boxes)
        grid = self._grid(lo, hi)
        if grid is None:
            return [self._free_between(e, self.cells_of(e), lo, hi) for e in boxes]
        same_x: dict[tuple[float, float], list[int]] = {}
        for i, e in enumerate(boxes):
            same_x.setdefault((e[0], e[2]), []).append(i)
        same_y: dict[tuple[float, float], list[int]] = {}
        for members in same_x.values():
            if len(members) < 3:
                for i in members:
                    same_y.setdefault((boxes[i][1], boxes[i][3]), []).append(i)
                continue
            x0, x1 = boxes[members[0]][0], boxes[members[0]][2]
            top = min(boxes[i][1] for i in members)
            bottom = max(boxes[i][3] for i in members)
            spans = [
                (by0, by1)
                for bx0, by0, bx1, by1 in self._edges_in(grid, (x0, top, x1, bottom))
                if x0 < bx1 and bx0 < x1
            ]
            for i in members:
                y0, y1 = boxes[i][1], boxes[i][3]
                for by0, by1 in spans:
                    if y0 < by1 and by0 < y1:
                        out[i] = False
                        break
        for members in same_y.values():
            if len(members) < 3:
                for i in members:
                    out[i] = self._free_in(grid, boxes[i])
                continue
            y0, y1 = boxes[members[0]][1], boxes[members[0]][3]
            left = min(boxes[i][0] for i in members)
            right = max(boxes[i][2] for i in members)
            spans = [
                (bx0, bx1)
                for bx0, by0, bx1, by1 in self._edges_in(grid, (left, y0, right, y1))
                if y0 < by1 and by0 < y1
            ]
            for i in members:
                x0, x1 = boxes[i][0], boxes[i][2]
                for bx0, bx1 in spans:
                    if x0 < bx1 and bx0 < x1:
                        out[i] = False
                        break
        return out

    @staticmethod
    def cells_of(e: _Edges) -> list[_Cell]:
        """The cells of the box `e` (as `free` finds them)."""
        floor, size = math.floor, _CELL
        rows = range(floor(e[1] / size), floor(e[3] / size) + 1)
        return [(cx, cy) for cx in range(floor(e[0] / size), floor(e[2] / size) + 1) for cy in rows]

    @staticmethod
    def _edges_in(grid: dict[_Cell, list[_Edges]], e: _Edges) -> set[_Edges]:
        """The edges of the boxes of `grid` in the cells of the box `e`."""
        found: set[_Edges] = set()
        get = grid.get
        for cx in _cell_range(e[0], e[2]):
            for cy in _cell_range(e[1], e[3]):
                here = get((cx, cy))
                if here:
                    found.update(here)
        return found

    def _free_in(self, grid: dict[_Cell, list[_Edges]], e: _Edges) -> bool:
        x0, y0, x1, y1 = e
        for bx0, by0, bx1, by1 in self._edges_in(grid, e):
            if x0 < bx1 and bx0 < x1 and y0 < by1 and by0 < y1:
                return False
        return True

    def note(self, boxes: Iterable[_Edges]) -> None:
        """Note the cells of `boxes` as looked at (while `reading`; with `free_all`)."""
        if not self.reading:
            return
        floor, size = math.floor, _CELL
        rows: dict[tuple[float, float], set[int]] = {}  # by left and right edge
        for x0, y0, x1, y1 in boxes:
            found = rows.get((x0, x1))
            if found is None:
                found = rows[x0, x1] = set()
            found.update(range(floor(y0 / size), floor(y1 / size) + 1))
        reads = self.box_reads
        for (x0, x1), here in rows.items():
            reads.update(
                (cx, cy) for cx in range(floor(x0 / size), floor(x1 / size) + 1) for cy in here
            )

    def covers(self, boxes: Sequence[_Edges], blocks: int, count: int) -> list[tuple[float, float]]:
        """`covered` of each box. The boxes of the same left and right edges (the places of a
        label on, above and below its line) find the boxes of their common cells once; each
        sums the boxes it touches in the order of `taken`, as `covered` does (SPD-06)."""
        out: list[tuple[float, float]] = [(0, 0)] * len(boxes)
        same_x: dict[tuple[float, float], list[int]] = {}
        for i, e in enumerate(boxes):
            same_x.setdefault((e[0], e[2]), []).append(i)
        cells, cell_edges = self.cells, self.cell_edges
        self.note(boxes)
        for (x0, x1), members in same_x.items():
            top = min(boxes[i][1] for i in members)
            bottom = max(boxes[i][3] for i in members)
            near: dict[int, _Edges] = {}
            for cell in self.cells_of((x0, top, x1, bottom)):
                found = cells.get(cell)
                if found is None:
                    continue
                for k, b in zip(found, cell_edges[cell], strict=True):
                    if k >= count:
                        break
                    if b[2] <= x0 or b[0] >= x1 or b[3] <= top or b[1] >= bottom:
                        continue  # apart from all of them
                    near[k] = b
            in_order = sorted(near.items())
            for i in members:
                e = boxes[i]
                y0, y1 = e[1], e[3]
                out[i] = _areas(
                    e, [kb for kb in in_order if y0 < kb[1][3] and kb[1][1] < y1], blocks
                )
        return out

    def _free_between(self, e: _Edges, here: list[_Cell], lo: int, hi: int) -> bool:
        x0, y0, x1, y1 = e
        cells, cell_edges = self.cells, self.cell_edges
        for cell in here:
            found = cells.get(cell)
            if found is None:
                continue
            first = bisect_left(found, lo)
            for bx0, by0, bx1, by1 in cell_edges[cell][first : bisect_left(found, hi, first)]:
                if x0 < bx1 and bx0 < x1 and y0 < by1 and by0 < y1:
                    return False
        return True

    def _below(self, hi: int) -> dict[_Cell, list[_Edges]]:
        """The edges of the boxes number 0 to `hi` - 1 by cell (made once: those boxes are all
        there and do not change)."""
        grid = self.below.get(hi)
        if grid is None:
            grid = self.below[hi] = {}
            for cell, found in self.cells.items():
                end = bisect_left(found, hi)
                if end:
                    grid[cell] = self.cell_edges[cell][:end]
        return grid

    def _from(self, lo: int) -> dict[_Cell, list[_Edges]]:
        """The edges of the boxes from number `lo` on by cell (kept up to date by `sync`)."""
        grid = self.after.get(lo)
        if grid is None:
            grid = self.after[lo] = {}
            for cell, found in self.cells.items():
                first = bisect_left(found, lo)
                if first < len(found):
                    grid[cell] = self.cell_edges[cell][first:]
        return grid

    def covered(self, e: _Edges, blocks: int, count: int) -> tuple[float, float]:
        """The area that the box `e` has in common (`_covered`) with the first `blocks` boxes of
        `taken`, and with the boxes from there to number `count` - 1, each added in the order of
        `taken`: a box that does not touch `e` adds nothing, so each sum is the same number as
        the sum over all of those boxes. Only the boxes that touch `e` are put in that order
        (SPD-06)."""
        x0, y0, x1, y1 = e
        floor, size = math.floor, _CELL
        cols = range(floor(x0 / size), floor(x1 / size) + 1)
        rows = range(floor(y0 / size), floor(y1 / size) + 1)
        here = [(cx, cy) for cx in cols for cy in rows]
        if self.reading:
            self.box_reads.update(here)
        cells, cell_edges = self.cells, self.cell_edges
        touch: set[int] = set()
        for cell in here:
            found = cells.get(cell)
            if found is None:
                continue
            for k, (bx0, by0, bx1, by1) in zip(found, cell_edges[cell], strict=True):
                if k >= count:
                    break
                if bx1 <= x0 or bx0 >= x1 or by1 <= y0 or by0 >= y1:
                    continue  # apart: adds nothing
                touch.add(k)
        edges = self.edges
        return _areas(e, [(k, edges[k]) for k in sorted(touch)], blocks)

    def runs_near(self, e: _Edges, own: int) -> list[_Run]:
        """The runs of the lines other than line `own` in the cells of the box `e`, in order."""
        found: set[int] = set()
        for cell in self._box_cells_of_runs(e):
            found.update(self.run_cells.get(cell, ()))
        runs = self.runs
        return [(runs[k][1], runs[k][2]) for k in sorted(found) if runs[k][0] != own]

    def _box_cells_of_runs(self, e: _Edges) -> list[_Cell]:
        out = [(cx, cy) for cx in _cell_range(e[0], e[2]) for cy in _cell_range(e[1], e[3])]
        if self.reading:
            self.run_reads.update(out)
        return out

    def crossed(self, a: Point, b: Point, own: int) -> bool:
        """True when a run of a line other than line `own` crosses the way from `a` to `b`
        (`_crossing`)."""
        cells, runs = self.run_cells, self.runs
        way = _segment_cells(a, b, _CELL)
        if self.reading:
            self.run_reads.update(way)
        for cell in way:
            for k in cells.get(cell, ()):
                n, r, s = runs[k]
                if n != own and _crossing(a, b, r, s) is not None:
                    return True
        return False

    def read(self) -> None:
        """Note the cells looked at from now on (`box_reads`, `run_reads`)."""
        self.reading = True
        self.box_reads, self.run_reads = set(), set()

    def held(
        self,
        box_cells: Collection[_Cell],
        run_cells_of: Collection[_Cell],
        own: int,
        blocks: int,
        known: tuple[object, ...] | None = None,
    ) -> tuple[object, ...] | None:
        """What the cells hold for a label of line `own`: the edges of the boxes of `taken` in
        `box_cells` in their order, each with whether it is a block, and the runs in
        `run_cells_of` in their order, each with whether it is of line `own`. A place worked out
        from cells that held the same is the same place (`_placed`). Written in a shorter form
        that is equal exactly when the long one is (SPD-06): the numbers of the boxes rise and
        the blocks are the first boxes of `taken`, so the blocks are the first boxes of the
        list (their count says which); the runs of a line follow each other, so the runs of
        line `own` are one stretch of the list (its first and end position; (0, 0) for none).
        With `known`: None as soon as the boxes differ from the boxes of `known`."""
        cells, edges = self.cells, self.edges
        boxes: set[int] = set()
        for cell in box_cells:
            boxes.update(cells.get(cell, ()))
        in_order = sorted(boxes)
        del in_order[bisect_left(in_order, len(edges)) :]
        held_boxes = (tuple(map(edges.__getitem__, in_order)), bisect_left(in_order, blocks))
        if known is not None and held_boxes != known[:2]:
            return None  # (not what `known` holds: the runs need not be looked at)
        run_cells = self.run_cells
        found: set[int] = set()
        for cell in run_cells_of:
            found.update(run_cells.get(cell, ()))
        runs = sorted(found)
        mine = (0, 0)
        if 0 <= own < len(self.line_runs) - 1:
            first = bisect_left(runs, self.line_runs[own])
            end = bisect_left(runs, self.line_runs[own + 1], first)
            if first < end:
                mine = (first, end)
        return (*held_boxes, tuple(map(self.run_points.__getitem__, runs)), mine)


def _areas(e: _Edges, boxes: Sequence[tuple[int, _Edges]], blocks: int) -> tuple[float, float]:
    """The sums of `_Index.covered` over the boxes (number, edges; numbers rising) that touch the
    box `e`: on the first `blocks` boxes, on the rest."""
    x0, y0, x1, y1 = e
    on_blocks: float = 0  # as sum(): an int 0, then the areas
    on_labels: float = 0
    for k, (bx0, by0, bx1, by1) in boxes:
        w = min(x1, bx1) - max(x0, bx0)
        h = min(y1, by1) - max(y0, by0)
        if w > 0.0 and h > 0.0:
            if k < blocks:
                on_blocks += w * h
            else:
                on_labels += w * h
    return on_blocks, on_labels


def _label_place(
    points: Sequence[tuple[float, float]],
    where: float,
    width: float,
    taken: list[Box],
    least: bool = False,
    blocks: int = 0,
    ceiling: float | None = None,
    others: Sequence[Sequence[tuple[float, float]]] = (),
    bundles: bool = False,
    index: _Index | None = None,
    own: int = -1,
) -> tuple[float, float]:
    """Where along the line its label goes, in this order of choice:
    1. the first place on the line or just above or below it (from `where` outward) that covers
       no block and no label placed before, with no other line between it and its own line;
    2. the nearest place further off the line (above or below it, then beside it) that covers
       nothing, with a little air to the blocks and no other line between it and its line;
    3. the first place of 1. that covers nothing, though another line runs between;
    4. the place of 1. that covers the least (a block, one of the first `blocks` boxes of
       `taken`, counting far more than a label) when it covers no block;
    5. the place of 2. that covers no block and the fewest labels; else that of 4.
    Before 1. and 2. take a place that has another line running through it alongside its own
    line (a bundle of parallel lines, VIS2-14), they are tried without such places: the label
    goes where its line leaves the bundle, or beside the bundle for its outer lines. Only with
    `bundles` (right-angle lines, where bundles run exactly parallel): straight lines are drawn
    as before.
    So a label never hides a block name while there is room for it near its line (labels hid
    "Payload", "PCDU" and "Battery": VIS-02; "Battery line: W202" covered BOB and BATSIM in the
    flatsat example), and a label off its line does not read as the label of another one ("RS422
    data nominal" sat above the redundant line in the satellite example). `others`: the points
    of the other lines. `ceiling`: no place off the line goes above it (the title is there).
    `least` is kept for the callers; the place is added to `taken`. `index`: the boxes of
    `taken` and the runs of all lines by grid cell (`_Index`), with `own` the number of this
    line in it (instead of `others`); None makes one. The index only finds the boxes and runs
    near a place sooner, and a place is tested by its edges, worked out as the `Box` of the
    place would: the place is the same with or without it (LAG-01)."""
    w, h = width + 6.0, SMALL_SIZE * 1.5
    steps = [0.5 + k * 0.05 * sign for k in range(1, 10) for sign in (-1, 1)]
    tries = (where, 0.5, *steps)
    # on the line first; then just above or below it (a short line between crowded blocks)
    places = [(t, 0.0, 0.0) for t in tries] + [
        (t, 0.0, k * h) for k in (-1, 1, -2, 2) for t in tries
    ]
    if index is None:
        index, own = _Index(taken, [*others, points]), len(others)
    index.sync()
    count = len(taken)  # the boxes taken before this label (the place is added at the end)
    free, covered = index.free, index.covered
    on_line: dict[float, Point] = {}

    def anchor(t: float) -> Point:
        found = on_line.get(t)
        if found is None:
            found = on_line[t] = _along(points, t)
        return found

    def box_at(place: tuple[float, float, float]) -> _Edges:
        """The edges of the box of the label at `place` (the left and top of its `Box`, and
        those plus its width and height)."""
        x, y = anchor(place[0])
        left, top = x + place[1] - w / 2, y + place[2] - h / 2
        return left, top, left + w, top + h

    def take(e: _Edges) -> tuple[float, float]:
        taken.append(Box(e[0], e[1], w, h))
        return e[0] + w / 2, e[1] + h / 2

    far_places: list[Place] = []  # made only when a label does not fit near its line
    far_edges: list[_Edges] = []  # their boxes

    def far() -> list[Place]:
        if not far_places:
            for p in _off_line(tries, w, h):
                e = box_at(p)
                if ceiling is None or e[1] >= ceiling:
                    far_places.append(p)
                    far_edges.append(e)
        return far_places

    def room(e: _Edges) -> _Edges:
        """The box `e` with `AIR` around it."""
        left, top = e[0] - AIR, e[1] - AIR
        return left, top, left + (w + 2 * AIR), top + (h + 2 * AIR)

    def roomy(e: _Edges) -> bool:
        return free(room(e), 0, blocks)

    far_rooms: list[_Edges] = []  # the boxes of the far places with `AIR` around them
    far_roomy: list[bool] = []  # whether each covers no block (`roomy`)

    def roomy_far() -> list[bool]:
        """`roomy` of each far place, tested together (`_Index.free_all`, SPD-06); the cells
        looked at are noted by the caller (`_Index.note`)."""
        if not far_rooms:
            far()
            wide, high = w + 2 * AIR, h + 2 * AIR
            far_rooms.extend(
                (e[0] - AIR, e[1] - AIR, (e[0] - AIR) + wide, (e[1] - AIR) + high)
                for e in far_edges
            )
            far_roomy.extend(index.free_all(far_rooms, 0, blocks))
        return far_roomy

    def far_choice() -> Place | None:
        """The first far place that is `roomy`, covers no label and has no other line between
        it and its line (the cells of the places tried up to it are noted)."""
        ok = roomy_far()
        tried, found = len(ok), None
        quiet, cells_of = index.free_here, index.cells_of
        for k in itertools.compress(range(len(ok)), ok):
            e = far_edges[k]
            # (the cells of `e` are among the cells of its box with air around it, noted below)
            if quiet(e, cells_of(e), blocks, count) and plain(far_places[k], e):
                tried, found = k + 1, far_places[k]
                break
        index.note(far_rooms[:tried])
        return found

    def plain(place: tuple[float, float, float], e: _Edges) -> bool:
        """No other line runs between the label and its own line."""
        return not index.crossed(anchor(place[0]), (e[0] + w / 2, e[1] + h / 2), own)

    def nearest_plain(e: _Edges) -> bool:
        """No other line runs between the label and the nearest point of its own line, and that
        point is not an end of the line (a label past the end of its line belongs to none)."""
        centre = (e[0] + w / 2, e[1] + h / 2)
        foot = _foot(points, centre)
        if min(math.dist(foot, points[0]), math.dist(foot, points[-1])) < 1.0:
            return False
        return not index.crossed(foot, centre, own)

    def unbundled(place: tuple[float, float, float], e: _Edges) -> bool:
        """No other line runs through the label alongside its own line (VIS2-14: in a bundle of
        parallel lines a label on one line was written across the strokes of its neighbours)."""
        if not bundles:
            return True
        hx, hy = heading(place[0])
        box = Box(e[0], e[1], w, h)
        for r, s in index.runs_near(e, own):
            length = math.dist(r, s)
            if not length:
                continue
            sx, sy = (s[0] - r[0]) / length, (s[1] - r[1]) / length
            if abs(hx * sy - hy * sx) < PARALLEL_SIN and _run_in_box(r, s, box):
                return False
        return True

    headings: dict[float, tuple[float, float]] = {}

    def heading(t: float) -> tuple[float, float]:
        if t not in headings:
            headings[t] = _heading(points, t)
        return headings[t]

    def labels(e: _Edges) -> float:
        return covered(e, blocks, count)[1]

    least_covered: list[Place] = []

    def fallback() -> Place:  # worked out once
        if not least_covered:
            areas = index.covers([box_at(p) for p in places], blocks, count)
            scores = [
                BLOCK_COVER * on_blocks + on_labels + (1.0 if place[2] else 0.0)
                for place, (on_blocks, on_labels) in zip(places, areas, strict=True)
            ]
            least_covered.append(places[min(range(len(places)), key=scores.__getitem__)])
        return least_covered[0]

    def clear_fallback() -> Place | None:
        place = fallback()
        return place if free(box_at(place), 0, blocks) else None

    def bundle_choice() -> Place | None:
        """With `bundles`: a place on the line with no parallel neighbour through it; else, when
        only such places were free (a bundle, not a crowd), one beside the bundle (the outer
        line of a bundle); else the first free place on the line, as without bundles. The far
        places are only tried for a line in a bundle, so a crowded diagram costs no more."""
        near = _first(places, box_at, lambda p, b: free(b, 0, count) and plain(p, b))
        if near is None or not bundles or unbundled(near, box_at(near)):
            return near
        later = places[places.index(near) + 1 :]  # the places before `near` are not free
        found = _first(
            later, box_at, lambda p, b: unbundled(p, b) and free(b, 0, count) and plain(p, b)
        )
        if found is not None:
            return found
        reach = w / 2 + 6 * h  # beside the bundle: near it, not across the sheet
        beside = _first(
            [p for p in far() if math.hypot(p[1], p[2]) <= reach],
            box_at,
            lambda p, b: (
                unbundled(p, b)
                and roomy(b)
                and free(b, blocks, count)
                and nearest_plain(b)
                and plain(p, b)
            ),
        )
        return beside if beside is not None else near

    choices: tuple[Callable[[], Place | None], ...] = (
        bundle_choice,
        far_choice,
        lambda: _first(places, box_at, lambda p, b: free(b, 0, count)),
        clear_fallback,
        lambda: min(  # (after `far_choice` tried and noted every far place)
            itertools.compress(far(), roomy_far()), key=lambda p: labels(box_at(p)), default=None
        ),
    )
    found = (c() for c in choices)
    return take(box_at(next((c for c in found if c is not None), None) or fallback()))


@functools.lru_cache(maxsize=4096)
def _off_line(tries: tuple[float, ...], w: float, h: float) -> tuple[Place, ...]:
    """The places of a label of width `w` and height `h` off its line (part along the line,
    shift right, shift down), nearest first: above or below the line, then beside it (kept for
    the same `tries`, `w` and `h`, SPD-06)."""
    far = [(t, 0.0, k * h / 2 * sign) for k in range(5, 25) for sign in (-1, 1) for t in tries]
    far += [
        (t, (w / 2 + k * h / 2) * sign, 0.0)
        for k in range(1, 13)
        for sign in (-1, 1)
        for t in tries
    ]
    return tuple(sorted(far, key=lambda place: math.hypot(place[1], place[2])))


def _first(
    places: Sequence[Place],
    box_at: Callable[[Place], _Edges],
    ok: Callable[[Place, _Edges], bool],
) -> Place | None:
    """The first of `places` whose box is `ok` (None: none)."""
    return next((p for p in places if ok(p, box_at(p))), None)


BLOCK_COVER = 20.0  # how much worse a label on a block is than a label on a label
AIR = 3.0  # between a block and a label put off its line


def _label(i: Interface, st: LinkStatus | None) -> str:
    if st is None:
        return i.label
    text = st.text or STATE_STYLE[st.state][3]
    return f"{i.label}: {text}" if text else i.label


def _label_shapes(
    lines: Lines,
    status: Mapping[str, LinkStatus],
    dx: float,
    dy: float,
    taken: list[Box],
    least: bool = False,
    types: Types = SHIPPED,
    blocks: int = 0,
    ceiling: float | None = None,
    square: bool = False,
) -> list[Shape]:
    """The labels of the interface lines, placed where they cover no block and no label (see
    `_label_place`; `blocks`: the number of block boxes at the start of `taken`; `ceiling`: no
    label put off its line goes above it; `square`: right-angle lines, labels kept off bundles
    of parallel lines)."""
    out: list[Shape] = []
    texts = [_label(i, status.get(i.id)) for i, _, _ in lines]
    places = _placed(lines, texts, taken, least, blocks, ceiling, square)
    for (i, pts, _), label, (mx, my) in zip(lines, texts, places, strict=True):
        st = status.get(i.id)
        wide = text_width(label, SMALL_SIZE)
        colour = _line_look(types, i.type)[0]
        if st is not None and st.state in (PROBLEM, OPEN):
            colour = str(STATE_STYLE[st.state][0])
        key = item_key("interface", i.id)
        bold = st is not None and st.highlight
        leader = _leader(pts, (mx, my), wide)
        if leader is not None:
            (ax, ay), (bx, by) = leader
            out.append(
                Line(((ax + dx, ay + dy), (bx + dx, by + dy)), colour, LEADER_WIDTH, (), key)
            )
        out.append(Text(mx + dx, my + dy, label, SMALL_SIZE, colour, bold, "middle", PAPER, key))
    return out


LEADER_WIDTH = 0.8  # the thin line from a label put off a short line to that line (VIS7-11)

_PLACED_KEEP = 8  # the label places of this many drawings are kept (`_placed`)
_PLACED_LOCK = threading.Lock()
_SPOTS_KEEP = 50000  # the places of this many labels are kept (`_placed`)
_SPOTS_EACH = 2  # the places kept for one label (its line, width and text)
_Spot = tuple[frozenset[_Cell], frozenset[_Cell], tuple[object, ...], Point, Box]
_SPOTS: OrderedDict[tuple[object, ...], list[_Spot]] = OrderedDict()


class _Trace(NamedTuple):
    """What the label places of a drawing were worked out from (`_placed`, SPD-06): the number
    of block boxes, the number of boxes taken before the labels, the edges of all boxes taken
    (with the labels), the runs of the lines, the first run of each line, and the key and the
    kept place (`_SPOTS`) of each label."""

    blocks: int
    first: int
    edges: tuple[_Edges, ...]
    runs: tuple[_Run, ...]
    line_runs: tuple[int, ...]
    labels: tuple[tuple[object, ...], ...]
    spots: tuple[_Spot, ...]


_PLACED: OrderedDict[
    tuple[object, ...], tuple[tuple[Point, ...], tuple[Box, ...], _Trace | None]
] = OrderedDict()
_LAST: list[_Trace | None] = [None]  # the trace of the last drawing (`_placed`)


def _trace_changes(
    last: _Trace, index: _Index, blocks: int, first: int
) -> tuple[set[_Cell], set[_Cell]] | None:
    """The cells where the boxes taken before the labels (`first` of them, the first `blocks`
    of them the blocks) and the runs of the lines of `index` differ from those of the drawing
    of `last`; None when the two cannot be compared so. The blocks are compared one by one,
    the runs too (as many, the same runs to each line). The other boxes (the subsystem names
    and the crossings of the lines, whose number changes when a block moves) are compared as
    lists: a box that is in one list more often than in the other is a change (its cells, in
    both drawings), and without those boxes the two lists must be the same, in the same order.
    So the boxes that touch cells without a change are the same boxes in the same order in
    both drawings, as `_Index.held` compares them."""
    if (
        last.blocks != blocks
        or last.line_runs != tuple(index.line_runs)
        or len(last.runs) != len(index.run_points)
        or blocks > min(first, last.first)
    ):
        return None
    edges = index.edges
    changed: set[_Cell] = set()
    for k in range(blocks):
        if last.edges[k] != edges[k]:
            changed.update(_Index.cells_of(last.edges[k]))
            changed.update(_Index.cells_of(edges[k]))
    old, new = last.edges[blocks : last.first], tuple(edges[blocks:first])
    if old != new:
        had, has = Counter(old), Counter(new)
        differ = {e for e in had.keys() | has.keys() if had[e] != has[e]}
        if [e for e in old if e not in differ] != [e for e in new if e not in differ]:
            return None
        for e in differ:
            changed.update(_Index.cells_of(e))
    moved: set[_Cell] = set()
    for (r, s), (p, q) in zip(last.runs, index.run_points, strict=True):
        if (r, s) != (p, q):
            moved.update(_segment_cells(r, s, _CELL))
            moved.update(_segment_cells(p, q, _CELL))
    return changed, moved


def _placed(
    lines: Lines,
    texts: Sequence[str],
    taken: list[Box],
    least: bool,
    blocks: int,
    ceiling: float | None,
    square: bool,
) -> tuple[Point, ...]:
    """The centre of the label of each line (`_label_place`, in the order of `lines`), with the
    places added to `taken`. The places depend only on the points of the lines, the label texts
    and what was taken before, not on the state colour or the halo of the open harness: the
    places of a drawing with the same input are kept and given again, so that opening a harness
    (only its halo changes) does not place every label of a big diagram again (LAG-02).
    The place of each label is kept too, with what it depends on (LAG-01): its line, its width
    and text, and what the cells of `_Index` that `_label_place` looked at held (the boxes taken
    before it and the runs of the other lines there). Where the same label finds its cells
    holding the same again, it gets the same place without trying the places again: after a
    block moved, only the labels whose surroundings changed are placed again, and the drawing
    is the same as one with every label placed from the start."""
    key = (
        tuple(
            (tuple((float(x), float(y)) for x, y in pts), where, text)
            for (_, pts, where), text in zip(lines, texts, strict=True)
        ),
        tuple(taken),
        least,
        blocks,
        ceiling,
        square,
    )
    with _PLACED_LOCK:
        hit = _PLACED.get(key)
        if hit is not None:
            _PLACED.move_to_end(key)
            _LAST[0] = hit[2]
        last = _LAST[0]
    if hit is not None:
        taken.extend(hit[1])
        return hit[0]
    first = len(taken)
    index = _Index(taken, [line[1] for line in lines])
    index.sync()
    # The trace of the last drawing (SPD-06): a label whose kept place held what its cells
    # held in the last drawing, where no box before it and no run that differs from the last
    # drawing touches those cells, finds them holding the same again, without `held`.
    changes = None if last is None else _trace_changes(last, index, blocks, first)
    if changes is None:
        last = None
    changed, moved = changes or (set(), set())
    places = []
    labels: list[tuple[object, ...]] = []
    used: list[_Spot] = []
    for n, ((_, pts, where), text) in enumerate(zip(lines, texts, strict=True)):
        stop_point()  # a drawing in the Workbench worker that a newer change replaced
        wide = text_width(text, SMALL_SIZE)
        label = (key[0][n][0], where, wide, least, ceiling, square)
        labels.append(label)
        index.sync()
        if last is not None and n:
            if n > len(last.labels):
                last = None  # (the last drawing had fewer labels)
            else:
                old, new = last.edges[last.first + n - 1], index.edges[first + n - 1]
                if old != new:
                    changed.update(_Index.cells_of(old))
                    changed.update(_Index.cells_of(new))
        with _PLACED_LOCK:
            spots = list(_SPOTS.get(label, ()))
            if spots:
                _SPOTS.move_to_end(label)
        known = None
        if last is not None and n < len(last.labels) and last.labels[n] == label:
            kept = last.spots[n]
            if (
                any(s is kept for s in spots)
                and changed.isdisjoint(kept[0])
                and moved.isdisjoint(kept[1])
            ):
                known = kept
                if kept is not spots[0]:  # the first kept place that holds the same wins
                    s = spots[0]
                    if index.held(s[0], s[1], n, blocks, s[2]) == s[2]:
                        known = s
        if known is None:
            known = next(
                (s for s in spots if index.held(s[0], s[1], n, blocks, s[2]) == s[2]),
                None,
            )
        if known is not None:
            taken.append(known[4])
            places.append(known[3])
            used.append(known)
            continue
        index.read()
        place = _label_place(
            pts, where, wide, taken, least, blocks, ceiling, bundles=square, index=index, own=n
        )
        index.reading = False
        box_cells, run_cells = frozenset(index.box_reads), frozenset(index.run_reads)
        spot = (box_cells, run_cells, index.held(box_cells, run_cells, n, blocks), place, taken[-1])
        places.append(place)
        used.append(spot)
        with _PLACED_LOCK:
            _SPOTS[label] = [spot, *spots][:_SPOTS_EACH]
            _SPOTS.move_to_end(label)
            while len(_SPOTS) > _SPOTS_KEEP:
                _SPOTS.popitem(last=False)
    index.sync()
    trace = _Trace(
        blocks,
        first,
        tuple(index.edges),
        tuple(index.run_points),
        tuple(index.line_runs),
        tuple(labels),
        tuple(used),
    )
    found = (tuple(places), tuple(taken[first:]), trace)
    with _PLACED_LOCK:
        _PLACED[key] = found
        _LAST[0] = trace
        while len(_PLACED) > _PLACED_KEEP:
            _PLACED.popitem(last=False)
    return found[0]


def _length(points: Sequence[tuple[float, float]]) -> float:
    return sum(math.dist(a, b) for a, b in zip(points, points[1:], strict=False))


def _leader(
    points: Sequence[tuple[float, float]], centre: tuple[float, float], width: float
) -> tuple[tuple[float, float], tuple[float, float]] | None:
    """The thin line from the label at `centre` (`width` wide) to its line, when the line is
    shorter than its label and the label had to go off it: "Battery line: W202" of the short
    link BOB-BATSIM floated above the two blocks, beside the label of another line (VIS7-11).
    None for a label on or just beside its line, or of a line long enough to hold it."""
    if len(points) < 2 or _length(points) >= width:
        return None
    w, h = width + 6.0, SMALL_SIZE * 1.5
    foot = _foot(points, centre)
    left, top = centre[0] - w / 2, centre[1] - h / 2
    edge = (min(max(foot[0], left), left + w), min(max(foot[1], top), top + h))
    if math.dist(foot, edge) < h:  # next to its line: no leader needed
        return None
    return foot, edge


PORT_PAD = (4.0, 2.0)  # between a box connector name in a block and its side, its top or bottom


def _text_box(x: float, y: float, width: float, size: float = SMALL_SIZE, high: float = 1.5) -> Box:
    """The box of a text of `width` centred at (x, y), `high` times the size high."""
    return Box(x - width / 2, y - size * high / 2, width, size * high)


def _port_place(block: Box, end: tuple[float, float], width: float) -> tuple[float, float]:
    """Where the name of the box connector of a line end goes inside its block: at the point
    `end` where the line meets the border, moved in from that border."""
    x, y = end
    h = SMALL_SIZE
    across, down = PORT_PAD
    right, bottom = block.x + block.width, block.y + block.height
    sides = {
        "left": abs(x - block.x),
        "right": abs(x - right),
        "top": abs(y - block.y),
        "bottom": abs(y - bottom),
    }
    side = min(sides, key=lambda k: sides[k])
    if side == "left":
        x = block.x + across + width / 2
    elif side == "right":
        x = right - across - width / 2
    elif side == "top":
        y = block.y + down + h / 2
    else:
        y = bottom - down - h / 2
    x = min(max(x, block.x + across + width / 2), right - across - width / 2)
    y = min(max(y, block.y + down + h / 2), bottom - down - h / 2)
    return x, y


def _port_places(block: Box, end: tuple[float, float], width: float) -> list[tuple[float, float]]:
    """The places of the name of a box connector inside its block, nearest first: where the
    line meets the border (`_port_place`), then moved along that side, a line height at a time,
    up to two lines each way. The name of a port beside the picture of a block went onto the
    line instead and hid a short line between two blocks ("J1 OUT" between BOB and BATSIM,
    VIS7-11)."""
    x, y = _port_place(block, end, width)
    step = SMALL_SIZE + 2.0
    across, down = PORT_PAD
    left, right = block.x + across + width / 2, block.x + block.width - across - width / 2
    top, bottom = block.y + down + SMALL_SIZE / 2, block.y + block.height - down - SMALL_SIZE / 2
    on_side = abs(x - left) < 0.5 or abs(x - right) < 0.5  # a left or right side: move up/down
    out = [(x, y)]
    for k in (1, -1, 2, -2):
        if on_side:
            moved = (x, min(max(y + k * step, top), bottom))
        else:
            moved = (min(max(x + k * (width / 2 + step), left), right), y)
        if moved not in out:
            out.append(moved)
    return out


def _line_end_place(
    points: Sequence[tuple[float, float]], at_start: bool, width: float
) -> tuple[float, float]:
    """Where the name of the box connector of a line end goes when the block has no room for
    it: on the line, just off the block (at most halfway along the first segment)."""
    p, q = (points[0], points[1]) if at_start else (points[-1], points[-2])
    length = math.dist(p, q)
    if not length:
        return p
    t = min((width / 2 + 6.0) / length, 0.5)
    return p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t


def _end_shapes(
    diagram: Diagram,
    lines: Lines,
    status: Mapping[str, LinkStatus],
    boxes: Mapping[str, Box],
    dx: float,
    dy: float,
    taken: list[Box],
    notes: Mapping[str, str] | None = None,
) -> list[Shape]:
    """The box connectors at the two ends of each built line (`LinkStatus.ends`, roadmap R30):
    inside its block where the line meets it, as the port of the block; where that would cover
    the name of the block, its models or another connector name, on the line just off the block
    (that place is added to `taken`, so that the line labels keep off it). `notes`: the line
    above the name of a partner block of a subsystem view (R29), which moves its texts."""
    out: list[Shape] = []
    inside = _Boxes()
    for block in diagram.blocks:
        stop_point()  # (the window paints first, LAG3-01)
        b = boxes.get(block.name)
        if b is None:
            continue
        cy = b.centre[1]
        wide = text_width(block.name, NAME_SIZE)
        note = (notes or {}).get(block.name, "")
        cx, pic, size = _face(block, b, diagram.types, note)
        if pic is not None:
            inside.append(Box(b.x + ICON_LEFT, cy - size / 2, size, size))
        name_y, models_y = (cy + 1.0, cy + 17.0) if note else (cy - 8.0, cy + 11.0)
        if note:
            inside.append(_text_box(cx, cy - 15.0, text_width(note, SMALL_SIZE), high=1.0))
        inside.append(_text_box(cx, name_y, wide, NAME_SIZE, 1.0))
        inside.append(
            _text_box(
                cx, models_y, text_width(_models_line(block, diagram.types), SMALL_SIZE), high=1.0
            )
        )
    for i, pts, _ in lines:
        stop_point()
        st = status.get(i.id)
        if st is None or len(pts) < 2:
            continue
        key = item_key("interface", i.id)
        colour = _line_look(diagram.types, i.type)[0]
        for text, name in ((st.ends[0], i.from_block), (st.ends[1], i.to_block)):
            b = boxes.get(name)
            if not text or b is None:
                continue
            at_start = math.dist(pts[0], b.centre) <= math.dist(pts[-1], b.centre)
            width = text_width(text, SMALL_SIZE)
            fits = width + 2 * PORT_PAD[0] <= b.width
            spot = None
            if fits:
                end = pts[0] if at_start else pts[-1]
                spot = next(
                    (
                        (xy, box)
                        for xy in _port_places(b, end, width)
                        for box in (_text_box(*xy, width + 4.0, high=1.0),)
                        if not inside.meets(box)
                    ),
                    None,
                )
            if spot is not None:
                (x, y), box = spot
                inside.append(box)
                out.append(
                    Text(x + dx, y + dy, text, SMALL_SIZE, colour, True, "middle", None, key)
                )
                continue
            x, y = _line_end_place(pts, at_start, width)
            taken.append(_text_box(x, y, width + 6.0))
            out.append(Text(x + dx, y + dy, text, SMALL_SIZE, colour, False, "middle", PAPER, key))
    return out
