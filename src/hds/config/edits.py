# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Config files written: `init_config`, the rule profiles (`write_profile`), the planned edit of
one key (`plan_edits`, `config --set` and the Config window) and the JSON schema of the files."""

from __future__ import annotations

import copy
import difflib
import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from hds.config.base import (
    CONFIG_FILES,
    IMPORT_FIELDS,
    KINDS_DIR,
    OPTIONAL_FILES,
    PROFILE_SETTINGS,
    PROFILES,
    RATING_KEYS,
    SCHEMA_DIALECT,
    SOURCES_KEY,
    ConfigError,
    ProfileSetting,
    _json,
    _name,
    _text,
)
from hds.config.loading import check_file, kind_folders
from hds.config.value_checks import (
    CHECKS,
    LIBRARY_CHECKS,
    REFERENCE_CHECK,
    SHA256_PATTERN,
    TEXT,
    ValueCheck,
    file_keys,
    project_kinds,
    settable,
)
from hds.files import atomic_write
from hds.vocabulary import TYPES_FILE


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
    touched. Returns the files written.

    A kind folder (`kinds/<KIND>/`) gets nothing: a file there replaces the base file of the
    same name for the harnesses of the kind, so a placeholder would hide the reviewed base
    values (`config config/kinds/Bench --set ...` wrote six of them before 6.47.0, and the
    rules of flatsat W201 went from 8 to 30 not checked). `empty_kind_files` finds them."""
    directory = Path(directory)
    if is_kind_folder(directory):
        return []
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
            check_file(fname, data, reading=True)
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


def reviewed_files(directory: Path, name: str) -> set[str]:
    """The files of profile `name` that a person has reviewed (`"placeholder": false`), read
    before `write_profile`, so that `unreviewed_again` can name the ones it made placeholders."""
    files = {s.file for s in _settings(name)}
    return {
        f for f in files if _read_json(Path(directory) / f"{f}.json").get("placeholder") is False
    }


def unreviewed_again(before: set[str], written: Sequence[Path]) -> list[str]:
    """The file names (`parts.json`) that were reviewed in `before` and that `write_profile` has
    written, so that they are placeholders again (HF6-13): the rules do not use them until a
    person reviews them once more."""
    return sorted(p.name for p in dict.fromkeys(written) if p.stem in before)


def profile_lines(
    directory: Path, name: str, before: set[str], written: Sequence[Path]
) -> list[str]:
    """The lines of `config --apply-profile` after it wrote: the values a person set that were
    kept, and each reviewed file that is a placeholder again (HF6-13, D9)."""
    lines = [
        f"kept {s.file}.{s.key} = {value!r} (the profile has {s.value!r}, {s.source})"
        for s, value in profile_kept(directory, name)
    ]
    lines += [
        f"{f} was reviewed and is now a placeholder again: the rules do not use it until a "
        f"person reviews it (config {directory} --apply-profile {name} --reviewed)"
        for f in unreviewed_again(before, written)
    ]
    return lines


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
        """A line for each changed file that stays a placeholder: the rules do not use it. Not
        for a kind file that `write` removes. In a kind folder the line also says that the file
        replaces the base file whole, so a key that it does not hold has no value for the kind."""
        found = kind_of_folder(self.directory)
        out = []
        for name in dict.fromkeys(e.file for e in self.edits if e.changed):
            if self.data[name].get("placeholder") is not True or self._emptied_kind_file(name):
                continue
            line = (
                f"{name}.json is a placeholder: the tools do not use it until a person "
                f"reviews it and sets {name}.placeholder false."
            )
            if found is not None:
                line = f"{KINDS_DIR}/{found[1]}/{line} " + _KIND_FILE_WHOLE.format(
                    file=f"{name}.json", kind=found[1]
                )
            out.append(line)
        return out

    def write(self) -> list[Path]:
        """Write each changed file (through a temporary file); returns the files written.

        In a kind folder (`kinds/<KIND>/`), an unset that leaves a file with no value removes
        the file, and then the folders that it left empty (REC-01): a kind file replaces the
        base file of the same name for the harnesses of the kind, so an empty one would hide
        the base values, and a folder that only Unset left behind stays out of the way."""
        written: list[Path] = []
        for name in dict.fromkeys(e.file for e in self.edits if e.changed):
            path = self.directory / f"{name}.json"
            if self._emptied_kind_file(name):
                path.unlink(missing_ok=True)
                continue
            self.directory.mkdir(parents=True, exist_ok=True)
            write_json(path, self.data[name])
            written.append(path)
        self._remove_empty_kind_folder()
        return written

    def removed(self) -> list[Path]:
        """The kind files that `write` removes (see there), for the question before it."""
        return [
            self.directory / f"{name}.json"
            for name in dict.fromkeys(e.file for e in self.edits if e.changed)
            if self._emptied_kind_file(name)
        ]

    def _emptied_kind_file(self, name: str) -> bool:
        if not is_kind_folder(self.directory) or _carries_values(self.data[name]):
            return False
        return all(e.new is None for e in self.edits if e.file == name and e.changed)

    def _remove_empty_kind_folder(self) -> None:
        if not is_kind_folder(self.directory):
            return
        for folder in (self.directory, self.directory.parent):
            try:
                folder.rmdir()  # only an empty folder goes
            except OSError:
                return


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
    # the keys of parts.json have a source too (REC-05): families and
    # generic_without_part_number; a part record has its own (`parts._sources.<part ID>`,
    # written by the part editor and `config --set`)
    if name == "library" or key == "placeholder" or "." in key or not key:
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


