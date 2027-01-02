# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The component table of hds (docs/COMPONENTS.md), made from the code: each module of `src/hds`
with its layer, its purpose (the first sentence of its docstring), its inputs and outputs, the
modules it imports and the requirements of docs/traceability.csv that name it; then the trace from
each requirement to its components.

The layers (LAYERS) are the import boundaries that tests/test_architecture.py checks. The inputs
and outputs of each module are in IO below; a module without an entry fails the test.

This is a build tool, not a part of the product. Standard library only; it imports no hds code.

It also writes the counts table of docs/REQUIREMENTS_5.3.md from docs/requirements_5.3_map.csv,
and the pages of the user manual inside the program (src/hds/help/: the chapters of
`hds.manual.CHAPTERS`, copied from docs/, and the pictures they show; a file there that is no
longer one of them goes). All are generated pages: a feature branch does not change them (this
keeps merges free of conflicts); the release PR makes them again, and its CI checks them
(`pytest -m generated`).

Usage: python tools/components.py [--check]
       (writes docs/COMPONENTS.md, the counts table and src/hds/help/; with --check it writes
       nothing and exits 1 when a page is not current)
"""

from __future__ import annotations

import argparse
import ast
import csv
import re
import sys
from collections.abc import Sequence
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
HDS = SRC / "hds"
TRACE = ROOT / "docs" / "traceability.csv"
PAGE = ROOT / "docs" / "COMPONENTS.md"

# The layers, lowest first. A module imports only from its own entry and from lower layers.
LAYERS: tuple[tuple[str, tuple[str, ...]], ...] = (
    # the names that Windows keeps for a device (CON, AUX, NUL...), refused for new files (R107)
    ("names", ("hds.file_names", "hds.newer_files")),
    # the pictures of the block types: shipped line pictures and the reader of team SVG files
    ("pictures", ("hds.block_icons",)),
    # the colour codes of WireViz, read in one place (the colours of a pigtail code are checked
    # against them in hds.vocabulary, R94)
    ("colours", ("hds.colours",)),
    # the block types, models, interface types and harness kinds a project can extend
    (
        "files",
        (
            "hds.files",
            "hds.pin_rows",
            "hds.vocabulary",
            "hds.signal_names",
            "hds.pin_words",  # the direction words and headings of a team's pin table (R104)
            "hds.manual",  # the pages of the user manual in the package
            "hds.truetype",  # a shipped TrueType font read and cut to a subset (VAL2-04)
        ),
    ),
    (
        "base",
        (
            "hds",
            "hds.meta",
            "hds.config",
            "hds.pins",
            "hds.git_show",
            "hds.git_author",
            "hds.sexpr",
            "hds.odf_read",
            "hds.pin_face",  # the places of the pins on a picture of the face (R101)
            # the fonts embedded in the PDFs: widths, text, font objects (VIS6-07, VAL2-04)
            "hds.pdf_fonts",
            # names that Graphviz dot reads on Windows (R217): the time limit and the frozen start
            "hds.dot_names",
            # whether a dot that has not ended has finished its drawing (DOTSTOP-01): the limit
            "hds.dot_output",
        ),
    ),
    # the words that YAML reads as something else (R167): the adapter, the library and the
    # block diagram check name them from the YAML nodes of a file
    ("yaml words", ("hds.yaml_words",)),
    # the texts of connectors and cables that Graphviz cannot draw (E2E-H-04): the rules, the
    # export and the Workbench name them
    ("drawn texts", ("hds.drawn_texts",)),
    ("reqs", ("hds.reqs",)),  # the known requirement IDs of config/requirements.csv
    # the points of the long project loops where a worker of the Workbench gives way to the work
    # that the person waits for (V645-S-01): the project, pin, signal and part lists call them
    ("give way", ("hds.give_way",)),
    # what one thread prints, kept apart (R225): the adapter, the export and the harness writer
    # keep the warnings of WireViz while other threads read or draw harnesses
    ("thread output", ("hds.thread_output",)),
    # the time limit on each Graphviz dot call of WireViz (R200): the adapter, the export and the
    # Preview put it in place before WireViz draws
    ("dot limit", ("hds.dot_limit",)),
    ("adapter", ("hds.adapter",)),
    ("provenance", ("hds.provenance",)),
    # the pigtail colour codes by pin (R94): the rules, the plan, the wire list and the Workbench
    ("pigtail", ("hds.pigtail",)),
    # the near and the far end of a harness: one statement for the 5.3 harness sheet, the
    # connection overview and the rule plan-ends (hds.ods.verify53 states it again on its own)
    ("sides", ("hds.harness_sides",)),
    # the connectors with a pigtail or a family-like type that no rating family of parts.json
    # matches (R104 TPL-28): the plan, the command config and the Config window name them
    ("family gaps", ("hds.family_gaps",)),
    # the block diagram model (rule 1 exception) needs only the strict YAML reader of the base;
    # the rules read it (interface-tie) and the new harness of a link writes from it
    ("model", ("hds.blocks",)),
    # the number of an own field as typed or in a cell: one rule for the Properties and Import
    # list (HF5-07); it words numbers as the diagram does
    ("numbers", ("hds.field_numbers",)),
    # the inline pairs of a folder (mates_harness): the rule interface-tie and the project views
    ("inline", ("hds.inline",)),
    # the processes of a harness and the references of config/workmanship.json (roadmap R97):
    # the rules and the plan read it
    ("workmanship", ("hds.workmanship",)),
    # the papers, the title frame and the smallest text of the PDF for print, and the size of
    # the WireViz drawing (R104 TPL-17): the rule pdf-text-size, the export and hds.harness_pdf
    ("print sheet", ("hds.print_sheet",)),
    # the mass and length budget (hds.budget) reads the view and the parts only
    ("core", ("hds.yaml_writer", "hds.drc", "hds.diff", "hds.pin_matrix", "hds.budget")),
    # the change register of a harness (R110): the next version and a text from the diff
    ("change register", ("hds.change_register",)),
    ("plan", ("hds.ods",)),  # the harness plan holds the rule report: above hds.drc
    (
        "io",
        (
            "hds.wires_io",
            "hds.schema",
            "hds.library",
            "hds.example_copy",
            "hds.clipboard",
            "hds.block_outputs",  # the drawing and the list of the block diagram (an .ods sheet)
            "hds.types_edit",  # rename or remove a type of config/types.json through the files
        ),
    ),
    # a config folder saved as a team standard, and applied again: it names the types of the
    # project that a replaced types.json drops (`hds.types_edit`, E2E-H-09)
    ("standards", ("hds.standards",)),
    # the connection overview of a harness (roadmap R102, the second exception of rule 1): the
    # nodes and grouped lines from the view, with the item numbers and labels of the plan
    ("overview", ("hds.overview",)),
    # the block diagram of now against a Git revision (an .ods sheet), and the marks of those
    # changes on its drawing (roadmap R73): above the drawing
    ("plan changes", ("hds.block_changes",)),
    # a renamed block, connector or harness through the sidecars (the span edits of types_edit)
    ("rename", ("hds.project_rename",)),
    # where the library entries are used in a project, and their update in every harness
    ("users", ("hds.library_users",)),
    ("edit", ("hds.block_edit",)),  # the canvas edits of the block diagram: its drawing geometry
    ("import", ("hds.block_import",)),  # a changed block list read back (R62): the edits above
    ("verify", ("hds.verify_icd",)),  # an ICD wire list against a harness: reads io
    # the box pins of a folder (the nets of verify); the status table of a folder (the rules)
    ("project", ("hds.connection_list", "hds.project_status")),
    # the bench sheets of a folder (safe-to-mate, chain test): the connection list and its nets
    ("bench", ("hds.mate_sheet",)),
    # the free pins of each box connector (R154): the connection list and the library pin lists
    ("free", ("hds.free_pins",)),
    # the values still to fill in of a folder (R157): the plan cells and the rules of each
    # harness; the report reads it
    ("to fill in", ("hds.open_values",)),
    # every wire of a folder and the signals it carries (R169): the nets of the project
    ("signals", ("hds.signal_rows",)),
    # every item of a folder that holds a part (R182): WireViz's BOM rows and the sidecar parts
    ("part uses", ("hds.part_uses",)),
    # every pin of a device and where it goes (R155): the connection list and the free pins
    ("device pins", ("hds.device_pins",)),
    ("interfaces", ("hds.interfaces",)),  # the interfaces between devices: reads the project
    ("changes", ("hds.interface_changes",)),  # the interfaces of now against a Git revision
    # what changed in a project since a Git revision (R181): the harness diffs, the block
    # diagram changes and the change register rows added, in one list
    ("project diff", ("hds.project_diff",)),
    # the harnesses of a project against its planned block diagram: reads the interfaces
    ("diagram", ("hds.block_verify",)),
    # the links across the boundary of a subsystem (R170): the diagram and, for Built by, the
    # check of the harnesses above; the highlight and the report read it
    ("boundary", ("hds.block_boundary",)),
    # the pins of one link as its harnesses build it (R202): the check of the harnesses above and
    # the box pins of the interfaces; the window Pins of IF-5… and `wires --link` read it
    ("link pins", ("hds.link_pins",)),
    # the items that a highlight keeps as they are (R57): the System tab and the picture of a
    # highlight (R140); the links not built yet come from the check of the harnesses above
    ("highlight", ("hds.block_highlight",)),
    # the requirement trace matrix of a folder: the project, the diagram check (Built by) and the
    # test results of the plans (roadmap R90)
    ("trace", ("hds.trace",)),
    # the parts list of a folder from the WireViz BOM rows (roadmap R99): the project views and
    # the generic parts of parts.json; the report reads it
    ("project parts", ("hds.project_parts",)),
    # a part number replaced in every harness of a folder (roadmap R99), the change list first
    ("part replace", ("hds.part_replace",)),
    # a signal renamed in every harness of a folder (roadmap R179), the list first; it reads the
    # library and the config files that name the signal and changes neither
    ("signal rename", ("hds.signal_rename",)),
    # the harnesses that the diagram ties by name only, tied by id (writes sidecars, list first)
    ("tie", ("hds.block_tie",)),
    # a new harness from interfaces of the block diagram: its end connectors from the library
    ("connect", ("hds.block_harness",)),
    # Propose harnesses… (R222): which links go together into one harness, for ranked goals;
    # it creates the harnesses through the layer above
    ("propose", ("hds.proposal",)),
    # the ports of the blocks: the box connectors of the library devices and of built harnesses
    ("ports", ("hds.block_ports",)),
    # the project report of the Workbench: the status, interfaces, trace and diagram check
    ("report", ("hds.project_report",)),
    ("import", ("hds.tool_import",)),  # the tool format: into a document and the library
    # the harness drawing for print (R91): WireViz's PNG and BOM rows on a sheet; it draws nothing
    ("harness sheet", ("hds.harness_pdf",)),
    # the connection overview as a PDF page per harness, with the PDF writer of the block diagram
    # and the title frame of the harness sheet (VIS10-21: one frame on both PDFs of a harness)
    ("overview pdf", ("hds.overview_pdf",)),
    ("export", ("hds.export",)),  # every output of a harness: the CLI and the Workbench call it
    # every harness of a folder exported, the current ones skipped (roadmap R88): the export above
    ("project export", ("hds.project_export",)),
    ("cli", ("hds.cli",)),
    ("gui", ("hds.gui",)),
)
# The exceptions to the order: the command line reads the text QT_MISSING from the package
# `hds.gui` (its __init__ holds no Qt import), and its command `gui` imports `hds.gui.app` only
# when it runs.
UPWARD = {("hds.cli", "hds.gui")}

# What each module reads and what it gives. Keep each text short.
IO: dict[str, tuple[str, str]] = {
    "hds": ("—", "The version"),
    "hds.yaml_words": (
        "The text of a harness, a sidecar or a system.blocks.yaml",
        "The words written without quotes that YAML reads as something else, with line, column "
        "and fix; the text with them quoted",
    ),
    "hds.drawn_texts": (
        "The connectors and cables of a WireViz dict; the dict before and after an edit",
        "The texts with an `&`, `<` or `>` that Graphviz cannot draw, with the field and what to "
        "type instead",
    ),
    "hds.harness_sides": (
        "The connectors, joints and wires of the view; the sidecar `plan_side` of a connector",
        "The near and the far end of the harness, and where the wiring gives no clear split",
    ),
    "hds.family_gaps": (
        "The connectors of a harness or a project folder, the `families` of `parts.json`",
        "The connectors that no family rates, with the MPN to add; the edit of `parts.families` "
        "that adds it",
    ),
    "hds.pigtail": (
        "The sidecar `pigtail` of a connector, the `colour_codes` of `config/types.json`",
        "The colour of a wire on a pigtail pin; the wires of a connector recoloured; the table "
        "of a code",
    ),
    "hds.adapter": (
        "A WireViz `.yml` file or dict, the sidecar, the config folder",
        "`HarnessView`: the WireViz `Harness` with the sidecar and the config, read only",
    ),
    "hds.block_icons": (
        "A picture name of `config/types.json`; a team SVG file in `config/icons/`",
        "`Picture`: the polylines of a block type picture, or why it cannot be used",
    ),
    "hds.file_names": (
        "A name that becomes a file or folder name (a harness, a library device, a kind)",
        "The Windows device name it stands for (CON, AUX, NUL...), and a message that says why "
        "it is refused, with another name",
    ),
    "hds.newer_files": (
        "A message about an unknown key, an unknown field or a list in a file that hds reads",
        "The message with the sentence that a newer HDS may have written the file: update HDS, "
        "do not change the file (UPG-08)",
    ),
    "hds.block_outputs": (
        "The block diagram (`Diagram`)",
        "The drawing (SVG, PNG, a PDF page) and the list of blocks and interfaces (text, CSV, "
        "`.ods`, JSON)",
    ),
    "hds.overview": (
        "`HarnessView`",
        "The connection overview: one node per connector and joint, the wires grouped by signal "
        "(`7 x VBUS`), the places of boxes, joints, lines and labels",
    ),
    "hds.overview_pdf": (
        "`HarnessView`s",
        "The connection overview as a PDF (one A3 page per harness, with the pin faces)",
    ),
    "hds.block_outputs.base": (
        "A block, its types",
        "The look, the shape classes, the size of a block, the width of a text",
    ),
    "hds.block_outputs.placement": (
        "The block diagram (`Diagram`)",
        "The places of blocks and frames; the view of one subsystem; folded subsystems",
    ),
    "hds.block_outputs.lanes": (
        "The lanes beside the blocks and what a run along each costs",
        "The cheapest way along the lanes for a right-angle line",
    ),
    "hds.block_outputs.router": (
        "The blocks, frame names and lines near a right-angle line",
        "The shapes and lane search of one right-angle line; quick lines of a moved block",
    ),
    "hds.block_outputs.routes": (
        "The block diagram and its places",
        "The points of each line (straight or right-angle), steady when a block moves",
    ),
    "hds.block_outputs.jumps": (
        "The points of the lines",
        "The jumps of crossing lines; shared tracks",
    ),
    "hds.block_outputs.label_cells": (
        "The boxes taken and the runs of the lines",
        "What a place of a line label covers or crosses; the trace of the last drawing",
    ),
    "hds.block_outputs.labels": (
        "The lines, the blocks, the link states",
        "The shapes of the line labels and of the box connector names at the line ends",
    ),
    "hds.block_outputs.picture": (
        "The block diagram; link states, change marks",
        "The drawing as a list of shapes, with the legend",
    ),
    "hds.block_outputs.render": ("The shapes of the drawing", "SVG text; a PNG picture"),
    "hds.block_outputs.pdf_writer": (
        "The drawing; the title data of the page; pages of pictures and text",
        "A one-page PDF file; the drawing file by its suffix (SVG, PNG, PDF); a PDF of pages",
    ),
    "hds.block_outputs.lists": (
        "The block diagram (`Diagram`), its types",
        "The list of blocks and interfaces (text, CSV, `.ods`, JSON), the field and sum sheets",
    ),
    "hds.block_changes": (
        "The block diagram of a folder and a Git revision (local `git show`)",
        "Subsystems, blocks and interfaces added, removed or changed since the revision; text, "
        "`.ods`; the marks of a drawing (`ChangeMarks`)",
    ),
    "hds.block_edit": (
        "The block diagram (`Diagram`); an edit of the canvas (drop, resize, align, new item)",
        "The edited `Diagram` with a place for each block and frame",
    ),
    "hds.block_edit.base": (
        "The block diagram, a point, a moved or resized item, a key",
        "Snapped places, the frame under a point, frames grown, a drop, a nudge, the reading order",
    ),
    "hds.block_edit.links": (
        "The block diagram, the two ends of a new link, a Cut, a bend point",
        "The diagram with the link added, the links of a Cut, the bend points edited",
    ),
    "hds.block_edit.folding": (
        "The block diagram, a subsystem",
        "The diagram with the subsystem folded or unfolded; what a fold hides",
    ),
    "hds.block_edit.placing": (
        "The block diagram, a new block or frame, the selection",
        "The diagram with the new item, or the selection aligned, spread or the same size",
    ),
    "hds.block_edit.copies": (
        "The block diagram, a block and its kept links; another `system.blocks.yaml` subsystem",
        "The copies with their names; what an insert adds and the diagram with it",
    ),
    "hds.block_edit.pasting": (
        "The block diagram, the pasted or cut items",
        "The offset of a paste on no block; the diagram after a Paste of cut items",
    ),
    "hds.block_edit.many_edits": (
        "The block diagram, the selected items, one change",
        "The diagram with the change on each item it fits, and the items it does not fit",
    ),
    "hds.block_edit.merging": (
        "Three texts of the block diagram: as read last, as edited, as on the disk now",
        "The data of the file with both changes, or the item that both changed (a conflict)",
    ),
    "hds.block_import": (
        "The block diagram; a list of Export list changed in a spreadsheet (`.ods`, `.csv`)",
        "The diagram after the import and the list of its changes (nothing is written)",
    ),
    "hds.block_verify": (
        "The block diagram, the harnesses of its project folder (`HarnessView`)",
        "Per planned interface and model: done, open or problem; findings (text, JSON)",
    ),
    "hds.block_boundary": (
        "The block diagram, a subsystem, the harnesses of its folder checked against the diagram",
        "The links with one block inside the subsystem and one outside, with who builds them "
        "(the ICD between the teams, R170): text, `.csv`, `.ods`, JSON",
    ),
    "hds.link_pins": (
        "The block diagram, the harnesses of its folder checked against it, a link id",
        "Per model, each pair of box pins that the link's harnesses join (signal, line, harness, "
        "wire) and the lines no wire carries (Pins of IF-5…): TSV, CSV, `.ods`, JSON",
    ),
    "hds.block_highlight": (
        "The block diagram, a highlight (`blocks export --highlight WHAT` or the Highlight "
        "menu), the harnesses checked against the diagram",
        "The items that a highlight keeps as they are and their counts (R57); the links not "
        "built yet; the name, file name part and legend of a picture of a highlight (R140)",
    ),
    "hds.block_tie": (
        "The block diagram, the harnesses of its folder tied to it by interface name",
        "The `harness.implements` ids to write into their sidecars (a plan; the list first)",
    ),
    "hds.block_harness": (
        "Interfaces of the block diagram, the connector library, the model",
        "A new harness document with only the end connectors and harness.implements",
    ),
    "hds.proposal": (
        "The block diagram, the harnesses checked against it, the connector library, the goals "
        "in their order and the person's choices",
        "The proposed harnesses (links, kind, plugs, why, notes), the box connectors to choose, "
        "the score per goal and what an unmet goal costs; text, JSON, rows for New harnesses…",
    ),
    "hds.proposal.links": (
        "The block diagram, the check of its harnesses, the connector library, the settings",
        "The links not built yet with their ends, box connectors, kinds, categories and the "
        "questions about box connectors HDS cannot tell",
    ),
    "hds.proposal.search": (
        "The links of one kind or of every kind, the settings",
        "The grouping of the links into harnesses (a fixed search, the same answer every time)",
    ),
    "hds.proposal.project": (
        "A project folder: its harnesses, config folder and library",
        "The facts a proposal reads: the check against the diagram, kinds, box connectors "
        "taken, category pairs of segregation.json",
    ),
    "hds.block_ports": (
        "The block diagram, the connector library, the harnesses against the diagram",
        "The ports of each block and the port pairs that fit a link",
    ),
    "hds.blocks": (
        "The block diagram file `system.blocks.yaml` of a project; an edit; the library devices",
        "`Diagram` (blocks, subsystems, interfaces), its problems; the written file",
    ),
    "hds.blocks.base": (
        "A value of the block diagram file",
        "The words and keys of the file, `BlocksError`; a name, requirement IDs, own fields read",
    ),
    "hds.blocks.items": (
        "A block, subsystem or interface of the file",
        "`Box`, `Subsystem`, `Block`, `Interface` (read and written); `Problem`, `FieldSum`",
    ),
    "hds.blocks.structure": (
        "The blocks, subsystems and interfaces of a diagram, its types",
        "The file data; an item looked up, the path and fold of a subsystem, models, field sums",
    ),
    "hds.blocks.problems": (
        "The data of a diagram, the library devices, the known requirement IDs",
        "The problems of each kind (errors and warnings) that `Diagram.check` gives",
    ),
    "hds.blocks.model": (
        "The parsed file data; an edit",
        "`Diagram`: a new diagram for each edit, its problems",
    ),
    "hds.blocks.files": (
        "The block diagram file `system.blocks.yaml`, the config folder of the project",
        "`Diagram` with the types of the project; the written file (same diagram, same text)",
    ),
    "hds.field_numbers": (
        "The text of a number field as a person types it or a cell of a list holds it",
        "The number, or why it is refused (a thousands-grouped text with its two readings)",
    ),
    "hds.count_cache": (
        "A harness view with its config; the cache file of the counts in the user's cache folder",
        "The count of the values to fill in kept for that view, or none; the cache file",
    ),
    "hds.standards": (
        "A config folder, the standards folder of the team",
        "A team standard (the config files and `standard.json`); a config folder from one",
    ),
    "hds.types_edit": (
        "`config/types.json`, the block diagram, the sidecars and the kind folders of a project",
        "The same files with a type, model, kind or pin termination renamed or removed everywhere",
    ),
    "hds.library_users": (
        "The library, the harnesses and sidecars of a project folder",
        "Per connector entry the harnesses that use it and their drift state; the update of "
        "an entry in every harness (each file with its `.bak`)",
    ),
    "hds.gui.library_users": (
        "The library, the harnesses of the project folder, the document",
        "The Used in line of the library window; the update list with ticks; written harnesses",
    ),
    "hds.project_rename": (
        "A renamed block, connector or harness; the sidecars of its project folder",
        "The sidecars with `mates_device`, `mates_harness` and `mates_connector` changed too",
    ),
    "hds.workmanship": (
        "`HarnessView` and `config/workmanship.json`",
        "The processes of a harness with their items, the references, the splices and joints",
    ),
    "hds.vocabulary": (
        "`config/types.json` of a project",
        "`Types`: the shipped and own block types, models, interface types and harness kinds",
    ),
    "hds.vocabulary.base": (
        "The shipped names; the types a project uses",
        "The words and entries of `config/types.json`, `TypesError`, `Types`; the own entries",
    ),
    "hds.vocabulary.reading": (
        "`config/types.json` of a project, a value of it",
        "`Types` read and checked; a name, a field, lines, colours; the joint and splice prefix",
    ),
    "hds.vocabulary.writing": (
        "The types of a project",
        "The text of `config/types.json` (same types, same text); its JSON schema",
    ),
    "hds.vocabulary.edits": (
        "The types of a project, an added, changed, renamed or removed entry or own field",
        "New types for each edit (`hds.types_edit` carries them through the files)",
    ),
    "hds.budget": (
        "`HarnessView` and the masses of `config/parts.json`",
        "`Budget`: length per gauge and per cable, mass lines and the total (`to fill in` gaps)",
    ),
    "hds.cli": (
        "Command line arguments, the command modules",
        "The parser, the run of a command: its errors as text and exit code",
    ),
    "hds.cli.__main__": ("Command line arguments", "`python -m hds.cli`: the exit code of `main`"),
    "hds.cli.base": ("The arguments of a command", "The exit codes, text out, checked files"),
    "hds.cli.harness_commands": (
        "A harness file, its sidecar, the config folder",
        "render, drc, plan, schema, diff, verify: files, text",
    ),
    "hds.cli.harness_base": (
        "A harness file, its sidecar, the config folder",
        "What the harness commands share: the harness read, the config files it used",
    ),
    "hds.cli.harness_export": (
        "A harness file or a project folder, its sidecars, the config folder",
        "export: diagram, BOM, plan, rule report, provenance, PDFs, label list; --check",
    ),
    "hds.cli.config_commands": (
        "A config folder, a profile name, a parts list",
        "config, import-parts: the config files written or changed, text",
    ),
    "hds.cli.changes_commands": (
        "A harness file, its sidecar change register, a Git revision",
        "changes: the register listed (text, JSON), a row added (sidecar only), a suggested text",
    ),
    "hds.cli.wires_commands": (
        "A harness file; a project folder",
        "The wire list; the connection list, bench sheets, trace matrix, interface changes, "
        "parts list",
    ),
    "hds.cli.signal_commands": (
        "A project folder, a signal name and its new name; a harness and a connector name",
        "rename-signal, rename-connector: the places first; the changed files written",
    ),
    "hds.cli.parts_commands": (
        "A project folder, a part number and the one that replaces it",
        "The change list per harness; each changed harness written once with its `.bak`",
    ),
    "hds.cli.library_commands": (
        "A library folder, harness files, device tables, KiCad netlists, templates",
        "Library entries and devices; the lists of the library",
    ),
    "hds.cli.import_commands": (
        "Harness files and templates of the tool format",
        "WireViz `.yml` files and sidecars; the summary of the import",
    ),
    "hds.cli.blocks_commands": (
        "The block diagram of a project folder, its harnesses",
        "The parser of blocks; blocks check, list, verify, diff",
    ),
    "hds.cli.blocks_base": (
        "A project folder, its block diagram and harnesses",
        "What the actions of blocks share: the diagram, the verification, files written as one",
    ),
    "hds.cli.blocks_drawing": (
        "The block diagram, a Git revision, a highlight",
        "blocks export: SVG, PNG, the PDF page",
    ),
    "hds.cli.blocks_edits": (
        "The block diagram, a list file, the sidecars and library of the folder",
        "blocks rename, import-list, new-harness: the files written",
    ),
    "hds.cli.blocks_propose": (
        "The block diagram, the harnesses, library and config of the folder, the goals",
        "blocks propose: the proposal as text or JSON; with --create the files written",
    ),
    "hds.cli.types_commands": (
        "config/types.json, the standards folder",
        "The types listed, added, renamed or removed; standards saved and applied",
    ),
    "hds.clipboard": (
        "A document and the selected connectors and cables; a clipboard text",
        "The clipboard text (`CLIPBOARD_MARK`, then YAML); the pasted objects with free names",
    ),
    "hds.colours": (
        "The colour tables of WireViz (`wireviz.wv_colors`)",
        "The hex value and the name of each colour code, read only",
    ),
    "hds.config": (
        "The JSON files of the config folder; the edit of one key",
        "`Config`; a new folder of placeholder files; the opt-in profile; the edited file",
    ),
    "hds.config.base": (
        "One value of a config file",
        "The file names, `ConfigError`, `Config`, the rule profiles, a checked value",
    ),
    "hds.config.labels": (
        "The label format, cover fields and colour codes of the config; a connector",
        "The connector label text, the cover texts, the signal colours",
    ),
    "hds.config.value_checks": (
        "The keys and values of a config file",
        "What each file may hold (`CHECKS`), family problems, plan numbers, project kinds",
    ),
    "hds.config.library_config": (
        "`config/library.json`",
        "The library folder, its KiCad settings, the entry files, the JSON schema",
    ),
    "hds.config.loading": (
        "The JSON files of the config folder (and its kind folders)",
        "`Config`; the problems of the files; the team values of the rules and the plan",
    ),
    "hds.config.edits": (
        "The config folder; the edit of one key",
        "A new folder of placeholder files; the opt-in profile; the edited file; the JSON schema",
    ),
    "hds.diff": (
        "Two harnesses (files, or a file of a Git revision) with their sidecars",
        "The added, removed and changed objects, as text or JSON",
    ),
    "hds.change_register": (
        "The sidecar change register; the harness now and at a Git revision",
        "The next version of the team pattern; the rows of the window; a suggested change "
        "text; a row added to the sidecar (`changes --add`)",
    ),
    "hds.drc": ("`HarnessView`", "`DrcReport`"),
    "hds.export": (
        "A WireViz `.yml` file with its sidecar and config folder, an output folder",
        "The WireViz outputs, the harness plan, the rule report and the provenance file; "
        "`ExportResult`",
    ),
    "hds.print_sheet": (
        "The harness (title frame, WireViz drawing through `wireviz.parse()`), a paper",
        "The places on the sheet, the smallest text of the drawing on each paper, the warning "
        "on text below the team limit",
    ),
    "hds.harness_pdf": (
        "The PNG and the BOM rows of `wireviz.parse()`, the harness (title frame), a paper",
        "The PDF for the cable maker: the picture, the BOM table, a title frame on each page",
    ),
    "hds.drc.print_rules": (
        "The rule context, `plan.json` `pdf_min_text_mm`",
        "Findings and not-checked items of pdf-text-size",
    ),
    "hds.drc.build_rules": ("The rule context", "Findings and not-checked items; the check hash"),
    "hds.drc.context": ("`HarnessView`", "The rule record and the context the rules share"),
    "hds.drc.electrical": ("The rule context", "Findings and not-checked items of the rules"),
    "hds.drc.diagram_rules": (
        "The sidecar harness.implements, the mates, the block diagram of the folder",
        "The findings of interface-tie; the tie problems that blocks verify shares",
    ),
    "hds.drc.library_rules": (
        "The rule context; the connector library folder of `config/library.json`",
        "Findings and not-checked items; what differs from a library entry",
    ),
    "hds.drc.req_rules": (
        "The rule context; the known requirement IDs of `config/requirements.csv`",
        "Findings and not-checked items; the items of a sidecar that name requirement IDs",
    ),
    "hds.drc.numbers": ("Values written in files", "Exact decimal numbers, lengths, AWG sizes"),
    "hds.drc.parts": ("A CSV, TSV, JSON or XLSX parts list", "`config/parts.json`"),
    "hds.drc.release": (
        "`HarnessView`, `DrcReport`",
        "`ReleaseCheck`: the release blockers, as text and JSON (nothing stored)",
    ),
    "hds.drc.report": ("Findings, the waivers of the sidecar", "`DrcReport` as text and JSON"),
    "hds.drc.review_rules": ("The rule context", "Findings and not-checked items of the rules"),
    "hds.drc.rules": ("The rule context", "Findings and not-checked items of the rules"),
    "hds.drc.standard_rules": ("The rule context", "Findings and not-checked items of the rules"),
    "hds.drc.workmanship_rules": (
        "The rule context and the limits of `config/workmanship.json`",
        "Findings and not-checked items of the splice and joint rules",
    ),
    "hds.files": (
        "A file to write or watch; its lock file and autosave copies",
        "Atomic writes with one `.bak`, lock files, content hashes, disk errors in words",
    ),
    "hds.example_copy": (
        "The examples (package data), a folder",
        "The list of the examples; a copy of one with its sidecar and config folder",
    ),
    "hds.give_way": (
        "A call that a worker gives for the long loops over the harnesses of a project",
        "Its call at the start of each harness, device or row of those loops (nothing without one)",
    ),
    "hds.thread_output": (
        "What a thread prints (WireViz prints its warnings)",
        "What it printed inside a block, kept apart from the other threads",
    ),
    "hds.dot_limit": (
        "A Graphviz `dot` call of WireViz (through the `graphviz` package)",
        "Its result within the time limit; else the `dot` process ended and `DotStopped`",
    ),
    "hds.dot_names": (
        "A `dot` command and its folder; the path of the `dot` program",
        "ASCII names for the files whose names Windows would change for `dot`, the outputs under "
        "their real names; the short name of a Graphviz folder; why such a folder cannot draw",
    ),
    "hds.dot_output": (
        "A running `dot` call: its command, what it wrote so far, its CPU time",
        "Whether its drawing is whole and settled, so that `dot` may be ended and the drawing used",
    ),
    "hds.git_author": ("The `.git` files of a folder", "The author name of the last commit"),
    "hds.git_show": (
        "A Git revision and a path; a file",
        "The file of that revision (local `git show`); the commit the file is at",
    ),
    "hds.gui": ("—", "The text shown when Qt is missing"),
    "hds.gui.a11y": ("The widgets of a window", "The accessible names of its controls"),
    "hds.gui.app": ("Command line arguments", "The running Workbench"),
    "hds.gui.appicon": ("The logo (package data)", "The window icon and the logo"),
    "hds.gui.change_register_dialog": (
        "The open harness (its sidecar change register), the version pattern, a Git revision",
        "Design > Change register…: rows added, edited and removed, one undo step each",
    ),
    "hds.gui.yaml_words_note": (
        "The words of the open files that YAML reads as something else (`hds.yaml_words`)",
        "The note on open with the words: Quote them or Not now (OK only for a read-only file)",
    ),
    "hds.gui.carry_dialog": (
        "The plan of a rename that other sidecars follow (`hds.project_rename`)",
        "The question with the list: Change them too or Only here",
    ),
    "hds.gui.import_list_dialog": (
        "The changes of an import of a list (`hds.block_import`)",
        "The window with the changes: Remove what the file does not list, Apply changes or Cancel",
    ),
    "hds.gui.cell_table": ("Rows of text cells, pasted cells", "A table view; edits of cells"),
    "hds.gui.commands": ("Edits of the user", "The document, its undo stack and signals"),
    "hds.gui.dialogs": (
        "Texts, the document, the config folder",
        "The base of the dialogs, the text window, the helpers of the dialogs",
    ),
    "hds.gui.message_box": (
        "The kind, text and buttons of a message or a question",
        "The box, modal to its own window, with the line icon of its kind",
    ),
    "hds.gui.text_view": (
        "A text (About, Getting started), the font and width of the field",
        "The read-only text field of a text window, with its lines as screen readers need them",
    ),
    "hds.gui.add_connector_dialog": (
        "The document, the parts list, the library",
        "A new connector in the document",
    ),
    "hds.gui.check_dialog": (
        "The document, the rule report",
        "The Check window; waivers in the sidecar",
    ),
    "hds.gui.icd_dialog": (
        "The document, an ICD wire list or a KiCad netlist",
        "The differences in the window",
    ),
    "hds.gui.compare_dialog": (
        "The document, another file of the harness and its sidecar",
        "The differences in the window (File > Compare with file…)",
    ),
    "hds.gui.export_dialog": ("The document, the output folder", "Exported files"),
    "hds.gui.pdf_option": (
        "The remembered choice (QSettings)",
        "The tick PDF for print and its paper of the export windows (R91)",
    ),
    "hds.gui.report_dialog": ("A project folder", "The project report (`.ods`)"),
    "hds.gui.retest_dialog": (
        "The harness in the editor, its filled-in plan",
        "The tests to repeat after a change; the retest list (`.ods`)",
    ),
    "hds.gui.project_diff_dialog": (
        "The project folder, a typed or chosen Git revision",
        "What changed in the project since the revision; its export (`.ods`, `.csv`, `.txt`)",
    ),
    "hds.gui.project_export_dialog": (
        "A project folder",
        "The outputs of the ticked harnesses (`hds.project_export`); one summary",
    ),
    "hds.gui.signal_rename_dialog": (
        "A project folder, the open harness, the old and the new name of a signal",
        "Edit > Rename signal…: the places first; the harness files written as one step, the "
        "open harness in one undo step",
    ),
    "hds.gui.project_parts_dialog": (
        "A project folder, the open harness, the parts list of the project",
        "The part numbers in use (Design > Parts of the project…); after the list of changes, "
        "the harness files that use a replaced part (each with its `.bak`), the open harness in "
        "one undo step",
    ),
    "hds.gui.config_dialog": (
        "The config folder, a parts list",
        "Config files, the merged parts list",
    ),
    "hds.gui.config_parts_view": (
        "The result of a parts import, parts.json, the connectors that no family matches",
        "The import summary, the parts library line, the Add MPNs to families window",
    ),
    "hds.gui.config_value_editor": (
        "The value of a key of the config files and its JSON Schema",
        "The value as rows or as JSON, given back to the Config window to set",
    ),
    "hds.gui.part_list_dialog": (
        "parts.json of the config folder",
        "One part added, changed or removed in parts.json, with its source",
    ),
    "hds.gui.edit_dialogs": (
        "The document, the selection, the examples",
        "The New harness, Find, Open example, Connect by signal names and Connect pins windows; "
        "edits",
    ),
    "hds.gui.block_canvas": (
        "The block diagram (`Diagram`), the mouse and the keys",
        "The canvas of the block diagram (the drawing of `blocks export`); the edits it asks for",
    ),
    "hds.gui.block_canvas_items": (
        "A key of the block diagram, the theme",
        "The sizes and keys of the canvas, the screen colours, the text item, a type picture",
    ),
    "hds.gui.block_canvas_base": (
        "The block diagram (`Diagram`), its ports, the highlight, the change marks",
        "The state of the canvas; the diagram drawn, the selection and what it says",
    ),
    "hds.gui.block_canvas_words": (
        "What the canvas of the block diagram shows in words; whether a drawing follows",
        "The accessible description of the canvas, and when a screen reader says it",
    ),
    "hds.gui.block_canvas_view": (
        "The canvas, a point of it, the keys",
        "What lies under a point, zoom and fit, the edits a drag asks for, the walk, the menus",
    ),
    "hds.gui.block_dialogs": (
        "The block diagram, the selected block; a block diagram file to insert a subsystem of",
        "Add copies… and Insert subsystem…: what will be added and the names, before any change",
    ),
    "hds.gui.block_highlight": (
        "The names of `hds.block_highlight`",
        "The highlight of the System tab, worked out without Qt (R57)",
    ),
    "hds.gui.block_fields": (
        "The own fields of a block or interface type (`config/types.json`), the selected item",
        "The field rows of the System tab side panel; Fields… of the Types window (R48)",
    ),
    "hds.gui.harness_fields": (
        "The own fields of the harnesses (`harness_fields` of `config/types.json`)",
        "Fields… of the Types window with Harness kinds chosen (R74)",
    ),
    "hds.gui.block_editor": (
        "`system.blocks.yaml` of a project folder, the layers of the editor",
        "The block diagram editor on the System tab: its widgets, signals and head",
    ),
    "hds.gui.block_editor_base": (
        "The block diagram, the harnesses of its folder",
        "The state of the editor; the head, the selection, the status of the planned links, "
        "the undo steps",
    ),
    "hds.gui.block_editor_head": (
        "The editor: its diagram, highlight, status and undo steps",
        "What the highlight shows and its state line, the line of its picture, the head text",
    ),
    "hds.gui.block_canvas_commands": (
        "The block diagram, the selection, the clipboard, a block diagram file to insert",
        "Diagram edits: add, link, delete, align, copy, cut, paste, lines, bend points",
    ),
    "hds.gui.block_harness_commands": (
        "The block diagram, the harnesses of its folder, the library of its config",
        "Show, open a harness of a link, New harness…, Implement in open harness",
    ),
    "hds.gui.block_port_commands": (
        "The block diagram, the library of its config, the sidecars of its folder, a block "
        "diagram file to insert",
        "The ports of a block: connectors of its library device added, edited, removed; a "
        "rename (and the sidecars that follow); Add copies…, Insert subsystem…",
    ),
    "hds.gui.block_file_commands": (
        "`system.blocks.yaml`, its lock file, `config/types.json`",
        "The diagram read, read again and written at once, with the `.bak` of the file as "
        "opened; Types…; the pictures: SVG, PNG, PDF, the picture on the clipboard",
    ),
    "hds.gui.block_editor_actions": (
        "The block diagram",
        "The actions, the Diagram menu and the toolbar of the editor; the list, Check",
    ),
    "hds.gui.block_multi": (
        "Several selected blocks, links or subsystems of the block diagram",
        "The values they share in the Properties; one change on each of them, one undo step",
    ),
    "hds.gui.block_properties": (
        "The selected item of the block diagram, the types of the project",
        "The Properties at the right of the System tab; each change one undo step",
    ),
    "hds.gui.preferences": (
        "The settings file of the Workbench",
        "The colour scheme, text size and name of the person on this computer",
    ),
    "hds.gui.preferences_dialog": (
        "The preferences, the team standards folder, the row to learn of the start card",
        "Preferences saved and shown at once (Edit > Preferences…)",
    ),
    "hds.gui.standards_dialog": (
        "The standards folder, the config folder of the project",
        "Team standards saved or applied (Design > Team standards…)",
    ),
    "hds.gui.requirements_dialog": (
        "`config/requirements.csv` of the config folder",
        "The Requirements window (Design > Requirements…); the file saved at each change, with "
        "its `.bak`",
    ),
    "hds.gui.types_dialog": (
        "`config/types.json` and the files of a project that use its names",
        "The Types window: added, changed, renamed and removed types, carried through the files",
    ),
    "hds.gui.fill_count": (
        "The harnesses read for the status of the System tab, the config folder",
        "The count of the values to fill in for the head, counted in a worker thread (R157)",
    ),
    "hds.gui.gc_quiet": (
        "The number of harnesses of the open project, the head of its System tab",
        "The objects of a big project out of the passes of Python's cycle collector while it is "
        "open (LAG2-05)",
    ),
    "hds.gui.harness_reading": (
        "The harnesses of a big project folder (`.yml`, `.meta.yaml`) and its block diagram",
        "The harness views and their comparison with the diagram, read in a worker thread when "
        "the project opens (LAG2-01)",
    ),
    "hds.gui.plan_reading": (
        "The harnesses read for the status of the System tab, their plans (`.ods`), the config "
        "folder",
        "The written test results of the plans for the head, read in a worker thread when there "
        "are many (LAG-04)",
    ),
    "hds.gui.device_pins_window": (
        "The pins of a device (`hds.device_pins`), read again when it shows",
        "Pins of OBC…: a filtered list; Enter opens the harness with the wire selected",
    ),
    "hds.gui.link_pins_window": (
        "The pins of a link (`hds.link_pins`), read again when it shows",
        "Pins of IF-5…: per model, a filtered list; Enter opens the harness with the wire selected",
    ),
    "hds.gui.block_drawing_job": (
        "The block diagram, the status of its links, the change marks and the boundary shown",
        "The drawing of a slow block diagram, made in a worker thread while the window answers "
        "(LAG-01, LAG-10)",
    ),
    "hds.gui.proposal_dialog": (
        "The block diagram, the facts of its folder (`hds.proposal.read_facts`), the person's "
        "goals and changes",
        "Propose harnesses…: the proposal worked out in a worker thread, Compare…, the rows "
        "to create",
    ),
    "hds.gui.link_check_job": (
        "The block diagram and the read-only harness views of the folder",
        "The check behind Pins of a link, made in a worker thread after a saved harness (CHKH-11)",
    ),
    "hds.gui.device_window": (
        "A connector library folder, `config/library.json`, a device table (CSV, `.ods`), a KiCad "
        "netlist, the document",
        "The devices window; added device connectors; library device files (imported, removed, "
        "saved from harness connectors)",
    ),
    "hds.gui.device_window_base": (
        "A connector library folder, a device name",
        "The columns of a connector and a pin, the replace question, the connector tree",
    ),
    "hds.gui.new_device_dialog": (
        "A device of the library, the device file on the disk",
        "The window of a whole device: its connectors and pins; the device file (new or edited)",
    ),
    "hds.gui.kicad_import_dialog": (
        "A KiCad netlist, `config/library.json`",
        "The KiCad import window; the ticked connectors written as a device",
    ),
    "hds.gui.graphviz_check": ("The PATH", "Whether Graphviz `dot` is installed"),
    "hds.gui.harness_canvas": ("The document", "The Harness tab; edits of the user"),
    "hds.gui.harness_canvas_items": (
        "A connector, a wire, a cable of the document",
        "The items of the canvas: blocks, pin dots and fields, wires, cable tags",
    ),
    "hds.gui.harness_canvas_base": (
        "The document",
        "The state of the canvas; the routes of the wires, the cable tags",
    ),
    "hds.gui.harness_canvas_sync": (
        "The document, its changes",
        "The view of the canvas; the blocks and wires built and kept in sync",
    ),
    "hds.gui.harness_arrange": (
        "The document in the editor, the size of each block",
        "The place of each block of the Harness tab: near end left, joints middle, far end right",
    ),
    "hds.gui.empty_cables": (
        "The cables that moved wires left, the document",
        "The question whether to remove a cable left without wires; its removal in one undo step",
    ),
    "hds.gui.icons": ("The theme", "Icons"),
    "hds.gui.inspector": ("The selection, the document", "The panel on the right; edits"),
    "hds.gui.inspector_fields": (
        "A key of the selection, a typed value, the document",
        "The field of each key with its choices and tip; a value written to the sidecar or `.yml`",
    ),
    "hds.gui.inspector_widgets": (
        "A text, the width of the panel",
        "Notes as tall as their text, buttons and choices cut with an ellipsis, a cell choice",
    ),
    "hds.gui.inspector_base": (
        "The selection, the document",
        "The state of the panel on the right; the values shown, the edits taken",
    ),
    "hds.gui.inspector_sections": (
        "The selection, the document",
        "The fields, tables and buttons of the panel on the right",
    ),
    "hds.gui.lookup": (
        "The document",
        "Found items, the items of a finding, filter choices, signal matches",
    ),
    "hds.gui.recent": ("The settings of the Workbench", "The list of recent files and the pins"),
    "hds.manual": (
        "The Markdown pages of the manual in the package (`hds/help/`, copies of `docs/`)",
        "The chapters, their sections and anchors, search hits, where a link goes",
    ),
    "hds.gui.manual_window": (
        "The pages of `hds.manual`, the tab or window where F1 was pressed",
        "Help > User manual: the contents, the search and the page; a copied web address",
    ),
    "hds.gui.menu_search": (
        "The letters typed in an open menu",
        "The entry that starts with them made active (not run, no submenu opened)",
    ),
    "hds.gui.start_card": (
        "The recent and pinned files, their dates on the disk, the kept work, the examples, "
        "the config folder, library and block diagram of the folder of the selected file",
        "The home screen on the empty Harness tab: the rows that open the last work",
    ),
    "hds.gui.crash_copies": (
        "The open harness, its autosave copy and the record of the file state it was made from",
        "The copy of unsaved work (next to the file or in the settings folder); the offer of a "
        "copy at open, which says when the file is newer",
    ),
    "hds.gui.untitled": (
        "The document of a harness without a file name",
        "Its autosave copy in the settings folder; the kept copies the start card offers",
    ),
    "hds.gui.strings": ("—", "Every text that the Workbench shows"),
    "hds.gui.library_window": (
        "A connector library folder, the document, the selection",
        "The library window; added connectors; library entries",
    ),
    "hds.gui.metadata": (
        "The document, the HTML templates of WireViz",
        "The WireViz metadata of the `.yml`, edited",
    ),
    "hds.gui.main_window": (
        "The document, the layers of the window",
        "The window: its widgets, signals, title, status bar and tabs",
    ),
    "hds.gui.window_base": (
        "The document",
        "The state of the window; messages, errors, the Show box, the registry of its windows",
    ),
    "hds.gui.file_commands": (
        "Harness files, lock files, autosave copies, the config folder",
        "New, Open, Save, Save As, Close; the parts and roles of the config",
    ),
    "hds.gui.project_commands": (
        "The project folder, its block diagram, the examples",
        "The System tab of a folder; a new harness from links; an example copy",
    ),
    "hds.gui.edit_commands": (
        "The document, the selection, the clipboard",
        "Harness edits: add, copy, cut, paste, group, delete, connect, undo, zoom",
    ),
    "hds.gui.dialog_commands": (
        "The document, the config folder",
        "The windows of the menus: Check, Find, Export, Config, Types, Library, About",
    ),
    "hds.gui.window_actions": (
        "The commands of the window layers",
        "The actions, the menus, the toolbar and its fit to the width",
    ),
    "hds.gui.pin_matrix_tab": ("The document", "The Pin matrix tab: the quick review table"),
    "hds.gui.system_tab": (
        "The block diagram and the harnesses of the project folder",
        "The System tab: the block diagram as the canvas of the harness work",
    ),
    "hds.gui.overview_view": (
        "The document in the editor (through the adapter), the config folder, the selection",
        "The connection overview on the Harness tab; the wires or connector selected by a click",
    ),
    "hds.gui.pin_face_view": (
        "The document (the sidecar rows, subtype, signals, roles, wires), the selection",
        "The pin face of a connector in the Inspector; a pin selection",
    ),
    "hds.gui.pin_table": (
        "The document, pasted cells",
        "The pin table of a connector (Inspector and window); edits",
    ),
    "hds.gui.preview_pane": ("The document", "The Preview tab: the SVG of `wireviz.parse()`"),
    "hds.gui.command_search": (
        "The menus of the window",
        "Help > Find command…: the commands found by name; the one chosen runs",
    ),
    "hds.gui.library_offer": (
        "A library folder chosen in Devices or Connector library, the config folder of the project",
        "One question, then library.folder in library.json of the project (WALK-04)",
    ),
    "hds.gui.go_to": (
        "The harnesses, block diagram and requirements of the project folder",
        "Edit > Go to…: an item found by name; Enter opens it or shows it on the System tab",
    ),
    "hds.gui.go_to_warm": (
        "The pins and harnesses of a big project folder, once the System tab read them",
        "Nothing shown: Go to… ready in a worker while the window is not used",
    ),
    "hds.gui.status_fields": (
        "The selection, the mode and the zoom of the tab that shows",
        "The permanent fields of the status bar",
    ),
    "hds.gui.tool_import_gui": (
        "A harness file, templates and library folders of the tool format",
        "File > Import: a new unsaved harness, library entries, the notes",
    ),
    "hds.gui.theme": ("The colour scheme of the system", "The look of the Workbench"),
    "hds.gui.theme.fonts": ("The bundled fonts (package data)", "The font families"),
    "hds.gui.theme.manager": ("The colour scheme of the system", "The applied theme"),
    "hds.gui.theme.palette": ("The tokens", "`QPalette`"),
    "hds.gui.theme.qss": ("The tokens", "The style sheet"),
    "hds.gui.theme.style": ("The palette", "The widget style"),
    "hds.gui.theme.tokens": ("—", "Colours, type sizes, gaps and radii"),
    "hds.gui.theme.vision": ("Two colours", "Their distance in simulated colour blindness"),
    "hds.gui.wires_table": ("The document, pasted rows", "The Wires tab; edits; copied rows"),
    "hds.gui.wheel_guard": (
        "A mouse wheel event over a drop-down, number field or slider",
        "The event handed to the panel under it (it scrolls); the value unchanged",
    ),
    "hds.gui.window_header": (
        "The title, one sentence and the rest of the notes of a window; the version",
        "The header of a window with How this works (F1); the head of About",
    ),
    "hds.library": (
        "A library folder of WireViz `.yml` entries and their sidecars; a document; a device "
        "table (CSV, `.ods`); a KiCad netlist",
        "Library entries; a connector added to a document; a new entry file and sidecar",
    ),
    "hds.library.reading": (
        "A library folder of WireViz `.yml` entries and their sidecars; a document",
        "Library entries and devices; search hits; the drift of a connector from its entry",
    ),
    "hds.library.writing": (
        "Library entries; a document",
        "A connector or cable added or updated in a document; a new entry file and sidecar",
    ),
    "hds.library.device_data": (
        "A library folder; a document",
        "Device connectors with their pin data; device files and their ports",
    ),
    "hds.library.device_import": (
        "A device table (CSV, `.ods`); a KiCad netlist",
        "Device connectors; a new device file and sidecar",
    ),
    "hds.meta": ("`<harness>.meta.yaml`", "`Meta`, and the sidecar as text"),
    "hds.meta.base": (
        "A value of the sidecar",
        "`MetaError`, the words of the sidecar, a checked value, the JSON schema of a value",
    ),
    "hds.meta.records": (
        "The mapping of the harness, a connector, a pin, a wire or an accessory",
        "`HarnessMeta`, `ConnectorMeta`, `PinMeta`, `WireMeta`, `AccessoryMeta`",
    ),
    "hds.meta.changes": (
        "The lists `waivers` and `changes` of the sidecar",
        "`Waiver`, `Change` (the change register), the order of its versions",
    ),
    "hds.meta.document": (
        "The mapping of a whole sidecar; a harness path",
        "`Meta`, the path of its sidecar, the sidecar as text",
    ),
    "hds.meta.loading": (
        "`<harness>.meta.yaml`, a YAML text, the harness",
        "The strict YAML data, `Meta` of a harness, the line of a key, the keys checked",
    ),
    "hds.ods": ("`HarnessView`", "The harness plan and its check"),
    "hds.ods.fit": ("A text, a column width", "The lines of a wrapped cell, the row height"),
    "hds.ods.odf": ("Sheets of cells", "An `.ods` file"),
    "hds.ods.layout53": ("`HarnessView`", "The sheets of the 5.3 layout of the plan"),
    "hds.ods.layout53.base": (
        "`HarnessView`",
        "The words, columns, styles, legend of the 5.3 sheets; moved formulas, scales, revisions",
    ),
    "hds.ods.layout53.connector_sheets": (
        "`HarnessView`",
        "The box connectors, the two ends, the `CON_` sheets and the connector data",
    ),
    "hds.ods.layout53.sheet_frame": (
        "`HarnessView`",
        "The frame of the harness sheet: title, widths, lead and part tables, sums, reference",
    ),
    "hds.ods.layout53.harness_sheet": (
        "`HarnessView`",
        "The harness sheet: its pin rows and blocks",
    ),
    "hds.ods.layout53.cover_notes": (
        "`HarnessView`",
        "The sheets Cover, Change_Register and Notes, and all front sheets in order",
    ),
    "hds.ods.plan": ("`HarnessView`, its `DrcReport`", "The harness plan (`.ods`)"),
    "hds.ods.plan.base": (
        "`HarnessView`",
        "The words, columns and styles of the plan; cells, leads, open ends, row heights, breaks",
    ),
    "hds.ods.plan.wire_rows": (
        "`HarnessView`",
        "The connector label and heading; the rows of Production and Cut list",
    ),
    "hds.ods.plan.part_sheets": (
        "`HarnessView`",
        "The rows of Pin matrix, BOM, Budget, Pinout and Labels",
    ),
    "hds.ods.plan.labels_list": (
        "`HarnessView`",
        "The label list for a label printer (`.labels.csv`) from the rows of Labels",
    ),
    "hds.ods.plan.net_sheets": (
        "`HarnessView`",
        "The nets; the rows of Test, Requirements and Workmanship",
    ),
    "hds.ods.plan.workbook": (
        "`HarnessView`, its `DrcReport`",
        "Review, Start here, Provenance and the whole plan (`.ods`)",
    ),
    "hds.ods.carry": (
        "`HarnessView`, its filled-in plan (`.ods`), the provenance of the last export",
        "The typed cells that the plan written again carries over, and those it does not",
    ),
    "hds.ods.results": (
        "`HarnessView`, its filled-in plan (`.ods`, sheet *Test*)",
        "The written test results (`12 of 40 written`) or why they are not counted",
    ),
    "hds.ods.retest": (
        "`HarnessView`, its filled-in plan (`.ods`, sheet *Test*); a project folder",
        "The new, changed, gone and unchanged tests; the retest list (`.ods`); per harness",
    ),
    "hds.ods.table": ("A heading and rows of text", "One `.ods` sheet of the table"),
    "hds.ods.verify": ("An `.ods` file, `HarnessView`, its `DrcReport`", "The list of differences"),
    "hds.ods.verify.base": (
        "`HarnessView`",
        "The words, sheets and columns of the plan; a wire, its ends and lengths worked out again",
    ),
    "hds.ods.verify.wire_sheets": (
        "`HarnessView`",
        "The rows of Production, Pin matrix, Cut list, BOM, Budget, Pinout and Labels",
    ),
    "hds.ods.verify.other_sheets": (
        "`HarnessView`, its `DrcReport`",
        "The rows of Test, Start here, Requirements, Workmanship and the provenance",
    ),
    "hds.ods.verify.reading": (
        "An `.ods` file, `HarnessView`",
        "What the plan must hold; its package, manifest and tables read again",
    ),
    "hds.ods.verify.checking": (
        "An `.ods` file, `HarnessView`, its `DrcReport`",
        "The list of differences",
    ),
    "hds.ods.verify53": ("`HarnessView`", "What the sheets of the 5.3 layout must hold"),
    "hds.ods.verify53.base": (
        "`HarnessView`",
        "The words, places and legend of the 5.3 sheets stated again; `Expect`",
    ),
    "hds.ods.verify53.ends_and_labels": (
        "`HarnessView`",
        "The `CON_` sheets, joined wires, two ends and connector label worked out again",
    ),
    "hds.ods.verify53.harness_rows": ("`HarnessView`", "What the harness sheet must hold"),
    "hds.ods.verify53.cover_notes": (
        "`HarnessView`",
        "What Cover, Change_Register and Notes must hold, and all front sheets in order",
    ),
    "hds.provenance": (
        "`HarnessView`, its input files; the outputs of an export",
        "The stamp (versions, input hashes), `<stem>.provenance.json`, the list of stale outputs",
    ),
    "hds.pin_rows": (
        "The rows of a connector face, as text",
        "`RowLayout`; the place of two pins on the face",
    ),
    "hds.pin_face": (
        "`RowLayout`, the side (pin face, socket face, wire side) and the insert; pin roles and "
        "signals",
        "The place of each pin on the face picture; the colour group of each pin",
    ),
    "hds.pins": ("Pins as a person types them", "A list of pin names"),
    "hds.pin_words": (
        "A direction word or a column heading of a team's pin table; `direction_words` and "
        "`pin_columns` of `config/naming.json`",
        "The direction and role of the word, the note that keeps it; the column of the heading",
    ),
    "hds.signal_names": (
        "Two signal names; the line ends, endings and prefixes of `config/naming.json`",
        "Whether they are the same line or the two ends of one line; a hint for `naming.json`",
    ),
    "hds.reqs": (
        "`config/requirements.csv`: the requirement IDs and titles of the project",
        "`KnownRequirements`",
    ),
    "hds.schema": (
        "The field checks of the sidecar, the keys and checks of the config files, the keys of "
        "the block diagram",
        "JSON Schemas of the sidecar, the config files and the block diagram; a VS Code settings "
        "fragment",
    ),
    "hds.pdf_fonts": (
        "A text and a font size; the texts that the pages of a PDF show",
        "Its width in Inter or Inter SemiBold; the text as a PDF string; the embedded subset "
        "fonts of the PDF (font, descriptor, font file, ToUnicode, CIDToGIDMap)",
    ),
    "hds.truetype": (
        "A TrueType font file that the package ships (`src/hds/fonts/`)",
        "Its glyphs, widths and metrics; a subset font file with only the glyphs asked for",
    ),
    "hds.sexpr": ("S-expression text (a KiCad netlist)", "A tree of atoms and lists with lines"),
    "hds.odf_read": (
        "An `.ods` file (a device table, a wire list, an ICD), read safely",
        "The text rows of its first sheet with their row numbers",
    ),
    "hds.tool_import": (
        "A harness file and the templates files of the tool format (YAML with pinlevel and "
        "pinfunction, parts through anchors)",
        "A pure WireViz document with its sidecar and notes; library entries; copied pictures",
    ),
    "hds.tool_import.reading": (
        "A harness file and the templates files of the tool format",
        "The YAML data with the templates resolved; the templates found",
    ),
    "hds.tool_import.building": (
        "The YAML data of a harness of the tool format",
        "A pure WireViz document with its sidecar and notes; copied pictures",
    ),
    "hds.tool_import.reimport_merge": (
        "The old harness and sidecar; the imported document",
        "The merged sidecar and the list of the changes",
    ),
    "hds.tool_import.batch": (
        "Harness files and folders of the tool format",
        "One output harness per file, with its notes or its problem",
    ),
    "hds.tool_import.templates": (
        "The templates files of the tool format",
        "Library entry files with their sidecars and pictures",
    ),
    "hds.wires_io": ("CSV, TSV, XLSX or pasted text; a document", "Wire rows; a CSV or TSV file"),
    "hds.verify_icd": (
        "`HarnessView`, an ICD wire list (CSV, TSV, XLSX) or a KiCad netlist",
        "The missing, extra, crossed, miswired and duplicated wires and other signal names",
    ),
    "hds.inline": (
        "The `HarnessView`s of a folder (sidecar `mates_harness`, `mates_connector`)",
        "The matched inline pairs between harnesses and the `inline-pair` findings",
    ),
    "hds.connection_list": (
        "A folder of `.yml` files and their sidecars (`HarnessView`)",
        "The box pins that the harnesses reach and the pins two of them claim; TSV, CSV, `.ods`",
    ),
    "hds.mate_sheet": (
        "The connection list and the nets of a folder (`ProjectNets`, matched inline pairs)",
        "The sheets Mate (safe-to-mate, Expected `to fill in`) and Chain test (across harnesses)",
    ),
    "hds.free_pins": (
        "The connection list of a folder, the pin lists of the library devices, the blocks",
        "The free pins of each box connector (spare, not connected, not known): `.ods`, JSON",
    ),
    "hds.signal_rows": (
        "The nets of the harnesses of a folder (`ProjectNets`, matched inline pairs)",
        "Every wire that carries a signal, with its harness, kind and both ends; TSV, JSON",
    ),
    "hds.part_uses": (
        "A folder of `.yml` files (`HarnessView`, WireViz's BOM rows) and their sidecars",
        "Every item that holds a part, with its harness and the part numbers it is found by; "
        "TSV, JSON",
    ),
    "hds.device_pins": (
        "The connection list of a folder, its free pins and the pin lists of the library",
        "Every pin of a device: harness, wire, far end, or free (the window Pins of OBC…)",
    ),
    "hds.open_values": (
        "A folder of `.yml` files, their sidecars, the config folder",
        "The plan cells that read `to fill in` and the rules not checked for a missing value, "
        "per harness, with where each is filled in: text, JSON, `.ods`, CSV",
    ),
    "hds.project_parts": (
        "A folder of `.yml` files (`HarnessView`, WireViz's BOM rows), `config/parts.json`",
        "The parts list per part number (qty, unit, harnesses, Generic): `.ods`, CSV, JSON",
    ),
    "hds.signal_rename": (
        "A folder of `.yml` files and sidecars, `config/` and the library, a signal name and its "
        "new name",
        "The places per harness, case twins, clashes and what else names it; every changed "
        "harness written as one step with its `.bak`",
    ),
    "hds.part_replace": (
        "A folder of `.yml` files and sidecars, `config/parts.json`, a part number and its "
        "replacement",
        "The changes per harness; each changed harness written once with its `.bak`",
    ),
    "hds.trace": (
        "A folder of `.yml` files and their sidecars (`HarnessView`), `config/requirements.csv`",
        "The requirement trace matrix (requirement, title, harness, item): `.ods`, TSV, CSV",
    ),
    "hds.interfaces": (
        "A folder of `.yml` files and their sidecars (`HarnessView`)",
        "Device-to-device interfaces and the box pins (pin data, ICD, far ends); `.ods`, JSON",
    ),
    "hds.interface_changes": (
        "A folder of `.yml` files and a Git revision (local `git show`)",
        "Interfaces and box pins added, removed or changed since the revision; text, `.ods`",
    ),
    "hds.project_diff": (
        "A folder of `.yml` files, their sidecars, `system.blocks.yaml` and a Git revision "
        "(local `git show`)",
        "Harnesses added, removed, renamed or changed with their diffs, the block diagram "
        "changes, the change register rows added; text, JSON, `.ods`, CSV",
    ),
    "hds.project_export": (
        "A folder of `.yml` files, their sidecars, the config folder, the provenance files",
        "Which harnesses need an export and why; each one exported by `hds.export`; one line each",
    ),
    "hds.project_status": (
        "A folder of `.yml` files, their sidecars, the config folder, the provenance files",
        "Per harness: errors, warnings, not checked, blockers, outputs; text, JSON, `.ods`, CSV",
    ),
    "hds.project_report": (
        "A folder of `.yml` files, their sidecars, the config folder, `system.blocks.yaml`",
        "The project report: status, interfaces, devices, connections, trace, diagram; `.ods`",
    ),
    "hds.pin_matrix": (
        "`HarnessView`",
        "The rows of the Pin matrix as text (the quick review table of the Workbench)",
    ),
    "hds.yaml_writer": (
        "A `.yml` file and its sidecar; edits",
        "Pure WireViz YAML and the sidecar, written deterministically",
    ),
    "hds.yaml_writer.values": (
        "WireViz data, colours, gauges, lengths, names, pictures",
        "The normal form, the checks of the values, the YAML text, `DocError`",
    ),
    "hds.yaml_writer.document": (
        "A `.yml` and its sidecar",
        "The document read, checked and written; its connectors, cables and wires",
    ),
    "hds.yaml_writer.wires": ("The document", "Wire, cable, shield and grouping edits"),
    "hds.yaml_writer.connectors": (
        "The document, clipboard items",
        "Connector, pin, splice, joint, accessory and paste edits",
    ),
}


# ---- the code ------------------------------------------------------------------------------------


def module_name(path: Path) -> str:
    parts = list(path.relative_to(SRC).with_suffix("").parts)
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def _package(path: Path) -> str:
    name = module_name(path)
    return name if path.name == "__init__.py" else name.rpartition(".")[0]


def is_module(mod: str) -> bool:
    """True for a module or package of `src/` (hds or wireviz), and for any other module."""
    parts = mod.split(".")
    if parts[0] not in ("hds", "wireviz"):
        return True
    base = SRC.joinpath(*parts)
    return base.with_suffix(".py").is_file() or (base / "__init__.py").is_file()


_MODULE_TEXT = re.compile(r"(?:hds|wireviz|PySide6)(?:\.\w+)+")


def imports(path: Path) -> set[str]:
    """Every module that `path` imports: plain and relative imports, each imported name that is
    a module, and each text that names a module of hds, WireViz or Qt (the names given to
    importlib.import_module(), also through a variable)."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    out: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            out |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = _package(path).split(".")
                base = base[: len(base) - node.level + 1]
                module = ".".join([*base, *([node.module] if node.module else [])])
            else:
                module = node.module or ""
            # `from x import sub` imports the module x.sub; `from x import name` imports x
            names = {f"{module}.{a.name}" for a in node.names}
            subs = {n for n in names if n.split(".")[0] in ("hds", "wireviz") and is_module(n)}
            out |= subs
            if subs != names:
                out.add(module)
        elif (
            isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and _MODULE_TEXT.fullmatch(node.value)
            and is_module(node.value)
        ):
            out.add(node.value)
    return out


