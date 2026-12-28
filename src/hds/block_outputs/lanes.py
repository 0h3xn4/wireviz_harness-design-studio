# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The lanes beside the blocks that a right-angle line may take when no simple shape keeps it off
them, and the search for the cheapest way along them (`_Grid`, used by the router)."""

from __future__ import annotations

import heapq
import math
from dataclasses import dataclass
from typing import Any

from hds.block_outputs.base import SPREAD, Point

# ---- right-angle lines (`Diagram.lines` right-angle) -------------------------------------------
# Each line is made of horizontal and vertical runs. For each interface the router tries a few
# shapes (one straight run, an L, a Z through the gap between the blocks, a U around both) and
# ranks them: the fewest blocks passed behind, then the fewest lines run along and crossed, the
# fewest bends, the shortest (`routes` does this among the blocks near the two blocks of the line
# and then moves the lines apart, R254). The ends of the lines on one side of a block are kept
# `SPREAD` apart. The same diagram gives the same lines.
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


_UNKNOWN: Any = object()  # an edge of `_Grid.search` not worked out yet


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

    def node(self, p: Point) -> tuple[int, int]:
        return self.lanes[0].index(p[0]), self.lanes[1].index(p[1])

    def search(
        self, starts: list[tuple[tuple[int, int], int]], goals: list[tuple[tuple[int, int], int]]
    ) -> tuple[list[Point], int, int] | None:
        """The cheapest way from one of the `starts` (node, way out) to one of the `goals`
        (node, way in): its lane points, the start and the goal taken; None: no way.

        The way of a search in the order of the costs (Dijkstra), found sooner (LAG-01, R224):
        the nodes are taken in the order of their cost plus the length still to go at least
        (to the nearest goal, along x and y; no run costs less than its length), and a node
        reached at the same cost from two nodes keeps the one that the search in the order of
        the costs takes first (the lower cost, then the lower state). A state (ix, iy, way) is
        the number ((ix * height) + iy) * 2 + way."""
        (xs, ys), rows, cols = self.lanes, self.rows, self.cols
        width, height = len(xs), len(ys)
        size = width * height * 2
        cost = [math.inf] * size
        came = [-1] * size  # -1: a start
        edges: list[Any] = [_UNKNOWN] * size  # the run from a node, by the node and the turn
        first: dict[int, int] = {}  # a start state -> its number in `starts`
        # the length still to go from a node at least: along x plus along y to the nearest goal
        # (no run costs less than its length), worked out once a node
        pairs = [
            ([abs(x - xs[gx]) for x in xs], [abs(y - ys[gy]) for y in ys]) for (gx, gy), _ in goals
        ]
        left = [-1.0] * (width * height)

        def to_go(node: int) -> float:
            jx = node // height
            jy = node - jx * height
            h = left[node] = min(far_x[jx] + far_y[jy] for far_x, far_y in pairs)
            return h

        heap: list[tuple[float, int, float]] = []
        for n, ((ix, iy), way) in enumerate(starts):
            state = (ix * height + iy) * 2 + way
            h = to_go(ix * height + iy)
            cost[state], came[state], first[state] = LEG, -1, n
            heapq.heappush(heap, (LEG + h, state, LEG))
        ends = {ix * height + iy: n for n, ((ix, iy), _) in enumerate(goals)}
        best = (math.inf, 0.0, 0, -1)  # the total, the cost, the state and the goal of the way
        limit = math.inf
        pop, push = heapq.heappop, heapq.heappush
        while heap:
            f, state, c = pop(heap)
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
                if (total, c, state) < best[:3]:
                    best = (total, c, state, n)
                    limit = total
            # the next nodes, one lane on along x (turn 0) or y (turn 1), each with what the run
            # costs (an edge by the lower of its two nodes); none off the grid or behind a block
            steps = []
            if ix > 0:
                low = node - height
                edge = edges[2 * low]
                if edge is _UNKNOWN:
                    edge = edges[2 * low] = rows[iy].edge(xs[ix - 1], xs[ix])
                steps.append((0, low, edge))
            if iy > 0:
                low = node - 1
                edge = edges[2 * low + 1]
                if edge is _UNKNOWN:
                    edge = edges[2 * low + 1] = cols[ix].edge(ys[iy - 1], ys[iy])
                steps.append((1, low, edge))
            if ix + 1 < width:
                edge = edges[2 * node]
                if edge is _UNKNOWN:
                    edge = edges[2 * node] = rows[iy].edge(xs[ix], xs[ix + 1])
                steps.append((0, node + height, edge))
            if iy + 1 < height:
                edge = edges[2 * node + 1]
                if edge is _UNKNOWN:
                    edge = edges[2 * node + 1] = cols[ix].edge(ys[iy], ys[iy + 1])
                steps.append((1, node + 1, edge))
            for turn, nxt, edge in steps:
                if edge is None:
                    continue
                length, heads_along, shared = edge
                more = length + ROUTE_BEND * (turn != way)
                more += heads_along
                more += shared
                more = c + more
                to = nxt * 2 + turn
                was = cost[to]
                if more < was - 1e-9:
                    cost[to], came[to] = more, state
                    h = left[nxt]
                    if h < 0.0:
                        h = to_go(nxt)
                    push(heap, (more + h, to, more))
                elif more <= was + 1e-9 and came[to] >= 0:
                    old = came[to]  # the same cost: the node taken first in cost order
                    if (c, state) < (cost[old], old):
                        came[to] = state
        if best[3] < 0:
            return None
        trail: list[Point] = []
        back = start = best[2]
        while back >= 0:
            node = back // 2
            trail.append((xs[node // height], ys[node % height]))
            start, back = back, came[back]
        return trail[::-1], first[start], best[3]
