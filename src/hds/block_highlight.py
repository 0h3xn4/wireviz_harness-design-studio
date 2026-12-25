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
- **a harness kind** (R156; `Bench`, `FM`, a kind of `config/types.json`): the links that a
  harness of that kind builds, tied by id or by name as `blocks verify` ties them (`kind_links`),
  and the blocks at their ends, so that a test set-up (the bench, the EGSE) shows alone; a kind
  that builds no link says so in the state line;
- **across the boundary of a subsystem** (R170; `Payload`): the links with one block inside the
  subsystem (at any depth) and one outside (`hds.block_boundary`), the blocks at their ends and
  the frame of the subsystem, so that the interfaces between its team and the others show alone;
  a subsystem that no link crosses says so in the state line;
- **changed since a Git revision** (R73): the subsystems, blocks and links added or changed
  since the revision (`hds.block_changes`, as `blocks diff --since`), and the blocks at the ends
  of a changed link, so that the link reads; what was removed cannot be drawn, so the state line
  names it.

A subsystem frame stays as it is when it holds a highlighted block (at any depth), so that the
person still sees where the block is. A highlighted link behind a folded frame lights the line
that draws it (a bundle line "power (2 links)" when any of its links is lit) and the folded box
at its end, so that nothing lit is hidden (HF4-12); a lit link with both ends inside one folded
subsystem has no line, so the state line names it ("1 inside folded AOCS", HF9-23).

