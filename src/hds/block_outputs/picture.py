# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The block diagram as a list of shapes (`drawing`): frames, blocks, lines, labels, the change
marks (R73), what a highlight leaves out drawn faint (R140) and the legend."""

from __future__ import annotations

import math
from collections.abc import Collection, Mapping, Sequence
from dataclasses import fields, replace
from typing import Any

from hds.block_icons import SHIPPED_PICTURES, Picture, icon_path
from hds.block_outputs.base import (
    BLOCK_H,
    BLOCK_STYLE,
    BLOCK_W,
    BOUNDARY_STROKE,
    DONE,
    FAINT_PALE,
    FOLD_LEGEND,
    FOLD_STACK,
    FRAME_FILLS,
    FRAME_HEAD,
    FRAME_PAD,
    FRAME_SIZE,
    FRAME_STROKE,
    HALO,
    ICON_LEFT,
    INK,
    LEGEND_ICON,
    MARGIN,
    MARK,
    MARK_BAND,
    MARK_DASHES,
    MARK_GAP,
    MARK_REMOVED,
    MARK_ROW,
    MARK_WIDTH,
    MUTED,
    NAME_SIZE,
    PARTNER_INK,
    PARTNER_LEGEND,
    SEP,
    SMALL_SIZE,
    STATE_NAMES,
    STATE_STYLE,
    TITLE_SIZE,
    ChangeMarks,
    Drawing,
    Faint,
    Icon,
    Line,
    Lines,
    LinkStatus,
    Rect,
    Shape,
    Text,
    _blocks_inside,
    _face,
    _icon_shape,
    _line_look,
    _models_line,
    _pale,
    _plural,
    faint_text,
    item_key,
    stop_point,
    text_width,
    type_picture,
)
from hds.block_outputs.jumps import JUMP, _crossings, jumped
from hds.block_outputs.labels import _end_shapes, _label_shapes
from hds.block_outputs.placement import (
    FOLDED,
    Fold,
    auto_layout,
    fold_state,
    folded_view,
    layout,
    subsystem_view,
)
from hds.block_outputs.routes import _lines
from hds.blocks import RIGHT_ANGLE, Box, Diagram, Interface, Subsystem
from hds.vocabulary import SHIPPED, Types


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


def _solid(diagram: Diagram, boxes: Mapping[str, Box]) -> list[Box]:
    """The boxes of the drawn blocks (a folded subsystem is one), not the frames: what a line
    jump keeps off (VAL3-02)."""
    return [boxes[b.name] for b in diagram.blocks if b.name in boxes]


def _line_shapes(
    lines: Lines,
    status: Mapping[str, LinkStatus],
    dx: float,
    dy: float,
    types: Types = SHIPPED,
    marked: Collection[str] = (),
    blocks: Sequence[Box] = (),
) -> list[Shape]:
    """The interface lines (with the halo of a highlighted one under it, and the band of a line
    `marked` as changed, R73). Where two lines cross, one of them jumps over the other
    (`jumped`), off the `blocks`."""
    out: list[Shape] = []
    looks = [_line_style(i, status.get(i.id), types) for i, _, _ in lines]
    paths = jumped([pts for _, pts, _ in lines], [bool(look[2]) for look in looks], blocks)
    for (i, _, _), pts, (colour, width, dashes) in zip(lines, paths, looks, strict=True):
        stop_point()  # (the window paints first, LAG3-01)
        st = status.get(i.id)
        key = item_key("interface", i.id)
        points = tuple((x + dx, y + dy) for x, y in pts)
        if key in marked:
            out.append(Line(points, MARK_BAND[0], width + MARK_BAND[1], (), key))
        if st is not None and st.highlight:
            out.append(Line(points, HALO[0], width + HALO[1], (), key))
        out.append(Line(points, colour, width, dashes, key))
    return out


def drawing_inputs(diagram: Diagram) -> tuple[Any, ...]:
    """What `drawing` reads of `diagram`, to compare: every field of the diagram (its types too)
    with its blocks, links and frames but for their notes, requirements and own fields, which no
    shape shows (the lists and the JSON do), and the time and size of each team picture of its
    block types (`load_picture` reads the file again when they change). Two diagrams with the
    same inputs give the same drawing for the same status, marks and boundary: the System tab
    draws a big diagram again only when they differ (LAG3-04: with right-angle lines 400 links
    took 9 s to draw again after an edit of the notes of a block)."""
    out: list[Any] = []
    for f in fields(diagram):
        if f.name.startswith("_"):
            continue
        value = getattr(diagram, f.name)
        if f.name == "blocks":
            value = tuple(replace(b, notes=None, reqs=(), fields=()) for b in value)
        elif f.name == "interfaces":
            value = tuple(replace(i, notes=None, reqs=(), fields=()) for i in value)
        elif f.name == "subsystems":
            value = tuple(replace(s, notes=None) for s in value)
        out.append(value)
    types = diagram.types
    config = types.source.parent if types.source is not None else None
    icons = {t.icon for t in types.block_types} | {
        types.block_type(b.type).icon for b in diagram.blocks
    }
    for icon in sorted(i for i in icons if i and i not in SHIPPED_PICTURES):
        path = icon_path(icon, config)
        try:
            st = path.stat() if path is not None else None
        except OSError:
            st = None
        out.append((icon, None if st is None else (st.st_mtime_ns, st.st_size)))
    return tuple(out)


def drawing(
    diagram: Diagram,
    status: Mapping[str, LinkStatus] | None = None,
    subsystem: str | None = None,
    marks: ChangeMarks | None = None,
    faint: Faint | None = None,
    boundary: str = "",
) -> Drawing:
    """The shapes of the drawing of the diagram, in canvas units, in drawing order: the title, the
    frames (outer first), the lines, the blocks, the line labels, the box connectors at the ends
    of the built lines, then the legend. `status`: the state of each interface (see the module);
    None draws the plan. `subsystem`: draw only that subsystem with its partners
    (`subsystem_view`); None draws the whole diagram. `marks`: the changes since a revision to
    mark (R73), with a legend line under the title; None (the default) marks nothing. `faint`: a
    highlight (R140): the items whose key it does not hold are drawn faint, and a legend row
    under the title names it and says what faint means; None (the default) draws every item as
    it is. `boundary` (or the `boundary` of `faint`): the subsystem whose frame is drawn as the
    boundary that a highlight shows (R170, CHKF-18); "" draws every frame alike."""
    boundary = boundary or (faint.boundary if faint is not None else "")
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
    top = head + MARK_ROW * ((marks is not None) + (faint is not None))
    dx, dy = MARGIN - min(xs), top - min(ys)

    shapes: list[Shape] = []
    if diagram.title:
        shapes.append(Text(MARGIN, MARGIN + TITLE_SIZE / 2, diagram.title, TITLE_SIZE, bold=True))
    frames, heads = _frame_shapes(diagram, boxes, dx, dy, subsystem is not None, boundary)
    shapes += frames
    shapes += _frame_marks(frames, marked)
    shapes += _line_shapes(
        lines, status or {}, dx, dy, diagram.types, marked, _solid(diagram, boxes)
    )
    shapes += heads
    shapes += _block_shapes(diagram, boxes, dx, dy, partners, folds)
    shapes += _block_marks(diagram, boxes, dx, dy, marked)
    taken = [boxes[b.name] for b in diagram.blocks if b.name in boxes]
    placed = len(taken)
    taken += _frame_edges(frames, dx, dy)  # (right after the blocks: `edges` of the labels)
    edges = len(taken) - placed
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
        edges=edges,
        ceiling=min(ys),
        square=diagram.lines == RIGHT_ANGLE,
    )
    shapes += ends
    shapes = _faded(shapes, faint)
    shapes, shift, right, low = _on_paper(shapes, bool(diagram.title))
    dx += shift
    width = max(max(xs) + dx + MARGIN, right)
    counted = _mark_counts(diagram, boxes, lines, marked)
    head_rows = _head_rows(marks, counted, faint, head)
    shapes += head_rows
    width = max([width] + [_right(s) + MARGIN for s in head_rows])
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
    renamed, what was removed (it cannot be drawn) and whether the title changed."""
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
    if marks.all_new:  # the folder had no block diagram at the revision (HF5-27)
        text = f"{marks.rev} has no block diagram in this folder: every item is new"
        text += f" ({', '.join(parts)})" if parts else ""
    elif parts:
        text = f"Outlined: added or changed since {marks.rev} ({', '.join(parts)})"
    else:
        text = f"Nothing drawn here was added or changed since {marks.rev}"
    if marks.renamed:  # a renamed item is outlined under its new name (HF7-26)
        names = list(marks.renamed[:MARK_REMOVED])
        more = len(marks.renamed) - len(names)
        text += SEP + "renamed: " + ", ".join(names) + (f" and {more} more" if more else "")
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


