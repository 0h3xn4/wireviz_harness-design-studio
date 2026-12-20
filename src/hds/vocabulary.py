# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The names a project can extend: block types, models, interface types, harness kinds, pin
terminations and pigtail colour codes.

The tool ships a few of each (`SHIPPED`): the block types `flight`, `egse`, `gse` and `facility`,
the models `FM`, `EM`, `QM` and `Flatsat`, the interface types `data`, `power`, `discrete`,
`analog`, `rf` and `other`, the harness kinds of the models plus `TVAC`, the pin
terminations `crimp` and `solder`, and the pigtail colour code `MIL-STD-681`. They are defaults,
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
      "harness_kinds": {"Vibration": {"name": "vibration test harness"}},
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
  (rule 1).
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
  Micro-D Connectors*); a project changes its colours, renames or hides it, or adds its own.

A name that a file uses and no list has (the block diagram types `lab`, a model `PFM` with no
`config/types.json`) still reads: the block diagram check warns about it (a typing mistake shows),
and it is drawn with a colour of its own (`fallback_style`). The file is strict like the other
config files: an unknown key or a value of the wrong kind is a `TypesError` that names it. No
engineering value is here (rule 5): only names, colours and the colour code of a cited standard,
which a project may change."""

from __future__ import annotations

import json
import re
import zlib
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from hds.block_icons import FILE_PATTERN, SHIPPED_PICTURES, check_icon
from hds.colours import COLOUR_HEX
from hds.file_names import device_name_message, windows_device

TYPES_FILE = "types.json"  # in the config folder of a project
TYPES_LABEL = f"config/{TYPES_FILE}"
SECTIONS = (
    "block_types",
    "models",
    "interface_types",
    "harness_kinds",
    "terminations",
    "colour_codes",
)
HARNESS_FIELDS = "harness_fields"  # the own fields of the harnesses (R74): a list, no section
# The first letters of the name of a new solder joint (`SJ` gives SJ1, SJ2, ...; R104 TPL-21):
# a text, no section. The shipped `S` names joints as before.
JOINT_PREFIX = "joint_prefix"
SHIPPED_JOINT_PREFIX = "S"
# a letter first, then letters, digits, _ + or -, and no digit at the end (`SJ1` + 2 would read
# as joint 12)
JOINT_PREFIX_PATTERN = r"^[A-Za-z]([A-Za-z0-9_+-]*[A-Za-z_+-])?$"
# The same for the name of a new splice (`SP` gives SP1, SP2, ...; roadmap R111).
SPLICE_PREFIX = "splice_prefix"
SHIPPED_SPLICE_PREFIX = "S"
TOP_KEYS = (*SECTIONS, HARNESS_FIELDS, JOINT_PREFIX, SPLICE_PREFIX)
HARNESS_FIELD_KEYS = ("name", "unit", "kind", "kinds")  # one own field of the harnesses (R74)
BLOCK_TYPE_KEYS = ("name", "models", "fill", "stroke", "icon", "fields", "hidden")
INTERFACE_TYPE_KEYS = ("name", "colour", "width", "dashes", "fields", "lines", "hidden")
FIELD_KEYS = ("name", "unit", "kind", "sum")  # one own field of a block or interface type (R48)
TEXT, NUMBER = "text", "number"
FIELD_KINDS = (TEXT, NUMBER)
NAMED_KEYS = ("name", "hidden")
TERMINATION_KEYS = ("name", "crimped", "hidden")
COLOUR_CODE_KEYS = ("name", "colours", "source", "hidden")  # a pigtail colour code (R94)
# A WireViz colour code: one or more colours of two capital letters (`BK`, `WHBKBN`).
WIREVIZ_COLOUR_PATTERN = r"^(?:[A-Z]{2})+$"
# A name of the files: not empty, no spaces at the ends, no comma and no line break.
NAME_PATTERN = r"^[^,\s]([^,\n\r]*[^,\s])?$"
# A model or harness kind is a folder name too (config/kinds/<KIND>/).
KIND_PATTERN = r'^[^,\s./\\:*?"<>|]([^,\n\r/\\:*?"<>|]*[^,\s/\\:*?"<>|])?$'
COLOUR_PATTERN = r"^#[0-9a-fA-F]{6}$"
MAX_WIDTH = 12.0  # the widest line of an interface type, in canvas units


class TypesError(ValueError):
    """`config/types.json` cannot be read. The message names the file and the bad value."""


@dataclass(frozen=True)
class FieldDef:
    """An own field of a block type or an interface type (roadmap R48): its `name` (the key under
    `fields:` in `system.blocks.yaml`), its `unit` ("" for none), whether it holds a `number`
    (else a text) and whether a number is added up (`sum`): per subsystem for a block type, over
    the links of a block for an interface type (R60)."""

    name: str
    unit: str = ""
    number: bool = False
    sum: bool = False

    @property
    def label(self) -> str:
        """The field as a column head: `Power [W]`, `Part number`."""
        return f"{self.name} [{self.unit}]" if self.unit else self.name

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"name": self.name}
        if self.unit:
            out["unit"] = self.unit
        if self.number:
            out["kind"] = NUMBER
        if self.sum:
            out["sum"] = True
        return out


@dataclass(frozen=True)
class HarnessField(FieldDef):
    """An own field of the harnesses (roadmap R74): a field (never added up) and the harness
    `kinds` that have it (none: every kind). Its values are under `harness.fields` in the
    sidecar."""

    kinds: tuple[str, ...] = ()

    def applies(self, kind: str | None) -> bool:
        """Whether a harness of the kind `kind` (None: no kind) has the field."""
        return not self.kinds or kind in self.kinds

    def to_dict(self) -> dict[str, Any]:
        out = super().to_dict()
        out.pop("sum", None)
        if self.kinds:
            out["kinds"] = list(self.kinds)
        return out


@dataclass(frozen=True)
class BlockType:
    """A block type: `key` is the value of the file, `name` the text a person reads, `models`
    whether its blocks have models, `fill` and `stroke` the colours of its blocks, `new_name`
    the name of a new block of the type in the editor, `icon` the picture of its blocks ("" for
    none; `hds.block_icons`)."""

    key: str
    name: str
    models: bool
    fill: str
    stroke: str
    new_name: str
    hidden: bool = False
    shipped: bool = False
    known: bool = True  # False: a type that a file uses and no list has
    icon: str = ""
    fields: tuple[FieldDef, ...] = ()  # the own fields of its blocks (R48)


@dataclass(frozen=True)
class InterfaceType:
    """An interface type and the look of its line (colour, width, dash pattern)."""

    key: str
    name: str
    colour: str
    width: float
    dashes: tuple[float, ...]
    hidden: bool = False
    shipped: bool = False
    known: bool = True
    fields: tuple[FieldDef, ...] = ()  # the own fields of its interfaces (R48)
    # the lines that a link of the type must carry, as the team names them (R71); () = not checked
    lines: tuple[str, ...] = ()


@dataclass(frozen=True)
class Named:
    """A model or a harness kind: the value of the file and the text a person reads."""

    key: str
    name: str
    hidden: bool = False
    shipped: bool = False


@dataclass(frozen=True)
class Termination:
    """A pin termination: the value of the sidecar, the text a person reads, and whether it is
    crimped (the plan then shows the crimp tool of the contact part)."""

    key: str
    name: str
    crimped: bool = True
    hidden: bool = False
    shipped: bool = False


@dataclass(frozen=True)
class ColourCode:
    """A pigtail colour code (roadmap R94): the WireViz colour code of the lead of each pin, pin 1
    first, and where the list comes from (`source`)."""

    key: str
    name: str
    colours: tuple[str, ...] = ()
    source: str = ""
    hidden: bool = False
    shipped: bool = False

    def colour(self, n: int) -> str | None:
        """The colour of pin number `n` (1 = the first); None when the code has no such pin."""
        return self.colours[n - 1] if 1 <= n <= len(self.colours) else None


# Colours for a type with none of its own: (fill, stroke) of a block, the colour of a line.
FALLBACK_BLOCKS = (
    ("#f6e3ef", "#8a2f5d"),
    ("#e0f2f1", "#00695c"),
    ("#fff3c4", "#8a6d00"),
    ("#e8eaf6", "#3949ab"),
    ("#fbe9e7", "#a03c1d"),
    ("#eceff1", "#455a64"),
)
FALLBACK_LINES = (
    ("#0b7285", (5.0, 3.0)),
    ("#8a2f5d", (1.0, 3.0)),
    ("#5c6bc0", (10.0, 3.0, 1.0, 3.0)),
    ("#6d8a00", (3.0, 2.0)),
    ("#a03c1d", (14.0, 4.0)),
    ("#455a64", (4.0, 2.0, 4.0, 6.0)),
)


def _pick(key: str, n: int) -> int:
    """A stable index from 0 to n-1 for `key` (the same on every computer and run)."""
    return zlib.crc32(key.encode("utf-8")) % n


def fallback_block(key: str, known: bool = False) -> BlockType:
    """The block type `key` that no list has: its key as its name, a colour of its own, and
    models when its blocks list some (`Types.has_models`)."""
    fill, stroke = FALLBACK_BLOCKS[_pick(key, len(FALLBACK_BLOCKS))]
    return BlockType(key, key, False, fill, stroke, _new_name(key), known=known)


def fallback_interface(key: str, known: bool = False) -> InterfaceType:
    colour, dashes = FALLBACK_LINES[_pick(key, len(FALLBACK_LINES))]
    return InterfaceType(key, key, colour, 2.0, dashes, known=known)


def _new_name(name: str) -> str:
    """The name of a new block of a type: its name with a capital first letter."""
    return name[:1].upper() + name[1:]


SHIPPED_BLOCK_TYPES = (
    BlockType("flight", "flight unit", True, "#dbe8f7", "#2f5d8a", "Unit", shipped=True),
    BlockType("egse", "EGSE", False, "#fde7c8", "#9a5600", "EGSE", shipped=True),
    BlockType("gse", "GSE", False, "#dcefd9", "#3b7a32", "GSE", shipped=True),
    BlockType("facility", "facility", False, "#e6e1ee", "#5b4a7a", "Facility", shipped=True),
)
SHIPPED_MODELS = (
    Named("FM", "flight model", shipped=True),
    Named("EM", "engineering model", shipped=True),
    Named("QM", "qualification model", shipped=True),
    Named("Flatsat", "flatsat", shipped=True),
)
SHIPPED_INTERFACE_TYPES = (
    InterfaceType("data", "data", "#1f5fbf", 2.0, (), shipped=True),
    InterfaceType("power", "power", "#c0392b", 3.5, (), shipped=True),
    InterfaceType("discrete", "discrete", "#7d3c98", 2.0, (7.0, 4.0), shipped=True),
    InterfaceType("analog", "analog", "#117a65", 2.0, (2.0, 3.0), shipped=True),
    InterfaceType("rf", "rf", "#b34700", 2.0, (9.0, 3.0, 2.0, 3.0), shipped=True),
    InterfaceType("other", "other", "#555555", 2.0, (12.0, 5.0), shipped=True),
)
# The harness kinds: the texts of the models as harness kinds, then the kinds that are no model.
SHIPPED_KINDS = (
    Named("FM", "flight model harness", shipped=True),
    Named("EM", "EM, test or standalone harness", shipped=True),
    Named("QM", "qualification model harness", shipped=True),
    Named("Flatsat", "flatsat harness", shipped=True),
    Named("TVAC", "thermal vacuum test harness", shipped=True),
)
SHIPPED_TERMINATIONS = (
    Termination("crimp", "crimp", True, shipped=True),
    Termination("solder", "solder", False, shipped=True),
)
# MIL-STD-681 by pin number, pins 1 to 100, in WireViz codes (base colour, then the stripes), as
# micro-D pigtail makers print it: Glenair, "MIL-STD-681 Color Code Chart for Micro-D Connectors".
# fmt: off
MIL_STD_681 = (
    "BK", "BN", "RD", "OG", "YE", "GN", "BU", "VT", "GY", "WH",
    "WHBK", "WHBN", "WHRD", "WHOG", "WHYE", "WHGN", "WHBU", "WHVT", "WHGY", "WHBKBN",
    "WHBKRD", "WHBKOG", "WHBKYE", "WHBKGN", "WHBKBU", "WHBKVT", "WHBKGY", "WHBNRD", "WHBNOG",
    "WHBNYE", "WHBNGN", "WHBNBU", "WHBNVT", "WHBNGY", "WHRDOG", "WHRDYE", "WHRDGN", "WHRDBU",
    "WHRDVT", "WHRDGY", "WHOGYE", "WHOGGN", "WHOGBU", "WHOGVT", "WHOGGY", "WHYEGN", "WHYEBU",
    "WHYEVT", "WHYEGY", "WHGNBU", "WHGNVT", "WHGNGY", "WHBUVT", "WHBUGY", "WHVTGY",
    "WHBKBNRD", "WHBKBNOG", "WHBKBNYE", "WHBKBNGN", "WHBKBNBU", "WHBKBNVT", "WHBKBNGY",
    "WHBKRDOG", "WHBKRDYE", "WHBKRDGN", "WHBKRDBU", "WHBKRDVT", "WHBKRDGY", "WHBKOGYE",
    "WHBKOGGN", "WHBKOGBU", "WHBKOGVT", "WHBKOGGY", "WHBKYEGN", "WHBKYEBU", "WHBKYEVT",
    "WHBKYEGY", "WHBKGNBU", "WHBKGNVT", "WHBKGNGY", "WHBKBUVT", "WHBKBUGY", "WHBKVTGY",
    "WHBNRDOG", "WHBNRDYE", "WHBNRDGN", "WHBNRDBU", "WHBNRDVT", "WHBNRDGY", "WHBNOGYE",
    "WHBNOGGN", "WHBNOGBU", "WHBNOGVT", "WHBNOGGY", "WHBNYEGN", "WHBNYEBU", "WHBNYEVT",
    "WHBNYEGY", "WHBNGNBU", "WHBNGNVT",
)
# fmt: on
MIL_STD_681_SOURCE = (
    "MIL-STD-681 colour code by pin number, pins 1 to 100, as micro-D pigtail makers print it: "
    "Glenair, MIL-STD-681 Color Code Chart for Micro-D Connectors, "
    "https://www.glenair.com/micro-d/pdf/mil-std-681-color-code-chart.pdf"
)
SHIPPED_COLOUR_CODES = (
    ColourCode(
        "MIL-STD-681",
        "MIL-STD-681 (micro-D pigtail)",
        MIL_STD_681,
        MIL_STD_681_SOURCE,
        shipped=True,
    ),
)


@dataclass(frozen=True)
class Types:
    """The block types, models, interface types, harness kinds, pin terminations and pigtail
    colour codes of a project: the shipped ones, then those of `config/types.json`, each in the
    order of the file. `source` is the file that was read (None: the shipped names only)."""

    block_types: tuple[BlockType, ...] = SHIPPED_BLOCK_TYPES
    models: tuple[Named, ...] = SHIPPED_MODELS
    interface_types: tuple[InterfaceType, ...] = SHIPPED_INTERFACE_TYPES
    own_kinds: tuple[Named, ...] = SHIPPED_KINDS
    terminations: tuple[Termination, ...] = SHIPPED_TERMINATIONS
    source: Path | None = field(default=None, compare=False)
    harness_fields: tuple[HarnessField, ...] = ()  # the own fields of the harnesses (R74)
    colour_codes: tuple[ColourCode, ...] = SHIPPED_COLOUR_CODES  # pigtail colour codes (R94)
    joint_prefix: str = SHIPPED_JOINT_PREFIX  # the name of a new solder joint (R104 TPL-21)
    splice_prefix: str = SHIPPED_SPLICE_PREFIX  # the name of a new splice (roadmap R111)

    # ---- looking up -------------------------------------------------------------------------
    def block_type(self, key: str) -> BlockType:
        """The block type `key`; a type that no list has gets `fallback_block`."""
        return next((t for t in self.block_types if t.key == key), None) or fallback_block(key)

    def interface_type(self, key: str) -> InterfaceType:
        return next((t for t in self.interface_types if t.key == key), None) or (
            fallback_interface(key)
        )

    def model(self, key: str) -> Named | None:
        return next((m for m in self.models if m.key == key), None)

    def block_fields(self, key: str) -> tuple[FieldDef, ...]:
        """The own fields of the blocks of the type `key` (none for a type that no list has)."""
        return self.block_type(key).fields

    def interface_fields(self, key: str) -> tuple[FieldDef, ...]:
        return self.interface_type(key).fields

    def interface_lines(self, key: str) -> tuple[str, ...]:
        """The lines that a link of the interface type `key` must carry (R71; none: not
        checked)."""
        return self.interface_type(key).lines

    @property
    def harness_kinds(self) -> tuple[Named, ...]:
        """Every harness kind: the kinds with their own text (shipped and `harness_kinds`), then
        each model that has none (`PFM`: "PFM harness")."""
        out = list(self.own_kinds)
        keys = {k.key for k in out}
        for m in self.models:
            if m.key not in keys:
                out.append(Named(m.key, f"{m.name} harness", m.hidden, m.shipped))
                keys.add(m.key)
        return tuple(out)

    def kind(self, key: str) -> Named | None:
        return next((k for k in self.harness_kinds if k.key == key), None)

    def kind_keys(self) -> tuple[str, ...]:
        return tuple(k.key for k in self.harness_kinds)

    def kind_name(self, key: str) -> str | None:
        """The text of a harness kind (`flight model harness`), None for an unknown kind."""
        k = self.kind(key)
        return k.name if k is not None else None

    def fields_of_kind(self, kind: str | None) -> tuple[HarnessField, ...]:
        """The own fields of a harness of the kind `kind` (None: a harness with no kind has the
        fields of every kind only), in the order of the file."""
        return tuple(f for f in self.harness_fields if f.applies(kind))

    def harness_field(self, name: str) -> HarnessField | None:
        return next((f for f in self.harness_fields if f.name == name), None)

    def termination(self, key: str) -> Termination | None:
        return next((t for t in self.terminations if t.key == key), None)

    def termination_keys(self) -> tuple[str, ...]:
        return tuple(t.key for t in self.terminations)

    def colour_code(self, key: str | None) -> ColourCode | None:
        """The pigtail colour code `key` (R94); None for none or a name that no list has."""
        return next((c for c in self.colour_codes if c.key == key), None) if key else None

    def colour_code_keys(self) -> tuple[str, ...]:
        return tuple(c.key for c in self.colour_codes)

    def crimped(self, key: str | None) -> bool | None:
        """Whether the pin termination `key` is crimped; None for no termination or one that
        no list has (the plan then cannot tell)."""
        t = self.termination(key) if key else None
        return t.crimped if t is not None else None

    def model_keys(self) -> tuple[str, ...]:
        return tuple(m.key for m in self.models)

    def has_models(self, type_key: str, models: Iterable[str] = ()) -> bool:
        """Whether a block of the type has models: as its type says, and for a type that no
        list has, when the block lists some."""
        t = next((t for t in self.block_types if t.key == type_key), None)
        return t.models if t is not None else bool(tuple(models))

    def is_block_type(self, key: str) -> bool:
        return any(t.key == key for t in self.block_types)

    def is_interface_type(self, key: str) -> bool:
        return any(t.key == key for t in self.interface_types)

    def sort_models(self, models: Iterable[str]) -> tuple[str, ...]:
        """`models` in the order of the list, then those that no list has, in their order."""
        given = list(dict.fromkeys(models))
        order = {k: n for n, k in enumerate(self.model_keys())}
        return tuple(sorted(given, key=lambda m: (order.get(m, len(order)), given.index(m))))

    # ---- the choices of the Workbench ---------------------------------------------------------
    def offered_block_types(self, used: Iterable[str] = ()) -> tuple[BlockType, ...]:
        """The block types to choose from: those not hidden, and each of `used` (the types a
        file already uses, so a choice box can show them)."""
        wanted = list(dict.fromkeys(used))
        out = [t for t in self.block_types if not t.hidden or t.key in wanted]
        out += [fallback_block(k) for k in wanted if not self.is_block_type(k)]
        return tuple(out)

    def offered_interface_types(self, used: Iterable[str] = ()) -> tuple[InterfaceType, ...]:
        wanted = list(dict.fromkeys(used))
        out = [t for t in self.interface_types if not t.hidden or t.key in wanted]
        out += [fallback_interface(k) for k in wanted if not self.is_interface_type(k)]
        return tuple(out)

    def offered_models(self, used: Iterable[str] = ()) -> tuple[str, ...]:
        wanted = list(dict.fromkeys(used))
        out = [m.key for m in self.models if not m.hidden or m.key in wanted]
        return tuple(out + [k for k in wanted if k not in out])

    def offered_kinds(self, used: Iterable[str] = ()) -> tuple[str, ...]:
        wanted = [k for k in dict.fromkeys(used) if k]
        out = [k.key for k in self.harness_kinds if not k.hidden or k.key in wanted]
        return tuple(out + [k for k in wanted if k not in out])

    def offered_terminations(self, used: Iterable[str] = ()) -> tuple[str, ...]:
        wanted = [k for k in dict.fromkeys(used) if k]
        out = [t.key for t in self.terminations if not t.hidden or t.key in wanted]
        return tuple(out + [k for k in wanted if k not in out])

    def offered_colour_codes(self, used: Iterable[str] = ()) -> tuple[str, ...]:
        """The pigtail colour codes to choose from: those not hidden, and each of `used`."""
        wanted = [k for k in dict.fromkeys(used) if k]
        out = [c.key for c in self.colour_codes if not c.hidden or c.key in wanted]
        return tuple(out + [k for k in wanted if k not in out])

    # ---- the file -----------------------------------------------------------------------------
    def own(self) -> dict[str, Any]:
        """The content of `config/types.json` that gives these types (the entries that are not
        shipped, and the shipped ones that differ from the shipped values)."""
        return own_entries(self)


SHIPPED = Types()


def _what(v: object) -> str:
    if v is None:
        return "nothing"
    if isinstance(v, bool):
        return "true or false"
    if isinstance(v, (int, float)):
        return "a number"
    if isinstance(v, str):
        return "a text"
    if isinstance(v, Mapping):
        return "an object"
    if isinstance(v, list):
        return "a list"
    return "a value of another kind"


def check_name(path: str, v: object, kind: bool = False) -> str:
    """A name of the files (`NAME_PATTERN`; a model or harness kind: `KIND_PATTERN`). Raises
    `TypesError` with `path`."""
    if not isinstance(v, str):
        raise TypesError(f"{path}: give a name as a text, not {_what(v)}.")
    if kind:
        if not re.fullmatch(KIND_PATTERN, v):
            raise TypesError(
                f"{path}: give a name that is not empty, with no spaces at the ends, no comma, "
                'no line break and none of / \\ : * ? " < > | (it is also a folder name), and '
                "that does not start with a dot."
            )
    elif not re.fullmatch(NAME_PATTERN, v):
        raise TypesError(
            f"{path}: give a name that is not empty, with no spaces at the ends, no comma and no "
            "line break."
        )
    return v


def _object(path: str, v: object, keys: tuple[str, ...]) -> Mapping[str, Any]:
    if not isinstance(v, Mapping):
        raise TypesError(f"{path}: give an object, not {_what(v)}.")
    for k in v:
        if k not in keys:
            raise TypesError(f"{path}.{k}: unknown key; the keys are {', '.join(keys)}.")
    return v


def _bool(path: str, v: object) -> bool:
    if not isinstance(v, bool):
        raise TypesError(f"{path}: give true or false.")
    return v


def _colour(path: str, v: object) -> str:
    if not isinstance(v, str) or not re.fullmatch(COLOUR_PATTERN, v):
        raise TypesError(f"{path}: give a colour as #rrggbb, for example #2f5d8a.")
    return v.lower()


def _icon(path: str, v: object) -> str:
    if not isinstance(v, str):
        raise TypesError(f"{path}: give the name of a picture as a text, not {_what(v)}.")
    bad = check_icon(v)
    if bad is not None:
        raise TypesError(f"{path}: {bad}")
    return v


def _number(path: str, v: object, top: float) -> float:
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 < v <= top:
        raise TypesError(f"{path}: give a number above 0 and at most {top:g}.")
    return float(v)


def _label(path: str, v: object) -> str:
    if not isinstance(v, str) or not v.strip() or v != v.strip() or "\n" in v:
        raise TypesError(
            f"{path}: give a text that is not empty, with no spaces at the ends and no line break."
        )
    return v


def read_field(path: str, v: object, sums: bool = True) -> FieldDef:
    """One field definition of `fields` (`FIELD_KEYS`; without `sum` when not `sums`, as for an
    own field of the harnesses). Raises `TypesError` with `path`."""
    e = _object(path, v, FIELD_KEYS if sums else tuple(k for k in FIELD_KEYS if k != "sum"))
    if "name" not in e:
        raise TypesError(f"{path}.name: give the name of the field, such as Power.")
    name = check_name(f"{path}.name", e["name"])
    unit = _label(f"{path}.unit", e["unit"]) if "unit" in e else ""
    kind = e.get("kind", TEXT)
    if kind not in FIELD_KINDS:
        raise TypesError(f"{path}.kind: give {' or '.join(FIELD_KINDS)}.")
    total = _bool(f"{path}.sum", e["sum"]) if "sum" in e else False
    if total and kind != NUMBER:
        raise TypesError(f"{path}.sum: only a number field (kind: number) can be added up.")
    return FieldDef(name, unit, kind == NUMBER, total)


def _fields(path: str, v: object) -> tuple[FieldDef, ...]:
    if not isinstance(v, list):
        raise TypesError(f'{path}: give a list of fields, such as [{{"name": "Power"}}].')
    out: list[FieldDef] = []
    for i, entry in enumerate(v):
        f = read_field(f"{path}[{i}]", entry)
        if any(x.name == f.name for x in out):
            raise TypesError(f"{path}[{i}].name: the type has a field {f.name} already.")
        out.append(f)
    return tuple(out)


def read_harness_field(path: str, v: object, kinds: Iterable[str]) -> HarnessField:
    """One entry of `harness_fields` (`HARNESS_FIELD_KEYS`); each of its `kinds` must be a
    harness kind of `kinds`. Raises `TypesError` with `path`."""
    e = _object(path, v, HARNESS_FIELD_KEYS)
    f = read_field(path, {k: x for k, x in e.items() if k != "kinds"}, False)
    known = tuple(kinds)
    got: list[str] = []
    if "kinds" in e:
        if not isinstance(e["kinds"], list):
            raise TypesError(f'{path}.kinds: give a list of harness kinds, such as ["FM"].')
        for i, k in enumerate(e["kinds"]):
            name = check_name(f"{path}.kinds[{i}]", k, kind=True)
            if name not in known:
                raise TypesError(
                    f"{path}.kinds[{i}]: {name} is no harness kind of the project; the kinds "
                    f"are {', '.join(known)}."
                )
            if name in got:
                raise TypesError(f"{path}.kinds[{i}]: the kind {name} is in the list twice.")
            got.append(name)
    return HarnessField(f.name, f.unit, f.number, kinds=tuple(got))


def _harness_fields(data: Mapping[str, Any], kinds: Iterable[str]) -> tuple[HarnessField, ...]:
    v = data.get(HARNESS_FIELDS)
    if v is None:
        return ()
    path = f"{TYPES_FILE}: {HARNESS_FIELDS}"
    if not isinstance(v, list):
        raise TypesError(f'{path}: give a list of fields, such as [{{"name": "Serial number"}}].')
    known = tuple(kinds)
    out: list[HarnessField] = []
    for i, entry in enumerate(v):
        f = read_harness_field(f"{path}[{i}]", entry, known)
        if any(x.name == f.name for x in out):
            raise TypesError(f"{path}[{i}].name: the harnesses have a field {f.name} already.")
        out.append(f)
    return tuple(out)


def _section(data: Mapping[str, Any], name: str) -> Mapping[str, Any]:
    v = data.get(name)
    if v is None:
        return {}
    if not isinstance(v, Mapping):
        raise TypesError(f"{TYPES_FILE}: {name}: give an object of names, not {_what(v)}.")
    return v


def _block_type(key: object, entry: object, shipped: Mapping[str, BlockType]) -> BlockType:
    path = f"{TYPES_FILE}: block_types.{key}"
    k = check_name(path, key)
    e = _object(path, entry, BLOCK_TYPE_KEYS)
    base = shipped.get(k) or fallback_block(k, known=True)
    name = _label(f"{path}.name", e["name"]) if "name" in e else base.name
    return replace(
        base,
        name=name,
        models=_bool(f"{path}.models", e["models"]) if "models" in e else base.models,
        fill=_colour(f"{path}.fill", e["fill"]) if "fill" in e else base.fill,
        stroke=_colour(f"{path}.stroke", e["stroke"]) if "stroke" in e else base.stroke,
        icon=_icon(f"{path}.icon", e["icon"]) if "icon" in e else base.icon,
        fields=_fields(f"{path}.fields", e["fields"]) if "fields" in e else base.fields,
        new_name=base.new_name if base.shipped else _new_name(name),
        hidden=_bool(f"{path}.hidden", e["hidden"]) if "hidden" in e else base.hidden,
        known=True,
    )


def _dashes(path: str, v: object) -> tuple[float, ...]:
    if not isinstance(v, list):
        raise TypesError(f"{path}: give a list of lengths, such as [6, 3] ([] is a solid line).")
    return tuple(_number(f"{path}[{i}]", d, 50.0) for i, d in enumerate(v))


def read_lines(path: str, v: object) -> tuple[str, ...]:
    """The `lines` of an interface type (R71): a list of names (`NAME_PATTERN`), each once
    (case left out). Raises `TypesError` with `path`."""
    if not isinstance(v, list):
        raise TypesError(f'{path}: give a list of line names, such as ["TX+", "TX-", "GND"].')
    out: list[str] = []
    for i, name in enumerate(v):
        line = check_name(f"{path}[{i}]", name)
        if any(x.casefold() == line.casefold() for x in out):
            raise TypesError(f"{path}[{i}]: the type has a line {line} already.")
        out.append(line)
    return tuple(out)


def lines_from_text(text: str) -> tuple[str, ...]:
    """The lines that a person types in one box, separated by commas (`TX+, TX-, GND`); an
    empty text is no line, and an empty place between two commas is left out. Raises
    `TypesError`."""
    return read_lines("lines", [t.strip() for t in text.split(",") if t.strip()])


def _interface_type(
    key: object, entry: object, shipped: Mapping[str, InterfaceType]
) -> InterfaceType:
    path = f"{TYPES_FILE}: interface_types.{key}"
    k = check_name(path, key)
    e = _object(path, entry, INTERFACE_TYPE_KEYS)
    base = shipped.get(k) or fallback_interface(k, known=True)
    return replace(
        base,
        name=_label(f"{path}.name", e["name"]) if "name" in e else base.name,
        colour=_colour(f"{path}.colour", e["colour"]) if "colour" in e else base.colour,
        width=_number(f"{path}.width", e["width"], MAX_WIDTH) if "width" in e else base.width,
        dashes=_dashes(f"{path}.dashes", e["dashes"]) if "dashes" in e else base.dashes,
        fields=_fields(f"{path}.fields", e["fields"]) if "fields" in e else base.fields,
        lines=read_lines(f"{path}.lines", e["lines"]) if "lines" in e else base.lines,
        hidden=_bool(f"{path}.hidden", e["hidden"]) if "hidden" in e else base.hidden,
        known=True,
    )


def _named(data: Mapping[str, Any], name: str, shipped: tuple[Named, ...]) -> tuple[Named, ...]:
    out = {n.key: n for n in shipped}
    for key, entry in _section(data, name).items():
        path = f"{TYPES_FILE}: {name}.{key}"
        k = check_name(path, key, kind=True)
        e = _object(path, entry, NAMED_KEYS)
        base = out.get(k) or Named(k, k)
        out[k] = replace(
            base,
            name=_label(f"{path}.name", e["name"]) if "name" in e else base.name,
            hidden=_bool(f"{path}.hidden", e["hidden"]) if "hidden" in e else base.hidden,
        )
    return tuple(out.values())


def _terminations(data: Mapping[str, Any]) -> tuple[Termination, ...]:
    out = {t.key: t for t in SHIPPED_TERMINATIONS}
    for key, entry in _section(data, "terminations").items():
        path = f"{TYPES_FILE}: terminations.{key}"
        k = check_name(path, key)
        e = _object(path, entry, TERMINATION_KEYS)
        base = out.get(k) or Termination(k, k)
        out[k] = replace(
            base,
            name=_label(f"{path}.name", e["name"]) if "name" in e else base.name,
            crimped=_bool(f"{path}.crimped", e["crimped"]) if "crimped" in e else base.crimped,
            hidden=_bool(f"{path}.hidden", e["hidden"]) if "hidden" in e else base.hidden,
        )
    return tuple(out.values())


def read_colours(path: str, v: object) -> tuple[str, ...]:
    """The `colours` of a pigtail colour code (R94): a list of one or more WireViz colour codes
    (`BK`, `WHBKBN`), pin 1 first. Raises `TypesError` with `path`."""
    if not isinstance(v, list) or not v:
        raise TypesError(
            f'{path}: give a list of WireViz colour codes, pin 1 first, such as ["BK", "BN", "RD"].'
        )
    out: list[str] = []
    for i, c in enumerate(v):
        if (
            not isinstance(c, str)
            or not re.fullmatch(WIREVIZ_COLOUR_PATTERN, c)
            or any(c[j : j + 2] not in COLOUR_HEX for j in range(0, len(c), 2))
        ):
            raise TypesError(
                f"{path}[{i}] (pin {i + 1}): give a WireViz colour code such as BK, WH or WHBKBN "
                "(two capital letters for each colour, base colour first)."
            )
        out.append(c)
    return tuple(out)


def colours_from_text(text: str) -> tuple[str, ...]:
    """The colours of a code as a person types them in one box, pin 1 first, separated by commas
    or spaces (`BK, BN, RD` or `BK BN RD`); lower case is read as upper case. Raises
    `TypesError`."""
    return read_colours("colours", [t.upper() for t in re.split(r"[\s,;]+", text) if t])


def _colour_codes(data: Mapping[str, Any]) -> tuple[ColourCode, ...]:
    out = {c.key: c for c in SHIPPED_COLOUR_CODES}
    for key, entry in _section(data, "colour_codes").items():
        path = f"{TYPES_FILE}: colour_codes.{key}"
        k = check_name(path, key)
        e = _object(path, entry, COLOUR_CODE_KEYS)
        base = out.get(k)
        if base is None and "colours" not in e:
            raise TypesError(f'{path}.colours: give the colours of the pins, such as ["BK", "BN"].')
        base = base or ColourCode(k, k)
        out[k] = replace(
            base,
            name=_label(f"{path}.name", e["name"]) if "name" in e else base.name,
            colours=read_colours(f"{path}.colours", e["colours"])
            if "colours" in e
            else (base.colours),
            source=_label(f"{path}.source", e["source"]) if "source" in e else base.source,
            hidden=_bool(f"{path}.hidden", e["hidden"]) if "hidden" in e else base.hidden,
        )
    return tuple(out.values())


def from_dict(raw: object, source: Path | None = None) -> Types:
    """The types of the parsed content of `config/types.json`: the shipped ones with the entries
    of `raw` added or applied. Raises `TypesError` with the path of a value that is not correct."""
    data = _object(TYPES_FILE, raw, TOP_KEYS)
    blocks = {t.key: t for t in SHIPPED_BLOCK_TYPES}
    for key, entry in _section(data, "block_types").items():
        t = _block_type(key, entry, blocks)
        blocks[t.key] = t
    lines = {t.key: t for t in SHIPPED_INTERFACE_TYPES}
    for key, entry in _section(data, "interface_types").items():
        it = _interface_type(key, entry, lines)
        lines[it.key] = it
    out = Types(
        tuple(blocks.values()),
        _named(data, "models", SHIPPED_MODELS),
        tuple(lines.values()),
        _named(data, "harness_kinds", SHIPPED_KINDS),
        _terminations(data),
        source,
        colour_codes=_colour_codes(data),
    )
    fields = _harness_fields(data, out.kind_keys())
    if fields:
        out = replace(out, harness_fields=fields)
    if JOINT_PREFIX in data:
        out = replace(out, joint_prefix=check_joint_prefix(data[JOINT_PREFIX]))
    if SPLICE_PREFIX in data:
        out = replace(
            out,
            splice_prefix=check_joint_prefix(
                data[SPLICE_PREFIX], f"{TYPES_FILE}: {SPLICE_PREFIX}", "splice"
            ),
        )
    return out


def check_joint_prefix(
    v: object, path: str = f"{TYPES_FILE}: {JOINT_PREFIX}", what: str = "joint"
) -> str:
    """`v` as the first letters of the name of a new solder joint (R104 TPL-21) or, with `what`
    "splice", of a new splice (R111): a letter first, then letters, digits, `_`, `+` or `-`, and
    no digit at the end. Raises `TypesError` that names `path`."""
    if not isinstance(v, str) or not re.match(JOINT_PREFIX_PATTERN, v):
        example = "SJ" if what == "joint" else "SP"
        raise TypesError(
            f"{path}: give the first letters of a {what} name, such as {example} (a letter "
            "first, then "
            f"letters, digits, _ + or -, no digit at the end), not "
            f"{repr(v) if isinstance(v, str) else _what(v)}"
        )
    return v


def with_joint_prefix(types: Types, prefix: str) -> Types:
    """The types with the joint name prefix `prefix` (checked; R104 TPL-21)."""
    return replace(types, joint_prefix=check_joint_prefix(prefix.strip(), JOINT_PREFIX))


def with_splice_prefix(types: Types, prefix: str) -> Types:
    """The types with the splice name prefix `prefix` (checked; roadmap R111)."""
    return replace(types, splice_prefix=check_joint_prefix(prefix.strip(), SPLICE_PREFIX, "splice"))


def prefix_case_twin(before: Types, after: Types, what: str) -> str | None:
    """A warning when the new joint (`what` "joint") or splice prefix of `after` equals, apart
    from case, the prefix before it or the other prefix (`sj` over `SJ`, HF8-10, D4); None when
    it does not. The harnesses keep their names; a new name never differs from one of the
    harness only in case (`HarnessDoc.next_id`)."""
    if what == "joint":
        new, old, other, other_what = (
            after.joint_prefix,
            before.joint_prefix,
            after.splice_prefix,
            "splice",
        )
    else:
        new, old, other, other_what = (
            after.splice_prefix,
            before.splice_prefix,
            after.joint_prefix,
            "joint",
        )
    for there, which in ((old, f"the {what} prefix before"), (other, f"the {other_what} prefix")):
        if there != new and there.casefold() == new.casefold():
            return (
                f"{new} differs from {there} ({which}) only in case. A new {what} takes a "
                f"number that is free in either case, so no harness holds {new}1 beside "
                f"{there}1, but labels read in capitals show {new}<n> and {there}<n> alike. "
                f"Use {there}, or give other letters."
            )
    return None


def types_path(config_dir: Path | None) -> Path | None:
    return None if config_dir is None else Path(config_dir) / TYPES_FILE


def load_types(config_dir: str | Path | None) -> Types:
    """The types of the config folder `config_dir`: the shipped ones when there is no folder or
    no `types.json` in it. Raises `TypesError` for a file that cannot be read."""
    if config_dir is None:
        return SHIPPED
    path = Path(config_dir) / TYPES_FILE
    if not path.is_file():
        return SHIPPED
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise TypesError(
            f"{TYPES_FILE}, line {exc.lineno}, column {exc.colno}: not valid JSON: {exc.msg}."
        ) from exc
    except UnicodeDecodeError as exc:
        raise TypesError(f"{TYPES_FILE}: the file is not UTF-8 text. Save it as UTF-8.") from exc
    except OSError as exc:
        raise TypesError(f"{TYPES_FILE}: cannot be read ({exc.strerror or exc}).") from exc
    return from_dict(raw, path)


def _own_block(t: BlockType, base: BlockType | None) -> dict[str, Any] | None:
    """The entry of `config/types.json` for the block type `t` (None: as shipped)."""
    ref = base or fallback_block(t.key, known=True)
    e: dict[str, Any] = {}
    if t.name != ref.name:
        e["name"] = t.name
    if t.models != ref.models or (base is None and t.models):
        e["models"] = t.models
    if t.fill != ref.fill:
        e["fill"] = t.fill
    if t.stroke != ref.stroke:
        e["stroke"] = t.stroke
    if t.icon != ref.icon:
        e["icon"] = t.icon
    if t.fields != ref.fields:
        e["fields"] = [f.to_dict() for f in t.fields]
    if t.hidden:
        e["hidden"] = True
    return e if e or base is None else None


def _plain(v: float) -> float | int:
    return int(v) if float(v).is_integer() else v


def _own_line(t: InterfaceType, base: InterfaceType | None) -> dict[str, Any] | None:
    ref = base or fallback_interface(t.key, known=True)
    e: dict[str, Any] = {}
    if t.name != ref.name:
        e["name"] = t.name
    if t.colour != ref.colour:
        e["colour"] = t.colour
    if t.width != ref.width:
        e["width"] = _plain(t.width)
    if t.dashes != ref.dashes:
        e["dashes"] = [_plain(d) for d in t.dashes]
    if t.fields != ref.fields:
        e["fields"] = [f.to_dict() for f in t.fields]
    if t.lines != ref.lines:
        e["lines"] = list(t.lines)
    if t.hidden:
        e["hidden"] = True
    return e if e or base is None else None


def _own_named(n: Named, base: Named | None) -> dict[str, Any] | None:
    e: dict[str, Any] = {}
    if n.name != (base.name if base else n.key):
        e["name"] = n.name
    if n.hidden:
        e["hidden"] = True
    return e if e or base is None else None


def _own_termination(t: Termination, base: Termination | None) -> dict[str, Any] | None:
    e: dict[str, Any] = {}
    if t.name != (base.name if base else t.key):
        e["name"] = t.name
    if t.crimped != (base.crimped if base else True):
        e["crimped"] = t.crimped
    if t.hidden:
        e["hidden"] = True
    return e if e or base is None else None


def _own_code(c: ColourCode, base: ColourCode | None) -> dict[str, Any] | None:
    e: dict[str, Any] = {}
    if c.name != (base.name if base else c.key):
        e["name"] = c.name
    if base is None or c.colours != base.colours:
        e["colours"] = list(c.colours)
    if c.source != (base.source if base else ""):
        e["source"] = c.source
    if c.hidden:
        e["hidden"] = True
    return e if e or base is None else None


def own_entries(types: Types) -> dict[str, Any]:
    """The content of `config/types.json` that gives `types`: each entry that is not shipped,
    and each shipped one with the fields that differ from the shipped values. Sections with no
    entry are left out."""
    sections: dict[str, dict[str, Any]] = {
        "block_types": {},
        "models": {},
        "interface_types": {},
        "harness_kinds": {},
        "terminations": {},
        "colour_codes": {},
    }
    ship_b = {t.key: t for t in SHIPPED_BLOCK_TYPES}
    for t in types.block_types:
        if (e := _own_block(t, ship_b.get(t.key))) is not None:
            sections["block_types"][t.key] = e
    ship_m = {n.key: n for n in SHIPPED_MODELS}
    for n in types.models:
        if (e := _own_named(n, ship_m.get(n.key))) is not None:
            sections["models"][n.key] = e
    ship_l = {t.key: t for t in SHIPPED_INTERFACE_TYPES}
    for it in types.interface_types:
        if (e := _own_line(it, ship_l.get(it.key))) is not None:
            sections["interface_types"][it.key] = e
    ship_k = {n.key: n for n in SHIPPED_KINDS}
    for n in types.own_kinds:
        if (e := _own_named(n, ship_k.get(n.key))) is not None:
            sections["harness_kinds"][n.key] = e
    ship_t = {t.key: t for t in SHIPPED_TERMINATIONS}
    for term in types.terminations:
        if (e := _own_termination(term, ship_t.get(term.key))) is not None:
            sections["terminations"][term.key] = e
    ship_c = {c.key: c for c in SHIPPED_COLOUR_CODES}
    for code in types.colour_codes:
        if (e := _own_code(code, ship_c.get(code.key))) is not None:
            sections["colour_codes"][code.key] = e
    out: dict[str, Any] = {k: v for k, v in sections.items() if v}
    if types.harness_fields:
        out[HARNESS_FIELDS] = [f.to_dict() for f in types.harness_fields]
    if types.joint_prefix != SHIPPED_JOINT_PREFIX:
        out[JOINT_PREFIX] = types.joint_prefix
    if types.splice_prefix != SHIPPED_SPLICE_PREFIX:
        out[SPLICE_PREFIX] = types.splice_prefix
    return out


def dump_types(types: Types) -> str:
    """The text of `config/types.json` for `types` (the same types always give the same text)."""
    return json.dumps(own_entries(types), indent=2, ensure_ascii=False) + "\n"


def types_json_schema() -> dict[str, Any]:
    """The JSON Schema (draft 2020-12) of the optional `config/types.json`."""
    hidden = {"type": "boolean", "description": "true: not offered in the Workbench choices."}
    label = {"type": "string", "description": "The text a person reads (default: the key)."}
    colour = {"type": "string", "pattern": COLOUR_PATTERN}
    named = {
        "type": "object",
        "additionalProperties": False,
        "properties": {"name": label, "hidden": hidden},
    }
    field_props: dict[str, Any] = {
        "name": {"type": "string", "pattern": NAME_PATTERN},
        "unit": {"type": "string", "description": "The unit of the value (W, kg, ...)."},
        "kind": {"enum": list(FIELD_KINDS), "description": "text (default) or number."},
    }

    def fields_of(what: str, summed: str) -> dict[str, Any]:
        props = dict(field_props)
        props["sum"] = {
            "type": "boolean",
            "description": f"A number field added up {summed} in the outputs.",
        }
        return {
            "type": "array",
            "description": f"The own fields of its {what} (fields: in system.blocks.yaml); none "
            "is built in and no value is checked.",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["name"],
                "properties": props,
            },
        }

    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "Harness Design Studio config/types.json",
        "description": "The block types, models, interface types, harness kinds, pin "
        "terminations and pigtail colour codes of a project "
        "(added to the shipped ones, which an entry of the same key renames, recolours or hides).",
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "block_types": {
                "type": "object",
                "propertyNames": {"pattern": NAME_PATTERN},
                "additionalProperties": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "name": label,
                        "models": {
                            "type": "boolean",
                            "description": "true: its blocks have models (one harness per "
                            "common model); false: it serves every model.",
                        },
                        "fill": colour,
                        "stroke": colour,
                        "icon": {
                            "type": "string",
                            "description": "The picture of its blocks: a picture of the tool, "
                            "or the file name of an SVG picture in config/icons/.",
                            "anyOf": [
                                {"enum": list(SHIPPED_PICTURES)},
                                {"pattern": FILE_PATTERN},
                            ],
                        },
                        "fields": fields_of("blocks", "per subsystem"),
                        "hidden": hidden,
                    },
                },
            },
            "models": {
                "type": "object",
                "propertyNames": {"pattern": KIND_PATTERN},
                "additionalProperties": named,
            },
            "interface_types": {
                "type": "object",
                "propertyNames": {"pattern": NAME_PATTERN},
                "additionalProperties": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "name": label,
                        "colour": colour,
                        "width": {"type": "number", "exclusiveMinimum": 0, "maximum": MAX_WIDTH},
                        "dashes": {
                            "type": "array",
                            "items": {"type": "number", "exclusiveMinimum": 0, "maximum": 50},
                        },
                        "fields": fields_of("interfaces", "over the links of each block"),
                        "lines": {
                            "type": "array",
                            "description": "The lines that a link of the type must carry, as "
                            "the team names them (blocks verify: link-line-missing); none is "
                            "built in.",
                            "items": {"type": "string", "pattern": NAME_PATTERN},
                            "uniqueItems": True,
                        },
                        "hidden": hidden,
                    },
                },
            },
            "harness_kinds": {
                "type": "object",
                "propertyNames": {"pattern": KIND_PATTERN},
                "additionalProperties": named,
            },
            JOINT_PREFIX: {
                "type": "string",
                "pattern": JOINT_PREFIX_PATTERN,
                "description": "The first letters of the name of a new solder joint (SJ gives "
                "SJ1, SJ2, ...; default S). The joints of a file keep their names.",
            },
            SPLICE_PREFIX: {
                "type": "string",
                "pattern": JOINT_PREFIX_PATTERN,
                "description": "The first letters of the name of a new splice (SP gives SP1, "
                "SP2, ...; default S). The splices of a file keep their names.",
            },
            HARNESS_FIELDS: {
                "type": "array",
                "description": "The own fields of the harnesses (harness.fields in the sidecar); "
                "none is built in and no value is checked.",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["name"],
                    "properties": {
                        **field_props,
                        "kinds": {
                            "type": "array",
                            "items": {"type": "string", "pattern": KIND_PATTERN},
                            "uniqueItems": True,
                            "description": "The harness kinds that have the field (none: every "
                            "kind).",
                        },
                    },
                },
            },
            "terminations": {
                "type": "object",
                "propertyNames": {"pattern": NAME_PATTERN},
                "additionalProperties": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "name": label,
                        "crimped": {
                            "type": "boolean",
                            "description": "true (the default): crimped, the plan shows the "
                            "crimp tool of the contact part; false: no crimp tool (as solder).",
                        },
                        "hidden": hidden,
                    },
                },
            },
            "colour_codes": {
                "type": "object",
                "description": "Pigtail colour codes (R94): the WireViz colour code of the lead "
                "of each pin, pin 1 first; a connector names its code in the sidecar "
                "(connectors.<c>.pigtail). The shipped MIL-STD-681 gives pins 1 to 100.",
                "propertyNames": {"pattern": NAME_PATTERN},
                "additionalProperties": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "name": label,
                        "colours": {
                            "type": "array",
                            "minItems": 1,
                            "description": "The WireViz colour code of each pin, pin 1 first "
                            "(WHBKBN: white with black and brown stripes).",
                            "items": {"type": "string", "pattern": WIREVIZ_COLOUR_PATTERN},
                        },
                        "source": {
                            "type": "string",
                            "description": "Where the list comes from (a standard, a data sheet).",
                        },
                        "hidden": hidden,
                    },
                },
            },
        },
    }


# ---- edits (each returns new types; `hds.types_edit` carries them through the files) ---------
Item = BlockType | InterfaceType | Named | Termination | ColourCode


def _items(types: Types, section: str) -> tuple[Item, ...]:
    if section == "block_types":
        return types.block_types
    if section == "interface_types":
        return types.interface_types
    if section == "models":
        return types.models
    if section == "harness_kinds":
        return types.own_kinds
    if section == "terminations":
        return types.terminations
    if section == "colour_codes":
        return types.colour_codes
    raise TypesError(f"{section}: not a section; the sections are {', '.join(SECTIONS)}.")


def _with(types: Types, section: str, items: Iterable[Item]) -> Types:
    got = tuple(items)
    if section == "block_types":
        return replace(types, block_types=tuple(x for x in got if isinstance(x, BlockType)))
    if section == "interface_types":
        return replace(types, interface_types=tuple(x for x in got if isinstance(x, InterfaceType)))
    if section == "terminations":
        return replace(types, terminations=tuple(x for x in got if isinstance(x, Termination)))
    if section == "colour_codes":
        return replace(types, colour_codes=tuple(x for x in got if isinstance(x, ColourCode)))
    named = tuple(x for x in got if isinstance(x, Named))
    if section == "models":
        return replace(types, models=named)
    return replace(types, own_kinds=named)


def section_of_kind(types: Types, key: str) -> str:
    """The section that holds the harness kind `key`: `models` for a model (each model is a
    kind), else `harness_kinds`."""
    return "models" if types.model(key) is not None else "harness_kinds"


def item(types: Types, section: str, key: str) -> Item | None:
    return next((x for x in _items(types, section) if x.key == key), None)


def _check_folder_name(section: str, key: str) -> None:
    """A new model or harness kind is also a folder name (`config/kinds/<kind>/`): refuse one
    that Windows keeps for a device. A types.json that holds one already still opens."""
    if section in ("models", "harness_kinds") and windows_device(key) is not None:
        raise TypesError(f"{section}.{key}: {device_name_message(key)}")


def _case_twin(types: Types, section: str, key: str, old: str | None = None) -> None:
    """HF6-19 (D11): refuse a new key that equals an entry of the section apart from case
    (`eqm` beside `EQM`), since models and types are compared exactly. Models and harness kinds
    are one name space. `old` is the entry being renamed (`fm` to `FM` is fine). A types.json
    that holds such a pair already still opens."""
    kinds = ("models", "harness_kinds")
    for s in kinds if section in kinds else (section,):
        for x in _items(types, s):
            if x.key not in (key, old) and x.key.casefold() == key.casefold():
                raise TypesError(
                    f"{section}.{key}: {x.key} is there already ({s}), the same name in other "
                    f"case; use {x.key} or give another name."
                )


def put(types: Types, section: str, new: Item) -> Types:
    """The types with the entry `new` of `section`: in place of the entry of the same key, else
    added at the end. The key is checked as a name of the section."""
    check_name(f"{section}.{new.key}", new.key, kind=section in ("models", "harness_kinds"))
    items = list(_items(types, section))
    keys = [x.key for x in items]
    if new.key not in keys:
        _check_folder_name(section, new.key)
        _case_twin(types, section, new.key)
    if new.key in keys:
        items[keys.index(new.key)] = new
    else:
        items.append(new)
    return _with(types, section, items)


def remove(types: Types, section: str, key: str) -> Types:
    """The types without the entry `key`: a shipped entry is hidden (the tool keeps it), an own
    entry goes."""
    x = item(types, section, key)
    if x is None:
        raise TypesError(f"{key}: {section} has no entry of that name.")
    if x.shipped:
        return put(types, section, replace(x, hidden=True))
    out = _with(types, section, (y for y in _items(types, section) if y.key != key))
    if section in ("models", "harness_kinds") and key not in out.kind_keys():
        out = _rekind_fields(out, key, None)
    return out


def _rekind_fields(types: Types, old: str, new: str | None) -> Types:
    """The types with the harness kind `old` in the `kinds` of the harness fields named `new`
    (None: taken out; a field that had only that kind goes too, as no harness has it now)."""
    out: list[HarnessField] = []
    for f in types.harness_fields:
        if old not in f.kinds:
            out.append(f)
            continue
        named = [new if k == old else k for k in f.kinds]
        kinds = tuple(dict.fromkeys(k for k in named if k is not None))
        if kinds:
            out.append(replace(f, kinds=kinds))
    return replace(types, harness_fields=tuple(out))


def rename(types: Types, section: str, old: str, new: str) -> Types:
    """The types with the entry `old` named `new`, in its place. A shipped entry stays hidden
    and its copy takes the new key (with its text, unless the text was the key). When `new` is
    already an entry, the two become one: `old` goes (hidden when shipped). A model takes its
    harness kind entry of the same key along."""
    x = item(types, section, old)
    if x is None:
        raise TypesError(f"{old}: {section} has no entry of that name.")
    check_name(f"{section}.{new}", new, kind=section in ("models", "harness_kinds"))
    if new == old:
        return types
    if item(types, section, new) is None:
        _check_folder_name(section, new)
        _case_twin(types, section, new, old)
    if item(types, section, new) is not None:
        out = remove(types, section, old)
    else:
        moved = replace(x, key=new, shipped=False, hidden=False)
        if x.name == old:
            moved = replace(moved, name=new)
        if isinstance(moved, BlockType) and not x.shipped:
            moved = replace(moved, new_name=_new_name(moved.name))
        items = list(_items(types, section))
        at = [y.key for y in items].index(old)
        if x.shipped:
            items[at] = replace(x, hidden=True)
            items.append(moved)
        else:
            items[at] = moved
        out = _with(types, section, items)
    if section == "models" and item(out, "harness_kinds", old) is not None:
        out = rename(out, "harness_kinds", old, new)
    if section in ("models", "harness_kinds"):
        out = _rekind_fields(out, old, new)
    return out


def with_colours(
    types: Types, key: str, colours: Iterable[str], source: str | None = None
) -> Types:
    """The types with the colours of the pigtail colour code `key` set (R94), pin 1 first; a code
    that is not there is added. `source` (None: kept) says where the list comes from. The colours
    are checked as `read_colours` checks them."""
    x = item(types, "colour_codes", key)
    base = x if isinstance(x, ColourCode) else ColourCode(key, key)
    got = read_colours("colours", list(colours))
    text = base.source if source is None else source.strip()
    if text:
        _label("source", text)
    return put(types, "colour_codes", replace(base, colours=got, source=text))


def with_lines(types: Types, key: str, lines: Iterable[str]) -> Types:
    """The types with the lines of the interface type `key` set (R71; none: not checked). The
    names are checked as `read_lines` checks them."""
    x = item(types, "interface_types", key)
    if not isinstance(x, InterfaceType):
        raise TypesError(f"{key}: interface_types has no entry of that name.")
    return put(types, "interface_types", replace(x, lines=read_lines("lines", list(lines))))


# ---- the own fields of a type (R48; `hds.types_edit` carries a rename through the diagram) ----
FIELD_SECTIONS = ("block_types", "interface_types")


def _typed(types: Types, section: str, key: str) -> BlockType | InterfaceType:
    if section not in FIELD_SECTIONS:
        raise TypesError(f"{section}: only block types and interface types have fields.")
    x = item(types, section, key)
    if not isinstance(x, (BlockType, InterfaceType)):
        raise TypesError(f"{key}: {section} has no entry of that name.")
    return x


def with_fields(types: Types, section: str, key: str, fields: Iterable[FieldDef]) -> Types:
    """The types with the fields of the type `key` of `section` set to `fields` (checked: names
    of the files, each once, a sum only on a number field)."""
    x = _typed(types, section, key)
    got = tuple(fields)
    for f in got:
        check_name(f"{section}.{key}.fields", f.name)
        if f.unit:
            _label(f"{section}.{key}.fields.{f.name}.unit", f.unit)
        if f.sum and not f.number:
            raise TypesError(f"{f.name}: only a number field can be added up.")
    names = [f.name for f in got]
    twice = next((n for n in names if names.count(n) > 1), None)
    if twice is not None:
        raise TypesError(f"{key}: the type has the field {twice} twice.")
    return put(types, section, replace(x, fields=got))


def rename_field(types: Types, section: str, key: str, old: str, new: str) -> Types:
    """The types with the field `old` of the type `key` named `new`, in its place."""
    x = _typed(types, section, key)
    if not any(f.name == old for f in x.fields):
        raise TypesError(f"{old}: the type {key} has no field of that name.")
    if new != old and any(f.name == new for f in x.fields):
        raise TypesError(f"{new}: the type {key} has a field of that name already.")
    return with_fields(
        types, section, key, (replace(f, name=new) if f.name == old else f for f in x.fields)
    )


def remove_field(types: Types, section: str, key: str, name: str) -> Types:
    x = _typed(types, section, key)
    if not any(f.name == name for f in x.fields):
        raise TypesError(f"{name}: the type {key} has no field of that name.")
    return with_fields(types, section, key, (f for f in x.fields if f.name != name))


def field_text(value: str | int | float | None, unit: str = "") -> str:
    """The value of an own field as a cell: `412.5 g`, `SN-0042`; "" for no value."""
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    text = f"{round(float(value), 6):.6f}".rstrip("0").rstrip(".")
    text = "0" if text in ("", "-0") else text
    return f"{text} {unit}" if unit else text


# ---- the own fields of the harnesses (R74; `hds.types_edit` carries a rename to the sidecars) --
def with_harness_fields(types: Types, fields: Iterable[HarnessField]) -> Types:
    """The types with the own fields of the harnesses set to `fields` (checked: names of the
    files, each once, no sum, each kind a harness kind of the types)."""
    got = tuple(fields)
    kinds = types.kind_keys()
    for f in got:
        read_harness_field(f"{HARNESS_FIELDS}.{f.name}", f.to_dict(), kinds)
        if f.sum:
            raise TypesError(f"{f.name}: a field of the harnesses is not added up.")
    names = [f.name for f in got]
    twice = next((n for n in names if names.count(n) > 1), None)
    if twice is not None:
        raise TypesError(f"The harnesses have the field {twice} twice.")
    return replace(types, harness_fields=got)


def rename_harness_field(types: Types, old: str, new: str) -> Types:
    """The types with the harness field `old` named `new`, in its place."""
    if types.harness_field(old) is None:
        raise TypesError(f"{old}: the harnesses have no field of that name.")
    if new != old and types.harness_field(new) is not None:
        raise TypesError(f"{new}: the harnesses have a field of that name already.")
    return with_harness_fields(
        types, (replace(f, name=new) if f.name == old else f for f in types.harness_fields)
    )


def remove_harness_field(types: Types, name: str) -> Types:
    if types.harness_field(name) is None:
        raise TypesError(f"{name}: the harnesses have no field of that name.")
    return with_harness_fields(types, (f for f in types.harness_fields if f.name != name))
