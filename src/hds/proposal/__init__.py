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

from hds.block_harness import BatchRow, EndChoice, next_harness_name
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
)
from hds.proposal.project import ProjectFacts, category_pairs, read_facts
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
    "category_pairs",
    "gather",
    "goal_name",
    "goals_sentence",
    "propose",
    "propose_for",
    "read_facts",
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

    @property
    def met(self) -> bool:
        return self.goal == FEWEST or self.value == 0

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"goal": self.goal, "value": self.value, "text": self.text}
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
            out += [f"    {a.text()}: {', '.join(a.choices)}" for a in self.asks if a.open]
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
    return [k for k in inputs.kind_order if k in found] + sorted(
        {k for k in found if k not in inputs.kind_order}
    )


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
            seen.setdefault(e.plug_text() if e.plug is not None else f"{e.block} (to fill in)")
    known = [p for p in seen if not p.endswith("(to fill in)")]
    return tuple(known + [p for p in seen if p.endswith("(to fill in)")])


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
        fill = tuple(i for i, e in ends if e.connector is None)
        if device is None or not conns:
            out.append(EndChoice(block, device))
        else:
            out.append(EndChoice(block, device, conns, fill_in=fill))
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
        tick = True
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
        for x in part:
            other = x.interface.redundant_with
            if other is not None and other in ids:
                out.append(f"{x.id} and {other} are a redundant pair")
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
        for x in part:
            for e in x.ends:
                hit = None if e.plug is None or kind is None else self._taken(e.plug, kind)
                if hit is not None:
                    out.append(
                        f"{e.block} {e.connector} is plugged by {hit} ({kind}) already: add "
                        f"{x.id} to {hit} instead"
                    )
                    tick = False
        return out, tick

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
        name = next_harness_name(names, kind, taken)
        taken.add(name.lower())
        names[name] = kind
        out.append(
            Row(
                name,
                kind,
                tuple(x.id for x in piece),
                tuple(x.label for x in piece),
                _plugs(piece),
                tuple(why),
                tuple(problems),
                tick,
                _ends(piece),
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


def _result_text(goal: str, value: int, settings: Settings) -> str:
    name = goal_name(goal, settings.max_plugs)
    if goal == FEWEST:
        return f"{value} harness" + ("" if value == 1 else "es")
    if value == 0:
        return f"{name}: met"
    one, many = _NOT_MET[goal]
    what = (one if value == 1 else many).format(n=settings.max_plugs)
    return f"{name}: not met ({value} harness{'' if value == 1 else 'es'} {what})"


def _plain(inputs: Inputs, settings: Settings) -> tuple[list[Row], list[GoalResult]]:
    rows = _rows(inputs, settings)
    results = [
        GoalResult(g, v, _result_text(g, v, settings))
        for g in settings.used_goals()
        for v in [_value(rows, g, inputs, settings)]
    ]
    return rows, results


def _costs(inputs: Inputs, settings: Settings, results: list[GoalResult]) -> list[GoalResult]:
    """For each goal that is not met: what meeting it would cost. A goal after Fewest
    harnesses is tried just before it; a goal before it cannot be met here."""
    used = list(settings.used_goals())
    out = []
    count = next((r.value for r in results if r.goal == FEWEST), None)
    for r in results:
        if r.met:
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
    if APART in settings.used_goals() and inputs.pairs is None:
        notes.append(f"{GOAL_NAMES[APART]} is not checked: {inputs.pairs_why}.")
    elif APART in settings.used_goals() and not any(x.categories for x in inputs.links):
        notes.append(
            f"{GOAL_NAMES[APART]}: no box connector of these links has pins with a role that "
            "config/segregation.json keeps apart, so it judges nothing."
        )
    return Proposal(
        settings,
        tuple(rows),
        inputs.asks,
        inputs.built,
        inputs.skipped,
        tuple(results),
        tuple(notes),
    )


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