def is_kind_folder(directory: Path) -> bool:
    """True when `directory` is a folder `<config>/kinds/<KIND>`."""
    return Path(directory).parent.name == KINDS_DIR


#: After the placeholder line of a kind file, and in the warning on a kind file without a value
_KIND_FILE_WHOLE = (
    "It replaces {file} whole for harness kind {kind}: a key that it does not hold has no value "
    "for the harnesses of that kind."
)


def empty_kind_files(directory: Path) -> list[Path]:
    """The files of the kind folders of the config folder `directory` (of the kind folder
    `directory` alone when it is one) that hold no value: a placeholder with no key set, as
    `config --set` into a kind folder wrote them before 6.47.0 next to the one file that it
    changed. Each replaces the base file of its name for the harnesses of its kind, so none of
    the base values counts for them. A file that a person marked as reviewed
    (`"placeholder": false`) is left out: an empty reviewed file can be meant. Nothing is removed
    here; `config KIND_FOLDER --unset FILE.placeholder` removes one (`ConfigPlan.write`)."""
    directory = Path(directory)
    if is_kind_folder(directory):
        folders = [directory]
    elif (directory / KINDS_DIR).is_dir():
        top = directory / KINDS_DIR
        folders = sorted(p for p in top.iterdir() if p.is_dir() and not p.name.startswith("."))
    else:
        folders = []
    out: list[Path] = []
    for folder in folders:
        for name in CONFIG_FILES:
            path = folder / f"{name}.json"
            try:
                data = _json(path) if path.is_file() else None
            except (ConfigError, OSError):
                continue  # the loader names a file that cannot be read
            if isinstance(data, dict) and data.get("placeholder") is True:
                if not _carries_values(data):
                    out.append(path)
    return out


def empty_kind_lines(directory: Path, command: str) -> list[str]:
    """One warning for each kind folder with files of `empty_kind_files`, with the one command
    that removes them; `command` is the start of that command (`harness-design-studio config`)."""
    folders: dict[Path, list[Path]] = {}
    for path in empty_kind_files(directory):
        folders.setdefault(path.parent, []).append(path)
    out = []
    for folder, paths in folders.items():
        kind, names = folder.name, [p.name for p in paths]
        listed = names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]
        one = len(names) == 1
        unsets = " ".join(f"--unset {p.stem}.placeholder" for p in paths)
        out.append(
            f"{KINDS_DIR}/{kind}: {listed} {'holds' if one else 'hold'} no value, and "
            f"{'it replaces the base file' if one else 'each replaces the base file of its name'}"
            f" whole for harness kind {kind}, so none of the base values counts for those "
            "harnesses. If nobody put "
            f"{'it' if one else 'them'} there on purpose (config --set into a kind folder wrote "
            f"such files before 6.47.0), remove {'it' if one else 'them'} so that the base "
            f"{'file counts' if one else 'files count'} again: "
            f"{command} {_quoted(str(folder))} {unsets}"
        )
    return out


def _quoted(text: str) -> str:
    return f'"{text}"' if any(ch.isspace() for ch in text) else text


def kind_of_folder(directory: Path) -> tuple[Path, str] | None:
    """(the config folder, the kind) of a kind folder `<config>/kinds/<KIND>`, else None."""
    directory = Path(directory)
    return (directory.parent.parent, directory.name) if is_kind_folder(directory) else None


