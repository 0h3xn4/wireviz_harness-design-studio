# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The sheets of the plan in the layout of HDS 5.3.0 (the layout of the users' template), at the
front of the harness plan: *Cover*, *Change_Register*, the harness sheet (named after the
harness), *Notes* and one `CON_<device>-<connector>` sheet per box connector. The work sheets of
`hds.ods.plan` (*Start here* to *Provenance*) follow them.

    sheets = front_sheets(view)   # [(Sheet, [(sheet, cell, what), ...]), ...]

The data comes from the view only (`hds.adapter`): the WireViz harness (its `metadata`, the
connectors, pins, pin labels and cables), the sidecar and the config. This module reads no file
and no library. A value that nothing holds reads `to fill in`; a value that the 5.3 plan had and
Harness Design Studio 6 does not hold (the backshells) is not shown, or the table is empty with
the 5.3 text (`No backshells.`). The columns follow the newer team template (roadmap R103).

- *Cover*: Doc.-No., Version (the last of the WireViz `metadata.revisions`), Release, and, when
  the harness holds them, the part number (`metadata.pn`), the harness label, the harness kind
  (sidecar `harness`) and the Sub-Version (the version of the last row of the sidecar change
  register `changes`, roadmap R110), then the own fields of the harness (`harness_fields` of
  `config/types.json` that its kind has, roadmap R74: the value of `harness.fields`, else `to
  fill in`; a value of a field that the project no longer lists is shown as typed); the title
  (plan.json `cover_title`, else `metadata.title`, else the harness name), the line `<harness>
  Harness Plan` (plan.json `cover_plan_line`, R104 TPL-24), the description
  (`metadata.description`), the company and the contact information. The document number, the
  release, the company and the contact information come from `plan.json`
  (`cover_document_number`, `cover_release`, `cover_company`, `cover_contact`; the harness's own
  `metadata.company` first), else they read `to fill in`.
- *Change_Register*: one row per entry of `metadata.revisions` in the order of the file (the key,
  the date, the name, the sheet, the change log), each followed by the rows of the sidecar change
  register (`changes`, R110) that belong to it (`revision`): the revision, the Sub-Version (the
  version of the row), the date, the name (`by`), the sheets (else the harness sheet) and the
  text, a missing date, name or text `to fill in`; then the rows of the register that belong to
  no revision of the harness, in the order of the file; `No entry ...` when there is none.
- The harness sheet: the search boxes (I3, M3), the header (title, harness, version in V6, the
  marks `[no SGND*]` and `[no ...]` of plan.json `label_not_connected` in Y6; the version as
  typed), in H7 the file of
  the connection overview PDF when the export writes one (R102), the title
  `Harness <title>-<harness>: <near blocks> <–> <far blocks>` (each block by its connector name,
  or with plan.json `block_names` `device` by its device, R104 TPL-27), the length note, the tables
  *used Connectors*, *used Cable Types* (the sidecar `part_id` of the wires: gauge, conductors
  per cable, colours, wires in the harness, wires per cable, total length; numbered by the
  `plan_no` of the part in parts.json, the others after them, R104 TPL-30) and *used
  Backshells*; one block per connector of the near end with the *Device Side* (from the
  `CON_...` sheet, when the connector mates a device: sidecar `mates_device` and
  `mates_connector`) and the *Harness Side* (under its title the connector label of the plan,
  `hds.ods.plan.connector_label`; without one TYPE [HARNESS:DEVICE:CONNECTOR] as in 5.3; then
  pinout, function, direction as the device sees its pin, colour, cable type, shielding,
  length in mm from rear to rear, *Solder / Connection* (the joint or splice the wire runs into)
  and the wire after it (colour, cable type, length, shielding), level, and the far end:
  cable type, colour, direction of the far device pin, function and the far pin in the column of
  its connector); *Further wires* (each wire that ends on no near row); the sums per cable type;
  the reference pinout of each far box connector with *Used in Row*.
  Each colour is written in words with its WireViz code in brackets, `Red (RD)` (TPL-25). A
  harness with a connector whose pigtail leads are spliced to the harness wires (sidecar
  `pigtail` and `pigtail_splice`, TPL-04) has a column *Pigtail lead* after the near and after
  the far Color (the factory lead colour of a spliced end); they are inserted once the sheet is
  built, the way a spreadsheet inserts a column: every cell and every reference after them moves.
- *Notes*: the team notes (plan.json `notes`, under *Team notes*, each heading of a group in
  bold, R104 TPL-26), the legend (under its heading when team notes stand above it), then the table
  of each pigtail colour code that a connector of the harness names (sidecar `pigtail`,
  roadmap R94; `config/types.json` `colour_codes`): the heading
  `<code> pigtail colour code`, its source, the connectors that use it, and one row per pin (Pin,
  Color in words, `White/Black/Brown`) up to the highest pin number of those connectors. A code
  that the project does not have reads `to fill in`.
- `CON_...`: the device side of one box connector: device, connector (with the sidecar `icd_note`
  beside it), interface, the type and the gender of the box connector (sidecar `box_type`,
  `box_gender`; the name in B9 the sidecar `box_name` as typed, else a formula), ICD (B13 the
  document `icd_doc`, else its link `icd_link`; C13 the link next to a document), where the sheet
  was copied from and its last update (sidecar `icd_copied_from`, `icd_updated`), and one row per
  pin (function, direction, level, description of the sidecar pin data) in the order of the sidecar
  `icd_order` (R104 TPL-23), else of the harness.

The near and far ends come from `hds.harness_sides` (the connection overview and the rule plan-ends
use the same): a wire between two connectors puts them on opposite ends; the connectors on the
inputs (`IN<n>`) of a solder joint are on one end and those on its outputs (`OUT`, `OUT<n>`) on the
other, the inputs near; a splice puts the connectors it joins on opposite ends; the sidecar
`plan_side` of a connector (`near`, `far`) decides over the wiring. A group of connectors with no
joint and no `plan_side` is near on the end with more connectors. A near row takes the first wire
on its pin that reaches a far pin, directly or through splices. A wire into a joint names the
splices of its group and takes the first wire of the group to a far pin that no row has yet (far
connector order, pin, wire order): the wire after the joint. The joint is named on the first row of
a run of rows into it; a row with no wire after the joint names it always and has no far end. Every
other wire is a further wire.

