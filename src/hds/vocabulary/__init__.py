# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The names a project can extend: block types, models, interface types, harness kinds, pin
terminations and pigtail colour codes.

The tool ships a few of each (`SHIPPED`): the block types `flight`, `egse`, `gse` and `facility`,
the models `FM`, `EM`, `QM` and `Flatsat`, the interface types `data`, `power`, `discrete`,
`analog`, `rf` and `other`, the harness kinds of the models plus `TVAC`, the pin
terminations `crimp` and `solder`, and the pigtail colour codes `MIL-STD-681` and
`MIL-DTL-83513/3`. They are defaults,
not a closed list. The optional file `config/types.json` (`TYPES_FILE`) of a project adds its own
names and can rename, recolour or hide the shipped ones:

    {
      "block_types": {
        "lab": {"name": "lab instrument", "models": false, "fill": "#f6e3ef", "stroke": "#8a2f5d"},
        "wheel": {"name": "reaction wheel", "models": true, "icon": "reaction_wheel"},
        "pcdu": {"name": "power unit", "models": true, "icon": "pcdu.svg"},
        "flight": {"name": "spacecraft unit"}
      },
      "models": {"PFM": {"name": "protoflight model"}},
      "interface_types": {"optical": {"name": "optical fibre", "colour": "#0b7285",
                                      "width": 2, "dashes": [4, 2]}},
      "harness_kinds": {"Vibration": {"name": "vibration test harness"},
                        "Bench": {"name": "bench cable", "alone_on_box": true}},
      "terminations": {"IDC": {"name": "insulation displacement", "crimped": false}},
      "colour_codes": {"EX-12": {"colours": ["BK", "BN", "RD", "OG"], "source": "EXAMPLE"}},
      "joint_prefix": "SJ",
      "splice_prefix": "SP"
    }

- Each key of a section is the value that the files write (`type: lab`, `models: [PFM]`,
  `harness.kind: Vibration`); each field of an entry is optional. `name` is the text a person
  reads (default: the key). `hidden: true` keeps the entry out of the choices of the Workbench (a
  file that uses it still reads and draws as before).
- A block type with `models: true` has models (a link between two such blocks needs one harness
  per model that both have, as between two flight units); `false` (the default for a new type)
  serves every model, as an EGSE. `fill` and `stroke` colour its blocks (`#rrggbb`). `icon`
  (roadmap R36) gives its blocks a picture: the name of a picture that ships with the tool
  (`reaction_wheel`, `battery`, `test_rack` …, `hds.block_icons.SHIPPED_PICTURES`) or the file
  name of an SVG picture of the team in `config/icons/` (`pcdu.svg`). No shipped type has one,
  so a diagram draws as before until a project gives one.
- An interface type has the `colour`, `width` and `dashes` of its line. It may list its
  `lines` (roadmap R71): the lines that a link of the type must carry, named as the team names
  them (`["TX+", "TX-", "RX+", "RX-", "GND"]`, `["+28V", "RTN"]`). `blocks verify` warns
  (`link-line-missing`) when the harness that builds such a link has no wire for one of them; a
  type without `lines` is not checked. No line is built in, and nothing is written into a harness
  (rule 1). It may say the `shield` (roadmap R145) that every link of the type must have:
  `overall` (each cable that carries a wire of the link has a shield) or `pairs` (each twisted
  group of the link runs in a shielded cable). The rule `interface-shield-missing` warns when a
  harness that builds such a link has none; no type ships with a shield, so a type without the
  key is not checked (rule 5). It may say the `category` of its links (decision D5 of the
  harness proposer): a name as `config/segregation.json` `category_pairs_to_separate` names it
  (`power`, `signal`). Propose harnesses keeps the categories apart by it, before any library
  device exists; a type without it is judged by the pin roles of its box connectors. No type
  ships with a category.
- A block type and an interface type may list `fields` (roadmap R48): the own fields that its
  blocks or interfaces carry under `fields:` in `system.blocks.yaml` (part number, supplier,
  power, data rate, whatever the team keeps). Each field has a `name`, an optional `unit` and a
  `kind`: `text` (the default) or `number`; a number field with `sum: true` is added up in the
  outputs ("at least ..." while a value is missing): that of a block type per subsystem, that of
  an interface type over the links of each block (roadmap R60: all its links of such a type, in
  either direction). No field is built in, and no value is judged (rule 5):

      "block_types": {"flight": {"fields": [
        {"name": "Part number"},
        {"name": "Power", "unit": "W", "kind": "number", "sum": true}]}}
