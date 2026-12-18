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
library (`J3` -> `J1`, `J2`, ...); a connector of a device gets `<DEVICE>_<CONNECTOR>` and its
mates, as `add_device` gives them (HF4-05).

Devices: an entry file with the connectors of one device (a board) is a device; the device name
is the file name (`OBC.yml` holds J1, J2, J101, J102, ...). The file stays pure WireViz; the
interface name of each connector (`connectors.<c>.interface`) and the function, direction, level
and description of each pin are in its sidecar. `add_device` adds the connectors of a device to
a harness in one call, each with the name `<DEVICE>_<CONNECTOR>` (`OBC_J101`) and the sidecar
`mates_device` and `mates_connector`; a name that is taken is an error and nothing is renamed.
The connectors that `config/library.json` `exclude` names (the interdeck connectors, for
example) are left out unless they are asked for; there is no built-in list. A device can come
from a table (`read_device_table`: CSV in UTF-8, or the first sheet of an `.ods` file), from the
connector parts of a KiCad netlist (`read_kicad_netlist`, `import_kicad`; a person ticks the
connectors that go off the board) or be made by hand; `save_device` writes it. An entry file with
no connector and no cable (`connectors: {}`) is a device with no ports yet (`Library.empty`): the
last port removed on the System tab leaves it so, and the block keeps its device (HF2-21).
`add_device` refuses it with a plain message; a device goes only in Devices….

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
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field, fields, replace
from fnmatch import fnmatchcase
from pathlib import Path
from typing import Any, NoReturn

import yaml

from hds.adapter import load_harness, parse_harness
from hds.config import KicadSettings
from hds.drc import PART_ATTRS, SIDE_WORDS, PartSide, changed_side, differences, part_of, side_hash
from hds.meta import (
    DIRECTIONS,
    ICD_FIELDS,
    PART_FIELDS,
    ConnectorMeta,
    Meta,
    MetaError,
    PinMeta,
    WireMeta,
)
from hds.odf_read import OdsError, ods_rows
from hds.pin_rows import natural_key
from hds.sexpr import SexprError, SList, read_sexpr
from hds.yaml_writer import DocError, HarnessDoc, check_colour, normalise, yaml_pin

ENTRY_SUFFIXES = (".yml", ".yaml")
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
    # the entry files with no connector and no cable: devices with no ports yet (HF2-21)
    empty: list[Path] = field(default_factory=list)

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
    `MetaError` or `OSError` when it cannot be read. A file that holds nothing but empty
    `connectors`, `cables` and `connections` (`{}`, `connectors: {}`) gives two empty lists: a
    device with no ports yet (HF2-21); another file with no connector and no cable raises
    `LibraryError`."""
    path = Path(path)
    view = load_harness(path)
    doc = HarnessDoc(normalise(view.yaml_data, path.parent), view.meta)
    if not doc.connectors and not doc.cables and not _no_items(view.yaml_data):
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


def _no_items(data: object) -> bool:
    """True when the WireViz data of an entry file holds nothing but empty `connectors`,
    `cables` and `connections`: a device with no ports (HF2-21), not a file of something else."""
    if not isinstance(data, Mapping):
        return data is None
    keys = {"connectors", "cables", "connections"}
    return all(
        k in keys and not v and isinstance(v, dict | list | type(None)) for k, v in data.items()
    )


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
        if not connectors and not cables:
            lib.empty.append(path)
        lib.entries.extend(connectors)
        lib.cables.extend(cables)
    return lib


def prefix_of(connector: str) -> str:
    """The letters of a connector name without the number at its end (`J12` -> `J`)."""
    m = re.match(r"^(.*?)\d*$", connector)
    prefix = m.group(1) if m else ""
    return prefix or DEFAULT_PREFIX


def entry_device(entry: LibraryEntry) -> str | None:
    """The device that the connector of `entry` belongs to: the name of its entry file when the
    file holds more than one item (`PCDU:J4`) or when the sidecar of the connector says where it
    sits on a device (`interface`, `box_type` or `box_gender`). None for a plain part entry
    (`D38`)."""
    m = entry.connector_meta
    if ":" in entry.name or m.interface or m.box_type or m.box_gender:
        return entry.file.stem
    return None


def add_entry(doc: HarnessDoc, entry: LibraryEntry, name: str | None = None) -> str:
    """Add the connector of `entry` to `doc` with the next free name (or the name `name`) and
    its sidecar data; the sidecar `library` names the entry and `library_hash` records it as it
    is now (the rule library-drift compares the two later and tells which side changed).
    A connector of a device (`entry_device`) is added as `add_device` adds it (HF4-05): the
    name `<DEVICE>_<CONNECTOR>` (`PCDU_J4`) and the sidecar `mates_device` and
    `mates_connector`; a plain part gets the next free name with its letters (`J3`).
    Its picture (a relative `image.src`) is read from the folder of the entry file; a save of
    `doc` copies it next to the harness (`hds.yaml_writer`). Returns the new name. Raises
    `DocError` (also for a `name` that is taken) or `HarnessError`; then `doc` does not
    change."""
    meta = replace(entry.connector_meta, library=entry.name, library_hash=entry_hash(entry))
    device = entry_device(entry)
    if device is not None:
        meta = replace(meta, mates_device=device, mates_connector=entry.connector)
        if name is None:
            name = device_connector_name(device, entry.connector)
            if name in doc.connectors or name in doc.cables:
                raise DocError(
                    f"The name {name} is taken in the harness: {entry.name} is in it already. "
                    "Rename that connector first, or give another name; nothing was added."
                )
    if name is not None:
        return doc.insert_connector_as(
            name, entry.attrs, connector_meta=meta, pin_meta=entry.pin_meta, base=entry.file.parent
        )
    return doc.insert_connector(
        entry.attrs,
        prefix_of(entry.connector),
        connector_meta=meta,
        pin_meta=entry.pin_meta,
        base=entry.file.parent,
    )


def next_entry_name(doc: HarnessDoc, entry: LibraryEntry) -> str:
    """The name that `add_entry` gives the connector of `entry` in `doc`: `PCDU_J4` for a
    connector of a device, else the next free name with its letters (`J3`)."""
    device = entry_device(entry)
    if device is not None:
        return device_connector_name(device, entry.connector)
    return doc.next_id(prefix_of(entry.connector))


MAX_ADD = 50  # the most connectors that `add_entries` adds at one time


def add_entries(doc: HarnessDoc, entry: LibraryEntry, count: int) -> list[str]:
    """Add the connector of `entry` `count` times (1 to 50), each with the next free name and
    its sidecar data. Returns the new names in order. All or nothing: on an error (a
    `LibraryError` for a bad count, else `DocError` or `HarnessError`) `doc` does not change."""
    if isinstance(count, bool) or not isinstance(count, int) or not 1 <= count <= MAX_ADD:
        raise LibraryError(f"Add 1 to {MAX_ADD} connectors at one time, not {count}.")
    device = entry_device(entry)
    if device is not None and count > 1:
        raise LibraryError(
            f"{entry.name} is a connector of the device {device}: it is added once, as "
            f"{device_connector_name(device, entry.connector)}. Add 1."
        )
    names: list[str] = []
    try:
        for _ in range(count):
            names.append(add_entry(doc, entry))
    except ValueError:
        for name in reversed(names):
            doc.remove_connector(name)
        raise
    return names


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
    return HarnessDoc(data, meta, base=doc.base, pictures=doc.pictures)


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
    not exist. Returns the files written. The pictures of the connector are copied into the
    folder (`HarnessDoc.save`). The file is read back as an entry before this returns, so a file
    that WireViz refuses is reported."""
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
    folder.mkdir(parents=True, exist_ok=True)
    written = entry.save(path)
    read_entries(path)
    return written


def record_saved_entry(doc: HarnessDoc, connector: str, path: str | Path) -> bool:
    """After `save_entry` wrote the connector `connector` of `doc` to the entry file `path`:
    when the sidecar `library` of the connector names that entry (Save to library under its
    own entry name, to correct the library from the harness), record the hash of the entry as
    saved in `library_hash`, so the connector matches its entry and the next library change
    reads as side "library" (HF3-02). True when `doc` changed; False when the connector names
    another entry, no entry, or has that hash already."""
    path = Path(path)
    rec = doc.meta.connector(connector) if connector in doc.connectors else None
    if rec is None or rec.library != path.stem:
        return False
    entries = [e for e in read_entries(path) if e.name == path.stem]
    if not entries:
        return False
    new = entry_hash(entries[0])
    if rec.library_hash == new:
        return False
    doc.meta.connectors[connector] = replace(rec, library_hash=new)
    return True


