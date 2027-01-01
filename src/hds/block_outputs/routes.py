# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The lines of the block diagram between their blocks (`_lines`): straight, or at right angles
around the blocks (`lines: right-angle`, R254), made so that a moved block leaves the lines away
from it where they were.

Each right-angle line is made in two steps, and each step looks only near the line:

1. **Its way** (`_way`): from block to block with the shapes and the lane search of
   `router._Router`, among the blocks, frame names and borders near its two blocks only (the box
   around the two blocks, `_CORRIDOR` wider; the lanes one `LEG` beside each block, inside that
   box), with no other line in view. Ties of the lane search go by the place of a node, not its
   number (`_search`). So the way of a line depends only on its two blocks and what lies near
   them, and it is kept (`_MEMO`) by exactly that: after a move only the lines near the moved
   block are routed again.
   Then the ways of each line are ranked by their cost and their crossings with the first ways
   of the other lines of its two blocks, near those blocks (`_ranked`).
2. **Apart** (`_Apart`): the lines, the shortest first (then in the order of the file), each
   run that lies on a run of a line placed before it (nearer than `NEAR`, along it), or a line
   end nearer than `SPREAD` to another end on the same side of a block, moved aside by the
   least step that keeps it off the blocks; each line has a track offset of its own (by its
   id), so that lines that do not see each other mostly take other tracks; where the first way
   that fits crosses a line placed at its blocks, the way with the least cost and crossings that
   fits. A straight line may end `STRAIGHT_PAD` off the corners of its blocks. Where no way of the
   line fits, runs may lie half as near (`_LOOSE`); where that does not fit either, the line is
   routed as `_Router` routes it, with the lines placed before it in view, and where it then
   still lies on the track of another line (a full channel), once more on lanes every `NEAR`.
   Only lines that meet move.

