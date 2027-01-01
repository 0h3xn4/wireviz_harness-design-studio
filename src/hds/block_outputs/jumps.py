# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The jumps where two lines of the block diagram cross, and the runs of two lines that share a
track."""

from __future__ import annotations

import math
import threading
from collections import OrderedDict
from collections.abc import Sequence
from typing import Any

from hds.block_outputs.base import Point, Points, stop_point
from hds.block_outputs.lanes import SHARED_GAP
from hds.block_outputs.placement import layout
from hds.block_outputs.router import _runs
from hds.block_outputs.routes import _lines
from hds.blocks import Diagram

# ---- line jumps: where two lines cross, one jumps over the other, so that a crossing is never
# read as a junction of the two links (Burki, 2026-12-16) -------------------------------------
JUMP = 5.0  # the radius of a jump
JUMP_STEPS = 8  # the runs of the half circle (the canvas, the SVG and the PNG draw polylines)
CROSS_EPS = 0.5  # a crossing nearer than this to the end of a run is a touch, not a crossing


def _crossing(p: Point, q: Point, r: Point, s: Point) -> tuple[float, float] | None:
    """Where the run `p`-`q` crosses the run `r`-`s`: the distance along each run; None when
    they do not cross (parallel, apart, or meeting at the end of a run)."""
    ax, ay, bx, by = q[0] - p[0], q[1] - p[1], s[0] - r[0], s[1] - r[1]
    den = ax * by - ay * bx
    if abs(den) < 1e-9:
        return None
    wx, wy = r[0] - p[0], r[1] - p[1]
    t, u = (wx * by - wy * bx) / den, (wx * ay - wy * ax) / den
    la, lb = math.hypot(ax, ay), math.hypot(bx, by)
    if min(t * la, (1 - t) * la, u * lb, (1 - u) * lb) <= CROSS_EPS:
        return None
    return t * la, u * lb


def _level(p: Point, q: Point) -> float:
    """How level the run is (more level runs jump)."""
    return abs(q[0] - p[0]) - abs(q[1] - p[1])


JumpPlaces = dict[tuple[int, int], list[tuple[float, float]]]  # (line, run) -> [(along, radius)]
Crossing = tuple[tuple[int, int, float, float], tuple[int, int, float, float], Point]


def shared_tracks(diagram: Diagram) -> list[tuple[str, str, str]]:
    """The pairs of links whose lines share a track in the drawing (a level or upright run on
    the same line as a run of the other, overlapping more than `SHARED_GAP`): (id, id, where,
    as `x, y` of the middle of the shared part). The router keeps its own lines apart, so this
    is a safety net for a line drawn through bend points of the file (HF3-09)."""
    found = _lines(diagram, layout(diagram))
    runs = [[r for r in _runs(p) if _upright_or_level(r, p)] for _, p, _ in found]
    # the lines with a run on each track (level or upright, by `at` in steps of SHARED_GAP):
    # only two lines with runs on the same or the next track can share one (SPD-02: every two
    # lines were compared, 0.3-0.4 s for 400 to 658 links)
    on: dict[tuple[bool, int], set[int]] = {}
    for n, mine in enumerate(runs):
        for flat, at, _, _ in mine:
            on.setdefault((flat, math.floor(at / SHARED_GAP)), set()).add(n)
    out: list[tuple[str, str, str]] = []
    for n, (i, _, _) in enumerate(found):
        mine = runs[n]
        near: set[int] = set()
        for flat, at, _, _ in mine:
            track = math.floor(at / SHARED_GAP)
            for t in (track - 1, track, track + 1):
                near.update(on.get((flat, t), ()))
        for m in sorted(k for k in near if k > n):
            hit = _shared_at(mine, runs[m])
            if hit is not None:
                out.append((i.id, found[m][0].id, f"{round(hit[0])}, {round(hit[1])}"))
    return out


def _upright_or_level(run: tuple[bool, float, float, float], points: Sequence[Point]) -> bool:
    """True when `run` (of `_runs(points)`) is truly level or upright (`_runs` takes every
    run that is not level for upright)."""
    flat, at, lo, hi = run
    return flat or any(
        abs(a[0] - at) < 1e-9 and abs(b[0] - at) < 1e-9
        for a, b in zip(points, points[1:], strict=False)
    )


def _shared_at(
    a: Sequence[tuple[bool, float, float, float]], b: Sequence[tuple[bool, float, float, float]]
) -> Point | None:
    for flat, at, lo, hi in a:
        for f2, at2, lo2, hi2 in b:
            common = min(hi, hi2) - max(lo, lo2)
            if flat == f2 and abs(at - at2) < SHARED_GAP and common > SHARED_GAP:
                mid = (max(lo, lo2) + min(hi, hi2)) / 2
                return (mid, at) if flat else (at, mid)
    return None


_CELL = 64.0  # the side of a cell of the grid of `_segment_cells` and `_near_runs`
_CELL_EPS = 1e-6  # how far a segment is taken to reach into the next cell (rounding)


def _segment_cells(p: Point, q: Point, size: float = _CELL) -> list[tuple[int, int]]:
    """The cells of a square grid (`size` wide) that the segment `p`-`q` passes through, and
    the cells that it comes within `_CELL_EPS` of: every point of the segment lies in one of
    them, so two segments that meet have a cell in common. Fewer than the cells of its bounds:
    a long slanted line of a big block diagram lay in hundreds of cells (LAG-01)."""
    (x0, y0), (x1, y1) = (p, q) if p[0] <= q[0] else (q, p)
    out: list[tuple[int, int]] = []
    first, last = math.floor((x0 - _CELL_EPS) / size), math.floor((x1 + _CELL_EPS) / size)
    dx = x1 - x0
    for cx in range(first, last + 1):
        if dx > 0:
            lo = max(x0, cx * size)
            hi = min(x1, (cx + 1) * size)
            ya = y0 + (y1 - y0) * ((lo - x0) / dx) if lo > x0 else y0
            yb = y0 + (y1 - y0) * ((hi - x0) / dx) if hi < x1 else y1
            ya, yb = min(ya, yb), max(ya, yb)
        else:
            ya, yb = min(y0, y1), max(y0, y1)
        top, bottom = math.floor((ya - _CELL_EPS) / size), math.floor((yb + _CELL_EPS) / size)
        out += [(cx, cy) for cy in range(top, bottom + 1)]
    return out


def _near_runs(runs: Sequence[Sequence[tuple[Point, Point]]]) -> list[tuple[int, int, int, int]]:
    """The pairs of runs of two lines (line a, run m, line b, run n, a < b) that pass through a
    common cell (`_segment_cells`), in the order of a, b, m, n: two runs that cross are among
    them. The crossings of a big block diagram were looked for between every two runs
    (LAG-01)."""
    cells: dict[tuple[int, int], list[tuple[int, int]]] = {}
    for a, line in enumerate(runs):
        for m, (p, q) in enumerate(line):
            for cell in _segment_cells(p, q):
                cells.setdefault(cell, []).append((a, m))
    pairs: set[tuple[int, int, int, int]] = set()
    for here in cells.values():
        stop_point()  # (a drawing in the Workbench worker that a newer change replaced)
        for one in range(len(here)):
            a, m = here[one]
            for two in range(one + 1, len(here)):
                b, n = here[two]
                if a < b:
                    pairs.add((a, m, b, n))
                elif b < a:
                    pairs.add((b, n, a, m))
    return sorted(pairs, key=lambda x: (x[0], x[2], x[1], x[3]))


_CROSSED: OrderedDict[tuple[Any, ...], list[Crossing]] = OrderedDict()


def _crossings(lines: Sequence[Sequence[Point]]) -> list[Crossing]:
    """Each crossing of two lines: for each of the two (line, run, distance along the run, room
    for a jump between the corners of the run), and the point. Worked out once for the same
    lines (the jumps and the frame names that keep off the crossings ask for them, LAG-01)."""
    key = tuple(tuple(tuple(p) for p in pts) for pts in lines)
    with _JUMPED_LOCK:
        known = _CROSSED.get(key)
        if known is not None:
            _CROSSED.move_to_end(key)
            return list(known)
    out = _crossed(lines)
    with _JUMPED_LOCK:
        _CROSSED[key] = list(out)
        while len(_CROSSED) > _JUMPED_KEEP:
            _CROSSED.popitem(last=False)
    return out


def _crossed(lines: Sequence[Sequence[Point]]) -> list[Crossing]:
    out: list[Crossing] = []
    runs = [list(zip(pts, pts[1:], strict=False)) for pts in lines]
    for k, (a, m, b, n) in enumerate(_near_runs(runs)):
        if not k % 1024:
            stop_point()
        (p, q), (r, s) = runs[a][m], runs[b][n]
        hit = _crossing(p, q, r, s)
        if hit is None:
            continue
        room_a = min(hit[0], math.dist(p, q) - hit[0]) - CROSS_EPS
        room_b = min(hit[1], math.dist(r, s) - hit[1]) - CROSS_EPS
        t = hit[0] / math.dist(p, q)
        at = (p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t)
        out.append(((a, m, hit[0], room_a), (b, n, hit[1], room_b), at))
    return out


def _find_jumps(lines: Sequence[Sequence[Point]], dashed: Sequence[bool] = ()) -> JumpPlaces:
    """The jumps of the lines: at each crossing a solid line jumps over a dashed one (a jump
    could fall into a gap of the dashes); else the more level run jumps (a horizontal run over
    a vertical one; of two alike the later line). The other one jumps when the jump does not
    fit between the corners of that run."""
    jumps: JumpPlaces = {}

    def gaps(line: int) -> bool:
        return line < len(dashed) and dashed[line]

    for k, (one, two, _) in enumerate(_crossings(lines)):
        if not k % 1024:
            stop_point()
        mine = [one, two]
        (a, m, _, _), (b, n, _, _) = one, two
        first, second = lines[a][m : m + 2], lines[b][n : n + 2]
        if gaps(a) != gaps(b):
            if gaps(a):
                mine.reverse()  # the solid one jumps
        elif _level(first[0], first[1]) <= _level(second[0], second[1]):
            mine.reverse()  # the later line, or the more level run
        if mine[0][3] < JUMP and mine[1][3] > mine[0][3]:
            mine.reverse()  # no room between the corners: the other run jumps
        line, run, along, room = mine[0]
        jumps.setdefault((line, run), []).append((along, min(JUMP, room)))
    return jumps


def _merged(hops: list[tuple[float, float]]) -> list[tuple[float, float, float]]:
    """The jumps of one run as (start, end, height), near ones made one wider jump."""
    out: list[tuple[float, float, float]] = []
    for along, radius in sorted(hops):
        a, b = along - radius, along + radius
        if out and a <= out[-1][1] + JUMP:
            a0, _, h = out[-1]
            out[-1] = (a0, max(b, out[-1][1]), max(h, radius))
        else:
            out.append((a, b, radius))
    return out


def _jump_points(p: Point, q: Point, hops: list[tuple[float, float]]) -> list[Point]:
    """The points of the jumps on the run `p`-`q` (without `p` and `q`): half circles to the
    top of the page (to the left on an upright run)."""
    length = math.dist(p, q)
    ux, uy = (q[0] - p[0]) / length, (q[1] - p[1]) / length
    nx, ny = uy, -ux  # a normal of the run; turn it to the top, or to the left
    if ny > 1e-9 or (abs(ny) <= 1e-9 and nx > 0):
        nx, ny = -nx, -ny
    out: list[Point] = []
    for a, b, h in _merged(hops):
        c, w = (a + b) / 2, (b - a) / 2
        for k in range(JUMP_STEPS + 1):
            phi = math.pi * k / JUMP_STEPS
            along, off = c - w * math.cos(phi), h * math.sin(phi)
            out.append((p[0] + ux * along + nx * off, p[1] + uy * along + ny * off))
    return out


_JUMPED: OrderedDict[tuple[Any, ...], list[Points]] = OrderedDict()
_JUMPED_KEEP = 4  # the jumps and crossings of this many drawings are kept
_JUMPED_LOCK = threading.Lock()


def jumped(lines: Sequence[Sequence[Point]], dashed: Sequence[bool] = ()) -> list[Points]:
    """The points of the lines with a jump wherever two of them cross (`dashed`: which lines
    are drawn with gaps). Lines that cross no other line keep their points. The jumps of the
    same lines are worked out once (LAG-01: a redraw that moved no line, such as the halo of a
    harness or a changed field, looked for them again)."""
    key = (tuple(tuple(tuple(p) for p in pts) for pts in lines), tuple(dashed))
    with _JUMPED_LOCK:
        known = _JUMPED.get(key)
        if known is not None:
            _JUMPED.move_to_end(key)
            return [list(pts) for pts in known]
    out = _jumped(lines, dashed)
    with _JUMPED_LOCK:
        _JUMPED[key] = [list(pts) for pts in out]
        while len(_JUMPED) > _JUMPED_KEEP:
            _JUMPED.popitem(last=False)
    return out


def _jumped(lines: Sequence[Sequence[Point]], dashed: Sequence[bool]) -> list[Points]:
    jumps = _find_jumps(lines, dashed)
    out: list[Points] = []
    for a, pts in enumerate(lines):
        stop_point()
        new: Points = [pts[0]] if pts else []
        for m, (p, q) in enumerate(zip(pts, pts[1:], strict=False)):
            if (a, m) in jumps:
                new += _jump_points(p, q, jumps[(a, m)])
            new.append(q)
        out.append(new)
    return out
