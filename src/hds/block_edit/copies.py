# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Redundant copies of a block (roadmap R38: `copy_names`, `add_copies`, a free place next to it,
`free_place`), a new block on a free place (WALK-02: `add_block_beside`) and a subsystem inserted
from another `system.blocks.yaml` (roadmap R39: `insertion`, `Insertion`, `pin_devices`,
`insert_subsystem`)."""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, replace

from hds.block_edit.base import (
    COPY_GAP,
    FIRST_COPY,
    GRID,
    INSERT_GAP,
    MAX_COPIES,
    NEXT_COPY,
    _overlap,
    bounds,
    fit_frames,
    frame_at,
    placed,
    snap,
)
from hds.block_edit.links import add_link, free_link_id
from hds.block_outputs import BLOCK_H, BLOCK_W, block_size
from hds.blocks import (
    Block,
    BlocksError,
    Box,
    Diagram,
    Interface,
    block_name,
)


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


def _free_place(diagram: Diagram, anchor: Box, parent: str | None, first: Box | None = None) -> Box:
    """A place of the size of `anchor` next to it (below first) for a new block in the frame
    `parent`: on no block and in no other frame, and where the frames that grow round it run
    into nothing that they did not hold or touch before. Else the nearest place on no block and
    in no other frame (its frames grow over what is next to them). `first`: a place tried
    before all others."""
    frames = [parent, *diagram.path(parent)] if parent is not None else []
    ancestors = {f for f in frames if f is not None}
    blocks = [b.box for b in diagram.blocks if b.box is not None]
    foreign = [s.box for s in diagram.subsystems if s.box is not None and s.name not in ancestors]
    fallback: Box | None = None
    around = [
        Box(
            snap(anchor.x + i * (anchor.width + COPY_GAP)),
            snap(anchor.y + j * (anchor.height + COPY_GAP)),
            anchor.width,
            anchor.height,
        )
        for i, j in _AROUND
    ]
    for cand in [first, *around] if first is not None else around:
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


# The room between a block and a new block to its right (WALKWIN-09): wide enough that the
# subsystem frames round the two (FRAME_PAD on each side) never touch, with a grid step between.
BESIDE_GAP = 5 * GRID  # >= 2 * FRAME_PAD + GRID (46)


def add_block_beside(
    diagram: Diagram, kind: str, centre: tuple[float, float], beside: str | None = None
) -> tuple[Diagram, str]:
    """A new block of the type `kind` with a free name, as `add_block` makes it, on no block and
    in no frame that does not hold it (WALK-02: blocks added one after another by keyboard
    covered each other, and a frame drawn round them took in a block that it did not hold).
    Next to the block `beside` (to its right first, in its frame), else centred on `centre`
    when that place is free (in the frame under it), else at the nearest free place to it.
    Returns the diagram and the name."""
    name = diagram.free_name(diagram.types.block_type(kind).new_name)
    w, h = block_size(Block(name, kind, ()), types=diagram.types)
    w, h = max(w, BLOCK_W), max(h, BLOCK_H)
    width = snap(w + GRID / 2)
    anchor = diagram.block(beside) if beside is not None else None
    if anchor is not None and anchor.box is not None:
        a = anchor.box
        parent = anchor.subsystem
        first = Box(snap(a.x + a.width + BESIDE_GAP), a.y, width, h)
        start = Box(a.x, a.y, width, h)
    else:
        parent = frame_at(diagram, centre)
        first = start = Box(snap(centre[0] - w / 2), snap(centre[1] - h / 2), width, h)
    box = _free_place(diagram, start, parent, first)
    return fit_frames(diagram.add_block(Block(name, kind, (), parent, box=box))), name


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
    taken: Collection[str] = (),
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
    (`redundant_with`). No new link takes an id of `taken` (those that harnesses implement,
    `hds.block_edit.free_link_id`: E2E-S-04). Returns the diagram, the names of the copies and
    the ids of their links."""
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
            out, iid = add_link(out, a, b, iface.name, iface.type, taken)
            if redundant:
                new = out.interface(iid)
                assert new is not None
                out = out.update_interface(replace(new, redundant_with=iface.id))
            ids.append(iid)
    return fit_frames(out), made, ids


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
    target: Diagram,
    ins: Insertion,
    renames: Mapping[str, str] | None = None,
    taken: Collection[str] = (),
) -> tuple[Diagram, list[str], list[str]]:
    """The diagram `target` with the subsystem of `ins` (`insertion`) at its top, named as
    `ins.renames` with the changes `renames` (by the name in the source). The layout of the
    source moves as one to free ground right of the diagram (an empty diagram keeps it); each
    interface gets a new id, none of `taken` (E2E-S-04). A name that is empty, taken or given
    twice is refused with the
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
            id=free_link_id(out, taken),
            from_block=names[i.from_block],
            to_block=names[i.to_block],
            route=tuple((x + dx, y + dy) for x, y in i.route),
        )
        out = replace(out, interfaces=(*out.interfaces, link))
        ids.append(link.id)
    return fit_frames(out), [names[x.name] for x in part.items()], ids
