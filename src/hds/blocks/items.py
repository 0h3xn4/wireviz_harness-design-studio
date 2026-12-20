# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The items of the block diagram, each read from and written to its part of the file: `Box`
(a place on the canvas), `Subsystem`, `Block` and `Interface`; and what the check and the sums
give: `Problem` and `FieldSum`."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from hds.blocks.base import (
    BLOCK_KEYS,
    BLOCK_TYPES,
    BOX_KEYS,
    ID_PATTERN,
    INTERFACE_KEYS,
    INTERFACE_TYPES,
    SUBSYSTEM_KEYS,
    BlocksError,
    FieldValues,
    _keys,
    _mapping,
    _name,
    _number,
    _plain,
    _text,
    _type_name,
    _what,
    fields_to_dict,
    read_fields,
    read_reqs,
    value_text,
)
from hds.vocabulary import TYPES_LABEL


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
