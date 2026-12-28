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
    JOINT_INPUTS,
    JOINT_MIN_PINS,
    JOINT_OUTPUTS,
    QTY_MULTIPLIERS,
    SHIELD_FIELDS,
    DocError,
    GroupedPart,
    PinUse,
    UngroupedPart,
    Wire,
    _designator,
    alone_set,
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
        HarnessDoc      hds.yaml_writer             the whole document

    The values that the layers and the callers share (`DocError`, `Wire`, `normalise`, the
    checks) are in `hds.yaml_writer.values`; import them from `hds.yaml_writer`."""

    def copy(self) -> HarnessDoc:
        """A deep copy (the same as `copy.deepcopy`, also for a value used at two places, but
        faster for the plain YAML data: a harness of 20,000 wires, REQ-PERF-01)."""
        doc = HarnessDoc(
            copy_data(self.data), copy.deepcopy(self.meta), base=self.base, pictures=self.pictures
        )
        doc.header_yml, doc.header_meta = self.header_yml, self.header_meta
        return doc
