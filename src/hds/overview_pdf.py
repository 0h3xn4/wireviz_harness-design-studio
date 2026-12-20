# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The connection overview of a harness as a PDF (roadmap R102, the second exception of CLAUDE.md
rule 1): `export --overview-pdf` and File > Export… with the tick "Connection overview (PDF)"
write `<harness>.overview.pdf` next to the plan.

    write_overview_pdf([view], Path("W201.overview.pdf"))   # one A3 landscape page per harness

A page holds the title line (the harness, its revision, the Git revision of the file and the
date, as the PDF of the block diagram), the overview of `hds.overview` (the boxes with the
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

The page is drawn with the shapes and the painter of the block diagram (`hds.block_outputs`:
`Drawing`, `raster`) and written by its PDF writer (`drawing_page`, `pdf_document`): a picture
in a PDF at 300 dpi, lossless. The PDF holds no date of its own, so the same harnesses and title
lines always give the same bytes."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING

from hds.block_outputs import (
    DEFAULT_PAPER,
    HEADING_GAP,
    HEADING_MM,
    INK,
    MUTED,
    PAGE_MARGIN,
    PAPER,
    PDF_DPI,
    SEP,
    Drawing,
    Line,
    Rect,
    Shape,
    Text,
    cap_height,
    drawing_page,
    fit_scale,
    image_sheet,
    pdf_document,
    text_width,
)
from hds.files import atomic_write_bytes
from hds.git_show import git_revision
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
    SUB_GAP,
    SUB_SIZE,
    UNKNOWN,
    Layout,
    Overview,
    Place,
    face_title,
    layout,
    overview,
)
from hds.print_sheet import SHEETS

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
# the largest class mark, in pitches: larger, the frame would cover the number of the next pin
MARK_MAX_SHARE = 0.5
OPEN_TEXT = "{n} wire(s) with an open end not drawn: {wires}"
TITLE = "Connection overview"
# the sheets of the overview PDF: those of the harness PDF (`export --pdf --paper`), landscape;
# a large harness prints its overview larger on A1 or A0 (VIS4-07)
OVERVIEW_PAPERS: dict[str, tuple[float, float]] = dict(SHEETS)


def colour_of(klass: str) -> str:
    """The colour of a role class on paper."""
    return CLASS_COLOURS.get(klass, CLASS_COLOURS[UNKNOWN])


def page_aspect(paper: str = DEFAULT_PAPER) -> float:
    """The width over the height of the room for the drawing on a page of `paper` (under the
    title line)."""
    w, h = OVERVIEW_PAPERS[paper]
    return (w - 2 * PAGE_MARGIN) / (h - 2 * PAGE_MARGIN - HEADING_MM * 1.3 - HEADING_GAP)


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


def _face(ov: Overview, p: Place, mark: float) -> list[Shape]:
    if p.face_box is None:
        return []
    fx, fy, fw, _fh = p.face_box
    if p.no_rows:
        return [Text(fx, fy + 8.0, NO_ROWS, FACE_SIZE, MUTED)]
    face = p.face
    assert face is not None
    side, what = face_title(p.node)
    out: list[Shape] = [
        Text(fx, fy + 7.0, side, FACE_SIZE, INK, True),
        Text(fx, fy + 20.0, what, FACE_SIZE, MUTED),
    ]
    left = fx + (fw - (face.width + 1) * PITCH) / 2 + PITCH / 2
    top = fy + FACE_HEAD + PITCH / 2
    radius = PITCH * 0.42
    classes = ov.pin_classes.get(p.node.id, {})
    size = PITCH * 0.42
    marks: list[Shape] = []
    for pin in face.places:
        cx, cy = left + pin.x * PITCH, top + pin.y * PITCH
        wired = (p.node.id, pin.pin) in ov.wired
        klass = classes.get(pin.pin, UNKNOWN)
        colour = colour_of(klass)
        fill = colour if wired else PAPER
        # a pin with no wire and no role: a grey ring (the colour of `unknown` is for nets)
        stroke = NO_WIRE if not wired and klass == UNKNOWN else colour
        box = (cx - radius, cy - radius, 2 * radius, 2 * radius)
        out.append(Rect(*box, fill, stroke, 1.2, radius))
        ink = PAPER if wired else INK
        out.append(
            Text(cx, cy, pin.pin, size * (0.8 if len(pin.pin) > 2 else 1.0), ink, False, "middle")
        )
        if wired or klass != UNKNOWN:  # a hollow pin with no role: no wire, nothing to mark
            marks += class_mark(cx + 0.36 * PITCH, cy + 0.36 * PITCH, klass, mark)
    return out + marks  # the marks over the pins of the next row


def class_mark(cx: float, cy: float, klass: str, size: float = PITCH * MARK_SHARE) -> list[Shape]:
    """The class mark of a pin (A11Y-04): its letter (`CLASS_MARKS`: P, R, S, SH, ?) on paper in
    a small frame of the class colour, centred at (cx, cy), at the lower right of the pin.
    `size`: the size of the letter (`mark_size` on a page)."""
    letter = CLASS_MARKS[klass]
    h = size * 1.15
    w = max(h, text_width(letter, size) + size * 0.45)
    return [
        Rect(cx - w / 2, cy - h / 2, w, h, PAPER, colour_of(klass), 1.0, h * 0.25),
        Text(cx, cy, letter, size, INK, True, "middle"),
    ]