# ---- a picture of a highlight (roadmap R140) ----------------------------------------------------
def _faint_shape(s: Shape) -> Shape:
    """`s` drawn faint: its colours go `FAINT_PALE` of the way toward the paper (the paper box
    behind a label stays, so the label still hides the line under it); a text only as far as
    it stays readable on paper (`faint_text`, VIS7-10)."""
    if isinstance(s, Rect):
        return replace(s, fill=_pale(s.fill, FAINT_PALE), stroke=_pale(s.stroke, FAINT_PALE))
    if isinstance(s, Text):
        return replace(s, colour=faint_text(s.colour))
    return replace(s, colour=_pale(s.colour, FAINT_PALE))


def _faded(shapes: list[Shape], faint: Faint | None) -> list[Shape]:
    """The shapes with each item of the diagram that `faint` does not keep drawn faint (the
    title and the legend have no key and stay); all as they are without `faint`."""
    if faint is None:
        return shapes
    keys = faint.keys
    return [s if s.key is None or s.key in keys else _faint_shape(s) for s in shapes]


def _head_rows(
    marks: ChangeMarks | None, counted: tuple[int, int, int], faint: Faint | None, head: float
) -> list[Shape]:
    """The legend rows under the title, where they stay (not moved by `_on_paper`): the mark
    legend (R73), then the highlight legend (R140), each `MARK_ROW` high."""
    rows: list[Shape] = []
    y = head + MARK_ROW / 2 - SMALL_SIZE * 0.3
    if marks is not None:
        rows += _mark_legend(marks, counted, y)
        y += MARK_ROW
    if faint is not None:
        rows += _faint_legend(faint, y)
    return rows


