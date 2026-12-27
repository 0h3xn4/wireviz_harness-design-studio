# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Look-ups on the document for the Workbench; they only read it.

- `find_items`: the connectors, pins, wires and cables whose name, signal or part data holds a
  text (Edit > Find; HF3-15); a wire also under the signal of the pins at its ends (HF8-16).
- `find_in_diagram`: the blocks, subsystems, ports and interfaces of the block diagram whose
  name, id, type, requirement IDs, notes, fields or harnesses hold a text (Edit > Find on the
  System tab, roadmap R44, HF3-15).
- `target_items`: the items on the canvas that the target of a rule finding names (the Show
  button of the Check window).
- `filter_options` and `filter_items`: the choices of the Show filter of the canvas (a pin role
  of the sidecar, a connector, a cable) and the items that each one keeps.
- `auto_direction` and `auto_role`: the direction that the rules read from the signal name of a
  pin, and the role that the reviewed `role_map` of `config/naming.json` gives it (REQ-GUI-19).
  The Workbench shows them as `out (auto)` and `return (auto)`; neither is written.
- `signal_matches`: the pins of two connectors with the same signal name, or with the names of
  the two ends of one line (TX and RX), for "Connect by signal names". The names are compared as
  the rules compare them (`hds.drc.context.signal_relation`). Then, on the pins still free, the
  partner name (roadmap R40, 5.3 REQ-PIN-09): a box ICD often writes the name of the far device
  into the pin name (`PL_TX` on the OBC for the TX line of the payload `PL`), the far ICD only `TX`.
  The partner name is the sidecar `mates_device` of the other connector (the block name on the
  block diagram), whatever the project calls its devices (`partner_rest`). With the `naming` of
  the project (`config/naming.json`: line ends, endings such as A = P, prefixes such as RS422),
  the names pair as the rules pair them (`hds.signal_names`).

Selection ids are those of `hds.gui.commands` (`conn:J1`, `pin:J1:3`, `wire:W1:2`, `cable:W1`)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from fnmatch import fnmatchcase

from hds.block_outputs import item_key
from hds.block_ports import Port
from hds.blocks import Diagram
from hds.drc import name_direction, signal_relation
from hds.gui import strings as S
from hds.gui.a11y import plural
from hds.gui.commands import cable_id, conn_id, pin_id, wire_id
from hds.meta import interface_text
from hds.signal_names import Naming, partner_named, partner_relation
from hds.signal_names import partner_rest as partner_rest
from hds.yaml_writer import HarnessDoc

MAX_FOUND = 200


@dataclass(frozen=True)
class Found:
    item: str  # a selection id
    text: str  # one line for the list
    what: str = ""  # what the status bar says was selected, when not the item's name (a port)


def _cable_text(doc: HarnessDoc, cable: str) -> str:
    c = doc.cables[cable]
    n = len([w for w in doc.wires() if w.cable == cable])
    shield = S.FOUND_SHIELD if c.get("shield") else ""
    return S.FOUND_CABLE.format(cable=cable, wires=plural(n, "wire"), shield=shield)


def _end(cid: str | None, pin: str | None) -> str:
    return f"{cid}:{pin}" if cid is not None else S.OPEN_END


def _end_signals(
    signals: Mapping[str, Mapping[str, str | None]],
    a: str | None,
    a_pin: str | None,
    b: str | None,
    b_pin: str | None,
) -> list[str]:
    """The signal names of the two end pins of a wire (`signals`: connector -> pin -> signal),
    each once, in the order of the ends (an open end or a pin without a name gives none)."""
    out: list[str] = []
    for cid, pin in ((a, a_pin), (b, b_pin)):
        if cid is None or pin is None:
            continue
        sig = signals.get(cid, {}).get(pin)
        if sig and str(sig) not in out:
            out.append(str(sig))
    return out


def _part_value(value: object, wire: int) -> object:
    """The part value of one wire: its item of a list (a bundle), else the value."""
    if isinstance(value, list):
        return value[wire - 1] if 0 < wire <= len(value) else None
    return value