# ---- library drift: take the library version ---------------------------------------------------

# The WireViz lists of a connector with one value per pin.
_PIN_LISTS = ("pinlabels", "pincolors")


def entry_side(entry: LibraryEntry) -> PartSide:
    """The library entry as the rule library-drift reads it."""
    return PartSide(
        part_of(entry.attrs), entry.pins, entry.signals, entry.connector_meta, entry.pin_meta
    )


def doc_side(doc: HarnessDoc, cid: str) -> PartSide:
    """The connector `cid` of `doc` as the rule library-drift reads it."""
    return PartSide(
        part_of(doc.connectors[cid]),
        tuple(doc.pins(cid)),
        doc.signals(cid),
        doc.meta.connector(cid),
        dict(doc.meta.pins.get(cid, {})),
    )


def entry_hash(entry: LibraryEntry) -> str:
    """The short hash of the library entry as it is now: the sidecar `library_hash` of a
    connector added or updated from it (`hds.drc.library_rules.side_hash`)."""
    return side_hash(entry_side(entry))


def changed(doc: HarnessDoc, cid: str, entry: LibraryEntry) -> str | None:
    """Which side changed since the connector `cid` of `doc` was added from `entry`: "library",
    "here" or "both" (`hds.drc.library_rules.changed_side`), or None when the sidecar has no
    `library_hash` or neither side changed."""
    return changed_side(doc_side(doc, cid), entry_side(entry), doc.meta.connector(cid).library_hash)


class ChangedHere(LibraryError):
    """`update_entry` without `force` on a connector that was changed in the harness since the
    add: the update would undo that edit. `found` lists what the update would overwrite."""

    def __init__(self, cid: str, entry: str, side: str, found: list[str]) -> None:
        self.found = found
        self.side = side
        lines = "\n".join(f"  {line}" for line in found)
        super().__init__(
            f"{cid} differs from its library entry {entry} ({SIDE_WORDS[side]}). The update "
            f"would overwrite:\n{lines}\nGive --force to take the library version anyway; "
            "nothing was changed."
        )


def drift(doc: HarnessDoc, cid: str, entry: LibraryEntry) -> list[str]:
    """What differs between the connector `cid` of `doc` and the library entry `entry`, in the
    words of the rule library-drift; empty when they match."""
    return differences(doc_side(doc, cid), entry_side(entry))


def _updated_attrs(
    old: Mapping[str, Any], old_pins: list[str], entry: LibraryEntry
) -> dict[str, Any]:
    """The WireViz attributes of a connector after it takes the library version: the entry's
    attributes and pins; a pin label that the entry does not give stays (the harness's signal);
    an attribute that the entry does not give and that names no part (notes, loops, ...) stays."""
    new: dict[str, Any] = {
        k: copy.deepcopy(v) for k, v in entry.attrs.items() if k not in ("pincount", *_PIN_LISTS)
    }
    pins = list(entry.pins)
    if entry.attrs.get("style") != "simple":  # a splice has its one pin without `pins`
        new["pins"] = [yaml_pin(p) for p in pins]
    mine = dict(zip(old_pins, old.get("pinlabels") or [], strict=False))
    theirs = dict(zip(pins, entry.attrs.get("pinlabels") or [], strict=False))
    labels = [theirs.get(p) or mine.get(p) or "" for p in pins]
    if any(labels):
        new["pinlabels"] = labels
    if "pincolors" in entry.attrs:
        new["pincolors"] = copy.deepcopy(entry.attrs["pincolors"])
    elif "pincolors" in old and old_pins == pins:
        new["pincolors"] = copy.deepcopy(old["pincolors"])
    skip = {*PART_ATTRS, "pins", "pincount", *_PIN_LISTS}
    for k, v in old.items():
        if k not in new and k not in skip:
            new[k] = copy.deepcopy(v)
    return new


