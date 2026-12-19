# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The harness plan: one `.ods` per harness, from the WireViz harness, the sidecar and the config.

    write_plan(load_harness("bench.yml"), Path("bench_plan.ods"))

The plan starts with the sheets in the layout of HDS 5.3.0 (`hds.ods.layout53`: *Cover*,
*Change_Register*, the harness sheet, *Notes* and the `CON_...` sheets), then the eleven work
sheets below (`SHEETS`, with *Workmanship* and *Requirements* when they are used), each printed on
A4 landscape at a fixed scale (the largest whole percent, at most 100, at which the columns fit one
page wide) with the heading rows (the title, the length note on the sheets that show lengths, the
search boxes and the column headings) repeated at the top of every page:

- *Start here*: the open items: the ends that are not decided (a wire end on no connector), the
  connectors and cables of the `.yml` that no connection set uses (WireViz leaves them out), the
  connectors with a pigtail or a family-like type that no family of `parts.json` matches (only when
  there are some: `hds.family_gaps`, R104 TPL-28), the count of the cells that read `to fill in` on
  each sheet (the sheets of the 5.3 layout first; a formula cell that copies one is not counted):
  first those that manufacture needs (parts, lengths, gauges, colours, labels, terminations:
  `MANUFACTURE`), then the others; and the counts of the rule report (open errors, open warnings,
  waived warnings, waivers without effect, not checked; the rules not checked grouped by the config
  file, or the sidecar data, that would let them be checked).
- *Production*: one block per connector (natural ID order, the splices last) with a heading row,
  then one row per wire end at each pin, so both ends of every wire are listed: where it goes, its
  part, colour, gauge, length (in mm) and where the length is measured to at each end
  (`ConnectorMeta.length_to`), the label, the shield end at each end, the strip length at this end
  (`WireMeta.strip_a_mm` / `strip_b_mm`) and an empty column *Done* to tick by hand. When a wire of
  the harness has an EMC class (sidecar `emc_class`), the last column *EMC class* (after *Done*)
  gives the class of each wire row (`to fill in` for a wire without one); else it is not there. A
  run of pins with no wire and no signal is one row "3 to 9"; it and a pin with a signal and no
  wire read `not connected`, the word of every sheet. The heading of a splice gives its
  termination (sidecar `termination` of its pin 1: a crimp splice or a solder joint). A page
  starts before a block that does not fit on what is left of a page. The column *Colour name*
  after *Colour* gives the name of the colour code in the words of WireViz (`GNYE`:
  green/yellow) on the WireViz colour of the code (its first colour) as the background; *Cut
  list* and *Pin matrix* have it too. The colour names and the blocks of *Pin matrix* come from
  `hds.pin_matrix`, the rows of the Workbench. When a connector's factory pigtail leads are
  spliced to the harness wires (sidecar `pigtail` and `pigtail_splice`), the column *Pigtail
  lead* after *Colour name* gives the colour of the lead at each spliced end (`Brown (BN)`,
  `to fill in` when the code gives the pin none; empty at the other ends), so that the bench
  does not match a lead to a wire by colour (HF6-01); *Cut list* has it too, naming each
  spliced end (`ADCS_J2.2: Brown (BN)`). Without such a connector the column is not there.
- *Pin matrix*: one block per connector and splice (in the order of *Production*), with a
  heading row that names the far ends, and a row under it with a column pair (pin, pin label)
  for each far connector or splice (and `open end`). Then one row per wire at each pin where
  the wire starts (A end): pin, pin label, wire, colour, colour name, gauge, length, and the pin
  and pin label at its far end in the pair of that far end. A pin with two wires has two rows.
  A pin where wires only end (B end) names them (`B end: W1:1`); a pin without a wire reads
  `not connected`. A page starts before a block that does not fit, as on *Production*. Its
  `to fill in` cells repeat those of *Production* and are not counted again.
- *Cut list*: one row per wire: cable, colour, gauge, length, the point each end is measured to,
  the cut length from rear to rear, the strip length at each end, both ends and the label. The cut
  length is the length less the depth (`ConnectorMeta.depth_mm`) of each end measured to the face,
  in mm, worked out with exact decimals. It reads `to fill in` when the length,
  the point of an end or the depth of a face end is missing, or when the unit is not mm, cm or m
  and a depth is to be taken off. An open end takes nothing off. A length that is not longer than
  the depths reads `not longer than the depths`.
- *BOM*: the WireViz bill of materials (`wireviz.wv_bom`), its own columns and rows; a quantity
  of 0 or less (a cable without a length) reads `to fill in`. Under it, a line per contact part
  of the sidecar (`PinMeta.contact_part`, counted), a line for the open ends, and a line each for
  the connectors and the cables of the `.yml` without a wire.
- *Budget*: the mass and length budget (`hds.budget`, roadmap R21): the length of the wires of
  each gauge and the length of each cable (every wire of a cable, also one that no connection
  uses, over the length of the cable), then one mass line per connector (not a solder joint),
  contact part, cable and wire part, and shield: its part, count, length, the `mass_g` (per
  piece) or `mass_g_per_m` (per metre) of its part in `config/parts.json`, and its mass with
  exact decimals; then the total. A line without a part, a mass or a length reads `to fill in`
  and says why in *Note*; the total is then the total of the other lines and reads
  `incomplete: N lines without a mass`. Its `to fill in` cells count on *Start here* with the
  other values (not those for manufacture) and are listed on *Review*.
- *Pinout*: one block per connector that is not a splice, one row per pin with the sidecar pin
  data (direction, level, current, role, termination, contact part, the crimp tool of the contact
  part in `config/parts.json`, function); a pin without a wire asks for nothing (an empty cell,
  not `to fill in`). When a connector of the harness has rows (sidecar
  `connectors.<c>.rows`), the last column *Pin row* gives the row of each pin on the face of its
  connector (counted from 1); it is empty for a pin in no row and for a connector without rows.
  Without rows the column is not there. A page starts before a block that does not fit, as on
  *Production*.
- *Labels*: the label of the harness itself (sidecar `harness.label`), the kind of the harness
  (sidecar `harness.kind`: FM, EM, QM, Flatsat or TVAC, with its meaning) in the row *harness
  kind*, the label of each connector
  that is not a splice, and the label at each end of each wire (an open end is named so). When a
  wire of the harness has an EMC class, the last column *EMC class* gives the class of each wire
  end (`to fill in` for a wire without one; empty on the harness and connector rows); else it is
  not there. The connector label follows the label format of
  `config/plan.json` (`hds.config.label_format`): by default the sidecar `label` when one is
  typed, else the MPN before HARNESS:DEVICE:DEVICE CONNECTOR (`EX-MD25S-01 [H1:CDH:J3]`), and
  after it the lines left open on purpose (`no SGND` for an open pin of role signal_ground,
  plan.json `label_not_connected_roles`, and the signals of `label_not_connected`); or the
  sidecar `label` only, or HARNESS:DEVICE:DEVICE CONNECTOR (`W001:MTQ1:J01`), or the WireViz type
  or the MPN before that (`CONN-EX-25 [H1:CDH:J3]`), or the team's pattern. The heading of a
  connector block shows it, and so does the harness sheet of the 5.3 layout.
- *Test*: the tests of each net (the wires joined at connector pins and at splices; a splice or
  a solder joint is one node, inside the insulation, so it is not probed): a continuity test from
  the first pin of the net to each other connector pin, with the wires on the way; an open end
  and a net with one pin or none say why they have no test; then, with two nets or more, an
  isolation test of each net against every other net. The pins and nets are in natural order;
  Result and Checked by stay empty for the person who tests.
- *Workmanship* (only when a reviewed `config/workmanship.json` gives `references`; else the
  sheet is not there, roadmap R97): the processes of the harness (`hds.workmanship.processes`)
  with their item and reference (`to fill in` when the file gives none; the row `connector
  termination` names the connectors with a wired pin that has no termination, its reference
  always `to fill in`), then a block per splice and joint: its count of wires with the limit of
  the team (`joint-wire-count not checked` without `max_wires_per_joint`), its reference and its
  location (always `to fill in`: WireViz holds none; the row `pigtail_splice` of the connectors
  with spliced pigtail leads has its location `to fill in` too, HF6-01); then the review list
  once, a row per item of `splice_checks` that names all the splices and joints, with an empty
  column *Done*. Its `to fill in` cells count on *Start here* (the locations for manufacture)
  and are listed on *Review*.
- *Requirements* (only when an item of the harness names a requirement ID: sidecar `reqs` of the
  harness, a connector or a wire; else the sheet is not there, roadmap R20): one row per ID of
  each item, in the order of the sidecar: the harness file, the requirement ID, its title in
  `config/requirements.csv` (`not in config/requirements.csv` when the list does not have it;
  empty without a list) and the item (`harness`, `connector J1`, `wire W1:1`).
- *Review*: the rule report (`hds.drc.run_drc`): the open findings, the waived findings with the
  reason, the waivers without effect and what was not checked; then each cell that reads
  `to fill in`, by sheet and cell; then the sources: the ICD of each connector and the link of
  each part the harness uses. It has no release entry and no ticks.
- *Provenance*: the Harness Design Studio and WireViz versions that made the plan, and the name
  and SHA-256 of each input file (`hds.provenance.stamp`): the `.yml`, the `.meta.yaml` and the
  config files; with a config folder, the row *Config set* says which files the kind of the
  harness chose (`config/kinds/<KIND>/`). Names are relative to the harness folder; the sheet
  holds no date.

Every length is in mm, and every length heading names its unit (`Length [mm] (end to end)`,
`Strip A [mm]`): one unit for all the sheets. WireViz holds a length in its own unit (m unless
the cable says otherwise); mm, cm and m are turned into mm with exact decimals, and a length in
another unit is shown as written, with its unit (`3 ft`).

A value that neither the `.yml`, the `.meta.yaml` nor the config holds reads exactly `to fill in`:
nothing is invented. WireViz stores 0 for a cable without a length, so a length of 0 reads
`to fill in` too. `parts.json` is read only when a person has reviewed it (not a placeholder).

The search boxes (the row above the column headings): a text typed there marks the cells of the
column below that contain it, through a conditional format
`AND(box<>"";ISNUMBER(SEARCH(box;cell)))`; the document turns regular expressions and wildcards
off, so the text is read as typed.

The page breaks are an estimate, not a measurement: each row is one line of `ROW_MM` (the title
in proportion to its font size), a column heading as many lines as its text takes in the width
of its column; a page holds `PAGE_HEIGHT_MM` at the print scale, less the heading rows.

