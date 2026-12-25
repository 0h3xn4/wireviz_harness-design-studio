# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The optional sidecar `<harness>.meta.yaml`: engineering data that WireViz does not hold.

The schema is strict: an unknown key or a value of the wrong kind is an error with its path.
Every field is optional. A missing value is never replaced by a default; the rules list it as
`not checked`, and the harness plan writes `to fill in`.

    harness: {label: "W001 EXAMPLE", kind: FM, implements: [IF-1, IF-3], reqs: [REQ-HAR-001],
              fields: {Serial number: "SN-0042", Mass measured: 412.5}}
    connectors:
      J1: {mates_device: OBC, mates_connector: J5, interface: UART1, icd_doc: ICD-001,
           icd_version: "2",
           icd_link: "ICD-001.pdf", depth_mm: 12.5, length_to: rear, part_id: CONN-001,
           max_mating_cycles: 50, manufacturer: "EXAMPLE", label: "J1 OBC", rows: "1:11 / 12:21",
           checked_by: "EXAMPLE", checked_on: 2026-12-31, checked_sha256: "<64 hex>",
           library: "D38999_26", library_hash: "<16 hex>", reqs: [REQ-PWR-010],
           library_sections: {part: "<8 hex>", fields: "<8 hex>", pins: "<8 hex>",
                              pin 1: "<8 hex>"}}   # R147, written by the add
      S1: {joint: true}
      J7: {pigtail: MIL-STD-681}   # a connector with a factory pigtail (R94, hds.pigtail)
      J8: {pigtail: MIL-STD-681, pigtail_splice: true,   # its leads spliced to the harness wires
           pigtail_length: 150 mm}   # the leads cut to this length at the bench (R111)
      P5: {mates_harness: W011, mates_connector: J5}   # an inline connector to W011.yml
    pins:
      J1:
        "1": {direction: out, level: 28V, current_a: 1.5, role: power, termination: crimp,
              contact_part: C-01, function: "Main power", description: "EXAMPLE",
              shared: true, notes: "EXAMPLE"}
    wires:
      W1:
        "1": {part_id: WIRE-001, strip_a_mm: 5, strip_b_mm: 5, shield_end_a: grounded,
              shield_end_b: floating, shield_pin_a: "4", shield_pin_b: null,
              twisted_group: TP1, label: "W1-1", note: "", emc_class: EXAMPLE-A,
              reqs: [REQ-EMC-020, REQ-PWR-010]}
    accessories:   # the WireViz additional_components of a connector or cable, by row (R146)
      J1:
        "1": {part_id: BACKSHELL-001}
    waivers:
      - {rule_id: wire-direction, target: "W1:1", reason: "Bench test only"}
    changes:   # the change register of the harness (roadmap R110), the oldest first
      - {version: SV001, date: 2026-12-19, by: "EXAMPLE", text: "First issue", revision: A,
         sheets: all}
    layout:
      J1: {x: 0, y: 0}
