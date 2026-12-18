# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Import the harness files and the part templates of a team's own WireViz tool into pure
WireViz with the sidecar, and into the connector library.

The tool format is WireViz YAML with two more keys on a connector, `pinlevel` and `pinfunction`
(one value for each pin, in the order of the pins, as `pinlabels`). A part can come from a
template: `<<: *name` merges the part `&name` of a templates file of the tool into the part.
A templates file is `<section>: [- &name {...}, ...]` (sections `connectors`, `devices`,
`splices`, `ferrules`, `cables`). The tool puts the text of its templates files in front of
the harness file, so that YAML resolves the anchors; this module does the same with the
templates files (or the templates folder) that the person gives, or that `find_templates`
finds next to the harness. Without them an anchor is not found: that is an error that names
the anchor, because a part is never guessed. Only when the person asks (`without_templates`)
such a part is imported with what the harness file says of it: the pins or wires that its
connections use, and a WireViz note that its template was not found (`_fill_stand_ins`).

What the import makes of a harness (`import_tool_harness`):
- `pinlevel` -> the sidecar pin `level`, `pinfunction` -> the sidecar pin `function`, by
  position, as the tool reads them; `pinlabels` stay (WireViz). The placeholders of the tool
  (`PLACEHOLDERS`: '', '-', '/', 'NC', ...) are not data: they are not written, and the notes
  list the pins that have them.
- A key that upstream WireViz does not know is not written; the notes name it.
- The picture of a part (`image.src`, relative to the harness or to the templates folder) is
  kept with the same relative path; `ToolHarnessDoc.save` copies it next to the output file.
  A path that leaves its folder, or a picture that is not there, is not written (a note).
- A text with an HTML link (`<a href=...>`) stays as it is; a note says that it holds a link.
  hds never opens it.
- A name that WireViz keeps but that hds or Graphviz cannot hold (`:`, `.`, `<`, `>`, `&`,
  spaces at the ends, a leading `__`, an arrow) gets a new name; the connections follow.
- `metadata.company` with HTML: WireViz writes the field into the title block of its HTML
  page as it is, and the tool puts a picture tag of the company logo there. The logo stays as
  a local picture: a new `<img>` tag with only its path, size and text, the path inside the
  folder of the harness (`logo/<name>` for a path that leaves it), and the save copies the
  picture next to the `.yml` (a note; a logo that is not found keeps its path, with a note to
  put the picture there). A link (`http:`, `data:`, ...) or a file that is no picture is not
  kept: hds opens no link. Other HTML loses its tags; only its text stays.
- A cable `length` of 0 is the empty value of the tool: it is not written. A length without a
  unit is written only when the person gives its unit (`length_unit`, `m` or `mm`): then the unit
  is written into the `.yml` (`length_unit`), with a note. Without it the length is not written
  (WireViz would read it in metres, a BOM 1000 times too long for a length meant in mm), with a
  note that names the value: the rule `length-missing` then reports the cable at each Check
  until the length is typed with its unit (HF3-05). No unit is guessed (rule 5). A gauge
  without a unit is not written, with a note: `24` may mean 24 AWG or 24 mm2, and hds does not
  guess (AUD-04).

An import over a harness that is there (`reimport`, R67): the import makes only the pin `level`
and `function` of the sidecar; every other key of the old sidecar (links, mates, requirement IDs,
check records, library links, waivers, layout) stays (`merge_sidecar`), a key whose connector,
pin or wire is gone is dropped, and `Reimport.lines` is the change list (`hds.diff` for the
harness). A harness that cannot be read stops the import, so that no sidecar goes without a word.

Many files at once (`import_tool_files`): each harness file of the given files and folders
(`harness_files`: a folder gives its harness files, not its templates files, sidecars or the
files that the import wrote) becomes `<stem>.yml` in one output folder, each with its own notes
or its problem. A file that fails does not stop the others.

A file is never larger than `MAX_BYTES` (a picture `MAX_PICTURE_BYTES`); YAML is read with the
safe loader only. `import_tool_harness` writes no file; `ToolHarnessDoc.save` writes the `.yml`,
the sidecar and the pictures next to the given file; `import_tool_templates` writes only into
the given library folder.

**The modules** (roadmap R82), each built only on the ones before it: `reading` (the files as
YAML, the templates), `building` (the harness and its sidecar), `reimport_merge` (the merge over
a harness that is there), `batch` (many files) and `templates` (the templates into the library).
This package keeps every public name of them: import from `hds.tool_import`."""

from __future__ import annotations

from hds.tool_import.batch import IMPORT_PROBLEMS, FileResult, harness_files, import_tool_files
from hds.tool_import.building import ToolHarnessDoc, import_tool_harness
from hds.tool_import.reading import (
    BARE_LENGTH_UNITS,
    CABLE_ITEM,
    CABLE_KEYS,
    CONNECTOR_KEYS,
    CONNECTOR_SECTIONS,
    FUNCTION_KEY,
    IMPORTED_HEADER,
    LEVEL_KEY,
    MAX_BYTES,
    MAX_PICTURE_BYTES,
    PLACEHOLDERS,
    TEMPLATE_ITEMS,
    TEMPLATE_PLACES,
    TEMPLATE_SUFFIXES,
    WIREVIZ_KEYS,
    MissingTemplatesError,
    TemplatesConflictError,
    ToolImportError,
    find_templates,
    read_tool_templates,
    template_files,
    templates_needed,
)
from hds.tool_import.reimport_merge import (
    IMPORT_PIN_KEYS,
    Reimport,
    apply_reimport,
    merge_sidecar,
    plan_reimport,
    reimport,
)
from hds.tool_import.templates import import_tool_templates

__all__ = [
    "BARE_LENGTH_UNITS",
    "CABLE_ITEM",
    "CABLE_KEYS",
    "CONNECTOR_KEYS",
    "CONNECTOR_SECTIONS",
    "FUNCTION_KEY",
    "FileResult",
    "IMPORTED_HEADER",
    "IMPORT_PIN_KEYS",
    "IMPORT_PROBLEMS",
    "LEVEL_KEY",
    "MAX_BYTES",
    "MAX_PICTURE_BYTES",
    "MissingTemplatesError",
    "PLACEHOLDERS",
    "Reimport",
    "TEMPLATE_ITEMS",
    "TEMPLATE_PLACES",
    "TEMPLATE_SUFFIXES",
    "TemplatesConflictError",
    "ToolHarnessDoc",
    "ToolImportError",
    "WIREVIZ_KEYS",
    "apply_reimport",
    "find_templates",
    "harness_files",
    "import_tool_files",
    "import_tool_harness",
    "import_tool_templates",
    "merge_sidecar",
    "plan_reimport",
    "read_tool_templates",
    "reimport",
    "template_files",
    "templates_needed",
]
