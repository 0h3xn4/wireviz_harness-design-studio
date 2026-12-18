# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The outputs of the block diagram of a project (`hds.blocks`): the drawing as SVG and PNG, and
the list of blocks and interfaces as text, `.csv`, `.ods` or JSON.

This is the block diagram renderer of the rule 1 exception (CLAUDE.md): it draws blocks,
subsystem frames and interface lines, never a harness (harness drawings come from WireViz).

The drawing uses the places on the canvas that the file gives (`Diagram.has_layout`: every block
and subsystem has one); otherwise `auto_layout` places them: each subsystem is a frame around what
it holds, in rows. `drawing` turns a diagram into a list of shapes (`Rect`, `Line`, `Text`) in
canvas units; `svg` and `png` draw the same shapes, so the two files show the same picture. Text
is measured with the font that Pillow ships, so nothing depends on the fonts of the computer.
The same diagram always gives the same bytes.

    diagram = load_blocks(blocks_path(folder))
    write_drawing(diagram, folder / "system.blocks.svg")    # or .png
    write_list(diagram, folder / "system.blocks.ods")       # or .csv, .json, .txt

**Status of the links** (roadmap R26): `drawing`, `svg`, `png` and `write_drawing` take an
optional `status` (interface id -> `LinkStatus`, made by `hds.block_verify.link_status` from the
harnesses of the project). The lines then show the state of each planned interface instead of
the plain plan: a harness (solid, in the colour of its type, the harness names on the label), no
harness yet (grey, dashed, "not built yet"), a problem (red), or not needed for the model shown
(pale, dotted); `highlight` puts a halo under the lines of one harness; a built line has the
box connectors at its two ends (`LinkStatus.ends`, roadmap R30). The legend then also explains
the states. Without `status` the drawing is the plan, as before.

**One subsystem with its partners** (roadmap R29): `subsystem_view` makes a diagram of its own
for one subsystem: the subsystem with all it holds, and outside its frame each block that has an
interface with it (a *partner*), with the interfaces of the subsystem; an interface between two
partners is left out. `drawing`, `svg`, `png` and `write_drawing` take `subsystem=NAME` and draw
that view: always by `auto_layout` (the places of the file are for the whole diagram), the
partners pale and each with the name of its own subsystem above its name, and a legend entry for
them. Nothing is stored: the file has one diagram (`blocks export --subsystem`, the editor's
*Export subsystem picture…*). Without `subsystem` the drawing is the whole diagram, as before.

**Folded subsystems** (roadmap R59): a subsystem with `folded: true` is drawn as one box at its
place (its name, "6 blocks inside" and, with `status`, the worst state of its links), and what
it holds is not drawn. A link from a block inside it to a block outside ends at the box; the
links between the same two drawn items of one interface type are drawn as one line ("power (3
links)", in the worst state of the links). A link between two blocks of the same folded subsystem
is not drawn. A subsystem view draws its own subsystem unfolded.

**PDF for a review** (roadmap R63): `write_drawing` to a `.pdf` file (or `write_pdf`) writes one
landscape page, A3 or A4 (`PAPERS`): a title line with the project folder, the file, the Git
revision of the file and the date (`page_heading`), and under it the same drawing fitted to the
sheet, painted with Pillow at 300 dpi and stored lossless. It is a picture, not vector text.

**Changes since a revision** (roadmap R73): `drawing`, `svg`, `png`, `write_drawing` and the PDF
take optional `marks` (`ChangeMarks`, made by `hds.block_changes.change_marks` from `blocks diff`):
each subsystem, block and link added or changed since the revision gets a dashed outline (a pale
band under a line) in the accent colour, and a legend line under the title says what the outlines
are and what was removed. Without `marks` (the default) nothing is marked, as before."""

from __future__ import annotations

import csv
import heapq
import html
import io
import json
import math
import zlib
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from hds.block_icons import Picture, PictureError, load_picture, placed
from hds.blocks import (
    FILE_NAME,
    RIGHT_ANGLE,
    Block,
    BlocksError,
    Box,
    Diagram,
    FieldSum,
    Interface,
    Subsystem,
    fields_to_dict,
    value_text,
)
from hds.files import atomic_write, atomic_write_bytes
from hds.git_show import git_revision
from hds.ods import Sheet, table_sheet, tables_ods
from hds.vocabulary import SHIPPED, SHIPPED_BLOCK_TYPES, SHIPPED_INTERFACE_TYPES, Types

DRAWING_SUFFIXES = (".svg", ".png", ".pdf")
LIST_SUFFIXES = (".txt", ".csv", ".ods", ".json")
LIST_FORMAT = "hds-blocks-list"  # the `format` of the JSON list
LIST_VERSION = 1
PNG_SCALE = 2  # PNG pixels per canvas unit
# the PDF (roadmap R63): one landscape sheet, see `write_pdf`
PAPERS: dict[str, tuple[float, float]] = {"A3": (420.0, 297.0), "A4": (297.0, 210.0)}  # mm
DEFAULT_PAPER = "A3"
PDF_DPI = 300
PAGE_MARGIN = 10.0  # mm, around the page
HEADING_MM = 3.5  # mm, the height of the text of the title line
HEADING_GAP = 4.0  # mm, between the title line and the drawing
MAX_ENLARGE = 2.0  # a small drawing grows to at most twice its size on screen (96 units/inch)
SEP = "  \u00b7  "  # between the parts of the title line (the PNG font has the middle dot)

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
INK = "#1d2330"
MUTED = "#4a5263"
PAPER = "#ffffff"
PARTNER_INK = "#6b7385"  # the texts of a partner block (R29)
PARTNER_PALE = 0.55  # how far the colours of a partner block go toward the paper (0 to 1)
PARTNER_LEGEND = "a partner outside {subsystem}; the line above its name is its own subsystem"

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
    `removed`: what was removed, in words ("IF-9 (OBC - STR)"); `title`: the title changed."""

    rev: str
    keys: frozenset[str] = frozenset()
    removed: tuple[str, ...] = ()
    title: bool = False


def item_key(kind: str, name: str) -> str:
    """The key of the shapes of one item of the diagram: `block:OBC`, `subsystem:Avionics`,
    `interface:IF-1`. The Workbench editor selects an item by the key of a shape."""
    return f"{kind}:{name}"


@lru_cache(maxsize=16)
def _font(size: float) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    return ImageFont.load_default(size)


def text_width(text: str, size: float) -> float:
    """The width of `text` at `size` (canvas units), with the font that Pillow ships."""
    return float(_font(size).getlength(text))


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


# ---- layout -------------------------------------------------------------------------------------
MAX_TRIES = 1500  # the most layouts that `auto_layout` compares


def _place(
    diagram: Diagram,
    order: dict[str | None, list[Block | Subsystem]],
    notes: Mapping[str, str] | None = None,
) -> dict[str, Box]:
    """Place the children of each frame in rows, in the order `order` gives (`notes`: the line
    above the name of a block, by block name)."""
    boxes: dict[str, Box] = {}
    sizes: dict[str, tuple[float, float]] = {}

    def size_of(item: Block | Subsystem) -> tuple[float, float]:
        if item.name not in sizes:
            if isinstance(item, Block):
                sizes[item.name] = block_size(item, (notes or {}).get(item.name, ""), diagram.types)
            elif item.folded:
                sizes[item.name] = folded_size(diagram, item.name)
            else:
                inner = place(item.name, 0.0, 0.0, dry=True)
                title = text_width(item.name, FRAME_SIZE) + 2 * FRAME_PAD
                sizes[item.name] = (
                    max(inner[0] + 2 * FRAME_PAD, title),
                    inner[1] + FRAME_HEAD + FRAME_PAD,
                )
        return sizes[item.name]

    def place(parent: str | None, x0: float, y0: float, dry: bool = False) -> tuple[float, float]:
        """Place what `parent` holds from (x0, y0); returns the size it takes."""
        items = order.get(parent, [])
        if not items:
            return BLOCK_W, BLOCK_H / 2
        per_row = max(1, math.ceil(math.sqrt(len(items))))
        y, width = y0, 0.0
        for start in range(0, len(items), per_row):
            row = items[start : start + per_row]
            x, height = x0, max(size_of(i)[1] for i in row)
            for item in row:
                w, h = size_of(item)
                if not dry:
                    boxes[item.name] = Box(x, y, w, h)
                    if isinstance(item, Subsystem):
                        # what a folded subsystem holds gets places too (not drawn), where
                        # the frame grows round them when it unfolds
                        place(item.name, x + FRAME_PAD, y + FRAME_HEAD)
                x += w + GAP_X
            width = max(width, x - GAP_X - x0)
            y += height + GAP_Y
        return width, y - GAP_Y - y0

    place(None, 0.0, 0.0)
    return boxes


def _crosses(box: Box, p: tuple[float, float], q: tuple[float, float]) -> bool:
    """True when the segment from `p` to `q` passes through `box` (Liang-Barsky)."""
    t0, t1 = 0.0, 1.0
    dx, dy = q[0] - p[0], q[1] - p[1]
    for edge_p, edge_q in (
        (-dx, p[0] - box.x),
        (dx, box.x + box.width - p[0]),
        (-dy, p[1] - box.y),
        (dy, box.y + box.height - p[1]),
    ):
        if edge_p == 0:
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
    return True


def _score(diagram: Diagram, boxes: dict[str, Box]) -> float:
    """How poor a layout is: each line that passes behind a block counts much more than the
    length of all lines."""
    blocks = [
        (b.name, boxes[b.name])
        for b in diagram.blocks
        if b.name in boxes and diagram.fold_of(b.name) is None
    ]
    hidden, length = 0, 0.0
    for i in diagram.interfaces:
        ea, eb = diagram.shown_as(i.from_block), diagram.shown_as(i.to_block)
        a, b = boxes.get(ea), boxes.get(eb)
        if a is None or b is None or ea == eb:
            continue
        length += math.dist(a.centre, b.centre)
        hidden += sum(
            1 for name, box in blocks if name not in i.ends and _crosses(box, a.centre, b.centre)
        )
    return hidden * 100000.0 + length


