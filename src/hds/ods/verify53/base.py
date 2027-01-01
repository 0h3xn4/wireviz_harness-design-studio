# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The words, places and legend of the sheets of the 5.3 layout stated a second time, the helpers
for cells and formulas, and what a sheet must hold (`Expect`).

The base of `hds.ods.verify53` (roadmap R120): it imports no other module of the package."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from fractions import Fraction
from itertools import groupby
from typing import Any

from hds.adapter import ConnectorView, HarnessView, WireView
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
    "(metadata: revisions) and the sub-versions of its change register (Design > Change "
    "register… in the Workbench); it is not typed into this file.",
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
# the harness sheet prints on A3 landscape (VIS10-20): its printable width and height
A3_LANDSCAPE_MM, A3_PAGE_HEIGHT_MM = 399, 262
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
    paper: str = "A4"  # "A4" or "A3" (the harness sheet, landscape, VIS10-20)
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
        if self.paper == "A3":
            return A3_LANDSCAPE_MM
        return LANDSCAPE_MM if self.landscape else PORTRAIT_MM

    def page_height_mm(self) -> int:
        return A3_PAGE_HEIGHT_MM if self.paper == "A3" else PAGE_HEIGHT_MM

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
        room = Fraction(self.page_height_mm() * 100, scale) - sum(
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
