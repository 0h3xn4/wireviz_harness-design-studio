# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The connection overview of a harness as a PDF (roadmap R102, the second exception of CLAUDE.md
rule 1): `export --overview-pdf` and File > Export… with the tick "Connection overview (PDF)"
write `<harness>.overview.pdf` next to the plan.

    write_overview_pdf([view], Path("W201.overview.pdf"))   # one A3 landscape page per harness

A page holds a border and, at its foot, the title frame of the PDF for print of the same
harness in its layout and type (`hds.harness_pdf.draw_frame`, `overview_frame`; visual audit 10
VIS10-21: a reviewer who gets both PDFs sees one document): the logo and company, the title, the
harness, its part number, revision and Sub-Version, the Git revision of the file, the date, the
page and the smallest text. Above it is the overview of `hds.overview` (the boxes with the
connector label and the item number, the joints as circles, the lines grouped by role class with
their count and their signals, labelled beside each box they reach) and, beside each connector,
the picture of its pin face with the pin numbers and the side named on it ("Mating face, pin
side" or "Mating face, socket side": the connector's own mating face, from its WireViz subtype,
`hds.pin_face.insert_of`; "Insert not known" when the subtype names no insert: the sheet says
what it shows, the Workbench and the Check say what to set, VIS4-24).
The role classes have fixed colours on paper (`CLASS_COLOURS`: power red, return black, signal
green, shield grey, unknown indigo and dashed); the label of every line names its class, so
colour is never the only cue. A wired pin is filled in the colour of its class, a pin without a
wire is hollow, and beside each wired pin (or pin with a stated role) a letter names its class
(`class_mark`: P, R, S, SH, ?; A11Y-04). A legend in columns names the classes and the letters.
A connector without face rows says so ("Pin face: rows not given"); nothing guesses rows. The
picture is laid out for the room of the page (`hds.overview.layout(aspect=)`, with the height of
its legend), so it fills the sheet in height and width (VIS4-07); the sheet is A3 or another of
`OVERVIEW_PAPERS` (A0 to A4, `export --overview-pdf --paper`). The labels of the lines are drawn
after all their backgrounds (VIS4-06).

The drawing is painted with the shapes and the painter of the block diagram (`hds.block_outputs`:
`Drawing`, `raster`, `room_picture`) as a picture at 300 dpi, lossless, with the invisible text
layer of its labels, and written with the title frame (text, not a picture) by its PDF writer
(`pdf_document`). The PDF holds no date of its own, so the same harnesses and title
lines always give the same bytes."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING, Any

from hds.block_outputs import (
    DEFAULT_PAPER,
    INK,
    MAX_ENLARGE,
    MUTED,
    PAPER,
    PDF_DPI,
    SEP,
    Drawing,
    Line,
    PdfSheet,
    Rect,
    Shape,
    Text,
    cap_height,
    pdf_document,
    placed_image,
    room_picture,
    text_width,
)
from hds.files import atomic_write_bytes
from hds.git_show import git_revision
from hds.harness_pdf import PageContent, draw_frame
from hds.overview import (
    CLASS_MARKS,
    CLASS_WORDS,
    FACE_HEAD,
    FACE_SIZE,
    ID_SIZE,
    ITEM_R,
    ITEM_SIZE,
    JOINT_HEAD,
    LABEL_SIZE,
    LEGEND_ROOM,
    LINE_SIZE,
    MARGIN,
    NO_ROWS,
    PITCH,
    POWER,
    RETURN,
    SHIELD,
    SIGNAL,
    SUB_SIZE,
    UNKNOWN,
    Layout,
    Overview,
    Place,
    face_title,
    item_note,
    layout,
    overview,
    sub_gap,
)
from hds.print_sheet import (
    SHEETS,
    SUB_VERSION,
    TO_FILL,
    SheetLayout,
    TitleFrame,
    company_logo,
    last_revision,
    mm,
)

if TYPE_CHECKING:
    from hds.adapter import HarnessView

