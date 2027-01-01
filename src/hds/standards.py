# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Team standards: the config folder of a project, saved under a name, so that a team or a company
starts each project from its own settings and keeps them alike.

A standard is a folder `<standards folder>/<NAME>/` that holds the team-wide files of a config
folder, as they are, and `standard.json` (`STANDARD_FILE`), which names it:

    {"format": 1, "name": "ACME flight", "version": "2", "description": "...",
     "saved_on": "2026-12-15", "saved_with": "6.19.0"}

The files of a standard (`team_files`): the config files (`derating.json` ... `colours.json`),
`types.json` (the block types, models, interface types, harness kinds and pin terminations of the
team), `proposal.json` (the ranked goals of Propose harnesses), the pictures of its block types
(`icons/*.svg`), `library.json`, the files of the kind folders `kinds/<KIND>/`, and the connector
library when `library.json` names a folder inside the config folder. `requirements.csv` is left out:
the requirements belong to one project. A `library.json` whose folder is outside the config folder
keeps its path as it is (a library on a shared drive is the same for everyone).

- `save_plan(config_dir, standards_dir, name, ...)`: what saving the config folder as the standard
  `name` writes. A standard of that name is replaced only when asked (`replace`).
- `apply_plan(standards_dir, name, config_dir, replace=False)`: what applying the standard to a
  config folder writes: each file of the standard that the folder lacks; a file that the folder
  has and that differs stays as it is (the project changed it on purpose) unless `replace`, and
  the plan lists it either way. The config folder then gets `standard.json` too, with the hash of
  each file it took, so that a later apply can tell which files the project changed since.
- `standards(standards_dir)`: the standards of a folder, by name.

The standards folder is where the team keeps its standards: a folder on a shared drive or in a
Git working copy, given with `--standards DIR`, the environment variable `HDS_STANDARDS` or, in
the Workbench, chosen once in the window **Team standards…**. Without one it is the folder
`standards` of the user's settings folder (`~/.config/harness-design-studio` on Linux,
`%APPDATA%\\harness-design-studio` on Windows). Nothing is fetched: the tool works offline (rule
6). Each file is written atomically; a replaced file keeps its `.bak` copy. The config is checked
before it is saved and after it is applied, so a broken config is never passed on."""

from __future__ import annotations

import datetime
import hashlib
import json
import os
import shutil
import tempfile
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from hds import __version__
from hds.block_icons import ICONS_DIR, team_pictures
from hds.config import (
    CONFIG_FILES,
    KINDS_DIR,
    LIBRARY_FILE,
    ConfigError,
    check_config,
    library_folder,
)
from hds.file_names import device_name_message, windows_device
from hds.files import atomic_write_bytes
from hds.newer_files import is_newer, newer, version_numbers
from hds.types_edit import dropped_names
from hds.vocabulary import TYPES_FILE, TypesError, check_name, load_types

STANDARD_FILE = "standard.json"
FORMAT = 1
ENV = "HDS_STANDARDS"
FOLDER_NAME = "standards"
APP_FOLDER = "harness-design-studio"
MANIFEST_KEYS = ("format", "name", "version", "description", "saved_on", "saved_with")
RECORD_KEYS = ("format", "name", "version", "applied_on", "files")
_SKIP_SUFFIXES = (".bak", ".autosave", ".lock", ".tmp")


class StandardsError(ValueError):
    """A standard cannot be saved, read or applied. The message says why."""


@dataclass(frozen=True)
class Standard:
    """A standard: its folder and what `standard.json` says."""

    folder: Path
    name: str
    version: str = ""
    description: str = ""
    saved_on: str = ""
    saved_with: str = ""


@dataclass
class Plan:
    """What a save or an apply writes: the files (path -> bytes), the lines that tell a person
    what happens, and a folder to clear first (a replaced standard)."""

    writes: dict[Path, bytes] = field(default_factory=dict)
    lines: list[str] = field(default_factory=list)
    clear: Path | None = None
    kept: list[str] = field(default_factory=list)  # the files that differ and stay

    @property
    def empty(self) -> bool:
        return not self.writes


# ---- where ----------------------------------------------------------------------------------
def default_folder() -> Path:
    """The standards folder: `HDS_STANDARDS` when it is set, else the folder `standards` of the
    user's settings folder."""
    env = os.environ.get(ENV, "").strip()
    if env:
        return Path(env).expanduser()
    if os.name == "nt":
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return base / APP_FOLDER / FOLDER_NAME


