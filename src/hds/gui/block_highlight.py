# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Highlight on the System tab (roadmap R57): which items of the block diagram stay as they are
while the rest is drawn faint.

A highlight is a view of the diagram, not a part of it: it is not saved, the exported pictures
show the whole diagram, and Find still finds a faint item. One highlight at a time:

- **interface types** (one or more, from `config/types.json`): the links of these types and the
  blocks at their ends;
- **not built yet**: the links that have no harness yet for the model that Show shows, and the
  blocks at their ends;
- **a field left empty**: the blocks and links that have an own field of their type (R48) with
  no value;
- **a requirement ID**: the blocks and links that name it (R27; the case of letters does not
  matter);
- **redundant pairs** (R72): the links that are in a redundant pair (`redundant_with`) and the
  blocks at their ends;
- **changed since a Git revision** (R73): the subsystems, blocks and links added or changed
  since the revision (`hds.block_changes`, as `blocks diff --since`), and the blocks at the ends
  of a changed link, so that the link reads; what was removed cannot be drawn, so the state line
  names it.

A subsystem frame stays as it is when it holds a highlighted block (at any depth), so that the
person still sees where the block is. A highlighted link behind a folded frame lights the line
that draws it (a bundle line "power (2 links)" when any of its links is lit) and the folded box
at its end, so that nothing lit is hidden (HF4-12)."""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass

from hds.block_outputs import drawn_lines, item_key
from hds.blocks import Block, Diagram, Interface

TYPES = "types"
NOT_BUILT = "not_built"
EMPTY_FIELD = "empty_field"
REQUIREMENT = "requirement"
REDUNDANT = "redundant"
CHANGED = "changed"

#: the kinds of a highlight that count links only (their blocks are the ends of the links)
LINK_KINDS = (TYPES, NOT_BUILT, REDUNDANT)


@dataclass(frozen=True)
class Highlight:
    """What the person chose to highlight: `kind` is one of `TYPES`, `NOT_BUILT`,
    `EMPTY_FIELD`, `REQUIREMENT`, `REDUNDANT` and `CHANGED`; `types` the interface type keys
    (for `TYPES`), `requirement` the requirement ID (for `REQUIREMENT`), `rev` the Git revision
    (for `CHANGED`)."""

    kind: str
    types: tuple[str, ...] = ()
    requirement: str = ""
    rev: str = ""


@dataclass(frozen=True)
class Lit:
    """The result of a highlight: the keys of the items drawn as they are (`item_key`), and the
    counts for the state line (for `CHANGED`: the changed blocks and links, not the blocks that
    stay only as the end of a changed link)."""

    keys: frozenset[str]
    links: int
    all_links: int
    blocks: int
    all_blocks: int


def empty_fields(diagram: Diagram, item: Block | Interface) -> list[str]:
    """The names of the own fields that the type of `item` gives it and that have no value."""
    have = {name for name, _value in item.fields}
    return [f.name for f in diagram.fields_of(item) if f.name not in have]


def toggled(now: Highlight | None, type_key: str) -> Highlight | None:
    """The highlight after the interface type `type_key` was ticked or unticked: another kind
    of highlight gives way to the type; the last type unticked ends the highlight."""
    have = now.types if now is not None and now.kind == TYPES else ()
    types = tuple(t for t in have if t != type_key)
    if type_key not in have:
        types += (type_key,)
    return Highlight(TYPES, types) if types else None


def _changed(diagram: Diagram, changed: Collection[str]) -> tuple[set[str], set[str]]:
    """The names of the blocks and the ids of the links whose `item_key` is in `changed`."""
    links = {i.id for i in diagram.interfaces if item_key("interface", i.id) in changed}
    blocks = {b.name for b in diagram.blocks if item_key("block", b.name) in changed}
    return blocks, links


def _matches(
    diagram: Diagram, highlight: Highlight, open_links: Collection[str] | None
) -> tuple[set[str], set[str]]:
    """The names of the blocks and the ids of the links that `highlight` matches (not for
    `CHANGED`: `_changed`)."""
    kind = highlight.kind
    if kind == NOT_BUILT and open_links is None:  # not known: nothing is faint
        return {b.name for b in diagram.blocks}, {i.id for i in diagram.interfaces}
    if kind in LINK_KINDS:
        if kind == REDUNDANT:
            wanted = {i.id for pair in diagram.redundant_pairs() for i in pair}
        else:
            wanted = set(highlight.types) if kind == TYPES else set(open_links or ())
        found = [i for i in diagram.interfaces if (i.type if kind == TYPES else i.id) in wanted]
        ends = {name for i in found for name in (i.from_block, i.to_block)}
        return ends, {i.id for i in found}
    if kind == EMPTY_FIELD:
        return (
            {b.name for b in diagram.blocks if empty_fields(diagram, b)},
            {i.id for i in diagram.interfaces if empty_fields(diagram, i)},
        )
    want = highlight.requirement.strip().casefold()
    return (
        {b.name for b in diagram.blocks if want in {r.casefold() for r in b.reqs}},
        {i.id for i in diagram.interfaces if want in {r.casefold() for r in i.reqs}},
    )


def _frames(diagram: Diagram, blocks: set[str]) -> set[str]:
    """The subsystems that hold one of `blocks`, at any depth."""
    frames: set[str] = set()
    for name in blocks:
        b = diagram.block(name)
        frame = None if b is None else b.subsystem
        while frame is not None and frame not in frames:
            frames.add(frame)
            s = diagram.subsystem(frame)
            frame = None if s is None else s.parent
    return frames


def lit(
    diagram: Diagram,
    highlight: Highlight,
    open_links: Collection[str] | None = None,
    changed: Collection[str] = (),
) -> Lit:
    """The items of `diagram` that `highlight` keeps as they are. `open_links`: the ids of the
    interfaces with no harness yet for the model shown (for `NOT_BUILT`; None: not known, for
    example while the diagram has errors: then every item stays as it is). `changed`: the
    `item_key` of the items added or changed since the revision (for `CHANGED`,
    `hds.block_changes.changed_keys`)."""
    if highlight.kind == CHANGED:
        blocks, links = _changed(diagram, changed)
    else:
        blocks, links = _matches(diagram, highlight, open_links)
    counted = sum(diagram.block(n) is not None for n in blocks)
    shown = set(blocks)
    frames: set[str] = set()
    if highlight.kind == CHANGED:  # the ends of a changed link stay, so that it reads
        shown |= {
            n for i in diagram.interfaces if i.id in links for n in (i.from_block, i.to_block)
        }
        frames = {s.name for s in diagram.subsystems if item_key("subsystem", s.name) in changed}
    keys = {item_key("block", n) for n in shown}
    keys |= {item_key("interface", n) for n in links}
    keys |= {item_key("subsystem", n) for n in _frames(diagram, shown) | frames}
    keys |= _folded_keys(diagram, links)
    return Lit(frozenset(keys), len(links), len(diagram.interfaces), counted, len(diagram.blocks))


def _folded_keys(diagram: Diagram, links: set[str]) -> set[str]:
    """The keys that a folded subsystem (R59) adds for the lit `links`: the bundle line that
    draws each one, and the frames that hold an end inside a folded frame (HF4-12)."""
    keys: set[str] = set()
    drawn = drawn_lines(diagram)
    hidden: set[str] = set()  # the ends of lit links inside a folded frame
    for iid in links:
        line = drawn.get(iid)
        if line is not None:
            keys.add(item_key("interface", line))  # the bundle line that draws it
        i = diagram.interface(iid)
        if i is not None:
            hidden |= {e for e in (i.from_block, i.to_block) if diagram.fold_of(e) is not None}
    keys |= {item_key("subsystem", n) for n in _frames(diagram, hidden)}
    return keys
