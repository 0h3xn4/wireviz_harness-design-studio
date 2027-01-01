# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The independent check of a harness plan (`.ods`) against the harness it was written from.

    problems = verify_plan(Path("bench_plan.ods"), load_harness("bench.yml"))   # [] = OK

It imports neither the writer (`hds.ods.odf`) nor the layout (`hds.ods.plan`): the words, the
columns and the rows of the plan are stated here a second time and worked out again from the view
(the WireViz harness, the sidecar and the config), wire by wire rather than pin by pin. It reads
the bytes of the file and checks:

1. the package: a zip with `mimetype` first and stored, the five entries in order, each stored with
   the date 1980-01-01, and a manifest that lists them;
2. the XML, parsed with `defusedxml` (a DOCTYPE or entity declaration is refused);
3. `table:calculation-settings` with regular expressions and wildcards off;
4. the sheets *Start here*, *Production*, *Pin matrix*, *Cut list*, *BOM*, *Pinout*, *Labels*,
   *Test*, *Workmanship* (only when a reviewed `config/workmanship.json` gives references: the
   processes of the harness worked out again connector by connector, a block per splice and joint
   with its location `to fill in` and the review list), *Requirements* (only when an item of the
   sidecar names a requirement ID, `reqs`: the harness, the ID, its title in
   `config/requirements.csv` and the item), *Review* and *Provenance* in that order, and every cell
   of each: the value, its kind (text or number) and `to fill in` wherever the view holds no value;
   nothing more and nothing less. The length note on
   *Production* and *Cut list*; every length in mm (a unit without mm as written, with its unit);
   the cut length from rear to rear on *Cut list* (the length less the depth of each face end,
   worked out here again with fractions); the strip length at each wire
   end; the lines of the contact parts and of the open ends under the WireViz BOM; the crimp tool
   of the contact part of each pin (from a reviewed `config/parts.json`); the labels in the label
   format of `config/plan.json` (by default the typed label, else MPN [HARNESS:DEVICE:DEVICE
   CONNECTOR]; the sidecar label, HARNESS:DEVICE:DEVICE CONNECTOR, the type or the MPN before
   it, or the team's pattern with `{no}` for the signals left open on purpose:
   `hds.ods.verify53.label_of`), also in
   the heading of a connector block, and the label of the harness (sidecar `harness.label`) in the
   first row of *Labels*. *Review* is worked out again from the rule report (`hds.drc.run_drc`),
   the `to fill in` cells of the other sheets and the sources; *Start here* from the open ends,
   the connectors that no family of `parts.json` rates (R104 TPL-28), the same cells and the
   counts of the rule report. The kind of the harness (sidecar
   `harness.kind`) is in the second row of *Labels*. The heading of a splice block gives the
   termination of the splice (the sidecar `termination` of its pin). When a connector has rows
   in the sidecar, *Pinout* has the last column *Pin row*: the row of each pin on the face, empty
   for a pin in no row. When a wire has
   an EMC class in the sidecar, *Production* has the last column *EMC class* (after *Done*), and
   *Labels* too (the class at each wire end). On *Provenance*, the versions of Harness Design
   Studio and WireViz, and the name and SHA-256 of each input file, hashed here again from the
   files (a config file of the folder of the harness kind in place of the base file, and
   `config/requirements.csv` when it exists), and the
   row *Config set* when there is a config folder. Then, read from the sheets themselves: each
   connector has its block, each pin its row, each wire a row at each connected end on
   *Production*, one row on *Cut list*, one row on *Pin matrix* (at its A end), a row at each end
   on *Labels*, each connector pin of a wire a test on *Test* (worked out again per net, through
   the splices), and the harness a row on *Labels*. The *Pin matrix* is worked out
   again from the wires: the far ends of each block, a row per wire at its A end, `B end:` and
   `not connected`. The colour name beside each colour code on *Production*, *Pin matrix* and
   *Cut list* is the WireViz name of the code (`wireviz.wv_colors`), and the background of its
   cell is the WireViz colour of the code;
