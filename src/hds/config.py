# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The optional `config/` folder: team values that the rules need and that no tool may invent.

Files: `derating.json`, `emc.json`, `segregation.json`, `parts.json`, `plan.json`,
`naming.json`, `colours.json`, and the optional `workmanship.json` (`OPTIONAL_FILES`). Each holds
one JSON object. `"placeholder": true` in a file says that a person has not reviewed its values
yet: the rules that need them report `not checked` and name the file, and the harness plan and
the wire import do not use it. A file that is missing is the same as a file with no values.
Nothing here has a built-in default.

Each file holds only its own keys (`file_keys`); another key is a `ConfigError`. A value of the
rules that is not correct is not an error: the rule that reads it is `not checked` and says why
(`CHECKS`, `hds.drc.context`). Four parts are strict, because a tool uses them as they are: the
`crimp_tool`, `families`, `_library` and `_imports` of `parts.json`, all of `plan.json`, all of
`naming.json`, all of `colours.json` and all of `workmanship.json`. `plan_edits` is the one
planner of an edit of a single key (`config --set` and the Config window of the Workbench).

The kinds of harness (`KINDS`, the sidecar `harness.kind`): the optional folder
`config/kinds/<KIND>/` holds config files with the names of `CONFIG_FILES`. For a harness of that
kind, such a file replaces the base file of the same name as a whole (nothing is merged key by
key). Without a kind, or without the file in the kind folder, the base file is used. The tool
ships no values for a kind."""

from __future__ import annotations

import copy
import datetime
import json
import math
import re
import string
from collections.abc import Callable, Container, Mapping, Sequence
from dataclasses import dataclass, field
from fnmatch import fnmatchcase
from pathlib import Path
from typing import Any, NamedTuple

from hds.colours import COLOUR_HEX
from hds.files import atomic_write, disk_message
from hds.pin_words import (
    DIRECTIONS,
    DirectionWord,
    column_aliases,
    columns_problem,
    direction_words,
    word_problem,
)
from hds.signal_names import (
    NAMING_KEYS,
    devices_problem,
    line_ends_ok,
    prefixes_ok,
    same_endings_problem,
)
from hds.vocabulary import SHIPPED, SHIPPED_KINDS, TYPES_LABEL, Types, TypesError, load_types

# The colour codes of WireViz (two capital letters each), for `colours.json`.
WIREVIZ_COLOURS = frozenset(COLOUR_HEX)

CONFIG_FILES = (
    "derating", "emc", "segregation", "parts", "plan", "naming", "colours", "workmanship",
)  # fmt: skip
# The files that an output (diagram, plan, rule report) reads. `naming.json` steers the wire
# import and the (auto) roles of the Workbench, and the rules only through its `NAMING_KEYS`
# (`pairs_names`): the provenance of an export lists it only when it holds one of them, and a
# release does not need it.
OUTPUT_FILES = ("derating", "emc", "segregation", "parts", "plan", "colours", "workmanship")
# The optional files (roadmap R97): `init_config` writes no placeholder for them, and a missing
# one is no release blocker and changes no output (a harness plan has no sheet *Workmanship*,
# the provenance lists no file). A placeholder is still a blocker: a profile wrote it and no
# person has reviewed it.
OPTIONAL_FILES = ("workmanship",)
# The processes of `workmanship.json` `references` besides the pin terminations of the project
# (`hds.workmanship`); a team may add any other process name.
WORKMANSHIP_PROCESSES = (
    "splice", "joint", "shield", "sleeving", "stripping", "harness_identification",
    "connector_mating", "test",
)  # fmt: skip
# The label formats of the harness plan (`plan.json` `label_format`). Without a format (no
# `plan.json`, a placeholder, or no key) the label is the sidecar `label` when one is typed, else
# the label of `mpn_harness_device_connector` (`LABEL_DEFAULT`, roadmap R100): a typed label is
# never lost. `sidecar`: the label of the sidecar, or none. `harness_device_connector`: a
# connector label HARNESS:DEVICE:DEVICE CONNECTOR, for example W001:MTQ1:J01.
# `type_harness_device_connector`: the WireViz connector type before it, CONNECTOR TYPE
# [HARNESS:DEVICE:DEVICE CONNECTOR], for example CONN-EX-25 [H1:CDH:J3].
# `mpn_harness_device_connector`: the manufacturer part number before it (field `mpn`), for
# example EX-MD25S-01 [H1:CDH:J3], the form AIT teams write on the sleeve.
LABEL_FORMATS = (
    "sidecar",
    "harness_device_connector",
    "type_harness_device_connector",
    "mpn_harness_device_connector",
)
LABEL_DEFAULT = ""  # `label_format` when plan.json gives none: the typed label, else the MPN form
# One example text of each format, for the Config window and the error text (EXAMPLE values).
LABEL_EXAMPLES = {
    "sidecar": "the label typed in the sidecar, or none",
    "harness_device_connector": "H1:CDH:J3",
    "type_harness_device_connector": "CONN-EX-25 [H1:CDH:J3]",
    "mpn_harness_device_connector": "EX-MD25S-01 [H1:CDH:J3]",
}
# A label format may also be a pattern of the team's own, with these fields in braces, such as
# "{harness}-{device}/{connector}" or "{type} ({harness}.{id})": `harness` the harness name,
# `device` the device (or the harness of an inline connector) it plugs into, `connector` the
# device connector, `id` the connector name in the harness, `type` its WireViz type, `label`
# its sidecar label, `mpn` the WireViz `mpn` of the connector (else the `part_number` of its
# sidecar `part_id` in a reviewed `parts.json`), `no` the lines that are left open on purpose:
# the short name of each pin role of `label_not_connected_roles` with an open pin ("no SGND"),
# then the signals of `label_not_connected` ("no SHIELD"). A field without a value shows `to
# fill in`; `no` is empty then, and the spaces at the end of the label go. The default label
# (`LABEL_DEFAULT`, no typed label) ends with `no` too (R104 TPL-18).
LABEL_FIELDS = ("harness", "device", "connector", "id", "type", "label", "mpn", "no")
LABEL_EXAMPLE = "{harness}-{device}/{connector}"
# pin role -> its short name in the field `no` of a label: a pin of the role that has no wire
# reads "no SGND" (R104 TPL-18). A default: plan.json `label_not_connected_roles` replaces it
# (other short names, other roles, or {} for none).
LABEL_OPEN_ROLES: dict[str, str] = {"signal_ground": "SGND"}
# The cover of the harness plan (the 5.3 sheet *Cover*): the team's document number, release,
# company and contact information (`plan.json`). Each is a text, and it may hold these fields in
# braces: `harness` the harness name, `kind` the harness kind, `pn` the WireViz `metadata.pn`,
# `revision` the latest key of `metadata.revisions`, `title` the WireViz `metadata.title` (else
# the harness name). The harness's own WireViz `metadata.company` comes before `cover_company`.
COVER_FIELDS = ("harness", "kind", "pn", "revision", "title")
COVER_KEYS = ("cover_document_number", "cover_release", "cover_company", "cover_contact")
COVER_EXAMPLE = "DOC-{harness}-{revision}"
# The two big lines of the cover (R104 TPL-24), texts with the same fields: `cover_title` (A17,
# such as the project name; without it the WireViz `metadata.title`, else the harness name, which
# the harness sheet keeps in H6) and `cover_plan_line` (A19; without it "<harness> Harness Plan").
COVER_TITLE_KEYS = ("cover_title", "cover_plan_line")
# The names of the blocks of the 5.3 harness sheet (R104 TPL-27, plan.json `block_names`): its
# title (H8), the title of each near block and of each far device side name `connector`, the
# connector name in the harness (the WireViz connector ID, as the team template names the CON
# blocks; the default), or `device`, the device and its connector (`<device>-<connector>`, the
# sidecar mates_device and mates_connector; HDS 6.32 and before).
BLOCK_NAMES = ("connector", "device")
BLOCK_NAMES_DEFAULT = "connector"
STRICT_FILES = (
    "plan",
    "naming",
    "colours",
    "workmanship",
)  # every value is checked when the file is read
SOURCES_KEY = "_sources"  # in a file the profile wrote: key -> "requirement ID: note"
# `parts.json`: the table of parts, the library record that a person types, and the record of
# each file that `import-parts` read (`hds.drc.parts`).
PARTS_KEYS = ("parts", "_library", "_imports")
LIBRARY_FIELDS = ("name", "version", "source", "date")
IMPORT_FIELDS = ("file", "sha256")
# The shipped kinds of harness: the same tuple as `hds.meta.KINDS` (a test keeps them equal). A
# project adds its own in `config/types.json` (`project_kinds`). The folder `config/kinds/<KIND>/`
# holds the config files of a kind.
KINDS = tuple(k.key for k in SHIPPED_KINDS)
KINDS_DIR = "kinds"


class ConfigError(ValueError):
    """A config file cannot be read. The message names the file (and the line and column)."""


def _json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ConfigError(
            f"{path.name}, line {exc.lineno}, column {exc.colno}: not valid JSON: {exc.msg}."
        ) from exc
    except UnicodeDecodeError as exc:
        raise ConfigError(f"{path.name}: the file is not UTF-8 text. Save it as UTF-8.") from exc
    except OSError as exc:
        raise ConfigError(disk_message(exc, path, writing=False)) from exc


@dataclass(frozen=True)
class ConfigFile:
    """One config file as it was read. `path` is the file that was read (None when there is no
    file); `kind` is the kind whose folder it came from (None for the base file)."""

    name: str
    data: dict[str, Any] = field(default_factory=dict)
    present: bool = False
    placeholder: bool = False
    path: Path | None = None
    kind: str | None = None

    @property
    def source(self) -> str:
        """The file in the config folder, with `/`: `derating.json` or `kinds/FM/derating.json`."""
        own = f"{self.name}.json"
        return f"{KINDS_DIR}/{self.kind}/{own}" if self.kind else own

    @property
    def label(self) -> str:
        """The file as a message names it: `config/derating.json`, `config/kinds/FM/...`."""
        return f"config/{self.source}"

    @property
    def usable(self) -> bool:
        """True when the file exists and a person has reviewed it."""
        return self.present and not self.placeholder

    def values(self) -> dict[str, Any]:
        return {k: v for k, v in self.data.items() if k != "placeholder"}


@dataclass(frozen=True)
class Config:
    """The config files of a folder. `kind` is the kind of harness that chose the files (None:
    the base files only)."""

    directory: Path | None = None
    files: dict[str, ConfigFile] = field(default_factory=dict)
    kind: str | None = None
    # the block types, models, interface types and harness kinds of the project
    # (`config/types.json`; the shipped ones without it)
    types: Types = field(default=SHIPPED, compare=False)

    def file(self, name: str) -> ConfigFile:
        return self.files.get(name, ConfigFile(name))


# ---- the opt-in standard profile -----------------------------------------------------------------

# The standard profiles that `write_profile` knows. A profile is never applied by default.
# `ecss-q-st-30-11c`: derating and segregation values of ECSS-Q-ST-30-11C. `mil-dtl-83513`: the
# contact rating of the Micro-D family (MIL-DTL-83513) as a family of `parts.json`; it writes no
# part and no maker's pattern (a team adds its own patterns to the family). `nasa-std-8739.4a`:
# the workmanship references of NASA-STD-8739.4A in `workmanship.json` (below).
PROFILES = ("ecss-q-st-30-11c", "mil-dtl-83513", "nasa-std-8739.4a")

Q = "ECSS-Q-ST-30-11_"

# Table 6-41 of ECSS-Q-ST-30-11C: derating factor K for a fully loaded bundle, by count of wires
# (n wires use the next listed count).
BUNDLE_K: dict[str, float] = {
    "1": 1, "2": 0.9, "3": 0.81, "4": 0.76, "5": 0.71, "6": 0.66, "7": 0.62, "8": 0.6,
    "9": 0.59, "10": 0.57, "15": 0.49, "25": 0.4, "50": 0.29, "100": 0.21, "200": 0.15,
    "300": 0.12,
}  # fmt: skip
# Table 6-42: additional factor L for partially loaded bundles, by share of wires carrying current.
PARTIAL_L: dict[str, float] = {
    "below_25_percent": 1.2,
    "25_to_50_percent": 1.1,
    "above_50_percent": 1,
}


@dataclass(frozen=True)
class ProfileSetting:
    """One value of a profile. `key` is a key of `file`, or `families.<name>` for one family of
    `parts.json` (the other families and the parts stay as they are), or `references.<process>`
    for one reference of `workmanship.json`."""

    file: str
    key: str
    value: object
    source: str  # the requirement ID (or the specification) the value comes from
    note: str


# The values of each profile, as the standard states them, each with its requirement ID. The
# grounding of power and return (`power_return_gap_pins`) lives in `segregation.json` here.
PROFILE_SETTINGS: dict[str, tuple[ProfileSetting, ...]] = {
    "ecss-q-st-30-11c": (
        ProfileSetting("derating", "contact_current_factor", 0.5, Q + "0140051",
                       "Table 6-10 current 50 %"),
        ProfileSetting("derating", "connector_voltage_factor_withstand", 0.25, Q + "0140051",
                       "Table 6-10 working voltage: 25 % of the dielectric withstanding voltage"),
        ProfileSetting("derating", "connector_voltage_factor_rated", 0.75, Q + "0140051",
                       "Table 6-10 working voltage: 75 % of the rated voltage, whichever is lower"),
        ProfileSetting("derating", "connector_temperature_margin_c", 30, Q + "0140051",
                       "Table 6-10 maximum operating temperature 30 degC below the maximum rating"),
        ProfileSetting("derating", "rf_power_factor", 0.75, Q + "0140058",
                       "Table 6-11 RF power 75 %"),
        ProfileSetting("derating", "wire_voltage_factor", 0.5, Q + "0140213",
                       "6.32.4 a.1 voltage 50 %"),
        ProfileSetting("derating", "wire_temperature_margin_c", 50, Q + "0140213",
                       "6.32.4 a.2 wire surface temperature 50 degC below the maximum"),
        ProfileSetting("derating", "bundle_factor_by_count", BUNDLE_K, Q + "0140218",
                       "Table 6-41, K for a full bundle; n wires use the next listed count"),
        ProfileSetting("derating", "partial_load_factor", PARTIAL_L, Q + "0140220",
                       "Table 6-42, L for partially loaded bundles (not applied automatically)"),
        ProfileSetting("derating", "max_mating_cycles", 50, Q + "0140056",
                       "6.11.3 e and 6.12.3 c: at most 50 mating and de-mating cycles"),
        ProfileSetting("segregation", "power_return_gap_pins", 1, Q + "0140052",
                       "6.11.3 a: power and return separated by at least one unassigned contact"),
    ),
    "mil-dtl-83513": (
        ProfileSetting("parts", "families.Micro-D (MIL-DTL-83513)",
                       {"match": ["M83513/*"], "ratings": {"contact_current_a": 3}},
                       "MIL-DTL-83513 performance specification",
                       "current rating 3 A per contact"),
    ),
}  # fmt: skip

# `nasa-std-8739.4a`: the workmanship references of NASA-STD-8739.4A, "Workmanship Standard for
# Crimping, Interconnecting Cables, Harnesses, and Wiring", as the cover of the edition used
# names it: with Change 2, approved 2016-06-30. Chapter and paragraph numbers with short titles
# in own words (no text of the standard), one per process of `hds.workmanship`; the review list
# of a splice from the design practice 7.2.32 to 7.2.41; and the one number that the standard
# gives for a splice: 11.3.2, at most four shield grounding wires plus a drain wire in one splice
# when shields are grounded as a group. It sets no `max_wires_per_joint`: the standard gives no
# general count of wires in a splice.
NASA = "NASA-STD-8739.4A with Change 2"
NASA_CHECKS = [
    "7.2.32: the splice is needed (splices are kept to a minimum)",
    "7.2.33: the sleeving over the splice is protected from cold flow and abrasion",
    "7.2.34: one layer of heat-shrinkable sleeving (or insulation) covers it, with the "
    "isolation that the drawing asks for",
    "7.2.35: staggered with the other splices (bundle diameter)",
    "7.2.36: not where the cable flexes, not in a bend",
    "7.2.37: not within two harness diameters of a breakout",
    "7.2.38: type and location are on the drawing",
    "7.2.39: no solder sleeve near sensors, optics or parts that contamination harms",
    "7.2.40: alloy and flux of a solder sleeve suit the wire",
    "7.2.41: the parts around are protected from the heat while it is made",
]


def _nasa(process: str, where: str, what: str) -> ProfileSetting:
    return ProfileSetting(
        "workmanship", f"references.{process}", f"{NASA}, {where} ({what})", NASA, where
    )


PROFILE_SETTINGS["nasa-std-8739.4a"] = (
    _nasa("crimp", "chapter 12, 13.2", "crimp connections; crimp-type connectors"),
    _nasa("solder", "13.3, 13.4", "solder-type connectors; non-removable solder cups"),
    _nasa("splice", "chapter 19, 7.2.32 to 7.2.41", "splicing; design of splices"),
    _nasa("joint", "chapter 19, 19.3, 7.2.32 to 7.2.41", "splicing, soldered splices"),
    _nasa("shield", "chapter 11", "cable shielding and shield termination"),
    _nasa("sleeving", "9.8 to 9.11", "insulation and heat-shrinkable sleeving"),
    _nasa("stripping", "chapter 10", "stripping insulation"),
    _nasa("forming", "chapter 9", "forming wires into cables and harnesses"),
    _nasa("harness_identification", "chapter 14", "harness identification"),
    _nasa("connector_mating", "chapter 17", "connector mating"),
    _nasa("test", "chapter 18", "testing and inspection"),
    ProfileSetting("workmanship", "splice_checks", NASA_CHECKS, NASA,
                   "7.2.32 to 7.2.41, design practice for splices, in short"),
    ProfileSetting("workmanship", "max_shield_wires_per_splice", 4, NASA,
                   "11.3.2: at most four conductors plus a drain wire in one splice (group "
                   "grounding of shields; the drain wire is not counted)"),
)  # fmt: skip


# ---- the values and their checks -----------------------------------------------------------------


def number(value: object) -> float | None:
    """A finite number of a file (true and false are not numbers), else None."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    f = float(value)
    return f if math.isfinite(f) else None


