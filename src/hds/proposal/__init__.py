# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Propose harnesses… (roadmap R222): which links of the block diagram go together into one
harness, for the goals a person picks and puts in order.

The links not built yet are grouped into harnesses, per kind; the person reviews the proposal,
changes it (box connectors, links together or alone, names, ticks) and creates the ticked rows.
They are created as New harnesses… creates them (`hds.block_harness.make_harnesses`): end
connectors from the library devices and the sidecar fields `harness.kind` and
`harness.implements`, no wire (CLAUDE.md rule 1). Nothing is written by `propose`.

The goals (`GOALS`): fewest harnesses, power and signals apart, at most N plugs per harness, one
link type per harness, inside one subsystem. An earlier goal counts more than all later ones
together; the score says what each later goal lost and what meeting it would cost (`GoalResult`).
The rules that every proposal keeps: one plug per box connector, one kind per harness, redundant
links apart, built links stay as they are, a harness is one piece. A box connector that HDS
cannot tell is asked (`Ask`), never guessed."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from typing import Any

from hds.block_harness import BatchRow, EndChoice, name_series, next_harness_name, next_names
from hds.block_verify import Verification
from hds.blocks import Diagram
from hds.library import Library
from hds.proposal.links import (
    APART,
    ASK,
    FEWEST,
    FILL_IN,
    GOAL_NAMES,
    GOAL_TIPS,
    GOALS,
    KIND_TO_CHOOSE,
    NO_DEVICE,
    ONE_TYPE,
    PLUGS,
    SUBSYSTEM,
    Ask,
    BoxUse,
    Built,
    Inputs,
    Link,
    Settings,
    Skipped,
    gather,
    goal_name,
    link_order,
    wrong_choices,
)
from hds.proposal.project import (
    TEAM_GOALS_FILE,
    ProjectFacts,
    TeamGoals,
    category_note,
    category_pairs,
    check_team_goals,
    kept_categories,
    read_facts,
    read_team_goals,
    write_team_goals,
)
from hds.proposal.search import Node, Search, crosses, plug_count

__all__ = [
    "APART",
    "FEWEST",
    "FILL_IN",
    "GOALS",
    "GOAL_NAMES",
    "GOAL_TIPS",
    "ONE_TYPE",
    "PLUGS",
    "SUBSYSTEM",
    "Ask",
    "BoxUse",
    "Built",
    "GoalResult",
    "Inputs",
    "ProjectFacts",
    "Proposal",
    "Row",
    "Settings",
    "Skipped",
    "alternatives",
    "batch_rows",
    "first_names",
    "category_note",
    "category_pairs",
    "kept_categories",
    "check_team_goals",
    "read_team_goals",
    "write_team_goals",
    "TEAM_GOALS_FILE",
    "TeamGoals",
    "gather",
    "goal_name",
    "goals_sentence",
    "propose",
    "propose_for",
    "read_facts",
    "record_dict",
    "record_text",
    "wrong_choices",
]


@dataclass(frozen=True)
class Row:
    """One proposed harness: its name and kind, its links, its plugs (`PCDU J2`, `TRX (to fill
    in)`), why its links are together, what it does not meet (`problems`), whether it is ticked
    (a link whose box connector a built harness takes already starts unticked) and its ends as
    New harness… takes them."""

    name: str
    kind: str | None
    links: tuple[str, ...]
    labels: tuple[str, ...]
    plugs: tuple[str, ...]
    why: tuple[str, ...]
    problems: tuple[str, ...]
    tick: bool
    ends: tuple[EndChoice, ...]
    # its links go to blocks without models (test equipment): the person may choose its kind
    free_kind: bool = False

    @property
    def key(self) -> tuple[str | None, tuple[str, ...]]:
        return self.kind, self.links

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "kind": self.kind,
            "links": list(self.links),
            "plugs": list(self.plugs),
            "why": list(self.why),
            "problems": list(self.problems),
            "tick": self.tick,
        }


