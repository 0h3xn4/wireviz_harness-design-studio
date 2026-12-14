# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The harnesses of a project against its planned block diagram (`blocks verify [DIR]`).

The systems engineer plans interfaces between blocks (`system.blocks.yaml`, `hds.blocks`); the
AIT engineer builds harnesses whose end connectors name the device they mate (`mates_device`)
and the interface they carry (`interface`, the ICD field of the connector sidecar). This module
compares the two, read only, through the device-to-device rows of `hds.interfaces`
(`interface_rows`):

- A harness link between two blocks **implements** a planned interface of that pair when the
  interface name of one of its ends is the name of the planned interface. Names compare without
  case, spaces, `-` and `_` ("28V power" is "28 V power"). A link without an interface name
  implements the planned interface of the pair when the pair has only one that is still open
  (warning `not-named`: name it, so the tie does not depend on that).
- **Per model:** an interface between two flight blocks needs one harness per model that both
  blocks have (`Diagram.needed_models`); the harness kind (`harness.kind`) tells which model a
  harness is for. A link to an EGSE, GSE or facility block needs one harness of any kind.
- The state of a planned interface for a model is `done` (the harnesses) or `open` (no harness
  yet: work to do, not a problem).
- **Findings** (all warnings; the errors are those of the diagram itself, `blocks check`):
  `not-planned` (a harness joins two blocks with an interface that the diagram does not plan),
  `not-in-diagram` (a harness end names a device that is no block of the diagram), `not-named`
  (see above), `kind-not-model` (the harness kind is not a model that both blocks have) and
  `no-kind` (the harness has no kind, so it counts for no model).

Nothing is written into a harness or into the diagram."""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from hds.adapter import HarnessView
from hds.blocks import FILE_NAME, MODELS, Diagram, Interface
from hds.interfaces import InterfaceRow, device_pins, interface_rows

VERIFY_FORMAT = "hds-blocks-verify"  # the `format` of the JSON result
VERIFY_VERSION = 1
ANY = "any"  # the model of a link to an EGSE, GSE or facility block: one harness of any kind
DONE, OPEN = "done", "open"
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
        return f"{self.model}: {', '.join(self.harnesses)}"


@dataclass(frozen=True)
class Planned:
    """A planned interface with the harnesses that implement it and its state per model."""

    interface: Interface
    harnesses: tuple[str, ...]
    states: tuple[ModelState, ...]

    @property
    def open(self) -> bool:
        return any(s.state == OPEN for s in self.states)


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

    def counts(self, model: str | None = None) -> tuple[int, int]:
        """(done, open) over the states of all planned interfaces (of `model` only, when given;
        a link to a non-flight block counts for every model)."""
        done = opened = 0
        for p in self.planned:
            for s in p.states:
                if model is not None and s.model not in (model, ANY):
                    continue
                if s.state == DONE:
                    done += 1
                else:
                    opened += 1
        return done, opened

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
        out.append(
            f"{FILE_NAME}: {len(self.planned)} planned interfaces, {len(self.harnesses)} "
            f"harnesses; {done} done and {opened} open{scope}; {len(self.findings)} findings"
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
            "interfaces": [
                {
                    "id": p.interface.id,
                    "from": p.interface.from_block,
                    "to": p.interface.to_block,
                    "name": p.interface.name,
                    "type": p.interface.type,
                    "harnesses": list(p.harnesses),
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
    diagram: Diagram, i: Interface, built_by: tuple[str, ...], kinds: dict[str, str | None]
) -> tuple[Planned, list[Finding], list[str]]:
    """The state per model of the planned interface `i`, the `kind-not-model` findings and the
    harnesses without a kind."""
    need = diagram.needed_models(i)
    if need is None:
        state = ModelState(ANY, DONE, built_by) if built_by else ModelState(ANY, OPEN)
        return Planned(i, built_by, (state,)), [], []
    states = tuple(
        ModelState(m, DONE, mine)
        if (mine := tuple(h for h in built_by if kinds.get(h) == m))
        else ModelState(m, OPEN)
        for m in need
    )
    have = ", ".join(need) if need else "none"
    findings = [
        Finding(
            "kind-not-model",
            i.id,
            f"{h} is a {kinds[h]} harness, but the models that {i.from_block} and {i.to_block} "
            f"both have are: {have}.",
        )
        for h in built_by
        if kinds.get(h) is not None and kinds.get(h) not in need
    ]
    return Planned(i, built_by, states), findings, [h for h in built_by if kinds.get(h) is None]


def verify(diagram: Diagram, views: Sequence[tuple[str, HarnessView]]) -> Verification:
    """The harnesses `views` (file name, view) of a project against its block diagram."""
    kinds = {name: view.meta.harness.kind for name, view in views}
    rows = [
        r
        for r in interface_rows(device_pins(views))
        if r.device_b is not None and r.device_a != r.device_b
    ]
    blocks = {b.name for b in diagram.blocks}
    by_pair, findings = _by_pair(rows, blocks)
    plans_of: dict[Pair, list[Interface]] = {}
    for i in diagram.interfaces:
        if i.from_block in blocks and i.to_block in blocks and i.from_block != i.to_block:
            plans_of.setdefault(_pair(*i.ends), []).append(i)
    found: Found = {i.id: [] for i in diagram.interfaces}
    for pair, built in by_pair.items():
        plans = plans_of.get(pair, [])
        unnamed, more = _match_named(pair, built, plans, found)
        findings += more
        if unnamed:
            findings.append(_match_unnamed(pair, unnamed, plans, found))
    planned: list[Planned] = []
    no_kind: dict[str, None] = {}
    for i in diagram.interfaces:
        p, more, kindless = _planned(diagram, i, tuple(found[i.id]), kinds)
        planned.append(p)
        findings += more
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
    return Verification(tuple(name for name, _ in views), tuple(planned), tuple(findings))
