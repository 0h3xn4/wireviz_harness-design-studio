# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The edits of the block diagram editor of the Workbench (`hds.gui.block_editor`) that need the
geometry of the drawing: new blocks and frames, drag and drop into a frame, resize, align,
spread, same size, snap to the grid.

Each function takes a `hds.blocks.Diagram` and returns a new one (the model is immutable, so the
editor keeps the old one for undo). The editor works in the units of the file (`Box`); every
block and subsystem has its place (`placed`), so that the file holds the layout that the
canvas shows and `blocks export` draws the same picture. Nothing here reads or writes a harness.

- **Drop:** a block or a frame that is moved goes into the innermost frame under its centre
  (or to the top of the diagram); a frame moves with all it holds.
- **Frames grow:** after each edit, a frame grows until it holds what is in it, with room for
  its name (`fit_frames`); it never shrinks by itself.
- **Align, spread, same size** (roadmap R58): they only move or resize; a block or a frame
  never changes its subsystem by them, even where it ends up over another frame (the frame
  that holds it grows instead).
- **Keyboard** (roadmap R86): the arrow keys move the selection by a grid step (`nudge`, five
  with Shift) and never change a subsystem either; Tab walks the blocks in reading order
  (`reading_order`, `next_in_order`).
- **Copies:** redundant copies of a block (`copy_names`, `add_copies`, roadmap R38) are plain
  blocks next to it, with the links of the block that the person keeps.
- **Insert a subsystem:** a subsystem of another `system.blocks.yaml` with all it holds
  (`insertion`, `insert_subsystem`, roadmap R39): renamed on a clash, never merged; the source
  is only read.
- **Paste after Cut** (`cut_links`, `paste_cut`, roadmap R87): the Paste of cut items is a move;
  the links of the Cut come back to the blocks that are still there, with their own ids when
  these are free. A paste of a copy never takes the id of a link.
- **Fold:** a folded subsystem (`fold`, `unfold`, roadmap R59) is one box at the top left
  corner of its frame; what it holds keeps its places (and moves with the box), and the frame
  grows round it again when it unfolds. A drop never goes into a folded frame.
