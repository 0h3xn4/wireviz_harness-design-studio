# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The words of `config/types.json` (`TYPES_FILE`, the sections and keys, the patterns of a name),
its error (`TypesError`), the entries of its sections (`FieldDef`, `HarnessField`, `BlockType`,
`InterfaceType`, `Named`, `Termination`, `ColourCode`), the style of a name that no list has
(`fallback_block`, `fallback_interface`), the shipped names, `Types` (what a project uses) and
the entries that differ from the shipped ones (`own_entries`).

The base of `hds.vocabulary` (roadmap R137): it imports no other module of the package."""

from __future__ import annotations

import zlib
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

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
INTERFACE_TYPE_KEYS = (
    "name", "colour", "width", "dashes", "fields", "lines", "shield", "category", "hidden",
)  # fmt: skip
# The shield that every link of an interface type must have (roadmap R145, `shield`): an overall
# shield on the cables of its wires, or a shield on each of its twisted groups. None is shipped:
# a type without the key is not checked (rule 5).
SHIELD = "shield"
OVERALL, PAIRS = "overall", "pairs"
SHIELDS = (OVERALL, PAIRS)
# The category of the links of an interface type (decision D5 of the harness proposer,
# `category`): a name as `config/segregation.json` `category_pairs_to_separate` names it, such
# as power or signal. Propose harnesses judges *Power and signals apart* by it, before any
# library device exists; without it, by the pin roles of the box connectors. None is shipped.
CATEGORY = "category"
FIELD_KEYS = ("name", "unit", "kind", "sum")  # one own field of a block or interface type (R48)
TEXT, NUMBER = "text", "number"
FIELD_KINDS = (TEXT, NUMBER)
# Whether the harnesses of a kind take a box connector alone (roadmap R141, HF5-28): two of the
# kind on one box connector give `box-connector-shared`. Default: a model does, another kind not.
ALONE_ON_BOX = "alone_on_box"
NAMED_KEYS = ("name", "hidden")  # a model
KIND_KEYS = (*NAMED_KEYS, ALONE_ON_BOX)  # a harness kind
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
    # the shield that a link of the type must have (R145): `overall`, `pairs`; None = not checked
    shield: str | None = None
    # the category of its links (D5): a name of config/segregation.json; None = not said
    category: str | None = None


@dataclass(frozen=True)
class Named:
    """A model or a harness kind: the value of the file and the text a person reads.
    `alone_on_box` (roadmap R141, a harness kind only) is the team's word on whether its
    harnesses take a box connector alone (None: not said, the default holds;
    `Types.alone_on_box`)."""

    key: str
    name: str
    hidden: bool = False
    shipped: bool = False
    alone_on_box: bool | None = None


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


def automatic_dashes(key: str) -> tuple[float, ...]:
    """The dash pattern of the interface type `key` when its entry names none (no `dashes` key):
    the shipped pattern of a shipped type, else the pattern of its own (`fallback_interface`).
    An empty Dashes field of the Types window means this pattern (REC-18)."""
    for t in SHIPPED_INTERFACE_TYPES:
        if t.key == key:
            return t.dashes
    return fallback_interface(key).dashes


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
# It is MIL-STD-681F w/Change 1 Table I taken in order (checked for all 100 pins, VAL1-05). It is
# NOT the code of the MIL-DTL-83513/3 pigtail leads from pin 11 on: see MIL_DTL_83513_3 below.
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
    "MIL-STD-681F w/Change 1 Table I, taken in order for pins 1 to 100 (one code per pin, no "
    "repeat), as micro-D pigtail makers print it: Glenair, MIL-STD-681 Color Code Chart for "
    "Micro-D Connectors, https://www.glenair.com/micro-d/pdf/mil-std-681-color-code-chart.pdf. "
    "Not the lead colours of MIL-DTL-83513/3 from pin 11 on (note 5 there repeats every 10 pins: "
    "use the code MIL-DTL-83513/3 for those parts)"
)
# MIL-DTL-83513/3K w/Amendment 1 (27 Jul 2026), note 5: the pigtail leads are coded by MIL-STD-681
# system I, "except the appropriate color code shall be the individual contact cavity number
# minus 1 for contact positions 1 through 10 only, 11 through 20, etc." (examples in the note: pin
# 21 = 0, pin 77 = 6, pin 100 = 9). The digits of system I: 0 black, 1 brown, 2 red, 3 orange,
# 4 yellow, 5 green, 6 blue, 7 violet, 8 gray, 9 white. So pins 1 to 10 are the same as
# MIL_STD_681, and from pin 11 on the ten colours repeat (VAL1-05).
_DIGITS = ("BK", "BN", "RD", "OG", "YE", "GN", "BU", "VT", "GY", "WH")
MIL_DTL_83513_3 = _DIGITS * 10
MIL_DTL_83513_3_SOURCE = (
    "MIL-DTL-83513/3K w/Amendment 1 (27 Jul 2026), note 5: MIL-STD-681 system I, colour = "
    "contact cavity number minus 1, repeating every 10 contacts (pin 11 black, pin 21 black, "
    "pin 77 blue, pin 100 white)"
)
SHIPPED_COLOUR_CODES = (
    ColourCode(
        "MIL-STD-681",
        "MIL-STD-681 Table I order, as printed by Glenair (no repeat)",
        MIL_STD_681,
        MIL_STD_681_SOURCE,
        shipped=True,
    ),
    ColourCode(
        "MIL-DTL-83513/3",
        "MIL-DTL-83513/3 note 5 (cavity number minus 1, repeats every 10)",
        MIL_DTL_83513_3,
        MIL_DTL_83513_3_SOURCE,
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

    def interface_shield(self, key: str) -> str | None:
        """The shield that a link of the interface type `key` must have (R145: `overall` or
        `pairs`; None: not checked)."""
        return self.interface_type(key).shield

    def interface_category(self, key: str) -> str | None:
        """The category of the links of the interface type `key` (D5: a name of
        config/segregation.json, such as power; None: not said)."""
        return self.interface_type(key).category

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

    def alone_on_box(self, kind: str | None) -> bool:
        """Whether harnesses of the kind `kind` take a box connector alone (roadmap R141), so
        that two of them on one box connector give `box-connector-shared`: as the entry of the
        kind under `harness_kinds` says, else true for a model (`FM`, `EM`, a model of
        `config/types.json`) and false for another kind (a test harness such as `TVAC`) and for
        no kind."""
        if kind is None:
            return False
        own = next((k for k in self.own_kinds if k.key == kind), None)
        if own is not None and own.alone_on_box is not None:
            return own.alone_on_box
        return self.model(kind) is not None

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
    if t.shield != ref.shield and t.shield is not None:
        e[SHIELD] = t.shield
    if t.category != ref.category and t.category is not None:
        e[CATEGORY] = t.category
    if t.hidden:
        e["hidden"] = True
    return e if e or base is None else None


def _own_named(n: Named, base: Named | None, alone: bool | None = None) -> dict[str, Any] | None:
    """The entry of a model or harness kind; `alone`: its `alone_on_box` to write (None: none,
    as it is the default)."""
    e: dict[str, Any] = {}
    if n.name != (base.name if base else n.key):
        e["name"] = n.name
    if n.hidden:
        e["hidden"] = True
    if alone is not None:
        e[ALONE_ON_BOX] = alone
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
        # written when it differs from the default: true for a model, false else (R141)
        alone = n.alone_on_box
        if alone is not None and alone == (types.model(n.key) is not None):
            alone = None
        if (e := _own_named(n, ship_k.get(n.key), alone)) is not None:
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
