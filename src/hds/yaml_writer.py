# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Edit a harness as a pure WireViz document and write it out, deterministically.

`HarnessDoc.data` is the WireViz YAML as a plain dict: nothing else. Every edit changes that
dict; `check()` runs `wireviz.parse()` on it. Extra engineering data goes to `HarnessDoc.meta`
(the sidecar, `hds.meta`), which is written only when it holds a value.

The normal form (made on load, kept by every edit):
- connectors are listed by designator, with `pins` (and `pinlabels` when a pin has a signal);
  a splice is a connector with `style: simple`; a joint (`add_solder_joint`) is a connector with
  the pins IN1..INn and OUT and the sidecar mark `joint: true`;
- every wire is one connection set `[{A: [pin]}, {CABLE: [wire]}, {B: [pin]}]`;
- a wire that belongs to no multi-wire cable is a one-wire cable of its own (`W1`, `W2`, ...);
- connection sets with arrows (mates) are kept as they are.

Pictures (WireViz `image.src`): a relative path is a file in the folder of the harness file,
`HarnessDoc.base`, as upstream WireViz reads it. A part that comes from another folder (a
library entry, a device) keeps its path; the document remembers the picture file in
`HarnessDoc.pictures` until a save. `save` copies each picture that the `.yml` uses next to the
new file, at the same relative path, and never writes outside that folder; the `.yml` does not
change. A different file at that place, or a path out of the folder (`..`) that does not find
the same picture from there, is a `DocError` and nothing is written."""

from __future__ import annotations

import copy
import io
import os
import re
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import redirect_stdout
from dataclasses import dataclass, replace
from decimal import Decimal
from pathlib import Path
from typing import Any, TypeVar

import yaml

from hds.adapter import (
    HarnessError,
    check_sidecar,
    join_ends,
    locate_harness_error,
    parse_harness,
    pin_key,
)
from hds.colours import COLOUR_HEX
from hds.files import PairError, atomic_write_bytes, disk_message, write_pair
from hds.meta import (
    TERMINATIONS,
    ConnectorMeta,
    Meta,
    PinMeta,
    WireMeta,
    dump_meta,
    load_meta,
    load_yaml,
    meta_path_for,
    read_utf8,
    yaml_error,
)
from hds.pins import parse_pins
from wireviz.DataClasses import MatePin
from wireviz.wv_helper import expand, is_arrow

WIRE_META_FIELDS = tuple(WireMeta.CHECKS)
# The sidecar fields of the shield of a cable (`wires.<cable>.s`).
SHIELD_FIELDS = ("shield_end_a", "shield_end_b", "shield_pin_a", "shield_pin_b")
#: The fields of an accessory (WireViz `additional_components`) that the Inspector edits, in its
#: column order. Its `bgcolor` stays as the file has it.
ACCESSORY_KEYS = (
    "type",
    "subtype",
    "qty",
    "unit",
    "qty_multiplier",
    "manufacturer",
    "mpn",
    "supplier",
    "spn",
    "pn",
)
#: The words of `qty_multiplier` that upstream WireViz knows for a connector and for a cable.
QTY_MULTIPLIERS = {
    "connector": ("pincount", "populated", "unpopulated"),
    "cable": ("wirecount", "terminations", "length", "total_length"),
}
T = TypeVar("T")
# The first line of the clipboard text of `copy_items`; `paste_items` reads only such a text.
CLIPBOARD_MARK = "# hds clipboard 1"
CLIPBOARD_LIMIT = 5 * 1024 * 1024  # the largest clipboard text that `paste_items` reads
CLIPBOARD_KEYS = ("connectors", "cables", "connections", "meta")
JOINT_INPUTS = (2, 16)  # the fewest and the most inputs of a joint
# The WireViz keys of the gauge and of the length of a cable: a wire takes them along.
GAUGE_KEYS = ("gauge", "gauge_unit", "show_equiv")
LENGTH_KEYS = ("length", "length_unit")
_GAUGE = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*(mm2|mm²|awg)?\s*$", re.IGNORECASE)
_LENGTH = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*(mm|cm|m)?\s*$", re.IGNORECASE)
# The length units that an entry may give, in metres. WireViz holds other units (ft, in) as they
# are written; an entry does not convert them.
LENGTH_UNITS = {"mm": Decimal("0.001"), "cm": Decimal("0.01"), "m": Decimal(1)}


class DocError(ValueError):
    """An edit cannot be made. The message says why, in plain words."""


@dataclass(frozen=True)
class Wire:
    """One wire of the document (a connection set with a cable)."""

    index: int  # position in `data["connections"]`
    cable: str
    wire: int
    from_connector: str | None
    from_pin: str | None
    to_connector: str | None
    to_pin: str | None

    @property
    def id(self) -> str:
        return f"{self.cable}:{self.wire}"


def yaml_pin(pin: object) -> int | str:
    """A pin as WireViz YAML writes it: `1` for "1", text for anything else ("A1", "01")."""
    s = pin_key(pin)
    return int(s) if s.isdigit() and str(int(s)) == s else s


def check_colour(code: str) -> str:
    """A WireViz / IEC 60757 colour code (`RD`, `BKWH`); raises `DocError` with the reason."""
    c = code.strip().upper()
    if not c or len(c) % 2 or any(c[i : i + 2] not in COLOUR_HEX for i in range(0, len(c), 2)):
        raise DocError(f"'{code}' is not a colour code; use codes such as RD, BK, GNYE.")
    return c


def check_gauge(text: object) -> str:
    """A gauge entry (`0.5 mm2`, `0.5mm²`, `24 AWG`) in the form WireViz reads (`number unit`).
    A number without a unit is refused: `24` may mean 24 AWG or 24 mm2 (AUD-04). A `.yml` file
    with a gauge without a unit is still read as WireViz reads it (mm2)."""
    t = str(text).strip()
    m = _GAUGE.match(t)
    if not m:
        raise DocError(f"'{t}' is not a gauge; write 0.5 mm2 or 24 AWG.")
    if not m.group(2):
        raise DocError(f"'{t}' has no unit; write {t} mm2 or {t} AWG.")
    unit = m.group(2).lower().replace("²", "2")
    return f"{m.group(1)} {'AWG' if unit == 'awg' else 'mm2'}"


def parse_length(value: object) -> tuple[Decimal, str | None]:
    """The number and the unit (`mm`, `cm`, `m`, or None when the entry gives none) of a length
    entry (`1.5`, `1.5 m`, `450mm`, `45 cm`). Raises `DocError` that quotes the entry."""
    if isinstance(value, bool):
        raise DocError(f"'{value}' is not a length.")
    if isinstance(value, (int, float)):
        if value < 0:
            raise DocError("A length cannot be below 0.")
        return Decimal(str(value)), None
    text = str(value).strip()
    m = _LENGTH.match(text)
    if not m:
        if text.startswith("-"):
            raise DocError("A length cannot be below 0.")
        raise DocError(
            f"'{text}' is not a length; write it with its unit, such as 1.5 m or 450 mm."
        )
    return Decimal(m.group(1)), (m.group(2).lower() if m.group(2) else None)


def length_number(value: Decimal) -> int | float:
    """A length as YAML writes it: `1600`, not `1600.000`."""
    return int(value) if value == value.to_integral_value() else float(value.normalize())


def cable_length_unit(c: Mapping[str, Any]) -> str | None:
    """The unit of the length of a cable as WireViz reads it (`400 mm` or `length_unit`, else
    m); None when the cable has no length."""
    v = c.get("length")
    if v is None or v == "":
        return None
    if isinstance(v, str) and " " in v.strip():
        return v.strip().split(" ")[-1]
    return str(c.get("length_unit") or "m")


def cable_length(c: Mapping[str, Any], value: object) -> tuple[int | float, str]:
    """The length and the unit that the length entry `value` gives the cable `c` (D3): an entry
    without a unit is in the unit of the cable (m when it has none); an entry with a unit is
    converted into the unit of the cable when that is mm, cm or m. A cable without a length
    takes the unit of the entry."""
    number, unit = parse_length(value)
    own = cable_length_unit(c)
    if own is None:
        return length_number(number), unit or str(c.get("length_unit") or "m")
    if unit is None or unit == own:
        return length_number(number), own
    if own in LENGTH_UNITS:
        return length_number(number * LENGTH_UNITS[unit] / LENGTH_UNITS[own]), own
    return length_number(number), unit


# ---- YAML output --------------------------------------------------------------------------------
class _Dumper(yaml.SafeDumper):
    pass


def _list(dumper: yaml.SafeDumper, data: list[Any]) -> yaml.Node:
    flow = all(not isinstance(x, (list, dict)) for x in data)  # short lists on one line
    return dumper.represent_sequence("tag:yaml.org,2002:seq", data, flow_style=flow)


_Dumper.add_representer(list, _list)


def dump_yaml(data: Mapping[str, Any]) -> str:
    return yaml.dump(dict(data), Dumper=_Dumper, sort_keys=False, allow_unicode=True, width=100)


# ---- the document -------------------------------------------------------------------------------
def leading_comments(text: str) -> str:
    """The comment lines at the top of a file (blank lines between them included), so that a
    save keeps them. Empty when the file does not start with a comment."""
    lines: list[str] = []
    for line in text.splitlines():
        if line.lstrip().startswith("#") or (lines and not line.strip()):
            lines.append(line.rstrip())
        else:
            break
    while lines and not lines[-1]:
        lines.pop()
    return "".join(f"{line}\n" for line in lines)


class HarnessDoc:
    #: the comment lines at the top of the .yml and of the sidecar; a save writes them again
    header_yml = ""
    header_meta = ""

    def __init__(
        self,
        data: dict[str, Any] | None = None,
        meta: Meta | None = None,
        *,
        base: str | Path | None = None,
        pictures: Mapping[str, Path] | None = None,
    ) -> None:
        self.data: dict[str, Any] = data if data is not None else {}
        self.data.setdefault("connectors", {})
        self.data.setdefault("cables", {})
        self.data.setdefault("connections", [])
        self.meta = meta or Meta()
        #: the folder of the file: it holds the pictures of the relative `image.src` paths
        self.base: Path | None = Path(os.path.abspath(base)) if base is not None else None
        #: picture path of the `.yml` -> its file, for a picture that is not in `base` yet
        self.pictures: dict[str, Path] = dict(pictures or {})
        self.copied: list[Path] = []  # the pictures that the last `save` copied

    # ---- reading ----------------------------------------------------------------------------
    @classmethod
    def load(
        cls, yaml_path: str | Path, meta_path: str | Path | None = None, name: str | None = None
    ) -> HarnessDoc:
        """Read a `.yml` and its sidecar. Every key of the sidecar must name a connector, pin,
        cable or wire of the `.yml`. `name` is the file name in messages (default: the name of
        `yaml_path`). Raises DocError, HarnessError or MetaError with the line and column."""
        path = Path(yaml_path)
        name = name or path.name
        text = read_utf8(path, DocError)
        try:
            raw = load_yaml(text) or {}
        except yaml.YAMLError as exc:
            raise DocError(yaml_error(name, exc, text)) from exc
        if not isinstance(raw, dict):
            raise DocError(f"{name}: the file holds no WireViz harness.")
        mp = Path(meta_path) if meta_path else meta_path_for(path)
        meta = load_meta(mp)
        try:
            data = normalise(raw, path.parent)
        except HarnessError as exc:
            raise HarnessError(locate_harness_error(name, text, str(exc))) from exc
        doc = cls(data, meta, base=path.parent)
        check_sidecar(doc.parse(), meta, data, mp, name)
        doc.header_yml = leading_comments(text)
        if mp.is_file():
            doc.header_meta = leading_comments(read_utf8(mp, DocError))
        return doc

    @classmethod
    def from_yaml(cls, text: str, base: str | Path | None = None) -> HarnessDoc:
        """The document of a WireViz text; `base` is the folder of its pictures (`base`)."""
        try:
            raw = load_yaml(text) or {}
        except yaml.YAMLError as exc:
            raise DocError(yaml_error("the text", exc, text)) from exc
        if not isinstance(raw, dict):
            raise DocError("The text holds no WireViz harness.")
        folder = Path(base) if base is not None else None
        return cls(normalise(raw, folder), base=folder)

    # ---- writing ----------------------------------------------------------------------------
    def to_yaml(self) -> str:
        out = {k: v for k, v in self.data.items() if v not in ({}, [])}
        return self.header_yml + dump_yaml(out)

    def to_meta(self) -> str | None:
        return None if self.meta.is_empty() else self.header_meta + dump_meta(self.meta)

    def save(self, yaml_path: str | Path) -> tuple[Path, Path | None]:
        """Write the `.yml` and, when it holds a value, the `.meta.yaml` (an old sidecar with no
        values left is removed). WireViz checks it first: a file WireViz refuses is not written.
        The pictures that the `.yml` uses and that are not in the folder of `yaml_path` yet are
        copied there first (`copied`; see the module). The two files are one step
        (`hds.files.write_pair`): both temporary files are written first, then each file is
        replaced (the old file stays as `<file>.bak`); when the sidecar cannot be replaced, the
        `.yml` is put back, so the pair on disk always opens (AUD-37). A disk error is a
        `DocError` in plain words. Then the folder of `yaml_path` is the `base` of the
        document."""
        self.check()
        path = Path(yaml_path)
        folder = path.parent
        plan, found = self._picture_plan(folder)
        mp = meta_path_for(path)
        meta = self.to_meta()
        self.copied = []
        try:
            for source, target in plan:
                copy_picture(source, target)
                self.copied.append(target)
        except OSError as exc:
            raise DocError(f"The picture cannot be copied: {disk_message(exc, target)}") from exc
        try:
            write_pair(path, self.to_yaml(), mp, meta)
        except PairError as exc:
            raise DocError(_pair_message(exc, path)) from exc
        self.base = Path(os.path.abspath(folder))
        for src in found:  # in the folder now
            self.pictures.pop(src, None)
        return path, (None if meta is None else mp)

    def _picture_plan(self, folder: Path) -> tuple[list[tuple[Path, Path]], list[str]]:
        """The pictures to copy into `folder` (source, target), and the picture paths that
        `folder` holds after the copy. `DocError` when a picture cannot go there."""
        plan: list[tuple[Path, Path]] = []
        found: list[str] = []
        for src in sorted(picture_paths(self.data)):
            source = self.picture_file(src)
            if source is None:  # `check` passed: WireViz finds it in the folder
                continue
            target = folder / src
            found.append(src)
            if same_picture(source, target):
                continue
            if not target.absolute().resolve().is_relative_to(folder.absolute().resolve()):
                raise DocError(
                    f"The picture {src} is out of the folder {folder}, and a save does not "
                    "write there. Give the picture a path in the folder of the harness."
                )
            if target.exists():
                raise DocError(
                    f"{target} is a different picture. Move it, or write the harness to "
                    "another folder."
                )
            plan.append((source, target))
        return plan, found

    def check(self) -> None:
        """Raise `hds.adapter.HarnessError` when WireViz refuses the document, and
        `hds.meta.MetaError` when a sidecar key names no object of the document."""
        check_sidecar(self.parse(), self.meta, self.data)

    # ---- pictures ---------------------------------------------------------------------------
    def picture_file(self, src: str) -> Path | None:
        """The file of the relative picture path `src`: its file in `pictures`, else the file in
        the folder `base`; None when there is none."""
        if src in self.pictures:
            return self.pictures[src]
        if self.base is not None and (self.base / src).is_file():
            return self.base / src
        return None

    def wireviz_data(
        self, data: dict[str, Any] | None = None, more: Mapping[str, Path] | None = None
    ) -> dict[str, Any]:
        """`data` (default: the document) for WireViz in memory: each relative picture path
        that the document finds (`more`, then `picture_file`) is the path of its file. Only the
        parts with a picture are copied: read the result, do not change it."""
        data = self.data if data is None else data
        files: dict[str, Path] = {}
        for src in picture_paths(data):
            file = (more or {}).get(src) or self.picture_file(src)
            if file is not None:
                files[src] = file
        return with_picture_files(data, files)

    def parse(
        self, data: dict[str, Any] | None = None, more: Mapping[str, Path] | None = None
    ) -> Any:
        """The WireViz `Harness` of `data` (default: the document), read with the pictures of
        the document (`wireviz_data`). Raises `HarnessError`."""
        return parse_harness(self.wireviz_data(data, more), self.base)

    def new_pictures(self, data: Mapping[str, Any], base: str | Path | None) -> dict[str, Path]:
        """The pictures of the parts `data` (WireViz connectors and cables, for example a
        library entry) whose relative paths `base` (their folder) holds and the document does
        not have yet: path -> file. A picture of the same path that differs from the one of the
        document is a `DocError`. The document does not change."""
        if base is None:
            return {}
        out: dict[str, Path] = {}
        for src in sorted(picture_paths(data)):
            source = Path(os.path.abspath(base)) / src
            if not source.is_file():
                continue  # WireViz reports it, or the document has it
            have = self.picture_file(src)
            if have is None:
                out[src] = source
            elif not same_picture(source, have):
                raise DocError(
                    f"The harness has another picture {src}. Give one of the two pictures "
                    "another name."
                )
        return out

    # ---- look-up ----------------------------------------------------------------------------
    @property
    def connectors(self) -> dict[str, dict[str, Any]]:
        return self.data["connectors"]  # type: ignore[no-any-return]

    @property
    def cables(self) -> dict[str, dict[str, Any]]:
        return self.data["cables"]  # type: ignore[no-any-return]

    def pins(self, cid: str) -> list[str]:
        c = self._connector(cid)
        if c.get("style") == "simple":
            return ["1"]
        if "pins" in c:
            return [pin_key(p) for p in c["pins"]]
        return [str(n) for n in range(1, int(c.get("pincount", 0)) + 1)]

    def signals(self, cid: str) -> dict[str, str]:
        c = self._connector(cid)
        return {
            p: str(lab)
            for p, lab in zip(self.pins(cid), c.get("pinlabels", []), strict=False)
            if lab
        }

    def wires(self) -> list[Wire]:
        out = []
        for i, entry in enumerate(self.data["connections"]):
            w = _one_wire(entry, self.cables)
            if w is not None:
                out.append(Wire(i, *w))
        return out

    def joined_wires(self) -> list[Wire]:
        """The wires as `wires`, but a wire written in two connection sets (`J1 -> W1`, then
        `W1 -> J2`: one end in each) is one `Wire` with both ends, at the place of its first set
        (AUD-01, as `hds.adapter` reads it). The file keeps its sets (D1). A wire with more than
        two ends stays in its parts here; the adapter refuses it."""
        wires = self.wires()
        groups: dict[tuple[str, int], list[Wire]] = {}
        for w in wires:
            groups.setdefault((w.cable, w.wire), []).append(w)
        out: list[Wire] = []
        for w in wires:
            group = groups[(w.cable, w.wire)]
            if len(group) == 1:
                out.append(w)
                continue
            if w is not group[0]:
                continue
            parts = [
                (_end_of(x.from_connector, x.from_pin), _end_of(x.to_connector, x.to_pin))
                for x in group
            ]
            try:
                joined = join_ends(w.id, parts)
            except HarnessError:
                out += group
                continue
            for a, b, members in joined:
                first = group[members[0]]
                out.append(
                    replace(
                        first,
                        from_connector=None if a is None else a[0],
                        from_pin=None if a is None else a[1],
                        to_connector=None if b is None else b[0],
                        to_pin=None if b is None else b[1],
                    )
                )
        return out

    def wire_colours(self, cable: str) -> list[str]:
        """The colour of each wire of a cable as WireViz draws it (from `colors`, a shorter
        `colors` list that WireViz repeats, or a `color_code`); "" for a wire without one."""
        c = self.cables[cable]
        colours = [str(x or "") for x in c.get("colors", [])]
        count = int(c.get("wirecount") or len(colours))
        if "color_code" not in c and (not colours or len(colours) >= count):
            return colours + [""] * (count - len(colours))
        try:
            harness = self.parse({"cables": {cable: copy.deepcopy(c)}, "connections": [[cable]]})
        except HarnessError:  # the document is checked on each edit: only a broken input
            return colours + [""] * (count - len(colours))
        return [str(x or "") for x in harness.cables[cable].colors]

    def wire(self, cable: str, wire: int) -> Wire:
        cables = self.cables
        for i, entry in enumerate(self.data["connections"]):
            # only a set that names the cable can hold the wire: test that first (fast)
            if not isinstance(entry, list) or not any(
                isinstance(x, dict) and cable in x for x in entry
            ):
                continue
            w = _one_wire(entry, cables)
            if w is not None and (w[0], w[1]) == (cable, wire):
                return Wire(i, *w)
        raise DocError(f"There is no wire {cable}:{wire}.")

    def wire_fields(self, cable: str, wire: int) -> dict[str, Any]:
        """The values of one wire: signal, colour, gauge, length and the sidecar fields."""
        c = self.cables[cable]
        n = wire - 1
        colours = self.wire_colours(cable)
        labels = c.get("wirelabels", [])
        out: dict[str, Any] = {
            "signal": labels[n] if n < len(labels) and labels[n] else None,
            "colour": colours[n] if n < len(colours) and colours[n] else None,
            "gauge": c.get("gauge"),
            "length": c.get("length"),
        }
        out.update(self.meta.wire(cable, wire).to_dict())
        return out

    # ---- connectors -------------------------------------------------------------------------
    def _connector(self, cid: str) -> dict[str, Any]:
        try:
            return self.connectors[cid]
        except KeyError:
            raise DocError(f"There is no connector {cid}.") from None

    def next_id(self, prefix: str) -> str:
        taken = set(self.connectors) | set(self.cables)
        n = 1
        while f"{prefix}{n}" in taken:
            n += 1
        return f"{prefix}{n}"

    def add_connector(
        self, cid: str, pins: str, *, type: str | None = None, subtype: str | None = None
    ) -> list[str]:
        """A connector with the pins as typed (`12`, `A1-A8`, `1, 2, GND`). Returns the notes of
        the names that became signals."""
        cid = cid.strip()
        self._new_id(cid)
        rows, notes = parse_pins(pins)
        entry: dict[str, Any] = {}
        if type:
            entry["type"] = type
        if subtype:
            entry["subtype"] = subtype
        entry["pins"] = [yaml_pin(r.id) for r in rows]
        if any(r.signal for r in rows):
            entry["pinlabels"] = [r.signal or "" for r in rows]
        self.connectors[cid] = entry
        return notes

    def insert_connector(
        self,
        attrs: Mapping[str, Any],
        prefix: str,
        *,
        connector_meta: ConnectorMeta | None = None,
        pin_meta: Mapping[str, PinMeta] | None = None,
        base: str | Path | None = None,
    ) -> str:
        """A copy of the WireViz attributes `attrs` of a connector (from a connector library) as
        a new connector with the next free name `<prefix><n>`, with its sidecar record and pin
        data. `base` is the folder of `attrs` (the library file): it holds the pictures of the
        relative `image.src` paths (`new_pictures`; a save copies them next to the harness).
        WireViz checks the result; on an error the document does not change. Returns the new
        name."""
        cid = self.next_id(prefix)
        return self._insert(cid, attrs, connector_meta, pin_meta, base)

    def _insert(
        self,
        cid: str,
        attrs: Mapping[str, Any],
        connector_meta: ConnectorMeta | None,
        pin_meta: Mapping[str, PinMeta] | None,
        base: str | Path | None,
    ) -> str:
        self._new_id(cid)
        entry = copy.deepcopy(dict(attrs))
        part = {"connectors": {cid: entry}, "connections": [[cid]]}
        pictures = self.new_pictures(part, base)
        self.parse(part, pictures)  # WireViz checks it
        self.connectors[cid] = entry
        unknown = sorted(set(pin_meta or {}) - set(self.pins(cid)))
        if unknown:
            del self.connectors[cid]
            raise DocError(f"The pin data names pin {unknown[0]}, which {cid} does not have.")
        self.pictures.update(pictures)
        if connector_meta is not None and connector_meta.to_dict():
            self.meta.connectors[cid] = connector_meta
        if pin_meta:
            self.meta.pins[cid] = {p: r for p, r in pin_meta.items() if r.to_dict()}
        return cid

    def add_splice(self, cid: str | None = None, termination: str | None = None) -> str:
        cid = (cid or self.next_id("S")).strip()
        self._new_id(cid)
        self.connectors[cid] = {"style": "simple", "type": "Splice"}
        if termination is not None:
            self.set_splice_termination(cid, termination)
        return cid

    def _new_id(self, cid: str) -> None:
        if not cid:
            raise DocError("Give the connector a name.")
        if not re.match(r"^[A-Za-z0-9_+-]+$", cid) or is_arrow(cid) or cid.startswith("__"):
            raise DocError(f"'{cid}' cannot be a name: use letters, digits, _ + and -.")
        if cid in self.connectors or cid in self.cables:
            raise DocError(f"The name {cid} is taken.")

    def set_connector(self, cid: str, **fields: Any) -> None:
        """Set WireViz fields of a connector (type, subtype, ...); None removes one."""
        c = self._connector(cid)
        for k, v in fields.items():
            if k in ("pins", "pinlabels", "pincount", "style"):
                raise DocError(f"Change {k} with the pin edits.")
            if v in (None, ""):
                c.pop(k, None)
            else:
                c[k] = v

    def set_connector_notes(self, cid: str, notes: str | None) -> None:
        """The WireViz `notes` of connector `cid` (WireViz draws them below the connector).
        None or an empty text removes them."""
        c = self._connector(cid)
        text = (notes or "").strip()
        if text:
            c["notes"] = text
        else:
            c.pop("notes", None)

    def set_signal(self, cid: str, pin: str, signal: str | None) -> None:
        c = self._connector(cid)
        pins = self.pins(cid)
        if pin not in pins:
            raise DocError(f"{cid} has no pin {pin}.")
        labels = list(c.get("pinlabels", [])) + [""] * (len(pins) - len(c.get("pinlabels", [])))
        labels[pins.index(pin)] = (signal or "").strip()
        if any(labels):
            c["pinlabels"] = labels
        else:
            c.pop("pinlabels", None)

    def add_pin(self, cid: str, pin: str | None = None) -> str:
        """One more pin at the end (default: the next free number)."""
        c = self._connector(cid)
        if c.get("style") == "simple":
            raise DocError("A splice has one pin.")
        pins = self.pins(cid)
        if pin is None:
            n = len(pins) + 1
            while str(n) in pins:
                n += 1
            pin = str(n)
        if pin in pins:
            raise DocError(f"{cid} already has a pin {pin}.")
        c.pop("pincount", None)
        c["pins"] = [yaml_pin(p) for p in pins] + [yaml_pin(pin)]
        if "pinlabels" in c:
            c["pinlabels"] = list(c["pinlabels"]) + [""]
        return pin

    def rename_pin(self, cid: str, old: str, new: str) -> None:
        c = self._connector(cid)
        pins = self.pins(cid)
        new = new.strip()
        if old not in pins:
            raise DocError(f"{cid} has no pin {old}.")
        if not re.match(r"^[A-Za-z0-9_]+$", new):
            raise DocError(f"'{new}' cannot be a pin name: use letters, digits and _.")
        if new != old and new in pins:
            raise DocError(f"{cid} already has a pin {new}.")
        c.pop("pincount", None)
        c["pins"] = [yaml_pin(new if p == old else p) for p in pins]
        for w in self.wires():
            entry = self.data["connections"][w.index]
            for item in entry:
                if cid in item and pin_key(item[cid][0]) == old:
                    item[cid] = [yaml_pin(new)]
        pm = self.meta.pins.get(cid)
        if pm and old in pm:
            pm[new] = pm.pop(old)
        cm = self.meta.connectors.get(cid)
        if cm is not None and cm.rows is not None:  # the pin keeps its place on the face
            self.meta.connectors[cid] = replace(cm, rows=cm.rows.renamed(old, new))

    def _mated(self, cid: str, pin: str) -> bool:
        """True when a mate (a connection set with an arrow) names pin `pin` of `cid`."""
        for entry in self.data["connections"]:
            if not isinstance(entry, list) or not any(
                isinstance(x, str) and is_arrow(x) for x in entry
            ):
                continue
            for item in entry:
                if isinstance(item, dict) and cid in item:
                    pins = item[cid] if isinstance(item[cid], list) else [item[cid]]
                    if any(pin_key(p) == pin for p in pins):
                        return True
        return False

    def remove_pin(self, cid: str, pin: str, *, with_wires: bool = False) -> int:
        """Remove pin `pin` of `cid`, with its signal and its sidecar data. A pin that has wires
        is removed only `with_wires` (its wires go too); the count of wires removed is returned.
        A splice keeps its one pin; a connector keeps at least one pin; a pin of a mate or of the
        pin rows of the face is not removed (change those first)."""
        c = self._connector(cid)
        pin = pin_key(pin)
        pins = self.pins(cid)
        if pin not in pins:
            raise DocError(f"{cid} has no pin {pin}.")
        if c.get("style") == "simple":
            raise DocError("A splice has one pin; delete the splice instead.")
        if len(pins) == 1:
            raise DocError(f"{pin} is the last pin of {cid}; delete the connector instead.")
        if self._mated(cid, pin):
            raise DocError(f"A mate uses pin {pin} of {cid}; remove the mate first.")
        rows = self.meta.connector(cid).rows
        if rows is not None and pin in rows.names():
            raise DocError(f"Pin {pin} is in the pin rows of {cid}; change the pin rows first.")
        wires = self.wires_at(cid, pin)
        if wires and not with_wires:
            raise DocError(f"Pin {pin} of {cid} has {len(wires)} wires; delete them first.")
        for w in sorted(wires, key=lambda x: x.index, reverse=True):
            self.remove_wire(w.cable, w.wire)
        i = pins.index(pin)
        labels = list(c.get("pinlabels", []))
        c.pop("pincount", None)
        c["pins"] = [yaml_pin(p) for p in pins if p != pin]
        if "pinlabels" in c:
            del labels[i : i + 1]
            if any(labels):
                c["pinlabels"] = labels
            else:
                c.pop("pinlabels", None)
        for key in ("pincolors",):  # a WireViz list with one value per pin
            values = c.get(key)
            if isinstance(values, list) and len(values) > i:
                c[key] = values[:i] + values[i + 1 :]
        pm = self.meta.pins.get(cid)
        if pm is not None:
            pm.pop(pin, None)
            if not pm:
                del self.meta.pins[cid]
        return len(wires)

    def rename_connector(self, old: str, new: str) -> None:
        """Give connector `old` the name `new`, in the connections and in the sidecar too."""
        self._connector(old)
        new = new.strip()
        if new == old:
            return
        self._new_id(new)
        self.data["connectors"] = {(new if k == old else k): v for k, v in self.connectors.items()}
        for entry in self.data["connections"]:
            if not isinstance(entry, list):
                continue
            for i, item in enumerate(entry):
                if isinstance(item, dict) and old in item:
                    entry[i] = {(new if k == old else k): v for k, v in item.items()}
        m = self.meta
        for table in (m.connectors, m.pins, m.layout):
            if old in table:
                table[new] = table.pop(old)  # type: ignore[assignment]
        prefix = f"{old}:"
        m.waivers = [
            replace(w, target=new + w.target[len(old) :])
            if w.target == old or w.target.startswith(prefix)
            else w
            for w in m.waivers
        ]

    def remove_connector(self, cid: str) -> None:
        self._connector(cid)
        for w in reversed(self.wires()):
            if cid in (w.from_connector, w.to_connector):
                self.remove_wire(w.cable, w.wire)
        del self.connectors[cid]
        self.meta.connectors.pop(cid, None)
        self.meta.pins.pop(cid, None)
        self.meta.layout.pop(cid, None)

    # ---- wires ------------------------------------------------------------------------------
    def _end(self, end: tuple[str, str] | None, what: str) -> tuple[str, str] | None:
        if end is None:
            return None
        cid, pin = end[0], pin_key(end[1])
        if cid not in self.connectors:
            raise DocError(f"{what}: there is no connector {cid}.")
        if pin not in self.pins(cid):
            raise DocError(f"{what}: {cid} has no pin {pin}.")
        return cid, pin

    def add_wire(
        self,
        a: tuple[str, str] | None,
        b: tuple[str, str] | None,
        *,
        cable: str | None = None,
        **fields: Any,
    ) -> tuple[str, int]:
        """A wire from pin `a` to pin `b` (a pin may have many wires: fan-out). Without `cable`
        the wire is a one-wire cable of its own. `fields`: see `set_wire`."""
        ea, eb = self._end(a, "From"), self._end(b, "To")
        if ea is None and eb is None:
            raise DocError("A wire needs at least one end on a pin.")
        if ea is not None and ea == eb:
            raise DocError("A wire cannot start and end on the same pin.")
        if cable is None:
            cable = self.next_id("W")
            self.cables[cable] = {"wirecount": 1}
            wire = 1
        else:
            c = self.cables.get(cable)
            if c is None:
                self._new_id(cable)
                c = self.cables[cable] = {"wirecount": 0}
            used = {w.wire for w in self.wires() if w.cable == cable}
            count = int(c.get("wirecount", len(c.get("colors", []))))
            wire = next((n for n in range(1, count + 1) if n not in used), count + 1)
            if wire > count:
                self._grow(cable, wire)
        entry: list[dict[str, list[Any]]] = []
        if ea:
            entry.append({ea[0]: [yaml_pin(ea[1])]})
        entry.append({cable: [wire]})
        if eb:
            entry.append({eb[0]: [yaml_pin(eb[1])]})
        self.data["connections"].append(entry)
        if fields:
            self.set_wire(cable, wire, **fields)
        return cable, wire

    def _grow(self, cable: str, count: int) -> None:
        """Set the wire count of a cable to `count`. A full `colors` list gets "" for the new
        wires, so that WireViz does not repeat the list on them (AUD-05)."""
        c = self.cables[cable]
        colours = c.get("colors")
        old = int(c.get("wirecount") or len(colours or []))
        if isinstance(colours, list) and "color_code" not in c and len(colours) == old > 0:
            c["colors"] = list(colours) + [""] * (count - old)
        c["wirecount"] = count

    def set_wire(self, cable: str, wire: int, **fields: Any) -> None:
        """Set values of one wire. `signal` (WireViz wire label), `colour` (code), `gauge` and
        `length` are WireViz fields; gauge and length belong to the whole cable. A gauge needs
        its unit (`check_gauge`); a length may give mm, cm or m and keeps the unit of the cable
        (`cable_length`). A colour writes the full list of colours that WireViz draws, so the
        other wires keep theirs (a `color_code` becomes that list, D5). The sidecar fields
        (`hds.meta.WireMeta`) go to the meta file. None or "" clears a value."""
        self.wire(cable, wire)
        c = self.cables[cable]
        n = wire - 1
        side: dict[str, Any] = {}
        for k, v in fields.items():
            empty = v is None or v == ""
            if k == "signal":
                self._slot(c, "wirelabels", n, "" if empty else str(v).strip())
            elif k == "colour":
                colours = self.wire_colours(cable)
                colours += [""] * (n + 1 - len(colours))
                colours[n] = "" if empty else check_colour(str(v))
                c.pop("color_code", None)
                if any(colours):
                    c["colors"] = colours
                else:
                    c.pop("colors", None)
            elif k == "gauge":
                if empty:
                    c.pop("gauge", None)
                else:
                    c["gauge"] = check_gauge(v)
            elif k == "length":
                if empty:
                    c.pop("length", None)
                    c.pop("length_unit", None)
                else:
                    c["length"], c["length_unit"] = cable_length(c, v)
            elif k in WIRE_META_FIELDS:
                side[k] = None if empty else v
            else:
                raise DocError(f"A wire has no field '{k}'.")
        if side:
            old = self.meta.wire(cable, wire)
            rec = WireMeta.read(f"wires.{cable}.{wire}", {**old.to_dict(), **side})
            rec = replace(rec, **{k: None for k, v in side.items() if v is None})
            self.meta.wires.setdefault(cable, {})[str(wire)] = rec

    @staticmethod
    def _slot(c: dict[str, Any], key: str, n: int, value: str) -> None:
        values = list(c.get(key, []))
        values += [""] * (n + 1 - len(values))
        values[n] = value
        while values and not values[-1]:
            values.pop()
        if values:
            c[key] = values
        else:
            c.pop(key, None)

    def remove_wire(self, cable: str, wire: int) -> None:
        w = self.wire(cable, wire)
        del self.data["connections"][w.index]
        c = self.cables[cable]
        if int(c.get("wirecount", 0)) <= 1 and not any(x.cable == cable for x in self.wires()):
            del self.cables[cable]
            self.meta.wires.pop(cable, None)
        else:
            self.meta.wires.get(cable, {}).pop(str(wire), None)

    def move_wire(self, cable: str, wire: int, new: str | None) -> tuple[str, int]:
        """Make wire `cable:wire` again in cable `new` (None: a one-wire cable of its own), with
        its signal, colour and sidecar data. Gauge and length belong to a cable: a wire that
        goes into a cable that exists takes the gauge and length of that cable. Returns the new
        (cable, wire)."""
        w = self.wire(cable, wire)
        if new is not None:
            new = new.strip() or None
        if new == cable:
            return cable, wire
        a = None if w.from_connector is None else (w.from_connector, str(w.from_pin))
        b = None if w.to_connector is None else (w.to_connector, str(w.to_pin))
        fields = {k: v for k, v in self.wire_fields(cable, wire).items() if v not in (None, "")}
        fields.pop("gauge", None)
        fields.pop("length", None)
        old = self.cables[cable]
        # gauge and length belong to a cable: a new cable takes them as WireViz holds them
        carry = {k: copy_data(old[k]) for k in (*GAUGE_KEYS, *LENGTH_KEYS) if k in old}
        if new is not None and new in self.cables:
            carry = {}
        if new is not None and new in self.connectors:
            raise DocError(f"{new} is a connector, not a cable.")
        self.remove_wire(cable, wire)
        result = self.add_wire(a, b, cable=new, **fields)
        self.cables[result[0]].update(carry)
        return result

    def set_shield(self, cable: str, on: bool) -> None:
        """Give cable `cable` an overall shield (WireViz `shield: true`) or take it away. A
        shield that a connection uses stays; taking a shield away removes the data of its ends
        in the sidecar (`wires.<cable>.s`)."""
        c = self.cables.get(cable)
        if c is None:
            raise DocError(f"There is no cable {cable}.")
        if on:
            c["shield"] = True
            return
        for entry in self.data["connections"]:
            for item in entry if isinstance(entry, list) else []:
                if isinstance(item, dict) and cable in item:
                    via = item[cable] if isinstance(item[cable], list) else [item[cable]]
                    if any(str(v) == "s" for v in via):
                        raise DocError(f"A connection uses the shield of {cable}; remove it first.")
        c.pop("shield", None)
        records = self.meta.wires.get(cable)
        if records is not None:
            records.pop("s", None)
            if not records:
                del self.meta.wires[cable]

    def set_shield_meta(self, cable: str, key: str, value: Any) -> None:
        """Set one sidecar field of the shield of `cable` (`wires.<cable>.s`: `shield_end_a`,
        `shield_end_b`, `shield_pin_a`, `shield_pin_b`); None removes it."""
        c = self.cables.get(cable)
        if c is None:
            raise DocError(f"There is no cable {cable}.")
        if not c.get("shield"):
            raise DocError(f"{cable} has no shield. Set Shield to yes first.")
        if key not in SHIELD_FIELDS:
            raise DocError(f"A shield has no field '{key}'.")
        raw = self.meta.wire(cable, "s").to_dict()
        if value is None or value == "":
            raw.pop(key, None)
        else:
            raw[key] = value
        rec = WireMeta.read(f"wires.{cable}.s", raw)
        records = self.meta.wires.setdefault(cable, {})
        if rec.to_dict():
            records["s"] = rec
        else:
            records.pop("s", None)
            if not records:
                del self.meta.wires[cable]

    # ---- accessories (WireViz `additional_components`) ---------------------------------------
    def _accessory_owner(self, part: str, name: str) -> dict[str, Any]:
        table = {"connector": self.connectors, "cable": self.cables}.get(part)
        if table is None:
            raise DocError(f"Only a connector or a cable has accessories, not a {part}.")
        if name not in table:
            raise DocError(f"There is no {part} {name}.")
        return table[name]

    def accessories(self, part: str, name: str) -> list[dict[str, Any]]:
        """The accessories (WireViz `additional_components`) of connector or cable `name`
        (`part`: "connector" or "cable"), as the file has them. Read them, do not change them."""
        items = self._accessory_owner(part, name).get("additional_components")
        return [a for a in items if isinstance(a, dict)] if isinstance(items, list) else []

    def set_accessory(self, part: str, name: str, row: int, key: str, value: object) -> None:
        """Set field `key` (`ACCESSORY_KEYS`) of accessory `row` of connector or cable `name`.
        Row `len(accessories)` is a new accessory: give its type first. An empty type removes
        the accessory, an empty other field its key. `qty` is a number above 0; a
        `qty_multiplier` is one of `QTY_MULTIPLIERS[part]`. The list stays WireViz data."""
        owner = self._accessory_owner(part, name)
        items = [dict(a) for a in self.accessories(part, name)]
        if key not in ACCESSORY_KEYS:
            raise DocError(f"An accessory has no field '{key}'.")
        if not 0 <= row <= len(items):
            raise DocError(f"{name} has no accessory {row + 1}.")
        text = "" if value is None else str(value).strip()
        if row == len(items):  # the new row
            if key != "type":
                raise DocError("Give the type of a new accessory first.")
            if not text:
                return
            items.append({})
        if key == "type" and not text:
            del items[row]
        elif not text:
            items[row].pop(key, None)
        else:
            items[row][key] = _accessory_value(part, key, text)
        if items:
            owner["additional_components"] = [_accessory_order(a) for a in items]
        else:
            owner.pop("additional_components", None)

    def set_accessory_cells(
        self, part: str, name: str, row: int, column: int, cells: Sequence[Sequence[str]]
    ) -> None:
        """Set a block of cells (a paste from a spreadsheet) of the accessories of `name`, from
        cell (`row`, `column`); the columns are `ACCESSORY_KEYS`. A row past the last one is a
        new accessory: the block must hold its type. A pasted type may not be empty. Every cell
        is set or, on an error, none (`DocError`)."""
        if any(column + len(line) > len(ACCESSORY_KEYS) for line in cells) or column < 0:
            raise DocError(f"The cells reach past the last column ({len(ACCESSORY_KEYS)}).")

        def edit() -> None:
            for r, line in enumerate(cells):
                for c, text in enumerate(line):
                    key = ACCESSORY_KEYS[column + c]
                    if key == "type" and not text.strip():
                        raise DocError(f"Row {row + r + 1}: an accessory needs a type.")
                    self.set_accessory(part, name, row + r, key, text)

        self._all_or_nothing("paste", edit)

    def wires_at(self, cid: str, pin: str) -> list[Wire]:
        return [
            w
            for w in self.wires()
            if (w.from_connector, w.from_pin) == (cid, pin)
            or (w.to_connector, w.to_pin) == (cid, pin)
        ]

    def copy(self) -> HarnessDoc:
        """A deep copy (the same as `copy.deepcopy`, also for a value used at two places, but
        faster for the plain YAML data: a harness of 20,000 wires, REQ-PERF-01)."""
        doc = HarnessDoc(
            copy_data(self.data), copy.deepcopy(self.meta), base=self.base, pictures=self.pictures
        )
        doc.header_yml, doc.header_meta = self.header_yml, self.header_meta
        return doc

    # ---- solder joints, device connectors (added in one block, see the module) -------------
    def set_splice_termination(self, cid: str, termination: str | None) -> None:
        """A splice is a crimp splice or a solder joint: the sidecar `termination` (`crimp` or
        `solder`) of its pin 1. For a joint (`add_solder_joint`) it is the termination of each
        of its pins. None removes it."""
        if self._connector(cid).get("style") == "simple":
            pins = ["1"]
        elif self.is_joint(cid):
            pins = self.pins(cid)
        else:
            raise DocError(f"{cid} is not a splice.")
        records = self.meta.pins.setdefault(cid, {})
        for pin in pins:
            old = self.meta.pin(cid, pin)
            try:
                rec = PinMeta.read(
                    f"pins.{cid}.{pin}", {**old.to_dict(), "termination": termination}
                )
            except ValueError as exc:  # MetaError: a value that is not crimp or solder
                raise DocError(str(exc)) from None
            if termination is None:
                rec = replace(rec, termination=None)
            if rec.to_dict():
                records[pin] = rec
            else:
                records.pop(pin, None)
        if not records:
            del self.meta.pins[cid]

    def split_wire(
        self,
        cable: str,
        wire: int,
        splice_id: str | None = None,
        *,
        termination: str | None = None,
    ) -> tuple[str, tuple[str, int]]:
        """Cut wire `cable:wire` (A to B) at a new splice S: the wire then goes from A to S, and
        a new wire goes from S to B. Returns the splice and the new wire (cable, wire).

        The first part keeps its place: its cable, its wire number, its colour, signal, gauge,
        length and its sidecar record. The second part is a one-wire cable of its own
        (`W<n>`) with the colour, the signal (wire label) and the gauge of the wire. It gets
        no length: WireViz holds one length per cable, and the tool does not divide it (check
        the length of both parts). Of the sidecar record, the second part gets what belongs
        to both parts: `part_id` and `emc_class`; the strip length at end B (`strip_b_mm`)
        moves to it, because end B is now its end. The other fields (label, note, twisted
        group, shield fields) stay on the first part. `termination` (`crimp` or `solder`) is
        the kind of the splice. All or nothing: WireViz checks the result; on an error
        (`DocError`) the document does not change."""
        w = self.wire(cable, wire)
        if w.from_connector is None and w.to_connector is None:
            raise DocError(f"{w.id} has no end on a pin.")
        before = copy.deepcopy(self.data), copy.deepcopy(self.meta)
        try:
            fields = self.wire_fields(cable, wire)
            old = self.meta.wire(cable, wire)
            sid = self.add_splice(splice_id, termination)
            entry = self.data["connections"][w.index]
            if w.to_connector is not None:
                entry[-1] = {sid: [1]}
            else:
                entry.append({sid: [1]})
            b = None if w.to_connector is None else (w.to_connector, str(w.to_pin))
            keys = ("part_id", "emc_class", "strip_b_mm")
            side = {k: getattr(old, k) for k in keys if getattr(old, k) is not None}
            second = self.add_wire((sid, "1"), b, **side)
            target = self.cables[second[0]]
            if fields.get("colour"):
                target["colors"] = [fields["colour"]]
            if fields.get("signal"):
                target["wirelabels"] = [fields["signal"]]
            for key in ("gauge", "gauge_unit", "show_equiv"):  # as WireViz holds the gauge
                if key in self.cables[cable]:
                    target[key] = copy.deepcopy(self.cables[cable][key])
            if old.strip_b_mm is not None:
                self.meta.wires[cable][str(wire)] = replace(old, strip_b_mm=None)
            self.check()
        except (ValueError, KeyError) as exc:  # DocError, HarnessError, MetaError
            self.data, self.meta = before
            if isinstance(exc, DocError):
                raise
            raise DocError(f"{w.id} cannot be cut: {exc}") from exc
        return sid, second

    def insert_connector_as(
        self,
        cid: str,
        attrs: Mapping[str, Any],
        *,
        connector_meta: ConnectorMeta | None = None,
        pin_meta: Mapping[str, PinMeta] | None = None,
        base: str | Path | None = None,
    ) -> str:
        """As `insert_connector`, but with the name `cid` (a device connector `OBC_J101`). A name
        that is taken, or one that cannot be a name, is a `DocError`: nothing is renamed."""
        return self._insert(cid.strip(), attrs, connector_meta, pin_meta, base)

    def add_wire_at(
        self, a: tuple[str, str] | None, b: tuple[str, str] | None, cable: str, wire: int
    ) -> tuple[str, int]:
        """A wire from pin `a` to pin `b` as wire number `wire` of cable `cable`. A new name
        makes a new cable. When `wire` is above the wire count of the cable, the count becomes
        `wire`. A wire number that a wire of the cable uses is refused."""
        ea, eb = self._end(a, "From"), self._end(b, "To")
        if ea is None and eb is None:
            raise DocError("A wire needs at least one end on a pin.")
        if ea is not None and ea == eb:
            raise DocError("A wire cannot start and end on the same pin.")
        if wire < 1:
            raise DocError(f"{wire} is not a wire number; the first wire is 1.")
        c = self.cables.get(cable)
        if c is None:
            self._new_id(cable)
            c = self.cables[cable] = {"wirecount": 0}
        for entry in self.data["connections"]:
            if isinstance(entry, list) and any(isinstance(x, dict) and cable in x for x in entry):
                w = _one_wire(entry, self.cables)
                if w is not None and (w[0], w[1]) == (cable, wire):
                    raise DocError(f"Wire {wire} of {cable} is in use.")
        count = int(c.get("wirecount", len(c.get("colors", []))))
        if wire > count:
            self._grow(cable, wire)
        entry_new: list[dict[str, list[Any]]] = []
        if ea:
            entry_new.append({ea[0]: [yaml_pin(ea[1])]})
        entry_new.append({cable: [wire]})
        if eb:
            entry_new.append({eb[0]: [yaml_pin(eb[1])]})
        self.data["connections"].append(entry_new)
        return cable, wire

    # ---- joints, groups of wires, the clipboard (wave 10) -----------------------------------
    def _all_or_nothing(self, what: str, edit: Callable[[], T]) -> T:
        """Run `edit`, then let WireViz check the document. On an error the document does not
        change: a `DocError` comes through as it is, any other error becomes a `DocError` that
        starts with `what`."""
        before = copy_data(self.data), copy.deepcopy(self.meta)
        try:
            out = edit()
            self.check()
        except (ValueError, KeyError) as exc:  # DocError, HarnessError, MetaError
            self.data, self.meta = before
            if isinstance(exc, DocError):
                raise
            raise DocError(f"{what}: {exc}") from exc
        return out

    def is_joint(self, cid: str) -> bool:
        """True for a joint: the sidecar marks the connector `joint: true`."""
        return self.meta.connector(cid).joint is True

    def add_solder_joint(self, inputs: int = 2, cid: str | None = None) -> str:
        """A new solder joint: a WireViz connector with the pins IN1..IN<inputs> and OUT (2 to 16
        inputs), named `cid` or the next free `S<n>`. WireViz draws it as a connector, so that
        each input pin and the output pin is visible. The sidecar marks it `joint: true` (the
        rules, the nets and the plan take all its pins as one electrical node, as the pin of a
        splice) and gives each pin the termination `solder`. Returns the name."""
        low, high = JOINT_INPUTS
        if isinstance(inputs, bool) or not isinstance(inputs, int) or not low <= inputs <= high:
            raise DocError(f"A solder joint has {low} to {high} inputs, not {inputs}.")
        cid = (cid or self.next_id("S")).strip()
        self._new_id(cid)
        pins = [f"IN{n}" for n in range(1, inputs + 1)] + ["OUT"]
        self.connectors[cid] = {"type": "Solder joint", "pins": pins}
        self.meta.connectors[cid] = ConnectorMeta(joint=True)
        self.meta.pins[cid] = {p: PinMeta(termination="solder") for p in pins}
        return cid

    def set_joint(self, cid: str, kind: str | None) -> None:
        """Treat the connector `cid` as a joint, or not: `kind` (`solder` or `crimp`) marks it
        `joint: true` in the sidecar and gives each of its pins that termination; all its pins
        are then one electrical node for the rules, the nets and the plan (for a connector that
        is drawn as a part, such as an imported lap splice of 1 or 2 pins). None removes the
        mark; the terminations of the pins stay. The `.yml` does not change."""
        c = self._connector(cid)
        if c.get("style") == "simple":
            raise DocError(f"{cid} is a splice already: its one pin is one node.")
        if kind is None:
            rec = self.meta.connector(cid)
            if rec.joint is not None:
                rec = replace(rec, joint=None)
                if rec.to_dict():
                    self.meta.connectors[cid] = rec
                else:
                    self.meta.connectors.pop(cid, None)
            return
        if kind not in TERMINATIONS:
            raise DocError(f"A joint is {' or '.join(TERMINATIONS)}, not {kind}.")
        self.meta.connectors[cid] = replace(self.meta.connector(cid), joint=True)
        self.set_splice_termination(cid, kind)

    def _wire_values(self, wires: Sequence[Wire]) -> list[tuple[str, str]]:
        """(colour, signal) of each wire, as WireViz reads them (also from a `color_code`)."""
        harness = self.parse()
        out = []
        for w in wires:
            n = w.wire - 1
            colours = harness.cables[w.cable].colors if w.cable in harness.cables else []
            labels = self.cables[w.cable].get("wirelabels", [])
            colour = str(colours[n]) if n < len(colours) and colours[n] else ""
            label = str(labels[n]) if n < len(labels) and labels[n] else ""
            out.append((colour, label))
        return out

    def _same_cable_value(
        self, sources: Sequence[str], keys: Sequence[str], what: str
    ) -> dict[str, Any]:
        """The WireViz `keys` (gauge or length) that all `sources` share; `DocError` when they
        differ: one cable holds one gauge and one length."""
        values = {s: {k: self.cables[s][k] for k in keys if k in self.cables[s]} for s in sources}
        first = values[sources[0]]
        other = next((s for s in sources if values[s] != first), None)
        if other is not None:

            def show(v: dict[str, Any]) -> str:
                return " ".join(str(x) for x in v.values()) or "none"

            raise DocError(
                f"The wires have different {what}s ({sources[0]}: {show(first)}, {other}: "
                f"{show(values[other])}). A cable has one {what}: give the wires the same "
                f"{what} first."
            )
        return copy_data(first)

    def _place_wire(self, w: Wire, cable: str, wire: int) -> None:
        """Make the connection set of wire `w` name wire `wire` of `cable`."""
        entry = self.data["connections"][w.index]
        for i, item in enumerate(entry):
            if isinstance(item, dict) and w.cable in item:
                entry[i] = {cable: [wire]}
                return

    def _named(self, cable: str) -> bool:
        """True when a connection set names `cable` (a wire or its shield)."""
        return any(
            isinstance(entry, list) and any(isinstance(x, dict) and cable in x for x in entry)
            for entry in self.data["connections"]
        )

    def _rename_targets(self, moves: Mapping[str, str]) -> None:
        """Waiver targets that name a moved wire (`W1:1`, `W1:1+W2:1`) or a moved shield end
        (`C1:s/a`) name its new place."""

        def one(part: str) -> str:
            head, sep, tail = part.partition("/")
            return moves.get(part) or (moves[head] + sep + tail if head in moves else part)

        self.meta.waivers = [
            replace(w, target="+".join(one(p) for p in w.target.split("+")))
            for w in self.meta.waivers
        ]

    def group_wires(
        self, wires: Sequence[tuple[str, int]], cable: str | None = None, *, bundle: bool = False
    ) -> str:
        """Move the wires (cable, wire number; at least 2) into ONE new cable, named `cable` or
        the next free `W<n>`. Returns its name. All or nothing.

        Each wire keeps its ends, its colour, its signal and its sidecar record (which moves to
        the new cable and wire number); the twisted groups are names in the sidecar and keep
        their meaning. The wires get the numbers 1, 2, ... in the order given, but the wires
        without a colour come last (the WireViz colours are a list without gaps). WireViz holds
        one gauge and one length per cable: the wires must have the same gauge and length (or
        none), else `DocError`. `bundle=True` makes a WireViz bundle (`category: bundle`). The
        part data of the old cables (WireViz `pn`, `manufacturer`, ...) is not copied: it names
        the old cable. Old cables left with no connection are removed. Waivers that name a
        moved wire name it at its new place.

        Shields: a shielded cable that keeps wires keeps its shield. When all wires of a
        shielded cable move, the new cable takes its shield (with the shield connections and
        the sidecar `wires.<cable>.s`) only if the wires come from that cable alone and the new
        cable is not a bundle; else `DocError` (set Shield to no first)."""
        keys = [(str(c), int(n)) for c, n in wires]
        if len(keys) < 2:
            raise DocError("Select at least two wires to group into one cable.")
        twice = next((k for k in keys if keys.count(k) > 1), None)
        if twice is not None:
            raise DocError(f"The wire {twice[0]}:{twice[1]} is named twice.")
        found = [self.wire(c, n) for c, n in keys]
        name = (cable or self.next_id("W")).strip()
        self._new_id(name)
        sources = list(dict.fromkeys(w.cable for w in found))
        moving = set(keys)
        emptied = [
            s
            for s in sources
            if all((x.cable, x.wire) in moving for x in self.wires() if x.cable == s)
        ]
        shield: Any = None
        for s in sources:
            if not self.cables[s].get("shield") or s not in emptied:
                continue
            if bundle or len(sources) > 1:
                why = "a bundle has no shield" if bundle else "the other wires are not in it"
                raise DocError(
                    f"{s} has a shield, and the shield cannot go to the new cable: {why}. "
                    f"Set Shield of {s} to no first, or group the wires of {s} alone."
                )
            shield = self.cables[s]["shield"]
        gauge = self._same_cable_value(sources, GAUGE_KEYS, "gauge")
        length = self._same_cable_value(sources, LENGTH_KEYS, "length")
        values = self._wire_values(found)
        order = sorted(range(len(found)), key=lambda i: not values[i][0])  # stable

        def edit() -> str:
            attrs: dict[str, Any] = {"wirecount": len(found)}
            colours = [values[i][0] for i in order if values[i][0]]
            labels = [values[i][1] for i in order]
            if colours:
                attrs["colors"] = colours
            if any(labels):
                attrs["wirelabels"] = labels
            attrs.update(gauge)
            attrs.update(length)
            if bundle:
                attrs["category"] = "bundle"
            if shield is not None:
                attrs["shield"] = shield
            self.cables[name] = attrs
            moves: dict[str, str] = {}
            records: dict[str, WireMeta] = {}
            for number, i in enumerate(order, start=1):
                w = found[i]
                self._place_wire(w, name, number)
                rec = self.meta.wires.get(w.cable, {}).pop(str(w.wire), None)
                if rec is not None:
                    records[str(number)] = rec
                moves[w.id] = f"{name}:{number}"
            if shield is not None:  # the one source: its shield connections and record move
                src = sources[0]
                for entry in self.data["connections"]:
                    for k, item in enumerate(entry if isinstance(entry, list) else []):
                        if isinstance(item, dict) and src in item:
                            entry[k] = {name: item[src]}
                rec = self.meta.wires.get(src, {}).pop("s", None)
                if rec is not None:
                    records["s"] = rec
                moves[f"{src}:s"] = f"{name}:s"
            for s in sources:
                if not self._named(s):
                    del self.cables[s]
                    self.meta.wires.pop(s, None)
                elif s in self.meta.wires and not self.meta.wires[s]:
                    del self.meta.wires[s]
            if records:
                self.meta.wires[name] = records
            self._rename_targets(moves)
            return name

        return self._all_or_nothing(f"The wires cannot be grouped into {name}", edit)

    def ungroup_cable(self, cable: str) -> list[tuple[str, int]]:
        """Make each wire of `cable` a one-wire cable of its own (the next free names `W<n>`, in
        the order of the wire numbers) and remove `cable`. Each wire keeps its ends, colour,
        signal, the gauge and length of the cable and its sidecar record. A shield cannot be
        split over single wires: a shielded cable is a `DocError` (set Shield to no first).
        Returns the new (cable, 1) pairs. All or nothing."""
        c = self.cables.get(cable)
        if c is None:
            raise DocError(f"There is no cable {cable}.")
        if c.get("shield"):
            raise DocError(
                f"{cable} has a shield, and a shield cannot be split over single wires. "
                f"Set Shield of {cable} to no first."
            )
        found = sorted((w for w in self.wires() if w.cable == cable), key=lambda w: w.wire)
        if not found:
            raise DocError(f"{cable} has no wire to ungroup.")
        values = self._wire_values(found)
        keep = {k: copy_data(c[k]) for k in (*GAUGE_KEYS, *LENGTH_KEYS) if k in c}

        def edit() -> list[tuple[str, int]]:
            out: list[tuple[str, int]] = []
            moves: dict[str, str] = {}
            for w, (colour, label) in zip(found, values, strict=True):
                name = self.next_id("W")
                attrs: dict[str, Any] = {"wirecount": 1}
                if colour:
                    attrs["colors"] = [colour]
                if label:
                    attrs["wirelabels"] = [label]
                attrs.update(copy_data(keep))
                self.cables[name] = attrs
                self._place_wire(w, name, 1)
                rec = self.meta.wires.get(cable, {}).get(str(w.wire))
                if rec is not None:
                    self.meta.wires[name] = {"1": rec}
                moves[w.id] = f"{name}:1"
                out.append((name, 1))
            del self.cables[cable]
            self.meta.wires.pop(cable, None)
            self._rename_targets(moves)
            return out

        return self._all_or_nothing(f"{cable} cannot be ungrouped", edit)

    # ---- the clipboard ----------------------------------------------------------------------
    def copy_items(self, connectors: Sequence[str], cables: Sequence[str] = ()) -> str:
        """The clipboard text of the connectors and cables: `CLIPBOARD_MARK`, then YAML with
        `connectors` (their WireViz data), `cables`, `connections` and `meta` (the sidecar
        records of these objects). It holds each connection set whose connectors are all
        selected (the wires between selected connectors, a wire with an open end at a selected
        connector, a mate of two selected connectors), the cables of these wires, and the
        selected cables. No positions, no waivers. `DocError` for an unknown name."""
        chosen = list(dict.fromkeys(str(c) for c in connectors))
        for cid in chosen:
            self._connector(cid)
        picked = list(dict.fromkeys(str(c) for c in cables))
        for cab in picked:
            if cab not in self.cables:
                raise DocError(f"There is no cable {cab}.")
        if not chosen and not picked:
            raise DocError("Select a connector or a cable to copy.")
        selected = set(chosen)
        sets: list[Any] = []
        used: dict[str, set[str]] = {cab: set() for cab in picked}
        for entry in self.data["connections"]:
            if not isinstance(entry, list):
                continue
            names = [k for x in entry if isinstance(x, dict) for k in x]
            ends = [k for k in names if k in self.connectors]
            if not ends or not set(ends) <= selected:
                continue
            sets.append(copy_data(entry))
            for x in entry:
                for k, via in x.items() if isinstance(x, dict) else ():
                    if k in self.cables:
                        items = via if isinstance(via, list) else [via]
                        used.setdefault(k, set()).update(pin_key(v) for v in items)
        meta = Meta()
        for cid in chosen:
            if cid in self.meta.connectors:
                meta.connectors[cid] = self.meta.connectors[cid]
            if self.meta.pins.get(cid):
                meta.pins[cid] = dict(self.meta.pins[cid])
        for cab, numbers in used.items():
            records = self.meta.wires.get(cab, {})
            recs = {w: r for w, r in records.items() if w in numbers or w == "s"}
            if recs:
                meta.wires[cab] = recs
        out: dict[str, Any] = {
            "connectors": {cid: copy_data(self.connectors[cid]) for cid in chosen},
            "cables": {cab: copy_data(self.cables[cab]) for cab in used},
            "connections": sets,
            "meta": meta.to_dict(),
        }
        out = {k: v for k, v in out.items() if v}
        return f"{CLIPBOARD_MARK}\n{dump_yaml(out)}"

    def paste_items(self, text: str) -> list[str]:
        """Insert the clipboard text of `copy_items`. Each connector and cable keeps its name
        when the name is free, else it gets the next free name with the same letters (J3 ->
        J7); the wires and the sidecar records follow the new names. Returns the new connector
        names, then the new cable names, in the order of the text. All or nothing: a text
        without `CLIPBOARD_MARK`, larger than 5 MB, or with bad data is a `DocError` with the
        reason, and the document does not change."""
        clip, side = read_clipboard(text, self)
        taken = set(self.connectors) | set(self.cables)
        rename: dict[str, str] = {}
        for old in [*clip["connectors"], *clip["cables"]]:
            new = old
            if new in taken:
                prefix = re.sub(r"\d+$", "", old)
                n = 1
                while f"{prefix}{n}" in taken:
                    n += 1
                new = f"{prefix}{n}"
            taken.add(new)
            rename[old] = new

        def edit() -> list[str]:
            for cid, attrs in clip["connectors"].items():
                self.connectors[rename[cid]] = attrs
            for cab, attrs in clip["cables"].items():
                self.cables[rename[cab]] = attrs
            for entry in clip["connections"]:
                self.data["connections"].append(
                    [
                        {rename.get(k, k): v for k, v in x.items()} if isinstance(x, dict) else x
                        for x in entry
                    ]
                )
            for cid, rec in side.connectors.items():
                self.meta.connectors[rename[cid]] = rec
            for cid, pins in side.pins.items():
                self.meta.pins[rename[cid]] = pins
            for cab, recs in side.wires.items():
                self.meta.wires[rename[cab]] = recs
            return list(rename.values())

        return self._all_or_nothing("The clipboard text cannot be pasted", edit)


_ATOMS = frozenset((str, int, float, bool, type(None)))


def copy_data(value: T) -> T:
    """`copy.deepcopy` of YAML data: dicts and lists are copied here, texts and numbers are
    kept, anything else goes to `copy.deepcopy`. A dict or list used at two places is copied
    once and used at the two places of the copy, as `copy.deepcopy` does."""
    return _copy(value, {})  # type: ignore[no-any-return]


def _copy(value: Any, memo: dict[int, Any]) -> Any:
    kind = type(value)
    if kind is dict:
        found = memo.get(id(value))
        if found is not None:
            return found
        out: dict[Any, Any] = {}
        memo[id(value)] = out
        for k, v in value.items():
            key = k if type(k) in _ATOMS else _copy(k, memo)
            out[key] = v if type(v) in _ATOMS else _copy(v, memo)
        return out
    if kind is list:
        found = memo.get(id(value))
        if found is not None:
            return found
        items: list[Any] = []
        memo[id(value)] = items
        items.extend([v if type(v) in _ATOMS else _copy(v, memo) for v in value])
        return items
    if kind in _ATOMS:
        return value
    return copy.deepcopy(value, memo)


# ---- the clipboard ------------------------------------------------------------------------------
_BAD_INPUT = (ValueError, TypeError, KeyError, AttributeError, IndexError)


def _clip_table(raw: Mapping[str, Any], key: str) -> dict[str, Any]:
    """The mapping `key` of a clipboard text: names (text) to mappings of WireViz data."""
    table = raw.get(key) or {}
    if not isinstance(table, dict):
        raise DocError(f"The clipboard text: {key} must be a mapping.")
    for name, attrs in table.items():
        if not isinstance(name, str) or not isinstance(attrs, dict):
            raise DocError(f"The clipboard text: each of the {key} is a name with a mapping.")
    return table


def read_clipboard(text: str, doc: HarnessDoc | None = None) -> tuple[dict[str, Any], Meta]:
    """The data of a clipboard text of `HarnessDoc.copy_items`, checked strictly: the WireViz
    data (connectors, cables, connections) in the normal form, and the sidecar records. The
    text starts with `CLIPBOARD_MARK`, is at most 5 MB, is safe YAML without aliases, has only
    the keys of `CLIPBOARD_KEYS`, names in its connections only what it holds, and WireViz
    reads it (with the pictures of `doc`, the document to paste into). Else `DocError` with
    the reason."""
    if not isinstance(text, str) or not text.startswith(CLIPBOARD_MARK):
        raise DocError("The clipboard holds no connectors or cables of Harness Design Studio.")
    if len(text) > CLIPBOARD_LIMIT:
        raise DocError("The clipboard text is larger than 5 MB. Copy fewer connectors.")
    if text[len(CLIPBOARD_MARK) :].split("\n", 1)[0].strip():
        raise DocError("The clipboard holds no connectors or cables of Harness Design Studio.")
    try:
        for event in yaml.parse(text, Loader=yaml.SafeLoader):
            if isinstance(event, yaml.AliasEvent):
                raise DocError("The clipboard text uses a YAML alias (*name). Paste plain data.")
        raw = load_yaml(text)
    except yaml.YAMLError as exc:
        raise DocError(yaml_error("clipboard", exc, text)) from exc
    if not isinstance(raw, dict):
        raise DocError("The clipboard text holds no connectors or cables.")
    unknown = sorted(str(k) for k in raw if k not in CLIPBOARD_KEYS)
    if unknown:
        raise DocError(
            f"The clipboard text has the unknown key {unknown[0]}; the keys are "
            f"{', '.join(CLIPBOARD_KEYS)}."
        )
    connectors, cables = _clip_table(raw, "connectors"), _clip_table(raw, "cables")
    if not connectors and not cables:
        raise DocError("The clipboard text holds no connector and no cable.")
    check = HarnessDoc()
    for name in [*connectors, *cables]:
        check._new_id(name)  # a name that a connector or a cable can have
        check.connectors[name] = {}
    connections = raw.get("connections") or []
    if not isinstance(connections, list) or not all(isinstance(e, list) for e in connections):
        raise DocError("The clipboard text: connections must be a list of connection sets.")
    for entry in connections:
        for item in entry:
            if isinstance(item, str) and is_arrow(item):
                continue
            if not isinstance(item, dict) or len(item) != 1:
                raise DocError("The clipboard text: a connection set holds a bad value.")
            name = next(iter(item))
            if name not in connectors and name not in cables:
                raise DocError(
                    f"The clipboard text: a connection names {name}, which it does not hold."
                )
    side_raw = raw.get("meta") or {}
    if not isinstance(side_raw, dict):
        raise DocError("The clipboard text: meta must be a mapping.")
    extra = sorted(str(k) for k in side_raw if k not in ("connectors", "pins", "wires"))
    if extra:
        raise DocError(f"The clipboard text: meta has the unknown key {extra[0]}.")
    data = {"connectors": connectors, "cables": cables, "connections": connections}
    try:
        side = Meta.from_dict(side_raw)
        here = doc if doc is not None else HarnessDoc()
        clip = normalise(copy_data(data), here.base, here.wireviz_data(data))
        check_sidecar(here.parse(clip), side, clip)
    except _BAD_INPUT as exc:  # MetaError, HarnessError, or a value of a wrong kind
        raise DocError(f"The clipboard text is not a valid harness: {exc}") from exc
    if set(clip["connectors"]) != set(connectors) or set(clip["cables"]) != set(cables):
        raise DocError("The clipboard text names objects that it does not hold.")
    clip["connectors"] = {k: clip["connectors"][k] for k in connectors}
    clip["cables"] = {k: clip["cables"][k] for k in cables}
    return clip, side


# ---- pictures -----------------------------------------------------------------------------------
def picture_paths(data: Mapping[str, Any]) -> set[str]:
    """The relative picture paths (`image.src`) of the connectors and cables of `data`."""
    out: set[str] = set()
    for section in ("connectors", "cables"):
        table = data.get(section)
        for attrs in table.values() if isinstance(table, dict) else ():
            image = attrs.get("image") if isinstance(attrs, dict) else None
            src = image.get("src") if isinstance(image, dict) else None
            if isinstance(src, str) and src and not Path(src).is_absolute():
                out.add(src)
    return out


def with_picture_files(data: dict[str, Any], files: Mapping[str, Path]) -> dict[str, Any]:
    """`data` with each picture path of `files` as the path of its file. Only the parts with
    such a picture are copied; without one, `data` itself."""
    if not files:
        return data
    out = dict(data)
    for section in ("connectors", "cables"):
        table = data.get(section)
        if not isinstance(table, dict):
            continue
        new = dict(table)
        for name, attrs in table.items():
            image = attrs.get("image") if isinstance(attrs, dict) else None
            src = image.get("src") if isinstance(image, dict) else None
            if isinstance(image, dict) and isinstance(src, str) and src in files:
                new[name] = {**attrs, "image": {**image, "src": str(files[src])}}
        out[section] = new
    return out


def same_picture(a: Path, b: Path) -> bool:
    """True when the file `b` is the file `a` or has the same bytes."""
    if not b.is_file():
        return False
    if a.absolute().resolve() == b.absolute().resolve():
        return True
    return a.stat().st_size == b.stat().st_size and a.read_bytes() == b.read_bytes()


def copy_picture(source: Path, target: Path) -> bool:
    """Copy `source` to `target` through a temporary file; False when it is there already.
    Raises `OSError`."""
    if same_picture(source, target):
        return False
    target.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_bytes(target, source.read_bytes(), backup=False)
    return True


def _pair_message(exc: PairError, yml: Path) -> str:
    """The message of a failed save of the `.yml` and its sidecar: the disk error, and what is
    on the disk now."""
    text = disk_message(exc.cause, exc.path)
    if exc.restored is None:
        return f"{text} Nothing was saved."
    if exc.restored:
        return f"{text} Nothing was saved: {yml.name} is as it was before."
    return (
        f"{text} {yml.name} is saved but its sidecar is not; the {yml.name} before is in "
        f"{yml.name}.bak."
    )


# ---- the normal form ----------------------------------------------------------------------------
def _accessory_value(part: str, key: str, text: str) -> Any:
    """The value of field `key` of an accessory as WireViz reads it (see `set_accessory`)."""
    if key == "qty":
        try:
            number = Decimal(text)
        except ArithmeticError:
            number = Decimal(0)
        if not number.is_finite() or number <= 0:
            raise DocError(f"The quantity must be a number above 0, not '{text}'.")
        return length_number(number)
    if key == "qty_multiplier" and text not in QTY_MULTIPLIERS[part]:
        words = ", ".join(QTY_MULTIPLIERS[part])
        raise DocError(f"The multiplier of a {part} accessory is one of {words}, not '{text}'.")
    return text


def _accessory_order(item: Mapping[str, Any]) -> dict[str, Any]:
    """`item` with its keys in the order of `ACCESSORY_KEYS`, then the others (`bgcolor`)."""
    known = {k: item[k] for k in ACCESSORY_KEYS if k in item}
    return known | {k: v for k, v in item.items() if k not in known}


def _end_of(cid: str | None, pin: str | None) -> tuple[str, str] | None:
    return None if cid is None or pin is None else (cid, pin)


def _one_wire(
    entry: object, cables: Mapping[str, Any]
) -> tuple[str, int, str | None, str | None, str | None, str | None] | None:
    """(cable, wire, from connector, from pin, to connector, to pin) of a one-wire set."""
    if not isinstance(entry, list) or not 1 <= len(entry) <= 3:
        return None
    items = [next(iter(x.items())) if isinstance(x, dict) and len(x) == 1 else None for x in entry]
    if any(i is None for i in items):
        return None
    names = [str(k) for k, _ in items]  # type: ignore[misc]
    pos = [i for i, n in enumerate(names) if n in cables]
    if len(pos) != 1:
        return None
    k = pos[0]
    via = items[k][1]  # type: ignore[index]
    if not isinstance(via, list) or len(via) != 1 or not isinstance(via[0], int):
        return None
    ends: list[tuple[str | None, str | None]] = []
    for i in (k - 1, k + 1):
        if 0 <= i < len(items):
            name, val = items[i]  # type: ignore[misc]
            if not isinstance(val, list) or len(val) != 1:
                return None
            ends.append((str(name), pin_key(val[0])))
        else:
            ends.append((None, None))
    if len(items) == 3 and k != 1:
        return None
    return (names[k], int(via[0]), ends[0][0], ends[0][1], ends[1][0], ends[1][1])


def _templates(raw: Mapping[str, Any]) -> dict[str, str]:
    """Designator -> template, as WireViz resolves them (`T.X1`, `T.`)."""
    options = raw.get("options")
    sep = options.get("template_separator", ".") if isinstance(options, dict) else "."
    out: dict[str, str] = {}
    auto: dict[str, int] = {}
    connections = raw.get("connections")
    for entry in connections if isinstance(connections, list) else []:
        for item in entry if isinstance(entry, list) else []:
            names = (
                list(item.keys())
                if isinstance(item, dict)
                else item
                if isinstance(item, list)
                else [item]
            )
            for name in names:
                name = str(name)
                if is_arrow(name):
                    continue
                if sep in name:
                    template, designator = name.split(sep)
                    if designator == "":
                        auto[template] = auto.get(template, 0) + 1
                        designator = f"__{template}_{auto[template]}"
                    out.setdefault(designator, template)
                else:
                    out.setdefault(name, name)
    return out


def _designator(name: str, taken: Callable[[str], bool]) -> str:
    """The name of a part that WireViz made from a template (`__F_1` for the first `F.`) in the
    normal form: the template and the instance number, `F1`, or `F1-1` when the template ends
    with a digit (`F1` and 1 would give `F11`, a name like F11). When that name is `taken`, the
    instance number with a separator (`S-1` next to an `S1` of the file), then `S-1-2` and on:
    never a name that only looks like another (AUD-51). Other names stay."""
    if not (name.startswith("__") and "_" in name[2:]):
        return name
    template, number = name[2:].rsplit("_", 1)
    first = f"{template}-{number}" if template[-1:].isdigit() else f"{template}{number}"
    candidates = [first, f"{template}-{number}"]
    for new in candidates:
        if not taken(new):
            return new
    n = 2
    while taken(f"{template}-{number}-{n}"):
        n += 1
    return f"{template}-{number}-{n}"


def _template_of(name: str, templates: Mapping[str, str]) -> str:
    """`__F_3` (made by WireViz from `F.`) -> `F`; `X1` of `T.X1` -> `T`; else the name."""
    if name.startswith("__") and "_" in name[2:]:
        return name[2:].rsplit("_", 1)[0]
    return templates.get(name, name)


def _source_order(objects: Mapping[str, T], src: object) -> list[tuple[str, T]]:
    """`objects` in the order of the YAML section `src` (WireViz orders them by the first
    connection that uses them); names that the section does not hold come last, in their order.
    With this order, the file of a save after a load is the same each time."""
    order = {str(k): i for i, k in enumerate(src)} if isinstance(src, Mapping) else {}
    return sorted(objects.items(), key=lambda kv: order.get(kv[0], len(order)))


def _keep_unused(
    raw: Mapping[str, Any],
    templates: Mapping[str, str],
    harness: Any,  # the WireViz `Harness` of `parse_harness`
    connectors: dict[str, Any],
    cables: dict[str, Any],
) -> None:
    """Keep the connectors and cables that no connection uses (a new splice, a connector with no
    wire yet). WireViz leaves them out of its harness; it reads each one here, so that a bad
    one is an error now and not later."""
    used = set(templates) | set(templates.values())
    for section, out, add in (
        ("connectors", connectors, harness.add_connector),
        ("cables", cables, harness.add_cable),
    ):
        src = raw.get(section)
        for name, attrs in src.items() if isinstance(src, dict) else ():
            name = str(name)
            if name in used or name in connectors or name in cables:
                continue
            attrs = copy.deepcopy(attrs) if isinstance(attrs, dict) else {}
            try:
                with redirect_stdout(io.StringIO()):
                    add(name, **copy.deepcopy(attrs))
            except Exception as exc:  # WireViz raises plain Exception for every input problem
                raise HarnessError(f"{name}: {exc}") from exc
            obj = (harness.connectors if section == "connectors" else harness.cables)[name]
            if section == "connectors" and obj.style != "simple" and "pins" not in attrs:
                attrs.pop("pincount", None)
                attrs["pins"] = [yaml_pin(p) for p in obj.pins]
            if section == "cables" and not {"wirecount", "colors", "color_code"} & set(attrs):
                attrs["wirecount"] = int(obj.wirecount or 0)
            out[name] = attrs


def normalise(
    raw: dict[str, Any], base_dir: Path | None = None, parsed: dict[str, Any] | None = None
) -> dict[str, Any]:
    """The same harness in the normal form (see the module). WireViz parses the input first;
    the result parses to the same connectors, cables and connections. `base_dir` is the folder
    of the file, for the image paths of WireViz; `parsed` is what WireViz reads in place of
    `raw` (`HarnessDoc.wireviz_data`: the same data with the paths of picture files)."""
    harness = parse_harness(raw if parsed is None else parsed, base_dir)
    data = {
        k: copy.deepcopy(v)
        for k, v in raw.items()
        if k not in ("connectors", "cables", "connections")
    }
    templates = _templates(raw)
    src_conn = raw.get("connectors") or {}
    src_cab = raw.get("cables") or {}
    connectors: dict[str, Any] = {}
    for name, c in harness.connectors.items():
        attrs = copy.deepcopy(src_conn.get(_template_of(name, templates), {}))
        if c.style != "simple" and "pins" not in attrs:
            attrs.pop("pincount", None)
            attrs["pins"] = [yaml_pin(p) for p in c.pins]
        new = _designator(
            name, lambda n: n in harness.connectors or n in harness.cables or n in connectors
        )
        connectors[new] = attrs
        if new != name:
            templates[f"@{name}"] = new
    rename = {k[1:]: v for k, v in templates.items() if k.startswith("@")}
    cables: dict[str, Any] = {}
    connections: list[Any] = []
    for name, c in _source_order(harness.cables, src_cab):
        new = _designator(
            name, lambda n: n in harness.cables or n in harness.connectors or n in cables
        )
        attrs = copy.deepcopy(src_cab.get(_template_of(name, templates), {}))
        if "wirecount" not in attrs and "colors" not in attrs and "color_code" not in attrs:
            attrs["wirecount"] = int(c.wirecount or 0)
        cables[new] = attrs
        for conn in c.connections:
            entry: list[dict[str, list[Any]]] = []
            if conn.from_name is not None:
                entry.append(
                    {rename.get(conn.from_name, conn.from_name): [yaml_pin(conn.from_pin)]}
                )
            entry.append({new: [conn.via_port]})
            if conn.to_name is not None:
                entry.append({rename.get(conn.to_name, conn.to_name): [yaml_pin(conn.to_pin)]})
            connections.append(entry)
    _keep_unused(raw, templates, harness, connectors, cables)
    data["connectors"] = dict(_source_order(connectors, src_conn))
    data["cables"] = dict(_source_order(cables, src_cab))
    for mate in harness.mates:  # pin mates and connector mates, rebuilt from WireViz
        a, b = rename.get(mate.from_name, mate.from_name), rename.get(mate.to_name, mate.to_name)
        if isinstance(mate, MatePin):
            connections.append(
                [{a: [yaml_pin(mate.from_pin)]}, mate.shape, {b: [yaml_pin(mate.to_pin)]}]
            )
        else:
            pa = harness.connectors[mate.from_name].pins[0]
            pb = harness.connectors[mate.to_name].pins[0]
            connections.append([{a: [yaml_pin(pa)]}, mate.shape, {b: [yaml_pin(pb)]}])
    data["connections"] = connections
    return data


def connection_set(view_connections: Sequence[tuple[Any, ...]]) -> set[tuple[str, ...]]:
    """The connections of a parsed harness as comparable text tuples (for the round-trip test)."""
    return {tuple("" if x is None else pin_key(x) for x in t) for t in view_connections}


def harness_connections(data: dict[str, Any]) -> Iterator[tuple[Any, ...]]:
    h = parse_harness(data)
    for cname, c in h.cables.items():
        for conn in c.connections:
            yield (conn.from_name, conn.from_pin, cname, conn.via_port, conn.to_name, conn.to_pin)


_ = expand  # WireViz expands "1-4" in connection sets; the normal form writes single pins