def update_entry(
    doc: HarnessDoc, cid: str, entry: LibraryEntry, *, force: bool = False
) -> list[str]:
    """Take the library version of the connector `cid` of `doc`, whose sidecar `library` names
    `entry`: the WireViz attributes and pins of the entry, its pin labels, its part fields
    (`PART_FIELDS`), the interface fields and the pin data that it gives. What belongs to the
    place of the connector in this harness stays: its name, wires, mates, label, check record,
    the pin labels and pin data that the entry does not give. Returns what differed (the words
    of the rule library-drift); empty when the connector matches the entry, and then `doc` does
    not change. All or nothing: a pin with a wire that the entry does not have, or a result that
    WireViz refuses, raises `DocError` or `HarnessError`, and `doc` does not change. When the
    sidecar `library_hash` shows that the connector was changed in the harness since the add
    (`changed`: "here" or "both"), the update raises `ChangedHere` unless `force` is given, so a
    deliberate edit is not lost without a word. The update records the hash of `entry` in
    `library_hash`."""
    if cid not in doc.connectors:
        raise DocError(f"There is no connector {cid}.")
    named = doc.meta.connector(cid).library
    if not named:
        raise DocError(
            f"{cid} names no library entry (sidecar connectors.{cid}.library); add the connector "
            "from the library, or write the entry name into the sidecar."
        )
    if named != entry.name:
        raise DocError(f"{cid} names the library entry {named}, not {entry.name}.")
    found = drift(doc, cid, entry)
    if not found:
        return []
    side = changed(doc, cid, entry)
    if side in ("here", "both") and not force:
        assert side is not None
        raise ChangedHere(cid, entry.name, side, found)
    old_pins = doc.pins(cid)
    for pin in old_pins:
        if pin in entry.pins:
            continue
        wires = doc.wires_at(cid, pin)
        if wires:
            n = len(wires)
            raise DocError(
                f"pin {pin} of {cid} has {n} wire{'' if n == 1 else 's'}, and the library entry "
                f"{entry.name} has no pin {pin}. Move or delete the wires first; nothing was "
                "changed."
            )
    before = doc.copy()
    try:
        doc.connectors[cid] = _updated_attrs(doc.connectors[cid], old_pins, entry)
        part = {"connectors": {cid: doc.connectors[cid]}, "connections": [[cid]]}
        pictures = doc.new_pictures(part, entry.file.parent)
        doc.pictures.update(pictures)
        values: dict[str, Any] = {f: getattr(entry.connector_meta, f) for f in PART_FIELDS}
        values["library_hash"] = entry_hash(entry)
        for f in ICD_FIELDS:
            if getattr(entry.connector_meta, f) is not None:
                values[f] = getattr(entry.connector_meta, f)
        doc.meta.connectors[cid] = replace(doc.meta.connector(cid), **values)
        old_pin_meta = doc.meta.pins.get(cid, {})
        pin_meta: dict[str, PinMeta] = {}
        for pin in entry.pins:
            given = {
                f.name: v
                for f in fields(PinMeta)
                if (v := getattr(entry.pin(pin), f.name)) is not None
            }
            record = replace(old_pin_meta.get(pin, PinMeta()), **given)
            if record.to_dict():
                pin_meta[pin] = record
        if pin_meta:
            doc.meta.pins[cid] = pin_meta
        else:
            doc.meta.pins.pop(cid, None)
        doc.check()
    except Exception:
        doc.data, doc.meta, doc.pictures = before.data, before.meta, before.pictures
        raise
    return found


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
    gauge and part data. Its picture is read from the folder of the entry file, as for
    `add_entry`. All or nothing: a name that is taken or that cannot be a name is a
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
    part = {"cables": {cid: copy.deepcopy(attrs)}, "connections": sets}
    pictures = doc.new_pictures(part, entry.file.parent)
    doc.parse(part, pictures)  # WireViz checks it
    wires = _cable_wire_meta(entry.wire_meta)
    unknown = sorted(w for w in wires if w != "s" and not (w.isdigit() and 1 <= int(w) <= count))
    if unknown or ("s" in wires and not attrs.get("shield")):
        bad = unknown[0] if unknown else "s"
        raise DocError(
            f"The wire data names wire {bad}, which the cable {entry.name} does not have."
        )
    doc.cables[cid] = attrs  # only now: nothing above changed the document
    doc.pictures.update(pictures)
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
    return HarnessDoc(data, meta, base=doc.base, pictures=doc.pictures)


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
    is made when it does not exist; the picture of the cable is copied into it. The file is read
    back as a library entry before this returns. Returns the files written."""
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
# The WireViz attributes of a device connector that a device table, "New device…" and "Save as
# device…" give by name (the part of the harness side): `DeviceConnector` fields of these names.
DEVICE_ATTRS = ("type", "subtype", "pn", "manufacturer", "mpn")
# The sidecar fields of a device connector that a device table and the Workbench give by name, in
# the order of their columns (besides `interface`): the box side, the part, the ICD.
DEVICE_FIELDS = (
    "box_type", "box_gender", "part_id", "icd_doc", "icd_version", "icd_link", "depth_mm",
    "length_to", "max_mating_cycles", "rows",
)  # fmt: skip
# The sidecar fields of a pin that `DevicePin` gives by name.
DEVICE_PIN_FIELDS = (
    "function", "direction", "level", "role", "current_a", "description", "contact_part", "notes",
)  # fmt: skip
# The sidecar fields of a connector that "Save as device…" (`device_from_harness`) takes into the
# device: the interface, the ICD, the box side and the part. The others belong to the place of the
# connector in one harness (the mates, the label, the record of a check, the requirements).
DEVICE_KEPT = (*ICD_FIELDS, *PART_FIELDS)
PLACE_PIN_FIELDS = ("shared",)  # several wires on the pin by design: a fact of one harness
# The WireViz attributes of a connector with one value per pin, or the pins themselves: a device
# connector gives them as its pins (`DevicePin.signal`, `DevicePin.colour`).
_PIN_ATTRS = ("pins", "pincount", "pinlabels", "pincolors")
# The columns of a device table; one row per pin. The first eight are those of HDS 6.0; the
# others came with "Save as device…" (the box side, the part, the ICD, the pin role and current).
DEVICE_COLUMNS = (
    "connector", "interface", "type", "pin", "function", "direction", "level", "description",
    "subtype", "pn", "manufacturer", "mpn", *DEVICE_FIELDS,
    "signal", "colour", "role", "current_a", "contact_part", "notes",
)  # fmt: skip
NEEDED_COLUMNS = ("connector", "pin")
# The columns of a device table that belong to the connector (not to one pin).
CONNECTOR_COLUMNS = ("interface", *DEVICE_ATTRS, *DEVICE_FIELDS)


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
    """Each entry file of `lib` with connectors as a device, in the order of the library, and
    each file with no item as a device with no ports (HF2-21), in the order of the files."""
    out: dict[Path, list[LibraryEntry]] = {}
    for e in lib.entries:
        out.setdefault(e.file, []).append(e)
    for path in lib.empty:
        out.setdefault(path, [])
    order = {p: n for n, p in enumerate(entry_files(lib.folder))} if lib.empty else {}
    items = sorted(out.items(), key=lambda kv: order.get(kv[0], 0)) if order else out.items()
    return [
        Device(
            path.stem,
            path,
            tuple(entries),
            frozenset(e.connector for e in entries if is_excluded(e.connector, exclude)),
        )
        for path, entries in items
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
    WireViz attributes and the sidecar data of the library (as `hds.library.add_entry`, with the
    sidecar `library`), and the
    sidecar `mates_device` (the device) and `mates_connector` (its name in the device). All or
    nothing: a name that is taken is a `DocError`, an unknown connector a `LibraryError`; then
    `doc` does not change. Returns the new names, in the order of the device."""
    if not device.entries:
        raise LibraryError(
            f"The device {device.name} has no connector yet: add its ports on the System tab "
            "(right-click the block > Add port…) or in Devices…, then add it to the harness."
        )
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
            meta = replace(
                e.connector_meta,
                mates_device=device.name,
                mates_connector=c,
                library=e.name,
                library_hash=entry_hash(e),
            )
            doc.insert_connector_as(
                name, e.attrs, connector_meta=meta, pin_meta=e.pin_meta, base=e.file.parent
            )
    except Exception:
        doc.data, doc.meta, doc.pictures = before.data, before.meta, before.pictures
        raise
    return names


# ---- a device made by hand or from a table -------------------------------------------------------


@dataclass(frozen=True)
class DevicePin:
    """One pin of a device connector and its data (None or "": not given). `signal` and `colour`
    are WireViz (`pinlabels`, `pincolors`); the others are sidecar fields of the pin, where the
    text of a number (`current_a`) is read as the number. `extra` holds other sidecar fields of
    the pin as they were read (an edit of a device keeps them)."""

    pin: str
    function: str | None = None
    direction: str | None = None
    level: str | None = None
    description: str | None = None
    signal: str | None = None
    colour: str | None = None
    role: str | None = None
    current_a: str | float | None = None
    contact_part: str | None = None
    notes: str | None = None
    extra: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class DeviceConnector:
    """One connector of a device: its name in the device (`J101`), the interface name, the
    WireViz attributes of the part (`DEVICE_ATTRS`: type, subtype, pn, manufacturer, mpn), its
    pins, and the sidecar fields of the box side, the part and the ICD in `fields` (keys of
    `hds.meta.ConnectorMeta`, such as `DEVICE_FIELDS`; the text of a number is read as the
    number). `attrs` holds other WireViz attributes as they were read (a picture, notes), and
    `base` the folder that a relative picture is in."""

    id: str
    interface: str | None = None
    type: str | None = None
    pins: tuple[DevicePin, ...] = field(default_factory=tuple)
    pn: str | None = None
    subtype: str | None = None
    manufacturer: str | None = None
    mpn: str | None = None
    fields: Mapping[str, Any] = field(default_factory=dict)
    attrs: Mapping[str, Any] = field(default_factory=dict)
    base: Path | None = None


def _given(value: object) -> bool:
    return value is not None and value != ""


_NUMBER_KINDS: dict[type, dict[str, type]] = {}


def _number_kind(cls: type, key: str) -> type | None:
    """`int` or `float` when the field `key` of the sidecar record `cls` is a number."""
    if cls not in _NUMBER_KINDS:
        kinds: dict[str, type] = {}
        for f in fields(cls):
            kind = str(f.type)
            if kind.startswith("int"):
                kinds[f.name] = int
            elif kind.startswith("float"):
                kinds[f.name] = float
        _NUMBER_KINDS[cls] = kinds
    return _NUMBER_KINDS[cls].get(key)


def _typed(cls: type, key: str, value: object, where: str) -> object:
    """`value` of the sidecar field `key` of `cls`: the text of a number becomes the number (a
    table cell holds text). The checks of the field itself are those of `hds.meta`."""
    kind = _number_kind(cls, key)
    if kind is None or not isinstance(value, str):
        return value
    text = value.strip()
    try:
        return kind(text)
    except ValueError:
        what = "a whole number" if kind is int else "a number"
        raise LibraryError(f"{where}: {key}: give {what}, not '{text}'.") from None


def _device_pin_record(cid: str, p: DevicePin) -> PinMeta:
    where = f"Connector {cid}, pin {p.pin}"
    raw = {k: v for k, v in p.extra.items() if _given(v)}
    for k in DEVICE_PIN_FIELDS:
        v = getattr(p, k)
        if _given(v):
            raw[k] = _typed(PinMeta, k, v.strip() if isinstance(v, str) else v, where)
    try:
        rec: PinMeta = PinMeta.read(f"pins.{cid}.{p.pin}", raw)
    except MetaError as exc:
        raise LibraryError(str(exc)) from None
    return rec


def _device_connector_record(con: DeviceConnector, cid: str, pins: list[str]) -> ConnectorMeta:
    where = f"Connector {cid}"
    raw = {
        k: _typed(ConnectorMeta, k, v.strip() if isinstance(v, str) else v, where)
        for k, v in con.fields.items()
        if _given(v)
    }
    if _given(con.interface):
        raw["interface"] = str(con.interface).strip()
    try:
        rec: ConnectorMeta = ConnectorMeta.read(f"connectors.{cid}", raw)
    except MetaError as exc:
        raise LibraryError(str(exc)) from None
    missing = rec.rows.missing(pins) if rec.rows is not None else []
    if missing:
        raise LibraryError(f"{where}: the pin rows name the pin {missing[0]}, which it lacks.")
    return rec