- `harness_fields` (roadmap R74) lists the own fields of the harnesses (serial number, cable
  maker, test house, whatever the team keeps per harness): the field definition of a block type
  (no `sum`) and an optional `kinds`, the harness kinds that have the field (none: every kind).
  The values go into the sidecar of each harness under `harness.fields`; no value is judged:

      "harness_fields": [
        {"name": "Serial number"},
        {"name": "Test house", "kinds": ["FM", "QM"]},
        {"name": "Mass measured", "unit": "g", "kind": "number"}]
- Every model is a harness kind too; `harness_kinds` adds kinds that are no model (a test
  harness). A kind is also a folder name (`config/kinds/<KIND>/`), so it has none of
  `/ \\ : * ? " < > |` and does not start with a dot.
- `alone_on_box` (roadmap R141) on a harness kind says whether its harnesses take a
  box connector alone: two harnesses of such a kind that name one box connector give the warning
  `box-connector-shared`. Default: `true` for a model (an FM harness), `false` for another kind
  (a test harness that is mated one at a time). A team that plans its bench cables as a fixed
  set-up sets `true` on its *Bench* kind; a team that mates its FM harnesses one at a time sets
  `false` on the kind `FM` (an entry under `harness_kinds` with the key of a model).
- A pin termination (sidecar `pins.<connector>.<pin>.termination`) with `crimped: true` (the
  default for a new one) is crimped: the harness plan shows the crimp tool of the contact part
  (`parts.json`); `false` (as `solder`) needs no crimp tool.
- `joint_prefix` (R104 TPL-21) gives the first letters of the name of a new solder joint
  (Insert > Add solder joint): `"SJ"` names the next joint SJ1, SJ2, ... The shipped `S` names
  them as before; the joints of a file keep their names. One joint is one electrical node (one
  net): a plan that writes one joint name on two nets needs two joints (SJ3 and SJ3B).
- `splice_prefix` (roadmap R111) does the same for a new splice (Insert > Add splice, Split wire
  at a splice, a splice of a wire list): `"SP"` names the next splice SP1, SP2, ... The shipped
  `S` names them as before; the splices of a file keep their names.
- A pigtail colour code (roadmap R94, `colour_codes`) is the list of the WireViz colour codes of
  the leads of a connector with a factory pigtail, pin 1 first (`WHBKBN`: white with black and
  brown stripes), and a `source` text that says where the list comes from. A connector names its
  code in the sidecar (`connectors.<c>.pigtail`, `hds.pigtail`). The shipped `MIL-STD-681` gives
  pins 1 to 100 as the micro-D pigtail makers print it (Glenair, *MIL-STD-681 Color Code Chart for
  Micro-D Connectors*: MIL-STD-681F Table I in order, no repeat); the shipped `MIL-DTL-83513/3`
  gives the leads of MIL-DTL-83513/3 note 5 (the cavity number minus 1, repeating every 10 pins:
  pin 11 is black again, VAL1-05). Pins 1 to 10 are the same in both. A project changes their
  colours, renames or hides them, or adds its own.

A name that a file uses and no list has (the block diagram types `lab`, a model `PFM` with no
`config/types.json`) still reads: the block diagram check warns about it (a typing mistake shows),
and it is drawn with a colour of its own (`fallback_style`). The file is strict like the other
config files: an unknown key or a value of the wrong kind is a `TypesError` that names it. No
engineering value is here (rule 5): only names, colours and the colour code of a cited standard,
which a project may change.