def modules() -> dict[str, Path]:
    """Each module of hds, by name, sorted."""
    return {module_name(p): p for p in sorted(HDS.rglob("*.py"), key=module_name)}


def entry(name: str) -> str:
    """The entry of LAYERS that holds the module `name`."""
    for _, members in LAYERS:
        for m in members:
            if m != "hds" and (name == m or name.startswith(m + ".")):
                return m
    return "hds"


def layer(name: str) -> int:
    top = entry(name)
    return next(n for n, (_, members) in enumerate(LAYERS) if top in members)


def purpose(path: Path) -> str:
    """The first sentence of the docstring of a module."""
    doc = ast.get_docstring(ast.parse(path.read_text(encoding="utf-8"))) or ""
    para = " ".join(doc.split("\n\n", 1)[0].split())
    m = re.match(r"(.+?\.)(\s|$)", para)
    text = m.group(1) if m else para
    return text[:-1] + "." if text.endswith(":") else text


# ---- the trace -----------------------------------------------------------------------------------


def trace_rows() -> list[dict[str, str]]:
    with TRACE.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def split(cell: str) -> list[str]:
    return [x.strip() for x in cell.split(";") if x.strip()]


def components_of(code: str) -> str:
    """The module of hds that a file of the column `code` names, or the path itself (a folder, or
    a file outside `src/hds`)."""
    path = ROOT / code
    if path.is_file() and path.suffix == ".py" and path.is_relative_to(HDS):
        return module_name(path)
    return code