Formulas (OpenFormula, each cell also holds its value): the device side and the far device side
copy the `CON_...` sheets, the harness side copies Pinout, Function, Direction and Level of the
device side (a direction is always the device's own, never mirrored), the far Direction and
Function copy the far `CON_...` sheet, the far Cable / Type copies the wire before the far pin
(after a joint, else from the near pin), and the connector descriptions, the sums per cable type
and *Used in Row* are formulas. A copy of an empty cell is no cell (a reference to an empty cell
shows 0). All other cells are values, the title in H8 too: no formula stands in the heading rows
that print on every page, where LibreOffice shows 0 for it (VIS4-02).

Print (visual audit 4): the cover is one A4 portrait page wide at 100 % (its title wraps, its
value column is as wide as its longest value, `cover_widths`); on the harness sheet each column is
as wide as the longest word of its headings and of its wrapped texts, a colour of the near blocks
is on one line, and a text with a value to its right wraps (`fit_columns`, `wrap_cells`); column
A of a `CON_...` sheet is as wide as its longest label. The sheets write the height of each row
that wraps (`hds.ods.plan.fitted_heights`).

The independent check of these sheets is `hds.ods.verify53`; it imports nothing from here."""

from __future__ import annotations

import math
import re
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, replace
from decimal import Decimal
from fractions import Fraction
from typing import Any

from hds import __version__
from hds.adapter import ConnectorView, HarnessView, WireView, company_text
from hds.config import (
    block_names,
    cover_texts,
    cover_titles,
    label_not_connected,
    not_connected_text,
    notes_layout,
    plan_notes,
    plan_numbers,
)
from hds.harness_sides import harness_sides
from hds.meta import Change, field_value
from hds.ods.fit import PADDING_MM, height_mm, text_mm, word_mm
from hds.ods.odf import Cell, Condition, Page, Sheet, Style, column, sheet_ref
from hds.ods.plan import (
    DOT,
    MM_PER_UNIT,
    SHEETS,
    TO_FILL,
    connector_label,
    cut_length,
    fitted_heights,
    has_leads,
    lead_text,
    page_breaks,
    print_scale,
    row_heights,
)
from hds.pigtail import code_rows, codes_in_use, colour_text, last_pin
from hds.pin_rows import natural_key
from hds.provenance import TOOL_NAME, wireviz_version
from hds.vocabulary import field_text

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
HEAD = Style(bold=True, background=_BLUE, border=True, wrap=True)
BOLD = Style(bold=True)
GREY = Style(background=_GREY, border=True)
TYPED = Style(colour=_RED, background=_LIGHT, border=True)
FILL = Style(background=_AMBER, border=True)
YELLOW = Style(background=_YELLOW, border=True)
BOX = Style(border=True)
RED_BOLD = Style(bold=True, colour=_RED)
REGISTER_HEAD = Style(bold=True, background=_REGISTER, border=True)
WRAP = Style(wrap=True)
WRAP_BOX = Style(border=True, wrap=True)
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
PORTRAIT_WIDTH_MM = 189  # A4 portrait less the margins of 10 mm, less 1 mm kept free
# A4 portrait less the margins of 10 mm and the page header (10 mm), less 5 mm kept free: the
# row heights are an estimate
PORTRAIT_HEIGHT_MM = 262
NOTES_LEAST_SCALE = 80  # a Notes sheet a little taller than a page shrinks to one page, to this
COVER_WIDTHS = (30, 30, 30, 50, 30, 40)  # the least widths; the cover fills the page width
COVER_LABEL_MAX = 60  # the label column of the cover grows to its longest label up to this
COVER_LEFT_MIN = 60  # columns A to D together keep at least this
REGISTER_WIDTHS = (6, 22, 22, 22, 30, 22, 80)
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
    "(metadata: revisions); it is not typed into this file.",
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


@dataclass(frozen=True)
class Box:
    """A box connector: the device and its connector that a harness connector mates, its sheet,
    and the harness connector whose data the sheet shows (the first in natural order)."""

    device: str
    connector: str
    sheet: str
    source: str


def boxes(view: HarnessView) -> dict[str, Box]:
    """Harness connector -> its box connector, for each connector that is not a splice and has
    both `mates_device` and `mates_connector` in the sidecar."""
    mates: dict[tuple[str, str], list[str]] = defaultdict(list)
    for c in sorted(view.connectors(), key=lambda x: natural_key(x.id)):
        m = c.meta
        if not c.is_splice and m.mates_device and m.mates_connector:
            mates[str(m.mates_device), str(m.mates_connector)].append(c.id)
    used = {n.casefold() for n in FIXED} | {harness_sheet_name(view).casefold()}
    out: dict[str, Box] = {}
    for dev, con in sorted(mates, key=lambda k: (natural_key(k[0]), natural_key(k[1]))):
        base = f"{CON_PREFIX}{clean_name(dev)}-{clean_name(con)}"
        name, n = base, 2
        while name.casefold() in used:
            name, n = f"{base} ({n})", n + 1
        used.add(name.casefold())
        ids = mates[dev, con]
        for cid in ids:
            out[cid] = Box(dev, con, name, ids[0])
    return out


# ---- the near and far ends -----------------------------------------------------------------------


@dataclass(frozen=True)
class Sides:
    near: tuple[ConnectorView, ...]
    far: tuple[ConnectorView, ...]


def _ends(w: WireView) -> tuple[tuple[str | None, str | None], tuple[str | None, str | None]]:
    return (w.from_connector, w.from_pin), (w.to_connector, w.to_pin)


def joined_wires(wires: Sequence[WireView], splices: set[str]) -> dict[str, tuple[WireView, ...]]:
    """Wire -> the wires joined to it through splices, itself included, in wire order. All the
    pins of a splice are one node; a pin of another connector joins nothing."""
    order = sorted(wires, key=_wire_key)
    parent = {w.id: w.id for w in order}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    first: dict[str, str] = {}
    for w in order:
        for cid, _pin in _ends(w):
            if cid is not None and cid in splices:
                a, b = find(first.setdefault(cid, w.id)), find(w.id)
                parent[b] = a
    groups: dict[str, list[WireView]] = defaultdict(list)
    for w in order:
        groups[find(w.id)].append(w)
    return {w.id: tuple(groups[find(w.id)]) for w in order}


def reached_pins(group: Sequence[WireView], splices: set[str]) -> list[tuple[str, str]]:
    """The pins of a group of joined wires that are on no splice, each once, in the order met."""
    out: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for w in group:
        for cid, pin in _ends(w):
            if cid is not None and pin is not None and cid not in splices:
                if (cid, pin) not in seen:
                    seen.add((cid, pin))
                    out.append((cid, pin))
    return out


def plan_sides(view: HarnessView) -> Sides:
    """The near and far ends (`hds.harness_sides`, the statement that the connection overview
    and the rule plan-ends share)."""
    sides = harness_sides(view)
    by_id = {c.id: c for c in view.connectors()}
    return Sides(tuple(by_id[c] for c in sides.near), tuple(by_id[c] for c in sides.far))


# ---- a grid of cells -----------------------------------------------------------------------------


class _Grid:
    """Cells by (row, column), both 0-based, and the `to fill in` cells with what they ask for."""

    def __init__(self, sheet: str) -> None:
        self.sheet = sheet
        self.cells: dict[tuple[int, int], Cell] = {}
        self.open: dict[tuple[int, int], str] = {}

    def put(
        self, row: int, col: int, value: Value, style: Style = BOX, formula: str = "", span: int = 1
    ) -> None:
        self.cells[row, col] = Cell(value, style, formula, span)

    def put_cell(self, row: int, col: int, cell: Cell | None) -> None:
        if cell is not None:
            self.cells[row, col] = cell

    def given(self, row: int, col: int, value: object, what: str, style: Style = BOX) -> None:
        """A value of the design, or `to fill in` (asking for `what`) when it is empty or reads
        `to fill in`."""
        if value is None or value == "" or value == TO_FILL:
            self.cells[row, col] = Cell(TO_FILL, FILL)
            self.open[row, col] = what
        elif isinstance(value, int | float) and not isinstance(value, bool):
            self.cells[row, col] = Cell(value, style)
        else:
            self.cells[row, col] = Cell(str(value), style)

    def get(self, row: int, col: int) -> Cell | None:
        return self.cells.get((row, col))

    def rows(self) -> tuple[tuple[Cell | None, ...], ...]:
        if not self.cells:
            return ()
        height = max(r for r, _ in self.cells) + 1
        width: dict[int, int] = defaultdict(int)
        for r, c in self.cells:
            width[r] = max(width[r], c + 1)
        return tuple(tuple(self.cells.get((r, c)) for c in range(width[r])) for r in range(height))

    def open_values(self) -> list[Open]:
        return [(self.sheet, _addr(r, c), what) for (r, c), what in sorted(self.open.items())]


def _copy(value: Value, ref: str, style: Style = BOX) -> Cell | None:
    """A cell that copies `ref`, or no cell while the source is empty."""
    return Cell(value, style, ref) if value != "" else None


# ---- the CON_ sheets -----------------------------------------------------------------------------


@dataclass(frozen=True)
class ConSheet:
    """The sheet of one box connector and where each of its pins is."""

    name: str
    sheet: Sheet
    open: list[Open]
    pins: dict[str, int]  # pin -> 0-based row
    values: dict[str, tuple[Value, str, str, str, str]]  # pin -> the cells A to E
    device: str  # B1
    description: str  # B11
    pin_rows: dict[str, Value] | None = None  # pin -> the cell in F, with a row layout
    # the pins of the near block: in the ICD order (sidecar icd_order), else row by row and then
    # the pins in no row; () for the order of the sheet
    order: tuple[str, ...] = ()


def row_order(c: ConnectorView) -> tuple[str, ...]:
    """The pins of a connector with a row layout: row by row, then the pins in no row."""
    if c.meta.rows is None:
        return ()
    listed = [p for row in c.meta.rows.rows for p in row if p in c.pins]
    listed = list(dict.fromkeys(listed))
    return (*listed, *(p for p in c.pins if p not in listed))


def icd_pins(c: ConnectorView) -> tuple[str, ...]:
    """The pins of a connector in the order of its ICD (sidecar `icd_order`, R104 TPL-23): the
    pins it names that the connector has, then the other pins of the connector; () without
    it."""
    if not c.meta.icd_order:
        return ()
    listed = [p for p in c.meta.icd_order if p in c.pins]
    return (*listed, *(p for p in c.pins if p not in listed))


def con_sheet(view: HarnessView, box: Box) -> ConSheet:
    """The `CON_...` sheet of a box connector, from the harness connector that mates it."""
    c = view.connector(box.source)
    assert c is not None
    m = c.meta
    g = _Grid(box.sheet)
    labels = (
        (0, "Device"), (1, "Connector ID"), (2, "Interface Name"), (5, "Connector Type"),
        (6, "Number of Pins"), (7, "Gender"), (8, "Connector Name/Part Number"),
        (10, "Connector Description"), (12, "Link to ICD"), (13, "ICD version"),
        (14, "CON sheet copied from"), (15, LAST_UPDATE),
    )  # fmt: skip
    for r, label in labels:
        g.put(r, COL_A, label, BOLD)
    g.put(0, COL_B, box.device, Style())
    g.put(1, COL_B, box.connector, Style())
    if m.icd_note:  # the team's note beside the Connector ID (R104 TPL-23)
        g.put(1, COL_C, str(m.icd_note), NOTE)
    g.given(2, COL_B, m.interface, "Interface Name", Style())
    g.given(5, COL_B, m.box_type, "Connector Type", Style())  # the device's own connector
    g.put(6, COL_B, len(c.pins), LEFT)  # next to its label, as the texts (VIS4-17)
    g.given(7, COL_B, m.box_gender, "Gender", Style())
    if m.box_name:  # as the ICD writes it (R104 TPL-23)
        part = str(m.box_name)
        g.put(8, COL_B, part, Style())
    else:
        part = f"{m.box_type or TO_FILL} {len(c.pins)} {m.box_gender or TO_FILL}"
        g.put(8, COL_B, part, Style(), '[.B6]&" "&[.B7]&" "&[.B8]')
    interface = m.interface or TO_FILL
    desc = f"{box.device} [{box.connector}]: {interface}; {part}"
    g.put(10, COL_B, desc, Style(), '[.B1]&" ["&[.B2]&"]: "&[.B3]&"; "&[.B9]')
    # B13 the ICD document, else its link (R104 TPL-22: a link alone is no open item); C13 the
    # link next to a named document
    g.given(12, COL_B, m.icd_doc or m.icd_link, "Link to ICD", Style())
    if m.icd_link and m.icd_doc:
        g.put(12, COL_C, str(m.icd_link), Style())
    g.given(13, COL_B, m.icd_version, "ICD version", Style())
    g.given(14, COL_B, m.icd_copied_from, "CON sheet copied from", Style())
    g.given(15, COL_B, m.icd_updated, LAST_UPDATE, Style())
    for n, head in enumerate(PIN_HEAD):
        g.put(CON_FIRST_PIN_ROW - 1, n, head, HEAD)
    listed = icd_pins(c)
    order = listed or row_order(c)
    faced = c.meta.rows is not None
    amps = any(c.pin(p).current_a is not None for p in c.pins)
    extra = COL_F
    if faced:
        g.put(CON_FIRST_PIN_ROW - 1, extra, PIN_ROW_HEAD, HEAD)
        extra += 1
    if amps:
        g.put(CON_FIRST_PIN_ROW - 1, extra, CURRENT_HEAD, HEAD)
    pins: dict[str, int] = {}
    values: dict[str, tuple[Value, str, str, str, str]] = {}
    pin_rows: dict[str, Value] | None = {} if faced else None
    for n, p in enumerate(listed or c.pins):
        r = CON_FIRST_PIN_ROW + n
        pm = c.pin(p)
        row = (
            cell_value(p),
            pin_function(c, p),
            direction_word(c, p),
            pm.level or "",
            pm.description or "",
        )
        pins[p], values[p] = r, row
        g.put(r, COL_A, row[0], GREY)
        for k, v in enumerate(row[1:], start=1):
            g.put(r, k, v)
        if pin_rows is not None and c.meta.rows is not None:
            number = c.meta.rows.row_of(p)
            pin_rows[p] = "" if number is None else number
            g.put(r, COL_F, pin_rows[p])
        if amps:
            g.put(r, COL_F + faced, "" if pm.current_a is None else pm.current_a)
    # column A as wide as its longest label (VIS4-17)
    label_mm = max(_mm_up(text_mm(t, bold=True) + PADDING_MM) for _, t in labels)
    more = (*((CON_EXTRA_WIDTH,) if faced else ()), *((CON_EXTRA_WIDTH,) * amps))
    widths = (max(CON_WIDTHS[0], label_mm), *CON_WIDTHS[1:], *more)
    sheet = Sheet(
        box.sheet,
        g.rows(),
        widths=widths,
        page=Page("A4", False, portrait_scale(widths), f"{view.name}{DOT}{box.sheet}"),
    )
    return ConSheet(
        box.sheet,
        sheet,
        g.open_values(),
        pins,
        values,
        box.device,
        desc,
        pin_rows,
        order,
    )


# ---- the harness sheet ---------------------------------------------------------------------------


def length_mm(view: HarnessView, w: WireView) -> Value:
    """The length of a wire in mm from rear to rear (the cut length of the Cut list in mm), or
    `to fill in`, or the text of a length that is not longer than the depths."""
    a = view.connector(w.from_connector) if w.from_connector is not None else None
    b = view.connector(w.to_connector) if w.to_connector is not None else None
    cut = cut_length(w, a, b)
    if isinstance(cut, str):
        return cut
    per = MM_PER_UNIT.get(w.length_unit or "")
    if per is None:
        return TO_FILL
    mm = Decimal(repr(cut)) * per
    return int(mm) if mm == mm.to_integral_value() else float(mm)


def shielding(w: WireView, shielded: frozenset[str]) -> str:
    """Shielding / (Grouping): the shield of the cable and the twisted group of the wire."""
    parts = []
    if w.is_shield:
        parts.append(f"{w.cable} shield (the shield itself)")
    elif w.cable in shielded:
        parts.append(f"{w.cable} shield")
    if w.meta.twisted_group:
        parts.append(f"twisted {w.meta.twisted_group}")
    return ", ".join(parts)


def connector_part(view: HarnessView, c: ConnectorView) -> str:
    """The part of a connector: the sidecar `part_id`, else the WireViz `pn`, else ""."""
    if c.meta.part_id:
        return str(c.meta.part_id)
    pn = getattr(view.harness.connectors[c.id], "pn", None)
    return one_line(pn) if pn not in (None, "") else ""


def used_connectors(view: HarnessView) -> list[tuple[str, tuple[str, ...]]]:
    """The rows of *used Connectors*, in their order: each part (`connector_part`, "" last) with
    its connectors in natural order. A splice or solder joint is listed only when it names a
    part (a solder sleeve to buy); one without a part is no connector to order. The row number
    (from 1) is the item number of a connector, which the connection overview (R102) writes
    beside it (`item_numbers`)."""
    by_part: dict[str, list[str]] = defaultdict(list)
    for c in view.connectors():
        part = connector_part(view, c)
        if c.is_splice and not part:
            continue
        by_part[part].append(c.id)
    order = sorted(by_part, key=lambda p: (p == "", natural_key(p)))
    return [(part, tuple(sorted(by_part[part], key=natural_key))) for part in order]


def item_numbers(view: HarnessView) -> dict[str, int]:
    """Connector -> its item number: the No. of its row in *used Connectors* (from 1)."""
    return {cid: n for n, (_, ids) in enumerate(used_connectors(view), start=1) for cid in ids}


def connector_type(c: ConnectorView) -> str:
    return " ".join(x for x in (c.type, c.subtype) if x) or TO_FILL


@dataclass
class _Row:
    """One row of a near block: the pin and, when it has one, the wire of the row."""

    connector: ConnectorView
    pin: str
    box_pin: bool  # the connector has a CON_ sheet, so the row has a device side
    wired: bool  # a wire of the harness ends on the pin
    wire: WireView | None = None
    # (far connector, far pin, the wire that ends there) of the far pin the row reaches, if any
    far: tuple[tuple[ConnectorView, str, WireView], ...] = ()
    joint: str = ""  # the joint or splice (or splices, ` + `) that the wire of the row runs into
    second: WireView | None = None  # the wire after the joint, to the far pin


@dataclass(frozen=True)
class _Far:
    connector: ConnectorView
    con: ConSheet | None
    pin_col: int
    group_col: int | None


def type_numbers(parts: set[str], fixed: dict[str, int]) -> dict[str, int]:
    """Cable type (part ID) -> its No. in the harness sheet: the `plan_no` of the part in
    `parts.json` (`fixed`, R104 TPL-30), else the next number that no part takes, in the order
    of the part IDs."""
    out = {p: fixed[p] for p in parts if p in fixed}
    taken = set(out.values())
    n = 0
    for p in sorted(parts - set(out), key=natural_key):
        n += 1
        while n in taken:
            n += 1
        out[p] = n
    return out


class _HarnessSheet:
    def __init__(
        self,
        view: HarnessView,
        name: str,
        cons: dict[str, ConSheet],
        overview: str | None = None,
    ) -> None:
        self.view, self.name = view, name
        self.overview = overview
        self.g = _Grid(name)
        self.box = boxes(view)
        self.cons = cons
        self.sides = plan_sides(view)
        self.heads: dict[str, tuple[Value, Style, str]] = {}  # head_label per connector
        self.splices = {c.id for c in view.connectors() if c.is_splice}
        wires = sorted(view.wires(), key=_wire_key)
        self.wires = wires
        self.joined = joined_wires(wires, self.splices)
        self.attached: dict[tuple[str, str], list[WireView]] = defaultdict(list)
        for w in wires:
            for cid, pin in _ends(w):
                if cid is not None and pin is not None:
                    self.attached[cid, pin].append(w)
        self.shielded = frozenset(c.id for c in view.cables() if c.shield)
        self.type_no = type_numbers(
            {str(w.meta.part_id) for w in wires if w.meta.part_id}, plan_numbers(view.config)
        )
        self.cable_types = sorted(self.type_no, key=lambda p: self.type_no[p])
        self.names = block_names(view.config)  # how the blocks are named (R104 TPL-27)
        self.type_rows: dict[str, int] = {}
        self.per_cable: dict[str, Value] = {}
        group = COL_Y + len(self.sides.far) + 1
        self.far: list[_Far] = []
        self.far_index: dict[str, _Far] = {}
        for n, c in enumerate(self.sides.far):
            con = self.con_of(c)
            f = _Far(c, con, COL_Y + n, group if con else None)
            self.far.append(f)
            self.far_index[c.id] = f
            group += GROUP_WIDTH if con else 0
        self.last_col = COL_Y + max(len(self.sides.far), 1) - 1
        self.block_rows: list[tuple[int, int]] = []
        # the rows of wires for the sums: (first, last, rows of a near block with the wire after
        # a joint in Q and R)
        self.wire_rows: list[tuple[int, int, bool]] = []
        self.harness_rows: list[int] = []
        self.blocks: list[tuple[int, int]] = []
        self.noted = False
        # spliced pigtail leads (TPL-04): the lead columns are inserted once the sheet is built
        self.leads = has_leads(view)
        self.head_rows: list[int] = []  # the column heads of the near blocks
        self.yellow_rows: list[int] = []
        self.lead_cells: list[tuple[int, int, ConnectorView, str]] = []  # row, column, end
        self.further_leads: list[tuple[int, WireView]] = []
        self.further_head: int | None = None

    def con_of(self, c: ConnectorView) -> ConSheet | None:
        box = self.box.get(c.id)
        return self.cons[box.sheet] if box is not None else None

    def block_name(self, c: ConnectorView) -> str:
        """The title of the block of a connector: its name in the harness, or with plan.json
        block_names device the device and its connector (R104 TPL-27)."""
        box = self.box.get(c.id)
        return f"{box.device}-{box.connector}" if box and self.names == "device" else c.id

    # -- the rows of the near end

    def near_rows(self, c: ConnectorView) -> list[_Row]:
        """The pins of the box connector (with a row layout: row by row, then the pins in no
        row), then each pin of the connector with a wire that the box connector lacks; without
        a box connector, the pins of the connector (in the order of its row layout, if any)."""
        con = self.con_of(c)
        if con is None:
            pins = icd_pins(c) or row_order(c) or c.pins
            return [_Row(c, p, False, bool(self.attached.get((c.id, p)))) for p in pins]
        rows = [
            _Row(c, p, True, bool(self.attached.get((c.id, p)))) for p in (con.order or con.pins)
        ]
        rows += [
            _Row(c, p, False, True)
            for p in c.pins
            if p not in con.pins and self.attached.get((c.id, p))
        ]
        return rows

    def assign(self, blocks: list[tuple[ConnectorView, list[_Row]]]) -> list[WireView]:
        """The wire of each near row and the far pin it reaches; the further wires.

        A wire straight to a far pin is the row's only wire. A wire into a joint (a group of
        wires joined at splices) names the splices of its group, and takes the first wire of the
        group to a far pin (far connector order, then pin, then wire order) that no row has
        taken yet: the wire after the joint. A row that finds none has no far end."""
        far = {c.id: (n, c) for n, c in enumerate(self.sides.far)}
        on_row: set[str] = set()
        for c, rows in blocks:
            for row in rows:
                for w in self.attached.get((c.id, row.pin), []):
                    if w.id in on_row:
                        continue
                    group = self.joined[w.id]
                    if not any(p[0] in far for p in reached_pins(group, self.splices)):
                        continue
                    row.wire = w
                    joints = sorted(
                        {cid for x in group for cid, _ in _ends(x) if cid in self.splices},
                        key=natural_key,
                    )
                    ends = [
                        (far[cid][0], natural_key(pin), n, far[cid][1], pin, x)
                        for n, x in enumerate(group)
                        for cid, pin in _ends(x)
                        if cid in far and pin is not None and x.id not in on_row
                    ]
                    on_row.add(w.id)
                    if not joints:  # straight to the far pin
                        _, _, _, fc, pin, x = min(ends, key=lambda e: e[:3])
                        row.far = ((fc, pin, x),)
                        break
                    row.joint = " + ".join(joints)
                    if ends:
                        _, _, _, fc, pin, x = min(ends, key=lambda e: e[:3])
                        row.second, row.far = x, ((fc, pin, x),)
                        on_row.add(x.id)
                    break
        return [w for w in self.wires if w.id not in on_row]

    # -- the sheet

    def build(self) -> tuple[Sheet, list[Open]]:
        g, view = self.g, self.view
        title = _meta_text(view, "title")
        g.given(5, COL_H, title, "Title (WireViz metadata: title)", BOLD)
        g.put(5, COL_N, view.name, BOLD)
        g.put(5, COL_V, f"VERSION: {latest_revision(view) or TO_FILL}", BOLD)
        marks = self.head_marks()
        if marks:
            g.put(5, COL_Y, marks, RED_BOLD)
        if self.overview:
            g.put(OVERVIEW_ROW, COL_H, OVERVIEW_LINE.format(file=self.overview), NOTE)
        g.put(8, COL_H, LENGTH_NOTE, NOTE)
        for col in (COL_I, COL_M):
            g.put(SEARCH_ROW - 1, col, SEARCH_LABEL, BOLD)
            g.put(SEARCH_ROW, col, SEARCH_TEXT, TYPED)
        row = self.part_tables(9)
        blocks = [(c, self.near_rows(c)) for c in self.sides.near]
        further = self.assign(blocks)
        self.title(7)
        for n, (c, rows) in enumerate(blocks):
            row = self.block(row, c, rows, first=n == 0)
        if further:
            row = self.further(row, further)
        sums = row
        last = self.sums(sums)
        for far in self.far:
            last = max(last, self.reference(sums, far))
        conditions = []
        for first, end in self.block_rows:
            a, b = _here(first, COL_J), _here(first, COL_W)
            gnd = f'OR(AND({a}="GND";{_is_power(b)});AND({b}="GND";{_is_power(a)}))'
            for col in (COL_J, COL_W):
                conditions.append(
                    Condition(f"{_addr(first, col)}:{_addr(end, col)}", gnd, RED_BOLD)
                )
            for col in (COL_I, COL_M):
                box = f"[.${column(col)}${SEARCH_ROW + 1}]"
                search = f'IF({box}="";0;ISNUMBER(SEARCH({box};{_here(first, col)})))'
                conditions.append(
                    Condition(f"{_addr(first, col)}:{_addr(end, col)}", search, RED_BOLD)
                )
        faced = any((con := self.con_of(c)) is not None and con.pin_rows is not None
                    for c, _ in blocks)  # fmt: skip
        widths: list[float] = [16 if faced else 6, 16, 36, 16, 16, 40, 4]
        widths += [16, 36, 16, 22, 16, 22, 16]  # the harness side up to its Length
        widths += [16, 22, 16, 16, 22]  # Solder / Connection and the wire after it
        widths += [16, 16, 22, 16, 36]  # Level and the far end
        widths += [22] * max(len(self.far), 1) + [4]
        for far in self.far:
            if far.group_col is not None:
                widths += [16, 36, 16, 16, 40, 16, 4]
        if self.leads:
            conditions = self.insert_leads(conditions, widths)
        self.wrap_cells()
        self.fit_columns(widths)
        cells = g.rows()
        scale = print_scale(widths[COL_H : self.last_col + 1])
        sheet = Sheet(
            self.name,
            cells,
            widths=tuple(widths),
            page=Page("A4", True, scale, f"{view.name}{DOT}{self.name}"),
            print_range=f"H6:{_addr(last, self.last_col)}",
            conditions=tuple(conditions),
            repeat_rows=HARNESS_HEADING,
            breaks=page_breaks(row_heights(cells, widths), HARNESS_HEADING, self.blocks, scale),
            heights=fitted_heights(cells, widths, HARNESS_HEADING[1] + 1),
        )
        return sheet, g.open_values()

    def fit_columns(self, widths: list[float]) -> None:
        """Widen each column to the longest word of its column headings, so that no heading
        breaks inside a word, and of its wrapped texts (up to `COLOUR_MM`: `PWR-RET` and
        `SENSE_GND` stay whole), and a Color or Pigtail lead column of the near blocks to its
        longest colour (`Brown (BN)` on one line, up to `COLOUR_MM`) (VIS4-12)."""
        colours: dict[int, float] = {}
        for (r, c), cell in self.g.cells.items():
            if not cell.style.wrap or not isinstance(cell.value, str) or c >= len(widths):
                continue
            if cell.style == HEAD:
                widths[c] = max(widths[c], _mm_up(word_mm(cell.value, bold=True)))
                if r in self.head_rows and cell.value in ("Color", LEAD_HEAD):
                    # a lead with its length (R111) gets more room: Brown (BN), 150 mm
                    colours[c] = LEAD_MM if cell.value == LEAD_HEAD else COLOUR_MM
            elif r > HARNESS_HEADING[1]:
                need = min(word_mm(cell.value, cell.style.bold), COLOUR_MM)
                widths[c] = max(widths[c], _mm_up(need))
        for first, end in self.block_rows:
            for r in range(first, end + 1):
                for c, most in colours.items():
                    found = self.g.cells.get((r, c))
                    if found is not None and isinstance(found.value, str) and found.value:
                        need = min(text_mm(found.value) + PADDING_MM, most)
                        widths[c] = max(widths[c], _mm_up(need))

    def wrap_cells(self) -> None:
        """A text below the heading rows that has a value to its right wraps, where the value
        would cut it at the edge of its column; its row gets the height (VIS4-12)."""
        cells = self.g.cells
        for (r, c), cell in list(cells.items()):
            if r <= HARNESS_HEADING[1] or cell.style.wrap or not isinstance(cell.value, str):
                continue
            right = cells.get((r, c + 1))
            if cell.value and right is not None and right.value != "":
                cells[r, c] = replace(cell, style=replace(cell.style, wrap=True))

    def insert_leads(self, conditions: list[Condition], widths: list[float]) -> list[Condition]:
        """Insert the two lead columns (after the near and the far Color) and fill them: the
        cells, the open values, the formulas, the conditions and the widths move; returns the
        moved conditions (TPL-04)."""
        g = self.g
        g.cells = {
            (r, moved(c)): replace(cell, formula=moved_formula(cell.formula))
            for (r, c), cell in g.cells.items()
        }
        g.open = {(r, moved(c)): what for (r, c), what in g.open.items()}
        widths.insert(LEAD_NEAR, 16)
        widths.insert(LEAD_FAR, 16)
        self.last_col = moved(self.last_col)
        for row in self.head_rows:
            g.put(row, LEAD_NEAR, LEAD_HEAD, HEAD)
            g.put(row, LEAD_FAR, LEAD_HEAD, HEAD)
        for row in self.yellow_rows:
            g.put(row, LEAD_NEAR, "", YELLOW)
            g.put(row, LEAD_FAR, "", YELLOW)
        for row, col, end, end_pin in self.lead_cells:
            g.given(row, col, lead_text(self.view, end, end_pin), LEAD_HEAD)
        if self.further_head is not None:
            g.put(self.further_head, LEAD_NEAR, LEADS_HEAD, HEAD)
        for row, w in self.further_leads:
            parts, missing = [], False
            for cid, pid in _ends(w):
                c = self.view.connector(cid) if cid is not None else None
                if c is None or pid is None or not (c.meta.pigtail and c.meta.pigtail_splice):
                    continue
                text = lead_text(self.view, c, pid)
                missing = missing or not text
                parts.append(f"{_end_text(cid, pid)}: {text or TO_FILL}")
            if parts:
                g.put(row, LEAD_NEAR, "; ".join(parts), FILL if missing else BOX)
                if missing:
                    g.open[row, LEAD_NEAR] = LEAD_HEAD
        return [
            Condition(moved_range(x.cells), moved_formula(x.formula), x.style) for x in conditions
        ]

    def spliced_end(self, c: ConnectorView) -> bool:
        return self.leads and bool(c.meta.pigtail and c.meta.pigtail_splice)

    def head_marks(self) -> str:
        """The marks of the head: `[no SGND*]` when a signal ground pin of a box connector has
        no wire, then `[no X, no Y]` for the signals that plan.json label_not_connected names
        and a connector leaves without a wire (the field {no} of a label, R100)."""
        marks = [NO_SGND] if self.signal_ground_open() else []
        patterns = label_not_connected(self.view.config)
        found: dict[str, None] = {}
        if patterns:
            for c in sorted(self.view.connectors(), key=lambda x: natural_key(x.id)):
                if c.is_splice:
                    continue
                wired = {p for p in c.pins if self.attached.get((c.id, p))}
                for p in c.pins:
                    text = not_connected_text(patterns, [p], c.signals, wired)
                    if text:
                        found[text] = None
        if found:
            marks.append("[" + ", ".join(found) + "]")
        return " ".join(marks)

    def signal_ground_open(self) -> bool:
        """True when a pin of role `signal_ground` of a box connector has no wire."""
        for c in self.view.connectors():
            if c.id not in self.box:
                continue
            for p in c.pins:
                if c.pin(p).role == "signal_ground" and not self.attached.get((c.id, p)):
                    return True
        return False

    def title(self, row: int) -> None:
        """H8: Harness <H6>-<N6>: the near blocks <–> the far blocks, each by its connector name
        in the harness, or with plan.json block_names device by the device of its CON_ sheet
        (R104 TPL-27). A text, not a formula: H8 is in the heading rows, which print on every
        page, and LibreOffice shows 0 for a formula there (VIS4-02)."""
        shown = []
        for end in (self.sides.near, self.sides.far):
            texts = []
            for c in end:
                con = self.con_of(c)
                texts.append(con.device if con is not None and self.names == "device" else c.id)
            shown.append(" + ".join(texts))
        h6 = self.g.cells[5, COL_H].value
        value = f"Harness {h6}-{self.view.name}: {shown[0]}"
        if shown[1]:
            value += f" <–> {shown[1]}"
        self.g.put(row, COL_H, value, TITLE)

    def part_tables(self, row: int) -> int:
        """*used Connectors*, *used Cable Types* and *used Backshells*; the next free row."""
        g = self.g
        g.put(row, COL_H, "used Connectors", BOLD)
        for col, head in ((COL_H, "No."), (COL_I, "Part No."), (COL_O, "Quantity"),
                          (COL_P, "Remark"), (COL_Q, USED_IN)):  # fmt: skip
            g.put(row + 1, col, head, HEAD)
        row += 2
        for n, (part, ids) in enumerate(used_connectors(self.view), start=1):
            g.put(row, COL_H, n)
            g.given(row, COL_I, part, "Part No.")
            g.put(row, COL_O, len(ids))
            remark = part_description(self.view, part)
            if remark:
                g.put(row, COL_P, remark)
            g.put(row, COL_Q, ", ".join(ids), WRAP_BOX)  # nothing to its right; the page ends
            row += 1
        row += 1
        g.put(row, COL_H, "used Cable Types", BOLD)
        heads = ((COL_H, "No."), (COL_I, "Part No."), (COL_M, "Gauge"),
                 (COL_N, "Remark"), (COL_O, CONDUCTORS), (COL_P, "Colours"),
                 (COL_Q, WIRES_HERE), (COL_R, WIRES_PER), (COL_T, TOTAL_HEAD))  # fmt: skip
        for col, head in heads:
            g.put(row + 1, col, head, HEAD)
        row += 2
        for part in self.cable_types:
            ws = [w for w in self.wires if w.meta.part_id and str(w.meta.part_id) == part]
            per = self.wires_per_cable(ws)
            g.put(row, COL_H, self.type_no[part])
            g.put(row, COL_I, part)
            self.type_cells(row, ws)
            g.given(row, COL_R, "" if per == TO_FILL else per, WIRES_PER)
            self.per_cable[part] = per
            self.type_rows[part] = row
            row += 1
        by_cable: dict[str, list[WireView]] = defaultdict(list)
        for w in self.wires:
            if not w.meta.part_id and not w.is_shield:
                by_cable[w.cable].append(w)
        for cable in sorted(by_cable, key=natural_key):
            ws = by_cable[cable]
            g.given(row, COL_I, None, "Part No.")
            self.type_cells(row, ws)
            g.put(row, COL_N, f"{cable}: {', '.join(w.id for w in ws)} without part_id")
            g.put(row, COL_R, self.wires_per_cable(ws))
            row += 1
        row += 1
        g.put(row, COL_H, "used Backshells", BOLD)
        for col, head in ((COL_H, "No."), (COL_I, "Part No."), (COL_O, "Quantity"),
                          (COL_P, "Remark")):  # fmt: skip
            g.put(row + 1, col, head, HEAD)
        g.put(row + 2, COL_I, NO_BACKSHELLS, Style())
        return row + 4

    def wires_per_cable(self, ws: Sequence[WireView]) -> Value:
        """The wires of one type in one cable: 1 in a WireViz bundle (each wire a part of its
        own), else the wires of the type in the cable; `to fill in` when cables differ."""
        cables = {c.id: c for c in self.view.cables()}
        counts: dict[str, int] = defaultdict(int)
        for w in ws:
            counts[w.cable] += 1
        sizes = {
            1 if w.cable in cables and cables[w.cable].category == "bundle" else counts[w.cable]
            for w in ws
        }
        return sizes.pop() if len(sizes) == 1 else TO_FILL

    def type_cells(self, row: int, ws: Sequence[WireView]) -> None:
        """Gauge, Conductors per cable (the WireViz wirecount; 1 for a wire of a bundle),
        Colours and the number of wires of a row of used Cable Types."""
        cables = {c.id: c for c in self.view.cables()}
        gauges = sorted({f"{w.gauge} {w.gauge_unit}" if w.gauge_unit else str(w.gauge)
                         for w in ws if w.gauge and not w.is_shield}, key=natural_key)  # fmt: skip
        colours = sorted({w.colour for w in ws if w.colour}, key=str.casefold)
        cores = sorted(
            {
                1 if cables[w.cable].category == "bundle" else cables[w.cable].wirecount
                for w in ws
                if w.cable in cables
            }
        )
        self.g.put(row, COL_M, ", ".join(gauges))
        if len(cores) == 1:
            self.g.put(row, COL_O, cores[0])
        elif cores:
            self.g.put(row, COL_O, ", ".join(str(n) for n in cores))
        self.g.put(row, COL_P, ", ".join(colour_text(c) for c in colours))
        self.g.put(row, COL_Q, sum(1 for w in ws if not w.is_shield))

    def block(self, row: int, c: ConnectorView, rows: list[_Row], first: bool) -> int:
        """One near connector: its heading rows, then one row per pin; the next free row."""
        g, view = self.g, self.view
        con = self.con_of(c)
        g.put(row, COL_B, self.block_name(c), TITLE)
        link = _part_link(view, c)
        if link:
            g.put(row + 1, COL_H, f"Part link: {link}", Style())
        if con is not None and c.meta.icd_doc:
            g.put(row + 2, COL_B, str(c.meta.icd_doc), Style())
        if con is not None:
            g.put(row + 3, COL_F, "Device Side", BOLD)
            g.put(row + 4, COL_B, f"Data from {con.name}", Style())
            g.put(row + 4, COL_F, con.description, Style(), _there(con.name, 10, 1))
        g.put(row + 3, COL_H, "Harness Side", BOLD)
        g.put(row + 4, COL_H, *self.head_label(c))
        if self.far:  # the far connectors' heads over their pin columns (R111)
            g.put(row + 3, self.far[0].pin_col, "Harness Side", BOLD)
            for far in self.far:
                value, _style, formula = self.head_label(far.connector)
                g.put(row + 4, far.pin_col, value, HEAD_WRAP, formula)
        head = row + 5
        if con is not None:
            for n, text in enumerate(DEVICE_HEAD):
                g.put(head, COL_B + n, text, HEAD)
            if con.pin_rows is not None:
                g.put(head, COL_A, PIN_ROW_HEAD, HEAD)
        for n, text in enumerate(HARNESS_HEAD):
            g.put(head, COL_H + n, text, HEAD)
        self.head_rows.append(head)
        for far in self.far:
            of = far.con.device if far.con is not None else far.connector.id
            g.put(head, far.pin_col, f"Pinout (of {of})", HEAD)
            if first and far.con is not None and far.group_col is not None:
                g.put(head - 3, far.group_col, self.block_name(far.connector), TITLE)
                g.put(head - 2, far.group_col, "Device Side", BOLD)
                g.put(head - 1, far.group_col, f"Data from {far.con.name}", Style())
                for n, text in enumerate(PIN_HEAD):
                    g.put(head, far.group_col + n, text, HEAD)
        start = head + 1
        before = ""  # the joint of the row above: a run into one joint names it once
        for n, r in enumerate(rows):
            named = bool(r.joint) and (r.second is None or r.joint != before)
            self.pin_row(start + n, r, con, named)
            before = r.joint
        end = start + max(len(rows), 1) - 1
        self.blocks.append((row, end))
        if rows:
            self.block_rows.append((start, end))
            self.wire_rows.append((start, end, True))
            self.harness_rows += range(start, start + len(rows))
        return end + 2

    def head_label(self, c: ConnectorView) -> tuple[Value, Style, str]:
        """The head of a connector over its pin column (the value, its style and its formula):
        the connector label of the plan (R100), as on Labels and the canvas; else TYPE
        [HARNESS:DEVICE:CONNECTOR] as in 5.3 (a formula over its CON sheet); else TYPE
        [HARNESS:ID]. A near block has it over the harness side, and each far connector over
        its far pin column (R111). Worked out once per connector: a far connector heads one column
        in every block, and the label reads all the wires."""
        if c.id not in self.heads:
            self.heads[c.id] = self._head_label(c)
        return self.heads[c.id]

    def _head_label(self, c: ConnectorView) -> tuple[Value, Style, str]:
        view, box, con = self.view, self.box.get(c.id), self.con_of(c)
        ctype = connector_type(c)
        label = connector_label(view, c)
        if label:
            return label, BOLD, ""
        if box is not None and con is not None:
            value = f"{ctype} [{view.name}:{con.device}:{box.connector}]"
            formula = (
                f'{_text(ctype + " [")}&{_here(5, COL_N)}&":"&{_there(con.name, 0, 1)}'
                f'&":"&{_there(con.name, 1, 1)}&"]"'
            )
            return value, BOLD, formula
        return f"{ctype} [{view.name}:{c.id}]", BOLD, ""

    def pin_row(self, row: int, r: _Row, con: ConSheet | None, named: bool = False) -> None:
        """One near pin row; `named`: the row names its joint in Solder / Connection."""
        g = self.g
        pin, w = r.pin, r.wire
        if r.box_pin and con is not None:
            pr, vals = con.pins[pin], con.values[pin]
            g.put(row, COL_B, vals[0], GREY, _there(con.name, pr, 0))
            for n in range(1, 5):
                g.put_cell(row, COL_B + n, _copy(vals[n], _there(con.name, pr, n)))
            if con.pin_rows is not None:
                g.put_cell(row, COL_A, _copy(con.pin_rows[pin], _there(con.name, pr, COL_F)))
            if not r.wired:
                self.yellow_rows.append(row)
                for col in range(COL_H, self.last_col + 1):
                    g.put(row, col, "", YELLOW)
                if not self.noted:
                    g.put(row, COL_I, NOT_CONNECTED_TEXT, YELLOW)
                    self.noted = True
                return
            g.put(row, COL_H, vals[0], BOX, _here(row, COL_B))
            g.put_cell(row, COL_I, _copy(vals[1], _here(row, COL_C)))
            g.put_cell(row, COL_J, _copy(vals[2], _here(row, COL_D)))
            g.put_cell(row, COL_T, _copy(vals[3], _here(row, COL_E)))
        else:
            c = r.connector
            g.put(row, COL_H, cell_value(pin))
            if pin_function(c, pin):
                g.put(row, COL_I, pin_function(c, pin))
            word = direction_word(c, pin)
            if word:
                g.put(row, COL_J, word)
            if c.pin(pin).level:
                g.put(row, COL_T, str(c.pin(pin).level))
        if w is None:
            return
        g.given(row, COL_K, colour_text(w.colour), "Color")
        if self.spliced_end(r.connector):
            self.lead_cells.append((row, LEAD_NEAR, r.connector, pin))
        kind = self.wire_cells(row, w)
        if named:
            g.put(row, COL_O, r.joint)
        if r.second is not None:  # the wire after the joint: its own colour, type and length
            v = r.second
            g.given(row, COL_P, colour_text(v.colour), "Color")
            kind = self.wire_cells(row, v, (COL_Q, COL_S, COL_R))
            source = COL_Q
        else:
            source = COL_L
        if not r.far:
            return
        far_c, far_pin, far_w = r.far[0]
        far = self.far_index[far_c.id]
        g.put(row, far.pin_col, cell_value(far_pin))
        g.put(row, COL_U, kind, FILL if kind == TO_FILL else BOX, _here(row, source))
        g.given(row, COL_V, colour_text(far_w.colour), "Color")
        if self.spliced_end(far_c):
            self.lead_cells.append((row, LEAD_FAR, far_c, far_pin))
        con_f = far.con
        if con_f is not None and far_pin in con_f.pins:
            pr, vals = con_f.pins[far_pin], con_f.values[far_pin]
            g.put_cell(row, COL_W, _copy(vals[2], _there(con_f.name, pr, 2)))
            g.put_cell(row, COL_X, _copy(vals[1], _there(con_f.name, pr, 1)))
        else:
            word, signal = self.far_words(far_c, far_pin)
            if word:
                g.put(row, COL_W, word)
            if signal:
                g.put(row, COL_X, signal)
        self.group_cells(row, far, far_pin)

    def far_words(self, c: ConnectorView, pin: str) -> tuple[str, str]:
        """The Direction word (device view) and the Function of a far pin, as values."""
        con = self.con_of(c)
        if con is not None and pin in con.values:
            vals = con.values[pin]
            return str(vals[2]), vals[1]
        return direction_word(c, pin), pin_function(c, pin)

    def group_cells(self, row: int, far: _Far, pin: str) -> None:
        """The far device side of a row: the far pin with the copies of its far `CON_...` row."""
        if far.group_col is None or far.con is None:
            return
        g, col, con = self.g, far.group_col, far.con
        if pin not in con.pins:
            g.put(row, col, cell_value(pin))
            return
        pr, vals = con.pins[pin], con.values[pin]
        g.put(row, col, vals[0])
        for n in range(1, 5):
            g.put_cell(row, col + n, _copy(vals[n], _there(con.name, pr, n)))

    def kind_or_empty(self, w: WireView) -> Value:
        return self.type_no[str(w.meta.part_id)] if w.meta.part_id else ""

    def wire_cells(
        self, row: int, w: WireView, cols: tuple[int, int, int] = (COL_L, COL_M, COL_N)
    ) -> Value:
        """Cable / Type, Shielding and Length of a wire in the columns `cols` of a row (the wire
        from the near pin, or the wire after a joint); the Cable / Type as shown."""
        g = self.g
        kind_col, shield_col, length_col = cols
        kind = self.kind_or_empty(w)
        g.given(row, kind_col, kind, "Cable / Type", TYPED)
        shield = shielding(w, self.shielded)
        if shield:
            g.put(row, shield_col, shield, TYPED)
        g.given(row, length_col, length_mm(self.view, w), LENGTH_HEAD, TYPED)
        return kind if kind != "" else TO_FILL

    def further(self, row: int, wires: list[WireView]) -> int:
        """*Further wires*: each wire that ends on no near row."""
        g = self.g
        g.put(row, COL_H, "Further wires", BOLD)
        heads = ((COL_H, "Wire"), (COL_I, "From"), (COL_J, "To"),
                 (COL_K, "Color"), (COL_L, "Cable / Type"),
                 (COL_M, "Shielding / (Grouping)"), (COL_N, LENGTH_HEAD))  # fmt: skip
        for col, text in heads:
            g.put(row + 1, col, text, HEAD)
        self.further_head = row + 1
        start = row + 2
        for n, w in enumerate(wires):
            r = start + n
            g.put(r, COL_H, w.id)
            g.put(r, COL_I, _end_text(w.from_connector, w.from_pin))
            g.put(r, COL_J, _end_text(w.to_connector, w.to_pin))
            g.given(r, COL_K, colour_text(w.colour), "Color")
            ends = [self.view.connector(cid) for cid, _ in _ends(w) if cid is not None]
            if any(c is not None and self.spliced_end(c) for c in ends):
                self.further_leads.append((r, w))
            self.wire_cells(r, w)
        self.wire_rows.append((start, start + len(wires) - 1, False))
        return start + len(wires) + 1

    def sums(self, row: int) -> int:
        """*Total length of each cable type*: one row per type; the last row used. A type with a
        wire without a length has no total (`to fill in`), not the sum of the others."""
        g = self.g
        g.put(row, COL_H, SUMS_TITLE, BOLD)
        for col, text in ((COL_H, "No."), (COL_I, "Part No."), (COL_N, SUM_HEAD)):
            g.put(row + 1, col, text, HEAD)
        lengths: dict[int, list[Fraction]] = defaultdict(list)
        missing: dict[int, int] = defaultdict(int)
        for first, last, joints in self.wire_rows:
            pairs = ((COL_L, COL_N), (COL_Q, COL_R)) if joints else ((COL_L, COL_N),)
            for x in range(first, last + 1):
                for kind_col, length_col in pairs:
                    t, length = g.get(x, kind_col), g.get(x, length_col)
                    if t is None or length is None or isinstance(t.value, str):
                        continue
                    if isinstance(length.value, str):
                        missing[int(t.value)] += 1
                    else:
                        lengths[int(t.value)].append(Fraction(repr(length.value)))
        r = row + 1
        for part in self.cable_types:
            no = self.type_no[part]
            r += 1
            type_row, per = self.type_rows[part], self.per_cable[part]
            g.put(r, COL_H, no)
            g.put(r, COL_I, part)
            if isinstance(per, str) or missing[no]:
                g.given(r, COL_N, None, SUM_HEAD)
            else:
                terms = [
                    f"SUMIF({_span(kc, a, b)};{_here(r, COL_H)};{_span(lc, a, b)})"
                    for a, b, joints in self.wire_rows
                    for kc, lc in (
                        ((COL_L, COL_N), (COL_Q, COL_R)) if joints else ((COL_L, COL_N),)
                    )
                ]
                total = float(sum(lengths[no], Fraction(0)) / per)
                total = int(total) if total.is_integer() else round(total, 9)
                g.put(r, COL_N, total, BOX, f"({'+'.join(terms)})/{_here(type_row, COL_R)}")
            if missing[no]:
                g.put(
                    r,
                    COL_O,
                    f"{missing[no]} wire{'s' if missing[no] != 1 else ''} without a length",
                    Style(),
                )
            shown = g.cells[r, COL_N].value
            g.put(type_row, COL_T, shown, FILL if shown == TO_FILL else BOX, _here(r, COL_N))
        return r

    def reference(self, row: int, far: _Far) -> int:
        """The reference pinout of a far box connector under its device side group; the last
        row."""
        if far.con is None or far.group_col is None:
            return row
        g, col, con = self.g, far.group_col, far.con
        g.put(row, col, self.block_name(far.connector), TITLE)
        if far.connector.meta.icd_doc:
            g.put(row + 1, col, str(far.connector.meta.icd_doc), Style())
        source = self.view.connector(self.box[far.connector.id].source)  # its CON sheet's
        order = REFERENCE_ICD if source is not None and source.meta.icd_order else REFERENCE_HARNESS
        g.put(row + 2, col, REFERENCE_LINE.format(device=con.device, order=order), NOTE)
        row += 1  # the line of the team template (R111)
        g.put(row + 2, col, f"Data from {con.name}", Style())
        for n, text in enumerate((*PIN_HEAD, USED_IN_ROW)):
            g.put(row + 3, col + n, text, HEAD)
        first, last = (
            (self.harness_rows[0], self.harness_rows[-1]) if self.harness_rows else (0, -1)
        )
        found: dict[tuple[int, Value], int] = {}
        for x in range(first, last + 1):
            cell = g.get(x, col)
            if cell is not None and cell.value != "":
                found.setdefault(_key(cell.value), x)
        r = row + 3
        for pin in con.pins:
            r += 1
            pr, vals = con.pins[pin], con.values[pin]
            g.put(r, col, vals[0], GREY, _there(con.name, pr, 0))
            for n in range(1, 5):
                g.put_cell(r, col + n, _copy(vals[n], _there(con.name, pr, n)))
            if last < first:
                continue
            used = found.get(_key(vals[0]))
            match = f"MATCH({_here(r, col)};{_span(col, first, last)};0)"
            g.put(
                r, col + 5, "" if used is None else used + 1, BOX,
                f'IF(ISNA({match});"";{match}+{first})',
            )  # fmt: skip
        return r


def _end_text(cid: str | None, pin: str | None) -> str:
    return "open end" if cid is None else f"{cid}.{pin}"


def part_description(view: HarnessView, part: str) -> str:
    """The description of a part in a usable `config/parts.json` (the Remark of *used
    Connectors*, as the team template writes it), or ""."""
    f = view.config.file("parts")
    raw = f.values().get("parts") if f.usable and part else None
    entry = raw.get(part) if isinstance(raw, dict) else None
    text = entry.get("description") if isinstance(entry, dict) else None
    return one_line(text) if isinstance(text, str) and text.strip() else ""


def _part_link(view: HarnessView, c: ConnectorView) -> str:
    """The link of the part of a connector in a reviewed `config/parts.json`, or ""."""
    f = view.config.file("parts")
    raw = f.values().get("parts") if f.usable else None
    entry = raw.get(c.meta.part_id or "") if isinstance(raw, dict) else None
    link = entry.get("link") if isinstance(entry, dict) else None
    return link if isinstance(link, str) else ""


# ---- Cover, Change_Register, Notes ---------------------------------------------------------------


def _cover_values(view: HarnessView) -> dict[str, str]:
    """The values of the fields of the cover texts of `plan.json` (`hds.config.COVER_FIELDS`)."""
    return {
        "harness": view.name,
        "kind": view.meta.harness.kind or "",
        "pn": _meta_text(view, "pn"),
        "revision": latest_revision(view) or "",
        "title": _meta_text(view, "title") or view.name,
        "change": latest.version if (latest := view.meta.latest_change) else "",
    }


def cover_texts_of(view: HarnessView) -> dict[str, str | None]:
    """The document number, release, company and contact of the cover (`plan.json`, the keys of
    `hds.config.COVER_KEYS`); the harness's own WireViz `metadata.company` comes first."""
    texts = cover_texts(view.config, _cover_values(view))
    # the text of the harness's company (a logo tag of the HTML page gives none)
    texts["cover_company"] = company_text(_meta_text(view, "company")) or texts["cover_company"]
    return texts


