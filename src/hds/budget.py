# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The mass and length budget of a harness (roadmap R21), from the WireViz harness, the sidecar and
the reviewed `config/parts.json`:

    budget = harness_budget(load_harness("W001.yml"))
    budget.total_g, budget.missing  # the mass of the lines that have one; the lines without

The lengths come from WireViz (each cable has one length, in its own unit), the parts from the
sidecar (`part_id` of a connector, of each wire and of each accessory, `contact_part` of a pin)
and the masses from
the parts: `mass_g` (the mass of one piece) and `mass_g_per_m` (the mass of one metre of the
wire). Every cable counts all its wires (`wirecount`, also the wires that no connection uses: they
are in the cable) and its shield, each over the length of the cable.

- *Length per gauge*: the wires of each gauge (as WireViz holds it, `20 AWG`), their count and
  their length added up, in mm.
- *Length per cable*: each cable, its wire count, its length and the length of all its wires.
- *Mass*: one line per connector (a solder joint is not a part and is left out; a splice is a
  part), one per contact part (the pins that name it, counted), one per cable and wire part (its
  wires, counted, and their length) and one per shield. The mass of a line is the count times
  `mass_g`, or the length in metres times `mass_g_per_m`, with exact decimals. Then one line per
  accessory of a connector or a cable (the WireViz `additional_components`: backshells,
  sleeving, ties, labels; roadmap R146) with the part of its sidecar record
  (`accessories.<owner>.<row>.part_id`): an accessory is a length when its multiplier is
  `length` or `total_length` (the length of the cable, times its wires) or its unit is mm, cm,
  m, km, in or ft, and its mass is that length times `mass_g_per_m`; else it is pieces, and its
  mass is its BOM quantity (`qty` times the multiplier, as WireViz counts it) times `mass_g`.

Nothing is invented (rule 5): a line without a part, without a mass of its part, or without a
length has no mass, says why, and counts in `missing`; the total is then the total of the lines
that have a mass, marked incomplete. A length in mm, cm, m, km, in or ft is turned into mm with
the exact factors of `hds.drc.numbers.METRES` (1 in = 25.4 mm, 1 ft = 304.8 mm by definition),
the same table that the rule voltage-drop reads (VAL1-11); a length in another unit (WireViz
allows any text) is not added up. The jacket of a cable belongs in the
`mass_g_per_m` of the cable part; what is neither a part nor an accessory (potting that is not
listed as one, the `additional_bom_items` of the harness) is not counted, and the plan says so.