def _device_attrs(con: DeviceConnector, cid: str, pins: list[str]) -> dict[str, Any]:
    """The WireViz attributes of a device connector: its own, then the pins, their labels and
    colours."""
    attrs = {k: copy.deepcopy(v) for k, v in con.attrs.items() if k not in _PIN_ATTRS}
    for k in DEVICE_ATTRS:
        v = getattr(con, k)
        if _given(v):
            attrs[k] = str(v).strip()
        else:
            attrs.pop(k, None)
    attrs["pins"] = [yaml_pin(p) for p in pins]
    signals = [(p.signal or "").strip() for p in con.pins]
    if any(signals):
        attrs["pinlabels"] = signals
    colours = []
    for p in con.pins:
        try:
            colours.append(check_colour(str(p.colour)) if _given(p.colour) else "")
        except DocError as exc:
            raise LibraryError(f"Connector {cid}, pin {p.pin}: {exc}") from None
    if any(colours):
        attrs["pincolors"] = colours
    return attrs


def device_doc(connectors: Sequence[DeviceConnector]) -> HarnessDoc:
    """The entry file of a device as a document: each connector with its WireViz attributes
    (type, subtype, part numbers, pins, pin labels, pin colours, the others it holds) and one
    connection set of its own (pure WireViz), and the sidecar with the interface, the fields of
    the box side, the part and the ICD, and the pin data. Raises `LibraryError` with the
    reason."""
    if not connectors:
        raise LibraryError("A device has at least one connector.")
    doc = HarnessDoc()
    for con in connectors:
        cid = con.id.strip() if con.id else ""
        if not con.pins:
            raise LibraryError(f"Connector {cid} has no pin.")
        seen: set[str] = set()
        pins: list[str] = []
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
        records = {}
        for p in con.pins:
            rec = _device_pin_record(cid, p)
            if rec.to_dict():
                records[p.pin] = rec
        attrs = _device_attrs(con, cid, pins)
        meta = _device_connector_record(con, cid, pins)
        try:  # the checks of a new name (letters, digits, _ + -; not taken) and of WireViz
            doc.insert_connector_as(
                cid, attrs, connector_meta=meta, pin_meta=records, base=con.base
            )
        except ValueError as exc:  # DocError, HarnessError
            raise LibraryError(f"Connector {con.id or '(no name)'}: {exc}") from None
        doc.data["connections"].append([cid])
    return doc


def _device_connector(
    cid: str,
    attrs: Mapping[str, Any],
    pins: Sequence[str],
    connector_meta: ConnectorMeta,
    pin_meta: Mapping[str, PinMeta],
    *,
    base: Path | None,
    keep: Sequence[str] | None = None,
    leave_out_pin: Sequence[str] = (),
) -> DeviceConnector:
    """A connector as `DeviceConnector`, with all its data, but of the sidecar connector fields
    only `keep` (None: all) and not the pin fields `leave_out_pin`."""
    labels = list(attrs.get("pinlabels", []))
    colours = list(attrs.get("pincolors", []))
    device_pins = []
    for i, pin in enumerate(pins):
        rec = pin_meta.get(pin, PinMeta()).to_dict()
        named = {k: rec.pop(k) for k in DEVICE_PIN_FIELDS if k in rec}
        extra = {k: v for k, v in rec.items() if k not in leave_out_pin}
        device_pins.append(
            DevicePin(
                pin,
                signal=str(labels[i]) if i < len(labels) and _given(labels[i]) else None,
                colour=str(colours[i]) if i < len(colours) and _given(colours[i]) else None,
                extra=extra,
                **named,
            )
        )
    side = connector_meta.to_dict()
    interface = side.pop("interface", None)
    given = {k: (str(v) if _given(v) else None) for k, v in attrs.items() if k in DEVICE_ATTRS}
    return DeviceConnector(
        cid,
        interface=None if interface is None else str(interface),
        pins=tuple(device_pins),
        fields={k: v for k, v in side.items() if keep is None or k in keep},
        attrs={
            k: copy.deepcopy(v)
            for k, v in attrs.items()
            if k not in DEVICE_ATTRS and k not in _PIN_ATTRS
        },
        base=base,
        **given,
    )


def device_connectors(device: Device) -> list[DeviceConnector]:
    """The connectors of the library device `device` with all their data, as `save_device`
    writes them again (an edit of the device in the Workbench)."""
    return [
        _device_connector(
            e.connector,
            e.attrs,
            e.pins,
            e.connector_meta,
            e.pin_meta,
            base=e.file.parent,
        )
        for e in device.entries
    ]


def read_device(library_dir: str | Path, name: str) -> list[DeviceConnector]:
    """The connectors of the device `name` of the library folder, as `device_connectors` gives
    them (an empty list: no such device). Raises `LibraryError` when it cannot be read."""
    if device_file(library_dir, name) is None:
        return []
    return device_connectors(find_device(load_library(library_dir), name))


def merged_device(
    old: Sequence[DeviceConnector], new: Sequence[DeviceConnector]
) -> list[DeviceConnector]:
    """The device `old` with the connectors of `new` put in (HF2-03, "Update J1 in OBC"): a
    connector of the same name takes the place of the old one, another one comes at the end;
    the other connectors of `old` stay as they are."""
    given = {c.id: c for c in new}
    out = [given.pop(c.id, c) for c in old]
    return out + list(given.values())


def harnesses_using_device(folder: str | Path, name: str) -> list[str]:
    """The harnesses of the project folder `folder` (by file name without `.yml`) whose sidecar
    names a connector of the library device `name` (`library: NAME:CONNECTOR`): the harnesses
    that a change of the device concerns (HF2-11). A sidecar that cannot be read is left out."""
    out: list[str] = []
    for path in sorted(Path(folder).glob("*.meta.yaml")):
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, yaml.YAMLError):
            continue
        connectors = data.get("connectors") if isinstance(data, dict) else None
        if not isinstance(connectors, dict):
            continue
        for record in connectors.values():
            entry = record.get("library") if isinstance(record, dict) else None
            if isinstance(entry, str) and entry.split(":", 1)[0].strip() == name:
                out.append(path.name.removesuffix(".meta.yaml"))
                break
    return out


def device_from_harness(
    doc: HarnessDoc, connectors: Sequence[str]
) -> tuple[str, list[DeviceConnector]]:
    """The connectors `connectors` of the harness `doc` as the connectors of one device ("Save
    as device…"), in the order of the harness, and the device name they mate (`mates_device`
    when all name the same one; else ""). A connector keeps its WireViz attributes, its pins
    with their labels, colours and data, and the sidecar fields of the box side, the part and
    the ICD (`DEVICE_KEPT`); the fields of its place in the harness (the mates, the label, the
    record of a check, the requirements, `PLACE_PIN_FIELDS`) stay in the harness. Its name in the
    device is `mates_connector` (or the harness name without `<DEVICE>_`), else its harness
    name. Raises `LibraryError` for no connector or an unknown one."""
    wanted = list(dict.fromkeys(connectors))
    if not wanted:
        raise LibraryError("Select the connectors of the device in the harness.")
    unknown = [c for c in wanted if c not in doc.connectors]
    if unknown:
        raise LibraryError(f"The harness has no connector {unknown[0]}.")
    order = [c for c in doc.connectors if c in wanted]
    mated = {doc.meta.connector(c).mates_device for c in order}
    device = next(iter(mated)) if len(mated) == 1 else None
    out: list[DeviceConnector] = []
    taken: set[str] = set()
    for cid in order:
        meta = doc.meta.connector(cid)
        name = meta.mates_connector if meta.mates_device and meta.mates_connector else None
        if name is None and meta.mates_device and cid.startswith(f"{meta.mates_device}_"):
            name = cid.removeprefix(f"{meta.mates_device}_")
        if not name or name in taken:
            name = cid
        taken.add(name)
        out.append(
            _device_connector(
                name,
                doc.connectors[cid],
                doc.pins(cid),
                meta,
                doc.meta.pins.get(cid, {}),
                base=doc.base,
                keep=DEVICE_KEPT,
                leave_out_pin=PLACE_PIN_FIELDS,
            )
        )
    return (device or ""), out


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


