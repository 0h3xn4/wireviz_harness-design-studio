# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The edits of the links: a new link and its free id (`add_link`, `free_link_id`), the links of
a Cut (`cut_links`, `CutLinks`, `LinksBack`) and the bend points of a link (`add_bend`,
`move_bend`, `remove_bend`, `straighten`)."""

from __future__ import annotations

import re
from collections.abc import Collection
from dataclasses import dataclass, replace

from hds.block_edit.base import snap
from hds.blocks import (
    ID_PREFIX,
    Block,
    BlocksError,
    Diagram,
    Interface,
)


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
