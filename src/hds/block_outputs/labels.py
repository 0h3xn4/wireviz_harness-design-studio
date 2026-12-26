# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Where the labels of the lines of the block diagram go, and the box connector names at the
ends of a built line (R30)."""

from __future__ import annotations

import math
import threading
from collections import OrderedDict
from collections.abc import Callable, Mapping, Sequence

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
    text_width,
)
from hds.block_outputs.jumps import _crossing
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
    `least` is kept for the callers; the place is added to `taken`."""
    w, h = width + 6.0, SMALL_SIZE * 1.5
    steps = [0.5 + k * 0.05 * sign for k in range(1, 10) for sign in (-1, 1)]
    tries = (where, 0.5, *steps)
    # on the line first; then just above or below it (a short line between crowded blocks)
    places = [(t, 0.0, 0.0) for t in tries] + [
        (t, 0.0, k * h) for k in (-1, 1, -2, 2) for t in tries
    ]

    def box_at(place: tuple[float, float, float]) -> Box:
        x, y = _along(points, place[0])
        return Box(x + place[1] - w / 2, y + place[2] - h / 2, w, h)

    def free(box: Box, of: Sequence[Box]) -> bool:
        return not any(_overlaps(box, other) for other in of)

    def take(box: Box) -> tuple[float, float]:
        taken.append(box)
        return box.x + w / 2, box.y + h / 2

    def cover(place: tuple[float, float, float]) -> float:
        box = box_at(place)
        on_blocks = sum(_covered(box, other) for other in taken[:blocks])
        on_labels = sum(_covered(box, other) for other in taken[blocks:])
        return BLOCK_COVER * on_blocks + on_labels + (1.0 if place[2] else 0.0)

    far_places: list[Place] = []

    def far() -> list[Place]:  # made only when a label does not fit near its line
        if not far_places:
            far_places.extend(
                p for p in _off_line(tries, w, h) if ceiling is None or box_at(p).y >= ceiling
            )
        return far_places

    runs = [(r, s) for line in others for r, s in zip(line, line[1:], strict=False)]

    def roomy(box: Box) -> bool:
        room = Box(box.x - AIR, box.y - AIR, box.width + 2 * AIR, box.height + 2 * AIR)
        return free(room, taken[:blocks])

    def plain(place: tuple[float, float, float], box: Box) -> bool:
        """No other line runs between the label and its own line."""
        anchor = _along(points, place[0])
        centre = (box.x + w / 2, box.y + h / 2)
        return not any(_crossing(anchor, centre, r, s) is not None for r, s in runs)

    def nearest_plain(box: Box) -> bool:
        """No other line runs between the label and the nearest point of its own line, and that
        point is not an end of the line (a label past the end of its line belongs to none)."""
        centre = (box.x + w / 2, box.y + h / 2)
        foot = _foot(points, centre)
        if min(math.dist(foot, points[0]), math.dist(foot, points[-1])) < 1.0:
            return False
        return not any(_crossing(foot, centre, r, s) is not None for r, s in runs)

    def unbundled(place: tuple[float, float, float], box: Box) -> bool:
        """No other line runs through the label alongside its own line (VIS2-14: in a bundle of
        parallel lines a label on one line was written across the strokes of its neighbours)."""
        if not bundles:
            return True
        hx, hy = heading(place[0])
        right, bottom = box.x + box.width, box.y + box.height
        for r, s, sx, sy, x0, x1, y0, y1 in parallel_runs():
            if x1 < box.x or x0 > right or y1 < box.y or y0 > bottom:
                continue  # far from the box: the cheap test first
            if abs(hx * sy - hy * sx) < PARALLEL_SIN and _run_in_box(r, s, box):
                return False
        return True

    headings: dict[float, tuple[float, float]] = {}

    def heading(t: float) -> tuple[float, float]:
        if t not in headings:
            headings[t] = _heading(points, t)
        return headings[t]

    run_data: list[tuple[Point, Point, float, float, float, float, float, float]] = []

    def parallel_runs() -> list[tuple[Point, Point, float, float, float, float, float, float]]:
        """The other runs with their unit direction and bounds (made once, when needed)."""
        if not run_data and runs:
            for r, s in runs:
                length = math.dist(r, s)
                if length > 0:
                    ux, uy = (s[0] - r[0]) / length, (s[1] - r[1]) / length
                    xs, ys = (r[0], s[0]), (r[1], s[1])
                    run_data.append((r, s, ux, uy, min(xs), max(xs), min(ys), max(ys)))
        return run_data

    def labels(box: Box) -> float:
        return sum(_covered(box, o) for o in taken[blocks:])

    def fallback() -> Place:
        return min(places, key=cover)

    def clear_fallback() -> Place | None:
        place = fallback()
        return place if free(box_at(place), taken[:blocks]) else None

    def bundle_choice() -> Place | None:
        """With `bundles`: a place on the line with no parallel neighbour through it; else, when
        only such places were free (a bundle, not a crowd), one beside the bundle (the outer
        line of a bundle); else the first free place on the line, as without bundles. The far
        places are only tried for a line in a bundle, so a crowded diagram costs no more."""
        near = _first(places, box_at, lambda p, b: free(b, taken) and plain(p, b))
        if near is None or not bundles or unbundled(near, box_at(near)):
            return near
        later = places[places.index(near) + 1 :]  # the places before `near` are not free
        found = _first(
            later, box_at, lambda p, b: unbundled(p, b) and free(b, taken) and plain(p, b)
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
                and free(b, taken[blocks:])
                and nearest_plain(b)
                and plain(p, b)
            ),
        )
        return beside if beside is not None else near

    choices: tuple[Callable[[], Place | None], ...] = (
        bundle_choice,
        lambda: _first(
            far(), box_at, lambda p, b: roomy(b) and free(b, taken[blocks:]) and plain(p, b)
        ),
        lambda: _first(places, box_at, lambda p, b: free(b, taken)),
        clear_fallback,
        lambda: min(
            (p for p in far() if roomy(box_at(p))), key=lambda p: labels(box_at(p)), default=None
        ),
    )
    found = (c() for c in choices)
    return take(box_at(next((c for c in found if c is not None), None) or fallback()))


