# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Links: the pinout is the truth (M2 of the workshop feedback, `docs/ait/WORKSHOP_FEEDBACK_PLAN.md`).

A link joins a connector of one device to a connector of another, pin to pin. The tool proposes
the pairs from the signal names on the pins (never from their position), a person looks at them
and changes them, and only then are they saved. What a link carries (CAN, power ...) is worked out
from the pins when it is shown (`derived_interfaces`), never stored; a person never "includes an
interface". The review (`check_link`) says what looks wrong without changing anything, and
`plan_create_harness` makes a harness that a person owns from a link.

    proposal = propose_pairs(project, "OBC-J01", "RW1-J02")        # pairs + what is left over
    ops, link_id = plan_add_link(project, "OBC-J01", "RW1-J02")    # pairs default to the proposal
    ops = plan_set_pairs(project, link_id, [("1", "3"), ("2", "4")])
    ops, harness_id = plan_create_harness(project, link_id)        # cable connectors and wires
    ops, harness_id = plan_create_harness(project, link_id, "EX-SPLICE-1")  # with a junction
    findings = check_link(project, project.links[link_id])

Since format 5 (part C of the design of 5.0.0, `docs/ait/DESIGN_5.0_FORMAT_5.md` section 6) a
link may pair one pin with several pins (a **junction**: every pin of one side of the net with
every pin of the other) and may repeat a pair (a **parallel pair**: two wires between the same two
pins). `link_nets` gives the nets of the pairs; the harness made from a link with a junction gets
one splice for each junction, of a splice part the person chooses. A link with neither is read and
made as before (`tests/test_links_same_as_181.py`).