- **Several items at once** (`edit_many`, roadmap R69): one change (a type, a model, a
  subsystem, a requirement ID, a field, the notes) on each selected block or link that it fits,
  in one new diagram (one undo step); an item that it does not fit is named, not changed."""

from __future__ import annotations

import math
import re
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, replace

from hds.block_outputs import (
    BLOCK_H,
    BLOCK_W,
    FRAME_HEAD,
    FRAME_PAD,
    block_size,
    folded_size,
    layout,
)
from hds.blocks import (
    ID_PREFIX,
    Block,
    BlocksError,
    Box,
    Diagram,
    FieldValue,
    Interface,
    Subsystem,
    block_name,
    with_field,
)
from hds.vocabulary import SHIPPED_BLOCK_TYPES

GRID = 10.0  # the grid of the canvas: places and sizes snap to it
MIN_W, MIN_H = 60.0, 30.0  # the smallest block (and frame) after a resize
FRAME_W, FRAME_H = 260.0, 170.0  # a new empty frame
PASTE_STEP = 3 * GRID  # a paste lands a number of these steps right and down of the copy
PASTE_TRIES = 40  # the steps tried before a paste goes to the right of the whole diagram
# The name of a new block of a shipped type; a type of `config/types.json` gives its own
# (`hds.vocabulary.BlockType.new_name`).
NEW_NAMES = {t.key: t.new_name for t in SHIPPED_BLOCK_TYPES}
NEW_SUBSYSTEM = "Subsystem"
# left, top, right, bottom edges; `centre`: the centres in a column (one x), `middle`: the
# centres in a row (one y)
ALIGNS = ("left", "top", "right", "bottom", "centre", "middle")
SPREADS = ("across", "down")  # spread evenly from left to right, from top to bottom
# Redundant copies (R38, 5.3 REQ-EDIT-03): the second device is ID-R, the next ones ID-3, ID-4
# ... ({n} counts the devices, the block itself is 1). A device whose name the diagram has
# already is skipped, so a second Add copies… goes on counting (ID-3 after ID-R, HF2-24). Only
# the defaults of two fields that the person can change.
FIRST_COPY = "{name}-R"
NEXT_COPY = "{name}-{n}"
MAX_COPIES = 9
COPY_GAP = 3 * GRID  # the room between a block and its copy next to it
INSERT_GAP = 6 * GRID  # the room between the diagram and an inserted subsystem


def snap(v: float) -> float:
    """`v` on the grid."""
    return round(v / GRID) * GRID


def placed(diagram: Diagram) -> Diagram:
    """The diagram with a place for every block and subsystem: as the file gives them when each
    has one, else the automatic layout (`hds.block_outputs.layout`) for all."""
    if diagram.has_layout() or not (diagram.blocks or diagram.subsystems):
        return diagram
    return fit_frames(diagram.with_boxes(layout(diagram)))


def _depth(diagram: Diagram, name: str) -> int:
    return len(diagram.path(name))


def frame_at(
    diagram: Diagram, point: tuple[float, float], exclude: Collection[str] = ()
) -> str | None:
    """The innermost subsystem whose frame holds `point` (None: none), not one of `exclude` and
    not inside one of them, not folded and not inside a folded one (R59: nothing goes into a
    folded frame, where it would not be drawn)."""
    out = set(exclude)
    for n in list(out):
        if diagram.subsystem(n) is not None:
            out.update(diagram.inside(n))
    best: Subsystem | None = None
    for s in diagram.subsystems:
        b = s.box
        if s.name in out or b is None or diagram.in_loop(s.name):
            continue
        if s.folded or diagram.fold_of(s.name) is not None:
            continue
        if b.x <= point[0] <= b.x + b.width and b.y <= point[1] <= b.y + b.height:
            if best is None or best.box is None:
                best = s
                continue
            deeper = _depth(diagram, s.name) > _depth(diagram, best.name)
            smaller = b.width * b.height < best.box.width * best.box.height
            if deeper or (_depth(diagram, s.name) == _depth(diagram, best.name) and smaller):
                best = s
    return None if best is None else best.name


def fit_frames(diagram: Diagram) -> Diagram:
    """The diagram with each frame grown (deepest first) so that it holds the places of all it
    holds directly, with `FRAME_PAD` around them and `FRAME_HEAD` above them for its name. A
    folded frame keeps the size of its box (R59)."""
    out = diagram
    subs = sorted(
        (s for s in diagram.subsystems if not diagram.in_loop(s.name)),
        key=lambda s: -_depth(diagram, s.name),
    )
    for s in subs:
        sub = out.subsystem(s.name)
        if sub is None or sub.box is None or sub.folded:
            continue
        kids = [k.box for k in out.children(s.name) if k.box is not None]
        if not kids:
            continue
        b = sub.box
        left = min(b.x, min(k.x for k in kids) - FRAME_PAD)
        top = min(b.y, min(k.y for k in kids) - FRAME_HEAD)
        right = max(b.x + b.width, max(k.x + k.width for k in kids) + FRAME_PAD)
        bottom = max(b.y + b.height, max(k.y + k.height for k in kids) + FRAME_PAD)
        grown = Box(left, top, right - left, bottom - top)
        if grown != b:
            out = out.with_boxes({s.name: grown})
    return out


def _tops(diagram: Diagram, names: Collection[str]) -> list[str]:
    """The items of `names` that no other item of `names` holds."""
    given = set(names) & diagram.names()
    return [n for n in given if not any(p in given for p in diagram.path(n))]


def drop(diagram: Diagram, names: Collection[str], dx: float, dy: float) -> Diagram:
    """Move the blocks and subsystems `names` by (dx, dy) (snapped to the grid), put each into
    the innermost frame under its centre, and grow the frames."""
    dx, dy = snap(dx), snap(dy)
    out = diagram.move(names, dx, dy)
    tops = _tops(out, names)
    for n in sorted(tops):
        item = out.block(n) or out.subsystem(n)
        if item is None or item.box is None:
            continue
        parent = frame_at(out, item.box.centre, exclude=tops)
        if parent != out.parent_of(n):
            out = out.set_parent(n, parent)
    return fit_frames(out)


NUDGE_BIG = 5  # Shift+arrow moves by this many grid steps (roadmap R86)


def nudge(diagram: Diagram, names: Collection[str], dx: float, dy: float) -> Diagram:
    """Move the blocks and subsystems `names` by (dx, dy) (snapped to the grid) and grow the
    frames: an arrow key on the System tab (roadmap R86). Unlike `drop`, nothing changes its
    subsystem, even over another frame: a key press is never a move into a frame that the
    person does not see happen (the frame that holds it grows instead, as with Align)."""
    dx, dy = snap(dx), snap(dy)
    tops = _tops(diagram, names)
    if not tops or (dx == 0 and dy == 0):
        return diagram
    return fit_frames(diagram.move(tops, dx, dy))


def _rows(items: Sequence[tuple[str, Box]]) -> list[str]:
    """The names of `items` in reading order: in rows from top to bottom, each from left to
    right. An item starts a new row when its top is below the middle of the first item of the
    row, so that blocks that are only a little off one line still read as one row."""
    out: list[str] = []
    row: list[tuple[str, Box]] = []
    for name, box in sorted(items, key=lambda it: (it[1].y, it[1].x, it[0])):
        if row and box.y >= row[0][1].y + row[0][1].height / 2:
            out += [n for n, _ in sorted(row, key=lambda it: (it[1].x, it[1].y, it[0]))]
            row = []
        row.append((name, box))
    out += [n for n, _ in sorted(row, key=lambda it: (it[1].x, it[1].y, it[0]))]
    return out


def reading_order(diagram: Diagram) -> list[str]:
    """The blocks that the canvas draws, in the order that Tab walks them (roadmap R86): top to
    bottom and left to right, and the blocks inside a frame where the frame stands, before the
    items after it. A folded frame (R59) is one stop of its own (its blocks are not drawn); an
    item without a place has none."""

    def level(parent: str | None, seen: frozenset[str]) -> list[str]:
        here = [(c.name, c.box) for c in diagram.children(parent) if c.box is not None]
        out: list[str] = []
        for name in _rows(here):
            sub = diagram.subsystem(name)
            if sub is None:
                out.append(name)
            elif sub.folded:
                out.append(name)
            elif name not in seen:
                out += level(name, seen | {name})
        return out

    return level(None, frozenset())


def next_in_order(order: Sequence[str], current: Sequence[str], back: bool = False) -> str | None:
    """The stop after (`back`: before) the last of `current` that `order` holds, round from the
    end to the start; with none of `current` in `order`, the first stop (`back`: the last).
    None when `order` is empty."""
    if not order:
        return None
    at = [order.index(n) for n in current if n in order]
    if not at:
        return order[-1] if back else order[0]
    step = -1 if back else 1
    return order[(at[-1] + step) % len(order)]


def resize(diagram: Diagram, name: str, box: Box) -> Diagram:
    """Give the block or subsystem `name` the place `box` (snapped, at least the smallest size),
    and grow the frames."""
    x, y = snap(box.x), snap(box.y)
    w = max(MIN_W, snap(box.x + box.width) - x)
    h = max(MIN_H, snap(box.y + box.height) - y)
    return fit_frames(diagram.with_boxes({name: Box(x, y, w, h)}))


def add_block(
    diagram: Diagram, kind: str, at: tuple[float, float], models: Sequence[str] = ()
) -> tuple[Diagram, str]:
    """A new block of the type `kind` centred on `at` (snapped), in the frame under it, with a
    free name ("Unit 2"). Returns the diagram and the name."""
    name = diagram.free_name(diagram.types.block_type(kind).new_name)
    w, h = block_size(Block(name, kind, tuple(models)), types=diagram.types)
    w, h = max(w, BLOCK_W), max(h, BLOCK_H)
    box = Box(snap(at[0] - w / 2), snap(at[1] - h / 2), snap(w + GRID / 2), h)
    parent = frame_at(diagram, at)
    block = Block(name, kind, tuple(models), parent, box=box)
    return fit_frames(diagram.add_block(block)), name


def add_linked_block(
    diagram: Diagram,
    source: str,
    kind: str,
    at: tuple[float, float],
    name: str | None = None,
    link_type: str = "other",
    taken: Collection[str] = (),
) -> tuple[Diagram, str, str]:
    """A link dragged from the block `source` and let go on empty ground at `at` (roadmap R37,
    5.3 REQ-GUI-28 "a loose end"): a new plain block of the type `kind` there, as `add_block`
    makes it (a free name, in the frame under `at`), and an interface from `source` to it,
    named `name` (None: no name yet) and of the type `link_type`. One change, so one undo step
    takes both away. Returns the diagram, the name of the new block and the id of the link
    (none of `taken`, `free_link_id`)."""
    if diagram.block(source) is None:
        raise BlocksError(f"{source}: the diagram has no block of that name.")
    out, block = add_block(diagram, kind, at)
    out, iid = add_link(out, source, block, name, link_type, taken)
    return out, block, iid


def copy_names(
    diagram: Diagram,
    block: str,
    count: int,
    first: str = FIRST_COPY,
    following: str = NEXT_COPY,
) -> list[str]:
    """The names of `count` (1 to `MAX_COPIES`) copies of the block `block`: the first from the
    pattern `first`, the others from `following`. A pattern may hold `{name}` (the name of the
    block) and `{n}` (the number of the device: the block is 1, its first copy 2). A device whose
    name the diagram has already is skipped while `following` holds `{n}`: the next copies of a
    block that has copies go on counting (HF2-24). Refused with the reason (`BlocksError`): a
    pattern with another field, a name that is empty, taken or given twice."""
    if diagram.block(block) is None:
        raise BlocksError(f"{block}: the diagram has no block of that name.")
    if not 1 <= count <= MAX_COPIES:
        raise BlocksError(f"{count}: give a number of copies from 1 to {MAX_COPIES}.")
    taken = set(diagram.names())

    def make(pattern: str, n: int) -> str:
        try:
            text = pattern.format(name=block, n=n)
        except (KeyError, IndexError, ValueError):
            raise BlocksError(
                f"{pattern}: write the name with {{name}} and {{n}} only, such as {NEXT_COPY}."
            ) from None
        return block_name("name", text)

    names: list[str] = []
    n = 2  # the number of the device: the block is 1
    skip = "{n}" in following
    for _ in range(count):
        pattern = first if n == 2 else following
        name = make(pattern, n)
        # a taken name of a counted pattern (or of the default first one) goes on counting;
        # a name the person wrote as it is stays refused
        go_on = skip and ("{n}" in pattern or pattern == FIRST_COPY)
        while go_on and name in taken and n < 2 + 1000:
            n += 1
            name = make(following, n)
        n += 1
        if name in names:
            raise BlocksError(
                f"{name} is given twice: put {{n}} into the pattern of the next copies."
            )
        if name in diagram.names():
            raise BlocksError(f"{name}: the diagram already has a block or subsystem of that name.")
        names.append(name)
    return names


def _overlap(a: Box, b: Box) -> bool:
    return (
        a.x < b.x + b.width
        and b.x < a.x + a.width
        and a.y < b.y + b.height
        and b.y < a.y + a.height
    )


def _side(i: int, j: int) -> int:
    """The order of the sides round a block: straight below, straight right, then below, right,
    the rest."""
    if i == 0 and j > 0:
        return 0
    if j == 0 and i > 0:
        return 1
    return 2 if j > 0 else 3 if i > 0 else 4


# the places tried round a block, nearest first; below before right before above and left
_AROUND = sorted(
    ((i, j) for i in range(-4, 5) for j in range(-4, 5) if (i, j) != (0, 0)),
    key=lambda p: (max(abs(p[0]), abs(p[1])), _side(*p), abs(p[0]) + abs(p[1])),
)


def _free_place(diagram: Diagram, anchor: Box, parent: str | None) -> Box:
    """A place of the size of `anchor` next to it (below first) for a new block in the frame
    `parent`: on no block and in no other frame, and where the frames that grow round it run
    into nothing that they did not hold or touch before. Else the nearest place on no block and
    in no other frame (its frames grow over what is next to them)."""
    frames = [parent, *diagram.path(parent)] if parent is not None else []
    ancestors = {f for f in frames if f is not None}
    blocks = [b.box for b in diagram.blocks if b.box is not None]
    foreign = [s.box for s in diagram.subsystems if s.box is not None and s.name not in ancestors]
    fallback: Box | None = None
    for i, j in _AROUND:
        cand = Box(
            snap(anchor.x + i * (anchor.width + COPY_GAP)),
            snap(anchor.y + j * (anchor.height + COPY_GAP)),
            anchor.width,
            anchor.height,
        )
        if any(_overlap(cand, b) for b in [*blocks, *foreign]):
            continue
        if fallback is None:
            fallback = cand
        probe = Block(diagram.free_name("copy"), "other", (), parent, box=cand)
        trial = fit_frames(diagram.add_block(probe))
        if all(_grows_into_nothing(diagram, trial, f) for f in ancestors):
            return cand
    if fallback is not None:
        return fallback
    return Box(anchor.x, anchor.y + anchor.height + COPY_GAP, anchor.width, anchor.height)


def free_place(diagram: Diagram, anchor: Box, parent: str | None) -> Box:
    """A free place of the size of `anchor` next to it for a new block in the frame `parent`
    (as a copy gets, `_free_place`); the import of a list places its new blocks so (R62)."""
    return _free_place(diagram, anchor, parent)


def _grows_into_nothing(before: Diagram, after: Diagram, frame: str) -> bool:
    """Whether the frame `frame` of `after` overlaps no block or frame that it neither holds nor
    overlapped in `before`."""
    old, new = before.subsystem(frame), after.subsystem(frame)
    if old is None or new is None or old.box is None or new.box is None or old.box == new.box:
        return True
    mine = {frame, *before.inside(frame), *before.path(frame)}
    for item in before.items():
        if item.name in mine or item.box is None:
            continue
        if _overlap(new.box, item.box) and not _overlap(old.box, item.box):
            return False
    return True


def add_copies(
    diagram: Diagram,
    block: str,
    names: Sequence[str],
    links: Collection[str] | None = None,
    redundant: bool = False,
) -> tuple[Diagram, list[str], list[str]]:
    """Redundant copies of the block `block` (roadmap R38, 5.3 REQ-EDIT-03), named `names`
    (`copy_names`): plain blocks of the same type, models, subsystem and library device, each
    next to the one before (below first) on free ground: on no block, in no other frame, and
    where possible where the frames that grow round it run into nothing new. Each copy gets a
    link to the partner of each interface `links` of the block (None: all of them), in the same
    direction and with the same name and type. The notes, the requirement IDs and the bend
    points stay with the block. One change, so one undo step takes all away. Nothing marks the
    copies as copies: they can be renamed and changed as any block. With `redundant` (roadmap
    R72), each new link names the link of the block it copies as its redundant partner
    (`redundant_with`). Returns the diagram, the names of the copies and the ids of their
    links."""
    source = diagram.block(block)
    if source is None:
        raise BlocksError(f"{block}: the diagram has no block of that name.")
    if len(set(names)) != len(names):
        twice = next(n for n in names if list(names).count(n) > 1)
        raise BlocksError(f"{twice} is given twice: give each copy its own name.")
    own = diagram.interfaces_of(block)
    if links is None:
        chosen = list(own)
    else:
        known = {i.id: i for i in own}
        for iid in links:
            if iid not in known:
                raise BlocksError(f"{iid}: not a link of {block}.")
        chosen = [i for i in own if i.id in set(links)]
    out = diagram
    made: list[str] = []
    ids: list[str] = []
    last = source.box
    for name in names:
        box = None
        if last is not None:  # next to the block, the next copy next to the copy before
            box = _free_place(out, last, source.subsystem)
            last = box
        copy = replace(source, name=name, notes=None, reqs=(), box=box)
        out = out.add_block(copy)
        made.append(name)
        for iface in chosen:
            a, b = (name, iface.to_block) if iface.from_block == block else (iface.from_block, name)
            out, new = out.add_interface(a, b, iface.name, iface.type)
            if redundant:
                out = out.update_interface(replace(new, redundant_with=iface.id))
            ids.append(new.id)
    return fit_frames(out), made, ids


def add_subsystem(
    diagram: Diagram, at: tuple[float, float], around: Collection[str] = ()
) -> tuple[Diagram, str]:
    """A new subsystem (a frame) with a free name. With `around` (blocks and subsystems), the
    frame goes round them and holds them, in the frame that held the first of them; else it is
    an empty frame with its top left corner at `at`, in the frame under that point."""
    name = diagram.free_name(NEW_SUBSYSTEM)
    tops = sorted(_tops(diagram, around))
    boxes = [b for b in ((diagram.block(n) or diagram.subsystem(n)) for n in tops) if b and b.box]
    if boxes:
        parent = diagram.parent_of(tops[0])  # no item of `tops` holds it: it holds tops[0]
        left = min(b.box.x for b in boxes if b.box) - FRAME_PAD
        top = min(b.box.y for b in boxes if b.box) - FRAME_HEAD
        right = max(b.box.x + b.box.width for b in boxes if b.box) + FRAME_PAD
        bottom = max(b.box.y + b.box.height for b in boxes if b.box) + FRAME_PAD
        box = Box(left, top, right - left, bottom - top)
        out = diagram.add_subsystem(Subsystem(name, parent, box=box))
        for n in tops:
            out = out.set_parent(n, name)
        return fit_frames(out), name
    box = Box(snap(at[0]), snap(at[1]), FRAME_W, FRAME_H)
    parent = frame_at(diagram, at)
    return fit_frames(diagram.add_subsystem(Subsystem(name, parent, box=box))), name


def placed_tops(diagram: Diagram, names: Collection[str]) -> list[tuple[str, Box]]:
    """The items of `names` that no other item of `names` holds and that have a place, with it,
    in a fixed order."""
    return [
        (n, b.box)
        for n in sorted(_tops(diagram, names))
        if (b := diagram.block(n) or diagram.subsystem(n)) is not None and b.box is not None
    ]


def align(diagram: Diagram, names: Collection[str], how: str) -> Diagram:
    """Line up the blocks and subsystems `names` (two or more): `left` gives them the left edge
    of the leftmost, `top` the top edge of the highest, `right` the right edge of the rightmost,
    `bottom` the bottom edge of the lowest; `centre` puts their centres on one vertical line
    (a column) and `middle` on one horizontal line (a row), the centre line of the box round
    them, snapped to the grid. A frame moves with all it holds; no item changes its frame."""
    if how not in ALIGNS:
        raise ValueError(f"{how}: give one of {', '.join(ALIGNS)}.")
    items = placed_tops(diagram, names)
    if len(items) < 2:
        return diagram
    left = min(box.x for _, box in items)
    top = min(box.y for _, box in items)
    right = max(box.x + box.width for _, box in items)
    bottom = max(box.y + box.height for _, box in items)
    out = diagram
    for n, box in items:
        dx = dy = 0.0
        if how == "left":
            dx = left - box.x
        elif how == "right":
            dx = right - (box.x + box.width)
        elif how == "centre":
            dx = snap((left + right) / 2) - box.centre[0]
        elif how == "top":
            dy = top - box.y
        elif how == "bottom":
            dy = bottom - (box.y + box.height)
        else:
            dy = snap((top + bottom) / 2) - box.centre[1]
        out = out.move([n], dx, dy)
    return fit_frames(out)


def spread(diagram: Diagram, names: Collection[str], how: str) -> Diagram:
    """Spread the blocks and subsystems `names` (three or more) evenly: `across` keeps the
    leftmost and the rightmost where they are and gives the ones between the same gap (left to
    right in their order now), `down` the same from top to bottom. Places snap to the grid, so
    two gaps differ by one grid step at most; where they would overlap, the gap is one grid
    step and the last ones move on. A frame moves with all it holds; no item changes its
    frame."""
    if how not in SPREADS:
        raise ValueError(f"{how}: give one of {', '.join(SPREADS)}.")
    items = placed_tops(diagram, names)
    if len(items) < 3:
        return diagram
    across = how == "across"

    def start(box: Box) -> float:
        return box.x if across else box.y

    def size(box: Box) -> float:
        return box.width if across else box.height

    items.sort(key=lambda item: (start(item[1]), item[0]))
    first, last = items[0][1], items[-1][1]
    room = start(last) + size(last) - start(first) - sum(size(box) for _, box in items)
    gap = max(GRID, room / (len(items) - 1))
    out = diagram
    at = start(first) + size(first) + gap
    for n, box in items[1:]:
        to = snap(at)
        out = out.move([n], to - box.x, 0.0) if across else out.move([n], 0.0, to - box.y)
        at += size(box) + gap
    return fit_frames(out)


def same_size(diagram: Diagram, names: Sequence[str]) -> Diagram:
    """Give the blocks and subsystems `names` (two or more) the width and the height of the
    first of them that has a place; each keeps its top left corner. An item inside another
    item of `names` is left as it is (as `align` moves the frame, not what it holds). A frame
    does not get smaller than what it holds (it grows again round it); no item changes its
    frame."""
    tops = set(_tops(diagram, names))
    given = [
        (n, b.box)
        for n in dict.fromkeys(names)
        if n in tops
        and (b := diagram.block(n) or diagram.subsystem(n)) is not None
        and b.box is not None
    ]
    if len(given) < 2:
        return diagram
    w, h = given[0][1].width, given[0][1].height
    boxes = {n: Box(box.x, box.y, w, h) for n, box in given[1:]}
    return fit_frames(diagram.with_boxes(boxes))


def bounds(diagram: Diagram, names: Collection[str]) -> Box | None:
    """The box round the places of `names` (None: none of them has a place)."""
    boxes = [
        b.box
        for n in names
        if (b := diagram.block(n) or diagram.subsystem(n)) is not None and b.box is not None
    ]
    if not boxes:
        return None
    left, top = min(b.x for b in boxes), min(b.y for b in boxes)
    right = max(b.x + b.width for b in boxes)
    bottom = max(b.y + b.height for b in boxes)
    return Box(left, top, right - left, bottom - top)


# ---- insert a subsystem of another diagram (R39) -------------------------------------------------
@dataclass(frozen=True)
class Insertion:
    """What *Insert subsystem…* adds (roadmap R39, 5.3 REQ-LIB-05), before anything changes: the
    subsystem `subsystem` of a source diagram as `part` (its nested frames, its blocks and the
    interfaces between them, placed as in the source, without requirement IDs), the name each
    item gets in the diagram (`renames`: a free name for a name the diagram has, never a merge),
    the names that clash, the interfaces to blocks outside the subsystem (`left_out`) and how
    many items had requirement IDs that are not copied."""

    subsystem: str
    part: Diagram
    renames: dict[str, str]
    clashes: tuple[str, ...]
    left_out: tuple[Interface, ...]
    reqs_left_out: int


def insertion(target: Diagram, source: Diagram, subsystem: str) -> Insertion:
    """What inserting the subsystem `subsystem` of `source` into `target` adds (`Insertion`).
    The requirement IDs stay in the source: they belong to its project."""
    if source.subsystem(subsystem) is None:
        raise BlocksError(f"{subsystem}: the file has no subsystem of that name.")
    whole = placed(source)
    part = whole.part([subsystem])
    inside = {b.name for b in part.blocks}
    left_out = tuple(
        i for i in whole.interfaces if (i.from_block in inside) != (i.to_block in inside)
    )
    reqs = sum(bool(b.reqs) for b in part.blocks) + sum(bool(i.reqs) for i in part.interfaces)
    part = replace(
        part,
        blocks=tuple(replace(b, reqs=()) for b in part.blocks),
        interfaces=tuple(replace(i, reqs=()) for i in part.interfaces),
    )
    taken = set(target.names())
    renames: dict[str, str] = {}
    clashes: list[str] = []
    for item in part.items():
        name = item.name
        if name in taken:
            clashes.append(name)
            n = 2
            while f"{item.name} {n}" in taken:
                n += 1
            name = f"{item.name} {n}"
        taken.add(name)
        renames[item.name] = name
    return Insertion(subsystem, part, renames, tuple(clashes), left_out, reqs)


def pin_devices(ins: Insertion, devices: Collection[str]) -> Insertion:
    """`ins` with `library: <old name>` on each block that is renamed on insert, has no
    `library` and whose old name is a device of `devices` (the library of the project): the
    block keeps the ports of its device under its new name (HF2-09)."""
    known = set(devices)
    blocks = tuple(
        replace(b, library=b.name)
        if not b.library and b.name in known and ins.renames.get(b.name, b.name) != b.name
        else b
        for b in ins.part.blocks
    )
    return replace(ins, part=replace(ins.part, blocks=blocks))


def insert_subsystem(
    target: Diagram, ins: Insertion, renames: Mapping[str, str] | None = None
) -> tuple[Diagram, list[str], list[str]]:
    """The diagram `target` with the subsystem of `ins` (`insertion`) at its top, named as
    `ins.renames` with the changes `renames` (by the name in the source). The layout of the
    source moves as one to free ground right of the diagram (an empty diagram keeps it); each
    interface gets a new id. A name that is empty, taken or given twice is refused with the
    reason. One change, so one undo step takes all away. Returns the diagram, the new names
    (subsystems first) and the new interface ids."""
    names = dict(ins.renames)
    for old, new in (renames or {}).items():
        if old not in names:
            raise BlocksError(f"{old}: not in the subsystem {ins.subsystem}.")
        names[old] = new
    seen: set[str] = set()
    for old, new in names.items():
        new = block_name(f"name of {old}", new)
        names[old] = new
        if new in seen:
            raise BlocksError(f"{new} is given twice: give each item its own name.")
        if new in target.names():
            raise BlocksError(f"{new}: the diagram already has a block or subsystem of that name.")
        seen.add(new)
    part = ins.part
    dx = dy = 0.0
    here = bounds(target, target.names())
    there = bounds(part, part.names())
    if here is not None and there is not None:
        dx = snap(here.x + here.width + INSERT_GAP - there.x)
        dy = snap(here.y - there.y)

    def box(b: Box | None) -> Box | None:
        return None if b is None else Box(b.x + dx, b.y + dy, b.width, b.height)

    def parent(p: str | None) -> str | None:
        return None if p is None else names.get(p)

    out = replace(
        target,
        subsystems=(
            *target.subsystems,
            *(
                replace(s, name=names[s.name], parent=parent(s.parent), box=box(s.box))
                for s in part.subsystems
            ),
        ),
        blocks=(
            *target.blocks,
            *(
                replace(b, name=names[b.name], subsystem=parent(b.subsystem), box=box(b.box))
                for b in part.blocks
            ),
        ),
    )
    ids: list[str] = []
    for i in part.interfaces:
        link = replace(
            i,
            id=out.next_interface_id(),
            from_block=names[i.from_block],
            to_block=names[i.to_block],
            route=tuple((x + dx, y + dy) for x, y in i.route),
        )
        out = replace(out, interfaces=(*out.interfaces, link))
        ids.append(link.id)
    return fit_frames(out), [names[x.name] for x in part.items()], ids


# ---- Paste after Cut keeps the links (roadmap R87, HF4-03) ------------------------------------
@dataclass(frozen=True)
class CutLinks:
    """What a Cut on the System tab took away with its blocks and frames, so that the Paste of
    the same items can bring it back: the names of the cut items (as `Diagram.part` copies
    them), each link that the Cut removed, as it was, the redundant pairs of these links (the
    id that held `redundant_with`, its partner), and the frame that held each cut item whose
    frame was not cut (item, frame)."""

    names: tuple[str, ...]
    links: tuple[Interface, ...]
    pairs: tuple[tuple[str, str], ...]
    homes: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class LinksBack:
    """What a Paste after Cut brought back (`paste_cut`): the links with their own ids, the links
    whose id was taken in the meantime (old id, new id), the links that stay away because a
    block of theirs is no longer in the diagram (id, that block), and the redundant pairs that
    are marked again (by their ids after the paste)."""

    same: tuple[str, ...] = ()
    renumbered: tuple[tuple[str, str], ...] = ()
    gone: tuple[tuple[str, str], ...] = ()
    pairs: tuple[tuple[str, str], ...] = ()


def free_link_id(diagram: Diagram, taken: Collection[str] = ()) -> str:
    """The id of a new link: one above the highest IF-<n> of the diagram and of `taken`, the
    ids that a new link must not take although the diagram has no such link now: those of a
    Cut that a Paste may bring back, and those that harnesses name in `harness.implements`
    (HF5-11). With no `taken`, `Diagram.next_interface_id`."""
    top = 0
    for iid in (*(i.id for i in diagram.interfaces), *taken):
        m = re.fullmatch(rf"{re.escape(ID_PREFIX)}(\d+)", iid)
        if m:
            top = max(top, int(m.group(1)))
    return f"{ID_PREFIX}{top + 1}"


def add_link(
    diagram: Diagram,
    a: str,
    b: str,
    name: str | None,
    kind: str,
    taken: Collection[str] = (),
) -> tuple[Diagram, str]:
    """The diagram with a new link from block `a` to block `b` (as `Diagram.add_interface`),
    with an id that is none of `taken` (`free_link_id`), and that id."""
    out, new = diagram.add_interface(a, b, name, kind)
    iid = free_link_id(diagram, taken)
    if iid != new.id:
        out = replace(out, interfaces=(*out.interfaces[:-1], replace(new, id=iid)))
    return out, iid


def cut_links(before: Diagram, after: Diagram, names: Collection[str]) -> CutLinks:
    """What the Cut of the items `names` took away when it made `after` of `before`
    (`CutLinks`): the links of `before` that `after` does not have, and their pairs."""
    gone = tuple(i for i in before.interfaces if after.interface(i.id) is None)
    ids = {i.id for i in gone}
    pairs = tuple((a.id, b.id) for a, b in before.redundant_pairs() if a.id in ids or b.id in ids)
    items = tuple(x.name for x in before.part(names).items())
    homes = []
    for x in before.items():
        frame = x.subsystem if isinstance(x, Block) else x.parent
        if x.name in items and frame is not None and frame not in items:
            homes.append((x.name, frame))
    return CutLinks(items, gone, pairs, tuple(homes))


def _home(diagram: Diagram, homes: Sequence[tuple[str, str]]) -> Diagram:
    """The diagram with each pasted item of `homes` back in its frame, where that frame is still
    there and not folded (a block pasted into a folded frame would not be drawn, HF4-13)."""
    where = {n: f for n, f in homes if diagram.subsystem(f) and not is_folded(diagram, f)}
    if not where:
        return diagram
    return replace(
        diagram,
        subsystems=tuple(
            replace(s, parent=where[s.name]) if s.name in where else s for s in diagram.subsystems
        ),
        blocks=tuple(
            replace(b, subsystem=where[b.name]) if b.name in where else b for b in diagram.blocks
        ),
    )


def _is_move(diagram: Diagram, part: Diagram, cut: CutLinks | None) -> bool:
    """True when the paste of `part` is the move back of the items that `cut` took away: every
    item is one of the cut ones and no item's name is taken in `diagram`."""
    moved = {x.name for x in part.items()}
    return cut is not None and moved == set(cut.names) and not moved & diagram.names()


