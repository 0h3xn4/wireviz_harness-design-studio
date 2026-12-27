# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The look and the shapes of the block diagram drawing: colours, line styles, sizes, the shape
classes and the size of a block.

The base of `hds.block_outputs` (roadmap R82): it imports no other module of the package."""

from __future__ import annotations

import math
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from functools import lru_cache
from io import BytesIO
from pathlib import Path

from PIL import ImageFont

from hds.block_icons import Picture, PictureError, load_picture, placed
from hds.blocks import Block, Box, Diagram, Interface
from hds.vocabulary import SHIPPED, SHIPPED_BLOCK_TYPES, SHIPPED_INTERFACE_TYPES, Types

SEP = "  \u00b7  "  # between the parts of the title line (the PNG font has the middle dot)
# The font of the pictures (PNG, the PDF of the block diagram, the connection overview PDF): Inter,
# which the package ships for the Workbench too (hds/fonts, SIL Open Font License 1.1). It holds
# Latin, Greek and Cyrillic letters, umlauts, ß, µ, – and ↔. The font of Pillow holds ASCII only
# and drew every other letter as an empty box (R217, PATHS-03). The SVG names Inter first too.
PICTURE_FONT = Path(__file__).resolve().parents[1] / "fonts" / "Inter-Regular.ttf"


# ---- a drawing that is no longer wanted -------------------------------------------------------
class DrawingStopped(Exception):
    """A drawing made in a worker was stopped: a newer change waits to be drawn (LAG-10)."""


_STOP: ContextVar[Callable[[], bool] | None] = ContextVar("hds_drawing_stop", default=None)


@contextmanager
def stopped_when(wanted_no_more: Callable[[], bool]) -> Iterator[None]:
    """Within this, a drawing raises `DrawingStopped` between two lines or two labels once
    `wanted_no_more()` is true (the Workbench draws a big diagram in a worker: a drawing of a
    state that a newer change replaced took the time of the window for nothing, LAG-10)."""
    token = _STOP.set(wanted_no_more)
    try:
        yield
    finally:
        _STOP.reset(token)


def stop_point() -> None:
    """Raise `DrawingStopped` when the drawing is no longer wanted (`stopped_when`)."""
    check = _STOP.get()
    if check is not None and check():
        raise DrawingStopped


# ---- the look: colours and line styles by type (a line has a dash pattern as well as a colour,
# so the types stay apart in greyscale and for colour-blind readers) ---------------------------
# The shipped looks (`hds.vocabulary`); a type of `config/types.json` brings its own, and a type
# that no list has gets one of `hds.vocabulary.fallback_block` / `fallback_interface`.
BLOCK_STYLE: dict[str, tuple[str, str]] = {  # type -> (fill, stroke)
    t.key: (t.fill, t.stroke) for t in SHIPPED_BLOCK_TYPES
}
LINE_STYLE: dict[str, tuple[str, float, tuple[float, ...]]] = {  # type -> (colour, width, dashes)
    t.key: (t.colour, t.width, t.dashes) for t in SHIPPED_INTERFACE_TYPES
}
# the state of a planned interface (`LinkStatus.state`) -> (colour or None for the colour of
# its type, width or None for that of its type, dashes, the word on its label)
DONE, OPEN, PROBLEM, NOT_NEEDED = "done", "open", "problem", "not needed"
STATE_STYLE: dict[str, tuple[str | None, float | None, tuple[float, ...], str]] = {
    DONE: (None, None, (), ""),
    OPEN: ("#8a8f99", 2.0, (6.0, 4.0), "not built yet"),
    # magenta, not red: the shipped power type is red, and a built power link looked like a
    # problem (VIS-03)
    PROBLEM: ("#c2187a", 4.0, (), "problem"),
    NOT_NEEDED: ("#c9ced6", 1.5, (2.0, 4.0), "not needed"),
}
STATE_NAMES = {
    DONE: "harness built",
    OPEN: "not built yet",
    PROBLEM: "problem",
    NOT_NEEDED: "not needed for this model",
}
HALO = ("#ffc845", 9.0)  # the colour and the extra width of the lines of the highlighted harness
# the marks of `blocks export --mark-changes REV` (roadmap R73): a dashed outline in the accent
# colour of the light theme (the paper is white) around a changed block or frame, and a pale band
# of that colour under a changed line; dashed, so that a greyscale print still tells them apart
MARK = "#1e5eea"
MARK_BAND = ("#b9cdf8", 8.0)  # the colour and the extra width of the band under a changed line
MARK_WIDTH = 2.5
MARK_DASHES = (7.0, 3.5)
MARK_GAP = 5.0  # between a block and its outline
MARK_ROW = 24.0  # the height of the mark legend under the title
MARK_REMOVED = 5  # the removed items the legend names; the others are counted ("and 3 more")
FRAME_FILLS = ("#f6f7f9", "#eceff3")  # by depth, alternating
FRAME_STROKE = "#8a94a6"
# the frame of the subsystem whose boundary a highlight shows (R170, CHKF-18): solid and thick in
# the accent colour (the change marks are dashed), and its name in that colour
BOUNDARY_STROKE = (MARK, 3.0)
INK = "#1d2330"
MUTED = "#4a5263"
PAPER = "#ffffff"
PARTNER_INK = "#6b7385"  # the texts of a partner block (R29)
PARTNER_PALE = 0.55  # how far the colours of a partner block go toward the paper (0 to 1)
PARTNER_LEGEND = "a partner outside {subsystem}; the line above its name is its own subsystem"
# a picture of a highlight (roadmap R140): what the highlight leaves out goes this far toward the
# paper, as the canvas draws it at an opacity of 0.4 (A11Y-15: a faint label stays readable)
FAINT_PALE = 0.6
# the least contrast of the text of a faint item against the paper: its lines, fills and icons
# fade by FAINT_PALE, its text only as far as it stays readable on paper (visual audit 7 VIS7-10,
# decision D1: at 1.7:1 a reviewer could not read which harness a faint link is). 3.5 against the
# paper keeps at least 3:1 on the faint fill of a block too.
FAINT_TEXT_CONTRAST = 3.5
FAINT_LEGEND = "faint: not in the highlight (nothing is removed)"
# Changed since: the removed items are named once, in the row of the marks (HF9-21)
FAINT_CHANGED_LEGEND = "faint: unchanged since {rev} (still in the diagram)"

NAME_SIZE, SMALL_SIZE, TITLE_SIZE, FRAME_SIZE = 13.0, 10.0, 16.0, 12.0
BLOCK_W, BLOCK_H, BLOCK_PAD = 150.0, 56.0, 14.0
FOLD_H = BLOCK_H + 14.0  # a folded subsystem: its name, what it holds and the state of its links
FOLD_STACK = 4.0  # how far the second box behind a folded subsystem shows (a pile of boxes)
FOLD_LEGEND = "a folded subsystem: its blocks and the links between them are not drawn"
FOLD_STATE_ROOM = "99 links not built yet"  # the widest state line a folded box makes room for
GAP_X, GAP_Y = 110.0, 70.0  # between the items of a frame: room for the line labels
FRAME_PAD, FRAME_HEAD = 18.0, 26.0
MARGIN = 24.0
SPREAD = 14.0  # between the lines of one pair of blocks


# ---- shapes -------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Rect:
    x: float
    y: float
    width: float
    height: float
    fill: str
    stroke: str
    stroke_width: float = 1.0
    radius: float = 0.0
    key: str | None = None  # what it draws (`item_key`); None for the title and the legend


@dataclass(frozen=True)
class Line:
    points: tuple[tuple[float, float], ...]
    colour: str
    width: float
    dashes: tuple[float, ...] = ()
    key: str | None = None


@dataclass(frozen=True)
class Text:
    """A line of text. `anchor`: `start` (x is the left end) or `middle`; y is the middle of the
    text. `back`: a box of this colour behind the text (a label on a line)."""

    x: float
    y: float
    text: str
    size: float
    colour: str = INK
    bold: bool = False
    anchor: str = "start"
    back: str | None = None
    key: str | None = None


@dataclass(frozen=True)
class Icon:
    """The picture of the type of a block (`hds.block_icons`, roadmap R36) in the square at
    (x, y) of side `size`: polylines (`strokes`, in drawing units) of `colour` and `width`, or
    closed shapes drawn solid when `filled`."""

    x: float
    y: float
    size: float
    strokes: tuple[tuple[tuple[float, float], ...], ...]
    colour: str
    width: float
    filled: bool = False
    key: str | None = None


Shape = Rect | Line | Text | Icon


@dataclass(frozen=True)
class Drawing:
    """The shapes of a drawing. `origin`: where the point (0, 0) of the canvas of the file is in
    the drawing (the drawing starts at its margin, so the canvas of the Workbench, which works in
    the units of the file, subtracts it)."""

    width: float
    height: float
    shapes: tuple[Shape, ...]
    origin: tuple[float, float] = (0.0, 0.0)


@dataclass(frozen=True)
class LinkStatus:
    """The state of a planned interface for the model shown: `state` (`DONE`, `OPEN`, `PROBLEM`
    or `NOT_NEEDED`), `text` after the name on its label (the harness names, or what is open),
    `highlight` for a line of the harness that is open in the Workbench, and `ends`: the box
    connectors written at the from end and the to end of the line ("" for none)."""

    state: str
    text: str = ""
    highlight: bool = False
    ends: tuple[str, str] = ("", "")


@dataclass(frozen=True)
class ChangeMarks:
    """The changes since a Git revision to mark on a drawing (`blocks export --mark-changes REV`
    and Export picture with changes…, roadmap R73; made by `hds.block_changes.change_marks`).
    `keys`: the `item_key` of each subsystem, block and interface added or changed since `rev`;
    `removed`: what was removed, in words ("IF-9 (OBC - STR)"); `title`: the title changed;
    `renamed`: what was renamed, in words ("TRX -> TRX-A", HF7-26)."""

    rev: str
    keys: frozenset[str] = frozenset()
    removed: tuple[str, ...] = ()
    title: bool = False
    # the folder had no block diagram at `rev`: every item is new, and the legend says why
    # (HF5-27)
    all_new: bool = False
    renamed: tuple[str, ...] = ()


@dataclass(frozen=True)
class Faint:
    """A highlight drawn into a picture (`blocks export --highlight` and Export picture… with a
    highlight on, roadmap R140; made by `hds.block_highlight.faint_of`). `keys`: the `item_key`
    of the items drawn as they are (the others go faint, as on the canvas); `line`: what the
    highlight is and counts ("Highlight: Power, 14 of 52 links"), for the legend row under the
    title; `name`: the highlight in a few words ("Power"), for the title line of a PDF;
    `legend`: what faint means, after `line` (`FAINT_LEGEND`; for Changed since
    `FAINT_CHANGED_LEGEND`, HF9-21); `harnesses`: the highlight reads the harnesses of the folder
    (not built yet, a harness kind), so the title line of a PDF names their Git state too
    (HF9-05); `boundary`: the subsystem whose boundary the highlight shows (R170), its frame
    drawn with `BOUNDARY_STROKE` (CHKF-18: else it looks like the frames lit for their blocks)."""

    keys: frozenset[str]
    line: str
    name: str
    legend: str = FAINT_LEGEND
    harnesses: bool = False
    boundary: str = ""


def item_key(kind: str, name: str) -> str:
    """The key of the shapes of one item of the diagram: `block:OBC`, `subsystem:Avionics`,
    `interface:IF-1`. The Workbench editor selects an item by the key of a shape."""
    return f"{kind}:{name}"


@lru_cache(maxsize=1)
def _font_data() -> bytes:
    return PICTURE_FONT.read_bytes()


@lru_cache(maxsize=16)
def _font(size: float) -> ImageFont.FreeTypeFont:
    """The picture font (`PICTURE_FONT`) at `size`."""
    return ImageFont.truetype(BytesIO(_font_data()), size)


@lru_cache(maxsize=65536)
def text_width(text: str, size: float) -> float:
    """The width of `text` at `size` (canvas units), in the picture font (`PICTURE_FONT`);
    each text measured once (the labels of a big block diagram are measured again on each
    change, LAG-01)."""
    return float(_font(size).getlength(text))


def cap_height(size: float) -> float:
    """The height of a capital letter at `size` (canvas units), in the picture font
    (`PICTURE_FONT`; the class marks of the connection overview PDF, visual audit 5 VIS5-15)."""
    _left, top, _right, bottom = _font(100.0).getbbox("H", anchor="ls")
    return (bottom - top) / 100.0 * size


def _models_line(block: Block, types: Types = SHIPPED) -> str:
    if not types.has_models(block.type, block.models):
        return types.block_type(block.type).name
    return " · ".join(block.models) if block.models else "models: to fill in"


# ---- the picture of a block type (roadmap R36) --------------------------------------------------
ICON_SIZE = 22.0  # the side of the picture of a block
ICON_LEFT = 9.0  # between the left side of a block and its picture
ICON_ROOM = ICON_LEFT + ICON_SIZE + 7.0  # what the picture takes from the left of the texts
ICON_RIGHT = 10.0  # between the texts beside a picture and the right side of the block
ICON_STROKE = 1.6
LEGEND_ICON = 14.0


def type_picture(types: Types, key: str) -> Picture | None:
    """The picture of the block type `key` (None: it has none, or its picture cannot be used;
    `blocks check` then says why)."""
    t = types.block_type(key)
    if not t.icon:
        return None
    try:
        return load_picture(t.icon, types.source.parent if types.source is not None else None)
    except PictureError:
        return None


def _face(
    block: Block, b: Box, types: Types, note: str = ""
) -> tuple[float, Picture | None, float]:
    """The middle x of the texts of a block, its picture and the side of the picture. A block
    shows its picture in front of its texts when they fit beside it; else (a block made narrow
    on the canvas) only the texts, centred as before: the picture never hides the name."""
    pic = type_picture(types, block.type)
    cx = b.x + b.width / 2
    if pic is None:
        return cx, None, 0.0
    size = min(ICON_SIZE, b.height - 12.0)
    wide = max(
        text_width(block.name, NAME_SIZE),
        text_width(_models_line(block, types), SMALL_SIZE),
        text_width(note, SMALL_SIZE) if note else 0.0,
    )
    room = b.width - (ICON_LEFT + size + 7.0) - ICON_RIGHT
    if size < 10.0 or wide > room:
        return cx, None, 0.0
    left = b.x + ICON_LEFT + size + 7.0
    return (left + b.x + b.width - ICON_RIGHT) / 2, pic, size


def _icon_shape(
    pic: Picture, x: float, y: float, size: float, colour: str, key: str | None = None
) -> Icon:
    width = ICON_STROKE * size / ICON_SIZE
    return Icon(x, y, size, placed(pic, x, y, size), colour, round(width, 2), pic.filled, key)


def _line_look(types: Types, key: str) -> tuple[str, float, tuple[float, ...]]:
    t = types.interface_type(key)
    return t.colour, t.width, t.dashes


def block_size(block: Block, note: str = "", types: Types = SHIPPED) -> tuple[float, float]:
    """The size of a block that `auto_layout` places: wide enough for its name (and for `note`,
    the line above the name of a partner block)."""
    wide = max(
        text_width(block.name, NAME_SIZE), text_width(_models_line(block, types), SMALL_SIZE)
    )
    if note:
        wide = max(wide, text_width(note, SMALL_SIZE))
    if type_picture(types, block.type) is not None:  # room for the picture in front (R36)
        return max(BLOCK_W, math.ceil(wide + ICON_ROOM + ICON_RIGHT + 4.0)), BLOCK_H
    return max(BLOCK_W, math.ceil(wide + 2 * BLOCK_PAD)), BLOCK_H


def folded_blocks(diagram: Diagram, name: str) -> int:
    """The number of blocks that the folded subsystem `name` stands for (at any depth)."""
    return sum(1 for b in diagram.blocks if diagram.fold_of(b.name) == name)


def _blocks_inside(n: int) -> str:
    return f"{n} block inside" if n == 1 else f"{n} blocks inside"


def folded_size(diagram: Diagram, name: str) -> tuple[float, float]:
    """The size of the box of the folded subsystem `name` (roadmap R59): wide enough for its
    name, for what it holds and for the state of its links."""
    wide = max(
        text_width(name, NAME_SIZE),
        text_width(_blocks_inside(folded_blocks(diagram, name)), SMALL_SIZE),
        text_width(FOLD_STATE_ROOM, SMALL_SIZE),
    )
    return max(BLOCK_W, math.ceil(wide + 2 * BLOCK_PAD)), FOLD_H


def _pale(colour: str, part: float = PARTNER_PALE) -> str:
    """`colour` (#rrggbb) moved `part` (default `PARTNER_PALE`) of the way toward the paper; any
    other colour word ("none") stays."""
    if len(colour) != 7 or not colour.startswith("#"):
        return colour
    rgb = [int(colour[k : k + 2], 16) for k in (1, 3, 5)]
    return "#" + "".join(f"{round(c + (255 - c) * part):02x}" for c in rgb)


def _luminance(colour: str) -> float:
    """The relative luminance of `colour` (#rrggbb), as WCAG 2 defines it."""
    out = 0.0
    for weight, k in ((0.2126, 1), (0.7152, 3), (0.0722, 5)):
        c = int(colour[k : k + 2], 16) / 255
        out += weight * (c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4)
    return out


def contrast(a: str, b: str) -> float:
    """The WCAG 2 contrast ratio of two colours (#rrggbb), from 1 to 21."""
    la, lb = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def faint_text(colour: str) -> str:
    """The colour of the text of a faint item: `colour` moved toward the paper as far as
    FAINT_PALE, but never so far that it falls below FAINT_TEXT_CONTRAST against the paper
    (VIS7-10). A colour that is lighter than that already stays; any other word stays."""
    if len(colour) != 7 or not colour.startswith("#"):
        return colour
    pale = _pale(colour, FAINT_PALE)
    if contrast(pale, PAPER) >= FAINT_TEXT_CONTRAST:
        return pale
    if contrast(colour, PAPER) <= FAINT_TEXT_CONTRAST:
        return colour
    low, high = 0.0, FAINT_PALE  # low keeps the contrast, high does not
    for _ in range(16):
        middle = (low + high) / 2
        if contrast(_pale(colour, middle), PAPER) >= FAINT_TEXT_CONTRAST:
            low = middle
        else:
            high = middle
    return _pale(colour, low)


def _plural(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


Point = tuple[float, float]
Points = list[Point]


Lines = list[tuple[Interface, "Points", float]]