def cover(view: HarnessView) -> tuple[Sheet, list[Open]]:
    g = _Grid(COVER)
    latest = latest_revision(view)
    texts = cover_texts_of(view)
    for r, label, value in (
        (1, "Doc.-No.", texts["cover_document_number"]),
        (2, "Version", latest),
        (3, "Release", texts["cover_release"]),
    ):
        g.put(r, 4, label, BOLD)
        g.given(r, 5, value, label)
    kind = view.meta.harness.kind
    change = view.meta.latest_change
    held = (
        (4, "Part No.", _meta_text(view, "pn")),
        (5, "Harness label", view.meta.harness.label or ""),
        (
            6,
            "Harness kind",
            f"{kind} ({view.config.types.kind_name(kind) or kind})" if kind else "",
        ),
        (7, SUB_VERSION, change.version if change is not None else ""),
    )
    for r, label, value in held:
        if value:
            g.put(r, 4, label, BOLD)
            g.put(r, 5, value)
    last = _cover_fields(g, view)
    # A17 and A19: plan.json cover_title and cover_plan_line, else the title and the plan line
    # (R104 TPL-24)
    titles = cover_titles(view.config, _cover_values(view))
    for r, key, default in (
        (16, "cover_title", _meta_text(view, "title") or view.name),
        (18, "cover_plan_line", PLAN_LINE.format(name=view.name)),
    ):
        text = titles.get(key, default)
        if text:
            g.cells[r, 0] = Cell(text, BIG, span=6)
        else:
            g.cells[r, 0] = Cell(TO_FILL, BIG_FILL, span=6)
            g.open[r, 0] = COVER_TITLE_WHAT[key]
    description = _meta_text(view, "description")
    if description:
        g.cells[19, 0] = Cell(description, CENTRE, span=6)
    company = texts["cover_company"]
    if company:
        g.cells[20, 0] = Cell(company, BIG, span=6)
    else:
        g.cells[20, 0] = Cell(TO_FILL, BIG_FILL, span=6)
        g.open[20, 0] = "Company"
    stamp_line = f"{TOOL_NAME} {__version__}, WireViz {wireviz_version()}"
    g.cells[22, 0] = Cell(stamp_line, CENTRE, span=6)
    g.cells[23, 0] = Cell(OVERWRITE_TEXT, CENTRE, span=6)
    g.cells[24, 0] = Cell(NOTICE, CENTRE, span=6)
    g.put(35, 2, "Contact Information", BOLD)
    g.given(36, 3, texts["cover_contact"], "Contact Information")
    contact = g.cells[36, 3]  # over D to F, wrapped at the page edge
    g.cells[36, 3] = replace(contact, span=3, style=replace(contact.style, wrap=True))
    widths = cover_widths(g)
    for (r, c), cell in list(g.cells.items()):
        if c in (4, 5):  # the labels and the values wrap (VIS4-11)
            g.cells[r, c] = replace(cell, style=replace(cell.style, wrap=True))
    rows = g.rows()
    sheet = Sheet(
        COVER,
        rows,
        widths=widths,
        page=Page("A4", False, portrait_scale(widths), f"{view.name}{DOT}{COVER}"),
        print_range=f"A2:F{max(40, last)}",
        heights=fitted_heights(rows, widths),
    )
    return sheet, g.open_values()