This module reads; it writes nothing. The plan (`hds.ods`) and `drc --project`
(`hds.project_status`) show it."""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal

from hds.adapter import AccessoryView, CableView, ConnectorView, HarnessView
from hds.config import PART_MASS_KEYS, reviewed_parts
from hds.pin_rows import natural_key

# parts.json: the mass of one piece, and of one metre of the wire, in g
MASS_KEY, MASS_PER_M_KEY = PART_MASS_KEYS
# mm per length unit, exactly, by definition: the units and factors of the rule voltage-drop
# (`hds.drc.numbers.METRES`, VAL1-11; a test keeps the two the same)
MM_PER_UNIT = {
    "mm": Decimal(1),
    "cm": Decimal(10),
    "m": Decimal(1000),
    "km": Decimal(1000000),
    "in": Decimal("25.4"),
    "ft": Decimal("304.8"),
}
UNITS_TEXT = "mm, cm, m, km, in or ft"
SHIELD = "s"  # the wire number of the shield of a cable (WireViz, sidecar)

# The kinds of a mass line, in the order of the plan.
CONNECTOR, CONTACT, WIRE, SHIELD_LINE = "connector", "contact", "wire", "shield"
ACCESSORY = "accessory"  # a WireViz additional_component of a connector or a cable (R146)
# the multipliers of a cable accessory that make it a length (WireViz `CableMultiplier`)
LENGTH_MULTIPLIERS = ("length", "total_length")
# why an accessory whose part gives only the other mass has none (by the key it needs)
ACCESSORY_HINTS = {
    MASS_KEY: "it gives mass_g_per_m: the accessory is counted in pieces; give it the unit mm, "
    "cm, m, km, in or ft to count its length",
    MASS_PER_M_KEY: "it gives mass_g: the accessory is counted by its length; give it no length "
    "unit and no length multiplier to count it in pieces",
}
NOT_COUNTED = (
    "Each accessory of a connector or a cable counts with the part_id of its row in the sidecar: "
    "its length (unit mm, cm, m, km, in or ft, or multiplier length) times mass_g_per_m, else its "
    "BOM quantity times mass_g. The jacket of a cable belongs in the mass_g_per_m of the cable "
    "part. Not counted: anything that is neither a part nor an accessory (potting that is not "
    "listed as one, the additional_bom_items of the harness)."
)


@dataclass(frozen=True)
class LengthLine:
    """The wires of one gauge (`kind` "gauge") or one cable (`kind` "cable"). `cable_mm` is the
    length of the cable (cable lines only); `wires_mm` the length of all its wires; either is None
    when a cable has no length in mm, cm, m, km, in or ft (`missing` names how many wires)."""

    kind: str
    name: str | None  # the gauge (None: not given) or the cable
    wires: int
    wires_mm: Decimal | None
    missing: int = 0
    cable_mm: Decimal | None = None


@dataclass(frozen=True)
class MassLine:
    """One line of the mass budget. `per_unit` is `mass_g` (pieces) or `mass_g_per_m` (wires);
    `mass_g` is None when it cannot be worked out, and `note` says why."""

    kind: str  # CONNECTOR, CONTACT, WIRE, SHIELD_LINE or ACCESSORY
    # J1; the connectors of the contacts (J1, J2); the cable W1; the shield W1:s; the
    # accessory `J1 accessory 2: Heat shrink`
    item: str
    part: str | None
    # pieces, or wires; of an accessory its BOM quantity (qty times the multiplier)
    count: int | Decimal
    length_mm: Decimal | None  # wires, shields, length accessories: their length; else None
    per_unit: Decimal | None
    mass_g: Decimal | None
    note: str = ""

    per_metre: bool = False  # an accessory counted by its length (`mass_g_per_m`)

    @property
    def unit(self) -> str:
        """The unit of `per_unit`: g for a piece, g/m for a wire or a length accessory."""
        return "g/m" if self.kind in (WIRE, SHIELD_LINE) or self.per_metre else "g"


@dataclass(frozen=True)
class Budget:
    gauges: tuple[LengthLine, ...]
    cables: tuple[LengthLine, ...]
    masses: tuple[MassLine, ...]

    @property
    def total_g(self) -> Decimal:
        """The mass of the lines that have one, in g."""
        return sum((m.mass_g for m in self.masses if m.mass_g is not None), Decimal(0))

    @property
    def missing(self) -> int:
        """The count of the mass lines without a mass."""
        return sum(m.mass_g is None for m in self.masses)

    @property
    def complete(self) -> bool:
        return self.missing == 0


# ---- numbers ------------------------------------------------------------------------------------


def decimal(value: object) -> Decimal | None:
    """A number of a file as the decimal that was written (`0.1` is 0.1); None for anything else
    (a bool, a text, a number below 0 or not finite)."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    d = Decimal(repr(value)) if isinstance(value, float) else Decimal(value)
    return d if d.is_finite() and d >= 0 else None


def number_text(value: Decimal) -> str:
    """A decimal as plain text, with no exponent and no zeros at the end (`12.5`, `1500`)."""
    t = format(value, "f")
    return t.rstrip("0").rstrip(".") if "." in t else t


def mass_text(total: Decimal, missing: int) -> str:
    """The mass of a harness or a project in one cell: `120.5`, `at least 120.5 (3 lines without
    a mass)`, or `to fill in (5 lines without a mass)` when no line has one."""
    if not missing:
        return number_text(total)
    lines = f"{missing} line{'' if missing == 1 else 's'} without a mass"
    if total == 0:
        return f"to fill in ({lines})"
    return f"at least {number_text(total)} ({lines})"


def cable_mm(c: CableView) -> Decimal | None:
    """The length of the cable in mm, exactly; None without a length (0 or less) or in a unit
    other than mm, cm, m, km, in or ft."""
    per = MM_PER_UNIT.get((c.length_unit or "").strip())
    if c.length <= 0 or per is None:
        return None
    return Decimal(repr(round(c.length, 9))) * per