# ---- the ports of a block: connectors of its device, one at a time (System tab) ----------------

PORT_PINS = ("1",)  # the one pin of a port added on a block, to fill in (WireViz needs one pin)


def device_file(library_dir: str | Path, name: str) -> Path | None:
    """The entry file of the device `name` in the library folder (None: there is none)."""
    folder = Path(library_dir)
    for s in ENTRY_SUFFIXES:
        if (folder / f"{name}{s}").is_file():
            return folder / f"{name}{s}"
    return None


def _device_files(path: Path) -> tuple[Path, Path]:
    return path, path.with_name(f"{path.stem}.meta.yaml")


def snapshot(library_dir: str | Path, name: str) -> dict[Path, bytes | None]:
    """The bytes of the entry file of the device `name` and of its sidecar (None: no file), so
    that an undo can write them back with `restore`."""
    path = device_file(library_dir, name) or Path(library_dir) / f"{name}.yml"
    return {p: (p.read_bytes() if p.is_file() else None) for p in _device_files(path)}


def restore(files: Mapping[Path, bytes | None]) -> None:
    """Write back the files of a `snapshot` (a None removes the file)."""
    from hds.files import atomic_write_bytes

    for path, data in files.items():
        if data is None:
            path.unlink(missing_ok=True)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            atomic_write_bytes(path, data, backup=False)


def restore_checked(
    expect: Mapping[Path, bytes | None], files: Mapping[Path, bytes | None]
) -> tuple[list[Path], list[Path]]:
    """Write back the files of a `snapshot` (an undo or a redo of a port step), but only when
    each file still holds `expect` (the bytes the step left, None: no file), byte for byte:
    a device file that changed since (Devices…, Edit device…, a text editor) is left as it is
    (HF2-01). The old content of a file that is replaced or removed stays in `<file>.bak`.
    Returns (the files written or removed, the files that changed since and were left); when
    one file of the device changed, none is written."""
    from hds.files import atomic_write_bytes, remove_with_backup

    left = [p for p in files if _bytes(p) != expect.get(p)]
    if left:
        return [], left
    done: list[Path] = []
    for path, data in files.items():
        if data == expect.get(path):
            continue
        if data is None:
            remove_with_backup(path)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            atomic_write_bytes(path, data, backup=True)
        done.append(path)
    return done, []


def _bytes(path: Path) -> bytes | None:
    try:
        return path.read_bytes() if path.is_file() else None
    except OSError:
        return b""  # cannot be read: never the bytes of a step


def _load_device(library_dir: str | Path, name: str) -> tuple[HarnessDoc, Path]:
    path = device_file(library_dir, name)
    if path is None:
        raise LibraryError(f"The library {library_dir} has no device {name}.")
    try:
        return HarnessDoc.load(path), path
    except ValueError as exc:  # DocError, HarnessError, MetaError
        raise LibraryError(f"The device {name} cannot be read: {exc}") from None


def _write_device(doc: HarnessDoc, path: Path, name: str) -> None:
    """Check and write a device document: each connector with its own connection set `- [J1]`
    (the normal form of a read drops them; upstream WireViz draws each connector with one)."""
    sets = doc.data.setdefault("connections", [])
    for cid in doc.connectors:
        if not any(_only(e, cid) for e in sets):
            sets.append([cid])
    try:
        doc.check()
        parse_harness(doc.data, path.parent)
    except ValueError as exc:  # HarnessError, MetaError
        raise LibraryError(f"WireViz cannot read the device {name}: {exc}") from None
    doc.save(path)
    read_file(path)  # a device with no ports reads as one (HF2-21)


def _set_interface(doc: HarnessDoc, cid: str, interface: str | None) -> None:
    rec = replace(doc.meta.connector(cid), interface=(interface or "").strip() or None)
    if rec.to_dict():
        doc.meta.connectors[cid] = rec
    else:
        doc.meta.connectors.pop(cid, None)


def _only(entry: object, cid: str) -> bool:
    """True when a connection set names only the connector `cid` (`- [J1]`)."""
    if not isinstance(entry, list) or not entry:
        return False
    return all(x == cid or (isinstance(x, dict) and list(x) == [cid]) for x in entry)


def add_device_port(
    library_dir: str | Path,
    device: str,
    connector: str | None = None,
    interface: str | None = None,
) -> str:
    """Add one connector to the device `device` of the library: a port of its blocks on the block
    diagram. The device file is made when the library has none of that name (and the folder when
    it does not exist). The connector gets the name `connector` (default: the next free `J<n>`,
    with the letters of the device's connectors), the interface name `interface` (the name of
    the link it serves) and the one pin `1` to fill in (`PORT_PINS`: WireViz needs a pin; the
    tool invents no connector type, part or pin). Returns the connector name. Raises
    `LibraryError` with the reason; then nothing is written."""
    name = check_name(device)
    folder = Path(library_dir)
    path = device_file(folder, name)
    if path is None:
        cid = (connector or "").strip() or f"{DEFAULT_PREFIX}1"
        pins = tuple(DevicePin(p) for p in PORT_PINS)
        doc = device_doc([DeviceConnector(cid, interface=interface, pins=pins)])
        path = folder / f"{name}.yml"
        doc.header_yml = f"# Device {name} of the connector library. Pure WireViz YAML.\n"
        folder.mkdir(parents=True, exist_ok=True)
        _write_device(doc, path, name)
        return cid
    doc, path = _load_device(folder, name)
    if doc.cables:
        raise LibraryError(f"{path.name} holds cables too: add its connectors in Devices….")
    known = list(doc.connectors)
    cid = (connector or "").strip() or doc.next_id(prefix_of(known[-1]) if known else "J")
    if cid in doc.connectors:
        raise LibraryError(f"The device {name} has a connector {cid} already.")
    try:
        doc.insert_connector_as(
            cid,
            {"pins": [yaml_pin(p) for p in PORT_PINS]},
            connector_meta=ConnectorMeta(interface=(interface or "").strip() or None),
        )
    except ValueError as exc:  # DocError: a name that cannot be a name
        raise LibraryError(f"Connector {cid}: {exc}") from None
    _write_device(doc, path, name)
    return cid


def edit_device_port(
    library_dir: str | Path,
    device: str,
    connector: str,
    *,
    name: str | None = None,
    interface: str | None = None,
) -> str:
    """Rename the connector `connector` of the device `device` to `name` (None: keep it) and set
    its interface name to `interface` (None: keep it; "" removes it). Its type, part and pins
    stay. Returns the connector name after it. Raises `LibraryError`; then nothing is
    written. The harnesses that mate the old name keep it (`mates_connector`): the caller
    names them to the person first."""
    device = check_name(device)
    doc, path = _load_device(library_dir, device)
    if connector not in doc.connectors:
        raise LibraryError(f"The device {device} has no connector {connector}.")
    new = connector if name is None else name.strip()
    if new != connector:
        if not new:
            raise LibraryError("Give the port a name.")
        if new in doc.connectors:
            raise LibraryError(f"The device {device} has a connector {new} already.")
        try:
            doc.rename_connector(connector, new)
        except ValueError as exc:  # DocError: a name that cannot be a name
            raise LibraryError(f"Connector {new}: {exc}") from None
    if interface is not None:
        _set_interface(doc, new, interface)
    _write_device(doc, path, device)
    return new


def is_last_port(doc: HarnessDoc, connector: str) -> bool:
    """True when `connector` is the only connector of the device document (and it has no
    cable): removing it leaves the device with no ports."""
    return list(doc.connectors) == [connector] and not doc.cables


def remove_device_port(library_dir: str | Path, device: str, connector: str) -> bool:
    """Remove the connector `connector` from the device `device`. The last connector leaves the
    device with no ports: its file stays (`connectors: {}`), so the blocks keep their device and
    its file keeps its comments; a device goes only in Devices… (HF2-21). The file before stays
    in `<file>.bak`. Returns True when the device has no port now. Raises `LibraryError`; then
    nothing is written."""
    device = check_name(device)
    doc, path = _load_device(library_dir, device)
    if connector not in doc.connectors:
        raise LibraryError(f"The device {device} has no connector {connector}.")
    last = is_last_port(doc, connector)
    doc.remove_connector(connector)
    doc.data["connections"] = [e for e in doc.data["connections"] if not _only(e, connector)]
    _write_device(doc, path, device)
    return last