def cover_widths(g: _Grid) -> tuple[float, ...]:
    """The columns of the cover, together one A4 portrait page wide at 100 % (VIS4-11): the
    labels (E) as wide as the longest label up to `COVER_LABEL_MAX`, the values (F) as wide as
    the longest value up to what leaves `COVER_LEFT_MIN` for A to D, and A to D share the rest
    as `COVER_WIDTHS` does. A longer text wraps."""
    labels = [c.value for (r, k), c in g.cells.items() if k == 4 and isinstance(c.value, str)]
    values = [str(c.value) for (r, k), c in g.cells.items() if k == 5]
    label = max([COVER_WIDTHS[4], *(_mm_up(text_mm(t, bold=True) + PADDING_MM) for t in labels)])
    label = min(label, COVER_LABEL_MAX)
    value = max([COVER_WIDTHS[5], *(_mm_up(text_mm(t) + PADDING_MM) for t in values)])
    value = min(value, PORTRAIT_WIDTH_MM - label - COVER_LEFT_MIN)
    rest = PORTRAIT_WIDTH_MM - label - value
    left = [math.floor(rest * w / sum(COVER_WIDTHS[:4]) * 2) / 2 for w in COVER_WIDTHS[:3]]
    return (*left, rest - sum(left), label, value)