def auto_layout(diagram: Diagram, notes: Mapping[str, str] | None = None) -> dict[str, Box]:
    """A place for every block and subsystem: each subsystem is a frame around what it holds, in
    rows of about the square root of their number. The order in each frame starts as in the file;
    then two items of a frame change places while that leaves fewer lines behind blocks or makes
    the lines shorter (at most `MAX_TRIES` layouts, so a large diagram stays quick). The top of
    the diagram starts at (0, 0). The same diagram always gives the same places. `notes`: a line
    above the name of a block (the subsystem of a partner, `subsystem_view`), by block name."""
    order: dict[str | None, list[Block | Subsystem]] = {
        None: list(diagram.children(None)),
        **{s.name: list(diagram.children(s.name)) for s in diagram.subsystems},
    }
    best = _place(diagram, order, notes)
    best_score = _score(diagram, best)
    tries = 0
    for _ in range(3):
        better = False
        for items in order.values():
            for i in range(len(items)):
                for j in range(i + 1, len(items)):
                    if tries >= MAX_TRIES:
                        return best
                    tries += 1
                    items[i], items[j] = items[j], items[i]
                    boxes = _place(diagram, order, notes)
                    score = _score(diagram, boxes)
                    if score < best_score - 1e-6:
                        best, best_score, better = boxes, score, True
                    else:
                        items[i], items[j] = items[j], items[i]
        if not better:
            break
    return best


def layout(diagram: Diagram) -> dict[str, Box]:
    """The places of the file when every block and subsystem has one, else `auto_layout`."""
    if diagram.has_layout():
        out: dict[str, Box] = {}
        items: list[Block | Subsystem] = [*diagram.subsystems, *diagram.blocks]
        for item in items:
            if item.box is not None:
                out[item.name] = item.box
        return out
    return auto_layout(diagram)


# ---- one subsystem with its partners (R29) ------------------------------------------------------
def subsystem_stem(name: str) -> str:
    """The file name stem of the picture of the subsystem `name`: `system.blocks.<name>`, each
    character that is not a letter, a digit, `-` or `_` as `_` (a name may hold spaces or `/`)."""
    safe = "".join(c if c.isascii() and (c.isalnum() or c in "-_") else "_" for c in name)
    return f"{FILE_NAME.removesuffix('.yaml')}.{safe}"


@dataclass(frozen=True)
class SubsystemView:
    """The view of one subsystem (`subsystem_view`): `diagram` holds the subsystem (at the top,
    with all it holds) and its partner blocks (at the top, outside its frame), no places and no
    routes; `partners` gives, for each partner block, the subsystem that holds it in the whole
    diagram ("" for a block at the top of it)."""

    subsystem: str
    diagram: Diagram
    partners: Mapping[str, str]


def subsystem_view(diagram: Diagram, name: str) -> SubsystemView:
    """The view of the subsystem `name`: what it holds at any depth, each block outside it that
    has an interface with a block inside it (a partner, in the order of the file), and the
    interfaces with at least one end inside it (an interface between two partners is left out).
    The title says which subsystem it is. Raises `BlocksError` when the diagram has no subsystem
    `name`."""
    if diagram.subsystem(name) is None:
        known = ", ".join(s.name for s in diagram.subsystems) or "none"
        raise BlocksError(
            f"{name}: the block diagram has no subsystem of that name (its subsystems: {known})."
        )
    part = diagram.part([name])
    inside = {b.name for b in part.blocks}
    linked = [
        i
        for i in diagram.interfaces
        if (i.from_block in inside or i.to_block in inside)
        and diagram.block(i.from_block) is not None
        and diagram.block(i.to_block) is not None
    ]
    ends = {e for i in linked for e in i.ends}
    partners = [b for b in diagram.blocks if b.name in ends and b.name not in inside]
    notes = {b.name: (diagram.path(b.name) or ("",))[-1] for b in partners}
    title = f"{name} and its partners"
    view = Diagram(
        f"{diagram.title}: {title}" if diagram.title else title,
        tuple(replace(s, box=None, folded=s.folded and s.name != name) for s in part.subsystems),
        (
            *(replace(b, box=None) for b in part.blocks),
            *(replace(b, subsystem=None, box=None) for b in partners),
        ),
        tuple(replace(i, route=()) for i in linked),
        diagram.types,
        lines=diagram.lines,
    )
    return SubsystemView(name, view, notes)


def _pale(colour: str) -> str:
    """`colour` (#rrggbb) moved `PARTNER_PALE` of the way toward the paper."""
    rgb = [int(colour[k : k + 2], 16) for k in (1, 3, 5)]
    return "#" + "".join(f"{round(c + (255 - c) * PARTNER_PALE):02x}" for c in rgb)


# ---- folded subsystems (R59) -------------------------------------------------------------------
FOLDED = "\x00folded"  # the type of the stand-in block of a folded subsystem (never in a file)
WORST = (PROBLEM, OPEN, DONE, NOT_NEEDED)  # the states of links, the worst first


@dataclass(frozen=True)
class Fold:
    """A folded subsystem as the drawing shows it: the blocks it stands for, and how many of
    its links (inside it or to the outside) have a problem or are not built yet."""

    blocks: int
    problems: int = 0
    open: int = 0


def _worst(states: Collection[str]) -> str:
    return next((s for s in WORST if s in states), DONE)


def folded_view(
    diagram: Diagram, status: Mapping[str, LinkStatus] | None = None
) -> tuple[Diagram, Mapping[str, LinkStatus] | None, dict[str, Fold]]:
    """The diagram as the drawing shows it when subsystems are folded: each folded subsystem
    that no folded subsystem holds becomes a stand-in block (type `FOLDED`) at its place; what
    the folded subsystems hold is left out; each link to the inside of a folded subsystem ends at
    its box, and the links between the same two drawn items of one type become one line (the
    id of the first, its name "power (3 links)", the worst state of all). Returns that diagram, the
    status for its lines and the folded subsystems drawn. Unchanged without a folded one."""
    folds = [s for s in diagram.subsystems if s.folded and diagram.fold_of(s.name) is None]
    if not folds:
        return diagram, status, {}
    shown = {s.name for s in folds}
    given = status or {}
    out_status = dict(given)
    lines = _folded_lines(diagram, given, out_status)
    info = {s.name: _fold_info(diagram, s.name, given) for s in folds}
    view = replace(
        diagram,
        subsystems=tuple(
            s for s in diagram.subsystems if s.name not in shown and diagram.fold_of(s.name) is None
        ),
        blocks=(
            *(b for b in diagram.blocks if diagram.fold_of(b.name) is None),
            *(Block(s.name, FOLDED, subsystem=s.parent, box=s.box) for s in folds),
        ),
        interfaces=tuple(lines),
    )
    return view, (None if status is None else out_status), info


def _folded_lines(
    diagram: Diagram, given: Mapping[str, LinkStatus], out_status: dict[str, LinkStatus]
) -> list[Interface]:
    """The lines of `folded_view` (and their status, into `out_status`)."""
    rows: list[Interface | tuple[frozenset[str], str]] = []
    groups: dict[tuple[frozenset[str], str], list[Interface]] = {}
    for i in diagram.interfaces:
        a, b = diagram.shown_as(i.from_block), diagram.shown_as(i.to_block)
        if (a, b) == (i.from_block, i.to_block):
            rows.append(i)
            continue
        if a == b:
            continue  # inside one folded subsystem
        k = (frozenset((a, b)), i.type)
        if k not in groups:
            groups[k] = []
            rows.append(k)
        groups[k].append(replace(i, from_block=a, to_block=b, route=()))
    lines: list[Interface] = []
    for row in rows:
        if isinstance(row, Interface):
            lines.append(row)
            continue
        members = groups[row]
        first = members[0]
        states = [st for m in members if (st := given.get(m.id)) is not None]
        if len(members) == 1:
            lines.append(first)
            if states:  # the box connectors of the end at the folded box are not drawn
                out_status[first.id] = replace(states[0], ends=("", ""))
            continue
        name = f"{diagram.types.interface_type(first.type).name} ({len(members)} links)"
        lines.append(replace(first, name=name, notes=None))
        if states:
            worst = _worst({st.state for st in states})
            out_status[first.id] = LinkStatus(worst, "", any(st.highlight for st in states))
    return lines


def drawn_lines(diagram: Diagram) -> dict[str, str | None]:
    """For each interface id: the id of the line that draws it with the folded subsystems of
    `diagram` folded (`folded_view`; HF4-12): itself, the first link of a bundle line to a
    folded box ("power (2 links)" keeps the id of its first link), or None for a link inside
    one folded subsystem (its box stands for it)."""
    out: dict[str, str | None] = {}
    first: dict[tuple[frozenset[str], str], str] = {}
    for i in diagram.interfaces:
        a, b = diagram.shown_as(i.from_block), diagram.shown_as(i.to_block)
        if (a, b) == (i.from_block, i.to_block):
            out[i.id] = i.id
        elif a == b:
            out[i.id] = None
        else:
            out[i.id] = first.setdefault((frozenset((a, b)), i.type), i.id)
    return out


def bundles(diagram: Diagram) -> dict[str, tuple[str, ...]]:
    """The bundle lines of the folded view (HF4-12): the id of the line -> the ids of all the
    links it draws (two or more), in the order of the file."""
    out: dict[str, list[str]] = {}
    for iid, line in drawn_lines(diagram).items():
        if line is not None:
            out.setdefault(line, []).append(iid)
    return {k: tuple(v) for k, v in out.items() if len(v) > 1}


def _fold_info(diagram: Diagram, name: str, given: Mapping[str, LinkStatus]) -> Fold:
    """What the box of the folded subsystem `name` shows: its blocks and the states of the
    links with an end inside it."""
    touching = [
        st.state
        for i in diagram.interfaces
        if name in (diagram.shown_as(i.from_block), diagram.shown_as(i.to_block))
        and (st := given.get(i.id)) is not None
    ]
    return Fold(folded_blocks(diagram, name), touching.count(PROBLEM), touching.count(OPEN))