@dataclass(frozen=True)
class GoalResult:
    """How the proposal does on one used goal: `value` (0: met; for Fewest harnesses the number
    of harnesses), the words, and, for a goal that is not met, what meeting it costs."""

    goal: str
    value: int
    text: str
    cost: str = ""
    # why the goal could not be judged (no segregation file, no pin roles): then it is neither
    # met nor not met (PRW-01)
    unchecked: str = ""
    # how far the goal is broken, summed over the harnesses (VAL3-09): the plugs over the
    # limit, the link types beyond one per harness, the pairs of links in one harness whose
    # categories the project keeps apart; None for a goal without such a size
    breach: int | None = None

    @property
    def met(self) -> bool:
        return not self.unchecked and (self.goal == FEWEST or self.value == 0)

    def to_dict(self) -> dict[str, Any]:
        value = None if self.unchecked else self.value
        out: dict[str, Any] = {"goal": self.goal, "value": value, "text": self.text}
        if self.breach is not None and not self.unchecked:
            out["breach"] = self.breach
        if self.cost:
            out["cost"] = self.cost
        return out


@dataclass(frozen=True)
class Proposal:
    """The proposed harnesses, with what was asked, what is built, left out or to choose, the
    score per goal and the notes (a goal that could not be used, and why)."""

    settings: Settings
    rows: tuple[Row, ...]
    asks: tuple[Ask, ...]
    built: tuple[Built, ...]
    skipped: tuple[Skipped, ...]
    results: tuple[GoalResult, ...]
    notes: tuple[str, ...] = ()
    unticked_goals: tuple[str, ...] = field(default=())

    @property
    def count(self) -> int:
        return len(self.rows)

    def summary(self) -> str:
        """One line: `7 harnesses; At most 4 plugs per harness: met; ...`."""
        if not self.rows:
            if self.built and not self.skipped:
                n = len(self.built)
                return f"Nothing to propose: every link is built ({n}, see Built already)."
            return "Nothing to propose: no link needs a harness here."
        parts = [f"{self.count} harness" + ("" if self.count == 1 else "es")]
        parts += [r.text for r in self.results if r.goal != FEWEST]
        return "; ".join(parts)

    def to_dict(self) -> dict[str, Any]:
        s = self.settings
        return {
            "goals": list(s.used_goals()),
            "max_plugs": s.max_plugs,
            "same_for_models": s.same_for_models,
            "model": s.model,
            "harnesses": [r.to_dict() for r in self.rows],
            "to_choose": [
                {
                    "link": a.link,
                    "block": a.block,
                    "device": a.device,
                    "choices": list(a.choices),
                    "named": list(a.named),
                    "chosen": a.chosen,
                }
                for a in self.asks
            ],
            "built": [
                {"link": b.link, "kind": b.kind, "harnesses": list(b.harnesses)} for b in self.built
            ],
            "left_out": [{"link": x.link, "why": x.why} for x in self.skipped],
            "score": [r.to_dict() for r in self.results],
            "notes": list(self.notes),
        }

    def text(self) -> str:
        """The proposal for the command line."""
        out = [goals_sentence(self.settings)]
        for r in self.rows:
            mark = "" if r.tick else " (not ticked)"
            out.append(f"{r.name}  {r.kind or 'no kind'}  {', '.join(r.links)}{mark}")
            out.append(f"    plugs ({len(r.plugs)}): {', '.join(r.plugs)}")
            out += [f"    together: {w}" for w in r.why]
            out += [f"    note: {p}" for p in r.problems]
        if any(a.open for a in self.asks):
            out.append(
                "To choose (--port LINK:BLOCK=CONNECTOR; nothing after = for a connector to "
                "fill in):"
            )
            for a in self.asks:
                if a.open:
                    out.append(f"    {a.text()}:")
                    out += [f"        {a.choice_text(c)}" for c in a.choices]
        for a in self.asks:
            if not a.open:
                what = a.chosen or "a connector to fill in"
                out.append(f"Chosen: {a.label} at {a.block}: {what}")
        for b in self.built:
            out.append(
                f"Built already: {b.label} ({b.kind or 'any kind'}: {', '.join(b.harnesses)})"
            )
        out += [f"Left out: {x.label}: {x.why}" for x in self.skipped]
        out += [f"Note: {n}" for n in self.notes]
        out.append("Score: " + self.summary())
        out += [f"    {r.cost}" for r in self.results if r.cost]
        return "\n".join(out)


