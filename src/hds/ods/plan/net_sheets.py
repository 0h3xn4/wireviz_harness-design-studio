# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The nets of the harness and the rows of the sheets Test, Requirements and Workmanship."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from hds.adapter import HarnessView, WireView
from hds.drc import items_with_reqs
from hds.ods.odf import (
    Cell,
    number,
)
from hds.ods.plan.base import (
    BAND,
    CELL,
    CHECKS_BAND,
    CONTINUITY,
    DOT,
    ISOLATION,
    NO_TEST,
    NO_TEST_NO_PIN,
    NO_TEST_ONE,
    NOT_IN_LIST,
    OPEN_END,
    OTHER_NETS,
    PROCESSES_BAND,
    SPLICE,
    TEST_HEAD,
    TO_FILL,
    Body,
    Value,
    _cells,
    _end_text,
    _or_fill,
    _wire_key,
)
from hds.pin_rows import natural_key
from hds.reqs import KnownRequirements, RequirementsError, load_requirements
from hds.workmanship import (
    CONNECTOR_TERMINATION,
    PIGTAIL_SPLICE,
    node_kind,
    node_termination,
    nodes,
    processes,
    reference,
    wires_at,
    wires_text,
    workmanship,
)

Node = tuple[str, str | None]  # (connector, pin); (splice, None): all pins of a splice


def _pin_key(node: Node) -> tuple[object, ...]:
    return (natural_key(node[0]), natural_key(node[1] or ""))


@dataclass(frozen=True)
class Net:
    """The wires joined at connector pins and splices (a splice or a solder joint is one node):
    the pins of the connectors that are not splices (natural order), the splices, the wires (wire
    order) and whether an end is open."""

    pins: tuple[Node, ...]
    splices: tuple[str, ...]
    wires: tuple[WireView, ...]
    open_end: bool


def nets(view: HarnessView) -> list[Net]:
    """The nets of the harness, by their first pin (a net without a connector pin last)."""
    splices = {c.id for c in view.connectors() if c.is_splice}
    wires = sorted(view.wires(), key=_wire_key)

    def node(cid: str | None, pin: str | None) -> Node | None:
        if cid is None:
            return None
        return (cid, None) if cid in splices else (cid, pin)

    parent: dict[object, object] = {}

    def find(x: object) -> object:
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for w in wires:
        for end in (node(w.from_connector, w.from_pin), node(w.to_connector, w.to_pin)):
            if end is not None:
                parent[find(end)] = find(w.id)
        find(w.id)
    groups: dict[object, list[WireView]] = {}
    for w in wires:
        groups.setdefault(find(w.id), []).append(w)
    out = []
    for ws in groups.values():
        ends = [node(c, p) for w in ws for c, p in _ends_of(w)]
        known = {e for e in ends if e is not None}
        out.append(
            Net(
                tuple(sorted((e for e in known if e[1] is not None or e[0] not in splices),
                             key=_pin_key)),
                tuple(sorted((e[0] for e in known if e[0] in splices and e[1] is None),
                             key=natural_key)),
                tuple(ws),
                None in ends,
            )
        )  # fmt: skip
    return sorted(out, key=lambda n: (not n.pins, _pin_key(n.pins[0]) if n.pins else ()))


def _ends_of(w: WireView) -> tuple[tuple[str | None, str | None], tuple[str | None, str | None]]:
    return (w.from_connector, w.from_pin), (w.to_connector, w.to_pin)


def path(net: Net, to: Node, splices: set[str]) -> list[WireView]:
    """The wires from the first pin of `net` to `to`: a walk in breadth over the wires in wire
    order, the first way found."""
    start = net.pins[0]

    def node(cid: str | None, pin: str | None) -> Node | None:
        if cid is None:
            return None
        return (cid, None) if cid in splices else (cid, pin)

    came: dict[Node, tuple[Node, WireView] | None] = {start: None}
    todo = [start]
    while todo and to not in came:
        here = todo.pop(0)
        for w in net.wires:
            a, b = node(w.from_connector, w.from_pin), node(w.to_connector, w.to_pin)
            for x, y in ((a, b), (b, a)):
                if x == here and y is not None and y not in came:
                    came[y] = (here, w)
                    todo.append(y)
    out: list[WireView] = []
    at: Node = to
    while (step := came.get(at)) is not None:
        at, w = step
        out.append(w)
    return out[::-1]


