# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The grid of cells through which the labels of the lines of the block diagram find what they
keep off (`_Index`: the boxes taken and the runs of the lines by cell, LAG-01), its tests of
many places of a label at once, and the trace of the label places of the last drawing (SPD-06),
for `labels`."""

from __future__ import annotations

import math
from bisect import bisect_left
from collections import Counter
from collections.abc import Collection, Iterable, Sequence
from typing import NamedTuple

from hds.block_outputs.base import Point, stop_point
from hds.block_outputs.jumps import _crossing, _segment_cells
from hds.blocks import Box

_CELL = 32.0  # the side of a cell of `_Index` (about two label heights)

_Run = tuple[Point, Point]
_Edges = tuple[float, float, float, float]  # of a box: left, top, right (x + width), bottom
_Cell = tuple[int, int]


def _cell_range(lo: float, hi: float) -> range:
    return range(math.floor(lo / _CELL), math.floor(hi / _CELL) + 1)


def _merged(spans: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """The spans (from, to) joined where they overlap or touch: the cells of a joined span
    (`_cell_range`) are the cells of the spans in it."""
    spans.sort()
    out = [spans[0]]
    for lo, hi in spans[1:]:
        last_lo, last_hi = out[-1]
        if lo <= last_hi:
            if hi > last_hi:
                out[-1] = (last_lo, hi)
        else:
            out.append((lo, hi))
    return out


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
        """Note the cells of `boxes` as looked at (while `reading`; with `free_all`). The boxes
        of the same left and right edges are noted together: where their tops and bottoms
        overlap, the rows of their cells are the rows from the top of the first to the bottom
        of the last of them; so are the columns of the boxes of the same top and bottom."""
        if not self.reading:
            return
        same_x: dict[tuple[float, float], list[tuple[float, float]]] = {}
        for x0, y0, x1, y1 in boxes:
            same_x.setdefault((x0, x1), []).append((y0, y1))
        same_y: dict[tuple[float, float], list[tuple[float, float]]] = {}
        reads = self.box_reads
        for (x0, x1), spans in same_x.items():
            if len(spans) == 1:
                y0, y1 = spans[0]
                same_y.setdefault((y0, y1), []).append((x0, x1))
                continue
            cols = _cell_range(x0, x1)
            for lo, hi in _merged(spans):
                reads.update((cx, cy) for cx in cols for cy in _cell_range(lo, hi))
        for (y0, y1), spans in same_y.items():
            rows = _cell_range(y0, y1)
            for lo, hi in _merged(spans):
                reads.update((cx, cy) for cx in _cell_range(lo, hi) for cy in rows)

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

    def holds(self, spot: _Spot, own: int, blocks: int) -> bool:
        """The cells of the kept place `spot` hold what they held when it was found (`held`)."""
        return self.held(spot[0], spot[1], own, blocks, spot[2]) == spot[2]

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


_Spot = tuple[frozenset[_Cell], frozenset[_Cell], tuple[object, ...], Point, Box]


class _Trace(NamedTuple):
    """What the label places of a drawing were worked out from (`_placed`, SPD-06): the number
    of block boxes, the boxes taken before the labels (the blocks first), the boxes of the
    labels, the runs of the lines, the first run of each line, and the key and the kept place
    (`_SPOTS`) of each label. (The boxes are those of the key and the value of `_PLACED`.)"""

    blocks: int
    before: tuple[Box, ...]
    placed: tuple[Box, ...]
    runs: tuple[_Run, ...]
    line_runs: tuple[int, ...]
    labels: tuple[tuple[object, ...], ...]
    spots: tuple[_Spot, ...]


def _trace_changes(
    last: _Trace, index: _Index, blocks: int, before: Sequence[Box]
) -> tuple[set[_Cell], set[_Cell]] | None:
    """The cells where the boxes taken before the labels (`before`, the first `blocks` of them
    the blocks) and the runs of the lines of `index` differ from those of the drawing of
    `last`; None when the two cannot be compared so. The blocks are compared one by one, the
    runs too (as many, the same runs to each line). The other boxes (the subsystem names and
    the crossings of the lines, whose number changes when a block moves) are compared as
    lists: a box that is in one list more often than in the other is a change (its cells, in
    both drawings), and without those boxes the two lists must be the same, in the same order.
    So the boxes that touch cells without a change are the same boxes in the same order in
    both drawings, as `_Index.held` compares them (a box the same as another has the same
    edges)."""
    if (
        last.blocks != blocks
        or last.line_runs != tuple(index.line_runs)
        or len(last.runs) != len(index.run_points)
        or blocks > min(len(before), len(last.before))
    ):
        return None
    changed: set[_Cell] = set()
    old, new = last.before, before
    for k in range(blocks):
        if old[k] != new[k]:
            changed.update(_Index.cells_of(_edges_of(old[k])))
            changed.update(_Index.cells_of(_edges_of(new[k])))
    old, new = old[blocks:], tuple(new[blocks:])
    if old != new:
        had, has = Counter(old), Counter(new)
        differ = {b for b in had.keys() | has.keys() if had[b] != has[b]}
        if [b for b in old if b not in differ] != [b for b in new if b not in differ]:
            return None
        for b in differ:
            changed.update(_Index.cells_of(_edges_of(b)))
    moved: set[_Cell] = set()
    for (r, s), (p, q) in zip(last.runs, index.run_points, strict=True):
        if (r, s) != (p, q):
            moved.update(_segment_cells(r, s, _CELL))
            moved.update(_segment_cells(p, q, _CELL))
    return changed, moved


def _edges_of(b: Box) -> _Edges:
    """The edges of the box `b` (as `_Index.sync` works them out)."""
    return (b.x, b.y, b.x + b.width, b.y + b.height)


class _Follower:
    """The trace of the last drawing (`last`), followed through the labels of a new drawing
    (SPD-06): a label whose kept place held what its cells held in the last drawing, where no
    box taken before it and no run that differs from the last drawing touches those cells,
    finds them holding the same again, without `_Index.held`."""

    def __init__(
        self,
        last: _Trace | None,
        index: _Index,
        blocks: int,
        before: Sequence[Box],
        taken: Sequence[Box],
    ) -> None:
        changes = None if last is None else _trace_changes(last, index, blocks, before)
        self.last = None if changes is None else last
        self.changed, self.moved = changes or (set(), set())
        self.taken, self.first = taken, len(before)

    def choose(
        self, n: int, label: tuple[object, ...], spots: Sequence[_Spot], index: _Index, blocks: int
    ) -> tuple[_Spot | None, _Spot | None]:
        """For label number `n` (all labels before it taken): the kept place of `spots` that
        the trace vouches for (None: compare them), and the one to leave out of the comparison
        (a change touches its cells, so they hold something else; or, rarely, the same again:
        then the label is placed again, in the same place)."""
        last = self.last
        if last is None:
            return None, None
        if n:
            if n > len(last.placed):
                self.last = None  # (the last drawing had fewer labels)
                return None, None
            old, new = last.placed[n - 1], self.taken[self.first + n - 1]
            if old != new:
                self.changed.update(_Index.cells_of(_edges_of(old)))
                self.changed.update(_Index.cells_of(_edges_of(new)))
        if n >= len(last.labels) or last.labels[n] != label:
            return None, None
        kept = last.spots[n]
        if not any(s is kept for s in spots):
            return None, None
        if not (self.changed.isdisjoint(kept[0]) and self.moved.isdisjoint(kept[1])):
            return None, kept
        if kept is not spots[0] and index.holds(spots[0], n, blocks):
            return spots[0], None  # (the first kept place that holds the same wins)
        return kept, None
