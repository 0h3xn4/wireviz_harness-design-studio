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
library (`J3` -> `J1`, `J2`, ...)."""

from __future__ import annotations

import copy
import re
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from hds.adapter import load_harness, parse_harness
from hds.meta import ConnectorMeta, Meta, PinMeta
from hds.yaml_writer import DocError, HarnessDoc, normalise

ENTRY_SUFFIXES = (".yml", ".yaml")
# The sidecar fields of a connector that describe the part, not its place in one harness.
PART_FIELDS = ("part_id", "manufacturer", "depth_mm", "length_to", "max_mating_cycles", "rows")
_NAME = re.compile(r"^[A-Za-z0-9_+-][A-Za-z0-9_.+-]*$")
DEFAULT_PREFIX = "J"  # the prefix of a library connector whose name has no letters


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
        """True when each word of `text` is in the name, type, subtype, part ID, manufacturer,
        a pin or a pin label of the entry (case is ignored)."""
        hay = " ".join(
            str(x)
            for x in (
                self.name,
                self.type,
                self.subtype,
                self.connector_meta.part_id,
                self.connector_meta.manufacturer,
                *self.pins,
                *self.signals.values(),
            )
            if x
        ).casefold()
        return all(word in hay for word in text.casefold().split())


@dataclass
class Library:
    """The entries of a library folder, and the files that cannot be read (file, reason)."""

    folder: Path
    entries: list[LibraryEntry] = field(default_factory=list)
    problems: list[tuple[Path, str]] = field(default_factory=list)

    def names(self) -> list[str]:
        return [e.name for e in self.entries]

    def search(self, text: str) -> list[LibraryEntry]:
        return [e for e in self.entries if e.matches(text)]

    def find(self, name: str) -> LibraryEntry:
        """The entry `name`. Raises `LibraryError` with the reason when there is none."""
        for e in self.entries:
            if e.name == name:
                return e
        stem = name.split(":", 1)[0]
        several = [e.name for e in self.entries if e.file.stem == stem]
        if several:
            raise LibraryError(f"{stem} holds more connectors; give one of {', '.join(several)}.")
        for path, why in self.problems:
            if path.stem == stem:
                raise LibraryError(f"The entry {stem} cannot be read: {why}")
        raise LibraryError(f"The library {self.folder} has no entry {name}.")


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
    """The entries of one entry file. The adapter reads it (WireViz, the strict sidecar and its
    keys); raises `HarnessError`, `MetaError` or `OSError` when it cannot be read, and
    `LibraryError` for a file without connectors."""
    path = Path(path)
    view = load_harness(path)
    doc = HarnessDoc(normalise(view.yaml_data, path.parent), view.meta)
    if not doc.connectors:
        raise LibraryError(f"{path.name}: the file holds no connector.")
    several = len(doc.connectors) > 1
    out = []
    for cid, attrs in doc.connectors.items():
        out.append(
            LibraryEntry(
                name=f"{path.stem}:{cid}" if several else path.stem,
                file=path,
                connector=cid,
                attrs=copy.deepcopy(attrs),
                pins=tuple(doc.pins(cid)),
                signals=doc.signals(cid),
                connector_meta=view.meta.connector(cid),
                pin_meta=dict(view.meta.pins.get(cid, {})),
            )
        )
    return out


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
            lib.entries.extend(read_entries(path))
        except (OSError, ValueError) as exc:  # HarnessError, MetaError, LibraryError
            lib.problems.append((path, str(exc)))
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