def mark_size(scale: float) -> float:
    """The size of the class mark letters on a page printed at `scale` pixels per canvas unit
    (PDF_DPI): as drawn on screen (MARK_SHARE of a pitch), larger where their capitals would
    print lower than MARK_MIN_MM, up to MARK_MAX_SHARE of a pitch (visual audit 5 VIS5-15)."""
    need = MARK_MIN_MM / 25.4 * PDF_DPI / (scale * cap_height(1.0))
    return min(max(PITCH * MARK_SHARE, need), PITCH * MARK_MAX_SHARE)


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
    if ov.open_wires:
        notes.append(OPEN_TEXT.format(n=len(ov.open_wires), wires=", ".join(ov.open_wires)))
    for note in notes:
        y += LEGEND_ROW
        out.append(Text(MARGIN, y, note, LEGEND_SIZE, MUTED))
    return out, y + LEGEND_ROW / 2


def label_back(x: float, y: float, text: str, sub: str, key: str | None = None) -> Rect:
    """The paper behind the label of a line and its signals under it (one box for both)."""
    w = max(text_width(text, LINE_SIZE), text_width(sub, SUB_SIZE)) + 6.0
    top = y - LINE_SIZE * 0.75 - LABEL_BACK_PAD
    bottom = y + SUB_GAP + SUB_SIZE * 0.75 + LABEL_BACK_PAD
    return Rect(x - 3.0, top, w, bottom - top, PAPER, PAPER, 0.0, 0.0, key)


def legend_height(ov: Overview, width: float) -> float:
    """The height of the legend of `ov` under a picture `width` wide."""
    _, bottom = _legend(ov, 0.0, width)
    return bottom + MARGIN


def page_layout(ov: Overview, aspect: float | None = None) -> Layout:
    """The layout of `ov` with its pin faces. `aspect`: the shape of the page that the layout
    fills (`page_aspect`), with the room of the legend as it is drawn (VIS4-07)."""
    lay = layout(ov, faces=True, aspect=aspect)
    room = legend_height(ov, lay.width)
    if aspect and abs(room - LEGEND_ROOM) > 1.0:
        lay = layout(ov, faces=True, aspect=aspect, room=room)
    return lay


def overview_drawing(
    ov: Overview,
    lay: Layout | None = None,
    aspect: float | None = None,
    mark: float = PITCH * MARK_SHARE,
) -> Drawing:
    """The shapes of the overview with the pin faces and the legend (the page of the PDF).
    `aspect`: see `page_layout`; `mark`: the size of the class mark letters (`mark_size`)."""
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
        shapes += _face(ov, p, mark)
    # the labels: every background first, then every text, so that the background of the
    # signals under a label never covers the tails of its letters (VIS4-06: "1 x oower")
    texts: list[Shape] = []
    for k, r in enumerate(lay.routes):
        for x, y in r.labels:
            key = f"group:{k}"
            shapes.append(label_back(x, y, r.group.text, r.group.sub, key))
            texts.append(Text(x, y, r.group.text, LINE_SIZE, INK, True, "start", None, key))
            texts.append(
                Text(x, y + SUB_GAP, r.group.sub, SUB_SIZE, MUTED, False, "start", None, key)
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
    ov: Overview, paper: str = DEFAULT_PAPER, heading: str = ""
) -> tuple[Drawing, float]:
    """The drawing of `ov` for a page of `paper` under the title line `heading`, and the pixels
    per canvas unit it prints at: laid out for the page, its class marks sized for that scale
    (`mark_size`; the marks do not change the size of the drawing)."""
    if paper not in OVERVIEW_PAPERS:
        raise ValueError(f"{paper}: the paper is one of {', '.join(OVERVIEW_PAPERS)}.")
    lay = page_layout(ov, page_aspect(paper))
    d = overview_drawing(ov, lay)
    scale = fit_scale(d, paper, heading, OVERVIEW_PAPERS)
    size = mark_size(scale)
    if size != PITCH * MARK_SHARE:
        d = overview_drawing(ov, lay, mark=size)
    return d, scale


def overview_heading(
    view: HarnessView, today: date | None = None, revision: str | None | bool = True
) -> str:
    """The title line of the page of `view`: "Connection overview", the harness, its revision
    (the last of the WireViz `metadata.revisions`) with the latest Sub-Version of the change
    register of its sidecar ("Revision A, SV002"; visual audit 5 VIS5-09, decision D2), the Git
    revision of its file ("not in Git" without one) and the date. `revision`: True reads it
    from Git; a text or None gives it."""
    from hds.ods import latest_revision

    if revision is True:
        revision = git_revision(view.path) if view.path is not None else None
    rev = latest_revision(view)
    change = view.meta.latest_change
    version = f"Revision {rev}" if rev else "no revision"
    parts = (
        TITLE,
        f"Harness {view.name}",
        f"{version}, {change.version}" if change is not None else version,
        f"Git {revision}" if revision else "not in Git",
        (today or date.today()).isoformat(),
    )
    return SEP.join(parts)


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
    images = []
    smallest = float("inf")
    for v in views:
        heading = overview_heading(v, today, revision)
        d, _scale = page_drawing(overview(v), paper, heading)
        page, text_mm = drawing_page(d, paper, heading, OVERVIEW_PAPERS)
        images.append(page)
        smallest = min(smallest, text_mm)
    title = f"{TITLE}{SEP}{', '.join(v.name for v in views)}"
    return pdf_document([image_sheet(i) for i in images], title), smallest, title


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
    "class_mark",
    "colour_of",
    "label_back",
    "legend_height",
    "mark_size",
    "page_aspect",
    "overview_drawing",
    "page_drawing",
    "page_layout",
    "overview_heading",
    "overview_pages",
    "write_overview_pdf",
]