def _contains(outer: Box, inner: Box) -> bool:
    return (
        outer.x <= inner.x
        and outer.y <= inner.y
        and inner.x + inner.width <= outer.x + outer.width
        and inner.y + inner.height <= outer.y + outer.height
    )


def _shifted(b: Box, dx: float, dy: float) -> Box:
    return Box(b.x + dx, b.y + dy, b.width, b.height)


def _drawn(diagram: Diagram) -> tuple[list[Box], list[tuple[str, Box]]]:
    """What the canvas draws of `diagram`: the boxes (the blocks and the folded frames, which are
    drawn as one box) and the open frames (name, box). Items inside a folded frame are not
    drawn."""
    boxes = [b.box for b in diagram.blocks if b.box is not None and not diagram.fold_of(b.name)]
    frames: list[tuple[str, Box]] = []
    for s in diagram.subsystems:
        if s.box is None or diagram.fold_of(s.name):
            continue
        if s.folded:
            boxes.append(s.box)
        else:
            frames.append((s.name, s.box))
    return boxes, frames


def paste_offset(diagram: Diagram, part: Diagram, cut: CutLinks | None) -> tuple[float, float]:
    """Where the paste of `part` goes (VIS3-01, VIS3-22), as the move (dx, dy) from the places
    in the clipboard. The paste back of cut items (`paste_cut` makes it a move) goes to their old
    places when those are free. Otherwise the paste goes `k` steps of `PASTE_STEP` right and
    down, with the smallest `k` (1 to `PASTE_TRIES`) for which no pasted box lies on a drawn
    block or frame box and no pasted item cuts across a frame (a pasted item may lie inside the
    frame that held it before the Cut); failing that, the smallest `k` for which no pasted box
    lies on a box; failing that, to the right of the whole diagram. So a second paste never
    lands on the first one."""
    pasted_boxes, pasted_frames = _drawn(part)
    if not pasted_boxes and not pasted_frames:
        return PASTE_STEP, PASTE_STEP
    boxes, frames = _drawn(diagram)
    move = _is_move(diagram, part, cut)
    own: dict[str, set[str]] = {}  # the frames that may hold a pasted top item (its old frame)
    if move and cut is not None:
        for item, frame in cut.homes:
            if diagram.subsystem(frame) is not None:
                own[item] = {frame, *diagram.path(frame)}
    tops = [
        (x.name, x.box)
        for x in part.items()
        if x.box is not None
        and (x.subsystem if isinstance(x, Block) else x.parent) is None
        and not part.fold_of(x.name)
    ]

    def free_of_boxes(dx: float, dy: float) -> bool:
        mine = [_shifted(b, dx, dy) for b in pasted_boxes]
        mine += [_shifted(b, dx, dy) for _, b in pasted_frames]
        return not any(_overlap(m, b) for m in mine for b in boxes)

    def clear_of_frames(dx: float, dy: float) -> bool:
        for name, b in tops:
            here = _shifted(b, dx, dy)
            allowed = own.get(name, set())
            for frame, fb in frames:
                if not _overlap(here, fb):
                    continue
                if frame in allowed and _contains(fb, here):
                    continue
                return False
        return True

    steps = [k * PASTE_STEP for k in range(0 if move else 1, PASTE_TRIES + 1)]
    loose: float | None = None
    for d in steps:
        if free_of_boxes(d, d):
            if clear_of_frames(d, d):
                return d, d
            if loose is None:
                loose = d
    if loose is not None:
        return loose, loose
    every = [*boxes, *(b for _, b in frames)]
    mine = bounds(part, [x.name for x in part.items()])
    if not every or mine is None:
        return PASTE_STEP, PASTE_STEP
    right = max(b.x + b.width for b in every)
    return snap(right + 4 * GRID - mine.x), 0.0


