# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The system block diagram of a project: blocks, subsystems and typed interfaces between blocks.

This is the one model of `hds` that is not a harness (CLAUDE.md, rule 1, the exception for the
block diagram). It holds no connectors, no pins and no wires, and it never writes into a harness.
A systems engineer says "the OBC connects to the payload via RS422 data, the payload to the PCDU
via 28 V power"; the diagram holds exactly that. The AIT engineer builds one harness per link,
the usual way.

A project has one block diagram: the file `system.blocks.yaml` (`FILE_NAME`) in the folder of
its harnesses, found there by the commands and the Workbench. It is strict like the sidecar: an
unknown key or a value of the wrong kind is an error with its path (`BlocksError`), and `format`
gives the version of the file.

    format: 1
    title: Satellite with its TVAC setup (EXAMPLE)
    subsystems:
      Platform: {}
      Avionics: {parent: Platform}
    blocks:
      OBC: {type: flight, models: [FM, EM], subsystem: Avionics, library: OBC}
      Payload: {type: flight, models: [FM, EM]}
      Bench power supply: {type: egse}
    interfaces:
      - {id: IF-1, from: OBC, to: Payload, name: RS422 data nominal, type: data,
         reqs: [REQ-COM-012]}

- A **block** is a device: `type` is `flight`, `egse`, `gse` or `facility` (`BLOCK_TYPES`);
  `models` lists the models of a flight device in the project (`FM`, `EM`, `QM`, `Flatsat`;
  EGSE, GSE and facility blocks serve every model and list none); `subsystem` is the frame that
  holds it; `library` names its device entry in the connector library; `reqs` lists the
  requirement IDs allocated to the device; `notes` is free text. The block name is the device
  name that harness connectors give in `mates_device`.
- A **subsystem** is a named frame; `parent` nests it in another one, to any depth.
- An **interface** joins two blocks: `id` (stable, made by `add_interface`), `from` and `to`
  (block names), `name` ("RS422 data nominal"), `type` (`INTERFACE_TYPES`), `reqs` (the
  requirement IDs allocated to the interface), `notes`. One pair of blocks can have any number of
  interfaces. `redundant_with` (roadmap R72) names the interface that is the other side of a
  redundant pair (`redundant_with: IF-7`): the key on one of the two is enough, a pair is read
  both ways (`redundant_partners`). `blocks verify` warns (`redundant-shared`) when both links of
  a pair are built in one harness or pass one box connector; nothing else is judged (rule 5).
- `reqs` (roadmap R27) is the list of the sidecar field of the same name (`hds.meta`): each ID a
  text that is not empty, with no spaces at the ends, no comma and no line break, each once; `[]`
  is the same as no key. The IDs are plain text: nothing is looked up or opened (rule 6).
  `check` warns (`req-unknown`) about an ID that `config/requirements.csv` does not list.
- `fields` (roadmap R48) holds the own fields of a block or an interface: a mapping of field
  name to a text or a number (`{Part number: OBC-100, Power: 12.5}`). Which fields a block or
  interface has comes from its type in `config/types.json` (`hds.vocabulary`); `check` warns
  about a value of a field that its type does not list (`unknown-field`) and about a text in a
  number field (`field-not-number`). A missing value is not a finding: the outputs show it, and a
  sum per subsystem (or over the links of a block, R60 `link_sums`) then reads "at least ...".
  No value is judged (rule 5).
- `lines` says how the interface lines are drawn: `straight` (the default) or `right-angle`
  (horizontal and vertical runs that go around the blocks, as on a systems engineering block
  diagram). It is a look of the whole diagram: `blocks diff` does not compare it.
- Blocks and subsystems can carry their place on the canvas (`x`, `y`, `width`, `height`, all
  four or none) and an interface the bend points of its line (`route`). Nothing else.

