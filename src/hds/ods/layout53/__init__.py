# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The sheets of the plan in the layout of HDS 5.3.0 (the layout of the users' template), at the
front of the harness plan: *Cover*, *Change_Register*, the harness sheet (named after the
harness), *Notes* and one `CON_<device>-<connector>` sheet per box connector. The work sheets of
`hds.ods.plan` (*Start here* to *Provenance*) follow them.

    sheets = front_sheets(view)   # [(Sheet, [(sheet, cell, what), ...]), ...]

The data comes from the view only (`hds.adapter`): the WireViz harness (its `metadata`, the
connectors, pins, pin labels and cables), the sidecar and the config. This package reads no file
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
value column is as wide as its longest value, `cover_widths`); the harness sheet prints on A3
landscape (`HARNESS_PAPER`, visual audit 10 VIS10-20: on A4 it printed at about 5 pt), one page
wide at a fixed scale; on the harness sheet each column is
as wide as the longest word of its headings and of its wrapped texts, a colour of the near blocks
is on one line, and a text with a value to its right wraps (`fit_columns`, `wrap_cells`); column
A of a `CON_...` sheet is as wide as its longest label. The sheets write the height of each row
that wraps (`hds.ods.plan.fitted_heights`).

The independent check of these sheets is `hds.ods.verify53`; it imports nothing from here.