def paste_cut(
    diagram: Diagram,
    part: Diagram,
    cut: CutLinks | None,
    dx: float,
    dy: float,
    taken: Collection[str] = (),
) -> tuple[Diagram, list[str], LinksBack | None]:
    """The diagram with the copied or cut items `part` pasted, moved by (dx, dy), and the new
    names (as `Diagram.paste`). When `cut` is what the Cut of these items took away and every
    item gets its own name back (they are not in the diagram: the paste is a move), each link
    of the Cut comes back whose blocks are all there: with its own id when that id is free (the
    harnesses that build it and its requirement IDs hold), else with the next free id; its
    redundant pair comes back when the partner is there and free. A link to a block that is
    no longer in the diagram stays away and is named. Otherwise (a Copy, or the names are
    taken: the paste is a copy) the paste is that of `Diagram.paste` and the third value is
    None: a copy never takes the id of a link. A renumbered link takes none of `taken`
    (`free_link_id`, HF5-11)."""
    moved = [x.name for x in part.items()]
    if cut is None or not _is_move(diagram, part, cut):
        out, names = diagram.paste(part, dx, dy)
        return out, names, None
    out, names = diagram.paste(replace(part, interfaces=()), dx, dy)
    out = _home(out, cut.homes)
    inside = set(moved)
    back: list[Interface] = []
    gone: list[tuple[str, str]] = []
    for i in cut.links:
        missing = [e for e in (i.from_block, i.to_block) if e not in inside and not out.block(e)]
        if missing:
            gone.append((i.id, missing[0]))
            continue
        both = i.from_block in inside and i.to_block in inside
        route = tuple((x + dx, y + dy) for x, y in i.route) if both else i.route
        back.append(replace(i, route=route, redundant_with=None))
    # the free ids first, so that a renumbered link never takes the id of a later one
    keep = [i for i in back if out.interface(i.id) is None]
    out = replace(out, interfaces=(*out.interfaces, *keep))
    ids = {i.id: i.id for i in keep}
    renumbered: list[tuple[str, str]] = []
    for i in back:
        if i.id in ids:
            continue
        new = free_link_id(out, taken)
        out = replace(out, interfaces=(*out.interfaces, replace(i, id=new)))
        ids[i.id] = new
        renumbered.append((i.id, new))
    cut_ids = {i.id for i in cut.links}
    pairs: list[tuple[str, str]] = []
    for a, b in cut.pairs:
        na = ids.get(a, None if a in cut_ids else a)
        nb = ids.get(b, None if b in cut_ids else b)
        if na is None or nb is None or out.interface(na) is None or out.interface(nb) is None:
            continue
        try:
            marked = out.mark_redundant(na, nb)
        except BlocksError:  # both are paired with another link now: the pair stays away
            continue
        if marked != out:
            out = marked
            pairs.append((na, nb))
    same = tuple(i.id for i in keep)
    return out, names, LinksBack(same, tuple(renumbered), tuple(gone), tuple(pairs))


