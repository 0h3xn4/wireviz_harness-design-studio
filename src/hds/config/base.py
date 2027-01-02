# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The names of the config files and folders, `ConfigError`, the loaded files (`ConfigFile`,
`Config`), the rule profiles (`PROFILE_SETTINGS`) and the readers of single values.

The base of `hds.config` (roadmap R108): it imports no other module of the package."""

from __future__ import annotations

import difflib
import json
import math
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from hds.colours import COLOUR_HEX
from hds.files import disk_message
from hds.vocabulary import SHIPPED, SHIPPED_KINDS, Types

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
# the harness name), `change` the version of the last row of the change register (sidecar
# `changes`, R110). The harness's own WireViz `metadata.company` comes before `cover_company`.
COVER_FIELDS = ("harness", "kind", "pn", "revision", "title", "change")
COVER_KEYS = ("cover_document_number", "cover_release", "cover_company", "cover_contact")
COVER_EXAMPLE = "DOC-{harness}-{revision}"
# The two big lines of the cover (R104 TPL-24), texts with the same fields: `cover_title` (A17,
# such as the project name; without it the WireViz `metadata.title`, else the harness name, which
# the harness sheet keeps in H6) and `cover_plan_line` (A19; without it "<harness> Harness Plan").
COVER_TITLE_KEYS = ("cover_title", "cover_plan_line")
# The version of a new row of the change register of a harness (roadmap R110, plan.json
# `change_version`): a text with the running number `{n}` once, with an optional width such as
# `{n:03}` (SV001, SV002, ...). The default is the pattern of the team template; a team writes
# its own (`C-{n}`, `{n:02}`).
CHANGE_VERSION_DEFAULT = "SV{n:03}"
# The names of the blocks of the 5.3 harness sheet (R104 TPL-27, plan.json `block_names`): its
# title (H8), the title of each near block and of each far device side name `connector`, the
# connector name in the harness (the WireViz connector ID, as the team template names the CON
# blocks; the default), or `device`, the device and its connector (`<device>-<connector>`, the
# sidecar mates_device and mates_connector; HDS 6.32 and before).
BLOCK_NAMES = ("connector", "device")
BLOCK_NAMES_DEFAULT = "connector"
# The layout of the sheet Notes of the harness plan (roadmap R111, plan.json `notes_layout`):
# `beside`, the table of each pigtail colour code in column B and the team notes beside it in
# column E as the team template has them, the legend below both (the default), or `stacked`, the
# team notes, the legend and the tables one under the other in column B (HDS 6.33 and before).
NOTES_LAYOUTS = ("beside", "stacked")
NOTES_LAYOUT_DEFAULT = "beside"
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
# The ratings of a part that the tools read (`parts.json` `ratings` of a part and of a family,
# the rules, `import-parts`). A team may name a rating of its own in `derating.json`
# `contact_rating_key`.
RATING_KEYS = (
    "contact_current_a",
    "rated_voltage_v",
    "dielectric_withstand_v",
    "max_temp_c",
    "mating_cycles",
    "shield_insulated",
    "conductive_finish",
    "resistance_ohm_per_km",
)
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
    file); `kind` is the kind whose folder it came from (None for the base file).

    A reviewed file of a kind changes only the keys that it holds (6.48.0): `data` is then the
    values of the base file (when a person reviewed it) with those of the kind file over them,
    key by key, and `under` is the base file. A key that the kind file sets to `null` has no
    value for the kind. A kind file that is still a placeholder is not used: the base file is,
    with the kind file in `unused`. Before 6.48.0 a kind file replaced the base file whole."""

    name: str
    data: dict[str, Any] = field(default_factory=dict)
    present: bool = False
    placeholder: bool = False
    path: Path | None = None
    kind: str | None = None
    under: ConfigFile | None = None  # the base file under a reviewed file of a kind
    unused: ConfigFile | None = None  # a placeholder file of the kind that is not used
    own_keys: frozenset[str] = frozenset()  # the keys that a file of a kind holds itself

    def from_kind(self, key: str) -> bool:
        """True when the value of `key` comes from the file of the kind (not from the base file
        under it)."""
        return bool(self.kind) and (self.under is None or key in self.own_keys)

    @property
    def source(self) -> str:
        """The file in the config folder, with `/`: `derating.json` or `kinds/FM/derating.json`."""
        own = f"{self.name}.json"
        return f"{KINDS_DIR}/{self.kind}/{own}" if self.kind else own

    @property
    def label(self) -> str:
        """The file as a message names it: `config/derating.json`, `config/kinds/FM/...`, and
        for a file of a kind over a reviewed base file `config/kinds/FM/derating.json over
        config/derating.json` (a key that neither holds is not set in either)."""
        if self.under is not None and self.under.usable:
            return f"config/{self.source} over config/{self.under.source}"
        return f"config/{self.source}"

    @property
    def read(self) -> tuple[ConfigFile, ...]:
        """Each file behind these values that exists: the file itself, the base file under a
        file of a kind, the placeholder file of a kind that is not used. A change of any of them
        can change a result (provenance, `check_config`)."""
        files = (self, self.under, self.unused)
        return tuple(f for f in files if f is not None and f.present and f.path is not None)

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
# contact rating of the Micro-D family (MIL-DTL-83513) as a family of `parts.json`, 3 A from a
# maker's catalogue (`MICRO_D_SOURCE`: the specification gives no rating); it writes no part and
# no maker's pattern (a team adds its own patterns to the family). `nasa-std-8739.4a`:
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