def _matches(want: str, values: Sequence[tuple[str, object]]) -> str:
    """The fields whose value holds `want`, as `  MPN EX-DS09S-BS, gauge 22 AWG` (HF3-15)."""
    got = [f"{name} {v}" for name, v in values if v not in (None, "") and want in str(v).casefold()]
    return S.FOUND_FIELDS.format(fields=", ".join(got)) if got else ""


def find_items(doc: HarnessDoc, text: str) -> list[Found]:
    """The items whose name, type, signal or part data holds `text` (case is not compared),
    connectors first, then pins, cables and wires. The part data of a connector: part number,
    manufacturer, MPN, the sidecar part ID, interface and ICD document, and its notes; of a wire:
    its colour, gauge, the part number, manufacturer and MPN of its cable (its item of a list),
    the sidecar part ID, label and note (HF3-15). A wire is also found by the signal names of the
    pins at its ends, as a bench names a wire (HF8-16): its row shows its own label, else the
    signals of its end pins (`Wire W1:3  RTN_SA  SAS_OUT:4 - PCDU_J7:3`). The row names the field
    that matches. An empty text finds nothing."""
    want = text.strip().casefold()
    if not want:
        return []

    def has(*values: object) -> bool:
        return any(want in str(v).casefold() for v in values if v not in (None, ""))

    out: list[Found] = []
    for cid, c in doc.connectors.items():
        rec = doc.meta.connector(cid)
        part = _matches(
            want,
            [
                (S.FIND_FIELD_NAMES["pn"], c.get("pn")),
                (S.FIND_FIELD_NAMES["manufacturer"], c.get("manufacturer") or rec.manufacturer),
                (S.FIND_FIELD_NAMES["mpn"], c.get("mpn")),
                (S.FIND_FIELD_NAMES["part_id"], rec.part_id),
                (S.FIND_FIELD_NAMES["interface"], interface_text(rec.interface)),
                (S.FIND_FIELD_NAMES["icd_doc"], rec.icd_doc),
                (S.FIND_FIELD_NAMES["notes"], c.get("notes")),
            ],
        )
        if has(cid, c.get("type")) or part:
            kind = S.FOUND_SPLICE if c.get("style") == "simple" else S.FOUND_CONNECTOR
            what = f" ({c['type']})" if c.get("type") else ""
            out.append(Found(conn_id(cid), kind.format(cid=cid, what=what) + part))
    pin_signals = {cid: doc.signals(cid) for cid in doc.connectors}
    for cid in doc.connectors:
        signals = pin_signals[cid]
        for pin in doc.pins(cid):
            sig = signals.get(pin)
            if has(f"{cid}:{pin}", sig):
                text = S.FOUND_PIN.format(cid=cid, pin=pin, signal=sig or "").rstrip()
                out.append(Found(pin_id(cid, pin), text))
    for cable, c in doc.cables.items():
        many = int(c.get("wirecount", 0) or 0) > 1 or c.get("shield")
        if many and has(cable):
            out.append(Found(cable_id(cable), _cable_text(doc, cable)))
    for w in doc.wires():
        f = doc.wire_fields(w.cable, w.wire)
        c = doc.cables.get(w.cable, {})
        part = _matches(
            want,
            [
                (S.FIND_FIELD_NAMES["colour"], f.get("colour")),
                (S.FIND_FIELD_NAMES["gauge"], f.get("gauge")),
                (S.FIND_FIELD_NAMES["pn"], _part_value(c.get("pn"), w.wire)),
                (S.FIND_FIELD_NAMES["manufacturer"], _part_value(c.get("manufacturer"), w.wire)),
                (S.FIND_FIELD_NAMES["mpn"], _part_value(c.get("mpn"), w.wire)),
                (S.FIND_FIELD_NAMES["part_id"], f.get("part_id")),
                (S.FIND_FIELD_NAMES["note"], f.get("note")),
            ],
        )
        # the signals of the pins at its ends: the bench names a wire by them (HF8-16)
        ends_signals = _end_signals(
            pin_signals, w.from_connector, w.from_pin, w.to_connector, w.to_pin
        )
        by_pin = [s for s in ends_signals if want in s.casefold()]
        if f["signal"] and by_pin and want not in str(f["signal"]).casefold():
            part += _matches(want, [(S.FIND_PIN_SIGNAL, s) for s in by_pin])
        if has(f"{w.cable}:{w.wire}", f["signal"], f.get("label")) or part or by_pin:
            ends = f"{_end(w.from_connector, w.from_pin)} - {_end(w.to_connector, w.to_pin)}"
            shown = f["signal"] or S.FOUND_END_SIGNALS_SEP.join(ends_signals)
            sig = f"  {shown}" if shown else ""
            text = S.FOUND_WIRE.format(cable=w.cable, wire=w.wire, signal=sig, ends=ends)
            out.append(Found(wire_id(w.cable, w.wire), text + part))
    return out[:MAX_FOUND]


