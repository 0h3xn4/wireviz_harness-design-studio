# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Library entries added to a harness, saved from a harness into the library, and updated in a
harness (connectors and cables)."""

from __future__ import annotations

import copy
from collections.abc import Mapping
from dataclasses import fields, replace
from pathlib import Path
from typing import Any

from hds.drc import PART_ATTRS, difference_items, pin_section, section_sides
from hds.library.reading import (
    _PIN_LISTS,
    CABLE_PLACE_ATTRS,
    CABLE_PREFIX,
    CABLE_WIRE_FIELDS,
    ENTRY_SUFFIXES,
    CableEntry,
    ChangedHere,
    LibraryEntry,
    LibraryError,
    changed,
    check_name,
    check_new_entry,
    device_connector_name,
    doc_side,
    drift,
    entry_device,
    entry_hash,
    entry_sections,
    entry_side,
    prefix_of,
    read_entries,
    read_file,
)
from hds.meta import ICD_FIELDS, PART_FIELDS, ConnectorMeta, Meta, PinMeta, WireMeta
from hds.yaml_writer import DocError, HarnessDoc, check_new_name, yaml_pin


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
    meta = replace(
        entry.connector_meta,
        library=entry.name,
        library_hash=entry_hash(entry),
        library_sections=entry_sections(entry),
    )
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
    check_new_entry(folder, name)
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
    new, sections = entry_hash(entries[0]), entry_sections(entries[0])
    if rec.library_hash == new and rec.library_sections == sections:
        return False
    doc.meta.connectors[connector] = replace(rec, library_hash=new, library_sections=sections)
    return True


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
    `library_hash` (and each section in `library_sections`)."""
    _check_named(doc, cid, entry)
    found = drift(doc, cid, entry)
    if not found:
        return []
    side = changed(doc, cid, entry)
    if side in ("here", "both") and not force:
        assert side is not None
        raise ChangedHere(cid, entry.name, side, found)
    old_pins = doc.pins(cid)
    _check_wired_pins(doc, cid, old_pins, entry)
    before = doc.copy()
    try:
        doc.connectors[cid] = _updated_attrs(doc.connectors[cid], old_pins, entry)
        part = {"connectors": {cid: doc.connectors[cid]}, "connections": [[cid]]}
        pictures = doc.new_pictures(part, entry.file.parent)
        doc.pictures.update(pictures)
        values: dict[str, Any] = {f: getattr(entry.connector_meta, f) for f in PART_FIELDS}
        values["library_hash"] = entry_hash(entry)
        values["library_sections"] = entry_sections(entry)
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


def _check_named(doc: HarnessDoc, cid: str, entry: LibraryEntry) -> None:
    """Raise `DocError` unless the connector `cid` of `doc` names the library entry `entry`."""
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


def _check_wired_pins(doc: HarnessDoc, cid: str, old_pins: list[str], entry: LibraryEntry) -> None:
    """Raise `DocError` when a pin of `old_pins` that the entry does not have has a wire."""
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


# The sections of `library_sections` (`hds.drc.library_rules`) and the side "library changed".
_PART, _FIELDS, _PINS, _LIBRARY = "part", "fields", "pins", "library"


def mergeable(doc: HarnessDoc, cid: str) -> bool:
    """True when the sidecar of the connector `cid` has `library_sections` (roadmap R147), so
    that `merge_entry` can tell the library's lines from the harness's own."""
    return bool(doc.meta.connector(cid).library_sections)