def _off_line(tries: Sequence[float], w: float, h: float) -> list[tuple[float, float, float]]:
    """The places of a label of width `w` and height `h` off its line (part along the line,
    shift right, shift down), nearest first: above or below the line, then beside it."""
    far = [(t, 0.0, k * h / 2 * sign) for k in range(5, 25) for sign in (-1, 1) for t in tries]
    far += [
        (t, (w / 2 + k * h / 2) * sign, 0.0)
        for k in range(1, 13)
        for sign in (-1, 1)
        for t in tries
    ]
    return sorted(far, key=lambda place: math.hypot(place[1], place[2]))


def _first(
    places: Sequence[Place], box_at: Callable[[Place], Box], ok: Callable[[Place, Box], bool]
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
_PLACED: OrderedDict[tuple[object, ...], tuple[tuple[Point, ...], tuple[Box, ...]]] = OrderedDict()
_PLACED_LOCK = threading.Lock()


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
    (only its halo changes) does not place every label of a big diagram again (LAG-02)."""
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
    if hit is not None:
        taken.extend(hit[1])
        return hit[0]
    first = len(taken)
    places = []
    for n, ((_, pts, where), text) in enumerate(zip(lines, texts, strict=True)):
        others = [line[1] for k, line in enumerate(lines) if k != n]
        wide = text_width(text, SMALL_SIZE)
        places.append(
            _label_place(pts, where, wide, taken, least, blocks, ceiling, others, bundles=square)
        )
    found = (tuple(places), tuple(taken[first:]))
    with _PLACED_LOCK:
        _PLACED[key] = found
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
    inside: list[Box] = []
    for block in diagram.blocks:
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
                        if not any(_overlaps(box, other) for other in inside)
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