def _plural(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def fold_state(fold: Fold) -> tuple[str, str]:
    """The line of a folded box that tells the worst state of its links, and its colour ("" for
    none): problems first, then links not built yet."""
    if fold.problems:
        return _plural(fold.problems, "problem", "problems"), str(STATE_STYLE[PROBLEM][0])
    if fold.open:
        return _plural(fold.open, "link not built yet", "links not built yet"), MUTED
    return "", ""


def _folded_shapes(name: str, b: Box, fold: Fold) -> list[Shape]:
    """The box of a folded subsystem: a pile of two boxes in the colours of a frame, its name,
    what it holds and the worst state of its links (a problem draws its border too)."""
    key = item_key("subsystem", name)
    state, colour = fold_state(fold)
    stroke, width = FRAME_STROKE, 1.5
    if fold.problems:
        stroke, width = colour, 2.5
    cx, cy = b.centre
    out: list[Shape] = [
        Rect(
            b.x + FOLD_STACK,
            b.y + FOLD_STACK,
            b.width,
            b.height,
            FRAME_FILLS[1],
            FRAME_STROKE,
            1.0,
            8.0,
            key,
        ),
        Rect(b.x, b.y, b.width, b.height, FRAME_FILLS[0], stroke, width, 8.0, key),
    ]
    inside = _blocks_inside(fold.blocks)
    if state:
        out.append(Text(cx, cy - 14.0, name, NAME_SIZE, INK, True, "middle", key=key))
        out.append(Text(cx, cy + 3.0, inside, SMALL_SIZE, MUTED, False, "middle", key=key))
        out.append(Text(cx, cy + 18.0, state, SMALL_SIZE, colour, False, "middle", key=key))
    else:
        out.append(Text(cx, cy - 8.0, name, NAME_SIZE, INK, True, "middle", key=key))
        out.append(Text(cx, cy + 11.0, inside, SMALL_SIZE, MUTED, False, "middle", key=key))
    return out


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


Point = tuple[float, float]
Points = list[Point]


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
    """How much of the stretch from `lo` to `hi` the `stretches` cover."""
    return sum(max(0.0, min(hi, h) - max(lo, s)) for s, h in stretches)


@dataclass
class _Grid:
    """The lanes of `_Router._grid`: `lanes` (the x values, the y values), and for each lane
    its stretches behind a block, through a frame name and along a line drawn before (`rows`
    by y, `cols` by x; `_Router._lane_costs`)."""

    lanes: tuple[list[float], list[float]]
    rows: list[tuple[Stretches, Stretches, Stretches, Stretches]]
    cols: list[tuple[Stretches, Stretches, Stretches, Stretches]]

    def node(self, p: Point) -> tuple[int, int]:
        return self.lanes[0].index(p[0]), self.lanes[1].index(p[1])

    def _step(self, state: GridState, step: int, turn: int) -> tuple[GridState, float] | None:
        """The next node from `state`, one lane on (`step` -1 or 1, `turn` 0 along x or 1 along
        y), and what the run costs; None off the grid or behind a block."""
        ix, iy, way = state
        jx, jy = (ix + step, iy) if turn == 0 else (ix, iy + step)
        if not (0 <= jx < len(self.lanes[0]) and 0 <= jy < len(self.lanes[1])):
            return None
        if turn == 0:
            lo, hi = sorted((self.lanes[0][ix], self.lanes[0][jx]))
            hides, heads, along, shared = self.rows[iy]
        else:
            lo, hi = sorted((self.lanes[1][iy], self.lanes[1][jy]))
            hides, heads, along, shared = self.cols[ix]
        if _overlap(hides, lo, hi) > 0:
            return None
        cost = (hi - lo) + (ROUTE_BEND if turn != way else 0.0)
        cost += ROUTE_HEAD * (_overlap(heads, lo, hi) > 0) + ROUTE_ALONG * _overlap(along, lo, hi)
        cost += ROUTE_SHARED * (_overlap(shared, lo, hi) > SHARED_GAP)
        return (jx, jy, turn), cost

    def search(
        self, starts: list[tuple[tuple[int, int], int]], goals: list[tuple[tuple[int, int], int]]
    ) -> tuple[list[Point], int, int] | None:
        """The cheapest way from one of the `starts` (node, way out) to one of the `goals`
        (node, way in): its lane points, the start and the goal taken; None: no way."""
        cost: dict[GridState, float] = {}
        came: dict[GridState, GridState | None] = {}
        origin: dict[GridState, int] = {}
        heap: list[tuple[float, GridState]] = []
        for n, ((ix, iy), way) in enumerate(starts):
            state = (ix, iy, way)
            cost[state], came[state], origin[state] = LEG, None, n
            heapq.heappush(heap, (LEG, state))
        ends = {node: n for n, (node, _) in enumerate(goals)}
        best: tuple[float, GridState, int] | None = None
        while heap:
            c, state = heapq.heappop(heap)
            if c > cost[state] + 1e-9:
                continue
            if best is not None and c >= best[0]:
                break
            n = ends.get(state[:2], -1)
            if n >= 0:
                total = c + LEG + (ROUTE_BEND if state[2] != goals[n][1] else 0.0)
                if best is None or total < best[0]:
                    best = (total, state, n)
            for step in (-1, 1):
                for turn in (0, 1):
                    moved = self._step(state, step, turn)
                    if moved is None:
                        continue
                    nxt, more = moved
                    if c + more < cost.get(nxt, math.inf) - 1e-9:
                        cost[nxt], came[nxt], origin[nxt] = c + more, state, origin[state]
                        heapq.heappush(heap, (c + more, nxt))
        if best is None:
            return None
        trail: list[Point] = []
        back: GridState | None = best[1]
        while back is not None:
            trail.append((self.lanes[0][back[0]], self.lanes[1][back[1]]))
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
        self.runs: list[tuple[bool, float, float, float]] = []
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
        hidden = sum(1 for r in runs for b in self.blocks if _run_hides(r, b))
        heads = sum(1 for r in runs for b in self.heads if _run_hides(r, b))
        along = cross = 0.0
        shared = 0
        for flat, at, lo, hi in runs:
            for f2, at2, lo2, hi2 in self.borders:
                if flat == f2 and abs(at - at2) < NEAR:
                    along += max(0.0, min(hi, hi2) - max(lo, lo2))
            for f2, at2, lo2, hi2 in self.runs:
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
        self.runs += _runs(points)
        return points

    def _shares(self, points: list[tuple[float, float]]) -> int:
        """The first run of `points` on the track of a line drawn before; -1: none."""
        for n, (flat, at, lo, hi) in enumerate(_runs(points)):
            for f2, at2, lo2, hi2 in self.runs:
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

    def _lane_costs(self, way: int, at: float) -> tuple[Stretches, Stretches, Stretches, Stretches]:
        """On the lane `at` (way 0: y = at, along x; 1: x = at, along y): the stretches behind a
        block, through the name of a frame, along a line drawn before, and on its track."""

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

        along = [
            (lo, hi)
            for flat, c, lo, hi in (*self.runs, *self.borders)
            if flat == (way == 0) and abs(c - at) < NEAR
        ]
        shared = [
            (lo, hi)
            for flat, c, lo, hi in self.runs
            if flat == (way == 0) and abs(c - at) < SHARED_GAP
        ]
        # a lane keeps `END_PAD` off the blocks: a line along the border of a block looks like
        # a part of it
        return across(self.blocks, END_PAD), across(self.heads, -1.0), along, shared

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


def _line_style(
    i: Interface, st: LinkStatus | None, types: Types = SHIPPED
) -> tuple[str, float, tuple[float, ...]]:
    colour, width, dashes = _line_look(types, i.type)
    if st is None:
        return colour, width, dashes
    c, w, d, _ = STATE_STYLE[st.state]
    if st.state == DONE:
        return colour, width, ()  # a built link is solid, whatever its type
    return c or colour, w or width, d


Lines = list[tuple[Interface, "Points", float]]


def _line_shapes(
    lines: Lines,
    status: Mapping[str, LinkStatus],
    dx: float,
    dy: float,
    types: Types = SHIPPED,
    marked: Collection[str] = (),
) -> list[Shape]:
    """The interface lines (with the halo of a highlighted one under it, and the band of a line
    `marked` as changed, R73). Where two lines cross, one of them jumps over the other
    (`jumped`)."""
    out: list[Shape] = []
    looks = [_line_style(i, status.get(i.id), types) for i, _, _ in lines]
    paths = jumped([pts for _, pts, _ in lines], [bool(look[2]) for look in looks])
    for (i, _, _), pts, (colour, width, dashes) in zip(lines, paths, looks, strict=True):
        st = status.get(i.id)
        key = item_key("interface", i.id)
        points = tuple((x + dx, y + dy) for x, y in pts)
        if key in marked:
            out.append(Line(points, MARK_BAND[0], width + MARK_BAND[1], (), key))
        if st is not None and st.highlight:
            out.append(Line(points, HALO[0], width + HALO[1], (), key))
        out.append(Line(points, colour, width, dashes, key))
    return out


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


Jumps = dict[tuple[int, int], list[tuple[float, float]]]  # (line, run) -> [(along, radius)]
Crossing = tuple[tuple[int, int, float, float], tuple[int, int, float, float], Point]


def shared_tracks(diagram: Diagram) -> list[tuple[str, str, str]]:
    """The pairs of links whose lines share a track in the drawing (a level or upright run on
    the same line as a run of the other, overlapping more than `SHARED_GAP`): (id, id, where,
    as `x, y` of the middle of the shared part). The router keeps its own lines apart, so this
    is a safety net for a line drawn through bend points of the file (HF3-09)."""
    found = _lines(diagram, layout(diagram))
    out: list[tuple[str, str, str]] = []
    for n, (i, p, _) in enumerate(found):
        mine = [r for r in _runs(p) if _upright_or_level(r, p)]
        for k, q, _ in found[n + 1 :]:
            hit = _shared_at(mine, [r for r in _runs(q) if _upright_or_level(r, q)])
            if hit is not None:
                out.append((i.id, k.id, f"{round(hit[0])}, {round(hit[1])}"))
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


def _crossings(lines: Sequence[Sequence[Point]]) -> list[Crossing]:
    """Each crossing of two lines: for each of the two (line, run, distance along the run, room
    for a jump between the corners of the run), and the point."""
    out: list[Crossing] = []
    runs = [list(zip(pts, pts[1:], strict=False)) for pts in lines]
    for a, b in ((i, k) for i in range(len(runs)) for k in range(i + 1, len(runs))):
        for (m, (p, q)), (n, (r, s)) in (
            (x, y) for x in enumerate(runs[a]) for y in enumerate(runs[b])
        ):
            hit = _crossing(p, q, r, s)
            if hit is None:
                continue
            room_a = min(hit[0], math.dist(p, q) - hit[0]) - CROSS_EPS
            room_b = min(hit[1], math.dist(r, s) - hit[1]) - CROSS_EPS
            t = hit[0] / math.dist(p, q)
            at = (p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t)
            out.append(((a, m, hit[0], room_a), (b, n, hit[1], room_b), at))
    return out


def _find_jumps(lines: Sequence[Sequence[Point]], dashed: Sequence[bool] = ()) -> Jumps:
    """The jumps of the lines: at each crossing a solid line jumps over a dashed one (a jump
    could fall into a gap of the dashes); else the more level run jumps (a horizontal run over
    a vertical one; of two alike the later line). The other one jumps when the jump does not
    fit between the corners of that run."""
    jumps: Jumps = {}

    def gaps(line: int) -> bool:
        return line < len(dashed) and dashed[line]

    for one, two, _ in _crossings(lines):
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


def jumped(lines: Sequence[Sequence[Point]], dashed: Sequence[bool] = ()) -> list[Points]:
    """The points of the lines with a jump wherever two of them cross (`dashed`: which lines
    are drawn with gaps). Lines that cross no other line keep their points."""
    jumps = _find_jumps(lines, dashed)
    out: list[Points] = []
    for a, pts in enumerate(lines):
        new: Points = [pts[0]] if pts else []
        for m, (p, q) in enumerate(zip(pts, pts[1:], strict=False)):
            if (a, m) in jumps:
                new += _jump_points(p, q, jumps[(a, m)])
            new.append(q)
        out.append(new)
    return out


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
    for n, (i, pts, where) in enumerate(lines):
        st = status.get(i.id)
        label = _label(i, st)
        wide = text_width(label, SMALL_SIZE)
        others = [line[1] for k, line in enumerate(lines) if k != n]
        mx, my = _label_place(
            pts, where, wide, taken, least, blocks, ceiling, others, bundles=square
        )
        colour = _line_look(types, i.type)[0]
        if st is not None and st.state in (PROBLEM, OPEN):
            colour = str(STATE_STYLE[st.state][0])
        key = item_key("interface", i.id)
        bold = st is not None and st.highlight
        out.append(Text(mx + dx, my + dy, label, SMALL_SIZE, colour, bold, "middle", PAPER, key))
    return out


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
            x, y = _port_place(b, pts[0] if at_start else pts[-1], width)
            box = _text_box(x, y, width + 4.0, high=1.0)
            fits = width + 2 * PORT_PAD[0] <= b.width
            if fits and not any(_overlaps(box, other) for other in inside):
                inside.append(box)
                out.append(
                    Text(x + dx, y + dy, text, SMALL_SIZE, colour, True, "middle", None, key)
                )
                continue
            x, y = _line_end_place(pts, at_start, width)
            taken.append(_text_box(x, y, width + 6.0))
            out.append(Text(x + dx, y + dy, text, SMALL_SIZE, colour, False, "middle", PAPER, key))
    return out


def drawing(
    diagram: Diagram,
    status: Mapping[str, LinkStatus] | None = None,
    subsystem: str | None = None,
    marks: ChangeMarks | None = None,
) -> Drawing:
    """The shapes of the drawing of the diagram, in canvas units, in drawing order: the title, the
    frames (outer first), the lines, the blocks, the line labels, the box connectors at the ends
    of the built lines, then the legend. `status`: the state of each interface (see the module);
    None draws the plan. `subsystem`: draw only that subsystem with its partners
    (`subsystem_view`); None draws the whole diagram. `marks`: the changes since a revision to
    mark (R73), with a legend line under the title; None (the default) marks nothing."""
    marked = _marked(diagram, marks)
    partners: Mapping[str, str] = {}
    if subsystem is not None:
        view = subsystem_view(diagram, subsystem)
        diagram, partners = view.diagram, view.partners
        boxes = auto_layout(diagram, {k: v for k, v in partners.items() if v})
    else:
        boxes = layout(diagram)
    diagram, status, folds = folded_view(diagram, status)
    lines = _lines(diagram, boxes)
    drawn = [boxes[n] for n in diagram.names() if n in boxes]  # not what a folded one holds
    xs = [b.x for b in drawn] + [b.x + b.width for b in drawn]
    ys = [b.y for b in drawn] + [b.y + b.height for b in drawn]
    for _, pts, _ in lines:
        xs += [p[0] for p in pts]
        ys += [p[1] for p in pts]
    if not xs:
        xs, ys = [0.0, BLOCK_W], [0.0, BLOCK_H]
    head = MARGIN + (TITLE_SIZE * 2 if diagram.title else 0.0)
    top = head + (MARK_ROW if marks is not None else 0.0)
    dx, dy = MARGIN - min(xs), top - min(ys)

    shapes: list[Shape] = []
    if diagram.title:
        shapes.append(Text(MARGIN, MARGIN + TITLE_SIZE / 2, diagram.title, TITLE_SIZE, bold=True))
    frames, heads = _frame_shapes(diagram, boxes, dx, dy, over_lines=subsystem is not None)
    shapes += frames
    shapes += _frame_marks(frames, marked)
    shapes += _line_shapes(lines, status or {}, dx, dy, diagram.types, marked)
    shapes += heads
    shapes += _block_shapes(diagram, boxes, dx, dy, partners, folds)
    shapes += _block_marks(diagram, boxes, dx, dy, marked)
    taken = [boxes[b.name] for b in diagram.blocks if b.name in boxes]
    placed = len(taken)
    taken += _kept_off([*frames, *heads], lines, dx, dy)
    named = len(taken)
    ends = _end_shapes(diagram, lines, status or {}, boxes, dx, dy, taken, partners)
    off = len(taken) > named  # a connector name on a line: the labels keep off it
    shapes += _label_shapes(
        lines,
        status or {},
        dx,
        dy,
        taken,
        least=off,
        types=diagram.types,
        blocks=placed,
        ceiling=min(ys),
        square=diagram.lines == RIGHT_ANGLE,
    )
    shapes += ends
    shapes, shift, right, low = _on_paper(shapes, bool(diagram.title))
    dx += shift
    width = max(max(xs) + dx + MARGIN, right)
    if marks is not None:  # under the title, where it stays (not moved by `_on_paper`)
        counted = _mark_counts(diagram, boxes, lines, marked)
        legend_row = _mark_legend(marks, counted, head + MARK_ROW / 2 - SMALL_SIZE * 0.3)
        shapes += legend_row
        width = max(width, max(_right(s) for s in legend_row) + MARGIN)
    height = max(max(ys) + dy + MARGIN, low)
    states = None
    if status is not None:
        states = {st.state for i, _, _ in lines if (st := status.get(i.id)) is not None}
    legend, height = _legend(
        diagram, {i.type for i, _, _ in lines}, height, states, subsystem, width - MARGIN
    )
    shapes += legend
    width = max(width, max((_right(s) for s in legend), default=0.0) + MARGIN)
    return Drawing(math.ceil(width), math.ceil(height), tuple(shapes), (dx, dy))


# ---- the marks of the changes since a revision (roadmap R73) ------------------------------------
def _marked(diagram: Diagram, marks: ChangeMarks | None) -> frozenset[str]:
    """The keys to mark: those of `marks`, and the box of a folded subsystem (R59) that holds a
    changed item or has a changed link to its inside (what it holds is not drawn)."""
    if marks is None:
        return frozenset()
    keys = set(marks.keys)
    for s in diagram.subsystems:
        if not s.folded or diagram.fold_of(s.name) is not None:
            continue
        inside = {b.name for b in diagram.blocks if s.name in diagram.path(b.name)}
        holds = {item_key("block", n) for n in inside}
        holds |= {
            item_key("subsystem", x.name)
            for x in diagram.subsystems
            if s.name in diagram.path(x.name)
        }
        holds |= {
            item_key("interface", i.id)
            for i in diagram.interfaces
            if i.from_block in inside or i.to_block in inside
        }
        if holds & keys:
            keys.add(item_key("block", s.name))
    return frozenset(keys)


def _outline(x: float, y: float, width: float, height: float, gap: float, key: str | None) -> Line:
    """The dashed outline of a changed block or frame, `gap` outside its box."""
    x0, y0, x1, y1 = x - gap, y - gap, x + width + gap, y + height + gap
    corners = ((x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0))
    return Line(corners, MARK, MARK_WIDTH, MARK_DASHES, key)


def _frame_marks(frames: Sequence[Shape], marked: Collection[str]) -> list[Shape]:
    """The outline of each frame of a changed subsystem, on its edge."""
    return [
        _outline(r.x, r.y, r.width, r.height, 0.0, r.key)
        for r in frames
        if isinstance(r, Rect) and r.key is not None and r.key in marked
    ]


def _block_marks(
    diagram: Diagram, boxes: Mapping[str, Box], dx: float, dy: float, marked: Collection[str]
) -> list[Shape]:
    """The outline of each changed block that the drawing shows (a folded box too)."""
    out: list[Shape] = []
    for block in diagram.blocks:
        key = item_key("block", block.name)
        if key in marked and block.name in boxes:
            b = boxes[block.name]
            out.append(_outline(b.x + dx, b.y + dy, b.width, b.height, MARK_GAP, key))
    return out


def _mark_counts(
    diagram: Diagram, boxes: Mapping[str, Box], lines: Lines, marked: Collection[str]
) -> tuple[int, int, int]:
    """How many marked subsystems (a folded box counts as one), blocks and links the drawing
    shows."""
    frames = sum(
        item_key("subsystem", s.name) in marked and s.name in boxes for s in diagram.subsystems
    )
    frames += sum(
        item_key("block", b.name) in marked and b.name in boxes
        for b in diagram.blocks
        if b.type == FOLDED
    )
    blocks = sum(
        item_key("block", b.name) in marked and b.name in boxes
        for b in diagram.blocks
        if b.type != FOLDED
    )
    links = sum(item_key("interface", i.id) in marked for i, _, _ in lines)
    return frames, blocks, links


def mark_legend_text(marks: ChangeMarks, counted: tuple[int, int, int]) -> str:
    """The words of the mark legend: what the outlines are, how many the drawing shows, what was
    removed (it cannot be drawn) and whether the title changed."""
    frames, blocks, links = counted
    parts = [
        _plural(n, one, many)
        for n, one, many in (
            (blocks, "block", "blocks"),
            (links, "link", "links"),
            (frames, "subsystem", "subsystems"),
        )
        if n
    ]
    if parts:
        text = f"Outlined: added or changed since {marks.rev} ({', '.join(parts)})"
    else:
        text = f"Nothing drawn here was added or changed since {marks.rev}"
    if marks.removed:
        names = list(marks.removed[:MARK_REMOVED])
        more = len(marks.removed) - len(names)
        text += SEP + "removed: " + ", ".join(names) + (f" and {more} more" if more else "")
    if marks.title:
        text += SEP + "title changed"
    return text


def _mark_legend(marks: ChangeMarks, counted: tuple[int, int, int], y: float) -> list[Shape]:
    """The mark legend: a small outlined box and band, then `mark_legend_text`."""
    return [
        Line(((MARGIN, y), (MARGIN + 30.0, y)), MARK_BAND[0], 2.0 + MARK_BAND[1]),
        _outline(MARGIN + 3.0, y - 5.0, 24.0, 10.0, 0.0, None),
        Text(MARGIN + 38.0, y, mark_legend_text(marks, counted), SMALL_SIZE, INK),
    ]


def _block_shapes(
    diagram: Diagram,
    boxes: Mapping[str, Box],
    dx: float,
    dy: float,
    partners: Mapping[str, str],
    folds: Mapping[str, Fold],
) -> list[Shape]:
    """The blocks of the drawing (a partner pale, a folded subsystem as its box)."""
    shapes: list[Shape] = []
    for block in diagram.blocks:
        if block.name not in boxes:
            continue
        bx = boxes[block.name]
        b = Box(bx.x + dx, bx.y + dy, bx.width, bx.height)
        if block.name in folds:
            shapes += _folded_shapes(block.name, b, folds[block.name])
            continue
        look = diagram.types.block_type(block.type)
        fill, stroke = look.fill, look.stroke
        key = item_key("block", block.name)
        cy = b.centre[1]
        models = _models_line(block, diagram.types)
        cx, pic, size = _face(block, b, diagram.types, partners.get(block.name, ""))
        if block.name in partners:
            shapes += _partner_shapes(block.name, b, fill, stroke, models, partners[block.name])
            if pic is not None:
                shapes = _with_picture(shapes, pic, b, size, cx, _pale(stroke), key)
            continue
        shapes.append(Rect(b.x, b.y, b.width, b.height, fill, stroke, 1.5, 6.0, key))
        if pic is not None:
            shapes.append(_icon_shape(pic, b.x + ICON_LEFT, cy - size / 2, size, stroke, key))
        shapes.append(Text(cx, cy - 8.0, block.name, NAME_SIZE, INK, True, "middle", key=key))
        shapes.append(Text(cx, cy + 11.0, models, SMALL_SIZE, MUTED, False, "middle", key=key))
    return shapes


def _kept_off(frames: Sequence[Shape], lines: Lines, dx: float, dy: float) -> list[Box]:
    """What the line labels keep off besides the blocks: the names of the subsystems and the
    jumps where two lines cross (a label on a crossing would hide which line jumps)."""
    out: list[Box] = []
    for t in frames:
        if isinstance(t, Text):
            wide = text_width(t.text, t.size)
            out.append(Box(t.x - dx, t.y - dy - t.size * 0.75, wide, t.size * 1.5))
    side = 2 * JUMP + 4.0
    for _, _, (x, y) in _crossings([pts for _, pts, _ in lines]):
        out.append(Box(x - side / 2, y - side / 2, side, side))
    return out


def _on_paper(shapes: list[Shape], title: bool) -> tuple[list[Shape], float, float, float]:
    """The shapes moved right so that no label of a line (a line that runs at the left edge
    of the drawing) is cut off, with how far they moved and where the labels end on the right
    and at the bottom (with half a margin). `title`: the first shape is the title, which stays
    where it is, above the legend."""
    labels = [
        (t.x - half, t.x + half, t.y + t.size)
        for t in shapes
        if isinstance(t, Text) and t.anchor == "middle"
        for half in (text_width(t.text, t.size) / 2 + 3.0,)
    ]
    shift = max(0.0, MARGIN / 2 - min((left for left, _, _ in labels), default=MARGIN))
    if shift:
        shapes = [t if n == 0 and title else _moved(t, shift) for n, t in enumerate(shapes)]
    right = max((r + shift + MARGIN / 2 for _, r, _ in labels), default=0.0)
    low = max((b + MARGIN / 2 for _, _, b in labels), default=0.0)
    return shapes, shift, right, low


def _moved(s: Shape, dx: float) -> Shape:
    """The shape `dx` further right."""
    if isinstance(s, Line):
        return replace(s, points=tuple((x + dx, y) for x, y in s.points))
    if isinstance(s, Icon):
        strokes = tuple(tuple((round(x + dx, 2), y) for x, y in st) for st in s.strokes)
        return replace(s, x=s.x + dx, strokes=strokes)
    return replace(s, x=s.x + dx)


def _frame_shapes(
    diagram: Diagram, boxes: Mapping[str, Box], dx: float, dy: float, over_lines: bool
) -> tuple[list[Shape], list[Shape]]:
    """The subsystem frames (outer first) with their names, and the names to draw after the
    lines: with `over_lines` (a subsystem view) each name gets the fill of its frame as its back
    and goes over the lines that enter the frame; else it is drawn with its frame."""
    frames: list[Shape] = []
    heads: list[Shape] = []
    for depth, item in diagram.walk():
        if isinstance(item, Subsystem) and item.name in boxes:
            b = boxes[item.name]
            x0, y0 = b.x + dx, b.y + dy
            key = item_key("subsystem", item.name)
            fill = FRAME_FILLS[depth % 2]
            frames.append(Rect(x0, y0, b.width, b.height, fill, FRAME_STROKE, 1.0, 8.0, key))
            x, y = x0 + FRAME_PAD / 1.5, y0 + FRAME_HEAD / 2
            if over_lines:
                heads.append(Text(x, y, item.name, FRAME_SIZE, MUTED, True, back=fill, key=key))
            else:
                frames.append(Text(x, y, item.name, FRAME_SIZE, MUTED, True, key=key))
    return frames, heads


def _partner_shapes(
    name: str, b: Box, fill: str, stroke: str, models: str, note: str
) -> list[Shape]:
    """A partner block of a subsystem view: pale, with the name of its own subsystem (`note`)
    above its name."""
    key = item_key("block", name)
    cx, cy = b.centre
    out: list[Shape] = [
        Rect(b.x, b.y, b.width, b.height, _pale(fill), _pale(stroke), 1.5, 6.0, key)
    ]
    if note:
        out.append(Text(cx, cy - 15.0, note, SMALL_SIZE, PARTNER_INK, False, "middle", key=key))
        out.append(Text(cx, cy + 1.0, name, NAME_SIZE, PARTNER_INK, True, "middle", key=key))
        out.append(Text(cx, cy + 17.0, models, SMALL_SIZE, PARTNER_INK, False, "middle", key=key))
    else:
        out.append(Text(cx, cy - 8.0, name, NAME_SIZE, PARTNER_INK, True, "middle", key=key))
        out.append(Text(cx, cy + 11.0, models, SMALL_SIZE, PARTNER_INK, False, "middle", key=key))
    return out


def _with_picture(
    shapes: list[Shape], pic: Picture, b: Box, size: float, cx: float, colour: str, key: str
) -> list[Shape]:
    """`shapes` with the texts of the block `key` moved to `cx` and its picture in front."""
    out = [
        replace(t, x=cx) if isinstance(t, Text) and t.key == key and t.anchor == "middle" else t
        for t in shapes
    ]
    out.append(_icon_shape(pic, b.x + ICON_LEFT, b.centre[1] - size / 2, size, colour, key))
    return out


def _fold_legend(y: float) -> list[Shape]:
    """The legend row of a folded subsystem (R59): a small pile of two boxes."""
    return [
        Rect(MARGIN + 3.0, y - 4.0, 19.0, 11.0, FRAME_FILLS[1], FRAME_STROKE, 1.0, 3.0),
        Rect(MARGIN, y - 7.0, 19.0, 11.0, FRAME_FILLS[0], FRAME_STROKE, 1.5, 3.0),
        Text(MARGIN + 28.0, y, FOLD_LEGEND, SMALL_SIZE, INK),
    ]


def _right(s: Shape) -> float:
    if isinstance(s, Rect):
        return s.x + s.width
    if isinstance(s, Icon):
        return s.x + s.size
    if isinstance(s, Line):
        return max(p[0] for p in s.points)
    return s.x + text_width(s.text, s.size)


def _legend(
    diagram: Diagram,
    drawn: set[str],
    top: float,
    states: set[str] | None = None,
    subsystem: str | None = None,
    right: float = math.inf,
) -> tuple[list[Shape], float]:
    """The legend of the block types and of the interface types `drawn` (the types of the lines
    of the drawing), below it; then the link states `states` when the drawing shows them; then,
    in a subsystem view, what a pale block is. A row of block types that would run past `right`
    (the right edge of the drawing) goes on in a new row (many own types with pictures)."""
    types = diagram.types
    used = list(dict.fromkeys(b.type for b in diagram.blocks if b.type != FOLDED))
    folded = any(b.type == FOLDED for b in diagram.blocks)
    kinds = [t.key for t in types.offered_block_types(used) if t.key in used]
    lines = [t.key for t in types.offered_interface_types(sorted(drawn)) if t.key in drawn]
    if not kinds and not lines and not folded:
        return [], top
    shapes: list[Shape] = []
    y = top + SMALL_SIZE
    x = MARGIN
    for t in kinds:
        look = types.block_type(t)
        fill, stroke = look.fill, look.stroke
        pic = type_picture(types, t)
        wide = 28.0 + (LEGEND_ICON + 4.0 if pic is not None else 0.0)
        wide += text_width(look.name, SMALL_SIZE)
        if x > MARGIN and x + wide > right:
            y += 22.0
            x = MARGIN
        shapes.append(Rect(x, y - 7.0, 22.0, 14.0, fill, stroke, 1.5, 3.0))
        if pic is not None:  # the picture of the type after its colour (R36)
            half = LEGEND_ICON / 2
            shapes.append(_icon_shape(pic, x + 28.0, y - half, LEGEND_ICON, stroke))
            x += LEGEND_ICON + 4.0
        name = look.name
        shapes.append(Text(x + 28.0, y, name, SMALL_SIZE, INK))
        x += 28.0 + text_width(name, SMALL_SIZE) + 20.0
    if kinds and lines:
        y += 22.0
        x = MARGIN
    for t in lines:
        colour, width, dashes = _line_look(types, t)
        shapes.append(Line(((x, y), (x + 36.0, y)), colour, width, dashes))
        name = types.interface_type(t).name
        shapes.append(Text(x + 42.0, y, name, SMALL_SIZE, INK))
        x += 42.0 + text_width(name, SMALL_SIZE) + 20.0
    shown = [s for s in STATE_STYLE if states and s in states]
    if shown:
        y += 22.0
        x = MARGIN
    for s in shown:
        tint, thick, pattern, _ = STATE_STYLE[s]
        shapes.append(Line(((x, y), (x + 36.0, y)), tint or INK, thick or 2.0, pattern))
        name = STATE_NAMES[s]
        shapes.append(Text(x + 42.0, y, name, SMALL_SIZE, INK))
        x += 42.0 + text_width(name, SMALL_SIZE) + 20.0
    if folded:
        y += 22.0 if shapes else 0.0  # below the rows above, if any
        shapes += _fold_legend(y)
    if subsystem is not None:
        y += 22.0
        fill, stroke = BLOCK_STYLE["flight"]
        shapes.append(Rect(MARGIN, y - 7.0, 22.0, 14.0, _pale(fill), _pale(stroke), 1.5, 3.0))
        text = PARTNER_LEGEND.format(subsystem=subsystem)
        shapes.append(Text(MARGIN + 28.0, y, text, SMALL_SIZE, INK))
    return shapes, y + 7.0 + MARGIN


# ---- SVG ----------------------------------------------------------------------------------------
def _n(v: float) -> str:
    return f"{v:.1f}".rstrip("0").rstrip(".")


def _esc(text: str) -> str:
    return html.escape(text, quote=True)


def svg(
    diagram: Diagram,
    status: Mapping[str, LinkStatus] | None = None,
    subsystem: str | None = None,
    marks: ChangeMarks | None = None,
) -> str:
    """The drawing as an SVG document (`status`, `subsystem`, `marks`: see `drawing`)."""
    d = drawing(diagram, status, subsystem, marks)
    if subsystem is not None:
        diagram = subsystem_view(diagram, subsystem).diagram
    out = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{_n(d.width)}" height="{_n(d.height)}" '
        f'viewBox="0 0 {_n(d.width)} {_n(d.height)}" '
        "font-family=\"Inter, 'DejaVu Sans', Arial, sans-serif\">",
        f"<title>{_esc(diagram.title or 'Block diagram')}</title>",
        f'<rect width="100%" height="100%" fill="{PAPER}"/>',
    ]
    for s in d.shapes:
        if isinstance(s, Rect):
            out.append(
                f'<rect x="{_n(s.x)}" y="{_n(s.y)}" width="{_n(s.width)}" height="{_n(s.height)}" '
                f'rx="{_n(s.radius)}" fill="{s.fill}" stroke="{s.stroke}" '
                f'stroke-width="{_n(s.stroke_width)}"/>'
            )
        elif isinstance(s, Icon):
            path = " ".join("M" + " L".join(f"{_n(x)},{_n(y)}" for x, y in st) for st in s.strokes)
            fill = s.colour if s.filled else "none"
            out.append(
                f'<path d="{path}" fill="{fill}" stroke="{s.colour}" stroke-width="{_n(s.width)}" '
                'stroke-linecap="round" stroke-linejoin="round"/>'
            )
        elif isinstance(s, Line):
            pts = " ".join(f"{_n(x)},{_n(y)}" for x, y in s.points)
            dash = f' stroke-dasharray="{" ".join(_n(v) for v in s.dashes)}"' if s.dashes else ""
            out.append(
                f'<polyline points="{pts}" fill="none" stroke="{s.colour}" '
                f'stroke-width="{_n(s.width)}"{dash}/>'
            )
        else:
            if s.back is not None:
                w = text_width(s.text, s.size) + 6.0
                x0 = s.x - w / 2 if s.anchor == "middle" else s.x - 3.0
                out.append(
                    f'<rect x="{_n(x0)}" y="{_n(s.y - s.size * 0.75)}" width="{_n(w)}" '
                    f'height="{_n(s.size * 1.5)}" fill="{s.back}" fill-opacity="0.9"/>'
                )
            weight = ' font-weight="bold"' if s.bold else ""
            out.append(
                f'<text x="{_n(s.x)}" y="{_n(s.y)}" font-size="{_n(s.size)}" fill="{s.colour}" '
                f'text-anchor="{s.anchor}" dominant-baseline="central"{weight}>'
                f"{_esc(s.text)}</text>"
            )
    out.append("</svg>")
    return "\n".join(out) + "\n"