def merge_entry(doc: HarnessDoc, cid: str, entry: LibraryEntry) -> tuple[list[str], list[str]]:
    """Take the lines of the library entry `entry` that changed in the library since the add,
    and keep the lines of the connector `cid` of `doc` that were changed in this harness
    (roadmap R147, HF3-24). A section that changed on both sides keeps the harness's lines too.
    The side of each line comes from the sidecar `library_sections`; a connector without it
    raises `LibraryError` (take the whole library version, or keep the edit). Returns the lines
    taken and the lines kept, in the words of `drift`; the sidecar then records the entry as it
    is now (`library_hash`, `library_sections`), so a kept line reads as changed here. All or
    nothing, as `update_entry`: on `DocError` or `HarnessError` `doc` does not change."""
    _check_named(doc, cid, entry)
    rec = doc.meta.connector(cid)
    recorded = rec.sections()
    if recorded is None:
        raise LibraryError(
            f"{cid} has no library_sections in its sidecar (added before 6.38), so the tool "
            "cannot tell which lines changed in the library; take the whole library version "
            "(--force) or keep the edit. The next update records them."
        )
    mine, theirs = doc_side(doc, cid), entry_side(entry)
    items = difference_items(mine, theirs)
    lines = drift(doc, cid, entry)
    if not items:
        return [], []
    sections = list(dict.fromkeys(s for s, _ in items))
    sides = section_sides(mine, theirs, recorded, sections)
    take = {s for s in sections if sides[s] == _LIBRARY}
    taken = [line for (s, _), line in zip(items, lines, strict=True) if s in take]
    kept = [line for (s, _), line in zip(items, lines, strict=True) if s not in take]
    old_pins = doc.pins(cid)
    take_pins = _PINS in take
    if take_pins:
        _check_wired_pins(doc, cid, old_pins, entry)
    before = doc.copy()
    try:
        doc.connectors[cid] = _merged_attrs(doc, cid, entry, take)
        if _PART in take:
            part = {"connectors": {cid: doc.connectors[cid]}, "connections": [[cid]]}
            doc.pictures.update(doc.new_pictures(part, entry.file.parent))
        values: dict[str, Any] = {
            "library_hash": entry_hash(entry),
            "library_sections": entry_sections(entry),
        }
        if _PART in take:
            values.update({f: getattr(entry.connector_meta, f) for f in PART_FIELDS})
        if _FIELDS in take:
            values.update(
                {
                    f: getattr(entry.connector_meta, f)
                    for f in ICD_FIELDS
                    if getattr(entry.connector_meta, f) is not None
                }
            )
        doc.meta.connectors[cid] = replace(rec, **values)
        old_pin_meta = doc.meta.pins.get(cid, {})
        pin_meta: dict[str, PinMeta] = {}
        for pin in doc.pins(cid):
            record = old_pin_meta.get(pin, PinMeta())
            if pin_section(pin) in take or (pin not in old_pins and pin in entry.pins):
                given = {
                    f.name: v
                    for f in fields(PinMeta)
                    if (v := getattr(entry.pin(pin), f.name)) is not None
                }
                record = replace(record, **given)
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
    return taken, kept


def _merged_attrs(doc: HarnessDoc, cid: str, entry: LibraryEntry, take: set[str]) -> dict[str, Any]:
    """The WireViz attributes of the connector `cid` after `merge_entry`: the sections of `take`
    from the entry (as `_updated_attrs` takes them), the rest as the harness has them."""
    old = doc.connectors[cid]
    old_pins = doc.pins(cid)
    new = copy.deepcopy(old)
    if _PART in take:
        for k, v in entry.attrs.items():
            if k not in ("pincount", "pins", *_PIN_LISTS):
                new[k] = copy.deepcopy(v)
        for k in PART_ATTRS:
            if k not in entry.attrs:
                new.pop(k, None)
    pins = list(entry.pins) if _PINS in take else list(old_pins)
    if _PINS in take:
        new.pop("pincount", None)
        if entry.attrs.get("style") != "simple":
            new["pins"] = [yaml_pin(p) for p in pins]
        if "pincolors" in entry.attrs:
            new["pincolors"] = copy.deepcopy(entry.attrs["pincolors"])
        elif old_pins != pins:
            new.pop("pincolors", None)
    mine = dict(zip(old_pins, old.get("pinlabels") or [], strict=False))
    theirs = dict(zip(entry.pins, entry.attrs.get("pinlabels") or [], strict=False))
    labels = []
    for p in pins:
        from_library = pin_section(p) in take or (p not in old_pins and p in entry.pins)
        labels.append((theirs.get(p) or mine.get(p) or "") if from_library else mine.get(p, ""))
    if any(labels):
        new["pinlabels"] = labels
    else:
        new.pop("pinlabels", None)
    return new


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
    check_new_name(cid, doc.connectors, doc.cables)  # also no case twin (HF8-10)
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
    check_new_entry(folder, name)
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