def _name(name: str) -> str:
    try:
        return check_name("the name of the standard", name, kind=True)
    except TypesError as exc:
        raise StandardsError(str(exc)) from None


def _skip(p: Path) -> bool:
    return p.name.startswith(".") or p.name.lower().endswith(_SKIP_SUFFIXES)


def team_files(config_dir: Path) -> list[Path]:
    """The files of the config folder that a standard holds (see the module), relative to it,
    sorted."""
    top = Path(config_dir)
    # proposal.json: the ranked goals of Propose harnesses of the team (decision D7)
    names = [f"{n}.json" for n in CONFIG_FILES] + [TYPES_FILE, LIBRARY_FILE, "proposal.json"]
    out = [Path(n) for n in names if (top / n).is_file()]
    out += [Path(ICONS_DIR) / n for n in team_pictures(top)]  # the block type pictures (R36)
    kinds = top / KINDS_DIR
    if kinds.is_dir():
        for k in sorted(p for p in kinds.iterdir() if p.is_dir() and not _skip(p)):
            out += [
                Path(KINDS_DIR) / k.name / f"{n}.json"
                for n in CONFIG_FILES
                if (k / f"{n}.json").is_file()
            ]
    lib = _inner_library(top)
    if lib is not None and lib.is_dir():
        out += [
            p.relative_to(top)
            for p in sorted(lib.rglob("*"))
            if p.is_file()
            and not any(_skip(q) for q in p.relative_to(top).parents)
            and not _skip(p)
        ]
    return sorted(dict.fromkeys(out), key=lambda p: p.as_posix())


def _inner_library(top: Path) -> Path | None:
    """The library folder of `library.json` when it is inside the config folder, else None."""
    try:
        lib = library_folder(top)
    except ConfigError:
        return None
    if lib is None:
        return None
    try:
        lib.resolve().relative_to(top.resolve())
    except ValueError:
        return None
    return lib


def _outer_library(top: Path) -> Path | None:
    try:
        lib = library_folder(top)
    except ConfigError:
        return None
    return lib if lib is not None and _inner_library(top) is None else None


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# ---- reading ----------------------------------------------------------------------------------
def _json(path: Path) -> dict[str, Any]:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise StandardsError(f"{path}: cannot be read ({exc}).") from None
    if not isinstance(raw, dict):
        raise StandardsError(f"{path}: give an object.")
    return raw


def read_standard(folder: Path) -> Standard:
    """The standard of `folder` (its `standard.json`). Raises `StandardsError`."""
    folder = Path(folder)
    raw = _json(folder / STANDARD_FILE)
    unknown = [k for k in raw if k not in MANIFEST_KEYS]
    if unknown:
        raise StandardsError(
            newer(
                f"{folder / STANDARD_FILE}: unknown key {unknown[0]}; the keys are "
                f"{', '.join(MANIFEST_KEYS)}."
            )
        )
    if raw.get("format") != FORMAT:
        raise StandardsError(f"{folder / STANDARD_FILE}: format: give {FORMAT}.")
    texts = {k: raw.get(k, "") for k in MANIFEST_KEYS[1:]}
    for k, v in texts.items():
        if not isinstance(v, str):
            raise StandardsError(f"{folder / STANDARD_FILE}: {k}: give a text.")
    return Standard(
        folder, _name(texts["name"] or folder.name), *(texts[k] for k in MANIFEST_KEYS[2:])
    )