COVER_TITLE_WHAT = {
    "cover_title": "Cover title (plan.json cover_title: a field has no value)",
    "cover_plan_line": "Cover plan line (plan.json cover_plan_line: a field has no value)",
}
# The rows of the cover that hold the own fields of the harness (R74): below the harness kind,
# then below the notice, then after the contact information.
COVER_FIELD_ROWS = (*range(8, 16), *range(26, 35))
COVER_MORE_ROW = 38


def _cover_fields(g: _Grid, view: HarnessView) -> int:
    """Put the own fields of the harness on the cover; return the last row used (0: none)."""
    defs = view.config.types.fields_of_kind(view.meta.harness.kind)
    values = view.meta.harness.fields
    listed = {f.name for f in defs}
    rows = [(f.label, field_text(field_value(values, f.name), f.unit)) for f in defs]
    rows += [(k, field_text(v)) for k, v in values if k not in listed]
    last = 0
    for n, (label, value) in enumerate(rows):
        r = (
            COVER_FIELD_ROWS[n]
            if n < len(COVER_FIELD_ROWS)
            else (COVER_MORE_ROW + n - len(COVER_FIELD_ROWS))
        )
        g.put(r, 4, label, BOLD)
        g.given(r, 5, value, label)
        last = r + 1
    return last


