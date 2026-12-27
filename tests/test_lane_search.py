# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The search along the lanes of a right-angle line finds the way of the search in the order of
the costs that it replaces (R224): the same lane points, start and goal, also where two ways
cost the same. The reference below is the search of 6.39.0."""

from __future__ import annotations

import heapq
import math
import random

import pytest

from hds.block_outputs.lanes import LEG, ROUTE_BEND, _Grid, _Lane


def _reference(grid: _Grid, starts: list, goals: list) -> tuple | None:
    """The search in the order of the costs (Dijkstra) of 6.39.0."""
    (xs, ys), rows, cols = grid.lanes, grid.rows, grid.cols
    width, height = len(xs), len(ys)
    cost = [math.inf] * (width * height * 2)
    came = [-1] * len(cost)
    origin = [0] * len(cost)
    heap: list[tuple[float, int]] = []
    for n, ((ix, iy), way) in enumerate(starts):
        state = (ix * height + iy) * 2 + way
        cost[state], came[state], origin[state] = LEG, -1, n
        heapq.heappush(heap, (LEG, state))
    ends = {ix * height + iy: n for n, ((ix, iy), _) in enumerate(goals)}
    best = None
    while heap:
        c, state = heapq.heappop(heap)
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
        for turn, low, nxt in (
            (0, node - height, node - height) if ix > 0 else (0, -1, -1),
            (1, node - 1, node - 1) if iy > 0 else (1, -1, -1),
            (0, node, node + height) if ix + 1 < width else (0, -1, -1),
            (1, node, node + 1) if iy + 1 < height else (1, -1, -1),
        ):
            if low < 0:
                continue
            if turn == 0:
                lx = low // height
                edge = rows[iy].edge(xs[lx], xs[lx + 1])
            else:
                ly = low % height
                edge = cols[ix].edge(ys[ly], ys[ly + 1])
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
                heapq.heappush(heap, (more, nxt))
    if best is None:
        return None
    trail = []
    back = best[1]
    while back >= 0:
        node = back // 2
        trail.append((xs[node // height], ys[node % height]))
        back = came[back]
    return trail[::-1], origin[best[1]], best[2]


def _stretches(rng: random.Random, span: float, most: int) -> list[tuple[float, float]]:
    out = []
    for _ in range(rng.randint(0, most)):
        lo = rng.randrange(0, int(span), 6) * 1.0
        out.append((lo, lo + rng.randrange(6, 120, 6)))
    return out


def _grid(rng: random.Random) -> _Grid:
    # lanes on a coarse step, so that many ways cost exactly the same (ties)
    xs = sorted(
        {rng.randrange(0, 600, rng.choice((6, 12, 18))) * 1.0 for _ in range(rng.randint(2, 18))}
    )
    ys = sorted(
        {rng.randrange(0, 600, rng.choice((6, 12, 18))) * 1.0 for _ in range(rng.randint(2, 18))}
    )

    def lane() -> _Lane:
        return _Lane(
            _stretches(rng, 600, 2),
            _stretches(rng, 600, 1),
            _stretches(rng, 600, 3),
            _stretches(rng, 600, 1),
        )

    return _Grid((xs, ys), [lane() for _ in ys], [lane() for _ in xs])


def _ends(rng: random.Random, w: int, h: int) -> list:
    return [
        ((rng.randrange(w), rng.randrange(h)), rng.randrange(2)) for _ in range(rng.randint(1, 4))
    ]


@pytest.mark.parametrize("seed", range(40))
def test_the_search_finds_the_way_of_the_search_in_cost_order(seed: int) -> None:
    """R-PERF-62: on random lanes with stretches behind blocks, through frame names and along
    other lines, the goal-directed search returns what the search in cost order returned."""
    rng = random.Random(seed)
    for _ in range(25):
        grid = _grid(rng)
        w, h = len(grid.lanes[0]), len(grid.lanes[1])

        starts, goals = _ends(rng, w, h), _ends(rng, w, h)
        assert grid.search(starts, goals) == _reference(grid, starts, goals)
