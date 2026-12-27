# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The entries of a connector library read from its folder (`load_library`), the devices in it,
the search, and the drift of a harness connector from its entry (R47).

The base of `hds.library` (roadmap R82): it imports no other module of the package."""

from __future__ import annotations

import copy
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from fnmatch import fnmatchcase
from pathlib import Path
from typing import Any, NoReturn

from hds.adapter import load_harness
from hds.drc import (
    SIDE_WORDS,
    PartSide,
    changed_side,
    marked_differences,
    part_of,
    section_hashes,
    side_hash,
)
from hds.file_names import device_name_message, windows_device
from hds.meta import ConnectorMeta, PinMeta, WireMeta, interface_names
from hds.yaml_words import MisreadWord
from hds.yaml_writer import HarnessDoc, normalise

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
        `pn`, `mpn`, sidecar `part_id`), manufacturer, interface names (PRW-23), a pin or a pin
        label of the entry (case is ignored)."""
        return _has_words(
            text,
            (
                self.name,
                self.type,
                self.subtype,
                self.connector_meta.part_id,
                self.connector_meta.manufacturer,
                *interface_names(self.connector_meta.interface),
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
    # the words of the entry files that YAML reads as something else (R167): a pin label NO
    # of an entry would be false in each harness that adds it
    words: list[MisreadWord] = field(default_factory=list)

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
    connectors, cables, _words = _read_file(path)
    return connectors, cables


def _read_file(
    path: Path,
) -> tuple[list[LibraryEntry], list[CableEntry], tuple[MisreadWord, ...]]:
    """`read_file`, and the words of the file that YAML reads as something else."""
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
    return connectors, cables, view.yaml_words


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
            connectors, cables, words = _read_file(path)
        except (OSError, ValueError) as exc:  # HarnessError, MetaError, LibraryError
            lib.problems.append((path, str(exc)))
            continue
        lib.words.extend(words)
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
    file holds more than one item (`PCDU:J4`) or when the sidecar of the connector gives the box
    side of a device (`box_type` or `box_gender`). None for a plain part entry (`D38`)."""
    m = entry.connector_meta
    if ":" in entry.name or m.box_type or m.box_gender:
        return entry.file.stem
    return None


def check_name(name: str) -> str:
    """An entry name that can be a file name on Linux and Windows."""
    name = name.strip()
    if not _NAME.match(name) or name.lower().endswith(".meta") or name.endswith("."):
        raise LibraryError(
            f"'{name}' cannot be an entry name: use letters, digits, _ + - and dots inside."
        )
    return name


def check_new_entry(folder: Path, name: str) -> None:
    """Raise `LibraryError` when the library `folder` has no entry `name` yet and the name is one
    that Windows keeps for a device (`AUX` becomes `AUX.yml`, which Windows does not open as a
    file). An entry of that name that exists (made on Linux before) can still be changed."""
    if windows_device(name) is None:
        return
    if any((Path(folder) / f"{name}{s}").is_file() for s in ENTRY_SUFFIXES):
        return
    raise LibraryError(device_name_message(name, f"{name}.yml"))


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


def entry_sections(entry: LibraryEntry) -> tuple[tuple[str, str], ...]:
    """The hash of each section of the library entry as it is now: the sidecar
    `library_sections` of a connector added or updated from it (roadmap R147,
    `hds.drc.library_rules.section_hashes`)."""
    return section_hashes(entry_side(entry))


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
    words of the rule library-drift; empty when they match. With the sidecar `library_sections`
    each line ends with the side that changed it (roadmap R147)."""
    return marked_differences(
        doc_side(doc, cid), entry_side(entry), doc.meta.connector(cid).sections()
    )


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