# ---- PNG ----------------------------------------------------------------------------------------
def _dashed(
    points: Sequence[tuple[float, float]], dashes: Sequence[float]
) -> list[tuple[tuple[float, float], tuple[float, float]]]:
    """The drawn pieces of a dashed polyline."""
    pieces: list[tuple[tuple[float, float], tuple[float, float]]] = []
    k, left, on = 0, dashes[0], True
    for p, q in zip(points, points[1:], strict=False):
        length = math.dist(p, q)
        pos = 0.0
        while pos < length:
            step = min(left, length - pos)
            if on:
                a, b = pos / length, (pos + step) / length
                pieces.append(
                    (
                        (p[0] + (q[0] - p[0]) * a, p[1] + (q[1] - p[1]) * a),
                        (p[0] + (q[0] - p[0]) * b, p[1] + (q[1] - p[1]) * b),
                    )
                )
            pos += step
            left -= step
            if left <= 1e-9:
                k = (k + 1) % len(dashes)
                left, on = dashes[k], not on
    return pieces


def _png_icon(draw: ImageDraw.ImageDraw, s: Icon, scale: float) -> None:
    """A picture in the PNG: solid shapes, or lines with round ends and joins."""
    w = max(1, round(s.width * scale))
    for st in s.strokes:
        pts = [(x * scale, y * scale) for x, y in st]
        if s.filled:
            draw.polygon(pts, fill=s.colour)
            continue
        draw.line(pts, fill=s.colour, width=w, joint="curve")
        r = w / 2
        for x, y in (pts[0], pts[-1]):
            draw.ellipse((x - r, y - r, x + r, y + r), fill=s.colour)


