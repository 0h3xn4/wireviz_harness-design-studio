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
  **problem**: the interface is drawn red); a harness without a kind is a warning. A harness that
  mates both blocks but has no wire between them yet is the warning `not-wired`. A link of such a
  harness between two blocks that its list leaves out is the warning `not-listed`.
- **By name**, for a harness without `implements`, through the device-to-device rows of
  `hds.interfaces` (`interface_rows`): a harness link between two blocks implements a planned
  interface of that pair when the interface name of one of its ends is the name of the planned
  interface. Names compare without case, spaces, `-` and `_` ("28V power" is "28 V power"). A
  link without an interface name implements the planned interface of the pair when the pair has
  only one that is still open (warning `not-named`: name it, so the tie does not depend on that).

**Per model:** an interface between two flight blocks needs one harness per model that both
blocks have (`Diagram.needed_models`); the harness kind (`harness.kind`) tells which model a
harness is for. A link to an EGSE, GSE or facility block needs one harness of any kind. The state
of a planned interface for a model is `done` (the harnesses), `open` (no harness yet: work to do,
not a fault) or `problem` (a harness of that model implements it with an error).

The other findings are warnings: `not-planned` (a harness joins two blocks with an interface that
the diagram does not plan), `not-in-diagram` (a harness end names a device that is no block of
the diagram), `kind-not-model` of a harness tied by name, and `no-kind` (the harness has no kind,
so it counts for no model).