def _cell(text: str) -> str:
    return text.replace("|", "\\|")


def render() -> str:
    mods = modules()
    rows = trace_rows()
    reqs: dict[str, list[str]] = {n: [] for n in mods}
    trace: list[tuple[str, list[str]]] = []
    for r in rows:
        comps: list[str] = []
        for code in split(r["code"]):
            c = components_of(code)
            if c not in comps:
                comps.append(c)
            if c in reqs and r["id"] not in reqs[c]:
                reqs[c].append(r["id"])
        trace.append((r["id"], comps))
    lines = [
        "# Components",
        "",
        "This page lists each module of Harness Design Studio (`src/hds`): its layer, its "
        "purpose, its inputs and outputs, the modules it imports and the requirements that "
        "name it. `tools/components.py` makes this page from the code and from "
        "[the requirement trace](TRACEABILITY.md). Do not edit the page by hand: change the "
        "code or the trace, then type `python tools/components.py`. A test fails when the page "
        "is not current.",
        "",
        "## Contents",
        "",
        "- [The layers](#the-layers)",
        "- [The modules](#the-modules)",
        "- [Requirements and components](#requirements-and-components)",
        "",
        "## The layers",
        "",
        "A module imports only from its own layer entry and from lower layers. "
        "`tests/test_architecture.py` checks this. WireViz (`src/wireviz`) is below all layers. "
        "The command line may read the package `hds.gui` (a text, and the Workbench when the "
        "command `gui` starts it).",
        "",
        "| Layer | Name | Modules |",
        "| --- | --- | --- |",
    ]
    for n, (lname, members) in enumerate(LAYERS):
        lines.append(f"| {n} | {lname} | {', '.join(f'`{m}`' for m in members)} |")
    lines += [
        "",
        "## The modules",
        "",
        "The column *Imports* lists the modules of hds and of WireViz that the module imports.",
        "",
        "| Module | Layer | Purpose | Inputs | Outputs | Imports | Requirements |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for name, path in mods.items():
        inp, outp = IO.get(name, ("?", "?"))
        deps = sorted(
            m
            for m in imports(path)
            if m.split(".")[0] in ("hds", "wireviz") and is_module(m) and m != name
        )
        cells = [
            f"`{name}`",
            str(layer(name)),
            _cell(purpose(path)),
            _cell(inp),
            _cell(outp),
            ", ".join(f"`{d}`" for d in deps) or "—",
            ", ".join(reqs[name]) or "—",
        ]
        lines.append("| " + " | ".join(cells) + " |")
    lines += [
        "",
        "## Requirements and components",
        "",
        "Each requirement of [the trace](traceability.csv) and the components that its column "
        "*code* names: a module of hds, or a folder or file of the repository.",
        "",
        "| Requirement | Components |",
        "| --- | --- |",
    ]
    for rid, comps in trace:
        lines.append(f"| {rid} | {', '.join(f'`{c}`' for c in comps) or '—'} |")
    return "\n".join(lines) + "\n"


REQ_MAP = ROOT / "docs" / "requirements_5.3_map.csv"
REQ_PAGE = ROOT / "docs" / "REQUIREMENTS_5.3.md"
_COUNT_ROW = re.compile(r"^\| `([a-z-]+)` \| \d+ \|", re.M)
_TOTAL_ROW = re.compile(r"^\| Total \| \d+ \|", re.M)


def render_counts(page: str, map_text: str) -> str:
    """The requirements page `page` with its counts table made from the map (CSV text)."""
    rows = list(csv.DictReader(map_text.splitlines()))
    counts: dict[str, int] = {}
    for r in rows:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    listed = set(_COUNT_ROW.findall(page))
    missing = sorted(set(counts) - listed)
    if missing:
        raise SystemExit(f"{REQ_PAGE.name}: no row in the counts table for {missing}")

    def row(m: re.Match[str]) -> str:
        return f"| `{m.group(1)}` | {counts.get(m.group(1), 0)} |"

    page = _COUNT_ROW.sub(row, page)
    return _TOTAL_ROW.sub(f"| Total | {len(rows)} |", page)


def _pages() -> list[tuple[Path, str]]:
    """Each generated page and its current text."""
    req = REQ_PAGE.read_text(encoding="utf-8")
    counts = render_counts(req, REQ_MAP.read_text(encoding="utf-8"))
    return [(PAGE, render()), (REQ_PAGE, counts)]


# ---- the pages of the user manual inside the program (roadmap R75) -------------------------
HELP = HDS / "help"
MANUAL = HDS / "manual.py"
_PICTURE = re.compile(r"!\[[^\]]*\]\(\s*<?([^)\s>]+)")


def help_chapters() -> list[str]:
    """The file names of `CHAPTERS` in src/hds/manual.py (read as source: no hds import)."""
    tree = ast.parse(MANUAL.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.AnnAssign)
            and node.value is not None
            and getattr(node.target, "id", "") == "CHAPTERS"
        ):
            calls = [c for c in ast.walk(node.value) if isinstance(c, ast.Call)]
            return [
                c.args[0].value
                for c in calls
                if c.args
                and isinstance(c.args[0], ast.Constant)
                and isinstance(c.args[0].value, str)
            ]
    raise SystemExit("src/hds/manual.py has no CHAPTERS")