def png(
    diagram: Diagram,
    scale: int = PNG_SCALE,
    status: Mapping[str, LinkStatus] | None = None,
    subsystem: str | None = None,
    marks: ChangeMarks | None = None,
) -> bytes:
    """The drawing as PNG bytes, `scale` pixels per canvas unit (`status`, `subsystem`,
    `marks`: see `drawing`)."""
    buf = io.BytesIO()
    raster(drawing(diagram, status, subsystem, marks), scale).save(buf, format="PNG")
    return buf.getvalue()


def raster(d: Drawing, scale: float) -> Image.Image:
    """The shapes of a drawing painted on an RGB image, `scale` pixels per canvas unit (the PNG,
    and the page of the PDF at its own scale)."""
    image = Image.new("RGB", (int(d.width * scale), int(d.height * scale)), PAPER)
    draw = ImageDraw.Draw(image)

    def xy(p: tuple[float, float]) -> tuple[float, float]:
        return p[0] * scale, p[1] * scale

    for s in d.shapes:
        if isinstance(s, Rect):
            draw.rounded_rectangle(
                (s.x * scale, s.y * scale, (s.x + s.width) * scale, (s.y + s.height) * scale),
                radius=s.radius * scale,
                fill=s.fill,
                outline=s.stroke,
                width=max(1, round(s.stroke_width * scale)),
            )
        elif isinstance(s, Icon):
            _png_icon(draw, s, scale)
        elif isinstance(s, Line):
            w = max(1, round(s.width * scale))
            if s.dashes:
                for a, b in _dashed(s.points, s.dashes):
                    draw.line((xy(a), xy(b)), fill=s.colour, width=w)
            else:
                draw.line([xy(p) for p in s.points], fill=s.colour, width=w, joint="curve")
        else:
            font = _font(s.size * scale)
            anchor = "mm" if s.anchor == "middle" else "lm"
            if s.back is not None:
                left, top, right, bottom = draw.textbbox(xy((s.x, s.y)), s.text, font, anchor)
                pad = 3 * scale
                draw.rectangle((left - pad, top - pad, right + pad, bottom + pad), fill=s.back)
            # Pillow's font has no bold face: a thin outline (1 pixel in the PNG)
            stroke = max(1, round(scale / 2)) if s.bold else 0
            draw.text(
                xy((s.x, s.y)),
                s.text,
                fill=s.colour,
                font=font,
                anchor=anchor,
                stroke_width=stroke,
                stroke_fill=s.colour,
            )
    return image


