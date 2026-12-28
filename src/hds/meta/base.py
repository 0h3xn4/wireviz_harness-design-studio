# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The words of the sidecar `<harness>.meta.yaml` (directions, plan sides, units, terminations,
kinds), its error (`MetaError`), the readers of a single value, each strict and with the path
of the value in its message (numbers, texts, choices, rows, dates, hashes, library sections,
IDs, requirement IDs, own fields, lead lengths), and the JSON schema of each value kind
(`field_schema`).

The base of `hds.meta` (roadmap R160): it imports no other module of the package."""

from __future__ import annotations

import datetime
import math
import re
from collections.abc import Mapping
from typing import Any

from hds.newer_files import newer_if_nested
from hds.pin_rows import RowLayout, RowsError, parse_rows
from hds.pin_words import DIRECTIONS as PIN_DIRECTIONS
from hds.vocabulary import (
    KIND_PATTERN,
    NAME_PATTERN,
    SHIPPED_KINDS,
    SHIPPED_TERMINATIONS,
    TypesError,
    check_name,
)


class MetaError(ValueError):
    """A sidecar file breaks the schema. The message names the path of the bad value."""


DIRECTIONS = PIN_DIRECTIONS  # the directions of a pin (`hds.pin_words` reads a team's words)
LENGTH_TO = ("rear", "face")
# the end of the harness that a connector is on in the 5.3 harness sheet and the connection
# overview, when the person decides it (`hds.harness_sides`)
PLAN_SIDES = ("near", "far")
# the units of the pigtail lead length of a connector (roadmap R111), as typed: a number and one
# of these, `150 mm` or `18 in`; a bare number is refused (mm or inch cannot be told)
LEAD_UNITS = ("mm", "cm", "m", "in")
# The shipped pin terminations: defaults, not a closed list. A project adds its own in
# `config/types.json` (`terminations`); the sidecar takes any name, and the rule
# termination-unknown warns about one that the project does not know.
TERMINATIONS = tuple(t.key for t in SHIPPED_TERMINATIONS)
# The shipped kinds of harness (sidecar `harness.kind`): defaults, not a closed list. A project
# adds its own in `config/types.json` (`hds.vocabulary`: each model is a kind, and
# `harness_kinds`); each kind can have its own config files (`config/kinds/<KIND>/`). The sidecar
# takes any kind name; reading the config of the harness refuses a kind that the project does
# not know (`hds.config.load_config`), so a typing mistake still shows.
KINDS = tuple(k.key for k in SHIPPED_KINDS)
KIND_NAMES = {k.key: k.name for k in SHIPPED_KINDS}


def _kind(v: object) -> str:
    """What kind of value `v` is, in words (an error message never quotes the value)."""
    if v is None:
        return "nothing"
    if isinstance(v, bool):
        return "true or false"
    if isinstance(v, (int, float)):
        return "a number"
    if isinstance(v, str):
        return "a text"
    if isinstance(v, list):
        return "a list"
    if isinstance(v, Mapping):
        return "a mapping"
    return "a value of another kind"


def _num(path: str, v: object) -> float:
    """A finite number (not .nan or .inf)."""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise MetaError(f"{path}: give a number, not {_kind(v)}.")
    if not math.isfinite(v):
        raise MetaError(f"{path}: give a finite number, not .nan or .inf.")
    return float(v)


def _size(path: str, v: object) -> float:
    """A finite number of 0 or more: a depth or a strip length, in mm."""
    n = _num(path, v)
    if n < 0:
        raise MetaError(f"{path}: give a number of 0 or more (a length in mm).")
    return n


#: what a message about true or false where a text is meant adds (R167)
QUOTE_HINT = (
    "YAML reads the words yes, no, on and off written without quotes as true or false, and 010 "
    "as the number 8: write such a word in quotes, such as 'NO' or '010'"
)


def _text(path: str, v: object) -> str:
    if isinstance(v, bool):
        raise MetaError(f"{path}: give a text, not true or false ({QUOTE_HINT}).")
    if not isinstance(v, (str, int, float)):
        raise MetaError(newer_if_nested(f"{path}: give a text, not {_kind(v)}.", v))
    return str(v)


class _Choice:
    """The check of a value that is one of `choices`."""

    def __init__(self, choices: tuple[str, ...]) -> None:
        self.choices = choices

    def __call__(self, path: str, v: object) -> str:
        if v not in self.choices:
            raise MetaError(f"{path}: give one of {', '.join(self.choices)}.")
        return str(v)


def _choice(choices: tuple[str, ...]) -> Any:
    return _Choice(choices)


def _kind_name(path: str, v: object) -> str:
    """A harness kind: a shipped one (`KINDS`) or one of the project (`config/types.json`)."""
    try:
        return check_name(path, v, kind=True)
    except TypesError as exc:
        raise MetaError(str(exc)) from None


def _termination(path: str, v: object) -> str:
    """A name of `config/types.json` (`hds.vocabulary.NAME_PATTERN`): a pin termination (a
    shipped one, `TERMINATIONS`, or one of the project) or a pigtail colour code (R94)."""
    try:
        return check_name(path, v)
    except TypesError as exc:
        raise MetaError(str(exc)) from None


def _pigtail(path: str, v: object) -> str:
    """A pigtail colour code (R94): a name of `config/types.json` as `_termination` checks it,
    with its own description in the JSON Schema (DOCS-53)."""
    return _termination(path, v)


def _rows(path: str, v: object) -> RowLayout:
    """The row layout of a connector face, in the text form of `hds.pin_rows`."""
    if not isinstance(v, str):
        raise MetaError(
            f'{path}: give the rows as a text in quotes, such as "1:11 / 12:21", not {_kind(v)}.'
        )
    try:
        return parse_rows(v)
    except RowsError as exc:
        raise MetaError(f"{path}: {exc}.") from None


def _date(path: str, v: object) -> str:
    """A day, as YAML reads 2026-12-31 (a date) or as a text in that form; kept as the text."""
    if isinstance(v, datetime.date) and not isinstance(v, datetime.datetime):
        return v.isoformat()
    if isinstance(v, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", v.strip()):
        try:
            return datetime.date.fromisoformat(v.strip()).isoformat()
        except ValueError:
            pass
    raise MetaError(f"{path}: give a day in the form 2026-12-31.")


def _sha256(path: str, v: object) -> str:
    """A SHA-256 hash: 64 hexadecimal characters (kept in lower case)."""
    if isinstance(v, str) and re.fullmatch(r"[0-9a-fA-F]{64}", v.strip()):
        return v.strip().lower()
    raise MetaError(f"{path}: give a SHA-256 hash of 64 hexadecimal characters, in quotes.")


def _short_hash(path: str, v: object) -> str:
    """A short hash: 16 hexadecimal characters (kept in lower case)."""
    if isinstance(v, str) and re.fullmatch(r"[0-9a-fA-F]{16}", v.strip()):
        return v.strip().lower()
    raise MetaError(f"{path}: give a hash of 16 hexadecimal characters, in quotes.")


# A section of the sidecar `library_sections` (`hds.drc.library_rules.section_hash`): part,
# fields, pins, or `pin <name>` (a pin name of no line break and no spaces at its ends).
SECTION_NAME = r"^(part|fields|pins|pin \S([^\n]*\S)?)$"

LibrarySections = tuple[tuple[str, str], ...]


def _sections(path: str, v: object) -> LibrarySections:
    """The hashes of the sections of a library entry as it was at the add (roadmap R147): a
    mapping of section names (`part`, `fields`, `pins`, `pin <name>`) to 8 hexadecimal
    characters, in the order of the file."""
    if not isinstance(v, Mapping):
        raise MetaError(f"{path}: give a mapping of section names to hashes.")
    out: list[tuple[str, str]] = []
    for k, value in v.items():
        name = str(k)
        if not re.fullmatch(SECTION_NAME, name):
            raise MetaError(
                f"{path}.{name}: unknown section {name!r}; the sections are part, fields, pins "
                "and pin <name>."
            )
        if not isinstance(value, str) or not re.fullmatch(r"[0-9a-fA-F]{8}", value.strip()):
            raise MetaError(f"{path}.{name}: give a hash of 8 hexadecimal characters, in quotes.")
        out.append((name, value.strip().lower()))
    return tuple(out)


def _name(path: str, v: object) -> str:
    """A short name: a text that is not empty, with no spaces at the ends."""
    t = _text(path, v)
    if not t.strip() or t != t.strip():
        raise MetaError(f"{path}: give a name that is not empty and has no spaces at the ends.")
    return t


# An interface id of the block diagram (`hds.blocks.ID_PATTERN`: IF-1, IF-2, ...).
INTERFACE_ID = r"^[A-Za-z0-9][A-Za-z0-9_.:-]*$"


def _ids(path: str, v: object) -> tuple[str, ...]:
    """A list of interface ids of the block diagram, each once (`[IF-1, IF-3]`)."""
    if not isinstance(v, list | tuple):
        raise MetaError(f"{path}: give a list of interface ids, such as [IF-1, IF-3].")
    out: list[str] = []
    for n, item in enumerate(v):
        if isinstance(item, bool) or not isinstance(item, str | int):
            raise MetaError(f"{path}[{n}]: give an interface id, not {_kind(item)}.")
        text = str(item)
        if not re.fullmatch(INTERFACE_ID, text):
            raise MetaError(
                f"{path}[{n}]: give an interface id of letters, digits, '-', '_', '.' and ':', "
                "such as IF-1."
            )
        if text in out:
            raise MetaError(f"{path}[{n}]: the interface {text} is in the list twice.")
        out.append(text)
    return tuple(out)


def _interface(path: str, v: object) -> str | tuple[str, ...] | None:
    """The interface name of a connector (sidecar `interface`), or a list of names when the
    connector carries several interfaces (decision D4 of the harness proposer: `[28 V power OBC,
    28 V power TRX]`), each once, none empty. A list of one name reads as that name; an empty
    list is no value."""
    if not isinstance(v, list | tuple):
        return _text(path, v)
    out: list[str] = []
    for i, item in enumerate(v):
        t = _text(f"{path}[{i}]", item).strip()
        if not t:
            raise MetaError(f"{path}[{i}]: give an interface name that is not empty.")
        if t in out:
            raise MetaError(f"{path}[{i}]: the interface name {t} is in the list twice.")
        out.append(t)
    if len(out) < 2:
        return out[0] if out else None
    return tuple(out)


def interface_names(value: str | tuple[str, ...] | None) -> tuple[str, ...]:
    """The interface names of a connector (its sidecar `interface`): none, one or several, each
    without spaces at its ends and none empty."""
    items = (value,) if isinstance(value, str) else value or ()
    return tuple(t for t in (item.strip() for item in items) if t)


def interface_value(text: str | None) -> str | tuple[str, ...] | None:
    """The interface of a connector as a person types it in the Workbench: names separated by
    commas (`28 V power OBC, 28 V power TRX`). One name is a text, several a tuple, none None."""
    names = tuple(dict.fromkeys(t.strip() for t in (text or "").split(",") if t.strip()))
    return None if not names else names[0] if len(names) == 1 else names


def interface_text(value: str | tuple[str, ...] | None) -> str | None:
    """The interface names of a connector as one text (`28 V power OBC, 28 V power TRX`), for a
    list, a sheet or a label; None when it has none."""
    return ", ".join(interface_names(value)) or None


def _pin_order(path: str, v: object) -> tuple[str, ...] | None:
    """The pins of a connector in the order of its ICD (sidecar `icd_order`, R104 TPL-23): a
    list of pin names, each once. An empty list is no value."""
    if not isinstance(v, list | tuple):
        raise MetaError(f"{path}: give a list of pins, such as [8, 9, 11, 12], not {_kind(v)}.")
    out: list[str] = []
    for i, item in enumerate(v):
        t = _text(f"{path}[{i}]", item).strip()
        if not t or "," in t:
            raise MetaError(f"{path}[{i}]: give a pin name that is not empty and has no comma.")
        if t in out:
            raise MetaError(f"{path}[{i}]: the pin {t} is in the list twice.")
        out.append(t)
    return tuple(out) or None


# A requirement ID: not empty, no spaces at the ends, no comma and no line break (the Workbench
# and the plan join the IDs of an item with ", ").
REQ_ID_PATTERN = r"^[^,\s]([^,\n\r]*[^,\s])?$"


def _reqs(path: str, v: object) -> tuple[str, ...] | None:
    """The requirement IDs that an item serves (sidecar `reqs`): a list of IDs as the team's
    requirement tool writes them, each once, in the order given. An empty list is no value.
    The IDs are plain text: nothing is looked up or opened (rule 6)."""
    if not isinstance(v, list):
        raise MetaError(
            f"{path}: give a list of requirement IDs, such as [REQ-PWR-010], not {_kind(v)}."
        )
    out: list[str] = []
    for i, item in enumerate(v):
        t = _text(f"{path}[{i}]", item)
        if not re.fullmatch(REQ_ID_PATTERN, t):
            raise MetaError(
                f"{path}[{i}]: give a requirement ID that is not empty, with no spaces at the "
                "ends, no comma and no line break."
            )
        if t in out:
            raise MetaError(f"{path}[{i}]: this requirement ID is in the list twice.")
        out.append(t)
    return tuple(out) or None


# The own fields of a harness (sidecar `harness.fields`, roadmap R74): field name -> value, in the
# order of the file. The fields are those of `harness_fields` in `config/types.json`.
FieldValue = str | int | float
FieldValues = tuple[tuple[str, FieldValue], ...]


def _field_values(path: str, v: object) -> FieldValues:
    """The own fields of the harness: a mapping of field name (a name of the files: no comma, no
    line break, no spaces at the ends) to a text or a finite number. A YAML date is the text
    it reads as (2026-12-31). An empty mapping is no fields. No value is judged (rule 5)."""
    out: list[tuple[str, FieldValue]] = []
    for k, value in _mapping(path, v).items():
        try:
            name = check_name(f"{path}.{k}", k)
        except TypesError as exc:
            raise MetaError(str(exc)) from None
        where = f"{path}.{name}"
        if isinstance(value, datetime.date):
            value = value.isoformat()
        if isinstance(value, bool) or not isinstance(value, (str, int, float)):
            raise MetaError(f"{where}: give a text or a number, not {_kind(value)}.")
        if isinstance(value, float) and not math.isfinite(value):
            raise MetaError(f"{where}: give a finite number, not .nan or .inf.")
        if isinstance(value, str) and (not value.strip() or "\n" in value):
            raise MetaError(f"{where}: give a text that is not empty and has no line break.")
        out.append((name, value))
    return tuple(out)


def field_value(values: FieldValues, name: str) -> FieldValue | None:
    """The value of the own field `name` (None: no value)."""
    return next((v for k, v in values if k == name), None)


def with_field_value(values: FieldValues, name: str, value: FieldValue | None) -> FieldValues:
    """`values` with the value of `name` set (in its place, else at the end; None: taken out)."""
    if value is None:
        return tuple((k, v) for k, v in values if k != name)
    if any(k == name for k, _v in values):
        return tuple((k, value if k == name else v) for k, v in values)
    return (*values, (name, value))


def _harness_name(path: str, v: object) -> str:
    """The file name of a harness of the same folder without `.yml` (`W011` for `W011.yml`)."""
    text = _text(path, v)
    if any(c in text for c in "/\\") or text in (".", ".."):
        raise MetaError(f"{path}: give the file name of a harness in the same folder, not a path.")
    if text.casefold().endswith((".yml", ".yaml")):
        raise MetaError(f"{path}: give the file name without .yml ({text.rsplit('.', 1)[0]}).")
    return text


def _int(path: str, v: object) -> int:
    if isinstance(v, bool) or not isinstance(v, int) or v < 0:
        raise MetaError(f"{path}: give a whole number of 0 or more.")
    return v


def lead_length(v: object) -> str | None:
    """`v` as a pigtail lead length (roadmap R111): `150 mm`, `0.45 m`, `18 in` (a number above
    0 and a unit of `LEAD_UNITS`, a space between them; `150mm` is read too), else None."""
    if not isinstance(v, str):
        return None
    m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*([a-z]+)\s*", v)
    if m is None or m.group(2) not in LEAD_UNITS or float(m.group(1)) <= 0:
        return None
    return f"{m.group(1)} {m.group(2)}"


def _lead_length(path: str, v: object) -> str:
    text = lead_length(v)
    if text is None:
        raise MetaError(
            f"{path}: give the length of the pigtail leads with its unit, such as 150 mm or "
            f"18 in ({', '.join(LEAD_UNITS)})"
            + ("." if isinstance(v, str) else f", not {_kind(v)}.")  # no value quoted (DOCS-52)
        )
    return text


def _bool(path: str, v: object) -> bool:
    """true or false, as YAML writes them (not a text, not a number)."""
    if not isinstance(v, bool):
        raise MetaError(f"{path}: give true or false, not {_kind(v)}.")
    return v


# The JSON Schema (draft 2020-12) of the values that each check accepts, for `hds.schema`. A YAML
# date (2026-12-31) is a text to an editor.
TEXT_OR_NUMBER: dict[str, Any] = {"type": ["string", "number"]}
_SCHEMAS: dict[Any, dict[str, Any]] = {
    _num: {"type": "number"},
    _size: {"type": "number", "minimum": 0},
    _text: TEXT_OR_NUMBER,
    _rows: {"type": "string", "description": 'The rows of pins, such as "1:11 / 12:21".'},
    _date: {"type": "string", "pattern": r"^\s*[0-9]{4}-[0-9]{2}-[0-9]{2}\s*$"},
    _sha256: {"type": "string", "pattern": r"^\s*[0-9a-fA-F]{64}\s*$"},
    _short_hash: {"type": "string", "pattern": r"^\s*[0-9a-fA-F]{16}\s*$"},
    _name: {"anyOf": [{"type": "string", "pattern": r"^\S([\s\S]*\S)?$"}, {"type": "number"}]},
    _sections: {
        "type": "object",
        "propertyNames": {"pattern": SECTION_NAME},
        "additionalProperties": {"type": "string", "pattern": r"^\s*[0-9a-fA-F]{8}\s*$"},
        "description": "The hash of each section of the library entry at the add: part, "
        "fields, pins and pin <name>. Written by the add and the update; do not type it.",
    },
    _harness_name: {
        "anyOf": [
            {"type": "string", "pattern": r"^[^/\\]*$", "not": {"pattern": r"(?i)\.ya?ml\s*$"}},
            {"type": "number"},
        ],
        "description": "The file name of a harness of the same folder, without .yml.",
    },
    _int: {"type": "integer", "minimum": 0},
    _bool: {"type": "boolean"},
    _lead_length: {
        "type": "string",
        "pattern": r"^\s*[0-9]+(\.[0-9]+)?\s*(mm|cm|m|in)\s*$",
        "description": "The length of the pigtail leads with its unit, such as 150 mm or 18 in.",
    },
    _kind_name: {
        "type": "string",
        "pattern": KIND_PATTERN,
        "description": "The harness kind: FM, EM, QM, Flatsat, TVAC or a kind of the project "
        "(config/types.json).",
    },
    _termination: {
        "type": "string",
        "pattern": NAME_PATTERN,
        "description": "The termination of the pin: crimp, solder or a termination of the "
        "project (config/types.json).",
    },
    _pigtail: {
        "type": "string",
        "pattern": NAME_PATTERN,
        "description": "The pigtail colour code of the leads: MIL-STD-681 or a code of "
        "config/types.json colour_codes.",
    },
    _ids: {
        "type": "array",
        "items": {"type": "string", "pattern": INTERFACE_ID},
        "uniqueItems": True,
    },
    _field_values: {
        "type": "object",
        "propertyNames": {"pattern": NAME_PATTERN},
        "additionalProperties": TEXT_OR_NUMBER,
        "description": "The own fields of the harness (harness_fields of config/types.json): "
        "field name -> a text or a number.",
    },
    _reqs: {
        "type": "array",
        "items": {"anyOf": [{"type": "string", "pattern": REQ_ID_PATTERN}, {"type": "number"}]},
        "uniqueItems": True,
        "description": "Requirement IDs, such as [REQ-PWR-010].",
    },
    _interface: {
        "anyOf": [
            TEXT_OR_NUMBER,
            {
                "type": "array",
                "items": {"anyOf": [{"type": "string", "pattern": r"\S"}, {"type": "number"}]},
                "uniqueItems": True,
            },
        ],
        "description": "The interface name of the connector, or a list of names when it carries "
        "several interfaces, such as [28 V power OBC, 28 V power TRX].",
    },
    _pin_order: {
        "type": "array",
        "items": {"anyOf": [{"type": "string", "pattern": r"^[^,]*\S[^,]*$"}, {"type": "number"}]},
        "uniqueItems": True,
        "description": "The pins in the order of the ICD, such as [8, 9, 11, 12].",
    },
}


def field_schema(check: Any) -> dict[str, Any]:
    """The JSON Schema of the values that the field check `check` accepts. A check without a
    schema raises `KeyError`, so that a new check cannot be left out of the schema."""
    if isinstance(check, _Choice):
        return {"enum": list(check.choices)}
    return _SCHEMAS[check]


def _mapping(path: str, v: object) -> Mapping[Any, Any]:
    if v is None:
        return {}
    if not isinstance(v, Mapping):
        raise MetaError(f"{path}: give a mapping.")
    return v


def _text_keys(path: str, v: object, what: str) -> list[tuple[str, Any]]:
    """The items of the mapping at `path` with each key as text. The keys are names (pins, wires,
    connectors, cables), so `1` and `"1"` are one name: two keys that are the same as text raise
    `MetaError` (the YAML reader sees them as two keys and would keep only the last record)."""
    out: list[tuple[str, Any]] = []
    seen: set[str] = set()
    for key, rec in _mapping(path, v).items():
        name = str(key)
        if name in seen:
            raise MetaError(
                f"{path}.{name}: the {what} {name} is written twice in {path} (the keys are "
                f'text, so 1 and "1" name the same {what}). Keep one of the two keys and put '
                f"all fields of the {what} under it."
            )
        seen.add(name)
        out.append((name, rec))
    return out


def _plain(v: float) -> float | int:
    return int(v) if float(v).is_integer() else v
