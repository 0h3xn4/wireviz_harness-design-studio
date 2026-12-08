# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The optional sidecar `<harness>.meta.yaml`: engineering data that WireViz does not hold.

The schema is strict: an unknown key or a value of the wrong kind is an error with its path.
Every field is optional. A missing value is never replaced by a default; the rules list it as
`not checked`, and the harness plan writes `to fill in`.

    connectors:
      J1: {mates_device: OBC, mates_connector: J5, icd_doc: ICD-001, icd_version: "2",
           icd_link: "ICD-001.pdf", depth_mm: 12.5, length_to: rear, part_id: CONN-001,
           max_mating_cycles: 50, manufacturer: "EXAMPLE"}
    pins:
      J1:
        "1": {direction: out, level: 28V, current_a: 1.5, role: power, termination: crimp,
              contact_part: C-01, function: "Main power"}
    wires:
      W1:
        "1": {part_id: WIRE-001, strip_a_mm: 5, strip_b_mm: 5, shield_end_a: grounded,
              shield_end_b: floating, shield_pin_a: "4", shield_pin_b: null,
              twisted_group: TP1, label: "W1-1", note: ""}
    waivers:
      - {rule_id: wire-direction, target: "W1:1", reason: "Bench test only"}
    layout:
      J1: {x: 0, y: 0}
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import Any, ClassVar

import yaml


class MetaError(ValueError):
    """A sidecar file breaks the schema. The message names the path of the bad value."""


DIRECTIONS = ("in", "out", "bidir")
LENGTH_TO = ("rear", "face")
TERMINATIONS = ("crimp", "solder")


def _num(path: str, v: object) -> float:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise MetaError(f"{path}: give a number, not {v!r}.")
    return float(v)


def _text(path: str, v: object) -> str:
    if isinstance(v, bool) or not isinstance(v, (str, int, float)):
        raise MetaError(f"{path}: give a text, not {v!r}.")
    return str(v)


def _choice(choices: tuple[str, ...]) -> Any:
    def check(path: str, v: object) -> str:
        if v not in choices:
            raise MetaError(f"{path}: give one of {', '.join(choices)}, not {v!r}.")
        return str(v)

    return check


def _int(path: str, v: object) -> int:
    if isinstance(v, bool) or not isinstance(v, int) or v < 0:
        raise MetaError(f"{path}: give a whole number of 0 or more, not {v!r}.")
    return v


class _Record:
    """A flat record of optional typed fields, read strictly from a mapping."""

    CHECKS: ClassVar[dict[str, Any]] = {}

    @classmethod
    def read(cls, path: str, raw: object) -> Any:
        if raw is None:
            raw = {}
        if not isinstance(raw, Mapping):
            raise MetaError(f"{path}: give a mapping of fields.")
        unknown = sorted(set(raw) - set(cls.CHECKS))
        if unknown:
            raise MetaError(
                f"{path}: unknown field {unknown[0]!r}; the fields are {', '.join(cls.CHECKS)}."
            )
        values = {
            k: (None if v is None else cls.CHECKS[k](f"{path}.{k}", v)) for k, v in raw.items()
        }
        return cls(**values)

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for f in fields(self):  # type: ignore[arg-type]
            v = getattr(self, f.name)
            if v is not None:
                out[f.name] = int(v) if isinstance(v, float) and v.is_integer() else v
        return out


@dataclass(frozen=True)
class ConnectorMeta(_Record):
    mates_device: str | None = None
    mates_connector: str | None = None
    icd_doc: str | None = None
    icd_version: str | None = None
    icd_link: str | None = None
    depth_mm: float | None = None
    length_to: str | None = None
    part_id: str | None = None
    max_mating_cycles: int | None = None
    manufacturer: str | None = None

    CHECKS: ClassVar[dict[str, Any]] = {
        "mates_device": _text,
        "mates_connector": _text,
        "icd_doc": _text,
        "icd_version": _text,
        "icd_link": _text,
        "depth_mm": _num,
        "length_to": _choice(LENGTH_TO),
        "part_id": _text,
        "max_mating_cycles": _int,
        "manufacturer": _text,
    }