"""

from __future__ import annotations

import datetime
import math
import re
import string
from collections.abc import Collection, Mapping
from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import Any, ClassVar

import yaml
from yaml.composer import ComposerError
from yaml.constructor import SafeConstructor
from yaml.nodes import MappingNode, Node, ScalarNode, SequenceNode

from hds.pin_rows import RowLayout, RowsError, natural_key, parse_rows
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


def _text(path: str, v: object) -> str:
    if isinstance(v, bool) or not isinstance(v, (str, int, float)):
        raise MetaError(f"{path}: give a text, not {_kind(v)}.")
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


class _Record:
    """A flat record of optional typed fields, read strictly from a mapping."""

    CHECKS: ClassVar[dict[str, Any]] = {}

    @classmethod
    def read(cls, path: str, raw: object) -> Any:
        if raw is None:
            raw = {}
        if not isinstance(raw, Mapping):
            raise MetaError(f"{path}: give a mapping of fields.")
        unknown = sorted(str(k) for k in set(raw) - set(cls.CHECKS))
        if unknown:
            raise MetaError(
                f"{path}.{unknown[0]}: unknown field {unknown[0]!r}; the fields are "
                f"{', '.join(cls.CHECKS)}."
            )
        # a key with no value (null) is "not given": the field keeps its default
        values = {k: cls.CHECKS[k](f"{path}.{k}", v) for k, v in raw.items() if v is not None}
        return cls(**values)

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for f in fields(self):  # type: ignore[arg-type]
            v = getattr(self, f.name)
            if isinstance(v, RowLayout):
                out[f.name] = v.text
            elif isinstance(v, tuple):
                if v:
                    out[f.name] = list(v)
            elif v is not None:
                out[f.name] = int(v) if isinstance(v, float) and v.is_integer() else v
        return out


@dataclass(frozen=True)
class HarnessMeta(_Record):
    """The data of the harness itself."""

    label: str | None = None  # the label printed on the harness (sheet Labels of the plan)
    # FM, EM, QM, Flatsat, TVAC (`KINDS`) or a kind of the project (`config/types.json`): shown
    # in the plan; it selects the config files of the kind
    kind: str | None = None
    # the interfaces of the block diagram of the project (`system.blocks.yaml`, by id) that this
    # harness implements: the explicit tie that `blocks verify` and the rule interface-tie check
    implements: tuple[str, ...] = ()
    # the requirement IDs that the harness as a whole serves (the trace matrix, roadmap R20)
    reqs: tuple[str, ...] | None = None
    # the own fields of the harness (roadmap R74): (field name, value), in the order of the file
    fields: FieldValues = ()

    CHECKS: ClassVar[dict[str, Any]] = {
        "label": _text,
        "kind": _kind_name,
        "implements": _ids,
        "reqs": _reqs,
        "fields": _field_values,
    }

    def to_dict(self) -> dict[str, Any]:
        out = super().to_dict()
        out.pop("fields", None)
        if self.fields:
            out["fields"] = {k: _plain(v) if isinstance(v, float) else v for k, v in self.fields}
        return out


@dataclass(frozen=True)
class ConnectorMeta(_Record):
    mates_device: str | None = None
    # An inline (or bulkhead, separation) connector: the harness of the same folder, by its file
    # name without `.yml`, whose connector `mates_connector` this one plugs into (roadmap R31).
    # The project views follow a pin through it to the next harness (`hds.inline`). A connector
    # mates a device or a harness, not both.
    mates_harness: str | None = None
    mates_connector: str | None = None
    interface: str | None = None  # the name of the interface of the connector (a device)
    icd_doc: str | None = None
    icd_version: str | None = None
    icd_link: str | None = None
    # Where the CON sheet of the plan was copied from (another harness plan, as text) and the
    # day of its last update (roadmap R103: the header of the team template). Only a person
    # types them; the plan shows `to fill in` without them.
    icd_copied_from: str | None = None
    icd_updated: str | None = None
    # The CON sheet as the ICD of the device gives it (R104 TPL-23), all optional: the pins in
    # the order of the ICD pin table (the CON sheet and the near block of the harness sheet list
    # them so, the pins it leaves out after them; without it the pin order of the harness), and a
    # note of the team beside the Connector ID (C2), such as why a default connector ID is used.
    icd_order: tuple[str, ...] | None = None
    icd_note: str | None = None
    # The connector of the device itself (the box side, which the harness connector plugs into):
    # its type and its gender, in the words of the team (no fixed list). A library device entry
    # gives them; the CON sheets of the harness plan show them.
    box_type: str | None = None
    box_gender: str | None = None
    # The Connector Name/Part Number of the CON sheet (B9) as the ICD writes it, such as the MPN
    # of the box connector (R104 TPL-23); without it B9 joins type, pin count and gender.
    box_name: str | None = None
    depth_mm: float | None = None
    length_to: str | None = None
    part_id: str | None = None
    max_mating_cycles: int | None = None
    manufacturer: str | None = None
    label: str | None = None
    rows: RowLayout | None = None
    # The check of the connector against its ICD: who, when, and the hash of what was checked
    # (`hds.drc.connector_hash`). Only a person writes these; no tool sets them.
    checked_by: str | None = None
    checked_on: str | None = None
    checked_sha256: str | None = None
    # true: a joint (a solder joint of inputs and outputs). All its pins are one
    # electrical node for the rules, the nets and the plan, as the one pin of a splice.
    joint: bool | None = None
    # The connector library entry that the connector came from (`NAME` or `NAME:ITEM`): an add
    # from the library writes it, and the rule library-drift compares the two.
    library: str | None = None
    # A short hash (16 hexadecimal characters) of the library entry as it was when the connector
    # was added or last updated from it (`hds.drc.library_rules.side_hash`). The rule
    # library-drift then tells "the library changed" from "changed here" (5.3 REQ-LIB-07). Only
    # the add and the update write it; a sidecar without it works as before.
    library_hash: str | None = None
    # The short hash (8 hexadecimal characters) of each section of the library entry as it was at
    # the add or the last update (roadmap R147, `hds.drc.library_rules.section_hashes`): the
    # part, the interface fields, the pin names and each pin with a label or pin data. With it,
    # each line of a library drift says which side changed it, and the update can take the
    # library's lines and keep the harness's own. Only the add and the update write it; a
    # sidecar with `library_hash` alone works as before.
    library_sections: LibrarySections = ()
    # the requirement IDs that the connector serves (the trace matrix, roadmap R20)
    reqs: tuple[str, ...] | None = None
    # The pigtail colour code of a connector with a factory pigtail (roadmap R94): the name of a
    # code of `config/types.json` `colour_codes` (the shipped `MIL-STD-681`). A wire on its pin
    # n gets the colour n of the code (`hds.pigtail`); the rule pigtail-colour warns about another.
    pigtail: str | None = None
    # true: the factory leads of the pigtail are spliced to the harness wires (R104 TPL-04). The
    # harness wire then has the colour the team gives it (colours.json, rule wire-colour); the
    # plan prints the lead colour of each pin of the code next to it, and the rule
    # pigtail-colour and Apply pigtail colours leave the wire colour at this end alone.
    pigtail_splice: bool | None = None
    # The length that the bench cuts the factory leads of the pigtail to, as typed with its unit
    # (`150 mm`, `18 in`; roadmap R111). Only a person types it; nothing is worked out from it.
    # The plan prints it next to each lead colour and in the pigtail table of the Notes sheet; a
    # connector with spliced leads (pigtail_splice) and no length reads `to fill in` there.
    pigtail_length: str | None = None
    # The end of the harness (`near` or `far`) that the person puts this connector on in the
    # 5.3 harness sheet of the plan and in the connection overview (`hds.harness_sides`); without
    # it the wiring decides (the inputs and the outputs of each solder joint).
    plan_side: str | None = None

    CHECKS: ClassVar[dict[str, Any]] = {
        "mates_device": _text,
        "mates_harness": _harness_name,
        "mates_connector": _text,
        "interface": _text,
        "icd_doc": _text,
        "icd_version": _text,
        "icd_link": _text,
        "icd_copied_from": _text,
        "icd_updated": _date,
        "icd_order": _pin_order,
        "icd_note": _text,
        "box_type": _text,
        "box_gender": _text,
        "box_name": _text,
        "depth_mm": _size,
        "length_to": _choice(LENGTH_TO),
        "part_id": _text,
        "max_mating_cycles": _int,
        "manufacturer": _text,
        "label": _text,
        "rows": _rows,
        "checked_by": _text,
        "checked_on": _date,
        "checked_sha256": _sha256,
        "joint": _bool,
        "library": _name,
        "library_hash": _short_hash,
        "library_sections": _sections,
        "reqs": _reqs,
        "pigtail": _pigtail,  # a name of config/types.json, checked as one
        "pigtail_splice": _bool,
        "pigtail_length": _lead_length,
        "plan_side": _choice(PLAN_SIDES),
    }

    @classmethod
    def read(cls, path: str, raw: object) -> Any:
        rec = super().read(path, raw)
        if rec.mates_device is not None and rec.mates_harness is not None:
            raise MetaError(
                f"{path}: give mates_device (the connector plugs into a device) or mates_harness "
                "(it plugs into a connector of another harness), not both."
            )
        return rec

    def to_dict(self) -> dict[str, Any]:
        out = super().to_dict()
        out.pop("library_sections", None)
        if self.library_sections:
            at = list(out).index("library_hash") + 1 if "library_hash" in out else len(out)
            items = list(out.items())
            items.insert(at, ("library_sections", dict(self.library_sections)))
            out = dict(items)
        return out

    def sections(self) -> dict[str, str] | None:
        """The hashes of `library_sections` by section name; None when the sidecar has none."""
        return dict(self.library_sections) or None


# The sidecar fields of a connector that describe the part, not its place in one harness: a save
# to the library keeps them, and library-drift compares them with the library entry.
PART_FIELDS = (
    "part_id",
    "manufacturer",
    "depth_mm",
    "length_to",
    "max_mating_cycles",
    "rows",
    "pigtail",
)
# The fields of the interface and of the box side that a library entry (a device) may give: an
# add copies them, and library-drift compares each one that the entry gives.
ICD_FIELDS = ("interface", "icd_doc", "icd_version", "icd_link", "box_type", "box_gender")


@dataclass(frozen=True)
class PinMeta(_Record):
    direction: str | None = None
    level: str | None = None
    current_a: float | None = None
    role: str | None = None
    termination: str | None = None
    contact_part: str | None = None
    function: str | None = None
    description: str | None = None
    # true: several wires on this pin by design (rule pin-shared leaves the pin out)
    shared: bool | None = None
    notes: str | None = None  # free notes on the pin, in words

    CHECKS: ClassVar[dict[str, Any]] = {
        "direction": _choice(DIRECTIONS),
        "level": _text,
        "current_a": _num,
        "role": _text,
        "termination": _termination,
        "contact_part": _text,
        "function": _text,
        "description": _text,
        "shared": _bool,
        "notes": _text,
    }


@dataclass(frozen=True)
class WireMeta(_Record):
    part_id: str | None = None
    strip_a_mm: float | None = None
    strip_b_mm: float | None = None
    shield_end_a: str | None = None
    shield_end_b: str | None = None
    shield_pin_a: str | None = None
    shield_pin_b: str | None = None
    twisted_group: str | None = None
    label: str | None = None
    note: str | None = None
    emc_class: str | None = None  # the EMC class of the wire (rule emc-mixed); optional
    # the requirement IDs that the wire serves (the trace matrix, roadmap R20)
    reqs: tuple[str, ...] | None = None

    CHECKS: ClassVar[dict[str, Any]] = {
        "part_id": _text,
        "strip_a_mm": _size,
        "strip_b_mm": _size,
        "shield_end_a": _text,
        "shield_end_b": _text,
        "shield_pin_a": _text,
        "shield_pin_b": _text,
        "twisted_group": _text,
        "label": _text,
        "note": _text,
        "emc_class": _name,
        "reqs": _reqs,
    }


@dataclass(frozen=True)
class AccessoryMeta(_Record):
    """The sidecar data of one accessory (a WireViz `additional_component` of a connector or a
    cable), keyed by its owner and its row (1, 2, ... in the order of the `.yml`, as the
    Inspector's accessories table shows it; roadmap R146)."""

    part_id: str | None = None  # the part in config/parts.json: its mass counts in the budget

    CHECKS: ClassVar[dict[str, Any]] = {"part_id": _text}


@dataclass(frozen=True)
class Waiver:
    """A warning that a person accepted: the rule, the target and the written reason. The
    record of what was accepted is optional, for the waivers written before it: `finding` is the
    text of the finding as it was waived (the rule report shows the waiver as "changed since
    waived" and leaves the finding open when the text differs), `waived_by` who accepted it and
    `waived_on` the day."""

    rule_id: str
    target: str
    reason: str
    finding: str | None = None
    waived_by: str | None = None
    waived_on: str | None = None

    REQUIRED: ClassVar[tuple[str, ...]] = ("rule_id", "target", "reason")
    OPTIONAL: ClassVar[tuple[str, ...]] = ("finding", "waived_by", "waived_on")
    # the checks of the optional fields (`field_schema` gives their JSON Schema)
    CHECKS: ClassVar[dict[str, Any]] = {"finding": _name, "waived_by": _name, "waived_on": _date}

    @classmethod
    def read(cls, path: str, raw: object) -> Waiver:
        if (
            not isinstance(raw, Mapping)
            or not set(cls.REQUIRED) <= set(raw)
            or not set(raw) <= {*cls.REQUIRED, *cls.OPTIONAL}
        ):
            raise MetaError(
                f"{path}: a waiver has rule_id, target and reason, and may have finding, "
                "waived_by and waived_on."
            )
        rule_id = _text(f"{path}.rule_id", raw["rule_id"]).strip()
        target = _text(f"{path}.target", raw["target"]).strip()
        reason = _text(f"{path}.reason", raw["reason"]).strip() if raw["reason"] else ""
        if not rule_id or not target:
            raise MetaError(f"{path}: a waiver names a rule and a target.")
        if not reason:
            raise MetaError(f"{path}: a waiver needs a written reason.")
        record = {
            k: cls.CHECKS[k](f"{path}.{k}", v)
            for k in cls.OPTIONAL
            if (v := raw.get(k)) is not None
        }
        return cls(rule_id, target, reason, **record)

    def to_dict(self) -> dict[str, str]:
        out = {"rule_id": self.rule_id, "target": self.target, "reason": self.reason}
        for key in self.OPTIONAL:
            value = getattr(self, key)
            if value is not None:
                out[key] = value
        return out


@dataclass(frozen=True)
class Change:
    """One row of the change register of the harness (roadmap R110): a version of the team's
    own pattern (`plan.json` `change_version`, `SV001` by default), the day, who made it, what
    changed, and, optional, the WireViz revision it belongs to (a key of `metadata.revisions`)
    and the sheets it touches. Only `version` must be given: the harness plan shows `to fill
    in` for a missing day, name or text, and nothing is filled in for the person (rule 5)."""

    version: str
    date: str | None = None
    by: str | None = None
    text: str | None = None
    revision: str | None = None
    sheets: str | None = None

    REQUIRED: ClassVar[tuple[str, ...]] = ("version",)
    OPTIONAL: ClassVar[tuple[str, ...]] = ("date", "by", "text", "revision", "sheets")
    # the checks of the fields (`field_schema` gives their JSON Schema)
    CHECKS: ClassVar[dict[str, Any]] = {
        "version": _name,
        "date": _date,
        "by": _name,
        "text": _name,
        "revision": _name,
        "sheets": _name,
    }

    @classmethod
    def read(cls, path: str, raw: object) -> Change:
        if not isinstance(raw, Mapping) or "version" not in raw:
            raise MetaError(f"{path}: a change has a version, such as {{version: SV001}}.")
        unknown = sorted(str(k) for k in set(raw) - set(cls.CHECKS))
        if unknown:
            raise MetaError(
                f"{path}.{unknown[0]}: unknown field {unknown[0]!r}; the fields are "
                f"{', '.join(cls.CHECKS)}."
            )
        if raw["version"] is None:
            raise MetaError(f"{path}.version: give the version of the change, such as SV001.")
        values = {k: cls.CHECKS[k](f"{path}.{k}", v) for k, v in raw.items() if v is not None}
        return cls(**values)

    @property
    def line(self) -> str:
        """The change as the PDF title frame shows it: the version and its day (`SV003,
        2026-12-19`), the version alone without a day."""
        return f"{self.version}, {self.date}" if self.date else self.version

    def to_dict(self) -> dict[str, str]:
        out = {"version": self.version}
        for key in self.OPTIONAL:
            value = getattr(self, key)
            if value is not None:
                out[key] = value
        return out


def read_changes(raw: object) -> list[Change]:
    """The sidecar list `changes`, each version once (the register names a change by it).
    Versions are compared without case: `sv002` is `SV002` for the cable maker who reads the
    label (HF8-02)."""
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise MetaError("changes: give a list of changes, such as [{version: SV001, ...}].")
    out: list[Change] = []
    seen: dict[str, str] = {}
    for i, rec in enumerate(raw):
        change = Change.read(f"changes[{i}]", rec)
        first = seen.get(change.version.casefold())
        if first is not None:
            also = "" if first == change.version else f" (also as {first})"
            raise MetaError(
                f"changes[{i}].version: {change.version} is in the list twice{also}; give each "
                "version once."
            )
        seen[change.version.casefold()] = change.version
        out.append(change)
    return out


def version_number(version: str, pattern: str, *, ignore_case: bool = True) -> int | None:
    """The number of a change version by the version pattern (`plan.json` `change_version`):
    `SV003`, `SV3` and `sv003` are 3 by `SV{n:03}`, letters compared without case (HF8-02;
    `ignore_case=False` compares them as typed). None for a version of another form, or a
    pattern without the field `{n}` (`hds.config.change_version_ok` tells a valid pattern)."""
    out: list[str] = []
    fields = 0
    try:
        parts = list(string.Formatter().parse(pattern))
    except ValueError:
        return None
    for literal, name, _spec, _conv in parts:
        out.append(re.escape(literal))
        if name is not None:
            out.append(r"(\d+)")
            fields += 1
    if fields != 1:
        return None
    flags = re.IGNORECASE if ignore_case else 0
    m = re.fullmatch("".join(out), version, flags)
    return int(m.group(1)) if m else None


@dataclass(frozen=True)
class Point:
    x: float
    y: float


TOP_KEYS = (
    "harness", "connectors", "pins", "wires", "accessories", "waivers", "changes", "layout",
)  # fmt: skip


@dataclass
class Meta:
    """The whole sidecar. Keys of `pins` and `wires` are text (`"1"`, `"A3"`), whatever the YAML
    wrote, so that pin 1 and pin "1" are the same pin."""

    harness: HarnessMeta = field(default_factory=HarnessMeta)
    connectors: dict[str, ConnectorMeta] = field(default_factory=dict)
    pins: dict[str, dict[str, PinMeta]] = field(default_factory=dict)
    wires: dict[str, dict[str, WireMeta]] = field(default_factory=dict)
    # the accessories of a connector or a cable (by its name), by row ("1", "2", ...; R146)
    accessories: dict[str, dict[str, AccessoryMeta]] = field(default_factory=dict)
    waivers: list[Waiver] = field(default_factory=list)
    # the change register of the harness (roadmap R110), in the order of the file: the last row
    # is the latest change
    changes: list[Change] = field(default_factory=list)
    layout: dict[str, Point] = field(default_factory=dict)

    # ---- reading ----------------------------------------------------------------------------
    @classmethod
    def from_dict(cls, raw: object) -> Meta:
        if raw is None:
            return cls()
        if not isinstance(raw, Mapping):
            raise MetaError("meta: the file holds a mapping at the top.")
        unknown = sorted(str(k) for k in set(raw) - set(TOP_KEYS))
        if unknown:
            raise MetaError(
                f"{unknown[0]}: unknown key {unknown[0]!r}; the keys are {', '.join(TOP_KEYS)}."
            )
        m = cls()
        m.harness = HarnessMeta.read("harness", raw.get("harness"))
        for cid, rec in _text_keys("connectors", raw.get("connectors"), "connector"):
            m.connectors[cid] = ConnectorMeta.read(f"connectors.{cid}", rec)
        for cid, pins in _text_keys("pins", raw.get("pins"), "connector"):
            m.pins[cid] = {
                p: PinMeta.read(f"pins.{cid}.{p}", rec)
                for p, rec in _text_keys(f"pins.{cid}", pins, "pin")
            }
        for cab, wires in _text_keys("wires", raw.get("wires"), "cable"):
            m.wires[cab] = {
                w: WireMeta.read(f"wires.{cab}.{w}", rec)
                for w, rec in _text_keys(f"wires.{cab}", wires, "wire")
            }
        for owner, rows in _text_keys("accessories", raw.get("accessories"), "connector or cable"):
            m.accessories[owner] = {
                r: AccessoryMeta.read(f"accessories.{owner}.{r}", rec)
                for r, rec in _text_keys(f"accessories.{owner}", rows, "accessory")
            }
            for r in m.accessories[owner]:
                if not ROW_KEY.fullmatch(r):
                    raise MetaError(
                        f"accessories.{owner}.{r}: give the row of the accessory as a whole "
                        "number of 1 or more (1 is the first accessory in the .yml)."
                    )
        waivers = raw.get("waivers") or []
        if not isinstance(waivers, list):
            raise MetaError("waivers: give a list.")
        m.waivers = [Waiver.read(f"waivers[{i}]", w) for i, w in enumerate(waivers)]
        m.changes = read_changes(raw.get("changes"))
        for cid, pos in _text_keys("layout", raw.get("layout"), "connector"):
            if not isinstance(pos, Mapping) or set(pos) != {"x", "y"}:
                raise MetaError(f"layout.{cid}: give x and y.")
            m.layout[cid] = Point(
                _num(f"layout.{cid}.x", pos["x"]), _num(f"layout.{cid}.y", pos["y"])
            )
        return m

    # ---- writing ----------------------------------------------------------------------------
    def to_dict(self) -> dict[str, Any]:
        """Only what holds a value, in a stable order (keys sorted)."""
        out: dict[str, Any] = {}
        if self.harness.to_dict():
            out["harness"] = self.harness.to_dict()
        conns = {k: v.to_dict() for k, v in sorted(self.connectors.items()) if v.to_dict()}
        if conns:
            out["connectors"] = conns
        pins = {
            c: {
                p: r.to_dict()
                for p, r in sorted(ps.items(), key=lambda kv: natural_key(kv[0]))
                if r.to_dict()
            }
            for c, ps in sorted(self.pins.items())
        }
        pins = {c: ps for c, ps in pins.items() if ps}
        if pins:
            out["pins"] = pins
        wires = {
            c: {
                w: r.to_dict()
                for w, r in sorted(ws.items(), key=lambda kv: natural_key(kv[0]))
                if r.to_dict()
            }
            for c, ws in sorted(self.wires.items())
        }
        wires = {c: ws for c, ws in wires.items() if ws}
        if wires:
            out["wires"] = wires
        accessories = {
            o: {r: rec.to_dict() for r, rec in sorted(rows.items(), key=lambda kv: int(kv[0]))
                if rec.to_dict()}
            for o, rows in sorted(self.accessories.items())
        }  # fmt: skip
        accessories = {o: rows for o, rows in accessories.items() if rows}
        if accessories:
            out["accessories"] = accessories
        if self.waivers:
            out["waivers"] = [w.to_dict() for w in self.waivers]
        if self.changes:
            out["changes"] = [c.to_dict() for c in self.changes]
        if self.layout:
            out["layout"] = {
                k: {"x": _plain(p.x), "y": _plain(p.y)} for k, p in sorted(self.layout.items())
            }
        return out

    def is_empty(self) -> bool:
        return not self.to_dict()

    def dangling(
        self,
        connectors: Mapping[str, Collection[str]],
        cables: Mapping[str, Collection[str]],
        accessories: Mapping[str, int] | None = None,
    ) -> list[tuple[str, str]]:
        """The keys that name nothing of the harness, as (key path, what is missing).
        `connectors`: each connector of the harness and its pins; `cables`: each cable and its
        wires (`"1"`, `"2"`, ... and `"s"` for a shield); `accessories`: the count of the
        accessories of each connector and cable that has some (None: not checked). Waivers are
        not checked here: a waiver names a finding (also a pair or a part ID), and the rule
        report lists a waiver that matches no finding."""
        out: list[tuple[str, str]] = []
        for cid in sorted(self.connectors):
            if cid not in connectors:
                out.append((f"connectors.{cid}", f"there is no connector {cid}"))
        for cid, pins in sorted(self.pins.items()):
            if cid not in connectors:
                out.append((f"pins.{cid}", f"there is no connector {cid}"))
                continue
            for pin in sorted(pins, key=natural_key):
                if pin not in connectors[cid]:
                    out.append((f"pins.{cid}.{pin}", f"connector {cid} has no pin {pin}"))
        for cab, wires in sorted(self.wires.items()):
            if cab not in cables:
                out.append((f"wires.{cab}", f"there is no cable {cab}"))
                continue
            for wire in sorted(wires, key=natural_key):
                if wire not in cables[cab]:
                    out.append((f"wires.{cab}.{wire}", f"cable {cab} has no wire {wire}"))
        for owner, rows in sorted(self.accessories.items()) if accessories is not None else ():
            if owner not in connectors and owner not in cables:
                out.append((f"accessories.{owner}", f"there is no connector or cable {owner}"))
                continue
            count = accessories.get(owner, 0) if accessories is not None else 0
            for row in sorted(rows, key=int):
                if int(row) > count:
                    many = "no accessory" if not count else f"only {count} accessories"
                    if count == 1:
                        many = "only 1 accessory"
                    out.append((f"accessories.{owner}.{row}", f"{owner} has {many}"))
        for cid in sorted(self.layout):
            if cid not in connectors:
                out.append((f"layout.{cid}", f"there is no connector {cid}"))
        return out

    def row_problems(self, connectors: Mapping[str, Collection[str]]) -> list[tuple[str, str]]:
        """The `rows` and `icd_order` that name a pin the connector does not have, as (key path,
        what is missing). A connector that is not in `connectors` is left to `dangling`."""
        out: list[tuple[str, str]] = []
        for cid, rec in sorted(self.connectors.items()):
            if cid not in connectors:
                continue
            missing = rec.rows.missing(connectors[cid]) if rec.rows is not None else []
            if missing:
                more = len(missing) - 1
                also = {0: "", 1: " (and 1 more name)"}.get(more, f" (and {more} more names)")
                if "-" in missing[0]:
                    also += " (a hyphen is part of a pin name; write a run of pins as 1:11)"
                why = f"connector {cid} has no pin {missing[0]}{also}"
                out.append((f"connectors.{cid}.rows", why))
            unknown = [p for p in rec.icd_order or () if p not in connectors[cid]]
            if unknown:
                more = len(unknown) - 1
                also = {0: "", 1: " (and 1 more name)"}.get(more, f" (and {more} more names)")
                why = f"connector {cid} has no pin {unknown[0]}{also}"
                at = rec.icd_order.index(unknown[0]) if rec.icd_order else 0
                out.append((f"connectors.{cid}.icd_order[{at}]", why))
        return out

    # ---- look-up ----------------------------------------------------------------------------
    @property
    def latest_change(self) -> Change | None:
        """The last row of the change register (the latest change), or None."""
        return self.changes[-1] if self.changes else None

    def connector(self, cid: str) -> ConnectorMeta:
        return self.connectors.get(cid, ConnectorMeta())

    def pin(self, cid: str, pin: object) -> PinMeta:
        return self.pins.get(cid, {}).get(str(pin), PinMeta())

    def wire(self, cable: str, wire_no: object) -> WireMeta:
        return self.wires.get(cable, {}).get(str(wire_no), WireMeta())

    def accessory(self, owner: str, row: object) -> AccessoryMeta:
        """The record of accessory `row` (1, 2, ...) of connector or cable `owner`."""
        return self.accessories.get(owner, {}).get(str(row), AccessoryMeta())


ROW_KEY = re.compile(r"[1-9][0-9]*")  # the row of an accessory under `accessories`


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


def meta_path_for(yaml_path: Path) -> Path:
    """`harness.yml` -> `harness.meta.yaml` next to it."""
    return yaml_path.with_name(f"{yaml_path.stem}.meta.yaml")


# ---- reading files: strict YAML, and the line and column of each error ----------------------
class StrictLoader(yaml.SafeLoader):
    """The safe YAML loader, but a key written twice in one mapping is an error (plain YAML
    keeps the last value and says nothing)."""

    def compose_mapping_node(self, anchor: Any) -> MappingNode:
        node: MappingNode = super().compose_mapping_node(anchor)
        seen: dict[tuple[str, str], Node] = {}
        for key, _ in node.value:
            if not isinstance(key, ScalarNode) or key.tag == "tag:yaml.org,2002:merge":
                continue
            first = seen.setdefault((key.tag, key.value), key)
            if first is not key:
                raise ComposerError(
                    "while reading a mapping",
                    node.start_mark,
                    f"the key {key.value} is written twice (first on line "
                    f"{first.start_mark.line + 1})",
                    key.start_mark,
                )
        return node


# the implicit tags whose pin keys YAML turns into numbers, true/false or null: two such keys that
# read as the same value (`01` and `1`) are one key of the mapping, and the last record wins
_VALUE_TAGS = frozenset(f"tag:yaml.org,2002:{t}" for t in ("int", "float", "bool", "null"))
_INT_TAG = "tag:yaml.org,2002:int"


def _key_word(value: object) -> str:
    """A key read as `value`, in the words of YAML (true, null, 1)."""
    if isinstance(value, bool):
        return "true" if value else "false"
    return "null" if value is None else str(value)


def _pin_key_error(name: str, text: str) -> str | None:
    """The error of a pin key of the sidecar `text` that YAML reads as another pin than it says
    (R158, decision D5), with the file, the line and the column; None when there is none. Two
    keys of one connector that YAML reads as the same number (`01` and `1`) lost the record of
    the first without a word, and a key such as `010` is the octal number 8 to YAML. Only the
    pin keys of a sidecar are judged: no other file stops opening for it."""
    try:
        root = yaml.compose(text, Loader=StrictLoader)  # noqa: S506 (a SafeLoader)
    except (yaml.YAMLError, RecursionError):
        return None  # said by the reader
    if not isinstance(root, MappingNode):
        return None
    pins = next((v for k, v in root.value if isinstance(k, ScalarNode) and k.value == "pins"), None)
    if not isinstance(pins, MappingNode):
        return None
    build = SafeConstructor()
    for cnode, mapping in pins.value:
        if not isinstance(cnode, ScalarNode) or not isinstance(mapping, MappingNode):
            continue
        cid = cnode.value
        seen: dict[object, ScalarNode] = {}
        for key, _ in mapping.value:
            if not isinstance(key, ScalarNode) or key.tag not in _VALUE_TAGS:
                continue
            value = build.construct_object(key)
            where = f"{name}, line {key.start_mark.line + 1}, column {key.start_mark.column + 1}"
            digits = key.value.lstrip("+-").replace("_", "")
            octal = key.tag == _INT_TAG and digits.isdigit() and digits.startswith("0")
            if octal and value != int(key.value.replace("_", ""), 10):
                return (
                    f"{where}: pins.{cid}.{key.value}: YAML reads the pin key {key.value} as "
                    f"{value} (a number with a leading 0 is an octal number). Write "
                    f"{int(digits, 10)}, or quote it as '{key.value}'."
                )
            first = seen.setdefault(value, key)
            if first is not key and first.value != key.value:
                word = _key_word(value)
                return (
                    f"{where}: pins.{cid}.{word}: the pin {word} is written twice in pins.{cid} "
                    f"(as {first.value} on line {first.start_mark.line + 1} and as {key.value}; "
                    f"YAML reads both as {word}). Keep one of the two keys and put all fields "
                    f"of the pin under it."
                )
    return None


def load_yaml(text: str) -> Any:
    """`text` read with `StrictLoader`. Raises `yaml.YAMLError` (also for a file that is nested
    too deep to read)."""
    try:
        return yaml.load(text, Loader=StrictLoader)  # noqa: S506 (a SafeLoader)
    except RecursionError:
        raise yaml.YAMLError("the file is nested too deep") from None


def _line_column(text: str, index: int) -> tuple[int, int]:
    before = text[:index]
    return before.count("\n") + 1, index - (before.rfind("\n") + 1) + 1


def read_utf8(path: Path, error: type[ValueError]) -> str:
    """The text of `path`. A file that is not UTF-8 raises `error` with the line and column of
    the first bad byte. Raises `OSError` when the file cannot be read."""
    data = Path(path).read_bytes()
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError as exc:
        good = data[: exc.start].decode("utf-8", "replace")
        line, column = _line_column(good, len(good))
        raise error(
            f"{Path(path).name}, line {line}, column {column}: the file is not UTF-8 text. "
            "Save it as UTF-8."
        ) from exc


def yaml_error(path: str | Path, exc: Exception, text: str | None = None) -> str:
    """One line for a YAML syntax error in `path`: the file, the line, the column, the problem.
    `text` gives the position of an error that has only an index (a forbidden character)."""
    mark = getattr(exc, "problem_mark", None)
    position = getattr(exc, "position", None)
    problem = getattr(exc, "problem", None) or (str(exc).splitlines() or ["syntax error"])[0]
    where = ""
    if mark is not None:
        where = f", line {mark.line + 1}, column {mark.column + 1}"
    elif text is not None and isinstance(position, int):
        where = ", line {}, column {}".format(*_line_column(text, position))
    return f"{Path(path).name}{where}: not valid YAML: {problem}"


def _walk(node: Node, rest: str, last: bool = False) -> tuple[Node, Node] | None:
    """The (key, value) nodes at the key path `rest` (`pins.J1.3`, `waivers[0].reason`); with
    `last`, of the last key of a mapping that has the name (a key written twice)."""
    if isinstance(node, MappingNode):
        for k, v in reversed(node.value) if last else node.value:
            if not isinstance(k, ScalarNode):
                continue
            name = str(k.value)
            if rest == name:
                return k, v
            if rest.startswith(name + "."):
                found = _walk(v, rest[len(name) + 1 :], last)
            elif rest.startswith(name + "["):
                found = _walk(v, rest[len(name) :], last)
            else:
                continue
            if found is not None:
                return found
    elif isinstance(node, SequenceNode):
        m = re.match(r"\[(\d+)\]\.?", rest)
        if m and int(m.group(1)) < len(node.value):
            item = node.value[int(m.group(1))]
            tail = rest[m.end() :]
            return (item, item) if not tail else _walk(item, tail, last)
    return None


def locate(
    text: str, key_path: str, *, key: bool = False, last: bool = False
) -> tuple[int, int] | None:
    """The line and column (from 1) of the value at `key_path` in the YAML `text` (of its key
    with `key=True`; of the last key of that name with `last=True`), or None when the text has
    no such path."""
    try:
        root = yaml.compose(text, Loader=StrictLoader)  # noqa: S506 (a SafeLoader)
    except (yaml.YAMLError, RecursionError):
        return None
    found = _walk(root, key_path, last) if root is not None else None
    if found is None:
        return None
    mark = (found[0] if key else found[1]).start_mark
    return mark.line + 1, mark.column + 1


def located(
    name: str, text: str | None, message: str, *, key: bool = False, last: bool = False
) -> str:
    """`message` (`<key path>: <problem>`) with the file name and, when the key path is in
    `text`, the line and column in front."""
    path = message.split(": ", 1)[0]
    pos = locate(text, path, key=key, last=last) if text is not None else None
    where = f", line {pos[0]}, column {pos[1]}" if pos else ""
    return f"{name}{where}: {message}"


def load_meta(path: Path | None) -> Meta:
    """The sidecar at `path`; an empty `Meta` when there is no file. Every error names the file,
    the line and the column, and never quotes a value of the file."""
    if path is None or not path.is_file():
        return Meta()
    return meta_from_text(path, read_utf8(path, MetaError))


def meta_from_text(path: Path, text: str) -> Meta:
    """The sidecar `path` whose text is `text` (as `load_meta` reads it), for a caller that has
    read the file already."""
    try:
        data = load_yaml(text)
    except yaml.YAMLError as exc:
        raise MetaError(yaml_error(path, exc, text)) from exc
    pin_key = _pin_key_error(path.name, text) if "pins" in text else None
    if pin_key is not None:
        raise MetaError(pin_key)
    try:
        return Meta.from_dict(data)
    except MetaError as exc:
        unknown = ": unknown " in str(exc)  # point at the key, else at the value
        twice = " is written twice in " in str(exc)  # at the second of the two keys
        raise MetaError(
            located(path.name, text, str(exc), key=unknown or twice, last=twice)
        ) from exc


def check_keys(
    meta: Meta,
    connectors: Mapping[str, Collection[str]],
    cables: Mapping[str, Collection[str]],
    path: Path | None = None,
    harness: str = "the harness",
    accessories: Mapping[str, int] | None = None,
) -> None:
    """Raise `MetaError` when a key of the sidecar names no object of the harness (see
    `Meta.dangling`). With the sidecar `path`, the message gives its line and column."""
    found = meta.dangling(connectors, cables, accessories)
    if not found:
        _check_rows(meta, connectors, path, harness)
        return
    key_path, why = found[0]
    rest = len(found) - 1
    more = {0: "", 1: " 1 more key also names nothing."}.get(
        rest, f" {rest} more keys also name nothing."
    )
    message = (
        f"{key_path}: {why} in {harness}. Remove the key from the sidecar, or add the object "
        f"to the .yml.{more}"
    )
    if path is None:
        raise MetaError(f"sidecar: {message}")
    try:
        text: str | None = Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        text = None
    raise MetaError(located(Path(path).name, text, message, key=True))


def _check_rows(
    meta: Meta, connectors: Mapping[str, Collection[str]], path: Path | None, harness: str
) -> None:
    """Raise `MetaError` when the `rows` or the `icd_order` of a connector name a pin that it
    does not have."""
    found = meta.row_problems(connectors)
    if not found:
        return
    key_path, why = found[0]
    key = "icd_order" if ".icd_order[" in key_path else "rows"
    message = (
        f"{key_path}: {why} in {harness}. Name only pins of the connector in {key}, or add the "
        "pin to the .yml."
    )
    if path is None:
        raise MetaError(f"sidecar: {message}")
    try:
        text: str | None = Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        text = None
    raise MetaError(located(Path(path).name, text, message))


def dump_meta(meta: Meta) -> str:
    return yaml.safe_dump(meta.to_dict(), sort_keys=False, allow_unicode=True, width=100)