The independent check of a written plan is `hds.ods.verify`; it imports nothing from here."""

from __future__ import annotations

import math
import re
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import Any

from hds.adapter import ConnectorView, HarnessView, WireView, snapshot
from hds.budget import NOT_COUNTED, MassLine, harness_budget
from hds.colours import COLOUR_HEX
from hds.config import (
    KINDS_DIR,
    LABEL_DEFAULT,
    OUTPUT_FILES,
    connector_label_text,
    label_format,
    label_mpn,
    label_not_connected,
    label_open_roles,
    label_pattern_fields,
    not_connected_text,
)
from hds.drc import DrcReport, items_with_reqs, run_drc
from hds.family_gaps import family_gaps, gaps_line
from hds.files import atomic_write_bytes
from hds.meta import ConnectorMeta
from hds.ods.fit import height_mm as fit_height
from hds.ods.fit import lines as fit_lines
from hds.ods.odf import (
    Cell,
    Condition,
    Page,
    Sheet,
    Style,
    Workbook,
    column,
    write_ods,
)
from hds.pigtail import colour_text, pin_number
from hds.pin_matrix import NOT_CONNECTED, colour_name
from hds.pin_matrix import blocks as matrix_blocks
from hds.pin_rows import natural_key
from hds.provenance import ROLES, TOOL_NAME, stamp
from hds.reqs import LABEL as REQS_LABEL
from hds.reqs import KnownRequirements, RequirementsError, load_requirements
from hds.vocabulary import SHIPPED, Types
from hds.workmanship import (
    CONNECTOR_TERMINATION,
    PIGTAIL_SPLICE,
    node_kind,
    node_termination,
    nodes,
    processes,
    reference,
    wires_at,
    wires_text,
    workmanship,
)
from wireviz.wv_bom import bom_list

TO_FILL = "to fill in"
START, PRODUCTION, CUT_LIST, BOM, PINOUT = "Start here", "Production", "Cut list", "BOM", "Pinout"
LABELS, TEST, REVIEW, PROVENANCE = "Labels", "Test", "Review", "Provenance"
PIN_MATRIX, BUDGET = "Pin matrix", "Budget"
REQUIREMENTS = "Requirements"  # only when an item of the harness names a requirement ID
WORKMANSHIP = "Workmanship"  # only when a reviewed config/workmanship.json gives references
SHEETS = (
    START, PRODUCTION, PIN_MATRIX, CUT_LIST, BOM, BUDGET, PINOUT, LABELS, TEST, REVIEW, PROVENANCE,
)  # fmt: skip
# The sheets whose `to fill in` cells are counted on Start here and listed on Review.
OPEN_VALUE_SHEETS = (PRODUCTION, CUT_LIST, BOM, BUDGET, PINOUT, LABELS, TEST)
DOT = " · "
OPEN_END = "open end"
NO_SHIELD = "no shield"
SPLICE = "splice"
CONTINUITY = "continuity"
ISOLATION = "isolation"
OTHER_NETS = "every other net"
NO_TEST = "no continuity test (open end)"
NO_TEST_ONE = "no continuity test (one pin)"
NO_TEST_NO_PIN = "no continuity test (no connector pin)"
SEARCH_LABEL = "Search:"
PAGE_WIDTH_MM = 276  # A4 landscape less the margins of 10 mm, less 1 mm kept free
PAGE_HEIGHT_MM = 175  # A4 landscape less the margins and the page header
ROW_MM = Fraction("4.52")  # one line of 10 pt
CHAR_MM = Fraction("1.9")  # one character of 10 pt
PAD_MM = Fraction(2)  # the inner space of a cell
LENGTH = "Length [mm] (end to end)"
LENGTH_NOTE = (
    "Lengths are in mm. Length: the cable length of WireViz in mm, between the points of Length "
    "to (rear: the rear of the connector; face: its mating face); a length in a unit other than "
    "mm, cm or m is shown as written, with its unit."
)
CUT_LENGTH = "Cut length [mm] (rear to rear)"
CUT_NOTE = (
    f"{LENGTH_NOTE} {CUT_LENGTH}: the length less the depth (depth_mm) of each end measured to "
    "the face."
)
NOT_LONGER = "not longer than the depths"
MM_PER_UNIT = {"mm": Decimal(1), "cm": Decimal(10), "m": Decimal(1000)}  # by definition

START_HEAD = ("Open item", "Count", "Where")
START_WIDTHS = (60, 20, 190)
HARNESS_KIND = "harness kind"  # the Kind of the second row of Labels
CONFIG_SET = "Config set"
ENDS_NOT_DECIDED = "Ends not decided"
NOT_WIRED = "Parts without a wire"
# the near and far ends of the harness sheet cannot be told (rule plan-ends; only when open)
PLAN_ENDS_ROW = "Near and far ends not clear"
PLAN_ENDS_WHERE = "{places}: set Plan side (near or far) of their connectors; see the sheet Review"
# connectors with a pigtail or a family-like type that no family of parts.json matches (R104
# TPL-28; only when there are some): their contact current stays not checked
FAMILY_GAPS_ROW = "Connectors no family rates"
FAMILY_GAPS_WHERE = (
    "{gaps}: add their MPN patterns to a family of config/parts.json (Config window: Add MPNs "
    "to families; or config --add-family-pattern)"
)
VALUES_FOR_MAKING = "Values to fill in for manufacture"
OTHER_VALUES = "Other values to fill in"
# The column headings whose `to fill in` cells hold up manufacture: parts, lengths, gauges,
# colours, labels, terminations. The headings of the 5.3 layout come from `hds.ods.layout53`.
MANUFACTURE = frozenset({
    "Wire part", "Colour", "Gauge", "Length [mm] (end to end)", "Length to (here)",
    "Length to (far end)", "Length to (A)", "Length to (B)", "Cut length [mm] (rear to rear)",
    "Strip (here) [mm]", "Strip A [mm]", "Strip B [mm]", "Label", "Shield end (here)",
    "Shield end (far end)", "Qty", "P/N", "Termination", "Contact part", "Crimp tool",
    "Location", "Pigtail lead",
})  # fmt: skip
NOT_CHECKED_BY = re.compile(r"config/[\w./-]+?\.(?:json|csv)")
SIDECAR_DATA = "sidecar data"
OTHER_REASONS = "other"
RULE_COUNTS = (
    "Open errors", "Open warnings", "Waived warnings", "Waivers without effect", "Not checked",
)  # fmt: skip
SEE_REVIEW = "see the sheet Review"
COLOUR_NAME = "Colour name"  # next to the colour code; the cell has the colour as background
PRODUCTION_HEAD = (
    "Pin", "Signal", "Wire", "Goes to", "Wire part", "Colour", COLOUR_NAME, "Gauge", LENGTH,
    "Length to (here)", "Length to (far end)", "Label", "Shield end (here)",
    "Shield end (far end)", "Strip (here) [mm]", "Done",
)  # fmt: skip
PRODUCTION_WIDTHS = (14, 24, 14, 22, 22, 14, 22, 16, 22, 20, 20, 20, 30, 30, 18, 12)
PRODUCTION_SEARCHED = ("Signal", "Wire", "Goes to", "Label")
# The column after Colour name on Production and Cut list when a connector of the harness has
# spliced pigtail leads (HF6-01): the colour of the factory lead, as on the 5.3 harness sheet.
LEAD = "Pigtail lead"
LEAD_WIDTH = 22
LEAD_AFTER = COLOUR_NAME
CUT_HEAD = (
    "Wire", "Cable", "Colour", COLOUR_NAME, "Gauge", LENGTH, "Length to (A)",
    "Length to (B)", CUT_LENGTH, "Strip A [mm]", "Strip B [mm]", "From (A)", "To (B)", "Label",
)  # fmt: skip
CUT_WIDTHS = (16, 14, 14, 22, 16, 22, 20, 20, 24, 16, 16, 22, 22, 24)
CUT_SEARCHED = ("Cable", "From (A)", "To (B)", "Label")  # (A holds the word Search:)
# Pin matrix: the columns of each pin, then a pair of columns for each far connector.
MATRIX_HEAD = ("Pin", "Pin label", "Wire", "Colour", COLOUR_NAME, "Gauge", LENGTH)
MATRIX_WIDTHS = (14, 24, 16, 14, 22, 16, 22)
MATRIX_FAR_HEAD = ("Far end {n}: pin", "Far end {n}: pin label")
MATRIX_FAR_WIDTHS = (16, 24)
MATRIX_SEARCH = (1, 2)  # Pin label, Wire
B_END = "B end: "  # a pin where wires end (B) and none starts (A): see the block of their A end
EMC_CLASS, EMC_CLASS_WIDTH = "EMC class", 18  # the last Production and Labels column, when used
PINOUT_HEAD = (
    "Pin", "Signal", "Direction", "Level", "Current [A]", "Role", "Termination", "Contact part",
    "Crimp tool", "Function", "Wires",
)  # fmt: skip
PINOUT_WIDTHS = (14, 30, 20, 18, 20, 20, 22, 26, 26, 50, 40)
PINOUT_SEARCH = (1, 9, 10)  # Signal, Function, Wires
PIN_ROW, PIN_ROW_WIDTH = "Pin row", 14  # the last Pinout column, only when a connector has rows
LABELS_HEAD = ("Item", "Kind", "End", "At", "Label")
LABELS_WIDTHS = (24, 22, 12, 30, 80)
LABELS_SEARCH = (3, 4)  # At, Label
TEST_HEAD = (
    "Test", "Net", "Wires", "From", "To", "Signal", "Expected", "Result", "Checked by",
)  # fmt: skip
TEST_WIDTHS = (12, 12, 34, 24, 24, 30, 44, 36, 36)
TEST_SEARCH = (2, 3, 4, 5)  # Wires, From, To, Signal
REVIEW_HEAD = ("Kind", "Item", "Rule", "Requirement", "Text")
REVIEW_WIDTHS = (30, 36, 40, 50, 170)
REVIEW_SEARCH = (1, 2, 4)  # Item, Rule, Text
REQUIREMENTS_HEAD = ("Harness", "Requirement", "Title", "Item")
REQUIREMENTS_WIDTHS = (50, 40, 110, 40)
REQUIREMENTS_SEARCH = (1, 2, 3)  # Requirement, Title, Item
NOT_IN_LIST = f"not in {REQS_LABEL}"  # the title of an ID that the known list does not have
WORKMANSHIP_HEAD = ("Item", "Process or check", "Reference", "Location", "Done")
WORKMANSHIP_WIDTHS = (34, 84, 116, 28, 12)
WORKMANSHIP_SEARCH = (1, 2)  # Process or check, Reference (A holds the word Search:)
WORKMANSHIP_NOTE = (
    "The processes of this harness, each with the reference that the bench follows "
    "(config/workmanship.json); then a block for each splice and joint, and the review list "
    "of the splices and joints once for all of them, to tick in Done by hand. WireViz holds no "
    "place along the harness: fill in the location of each splice and joint."
)
PROCESSES_BAND = "Processes of the harness and their references"
CHECKS_BAND = "Review list of each splice and joint: {names}"
PROVENANCE_HEAD = ("Item", "Value", "SHA-256")
PROVENANCE_WIDTHS = (34, 80, 150)
PROVENANCE_SEARCH = (1,)  # Value
PLACEHOLDER = " (placeholder)"
BUDGET_HEAD = (
    "Line", "Item", "Part", "Count", "Length [mm]", "Mass per piece [g]",
    "Mass per metre [g/m]", "Mass [g]", "Note",
)  # fmt: skip
BUDGET_WIDTHS = (20, 34, 30, 14, 22, 22, 24, 20, 100)
BUDGET_SEARCH = (1, 2)  # Item, Part
BUDGET_NOTE = (
    "Lengths are in mm, masses in g, from WireViz (lengths), the sidecar (part_id, contact_part) "
    "and config/parts.json (mass_g, mass_g_per_m); each cable counts all its wires and its "
    f"shield over its length. {NOT_COUNTED}"
)
GAUGE_BAND, CABLE_BAND, MASS_BAND = "Length per gauge", "Length per cable", "Mass"
TOTAL, COMPLETE = "total", "complete"
BOM_WIDTHS = {"Id": 10, "Description": 90, "Qty": 14, "Unit": 14, "Designators": 50}
BOM_WIDTH = 30  # every other column of the WireViz BOM
BOM_SEARCH = ("Description", "Designators")
BOM_OPTIONAL_FROM = 5  # the columns after Designators are WireViz's optional part columns
CONTACTS_BAND = "Contact parts of the sidecar (contact_part); not in the WireViz BOM"
OPEN_ENDS_BAND = "Open ends (a wire end on no connector); not in the WireViz BOM"
NOT_WIRED_BAND = (
    "Connectors and cables of the .yml without a wire (in no connection set); "
    "not in the WireViz BOM"
)
NOT_WIRED_LINES = {"connector": "Connector without a wire", "cable": "Cable without a wire"}
CONTACT = "Contact part "
OPEN_ENDS = "Open end"

_BLUE, _GREY, _AMBER, _YELLOW, _GREEN = "#9bc2e6", "#eeeeee", "#ffe699", "#ffff99", "#a9d18e"
TITLE = Style(bold=True, size_pt=14)
NOTE = Style(italic=True)
HEAD = Style(bold=True, background=_BLUE, border=True, wrap=True)
BAND = Style(bold=True, background=_GREY)
CELL = Style(border=True)
WRAP_CELL = Style(border=True, wrap=True)
FILL = Style(background=_AMBER, border=True)
BOX = Style(background=_YELLOW, border=True)
FOUND = Style(background=_GREEN)
FAR = Style(bold=True, background=_BLUE, border=True)  # the far connectors of a Pin matrix block

Value = str | int | float
Body = list[tuple[Cell | None, ...]]
Part = dict[str, Any]


# ---- small helpers ------------------------------------------------------------------------------


def _figure(v: float) -> str:
    return str(int(v)) if float(v).is_integer() else repr(v)


def _or_fill(v: object) -> Value:
    if v is None or v == "":
        return TO_FILL
    if isinstance(v, int | float) and not isinstance(v, bool):
        return v
    return str(v)


def _or_blank(v: object) -> Value:
    """A value, or "" (nothing asked) when there is none."""
    return "" if v is None or v == "" else _or_fill(v)


def _cell(v: Value) -> Cell:
    return Cell(v, FILL if v == TO_FILL else CELL)


def _cells(values: Sequence[Value]) -> tuple[Cell, ...]:
    return tuple(_cell(v) for v in values)


def colour_style(code: str | None) -> Style:
    """The style of a colour name cell: the WireViz colour of the code (the first colour of a
    code with more) as the background, the text white on a dark colour. A plain cell when the
    code has no WireViz colour."""
    code = (code or "").strip()
    first = code.split(":", 1)[0] if code.startswith("#") else COLOUR_HEX.get(code[:2], "")
    first = first.lower()
    if len(first) != 7 or any(ch not in "0123456789abcdef" for ch in first[1:]):
        return CELL
    r, g, b = (int(first[i : i + 2], 16) for i in (1, 3, 5))
    dark = r * 299 + g * 587 + b * 114 < 128_000
    return Style(background=first, colour="#ffffff" if dark else "", border=True)


def _colour_cells(code: str | None) -> tuple[Cell, Cell]:
    """The colour code (`to fill in` when there is none) and the colour name cells of a wire."""
    return _cell(_or_fill(code)), Cell(colour_name(code), colour_style(code) if code else CELL)


def spliced_end(c: ConnectorView | None) -> bool:
    """True when `c` has a pigtail colour code whose factory leads the bench splices to the
    harness wires (sidecar pigtail and pigtail_splice, R104 TPL-04)."""
    return c is not None and bool(c.meta.pigtail and c.meta.pigtail_splice)


def has_leads(view: HarnessView) -> bool:
    """True when a connector of the harness has spliced pigtail leads (`spliced_end`): the 5.3
    harness sheet, Production and Cut list then have the column Pigtail lead (TPL-04, HF6-01)."""
    return any(spliced_end(c) for c in view.connectors())


def lead_colour(view: HarnessView, c: ConnectorView, pin: str) -> str | None:
    """The colour code of the factory lead on pin `pin` of `c` (its pigtail colour code); None
    when the code is not a code of the project or gives the pin no colour."""
    code = view.config.types.colour_code(c.meta.pigtail)
    n = pin_number(pin)
    return code.colour(n) if code is not None and n is not None else None


def lead_text(view: HarnessView, c: ConnectorView, pin: str) -> str:
    """The lead on pin `pin` of `c` as the plan prints it: its colour in words with its code
    (`Brown (BN)`) and, when a person typed it, the length the leads are cut to (sidecar
    `pigtail_length`, roadmap R111): `Brown (BN), 150 mm`; "" when the code gives the pin no
    colour (the cell reads `to fill in`)."""
    text = colour_text(lead_colour(view, c, pin))
    if text and c.meta.pigtail_length:
        return f"{text}, {c.meta.pigtail_length}"
    return text


def _lead_cell(view: HarnessView, c: ConnectorView, pin: str) -> Cell:
    """The Pigtail lead cell of a Production row at a spliced end: the lead (`lead_text`) on the
    colour of the lead; `to fill in` when the code gives none."""
    text = lead_text(view, c, pin)
    return Cell(text, colour_style(lead_colour(view, c, pin))) if text else _cell(TO_FILL)


def leads_text(view: HarnessView, w: WireView) -> tuple[str, bool]:
    """The leads of the spliced ends of a wire, `ADCS_J2.2: Brown (BN)` (`; ` between two), and
    whether one reads `to fill in`; ("", False) when no end of the wire is spliced."""
    parts, missing = [], False
    for cid, pin in ((w.from_connector, w.from_pin), (w.to_connector, w.to_pin)):
        c = view.connector(cid) if cid is not None else None
        if c is None or pin is None or not spliced_end(c):
            continue
        text = lead_text(view, c, pin)
        missing = missing or not text
        parts.append(f"{_end_text(cid, pin)}: {text or TO_FILL}")
    return "; ".join(parts), missing


def lead_rows(view: HarnessView) -> list[tuple[str, str, str, str, str]]:
    """The spliced pigtail leads of the harness for the PDF for print (HF6-01): one row per wire
    end on a spliced connector (natural order of connector and pin), with the connector, the pin,
    the lead colour, the harness wire and its colour (`to fill in` for a missing colour)."""
    at = wire_ends(view)
    rows = []
    for c in sorted(view.connectors(), key=lambda x: natural_key(x.id)):
        if not spliced_end(c):
            continue
        for p in c.pins:
            for w, _end in at.get((c.id, p), []):
                lead = lead_text(view, c, p) or TO_FILL
                rows.append((c.id, p, lead, w.id, colour_text(w.colour) or TO_FILL))
    return rows


def _wire_key(w: WireView) -> tuple[object, ...]:
    return (natural_key(w.cable), w.wire == "s", natural_key(w.wire))


def _not_splices(view: HarnessView) -> list[ConnectorView]:
    return sorted(
        (c for c in view.connectors() if not c.is_splice), key=lambda c: natural_key(c.id)
    )


def print_scale(widths: Sequence[float]) -> int:
    """The largest whole percent, from 10 to 100, at which the columns print one page wide."""
    total = sum(widths)
    if total <= 0:
        return 100
    return min(100, max(10, math.floor(PAGE_WIDTH_MM * 100 / total)))


def search_formula(c: int, box_row: int = 2, first_row: int = 4) -> str:
    """True for a cell of column `c` that holds the text of the search box above it; `box_row`
    and `first_row` (the first row below the column headings) count from 1."""
    box, first = f"[.${column(c)}${box_row}]", f"[.{column(c)}{first_row}]"
    return f'AND({box}<>"";ISNUMBER(SEARCH({box};{first})))'


def _parts(view: HarnessView) -> dict[str, Part]:
    """The parts of `config/parts.json` when a person has reviewed it, else none."""
    f = view.config.file("parts")
    raw = f.values().get("parts") if f.usable else None
    if not isinstance(raw, dict):
        return {}
    return {str(k): v for k, v in raw.items() if isinstance(v, dict)}


def _end_text(cid: str | None, pin: str | None) -> str:
    return OPEN_END if cid is None else f"{cid}.{pin}"


def open_ends(view: HarnessView) -> list[str]:
    """Each wire end on no connector, as "W1:s end B", in wire order."""
    out = []
    for w in sorted(view.wires(), key=_wire_key):
        if w.from_connector is None:
            out.append(f"{w.id} end A")
        if w.to_connector is None:
            out.append(f"{w.id} end B")
    return out


def _connection_names(view: HarnessView) -> list[str]:
    """The designators that the connection sets of the YAML name as written (`J1`, `X.J5`)."""
    found: list[str] = []

    def walk(x: object) -> None:
        if isinstance(x, str):
            found.append(x)
        elif isinstance(x, dict):
            found.extend(str(k) for k in x)
        elif isinstance(x, list):
            for item in x:
                walk(item)

    walk(view.yaml_data.get("connections"))
    return found


def not_wired(view: HarnessView) -> list[tuple[str, str]]:
    """Each connector and cable of the YAML that no connection set uses, as (`connector` or
    `cable`, name): WireViz leaves it out of the harness, the drawing and its BOM. A name that a
    connection set gives (also as the template of `T.X1`) is used."""
    sep = view.harness.options.template_separator
    named = set(_connection_names(view))
    named |= {n.partition(sep)[0] for n in named if sep in n}
    out = []
    for section, kind, used in (
        ("connectors", "connector", view.harness.connectors),
        ("cables", "cable", view.harness.cables),
    ):
        entries = view.yaml_data.get(section)
        for name in sorted(map(str, entries if isinstance(entries, dict) else ()), key=natural_key):
            if name not in used and name not in named:
                out.append((kind, name))
    return out


# ---- the print set-up ---------------------------------------------------------------------------


def row_heights(rows: Sequence[Sequence[Cell | None]], widths: Sequence[float]) -> list[Fraction]:
    """The height of each row in mm at 100 %, an estimate: a line per paragraph of a text, a
    wrapped text as many lines as it takes in the width of its column, each line `ROW_MM` for
    10 pt and in proportion for a larger font."""
    width = [Fraction(str(w)) for w in widths]
    out = []
    for row in rows:
        height = ROW_MM
        for c, cell in enumerate(row):
            if cell is None or cell.value == "":
                continue
            parts = cell.value.split("\n") if isinstance(cell.value, str) else [""]
            if cell.style.wrap and isinstance(cell.value, str) and c < len(width):
                room = max(width[c] - PAD_MM, Fraction(1))
                lines = sum(max(1, math.ceil(len(p) * CHAR_MM / room)) for p in parts)
            else:
                lines = len(parts)
            size = max(Fraction(str(cell.style.size_pt or 10)) / 10, Fraction(1))
            height = max(height, ROW_MM * lines * size)
        out.append(height)
    return out


def fitted_heights(
    rows: Sequence[Sequence[Cell | None]], widths: Sequence[float], first: int = 0
) -> tuple[float, ...]:
    """The height in mm to store for each row (`hds.ods.fit`): a row from `first` on with a
    wrapped text of more than one line gets the height of its tallest cell, every other row 0
    (the reader sizes it). A reader such as LibreOffice sizes the rows of wrapped cells itself
    only on the sheet it shows first; the stored height holds on every sheet and on paper
    (VIS3-09, VIS4-12)."""
    out: list[float] = []
    for r, row in enumerate(rows):
        height, wrapped = 0.0, False
        for c, cell in enumerate(row):
            if cell is None or cell.value == "":
                continue
            size = cell.style.size_pt or 10
            text = cell.value if isinstance(cell.value, str) else ""
            if cell.style.wrap and text and r >= first:
                width = sum(widths[c : c + cell.span]) if c < len(widths) else 0
                n = fit_lines(text, width, cell.style.bold, size)
                wrapped = wrapped or n > 1
            else:
                n = text.count("\n") + 1
            height = max(height, fit_height(n, size))
        out.append(height if wrapped else 0)
    return tuple(out)


def page_breaks(
    heights: Sequence[Fraction],
    heading: tuple[int, int],
    blocks: Sequence[tuple[int, int]],
    scale: int,
) -> tuple[int, ...]:
    """The rows before which a page starts: the first row of a block (`blocks`: first and last
    row) that does not fit on what is left of the page, unless the page holds nothing yet. A page
    holds `PAGE_HEIGHT_MM` at `scale` percent, less the heading rows printed at its top; a block
    longer than a page is split where it falls."""
    room = Fraction(PAGE_HEIGHT_MM * 100, scale) - sum(heights[heading[0] : heading[1] + 1])
    sizes = {first: sum(heights[first : last + 1], Fraction(0)) for first, last in blocks}
    out: list[int] = []
    used = Fraction(0)
    for r in range(heading[1] + 1, len(heights)):
        if r in sizes and used and used + sizes[r] > room:
            out.append(r)
            used = Fraction(0)
        if used and used + heights[r] > room:
            used = Fraction(0)
        used += heights[r]
    return tuple(out)


def _band(cell: Cell | None) -> Cell | None:
    """The cell itself when it is in the band style, else None."""
    return cell if cell is not None and cell.style == BAND else None


def _blocks(rows: Sequence[Sequence[Cell | None]], first: int) -> list[tuple[int, int]]:
    """The blocks of a sheet: each from a heading row (one cell in the band style) to the row
    before the next one."""
    starts = [r for r in range(first, len(rows)) if len(rows[r]) == 1 and _band(rows[r][0])]
    if not starts:
        return []  # no block, as on a sheet of a harness without wires
    ends = [s - 1 for s in starts[1:]] + [len(rows) - 1]
    return list(zip(starts, ends, strict=True))


def _sheet(
    view: HarnessView,
    name: str,
    head: Sequence[str],
    widths: Sequence[float],
    search: Sequence[int],
    body: Body,
    note: str = "",
    breaks: bool = False,
    fit: bool = False,
) -> Sheet:
    """A sheet with the heading rows (the title, the note when given, the search boxes, the
    column headings), the body and the print set-up; with `breaks`, a page break before a block
    that does not fit on what is left of a page; with `fit`, the height of each body row whose
    wrapped cells take more than one line (`fitted_heights`)."""
    title = f"{view.name}{DOT}{name}"
    top: list[tuple[Cell | None, ...]] = [(Cell(title, TITLE),)]
    if note:
        top.append((Cell(note, NOTE),))
    search_row: list[Cell | None] = [Cell(SEARCH_LABEL, Style(bold=True)) if search else None]
    search_row += [None] * (len(head) - 1)
    for c in search:
        search_row[c] = Cell("", BOX)
    top += [tuple(search_row), tuple(Cell(h, HEAD) for h in head)]
    rows = [*top, *body]
    box_row, first = len(top) - 2, len(top)  # 0-based: the search boxes, the first body row
    last = max(len(rows), first + 1)
    conditions = tuple(
        Condition(
            f"{column(c)}{first + 1}:{column(c)}{last}",
            search_formula(c, box_row + 1, first + 1),
            FOUND,
        )
        for c in search
    )
    scale = print_scale(widths)
    heading = (0, first - 1)
    cuts: tuple[int, ...] = ()
    if breaks:
        cuts = page_breaks(row_heights(rows, widths), heading, _blocks(rows, first), scale)
    return Sheet(
        name=name,
        rows=tuple(rows),
        widths=tuple(widths),
        page=Page("A4", True, scale, title),
        print_range=f"A1:{column(len(head) - 1)}{last}",
        conditions=conditions,
        repeat_rows=heading,
        breaks=cuts,
        heights=fitted_heights(rows, widths, first) if fit else (),
    )


# ---- labels -------------------------------------------------------------------------------------


def connector_label(view: HarnessView, c: ConnectorView) -> str | None:
    """The label of a connector in the label format of the config (`hds.config.label_format`,
    `connector_label_text`): by default the sidecar `label` when one is typed, else
    `MPN [HARNESS:DEVICE:DEVICE CONNECTOR]` (R100); `sidecar`: the sidecar `label` (None when
    there is none); HARNESS:DEVICE:DEVICE CONNECTOR, `to fill in` for the one of the two that is
    missing (an inline connector names the harness it plugs into in place of the device, sidecar
    `mates_harness`), and HARNESS:ID for a connector that plugs into nothing; with
    `type_harness_device_connector` or `mpn_harness_device_connector` the WireViz type or the
    MPN before that in brackets (`CONN-EX-25 [H1:CDH:J3]`, `to fill in` when it is not given);
    or the pattern of the team (`{harness}-{device}/{connector}`), `to fill in` for each field
    without a value. The MPN is the WireViz `mpn`, else the `part_number` of the sidecar
    `part_id` in a reviewed `parts.json`."""
    m = c.meta
    fmt = label_format(view.config)
    no = ""
    if fmt == LABEL_DEFAULT or "no" in (label_pattern_fields(fmt) or ()):
        wired = {
            pin
            for w in view.wires()
            for cid, pin in ((w.from_connector, w.from_pin), (w.to_connector, w.to_pin))
            if cid == c.id and pin is not None
        }
        roles = {p: c.pin(p).role for p in c.pins}
        no = not_connected_text(
            label_not_connected(view.config), c.pins, c.signals, wired, roles,
            label_open_roles(view.config),
        )  # fmt: skip
    wv = view.harness.connectors.get(c.id)
    values = {
        "harness": view.name,
        "device": m.mates_device or m.mates_harness,
        "connector": m.mates_connector,
        "id": c.id,
        "type": c.type,
        "label": m.label,
        "mpn": label_mpn(getattr(wv, "mpn", None), m.part_id, _parts(view)),
        "no": no,
    }
    return connector_label_text(fmt, values)


def mates_text(m: ConnectorMeta) -> str:
    """What a connector plugs into, for the heading of its block: the device, `harness W011`
    for an inline connector (sidecar `mates_harness`, R31), else `to fill in`."""
    if m.mates_device:
        return m.mates_device
    return f"harness {m.mates_harness}" if m.mates_harness else TO_FILL


def _wire_label(w: WireView) -> Value:
    return _or_fill(w.meta.label or w.label)


# ---- Production ---------------------------------------------------------------------------------


def connector_heading(view: HarnessView, c: ConnectorView, full: bool = False) -> str:
    """The heading of a connector block; `full` adds the data of the Pinout sheet."""
    m = c.meta
    kind = SPLICE if c.is_splice else "connector"
    typ = " ".join(x for x in (c.type, c.subtype) if x) or TO_FILL
    parts = [c.id, kind, f"type: {typ}", f"part: {m.part_id or TO_FILL}"]
    if c.is_splice:  # a crimp splice or a solder joint: the termination of its pin
        parts.append(f"termination: {splice_termination(c) or TO_FILL}")
    if not c.is_splice:
        parts.append(f"mates: {mates_text(m)} / {m.mates_connector or TO_FILL}")
        parts.append(f"length to: {m.length_to or TO_FILL}")
        label = connector_label(view, c)
        if label:
            parts.append(f"label: {label}")
    if full:
        depth = TO_FILL if m.depth_mm is None else _figure(m.depth_mm)
        cycles = TO_FILL if m.max_mating_cycles is None else str(m.max_mating_cycles)
        parts += [
            f"manufacturer: {m.manufacturer or TO_FILL}",
            f"ICD: {m.icd_doc or TO_FILL} version {m.icd_version or TO_FILL}",
            f"depth [mm]: {depth}",
            f"max mating cycles: {cycles}",
        ]
    return DOT.join(parts)


def splice_termination(c: ConnectorView) -> str | None:
    """The termination of a splice (`crimp` or `solder`): the sidecar `termination` of its pin."""
    return c.pin(c.pins[0]).termination if c.pins else None


def harness_kind(view: HarnessView) -> Value:
    """The kind of the harness in words (`FM (flight model harness)`), or `to fill in`."""
    kind = view.meta.harness.kind
    return f"{kind} ({view.config.types.kind_name(kind) or kind})" if kind else TO_FILL


def config_set(view: HarnessView) -> str | None:
    """Which config files the kind of the harness chose, in words; None without a folder."""
    if view.config.directory is None:
        return None
    kind = view.config.kind
    if not kind:
        return "the base files (no harness kind)"
    own = [view.config.file(n).source for n in OUTPUT_FILES if view.config.file(n).kind == kind]
    if not own:
        return f"harness kind {kind}: no file in {KINDS_DIR}/{kind}/, the base files"
    return f"harness kind {kind}: {', '.join(own)} replace the base files"


def _length_to(c: ConnectorView | None) -> Value:
    if c is None:
        return OPEN_END
    return _or_fill(c.meta.length_to)


def _shielded(view: HarnessView) -> frozenset[str]:
    """The cables that have a shield."""
    return frozenset(c.id for c in view.cables() if c.shield)


def _shield_end(view: HarnessView, w: WireView, end: str, shielded: frozenset[str]) -> Value:
    """How the shield ends at end `a` (from) or `b` (to): the wire's own sidecar record first,
    then the record of the cable's shield (wire `s`). `shielded`: `_shielded(view)`."""
    if w.cable not in shielded:
        return NO_SHIELD
    records = (w.meta, view.meta.wire(w.cable, "s"))
    kind = next(
        (getattr(r, f"shield_end_{end}") for r in records if getattr(r, f"shield_end_{end}")), None
    )
    pin = next(
        (getattr(r, f"shield_pin_{end}") for r in records if getattr(r, f"shield_pin_{end}")), None
    )
    if not kind:
        return TO_FILL
    return f"{kind} (pin {pin})" if pin else str(kind)


