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

The block diagram of the folder (`system.blocks.yaml`, `hds.blocks`) adds the requirement IDs
that the systems engineer allocated to a block or an interface (roadmap R27): their rows have the
file name `system.blocks.yaml` in the column *Harness* and the item `block OBC` or
`interface IF-3 (OBC ↔ Payload, RS422 data nominal)`, before the rows of the harnesses. A harness
that implements an interface does not take its IDs: the matrix lists both, side by side.

Two columns say how far each row got (roadmap R90), so that a systems engineer closing out
verification sees per requirement what is built and what was written, and per model:

- *Built by*: for a harness row (the harness, a connector, a wire), the harness with its kind
  (`W101 FM`); for an interface row, the harnesses that build the link per model, as `blocks
  verify` ties them (`hds.block_verify`): `W101 FM, W111 EM (problem); not built yet: QM`; for a
  block row, the harnesses of all the links of the block, then the links still to build per model
  (`not built yet: IF-3 EM, IF-7`). A block diagram with errors is not compared, and the cell says
  so (`not checked: ...`).
- *Test results*: for each harness of *Built by*, what the person wrote in the *Result* cells of
  its plan (`hds.ods.plan_results`, roadmap R49): `W101 FM: 40 of 40 written: "PASS" 40`, or the
  state of the plan (`W111 EM: not exported`). The plan is read from the folder of the last export
  of the harness, as `drc --project` reads it.

Each cell names the harness and its model, so a link built and tested for the EM is not read as
tested on the FM. The tool never says "verified" (rule 5): it shows what is built and what was
written.