def find_in_diagram(
    diagram: Diagram,
    text: str,
    built: Mapping[str, Sequence[str]] | None = None,
    ports: Mapping[str, Sequence[Port]] | None = None,
) -> list[Found]:
    """The items of the block diagram that hold `text` (case is not compared): subsystems and
    blocks by name and notes, blocks also by their type, requirement IDs and the ports drawn on
    the canvas (`ports`: block -> `hds.block_ports.Port`; by the port name, `PCDU_J2` and its
    interface; the row names the harnesses that plug it); interfaces by id, name, type (its key
    and the name a person reads), requirement IDs, notes, the values of their own fields (R48: a
    part number, a supplier) and the harnesses that build them (`built`: interface id -> harness
    file names). A number field also matches as typed with a decimal comma ("6,5" finds 6.5;
    HF3-15). Subsystems first, then blocks, then ports, then interfaces, each in the order of
    the file. An empty text finds nothing. The selection ids are the keys of the diagram
    (`block:OBC`, `subsystem:Power`, `interface:IF-3`); a port selects its block."""
    want = text.strip().casefold()
    if not want:
        return []
    built = built or {}
    ports = ports or {}
    dotted = want.replace(",", ".")

    def hits(values: Sequence[object]) -> list[str]:
        return [str(v) for v in values if v not in (None, "") and want in str(v).casefold()]

    def note(notes: str | None) -> str:
        return S.FOUND_NOTES.format(notes=notes) if notes and want in notes.casefold() else ""

    out: list[Found] = []
    for sub in diagram.subsystems:
        if hits([sub.name]) or note(sub.notes):
            text = S.FOUND_SUBSYSTEM.format(name=sub.name) + note(sub.notes)
            out.append(Found(item_key("subsystem", sub.name), text))

    def field_hits(fields: Sequence[tuple[str, object]]) -> str:
        """The own fields whose value holds the text: `  Part number OBC-100`."""

        def holds(v: object) -> bool:
            if want in str(v).casefold():
                return True
            number = isinstance(v, int | float) and not isinstance(v, bool)
            return number and dotted != want and dotted in str(v).casefold()

        got = [f"{k} {v}" for k, v in fields if holds(v)]
        return S.FOUND_FIELDS.format(fields=", ".join(got)) if got else ""

    for b in diagram.blocks:
        kind = diagram.types.block_type(b.type)
        reqs = hits(b.reqs)
        own = field_hits(b.fields)
        notes = note(b.notes)
        if hits([b.name, b.type, kind.name, b.library]) or reqs or own or notes:
            more = S.FOUND_IN.format(subsystem=b.subsystem) if b.subsystem else ""
            if reqs:
                more += S.FOUND_REQS.format(reqs=", ".join(reqs))
            more += own + notes
            text = S.FOUND_BLOCK.format(name=b.name, type=kind.name, more=more)
            out.append(Found(item_key("block", b.name), text))
    for b in diagram.blocks:
        for port in ports.get(b.name, ()):
            names = [port.connector, f"{b.name}_{port.connector}", f"{b.name} {port.connector}"]
            if hits([*names, port.interface]):  # a harness name finds its links
                plugged = (
                    S.FOUND_PLUGGED.format(harnesses=", ".join(port.harnesses))
                    if port.harnesses
                    else ""
                )
                iface = f" ({port.interface})" if port.interface else ""
                text = S.FOUND_PORT.format(
                    port=port.connector, block=b.name, interface=iface, plugged=plugged
                )
                what = S.FOUND_PORT_WHAT.format(port=port.connector, block=b.name)
                out.append(Found(item_key("block", b.name), text, what))
    for i in diagram.interfaces:
        type_name = diagram.types.interface_type(i.type).name
        reqs = hits(i.reqs)
        harnesses = hits(built.get(i.id, ()))
        own = field_hits(i.fields)
        notes = note(i.notes)
        if hits([i.id, i.name, i.type, type_name]) or reqs or harnesses or own or notes:
            more = S.FOUND_REQS.format(reqs=", ".join(reqs)) if reqs else ""
            more += own + notes
            if harnesses:
                more += S.FOUND_BUILT.format(harnesses=", ".join(harnesses))
            text = S.FOUND_INTERFACE.format(
                id=i.id,
                a=i.from_block,
                b=i.to_block,
                name=f"{i.name} " if i.name else "",
                type=type_name,
                more=more,
            )
            out.append(Found(item_key("interface", i.id), text))
    return out[:MAX_FOUND]


