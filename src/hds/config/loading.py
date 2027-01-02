# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The config folder read (`load_config`, the kind folders) and checked (`check_config`,
`check_file`), and the readers of the team values that the rules, the plan and the Workbench use."""

from __future__ import annotations

import re
from dataclasses import replace
from pathlib import Path
from typing import Any

from hds.config.base import (
    CONFIG_FILES,
    IMPORT_FIELDS,
    KINDS_DIR,
    LABEL_DEFAULT,
    LABEL_OPEN_ROLES,
    LIBRARY_FIELDS,
    OPTIONAL_FILES,
    RESULT_WORD_KINDS,
    RULE_IDS,
    SOURCES_KEY,
    STRICT_FILES,
    Config,
    ConfigError,
    ConfigFile,
    ResultWords,
    _json,
    _names,
    _plan_notes,
    _positive,
    _result_words,
    _rule_ids,
    _text,
    _unknown_rule_id,
    _unknown_rule_ids,
)
from hds.config.labels import _label_format, _role_map, _signal_colours
from hds.config.library_config import check_library
from hds.config.value_checks import (
    CHECKS,
    LIBRARY_CHECKS,
    PART_MASS_KEYS,
    PLAN_NO_KEY,
    SHA256_PATTERN,
    _mass,
    _plan_no,
    _unknown_kind,
    family_problem,
    file_keys,
    project_kinds,
    project_types,
)
from hds.newer_files import newer, newer_if_unknown
from hds.pin_words import (
    DirectionWord,
    column_aliases,
    columns_problem,
    direction_words,
    word_problem,
)
from hds.signal_names import NAMING_KEYS
from hds.vocabulary import TYPES_LABEL


def load_config(directory: Path | None, kind: str | None = None) -> Config:
    """The config files of `directory`; an empty `Config` when there is no folder. With `kind`
    (a kind of the project: `project_kinds`), a reviewed file of `directory/kinds/<kind>/`
    changes the keys that it holds, and the other keys come from the base file of the same name
    (`_over_base`). The folder `kinds` is checked (`kind_folders`) whenever it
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
            files[name] = _over_base(files[name], _load_file(directory, name, kind))
    return Config(directory, files, kind, types)


def _over_base(base: ConfigFile, own: ConfigFile) -> ConfigFile:
    """The file of a kind `own` over the base file `base`, key by key: a reviewed kind file
    changes the keys that it holds (`null` included: no value for the kind), and the other keys
    come from the base file when a person reviewed it. `_sources` is merged in the same way, so
    each value keeps its source. A kind file that is a placeholder is not used: the base file
    is, and names it (`unused`). Each top-level key is taken whole: a kind file that holds
    `parts` or `ampacity_a_by_awg` gives the whole table of that key.

    Before 6.48.0 a kind file replaced the base file whole, so a value that it left out had no
    value for the kind: the base `release_blockers` of flatsat did not hold for its Bench
    harnesses, without a word."""
    if own.placeholder:
        return replace(base, unused=own)
    inherited = dict(base.data) if base.usable else {}
    data = {k: v for k, v in inherited.items() if k != "placeholder"}
    data.update(own.values())
    sources = {**_dict(inherited.get(SOURCES_KEY)), **_dict(own.data.get(SOURCES_KEY))}
    if sources:
        data[SOURCES_KEY] = sources
    data["placeholder"] = False
    under = base if base.present else None
    keys = frozenset(own.data) - {"placeholder"}
    return ConfigFile(own.name, data, True, False, own.path, own.kind, under=under, own_keys=keys)


def _dict(value: object) -> dict[str, Any]:
    return dict(value) if isinstance(value, dict) else {}


