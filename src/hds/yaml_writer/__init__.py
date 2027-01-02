# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Edit a harness as a pure WireViz document and write it out, deterministically.

`HarnessDoc.data` is the WireViz YAML as a plain dict: nothing else. Every edit changes that
dict; `check()` runs `wireviz.parse()` on it. Extra engineering data goes to `HarnessDoc.meta`
(the sidecar, `hds.meta`), which is written only when it holds a value.

The normal form (made on load, kept by every edit):
- connectors are listed by designator, with `pins` (and `pinlabels` when a pin has a signal);
  a splice is a connector with `style: simple`; a joint (`add_solder_joint`) is a connector with
  the pins IN1..INn and OUT (or OUT1..OUTm for several outputs) and the sidecar mark
  `joint: true`;
- every wire is one connection set `[{A: [pin]}, {CABLE: [wire]}, {B: [pin]}]`;
- a wire that belongs to no multi-wire cable is a one-wire cable of its own (`W1`, `W2`, ...);
- connection sets with arrows (mates) are kept as they are.

Pictures (WireViz `image.src`): a relative path is a file in the folder of the harness file,
`HarnessDoc.base`, as upstream WireViz reads it. A part that comes from another folder (a
library entry, a device) keeps its path; the document remembers the picture file in
`HarnessDoc.pictures` until a save. `save` copies each picture that the `.yml` uses next to the
new file, at the same relative path, and never writes outside that folder; the `.yml` does not
change. A different file at that place, or a path out of the folder (`..`) that does not find
the same picture from there, is a `DocError` and nothing is written."""

from __future__ import annotations

import copy
from collections.abc import Sequence
from typing import Any

from hds.yaml_writer.connectors import ConnectorEdits
from hds.yaml_writer.document import (
    grouped_part_data,
    rename_reqs,
    same_data_text,
    ungrouped_part_data,
)
from hds.yaml_writer.values import (
    ACCESSORY_COLUMN_KEYS,
    ACCESSORY_KEYS,
    ACCESSORY_PART,
    BOM_ITEM_KEYS,
    JOINT_INPUTS,
    JOINT_MIN_PINS,
    JOINT_OUTPUTS,
    QTY_MULTIPLIERS,
    SHIELD_FIELDS,
    SHIELD_PART,
    DocError,
    GroupedPart,
    PinUse,
    UngroupedPart,
    Wire,
    _designator,
    alone_set,
    bom_item_order,
    bom_item_value,
    cable_length,
    cable_length_unit,
    check_colour,
    check_gauge,
    check_new_name,
    connection_set,
    copy_data,
    copy_picture,
    dump_yaml,
    harness_connections,
    leading_comments,
    length_number,
    normalise,
    parse_length,
    same_picture,
    yaml_pin,
)

__all__ = [
    "HarnessDoc",
    "ACCESSORY_COLUMN_KEYS",
    "ACCESSORY_KEYS",
    "ACCESSORY_PART",
    "DocError",
    "GroupedPart",
    "JOINT_INPUTS",
    "JOINT_MIN_PINS",
    "JOINT_OUTPUTS",
    "PinUse",
    "QTY_MULTIPLIERS",
    "SHIELD_FIELDS",
    "SHIELD_PART",
    "BOM_ITEM_KEYS",
    "UngroupedPart",
    "Wire",
    "_designator",
    "alone_set",
    "cable_length",
    "cable_length_unit",
    "check_colour",
    "check_gauge",
    "check_new_name",
    "connection_set",
    "copy_data",
    "copy_picture",
    "dump_yaml",
    "grouped_part_data",
    "ungrouped_part_data",
    "harness_connections",
    "leading_comments",
    "length_number",
    "normalise",
    "parse_length",
    "rename_reqs",
    "same_data_text",
    "same_picture",
    "yaml_pin",
]


class HarnessDoc(ConnectorEdits):
    """The document of a harness. It is built in layers, one class per module, each on top of
    the one below it (a layer calls only itself and the layers below it):

        DocBase         hds.yaml_writer.document    read, write, check and the views
        WireEdits       hds.yaml_writer.wires       wires, cables, shields, grouping
        ConnectorEdits  hds.yaml_writer.connectors  connectors, pins, splices, joints,
                                                    accessories, paste
        HarnessDoc      hds.yaml_writer             the whole document, the parts list
                                                    lines of the harness

    The values that the layers and the callers share (`DocError`, `Wire`, `normalise`, the
    checks) are in `hds.yaml_writer.values`; import them from `hds.yaml_writer`."""

    def copy(self) -> HarnessDoc:
        """A deep copy (the same as `copy.deepcopy`, also for a value used at two places, but
        faster for the plain YAML data: a harness of 20,000 wires, REQ-PERF-01)."""
        doc = HarnessDoc(
            copy_data(self.data), copy.deepcopy(self.meta), base=self.base, pictures=self.pictures
        )
        doc.header_yml, doc.header_meta = self.header_yml, self.header_meta
        doc.held_texts = self.held_texts
        return doc

    # ---- the parts list lines of the harness (WireViz `additional_bom_items`, REC-12) -------
    def bom_items(self) -> list[dict[str, Any]]:
        """The parts list lines of the harness (WireViz `additional_bom_items`: parts of no
        connector or cable, which WireViz adds to the BOM as written), as the file has them.
        Read them, do not change them."""
        items = self.data.get("additional_bom_items")
        return [a for a in items if isinstance(a, dict)] if isinstance(items, list) else []

    def set_bom_item(self, row: int, key: str, value: object) -> None:
        """Set field `key` (`BOM_ITEM_KEYS`) of parts list line `row`. Row `len(bom_items)` is a
        new line: give its description first. An empty description removes the line, an empty
        other field its key. `qty` is a number above 0; `designators` the names of the parts it
        goes with ("J1, J2"). Other keys of a line stay as the file has them."""
        items = [dict(a) for a in self.bom_items()]
        if key not in BOM_ITEM_KEYS:
            raise DocError(f"A parts list line has no field '{key}'.")
        if not 0 <= row <= len(items):
            raise DocError(f"The harness has no parts list line {row + 1}.")
        text = "" if value is None else str(value).strip()
        if row == len(items):  # the new row
            if key != "description":
                raise DocError("Give the description of a new parts list line first.")
            if not text:
                return
            items.append({})
        if key == "description" and not text:
            del items[row]
        else:
            new = bom_item_value(key, text) if text else None
            if new is None:
                items[row].pop(key, None)
            else:
                items[row][key] = new
        if items:
            self.data["additional_bom_items"] = [bom_item_order(a) for a in items]
        else:
            self.data.pop("additional_bom_items", None)

    def set_bom_item_cells(self, row: int, column: int, cells: Sequence[Sequence[str]]) -> None:
        """Set a block of cells (a paste from a spreadsheet) of the parts list lines from cell
        (`row`, `column`); the columns are `BOM_ITEM_KEYS`. A row past the last one is a new
        line: the block must hold its description, which may not be empty. Every cell is set
        or, on an error, none (`DocError`)."""
        width = len(BOM_ITEM_KEYS)
        if any(column + len(line) > width for line in cells) or column < 0:
            raise DocError(f"The cells reach past the last column ({width}).")

        def edit() -> None:
            for r, line in enumerate(cells):
                for c, text in enumerate(line):
                    key = BOM_ITEM_KEYS[column + c]
                    if key == "description" and not text.strip():
                        raise DocError(f"Row {row + r + 1}: a parts list line needs a description.")
                    self.set_bom_item(row + r, key, text)

        self._all_or_nothing("paste", edit)