def remove_device(library_dir: str | Path, name: str) -> list[Path]:
    """Remove the device `name` from the library folder (Devices… > Remove device…): its entry
    file and its sidecar; each keeps its content in `<file>.bak`. Returns the files removed.
    Raises `LibraryError` when the library has no such device."""
    from hds.files import remove_with_backup

    path = device_file(library_dir, check_name(name))
    if path is None:
        raise LibraryError(f"The library {library_dir} has no device {name}.")
    done = []
    for p in _device_files(path):
        if p.is_file():
            remove_with_backup(p)
            done.append(p)
    return done


def make_library(config_dir: str | Path, folder: str = "../library") -> Path:
    """Tell `config/library.json` where the connector library of a project is: `folder`
    (relative to the config folder), and make that folder. The other keys of an existing file
    stay (a placeholder file stops being one). Returns the library folder. Raises
    `LibraryError` (a file that cannot be read) or `OSError`."""
    import json

    from hds.config import LIBRARY_FILE, ConfigError, library_exclude
    from hds.files import atomic_write

    config = Path(config_dir)
    path = config / LIBRARY_FILE
    data: dict[str, Any] = {}
    if path.is_file():
        try:
            library_exclude(config)  # the strict check of the file
            data = json.loads(path.read_text("utf-8"))
        except (ConfigError, ValueError) as exc:
            raise LibraryError(f"{path}: {exc}") from None
    data["placeholder"] = False
    data["folder"] = folder
    config.mkdir(parents=True, exist_ok=True)
    atomic_write(path, json.dumps(data, indent=2) + "\n", backup=path.is_file())
    lib = Path(folder) if Path(folder).is_absolute() else config / folder
    lib.mkdir(parents=True, exist_ok=True)
    return lib.resolve()


TABLE_SUFFIXES = (".csv", ".ods")  # the device tables that `read_device_table` reads


def _csv_rows(path: Path) -> Iterator[tuple[int, list[str]]]:
    """The rows of a CSV table in UTF-8: (line number, cells)."""
    try:
        text = path.read_bytes().decode("utf-8-sig")
    except UnicodeDecodeError:
        raise DeviceTableError(
            f"{path.name}: the file is not UTF-8 text. Save it as UTF-8."
        ) from None
    reader = csv.reader(io.StringIO(text, newline=""))
    for row in reader:
        yield reader.line_num, row


def _ods_rows(path: Path) -> Iterator[tuple[int, list[str]]]:
    """The rows of the first sheet of an `.ods` table (`hds.odf_read.ods_rows`); a problem of the
    file is a `DeviceTableError` with the same text."""
    try:
        yield from ods_rows(path)
    except OdsError as exc:
        raise DeviceTableError(str(exc)) from None


def _device_head(cells: list[str], where: str) -> list[str]:
    """The columns of the header row of a device table, in lower case. An unknown column, a
    column twice or a missing needed column is a `DeviceTableError`."""
    head = [c.casefold() for c in cells]
    for c in head:
        if c not in DEVICE_COLUMNS:
            raise DeviceTableError(
                f"{where}: unknown column {c!r}; the columns are {', '.join(DEVICE_COLUMNS)}."
            )
    twice = [c for c in head if head.count(c) > 1]
    if twice:
        raise DeviceTableError(f"{where}: the column {twice[0]} is there twice.")
    missing = [c for c in NEEDED_COLUMNS if c not in head]
    if missing:
        raise DeviceTableError(f"{where}: the column {missing[0]} is missing.")
    return head


@dataclass
class _TableConnector:
    """A connector of a device table while it is read: its pins by name with their row number,
    and the values of its connector columns (`CONNECTOR_COLUMNS`; not there until a row gives
    them)."""

    pins: dict[str, tuple[int, DevicePin]] = field(default_factory=dict)
    values: dict[str, str] = field(default_factory=dict)

    def set_once(self, key: str, given: str | None, connector: str, where: str) -> None:
        """Set a connector column (`key`) from a row; a second, different value of one
        connector is a `DeviceTableError`."""
        if not given:
            return
        have = self.values.get(key)
        if have is not None and have != given:
            raise DeviceTableError(
                f"{where}: connector {connector} has the {key} {have!r} on an earlier row, not "
                f"{given!r}."
            )
        self.values[key] = given


class _DeviceRows:
    """The pin rows of a device table, read one after the other: the connectors in the order of
    their first row. A row without a connector belongs to the connector of the row above."""

    def __init__(self) -> None:
        self.found: dict[str, _TableConnector] = {}
        self.current: str | None = None

    def add(self, n: int, value: Mapping[str, str], where: str) -> None:
        """Add the row `n` (cells by column) or raise `DeviceTableError` with `where`."""
        connector = value["connector"] or self.current
        if not connector:
            raise DeviceTableError(f"{where}: give the connector.")
        self.current = connector
        rec = self.found.setdefault(connector, _TableConnector())
        for key in CONNECTOR_COLUMNS:
            rec.set_once(key, value.get(key) or None, connector, where)
        pin = value["pin"]
        if not pin:
            raise DeviceTableError(f"{where}: give the pin.")
        if pin in rec.pins:
            raise DeviceTableError(
                f"{where}: connector {connector} has the pin {pin} on row {rec.pins[pin][0]} "
                "already."
            )
        direction = value.get("direction") or None
        if direction is not None and direction not in DIRECTIONS:
            raise DeviceTableError(
                f"{where}: direction: give one of {', '.join(DIRECTIONS)}, or leave it empty."
            )
        given: dict[str, Any] = {
            k: value.get(k) or None for k in DEVICE_PIN_FIELDS if k != "direction"
        }
        device_pin = DevicePin(
            pin,
            direction=direction,
            signal=value.get("signal") or None,
            colour=value.get("colour") or None,
            **given,
        )
        try:  # a number that is not one, a role or colour that is refused: named with the row
            _device_pin_record(connector, device_pin)
        except LibraryError as exc:
            raise DeviceTableError(f"{where}: {exc}") from None
        rec.pins[pin] = (n, device_pin)

    def connectors(self) -> list[DeviceConnector]:
        out = []
        for cid, rec in self.found.items():
            v = rec.values
            part: dict[str, Any] = {k: v.get(k) for k in DEVICE_ATTRS}
            out.append(
                DeviceConnector(
                    cid,
                    interface=v.get("interface"),
                    pins=tuple(p for _n, p in rec.pins.values()),
                    fields={k: v[k] for k in DEVICE_FIELDS if k in v},
                    **part,
                )
            )
        return out


def read_device_table(path: str | Path) -> list[DeviceConnector]:
    """The connectors of a device table: a CSV file in UTF-8, or the first sheet of an `.ods`
    file, with a header row of the columns `DEVICE_COLUMNS` (`connector` and `pin` are needed;
    case and spaces at the ends do not matter) and one row per pin. The connector and its
    connector columns (`CONNECTOR_COLUMNS`: interface, type, ..., rows) can be on each row of a
    connector or only on its first row. Strict: an unknown column, a column twice, a row without
    a pin, a direction that is not one of `DIRECTIONS`, a pin value that the sidecar refuses (a
    current that is not a number), a pin twice in one connector, or two different values of one
    connector column of one connector is a `DeviceTableError` with the row; a connector value
    that the sidecar refuses (a depth that is not a number) is a `LibraryError` of `save_device`
    that names the connector. An `.ods` file that is not a zip, or whose content is larger
    than 50 MB, is a `DeviceTableError` too."""
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix not in TABLE_SUFFIXES:
        raise DeviceTableError(
            f"{path.name}: give a .csv file (UTF-8) or an .ods file (OpenDocument spreadsheet)."
        )
    rows = _csv_rows(path) if suffix == ".csv" else _ods_rows(path)
    head: list[str] | None = None
    table = _DeviceRows()
    for n, row in rows:
        cells = [c.strip() for c in row]
        if not any(cells):
            continue
        where = f"{path.name}, row {n}"
        if head is None:
            head = _device_head(cells, where)
            continue
        if len(cells) > len(head):
            raise DeviceTableError(f"{where}: the row has more cells than the header.")
        table.add(n, dict(zip(head, cells + [""] * (len(head) - len(cells)), strict=True)), where)
    if head is None:
        raise DeviceTableError(f"{path.name}: the file has no header row.")
    if not table.found:
        raise DeviceTableError(f"{path.name}: the file has no pin rows.")
    return table.connectors()