def _goes_to(view: HarnessView, cid: str | None, pin: str | None) -> str:
    if cid is None:
        return OPEN_END
    far = view.connector(cid)
    return f"{cid}.{pin} ({SPLICE})" if far is not None and far.is_splice else f"{cid}.{pin}"


def _gauge(w: WireView) -> Value:
    gauge = None
    if w.gauge and not w.is_shield:
        gauge = f"{w.gauge} {w.gauge_unit}" if w.gauge_unit else w.gauge
    return _or_fill(gauge)


def in_mm(value: Value, unit: str | None) -> Value:
    """A length in `unit` in mm, with exact decimals; a text (`to fill in`) as it is. A unit
    other than mm, cm or m has no mm here: the length is shown as written (`3 ft`)."""
    if isinstance(value, str):
        return value
    per = MM_PER_UNIT.get(unit or "")
    if per is None:
        return f"{_figure(value)} {unit or TO_FILL}"
    mm = Decimal(repr(round(value, 9))) * per
    return int(mm) if mm == mm.to_integral_value() else float(mm)


def _length(w: WireView) -> Value:
    """The length in mm; `to fill in` when WireViz holds no length (0 or less)."""
    return in_mm(round(w.length, 9), w.length_unit) if w.length > 0 else TO_FILL


def _wire_row(
    view: HarnessView,
    here: ConnectorView,
    pin: str,
    w: WireView,
    end: str,
    shielded: frozenset[str],
    emc: bool,
    leads: bool = False,
) -> tuple[Cell, ...]:
    far_cid, far_pin = (w.to_connector, w.to_pin) if end == "a" else (w.from_connector, w.from_pin)
    far = view.connector(far_cid) if far_cid is not None else None
    signal = view.signal_of(here.id, pin) or view.signal_of(far_cid, far_pin)
    strip = w.meta.strip_a_mm if end == "a" else w.meta.strip_b_mm
    first: tuple[Value, ...] = (
        pin,
        _or_fill(signal),
        w.id,
        _goes_to(view, far_cid, far_pin),
        _or_fill(w.meta.part_id),
    )
    rest: tuple[Value, ...] = (
        _gauge(w),
        _length(w),
        _length_to(here),
        _length_to(far),
        _wire_label(w),
        _shield_end(view, w, end, shielded),
        _shield_end(view, w, "b" if end == "a" else "a", shielded),
        _or_fill(strip),
    )
    lead: tuple[Cell, ...] = ()
    if leads:  # the lead of a spliced end here; an empty cell at the other ends (HF6-01)
        lead = (_lead_cell(view, here, pin) if spliced_end(here) else Cell("", CELL),)
    cells = (*_cells(first), *_colour_cells(w.colour), *lead, *_cells(rest))
    cells += (Cell("", CELL),)  # Done: an empty box to tick by hand
    if emc:
        cells += _cells((_or_fill(w.meta.emc_class),))
    return cells