def standards(standards_dir: Path) -> list[Standard]:
    """The standards of the folder (each subfolder with a `standard.json` that reads), by name.
    A subfolder that does not read is left out."""
    top = Path(standards_dir)
    if not top.is_dir():
        return []
    out: list[Standard] = []
    for p in sorted(top.iterdir(), key=lambda q: q.name.casefold()):
        if p.is_dir() and (p / STANDARD_FILE).is_file():
            try:
                out.append(read_standard(p))
            except StandardsError:
                continue
    return out


def find(standards_dir: Path, name: str) -> Standard:
    """The standard `name` of the folder. Raises `StandardsError` naming the ones there are."""
    folder = Path(standards_dir) / _name(name)
    if not (folder / STANDARD_FILE).is_file():
        there = [s.name for s in standards(standards_dir)]
        raise StandardsError(
            f"There is no standard {name} in {standards_dir}"
            + (f"; the standards are {', '.join(there)}." if there else "; it has none yet.")
        )
    return read_standard(folder)


def applied(config_dir: Path) -> dict[str, Any] | None:
    """The record of the standard that the config folder took (its `standard.json`), or None."""
    path = Path(config_dir) / STANDARD_FILE
    if not path.is_file():
        return None
    raw = _json(path)
    return raw if isinstance(raw.get("files"), dict) else None


# ---- plans --------------------------------------------------------------------------------------
def _check(config_dir: Path, what: str) -> None:
    try:
        check_config(Path(config_dir))
    except (ConfigError, TypesError) as exc:
        raise StandardsError(f"{what} has a problem, so it is not passed on: {exc}") from None


def save_plan(
    config_dir: Path,
    standards_dir: Path,
    name: str,
    *,
    version: str = "",
    description: str = "",
    replace: bool = False,
    today: datetime.date | None = None,
) -> Plan:
    """What saving the config folder as the standard `name` writes (see the module)."""
    top = Path(config_dir)
    if not top.is_dir():
        raise StandardsError(f"There is no config folder {top}.")
    _name(name)
    if windows_device(name) is not None and not (Path(standards_dir) / name).is_dir():
        raise StandardsError(device_name_message(name))  # the name of its folder
    _check(top, f"The config folder {top}")
    files = team_files(top)
    if not files:
        raise StandardsError(f"The config folder {top} holds no config file to save.")
    target = Path(standards_dir) / name
    plan = Plan()
    if (target / STANDARD_FILE).is_file() or (target.exists() and any(target.iterdir())):
        if not replace:
            raise StandardsError(
                f"There is a standard {name} already ({target}); save under another name, or "
                "replace it."
            )
        plan.clear = target
        plan.lines.append(f"{target}: replaced")
    for rel in files:
        plan.writes[target / rel] = (top / rel).read_bytes()
        plan.lines.append(f"{name}/{rel.as_posix()}")
    if plan.clear is not None:
        _keep_unknown(target, name, files, plan)
    manifest = {
        "format": FORMAT,
        "name": name,
        "version": version,
        "description": description,
        "saved_on": (today or datetime.date.today()).isoformat(),
        "saved_with": __version__,
    }
    plan.writes[target / STANDARD_FILE] = _dump(manifest)
    plan.lines.append(f"{name}/{STANDARD_FILE}")
    outer = _outer_library(top)
    if outer is not None:
        plan.lines.append(
            f"Note: library.json names the library {outer}, outside the config folder; the "
            "standard keeps that path, so the library must be there for everyone."
        )
    return plan


def _unknown_files(folder: Path) -> list[Path]:
    """The files of the standard `folder` that this version does not hold in a standard (not
    `team_files`, not `standard.json`): a newer HDS may have saved them, as 6.41 added
    `proposal.json`, relative to the folder."""
    known = set(team_files(folder)) | {Path(STANDARD_FILE)}
    return [
        p.relative_to(folder)
        for p in sorted(folder.rglob("*"), key=lambda q: q.as_posix())
        if p.is_file()
        and not any(_skip(q) for q in p.relative_to(folder).parents)
        and not _skip(p)
        and p.relative_to(folder) not in known
    ]