def goals_sentence(settings: Settings) -> str:
    """The goals as one sentence: `Power and signals apart first, then fewest harnesses
    (the same harnesses for every model).`"""
    used = settings.used_goals()
    if not used:
        text = "No goal ticked: one harness for each link (and for links on one box connector)"
    else:
        words = [goal_name(g, settings.max_plugs) for g in used]
        text = words[0] + (" first" if len(words) > 1 else "")
        for w in words[1:]:
            text += f", then {w[0].lower()}{w[1:]}"
    every = "the same harnesses for every model" if settings.same_for_models else "per model"
    return f"{text} ({every})."


# ---- the proposal --------------------------------------------------------------------------------
def _domains(inputs: Inputs, settings: Settings) -> list[tuple[str | None, list[Link]]]:
    """The searches to run: one over every link (the same grouping for every model), or one
    per kind."""
    if settings.same_for_models:
        return [(None, list(inputs.links))]
    out: list[tuple[str | None, list[Link]]] = []
    for k in _kind_order(inputs):
        part = [x for x in inputs.links if k in x.kinds]
        if part:
            out.append((k, part))
    return out


def _kind_order(inputs: Inputs) -> list[str]:
    found = [k for x in inputs.links for k in x.kinds]
    out = [k for k in inputs.kind_order if k in found] + sorted(
        {k for k in found if k not in inputs.kind_order and k != KIND_TO_CHOOSE}
    )
    return out + ([KIND_TO_CHOOSE] if KIND_TO_CHOOSE in found else [])


def _pieces(part: Sequence[Link]) -> list[list[Link]]:
    """The links of one harness for one kind, split into the pieces that share blocks (a link
    in the middle that this kind does not need leaves two harnesses)."""
    left = sorted(part, key=lambda x: link_order(x.id))
    out: list[list[Link]] = []
    while left:
        piece = [left.pop(0)]
        blocks = set(piece[0].blocks)
        grew = True
        while grew:
            grew = False
            for x in list(left):
                if blocks & set(x.blocks):
                    piece.append(x)
                    blocks |= set(x.blocks)
                    left.remove(x)
                    grew = True
        out.append(sorted(piece, key=lambda x: link_order(x.id)))
    return out


def _plugs(part: Sequence[Link]) -> tuple[str, ...]:
    seen: dict[str, None] = {}
    for x in part:
        for e in x.ends:
            seen.setdefault(e.plug_text() if e.plug is not None else _open_plug(e.block, x.id))
    known = [p for p in seen if not p.endswith(")")]
    return tuple(known + [p for p in seen if p.endswith(")")])


def _open_plug(block: str, link: str) -> str:
    """A plug not known yet: one connector to fill in per link (`PCDU (to fill in, IF-6)`)."""
    return f"{block} (to fill in, {link})"


def _ends(part: Sequence[Link]) -> tuple[EndChoice, ...]:
    """The ends of a harness for New harness…: per block its device and the box connectors of
    the links, and the links whose end there is a connector to fill in."""
    blocks: dict[str, list[tuple[str, Any]]] = {}
    for x in part:
        for e in x.ends:
            blocks.setdefault(e.block, []).append((x.id, e))
    out = []
    for block, ends in blocks.items():
        device = next((e.device for _i, e in ends if e.device), None)
        conns = tuple(dict.fromkeys(e.connector for _i, e in ends if e.connector is not None))
        fill = tuple(dict.fromkeys(i for i, e in ends if e.connector is None))
        out.append(EndChoice(block, device, conns if device else (), fill_in=fill))
    return tuple(out)


