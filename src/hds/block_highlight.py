# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Highlight of the block diagram (roadmap R57, R140): which items of the block diagram stay as
they are while the rest is drawn faint, on the System tab and in a picture of the highlight.

A highlight is a view of the diagram, not a part of it: it is not saved (one diagram per project,
no stored views), and Find still finds a faint item. Export picture… of the System tab and
`blocks export --highlight WHAT` draw it into a picture of its own (`faint_of`, R140); the plain
export draws the whole diagram. One highlight at a time:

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

import re
from collections.abc import Collection, Sequence
from dataclasses import dataclass

from hds.block_outputs import Faint, drawn_lines, item_key
from hds.block_verify import DONE, OPEN, STARTED, ModelState, Verification
from hds.blocks import Block, Diagram, Interface
from hds.vocabulary import Types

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


# ---- the links not built yet (the System tab and `blocks export --highlight not-built`) ------
def only_started(states: Sequence[ModelState]) -> bool:
    """True when some of `states` are started (harnesses with no wire yet) and the others open:
    nothing of the link is built (HF5-02)."""
    return any(st.state == STARTED for st in states) and all(
        st.state in (STARTED, OPEN) for st in states
    )


def open_links(diagram: Diagram, verification: Verification, model: str | None) -> set[str]:
    """The ids of the interfaces with no harness yet, or only harnesses with no wire between the
    two blocks (HF5-02), for `model` (None: every model, as for the plan); a link that `model`
    does not need is not open."""
    out: set[str] = set()
    for i in diagram.interfaces:
        planned = verification.planned_of(i.id)
        if planned is None:
            out.add(i.id)
            continue
        shown = planned.shown(model)
        if not shown:  # the model shown does not need it
            continue
        built = any(st.state == DONE for st in shown)
        harnessed = any(st.harnesses for st in shown if st.state != OPEN)
        if only_started(shown) or not (built or harnessed):
            out.add(i.id)
    return out


# ---- a highlight in a picture of its own (roadmap R140) --------------------------------------
NOT_BUILT_WORD, EMPTY_FIELD_WORD, REDUNDANT_WORD = "not-built", "field-empty", "redundant"
REQ_PREFIX, TYPE_PREFIX = "req:", "type:"
#: the words of `blocks export --highlight` that are not interface types
HIGHLIGHT_WORDS = {
    NOT_BUILT_WORD: NOT_BUILT,
    EMPTY_FIELD_WORD: EMPTY_FIELD,
    REDUNDANT_WORD: REDUNDANT,
}
#: the short names of the kinds, as the Highlight menu of the System tab names them
KIND_NAMES = {
    NOT_BUILT: "not built yet",
    EMPTY_FIELD: "field left empty",
    REDUNDANT: "redundant pairs",
}


def highlight_choices(types: Types) -> str:
    """The choices of `blocks export --highlight`, in words, for a message."""
    keys = ", ".join(t.key for t in types.interface_types) or "none"
    return (
        f"an interface type of the project ({keys}; several with commas, type:KEY when a key "
        f"is one of the words), {NOT_BUILT_WORD}, {EMPTY_FIELD_WORD}, {REDUNDANT_WORD} "
        f"or {REQ_PREFIX}ID"
    )


def _type_key(types: Types, word: str) -> str | None:
    """The key of the interface type that `word` names: its key, else its name (the case of
    letters does not matter); None when no type of the project has it."""
    for t in types.interface_types:
        if t.key == word:
            return t.key
    folded = word.casefold()
    for t in types.interface_types:
        if folded in (t.key.casefold(), (t.name or "").casefold()):
            return t.key
    return None


