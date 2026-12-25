# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Where a paste goes (`paste_offset`: on no block) and the Paste after a Cut (roadmap R87,
`paste_cut`): a move, with the cut links back on the blocks that are still there."""

from __future__ import annotations

from collections.abc import Collection, Sequence
from dataclasses import replace

from hds.block_edit.base import GRID, PASTE_STEP, PASTE_TRIES, _overlap, bounds, snap
from hds.block_edit.folding import is_folded
from hds.block_edit.links import CutLinks, LinksBack, free_link_id
from hds.blocks import (
    Block,
    BlocksError,
    Box,
    Diagram,
    Interface,
)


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