# The colours of the role classes on paper: the bench convention (power red, return and ground
# black, signals green), shield grey, unknown indigo; unknown lines are dashed. The label of each
# line names its class too (colour is never the only cue).
CLASS_COLOURS = {
    POWER: "#C8102E",
    RETURN: "#16181D",
    SIGNAL: "#1B7F3B",
    SHIELD: "#7A808A",
    # indigo, not a second grey: an unknown pin must not pass for a shield (A11Y-04)
    UNKNOWN: "#2B1CA8",
}
NO_WIRE = "#8A8F99"  # the ring of a pin with no wire and no stated role
CLASS_DASHES: dict[str, tuple[float, ...]] = {UNKNOWN: (8.0, 5.0)}
BOX_FILL = "#f6f7f9"
BOX_STROKE = "#4a5263"
LINE_WIDTH = 2.5
LEGEND_SIZE = 12.0
LEGEND_ROW = 22.0
LEGEND_COLUMN = 210.0  # the least width of a column of the legend
LABEL_BACK_PAD = 2.0  # the paper around the label of a line
LEGEND_TEXTS = {
    POWER: "power",
    RETURN: "return / ground / signal ground",
    SIGNAL: "signal (any other stated role)",
    SHIELD: "shield",
    UNKNOWN: "no role stated (dashed)",
}
HOLLOW_TEXT = "pin face: filled = wired, hollow = no wire; colour = role class of the pin's net"
#: the legend line of the class marks on the pins (A11Y-04: colour is not the only cue)
MARK_TEXT = (
    "letter beside a pin = role class of its net: "
    + ", ".join(f"{CLASS_MARKS[k]} {CLASS_WORDS[k]}" for k in (POWER, RETURN, SIGNAL, SHIELD))
    + f", {CLASS_MARKS[UNKNOWN]} wired, no role stated"
)
MARK_SHARE = 0.34  # the size of the letter of a class mark, in pitches
# the least height of a class mark letter on the chosen paper (visual audit 5 VIS5-15, decision
# D5: the audit's recommendation of 2 mm; the overview PDF is not judged by plan.json)
MARK_MIN_MM = 2.0
# the least height of the capitals of the signals under a line on the chosen paper (visual audit
# 7 VIS7-12, decision D3): the same 2 mm as the class marks; the layout grows for them
SUB_MIN_MM = MARK_MIN_MM
# a little more than the least size, so that the larger layout (printed a little smaller) still
# keeps the signals at SUB_MIN_MM after one round
SUB_HEADROOM = 1.04
SUB_ROUNDS = 4
# the least height of the pin numbers of the faces on the chosen paper (VIS7 follow-up, roadmap
# R158, decision D5): the same 2 mm; the faces are drawn larger for them (`Layout.face_scale`)
PIN_MIN_MM = MARK_MIN_MM
# the smallest text of fixed size on the page (the box, line, item, face title and legend texts):
# where the drawing cannot print every text at 2 mm (a wide harness on A4), the signals and the
# faces grow only while the smallest text of the page grows with them (R158)
FIXED_LEAST = min(LABEL_SIZE, ID_SIZE, LINE_SIZE, ITEM_SIZE, FACE_SIZE, LEGEND_SIZE)
# the largest class mark, in pitches: larger, the frame would cover the number of the next pin
MARK_MAX_SHARE = 0.5
# R130 (VIS5 follow-up): the room between the frame of a class mark and the rim of another pin
# (their strokes, 0.6 + 0.5, and a gap one can see), and how far a mark that has no room in the
# pitch may sit beside its pin, with a leader, in pitches
MARK_CLEAR = 1.5
MARK_REACH = 3.0
LEADER_WIDTH = 0.8
MARK_STEP = 0.25  # the step of the sizes tried for the marks of a face
MARK_LEAST = 0.75  # without a paper (no floor in mm): the smallest mark, in parts of its size
OPEN_TEXT = "{n} wire(s) with an open end not drawn: {wires}"
TITLE = "Connection overview"
# the sheets of the overview PDF: those of the harness PDF (`export --pdf --paper`), landscape;
# a large harness prints its overview larger on A1 or A0 (VIS4-07)
OVERVIEW_PAPERS: dict[str, tuple[float, float]] = dict(SHEETS)


def colour_of(klass: str) -> str:
    """The colour of a role class on paper."""
    return CLASS_COLOURS.get(klass, CLASS_COLOURS[UNKNOWN])


# the title frame that the room of a page is worked out for when no harness is given (the tests,
# `page_aspect`): the cells of `overview_frame` with values of a usual length, and a company
SAMPLE_FRAME = TitleFrame(
    title=TITLE,
    cells=(
        ("Harness", "W000"),
        ("Part number", "W000"),
        ("Revision", "A, 2026-01-01"),
        ("Git revision", "0123456789"),
        ("Date", "2026-01-01"),
    ),
    company="EXAMPLE",
)


def sheet_layout(paper: str = DEFAULT_PAPER, frame: TitleFrame | None = None) -> SheetLayout:
    """The places on a page of `paper` (landscape): the border and the title frame of the
    harness sheet at its foot, in its narrow form (`SheetLayout`, VIS10-21), and the room of the
    drawing above it."""
    if paper not in OVERVIEW_PAPERS:
        raise ValueError(f"{paper}: the paper is one of {', '.join(OVERVIEW_PAPERS)}.")
    return SheetLayout(paper, frame or SAMPLE_FRAME, narrow=True)


def room_pixels(paper: str = DEFAULT_PAPER, frame: TitleFrame | None = None) -> tuple[int, int]:
    """The width and height of the room of the drawing on a page, in pixels at PDF_DPI."""
    room = sheet_layout(paper, frame).room
    return round(mm(room.w) / 25.4 * PDF_DPI), round(mm(room.h) / 25.4 * PDF_DPI)


def page_aspect(paper: str = DEFAULT_PAPER, frame: TitleFrame | None = None) -> float:
    """The width over the height of the room for the drawing on a page of `paper` (above the
    disclaimer line and the title frame)."""
    w, h = room_pixels(paper, frame)
    return w / h