def write_drawing(
    diagram: Diagram,
    path: str | Path,
    status: Mapping[str, LinkStatus] | None = None,
    subsystem: str | None = None,
    paper: str = DEFAULT_PAPER,
    marks: ChangeMarks | None = None,
) -> Path:
    """Write the drawing to `path`; its suffix (`.svg`, `.png` or `.pdf`) chooses the format
    (`status`, `subsystem`, `marks`: see `drawing`; `paper`: the sheet of a PDF, see
    `write_pdf`, which also gives the height of the smallest text)."""
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix == ".svg":
        atomic_write(path, svg(diagram, status, subsystem, marks), backup=False)
    elif suffix == ".png":
        data = png(diagram, status=status, subsystem=subsystem, marks=marks)
        atomic_write_bytes(path, data, backup=False)
    elif suffix == ".pdf":
        write_pdf(diagram, path, status, subsystem, paper, marks=marks)
    else:
        raise ValueError(f"{path.name}: give a file .svg, .png or .pdf for the drawing.")
    return path


# ---- the PDF (roadmap R63) ----------------------------------------------------------------------
# One landscape page for a review: the title line (project, file, Git revision, date) at the top,
# under it the drawing, fitted to the sheet and painted by `raster` (Pillow) at 300 dpi. It is a
# picture in a PDF (lossless, Flate), so nothing new is needed and nothing leaves the computer.


@dataclass(frozen=True)
class PdfPage:
    """A written PDF: where, on which sheet, and how high its smallest text is printed."""

    path: Path
    paper: str
    text_mm: float  # the smallest text of the drawing (a connector or line label), in mm


def page_heading(
    folder: str | Path,
    subsystem: str | None = None,
    today: date | None = None,
    revision: str | None | bool = True,
) -> str:
    """The title line of a PDF of the block diagram of `folder`: the project (the folder name),
    the file (and the subsystem), the Git revision of the file (`hds.git_show.git_revision`;
    "not in Git" without one) and the date. `revision`: True reads it from Git; a text or None
    gives it (the tests)."""
    folder = Path(folder)
    if revision is True:
        revision = git_revision(folder / FILE_NAME)
    what = FILE_NAME if subsystem is None else f"{FILE_NAME}, subsystem {subsystem}"
    rev = f"Git {revision}" if revision else "not in Git"
    day = (today or date.today()).isoformat()
    name = folder.resolve().name or str(folder)
    return SEP.join((f"Project {name}", what, rev, day))


def folded_note(diagram: Diagram, subsystem: str | None = None) -> str:
    """`folded: AOCS, Power` for the subsystems drawn folded on the page (those that no
    folded subsystem holds; in a subsystem picture those inside it), "" for none: a review
    board sees that units and links are not on the page (HF4-24)."""
    names = [
        s.name
        for s in diagram.subsystems
        if s.folded
        and diagram.fold_of(s.name) is None
        and (subsystem is None or subsystem in diagram.path(s.name))
    ]
    return f"folded: {', '.join(names)}" if names else ""