def _keep_unknown(target: Path, name: str, files: list[Path], plan: Plan) -> None:
    """A replace of the standard `target` keeps the files this version does not know (UPG-10:
    a 6.40 seat dropped the team goals `proposal.json` of a standard saved by 6.41, without a
    word), and names the known files that the new save leaves out."""
    for rel in _unknown_files(target):
        plan.writes[target / rel] = (target / rel).read_bytes()
        plan.lines.append(
            f"{name}/{rel.as_posix()}: kept from the old standard (this version of HDS does not "
            "know the file; a newer one may have saved it)"
        )
    for rel in team_files(target):
        if rel not in files:
            plan.lines.append(f"{name}/{rel.as_posix()}: removed (not in the config folder)")
    newer_note = _newer_note(_saved_with(target))
    if newer_note:
        plan.lines.append(newer_note)


def _saved_with(folder: Path) -> str:
    """The `saved_with` of the standard `folder`, or "" when it does not read."""
    try:
        return read_standard(folder).saved_with
    except StandardsError:
        return ""


def _newer_note(saved_with: str) -> str:
    """A note when the standard was saved with a newer HDS than this one, else ""."""
    if saved_with and is_newer(saved_with, __version__):
        return (
            f"Note: the standard was saved with HDS {saved_with}, which is newer than this "
            f"{__version__}: update HDS on this PC so that nothing of it is left out."
        )
    return ""


#: the first version whose standards hold the team goals of Propose harnesses (proposal.json)
GOALS_SINCE = (6, 41, 0)


def apply_plan(
    standards_dir: Path,
    name: str,
    config_dir: Path,
    *,
    replace: bool = False,
    today: datetime.date | None = None,
    project: Path | None = None,
) -> Plan:
    """What applying the standard `name` to the config folder writes (see the module).
    `project`: the project folder whose sidecars and block diagram use the names of
    `types.json` (default: the folder that holds the config folder)."""
    std = find(standards_dir, name)
    _check(std.folder, f"The standard {name}")
    top = Path(config_dir)
    before = applied(top) if top.is_dir() else None
    took: dict[str, str] = {}
    plan = Plan()
    for rel in team_files(std.folder):
        data = (std.folder / rel).read_bytes()
        key = rel.as_posix()
        took[key] = _sha(data)
        here = top / rel
        if not here.is_file():
            plan.writes[here] = data
            plan.lines.append(f"{key}: new")
            continue
        now = here.read_bytes()
        if now == data:
            continue
        # "" records a file that was kept, not taken: the project's own (CHK-B07)
        recorded = before["files"].get(key) if before is not None else None
        if recorded == "":
            why = "differs (the project's own file)"
        elif recorded is not None and recorded != _sha(now):
            why = "changed in this project since the standard was applied"
        else:
            why = "differs"
        if replace:
            plan.writes[here] = data
            plan.lines.append(f"{key}: replaced ({why}; the old file stays as .bak)")
        else:
            plan.kept.append(key)
            took[key] = before["files"].get(key, "") if before else ""
            plan.lines.append(f"{key}: kept ({why}; replace to take the standard's)")
        if key == TYPES_FILE:
            folder = Path(project) if project is not None else top.parent
            plan.lines += _dropped_lines(folder, top, std.folder, replaced=replace)
    note = _missing_library_note(std.folder, top, plan)
    for rel in _unknown_files(std.folder):  # not taken: said, not skipped silently (UPG-10)
        plan.lines.append(
            f"{rel.as_posix()}: not taken (this version of HDS does not know the file; a newer "
            "one may have saved it: update HDS on this PC to take it)"
        )
    newer_note = _newer_note(std.saved_with)
    if newer_note:
        plan.lines.append(newer_note)
    elif (
        std.saved_with
        and version_numbers(std.saved_with) < GOALS_SINCE
        and not (std.folder / "proposal.json").is_file()
    ):
        plan.lines.append(
            f"Note: the standard was saved with HDS {std.saved_with}, which does not save the "
            "team goals of Propose harnesses (proposal.json); save it again with this version "
            "to pass them on."
        )
    if plan.writes or before is None or before.get("name") != std.name:
        record = {
            "format": FORMAT,
            "name": std.name,
            "version": std.version,
            "applied_on": (today or datetime.date.today()).isoformat(),
            "files": dict(sorted(took.items())),
        }
        plan.writes[top / STANDARD_FILE] = _dump(record)
        plan.lines.append(f"{STANDARD_FILE}: records the standard {std.name}")
    if note:
        plan.lines.append(note)
    return plan


