# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The values each config file may hold (`CHECKS`, `LIBRARY_CHECKS`), the rating families of
`parts.json`, the plan numbers, and the project types and kinds."""

from __future__ import annotations

import json
import math
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any, NamedTuple

from hds.config.base import (
    BLOCK_NAMES,
    CHANGE_VERSION_DEFAULT,
    COVER_EXAMPLE,
    COVER_FIELDS,
    LABEL_EXAMPLE,
    LABEL_EXAMPLES,
    LABEL_FIELDS,
    LABEL_FORMATS,
    LABEL_OPEN_ROLES,
    NOTES_LAYOUTS,
    PARTIAL_L,
    PARTS_KEYS,
    PROFILE_SETTINGS,
    RULE_IDS,
    SOURCES_KEY,
    WORKMANSHIP_PROCESSES,
    Config,
    ConfigError,
    _bonding,
    _bundle_table,
    _factor,
    _flag,
    _gauge_table_check,
    _name,
    _names,
    _non_negative,
    _pairs,
    _partial_table,
    _plan_notes,
    _positive,
    _result_words,
    _rule_ids,
    _temperature,
    _text,
    _whole,
    result_words_problem,
)
from hds.config.labels import (
    _day,
    _label_format,
    _role_map,
    _signal_colours,
    _signal_map,
    change_version_ok,
    cover_pattern_fields,
)
from hds.pin_words import DIRECTIONS, columns_problem, word_problem
from hds.signal_names import devices_problem, line_ends_ok, prefixes_ok, same_endings_problem
from hds.vocabulary import SHIPPED, TYPES_LABEL, Types, TypesError, load_types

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
    # what exactly is wrong with a value that fails the check, or None (R143 result_words)
    problem: Callable[[object], str | None] | None = None

    def wrong(self, value: object) -> str:
        """` (the problem)` for a value that fails the check, when the check can say it."""
        found = self.problem(value) if self.problem is not None else None
        return f" ({found})" if found else ""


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
    ("plan", "notes_layout"): ValueCheck(
        lambda v: v in NOTES_LAYOUTS,
        "beside (the sheet Notes of the harness plan has each pigtail colour code table in "
        "column B and the team notes beside it in column E, the legend below both; the default) "
        "or stacked (the team notes, the legend and the tables one under the other)",
        {"enum": list(NOTES_LAYOUTS)},
    ),
    # R110: the version of a new row of the change register of a harness
    ("plan", "change_version"): ValueCheck(
        change_version_ok,
        "a text of one line with the running number {n} once, which may have a width such as "
        "{n:03}: the version that a new row of the change register of a harness gets, for "
        "example C-{n} (C-1, C-2, ...). Without the key: " + CHANGE_VERSION_DEFAULT,
        {"type": "string", "pattern": r"^\S(.*\S)?$"},
    ),
    # R99: the rules whose open warnings block a release besides the shipped ones
    # (`hds.drc.release.BLOCKING_RULES`), for example ["part-generic"]
    ("plan", "release_blockers"): ValueCheck(
        _rule_ids,
        "a list of rule IDs whose open warnings block a release too, for example "
        '["part-generic"] (an ID that is no rule of the rule report is refused)',
        {"type": "array", "minItems": 1, "items": {"enum": list(RULE_IDS)}},
    ),
    # R143: the team's words for a passed and a failed test; without the key the test results
    # list the written texts and judge none (HF3-06)
    ("plan", "result_words"): ValueCheck(
        _result_words,
        'a mapping of passed and failed to the team\'s words, for example {"passed": ["PASS", '
        '"OK"], "failed": ["FAIL", "NOK"]}: a Result cell whose first word is one of them (any '
        "case) counts as passed or failed in the test results; any other text counts as other",
        {
            "type": "object",
            "properties": {
                k: {
                    "type": "array",
                    "minItems": 1,
                    "items": {"type": "string", "pattern": r"^\S+$"},
                }
                for k in ("passed", "failed")
            },
            "required": ["passed", "failed"],
            "additionalProperties": False,
        },
        result_words_problem,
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


def settable(name: str, directory: Path | None = None) -> dict[str, ValueCheck]:
    """The keys of file `name` that `plan_edits` may set, with their checks. The table `parts`
    and `_imports` (`import-parts`) are written by a tool, not here. The source of a value
    (`_sources.<key>`, `source_target`) is set next to its value and is not listed here.

    `directory`, the config folder: `workmanship.references.<process>` is listed for each pin
    termination of the project (`config/types.json`: IDC, ferrule, ...), each process that a
    profile writes (forming) and each process the file already has, not only for the shipped
    ones (REC-07: a process of the team's own could be set only as the whole map in JSON)."""
    if name == "library":
        return dict(LIBRARY_EDITS)
    out = {"placeholder": PLACEHOLDER}
    out.update({k: c for (f, k), c in CHECKS.items() if f == name})
    if name == "parts":
        out.update({f"_library.{k}": c for k, c in LIBRARY_CHECKS.items()})
    if name == "workmanship":  # one reference at a time (any other process: split_target)
        processes = workmanship_processes(directory)
        out.update({f"references.{p}": REFERENCE_CHECK for p in processes})
    return out


def workmanship_processes(directory: Path | None = None) -> tuple[str, ...]:
    """The processes of `workmanship.json` `references` that the Config window offers, in
    order: the pin terminations (of the project when `directory` is its config folder, with a
    `types.json` that can be read), the fixed processes, those that a profile writes, and
    those that the file of `directory` already names. No name twice."""
    terminations = SHIPPED.termination_keys()
    if directory is not None:
        try:
            terminations = project_types(directory).termination_keys()
        except ConfigError:
            pass  # the loader names the problem; the shipped ones are offered
    profiled = [
        s.key.partition(".")[2]
        for settings in PROFILE_SETTINGS.values()
        for s in settings
        if s.file == "workmanship" and s.key.startswith("references.")
    ]
    own: list[str] = []
    if directory is not None:
        try:
            data = json.loads((Path(directory) / "workmanship.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = None
        refs = data.get("references") if isinstance(data, dict) else None
        if isinstance(refs, dict):
            own = [str(k) for k in refs if _name(k) and "." not in str(k)]
    return tuple(dict.fromkeys((*terminations, *WORKMANSHIP_PROCESSES, *profiled, *own)))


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
