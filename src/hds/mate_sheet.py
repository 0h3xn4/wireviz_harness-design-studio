# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The bench sheets of a folder of harnesses (roadmap R52): *Mate* and *Chain test*.

Both are read-only views made from the connection list (`hds.connection_list`) and the nets
of the folder (`ProjectNets`). Nothing is stored and no harness file or sidecar is written.

- **Mate** (safe-to-mate): before a harness connector is mated to a unit for the first time,
  AIT measures at the harness connector and writes down what they found. One row for each pin of
  a box connector that a wire reaches (each row of the connection list), grouped by device, box
  connector, harness and harness connector, so that each block is one mating:

  - `Device`, `Box connector`, `Harness`, `Kind` (the harness kind, the unit it is for, HF5-09),
    `Connector`, `Pin`, `Signal`, `Wire`, `Far end` (as in the connection list);
  - `Pin data`: the sidecar `direction`, `level`, `current_a` and `function` of the pin, as a
    hint for the person who writes the expected value;
  - `Also on this box connector`: the other harness connectors of the same kind (or without a
    kind) that reach a pin of the same box connector (`(same pin)` when they reach this pin), so
    that a second harness is not missed; a Flatsat harness is not named on the FM rows;
  - `Expected` reads `to fill in`: the tool never writes an expected value (rule 5);
  - `Measured`, `Checked by`, `Mated on`: empty cells for the person (no journal is kept).

  - **unwired pins** (HF4-20, roadmap R144): under the wired rows of a mating, one row for each
    pin of the box connector that no wire of that harness connector reaches, `not wired` in
    `Wire`, so that a stray voltage on an unused pin is measured before mating too. The pin list
    of a box connector comes from the library device (`box_pin_lists`: the `library` device of
    the block of that name, else the device of that name). When it is not known (no library,
    no such device or connector, a device file that cannot be read, no `mates_connector`, only
    the placeholder pin of a port made on a block, or a wired pin that the list does not have)
    the mating gets one row `pins not known` instead, which says that only the wired pins are
    listed and why. The tool never guesses the pins of a box connector.

  `mate_rows(..., device=...)` gives the rows of one unit only (`wires --project DIR --mate
  DEVICE`), and `model=...` only the harnesses of that kind and those without a kind (`--model`).
  The rows are grouped by kind within each box connector.

