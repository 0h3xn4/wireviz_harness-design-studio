# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The parts list of a project: the WireViz BOM rows of all harnesses of a folder, added up per
part number (roadmap R99, which takes over R89). `wires --project DIR --parts FILE` writes it
and the project report has it as the sheet *Parts*.

The rows are those that WireViz makes for each harness (`Harness.bom()`, read through
`hds.adapter`), never made a second way. A row is one part: its manufacturer part number
(`mpn`), else its own part number (`pn`, the part ID that a pick writes, R98), else the
description as WireViz writes it ("Connector, D-Sub, 9 pins"); and its unit. The quantity and
the unit are WireViz's (pieces, metres). A part with two units in the project is two rows. A
cable whose length is missing adds 0 m: its harness is named under *Length missing* and the
quantity reads `at least` (human factors: too little wire is ordered). No spare factor and no
rounding to pack sizes: the list holds what the harnesses hold (rule 5).

*Generic* says `yes` for a part that the reviewed `parts.json` of the project marks generic (R98):
by its part ID (WireViz `pn` or the sidecar `part_id` of a connector of the row) or by its part
number.

A row that WireViz gives no part number takes the sidecar part (R104 TPL-11, `side_parts`): a
cable whose wires all have one sidecar `part_id` is listed by that part (and *Generic* by it); a
solder joint is listed by its sleeve part (its sidecar `part_id`), and a joint without one is
left out with a note, never listed as an n-pin connector.