def import_device(
    table: str | Path, library_dir: str | Path, name: str, *, replace_device: bool = False
) -> tuple[Path, Path | None]:
    """Read the device table `table` (`read_device_table`) and write the device `name` into the
    library folder (`save_device`). Nothing is written when a row has a problem."""
    return save_device(library_dir, name, read_device_table(table), replace_device=replace_device)


# ---- a device from a KiCad netlist ---------------------------------------------------------------
# The KiCad S-expression netlist (`.net`), version "E" (KiCad 6 to 9) and "D" (KiCad 5). The
# import reads only the pins of the connector parts (`KicadSettings.references`); which of them go
# off the board is a decision of a person: the settings only pre-set the ticks.
KICAD_VERSIONS = ("D", "E")
MAX_NETLIST_BYTES = 50 * 1024 * 1024
KICAD_EXPORT_HINT = (
    "Export the netlist in the KiCad schematic editor (File > Export > Netlist, format KiCad), "
    "or type: kicad-cli sch export netlist -o BOARD.net BOARD.kicad_sch"
)
NOT_CONNECTED = "not connected on the board"
# The fields of a symbol that the netlist gives as `ref`, `value`, `footprint` and `datasheet`.
_KICAD_OWN_FIELDS = ("Reference", "Value", "Footprint", "Datasheet")
# The pin types of KiCad 6 to 9; KiCad 5 writes `BiDi` for a bidirectional pin.
_KICAD_DIRECTIONS = {"input": "in", "output": "out", "bidirectional": "bidir", "BiDi": "bidir"}
_AUTO_NET = re.compile(r"(?:^|/)(?:Net-\(|unconnected-)")
_NETNAME_ESCAPES = {"{slash}": "/", "{backslash}": "\\"}
_NO = ("", "no", "false", "0")
_DEFAULT_KICAD = KicadSettings()


class KicadError(LibraryError):
    """A KiCad netlist cannot be read or used. The message names the file and, where it is known,
    the line."""


@dataclass(frozen=True)
class KicadPin:
    """One pin of a connector part of a netlist."""

    num: str  # the pin number of the symbol ("1", "A3", "SH")
    name: str | None  # the pin name of the symbol; None for "~" or empty
    net: str | None  # the full net name ("/CAN_H", "/Power/VBAT"); None when not connected
    pintype: str | None  # the KiCad pin type ("passive", "input", ...)


@dataclass(frozen=True)
class KicadConnector:
    """One candidate connector part of a netlist."""

    ref: str  # the reference designator ("J101")
    value: str | None
    footprint: str | None
    fields: Mapping[str, str]  # the symbol fields, without Reference, Value, Footprint, Datasheet
    pins: tuple[KicadPin, ...]  # in pin-number order (natural sort: 1, 2, 10, A1)


@dataclass(frozen=True)
class KicadBoard:
    """The candidate connector parts of one netlist (one board)."""

    title: str | None  # the title of the design (title block), else None
    source: Path  # the netlist file
    connectors: tuple[KicadConnector, ...]  # natural order by ref


def _atoms(node: SList) -> list[str]:
    return [x for x in node[1:] if isinstance(x, str)]


def _kicad_text(node: SList, name: str) -> str | None:
    """The text of `(name "text")` in `node`, None when it is missing or empty."""
    value = node.text(name)
    return value if value else None


def _pin_name(value: str | None) -> str | None:
    return None if value in (None, "", "~") else value


def _pin_type(value: str | None) -> str | None:
    """The KiCad pin type without a mark such as `+no_connect` (KiCad 7 and later)."""
    return value.split("+", 1)[0] or None if value else None


def _kicad_fields(comp: SList) -> dict[str, str]:
    """The symbol fields of a part, `(fields (field (name "X") "text") ...)`, without the fields
    that the netlist gives on its own (`_KICAD_OWN_FIELDS`)."""
    out: dict[str, str] = {}
    for group in comp.lists("fields"):
        for f in group.lists("field"):
            name = f.text("name")
            if not name or name in _KICAD_OWN_FIELDS:
                continue
            out.setdefault(name, " ".join(_atoms(f)))
    return out


def _kicad_title(design: SList | None) -> str | None:
    """The title of the title block of the root sheet (else of the first sheet that has one)."""
    if design is None:
        return None
    sheets = design.lists("sheet")
    sheets.sort(key=lambda sh: sh.text("name") != "/")
    for sh in sheets:
        block = sh.first("title_block")
        title = _kicad_text(block, "title") if block is not None else None
        if title and title.strip():
            return title.strip()
    return None


def _netlist_tree(path: Path) -> SList:
    """The S-expression tree of a KiCad netlist file, checked to be `(export (version D|E) ...)`."""
    name = path.name
    if path.stat().st_size > MAX_NETLIST_BYTES:
        raise KicadError(f"{name}: the file is larger than 50 MB.")
    try:
        text = path.read_bytes().decode("utf-8-sig")
    except UnicodeDecodeError:
        raise KicadError(f"{name}: the file is not UTF-8 text: not a KiCad netlist.") from None
    start = text.lstrip()[:200]
    if start.startswith("<"):
        raise KicadError(
            f"{name}: this is an XML netlist; give the KiCad netlist (S-expression). "
            f"{KICAD_EXPORT_HINT}."
        )
    if not start.startswith("("):
        raise KicadError(f"{name}: the file is not a KiCad netlist. {KICAD_EXPORT_HINT}.")
    try:
        tree = read_sexpr(text)
    except SexprError as exc:
        raise KicadError(f"{name}, line {exc.line}: {exc.message}.") from None
    if tree.head == "kicad_sch":
        raise KicadError(f"{name}: this is a KiCad schematic, not a netlist. {KICAD_EXPORT_HINT}.")
    if tree.head != "export":
        raise KicadError(f"{name}: the file is not a KiCad netlist. {KICAD_EXPORT_HINT}.")
    version = tree.text("version")
    if version not in KICAD_VERSIONS:
        raise KicadError(
            f"{name}, line {tree.line}: the netlist version is {version or 'not given'}; this "
            f"tool reads the versions {' and '.join(KICAD_VERSIONS)} (KiCad 5 to 9). "
            f"{KICAD_EXPORT_HINT}."
        )
    return tree


def _libparts(tree: SList) -> dict[tuple[str, str], list[tuple[str, str | None, str | None]]]:
    """(lib, part) -> the pins of the symbol (number, name, type); also for each alias."""
    out: dict[tuple[str, str], list[tuple[str, str | None, str | None]]] = {}
    for group in tree.lists("libparts"):
        for lp in group.lists("libpart"):
            lib, part = lp.text("lib") or "", lp.text("part")
            if part is None:
                continue
            pins: list[tuple[str, str | None, str | None]] = []
            for pg in lp.lists("pins"):
                for pin in pg.lists("pin"):
                    num = pin.text("num")
                    if num:
                        pins.append((num, _pin_name(pin.text("name")), pin.text("type")))
            out.setdefault((lib, part), pins)
            for ag in lp.lists("aliases"):
                for alias in ag.lists("alias"):
                    for a in _atoms(alias):
                        out.setdefault((lib, a), pins)
    return out