def register_rows(view: HarnessView, harness_sheet: str) -> list[tuple[str | None, ...]]:
    """The rows of the sheet Change_Register: each WireViz revision (key, "", date, name, the
    harness sheet, change log), followed by the rows of the sidecar change register that belong
    to it (revision, version, date, by, sheets, text; None for a date, name or text that is not
    given), then the rows of the register that belong to no revision of the harness."""

    def change_row(c: Change) -> tuple[str | None, ...]:
        return (
            c.revision or "",
            c.version,
            c.date,
            one_line(c.by) if c.by else None,
            one_line(c.sheets) if c.sheets else harness_sheet,
            one_line(c.text) if c.text else None,
        )

    changes = view.meta.changes
    out: list[tuple[str | None, ...]] = []
    keys: set[str] = set()
    for key, rec in revisions(view):
        keys.add(key)
        out.append(
            (
                key,
                "",
                one_line(rec.get("date")),
                one_line(rec.get("name")),
                harness_sheet,
                one_line(rec.get("changelog")),
            )
        )
        out += [change_row(c) for c in changes if c.revision == key]
    out += [change_row(c) for c in changes if c.revision not in keys]
    return out


def change_register(view: HarnessView, harness_sheet: str) -> tuple[Sheet, list[Open]]:
    g = _Grid(REGISTER)
    g.put(1, COL_B, f"Change register of {view.name}", TITLE)
    heads = ("Version", "Sub-Version", "Date", "Name", "Sheets", "Description")
    for n, text in enumerate(heads):
        g.put(3, COL_B + n, text, REGISTER_HEAD)
    entries = register_rows(view, harness_sheet)
    for n, row in enumerate(entries):
        for k, v in enumerate(row):
            if v is None:  # a value of a row of the change register that nobody typed
                g.given(4 + n, COL_B + k, None, f"{heads[k]} of {row[1]}")
            else:
                g.put(4 + n, COL_B + k, v)
    if not entries:
        g.put(4, COL_B, NO_REVISION, Style())
    last = 4 + max(len(entries), 1) - 1
    scale = print_scale(REGISTER_WIDTHS)
    sheet = Sheet(
        REGISTER,
        g.rows(),
        widths=REGISTER_WIDTHS,
        page=Page("A4", True, scale, f"{view.name}{DOT}{REGISTER}"),
        print_range=f"B4:G{last + 1}",
    )
    return sheet, g.open_values()