def _with_folds(heading: str, diagram: Diagram, subsystem: str | None) -> str:
    note = folded_note(diagram, subsystem)
    return SEP.join(x for x in (heading, note) if x)


def _mm(v: float) -> int:
    """`v` millimetres in pixels at PDF_DPI."""
    return round(v / 25.4 * PDF_DPI)


def pdf_page(
    diagram: Diagram,
    status: Mapping[str, LinkStatus] | None = None,
    subsystem: str | None = None,
    paper: str = DEFAULT_PAPER,
    heading: str = "",
    marks: ChangeMarks | None = None,
) -> tuple[Image.Image, float]:
    """The page of the PDF as an image at PDF_DPI, and the height of its smallest text in mm.
    `paper`: a key of PAPERS (landscape); `heading`: the title line (`page_heading`); `marks`:
    see `drawing` (the title line then says which revision the marks compare with)."""
    if marks is not None and heading:
        heading += SEP + f"changes since {marks.rev} marked"
    if paper not in PAPERS:
        raise ValueError(f"{paper}: the paper is one of {', '.join(PAPERS)}.")
    w_mm, h_mm = PAPERS[paper]
    page = Image.new("RGB", (_mm(w_mm), _mm(h_mm)), PAPER)
    margin = _mm(PAGE_MARGIN)
    top = margin
    if heading:
        draw = ImageDraw.Draw(page)
        size = float(_mm(HEADING_MM))
        room = page.width - 2 * margin
        size = min(size, size * room / max(1.0, float(_font(size).getlength(heading))))
        draw.text((margin, top), heading, fill=MUTED, font=_font(size), anchor="lt")
        top += round(size * 1.3)
        draw.line((margin, top, page.width - margin, top), fill=FRAME_STROKE, width=_mm(0.25))
        top += _mm(HEADING_GAP)
    d = drawing(diagram, status, subsystem, marks)
    room_w, room_h = page.width - 2 * margin, page.height - top - margin
    scale = min(room_w / d.width, room_h / d.height, MAX_ENLARGE * PDF_DPI / 96)
    picture = raster(d, scale)
    page.paste(picture, (margin + (room_w - picture.width) // 2, top))
    smallest = min((t.size for t in d.shapes if isinstance(t, Text)), default=SMALL_SIZE)
    return page, smallest * scale / PDF_DPI * 25.4


def pdf(
    diagram: Diagram,
    status: Mapping[str, LinkStatus] | None = None,
    subsystem: str | None = None,
    paper: str = DEFAULT_PAPER,
    heading: str = "",
    marks: ChangeMarks | None = None,
) -> bytes:
    """The PDF bytes of one page (`pdf_page`). The same diagram and title line always give the
    same bytes: the file holds no date of its own (the date is in the title line). The title
    line names the folded subsystems (`folded_note`, HF4-24)."""
    heading = _with_folds(heading, diagram, subsystem)
    page, _ = pdf_page(diagram, status, subsystem, paper, heading, marks)
    return _pdf_bytes(page, heading or (diagram.title or FILE_NAME))


def write_pdf(
    diagram: Diagram,
    path: str | Path,
    status: Mapping[str, LinkStatus] | None = None,
    subsystem: str | None = None,
    paper: str = DEFAULT_PAPER,
    heading: str | None = None,
    marks: ChangeMarks | None = None,
) -> PdfPage:
    """Write the PDF to `path`. `heading`: the title line; None makes it for the folder of
    `path`'s diagram (`page_heading` of the folder of `path`); `marks`: see `drawing`. The title
    line names the folded subsystems (`folded_note`, HF4-24)."""
    path = Path(path)
    if heading is None:
        heading = page_heading(path.parent, subsystem)
    heading = _with_folds(heading, diagram, subsystem)
    page, text_mm = pdf_page(diagram, status, subsystem, paper, heading, marks)
    atomic_write_bytes(path, _pdf_bytes(page, heading), backup=False)
    return PdfPage(path, paper, text_mm)


def _pdf_text(text: str) -> bytes:
    """A PDF text string (UTF-16 with its byte order mark, in hex): any character fits."""
    return b"<FEFF" + text.encode("utf-16-be").hex().upper().encode() + b">"


def _pdf_bytes(image: Image.Image, title: str) -> bytes:
    """A PDF of one page that shows `image` at PDF_DPI (Flate, lossless), with `title` in its
    document information."""
    w_pt, h_pt = (f"{v * 72 / PDF_DPI:.2f}" for v in image.size)
    data = zlib.compress(image.tobytes(), 6)
    content = f"q {w_pt} 0 0 {h_pt} 0 0 cm /Im0 Do Q".encode()
    image_head = (
        f"<< /Type /XObject /Subtype /Image /Width {image.width} /Height {image.height} "
        f"/ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /FlateDecode /Length {len(data)} >>"
    )
    info = b"<< /Title %s /Creator %s >>" % (_pdf_text(title), _pdf_text("Harness Design Studio"))
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {w_pt} {h_pt}] "
        f"/Resources << /XObject << /Im0 4 0 R >> >> /Contents 5 0 R >>".encode(),
        image_head.encode() + b"\nstream\n" + data + b"\nendstream",
        f"<< /Length {len(content)} >>".encode() + b"\nstream\n" + content + b"\nendstream",
        info,
    ]
    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for n, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{n} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    count = len(objects) + 1
    out += f"xref\n0 {count}\n0000000000 65535 f \n".encode()
    out += "".join(f"{at:010d} 00000 n \n" for at in offsets).encode()
    out += (
        f"trailer\n<< /Size {count} /Root 1 0 R /Info {len(objects)} 0 R >>\n"
        f"startxref\n{xref}\n%%EOF\n"
    ).encode()
    return bytes(out)


# ---- the list -----------------------------------------------------------------------------------
LIST_COLUMNS = (
    "ID",
    "From",
    "From type",
    "From subsystem",
    "To",
    "To type",
    "To subsystem",
    "Interface",
    "Interface type",
    "Harness per model",
    "Requirements",
    "Notes",
)
# mm, in the .ods
LIST_WIDTHS = (18.0, 40.0, 20.0, 40.0, 40.0, 20.0, 40.0, 50.0, 22.0, 30.0, 40.0, 60.0)
ANY_MODEL = "one, of any kind"  # a link to an EGSE, GSE or facility block


def _where(diagram: Diagram, name: str) -> str:
    return " > ".join(diagram.path(name))


def _type_of(diagram: Diagram, name: str) -> str:
    b = diagram.block(name)
    return diagram.types.block_type(b.type).name if b is not None else ""


def models_text(diagram: Diagram, interface: Interface) -> str:
    """The harnesses that the interface needs: one per model, or one of any kind."""
    need = diagram.needed_models(interface)
    if need is None:
        return ANY_MODEL
    return ", ".join(need) if need else "none: no model in common"


def reqs_text(reqs: Sequence[str]) -> str:
    """The requirement IDs of a block or an interface as one cell: `REQ-1, REQ-2`."""
    return ", ".join(reqs)


FIELD_WIDTH = 30.0  # mm, a column of an own field in the .ods (R48)
BLOCK_FIELD_HEAD = ("Block", "Type", "Subsystem")
SUM_HEAD = ("Subsystem",)
WHOLE = "whole diagram"  # the row of the sums over every block


def list_columns(diagram: Diagram) -> tuple[str, ...]:
    """The columns of the list: `LIST_COLUMNS`, then one per own field of the interfaces (R48:
    `Data rate [Mbit/s]`), so that a diagram without fields keeps the columns it had."""
    return (*LIST_COLUMNS, *(f.label for f in diagram.field_columns("interface")))


def field_cells(diagram: Diagram, item: Block | Interface, kind: str) -> tuple[str, ...]:
    """The cells of the own fields of `item` under the columns of `kind` (`field_columns`)."""
    return tuple(
        value_text(diagram.column_value(item, c), c.unit) for c in diagram.field_columns(kind)
    )


def block_field_columns(diagram: Diagram) -> tuple[str, ...]:
    return (*BLOCK_FIELD_HEAD, *(f.label for f in diagram.field_columns("block")))


def block_field_rows(diagram: Diagram) -> list[tuple[str, ...]]:
    """One row per block (in the order of the file): its name, type, subsystem path and the
    values of its own fields ("" for no value)."""
    return [
        (
            b.name,
            diagram.types.block_type(b.type).name,
            _where(diagram, b.name),
            *field_cells(diagram, b, "block"),
        )
        for b in diagram.blocks
    ]


def sum_columns(diagram: Diagram) -> tuple[str, ...]:
    return (*SUM_HEAD, *(s.label for s in diagram.field_sums()))


def sum_rows(diagram: Diagram) -> list[tuple[str, ...]]:
    """The sums of the number fields with `sum: true`: one row per subsystem (its path, in the
    order of the file), then the whole diagram. Empty when no type adds a field up."""
    heads = diagram.field_sums()
    if not heads:
        return []

    def row(name: str, subsystem: str | None) -> tuple[str, ...]:
        got = {(s.name, s.unit): s.text for s in diagram.field_sums(subsystem)}
        return (name, *(got.get((h.name, h.unit), "") for h in heads))

    rows = [row(" > ".join((*diagram.path(s.name), s.name)), s.name) for s in diagram.subsystems]
    return [*rows, row(WHOLE, None)]


def sums_text(diagram: Diagram, subsystem: str | None) -> str:
    """The sums of a subsystem in one line: `Power at least 25 W; Mass 3.2 kg` ("" for none)."""
    return "; ".join(f"{s.name} {s.text}" for s in diagram.field_sums(subsystem))


def link_sum_text(s: FieldSum, block: str = "") -> str:
    """One sum over the links of a block (R60): `at least 30.7 W over 5 links`, with the
    direction the links are drawn in first when `block` is given (HF4-11): `from PCDU at least
    30.7 W over 5 links`."""
    text = f"{s.text} over {_count(s.count, 'link')}"
    return f"{s.direction} {block} {text}" if block and s.direction else text


def _link_sums_by_field(diagram: Diagram, block: str) -> dict[tuple[str, str], str]:
    """(field name, unit) -> the sums over the links of `block` in one text, the links drawn
    from it and those drawn to it: `from PCDU 30.7 W over 5 links; to PCDU 100 W over 2 links`."""
    out: dict[tuple[str, str], list[str]] = {}
    for s in diagram.link_sums(block):
        out.setdefault((s.name, s.unit), []).append(link_sum_text(s, block))
    return {k: "; ".join(v) for k, v in out.items()}


