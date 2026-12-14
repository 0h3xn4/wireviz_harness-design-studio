# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The requirement trace matrix of a project (roadmap R20):

    harness-design-studio wires --project DIR --trace FILE

One row for each requirement ID that a harness, a connector or a wire of a `.yml` file of the
folder names in its sidecar (`reqs`, `hds.meta`): the requirement, its title, the harness file
and the item (`harness`, `connector J1`, `wire W1:1`). With the known list of the project
(`config/requirements.csv`, `hds.reqs`), each known requirement that no item names has one row
`not traced`, and an ID that the list does not have reads `not in config/requirements.csv` as its
title. Without the list the title is empty and nothing is `not traced`. The rows are in natural
order of the requirement, then of the harness file, then as the sidecar lists the items (the
harness, the connectors, the wires).

It reads the folder through `hds.connection_list.load_views` (the adapter) and writes nothing next
to the harnesses. The IDs are plain text: nothing is looked up or opened (rule 6)."""

from __future__ import annotations

import csv
import io
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from hds.adapter import HarnessView
from hds.connection_list import ProjectError, load_views
from hds.drc import items_with_reqs
from hds.files import atomic_write, atomic_write_bytes
from hds.ods import Sheet, table_sheet, tables_ods
from hds.pin_rows import natural_key
from hds.reqs import LABEL, KnownRequirements, RequirementsError, load_requirements

TRACE_COLUMNS = ("Requirement", "Title", "Harness", "Item")
TRACE_WIDTHS = (40, 110, 50, 40)
SHEET = "Trace matrix"
NOT_TRACED = "not traced"
UNKNOWN = f"not in {LABEL}"
SUFFIXES = (".ods", ".tsv", ".csv")


def item_text(kind: str, target: str) -> str:
    """The item as the matrix names it: `harness`, `connector J1`, `wire W1:1`."""
    return kind if kind == "harness" else f"{kind} {target}"


def title_of(rid: str, known: KnownRequirements | None) -> str:
    """The title of `rid` in the known list; `UNKNOWN` when the list does not have it; "" with no
    list."""
    if known is None:
        return ""
    return known.title(rid) if rid in known else UNKNOWN


@dataclass(frozen=True)
class TraceRow:
    requirement: str
    title: str
    harness: str  # the file name of the harness; "" for a requirement that is not traced
    item: str  # `harness`, `connector J1`, `wire W1:1` or `not traced`

    def cells(self) -> tuple[str, str, str, str]:
        return (self.requirement, self.title, self.harness, self.item)


def harness_rows(
    view: HarnessView, harness: str, known: KnownRequirements | None
) -> list[TraceRow]:
    """The rows of one harness (file name `harness`): each requirement ID of each item, in the
    order of the sidecar."""
    return [
        TraceRow(rid, title_of(rid, known), harness, item_text(kind, target))
        for kind, target, reqs in items_with_reqs(view.meta)
        for rid in reqs
    ]


@dataclass(frozen=True)
class Trace:
    folder: Path
    rows: tuple[TraceRow, ...]
    known: KnownRequirements | None
    harnesses: int  # the harness files read

    @property
    def traced(self) -> tuple[str, ...]:
        """The requirement IDs that an item names, each once, in the order of the rows."""
        return tuple(dict.fromkeys(r.requirement for r in self.rows if r.harness))

    @property
    def not_traced(self) -> tuple[str, ...]:
        return tuple(r.requirement for r in self.rows if not r.harness)

    @property
    def unknown(self) -> tuple[str, ...]:
        if self.known is None:
            return ()
        return tuple(r for r in self.traced if r not in self.known)

    def summary(self) -> str:
        items = len({(r.harness, r.item) for r in self.rows if r.harness})
        files = "harness file" if self.harnesses == 1 else "harness files"
        text = (
            f"requirements: {len(self.traced)} IDs traced to {items} items in {self.harnesses} "
            f"{files}"
        )
        if self.known is None:
            return f"{text}; no {LABEL}, so nothing is listed as not traced"
        return (
            f"{text}; {len(self.not_traced)} of {len(self.known.ids)} known not traced; "
            f"{len(self.unknown)} not in {LABEL}"
        )

    def delimited(self, delimiter: str) -> str:
        buf = io.StringIO()
        w = csv.writer(buf, delimiter=delimiter, lineterminator="\n")
        w.writerow(TRACE_COLUMNS)
        for r in self.rows:
            w.writerow(r.cells())
        return buf.getvalue()

    @property
    def title(self) -> str:
        return f"Requirement trace matrix of {self.folder.resolve().name}"

    def sheet(self, title: str | None = None) -> Sheet:
        """The sheet *Trace matrix*; `title` is the page header (default: `title`)."""
        rows = [r.cells() for r in self.rows]
        return table_sheet(title or self.title, SHEET, TRACE_COLUMNS, rows, TRACE_WIDTHS)

    def ods(self) -> bytes:
        return tables_ods(self.title, (self.sheet(),))


def trace_of(
    folder: Path,
    views: Sequence[tuple[str, HarnessView]],
    known: KnownRequirements | None,
) -> Trace:
    """The trace matrix of `views` (file name, view), the harnesses of `folder`."""
    order = {name: n for n, (name, _) in enumerate(views)}
    rows: list[TraceRow] = []
    for name, view in views:
        rows += harness_rows(view, name, known)
    if known is not None:
        named = {r.requirement for r in rows}
        rows += [
            TraceRow(rid, known.title(rid), "", NOT_TRACED) for rid in known.ids if rid not in named
        ]
    place = {id(r): n for n, r in enumerate(rows)}
    rows.sort(
        key=lambda r: (
            natural_key(r.requirement),
            order.get(r.harness, len(order)),
            place[id(r)],
        )
    )
    return Trace(Path(folder), tuple(rows), known, len(views))


def read_trace(folder: str | Path, config: str | Path | None = None) -> Trace:
    """The trace matrix of the `.yml` files of `folder`, with the known list of the config folder
    `config` (default: `config/` in `folder`). Reads only. Raises `ProjectError` as
    `hds.connection_list.load_views`, and for a known list that cannot be read."""
    root = Path(folder)
    views = load_views(root)
    directory = Path(config) if config is not None else root / "config"
    try:
        known = load_requirements(directory)
    except RequirementsError as exc:
        raise ProjectError(f"{exc} No trace matrix was made.") from exc
    return trace_of(root, views, known)


def write_trace(trace: Trace, path: str | Path) -> Path:
    """Write the matrix to `path`: `.ods` (one sheet *Trace matrix*), `.tsv` or `.csv`."""
    p = Path(path)
    suffix = p.suffix.lower()
    if suffix not in SUFFIXES:
        raise ProjectError(f"{p.name}: write the trace matrix to a .ods, .tsv or .csv file.")
    p.parent.mkdir(parents=True, exist_ok=True)
    if suffix == ".ods":
        atomic_write_bytes(p, trace.ods(), backup=False)
    else:
        atomic_write(p, trace.delimited("\t" if suffix == ".tsv" else ","), backup=False)
    return p


__all__ = [
    "NOT_TRACED",
    "TRACE_COLUMNS",
    "UNKNOWN",
    "Trace",
    "TraceRow",
    "harness_rows",
    "item_text",
    "read_trace",
    "title_of",
    "trace_of",
    "write_trace",
]
