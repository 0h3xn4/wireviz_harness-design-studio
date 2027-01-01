# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The values of a harness document: the normal form of WireViz data (`normalise`), the
checks of colours, gauges, lengths and names, the YAML writer, the pictures of a document and
the errors (`DocError`). `hds.yaml_writer` holds the document (`HarnessDoc`); this module holds
what it and its callers share."""

from __future__ import annotations

import copy
import re
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any, NamedTuple, TypeVar

import yaml

from hds.adapter import HarnessError, logo_paths, parse_harness, pin_key
from hds.colours import COLOUR_HEX
from hds.files import PairError, atomic_write_bytes, disk_message
from hds.files import leading_comments as leading_comments  # kept here for its importers
from hds.meta import WireMeta
from hds.thread_output import captured
from wireviz.DataClasses import MatePin
from wireviz.wv_helper import expand, is_arrow

WIRE_META_FIELDS = tuple(WireMeta.CHECKS)

# The WireViz keys of a cable that the wire edits own (`set_cable` refuses them).
CABLE_SHAPE_KEYS = (
    "wirecount", "colors", "color_code", "wirelabels", "gauge", "gauge_unit", "show_equiv",
    "length", "length_unit", "shield", "category",
)  # fmt: skip

# The sidecar fields of the shield of a cable (`wires.<cable>.s`).
SHIELD_FIELDS = ("shield_end_a", "shield_end_b", "shield_pin_a", "shield_pin_b")
# The sidecar part of the shield itself (`wires.<cable>.s.part_id`: the braid or foil in
# config/parts.json; the mass budget counts it on the shield line, REC-10).
SHIELD_PART = "part_id"

#: The fields of a parts list line of the harness (WireViz `additional_bom_items`: a part that
#: belongs to no connector or cable, such as labels or heat shrink for the whole harness) in the
#: column order of its table (REC-12). WireViz puts each line into the BOM as it is written.
BOM_ITEM_KEYS = (
    "description",
    "qty",
    "unit",
    "designators",
    "pn",
    "manufacturer",
    "mpn",
    "supplier",
    "spn",
)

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
# The sidecar field of an accessory (`accessories.<owner>.<row>`, roadmap R146): its part in
# config/parts.json, whose mass counts in the budget. The columns of the accessories table are
# the WireViz fields, then this one.
ACCESSORY_PART = "part_id"
ACCESSORY_COLUMN_KEYS = (*ACCESSORY_KEYS, ACCESSORY_PART)

#: The words of `qty_multiplier` that upstream WireViz knows for a connector and for a cable.
QTY_MULTIPLIERS = {
    "connector": ("pincount", "populated", "unpopulated"),
    "cable": ("wirecount", "terminations", "length", "total_length"),
}

T = TypeVar("T")

# The fewest and the most inputs and outputs of a joint (`add_solder_joint`), and the fewest pins
# in all: a joint of one input and one output is a splice of two wires (`add_splice`).
JOINT_INPUTS = (1, 64)
JOINT_OUTPUTS = (1, 64)
JOINT_MIN_PINS = 3

# The WireViz keys of the gauge and of the length of a cable: a wire takes them along.
GAUGE_KEYS = ("gauge", "gauge_unit", "show_equiv")

LENGTH_KEYS = ("length", "length_unit")

_GAUGE = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*(mm2|mm²|awg)?\s*$", re.IGNORECASE)

_LENGTH = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*(mm|cm|m)?\s*$", re.IGNORECASE)

# The length units that an entry may give, in metres. WireViz holds other units (ft, in) as they
# are written; an entry does not convert them.
LENGTH_UNITS = {"mm": Decimal("0.001"), "cm": Decimal("0.01"), "m": Decimal(1)}

# the part data of a cable that Ctrl+G carries to the new cable (HF2-14): `type` names the
# cable; the others name the part of each wire in a bundle (a list, one value per wire)
CABLE_PART_KEYS = ("type",)

WIRE_PART_KEYS = ("pn", "manufacturer", "mpn", "supplier", "spn")


@dataclass(frozen=True)
class GroupedPart:
    """What `HarnessDoc.group_wires` gives the new cable of the part data of the old cables:
    the WireViz keys it writes (`attrs`), the keys it cannot carry (`dropped`: the wires had
    different values, or some had none) and whether the new cable is a bundle."""

    attrs: dict[str, Any]
    dropped: tuple[str, ...]
    bundle: bool


@dataclass(frozen=True)
class UngroupedPart:
    """What `HarnessDoc.ungroup_cable` gives each new one-wire cable of the part data of the old
    cable (HF3-10): the WireViz keys of each wire, in the order of the wire numbers (`wires`),
    the keys it cannot carry (`dropped`: the value of a cable that is not a bundle names the
    whole cable, not one of its wires) and whether the new cables are bundles."""

    wires: tuple[dict[str, Any], ...]
    dropped: tuple[str, ...]
    bundle: bool


class DocError(ValueError):
    """An edit cannot be made. The message says why, in plain words."""


class PinUse(NamedTuple):
    """One thing of a harness on a pin (`HarnessDoc.pin_users`): `kind` is `wire` (`name`
    `W1:2`), `shield` (the cable, `W1`), `mate` (the other end, `X2:3`) or `loop` (the other
    pin, `X1:5`)."""

    kind: str
    name: str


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
def check_new_name(cid: str, *taken: Collection[str]) -> None:
    """`DocError` when `cid` cannot be the name of a new connector or cable: it is empty, it
    holds other characters than letters, digits, _ + and -, it is an arrow or starts with __,
    or one of `taken` holds it, also in other case (`sj1` beside `SJ1`, HF8-10: a label read in
    capitals would not tell the two apart)."""
    if not cid:
        raise DocError("Give the connector a name.")
    if not re.match(r"^[A-Za-z0-9_+-]+$", cid) or is_arrow(cid) or cid.startswith("__"):
        raise DocError(f"'{cid}' cannot be a name: use letters, digits, _ + and -.")
    if any(cid in names for names in taken):
        raise DocError(f"The name {cid} is taken.")
    twin = case_twin(cid, *taken)
    if twin is not None:
        raise DocError(
            f"The name {cid} differs from {twin} only in case: {twin} is there already, and a "
            f"label read in capitals would not tell them apart. Use {twin} or give another name."
        )


def case_twin(cid: str, *taken: Iterable[str]) -> str | None:
    """The first name of `taken` that equals `cid` apart from case (not `cid` itself), else
    None (HF8-10)."""
    key = cid.casefold()
    for names in taken:
        for name in names:
            if name != cid and str(name).casefold() == key:
                return str(name)
    return None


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


# ---- pictures -----------------------------------------------------------------------------------
def picture_paths(data: Mapping[str, Any]) -> set[str]:
    """The relative picture paths (`image.src`) of the connectors and cables of `data`, and the
    company logo of its HTML page (`hds.adapter.logo_paths`)."""
    out: set[str] = logo_paths(dict(data))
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


def bom_item_value(key: str, text: str) -> Any:
    """The value of field `key` of a parts list line as WireViz reads it: `qty` a number above
    0, `designators` a list of names ("J1, J2"), the others text."""
    if key == "qty":
        try:
            number = Decimal(text)
        except ArithmeticError:
            number = Decimal(0)
        if not number.is_finite() or number <= 0:
            raise DocError(f"The quantity must be a number above 0, not '{text}'.")
        return length_number(number)
    if key == "designators":
        names = [t.strip() for t in text.replace(";", ",").split(",") if t.strip()]
        return names or None
    return text


def bom_item_order(item: Mapping[str, Any]) -> dict[str, Any]:
    """`item` with its keys in the order of `BOM_ITEM_KEYS`, then the others."""
    known = {k: item[k] for k in BOM_ITEM_KEYS if k in item}
    return known | {k: v for k, v in item.items() if k not in known}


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
                with captured():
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
    return normalise_parsed(raw, base_dir, parsed)[0]


def normalise_parsed(
    raw: dict[str, Any], base_dir: Path | None = None, parsed: dict[str, Any] | None = None
) -> tuple[dict[str, Any], Any]:
    """`normalise`, and the WireViz `Harness` that it read of `raw` (or `parsed`)."""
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
    placed = list(harness.connectors)  # WireViz placed these; `_keep_unused` adds the rest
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
    connections.extend(_alone(placed, rename, connections))
    data["connections"] = connections
    return data, harness


def alone_set(entry: object, cid: str) -> bool:
    """True when a connection set names only the connector `cid` (`- [J1]`, `- [{J1: [1]}]`):
    it places the connector alone, with no wire."""
    if not isinstance(entry, list) or not entry:
        return False
    return all(x == cid or (isinstance(x, dict) and list(x) == [cid]) for x in entry)


def _alone(
    placed: Iterable[str],
    rename: Mapping[str, str],
    connections: Sequence[Sequence[Any]],
) -> list[list[str]]:
    """A set `[J1]` for each connector that a connection set places alone (`- [J1]`: a library
    device, a connector with no wire yet). WireViz draws it and lists it in the BOM; the sets
    rebuilt from the cables and mates do not hold it, so without this set a save would take it
    out of the drawing and the BOM (UPG-01). `placed` are the connectors that WireViz placed
    from the connection sets, in its order (first use)."""
    used = {
        str(name)
        for entry in connections
        for part in entry
        if isinstance(part, dict)
        for name in part
    }
    out: list[list[str]] = []
    for name in placed:
        new = rename.get(name, name)
        if new not in used:
            out.append([new])
    return out


def connection_set(view_connections: Sequence[tuple[Any, ...]]) -> set[tuple[str, ...]]:
    """The connections of a parsed harness as comparable text tuples (for the round-trip test)."""
    return {tuple("" if x is None else pin_key(x) for x in t) for t in view_connections}


def harness_connections(data: dict[str, Any]) -> Iterator[tuple[Any, ...]]:
    h = parse_harness(data)
    for cname, c in h.cables.items():
        for conn in c.connections:
            yield (conn.from_name, conn.from_pin, cname, conn.via_port, conn.to_name, conn.to_pin)


_ = expand  # WireViz expands "1-4" in connection sets; the normal form writes single pins