The `plan_*` functions are pure: they return `Op`s that `History.execute` runs as one undo step,
or raise `EditError` with a plain sentence that says what to do. Nothing here is invented: no
length, gauge or colour is set on a wire made from a link (they stay "pending", as for any wire a
person draws), and the pairing rules read only the names and directions the project already has.
"""

import re
from collections import defaultdict
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass

from pydantic import TypeAdapter, ValidationError

from . import counterparts
from .commands import Delete, Op, Put, apply_ops
from .counterparts import Counterparts
from .device_names import LinkReading, link_reading, unit_ids
from .devices import derive_meaning, derive_meaning_types, ops_add_connector, ops_set_pin
from .edit import EditError, clone_with, unit_connectors
from .first_connector import default_connector_part
from .ids import check_id
from .integrity import mating_plugs
from .issues import Severity
from .manual_harness import plan_add_connector, plan_new_harness
from .model import Connector, InterfaceType, Link, Pin, PinPair, Project, evolve
from .model.base import Label
from .vcs.lockview import lock_reason
from .verify import direction_judged, passthrough_signals
from .wires import plan_add_wires, used_ids

# The words that are the two ends of one line (TX and RX, MOSI and MISO ...) are a setting of the
# project, `config/naming.json` `signal_counterparts`; the table the tool ships with is in
# `counterparts.py`. Two EQUAL names with a transmit word (or two with a receive word) are never
# paired by the proposal: they look like transmit to transmit. Equal names pair as well (PWR/PWR,
# RTN/RTN, CANH/CANH).

_LABEL = TypeAdapter(Label)
_ANY_CONNECTOR = Connector(id="any", name="any", role="box", part_id="any")


# ---- small helpers -----------------------------------------------------------------------------


def natural_key(pin_id: str) -> tuple[tuple[int, int, str], ...]:
    """Pins in the order a person reads them: 2 before 10, A2 before A10."""
    parts = re.split(r"(\d+)", pin_id)
    return tuple((0, int(p), "") if p.isdigit() else (1, 0, p.casefold()) for p in parts if p)


def _name(signal: str | None) -> str:
    return (signal or "").strip().casefold()


def counterparts_of(project: Project) -> Counterparts:
    """The table of words that are the two ends of one line for this project:
    `signal_counterparts` of `config/naming.json` when it is set and valid, else the table the
    tool ships with (`counterparts.DEFAULT_COUNTERPARTS`)."""
    cfg = project.config.get(counterparts.CONFIG_FILE)
    return counterparts.from_config(cfg.values if cfg is not None else None)


def name_relation(a: str | None, b: str | None, table: Counterparts | None = None) -> str:
    """ "equal" when two signal names are the same, "counterpart" when they are the two ends of one
    line (TX and RX, UART_TX and UART_RX, SPW_DOUT+ and SPW_DIN+, TX_P and RX_P, MOSI and MISO),
    else "". Case is ignored; an empty name matches nothing. `table` is the project's table of
    counterpart words (`counterparts_of`); without it the table the tool ships with is used."""
    x, y = _name(a), _name(b)
    if not x or not y:
        return ""
    if x == y:
        return "equal"
    if (table or counterparts.DEFAULT).are_counterparts(x, y):
        return "counterpart"
    return ""


def same_side(a: str | None, b: str | None, table: Counterparts | None = None) -> str:
    """ "transmit" or "receive" when two EQUAL signal names both carry a transmit word (TX, TXD,
    DOUT, MOSI ...) or both a receive word (RX, RXD, DIN, MISO ...): joined, they would put a
    transmitter on a transmitter. "" otherwise."""
    x, y = _name(a), _name(b)
    if not x or x != y:
        return ""
    t = table or counterparts.DEFAULT
    parts = t.split(x)
    return t.side[parts[1]] if parts else ""


def _pair_side(a: Pin, b: Pin, table: Counterparts) -> str:
    """`same_side` of two pins, unless both have a direction of their own: then the names are not
    guessed from, the directions decide (a vendor that names every pin from its own point of view
    gives TX on both sides and says `out` on one and `in` on the other)."""
    if a.direction and b.direction:
        return ""
    return same_side(a.signal, b.signal, table)


def signal_index(project: Project) -> dict[str, list[InterfaceType]]:
    """The interface types of the project that have each signal name, for `pin_direction`."""
    out: dict[str, list[InterfaceType]] = defaultdict(list)
    for t in project.interface_types.values():
        for s in t.signals:
            out[s.name].append(t)
    return out


def pin_direction(
    project: Project,
    connector: Connector,
    pin: Pin,
    index: dict[str, list[InterfaceType]] | None = None,
) -> str:
    """out, in, bidir or passive from the pin, else from the interface types, or "" when it is not
    known. The direction a person set on the pin (`Pin.direction`) wins over everything else: it is
    never guessed from a name and never exempted. Otherwise it is "" where the design rule
    `direction-conflict` does not judge the directions: a signal of a one-directional type (analog
    SIG+/SIG-, discrete SIG, LVDS D+/D-, pyro FIRE+/FIRE-, I2C SCL list `out` at both ends) and a
    directional signal with no partner in its type (it runs straight through to the same name).
    The design rule `wire-direction` reads a pin's direction here too (design of 4.2.0, section 6);
    `index` is `signal_index(project)`, made once by a caller that asks for many pins."""
    if pin.direction:
        return pin.direction
    if index is None:
        index = signal_index(project)
    direction, _category, _note, types = derive_meaning_types(project, connector, pin, index)
    if direction not in ("out", "in"):
        return direction
    for t in types:
        pairs = [(s.name, s.direction) for s in t.signals]
        if direction_judged(pairs) and (pin.signal or "") not in passthrough_signals(pairs):
            return direction
    return ""


def direction_conflict(da: str, db: str) -> str:
    """Why two known directions do not fit ("" when they do): output against output, or input
    against input."""
    if da == db == "out":
        return "both are outputs"
    if da == db == "in":
        return "both are inputs"
    return ""


# the names these had before the design of 4.2.0 made them public (section 7.5), kept
_signal_index = signal_index
_direction = pin_direction
_conflict = direction_conflict


def effective_role(
    pin: Pin,
    project: Project,
    connector: Connector | None = None,
    index: Mapping[str, list[InterfaceType]] | None = None,
) -> str:
    """What a pin is for: the role a person gave it, else the one derived from the signal name.
    "power" for a signal of an interface type of the power category (not RTN), "return" for RTN,
    "ground" for GND or a type of the ground category, "signal" for any other signal, and "" for a
    pin with no signal. Pass the connector when it is known (the types it carries narrow the
    meaning of a name), and `index` (signal name -> interface types) when many pins are asked in a
    row, so the types are not indexed again for each."""
    if pin.role:
        return pin.role
    if not pin.signal:
        return ""
    name = pin.signal.strip().upper()
    if name == "RTN":
        return "return"
    if name == "GND":
        return "ground"
    category = derive_meaning(project, connector or _ANY_CONNECTOR, pin, index)[1]
    if category == "power":
        return "power"
    if category == "ground":
        return "ground"
    return "signal"


FAR_DEVICE_FILE, FAR_DEVICE_KEY = "naming", "far_device_names"


def far_device_names_on(project: Project) -> bool:
    """Whether `config/naming.json` `far_device_names` is on (4.4.0, A-FAR-DEVICE): only `true`
    turns it on; not set, `false` or a value the configuration check refuses keep the reading of
    4.3.0."""
    cfg = project.config.get(FAR_DEVICE_FILE)
    return cfg is not None and cfg.values.get(FAR_DEVICE_KEY) is True


def _reader(project: Project, a: Connector, b: Connector) -> tuple[str, ...]:
    """The device IDs a pin name of the two connectors is read against (design of 4.4.0, section
    4.1), or () when the names are read as in 4.3.0: the setting is off, or a connector does not
    belong to a device (a loose cable end, `manual_harness.propose_plug`), or both belong to one."""
    if not far_device_names_on(project):
        return ()
    if not a.unit_id or not b.unit_id or a.unit_id == b.unit_id:
        return ()
    return unit_ids(project)


def _read(pin: Pin, own: str, other: str, units: tuple[str, ...]) -> LinkReading:
    """How a pin of device `own` is read in a connection to device `other` (section 4.1): its whole
    name when `units` is empty (the setting off)."""
    if not units or not pin.signal:
        return LinkReading(pin.signal or "")
    return link_reading(pin.signal, own, other, units)


def _as_read(pin: Pin, reading: LinkReading) -> Pin:
    """The pin with the name the pairing compares (the pin itself when the name is read whole)."""
    if not reading.compare or reading.compare == (pin.signal or ""):
        return pin
    return evolve(pin, signal=reading.compare)


def _and(items: Sequence[str]) -> str:
    """`1`, `1 and 2`, `1, 2 and 3`."""
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} and {items[-1]}"


def _pin_ref(connector_id: str, pin_id: str) -> str:
    return f"{connector_id}.{pin_id}"


def link_caption(link: Link) -> str:
    """How a link is named on screen: its two connectors, "OBC-J01 - RW1-J02" (the same text in
    the project tree, on the diagram and in the windows)."""
    return f"{link.a_connector} - {link.b_connector}"


LinkPins = dict[str, dict[str, list[str]]]  # connector -> pin -> the links that pair it (first two)


def link_pin_index(project: Project, connectors: Collection[str] | None = None) -> LinkPins:
    """For each connector (only `connectors` when given) the pins that links pair, each with the
    IDs of the links that pair it, by link ID (the first two are kept: the first link that is not
    the one being looked at is all that is ever asked). One pass over the links, however many
    connectors are asked about."""
    out: LinkPins = {}
    for link in sorted(project.links.values(), key=lambda x: x.id):
        for conn, side in ((link.a_connector, "a"), (link.b_connector, "b")):
            if connectors is not None and conn not in connectors:
                continue
            owners = out.setdefault(conn, {})
            for pair in link.pairs:
                found = owners.setdefault(pair.a_pin if side == "a" else pair.b_pin, [])
                if link.id not in found and len(found) < 2:
                    found.append(link.id)
    return out


def _taken(index: LinkPins, connector_id: str, except_link: str | None = None) -> dict[str, str]:
    """Pin of a connector -> the first link (by ID) that pairs it, leaving `except_link` out."""
    out: dict[str, str] = {}
    for pin, ids in index.get(connector_id, {}).items():
        first = next((i for i in ids if i != except_link), None)
        if first is not None:
            out[pin] = first
    return out


def pins_in_links(
    project: Project, connector_id: str, *, except_link: str | None = None
) -> dict[str, str]:
    """Pin of a connector -> the first link (by ID) that pairs it."""
    return _taken(link_pin_index(project, {connector_id}), connector_id, except_link)


def links_of_connector(project: Project, connector_id: str) -> list[Link]:
    """The links that join this connector, by ID."""
    return [
        x
        for x in sorted(project.links.values(), key=lambda x: x.id)
        if connector_id in (x.a_connector, x.b_connector)
    ]


def _writable(project: Project) -> None:
    if project.read_only:
        raise EditError("This project is read-only (saved by a newer tool version). Use Save as.")


def _device_connector(project: Project, connector_id: str) -> Connector:
    c = project.connectors.get(connector_id)
    if c is None or c.role != "box":
        raise EditError(f"'{connector_id}' is not a connector of a device in this project.")
    if c.unit_id is None or c.unit_id not in project.units:
        raise EditError(f"{connector_id} does not belong to a device that exists.")
    return c


def _two_devices(project: Project, a_id: str, b_id: str) -> tuple[Connector, Connector]:
    a = _device_connector(project, a_id)
    b = _device_connector(project, b_id)
    if a.unit_id == b.unit_id:
        raise EditError(
            f"{a_id} and {b_id} are on the same device ({a.unit_id}). "
            "A link joins connectors of two different devices."
        )
    return a, b


# ---- pairing by signal name --------------------------------------------------------------------


@dataclass(frozen=True)
class Proposal:
    """The pairing the tool proposes for two connectors. `unpaired_a` and `unpaired_b` are the pins
    (in reading order) that no pair uses and no other link has; `notes` say, in plain words, what
    was not paired and why."""

    pairs: tuple[PinPair, ...]
    unpaired_a: tuple[str, ...]
    unpaired_b: tuple[str, ...]
    notes: tuple[str, ...]


class _NameIndex:
    """The free pins of one connector looked up by what their names say, so a pin of the other
    connector finds its candidates without being compared with every pin: `equal` (name -> the
    positions of the pins with that name) and `ends` ((the word that would meet it, the words
    after it) -> the positions of the pins whose name has that word, with the words before it).
    Positions are indexes into the list the index was made from, in reading order."""

    def __init__(self, pins: Sequence[Pin], table: Counterparts) -> None:
        self.equal: dict[str, list[int]] = defaultdict(list)
        self.ends: dict[tuple[str, tuple[str, ...]], list[tuple[int, tuple[str, ...]]]] = (
            defaultdict(list)
        )
        for k, pin in enumerate(pins):
            name = _name(pin.signal)
            if not name:
                continue
            self.equal[name].append(k)
            if (parts := table.split(name)) is not None:
                self.ends[(parts[1], parts[2])].append((k, parts[0]))

    def related(self, name: str, table: Counterparts, kind: str) -> list[int]:
        """Positions, in reading order, of the pins whose name is `kind` ("equal" or
        "counterpart") to `name` (in lower case)."""
        if kind == "equal":
            return self.equal.get(name, [])
        parts = table.split(name)
        if parts is None:
            return []
        before, word, after = parts
        found = self.ends.get((table.counter[word], after), [])
        return [k for k, other in found if before == other or not before or not other]


def propose_pairs(project: Project, a_connector_id: str, b_connector_id: str) -> Proposal:
    """Pair the pins of two device connectors by signal name only: equal names, or the two ends of
    one line (TX and RX, TXD and RXD, TX+ and RX+, TX_P and RX_P, DOUT and DIN, MOSI and MISO, SDO
    and SDI, with or without a prefix such as UART_ or SPW_, in both orders; the words are the
    project's table, `config/naming.json` `signal_counterparts`). Two equal names that
    both look like transmit (TX, DOUT, MOSI ...) or both like receive are never paired: they are
    left unpaired and named in the notes, because a transmitter on a transmitter is the mistake a
    vendor's own-point-of-view names hide. A direction a person set on a pin (`Pin.direction`)
    decides before any name does, also for two equal names; where it is not set the directions of
    the interface types decide where they are known: an output goes to an
    input, bidirectional and passive pins go with anything, output against output and input
    against input are not paired and are named in the notes. A pin is used once; a pin with no
    signal is left unpaired; a pin another link pairs is not offered. The result depends only on
    the pins (taken in reading order), so it is the same every time. The pins are looked up by
    name, so the work grows with the number of pins, not with its square."""
    a, b = _two_devices(project, a_connector_id, b_connector_id)
    return propose_pairs_between(project, a, b)


def propose_pairs_between(project: Project, a: Connector, b: Connector) -> Proposal:
    """`propose_pairs` for two connectors the caller has already chosen. The pairing logic does not
    need the two ends to be device connectors, only pins with signal names, so a loose end of a
    cable (a connector of a harness) is paired with a port the same way (`manual_harness.
    propose_plug`). A pin that a link pairs, or that an interface wires, is still not offered
    (looked up by connector ID).

    With `naming.far_device_names` on (4.4.0, design section 4.1) and two connectors of two
    devices X and Y, each free pin's name is read against the device IDs first: a pin of X whose
    name names Y is compared by the rest of its name (`TTC2_TX` is `TX` in a link to TTC2), one
    that names X itself or no device by its whole name (N10), and one that names a third device is
    not offered, with a note (N9). Then the pairing runs on the names so read, and pins whose whole
    names are equal pair last, as they did in 4.3.0 (`TTC2_PPS` on both). The pins keep their
    names. With the setting off it is the function of 4.3.0."""
    index = _signal_index(project)
    table = counterparts_of(project)
    notes: list[str] = []
    free: dict[str, list[Pin]] = {}
    owners = link_pin_index(project, {a.id, b.id})
    units = _reader(project, a, b)
    readings: dict[tuple[str, str], LinkReading] = {}
    for conn in (a, b):
        taken = _taken(owners, conn.id)
        if taken:
            have = {p.id for p in conn.pins}
            by_link: dict[str, list[str]] = defaultdict(list)
            for pid in sorted(taken, key=natural_key):
                if pid in have:
                    by_link[taken[pid]].append(pid)
            for lid, pids in sorted(by_link.items()):
                notes.append(
                    f"Pin{'s' if len(pids) > 1 else ''} {', '.join(pids)} of {conn.id} "
                    f"{'are' if len(pids) > 1 else 'is'} already paired in link {lid}."
                )
        wired = [p for p in conn.pins if p.interface_id and p.id not in taken]
        if wired:
            notes.append(
                f"Pin{'s' if len(wired) > 1 else ''} {', '.join(p.id for p in sorted(wired, key=lambda p: natural_key(p.id)))} of "
                f"{conn.id} {'are' if len(wired) > 1 else 'is'} used by an interface that "
                "Generate wires, so not offered."
            )
        free[conn.id] = sorted(
            (p for p in conn.pins if p.id not in taken and not p.interface_id),
            key=lambda p: natural_key(p.id),
        )
        if units:
            notes += _read_free(conn, a if conn is b else b, free, units, readings)
    dirs = {
        (conn.id, p.id): _direction(project, conn, p, index) for conn in (a, b) for p in conn.pins
    }
    fa, fb = free[a.id], free[b.id]
    # the names the pairing compares: the pins themselves with the setting off
    ra = [_as_read(p, readings[(a.id, p.id)]) for p in fa] if units else fa
    rb = [_as_read(p, readings[(b.id, p.id)]) for p in fb] if units else fb
    names_b = _NameIndex(rb, table)
    whole_b = _NameIndex(fb, table) if units else names_b
    rounds = [(ra, names_b, "counterpart"), (ra, names_b, "equal")]  # TX to RX, then the same name
    if units:
        rounds.append((fa, whole_b, "equal"))  # whole names that are equal, as in 4.3.0
    used_a: set[int] = set()
    used_b: set[int] = set()
    pairs: list[tuple[int, int]] = []
    for side_a, look_b, wanted in rounds:
        side_b = rb if look_b is names_b else fb
        for ka, pa in enumerate(side_a):
            if ka in used_a or not pa.signal:
                continue
            for kb in look_b.related(_name(pa.signal), table, wanted):
                pb = side_b[kb]
                if kb in used_b:
                    continue
                if _pair_side(pa, pb, table):
                    continue  # transmit to transmit (or receive to receive): left to a person
                if _conflict(dirs[(a.id, pa.id)], dirs[(b.id, pb.id)]):
                    continue
                pairs.append((ka, kb))
                used_a.add(ka)
                used_b.add(kb)
                break
    for ka, pa in enumerate(
        fa
    ):  # names that fit, stopped by what they look like or by the directions
        if ka in used_a or not pa.signal:
            continue
        name = _name(ra[ka].signal)
        found = {
            *names_b.related(name, table, "equal"),
            *names_b.related(name, table, "counterpart"),
        }
        if units:
            found |= set(whole_b.related(_name(pa.signal), table, "equal"))
        fits = sorted(found)
        for kb in fits:
            pb = fb[kb]
            if kb in used_b:
                continue
            where = (
                f"{pa.signal} on pin {pa.id} of {a.id} and {pb.signal} on pin {pb.id} of "
                f"{b.id} were not paired: "
            )
            if why := _conflict(dirs[(a.id, pa.id)], dirs[(b.id, pb.id)]):
                notes.append(f"{where}{why}.")
            elif side := (_pair_side(ra[ka], rb[kb], table) or _pair_side(pa, pb, table)):
                notes.append(
                    f"{where}they look like {side} to {side}. If one device names its pins "
                    "from the other's point of view, pair them yourself."
                )
    chosen = sorted(
        (PinPair(a_pin=fa[ka].id, b_pin=fb[kb].id) for ka, kb in pairs),
        key=lambda p: natural_key(p.a_pin),
    )
    return Proposal(
        tuple(chosen),
        tuple(p.id for k, p in enumerate(fa) if k not in used_a),
        tuple(p.id for k, p in enumerate(fb) if k not in used_b),
        tuple(notes),
    )


def _read_free(
    conn: Connector,
    far: Connector,
    free: dict[str, list[Pin]],
    units: tuple[str, ...],
    readings: dict[tuple[str, str], LinkReading],
) -> list[str]:
    """Read the free pins of `conn` in a connection to `far` (section 4.1): record each reading in
    `readings`, take the pins that name a third device out of `free`, and return the notes of
    section 4.3, one per third device (in natural order) and one per name that fits two devices."""
    own, other = conn.unit_id or "", far.unit_id or ""
    third: dict[str, list[str]] = defaultdict(list)
    notes: list[str] = []
    kept: list[Pin] = []
    for p in free[conn.id]:
        r = _read(p, own, other, units)
        readings[(conn.id, p.id)] = r
        if not r.offered:
            third[r.third].append(p.id)
            continue
        if r.note:
            notes.append(f"Pin {p.id} of {conn.id}: {r.note}")
        kept.append(p)
    free[conn.id] = kept
    out = []
    for unit in sorted(third, key=natural_key):
        pids = third[unit]
        many = len(pids) > 1
        out.append(
            f"Pin{'s' if many else ''} {_and(pids)} of {conn.id} name{'' if many else 's'} "
            f"device {unit}, so {'they are' if many else 'it is'} not offered in a link to "
            f"{other} (Settings > Project: Signal names name the far device)."
        )
    return out + notes


# ---- the planners ------------------------------------------------------------------------------

PairLike = PinPair | tuple[str, str]


def _as_pairs(pairs: Iterable[PairLike]) -> list[PinPair]:
    out: list[PinPair] = []
    for p in pairs:
        if isinstance(p, PinPair):
            out.append(p)
            continue
        try:
            out.append(PinPair(a_pin=p[0], b_pin=p[1]))
        except (ValidationError, IndexError, TypeError) as exc:
            raise EditError(
                "A pair is a pin of the first connector and a pin of the second, "
                "for example 1 and 3."
            ) from exc
    return out


def _check_pairs(
    project: Project, a: Connector, b: Connector, pairs: Sequence[PinPair], link_id: str | None
) -> None:
    """A pin exists and is in no other link. Since format 5 a pin may be in several pairs of the
    link (a junction, or a parallel pair: section 6.1 of the design of 5.0.0); the review says
    what such pairs make (`link_junction`) and which of them no harness can be made from."""
    have_a = {p.id for p in a.pins}
    have_b = {p.id for p in b.pins}
    owners = link_pin_index(project, {a.id, b.id})
    other_a = _taken(owners, a.id, link_id)
    other_b = _taken(owners, b.id, link_id)
    for pair in pairs:
        for conn, pid, have, other in (
            (a, pair.a_pin, have_a, other_a),
            (b, pair.b_pin, have_b, other_b),
        ):
            if pid not in have:
                raise EditError(f"{conn.id} has no pin '{pid}'.")
            if pid in other:
                raise EditError(
                    f"Pin {pid} of {conn.id} is already paired in link {other[pid]}. "
                    "A pin can be in one link only; change that link first."
                )


def _label(text: str) -> str:
    clean = text.strip()
    try:
        return _LABEL.validate_python(clean, strict=True)
    except ValidationError as exc:
        raise EditError(
            "A link name can have up to 200 characters and no control characters."
        ) from exc


def _next_link_id(project: Project) -> str:
    taken = {i.casefold() for i in used_ids(project)} | {i.casefold() for i in project.links}
    n = 1
    while f"l{n}" in taken:
        n += 1
    return f"L{n}"


def _known_link(project: Project, link_id: str) -> Link:
    link = project.links.get(link_id)
    if link is None:
        raise EditError(f"Link '{link_id}' does not exist.")
    return link


def _unlocked(project: Project, link_id: str) -> None:
    if why := lock_reason(project, "link", link_id):
        raise EditError(f"Link {link_id} cannot change. {why}")


def _refuse_if_built(
    project: Project, a: Connector, b: Connector, pairs: Sequence[PinPair]
) -> None:
    """A link must not meet something that is already built: a cable plug of another harness on
    one of its device connectors, or a pin that an interface allocated (Generate wires it)."""
    plugs = mating_plugs(project.harnesses.values())
    for conn in (a, b):
        if found := plugs.get(conn.id):
            hid, cid = found[0]
            raise EditError(
                f"{conn.id} has a cable plug on it already: {cid} of harness {hid}. A connector "
                "takes one plug. Open that harness, or delete it first."
            )
    for conn, ids in ((a, [x.a_pin for x in pairs]), (b, [x.b_pin for x in pairs])):
        pins = {p.id: p for p in conn.pins}
        for pid in ids:
            if (pin := pins.get(pid)) is not None and pin.interface_id:
                raise EditError(
                    f"Pin {pid} of {conn.id} is used by interface {pin.interface_id}, which "
                    "Generate wires. Pair another pin, or change that interface first."
                )


def plan_add_link(
    project: Project,
    a_connector: str,
    b_connector: str,
    pairs: Iterable[PairLike] | None = None,
    name: str = "",
    link_id: str | None = None,
) -> tuple[list[Op], str]:
    """Ops that add a link between two connectors of two different devices, and its ID (the next
    free `L1`, `L2` ... unless `link_id` is given). Without `pairs` the pairing is the proposal of
    `propose_pairs`. A pin must exist, be in one pair and be in no other link."""
    _writable(project)
    a, b = _two_devices(project, a_connector, b_connector)
    chosen = (
        list(propose_pairs(project, a_connector, b_connector).pairs)
        if pairs is None
        else _as_pairs(pairs)
    )
    _check_pairs(project, a, b, chosen, None)
    _refuse_if_built(project, a, b, chosen)
    if link_id is None:
        lid = _next_link_id(project)
    else:
        try:
            lid = check_id(link_id)
        except ValueError as exc:
            raise EditError(f"The link ID '{link_id}' {exc}.") from exc
        if lid.casefold() in {i.casefold() for i in used_ids(project) | set(project.links)}:
            raise EditError(f"The ID {lid} is used already; choose another.")
    link = Link(id=lid, name=_label(name), a_connector=a.id, b_connector=b.id, pairs=chosen)
    return [Put("links", link)], lid


def best_connectors(
    project: Project, a_unit: str, a_connector: str, b_unit: str, b_connector: str
) -> tuple[str, str]:
    """Which connectors to start with when a person picked devices only: the two that the signal
    names pair best (the first of each when none pairs, or when a device has one). A connector
    that was named stays. With a device that does not exist the ids are returned as they came."""
    if a_unit not in project.units or b_unit not in project.units:
        return a_connector, b_connector
    ca = [c.id for c in unit_connectors(project, a_unit) if a_connector in ("", c.id)]
    cb = [c.id for c in unit_connectors(project, b_unit) if b_connector in ("", c.id)]
    best = (a_connector or (ca[0] if ca else ""), b_connector or (cb[0] if cb else ""))
    found = 0
    for x in ca:
        for y in cb:
            try:
                n = len(propose_pairs(project, x, y).pairs)
            except EditError:
                continue
            if n > found:
                best, found = (x, y), n
    return best


@dataclass(frozen=True)
class QuickLink:
    """What `plan_quick_link` decided: the operations (one undo step), the new link and the two
    connectors, how many pairs it has, how the pairs were found (`by`: "signals", "numbers" or
    "none") and the connectors that were added because a device had none."""

    ops: list[Op]
    link_id: str
    a_connector: str
    b_connector: str
    pairs: int
    by: str
    added_connectors: tuple[str, ...]


def plan_quick_link(
    project: Project, a_unit: str, b_unit: str, a_connector: str = "", b_connector: str = ""
) -> QuickLink:
    """Everything a one-click connection does, with no question: a device that has no box connector
    gets a starter connector (`first_connector.default_connector_part`), the two connectors are the
    pair the signal names fit best, the pairs are the proposal by signal name, else by pin number,
    else none, and the link is added. A link with no pair is a valid connection (the devices are
    joined; a person pairs the pins later). Returns the operations of ONE undo step or raises
    `EditError` with the reason."""
    from .pairing import pair_by_number

    _writable(project)
    for uid in (a_unit, b_unit):
        if uid not in project.units:
            raise EditError(f"Device '{uid}' does not exist.")
    if a_unit == b_unit:
        raise EditError(f"{a_unit} and {b_unit} are the same device. A link joins two devices.")
    first: list[Op] = []
    added: list[str] = []
    base = project
    ends = {a_unit: a_connector, b_unit: b_connector}
    for uid in (a_unit, b_unit):
        if ends[uid] or unit_connectors(base, uid):
            continue
        part = default_connector_part(base)
        if part is None:
            raise EditError("The library has no connector to give the device. Add a connector part first.")  # fmt: skip
        ops, cid = ops_add_connector(base, uid, part_id=part)
        first += ops
        added.append(cid)
        ends[uid] = cid
        base = clone_with(base, ops)
    best = best_connectors(base, a_unit, ends[a_unit], b_unit, ends[b_unit])
    if not best[0] or not best[1]:
        raise EditError("A device has no connector to join. Add a connector to it first.")
    # the best pair first; when it cannot be linked (a cable plug of a harness is on it, say) the
    # other connector pairs of the two devices, unless the person named the connectors
    candidates = [best]
    if not (ends[a_unit] and ends[b_unit]):
        ca = [c.id for c in unit_connectors(base, a_unit) if ends[a_unit] in ("", c.id)]
        cb = [c.id for c in unit_connectors(base, b_unit) if ends[b_unit] in ("", c.id)]
        candidates += [(x, y) for x in ca for y in cb if (x, y) != best]
    refused: EditError | None = None
    for a_connector, b_connector in candidates:
        try:
            pairs = list(propose_pairs(base, a_connector, b_connector).pairs)
            by = "signals"
            if not pairs:
                pairs = list(pair_by_number(base, a_connector, b_connector).pairs)
                by = "numbers" if pairs else "none"
            ops, lid = plan_add_link(base, a_connector, b_connector, pairs)
        except EditError as exc:
            refused = refused or exc
            continue
        break
    else:
        raise refused or EditError("These devices cannot be joined.")
    return QuickLink([*first, *ops], lid, a_connector, b_connector, len(pairs), by, tuple(added))


def plan_move_link_end(
    project: Project, link_id: str, end: str, connector_id: str = "", unit_id: str = ""
) -> tuple[list[Op], str]:
    """Ops that plug one end of a link into another connector (a cable end picked up on the diagram
    and put down on another port), and the connector that end now has. `end` is "a" or "b". Name
    the connector, or only its device (`unit_id`): the connector is then the one of that device
    that the signal names pair best with the other end, and the next one when that cannot be
    linked. The link keeps its ID, name and note; its pairs are worked out again for the two
    connectors it now joins (by signal name, else by pin number, else none: a connection with no
    pair is valid), without counting the pins the link holds now. Refused, with the reason, when a
    harness was made from the link, the link is locked, both ends would be on one device, or a
    cable plug of a harness sits on the new connector."""
    from .pairing import pair_by_number

    _writable(project)
    link = _known_link(project, link_id)
    _unlocked(project, link_id)
    if end not in ("a", "b"):
        raise EditError("An end of a connection is 'a' or 'b'.")
    if link.harness_id and link.harness_id in project.harnesses:
        raise EditError(
            f"A harness ({link.harness_id}) was made from link {link_id}. Delete that harness "
            "first, or make a new connection."
        )
    moving, fixed = (
        (link.a_connector, link.b_connector) if end == "a" else (link.b_connector, link.a_connector)
    )
    if connector_id:
        candidates = [connector_id]
    elif unit_id in project.units:
        fixed_conn = project.connectors.get(fixed)
        best = best_connectors(
            project, unit_id, "", (fixed_conn.unit_id if fixed_conn else "") or "", fixed
        )[0]
        candidates = [best] if best else []
        candidates += [c.id for c in unit_connectors(project, unit_id) if c.id != best]
        if not candidates:
            raise EditError(f"{unit_id} has no connector yet. Add a connector to it first.")
    else:
        raise EditError("Name the connector or the device to plug the end into.")
    if candidates[0] == moving:
        return [], moving
    base = clone_with(
        project, [Delete("links", link_id)]
    )  # (its own pins are free for the new pairs)
    refused: EditError | None = None
    for new in candidates:
        a_id, b_id = (new, fixed) if end == "a" else (fixed, new)
        try:
            pairs = list(propose_pairs(base, a_id, b_id).pairs) or list(
                pair_by_number(base, a_id, b_id).pairs
            )
            plan_add_link(base, a_id, b_id, pairs, link.name, link_id=link_id)  # (the checks)
        except EditError as exc:
            refused = refused or exc
            continue
        moved = evolve(link, a_connector=a_id, b_connector=b_id, pairs=pairs)
        return [Put("links", moved)], new
    raise refused or EditError("This end cannot be plugged in there.")


def plan_set_pairs(project: Project, link_id: str, pairs: Iterable[PairLike]) -> list[Op]:
    """Ops that replace the pairing of a link. Refused when the harness made from the link is
    released. (A harness already made from the link is not changed; edit its wires there.)"""
    _writable(project)
    link = _known_link(project, link_id)
    _unlocked(project, link_id)
    a, b = _two_devices(project, link.a_connector, link.b_connector)
    chosen = _as_pairs(pairs)
    _check_pairs(project, a, b, chosen, link_id)
    if chosen == link.pairs:
        return []
    return [Put("links", evolve(link, pairs=chosen))]


def plan_rename_link(project: Project, link_id: str, name: str) -> list[Op]:
    """Ops that set the label of a link (empty clears it)."""
    _writable(project)
    link = _known_link(project, link_id)
    _unlocked(project, link_id)
    label = _label(name)
    return [] if label == link.name else [Put("links", evolve(link, name=label))]


def plan_delete_link(project: Project, link_id: str) -> list[Op]:
    """Ops that delete a link. The harness made from it stays (it belongs to its owner now).
    Refused when that harness is released."""
    _writable(project)
    _known_link(project, link_id)
    _unlocked(project, link_id)
    return [Delete("links", link_id)]


def plan_set_roles(project: Project, roles: Mapping[tuple[str, str], str]) -> list[Op]:
    """Ops that give pins a role, `{(connector, pin): role}` ("" takes it from the signal name
    again). Each pin is planned on a copy that has the earlier ones, so several pins of one
    connector make one change each without undoing one another. Pins that already have the role
    make no op."""
    scratch = clone_with(project, [])
    out: list[Op] = []
    for (cid, pid), role in sorted(roles.items(), key=lambda kv: (kv[0][0], natural_key(kv[0][1]))):
        ops = ops_set_pin(scratch, cid, pid, role=role)
        apply_ops(scratch, ops)
        out.extend(ops)
    return out


def _wire_signal(a: Pin, b: Pin) -> str | None:
    """The signal of a wire between two pins, written as Generate writes it: one name when both
    pins have it, "TX+/RX+" when they differ, the one that is there when only one has a name."""
    x = (a.signal or "").strip()
    y = (b.signal or "").strip()
    if x and y and x != y:
        return f"{x}/{y}"[:200]
    return x or y or None


# ---- junctions and parallel pairs (format 5, part C of the design of 5.0.0, section 6.1) --------


@dataclass(frozen=True)
class LinkNet:
    """The pins that some pairs of a link join: the pins of the first connector (`a_pins`) and of
    the second (`b_pins`), each in the order the pairs first name them, and those pairs in their
    order. A net of one pin on each side is a pair (two or more of its pairs are parallel wires);
    a net of more pins is a **junction**: the harness made from the link joins it in a splice."""

    a_pins: tuple[str, ...]
    b_pins: tuple[str, ...]
    pairs: tuple[PinPair, ...]

    @property
    def is_junction(self) -> bool:
        return len(self.a_pins) + len(self.b_pins) > 2


def link_nets(pairs: Sequence[PinPair]) -> list[LinkNet]:
    """The nets of the pairs of a link, in the order of their first pair: two pairs are in one
    net when they share a pin of the first connector or of the second."""
    parent: dict[tuple[str, str], tuple[str, str]] = {}

    def find(x: tuple[str, str]) -> tuple[str, str]:
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for pair in pairs:
        x, y = find(("a", pair.a_pin)), find(("b", pair.b_pin))
        if x != y:
            parent[y] = x
    order: list[tuple[str, str]] = []
    a_pins: dict[tuple[str, str], list[str]] = {}
    b_pins: dict[tuple[str, str], list[str]] = {}
    members: dict[tuple[str, str], list[PinPair]] = {}
    for pair in pairs:
        root = find(("a", pair.a_pin))
        if root not in members:
            order.append(root)
        members.setdefault(root, []).append(pair)
        for pins, pid in ((a_pins.setdefault(root, []), pair.a_pin), (b_pins.setdefault(root, []), pair.b_pin)):  # fmt: skip
            if pid not in pins:
                pins.append(pid)
    return [LinkNet(tuple(a_pins[r]), tuple(b_pins[r]), tuple(members[r])) for r in order]


def link_junctions(link: Link) -> list[LinkNet]:
    """The junctions of a link (nets of more than two pins), in the order of their first pair."""
    return [n for n in link_nets(link.pairs) if n.is_junction]


def _pins_of(pins: Sequence[str], connector_id: str) -> str:
    """`pin 1 of OBC1-J01`, `pins 1, 2 and 3 of OBC1-J01`."""
    return f"{'pin' if len(pins) == 1 else 'pins'} {_and(list(pins))} of {connector_id}"


def _junction_sides(net: LinkNet, a_id: str, b_id: str) -> tuple[tuple[str, ...], str, tuple[str, ...], str]:  # fmt: skip
    """The side of the junction named first (the one with fewer pins, the first connector on a tie)
    and the other: (its pins, its connector, the other's pins, the other connector)."""
    if len(net.b_pins) < len(net.a_pins):
        return net.b_pins, b_id, net.a_pins, a_id
    return net.a_pins, a_id, net.b_pins, b_id


def junction_text(net: LinkNet, a_id: str, b_id: str) -> str:
    """The info `link_junction`: *Pin 1 of PCDU1-J01 is joined to pins 1, 2 and 3 of OBC1-J01 (a
    junction); the harness made from the link joins them in a splice.*"""
    first, first_id, other, other_id = _junction_sides(net, a_id, b_id)
    verb = "is" if len(first) == 1 else "are"
    head = _pins_of(first, first_id)
    return (
        f"{head[0].upper()}{head[1:]} {verb} joined to {_pins_of(other, other_id)} (a junction); "
        "the harness made from the link joins them in a splice."
    )


def junction_problem(net: LinkNet, a_id: str, b_id: str, link_id: str) -> tuple[str, str] | None:
    """Why no harness can be made from a junction, and the pin it is about ("CONNECTOR.PIN"), or
    None. A splice joins every pin of a junction to every other, so the link must pair each pin of
    one side with every pin of the other, and once: a pair that is missing would be joined all the
    same, and a pair given twice would ask for two wires that a splice does not make."""
    have = {(p.a_pin, p.b_pin) for p in net.pairs}
    for x in net.a_pins:
        for y in net.b_pins:
            if (x, y) not in have:
                return (
                    f"Link {link_id} joins {_pins_of(net.a_pins, a_id)} and {_pins_of(net.b_pins, b_id)} "
                    f"in one junction, but does not pair pin {x} of {a_id} with pin {y} of {b_id}. A "
                    "junction pairs each of its pins with every pin of the other side: add that "
                    "pair, or keep one pair for each pin.",
                    _pin_ref(a_id, x),
                )  # fmt: skip
    seen: set[tuple[str, str]] = set()
    for p in net.pairs:
        if (p.a_pin, p.b_pin) in seen:
            return (
                f"Link {link_id} pairs pin {p.a_pin} of {a_id} with pin {p.b_pin} of {b_id} twice "
                "inside a junction, but the harness takes one wire from each pin of a junction to "
                "its splice. Keep one pair.",
                _pin_ref(a_id, p.a_pin),
            )
        seen.add((p.a_pin, p.b_pin))
    return None


def _splice_needed(net: LinkNet, a_id: str, b_id: str, link_id: str) -> str:
    first, first_id, other, other_id = _junction_sides(net, a_id, b_id)
    return (
        f"Link {link_id} joins {_pins_of(first, first_id)} to {len(other)} pins of {other_id}. "
        "Choose a splice part (category splice) for the joint; the harness gets one splice for "
        "each junction."
    )


def _pin_signal(pin: Pin) -> str | None:
    return (pin.signal or "").strip() or None


def _junction_ends(
    scratch: Project,
    hid: str,
    link: Link,
    nets: Sequence[LinkNet],
    part_id: str,
    cable_a: str,
    cable_b: str,
    pins_a: Mapping[str, Pin],
    pins_b: Mapping[str, Pin],
) -> list[tuple[str, str, str, str, str | None]]:
    """The wires of a link with a junction, in the order of its pairs, after a splice for each
    junction was added to `scratch` (the harness being made, which no link names yet, so a splice
    may be placed): a pair outside a junction gives a wire between its pins, as before; a junction,
    where its first pair stands, a wire from each of its pins of the first connector to node 1 of
    its splice, then one from the node to each of its pins of the second, each with the signal of
    its pin."""
    from .splices import plan_add_splice  # (splices builds on wires)

    splice_of: dict[int, str] = {}
    for k, net in enumerate(nets):
        if net.is_junction:
            ops, sid = plan_add_splice(scratch, hid, part_id)
            apply_ops(scratch, ops)
            splice_of[k] = sid
    net_of = {id(pair): k for k, net in enumerate(nets) for pair in net.pairs}
    done: set[int] = set()
    ends: list[tuple[str, str, str, str, str | None]] = []
    for pair in link.pairs:
        k = net_of[id(pair)]
        if k not in splice_of:
            ends.append((cable_a, pair.a_pin, cable_b, pair.b_pin, _wire_signal(pins_a[pair.a_pin], pins_b[pair.b_pin])))  # fmt: skip
            continue
        if k in done:
            continue
        done.add(k)
        sid = splice_of[k]
        ends += [(cable_a, x, sid, "1", _pin_signal(pins_a[x])) for x in nets[k].a_pins]
        ends += [(sid, "1", cable_b, y, _pin_signal(pins_b[y])) for y in nets[k].b_pins]
    return ends


def plan_create_harness(
    project: Project, link_id: str, splice_part: str | None = None
) -> tuple[list[Op], str]:
    """Ops that make a harness, which a person owns (`generated` is False, so Generate leaves it
    alone), from a link, and its ID: a cable connector that mates with each device connector (as
    `manual_harness.plan_add_connector` makes them), one wire drawn by hand for each pair with the
    signal of the pins, and the link now names the harness. No length, gauge or colour is set;
    they stay pending, as for any wire a person draws. One undo step. Refused when the link has
    no pairs, has a harness already, does not pass its review for a missing connector or pin, or when
    a device connector of the link has a cable plug of another harness on it, or a paired pin is
    allocated to an interface. Done in one pass: the review reads the links once and the wires are
    added together, so a link of 1,000 pairs takes seconds less than one wire after the other.

    Format 5 (section 6.2 of the design of 5.0.0): a parallel pair gives a wire for each time it is
    given. A link with a junction needs `splice_part` (a part of category `splice`; refused
    without one): each junction gets a splice of that part (`W003-X1`, `W003-X2` … in the order of
    the junctions), and a wire from each pin of the junction to its node 1 with the signal of that
    pin, the wires of a junction where its first pair stands. The part is the person's choice; it
    is not read for a link without a junction."""
    _writable(project)
    link = _known_link(project, link_id)
    if link.harness_id:
        raise EditError(
            f"Link {link_id} has the harness {link.harness_id} already. "
            "Open that harness, or delete it first to make another."
        )
    if not link.pairs:
        raise EditError(f"Link {link_id} has no pairs yet. Pair the pins first.")
    for f in check_link(project, link):
        if f.code in ("link_dangling", "link_pin_reused"):
            raise EditError(f.message)
    a, b = _two_devices(project, link.a_connector, link.b_connector)
    _refuse_if_built(project, a, b, link.pairs)
    nets = link_nets(link.pairs)
    junctions = [n for n in nets if n.is_junction]
    if junctions and splice_part is None:
        raise EditError(_splice_needed(junctions[0], a.id, b.id, link_id))
    if junctions:
        from .splices import splice_part as known_splice_part  # (splices builds on wires)

        known_splice_part(project, splice_part or "")
    title = link.name or f"{a.unit_id} to {b.unit_id}"
    names = {h.name.casefold() for h in project.harnesses.values()}
    unique, n = title, 1
    while unique.casefold() in names:
        n += 1
        unique = f"{title} ({link_id})" if n == 2 else f"{title} ({link_id}-{n - 1})"
    scratch = clone_with(project, [])  # each step is planned on a copy that has the previous ones
    ops, hid = plan_new_harness(scratch, unique)
    apply_ops(scratch, ops)
    cable: dict[str, str] = {}
    for box in (a, b):
        ops, cid = plan_add_connector(scratch, hid, mates_with=box.id)
        apply_ops(scratch, ops)
        cable[box.id] = cid
    pins_a = {p.id: p for p in a.pins}
    pins_b = {p.id: p for p in b.pins}
    if not junctions:
        ends = [
            (
                cable[a.id],
                pair.a_pin,
                cable[b.id],
                pair.b_pin,
                _wire_signal(pins_a[pair.a_pin], pins_b[pair.b_pin]),
            )
            for pair in link.pairs
        ]
    else:
        ends = _junction_ends(scratch, hid, link, nets, splice_part or "", cable[a.id], cable[b.id], pins_a, pins_b)  # fmt: skip
    ops = plan_add_wires(scratch, hid, ends)  # all the wires in one pass, IDs one after the other
    apply_ops(scratch, ops)
    return [
        Put("harnesses", scratch.harnesses[hid]),
        Put("links", evolve(link, harness_id=hid)),
    ], hid


@dataclass(frozen=True)
class LinkEnd:
    """One end of a link for the diagram: the device connector, its name, its number of pins and how
    many of them the link pairs."""

    connector_id: str
    name: str
    pins: int
    used: int


def link_ends(project: Project, link: Link) -> tuple[LinkEnd, LinkEnd]:
    """The two ends of a link, A then B (display only). A connector that is gone shows its ID and
    no pins."""

    def end(connector_id: str, pins_used: set[str]) -> LinkEnd:
        c = project.connectors.get(connector_id)
        if c is None:
            return LinkEnd(connector_id, connector_id, 0, 0)
        return LinkEnd(connector_id, c.name, len(c.pins), len(pins_used & {p.id for p in c.pins}))

    return (
        end(link.a_connector, {p.a_pin for p in link.pairs}),
        end(link.b_connector, {p.b_pin for p in link.pairs}),
    )


def link_path(project: Project, link: Link) -> list[str]:
    """The way a link runs once a harness was made from it: the connector of the first device, the
    cable connector that plugs into it, the cable connector at the other end, the connector of the
    second device. Empty while no harness exists. A cable connector that is not found (it was
    deleted) is left out; the result keeps the order."""
    h = project.harnesses.get(link.harness_id or "")
    if h is None:
        return []
    path = [link.a_connector]
    for box in (link.a_connector, link.b_connector):
        cable = next((c.id for c in h.connectors if c.mates_with == box), None)
        if cable is not None:
            path.append(cable)
    path.append(link.b_connector)
    return path


# ---- what a link carries (display only) --------------------------------------------------------


@dataclass(frozen=True)
class DerivedInterface:
    """A group of the pairs of one link that belong to one interface type, for display. Never
    stored. `label` reads like "CAN, 2 wires". When several types fit equally (RS-422 and Ethernet
    have the same signals) `type_id` is the first by ID and `alternatives` lists all of them; a
    group no type explains has an empty `type_id`."""

    link_id: str
    type_id: str
    label: str
    pairs: tuple[PinPair, ...]
    alternatives: tuple[str, ...] = ()


def _wires(n: int) -> str:
    return f"{n} wire{'s' if n != 1 else ''}"


def derived_interfaces(project: Project) -> list[DerivedInterface]:
    """For each link, its pairs grouped by the interface type whose signals contain the signals of
    the pins. A type is taken for the pairs it explains most of (ties go to the type with fewer signals,
    then to the first by ID); types that explain exactly the same pairs are named in the label. Sorted by link, then by group."""
    out: list[DerivedInterface] = []
    for link in sorted(project.links.values(), key=lambda x: x.id):
        a = project.connectors.get(link.a_connector)
        b = project.connectors.get(link.b_connector)
        if a is None or b is None:
            continue
        pa = {p.id: p for p in a.pins}
        pb = {p.id: p for p in b.pins}
        remaining = [p for p in link.pairs if p.a_pin in pa and p.b_pin in pb]
        fits: dict[int, set[str]] = {}
        for k, pair in enumerate(remaining):
            sa, sb = pa[pair.a_pin].signal, pb[pair.b_pin].signal
            fits[k] = {
                t.id
                for t in project.interface_types.values()
                if sa and sb and {sa, sb} <= {s.name for s in t.signals}
            }
        todo = set(fits)
        while True:
            count: dict[str, int] = defaultdict(int)
            for k in todo:
                for tid in fits[k]:
                    count[tid] += 1
            if not count:
                break

            def size(tid: str) -> int:
                return len(project.interface_types[tid].signals)

            first = min(count, key=lambda tid: (-count[tid], size(tid), tid))
            members = [k for k in sorted(todo) if first in fits[k]]
            chosen = sorted(  # types that explain exactly the same pairs and are as small
                tid
                for tid in count
                if size(tid) == size(first)
                and [k for k in sorted(todo) if tid in fits[k]] == members
            )
            names = " or ".join(project.interface_types[t].name for t in chosen)
            out.append(
                DerivedInterface(
                    link.id,
                    chosen[0],
                    f"{names}, {_wires(len(members))}",
                    tuple(remaining[k] for k in members),
                    tuple(chosen),
                )
            )
            todo -= set(members)
        if todo:
            rest = [remaining[k] for k in sorted(todo)]
            out.append(
                DerivedInterface(
                    link.id, "", f"No interface type, {_wires(len(rest))}", tuple(rest)
                )
            )
    return out


# ---- the review --------------------------------------------------------------------------------


@dataclass(frozen=True)
class LinkFinding:
    """One thing the review of a link found. `pin` is "CONNECTOR.PIN" when it is about one pin."""

    code: str
    severity: Severity
    message: str
    link_id: str
    pin: str | None = None


def _words(direction: str) -> str:
    return "an output" if direction == "out" else "an input"


def _is_power_loop(
    project: Project, powered: Sequence[PinPair], pa: Mapping[str, Pin], pb: Mapping[str, Pin]
) -> bool:
    """True when the power pairs of a link are a two-wire loop that carries its own return: both
    signals of an interface type of the power category that has no RTN or GND (a heater pair,
    HTR+ and HTR-) are paired, at both ends. Such a pair needs no extra return pin."""
    names_a = {_name(pa[p.a_pin].signal) for p in powered}
    names_b = {_name(pb[p.b_pin].signal) for p in powered}
    for t in project.interface_types.values():
        sig = {_name(s.name) for s in t.signals}
        if (
            t.category == "power"
            and len(sig) >= 2
            and not sig & {"rtn", "gnd"}
            and sig <= names_a
            and sig <= names_b
        ):
            return True
    return False


@dataclass(frozen=True)
class _Review:
    """What the review of any link needs, worked out once for all of them: the interface types by
    signal name, the project's table of counterpart words, the links that pair each pin, and the
    device IDs a pin name is read against when `naming.far_device_names` is on (4.4.0, design
    section 4.2; empty with the setting off, so the names are read as in 4.3.0)."""

    types: dict[str, list[InterfaceType]]
    table: Counterparts
    owners: LinkPins
    units: tuple[str, ...] = ()


def _review_of(project: Project, connectors: Collection[str] | None) -> _Review:
    return _Review(
        _signal_index(project),
        counterparts_of(project),
        link_pin_index(project, connectors),
        unit_ids(project) if far_device_names_on(project) else (),
    )


def check_link(project: Project, link: Link) -> list[LinkFinding]:
    """Review a link without changing anything. The codes:
    `link_dangling` (error: a connector or pin of the link is gone), `link_pin_reused` (error: a pin
    in two links, or a junction no harness can be made from: a pair of it missing or given twice),
    `link_junction` (info, format 5: a pin joined to several pins, which the harness made from the
    link joins in a splice), `link_direction_conflict` (error: output against output, or
    input against input), `link_signal_mismatch` (warning: the names on a pair differ and are not
    the two ends of one line), `link_pin_unpaired` (warning: a pin with a signal that no pair of
    this link or of another link uses), `link_power_without_return` (warning: a power pair and no
    return pair on the link; a heater pair, HTR+ and HTR-, is a two-wire loop and has its own
    return). A pin with the role "spare" is never reported as unpaired. The directions a person set on
    pins (`Pin.direction`) decide `link_direction_conflict` before the interface types do, and
    two pins that both have one are not warned about for equal transmit or receive names."""
    return _check_link(project, link, _review_of(project, {link.a_connector, link.b_connector}))


def _check_link(project: Project, link: Link, review: _Review) -> list[LinkFinding]:
    out: list[LinkFinding] = []
    lid = link.id
    ends = [
        (project.connectors.get(link.a_connector), link.a_connector),
        (project.connectors.get(link.b_connector), link.b_connector),
    ]
    for conn, cid in ends:
        if conn is None or conn.role != "box":
            out.append(LinkFinding("link_dangling", "error", f"Link {lid} joins connector {cid}, which no longer exists. Delete the link, or make it again with another connector.", lid, cid))  # fmt: skip
    a, b = ends[0][0], ends[1][0]
    if a is None or b is None:
        return out
    pa = {p.id: p for p in a.pins}
    pb = {p.id: p for p in b.pins}
    index, table = review.types, review.table
    units = review.units if a.unit_id and b.unit_id and a.unit_id != b.unit_id else ()
    seen_a: set[str] = set()
    seen_b: set[str] = set()
    other_a = _taken(review.owners, a.id, lid)
    other_b = _taken(review.owners, b.id, lid)
    good: list[PinPair] = []
    for pair in link.pairs:
        missing = False
        for conn, pid, known in ((a, pair.a_pin, pa), (b, pair.b_pin, pb)):
            if pid not in known:
                missing = True
                out.append(LinkFinding("link_dangling", "error", f"Link {lid} pairs pin {pid} of {conn.id}, but that pin no longer exists. Change the pairing of the link.", lid, _pin_ref(conn.id, pid)))  # fmt: skip
        for conn, pid, seen, other in (
            (a, pair.a_pin, seen_a, other_a),
            (b, pair.b_pin, seen_b, other_b),
        ):
            if pid in seen:
                continue  # a junction or a parallel pair (format 5): judged by its net below
            if pid in other:
                out.append(LinkFinding("link_pin_reused", "error", f"Pin {pid} of {conn.id} is paired in link {other[pid]} and in link {lid}. Keep it in one link.", lid, _pin_ref(conn.id, pid)))  # fmt: skip
            seen.add(pid)
        if not missing:
            good.append(pair)
    for net in link_nets(good):
        if not net.is_junction:
            continue  # one pair, or parallel pairs between the same two pins: one wire each
        if problem := junction_problem(net, a.id, b.id, lid):
            out.append(LinkFinding("link_pin_reused", "error", problem[0], lid, problem[1]))
        else:
            first, first_id = _junction_sides(net, a.id, b.id)[:2]
            out.append(LinkFinding("link_junction", "info", junction_text(net, a.id, b.id), lid, _pin_ref(first_id, first[0])))  # fmt: skip
    for pair in good:
        x, y = pa[pair.a_pin], pb[pair.b_pin]
        where = f"pin {x.id} of {a.id} with pin {y.id} of {b.id}"
        # the names as the pairing reads them (section 4.2): the pins themselves with the setting off
        rx, ry = _read(x, a.unit_id or "", b.unit_id or "", units), _read(y, b.unit_id or "", a.unit_id or "", units)  # fmt: skip
        thirds = [(p, r, far, ref) for p, r, far, ref in ((x, rx, b, _pin_ref(a.id, x.id)), (y, ry, a, _pin_ref(b.id, y.id))) if not r.offered]  # fmt: skip
        if bool(x.signal) != bool(y.signal):
            which = (x, a) if not x.signal else (y, b)
            named = x if x.signal else y
            out.append(LinkFinding("link_signal_mismatch", "warning", f"Link {lid} pairs {where}, but pin {which[0].id} of {which[1].id} has no signal while the other is named {named.signal}. Name the pin, or change the pairing.", lid, _pin_ref(a.id, x.id)))  # fmt: skip
        elif thirds:
            for p, r, far, ref in thirds:
                out.append(LinkFinding("link_signal_mismatch", "warning", f"Link {lid} pairs {where}, but {p.signal} names unit {r.third}, not {far.unit_id}. Pair it in a link to {r.third}, or rename the pin.", lid, ref))  # fmt: skip
        elif (
            x.signal
            and y.signal
            and not name_relation(x.signal, y.signal, table)
            and not (units and name_relation(rx.compare, ry.compare, table))
        ):
            out.append(LinkFinding("link_signal_mismatch", "warning", f"Link {lid} pairs {where}, but their signals differ ({x.signal} and {y.signal}). Check the pairing, or rename a signal.", lid, _pin_ref(a.id, x.id)))  # fmt: skip
        dx, dy = _direction(project, a, x, index), _direction(project, b, y, index)
        side = _pair_side(x, y, table)
        if units and not side and not thirds:
            side = _pair_side(_as_read(x, rx), _as_read(y, ry), table)
        if side and not _conflict(dx, dy):
            said = f"both are named {x.signal}" if _name(x.signal) == _name(y.signal) else f"{x.signal} and {y.signal} both read as {rx.compare}"  # fmt: skip
            out.append(LinkFinding("link_signal_mismatch", "warning", f"Link {lid} pairs {where}, and {said}, which looks like {side} to {side}. A transmit pin should meet a receive pin. Check the pairing, or the names.", lid, _pin_ref(a.id, x.id)))  # fmt: skip
        if why := _conflict(dx, dy):
            fight = (
                "Two outputs drive against each other."
                if dx == "out"
                else "Nothing drives the pair."
            )
            weight: Severity = "error" if x.direction and y.direction else "warning"  # 5.4.0, 7.3
            out.append(LinkFinding("link_direction_conflict", weight, f"Link {lid} pairs {where}, and {why} ({x.signal} is {_words(dx)}, {y.signal} is {_words(dy)}). {fight} Pair the pin with one that fits, or correct the signal.", lid, _pin_ref(a.id, x.id)))  # fmt: skip
    in_pair_a = {p.a_pin for p in good}
    in_pair_b = {p.b_pin for p in good}
    for conn, known, paired, other in (
        (a, pa, in_pair_a, other_a),
        (b, pb, in_pair_b, other_b),
    ):
        for pid in sorted(known, key=natural_key):
            pin = known[pid]
            if (
                pin.signal
                and pid not in paired
                and pid not in other
                and effective_role(pin, project, conn, index) != "spare"
            ):
                far = b if conn is a else a
                if units and (r := _read(pin, conn.unit_id or "", far.unit_id or "", units)).third:
                    out.append(LinkFinding("link_pin_unpaired", "warning", f"Pin {pid} of {conn.id} is named {pin.signal} (unit {r.third}) but no link pairs it. Link {conn.id} to a connector of {r.third}, or set its role to Spare if it is not used.", lid, _pin_ref(conn.id, pid)))  # fmt: skip
                    continue
                out.append(LinkFinding("link_pin_unpaired", "warning", f"Pin {pid} of {conn.id} is named {pin.signal} but is not paired in link {lid}. Pair it with a pin of {far.id}, or set its role to Spare if it is not used.", lid, _pin_ref(conn.id, pid)))  # fmt: skip
    roles = [
        {
            effective_role(pa[p.a_pin], project, a, index),
            effective_role(pb[p.b_pin], project, b, index),
        }
        for p in good
    ]
    powered = [p for p, r in zip(good, roles, strict=True) if "power" in r]
    if (
        powered
        and not any("return" in r for r in roles)
        and not _is_power_loop(project, powered, pa, pb)
    ):
        shown = ", ".join(f"{p.a_pin}-{p.b_pin}" for p in powered[:4])
        out.append(LinkFinding("link_power_without_return", "warning", f"Link {lid} pairs power (pins {shown}) but no return. Pair the return pin (RTN), or set the role of the return pin to Return.", lid, _pin_ref(a.id, powered[0].a_pin)))  # fmt: skip
    return out


def check_links(project: Project) -> list[LinkFinding]:
    """The review of every link, by link ID (the interface types, the counterpart table and the
    pins the links pair are worked out once, not for each link)."""
    if not project.links:
        return []
    review = _review_of(project, None)
    return [f for x in sorted(project.links.values(), key=lambda x: x.id) for f in _check_link(project, x, review)]  # fmt: skip


__all__ = [
    "DerivedInterface",
    "QuickLink",
    "LinkEnd",
    "LinkFinding",
    "LinkNet",
    "Proposal",
    "best_connectors",
    "check_link",
    "check_links",
    "counterparts_of",
    "derived_interfaces",
    "effective_role",
    "far_device_names_on",
    "junction_problem",
    "junction_text",
    "link_caption",
    "link_ends",
    "link_junctions",
    "link_nets",
    "link_pin_index",
    "link_path",
    "links_of_connector",
    "name_relation",
    "natural_key",
    "pins_in_links",
    "plan_add_link",
    "plan_create_harness",
    "plan_delete_link",
    "plan_quick_link",
    "plan_rename_link",
    "plan_set_pairs",
    "plan_set_roles",
    "propose_pairs",
]
