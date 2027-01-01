# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The words, sheets, columns and styles of the harness plan, and the helpers that every sheet
uses: the cells, the leads of a pigtail, the open ends, the row heights and the page breaks.

The base of `hds.ods.plan` (roadmap R120): it imports no other module of the package."""

from __future__ import annotations

import math
import re
from collections.abc import Sequence
from decimal import Decimal
from fractions import Fraction
from functools import lru_cache
from typing import Any

from hds.adapter import ConnectorView, HarnessView, WireView
from hds.budget import NOT_COUNTED
from hds.colours import COLOUR_HEX
from hds.ods.fit import CELL_PAD_MM, PADDING_MM
from hds.ods.fit import height_mm as fit_height
from hds.ods.fit import lines as fit_lines
from hds.ods.fit import text_mm as fit_text
from hds.ods.fit import word_mm as fit_word
from hds.ods.odf import (
    Cell,
    Condition,
    Page,
    Sheet,
    Style,
    column,
)
from hds.pigtail import colour_text, pin_number
from hds.pin_matrix import colour_name
from hds.pin_rows import natural_key
from hds.reqs import LABEL as REQS_LABEL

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
# the harness changed since its latest change version was exported, and the change register has
# no new row (HF7-01; only from an export, `hds.provenance.register_not_moved`)
REGISTER_ROW = "Change register without a new row"
# rows of the change register whose revision or sheets name nothing of this plan (HF7-05)
REGISTER_CHECK_ROW = "Change register rows to check"
REGISTER_NO_REVISION = "{version}: revision {revision} is not a revision of the harness ({known})"
REGISTER_NO_SHEET = "{version}: {sheet} is not a sheet of this plan"
REGISTER_FIX = "correct them in Design > Change register…"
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
# The Kind of a row of *Review* that lists the `to fill in` cells of one column heading of one
# sheet (its Item: the sheet and the cells, `Labels E6:E189`; its Text: the heading and the
# count). Up to 6.41 *Review* had a row per cell, of the Kind OLD_VALUE_KIND: half of the plan of
# a 184-wire harness (LAG-08). A plan of then still opens; `hds.ods.carry` passes over its rows.
VALUES_KIND = "values to fill in"
OLD_VALUE_KIND = "value to fill in"
# The Kind of a row of *Review* that gives a note on how a rule judged (VAL1-04: the drop over
# the return wire is not added), which is no value that is missing.
NOTE_KIND = "note on the method"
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
# On paper a cell cannot be widened: every text cell of the body wraps, with the height of its
# row stored (`fitted_heights`), and starts at the top of its row; the note and the band rows
# span the table and wrap too (CHK-C01, C02, C03). The bordered cells keep `CELL_PAD_MM` from
# their borders, so that a number does not run into the next text (CHK-C04).
_PAD = CELL_PAD_MM
TITLE = Style(bold=True, size_pt=14)
NOTE = Style(italic=True, wrap=True, valign="top")
HEAD = Style(bold=True, background=_BLUE, border=True, wrap=True, padding_mm=_PAD)
BAND = Style(bold=True, background=_GREY, wrap=True)
CELL = Style(border=True, wrap=True, valign="top", padding_mm=_PAD)
WRAP_CELL = CELL
FILL = Style(background=_AMBER, border=True, valign="top", padding_mm=_PAD)
BOX = Style(background=_YELLOW, border=True, valign="top", padding_mm=_PAD)
FOUND = Style(background=_GREEN)
# the far connectors of a Pin matrix block
FAR = Style(bold=True, background=_BLUE, border=True, wrap=True, padding_mm=_PAD)
# the last cell of a short row (`not connected`): it runs on over the empty cells after it
RUN_ON = Style(border=True, wrap=True, valign="top", padding_mm=_PAD)
WIDEN_MAX_MM = 60.0  # a column grows to its longest word up to this width (CHK-C01)
WIDEN_WHOLE_MM = 6.0  # and to its longest whole text when that is at most this much wider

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


@lru_cache(maxsize=8192, typed=True)
def _cell(v: Value) -> Cell:
    """The cell of a value (kept: a cell is immutable, and a plan makes the same few hundred
    thousands of times, R231)."""
    return Cell(v, FILL if v == TO_FILL else CELL)


def forget_kept_cells() -> None:
    """Empty the cache of the cells of values (`_cell`; `hds.ods.forget_kept_texts`)."""
    _cell.cache_clear()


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
    return Style(
        background=first,
        colour="#ffffff" if dark else "",
        border=True,
        wrap=True,
        valign="top",
        padding_mm=CELL_PAD_MM,
    )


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


def print_scale(widths: Sequence[float], room: float = PAGE_WIDTH_MM) -> int:
    """The largest whole percent, from 10 to 100, at which the columns print one page wide;
    `room`: the printable width of the page in mm (A4 landscape unless given)."""
    total = sum(widths)
    if total <= 0:
        return 100
    return min(100, max(10, math.floor(room * 100 / total)))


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
                # the inner space `PAD_MM` stands for the padding too: the estimate of the
                # page breaks stays the one that the checks of the plan make
                room = max(sum(width[c : c + cell.span]) - PAD_MM, Fraction(1))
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
                width -= 2 * cell.style.padding_mm  # the padding takes room from the text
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
    height: int = PAGE_HEIGHT_MM,
) -> tuple[int, ...]:
    """The rows before which a page starts: the first row of a block (`blocks`: first and last
    row) that does not fit on what is left of the page, unless the page holds nothing yet. A page
    holds `height` mm (`PAGE_HEIGHT_MM`, A4 landscape, unless given) at `scale` percent, less the
    heading rows printed at its top; a block longer than a page is split where it falls."""
    room = Fraction(height * 100, scale) - sum(heights[heading[0] : heading[1] + 1])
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
    fit: bool = True,
    layout: bool = True,
) -> Sheet:
    """A sheet with the heading rows (the title, the note when given, the search boxes, the
    column headings), the body and the print set-up; with `breaks`, a page break before a block
    that does not fit on what is left of a page; with `fit`, the height of each row below the
    title whose wrapped cells take more than one line (`fitted_heights`): the note and each band
    row span the columns of the table and wrap, so they end on the page (CHK-C02). Without
    `layout`, the cells only: the fixed column widths, no page break and no row height, for a
    caller that reads the values and writes nothing (`plan_values`, PERF-03)."""
    title = f"{view.name}{DOT}{name}"
    span = max(len(head), 1)
    body = [_spread(row, span) for row in body]
    if layout:
        widths = fit_columns([tuple(Cell(h, HEAD) for h in head), *body], widths)
    top: list[tuple[Cell | None, ...]] = [(Cell(title, TITLE),)]
    if note:
        top.append((Cell(note, NOTE, span=span),))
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
    if breaks and layout:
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
        heights=fitted_heights(rows, widths, 1) if fit and layout else (),
    )


def fit_columns(rows: Sequence[Sequence[Cell | None]], widths: Sequence[float]) -> list[float]:
    """The column widths in mm, each at least its fixed width: a column grows to the longest
    word of its wrapped cells (a label such as W201-W2-1 or a part number does not break on
    paper, where a cut word is misread), up to `WIDEN_MAX_MM`, and to its longest whole text
    when that is at most `WIDEN_WHOLE_MM` wider than the fixed width (`0.75 mm²` on one line).
    Longer texts wrap (CHK-C01). A cell over several columns is left out."""
    word = [0.0] * len(widths)
    whole = [0.0] * len(widths)
    for row in rows:
        for c, cell in enumerate(row):
            if c >= len(widths) or cell is None or cell.span != 1 or not cell.style.wrap:
                continue
            text = cell.value if isinstance(cell.value, str) else ""
            if not text:
                continue
            pad = 2 * cell.style.padding_mm
            bold, size = cell.style.bold, cell.style.size_pt or 10
            word[c] = max(word[c], fit_word(text, bold, size) + pad)
            longest = max(fit_text(t, bold, size) for t in text.split("\n"))
            whole[c] = max(whole[c], longest + PADDING_MM + pad)
    out = []
    for w, a, b in zip(widths, word, whole, strict=True):
        need = max(a, b) if b <= w + WIDEN_WHOLE_MM else a
        out.append(max(float(w), min(math.ceil(need * 2) / 2, WIDEN_MAX_MM)))
    return out


def _spread(row: tuple[Cell | None, ...], span: int) -> tuple[Cell | None, ...]:
    """A band row (one cell in the band style) as one cell over the `span` columns of the
    table, so that its text wraps at the edge of the table, not of the page (CHK-C02); the last
    cell of a short row (`RUN_ON`, `not connected`) over the columns after it, so that its text
    is not cut by their grid lines."""
    if len(row) == 1 and span > 1 and _band(row[0]) is not None and row[0] is not None:
        cell = row[0]
        return (Cell(cell.value, cell.style, cell.formula, span),)
    last = row[-1] if row else None
    if last is not None and last.style == RUN_ON and len(row) < span:
        return (*row[:-1], Cell(last.value, last.style, last.formula, span - len(row) + 1))
    return row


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


# ---- Pinout, Labels, Test -----------------------------------------------------------------------
def has_emc_class(view: HarnessView) -> bool:
    """True when a wire has an EMC class in the sidecar: the Production sheet then has the
    column EMC class."""
    return any(w.meta.emc_class for w in view.wires())