Reading (`Diagram.from_dict`, `load_blocks`) checks each value; `check` then finds what the
values mean together (a link to a block that is not there, a subsystem in itself, a model on an
EGSE block). The model is immutable: each edit (`add_block`, `rename`, `remove`, ...) returns a
new `Diagram`, so an editor keeps the old one for undo."""

from __future__ import annotations

import math
import re
from collections.abc import Collection, Iterable, Iterator, Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import yaml

from hds.block_icons import PictureError, load_picture
from hds.files import atomic_write
from hds.meta import INTERFACE_ID, REQ_ID_PATTERN, load_yaml, located, read_utf8, yaml_error
from hds.reqs import LABEL as REQS_LABEL
from hds.vocabulary import (
    SHIPPED,
    SHIPPED_BLOCK_TYPES,
    SHIPPED_INTERFACE_TYPES,
    SHIPPED_MODELS,
    TYPES_LABEL,
    BlockType,
    FieldDef,
    InterfaceType,
    Types,
    TypesError,
    check_name,
    load_types,
)

FILE_NAME = "system.blocks.yaml"  # the one block diagram of a project, in its harness folder
FORMAT = 1  # the version of the file; a later change of the format raises it
TOP_KEYS = ("format", "title", "lines", "subsystems", "blocks", "interfaces")
# how the interface lines are drawn: `straight` (from block to block, the default of a file
# without the key, so that an older file draws as before) or `right-angle` (horizontal and
# vertical runs only, around the blocks). A look, not a part of the plan.
STRAIGHT, RIGHT_ANGLE = "straight", "right-angle"
LINE_STYLES = (STRAIGHT, RIGHT_ANGLE)
NEW_LINES = RIGHT_ANGLE  # the lines of a diagram that the Workbench creates
# The shipped block types, models and interface types: defaults, not a closed list. A project
# adds its own in `config/types.json` (`hds.vocabulary`), and a file may use any name; the check
# warns about a name that no list has. Each model is also a harness kind.
BLOCK_TYPES = tuple(t.key for t in SHIPPED_BLOCK_TYPES)
TYPE_NAMES = {t.key: t.name for t in SHIPPED_BLOCK_TYPES}
MODELS = tuple(m.key for m in SHIPPED_MODELS)
INTERFACE_TYPES = tuple(t.key for t in SHIPPED_INTERFACE_TYPES)
BOX_KEYS = ("x", "y", "width", "height")
BLOCK_KEYS = ("type", "models", "subsystem", "library", "reqs", "fields", "notes", *BOX_KEYS)
SUBSYSTEM_KEYS = ("parent", "notes", "folded", *BOX_KEYS)
INTERFACE_KEYS = (
    "id",
    "from",
    "to",
    "name",
    "type",
    "redundant_with",
    "reqs",
    "fields",
    "notes",
    "route",
)
ID_PREFIX = "IF-"  # `add_interface` gives IF-1, IF-2, ...
ID_PATTERN = INTERFACE_ID  # also the ids of the sidecar `harness.implements`
SEVERITIES = ("error", "warning")


class BlocksError(ValueError):
    """The block diagram file cannot be read, or an edit is not possible. The message names the
    path of the bad value (and the file, the line and the column, when it comes from a file)."""


# ---- the values ---------------------------------------------------------------------------------
def _what(v: object) -> str:
    """What kind of value `v` is, in words (a message never quotes a value of the file)."""
    if v is None:
        return "nothing"
    if isinstance(v, bool):
        return "true or false"
    if isinstance(v, (int, float)):
        return "a number"
    if isinstance(v, str):
        return "a text"
    if isinstance(v, Mapping):
        return "a mapping"
    if isinstance(v, (list, tuple)):
        return "a list"
    return "a value of another kind"


def _name(path: str, v: object) -> str:
    """A name: a text that is not empty and has no spaces at its ends."""
    if not isinstance(v, str):
        raise BlocksError(f"{path}: give a name as a text, not {_what(v)}.")
    if not v.strip() or v != v.strip():
        raise BlocksError(f"{path}: give a name that is not empty and has no spaces at the ends.")
    return v


def block_name(path: str, v: object) -> str:
    """`v` as the name of a block or subsystem (not empty, no spaces at its ends), else
    `BlocksError` that names `path`."""
    return _name(path, v)


def _text(path: str, v: object) -> str:
    if isinstance(v, bool) or not isinstance(v, (str, int, float)):
        raise BlocksError(f"{path}: give a text, not {_what(v)}.")
    return str(v)


def _type_name(path: str, v: object, kind: bool = False) -> str:
    """A block type, an interface type or (`kind`) a model: any name (`hds.vocabulary`); the
    check warns about one that no list of the project has."""
    try:
        return check_name(path, v, kind)
    except TypesError as exc:
        raise BlocksError(str(exc)) from None


def _number(path: str, v: object) -> float:
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        raise BlocksError(f"{path}: give a finite number, not {_what(v)}.")
    return float(v)


def _mapping(path: str, v: object) -> Mapping[Any, Any]:
    if v is None:
        return {}
    if not isinstance(v, Mapping):
        raise BlocksError(f"{path}: give a mapping, not {_what(v)}.")
    return v


def read_reqs(path: str, v: object) -> tuple[str, ...]:
    """The requirement IDs `reqs` of a block or an interface (roadmap R27): a list of IDs, each
    once, in the order given, with the rules of the sidecar field `reqs` (`hds.meta`). Nothing
    (no key) and an empty list are no IDs."""
    if v is None:
        return ()
    if not isinstance(v, list):
        raise BlocksError(
            f"{path}: give a list of requirement IDs, such as [REQ-PWR-010], not {_what(v)}."
        )
    out: list[str] = []
    for i, item in enumerate(v):
        rid = _text(f"{path}[{i}]", item)
        if not re.fullmatch(REQ_ID_PATTERN, rid):
            raise BlocksError(
                f"{path}[{i}]: give a requirement ID that is not empty, with no spaces at the "
                "ends, no comma and no line break."
            )
        if rid in out:
            raise BlocksError(f"{path}[{i}]: this requirement ID is in the list twice.")
        out.append(rid)
    return tuple(out)


def reqs_from_text(path: str, text: str) -> tuple[str, ...]:
    """The requirement IDs of the text that a person types in the editor: the IDs with a comma
    between them ("REQ-1, REQ-2"), checked as `read_reqs`. An empty text is no IDs."""
    return read_reqs(path, [t.strip() for t in text.split(",") if t.strip()])


FieldValue = str | int | float
FieldValues = tuple[tuple[str, FieldValue], ...]  # (field name, value), in the order of the file


def read_fields(path: str, v: object) -> FieldValues:
    """The own fields of a block or an interface (roadmap R48): a mapping of field name (a name
    of the files: no comma, no line break, no spaces at the ends) to a text or a finite number.
    Nothing (no key) and an empty mapping are no fields."""
    out: list[tuple[str, FieldValue]] = []
    for k, value in _mapping(path, v).items():
        name = _type_name(f"{path}.{k}", k)
        where = f"{path}.{name}"
        if isinstance(value, bool) or not isinstance(value, (str, int, float)):
            raise BlocksError(f"{where}: give a text or a number, not {_what(value)}.")
        if isinstance(value, float) and not math.isfinite(value):
            raise BlocksError(f"{where}: give a finite number.")
        if isinstance(value, str) and (not value.strip() or "\n" in value):
            raise BlocksError(f"{where}: give a text that is not empty and has no line break.")
        out.append((name, value))
    return tuple(out)


def field_value(fields: FieldValues, name: str) -> FieldValue | None:
    """The value of the field `name` (None: no value)."""
    return next((v for k, v in fields if k == name), None)


def with_field(fields: FieldValues, name: str, value: FieldValue | None) -> FieldValues:
    """`fields` with the value of `name` set (in its place, else at the end; None: taken out)."""
    out = [(k, v) for k, v in fields if k != name or value is not None]
    if value is not None:
        if any(k == name for k, _v in fields):
            out = [(k, value if k == name else v) for k, v in out]
        else:
            out.append((name, value))
    return tuple(out)


def is_number(value: FieldValue | None) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def no_common_model_text(d: Diagram, i: Interface) -> str:
    """Why no model needs a harness for the interface `i` of two flight blocks: the blocks that
    have no model ticked yet ("OBC and PL have no models yet: tick them in the Properties"), or
    two model lists with nothing in common (HF5-17)."""
    empty = [n for n in (i.from_block, i.to_block) if (b := d.block(n)) and not b.models]
    if len(empty) == 2:
        return f"{empty[0]} and {empty[1]} have no models yet: tick them in the Properties"
    if empty:
        return f"{empty[0]} has no models yet: tick them in the Properties"
    return (
        "the two flight blocks have no model in common, so no harness can implement the interface"
    )


def number_text(v: float) -> str:
    """A number as a person reads it: 12.5, 3, 0.1 (no exponent, no float noise)."""
    text = f"{round(float(v), 6):.6f}".rstrip("0").rstrip(".")
    return "0" if text in ("", "-0") else text


def value_text(value: FieldValue | None, unit: str = "") -> str:
    """The value of a field as a cell: `12.5 W`, `OBC-100`; "" for no value."""
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    text = number_text(value)
    return f"{text} {unit}" if unit else text


def fields_to_dict(fields: FieldValues) -> dict[str, FieldValue]:
    return {k: (_plain(v) if isinstance(v, float) else v) for k, v in fields}


def _keys(path: str, raw: Mapping[Any, Any], allowed: tuple[str, ...]) -> None:
    for k in raw:
        if k not in allowed:
            where = f"{path}.{k}" if path else str(k)
            raise BlocksError(
                f"{where}: unknown key {str(k)!r}; the keys are {', '.join(allowed)}."
            )


def _plain(v: float) -> float | int:
    return int(v) if float(v).is_integer() else v


@dataclass(frozen=True)
class Box:
    """A place on the canvas: the top left corner and the size, in canvas units (pixels at
    100 %)."""

    x: float
    y: float
    width: float
    height: float

    @classmethod
    def read(cls, path: str, raw: Mapping[Any, Any]) -> Box | None:
        given = [k for k in BOX_KEYS if raw.get(k) is not None]
        if not given:
            return None
        if len(given) != len(BOX_KEYS):
            missing = [k for k in BOX_KEYS if k not in given]
            raise BlocksError(
                f"{path}.{missing[0]}: give all of x, y, width and height, or none of them."
            )
        x, y, w, h = (_number(f"{path}.{k}", raw[k]) for k in BOX_KEYS)
        if w <= 0 or h <= 0:
            raise BlocksError(f"{path}.{'width' if w <= 0 else 'height'}: give a size above 0.")
        return cls(x, y, w, h)

    def to_dict(self) -> dict[str, float | int]:
        return {k: _plain(getattr(self, k)) for k in BOX_KEYS}

    @property
    def centre(self) -> tuple[float, float]:
        return self.x + self.width / 2, self.y + self.height / 2


@dataclass(frozen=True)
class Subsystem:
    """A named frame. `parent` is the subsystem that holds it (None: at the top). `folded`
    (roadmap R59): the frame is drawn as one box, and what it holds is not drawn; its `box` is
    then the place of that box, and the frame grows round what it holds when it unfolds."""

    name: str
    parent: str | None = None
    notes: str | None = None
    box: Box | None = None
    folded: bool = False

    @classmethod
    def read(cls, name: object, raw: object) -> Subsystem:
        path = f"subsystems.{name}"
        n = _name(path, name)
        data = _mapping(path, raw)
        _keys(path, data, SUBSYSTEM_KEYS)
        parent = data.get("parent")
        notes = data.get("notes")
        folded = data.get("folded") or False  # null: not folded, as for the other keys
        if not isinstance(folded, bool):
            raise BlocksError(f"{path}.folded: give true or false, not {_what(folded)}.")
        return cls(
            n,
            None if parent is None else _name(f"{path}.parent", parent),
            None if notes is None else _text(f"{path}.notes", notes),
            Box.read(path, data),
            folded,
        )

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {}
        if self.parent is not None:
            out["parent"] = self.parent
        if self.notes is not None:
            out["notes"] = self.notes
        if self.folded:
            out["folded"] = True
        if self.box is not None:
            out.update(self.box.to_dict())
        return out


@dataclass(frozen=True)
class Block:
    """A device of the system (a flight box, an EGSE, a GSE or a facility item)."""

    name: str
    type: str
    models: tuple[str, ...] = ()
    subsystem: str | None = None
    library: str | None = None
    notes: str | None = None
    box: Box | None = None
    reqs: tuple[str, ...] = ()  # the requirement IDs allocated to the device (roadmap R27)
    fields: FieldValues = ()  # the own fields of the block (roadmap R48)

    @classmethod
    def read(cls, name: object, raw: object) -> Block:
        path = f"blocks.{name}"
        n = _name(path, name)
        data = _mapping(path, raw)
        _keys(path, data, BLOCK_KEYS)
        if data.get("type") is None:
            raise BlocksError(
                f"{path}.type: give the type, such as {', '.join(BLOCK_TYPES)} or a type of "
                f"{TYPES_LABEL}."
            )
        kind = _type_name(f"{path}.type", data["type"])
        models: list[str] = []
        raw_models = data.get("models")
        if raw_models is not None:
            if not isinstance(raw_models, list):
                raise BlocksError(f"{path}.models: give a list, such as [FM, EM].")
            for i, m in enumerate(raw_models):
                model = _type_name(f"{path}.models[{i}]", m, kind=True)
                if model in models:
                    raise BlocksError(f"{path}.models[{i}]: {model} is written twice.")
                models.append(model)
        subsystem, library, notes = (data.get(k) for k in ("subsystem", "library", "notes"))
        return cls(
            n,
            kind,
            tuple(models),
            None if subsystem is None else _name(f"{path}.subsystem", subsystem),
            None if library is None else _name(f"{path}.library", library),
            None if notes is None else _text(f"{path}.notes", notes),
            Box.read(path, data),
            read_reqs(f"{path}.reqs", data.get("reqs")),
            read_fields(f"{path}.fields", data.get("fields")),
        )

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"type": self.type}
        if self.models:
            out["models"] = list(self.models)
        for k in ("subsystem", "library"):
            if getattr(self, k) is not None:
                out[k] = getattr(self, k)
        if self.reqs:
            out["reqs"] = list(self.reqs)
        if self.fields:
            out["fields"] = fields_to_dict(self.fields)
        if self.notes is not None:
            out["notes"] = self.notes
        if self.box is not None:
            out.update(self.box.to_dict())
        return out


@dataclass(frozen=True)
class Interface:
    """One interface between two blocks. `route` holds the bend points of its line."""

    id: str
    from_block: str
    to_block: str
    name: str | None = None
    type: str = "other"
    notes: str | None = None
    route: tuple[tuple[float, float], ...] = ()
    reqs: tuple[str, ...] = ()  # the requirement IDs allocated to the interface (roadmap R27)
    fields: FieldValues = ()  # the own fields of the interface (roadmap R48)
    # the id of the interface that is the other side of a redundant pair (roadmap R72); a pair
    # is read both ways, so one of the two holds the key
    redundant_with: str | None = None

    @classmethod
    def read(cls, index: int, raw: object) -> Interface:
        path = f"interfaces[{index}]"
        if not isinstance(raw, Mapping):
            raise BlocksError(f"{path}: give a mapping of id, from, to, name and type.")
        _keys(path, raw, INTERFACE_KEYS)
        for k in ("id", "from", "to", "type"):
            if raw.get(k) is None:
                more = f", such as {', '.join(INTERFACE_TYPES)}" if k == "type" else ""
                raise BlocksError(f"{path}.{k}: give the {k}{more}.")
        iid = _name(f"{path}.id", raw["id"])
        if not re.fullmatch(ID_PATTERN, iid):
            raise BlocksError(
                f"{path}.id: give an id of letters, digits, '-', '_', '.' and ':', such as IF-1."
            )
        route: list[tuple[float, float]] = []
        raw_route = raw.get("route")
        if raw_route is not None:
            if not isinstance(raw_route, list):
                raise BlocksError(
                    f"{path}.route: give a list of points, such as [[0, 0], [10, 0]]."
                )
            for i, p in enumerate(raw_route):
                if not isinstance(p, list) or len(p) != 2:
                    raise BlocksError(f"{path}.route[{i}]: give a point as [x, y].")
                route.append(
                    (_number(f"{path}.route[{i}]", p[0]), _number(f"{path}.route[{i}]", p[1]))
                )
        name, notes = raw.get("name"), raw.get("notes")
        partner = raw.get("redundant_with")
        if partner is not None:
            partner = _name(f"{path}.redundant_with", partner)
            if not re.fullmatch(ID_PATTERN, partner):
                raise BlocksError(
                    f"{path}.redundant_with: give the id of the other link of the pair, such as "
                    "IF-7."
                )
        return cls(
            iid,
            _name(f"{path}.from", raw["from"]),
            _name(f"{path}.to", raw["to"]),
            None if name is None else _text(f"{path}.name", name),
            _type_name(f"{path}.type", raw["type"]),
            None if notes is None else _text(f"{path}.notes", notes),
            tuple(route),
            read_reqs(f"{path}.reqs", raw.get("reqs")),
            read_fields(f"{path}.fields", raw.get("fields")),
            partner,
        )

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"id": self.id, "from": self.from_block, "to": self.to_block}
        if self.name is not None:
            out["name"] = self.name
        out["type"] = self.type
        if self.redundant_with is not None:
            out["redundant_with"] = self.redundant_with
        if self.reqs:
            out["reqs"] = list(self.reqs)
        if self.fields:
            out["fields"] = fields_to_dict(self.fields)
        if self.notes is not None:
            out["notes"] = self.notes
        if self.route:
            out["route"] = [[_plain(x), _plain(y)] for x, y in self.route]
        return out

    @property
    def ends(self) -> tuple[str, str]:
        return self.from_block, self.to_block

    def joins(self, a: str, b: str) -> bool:
        """True when the interface joins the blocks `a` and `b` (in either direction)."""
        return {self.from_block, self.to_block} == {a, b} and a != b

    def other(self, block: str) -> str:
        """The block at the other end from `block`."""
        return self.to_block if block == self.from_block else self.from_block

    @property
    def label(self) -> str:
        return self.name or self.id

    @property
    def title(self) -> str:
        """The interface as the trace matrix names it: `IF-3 (OBC ↔ Payload, RS422 data)`."""
        name = f", {self.name}" if self.name else ""
        return f"{self.id} ({self.from_block} ↔ {self.to_block}{name})"


@dataclass(frozen=True)
class Problem:
    """A finding of `check`: its severity (`SEVERITIES`), a short code, what it is about (a
    block, subsystem or interface id) and a message."""

    severity: str
    code: str
    target: str
    message: str

    def text(self) -> str:
        return f"{self.severity.upper()} {self.code} {self.target}: {self.message}"

    def to_dict(self) -> dict[str, str]:
        return {
            "severity": self.severity,
            "code": self.code,
            "target": self.target,
            "message": self.message,
        }


@dataclass(frozen=True)
class FieldSum:
    """The sum of a number field with `sum: true` over the blocks of a subsystem (or of the
    whole diagram), or over the links of a block (R60): `total` of the `given` values, and
    `missing` blocks or links whose type has the field but that hold no number in it."""

    name: str
    unit: str
    total: float
    given: int
    missing: int
    # a sum over the links of a block (HF4-11): "from" the links drawn from the block, "to" the
    # links drawn to it; "" for a sum over blocks
    direction: str = ""

    @property
    def label(self) -> str:
        return f"{self.name} [{self.unit}]" if self.unit else self.name

    @property
    def text(self) -> str:
        """`25 W`, `at least 25 W` while a block has no value, `to fill in` with no value."""
        if not self.given:
            return "to fill in"
        value = value_text(self.total, self.unit)
        return f"at least {value}" if self.missing else value

    @property
    def count(self) -> int:
        """The items added up: those with a number and those without."""
        return self.given + self.missing

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "unit": self.unit,
            "total": _plain(round(self.total, 6)),
            "given": self.given,
            "missing": self.missing,
            "text": self.text,
        }


# ---- the diagram --------------------------------------------------------------------------------
@dataclass(frozen=True)
class Diagram:
    """The block diagram of a project. Immutable: each edit returns a new diagram."""

    title: str | None = None
    subsystems: tuple[Subsystem, ...] = ()
    blocks: tuple[Block, ...] = ()
    interfaces: tuple[Interface, ...] = ()
    # the block types, models and interface types of the project (`config/types.json`): what a
    # type means (models or not), its name and its look. Not part of the file; edits keep it.
    types: Types = field(default=SHIPPED, compare=False, repr=False)
    lines: str = STRAIGHT  # `LINE_STYLES`: how the interface lines are drawn (a keyword)
    _index: dict[str, Block | Subsystem] = field(
        default_factory=dict, init=False, repr=False, compare=False
    )

    def __post_init__(self) -> None:
        index: dict[str, Block | Subsystem] = {}
        for s in self.subsystems:
            index.setdefault(s.name, s)
        for b in self.blocks:
            index.setdefault(b.name, b)
        object.__setattr__(self, "_index", index)

    # ---- reading and writing --------------------------------------------------------------------
    @classmethod
    def from_dict(cls, raw: object) -> Diagram:
        """The diagram of the parsed file `raw`. Raises `BlocksError` with the path of a value
        that is not correct; what the values mean together is the work of `check`."""
        if raw is None:
            raise BlocksError(f"format: the file is empty; give at least format: {FORMAT}.")
        if not isinstance(raw, Mapping):
            raise BlocksError(f"format: give a mapping with the keys {', '.join(TOP_KEYS)}.")
        _keys("", raw, TOP_KEYS)
        if raw.get("format") != FORMAT or isinstance(raw.get("format"), bool):
            raise BlocksError(
                f"format: give format: {FORMAT} (this version of Harness Design Studio reads "
                f"block diagrams of format {FORMAT})."
            )
        title = raw.get("title")
        subsystems = tuple(
            Subsystem.read(k, v) for k, v in _mapping("subsystems", raw.get("subsystems")).items()
        )
        blocks = tuple(Block.read(k, v) for k, v in _mapping("blocks", raw.get("blocks")).items())
        raw_ifs = raw.get("interfaces")
        if raw_ifs is not None and not isinstance(raw_ifs, list):
            raise BlocksError(f"interfaces: give a list of interfaces, not {_what(raw_ifs)}.")
        interfaces = tuple(Interface.read(i, v) for i, v in enumerate(raw_ifs or ()))
        lines = raw.get("lines", STRAIGHT)
        if lines not in LINE_STYLES:
            raise BlocksError(f"lines: give {' or '.join(LINE_STYLES)}.")
        return cls(
            None if title is None else _text("title", title),
            subsystems,
            blocks,
            interfaces,
            lines=lines,
        )

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"format": FORMAT}
        if self.title is not None:
            out["title"] = self.title
        if self.lines != STRAIGHT:
            out["lines"] = self.lines
        if self.subsystems:
            out["subsystems"] = {s.name: s.to_dict() for s in self.subsystems}
        if self.blocks:
            out["blocks"] = {b.name: b.to_dict() for b in self.blocks}
        if self.interfaces:
            out["interfaces"] = [i.to_dict() for i in self.interfaces]
        return out

    # ---- looking things up ----------------------------------------------------------------------
    def block(self, name: str) -> Block | None:
        item = self._index.get(name)
        return item if isinstance(item, Block) else None

    def subsystem(self, name: str) -> Subsystem | None:
        item = self._index.get(name)
        return item if isinstance(item, Subsystem) else None

    def interface(self, iid: str) -> Interface | None:
        return next((i for i in self.interfaces if i.id == iid), None)

    def names(self) -> set[str]:
        """The names of every block and subsystem (one name space)."""
        return {s.name for s in self.subsystems} | {b.name for b in self.blocks}

    def interfaces_of(self, block: str) -> tuple[Interface, ...]:
        """The interfaces of the block, in the order of the file."""
        return tuple(i for i in self.interfaces if block in i.ends and i.from_block != i.to_block)

    def between(self, a: str, b: str) -> tuple[Interface, ...]:
        """The interfaces between the blocks `a` and `b` (in either direction)."""
        return tuple(i for i in self.interfaces if i.joins(a, b))

    def partners(self, block: str) -> tuple[str, ...]:
        """The blocks that the block has an interface with, each once, in the order of the file."""
        return tuple(dict.fromkeys(i.other(block) for i in self.interfaces_of(block)))

    def parent_of(self, name: str) -> str | None:
        """The subsystem that holds the block or subsystem `name` (None: at the top, or unknown)."""
        item = self._index.get(name)
        if isinstance(item, Block):
            return item.subsystem
        if isinstance(item, Subsystem):
            return item.parent
        return None

    def in_loop(self, subsystem: str) -> bool:
        """True when the subsystem is inside itself (through its parents)."""
        seen: set[str] = set()
        here = self.parent_of(subsystem)
        while here is not None and self.subsystem(here) is not None and here not in seen:
            if here == subsystem:
                return True
            seen.add(here)
            here = self.parent_of(here)
        return False

    def path(self, name: str) -> tuple[str, ...]:
        """The subsystems that hold `name`, outermost first. An unknown subsystem ends the walk;
        a subsystem in a loop (`check`: subsystem-loop) counts as at the top."""
        if self.subsystem(name) is not None and self.in_loop(name):
            return ()
        out: list[str] = []
        here = self.parent_of(name)
        while here is not None and here not in out and self.subsystem(here) is not None:
            out.append(here)
            if self.in_loop(here):
                break
            here = self.parent_of(here)
        return tuple(reversed(out))

    def fold_of(self, name: str) -> str | None:
        """The outermost folded subsystem that holds the block or subsystem `name` (roadmap
        R59): `name` is not drawn, and the box of that subsystem stands for it. None: `name` is
        drawn (a folded subsystem that no folded subsystem holds is drawn, as its box)."""
        for here in self.path(name):
            sub = self.subsystem(here)
            if sub is not None and sub.folded:
                return here
        return None

    def shown_as(self, name: str) -> str:
        """What the drawing shows for `name`: itself, or the folded subsystem that holds it."""
        return self.fold_of(name) or name

    def children(self, subsystem: str | None) -> tuple[Block | Subsystem, ...]:
        """What the subsystem holds directly (None: the top of the diagram): its subsystems, then
        its blocks, each in the order of the file. A subsystem in a loop, or a block or
        subsystem in an unknown subsystem, is at the top."""

        def holder(name: str) -> str | None:
            p = self.path(name)
            return p[-1] if p else None

        subs = tuple(s for s in self.subsystems if holder(s.name) == subsystem)
        blocks = tuple(b for b in self.blocks if holder(b.name) == subsystem)
        return (*subs, *blocks)

    def has_models(self, block: Block) -> bool:
        """Whether the block has models (a flight unit; a type of `config/types.json` with
        `models: true`; a type that no list has when the block lists models)."""
        return self.types.has_models(block.type, block.models)

    def needed_models(self, interface: Interface) -> tuple[str, ...] | None:
        """The models that need a harness for the interface: those that both blocks have, when
        both blocks have models (flight units), in the order of the models of the project. None:
        any one harness will do (one end serves every model: an EGSE, GSE or facility block)."""
        a, b = self.block(interface.from_block), self.block(interface.to_block)
        if a is None or b is None:
            return ()
        if not self.has_models(a) or not self.has_models(b):
            return None
        return self.types.sort_models(m for m in a.models if m in b.models)

    def next_interface_id(self) -> str:
        """The next free id IF-<n> (one above the highest IF-<n> of the diagram)."""
        top = 0
        for i in self.interfaces:
            m = re.fullmatch(rf"{re.escape(ID_PREFIX)}(\d+)", i.id)
            if m:
                top = max(top, int(m.group(1)))
        return f"{ID_PREFIX}{top + 1}"

    def has_layout(self) -> bool:
        """True when every block and every subsystem has its place on the canvas."""
        items: list[Block | Subsystem] = [*self.subsystems, *self.blocks]
        return bool(items) and all(x.box is not None for x in items)

    # ---- edits (each returns a new diagram) -----------------------------------------------------
    def _free(self, name: str) -> str:
        n = _name("name", name)
        if n in self.names():
            raise BlocksError(f"{n}: the diagram already has a block or subsystem of that name.")
        return n

    def _known_subsystem(self, name: str | None) -> None:
        if name is not None and self.subsystem(name) is None:
            raise BlocksError(f"{name}: the diagram has no subsystem of that name.")

    def add_block(self, block: Block) -> Diagram:
        self._free(block.name)
        self._known_subsystem(block.subsystem)
        return replace(self, blocks=(*self.blocks, block))

    def add_subsystem(self, subsystem: Subsystem) -> Diagram:
        self._free(subsystem.name)
        self._known_subsystem(subsystem.parent)
        return replace(self, subsystems=(*self.subsystems, subsystem))

    def add_interface(
        self, from_block: str, to_block: str, name: str | None = None, type: str = "other"
    ) -> tuple[Diagram, Interface]:
        """The diagram with a new interface (with the next free id), and the interface."""
        for end in (from_block, to_block):
            if self.block(end) is None:
                raise BlocksError(f"{end}: the diagram has no block of that name.")
        if from_block == to_block:
            raise BlocksError(f"{from_block}: an interface joins two different blocks.")
        _type_name("type", type)
        new = Interface(self.next_interface_id(), from_block, to_block, name, type)
        return replace(self, interfaces=(*self.interfaces, new)), new

    # ---- redundant pairs (roadmap R72) -----------------------------------------------------
    def redundant_partners(self, iid: str) -> tuple[str, ...]:
        """The ids of the interfaces that form a redundant pair with the interface `iid`, read
        both ways (the key `redundant_with` on either side), each once, in the order of the
        file. An id that names no interface of the diagram is left out (`blocks check` warns)."""
        me = self.interface(iid)
        if me is None:
            return ()
        known = {i.id for i in self.interfaces}
        out = [
            i.id
            for i in self.interfaces
            if i.id != iid and (i.id == me.redundant_with or i.redundant_with == iid)
        ]
        return tuple(x for x in dict.fromkeys(out) if x in known)

    def redundant_pairs(self) -> tuple[tuple[Interface, Interface], ...]:
        """Each redundant pair once, as (the interface that holds `redundant_with`, its
        partner), in the order of the file."""
        out: list[tuple[Interface, Interface]] = []
        seen: set[frozenset[str]] = set()
        for i in self.interfaces:
            other = None if i.redundant_with is None else self.interface(i.redundant_with)
            if other is None or other.id == i.id:
                continue
            key = frozenset((i.id, other.id))
            if key not in seen:
                seen.add(key)
                out.append((i, other))
        return tuple(out)

    def mark_redundant(self, a: str, b: str) -> Diagram:
        """The diagram with the interfaces `a` and `b` marked as a redundant pair: the key
        `redundant_with` goes on the one of the two that has none (`a` first). The other pairs
        of the two stay. Refused when both already name another partner."""
        ia, ib = self.interface(a), self.interface(b)
        for iid, i in ((a, ia), (b, ib)):
            if i is None:
                raise BlocksError(f"{iid}: the diagram has no interface of that id.")
        assert ia is not None and ib is not None
        if a == b:
            raise BlocksError(f"{a}: a redundant pair is two different links.")
        if b in self.redundant_partners(a):
            return self
        holder = ia if ia.redundant_with is None else ib if ib.redundant_with is None else None
        if holder is None:
            raise BlocksError(
                f"{a} is already redundant with {ia.redundant_with} and {b} with "
                f"{ib.redundant_with}: take one of these pairs apart first."
            )
        return self.update_interface(replace(holder, redundant_with=b if holder is ia else a))

    def unmark_redundant(self, a: str, b: str | None = None) -> Diagram:
        """The diagram without the redundant pair of `a` and `b` (None: without every pair of
        `a`)."""
        if self.interface(a) is None:
            raise BlocksError(f"{a}: the diagram has no interface of that id.")

        def keep(i: Interface) -> Interface:
            if i.id == a and i.redundant_with is not None and b in (None, i.redundant_with):
                return replace(i, redundant_with=None)
            if i.redundant_with == a and b in (None, i.id):
                return replace(i, redundant_with=None)
            return i

        return replace(self, interfaces=tuple(keep(i) for i in self.interfaces))

    def _without_pairs_to(self, gone: Collection[str]) -> Diagram:
        """The diagram whose interfaces no longer name the removed interfaces `gone` as their
        redundant partner."""
        lost = set(gone)
        if not lost:
            return self
        return replace(
            self,
            interfaces=tuple(
                replace(i, redundant_with=None) if i.redundant_with in lost else i
                for i in self.interfaces
            ),
        )

    def update_block(self, block: Block) -> Diagram:
        """The diagram with the block of the same name replaced by `block` (rename: `rename`)."""
        if self.block(block.name) is None:
            raise BlocksError(f"{block.name}: the diagram has no block of that name.")
        self._known_subsystem(block.subsystem)
        return replace(
            self, blocks=tuple(block if b.name == block.name else b for b in self.blocks)
        )

    def update_subsystem(self, subsystem: Subsystem) -> Diagram:
        if self.subsystem(subsystem.name) is None:
            raise BlocksError(f"{subsystem.name}: the diagram has no subsystem of that name.")
        self._known_subsystem(subsystem.parent)
        if subsystem.parent is not None and (
            subsystem.parent == subsystem.name or subsystem.name in self.path(subsystem.parent)
        ):
            raise BlocksError(f"{subsystem.name}: a subsystem cannot be inside itself.")
        subs = tuple(subsystem if s.name == subsystem.name else s for s in self.subsystems)
        return replace(self, subsystems=subs)

    def update_interface(self, interface: Interface) -> Diagram:
        """The diagram with the interface of the same id replaced by `interface`."""
        if self.interface(interface.id) is None:
            raise BlocksError(f"{interface.id}: the diagram has no interface of that id.")
        ifs = tuple(interface if i.id == interface.id else i for i in self.interfaces)
        return replace(self, interfaces=ifs)

    def rename(self, old: str, new: str) -> Diagram:
        """Rename a block or a subsystem; its interfaces and what it holds follow."""
        if old not in self.names():
            raise BlocksError(f"{old}: the diagram has no block or subsystem of that name.")
        if new == old:
            return self
        self._free(new)

        def sub(name: str | None) -> str | None:
            return new if name == old else name

        return replace(
            self,
            subsystems=tuple(
                replace(s, name=new if s.name == old else s.name, parent=sub(s.parent))
                for s in self.subsystems
            ),
            blocks=tuple(
                replace(b, name=new if b.name == old else b.name, subsystem=sub(b.subsystem))
                for b in self.blocks
            ),
            interfaces=tuple(
                replace(i, from_block=sub(i.from_block) or old, to_block=sub(i.to_block) or old)
                for i in self.interfaces
            ),
        )

    def remove(self, name: str) -> Diagram:
        """Remove a block (with its interfaces), a subsystem (what it held moves to its parent)
        or an interface (by its id)."""
        if self.interface(name) is not None and name not in self.names():
            return replace(
                self, interfaces=tuple(i for i in self.interfaces if i.id != name)
            )._without_pairs_to([name])
        if self.block(name) is not None:
            cut = [i.id for i in self.interfaces if name in i.ends]
            return replace(
                self,
                blocks=tuple(b for b in self.blocks if b.name != name),
                interfaces=tuple(i for i in self.interfaces if name not in i.ends),
            )._without_pairs_to(cut)
        gone = self.subsystem(name)
        if gone is None:
            raise BlocksError(
                f"{name}: the diagram has no block, subsystem or interface of that name."
            )
        return replace(
            self,
            subsystems=tuple(
                replace(s, parent=gone.parent if s.parent == name else s.parent)
                for s in self.subsystems
                if s.name != name
            ),
            blocks=tuple(
                replace(b, subsystem=gone.parent if b.subsystem == name else b.subsystem)
                for b in self.blocks
            ),
        )

    # ---- edits of the canvas (the Workbench editor) ---------------------------------------------
    def inside(self, subsystem: str) -> tuple[str, ...]:
        """The names of every block and subsystem that the subsystem holds, at any depth (a
        subsystem in a loop holds nothing)."""
        return tuple(
            x.name for x in self.items() if x.name != subsystem and subsystem in self.path(x.name)
        )

    def items(self) -> tuple[Block | Subsystem, ...]:
        """The subsystems, then the blocks, in the order of the file."""
        return (*self.subsystems, *self.blocks)

    def with_boxes(self, boxes: Mapping[str, Box]) -> Diagram:
        """The diagram with the places `boxes` (by name) for its blocks and subsystems; the
        others keep theirs."""
        return replace(
            self,
            subsystems=tuple(replace(s, box=boxes.get(s.name, s.box)) for s in self.subsystems),
            blocks=tuple(replace(b, box=boxes.get(b.name, b.box)) for b in self.blocks),
        )

    def move(self, names: Collection[str], dx: float, dy: float) -> Diagram:
        """The diagram with the blocks and subsystems `names` moved by (dx, dy), each subsystem
        with all it holds, and the bend points of each line whose two blocks both move. An item
        without a place does not move."""
        moving = set(names) & self.names()
        for n in list(moving):
            if self.subsystem(n) is not None:
                moving.update(self.inside(n))

        def shift(box: Box | None) -> Box | None:
            return None if box is None else Box(box.x + dx, box.y + dy, box.width, box.height)

        return replace(
            self,
            subsystems=tuple(
                replace(s, box=shift(s.box)) if s.name in moving else s for s in self.subsystems
            ),
            blocks=tuple(
                replace(b, box=shift(b.box)) if b.name in moving else b for b in self.blocks
            ),
            interfaces=tuple(
                replace(i, route=tuple((x + dx, y + dy) for x, y in i.route))
                if i.route and i.from_block in moving and i.to_block in moving
                else i
                for i in self.interfaces
            ),
        )

    def set_parent(self, name: str, parent: str | None) -> Diagram:
        """Put the block or subsystem `name` into the subsystem `parent` (None: at the top)."""
        block = self.block(name)
        if block is not None:
            return self.update_block(replace(block, subsystem=parent))
        sub = self.subsystem(name)
        if sub is None:
            raise BlocksError(f"{name}: the diagram has no block or subsystem of that name.")
        return self.update_subsystem(replace(sub, parent=parent))

    def free_name(self, base: str) -> str:
        """`base`, or `base 2`, `base 3`, ... : the first that no block or subsystem has."""
        names = self.names()
        if base not in names:
            return base
        n = 2
        while f"{base} {n}" in names:
            n += 1
        return f"{base} {n}"

    def part(self, names: Collection[str]) -> Diagram:
        """The part of the diagram that copy takes: the blocks and subsystems `names` with all
        that the subsystems hold, and the interfaces between two blocks of the part. A parent
        that is not in the part is left out."""
        keep = set(names) & self.names()
        for n in list(keep):
            if self.subsystem(n) is not None:
                keep.update(self.inside(n))
        return Diagram(
            None,
            tuple(
                replace(s, parent=s.parent if s.parent in keep else None)
                for s in self.subsystems
                if s.name in keep
            ),
            tuple(
                replace(b, subsystem=b.subsystem if b.subsystem in keep else None)
                for b in self.blocks
                if b.name in keep
            ),
            tuple(i for i in self.interfaces if i.from_block in keep and i.to_block in keep),
            self.types,
            lines=self.lines,
        )

    def paste(
        self, part: Diagram, dx: float = 0.0, dy: float = 0.0, into: str | None = None
    ) -> tuple[Diagram, list[str]]:
        """The diagram with a copy of `part` (`Diagram.part`) moved by (dx, dy): each block and
        subsystem gets a free name (`free_name`), each interface a new id; what has no parent in
        the part goes into `into`. Returns the new diagram and the new names."""
        self._known_subsystem(into)
        taken = set(self.names())
        new: dict[str, str] = {}
        for x in part.items():
            name = x.name
            if name in taken:
                n = 2
                while f"{x.name} {n}" in taken:
                    n += 1
                name = f"{x.name} {n}"
            taken.add(name)
            new[x.name] = name

        def box(b: Box | None) -> Box | None:
            return None if b is None else Box(b.x + dx, b.y + dy, b.width, b.height)

        out = replace(
            self,
            subsystems=(
                *self.subsystems,
                *(
                    replace(
                        s,
                        name=new[s.name],
                        parent=new[s.parent] if s.parent in new else into,
                        box=box(s.box),
                    )
                    for s in part.subsystems
                ),
            ),
            blocks=(
                *self.blocks,
                *(
                    replace(
                        b,
                        name=new[b.name],
                        subsystem=new[b.subsystem] if b.subsystem in new else into,
                        box=box(b.box),
                    )
                    for b in part.blocks
                ),
            ),
        )
        new_ids: dict[str, str] = {}
        first = len(out.interfaces)
        for i in part.interfaces:
            if i.from_block not in new or i.to_block not in new:
                continue
            iid = out.next_interface_id()
            new_ids[i.id] = iid
            out = replace(
                out,
                interfaces=(
                    *out.interfaces,
                    replace(
                        i,
                        id=iid,
                        from_block=new[i.from_block],
                        to_block=new[i.to_block],
                        route=tuple((x + dx, y + dy) for x, y in i.route),
                    ),
                ),
            )
        # a copied pair stays a pair of the copies; a copy is not paired with an original
        pasted = tuple(
            replace(i, redundant_with=new_ids.get(i.redundant_with or ""))
            for i in out.interfaces[first:]
        )
        out = replace(out, interfaces=(*out.interfaces[:first], *pasted))
        return out, list(new.values())

    # ---- the check ------------------------------------------------------------------------------
    def check(
        self,
        library: Collection[str] | None = None,
        requirements: Collection[str] | None = None,
    ) -> list[Problem]:
        """What the values of the diagram mean together, errors first. `library`: the device names
        of the connector library, to check the `library` of each block (None: not checked).
        `requirements`: the known requirement IDs of `config/requirements.csv`, to check the
        `reqs` of each block and interface (None: not checked)."""
        out = [
            *_subsystem_problems(self),
            *_block_problems(self),
            *_interface_problems(self),
            *_library_problems(self, library),
            *_open_points(self),
            *_unknown_names(self),
            *_picture_problems(self),
            *_requirement_problems(self, requirements),
            *_field_problems(self),
        ]
        out.sort(key=lambda p: SEVERITIES.index(p.severity))
        return out

    def items_with_reqs(self) -> list[tuple[str, str, tuple[str, ...]]]:
        """Each block and interface that names requirement IDs, as (kind, target, IDs): the
        blocks, then the interfaces, each in the order of the file. Kind is `block` or
        `interface`; the target is the block name or the interface id."""
        out: list[tuple[str, str, tuple[str, ...]]] = [
            ("block", b.name, b.reqs) for b in self.blocks if b.reqs
        ]
        out += [("interface", i.id, i.reqs) for i in self.interfaces if i.reqs]
        return out

    # ---- the own fields (R48) -------------------------------------------------------------------
    def fields_of(self, item: Block | Interface) -> tuple[FieldDef, ...]:
        """The fields that the type of `item` gives it (`config/types.json`)."""
        if isinstance(item, Block):
            return self.types.block_fields(item.type)
        return self.types.interface_fields(item.type)

    def field_columns(self, kind: str) -> tuple[FieldDef, ...]:
        """The field columns of the blocks (`kind` `block`) or the interfaces (`interface`): the
        fields of each type that an item uses, in the order of the types, then each value that
        no type of its item lists (as a text field), each name and unit once."""
        items: tuple[Block | Interface, ...] = self.blocks if kind == "block" else self.interfaces
        out: list[FieldDef] = []
        seen: set[tuple[str, str]] = set()
        used = list(dict.fromkeys(x.type for x in items))
        listed = self.types.block_types if kind == "block" else self.types.interface_types
        order = [t.key for t in listed if t.key in used]
        for key in order:
            sample = next(x for x in items if x.type == key)
            for f in self.fields_of(sample):
                if (f.name, f.unit) not in seen:
                    seen.add((f.name, f.unit))
                    out.append(f)
        names = {f.name for f in out}
        for x in items:
            for name, _v in x.fields:
                if name not in names:
                    names.add(name)
                    out.append(FieldDef(name))
        return tuple(out)

    def column_value(self, item: Block | Interface, column: FieldDef) -> FieldValue | None:
        """The value of `item` for the column `column` (None when its type gives the field
        another unit, or it has no value)."""
        own = next((f for f in self.fields_of(item) if f.name == column.name), None)
        if own is not None and own.unit != column.unit:
            return None
        return field_value(item.fields, column.name)

    def field_sums(self, subsystem: str | None = None) -> tuple[FieldSum, ...]:
        """The sums of the number fields with `sum: true` over the blocks of `subsystem` at any
        depth (None: every block of the diagram), one per field name and unit, in the order of
        the block types. A block whose type has the field and that holds no number in it is
        `missing`."""
        if subsystem is None:
            blocks = self.blocks
        else:
            inside = set(self.inside(subsystem))
            blocks = tuple(b for b in self.blocks if b.name in inside)
        return self._add_up(blocks, self.types.block_types)

    def link_sums(self, block: str) -> tuple[FieldSum, ...]:
        """The sums of the number fields with `sum: true` of the interface types over the links of
        `block` (roadmap R60), split by the direction the file draws them in (HF4-11): first the
        links drawn from `block` (`direction` "from"), then the links drawn to it ("to"), each
        only when the block has such a link with the field. So the power a block delivers is
        not added to the power it receives; no physics is guessed, only the file's own `from`
        and `to` are read. One pair per field name and unit, in the order of the interface
        types. A link whose type has the field and that holds no number in it is `missing`;
        `given + missing` is the number of links added up. No limit is checked."""
        links = self.interfaces_of(block)
        listed = self.types.interface_types
        drawn = {
            "from": self._add_up([i for i in links if i.from_block == block], listed),
            "to": self._add_up([i for i in links if i.from_block != block], listed),
        }
        out: list[FieldSum] = []
        for s in self._add_up(links, listed):
            for direction, sums in drawn.items():
                got = next((x for x in sums if (x.name, x.unit) == (s.name, s.unit)), None)
                if got is not None:
                    out.append(replace(got, direction=direction))
        return tuple(out)

    def _add_up(
        self, items: Iterable[Block | Interface], listed: Iterable[BlockType | InterfaceType]
    ) -> tuple[FieldSum, ...]:
        """The sums of the fields with `sum: true` of `items`, in the order of the types
        `listed` (a type that no list has last)."""
        sums: dict[tuple[str, str], list[float]] = {}
        order = {t.key: n for n, t in enumerate(listed)}
        for x in sorted(items, key=lambda x: order.get(x.type, len(order))):
            for f in self.fields_of(x):
                if not f.sum:
                    continue
                acc = sums.setdefault((f.name, f.unit), [0.0, 0, 0])
                v = field_value(x.fields, f.name)
                if is_number(v):
                    acc[0] += float(v)  # type: ignore[arg-type]
                    acc[1] += 1
                else:
                    acc[2] += 1
        return tuple(
            FieldSum(name, unit, total, int(given), int(missing))
            for (name, unit), (total, given, missing) in sums.items()
        )

    def library_links(self) -> list[str]:
        """The `library` names of the blocks, each once, in the order of the file."""
        return list(dict.fromkeys(b.library for b in self.blocks if b.library is not None))

    def walk(self) -> Iterator[tuple[int, Block | Subsystem]]:
        """Each subsystem and block with its depth, as an outline (subsystems before blocks)."""

        def down(parent: str | None, depth: int) -> Iterator[tuple[int, Block | Subsystem]]:
            for item in self.children(parent):
                yield depth, item
                if isinstance(item, Subsystem):
                    yield from down(item.name, depth + 1)

        yield from down(None, 0)


# ---- the parts of the check ---------------------------------------------------------------------
def _subsystem_problems(d: Diagram) -> Iterator[Problem]:
    subs = {s.name for s in d.subsystems}
    for b in d.blocks:
        if b.name in subs:
            yield Problem(
                "error",
                "name-twice",
                b.name,
                "a block and a subsystem have this name; give each its own name.",
            )
    for s in d.subsystems:
        if s.parent is not None and s.parent not in subs:
            yield Problem(
                "error",
                "unknown-subsystem",
                s.name,
                "its parent is not a subsystem of the diagram.",
            )
        seen = [s.name]
        here = s.parent
        while here is not None and here in subs and here not in seen:
            seen.append(here)
            here = d.parent_of(here)
        if here == s.name:
            loop = " > ".join([*seen, s.name])
            yield Problem(
                "error", "subsystem-loop", s.name, f"the subsystem is inside itself ({loop})."
            )


def _block_problems(d: Diagram) -> Iterator[Problem]:
    subs = {s.name for s in d.subsystems}
    for b in d.blocks:
        if b.subsystem is not None and b.subsystem not in subs:
            yield Problem(
                "error",
                "unknown-subsystem",
                b.name,
                "its subsystem is not a subsystem of the diagram.",
            )
        if b.models and d.types.is_block_type(b.type) and not d.has_models(b):
            yield Problem(
                "error",
                "models-not-flight",
                b.name,
                f"a {d.types.block_type(b.type).name} block serves every model; leave its models "
                "out.",
            )


def _interface_problems(d: Diagram) -> Iterator[Problem]:
    subs = {s.name for s in d.subsystems}
    ids: set[str] = set()
    for i in d.interfaces:
        if i.id in ids:
            yield Problem(
                "error", "id-twice", i.id, "two interfaces have this id; give each its own id."
            )
        ids.add(i.id)
        for end, key in ((i.from_block, "from"), (i.to_block, "to")):
            if d.block(end) is None:
                why = (
                    "it names a subsystem; an interface joins two blocks, so link one of its blocks"
                    if end in subs
                    else "it names no block of the diagram"
                )
                yield Problem("error", "unknown-block", i.id, f"{key}: {why}.")
        if i.from_block == i.to_block:
            yield Problem("error", "self-link", i.id, "from and to are the same block.")
        if i.redundant_with is not None:
            if i.redundant_with == i.id:
                yield Problem(
                    "warning",
                    "redundant-unknown",
                    i.id,
                    "redundant_with names the link itself; name the other link of the pair.",
                )
            elif d.interface(i.redundant_with) is None:
                yield Problem(
                    "warning",
                    "redundant-unknown",
                    i.id,
                    f"redundant_with names {i.redundant_with}, which is no interface of the "
                    "diagram.",
                )


def _library_problems(d: Diagram, library: Collection[str] | None) -> Iterator[Problem]:
    if library is None:
        return
    known = set(library)
    for b in d.blocks:
        if b.library is not None and b.library not in known:
            yield Problem(
                "error",
                "unknown-device",
                b.name,
                "its library names no device of the connector library.",
            )


def _open_points(d: Diagram) -> Iterator[Problem]:
    """The warnings: what the systems engineer has still to fill in."""
    for b in d.blocks:
        if not b.models and d.has_models(b):
            yield Problem(
                "warning",
                "no-models",
                b.name,
                f"give the models of the device ({', '.join(d.types.offered_models())}); until "
                "then, no harness need per model is known.",
            )
        if not d.interfaces_of(b.name):
            yield Problem("warning", "no-interface", b.name, "the block has no interface.")
    for i in d.interfaces:
        if i.name is None or not i.name.strip():
            yield Problem("warning", "no-name", i.id, "the interface has no name.")
        joined = i.from_block != i.to_block and d.block(i.from_block) and d.block(i.to_block)
        if joined and d.needed_models(i) == ():
            yield Problem("warning", "no-common-model", i.id, no_common_model_text(d, i) + ".")


def _unknown_names(d: Diagram) -> Iterator[Problem]:
    """The warnings about a block type, model or interface type that no list of the project has
    (shipped or `config/types.json`): a new name works, and a typing mistake shows."""
    t = d.types
    for b in d.blocks:
        if not t.is_block_type(b.type):
            yield Problem(
                "warning",
                "unknown-type",
                b.name,
                f"the block type {b.type} is not a block type of the project; add it to "
                f"{TYPES_LABEL} to give it a name, a colour and whether its blocks have models "
                "(until then its blocks have models when they list some).",
            )
        unknown = [m for m in b.models if t.model(m) is None]
        if unknown:
            word = "model" if len(unknown) == 1 else "models"
            yield Problem(
                "warning",
                "unknown-model",
                b.name,
                f"the {word} {_and(unknown)} {'is' if len(unknown) == 1 else 'are'} not a model "
                f"of the project; add {'it' if len(unknown) == 1 else 'them'} to {TYPES_LABEL} "
                "(models), so that a harness can have that kind.",
            )
    for i in d.interfaces:
        if not t.is_interface_type(i.type):
            yield Problem(
                "warning",
                "unknown-interface-type",
                i.id,
                f"the interface type {i.type} is not an interface type of the project; add it to "
                f"{TYPES_LABEL} to give it a name and the look of its line.",
            )


def _picture_problems(d: Diagram) -> Iterator[Problem]:
    """The warning picture-unusable (roadmap R36): the picture of a block type that the diagram
    uses cannot be used (a team SVG file that is missing or refused); its blocks are drawn
    without a picture. One warning per type, on its first block."""
    t = d.types
    config_dir = t.source.parent if t.source is not None else None
    seen: set[str] = set()
    for b in d.blocks:
        look = t.block_type(b.type)
        if b.type in seen or not look.icon:
            continue
        seen.add(b.type)
        try:
            load_picture(look.icon, config_dir)
        except PictureError as exc:
            yield Problem(
                "warning",
                "picture-unusable",
                b.name,
                f"the picture {look.icon} of the block type {look.name} cannot be used: {exc}; "
                "its blocks are drawn without a picture until the file is fixed (see "
                f"{TYPES_LABEL}, icon).",
            )


def _requirement_problems(d: Diagram, known: Collection[str] | None) -> Iterator[Problem]:
    """The warning req-unknown: a block or interface names a requirement ID that the known list
    of the project does not have (the text of the harness rule of the same name)."""
    if known is None:
        return
    ids = set(known)
    for kind, target, reqs in d.items_with_reqs():
        unknown = [r for r in reqs if r not in ids]
        if not unknown:
            continue
        word = "ID" if len(unknown) == 1 else "IDs"
        yield Problem(
            "warning",
            "req-unknown",
            target,
            f"the {kind} names the requirement {word} {_and(unknown)}, not in {REQS_LABEL}.",
        )


def _field_problems(d: Diagram) -> Iterator[Problem]:
    """The warnings about the own fields (R48): a value of a field that the type of its block or
    interface does not list (a typing mistake, or a field that was taken out of the type), and a
    text in a number field. Nothing is judged about a value itself (rule 5)."""
    items: list[tuple[str, Block | Interface]] = [
        *(("block", b) for b in d.blocks),
        *(("interface", i) for i in d.interfaces),
    ]
    for kind, x in items:
        if not x.fields:
            continue
        target = x.name if isinstance(x, Block) else x.id
        defs = {f.name: f for f in d.fields_of(x)}
        unknown = [k for k, _v in x.fields if k not in defs]
        if unknown:
            word = "field" if len(unknown) == 1 else "fields"
            yield Problem(
                "warning",
                "unknown-field",
                target,
                f"the {kind} has a value of the {word} {_and(unknown)}, which its type "
                f"{x.type} does not list; add the {word} to the type ({TYPES_LABEL}, fields) or "
                "take the value out.",
            )
        texts = [k for k, v in x.fields if k in defs and defs[k].number and not is_number(v)]
        if texts:
            word = "field" if len(texts) == 1 else "fields"
            yield Problem(
                "warning",
                "field-not-number",
                target,
                f"the number {word} {_and(texts)} of the {kind} "
                f"{'holds' if len(texts) == 1 else 'hold'} a text; give a number (a sum leaves "
                "it out).",
            )


def _and(items: list[str]) -> str:
    """`A`, `A and B`, `A, B and C`."""
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} and {items[-1]}"


# ---- the file -----------------------------------------------------------------------------------
def blocks_path(folder: str | Path) -> Path:
    """The block diagram file of the project folder `folder`."""
    return Path(folder) / FILE_NAME


def project_types(config_dir: str | Path | None) -> Types:
    """The types of the config folder (`config/types.json`, `hds.vocabulary`); a file that
    cannot be read is a `BlocksError` that names it."""
    try:
        return load_types(config_dir)
    except TypesError as exc:
        raise BlocksError(f"config/{exc}") from None


def load_blocks(path: str | Path, types: Types | None = None) -> Diagram:
    """The block diagram in the file `path`. Every error names the file, the line and the column
    and never quotes a value of the file. `types`: the block types, models and interface types
    of the project (None: those of the folder `config` next to the file, `project_types`).
    Raises `BlocksError` (and `OSError`)."""
    path = Path(path)
    if types is None:
        types = project_types(path.parent / "config")
    return replace(blocks_from_text(path, read_utf8(path, BlocksError)), types=types)


def blocks_from_text(path: Path, text: str) -> Diagram:
    """The block diagram of the file `path` whose text is `text`, with the shipped types (as
    `load_blocks` reads it, before it gives it the types of the project)."""
    try:
        data = load_yaml(text)
    except yaml.YAMLError as exc:
        raise BlocksError(yaml_error(path, exc, text)) from exc
    try:
        return Diagram.from_dict(data)
    except BlocksError as exc:
        unknown = ": unknown " in str(exc)
        raise BlocksError(located(path.name, text, str(exc), key=unknown)) from exc


def find_blocks(folder: str | Path, types: Types | None = None) -> Diagram | None:
    """The block diagram of the project folder, or None when the folder has none."""
    path = blocks_path(folder)
    return load_blocks(path, types) if path.is_file() else None


class _Flow(list):  # type: ignore[type-arg]
    """A list written in flow style: `[FM, EM]`, `[10, 20]`."""


class _FlowMap(dict):  # type: ignore[type-arg]
    """A mapping written in flow style: one block, subsystem or interface on one line."""


class _Dumper(yaml.SafeDumper):
    pass


_Dumper.add_representer(
    _Flow, lambda d, v: d.represent_sequence("tag:yaml.org,2002:seq", v, flow_style=True)
)
_Dumper.add_representer(
    _FlowMap, lambda d, v: d.represent_mapping("tag:yaml.org,2002:map", v, flow_style=True)
)


def _flow(data: Any) -> Any:
    """A value of the file with each list of plain values (the models, a point of a route) in
    flow style, and each list inside it too."""
    if isinstance(data, list):
        return _Flow(_flow(v) for v in data)
    return data


def _entries(data: dict[str, Any]) -> dict[str, Any]:
    """The file data with each block, subsystem and interface in flow style (one line each)."""
    out = dict(data)
    for key in ("subsystems", "blocks"):
        if key in out:
            out[key] = {
                k: _FlowMap({f: _flow(v) for f, v in e.items()}) for k, e in out[key].items()
            }
    if "interfaces" in out:
        out["interfaces"] = [
            _FlowMap({f: _flow(v) for f, v in e.items()}) for e in out["interfaces"]
        ]
    return out


def dump_blocks(diagram: Diagram) -> str:
    """The text of the block diagram file: the same diagram always gives the same text."""
    text: str = yaml.dump(
        _entries(diagram.to_dict()),
        Dumper=_Dumper,
        sort_keys=False,
        allow_unicode=True,
        width=1000,
        default_flow_style=False,
    )
    return text


def save_blocks(path: str | Path, diagram: Diagram) -> bool:
    """Write the diagram to `path` (the old file stays in `<file>.bak`). Returns True when the
    file was written (False: it already held this diagram)."""
    return atomic_write(Path(path), dump_blocks(diagram))
