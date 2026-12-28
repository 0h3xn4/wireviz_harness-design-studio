# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""TRIAL (R248, not used by HDS): a steadier router for right-angle lines.

Today's router (`router._lines`) routes the lines one after the other, each one keeping off all
lines routed before it, on a grid of lanes made from the edges of every block. One moved block
changes that grid for every line, so a move re-routes many lines far from it.

This router makes each line in two steps, and each step looks only near the line:

1. **Its way** (`_way`): the line from block to block among the blocks, frame names and borders
   near the two blocks only (the box around the two blocks, `_CORRIDOR` wider), with no other
   line in view: the shapes and the grid of `_Router`, the grid's lanes only inside that box.
   So the way of a line depends only on its two blocks and on what lies near them, and it is
   kept (`_MEMO`) by exactly that: a move routes again only the lines near the moved block.
2. **Apart** (`_apart`): the lines in the order of the file, each run that lies on a run of a
   line before it (nearer than `NEAR` and along it), or a line end nearer than `SPREAD` to
   another end on the same side of a block, moved aside by the least step (`SPREAD` / 2 at a
   time) that keeps it off the blocks. Only lines that meet move.

The same file always gives the same lines: nothing depends on the order of edits or on what was
drawn before (`_MEMO` holds only what the inputs of a way decide).
"""

from __future__ import annotations

import heapq
import math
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
    text_width,
)
from hds.block_outputs.lanes import END_PAD, LEG, NEAR, ROUTE_BEND, ROUTE_HIDDEN, SHARED_GAP, _Grid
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
_MEMO: dict[Any, tuple[tuple[tuple[float, float], ...], ...]] = {}
_ORDER = "short"  # the order of step 2: "long" (longest first) or "file"
_RASTER = 0.0  # the pitch of the lanes of the grid; 0: lanes beside the blocks (_LANES)
_LANES = (1,)  # the lanes beside each side of a block, in LEG
_WAYS = 16  # the ways of a line that step 2 may take
_SLOTS = (0.0, 7.0, -7.0, 14.0, -14.0, 21.0, -21.0, 28.0, -28.0)  # a line's own track offset
_MEMO_MAX = 50_000
_CELL = 128.0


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
    """`_Router` among the boxes near one line, its grid's lanes inside `bounds` only."""

    def __init__(
        self,
        blocks: Sequence[Box],
        heads: Sequence[Box],
        frames: Sequence[Box],
        bounds: tuple[float, float, float, float],
    ) -> None:
        super().__init__(blocks, heads, frames)
        self.bounds = bounds

    def _grid(self, a: Box, b: Box, d: float) -> list[Any]:
        starts, goals = self._stubs(a, d), self._stubs(b, d)
        if not starts or not goals:
            return []
        x0, y0, x1, y1 = self.bounds
        values: tuple[set[float], set[float]] = (set(), set())
        if _RASTER:  # lanes on a fixed raster: a moved block takes no lane away from a line
            for k in range(math.ceil(x0 / _RASTER), math.floor(x1 / _RASTER) + 1):
                values[0].add(k * _RASTER)
            for k in range(math.ceil(y0 / _RASTER), math.floor(y1 / _RASTER) + 1):
                values[1].add(k * _RASTER)
        else:
            for box in self.blocks:  # one lane beside each side: step 2 spreads the lines
                for k in _LANES:
                    values[0].update((box.x - k * LEG, box.x + box.width + k * LEG))
                    values[1].update((box.y - k * LEG, box.y + box.height + k * LEG))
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

    def ways(self, a: Box, b: Box, d: float, most: int) -> list[list[tuple[float, float]]]:
        """Up to `most` ways from `a` to `b`, the best first: the shapes that pass behind no
        block (by their cost, then their order), else the way along the grid."""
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
        good = [pts for score, _, pts in scored if score < ROUTE_HIDDEN]
        if good:
            out: list[list[tuple[float, float]]] = []
            for pts in good:
                if pts not in out:
                    out.append(pts)
            return out[:most]
        grid = [_tidy(pts) for pts, _ in self._grid(a, b, d)]
        if grid:
            return grid
        return [scored[0][2]] if scored else []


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
) -> tuple[tuple[tuple[float, float], ...], ...]:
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
    if key in _MEMO:
        return _MEMO[key]
    router = _LocalRouter(near_blocks, near_heads, near_frames, (x0, y0, x1, y1))
    found = tuple(tuple(w) for w in router.ways(pa, pb, d, _WAYS))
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
        self.rerouted = 0
        self.loose = 0
        self.signs = (1, -1)  # the way a run tries first when it moves aside
        self.gap = NEAR  # how near two runs along each other may lie (`_run_ok`)
        self.owner: list[int] = []
        self.used: dict[tuple[tuple[float, float, float, float], str], list[float]] = {}
        self.given_up = 0

    def _hides(self, pts: Sequence[tuple[float, float]]) -> bool:
        for flat, at, lo, hi in _runs(pts):
            if flat:
                found = self.blocks.meet(lo, at, hi, at)
            else:
                found = self.blocks.meet(at, lo, at, hi)
            if any(_run_hides((flat, at, lo, hi), b) for b in found):
                return True
        return False

    def _end_ok(self, box: Box, side: str, at: float) -> bool:
        lo, hi = _side_span(box, side)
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

    def _first_bad(
        self, pts: list[tuple[float, float]], ends: tuple[tuple[Box, str], tuple[Box, str]]
    ) -> int:
        """The first run of `pts` on a run of a line before it, or whose end is too near to
        another end; -1: none."""
        runs = _runs(pts)
        last = len(runs) - 1
        for n, run in enumerate(runs):
            if n == 0:
                box, side = ends[0]
                at = run[1]
                if not self._end_ok(box, side, at):
                    return n
            if n == last:
                box, side = ends[1]
                if not self._end_ok(box, side, run[1]):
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

    def _reroute(self, pa: Box, pb: Box, d: float) -> list[tuple[float, float]] | None:
        """The line routed again as `_Router` routes it, among what lies near its two blocks,
        with the lines placed before it near them in view (when moving runs aside does not
        help)."""
        m = self.margin
        x0, y0 = min(pa.x, pb.x) - m, min(pa.y, pb.y) - m
        x1 = max(pa.x + pa.width, pb.x + pb.width) + m
        y1 = max(pa.y + pa.height, pb.y + pb.height) + m
        near = (x0 - _KNOWN, y0 - _KNOWN, x1 + _KNOWN, y1 + _KNOWN)
        nb = self.blocks.meet(*near)
        router = _LocalRouter(nb, self.heads.meet(*near), self.frames.meet(*near), (x0, y0, x1, y1))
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

    def place(
        self,
        k: int,
        ways: Sequence[Sequence[tuple[float, float]]],
        pa: Box,
        pb: Box,
        d: float,
        slot: int,
    ) -> list[tuple[float, float]]:
        def ends_of(pts: list[tuple[float, float]]) -> tuple[tuple[Box, str], tuple[Box, str]]:
            return ((pa, _end_side(pa, pts[0], pts[1])), (pb, _end_side(pb, pts[-1], pts[-2])))

        self.signs = (1, -1) if (slot // len(_SLOTS)) % 2 == 0 else (-1, 1)
        slot %= len(_SLOTS)
        first: list[tuple[float, float]] | None = None
        fits = False
        for way in ways:
            pts = self._spread(_tidy(list(way)), slot)
            ends = ends_of(pts)
            pts = self._nudge(pts, ends)
            if first is None:
                first = pts
            if self._first_bad(pts, ends) < 0:
                fits = True
                break
        else:
            pts = first if first is not None else []
            ends = ends_of(pts)
            # no way of the line fits at `NEAR`: half as near, along the runs of others
            self.gap = NEAR / 2
            for way in ways:
                again = self._nudge(self._spread(_tidy(list(way)), slot), ends_of(list(way)))
                if self._first_bad(again, ends_of(again)) < 0:
                    pts, ends = again, ends_of(again)
                    self.loose += 1
                    fits = True
                    break
            self.gap = NEAR
        if not fits:
            # no way fits even so: route it again with the lines before it in view, and take
            # that unless it passes behind a block where the first way does not
            other = self._reroute(pa, pb, d)
            if other is not None and len(other) >= 2:
                self.rerouted += 1
                found = self._nudge(other, ends_of(other))
                if self._first_bad(found, ends_of(found)) >= 0:
                    self.gap = NEAR / 2
                    found = self._nudge(found, ends_of(found))
                    self.gap = NEAR
                if not self._hides(found) or self._hides(pts):
                    pts, ends = found, ends_of(found)
        for run in _runs(pts):
            self.tracks.add(run)
            self.owner.append(k)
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
            for step in range(1, 13):
                for sign in self.signs:
                    moved = self._shift(pts, n, sign * step * self.gap)
                    if not self._same_turns(pts, moved) or self._hides(moved):
                        continue
                    run = _runs(moved)[n]
                    last = len(moved) - 2
                    if n == 0 and not self._end_ok(*ends[0], run[1]):
                        continue
                    if n == last and not self._end_ok(*ends[1], run[1]):
                        continue
                    if not self._run_ok(run):
                        continue
                    found = moved
                    break
                if found is not None:
                    break
            if found is None:
                skip.add(n)
                self.given_up += 1
                break
            pts = found
        return pts


def _length(pts: Sequence[tuple[float, float]]) -> float:
    return sum(abs(q[0] - p[0]) + abs(q[1] - p[1]) for p, q in zip(pts, pts[1:], strict=False))


def _steady_lines(
    diagram: Diagram, boxes: dict[str, Box], margin: float = _CORRIDOR
) -> list[tuple[Interface, Points, float]]:
    """The lines of `router._lines`, with right-angle lines made by the steadier router."""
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
                if ways:
                    slot = zlib.crc32(i.id.encode("utf-8")) % (2 * len(_SLOTS))
                    todo.append((len(out), ways, pa, pb, d, slot))
                    out.append((i, [], where))
                    continue
            pts = _offset([pa.centre, pb.centre], d)
            pts = [_clip(pa, pts[0], pts[1]), _clip(pb, pts[1], pts[0])]
            out.append((i, pts, where))
    # step 2 in the order of the file, or (`_ORDER` "long", tried: not steadier) the longest
    # lines first
    if _ORDER == "long":
        todo.sort(key=lambda t: (-_length(t[1][0]), t[0]))
    elif _ORDER == "short":
        todo.sort(key=lambda t: (_length(t[1][0]), t[0]))
    for n, ways, pa, pb, d, slot in todo:
        i, _, where = out[n]
        out[n] = (i, apart.place(n, ways, pa, pb, d, slot), where)
    return out