The package (roadmap R120, the way of R82 and R108) is a chain of modules, each built only on the
ones before it: `base` (the words, columns, styles and the legend, the moved formulas, the print
scales, the revisions), `connector_sheets` (the box connectors, the two ends, the `CON_` sheets),
`sheet_frame` (the frame of the harness sheet: title, widths, lead and part tables, sums,
reference), `harness_sheet` (its pin rows and blocks) and `cover_notes` (*Cover*,
*Change_Register*, *Notes* and `front_sheets`). The package only re-exports their public names:
import from `hds.ods.layout53`."""

from __future__ import annotations

from hds.ods.layout53.base import (
    BIG,
    BIG_FILL,
    BOLD,
    BOX,
    CENTRE,
    COL_A,
    COL_B,
    COL_C,
    COL_D,
    COL_E,
    COL_F,
    COL_H,
    COL_I,
    COL_J,
    COL_K,
    COL_L,
    COL_M,
    COL_N,
    COL_O,
    COL_P,
    COL_Q,
    COL_R,
    COL_S,
    COL_T,
    COL_U,
    COL_V,
    COL_W,
    COL_X,
    COL_Y,
    COLOUR_LEGEND,
    COLOUR_MM,
    CON_EXTRA_WIDTH,
    CON_FIRST_PIN_ROW,
    CON_PREFIX,
    CON_WIDTHS,
    CONDUCTORS,
    COVER,
    COVER_LABEL_MAX,
    COVER_LEFT_MIN,
    COVER_WIDTHS,
    CURRENT_HEAD,
    DEVICE_HEAD,
    DEVICE_VIEW,
    DIRECTION_WORDS,
    FILL,
    FIXED,
    GREY,
    GROUP_WIDTH,
    HARNESS_HEAD,
    HARNESS_HEADING,
    HARNESS_HEIGHT_MM,
    HARNESS_PAPER,
    HARNESS_PREFIX,
    HARNESS_WIDTH_MM,
    HEAD,
    HEAD_WRAP,
    LAST_UPDATE,
    LEAD_AFTER,
    LEAD_FAR,
    LEAD_HEAD,
    LEAD_LEGEND,
    LEAD_LENGTH_HEAD,
    LEAD_LENGTH_WHAT,
    LEAD_MM,
    LEAD_NEAR,
    LEADS_HEAD,
    LEADS_NOT_SPLICED,
    LEFT,
    LEGEND,
    LEGEND_HEAD,
    LENGTH_HEAD,
    LENGTH_NOTE,
    MANUFACTURE_53,
    NO_BACKSHELLS,
    NO_REVISION,
    NO_SGND,
    NOT_CONNECTED_TEXT,
    NOTE,
    NOTES,
    NOTES_B_MIN,
    NOTES_BESIDE_A,
    NOTES_BESIDE_GAP,
    NOTES_BESIDE_SPAN,
    NOTES_C_MIN,
    NOTES_E_MIN,
    NOTES_LEAST_SCALE,
    NOTES_TABLE_SPAN,
    NOTES_WIDTHS,
    NOTICE,
    OVERVIEW_LINE,
    OVERVIEW_ROW,
    OVERWRITE_TEXT,
    PIGTAIL_HEADING,
    PIGTAIL_SOURCE_WHAT,
    PIGTAIL_USED_HEAD,
    PIGTAIL_WHAT,
    PIN_HEAD,
    PIN_ROW_HEAD,
    PLAN_LINE,
    PORTRAIT_HEIGHT_MM,
    PORTRAIT_WIDTH_MM,
    POWER_CELL_WORDS,
    POWER_WORDS,
    RED_BOLD,
    REFERENCE_HARNESS,
    REFERENCE_ICD,
    REFERENCE_LINE,
    REGISTER,
    REGISTER_HEAD,
    REGISTER_WIDTHS,
    REGISTER_WRAPPED,
    ROLE_WORDS,
    SEARCH_LABEL,
    SEARCH_ROW,
    SEARCH_SHIELD,
    SEARCH_TEXT,
    SOLDER_HEAD,
    SUB_VERSION,
    SUM_HEAD,
    SUMS_TITLE,
    TEAM_NOTES,
    TITLE,
    TOTAL_HEAD,
    TYPED,
    USED_IN,
    USED_IN_ROW,
    WIRES_HERE,
    WIRES_PER,
    WRAP,
    WRAP_BOX,
    YELLOW,
    Open,
    Value,
    cell_value,
    clean_name,
    direction_word,
    harness_sheet_name,
    latest_revision,
    metadata,
    moved,
    moved_formula,
    moved_range,
    one_line,
    one_page_scale,
    pin_function,
    portrait_scale,
    revisions,
    version_heading,
)
from hds.ods.layout53.connector_sheets import (
    Box,
    ConSheet,
    Sides,
    boxes,
    con_sheet,
    connector_part,
    connector_type,
    icd_pins,
    item_numbers,
    joined_wires,
    length_mm,
    plan_sides,
    reached_pins,
    row_order,
    shielding,
    type_numbers,
    used_connectors,
)
from hds.ods.layout53.cover_notes import (
    COVER_FIELD_ROWS,
    COVER_MORE_ROW,
    COVER_TITLE_WHAT,
    beside_widths,
    change_register,
    cover,
    cover_texts_of,
    cover_widths,
    front_open_count,
    front_sheets,
    lead_length_cell,
    legend,
    notes,
    register_rows,
)
from hds.ods.layout53.sheet_frame import (
    part_description,
)

__all__ = [
    "BIG",
    "BIG_FILL",
    "BOLD",
    "BOX",
    "Box",
    "CENTRE",
    "COLOUR_LEGEND",
    "COLOUR_MM",
    "COL_A",
    "COL_B",
    "COL_C",
    "COL_D",
    "COL_E",
    "COL_F",
    "COL_H",
    "COL_I",
    "COL_J",
    "COL_K",
    "COL_L",
    "COL_M",
    "COL_N",
    "COL_O",
    "COL_P",
    "COL_Q",
    "COL_R",
    "COL_S",
    "COL_T",
    "COL_U",
    "COL_V",
    "COL_W",
    "COL_X",
    "COL_Y",
    "CONDUCTORS",
    "CON_EXTRA_WIDTH",
    "CON_FIRST_PIN_ROW",
    "CON_PREFIX",
    "CON_WIDTHS",
    "COVER",
    "COVER_FIELD_ROWS",
    "COVER_LABEL_MAX",
    "COVER_LEFT_MIN",
    "COVER_MORE_ROW",
    "COVER_TITLE_WHAT",
    "COVER_WIDTHS",
    "CURRENT_HEAD",
    "ConSheet",
    "DEVICE_HEAD",
    "DEVICE_VIEW",
    "DIRECTION_WORDS",
    "FILL",
    "FIXED",
    "GREY",
    "GROUP_WIDTH",
    "HARNESS_HEAD",
    "HARNESS_HEADING",
    "HARNESS_HEIGHT_MM",
    "HARNESS_PAPER",
    "HARNESS_WIDTH_MM",
    "HARNESS_PREFIX",
    "HEAD",
    "HEAD_WRAP",
    "LAST_UPDATE",
    "LEADS_HEAD",
    "LEADS_NOT_SPLICED",
    "LEAD_AFTER",
    "LEAD_FAR",
    "LEAD_HEAD",
    "LEAD_LEGEND",
    "LEAD_LENGTH_HEAD",
    "LEAD_LENGTH_WHAT",
    "LEAD_MM",
    "LEAD_NEAR",
    "LEFT",
    "LEGEND",
    "LEGEND_HEAD",
    "LENGTH_HEAD",
    "LENGTH_NOTE",
    "MANUFACTURE_53",
    "NOTE",
    "NOTES",
    "NOTES_BESIDE_A",
    "NOTES_BESIDE_GAP",
    "NOTES_BESIDE_SPAN",
    "NOTES_B_MIN",
    "NOTES_C_MIN",
    "NOTES_E_MIN",
    "NOTES_LEAST_SCALE",
    "NOTES_TABLE_SPAN",
    "NOTES_WIDTHS",
    "NOTICE",
    "NOT_CONNECTED_TEXT",
    "NO_BACKSHELLS",
    "NO_REVISION",
    "NO_SGND",
    "OVERVIEW_LINE",
    "OVERVIEW_ROW",
    "OVERWRITE_TEXT",
    "Open",
    "PIGTAIL_HEADING",
    "PIGTAIL_SOURCE_WHAT",
    "PIGTAIL_USED_HEAD",
    "PIGTAIL_WHAT",
    "PIN_HEAD",
    "PIN_ROW_HEAD",
    "PLAN_LINE",
    "PORTRAIT_HEIGHT_MM",
    "PORTRAIT_WIDTH_MM",
    "POWER_CELL_WORDS",
    "POWER_WORDS",
    "RED_BOLD",
    "REFERENCE_HARNESS",
    "REFERENCE_ICD",
    "REFERENCE_LINE",
    "REGISTER",
    "REGISTER_HEAD",
    "REGISTER_WIDTHS",
    "REGISTER_WRAPPED",
    "ROLE_WORDS",
    "SEARCH_LABEL",
    "SEARCH_ROW",
    "SEARCH_SHIELD",
    "SEARCH_TEXT",
    "SOLDER_HEAD",
    "SUB_VERSION",
    "SUMS_TITLE",
    "SUM_HEAD",
    "Sides",
    "TEAM_NOTES",
    "TITLE",
    "TOTAL_HEAD",
    "TYPED",
    "USED_IN",
    "USED_IN_ROW",
    "Value",
    "WIRES_HERE",
    "WIRES_PER",
    "WRAP",
    "WRAP_BOX",
    "YELLOW",
    "beside_widths",
    "boxes",
    "cell_value",
    "change_register",
    "clean_name",
    "con_sheet",
    "connector_part",
    "connector_type",
    "cover",
    "cover_texts_of",
    "cover_widths",
    "direction_word",
    "front_open_count",
    "front_sheets",
    "harness_sheet_name",
    "icd_pins",
    "item_numbers",
    "joined_wires",
    "latest_revision",
    "version_heading",
    "lead_length_cell",
    "legend",
    "length_mm",
    "metadata",
    "moved",
    "moved_formula",
    "moved_range",
    "notes",
    "one_line",
    "one_page_scale",
    "part_description",
    "pin_function",
    "plan_sides",
    "portrait_scale",
    "reached_pins",
    "register_rows",
    "revisions",
    "row_order",
    "shielding",
    "type_numbers",
    "used_connectors",
]