@dataclass
class _Judge:
    """The words of the problems and reasons of one harness."""

    inputs: Inputs
    settings: Settings
    nodes: Sequence[Node]
    node_of: Mapping[str, int]

    def why(self, part: Sequence[Link], node_ids: Sequence[int]) -> tuple[str, ...]:
        ids = {x.id for x in part}
        out: list[str] = []
        for n in node_ids:
            node = self.nodes[n]
            if ids & set(node.links):
                out += [w for w in node.why if all(t in ids for t in _ids_in(w, node.links))]
        if len({self.node_of[x.id] for x in part}) > 1:
            shared = sorted(set.intersection(*[set(x.blocks) for x in part]) if part else set())
            where = f" (all at {', '.join(shared)})" if shared else ""
            out.append(f"for fewer harnesses{where}")
        if not out and len(part) == 1 and part[0].id in self.settings.alone:
            out.append(f"{part[0].id} alone: you asked")
        return tuple(dict.fromkeys(out))

    def problems(self, part: Sequence[Link], kind: str | None) -> tuple[list[str], bool]:
        out: list[str] = []
        mixed = self._mixed(part)
        if mixed:
            out.append(mixed)
        plugs = plug_count(part)
        mp = self.settings.max_plugs
        if PLUGS in self.settings.used_goals() and mp is not None and plugs > mp:
            out.append(f"{plugs} plugs: more than {mp}")
        types = sorted({x.type for x in part})
        if ONE_TYPE in self.settings.used_goals() and len(types) > 1:
            out.append(f"{len(types)} link types: {', '.join(types)}")
        if SUBSYSTEM in self.settings.used_goals() and crosses(part):
            subs = sorted({s or "no subsystem" for x in part for s in x.subsystems})
            out.append(f"crosses the subsystems {', '.join(subs)}")
        ids = {x.id for x in part}
        redundant = False
        for x in part:
            other = x.interface.redundant_with
            if other is not None and other in ids:
                out.append(self._redundant(x, next(y for y in part if y.id == other)))
                redundant = True
        asked: dict[str, list[str]] = {}
        for x in part:
            for e in x.ends:
                if e.how == ASK and e.device is not None:
                    asked.setdefault(e.device, []).append(x.id)
        for device, links in asked.items():
            out.append(
                f"choose the {device} connector of {', '.join(links)} (until then: a connector "
                "to fill in)"
            )
        out += self._choices(part, kind)
        # a redundant pair in one harness breaks a rule that is never traded: not ticked, so
        # that Create and --create do not build it unread (VAL3-10)
        tick = kind != KIND_TO_CHOOSE and not redundant
        for x in part:
            for e in x.ends:
                hit = None if e.plug is None or not kind else self._taken(e.plug, kind)
                if hit is not None:
                    out.append(
                        f"{e.block} {e.connector} is plugged by {hit} ({kind}) already: add "
                        f"{x.id} to {hit} instead"
                    )
                    tick = False
        return out, tick

    @staticmethod
    def _redundant(x: Link, y: Link) -> str:
        """The problem of the redundant pair `x`, `y` in one harness, with the rule that put
        them together: a box connector that the library names for both (VAL3-10)."""
        text = f"{x.id} and {y.id} are a redundant pair"
        at_x = {(e.block, e.connector) for e in x.ends if e.connector is not None}
        shared = [
            f"{b} {c}"
            for b, c in dict.fromkeys(
                (e.block, e.connector) for e in y.ends if (e.block, e.connector) in at_x
            )
        ]
        if shared:
            where = ", ".join(shared)
            return (
                f"{text}, but the library puts both on one box connector ({where}), which takes "
                "one plug: fix the library or the ICD; not ticked"
            )
        return (
            f"{text}: a chain of box connectors that links share puts them in one harness; "
            "not ticked"
        )

    def _choices(self, part: Sequence[Link], kind: str | None) -> list[str]:
        """What the person should check or choose: a connector named for another link, the
        kind of a harness to test equipment."""
        out = []
        for x in part:
            for e in x.ends:
                if e.named_for is not None:
                    out.append(
                        f"{e.block} {e.connector} of {x.id} is named for {e.named_for} in the "
                        "library: check the choice"
                    )
        if kind == KIND_TO_CHOOSE:
            which = ", ".join(x.id for x in part)
            out.append(
                f"choose the kind of this harness: {which} go to test equipment (a block without "
                "models) and the project names no kind for such harnesses"
            )
        return out

    def _taken(self, plug: tuple[str, str], kind: str) -> str | None:
        if kind not in self.inputs.alone_kinds:
            return None
        return self.inputs.taken_boxes.get((plug[0], plug[1], kind))

    def _mixed(self, part: Sequence[Link]) -> str:
        pairs = self.inputs.pairs or ()
        if APART not in self.settings.used_goals() or not pairs:
            return ""
        cats: dict[str, list[str]] = {}
        for x in part:
            for c in x.categories:
                cats.setdefault(c, []).append(x.id)
        for a, b in pairs:
            ka, kb = a.casefold(), b.casefold()
            if ka in cats and kb in cats:
                return f"mixes {a} ({', '.join(cats[ka][:3])}) and {b} ({', '.join(cats[kb][:3])})"
        return ""