def _load_file(directory: Path, name: str, kind: str | None) -> ConfigFile:
    """The config file `name` of the base folder (`kind` None) or of the folder of `kind`."""
    folder = directory / KINDS_DIR / kind if kind else directory
    path = folder / f"{name}.json"
    if not path.is_file():
        return ConfigFile(name)
    try:
        data = _json(path)
        check_file(name, data, reading=True)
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
                f"{', '.join(kinds)} (a new kind goes into {TYPES_LABEL}: Design > Types of "
                f"the project…). {_aside(entry)}"
            )
        for f in sorted(entry.iterdir(), key=lambda p: p.name):
            if f.name.startswith("."):
                continue
            if f.name not in wanted or not f.is_file():
                raise ConfigError(
                    f"{KINDS_DIR}/{entry.name}/{f.name}: not a config file of a kind; the files "
                    f"are {', '.join(f'{n}.json' for n in CONFIG_FILES)}. {_aside(f)}"
                )
        out[entry.name] = entry
    return out


def _aside(entry: Path) -> str:
    """How to set the entry `entry` of the folder `kinds` aside, so that the config loads again
    (V645-R-06: the message named no way out): a name that starts with a dot is left out."""
    return (
        f"No harness of the project can read its config until then; to set it aside, rename "
        f"{entry} to .{entry.name} (a name that starts with a dot is left out)."
    )


def check_config(directory: Path) -> list[Path]:
    """Read and check each config file of `directory`: the base files and the files of each
    kind folder. Returns the files of the kind folders, in order. Raises `ConfigError` at the
    first problem."""
    directory = Path(directory)
    load_config(directory)
    out: list[Path] = []
    for kind in kind_folders(directory):
        cfg = load_config(directory, kind)
        out += [r.path for f in cfg.files.values() for r in f.read if r.kind == kind and r.path]
    return out


def config_warnings(directory: Path) -> list[str]:
    """The warnings of the config folder `directory` that stop nothing (`check_config` raises
    at a problem that does): each `plan.json` `release_blockers` entry that is no rule ID, of
    the base files and of each kind folder, once."""
    directory = Path(directory)
    found = release_blocker_problems(load_config(directory))
    for kind in kind_folders(directory):
        found += release_blocker_problems(load_config(directory, kind))
    return list(dict.fromkeys(found))


def config_record(config: Config) -> dict[str, Any] | None:
    """Which config files a harness used: the kind and, for each file of `CONFIG_FILES`, the file
    in the config folder (`derating.json`, `kinds/FM/derating.json`), or None when there is no
    such file (an optional file that is not there is left out). None when there is no config
    folder. With a kind: `over` names the base file under each reviewed file of the kind (the
    keys that the kind file does not hold come from it), `unused` each file of the kind that is
    a placeholder and not used (6.48.0); each only when it has an entry."""
    if config.directory is None:
        return None
    files: dict[str, str | None] = {}
    over: dict[str, str] = {}
    unused: dict[str, str] = {}
    for name in CONFIG_FILES:
        f = config.file(name)
        if f.unused is not None:
            unused[f"{name}.json"] = f.unused.source
        if name in OPTIONAL_FILES and not f.present:
            continue  # a missing optional file changes no report (R97)
        files[f"{name}.json"] = f.source if f.present else None
        if f.under is not None and f.under.usable:
            over[f"{name}.json"] = f.under.source
    record: dict[str, Any] = {"kind": config.kind, "files": files}
    if over:
        record["over"] = over
    if unused:
        record["unused"] = unused
    return record


def config_lines(record: dict[str, Any] | None) -> list[str]:
    """The record of `config_record` for a person, one line each; none without a record."""
    if not record:
        return []
    kind = record.get("kind")
    if kind:
        head = (
            f"Config files (harness kind {kind}: a file of {KINDS_DIR}/{kind}/ changes the keys "
            "that it holds; the other keys come from the base file of the same name):"
        )
    else:
        head = "Config files (no harness kind: the base files):"
    lines = [head]
    over, unused = record.get("over") or {}, record.get("unused") or {}
    for name, used in (record.get("files") or {}).items():
        if used is None:
            line = f"  {name}: none"
        elif used == name:
            line = f"  {name}: {used} (base)"
        elif name in over:
            line = f"  {name}: {used} (kind {kind}) over {over[name]} (base)"
        else:
            line = f"  {name}: {used} (kind {kind})"
        if name in unused:
            line += f"; {unused[name]} is a placeholder and not used"
        lines.append(line)
    return lines