@dataclass(frozen=True)
class PinMeta(_Record):
    direction: str | None = None
    level: str | None = None
    current_a: float | None = None
    role: str | None = None
    termination: str | None = None
    contact_part: str | None = None
    function: str | None = None

    CHECKS: ClassVar[dict[str, Any]] = {
        "direction": _choice(DIRECTIONS),
        "level": _text,
        "current_a": _num,
        "role": _text,
        "termination": _choice(TERMINATIONS),
        "contact_part": _text,
        "function": _text,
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

    CHECKS: ClassVar[dict[str, Any]] = {
        "part_id": _text,
        "strip_a_mm": _num,
        "strip_b_mm": _num,
        "shield_end_a": _text,
        "shield_end_b": _text,
        "shield_pin_a": _text,
        "shield_pin_b": _text,
        "twisted_group": _text,
        "label": _text,
        "note": _text,
    }


@dataclass(frozen=True)
class Waiver:
    rule_id: str
    target: str
    reason: str

    @classmethod
    def read(cls, path: str, raw: object) -> Waiver:
        if not isinstance(raw, Mapping) or set(raw) != {"rule_id", "target", "reason"}:
            raise MetaError(f"{path}: a waiver has exactly rule_id, target and reason.")
        rule_id = _text(f"{path}.rule_id", raw["rule_id"]).strip()
        target = _text(f"{path}.target", raw["target"]).strip()
        reason = _text(f"{path}.reason", raw["reason"]).strip() if raw["reason"] else ""
        if not rule_id or not target:
            raise MetaError(f"{path}: a waiver names a rule and a target.")
        if not reason:
            raise MetaError(f"{path}: a waiver needs a written reason.")
        return cls(rule_id, target, reason)

    def to_dict(self) -> dict[str, str]:
        return {"rule_id": self.rule_id, "target": self.target, "reason": self.reason}


@dataclass(frozen=True)
class Point:
    x: float
    y: float


TOP_KEYS = ("connectors", "pins", "wires", "waivers", "layout")


@dataclass
class Meta:
    """The whole sidecar. Keys of `pins` and `wires` are text (`"1"`, `"A3"`), whatever the YAML
    wrote, so that pin 1 and pin "1" are the same pin."""

    connectors: dict[str, ConnectorMeta] = field(default_factory=dict)
    pins: dict[str, dict[str, PinMeta]] = field(default_factory=dict)
    wires: dict[str, dict[str, WireMeta]] = field(default_factory=dict)
    waivers: list[Waiver] = field(default_factory=list)
    layout: dict[str, Point] = field(default_factory=dict)

    # ---- reading ----------------------------------------------------------------------------
    @classmethod
    def from_dict(cls, raw: object) -> Meta:
        if raw is None:
            return cls()
        if not isinstance(raw, Mapping):
            raise MetaError("meta: the file holds a mapping at the top.")
        unknown = sorted(set(raw) - set(TOP_KEYS))
        if unknown:
            raise MetaError(
                f"meta: unknown key {unknown[0]!r}; the keys are {', '.join(TOP_KEYS)}."
            )
        m = cls()
        for cid, rec in _mapping("connectors", raw.get("connectors")).items():
            m.connectors[str(cid)] = ConnectorMeta.read(f"connectors.{cid}", rec)
        for cid, pins in _mapping("pins", raw.get("pins")).items():
            m.pins[str(cid)] = {
                str(p): PinMeta.read(f"pins.{cid}.{p}", rec)
                for p, rec in _mapping(f"pins.{cid}", pins).items()
            }
        for cab, wires in _mapping("wires", raw.get("wires")).items():
            m.wires[str(cab)] = {
                str(w): WireMeta.read(f"wires.{cab}.{w}", rec)
                for w, rec in _mapping(f"wires.{cab}", wires).items()
            }
        waivers = raw.get("waivers") or []
        if not isinstance(waivers, list):
            raise MetaError("waivers: give a list.")
        m.waivers = [Waiver.read(f"waivers[{i}]", w) for i, w in enumerate(waivers)]
        for cid, pos in _mapping("layout", raw.get("layout")).items():
            if not isinstance(pos, Mapping) or set(pos) != {"x", "y"}:
                raise MetaError(f"layout.{cid}: give x and y.")
            m.layout[str(cid)] = Point(
                _num(f"layout.{cid}.x", pos["x"]), _num(f"layout.{cid}.y", pos["y"])
            )
        return m

    # ---- writing ----------------------------------------------------------------------------
    def to_dict(self) -> dict[str, Any]:
        """Only what holds a value, in a stable order (keys sorted)."""
        out: dict[str, Any] = {}
        conns = {k: v.to_dict() for k, v in sorted(self.connectors.items()) if v.to_dict()}
        if conns:
            out["connectors"] = conns
        pins = {
            c: {p: r.to_dict() for p, r in sorted(ps.items(), key=_natural) if r.to_dict()}
            for c, ps in sorted(self.pins.items())
        }
        pins = {c: ps for c, ps in pins.items() if ps}
        if pins:
            out["pins"] = pins
        wires = {
            c: {w: r.to_dict() for w, r in sorted(ws.items(), key=_natural) if r.to_dict()}
            for c, ws in sorted(self.wires.items())
        }
        wires = {c: ws for c, ws in wires.items() if ws}
        if wires:
            out["wires"] = wires
        if self.waivers:
            out["waivers"] = [w.to_dict() for w in self.waivers]
        if self.layout:
            out["layout"] = {
                k: {"x": _plain(p.x), "y": _plain(p.y)} for k, p in sorted(self.layout.items())
            }
        return out

    def is_empty(self) -> bool:
        return not self.to_dict()

    # ---- look-up ----------------------------------------------------------------------------
    def connector(self, cid: str) -> ConnectorMeta:
        return self.connectors.get(cid, ConnectorMeta())

    def pin(self, cid: str, pin: object) -> PinMeta:
        return self.pins.get(cid, {}).get(str(pin), PinMeta())

    def wire(self, cable: str, wire_no: object) -> WireMeta:
        return self.wires.get(cable, {}).get(str(wire_no), WireMeta())


def _mapping(path: str, v: object) -> Mapping[Any, Any]:
    if v is None:
        return {}
    if not isinstance(v, Mapping):
        raise MetaError(f"{path}: give a mapping.")
    return v


def _plain(v: float) -> float | int:
    return int(v) if float(v).is_integer() else v


def _natural(item: tuple[str, object]) -> tuple[int, int | str]:
    k = item[0]
    return (0, int(k)) if k.isdigit() else (1, k)


def meta_path_for(yaml_path: Path) -> Path:
    """`harness.yml` -> `harness.meta.yaml` next to it."""
    return yaml_path.with_name(f"{yaml_path.stem}.meta.yaml")


def yaml_error(path: str | Path, exc: Exception) -> str:
    """One line for a YAML syntax error in `path`: the file, the line, the column, the problem."""
    mark = getattr(exc, "problem_mark", None)
    problem = getattr(exc, "problem", None) or (str(exc).splitlines() or ["syntax error"])[0]
    where = f", line {mark.line + 1}, column {mark.column + 1}" if mark is not None else ""
    return f"{Path(path).name}{where}: not valid YAML: {problem}"


def load_meta(path: Path | None) -> Meta:
    """The sidecar at `path`; an empty `Meta` when there is no file."""
    if path is None or not path.is_file():
        return Meta()
    with path.open(encoding="utf-8") as fh:
        try:
            data = yaml.safe_load(fh)
        except yaml.YAMLError as exc:
            raise MetaError(yaml_error(path, exc)) from exc
    return Meta.from_dict(data)


def dump_meta(meta: Meta) -> str:
    return yaml.safe_dump(meta.to_dict(), sort_keys=False, allow_unicode=True, width=100)