def _factor(v: object) -> bool:
    n = number(v)
    return n is not None and 0 < n <= 1


def _positive(v: object) -> bool:
    n = number(v)
    return n is not None and n > 0


def _non_negative(v: object) -> bool:
    n = number(v)
    return n is not None and n >= 0


def _whole(low: int, high: int) -> Callable[[object], bool]:
    def ok(v: object) -> bool:
        return isinstance(v, int) and not isinstance(v, bool) and low <= v <= high

    return ok


def _temperature(v: object) -> bool:
    n = number(v)
    return n is not None and n > -273.15


def _text(v: object) -> bool:
    return isinstance(v, str) and bool(v.strip())


def _name(v: object) -> bool:
    """A text that is not empty and has no spaces at the ends."""
    return isinstance(v, str) and bool(v) and v == v.strip()


def gauge_table(v: object, kind: str) -> dict[float, float] | None:
    """A table of gauge -> amperes (`awg`: whole gauges 0 to 40; `mm2`: cross-sections above 0)."""
    if not isinstance(v, dict) or not v:
        return None
    out: dict[float, float] = {}
    for k, x in v.items():
        try:
            g = float(k)
        except (TypeError, ValueError):
            return None
        amps = number(x)
        if amps is None or amps <= 0:
            return None
        if kind == "awg" and (not g.is_integer() or not 0 <= g <= 40):
            return None
        if kind == "mm2" and not g > 0:
            return None
        out[g] = amps
    return out


def _gauge_table_check(kind: str) -> Callable[[object], bool]:
    def ok(v: object) -> bool:
        return gauge_table(v, kind) is not None

    return ok


def _bundle_table(v: object) -> bool:
    if not isinstance(v, dict) or not v:
        return False
    try:
        points = sorted((int(k), number(x)) for k, x in v.items())
    except (TypeError, ValueError):
        return False
    if any(n < 1 or k is None or not 0 < k <= 1 for n, k in points):
        return False
    factors = [k for _n, k in points]
    return all(b <= a for a, b in zip(factors, factors[1:], strict=False))  # type: ignore[operator]


def _partial_table(v: object) -> bool:
    return (
        isinstance(v, dict)
        and bool(v)
        and all(k in PARTIAL_L and _positive(x) for k, x in v.items())
    )


def _pairs(v: object) -> bool:
    return (
        isinstance(v, list)
        and bool(v)
        and all(
            isinstance(p, list)
            and len(p) == 2
            and all(isinstance(x, str) and x.strip() for x in p)
            and p[0].strip().casefold() != p[1].strip().casefold()
            for p in v
        )
    )


def _names(v: object) -> bool:
    return isinstance(v, list) and bool(v) and all(isinstance(x, str) and x.strip() for x in v)


def _plan_notes(v: object) -> bool:
    """`plan.json` `notes` (R103, R104 TPL-26): a list of note lines (texts) and of headed
    groups `{"heading": text, "lines": [texts]}`, not empty."""
    if not isinstance(v, list) or not v:
        return False
    for x in v:
        if isinstance(x, str):
            if not x.strip():
                return False
        elif not (
            isinstance(x, dict)
            and set(x) == {"heading", "lines"}
            and isinstance(x["heading"], str)
            and x["heading"].strip()
            and _names(x["lines"])
        ):
            return False
    return True


def _rule_ids(v: object) -> bool:
    return (
        isinstance(v, list)
        and bool(v)
        and all(isinstance(x, str) and re.fullmatch(r"[a-z0-9-]+", x) for x in v)
    )


def _bonding(v: object) -> bool:
    return v == "both_ends_backshell"


def _flag(v: object) -> bool:
    return isinstance(v, bool)


def label_pattern_fields(v: object) -> tuple[str, ...] | None:
    """The fields of a label pattern (`LABEL_FIELDS` in braces, at least one, nothing else in
    braces, `{{` and `}}` for a brace), in order; None when `v` is no such pattern."""
    if not isinstance(v, str) or not v.strip() or "\n" in v or v in LABEL_FORMATS:
        return None
    try:
        parts = list(string.Formatter().parse(v))
    except ValueError:
        return None
    found: list[str] = []
    for _text, name, spec, conv in parts:
        if name is None:
            continue
        if name not in LABEL_FIELDS or spec or conv:
            return None
        found.append(name)
    return tuple(found) or None


def cover_pattern_fields(v: object) -> tuple[str, ...] | None:
    """The fields of a cover text (`COVER_FIELDS` in braces, none or more, nothing else in braces,
    `{{` and `}}` for a brace), in order; None when `v` is no such text (empty, more than one
    line, or a word in braces that is not a field)."""
    if not isinstance(v, str) or not v.strip() or "\n" in v or v != v.strip():
        return None
    try:
        parts = list(string.Formatter().parse(v))
    except ValueError:
        return None
    found: list[str] = []
    for _text, name, spec, conv in parts:
        if name is None:
            continue
        if name not in COVER_FIELDS or spec or conv:
            return None
        found.append(name)
    return tuple(found)


def cover_texts(config: Config, values: Mapping[str, str]) -> dict[str, str | None]:
    """The cover of the harness plan: each key of `COVER_KEYS` -> its text with `values` for its
    fields, or None (the plan shows `to fill in`) when the key is not given, `plan.json` is a
    placeholder, or a field of the text has no value."""
    f = config.file("plan")
    given = f.values() if f.usable else {}
    out: dict[str, str | None] = {}
    for key in COVER_KEYS:
        text = given.get(key)
        names = cover_pattern_fields(text)
        if names is None or any(not values.get(n) for n in names):
            out[key] = None
            continue
        assert isinstance(text, str)
        out[key] = text.format_map({k: values.get(k, "") for k in COVER_FIELDS})
    return out