A picture of one subsystem (`subsystem_lit`) counts what is on its page, and says how many the
whole diagram has (HF9-08)."""

from __future__ import annotations

import re
from collections.abc import Collection, Sequence
from dataclasses import dataclass

from hds.block_boundary import crossing, subsystem_key
from hds.block_outputs import (
    FAINT_CHANGED_LEGEND,
    FAINT_LEGEND,
    Faint,
    drawn_lines,
    item_key,
    subsystem_view,
)
from hds.block_verify import DONE, OPEN, STARTED, ModelState, Verification
from hds.blocks import Block, Diagram, Interface
from hds.vocabulary import Types

TYPES = "types"
NOT_BUILT = "not_built"
EMPTY_FIELD = "empty_field"
REQUIREMENT = "requirement"
REDUNDANT = "redundant"
CHANGED = "changed"
HARNESS_KIND = "harness_kind"
BOUNDARY = "boundary"

#: the kinds of a highlight that count links only (their blocks are the ends of the links)
LINK_KINDS = (TYPES, NOT_BUILT, REDUNDANT, HARNESS_KIND, BOUNDARY)
#: the kinds of a highlight that the harnesses of the folder decide (`blocks verify`): not known
#: while the diagram has errors or a harness cannot be read
FROM_HARNESSES = (NOT_BUILT, HARNESS_KIND)


@dataclass(frozen=True)
class Highlight:
    """What the person chose to highlight: `kind` is one of `TYPES`, `NOT_BUILT`,
    `EMPTY_FIELD`, `REQUIREMENT`, `REDUNDANT`, `CHANGED`, `HARNESS_KIND` and `BOUNDARY`; `types`
    the interface type keys (for `TYPES`), `requirement` the requirement ID (for `REQUIREMENT`),
    `rev` the Git revision (for `CHANGED`), `harness_kind` the key of the harness kind (for
    `HARNESS_KIND`), `subsystem` the name of the subsystem (for `BOUNDARY`)."""

    kind: str
    types: tuple[str, ...] = ()
    requirement: str = ""
    rev: str = ""
    harness_kind: str = ""
    subsystem: str = ""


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
    hidden: tuple[tuple[str, int], ...] = ()  # (folded subsystem, lit links inside it), HF9-23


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
    diagram: Diagram, highlight: Highlight, links: Collection[str] | None
) -> tuple[set[str], set[str]]:
    """The names of the blocks and the ids of the links that `highlight` matches (not for
    `CHANGED`: `_changed`)."""
    kind = highlight.kind
    if kind in FROM_HARNESSES and links is None:  # not known: nothing is faint
        return {b.name for b in diagram.blocks}, {i.id for i in diagram.interfaces}
    if kind in LINK_KINDS:
        if kind == REDUNDANT:
            wanted = {i.id for pair in diagram.redundant_pairs() for i in pair}
        elif kind == BOUNDARY:
            wanted = {i.id for i in crossing(diagram, highlight.subsystem)}
        else:
            wanted = set(highlight.types) if kind == TYPES else set(links or ())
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
    from_harnesses: Collection[str] | None = None,
    changed: Collection[str] = (),
) -> Lit:
    """The items of `diagram` that `highlight` keeps as they are. `from_harnesses`: the ids of
    the interfaces that the harnesses give a highlight of `FROM_HARNESSES`: for `NOT_BUILT` those
    with no harness yet for the model shown (`open_links`), for `HARNESS_KIND` those that a
    harness of the kind builds (`kind_links`); None: not known, for example while the diagram
    has errors: then every item stays as it is. `changed`: the `item_key` of the items added or
    changed since the revision (for `CHANGED`, `hds.block_changes.changed_keys`)."""
    if highlight.kind == CHANGED:
        blocks, links = _changed(diagram, changed)
    else:
        blocks, links = _matches(diagram, highlight, from_harnesses)
    counted = sum(diagram.block(n) is not None for n in blocks)
    shown = set(blocks)
    frames: set[str] = set()
    if highlight.kind == CHANGED:  # the ends of a changed link stay, so that it reads
        shown |= {
            n for i in diagram.interfaces if i.id in links for n in (i.from_block, i.to_block)
        }
        frames = {s.name for s in diagram.subsystems if item_key("subsystem", s.name) in changed}
    if highlight.kind == BOUNDARY and diagram.subsystem(highlight.subsystem) is not None:
        frames = {highlight.subsystem}  # the boundary itself stays, also with no link across
    keys = {item_key("block", n) for n in shown}
    keys |= {item_key("interface", n) for n in links}
    keys |= {item_key("subsystem", n) for n in _frames(diagram, shown) | frames}
    keys |= _folded_keys(diagram, links)
    return Lit(
        frozenset(keys),
        len(links),
        len(diagram.interfaces),
        counted,
        len(diagram.blocks),
        _hidden(diagram, links),
    )


def subsystem_lit(
    diagram: Diagram,
    highlight: Highlight,
    subsystem: str,
    from_harnesses: Collection[str] | None = None,
    changed: Collection[str] = (),
) -> Lit:
    """`lit` for the picture of the subsystem `subsystem` with its partners (`subsystem_view`, as
    `blocks export --subsystem` draws it): its keys and counts are those of the page, not of the
    whole diagram (HF9-08)."""
    return lit(subsystem_view(diagram, subsystem).diagram, highlight, from_harnesses, changed)


def _hidden(diagram: Diagram, links: Collection[str]) -> tuple[tuple[str, int], ...]:
    """The folded subsystems that hide lit `links` (both ends inside, so no line draws them),
    with how many, in the order of the file (HF9-23)."""
    drawn = drawn_lines(diagram)
    count: dict[str, int] = {}
    for i in diagram.interfaces:
        if i.id in links and i.id in drawn and drawn[i.id] is None:
            fold = diagram.fold_of(i.from_block)
            if fold is not None:
                count[fold] = count.get(fold, 0) + 1
    return tuple(count.items())


def hidden_note(got: Lit) -> str:
    """What the state line adds for lit links that a folded subsystem hides (HF9-23): ", 1 inside
    folded AOCS (on its subsystem picture)"; "" for none."""
    if not got.hidden:
        return ""
    parts = ", ".join(f"{n} inside folded {name}" for name, n in got.hidden)
    where = "its subsystem picture" if len(got.hidden) == 1 else "their subsystem pictures"
    return f", {parts} (on {where})"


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