def target_items(doc: HarnessDoc, target: str) -> list[str]:
    """The selection ids of what the target of a finding names: a connector `J1`, a pin `J1:3`,
    a wire `W1:1`, a cable `C1`, a shield end `C1:s/a`, two of them joined by `+`, or a part ID
    (the connectors and wires with that `part_id`, the pins with that `contact_part`). Empty when
    the target names nothing on the canvas (two roles, a rule of the whole harness)."""
    out: list[str] = []
    wires = {(w.cable, str(w.wire)) for w in doc.wires()}
    for part in (p.strip() for p in target.split("+")):
        if not part:
            continue
        if part in doc.connectors:
            out.append(conn_id(part))
            continue
        if part in doc.cables:
            out.append(cable_id(part))
            continue
        head, sep, tail = part.partition(":")
        if sep and head in doc.connectors and tail in doc.pins(head):
            out.append(pin_id(head, tail))
            continue
        if sep and (head, tail) in wires:
            out.append(wire_id(head, int(tail)))
            continue
        if sep and head in doc.cables and tail.startswith("s"):
            out.append(cable_id(head))
            continue
        meta = doc.meta
        out += [conn_id(c) for c, m in meta.connectors.items() if m.part_id == part]
        out += [
            wire_id(cable, int(n))
            for cable, recs in meta.wires.items()
            for n, m in recs.items()
            if m.part_id == part and (cable, n) in wires
        ]
        out += [
            pin_id(cid, p)
            for cid, recs in meta.pins.items()
            for p, m in recs.items()
            if m.contact_part == part
        ]
    return list(dict.fromkeys(out))


# ---- the Show filter of the canvas ---------------------------------------------------------------
@dataclass(frozen=True)
class FilterOption:
    kind: str  # "role", "connector" or "cable"
    value: str

    @property
    def text(self) -> str:
        kind = S.FILTER_KINDS.get(self.kind, self.kind.capitalize())
        return S.FILTER_OPTION.format(kind=kind, value=self.value)


def _role(doc: HarnessDoc, cid: str, pin: str) -> str:
    return (doc.meta.pin(cid, pin).role or "").strip().casefold()


def filter_options(doc: HarnessDoc) -> list[FilterOption]:
    """The pin roles of the sidecar, the connectors and the cables, in that order."""
    roles = sorted(
        {
            r
            for cid, recs in doc.meta.pins.items()
            if cid in doc.connectors
            for p in recs
            if (r := _role(doc, cid, p))
        }
    )
    return (
        [FilterOption("role", r) for r in roles]
        + [FilterOption("connector", c) for c in doc.connectors]
        + [FilterOption("cable", c) for c in doc.cables]
    )