def _plain_row(pin: str, signal: str, what: str) -> tuple[Cell, ...]:
    return (Cell(pin, CELL), Cell(signal, CELL), Cell(what, CELL))


def _close_run(body: Body, spare: list[str]) -> None:
    """A run of spare pins as one row "3 to 9"; `to` and not a dash: a pin name may hold one."""
    if spare:
        text = spare[0] if len(spare) == 1 else f"{spare[0]} to {spare[-1]}"
        body.append(_plain_row(text, "", NOT_CONNECTED))
        spare.clear()


def wire_ends(view: HarnessView) -> dict[tuple[str, str], list[tuple[WireView, str]]]:
    """(connector, pin) -> the wire ends there, end `a` (from) or `b` (to), in wire order."""
    out: dict[tuple[str, str], list[tuple[WireView, str]]] = {}
    for w in view.wires():
        if w.from_connector is not None and w.from_pin is not None:
            out.setdefault((w.from_connector, w.from_pin), []).append((w, "a"))
        if w.to_connector is not None and w.to_pin is not None:
            out.setdefault((w.to_connector, w.to_pin), []).append((w, "b"))
    for ends in out.values():
        ends.sort(key=lambda e: (_wire_key(e[0]), e[1]))
    return out


def production_body(view: HarnessView) -> Body:
    at = wire_ends(view)
    shielded = _shielded(view)
    emc = has_emc_class(view)
    leads = has_leads(view)
    body: Body = []
    for c in sorted(view.connectors(), key=lambda x: (x.is_splice, natural_key(x.id))):
        body.append((Cell(connector_heading(view, c), BAND),))
        spare: list[str] = []
        for p in c.pins:
            ends = at.get((c.id, p), [])
            signal = c.signals.get(p, "")
            if not ends and not signal:
                spare.append(p)
                continue
            _close_run(body, spare)
            if not ends:
                body.append(_plain_row(p, signal, NOT_CONNECTED))
            for w, end in ends:
                body.append(_wire_row(view, c, p, w, end, shielded, emc, leads))
        _close_run(body, spare)
    return body