def link_sums_lines(diagram: Diagram, block: str) -> list[str]:
    """The sums over the links of `block`, one line per field, split by the drawn direction:
    `Power: from PCDU 30.7 W over 5 links; to PCDU 100 W over 2 links` (none when no interface
    type of its links adds a field up)."""
    names = {(s.name, s.unit): s.name for s in diagram.link_sums(block)}
    return [f"{names[k]}: {text}" for k, text in _link_sums_by_field(diagram, block).items()]


def link_sum_heads(diagram: Diagram) -> list[tuple[str, str]]:
    """The fields added up over the links of the blocks (name, unit), each once, in the order
    in which the blocks of the file first have them."""
    return list(
        dict.fromkeys((s.name, s.unit) for b in diagram.blocks for s in diagram.link_sums(b.name))
    )


def link_sum_columns(diagram: Diagram) -> tuple[str, ...]:
    labels = (f"{n} [{u}]" if u else n for n, u in link_sum_heads(diagram))
    return (*BLOCK_FIELD_HEAD, *labels)


def link_sum_rows(diagram: Diagram) -> list[tuple[str, ...]]:
    """The sheet *Link sums* (R60): one row per block that has a link with a field added up
    (in the order of the file): its name, type, subsystem path, then per field the sums over its
    links by the drawn direction (`from PCDU 30.7 W over 5 links; to PCDU 100 W over 2 links`,
    "" when none of its links has the field; HF4-11)."""
    heads = link_sum_heads(diagram)
    rows: list[tuple[str, ...]] = []
    for b in diagram.blocks:
        got = _link_sums_by_field(diagram, b.name)
        if got:
            rows.append(
                (
                    b.name,
                    diagram.types.block_type(b.type).name,
                    _where(diagram, b.name),
                    *(got.get(h, "") for h in heads),
                )
            )
    return rows


def _fields_line(diagram: Diagram, item: Block | Interface) -> str:
    """The own fields of an item in a line of the text list: `Power 12.5 W, Part number OBC-1`."""
    units = {f.name: f.unit for f in diagram.fields_of(item)}
    return ", ".join(f"{k} {value_text(v, units.get(k, ''))}" for k, v in item.fields)


def field_sheets(diagram: Diagram, title: str) -> list[Sheet]:
    """The sheets of the own fields (R48): *Block fields*, *Interface fields*, *Field sums* and
    *Link sums* (R60), each only when the diagram has such a column. The list and the project
    report write them."""
    out: list[Sheet] = []
    if diagram.field_columns("block"):
        head = block_field_columns(diagram)
        widths = (40.0, 25.0, 40.0, *(FIELD_WIDTH,) * (len(head) - 3))
        out.append(table_sheet(title, "Block fields", head, block_field_rows(diagram), widths))
    if diagram.field_columns("interface"):
        cols = diagram.field_columns("interface")
        head = ("ID", "From", "To", "Interface", "Interface type", *(f.label for f in cols))
        rows = [
            (i.id, i.from_block, i.to_block, i.name or "", i.type,
             *field_cells(diagram, i, "interface"))
            for i in diagram.interfaces
        ]  # fmt: skip
        widths = (18.0, 35.0, 35.0, 45.0, 22.0, *(FIELD_WIDTH,) * len(cols))
        out.append(table_sheet(title, "Interface fields", head, rows, widths))
    if diagram.field_sums():
        head = sum_columns(diagram)
        widths = (50.0, *(FIELD_WIDTH + 10,) * (len(head) - 1))
        out.append(table_sheet(title, "Field sums", head, sum_rows(diagram), widths))
    links = link_sum_rows(diagram)
    if links:
        head = link_sum_columns(diagram)
        widths = (40.0, 25.0, 40.0, *(FIELD_WIDTH + 20,) * (len(head) - 3))
        out.append(table_sheet(title, "Link sums", head, links, widths))
    return out


def list_rows(diagram: Diagram) -> list[tuple[str, ...]]:
    """One row per interface (in the order of the file), then one row per block that has no
    interface (with only its From cells and its requirement IDs). The column Requirements of an
    interface row holds the IDs of the interface; those of a block are in the text and the JSON
    list. The columns of the own fields of the interfaces follow (`list_columns`)."""
    rows: list[tuple[str, ...]] = []
    n_fields = len(diagram.field_columns("interface"))
    for i in diagram.interfaces:
        rows.append(
            (
                i.id,
                i.from_block,
                _type_of(diagram, i.from_block),
                _where(diagram, i.from_block),
                i.to_block,
                _type_of(diagram, i.to_block),
                _where(diagram, i.to_block),
                i.name or "",
                i.type,
                models_text(diagram, i),
                reqs_text(i.reqs),
                i.notes or "",
                *field_cells(diagram, i, "interface"),
            )
        )
    for b in diagram.blocks:
        if not diagram.interfaces_of(b.name):
            rows.append(
                (
                    "",
                    b.name,
                    diagram.types.block_type(b.type).name,
                    _where(diagram, b.name),
                    "",
                    "",
                    "",
                    "",
                    "",
                    "",
                    reqs_text(b.reqs),
                    "",
                    *("",) * n_fields,
                )
            )
    return rows


def _count(n: int, word: str) -> str:
    return f"{n} {word}" if n == 1 else f"{n} {word}s"


def list_text(diagram: Diagram) -> str:
    """The blocks as an outline (with their type, models and interfaces), then the interfaces."""
    out: list[str] = []
    if diagram.title:
        out += [diagram.title, ""]
    out.append(f"Blocks ({len(diagram.blocks)}) and subsystems ({len(diagram.subsystems)}):")
    for depth, item in diagram.walk():
        pad = "  " * (depth + 1)
        if isinstance(item, Subsystem):
            sums = sums_text(diagram, item.name)
            out.append(f"{pad}[{item.name}]" + (f" ({sums})" if sums else ""))
            continue
        parts = [diagram.types.block_type(item.type).name]
        if diagram.has_models(item):
            parts.append(", ".join(item.models) if item.models else "models: to fill in")
        if item.library:
            parts.append(f"library {item.library}")
        if item.reqs:
            parts.append(f"requirements {reqs_text(item.reqs)}")
        if item.fields:
            parts.append(_fields_line(diagram, item))
        link_sums = link_sums_lines(diagram, item.name)
        if link_sums:
            parts.append(f"link sums {', '.join(link_sums)}")
        n_if, n_partners = len(diagram.interfaces_of(item.name)), len(diagram.partners(item.name))
        parts.append(f"{_count(n_if, 'interface')}, {_count(n_partners, 'partner')}")
        out.append(f"{pad}{item.name} ({'; '.join(parts)})")
    out += ["", f"Interfaces ({len(diagram.interfaces)}):"]
    for i in diagram.interfaces:
        name = i.name or "(no name)"
        reqs = f"; requirements {reqs_text(i.reqs)}" if i.reqs else ""
        fields = f"; {_fields_line(diagram, i)}" if i.fields else ""
        out.append(
            f"  {i.id}  {i.from_block} - {i.to_block}: {name} ({i.type}; harness per model: "
            f"{models_text(diagram, i)}{reqs}{fields})"
        )
    sums = sums_text(diagram, None)
    if sums:
        out += ["", f"Sums of the {WHOLE}: {sums}"]
    return "\n".join(out) + "\n"


def list_csv(diagram: Diagram) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(list_columns(diagram))
    w.writerows(list_rows(diagram))
    return buf.getvalue()


def list_ods(diagram: Diagram) -> bytes:
    """The list as `.ods`: the sheet *Interfaces*, then the sheets of the own fields
    (`field_sheets`) when the diagram has some."""
    title = f"{diagram.title or 'Block diagram'}: interfaces"
    cols = list_columns(diagram)
    widths = (*LIST_WIDTHS, *(FIELD_WIDTH,) * (len(cols) - len(LIST_COLUMNS)))
    first = table_sheet(title, "Interfaces", cols, list_rows(diagram), widths)
    return tables_ods(title, [first, *field_sheets(diagram, title)])


def list_data(diagram: Diagram) -> dict[str, Any]:
    """The list as data for JSON (`LIST_FORMAT`; `docs/BLOCKS_FORMAT.md`)."""
    return {
        "format": LIST_FORMAT,
        "version": LIST_VERSION,
        "file": FILE_NAME,
        "title": diagram.title,
        "subsystems": [
            {
                "name": s.name,
                "parent": s.parent,
                "path": list(diagram.path(s.name)),
                "notes": s.notes,
                "sums": [x.to_dict() for x in diagram.field_sums(s.name)],
            }
            for s in diagram.subsystems
        ],
        "blocks": [
            {
                "name": b.name,
                "type": b.type,
                "models": list(b.models),
                "subsystem": b.subsystem,
                "path": list(diagram.path(b.name)),
                "library": b.library,
                "reqs": list(b.reqs),
                "fields": fields_to_dict(b.fields),
                "notes": b.notes,
                "interfaces": [i.id for i in diagram.interfaces_of(b.name)],
                "partners": list(diagram.partners(b.name)),
                "link_sums": [
                    {**x.to_dict(), "links": x.count, "direction": x.direction}
                    for x in diagram.link_sums(b.name)
                ],
            }
            for b in diagram.blocks
        ],
        "interfaces": [
            {
                "id": i.id,
                "from": i.from_block,
                "to": i.to_block,
                "name": i.name,
                "type": i.type,
                "reqs": list(i.reqs),
                "fields": fields_to_dict(i.fields),
                "notes": i.notes,
                "models": None if (m := diagram.needed_models(i)) is None else list(m),
            }
            for i in diagram.interfaces
        ],
        "fields": {
            kind: [f.to_dict() for f in diagram.field_columns(kind[:-1])]
            for kind in ("blocks", "interfaces")
        },
        "sums": [x.to_dict() for x in diagram.field_sums()],
    }


def list_json(diagram: Diagram) -> str:
    return json.dumps(list_data(diagram), indent=2, ensure_ascii=False) + "\n"


def write_list(diagram: Diagram, path: str | Path) -> Path:
    """Write the list to `path`; its suffix (`.txt`, `.csv`, `.ods`, `.json`) chooses the format."""
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix == ".ods":
        atomic_write_bytes(path, list_ods(diagram), backup=False)
    elif suffix in (".txt", ".csv", ".json"):
        text = {".txt": list_text, ".csv": list_csv, ".json": list_json}[suffix](diagram)
        atomic_write(path, text, backup=False)
    else:
        raise ValueError(f"{path.name}: give a file {', '.join(LIST_SUFFIXES)} for the list.")
    return path
