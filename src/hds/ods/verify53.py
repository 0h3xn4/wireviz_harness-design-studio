# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""What the sheets of the 5.3 layout of a harness plan must hold, worked out again from the view.

    for want in front_expected(view, tool_line):   # Cover, Change_Register, ..., CON_...
        want.name, want.cells, want.opened, want.conditions, ...

`hds.ods.verify` reads the file and compares it with these. This module imports neither the
writer (`hds.ods.odf`) nor the layouts (`hds.ods.plan`, `hds.ods.layout53`): the words, the
places and the formulas of the sheets are stated here a second time. It works from the wires: the
groups of wires joined at splices (a splice or a solder joint is one node), the two ends of the
harness (a colouring in two by a walk in breadth, the inputs of a solder joint near, the sidecar
plan_side first: `_two_ends`), the row of each near pin and
the wire it takes, and then the cells. Each cell is a value and, for a formula cell, its formula
(OpenFormula, as the file stores it without `of:=`); a copy of an empty cell is no cell."""

from __future__ import annotations

import math
import re
import string
from collections import defaultdict, deque
from dataclasses import dataclass, field
from fnmatch import fnmatchcase
from fractions import Fraction
from itertools import count, groupby
from typing import Any

from hds.adapter import ConnectorView, HarnessView, WireView, company_text
from hds.colours import COLOUR_NAMES

TO_FILL = "to fill in"
SEP = " · "
WORK_SHEETS = (
    "Start here", "Production", "Pin matrix", "Cut list", "BOM", "Budget", "Pinout", "Labels",
    "Test", "Review", "Provenance",
)  # fmt: skip
FIXED_SHEETS = ("Cover", "Change_Register", "Notes", *WORK_SHEETS)
ROLE = {"power": "PWR", "return": "PWR-RET", "ground": "GND", "signal_ground": "SGND",
        "shield": "SHIELD", "spare": ""}  # fmt: skip
DIRECTION = {"in": "IN", "out": "OUT", "bidir": "IN/OUT", "passive": "PASSIVE"}
POWER = {"in": "PWR-IN", "out": "PWR-OUT"}  # role power with a direction (R104 TPL-13)
MM = {"mm": 1, "cm": 10, "m": 1000}
LENGTH_HEAD = "Length [mm] rear to rear"
SIDE_HEAD = (
    "Pinout", "Function", "Direction (device view)", "Color", "Cable / Type",
    "Shielding / (Grouping)", LENGTH_HEAD, "Solder / Connection", "Color", "Cable / Type",
    LENGTH_HEAD, "Shielding / (Grouping)", "Level", "Cable / Type", "Color",
    "Direction (device view)", "Function",
)  # fmt: skip
# The columns of a near pin row (0-based), as the team template orders them: the wire from the
# near pin K:N, the joint O, the wire after it P:S, the level T, the far end U:X, far pins from Y.
K_COLOR, K_TYPE, K_SHIELD, K_LENGTH, K_JOINT = 10, 11, 12, 13, 14
K2_COLOR, K2_TYPE, K2_LENGTH, K2_SHIELD = 15, 16, 17, 18
K_LEVEL, K_FAR_TYPE, K_FAR_COLOR, K_FAR_DIR, K_FAR_FN, K_FAR_PINS = 19, 20, 21, 22, 23, 24
# A harness with a connector whose pigtail leads are spliced to the harness wires (sidecar
# pigtail and pigtail_splice, R104 TPL-04) has a column "Pigtail lead" after the near Color and
# after the far Color: every column after them, and every reference to it, moves to the right.
LEAD_AFTER = (K_COLOR, K_FAR_COLOR)
LEAD_AT = (K_COLOR + 1, K_FAR_COLOR + 2)
DEVICE_HEAD = ("Pin No.", "Function", "Direction", "Level", "Description")
CON_HEAD = ("Pinout", "Function", "Direction", "Level", "Description")
OVERVIEW_LINE = "Connection overview: {file} (one page per harness, with the pin faces)"
LENGTH_NOTE = (
    "Lengths [mm] run from rear to rear: the cable length of WireViz less the depth (depth_mm) "
    "of each end that is measured to the face (sidecar length_to).\n"
    "A length that cannot be worked out (no length, no length_to, no depth or a unit other "
    "than mm, cm or m) reads to fill in."
)
LEGEND = (
    "Direction: PWR-IN power input, PWR-OUT power output, PWR power (no direction set), PWR-RET "
    "power return, GND ground, SGND signal ground, SHIELD shield, IN input, OUT output, IN/OUT "
    "both ways, PASSIVE a contact that never drives (sidecar role, then direction); empty for a "
    "spare pin or a pin with no direction set. Every Direction column, Direction (device view) "
    "on the harness side too, gives the direction as the device sees its pin, as the sidecar, "
    "the Workbench and the sheet Pinout do; IN and OUT are never swapped.",
    "A yellow row is a pin of the device connector with no wire in this harness.",
    "[no SGND*] in the header: a pin of the role signal ground (SGND) of a device connector of "
    "this harness has no wire.",
    "[no ...] in the header (after [no SGND*]): each signal that plan.json label_not_connected "
    "names and that a connector of this harness leaves without a wire on purpose.",
    "Solder / Connection: the solder joint or splice that the wire of the row runs into; the next "
    "four columns are the wire after it (Color, Cable / Type, Length, Shielding), and the far end "
    "follows it. Each wire is cut to its own length. A run of rows into the same joint names it "
    "on its first row; a row with no wire after the joint of its own names its joint and has no "
    "far end. A wire after a joint that no row takes is a further wire.",
    "Color: the colour of the wire in words with its WireViz code in brackets, Red (RD) or "
    "White/Black (WHBK); a code that WireViz does not name is shown as it is.",
    "Formulas: the device side and the far device side copy the CON_ sheets; Pinout, Function, "
    "Direction and Level of the harness side copy the device side, the far Direction the far "
    "CON_ sheet, the far Cable / Type the wire before it; the "
    "connector descriptions, the sums per cable type, the cable type lengths and Used in Row are "
    "formulas too. Every other cell is a value of the design (the title in H8 too: a formula in "
    "the rows that print on every page shows 0 in LibreOffice).",
    "Total length of a cable type: the lengths (rear to rear) of its wires added up and divided "
    "by its wires per cable (1 for a wire of a WireViz bundle, which is a part of its own; else "
    "the wires of the type in one cable). It reads to fill in while a wire of the type has no "
    "length. Wires without a part number (sidecar part_id) are a row of their cable that asks "
    "for it.",
    "Search: type a text into I3 (Function) or M3 (Shielding); a cell of that column in the rows "
    "of the near connectors that contains it, without regard to case, shows in red bold. An "
    "empty box marks nothing. LibreOffice reads the text as typed; Excel reads *, ? and ~ as "
    "wildcards.",
    "The change register lists the revisions of the WireViz metadata of this harness "
    "(metadata: revisions); it is not typed into this file.",
    "A value that the harness, the sidecar and the config do not hold reads to fill in; nothing "
    "is invented. The data of the 5.3 plan that the harness does not hold (backshells) "
    "is not shown. The team notes (plan.json notes) and the table of each pigtail colour code "
    "that a connector names (sidecar pigtail) are on this sheet: the connectors that use the code "
    "with the length their leads are cut to (sidecar pigtail_length; to fill in for spliced "
    "leads without one, not spliced where the leads are the harness wires), then the colour of "
    "each pin.",
    "The work sheets follow the CON_ sheets: " + ", ".join(WORK_SHEETS) + ".",
    "This file is written by Harness Design Studio. An export overwrites it, formulas and typed "
    "changes alike; work on a copy.",
)
LEAD_LINE = (
    "Pigtail lead: the colour of the factory lead of the pin (the pigtail colour code of its "
    "connector, sidecar pigtail) where the bench splices the lead to the harness wire (sidecar "
    "pigtail_splice); the Color before it is the harness wire. It reads to fill in when the code "
    "gives the pin no colour. A length after the colour is the length the bench cuts the leads "
    "to (sidecar pigtail_length)."
)
PORTRAIT_MM, LANDSCAPE_MM = 189, 276  # the printable widths, as the plan states them
PAGE_HEIGHT_MM = 175
LINE_MM = Fraction("4.52")
CHAR_MM = Fraction("1.9")
PAD_MM = Fraction(2)

Value = str | int | float
Cells = dict[tuple[int, int], tuple[Value, str]]  # (row, col) -> (value, formula)


# ---- small helpers -------------------------------------------------------------------------------


def _nat(text: str) -> tuple[tuple[tuple[int, int, str], ...], str]:
    """The natural order, stated here a second time: decimal digits as a number before text at
    the same place, text without case, the text itself between equal keys."""
    return tuple(
        (0, int(s), "") if d else (1, 0, s.casefold())
        for d, s in ((d, "".join(g)) for d, g in groupby(text, key=str.isdecimal))
    ), text


def _col(c: int) -> str:
    name = ""
    c += 1
    while c:
        c, rest = divmod(c - 1, 26)
        name = chr(65 + rest) + name
    return name


def _a(r: int, c: int) -> str:
    return f"{_col(c)}{r + 1}"


def _ref(r: int, c: int) -> str:
    return f"[.{_a(r, c)}]"


def _colour(code: str | None) -> str:
    """A WireViz colour code as the 5.3 sheets write it, worked out here again: the colours in
    the words of WireViz, each with a capital, joined with "/", and the code in brackets; a code
    that WireViz does not name in full as it is."""
    text = (code or "").strip()
    two = [text[i : i + 2].upper() for i in range(0, len(text), 2)]
    if not text or len(text) % 2 or not all(t in COLOUR_NAMES for t in two):
        return text
    return "/".join(COLOUR_NAMES[t].capitalize() for t in two) + f" ({text})"


def _spliced(c: ConnectorView | None) -> bool:
    """A connector with a pigtail colour code whose leads are spliced to the harness wires."""
    return c is not None and bool(c.meta.pigtail) and bool(c.meta.pigtail_splice)


def _lead(view: HarnessView, c: ConnectorView, pin: str) -> str:
    """The colour of the factory lead on `pin` of `c` in words ("" when the code of the project
    gives none: no such code, a pin name that is no whole number, a pin past the code), then
    the typed lead length after a comma."""
    code = view.config.types.colour_code(c.meta.pigtail)
    text = pin.strip()
    if code is None or not (text.isascii() and text.isdigit()) or int(text) < 1:
        return ""
    n = int(text)
    words = _colour(code.colours[n - 1]) if n <= len(code.colours) else ""
    # with the length the leads are cut to, as typed (sidecar pigtail_length, roadmap R111)
    return f"{words}, {c.meta.pigtail_length}" if words and c.meta.pigtail_length else words


def _after(c: int) -> int:
    return c + sum(c > a for a in LEAD_AFTER)


def _letters(name: str) -> str:
    n = 0
    for ch in name:
        n = n * 26 + ord(ch) - 64
    return _col(_after(n - 1))


def _moved(formula: str) -> str:
    """`formula` with its references to cells of its own sheet moved past the lead columns."""
    return re.sub(
        r'"(?:[^"]|"")*"|\[\.[^\]]*\]',
        lambda m: (
            m.group(0)
            if m.group(0).startswith('"')
            else re.sub(
                r"(\.\$?)([A-Z]{1,3})(?=\$?[0-9])",
                lambda x: x.group(1) + _letters(x.group(2)),
                m.group(0),
            )
        ),
        formula,
    )


def _quoted(sheet: str) -> str:
    if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", sheet):
        return sheet
    return "'" + sheet.replace("'", "''") + "'"


def _far_ref(sheet: str, r: int, c: int) -> str:
    return f"[${_quoted(sheet)}.{_a(r, c)}]"


def _pin_cell(pin: str) -> Value:
    return int(pin) if re.fullmatch(r"0|[1-9][0-9]{0,14}", pin) else pin


def _flat(value: object) -> str:
    return "" if value is None else " ".join(str(value).split())


def _word(c: ConnectorView, pin: str) -> str:
    m = c.pin(pin)
    if m.role == "power" and m.direction in POWER:
        return POWER[m.direction]
    return ROLE[m.role] if m.role in ROLE else DIRECTION.get(m.direction or "", "")


def _function(c: ConnectorView, pin: str) -> str:
    return c.pin(pin).function or c.signals.get(pin, "")


def _order(w: WireView) -> tuple[object, ...]:
    return (_nat(w.cable), w.wire == "s", _nat(w.wire))


def _meta(view: HarnessView) -> dict[str, Any]:
    raw = view.harness.metadata
    return dict(raw) if isinstance(raw, dict) else {}


def _revisions(view: HarnessView) -> list[tuple[str, dict[str, Any]]]:
    raw = _meta(view).get("revisions")
    if not isinstance(raw, dict):
        return []
    return [(str(k), v if isinstance(v, dict) else {"changelog": v}) for k, v in raw.items()]


def _meta_text(view: HarnessView, key: str) -> str:
    value = _meta(view).get(key)
    return "" if value in (None, "") else _flat(value)


def _sheet_part(text: str) -> str:
    return re.sub(r"[\[\]*?:/\\'\x00-\x1f]", "_", text).strip() or "_"


# ---- the expected sheets -------------------------------------------------------------------------


@dataclass
class Expect:
    """One sheet of the 5.3 layout as it must be."""

    name: str
    landscape: bool
    cells: Cells = field(default_factory=dict)
    opened: dict[tuple[int, int], str] = field(default_factory=dict)  # `to fill in` -> what
    print_range: str = ""  # without the sheet name: "A2:F40"
    heading: tuple[int, int] | None = None
    scale_columns: tuple[int, int] | None = None  # the columns the scale is worked out from
    # a sheet that may print smaller than one page wide, down to this, to fit one page tall
    # (Notes, VIS4-18); None: exactly one page wide
    least_scale: int | None = None
    conditions: dict[tuple[int, int], set[tuple[str, str]]] = field(default_factory=dict)
    blocks: list[tuple[int, int]] = field(default_factory=list)  # for the page breaks
    wrapped: set[tuple[int, int]] = field(default_factory=set)  # cells that wrap their text
    sizes: dict[tuple[int, int], int] = field(default_factory=dict)  # cells larger than 10 pt

    def set(self, r: int, c: int, value: Value, formula: str = "") -> None:
        self.cells[r, c] = (value, formula)

    def given(self, r: int, c: int, value: object, what: str) -> None:
        if value is None or value == "" or value == TO_FILL:
            self.cells[r, c] = (TO_FILL, "")
            self.opened[r, c] = what
        else:
            v = (
                value
                if isinstance(value, int | float) and not isinstance(value, bool)
                else str(value)
            )
            self.cells[r, c] = (v, "")

    def open_cells(self) -> list[tuple[str, str, str]]:
        return [(self.name, _a(r, c), w) for (r, c), w in sorted(self.opened.items())]

    def page_mm(self) -> int:
        return LANDSCAPE_MM if self.landscape else PORTRAIT_MM

    def heights(self, mm: list[float]) -> list[Fraction]:
        """The estimated height of each row in mm at 100 %."""
        n = max((r for r, _ in self.cells), default=-1) + 1
        out = [LINE_MM] * n
        for (r, c), (v, _f) in self.cells.items():
            if v == "":
                continue
            paras = v.split("\n") if isinstance(v, str) else [""]
            if (r, c) in self.wrapped and isinstance(v, str) and c < len(mm):
                room = max(Fraction(str(mm[c])) - PAD_MM, Fraction(1))
                lines = sum(max(1, math.ceil(len(p) * CHAR_MM / room)) for p in paras)
            else:
                lines = len(paras)
            size = max(Fraction(self.sizes.get((r, c), 10), 10), Fraction(1))
            out[r] = max(out[r], LINE_MM * lines * size)
        return out

    def breaks(self, mm: list[float], scale: int) -> list[int]:
        """The rows before which a page starts: a block that does not fit on what is left."""
        if not self.blocks or self.heading is None:
            return []
        hs = self.heights(mm)
        room = Fraction(PAGE_HEIGHT_MM * 100, scale) - sum(
            hs[self.heading[0] : self.heading[1] + 1]
        )
        size = {a: sum(hs[a : b + 1], Fraction(0)) for a, b in self.blocks}
        out: list[int] = []
        used = Fraction(0)
        for r in range(self.heading[1] + 1, len(hs)):
            if r in size and used and used + size[r] > room:
                out.append(r)
                used = Fraction(0)
            if used and used + hs[r] > room:
                used = Fraction(0)
            used += hs[r]
        return out


def harness_sheet(view: HarnessView) -> str:
    name = _sheet_part(view.name)
    if name.casefold() in {s.casefold() for s in FIXED_SHEETS} or name.casefold().startswith(
        "con_"
    ):
        return "Harness_" + name
    return name


@dataclass(frozen=True)
class _Mate:
    device: str
    plug: str
    sheet: str
    source: str  # the harness connector whose data the sheet shows


def _mates(view: HarnessView, harness: str) -> dict[str, _Mate]:
    """Harness connector -> the device connector it mates and the name of its sheet."""
    pairs: dict[tuple[str, str], list[str]] = {}
    for c in view.connectors():
        if c.is_splice or not c.meta.mates_device or not c.meta.mates_connector:
            continue
        pairs.setdefault((str(c.meta.mates_device), str(c.meta.mates_connector)), []).append(c.id)
    taken = {s.casefold() for s in FIXED_SHEETS} | {harness.casefold()}
    out: dict[str, _Mate] = {}
    for dev, plug in sorted(pairs, key=lambda p: (_nat(p[0]), _nat(p[1]))):
        stem = f"CON_{_sheet_part(dev)}-{_sheet_part(plug)}"
        name, n = stem, 2
        while name.casefold() in taken:
            name = f"{stem} ({n})"
            n += 1
        taken.add(name.casefold())
        ids = sorted(pairs[dev, plug], key=_nat)
        out.update({cid: _Mate(dev, plug, name, ids[0]) for cid in ids})
    return out


# ---- CON_ sheets ---------------------------------------------------------------------------------


@dataclass
class _Con:
    want: Expect
    row: dict[str, int]  # pin -> 0-based row
    five: dict[str, tuple[Value, str, str, str, str]]
    face: dict[str, Value] | None
    order: list[str]
    description: str


def _rows_order(c: ConnectorView) -> list[str]:
    if c.meta.rows is None:
        return []
    seen: list[str] = []
    for row in c.meta.rows.rows:
        for p in row:
            if p in c.pins and p not in seen:
                seen.append(p)
    return seen + [p for p in c.pins if p not in seen]


def _icd_order(c: ConnectorView) -> list[str]:
    """The sidecar icd_order of a connector (TPL-23): the pins it names that the connector has,
    then the rest in the order of the harness; [] without it."""
    first: list[str] = []
    for p in c.meta.icd_order or ():
        if p in c.pins and p not in first:
            first.append(p)
    if not c.meta.icd_order:
        return []
    return first + [p for p in c.pins if p not in first]


def _con(view: HarnessView, mate: _Mate) -> _Con:
    c = view.connector(mate.source)
    assert c is not None
    m = c.meta
    e = Expect(mate.sheet, landscape=False)
    for r, text in ((0, "Device"), (1, "Connector ID"), (2, "Interface Name"),
                    (5, "Connector Type"), (6, "Number of Pins"), (7, "Gender"),
                    (8, "Connector Name/Part Number"), (10, "Connector Description"),
                    (12, "Link to ICD"), (13, "ICD version"),
                    (14, "CON sheet copied from"),
                    (15, "This subsheet entry's last update")):  # fmt: skip
        e.set(r, 0, text)
    e.set(0, 1, mate.device)
    e.set(1, 1, mate.plug)
    if m.icd_note:  # the note of the team beside the Connector ID (TPL-23)
        e.set(1, 2, str(m.icd_note))
    e.given(2, 1, m.interface, "Interface Name")
    e.given(5, 1, m.box_type, "Connector Type")
    e.set(6, 1, len(c.pins))
    e.given(7, 1, m.box_gender, "Gender")
    if m.box_name:  # typed as the ICD writes it, no formula (TPL-23)
        b9 = str(m.box_name)
        e.set(8, 1, b9)
    else:
        b9 = f"{m.box_type or TO_FILL} {len(c.pins)} {m.box_gender or TO_FILL}"
        e.set(8, 1, b9, '[.B6]&" "&[.B7]&" "&[.B8]')
    desc = f"{mate.device} [{mate.plug}]: {m.interface or TO_FILL}; {b9}"
    e.set(10, 1, desc, '[.B1]&" ["&[.B2]&"]: "&[.B3]&"; "&[.B9]')
    e.given(12, 1, m.icd_doc or m.icd_link, "Link to ICD")  # a link alone in B13 (TPL-22)
    if m.icd_link and m.icd_doc:
        e.set(12, 2, str(m.icd_link))
    e.given(13, 1, m.icd_version, "ICD version")
    e.given(14, 1, m.icd_copied_from, "CON sheet copied from")
    e.given(15, 1, m.icd_updated, "This subsheet entry's last update")
    heads = list(CON_HEAD)
    if m.rows is not None:
        heads.append("Pin row")
    amps = any(c.pin(p).current_a is not None for p in c.pins)
    if amps:
        heads.append("Current [A]")
    for k, h in enumerate(heads):
        e.set(17, k, h)
        e.wrapped.add((17, k))
    row: dict[str, int] = {}
    five: dict[str, tuple[Value, str, str, str, str]] = {}
    face: dict[str, Value] | None = {} if m.rows is not None else None
    icd = _icd_order(c)
    for n, p in enumerate(icd or c.pins):
        r = 18 + n
        pm = c.pin(p)
        five[p] = (_pin_cell(p), _function(c, p), _word(c, p), pm.level or "", pm.description or "")
        row[p] = r
        for k, v in enumerate(five[p]):
            if v != "":
                e.set(r, k, v)
        k = 5
        if face is not None and m.rows is not None:
            at = m.rows.row_of(p)
            face[p] = "" if at is None else at
            if face[p] != "":
                e.set(r, k, face[p])
            k += 1
        if amps and pm.current_a is not None:
            e.set(r, k, pm.current_a)
    return _Con(e, row, five, face, icd or _rows_order(c), desc)


# ---- the two ends --------------------------------------------------------------------------------


def _groups(wires: list[WireView], splices: set[str]) -> dict[str, list[WireView]]:
    """Wire -> its group: the wires that meet at a splice (any pin of it), in wire order."""
    label: dict[str, int] = {}
    at_splice: dict[str, list[str]] = defaultdict(list)
    for w in wires:
        for cid in (w.from_connector, w.to_connector):
            if cid in splices:
                at_splice[cid].append(w.id)
    links: dict[str, set[str]] = defaultdict(set)
    for ids in at_splice.values():
        for x in ids[1:]:
            links[ids[0]].add(x)
            links[x].add(ids[0])
    n = 0
    for w in wires:  # a walk from each wire not yet labelled
        if w.id in label:
            continue
        label[w.id] = n
        todo = [w.id]
        while todo:
            x = todo.pop()
            for y in links[x]:
                if y not in label:
                    label[y] = n
                    todo.append(y)
        n += 1
    members: dict[int, list[WireView]] = defaultdict(list)
    for w in wires:
        members[label[w.id]].append(w)
    return {w.id: members[label[w.id]] for w in wires}


def _wire_at(group: list[WireView], cid: str, pin: str) -> WireView:
    """The first wire of a group with an end on this pin."""
    for v in group:
        if (cid, pin) in ((v.from_connector, v.from_pin), (v.to_connector, v.to_pin)):
            return v
    raise LookupError((cid, pin))


def _pins_of(group: list[WireView], splices: set[str]) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for w in group:
        for cid, pin in ((w.from_connector, w.from_pin), (w.to_connector, w.to_pin)):
            if cid is not None and pin is not None and cid not in splices and (cid, pin) not in out:
                out.append((cid, pin))
    return out


def _joint_kinds(c: ConnectorView) -> dict[str, int] | None:
    """Pin -> 1 (an input `IN<n>`) or 2 (an output `OUT`, `OUT<n>`) of a joint whose pins all
    have these names, any case, with at least one of each; None otherwise."""
    if not c.is_joint:
        return None
    kinds: dict[str, int] = {}
    for p in c.pins:
        word = p.casefold()
        if re.fullmatch(r"in[1-9][0-9]*", word):
            kinds[p] = 1
        elif re.fullmatch(r"out(?:[1-9][0-9]*)?", word):
            kinds[p] = 2
        else:
            return None
    return kinds if set(kinds.values()) == {1, 2} else None


Node = tuple[str, int]


def _apart_nodes(
    view: HarnessView, kinds: dict[str, dict[str, int]], plug_ids: set[str]
) -> dict[Node, set[Node]]:
    """Node -> the nodes that must be on the other end (see `_two_ends`)."""
    cons = view.connectors()
    splice = {c.id for c in cons if c.is_splice and c.id not in kinds}

    def node(cid: str, pin: str | None) -> Node | None:
        if cid in kinds:
            k = kinds[cid].get(str(pin)) if pin is not None else None
            return None if k is None else (cid, k)
        return (cid, 0) if cid in plug_ids else None

    full = [w for w in view.wires() if w.from_connector is not None and w.to_connector is not None]
    label = _splice_labels(splice, full)
    nbr: dict[Node, set[Node]] = defaultdict(set)

    def apart(x: Node, y: Node) -> None:
        nbr[x].add(y)
        nbr[y].add(x)

    for j in kinds:
        apart((j, 1), (j, 2))
    on_splice: dict[str, list[tuple[Node, int]]] = defaultdict(list)
    for w in full:
        x, y = str(w.from_connector), str(w.to_connector)
        nx, ny = node(x, w.from_pin), node(y, w.to_pin)
        if nx is not None and ny is not None:
            if nx != ny:
                apart(nx, ny)
            continue
        if x in splice and ny is not None:  # the wire starts at the splice: an output
            on_splice[label[x]].append((ny, 2))
        if y in splice and nx is not None:  # the wire ends at the splice: an input
            on_splice[label[y]].append((nx, 1))
    for name, members in on_splice.items():
        ins = list(dict.fromkeys(n for n, k in members if k == 1))
        outs = list(dict.fromkeys(n for n, k in members if k == 2))
        if ins and outs:  # directional, as a joint
            apart((name, 1), (name, 2))
            for n in ins:
                apart(n, (name, 1))
            for n in outs:
                apart(n, (name, 2))
            continue
        unique = ins or outs
        for i, one in enumerate(unique):
            for two in unique[i + 1 :]:
                apart(one, two)
    return nbr


def _splice_labels(splice: set[str], full: list[WireView]) -> dict[str, str]:
    """Splice -> the first name (natural order) of the splices that wires join to it."""
    label = {s: s for s in splice}
    changed = True
    while changed:
        changed = False
        for w in full:
            x, y = str(w.from_connector), str(w.to_connector)
            if x in splice and y in splice and label[x] != label[y]:
                keep = min(label[x], label[y], key=_nat)
                gone = max(label[x], label[y], key=_nat)
                for s in label:
                    if label[s] == gone:
                        label[s] = keep
                changed = True
    return label


def _node_order(n: Node) -> tuple[Any, int]:
    return _nat(n[0]), n[1]


def _two_ends(view: HarnessView) -> tuple[list[ConnectorView], list[ConnectorView]]:
    """The near and the far end, stated a second time: a node is a connector (kind 0) or the
    inputs (1) or the outputs (2) of a joint with IN/OUT pin names, or of a splice (the splices
    joined by wires are one) with wires that end there (inputs) and wires that start there
    (outputs); every wire between two nodes, the inputs and outputs of each such joint or
    splice, and every two nodes on a splice whose wires all end there (or all start there) must
    be on opposite ends. A group of nodes starts from the inputs of its first joint with IN/OUT
    pin names (far: their connectors near), then from the connectors with a plan_side (they
    keep it), else from its first connector (near); a walk in breadth with the neighbours in
    natural order; the groups with neither (splices give no near end) are turned over when more
    of their connectors are far."""
    cons = view.connectors()
    plugs = sorted((c for c in cons if not c.is_splice), key=lambda c: _nat(c.id))
    kinds = {c.id: k for c in cons if (k := _joint_kinds(c)) is not None}
    nbr = _apart_nodes(view, kinds, {c.id for c in plugs})
    every = sorted({*((c.id, 0) for c in plugs), *nbr}, key=_node_order)
    stated = {c.id: ("near", "far").index(c.meta.plan_side) for c in plugs if c.meta.plan_side}
    end: dict[Node, int] = {}
    loose: list[Node] = []
    for first in every:
        if first in end:
            continue
        members = _joined(first, nbr)
        ins = [n for n in members if n[1] == 1 and n[0] in kinds]
        start = [(ins[0], 1)] if ins else []
        start += [(n, stated[n[0]]) for n in members if n[1] == 0 and n[0] in stated]
        if not start:
            start = [(members[0], 0)]
            loose += members
        _breadth(start, nbr, end)
    plugs_loose = [n for n in loose if n[1] == 0]
    if 2 * sum(end[n] for n in plugs_loose) > len(plugs_loose):
        for n in loose:
            end[n] = 1 - end[n]
    a = [c for c in plugs if end[c.id, 0] == 0]
    b = [c for c in plugs if end[c.id, 0] == 1]
    return a, b


def _joined(first: Node, nbr: dict[Node, set[Node]]) -> list[Node]:
    """The nodes joined to `first`, in natural order."""
    group, todo = {first}, [first]
    while todo:
        for other in nbr[todo.pop()]:
            if other not in group:
                group.add(other)
                todo.append(other)
    return sorted(group, key=_node_order)


def _breadth(
    start: list[tuple[Node, int]], nbr: dict[Node, set[Node]], end: dict[Node, int]
) -> None:
    queue: deque[Node] = deque()
    for n, e in start:
        end[n] = e
        queue.append(n)
    while queue:
        here = queue.popleft()
        for nxt in sorted(nbr[here], key=_node_order):
            if nxt not in end:
                end[nxt] = 1 - end[here]
                queue.append(nxt)


# ---- the harness sheet ---------------------------------------------------------------------------


def _mm(view: HarnessView, w: WireView) -> Value:
    """The length from rear to rear in mm, with fractions; `to fill in` when it is not known."""
    if not w.length > 0:
        return TO_FILL
    off = Fraction(0)
    for cid in (w.from_connector, w.to_connector):
        c = view.connector(cid) if cid else None
        if c is None or c.meta.length_to == "rear":
            continue
        if c.meta.length_to != "face" or c.meta.depth_mm is None:
            return TO_FILL
        off += Fraction(repr(c.meta.depth_mm))
    unit = MM.get(w.length_unit or "")
    if unit is None:
        return TO_FILL
    rest = Fraction(repr(round(w.length, 9))) * unit - off
    if rest <= 0:
        return "not longer than the depths"
    return int(rest) if rest.denominator == 1 else float(rest)


def _shielding(w: WireView, shielded: set[str]) -> str:
    words = []
    if w.is_shield:
        words.append(f"{w.cable} shield (the shield itself)")
    elif w.cable in shielded:
        words.append(f"{w.cable} shield")
    if w.meta.twisted_group:
        words.append(f"twisted {w.meta.twisted_group}")
    return ", ".join(words)


def _part_of(view: HarnessView, c: ConnectorView) -> str:
    if c.meta.part_id:
        return str(c.meta.part_id)
    pn = getattr(view.harness.connectors[c.id], "pn", None)
    return "" if pn in (None, "") else _flat(pn)


def _description_of(view: HarnessView, part: str) -> str:
    f = view.config.file("parts")
    if not part or not f.present or f.placeholder:
        return ""
    parts = f.data.get("parts")
    entry = parts.get(part) if isinstance(parts, dict) else None
    text = entry.get("description") if isinstance(entry, dict) else None
    return _flat(text) if isinstance(text, str) and text.strip() else ""


def _plan_nos(view: HarnessView) -> dict[str, int]:
    """Part ID -> plan_no of a reviewed parts.json (TPL-30)."""
    f = view.config.file("parts")
    if not f.present or f.placeholder:
        return {}
    parts = f.data.get("parts")
    out: dict[str, int] = {}
    for pid, rec in parts.items() if isinstance(parts, dict) else ():
        no = rec.get("plan_no") if isinstance(rec, dict) else None
        if type(no) is int and no >= 1:
            out[str(pid)] = no
    return out


def _link_of(view: HarnessView, c: ConnectorView) -> str:
    f = view.config.file("parts")
    if not f.present or f.placeholder:
        return ""
    parts = f.data.get("parts")
    entry = parts.get(c.meta.part_id or "") if isinstance(parts, dict) else None
    link = entry.get("link") if isinstance(entry, dict) else None
    return link if isinstance(link, str) else ""


LABEL_FORMATS = (
    "sidecar", "harness_device_connector", "type_harness_device_connector",
    "mpn_harness_device_connector",
)  # fmt: skip
LABEL_FIELDS = ("harness", "device", "connector", "id", "type", "label", "mpn", "no")


def _plan_value(view: HarnessView, key: str) -> Any:
    f = view.config.file("plan")
    return f.data.get(key) if f.present and not f.placeholder else None


def _label_fields(fmt: object) -> list[str] | None:
    """The fields of a pattern of the team, None for anything else (as `plan.json` allows)."""
    if not isinstance(fmt, str) or not fmt.strip() or "\n" in fmt or fmt in LABEL_FORMATS:
        return None
    try:
        parts = list(string.Formatter().parse(fmt))
    except ValueError:
        return None
    names = [n for _t, n, _s, _c in parts if n is not None]
    if not names or any(n not in LABEL_FIELDS for n in names):
        return None
    if any(spec or conv for _t, n, spec, conv in parts if n is not None):
        return None
    return names


def _open_on_purpose(view: HarnessView, c: ConnectorView, roles: bool = True) -> str:
    """The field `no`, for the pins of `c` with no wire, in pin order, once, joined by ", ": the
    short name of the pin role in `label_not_connected_roles` ("no SGND"; without the key
    signal_ground reads SGND), else the signal when `label_not_connected` names it. Without
    `roles` only the signals (the header mark after [no SGND*])."""
    patterns = _plan_value(view, "label_not_connected")
    if not isinstance(patterns, list):
        patterns = []
    named = _plan_value(view, "label_not_connected_roles") if roles else {}
    if not isinstance(named, dict):
        named = {"signal_ground": "SGND"}
    ends = {
        (cid, pin)
        for w in view.wires()
        for cid, pin in ((w.from_connector, w.from_pin), (w.to_connector, w.to_pin))
    }
    seen: list[str] = []
    for pin in c.pins:
        if (c.id, pin) in ends:
            continue
        role, sig = c.pin(pin).role, c.signals.get(pin, "")
        if role and isinstance(named.get(role), str):
            text = str(named[role])
        elif sig and any(isinstance(p, str) and fnmatchcase(sig, p) for p in patterns):
            text = sig
        else:
            continue
        if text not in seen:
            seen.append(text)
    return ", ".join("no " + t for t in seen)


def _mpn_of(view: HarnessView, c: ConnectorView) -> str:
    """The MPN of a connector: its WireViz `mpn`, else the `part_number` of its `part_id` in a
    reviewed `parts.json`, else ""."""
    own = _flat(getattr(view.harness.connectors[c.id], "mpn", None))
    if own:
        return own
    f = view.config.file("parts")
    parts = f.data.get("parts") if f.present and not f.placeholder else None
    entry = parts.get(c.meta.part_id or "") if isinstance(parts, dict) and c.meta.part_id else None
    number = entry.get("part_number") if isinstance(entry, dict) else None
    return _flat(number) if isinstance(number, (str, int, float)) else ""


def label_of(view: HarnessView, c: ConnectorView) -> str:
    """The label of a connector as the plan must show it, "" when its format gives none; worked
    out again from `plan.json` (the check of the Labels sheet, the headings and the harness
    sheet). Without a format: the typed label, else the MPN form (R100) and the field `no`."""
    fmt = _plan_value(view, "label_format")
    names = _label_fields(fmt)
    if names is None and fmt not in LABEL_FORMATS:
        fmt = None  # no format, or one that is not allowed: the default
    m = c.meta
    device, plug = m.mates_device or m.mates_harness, m.mates_connector
    if names is not None:
        assert isinstance(fmt, str)
        values = {
            "harness": view.name, "device": device or TO_FILL, "connector": plug or TO_FILL,
            "id": c.id, "type": c.type or TO_FILL, "label": m.label or TO_FILL,
            "mpn": _mpn_of(view, c) or TO_FILL,
            "no": _open_on_purpose(view, c) if "no" in names else "",
        }  # fmt: skip
        return fmt.format(**values).rstrip()
    if fmt == "sidecar" or (fmt is None and m.label):
        return m.label or ""
    no = _open_on_purpose(view, c) if fmt is None else ""  # the default ends with it (TPL-18)
    if not device and not plug:
        where = f"{view.name}:{c.id}"
    else:
        where = ":".join((view.name, device or TO_FILL, plug or TO_FILL))
    if fmt == "harness_device_connector":
        return where
    front = c.type if fmt == "type_harness_device_connector" else _mpn_of(view, c)
    return f"{front or TO_FILL} [{where}] {no}".rstrip()


def _match_key(v: Value) -> tuple[int, Value]:
    return (0, v.casefold()) if isinstance(v, str) else (1, v)


@dataclass
class _Line:
    """One near pin row: the pin, whether it is a row of the CON_ sheet (boxed), whether it has
    a wire, the wire chosen for it, the joint (the splices of its group, ` + `) and the wire
    after it, and the far end (connector, pin, the wire that ends there)."""

    pin: str
    boxed: bool
    wired: bool
    wire: WireView | None = None
    joint: str = ""
    second: WireView | None = None
    end: tuple[str, str, WireView] | None = None


class _HarnessSheet:
    """The harness sheet, worked out table by table in the order of the sheet: the header, the
    part tables, the wire of each near row, the title, the near blocks, the further wires, the
    sums per cable type and the reference pinout of each far box connector. `build()` gives it."""

    def __init__(
        self,
        view: HarnessView,
        name: str,
        mates: dict[str, _Mate],
        cons: dict[str, _Con],
        overview: str | None = None,
    ) -> None:
        self.view, self.name, self.mates, self.cons = view, name, mates, cons
        self.labels: dict[str, str] = {}
        self.overview = overview
        self.e = Expect(name, landscape=True, heading=(5, 8))
        self.splices = {c.id for c in view.connectors() if c.is_splice}
        self.wires = sorted(view.wires(), key=_order)
        self.groups = _groups(self.wires, self.splices)
        self.near, self.far = _two_ends(view)
        self.on_pin: dict[tuple[str, str], list[WireView]] = defaultdict(list)
        for w in self.wires:
            for cid, pin in ((w.from_connector, w.from_pin), (w.to_connector, w.to_pin)):
                if cid is not None and pin is not None:
                    self.on_pin[cid, pin].append(w)
        self.shielded = {c.id for c in view.cables() if c.shield}
        self.bundles = {c.id for c in view.cables() if c.category == "bundle"}
        self.cores = {c.id: c.wirecount for c in view.cables()}
        used = sorted({str(w.meta.part_id) for w in self.wires if w.meta.part_id}, key=_nat)
        given = _plan_nos(view)  # parts.json plan_no (TPL-30)
        self.number = {t: given[t] for t in used if t in given}
        free = (k for k in count(1) if k not in self.number.values())
        for t in used:
            if t not in self.number:
                self.number[t] = next(free)
        self.types = sorted(used, key=lambda t: self.number[t])
        # the blocks by the connector name, or by device and connector (TPL-27)
        self.by_device = _plan_value(view, "block_names") == "device"
        self.by_id = {c.id: c for c in view.connectors()}
        self.far_at = {c.id: K_FAR_PINS + n for n, c in enumerate(self.far)}
        self.group_at: dict[str, int] = {}
        nxt = K_FAR_PINS + len(self.far) + 1
        for c in self.far:
            if c.id in mates:
                self.group_at[c.id] = nxt
                nxt += 7
        self.last_col = K_FAR_PINS + max(len(self.far), 1) - 1
        self.e.scale_columns = (7, self.last_col)
        self.type_row: dict[str, int] = {}  # cable type -> its row in the cable type table
        self.per: dict[str, Value] = {}  # cable type -> its wires per cable
        # the rows of wires for the sums, and whether they are near rows (a wire after a joint
        # in Q and R)
        self.wire_ranges: list[tuple[int, int, bool]] = []
        self.pin_rows: list[int] = []  # the near pin rows, for Used in Row
        self.noted = False  # the yellow-row note is written once
        self.leads = any(_spliced(c) for c in view.connectors())  # TPL-04
        self.heads: list[int] = []  # the rows of the column heads of the near blocks
        self.lead_at: list[tuple[int, int, ConnectorView, str]] = []
        self.further_lead: list[tuple[int, WireView]] = []
        self.further_heads: int | None = None

    def build(self) -> Expect:
        self._header()
        r = self._connector_table(9)
        r = self._cable_type_table(r + 1)
        row = self._backshell_table(r + 1)
        plan_rows, further = self._near_rows()
        self._title()
        for n, (c, lines) in enumerate(plan_rows):
            row = self._near_block(n, row, c, lines)
        row = self._further_wires(row, further)
        sums, end = self._sums(row)
        end = self._reference_pinouts(sums, end)
        if self.leads:
            self._leads()
        self._wrap()
        self.e.print_range = f"H6:{_a(end, self.last_col)}"
        return self.e

    def _wrap(self) -> None:
        """A text below the heading rows (row 9) with a value in the cell to its right wraps
        (VIS4-12): its row is as tall as the text takes in its column."""
        e = self.e
        for (r, c), (v, _f) in e.cells.items():
            right = e.cells.get((r, c + 1))
            if r > 8 and isinstance(v, str) and v and right is not None and right[0] != "":
                e.wrapped.add((r, c))

    def _leads(self) -> None:
        """Insert the two Pigtail lead columns and fill them (TPL-04)."""
        e, view = self.e, self.view
        e.cells = {(r, _after(c)): (v, _moved(f)) for (r, c), (v, f) in e.cells.items()}
        e.opened = {(r, _after(c)): w for (r, c), w in e.opened.items()}
        e.wrapped = {(r, _after(c)) for r, c in e.wrapped}
        e.sizes = {(r, _after(c)): z for (r, c), z in e.sizes.items()}
        conditions: dict[tuple[int, int], set[tuple[str, str]]] = {}
        for (r, c), found in e.conditions.items():
            conditions[r, _after(c)] = set()
            for f, base in found:
                sheet, _, cell = base.rpartition(".")
                letters = cell.rstrip(string.digits)
                conditions[r, _after(c)].add(
                    (_moved(f), f"{sheet}.{_letters(letters)}{cell[len(letters) :]}")
                )
        e.conditions = conditions
        self.last_col = _after(self.last_col)
        e.scale_columns = (7, self.last_col)
        for r in self.heads:
            for col in LEAD_AT:
                self.wide(r, col, "Pigtail lead")
        for r, col, con, pin in self.lead_at:
            e.given(r, col, _lead(view, con, pin), "Pigtail lead")
        if self.further_heads is not None:
            self.wide(self.further_heads, LEAD_AT[0], "Pigtail leads")
        for r, w in self.further_lead:
            words = []
            for cid, pid in ((w.from_connector, w.from_pin), (w.to_connector, w.to_pin)):
                end = self.by_id.get(cid or "")
                if pid is not None and end is not None and _spliced(end):
                    words.append(f"{cid}.{pid}: {_lead(view, end, pid) or TO_FILL}")
            if words:
                e.set(r, LEAD_AT[0], "; ".join(words))
                if any(x.endswith(TO_FILL) for x in words):
                    e.opened[r, LEAD_AT[0]] = "Pigtail lead"

    # ---- small helpers

    def con_of(self, c: ConnectorView) -> _Con | None:
        return self.cons[self.mates[c.id].sheet] if c.id in self.mates else None

    def wide(self, r: int, c: int, text: str) -> None:
        self.e.set(r, c, text)
        self.e.wrapped.add((r, c))

    def copy(self, r: int, c: int, value: Value, ref: str) -> None:
        if value != "":
            self.e.set(r, c, value, ref)

    def kind(self, w: WireView) -> Value:
        return self.number[str(w.meta.part_id)] if w.meta.part_id else ""

    def far_words(self, cid: str, pin: str) -> tuple[str, str]:
        c = self.by_id[cid]
        con = self.con_of(c)
        if con is not None and pin in con.five:
            v = con.five[pin]
            return str(v[2]), v[1]
        return _word(c, pin), _function(c, pin)

    def per_cable(self, mine: list[WireView]) -> Value:
        """1 for a wire of a bundle, else the wires of `mine` in its cable; one value or none."""
        sizes = {
            1 if w.cable in self.bundles else sum(v.cable == w.cable for v in mine) for w in mine
        }
        return sizes.pop() if len(sizes) == 1 else TO_FILL

    def gauge_colours(self, r: int, mine: list[WireView]) -> None:
        gauges = sorted(
            {(f"{w.gauge} {w.gauge_unit}" if w.gauge_unit else str(w.gauge))
             for w in mine if w.gauge and not w.is_shield},
            key=_nat,
        )  # fmt: skip
        if gauges:
            self.e.set(r, 12, ", ".join(gauges))
        cores = sorted(
            {1 if w.cable in self.bundles else self.cores.get(w.cable, 0) for w in mine
             if w.cable in self.cores}
        )  # fmt: skip
        if cores:
            self.e.set(r, 14, cores[0] if len(cores) == 1 else ", ".join(map(str, cores)))
        colours = sorted({w.colour for w in mine if w.colour}, key=str.casefold)
        if colours:
            self.e.set(r, 15, ", ".join(_colour(c) for c in colours))
        self.e.set(r, 16, sum(not w.is_shield for w in mine))

    def wire_cells(
        self,
        r: int,
        w: WireView,
        at: int = K_TYPE,
        shield_at: int = K_SHIELD,
        length_at: int = K_LENGTH,
    ) -> Value:
        """Cable / Type, Shielding and the length of `w` in row `r` (the wire from the near
        pin, or with the other columns the wire after a joint); the type as shown."""
        e = self.e
        k = self.kind(w)
        e.given(r, at, k, "Cable / Type")
        s = _shielding(w, self.shielded)
        if s:
            e.set(r, shield_at, s)
        e.given(r, length_at, _mm(self.view, w), LENGTH_HEAD)
        return TO_FILL if k == "" else k

    def group(self, r: int, cid: str, p: str) -> None:
        """The five columns of the far box connector `cid` for its pin `p` in row `r`."""
        if cid not in self.group_at:
            return
        e = self.e
        col, con = self.group_at[cid], self.con_of(self.by_id[cid])
        assert con is not None
        if p not in con.five:
            e.set(r, col, _pin_cell(p))
            return
        e.set(r, col, con.five[p][0])
        for k in range(1, 5):
            self.copy(r, col + k, con.five[p][k], _far_ref(con.want.name, con.row[p], k))

    # ---- the header and the part tables

    def _header(self) -> None:
        e, view, on_pin = self.e, self.view, self.on_pin
        e.given(5, 7, _meta_text(view, "title"), "Title (WireViz metadata: title)")
        e.set(5, 13, view.name)
        revs = _revisions(view)
        e.set(5, 21, "VERSION: " + (revs[-1][0] if revs else TO_FILL))
        marks = []
        if any(
            c.pin(p).role == "signal_ground" and not on_pin.get((c.id, p))
            for c in view.connectors()
            if c.id in self.mates
            for p in c.pins
        ):
            marks.append("[no SGND*]")
        left_open: list[str] = []
        for c in sorted(view.connectors(), key=lambda x: _nat(x.id)):
            if c.is_splice:
                continue
            texts = _open_on_purpose(view, c, roles=False)
            for word in texts.split(", ") if texts else ():
                if word not in left_open:
                    left_open.append(word)
        if left_open:
            marks.append("[" + ", ".join(left_open) + "]")
        if marks:
            e.set(5, 24, " ".join(marks))
        if self.overview:
            e.set(6, 7, OVERVIEW_LINE.format(file=self.overview))
        e.set(8, 7, LENGTH_NOTE)
        for col in (8, 12):
            e.set(1, col, "Column Search String")
            e.set(2, col, "#")

    def _connector_table(self, r: int) -> int:
        """The table of the connector parts from row `r`; the row after it."""
        e, view = self.e, self.view
        e.set(r, 7, "used Connectors")
        for col, t in ((7, "No."), (8, "Part No."), (14, "Quantity"), (15, "Remark"),
                       (16, "Connectors")):  # fmt: skip
            self.wide(r + 1, col, t)
        r += 2
        parts: dict[str, list[str]] = defaultdict(list)
        for c in view.connectors():
            part = _part_of(view, c)
            if part or not c.is_splice:  # a splice or joint only with a part of its own
                parts[part].append(c.id)
        for n, part in enumerate(sorted(parts, key=lambda p: (p == "", _nat(p))), 1):
            e.set(r, 7, n)
            e.given(r, 8, part, "Part No.")
            e.set(r, 14, len(parts[part]))
            words = _description_of(view, part)
            if words:
                e.set(r, 15, words)
            self.wide(r, 16, ", ".join(sorted(parts[part], key=_nat)))
            r += 1
        return r

    def _cable_type_table(self, r: int) -> int:
        """The table of the cable types from row `r`, then a row for each cable whose wires
        have no part number; the row after it."""
        e, wires = self.e, self.wires
        e.set(r, 7, "used Cable Types")
        per_head = "Wires of the type per cable (1 in a bundle)"
        for col, t in ((7, "No."), (8, "Part No."), (12, "Gauge"), (13, "Remark"),
                       (14, "Conductors per cable"), (15, "Colours"),
                       (16, "Wires of the type in this harness"), (17, per_head),
                       (19, "Total length [mm] rear to rear")):  # fmt: skip
            self.wide(r + 1, col, t)
        r += 2
        for t in self.types:
            mine = [w for w in wires if w.meta.part_id and str(w.meta.part_id) == t]
            e.set(r, 7, self.number[t])
            e.set(r, 8, t)
            self.gauge_colours(r, mine)
            self.per[t] = self.per_cable(mine)
            e.given(r, 17, self.per[t], per_head)
            self.type_row[t] = r
            r += 1
        loose = [w for w in wires if not w.meta.part_id and not w.is_shield]
        for cable in sorted({w.cable for w in loose}, key=_nat):
            mine = [w for w in loose if w.cable == cable]
            e.given(r, 8, None, "Part No.")
            self.gauge_colours(r, mine)
            e.set(r, 13, f"{cable}: {', '.join(w.id for w in mine)} without part_id")
            e.set(r, 17, self.per_cable(mine))
            r += 1
        return r

    def _backshell_table(self, r: int) -> int:
        """The (empty) table of the backshells from row `r`; the first row of the blocks."""
        self.e.set(r, 7, "used Backshells")
        for col, t in ((7, "No."), (8, "Part No."), (14, "Quantity"), (15, "Remark")):
            self.wide(r + 1, col, t)
        self.e.set(r + 2, 8, "No backshells.")
        return r + 4

    # ---- the wire of each near row, and the title

    def _near_rows(self) -> tuple[list[tuple[ConnectorView, list[_Line]]], list[WireView]]:
        """The pin rows of each near connector with the wire each one takes (the first free
        wire whose group reaches a far connector), and the wires no row takes."""
        far_rank = {c.id: n for n, c in enumerate(self.far)}
        taken: set[str] = set()
        plan_rows: list[tuple[ConnectorView, list[_Line]]] = []
        for c in self.near:
            con = self.con_of(c)
            if con is None:
                pins = [(p, False) for p in (_icd_order(c) or _rows_order(c) or list(c.pins))]
            else:
                pins = [(p, True) for p in (con.order or list(con.row))]
                pins += [
                    (p, False) for p in c.pins if p not in con.row and self.on_pin.get((c.id, p))
                ]
            lines: list[_Line] = []
            for p, boxed in pins:
                line = _Line(p, boxed, bool(self.on_pin.get((c.id, p))) if boxed else True)
                lines.append(line)
                for w in self.on_pin.get((c.id, p), []):
                    if w.id in taken:
                        continue
                    g = self.groups[w.id]
                    if not any(x[0] in far_rank for x in _pins_of(g, self.splices)):
                        continue
                    self._take(line, w, far_rank, taken)
                    break
            plan_rows.append((c, lines))
        return plan_rows, [w for w in self.wires if w.id not in taken]

    def _take(self, line: _Line, w: WireView, far_rank: dict[str, int], taken: set[str]) -> None:
        """Row `line` takes the wire `w`; through a joint (the splices of its group) also the
        first wire of the group to a far pin that no row has, in far, pin and wire order."""
        g = self.groups[w.id]
        line.wire = w
        taken.add(w.id)
        met = {cid for v in g for cid in (v.from_connector, v.to_connector) if cid in self.splices}
        free = [
            (far_rank[cid], _nat(pin), k, cid, pin, v)
            for k, v in enumerate(g)
            for cid, pin in ((v.from_connector, v.from_pin), (v.to_connector, v.to_pin))
            if cid in far_rank and pin is not None and (v.id not in taken or v is w)
        ]
        best = min(free, key=lambda f: f[:3]) if free else None
        if met:
            line.joint = " + ".join(sorted(met, key=_nat))
            if best is not None:
                line.second = best[5]
                taken.add(best[5].id)
        if best is not None:
            line.end = (best[3], best[4], best[5])

    def _far_title(self, f: ConnectorView) -> str:
        m = self.mates[f.id]
        return f"{m.device}-{m.plug}" if self.by_device else f.id

    def _side_text(self, cs: list[ConnectorView]) -> str:
        """The text of one side of the title."""
        return " + ".join(
            self.mates[c.id].device if self.con_of(c) is not None and self.by_device else c.id
            for c in cs
        )

    def _title(self) -> None:
        """H8, a text: no formula in the heading rows (LibreOffice shows 0 for it, VIS4-02)."""
        e = self.e
        near_t = self._side_text(self.near)
        far_t = self._side_text(self.far)
        value = f"Harness {e.cells[5, 7][0]}-{self.view.name}: {near_t}"
        if far_t:
            value += f" <–> {far_t}"
        e.set(7, 7, value)
        e.sizes[7, 7] = 14

    # ---- the near blocks

    def _near_block(self, n: int, row: int, c: ConnectorView, lines: list[_Line]) -> int:
        """The block of the near connector `c` from `row` (the `n`-th block); the next row."""
        con = self.con_of(c)
        top = self._block_head(n, row, c, con)
        first_pin = top + 1
        above = ""
        for k, line in enumerate(lines):
            # a run of rows into one joint names it on its first row; a row with no wire after
            # the joint names it always
            name = line.joint and (line.second is None or line.joint != above)
            self._pin_line(first_pin + k, c, con, line, bool(name))
            above = line.joint
        last = first_pin + max(len(lines), 1) - 1
        self.e.blocks.append((row, last))
        if lines:
            self.wire_ranges.append((first_pin, last, True))
            self.pin_rows.extend(range(first_pin, first_pin + len(lines)))
            self._block_conditions(first_pin, last)
        return last + 2

    def _block_head(self, n: int, row: int, c: ConnectorView, con: _Con | None) -> int:
        """The name, the part link, the ICD, the two side titles and the column heads of a
        block; the row of the heads."""
        e, view, mates = self.e, self.view, self.mates
        mate = mates.get(c.id)
        e.set(row, 1, f"{mate.device}-{mate.plug}" if mate and self.by_device else c.id)
        e.sizes[row, 1] = 14
        link = _link_of(view, c)
        if link:
            e.set(row + 1, 7, f"Part link: {link}")
        if con is not None and c.meta.icd_doc:
            e.set(row + 2, 1, str(c.meta.icd_doc))
        if con is not None:
            e.set(row + 3, 5, "Device Side")
            e.set(row + 4, 1, f"Data from {con.want.name}")
            e.set(row + 4, 5, con.description, _far_ref(con.want.name, 10, 1))
        e.set(row + 3, 7, "Harness Side")
        self._head(row + 4, 7, c)
        if self.far:  # the head of each far connector over its pin column (R111)
            e.set(row + 3, self.far_at[self.far[0].id], "Harness Side")
            for f in self.far:
                self._head(row + 4, self.far_at[f.id], f)
                e.wrapped.add((row + 4, self.far_at[f.id]))  # it stays in its column
        top = row + 5
        if con is not None:
            for k, t in enumerate(DEVICE_HEAD):
                self.wide(top, 1 + k, t)
            if con.face is not None:
                self.wide(top, 0, "Pin row")
        for k, t in enumerate(SIDE_HEAD):
            self.wide(top, 7 + k, t)
        self.heads.append(top)
        for f in self.far:
            fcon = self.con_of(f)
            self.wide(top, self.far_at[f.id], f"Pinout (of {mates[f.id].device if fcon else f.id})")
            if n == 0 and fcon is not None:
                col = self.group_at[f.id]
                e.set(top - 3, col, self._far_title(f))
                e.sizes[top - 3, col] = 14
                e.set(top - 2, col, "Device Side")
                e.set(top - 1, col, f"Data from {fcon.want.name}")
                for k, t in enumerate(CON_HEAD):
                    self.wide(top, col + k, t)
        return top

    def _head(self, r: int, col: int, c: ConnectorView) -> None:
        """The head of connector `c` at (r, col): its plan label, else TYPE [HARNESS:DEVICE:
        CONNECTOR] as a formula over its CON sheet, else TYPE [HARNESS:ID]."""
        e, view, mate, con = self.e, self.view, self.mates.get(c.id), self.con_of(c)
        typ = " ".join(x for x in (c.type, c.subtype) if x) or TO_FILL
        if c.id not in self.labels:  # once per connector: it heads a column in every block
            self.labels[c.id] = label_of(view, c)
        label = self.labels[c.id]
        if label:
            e.set(r, col, label)
        elif con is not None and mate is not None:
            e.set(
                r, col, f"{typ} [{view.name}:{mate.device}:{mate.plug}]",
                '"' + (typ + " [").replace('"', '""') + '"&[.N6]&":"&'
                + _far_ref(con.want.name, 0, 1) + '&":"&' + _far_ref(con.want.name, 1, 1) + '&"]"',
            )  # fmt: skip
        else:
            e.set(r, col, f"{typ} [{view.name}:{c.id}]")

    def _pin_line(
        self, r: int, c: ConnectorView, con: _Con | None, line: _Line, name: bool
    ) -> None:
        """Row `r` of a near pin: the device side, the harness side, the joint, the wire after
        it and the far end."""
        e = self.e
        p = line.pin
        if line.boxed and con is not None:
            at, five = con.row[p], con.five[p]
            e.set(r, 1, five[0], _far_ref(con.want.name, at, 0))
            for j in range(1, 5):
                self.copy(r, 1 + j, five[j], _far_ref(con.want.name, at, j))
            if con.face is not None:
                self.copy(r, 0, con.face[p], _far_ref(con.want.name, at, 5))
            if not line.wired:
                if not self.noted:
                    e.set(r, 8, "Not connected pins will be marked yellow")
                    self.noted = True
                return
            e.set(r, 7, five[0], _ref(r, 1))
            self.copy(r, 8, five[1], _ref(r, 2))
            self.copy(r, 9, five[2], _ref(r, 3))
            self.copy(r, K_LEVEL, five[3], _ref(r, 4))
        else:
            e.set(r, 7, _pin_cell(p))
            if _function(c, p):
                e.set(r, 8, _function(c, p))
            word = _word(c, p)
            if word:
                e.set(r, 9, word)
            if c.pin(p).level:
                e.set(r, K_LEVEL, str(c.pin(p).level))
        w = line.wire
        if w is None:
            return
        e.given(r, K_COLOR, _colour(w.colour), "Color")
        if _spliced(c):
            self.lead_at.append((r, LEAD_AT[0], c, p))
        shown = self.wire_cells(r, w)
        if name:
            e.set(r, K_JOINT, line.joint)
        typed_at = K_TYPE
        if line.second is not None:
            e.given(r, K2_COLOR, _colour(line.second.colour), "Color")
            shown = self.wire_cells(r, line.second, K2_TYPE, K2_SHIELD, K2_LENGTH)
            typed_at = K2_TYPE
        if line.end is None:
            return
        cid, pin, v = line.end
        e.set(r, self.far_at[cid], _pin_cell(pin))
        e.set(r, K_FAR_TYPE, shown, _ref(r, typed_at))
        e.given(r, K_FAR_COLOR, _colour(v.colour), "Color")
        if _spliced(self.by_id[cid]):
            self.lead_at.append((r, LEAD_AT[1], self.by_id[cid], pin))
        fcon = self.con_of(self.by_id[cid])
        if fcon is not None and pin in fcon.five:
            self.copy(r, K_FAR_DIR, fcon.five[pin][2], _far_ref(fcon.want.name, fcon.row[pin], 2))
            self.copy(r, K_FAR_FN, fcon.five[pin][1], _far_ref(fcon.want.name, fcon.row[pin], 1))
        else:
            word, fn = self.far_words(cid, pin)
            if word:
                e.set(r, K_FAR_DIR, word)
            if fn:
                e.set(r, K_FAR_FN, fn)
        self.group(r, cid, pin)

    def _block_conditions(self, first_pin: int, last: int) -> None:
        """The conditional styles of a block: GND against PWR, and the two search boxes."""
        e, name = self.e, self.name
        for col in (9, K_FAR_DIR):
            a, b = _ref(first_pin, 9), _ref(first_pin, K_FAR_DIR)
            pa = f'OR({a}="PWR";{a}="PWR-IN";{a}="PWR-OUT")'
            pb = f'OR({b}="PWR";{b}="PWR-IN";{b}="PWR-OUT")'
            gnd = f'OR(AND({a}="GND";{pb});AND({b}="GND";{pa}))'
            for x in range(first_pin, last + 1):
                e.conditions.setdefault((x, col), set()).add(
                    (gnd, f"{_quoted(name)}.{_a(first_pin, col)}")
                )
        for col in (8, 12):
            box = f"[.${_col(col)}$3]"
            search = f'IF({box}="";0;ISNUMBER(SEARCH({box};{_ref(first_pin, col)})))'
            for x in range(first_pin, last + 1):
                e.conditions.setdefault((x, col), set()).add(
                    (search, f"{_quoted(name)}.{_a(first_pin, col)}")
                )

    # ---- the further wires, the sums and the reference pinouts

    def _further_wires(self, row: int, further: list[WireView]) -> int:
        """The table of the wires that no near row takes, from `row`; the next row."""
        if not further:
            return row
        e = self.e
        e.set(row, 7, "Further wires")
        for col, t in ((7, "Wire"), (8, "From"), (9, "To"), (10, "Color"), (11, "Cable / Type"),
                       (12, "Shielding / (Grouping)"), (13, LENGTH_HEAD)):  # fmt: skip
            self.wide(row + 1, col, t)
        self.further_heads = row + 1
        start = row + 2
        for k, w in enumerate(further):
            r = start + k
            e.set(r, 7, w.id)
            e.set(
                r, 8, "open end" if w.from_connector is None else f"{w.from_connector}.{w.from_pin}"
            )
            e.set(r, 9, "open end" if w.to_connector is None else f"{w.to_connector}.{w.to_pin}")
            e.given(r, 10, _colour(w.colour), "Color")
            if any(_spliced(self.by_id.get(x or "")) for x in (w.from_connector, w.to_connector)):
                self.further_lead.append((r, w))
            self.wire_cells(r, w)
        self.wire_ranges.append((start, start + len(further) - 1, False))
        return start + len(further) + 1

    def _sums(self, row: int) -> tuple[int, int]:
        """The total length of each cable type from `row`; its first and its last row."""
        e = self.e
        sums = row
        e.set(row, 7, "Total length of each cable type")
        for col, t in ((7, "No."), (8, "Part No."), (13, "Total length [mm]")):
            self.wide(row + 1, col, t)
        r = row + 1
        for t in self.types:
            n = self.number[t]
            r += 1
            total, missing = Fraction(0), 0
            for a, b, near in self.wire_ranges:
                for x in range(a, b + 1):
                    for tc, lc in ((11, 13), (16, 17)) if near else ((11, 13),):
                        if e.cells.get((x, tc), ("", ""))[0] != n or (x, lc) not in e.cells:
                            continue
                        got = e.cells[x, lc][0]
                        if isinstance(got, str):
                            missing += 1
                        else:
                            total += Fraction(repr(got))
            e.set(r, 7, n)
            e.set(r, 8, t)
            wires_in = self.per[t]
            if isinstance(wires_in, str) or missing:
                e.given(r, 13, None, "Total length [mm]")
            else:
                whole = float(total / Fraction(repr(wires_in)))
                shown: Value = int(whole) if whole.is_integer() else round(whole, 9)
                terms = "+".join(
                    f"SUMIF([.{t}{a + 1}:.{t}{b + 1}];[.H{r + 1}];[.{n_}{a + 1}:.{n_}{b + 1}])"
                    for a, b, near in self.wire_ranges
                    for t, n_ in ((("L", "N"), ("Q", "R")) if near else (("L", "N"),))
                )
                e.set(r, 13, shown, f"({terms})/[.R{self.type_row[t] + 1}]")
            if missing:
                e.set(r, 14, f"{missing} wire{'s' if missing != 1 else ''} without a length")
            e.set(self.type_row[t], 19, e.cells[r, 13][0], f"[.N{r + 1}]")
        return sums, r

    def _reference_pinouts(self, sums: int, end: int) -> int:
        """The reference pinout of each far box connector, next to the sums; the last row."""
        e, pin_rows = self.e, self.pin_rows
        for f in self.far:
            if f.id not in self.group_at:
                continue
            col, con = self.group_at[f.id], self.con_of(f)
            assert con is not None
            e.set(sums, col, self._far_title(f))
            e.sizes[sums, col] = 14
            if f.meta.icd_doc:
                e.set(sums + 1, col, str(f.meta.icd_doc))
            # the line of the team template over the reference pinout (R111)
            mate = self.mates[f.id]
            source = self.view.connector(mate.source)  # the connector the CON sheet shows
            order = (
                "the pin order of the ICD (sidecar icd_order)"
                if source is not None and source.meta.icd_order
                else "the pin order of the harness (no ICD pin order given, sidecar icd_order)"
            )
            e.set(sums + 2, col, f"{mate.device} Reference Pinout Sorted from Source: {order}")
            e.set(sums + 3, col, f"Data from {con.want.name}")
            for k, t in enumerate((*CON_HEAD, "Used in Row")):
                self.wide(sums + 4, col + k, t)
            lo, hi = (pin_rows[0], pin_rows[-1]) if pin_rows else (0, -1)
            first_at: dict[tuple[int, Value], int] = {}
            for x in range(lo, hi + 1):
                held = e.cells.get((x, col))
                if held is not None and held[0] != "":
                    first_at.setdefault(_match_key(held[0]), x)
            r = sums + 4
            for p in con.row:
                r += 1
                five = con.five[p]
                e.set(r, col, five[0], _far_ref(con.want.name, con.row[p], 0))
                for j in range(1, 5):
                    self.copy(r, col + j, five[j], _far_ref(con.want.name, con.row[p], j))
                if hi < lo:
                    continue
                seen = first_at.get(_match_key(five[0]))
                m = f"MATCH({_ref(r, col)};[.{_a(lo, col)}:.{_a(hi, col)}];0)"
                e.set(r, col + 5, "" if seen is None else seen + 1, f'IF(ISNA({m});"";{m}+{lo})')
            end = max(end, r)
        return end


def _harness(
    view: HarnessView,
    name: str,
    mates: dict[str, _Mate],
    cons: dict[str, _Con],
    overview: str | None = None,
) -> Expect:
    return _HarnessSheet(view, name, mates, cons, overview).build()


# ---- Cover, Change_Register, Notes ---------------------------------------------------------------


COVER_FIELDS = ("harness", "kind", "pn", "revision", "title", "change")


def _cover_text(view: HarnessView, key: str) -> str | None:
    """A text of the cover from `plan.json` (a reviewed file), with the values of its fields in
    braces; None when it is not given, is no such text, or a field has no value."""
    f = view.config.file("plan")
    text = f.values().get(key) if f.usable else None
    if not isinstance(text, str) or not text.strip() or "\n" in text or text != text.strip():
        return None
    revs = _revisions(view)
    values = {
        "harness": view.name,
        "kind": view.meta.harness.kind or "",
        "pn": _meta_text(view, "pn"),
        "revision": revs[-1][0] if revs else "",
        "title": _meta_text(view, "title") or view.name,
        "change": view.meta.changes[-1].version if view.meta.changes else "",
    }
    out: list[str] = []
    for literal, name, spec, conv in _formatter_parts(text):
        out.append(literal)
        if name is None:
            continue
        if name not in COVER_FIELDS or spec or conv or not values[name]:
            return None
        out.append(values[name])
    return "".join(out)


def _cover_given(view: HarnessView, key: str) -> bool:
    """True when a reviewed plan.json gives the cover text `key` in a form that it takes."""
    text = _plan_value(view, key)
    if not isinstance(text, str) or not text.strip() or "\n" in text or text != text.strip():
        return False
    return all(
        n is None or (n in COVER_FIELDS and not s and not c)
        for _l, n, s, c in _formatter_parts(text)
    )


def _formatter_parts(text: str) -> list[tuple[str, str | None, str | None, str | None]]:
    try:
        return list(string.Formatter().parse(text))
    except ValueError:
        return [("", "\x00", None, None)]  # not a field: no text


def _cover(view: HarnessView, tool_line: str) -> Expect:
    e = Expect("Cover", landscape=False, print_range="A2:F40")
    revs = _revisions(view)
    doc_no = _cover_text(view, "cover_document_number")
    release = _cover_text(view, "cover_release")
    for r, label, value in ((1, "Doc.-No.", doc_no), (2, "Version", revs[-1][0] if revs else None),
                            (3, "Release", release)):  # fmt: skip
        e.set(r, 4, label)
        e.given(r, 5, value, label)
    kind = view.meta.harness.kind
    for r, label, value in (
        (4, "Part No.", _meta_text(view, "pn")),
        (5, "Harness label", view.meta.harness.label or ""),
        (
            6,
            "Harness kind",
            f"{kind} ({view.config.types.kind_name(kind) or kind})" if kind else "",
        ),
        (7, "Sub-Version", view.meta.changes[-1].version if view.meta.changes else ""),
    ):
        if value:
            e.set(r, 4, label)
            e.set(r, 5, value)
    last = _cover_fields(e, view)
    if last > 40:
        e.print_range = f"A2:F{last}"
    # A17 and A19 (TPL-24): plan.json cover_title and cover_plan_line when given, else the title
    # and the plan line; a field of them without a value: to fill in
    for r, key, default, what in (
        (16, "cover_title", _meta_text(view, "title") or view.name,
         "Cover title (plan.json cover_title: a field has no value)"),
        (18, "cover_plan_line", f"{view.name} Harness Plan",
         "Cover plan line (plan.json cover_plan_line: a field has no value)"),
    ):  # fmt: skip
        if _cover_given(view, key):
            e.given(r, 0, _cover_text(view, key), what)
        else:
            e.set(r, 0, default)
    if _meta_text(view, "description"):
        e.set(19, 0, _meta_text(view, "description"))
    company = company_text(_meta_text(view, "company"))  # a logo tag gives no text
    e.given(20, 0, company or _cover_text(view, "cover_company"), "Company")
    e.set(22, 0, tool_line)
    e.set(
        23,
        0,
        "This file is written by Harness Design Studio. An export overwrites it; work on a copy.",
    )
    e.set(24, 0, "Provided as is, without warranty (GPL-3.0). Verify before use.")
    e.set(35, 2, "Contact Information")
    e.given(36, 3, _cover_text(view, "cover_contact"), "Contact Information")
    return e


def _field_cell(value: str | int | float | None, unit: str) -> str:
    """An own field of the harness as the cover shows it: the text, or the number (at most six
    decimals, no trailing zeros) with its unit."""
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    shown = ("%.6f" % round(float(value), 6)).rstrip("0").rstrip(".")  # noqa: UP031
    shown = "0" if shown in ("", "-0") else shown
    return f"{shown} {unit}" if unit else shown


def _cover_fields(e: Expect, view: HarnessView) -> int:
    """The own fields of the harness (R74): those of its kind, then the values of fields the
    project does not list; rows 9 to 16, then 27 to 35, then from row 39 on. Returns the last
    row (1-based; 0: none)."""
    kind = view.meta.harness.kind
    values = dict(view.meta.harness.fields)
    wanted = [f for f in view.config.types.harness_fields if not f.kinds or kind in f.kinds]
    rows = [(f"{f.name} [{f.unit}]" if f.unit else f.name, _field_cell(values.get(f.name), f.unit))
            for f in wanted]  # fmt: skip
    names = {f.name for f in wanted}
    rows += [(k, _field_cell(v, "")) for k, v in view.meta.harness.fields if k not in names]
    places = [*range(8, 16), *range(26, 35)]
    last = 0
    for n, (label, value) in enumerate(rows):
        r = places[n] if n < len(places) else 38 + n - len(places)
        e.set(r, 4, label)
        e.given(r, 5, value, label)
        last = r + 1
    return last


def _register(view: HarnessView, harness: str) -> Expect:
    e = Expect("Change_Register", landscape=True)
    e.set(1, 1, f"Change register of {view.name}")
    for k, t in enumerate(("Version", "Sub-Version", "Date", "Name", "Sheets", "Description")):
        e.set(3, 1 + k, t)
    heads = ("Version", "Sub-Version", "Date", "Name", "Sheets", "Description")
    rows: list[tuple[str | None, ...]] = []
    keys = []
    for key, rec in _revisions(view):
        keys.append(key)
        rows.append((key, "", _flat(rec.get("date")), _flat(rec.get("name")), harness,
                     _flat(rec.get("changelog"))))  # fmt: skip
        rows += [_change_row(c, harness) for c in view.meta.changes if c.revision == key]
    rows += [_change_row(c, harness) for c in view.meta.changes if c.revision not in keys]
    for n, row in enumerate(rows):
        for k, v in enumerate(row):
            if v is None:  # the change register (R110): a date, name or text nobody typed
                e.given(4 + n, 1 + k, None, f"{heads[k]} of {row[1]}")
            elif v != "":
                e.set(4 + n, 1 + k, v)
    if not rows:
        e.set(4, 1, "No entry in the change register or the revisions of this harness yet "
                    "(Design > Change register…, WireViz metadata: revisions).")  # fmt: skip
    e.print_range = f"B4:G{4 + max(len(rows), 1)}"
    return e


def _change_row(c: Any, harness: str) -> tuple[str | None, ...]:
    """A row of the sidecar change register (R110) on the sheet Change_Register: revision,
    version, date, by, sheets (else the harness sheet), text."""
    by = _flat(c.by) if c.by else None
    text = _flat(c.text) if c.text else None
    return (c.revision or "", c.version, c.date or None, by, _flat(c.sheets) or harness, text)


def _team_notes(view: HarnessView) -> list[tuple[str | None, list[str]]]:
    """plan.json notes of a reviewed file: (None, [line]) for a text, (heading, lines) for a
    group; [] when the value is not such a list."""
    team = _plan_value(view, "notes")
    if not isinstance(team, list) or not team:
        return []
    out: list[tuple[str | None, list[str]]] = []
    for t in team:
        if isinstance(t, str) and t.strip():
            out.append((None, [t]))
            continue
        if not isinstance(t, dict) or sorted(t) != ["heading", "lines"]:
            return []
        head, said = t["heading"], t["lines"]
        if not (isinstance(head, str) and head.strip() and isinstance(said, list) and said):
            return []
        if not all(isinstance(x, str) and x.strip() for x in said):
            return []
        out.append((head, list(said)))
    return out


def _team_rows(e: Expect, team: list[tuple[str | None, list[str]]], r: int, col: int) -> int:
    """The team notes under "Team notes" from row `r` in column `col`; the row after them."""
    e.set(r, col, "Team notes")
    r += 1
    for k, (heading, said) in enumerate(team):
        if heading is not None:
            r += 1 if k else 0
            e.set(r, col, heading)
            r += 1
        for t in said:
            e.set(r, col, t)
            r += 1
    return r


def _code_table(e: Expect, view: HarnessView, name: str, cons: list[ConnectorView], r: int) -> int:
    """The table of one pigtail colour code from row `r` in B and C: the heading, Used by with
    the lead length of each connector (R111: as typed; to fill in for spliced leads without one;
    `not spliced` else), Pin and Color, then the source; the row after it."""
    e.set(r, 1, f"{name} pigtail colour code")
    e.set(r + 1, 1, "Used by")
    e.set(r + 1, 2, "Lead length")
    r += 2
    for c in cons:
        e.set(r, 1, c.id)
        if c.meta.pigtail_length:
            e.set(r, 2, str(c.meta.pigtail_length))
        elif c.meta.pigtail_splice:
            e.given(
                r, 2, None, f"the length of the pigtail leads of {c.id} (sidecar pigtail_length)"
            )
        else:
            e.set(r, 2, "not spliced")
        r += 1
    code = view.config.types.colour_code(name)
    if code is None:
        e.given(r, 1, None, f"the colours of the pigtail colour code {name} "
                "(config/types.json colour_codes)")  # fmt: skip
        return r + 1
    numbers = [int(p) for c in cons for p in c.pins if p.isascii() and p.isdigit()]
    top = max((n for n in numbers if n >= 1), default=0) or len(code.colours)
    top = min(top, len(code.colours))
    e.set(r, 1, "Pin")
    e.set(r, 2, "Color")
    for n in range(1, top + 1):
        colour = code.colours[n - 1]
        words = [colour[i : i + 2] for i in range(0, len(colour), 2)]
        e.set(r + n, 1, n)
        e.set(r + n, 2, "/".join(COLOUR_NAMES.get(w, w).capitalize() for w in words))
    r += top + 1
    e.given(r, 1, code.source, f"the source of the pigtail colour code {name}")
    return r + 1


def _notes(view: HarnessView) -> Expect:
    e = Expect("Notes", landscape=False, least_scale=80)  # one page tall down to 80 % (VIS4-18)
    e.set(1, 1, "Notes")
    lines = list(LEGEND)
    if any(_spliced(c) for c in view.connectors()):  # the lead columns (TPL-04)
        lines = [x.replace("M3 (Shielding)", "N3 (Shielding)") for x in lines]
        at = next(i for i, x in enumerate(lines) if x.startswith("Color: "))
        lines.insert(at + 1, LEAD_LINE)
    team = _team_notes(view)
    # the pigtail colour codes of the connectors (R94), in the natural order of first use
    users: dict[str, list[ConnectorView]] = {}
    for c in sorted(view.connectors(), key=lambda x: _nat(x.id)):
        if c.meta.pigtail:
            users.setdefault(c.meta.pigtail, []).append(c)
    if users and _plan_value(view, "notes_layout") != "stacked":
        # R111: the tables in B and C, the team notes beside them in E, the legend under both
        r = 4
        for name, cons in users.items():
            r = _code_table(e, view, name, cons, r) + 1
        if team:
            r = max(r, _team_rows(e, team, 4, 4) + 1)
        e.set(r, 1, "Legend of Harness Design Studio")
        for n, line in enumerate(lines):
            e.set(r + 1 + n, 1, line)
        return e
    # the team notes first (TPL-26): plain lines and headed groups, then the legend's heading
    r = 4
    if team:
        r = _team_rows(e, team, r, 1)
        e.set(r + 1, 1, "Legend of Harness Design Studio")
        r += 2
    for n, line in enumerate(lines):
        e.set(r + n, 1, line)
    r += len(lines) + 1
    for name, cons in users.items():
        r = _code_table(e, view, name, cons, r) + 1
    return e


def front_expected(view: HarnessView, tool_line: str, overview: str | None = None) -> list[Expect]:
    """The sheets of the 5.3 layout as they must be, in their order; `tool_line` is the line of
    the versions on the Cover ("Harness Design Studio X, WireViz Y"); `overview` the file of the
    connection overview PDF that the harness sheet names in H7 (R102), None for none."""
    name = harness_sheet(view)
    mates = _mates(view, name)
    sheets: dict[str, _Mate] = {}
    for m in mates.values():
        sheets.setdefault(m.sheet, m)
    cons = {s: _con(view, m) for s, m in sheets.items()}  # natural order of the device connectors
    return [
        _cover(view, tool_line),
        _register(view, name),
        _harness(view, name, mates, cons, overview),
        _notes(view),
        *(c.want for c in cons.values()),
    ]


__all__ = ["Expect", "front_expected", "harness_sheet"]