# ---- Cut list -----------------------------------------------------------------------------------


def _taken_off(c: ConnectorView | None) -> Decimal | None:
    """The depth in mm that an end takes off the length: 0 for an open end and a rear end, the
    sidecar `depth_mm` for a face end; None when it is not known."""
    if c is None or c.meta.length_to == "rear":
        return Decimal(0)
    if c.meta.length_to == "face" and c.meta.depth_mm is not None:
        return Decimal(repr(c.meta.depth_mm))
    return None


def cut_length(w: WireView, a: ConnectorView | None, b: ConnectorView | None) -> Value:
    """The length from rear to rear: the WireViz length less the depth of each face end, in the
    unit of the length, with exact decimals (REQ-WIRE-09). `to fill in` when a value is missing
    or a depth is to be taken off a length in a unit other than mm, cm or m."""
    depths = (_taken_off(a), _taken_off(b))
    if w.length <= 0 or depths[0] is None or depths[1] is None:
        return TO_FILL
    depth_mm = depths[0] + depths[1]
    length = Decimal(repr(round(w.length, 9)))
    if depth_mm:
        per_unit = MM_PER_UNIT.get(w.length_unit or "")
        if per_unit is None:
            return TO_FILL
        length -= depth_mm / per_unit
    if length <= 0:
        return NOT_LONGER
    return int(length) if length == length.to_integral_value() else float(length)


def cut_length_mm(w: WireView, a: ConnectorView | None, b: ConnectorView | None) -> Value:
    """The cut length from rear to rear (`cut_length`) in mm; when the unit has no mm and
    nothing is taken off, the length as written (`3 ft`)."""
    return in_mm(cut_length(w, a, b), w.length_unit)


def cut_list_body(view: HarnessView) -> Body:
    leads = has_leads(view)
    body: Body = []
    for w in sorted(view.wires(), key=_wire_key):
        a = view.connector(w.from_connector) if w.from_connector is not None else None
        b = view.connector(w.to_connector) if w.to_connector is not None else None
        values: tuple[Value, ...] = (
            _gauge(w),
            _length(w),
            _length_to(a),
            _length_to(b),
            cut_length_mm(w, a, b),
            _or_fill(w.meta.strip_a_mm),
            _or_fill(w.meta.strip_b_mm),
            _end_text(w.from_connector, w.from_pin),
            _end_text(w.to_connector, w.to_pin),
            _wire_label(w),
        )
        lead: tuple[Cell, ...] = ()
        if leads:  # the leads of its spliced ends, `ADCS_J2.2: Brown (BN)` (HF6-01)
            text, missing = leads_text(view, w)
            lead = (Cell(text, FILL if missing else CELL),)
        body.append((*_cells((w.id, w.cable)), *_colour_cells(w.colour), *lead, *_cells(values)))
    return body


# ---- Pin matrix ---------------------------------------------------------------------------------


def matrix_head(view: HarnessView) -> tuple[tuple[str, ...], tuple[float, ...]]:
    """The column headings and widths of Pin matrix: the pin columns, then a pair for each far
    connector, as many pairs as the block with the most far connectors has."""
    pairs = max((len(far) for _c, far in matrix_blocks(view)), default=0)
    head = list(MATRIX_HEAD)
    widths = list(MATRIX_WIDTHS)
    for n in range(1, pairs + 1):
        head += [h.format(n=n) for h in MATRIX_FAR_HEAD]
        widths += MATRIX_FAR_WIDTHS
    return tuple(head), tuple(widths)