Nothing is written into a harness or into the diagram."""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from typing import Any

from hds.adapter import HarnessView
from hds.block_outputs import NOT_NEEDED, LinkStatus
from hds.blocks import FILE_NAME, MODELS, Diagram, Interface
from hds.drc import TieProblem, mated_devices, tie_problems
from hds.interfaces import InterfaceRow, device_pins, interface_rows

VERIFY_FORMAT = "hds-blocks-verify"  # the `format` of the JSON result
VERIFY_VERSION = 1
ANY = "any"  # the model of a link to an EGSE, GSE or facility block: one harness of any kind
DONE, OPEN, PROBLEM = "done", "open", "problem"
_IGNORED = re.compile(r"[\s_-]+")


def same_name(a: str | None, b: str | None) -> bool:
    """True when two interface names are the same name (without case, spaces, `-` and `_`)."""
    if not a or not b:
        return False
    return _IGNORED.sub("", a).casefold() == _IGNORED.sub("", b).casefold()


def _names(row: InterfaceRow) -> list[str]:
    """The interface names of the two ends of a row (`A / B` when they differ)."""
    return [] if row.interface is None else row.interface.split(" / ")


@dataclass(frozen=True)
class ModelState:
    """The state of a planned interface for one model (`ANY` for a link to a non-flight
    block): `done` with the harnesses that implement it, or `open`."""

    model: str
    state: str
    harnesses: tuple[str, ...] = ()

    def text(self) -> str:
        if self.state == OPEN:
            return f"{self.model}: open"
        names = ", ".join(self.harnesses)
        if self.state == PROBLEM:
            return f"{self.model}: problem" + (f" ({names})" if names else "")
        return f"{self.model}: {names}"


@dataclass(frozen=True)
class Planned:
    """A planned interface with the harnesses that implement it and its state per model."""

    interface: Interface
    harnesses: tuple[str, ...]
    states: tuple[ModelState, ...]
    problems: tuple[Finding, ...] = ()  # the errors of the harnesses that implement it

    @property
    def open(self) -> bool:
        return any(s.state == OPEN for s in self.states)

    @property
    def problem(self) -> bool:
        return bool(self.problems)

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

    def counts(self, model: str | None = None) -> tuple[int, int]:
        """(done, open) over the states of all planned interfaces (of `model` only, when given;
        a link to a non-flight block counts for every model). A problem is not done: it counts
        as open (`problems` counts it)."""
        done = opened = 0
        for p in self.planned:
            for s in p.shown(model):
                if s.state == DONE:
                    done += 1
                else:
                    opened += 1
        return done, opened

    def problems(self, model: str | None = None) -> int:
        """The number of states with a problem (of `model` only, when given)."""
        return sum(s.state == PROBLEM for p in self.planned for s in p.shown(model))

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
            what = "; ".join(s.text() for s in states) if states else "no model in common"
            out.append(f"{i.id}  {i.from_block} - {i.to_block}: {i.label} ({i.type}): {what}")
        out += [f.text() for f in self.findings]
        done, opened = self.counts(model)
        scope = f" for {model}" if model else ""
        bad = self.problems(model)
        trouble = f", {bad} of them with a problem" if bad else ""
        out.append(
            f"{FILE_NAME}: {len(self.planned)} planned interfaces, {len(self.harnesses)} "
            f"harnesses; {done} done and {opened} open{scope}{trouble}; "
            f"{len(self.findings)} findings"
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
                        {"model": s.model, "state": s.state, "harnesses": list(s.harnesses)}
                        for s in p.states
                        if model is None or s.model in (model, ANY)
                    ],
                }
                for p in self.planned
            ],
            "findings": [f.to_dict() for f in self.findings],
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
            f"{', '.join(hs)} mates this device, which is no block of the block diagram: add the "
            "block, or correct mates_device.",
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
) -> tuple[Planned, list[Finding], list[str]]:
    """The state per model of the planned interface `i`, the `kind-not-model` findings of the
    harnesses tied by name and the harnesses without a kind. `problems`: the errors of the
    harnesses that implement `i` explicitly, as (harness, problem)."""
    errors = tuple(
        Finding(t.code, i.id, t.message, "error") for _, t in problems if t.severity == "error"
    )
    bad = {h for h, t in problems if t.severity == "error"}
    need = diagram.needed_models(i)
    if need is None:
        if bad:
            state = ModelState(ANY, PROBLEM, built_by)
        elif built_by:
            state = ModelState(ANY, DONE, built_by)
        else:
            state = ModelState(ANY, OPEN)
        return Planned(i, built_by, (state,), errors), [], []
    states: list[ModelState] = []
    for m in need:
        mine = tuple(h for h in built_by if kinds.get(h) == m)
        if any(kinds.get(h) == m for h in bad):
            states.append(ModelState(m, PROBLEM, mine))
        elif mine:
            states.append(ModelState(m, DONE, mine))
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
) -> tuple[dict[str, list[tuple[str, TieProblem]]], list[Finding]]:
    """Tie the harnesses with `harness.implements` to the interfaces they name. Returns the
    errors by interface id (as (harness, problem)) and the other findings."""
    ties = {name: view.meta.harness.implements for name, view in views}
    kinds = {name: view.meta.harness.kind for name, view in views}
    problems: dict[str, list[tuple[str, TieProblem]]] = {}
    findings: list[Finding] = []
    for name, view in views:
        ids = ties[name]
        if not ids:
            continue
        others = {h: (kinds[h], ties[h]) for h in ties if h != name and ties[h]}
        found_problems = tie_problems(diagram, name, kinds[name], ids, mated_devices(view), others)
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
    return problems, findings


def verify(diagram: Diagram, views: Sequence[tuple[str, HarnessView]]) -> Verification:
    """The harnesses `views` (file name, view) of a project against its block diagram."""
    kinds = {name: view.meta.harness.kind for name, view in views}
    explicit = {name for name, view in views if view.meta.harness.implements}
    rows = [
        r
        for r in interface_rows(device_pins(views))
        if r.device_b is not None and r.device_a != r.device_b
    ]
    blocks = {b.name for b in diagram.blocks}
    found: Found = {i.id: [] for i in diagram.interfaces}
    problems, findings = _explicit(diagram, views, rows, blocks, found)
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
    for i in diagram.interfaces:
        p, more, kindless = _planned(
            diagram, i, tuple(found[i.id]), kinds, explicit, problems.get(i.id, [])
        )
        planned.append(p)
        findings += [*more, *p.problems]
        no_kind.update(dict.fromkeys(kindless))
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
    return Verification(tuple(name for name, _ in views), tuple(planned), tuple(findings), covers)


def short(harness: str) -> str:
    """The name of a harness on a line of the drawing: its file name without `.yml`."""
    return harness.removesuffix(".yml")


def _state_text(states: Sequence[ModelState], several: bool) -> str:
    parts = []
    for st in states:
        names = ", ".join(short(h) for h in st.harnesses)
        what = {DONE: names, OPEN: "not built yet", PROBLEM: "problem"}[st.state]
        parts.append(f"{st.model} {what}" if several and st.model != ANY else what)
    return "; ".join(parts)


def link_status(
    result: Verification, model: str | None = None, harness: str | None = None
) -> dict[str, LinkStatus]:
    """The state of each planned interface for the drawing (`hds.block_outputs.drawing`), for
    `model` (None: every model; a line is then solid only when every needed model has its
    harness). `harness`: the file name of the harness to highlight (the one open in the
    Workbench)."""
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
        bad = any(s.state == PROBLEM for s in states) or (
            p.problem and not any(s.state == PROBLEM for s in p.states)
        )
        if bad:
            state = PROBLEM
        elif all(s.state == DONE for s in states):
            state = DONE
        else:
            state = OPEN
        out[iid] = LinkStatus(state, _state_text(states, several), light)
    return out
