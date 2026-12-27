# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The lines of the block diagram between their blocks: straight, or routed at right angles
around the blocks (`_Router`, `lines: right-angle`)."""

from __future__ import annotations

import heapq
import math
from collections.abc import Sequence
from dataclasses import dataclass, field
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
from hds.blocks import RIGHT_ANGLE, Box, Diagram, Interface


# ---- the drawing --------------------------------------------------------------------------------
def _edge_point(box: Box, toward: tuple[float, float]) -> tuple[float, float]:
    """Where the line from the centre of `box` toward the point `toward` leaves the box."""
    cx, cy = box.centre
    dx, dy = toward[0] - cx, toward[1] - cy
    if dx == 0 and dy == 0:
        return cx, cy
    scale = min(
        (box.width / 2) / abs(dx) if dx else math.inf,
        (box.height / 2) / abs(dy) if dy else math.inf,
    )
    return cx + dx * scale, cy + dy * scale


def _offset(points: list[tuple[float, float]], d: float) -> list[tuple[float, float]]:
    """The two ends of a straight line moved by `d` at right angles to it."""
    (x1, y1), (x2, y2) = points[0], points[-1]
    length = math.hypot(x2 - x1, y2 - y1) or 1.0
    nx, ny = -(y2 - y1) / length * d, (x2 - x1) / length * d
    return [(x + nx, y + ny) for x, y in points]


def _lines(diagram: Diagram, boxes: dict[str, Box]) -> list[tuple[Interface, Points, float]]:
    """The points of the line of each interface whose two blocks are placed, and where along it
    its label goes (0 to 1). The lines of one pair of blocks are spread apart, and their labels
    staggered; a route of the file is used as it is."""
    out: list[tuple[Interface, Points, float]] = []
    pairs: dict[frozenset[str], list[Interface]] = {}
    for i in diagram.interfaces:
        if i.from_block != i.to_block and diagram.block(i.from_block) and diagram.block(i.to_block):
            pairs.setdefault(frozenset(i.ends), []).append(i)
    square = diagram.lines == RIGHT_ANGLE
    router = _Router(
        [boxes[b.name] for b in diagram.blocks if b.name in boxes],
        [
            Box(b.x, b.y, text_width(s.name, FRAME_SIZE) + 2 * FRAME_PAD, FRAME_HEAD)
            for s in diagram.subsystems
            if (b := boxes.get(s.name)) is not None
        ],
        [boxes[s.name] for s in diagram.subsystems if s.name in boxes],
    )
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
            # one side of the pair for every line, whatever its direction
            first, second = sorted((i.from_block, i.to_block))
            pa, pb = boxes[first], boxes[second]
            d = (k - (len(group) - 1) / 2) * SPREAD
            if square and (routed := router.route(pa, pb, d)) is not None:
                out.append((i, routed, where))
                continue
            pts = _offset([pa.centre, pb.centre], d)
            pts = [_clip(pa, pts[0], pts[1]), _clip(pb, pts[1], pts[0])]
            out.append((i, pts, where))
    return out


def _clip(
    box: Box, inside: tuple[float, float], outside: tuple[float, float]
) -> tuple[float, float]:
    """The point where the segment from `inside` (in the box) to `outside` crosses the border."""
    x0, y0 = inside
    dx, dy = outside[0] - x0, outside[1] - y0
    t = 1.0
    if dx:
        edge = box.x + box.width if dx > 0 else box.x
        t = min(t, max(0.0, (edge - x0) / dx))
    if dy:
        edge = box.y + box.height if dy > 0 else box.y
        t = min(t, max(0.0, (edge - y0) / dy))
    return x0 + dx * t, y0 + dy * t


# ---- right-angle lines (`Diagram.lines` right-angle) -------------------------------------------
# Each line is made of horizontal and vertical runs. For each interface the router tries a few
# shapes (one straight run, an L, a Z through the gap between the blocks, a U around both) and
# takes the one that passes behind the fewest blocks, then runs along the fewest lines drawn
# before it, crosses the fewest of them, has the fewest bends and is the shortest. The ends of
# the lines on one side of a block are kept `SPREAD` apart. The same diagram gives the same lines.
# Two lines never share a track (a run on the same line as a run of another line): the shared
# run would read as one link with T-junctions, a link that the diagram does not have (HF3-09).
# A shape that shares costs as much as one behind a block, and a run that still shares is moved
# `SPREAD` aside (`_Router._unshare`).
END_PAD = 14.0  # the least room between a line end and the corner of its block (a port tab)
STRAIGHT_PAD = 6.0  # the same for a straight run between two blocks (the round corner)
LEG = 18.0  # how far a line runs out of a block before it turns (a U: 1 to 3 times)
ROUTE_HIDDEN, ROUTE_HEAD, ROUTE_ALONG, ROUTE_CROSS, ROUTE_BEND = 10000.0, 400.0, 40.0, 60.0, 30.0
NEAR = SPREAD / 2  # two runs nearer than this lie on each other
ROUTE_SHARED = ROUTE_HIDDEN  # a run on the track of another line (HF3-09)
SHARED_GAP = 1.0  # two runs nearer than this (and overlapping more) share a track
OUTWARD = {"left": (-1, 0), "right": (1, 0), "top": (0, -1), "bottom": (0, 1)}


def _sign(v: float) -> float:
    return (v > 0) - (v < 0)


def _side_span(box: Box, side: str, pad: float = END_PAD) -> tuple[float, float]:
    """The part of a side of `box` that a line end may use (`pad` off its corners)."""
    if side in ("left", "right"):
        lo, hi = box.y + pad, box.y + box.height - pad
    else:
        lo, hi = box.x + pad, box.x + box.width - pad
    if lo > hi:
        lo = hi = (lo + hi) / 2
    return lo, hi


def _side_at(box: Box, side: str, along: float) -> tuple[float, float]:
    """The point of `side` of `box` at `along` (y on the left and right, x on the top and
    bottom)."""
    if side == "left":
        return box.x, along
    if side == "right":
        return box.x + box.width, along
    if side == "top":
        return along, box.y
    return along, box.y + box.height


def _runs(points: Sequence[tuple[float, float]]) -> list[tuple[bool, float, float, float]]:
    """The runs of a right-angle line: (horizontal, the fixed coordinate, from, to with from <=
    to)."""
    out = []
    for (x1, y1), (x2, y2) in zip(points, points[1:], strict=False):
        if abs(y1 - y2) < 1e-9:
            out.append((True, y1, min(x1, x2), max(x1, x2)))
        else:
            out.append((False, x1, min(y1, y2), max(y1, y2)))
    return out


def _run_hides(run: tuple[bool, float, float, float], box: Box) -> bool:
    """True when the run passes through `box` (its border not counted)."""
    flat, at, lo, hi = run
    x0, y0, x1, y1 = box.x + 1.0, box.y + 1.0, box.x + box.width - 1.0, box.y + box.height - 1.0
    if flat:
        return y0 < at < y1 and lo < x1 and hi > x0
    return x0 < at < x1 and lo < y1 and hi > y0


def _tidy(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """The points without repeats and without middle points of a straight run."""
    out: list[tuple[float, float]] = []
    for p in points:
        if out and math.dist(out[-1], p) < 1e-9:
            continue
        if len(out) >= 2:
            (ax, ay), (bx, by) = out[-2], out[-1]
            if (abs(ax - bx) < 1e-9 and abs(bx - p[0]) < 1e-9) or (
                abs(ay - by) < 1e-9 and abs(by - p[1]) < 1e-9
            ):
                out[-1] = p
                continue
        out.append(p)
    return out


Stretches = list[tuple[float, float]]
GridState = tuple[int, int, int]  # the lane across x, the lane across y, 0 along x or 1 along y


def _overlap(stretches: Stretches, lo: float, hi: float) -> float:
    """How much of the stretch from `lo` to `hi` the `stretches` cover (summed in their order;
    a stretch that covers none of it adds nothing)."""
    total = 0.0
    for s, h in stretches:
        part = min(hi, h) - max(lo, s)
        if part > 0.0:
            total += part
    return total


def _covers(stretches: Stretches, lo: float, hi: float) -> bool:
    """True when the `stretches` cover some of the stretch from `lo` to `hi` (`_overlap` > 0)."""
    for s, h in stretches:
        if min(hi, h) > max(lo, s):
            return True
    return False


_Run = tuple[bool, float, float, float]
_UNKNOWN: Any = object()  # an edge of `_Grid.edges` not worked out yet
_TRACK_CELL = 64.0  # the size of a cell of `_Tracks` and `_Boxes`
_TRACK_PAD = NEAR + 1.0  # how far `_Tracks.near` looks beside a run (more than NEAR)


def _cell_span(lo: float, hi: float) -> range:
    return range(math.floor(lo / _TRACK_CELL), math.floor(hi / _TRACK_CELL) + 1)


class _Tracks:
    """Runs in a grid of cells and by their lane (LAG-01): the runs that may lie on, along or
    across a run, in the order they were added, so that the sums over them are the sums over
    all runs (the runs left out add nothing)."""

    def __init__(self, runs: Sequence[_Run] = ()) -> None:
        self.runs: list[_Run] = []
        self.cells: dict[tuple[int, int], list[int]] = {}
        self.lanes: dict[tuple[bool, int], list[int]] = {}
        for r in runs:
            self.add(r)

    def add(self, run: _Run) -> None:
        k = len(self.runs)
        self.runs.append(run)
        flat, at, lo, hi = run
        for a in _cell_span(lo, hi):
            for b in _cell_span(at, at):
                self.cells.setdefault((a, b) if flat else (b, a), []).append(k)
        self.lanes.setdefault((flat, math.floor(at / NEAR)), []).append(k)

    def near(self, run: _Run) -> list[_Run]:
        """The runs that share a cell with `run` widened by `_TRACK_PAD`: every run that lies
        along it nearer than `NEAR` or crosses it, and some more."""
        flat, at, lo, hi = run
        found: set[int] = set()
        cells = self.cells
        for a in _cell_span(lo - _TRACK_PAD, hi + _TRACK_PAD):
            for b in _cell_span(at - _TRACK_PAD, at + _TRACK_PAD):
                found.update(cells.get((a, b) if flat else (b, a), ()))
        return [self.runs[k] for k in sorted(found)]

    def on_lane(self, flat: bool, at: float, gap: float) -> list[_Run]:
        """The runs along `flat` at less than `gap` (at most `NEAR`) from `at`, and some more."""
        found: list[int] = []
        lo, hi = math.floor((at - gap - 1.0) / NEAR), math.floor((at + gap + 1.0) / NEAR)
        for n in range(lo, hi + 1):
            found += self.lanes.get((flat, n), ())
        return [self.runs[k] for k in sorted(found)]


class _Boxes:
    """Boxes in a grid of cells (LAG-01): the boxes that a run may pass through."""

    def __init__(self, boxes: Sequence[Box]) -> None:
        self.boxes = list(boxes)
        self.cells: dict[tuple[int, int], list[int]] = {}
        self.counts: dict[_Run, int] = {}
        for k, b in enumerate(self.boxes):
            for a in _cell_span(b.x, b.x + b.width):
                for c in _cell_span(b.y, b.y + b.height):
                    self.cells.setdefault((a, c), []).append(k)

    def hidden(self, run: _Run) -> int:
        """How many of the boxes `run` passes through (`_run_hides`), worked out once a run."""
        count = self.counts.get(run)
        if count is None:
            flat, at, lo, hi = run
            found: set[int] = set()
            row = math.floor(at / _TRACK_CELL)
            for a in _cell_span(lo, hi):
                found.update(self.cells.get((a, row) if flat else (row, a), ()))
            count = self.counts[run] = sum(1 for k in found if _run_hides(run, self.boxes[k]))
        return count


_Edge = tuple[float, float, float] | None


class _Lane:
    """One lane of `_Router._grid` (`_Router._lane_costs`): its stretches behind a block,
    through the name of a frame, along a line drawn before and on its track, and the runs along
    it worked out so far, by their two ends (`edge`). The router keeps a lane for the next
    lines while no new line comes near it (LAG-01)."""

    __slots__ = ("hides", "heads", "along", "shared", "edges")

    def __init__(
        self, hides: Stretches, heads: Stretches, along: Stretches, shared: Stretches
    ) -> None:
        self.hides, self.heads, self.along, self.shared = hides, heads, along, shared
        self.edges: dict[tuple[float, float], _Edge] = {}

    def edge(self, lo: float, hi: float) -> _Edge:
        """The run from `lo` to `hi` along the lane: None behind a block, else its length, what
        it costs through a frame name and along lines drawn before, and what it costs on the
        track of a line."""
        key = (lo, hi)
        if key in self.edges:
            return self.edges[key]
        found: _Edge = None
        if not _covers(self.hides, lo, hi):
            found = (
                hi - lo,
                ROUTE_HEAD * _covers(self.heads, lo, hi)
                + ROUTE_ALONG * _overlap(self.along, lo, hi),
                ROUTE_SHARED * (_overlap(self.shared, lo, hi) > SHARED_GAP),
            )
        self.edges[key] = found
        return found


@dataclass
class _Grid:
    """The lanes of `_Router._grid`: `lanes` (the x values, the y values), and for each lane
    its stretches behind a block, through a frame name and along a line drawn before (`rows`
    by y, `cols` by x; `_Router._lane_costs`)."""

    lanes: tuple[list[float], list[float]]
    rows: list[_Lane]
    cols: list[_Lane]
    # the run between two neighbouring nodes, by the lower node and the turn, found once (LAG-01)
    edges: dict[int, _Edge] = field(default_factory=dict)

    def node(self, p: Point) -> tuple[int, int]:
        return self.lanes[0].index(p[0]), self.lanes[1].index(p[1])

    def search(
        self, starts: list[tuple[tuple[int, int], int]], goals: list[tuple[tuple[int, int], int]]
    ) -> tuple[list[Point], int, int] | None:
        """The cheapest way from one of the `starts` (node, way out) to one of the `goals`
        (node, way in): its lane points, the start and the goal taken; None: no way."""
        # a state (ix, iy, way) is the number ((ix * height) + iy) * 2 + way, in the order of
        # the tuple: the costs, the order of the heap and the way found are the same (LAG-01)
        (xs, ys), rows, cols, edges = self.lanes, self.rows, self.cols, self.edges
        width, height = len(xs), len(ys)
        cost = [math.inf] * (width * height * 2)
        came = [-1] * len(cost)  # -1: a start
        origin = [0] * len(cost)
        heap: list[tuple[float, int]] = []
        for n, ((ix, iy), way) in enumerate(starts):
            state = (ix * height + iy) * 2 + way
            cost[state], came[state], origin[state] = LEG, -1, n
            heapq.heappush(heap, (LEG, state))
        ends = {ix * height + iy: n for n, ((ix, iy), _) in enumerate(goals)}
        best: tuple[float, int, int] | None = None
        pop, push = heapq.heappop, heapq.heappush
        while heap:
            c, state = pop(heap)
            if c > cost[state] + 1e-9:
                continue
            if best is not None and c >= best[0]:
                break
            node, way = divmod(state, 2)
            ix, iy = divmod(node, height)
            n = ends.get(node, -1)
            if n >= 0:
                total = c + LEG + (ROUTE_BEND if way != goals[n][1] else 0.0)
                if best is None or total < best[0]:
                    best = (total, state, n)
            # the next nodes, one lane on along x (turn 0) or y (1), with what each run costs;
            # none off the grid or behind a block; an edge by the lower of its two nodes
            for turn, low, nxt in (
                (0, node - height, node - height) if ix > 0 else (0, -1, -1),
                (1, node - 1, node - 1) if iy > 0 else (1, -1, -1),
                (0, node, node + height) if ix + 1 < width else (0, -1, -1),
                (1, node, node + 1) if iy + 1 < height else (1, -1, -1),
            ):
                if low < 0:
                    continue
                key = low * 2 + turn
                edge = edges.get(key, _UNKNOWN)
                if edge is _UNKNOWN:
                    # (the lanes are sorted and the two nodes neighbours)
                    if turn == 0:
                        lx = low // height
                        edge = rows[iy].edge(xs[lx], xs[lx + 1])
                    else:
                        ly = low % height
                        edge = cols[ix].edge(ys[ly], ys[ly + 1])
                    edges[key] = edge
                if edge is None:
                    continue
                length, heads_along, shared = edge
                more = length + (ROUTE_BEND if turn != way else 0.0)
                more += heads_along
                more += shared
                more = c + more
                nxt = nxt * 2 + turn
                if more < cost[nxt] - 1e-9:
                    cost[nxt], came[nxt], origin[nxt] = more, state, origin[state]
                    push(heap, (more, nxt))
        if best is None:
            return None
        trail: list[Point] = []
        back = best[1]
        while back >= 0:
            node = back // 2
            trail.append((xs[node // height], ys[node % height]))
            back = came[back]
        return trail[::-1], origin[best[1]], best[2]


class _Router:
    """Right-angle lines between the boxes of the blocks, one after the other: each line keeps
    off the blocks and off the lines placed before it where it can."""

    def __init__(
        self, blocks: Sequence[Box], heads: Sequence[Box] = (), frames: Sequence[Box] = ()
    ) -> None:
        self.blocks = list(blocks)
        self.heads = list(heads)  # the names of the subsystem frames: better not under a line
        # the borders of the frames and the blocks: a line along one is hard to see
        self.borders = [
            r
            for f in (*frames, *blocks)
            for r in _runs(
                [
                    (f.x, f.y),
                    (f.x + f.width, f.y),
                    (f.x + f.width, f.y + f.height),
                    (f.x, f.y + f.height),
                    (f.x, f.y),
                ]
            )
        ]
        self.strict = True  # False: a line end may sit on another one (a side is full)
        # the runs of the lines placed so far, the borders, the blocks and the frame names in
        # grids, and the blocks and frame names beside each lane (LAG-01)
        self.tracks = _Tracks()
        self.runs = self.tracks.runs
        self.border_tracks = _Tracks(self.borders)
        self.block_cells, self.head_cells = _Boxes(self.blocks), _Boxes(self.heads)
        self.lanes_kept: dict[tuple[int, float], _Lane] = {}
        self.used: dict[tuple[int, str], list[float]] = {}  # (id of box, side) -> line ends

    def _free(
        self,
        box: Box,
        side: str,
        want: float,
        also: tuple[Box, str] | None = None,
        pad: float = END_PAD,
    ) -> float | None:
        """The place on `side` of `box` nearest to `want` that is `SPREAD` from the line ends
        there (and on the side `also`, for a straight run that has its two ends at one place);
        None when the side is full (`strict`), else `want`."""
        lo, hi = _side_span(box, side, pad)
        if also is not None:
            lo2, hi2 = _side_span(*also, pad)
            lo, hi = max(lo, lo2), min(hi, hi2)
        want = min(max(want, lo), hi)
        taken = list(self.used.get((id(box), side), ()))
        if also is not None:
            taken += self.used.get((id(also[0]), also[1]), [])
        for k in range(0, 41):
            for at in (want + k * SPREAD / 2, want - k * SPREAD / 2):
                inside = lo - 1e-9 <= at <= hi + 1e-9
                if inside and all(abs(at - t) >= SPREAD - 1e-9 for t in taken):
                    return at
        return None if self.strict else want

    def _score(self, points: list[tuple[float, float]]) -> float:
        runs = _runs(points)
        hidden = sum(self.block_cells.hidden(r) for r in runs)
        heads = sum(self.head_cells.hidden(r) for r in runs)
        along = cross = 0.0
        shared = 0
        for run in runs:
            flat, at, lo, hi = run
            for f2, at2, lo2, hi2 in self.border_tracks.near(run):
                if flat == f2 and abs(at - at2) < NEAR:
                    along += max(0.0, min(hi, hi2) - max(lo, lo2))
            for f2, at2, lo2, hi2 in self.tracks.near(run):
                if flat == f2:
                    if abs(at - at2) < NEAR:
                        common = min(hi, hi2) - max(lo, lo2)
                        along += max(0.0, common)
                        shared += abs(at - at2) < SHARED_GAP and common > SHARED_GAP
                elif lo2 < at < hi2 and lo < at2 < hi:
                    cross += 1
        length = sum(hi - lo for _, _, lo, hi in runs)
        bends = len(points) - 2
        return (
            hidden * ROUTE_HIDDEN
            + shared * ROUTE_SHARED
            + heads * ROUTE_HEAD
            + along * ROUTE_ALONG
            + cross * ROUTE_CROSS
            + bends * ROUTE_BEND
            + length
        )

    def route(self, a: Box, b: Box, d: float) -> list[tuple[float, float]] | None:
        """The line from box `a` to box `b`, `d` from the middle (the lines of one pair of
        blocks are spread apart); None when the boxes overlap."""
        best: tuple[float, int, list[tuple[float, float]], list[tuple[Box, str, float]]] | None
        best = None
        shapes = self._shapes(a, b, d)
        if not shapes:  # every side is full: the ends may sit on others
            self.strict = False
            shapes = self._shapes(a, b, d)
            self.strict = True
        for n, (points, ends) in enumerate(shapes):
            points = _tidy(points)
            if len(points) < 2:
                continue
            score = self._score(points)
            if best is None or score < best[0] - 1e-6:
                best = (score, n, points, ends)
        if best is None or best[0] >= ROUTE_HIDDEN:  # behind a block: look for a way around
            for points, ends in self._grid(a, b, d):
                points = _tidy(points)
                score = self._score(points)
                if best is None or score < best[0] - 1e-6:
                    best = (score, len(shapes), points, ends)
        if best is None:
            return None
        score, _, points, ends = best
        points, ends = self._unshare(points, ends, score)
        for box, side, at in ends:
            self.used.setdefault((id(box), side), []).append(at)
        for run in _runs(points):
            self.tracks.add(run)
        return points

    def _shares(self, points: list[tuple[float, float]]) -> int:
        """The first run of `points` on the track of a line drawn before; -1: none."""
        for n, run in enumerate(_runs(points)):
            flat, at, lo, hi = run
            for f2, at2, lo2, hi2 in self.tracks.near(run):
                common = min(hi, hi2) - max(lo, lo2)
                if flat == f2 and abs(at - at2) < SHARED_GAP and common > SHARED_GAP:
                    return n
        return -1

    def _unshare(
        self,
        points: list[tuple[float, float]],
        ends: list[tuple[Box, str, float]],
        score: float,
    ) -> tuple[list[tuple[float, float]], list[tuple[Box, str, float]]]:
        """`points` with each run that lies on the track of a line drawn before moved aside
        (1 to 3 times `SPREAD`, the cheapest way that shares no more); the first or the last
        run moves its end along the side of its block, within the side and `SPREAD` from the
        other ends there. The line as it was when no move helps."""
        for _ in range(2 * len(points)):
            n = self._shares(points)
            if n < 0:
                break
            found: tuple[float, list[tuple[float, float]], list[tuple[Box, str, float]]] | None
            found = None
            for k in (1, -1, 2, -2, 3, -3):
                moved = self._moved(points, ends, n, k * SPREAD)
                if moved is None:
                    continue
                better = self._score(moved[0])
                if better < score - 1e-6 and (found is None or better < found[0] - 1e-6):
                    found = (better, *moved)
            if found is None:
                break
            score, points, ends = found
        return points, ends

    def _moved(
        self,
        points: list[tuple[float, float]],
        ends: list[tuple[Box, str, float]],
        n: int,
        by: float,
    ) -> tuple[list[tuple[float, float]], list[tuple[Box, str, float]]] | None:
        """`points` with run `n` moved `by` across it (and the end on a block with it); None
        when an end would leave its side or come nearer than `SPREAD` to another end."""
        y1, y2 = points[n][1], points[n + 1][1]
        flat = abs(y1 - y2) < 1e-9
        out = list(points)
        new_ends = list(ends)
        for m in (n, n + 1):
            x, y = out[m]
            out[m] = (x, y + by) if flat else (x + by, y)
            if m in (0, len(points) - 1):
                e = 0 if m == 0 else len(ends) - 1
                box, side, at = ends[e]
                lo, hi = _side_span(box, side)
                taken = self.used.get((id(box), side), [])
                place = at + by
                if not lo - 1e-9 <= place <= hi + 1e-9:
                    return None
                if any(abs(place - t) < SPREAD - 1e-9 for t in taken):
                    return None
                new_ends[e] = (box, side, place)
        tidy = _tidy(out)
        if len(tidy) < 2:
            return None
        return tidy, new_ends

    def _stubs(self, box: Box, d: float) -> list[tuple[str, float, Point, Point, int]]:
        """The ways out of `box`, one per side with room: (side, place, the point on the side,
        the point `LEG` out of it, 0 for a run along x or 1 along y)."""
        out = []
        cx, cy = box.centre
        for side, (px, py) in OUTWARD.items():
            way = 0 if py == 0 else 1
            at = self._free(box, side, (cy if way == 0 else cx) + d)
            if at is None:
                continue
            p = _side_at(box, side, at)
            out.append((side, at, p, (p[0] + px * LEG, p[1] + py * LEG), way))
        return out

    def _lane_costs(self, way: int, at: float) -> _Lane:
        """The lane `at` (way 0: y = at, along x; 1: x = at, along y): the stretches behind a
        block, through the name of a frame, along a line drawn before, and on its track. The
        same lane as before while no new run lies along it (the runs only grow)."""

        def across(boxes: Sequence[Box], keep: float) -> list[tuple[float, float]]:
            out = []
            for b in boxes:
                lo, hi = (b.y, b.y + b.height) if way == 0 else (b.x, b.x + b.width)
                if lo - keep < at < hi + keep:
                    out.append(
                        (b.x - keep, b.x + b.width + keep)
                        if way == 0
                        else (b.y - keep, b.y + b.height + keep)
                    )
            return out

        lane = way == 0
        runs = self.tracks.on_lane(lane, at, NEAR)
        along = [
            (lo, hi)
            for flat, c, lo, hi in (*runs, *self.border_tracks.on_lane(lane, at, NEAR))
            if flat == lane and abs(c - at) < NEAR
        ]
        shared = [(lo, hi) for flat, c, lo, hi in runs if flat == lane and abs(c - at) < SHARED_GAP]
        kept = self.lanes_kept.get((way, at))
        if kept is not None and len(kept.along) == len(along) and len(kept.shared) == len(shared):
            return kept
        # a lane keeps `END_PAD` off the blocks: a line along the border of a block looks like
        # a part of it
        if kept is None:
            hides, heads = across(self.blocks, END_PAD), across(self.heads, -1.0)
        else:
            hides, heads = kept.hides, kept.heads
        made = self.lanes_kept[(way, at)] = _Lane(hides, heads, along, shared)
        return made

    def _grid(self, a: Box, b: Box, d: float) -> list[Any]:
        """The cheapest line on a grid of lanes beside the blocks, for a line that no simple
        shape keeps off the blocks: out of a side of `a`, along the lanes, into a side of `b`.
        A run behind a block (or nearer to it than `END_PAD`) is not taken; a bend, a run
        through the name of a frame and a run along a line drawn before cost as in `_score`."""
        starts, goals = self._stubs(a, d), self._stubs(b, d)
        if not starts or not goals:
            return []
        values: tuple[set[float], set[float]] = (set(), set())
        for box in self.blocks:
            for k in (1, 2):
                values[0].update((box.x - k * LEG, box.x + box.width + k * LEG))
                values[1].update((box.y - k * LEG, box.y + box.height + k * LEG))
        for *_, q, _ in (*starts, *goals):
            values[0].add(q[0])
            values[1].add(q[1])
        grid = _Grid(
            (sorted(values[0]), sorted(values[1])),
            [self._lane_costs(0, y) for y in sorted(values[1])],
            [self._lane_costs(1, x) for x in sorted(values[0])],
        )
        found = grid.search(
            [(grid.node(q), way) for *_, q, way in starts],
            [(grid.node(q), way) for *_, q, way in goals],
        )
        if found is None:
            return []
        trail, first, last = found
        s, g = starts[first], goals[last]
        points = [s[2], *trail, g[2]]
        return [(points, [(a, s[0], s[1]), (b, g[0], g[1])])]

    def _shapes(
        self, a: Box, b: Box, d: float
    ) -> list[tuple[list[tuple[float, float]], list[tuple[Box, str, float]]]]:
        """The shapes to try from `a` to `b`: each its points and its ends (box, side, place)."""
        out = []
        for flip in (False, True):
            out += self._straight(a, b, d, flip)
            out += self._z(a, b, d, flip)
            out += self._l(a, b, d, flip)
            out += self._u(a, b, d, flip)
        return out

    @staticmethod
    def _axes(flip: bool) -> tuple[str, str, str, str]:
        """The sides across the main direction: left and right (`flip` False) or top and
        bottom."""
        return ("top", "bottom", "left", "right") if flip else ("left", "right", "top", "bottom")

    @staticmethod
    def _pt(flip: bool, main: float, cross: float) -> tuple[float, float]:
        return (cross, main) if flip else (main, cross)

    @staticmethod
    def _span(box: Box, flip: bool) -> tuple[float, float, float]:
        """The start, end and middle of the box along the main direction."""
        if flip:
            return box.y, box.y + box.height, box.y + box.height / 2
        return box.x, box.x + box.width, box.x + box.width / 2

    @staticmethod
    def _cspan(box: Box, flip: bool) -> tuple[float, float, float]:
        """The start, end and middle of the box across the main direction."""
        return _Router._span(box, not flip)

    def _facing(self, a: Box, b: Box, flip: bool) -> tuple[str, str, float, float] | None:
        """The sides of `a` and `b` that face each other along the main direction, with their
        coordinates; None when the boxes overlap along it."""
        lo, hi, near, far = self._axes(flip)
        a0, a1, _ = self._span(a, flip)
        b0, b1, _ = self._span(b, flip)
        if b0 > a1:
            return hi, lo, a1, b0
        if a0 > b1:
            return lo, hi, a0, b1
        return None

    def _straight(self, a: Box, b: Box, d: float, flip: bool) -> list[Any]:
        facing = self._facing(a, b, flip)
        if facing is None:
            return []
        sa, sb, ma, mb = facing
        a0, a1, _ = self._cspan(a, flip)
        b0, b1, _ = self._cspan(b, flip)
        # (nearer to the corners than elsewhere: two blocks that are a little apart, such as a
        # block in a frame and one outside it, keep their straight lines)
        lo, hi = max(a0, b0) + STRAIGHT_PAD, min(a1, b1) - STRAIGHT_PAD
        if lo > hi:
            return []
        at = self._free(a, sa, (lo + hi) / 2 + d, (b, sb), STRAIGHT_PAD)
        if at is None or not lo - 1e-9 <= at <= hi + 1e-9:
            return []
        points = [self._pt(flip, ma, at), self._pt(flip, mb, at)]
        return [(points, [(a, sa, at), (b, sb, at)])]

    def _z(self, a: Box, b: Box, d: float, flip: bool) -> list[Any]:
        """Out of the facing sides, across in the gap between the boxes, in again."""
        facing = self._facing(a, b, flip)
        if facing is None:
            return []
        sa, sb, ma, mb = facing
        _, _, ca = self._cspan(a, flip)
        _, _, cb = self._cspan(b, flip)
        at_a = self._free(a, sa, ca + d)
        at_b = self._free(b, sb, cb + d)
        if at_a is None or at_b is None:
            return []
        turn = _sign(mb - ma) * _sign(at_b - at_a)
        toward = _sign(mb - ma)
        centre = (ma + mb) / 2 - turn * d
        # across in the middle of the gap, or just off one of the two boxes
        mids = [centre + k * SPREAD for k in (0, -1, 1, -2, 2)]
        mids += [ma + toward * (LEG + SPREAD) - turn * d, mb - toward * (LEG + SPREAD) - turn * d]
        out = []
        for m in mids:
            if not min(ma, mb) + END_PAD <= m <= max(ma, mb) - END_PAD:
                continue
            points = [
                self._pt(flip, ma, at_a),
                self._pt(flip, m, at_a),
                self._pt(flip, m, at_b),
                self._pt(flip, mb, at_b),
            ]
            out.append((points, [(a, sa, at_a), (b, sb, at_b)]))
        return out

    def _l(self, a: Box, b: Box, d: float, flip: bool) -> list[Any]:
        """Out of `a` along the main direction, then across into `b`."""
        lo, hi, near, far = self._axes(flip)
        a0, a1, _ = self._span(a, flip)
        b0, b1, bm = self._span(b, flip)
        c0, c1, ca = self._cspan(a, flip)
        e0, e1, _ = self._cspan(b, flip)
        if bm > a1 + END_PAD:
            sa, ma, toward = hi, a1, 1.0
        elif bm < a0 - END_PAD:
            sa, ma, toward = lo, a0, -1.0
        else:
            return []
        at_a = self._free(a, sa, ca + d)
        if at_a is None:
            return []
        if at_a < e0:
            sb, mb, down = near, e0, 1.0
        elif at_a > e1:
            sb, mb, down = far, e1, -1.0
        else:
            return []
        at_b = self._free(b, sb, bm - toward * down * d)
        if at_b is None or (at_b - ma) * toward < END_PAD:
            return []
        points = [self._pt(flip, ma, at_a), self._pt(flip, at_b, at_a), self._pt(flip, at_b, mb)]
        return [(points, [(a, sa, at_a), (b, sb, at_b)])]

    def _u(self, a: Box, b: Box, d: float, flip: bool) -> list[Any]:
        """Out of the same side of both boxes, around both."""
        lo, hi, _, _ = self._axes(flip)
        a0, a1, _ = self._span(a, flip)
        b0, b1, _ = self._span(b, flip)
        _, _, ca = self._cspan(a, flip)
        _, _, cb = self._cspan(b, flip)
        out = []
        tries = [(hi, max(a1, b1) + k * LEG) for k in (1, 2, 3)]
        tries += [(lo, min(a0, b0) - k * LEG) for k in (1, 2, 3)]
        for side, m in tries:
            at_a = self._free(a, side, ca + d)
            at_b = self._free(b, side, cb + d)
            if at_a is None or at_b is None:
                continue
            ma = a1 if side == hi else a0
            mb = b1 if side == hi else b0
            outward = 1.0 if side == hi else -1.0
            m += outward * abs(d)
            points = [
                self._pt(flip, ma, at_a),
                self._pt(flip, m, at_a),
                self._pt(flip, m, at_b),
                self._pt(flip, mb, at_b),
            ]
            out.append((points, [(a, side, at_a), (b, side, at_b)]))
        return out


def _right_angle_route(
    a: Box, b: Box, route: Sequence[tuple[float, float]]
) -> list[tuple[float, float]]:
    """The bend points of the file (`Interface.route`) joined by horizontal and vertical runs,
    from the side of `a` to the side of `b`."""

    def end(box: Box, p: tuple[float, float]) -> list[tuple[float, float]]:
        x, y = p
        # (not nearer to a corner than `END_PAD`: a port tab sits where the line ends)
        if box.y < y < box.y + box.height:  # level with the box: out of its left or right side
            y = min(max(y, box.y + END_PAD), box.y + box.height - END_PAD)
            return [(box.x if x < box.x else box.x + box.width, y)]
        if box.x < x < box.x + box.width:  # above or below it
            x = min(max(x, box.x + END_PAD), box.x + box.width - END_PAD)
            return [(x, box.y if y < box.y else box.y + box.height)]
        cx, cy = box.centre
        return [(box.x if x < box.x else box.x + box.width, cy), (x, cy)]

    points = [*end(a, route[0]), *route, *end(b, route[-1])[::-1]]
    out = [points[0]]
    for p in points[1:]:
        q = out[-1]
        if abs(p[0] - q[0]) > 1e-9 and abs(p[1] - q[1]) > 1e-9:
            out.append((p[0], q[1]))  # across first, then down or up
        out.append(p)
    return _tidy(out)