The same file always gives the same lines: nothing depends on the order of edits or on what was
drawn before (`_MEMO` holds only what the inputs of a way decide). The router of 6.42 and before
kept each line off every line routed before it, on a grid made from the edges of every
block, so one moved block re-routed lines anywhere in a crowded diagram (LAG4-01, R248)."""

from __future__ import annotations

import heapq
import math
import threading
import zlib
from collections.abc import Sequence
from typing import Any

from hds.block_outputs.base import (
    FRAME_HEAD,
    FRAME_PAD,
    FRAME_SIZE,
    SPREAD,
    Point,
    Points,
    stop_point,
    text_width,
)
from hds.block_outputs.lanes import (
    END_PAD,
    LEG,
    NEAR,
    ROUTE_BEND,
    ROUTE_CROSS,
    ROUTE_HIDDEN,
    SHARED_GAP,
    STRAIGHT_PAD,
    _Grid,
)
from hds.block_outputs.router import (
    _clip,
    _edge_point,
    _offset,
    _right_angle_route,
    _Router,
    _run_hides,
    _runs,
    _side_span,
    _tidy,
    _Tracks,
)
from hds.blocks import RIGHT_ANGLE, Box, Diagram, Interface

_CORRIDOR = 150.0  # how far beside the box around its two blocks a line may run
_KNOWN = END_PAD + 6.0  # the blocks this much further out still count (lanes keep END_PAD off)
_WAYS = 16  # the ways of a line that step 2 may take
_SLOTS = (0.0, 7.0, -7.0, 14.0, -14.0, 21.0, -21.0, 28.0, -28.0)  # a line's own track offset
_LOOSE = NEAR / 2  # how near two runs may lie where no way of a line fits at `NEAR`
_STEPS = 12  # how many steps aside a run tries
_CELL = 128.0  # the size of a cell of `_Index`
_Ways = tuple[tuple[float, tuple[tuple[float, float], ...]], ...]  # (cost, points), best first
_MEMO: dict[tuple[object, ...], _Ways] = {}  # the ways of the lines, by what decides them
_MEMO_MAX = 50_000
_MEMO_LOCK = threading.Lock()


def _key(box: Box) -> tuple[float, float, float, float]:
    return (box.x, box.y, box.width, box.height)


class _Index:
    """Boxes in a grid of cells: the boxes that meet a rectangle, in their order."""

    def __init__(self, boxes: Sequence[Box]) -> None:
        self.boxes = list(boxes)
        self.cells: dict[tuple[int, int], list[int]] = {}
        for k, b in enumerate(self.boxes):
            for cx in range(math.floor(b.x / _CELL), math.floor((b.x + b.width) / _CELL) + 1):
                for cy in range(math.floor(b.y / _CELL), math.floor((b.y + b.height) / _CELL) + 1):
                    self.cells.setdefault((cx, cy), []).append(k)

    def meet(self, x0: float, y0: float, x1: float, y1: float) -> list[Box]:
        found: set[int] = set()
        for cx in range(math.floor(x0 / _CELL), math.floor(x1 / _CELL) + 1):
            for cy in range(math.floor(y0 / _CELL), math.floor(y1 / _CELL) + 1):
                found.update(self.cells.get((cx, cy), ()))
        out = []
        for k in sorted(found):
            b = self.boxes[k]
            if b.x <= x1 and b.x + b.width >= x0 and b.y <= y1 and b.y + b.height >= y0:
                out.append(b)
        return out


class _LocalRouter(_Router):
    """`_Router` among the boxes near one line, its grid's lanes inside `bounds` only: one
    `LEG` beside each block, and with `pitch` also every `pitch` (a full channel)."""

    def __init__(
        self,
        blocks: Sequence[Box],
        heads: Sequence[Box],
        frames: Sequence[Box],
        bounds: tuple[float, float, float, float],
    ) -> None:
        super().__init__(blocks, heads, frames)
        self.bounds = bounds
        self.pitch = 0.0

    def _grid(self, a: Box, b: Box, d: float) -> list[Any]:
        starts, goals = self._stubs(a, d), self._stubs(b, d)
        if not starts or not goals:
            return []
        x0, y0, x1, y1 = self.bounds
        values: tuple[set[float], set[float]] = (set(), set())
        for box in self.blocks:  # one lane beside each side: step 2 spreads the lines
            values[0].update((box.x - LEG, box.x + box.width + LEG))
            values[1].update((box.y - LEG, box.y + box.height + LEG))
        if self.pitch:
            for k in range(math.ceil(x0 / self.pitch), math.floor(x1 / self.pitch) + 1):
                values[0].add(k * self.pitch)
            for k in range(math.ceil(y0 / self.pitch), math.floor(y1 / self.pitch) + 1):
                values[1].add(k * self.pitch)
        xs_all = {v for v in values[0] if x0 <= v <= x1}
        ys_all = {v for v in values[1] if y0 <= v <= y1}
        for *_, q, _ in (*starts, *goals):
            xs_all.add(q[0])
            ys_all.add(q[1])
        xs, ys = sorted(xs_all), sorted(ys_all)
        grid = _Grid(
            (xs, ys),
            [self._lane_costs(0, y) for y in ys],
            [self._lane_costs(1, x) for x in xs],
        )
        found = _search(
            grid,
            [(grid.node(q), way) for *_, q, way in starts],
            [(grid.node(q), way) for *_, q, way in goals],
        )
        if found is None:
            return []
        trail, first, last = found
        s, g = starts[first], goals[last]
        return [([s[2], *trail, g[2]], [(a, s[0], s[1]), (b, g[0], g[1])])]

    def ways(
        self, a: Box, b: Box, d: float, most: int
    ) -> list[tuple[float, list[tuple[float, float]]]]:
        """Up to `most` ways from `a` to `b` with their cost, the best first: the shapes that
        pass behind no block (by their cost, then their order), else the way along the grid."""
        scored = []
        shapes = self._shapes(a, b, d)
        if not shapes:
            self.strict = False
            shapes = self._shapes(a, b, d)
            self.strict = True
        for n, (points, _) in enumerate(shapes):
            points = _tidy(points)
            if len(points) < 2:
                continue
            scored.append((self._score(points), n, points))
        scored.sort(key=lambda t: (t[0], t[1]))
        out: list[tuple[float, list[tuple[float, float]]]] = []
        for score, _, pts in scored:
            if score < ROUTE_HIDDEN and all(pts != q for _, q in out):
                out.append((score, pts))
        if out:
            return out[:most]
        grid = [_tidy(pts) for pts, _ in self._grid(a, b, d)]
        if grid:
            return [(self._score(pts), pts) for pts in grid]
        return [(scored[0][0], scored[0][2])] if scored else []


def _search(
    grid: _Grid,
    starts: list[tuple[tuple[int, int], int]],
    goals: list[tuple[tuple[int, int], int]],
) -> tuple[list[Point], int, int] | None:
    """`_Grid.search` with its ties settled by the place of a node (x, y, way), not by its
    number: a lane added far off (a block moved there) renumbers the nodes but leaves the
    choice between two ways of the same cost as it was."""
    (xs, ys), rows, cols = grid.lanes, grid.rows, grid.cols
    width, height = len(xs), len(ys)
    size = width * height * 2

    def place(state: int) -> tuple[float, float, int]:
        node = state >> 1
        return (xs[node // height], ys[node % height], state & 1)

    cost = [math.inf] * size
    came = [-1] * size
    first: dict[int, int] = {}
    pairs = [
        ([abs(x - xs[gx]) for x in xs], [abs(y - ys[gy]) for y in ys]) for (gx, gy), _ in goals
    ]

    def to_go(node: int) -> float:
        jx = node // height
        jy = node - jx * height
        return min(far_x[jx] + far_y[jy] for far_x, far_y in pairs)

    heap: list[tuple[float, tuple[float, float, int], int, float]] = []
    for n, ((ix, iy), way) in enumerate(starts):
        state = (ix * height + iy) * 2 + way
        cost[state], came[state], first[state] = LEG, -1, n
        heapq.heappush(heap, (LEG + to_go(ix * height + iy), place(state), state, LEG))
    ends = {ix * height + iy: n for n, ((ix, iy), _) in enumerate(goals)}
    best_key: tuple[float, float, tuple[float, float, int]] = (math.inf, 0.0, (0.0, 0.0, 0))
    best_state, best_goal = -1, -1
    limit = math.inf
    while heap:
        f, _, state, c = heapq.heappop(heap)
        if c > cost[state] + 1e-9:
            continue
        if f >= limit:
            break
        node, way = state >> 1, state & 1
        ix = node // height
        iy = node - ix * height
        if node in ends:
            n = ends[node]
            total = c + LEG + ROUTE_BEND * (way != goals[n][1])
            key = (total, c, place(state))
            if key < best_key:
                best_key, best_state, best_goal = key, state, n
                limit = total
        steps = []
        if ix > 0:
            steps.append((0, node - height, rows[iy].edge(xs[ix - 1], xs[ix])))
        if iy > 0:
            steps.append((1, node - 1, cols[ix].edge(ys[iy - 1], ys[iy])))
        if ix + 1 < width:
            steps.append((0, node + height, rows[iy].edge(xs[ix], xs[ix + 1])))
        if iy + 1 < height:
            steps.append((1, node + 1, cols[ix].edge(ys[iy], ys[iy + 1])))
        for turn, nxt, edge in steps:
            if edge is None:
                continue
            length, heads_along, shared = edge
            more = c + length + ROUTE_BEND * (turn != way) + heads_along + shared
            to = nxt * 2 + turn
            was = cost[to]
            if more < was - 1e-9:
                cost[to], came[to] = more, state
                heapq.heappush(heap, (more + to_go(nxt), place(to), to, more))
            elif more <= was + 1e-9 and came[to] >= 0:
                old = came[to]
                if (c, place(state)) < (cost[old], place(old)):
                    came[to] = state
    if best_goal < 0:
        return None
    trail: list[Point] = []
    back = start = best_state
    while back >= 0:
        node = back // 2
        trail.append((xs[node // height], ys[node % height]))
        start, back = back, came[back]
    return trail[::-1], first[start], best_goal


def _way(
    pa: Box,
    pb: Box,
    d: float,
    blocks: _Index,
    heads: _Index,
    frames: _Index,
    margin: float,
) -> _Ways:
    """Step 1: the way of the line from `pa` to `pb` (`d` from the middle) among what lies near
    the two blocks only, kept by exactly what decides it."""
    x0 = min(pa.x, pb.x) - margin
    y0 = min(pa.y, pb.y) - margin
    x1 = max(pa.x + pa.width, pb.x + pb.width) + margin
    y1 = max(pa.y + pa.height, pb.y + pb.height) + margin
    near = (x0 - _KNOWN, y0 - _KNOWN, x1 + _KNOWN, y1 + _KNOWN)
    near_blocks = blocks.meet(*near)
    near_heads = heads.meet(*near)
    near_frames = frames.meet(*near)
    key = (
        _key(pa),
        _key(pb),
        d,
        margin,
        tuple(_key(b) for b in near_blocks),
        tuple(_key(b) for b in near_heads),
        tuple(_key(b) for b in near_frames),
    )
    with _MEMO_LOCK:
        kept = _MEMO.get(key)
    if kept is not None:
        return kept
    router = _LocalRouter(near_blocks, near_heads, near_frames, (x0, y0, x1, y1))
    found = tuple((score, tuple(w)) for score, w in router.ways(pa, pb, d, _WAYS))
    with _MEMO_LOCK:
        if len(_MEMO) >= _MEMO_MAX:
            _MEMO.clear()
        _MEMO[key] = found
    return found


def _end_side(box: Box, p: tuple[float, float], q: tuple[float, float]) -> str:
    """The side of `box` that the line end `p` (with the next point `q`) leaves."""
    if abs(p[1] - q[1]) < 1e-9:  # a run along x
        return "left" if q[0] < p[0] or abs(p[0] - box.x) < 1e-6 else "right"
    return "top" if q[1] < p[1] or abs(p[1] - box.y) < 1e-6 else "bottom"


class _Apart:
    """Step 2: the lines in their order, each run moved off the runs and the line ends of the
    lines before it."""

    def __init__(self, blocks: _Index, heads: _Index, frames: _Index, margin: float) -> None:
        self.blocks, self.heads, self.frames, self.margin = blocks, heads, frames, margin
        self.tracks = _Tracks()
        self.signs = (1, -1)  # the way a run tries first when it moves aside
        self.gap = NEAR  # how near two runs along each other may lie (`_run_ok`)
        self.used: dict[tuple[tuple[float, float, float, float], str], list[float]] = {}
        self.mine: dict[tuple[float, float, float, float], list[Any]] = {}  # runs by block

    def _hides(self, pts: Sequence[tuple[float, float]]) -> bool:
        for flat, at, lo, hi in _runs(pts):
            if flat:
                found = self.blocks.meet(lo, at, hi, at)
            else:
                found = self.blocks.meet(at, lo, at, hi)
            if any(_run_hides((flat, at, lo, hi), b) for b in found):
                return True
        return False

    def _end_ok(self, box: Box, side: str, at: float, pad: float = END_PAD) -> bool:
        """True when a line end at `at` on `side` of `box` keeps `pad` off its corners (a
        straight line `STRAIGHT_PAD`, as `_Router` places it) and `SPREAD` off the other ends."""
        lo, hi = _side_span(box, side, pad)
        if not lo - 1e-9 <= at <= hi + 1e-9:
            return False
        return all(abs(at - t) >= SPREAD - 1e-9 for t in self.used.get((_key(box), side), ()))

    def _run_ok(self, run: tuple[bool, float, float, float]) -> bool:
        flat, at, lo, hi = run
        gap = self.gap
        for f2, at2, lo2, hi2 in self.tracks.on_lane(flat, at, NEAR):
            if f2 == flat and abs(at - at2) < gap - 1e-9:
                if min(hi, hi2) - max(lo, lo2) > SHARED_GAP:
                    return False
        return True

    def _shares(self, pts: Sequence[tuple[float, float]]) -> bool:
        """True when a run of `pts` lies on the track of a line placed before it."""
        gap, self.gap = self.gap, SHARED_GAP
        try:
            return not all(self._run_ok(r) for r in _runs(pts))
        finally:
            self.gap = gap

    def _first_bad(
        self, pts: list[tuple[float, float]], ends: tuple[tuple[Box, str], tuple[Box, str]]
    ) -> int:
        """The first run of `pts` on a run of a line before it, or whose end is too near to
        another end; -1: none."""
        runs = _runs(pts)
        last = len(runs) - 1
        pad = STRAIGHT_PAD if last == 0 else END_PAD
        for n, run in enumerate(runs):
            if n == 0:
                box, side = ends[0]
                at = run[1]
                if not self._end_ok(box, side, at, pad):
                    return n
            if n == last:
                box, side = ends[1]
                if not self._end_ok(box, side, run[1], pad):
                    return n
            if not self._run_ok(run):
                return n
        return -1

    @staticmethod
    def _shift(pts: list[tuple[float, float]], n: int, by: float) -> list[tuple[float, float]]:
        out = list(pts)
        flat = abs(pts[n][1] - pts[n + 1][1]) < 1e-9
        for m in (n, n + 1):
            x, y = out[m]
            out[m] = (x, y + by) if flat else (x + by, y)
        return out

    @staticmethod
    def _same_turns(before: list[tuple[float, float]], after: list[tuple[float, float]]) -> bool:
        """True when every run of `after` runs the same way as in `before` and is not shorter
        than 1 (the first and the last still leave their block)."""
        for (p, q), (r, s) in zip(
            zip(before, before[1:], strict=False), zip(after, after[1:], strict=False), strict=True
        ):
            d1 = (q[0] - p[0], q[1] - p[1])
            d2 = (s[0] - r[0], s[1] - r[1])
            if abs(d2[0]) + abs(d2[1]) < 1.0:
                return False
            if (d1[0] > 0) != (d2[0] > 0) or (d1[0] < 0) != (d2[0] < 0):
                return False
            if (d1[1] > 0) != (d2[1] > 0) or (d1[1] < 0) != (d2[1] < 0):
                return False
        return True

    def _reroute(
        self, pa: Box, pb: Box, d: float, pitch: float = 0.0
    ) -> list[tuple[float, float]] | None:
        """The line routed again as `_Router` routes it, among what lies near its two blocks,
        with the lines placed before it near them in view (when moving runs aside does not
        help); with `pitch`, on lanes every `pitch` too (a channel full of lines)."""
        m = self.margin
        x0, y0 = min(pa.x, pb.x) - m, min(pa.y, pb.y) - m
        x1 = max(pa.x + pa.width, pb.x + pb.width) + m
        y1 = max(pa.y + pa.height, pb.y + pb.height) + m
        near = (x0 - _KNOWN, y0 - _KNOWN, x1 + _KNOWN, y1 + _KNOWN)
        nb = self.blocks.meet(*near)
        router = _LocalRouter(nb, self.heads.meet(*near), self.frames.meet(*near), (x0, y0, x1, y1))
        router.pitch = pitch
        for flat, at, lo, hi in self.tracks.runs:
            if flat and y0 - _KNOWN <= at <= y1 + _KNOWN and lo <= x1 and hi >= x0:
                router.tracks.add((flat, at, lo, hi))
            elif not flat and x0 - _KNOWN <= at <= x1 + _KNOWN and lo <= y1 and hi >= y0:
                router.tracks.add((flat, at, lo, hi))
        for b in nb:
            for side in ("left", "right", "top", "bottom"):
                taken = self.used.get((_key(b), side))
                if taken:
                    router.used[(id(b), side)] = list(taken)
        pts = router.route(pa, pb, d)
        return None if pts is None else _tidy(pts)

    def _spread(self, pts: list[tuple[float, float]], slot: int) -> list[tuple[float, float]]:
        """`pts` with its middle runs moved to the line's own track offset (`_SLOTS`, by its
        id), or less, where that keeps them off the blocks: lines of one way that do not see
        each other mostly take other tracks."""
        for n in range(1, len(pts) - 2):
            for k in (slot, 0):
                by = _SLOTS[k]
                if by == 0.0:
                    break
                moved = self._shift(pts, n, by)
                if self._same_turns(pts, moved) and not self._hides(moved):
                    pts = moved
                    break
        return pts

    def _crossed(self, pts: Sequence[tuple[float, float]], pa: Box, pb: Box) -> int:
        """How often `pts` crosses the lines placed before it at its blocks `pa` and `pb`."""
        others = self.mine.get(_key(pa), []) + self.mine.get(_key(pb), [])
        count = 0
        for flat, at, lo, hi in _runs(pts):
            for f2, at2, lo2, hi2 in others:
                if flat != f2 and lo2 < at < hi2 and lo < at2 < hi:
                    count += 1
        return count

    def place(
        self,
        k: int,
        ways: Sequence[Sequence[tuple[float, float]]],
        pa: Box,
        pb: Box,
        d: float,
        slot: int,
        costs: Sequence[float] = (),
    ) -> list[tuple[float, float]]:
        def ends_of(pts: list[tuple[float, float]]) -> tuple[tuple[Box, str], tuple[Box, str]]:
            return ((pa, _end_side(pa, pts[0], pts[1])), (pb, _end_side(pb, pts[-1], pts[-2])))

        self.signs = (1, -1) if (slot // len(_SLOTS)) % 2 == 0 else (-1, 1)
        slot %= len(_SLOTS)
        first: list[tuple[float, float]] | None = None
        fits = False
        best: tuple[tuple[float, int], list[tuple[float, float]], Any] | None = None
        for rank, way in enumerate(ways):
            pts = self._spread(_tidy(list(way)), slot)
            ends = ends_of(pts)
            pts = self._nudge(pts, ends)
            if first is None:
                first = pts
            if self._first_bad(pts, ends) < 0:
                # the first way that fits, unless it crosses lines of its own blocks: then the
                # way that fits with the least cost and crossings (two blocks with four links:
                # the fourth goes around, not across the other three)
                fits = True
                crossed = self._crossed(pts, pa, pb)
                cost = (costs[rank] if rank < len(costs) else 0.0) + crossed * ROUTE_CROSS
                if best is None or (cost, rank) < best[0]:
                    best = ((cost, rank), pts, ends)
                if best[0][1] == rank and crossed == 0:
                    break
        if best is not None:
            pts, ends = best[1], best[2]
        else:
            pts = first if first is not None else []
            ends = ends_of(pts)
            # no way of the line fits at `NEAR`: half as near, along the runs of others
            self.gap = _LOOSE
            for way in ways:
                again = self._nudge(self._spread(_tidy(list(way)), slot), ends_of(list(way)))
                if self._first_bad(again, ends_of(again)) < 0:
                    pts, ends = again, ends_of(again)
                    fits = True
                    break
            self.gap = NEAR
        if not fits:
            # no way fits even so: route it again with the lines before it in view, and take
            # that unless it passes behind a block where the first way does not
            other = self._reroute(pa, pb, d)
            if other is not None and len(other) >= 2:
                found = self._nudge(other, ends_of(other))
                if self._first_bad(found, ends_of(found)) >= 0:
                    self.gap = _LOOSE
                    found = self._nudge(found, ends_of(found))
                    self.gap = NEAR
                if not self._hides(found) or self._hides(pts):
                    pts, ends = found, ends_of(found)
            if self._shares(pts):
                # still on the track of another line (it would read as one link with a
                # T-junction, HF3-09): the channel is full; route it once more on lanes every
                # `NEAR`, and take that if it shares no track and hides no more blocks
                other = self._reroute(pa, pb, d, NEAR)
                if other is not None and len(other) >= 2:
                    found = self._nudge(other, ends_of(other))
                    if not self._shares(found) and (not self._hides(found) or self._hides(pts)):
                        pts, ends = found, ends_of(found)
        for run in _runs(pts):
            self.tracks.add(run)
            self.mine.setdefault(_key(pa), []).append(run)
            self.mine.setdefault(_key(pb), []).append(run)
        r = _runs(pts)
        self.used.setdefault((_key(ends[0][0]), ends[0][1]), []).append(r[0][1])
        self.used.setdefault((_key(ends[1][0]), ends[1][1]), []).append(r[-1][1])
        return pts

    def _nudge(
        self,
        pts: list[tuple[float, float]],
        ends: tuple[tuple[Box, str], tuple[Box, str]],
    ) -> list[tuple[float, float]]:
        skip: set[int] = set()
        for _ in range(4 * len(pts)):
            n = self._first_bad(pts, ends)
            if n < 0 or n in skip:
                break
            found = None
            for step in range(1, _STEPS + 1):
                for sign in self.signs:
                    moved = self._shift(pts, n, sign * step * self.gap)
                    if not self._same_turns(pts, moved) or self._hides(moved):
                        continue
                    run = _runs(moved)[n]
                    last = len(moved) - 2
                    pad = STRAIGHT_PAD if last == 0 else END_PAD
                    if n == 0 and not self._end_ok(*ends[0], run[1], pad):
                        continue
                    if n == last and not self._end_ok(*ends[1], run[1], pad):
                        continue
                    if not self._run_ok(run):
                        continue
                    found = moved
                    break
                if found is not None:
                    break
            if found is None:
                skip.add(n)
                break
            pts = found
        return pts


def _ranked(todo: list[Any]) -> None:
    """Between the steps: the ways of each line by their cost and by how often they cross the
    first way of another line of one of its two blocks (`ROUTE_CROSS` each, as `_Router` counts
    a crossing). Step 1 finds a way without the other lines, so without this two lines of one
    block would cross where a way around crosses nothing (the small example project: two power
    lines across the data lines of OBC and Payload). Only the lines of the same blocks count,
    and their first ways depend only on their own blocks: a move changes the choice of the lines
    of the blocks that the moved block is linked with, no more."""
    at_block: dict[Any, list[int]] = {}
    firsts = []
    for n, t in enumerate(todo):
        firsts.append(_runs(list(t[1][0][1])))
        for box in (t[2], t[3]):
            at_block.setdefault(_key(box), []).append(n)
    for n, t in enumerate(todo):
        ways = t[1]
        if len(ways) < 2:
            continue
        near = sorted({m for box in (t[2], t[3]) for m in at_block[_key(box)]} - {n})
        if not near:
            continue
        costs = []
        for rank, (score, pts) in enumerate(ways):
            crossed = 0
            for flat, at, lo, hi in _runs(list(pts)):
                for m in near:
                    for f2, at2, lo2, hi2 in firsts[m]:
                        if flat != f2 and lo2 < at < hi2 and lo < at2 < hi:
                            crossed += 1
            costs.append((score + crossed * ROUTE_CROSS, rank))
        order = sorted(range(len(ways)), key=lambda r: costs[r])
        todo[n] = (t[0], tuple(ways[r] for r in order), *t[2:])


def _length(pts: Sequence[tuple[float, float]]) -> float:
    return sum(abs(q[0] - p[0]) + abs(q[1] - p[1]) for p, q in zip(pts, pts[1:], strict=False))


# the last lines made (`_lines`): the Check of the System tab looks for lines that share a track
# in the lines of the diagram that the canvas drew a moment ago (SPD-02: with right-angle lines it
# routed 400 links again, 2.5 s in a Linux container)
_LAST_LINES: list[tuple[Diagram, dict[str, Box], list[tuple[Interface, Points, float]]]] = []
_LAST_LINES_MAX = 2


def _lines(diagram: Diagram, boxes: dict[str, Box]) -> list[tuple[Interface, Points, float]]:
    """The points of the line of each interface whose two blocks are placed, and where along it
    its label goes (0 to 1). The lines of one pair of blocks are spread apart, and their labels
    staggered; a route of the file is used as it is; right-angle lines as the module says. The
    same diagram (the same data and types) with the same boxes as one of the last two gives
    its lines again (a copy), not routed again."""
    with _MEMO_LOCK:
        for d, b, made in _LAST_LINES:
            if d.types is diagram.types and b == boxes and d == diagram:
                return [(i, list(pts), where) for i, pts, where in made]
    made = _route_lines(diagram, boxes)
    kept = [(i, list(pts), where) for i, pts, where in made]
    with _MEMO_LOCK:
        _LAST_LINES.insert(0, (diagram, dict(boxes), kept))
        del _LAST_LINES[_LAST_LINES_MAX:]
    return made


def _route_lines(diagram: Diagram, boxes: dict[str, Box]) -> list[tuple[Interface, Points, float]]:
    """`_lines`, made."""
    margin = _CORRIDOR
    out: list[tuple[Interface, Points, float]] = []
    pairs: dict[frozenset[str], list[Interface]] = {}
    for i in diagram.interfaces:
        if i.from_block != i.to_block and diagram.block(i.from_block) and diagram.block(i.to_block):
            pairs.setdefault(frozenset(i.ends), []).append(i)
    square = diagram.lines == RIGHT_ANGLE
    blocks = [boxes[b.name] for b in diagram.blocks if b.name in boxes]
    heads = [
        Box(b.x, b.y, text_width(s.name, FRAME_SIZE) + 2 * FRAME_PAD, FRAME_HEAD)
        for s in diagram.subsystems
        if (b := boxes.get(s.name)) is not None
    ]
    frames = [boxes[s.name] for s in diagram.subsystems if s.name in boxes]
    block_index, head_index, frame_index = _Index(blocks), _Index(heads), _Index(frames)
    apart = _Apart(block_index, head_index, frame_index, margin)
    todo: list[Any] = []
    for group in pairs.values():
        for k, i in enumerate(group):
            stop_point()  # a drawing in the Workbench worker that a newer change replaced
            where = (k + 1) / (len(group) + 1)
            a, b = boxes.get(i.from_block), boxes.get(i.to_block)
            if a is None or b is None:
                continue
            if i.route and diagram.has_layout():
                if square:
                    pts = _right_angle_route(a, b, i.route)
                else:
                    pts = [_edge_point(a, i.route[0]), *i.route, _edge_point(b, i.route[-1])]
                out.append((i, pts, 0.5))
                continue
            first, second = sorted((i.from_block, i.to_block))
            pa, pb = boxes[first], boxes[second]
            d = (k - (len(group) - 1) / 2) * SPREAD
            if square:
                ways = _way(pa, pb, d, block_index, head_index, frame_index, margin)
                # a way of fewer than two points (two linked blocks on one place) has no ends:
                # the line is drawn straight (VAL3-13)
                ways = tuple(w for w in ways if len(_tidy(list(w[1]))) >= 2)
                if ways:
                    slot = zlib.crc32(i.id.encode("utf-8")) % (2 * len(_SLOTS))
                    todo.append((len(out), ways, pa, pb, d, slot))
                    out.append((i, [], where))
                    continue
            pts = _offset([pa.centre, pb.centre], d)
            pts = [_clip(pa, pts[0], pts[1]), _clip(pb, pts[1], pts[0])]
            out.append((i, pts, where))
    # step 2, the shortest lines first: a changed long line then moves fewer lines aside (R248:
    # the worst move at 400 links kept 86 % of the other lines, against 73 % in file order)
    todo.sort(key=lambda t: (_length(t[1][0][1]), t[0]))
    _ranked(todo)
    for n, ways, pa, pb, d, slot in todo:
        stop_point()
        i, _, where = out[n]
        out[n] = (
            i,
            apart.place(n, [w for _, w in ways], pa, pb, d, slot, [c for c, _ in ways]),
            where,
        )
    return out