def _no_length(c: CableView) -> str:
    if c.length <= 0:
        return f"the cable {c.id} has no length"
    return f"the length unit of {c.id} ({c.length_unit or 'none'}) is not {UNITS_TEXT}"


def gauge_text(c: CableView) -> str | None:
    """The gauge of a cable as the plan shows it (`20 AWG`, `0.5 mm2`); None when not given."""
    if not c.gauge:
        return None
    return f"{c.gauge} {c.gauge_unit}" if c.gauge_unit else c.gauge


def gauge_key(c: CableView) -> tuple[str, float, tuple[object, ...]]:
    """The order of the gauges: by unit, then by the number of the gauge (`0.25 mm2` before
    `0.5 mm2`), a gauge that is not a plain number after the others of its unit."""
    try:
        value = float(c.gauge or "")
    except ValueError:
        value = math.inf
    return ((c.gauge_unit or "").casefold(), value if math.isfinite(value) else math.inf,
            natural_key(c.gauge or ""))  # fmt: skip


# ---- the budget ---------------------------------------------------------------------------------


class _Parts:
    """The reviewed parts and why a mass is missing."""

    def __init__(self, view: HarnessView) -> None:
        f = view.config.file("parts")
        self.parts = reviewed_parts(view.config)
        if not f.present:
            self.problem = "config/parts.json does not exist"
        elif f.placeholder:
            self.problem = f"{f.label} is a placeholder (not reviewed by a person yet)"
        else:
            self.problem = ""

    def mass(self, part: str | None, key: str, what: str) -> tuple[Decimal | None, str]:
        """(the mass `key` of `part`, "") or (None, why not)."""
        if not part:
            return None, f"no part_id of the {what} in the sidecar"
        if self.problem:
            return None, self.problem
        rec = self.parts.get(part)
        if rec is None:
            return None, f"{part} is not in config/parts.json"
        value = decimal(rec.get(key))
        if value is None:
            return None, f"config/parts.json gives no {key} for {part}"
        return value, ""

    def accessory_mass(self, part: str | None, key: str) -> tuple[Decimal | None, str]:
        """`mass` of an accessory; when its part gives only the other mass, the note says how
        the accessory is counted and what to change (HF: a sleeving typed without a unit)."""
        value, note = self.mass(part, key, ACCESSORY)
        other = MASS_KEY if key == MASS_PER_M_KEY else MASS_PER_M_KEY
        if value is None and part and not self.problem and part in self.parts:
            if decimal(self.parts[part].get(other)) is not None:
                note += f" ({ACCESSORY_HINTS[key]})"
        return value, note


def _pieces(kind: str, item: str, part: str | None, count: int, parts: _Parts) -> MassLine:
    per, note = parts.mass(part, MASS_KEY, "contact" if kind == CONTACT else kind)
    mass = None if per is None else per * count
    return MassLine(kind, item, part, count, None, per, mass, note)


def _run(
    kind: str, item: str, part: str | None, count: int, c: CableView, parts: _Parts
) -> MassLine:
    per, note = parts.mass(part, MASS_PER_M_KEY, kind)
    mm = cable_mm(c)
    length = None if mm is None else mm * count
    if per is not None and length is None:
        note = _no_length(c)
    mass = None if per is None or length is None else per * length / 1000
    return MassLine(kind, item, part, count, length, per, mass, note)


def _connector_lines(connectors: list[ConnectorView], parts: _Parts) -> list[MassLine]:
    out = []
    for c in connectors:
        if not c.is_joint:  # a solder joint is the wires themselves: no part
            out.append(_pieces(CONNECTOR, c.id, c.meta.part_id, 1, parts))
    return out


def _contact_lines(connectors: list[ConnectorView], parts: _Parts) -> list[MassLine]:
    pins: dict[str, int] = defaultdict(int)
    where: dict[str, list[str]] = defaultdict(list)
    for c in connectors:
        for p in c.pins:
            part = c.pin(p).contact_part
            if part:
                pins[part] += 1
                if c.id not in where[part]:
                    where[part].append(c.id)
    return [
        _pieces(CONTACT, ", ".join(where[part]), part, pins[part], parts)
        for part in sorted(pins, key=natural_key)
    ]


