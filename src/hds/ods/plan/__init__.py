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
  reason, the waivers without effect and what was not checked; then the cells that read
  `to fill in`, one row per sheet and column heading (Kind `values to fill in`, Item the sheet
  and its cells as runs, `Labels E6:E189, E191`, Text the heading and the count, `Label: 368
  cells`; up to 6.41 a row per cell, which made the sheet half of a big plan, LAG-08); then the
  sources: the ICD of each connector and the link of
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

The independent check of a written plan is `hds.ods.verify`; it imports nothing from here.

The package (roadmap R120, the way of R82 and R108) is a chain of modules, each built only on the
ones before it: `base` (the words, columns and styles, the cells, leads, open ends, row heights and
page breaks), `wire_rows` (the connector label and heading, Production, Cut list), `part_sheets`
(Pin matrix, BOM, Budget, Pinout, Labels), `labels_list` (the label list for a label
printer from the rows of Labels, R142), `net_sheets` (the nets, Test, Requirements,
Workmanship) and `workbook` (Review, Start here, Provenance and the whole plan). The package only
re-exports their public names: import from `hds.ods.plan`."""

from __future__ import annotations

from hds.ods.plan.base import (
    B_END,
    BAND,
    BOM,
    BOM_OPTIONAL_FROM,
    BOM_SEARCH,
    BOM_WIDTH,
    BOM_WIDTHS,
    BOX,
    BUDGET,
    BUDGET_HEAD,
    BUDGET_NOTE,
    BUDGET_SEARCH,
    BUDGET_WIDTHS,
    CABLE_BAND,
    CELL,
    CHAR_MM,
    CHECKS_BAND,
    COLOUR_NAME,
    COMPLETE,
    CONFIG_SET,
    CONTACT,
    CONTACTS_BAND,
    CONTINUITY,
    CUT_HEAD,
    CUT_LENGTH,
    CUT_LIST,
    CUT_NOTE,
    CUT_SEARCHED,
    CUT_WIDTHS,
    DOT,
    EMC_CLASS,
    EMC_CLASS_WIDTH,
    ENDS_NOT_DECIDED,
    FAMILY_GAPS_ROW,
    FAMILY_GAPS_WHERE,
    FAR,
    FILL,
    FOUND,
    GAUGE_BAND,
    HARNESS_KIND,
    HEAD,
    ISOLATION,
    LABELS,
    LABELS_HEAD,
    LABELS_SEARCH,
    LABELS_WIDTHS,
    LEAD,
    LEAD_AFTER,
    LEAD_WIDTH,
    LENGTH,
    LENGTH_NOTE,
    MANUFACTURE,
    MASS_BAND,
    MATRIX_FAR_HEAD,
    MATRIX_FAR_WIDTHS,
    MATRIX_HEAD,
    MATRIX_SEARCH,
    MATRIX_WIDTHS,
    MM_PER_UNIT,
    NO_SHIELD,
    NO_TEST,
    NO_TEST_NO_PIN,
    NO_TEST_ONE,
    NOT_CHECKED_BY,
    NOT_IN_LIST,
    NOT_LONGER,
    NOT_WIRED,
    NOT_WIRED_BAND,
    NOT_WIRED_LINES,
    NOTE,
    NOTE_KIND,
    OLD_VALUE_KIND,
    OPEN_END,
    OPEN_ENDS,
    OPEN_ENDS_BAND,
    OPEN_VALUE_SHEETS,
    OTHER_NETS,
    OTHER_REASONS,
    OTHER_VALUES,
    PAD_MM,
    PAGE_HEIGHT_MM,
    PAGE_WIDTH_MM,
    PIN_MATRIX,
    PIN_ROW,
    PIN_ROW_WIDTH,
    PINOUT,
    PINOUT_HEAD,
    PINOUT_SEARCH,
    PINOUT_WIDTHS,
    PLACEHOLDER,
    PLAN_ENDS_ROW,
    PLAN_ENDS_WHERE,
    PROCESSES_BAND,
    PRODUCTION,
    PRODUCTION_HEAD,
    PRODUCTION_SEARCHED,
    PRODUCTION_WIDTHS,
    PROVENANCE,
    PROVENANCE_HEAD,
    PROVENANCE_SEARCH,
    PROVENANCE_WIDTHS,
    REGISTER_CHECK_ROW,
    REGISTER_FIX,
    REGISTER_NO_REVISION,
    REGISTER_NO_SHEET,
    REGISTER_ROW,
    REQUIREMENTS,
    REQUIREMENTS_HEAD,
    REQUIREMENTS_SEARCH,
    REQUIREMENTS_WIDTHS,
    REVIEW,
    REVIEW_HEAD,
    REVIEW_SEARCH,
    REVIEW_WIDTHS,
    ROW_MM,
    RULE_COUNTS,
    RUN_ON,
    SEARCH_LABEL,
    SEE_REVIEW,
    SHEETS,
    SIDECAR_DATA,
    SPLICE,
    START,
    START_HEAD,
    START_WIDTHS,
    TEST,
    TEST_HEAD,
    TEST_SEARCH,
    TEST_WIDTHS,
    TITLE,
    TO_FILL,
    TOTAL,
    VALUES_FOR_MAKING,
    VALUES_KIND,
    WIDEN_MAX_MM,
    WIDEN_WHOLE_MM,
    WORKMANSHIP,
    WORKMANSHIP_HEAD,
    WORKMANSHIP_NOTE,
    WORKMANSHIP_SEARCH,
    WORKMANSHIP_WIDTHS,
    WRAP_CELL,
    Body,
    Part,
    Value,
    colour_style,
    fit_columns,
    fitted_heights,
    forget_kept_cells,
    has_emc_class,
    has_leads,
    lead_colour,
    lead_rows,
    lead_text,
    leads_text,
    not_wired,
    open_ends,
    page_breaks,
    print_scale,
    row_heights,
    search_formula,
    spliced_end,
    wire_ends,
)
from hds.ods.plan.labels_list import (
    LABEL_LIST_HEAD,
    LABEL_LIST_SUFFIX,
    LabelList,
    label_list,
    write_label_list,
)
from hds.ods.plan.net_sheets import (
    Carried,
    Net,
    Node,
    continuity_body,
    known_requirements,
    nets,
    path,
    requirements_body,
    tool_texts,
    with_results,
    workmanship_body,
)
from hds.ods.plan.part_sheets import (
    LabelRow,
    bom_extra,
    bom_table,
    budget_body,
    contact_parts,
    crimp_tool,
    has_rows,
    label_rows,
    labels_body,
    matrix_head,
    pin_matrix_body,
    pinout_body,
)
from hds.ods.plan.wire_rows import (
    config_set,
    connector_heading,
    connector_label,
    cut_length,
    cut_length_mm,
    cut_list_body,
    harness_kind,
    in_mm,
    mates_text,
    production_body,
    splice_termination,
)
from hds.ods.plan.workbook import (
    ON_PAPER,
    cells_count,
    harness_revisions,
    not_checked_groups,
    open_items,
    open_values,
    plan_bytes,
    plan_value_count,
    plan_value_counts,
    plan_values,
    plan_workbook,
    provenance_body,
    register_problems,
    review_body,
    searched,
    sources,
    start_body,
    value_groups,
    with_cells,
    with_lead,
    write_plan,
)

__all__ = [
    "forget_kept_cells",
    "cells_count",
    "value_groups",
    "BAND",
    "BOM",
    "BOM_OPTIONAL_FROM",
    "BOM_SEARCH",
    "BOM_WIDTH",
    "BOM_WIDTHS",
    "BOX",
    "BUDGET",
    "BUDGET_HEAD",
    "BUDGET_NOTE",
    "BUDGET_SEARCH",
    "BUDGET_WIDTHS",
    "B_END",
    "Body",
    "CABLE_BAND",
    "CELL",
    "RUN_ON",
    "CHAR_MM",
    "CHECKS_BAND",
    "COLOUR_NAME",
    "COMPLETE",
    "CONFIG_SET",
    "CONTACT",
    "CONTACTS_BAND",
    "CONTINUITY",
    "CUT_HEAD",
    "CUT_LENGTH",
    "CUT_LIST",
    "CUT_NOTE",
    "CUT_SEARCHED",
    "CUT_WIDTHS",
    "DOT",
    "EMC_CLASS",
    "EMC_CLASS_WIDTH",
    "ENDS_NOT_DECIDED",
    "FAMILY_GAPS_ROW",
    "REGISTER_CHECK_ROW",
    "REGISTER_FIX",
    "REGISTER_NO_REVISION",
    "REGISTER_NO_SHEET",
    "REGISTER_ROW",
    "FAMILY_GAPS_WHERE",
    "FAR",
    "FILL",
    "FOUND",
    "GAUGE_BAND",
    "HARNESS_KIND",
    "HEAD",
    "ISOLATION",
    "LABELS",
    "LABELS_HEAD",
    "LABELS_SEARCH",
    "LABELS_WIDTHS",
    "LEAD",
    "LEAD_AFTER",
    "LEAD_WIDTH",
    "LENGTH",
    "LENGTH_NOTE",
    "MANUFACTURE",
    "MASS_BAND",
    "MATRIX_FAR_HEAD",
    "MATRIX_FAR_WIDTHS",
    "MATRIX_HEAD",
    "MATRIX_SEARCH",
    "MATRIX_WIDTHS",
    "MM_PER_UNIT",
    "NOTE",
    "NOT_CHECKED_BY",
    "NOT_IN_LIST",
    "NOT_LONGER",
    "NOT_WIRED",
    "NOT_WIRED_BAND",
    "NOT_WIRED_LINES",
    "NO_SHIELD",
    "NO_TEST",
    "NO_TEST_NO_PIN",
    "NO_TEST_ONE",
    "Net",
    "Node",
    "OPEN_END",
    "OPEN_ENDS",
    "OPEN_ENDS_BAND",
    "OPEN_VALUE_SHEETS",
    "OTHER_NETS",
    "OTHER_REASONS",
    "OTHER_VALUES",
    "PAD_MM",
    "PAGE_HEIGHT_MM",
    "PAGE_WIDTH_MM",
    "PINOUT",
    "PINOUT_HEAD",
    "PINOUT_SEARCH",
    "PINOUT_WIDTHS",
    "PIN_MATRIX",
    "PIN_ROW",
    "PIN_ROW_WIDTH",
    "PLACEHOLDER",
    "PLAN_ENDS_ROW",
    "PLAN_ENDS_WHERE",
    "PROCESSES_BAND",
    "PRODUCTION",
    "PRODUCTION_HEAD",
    "PRODUCTION_SEARCHED",
    "PRODUCTION_WIDTHS",
    "PROVENANCE",
    "PROVENANCE_HEAD",
    "PROVENANCE_SEARCH",
    "PROVENANCE_WIDTHS",
    "Part",
    "REQUIREMENTS",
    "REQUIREMENTS_HEAD",
    "REQUIREMENTS_SEARCH",
    "REQUIREMENTS_WIDTHS",
    "REVIEW",
    "REVIEW_HEAD",
    "REVIEW_SEARCH",
    "REVIEW_WIDTHS",
    "ROW_MM",
    "RULE_COUNTS",
    "SEARCH_LABEL",
    "SEE_REVIEW",
    "SHEETS",
    "SIDECAR_DATA",
    "SPLICE",
    "START",
    "START_HEAD",
    "START_WIDTHS",
    "TEST",
    "TEST_HEAD",
    "TEST_SEARCH",
    "TEST_WIDTHS",
    "TITLE",
    "TOTAL",
    "TO_FILL",
    "VALUES_FOR_MAKING",
    "VALUES_KIND",
    "OLD_VALUE_KIND",
    "NOTE_KIND",
    "Value",
    "WORKMANSHIP",
    "WORKMANSHIP_HEAD",
    "WORKMANSHIP_NOTE",
    "WORKMANSHIP_SEARCH",
    "WORKMANSHIP_WIDTHS",
    "WRAP_CELL",
    "WIDEN_WHOLE_MM",
    "WIDEN_MAX_MM",
    "bom_extra",
    "bom_table",
    "budget_body",
    "colour_style",
    "config_set",
    "connector_heading",
    "connector_label",
    "contact_parts",
    "Carried",
    "continuity_body",
    "harness_revisions",
    "register_problems",
    "tool_texts",
    "with_cells",
    "with_results",
    "crimp_tool",
    "cut_length",
    "cut_length_mm",
    "cut_list_body",
    "fit_columns",
    "fitted_heights",
    "harness_kind",
    "has_emc_class",
    "has_leads",
    "has_rows",
    "in_mm",
    "known_requirements",
    "labels_body",
    "LABEL_LIST_HEAD",
    "LABEL_LIST_SUFFIX",
    "LabelList",
    "LabelRow",
    "label_list",
    "label_rows",
    "write_label_list",
    "lead_colour",
    "lead_rows",
    "lead_text",
    "leads_text",
    "mates_text",
    "matrix_head",
    "nets",
    "not_checked_groups",
    "not_wired",
    "open_ends",
    "open_items",
    "open_values",
    "page_breaks",
    "path",
    "pin_matrix_body",
    "pinout_body",
    "plan_bytes",
    "ON_PAPER",
    "plan_value_count",
    "plan_value_counts",
    "plan_values",
    "plan_workbook",
    "print_scale",
    "production_body",
    "provenance_body",
    "requirements_body",
    "review_body",
    "row_heights",
    "search_formula",
    "searched",
    "sources",
    "splice_termination",
    "spliced_end",
    "start_body",
    "wire_ends",
    "with_lead",
    "workmanship_body",
    "write_plan",
]