def planned_models(diagram: Diagram) -> tuple[str, ...]:
    """The models that the blocks of `diagram` are planned for, in the order of the file. "Not
    built yet for FM" of a diagram with no FM block would read "the FM is complete" (HF9-09): a
    model that no block has is not offered for it."""
    return tuple(dict.fromkeys(m for b in diagram.blocks for m in b.models))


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


# ---- the links of one harness kind (roadmap R156) -------------------------------------------
def kind_links(verification: Verification, kind: str) -> set[str]:
    """The ids of the planned interfaces that a harness of the kind `kind` builds: those that
    `blocks verify` ties to it, by `harness.implements` or by the interface names of its ends
    (`Verification.covers`), whatever their state (a harness with no wire yet is part of the
    set-up too)."""
    return {
        iid
        for harness, ids in verification.covers.items()
        if verification.kinds.get(harness) == kind
        for iid in ids
    }


def harness_links(
    diagram: Diagram, highlight: Highlight, verification: Verification | None, model: str | None
) -> set[str] | None:
    """The links that the harnesses give `highlight` (`FROM_HARNESSES`, the `from_harnesses` of
    `lit`): not built yet for `model` (`open_links`) or built by a harness of the kind
    (`kind_links`); None for another highlight and while `verification` is not known."""
    if highlight.kind not in FROM_HARNESSES or verification is None:
        return None
    if highlight.kind == NOT_BUILT:
        return open_links(diagram, verification, model)
    return kind_links(verification, highlight.harness_kind)


def kinds_used(verification: Verification) -> tuple[str, ...]:
    """The harness kinds of the harnesses of the folder, in the order of the files."""
    return tuple(dict.fromkeys(k for k in verification.kinds.values() if k))


def kind_none_note(highlight: Highlight, got: Lit) -> str:
    """What the state line adds when a harness kind builds no link (R156): " (no harness of
    this kind builds a link)", so that 0 of 16 is not taken for a set-up that needs nothing;
    for a boundary that no link crosses (R170) " (no link crosses it)"; "" otherwise."""
    if got.links or highlight.kind not in (HARNESS_KIND, BOUNDARY):
        return ""
    if highlight.kind == BOUNDARY:
        return " (no link crosses it)"
    return " (no harness of this kind builds a link)"


# ---- a highlight in a picture of its own (roadmap R140) --------------------------------------
NOT_BUILT_WORD, EMPTY_FIELD_WORD, REDUNDANT_WORD = "not-built", "field-empty", "redundant"
REQ_PREFIX, TYPE_PREFIX, CHANGED_PREFIX = "req:", "type:", "changed:"
KIND_PREFIX, BOUNDARY_PREFIX = "kind:", "boundary:"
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
        f"is one of the words), {NOT_BUILT_WORD}, {EMPTY_FIELD_WORD}, {REDUNDANT_WORD}, "
        f"{REQ_PREFIX}ID, {CHANGED_PREFIX}REV, {KIND_PREFIX}KIND ({kind_choices(types)}) or "
        f"{BOUNDARY_PREFIX}SUBSYSTEM"
    )


def kind_choices(types: Types, used: Collection[str] = ()) -> str:
    """The harness kinds that `kind:KIND` takes, for a message: the kinds of the project that
    are not hidden, and each of `used`."""
    return ", ".join(types.offered_kinds(used)) or "none"


def kind_key(types: Types, word: str, used: Collection[str] = ()) -> str | None:
    """The key of the harness kind that `word` names: a kind of the project (its key, else its
    name; the case of letters does not matter) or one of `used` (the kinds of the harnesses);
    None for none of them."""
    keys = [*types.kind_keys(), *(k for k in used if k not in types.kind_keys())]
    if word in keys:
        return word
    folded = word.casefold()
    for key in keys:
        if folded in (key.casefold(), (types.kind_name(key) or "").casefold()):
            return key
    return None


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