def cover_titles(config: Config, values: Mapping[str, str]) -> dict[str, str | None]:
    """The big lines of the cover that `plan.json` gives (`COVER_TITLE_KEYS`, R104 TPL-24): key
    -> its text with `values` for its fields, or None (the cover shows `to fill in`) when a
    field of the text has no value. A key that is not given (or a placeholder `plan.json`) is
    not in the result: the cover shows its default."""
    f = config.file("plan")
    given = f.values() if f.usable else {}
    out: dict[str, str | None] = {}
    for key in COVER_TITLE_KEYS:
        text = given.get(key)
        names = cover_pattern_fields(text)
        if names is None:
            continue
        assert isinstance(text, str)
        filled = not any(not values.get(n) for n in names)
        out[key] = text.format_map({k: values.get(k, "") for k in COVER_FIELDS}) if filled else None
    return out


def block_names(config: Config) -> str:
    """`plan.json` `block_names` (`BLOCK_NAMES`, R104 TPL-27) when a person has reviewed the
    file, else `connector`: the blocks of the 5.3 harness sheet are named by the connector name
    in the harness."""
    f = config.file("plan")
    v = f.values().get("block_names") if f.usable else None
    return v if isinstance(v, str) and v in BLOCK_NAMES else BLOCK_NAMES_DEFAULT


def format_label(pattern: str, values: Mapping[str, str]) -> str:
    """The label of a pattern (`label_pattern_fields`) with `values` for its fields; the spaces
    at the end go (an empty `{no}` at the end)."""
    return pattern.format_map({k: values.get(k, "") for k in LABEL_FIELDS}).rstrip()


LABEL_TO_FILL = "to fill in"


def connector_label_text(fmt: str, values: Mapping[str, str | None]) -> str | None:
    """The label of a connector in the label format `fmt` (`label_format`), from `values`: the
    fields of `LABEL_FIELDS`, None or "" for a field without a value (`no`: the text of
    `not_connected_text`). None when the format gives no label (`sidecar` without a label).

    The bracket formats name the harness, the device (`device`) and the device connector
    (`connector`), `to fill in` for the one of the two that is missing, and HARNESS:ID for a
    connector that plugs into nothing. The default (`LABEL_DEFAULT`) is the sidecar label when
    one is typed, else `mpn_harness_device_connector` followed by the field `no`."""

    def given(key: str) -> str:
        return values.get(key) or ""

    label = given("label")
    if fmt == "sidecar" or (fmt == LABEL_DEFAULT and label):
        return label or None
    if fmt == LABEL_DEFAULT:  # the MPN form with the lines left open on purpose (TPL-18)
        shown = connector_label_text("mpn_harness_device_connector", values)
        return f"{shown} {given('no')}".rstrip()
    if fmt not in LABEL_FORMATS and fmt != LABEL_DEFAULT:
        filled = {k: given(k) or LABEL_TO_FILL for k in LABEL_FIELDS}
        filled["no"] = given("no")
        return format_label(fmt, filled)
    device, plug = given("device"), given("connector")
    if not device and not plug:
        place = f"{given('harness')}:{given('id')}"
    else:
        place = f"{given('harness')}:{device or LABEL_TO_FILL}:{plug or LABEL_TO_FILL}"
    if fmt == "harness_device_connector":
        return place
    front = given("type") if fmt == "type_harness_device_connector" else given("mpn")
    return f"{front or LABEL_TO_FILL} [{place}]"


def not_connected_text(
    patterns: Sequence[str],
    pins: Sequence[str],
    signals: Mapping[str, str],
    wired: Container[str],
    roles: Mapping[str, str | None] | None = None,
    role_names: Mapping[str, str] | None = None,
) -> str:
    """The field `no` of a connector label, for the pins of `pins` that have no wire (not in
    `wired`), in pin order, each text once, joined by ", ": "no SGND" for a pin whose role
    (`roles`: pin -> role) has a short name in `role_names` (`label_not_connected_roles`), else
    "no SHIELD" for a pin whose signal matches one of `patterns` (`label_not_connected`,
    fnmatch, case matters); "" when there is none."""
    found: dict[str, None] = {}
    named = role_names or {}
    for pin in pins:
        if pin in wired:
            continue
        role = (roles or {}).get(pin)
        signal = signals.get(pin, "")
        if role and role in named:
            found[named[role]] = None
        elif signal and any(fnmatchcase(signal, p) for p in patterns):
            found[signal] = None
    return ", ".join(f"no {s}" for s in found)


def label_mpn(mpn: object, part_id: str | None, parts: Mapping[str, Mapping[str, Any]]) -> str:
    """The field `mpn` of a connector label: the WireViz `mpn` of the connector, else the
    `part_number` of its sidecar `part_id` in `parts` (`reviewed_parts`), else ""."""
    text = " ".join(str(mpn).split()) if mpn is not None else ""
    if text:
        return text
    number = parts.get(part_id or "", {}).get("part_number") if part_id else None
    return " ".join(str(number).split()) if isinstance(number, (str, int, float)) else ""


def _label_format(v: object) -> bool:
    return v in LABEL_FORMATS or label_pattern_fields(v) is not None


def _signal_map(v: object) -> bool:
    """Team name -> project name: names without spaces at the ends, and no chain (a project name
    that is also a team name), so that one rename is the whole rename."""
    return (
        isinstance(v, dict)
        and all(_name(k) and _name(x) for k, x in v.items())
        and not set(v.values()) & set(v)
    )


def _role_map(v: object) -> bool:
    """Signal-name pattern -> pin role: patterns and roles that are texts with no spaces at the
    ends."""
    return isinstance(v, dict) and all(_name(k) and _name(x) for k, x in v.items())


def colour_code(v: object) -> bool:
    """A WireViz colour code: one or more colours of two capital letters that WireViz knows
    (`RD`, `BK`, `GNYE`), as `wireviz.wv_colors` lists them."""
    return (
        isinstance(v, str)
        and bool(v)
        and len(v) % 2 == 0
        and all(v[i : i + 2] in WIREVIZ_COLOURS for i in range(0, len(v), 2))
    )


def _signal_colours(v: object) -> bool:
    """Signal-name pattern -> the allowed colour codes: patterns with no spaces at the ends, each
    with a list of one or more WireViz colour codes (no code twice)."""
    return (
        isinstance(v, dict)
        and bool(v)
        and all(
            _name(k)
            and isinstance(x, list)
            and bool(x)
            and all(colour_code(c) for c in x)
            and len(set(x)) == len(x)
            for k, x in v.items()
        )
    )


