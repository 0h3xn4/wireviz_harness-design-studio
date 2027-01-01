# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The interfaces between the devices of a folder of harnesses (`wires --project DIR`, R16).

Two levels, both read only:

- **Interfaces** (`interface_rows`), the view of a systems engineer: one row for each pair of
  devices and interface name, with the box connectors of each device, the harnesses that carry it
  and the number of connector pairs ("OBC J2, Payload P1, RS422 data nominal, W101.yml, 1").
  The name is the sidecar `interface` of the connectors at the two ends, `not given` when
  neither names one. A link that ends at an inline connector gives a row whose second device is
  `inline, not traced`, unless the inline connector is one half of a matched pair (`hds.inline`,
  sidecar `mates_harness`, roadmap R31): the link is then followed into the next harness, and
  the row names the far device, with all the harnesses of the chain. A link through a splice or
  joint names it (`W101.yml via SJ1`); a device joined to itself through a joint gives no row
  (R104 TPL-19).
- **Devices** (`device_pins`), the box pins for AIT: for each pin of a box connector that a wire
  reaches (the rows of `hds.connection_list`), what the box exposes on that pin and where the pin
  goes:

- the device, the box connector and the pin;
- the signal (as the connection list), and the sidecar data of the pin: `direction`, `level`,
  `current_a`, `function`;
- the interface data of the harness connector that mates the box connector: `interface`,
  `icd_doc`, `icd_version`;
- the harness, its connector and the wires on the pin;
- the far ends: each other pin of the net in the same harness (also through a splice or a joint:
  then only the pins on the other end of the harness, `hds.harness_sides`, with the joints passed,
  `... via SJ1`; `hds.connection_list.far_pins`). A far end on a box connector is traced to
  **device : box connector : pin**. A far end on a matched inline connector is followed through the
  next harness to the pins there (`... via W011.yml`). Any other far end is the pin of a harness
  connector that mates no box, for example an inline connector without a matched pair: it is marked
  `inline, not traced`, so the gap shows.

