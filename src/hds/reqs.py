# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The known requirement IDs of a project: the optional `config/requirements.csv` (roadmap R20).

The sidecar gives the requirement IDs that a harness, a connector or a wire serves (`reqs`,
`hds.meta`). This file lists the IDs that the project knows, copied from the team's requirement
tool, so that the rule `req-unknown` can tell a mistyped or withdrawn ID. Without the file the
rule is not checked. Nothing is looked up or opened: the IDs are plain text (rule 6).

The file is a small, strict table:

    id,title
    REQ-PWR-010,Redundant power lines on separate connectors
    REQ-EMC-020,HK bus twisted and shielded

- UTF-8 (a byte order mark, as a spreadsheet writes it, is allowed);
- the first row is the heading: `id`, or `id` and `title` (any case), nothing else;
- the separator is the one of the heading row: a comma, a semicolon or a tab;
- one requirement per row: its ID (as the sidecar allows it: not empty, no spaces at the ends, no
  comma, no line break) and, when the heading has it, its title (may be empty); each ID once;
- an empty row is left out.

A problem is a `RequirementsError` that names the file and the line."""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field
from pathlib import Path

from hds.meta import REQ_ID_PATTERN

REQUIREMENTS_FILE = "requirements.csv"
LABEL = f"config/{REQUIREMENTS_FILE}"  # the file as a message names it
COLUMNS = ("id", "title")
SEPARATORS = (",", ";", "\t")


class RequirementsError(ValueError):
    """`config/requirements.csv` cannot be read. The message names the file and the line."""


@dataclass(frozen=True)
class KnownRequirements:
    """The requirement IDs of `config/requirements.csv`, in the order of the file, with their
    titles ("" when the file gives none)."""

    path: Path
    titles: dict[str, str] = field(default_factory=dict)

    @property
    def ids(self) -> tuple[str, ...]:
        return tuple(self.titles)

    def __contains__(self, rid: object) -> bool:
        return rid in self.titles

    def title(self, rid: str) -> str:
        return self.titles.get(rid, "")


def requirements_path(directory: Path | None) -> Path | None:
    """`config/requirements.csv` of the config folder `directory`, or None when there is no
    folder or no such file."""
    if directory is None:
        return None
    path = Path(directory) / REQUIREMENTS_FILE
    return path if path.is_file() else None


def _separator(heading: str) -> str:
    found = [s for s in SEPARATORS if s in heading]
    if len(found) > 1:
        raise RequirementsError(
            f"{LABEL}, line 1: the heading row mixes separators; use commas, semicolons or tabs."
        )
    return found[0] if found else ","


def parse_requirements(text: str, path: Path) -> KnownRequirements:
    """The requirements of the text of `config/requirements.csv` (see the module)."""
    text = text.removeprefix("﻿")
    lines = text.splitlines()
    if not lines or not lines[0].strip():
        raise RequirementsError(f"{LABEL}, line 1: give the heading row id (or id and title).")
    sep = _separator(lines[0])
    reader = csv.reader(io.StringIO(text), delimiter=sep, strict=True)
    heading = tuple(c.strip().casefold() for c in next(reader))
    if heading not in (COLUMNS[:1], COLUMNS):
        raise RequirementsError(
            f"{LABEL}, line 1: the heading row is id, or id and title; nothing else."
        )
    titles: dict[str, str] = {}
    for row in reader:
        n = reader.line_num
        if not any(c.strip() for c in row):
            continue
        if len(row) > len(heading):
            raise RequirementsError(
                f"{LABEL}, line {n}: the row has more cells than the heading row."
            )
        rid = row[0]
        if not re.fullmatch(REQ_ID_PATTERN, rid):
            raise RequirementsError(
                f"{LABEL}, line {n}: give a requirement ID that is not empty, with no spaces at "
                "the ends, no comma and no line break."
            )
        if rid in titles:
            raise RequirementsError(f"{LABEL}, line {n}: the requirement ID is in the file twice.")
        titles[rid] = row[1].strip() if len(row) > 1 else ""
    return KnownRequirements(path, titles)


def load_requirements(directory: Path | None) -> KnownRequirements | None:
    """The known requirements of the config folder `directory`; None when there is no
    `config/requirements.csv`. Raises `RequirementsError` for a file that cannot be read."""
    path = requirements_path(directory)
    if path is None:
        return None
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise RequirementsError(
            f"{LABEL}: the file cannot be read ({type(exc).__name__})."
        ) from exc
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        line = data[: exc.start].count(b"\n") + 1
        raise RequirementsError(
            f"{LABEL}, line {line}: the file is not UTF-8 text. Save it as UTF-8."
        ) from exc
    try:
        return parse_requirements(text, path)
    except csv.Error as exc:
        raise RequirementsError(f"{LABEL}: not a valid table: {exc}.") from exc


__all__ = [
    "LABEL",
    "REQUIREMENTS_FILE",
    "KnownRequirements",
    "RequirementsError",
    "load_requirements",
    "parse_requirements",
    "requirements_path",
]