The package (roadmap R137) is a chain of modules, each built only on the ones before it: `base`
(the words, the entries, the shipped names, `Types`), `reading` (the file read and checked),
`writing` (its text and schema) and `edits` (put, remove, rename). It re-exports every public
name of its modules; code outside imports only the package."""

from __future__ import annotations

from hds.vocabulary.base import (
    ALONE_ON_BOX,
    BLOCK_TYPE_KEYS,
    CATEGORY,
    COLOUR_CODE_KEYS,
    COLOUR_PATTERN,
    FALLBACK_BLOCKS,
    FALLBACK_LINES,
    FIELD_KEYS,
    FIELD_KINDS,
    HARNESS_FIELD_KEYS,
    HARNESS_FIELDS,
    INTERFACE_TYPE_KEYS,
    JOINT_PREFIX,
    JOINT_PREFIX_PATTERN,
    KIND_KEYS,
    KIND_PATTERN,
    MAX_WIDTH,
    MIL_DTL_83513_3,
    MIL_DTL_83513_3_SOURCE,
    MIL_STD_681,
    MIL_STD_681_SOURCE,
    NAME_PATTERN,
    NAMED_KEYS,
    NUMBER,
    OVERALL,
    PAIRS,
    SECTIONS,
    SHIELD,
    SHIELDS,
    SHIPPED,
    SHIPPED_BLOCK_TYPES,
    SHIPPED_COLOUR_CODES,
    SHIPPED_INTERFACE_TYPES,
    SHIPPED_JOINT_PREFIX,
    SHIPPED_KINDS,
    SHIPPED_MODELS,
    SHIPPED_SPLICE_PREFIX,
    SHIPPED_TERMINATIONS,
    SPLICE_PREFIX,
    TERMINATION_KEYS,
    TEXT,
    TOP_KEYS,
    TYPES_FILE,
    TYPES_LABEL,
    WIREVIZ_COLOUR_PATTERN,
    BlockType,
    ColourCode,
    FieldDef,
    HarnessField,
    InterfaceType,
    Named,
    Termination,
    Types,
    TypesError,
    automatic_dashes,
    fallback_block,
    fallback_interface,
    own_entries,
)
from hds.vocabulary.edits import (
    FIELD_SECTIONS,
    Item,
    field_text,
    item,
    put,
    remove,
    remove_field,
    remove_harness_field,
    rename,
    rename_field,
    rename_harness_field,
    section_of_kind,
    with_alone_on_box,
    with_category,
    with_colours,
    with_fields,
    with_harness_fields,
    with_lines,
    with_shield,
)
from hds.vocabulary.reading import (
    check_joint_prefix,
    check_name,
    colours_from_text,
    from_dict,
    lines_from_text,
    load_types,
    prefix_case_twin,
    read_category,
    read_colours,
    read_field,
    read_harness_field,
    read_lines,
    read_shield,
    types_path,
    with_joint_prefix,
    with_splice_prefix,
)
from hds.vocabulary.writing import dump_types, types_json_schema

__all__ = [
    "ALONE_ON_BOX",
    "BLOCK_TYPE_KEYS",
    "BlockType",
    "COLOUR_CODE_KEYS",
    "COLOUR_PATTERN",
    "ColourCode",
    "FALLBACK_BLOCKS",
    "FALLBACK_LINES",
    "FIELD_KEYS",
    "FIELD_KINDS",
    "FIELD_SECTIONS",
    "FieldDef",
    "HARNESS_FIELDS",
    "HARNESS_FIELD_KEYS",
    "HarnessField",
    "INTERFACE_TYPE_KEYS",
    "InterfaceType",
    "Item",
    "JOINT_PREFIX",
    "JOINT_PREFIX_PATTERN",
    "KIND_KEYS",
    "KIND_PATTERN",
    "MAX_WIDTH",
    "MIL_DTL_83513_3",
    "MIL_DTL_83513_3_SOURCE",
    "MIL_STD_681",
    "MIL_STD_681_SOURCE",
    "NAMED_KEYS",
    "NAME_PATTERN",
    "NUMBER",
    "Named",
    "OVERALL",
    "PAIRS",
    "SECTIONS",
    "CATEGORY",
    "SHIELD",
    "SHIELDS",
    "SHIPPED",
    "SHIPPED_BLOCK_TYPES",
    "SHIPPED_COLOUR_CODES",
    "SHIPPED_INTERFACE_TYPES",
    "SHIPPED_JOINT_PREFIX",
    "SHIPPED_KINDS",
    "SHIPPED_MODELS",
    "SHIPPED_SPLICE_PREFIX",
    "SHIPPED_TERMINATIONS",
    "SPLICE_PREFIX",
    "TERMINATION_KEYS",
    "TEXT",
    "TOP_KEYS",
    "TYPES_FILE",
    "TYPES_LABEL",
    "Termination",
    "Types",
    "TypesError",
    "WIREVIZ_COLOUR_PATTERN",
    "automatic_dashes",
    "check_joint_prefix",
    "check_name",
    "colours_from_text",
    "dump_types",
    "fallback_block",
    "fallback_interface",
    "field_text",
    "from_dict",
    "item",
    "lines_from_text",
    "load_types",
    "own_entries",
    "prefix_case_twin",
    "put",
    "read_colours",
    "read_field",
    "read_harness_field",
    "read_lines",
    "read_category",
    "read_shield",
    "remove",
    "remove_field",
    "remove_harness_field",
    "rename",
    "rename_field",
    "rename_harness_field",
    "section_of_kind",
    "types_json_schema",
    "types_path",
    "with_alone_on_box",
    "with_colours",
    "with_fields",
    "with_harness_fields",
    "with_joint_prefix",
    "with_lines",
    "with_category",
    "with_shield",
    "with_splice_prefix",
]