`box_links` gives the box-to-box links of the same nets (one for each pair of box pins that a net
joins), for the project checks that compare boxes. Everything here is a read-only view built from
`hds.adapter` views: no device model is stored, and no harness file or sidecar is written. The
tables are written as the sheets *Interfaces* and *Devices* of the project `.ods` (after the sheet
*Connections* of the connection list, which stays as it is) and as JSON (`hds-interfaces`, schema
in `hds.schema`). The bench sheets *Mate* and *Chain test* (`hds.mate_sheet`, roadmap R52) follow
them in the `.ods`; the JSON does not hold them. The sheet *Free pins* (`hds.free_pins`, roadmap
R154: the pins of each box connector that no wire reaches) comes last, and the JSON holds it as
`free_pins`."""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from hds.adapter import HarnessView
from hds.connection_list import COLUMNS as CONNECTION_COLUMNS
from hds.connection_list import SUFFIXES as CONNECTION_SUFFIXES
from hds.connection_list import WIDTHS as CONNECTION_WIDTHS
from hds.connection_list import (
    ChainCache,
    ConnectionList,
    NetsCache,
    ProjectError,
    ProjectNets,
    connection_list,
    far_pins,
    load_views,
    pin_signal,
    write_connection_list,
)
from hds.files import atomic_write, atomic_write_bytes
from hds.free_pins import FreePins, block_names, free_pins, free_pins_sheet
from hds.mate_sheet import (
    ChainRow,
    MateRow,
    box_pin_lists,
    chain_rows,
    chain_sheet,
    mate_rows,
    mate_sheet,
)
from hds.meta import interface_text
from hds.ods import TO_FILL, Sheet, table_sheet, tables_ods
from hds.pin_rows import natural_key
from hds.schema import INTERFACES_FORMAT, INTERFACES_VERSION

DEVICE_COLUMNS = (
    "Device",
    "Box connector",
    "Pin",
    "Signal",
    "Direction",
    "Level",
    "Current (A)",
    "Function",
    "Interface",
    "ICD document",
    "ICD version",
    "Harness",
    "Connector",
    "Wire",
    "Far end",
)
DEVICE_WIDTHS: tuple[float, ...] = (30.0, 22.0, 12.0, 28.0, 18.0, 16.0, 16.0, 30.0)
DEVICE_WIDTHS += (24.0, 26.0, 16.0, 28.0, 20.0, 24.0, 70.0)  # mm, in the .ods
INTERFACE_COLUMNS = (
    "Device A",
    "Connectors of A",
    "Device B",
    "Connectors of B",
    "Interface",
    "Harnesses",
    "Count",
)
INTERFACE_WIDTHS: tuple[float, ...] = (35.0, 30.0, 35.0, 30.0, 50.0, 50.0, 14.0)  # mm
SUFFIXES = (*CONNECTION_SUFFIXES, ".json")
INLINE = "inline, not traced"
NOT_GIVEN = "not given"  # an interface that no sidecar names


@dataclass(frozen=True)
class FarEnd:
    """The other end of a box pin in its harness: a box pin (traced) or a harness pin (not)."""

    harness_connector: str  # the connector of the harness (normal name)
    pin: str
    device: str | None = None  # None: the connector mates no box (inline, not traced)
    box_connector: str | None = None  # None when the sidecar gives no mates_connector
    interface: str | None = None  # the sidecar interface of the connector at this end
    # the harnesses passed through matched inline pairs (R31), ending with the harness of
    # `harness_connector`; empty for a far end in the same harness
    via: tuple[str, ...] = ()
    joints: tuple[str, ...] = ()  # the splices and joints passed in the harness (TPL-19)

    @property
    def traced(self) -> bool:
        return self.device is not None

    def text(self) -> str:
        passed = (*self.joints, *self.via)
        through = f" via {', '.join(passed)}" if passed else ""
        if self.device is None:
            return f"{self.harness_connector}:{self.pin}{through} ({INLINE})"
        return f"{self.device} : {self.box_connector or TO_FILL} : {self.pin}{through}"

    def data(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "device": self.device,
            "box_connector": self.box_connector,
            "pin": self.pin,
            "harness_connector": self.harness_connector,
            "interface": self.interface,
            "traced": self.traced,
        }
        if self.via:  # only for a far end beyond an inline pair, so older files stay the same
            out["via"] = list(self.via)
        if self.joints:  # only for a far end through a splice or joint (TPL-19)
            out["joints"] = list(self.joints)
        return out


@dataclass(frozen=True)
class DevicePin:
    """One pin of a box connector that a harness connector reaches, with its interface data."""

    device: str
    box_connector: str | None
    pin: str
    signal: str
    direction: str | None
    level: str | None
    current_a: float | None
    function: str | None
    interface: str | None
    icd_doc: str | None
    icd_version: str | None
    harness: str  # the file name
    connector: str  # the connector of the harness (normal name)
    wires: tuple[str, ...]
    far_ends: tuple[FarEnd, ...]

    def cells(self) -> tuple[str, ...]:
        """The cells of the sheet *Devices*: `to fill in` where an interface value is missing."""

        def need(v: str | None) -> str:
            return v if v else TO_FILL

        return (
            self.device,
            need(self.box_connector),
            self.pin,
            self.signal,
            need(self.direction),
            need(self.level),
            "" if self.current_a is None else f"{self.current_a:g}",
            self.function or "",
            need(self.interface),
            need(self.icd_doc),
            need(self.icd_version),
            self.harness,
            self.connector,
            ", ".join(self.wires),
            ", ".join(f.text() for f in self.far_ends),
        )

    def data(self) -> dict[str, Any]:
        return {
            "device": self.device,
            "box_connector": self.box_connector,
            "pin": self.pin,
            "signal": self.signal,
            "direction": self.direction,
            "level": self.level,
            "current_a": self.current_a,
            "function": self.function,
            "interface": self.interface,
            "icd_doc": self.icd_doc,
            "icd_version": self.icd_version,
            "harness": self.harness,
            "connector": self.connector,
            "wires": list(self.wires),
            "far_ends": [f.data() for f in self.far_ends],
        }


@dataclass(frozen=True)
class BoxEnd:
    """A pin of a box connector: device, box connector ("" when not named), pin."""

    device: str
    box_connector: str
    pin: str

    def text(self) -> str:
        return f"{self.device} : {self.box_connector or TO_FILL} : {self.pin}"


@dataclass(frozen=True)
class BoxLink:
    """Two box pins that one net of one harness joins, with the wires and signal of the net."""

    a: BoxEnd
    b: BoxEnd
    harness: str  # the file name; the file names with ", " for a link over inline pairs (R31)
    wires: tuple[str, ...]
    signal: str


@dataclass(frozen=True)
class InterfaceRow:
    """One interface between two devices, the view of a systems engineer: "OBC J2 and Payload
    P1, RS422 data nominal, in W101.yml". `device_b` is None for the interfaces of `device_a`
    that end at an inline connector (not traced to a box); its `connectors_b` are then the inline
    connectors of the harness. `interface` is None when no connector of the link gives the
    sidecar `interface`; two different names of the two ends read `A / B`. `count` is the number
    of connector pairs that carry it (more than 1 when one name runs over several pairs)."""

    device_a: str
    connectors_a: tuple[str, ...]  # the box connectors of A ("" when the sidecar names none)
    device_b: str | None
    connectors_b: tuple[str, ...]
    interface: str | None
    harnesses: tuple[str, ...]
    count: int = 1
    joints: tuple[str, ...] = ()  # the splices and joints that the link passes (TPL-19)

    @property
    def traced(self) -> bool:
        return self.device_b is not None

    def cells(self) -> tuple[str, ...]:
        def names(cs: tuple[str, ...]) -> str:
            return ", ".join(c or TO_FILL for c in cs)

        return (
            self.device_a,
            names(self.connectors_a),
            self.device_b if self.device_b is not None else INLINE,
            names(self.connectors_b),
            self.interface or NOT_GIVEN,
            ", ".join(self.harnesses) + (f" via {', '.join(self.joints)}" if self.joints else ""),
            str(self.count),
        )

    def data(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "device_a": self.device_a,
            "connectors_a": [c or None for c in self.connectors_a],
            "device_b": self.device_b,
            "connectors_b": [c or None for c in self.connectors_b],
            "interface": self.interface,
            "harnesses": list(self.harnesses),
            "count": self.count,
            "traced": self.traced,
        }
        if self.joints:  # only for a link through a splice or joint, so older files stay
            out["joints"] = list(self.joints)
        return out


@dataclass(frozen=True)
class Interfaces:
    """The interfaces between the devices of a folder (both levels), and its connection list
    (read once)."""

    connections: ConnectionList
    pins: tuple[DevicePin, ...]
    interfaces: tuple[InterfaceRow, ...] = ()
    mate: tuple[MateRow, ...] = ()  # the sheet Mate (hds.mate_sheet, roadmap R52)
    chain: tuple[ChainRow, ...] = ()  # the sheet Chain test
    free: tuple[FreePins, ...] = ()  # the sheet Free pins (hds.free_pins, roadmap R154)

    @property
    def folder(self) -> Path:
        return self.connections.folder

    @property
    def devices(self) -> tuple[str, ...]:
        """The devices of the table, in its order."""
        return tuple(dict.fromkeys(p.device for p in self.pins))

    @property
    def ok(self) -> bool:
        return self.connections.ok

    def summary(self) -> str:
        return self.connections.summary()

    def data(self) -> dict[str, Any]:
        """The JSON document (`hds-interfaces`, see `hds.schema.interfaces_schema`)."""
        c = self.connections
        return {
            "format": INTERFACES_FORMAT,
            "version": INTERFACES_VERSION,
            "folder": c.folder.resolve().name,
            "harnesses": list(c.harnesses),
            "devices": list(self.devices),
            "interfaces": [i.data() for i in self.interfaces],
            "pins": [p.data() for p in self.pins],
            "claims": [
                {
                    "device": k.device,
                    "box_connector": k.box_connector,
                    "pin": k.pin,
                    "claimants": list(k.claimants),
                }
                for k in c.claims
            ],
            "unchecked": list(c.unchecked),
            "free_pins": [f.data() for f in self.free],
        }

    def json(self) -> str:
        return json.dumps(self.data(), indent=2, ensure_ascii=False) + "\n"


def _meta_interface(c: Any) -> str | None:
    return None if c is None else interface_text(c.meta.interface)


# ---- reading ------------------------------------------------------------------------------------
def _pins_of(project: ProjectNets, harness: str) -> list[DevicePin]:
    out: list[DevicePin] = []
    for net in project.nets(harness):
        for pin in net.pins:
            c = project.connector(harness, pin[0])
            device = None if c is None else c.meta.mates_device
            if c is None or device is None:
                continue
            on_pin = [k for k in net.links if pin in (k.a, k.b)]
            far = []
            for other, reached, passed in far_pins(project, harness, net, pin):
                via = () if reached is None else reached.via
                oc = project.connector(harness if reached is None else reached.harness, other[0])
                if oc is None or oc.meta.mates_device is None:
                    interface = _meta_interface(oc)
                    far.append(FarEnd(other[0], other[1], None, None, interface, via, passed))
                else:
                    m = oc.meta
                    far.append(
                        FarEnd(
                            other[0],
                            other[1],
                            m.mates_device,
                            m.mates_connector,
                            interface_text(m.interface),
                            via,
                            passed,
                        )
                    )
            pm, cm = c.pin(pin[1]), c.meta
            out.append(
                DevicePin(
                    device=device,
                    box_connector=cm.mates_connector,
                    pin=pin[1],
                    signal=pin_signal(c, pin[1], [s for k in on_pin for s in k.signals]),
                    direction=pm.direction,
                    level=pm.level,
                    current_a=pm.current_a,
                    function=pm.function,
                    interface=interface_text(cm.interface),
                    icd_doc=cm.icd_doc,
                    icd_version=cm.icd_version,
                    harness=harness,
                    connector=pin[0],
                    wires=tuple(k.source for k in on_pin),
                    far_ends=tuple(far),
                )
            )
    return out


def device_pins(
    views: Sequence[tuple[str, HarnessView]], project: ProjectNets | None = None
) -> list[DevicePin]:
    """The device interface rows of `views` (file name, view), sorted as the connection list:
    device, box connector, pin, then harness and its connector. `project`: their nets, when the
    caller has them already."""
    if project is None:
        project = ProjectNets(views)
    return _sorted_pins(views, [p for name, _ in views for p in _pins_of(project, name)])


def _sorted_pins(
    views: Sequence[tuple[str, HarnessView]], rows: list[DevicePin]
) -> list[DevicePin]:
    """`rows`, the pins of each harness of `views` in their order, sorted as `device_pins`."""
    order = {name: n for n, (name, _) in enumerate(views)}
    rows.sort(key=lambda r: _pin_key(r, order[r.harness]))
    return rows


_PinKey = tuple[Any, Any, Any, int, Any]


def _pin_key(r: DevicePin, harness: int) -> _PinKey:
    """The key of `r` in the order of `device_pins`; `harness`: the place of its harness."""
    return (
        natural_key(r.device),
        natural_key(r.box_connector or ""),
        natural_key(r.pin),
        harness,
        natural_key(r.connector),
    )


class DevicePinsCache:
    """`device_pins` of the harnesses of a folder, worked out again only for the harnesses whose
    pins can have changed (`ChainCache`; LAG2-02: saving one harness of a project of 150 worked
    out the pins of all of them again, most of the 1.4-1.9 s that the window did not answer on
    Windows). The same rows as `device_pins`."""

    def __init__(self) -> None:
        self._nets = NetsCache()
        self._pins: ChainCache[list[DevicePin]] = ChainCache(lambda p, h: _pins_of(p, h))
        self._keys: dict[str, tuple[list[DevicePin], int, list[_PinKey]]] = {}

    def pins(
        self, views: Sequence[tuple[str, HarnessView]]
    ) -> tuple[list[DevicePin], dict[str, list[DevicePin]]]:
        """All pins sorted as `device_pins` gives them, and the pins of each harness (each list
        is the same object as long as the pins of its harness are kept). The sort keys of the
        pins of each harness are kept with them (SPD-14: they were worked out again for all
        pins after each save, about 0.15 s in a project of 400)."""
        of = self._pins.of(self._nets.project(views))
        rows: list[DevicePin] = []
        keys: list[_PinKey] = []
        kept: dict[str, tuple[list[DevicePin], int, list[_PinKey]]] = {}
        for n, (name, _) in enumerate(views):
            mine = of[name]
            hit = self._keys.get(name)
            if hit is None or hit[0] is not mine or hit[1] != n:
                hit = (mine, n, [_pin_key(r, n) for r in mine])
            kept[name] = hit
            rows += mine
            keys += hit[2]
        self._keys = kept
        # a stable sort by the same keys: the order of `_sorted_pins`
        return [rows[k] for k in sorted(range(len(rows)), key=keys.__getitem__)], of


def box_links(pins: Sequence[DevicePin]) -> list[BoxLink]:
    """The box-to-box links of `pins`: one for each pair of box pins that a net of one harness
    joins, each pair once (the end that sorts first is `a`). Far ends that are not traced give
    no link."""
    seen: set[tuple[str, BoxEnd, BoxEnd]] = set()
    out: list[BoxLink] = []
    for p in pins:
        here = BoxEnd(p.device, p.box_connector or "", p.pin)
        for f in p.far_ends:
            if f.device is None:
                continue
            there = BoxEnd(f.device, f.box_connector or "", f.pin)
            a, b = sorted((here, there), key=_end_key)
            # a link over inline pairs (R31) names all its harnesses, the same from both ends
            harness = ", ".join(sorted({p.harness, *f.via})) if f.via else p.harness
            if (harness, a, b) in seen:
                continue
            seen.add((harness, a, b))
            out.append(BoxLink(a, b, harness, p.wires, p.signal))
    return out


def _end_key(e: BoxEnd) -> tuple[Any, ...]:
    return (natural_key(e.device), natural_key(e.box_connector), natural_key(e.pin))


def _name(*names: str | None) -> str | None:
    given = list(dict.fromkeys(n for n in names if n))
    return " / ".join(given) if given else None


@dataclass
class _Found:
    harnesses: list[str]
    connectors_a: list[str]
    connectors_b: list[str]
    pairs: set[tuple[tuple[str, str], tuple[str, str]]]  # (harness, connector) of both ends
    joints: list[str]  # the splices and joints passed (TPL-19)


_Key = tuple[str, str | None, str | None]  # (device a, device b, interface name)


def interface_rows(pins: Sequence[DevicePin]) -> list[InterfaceRow]:
    """The interfaces of `pins` between devices: one row for each pair of devices and interface
    name, with the connectors of each device, the harnesses that carry it and the number of
    connector pairs. The pair is not ordered (the device that sorts first is `device_a`); a link
    that ends at an inline connector gives a row without `device_b`; a device joined to itself
    through a splice or joint gives none (a joint artefact, no interface, R104 TPL-19). The
    block diagram of a project and the project checks read these rows."""
    found: dict[_Key, _Found] = {}
    order: dict[str, int] = {}
    _gather(pins, found, order, None)
    return _rows(found, order)


def _gather(
    pins: Sequence[DevicePin],
    found: dict[_Key, _Found],
    order: dict[str, int],
    seen: dict[int, tuple[str, ...]] | None,
) -> None:
    """Add the links of `pins` to `found`, and the harnesses in the order they first come to
    `order`; `seen` (when given) gets, for each pin that brings a harness first, those
    harnesses in that order (`LinksOfHarness`)."""
    for p in pins:
        here = (p.box_connector or "", p.connector)  # (box connector, harness connector)
        known = len(order)
        order.setdefault(p.harness, len(order))
        for f in p.far_ends:
            if f.joints and f.device == p.device:
                continue  # a device to itself through a joint: no interface
            for h in f.via:
                order.setdefault(h, len(order))
            there = (f.harness_connector, f.harness_connector)
            if f.device is not None:
                there = (f.box_connector or "", f.harness_connector)
            far_harness = f.via[-1] if f.via else p.harness
            flip = f.device is not None and (natural_key(p.device), p.interface or "") > (
                natural_key(f.device),
                f.interface or "",
            )
            if f.device is None:
                key: _Key = (p.device, None, p.interface)
            elif flip:
                key = (f.device, p.device, _name(f.interface, p.interface))
            else:
                key = (p.device, f.device, _name(p.interface, f.interface))
            a, b = (there, here) if flip else (here, there)
            entry = found.setdefault(key, _Found([], [], [], set(), []))
            for h in (p.harness, *f.via):
                if h not in entry.harnesses:
                    entry.harnesses.append(h)
            entry.joints += [j for j in f.joints if j not in entry.joints]
            if a[0] not in entry.connectors_a:
                entry.connectors_a.append(a[0])
            if b[0] not in entry.connectors_b:
                entry.connectors_b.append(b[0])
            # the two harness connectors: a link over inline pairs counts once from both ends
            ends = ((p.harness, here[1]), (far_harness, there[1]))
            ea, eb = (ends[1], ends[0]) if flip else ends
            x, y = (ea, eb) if key[0] != key[1] else sorted((ea, eb))
            entry.pairs.add((x, y))
            if key[0] == key[1]:  # one device on both ends: its connectors are one list
                for c in (b[0], a[0]):
                    if c not in entry.connectors_a:
                        entry.connectors_a.append(c)
                entry.connectors_b[:] = entry.connectors_a
        if seen is not None and len(order) > known:
            seen[id(p)] = tuple(list(order)[known:])


def _rows(found: dict[_Key, _Found], order: dict[str, int]) -> list[InterfaceRow]:
    """The rows of `found`, sorted; the harnesses of each in the order of `order`."""

    def named(cs: list[str]) -> tuple[str, ...]:
        return tuple(sorted(cs, key=natural_key))

    rows = [
        InterfaceRow(
            a,
            named(e.connectors_a),
            b,
            named(e.connectors_b),
            name,
            tuple(sorted(e.harnesses, key=lambda h: (order[h], h))),
            len(e.pairs),
            tuple(sorted(e.joints, key=natural_key)),
        )
        for (a, b, name), e in found.items()
    ]
    rows.sort(
        key=lambda r: (
            natural_key(r.device_a),
            r.device_b is None,
            natural_key(r.device_b or ""),
            natural_key(r.interface or ""),
        )
    )
    return rows


@dataclass(frozen=True)
class LinksOfHarness:
    """What `interface_rows` gathers from the pins of one harness, kept so that the links of all
    harnesses together follow from those of each (`links_between`; SPD-14: after a save of one
    harness of a project of 400 the Check gathered the links of all pins again, about 0.5 s)."""

    found: dict[_Key, _Found]
    order: dict[str, int]  # the harnesses in the order they first come
    seen: dict[int, tuple[str, ...]]  # id of a pin: the harnesses it brings first, in order

    @staticmethod
    def of(pins: Sequence[DevicePin]) -> LinksOfHarness:
        """The links of `pins`, the pins of one harness in the order of `device_pins`."""
        found: dict[_Key, _Found] = {}
        order: dict[str, int] = {}
        seen: dict[int, tuple[str, ...]] = {}
        _gather(pins, found, order, seen)
        return LinksOfHarness(found, order, seen)

    def links(self) -> list[InterfaceRow]:
        """The rows of `interface_rows` of these pins between two different devices."""
        return _apart(_rows(self.found, self.order))


def links_between(pins: Sequence[DevicePin], parts: Sequence[LinksOfHarness]) -> list[InterfaceRow]:
    """The rows of `interface_rows(pins)` between two different devices, from `parts`: the
    `LinksOfHarness` of the pins of each harness of `pins` (the same pin objects). The same rows:
    each pin adds to them on its own, the lists of a row are sorted, and the harnesses of a row
    follow the order in which they first come in `pins`."""
    seen: dict[int, tuple[str, ...]] = {}
    for part in parts:
        seen.update(part.seen)
    order: dict[str, int] = {}
    for p in pins:
        for h in seen.get(id(p), ()):
            order.setdefault(h, len(order))
    found: dict[_Key, _Found] = {}
    for part in parts:
        for key, e in part.found.items():
            if key[1] is None or key[0] == key[1]:
                continue  # not between two different devices
            m = found.get(key)
            if m is None:
                found[key] = _Found(
                    list(e.harnesses),
                    list(e.connectors_a),
                    list(e.connectors_b),
                    set(e.pairs),
                    list(e.joints),
                )
                continue
            for mine, more in (
                (m.harnesses, e.harnesses),
                (m.connectors_a, e.connectors_a),
                (m.connectors_b, e.connectors_b),
                (m.joints, e.joints),
            ):
                mine += [x for x in more if x not in mine]
            m.pairs |= e.pairs
    return _rows(found, order)


def _apart(rows: list[InterfaceRow]) -> list[InterfaceRow]:
    """The rows between two different devices."""
    return [r for r in rows if r.device_b is not None and r.device_a != r.device_b]


def interfaces_of(folder: str | Path, views: Sequence[tuple[str, HarnessView]]) -> Interfaces:
    """The interfaces (both levels) and the connection list of `views`, the harnesses of
    `folder`. A project view of another source (a Git revision) calls this with its views."""
    project = ProjectNets(views)
    pins = device_pins(views, project)
    connections = connection_list(folder, views, project)
    lists = box_pin_lists(folder)
    return Interfaces(
        connections,
        tuple(pins),
        tuple(interface_rows(pins)),
        tuple(mate_rows(connections, project, pins=lists)),
        tuple(chain_rows(project)),
        tuple(free_pins(connections, lists, block_names(folder), project)),
    )


def read_interfaces(folder: str | Path) -> Interfaces:
    """The interfaces between the devices of the `.yml` files of `folder` (see the module).
    Reads only; raises `ProjectError` as `hds.connection_list.read_project`."""
    return interfaces_of(folder, load_views(folder))


# ---- writing ------------------------------------------------------------------------------------
def project_sheets(result: Interfaces, title: str | None = None) -> tuple[Sheet, Sheet, Sheet]:
    """The sheets *Connections* (the connection list, as
    `hds.connection_list.connection_list_ods` writes it), *Interfaces* (device to device) and
    *Devices* (box pins). `title` is the page header (default: `project_title`)."""
    c = result.connections
    if title is None:
        title = project_title(result)
    connections = [(r.device, r.box_connector or TO_FILL, *r.cells()[2:]) for r in c.rows]
    interfaces = [i.cells() for i in result.interfaces]
    devices = [p.cells() for p in result.pins]
    return (
        table_sheet(title, "Connections", CONNECTION_COLUMNS, connections, CONNECTION_WIDTHS),
        table_sheet(title, "Interfaces", INTERFACE_COLUMNS, interfaces, INTERFACE_WIDTHS),
        table_sheet(title, "Devices", DEVICE_COLUMNS, devices, DEVICE_WIDTHS),
    )


def project_title(result: Interfaces) -> str:
    return f"Connection list of {result.folder.resolve().name}"


def bench_sheets(result: Interfaces, title: str | None = None) -> tuple[Sheet, Sheet]:
    """The sheets *Mate* (safe-to-mate) and *Chain test* of `hds.mate_sheet` (roadmap R52)."""
    if title is None:
        title = project_title(result)
    return mate_sheet(result.mate, title), chain_sheet(result.chain, title)


def free_sheet(result: Interfaces, title: str | None = None) -> Sheet:
    """The sheet *Free pins* of `hds.free_pins` (roadmap R154)."""
    return free_pins_sheet(result.free, project_title(result) if title is None else title)


def project_ods(result: Interfaces) -> bytes:
    """The `.ods` bytes of the project: the sheets of `project_sheets`, then *Mate* and *Chain
    test* (`bench_sheets`) and *Free pins* (`free_sheet`). The same project always gives the same
    bytes."""
    title = project_title(result)
    sheets = (*project_sheets(result, title), *bench_sheets(result, title))
    return tables_ods(title, (*sheets, free_sheet(result, title)))


def write_project(result: Interfaces, path: str | Path, force: bool = False) -> Path:
    """Write the project to `path`: `.tsv` or `.csv` (the connection list alone, as before),
    `.ods` (the sheets *Connections*, *Interfaces*, *Devices*, *Mate*, *Chain test* and *Free
    pins*) or
    `.json` (`Interfaces.json`). An `.ods` whose bench sheets hold written cells is not replaced
    without `force`; with it the old file is kept (`hds.mate_sheet.keep_bench_records`,
    HF4-01)."""
    from hds.mate_sheet import keep_bench_records

    p = Path(path)
    suffix = p.suffix.lower()
    if suffix not in SUFFIXES:
        raise ProjectError(f"{p.name}: write a .tsv, .csv, .ods or .json file.")
    if suffix in (".tsv", ".csv"):
        return write_connection_list(result.connections, p)
    p.parent.mkdir(parents=True, exist_ok=True)
    if suffix == ".ods":
        keep_bench_records(p, force)
        atomic_write_bytes(p, project_ods(result), backup=False)
    else:
        atomic_write(p, result.json(), backup=False)
    return p


__all__ = [
    "DEVICE_COLUMNS",
    "INLINE",
    "INTERFACE_COLUMNS",
    "NOT_GIVEN",
    "BoxEnd",
    "BoxLink",
    "DevicePin",
    "FarEnd",
    "InterfaceRow",
    "Interfaces",
    "LinksOfHarness",
    "ProjectError",
    "bench_sheets",
    "box_links",
    "device_pins",
    "free_sheet",
    "interface_rows",
    "interfaces_of",
    "links_between",
    "project_ods",
    "project_sheets",
    "read_interfaces",
    "write_project",
]