MAX_DROPPED = 6  # the names of one kind named one by one in the line of a replaced types.json


def _dropped_lines(folder: Path, top: Path, source: Path, *, replaced: bool) -> list[str]:
    """The names that the project uses and that the `types.json` of the standard does not
    have, one line per kind of name (E2E-H-09: "Replace the files that differ too" replaced the
    file without a word, and Check then found unknown terminations and kinds): said before the
    replace (`replaced` False, the file is kept for now) and when it is replaced."""
    try:
        gone = dropped_names(folder, load_types(top), load_types(source))
    except (OSError, TypesError, ValueError):
        return []
    effect = (
        "now unknown to Check (rename them in Design > Types, or put the entries back)"
        if replaced
        else "replacing the file makes them unknown to Check (rename them first in Design > Types)"
    )
    by_kind: dict[str, list[str]] = {}
    for what, name, where in gone:
        by_kind.setdefault(what, []).append(f"{name} ({where})")
    lines = []
    for what, names in by_kind.items():
        shown = ", ".join(names[:MAX_DROPPED])
        if len(names) > MAX_DROPPED:
            shown += f" and {len(names) - MAX_DROPPED} more"
        lines.append(
            f"{TYPES_FILE}: the standard's file has no {what} {shown}, still used; {effect}"
        )
    return lines


def _missing_library_note(source: Path, top: Path, plan: Plan) -> str:
    """The note when the `library.json` of the standard, which the project takes, names a library
    outside the config folder that is not there (CHK-B08: library steps failed later with a
    message about a folder the person never set); else ""."""
    lib = _outer_library(source)
    if lib is None or "library.json" in plan.kept:
        return ""
    if lib.is_relative_to(source):  # a relative path: relative to the project's config folder
        lib = top / os.path.relpath(lib, source)
    if Path(os.path.normpath(lib)).is_dir():  # the config folder may not be there yet
        return ""
    return (
        f"Note: library.json names the library {lib}, outside the config folder, and there is "
        "no such folder: put the team's library there, or change the folder in library.json."
    )


def _dump(data: dict[str, Any]) -> bytes:
    return (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def apply(plan: Plan, check: Path | None = None) -> list[Path]:
    """Write the plan: clear a replaced standard first (the old one is kept until the new one is
    complete), then each file atomically. With `check`, the config folder is checked after; a
    config that does not read then raises `StandardsError` (the files stay written, each with its
    `.bak`, so that a person can see the problem). Returns the files written."""
    done: list[Path] = []
    old: Path | None = None
    if plan.clear is not None and plan.clear.exists():
        old = Path(tempfile.mkdtemp(prefix=".old-", dir=plan.clear.parent))
        plan.clear.rename(old / plan.clear.name)
    try:
        for path, data in plan.writes.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            atomic_write_bytes(path, data, backup=plan.clear is None)
            done.append(path)
    except OSError:
        if old is not None and plan.clear is not None:
            shutil.rmtree(plan.clear, ignore_errors=True)
            (old / plan.clear.name).rename(plan.clear)
            shutil.rmtree(old, ignore_errors=True)
        raise
    if old is not None:
        shutil.rmtree(old, ignore_errors=True)
    if check is not None:
        _check(check, f"The config folder {check}")
    return done


def lines_of(plan: Plan) -> Iterator[str]:
    yield from plan.lines or ["nothing to change"]