def legend(view: HarnessView) -> tuple[str, ...]:
    """The legend of the Notes sheet: with spliced pigtail leads (TPL-04) also the line of the
    lead columns, and the Shielding search box one column to the right."""
    if not has_leads(view):
        return LEGEND
    out = [line.replace(*SEARCH_SHIELD) for line in LEGEND]
    out.insert(out.index(COLOUR_LEGEND) + 1, LEAD_LEGEND)
    return tuple(out)


def notes(view: HarnessView) -> tuple[Sheet, list[Open]]:
    """The sheet Notes. With pigtail colour codes and plan.json `notes_layout` `beside` (the
    default, roadmap R111) as the team template: the table of each code in column B, the team
    notes (plan.json notes, R103) beside them in column E, the legend under both across B to E.
    Otherwise (`stacked`, or no code) one under the other in column B: the team notes, each
    heading in bold, then the legend under its heading (R104 TPL-26), then the tables; without
    team notes the legend starts in B5. A sheet a little taller than a page prints a little
    smaller on one page (`one_page_scale`, VIS4-18)."""
    g = _Grid(NOTES)
    g.put(1, COL_B, "Notes", TITLE)
    cons = sorted(view.connectors(), key=lambda c: natural_key(c.id))
    codes = codes_in_use(view.meta, (c.id for c in cons))
    team = plan_notes(view.config)
    lines = legend(view)
    if codes and notes_layout(view.config) == "beside":
        right = _team_notes(g, team, 4, COL_E)
        row = 4
        for name, cids in codes.items():
            row = _pigtail_table(g, view, name, cids, row, NOTES_TABLE_SPAN, right) + 1
        row = max(row, right + 1 if team else 0)
        g.put(row, COL_B, LEGEND_HEAD, Style(bold=True, size_pt=14), span=NOTES_BESIDE_SPAN)
        for n, line in enumerate(lines):
            g.put(row + 1 + n, COL_B, line, WRAP, span=NOTES_BESIDE_SPAN)
        widths = beside_widths(view, codes)
    else:
        row = 4
        if team:
            row = _team_notes(g, team, row, COL_B) + 1
            g.put(row, COL_B, LEGEND_HEAD, TITLE)
            row += 1
        for n, line in enumerate(lines):
            g.put(row + n, COL_B, line, WRAP)
        row += len(lines) + 1
        for name, cids in codes.items():
            row = _pigtail_table(g, view, name, cids, row) + 1
        widths = NOTES_WIDTHS
    cells = g.rows()
    heights = fitted_heights(cells, widths)
    page = Page("A4", False, one_page_scale(cells, widths, heights), f"{view.name}{DOT}{NOTES}")
    sheet = Sheet(NOTES, cells, widths=widths, page=page, heights=heights)
    return sheet, g.open_values()


