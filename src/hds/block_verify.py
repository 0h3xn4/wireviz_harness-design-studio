# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The harnesses of a project against its planned block diagram (`blocks verify [DIR]`).

The systems engineer plans interfaces between blocks (`system.blocks.yaml`, `hds.blocks`); the
AIT engineer builds harnesses whose end connectors name the device they mate (`mates_device`)
and the interface they carry (`interface`, the ICD field of the connector sidecar). This module
compares the two, read only.

A harness implements a planned interface in one of two ways:

- **Explicitly** (roadmap R26): its sidecar names the interface ids
  (`harness.implements: [IF-1, IF-3]`). This tie wins: such a harness counts for exactly the
  interfaces it names, whatever its interface names say. Each one is checked as the rule
  `interface-tie` checks it (`hds.drc.tie_problems`): the interface is in the diagram, a
  connector of the harness mates each of its two blocks, the harness kind is a model of both
  blocks, and no other harness of the same kind implements it too. These are errors (a
  **problem**: the interface is drawn magenta); a harness without a kind is a warning. A
  harness that mates both blocks but has no wire between them yet is the warning `not-wired`. A
  link of such a harness between two blocks that its list leaves out is the warning
  `not-listed`.
- **By name**, for a harness without `implements`, through the device-to-device rows of
  `hds.interfaces` (`interface_rows`): a harness link between two blocks implements a planned
  interface of that pair when the interface name of one of its ends is the name of the planned
  interface. Names compare without case, spaces, `-` and `_` ("28V power" is "28 V power"). A
  link without an interface name implements the planned interface of the pair when the pair has
  only one that is still open (warning `not-named`: name it, so the tie does not depend on that).

**Per model:** an interface between two flight blocks needs one harness per model that both
blocks have (`Diagram.needed_models`); the harness kind (`harness.kind`) tells which model a
harness is for. A link to an EGSE, GSE or facility block needs one harness of any kind. The state
of a planned interface for a model is `done` (the harnesses), `started` (its harnesses name it in
`harness.implements` but none has a wire that joins the two blocks yet: made by New harnesses…,
still to be built, HF5-02), `open` (no harness yet: work to do, not a fault) or `problem` (a
harness of that model implements it with an error). A started link is not counted as done: the
summary, the System tab head, Highlight > Not built yet and the *Built by* column of the trace
matrix name it apart.

The other findings are warnings: `not-planned` (a harness joins two blocks with an interface that
the diagram does not plan), `not-in-diagram` (a harness end names a device that is no block of
the diagram), `kind-not-model` of a harness tied by name, and `no-kind` (the harness has no kind,
so it counts for no model).

**Box connectors** (roadmap R30): for each model that a harness builds, the box connectors at
both ends of the link (`ModelState.connectors`, from and to as the interface): the box connectors
(`mates_connector`) of the harness links between the two blocks that carry the interface (the
links of its name, else those that carry no other planned interface of the pair), or, for a
harness that has no wire between the two blocks yet, its connectors that mate each block. None is
a connector that the sidecar does not name (`not given`).

**Lines** (roadmap R71): an interface type of `config/types.json` may list the lines that a link
of the type must carry (`lines`, `hds.vocabulary`). For each harness that builds such a link, the
signal names of its wires between the two blocks (the pins of the connectors that carry the
interface, as for the box connectors; both ends) are compared with the lines
(`hds.signal_names.assign_lines`, with the endings and prefixes of `config/naming.json` for the
two devices; one signal name carries at most one line, so `+28V_RTN` is the return and not also
the supply, HF4-04): a line with no wire is the warning `link-line-missing`, which names the
signal names it saw. A type without `lines`, a link that no harness builds yet and a harness
without a wire between the two blocks (`not-wired`) are not checked. The lines are only compared:
nothing is created from them. A model built only in part this way is not done (HF6-06): its state
is `lines-missing` (`ModelState.missing` names the lines), and it counts as open and under "with
a problem", as a link that is built but not complete.

**Redundant pairs** (roadmap R72): two links that the diagram marks as a redundant pair
(`redundant_with`) give the warning `redundant-shared` when, for one model, both are built in the
same harness or pass the same box connector of a block (`redundant_shared`).

**A box connector taken twice** (roadmap R85): two or more harnesses of one kind whose sidecars
name the same box connector (`mates_device` and `mates_connector`) give the warning
`box-connector-shared`, one for each box connector (`box_connector_shared`): a box connector
takes one plug. Only kinds that take a box connector alone count (`Types.alone_on_box`: the
models, unless `config/types.json` says otherwise; roadmap R141), and not the box connectors of
a block without models (EGSE, GSE, facility). The rule of the same name gives it in the rule
report of each of the harnesses.