def _ids_in(text: str, ids: Sequence[str]) -> list[str]:
    return [i for i in ids if f"{i} " in f"{text} " or f"{i}," in text]


def _search(inputs: Inputs, settings: Settings) -> list[tuple[str, list[Link], list[str]]]:
    """(kind, links, why) per proposed harness, in kind order then link order."""
    by_kind: dict[str, list[tuple[list[Link], tuple[str, ...], tuple[str, ...]]]] = {}
    for kind, links in _domains(inputs, settings):
        search = Search(links, inputs, settings, kind)
        judge = _Judge(inputs, settings, search.nodes, search.node_of)
        for ids, nodes in search.run():
            part = [search.links[i] for i in ids]
            kinds = [kind] if kind is not None else _kind_order_of(inputs, part)
            for k in kinds:
                mine = [x for x in part if k in x.kinds]
                for piece in _pieces(mine):
                    by_kind.setdefault(k, []).append((piece, judge.why(piece, nodes), ()))
    out = []
    for k in _kind_order(inputs):
        for piece, why, _ in sorted(by_kind.get(k, []), key=lambda t: link_order(t[0][0].id)):
            out.append((k, piece, list(why)))
    return out


def _kind_order_of(inputs: Inputs, part: Sequence[Link]) -> list[str]:
    found = {k for x in part for k in x.kinds}
    return [k for k in _kind_order(inputs) if k in found]


def _rows(inputs: Inputs, settings: Settings) -> list[Row]:
    found = _search(inputs, settings)
    taken = {n.lower() for n in inputs.harness_kinds}
    names = dict(inputs.harness_kinds)
    judge_nodes = {}
    out = []
    for kind, piece, why in found:
        if kind not in judge_nodes:
            judge_nodes[kind] = _Judge(inputs, settings, (), {})
        problems, tick = judge_nodes[kind].problems(piece, kind)
        real = kind if kind != KIND_TO_CHOOSE else None
        name = next_harness_name(names, real, taken)
        taken.add(name.lower())
        names[name] = real
        out.append(
            Row(
                name,
                real,
                tuple(x.id for x in piece),
                tuple(x.label for x in piece),
                _plugs(piece),
                tuple(why),
                tuple(problems),
                tick,
                _ends(piece),
                any(x.free for x in piece),
            )
        )
    return out


def _value(rows: Sequence[Row], goal: str, inputs: Inputs, settings: Settings) -> int:
    links = {x.id: x for x in inputs.links}
    if goal == FEWEST:
        return len(rows)
    n = 0
    for r in rows:
        part = [links[i] for i in r.links]
        if goal == APART:
            n += bool(_Judge(inputs, settings.with_goals([APART]), (), {})._mixed(part))
        elif goal == PLUGS:
            n += settings.max_plugs is not None and plug_count(part) > settings.max_plugs
        elif goal == ONE_TYPE:
            n += len({x.type for x in part}) > 1
        elif goal == SUBSYSTEM:
            n += crosses(part)
    return n


def _breach(rows: Sequence[Row], goal: str, inputs: Inputs, settings: Settings) -> int | None:
    """How far `goal` is broken over all `rows` (VAL3-09): the number that tells a harness 12
    plugs over the limit from one that is 1 over, where `_value` counts harnesses only. None for
    Fewest harnesses and Inside one subsystem (a harness crosses or does not)."""
    links = {x.id: x for x in inputs.links}
    pairs = [(a.casefold(), b.casefold()) for a, b in inputs.pairs or ()]
    n = 0
    for r in rows:
        part = [links[i] for i in r.links]
        if goal == PLUGS:
            if settings.max_plugs is not None:
                n += max(0, plug_count(part) - settings.max_plugs)
        elif goal == ONE_TYPE:
            n += len({x.type for x in part}) - 1
        elif goal == APART:
            cats = [{c.casefold() for c in x.categories} for x in part]
            for i, ca in enumerate(cats):
                for cb in cats[i + 1 :]:
                    n += any((a in ca and b in cb) or (b in ca and a in cb) for a, b in pairs)
        else:
            return None
    return n


_BREACH = {
    PLUGS: ("{n} plug over the limit", "{n} plugs over the limit"),
    ONE_TYPE: (
        "{n} link type more than one per harness",
        "{n} link types more than one per harness",
    ),
    APART: (
        "{n} pair of links of categories kept apart",
        "{n} pairs of links of categories kept apart",
    ),
}