def continuity_body(view: HarnessView) -> Body:
    """The tests of each net between the pins of its connectors (not on a splice, which is in
    the insulation): from its first pin to each other pin, through the wires on the way; a net
    with one pin or none has a row that says why it has no test. Then, with two nets or more,
    an isolation test of each net that has a pin against every other net."""
    splices = {c.id for c in view.connectors() if c.is_splice}
    found = nets(view)
    rows: list[tuple[Value, ...]] = []

    def signal(*pins: Node) -> str:
        return next((s for c, p in pins if (s := view.signal_of(c, p))), "")

    def at(n: Node) -> str:
        return f"{n[0]}.{n[1]}"

    for k, net in enumerate(found, 1):
        name = f"N{k}"
        if len(net.pins) >= 2:
            first = net.pins[0]
            for other in net.pins[1:]:
                wires = ", ".join(w.id for w in path(net, other, splices))
                rows.append((name, wires, at(first), at(other), signal(first, other), CONTINUITY))
            for w in net.wires:  # an open end of the net: named, not tested
                end_a, end_b = _ends_of(w)
                for (cid, pin), (far_cid, _) in ((end_a, end_b), (end_b, end_a)):
                    if far_cid is None and cid is not None:
                        here = _end_text(cid, pin)
                        rows.append((name, w.id, here, OPEN_END, signal((cid, pin)), NO_TEST))
            continue
        wires = ", ".join(w.id for w in net.wires)
        far = OPEN_END if net.open_end else ", ".join(f"{s} ({SPLICE})" for s in net.splices)
        if net.pins:
            why = NO_TEST if net.open_end else NO_TEST_ONE
            rows.append((name, wires, at(net.pins[0]), far, signal(net.pins[0]), why))
        else:
            w = net.wires[0]
            from_text = _end_text(w.from_connector, w.from_pin)
            to_text = _end_text(w.to_connector, w.to_pin)
            rows.append((name, wires, from_text, to_text, "", NO_TEST_NO_PIN))
    with_pins = [(k, net) for k, net in enumerate(found, 1) if net.pins]
    if len(found) >= 2:
        for k, net in with_pins:
            first = net.pins[0]
            rows.append((f"N{k}", "", at(first), OTHER_NETS, signal(*net.pins), ISOLATION))
    return [(*_cells((n, *row)), Cell("", CELL), Cell("", CELL)) for n, row in enumerate(rows, 1)]


Carried = dict[tuple[str, ...], tuple[str, str]]  # the Result and Checked by of a test row


def tool_texts(row: Sequence[Cell | None]) -> tuple[str, ...]:
    """The tool cells (*Test* to *Expected*) of a row of `continuity_body` as text, as a reader
    of the `.ods` file sees them."""
    out = []
    for c in row[: len(TEST_HEAD) - 2]:
        v = c.value if c is not None else ""
        out.append(number(v) if isinstance(v, int | float) and not isinstance(v, bool) else str(v))
    return tuple(out)


def with_results(body: Body, carried: Carried | None) -> Body:
    """The rows of `continuity_body` with the *Result* and *Checked by* that a plan carries over
    from the plan it replaces (HF7-04), matched by the tool cells of each row."""
    if not carried:
        return body
    out: Body = []
    for row in body:
        got = carried.get(tool_texts(row))
        if got is None:
            out.append(row)
            continue
        result, checked = got
        out.append((*row[:-2], Cell(result, CELL), Cell(checked, CELL)))
    return out


# ---- Requirements -------------------------------------------------------------------------------


def known_requirements(view: HarnessView) -> KnownRequirements | None:
    """The known requirement IDs of the config folder (`config/requirements.csv`); None when there
    is none or it cannot be read (the rule req-unknown then says why on *Review*)."""
    try:
        return load_requirements(view.config.directory)
    except RequirementsError:
        return None


def requirements_body(view: HarnessView) -> Body:
    """One row per requirement ID of each item that names one (sidecar `reqs`), in the order of
    the sidecar: the harness file, the ID, its title in the known list (`not in
    config/requirements.csv` when the list does not have it; empty without a list) and the item
    (`harness`, `connector J1`, `wire W1:1`)."""
    known = known_requirements(view)
    harness = view.path.name if view.path is not None else view.name
    rows: Body = []
    for kind, target, reqs in items_with_reqs(view.meta):
        item = kind if kind == "harness" else f"{kind} {target}"
        for rid in reqs:
            title = "" if known is None else known.title(rid) if rid in known else NOT_IN_LIST
            rows.append(tuple(Cell(v, CELL) for v in (harness, rid, title, item)))
    return rows


# ---- Workmanship ------------------------------------------------------------------------------


def workmanship_body(view: HarnessView) -> Body:
    """The sheet *Workmanship* (empty without a reviewed `config/workmanship.json` that gives
    references: then the sheet is not there). A band, then one row per process of the harness
    (`hds.workmanship.processes`): its item, the process and its reference (`to fill in` when
    the file gives none; always for `connector termination`). Then a block per splice and joint
    (natural order): its band (name, kind, termination, count of wires and the limit of the
    team, `wires_text`) and its row (the reference of `splice` or `joint` and the location,
    always `to fill in`: WireViz holds none). Then the review list once (it is the same for
    each): a band that names the splices and joints, and a row per item of `splice_checks`
    with them all as its item and Done empty."""
    wk = workmanship(view.config)
    if wk is None:
        return []
    refs = wk.references
    rows: Body = [(Cell(PROCESSES_BAND, BAND),)]
    for process, item in processes(view, refs):
        ref = TO_FILL if process == CONNECTOR_TERMINATION else _or_fill(reference(refs, process))
        where = TO_FILL if process == PIGTAIL_SPLICE else ""  # WireViz holds no splice place
        rows.append(_cells((item, process, ref, where, "")))
    wires = view.wires()
    found = nodes(view)
    for c in found:
        kind = node_kind(c)
        head = DOT.join((
            c.id, kind, f"termination: {node_termination(c) or TO_FILL}",
            wires_text(len(wires_at(wires, c.id)), wk.max_wires),
        ))  # fmt: skip
        rows.append((Cell(head, BAND),))
        rows.append(_cells((c.id, kind, _or_fill(refs.get(kind)), TO_FILL, "")))
    if found and wk.splice_checks:
        named = ", ".join(c.id for c in found)
        rows.append((Cell(CHECKS_BAND.format(names=named), BAND),))
        rows += [_cells((named, check, "", "", "")) for check in wk.splice_checks]
    return rows