def day(v: object) -> str | None:
    """A day in the form 2026-12-31, else None."""
    if isinstance(v, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
        try:
            return datetime.date.fromisoformat(v).isoformat()
        except ValueError:
            return None
    return None


def _day(v: object) -> bool:
    return day(v) is not None


# `parts.json` `families`: ratings by connector family (rule `current-over-contact`). A family
# is name -> {"match": [fnmatch patterns], "ratings": {rating: number}, "description": text}.
FAMILY_FIELDS = ("match", "ratings", "description")


def family_problem(v: object) -> str | None:
    """What is wrong with `families` of `parts.json` (the path in the file and what to give), or
    None when it is correct: a mapping of family name (a text with no spaces at the ends) to a
    record of `FAMILY_FIELDS`; `match` a list of patterns (texts that are not empty), `ratings` a
    mapping of rating name to a number of 0 or more, `description` an optional text."""
    if not isinstance(v, dict):
        return "families: give a mapping of family name to its match and ratings"
    for name, rec in v.items():
        if not _name(name):
            return f"families: {name!r}: give a family name with no spaces at the ends"
        at = f"families.{name}"
        if not isinstance(rec, dict):
            return f"{at}: give a mapping of match, ratings and an optional description"
        for key in rec:
            if key not in FAMILY_FIELDS:
                return f"{at}.{key}: unknown key; the keys are {', '.join(FAMILY_FIELDS)}"
        match = rec.get("match")
        if not isinstance(match, list) or not match or not all(_text(p) for p in match):
            return f'{at}.match: give a list of patterns (fnmatch), for example ["M83513/*"]'
        ratings = rec.get("ratings")
        if not isinstance(ratings, dict) or not ratings:
            return f"{at}.ratings: give a mapping of rating name to a number"
        for key, value in ratings.items():
            if not _name(key) or not _mass(value):
                return f"{at}.ratings.{key}: give a number of 0 or more"
        if "description" in rec and not _text(rec["description"]):
            return f"{at}.description: give a text that is not empty"
    return None


def _references(v: object) -> bool:
    """`workmanship.json` `references`: process name -> reference text (both not empty, with no
    spaces at the ends of the name), at least one."""
    return isinstance(v, dict) and bool(v) and all(_name(k) and _text(x) for k, x in v.items())


def _checks(v: object) -> bool:
    """`workmanship.json` `splice_checks`: a list of texts that are not empty, none twice."""
    return (
        isinstance(v, list)
        and bool(v)
        and all(_text(x) for x in v)
        and len(set(map(str, v))) == len(v)
    )


class ValueCheck(NamedTuple):
    """The check of a value, what a good value is (in words), and its JSON Schema."""

    check: Callable[[object], bool]
    what: str
    schema: dict[str, Any]


NAME_PATTERN = r"^\S([\s\S]*\S)?$"  # not empty, no spaces at the ends
TEXT: dict[str, Any] = {"type": "string", "pattern": r"\S"}
FACTOR = ValueCheck(
    _factor,
    "a number above 0 and at most 1",
    {"type": "number", "exclusiveMinimum": 0, "maximum": 1},
)
_PAIRS: dict[str, Any] = {
    "type": "array",
    "minItems": 1,
    "items": {"type": "array", "items": TEXT, "minItems": 2, "maxItems": 2},
}
_SHIELD_END = ValueCheck(_text, "a shield end such as backshell_360, pigtail or floating", TEXT)

# (file, key) -> the check of its value. The rules read these keys (`hds.drc.context`); a value
# that fails its check makes the rule `not checked`. In `STRICT_FILES` it is an error.
CHECKS: dict[tuple[str, str], ValueCheck] = {
    ("derating", "contact_current_factor"): FACTOR,
    ("derating", "connector_voltage_factor_withstand"): FACTOR,
    ("derating", "connector_voltage_factor_rated"): FACTOR,
    ("derating", "rf_power_factor"): FACTOR,
    ("derating", "wire_voltage_factor"): FACTOR,
    ("derating", "bundle_derating"): FACTOR,
    ("derating", "temperature_derating"): FACTOR,
    ("derating", "connector_temperature_margin_c"): ValueCheck(
        _non_negative, "a number of 0 or more", {"type": "number", "minimum": 0}
    ),
    ("derating", "wire_temperature_margin_c"): ValueCheck(
        _non_negative, "a number of 0 or more", {"type": "number", "minimum": 0}
    ),
    ("derating", "max_mating_cycles"): ValueCheck(
        _whole(1, 10**9),
        "a whole number of 1 or more",
        {"type": "integer", "minimum": 1, "maximum": 10**9},
    ),
    ("derating", "max_ambient_temperature_c"): ValueCheck(
        _temperature,
        "a temperature in degC above -273.15",
        {"type": "number", "exclusiveMinimum": -273.15},
    ),
    ("derating", "contact_rating_key"): ValueCheck(_text, "the name of a part rating", TEXT),
    ("derating", "max_voltage_drop_v"): ValueCheck(
        _positive, "a voltage in V above 0", {"type": "number", "exclusiveMinimum": 0}
    ),
    ("derating", "ampacity_a_by_awg"): ValueCheck(
        _gauge_table_check("awg"),
        "a table of AWG (0 to 40) and amperes above 0",
        {
            "type": "object",
            "minProperties": 1,
            "propertyNames": {"pattern": r"^([0-9]|[1-3][0-9]|40)(\.0*)?$"},
            "additionalProperties": {"type": "number", "exclusiveMinimum": 0},
        },
    ),
    ("derating", "ampacity_a_by_mm2"): ValueCheck(
        _gauge_table_check("mm2"),
        "a table of cross-section in mm2 and amperes above 0",
        {
            "type": "object",
            "minProperties": 1,
            "propertyNames": {"pattern": r"^(?!0*\.?0*$)([0-9]+(\.[0-9]*)?|\.[0-9]+)$"},
            "additionalProperties": {"type": "number", "exclusiveMinimum": 0},
        },
    ),
    ("derating", "bundle_factor_by_count"): ValueCheck(
        _bundle_table,
        "a table of wire count (1 or more) and factor K (above 0, at most 1) that does not rise "
        "as the count grows",
        {
            "type": "object",
            "minProperties": 1,
            "propertyNames": {"pattern": "^[1-9][0-9]*$"},
            "additionalProperties": FACTOR.schema,
        },
    ),
    ("derating", "partial_load_factor"): ValueCheck(
        _partial_table,
        f"a table of {', '.join(PARTIAL_L)} and factors above 0",
        {
            "type": "object",
            "minProperties": 1,
            "properties": {k: {"type": "number", "exclusiveMinimum": 0} for k in PARTIAL_L},
            "additionalProperties": False,
        },
    ),
    ("segregation", "power_return_gap_pins"): ValueCheck(
        _whole(1, 1000),
        "a whole number from 1 to 1000",
        {"type": "integer", "minimum": 1, "maximum": 1000},
    ),
    ("segregation", "category_pairs_to_separate"): ValueCheck(
        _pairs, 'a list of pairs of two different roles, for example [["power", "signal"]]', _PAIRS
    ),
    ("segregation", "level_pairs_to_separate"): ValueCheck(
        _pairs, 'a list of pairs of two different levels, for example [["28V", "3V3"]]', _PAIRS
    ),
    ("emc", "shield_bonding"): ValueCheck(
        _bonding, "both_ends_backshell", {"const": "both_ends_backshell"}
    ),
    ("emc", "shield_end_a"): _SHIELD_END,
    ("emc", "shield_end_b"): _SHIELD_END,
    ("emc", "shielded_signals"): ValueCheck(
        _names, "a list of signal names", {"type": "array", "minItems": 1, "items": TEXT}
    ),
    ("emc", "same_class_one_bundle"): ValueCheck(_flag, "true or false", {"type": "boolean"}),
    ("emc", "conflicting_class_pairs"): ValueCheck(
        _pairs,
        'a list of pairs of two different EMC classes, for example [["EXAMPLE-A", "EXAMPLE-B"]]',
        _PAIRS,
    ),
    ("plan", "label_format"): ValueCheck(
        _label_format,
        "one of "
        + ", ".join(f"{k} ({LABEL_EXAMPLES[k]})" for k in LABEL_FORMATS)
        + ", or a pattern of your own with the fields "
        f"{', '.join('{' + f + '}' for f in LABEL_FIELDS)}, such as {LABEL_EXAMPLE}; "
        "leave it out for the default: the typed label, else mpn_harness_device_connector",
        {
            "anyOf": [
                {"enum": list(LABEL_FORMATS)},
                {"type": "string", "pattern": r"\{(" + "|".join(LABEL_FIELDS) + r")\}"},
            ]
        },
    ),
    ("plan", "label_not_connected"): ValueCheck(
        _names,
        'a list of signal-name patterns (fnmatch, case matters), for example ["SGND*"]: the '
        "field {no} of a label names each such signal that is left open on purpose",
        {"type": "array", "minItems": 1, "items": TEXT},
    ),
    ("plan", "label_not_connected_roles"): ValueCheck(
        _role_map,
        'a mapping of pin role to its short name, for example {"signal_ground": "SGND"}: the '
        "field {no} of a label (and the default label) says no SGND when a pin of the role has "
        "no wire; {} for no role. Without the key: "
        + ", ".join(f"{k} {v}" for k, v in LABEL_OPEN_ROLES.items()),
        {
            "type": "object",
            "propertyNames": {"pattern": NAME_PATTERN},
            "additionalProperties": {"type": "string", "pattern": NAME_PATTERN},
        },
    ),
    ("plan", "pdf_min_text_mm"): ValueCheck(
        _positive,
        "a height in mm above 0, the smallest text that your team reads on a printed drawing "
        "(export --pdf warns, and the rule pdf-text-size, when the drawing has smaller text)",
        {"type": "number", "exclusiveMinimum": 0},
    ),
    ("plan", "notes"): ValueCheck(
        _plan_notes,
        'a list of texts and of headed groups, for example ["Labels name each line left open on '
        'purpose (no SGND).", {"heading": "Levels", "lines": ["28V power", "3V3 data"]}]: the '
        "team notes that the sheet Notes of the harness plan prints before its legend, each "
        "heading in bold",
        {
            "type": "array",
            "minItems": 1,
            "items": {
                "anyOf": [
                    TEXT,
                    {
                        "type": "object",
                        "properties": {
                            "heading": TEXT,
                            "lines": {"type": "array", "minItems": 1, "items": TEXT},
                        },
                        "required": ["heading", "lines"],
                        "additionalProperties": False,
                    },
                ]
            },
        },
    ),
    ("plan", "block_names"): ValueCheck(
        lambda v: v in BLOCK_NAMES,
        "connector (the blocks of the harness sheet of the plan and its title name the connector "
        "name in the harness, the default) or device (they name the device and its connector)",
        {"enum": list(BLOCK_NAMES)},
    ),
    # R99: the rules whose open warnings block a release besides the shipped ones
    # (`hds.drc.release.BLOCKING_RULES`), for example ["part-generic"]
    ("plan", "release_blockers"): ValueCheck(
        _rule_ids,
        'a list of rule IDs whose open warnings block a release too, for example ["part-generic"]',
        {"type": "array", "minItems": 1, "items": {"type": "string", "pattern": r"^[a-z0-9-]+$"}},
    ),
    **{
        ("plan", key): ValueCheck(
            lambda v: cover_pattern_fields(v) is not None,
            f"a text of one line for the {what} on the cover of the harness plan, which may hold "
            f"the fields {', '.join('{' + f + '}' for f in COVER_FIELDS)}, such as {example}",
            {"type": "string", "pattern": r"^\S(.*\S)?$"},
        )
        for key, what, example in (
            ("cover_document_number", "document number", COVER_EXAMPLE),
            ("cover_release", "release", "Released (EXAMPLE)"),
            ("cover_company", "company", "EXAMPLE Space GmbH"),
            ("cover_contact", "contact information", "EXAMPLE, ait@example.org"),
            ("cover_title", "title (without it: the WireViz title)", "PROJECT EXAMPLE"),
            ("cover_plan_line", "line under the title", "EX-100-{title}-{harness}"),
        )
    },
    ("colours", "signal_colours"): ValueCheck(
        _signal_colours,
        "a mapping of signal-name pattern (fnmatch, for example *_P) to a list of the allowed "
        "WireViz colour codes (for example RD or GNYE; no code twice)",
        {
            "type": "object",
            "minProperties": 1,
            "propertyNames": {"pattern": NAME_PATTERN},
            "additionalProperties": {
                "type": "array",
                "minItems": 1,
                "uniqueItems": True,
                "items": {"type": "string", "pattern": "^([A-Z]{2})+$"},
            },
        },
    ),
    ("workmanship", "references"): ValueCheck(
        _references,
        "a mapping of process (a pin termination such as crimp, or splice, joint, shield, "
        "sleeving, stripping, harness_identification, connector_mating, test, or a process of "
        "your own) to the reference that the bench follows, a text such as a chapter of a "
        "standard or a work instruction",
        {
            "type": "object",
            "minProperties": 1,
            "propertyNames": {"pattern": NAME_PATTERN},
            "additionalProperties": TEXT,
        },
    ),
    ("workmanship", "splice_checks"): ValueCheck(
        _checks,
        "a list of short texts, the review list of each splice and joint (no text twice)",
        {"type": "array", "minItems": 1, "uniqueItems": True, "items": TEXT},
    ),
    ("workmanship", "max_wires_per_joint"): ValueCheck(
        _whole(1, 10_000),
        "a whole number from 1 to 10000",
        {"type": "integer", "minimum": 1, "maximum": 10_000},
    ),
    ("workmanship", "max_shield_wires_per_splice"): ValueCheck(
        _whole(1, 10_000),
        "a whole number from 1 to 10000: cable shields in one splice, the drain wire not counted",
        {"type": "integer", "minimum": 1, "maximum": 10_000},
    ),
    ("naming", "signal_map"): ValueCheck(
        _signal_map,
        "a mapping of team signal name to project signal name (names with no spaces at the ends; "
        "a project name that is also a team name is a chain and not allowed)",
        {
            "type": "object",
            "propertyNames": {"pattern": NAME_PATTERN},
            "additionalProperties": {"type": "string", "pattern": NAME_PATTERN},
        },
    ),
    ("naming", "line_ends"): ValueCheck(
        line_ends_ok,
        "a list of pairs of two different words of letters that are the two ends of one line, "
        'for example [["CMD", "RSP"]] (TX and RX are built in)',
        {
            "type": "array",
            "minItems": 1,
            "items": {
                "type": "array",
                "items": {"type": "string", "pattern": "^[A-Za-z]+$"},
                "minItems": 2,
                "maxItems": 2,
            },
        },
    ),
    ("naming", "same_endings"): ValueCheck(
        lambda v: same_endings_problem(v) == "",
        "a list of pairs of endings (one letter, a number, + or -) that are the same line at the "
        'two ends, for example [["A", "P"], ["B", "N"]], that never make the two lines of a pair '
        "the same (P and N, + and -, H and L, A and B; + = P and - = N are built in)",
        {
            "type": "array",
            "minItems": 1,
            "items": {
                "type": "array",
                "items": {"type": "string", "pattern": "^([A-Za-z]|[0-9]+|[+-])$"},
                "minItems": 2,
                "maxItems": 2,
            },
        },
    ),
    ("naming", "prefixes"): ValueCheck(
        prefixes_ok,
        "a list of names of letters and digits that a signal name may have in front and the far "
        'end may leave out, for example ["RS422"]',
        {"type": "array", "minItems": 1, "items": {"type": "string", "pattern": "[A-Za-z0-9]"}},
    ),
    ("naming", "devices"): ValueCheck(
        lambda v: devices_problem(v) == "",
        "a mapping of device name (as mates_device writes it) to the same_endings and prefixes "
        'of that device only, for example {"VRWD6": {"same_endings": [["A", "P"]]}}; the same '
        "rules as same_endings and prefixes",
        {
            "type": "object",
            "minProperties": 1,
            "propertyNames": {"pattern": NAME_PATTERN},
            "additionalProperties": {
                "type": "object",
                "minProperties": 1,
                "additionalProperties": False,
                "properties": {
                    "same_endings": {
                        "type": "array",
                        "minItems": 1,
                        "items": {
                            "type": "array",
                            "items": {"type": "string", "pattern": "^([A-Za-z]|[0-9]+|[+-])$"},
                            "minItems": 2,
                            "maxItems": 2,
                        },
                    },
                    "prefixes": {
                        "type": "array",
                        "minItems": 1,
                        "items": {"type": "string", "pattern": "[A-Za-z0-9]"},
                    },
                },
            },
        },
    ),
    ("naming", "role_map"): ValueCheck(
        _role_map,
        "a mapping of signal-name pattern (fnmatch, for example *_RTN) to a pin role (texts with "
        "no spaces at the ends, for example return)",
        {
            "type": "object",
            "propertyNames": {"pattern": NAME_PATTERN},
            "additionalProperties": {"type": "string", "pattern": NAME_PATTERN},
        },
    ),
    ("naming", "direction_words"): ValueCheck(
        lambda v: word_problem(v) == "",
        "a mapping of a team's direction word to its direction (in, out, bidir, passive) and/or "
        'pin role, for example {"PWR-IN": {"direction": "in", "role": "power"}, "NC": {}}; it '
        "adds to the built-in words (IN, OUT, IN-OUT, I/O, IO, PASSIVE, PWR, PWR-IN, PWR-OUT, "
        "PWR-RET, GND, SGND, SHIELD, -) or gives one of them another meaning",
        {
            "type": "object",
            "minProperties": 1,
            "propertyNames": {"pattern": NAME_PATTERN},
            "additionalProperties": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "direction": {"enum": list(DIRECTIONS)},
                    "role": {"type": "string", "pattern": NAME_PATTERN},
                },
            },
        },
    ),
    ("naming", "pin_columns"): ValueCheck(
        lambda v: columns_problem(v) == "",
        "a mapping of a heading of the team's pin tables to the column it is (pin, signal, "
        'function, direction, level, role, description, ...), for example {"Pin No": "pin"}; '
        "it adds to the built-in headings (Pinout, Pin no, Pin number, Signal name)",
        {
            "type": "object",
            "minProperties": 1,
            "propertyNames": {"pattern": NAME_PATTERN},
            "additionalProperties": {"type": "string", "pattern": NAME_PATTERN},
        },
    ),
    ("parts", "families"): ValueCheck(
        lambda v: family_problem(v) is None,
        'a mapping of family name to {"match": [patterns on the WireViz mpn, the WireViz type '
        'or the part ID, for example "M83513/*"], "ratings": {rating: number}} and an '
        'optional "description"',
        {
            "type": "object",
            "propertyNames": {"pattern": NAME_PATTERN},
            "additionalProperties": {
                "type": "object",
                "properties": {
                    "match": {"type": "array", "minItems": 1, "items": TEXT},
                    "ratings": {
                        "type": "object",
                        "minProperties": 1,
                        "propertyNames": {"pattern": NAME_PATTERN},
                        "additionalProperties": {"type": "number", "minimum": 0},
                    },
                    "description": TEXT,
                },
                "required": ["match", "ratings"],
                "additionalProperties": False,
            },
        },
    ),
    # R98: the team's rule for a part of its materials list with no part number: true, such a
    # part is generic (a default to replace by the actual part); else only `generic: true` is
    ("parts", "generic_without_part_number"): ValueCheck(
        _flag,
        "true (a part with no part number is a generic part) or false (only the parts marked "
        "generic are)",
        {"type": "boolean"},
    ),
}
PLACEHOLDER = ValueCheck(_flag, "true or false", {"type": "boolean"})
# `parts.json`: the mass of one piece of a part, and of one metre of a wire part, in g (the mass
# and length budget, `hds.budget`). Optional; a part without one has no mass in the budget.
PART_MASS_KEYS = ("mass_g", "mass_g_per_m")
# The number of a part in the tables of the 5.3 harness sheet (R104 TPL-30): the Cable / Type
# number of a wire part as the team numbers it by hand, a whole number of 1 or more, each once.
# Without it the plan numbers the cable types of a harness in the order of their part IDs.
PLAN_NO_KEY = "plan_no"