def pin_matrix_body(view: HarnessView) -> Body:
    """A block for each connector that is the A end of a wire: a heading row, a row with the
    names of the far connectors over their columns, then each pin of the connector in natural
    order. A pin with wires that start there has one row per wire (the pin and its label
    repeat): the wire, its colour, gauge and length, and the pin and pin label at its far end in
    the columns of the far connector. A pin with no wire reads `not connected`; a pin where
    wires only end (B) names them (`B end: W1:2`), and their row is in the block of their A
    end."""
    starts: dict[tuple[str, str], list[WireView]] = {}
    ends_b: dict[tuple[str, str], list[str]] = {}
    for w in sorted(view.wires(), key=_wire_key):
        if w.from_connector is not None and w.from_pin is not None:
            starts.setdefault((w.from_connector, w.from_pin), []).append(w)
        if w.to_connector is not None and w.to_pin is not None:
            ends_b.setdefault((w.to_connector, w.to_pin), []).append(w.id)
    body: Body = []
    fixed = len(MATRIX_HEAD)
    for c, fars in matrix_blocks(view):
        names = [OPEN_END if f is None else f for f in fars]
        kind = SPLICE if c.is_splice else "connector"
        typ = " ".join(x for x in (c.type, c.subtype) if x) or TO_FILL
        heading = DOT.join((c.id, kind, f"type: {typ}", f"far ends: {', '.join(names)}"))
        body.append((Cell(heading, BAND),))
        sub: list[Cell | None] = [None] * fixed
        for name in names:
            sub += [Cell(f"{name}: pin", FAR), Cell(f"{name}: pin label", FAR)]
        body.append(tuple(sub))
        column = {f: fixed + 2 * i for i, f in enumerate(fars)}
        for p in sorted(c.pins, key=natural_key):
            label = c.signals.get(p, "")
            here = starts.get((c.id, p), [])
            if not here:
                arriving = ends_b.get((c.id, p))
                what = B_END + ", ".join(arriving) if arriving else NOT_CONNECTED
                body.append((Cell(p, CELL), Cell(label, CELL), Cell(what, CELL)))
                continue
            for w in here:
                row: list[Cell | None] = [
                    Cell(p, CELL),
                    Cell(label, CELL),
                    Cell(w.id, CELL),
                    *_colour_cells(w.colour),
                    _cell(_gauge(w)),
                    _cell(_length(w)),
                ]
                at = column[w.to_connector]
                row += [None] * (at - len(row))
                if w.to_connector is None:
                    row += [Cell(OPEN_END, CELL), Cell("", CELL)]
                else:
                    far_label = view.signal_of(w.to_connector, w.to_pin) or ""
                    row += [Cell(str(w.to_pin), CELL), Cell(far_label, CELL)]
                body.append(tuple(row))
    return body


# ---- BOM ----------------------------------------------------------------------------------------


def bom_table(view: HarnessView) -> tuple[list[str], list[tuple[Value, ...]]]:
    """The WireViz BOM: its headings and its rows, the Id and Qty as numbers, an empty part
    column (P/N, Manufacturer, MPN, Supplier, SPN) as `to fill in`; a Qty of 0 or less (a cable
    without a length) as `to fill in`."""
    entries = view.harness.bom()
    table = bom_list(entries)
    head = [str(h) for h in table[0]]
    rows: list[tuple[Value, ...]] = []
    for entry, texts in zip(entries, table[1:], strict=True):
        row: list[Value] = []
        for i, (h, text) in enumerate(zip(head, texts, strict=True)):
            if h == "Id":
                row.append(int(entry["id"]))
            elif h == "Qty":  # 0 m or less: a cable without a length (AUD-18)
                row.append(entry["qty"] if entry["qty"] > 0 else TO_FILL)
            elif i >= BOM_OPTIONAL_FROM:
                row.append(_or_fill(text))
            else:
                row.append(str(text))
        rows.append(tuple(row))
    return head, rows


def contact_parts(view: HarnessView) -> list[tuple[str, list[str]]]:
    """Each contact part of the sidecar (in natural order) with the pins that name it."""
    used: dict[str, list[str]] = {}
    for c in sorted(view.connectors(), key=lambda x: natural_key(x.id)):
        for p in c.pins:
            part = c.pin(p).contact_part
            if part:
                used.setdefault(part, []).append(f"{c.id}.{p}")
    return sorted(used.items(), key=lambda kv: natural_key(kv[0]))


def bom_extra(view: HarnessView, head: Sequence[str]) -> Body:
    """The lines under the WireViz BOM: one per contact part, counted, one for the open ends,
    and one for the connectors and one for the cables without a wire, each in the columns
    Description, Qty and Designators."""
    body: Body = []

    def line(description: str, where: list[str]) -> tuple[Cell | None, ...]:
        row: list[Cell | None] = [None] * len(head)
        values: tuple[tuple[str, Value], ...] = (
            ("Description", description),
            ("Qty", len(where)),
            ("Designators", ", ".join(where)),
        )
        for name, v in values:
            if name in head:
                row[head.index(name)] = Cell(v, CELL)
        return tuple(row)

    contacts = contact_parts(view)
    if contacts:
        body.append((Cell(CONTACTS_BAND, BAND),))
        body += [line(CONTACT + part, pins) for part, pins in contacts]
    ends = open_ends(view)
    if ends:
        body.append((Cell(OPEN_ENDS_BAND, BAND),))
        body.append(line(OPEN_ENDS, ends))
    unwired = not_wired(view)
    if unwired:
        body.append((Cell(NOT_WIRED_BAND, BAND),))
        for kind, text in NOT_WIRED_LINES.items():
            names = [name for k, name in unwired if k == kind]
            if names:
                body.append(line(text, names))
    return body


# ---- Budget -------------------------------------------------------------------------------------


def _number(d: Decimal | None) -> Value:
    """An exact decimal as a number cell; `to fill in` for None."""
    if d is None:
        return TO_FILL
    return int(d) if d == d.to_integral_value() else float(d)


def _wires(n: int) -> str:
    return f"{n} wire{'' if n == 1 else 's'}"


def _mass_row(m: MassLine) -> tuple[Value, ...]:
    pieces = m.length_mm is None and m.unit == "g"
    return (
        m.kind,
        m.item,
        _or_fill(m.part),
        m.count,
        "" if pieces else _number(m.length_mm),
        _number(m.per_unit) if pieces else "",
        "" if pieces else _number(m.per_unit),
        _number(m.mass_g),
        m.note,
    )


def budget_body(view: HarnessView) -> Body:
    """The length per gauge and per cable, then a mass line per connector, contact part, cable
    part and shield, and the total (`hds.budget`)."""
    budget = harness_budget(view)
    body: Body = []
    if budget.gauges:
        body.append((Cell(GAUGE_BAND, BAND),))
        for g in budget.gauges:
            note = f"{_wires(g.missing)} without a length in mm" if g.missing else ""
            body.append(_cells(("gauge", _or_fill(g.name), "", g.wires, _number(g.wires_mm),
                                "", "", "", note)))  # fmt: skip
        body.append((Cell(CABLE_BAND, BAND),))
        for c in budget.cables:
            body.append(_cells(("cable", c.name or "", "", c.wires, _number(c.cable_mm),
                                "", "", "", "")))  # fmt: skip
    body.append((Cell(MASS_BAND, BAND),))
    body += [_cells(_mass_row(m)) for m in budget.masses]
    missing = budget.missing
    lines = f"{missing} line{'' if missing == 1 else 's'} without a mass"
    body.append(_cells((TOTAL, "", "", "", "", "", "", _number(budget.total_g),
                        f"incomplete: {lines}" if missing else COMPLETE)))  # fmt: skip
    return body


# ---- Pinout, Labels, Test -----------------------------------------------------------------------
def has_emc_class(view: HarnessView) -> bool:
    """True when a wire has an EMC class in the sidecar: the Production sheet then has the
    column EMC class."""
    return any(w.meta.emc_class for w in view.wires())


def has_rows(view: HarnessView) -> bool:
    """True when a connector (not a splice) has rows in the sidecar: the Pinout sheet then has
    the column Pin row."""
    return any(c.meta.rows is not None for c in view.connectors() if not c.is_splice)


def crimp_tool(
    parts: dict[str, Part], termination: str | None, contact: str | None, types: Types = SHIPPED
) -> Value:
    """The crimp tool of the contact part of a pin (`parts.json`); empty for a pin whose
    termination is not crimped (`solder`, or one of the project with `crimped: false` in
    `config/types.json`)."""
    if types.crimped(termination) is False:
        return ""
    tool = parts.get(contact or "", {}).get("crimp_tool")
    return _or_fill(tool if isinstance(tool, str) else None)


def pinout_body(view: HarnessView) -> Body:
    at = wire_ends(view)
    rows = has_rows(view)
    parts = _parts(view)
    body: Body = []
    for c in _not_splices(view):
        body.append((Cell(connector_heading(view, c, full=True), BAND),))
        for p in c.pins:
            m = c.pin(p)
            here = sorted({w.id: w for w, _ in at.get((c.id, p), [])}.values(), key=_wire_key)
            ask = _or_fill if here else _or_blank  # a pin without a wire asks for nothing
            values: tuple[Value, ...] = (
                p,
                ask(c.signals.get(p)),
                ask(m.direction),
                ask(m.level),
                ask(m.current_a),
                ask(m.role),
                ask(m.termination),
                ask(m.contact_part),
                (
                    crimp_tool(parts, m.termination, m.contact_part, view.config.types)
                    if here
                    else ask(None)
                ),
                ask(m.function),
                ", ".join(w.id for w in here) or NOT_CONNECTED,
            )
            if rows:
                row = c.meta.rows.row_of(p) if c.meta.rows is not None else None
                values += ("" if row is None else row,)
            body.append(_cells(values))
    return body


def labels_body(view: HarnessView) -> Body:
    """A row for the harness and a row for its kind, a row per connector (not a splice), then a
    row per end of each wire; with the column EMC class when a wire has one."""
    emc = has_emc_class(view)
    blank: tuple[Value, ...] = ("",) if emc else ()
    body: Body = [_cells((view.name, "harness", "", "", _or_fill(view.meta.harness.label), *blank))]
    body.append(_cells((view.name, HARNESS_KIND, "", "", harness_kind(view), *blank)))
    for c in _not_splices(view):
        label = _or_fill(connector_label(view, c))
        body.append(_cells((c.id, "connector", "", "", label, *blank)))
    for w in sorted(view.wires(), key=_wire_key):
        label = _wire_label(w)
        cls: tuple[Value, ...] = (_or_fill(w.meta.emc_class),) if emc else ()
        for end, cid, pin in (("A", w.from_connector, w.from_pin), ("B", w.to_connector, w.to_pin)):
            body.append(_cells((w.id, "wire", end, _end_text(cid, pin), label, *cls)))
    return body


Node = tuple[str, str | None]  # (connector, pin); (splice, None): all pins of a splice


