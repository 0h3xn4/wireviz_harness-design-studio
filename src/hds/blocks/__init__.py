# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The system block diagram of a project: blocks, subsystems and typed interfaces between blocks.

This is the one model of `hds` that is not a harness (CLAUDE.md, rule 1, the exception for the
block diagram). It holds no connectors, no pins and no wires, and it never writes into a harness.
A systems engineer says "the OBC connects to the payload via RS422 data, the payload to the PCDU
via 28 V power"; the diagram holds exactly that. The AIT engineer builds one harness per link,
the usual way.

A project has one block diagram: the file `system.blocks.yaml` (`FILE_NAME`) in the folder of
its harnesses, found there by the commands and the Workbench. It is strict like the sidecar: an
unknown key or a value of the wrong kind is an error with its path (`BlocksError`), and `format`
gives the version of the file.

    format: 1
    title: Satellite with its TVAC setup (EXAMPLE)
    subsystems:
      Platform: {}
      Avionics: {parent: Platform}
    blocks:
      OBC: {type: flight, models: [FM, EM], subsystem: Avionics, library: OBC}
      Payload: {type: flight, models: [FM, EM]}
      Bench power supply: {type: egse}
    interfaces:
      - {id: IF-1, from: OBC, to: Payload, name: RS422 data nominal, type: data,
         reqs: [REQ-COM-012]}

- A **block** is a device: `type` is `flight`, `egse`, `gse` or `facility` (`BLOCK_TYPES`);
  `models` lists the models of a flight device in the project (`FM`, `EM`, `QM`, `Flatsat`;
  EGSE, GSE and facility blocks serve every model and list none); `subsystem` is the frame that
  holds it; `library` names its device entry in the connector library; `reqs` lists the
  requirement IDs allocated to the device; `notes` is free text. The block name is the device
  name that harness connectors give in `mates_device`.
- A **subsystem** is a named frame; `parent` nests it in another one, to any depth.
- An **interface** joins two blocks: `id` (stable, made by `add_interface`), `from` and `to`
  (block names), `name` ("RS422 data nominal"), `type` (`INTERFACE_TYPES`), `reqs` (the
  requirement IDs allocated to the interface), `notes`. One pair of blocks can have any number of
  interfaces. `redundant_with` (roadmap R72) names the interface that is the other side of a
  redundant pair (`redundant_with: IF-7`): the key on one of the two is enough, a pair is read
  both ways (`redundant_partners`). `blocks verify` warns (`redundant-shared`) when both links of
  a pair are built in one harness or pass one box connector; nothing else is judged (rule 5).
- `reqs` (roadmap R27) is the list of the sidecar field of the same name (`hds.meta`): each ID a
  text that is not empty, with no spaces at the ends, no comma and no line break, each once; `[]`
  is the same as no key. The IDs are plain text: nothing is looked up or opened (rule 6).
  `check` warns (`req-unknown`) about an ID that `config/requirements.csv` does not list.
- `fields` (roadmap R48) holds the own fields of a block or an interface: a mapping of field
  name to a text or a number (`{Part number: OBC-100, Power: 12.5}`). Which fields a block or
  interface has comes from its type in `config/types.json` (`hds.vocabulary`); `check` warns
  about a value of a field that its type does not list (`unknown-field`) and about a text in a
  number field (`field-not-number`). A missing value is not a finding: the outputs show it, and a
  sum per subsystem (or over the links of a block, R60 `link_sums`) then reads "at least ...".
  No value is judged (rule 5).
- `lines` says how the interface lines are drawn: `straight` (the default) or `right-angle`
  (horizontal and vertical runs that go around the blocks, as on a systems engineering block
  diagram). It is a look of the whole diagram: `blocks diff` does not compare it.
- Blocks and subsystems can carry their place on the canvas (`x`, `y`, `width`, `height`, all
  four or none) and an interface the bend points of its line (`route`). Nothing else.

Reading (`Diagram.from_dict`, `load_blocks`) checks each value; `check` then finds what the
values mean together (a link to a block that is not there, a subsystem in itself, a model on an
EGSE block). The model is immutable: each edit (`add_block`, `rename`, `remove`, ...) returns a
new `Diagram`, so an editor keeps the old one for undo.

The package (roadmap R132, the way of R82, R108 and R120) is a chain of modules, each built only
on the ones before it: `base` (the words of the file, `BlocksError`, single values, requirement
IDs and own fields), `items` (`Box`, `Subsystem`, `Block`, `Interface`, `Problem`, `FieldSum`),
`structure` (the data of the diagram and its questions), `problems` (the parts of the check),
`model` (`Diagram`: reading, edits, check) and `files` (load and save `system.blocks.yaml`). The
package only re-exports their public names: import from `hds.blocks`."""

from __future__ import annotations

from hds.blocks.base import (
    BLOCK_KEYS,
    BLOCK_TYPES,
    BOX_KEYS,
    FILE_NAME,
    FORMAT,
    ID_PATTERN,
    ID_PREFIX,
    INTERFACE_KEYS,
    INTERFACE_TYPES,
    LINE_STYLES,
    MODELS,
    NEW_LINES,
    RIGHT_ANGLE,
    SEVERITIES,
    STRAIGHT,
    SUBSYSTEM_KEYS,
    TOP_KEYS,
    TYPE_NAMES,
    BlocksError,
    FieldValue,
    FieldValues,
    block_name,
    field_value,
    fields_to_dict,
    is_number,
    number_text,
    read_fields,
    read_reqs,
    reqs_from_text,
    value_text,
    with_field,
)
from hds.blocks.files import (
    blocks_from_text,
    blocks_path,
    blocks_text,
    dump_blocks,
    find_blocks,
    load_blocks,
    project_types,
    save_blocks,
)
from hds.blocks.items import (
    Block,
    Box,
    FieldSum,
    Interface,
    Problem,
    Subsystem,
)
from hds.blocks.model import (
    Diagram,
)
from hds.blocks.problems import (
    DeviceNames,
    no_common_model_text,
)

__all__ = [
    "DeviceNames",
    "BLOCK_KEYS",
    "BLOCK_TYPES",
    "BOX_KEYS",
    "Block",
    "BlocksError",
    "Box",
    "Diagram",
    "FILE_NAME",
    "FORMAT",
    "FieldSum",
    "FieldValue",
    "FieldValues",
    "ID_PATTERN",
    "ID_PREFIX",
    "INTERFACE_KEYS",
    "INTERFACE_TYPES",
    "Interface",
    "LINE_STYLES",
    "MODELS",
    "NEW_LINES",
    "Problem",
    "RIGHT_ANGLE",
    "SEVERITIES",
    "STRAIGHT",
    "SUBSYSTEM_KEYS",
    "Subsystem",
    "TOP_KEYS",
    "TYPE_NAMES",
    "block_name",
    "blocks_from_text",
    "blocks_path",
    "blocks_text",
    "dump_blocks",
    "field_value",
    "fields_to_dict",
    "find_blocks",
    "is_number",
    "load_blocks",
    "no_common_model_text",
    "number_text",
    "project_types",
    "read_fields",
    "read_reqs",
    "reqs_from_text",
    "save_blocks",
    "value_text",
    "with_field",
]
