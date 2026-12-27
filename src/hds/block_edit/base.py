# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The geometry of the block diagram editor: the grid and the sizes, snap to the grid, the place
of every block and frame (`placed`), the frame under a point (`frame_at`), the frames grown
round what they hold (`fit_frames`), drag and drop (`drop`), the arrow keys (`nudge`), the
reading order of the Tab key (`reading_order`, `next_in_order`), resize, and the overlap and
bounds of boxes.

The base of `hds.block_edit` (roadmap R160): it imports no other module of the package."""

from __future__ import annotations

from collections.abc import Collection, Sequence

from hds.block_outputs import (
    FRAME_HEAD,
    FRAME_PAD,
    layout,
)
from hds.blocks import (
    Box,
    Diagram,
    Subsystem,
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
    item without a place has none. Worked out once for the last diagram asked (the System tab
    asks it several times per change, LAG2-04)."""
    last = _READING_ORDER
    if last and last[0][0] is diagram:
        return list(last[0][1])
    out = _reading_order(diagram)
    last[:] = [(diagram, tuple(out))]
    return out


_READING_ORDER: list[tuple[Diagram, tuple[str, ...]]] = []  # the last diagram and its order


def _reading_order(diagram: Diagram) -> list[str]:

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


def _overlap(a: Box, b: Box) -> bool:
    return (
        a.x < b.x + b.width
        and b.x < a.x + a.width
        and a.y < b.y + b.height
        and b.y < a.y + a.height
    )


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
