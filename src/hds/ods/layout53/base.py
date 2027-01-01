# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The words, columns, styles and the legend of the sheets of the 5.3 layout, and the helpers they
share: the cell values, the moved formulas, the print scales, the revisions and the sheet names.

The base of `hds.ods.layout53` (roadmap R120): it imports no other module of the package."""

from __future__ import annotations

import math
import re
from collections.abc import Sequence
from typing import Any

from hds.adapter import ConnectorView, HarnessView, WireView
from hds.ods.fit import CELL_PAD_MM, height_mm
from hds.ods.odf import Cell, Style, column, sheet_ref
from hds.ods.plan import (
    PAGE_WIDTH_MM,
    SHEETS,
    TO_FILL,
)
from hds.pin_rows import natural_key

COVER, REGISTER, NOTES = "Cover", "Change_Register", "Notes"
SUB_VERSION = "Sub-Version"  # the Cover row of the latest change of the register (R110)
CON_PREFIX = "CON_"
HARNESS_PREFIX = "Harness_"  # before a harness name that reads as another sheet
OVERWRITE_TEXT = (
    "This file is written by Harness Design Studio. An export overwrites it; work on a copy."
)
NOTICE = "Provided as is, without warranty (GPL-3.0). Verify before use."
NOT_CONNECTED_TEXT = "Not connected pins will be marked yellow"
TEAM_NOTES = "Team notes"  # the heading of the lines of plan.json notes on Notes (R103)
LEGEND_HEAD = "Legend of Harness Design Studio"  # under the team notes (R104 TPL-26)
PIGTAIL_HEADING = "{code} pigtail colour code"  # a table of the Notes sheet (R94)
PIGTAIL_USED_HEAD = "Used by"  # the connectors of a pigtail table (R94) and their lead length
LEAD_LENGTH_HEAD = "Lead length"  # sidecar pigtail_length (R111)
LEAD_LENGTH_WHAT = "the length of the pigtail leads of {cid} (sidecar pigtail_length)"
LEADS_NOT_SPLICED = "not spliced"  # the leads are the harness wires: their lengths count
PIGTAIL_WHAT = "the colours of the pigtail colour code {code} (config/types.json colour_codes)"
PIGTAIL_SOURCE_WHAT = "the source of the pigtail colour code {code}"
NO_SGND = "[no SGND*]"
USED_IN = "Connectors"  # the IDs of the connectors of a row of used Connectors (TPL-16)
SEARCH_LABEL = "Column Search String"
SEARCH_TEXT = "#"
SEARCH_ROW = 2  # 0-based: the row of the search boxes I3 and M3
# H7 of the harness sheet names the PDF of the connection overview when the export writes one
# (roadmap R102: the owner prefers the PDF to a picture in the plan)
OVERVIEW_ROW = 6
OVERVIEW_LINE = "Connection overview: {file} (one page per harness, with the pin faces)"
NO_BACKSHELLS = "No backshells."
NO_REVISION = (
    "No entry in the change register or the revisions of this harness yet (Design > Change "
    "register…, WireViz metadata: revisions)."
)
PLAN_LINE = "{name} Harness Plan"
LENGTH_NOTE = (
    "Lengths [mm] run from rear to rear: the cable length of WireViz less the depth (depth_mm) "
    "of each end that is measured to the face (sidecar length_to).\n"
    "A length that cannot be worked out (no length, no length_to, no depth or a unit other "
    "than mm, cm or m) reads to fill in."
)
# The Direction word of a pin: the sidecar role first, then the direction; role power with the
# direction in or out is PWR-IN or PWR-OUT (R104 TPL-13).
ROLE_WORDS = {
    "power": "PWR",
    "return": "PWR-RET",
    "ground": "GND",
    "signal_ground": "SGND",
    "shield": "SHIELD",
    "spare": "",
}
DIRECTION_WORDS = {"in": "IN", "out": "OUT", "bidir": "IN/OUT", "passive": "PASSIVE"}
POWER_WORDS = {"in": "PWR-IN", "out": "PWR-OUT"}  # role power with a direction
POWER_CELL_WORDS = ("PWR", *POWER_WORDS.values())  # GND against one of these shows in red
DEVICE_VIEW = "Direction (device view)"  # the harness side: the direction of the device pin

_BLUE, _GREY, _LIGHT, _RED = "#9bc2e6", "#dddddd", "#eeeeee", "#ce181e"
_YELLOW, _AMBER, _REGISTER = "#ffff99", "#ffe699", "#83caff"
TITLE = Style(bold=True, size_pt=14)
BIG = Style(bold=True, size_pt=20, align="center", wrap=True)  # a long title wraps (VIS4-11)
BIG_FILL = Style(bold=True, size_pt=20, align="center", background=_AMBER, wrap=True)
CENTRE = Style(align="center", wrap=True)
# the bordered cells keep CELL_PAD_MM from their borders: `1|Red (RD)` read as `1Red` (CHK-C04)
_PAD = CELL_PAD_MM
HEAD = Style(bold=True, background=_BLUE, border=True, wrap=True, padding_mm=_PAD)
BOLD = Style(bold=True)
GREY = Style(background=_GREY, border=True, padding_mm=_PAD)
TYPED = Style(colour=_RED, background=_LIGHT, border=True, padding_mm=_PAD)
FILL = Style(background=_AMBER, border=True, padding_mm=_PAD)
YELLOW = Style(background=_YELLOW, border=True, padding_mm=_PAD)
BOX = Style(border=True, padding_mm=_PAD)
RED_BOLD = Style(bold=True, colour=_RED)
REGISTER_HEAD = Style(bold=True, background=_REGISTER, border=True, padding_mm=_PAD)
WRAP = Style(wrap=True)
WRAP_BOX = Style(border=True, wrap=True, padding_mm=_PAD)
LEFT = Style(align="start")
NOTE = Style(italic=True)

# The columns of the harness sheet (0-based), in the order of the team template (R103): the
# device side B:F, the harness side H:N (the wire from the near pin), O (Solder / Connection: the
# joint or splice) and P:S (the wire after it), T Level, U:X the far end, then one far pin column
# per far connector from Y, a gap, and seven columns per far box connector.
COL_A, COL_B, COL_C, COL_D, COL_E, COL_F, COL_H = 0, 1, 2, 3, 4, 5, 7
COL_I, COL_J, COL_K, COL_L, COL_M, COL_N, COL_O = 8, 9, 10, 11, 12, 13, 14
COL_P, COL_Q, COL_R, COL_S, COL_T = 15, 16, 17, 18, 19
COL_U, COL_V, COL_W, COL_X, COL_Y = 20, 21, 22, 23, 24
GROUP_WIDTH = 7  # Pinout, Function, Direction, Level, Description, Used in Row, a gap
LENGTH_HEAD = "Length [mm] rear to rear"
WIRES_PER = "Wires of the type per cable (1 in a bundle)"
TOTAL_HEAD = "Total length [mm] rear to rear"  # of a cable type, in used Cable Types
SUMS_TITLE = "Total length of each cable type"
SUM_HEAD = "Total length [mm]"
# The values of these sheets that manufacture needs (Start here counts them first).
MANUFACTURE_53 = frozenset(
    {"Part No.", "Color", "Cable / Type", LENGTH_HEAD, WIRES_PER, TOTAL_HEAD, SUM_HEAD,
     "Pigtail lead"}
)  # fmt: skip
SOLDER_HEAD = "Solder / Connection"  # the joint (or splice) of the row, as the team template
# The colour of the factory lead of a pin whose pigtail is spliced to the harness wire (sidecar
# pigtail_splice, R104 TPL-04): its own column after each Color of a near pin and of a far pin,
# only in a harness with such a connector (the columns after it move one to the right).
LEAD_HEAD = "Pigtail lead"
LEADS_HEAD = "Pigtail leads"  # Further wires: the lead of each spliced end, "J1.3: Red (RD)"
HARNESS_HEAD = (
    "Pinout", "Function", DEVICE_VIEW, "Color", "Cable / Type", "Shielding / (Grouping)",
    LENGTH_HEAD, SOLDER_HEAD, "Color", "Cable / Type", LENGTH_HEAD, "Shielding / (Grouping)",
    "Level", "Cable / Type", "Color", DEVICE_VIEW, "Function",
)  # fmt: skip
CONDUCTORS = "Conductors per cable"  # used Cable Types: the WireViz wirecount (1 in a bundle)
WIRES_HERE = "Wires of the type in this harness"
DEVICE_HEAD = ("Pin No.", "Function", "Direction", "Level", "Description")
PIN_HEAD = ("Pinout", "Function", "Direction", "Level", "Description")
PIN_ROW_HEAD = "Pin row"
CURRENT_HEAD = "Current [A]"
USED_IN_ROW = "Used in Row"
# the line over the reference pinout of a far box connector, as the team template has it (R111):
# the pins are in the order of the CON sheet, the ICD order when the sidecar gives icd_order
REFERENCE_LINE = "{device} Reference Pinout Sorted from Source: {order}"
REFERENCE_ICD = "the pin order of the ICD (sidecar icd_order)"
REFERENCE_HARNESS = "the pin order of the harness (no ICD pin order given, sidecar icd_order)"
HARNESS_HEADING = (5, 8)  # rows 6 to 9, repeated on every printed page
LAST_UPDATE = "This subsheet entry's last update"  # a CON sheet: sidecar icd_updated
CON_FIRST_PIN_ROW = 18  # 0-based: row 19, under the column headings in row 18
# the harness sheet prints on A3 landscape (visual audit 10, VIS10-20: on A4 the layout that the
# cable maker builds from printed at 56 %, about 5 pt): A3 less the margins of 10 mm, less 1 mm
# kept free, and less the page header (10 mm) and 5 mm kept free, as on A4
HARNESS_PAPER = "A3"
HARNESS_WIDTH_MM = 399
HARNESS_HEIGHT_MM = 262
PORTRAIT_WIDTH_MM = 189  # A4 portrait less the margins of 10 mm, less 1 mm kept free
# A4 portrait less the margins of 10 mm and the page header (10 mm), less 5 mm kept free: the
# row heights are an estimate
PORTRAIT_HEIGHT_MM = 262
NOTES_LEAST_SCALE = 80  # a Notes sheet a little taller than a page shrinks to one page, to this
COVER_WIDTHS = (30, 30, 30, 50, 30, 40)  # the least widths; the cover fills the page width
COVER_LABEL_MAX = 60  # the label column of the cover grows to its longest label up to this
COVER_LEFT_MIN = 60  # columns A to D together keep at least this
# A, Version, Sub-Version, Date, Name, Sheets, and Description over the rest of the A4 landscape
# page (VIS5-02: Name, Sheets and Description wrap, their rows have the height)
# Sub-Version is 26 mm: its bold heading filled 22 mm with no room, and a font a little wider
# than Liberation Sans cut it (VIS6-13); Name (it wraps) gives 2 mm, Description the rest
_REGISTER_LEFT = (6, 22, 26, 22, 38, 22)
REGISTER_WIDTHS = (*_REGISTER_LEFT, PAGE_WIDTH_MM - sum(_REGISTER_LEFT))
REGISTER_WRAPPED = (4, 5, 6)  # the columns Name, Sheets and Description (0-based, E to G)
NOTES_WIDTHS = (6, 120, 40)  # stacked (plan.json notes_layout stacked, or no pigtail code)
# beside (R111): A, B (Pin, the connectors), C (Color, lead lengths), a gap D, E the team notes
NOTES_BESIDE_A, NOTES_BESIDE_GAP = 4, 4
NOTES_B_MIN, NOTES_C_MIN, NOTES_E_MIN = 12, 30, 90
NOTES_TABLE_SPAN = 2  # the heading and the source of a pigtail table span B and C
NOTES_BESIDE_SPAN = 4  # the legend under the tables and the team notes spans B to E
CON_WIDTHS = (48, 60, 22, 22, 60)
CON_EXTRA_WIDTH = 22
COLOUR_MM = 30  # a column of the harness sheet grows to its longest colour or word up to this
LEAD_MM = 40  # a Pigtail lead column, the colour with the lead length (R111), up to this
HEAD_WRAP = Style(bold=True, wrap=True)  # the head of a far connector stays in its column (R111)


def _mm_up(mm: float) -> float:
    """`mm` rounded up to the next half millimetre."""
    return math.ceil(mm * 2) / 2


COLOUR_LEGEND = (
    "Color: the colour of the wire in words with its WireViz code in brackets, Red (RD) or "
    "White/Black (WHBK); a code that WireViz does not name is shown as it is."
)
# the line of the legend after COLOUR_LEGEND in a harness with spliced pigtail leads (TPL-04)
LEAD_LEGEND = (
    f"{LEAD_HEAD}: the colour of the factory lead of the pin (the pigtail colour code of its "
    "connector, sidecar pigtail) where the bench splices the lead to the harness wire (sidecar "
    "pigtail_splice); the Color before it is the harness wire. It reads to fill in when the code "
    "gives the pin no colour. A length after the colour is the length the bench cuts the leads "
    "to (sidecar pigtail_length)."
)
SEARCH_SHIELD = ("M3 (Shielding)", "N3 (Shielding)")  # the box moves with the lead column
LEGEND = (
    "Direction: PWR-IN power input, PWR-OUT power output, PWR power (no direction set), PWR-RET "
    "power return, GND ground, SGND signal ground, SHIELD shield, IN input, OUT output, IN/OUT "
    "both ways, PASSIVE a contact that never drives (sidecar role, then direction); empty for a "
    "spare pin or a pin with no direction set. Every Direction column, Direction (device view) "
    "on the harness side too, gives the direction as the device sees its pin, as the sidecar, "
    "the Workbench and the sheet Pinout do; IN and OUT are never swapped.",
    "A yellow row is a pin of the device connector with no wire in this harness.",
    f"{NO_SGND} in the header: a pin of the role signal ground (SGND) of a device connector of "
    "this harness has no wire.",
    "[no ...] in the header (after [no SGND*]): each signal that plan.json label_not_connected "
    "names and that a connector of this harness leaves without a wire on purpose.",
    f"{SOLDER_HEAD}: the solder joint or splice that the wire of the row runs into; the next four "
    "columns are the wire after it (Color, Cable / Type, Length, Shielding), and the far end "
    "follows it. Each wire is cut to its own length. A run of rows into the same joint names it "
    "on its first row; a row with no wire after the joint of its own names its joint and has no "
    "far end. A wire after a joint that no row takes is a further wire.",
    COLOUR_LEGEND,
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
    "The work sheets follow the CON_ sheets: " + ", ".join(SHEETS) + ".",
    "This file is written by Harness Design Studio. An export overwrites it, formulas and typed "
    "changes alike; work on a copy.",
)

Value = str | int | float
Open = tuple[str, str, str]  # (sheet, cell, what)


# ---- small helpers -------------------------------------------------------------------------------


def cell_value(pin: str) -> Value:
    """A pin as a cell: a number when it is a whole number without a leading zero, else text."""
    return int(pin) if re.fullmatch(r"0|[1-9][0-9]{0,14}", pin) else pin


def one_line(value: object) -> str:
    return " ".join(str(value).split()) if value is not None else ""


def direction_word(c: ConnectorView, pin: str) -> str:
    """The Direction word of a pin: the word of its sidecar role (PWR-IN, PWR-OUT for the role
    power with the direction in or out), else of its direction."""
    m = c.pin(pin)
    if m.role == "power" and m.direction in POWER_WORDS:
        return POWER_WORDS[m.direction]
    if m.role in ROLE_WORDS:
        return ROLE_WORDS[m.role]
    return DIRECTION_WORDS.get(m.direction or "", "")


def pin_function(c: ConnectorView, pin: str) -> str:
    """The Function of a pin: the sidecar `function`, else the WireViz pin label."""
    return c.pin(pin).function or c.signals.get(pin, "")


def _wire_key(w: WireView) -> tuple[object, ...]:
    return (natural_key(w.cable), w.wire == "s", natural_key(w.wire))


def _is_power(ref: str) -> str:
    """A formula that is true when the cell `ref` holds a power word (PWR, PWR-IN, PWR-OUT)."""
    return "OR(" + ";".join(f'{ref}="{w}"' for w in POWER_CELL_WORDS) + ")"


def _text(s: str) -> str:
    return '"' + s.replace('"', '""') + '"'


def _addr(row: int, col: int) -> str:
    return f"{column(col)}{row + 1}"


def _here(row: int, col: int) -> str:
    return f"[.{_addr(row, col)}]"


def _span(col: int, first: int, last: int) -> str:
    return f"[.{_addr(first, col)}:.{_addr(last, col)}]"


def _there(sheet: str, row: int, col: int) -> str:
    return f"[${sheet_ref(sheet)}.{_addr(row, col)}]"


# Insert columns into a finished harness sheet (spliced pigtail leads, TPL-04), the way a
# spreadsheet does: every cell and every reference to a cell of the sheet after the place moves.
LEAD_AFTER = (COL_K, COL_V)  # the lead columns follow the near Color and the far Color
LEAD_NEAR, LEAD_FAR = COL_K + 1, COL_V + 2  # their places once inserted
_TOKEN = re.compile(r'"(?:[^"]|"")*"|\[\.[^\]]*\]')  # a text, or a reference to this sheet
_REF_COL = re.compile(r"(\.\$?)([A-Z]{1,3})(?=\$?[0-9])")
_RANGE_COL = re.compile(r"([A-Z]{1,3})(?=[0-9])")


def moved(col: int, after: Sequence[int] = LEAD_AFTER) -> int:
    """The place of column `col` once a column is inserted after each of `after`."""
    return col + sum(col > a for a in after)


def _letters_moved(letters: str) -> str:
    n = 0
    for ch in letters:
        n = n * 26 + ord(ch) - 64
    return column(moved(n - 1))


def moved_formula(formula: str) -> str:
    """`formula` with each reference to a cell of its own sheet moved (`[.L5]` -> `[.M5]`);
    texts in quotes and references to other sheets stay."""

    def token(m: re.Match[str]) -> str:
        t = m.group(0)
        if t.startswith('"'):
            return t
        return _REF_COL.sub(lambda c: c.group(1) + _letters_moved(c.group(2)), t)

    return _TOKEN.sub(token, formula)


def moved_range(cells: str) -> str:
    """A range such as `L5:L9` moved."""
    return _RANGE_COL.sub(lambda c: _letters_moved(c.group(1)), cells)


def _same(a: Value, b: Value) -> bool:
    """How MATCH(...;0) compares two cells: a number with a number, a text with a text without
    regard to case."""
    if isinstance(a, str) and isinstance(b, str):
        return a.casefold() == b.casefold()
    return not isinstance(a, str) and not isinstance(b, str) and a == b


def _key(v: Value) -> tuple[int, Value]:
    return (0, v.casefold()) if isinstance(v, str) else (1, v)


def portrait_scale(widths: Sequence[float]) -> int:
    """The largest whole percent, from 10 to 100, at which the columns print one A4 portrait
    page wide."""
    total = sum(widths)
    if total <= 0:
        return 100
    return min(100, max(10, int(PORTRAIT_WIDTH_MM * 100 // total)))


def one_page_scale(
    rows: Sequence[Sequence[Cell | None]], widths: Sequence[float], heights: Sequence[float]
) -> int:
    """The scale of a portrait sheet: one page wide (`portrait_scale`), and smaller down to
    `NOTES_LEAST_SCALE` when that makes it one page tall, so that the tail of the legend does
    not print alone on a second page (VIS4-18). A sheet that needs more stays one page wide and
    takes the pages it needs. `heights` are the stored heights (0: one line for the reader)."""
    wide = portrait_scale(widths)
    total = 0.0
    for r, row in enumerate(rows):
        stored = heights[r] if r < len(heights) else 0
        if stored:
            total += stored
            continue
        texts = [c for c in row if c is not None and c.value != ""]
        lines = max((str(c.value).count("\n") + 1 for c in texts), default=1)
        size = max((c.style.size_pt or 10 for c in texts), default=10)
        total += height_mm(lines, size)
    if total <= 0:
        return wide
    tall = int(PORTRAIT_HEIGHT_MM * 100 // total)
    return wide if tall >= wide or tall < NOTES_LEAST_SCALE else tall


def metadata(view: HarnessView) -> dict[str, Any]:
    raw = view.harness.metadata
    return dict(raw) if isinstance(raw, dict) else {}


def revisions(view: HarnessView) -> list[tuple[str, dict[str, Any]]]:
    """The entries of WireViz `metadata.revisions`, in the order of the file."""
    raw = metadata(view).get("revisions")
    if not isinstance(raw, dict):
        return []
    return [(str(k), v if isinstance(v, dict) else {"changelog": v}) for k, v in raw.items()]


def latest_revision(view: HarnessView) -> str | None:
    revs = revisions(view)
    return revs[-1][0] if revs else None


def version_heading(view: HarnessView) -> str:
    """The VERSION cell of the heading of the harness sheet: the latest WireViz revision, and
    the latest Sub-Version of the change register after it when the register has a row, as the
    Cover and the PDF title frame name it (`VERSION: A, SV002`, VIS5-09)."""
    text = f"VERSION: {latest_revision(view) or TO_FILL}"
    change = view.meta.latest_change
    return f"{text}, {change.version}" if change is not None else text


def _meta_text(view: HarnessView, key: str) -> str:
    value = metadata(view).get(key)
    return one_line(value) if value not in (None, "") else ""


# ---- the names of the sheets ---------------------------------------------------------------------

_BAD = re.compile(r"[\[\]*?:/\\'\x00-\x1f]")
FIXED = (COVER, REGISTER, NOTES, *SHEETS)


def clean_name(text: str) -> str:
    """A text as a part of a sheet name: the characters a sheet name cannot hold as `_`."""
    return _BAD.sub("_", text).strip() or "_"


def harness_sheet_name(view: HarnessView) -> str:
    """The harness name, unless it reads as another sheet (case is ignored, as spreadsheet
    programs do): then `Harness_<name>`."""
    name = clean_name(view.name)
    low = name.casefold()
    if low in {n.casefold() for n in FIXED} or low.startswith(CON_PREFIX.casefold()):
        return HARNESS_PREFIX + name
    return name