def read_kicad_netlist(path: str | Path, settings: KicadSettings = _DEFAULT_KICAD) -> KicadBoard:
    """The candidate connector parts of a KiCad netlist (S-expression, version "E" of KiCad 6 to
    9 or "D" of KiCad 5): each part whose reference designator `settings.references` matches,
    with its symbol fields and its pins. The pins of a part are the pins of its symbol (the
    `libpart` of its `libsource`), with the net, pin name and pin type of the nodes of the nets;
    a node pin that the symbol does not list is added. Other parts (resistors, ICs, ...) are
    not read. Raises `KicadError` with the file and the line: a file that is not a KiCad netlist
    (a schematic, an XML or another netlist) gives the way to export one; a file larger than
    50 MB or nested deeper than 64 is refused. Reads only the local file."""
    path = Path(path)
    name = path.name
    tree = _netlist_tree(path)
    parts: dict[str, SList] = {}
    for group in tree.lists("components"):
        for comp in group.lists("comp"):
            ref = comp.text("ref")
            if not ref or not any(fnmatchcase(ref, p) for p in settings.references):
                continue
            if ref in parts:
                raise KicadError(
                    f"{name}, line {comp.line}: the reference {ref} is there twice (also on line "
                    f"{parts[ref].line}). Annotate the schematic and export the netlist again."
                )
            parts[ref] = comp
    nodes: dict[str, dict[str, tuple[str | None, str | None, str | None]]] = {r: {} for r in parts}
    for group in tree.lists("nets"):
        for net in group.lists("net"):
            net_name = net.text("name") or None
            for node in net.lists("node"):
                ref, pin = node.text("ref"), node.text("pin")
                if ref not in nodes or not pin:
                    continue
                if pin in nodes[ref] and nodes[ref][pin][0] != net_name:
                    raise KicadError(
                        f"{name}, line {node.line}: the pin {ref}.{pin} is in two nets "
                        f"({nodes[ref][pin][0]} and {net_name})."
                    )
                function = _pin_name(node.text("pinfunction"))
                nodes[ref][pin] = (net_name, function, _pin_type(node.text("pintype")))
    libparts = _libparts(tree)
    connectors = []
    for ref, comp in parts.items():
        src = comp.first("libsource")
        key = (src.text("lib") or "", src.text("part") or "") if src is not None else ("", "")
        pins: dict[str, KicadPin] = {}
        for num, pin_name, pintype in libparts.get(key, []):
            if num not in pins:
                pins[num] = KicadPin(num, pin_name, None, _pin_type(pintype))
        for num, (net_name, function, pintype) in nodes[ref].items():
            base = pins.get(num, KicadPin(num, None, None, None))
            pins[num] = KicadPin(
                num,
                function or base.name,
                net_name,
                pintype or base.pintype,
            )
        connectors.append(
            KicadConnector(
                ref,
                _kicad_text(comp, "value"),
                _kicad_text(comp, "footprint"),
                _kicad_fields(comp),
                tuple(sorted(pins.values(), key=lambda p: natural_key(p.num))),
            )
        )
    connectors.sort(key=lambda c: natural_key(c.ref))
    return KicadBoard(_kicad_title(tree.first("design")), path, tuple(connectors))


def _field_set(value: str | None) -> bool:
    return value is not None and value.strip().casefold() not in _NO


def kicad_unticked_reason(
    connector: KicadConnector, settings: KicadSettings, exclude: Sequence[str] = ()
) -> str | None:
    """Why `kicad_default_selection` leaves the part unticked, in words, or None when it starts
    ticked: the `exclude` list of `library.json` names it, `exclude_footprints` matches its
    footprint, or it has no `select_field`."""
    if is_excluded(connector.ref, exclude):
        return "exclude of library.json"
    fp = connector.footprint or ""
    if any(fnmatchcase(fp, p) for p in settings.exclude_footprints):
        return "exclude_footprints of library.json"
    if settings.select_field and not _field_set(connector.fields.get(settings.select_field)):
        return f"the field {settings.select_field} is not set"
    return None


def kicad_default_selection(
    board: KicadBoard, settings: KicadSettings, exclude: Sequence[str] = ()
) -> list[str]:
    """The reference designators of the parts that start ticked, in the order of the board: not
    matched by `exclude` (the `exclude` patterns of `library.json`, matched on the reference),
    not matched by `settings.exclude_footprints`, and, when `settings.select_field` is set, with
    that field set (not empty, not no, false or 0; case is ignored). A pre-set only: a person
    decides which connectors go off the board."""
    return [c.ref for c in board.connectors if kicad_unticked_reason(c, settings, exclude) is None]


def net_function(net: str | None) -> str | None:
    """The pin function of a net name: the name without its sheet path (`/Power/VBAT` -> `VBAT`).
    None for no net and for a name that KiCad made (`Net-(...)`, `unconnected-(...)`)."""
    if not net or _AUTO_NET.search(net):
        return None
    return _unescape(net.rsplit("/", 1)[-1]) or None


def _unescape(text: str) -> str:
    for code, char in _NETNAME_ESCAPES.items():
        text = text.replace(code, char)
    return text


def net_functions(board: KicadBoard) -> dict[str, str | None]:
    """The pin function of each net of the connector parts of `board`: the net name without its
    sheet path (`net_function`), but with the path (without the first `/`: `Power/VBAT`) when
    two different nets of the board give the same name (`/Power/VBAT` and `/Payload/VBAT`), so
    that two nets never look like one (AUD-50)."""
    nets = {p.net for c in board.connectors for p in c.pins if p.net}
    short = {net: net_function(net) for net in nets}
    count: dict[str, int] = {}
    for name in short.values():
        if name is not None:
            count[name] = count.get(name, 0) + 1
    return {
        net: (_unescape(net.lstrip("/")) or name) if name and count[name] > 1 else name
        for net, name in short.items()
    }


def _kicad_pin(pin: KicadPin, functions: Mapping[str, str | None]) -> DevicePin:
    notes = []
    if pin.name and pin.name != pin.num:
        notes.append(pin.name)
    if not pin.net or pin.net.rsplit("/", 1)[-1].startswith("unconnected-"):
        notes.append(NOT_CONNECTED)
    return DevicePin(
        pin.num,
        function=functions.get(pin.net) if pin.net else None,
        direction=_KICAD_DIRECTIONS.get(pin.pintype or ""),
        level=None,  # not in a netlist: to fill in
        description="; ".join(notes) or None,
    )


def _kicad_type(connector: KicadConnector, settings: KicadSettings) -> str | None:
    if settings.type_field == "Value":
        return connector.value
    if settings.type_field == "Footprint":
        return connector.footprint
    return connector.fields.get(settings.type_field) or None


def kicad_device_connectors(
    board: KicadBoard, refs: Sequence[str], settings: KicadSettings
) -> list[DeviceConnector]:
    """The chosen parts `refs` of `board` as device connectors, in the order of the board. Pin:
    `function` is the net name without its sheet path, or with it when two nets of the board
    would give the same name (`net_functions`; none for a net that KiCad named),
    `direction` comes from the pin type (input, output, bidirectional; other types give none),
    `level` stays empty, `description` is the pin name when it is not the pin number, and notes
    a pin that is not connected on the board. Connector: `interface` and `pn` from the fields
    `settings.interface_field` and `settings.pn_field`, `type` by `settings.type_field`. Raises
    `KicadError` for no reference or an unknown one."""
    name = board.source.name
    wanted = list(dict.fromkeys(refs))
    if not wanted:
        raise KicadError(f"{name}: choose at least one connector.")
    by_ref = {c.ref: c for c in board.connectors}
    unknown = [r for r in wanted if r not in by_ref]
    if unknown:
        known = ", ".join(by_ref) or "none"
        raise KicadError(
            f"{name}: there is no connector part {unknown[0]}; the connector parts are {known}."
        )
    functions = net_functions(board)
    out = []
    for c in board.connectors:
        if c.ref not in wanted:
            continue
        interface = c.fields.get(settings.interface_field) if settings.interface_field else None
        pn = c.fields.get(settings.pn_field) if settings.pn_field else None
        out.append(
            DeviceConnector(
                c.ref,
                interface=interface or None,
                type=_kicad_type(c, settings),
                pins=tuple(_kicad_pin(p, functions) for p in c.pins),
                pn=pn or None,
            )
        )
    return out


def import_kicad(
    netlist: str | Path,
    library_dir: str | Path,
    name: str,
    *,
    refs: Sequence[str] | None = None,
    settings: KicadSettings = _DEFAULT_KICAD,
    exclude: Sequence[str] = (),
    replace_device: bool = False,
) -> tuple[Path, Path | None]:
    """Read the KiCad netlist `netlist` (`read_kicad_netlist`) and write the connector parts
    `refs` (default: `kicad_default_selection`) as the device `name` into the library folder
    (`save_device`). Nothing is written on an error."""
    board = read_kicad_netlist(netlist, settings)
    chosen = kicad_default_selection(board, settings, exclude) if refs is None else refs
    if refs is None and not chosen:
        raise KicadError(
            f"{board.source.name}: no connector part starts ticked; name the connectors to import."
        )
    connectors = kicad_device_connectors(board, chosen, settings)
    return save_device(library_dir, name, connectors, replace_device=replace_device)