Nothing is written into a harness or into the diagram."""

from __future__ import annotations

import json
from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from hds.adapter import HarnessView
from hds.block_outputs import NOT_NEEDED, LinkStatus
from hds.blocks import (
    FILE_NAME,
    MODELS,
    BlocksError,
    Diagram,
    Interface,
    blocks_path,
    load_blocks,
    project_types,
)
from hds.config import listing_once
from hds.drc import (
    TieProblem,
    box_message,
    box_uses,
    chain_mates,
    device_connectors,
    near_name,
    shared_boxes,
    tie_problems,
    unknown_connector_text,
    unticked_kind,
)
from hds.drc import same_name as same_name  # the name compare of the links, used here too
from hds.inline import inline_pairs
from hds.interfaces import (
    NOT_GIVEN,
    DevicePin,
    DevicePinsCache,
    FarEnd,
    InterfaceRow,
    LinksOfHarness,
    device_pins,
    interface_rows,
    links_between,
)
from hds.project_status import LineFinding, ProjectStatus
from hds.signal_names import BUILT_IN, Naming, assign_lines, naming_of

VERIFY_FORMAT = "hds-blocks-verify"  # the `format` of the JSON result
VERIFY_VERSION = 1
ANY = "any"  # the model of a link to an EGSE, GSE or facility block: one harness of any kind
DONE, OPEN, PROBLEM = "done", "open", "problem"
STARTED = "started"  # harnesses that join the two blocks with no wire yet (HF5-02)
LINES_MISSING = "lines-missing"  # built without a wire for some lines of the type (HF6-06)
NO_WIRE_YET = "no wire yet"
LINES_MISSING_TEXT = "lines missing: {lines}"


def missing_text(lines: Sequence[str]) -> str:
    """`lines missing: TX-, RX+`: the mark of a link built without some of its lines (HF6-06)."""
    return LINES_MISSING_TEXT.format(lines=", ".join(lines))


def _names(row: InterfaceRow) -> list[str]:
    """The interface names of the two ends of a row (`A / B` when they differ)."""
    return [] if row.interface is None else row.interface.split(" / ")


Ends = tuple[tuple[str | None, ...], tuple[str | None, ...]]  # box connectors (from, to)


def connector_names(names: Sequence[str | None]) -> str:
    """The box connectors of one end in a cell: `J2, J3`; `not given` for a connector that the
    sidecar does not name."""
    return ", ".join(n or NOT_GIVEN for n in names)


@dataclass(frozen=True)
class ModelState:
    """The state of a planned interface for one model (`ANY` for a link to a non-flight
    block): `done` with the harnesses that implement it, `started` with harnesses that have no
    wire between its blocks yet, `lines-missing` with harnesses that lack a wire for some lines
    of the interface type (HF6-06), `problem` or `open`. `connectors`: the box
    connectors of the harnesses at the from end and at the to end of the interface (empty while
    no harness builds it). `missing`: (harness, lines) of a `lines-missing` state."""

    model: str
    state: str
    harnesses: tuple[str, ...] = ()
    connectors: Ends = ((), ())
    missing: tuple[tuple[str, tuple[str, ...]], ...] = ()

    @property
    def lines_missing(self) -> tuple[str, ...]:
        """The lines that some harness of the state has no wire for, each once."""
        return tuple(dict.fromkeys(x for _h, lines in self.missing for x in lines))

    def missing_of(self, harness: str) -> tuple[str, ...]:
        return next((lines for h, lines in self.missing if h == harness), ())

    def ends_text(self, i: Interface) -> str:
        """The box connectors at both ends, `OBC J2 - Payload J1` ("" when there are none)."""
        a, b = self.connectors
        if not a and not b:
            return ""
        return f"{i.from_block} {connector_names(a)} - {i.to_block} {connector_names(b)}"

    def text(self, i: Interface | None = None) -> str:
        """The state in one line; with the interface `i`, the box connectors after the
        harnesses."""
        if self.state == OPEN:
            return f"{self.model}: open"
        names = ", ".join(self.harnesses)
        ends = self.ends_text(i) if i is not None else ""
        if ends:
            names = f"{names} ({ends})" if names else ends
        if self.state == PROBLEM:
            return f"{self.model}: problem" + (f" ({names})" if names else "")
        if self.state == STARTED:
            return f"{self.model}: {names} ({NO_WIRE_YET})"
        if self.state == LINES_MISSING:
            return f"{self.model}: {names} ({missing_text(self.lines_missing)})"
        return f"{self.model}: {names}"

    def data(self) -> dict[str, Any]:
        a, b = self.connectors
        return {
            "model": self.model,
            "state": self.state,
            "harnesses": list(self.harnesses),
            "connectors": {"from": list(a), "to": list(b)},
            **({"missing": list(self.lines_missing)} if self.missing else {}),
        }


@dataclass(frozen=True)
class LineCheck:
    """The lines of the interface type (R71) against one harness that builds the link: `lines`
    (those of the type), the `missing` ones, and the signal names `seen` on its wires between
    the two blocks."""

    harness: str
    lines: tuple[str, ...]
    missing: tuple[str, ...]
    seen: tuple[str, ...]
    # (line, signal name) of the lines found in a name that holds another line of the type too
    # (`+28V_RTN` for `RTN`, HF4-04): the side panel names them, so that the person can judge
    shared: tuple[tuple[str, str], ...] = ()
    # (line, signal name) of every line found: the wire that carries each (Pins of a link, R202)
    given: tuple[tuple[str, str], ...] = ()

    @property
    def found(self) -> tuple[str, ...]:
        return tuple(x for x in self.lines if x not in self.missing)

    def data(self) -> dict[str, Any]:
        return {"harness": self.harness, "missing": list(self.missing), "seen": list(self.seen)}


@dataclass(frozen=True)
class Planned:
    """A planned interface with the harnesses that implement it and its state per model."""

    interface: Interface
    harnesses: tuple[str, ...]
    states: tuple[ModelState, ...]
    problems: tuple[Finding, ...] = ()  # the errors of the harnesses that implement it
    lines: tuple[str, ...] = ()  # the lines of its interface type (R71; none: not checked)
    line_checks: tuple[LineCheck, ...] = ()  # one per harness with a wire between the blocks

    @property
    def open(self) -> bool:
        return any(s.state == OPEN for s in self.states)

    @property
    def problem(self) -> bool:
        return bool(self.problems)

    def problem_count(self, model: str | None = None) -> int:
        """The states with a problem among those shown for `model` (a link built without some
        of its lines too, HF6-06); 1 when the interface has an error that no state holds
        (`kind-not-model`: the kind is no needed model) and `model` shows it at all."""
        shown = self.shown(model)
        held = sum(s.state in (PROBLEM, LINES_MISSING) for s in shown)
        if self.problem and shown and not any(s.state == PROBLEM for s in self.states):
            return max(held, 1)
        return held

    def shown(self, model: str | None) -> tuple[ModelState, ...]:
        """The states for `model` (all for None; a link to a non-flight block counts for every
        model)."""
        return tuple(s for s in self.states if model is None or s.model in (model, ANY))


@dataclass(frozen=True)
class Finding:
    code: str
    target: str  # an interface id, a pair of blocks "A - B" or a device
    message: str
    severity: str = "warning"

    def text(self) -> str:
        return f"{self.severity.upper()} {self.code} {self.target}: {self.message}"

    def to_dict(self) -> dict[str, str]:
        return {
            "severity": self.severity,
            "code": self.code,
            "target": self.target,
            "message": self.message,
        }


@dataclass(frozen=True)
class Verification:
    harnesses: tuple[str, ...]
    planned: tuple[Planned, ...]
    findings: tuple[Finding, ...]
    # the planned interfaces that each harness implements (explicitly or by name), by harness
    covers: dict[str, tuple[str, ...]] = field(default_factory=dict)
    # warnings that every harness involved waived in its sidecar (HF5-06): listed, not counted
    waived: tuple[Finding, ...] = ()
    # what was not checked because the team switched it off (HF9-03): listed, not counted
    unchecked: tuple[Finding, ...] = ()
    # the kind of each harness (`harness.kind`; None: no kind), by harness (R156)
    kinds: dict[str, str | None] = field(default_factory=dict)

    def counts(self, model: str | None = None) -> tuple[int, int]:
        """(done, open) over the states of all planned interfaces (of `model` only, when given;
        a link to a non-flight block counts for every model). A problem is not done: it counts
        as open (`problems` counts it), and so does a link built without some of its lines
        (HF6-06). A started link (no wire yet) is neither: `started` counts it (HF5-02)."""
        done = opened = 0
        for p in self.planned:
            for s in p.shown(model):
                if s.state == DONE:
                    done += 1
                elif s.state != STARTED:
                    opened += 1
        return done, opened

    def started(self, model: str | None = None) -> int:
        """The states whose harnesses have no wire between the two blocks yet (HF5-02)."""
        return sum(s.state == STARTED for p in self.planned for s in p.shown(model))

    def problems(self, model: str | None = None) -> int:
        """The number of states with a problem (of `model` only, when given). An interface with
        an error that no state holds (a harness whose kind is no model of both blocks) counts
        once for each view that shows it, as `link_status` draws it red there."""
        return sum(p.problem_count(model) for p in self.planned)

    @property
    def errors(self) -> tuple[Finding, ...]:
        return tuple(f for f in self.findings if f.severity == "error")

    def planned_of(self, iid: str) -> Planned | None:
        return next((p for p in self.planned if p.interface.id == iid), None)

    def text(self, model: str | None = None) -> str:
        """One line per planned interface, then the findings, then a summary."""
        out: list[str] = []
        for p in self.planned:
            i = p.interface
            states = [s for s in p.states if model is None or s.model in (model, ANY)]
            if model is not None and not states:
                continue
            what = "; ".join(s.text(i) for s in states) if states else "no model in common"
            out.append(f"{i.id}  {i.from_block} - {i.to_block}: {i.label} ({i.type}): {what}")
        out += [f.text() for f in self.findings]
        out += [f"WAIVED {f.code} {f.target}: {f.message}" for f in self.waived]
        out += [f"NOT CHECKED {f.code} {f.target}: {f.message}" for f in self.unchecked]
        done, opened = self.counts(model)
        scope = f" for {model}" if model else ""
        bad = self.problems(model)
        trouble = f", {bad} of them with a problem" if bad else ""
        started = self.started(model)
        built = f"{done} done, {started} started ({NO_WIRE_YET})" if started else f"{done} done"
        out.append(
            f"{FILE_NAME}: {_count(len(self.planned), 'planned interface')}, "
            f"{_count(len(self.harnesses), 'harness', 'harnesses')}; {built} and {opened} "
            f"open{scope}{trouble}; {_count(len(self.findings), 'finding')}"
        )
        return "\n".join(out) + "\n"

    def data(self, model: str | None = None) -> dict[str, Any]:
        done, opened = self.counts(model)
        return {
            "format": VERIFY_FORMAT,
            "version": VERIFY_VERSION,
            "file": FILE_NAME,
            "model": model,
            "harnesses": list(self.harnesses),
            "done": done,
            "started": self.started(model),
            "open": opened,
            "problems": self.problems(model),
            "interfaces": [
                {
                    "id": p.interface.id,
                    "from": p.interface.from_block,
                    "to": p.interface.to_block,
                    "name": p.interface.name,
                    "type": p.interface.type,
                    "harnesses": list(p.harnesses),
                    "problem": p.problem,
                    "models": [
                        s.data() for s in p.states if model is None or s.model in (model, ANY)
                    ],
                    **(
                        {
                            "lines": {
                                "wanted": list(p.lines),
                                "harnesses": [c.data() for c in p.line_checks],
                            }
                        }
                        if p.lines
                        else {}
                    ),
                }
                for p in self.planned
            ],
            "findings": [f.to_dict() for f in self.findings],
            "waived": [f.to_dict() for f in self.waived],
            "not_checked": [f.to_dict() for f in self.unchecked],
        }

    def json(self, model: str | None = None) -> str:
        return json.dumps(self.data(model), indent=2, ensure_ascii=False) + "\n"


def _pair(a: str, b: str) -> frozenset[str]:
    return frozenset((a, b))


Pair = frozenset[str]
Found = dict[str, list[str]]  # interface id -> the harnesses that implement it


def _by_pair(
    rows: Sequence[InterfaceRow], blocks: set[str]
) -> tuple[dict[Pair, list[InterfaceRow]], list[Finding]]:
    """The rows between two blocks of the diagram, by pair; a finding for each device that is no
    block."""
    unknown: dict[str, list[str]] = {}
    by_pair: dict[Pair, list[InterfaceRow]] = {}
    for r in rows:
        ends = (r.device_a, r.device_b or "")
        missing = [d for d in ends if d not in blocks]
        for d in missing:
            got = unknown.setdefault(d, [])
            got += [h for h in r.harnesses if h not in got]
        if not missing:
            by_pair.setdefault(_pair(*ends), []).append(r)
    findings = [
        Finding(
            "not-in-diagram",
            d,
            f"{', '.join(hs)} mates this device, which is no block of the block diagram"
            + (f" (did you mean {near}?)" if (near := near_name(d, blocks)) else "")
            + ": add the block, or correct mates_device.",
        )
        for d, hs in unknown.items()
    ]
    return by_pair, findings


def _claim(found: Found, iid: str, row: InterfaceRow) -> None:
    found[iid] += [h for h in row.harnesses if h not in found[iid]]


def _match_named(
    pair: Pair, built: Sequence[InterfaceRow], plans: Sequence[Interface], found: Found
) -> tuple[list[InterfaceRow], list[Finding]]:
    """Tie the rows of a pair to the planned interfaces of the same name. Returns the rows
    without a name (when the pair has planned interfaces) and the `not-planned` findings."""
    a, b = sorted(pair)
    unnamed: list[InterfaceRow] = []
    findings: list[Finding] = []
    for r in built:
        hits = [p for p in plans if any(same_name(p.name, n) for n in _names(r))]
        for p in hits:
            _claim(found, p.id, r)
        if hits:
            continue
        if r.interface is None and plans:
            unnamed.append(r)
            continue
        what = f"interface {r.interface}" if r.interface else "a link without interface name"
        findings.append(
            Finding(
                "not-planned",
                f"{a} - {b}",
                f"{', '.join(r.harnesses)} has {what} between these blocks, which the block "
                "diagram does not plan: add the interface to the diagram, or correct the harness.",
            )
        )
    return unnamed, findings


def _match_unnamed(
    pair: Pair, unnamed: Sequence[InterfaceRow], plans: Sequence[Interface], found: Found
) -> Finding:
    """Rows of a pair without an interface name: they count for the one planned interface of
    the pair that is still open, else for none."""
    a, b = sorted(pair)
    hs = ", ".join(dict.fromkeys(h for r in unnamed for h in r.harnesses))
    still = [p for p in plans if not found[p.id]]
    name_it = "Give the connectors the interface name of the diagram."
    if len(still) == 1:
        for r in unnamed:
            _claim(found, still[0].id, r)
        return Finding(
            "not-named",
            still[0].id,
            f"{hs} joins {a} and {b} without an interface name; it is counted for "
            f"{still[0].id}, the one open interface of the pair. {name_it}",
        )
    ids = ", ".join(p.id for p in (still or plans))
    return Finding(
        "not-named",
        f"{a} - {b}",
        f"{hs} joins {a} and {b} without an interface name, so it counts for none of {ids}. "
        f"{name_it}",
    )


def _planned(
    diagram: Diagram,
    i: Interface,
    built_by: tuple[str, ...],
    kinds: dict[str, str | None],
    explicit: set[str],
    problems: Sequence[tuple[str, TieProblem]],
    unwired: Collection[tuple[str, str]] = (),
) -> tuple[Planned, list[Finding], list[str]]:
    """The state per model of the planned interface `i`, the `kind-not-model` findings of the
    harnesses tied by name and the harnesses without a kind. `problems`: the errors of the
    harnesses that implement `i` explicitly, as (harness, problem). `unwired`: the (harness,
    interface id) ties with no wire between the two blocks yet: a model built only by such
    harnesses is `started`, not `done` (HF5-02)."""

    def built(harnesses: tuple[str, ...]) -> str:
        return STARTED if all((h, i.id) in unwired for h in harnesses) else DONE

    errors = tuple(
        Finding(t.code, i.id, t.message, "error") for _, t in problems if t.severity == "error"
    )
    bad = {h for h, t in problems if t.severity == "error"}
    need = diagram.needed_models(i)
    if need is None:
        if bad:
            state = ModelState(ANY, PROBLEM, built_by)
        elif built_by:
            state = ModelState(ANY, built(built_by), built_by)
        else:
            state = ModelState(ANY, OPEN)
        return Planned(i, built_by, (state,), errors), [], []
    states: list[ModelState] = []
    for m in need:
        mine = tuple(h for h in built_by if kinds.get(h) == m)
        if any(kinds.get(h) == m for h in bad):
            states.append(ModelState(m, PROBLEM, mine))
        elif mine:
            states.append(ModelState(m, built(mine), mine))
        else:
            states.append(ModelState(m, OPEN))
    have = ", ".join(need) if need else "none"
    findings = [
        Finding(
            "kind-not-model",
            i.id,
            f"{h} is a {kinds[h]} harness, but the models that {i.from_block} and {i.to_block} "
            f"both have are: {have}.",
        )
        for h in built_by
        if h not in explicit and kinds.get(h) is not None and kinds.get(h) not in need
    ]
    kindless = [h for h in built_by if kinds.get(h) is None and h not in explicit]
    return Planned(i, built_by, tuple(states), errors), findings, kindless


def _only(rows: Sequence[InterfaceRow], keep: Callable[[str], bool]) -> list[InterfaceRow]:
    """The rows with only the harnesses that `keep` accepts (rows left with none are dropped)."""
    out = []
    for r in rows:
        hs = tuple(h for h in r.harnesses if keep(h))
        if hs:
            out.append(r if hs == r.harnesses else replace(r, harnesses=hs))
    return out


def _explicit(
    diagram: Diagram,
    views: Sequence[tuple[str, HarnessView]],
    rows: Sequence[InterfaceRow],
    blocks: set[str],
    found: Found,
) -> tuple[dict[str, list[tuple[str, TieProblem]]], list[Finding], set[tuple[str, str]]]:
    """Tie the harnesses with `harness.implements` to the interfaces they name. Returns the
    errors by interface id (as (harness, problem)), the other findings and the (harness,
    interface id) of the ties with no wire between the two blocks yet (`not-wired`)."""
    ties = {name: view.meta.harness.implements for name, view in views}
    kinds = {name: view.meta.harness.kind for name, view in views}
    problems: dict[str, list[tuple[str, TieProblem]]] = {}
    findings: list[Finding] = []
    unwired: set[tuple[str, str]] = set()
    pairs = inline_pairs(views)
    for name, _ in views:
        ids = ties[name]
        if not ids:
            continue
        others = {h: (kinds[h], ties[h]) for h in ties if h != name and ties[h]}
        mates, chain = chain_mates(views, name, pairs)
        found_problems = tie_problems(diagram, name, kinds[name], ids, mates, others, chain)
        failed = {t.interface for t in found_problems if t.severity == "error"}
        for t in found_problems:
            if diagram.interface(t.interface) is None:
                findings.append(Finding(t.code, name, t.message, t.severity))
            elif t.severity == "error":
                problems.setdefault(t.interface, []).append((name, t))
            else:
                findings.append(Finding(t.code, t.interface, t.message, t.severity))
        mine = [r for r in rows if name in r.harnesses]
        wired = {_pair(r.device_a, r.device_b or "") for r in mine}
        covered: set[Pair] = set()
        for iid in ids:
            i = diagram.interface(iid)
            if i is None:
                continue
            covered.add(_pair(*i.ends))
            if iid not in failed or all(
                t.code == "claimed-twice" for t in found_problems if t.interface == iid
            ):
                found[iid] += [name] if name not in found[iid] else []
            if iid not in failed and _pair(*i.ends) not in wired:
                unwired.add((name, iid))
                findings.append(
                    Finding(
                        "not-wired",
                        iid,
                        f"{name} mates {i.from_block} and {i.to_block}, but no wire joins them "
                        "yet: it is still to be built.",
                    )
                )
        for pair in sorted(wired - covered, key=sorted):
            if not pair <= blocks or len(pair) != 2:
                continue
            a, b = sorted(pair)
            findings.append(
                Finding(
                    "not-listed",
                    f"{a} - {b}",
                    f"{name} joins {a} and {b}, but harness.implements names no interface of "
                    "this pair: add its id, or remove the link from the harness.",
                )
            )
    return problems, findings, unwired


def _add(out: list[str | None], names: Sequence[str]) -> None:
    for n in names:
        if (n or None) not in out:
            out.append(n or None)


def _carries(names: Sequence[str | tuple[str, ...] | None], others: Sequence[Interface]) -> bool:
    """True when one of `names` is the name of one of the interfaces `others`."""
    return any(same_name(o.name, n) for o in others for n in names)


def _mated_ends(view: HarnessView, i: Interface, others: Sequence[Interface]) -> Ends:
    """The connectors of a harness that mate each block of `i` (for a harness without a wire
    between them): those with the interface name of `i`, else those that carry no other planned
    interface of the block."""
    in_yml = view.yaml_data.get("connectors") or {}
    ends: list[tuple[str | None, ...]] = []
    for block in i.ends:
        mates = [m for cid, m in view.meta.connectors.items() if cid in in_yml]
        mates = [m for m in mates if m.mates_device == block]
        named = [m for m in mates if same_name(m.interface, i.name)]
        if not named:
            mine = [o for o in others if block in o.ends]
            named = [m for m in mates if not _carries([m.interface], mine)]
        out: list[str | None] = []
        _add(out, [m.mates_connector or "" for m in named])
        ends.append(tuple(out))
    return ends[0], ends[1]


def _ends(
    diagram: Diagram,
    i: Interface,
    harnesses: Sequence[str],
    rows_of: dict[str, list[InterfaceRow]],
    views_of: dict[str, HarnessView],
) -> Ends:
    """The box connectors of `harnesses` at the from end and the to end of `i`: those of the
    links of the harnesses between the two blocks with the name of `i` (else the links that carry
    no other planned interface of the pair); for a harness without such a link, its connectors
    that mate each block."""
    pair = _pair(*i.ends)
    others = [o for o in diagram.interfaces if o.id != i.id]
    same_pair = [o for o in others if _pair(*o.ends) == pair]
    a: list[str | None] = []
    b: list[str | None] = []
    for h in harnesses:
        rows = [r for r in rows_of.get(h, []) if _pair(r.device_a, r.device_b or "") == pair]
        mine = [r for r in rows if any(same_name(i.name, n) for n in _names(r))]
        if not mine:
            mine = [r for r in rows if not _carries(_names(r), same_pair)]
        if not mine:
            if h in views_of:
                here, there = _mated_ends(views_of[h], i, others)
                _add(a, [n or "" for n in here])
                _add(b, [n or "" for n in there])
            continue
        for r in mine:
            forward = r.device_a == i.from_block
            _add(a, r.connectors_a if forward else r.connectors_b)
            _add(b, r.connectors_b if forward else r.connectors_a)
    return tuple(a), tuple(b)


def _per_harness(pins: Sequence[DevicePin]) -> dict[str, list[InterfaceRow]]:
    """The links between two devices of each harness alone, by harness."""
    by: dict[str, list[DevicePin]] = {}
    for p in pins:
        by.setdefault(p.harness, []).append(p)
    return {h: _links_alone(mine) for h, mine in by.items()}


def _links_alone(mine: Sequence[DevicePin]) -> list[InterfaceRow]:
    """The links between two different devices of the pins `mine` (of one harness, or all)."""
    return [r for r in interface_rows(mine) if r.device_b is not None and r.device_a != r.device_b]


def _naming(view: HarnessView | None) -> Naming:
    """How the project writes its signal names: the reviewed `config/naming.json` of the
    harness, as the rules read it (`hds.drc.context`)."""
    if view is None:
        return BUILT_IN
    f = view.config.file("naming")
    return naming_of(f.values()) if f.usable else BUILT_IN


def link_pairs(
    diagram: Diagram, i: Interface, harness: str, pins: Sequence[DevicePin]
) -> list[tuple[DevicePin, FarEnd]]:
    """The pins of the two blocks of `i` that a wire of `harness` (or of its chain of inline
    pairs) joins to the other block, each with the far end it reaches there: those of the
    connectors with the name of `i`, else those of the connectors that carry no other planned
    interface of the pair (as `_ends`). Each joined pair of pins comes twice, once from each
    end. `pins`: `hds.interfaces.device_pins` of the folder. Pins of a link (R202) lists them."""
    a, b = i.ends
    joined: list[tuple[DevicePin, FarEnd]] = []
    for p in pins:
        if p.device not in (a, b):
            continue
        other = b if p.device == a else a
        for f in p.far_ends:
            if f.device == other and (p.harness == harness or harness in f.via):
                joined.append((p, f))
    same_pair = [o for o in diagram.interfaces if o.id != i.id and _pair(*o.ends) == _pair(*i.ends)]
    mine = [
        (p, f)
        for p, f in joined
        if same_name(i.name, p.interface) or same_name(i.name, f.interface)
    ]
    if not mine:
        mine = [(p, f) for p, f in joined if not _carries([p.interface, f.interface], same_pair)]
    return mine


def _link_pins(
    diagram: Diagram, i: Interface, harness: str, pins: Sequence[DevicePin]
) -> list[DevicePin]:
    """The pins of `link_pairs`, each once."""
    return list(dict.fromkeys(p for p, _f in link_pairs(diagram, i, harness, pins)))


def _line_checks(
    diagram: Diagram,
    i: Interface,
    lines: tuple[str, ...],
    harnesses: Sequence[str],
    pins: Sequence[DevicePin],
    views_of: dict[str, HarnessView],
) -> tuple[LineCheck, ...]:
    """The lines of the type of `i` against each harness that builds it (R71). A harness without
    a wire between the two blocks is left out (`not-wired` says so)."""
    out: list[LineCheck] = []
    for h in harnesses:
        mine = _link_pins(diagram, i, h, pins)
        if not mine:
            continue
        naming = _naming(views_of.get(h)).at(*i.ends)
        seen = tuple(
            dict.fromkeys(s.strip() for p in mine for s in p.signal.split(",") if s.strip())
        )
        given = {w.line: w for w in assign_lines(lines, seen, naming)}  # one wire, one line
        missing = tuple(x for x in lines if x not in given)
        shared = tuple((w.line, w.signal) for w in given.values() if w.how == "shared")
        carried = tuple((w.line, w.signal) for w in given.values())
        out.append(LineCheck(h, lines, missing, seen, shared, carried))
    return tuple(out)


def _with_lines(
    diagram: Diagram, p: Planned, pins: Sequence[DevicePin], views_of: dict[str, HarnessView]
) -> tuple[Planned, list[Finding]]:
    """`p` with the lines of its interface type checked (R71), and the `link-line-missing`
    findings."""
    i = p.interface
    lines = diagram.types.interface_lines(i.type)
    if not lines:
        return p, []
    checks = _line_checks(diagram, i, lines, p.harnesses, pins, views_of)
    found = [line_finding(i, c) for c in checks if c.missing]
    short_of = {c.harness: c.missing for c in checks if c.missing}
    states = tuple(_lines_missing(s, short_of) for s in p.states)
    return replace(p, lines=lines, line_checks=checks, states=states), found


def _lines_missing(s: ModelState, short_of: dict[str, tuple[str, ...]]) -> ModelState:
    """`s`, a done state whose harnesses lack the wire of a line, as `lines-missing` (HF6-06):
    one wire of a four-line bus does not build the link."""
    missing = tuple((h, short_of[h]) for h in s.harnesses if h in short_of)
    if s.state != DONE or not missing:
        return s
    return replace(s, state=LINES_MISSING, missing=missing)


def link_lines(
    folder: Path, config: Path | None, views: Sequence[tuple[str, HarnessView]]
) -> tuple[LineFinding, ...]:
    """The links of the block diagram of `folder` that `views` build without a wire for a line
    of their interface type (R71), for `drc --project` (`hds.project_status.read_status`).
    None when the folder has no block diagram, it cannot be read or has an error (`blocks
    check` says why), or no link has a type with `lines`."""
    path = blocks_path(folder)
    if not views or not path.is_file():
        return ()
    try:
        diagram = load_blocks(path, project_types(config))
    except (BlocksError, OSError):
        return ()
    if not any(diagram.types.interface_lines(i.type) for i in diagram.interfaces):
        return ()
    if any(p.severity == "error" for p in diagram.check()):
        return ()
    return tuple(
        LineFinding(c.harness, p.interface.id, c.missing, line_finding(p.interface, c).message)
        for p in verify(diagram, views).planned
        for c in p.line_checks
        if c.missing
    )


def line_finding(i: Interface, c: LineCheck) -> Finding:
    """The warning `link-line-missing` of a harness that builds `i` without a wire for each of
    the lines `c.missing`."""
    seen = ", ".join(c.seen) if c.seen else "none"
    return Finding(
        "link-line-missing",
        i.id,
        f"{i.label} ({i.type}): no wire for {', '.join(c.missing)} in {short(c.harness)} "
        f"(signal names seen: {seen}). Add the wire, or name its pins as the line.",
    )


def without_places(diagram: Diagram) -> Diagram:
    """The diagram without the places of its blocks and subsystem frames on the canvas, which
    `verify` does not read (the routes of the links stay: `Planned.interface` keeps them)."""
    return replace(
        diagram,
        blocks=tuple(replace(b, box=None) for b in diagram.blocks),
        subsystems=tuple(replace(s, box=None) for s in diagram.subsystems),
    )


def compared_part(diagram: Diagram) -> Diagram:
    """What `verify` reads of `diagram`: without the places of the blocks and frames, the
    notes, requirement IDs and own fields of the blocks, frames and links, and the title. The
    links that `Planned.interface` keeps are those of the diagram (`with_links_of`)."""
    return replace(
        diagram,
        title=None,
        blocks=tuple(replace(b, box=None, notes=None, reqs=(), fields=()) for b in diagram.blocks),
        subsystems=tuple(replace(s, box=None, notes=None) for s in diagram.subsystems),
        interfaces=tuple(replace(i, notes=None, reqs=(), fields=()) for i in diagram.interfaces),
    )


def with_links_of(result: Verification, diagram: Diagram) -> Verification:
    """`result` of a diagram that differs from `diagram` only in what `verify` does not read
    (`compared_part`), with the links of `diagram` in its planned interfaces: what `verify` of
    `diagram` gives."""
    planned = []
    for p in result.planned:
        now = diagram.interface(p.interface.id)
        planned.append(p if now is None or now is p.interface else replace(p, interface=now))
    if all(a is b for a, b in zip(planned, result.planned, strict=True)):
        return result  # the same object while the links are the same (a block moved)
    return replace(result, planned=tuple(planned))


class VerifyCache:
    """`verify` of the last diagram and harness views, given again while only the places of the
    blocks or frames, or notes, requirement IDs and own fields changed (`compared_part`) and the
    views are the same objects: a block dragged on the System tab of a project of 150 harnesses
    compared every harness with the diagram again (0.6 s, LAG-01), a note of a block of a
    diagram of 400 links 0.3-0.5 s on Windows (LAG2-04). Another change of the diagram reuses
    what the harnesses alone give (`view_parts`, most of the time)."""

    def __init__(self) -> None:
        self._last: tuple[Diagram, list[tuple[str, HarnessView]], Verification] | None = None
        self._parts: tuple[list[tuple[str, HarnessView]], ViewParts] | None = None
        self._known = PartsCache()  # the parts of the harnesses that did not change (LAG2-02)

    def verify(self, diagram: Diagram, views: Sequence[tuple[str, HarnessView]]) -> Verification:
        key, now = compared_part(diagram), list(views)
        last = self._last
        # the types are not compared with the diagram (`compare=False`): the same object
        if (
            last is not None
            and last[0].types is diagram.types
            and _same_views(last[1], now)
            and last[0] == key
        ):
            return with_links_of(last[2], diagram)  # a note of a link changed, or nothing
        result = verify(diagram, now, self.parts(now))
        self._last = (key, now, result)
        return result

    def parts(self, views: Sequence[tuple[str, HarnessView]]) -> ViewParts:
        """`view_parts` of `views`, worked out again only when they changed: the Check of the
        System tab gives Tie by id the links of each harness from here (SPD-02)."""
        now = list(views)
        known = self._parts
        if known is None or not _same_views(known[0], now):
            known = self._parts = (now, self._known.parts(now))
        return known[1]


def _same_views(a: Sequence[tuple[str, HarnessView]], b: Sequence[tuple[str, HarnessView]]) -> bool:
    """The same file names with the same view objects (a view is read again when its files
    change, `connection_list.ViewCache`)."""
    return len(a) == len(b) and all(
        x[0] == y[0] and x[1] is y[1] for x, y in zip(a, b, strict=True)
    )


@dataclass(frozen=True)
class ViewParts:
    """What `verify` works out from the harnesses alone (most of its time): the pins of each
    device, the rows between two devices and the rows of each harness (`view_parts`)."""

    pins: tuple[DevicePin, ...]
    rows: tuple[InterfaceRow, ...]
    rows_of: dict[str, list[InterfaceRow]]


class PartsCache:
    """`view_parts` of the harnesses of a folder, worked out again only for the harnesses whose
    pins can have changed (`DevicePinsCache`), the links of each harness alone too (LAG2-02: a
    saved harness of a project of 150 worked out the parts of all of them again). The rows
    between two devices of all harnesses together follow from the links gathered of each
    harness (`links_between`; SPD-14: they were gathered again from all pins, about 0.5 s after
    a save in a project of 400). The same parts as `view_parts`."""

    def __init__(self) -> None:
        self._pins = DevicePinsCache()
        self._rows: dict[str, tuple[list[DevicePin], LinksOfHarness, list[InterfaceRow]]] = {}

    def parts(self, views: Sequence[tuple[str, HarnessView]]) -> ViewParts:
        pins, of = self._pins.pins(views)
        mine: dict[str, list[DevicePin]] = {}
        for p in pins:  # in the order `_per_harness` takes them
            mine.setdefault(p.harness, []).append(p)
        rows_of: dict[str, list[InterfaceRow]] = {}
        kept: dict[str, tuple[list[DevicePin], LinksOfHarness, list[InterfaceRow]]] = {}
        for h, own in mine.items():
            hit = self._rows.get(h)
            if hit is None or hit[0] is not of[h]:
                links = LinksOfHarness.of(own)
                hit = (of[h], links, links.links())
            kept[h] = hit
            rows_of[h] = hit[2]
        self._rows = kept
        rows = links_between(pins, [hit[1] for hit in kept.values()])
        return ViewParts(tuple(pins), tuple(rows), rows_of)


def view_parts(views: Sequence[tuple[str, HarnessView]]) -> ViewParts:
    pins = tuple(device_pins(views))
    rows = [r for r in interface_rows(pins) if r.device_b is not None and r.device_a != r.device_b]
    return ViewParts(pins, tuple(rows), _per_harness(pins))


def verify(
    diagram: Diagram,
    views: Sequence[tuple[str, HarnessView]],
    parts: ViewParts | None = None,
) -> Verification:
    """The harnesses `views` (file name, view) of a project against its block diagram.
    `parts`: `view_parts` of `views`, when known (worked out here when None)."""
    kinds = {name: view.meta.harness.kind for name, view in views}
    explicit = {name for name, view in views if view.meta.harness.implements}
    parts = view_parts(views) if parts is None else parts
    pins = parts.pins
    rows = list(parts.rows)
    blocks = {b.name for b in diagram.blocks}
    found: Found = {i.id: [] for i in diagram.interfaces}
    problems, findings, unwired = _explicit(diagram, views, rows, blocks, found)
    by_pair, unknown = _by_pair(rows, blocks)
    findings = unknown + findings
    plans_of: dict[Pair, list[Interface]] = {}
    for i in diagram.interfaces:
        if i.from_block in blocks and i.to_block in blocks and i.from_block != i.to_block:
            plans_of.setdefault(_pair(*i.ends), []).append(i)
    for pair, built in by_pair.items():
        by_name = _only(built, lambda h: h not in explicit)
        if not by_name:
            continue
        plans = plans_of.get(pair, [])
        unnamed, more = _match_named(pair, by_name, plans, found)
        findings += more
        if unnamed:
            findings.append(_match_unnamed(pair, unnamed, plans, found))
    planned: list[Planned] = []
    no_kind: dict[str, None] = {}
    rows_of = parts.rows_of
    views_of = dict(views)
    for i in diagram.interfaces:
        p, more, kindless = _planned(
            diagram, i, tuple(found[i.id]), kinds, explicit, problems.get(i.id, []), unwired
        )
        states = tuple(
            replace(s, connectors=_ends(diagram, i, s.harnesses, rows_of, views_of))
            if s.harnesses
            else s
            for s in p.states
        )
        p = replace(p, states=states)
        p, missing = _with_lines(diagram, p, pins, views_of)
        more = [*more, *missing]
        planned.append(p)
        findings += [*more, *p.problems]
        no_kind.update(dict.fromkeys(kindless))
    findings += redundant_shared(diagram, planned)
    shared, waived = box_connector_shared_waived(diagram, views)
    findings += shared
    findings += port_not_on_device(diagram, views)
    findings += [
        Finding(
            "no-kind",
            h,
            f"the harness has no kind ({', '.join(MODELS)}, ...), so it counts for no model; "
            "set harness.kind in its sidecar.",
        )
        for h in no_kind
    ]
    ids = {i.id for i in diagram.interfaces}
    covers: dict[str, tuple[str, ...]] = {
        name: tuple(i for i in view.meta.harness.implements if i in ids)
        if name in explicit
        else tuple(iid for iid, hs in found.items() if name in hs)
        for name, view in views
    }
    return Verification(
        tuple(name for name, _ in views),
        tuple(planned),
        tuple(findings),
        covers,
        tuple(waived),
        tuple(box_connector_unticked(diagram, views)),
        kinds,
    )


def _at(state: ModelState, i: Interface, block: str) -> tuple[str, ...]:
    """The box connectors (named ones only) of `state` at the end of `i` on `block`."""
    names = state.connectors[0] if i.from_block == block else state.connectors[1]
    return tuple(n for n in names if n)


def redundant_shared(diagram: Diagram, planned: Sequence[Planned]) -> list[Finding]:
    """The warnings `redundant-shared` (roadmap R72): the two links of a redundant pair
    (`Interface.redundant_with`) built in one harness, or through one box connector of a block
    they share, for the same model (a link to a non-flight block counts for every model). The
    target is `IF-2 / IF-7`; the message names both links and what they share. No distance,
    segregation or routing rule is judged (rule 5)."""
    by_id = {p.interface.id: p for p in planned}
    out: list[Finding] = []
    for a, b in diagram.redundant_pairs():
        pa, pb = by_id.get(a.id), by_id.get(b.id)
        if pa is None or pb is None:
            continue
        seen: set[str] = set()
        for sa in pa.states:
            for sb in pb.states:
                if not sa.harnesses or not sb.harnesses:
                    continue
                if sa.model != sb.model and ANY not in (sa.model, sb.model):
                    continue
                model = sb.model if sa.model == ANY else sa.model
                harnesses = [short(h) for h in sa.harnesses if h in sb.harnesses]
                ports = [
                    f"{block} {c}"
                    for block in (x for x in a.ends if x in b.ends)
                    for c in _at(sa, a, block)
                    if c in _at(sb, b, block)
                ]
                if not harnesses and not ports:
                    continue
                if ports:
                    where = f"pass {', '.join(dict.fromkeys(ports))}"
                    if harnesses:
                        where += f" in {', '.join(harnesses)}"
                else:
                    where = f"are built in {', '.join(harnesses)}"
                scope = f" ({model})" if model != ANY else ""
                message = (
                    f"{a.id} and {b.id} are a redundant pair and both {where}{scope}: one failure "
                    "there takes out both sides."
                )
                if message not in seen:
                    seen.add(message)
                    out.append(Finding("redundant-shared", f"{a.id} / {b.id}", message))
    return out


def box_connector_shared(
    diagram: Diagram, views: Sequence[tuple[str, HarnessView]]
) -> list[Finding]:
    """The open warnings `box-connector-shared` (see `box_connector_shared_waived`)."""
    return box_connector_shared_waived(diagram, views)[0]


def _waived(view: HarnessView | None, code: str, target: str) -> bool:
    return view is not None and any(
        w.rule_id == code and w.target == target for w in view.meta.waivers
    )


def box_connector_shared_waived(
    diagram: Diagram, views: Sequence[tuple[str, HarnessView]]
) -> tuple[list[Finding], list[Finding]]:
    """The warnings `box-connector-shared` (roadmap R85): one for each box connector (sidecar
    `mates_device` and `mates_connector`) that two or more harnesses of one kind take, kinds
    that are models of the project only and not the box connectors of a block without models
    (`hds.drc.shared_boxes`, the rule of the same name in the rule report of each harness). The
    target is `PCDU J3`; the message names the harnesses and their kind. Returns the open
    warnings and those that every harness involved waived in its rule report (sidecar
    `waivers`, rule `box-connector-shared`, target its connector, HF5-06): one waiver alone
    leaves the warning open, since the other harnesses keep their own."""
    uses = [(name, view.meta.harness.kind, box_uses(view)) for name, view in views]
    views_of = dict(views)
    open_: list[Finding] = []
    waived: list[Finding] = []
    for (device, box, kind), takers in shared_boxes(uses, diagram.types, diagram).items():
        f = Finding(
            "box-connector-shared",
            f"{device} {box}",
            box_message(device, box, kind, list(dict.fromkeys(short(h) for h, _ in takers))),
        )
        every = all(_waived(views_of.get(h), "box-connector-shared", c) for h, c in takers)
        (waived if every else open_).append(f)
    return open_, waived


def box_connector_unticked(
    diagram: Diagram, views: Sequence[tuple[str, HarnessView]]
) -> list[Finding]:
    """The box connectors that two or more harnesses of one kind take, where the kind is marked
    as not taking a box connector alone (`hds.drc.unticked_kind`, the tick *Takes a box
    connector alone* taken away; HF9-03): `box-connector-shared` did not check them, so they
    are listed as not checked (not counted), never passed in silence."""
    uses = [(name, view.meta.harness.kind, box_uses(view)) for name, view in views]
    out: list[Finding] = []
    shared = shared_boxes(uses, diagram.types, diagram, unticked_kind)
    for (device, box, kind), takers in shared.items():
        harnesses = list(dict.fromkeys(short(h) for h, _ in takers))
        names = f"{', '.join(harnesses[:-1])} and {harnesses[-1]}"
        every = "both" if len(harnesses) == 2 else "all"
        message = (
            f"{device} {box} takes {names}, {every} {kind}; not checked, as the kind {kind} is "
            "marked as not taking a box connector alone (Types of the project…: Takes a box "
            "connector alone is not ticked)."
        )
        out.append(Finding("box-connector-shared", f"{device} {box}", message, "note"))
    return out


def _config_of(view: HarnessView) -> Path | None:
    """The config folder of a harness: the one it was read with, else `config/` next to it (the
    project views read the harnesses without one)."""
    if view.config.directory is not None:
        return Path(view.config.directory)
    if view.path is not None and (view.path.parent / "config").is_dir():
        return view.path.parent / "config"
    return None


def port_not_on_device(diagram: Diagram, views: Sequence[tuple[str, HarnessView]]) -> list[Finding]:
    """The warnings `port-not-on-device` (HF5-06): a box connector (`mates_connector`) of a
    block of the diagram that the library device of the block does not have (the device of its
    `library`, else of its name; read from the library of the config folder of each harness).
    A name that differs only in case is named. Nothing is compared without a library or a
    device of that name."""
    takers: dict[tuple[str, str], list[str]] = {}
    known: dict[tuple[str, str], tuple[str, tuple[str, ...]]] = {}
    # each device of each config folder is looked up once per call: every box connector of
    # every harness asked again, each time reading `library.json` and listing the library
    # folder (LAG-05: +100 ms on every change of a project with 312 devices)
    found: dict[tuple[Path | None, str], tuple[str, ...] | None] = {}
    with listing_once():  # and the library folder is listed once for all its devices
        for name, view in views:
            for device, box, _ in box_uses(view):
                block = diagram.block(device)
                if block is None:
                    continue  # not-in-diagram
                lib_name = block.library or device
                key = (_config_of(view), lib_name)
                if key not in found:
                    found[key] = device_connectors(*key)
                connectors = found[key]
                if not connectors or box in connectors:
                    continue
                known[(device, box)] = (lib_name, connectors)
                got = takers.setdefault((device, box), [])
                got += [short(name)] if short(name) not in got else []
    return [
        Finding(
            "port-not-on-device",
            f"{device} {box}",
            f"{', '.join(hs)} mate{'s' if len(hs) == 1 else ''} {device} {box}, but "
            f"{unknown_connector_text(device, box, *known[(device, box)])}: correct "
            "mates_connector, or give the device that connector.",
        )
        for (device, box), hs in takers.items()
    ]


def with_redundant(status: ProjectStatus, config: Path | None = None) -> ProjectStatus:
    """The status table of `drc --project` (`hds.project_status`) with the warnings
    `redundant-shared` of the block diagram of its folder (roadmap R72). Nothing changes when
    the folder has no block diagram, the diagram has no redundant pair or an error, or a
    harness cannot be read (the table names it)."""
    from hds.blocks import BlocksError, load_blocks, project_types
    from hds.connection_list import ProjectError, load_views

    path = status.folder / FILE_NAME
    if not path.is_file():
        return status
    try:
        d = load_blocks(path, project_types(config) if config is not None else None)
    except (BlocksError, OSError):
        return status
    if not d.redundant_pairs() or any(p.severity == "error" for p in d.check()):
        return status
    try:
        views = load_views(status.folder)
    except (ProjectError, OSError):
        return status
    found = tuple(f for f in verify(d, views).findings if f.code == "redundant-shared")
    return replace(status, redundant=found)


def short(harness: str) -> str:
    """The name of a harness on a line of the drawing: its file name without `.yml`."""
    return harness.removesuffix(".yml")


def _state_text(states: Sequence[ModelState], several: bool) -> str:
    parts = []
    for st in states:
        names = ", ".join(short(h) for h in st.harnesses)
        what = {
            DONE: names,
            STARTED: f"{names} ({NO_WIRE_YET})",
            LINES_MISSING: f"{names} ({missing_text(st.lines_missing)})",
            OPEN: "not built yet",
            PROBLEM: "problem",
        }[st.state]
        parts.append(f"{st.model} {what}" if several and st.model != ANY else what)
    return "; ".join(parts)


def built_text(planned: Planned | None, unknown: str = "") -> str:
    """Who builds the planned interface, per model, in one cell (the boundary list, R170):
    `FM W101; EM not built yet`, `W301` for a link to an EGSE, GSE or facility block, `no model
    in common` when its blocks share no model. `unknown`: the text of a model that is not done
    while a harness of the folder cannot be read (CHKF-16: that harness could build it), as in
    `Flatsat W107; EM not known (W103.yml cannot be read)`; "" (the default) says what the
    harnesses read build."""
    if planned is None:
        return unknown or "not built yet"
    if not planned.states:
        return "no model in common"
    if not unknown:
        return _state_text(planned.states, True)
    parts = [
        _state_text((st,), True) if st.state == DONE else _model_text(st.model, unknown)
        for st in planned.states
    ]
    return "; ".join(parts)


def _model_text(model: str, what: str) -> str:
    return what if model == ANY else f"{model} {what}"


def link_status(
    result: Verification, model: str | None = None, harness: str | None = None
) -> dict[str, LinkStatus]:
    """The state of each planned interface for the drawing (`hds.block_outputs.drawing`), for
    `model` (None: every model; a line is then solid only when every needed model has its
    harness). `harness`: the file name of the harness to highlight (the one open in the
    Workbench). A built line gets the box connectors at its two ends (`LinkStatus.ends`)."""
    mine = set(result.covers.get(harness, ())) if harness else set()
    out: dict[str, LinkStatus] = {}
    for p in result.planned:
        iid = p.interface.id
        light = iid in mine
        states = p.shown(model)
        if not states:
            out[iid] = LinkStatus(NOT_NEEDED, "", light)
            continue
        several = model is None and len(states) > 1
        bad = any(s.state in (PROBLEM, LINES_MISSING) for s in states) or (
            p.problem and not any(s.state == PROBLEM for s in p.states)
        )
        if bad:
            state = PROBLEM
        elif all(s.state == DONE for s in states):
            state = DONE
        else:
            state = OPEN
        out[iid] = LinkStatus(state, _state_text(states, several), light, _shown_ends(states))
    return out


def _shown_ends(states: Sequence[ModelState]) -> tuple[str, str]:
    """The box connectors written at the two ends of a line: those of the shown states when
    every one is built with the same connectors (with All models and models that use other
    connectors, or one not built yet, none). A connector that the sidecar does not name is
    left out: "not given" at both ends read as an error or a port of that name and crowded the
    block names (V645-B-05); the Check text and the Properties still say "not given"."""
    ends = {s.connectors for s in states}
    if len(ends) != 1 or any(s.state not in (DONE, LINES_MISSING) for s in states):
        return "", ""
    a, b = ends.pop()
    return connector_names([n for n in a if n]), connector_names([n for n in b if n])


def _count(n: int, one: str, many: str | None = None) -> str:
    """`n` with the word in the singular or the plural ("1 findings": VIS-24)."""
    return f"{n} {one if n == 1 else (many or one + 's')}"


def built_by(
    diagram: Diagram, views: Sequence[tuple[str, HarnessView]], ids: Sequence[str]
) -> dict[str, tuple[str, ...]]:
    """The interfaces of `ids` that harnesses of `views` build (explicitly or by name), with
    those harnesses, for a change that would leave them off the plan (Import list, HF4-17).
    Empty while the diagram has errors."""
    if any(p.severity == "error" for p in diagram.check()):
        return {}
    v = verify(diagram, views)
    out: dict[str, tuple[str, ...]] = {}
    for iid in ids:
        planned = v.planned_of(iid)
        if planned is None:
            continue
        files = [h for st in planned.shown(None) if st.state != OPEN for h in st.harnesses]
        if files:
            out[iid] = tuple(dict.fromkeys(files))
    return out