It reads the folder through `hds.connection_list.load_views` (the adapter) and writes nothing next
to the harnesses. The IDs are plain text: nothing is looked up or opened (rule 6)."""

from __future__ import annotations

import csv
import io
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from hds.adapter import HarnessView
from hds.block_verify import (
    ANY,
    LINES_MISSING,
    NO_WIRE_YET,
    OPEN,
    PROBLEM,
    STARTED,
    Planned,
    Verification,
    missing_text,
    short,
    verify,
)
from hds.blocks import FILE_NAME as BLOCKS_FILE
from hds.blocks import BlocksError, Diagram, find_blocks
from hds.connection_list import ProjectError, load_views
from hds.drc import items_with_reqs
from hds.files import atomic_write, atomic_write_bytes
from hds.ods import PlanResults, Sheet, outputs_folder, plan_results, table_sheet, tables_ods
from hds.pin_rows import natural_key
from hds.reqs import LABEL, KnownRequirements, RequirementsError, load_requirements

TRACE_COLUMNS = ("Requirement", "Title", "Harness", "Item", "Built by", "Test results")
TRACE_WIDTHS = (32, 80, 40, 50, 60, 90)
SHEET = "Trace matrix"
NOT_TRACED = "not traced"
UNKNOWN = f"not in {LABEL}"
NOT_BUILT = "not built yet"
NO_MODEL = "no model in common"
NO_INTERFACE = "no interface"
NOT_CHECKED = f"not checked: {BLOCKS_FILE} has errors (blocks check)"
SUFFIXES = (".ods", ".tsv", ".csv", ".json")
FORMAT = "hds-trace-matrix"  # the JSON of the matrix (R90)
FORMAT_VERSION = 1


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
class Builder:
    """A harness that builds the item of a row (roadmap R90): its file name, its kind (the
    model it is for; None: no kind), `done`, `not-wired` (it names the link but has no wire
    between its blocks yet, HF5-02), `lines-missing` (it has no wire for the lines `missing` of
    the interface type, HF6-06) or `problem` (`hds.block_verify`), and what its plan holds
    (None: not read)."""

    harness: str
    kind: str | None
    state: str = "done"
    results: PlanResults | None = None
    missing: tuple[str, ...] = ()

    @property
    def label(self) -> str:
        """`W101 FM`: the harness without `.yml` and its kind."""
        return f"{short(self.harness)} {self.kind}" if self.kind else short(self.harness)

    def text(self) -> str:
        if self.state == PROBLEM:
            return f"{self.label} ({PROBLEM})"
        if self.state == NOT_WIRED:
            return f"{self.label} ({NO_WIRE_YET})"
        if self.state == LINES_MISSING:
            return f"{self.label} ({missing_text(self.missing)})"
        return self.label

    def results_text(self) -> str:
        return f"{self.label}: {self.results.text()}" if self.results is not None else ""

    def data(self) -> dict[str, Any]:
        out: dict[str, Any] = {"harness": self.harness, "model": self.kind, "state": self.state}
        if self.state == LINES_MISSING:
            out["missing"] = list(self.missing)
        return out


@dataclass(frozen=True)
class TraceRow:
    requirement: str
    title: str
    # the file name of the harness (or `system.blocks.yaml`); "" for a requirement that is not
    # traced
    harness: str
    item: str  # `harness`, `connector J1`, `wire W1:1`, `block OBC`, ... or `not traced`
    built: tuple[Builder, ...] = ()  # the harnesses that build the item (R90)
    # the links of a block or an interface that no harness builds yet: (interface id, model)
    open: tuple[tuple[str, str], ...] = ()
    note: str = ""  # why *Built by* is not filled in (a diagram with errors, no model in common)

    def built_text(self) -> str:
        """The cell *Built by*: the harnesses with their kinds, then the links still to build."""
        if self.note:
            return self.note
        parts = [", ".join(b.text() for b in self.built)] if self.built else []
        if self.open:
            block = self.item.startswith("block ")
            todo = [_todo(iid, model, block) for iid, model in self.open]
            listed = ", ".join(t for t in todo if t)
            parts.append(f"{NOT_BUILT}: {listed}" if listed else NOT_BUILT)
        if not parts and self.item.startswith("block "):
            return NO_INTERFACE
        return "; ".join(parts)

    def results_text(self) -> str:
        """The cell *Test results*: what each harness of *Built by* has in its plan."""
        return "; ".join(t for t in (b.results_text() for b in self.built) if t)

    def cells(self) -> tuple[str, str, str, str, str, str]:
        return (
            self.requirement,
            self.title,
            self.harness,
            self.item,
            self.built_text(),
            self.results_text(),
        )

    def data(self) -> dict[str, Any]:
        """The row as JSON: the four columns, `built_by` and `test_results` (R90)."""
        out: dict[str, Any] = {
            "requirement": self.requirement,
            "title": self.title,
            "harness": self.harness or None,
            "item": self.item,
            "built_by": [b.data() for b in self.built],
            "not_built": [{"interface": iid, "model": model} for iid, model in self.open],
            "test_results": [
                {"harness": b.harness, "model": b.kind, **b.results.to_dict()}
                for b in self.built
                if b.results is not None
            ],
        }
        if self.note:
            out["note"] = self.note
        return out


NOT_WIRED = "not-wired"  # the state of a Builder whose harness has no wire yet (HF5-02)
_RANK = {"done": 0, NOT_WIRED: 1, LINES_MISSING: 2, PROBLEM: 3}


def _todo(iid: str, model: str, block: bool) -> str:
    """A link still to build in *Built by*: `IF-3 EM` in a block row, `EM` in the row of the
    interface itself; the model `any` (a link to an EGSE, GSE or facility block) is left out."""
    shown = "" if model == ANY else model
    if not block:
        return shown
    return f"{iid} {shown}" if shown else iid


Results = Mapping[str, PlanResults | None]  # the plan of each harness, by file name


class _Builders:
    """The builders of the harnesses of a folder, each plan read once and only when a row
    needs it."""

    def __init__(
        self, folder: Path, views: Sequence[tuple[str, HarnessView]], results: Results | None
    ) -> None:
        self.folder = folder
        self.views = dict(views)
        self.given = results
        self.read: dict[str, PlanResults | None] = {}

    def results(self, harness: str) -> PlanResults | None:
        if self.given is not None:
            return self.given.get(harness)
        if harness not in self.read:
            view = self.views.get(harness)
            self.read[harness] = (
                None if view is None else plan_results(view, outputs_folder(self.folder, view.name))
            )
        return self.read[harness]

    def of(self, harness: str, state: str = "done", missing: tuple[str, ...] = ()) -> Builder:
        view = self.views.get(harness)
        kind = view.meta.harness.kind if view is not None else None
        return Builder(harness, kind or None, state, self.results(harness), missing)


def _worst(
    planned: Sequence[Planned],
) -> tuple[dict[str, str], dict[str, tuple[str, ...]], tuple[tuple[str, str], ...]]:
    """The worst state of each harness over the planned interfaces it builds (`problem` when
    one of its states is, else `lines-missing` when it lacks the wire of a line of one of them,
    else `not-wired` when one of them has no wire yet, else `done`), the lines it lacks, and
    the (interface, model) that no harness builds yet."""
    states: dict[str, str] = {}
    missing: dict[str, dict[str, None]] = {}
    todo: list[tuple[str, str]] = []
    for p in planned:
        for s in p.states:
            if s.state == OPEN:
                todo.append((p.interface.id, s.model))
                continue
            for h in s.harnesses:
                state = NOT_WIRED if s.state == STARTED else s.state
                lines = s.missing_of(h)
                if state == LINES_MISSING and not lines:
                    state = "done"  # another harness of the model lacks the line
                missing.setdefault(h, {}).update(dict.fromkeys(lines))
                if _RANK[state] > _RANK.get(states.get(h, ""), -1):
                    states[h] = state
    return states, {h: tuple(m) for h, m in missing.items()}, tuple(todo)


def _collect(
    planned: Sequence[Planned], builders: _Builders
) -> tuple[tuple[Builder, ...], tuple[tuple[str, str], ...]]:
    """The harnesses that build the planned interfaces (each once, in its worst state, see
    `_worst`), and the (interface, model) that no harness builds yet."""
    states, missing, todo = _worst(planned)
    built = tuple(builders.of(h, st, missing.get(h, ())) for h, st in states.items())
    return built, todo


def harness_states(
    verification: Verification | None,
) -> dict[str, tuple[str, tuple[str, ...]]]:
    """The state and the missing lines of each harness that builds planned links: the worst
    state of these links (HF5-02, HF7-09), so that the own rows of a harness in the trace
    matrix say what its interface rows say. A harness that builds no planned link is not in
    it (`done`)."""
    if verification is None:
        return {}
    states, missing, _ = _worst(verification.planned)
    return {h: (st, missing.get(h, ()) if st == LINES_MISSING else ()) for h, st in states.items()}


def harness_rows(
    view: HarnessView,
    harness: str,
    known: KnownRequirements | None,
    builder: Builder | None = None,
) -> list[TraceRow]:
    """The rows of one harness (file name `harness`): each requirement ID of each item, in the
    order of the sidecar. `builder`: the harness in *Built by* (None: left empty)."""
    built = (builder,) if builder is not None else ()
    return [
        TraceRow(rid, title_of(rid, known), harness, item_text(kind, target), built)
        for kind, target, reqs in items_with_reqs(view.meta)
        for rid in reqs
    ]


def diagram_rows(
    diagram: Diagram,
    known: KnownRequirements | None,
    verification: Verification | None = None,
    builders: _Builders | None = None,
) -> list[TraceRow]:
    """The rows of the block diagram: each requirement ID of each block, then of each
    interface, in the order of the file (roadmap R27). With the `verification` of the
    harnesses against the diagram, *Built by* and *Test results* (R90); with `builders` but no
    verification (a diagram with errors), *Built by* says that it was not checked."""
    rows: list[TraceRow] = []
    for kind, target, reqs in diagram.items_with_reqs():
        iface = diagram.interface(target) if kind == "interface" else None
        item = f"interface {iface.title}" if iface is not None else f"{kind} {target}"
        built: tuple[Builder, ...] = ()
        todo: tuple[tuple[str, str], ...] = ()
        found: tuple[Planned, ...]
        note = ""
        if verification is not None and builders is not None:
            if iface is not None:
                planned = verification.planned_of(target)
                found = (planned,) if planned is not None else ()
                if planned is not None and not planned.states:
                    note = NO_MODEL
            else:
                found = tuple(
                    p
                    for i in diagram.interfaces_of(target)
                    if (p := verification.planned_of(i.id)) is not None
                )
            built, todo = _collect(found, builders)
        elif builders is not None:
            note = NOT_CHECKED
        rows += [
            TraceRow(rid, title_of(rid, known), BLOCKS_FILE, item, built, todo, note)
            for rid in reqs
        ]
    return rows


def checked(diagram: Diagram, views: Sequence[tuple[str, HarnessView]]) -> Verification | None:
    """The harnesses against the diagram (`blocks verify`); None while it has errors."""
    if any(p.severity == "error" for p in diagram.check()):
        return None
    return verify(diagram, views)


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
        if any(r.harness == BLOCKS_FILE for r in self.rows):
            text += f" and {BLOCKS_FILE}"
        if self.known is None:
            return f"{text}; no {LABEL}, so nothing is listed as not traced"
        return (
            f"{text}; {len(self.not_traced)} of {len(self.known.ids)} known not traced; "
            f"{len(self.unknown)} not in {LABEL}"
        )

    def json(self) -> str:
        """The matrix as JSON: the format, the folder, the summary and one object per row (R90)."""
        data = {
            "format": FORMAT,
            "format_version": FORMAT_VERSION,
            "folder": self.folder.resolve().name,
            "summary": self.summary(),
            "rows": [r.data() for r in self.rows],
        }
        return json.dumps(data, indent=2, ensure_ascii=False) + "\n"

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


_UNSET: Any = object()


def trace_of(
    folder: Path,
    views: Sequence[tuple[str, HarnessView]],
    known: KnownRequirements | None,
    diagram: Diagram | None = None,
    verification: Verification | None = _UNSET,
    results: Results | None = None,
) -> Trace:
    """The trace matrix of `views` (file name, view), the harnesses of `folder`, and of the
    block diagram `diagram` of the folder (None: none). `verification`: the harnesses against
    the diagram (default: worked out here; None: the diagram has errors). `results`: the plan of
    each harness by file name, as the status table read it (default: read from the folder of the
    last export of each harness)."""
    order = {name: n for n, (name, _) in enumerate(views)}
    order[BLOCKS_FILE] = -1  # the plan of the systems engineer before the harnesses
    builders = _Builders(Path(folder), views, results)
    rows: list[TraceRow] = []
    if diagram is not None:
        if verification is _UNSET:
            verification = checked(diagram, views)
        rows += diagram_rows(diagram, known, verification, builders)
    states = harness_states(verification if diagram is not None else None)
    for name, view in views:
        state, missing = states.get(name, ("done", ()))
        rows += harness_rows(view, name, known, builders.of(name, state, missing))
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
    """The trace matrix of the `.yml` files and the block diagram of `folder`, with the known
    list of the config folder `config` (default: `config/` in `folder`). Reads only. Raises
    `ProjectError` as `hds.connection_list.load_views`, and for a known list or a block diagram
    that cannot be read."""
    root = Path(folder)
    views = load_views(root)
    try:
        diagram = find_blocks(root)
    except (BlocksError, OSError) as exc:
        raise ProjectError(f"{exc} No trace matrix was made.") from exc
    directory = Path(config) if config is not None else root / "config"
    try:
        known = load_requirements(directory)
    except RequirementsError as exc:
        raise ProjectError(f"{exc} No trace matrix was made.") from exc
    return trace_of(root, views, known, diagram)


def write_trace(trace: Trace, path: str | Path) -> Path:
    """Write the matrix to `path`: `.ods` (one sheet *Trace matrix*), `.tsv`, `.csv` or
    `.json`."""
    p = Path(path)
    suffix = p.suffix.lower()
    if suffix not in SUFFIXES:
        raise ProjectError(f"{p.name}: write the trace matrix to a .ods, .tsv, .csv or .json file.")
    p.parent.mkdir(parents=True, exist_ok=True)
    if suffix == ".ods":
        atomic_write_bytes(p, trace.ods(), backup=False)
    elif suffix == ".json":
        atomic_write(p, trace.json(), backup=False)
    else:
        atomic_write(p, trace.delimited("\t" if suffix == ".tsv" else ","), backup=False)
    return p


__all__ = [
    "NOT_BUILT",
    "NOT_CHECKED",
    "NOT_TRACED",
    "NO_INTERFACE",
    "NO_MODEL",
    "TRACE_COLUMNS",
    "UNKNOWN",
    "Builder",
    "Trace",
    "TraceRow",
    "checked",
    "diagram_rows",
    "harness_rows",
    "item_text",
    "read_trace",
    "title_of",
    "trace_of",
    "write_trace",
]