def _box(p: Place) -> list[Shape]:
    n = p.node
    key = f"node:{n.id}"
    if n.joint:
        r = (p.height - JOINT_HEAD) / 2
        cy = p.y + JOINT_HEAD + r
        cx = p.x + p.width / 2
        return [
            Rect(cx - r, cy - r, 2 * r, 2 * r, PAPER, INK, 2.0, r, key),
            Text(cx, p.y + 7.0, n.id, LABEL_SIZE, INK, True, "middle", None, key),
        ]
    out: list[Shape] = [Rect(p.x, p.y, p.width, p.height, BOX_FILL, BOX_STROKE, 1.5, 4.0, key)]
    out.append(Text(p.x + 10.0, p.y + 14.0, n.label, LABEL_SIZE, INK, False, "start", None, key))
    out.append(Text(p.x + 10.0, p.y + 33.0, n.id, ID_SIZE, INK, True, "start", None, key))
    if n.item is not None:
        cx, cy = p.x + p.width - 10.0 - ITEM_R, p.y + 33.0
        out.append(Rect(cx - ITEM_R, cy - ITEM_R, 2 * ITEM_R, 2 * ITEM_R, PAPER, INK, 1.2, ITEM_R))
        out.append(Text(cx, cy, str(n.item), ITEM_SIZE, INK, True, "middle"))
    return out


def _scaled(shapes: list[Shape], ox: float, oy: float, k: float) -> list[Shape]:
    """`shapes` drawn `k` times larger about (ox, oy): places, sizes and corners grow; the
    strokes keep their width, as every other line of the page (R158)."""
    if k == 1.0:
        return shapes

    def at(x: float, y: float) -> tuple[float, float]:
        return ox + (x - ox) * k, oy + (y - oy) * k

    out: list[Shape] = []
    for s in shapes:
        if isinstance(s, Line):
            out.append(replace(s, points=tuple(at(x, y) for x, y in s.points)))
        elif isinstance(s, Rect):
            x, y = at(s.x, s.y)
            out.append(replace(s, x=x, y=y, width=s.width * k, height=s.height * k,
                               radius=s.radius * k))  # fmt: skip
        elif isinstance(s, Text):
            x, y = at(s.x, s.y)
            out.append(replace(s, x=x, y=y, size=s.size * k))
        else:  # a face draws no icon
            out.append(s)
    return out


def _face(
    ov: Overview,
    p: Place,
    mark: float,
    floor: float = 0.0,
    room: float = 0.0,
    k: float = 1.0,
) -> list[Shape]:
    """The pin face of `p`, drawn `k` times larger than on screen (`Layout.face_scale`); `mark`,
    `floor` and `room` are sizes of the face before it is scaled."""
    if p.face_box is None:
        return []
    fx, fy, fw, _fh = p.face_box
    if p.no_rows:
        return _scaled([Text(fx, fy + 8.0, NO_ROWS, FACE_SIZE, MUTED)], fx, fy, k)
    fw /= k
    face = p.face
    assert face is not None
    side, what = face_title(p.node)
    out: list[Shape] = [
        Text(fx, fy + 7.0, side, FACE_SIZE, INK, True),
        Text(fx, fy + 20.0, what, FACE_SIZE, MUTED),
    ]
    # the two title lines: no mark over them
    titles = [(fx, y - FACE_SIZE * 0.6, text_width(t, FACE_SIZE) * 1.08, FACE_SIZE * 1.2)
              for y, t in ((fy + 7.0, side), (fy + 20.0, what))]  # fmt: skip
    left = fx + (fw - (face.width + 1) * PITCH) / 2 + PITCH / 2
    top = fy + FACE_HEAD + room + PITCH / 2
    classes = ov.pin_classes.get(p.node.id, {})
    pins: list[_Pin] = []
    for pin in face.places:
        cx, cy = left + pin.x * PITCH, top + pin.y * PITCH
        wired = (p.node.id, pin.pin) in ov.wired
        klass = classes.get(pin.pin, UNKNOWN)
        colour = colour_of(klass)
        fill = colour if wired else PAPER
        # a pin with no wire and no role: a grey ring (the colour of `unknown` is for nets)
        stroke = NO_WIRE if not wired and klass == UNKNOWN else colour
        box = (cx - PIN_R, cy - PIN_R, 2 * PIN_R, 2 * PIN_R)
        out.append(Rect(*box, fill, stroke, 1.2, PIN_R))
        ink = PAPER if wired else INK
        size = PIN_TEXT * (0.8 if len(pin.pin) > 2 else 1.0)
        out.append(Text(cx, cy, pin.pin, size, ink, False, "middle"))
        # a hollow pin with no role: no wire, nothing to mark
        marked = wired or klass != UNKNOWN
        number = (text_width(pin.pin, size) / 2 + 0.5, cap_height(size) / 2 + 0.8)
        pins.append(_Pin(cx, cy, number, klass if marked else None))
    marks: list[Shape] = []
    for spot in place_marks(pins, mark, floor, titles):
        if spot.leader is not None:
            marks.append(Line(spot.leader, colour_of(spot.klass), LEADER_WIDTH))
        marks += class_mark(spot.cx, spot.cy, spot.klass, spot.size)
    return _scaled(out + marks, fx, fy, k)  # the marks over the pins of the next row