_NOT_MET = {
    APART: (
        "mixes categories that the project keeps apart",
        "mix categories that the project keeps apart",
    ),
    PLUGS: ("has more than {n} plugs", "have more than {n} plugs"),
    ONE_TYPE: ("holds more than one link type", "hold more than one link type"),
    SUBSYSTEM: (
        "crosses a subsystem boundary that none of its links crosses",
        "cross a subsystem boundary that none of their links crosses",
    ),
}


def _result_text(goal: str, value: int, settings: Settings, breach: int | None = None) -> str:
    name = goal_name(goal, settings.max_plugs)
    if goal == FEWEST:
        return f"{value} harness" + ("" if value == 1 else "es")
    if value == 0:
        return f"{name}: met"
    one, many = _NOT_MET[goal]
    what = (one if value == 1 else many).format(n=settings.max_plugs)
    size = ""
    if breach is not None and goal in _BREACH:
        b_one, b_many = _BREACH[goal]
        size = "; " + (b_one if breach == 1 else b_many).format(n=breach)
    return f"{name}: not met ({value} harness{'' if value == 1 else 'es'} {what}{size})"


def _unchecked(goal: str, inputs: Inputs) -> str:
    """Why `goal` cannot be judged here ("": it can)."""
    if goal != APART or not inputs.links:
        # nothing left to propose: nothing to judge, so no "(not checked)" either (HF10-17)
        return ""
    if inputs.pairs is None:
        return inputs.pairs_why or "no reviewed config/segregation.json"
    if not any(x.categories for x in inputs.links):
        return (
            "no link type has a category that config/segregation.json keeps apart, and no "
            "known box connector of these links has pins with such a role"
        )
    return ""


def _unjudged(rows: Sequence[Row], inputs: Inputs) -> list[Link]:
    """The links of `rows` that Power and signals apart cannot judge: a link type with a
    category that config/segregation.json does not keep apart (a typo such as `sgnal`, PRW-14),
    or a link type without a category whose link has a box connector that is not known, so its
    pin roles are not known either (PRW-18)."""
    links = {x.id: x for x in inputs.links}
    out: dict[str, Link] = {}
    for r in rows:
        for i in r.links:
            x = links.get(i)
            if x is None:
                continue
            if (x.typed and not x.categories) or (
                not x.typed and any(e.plug is None for e in x.ends)
            ):
                out.setdefault(i, x)
    return list(out.values())


def _unjudged_text(x: Link) -> str:
    if x.typed:
        return f"{x.id} ({x.type}): category {x.category} is not in config/segregation.json"
    return f"{x.id} ({x.type}): no category, and a box connector to choose or to fill in"


def _unjudged_notes(unjudged: Sequence[Link]) -> list[str]:
    """What to do about the links that Power and signals apart cannot judge, by link type."""
    notes = []
    unknown: dict[tuple[str, str], list[str]] = {}
    none: dict[str, list[str]] = {}
    for x in unjudged:
        if x.typed:
            unknown.setdefault((x.type, str(x.category)), []).append(x.id)
        else:
            none.setdefault(x.type, []).append(x.id)
    for (kind, category), ids in unknown.items():
        notes.append(
            f"The category {category} of the link type {kind} ({', '.join(ids)}) is not one that "
            "config/segregation.json keeps apart, so these links may share a harness with any "
            f"link: correct it in Types (types category {kind} …) or add it to "
            "config/segregation.json."
        )
    if none:
        which = "; ".join(f"{k} ({', '.join(ids)})" for k, ids in none.items())
        notes.append(
            f"Power and signals apart cannot judge these links: their link type has no category "
            f"and a box connector is not known: {which}. Give the type a category in Types "
            "(types category TYPE power or signal), or choose the box connectors."
        )
    return notes


def _as_far_as_known(goal: str, unjudged: Sequence[Link]) -> str:
    """`Power and signals apart: met as far as known (not judged: IF-6 (discrete): …)`, with
    at most three links named."""
    texts = [_unjudged_text(x) for x in unjudged[:3]]
    if len(unjudged) > 3:
        texts.append(f"and {len(unjudged) - 3} more")
    return f"{goal_name(goal)}: met as far as known (not judged: {'; '.join(texts)})"


