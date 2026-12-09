# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The connector library: a folder of pure WireViz files, one entry for each connector in them.

An entry file `<name>.yml` holds `connectors:` with one or more connectors (their WireViz
attributes: type, subtype, pins, pinlabels, ...) and `connections:` with one set `- [J1]` for
each connector, so that upstream WireViz draws each connector of the file. The pin data of the
entry is in the sidecar `<name>.meta.yaml` next to it (the strict schema of `hds.meta`). An entry
file holds no other key: each one parses and renders with standard upstream WireViz.

The entry name is the file name without `.yml`; when a file holds more than one connector, each
connector is the entry `<name>:<connector>`.

What a save takes from the harness: the WireViz attributes of the connector, the sidecar data of
its pins, and the sidecar fields of the part (`PART_FIELDS`). The fields of one place in one
harness (the mating device and connector, the label, the ICD and the record of a check) stay in
the harness. An add gives the connector the next free name with the letters of its name in the
library (`J3` -> `J1`, `J2`, ...).

Devices: an entry file with the connectors of one device (a board) is a device; the device name
is the file name (`OBC.yml` holds J1, J2, J101, J102, ...). The file stays pure WireViz; the
interface name of each connector (`connectors.<c>.interface`) and the function, direction, level
and description of each pin are in its sidecar. `add_device` adds the connectors of a device to
a harness in one call, each with the name `<DEVICE>_<CONNECTOR>` (`OBC_J101`) and the sidecar
`mates_device` and `mates_connector`; a name that is taken is an error and nothing is renamed.
The connectors that `config/library.json` `exclude` names (the interdeck connectors, for
example) are left out unless they are asked for; there is no built-in list. A device can come
from a table (`read_device_table`, CSV in UTF-8) or be made by hand; `save_device` writes it.

    lib = load_library(folder)
    obc = find_device(lib, "OBC", exclude=library_exclude(config_dir))
    add_device(doc, obc)              # OBC_J101, OBC_J102, ... (not the excluded connectors)

Cables: an entry file can also hold `cables:` (pure WireViz: type, gauge, wirecount, colors or
color_code, pn, manufacturer, mpn, shield, ...), alone or next to connectors. Upstream WireViz
draws only the cables that a connection set uses, so the file holds one connection set
`- - W1: [1]` for each wire of the cable: a set with a cable and no connector is a wire with two
open ends, which WireViz accepts and draws. The sidecar of the entry holds the part data of each
wire (`CABLE_WIRE_FIELDS`). When a file holds more than one item (connectors and cables
together), each item is the entry `<name>:<ID>`. `add_cable` adds a cable with the next free
name `W<n>`; `save_cable` writes one. The WireViz attributes of one place in one harness
(`CABLE_PLACE_ATTRS`: the length and the wire labels) stay in the harness.

    w = add_cable(doc, lib.find_cable("EX_4core"))   # W3: a copy of the cable, no wires yet