def _pin_key(node: Node) -> tuple[object, ...]:
    return (natural_key(node[0]), natural_key(node[1] or ""))


@dataclass(frozen=True)
class Net:
    """The wires joined at connector pins and splices (a splice or a solder joint is one node):
    the pins of the connectors that are not splices (natural order), the splices, the wires (wire
    order) and whether an end is open."""

    pins: tuple[Node, ...]
    splices: tuple[str, ...]
    wires: tuple[WireView, ...]
    open_end: bool


def nets(view: HarnessView) -> list[Net]:
    """The nets of the harness, by their first pin (a net without a connector pin last)."""
    splices = {c.id for c in view.connectors() if c.is_splice}
    wires = sorted(view.wires(), key=_wire_key)

    def node(cid: str | None, pin: str | None) -> Node | None:
        if cid is None:
            return None
        return (cid, None) if cid in splices else (cid, pin)

    parent: dict[object, object] = {}

    def find(x: object) -> object:
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for w in wires:
        for end in (node(w.from_connector, w.from_pin), node(w.to_connector, w.to_pin)):
            if end is not None:
                parent[find(end)] = find(w.id)
        find(w.id)
    groups: dict[object, list[WireView]] = {}
    for w in wires:
        groups.setdefault(find(w.id), []).append(w)
    out = []
    for ws in groups.values():
        ends = [node(c, p) for w in ws for c, p in _ends_of(w)]
        known = {e for e in ends if e is not None}
        out.append(
            Net(
                tuple(sorted((e for e in known if e[1] is not None or e[0] not in splices),
                             key=_pin_key)),
                tuple(sorted((e[0] for e in known if e[0] in splices and e[1] is None),
                             key=natural_key)),
                tuple(ws),
                None in ends,
            )
        )  # fmt: skip
    return sorted(out, key=lambda n: (not n.pins, _pin_key(n.pins[0]) if n.pins else ()))


def _ends_of(w: WireView) -> tuple[tuple[str | None, str | None], tuple[str | None, str | None]]:
    return (w.from_connector, w.from_pin), (w.to_connector, w.to_pin)


def path(net: Net, to: Node, splices: set[str]) -> list[WireView]:
    """The wires from the first pin of `net` to `to`: a walk in breadth over the wires in wire
    order, the first way found."""
    start = net.pins[0]

    def node(cid: str | None, pin: str | None) -> Node | None:
        if cid is None:
            return None
        return (cid, None) if cid in splices else (cid, pin)

    came: dict[Node, tuple[Node, WireView] | None] = {start: None}
    todo = [start]
    while todo and to not in came:
        here = todo.pop(0)
        for w in net.wires:
            a, b = node(w.from_connector, w.from_pin), node(w.to_connector, w.to_pin)
            for x, y in ((a, b), (b, a)):
                if x == here and y is not None and y not in came:
                    came[y] = (here, w)
                    todo.append(y)
    out: list[WireView] = []
    at: Node = to
    while (step := came.get(at)) is not None:
        at, w = step
        out.append(w)
    return out[::-1]


def continuity_body(view: HarnessView) -> Body:
    """The tests of each net between the pins of its connectors (not on a splice, which is in
    the insulation): from its first pin to each other pin, through the wires on the way; a net
    with one pin or none has a row that says why it has no test. Then, with two nets or more,
    an isolation test of each net that has a pin against every other net."""
    splices = {c.id for c in view.connectors() if c.is_splice}
    found = nets(view)
    rows: list[tuple[Value, ...]] = []

    def signal(*pins: Node) -> str:
        return next((s for c, p in pins if (s := view.signal_of(c, p))), "")

    def at(n: Node) -> str:
        return f"{n[0]}.{n[1]}"

    for k, net in enumerate(found, 1):
        name = f"N{k}"
        if len(net.pins) >= 2:
            first = net.pins[0]
            for other in net.pins[1:]:
                wires = ", ".join(w.id for w in path(net, other, splices))
                rows.append((name, wires, at(first), at(other), signal(first, other), CONTINUITY))
            for w in net.wires:  # an open end of the net: named, not tested
                end_a, end_b = _ends_of(w)
                for (cid, pin), (far_cid, _) in ((end_a, end_b), (end_b, end_a)):
                    if far_cid is None and cid is not None:
                        here = _end_text(cid, pin)
                        rows.append((name, w.id, here, OPEN_END, signal((cid, pin)), NO_TEST))
            continue
        wires = ", ".join(w.id for w in net.wires)
        far = OPEN_END if net.open_end else ", ".join(f"{s} ({SPLICE})" for s in net.splices)
        if net.pins:
            why = NO_TEST if net.open_end else NO_TEST_ONE
            rows.append((name, wires, at(net.pins[0]), far, signal(net.pins[0]), why))
        else:
            w = net.wires[0]
            from_text = _end_text(w.from_connector, w.from_pin)
            to_text = _end_text(w.to_connector, w.to_pin)
            rows.append((name, wires, from_text, to_text, "", NO_TEST_NO_PIN))
    with_pins = [(k, net) for k, net in enumerate(found, 1) if net.pins]
    if len(found) >= 2:
        for k, net in with_pins:
            first = net.pins[0]
            rows.append((f"N{k}", "", at(first), OTHER_NETS, signal(*net.pins), ISOLATION))
    return [(*_cells((n, *row)), Cell("", CELL), Cell("", CELL)) for n, row in enumerate(rows, 1)]


# ---- Requirements -------------------------------------------------------------------------------


def known_requirements(view: HarnessView) -> KnownRequirements | None:
    """The known requirement IDs of the config folder (`config/requirements.csv`); None when there
    is none or it cannot be read (the rule req-unknown then says why on *Review*)."""
    try:
        return load_requirements(view.config.directory)
    except RequirementsError:
        return None


def requirements_body(view: HarnessView) -> Body:
    """One row per requirement ID of each item that names one (sidecar `reqs`), in the order of
    the sidecar: the harness file, the ID, its title in the known list (`not in
    config/requirements.csv` when the list does not have it; empty without a list) and the item
    (`harness`, `connector J1`, `wire W1:1`)."""
    known = known_requirements(view)
    harness = view.path.name if view.path is not None else view.name
    rows: Body = []
    for kind, target, reqs in items_with_reqs(view.meta):
        item = kind if kind == "harness" else f"{kind} {target}"
        for rid in reqs:
            title = "" if known is None else known.title(rid) if rid in known else NOT_IN_LIST
            rows.append(tuple(Cell(v, CELL) for v in (harness, rid, title, item)))
    return rows


# ---- Workmanship ------------------------------------------------------------------------------


def workmanship_body(view: HarnessView) -> Body:
    """The sheet *Workmanship* (empty without a reviewed `config/workmanship.json` that gives
    references: then the sheet is not there). A band, then one row per process of the harness
    (`hds.workmanship.processes`): its item, the process and its reference (`to fill in` when
    the file gives none; always for `connector termination`). Then a block per splice and joint
    (natural order): its band (name, kind, termination, count of wires and the limit of the
    team, `wires_text`) and its row (the reference of `splice` or `joint` and the location,
    always `to fill in`: WireViz holds none). Then the review list once (it is the same for
    each): a band that names the splices and joints, and a row per item of `splice_checks`
    with them all as its item and Done empty."""
    wk = workmanship(view.config)
    if wk is None:
        return []
    refs = wk.references
    rows: Body = [(Cell(PROCESSES_BAND, BAND),)]
    for process, item in processes(view, refs):
        ref = TO_FILL if process == CONNECTOR_TERMINATION else _or_fill(reference(refs, process))
        where = TO_FILL if process == PIGTAIL_SPLICE else ""  # WireViz holds no splice place
        rows.append(_cells((item, process, ref, where, "")))
    wires = view.wires()
    found = nodes(view)
    for c in found:
        kind = node_kind(c)
        head = DOT.join((
            c.id, kind, f"termination: {node_termination(c) or TO_FILL}",
            wires_text(len(wires_at(wires, c.id)), wk.max_wires),
        ))  # fmt: skip
        rows.append((Cell(head, BAND),))
        rows.append(_cells((c.id, kind, _or_fill(refs.get(kind)), TO_FILL, "")))
    if found and wk.splice_checks:
        named = ", ".join(c.id for c in found)
        rows.append((Cell(CHECKS_BAND.format(names=named), BAND),))
        rows += [_cells((named, check, "", "", "")) for check in wk.splice_checks]
    return rows


# ---- Review, Start here, Provenance -------------------------------------------------------------


def open_values(sheets: Sequence[tuple[Sheet, Sequence[str]]]) -> list[tuple[str, str, str]]:
    """Each cell that reads `to fill in` below the column headings, as (sheet, cell, heading)."""
    out = []
    for sh, head in sheets:
        first = (sh.repeat_rows or (0, 0))[1] + 1
        for r in range(first, len(sh.rows)):
            for c, cell in enumerate(sh.rows[r]):
                if cell is not None and cell.value == TO_FILL:
                    out.append((sh.name, f"{column(c)}{r + 1}", head[c]))
    return out


def sources(view: HarnessView) -> list[tuple[str, str]]:
    """The ICD of each connector (not a splice), then the link of each part the harness names
    (connector, wire and contact parts)."""
    out = []
    for c in _not_splices(view):
        m = c.meta
        icd = f"ICD: {m.icd_doc or TO_FILL} version {m.icd_version or TO_FILL}"
        out.append((c.id, f"{icd}, link: {m.icd_link or TO_FILL}"))
    named = {c.meta.part_id for c in view.connectors()}
    named |= {w.meta.part_id for w in view.wires()}
    named |= {part for part, _ in contact_parts(view)}
    parts = _parts(view)
    for pid in sorted((p for p in named if p), key=natural_key):
        if pid not in parts:
            out.append((pid, "part: not in a reviewed config/parts.json"))
            continue
        link = parts[pid].get("link")
        out.append((pid, f"part link: {link if isinstance(link, str) and link else TO_FILL}"))
    return out


def review_body(
    view: HarnessView, report: DrcReport, values: Sequence[tuple[str, str, str]]
) -> Body:
    rows: list[tuple[Value, ...]] = []
    for f in report.findings:
        rows.append((f.severity, f.target, f.rule_id, f.requirement, f.message))
    for f in report.waived:
        text = f"{f.message} Waived because: {f.waiver_reason}"
        rows.append(("waived", f.target, f.rule_id, f.requirement, text))
    for w in report.ignored_waivers:
        text = f"{w.why} (reason given: {w.waiver.reason})"
        rows.append(("waiver without effect", w.waiver.target, w.waiver.rule_id, "", text))
    for n in report.not_checked:
        rows.append(("not checked", "", n.rule_id, n.requirement, n.reason))
    for sheet, cell, heading in values:
        rows.append(("value to fill in", f"{sheet} {cell}", "", "", heading))
    for item, text in sources(view):
        rows.append(("source", item, "", "", text))
    return [tuple(Cell(v, CELL) for v in row) for row in rows]