def _team_notes(
    g: _Grid, team: Sequence[tuple[str | None, Sequence[str]]], row: int, col: int
) -> int:
    """The team notes (plan.json notes) from `row` in column `col` under the heading Team notes,
    each heading of a group in bold with an empty row before it (not before the first); the row
    after the last line, `row` itself without notes."""
    if not team:
        return row
    g.put(row, col, TEAM_NOTES, TITLE)
    row += 1
    for n, (heading, said) in enumerate(team):
        if heading is not None:
            if n:
                row += 1
            g.put(row, col, heading, BOLD)
            row += 1
        for line in said:
            g.put(row, col, line, WRAP)
            row += 1
    return row


def beside_widths(view: HarnessView, codes: dict[str, list[str]]) -> tuple[float, ...]:
    """The columns of the Notes sheet with the tables beside the team notes (R111): A, B (Pin
    and the connectors that use a code) and C (Color and the lead lengths) as wide as their
    longest text, a gap D, and E for the team notes up to the width of an A4 portrait page."""
    names = ["Pin", PIGTAIL_USED_HEAD, *(cid for cids in codes.values() for cid in cids)]
    values = [LEAD_LENGTH_HEAD, "Color", TO_FILL, LEADS_NOT_SPLICED]
    for name, cids in codes.items():
        ends = [x for cid in cids if (x := view.connector(cid)) is not None]
        values += [str(x.meta.pigtail_length) for x in ends if x.meta.pigtail_length]
        code = view.config.types.colour_code(name)
        if code is not None:
            pins = [p for x in ends for p in x.pins]
            last = min(last_pin(pins) or len(code.colours), len(code.colours))
            values += [words for _, words in code_rows(code, last)]
    b = max(NOTES_B_MIN, *(_mm_up(text_mm(t, bold=True) + PADDING_MM) for t in names))
    c = max(NOTES_C_MIN, *(_mm_up(text_mm(t, bold=True) + PADDING_MM) for t in values))
    left = NOTES_BESIDE_A + b + c + NOTES_BESIDE_GAP
    return (NOTES_BESIDE_A, b, c, NOTES_BESIDE_GAP, max(NOTES_E_MIN, PORTRAIT_WIDTH_MM - left))


def lead_length_cell(c: ConnectorView | None, cid: str) -> tuple[str | None, str]:
    """The Lead length of a connector in a pigtail table (R111): the typed length (sidecar
    pigtail_length); None (`to fill in`) for spliced leads without one; for leads that are the
    harness wires themselves, `LEADS_NOT_SPLICED`. The second value is what a `to fill in`
    asks for."""
    what = LEAD_LENGTH_WHAT.format(cid=cid)
    if c is None:
        return LEADS_NOT_SPLICED, what
    if c.meta.pigtail_length:
        return str(c.meta.pigtail_length), what
    return (None if c.meta.pigtail_splice else LEADS_NOT_SPLICED), what


def _pigtail_table(
    g: _Grid,
    view: HarnessView,
    name: str,
    cids: list[str],
    row: int,
    span: int = 1,
    free: int | None = None,
) -> int:
    """The table of the pigtail colour code `name` from `row` (R94): its heading, the
    connectors that use it with the length of their leads (R111), the colour of each pin, and
    the source of the code; the row after it. `span`: the columns of the heading and the
    source line (2 beside the team notes); from row `free` on, below the team notes, the
    source line spans B to E."""
    g.put(row, COL_B, PIGTAIL_HEADING.format(code=name), Style(bold=True, wrap=span > 1), span=span)
    g.put(row + 1, COL_B, PIGTAIL_USED_HEAD, HEAD)
    g.put(row + 1, COL_C, LEAD_LENGTH_HEAD, HEAD)
    row += 2
    for cid in cids:
        value, what = lead_length_cell(view.connector(cid), cid)
        g.put(row, COL_B, cid)
        g.given(row, COL_C, value, what)
        row += 1
    code = view.config.types.colour_code(name)
    if code is None:
        g.given(row, COL_B, None, PIGTAIL_WHAT.format(code=name))
        return row + 1
    pins = [p for cid in cids if (c := view.connector(cid)) is not None for p in c.pins]
    last = min(last_pin(pins) or len(code.colours), len(code.colours))
    g.put(row, COL_B, "Pin", HEAD)
    g.put(row, COL_C, "Color", HEAD)
    for k, (n, words) in enumerate(code_rows(code, last)):
        g.put(row + 1 + k, COL_B, n)
        g.put(row + 1 + k, COL_C, words)
    row += 1 + last
    if free is not None and row >= free:
        span = NOTES_BESIDE_SPAN
    if code.source:
        g.put(row, COL_B, code.source, WRAP, span=span)
    else:
        g.put(row, COL_B, TO_FILL, FILL, span=span)
        g.open[row, COL_B] = PIGTAIL_SOURCE_WHAT.format(code=name)
    return row + 1


# ---- the front sheets ----------------------------------------------------------------------------


def front_sheets(view: HarnessView, overview: str | None = None) -> list[tuple[Sheet, list[Open]]]:
    """The sheets of the 5.3 layout, each with its `to fill in` cells (sheet, cell, what): Cover,
    Change_Register, the harness sheet, Notes and the `CON_...` sheets (natural order).
    `overview`: the file name of the connection overview PDF written with the plan (R102); the
    harness sheet names it in H7."""
    name = harness_sheet_name(view)
    found = boxes(view)
    firsts = {b.sheet: b for b in found.values()}
    cons = {s: con_sheet(view, b) for s, b in firsts.items()}
    harness = _HarnessSheet(view, name, cons, overview).build()
    return [
        cover(view),
        change_register(view, name),
        harness,
        notes(view),
        *((con.sheet, con.open) for con in cons.values()),
    ]


__all__ = [
    "COVER",
    "MANUFACTURE_53",
    "NOTES",
    "OVERVIEW_LINE",
    "REGISTER",
    "front_sheets",
    "harness_sheet_name",
    "item_numbers",
    "latest_revision",
    "plan_sides",
    "used_connectors",
]
