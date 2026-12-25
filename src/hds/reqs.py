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

A problem is a `RequirementsError` that names the file and the line.

`write_requirements` writes the list (Design > Requirements… of the Workbench edits it there): the
heading `id,title`, the separator of the file before (a comma for a new file), each ID checked as
the reader checks it."""

from __future__ import annotations

import csv
import io
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

from hds.files import atomic_write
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


def label_of(path: Path) -> str:
    """The file `path` as a message names it: its config folder and its name
    (`config/requirements.csv`, `rq/requirements.csv` for a config folder named rq; DOCS-40)."""
    path = Path(path)
    folder = path.parent.name or path.resolve().parent.name
    return f"{folder}/{path.name}" if folder else path.name


def _separator(heading: str, label: str = LABEL) -> str:
    found = [s for s in SEPARATORS if s in heading]
    if len(found) > 1:
        raise RequirementsError(
            f"{label}, line 1: the heading row mixes separators; use commas, semicolons or tabs."
        )
    return found[0] if found else ","


def parse_requirements(text: str, path: Path) -> KnownRequirements:
    """The requirements of the text of `config/requirements.csv` (see the module). A message
    names the file `path` with its config folder (`label_of`)."""
    label = label_of(path)
    text = text.removeprefix("﻿")
    lines = text.splitlines()
    if not lines or not lines[0].strip():
        raise RequirementsError(f"{label}, line 1: give the heading row id (or id and title).")
    sep = _separator(lines[0], label)
    reader = csv.reader(io.StringIO(text), delimiter=sep, strict=True)
    heading = tuple(c.strip().casefold() for c in next(reader))
    if heading not in (COLUMNS[:1], COLUMNS):
        raise RequirementsError(
            f"{label}, line 1: the heading row is id, or id and title; nothing else."
        )
    titles: dict[str, str] = {}
    for row in reader:
        n = reader.line_num
        if not any(c.strip() for c in row):
            continue
        if len(row) > len(heading):
            raise RequirementsError(
                f"{label}, line {n}: the row has more cells than the heading row."
            )
        rid = row[0]
        if not re.fullmatch(REQ_ID_PATTERN, rid):
            raise RequirementsError(
                f"{label}, line {n}: give a requirement ID that is not empty, with no spaces at "
                "the ends, no comma and no line break."
            )
        if rid in titles:
            raise RequirementsError(f"{label}, line {n}: the requirement ID is in the file twice.")
        titles[rid] = row[1].strip() if len(row) > 1 else ""
    return KnownRequirements(path, titles)


def load_requirements(directory: Path | None) -> KnownRequirements | None:
    """The known requirements of the config folder `directory`; None when there is no
    `config/requirements.csv`. Raises `RequirementsError` for a file that cannot be read."""
    path = requirements_path(directory)
    if path is None:
        return None
    label = label_of(path)
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise RequirementsError(
            f"{label}: the file cannot be read ({type(exc).__name__})."
        ) from exc
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        line = data[: exc.start].count(b"\n") + 1
        raise RequirementsError(
            f"{label}, line {line}: the file is not UTF-8 text. Save it as UTF-8."
        ) from exc
    try:
        return parse_requirements(text, path)
    except csv.Error as exc:
        raise RequirementsError(f"{label}: not a valid table: {exc}.") from exc


def file_separator(path: Path) -> str:
    """The separator of the heading row of the file `path` (a comma when there is no such file
    or it cannot be read)."""
    try:
        first = path.read_text(encoding="utf-8-sig").splitlines()[:1]
    except (OSError, UnicodeDecodeError):
        return ","
    try:
        return _separator(first[0]) if first else ","
    except RequirementsError:
        return ","


def requirements_text(rows: Sequence[tuple[str, str]], separator: str = ",") -> str:
    """The text of `config/requirements.csv` with the requirements `rows` (ID, title), in their
    order. Raises `RequirementsError` for an ID that the reader refuses (it names the row of the
    table, counted from 1) or an ID twice."""
    if separator not in SEPARATORS:
        raise RequirementsError(f"{LABEL}: the separator is a comma, a semicolon or a tab.")
    seen: dict[str, int] = {}
    out = io.StringIO()
    writer = csv.writer(out, delimiter=separator, lineterminator="\n")
    writer.writerow(COLUMNS)
    for n, (rid, title) in enumerate(rows, start=1):
        if not re.fullmatch(REQ_ID_PATTERN, rid):
            raise RequirementsError(
                f"Row {n}: give a requirement ID that is not empty, with no spaces at the ends, "
                "no comma and no line break."
            )
        if rid in seen:
            raise RequirementsError(f"Row {n}: the ID {rid} is on row {seen[rid]} already.")
        seen[rid] = n
        writer.writerow((rid, " ".join(title.split())))
    return out.getvalue()


def write_requirements(directory: Path, rows: Sequence[tuple[str, str]]) -> Path:
    """Write the requirements `rows` (ID, title) to `config/requirements.csv` of the config
    folder `directory` (made when it does not exist), with the separator the file had; the file
    before stays in `requirements.csv.bak`. The text is read back as the rule reads it. Returns
    the file. Raises `RequirementsError` (nothing is written) or `OSError`."""
    path = Path(directory) / REQUIREMENTS_FILE
    text = requirements_text(rows, file_separator(path))
    parse_requirements(text, path)
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write(path, text)
    return path


__all__ = [
    "LABEL",
    "REQUIREMENTS_FILE",
    "label_of",
    "KnownRequirements",
    "RequirementsError",
    "load_requirements",
    "parse_requirements",
    "requirements_path",
    "requirements_text",
    "write_requirements",
]