def help_pictures(markdown: str) -> list[str]:
    """The local pictures (`images/x.png`) that a page shows, once each, outside code blocks."""
    out: list[str] = []
    fence = False
    for line in markdown.splitlines():
        if re.match(r"^\s{0,3}(```|~~~)", line):
            fence = not fence
            continue
        for m in [] if fence else _PICTURE.finditer(line):
            src = m.group(1)
            if not re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", src) and src not in out:
                out.append(src)
    return out


def help_files() -> tuple[list[tuple[Path, str]], list[tuple[Path, bytes]]]:
    """The pages of src/hds/help/ (path, text) and its pictures (path, bytes), from docs/."""
    docs = ROOT / "docs"
    pages: list[tuple[Path, str]] = []
    pictures: list[tuple[Path, bytes]] = []
    for name in help_chapters():
        text = (docs / name).read_text(encoding="utf-8")
        pages.append((HELP / name, text))
        for src in help_pictures(text):
            pic = HELP / src
            if all(p != pic for p, _ in pictures):
                pictures.append((pic, (docs / src).read_bytes()))
    return pages, pictures


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    ap.add_argument("--check", action="store_true", help="only check that the pages are current")
    args = ap.parse_args(argv)
    stale = []
    help_pages, help_pics = help_files()
    for page, text in _pages() + help_pages:
        if page.is_file() and page.read_text(encoding="utf-8") == text:
            continue
        if args.check:
            stale.append(page)
            print(f"{page.relative_to(ROOT)} is not current: type python tools/components.py")
        else:
            page.parent.mkdir(parents=True, exist_ok=True)
            page.write_text(text, encoding="utf-8", newline="\n")
            print(f"wrote {page.relative_to(ROOT)}")
    for pic, data in help_pics:
        if pic.is_file() and pic.read_bytes() == data:
            continue
        if args.check:
            stale.append(pic)
            print(f"{pic.relative_to(ROOT)} is not current: type python tools/components.py")
        else:
            pic.parent.mkdir(parents=True, exist_ok=True)
            pic.write_bytes(data)
            print(f"wrote {pic.relative_to(ROOT)}")
    wanted = {p for p, _ in help_pages} | {p for p, _ in help_pics}
    for old in sorted(p for p in HELP.rglob("*") if p.is_file() and p not in wanted):
        if args.check:
            stale.append(old)
            print(
                f"{old.relative_to(ROOT)} is no page of the manual: type python tools/components.py"
            )
        else:
            old.unlink()
            print(f"removed {old.relative_to(ROOT)}")
    return 1 if stale else 0


if __name__ == "__main__":
    sys.exit(main())
