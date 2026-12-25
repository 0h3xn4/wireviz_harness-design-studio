# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""New blocks and frames (`add_block`, `add_linked_block`, `add_subsystem`) and the edits that
only move or resize the selection (roadmap R58: `align`, `spread`, `same_size`)."""

from __future__ import annotations

from collections.abc import Collection, Sequence

from hds.block_edit.base import (
    ALIGNS,
    FRAME_H,
    FRAME_W,
    GRID,
    NEW_SUBSYSTEM,
    SPREADS,
    _tops,
    fit_frames,
    frame_at,
    snap,
)
from hds.block_edit.links import add_link
from hds.block_outputs import (
    BLOCK_H,
    BLOCK_W,
    FRAME_HEAD,
    FRAME_PAD,
    block_size,
)
from hds.blocks import (
    Block,
    BlocksError,
    Box,
    Diagram,
    Subsystem,
)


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