def check_file(name: str, data: object, *, reading: bool = False) -> None:
    """Raise `ConfigError` when `data` cannot be the config file `name`: not one object, an
    unknown key, a `placeholder` that is not true or false, a value of a strict part that is not
    correct (see the module). `library` is `library.json` (`check_library`). An entry of
    `plan.json` `release_blockers` that is no rule ID is refused when a person sets it, but not
    when the file is `reading` (opened by `drc`, `plan`, `export` or the Workbench): one typing
    error does not stop the whole project; the rule report and the release check warn about it
    (`release_blocker_problems`, review list entry 1 of 6.38.0)."""
    fname = f"{name}.json"
    if not isinstance(data, dict):
        raise ConfigError(f"{fname}: the file holds one JSON object.")
    if name == "library":
        check_library(fname, data)
        return
    keys = file_keys(name)
    unknown = sorted(str(k) for k in data if k not in keys)
    if unknown:
        raise ConfigError(
            newer(f"{fname}: {unknown[0]}: unknown key; the keys are {', '.join(keys)}.")
        )
    if not isinstance(data.get("placeholder", False), bool):
        raise ConfigError(f"{fname}: placeholder is true or false.")
    if name in STRICT_FILES:
        for key, value in data.items():
            c = CHECKS.get((name, key))
            if c is not None and value is not None and not c.check(value):
                raise ConfigError(f"{fname}: {key}: give {c.what}.{c.wrong(value)}")
    if name == "plan" and not reading:
        problem = _unknown_rule_id("release_blockers", data.get("release_blockers"))
        if problem:
            raise ConfigError(f"{fname}: {problem}")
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
        raise ConfigError(newer_if_unknown(f"{fname}: {problem}."))
    lib = data.get("_library")
    if lib is not None:
        if not isinstance(lib, dict):
            raise ConfigError(f"{fname}: _library: give a mapping of {', '.join(LIBRARY_FIELDS)}.")
        for key, value in lib.items():
            c = LIBRARY_CHECKS.get(str(key))
            if c is None:
                raise ConfigError(
                    newer(
                        f"{fname}: _library.{key}: unknown key; the keys are "
                        f"{', '.join(LIBRARY_FIELDS)}."
                    )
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
    if not (_rule_ids(v) and isinstance(v, list)):
        return ()
    return tuple(str(x) for x in v if x in RULE_IDS)  # a misspelt one blocks nothing


def release_blocker_problems(config: Config) -> list[str]:
    """Each entry of `plan.json` `release_blockers` that is no rule ID (a typing error such as
    `part-generc`), as a warning that names the file, the entry and the closest rule ID: such an
    entry blocks nothing until it is corrected. Empty when the file lists none, or when a
    person has not reviewed it (the tool then uses none of its values)."""
    f = config.file("plan")
    if not f.usable:
        return []
    found = _unknown_rule_ids("release_blockers", f.values().get("release_blockers"))
    return [f"{f.label}: {p} This entry blocks nothing until it is corrected." for p in found]


def result_words(config: Config) -> ResultWords | None:
    """`plan.json` `result_words` (the team's words for a passed and a failed test, roadmap
    R143) when a person has reviewed the file, else None: the test results then list the
    written texts and judge none (HF3-06). No word is built in."""
    f = config.file("plan")
    v = f.values().get("result_words") if f.usable else None
    if not (_result_words(v) and isinstance(v, dict)):
        return None
    passed, failed = (tuple(str(w) for w in v[k]) for k in RESULT_WORD_KINDS)
    return ResultWords(passed, failed)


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
