# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""`config/library.json`: the folder of the connector library, its KiCad settings, the files of
its entries and its JSON schema."""

from __future__ import annotations

import contextlib
import os
from collections.abc import Iterator
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from hds.config.base import SCHEMA_DIALECT, ConfigError, _json, _name
from hds.config.value_checks import NAME_PATTERN
from hds.newer_files import newer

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
                newer(f"{fname}: kicad.{key}: unknown key; the keys are {', '.join(KICAD_KEYS)}.")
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
            newer(f"{fname}: {unknown[0]}: unknown key; the keys are {', '.join(LIBRARY_KEYS)}.")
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


# The listings of library folders made within `listing_once`, by the folder as given.
_ONCE: ContextVar[dict[Path, list[Path]] | None] = ContextVar(
    "hds_library_listing_once", default=None
)


@contextlib.contextmanager
def listing_once() -> Iterator[None]:
    """Within it, `library_entry_files` lists each folder once and gives the same list to the
    next caller (a check of every box connector of every harness asks for the same library
    folder each time, LAG-05). A nested use keeps the listings of the outer one; they are
    dropped at its end, so a file added afterwards is seen by the next check. Only the thread
    that entered it lists this way."""
    token = _ONCE.set({}) if _ONCE.get() is None else None
    try:
        yield
    finally:
        if token is not None:
            _ONCE.reset(token)


def library_entry_files(folder: Path) -> list[Path]:
    """The entry files of the library `folder` in the order of `hds.library.entry_files`: sorted
    by name without case (no sidecars, no hidden files). The names are looked at before the kind
    of each entry, and the kind comes with the listing (`os.scandir`): a folder of a few hundred
    devices is not asked for each file once more (LAG-05, a file check is slow under a virus
    scanner)."""
    folder = Path(folder)
    once = _ONCE.get()
    if once is not None and folder in once:
        return list(once[folder])
    with os.scandir(folder) as entries:
        names = [
            e.name
            for e in entries
            if Path(e.name).suffix.lower() in LIBRARY_ENTRY_SUFFIXES
            and not e.name.startswith(".")
            and not e.name.lower().endswith(".meta.yaml")
            and e.is_file()
        ]
    files = [folder / n for n in sorted(names, key=lambda n: (n.casefold(), n))]
    if once is not None:
        once[folder] = list(files)
    return files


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