def _plain(inputs: Inputs, settings: Settings) -> tuple[list[Row], list[GoalResult]]:
    rows = _rows(inputs, settings)
    results = []
    for g in settings.used_goals():
        why = _unchecked(g, inputs)
        if why:
            name = goal_name(g, settings.max_plugs)
            results.append(GoalResult(g, 0, f"{name}: not checked ({why})", unchecked=why))
            continue
        v = _value(rows, g, inputs, settings)
        breach = _breach(rows, g, inputs, settings)
        text = _result_text(g, v, settings, breach)
        unjudged = _unjudged(rows, inputs) if g == APART and v == 0 else []
        if unjudged:
            text = _as_far_as_known(g, unjudged)
        results.append(GoalResult(g, v, text, breach=breach))
    return rows, results


def _costs(inputs: Inputs, settings: Settings, results: list[GoalResult]) -> list[GoalResult]:
    """For each goal that is not met: what meeting it would cost. A goal after Fewest
    harnesses is tried just before it; a goal before it cannot be met here."""
    used = list(settings.used_goals())
    out = []
    count = next((r.value for r in results if r.goal == FEWEST), None)
    for r in results:
        if r.met or r.unchecked:
            out.append(r)
            continue
        name = goal_name(r.goal, settings.max_plugs)
        if FEWEST in used and used.index(r.goal) > used.index(FEWEST) and count is not None:
            order = [g for g in used if g != r.goal]
            order.insert(order.index(FEWEST), r.goal)
            alt_rows, _ = _plain(inputs, settings.with_goals(order))
            alt = _value(alt_rows, r.goal, inputs, settings)
            if alt < r.value:
                more = len(alt_rows) - count
                cost = (
                    f"{name}: meeting it costs {more} more harness"
                    + ("" if more == 1 else "es")
                    + f", and {GOAL_NAMES[FEWEST]} comes first."
                )
                out.append(replace(r, cost=cost))
                continue
        out.append(
            replace(
                r,
                cost=f"{name}: it cannot be met here: a box connector, a redundant pair, a pin "
                "of yours or an earlier goal holds the links together (each row says which).",
            )
        )
    return out


def propose(
    diagram: Diagram,
    result: Verification | None,
    library: Library | None,
    settings: Settings,
    harness_kinds: Mapping[str, str | None],
    uses: Sequence[tuple[str, str | None, Sequence[BoxUse]]] = (),
    pairs: Sequence[Sequence[str]] | None = None,
    pairs_why: str = "",
    inputs: Inputs | None = None,
) -> Proposal:
    """The proposal for `diagram` (see the module). `result`: the harnesses of the folder
    against the diagram (`hds.block_verify.verify`); `harness_kinds`: the harnesses of the
    folder by name and kind (`hds.block_harness.kinds_of_harnesses`); `uses`: the box
    connectors they take (name, kind, `hds.drc.box_uses`); `pairs`: `segregation.json`
    `category_pairs_to_separate` (None: not checked, `pairs_why` says why). `inputs`: the
    result of `gather` for the same arguments, to skip reading them again."""
    if inputs is None:
        inputs = gather(diagram, result, library, settings, harness_kinds, uses, pairs, pairs_why)
    rows, results = _plain(inputs, settings)
    results = _costs(inputs, settings, results)
    notes = []
    if PLUGS in settings.goals and settings.max_plugs is None:
        notes.append(f"{GOAL_NAMES[PLUGS]} is not used: type the most plugs a harness may have.")
    if settings.max_plugs is not None and PLUGS not in settings.goals:
        notes.append(
            f"The most plugs ({settings.max_plugs}) is not used: tick {GOAL_NAMES[PLUGS]}."
        )
    if any(r.goal == APART and not r.unchecked for r in results):
        notes += _unjudged_notes(_unjudged(rows, inputs))
    bare = sorted(
        {
            e.block
            for r in rows
            for x in inputs.links
            if x.id in r.links
            for e in x.ends
            if e.how == NO_DEVICE
        }
    )
    if bare:
        notes.append(_no_device_note(bare))
    return Proposal(
        settings,
        tuple(rows),
        inputs.asks,
        inputs.built,
        inputs.skipped,
        tuple(results),
        tuple(notes),
    )