def _plan_no(v: object) -> bool:
    return isinstance(v, int) and not isinstance(v, bool) and 1 <= v <= 10**6


def plan_numbers(config: Config) -> dict[str, int]:
    """Part ID -> its `plan_no` in a reviewed `parts.json` (R104 TPL-30); none without one."""
    f = config.file("parts")
    raw = f.values().get("parts") if f.usable else None
    if not isinstance(raw, dict):
        return {}
    return {
        str(pid): int(rec[PLAN_NO_KEY])
        for pid, rec in raw.items()
        if isinstance(rec, dict) and _plan_no(rec.get(PLAN_NO_KEY))
    }


def _mass(value: object) -> bool:
    return (
        isinstance(value, int | float)
        and not isinstance(value, bool)
        and math.isfinite(value)
        and value >= 0
    )


# `parts.json` `_library`: typed by a person, never filled in by a tool.
LIBRARY_CHECKS: dict[str, ValueCheck] = {
    "name": ValueCheck(_text, "a text that is not empty", TEXT),
    "version": ValueCheck(_text, "a text that is not empty", TEXT),
    "source": ValueCheck(_text, "a text that is not empty", TEXT),
    "date": ValueCheck(
        _day,
        "a day in the form 2026-12-31",
        {"type": "string", "pattern": r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$"},
    ),
}
SHA256_PATTERN = "^[0-9a-f]{64}$"


def file_keys(name: str) -> tuple[str, ...]:
    """The keys that the config file `name` may hold."""
    own = tuple(k for f, k in CHECKS if f == name)
    return ("placeholder", SOURCES_KEY, *own, *(PARTS_KEYS if name == "parts" else ()))


def settable(name: str) -> dict[str, ValueCheck]:
    """The keys of file `name` that `plan_edits` may set, with their checks. The table `parts`
    and `_imports` (`import-parts`) are written by a tool, not here. The source of a value
    (`_sources.<key>`, `source_target`) is set next to its value and is not listed here."""
    if name == "library":
        return dict(LIBRARY_EDITS)
    out = {"placeholder": PLACEHOLDER}
    out.update({k: c for (f, k), c in CHECKS.items() if f == name})
    if name == "parts":
        out.update({f"_library.{k}": c for k, c in LIBRARY_CHECKS.items()})
    if name == "workmanship":  # one reference at a time (any other process: split_target)
        processes = (*SHIPPED.termination_keys(), *WORKMANSHIP_PROCESSES)
        out.update({f"references.{p}": REFERENCE_CHECK for p in processes})
    return out


#: One entry of `workmanship.json` `references` (`workmanship.references.<process>`).
REFERENCE_CHECK = ValueCheck(
    _text,
    "the reference that the bench follows for the process, a text such as a chapter of a "
    "standard or a work instruction",
    TEXT,
)


# ---- reading -------------------------------------------------------------------------------------


def project_types(directory: Path | None) -> Types:
    """The types of the config folder (`config/types.json`); the shipped ones without a folder
    or a file. A file that cannot be read is a `ConfigError`."""
    if directory is None or not Path(directory).is_dir():
        return SHIPPED
    try:
        return load_types(directory)
    except TypesError as exc:
        raise ConfigError(str(exc)) from None


def project_kinds(directory: Path | None) -> tuple[str, ...]:
    """The harness kinds of the project: the shipped ones and those of `config/types.json`
    (its models and `harness_kinds`)."""
    return project_types(directory).kind_keys()


def _unknown_kind(kind: str, kinds: Sequence[str]) -> ConfigError:
    return ConfigError(
        f"{kind}: unknown harness kind; the kinds are {', '.join(kinds)}. A new kind goes into "
        f"{TYPES_LABEL} (models or harness_kinds)."
    )


def load_config(directory: Path | None, kind: str | None = None) -> Config:
    """The config files of `directory`; an empty `Config` when there is no folder. With `kind`
    (a kind of the project: `project_kinds`), a file of `directory/kinds/<kind>/` replaces the
    base file of the same name. The folder `kinds` is checked (`kind_folders`) whenever it
    exists. Without a folder there is no project to know the kinds from (its own kinds are in
    `config/types.json`), so the kind is taken as it is; a folder refuses a kind that it does not
    know, so that a typing mistake shows."""
    types = project_types(directory)
    if directory is None or not directory.is_dir():
        return Config(directory, kind=kind, types=types)
    if kind is not None and kind not in types.kind_keys():
        raise _unknown_kind(kind, types.kind_keys())
    folders = kind_folders(directory)
    files: dict[str, ConfigFile] = {}
    for name in CONFIG_FILES:
        files[name] = _load_file(directory, name, None)
        if kind is not None and kind in folders and (folders[kind] / f"{name}.json").is_file():
            files[name] = _load_file(directory, name, kind)
    return Config(directory, files, kind, types)


def _load_file(directory: Path, name: str, kind: str | None) -> ConfigFile:
    """The config file `name` of the base folder (`kind` None) or of the folder of `kind`."""
    folder = directory / KINDS_DIR / kind if kind else directory
    path = folder / f"{name}.json"
    if not path.is_file():
        return ConfigFile(name)
    try:
        data = _json(path)
        check_file(name, data)
    except ConfigError as exc:
        if kind is None:
            raise
        raise ConfigError(f"{KINDS_DIR}/{kind}/{exc}") from None
    return ConfigFile(name, data, True, data.get("placeholder", False), path, kind)


def kind_folders(directory: Path) -> dict[str, Path]:
    """The kind folders of `directory/kinds` (kind -> folder); empty when there is no such
    folder. Strict: `kinds` holds only folders named as the kinds of the project
    (`project_kinds`), and each holds only files named as `CONFIG_FILES` (`<name>.json`). A name
    that starts with a dot is left out. Another entry is a `ConfigError`."""
    top = Path(directory) / KINDS_DIR
    if not top.exists():
        return {}
    kinds = project_kinds(Path(directory))
    if not top.is_dir():
        raise ConfigError(f"{KINDS_DIR}: give a folder of kind folders ({', '.join(kinds)}).")
    out: dict[str, Path] = {}
    wanted = {f"{n}.json" for n in CONFIG_FILES}
    for entry in sorted(top.iterdir(), key=lambda p: p.name):
        if entry.name.startswith("."):
            continue
        if entry.name not in kinds or not entry.is_dir():
            raise ConfigError(
                f"{KINDS_DIR}/{entry.name}: not a kind folder; the kind folders are "
                f"{', '.join(kinds)} (a new kind goes into {TYPES_LABEL})."
            )
        for f in sorted(entry.iterdir(), key=lambda p: p.name):
            if f.name.startswith("."):
                continue
            if f.name not in wanted or not f.is_file():
                raise ConfigError(
                    f"{KINDS_DIR}/{entry.name}/{f.name}: not a config file of a kind; the files "
                    f"are {', '.join(f'{n}.json' for n in CONFIG_FILES)}."
                )
        out[entry.name] = entry
    return out


def check_config(directory: Path) -> list[Path]:
    """Read and check each config file of `directory`: the base files and the files of each
    kind folder. Returns the files of the kind folders, in order. Raises `ConfigError` at the
    first problem."""
    directory = Path(directory)
    load_config(directory)
    out: list[Path] = []
    for kind in kind_folders(directory):
        cfg = load_config(directory, kind)
        out += [f.path for f in cfg.files.values() if f.kind == kind and f.path is not None]
    return out


def config_record(config: Config) -> dict[str, Any] | None:
    """Which config files a harness used: the kind and, for each file of `CONFIG_FILES`, the file
    in the config folder (`derating.json`, `kinds/FM/derating.json`), or None when there is no
    such file (an optional file that is not there is left out). None when there is no config
    folder."""
    if config.directory is None:
        return None
    files: dict[str, str | None] = {}
    for name in CONFIG_FILES:
        f = config.file(name)
        if name in OPTIONAL_FILES and not f.present:
            continue  # a missing optional file changes no report (R97)
        files[f"{name}.json"] = f.source if f.present else None
    return {"kind": config.kind, "files": files}


def config_lines(record: dict[str, Any] | None) -> list[str]:
    """The record of `config_record` for a person, one line each; none without a record."""
    if not record:
        return []
    kind = record.get("kind")
    if kind:
        head = (
            f"Config files (harness kind {kind}: a file of {KINDS_DIR}/{kind}/ replaces the "
            "base file of the same name):"
        )
    else:
        head = "Config files (no harness kind: the base files):"
    lines = [head]
    for name, used in (record.get("files") or {}).items():
        if used is None:
            lines.append(f"  {name}: none")
        elif used == name:
            lines.append(f"  {name}: {used} (base)")
        else:
            lines.append(f"  {name}: {used} (kind {kind})")
    return lines


def check_file(name: str, data: object) -> None:
    """Raise `ConfigError` when `data` cannot be the config file `name`: not one object, an
    unknown key, a `placeholder` that is not true or false, a value of a strict part that is not
    correct (see the module). `library` is `library.json` (`check_library`)."""
    fname = f"{name}.json"
    if not isinstance(data, dict):
        raise ConfigError(f"{fname}: the file holds one JSON object.")
    if name == "library":
        check_library(fname, data)
        return
    keys = file_keys(name)
    unknown = sorted(str(k) for k in data if k not in keys)
    if unknown:
        raise ConfigError(f"{fname}: {unknown[0]}: unknown key; the keys are {', '.join(keys)}.")
    if not isinstance(data.get("placeholder", False), bool):
        raise ConfigError(f"{fname}: placeholder is true or false.")
    if name in STRICT_FILES:
        for key, value in data.items():
            c = CHECKS.get((name, key))
            if c is not None and value is not None and not c.check(value):
                raise ConfigError(f"{fname}: {key}: give {c.what}.")
    if name == "parts":
        _check_parts(fname, data)


def _check_part(fname: str, pid: str, rec: dict[str, Any]) -> None:
    """The strict keys of one part: `generic` (true or false), `crimp_tool` and the masses."""
    generic = rec.get("generic")
    if generic is not None and not isinstance(generic, bool):
        raise ConfigError(f"{fname}: parts.{pid}.generic: give true or false.")
    tool = rec.get("crimp_tool")
    if tool is not None and (not isinstance(tool, str) or not tool.strip()):
        raise ConfigError(f"{fname}: parts.{pid}.crimp_tool: give a text that is not empty.")
    for key in PART_MASS_KEYS:
        value = rec.get(key)
        if value is not None and not _mass(value):
            raise ConfigError(f"{fname}: parts.{pid}.{key}: give a number of 0 or more.")
    no = rec.get(PLAN_NO_KEY)
    if no is not None and not _plan_no(no):
        raise ConfigError(f"{fname}: parts.{pid}.{PLAN_NO_KEY}: give a whole number of 1 or more.")


def _check_parts(fname: str, data: dict[str, Any]) -> None:
    """The `crimp_tool` of each part is a text that is not empty (or `null`); its `mass_g` and
    `mass_g_per_m` (`PART_MASS_KEYS`) are numbers of 0 or more (or `null`); `families` is as
    `family_problem` says; `_library` and `_imports` are as `LIBRARY_CHECKS` and
    `IMPORT_FIELDS` say."""
    flag = data.get("generic_without_part_number")
    if flag is not None and not isinstance(flag, bool):
        raise ConfigError(f"{fname}: generic_without_part_number: give true or false.")
    parts = data.get("parts")
    if isinstance(parts, dict):
        numbered: dict[int, str] = {}
        for pid, rec in parts.items():
            if isinstance(rec, dict):
                _check_part(fname, str(pid), rec)
                no = rec.get(PLAN_NO_KEY)
                if no is not None and int(no) in numbered:
                    raise ConfigError(
                        f"{fname}: parts.{pid}.{PLAN_NO_KEY}: {int(no)} is the {PLAN_NO_KEY} of "
                        f"{numbered[int(no)]} already; give each part its own number."
                    )
                if no is not None:
                    numbered[int(no)] = str(pid)
    families = data.get("families")
    problem = family_problem(families) if families is not None else None
    if problem:
        raise ConfigError(f"{fname}: {problem}.")
    lib = data.get("_library")
    if lib is not None:
        if not isinstance(lib, dict):
            raise ConfigError(f"{fname}: _library: give a mapping of {', '.join(LIBRARY_FIELDS)}.")
        for key, value in lib.items():
            c = LIBRARY_CHECKS.get(str(key))
            if c is None:
                raise ConfigError(
                    f"{fname}: _library.{key}: unknown key; the keys are "
                    f"{', '.join(LIBRARY_FIELDS)}."
                )
            if not c.check(value):
                raise ConfigError(f"{fname}: _library.{key}: give {c.what}.")
    imports = data.get("_imports")
    if imports is None:
        return
    if not isinstance(imports, list):
        raise ConfigError(f"{fname}: _imports: give a list of records of file and sha256.")
    for i, rec in enumerate(imports):
        if not isinstance(rec, dict) or set(rec) != set(IMPORT_FIELDS):
            raise ConfigError(f"{fname}: _imports[{i}]: a record has exactly file and sha256.")
        if not _text(rec["file"]):
            raise ConfigError(f"{fname}: _imports[{i}].file: give the name of the file.")
        if not isinstance(rec["sha256"], str) or not re.fullmatch(SHA256_PATTERN, rec["sha256"]):
            raise ConfigError(
                f"{fname}: _imports[{i}].sha256: give 64 hexadecimal characters in lower case."
            )


def label_format(config: Config) -> str:
    """The label format of the harness plan: `plan.json` `label_format` when a person has reviewed
    the file (a name of `LABEL_FORMATS` or a pattern of the team), else `LABEL_DEFAULT` (the
    typed label, else the MPN form)."""
    f = config.file("plan")
    fmt = f.values().get("label_format") if f.usable else None
    return fmt if isinstance(fmt, str) and _label_format(fmt) else LABEL_DEFAULT


def label_not_connected(config: Config) -> tuple[str, ...]:
    """`plan.json` `label_not_connected` (signal-name patterns, fnmatch) when a person has
    reviewed the file, else none: the field `no` of a label is then empty."""
    f = config.file("plan")
    v = f.values().get("label_not_connected") if f.usable else None
    return tuple(str(x) for x in v) if _names(v) and isinstance(v, list) else ()


def label_open_roles(config: Config) -> dict[str, str]:
    """`plan.json` `label_not_connected_roles` (pin role -> short name) when a person has reviewed
    the file and gives the key, else the default `LABEL_OPEN_ROLES` (signal_ground SGND)."""
    f = config.file("plan")
    v = f.values().get("label_not_connected_roles") if f.usable else None
    if isinstance(v, dict) and _role_map(v):
        return {str(k): str(x) for k, x in v.items()}
    return dict(LABEL_OPEN_ROLES)


def pdf_min_text_mm(config: Config) -> float | None:
    """`plan.json` `pdf_min_text_mm` (the smallest text height of the team on a printed drawing,
    R104 TPL-17) when a person has reviewed the file and gives it, else None: not checked. No
    height is built in."""
    f = config.file("plan")
    v = f.values().get("pdf_min_text_mm") if f.usable else None
    return float(v) if _positive(v) and isinstance(v, int | float) else None


def plan_notes(config: Config) -> tuple[tuple[str | None, tuple[str, ...]], ...]:
    """`plan.json` `notes` (the team notes of the sheet Notes, roadmap R103) when a person has
    reviewed the file, else none: (heading, lines) for each entry, the heading None for a plain
    line (R104 TPL-26)."""
    f = config.file("plan")
    v = f.values().get("notes") if f.usable else None
    if not (_plan_notes(v) and isinstance(v, list)):
        return ()
    return tuple(
        (None, (x,)) if isinstance(x, str) else (str(x["heading"]), tuple(map(str, x["lines"])))
        for x in v
    )


def release_blockers(config: Config) -> tuple[str, ...]:
    """`plan.json` `release_blockers` (rule IDs whose open warnings block a release too, R99)
    when a person has reviewed the file, else none."""
    f = config.file("plan")
    v = f.values().get("release_blockers") if f.usable else None
    return tuple(str(x) for x in v) if _rule_ids(v) and isinstance(v, list) else ()


def signal_colours(config: Config) -> dict[str, list[str]] | None:
    """`colours.json` `signal_colours` (signal-name pattern -> allowed WireViz colour codes) when
    a person has reviewed the file, else None: the rule `wire-colour` is not checked. There is no
    built-in mapping."""
    f = config.file("colours")
    table = f.values().get("signal_colours") if f.usable else None
    if not _signal_colours(table):
        return None
    assert isinstance(table, dict)
    return {str(k): [str(c) for c in v] for k, v in table.items()}


def signal_map(config: Config) -> dict[str, str]:
    """`naming.json` `signal_map` (team name -> project name) when a person has reviewed the file,
    else an empty mapping: no rename."""
    f = config.file("naming")
    names = f.values().get("signal_map") if f.usable else None
    return dict(names) if isinstance(names, dict) else {}


def pairs_names(f: ConfigFile) -> bool:
    """True when the config file is a `naming.json` that tells the rules how its signal names
    pair (`line_ends`, `same_endings` or `prefixes`, `hds.signal_names`)."""
    return f.name == "naming" and f.present and any(k in f.values() for k in NAMING_KEYS)


def role_map(config: Config) -> dict[str, str]:
    """`naming.json` `role_map` (signal-name pattern -> pin role) when a person has reviewed the
    file, else an empty mapping: no role is read from a signal name. There is no built-in
    mapping (REQ-GUI-19)."""
    f = config.file("naming")
    table = f.values().get("role_map") if f.usable else None
    if not _role_map(table):
        return {}
    assert isinstance(table, dict)
    return {str(k): str(v) for k, v in table.items()}


def team_direction_words(config: Config) -> dict[str, dict[str, str]]:
    """`naming.json` `direction_words` (word -> direction and role) when a person has reviewed
    the file, else an empty mapping: the built-in words of `hds.pin_words` alone (R104 TPL-05)."""
    f = config.file("naming")
    table = f.values().get("direction_words") if f.usable else None
    if word_problem(table):
        return {}
    assert isinstance(table, dict)
    return {str(k): {str(a): str(b) for a, b in v.items()} for k, v in table.items()}


def team_pin_columns(config: Config) -> dict[str, str]:
    """`naming.json` `pin_columns` (heading -> column) when a person has reviewed the file, else
    an empty mapping: the built-in headings of `hds.pin_words` alone (R104 TPL-05)."""
    f = config.file("naming")
    table = f.values().get("pin_columns") if f.usable else None
    if columns_problem(table):
        return {}
    assert isinstance(table, dict)
    return {str(k): str(v) for k, v in table.items()}


def pin_table_words(config: Config) -> tuple[dict[str, DirectionWord], dict[str, str]]:
    """The direction words and the column headings that a team's pin table is read with (the
    device table import, the pin table paste): the built-in ones of `hds.pin_words` and those of
    the reviewed `naming.json` (R104 TPL-05)."""
    return (
        direction_words(team_direction_words(config)),
        column_aliases(team_pin_columns(config)),
    )


def reviewed_parts(config: Config) -> dict[str, dict[str, Any]]:
    """The parts of `parts.json` (part ID -> record) when a person has reviewed the file, else an
    empty mapping: the part picker of the Workbench offers no part that nobody reviewed. With
    `"generic_without_part_number": true` in the file, a part with no `part_number` and no
    `generic` of its own reads as `generic: true` (R98); the file itself is not changed."""
    f = config.file("parts")
    values = f.values() if f.usable else {}
    parts = values.get("parts")
    if not isinstance(parts, dict):
        return {}
    out = {str(k): dict(v) for k, v in parts.items() if isinstance(v, dict)}
    if values.get("generic_without_part_number") is True:
        for rec in out.values():
            if "generic" not in rec and not str(rec.get("part_number") or "").strip():
                rec["generic"] = True
    return out


LIBRARY_FILE = "library.json"
LIBRARY_KEYS = ("placeholder", "folder", "exclude", "kicad")


@dataclass(frozen=True)
class KicadSettings:
    """How `hds.library` reads a KiCad netlist (`library.json` `kicad`; each key is optional).

    `references`: `fnmatch` patterns (case matters) of the reference designators of the parts
    that are connectors (the candidates). `exclude_footprints`: patterns of footprints whose
    parts start unticked. `select_field`: when set, only the parts with this symbol field set
    (not empty, not no, false or 0, case ignored) start ticked. `interface_field`: the symbol
    field that gives the interface name. `type_field`: `Value`, `Footprint` or a symbol field:
    the WireViz `type`. `pn_field`: the symbol field that gives the WireViz `pn`. Nothing here is
    a value of a design: the defaults only find the connector parts."""

    references: tuple[str, ...] = ("J*", "P*", "X*")
    exclude_footprints: tuple[str, ...] = ()
    select_field: str | None = None
    interface_field: str | None = None
    type_field: str = "Value"
    pn_field: str | None = None


KICAD_KEYS = (
    "references", "exclude_footprints", "select_field", "interface_field", "type_field",
    "pn_field",
)  # fmt: skip
_KICAD_LISTS = ("references", "exclude_footprints")


def _check_kicad(fname: str, value: object) -> None:
    """`library.json` `kicad`: an object with only the keys of `KICAD_KEYS`; the two lists hold
    texts that are not empty (`references` holds at least one), the others are such texts."""
    if not isinstance(value, dict):
        raise ConfigError(f"{fname}: kicad: give an object with the keys {', '.join(KICAD_KEYS)}.")
    for key, v in value.items():
        if key not in KICAD_KEYS:
            raise ConfigError(
                f"{fname}: kicad.{key}: unknown key; the keys are {', '.join(KICAD_KEYS)}."
            )
        if key in _KICAD_LISTS:
            if (
                not isinstance(v, list)
                or not all(_name(x) for x in v)
                or (key == "references" and not v)
            ):
                raise ConfigError(
                    f"{fname}: kicad.{key}: give a list of names or patterns (texts that are not "
                    'empty and have no spaces at the ends), for example ["J*", "P*"].'
                )
        elif not _name(v):
            raise ConfigError(
                f"{fname}: kicad.{key}: give a field name (a text that is not empty and has no "
                "spaces at the ends)."
            )


def _library_json(directory: Path | None) -> dict[str, Any] | None:
    """The checked object of `config/library.json`, or None when there is no file."""
    if directory is None:
        return None
    path = Path(directory) / LIBRARY_FILE
    if not path.is_file():
        return None
    data = _json(path)
    if not isinstance(data, dict):
        raise ConfigError(f"{path.name}: the file holds one JSON object.")
    check_library(path.name, data)
    return data


def check_library(fname: str, data: dict[str, Any]) -> None:
    """Raise `ConfigError` when `data` cannot be `library.json`: another key than
    `LIBRARY_KEYS`, a `placeholder` that is not true or false, a `folder` that is not a text, an
    `exclude` that is not a list of names, or a `kicad` that `_check_kicad` refuses."""
    unknown = sorted(k for k in data if k not in LIBRARY_KEYS)
    if unknown:
        raise ConfigError(
            f"{fname}: {unknown[0]}: unknown key; the keys are {', '.join(LIBRARY_KEYS)}."
        )
    placeholder = data.get("placeholder", False)
    if not isinstance(placeholder, bool):
        raise ConfigError(f"{fname}: placeholder is true or false.")
    folder = data.get("folder")
    if folder is not None and (not isinstance(folder, str) or not folder.strip()):
        raise ConfigError(f"{fname}: folder: give the folder as a text that is not empty.")
    exclude = data.get("exclude")
    if exclude is not None and (
        not isinstance(exclude, list) or not all(_name(x) for x in exclude)
    ):
        raise ConfigError(
            f"{fname}: exclude: give a list of connector names or patterns (texts that are "
            'not empty and have no spaces at the ends), for example ["J1", "J2"].'
        )
    if "kicad" in data:
        _check_kicad(fname, data["kicad"])


def _name_list(v: object, empty: bool = True) -> bool:
    return isinstance(v, list) and (empty or bool(v)) and all(_name(x) for x in v)


_NAME_SCHEMA: dict[str, Any] = {"type": "string", "pattern": NAME_PATTERN}
_NAMES_TEXT = "a list of names or patterns (texts with no spaces at the ends), for example "
#: The keys of `library.json` that `plan_edits` (`config --set`, the Config window) sets. The
#: file is not one of `CONFIG_FILES`: it tells where the library is, and no rule reads a value
#: of it. `kicad.<key>` is a key of `kicad`.
LIBRARY_EDITS: dict[str, ValueCheck] = {
    "placeholder": PLACEHOLDER,
    "folder": ValueCheck(_text, "the library folder (relative to the config folder)", TEXT),
    "exclude": ValueCheck(
        _name_list,
        _NAMES_TEXT + '["J1", "J2"]',
        {"type": "array", "items": _NAME_SCHEMA},
    ),
    "kicad.references": ValueCheck(
        lambda v: _name_list(v, empty=False),
        _NAMES_TEXT + '["J*", "P*"]',
        {"type": "array", "minItems": 1, "items": _NAME_SCHEMA},
    ),
    "kicad.exclude_footprints": ValueCheck(
        _name_list,
        _NAMES_TEXT + '["EXAMPLE:TestPoint*"]',
        {"type": "array", "items": _NAME_SCHEMA},
    ),
    **{
        f"kicad.{k}": ValueCheck(_name, "a symbol field name", _NAME_SCHEMA)
        for k in ("select_field", "interface_field", "type_field", "pn_field")
    },
}


def library_folder(directory: Path | None) -> Path | None:
    """The connector library folder of `config/library.json` (key `folder`; a relative path is
    relative to the config folder). None when there is no config folder, no file, no `folder` or
    a placeholder file. The file is strict: another key, a `folder` that is not a text or an
    `exclude` that is not a list of names, is a `ConfigError`. The folder need not exist yet. The
    file is optional and is not one of `CONFIG_FILES`: it tells where the library is. It is no
    input itself; the entry files that the rule library-drift reads from the folder are
    (`library_entry_candidates`, `hds.provenance.library_files`)."""
    data = _library_json(directory)
    if data is None or data.get("placeholder", False) or data.get("folder") is None:
        return None
    p = Path(str(data["folder"]).strip())
    return p if p.is_absolute() else Path(str(directory)) / p


# The suffixes of a library entry file: the same as `hds.library.ENTRY_SUFFIXES`.
LIBRARY_ENTRY_SUFFIXES = (".yml", ".yaml")


def library_entry_files(folder: Path) -> list[Path]:
    """The entry files of the library `folder` in the order of `hds.library.entry_files`: sorted
    by name without case (no sidecars, no hidden files)."""
    return sorted(
        (
            p
            for p in Path(folder).iterdir()
            if p.is_file()
            and p.suffix.lower() in LIBRARY_ENTRY_SUFFIXES
            and not p.name.startswith(".")
            and not p.name.lower().endswith(".meta.yaml")
        ),
        key=lambda p: (p.name.casefold(), p.name),
    )


def library_entry_candidates(folder: Path, name: str) -> list[Path]:
    """The entry files of `folder` that can hold the library entry `name` (`NAME` or
    `NAME:ITEM`), in the order that the rule library-drift reads them: the first file of each
    name without suffix (as `hds.library.load_library`) that is `name` or the `NAME` of it."""
    seen: set[str] = set()
    out: list[Path] = []
    for path in library_entry_files(folder):
        if path.stem in seen:
            continue
        seen.add(path.stem)
        if name == path.stem or name.startswith(f"{path.stem}:"):
            out.append(path)
    return out


def library_exclude(directory: Path | None) -> tuple[str, ...]:
    """The connectors of a device that `add_device` leaves out by default (`exclude` of
    `config/library.json`: names or `fnmatch` patterns, for example the interdeck connectors).
    Empty when there is no file, no `exclude` or a placeholder file: there is no built-in list."""
    data = _library_json(directory)
    if data is None or data.get("placeholder", False):
        return ()
    return tuple(str(x) for x in data.get("exclude") or ())


def library_kicad(directory: Path | None) -> KicadSettings:
    """The settings of the KiCad netlist import (`kicad` of `config/library.json`). The defaults
    of `KicadSettings` when there is no config folder, no file, no `kicad` or a placeholder
    file. Strict: an unknown key or a value of the wrong type is a `ConfigError`."""
    data = _library_json(directory)
    if data is None or data.get("placeholder", False) or "kicad" not in data:
        return KicadSettings()
    given = data["kicad"]
    assert isinstance(given, dict)
    values: dict[str, Any] = {
        k: tuple(str(x) for x in v) if k in _KICAD_LISTS else str(v) for k, v in given.items()
    }
    return KicadSettings(**values)


def library_json_schema() -> dict[str, Any]:
    """The JSON Schema (draft 2020-12) of the optional `config/library.json`: the keys of
    `LIBRARY_KEYS`, as `library_folder` reads them."""
    props: dict[str, Any] = {
        "placeholder": {
            "description": "true: the file gives no library folder.",
            "type": "boolean",
        },
        "folder": {
            "description": "The connector library folder; a relative path is relative to the "
            "config folder.",
            "type": "string",
            "pattern": "\\S",
        },
        "exclude": {
            "description": "The connectors of a device that add-device leaves out by default: "
            "names or patterns (fnmatch), for example the interdeck connectors.",
            "type": "array",
            "items": {"type": "string", "pattern": NAME_PATTERN},
        },
        "kicad": {
            "description": "How library import-kicad reads a KiCad netlist. Each key is optional.",
            "type": "object",
            "properties": {
                "references": {
                    "description": "Patterns (fnmatch, case matters) of the reference designators "
                    'of the connector parts. Default: ["J*", "P*", "X*"].',
                    "type": "array",
                    "minItems": 1,
                    "items": {"type": "string", "pattern": NAME_PATTERN},
                },
                "exclude_footprints": {
                    "description": "Patterns (fnmatch) of the footprints whose parts start "
                    "unticked.",
                    "type": "array",
                    "items": {"type": "string", "pattern": NAME_PATTERN},
                },
                "select_field": {
                    "description": "A symbol field: when set, only the parts with this field set "
                    "start ticked.",
                    "type": "string",
                    "pattern": NAME_PATTERN,
                },
                "interface_field": {
                    "description": "The symbol field that gives the interface name.",
                    "type": "string",
                    "pattern": NAME_PATTERN,
                },
                "type_field": {
                    "description": "Value, Footprint or a symbol field: the WireViz type. "
                    "Default: Value.",
                    "type": "string",
                    "pattern": NAME_PATTERN,
                },
                "pn_field": {
                    "description": "The symbol field that gives the WireViz pn.",
                    "type": "string",
                    "pattern": NAME_PATTERN,
                },
            },
            "additionalProperties": False,
        },
    }
    if sorted(props) != sorted(LIBRARY_KEYS) or sorted(props["kicad"]["properties"]) != sorted(
        KICAD_KEYS
    ):
        raise AssertionError(f"library_json_schema: {sorted(set(LIBRARY_KEYS) ^ set(props))}")
    return {
        "$schema": SCHEMA_DIALECT,
        "title": f"Harness Design Studio config/{LIBRARY_FILE}",
        "type": "object",
        "properties": props,
        "additionalProperties": False,
    }


# ---- writing: an empty folder and the profile ----------------------------------------------------


def _read_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    data = _json(path)
    if not isinstance(data, dict):
        raise ConfigError(f"{path.name}: the file holds one JSON object.")
    return data


def write_json(path: Path, data: dict[str, Any]) -> None:
    """A config file as people read it: `placeholder` first, then the keys sorted, UTF-8, with a
    newline at the end (the same bytes for the same data)."""
    ordered: dict[str, Any] = {}
    if "placeholder" in data:
        ordered["placeholder"] = data["placeholder"]
    for key in sorted(k for k in data if k != "placeholder"):
        ordered[key] = data[key]
    text = json.dumps(ordered, indent=2, ensure_ascii=False, sort_keys=False) + "\n"
    atomic_write(path, text, backup=False)


def _carries_values(data: dict[str, Any]) -> bool:
    return any(
        v is not None and v != {} and v != []
        for k, v in data.items()
        if k != "placeholder" and not k.startswith("_")
    )


def init_config(directory: Path) -> list[Path]:
    """Create `directory` and an empty placeholder file (`{"placeholder": true}`) for each of
    `CONFIG_FILES` that is missing, but not for `OPTIONAL_FILES`. An existing file is never
    touched. Returns the files written."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for name in CONFIG_FILES:
        if name in OPTIONAL_FILES:
            continue
        path = directory / f"{name}.json"
        if not path.exists():
            write_json(path, {"placeholder": True})
            written.append(path)
    return written


def _settings(name: str) -> tuple[ProfileSetting, ...]:
    if name not in PROFILE_SETTINGS:
        raise ValueError(f"unknown profile {name!r}; choose one of {', '.join(PROFILES)}")
    return PROFILE_SETTINGS[name]


def _profile_value(data: dict[str, Any], key: str) -> Any:
    """The value of `key` in a config file; `families.<name>` is one family of `families` of
    `parts.json`, `references.<process>` one entry of `references` of `workmanship.json`."""
    head, dot, sub = key.partition(".")
    if not dot:
        return data.get(key)
    inner = data.get(head)
    return inner.get(sub) if isinstance(inner, dict) else None


def profile_kept(directory: Path, name: str) -> list[tuple[ProfileSetting, object]]:
    """The values of profile `name` that `write_profile` leaves alone because a person has set
    another value (setting, the person's value), in the order of the profile."""
    directory = Path(directory)
    out: list[tuple[ProfileSetting, object]] = []
    for s in _settings(name):
        current = _profile_value(_read_json(directory / f"{s.file}.json"), s.key)
        if current is not None and current != s.value:
            out.append((s, current))
    return out


def write_profile(directory: Path, name: str, reviewed: bool = False) -> list[Path]:
    """Apply the opt-in standard profile `name` (one of `PROFILES`) to the config folder.

    `reviewed=False`: each value of the profile is written only where the key is missing or
    `null`. A value a person has already set is KEPT, even when it differs from the standard
    (keep-user-values; `profile_kept` lists those). Each value added is recorded under `_sources`
    with its requirement ID, and every file that gets a value is marked `"placeholder": true`,
    also one that was reviewed before: the new values are not reviewed. A file that gets nothing
    is not written.

    `reviewed=True`: writes no value at all. It records that a person has reviewed the files of
    the profile: `placeholder` becomes false, only for files that exist and carry values.

    Returns the files written, in a stable order."""
    directory = Path(directory)
    settings = _settings(name)
    files = sorted({s.file for s in settings})
    written: list[Path] = []
    if reviewed:
        for fname in files:
            path = directory / f"{fname}.json"
            data = _read_json(path)
            if path.is_file() and _carries_values(data) and data.get("placeholder") is not False:
                data["placeholder"] = False
                write_json(path, data)
                written.append(path)
        return written
    directory.mkdir(parents=True, exist_ok=True)
    for fname in files:
        path = directory / f"{fname}.json"
        data = _read_json(path)
        if path.is_file():  # a file that cannot be read is not changed (nothing is lost)
            check_file(fname, data)
        added = False
        sources = dict(data.get(SOURCES_KEY) or {})
        for s in settings:
            if s.file != fname or _profile_value(data, s.key) is not None:
                continue
            _put(data, s.key, copy.deepcopy(s.value))  # never shared with the table
            sources[s.key] = f"{s.source}: {s.note}"
            added = True
        if added:
            data[SOURCES_KEY] = dict(sorted(sources.items()))
            data["placeholder"] = True  # the values the profile set are not reviewed
            write_json(path, data)
            written.append(path)
    return written


# ---- one key at a time: `config --set` and the Config window -------------------------------------


@dataclass(frozen=True)
class ConfigEdit:
    """The change of one key: `old` and `new` are None when the key is not set."""

    file: str
    key: str
    old: Any
    new: Any

    @property
    def target(self) -> str:
        return f"{self.file}.{self.key}"

    @property
    def changed(self) -> bool:
        return bool(self.old != self.new)

    def text(self) -> str:
        was = "not set" if self.old is None else show(self.old)
        if not self.changed:
            return (
                f"{self.target} is not set"
                if self.new is None
                else (f"{self.target} is already {show(self.new)}")
            )
        if self.new is None:
            return f"unset {self.target} (was {was})"
        return f"set {self.target} = {show(self.new)} (was {was})"


def show(value: object) -> str:
    """A value as JSON text."""
    return json.dumps(value, ensure_ascii=False)


@dataclass
class ConfigPlan:
    """The edits of `plan_edits` and the files as they will be; nothing is written yet."""

    directory: Path
    edits: list[ConfigEdit]
    data: dict[str, dict[str, Any]]

    def notes(self) -> list[str]:
        """A line for each changed file that stays a placeholder: the rules do not use it."""
        out = []
        for name in dict.fromkeys(e.file for e in self.edits if e.changed):
            if self.data[name].get("placeholder") is True:
                out.append(
                    f"{name}.json is a placeholder: the tools do not use it until a person "
                    f"reviews it and sets {name}.placeholder false."
                )
        return out

    def write(self) -> list[Path]:
        """Write each changed file (through a temporary file); returns the files written."""
        written: list[Path] = []
        for name in dict.fromkeys(e.file for e in self.edits if e.changed):
            path = self.directory / f"{name}.json"
            self.directory.mkdir(parents=True, exist_ok=True)
            write_json(path, self.data[name])
            written.append(path)
        return written


def split_target(target: str) -> tuple[str, str, ValueCheck]:
    """`derating.contact_current_factor` -> (file, key, its check). Raises `ConfigError` for an
    unknown file or key, with the names that are known."""
    name, dot, key = target.strip().partition(".")
    if not dot or not key:
        raise ConfigError(f"{target}: give FILE.KEY, for example derating.contact_current_factor.")
    if name not in EDITABLE_FILES:
        raise ConfigError(
            f"{name}: unknown config file; the files are {', '.join(EDITABLE_FILES)}."
        )
    keys = settable(name)
    head, _dot, sub = key.partition(".")
    if head == SOURCES_KEY and sub and name != "library":
        if name == "parts" and _name(sub):  # the source of a part record, by its part ID
            return name, key, SOURCE_CHECK
        if name == "workmanship" and _reference_key(sub):  # the source of one reference
            return name, key, SOURCE_CHECK
        if sub not in keys or sub == "placeholder" or sub.startswith("_library."):
            known = ", ".join(k for k in keys if k != "placeholder" and "." not in k)
            raise ConfigError(f"{target}: give the source of a key of {name}.json: {known}.")
        return name, key, SOURCE_CHECK
    if key not in keys and name == "workmanship" and _reference_key(key):
        return name, key, REFERENCE_CHECK  # a process of the team's own
    if key not in keys:
        if key in file_keys(name):
            raise ConfigError(
                f"{target}: a tool writes this key ({_writer(key)}); it cannot be set here."
            )
        raise ConfigError(f"{target}: unknown key; the keys are {', '.join(keys)}.")
    return name, key, keys[key]


#: The files that `plan_edits` edits: the config files and `library.json`.
EDITABLE_FILES = (*CONFIG_FILES, "library")
#: The source of a value (`_sources.<key>`): where it comes from, in words, as the profile writes
#: it ("ECSS-Q-ST-30-11_0140051: Table 6-10") or as a person types it ("EXAMPLE: ...").
SOURCE_CHECK = ValueCheck(
    _text, "the source of the value in words, for example a requirement ID and a note", TEXT
)


def _reference_key(key: str) -> bool:
    """`references.<process>` with a process name (no spaces at its ends, no dot)."""
    head, dot, sub = key.partition(".")
    return head == "references" and bool(dot) and _name(sub) and "." not in sub


def source_target(target: str) -> str | None:
    """The target of the source of `FILE.KEY` (`FILE._sources.KEY`), or None for a key that has
    no source (`placeholder`, `_library.*`, any key of `library.json`). One reference of
    `workmanship.json` has its own source (`workmanship._sources.references.<process>`)."""
    name, _dot, key = target.partition(".")
    if name == "workmanship" and _reference_key(key):
        return f"{name}.{SOURCES_KEY}.{key}"
    if name in ("library", "parts") or key == "placeholder" or "." in key or not key:
        return None
    return f"{name}.{SOURCES_KEY}.{key}"


def _writer(key: str) -> str:
    return {
        SOURCES_KEY: "config --apply-profile",
        "parts": "import-parts, or edit parts.json",
        "_imports": "import-parts",
    }.get(key, "a tool")


def parse_value(text: str, check: ValueCheck) -> Any:
    """The value a person typed: JSON (`0.5`, `true`, `["A", "B"]`, `{"A": "B"}`), or, for a key
    that holds a text, the text as typed. A text that is not JSON stays a text (its check then
    says what is wrong)."""
    if check.schema.get("type") == "string" and not text.lstrip().startswith('"'):
        return text
    try:
        return json.loads(text)
    except (ValueError, RecursionError):
        return text


def plan_edits(directory: Path, changes: Sequence[tuple[str, str | None]]) -> ConfigPlan:
    """Plan the edits `(FILE.KEY, value text)` of the config folder `directory`; a value of None
    removes the key. All or nothing: each target, each value and each file as it will be gets
    the checks of the loader, and the first problem raises `ConfigError`. A file that does not
    exist starts as `{"placeholder": true}`: a value typed here does not make a file reviewed."""
    directory = Path(directory)
    data: dict[str, dict[str, Any]] = {}
    edits: list[ConfigEdit] = []
    for target, text in changes:
        name, key, check = split_target(target)
        if name not in data:
            path = directory / f"{name}.json"
            empty: dict[str, Any] = {} if name == "library" else {"placeholder": True}
            current = _json(path) if path.is_file() else empty
            try:
                check_file(name, current)
            except ConfigError as exc:
                raise ConfigError(f"{exc} Correct the file first.") from None
            data[name] = copy.deepcopy(current)
        new = None if text is None else parse_value(text, check)
        if text is not None and (new is None or not check.check(new)):
            shown = "null" if new is None else show(new)
            raise ConfigError(f"{name}.{key}: give {check.what}, not {shown}.")
        old = _put(data[name], key, new)
        check_file(name, data[name])
        edits.append(ConfigEdit(name, key, old, new))
    return ConfigPlan(directory, edits, data)


def _put(data: dict[str, Any], key: str, value: Any) -> Any:
    """Set (or with None remove) `key` of `data`; `_library.name` is `name` in `_library`.
    Returns the old value."""
    head, dot, sub = key.partition(".")
    if dot:
        inner = data.get(head)
        inner = dict(inner) if isinstance(inner, dict) else {}
        old = inner.get(sub)
        if value is None:
            inner.pop(sub, None)
        else:
            inner[sub] = value
        if inner:
            data[head] = inner
        else:
            data.pop(head, None)
        return old
    old = data.get(key)
    if value is None:
        data.pop(key, None)
    else:
        data[key] = value
    return old


def current_value(directory: Path | None, target: str) -> Any:
    """The value of `FILE.KEY` in the folder (None when it is not set or cannot be read)."""
    if directory is None:
        return None
    try:
        name, key, _check = split_target(target)
        data = _read_json(Path(directory) / f"{name}.json")
    except (ConfigError, OSError):
        return None
    head, dot, sub = key.partition(".")
    value = data.get(head)
    return (value.get(sub) if isinstance(value, dict) else None) if dot else value


def library_record(directory: Path | None) -> tuple[dict[str, str], list[dict[str, str]]]:
    """`_library` and `_imports` of `parts.json` in `directory`; empty when the file is missing or
    cannot be read (the loader names the problem)."""
    if directory is None:
        return {}, []
    try:
        data = _read_json(Path(directory) / "parts.json")
        check_file("parts", data)
    except (ConfigError, OSError):
        return {}, []
    lib = data.get("_library") or {}
    return dict(lib), [dict(r) for r in data.get("_imports") or []]


# ---- JSON Schema ---------------------------------------------------------------------------------

SCHEMA_DIALECT = "https://json-schema.org/draft/2020-12/schema"  # an identifier, never fetched


def _nullable(check: ValueCheck) -> dict[str, Any]:
    return {"description": f"Give {check.what}.", "anyOf": [check.schema, {"type": "null"}]}


def json_schema(name: str, part_record: dict[str, Any] | None = None) -> dict[str, Any]:
    """The JSON Schema (draft 2020-12) of the config file `name`, made from `file_keys` and the
    checks above. `part_record` is the schema of one part of `parts.json` (`hds.schema` gives the
    fields of `hds.drc.parts`)."""
    if name not in CONFIG_FILES:
        raise ConfigError(f"{name}: unknown config file; the files are {', '.join(CONFIG_FILES)}.")
    props: dict[str, Any] = {
        "placeholder": {
            "description": "true: a person has not reviewed the values yet; the tools do not "
            "use the file.",
            "type": "boolean",
        },
        SOURCES_KEY: {
            "description": "Written by config --apply-profile: key -> requirement ID and note.",
            "type": "object",
            "additionalProperties": {"type": "string"},
        },
    }
    for (f, key), check in CHECKS.items():
        if f == name:
            props[key] = _nullable(check)
    if name == "parts":
        props["parts"] = {
            "description": "Part ID -> the record of the part.",
            "type": "object",
            "additionalProperties": part_record or {"type": "object"},
        }
        props["_library"] = {
            "description": "The parts library, typed by a person: name, version, source, date.",
            "type": "object",
            "properties": {k: c.schema for k, c in LIBRARY_CHECKS.items()},
            "additionalProperties": False,
        }
        props["_imports"] = {
            "description": "Written by import-parts: each file read, with its SHA-256.",
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "file": TEXT,
                    "sha256": {"type": "string", "pattern": SHA256_PATTERN},
                },
                "required": list(IMPORT_FIELDS),
                "additionalProperties": False,
            },
        }
    if list(props) != list(file_keys(name)):  # the schema has each key, and no other
        raise AssertionError(f"json_schema({name}): {sorted(set(file_keys(name)) ^ set(props))}")
    return {
        "$schema": SCHEMA_DIALECT,
        "title": f"Harness Design Studio config/{name}.json",
        "type": "object",
        "properties": props,
        "additionalProperties": False,
    }