def _faint_legend(faint: Faint, y: float) -> list[Shape]:
    """The highlight legend: a small box as it is and a faint one, then what the highlight is
    and counts, and what faint means (a faint link is not a removed one)."""
    fill, stroke = MUTED, INK  # dark, so that the faint one beside it reads as faint
    pale_fill, pale_stroke = _pale(fill, FAINT_PALE), _pale(stroke, FAINT_PALE)
    return [
        Rect(MARGIN, y - 5.0, 13.0, 10.0, fill, stroke, 1.5, 2.0),
        Rect(MARGIN + 17.0, y - 5.0, 13.0, 10.0, pale_fill, pale_stroke, 1.5, 2.0),
        Text(MARGIN + 38.0, y, faint.line + SEP + faint.legend, SMALL_SIZE, INK),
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
        stop_point()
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


def _frame_edges(frames: Sequence[Shape], dx: float, dy: float) -> list[Box]:
    """A thin box along each edge of each subsystem frame: a line label keeps off them where its
    line has room for it elsewhere (`_label_place`, `edges`). A label across the edge of a frame
    hid the edge and read as a label of neither side (V645-B-06)."""
    out: list[Box] = []
    e = _FRAME_EDGE
    for t in frames:
        if isinstance(t, Rect):
            x, y = t.x - dx, t.y - dy
            out += [
                Box(x - e, y - e, t.width + 2 * e, 2 * e),  # top
                Box(x - e, y + t.height - e, t.width + 2 * e, 2 * e),  # bottom
                Box(x - e, y - e, 2 * e, t.height + 2 * e),  # left
                Box(x + t.width - e, y - e, 2 * e, t.height + 2 * e),  # right
            ]
    return out


_FRAME_EDGE = 2.0  # how far a line label keeps off each side of the edge of a frame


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
    diagram: Diagram,
    boxes: Mapping[str, Box],
    dx: float,
    dy: float,
    over_lines: bool,
    boundary: str = "",
) -> tuple[list[Shape], list[Shape]]:
    """The subsystem frames (outer first) with their names, and the names to draw after the
    lines: with `over_lines` (a subsystem view) each name gets the fill of its frame as its back
    and goes over the lines that enter the frame; else it is drawn with its frame. The frame of
    `boundary` gets `BOUNDARY_STROKE` and its name that colour (CHKF-18)."""
    frames: list[Shape] = []
    heads: list[Shape] = []
    for depth, item in diagram.walk():
        if isinstance(item, Subsystem) and item.name in boxes:
            b = boxes[item.name]
            x0, y0 = b.x + dx, b.y + dy
            key = item_key("subsystem", item.name)
            fill = FRAME_FILLS[depth % 2]
            stroke, width, ink = FRAME_STROKE, 1.0, MUTED
            if item.name == boundary:
                (stroke, width), ink = BOUNDARY_STROKE, BOUNDARY_STROKE[0]
            frames.append(Rect(x0, y0, b.width, b.height, fill, stroke, width, 8.0, key))
            x, y = x0 + FRAME_PAD / 1.5, y0 + FRAME_HEAD / 2
            if over_lines:
                heads.append(Text(x, y, item.name, FRAME_SIZE, ink, True, back=fill, key=key))
            else:
                frames.append(Text(x, y, item.name, FRAME_SIZE, ink, True, key=key))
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
