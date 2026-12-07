# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Your own device and your own harness, typed in one window (design of 5.4.0, part C; D-278).

A person types a name and, for each connector, its pins the way they think of them:

- a count: `12` makes the pins 1 to 12;
- a range: `A1-A8` (or `A1-8`, or `1-8`);
- a list: `1, 2, 3, GND` (commas, semicolons or new lines), where each item can also be a range.

A pin name follows the pin rule of the model (`devices.check_pin`). A name the rule does not
take, such as `+5V` or `VCC TEST`, becomes the signal of the pin, and the pin gets the next free
number; `parse_pins` says so in a note.

Every connector needs a part (`physical.py`). The connectors of a device made here get a project
part "Generic N-pin connector" (`GENERIC-N`, pending and unverified, as every part a person adds),
one for each pin count, made on first use. The connectors of a harness made here are loose ends
(`manual_harness.plan_add_loose_end`): they plug into nothing until a person plugs them in.

Nothing here changes the project format."""

import re
from collections.abc import Sequence
from dataclasses import dataclass

from . import devices
from .commands import Op, Put
from .edit import EditError, clone_with
from .manual_harness import plan_add_loose_end, plan_new_harness
from .model import Pin, Project, evolve
from .model.base import MAX_PIN_COUNT
from .wires import plan_add_wires

GENERIC_PREFIX = "GENERIC-"
_SPLIT = re.compile(r"[,;\n]+")
_RANGE = re.compile(r"^([A-Za-z_]*)(\d+)\s*-\s*([A-Za-z_]*)(\d+)$")


@dataclass(frozen=True)
class ConnectorSpec:
    """One row of the window: a connector name (empty: the next free one) and its pins as typed."""

    name: str
    pins: str


@dataclass(frozen=True)
class PinRow:
    id: str
    signal: str | None = None


def _valid_pin(text: str) -> bool:
    try:
        devices.check_pin(text)
    except EditError:
        return False
    return True


def _expand(item: str) -> list[str] | None:
    """`A1-A8` -> A1 ... A8; None when `item` is not a range."""
    m = _RANGE.match(item)
    if not m:
        return None
    prefix, start, other, end = m.group(1), int(m.group(2)), m.group(3), int(m.group(4))
    if other and other != prefix:
        return None  # `A1-B4` is a name with a dash, not a range
    if end < start:
        raise EditError(f"The range '{item}' runs backwards; write it from low to high.")
    if end - start + 1 > MAX_PIN_COUNT:
        raise EditError(f"The range '{item}' has more than {MAX_PIN_COUNT} pins.")
    return [f"{prefix}{n}" for n in range(start, end + 1)]


def parse_pins(text: str) -> tuple[list[PinRow], list[str]]:
    """The pins typed as a count, a range or a list (see the module), and the notes for the
    names that became signals. Raises `EditError` with the reason."""
    items = [t.strip() for t in _SPLIT.split(text or "") if t.strip()]
    if not items:
        raise EditError("Type the pins: a number (12), a range (A1-A8) or a list (1, 2, GND).")
    if len(items) == 1 and items[0].isdigit():
        count = int(items[0])
        if not 1 <= count <= MAX_PIN_COUNT:
            raise EditError(f"A connector has 1 to {MAX_PIN_COUNT} pins.")
        return [PinRow(str(n)) for n in range(1, count + 1)], []
    named: list[tuple[str | None, str | None]] = []  # (pin ID or None, signal)
    for item in items:
        expanded = _expand(item)
        if expanded is not None:
            named += [(p, None) for p in expanded]
        elif _valid_pin(item):
            named.append((item, None))
        else:
            named.append((None, item))  # `+5V`: a signal on the next free number
    taken = {p.casefold() for p, _ in named if p}
    rows: list[PinRow] = []
    notes: list[str] = []
    n = 0
    for pid, signal in named:
        if pid is None:
            n += 1
            while str(n) in taken:
                n += 1
            pid = str(n)
            taken.add(pid)
            notes.append(f"'{signal}' is not a pin name; it is the signal of pin {pid}.")
        rows.append(PinRow(pid, signal))
    seen: set[str] = set()
    for row in rows:
        if row.id.casefold() in seen:
            raise EditError(f"The pin '{row.id}' is listed twice.")
        seen.add(row.id.casefold())
    if len(rows) > MAX_PIN_COUNT:
        raise EditError(f"A connector has 1 to {MAX_PIN_COUNT} pins.")
    return rows, notes


def generic_part_id(pin_count: int) -> str:
    return f"{GENERIC_PREFIX}{pin_count}"


def is_generic_part(part_id: str | None) -> bool:
    return bool(part_id) and part_id.startswith(GENERIC_PREFIX)  # type: ignore[union-attr]


def ops_generic_part(project: Project, pin_count: int) -> tuple[list[Op], str]:
    """The project part "Generic N-pin connector" for this pin count, and the ops that add it when
    the project does not have it yet."""
    pid = generic_part_id(pin_count)
    part = project.parts.get(pid)
    if part is not None:
        if part.category != "connector" or part.pin_count != pin_count:
            raise EditError(f"The part {pid} exists but is not a {pin_count}-pin connector.")
        return [], pid
    ops = devices.ops_add_part(
        project,
        part_id=pid,
        pin_count=pin_count,
        description=f"Generic {pin_count}-pin connector",
    )
    return ops, pid


def _with_signals(ops: list[Op], rows: Sequence[PinRow]) -> list[Op]:
    """The Put of the new connector with the signals of `rows` on its pins."""
    signals = {r.id: r.signal for r in rows if r.signal}
    if not signals:
        return ops
    out: list[Op] = []
    for op in ops:
        if isinstance(op, Put) and op.collection == "connectors":
            c = op.obj
            pins = [Pin(id=p.id, signal=signals.get(p.id)) for p in c.pins]  # type: ignore[attr-defined]
            op = Put("connectors", evolve(c, pins=pins))
        out.append(op)
    return out


def _parsed(connectors: Sequence[ConnectorSpec]) -> tuple[list[list[PinRow]], list[str]]:
    all_rows: list[list[PinRow]] = []
    notes: list[str] = []
    names: set[str] = set()
    for spec in connectors:
        label = spec.name.strip()
        if label:
            if label.casefold() in names:
                raise EditError(f"Two connectors are called '{label}'; give each its own name.")
            names.add(label.casefold())
        try:
            rows, more = parse_pins(spec.pins)
        except EditError as exc:
            raise EditError(f"{label or 'A connector'}: {exc}") from None
        all_rows.append(rows)
        notes += [f"{label}: {n}" if label else n for n in more]
    return all_rows, notes


def plan_own_device(
    project: Project, name: str, connectors: Sequence[ConnectorSpec] = ()
) -> tuple[list[Op], str, list[str]]:
    """The ops for a device called `name` with these connectors (one undo step), its ID and the
    notes of `parse_pins`. Raises `EditError` with the reason."""
    title = (name or "").strip()
    if not title:
        raise EditError("A device needs a name.")
    all_rows, notes = _parsed(connectors)
    uid = devices.suggest_device_id(project, title) or None
    ops, uid = devices.ops_add_device(project, name=title, unit_id=uid)
    for spec, rows in zip(connectors, all_rows, strict=True):
        scratch = clone_with(project, ops)
        more, pid = ops_generic_part(scratch, len(rows))
        ops += more
        scratch = clone_with(project, ops)
        added, _cid = devices.ops_add_connector(
            scratch, uid, part_id=pid, name=spec.name.strip() or None, pin_ids=[r.id for r in rows]
        )
        ops += _with_signals(added, rows)
    return ops, uid, notes


def plan_own_harness(
    project: Project, name: str, connectors: Sequence[ConnectorSpec] = ()
) -> tuple[list[Op], str, list[str]]:
    """The ops for a harness called `name` with these connectors, which plug into nothing yet
    (loose ends), its ID and the notes of `parse_pins`. Raises `EditError` with the reason."""
    all_rows, notes = _parsed(connectors)
    ops, hid = plan_new_harness(project, name)
    for spec, rows in zip(connectors, all_rows, strict=True):
        added, _cid = plan_add_loose_end(
            clone_with(project, ops),
            hid,
            pin_ids=[r.id for r in rows],
            signals={r.id: r.signal for r in rows if r.signal},
            name=spec.name.strip() or None,
        )
        ops += added
    return ops, hid, notes


# ---- a wire list, typed or pasted (design of 5.4.0, part D2) ----------------------------------
WireEnds = tuple[str, str, str, str, str | None]
_END = re.compile(r"^(?P<c>[^.:]+)[.:](?P<p>.+)$")


def _cells(line: str) -> list[str]:
    """The cells of one line: columns of a spreadsheet (tab, `;` or `,`) or words."""
    for sep in ("\t", ";", ","):
        if sep in line:
            return [c.strip() for c in line.split(sep) if c.strip()]
    return line.split()


def _take_end(cells: list[str]) -> tuple[str, str] | None:
    """One end from the front of `cells`: `P1.3`, `P1:3`, or `P1` and `3` in two cells."""
    if not cells:
        return None
    m = _END.match(cells[0])
    if m:
        cells.pop(0)
        return m["c"].strip(), m["p"].strip()
    if len(cells) >= 2:
        return cells.pop(0), cells.pop(0)
    return None


def parse_wire_list(
    project: Project, harness_id: str, text: str
) -> tuple[list[WireEnds], list[str]]:
    """The wires of a typed or pasted list, one per line: `FROM TO [signal]`. An end is a
    connector and a pin (`P1.3`, `P1:3`, or two columns); a connector is found by its name or ID.
    Gives the ends (connector IDs) and one sentence for each line that cannot be a wire. Empty
    lines, lines starting with `#` and a first line of column titles are skipped."""
    h = project.harnesses.get(harness_id)
    if h is None:
        raise EditError(f"Harness '{harness_id}' does not exist.")
    by_name: dict[str, str] = {}
    for c in h.connectors:
        by_name.setdefault(c.name.casefold(), c.id)
        by_name[c.id.casefold()] = c.id
    pins = {c.id: {p.id for p in c.pins} for c in h.connectors}
    ends: list[WireEnds] = []
    problems: list[str] = []
    first = 0
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        first = first or n
        cells = _cells(line)
        a, b = _take_end(cells), _take_end(cells)
        if a is None or b is None:
            problems.append(f"Line {n}: give two ends, for example P1.3 P2.5.")
            continue
        found: list[tuple[str, str]] = []
        for conn, pin in (a, b):
            cid = by_name.get(conn.casefold())
            if cid is None:
                problems.append(f"Line {n}: {h.id} has no connector '{conn}'.")
                break
            if pin not in pins[cid]:
                problems.append(f"Line {n}: connector {conn} has no pin '{pin}'.")
                break
            found.append((cid, pin))
        else:
            if found[0] == found[1]:
                problems.append(f"Line {n}: a wire cannot start and end on the same pin.")
                continue
            ends.append((*found[0], *found[1], " ".join(cells) or None))
    if ends and problems and problems[0].startswith(f"Line {first}:"):
        problems.pop(0)  # a first line of column titles (From, To, Signal) is no wire
    return ends, problems


def plan_wire_list(project: Project, harness_id: str, text: str) -> tuple[list[Op], list[str]]:
    """Ops that add the wires of a typed or pasted list (`parse_wire_list`) as one step, and the
    sentences for the lines that are not wires. A list with problems makes no ops: fix it first."""
    ends, problems = parse_wire_list(project, harness_id, text)
    if problems or not ends:
        return [], problems
    return plan_add_wires(project, harness_id, ends), []