def _cable_lines(view: HarnessView, c: CableView, parts: _Parts) -> list[MassLine]:
    by_part: dict[str | None, int] = defaultdict(int)
    for n in range(1, c.wirecount + 1):
        by_part[view.meta.wire(c.id, n).part_id] += 1
    order = sorted((p for p in by_part if p is not None), key=natural_key)
    out = [_run(WIRE, c.id, p, by_part[p], c, parts) for p in order]
    if None in by_part:
        out.append(_run(WIRE, c.id, None, by_part[None], c, parts))
    if c.shield:
        part = view.meta.wire(c.id, SHIELD).part_id
        out.append(_run(SHIELD_LINE, f"{c.id}:{SHIELD}", part, 1, c, parts))
    return out


def _exact(value: float) -> Decimal:
    """A number of WireViz (a float or an int) as the decimal that was written."""
    return Decimal(repr(value)) if isinstance(value, float) else Decimal(value)


def _accessory_line(a: AccessoryView, cables: dict[str, CableView], parts: _Parts) -> MassLine:
    qty = _exact(round(a.qty, 9))
    count = qty * _exact(round(a.multiplier_value, 9))  # the BOM quantity, exactly
    count = count.to_integral_value() if count == count.to_integral_value() else count.normalize()
    part = a.meta.part_id
    unit = (a.unit or "").strip()
    cable = cables.get(a.owner) if a.owner_kind == "cable" else None
    if a.multiplier in LENGTH_MULTIPLIERS and cable is not None:
        per, note = parts.accessory_mass(part, MASS_PER_M_KEY)
        mm = cable_mm(cable)
        wires = cable.wirecount if a.multiplier == "total_length" else 1
        length = None if mm is None else qty * mm * wires
        if per is not None and length is None:
            note = _no_length(cable)
    elif unit in MM_PER_UNIT:
        per, note = parts.accessory_mass(part, MASS_PER_M_KEY)
        length = count * MM_PER_UNIT[unit]
    else:
        per, note = parts.accessory_mass(part, MASS_KEY)
        mass = None if per is None else per * count
        return MassLine(ACCESSORY, a.name, part, count, None, per, mass, note)
    mass = None if per is None or length is None else per * length / 1000
    return MassLine(ACCESSORY, a.name, part, count, length, per, mass, note, per_metre=True)


def harness_budget(view: HarnessView) -> Budget:
    """The budget of one harness (see the module)."""
    parts = _Parts(view)
    connectors = sorted(view.connectors(), key=lambda x: natural_key(x.id))
    cables = sorted(view.cables(), key=lambda x: natural_key(x.id))
    per_gauge: dict[str | None, list[CableView]] = defaultdict(list)
    cable_lines = []
    for c in sorted(cables, key=gauge_key):
        per_gauge[gauge_text(c)].append(c)
    for c in cables:
        mm = cable_mm(c)
        wires = None if mm is None else mm * c.wirecount
        missing = c.wirecount if mm is None else 0
        cable_lines.append(LengthLine("cable", c.id, c.wirecount, wires, missing, mm))
    gauge_lines = []
    names = [g for g in per_gauge if g is not None]  # in the order of `gauge_key`
    for g in [*names, *([None] if None in per_gauge else [])]:
        group = per_gauge[g]
        lengths = [cable_mm(c) for c in group]
        missing = sum(c.wirecount for c, mm in zip(group, lengths, strict=True) if mm is None)
        known = [mm * c.wirecount for c, mm in zip(group, lengths, strict=True) if mm is not None]
        total = None if missing else sum(known, Decimal(0))
        gauge_lines.append(LengthLine("gauge", g, sum(c.wirecount for c in group), total, missing))
    masses = [*_connector_lines(connectors, parts), *_contact_lines(connectors, parts)]
    for c in cables:
        masses += _cable_lines(view, c, parts)
    by_id = {c.id: c for c in cables}
    accessories = view.accessories()
    order = {"connector": 0, "cable": 1}
    accessories.sort(key=lambda a: (order[a.owner_kind], natural_key(a.owner), a.row))
    masses += [_accessory_line(a, by_id, parts) for a in accessories]
    return Budget(tuple(gauge_lines), tuple(cable_lines), tuple(masses))


__all__ = [
    "ACCESSORY",
    "MASS_KEY",
    "MASS_PER_M_KEY",
    "NOT_COUNTED",
    "Budget",
    "LengthLine",
    "MassLine",
    "harness_budget",
    "mass_text",
    "number_text",
]