# ---- the places of the class marks (R130) ----------------------------------------------------
PIN_R = PITCH * 0.42  # the radius of a pin of a face
PIN_TEXT = PITCH * 0.42  # the size of its number


@dataclass(frozen=True)
class _Pin:
    cx: float
    cy: float
    number: tuple[float, float]  # half the width and half the height of its number
    klass: str | None  # the class of its mark; None: no mark


@dataclass(frozen=True)
class MarkSpot:
    """Where the class mark of a pin is drawn: its centre, the size of its letter, and the
    leader from the rim of the pin when the mark sits beside the face (None: at the pin)."""

    cx: float
    cy: float
    size: float
    klass: str
    leader: tuple[tuple[float, float], tuple[float, float]] | None = None


def mark_frame(cx: float, cy: float, klass: str, size: float) -> tuple[float, float, float, float]:
    """The frame of a class mark centred at (cx, cy): left, top, width, height."""
    h = size * 1.15
    w = max(h, text_width(CLASS_MARKS[klass], size) + size * 0.45)
    return (cx - w / 2, cy - h / 2, w, h)


def _rect_gap(px: float, py: float, r: tuple[float, float, float, float]) -> float:
    """The distance from the point to the rectangle (0 inside)."""
    x, y, w, h = r
    return math.hypot(px - min(max(px, x), x + w), py - min(max(py, y), y + h))


def _rects_meet(a: tuple[float, float, float, float], b: tuple[float, float, float, float],
                gap: float = 0.0) -> bool:  # fmt: skip
    return (a[0] < b[0] + b[2] + gap and b[0] < a[0] + a[2] + gap
            and a[1] < b[1] + b[3] + gap and b[1] < a[1] + a[3] + gap)  # fmt: skip


