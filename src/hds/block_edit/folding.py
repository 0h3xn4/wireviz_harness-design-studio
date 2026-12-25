# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Folded subsystems (roadmap R59): fold and unfold a frame (`fold`, `unfold`, `unfold_for`,
`unfold_into`), the folded frames that hold an item (`folded_holders`, `is_folded`) and what a
fold hides (`hidden`)."""

from __future__ import annotations

import math
from collections.abc import Collection
from dataclasses import replace

from hds.block_edit.base import GRID, fit_frames
from hds.block_outputs import (
    folded_size,
)
from hds.blocks import (
    Box,
    Diagram,
)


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