def matching_kind(config_dir: Path, name: str) -> str | None:
    """The kind of the project whose name is `name`, or differs from it only in case (a case
    slip: `flatsat` for Flatsat); None for no kind of the project."""
    try:
        kinds = project_kinds(Path(config_dir))
    except ConfigError:
        return None
    if name in kinds:
        return name
    same = [k for k in kinds if k.casefold() == name.casefold()]
    return same[0] if len(same) == 1 else None


def _holds_config(folder: Path) -> bool:
    """True when `folder` is a config folder: named `config` (as the Workbench proposes it), or
    holding `types.json` or a config file."""
    names = [TYPES_FILE, *(f"{n}.json" for n in CONFIG_FILES)]
    return folder.name == "config" or any((folder / name).is_file() for name in names)


def _below_kind_folder(directory: Path) -> tuple[Path, str] | None:
    """(the config folder, the kind folder) when `directory` is a folder inside a kind folder
    `<config>/kinds/<KIND>/` of a folder that holds config files, else None."""
    for ancestor in Path(directory).parents:
        if ancestor.parent.name == KINDS_DIR and _holds_config(ancestor.parent.parent):
            return ancestor.parent.parent, ancestor.name
    return None


def kinds_folder_problem(directory: Path) -> str:
    """Why nothing may be written into `directory` because it is the folder `kinds` of a config
    folder itself, or a folder inside one of its kind folders ("" otherwise). The loader takes
    only kind folders in `kinds` and only config files in a kind folder, so a config file
    written there stops the config of every harness of the project from loading (V645-R-01, the
    rest of REC-01)."""
    directory = Path(directory)
    if directory.name == KINDS_DIR:
        config_dir = directory.parent
        try:
            kinds = ", ".join(project_kinds(config_dir))
        except ConfigError:
            kinds = "the harness kinds of the project"
        return (
            f"{KINDS_DIR}: this folder holds only the folders of the harness kinds ({kinds}), "
            f"and a config file in it stops the config of every harness from loading. Give the "
            f"config folder {config_dir} for all harnesses, or {config_dir / KINDS_DIR}/<KIND> "
            "for one kind."
        )
    below = _below_kind_folder(directory)
    if below is None:
        return ""
    config_dir, kind = below
    return (
        f"{directory}: a folder inside the kind folder {KINDS_DIR}/{kind}, which holds only "
        f"config files; a folder in it stops the config of every harness from loading. Give "
        f"{config_dir / KINDS_DIR / kind} for the harnesses of kind {kind}, or the config folder "
        f"{config_dir} for all harnesses."
    )


def unread_kinds_problem(directory: Path) -> str:
    """Why a value written into the config folder `directory` (or into one of its kind folders)
    would not be read: its folder `kinds` holds a folder or file that stops the config of every
    harness from loading (a wrong kind folder made by hand or by 6.43). "" when it can be read.
    The value was written and never read, without a word (V645-R-06)."""
    found = kind_of_folder(directory)
    config_dir = found[0] if found else Path(directory)
    if not (config_dir / KINDS_DIR).exists():
        return ""
    try:
        kind_folders(config_dir)
    except ConfigError as exc:
        return (
            f"Nothing was written: the config of {config_dir} cannot be read, so none of its "
            f"values is used. {exc}"
        )
    return ""


def kind_folder_problem(directory: Path) -> str:
    """Why nothing may be written into the kind folder `directory` ("" when it may, or when it
    is no kind folder): `kinds/<X>` of a config folder holds only the folders of the kinds of
    the project, and any other folder there stops the config of the whole project from loading
    (REC-01). A new kind is made in Types of the project… first. The folder `kinds` itself and a
    folder inside a kind folder are refused too (`kinds_folder_problem`, V645-R-01)."""
    inside = kinds_folder_problem(directory)
    if inside:
        return inside
    found = kind_of_folder(directory)
    if found is None:
        return ""
    config_dir, name = found
    try:
        kinds = project_kinds(config_dir)
    except ConfigError as exc:
        return f"{KINDS_DIR}/{name}: the kinds of the project cannot be read ({exc})."
    if name in kinds:
        return ""
    same = matching_kind(config_dir, name)
    hint = f" Did you mean {KINDS_DIR}/{same}?" if same else ""
    return (
        f"{KINDS_DIR}/{name}: {name} is no harness kind of the project, and a folder of another "
        f"name in {KINDS_DIR} stops the config of every harness from loading.{hint} The kinds "
        f"are {', '.join(kinds)}; a new kind is made in Design > Types of the project… (or "
        f"types add harness_kinds {name}) first."
    )