# The contact rating of the profile `mil-dtl-83513` is a maker's rating, not a value of the
# specification: MIL-DTL-83513H w/Amendment 2 (a detail specification) and its sheets /1J and /3K
# give no current rating for a contact, only a 2.5 A test current for contact resistance (Table
# III) (VAL1-01). The 3 A comes from the maker's performance specification named here, as read
# on 2027-01-01; a team that buys from another maker enters that maker's rating.
MICRO_D_SOURCE = (
    "Glenair, Inc., Micro-D Performance Specifications (High Performance Micro-D Connectors and "
    "Cables), page A-12, Rev. 12.07.20, 3.1.5 Current rating; not a value of MIL-DTL-83513H, "
    "which gives no contact current rating"
)
MICRO_D_NOTE = (
    "current rating 3.0 A per contact, continuous duty from -55 degC to +150 degC, tested to "
    "EIA-364-70 (maker's rating; check the rating of your maker)"
)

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
                       MICRO_D_SOURCE, MICRO_D_NOTE),
    ),
}  # fmt: skip

# `nasa-std-8739.4a`: the workmanship references of NASA-STD-8739.4A, "Workmanship Standard for
# Crimping, Interconnecting Cables, Harnesses, and Wiring", as the cover of the edition used names
# it: with Change 4 (2022-04-13; Revision A approved 2016-06-30). Changes 3 and 4 are editorial:
# every paragraph cited here was checked against Change 4 (VAL1-07, S-05). Chapter and paragraph
# numbers with short titles in own words (no text of the standard), one per process of
# `hds.workmanship`; the review list of a splice from the design practice 7.2.32 to 7.2.41; and the
# one number that the standard gives for a splice: 11.3.2, at most four shield grounding wires plus
# a drain wire in one splice when shields are grounded as a group. It sets no `max_wires_per_joint`:
# the standard gives no general count of wires in a splice.
NASA = "NASA-STD-8739.4A with Change 4"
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


# The IDs of the rules of the rule report (`hds.drc.RULES`; `hds.drc` checks at import that the
# two lists are the same): `plan.json` `release_blockers` names only these (DOCS-05).
RULE_IDS: tuple[str, ...] = (
    "bom-text-markup", "box-connector-shared", "box-connector-unknown", "bundle-current",
    "category-mixed",
    "connector-check-stale", "connector-lookalike", "connector-manufacturer", "connector-voltage",
    "current-over-contact", "current-over-wire", "current-unbalanced", "depth-missing",
    "emc-class-split", "emc-mixed", "gauge-unit-missing", "interface-shield-missing",
    "interface-tie", "joint-unmarked", "joint-wire-count", "length-missing", "level-conflict",
    "level-missing", "library-drift",
    "link-direction", "link-power-return", "link-signal-mismatch", "link-unpaired",
    "mate-mismatch", "mating-cycles", "pair-untwisted", "part-generic", "part-number-missing",
    "part-number-unapproved", "part-unapproved", "part-unused", "pdf-text-size", "pigtail-colour",
    "pin-shared", "pin-shared-mark", "plan-ends", "power-return-adjacent", "power-return-short",
    "req-unknown",
    "shield-bonding", "shield-parts", "shield-pin-missing", "shield-pin-wired",
    "shield-place-not-stated", "shield-splice-count", "shield-wrong-end", "signal-unshielded",
    "splice-undefined", "temperature-margin", "termination-unknown", "text-not-drawable",
    "voltage-drop", "wire-colour", "wire-direction", "wire-end-open", "wire-signal-mismatch",
    "wire-specification", "wire-voltage", "wireviz-warning", "yaml-reads-as",
)  # fmt: skip