`search_library` finds connectors, devices and cables by name or part number (WireViz `pn` and
`mpn`, sidecar `part_id`); the command `library list --search` and the Workbench use it."""

from __future__ import annotations

import copy
import csv
import io
import re
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from fnmatch import fnmatchcase
from pathlib import Path
from typing import Any, NoReturn

from hds.adapter import load_harness, parse_harness
from hds.meta import DIRECTIONS, ConnectorMeta, Meta, MetaError, PinMeta, WireMeta
from hds.yaml_writer import DocError, HarnessDoc, normalise, yaml_pin

ENTRY_SUFFIXES = (".yml", ".yaml")
# The sidecar fields of a connector that describe the part, not its place in one harness.
PART_FIELDS = ("part_id", "manufacturer", "depth_mm", "length_to", "max_mating_cycles", "rows")
_NAME = re.compile(r"^[A-Za-z0-9_+-][A-Za-z0-9_.+-]*$")
DEFAULT_PREFIX = "J"  # the prefix of a library connector whose name has no letters
CABLE_PREFIX = "W"  # a cable from the library gets the next free name W1, W2, ...
# The sidecar fields of a wire that describe the cable as a part, not its place in one harness.
CABLE_WIRE_FIELDS = ("part_id", "twisted_group")
# The WireViz attributes of a cable that belong to its place in one harness: a save leaves them
# out of the library entry.
CABLE_PLACE_ATTRS = ("length", "length_unit", "wirelabels")
# The kinds of item that `search_library` finds, in the order it lists them for one file.
KINDS = ("device", "connector", "cable")


class LibraryError(ValueError):
    """The library or one of its entries cannot be used. The message says why."""


@dataclass(frozen=True)
class LibraryEntry:
    """One connector of the library, as its files hold it."""

    name: str
    file: Path
    connector: str  # its name in the entry file
    attrs: dict[str, Any]  # the WireViz attributes, in the normal form of `hds.yaml_writer`
    pins: tuple[str, ...]
    signals: dict[str, str]  # pin -> pin label
    connector_meta: ConnectorMeta = field(default_factory=ConnectorMeta)
    pin_meta: dict[str, PinMeta] = field(default_factory=dict)

    @property
    def type(self) -> str | None:
        value = self.attrs.get("type")
        return None if value is None else str(value)

    @property
    def subtype(self) -> str | None:
        value = self.attrs.get("subtype")
        return None if value is None else str(value)

    def pin(self, pin: str) -> PinMeta:
        return self.pin_meta.get(pin, PinMeta())

    def matches(self, text: str) -> bool:
        """True when each word of `text` is in the name, type, subtype, part number (WireViz
        `pn`, `mpn`, sidecar `part_id`), manufacturer, a pin or a pin label of the entry (case is
        ignored)."""
        return _has_words(
            text,
            (
                self.name,
                self.type,
                self.subtype,
                self.connector_meta.part_id,
                self.connector_meta.manufacturer,
                *part_numbers(self.attrs),
                *self.pins,
                *self.signals.values(),
            ),
        )

    def part_numbers(self) -> list[str]:
        """The part numbers of the connector: WireViz `pn` and `mpn`, sidecar `part_id`."""
        return [*part_numbers(self.attrs), *filter(None, [self.connector_meta.part_id])]


def _has_words(text: str, values: Sequence[object]) -> bool:
    """True when each word of `text` is in one of `values` (case is ignored)."""
    hay = " ".join(str(x) for x in values if x not in (None, "")).casefold()
    return all(word in hay for word in text.casefold().split())


def part_numbers(attrs: dict[str, Any]) -> list[str]:
    """The WireViz part numbers of a connector or cable: `pn` and `mpn` (a text, a number or,
    for a cable of the category bundle, a list), each one that is not empty."""
    out: list[str] = []
    for key in ("pn", "mpn"):
        value = attrs.get(key)
        for v in value if isinstance(value, list) else [value]:
            if v is not None and str(v).strip():
                out.append(str(v).strip())
    return out


@dataclass(frozen=True)
class CableEntry:
    """One cable of the library, as its files hold it."""

    name: str
    file: Path
    cable: str  # its name in the entry file
    attrs: dict[str, Any]  # the WireViz attributes, in the normal form of `hds.yaml_writer`
    wire_meta: dict[str, WireMeta] = field(default_factory=dict)  # wire ("1", "s") -> data

    @property
    def type(self) -> str | None:
        value = self.attrs.get("type")
        return None if value is None else str(value)

    @property
    def wirecount(self) -> int:
        """The wires of the cable: `wirecount`, else the count of `colors`."""
        count = self.attrs.get("wirecount")
        if isinstance(count, int) and not isinstance(count, bool):
            return count
        colours = self.attrs.get("colors")
        return len(colours) if isinstance(colours, list) else 0

    @property
    def gauge(self) -> str | None:
        value = self.attrs.get("gauge")
        return None if value is None else str(value)

    def part_numbers(self) -> list[str]:
        """WireViz `pn` and `mpn` of the cable, then the sidecar `part_id` of its wires."""
        ids = [m.part_id for _w, m in sorted(self.wire_meta.items()) if m.part_id]
        return list(dict.fromkeys([*part_numbers(self.attrs), *ids]))

    def matches(self, text: str) -> bool:
        """True when each word of `text` is in the name, type, gauge, part number or
        manufacturer of the cable (case is ignored)."""
        maker = self.attrs.get("manufacturer")
        return _has_words(text, (self.name, self.type, self.gauge, maker, *self.part_numbers()))


@dataclass(frozen=True)
class LibraryItem:
    """One result of `search_library`: a device, a connector or a cable (`kind`, one of
    `KINDS`) with its name and its record."""

    kind: str
    name: str
    item: Device | LibraryEntry | CableEntry


@dataclass
class Library:
    """The entries of a library folder, and the files that cannot be read (file, reason).
    `entries` are the connectors, `cables` the cables."""

    folder: Path
    entries: list[LibraryEntry] = field(default_factory=list)
    problems: list[tuple[Path, str]] = field(default_factory=list)
    cables: list[CableEntry] = field(default_factory=list)

    def names(self) -> list[str]:
        """The names of the connector entries."""
        return [e.name for e in self.entries]

    def cable_names(self) -> list[str]:
        return [c.name for c in self.cables]

    def search(self, text: str) -> list[LibraryEntry]:
        """The connector entries that match `text` (`LibraryEntry.matches`)."""
        return [e for e in self.entries if e.matches(text)]

    def find_cable(self, name: str) -> CableEntry:
        """The cable entry `name`. Raises `LibraryError` with the reason when there is none."""
        for c in self.cables:
            if c.name == name:
                return c
        if any(e.name == name for e in self.entries):
            raise LibraryError(f"The entry {name} is a connector, not a cable.")
        self._missing(name)

    def find_any(self, name: str) -> LibraryEntry | CableEntry:
        """The connector or cable entry `name`. Raises `LibraryError` with the reason."""
        for c in self.cables:
            if c.name == name:
                return c
        return self.find(name)

    def _missing(self, name: str) -> NoReturn:
        stem = name.split(":", 1)[0]
        several = [e.name for e in self.entries if e.file.stem == stem]
        several += [c.name for c in self.cables if c.file.stem == stem]
        if several:
            raise LibraryError(f"{stem} holds more items; give one of {', '.join(several)}.")
        for path, why in self.problems:
            if path.stem == stem:
                raise LibraryError(f"The entry {stem} cannot be read: {why}")
        raise LibraryError(f"The library {self.folder} has no entry {name}.")

    def find(self, name: str) -> LibraryEntry:
        """The entry `name`. Raises `LibraryError` with the reason when there is none."""
        for e in self.entries:
            if e.name == name:
                return e
        if any(c.name == name for c in self.cables):
            raise LibraryError(f"The entry {name} is a cable, not a connector.")
        stem = name.split(":", 1)[0]
        several = [e.name for e in self.entries if e.file.stem == stem]
        if several:
            raise LibraryError(f"{stem} holds more connectors; give one of {', '.join(several)}.")
        self._missing(name)


def entry_files(folder: Path) -> list[Path]:
    """The entry files of `folder`, sorted by name without case, the same order on Linux and
    Windows (no sidecars, no hidden files)."""
    return sorted(
        (
            p
            for p in Path(folder).iterdir()
            if p.is_file()
            and p.suffix.lower() in ENTRY_SUFFIXES
            and not p.name.startswith(".")
            and not p.name.lower().endswith(".meta.yaml")
        ),
        key=lambda p: (p.name.casefold(), p.name),
    )


def read_entries(path: Path) -> list[LibraryEntry]:
    """The connector entries of one entry file. The adapter reads it (WireViz, the strict
    sidecar and its keys); raises `HarnessError`, `MetaError` or `OSError` when it cannot be
    read, and `LibraryError` for a file without connectors."""
    connectors, _cables = read_file(path)
    if not connectors:
        raise LibraryError(f"{Path(path).name}: the file holds no connector.")
    return connectors


def read_file(path: Path) -> tuple[list[LibraryEntry], list[CableEntry]]:
    """The connector entries and the cable entries of one entry file. Raises `HarnessError`,
    `MetaError` or `OSError` when it cannot be read, and `LibraryError` for a file with no
    connector and no cable."""
    path = Path(path)
    view = load_harness(path)
    doc = HarnessDoc(normalise(view.yaml_data, path.parent), view.meta)
    if not doc.connectors and not doc.cables:
        raise LibraryError(f"{path.name}: the file holds no connector and no cable.")
    several = len(doc.connectors) + len(doc.cables) > 1

    def name(item: str) -> str:
        return f"{path.stem}:{item}" if several else path.stem

    connectors = [
        LibraryEntry(
            name=name(cid),
            file=path,
            connector=cid,
            attrs=copy.deepcopy(attrs),
            pins=tuple(doc.pins(cid)),
            signals=doc.signals(cid),
            connector_meta=view.meta.connector(cid),
            pin_meta=dict(view.meta.pins.get(cid, {})),
        )
        for cid, attrs in doc.connectors.items()
    ]
    cables = [
        CableEntry(
            name=name(cid),
            file=path,
            cable=cid,
            attrs=copy.deepcopy(attrs),
            wire_meta={w: r for w, r in view.meta.wires.get(cid, {}).items() if r.to_dict()},
        )
        for cid, attrs in doc.cables.items()
    ]
    return connectors, cables


def load_library(folder: str | Path) -> Library:
    """Each entry of the library `folder`. A file that cannot be read is in `problems` with the
    reason; the other files are read. Raises `LibraryError` when the folder does not exist."""
    folder = Path(folder)
    if not folder.is_dir():
        raise LibraryError(f"There is no library folder {folder}.")
    lib = Library(folder)
    seen: dict[str, Path] = {}
    for path in entry_files(folder):
        if path.stem in seen:
            lib.problems.append((path, f"the name {path.stem} is taken by {seen[path.stem].name}"))
            continue
        seen[path.stem] = path
        try:
            connectors, cables = read_file(path)
        except (OSError, ValueError) as exc:  # HarnessError, MetaError, LibraryError
            lib.problems.append((path, str(exc)))
            continue
        lib.entries.extend(connectors)
        lib.cables.extend(cables)
    return lib


def prefix_of(connector: str) -> str:
    """The letters of a connector name without the number at its end (`J12` -> `J`)."""
    m = re.match(r"^(.*?)\d*$", connector)
    prefix = m.group(1) if m else ""
    return prefix or DEFAULT_PREFIX


def add_entry(doc: HarnessDoc, entry: LibraryEntry) -> str:
    """Add the connector of `entry` to `doc` with the next free name and its sidecar data.
    Returns the new name. Raises `DocError` or `HarnessError`; then `doc` does not change."""
    return doc.insert_connector(
        entry.attrs,
        prefix_of(entry.connector),
        connector_meta=entry.connector_meta,
        pin_meta=entry.pin_meta,
    )


def part_meta(meta: ConnectorMeta) -> ConnectorMeta:
    """Only the fields of the part (`PART_FIELDS`) of a sidecar connector record."""
    return replace(ConnectorMeta(), **{f: getattr(meta, f) for f in PART_FIELDS})


def check_name(name: str) -> str:
    """An entry name that can be a file name on Linux and Windows."""
    name = name.strip()
    if not _NAME.match(name) or name.lower().endswith(".meta") or name.endswith("."):
        raise LibraryError(
            f"'{name}' cannot be an entry name: use letters, digits, _ + - and dots inside."
        )
    return name


def entry_doc(doc: HarnessDoc, connector: str) -> HarnessDoc:
    """The entry file of the connector `connector` of `doc`, as a document: the connector with
    its WireViz attributes and one connection set of its own, and its sidecar part fields and
    pin data."""
    if connector not in doc.connectors:
        raise DocError(f"There is no connector {connector}.")
    attrs = copy.deepcopy(doc.connectors[connector])
    data: dict[str, Any] = {"connectors": {connector: attrs}, "connections": [[connector]]}
    meta = Meta()
    part = part_meta(doc.meta.connector(connector))
    if part.to_dict():
        meta.connectors[connector] = part
    pins = {p: r for p, r in doc.meta.pins.get(connector, {}).items() if r.to_dict()}
    if pins:
        meta.pins[connector] = copy.deepcopy(pins)
    return HarnessDoc(data, meta)


def save_entry(
    doc: HarnessDoc,
    connector: str,
    folder: str | Path,
    name: str | None = None,
    *,
    replace_entry: bool = False,
) -> tuple[Path, Path | None]:
    """Write the connector `connector` of `doc` to the library `folder` as the entry `name`
    (default: the connector name): `<name>.yml` and, when it has data, `<name>.meta.yaml`. An
    entry of that name is replaced only with `replace_entry`. The folder is made when it does
    not exist. Returns the files written. The file is read back as an entry before this returns,
    so a file that WireViz refuses is reported."""
    name = check_name(name or connector)
    folder = Path(folder)
    entry = entry_doc(doc, connector)
    taken = [folder / f"{name}{s}" for s in ENTRY_SUFFIXES if (folder / f"{name}{s}").exists()]
    if taken and not replace_entry:
        raise LibraryError(
            f"The library has an entry {name} ({taken[0].name}). Give another name, or replace it."
        )
    path = taken[0] if taken else folder / f"{name}.yml"
    entry.check()
    parse_harness(entry.data, folder)  # the image paths of WireViz, as the folder resolves them
    folder.mkdir(parents=True, exist_ok=True)
    written = entry.save(path)
    read_entries(path)
    return written


# ---- cables -------------------------------------------------------------------------------------


def _cable_wire_meta(records: dict[str, WireMeta]) -> dict[str, WireMeta]:
    """Only the part fields (`CABLE_WIRE_FIELDS`) of the sidecar records of the wires of a cable,
    and only the records that keep a value."""
    out = {}
    for wire, rec in records.items():
        part = replace(WireMeta(), **{f: getattr(rec, f) for f in CABLE_WIRE_FIELDS})
        if part.to_dict():
            out[wire] = part
    return out


def add_cable(doc: HarnessDoc, entry: CableEntry, name: str | None = None) -> str:
    """Add the cable of `entry` to `doc`: a copy of its WireViz attributes with the next free
    name `W<n>` (or `name`), and the part data of its wires in the sidecar
    (`CABLE_WIRE_FIELDS`). The cable has no wire yet: a wire added to it later takes its colour,
    gauge and part data. All or nothing: a name that is taken or that cannot be a name is a
    `DocError`, a cable that WireViz refuses a `HarnessError`; then `doc` does not change. One
    call is one edit (one undo step in the Workbench). Returns the new name."""
    cid = (name or "").strip() or doc.next_id(CABLE_PREFIX)
    if cid in doc.connectors or cid in doc.cables:
        raise DocError(f"The name {cid} is taken.")
    if not re.match(r"^[A-Za-z0-9_+-]+$", cid) or cid.startswith("__"):
        raise DocError(f"'{cid}' cannot be a name: use letters, digits, _ + and -.")
    attrs = copy.deepcopy(entry.attrs)
    count = max(entry.wirecount, 1)
    sets = [[{cid: [n]}] for n in range(1, count + 1)]  # a set for each wire, as the entry has
    parse_harness({"cables": {cid: copy.deepcopy(attrs)}, "connections": sets})  # WireViz checks
    wires = _cable_wire_meta(entry.wire_meta)
    unknown = sorted(w for w in wires if w != "s" and not (w.isdigit() and 1 <= int(w) <= count))
    if unknown or ("s" in wires and not attrs.get("shield")):
        bad = unknown[0] if unknown else "s"
        raise DocError(
            f"The wire data names wire {bad}, which the cable {entry.name} does not have."
        )
    doc.cables[cid] = attrs  # only now: nothing above changed the document
    if wires:
        doc.meta.wires[cid] = copy.deepcopy(wires)
    return cid


def cable_doc(doc: HarnessDoc, cable: str) -> HarnessDoc:
    """The entry file of the cable `cable` of `doc`, as a document: the cable with its WireViz
    attributes (not those of its place, `CABLE_PLACE_ATTRS`), one connection set `- - W1: [n]`
    for each of its wires (so that upstream WireViz draws it), and the part data of its wires in
    the sidecar (`CABLE_WIRE_FIELDS`)."""
    if cable not in doc.cables:
        raise DocError(f"There is no cable {cable}.")
    own = copy.deepcopy(doc.cables[cable])
    attrs = {k: v for k, v in own.items() if k not in CABLE_PLACE_ATTRS}
    count = CableEntry(cable, Path(), cable, attrs).wirecount
    if count < 1:
        raise DocError(f"The cable {cable} has no wire; give it a wirecount or colours first.")
    data: dict[str, Any] = {
        "connectors": {},
        "cables": {cable: attrs},
        "connections": [[{cable: [n]}] for n in range(1, count + 1)],
    }
    meta = Meta()
    records = {
        w: r
        for w, r in doc.meta.wires.get(cable, {}).items()
        if w == "s" or (w.isdigit() and int(w) <= count)
    }
    wires = _cable_wire_meta(records)
    if wires:
        meta.wires[cable] = wires
    return HarnessDoc(data, meta)


def save_cable(
    doc: HarnessDoc,
    cable: str,
    folder: str | Path,
    name: str | None = None,
    *,
    replace_entry: bool = False,
) -> tuple[Path, Path | None]:
    """Write the cable `cable` of `doc` to the library `folder` as the entry `name` (default: the
    cable name): `<name>.yml` (`cable_doc`, pure WireViz) and, when its wires have part data,
    `<name>.meta.yaml`. An entry of that name is replaced only with `replace_entry`. The folder
    is made when it does not exist. The file is read back as a library entry before this
    returns. Returns the files written."""
    name = check_name(name or cable)
    folder = Path(folder)
    entry = cable_doc(doc, cable)
    taken = [folder / f"{name}{s}" for s in ENTRY_SUFFIXES if (folder / f"{name}{s}").exists()]
    if taken and not replace_entry:
        raise LibraryError(
            f"The library has an entry {name} ({taken[0].name}). Give another name, or replace it."
        )
    path = taken[0] if taken else folder / f"{name}.yml"
    entry.check()
    parse_harness(entry.data, folder)
    folder.mkdir(parents=True, exist_ok=True)
    entry.header_yml = f"# Cable {name} of the connector library. Pure WireViz YAML.\n"
    written = entry.save(path)
    read_file(path)
    return written


# ---- search: connectors, devices and cables ------------------------------------------------------


def search_library(lib: Library, text: str = "", exclude: Sequence[str] = ()) -> list[LibraryItem]:
    """The devices, connectors and cables of `lib` that match `text`: each word of it is in the
    name or a part number (WireViz `pn`, `mpn`, sidecar `part_id`), or in another field that
    `LibraryEntry.matches` and `CableEntry.matches` read; case is ignored and an empty text
    matches all. A device is listed when its file holds more than one connector (a file with
    one connector is that connector), and it matches when its name or one of its connectors
    matches. The order is the order of the library files; in one file the device first, then
    its connectors, then its cables. `exclude`: as `devices`."""
    by_file: dict[Path, list[LibraryItem]] = {}
    for d in devices(lib, exclude):
        if len(d.entries) > 1 and (
            _has_words(text, (d.name,)) or any(e.matches(text) for e in d.entries)
        ):
            by_file.setdefault(d.file, []).append(LibraryItem(KINDS[0], d.name, d))
    for e in lib.entries:
        if e.matches(text):
            by_file.setdefault(e.file, []).append(LibraryItem(KINDS[1], e.name, e))
    for c in lib.cables:
        if c.matches(text):
            by_file.setdefault(c.file, []).append(LibraryItem(KINDS[2], c.name, c))
    order = {f: i for i, f in enumerate(entry_files(lib.folder))} if lib.folder.is_dir() else {}
    files = sorted(by_file, key=lambda f: (order.get(f, len(order)), f.name.casefold()))
    return [item for f in files for item in by_file[f]]


# ---- devices: an entry file with the connectors of one device ------------------------------------
# The columns of a device table, in this order; one row per pin.
DEVICE_COLUMNS = (
    "connector", "interface", "type", "pin", "function", "direction", "level", "description",
)  # fmt: skip
NEEDED_COLUMNS = ("connector", "pin")
_PIN_FIELDS = ("function", "direction", "level", "description")


class DeviceTableError(LibraryError):
    """A device table cannot be read. The message names the file and the row."""


@dataclass(frozen=True)
class Device:
    """One device of the library: the connectors of one entry file, in file order. `excluded`
    holds the connectors that `add_device` leaves out unless they are asked for."""

    name: str
    file: Path
    entries: tuple[LibraryEntry, ...]
    excluded: frozenset[str] = frozenset()

    @property
    def connectors(self) -> list[str]:
        return [e.connector for e in self.entries]

    def default(self) -> list[str]:
        """The connectors that `add_device` adds when none are named: all but the excluded."""
        return [c for c in self.connectors if c not in self.excluded]

    def entry(self, connector: str) -> LibraryEntry:
        for e in self.entries:
            if e.connector == connector:
                return e
        raise LibraryError(
            f"The device {self.name} has no connector {connector}; it has "
            f"{', '.join(self.connectors)}."
        )


def is_excluded(connector: str, patterns: Sequence[str]) -> bool:
    """True when a name or an `fnmatch` pattern of `patterns` matches `connector` (with case,
    the same on Linux and Windows)."""
    return any(fnmatchcase(connector, p) for p in patterns)


def devices(lib: Library, exclude: Sequence[str] = ()) -> list[Device]:
    """Each entry file of `lib` as a device, in the order of the library."""
    out: dict[Path, list[LibraryEntry]] = {}
    for e in lib.entries:
        out.setdefault(e.file, []).append(e)
    return [
        Device(
            path.stem,
            path,
            tuple(entries),
            frozenset(e.connector for e in entries if is_excluded(e.connector, exclude)),
        )
        for path, entries in out.items()
    ]


def find_device(lib: Library, name: str, exclude: Sequence[str] = ()) -> Device:
    """The device `name` of `lib`. Raises `LibraryError` with the reason when there is none."""
    for d in devices(lib, exclude):
        if d.name == name:
            return d
    for path, why in lib.problems:
        if path.stem == name:
            raise LibraryError(f"The device {name} cannot be read: {why}")
    raise LibraryError(f"The library {lib.folder} has no device {name}.")


def device_connector_name(device: str, connector: str) -> str:
    """The name of a device connector in a harness: `OBC` and `J101` -> `OBC_J101`."""
    return f"{device}_{connector}"


def add_device(
    doc: HarnessDoc, device: Device, connectors: Sequence[str] | None = None
) -> list[str]:
    """Add connectors of `device` to `doc`: the named `connectors` (an excluded one too), or by
    default `device.default()`. Each one gets the name `<DEVICE>_<CONNECTOR>`, a copy of the
    WireViz attributes and the sidecar data of the library (as `hds.library.add_entry`), and the
    sidecar `mates_device` (the device) and `mates_connector` (its name in the device). All or
    nothing: a name that is taken is a `DocError`, an unknown connector a `LibraryError`; then
    `doc` does not change. Returns the new names, in the order of the device."""
    wanted = list(dict.fromkeys(device.default() if connectors is None else connectors))
    if not wanted:
        raise LibraryError(
            f"No connector of {device.name} to add: all are excluded. Name the connectors."
        )
    for c in wanted:
        device.entry(c)  # an unknown connector: LibraryError
    order = [c for c in device.connectors if c in wanted]
    names = [device_connector_name(device.name, c) for c in order]
    taken = [n for n in names if n in doc.connectors or n in doc.cables]
    if taken:
        raise DocError(
            f"The name {taken[0]} is taken in the harness. Rename or remove that connector "
            "first; nothing was added."
        )
    before = doc.copy()
    try:
        for c, name in zip(order, names, strict=True):
            e = device.entry(c)
            meta = replace(e.connector_meta, mates_device=device.name, mates_connector=c)
            doc.insert_connector_as(name, e.attrs, connector_meta=meta, pin_meta=e.pin_meta)
    except Exception:
        doc.data, doc.meta = before.data, before.meta
        raise
    return names


# ---- a device made by hand or from a table -------------------------------------------------------


@dataclass(frozen=True)
class DevicePin:
    """One pin of a device connector and its sidecar data (None: not given)."""

    pin: str
    function: str | None = None
    direction: str | None = None
    level: str | None = None
    description: str | None = None


@dataclass(frozen=True)
class DeviceConnector:
    """One connector of a device: its name in the device (`J101`), the interface name, the
    connector type (WireViz `type`) and its pins."""

    id: str
    interface: str | None = None
    type: str | None = None
    pins: tuple[DevicePin, ...] = field(default_factory=tuple)


def device_doc(connectors: Sequence[DeviceConnector]) -> HarnessDoc:
    """The entry file of a device as a document: each connector with its type and pins and one
    connection set of its own (pure WireViz), and the sidecar with the interface names and the
    pin data. Raises `LibraryError` with the reason."""
    if not connectors:
        raise LibraryError("A device has at least one connector.")
    doc = HarnessDoc()
    for con in connectors:
        cid = con.id.strip() if con.id else ""
        if not con.pins:
            raise LibraryError(f"Connector {cid} has no pin.")
        seen: set[str] = set()
        pins: list[str] = []
        records: dict[str, PinMeta] = {}
        for p in con.pins:
            pin = (p.pin or "").strip()
            if not pin or pin != p.pin:
                raise LibraryError(
                    f"Connector {cid}: give each pin a name with no spaces at the ends."
                )
            if pin in seen:
                raise LibraryError(f"Connector {cid} has the pin {pin} twice.")
            seen.add(pin)
            pins.append(pin)
            raw = {k: getattr(p, k) for k in _PIN_FIELDS if getattr(p, k) not in (None, "")}
            try:
                rec = PinMeta.read(f"pins.{cid}.{pin}", raw)
            except MetaError as exc:
                raise LibraryError(str(exc)) from None
            if rec.to_dict():
                records[pin] = rec
        attrs: dict[str, object] = {}
        if con.type:
            attrs["type"] = con.type
        attrs["pins"] = [yaml_pin(p) for p in pins]
        try:  # the checks of a new name (letters, digits, _ + -; not taken) and of WireViz
            doc.insert_connector_as(
                cid,
                attrs,
                connector_meta=ConnectorMeta(interface=con.interface or None),
                pin_meta=records,
            )
        except ValueError as exc:  # DocError, HarnessError
            raise LibraryError(f"Connector {con.id or '(no name)'}: {exc}") from None
        doc.data["connections"].append([cid])
    return doc


def save_device(
    library_dir: str | Path,
    name: str,
    connectors: Sequence[DeviceConnector],
    *,
    replace_device: bool = False,
) -> tuple[Path, Path | None]:
    """Write the device `name` into the library folder: `<name>.yml` (pure WireViz: the
    connectors and one connection set for each) and, when there is data, `<name>.meta.yaml`
    (interface names and pin data). A device of that name is replaced only with
    `replace_device`. The folder is made when it does not exist. The file is read back as
    library entries before this returns. Raises `LibraryError` with the reason; then nothing is
    written."""
    name = check_name(name)
    folder = Path(library_dir)
    doc = device_doc(connectors)
    taken = [folder / f"{name}{s}" for s in ENTRY_SUFFIXES if (folder / f"{name}{s}").exists()]
    if taken and not replace_device:
        raise LibraryError(
            f"The library has an entry {name} ({taken[0].name}). Give another name, or replace it."
        )
    path = taken[0] if taken else folder / f"{name}.yml"
    try:
        doc.check()
        parse_harness(doc.data, folder)
    except ValueError as exc:  # HarnessError, MetaError
        raise LibraryError(f"WireViz cannot read the device {name}: {exc}") from None
    folder.mkdir(parents=True, exist_ok=True)
    doc.header_yml = f"# Device {name} of the connector library. Pure WireViz YAML.\n"
    written = doc.save(path)
    read_entries(path)
    return written


def read_device_table(path: str | Path) -> list[DeviceConnector]:
    """The connectors of a device table: a CSV file in UTF-8 with a header row of the columns
    `DEVICE_COLUMNS` (`connector` and `pin` are needed; case and spaces at the ends do not
    matter) and one row per pin. The connector, interface and type can be on each row of a
    connector or only on its first row. Strict: an unknown column, a column twice, a row without
    a pin, a direction that is not one of `DIRECTIONS`, a pin twice in one connector, or two
    different interfaces or types of one connector is a `DeviceTableError` with the row."""
    path = Path(path)
    if path.suffix.lower() != ".csv":
        raise DeviceTableError(f"{path.name}: give a .csv file (UTF-8).")
    try:
        text = path.read_bytes().decode("utf-8-sig")
    except UnicodeDecodeError:
        raise DeviceTableError(
            f"{path.name}: the file is not UTF-8 text. Save it as UTF-8."
        ) from None
    reader = csv.reader(io.StringIO(text, newline=""))
    head: list[str] | None = None
    order: list[str] = []
    found: dict[str, dict[str, object]] = {}
    current: str | None = None
    for row in reader:
        n = reader.line_num
        cells = [c.strip() for c in row]
        if not any(cells):
            continue
        where = f"{path.name}, row {n}"
        if head is None:
            head = [c.casefold() for c in cells]
            for c in head:
                if c not in DEVICE_COLUMNS:
                    raise DeviceTableError(
                        f"{where}: unknown column {c!r}; the columns are "
                        f"{', '.join(DEVICE_COLUMNS)}."
                    )
            twice = [c for c in head if head.count(c) > 1]
            if twice:
                raise DeviceTableError(f"{where}: the column {twice[0]} is there twice.")
            missing = [c for c in NEEDED_COLUMNS if c not in head]
            if missing:
                raise DeviceTableError(f"{where}: the column {missing[0]} is missing.")
            continue
        if len(cells) > len(head):
            raise DeviceTableError(f"{where}: the row has more cells than the header.")
        value = dict(zip(head, cells + [""] * (len(head) - len(cells)), strict=True))
        connector = value["connector"] or current
        if not connector:
            raise DeviceTableError(f"{where}: give the connector.")
        current = connector
        rec = found.setdefault(connector, {"pins": {}, "interface": None, "type": None})
        if connector not in order:
            order.append(connector)
        for key in ("interface", "type"):
            given = value.get(key) or None
            if given is None:
                continue
            if rec[key] is not None and rec[key] != given:
                raise DeviceTableError(
                    f"{where}: connector {connector} has the {key} {rec[key]!r} on an earlier "
                    f"row, not {given!r}."
                )
            rec[key] = given
        pin = value["pin"]
        if not pin:
            raise DeviceTableError(f"{where}: give the pin.")
        pins = rec["pins"]
        assert isinstance(pins, dict)
        if pin in pins:
            raise DeviceTableError(
                f"{where}: connector {connector} has the pin {pin} on row {pins[pin][0]} already."
            )
        direction = value.get("direction") or None
        if direction is not None and direction not in DIRECTIONS:
            raise DeviceTableError(
                f"{where}: direction: give one of {', '.join(DIRECTIONS)}, or leave it empty."
            )
        pins[pin] = (
            n,
            DevicePin(
                pin,
                function=value.get("function") or None,
                direction=direction,
                level=value.get("level") or None,
                description=value.get("description") or None,
            ),
        )
    if head is None:
        raise DeviceTableError(f"{path.name}: the file has no header row.")
    if not order:
        raise DeviceTableError(f"{path.name}: the file has no pin rows.")
    out = []
    for cid in order:
        rec = found[cid]
        pins = rec["pins"]
        assert isinstance(pins, dict)
        out.append(
            DeviceConnector(
                cid,
                interface=rec["interface"] if isinstance(rec["interface"], str) else None,
                type=rec["type"] if isinstance(rec["type"], str) else None,
                pins=tuple(p for _n, p in pins.values()),
            )
        )
    return out


def import_device(
    table: str | Path, library_dir: str | Path, name: str, *, replace_device: bool = False
) -> tuple[Path, Path | None]:
    """Read the device table `table` (`read_device_table`) and write the device `name` into the
    library folder (`save_device`). Nothing is written when a row has a problem."""
    return save_device(library_dir, name, read_device_table(table), replace_device=replace_device)