def _no_device_note(blocks: Sequence[str]) -> str:
    """`GPS has no library device, so HDS cannot know its connectors: …` (one block) or `CPU,
    PSU have no library device, so … their connectors: …` (HF10-18: "GPS name no library
    device")."""
    one = len(blocks) == 1
    has, its, them = ("has", "its", "it") if one else ("have", "their", "them")
    return (
        f"{', '.join(blocks)} {has} no library device, so HDS cannot know {its} connectors: "
        f"each harness gets a connector to fill in per link there. Choose the Library device "
        f"of a block in its Properties to let HDS find {them}."
    )


def record_text(
    proposal: Proposal, folder: str, version: str, day: str, created: Sequence[str] = ()
) -> str:
    """The proposal as a record for a review (Export… of Propose harnesses, HF10-20, D4): what
    it is for, the program and the day, the harnesses created from it, then the proposal as
    `blocks propose` prints it (goals in order, rows with why and notes, the score)."""
    head = [
        f"Propose harnesses: {folder}",
        f"Written by Harness Design Studio {version} on {day}.",
    ]
    if created:
        head.append(f"Created from this proposal: {', '.join(created)}.")
    else:
        head.append("Nothing created from this proposal yet.")
    return "\n".join([*head, "", proposal.text()]) + "\n"


def record_dict(
    proposal: Proposal, folder: str, version: str, day: str, created: Sequence[str] = ()
) -> dict[str, Any]:
    """The record of `record_text` as JSON: `format` `"hds-proposal"`, `version` `1`, `folder`,
    `program`, `day`, `created`, then the keys of `blocks propose --json`."""
    return {
        "format": "hds-proposal",
        "version": 1,
        "folder": folder,
        "program": f"Harness Design Studio {version}",
        "day": day,
        "created": list(created),
        **proposal.to_dict(),
    }


def propose_for(diagram: Diagram, facts: ProjectFacts, settings: Settings) -> Proposal:
    """The proposal for the facts of a project folder (`read_facts`)."""
    return propose(
        diagram,
        facts.result,
        facts.library,
        settings,
        facts.harness_kinds,
        facts.uses,
        facts.pairs,
        facts.pairs_why,
    )


def alternatives(
    inputs: Inputs, settings: Settings, diagram: Diagram, most: int = 3
) -> list[Proposal]:
    """Compare…: the proposal for the goal order of `settings`, then with the first two goals
    swapped, then with the second and third swapped (as many as there are goals, at most
    `most`), each a full proposal of the same inputs."""
    used = list(settings.used_goals())
    orders = [used]
    for a in range(min(2, len(used) - 1)):
        swapped = list(used)
        swapped[a], swapped[a + 1] = swapped[a + 1], swapped[a]
        orders.append(swapped)
    return [
        propose(diagram, None, None, settings.with_goals(o), inputs.harness_kinds, inputs=inputs)
        for o in orders[:most]
    ]


def batch_rows(rows: Sequence[Row]) -> list[BatchRow]:
    """The rows of a proposal as New harnesses… makes them (several links per harness, the
    ends chosen here)."""
    return [
        BatchRow(
            r.links[0],
            ", ".join(r.labels),
            r.name,
            r.kind,
            tick=r.tick,
            interfaces=r.links,
            ends=r.ends,
        )
        for r in rows
    ]


def first_names(rows: Sequence[Row], first: str, taken: set[str]) -> list[str]:
    """The names of `rows` from the first name `first` (such as W101): it and the next numbers
    of its series, the ticked rows first, as New harnesses… numbers its rows; a name in `taken`
    (lower case: the files of the folder) is skipped. Raises ValueError for a first name with
    no number at its end or one that a file of the folder has (PRW-13, R227)."""
    first = first.strip()
    if name_series([first]) is None:
        raise ValueError(
            f"{first} has no number at its end: give the first name with one, such as W101."
        )
    if first.lower() in taken:
        raise ValueError(f"the folder has a harness {first} already: give another first name.")
    order = [n for n, r in enumerate(rows) if r.tick] + [
        n for n, r in enumerate(rows) if not r.tick
    ]
    names = [first, *next_names([first], taken | {first.lower()}, max(0, len(order) - 1))]
    out = [r.name for r in rows]
    for n, name in zip(order, names, strict=False):
        out[n] = name
    return out