def _unknown_rule_id(key: str, v: object) -> str | None:
    """The problem of the first entry of the list `v` (at `key`) that is no rule ID of
    `RULE_IDS`, with the closest rule ID (or all of them) and how to fix it; None when each
    entry is one, or when `v` is not a list of texts (the value check says that)."""
    problems = _unknown_rule_ids(key, v)
    return problems[0] if problems else None


def _unknown_rule_ids(key: str, v: object) -> list[str]:
    """The problem of each entry of the list `v` (at `key`) that is no rule ID of `RULE_IDS`,
    with the closest rule ID (or all of them) and how to fix it; empty when each entry is one,
    or when `v` is not a list of texts (the value check says that)."""
    if not isinstance(v, list):
        return []
    out: list[str] = []
    for i, x in enumerate(v):
        if not isinstance(x, str) or x in RULE_IDS:
            continue
        close = difflib.get_close_matches(x, RULE_IDS, n=1)
        if close:
            out.append(
                f"{key}[{i}]: there is no rule {x}; did you mean {close[0]}? Write the rule ID "
                "as the rule report shows it."
            )
        else:
            out.append(
                f"{key}[{i}]: there is no rule {x}. Write a rule ID as the rule report shows "
                f"it: {', '.join(RULE_IDS)}."
            )
    return out


def _rule_ids(v: object) -> bool:
    return (
        isinstance(v, list)
        and bool(v)
        and all(isinstance(x, str) and re.fullmatch(r"[a-z0-9-]+", x) for x in v)
    )


# The team's own words for a test result (roadmap R143, plan.json `result_words`): the kinds a
# word may count as, in the order of the status text. Nothing is shipped: the words are the
# team's ("PASS", "OK", "i.O."), and without the key the tool lists the texts and judges none.
RESULT_WORD_KINDS = ("passed", "failed")
RESULT_WORD_TRIM = ".,;:!"  # cut from the end of the first word of a Result cell ("PASS:")


@dataclass(frozen=True)
class ResultWords:
    """The team's words for a passed and a failed test (`plan.json` `result_words`). A *Result*
    cell counts as passed or failed when its first word, without `RESULT_WORD_TRIM` at its end,
    is one of the words of that kind, in any case (`pass`, `Pass:`, `PASS 0.2 Ohm`); any other
    written text counts as other."""

    passed: tuple[str, ...]
    failed: tuple[str, ...]

    def kind(self, text: str) -> str:
        """`passed`, `failed` or `other` (also for an empty text)."""
        words = text.split()
        first = words[0].rstrip(RESULT_WORD_TRIM).casefold() if words else ""
        if first and first in {w.casefold() for w in self.passed}:
            return "passed"
        if first and first in {w.casefold() for w in self.failed}:
            return "failed"
        return "other"


def result_words_problem(v: object) -> str | None:
    """What is wrong with `result_words` of `plan.json`, or None when it is correct: a mapping
    with both `passed` and `failed`, each a list of words (no spaces, not only punctuation), no
    word twice in either kind or in both, in any case."""
    if not isinstance(v, dict):
        return 'give a mapping such as {"passed": ["PASS"], "failed": ["FAIL"]}'
    for key in v:
        if key not in RESULT_WORD_KINDS:
            return f"result_words.{key}: unknown key; the keys are passed and failed"
    seen: dict[str, str] = {}
    for kind in RESULT_WORD_KINDS:
        words = v.get(kind)
        if not isinstance(words, list) or not words:
            return f'result_words.{kind}: give a list of words, for example ["PASS"]'
        for w in words:
            if not isinstance(w, str) or not w or w != "".join(w.split()):
                return f"result_words.{kind}: {w!r}: give one word without spaces"
            if not w.rstrip(RESULT_WORD_TRIM):
                return f"result_words.{kind}: {w!r}: give a word, not only punctuation"
            key = w.rstrip(RESULT_WORD_TRIM).casefold()
            if key in seen:
                return f"result_words.{kind}: {w!r} is given twice (also in {seen[key]})"
            seen[key] = kind
    return None


def _result_words(v: object) -> bool:
    return result_words_problem(v) is None


def _bonding(v: object) -> bool:
    return v == "both_ends_backshell"


def _flag(v: object) -> bool:
    return isinstance(v, bool)


SCHEMA_DIALECT = "https://json-schema.org/draft/2020-12/schema"  # an identifier, never fetched
