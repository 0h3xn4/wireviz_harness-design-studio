# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The devices of a connector library: added to a harness, read and written with the pin data of
their sidecar, made from a harness, and their ports (the connectors added on a block)."""

from __future__ import annotations

import copy
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, fields, replace
from pathlib import Path
from typing import Any

import yaml

from hds.adapter import parse_harness
from hds.library.reading import (
    DEFAULT_PREFIX,
    ENTRY_SUFFIXES,
    Device,
    LibraryError,
    check_name,
    check_new_entry,
    device_connector_name,
    entry_hash,
    entry_sections,
    find_device,
    load_library,
    prefix_of,
    read_entries,
    read_file,
)
from hds.meta import ICD_FIELDS, PART_FIELDS, ConnectorMeta, MetaError, PinMeta
from hds.yaml_writer import DocError, HarnessDoc, alone_set, check_colour, yaml_pin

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


def add_device(
    doc: HarnessDoc,
    device: Device,
    connectors: Sequence[str] | None = None,
    mates: str | None = None,
    prefix: str | None = None,
) -> list[str]:
    """Add connectors of `device` to `doc`: the named `connectors` (an excluded one too), or by
    default `device.default()`. Each one gets the name `<DEVICE>_<CONNECTOR>`, a copy of the
    WireViz attributes and the sidecar data of the library (as `hds.library.add_entry`, with the
    sidecar `library`), and the
    sidecar `mates_device` (the device) and `mates_connector` (its name in the device). All or
    nothing: a name that is taken is a `DocError`, an unknown connector a `LibraryError`; then
    `doc` does not change. Returns the new names, in the order of the device. `mates`: the
    block of the block diagram that the connectors mate, when it is not named as its device (a
    renamed unit, a copy: E2E-S-02), for `mates_device`; `prefix`: the first part of the names
    in its place (`<PREFIX>_<CONNECTOR>`)."""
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
    names = [device_connector_name(prefix or device.name, c) for c in order]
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
                mates_device=mates or device.name,
                mates_connector=c,
                library=e.name,
                library_hash=entry_hash(e),
                library_sections=entry_sections(e),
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
    interface: str | tuple[str, ...] | None = None  # several names: a tuple (decision D4)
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
    if isinstance(con.interface, tuple):
        raw["interface"] = list(con.interface)
    elif _given(con.interface):
        raw["interface"] = str(con.interface).strip()
    try:
        rec: ConnectorMeta = ConnectorMeta.read(f"connectors.{cid}", raw)
    except MetaError as exc:
        raise LibraryError(str(exc)) from None
    missing = rec.rows.missing(pins) if rec.rows is not None else []
    if missing:
        raise LibraryError(f"{where}: the pin rows name the pin {missing[0]}, which it lacks.")
    unknown = [p for p in rec.icd_order or () if p not in pins]
    if unknown:
        raise LibraryError(
            f"{where}: the ICD pin order names the pin {unknown[0]}, which it lacks."
        )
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
    side.pop("interface", None)
    interface = connector_meta.interface
    given = {k: (str(v) if _given(v) else None) for k, v in attrs.items() if k in DEVICE_ATTRS}
    return DeviceConnector(
        cid,
        interface=interface,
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
    check_new_entry(folder, name)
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
    (upstream WireViz draws a connector only with one; a new port has none yet)."""
    sets = doc.data.setdefault("connections", [])
    for cid in doc.connectors:
        if not any(alone_set(e, cid) for e in sets):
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
        check_new_entry(folder, name)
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
    doc.remove_connector(connector)  # with its set `- [J1]`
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