- **Chain test**: a chain net is a net that runs through at least one matched inline pair
  (`hds.inline`, sidecar `mates_harness`), so it spans two or more harnesses. Its ends are the
  pins of the chain that are not one half of a matched pair (box pins, open harness connectors).
  The sheet has the columns of the *Test* sheet of the harness plan (`hds.ods.TEST_HEAD`), so a
  filled-in sheet is read the same way: a continuity test from the first end of each chain net
  to each other end, with the wires on the way (`W010.yml W1:1, W011.yml W2:1`); a wire with an
  open end says why it has no test, named from the first end of its chain net; then an isolation
  test of each chain net against the other chain nets that end on the same connectors. Chain
  nets are named `C1`, `C2`, ... in the order of their first end. `Result` and `Checked by`
  stay empty."""

from __future__ import annotations

import csv
import io
import shutil
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path

from hds.adapter import ConnectorView, HarnessView
from hds.connection_list import (
    BoxPinRow,
    ConnectionList,
    ProjectError,
    ProjectNets,
    pin_signal,
    same_unit,
)
from hds.meta import PinMeta
from hds.odf_read import OdsError, ods_rows, ods_sheet_names
from hds.ods import (
    CONTINUITY,
    ISOLATION,
    NO_TEST,
    NO_TEST_ONE,
    OPEN_END,
    TEST_HEAD,
    TEST_WIDTHS,
    TO_FILL,
    Sheet,
    table_sheet,
)
from hds.pin_rows import natural_key
from hds.verify_icd import Pin, normal_names

MATE = "Mate"
CHAIN_TEST = "Chain test"
MATE_COLUMNS = (
    "Device",
    "Box connector",
    "Harness",
    "Kind",
    "Connector",
    "Pin",
    "Signal",
    "Pin data",
    "Wire",
    "Far end",
    "Also on this box connector",
    "Expected",
    "Measured",
    "Checked by",
    "Mated on",
)
MATE_WIDTHS: tuple[float, ...] = (30.0, 22.0, 26.0, 16.0, 20.0, 12.0, 28.0, 44.0, 22.0, 60.0)
MATE_WIDTHS += (40.0, 30.0, 30.0, 26.0, 24.0)  # mm, in the .ods
CHAIN_COLUMNS = TEST_HEAD
CHAIN_WIDTHS: tuple[float, ...] = tuple(float(w) for w in TEST_WIDTHS)
SAME_PIN = "same pin"
NOT_WIRED = "not wired"  # the Wire cell of a pin of the box connector that no wire reaches
PINS_NOT_KNOWN = "pins not known"  # the Wire cell of the one row of a mating without a pin list
NO_WIRE_BEYOND = "no wire beyond the inline pair"
OTHER_CHAIN_NETS = "chain nets"  # "chain nets C2, C3" in the To cell of an isolation test


@dataclass(frozen=True)
class MateRow:
    """One pin of a box connector that a harness connector reaches, to check before mating."""

    device: str
    box_connector: str  # "" when the sidecar gives no mates_connector
    harness: str
    connector: str
    pin: str
    signal: str
    pin_data: str
    wires: tuple[str, ...]
    far_ends: tuple[str, ...]
    also: tuple[str, ...]  # "W102.yml P1", "W102.yml P1 (same pin)"
    kind: str | None = None  # the harness kind (None: no kind)
    # "" a wired pin; NOT_WIRED a pin of the box connector that no wire reaches; PINS_NOT_KNOWN
    # the one row of a mating whose box connector has no known pin list (`far_ends` says why)
    state: str = ""

    @property
    def wired(self) -> bool:
        return not self.state

    def cells(self) -> tuple[str, ...]:
        return (
            self.device,
            self.box_connector or TO_FILL,
            self.harness,
            self.kind or "",
            self.connector,
            self.pin,
            self.signal,
            self.pin_data,
            ", ".join(self.wires) if self.wired else self.state,
            ", ".join(self.far_ends),
            ", ".join(self.also),
            "" if self.state == PINS_NOT_KNOWN else TO_FILL,
            "",
            "",
            "",
        )


@dataclass(frozen=True)
class BoxPins:
    """The pins of one box connector as its library device gives them, with the pin labels and
    the sidecar pin data of the device (a hint for the pins that the harness leaves out).
    `placeholder`: only the one pin `1` of a port made on a block (`hds.library.PORT_PINS`),
    with no type and no part number, so the real pins are not known yet. A device file that
    cannot be read is kept under (device, "") with `problem`, the reason."""

    pins: tuple[str, ...]
    signals: Mapping[str, str] = field(default_factory=dict)
    pin_meta: Mapping[str, PinMeta] = field(default_factory=dict)
    placeholder: bool = False
    problem: str = ""  # under (device, ""): why the device file cannot be read


@dataclass(frozen=True)
class ChainRow:
    """One row of the chain test: the cells Net to Expected of the *Test* sheet."""

    net: str
    wires: str
    start: str
    end: str
    signal: str
    expected: str

    @property
    def is_test(self) -> bool:
        return self.expected in (CONTINUITY, ISOLATION)


# ---- Mate ---------------------------------------------------------------------------------------
def _number(v: float) -> str:
    return f"{v:g}"


def pin_data(c: ConnectorView | None, pin: str) -> str:
    """The sidecar data of a pin that hints at what to expect on it: `direction out; level 28V;
    current 3 A; function main power`. Empty when the sidecar gives none of them."""
    if c is None:
        return ""
    return _meta_text(c.pin(pin))


def _meta_text(m: PinMeta) -> str:
    parts = []
    if m.direction:
        parts.append(f"direction {m.direction}")
    if m.level:
        parts.append(f"level {m.level}")
    if m.current_a is not None:
        parts.append(f"current {_number(m.current_a)} A")
    if m.function:
        parts.append(f"function {m.function}")
    return "; ".join(parts)


def box_pin_lists(
    folder: str | Path, blocks: Sequence[tuple[str, str]] | None = None
) -> dict[tuple[str, str], BoxPins]:
    """The pin lists of the box connectors that the library of the project folder knows, by
    (device, connector) as a sidecar names them (`mates_device`, `mates_connector`): for each
    block of `system.blocks.yaml` the connectors of its `library` device (else the device of
    its name), then each device of the library under its own name. The library is the folder
    of `config/library.json`. Empty when there is no library or it cannot be read; a block
    diagram that cannot be read is left out (the device names still count). `blocks`: the
    (name, Library device) of each block of the diagram in the window, in place of the file
    (it may not be written yet, CHKI-05)."""
    from hds.blocks import BlocksError, blocks_path, load_blocks
    from hds.config import ConfigError, library_folder
    from hds.library import PORT_PINS, Device, LibraryError, devices, load_library

    config = Path(folder) / "config"
    try:
        where = library_folder(config) if config.is_dir() else None
        if where is None or not where.is_dir():
            return {}
        lib = load_library(where)
        known = {d.name: d for d in devices(lib)}
    except (ConfigError, LibraryError, OSError):
        return {}
    problems = {path.stem: why for path, why in lib.problems}
    names: dict[str, Device | str] = {}
    if blocks is None:
        path = blocks_path(folder)
        diagram = None
        if path.is_file():
            try:
                diagram = load_blocks(path)
            except (BlocksError, OSError):
                diagram = None
        blocks = [(b.name, b.library or "") for b in diagram.blocks] if diagram is not None else []
    for name, library in blocks:
        for n in dict.fromkeys(x for x in (library, name) if x):
            if n in known or n in problems:
                names[name] = known.get(n) or problems[n]
                break
    for name, device in known.items():
        names.setdefault(name, device)
    for name, why in problems.items():
        names.setdefault(name, why)
    out: dict[tuple[str, str], BoxPins] = {}
    for name, d in names.items():
        if isinstance(d, str):
            out[(name, "")] = BoxPins((), problem=d)
            continue
        for e in d.entries:
            given = any(e.attrs.get(k) for k in ("type", "subtype", "pn", "mpn"))
            out[(name, e.connector)] = BoxPins(
                e.pins,
                dict(e.signals),
                dict(e.pin_meta),
                placeholder=e.pins == PORT_PINS and not given,
            )
    return out


ONLY_WIRED = "only the wired pins are listed"  # the head of the Far end of a `pins not known` row


def pins_not_known(
    box_connector: str,
    device: str,
    box: BoxPins | None,
    wired: Collection[str],
    known: bool,
    problem: str = "",
    wires: str = "this harness connector wires",
) -> str:
    """Why the pins of a box connector are not known ("" when they are): no `mates_connector`,
    a library device file that cannot be read (`problem`), no library at all (`known` False), no
    such device or connector, only the placeholder pin of a port made on a block, or a pin of
    `wired` that the list does not have (`wires` says who wires it). The *Mate* sheet (R144) and
    the free pins (`hds.free_pins`, R154) say it; neither guesses the pins (rule 5)."""
    if not box_connector:
        return "the sidecar gives no mates_connector"
    if box is None and problem:
        return f"the library device {device} cannot be read: {problem}"
    if box is None and not known:
        return (
            "the project has no connector library (config/library.json) that gives the pins of "
            "the box connector"
        )
    if box is None:
        return f"no library device {device} with the connector {box_connector} gives its pins"
    if box.placeholder:
        return (
            f"{box_connector} of the library device {device} has only the placeholder pin 1 of a "
            "port made on a block"
        )
    extra = sorted(set(wired) - set(box.pins), key=natural_key)
    if extra:
        return (
            f"{box_connector} of the library device {device} has no pin {', '.join(extra)}, "
            f"which {wires}"
        )
    return ""


def _not_known(
    box_connector: str,
    device: str,
    box: BoxPins | None,
    wired: set[str],
    known: bool,
    problem: str = "",
) -> str:
    """Why the pins of a box connector without a wire cannot be listed ("" when they can)."""
    why = pins_not_known(box_connector, device, box, wired, known, problem)
    return f"{ONLY_WIRED}: {why}" if why else ""


def mate_rows(
    result: ConnectionList,
    project: ProjectNets,
    device: str | None = None,
    model: str | None = None,
    pins: Mapping[tuple[str, str], BoxPins] | None = None,
) -> list[MateRow]:
    """The rows of the sheet *Mate*: each row of the connection list, sorted by device, box
    connector, kind, harness (in the order of the folder), harness connector and pin. `device`:
    only the box connectors of this device; `model`: only the harnesses of this kind and those
    without a kind (HF5-09). `pins`: the pin lists of the box connectors (`box_pin_lists`); each
    mating then gets a `not wired` row under its wired rows for each pin of the box connector
    that no wire reaches, or one `pins not known` row (HF4-20, R144). None: the wired rows
    only."""
    rows = [
        r
        for r in result.rows
        if (device is None or r.device == device) and (model is None or same_unit(r.kind, model))
    ]
    on_box: dict[tuple[str, str], dict[str, tuple[str | None, set[str]]]] = {}
    for r in result.rows:
        if r.box_connector:
            place = on_box.setdefault((r.device, r.box_connector), {})
            place.setdefault(r.claimant, (r.kind, set()))[1].add(r.pin)
    order = {name: n for n, name in enumerate(result.harnesses)}
    out = []

    def also_of(
        r_device: str, box: str, claimant: str, kind: str | None, pin: str | None
    ) -> tuple[str, ...]:
        others = on_box.get((r_device, box), {}) if box else {}
        return tuple(
            who + (f" ({SAME_PIN})" if pin in wired else "")
            for who, (other_kind, wired) in others.items()
            if who != claimant and same_unit(other_kind, kind)
        )

    for r in rows:
        also = also_of(r.device, r.box_connector, r.claimant, r.kind, r.pin)
        out.append(
            MateRow(
                device=r.device,
                box_connector=r.box_connector,
                harness=r.harness,
                connector=r.connector,
                pin=r.pin,
                signal=r.signal,
                pin_data=pin_data(project.connector(r.harness, r.connector), r.pin),
                wires=r.wires,
                far_ends=r.far_ends,
                also=also,
                kind=r.kind,
            )
        )
    if pins is not None:
        out += _unwired_rows(rows, project, pins, also_of)
    states = {"": 0, NOT_WIRED: 1, PINS_NOT_KNOWN: 2}
    out.sort(
        key=lambda m: (
            natural_key(m.device),
            natural_key(m.box_connector),
            natural_key(m.kind or ""),
            order.get(m.harness, len(order)),
            natural_key(m.connector),
            states[m.state],
            natural_key(m.pin),
        )
    )
    return out


def _unwired_rows(
    rows: Sequence[BoxPinRow],
    project: ProjectNets,
    pins: Mapping[tuple[str, str], BoxPins],
    also_of: Callable[[str, str, str, str | None, str | None], tuple[str, ...]],
) -> list[MateRow]:
    """The `not wired` rows of each mating of `rows` (or its one `pins not known` row)."""
    matings: dict[tuple[str, str, str, str], tuple[BoxPinRow, set[str]]] = {}
    for r in rows:
        key = (r.device, r.box_connector, r.harness, r.connector)
        matings.setdefault(key, (r, set()))[1].add(r.pin)
    out: list[MateRow] = []
    for (dev, box_name, harness, connector), (first, wired) in matings.items():
        box = pins.get((dev, box_name)) if box_name else None
        unread = pins.get((dev, ""))
        problem = unread.problem if unread is not None else ""
        why = _not_known(box_name, dev, box, wired, bool(pins), problem)
        blank = MateRow(dev, box_name, harness, connector, "", "", "", (), (), (), first.kind)
        if why or box is None:
            also = also_of(dev, box_name, first.claimant, first.kind, None)
            out.append(replace(blank, far_ends=(why,), also=also, state=PINS_NOT_KNOWN))
            continue
        c = project.connector(harness, connector)
        for pin in box.pins:
            if pin in wired:
                continue
            meta = box.pin_meta.get(pin, PinMeta())
            signal = (pin_signal(c, pin, []) if c is not None else "") or box.signals.get(pin, "")
            out.append(
                replace(
                    blank,
                    pin=pin,
                    signal=signal or meta.function or "",
                    pin_data=pin_data(c, pin) or _meta_text(meta),
                    also=also_of(dev, box_name, first.claimant, first.kind, pin),
                    state=NOT_WIRED,
                )
            )
    return out


def mate_devices(result: ConnectionList) -> tuple[str, ...]:
    """The devices that the sheet *Mate* can be written for, in natural order."""
    return tuple(sorted({r.device for r in result.rows}, key=natural_key))


def unknown_mates(
    folder: str | Path,
    views: Sequence[tuple[str, HarnessView]],
    blocks: Collection[str] | None = None,
) -> list[str]:
    """One line for each harness connector of the folder whose `mates_device` is no block of the
    block diagram (`blocks`; default: the blocks of `system.blocks.yaml` of the folder): its pins
    are on no *Mate* sheet, so the mating would have no safe-to-mate record (HF4-20). Empty when
    the folder has no block diagram that can be read: then the names cannot be checked."""
    if blocks is None:
        from hds.blocks import BlocksError, blocks_path, load_blocks

        path = blocks_path(folder)
        if not path.is_file():
            return []
        try:
            blocks = {b.name for b in load_blocks(path).blocks}
        except (BlocksError, OSError):
            return []
    out = []
    for harness, view in views:
        names = normal_names(view)
        for c in view.connectors():
            device = c.meta.mates_device
            if device is not None and device not in blocks:
                out.append(
                    f"not on a Mate sheet: {harness} {names.get(c.id, c.id)} mates {device}, "
                    "which is no block of the block diagram; correct mates_device."
                )
    return out


def mate_summary(rows: Sequence[MateRow]) -> str:
    """`Mate: 18 wired pins, 7 not wired, at 6 matings of a harness connector to a box
    connector; Expected is to fill in.`, and a second sentence for the matings whose pins
    without a wire are not listed (R144)."""
    boxes = {(m.device, m.box_connector, m.harness, m.connector) for m in rows}
    n = sum(1 for m in rows if m.wired)
    loose = sum(1 for m in rows if m.state == NOT_WIRED)
    unknown = sum(1 for m in rows if m.state == PINS_NOT_KNOWN)
    k = len(boxes)
    text = (
        f"Mate: {n} wired pin{'' if n == 1 else 's'}, {loose} not wired, at {k} mating"
        f"{'' if k == 1 else 's'} of a harness connector to a box connector; Expected is "
        f"{TO_FILL}."
    )
    if unknown:
        text += (
            f" The pins without a wire of {unknown} mating{'' if unknown == 1 else 's'} are not "
            f"listed: the pin list of the box connector is not known ({PINS_NOT_KNOWN})."
        )
    return text


def mate_sheet(rows: Sequence[MateRow], title: str) -> Sheet:
    return table_sheet(title, MATE, MATE_COLUMNS, [m.cells() for m in rows], MATE_WIDTHS)


def mate_text(rows: Sequence[MateRow], delimiter: str = "\t") -> str:
    """The sheet *Mate* as TSV (or CSV with `delimiter=","`)."""
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=delimiter, lineterminator="\n")
    w.writerow(MATE_COLUMNS)
    for m in rows:
        w.writerow(m.cells())
    return buf.getvalue()


# ---- Chain test ---------------------------------------------------------------------------------
_Node = tuple[str, tuple[str, str | None]]  # (harness, (connector, pin or None for a splice))


@dataclass
class _Chain:
    nodes: list[_Node]
    ends: list[tuple[str, Pin]]  # (harness, pin): the pins that are no half of a matched pair
    dead: list[tuple[str, Pin]]  # inline pins without a wire beyond the pair
    open_ends: list[tuple[str, str, Pin]]  # (harness, wire, its pin): a wire with an open end
    harnesses: set[str]


def _graph(
    project: ProjectNets,
) -> tuple[dict[_Node, list[tuple[_Node, str | None]]], set[tuple[str, Pin]], set[tuple[str, Pin]]]:
    """The nodes and edges of the folder: each wire (named `W101.yml W1:1`) and each pin of a
    matched inline connector joined to the same pin of its partner (an edge without a wire).
    Also the pins joined over a pair and the inline pins with no wire beyond the pair."""
    edges: dict[_Node, list[tuple[_Node, str | None]]] = {}
    joined: set[tuple[str, Pin]] = set()
    dead: set[tuple[str, Pin]] = set()

    def add(a: _Node, b: _Node, wire: str | None) -> None:
        edges.setdefault(a, []).append((b, wire))
        edges.setdefault(b, []).append((a, wire))

    for h in project.harnesses:
        for net in project.nets(h):
            for p in net.pins:
                edges.setdefault((h, p), [])
            for k in net.links:
                if k.a is not None and k.b is not None:
                    add((h, k.a), (h, k.b), f"{h} {k.source}")
                for e in (k.a, k.b):
                    if e is not None:
                        edges.setdefault((h, e), [])
            for p in net.pins:
                partner = project.partner(h, p[0])
                if partner is None:
                    continue
                there = (partner[1], p[1])
                if project.net_of(partner[0], there) is None:
                    dead.add((h, p))
                    continue
                joined.add((h, p))
                if (h, p) < (partner[0], there):
                    add((h, p), (partner[0], there), None)
    return edges, joined, dead


def _chains(
    project: ProjectNets,
) -> tuple[list[_Chain], dict[_Node, list[tuple[_Node, str | None]]]]:
    edges, joined, dead = _graph(project)
    seen: set[_Node] = set()
    order = {h: n for n, h in enumerate(project.harnesses)}
    found: list[_Chain] = []
    for start in edges:
        if start in seen:
            continue
        nodes, todo = [start], [start]
        seen.add(start)
        while todo:
            here = todo.pop()
            for there, _ in edges[here]:
                if there not in seen:
                    seen.add(there)
                    nodes.append(there)
                    todo.append(there)
        harnesses = {h for h, _ in nodes}
        if len(harnesses) < 2:
            continue
        pins = [(h, (e[0], e[1])) for h, e in nodes if e[1] is not None]
        ends = [x for x in pins if x not in joined and x not in dead]
        dead_here = [x for x in pins if x in dead]
        nodeset = set(nodes)
        open_ends: list[tuple[str, str, Pin]] = []
        for h in sorted(harnesses, key=order.__getitem__):
            for net in project.nets(h):
                if (h, net.pins[0]) not in nodeset:
                    continue
                for k in net.links:
                    e = k.a if k.b is None else k.b if k.a is None else None
                    if e is not None and e[1] is not None:
                        open_ends.append((h, f"{h} {k.source}", (e[0], e[1])))

        def key(x: tuple[str, Pin]) -> tuple[object, ...]:
            c = project.connector(x[0], x[1][0])
            box = c is not None and c.meta.mates_device is not None
            return (not box, order[x[0]], natural_key(x[1][0]), natural_key(x[1][1]))

        ends.sort(key=key)
        dead_here.sort(key=key)
        found.append(_Chain(nodes, ends, dead_here, open_ends, harnesses))

    def chain_key(ch: _Chain) -> tuple[object, ...]:
        first = (ch.ends or ch.dead)[0] if (ch.ends or ch.dead) else ("", ("", ""))
        return (order.get(first[0], 0), natural_key(first[1][0]), natural_key(first[1][1]))

    found.sort(key=chain_key)
    return found, edges


def _path(edges: dict[_Node, list[tuple[_Node, str | None]]], start: _Node, to: _Node) -> list[str]:
    """The wires from `start` to `to`: a walk in breadth, the first way found."""
    came: dict[_Node, tuple[_Node, str | None] | None] = {start: None}
    todo = [start]
    while todo and to not in came:
        here = todo.pop(0)
        for there, wire in edges[here]:
            if there not in came:
                came[there] = (here, wire)
                todo.append(there)
    out: list[str] = []
    at = to
    while (step := came.get(at)) is not None:
        at, wire = step
        if wire is not None:
            out.append(wire)
    return out[::-1]


def _end_text(project: ProjectNets, harness: str, pin: Pin) -> str:
    c = project.connector(harness, pin[0])
    text = f"{harness} {pin[0]}.{pin[1]}"
    if c is not None and c.meta.mates_device is not None:
        box = c.meta.mates_device
        if c.meta.mates_connector is not None:
            box += f" {c.meta.mates_connector}"
        text += f" ({box})"
    return text


def chain_rows(project: ProjectNets) -> list[ChainRow]:
    """The rows of the sheet *Chain test* (see the module): continuity tests and open ends of
    each chain net, then its isolation test against the other chain nets of its connectors."""
    chains, edges = _chains(project)
    rows: list[ChainRow] = []

    def signal(ch: _Chain) -> str:
        for h, p in [*ch.ends, *ch.dead]:
            c = project.connector(h, p[0])
            if c is None:
                continue
            net = project.net_of(h, p)
            labels = [s for k in (net.links if net else []) for s in k.signals]
            if s := pin_signal(c, p[1], labels):
                return s
        return ""

    names = [f"C{n}" for n in range(1, len(chains) + 1)]
    for name, ch in zip(names, chains, strict=True):
        sig = signal(ch)
        if len(ch.ends) >= 2:
            first = ch.ends[0]
            for other in ch.ends[1:]:
                wires = ", ".join(_path(edges, (first[0], first[1]), (other[0], other[1])))
                rows.append(
                    ChainRow(
                        name,
                        wires,
                        _end_text(project, *first),
                        _end_text(project, *other),
                        sig,
                        CONTINUITY,
                    )
                )
        elif ch.ends and not ch.open_ends and not ch.dead:
            every = dict.fromkeys(w for n in ch.nodes for _, w in edges[n] if w is not None)
            start = _end_text(project, *ch.ends[0])
            rows.append(ChainRow(name, ", ".join(every), start, "", sig, NO_TEST_ONE))
        for h, wire, pin in ch.open_ends:  # named from the first end, which can be probed
            start, way = _end_text(project, h, pin), [wire]
            if ch.ends:
                start = _end_text(project, *ch.ends[0])
                way = [*_path(edges, (ch.ends[0][0], ch.ends[0][1]), (h, pin)), wire]
            way = list(dict.fromkeys(way))
            rows.append(ChainRow(name, ", ".join(way), start, OPEN_END, sig, NO_TEST))
        for h, pin in ch.dead:
            rows.append(
                ChainRow(name, "", _end_text(project, h, pin), NO_WIRE_BEYOND, sig, NO_TEST)
            )
    # isolation: each chain net against the other chain nets that end on one of its connectors
    connectors = [{(h, p[0]) for h, p in ch.ends} for ch in chains]
    for n, (name, ch) in enumerate(zip(names, chains, strict=True)):
        if not ch.ends:
            continue
        others = [
            names[m]
            for m in range(len(chains))
            if m != n and chains[m].ends and connectors[m] & connectors[n]
        ]
        if others:
            rows.append(
                ChainRow(
                    name,
                    "",
                    _end_text(project, *ch.ends[0]),
                    f"{OTHER_CHAIN_NETS} {', '.join(others)}",
                    signal(ch),
                    ISOLATION,
                )
            )
    return rows


def chain_summary(rows: Sequence[ChainRow]) -> str:
    nets = len({r.net for r in rows})
    if not nets:
        return "Chain test: no net runs through a matched inline pair (sidecar mates_harness)."
    cont = sum(1 for r in rows if r.expected == CONTINUITY)
    iso = sum(1 for r in rows if r.expected == ISOLATION)
    return (
        f"Chain test: {nets} net{'' if nets == 1 else 's'} through matched inline pairs; "
        f"{cont} continuity and {iso} isolation test{'' if iso == 1 else 's'}."
    )


def chain_sheet(rows: Sequence[ChainRow], title: str) -> Sheet:
    body = [
        (str(n), r.net, r.wires, r.start, r.end, r.signal, r.expected, "", "")
        for n, r in enumerate(rows, 1)
    ]
    return table_sheet(title, CHAIN_TEST, CHAIN_COLUMNS, body, CHAIN_WIDTHS)


# ---- a filled-in bench sheet is never replaced without a word (HF4-01) -------------------------
MATE_PERSON = ("Measured", "Checked by", "Mated on")  # the cells the person writes
CHAIN_PERSON = ("Result", "Checked by")


class BenchRecordsError(ProjectError):
    """The file to write holds written bench cells (*Mate* or *Chain test*) and no `force` was
    given. `count` is the number of rows with written cells; `copy` the name that `force` keeps
    the old file under."""

    def __init__(self, path: Path, count: int) -> None:
        from hds.ods import copy_name

        self.path = path
        self.count = count
        self.copy = copy_name(path)
        super().__init__(
            f"{path.name} holds {count} filled-in bench row{'' if count == 1 else 's'} "
            f"(Mate or Chain test); nothing written."
        )


def _filled(rows: Sequence[list[str]], person: Sequence[str], expected: bool) -> int:
    """The rows under the column headings (found by name, so an inserted column is skipped) with
    text in a cell of `person`, or with `expected` an *Expected* other than `to fill in`."""
    heads = [{c.strip() for c in cells} for cells in rows]
    want = {*person, "Expected"} if expected else set(person)
    start = next((k for k, h in enumerate(heads) if h.issuperset(want)), None)
    if start is None:
        return 0
    names = [c.strip() for c in rows[start]]
    at = [names.index(h) for h in person]
    exp = names.index("Expected") if expected else None

    def cell(cells: list[str], i: int) -> str:
        return cells[i].strip() if i < len(cells) else ""

    n = 0
    for cells in rows[start + 1 :]:
        written = any(cell(cells, i) for i in at)
        if exp is not None and cell(cells, exp) not in ("", TO_FILL):
            written = True
        n += written
    return n


def bench_records(path: str | Path) -> int | None:
    """The rows of the bench sheets in the file at `path` that a person wrote into: a *Mate* row
    with *Measured*, *Checked by* or *Mated on*, or an *Expected* other than `to fill in`; a
    *Chain test* row with *Result* or *Checked by*. An `.ods` file is read sheet by sheet (the
    project `.ods`, the project report, the `--mate` sheet); a `.tsv`/`.csv` file is read as the
    *Mate* sheet. 0 when there is no file; None when the file cannot be read."""
    p = Path(path)
    if not p.is_file():
        return 0
    try:
        if p.suffix.lower() == ".ods":
            names = set(ods_sheet_names(p))
            n = 0
            if MATE in names:
                n += _filled([c for _, c in ods_rows(p, MATE)], MATE_PERSON, True)
            if CHAIN_TEST in names:
                n += _filled([c for _, c in ods_rows(p, CHAIN_TEST)], CHAIN_PERSON, False)
            return n
        if p.suffix.lower() in (".tsv", ".csv"):
            text = p.read_text(encoding="utf-8-sig")
            delimiter = "\t" if p.suffix.lower() == ".tsv" else ","
            rows = list(csv.reader(io.StringIO(text), delimiter=delimiter))
            return _filled(rows, MATE_PERSON, True)
    except (OSError, OdsError, UnicodeDecodeError, csv.Error):
        return None
    return 0


def keep_bench_records(path: str | Path, force: bool = False) -> Path | None:
    """Before a file with bench sheets is written to `path`: raise `BenchRecordsError` when the
    old file holds filled-in bench rows and `force` is not given; with `force` (or when the old
    file cannot be read) copy it to `<stem>.results-<date><suffix>` (`hds.ods.copy_name`) and
    return the copy. None when nothing was kept (no file, or nothing written in it)."""
    from hds.ods import copy_name

    p = Path(path)
    n = bench_records(p)
    if n == 0:
        return None
    if n is not None and not force:
        raise BenchRecordsError(p, n)
    out = copy_name(p)
    shutil.copy2(p, out)
    return out


def write_mate(rows: Sequence[MateRow], title: str, path: str | Path, force: bool = False) -> Path:
    """Write the sheet *Mate* to `path` (`.ods`, `.tsv` or `.csv`). A file that holds written
    bench cells is not replaced without `force` (`keep_bench_records`, HF4-01). Returns the
    path."""
    from hds.files import atomic_write, atomic_write_bytes
    from hds.ods import tables_ods

    p = Path(path)
    suffix = p.suffix.lower()
    if suffix not in (".ods", ".tsv", ".csv"):
        raise ProjectError(f"{p.name}: the Mate sheet is written to an .ods, .tsv or .csv file.")
    p.parent.mkdir(parents=True, exist_ok=True)
    keep_bench_records(p, force)
    if suffix == ".ods":
        atomic_write_bytes(p, tables_ods(title, (mate_sheet(rows, title),)), backup=False)
    else:
        atomic_write(p, mate_text(rows, "\t" if suffix == ".tsv" else ","), backup=False)
    return p


__all__ = [
    "CHAIN_COLUMNS",
    "CHAIN_TEST",
    "MATE",
    "MATE_COLUMNS",
    "NOT_WIRED",
    "ONLY_WIRED",
    "PINS_NOT_KNOWN",
    "BenchRecordsError",
    "BoxPins",
    "ChainRow",
    "MateRow",
    "chain_rows",
    "chain_sheet",
    "chain_summary",
    "bench_records",
    "box_pin_lists",
    "keep_bench_records",
    "mate_devices",
    "mate_rows",
    "mate_sheet",
    "mate_summary",
    "mate_text",
    "pin_data",
    "pins_not_known",
    "unknown_mates",
    "write_mate",
]