def parse_highlight(
    text: str, types: Types, kinds: Collection[str] = (), subsystems: Sequence[str] = ()
) -> Highlight:
    """The highlight that `blocks export --highlight TEXT` names: `not-built`, `field-empty`,
    `redundant`, `req:ID`, `changed:REV` (Changed since… of the System tab, HF9-22),
    `kind:KIND` (a harness kind of the project or one of `kinds`, the kinds of the harnesses,
    R156), `boundary:NAME` (a subsystem of `subsystems`, R170), or interface types of the
    project (`power`, `power,data`, the name of a type, or `type:KEY` for a team type whose key
    is one of the words). Raises ValueError with the
    choices when TEXT names none of them."""
    word = text.strip()
    if word[: len(KIND_PREFIX)].casefold() == KIND_PREFIX:
        name = word[len(KIND_PREFIX) :].strip()
        key = kind_key(types, name, kinds) if name else None
        if key is None:
            raise ValueError(
                f"{text}: give a harness kind after kind: ({kind_choices(types, kinds)})."
            )
        return Highlight(HARNESS_KIND, harness_kind=key)
    if word[: len(BOUNDARY_PREFIX)].casefold() == BOUNDARY_PREFIX:
        name = word[len(BOUNDARY_PREFIX) :].strip()
        sub = subsystem_key(name, subsystems) if name else None
        if sub is None:
            known = ", ".join(subsystems) or "none: the diagram has no subsystem"
            raise ValueError(f"{text}: give a subsystem after boundary: ({known}).")
        return Highlight(BOUNDARY, subsystem=sub)
    if word.casefold() in HIGHLIGHT_WORDS:
        return Highlight(HIGHLIGHT_WORDS[word.casefold()])
    if word[: len(REQ_PREFIX)].casefold() == REQ_PREFIX:
        req = word[len(REQ_PREFIX) :].strip()
        if not req:
            raise ValueError(f"{text}: give the requirement ID after req: (req:REQ-PWR-010).")
        return Highlight(REQUIREMENT, requirement=req)
    if word[: len(CHANGED_PREFIX)].casefold() == CHANGED_PREFIX:
        rev = word[len(CHANGED_PREFIX) :].strip()
        if not rev:
            raise ValueError(f"{text}: give the Git revision after changed: (changed:v2).")
        return Highlight(CHANGED, rev=rev)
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
    "not built yet for FM" ("not built yet for every model" without `model`, HF9-10),
    "REQ-PWR-010", "changed since v2", "harness kind Bench", "across the boundary of
    Payload"."""
    kind = highlight.kind
    if kind == BOUNDARY:
        return f"across the boundary of {highlight.subsystem}"
    if kind == TYPES:
        return ", ".join(types.interface_type(k).name or k for k in highlight.types)
    if kind == HARNESS_KIND:
        return kind_name(highlight.harness_kind)
    if kind == REQUIREMENT:
        return highlight.requirement
    if kind == CHANGED:
        return f"changed since {highlight.rev}"
    name = KIND_NAMES[kind]
    if kind == NOT_BUILT:
        return f"{name} for {model or 'every model'}"
    return name


def kind_name(kind: str) -> str:
    """What a highlight of the harness kind `kind` shows, in a few words: "harness kind
    Bench" (the key, as the sidecars and the Inspector name it)."""
    return f"harness kind {kind}"


def _safe(text: str) -> str:
    return re.sub(r"[^\w.-]+", "-", text).strip("-.")


def changes_slug(rev: str) -> str:
    """The part of a file name that says that the picture marks the changes since the Git
    revision `rev` (Export picture with changes marked…, `blocks export --mark-changes`):
    `changes-since-v2`, so that the marked picture never replaces the plain one."""
    return "changes-since-" + (_safe(rev) or "rev")


