# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Workmanship references (roadmap R97): which process of a harness follows which reference.

The optional config file `config/workmanship.json` (`hds.config`) holds, for each process, the
reference that the bench follows (`references`: process -> text, for example the chapter of a
workmanship standard or a work instruction of the team), an optional review list for each splice
and joint (`splice_checks`) and two optional limits (`max_wires_per_joint`,
`max_shield_wires_per_splice`) for the rules `joint-wire-count` and `shield-splice-count`. The
opt-in profile `nasa-std-8739.4a` writes chapter numbers and short titles; nothing here has a
built-in reference or limit.

The processes of a harness (`processes`): each pin termination of its connectors (`crimp`,
`solder` and those of the project), then `connector termination` for the connectors with a wired
pin that has no termination (its reference reads `to fill in`: the termination of those pins is
not known, R104 TPL-29), then `splice`, `joint`, `pigtail_splice` (the connectors whose factory
pigtail leads are spliced to the harness wires, HF6-01; reference of `pigtail_splice`, else of
`splice`; location `to fill in`), `shield`, `sleeving` (a splice or a
joint is covered with sleeving) and `stripping` when the harness has them, then always
`harness_identification`, `connector_mating` and `test`, then each other process of
`references` (the team's own, such as `lacing`: the tool cannot tell whether a harness uses it).
The harness plan shows them on the sheet *Workmanship*; the independent check
(`hds.ods.verify`) works them out again without this module.

The band of each splice and joint on the sheet gives its count of wires and the limit of the team
(`wires_text`): `wires: 48 (max_wires_per_joint 24)`, or `wires: 48 (joint-wire-count not
checked: no max_wires_per_joint)` when the file gives no limit. The review list (`splice_checks`)
is the same for every splice and joint, so the sheet prints it once and names them all."""

from __future__ import annotations

from dataclasses import dataclass

from hds.adapter import ConnectorView, HarnessView, WireView
from hds.config import WORKMANSHIP_PROCESSES, Config
from hds.pin_rows import natural_key

FILE = "workmanship"
# The processes that the tool knows besides the pin terminations of the project, in the order of
# the sheet. `harness_identification`, `connector_mating` and `test` are on every harness.
SPLICE, JOINT, SHIELD, SLEEVING, STRIPPING = "splice", "joint", "shield", "sleeving", "stripping"
# the connectors whose factory pigtail leads the bench splices to the harness wires (sidecar
# pigtail and pigtail_splice, HF6-01): its reference is that of `pigtail_splice` when the file
# gives one, else that of `splice`; its location is always `to fill in`
PIGTAIL_SPLICE = "pigtail_splice"
IDENTIFICATION, MATING, TEST = "harness_identification", "connector_mating", "test"
# the row of the connectors whose wired pins have no termination; its reference is `to fill in`
CONNECTOR_TERMINATION = "connector termination"
TO_FILL = "to fill in"
LIMIT_KEY = "max_wires_per_joint"
PROCESSES = WORKMANSHIP_PROCESSES
ALWAYS = (IDENTIFICATION, MATING, TEST)
HARNESS = "harness"  # the item of a process of the whole harness


@dataclass(frozen=True)
class Workmanship:
    """The usable values of `config/workmanship.json`: the references (never empty) and the
    review list of a splice or joint (may be empty)."""

    references: dict[str, str]
    splice_checks: tuple[str, ...] = ()
    max_wires: int | None = None  # max_wires_per_joint, None: not given (not checked)


def workmanship(config: Config) -> Workmanship | None:
    """The references of a reviewed `config/workmanship.json`; None when there is no file, it is
    a placeholder, or it has no references (the plan then has no sheet *Workmanship*)."""
    f = config.file(FILE)
    if not f.usable:
        return None
    refs = f.values().get("references")
    if not isinstance(refs, dict) or not refs:
        return None
    checks = f.values().get("splice_checks")
    listed = tuple(str(c) for c in checks) if isinstance(checks, list) else ()
    limit = f.values().get(LIMIT_KEY)
    most = limit if isinstance(limit, int) and not isinstance(limit, bool) else None
    return Workmanship({str(k): str(v) for k, v in refs.items()}, listed, most)


def wires_text(count: int, limit: int | None) -> str:
    """The count of wires of a splice or joint on the sheet, with the limit of the team."""
    if limit is None:
        return f"wires: {count} (joint-wire-count not checked: no {LIMIT_KEY})"
    return f"wires: {count} ({LIMIT_KEY} {limit})"


def unterminated(connectors: list[ConnectorView], wires: list[WireView]) -> list[str]:
    """The connectors (not the splices and joints) with a pin that a wire reaches and that has
    no sidecar `termination`, in the order of `connectors`."""
    ends = {
        (str(cid), str(pin))
        for w in wires
        for cid, pin in ((w.from_connector, w.from_pin), (w.to_connector, w.to_pin))
        if cid is not None and pin is not None
    }
    return [
        c.id
        for c in connectors
        if not c.is_splice and any((c.id, p) in ends and not c.pin(p).termination for p in c.pins)
    ]


def nodes(view: HarnessView) -> list[ConnectorView]:
    """The splices and joints of the harness, in natural order of their names."""
    return sorted((c for c in view.connectors() if c.is_splice), key=lambda c: natural_key(c.id))


def node_kind(c: ConnectorView) -> str:
    """`joint` for a joint (sidecar `joint: true`), else `splice`."""
    return JOINT if c.is_joint else SPLICE


def node_termination(c: ConnectorView) -> str | None:
    """The termination of a splice or joint: the sidecar `termination` of its first pin (the
    heading of its block on the plan shows the same)."""
    return c.pin(c.pins[0]).termination if c.pins else None


def wires_at(wires: list[WireView], cid: str) -> list[WireView]:
    """The wires (shields too) with an end on connector `cid`; a wire with both ends there is
    listed twice, once per end."""
    out = []
    for w in wires:
        out += [w] * ((w.from_connector == cid) + (w.to_connector == cid))
    return out


def _joined(items: list[str]) -> str:
    return ", ".join(items)


def _terminations(connectors: list[ConnectorView], known: tuple[str, ...]) -> list[tuple[str, str]]:
    """Each pin termination of the connectors (not the splices and joints) with the connectors
    that use it: those of the project first, in its order, then the others by name."""
    by_termination: dict[str, list[str]] = {}
    for c in connectors:
        if c.is_splice:
            continue
        for p in c.pins:
            t = c.pin(p).termination
            if t and c.id not in by_termination.setdefault(t, []):
                by_termination[t].append(c.id)
    order = [t for t in known if t in by_termination]
    order += sorted((t for t in by_termination if t not in known), key=natural_key)
    return [(t, _joined(by_termination[t])) for t in order]


def spliced_leads(c: ConnectorView) -> bool:
    """True when the factory pigtail leads of the connector `c` are spliced to the harness wires
    (sidecar pigtail and pigtail_splice; a splice or joint never)."""
    return not c.is_splice and bool(c.meta.pigtail and c.meta.pigtail_splice)


def reference(references: dict[str, str], process: str) -> str | None:
    """The reference of `process` in `references`; a pigtail splice without its own reference
    takes that of `splice` (the same work: a lead spliced to a wire)."""
    got = references.get(process)
    if not got and process == PIGTAIL_SPLICE:
        got = references.get(SPLICE)
    return got or None


def processes(view: HarnessView, references: dict[str, str]) -> list[tuple[str, str]]:
    """The processes of the harness in the order of the sheet, each with its item: the
    connectors of a termination, the splices, the joints, the shielded cables, the splices and
    joints under sleeving, the connectors that mate, or `harness`."""
    connectors = sorted(view.connectors(), key=lambda c: natural_key(c.id))
    known = view.config.types.termination_keys()
    out = _terminations(connectors, known)
    open_ends = unterminated(connectors, view.wires())
    if open_ends:
        out.append((CONNECTOR_TERMINATION, _joined(open_ends)))
    splices = [c.id for c in connectors if c.is_splice and not c.is_joint]
    joints = [c.id for c in connectors if c.is_joint]
    pigtails = [c.id for c in connectors if spliced_leads(c)]
    shielded = sorted((c.id for c in view.cables() if c.shield), key=natural_key)
    plugs = [c.id for c in connectors if not c.is_splice]
    wired = any(w.from_connector or w.to_connector for w in view.wires())
    if splices:
        out.append((SPLICE, _joined(splices)))
    if joints:
        out.append((JOINT, _joined(joints)))
    if pigtails:
        out.append((PIGTAIL_SPLICE, _joined(pigtails)))
    if shielded:
        out.append((SHIELD, _joined(shielded)))
    if splices or joints:
        out.append((SLEEVING, _joined([c.id for c in nodes(view)])))
    if wired:
        out.append((STRIPPING, HARNESS))
    out += [
        (IDENTIFICATION, HARNESS),
        (MATING, _joined(plugs) or HARNESS),
        (TEST, HARNESS),
    ]
    named = {p for p, _ in out} | set(known) | set(PROCESSES)
    named |= {CONNECTOR_TERMINATION, PIGTAIL_SPLICE}
    out += [(p, HARNESS) for p in references if p not in named]
    return out


__all__ = [
    "ALWAYS",
    "CONNECTOR_TERMINATION",
    "FILE",
    "HARNESS",
    "PIGTAIL_SPLICE",
    "PROCESSES",
    "Workmanship",
    "node_kind",
    "node_termination",
    "nodes",
    "processes",
    "reference",
    "spliced_leads",
    "unterminated",
    "wires_at",
    "wires_text",
    "workmanship",
]
