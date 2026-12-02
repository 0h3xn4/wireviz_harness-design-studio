# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Check and fill in the engineering configuration (D-11).

The real derating, ampacity and EMC values will come from the program's standard later. This
module makes that handover safe: it lists exactly which values are still missing and what depends
on each, validates values when they arrive (a factor above 1 or an ampacity that falls as the
wire gets bigger is rejected with a reason), and reads an ampacity table from a CSV so nobody has
to type JSON by hand. It never supplies a number itself.
"""

import math
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

from harness_design_studio.core import (
    counterparts,
    label_format,
    settings,
    signal_map,
    standard_profiles,
)
from harness_design_studio.core.commands import Op, SetConfig
from harness_design_studio.core.issues import Issue
from harness_design_studio.core.model import Project
from harness_design_studio.core.model.config import ConfigFile
from harness_design_studio.core.vcs import roles

Table = list[list[str]]
SHIELD_ENDS = ("backshell_360", "pigtail", "floating")


@dataclass(frozen=True)
class Need:
    file: str
    key: str
    what: str  # plain language
    used_by: str  # what stays "not checked" or "pending" until it is set


NEEDS: tuple[Need, ...] = (
    Need("derating", "ampacity_a_by_awg", "current each wire gauge may carry, in amperes, as {\"20\": 5.0, ...}", "wire sizing, wire current check"),
    Need("derating", "bundle_derating", "factor (above 0, at most 1) for wires in a bundle", "wire sizing, wire current check"),
    Need("derating", "temperature_derating", "factor (above 0, at most 1) for the maximum ambient temperature", "wire sizing, wire current check"),
    Need("derating", "contact_current_factor", "fraction (above 0, at most 1) of a contact's rating that may be used", "contact current check"),
    Need("derating", "max_voltage_drop_v", "largest allowed voltage drop, in volts", "wire sizing, voltage drop check"),
    Need("derating", "spare_pin_fraction", "share of pins (0 to 1) that must stay spare", "spare pin check"),
    Need("generation", "conductor_resistivity_ohm_m", "conductor resistivity in ohm metres", "wire sizing, voltage drop check"),
    Need("generation", "shield_end_a", "grounding of shield end A: backshell_360, pigtail or floating", "shield grounding check, shield ends in generated harnesses"),
    Need("generation", "shield_end_b", "grounding of shield end B: backshell_360, pigtail or floating", "shield grounding check, shield ends in generated harnesses"),
    Need("generation", "service_loop_m", "extra length added at each end, in metres", "wire lengths (excluded while unset)"),
    Need("generation", "power_signal_gap_pins", "empty pins between power and signal pins", "pin allocation (0 used while unset)"),
    Need("generation", "mass_margin_fraction", "margin added to masses (0 or more)", "mass with margin"),
    Need("generation", "test_continuity_max_ohm", "largest resistance accepted as continuous, in ohms", "continuity test limits"),
    Need("generation", "test_isolation_min_mohm", "smallest insulation resistance accepted, in megohms", "isolation test limits"),
    Need("generation", "test_isolation_voltage_v", "test voltage for the isolation test, in volts", "isolation test limits"),
    Need("segregation", "category_pairs_to_separate", "pairs of interface categories that must not share a harness, for example [[\"power\", \"analog\"]]", "category separation check"),
    Need("emc", "conflicting_class_pairs", "pairs of EMC classes that must not share a harness, for example [[\"A\", \"B\"]]", "EMC separation check"),
)  # fmt: skip


# Values that are not part of the hand-over list above: the rules of the supplied standards
# (D-131) stay silent until a profile or an engineer sets them. They are listed apart so that
# `missing`, `report` and `harness-design-studio config` keep saying exactly what they said before.
OPTIONAL_NEEDS: tuple[Need, ...] = (
    Need("derating", "max_ambient_temperature_c", "hottest ambient temperature, in degrees Celsius", "temperature margin check"),
    Need("derating", "connector_temperature_margin_c", "how far below its maximum rating a connector must stay, in degrees Celsius", "temperature margin check"),
    Need("derating", "wire_temperature_margin_c", "how far below its maximum rating a wire must stay, in degrees Celsius", "temperature margin check"),
    Need("derating", "connector_voltage_factor_withstand", "share (above 0, at most 1) of the dielectric withstanding voltage a connector may work at", "connector working voltage check"),
    Need("derating", "connector_voltage_factor_rated", "share (above 0, at most 1) of the rated voltage a connector may work at", "connector working voltage check"),
    Need("derating", "wire_voltage_factor", "share (above 0, at most 1) of the rated voltage a wire may work at", "wire working voltage check"),
    Need("derating", "max_mating_cycles", "most mating and de-mating cycles the programme may use", "mating cycles check"),
    Need("derating", "bundle_factor_by_count", "derating factor K by number of wires in a bundle, as {\"1\": 1, \"2\": 0.9, ...}", "bundle current check, wire sizing"),
    Need("generation", "power_return_gap_pins", "unassigned contacts between power and return pins", "power and return pin check"),
    Need("emc", "shield_bonding", "how shields are bonded: both_ends_backshell", "shield bonding check, shield parts check"),
    Need("emc", "same_class_one_bundle", "true if wires of one EMC class must share one bundle", "EMC class split check"),
    Need("segregation", "level_pairs_to_separate", "pairs of signal level words that must not be joined, for example [[\"28V\", \"3V3\"]]", "signal level check"),
)  # fmt: skip


def need_for(file: str, key: str) -> Need | None:
    """The description of a value, whether it is a required one or an optional one."""
    return next((n for n in (*NEEDS, *OPTIONAL_NEEDS) if (n.file, n.key) == (file, key)), None)


def _cfg(project: Project, name: str) -> dict[str, object]:
    c = project.config.get(name)
    return dict(c.values) if c is not None else {}


def missing(project: Project) -> list[Need]:
    """The values of `NEEDS` that are not set. The single bundle factor is not missing when the
    table of bundle factors by wire count is set: wire sizing uses the table instead
    (`generate.sizing.size_wire`), so asking for both would ask for a value nobody needs (5.3.0)."""
    derating = _cfg(project, "derating")
    by_count = derating.get("bundle_factor_by_count")
    table = isinstance(by_count, dict) and bool(by_count)
    return [
        n
        for n in NEEDS
        if _cfg(project, n.file).get(n.key) is None
        and not (table and n.file == "derating" and n.key == "bundle_derating")
    ]


def _num(v: object) -> float | None:
    """A finite number (not a bool, not inf or nan); anything else is not a number here."""
    if isinstance(v, int | float) and not isinstance(v, bool) and math.isfinite(v):
        return float(v)
    return None


def _pairs_ok(v: object) -> bool:
    """Pairs of two different names, each pair once (["A","B"] and ["B","A"] are the same pair)."""
    if not isinstance(v, list) or not all(
        isinstance(p, list) and len(p) == 2 and all(isinstance(x, str) and x for x in p) for p in v
    ):
        return False
    pairs = [frozenset(p) for p in v]
    return all(len(p) == 2 for p in pairs) and len(set(pairs)) == len(pairs)


def validate(project: Project) -> list[Issue]:
    """Problems with values that ARE set (unset values are not problems, only 'missing')."""
    out: list[Issue] = []

    def bad(n: Need, why: str) -> None:
        out.append(
            Issue(
                "error",
                "config_invalid",
                f"config/{n.file}.json: {n.key} {why}.",
                f"config/{n.file}.json",
                f"{n.file}.{n.key}",
            )
        )

    for n in NEEDS:
        v = _cfg(project, n.file).get(n.key)
        if v is None:
            continue
        if n.key in ("bundle_derating", "temperature_derating", "contact_current_factor"):
            x = _num(v)
            if x is None or not 0 < x <= 1:
                bad(n, "must be a number above 0 and at most 1")
        elif n.key == "spare_pin_fraction":
            x = _num(v)
            if x is None or not 0 <= x < 1:
                bad(n, "must be a number from 0 up to (not including) 1")
        elif n.key in (
            "max_voltage_drop_v",
            "conductor_resistivity_ohm_m",
            "test_continuity_max_ohm",
            "test_isolation_min_mohm",
            "test_isolation_voltage_v",
        ):
            x = _num(v)
            if x is None or x <= 0:
                bad(n, "must be a number above 0")
        elif n.key in ("service_loop_m", "mass_margin_fraction", "power_signal_gap_pins"):
            x = _num(v)
            if x is None or x < 0 or (n.key == "power_signal_gap_pins" and x != int(x)):
                bad(
                    n,
                    "must be a number of 0 or more"
                    + (" (a whole number)" if n.key == "power_signal_gap_pins" else ""),
                )
        elif n.key in ("shield_end_a", "shield_end_b"):
            if v not in SHIELD_ENDS:
                bad(n, f"must be one of {', '.join(SHIELD_ENDS)}")
        elif n.key in ("category_pairs_to_separate", "conflicting_class_pairs"):
            if not _pairs_ok(v):
                bad(
                    n,
                    'must be a list of pairs of two different names, each pair once, for example [["A", "B"]]',
                )
        elif n.key == "ampacity_a_by_awg":
            out.extend(_validate_ampacity(n, v))
    out.extend(validate_model(project))
    out.extend(validate_titleblock(project))
    out.extend(validate_harness_plan(project))
    out.extend(validate_counterparts(project))
    out.extend(validate_pair_suffixes(project))
    out.extend(validate_level_pairs(project))
    out.extend(validate_distinct_roles(project))
    out.extend(validate_asbuilt(project))
    out.extend(validate_checklist(project))
    out.extend(validate_far_device_names(project))
    out.extend(validate_signal_map(project))
    out.extend(standard_profiles.validate(project))
    return out


def annotation_issues(project: Project) -> list[Issue]:
    """Warnings for the comments of the config files (`_about`, opt-in) that differ from what the
    registry says now: one for each file and key, naming both, in a fixed order. A file without
    comments has none. NOT part of `validate`: generation treats every issue of `validate` as an
    error of the values, and a comment is never a value. `validate` (the command) and `config`
    add these; `settings --annotate` fixes them."""
    out: list[Issue] = []
    for name in sorted(project.config):
        where = f"config/{name}.json"
        for key, what in settings.about_problems(name, project.config[name].about):
            out.append(
                Issue(
                    "warning",
                    "config_about_stale",
                    f"{where}: _about for '{key}' {what}. `harness-design-studio settings "
                    "PROJECT --annotate` writes it again.",
                    where,
                    f"{name}.{key}",
                )
            )
    return out


def naming_issues(project: Project) -> list[Issue]:
    """Warnings for the name patterns of `config/naming.json` that Generate will not use (5.2.0,
    design section 4.4): Generate uses the default for such a pattern and warns. A warning, not an
    error, so `check` keeps its exit code; NOT part of `validate` (generation treats every issue of
    `validate` as an error of the values). `validate` (the command) adds these; setting a pattern
    (`plan_set_value`) refuses one with the same words."""
    from harness_design_studio.core.generate.naming import DEFAULTS, pattern_problem

    where = "config/naming.json"
    out: list[Issue] = []
    for key, value in sorted(_cfg(project, "naming").items()):
        if key in DEFAULTS and isinstance(value, str):
            why = pattern_problem(key, value)
            if why is not None:
                out.append(
                    Issue(
                        "warning",
                        "naming_pattern",
                        f"{where}: {key}: {why}. Generate uses the default {DEFAULTS[key]}.",
                        where,
                        f"naming.{key}",
                    )
                )
    return out


_MODEL_NUMBERS: dict[str, tuple[float, float, bool]] = {  # key: (lowest, highest, whole)
    "return_path_conductors": (1, 4, True),
    "single_path_conductors": (1, 4, True),
    "service_loops_per_wire": (0, 4, True),
    "cut_allowance_m": (0, 10, False),
    "twist_takeup_fraction": (0, 0.5, False),
    "resistivity_temperature_coefficient": (0, 0.01, False),
    "resistivity_reference_temperature_c": (-100, 200, False),
    "bom_wire_allowance_fraction": (0, 1, False),
    "bom_contact_spare_fraction": (0, 1, False),
}
_MODEL_CHOICES: dict[str, tuple[str, ...]] = {
    "bundle_basis": ("all_wires", "loaded_wires", "busiest_segment"),
    "length_model": ("path_plus_loops", "path_loops_allowance_twist"),
    "length_reference": ("rear", "face"),
    "drop_model": ("dc_solid", "dc_at_ambient"),
    "mass_model": ("connectors_and_wires", "full_bom"),
    "pin_fit_strategy": ("first_fit", "last_fit", "spread"),
    "connector_choice": ("first_free", "fewest_spare_pins", "most_spare_pins"),
    "label_format": label_format.FORMATS,
}
_MODEL_TEMPLATES = {  # key: the fields its text may use (core/label_format.py)
    "label_wire_template": label_format.WIRE_FIELDS,
    "label_connector_template": label_format.CONNECTOR_FIELDS,
}
_MODEL_NAMES = ("return_path_categories", "pin_allocation_categories", "readiness_blocking")


def validate_model(project: Project) -> list[Issue]:
    """The model settings (config/model.json): numbers in their ranges, choices from their lists and
    names as lists of text. A key that is not a model setting is reported, so a typo is not silent."""
    values = _cfg(project, "model")
    where = "config/model.json"
    out: list[Issue] = []

    def bad(key: str, why: str) -> None:
        out.append(
            Issue("error", "config_invalid", f"{where}: {key} {why}.", where, f"model.{key}")
        )

    known = set(_MODEL_NUMBERS) | set(_MODEL_CHOICES) | set(_MODEL_NAMES) | set(_MODEL_TEMPLATES)
    for key, v in values.items():
        if key not in known:
            bad(key, "is not a setting of the model (see harness-design-studio settings)")
        elif v is None:
            continue
        elif key in _MODEL_CHOICES:
            if v not in _MODEL_CHOICES[key]:
                bad(key, f"must be one of {', '.join(_MODEL_CHOICES[key])}")
        elif key in _MODEL_TEMPLATES:
            if not isinstance(v, str):
                bad(key, 'must be text, for example "{wire} to {to}"')
            elif v.strip() and (why := label_format.check_template(v, _MODEL_TEMPLATES[key])):
                bad(key, why)
        elif key in _MODEL_NAMES:
            if not isinstance(v, list) or not all(isinstance(c, str) and c for c in v):
                bad(key, 'must be a list of names, for example ["power", "ground"]')
        else:
            low, high, whole = _MODEL_NUMBERS[key]
            x = _num(v)
            if x is None or not low <= x <= high or (whole and x != int(x)):
                kind = "a whole number" if whole else "a number"
                bad(key, f"must be {kind} from {low:g} to {high:g}")
    return out


def _validate_ampacity(n: Need, v: object) -> list[Issue]:
    where = f"config/{n.file}.json"

    def err(msg: str) -> list[Issue]:
        return [
            Issue("error", "config_invalid", f"{where}: {n.key} {msg}.", where, f"{n.file}.{n.key}")
        ]

    if not isinstance(v, dict) or not v:
        return err('must be a table of gauge and amperes, for example {"20": 5.0}')
    table: dict[int, float] = {}
    for k, a in v.items():
        try:
            gauge = int(k)
        except TypeError, ValueError:
            return err(f"has '{k}' as a gauge; gauges are whole numbers such as 20")
        amps = _num(a)
        if not 0 <= gauge <= 40 or amps is None or amps <= 0:
            return err(
                f"has an impossible entry for gauge {k}: gauge 0 to 40 and amperes above 0 are needed"
            )
        table[gauge] = amps
    ordered = sorted(table)  # a smaller AWG number is a bigger wire and must carry at least as much
    for small, big in zip(ordered, ordered[1:], strict=False):
        if table[small] < table[big]:
            return err(
                f"says gauge {small} (the bigger wire) carries less than gauge {big}; check the table"
            )
    return []


def plan_ampacity_import(table: Table) -> tuple[dict[str, float], list[str]]:
    """Read a two-column table (gauge, amperes) with or without a header row. Returns the table
    for `ampacity_a_by_awg` and a list of row problems; nothing is applied if there are any."""
    problems: list[str] = []
    out: dict[str, float] = {}
    for n, row in enumerate(table, start=1):
        if len(row) < 2:
            problems.append(f"Row {n}: needs a gauge and an ampere value")
            continue
        g, a = row[0].strip(), row[1].strip().replace(",", ".")
        if n == 1 and not g.lstrip("-").isdigit():
            continue  # header row
        try:
            gauge, amps = int(g), float(a)
        except ValueError:
            problems.append(
                f"Row {n}: '{row[0]}' and '{row[1]}' are not a gauge and an ampere value"
            )
            continue
        if not 0 <= gauge <= 40 or not amps > 0 or amps == float("inf"):
            problems.append(f"Row {n}: gauge {gauge} with {row[1]} A is not possible")
        elif str(gauge) in out:
            problems.append(f"Row {n}: gauge {gauge} appears twice")
        else:
            out[str(gauge)] = amps
    if not out and not problems:
        problems.append("The table has no data rows")
    return out, problems


def with_value(cfg: ConfigFile, key: str, value: object) -> ConfigFile:
    return ConfigFile(
        name=cfg.name,
        placeholder=cfg.placeholder,
        values={**cfg.values, key: value},
        about=cfg.about,
    )


def report(project: Project) -> tuple[str, bool]:
    """The hand-over checklist as text, and whether every value is set and valid."""
    todo, problems = missing(project), validate(project)
    lines = [f"Engineering values: {len(NEEDS) - len(todo)} of {len(NEEDS)} set."]
    table = _cfg(project, counterparts.CONFIG_FILE).get(counterparts.CONFIG_KEY)
    if table is not None and counterparts.check_pairs(table) is None:  # only when a project sets it
        count = len(table) if isinstance(table, list) else 0
        lines.append(
            f"Signal counterparts: {count} pair{'s' if count != 1 else ''} of words set in "
            f"config/{counterparts.CONFIG_FILE}.json ({counterparts.CONFIG_KEY}); the link review "
            "and the pairing read them instead of the table the tool ships with."
        )
    if roles.distinct_roles_on(project):  # only when a project sets it
        lines.append(
            "Release roles: the author, the checker and the person who releases must be three "
            f"different people (config/{roles.CONFIG_FILE}.json, {roles.CONFIG_KEY})."
        )
    for n in todo:
        lines.append(f"- MISSING config/{n.file}.json {n.key}: {n.what}. Needed for: {n.used_by}.")
    lines += [f"- INVALID {i.message}" for i in problems]
    lines += [f"- STALE COMMENT {i.message}" for i in annotation_issues(project)]
    still = sorted(
        name
        for name, c in project.config.items()
        if c.placeholder and name in {n.file for n in NEEDS}
    )
    if still:
        lines.append(
            f"Files still marked as placeholder: {', '.join(still)}. After a person has reviewed "
            f"them: `harness-design-studio config DIR --reviewed {','.join(still)}`."
        )
    decisions = {
        "segmentation": "the rule for how interfaces are grouped into harnesses is confirmed",
        "titleblock": "the title block fields are confirmed",
    }
    waiting = sorted(
        name
        for name, c in project.config.items()
        if c.placeholder and name in decisions and name not in {n.file for n in NEEDS}
    )
    for name in waiting:  # not values to type in: a person reviews the file and says so
        lines.append(
            f"Not reviewed yet: config/{name}.json is a placeholder until {decisions[name]}. Review "
            f"it, then mark it reviewed: `harness-design-studio config DIR --reviewed {name}`."
        )
    return "\n".join(lines), not todo and not problems


TITLEBLOCK_FIELDS = (
    "project", "harness_id", "title", "version", "date", "author", "checker", "approver",
    "sheet", "status",
)  # fmt: skip
TITLEBLOCK_DEFAULT = ("project", "harness_id", "title", "version", "status", "sheet")


def validate_titleblock(project: Project) -> list[Issue]:
    """`titleblock.json` `fields` must be a list of known field names, each at most once. Any
    of them may be left out (the sheet number too); a missing or empty list means the default."""
    raw = _cfg(project, "titleblock").get("fields")
    if raw is None:
        return []
    where = "config/titleblock.json"

    def err(why: str) -> list[Issue]:
        return [
            Issue(
                "error",
                "config_invalid",
                f"{where}: fields {why}. The fields are: {', '.join(TITLEBLOCK_FIELDS)}.",
                where,
                "titleblock.fields",
            )
        ]

    if not isinstance(raw, list):
        return err("must be a list of field names")
    for f in raw:
        if not isinstance(f, str):
            return err("must contain only field names written as text")
    unknown = [f for f in raw if f not in TITLEBLOCK_FIELDS]
    if unknown:
        shown = ", ".join(f"'{f[:30]}'" for f in unknown[:3])
        return err(f"names a field that does not exist ({shown})")
    twice = sorted({f for f in raw if raw.count(f) > 1})
    if twice:
        return err(f"lists '{twice[0]}' more than once")
    return []


HARNESS_PLAN_KEYS = ("colour_rule", "colour_codes", "notes")
COLOUR_RULES = ("wire", "pin_code")
_CODE_KEYS = frozenset({"name", "parts", "pins", "example"})


def _colour_code_problem(code: object) -> str | None:
    """Why one entry of `colour_codes` is not a code: a name, the connector parts it applies to,
    the table of pins and colours, and the optional mark `example` (design of 3.0.0 section 6)."""
    if not isinstance(code, dict):
        return "must hold codes written as objects"
    if set(code) - _CODE_KEYS:
        return f"has a code with a key that is not {', '.join(sorted(_CODE_KEYS))}"
    if not isinstance(code.get("name"), str) or not code["name"].strip():
        return "has a code without a name"
    parts = code.get("parts", [])
    if not isinstance(parts, list) or not all(isinstance(x, str) for x in parts):
        return f"code '{code['name'][:30]}': parts must be a list of part IDs"
    pins = code.get("pins", {})
    if not isinstance(pins, dict) or not all(isinstance(v, str) for v in pins.values()):
        return f"code '{code['name'][:30]}': pins must map each pin to a colour written as text"
    if not isinstance(code.get("example", False), bool):
        return f"code '{code['name'][:30]}': example must be true or false"
    return None


def validate_harness_plan(project: Project) -> list[Issue]:
    """The optional `config/harness_plan.json` (format 3, design of 3.0.0 section 4.1): the colour
    rule (`wire` or `pin_code`), the colour codes and the note lines. No file: nothing to check."""
    if "harness_plan" not in project.config:
        return []
    return harness_plan_issues(_cfg(project, "harness_plan"))


def harness_plan_issues(values: Mapping[str, object]) -> list[Issue]:
    """The checks of `validate_harness_plan` on the values of the file (also before they are
    written: the editor's *Settings > Harness plan* refuses a change that `validate` would)."""
    where = "config/harness_plan.json"
    out: list[Issue] = []

    def bad(key: str, why: str) -> None:
        out.append(
            Issue("error", "config_invalid", f"{where}: {key} {why}.", where, f"harness_plan.{key}")
        )

    for key, v in values.items():
        if key not in HARNESS_PLAN_KEYS:
            bad(key, f"is not a setting of the harness plan ({', '.join(HARNESS_PLAN_KEYS)})")
        elif v is None:
            continue
        elif key == "colour_rule" and v not in COLOUR_RULES:
            bad(key, f"must be one of {', '.join(COLOUR_RULES)}")
        elif key == "colour_codes":
            if not isinstance(v, list):
                bad(key, "must be a list of colour codes")
                continue
            names = [c.get("name") for c in v if isinstance(c, dict)]
            for code in v:
                why = _colour_code_problem(code)
                if why is not None:
                    bad(key, why)
                    break
            else:
                twice = sorted({str(n) for n in names if names.count(n) > 1})
                parts = [p for c in v for p in dict.fromkeys(c.get("parts", []))]
                shared = sorted({p for p in parts if parts.count(p) > 1})
                if twice:
                    bad(key, f"names the code '{twice[0][:30]}' more than once")
                elif shared:  # a part takes its colours from one code only (section 6)
                    bad(key, f"names the part '{shared[0][:30]}' in more than one code")
        elif key == "notes" and not (isinstance(v, list) and all(isinstance(x, str) for x in v)):
            bad(key, "must be a list of lines of text")
    return out


def validate_counterparts(project: Project) -> list[Issue]:
    """`naming.json` `signal_counterparts` (1.9.0) must be a list of pairs of two different words
    of letters, no word in two pairs. Not set (or null) is not a problem: the table the tool ships
    with is used. An empty list is allowed: then only equal names are paired."""
    raw = _cfg(project, counterparts.CONFIG_FILE).get(counterparts.CONFIG_KEY)
    if raw is None or (why := counterparts.check_pairs(raw)) is None:
        return []
    where = f"config/{counterparts.CONFIG_FILE}.json"
    return [
        Issue(
            "error",
            "config_invalid",
            f"{where}: {counterparts.CONFIG_KEY} {why}.",
            where,
            f"{counterparts.CONFIG_FILE}.{counterparts.CONFIG_KEY}",
        )
    ]


PAIR_SUFFIXES_FILE, PAIR_SUFFIXES_KEY = "naming", "pair_suffixes"
_ENDING = re.compile(r"[A-Za-z0-9+-]{1,3}")


def pair_suffixes_problem(value: object) -> str | None:
    """Why a value is not a table of pair endings (None when it is one): a list of pairs of two
    different endings of 1 to 3 characters (letters, digits, `+` and `-`), compared exactly, and no
    ending in two pairs, so a pair is there once (design of 4.2.0, section 7.2). An empty list is a
    table with no pairs: no two signals are a pair by their names."""
    if not isinstance(value, list):
        return 'must be a list of pairs of endings, for example [["+", "-"], ["P", "N"]]'
    seen: set[str] = set()
    for pair in value:
        if not (
            isinstance(pair, list)
            and len(pair) == 2
            and all(isinstance(e, str) and _ENDING.fullmatch(e) for e in pair)
        ):
            return (
                "must be a list of pairs of two endings of 1 to 3 characters (letters, digits, "
                '+ and -), for example ["P", "N"]'
            )
        if pair[0] == pair[1]:
            return f"has the pair '{pair[0]}' and '{pair[1]}', which is one ending twice"
        for e in pair:
            if e in seen:
                return f"uses the ending '{e}' in two pairs; an ending meets one other ending"
            seen.add(e)
    return None


def validate_pair_suffixes(project: Project) -> list[Issue]:
    """`naming.json` `pair_suffixes` (4.2.0) must be a table of pair endings (`pair_suffixes_problem`).
    Not set (or null) is not a problem: the endings of the registry are used (`+ -`, `P N`, `H L`).
    A table that is refused is not used: no two signals are a pair by their names until it is
    corrected."""
    raw = _cfg(project, PAIR_SUFFIXES_FILE).get(PAIR_SUFFIXES_KEY)
    if raw is None or (why := pair_suffixes_problem(raw)) is None:
        return []
    where = f"config/{PAIR_SUFFIXES_FILE}.json"
    return [
        Issue(
            "error",
            "config_invalid",
            f"{where}: {PAIR_SUFFIXES_KEY} {why}.",
            where,
            f"{PAIR_SUFFIXES_FILE}.{PAIR_SUFFIXES_KEY}",
        )
    ]


LEVEL_PAIRS_FILE, LEVEL_PAIRS_KEY = "segregation", "level_pairs_to_separate"
LEVEL_WORD_LENGTH = 200  # the longest level a pin holds (the Name type of the model)


def level_word(text: str) -> str:
    """A level word as the rule `level-conflict` compares it: the spaces around it and the case
    left out (`RS422-3V3` is ` rs422-3v3 `); no number is read out of it (design of 4.2.0, 5.2)."""
    return text.strip().casefold()


def level_pairs_problem(value: object) -> str | None:
    """Why a value is not a table of level pairs (None when it is one): a list of pairs of two
    different words, each pair once, each word at most 200 characters, the words compared as
    `level_word` compares them, so `["3V3", "3v3"]` is one word twice."""
    if not (
        isinstance(value, list)
        and all(
            isinstance(p, list)
            and len(p) == 2
            and all(isinstance(x, str) and level_word(x) for x in p)
            for p in value
        )
    ):
        return 'must be a list of pairs of two different names, each pair once, for example [["28V", "3V3"]]'
    if any(len(x) > LEVEL_WORD_LENGTH for p in value for x in p):
        return f"has a word longer than {LEVEL_WORD_LENGTH} characters"
    pairs = [frozenset(level_word(x) for x in p) for p in value]
    for p, words in zip(value, pairs, strict=True):
        if len(words) != 2:
            return f"has the pair '{p[0]}' and '{p[1]}', which is one word twice (case and outer spaces do not count)"
    for n, words in enumerate(pairs):
        if words in pairs[:n]:
            p = value[n]
            return f"has the pair '{p[0]}' and '{p[1]}' twice"
    return None


def validate_level_pairs(project: Project) -> list[Issue]:
    """`segregation.json` `level_pairs_to_separate` (4.2.0) must be a table of level pairs
    (`level_pairs_problem`). Not set (or null) is not a problem: the rule `level-conflict` is
    silent. A table that is refused keeps the rule silent too, and `config-invalid` says why."""
    raw = _cfg(project, LEVEL_PAIRS_FILE).get(LEVEL_PAIRS_KEY)
    if raw is None or (why := level_pairs_problem(raw)) is None:
        return []
    where = f"config/{LEVEL_PAIRS_FILE}.json"
    return [
        Issue(
            "error",
            "config_invalid",
            f"{where}: {LEVEL_PAIRS_KEY} {why}.",
            where,
            f"{LEVEL_PAIRS_FILE}.{LEVEL_PAIRS_KEY}",
        )
    ]


def validate_distinct_roles(project: Project) -> list[Issue]:
    """`naming.json` `release_distinct_roles` (1.9.0) must be true or false. Not set (or null) is
    not a problem: it is the same as false, today's behaviour."""
    raw = _cfg(project, roles.CONFIG_FILE).get(roles.CONFIG_KEY)
    if raw is None or isinstance(raw, bool):
        return []
    where = f"config/{roles.CONFIG_FILE}.json"
    return [
        Issue(
            "error",
            "config_invalid",
            f"{where}: {roles.CONFIG_KEY} must be true or false.",
            where,
            f"{roles.CONFIG_FILE}.{roles.CONFIG_KEY}",
        )
    ]


ASBUILT_TOLERANCE_KEYS = ("asbuilt_cut_tolerance_mm", "asbuilt_strip_tolerance_mm")


def validate_asbuilt(project: Project) -> list[Issue]:
    """The optional as-built settings: the two tolerances of `generation.json` must be numbers of 0
    or more, and `naming.json` `release_requires_asbuilt` must be true or false. Not set (or null)
    is not a problem: it is today's behaviour (no tolerance, no gate)."""
    out: list[Issue] = []
    where = "config/generation.json"
    for key in ASBUILT_TOLERANCE_KEYS:
        raw = _cfg(project, "generation").get(key)
        x = _num(raw)
        if raw is not None and (x is None or x < 0):
            out.append(Issue("error", "config_invalid", f"{where}: {key} must be a number of 0 or more.", where, f"generation.{key}"))  # fmt: skip
    raw = _cfg(project, "naming").get("release_requires_asbuilt")
    if raw is not None and not isinstance(raw, bool):
        where = "config/naming.json"
        out.append(Issue("error", "config_invalid", f"{where}: release_requires_asbuilt must be true or false.", where, "naming.release_requires_asbuilt"))  # fmt: skip
    return out


CHECKLIST_FILE, CHECKLIST_KEY = "naming", "review_checklist"
CHECKLIST_MAX_POINTS = 100
CHECKLIST_POINT_LENGTH = 300
CHECKLIST_RANGE = "a list of points, each one line of 1 to 300 characters, each once, at most 100"
# what makes a text more than one line (str.splitlines breaks at each of these)
_LINE_BREAKS = frozenset("\n\r\v\f\x1c\x1d\x1e\x85\u2028\u2029")


def checklist_problem(value: object) -> str | None:
    """Why a value is not a review checklist (None when it is one): a list of points in the order a
    reviewer goes through them, each one line of text of 1 to 300 characters (the spaces around
    it left out), each point once (compared after trimming and folding the case), at most 100
    points (design of 4.3.0, section 3.1). An empty list is a project without a checklist."""
    why = f"must be {CHECKLIST_RANGE}"
    if not isinstance(value, list) or len(value) > CHECKLIST_MAX_POINTS:
        return why
    seen: set[str] = set()
    for point in value:
        if not isinstance(point, str):
            return why
        text = point.strip()
        if not 1 <= len(text) <= CHECKLIST_POINT_LENGTH or _LINE_BREAKS.intersection(text):
            return why
        if text.casefold() in seen:
            return why
        seen.add(text.casefold())
    return None


def validate_checklist(project: Project) -> list[Issue]:
    """`naming.json` `review_checklist` (4.3.0) must be a review checklist (`checklist_problem`).
    Not set (or null) is not a problem: the project has no checklist. A list that is refused is no
    checklist for the review view, and `config-invalid` says why."""
    raw = _cfg(project, CHECKLIST_FILE).get(CHECKLIST_KEY)
    if raw is None or (why := checklist_problem(raw)) is None:
        return []
    where = f"config/{CHECKLIST_FILE}.json"
    return [
        Issue(
            "error",
            "config_invalid",
            f"{where}: {CHECKLIST_KEY} {why}.",
            where,
            f"{CHECKLIST_FILE}.{CHECKLIST_KEY}",
        )
    ]


def plan_set_checklist(project: Project, points: Sequence[str] | None) -> ValuePlan:
    """The ops that set the review checklist (`naming.json` `review_checklist`) to `points`, in
    their order and with the spaces around each left out, or why not: a list that
    `checklist_problem` refuses (with the text of the check), a read-only project, a release that
    froze the file. None or no point takes the key out, so the project has no checklist and its
    file is as it was before the key existed. One undo step; `value` is the list as stored (None
    when the key is taken out). Nothing else of the file changes."""
    from harness_design_studio.core.errors import TransactionError
    from harness_design_studio.core.vcs.locks import check_locks

    wanted = [p.strip() if isinstance(p, str) else p for p in points] if points else None
    if wanted is not None and (why := checklist_problem(wanted)) is not None:
        return _fail(f"config/{CHECKLIST_FILE}.json: {CHECKLIST_KEY} {why}.")
    if project.read_only:
        return _fail("This project is read-only (saved by a newer tool version). Use Save as.")
    old = project.config.get(CHECKLIST_FILE)
    if (old.values.get(CHECKLIST_KEY) if old is not None else None) == wanted:
        return ValuePlan([], None, wanted)
    base = old if old is not None else ConfigFile(name=CHECKLIST_FILE, placeholder=False, values={})
    values = {k: v for k, v in base.values.items() if k != CHECKLIST_KEY}
    if wanted is not None:
        values[CHECKLIST_KEY] = wanted
    ops: list[Op] = [
        SetConfig(
            ConfigFile(
                name=base.name, placeholder=base.placeholder, values=values, about=base.about
            )
        )
    ]
    try:
        check_locks(project, ops)
    except TransactionError as exc:
        return _fail(exc.problems[0] if exc.problems else str(exc))
    return ValuePlan(ops, None, wanted)


FAR_DEVICE_FILE, FAR_DEVICE_KEY = "naming", "far_device_names"


def validate_far_device_names(project: Project) -> list[Issue]:
    """`naming.json` `far_device_names` (4.4.0) must be true or false. Not set (or null) is not a
    problem: it is the same as false, the behaviour of 4.3.0."""
    raw = _cfg(project, FAR_DEVICE_FILE).get(FAR_DEVICE_KEY)
    if raw is None or isinstance(raw, bool):
        return []
    where = f"config/{FAR_DEVICE_FILE}.json"
    return [
        Issue(
            "error",
            "config_invalid",
            f"{where}: {FAR_DEVICE_KEY} must be true or false.",
            where,
            f"{FAR_DEVICE_FILE}.{FAR_DEVICE_KEY}",
        )
    ]


def validate_signal_map(project: Project) -> list[Issue]:
    """`naming.json` `signal_map` (4.4.0) must be a signal map (`signal_map.check`, design of 4.4.0
    section 5.1). Not set (or null) is not a problem: the project has no map. A table that is
    refused is no map for the importers, and `config-invalid` says why."""
    raw = _cfg(project, signal_map.CONFIG_FILE).get(signal_map.CONFIG_KEY)
    if raw is None or (why := signal_map.check(raw)) is None:
        return []
    where = f"config/{signal_map.CONFIG_FILE}.json"
    return [
        Issue(
            "error",
            "config_invalid",
            f"{where}: {signal_map.CONFIG_KEY} {why}.",
            where,
            f"{signal_map.CONFIG_FILE}.{signal_map.CONFIG_KEY}",
        )
    ]


def _plan_set_key(project: Project, file: str, key: str, wanted: object) -> ValuePlan:
    """The ops that set `key` of `config/<file>.json` to `wanted` (None takes the key out, so the
    file is as it was before the key existed), or why not: a read-only project, a release that
    froze the file. No op when the file holds the value already. One undo step; nothing else of
    the file changes."""
    from harness_design_studio.core.errors import TransactionError
    from harness_design_studio.core.vcs.locks import check_locks

    if project.read_only:
        return _fail("This project is read-only (saved by a newer tool version). Use Save as.")
    old = project.config.get(file)
    if (old.values.get(key) if old is not None else None) == wanted:
        return ValuePlan([], None, wanted)
    base = old if old is not None else ConfigFile(name=file, placeholder=False, values={})
    values = {k: v for k, v in base.values.items() if k != key}
    if wanted is not None:
        values[key] = wanted
    ops: list[Op] = [
        SetConfig(
            ConfigFile(
                name=base.name, placeholder=base.placeholder, values=values, about=base.about
            )
        )
    ]
    try:
        check_locks(project, ops)
    except TransactionError as exc:
        return _fail(exc.problems[0] if exc.problems else str(exc))
    return ValuePlan(ops, None, wanted)


def plan_set_far_device_names(project: Project, value: object) -> ValuePlan:
    """The ops that switch `naming.json` `far_device_names` on or off, or why not (design of 4.4.0
    section 8.2). `value` is a bool or the text on/yes/true or off/no/false (anything else is
    refused). On writes `true`; off takes the key out of the file, so a project that tried the
    setting and went back has the bytes it had. `value` of the plan is True or False."""
    if isinstance(value, bool):
        on = value
    elif isinstance(value, str) and value.strip().casefold() in ("on", "yes", "true"):
        on = True
    elif isinstance(value, str) and value.strip().casefold() in ("off", "no", "false"):
        on = False
    else:
        return _fail("Signal names name the far device: say on or off.")
    plan = _plan_set_key(project, FAR_DEVICE_FILE, FAR_DEVICE_KEY, True if on else None)
    return ValuePlan(plan.ops, plan.error, on) if plan.ok else plan


def plan_set_signal_map(project: Project, value: Mapping[str, str] | None) -> ValuePlan:
    """The ops that set the project's signal map (`naming.json` `signal_map`) to `value`, or why
    not: a table that `signal_map.check` refuses (with the text of the check), a read-only
    project, a release that froze the file. None or an empty table takes the key out, so the
    project has no map and its file is as it was before the key existed. One undo step; `value`
    of the plan is the table as stored (None when the key is taken out)."""
    wanted = dict(value) if value else None
    if wanted is not None and (why := signal_map.check(wanted)) is not None:
        return _fail(f"config/{signal_map.CONFIG_FILE}.json: {signal_map.CONFIG_KEY} {why}.")
    return _plan_set_key(project, signal_map.CONFIG_FILE, signal_map.CONFIG_KEY, wanted)


def plan_set_distinct_roles(project: Project, value: object) -> ValuePlan:
    """The ops that switch `naming.json` `release_distinct_roles` on or off, or why not. `value` is
    a bool or the text on/yes/true or off/no/false (anything else is refused). Off takes the key
    out of the file, so a project that never used the setting keeps its file as it was. A release
    does not freeze `naming.json`, so this works at any time; the check of locks is made all the same."""
    from harness_design_studio.core.errors import TransactionError
    from harness_design_studio.core.vcs.locks import check_locks

    if isinstance(value, bool):
        on = value
    elif isinstance(value, str) and value.strip().casefold() in ("on", "yes", "true"):
        on = True
    elif isinstance(value, str) and value.strip().casefold() in ("off", "no", "false"):
        on = False
    else:
        return _fail("Different people in a release: say on or off.")
    old = project.config.get(roles.CONFIG_FILE)
    base = (
        old if old is not None else ConfigFile(name=roles.CONFIG_FILE, placeholder=False, values={})
    )
    values = {k: v for k, v in base.values.items() if k != roles.CONFIG_KEY}
    if on:
        values[roles.CONFIG_KEY] = True
    if values == (dict(old.values) if old is not None else {}):
        return ValuePlan([], None, on)  # set already: nothing to do
    ops: list[Op] = [
        SetConfig(
            ConfigFile(
                name=base.name, placeholder=base.placeholder, values=values, about=base.about
            )
        )
    ]
    try:
        check_locks(project, ops)
    except TransactionError as exc:
        return _fail(exc.problems[0] if exc.problems else str(exc))
    return ValuePlan(ops, None, on)


def plan_set_counterparts(project: Project, value: object) -> ValuePlan:
    """The ops that set the table of counterpart words (`naming.json` `signal_counterparts`), or
    why not. `value` is a list of pairs, or the text of one: `TX=RX, MOSI=MISO` (a word on each
    side of `=`, `:` or `/`, pairs separated by commas, semicolons or lines); `none` or `[]` is a
    table with no pairs (only equal names pair); empty text, `default` or None clears the key, so
    the table the tool ships with is used. A release that froze the file refuses it."""
    from harness_design_studio.core.errors import TransactionError
    from harness_design_studio.core.vcs.locks import check_locks

    parsed: object
    if value is None or (isinstance(value, str) and value.strip().casefold() in ("", "default")):
        parsed = None
    elif isinstance(value, str):
        if value.strip().casefold() == "none":
            parsed = []
        else:
            pairs: list[list[str]] = []
            for item in re.split(r"[,;\n]", value):
                if not item.strip():
                    continue
                words = [w.strip() for w in re.split(r"[=:/]", item)]
                if len(words) != 2 or not all(words):
                    return _fail(
                        f"'{item.strip()[:30]}' is not a pair of words. Write them like TX=RX, MOSI=MISO."
                    )
                pairs.append(words)
            parsed = pairs
    else:
        parsed = value
    if parsed is not None and (why := counterparts.check_pairs(parsed)) is not None:
        return _fail(f"Counterpart words {why}.")
    old = project.config.get(counterparts.CONFIG_FILE)
    if (old.values.get(counterparts.CONFIG_KEY) if old is not None else None) == parsed:
        return ValuePlan([], None, parsed)  # set already: nothing to do
    base = (
        old
        if old is not None
        else ConfigFile(name=counterparts.CONFIG_FILE, placeholder=False, values={})
    )
    values = {k: v for k, v in base.values.items() if k != counterparts.CONFIG_KEY}
    if parsed is not None:
        values[counterparts.CONFIG_KEY] = parsed
    ops: list[Op] = [
        SetConfig(
            ConfigFile(
                name=base.name, placeholder=base.placeholder, values=values, about=base.about
            )
        )
    ]
    try:
        check_locks(project, ops)
    except TransactionError as exc:
        return _fail(exc.problems[0] if exc.problems else str(exc))
    return ValuePlan(ops, None, parsed)


def titleblock_fields(project: Project) -> list[str]:
    """The fields the title block shows, in order: the configured list when it is valid and not
    empty, else the default. (An invalid list is reported by `validate_titleblock`.)"""
    raw = _cfg(project, "titleblock").get("fields")
    if validate_titleblock(project) or not isinstance(raw, list) or not raw:
        return list(TITLEBLOCK_DEFAULT)
    return [str(f) for f in raw]


# ---- the engineering values as a form -----------------------------------------------------------------
#
# Everything below is headless support for a form that lists the values and sets them. It reads and
# writes nothing by itself: `plan_set_value` returns the ops, which the caller runs through the
# history like any other change, and the values are checked by `validate`.


@dataclass(frozen=True)
class FieldInfo:
    label: str
    unit: str = ""
    kind: str = "number"  # "number" | "choice" | "pairs" | "table" | "flag"
    choices: tuple[str, ...] = ()
    whole: bool = False  # a whole number
    hint: str = ""  # how to type a list or a table


_TABLE_HINT = "Write one entry per line or separated by commas, like 20: 5.0"
FIELD_INFO: dict[tuple[str, str], FieldInfo] = {
    ("derating", "ampacity_a_by_awg"): FieldInfo("Ampacity by wire gauge", "A", "table", hint="Write one gauge and its amperes per entry, like 20: 5.0, 22: 3.5"),
    ("derating", "bundle_derating"): FieldInfo("Bundle derating factor"),
    ("derating", "temperature_derating"): FieldInfo("Temperature derating factor"),
    ("derating", "contact_current_factor"): FieldInfo("Contact current factor"),
    ("derating", "max_voltage_drop_v"): FieldInfo("Maximum voltage drop", "V"),
    ("derating", "spare_pin_fraction"): FieldInfo("Spare pin fraction"),
    ("generation", "conductor_resistivity_ohm_m"): FieldInfo("Conductor resistivity", "ohm m"),
    ("generation", "shield_end_a"): FieldInfo("Shield grounding, end A", kind="choice", choices=SHIELD_ENDS),
    ("generation", "shield_end_b"): FieldInfo("Shield grounding, end B", kind="choice", choices=SHIELD_ENDS),
    ("generation", "service_loop_m"): FieldInfo("Service loop at each end", "m"),
    ("generation", "power_signal_gap_pins"): FieldInfo("Pins between power and signal", "pins", whole=True),
    ("generation", "mass_margin_fraction"): FieldInfo("Mass margin"),
    ("generation", "test_continuity_max_ohm"): FieldInfo("Largest continuity resistance", "ohm"),
    ("generation", "test_isolation_min_mohm"): FieldInfo("Smallest insulation resistance", "Mohm"),
    ("generation", "test_isolation_voltage_v"): FieldInfo("Isolation test voltage", "V"),
    ("segregation", "category_pairs_to_separate"): FieldInfo("Categories kept apart", kind="pairs", hint="Write pairs joined by +, separated by commas, like power + analog, data + rf"),
    ("emc", "conflicting_class_pairs"): FieldInfo("EMC classes kept apart", kind="pairs", hint="Write pairs joined by +, separated by commas, like A + B, C + D"),
    ("derating", "max_ambient_temperature_c"): FieldInfo("Hottest ambient temperature", "degC"),
    ("derating", "connector_temperature_margin_c"): FieldInfo("Connector temperature margin", "degC"),
    ("derating", "wire_temperature_margin_c"): FieldInfo("Wire temperature margin", "degC"),
    ("derating", "connector_voltage_factor_withstand"): FieldInfo("Connector voltage share of withstand voltage"),
    ("derating", "connector_voltage_factor_rated"): FieldInfo("Connector voltage share of rated voltage"),
    ("derating", "wire_voltage_factor"): FieldInfo("Wire voltage share of rated voltage"),
    ("derating", "max_mating_cycles"): FieldInfo("Most mating cycles", "cycles", whole=True),
    ("derating", "bundle_factor_by_count"): FieldInfo("Bundle factor by wire count", kind="table", hint="Write one wire count and its factor per entry, like 1: 1.0, 10: 0.57"),
    ("generation", "power_return_gap_pins"): FieldInfo("Pins between power and return", "pins", whole=True),
    ("emc", "shield_bonding"): FieldInfo("Shield bonding", kind="choice", choices=("both_ends_backshell",)),
    ("emc", "same_class_one_bundle"): FieldInfo("One bundle per EMC class", kind="flag"),
    ("segregation", "level_pairs_to_separate"): FieldInfo("Signal levels kept apart", kind="pairs", hint="Write pairs joined by +, separated by commas, like 28V + 3V3"),
}  # fmt: skip


@dataclass(frozen=True)
class EngineeringValue:
    """One value of the hand-over list, ready to show in a form."""

    file: str
    key: str
    label: str
    unit: str
    kind: str  # "number" | "choice" | "pairs" | "table" | "flag"
    choices: tuple[str, ...]
    hint: str
    what: str  # plain-language description (the hand-over list's own words)
    used_by: str  # what stays unchecked or pending until it is set
    value: object  # as stored (None: not set)
    display: str  # the value as text for the form ("" when not set)
    placeholder: bool  # the file is still marked as a placeholder: nobody has reviewed it
    source: str  # "" (not set), a requirement ID with its profile, or "set in the project"
    missing: bool
    optional: bool  # a value of a standard profile, not on the hand-over list
    locked: str | None  # why a release forbids changing it (None: it can be changed)


def display_value(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, float):
        return f"{value:g}"
    if isinstance(value, dict):
        return ", ".join(f"{k}: {display_value(v)}" for k, v in value.items())
    if isinstance(value, list):
        return "; ".join(
            " + ".join(map(str, x)) if isinstance(x, list) else display_value(x) for x in value
        )
    return str(value)


def _source(file: str, key: str, value: object) -> str:
    if value is None:
        return ""
    for name, profile in standard_profiles.PROFILES.items():
        for s in profile:
            if (s.file, s.key) == (file, key) and s.value == value:
                return f"{s.source} (profile {name})"
    return "set in the project"


def engineering_values(
    project: Project, *, include_optional: bool = False
) -> list[EngineeringValue]:
    """The hand-over list (`NEEDS`, in that order) as form fields; with `include_optional` the
    values of the standard profiles follow."""
    from harness_design_studio.core.vcs.lockview import field_lock_reason, locked_objects

    locked = locked_objects(project)
    out: list[EngineeringValue] = []
    for optional, needs in ((False, NEEDS), (True, OPTIONAL_NEEDS)):
        if optional and not include_optional:
            continue
        for n in needs:
            info = FIELD_INFO[(n.file, n.key)]
            value = _cfg(project, n.file).get(n.key)
            cfg = project.config.get(n.file)
            out.append(
                EngineeringValue(
                    n.file, n.key, info.label, info.unit, info.kind, info.choices, info.hint,
                    n.what, n.used_by, value, display_value(value),
                    cfg.placeholder if cfg is not None else True,
                    _source(n.file, n.key, value), value is None, optional,
                    field_lock_reason(project, "config", n.file, n.key, locked),
                )
            )  # fmt: skip
    return out


@dataclass(frozen=True)
class ValuePlan:
    """The result of asking to set a value: the ops that do it, or the reason it cannot be done."""

    ops: list[Op]
    error: str | None = None
    value: object = None  # the value as it will be stored

    @property
    def ok(self) -> bool:
        return self.error is None


def _fail(message: str) -> ValuePlan:
    return ValuePlan([], message)


def _read_number(info: FieldInfo, raw: object) -> tuple[object, str | None]:
    if isinstance(raw, bool):
        return None, f"{info.label}: {raw} is not a number."
    if isinstance(raw, int | float):
        x = float(raw)
        shown = str(raw)
    else:
        shown = str(raw).strip()
        text = shown.replace(",", ".")
        if info.unit and text.lower().endswith(info.unit.lower()):
            text = text[: -len(info.unit)].strip()
        try:
            x = float(text)
        except ValueError:
            return None, f"{info.label}: '{shown[:30]}' is not a number."
    if not math.isfinite(x):
        return None, f"{info.label}: {shown[:30]} is not a number."
    if info.whole and x.is_integer():
        return int(x), None
    return (raw if isinstance(raw, int) else x), None


def _read_table(info: FieldInfo, raw: object) -> tuple[object, str | None]:
    if isinstance(raw, dict):
        return {str(k): v for k, v in raw.items()}, None
    out: dict[str, float] = {}
    for item in re.split(r"[,;\n]", str(raw)):
        item = item.strip()
        if not item:
            continue
        parts = re.split(r"\s*[:=]\s*", item)
        try:
            if len(parts) != 2:
                raise ValueError(item)
            out[str(int(parts[0]))] = float(parts[1])
        except ValueError:
            return None, f"{info.label}: '{item[:30]}' is not an entry. {info.hint}."
    if not out:
        return None, f"{info.label}: no entries found. {info.hint}."
    return out, None


def _read_pairs(info: FieldInfo, raw: object) -> tuple[object, str | None]:
    if isinstance(raw, list):
        return raw, None
    out: list[list[str]] = []
    for item in re.split(r"[,;\n]", str(raw)):
        if not item.strip():
            continue
        parts = [x.strip() for x in re.split(r"[+/]", item)]
        if len(parts) != 2 or not all(parts):
            return None, f"{info.label}: '{item.strip()[:30]}' is not a pair. {info.hint}."
        out.append(parts)
    return out, None


def _read_value(info: FieldInfo, raw: object) -> tuple[object, str | None]:
    """The stored form of what was typed or chosen; (None, None) clears the value."""
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        return None, None
    if info.kind == "number":
        return _read_number(info, raw)
    if info.kind == "choice":
        text = str(raw).strip()
        if text not in info.choices:
            return None, f"{info.label} must be one of {', '.join(info.choices)}."
        return text, None
    if info.kind == "flag":
        text = str(raw).strip().lower()
        if isinstance(raw, bool):
            return raw, None
        if text in ("true", "yes", "on", "1"):
            return True, None
        if text in ("false", "no", "off", "0"):
            return False, None
        return None, f"{info.label} must be yes or no."
    if info.kind == "table":
        return _read_table(info, raw)
    return _read_pairs(info, raw)


# The files of engineering values: a new one starts as a placeholder (not reviewed), as the
# Engineering values window makes it. The other files hold the project's own choices (naming,
# model, segmentation, titleblock, harness_plan) and start as reviewed, as Settings > Project makes
# them. A value set in a file that exists never changes its flag (5.2.0, design section 4.1).
ENGINEERING_FILES = frozenset({"derating", "emc", "generation", "segregation"})

# Tables whose values are numbers; the other tables map a name to a name.
_NUMBER_TABLES = frozenset({"derating.partial_load_factor"})
# Ranges that `validate` does not check but Generate does (engine.py): refused when set.
_WHOLE_RANGES = {"generation.default_gauge_awg": (0, 40)}

_GENERIC_HINTS = {
    "table": "Write one entry per line or separated by commas, like NAME: VALUE",
    "pairs": "Write pairs like A=B, separated by commas, or A B on each line",
    "names": "Write one name per line or separated by commas",
}


def plan_set_value(
    project: Project, file: str, key: str, value: object, *, placeholder: bool | None = None
) -> ValuePlan:
    """The one planner of a setting (5.2.0, design section 4.1): the ops that set `key` of
    `config/<file>.json` (nothing else changes), or why not. It takes every key of
    `settings.SETTINGS` and of `settings.PLAN_SETTINGS` (the harness plans). `value` may be what a
    form gives (text such as "0,5 V", "power + analog, data + rf", "20: 5, 22: 3.5", "yes", one
    name per line) or a ready value; empty text or None clears it, so the tool's default applies
    again. `placeholder` also sets the file's review flag.

    The engineering values keep their own reading and checks. The keys with planners of their own
    go to them (the review checklist, the far device names, the signal map, different people in a
    release, the counterpart words, the harness plans). A name pattern Generate would not use is
    refused with the reason. Every other value is read by its kind and checked by `validate` on a
    trial copy: an error the project did not have before refuses it. A read-only project and a
    value a release froze are refused. A new file takes the flag of its kind (`ENGINEERING_FILES`)."""
    if (file, key) in FIELD_INFO and need_for(file, key) is not None:
        return _plan_engineering_value(project, file, key, value, placeholder)
    own = _OWN_PLANNERS.get(f"{file}.{key}")
    if own is not None:
        return own(project, value)
    if settings.plan_setting(file, key) is not None:
        return _plan_harness_plan(project, key, value)
    s = settings.setting(file, key)
    if s is None:
        return _fail(f"config/{file}.json has no setting called {key} (see `settings`).")
    return _plan_registry_value(project, s, value, placeholder)


def setting_info(s: settings.Setting) -> FieldInfo:
    """The field of a setting of the registry: the engineering values have their own; every other
    setting gets the label, unit, kind, choices and range of the registry."""
    if (s.file, s.key) in FIELD_INFO:
        return FIELD_INFO[(s.file, s.key)]
    kind = "number" if s.kind == "whole" else s.kind
    return FieldInfo(
        s.label, s.unit, kind, s.choices, s.kind == "whole", _GENERIC_HINTS.get(kind, "")
    )


def _read_names(info: FieldInfo, raw: object) -> tuple[object, str | None]:
    if isinstance(raw, list | tuple):
        items = list(raw)
    else:
        text = str(raw)
        items = text.splitlines() if "\n" in text else text.split(",")
    names = [x.strip() if isinstance(x, str) else x for x in items]
    if not all(isinstance(x, str) for x in names):
        return None, f"{info.label}: every entry must be text. {info.hint}."
    return [x for x in names if x], None


def _read_text_table(info: FieldInfo, raw: object, numbers: bool) -> tuple[object, str | None]:
    if isinstance(raw, dict):
        return {str(k): v for k, v in raw.items()}, None
    out: dict[str, object] = {}
    for item in re.split(r"[,;\n]", str(raw)):
        item = item.strip()
        if not item:
            continue
        parts = [x.strip() for x in re.split(r"[:=]", item, maxsplit=1)]
        if len(parts) != 2 or not all(parts):
            return None, f"{info.label}: '{item[:30]}' is not an entry. {info.hint}."
        if numbers:
            try:
                out[parts[0]] = float(parts[1].replace(",", "."))
            except ValueError:
                return None, f"{info.label}: '{parts[1][:30]}' is not a number."
        else:
            out[parts[0]] = parts[1]
    if not out:
        return None, f"{info.label}: no entries found. {info.hint}."
    return out, None


def _read_word_pairs(info: FieldInfo, raw: object) -> tuple[object, str | None]:
    if isinstance(raw, list | tuple):  # a ready value; a script may give tuples: stored as lists
        return [list(p) if isinstance(p, tuple) else p for p in raw], None
    out: list[list[str]] = []
    for item in re.split(r"[,;\n]", str(raw)):
        if not item.strip():
            continue
        parts = [x.strip() for x in (item.split("=") if "=" in item else item.split())]
        if len(parts) != 2 or not all(parts):
            return None, f"{info.label}: '{item.strip()[:30]}' is not a pair. {info.hint}."
        out.append(parts)
    return out, None


def _read_setting(s: settings.Setting, info: FieldInfo, raw: object) -> tuple[object, str | None]:
    """The stored form of a value of a setting that is not an engineering value; (None, None)
    clears it. The kind is checked here; the range by `validate` (and `_WHOLE_RANGES`)."""
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        return None, None
    if s.kind == "text":
        if not isinstance(raw, str):
            return None, f"{info.label} must be text."
        return raw.strip(), None
    if s.kind == "names":
        return _read_names(info, raw)
    if s.kind == "table":
        return _read_text_table(info, raw, s.id in _NUMBER_TABLES)
    if s.kind == "pairs":
        value, error = _read_word_pairs(info, raw)
        if error is None and not (
            isinstance(value, list)
            and all(
                isinstance(p, list | tuple) and len(p) == 2 and all(isinstance(w, str) for w in p)
                for p in value
            )
        ):
            return None, f"{info.label}: every entry must be a pair of two words. {info.hint}."
        return value, error
    value, error = _read_value(info, raw)
    if error is None and s.id in _WHOLE_RANGES and isinstance(value, int):
        low, high = _WHOLE_RANGES[s.id]
        if not low <= value <= high:
            return None, f"{info.label} must be a whole number from {low} to {high}."
    if error is None and info.whole and not isinstance(value, int):
        return None, f"{info.label} must be a whole number."
    return value, error


def _plan_registry_value(
    project: Project, s: settings.Setting, value: object, placeholder: bool | None
) -> ValuePlan:
    from harness_design_studio.core.edit import clone_with
    from harness_design_studio.core.errors import TransactionError
    from harness_design_studio.core.generate.naming import DEFAULTS as PATTERNS
    from harness_design_studio.core.generate.naming import pattern_problem
    from harness_design_studio.core.vcs.locks import check_locks

    info = setting_info(s)
    parsed, error = _read_setting(s, info, value)
    if error is not None:
        return _fail(error)
    if (
        s.file == "naming"
        and s.key in PATTERNS
        and isinstance(parsed, str)
        and (why := pattern_problem(s.key, parsed)) is not None
    ):
        return _fail(f"{s.label}: {why}.")
    if project.read_only:
        return _fail("This project is read-only (saved by a newer tool version). Use Save as.")
    old = project.config.get(s.file)
    if (old.values.get(s.key) if old is not None else None) == parsed and (
        placeholder is None or (old is not None and old.placeholder == placeholder)
    ):
        return ValuePlan([], None, parsed)
    base = old or ConfigFile(name=s.file, placeholder=s.file in ENGINEERING_FILES, values={})
    values = {k: v for k, v in base.values.items() if k != s.key}
    if parsed is not None:
        values[s.key] = parsed
    flag = base.placeholder if placeholder is None else placeholder
    ops: list[Op] = [
        SetConfig(ConfigFile(name=s.file, placeholder=flag, values=values, about=base.about))
    ]
    if parsed is not None:
        known = {(i.object_id, i.message) for i in validate(project) if i.severity == "error"}
        new = [
            i
            for i in validate(clone_with(project, ops))
            if i.severity == "error" and (i.object_id, i.message) not in known
        ]
        if new:  # the words of the check, which name the file and the key
            return _fail(next((i for i in new if i.object_id == s.id), new[0]).message)
    try:
        check_locks(project, ops)
    except TransactionError as exc:
        return _fail(exc.problems[0] if exc.problems else str(exc))
    return ValuePlan(ops, None, parsed)


def _plan_harness_plan(project: Project, key: str, value: object) -> ValuePlan:
    """A setting of the harness plans through `plan_config.plan_settings_edit`, with its checks and
    its words; empty text or None gives the key its default (the rule wire, no code, no note), and
    the file goes when every value is the default. The value of the plan is the value in force."""
    import json

    from harness_design_studio.core import plan_config
    from harness_design_studio.core.edit import EditError, clone_with
    from harness_design_studio.core.errors import TransactionError
    from harness_design_studio.core.vcs.locks import check_locks

    s = settings.plan_setting(settings.PLAN_FILE, key)
    if s is None:
        return _fail(f"config/{settings.PLAN_FILE}.json has no setting called {key}.")
    empty = value is None or (isinstance(value, str) and not value.strip())
    kwargs: dict[str, object] = {}
    if key == "colour_rule":
        kwargs["colour_rule"] = plan_config.DEFAULT_RULE if empty else str(value).strip()
    elif key == "colour_codes":
        raw: object = [] if empty else value
        if isinstance(raw, str):
            try:
                raw = json.loads(raw)
            except ValueError:
                return _fail(f"{s.label}: write the codes as JSON, {s.range}.")
        if isinstance(raw, dict):
            raw = [raw]
        if not isinstance(raw, list) or not all(isinstance(c, dict) for c in raw):
            return _fail(f"{s.label}: write the codes as JSON, {s.range}.")
        kwargs["colour_codes"] = raw
    else:
        lines: object = [] if empty else value
        if isinstance(lines, str):
            lines = lines.splitlines()
        if not isinstance(lines, list | tuple) or not all(isinstance(n, str) for n in lines):
            return _fail(f"{s.label}: write one line of text per note.")
        kwargs["notes"] = list(lines)
    try:
        ops = plan_config.plan_settings_edit(project, **kwargs)  # type: ignore[arg-type]
    except EditError as exc:
        return _fail(f"{s.label}: {exc}")
    try:
        check_locks(project, ops)
    except TransactionError as exc:
        return _fail(exc.problems[0] if exc.problems else str(exc))
    now = plan_config.plan_values(clone_with(project, ops) if ops else project)
    return ValuePlan(ops, None, now[key])


def _own_checklist(project: Project, value: object) -> ValuePlan:
    if value is None or (isinstance(value, str) and not value.strip()):
        return plan_set_checklist(project, None)
    if isinstance(value, str):
        return plan_set_checklist(project, [x for x in value.splitlines() if x.strip()])
    if isinstance(value, list | tuple):
        return plan_set_checklist(project, [str(x) for x in value])
    return _fail("Review checklist: write one point per line.")


def _own_signal_map(project: Project, value: object) -> ValuePlan:
    if value is None or (isinstance(value, str) and not value.strip()):
        return plan_set_signal_map(project, None)
    signal_setting = settings.setting("naming", "signal_map")
    if signal_setting is None:  # the registry names it; kept for the type checker
        return _fail("config/naming.json has no setting called signal_map.")
    info = setting_info(signal_setting)
    table, error = _read_text_table(info, value, numbers=False)
    if error is not None or not isinstance(table, dict):
        return _fail(error or f"{info.label}: no entries found.")
    if not all(isinstance(v, str) for v in table.values()):
        return _fail(f"{info.label}: every signal name must be text.")
    return plan_set_signal_map(project, {str(k): str(v) for k, v in table.items()})


_Planner = Callable[[Project, object], "ValuePlan"]


def _own_flag(planner: _Planner) -> _Planner:
    """A planner of a flag that empty text or None switches off (the key goes, the default)."""

    def plan(project: Project, value: object) -> ValuePlan:
        if value is None or (isinstance(value, str) and not value.strip()):
            value = False
        return planner(project, value)

    return plan


_OWN_PLANNERS: dict[str, _Planner] = {
    "naming.review_checklist": _own_checklist,
    "naming.far_device_names": _own_flag(plan_set_far_device_names),
    "naming.signal_map": _own_signal_map,
    "naming.release_distinct_roles": _own_flag(plan_set_distinct_roles),
    "naming.signal_counterparts": plan_set_counterparts,
}


def _plan_engineering_value(
    project: Project, file: str, key: str, value: object, placeholder: bool | None
) -> ValuePlan:
    """`plan_set_value` for one of the engineering values (`NEEDS`, `OPTIONAL_NEEDS`): as the
    Engineering values window has set them since 1.12.0; a new file starts as a placeholder."""
    from harness_design_studio.core.edit import clone_with
    from harness_design_studio.core.errors import TransactionError
    from harness_design_studio.core.vcs.locks import check_locks

    info = FIELD_INFO[(file, key)]
    parsed, error = _read_value(info, value)
    if error is not None:
        return _fail(error)
    old = project.config.get(file)
    if (old.values.get(key) if old is not None else None) == parsed and (
        placeholder is None or (old is not None and old.placeholder == placeholder)
    ):
        return ValuePlan([], None, parsed)  # set already: nothing to do
    base = old if old is not None else ConfigFile(name=file, placeholder=True, values={})
    new = ConfigFile(
        name=file,
        placeholder=base.placeholder if placeholder is None else placeholder,
        values={**base.values, key: parsed},
        about=base.about,
    )
    ops: list[Op] = [SetConfig(new)]
    if parsed is not None:
        trial = clone_with(project, ops)
        for issue in validate(trial):
            if issue.object_id == f"{file}.{key}":
                why = issue.message.removeprefix(f"config/{file}.json: ").removeprefix(f"{key} ")
                return _fail(f"{info.label} {why}")
    try:
        check_locks(project, ops)
    except TransactionError as exc:
        return _fail(exc.problems[0] if exc.problems else str(exc))
    return ValuePlan(ops, None, parsed)


def plan_placeholder(project: Project, file: str, placeholder: bool) -> ValuePlan:
    """The ops that mark a config file as reviewed (False) or as a placeholder (True)."""

    old = project.config.get(file)
    if old is None:
        return _fail(f"config/{file}.json does not exist in this project.")
    return ValuePlan(
        [
            SetConfig(
                ConfigFile(
                    name=file, placeholder=placeholder, values=dict(old.values), about=old.about
                )
            )
        ]
    )


def plan_set_choice(project: Project, file: str, key: str, value: str) -> ValuePlan:
    """The ops that set a setting of kind `choice` of the registry (`core.settings`), such as
    `segmentation.mode`, to one of its choices (nothing else changes), or why not: a value that is
    not one of the choices, a read-only project, a release that froze the value. The editor's
    Settings page uses it (2.3.0, D-243); since 5.2.0 it is a thin call of `plan_set_value`."""
    s = settings.setting(file, key)
    if s is None or s.kind != "choice":
        return _fail(f"config/{file}.json has no choice called {key}.")
    if value not in s.choices:
        return _fail(f"{s.label} must be one of {', '.join(s.choices)}.")
    return plan_set_value(project, file, key, value)