def parse_highlight(text: str, types: Types) -> Highlight:
    """The highlight that `blocks export --highlight TEXT` names: `not-built`, `field-empty`,
    `redundant`, `req:ID`, or interface types of the project (`power`, `power,data`, the name of
    a type, or `type:KEY` for a team type whose key is one of the words). Raises ValueError with
    the choices when TEXT names none of them."""
    word = text.strip()
    if word.casefold() in HIGHLIGHT_WORDS:
        return Highlight(HIGHLIGHT_WORDS[word.casefold()])
    if word[: len(REQ_PREFIX)].casefold() == REQ_PREFIX:
        req = word[len(REQ_PREFIX) :].strip()
        if not req:
            raise ValueError(f"{text}: give the requirement ID after req: (req:REQ-PWR-010).")
        return Highlight(REQUIREMENT, requirement=req)
    if word[: len(TYPE_PREFIX)].casefold() == TYPE_PREFIX:
        word = word[len(TYPE_PREFIX) :]
    keys: list[str] = []
    for part in (p.strip() for p in word.split(",")):
        key = _type_key(types, part) if part else None
        if key is None:
            raise ValueError(f"{text}: give {highlight_choices(types)}.")
        if key not in keys:
            keys.append(key)
    return Highlight(TYPES, tuple(keys))


def highlight_name(highlight: Highlight, types: Types, model: str | None = None) -> str:
    """What `highlight` shows, in a few words, as the System tab names it: "Power, Data",
    "not built yet" ("not built yet for FM" with `model`), "REQ-PWR-010", "changed since v2"."""
    kind = highlight.kind
    if kind == TYPES:
        return ", ".join(types.interface_type(k).name or k for k in highlight.types)
    if kind == REQUIREMENT:
        return highlight.requirement
    if kind == CHANGED:
        return f"changed since {highlight.rev}"
    name = KIND_NAMES[kind]
    return f"{name} for {model}" if kind == NOT_BUILT and model else name


def _safe(text: str) -> str:
    return re.sub(r"[^\w.-]+", "-", text).strip("-.")


def highlight_slug(highlight: Highlight, model: str | None = None) -> str:
    """The part of a file name that names `highlight`: `highlight-power`,
    `highlight-power-data`, `highlight-not-built` (`-FM` with `model`), `highlight-field-empty`,
    `highlight-redundant`, `highlight-req-REQ-PWR-010`, `highlight-changed-since-v2`."""
    kind = highlight.kind
    if kind == TYPES:
        word = "-".join(_safe(k) for k in highlight.types)
    elif kind == REQUIREMENT:
        word = "req-" + _safe(highlight.requirement)
    elif kind == CHANGED:
        word = "changed-since-" + _safe(highlight.rev)
    else:
        word = {NOT_BUILT: NOT_BUILT_WORD, EMPTY_FIELD: EMPTY_FIELD_WORD}.get(kind, REDUNDANT_WORD)
        if kind == NOT_BUILT and model:
            word += "-" + _safe(model)
    return "highlight-" + (word or "items")


def state_line(highlight: Highlight, what: str, got: Lit) -> str:
    """The line that names a highlight and counts what it keeps, as the head of the System tab
    says it: "Highlight: Power, 14 of 52 links"; "Highlight: field left empty, 2 of 9 blocks, 1 of
    12 links"."""
    if highlight.kind in LINK_KINDS:
        return f"Highlight: {what}, {got.links} of {got.all_links} links"
    if highlight.kind == CHANGED:
        return (
            f"Highlight: {what}, {got.blocks} block{'' if got.blocks == 1 else 's'} and "
            f"{got.links} link{'' if got.links == 1 else 's'} outlined"
        )
    return (
        f"Highlight: {what}, {got.blocks} of {got.all_blocks} blocks, "
        f"{got.links} of {got.all_links} links"
    )


def faint_of(got: Lit, line: str, what: str) -> Faint:
    """What a picture of the highlight needs (`hds.block_outputs.Faint`): the keys drawn as they
    are, the `line` for its legend (`state_line`) and the short `what` for the PDF title line."""
    return Faint(got.keys, line, what)