# ---- the bend points of a link (`Interface.route`) --------------------------------------------


def _link(diagram: Diagram, iid: str) -> Interface:
    i = diagram.interface(iid)
    if i is None:
        raise BlocksError(f"{iid}: the diagram has no interface of that id.")
    return i


def _centre(diagram: Diagram, block: str) -> tuple[float, float] | None:
    b = diagram.block(block)
    return None if b is None or b.box is None else b.box.centre


def _bend_index(diagram: Diagram, i: Interface, pt: tuple[float, float]) -> int:
    """Where a new bend point `pt` goes in the route of `i`: between the two points of the line
    (the block centres at the ends) that it lengthens least."""
    ends = [_centre(diagram, i.from_block), *i.route, _centre(diagram, i.to_block)]
    pts = [p for p in ends if p is not None]
    if len(pts) < 2:
        return len(i.route)

    def dist(a: tuple[float, float], b: tuple[float, float]) -> float:
        return float(((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5)

    first = 1 if ends[0] is not None else 0  # the index in `pts` of route[0]
    best, where = None, len(i.route)
    for k in range(1, len(pts)):
        more = dist(pts[k - 1], pt) + dist(pt, pts[k]) - dist(pts[k - 1], pts[k])
        if best is None or more < best:
            best, where = more, max(0, min(len(i.route), k - first))
    return where


def add_bend(diagram: Diagram, iid: str, pt: tuple[float, float]) -> tuple[Diagram, int]:
    """A new bend point of the link `iid` at `pt` (on the grid), between the points of its line
    that it lengthens least. Returns the diagram and the index of the point in the route."""
    i = _link(diagram, iid)
    p = (snap(pt[0]), snap(pt[1]))
    k = _bend_index(diagram, i, p)
    route = (*i.route[:k], p, *i.route[k:])
    return diagram.update_interface(replace(i, route=route)), k


def move_bend(diagram: Diagram, iid: str, index: int, pt: tuple[float, float]) -> Diagram:
    """The bend point `index` of the link `iid` at `pt` (on the grid)."""
    i = _link(diagram, iid)
    if not 0 <= index < len(i.route):
        raise BlocksError(f"{iid} has no bend point {index + 1}.")
    route = list(i.route)
    route[index] = (snap(pt[0]), snap(pt[1]))
    return diagram.update_interface(replace(i, route=tuple(route)))


def remove_bend(diagram: Diagram, iid: str, index: int) -> Diagram:
    """The link `iid` without its bend point `index`."""
    i = _link(diagram, iid)
    if not 0 <= index < len(i.route):
        raise BlocksError(f"{iid} has no bend point {index + 1}.")
    return diagram.update_interface(replace(i, route=i.route[:index] + i.route[index + 1 :]))


def straighten(diagram: Diagram, iid: str) -> Diagram:
    """The link `iid` without bend points: drawn again by the router."""
    return diagram.update_interface(replace(_link(diagram, iid), route=()))


# ---- fold a subsystem (R59) ----------------------------------------------------------------------
def fold(diagram: Diagram, names: Collection[str]) -> Diagram:
    """Fold the subsystems `names` (a block, an unknown name or a folded subsystem is left as it
    is): each is drawn as one box (`hds.block_outputs.folded_size`, on the grid) at the top left
    corner of its frame. What it holds keeps its places."""
    out = diagram
    for n in names:
        s = out.subsystem(n)
        if s is None or s.folded:
            continue
        out = out.update_subsystem(replace(s, folded=True))
        if s.box is not None:
            w, h = folded_size(out, n)
            w, h = math.ceil(w / GRID) * GRID, math.ceil(h / GRID) * GRID
            out = out.with_boxes({n: Box(s.box.x, s.box.y, w, h)})
    return fit_frames(out)


def unfold(diagram: Diagram, names: Collection[str]) -> Diagram:
    """Unfold the subsystems `names` (others are left as they are): each frame grows from its
    box round what it holds (`fit_frames`)."""
    out = diagram
    for n in names:
        s = out.subsystem(n)
        if s is not None and s.folded:
            out = out.update_subsystem(replace(s, folded=False))
    return fit_frames(out)


def unfold_for(diagram: Diagram, names: Collection[str]) -> Diagram:
    """The diagram with every folded subsystem that hides one of the blocks or subsystems
    `names` unfolded (Find, a link that New harness shows: the item is drawn again). The same
    diagram when none is hidden."""
    hiding = {
        p
        for n in names
        for p in diagram.path(n)
        if (s := diagram.subsystem(p)) is not None and s.folded
    }
    return unfold(diagram, sorted(hiding)) if hiding else diagram


def folded_holders(diagram: Diagram, subsystem: str | None) -> list[str]:
    """The folded subsystems among `subsystem` and those that hold it, outermost first: what
    moves into `subsystem` is not drawn while one of them is folded."""
    if subsystem is None or diagram.subsystem(subsystem) is None:
        return []
    return [
        p
        for p in (*diagram.path(subsystem), subsystem)
        if (s := diagram.subsystem(p)) is not None and s.folded
    ]


def unfold_into(diagram: Diagram, subsystem: str | None) -> Diagram:
    """The diagram with the subsystem `subsystem` unfolded, and every folded one that holds it:
    what moves into it is drawn (HF4-13). The same diagram when none of them is folded."""
    hiding = folded_holders(diagram, subsystem)
    return unfold(diagram, hiding) if hiding else diagram


def is_folded(diagram: Diagram, subsystem: str) -> bool:
    """True when the subsystem `subsystem` is folded or inside a folded one."""
    s = diagram.subsystem(subsystem)
    return s is not None and (s.folded or diagram.fold_of(subsystem) is not None)


def hidden(diagram: Diagram, keys: Collection[str]) -> list[str]:
    """The names of the blocks and subsystems that the item keys `keys` (`block:OBC`,
    `subsystem:Power`, `interface:IF-1`: its two blocks) name."""
    out: list[str] = []
    for key in keys:
        kind, _, name = key.partition(":")
        if kind == "interface":
            i = diagram.interface(name)
            out += [] if i is None else list(i.ends)
        elif kind in ("block", "subsystem"):
            out.append(name)
    return [n for n in dict.fromkeys(out) if diagram.fold_of(n) is not None]


# ---- several items at once (roadmap R69) ---------------------------------------------------
Item = Block | Interface | Subsystem
# One change of `edit_many`: the item changed (the same item: it has it already), or None when
# the change does not fit the item (a model on a block whose type has no models, a requirement ID
# on a subsystem).
Change = Callable[[Diagram, Item], Item | None]


@dataclass(frozen=True)
class Edited:
    """The result of `edit_many`: the new diagram, the items that changed and those that the
    change does not fit (block names, interface ids, subsystem names, in the given order)."""

    diagram: Diagram
    changed: tuple[str, ...]
    skipped: tuple[str, ...]


def _item(diagram: Diagram, kind: str, name: str) -> Item:
    item: Item | None = {
        "block": diagram.block,
        "interface": diagram.interface,
        "subsystem": diagram.subsystem,
    }[kind](name)
    if item is None:
        raise BlocksError(f"{name}: the diagram has no {kind} of that name.")
    return item


def edit_many(diagram: Diagram, items: Sequence[tuple[str, str]], change: Change) -> Edited:
    """`change` on each of `items` ((kind, name): kind `block`, `interface` or `subsystem`), in
    one new diagram. An item that the change does not fit is left as it is and named in
    `skipped`; an item that has the value already is in neither list."""
    out = diagram
    changed: list[str] = []
    skipped: list[str] = []
    for kind, name in items:
        old = _item(out, kind, name)
        new = change(out, old)
        if new is None:
            skipped.append(name)
            continue
        if new == old:
            continue
        if isinstance(new, Block):
            out = out.update_block(new)
        elif isinstance(new, Interface):
            out = out.update_interface(new)
        else:
            out = out.update_subsystem(new)
        changed.append(name)
    return Edited(out, tuple(changed), tuple(skipped))


def set_type(key: str) -> Change:
    """The type `key` on each block (or each link): a block whose new type has no models loses
    its models, as in the Properties of one block. A subsystem has no type."""

    def change(d: Diagram, item: Item) -> Item | None:
        if isinstance(item, Block):
            types = d.types
            keep = types.has_models(key, item.models) if types.is_block_type(key) else True
            return replace(item, type=key, models=item.models if keep else ())
        if isinstance(item, Interface):
            return replace(item, type=key)
        return None

    return change


def set_model(model: str, on: bool) -> Change:
    """Add the model `model` to each block (`on`) or take it away. A block whose type has no
    models (an EGSE, GSE or facility type) does not get one: it is skipped."""

    def change(d: Diagram, item: Item) -> Item | None:
        if not isinstance(item, Block):
            return None
        if not on:
            return replace(item, models=tuple(m for m in item.models if m != model))
        if model in item.models:
            return item
        if d.types.is_block_type(item.type) and not d.types.has_models(item.type):
            return None
        return replace(item, models=d.types.sort_models((*item.models, model)))

    return change


def set_subsystem(subsystem: str | None) -> Change:
    """Move each block into the subsystem `subsystem` (None: the top of the diagram)."""

    def change(d: Diagram, item: Item) -> Item | None:
        return replace(item, subsystem=subsystem) if isinstance(item, Block) else None

    return change


def set_req(rid: str, on: bool) -> Change:
    """Add the requirement ID `rid` to each block and link (`on`, at the end of its list) or
    take it away. A subsystem has no requirement IDs."""

    def change(d: Diagram, item: Item) -> Item | None:
        if isinstance(item, Subsystem):
            return None
        if on:
            return item if rid in item.reqs else replace(item, reqs=(*item.reqs, rid))
        return replace(item, reqs=tuple(r for r in item.reqs if r != rid))

    return change


def set_field(name: str, value: FieldValue | None) -> Change:
    """The own field `name` of each block or link set to `value` (None: taken away)."""

    def change(d: Diagram, item: Item) -> Item | None:
        if isinstance(item, Subsystem):
            return None
        return replace(item, fields=with_field(item.fields, name, value))

    return change


def set_notes(notes: str | None) -> Change:
    """The notes of each block, link and subsystem set to `notes` (None: no notes)."""

    def change(d: Diagram, item: Item) -> Item | None:
        return replace(item, notes=notes)

    return change