def highlight_slug(highlight: Highlight, model: str | None = None) -> str:
    """The part of a file name that names `highlight`: `highlight-power`,
    `highlight-power-data`, `highlight-not-built` (`-FM` with `model`), `highlight-field-empty`,
    `highlight-redundant`, `highlight-req-REQ-PWR-010`, `highlight-changed-since-v2`,
    `highlight-kind-Bench`, `highlight-boundary-Payload`."""
    kind = highlight.kind
    if kind == TYPES:
        word = "-".join(_safe(k) for k in highlight.types)
    elif kind == BOUNDARY:
        word = "boundary-" + _safe(highlight.subsystem)
    elif kind == HARNESS_KIND:
        word = "kind-" + _safe(highlight.harness_kind)
    elif kind == REQUIREMENT:
        word = "req-" + _safe(highlight.requirement)
    elif kind == CHANGED:
        word = "changed-since-" + _safe(highlight.rev)
    else:
        word = {NOT_BUILT: NOT_BUILT_WORD, EMPTY_FIELD: EMPTY_FIELD_WORD}.get(kind, REDUNDANT_WORD)
        if kind == NOT_BUILT and model:
            word += "-" + _safe(model)
    return "highlight-" + (word or "items")


def counts_text(highlight: Highlight, got: Lit) -> str:
    """What a highlight keeps, counted: "14 of 52 links"; "2 of 9 blocks, 1 of 12 links"; for
    Changed since "1 block and 2 links outlined"."""
    if highlight.kind in LINK_KINDS:
        return f"{got.links} of {got.all_links} links"
    if highlight.kind == CHANGED:
        return (
            f"{got.blocks} block{'' if got.blocks == 1 else 's'} and "
            f"{got.links} link{'' if got.links == 1 else 's'} outlined"
        )
    return f"{got.blocks} of {got.all_blocks} blocks, {got.links} of {got.all_links} links"


def state_line(highlight: Highlight, what: str, got: Lit) -> str:
    """The line that names a highlight and counts what it keeps, as the head of the System tab
    says it: "Highlight: Power, 14 of 52 links"; "Highlight: field left empty, 2 of 9 blocks, 1 of
    12 links"; lit links behind a fold are named (`hidden_note`); a harness kind that builds no
    link says so (`kind_none_note`)."""
    return (
        f"Highlight: {what}, {counts_text(highlight, got)}"
        f"{kind_none_note(highlight, got)}{hidden_note(got)}"
    )


def page_line(highlight: Highlight, what: str, page: Lit, whole: Lit) -> str:
    """The state line of a picture of one subsystem (HF9-08): what is on the page, then what the
    whole diagram has: "Highlight: power, 2 of 4 links on this page (8 of 16 in the
    diagram)"."""
    if highlight.kind in LINK_KINDS:
        in_diagram = f"{whole.links} of {whole.all_links}"
    else:
        in_diagram = counts_text(highlight, whole).removesuffix(" outlined")
    return (
        f"Highlight: {what}, {counts_text(highlight, page)} on this page "
        f"({in_diagram} in the diagram){kind_none_note(highlight, whole)}{hidden_note(page)}"
    )


def faint_of(got: Lit, line: str, what: str, highlight: Highlight | None = None) -> Faint:
    """What a picture of the highlight needs (`hds.block_outputs.Faint`): the keys drawn as they
    are, the `line` for its legend (`state_line`) and the short `what` for the PDF title line.
    With `highlight`: Changed since says that faint is unchanged (what was removed is named in
    the row of the marks, HF9-21), and not built yet and a harness kind (R156) make the title
    line of a PDF name the Git state of the harnesses (HF9-05)."""
    if highlight is None:
        return Faint(got.keys, line, what)
    legend = FAINT_LEGEND
    if highlight.kind == CHANGED:
        legend = FAINT_CHANGED_LEGEND.format(rev=highlight.rev)
    boundary = highlight.subsystem if highlight.kind == BOUNDARY else ""  # CHKF-18
    return Faint(got.keys, line, what, legend, highlight.kind in FROM_HARNESSES, boundary)