@dataclass(frozen=True)
class Kept:
    """What the filter keeps: blocks, wires `(cable, wire)` and, for a role, the pins."""

    connectors: frozenset[str]
    wires: frozenset[tuple[str, int]]
    pins: frozenset[tuple[str, str]] | None = None  # None: every pin of a kept block


def filter_items(doc: HarnessDoc, option: FilterOption) -> Kept:
    wires = doc.wires()
    if option.kind == "role":
        pins = frozenset(
            (cid, p)
            for cid in doc.connectors
            for p in doc.pins(cid)
            if _role(doc, cid, p) == option.value
        )
        kept = [
            w
            for w in wires
            if (w.from_connector, w.from_pin) in pins or (w.to_connector, w.to_pin) in pins
        ]
        return Kept(frozenset(c for c, _ in pins), frozenset((w.cable, w.wire) for w in kept), pins)
    if option.kind == "connector":
        kept = [w for w in wires if option.value in (w.from_connector, w.to_connector)]
        return Kept(frozenset([option.value]), frozenset((w.cable, w.wire) for w in kept))
    kept = [w for w in wires if w.cable == option.value]
    ends = {c for w in kept for c in (w.from_connector, w.to_connector) if c is not None}
    return Kept(frozenset(ends), frozenset((w.cable, w.wire) for w in kept))


# ---- connect by signal names ---------------------------------------------------------------------
@dataclass(frozen=True)
class Match:
    pin_a: str
    signal_a: str
    pin_b: str
    signal_b: str
    # "equal" or "counterpart"; "partner" or "partner-counterpart" when the names match once the
    # name of the far device is taken off (`partner_rest`)
    relation: str
    # False: one of two readings of a partner name (HF2-05); the list shows it unticked
    sure: bool = True


def _partner_pass(
    doc: HarnessDoc,
    a: str,
    b: str,
    free_a: list[str],
    used: set[str],
    naming: Naming | None,
) -> list[Match]:
    """The partner-name matches of the pins `free_a` of `a` with the free pins of `b`. A pin
    whose name pairs with one pin as the same line ("partner": `PL_TX` with `TX`) and with
    another as the far end of the line ("partner-counterpart": `PL_TX` with `RX`) can be read
    both ways (whose TX is `PL_TX`?): both rows come, not sure, and neither pin is taken
    (HF2-05). Else each pin is matched as before: "partner" first."""
    sig_a, sig_b = doc.signals(a), doc.signals(b)
    dev_a, dev_b = _mates(doc, a), _mates(doc, b)
    out: list[Match] = []
    unsure: set[str] = set()
    for pa in free_a:
        first: dict[str, str] = {}  # relation -> the first free pin of b with it
        for pb in doc.pins(b):
            if pb in used or not sig_b.get(pb):
                continue
            rel = partner_relation(sig_a[pa], sig_b[pb], dev_a, dev_b, naming)
            if rel:
                first.setdefault(rel, pb)
        if len(set(first.values())) > 1:
            unsure.add(pa)
            out += [Match(pa, sig_a[pa], pb, sig_b[pb], rel, False) for rel, pb in first.items()]
    for relation in ("partner", "partner-counterpart"):
        for pa in free_a:
            if pa in unsure or any(m.pin_a == pa for m in out):
                continue
            for pb in doc.pins(b):
                if pb in used or not sig_b.get(pb):
                    continue
                if partner_relation(sig_a[pa], sig_b[pb], dev_a, dev_b, naming) == relation:
                    used.add(pb)
                    out.append(Match(pa, sig_a[pa], pb, sig_b[pb], relation))
                    break
    return out