def json_problem(text: str, check: ValueCheck) -> str:
    """` (JSON: what, line L, column C)` when `text` was meant as JSON and cannot be read as
    JSON, so that a slip in a long value shows where it is (REC-08); "" otherwise."""
    stripped = text.strip()
    if not stripped:
        return ""
    meant = stripped[0] in '[{"' or check.schema.get("type") in ("object", "array")
    if not meant:
        return ""
    try:
        json.loads(text)
    except json.JSONDecodeError as exc:
        return f" (JSON: {exc.msg}, line {exc.lineno}, column {exc.colno})"
    except (ValueError, RecursionError):
        return ""
    return ""


def _own_ratings(directory: Path, families: object) -> list[str]:
    """The rating names that a value of `families` may use besides `RATING_KEYS`: the
    `contact_rating_key` of `derating.json` of the config folder (of the base folder for a kind
    folder too), and each name that the families of the file use already."""
    out: list[str] = []
    found = kind_of_folder(directory)
    for folder in (directory, found[0] if found else None):
        if folder is None:
            continue
        try:
            key = _read_json(Path(folder) / "derating.json").get("contact_rating_key")
        except (ConfigError, OSError):
            key = None
        if isinstance(key, str) and key.strip():
            out.append(key)
    if isinstance(families, dict):
        for rec in families.values():
            ratings = rec.get("ratings") if isinstance(rec, dict) else None
            if isinstance(ratings, dict):
                out += [str(k) for k in ratings]
    return out


def _check_rating_names(families: object, known: Sequence[str]) -> None:
    """Refuse a rating of a family that no tool reads (REC-08: `contact_current` for
    `contact_current_a` was stored and the rule stayed "not checked" without a word), with the
    nearest known name."""
    if not isinstance(families, dict):
        return
    for fname, rec in families.items():
        ratings = rec.get("ratings") if isinstance(rec, dict) else None
        for rating in ratings if isinstance(ratings, dict) else ():
            if rating in known:
                continue
            near = difflib.get_close_matches(str(rating), list(dict.fromkeys(known)), n=1)
            hint = f" Did you mean {near[0]}?" if near else ""
            raise ConfigError(
                f"parts.families: {fname}.ratings.{rating}: unknown rating; the ratings are "
                f"{', '.join(dict.fromkeys(known))} (a rating of your own: name it in "
                f"derating.contact_rating_key first).{hint}"
            )


def plan_edits(directory: Path, changes: Sequence[tuple[str, str | None]]) -> ConfigPlan:
    """Plan the edits `(FILE.KEY, value text)` of the config folder `directory`; a value of None
    removes the key. All or nothing: each target, each value and each file as it will be gets
    the checks of the loader, and the first problem raises `ConfigError`. A file that does not
    exist starts as `{"placeholder": true}`: a value typed here does not make a file reviewed."""
    directory = Path(directory)
    problem = kind_folder_problem(directory) or unread_kinds_problem(directory)
    if problem:
        raise ConfigError(problem)
    data: dict[str, dict[str, Any]] = {}
    edits: list[ConfigEdit] = []
    for target, text in changes:
        name, key, check = split_target(target)
        if name not in CONFIG_FILES and is_kind_folder(directory):
            raise ConfigError(
                f"{name}.json: not a config file of a kind; set {target} in the config folder "
                f"{directory.parent.parent} for all harnesses."
            )
        if name not in data:
            path = directory / f"{name}.json"
            empty: dict[str, Any] = {} if name == "library" else {"placeholder": True}
            current = _json(path) if path.is_file() else empty
            try:
                check_file(name, current, reading=True)
            except ConfigError as exc:
                raise ConfigError(f"{exc} Correct the file first.") from None
            data[name] = copy.deepcopy(current)
        new = None if text is None else parse_value(text, check)
        if text is not None and (new is None or not check.check(new)):
            shown = "null" if new is None else show(new)
            raise ConfigError(
                f"{name}.{key}: give {check.what}, not {shown}.{check.wrong(new)}"
                f"{json_problem(text, check)}"
            )
        if name == "parts" and key == "families" and new is not None:
            known = (*RATING_KEYS, *_own_ratings(directory, data[name].get("families")))
            _check_rating_names(new, known)
        old = _put(data[name], key, new)
        # a misspelt release blocker is refused where it is typed, and only there: another
        # key of plan.json can still be set (the file warns about it, review entry 1 of 6.38.0)
        check_file(name, data[name], reading=key != "release_blockers")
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