def _segment_gap(px: float, py: float, a: tuple[float, float], b: tuple[float, float]) -> float:
    """The distance from the point to the segment a-b."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = dx * dx + dy * dy
    t = 0.0 if not length else max(0.0, min(1.0, ((px - a[0]) * dx + (py - a[1]) * dy) / length))
    return math.hypot(px - a[0] - t * dx, py - a[1] - t * dy)


def _segment_meets(a: tuple[float, float], b: tuple[float, float],
                   r: tuple[float, float, float, float], gap: float) -> bool:  # fmt: skip
    steps = max(2, int(math.hypot(b[0] - a[0], b[1] - a[1])))
    return any(
        _rect_gap(a[0] + (b[0] - a[0]) * k / steps, a[1] + (b[1] - a[1]) * k / steps, r) < gap
        for k in range(steps + 1)
    )


def place_marks(
    pins: Sequence[_Pin],
    size: float,
    floor: float = 0.0,
    blocked: Sequence[tuple[float, float, float, float]] = (),
) -> list[MarkSpot]:
    """The places of the class marks of a face (R130: since the marks are at least MARK_MIN_MM
    high, a mark at the lower right of its pin touched the rim of the next pin on a dense A4
    face, and was read as the mark of that pin). A mark sits at its pin, in one of the four
    corners of the pitch (lower right first), clear of every other pin, its number and the other
    marks. All marks of a face have one size: `size`, or the largest below it at which every
    mark has room (never below the floor, and at a pin never above MARK_MAX_SHARE of a pitch).
    Where not every mark has room even at the floor, a mark with no room at its pin sits beside
    the face, outwards from its pin, with a leader in the colour of its class. `blocked`: the
    boxes (left, top, width, height) that no mark covers (the title lines of the face)."""
    cap = PITCH * MARK_MAX_SHARE
    centre = (
        (sum(p.cx for p in pins) / len(pins), sum(p.cy for p in pins) / len(pins)) if pins
        else (0.0, 0.0)
    )  # fmt: skip

    def attempt(size: float, beside: bool) -> list[MarkSpot] | None:
        frames: list[tuple[float, float, float, float]] = list(blocked)
        leaders: list[tuple[tuple[float, float], tuple[float, float]]] = []

        def free(own: _Pin, frame: tuple[float, float, float, float], near: bool) -> bool:
            if any(q is not own and _rect_gap(q.cx, q.cy, frame) < PIN_R + MARK_CLEAR
                   for q in pins):  # fmt: skip
                return False
            nw, nh = own.number
            if _rects_meet(frame, (own.cx - nw, own.cy - nh, 2 * nw, 2 * nh)):
                return False
            if not near and _rect_gap(own.cx, own.cy, frame) < PIN_R + MARK_CLEAR:
                return False
            if any(_rects_meet(frame, f, 1.0) for f in frames):
                return False
            return not any(_segment_meets(*seg, frame, 1.0) for seg in leaders)

        out: list[MarkSpot] = []
        for pin in pins:
            if pin.klass is None:
                continue
            spot = _at_pin(pin, pin.klass, size, free) if size <= cap else None
            if spot is None:
                if not beside:
                    return None
                spot = _beside(pin, pin.klass, size, centre, pins, free, frames)
            frames.append(mark_frame(spot.cx, spot.cy, pin.klass, spot.size))
            if spot.leader is not None:
                leaders.append(spot.leader)
            out.append(spot)
        return out

    # one size for the whole face: the largest from `size` down to the floor, in steps of
    # MARK_STEP, at which every mark has room at its pin
    lowest = floor if floor > 0 else size * MARK_LEAST  # without a paper: no floor in mm
    tries = [size - k * MARK_STEP for k in range(int((size - lowest) / MARK_STEP) + 1)]
    for s in dict.fromkeys([*tries, lowest]):
        if 0 < s <= cap and lowest <= s and (got := attempt(s, False)) is not None:
            return got
    beside = attempt(lowest, True)  # the rest beside the face, at the least size
    assert beside is not None
    return beside


def _at_pin(pin: _Pin, klass: str, size: float, free: Any) -> MarkSpot | None:
    """The mark in a corner of the pitch of `pin`, touching its rim, or None."""
    for sx, sy in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
        for step in range(0, 13):  # from inside the rim outwards, half a unit each
            d = 0.28 * PITCH + step * 0.5
            cx, cy = pin.cx + sx * d, pin.cy + sy * d
            frame = mark_frame(cx, cy, klass, size)
            if _rect_gap(pin.cx, pin.cy, frame) > PIN_R + MARK_CLEAR:
                break  # no longer at its pin
            if free(pin, frame, True):
                return MarkSpot(cx, cy, size, klass)
    return None


def _beside(pin: _Pin, klass: str, size: float, centre: tuple[float, float],
            pins: Sequence[_Pin], free: Any,
            frames: list[tuple[float, float, float, float]]) -> MarkSpot:  # fmt: skip
    """The mark beside the face, outwards from `pin`, with a leader from its rim."""
    out_angle = math.atan2(pin.cy - centre[1], pin.cx - centre[0])
    if math.isclose(pin.cx, centre[0]) and math.isclose(pin.cy, centre[1]):
        out_angle = math.pi / 4

    def off(a: float) -> float:
        return abs(math.remainder(a - out_angle, 2 * math.pi))

    angles = sorted((k * math.pi / 8 for k in range(16)), key=off)
    outwards = [a for a in angles if off(a) <= math.pi / 2 + 1e-9]
    reach = MARK_REACH * PITCH
    # outwards first (the shortest leader there), then any way (the shortest leader)
    for group in (outwards, angles):
        for step in range(int(reach)):
            d = PIN_R + MARK_CLEAR + size * 0.6 + step
            for a in group:
                ux, uy = math.cos(a), math.sin(a)
                cx, cy = pin.cx + ux * d, pin.cy + uy * d
                frame = mark_frame(cx, cy, klass, size)
                if not free(pin, frame, False):
                    continue
                start = (pin.cx + ux * PIN_R, pin.cy + uy * PIN_R)
                end = (min(max(start[0], frame[0]), frame[0] + frame[2]),
                       min(max(start[1], frame[1]), frame[1] + frame[3]))  # fmt: skip
                if any(
                    _segment_gap(q.cx, q.cy, start, end) < PIN_R + LEADER_WIDTH
                    for q in pins if q is not pin
                ) or any(_segment_meets(start, end, f, 0.5) for f in frames):  # fmt: skip
                    continue
                return MarkSpot(cx, cy, size, klass, (start, end))
    # no room within reach (not on any face of the examples): straight out at the reach
    ux, uy = math.cos(out_angle), math.sin(out_angle)
    cx, cy = pin.cx + ux * reach, pin.cy + uy * reach
    return MarkSpot(cx, cy, size, klass, ((pin.cx + ux * PIN_R, pin.cy + uy * PIN_R), (cx, cy)))


def class_mark(cx: float, cy: float, klass: str, size: float = PITCH * MARK_SHARE) -> list[Shape]:
    """The class mark of a pin (A11Y-04): its letter (`CLASS_MARKS`: P, R, S, SH, ?) on paper in
    a small frame of the class colour, centred at (cx, cy), at the lower right of the pin.
    `size`: the size of the letter (`mark_size` on a page)."""
    x, y, w, h = mark_frame(cx, cy, klass, size)
    return [
        Rect(x, y, w, h, PAPER, colour_of(klass), 1.0, h * 0.25),
        Text(cx, cy, CLASS_MARKS[klass], size, INK, True, "middle"),
    ]


def mark_size(scale: float) -> float:
    """The size of the class mark letters on a page printed at `scale` pixels per canvas unit
    (PDF_DPI): as drawn on screen (MARK_SHARE of a pitch), larger where their capitals would
    print lower than MARK_MIN_MM, up to MARK_MAX_SHARE of a pitch (visual audit 5 VIS5-15)."""
    return min(max(PITCH * MARK_SHARE, mark_floor(scale)), PITCH * MARK_MAX_SHARE)


def mark_floor(scale: float) -> float:
    """The size of a class mark letter whose capitals print MARK_MIN_MM high at `scale` (R130:
    a mark is never drawn smaller; one with no room at its pin goes beside the face)."""
    return MARK_MIN_MM / 25.4 * PDF_DPI / (scale * cap_height(1.0))


def pin_size(ov: Overview) -> float:
    """The size of the smallest pin number of the faces of `ov`, before a face is scaled."""
    long = any(len(pin) > 2 for n in ov.nodes if not n.joint for pin in n.pins)
    return PIN_TEXT * (0.8 if long else 1.0)


def pin_floor(scale: float) -> float:
    """The size of a pin number whose digits print PIN_MIN_MM high at `scale` (VIS7 follow-up:
    on A4 the pin numbers of W101 and W104 printed about 1.8 mm)."""
    return PIN_MIN_MM / 25.4 * PDF_DPI / (scale * cap_height(1.0))


def sub_floor(scale: float) -> float:
    """The size of the signals under a line whose capitals print SUB_MIN_MM high at `scale`
    (VIS7-12: on A4 they printed about 1.5 mm)."""
    return SUB_MIN_MM / 25.4 * PDF_DPI / (scale * cap_height(1.0))


def _legend(ov: Overview, top: float, width: float) -> tuple[list[Shape], float]:
    """The legend under the overview: one sample line per role class that the picture shows, in
    columns across `width`, then the notes."""
    out: list[Shape] = []
    items = [(k, LEGEND_TEXTS[k]) for k in ov.classes()]
    column = max([LEGEND_COLUMN, *(40.0 + text_width(t, LEGEND_SIZE) + 24.0 for _, t in items)])
    per_row = max(1, int((width - 2 * MARGIN) // column))
    y = top + LEGEND_ROW / 2
    for n, (klass, name) in enumerate(items):
        x = MARGIN + (n % per_row) * column
        y = top + LEGEND_ROW / 2 + (n // per_row) * LEGEND_ROW
        out.append(
            Line(
                ((x, y), (x + 30.0, y)),
                colour_of(klass),
                LINE_WIDTH + 1.5,
                CLASS_DASHES.get(klass, ()),
            )
        )
        out.append(Text(x + 38.0, y, name, LEGEND_SIZE, INK))
    notes = [HOLLOW_TEXT, MARK_TEXT]
    numbers = item_note(ov)  # what the number in the circle counts (VIS6-04)
    if numbers is not None:
        notes.append(numbers)
    if ov.open_wires:
        notes.append(OPEN_TEXT.format(n=len(ov.open_wires), wires=", ".join(ov.open_wires)))
    for note in notes:
        for line in _wrap(note, width - 2 * MARGIN):  # never wider than the picture (VIS6-04)
            y += LEGEND_ROW
            out.append(Text(MARGIN, y, line, LEGEND_SIZE, MUTED))
    return out, y + LEGEND_ROW / 2


def _wrap(text: str, width: float) -> list[str]:
    """`text` in lines of the legend no wider than `width`, broken between words (a word wider
    than `width` stands on a line of its own)."""
    lines: list[str] = []
    line = ""
    for word in text.split(" "):
        candidate = f"{line} {word}" if line else word
        if line and text_width(candidate, LEGEND_SIZE) > width:
            lines.append(line)
            line = word
        else:
            line = candidate
    lines.append(line)
    return lines


def label_back(
    x: float,
    y: float,
    text: str,
    sub: str,
    key: str | None = None,
    sub_size: float = SUB_SIZE,
) -> Rect:
    """The paper behind the label of a line and its signals under it (one box for both; the
    signals at `sub_size`)."""
    w = max(text_width(text, LINE_SIZE), text_width(sub, sub_size)) + 6.0
    top = y - LINE_SIZE * 0.75 - LABEL_BACK_PAD
    bottom = y + sub_gap(sub_size) + sub_size * 0.75 + LABEL_BACK_PAD
    return Rect(x - 3.0, top, w, bottom - top, PAPER, PAPER, 0.0, 0.0, key)


def legend_height(ov: Overview, width: float) -> float:
    """The height of the legend of `ov` under a picture `width` wide."""
    _, bottom = _legend(ov, 0.0, width)
    return bottom + MARGIN


def page_layout(
    ov: Overview,
    aspect: float | None = None,
    marks: bool = False,
    sub: float = SUB_SIZE,
    face: float = 1.0,
) -> Layout:
    """The layout of `ov` with its pin faces. `aspect`: the shape of the page that the layout
    fills (`page_aspect`), with the room of the legend as it is drawn (VIS4-07). `marks`: room
    above and under the pins of each face for the class marks beside it (R130). `sub`: the size
    of the signals under each line (VIS7-12). `face`: how much larger each face is drawn (R158)."""
    lay = layout(ov, faces=True, aspect=aspect, marks=marks, sub=sub, face=face)
    room = legend_height(ov, lay.width)
    if aspect and abs(room - LEGEND_ROOM) > 1.0:
        lay = layout(ov, faces=True, aspect=aspect, room=room, marks=marks, sub=sub, face=face)
    return lay


def overview_drawing(
    ov: Overview,
    lay: Layout | None = None,
    aspect: float | None = None,
    mark: float = PITCH * MARK_SHARE,
    floor: float = 0.0,
) -> Drawing:
    """The shapes of the overview with the pin faces and the legend (the page of the PDF).
    `aspect`: see `page_layout`; `mark`: the size of the class mark letters (`mark_size`);
    `floor`: the least size of a letter (`mark_floor`; `place_marks`); both in the units of a
    face before it is scaled (`Layout.face_scale`)."""
    if lay is None:
        lay = page_layout(ov, aspect)
    shapes: list[Shape] = []
    for k, r in enumerate(lay.routes):
        klass = r.group.klass
        shapes.append(
            Line(r.points, colour_of(klass), LINE_WIDTH, CLASS_DASHES.get(klass, ()), f"group:{k}")
        )
    for p in lay.places:
        shapes += _box(p)
        shapes += _face(ov, p, mark, floor, lay.mark_room, lay.face_scale)
    # the labels: every background first, then every text, so that the background of the
    # signals under a label never covers the tails of its letters (VIS4-06: "1 x oower")
    texts: list[Shape] = []
    for k, r in enumerate(lay.routes):
        for x, y in r.labels:
            key = f"group:{k}"
            shapes.append(label_back(x, y, r.group.text, r.group.sub, key, lay.sub_size))
            texts.append(Text(x, y, r.group.text, LINE_SIZE, INK, True, "start", None, key))
            texts.append(
                Text(
                    x, y + lay.sub_gap, r.group.sub, lay.sub_size, MUTED, False, "start", None, key
                )
            )
    shapes += texts
    legend, bottom = _legend(ov, lay.height, lay.width)
    shapes += legend
    width = max(
        lay.width,
        *(s.x + text_width(s.text, s.size) + MARGIN for s in legend if isinstance(s, Text)),
    )
    return Drawing(width, bottom + MARGIN, tuple(shapes))


def page_drawing(
    ov: Overview, paper: str = DEFAULT_PAPER, frame: TitleFrame | None = None
) -> tuple[Drawing, float]:
    """The drawing of `ov` for a page of `paper` above the title frame `frame` (`SAMPLE_FRAME`
    unless given; the room of the drawing depends on its rows), and the pixels per canvas unit
    it prints at: laid out for the page, its class marks sized for that scale
    (`mark_size`; the marks do not change the size of the drawing). The signals under the lines
    are never printed smaller than SUB_MIN_MM: where SUB_SIZE would be, the page is laid out
    again with larger signals (VIS7-12, decision D3). Nor the pin numbers of the faces smaller
    than PIN_MIN_MM: the faces are drawn larger (R158, decision D5)."""
    room_w, room_h = room_pixels(paper, frame)
    aspect = room_w / room_h
    least = pin_size(ov)
    for marks in (False, True):
        sub, face = SUB_SIZE, 1.0
        best: tuple[bool, float, Layout, float] | None = None
        for _ in range(SUB_ROUNDS):
            lay = page_layout(ov, aspect, marks, sub, face)
            drawn = overview_drawing(ov, lay)
            scale = min(room_w / drawn.width, room_h / drawn.height, MAX_ENLARGE * PDF_DPI / 96)
            grow_sub = sub_floor(scale) > sub
            grow_face = pin_floor(scale) > least * face
            # a round that keeps both floors wins over one that does not, then the smallest
            # text as printed (larger is better): the fixed texts can make a round that misses
            # a floor print its smallest text larger (VIS10-21, W101 on A4 above a title frame)
            printed = min(FIXED_LEAST, sub, least * face) * scale
            kept = not (grow_sub or grow_face)
            if best is None or (kept, printed) >= best[:2]:
                best = (kept, printed, lay, scale)
            if kept:
                break
            if grow_sub:
                sub = sub_floor(scale) * SUB_HEADROOM
            if grow_face:
                face = pin_floor(scale) / least * SUB_HEADROOM
        assert best is not None
        _kept, _printed, lay, scale = best
        face = lay.face_scale
        inner = scale * face  # the pixels per unit of a face before it is scaled
        d = overview_drawing(ov, lay, mark=mark_size(inner), floor=mark_floor(inner))
        # a class mark with no room at its pin sits beside the face (R130): then the faces get
        # room above and under their pins, and the page is laid out once more
        if not any(_is_leader(s) for s in d.shapes):
            break
    return d, scale


def _is_leader(s: Shape) -> bool:
    return isinstance(s, Line) and len(s.points) == 2 and s.width == LEADER_WIDTH and not s.key


def overview_frame(
    view: HarnessView,
    today: date | None = None,
    revision: str | None | bool = True,
    logos: dict[tuple[Path, str], Any] | None = None,
) -> TitleFrame:
    """The title frame of the page of `view`, in the layout and type of the title frame of the
    PDF for print of the same harness (VIS10-21: a reviewer who gets both sees one document):
    "Connection overview" and the title (WireViz `metadata.title`), the harness, its part number,
    its last revision with its date, the latest Sub-Version of the change register (only when the
    register has a row), the Git revision of its file ("not in Git" without one) and the date,
    and the logo and company of `metadata.company`. A missing value reads `to fill in` (rule 5).
    `revision`: True reads it from Git; a text or None gives it. `logos`: the logos read so far,
    by folder and company, so that a PDF of many harnesses holds the logo once."""
    from hds.adapter import company_text

    metadata = view.yaml_data.get("metadata")
    metadata = metadata if isinstance(metadata, dict) else {}
    if revision is True:
        revision = git_revision(view.path) if view.path is not None else None
    pn = metadata.get("pn")
    cells: list[tuple[str, str]] = [
        ("Harness", view.name),
        ("Part number", str(pn) if pn not in (None, "") and str(pn).strip() else TO_FILL),
        ("Revision", last_revision(metadata) or TO_FILL),
    ]
    change = view.meta.latest_change
    if change is not None:
        cells.append((SUB_VERSION, change.line))
    cells.append(("Git revision", revision or "not in Git"))
    cells.append(("Date", (today or date.today()).isoformat()))
    title = metadata.get("title")
    title_text = str(title) if title not in (None, "") and str(title).strip() else TO_FILL
    company = metadata.get("company")
    folder = view.path.parent if view.path is not None else Path.cwd()
    key = (folder, str(company))
    if logos is not None and key in logos:
        logo = logos[key]
    else:
        logo, _warnings = company_logo(folder, company)  # the PDF for print names them
        if logos is not None:
            logos[key] = logo
    return TitleFrame(
        title=f"{TITLE}{SEP}{title_text}",
        cells=tuple(cells),
        company=company_text(company),
        logo=logo,
        name=view.name,
    )


def overview_sheet(
    view: HarnessView, frame: TitleFrame, paper: str, number: int, count: int
) -> tuple[PdfSheet, float]:
    """Page `number` of `count` of the PDF: the overview of `view` above the disclaimer line and
    the title frame `frame` in a border (the title frame of the PDF for print, VIS10-21), and
    the smallest text of the drawing in mm."""
    layout = sheet_layout(paper, frame)
    d, _scale = page_drawing(overview(view), paper, frame)
    picture, _scale, text_mm = room_picture(d, *room_pixels(paper, frame))
    page = PageContent()
    draw_frame(layout, page, number, count, text_mm, logo=1, print_text=print_line(text_mm))
    content = placed_image(picture, layout.room.x, layout.room.y) + b"\n" + page.content()
    images = (picture,) if frame.logo is None else (picture, frame.logo)
    return PdfSheet(layout.width, layout.height, content, images), text_mm


def print_line(text_mm: float) -> str:
    """The print cell of the title frame: the page prints at 100 %, with its smallest text."""
    return f"Print at 100 % (actual size) · smallest text {text_mm:.1f} mm"


@dataclass(frozen=True)
class OverviewPdf:
    """A written overview PDF: where, its pages (one per harness), the sheet, and how high its
    smallest text is printed (in mm)."""

    path: Path
    pages: int
    paper: str
    text_mm: float


def overview_pages(
    views: Sequence[HarnessView],
    paper: str = DEFAULT_PAPER,
    today: date | None = None,
    revision: str | None | bool = True,
) -> tuple[bytes, float, str]:
    """The PDF bytes (one page per harness), the smallest text in mm and the title. `paper`:
    a sheet of `OVERVIEW_PAPERS` (A3 unless given)."""
    if paper not in OVERVIEW_PAPERS:
        raise ValueError(f"{paper}: the paper is one of {', '.join(OVERVIEW_PAPERS)}.")
    if not views:
        raise ValueError("give at least one harness")
    sheets = []
    smallest = float("inf")
    logos: dict[tuple[Path, str], Any] = {}
    for n, v in enumerate(views, 1):
        frame = overview_frame(v, today, revision, logos)
        sheet, text_mm = overview_sheet(v, frame, paper, n, len(views))
        sheets.append(sheet)
        smallest = min(smallest, text_mm)
    title = f"{TITLE}{SEP}{', '.join(v.name for v in views)}"
    return pdf_document(sheets, title), smallest, title


def write_overview_pdf(
    views: Sequence[HarnessView],
    path: str | Path,
    paper: str = DEFAULT_PAPER,
    today: date | None = None,
    revision: str | None | bool = True,
) -> OverviewPdf:
    """Write the overview of each harness of `views` as one page of the PDF `path`."""
    path = Path(path)
    data, text_mm, _ = overview_pages(views, paper, today, revision)
    atomic_write_bytes(path, data, backup=False)
    return OverviewPdf(path, len(views), paper, text_mm)


__all__ = [
    "CLASS_COLOURS",
    "CLASS_DASHES",
    "LEGEND_TEXTS",
    "MARK_TEXT",
    "OVERVIEW_PAPERS",
    "OverviewPdf",
    "MARK_MIN_MM",
    "SUB_MIN_MM",
    "PIN_MIN_MM",
    "pin_floor",
    "pin_size",
    "MarkSpot",
    "class_mark",
    "sub_floor",
    "colour_of",
    "label_back",
    "legend_height",
    "mark_floor",
    "mark_frame",
    "mark_size",
    "place_marks",
    "page_aspect",
    "print_line",
    "room_pixels",
    "SAMPLE_FRAME",
    "sheet_layout",
    "overview_drawing",
    "page_drawing",
    "page_layout",
    "overview_frame",
    "overview_sheet",
    "overview_pages",
    "write_overview_pdf",
]