def signal_matches(doc: HarnessDoc, a: str, b: str, naming: Naming | None = None) -> list[Match]:
    """The wires that "Connect by signal names" proposes between connectors `a` and `b`: each
    named pin of `a` with the first free pin of `b` whose signal name is the same, else whose
    name is the other end of the same line (UART_TX and UART_RX); both passes first with a
    prefix of `naming.json` off at most one end, then with a prefix off each end (R104
    TPL-15: `RS422_TX` and `UART_RX` when the team lists both). Then, on the pins still free,
    the same two passes with the name of the far device taken off (`partner_rest`; the far
    device is the `mates_device` of the other connector; without it this pass finds nothing);
    a partner name that reads both ways gives two rows that are not sure (`_partner_pass`).
    A pin that a wire joins to the other connector already is left out; each pin is used once.
    `naming` is how the project writes its names (`naming.json`, `hds.signal_names`), as the
    rules read them, with the endings of the two devices (`Naming.at`)."""
    sig_a, sig_b = doc.signals(a), doc.signals(b)
    dev_a, dev_b = _mates(doc, a), _mates(doc, b)
    naming = naming.at(dev_a, dev_b) if naming is not None else None
    done_a: set[str] = set()  # pins that a wire joins to the other connector already
    used: set[str] = set()
    for w in doc.wires():
        ends = {w.from_connector: w.from_pin, w.to_connector: w.to_pin}
        if a != b and a in ends and b in ends:
            done_a.add(str(ends[a]))
            used.add(str(ends[b]))
    out: list[Match] = []
    # a prefix off at most one end first, then off both ends (R104 TPL-15)
    passes = [(both, rel) for both in (False, True) for rel in ("equal", "counterpart")]
    for both, relation in passes:
        for pa in doc.pins(a):
            if pa in done_a or not sig_a.get(pa):
                continue
            for pb in doc.pins(b):
                if pb in used or not sig_b.get(pb):
                    continue
                if signal_relation(sig_a[pa], sig_b[pb], naming, both) == relation:
                    used.add(pb)
                    done_a.add(pa)
                    out.append(Match(pa, sig_a[pa], pb, sig_b[pb], relation))
                    break
    if dev_a or dev_b:  # the partner name: only on the pins that the strict passes left free
        free_a = [pa for pa in doc.pins(a) if pa not in done_a and sig_a.get(pa)]
        out += _partner_pass(doc, a, b, free_a, used, naming)
    order = {p: i for i, p in enumerate(doc.pins(a))}
    return sorted(out, key=lambda m: (order[m.pin_a], m.relation != "partner"))


def _mates(doc: HarnessDoc, cid: str) -> str | None:
    """The device that connector `cid` plugs into (sidecar `mates_device`), None: not given."""
    rec = doc.meta.connectors.get(cid)
    return rec.mates_device if rec is not None and rec.mates_device else None


def auto_direction(doc: HarnessDoc, cid: str, pin: str) -> str:
    """The direction that the rules read from the signal name of a pin when the sidecar states
    none (`hds.drc.context.name_direction`): `out`, `in` or ""."""
    if doc.meta.pin(cid, pin).direction:
        return ""
    signal = doc.signals(cid).get(pin)
    devices = sorted({d for c in doc.connectors if (d := _mates(doc, c))})
    if partner_named(signal, devices, _mates(doc, cid)):
        return ""  # whose line, not which way (HF2-05)
    return name_direction(signal)


def name_role(table: dict[str, str], signal: str | None) -> str:
    """The role that `table` (`naming.json` `role_map`: signal-name pattern -> role, `fnmatch`
    with case) gives `signal`: the role of the patterns that match, when they all give the same
    role. "" when no pattern matches or the patterns give different roles: no role is guessed."""
    if not signal:
        return ""
    roles = {role for pattern, role in table.items() if fnmatchcase(signal, pattern)}
    return next(iter(roles)) if len(roles) == 1 else ""


def auto_role(doc: HarnessDoc, cid: str, pin: str, table: dict[str, str]) -> str:
    """The role that the reviewed `role_map` (`hds.config.role_map`) gives the signal name of a
    pin when the sidecar states none, else "". The rules and the outputs read only a stated
    role."""
    if not table or doc.meta.pin(cid, pin).role:
        return ""
    return name_role(table, doc.signals(cid).get(pin))
