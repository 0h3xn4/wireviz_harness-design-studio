# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Where a part is used in the whole project (roadmap R182).

A nonconformance on a connector batch, a shortage or an obsolete part raises one question: "which
harnesses use this part?". This module gives one row per item of each harness of a folder that
holds a part, with the part numbers it is found by:

- each row of WireViz's BOM of the harness (`Harness.bom()`, read through `hds.adapter`, never
  made a second way), once per item that the row names (its `designators`): a connector, a cable,
  the wires of a bundle (the row names the bundle), an accessory of a connector or a cable (a
  WireViz `additional_component`), or a harness part (`additional_bom_items`); a row that names no
  item (a connector drawn without its name) is listed with the harness only;
- the sidecar parts of the items: a connector's `part_id` (a joint's sleeve part) is a number of
  its row; a wire whose sidecar `part_id` is a part that the row of its cable does not name is a
  row of its own (`W1:3`), and so is an accessory whose sidecar `part_id` its row does not name.

So a part typed into one harness as a bare `mpn` (not picked from the library) is found as surely
as one picked by its part ID (the human-factors case of R182: a suspect part left in flight
hardware because the search was made in the open harness or in the library only).

`find_part(rows, PATTERN)` keeps the rows with a part number (WireViz `mpn`, `pn`, `spn`, the
sidecar `part_id`) that matches PATTERN, case ignored, as written in the files, with `*` (any text)
and `?` (one character), as `wires --signal` reads a name: `D38999/26*` finds every shell of that
series. A description is never matched: a row without any part number is listed (Edit > Go to
finds it by its words) but `parts used` does not find it. The rows only list parts: they never
judge one (no "approved" or "obsolete" verdict, rule 5). No file is written and nothing is
stored."""

from __future__ import annotations

import csv
import io
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from fnmatch import fnmatchcase
from typing import Any

from hds.adapter import HarnessView
from hds.give_way import give_way
from hds.pin_rows import natural_key

COLUMNS = (
    "Part",
    "Harness",
    "Kind",
    "Item",
    "What",
    "MPN",
    "PN",
    "SPN",
    "Part ID",
    "Manufacturer",
    "Description",
)
# what the item of a row is
CONNECTOR = "connector"
CABLE = "cable"
BUNDLE = "wires of the bundle"  # a BOM row of a bundle: its wires of one colour and part
WIRE = "wire"  # a wire whose sidecar part_id its cable's row does not name
ACCESSORY = "accessory"  # a WireViz additional_component of a connector or a cable
HARNESS_PART = "harness part"  # a WireViz additional_bom_item
NOT_NAMED = "not named in the drawing"  # a BOM row without designators


@dataclass(frozen=True)
class PartUse:
    """One item of a harness of the folder that holds a part, and the numbers it is found by."""

    part: str  # what the row is listed by: mpn, else pn, else part_id, else the description
    harness: str  # the file name
    kind: str | None  # the harness kind (None: no kind)
    item: str  # "PCDU_J2", "W1", "W1:3", "" (a row that names no item)
    what: str  # CONNECTOR, CABLE, BUNDLE, WIRE, ACCESSORY, HARNESS_PART or NOT_NAMED
    mpn: str = ""
    pn: str = ""
    spn: str = ""
    part_id: str = ""  # the sidecar part_id
    manufacturer: str = ""
    description: str = ""
    select: tuple[str, ...] = ()  # the item to select when the harness opens (`conn:J1`)

    def numbers(self) -> tuple[str, ...]:
        """The part numbers the row is found by (`find_part`), without repeats."""
        return tuple(dict.fromkeys(n for n in (self.mpn, self.pn, self.spn, self.part_id) if n))

    def harness_text(self) -> str:
        """`W101` or `W101 (FM)`: the harness without `.yml`, with its kind."""
        name = self.harness.removesuffix(".yml")
        return f"{name} ({self.kind})" if self.kind else name

    def item_text(self) -> str:
        """`PCDU_J2 (connector)`, or `(not named in the drawing)`."""
        return f"{self.item} ({self.what})" if self.item else f"({self.what})"

    def text(self) -> str:
        """The row in one line: `EX-DS15S-BS · W101 (Flatsat) PCDU_J2 (connector)`, with the
        other numbers of the item after it (`· also FS-DS15-F`)."""
        others = [n for n in self.numbers() if n != self.part]
        also = f" · also {', '.join(others)}" if others else ""
        return f"{self.part} · {self.harness_text()} {self.item_text()}{also}"

    def cells(self) -> tuple[str, ...]:
        """The cells of the row (`COLUMNS`)."""
        return (
            self.part,
            self.harness,
            self.kind or "",
            self.item,
            self.what,
            self.mpn,
            self.pn,
            self.spn,
            self.part_id,
            self.manufacturer,
            self.description,
        )

    def data(self) -> dict[str, Any]:
        """The row for `--format json`."""
        return {
            "part": self.part,
            "harness": self.harness,
            "kind": self.kind,
            "item": self.item or None,
            "what": self.what,
            "mpn": self.mpn or None,
            "pn": self.pn or None,
            "spn": self.spn or None,
            "part_id": self.part_id or None,
            "manufacturer": self.manufacturer or None,
            "description": self.description or None,
        }

    def words(self) -> tuple[str, ...]:
        """Everything the row is found by in Edit > Go to…: its numbers, manufacturer,
        description, harness, kind and item."""
        return (
            *self.numbers(),
            self.manufacturer,
            self.description,
            self.harness,
            self.kind or "",
            self.item,
            self.what,
        )


def _text(v: object) -> str:
    if v is None:
        return ""
    if isinstance(v, list):
        return ", ".join(str(x) for x in v if x not in (None, ""))
    return " ".join(str(v).split())


def _names(entry: Mapping[str, Any]) -> list[str]:
    names = entry.get("designators") or []
    return [str(n) for n in (names if isinstance(names, list) else [names]) if n not in (None, "")]


def _first_word(description: str) -> str:
    return description.split(",", 1)[0].strip()


def _cable_part(view: HarnessView, cable: str) -> str:
    """The one sidecar `part_id` of all wires of `cable`, else "" (as the parts list reads a
    cable without a part number, R104 TPL-11)."""
    c = view.harness.cables[cable]
    ids = {view.meta.wire(cable, w).part_id for w in range(1, c.wirecount + 1)}
    return (ids.pop() or "") if len(ids) == 1 else ""


def _place(view: HarnessView, name: str, first: str) -> tuple[str, str, tuple[str, ...]]:
    """What the item `name` of a BOM row (first word of its description `first`) is: its kind,
    its sidecar part and its selection."""
    if name in view.harness.connectors:
        if first == "Connector":
            return CONNECTOR, view.meta.connector(name).part_id or "", (f"conn:{name}",)
        return ACCESSORY, "", (f"conn:{name}",)
    if name in view.harness.cables:
        cable = view.harness.cables[name]
        if first == "Cable":
            return CABLE, _cable_part(view, name), (f"cable:{name}",)
        if first == "Wire" and cable.category == "bundle":
            return BUNDLE, "", (f"cable:{name}",)
        return ACCESSORY, "", (f"cable:{name}",)
    return HARNESS_PART, "", ()


def _bom_uses(harness: str, view: HarnessView) -> list[PartUse]:
    kind = view.meta.harness.kind
    out: list[PartUse] = []
    for entry in view.harness.bom():
        description = _text(entry.get("description"))
        mpn, pn, spn = (_text(entry.get(k)) for k in ("mpn", "pn", "spn"))
        maker = _text(entry.get("manufacturer"))
        first = _first_word(description)
        for name in _names(entry) or [""]:
            what, part_id, select = _place(view, name, first) if name else (NOT_NAMED, "", ())
            part = mpn or pn or part_id or description
            out.append(
                PartUse(
                    part,
                    harness,
                    kind,
                    name,
                    what,
                    mpn,
                    pn,
                    spn,
                    part_id,
                    maker,
                    description,
                    select,
                )
            )
    return out


def _wire_uses(harness: str, view: HarnessView, named: Mapping[str, set[str]]) -> list[PartUse]:
    """The wires whose sidecar `part_id` the BOM row of their cable does not name."""
    kind = view.meta.harness.kind
    out: list[PartUse] = []
    for name, cable in view.harness.cables.items():
        for w in range(1, cable.wirecount + 1):
            pid = view.meta.wire(name, w).part_id
            if pid and pid.casefold() not in named.get(name, set()):
                wire = f"{name}:{w}"
                out.append(
                    PartUse(pid, harness, kind, wire, WIRE, part_id=pid, select=(f"wire:{wire}",))
                )
    return out


def _with_accessories(harness: str, view: HarnessView, have: list[PartUse]) -> list[PartUse]:
    """`have` with the sidecar `part_id` of each accessory (R146): on the BOM row of the
    accessory (same owner and description) when it names another part, else a row of its own."""
    out = list(have)
    for owner, rows in view.meta.accessories.items():
        holder = view.harness.connectors.get(owner) or view.harness.cables.get(owner)
        if holder is None:
            continue
        prefix = "conn" if owner in view.harness.connectors else "cable"
        parts = holder.additional_components
        for row, rec in rows.items():
            pid = rec.part_id
            if not pid:
                continue
            n = int(row) - 1 if row.isdigit() else -1
            description = _text(parts[n].description) if 0 <= n < len(parts) else ""
            at = next(
                (
                    i
                    for i, u in enumerate(out)
                    if (u.item, u.what, u.description) == (owner, ACCESSORY, description)
                    and description
                ),
                None,
            )
            if at is not None:
                if pid.casefold() not in (x.casefold() for x in out[at].numbers()):
                    out[at] = replace(out[at], part_id=pid)
                continue
            out.append(
                PartUse(
                    pid,
                    harness,
                    view.meta.harness.kind,
                    owner,
                    ACCESSORY,
                    part_id=pid,
                    description=description,
                    select=(f"{prefix}:{owner}",),
                )
            )
    return out


def part_uses(views: Sequence[tuple[str, HarnessView]]) -> list[PartUse]:
    """One row per item that holds a part, of the harnesses `views` (file name, view), in the
    order of the part, then of the harness and the item. A BOM row of a bundle that names its
    wires of one part in two colours is one row per bundle and part."""
    order = {name: n for n, (name, _) in enumerate(views)}
    out: list[PartUse] = []
    for harness, view in views:
        give_way()  # a worker of the Workbench may let other work go first (V645-S-01)
        # the colours of a bundle are BOM rows of their own: one row per item, kind and part
        first: dict[tuple[str, str, str], PartUse] = {}
        for u in _bom_uses(harness, view):
            first.setdefault((u.item, u.what, u.part), u)
        mine = _with_accessories(harness, view, list(first.values()))
        named: dict[str, set[str]] = {}
        for u in mine:
            named.setdefault(u.item, set()).update(n.casefold() for n in u.numbers())
        out += mine + _wire_uses(harness, view, named)
    out.sort(key=lambda u: (natural_key(u.part), order[u.harness], natural_key(u.item)))
    return out


def part_matches(row: PartUse, pattern: str) -> bool:
    """Whether a part number of `row` matches `pattern`, case ignored; `*` is any text, `?` one
    character (no other pattern signs: `[` is a letter)."""
    want = pattern.strip().casefold().replace("[", "[[]")
    return bool(want) and any(fnmatchcase(n.casefold(), want) for n in row.numbers())


def find_part(rows: Sequence[PartUse], pattern: str) -> list[PartUse]:
    """The rows with a part number that matches `pattern` (`part_matches`)."""
    return [r for r in rows if part_matches(r, pattern)]


def part_near(rows: Sequence[PartUse], pattern: str) -> list[str]:
    """The part numbers of `rows` that contain the text of `pattern` (case ignored, without its
    `*` and `?`), sorted: what `D38999` may have meant when no number is `D38999` whole."""
    want = pattern.replace("*", "").replace("?", "").strip().casefold()
    if not want:
        return []
    names = {n for r in rows for n in r.numbers() if want in n.casefold()}
    return sorted(names, key=natural_key)


def part_try(pattern: str, near: Sequence[str]) -> str:
    """The pattern to try when no part number is `pattern` but the numbers `near` contain its
    text (CHKG-11): the one number, else `*TEXT*` (or `TEXT*` when each number starts with
    it), and "" when that is the pattern already. It matches each number of `near`."""
    if len(near) == 1:
        return near[0]
    text = pattern.replace("*", "").replace("?", "").strip()
    starts = all(n.casefold().startswith(text.casefold()) for n in near)
    want = f"{text}*" if starts else f"*{text}*"
    return "" if want.casefold() == pattern.strip().casefold() else want


def part_summary(pattern: str, rows: Sequence[PartUse], near: Sequence[str] = ()) -> str:
    """`EX-DS09S-BS: 8 items in 5 harnesses (W101, ...).`, or that no item holds it, with the
    numbers `near` that contain the text (`part_near`) and the pattern to try (`part_try`).
    The line says that only part numbers are searched (CHKG-12)."""
    tail = " (case is ignored; * stands for any text, ? for one character)."
    only = " Only part numbers are searched; Go to also finds descriptions."
    sign = any(c in pattern for c in "*?")
    if not rows and near:
        shown = ", ".join(near[:4]) + (", …" if len(near) > 4 else "")
        n = len(near)
        lead = (
            "no part number matches this pattern"
            if sign
            else ("no item holds exactly this part number")
        )
        found = f"{n} number{'' if n == 1 else 's'} contain{'s' if n == 1 else ''} it ({shown})"
        hint = part_try(pattern, near)
        tried = f": try '{hint}'" if hint else ""
        return f"{pattern}: {lead}; {found}{tried}{tail}{only}"
    if not rows:
        lead = (
            "no part number of the harnesses of the folder matches this pattern"
            if sign
            else ("no item of the harnesses of the folder holds this part number")
        )
        return f"{pattern}: {lead}{tail}{only}"
    harnesses = sorted({r.harness.removesuffix(".yml") for r in rows}, key=natural_key)
    n, h = len(rows), len(harnesses)
    return (
        f"{pattern}: {n} item{'' if n == 1 else 's'} in {h} harness{'' if h == 1 else 'es'} "
        f"({', '.join(harnesses)})."
    )


def part_text(rows: Sequence[PartUse], delimiter: str = "\t") -> str:
    """The rows as TSV (or CSV with `delimiter=","`), with the heading row."""
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=delimiter, lineterminator="\n")
    w.writerow(COLUMNS)
    for r in rows:
        w.writerow(r.cells())
    return buf.getvalue()


def part_json(pattern: str, rows: Sequence[PartUse]) -> str:
    """The rows as JSON: the pattern and one object per item."""
    data = {"part": pattern, "uses": [r.data() for r in rows]}
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


__all__ = [
    "ACCESSORY",
    "BUNDLE",
    "CABLE",
    "COLUMNS",
    "CONNECTOR",
    "HARNESS_PART",
    "NOT_NAMED",
    "WIRE",
    "PartUse",
    "find_part",
    "part_json",
    "part_matches",
    "part_near",
    "part_summary",
    "part_try",
    "part_text",
    "part_uses",
]
