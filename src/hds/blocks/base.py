# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The words of the block diagram file (`FILE_NAME`, the keys, the line styles, the shipped
types), its error (`BlocksError`) and the reading of single values: names, requirement IDs
(`read_reqs`) and own fields (`read_fields`, `field_value`, `number_text`).

The base of `hds.blocks` (roadmap R132): it imports no other module of the package."""

from __future__ import annotations

import math
import re
from collections.abc import Mapping
from typing import Any

from hds.meta import INTERFACE_ID, QUOTE_HINT, REQ_ID_PATTERN
from hds.newer_files import newer, newer_if_nested
from hds.vocabulary import (
    SHIPPED_BLOCK_TYPES,
    SHIPPED_INTERFACE_TYPES,
    SHIPPED_MODELS,
    TypesError,
    check_name,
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
    if isinstance(v, (bool, int, float)):  # a word or a number that YAML did not read as text
        raise BlocksError(f"{path}: give a name as a text, not {_what(v)} ({QUOTE_HINT}).")
    if not isinstance(v, str):
        raise BlocksError(newer_if_nested(f"{path}: give a name as a text, not {_what(v)}.", v))
    if not v.strip() or v != v.strip():
        raise BlocksError(f"{path}: give a name that is not empty and has no spaces at the ends.")
    return v


def block_name(path: str, v: object) -> str:
    """`v` as the name of a block or subsystem (not empty, no spaces at its ends), else
    `BlocksError` that names `path`."""
    return _name(path, v)


def _text(path: str, v: object) -> str:
    if isinstance(v, bool):
        raise BlocksError(f"{path}: give a text, not true or false ({QUOTE_HINT}).")
    if not isinstance(v, (str, int, float)):
        raise BlocksError(newer_if_nested(f"{path}: give a text, not {_what(v)}.", v))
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
                newer(f"{where}: unknown key {str(k)!r}; the keys are {', '.join(allowed)}.")
            )


def _plain(v: float) -> float | int:
    return int(v) if float(v).is_integer() else v