With `model`, only the harnesses of that kind and those without a kind count.

    parts = read_parts(folder, model="FM")
    write_parts(parts, "parts.ods")"""

from __future__ import annotations

import csv
import io
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from hds.adapter import HarnessView, config_for
from hds.config import ConfigError, reviewed_parts
from hds.connection_list import load_views, same_unit
from hds.drc.parts import generic_numbers
from hds.files import atomic_write, atomic_write_bytes
from hds.ods import Sheet, table_sheet, tables_ods

SHEET = "Parts"
COLUMNS = (
    "Part number",
    "Kind",
    "Description",
    "Manufacturer",
    "Qty",
    "Unit",
    "Harnesses",
    "Harness kinds",
    "Length missing",
    "Generic",
)
WIDTHS = (38.0, 20.0, 60.0, 30.0, 18.0, 12.0, 60.0, 26.0, 30.0, 16.0)  # mm
SUFFIXES = (".ods", ".csv", ".json")
KINDS = ("Connector", "Cable", "Wire")  # the first word of a WireViz BOM row; else "Item"
NO_KIND = "no kind"
YES = "yes"


class PartsError(ValueError):
    """The parts list cannot be made or written; the text says why."""


@dataclass
class PartRow:
    """One part of the project (see the module text)."""

    part: str  # mpn, else pn, else the WireViz description
    unit: str
    kind: str
    description: str
    manufacturer: str = ""
    mpn: str = ""
    pn: str = ""
    by_harness: dict[str, float] = field(default_factory=dict)  # harness -> qty
    harness_kinds: list[str] = field(default_factory=list)
    length_missing: list[str] = field(default_factory=list)
    generic: bool = False

    @property
    def qty(self) -> float:
        return sum(self.by_harness.values())

    def qty_text(self) -> str:
        text = _number(self.qty)
        return f"at least {text}" if self.length_missing else text

    def cells(self) -> tuple[str, ...]:
        where = ", ".join(f"{h} ({_number(q)})" for h, q in self.by_harness.items())
        return (
            self.part,
            self.kind,
            self.description,
            self.manufacturer,
            self.qty_text(),
            self.unit,
            where,
            ", ".join(self.harness_kinds),
            ", ".join(self.length_missing),
            YES if self.generic else "",
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "part": self.part,
            "kind": self.kind,
            "description": self.description,
            "manufacturer": self.manufacturer or None,
            "mpn": self.mpn or None,
            "pn": self.pn or None,
            "qty": self.qty,
            "at_least": bool(self.length_missing),
            "unit": self.unit or None,
            "harnesses": {h: q for h, q in self.by_harness.items()},
            "harness_kinds": list(self.harness_kinds),
            "length_missing": list(self.length_missing),
            "generic": self.generic,
        }


@dataclass
class ProjectParts:
    """The parts list of `folder` (`model`: the kind that was asked for, or None for all)."""

    folder: Path
    rows: list[PartRow] = field(default_factory=list)
    harnesses: list[str] = field(default_factory=list)  # the harnesses that were counted
    model: str | None = None
    notes: list[str] = field(default_factory=list)  # a parts.json that could not be read

    def two_units(self) -> list[str]:
        """The parts that are two rows because the harnesses give them in two units."""
        seen: dict[str, int] = {}
        for r in self.rows:
            seen[r.part] = seen.get(r.part, 0) + 1
        return [p for p, n in seen.items() if n > 1]

    def summary(self) -> str:
        generic = sum(r.generic for r in self.rows)
        text = (
            f"{len(self.rows)} part numbers in {len(self.harnesses)} harnesses; {generic} generic"
        )
        missing = sorted({h for r in self.rows for h in r.length_missing})
        if missing:
            text += f"; length missing in {', '.join(missing)} (quantities say 'at least')"
        two = self.two_units()
        if two:
            text += f"; in two units, kept as two rows: {', '.join(two)}"
        if self.model is not None:
            text += f" (kind {self.model} and the harnesses without a kind)"
        return text

    def table(self) -> list[tuple[str, ...]]:
        return [r.cells() for r in self.rows]

    def sheet(self, title: str) -> Sheet:
        return table_sheet(title, SHEET, COLUMNS, self.table(), WIDTHS)

    def csv(self) -> str:
        buf = io.StringIO()
        w = csv.writer(buf, lineterminator="\n")
        w.writerow(COLUMNS)
        w.writerows(self.table())
        return buf.getvalue()

    def json(self) -> str:
        data = {
            "folder": self.folder.resolve().name,
            "model": self.model,
            "harnesses": self.harnesses,
            "parts": [r.to_dict() for r in self.rows],
        }
        return json.dumps(data, indent=2, ensure_ascii=False) + "\n"

    def ods(self) -> bytes:
        title = f"Parts of {self.folder.resolve().name}"
        return tables_ods(title, (self.sheet(title),))


def _number(v: float) -> str:
    return str(int(v)) if float(v).is_integer() else f"{v:.3f}".rstrip("0").rstrip(".")


def _text(v: object) -> str:
    if v is None:
        return ""
    if isinstance(v, list):
        return ", ".join(str(x) for x in v if x not in (None, ""))
    return str(v).strip()


def _kind(description: str) -> str:
    first = description.split(",", 1)[0].strip()
    return first if first in KINDS else "Item"


def project_config_dir(folder: Path) -> Path | None:
    """The config folder of a project, as the project commands find it: `config/` in it."""
    path = folder / "config"
    return path if path.is_dir() else None


def harness_parts(
    view: HarnessView, config_dir: Path | None
) -> tuple[dict[str, dict[str, Any]], str]:
    """The reviewed parts of the config of the harness (its kind folder), and a note when the
    config cannot be read (then no part counts as generic)."""
    try:
        return reviewed_parts(config_for(config_dir, view.meta)), ""
    except (ConfigError, OSError) as exc:
        return {}, f"{view.name}: the parts list cannot be read ({exc}); Generic is not checked"


def _entry_generic(
    entry: Mapping[str, Any], view: HarnessView, ids: set[str], numbers: set[str]
) -> bool:
    if _text(entry.get("pn")) in ids or _text(entry.get("mpn")) in numbers:
        return True
    names = entry.get("designators") or []
    for name in names if isinstance(names, list) else [names]:
        if name in view.harness.connectors and view.meta.connector(str(name)).part_id in ids:
            return True
    return False


def _names(entry: Mapping[str, Any]) -> list[str]:
    names = entry.get("designators") or []
    return [str(n) for n in (names if isinstance(names, list) else [names])]


def side_parts(entry: Mapping[str, Any], view: HarnessView) -> dict[str | None, float] | None:
    """The sidecar parts of a BOM row that WireViz gives no part number (R104 TPL-11): per part,
    the quantity of the row that it holds. A cable (not a bundle, whose rows are per wire) whose
    wires all have one sidecar `part_id` holds its length under that part; a solder joint holds 1
    under its sleeve part (its sidecar `part_id`). None under None: the rest of the row (no part,
    or wires of different parts). Returns None for a row that is no such cable or joint row (it
    stays as WireViz gives it); `bare_joints` names the joints without a sleeve part."""
    names = _names(entry)
    if not names or _text(entry.get("mpn")) or _text(entry.get("pn")):
        return None
    kind = _kind(_text(entry.get("description")))
    connectors, cables = view.harness.connectors, view.harness.cables
    out: dict[str | None, float] = {}
    if kind == "Connector" and all(
        n in connectors and view.meta.connector(n).joint for n in names
    ):
        for n in names:
            pid = view.meta.connector(n).part_id
            out[pid] = out.get(pid, 0.0) + 1.0
        return out
    if kind == "Cable" and all(n in cables and cables[n].category != "bundle" for n in names):
        for n in names:
            ids = {view.meta.wire(n, w).part_id for w in range(1, cables[n].wirecount + 1)}
            pid = ids.pop() if len(ids) == 1 else None
            out[pid] = out.get(pid, 0.0) + float(cables[n].length or 0)
        return out
    return None


def bare_joints(entry: Mapping[str, Any], view: HarnessView) -> list[str]:
    """The joints of a BOM row of joints that have no sleeve part (sidecar `part_id`)."""
    return [
        n
        for n in _names(entry)
        if n in view.harness.connectors
        and view.meta.connector(n).joint
        and view.meta.connector(n).part_id is None
    ]


def parts_of(
    folder: str | Path,
    views: Sequence[tuple[str, HarnessView]],
    model: str | None = None,
) -> ProjectParts:
    """The parts list of the harness `views` of `folder` (see the module text)."""
    root = Path(folder)
    out = ProjectParts(root, model=model)
    config_dir = project_config_dir(root)
    rows: dict[tuple[str, str], PartRow] = {}
    for file, view in views:
        kind = view.meta.harness.kind
        if model is not None and not same_unit(kind, model):
            continue
        harness = file.removesuffix(".yml")
        out.harnesses.append(harness)
        parts, note = harness_parts(view, config_dir)
        if note:
            out.notes.append(note)
        ids, numbers = generic_numbers(parts)
        for entry in view.harness.bom():
            description = _text(entry.get("description"))
            mpn, pn = _text(entry.get("mpn")), _text(entry.get("pn"))
            unit = _text(entry.get("unit"))
            split = side_parts(entry, view)
            if split is None:
                pieces: list[tuple[str | None, float]] = [(None, float(entry.get("qty") or 0))]
            else:
                pieces = list(split.items())
                if None in split and _kind(description) == "Connector":
                    # a joint is no n-pin connector: its sleeve part, else no row
                    out.notes.append(
                        f"{harness}: no sleeve part given for the joint(s) "
                        f"{', '.join(bare_joints(entry, view))}; left out of the list (give the "
                        "joint a part to list it)"
                    )
                    pieces = [(p, q) for p, q in pieces if p is not None]
            for part, qty in pieces:
                key = (mpn or pn or part or description, unit)
                row = rows.get(key)
                if row is None:
                    row = rows[key] = PartRow(
                        key[0], unit, _kind(description), description,
                        _text(entry.get("manufacturer")), mpn, pn,
                    )  # fmt: skip
                row.by_harness[harness] = row.by_harness.get(harness, 0.0) + qty
                if (
                    qty == 0
                    and row.kind in ("Cable", "Wire")
                    and harness not in row.length_missing
                ):
                    row.length_missing.append(harness)
                word = kind or NO_KIND
                if word not in row.harness_kinds:
                    row.harness_kinds.append(word)
                if split is None:
                    row.generic = row.generic or _entry_generic(entry, view, ids, numbers)
                else:  # the part of the piece alone
                    row.generic = row.generic or (part is not None and part in ids)
    out.rows = sorted(rows.values(), key=lambda r: (not r.generic, r.kind, r.part, r.unit))
    return out


def read_parts(folder: str | Path, model: str | None = None) -> ProjectParts:
    """The parts list of the `.yml` files of `folder`. Raises `ProjectError` (of
    `hds.connection_list`) when the folder holds no harness or one cannot be read."""
    return parts_of(folder, load_views(folder), model)


def write_parts(parts: ProjectParts, path: str | Path) -> Path:
    """Write the list to `path`: `.ods` (the sheet *Parts*), `.csv` or `.json` by its suffix."""
    p = Path(path)
    suffix = p.suffix.lower()
    if suffix not in SUFFIXES:
        raise PartsError(f"{p.name}: the parts list is written to an .ods, .csv or .json file.")
    p.parent.mkdir(parents=True, exist_ok=True)
    if suffix == ".ods":
        atomic_write_bytes(p, parts.ods(), backup=False)
    else:
        atomic_write(p, parts.csv() if suffix == ".csv" else parts.json(), backup=False)
    return p


__all__ = [
    "COLUMNS",
    "SHEET",
    "PartRow",
    "PartsError",
    "ProjectParts",
    "harness_parts",
    "parts_of",
    "project_config_dir",
    "read_parts",
    "bare_joints",
    "side_parts",
    "write_parts",
]