def not_checked_groups(report: DrcReport) -> list[tuple[str, int]]:
    """The rules not checked, counted by what would let them be checked: the config file that
    the reason names (natural order), then data of the sidecar, then the other reasons."""
    found: dict[str, int] = {}
    for n in report.not_checked:
        m = NOT_CHECKED_BY.search(n.reason)
        key = m.group(0) if m else SIDECAR_DATA if "sidecar" in n.reason else OTHER_REASONS
        found[key] = found.get(key, 0) + 1
    files = sorted((k for k in found if k not in (SIDECAR_DATA, OTHER_REASONS)), key=natural_key)
    return [(k, found[k]) for k in (*files, SIDECAR_DATA, OTHER_REASONS) if k in found]


def start_body(
    view: HarnessView,
    report: DrcReport,
    values: Sequence[tuple[str, str, str]],
    sheets: Sequence[str] = OPEN_VALUE_SHEETS,
    manufacture: frozenset[str] = MANUFACTURE,
) -> Body:
    """The open items; `sheets`: the sheets whose `to fill in` cells are counted, in order;
    `manufacture`: the headings of the values that manufacture needs, counted first."""
    ends = open_ends(view)

    def count(of: Sequence[tuple[str, str, str]]) -> tuple[int, str]:
        per_sheet = [(s, sum(1 for v in of if v[0] == s)) for s in sheets]
        return len(of), ", ".join(f"{s} {n}" for s, n in per_sheet if n)

    making = [v for v in values if v[2] in manufacture]
    other = [v for v in values if v[2] not in manufacture]
    counts = (
        len(report.errors),
        len(report.warnings),
        len(report.waived),
        len(report.ignored_waivers),
        len(report.not_checked),
    )
    unwired = not_wired(view)
    rows: list[tuple[Value, ...]] = [(ENDS_NOT_DECIDED, len(ends), ", ".join(ends))]
    split = [f.target for f in report.findings if f.rule_id == "plan-ends"]
    if split:  # the harness sheet cannot be trusted: said before the values to fill in
        rows.append((PLAN_ENDS_ROW, len(split), PLAN_ENDS_WHERE.format(places=", ".join(split))))
    rows.append((NOT_WIRED, len(unwired), ", ".join(f"{name} ({kind})" for kind, name in unwired)))
    gaps = family_gaps(view)
    if gaps:  # said where the person fills in values (R104 TPL-28)
        rows.append((FAMILY_GAPS_ROW, len(gaps), FAMILY_GAPS_WHERE.format(gaps=gaps_line(gaps))))
    rows += [
        (VALUES_FOR_MAKING, *count(making)),
        (OTHER_VALUES, *count(other)),
    ]
    rows += [(t, n, SEE_REVIEW if n else "") for t, n in zip(RULE_COUNTS, counts, strict=True)]
    if report.not_checked:  # grouped by what would let the rules be checked
        groups = "; ".join(f"{k}: {n}" for k, n in not_checked_groups(report))
        rows[-1] = (RULE_COUNTS[-1], counts[-1], f"{groups}; {SEE_REVIEW}")
    # the texts wrap (Where lists every sheet and file with open values, VIS4-13)
    return [tuple(Cell(v, WRAP_CELL if isinstance(v, str) else CELL) for v in row) for row in rows]


def provenance_body(view: HarnessView) -> Body:
    """The versions, then one row per input file: its role, its name and its SHA-256."""
    st = stamp(view)
    rows: list[tuple[Value, ...]] = [
        ("Made by", f"{TOOL_NAME} {st['tool_version']}", ""),
        ("WireViz", f"WireViz {st['wireviz_version']}", ""),
    ]
    for i in st["inputs"]:
        flag = PLACEHOLDER if i.get("placeholder") else ""
        rows.append((ROLES[i["role"]], f"{i['file']}{flag}", i["sha256"]))
    chosen = config_set(view)
    if chosen is not None:
        rows.append((CONFIG_SET, chosen, ""))
    return [tuple(Cell(v, CELL) for v in row) for row in rows]


# ---- the workbook -------------------------------------------------------------------------------


def with_lead(
    items: tuple[Any, ...], view: HarnessView, head: tuple[str, ...] | None = None
) -> tuple[Any, ...]:
    """The headings (or, with the headings `head`, the widths) of Production or Cut list with
    the column Pigtail lead after Colour name when the harness has spliced leads (HF6-01)."""
    if not has_leads(view):
        return items
    at = (head if head is not None else items).index(LEAD_AFTER) + 1
    return (*items[:at], LEAD_WIDTH if head is not None else LEAD, *items[at:])


def searched(head: Sequence[str], names: Sequence[str]) -> tuple[int, ...]:
    """The columns of `head` with a search box: those named `names`."""
    return tuple(head.index(n) for n in names)


def plan_workbook(view: HarnessView, overview: str | None = None) -> Workbook:
    """The sheets of the plan. `overview`: the file of the connection overview PDF that the
    export writes next to the plan (R102), named on the harness sheet; None for none."""
    from hds.ods.layout53 import MANUFACTURE_53, front_sheets  # it uses this module

    view = snapshot(view)  # each list of the harness once, not once per row
    front = front_sheets(view, overview)
    head, bom_rows = bom_table(view)
    bom_widths = [BOM_WIDTHS.get(h, BOM_WIDTH) for h in head]
    bom_search = [head.index(h) for h in BOM_SEARCH if h in head]
    pin_row = (PIN_ROW,) if has_rows(view) else ()
    pin_row_width = (PIN_ROW_WIDTH,) if pin_row else ()
    pinout_head = (*PINOUT_HEAD, *pin_row)
    emc = (EMC_CLASS,) if has_emc_class(view) else ()
    emc_width = (EMC_CLASS_WIDTH,) if emc else ()
    production_head = with_lead((*PRODUCTION_HEAD, *emc), view)
    production_widths = with_lead((*PRODUCTION_WIDTHS, *emc_width), view, PRODUCTION_HEAD)
    cut_head = with_lead(CUT_HEAD, view)
    cut_widths = with_lead(CUT_WIDTHS, view, CUT_HEAD)
    labels_head = (*LABELS_HEAD, *emc)
    matrix, matrix_widths = matrix_head(view)
    middle: tuple[tuple[Sheet, Sequence[str]], ...] = (
        (_sheet(
            view, PRODUCTION, production_head, production_widths,
            searched(production_head, PRODUCTION_SEARCHED), production_body(view), LENGTH_NOTE,
            breaks=True,
        ), production_head),
        (_sheet(
            view, PIN_MATRIX, matrix, matrix_widths, MATRIX_SEARCH, pin_matrix_body(view),
            LENGTH_NOTE, breaks=True,
        ), matrix),
        (_sheet(
            view, CUT_LIST, cut_head, cut_widths, searched(cut_head, CUT_SEARCHED),
            cut_list_body(view), CUT_NOTE,
        ), cut_head),
        (_sheet(
            view, BOM, head, bom_widths, bom_search,
            [_cells(row) for row in bom_rows] + bom_extra(view, head),
        ), head),
        (_sheet(
            view, BUDGET, BUDGET_HEAD, BUDGET_WIDTHS, BUDGET_SEARCH, budget_body(view),
            BUDGET_NOTE,
        ), BUDGET_HEAD),
        (_sheet(
            view, PINOUT, pinout_head, (*PINOUT_WIDTHS, *pin_row_width), PINOUT_SEARCH,
            pinout_body(view), breaks=True,
        ), pinout_head),
        (_sheet(
            view, LABELS, labels_head, (*LABELS_WIDTHS, *emc_width), LABELS_SEARCH,
            labels_body(view),
        ), labels_head),
        (_sheet(view, TEST, TEST_HEAD, TEST_WIDTHS, TEST_SEARCH, continuity_body(view)),
         TEST_HEAD),
    )  # fmt: skip
    work = workmanship_body(view)
    if work:  # only with references: the plan of a harness without them keeps its sheets
        sheet = _sheet(
            view, WORKMANSHIP, WORKMANSHIP_HEAD, WORKMANSHIP_WIDTHS, WORKMANSHIP_SEARCH, work,
            WORKMANSHIP_NOTE, breaks=True,
        )  # fmt: skip
        middle = (*middle, (sheet, WORKMANSHIP_HEAD))
    reqs = requirements_body(view)
    if reqs:  # only then: the plan of a harness without requirement IDs keeps its sheets
        sheet = _sheet(
            view, REQUIREMENTS, REQUIREMENTS_HEAD, REQUIREMENTS_WIDTHS, REQUIREMENTS_SEARCH, reqs
        )
        middle = (*middle, (sheet, REQUIREMENTS_HEAD))
    report = run_drc(view)
    values = [v for _, opened in front for v in opened]
    own = (*OPEN_VALUE_SHEETS, *((WORKMANSHIP,) if work else ()))
    values += open_values([m for m in middle if m[0].name in own])
    counted = (*(sh.name for sh, _ in front), *own)
    sheets = (
        *(sh for sh, _ in front),
        _sheet(
            view, START, START_HEAD, START_WIDTHS, (),
            start_body(view, report, values, counted, MANUFACTURE | MANUFACTURE_53), fit=True,
        ),
        *(sh for sh, _ in middle),
        _sheet(
            view, REVIEW, REVIEW_HEAD, REVIEW_WIDTHS, REVIEW_SEARCH,
            review_body(view, report, values),
        ),
        _sheet(
            view, PROVENANCE, PROVENANCE_HEAD, PROVENANCE_WIDTHS, PROVENANCE_SEARCH,
            provenance_body(view),
        ),
    )  # fmt: skip
    return Workbook(f"{view.name} harness plan", sheets)


def plan_bytes(view: HarnessView, overview: str | None = None) -> bytes:
    """The `.ods` bytes of the plan: the same view always gives the same bytes (`overview`: see
    `plan_workbook`)."""
    return write_ods(plan_workbook(view, overview))


def write_plan(view: HarnessView, out_path: Path, overview: str | None = None) -> Path:
    """Write the harness plan of `view` to `out_path` (an `.ods`) and return the path
    (`overview`: the file of the connection overview PDF, see `plan_workbook`)."""
    out = Path(out_path)
    data = plan_bytes(view, overview)
    out.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_bytes(out, data, backup=False)
    return out