5. the search boxes: on each searched column, every data cell carries the conditional format
   `AND(box<>"";ISNUMBER(SEARCH(box;cell)))` with its base cell;
6. the print set-up of each sheet: A4 landscape, the fixed scale worked out here from the column
   widths of the file (the largest whole percent, at most 100, at which they print one page wide),
   no fit to pages, the heading rows repeated on every page (rows 1 to 3, or 1 to 4 with the
   length note), the print range, and the page breaks: on *Production*, *Pin matrix* and
   *Pinout* a break before each connector block that does not fit on what is left of a page
   (worked out here from an estimate of the row heights), on the other sheets none;
7. each number cell shows its number as it stores it: the text of the cell is the stored value
   (`office:value`), so a program that reads the text sees the same number.

Not checked: the cell styles (other than the colour backgrounds) and how a program shows the
file.

The package (roadmap R108): `base` (the words, sheets and columns stated a second time, a wire and
its ends worked out again), `wire_sheets` (Production, Pin matrix, Cut list, BOM, Budget, Pinout,
Labels), `other_sheets` (Test, Start here, Requirements, Workmanship, provenance), `reading` (what
the plan must hold, the file read again) and `checking` (the comparison, `verify_plan`). Each module
imports only the ones before it; code outside the package imports `hds.ods.verify` or `hds.ods`."""

from __future__ import annotations

from hds.ods.verify.base import (
    A3_LANDSCAPE,
    A4_LANDSCAPE,
    B_END,
    BOM_PART_COLUMNS,
    BREAK_SHEETS,
    BUDGET_MM,
    BUDGET_NOTE,
    BUDGET_UNITS,
    CHAR_MM,
    COLOUR_SHEETS,
    CUT,
    CUT_NOTE,
    ENTRIES,
    FOR_MAKING,
    HEADS,
    LENGTH,
    LINE_MM,
    MAX_MESSAGES,
    MAX_REPEAT,
    MIMETYPE,
    MM,
    NOT_CONNECTED,
    NOTE,
    OPEN,
    OPEN_SHEETS,
    PAD_MM,
    PAGE_HEIGHT_MM,
    PAGE_MM,
    PLAN_INPUTS,
    SEARCH,
    SEARCHED,
    SEP,
    SHEETS,
    TITLE_PT,
    TO_FILL,
    WORK_BAND,
    WORK_CHECKS,
    WORK_NOTE,
    WORK_PROCESSES,
    WORK_TERMINATION,
    ZIP_DATE,
    Rows,
    Value,
)
from hds.ods.verify.checking import verify_plan

__all__ = [
    "A3_LANDSCAPE",
    "A4_LANDSCAPE",
    "BOM_PART_COLUMNS",
    "BREAK_SHEETS",
    "BUDGET_NOTE",
    "BUDGET_MM",
    "BUDGET_UNITS",
    "CHAR_MM",
    "COLOUR_SHEETS",
    "CUT",
    "CUT_NOTE",
    "ENTRIES",
    "FOR_MAKING",
    "HEADS",
    "LENGTH",
    "LINE_MM",
    "MAX_MESSAGES",
    "MAX_REPEAT",
    "MIMETYPE",
    "MM",
    "NOTE",
    "B_END",
    "NOT_CONNECTED",
    "OPEN",
    "OPEN_SHEETS",
    "PAD_MM",
    "PAGE_HEIGHT_MM",
    "PAGE_MM",
    "PLAN_INPUTS",
    "Rows",
    "SEARCH",
    "SEARCHED",
    "SEP",
    "SHEETS",
    "TITLE_PT",
    "TO_FILL",
    "Value",
    "WORK_BAND",
    "WORK_CHECKS",
    "WORK_NOTE",
    "WORK_PROCESSES",
    "WORK_TERMINATION",
    "ZIP_DATE",
    "verify_plan",
]
