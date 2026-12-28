# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The whole sidecar (`Meta`: the records by object, the waivers, the changes, the layout), its
top keys, the path of the sidecar of a harness (`meta_path_for`) and its text (`dump_meta`)."""

from __future__ import annotations

import re
from collections.abc import Collection, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from hds.meta.base import MetaError, _num, _plain, _text_keys
from hds.meta.changes import Change, Waiver, read_changes
from hds.meta.records import AccessoryMeta, ConnectorMeta, HarnessMeta, PinMeta, WireMeta
from hds.newer_files import newer
from hds.pin_rows import natural_key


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
                newer(
                    f"{unknown[0]}: unknown key {unknown[0]!r}; the keys are {', '.join(TOP_KEYS)}."
                )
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


def meta_path_for(yaml_path: Path) -> Path:
    """`harness.yml` -> `harness.meta.yaml` next to it."""
    return yaml_path.with_name(f"{yaml_path.stem}.meta.yaml")


def dump_meta(meta: Meta) -> str:
    return yaml.safe_dump(meta.to_dict(), sort_keys=False, allow_unicode=True, width=100)
