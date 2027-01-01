# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The status table of the harnesses of a folder (`harness-design-studio drc --project DIR`):
which harnesses are ready for a review or a delivery (roadmap R18).

Each `.yml` file of the folder (not of its subfolders) is one row. It is read through
`hds.adapter` with its sidecar and the config folder: the one given, else `config/` in the
folder when it exists (as the Workbench finds it next to a harness, D7), else none. A row gives

- `Harness` (the file name), `Kind` (sidecar `harness.kind`) and `Revision` (the last entry of the
  WireViz `metadata.revisions`, the one that the drawing shows);
- `Errors`, `Warnings`: the open findings of the rule report (`hds.drc.run_drc`); the warnings
  add the inline connectors of the harness whose pair does not match (`inline-pair`,
  `hds.inline`, roadmap R31: a project check, listed under the table, not a blocker) and the
  links of the block diagram of the folder that this harness builds without a wire for a line
  of their interface type (`link-line-missing`, `hds.block_verify`, roadmap R71: listed under
  the table, not a blocker; the redundant pairs of the block diagram that share a harness or
  a box connector, `redundant-shared` of `hds.block_verify`, roadmap R72, are listed under the
  table too); `Not checked`:
  the rules of the tool that did not run for missing values (the analyses outside the tool, which
  every harness lists, are not counted);
- `Blockers`: the open blockers of the release check (`hds.drc.release_check`);
- `Mass [g]`: the mass of the harness from its parts (`hds.budget`, roadmap R21): the total of
  its mass lines, `at least ...` with the count of the lines without a mass, or `to fill in`
  when no line has one (nothing is invented);
- `Outputs`: the provenance check of `export --check` (`hds.provenance.check_outputs`) on the
  provenance file `<stem>.provenance.json` in the outputs folder (default: the folder of the
  last export of each harness, next to it or in a subfolder such as `out/`, HF3-19):
  `current`, `stale` (an input or a version changed), `modified` (an output was
  changed after the export), `missing` (an output is gone), `check failed` (the plan check of the
  export failed), `not exported` (no provenance file) or `unreadable`;
- `Test results`: how far testing got (`hds.ods.plan_results`, roadmap R49): the written
  *Result* cells of the *Test* sheet of the filled-in plan `<stem>.ods` in the outputs folder,
  `12 of 40 written: "PASS" 12` (each distinct text, HF3-06); `(plan of rev A)` for the plan of
  another revision (HF3-18); `not exported` (no plan), `plan changed since export` (the tests of the
  harness are no longer those of the plan), `no tests` or `cannot be read`. The tool counts what
  the person wrote and does not judge pass or fail, unless the team gives its own words in
  `plan.json` `result_words` (roadmap R143): then `6 passed, 1 failed, 1 other ("TBD" 1), 2 not
  written of 10` by the first word of each result, and the JSON gets `passed`, `failed`,
  `other` and `not_written`;
- one column per own field of the harnesses (`harness_fields` of `config/types.json`, roadmap
  R74: `Serial number`, `Test house` ...): the value of the sidecar `harness.fields`, as typed
  (`to fill in` in the `.ods` when the kind of the harness has the field and no value is given;
  empty when its kind does not have it). JSON: `fields` of each harness;
- `Note`: why the outputs are not current, or why the harness cannot be read; and the warning
  of the export that the harness changed since its latest change version was exported and the
  change register has no new row, while it stands: the outputs stay `current` (an export
  again does not clear it, a new row does), the note says it and the summary counts them
  (`Outputs: 13 current (1 with no new change row)`, HF8-18);
- `Sub-Version`: the version of the latest row of the change register of the harness (sidecar
  `changes`, Design > Change register…), `-` for a harness without a register (HF7-22). It is the
  last column, so that the columns before it keep their places for the tools that read them.
  JSON: `sub_version` of each harness (null without a register).

A harness that cannot be read is a row with its problem, and the other harnesses are still
listed. The summary adds the tests written of the project (`Test results: 12 of 40 rows filled
in, in 2 of 14 plans`, with the plans that are not counted) and its mass: the total of the
harnesses, marked incomplete while a line has no mass or a harness cannot be read.

The table is a derived, read-only view: nothing is stored, and no file is written next to
the harnesses. It is printed as text or JSON, or written as `.ods`, `.csv` or `.tsv`."""

from __future__ import annotations

import csv
import io
import json
from collections.abc import Callable, MutableMapping, Sequence
from dataclasses import dataclass, field, replace
from decimal import Decimal
from pathlib import Path
from typing import Any, Protocol

from hds.adapter import HarnessView, load_harness
from hds.budget import harness_budget, mass_text, number_text
from hds.drc import Blocker, DrcReport, folder_run, release_check, run_drc
from hds.files import atomic_write, atomic_write_bytes
from hds.inline import PairFinding, inline_pairs
from hds.odf_read import reading_once
from hds.ods import (
    TO_FILL,
    PlanResults,
    Sheet,
    outputs_folder,
    plan_path,
    plan_results,
    results_summary,
    table_sheet,
    tables_ods,
    written_results,
)
from hds.provenance import (
    OLD_OUTPUT,
    SUFFIX,
    InputFile,
    OutputCheck,
    check_outputs,
    file_label,
    provenance_path,
    read_quietly,
    register_not_moved,
    view_inputs,
)
from hds.vocabulary import HarnessField, field_text

FORMAT = "hds-project-status"
FORMAT_VERSION = 1
COLUMNS = (
    "Harness",
    "Kind",
    "Revision",
    "Errors",
    "Warnings",
    "Not checked",
    "Blockers",
    "Mass [g]",
    "Outputs",
    "Test results",
    "Note",
    "Sub-Version",
)
NOTE_AT = COLUMNS.index("Note")  # the own fields of the harnesses go before Note (R74)
NO_REGISTER = "-"  # the Sub-Version of a harness without a change register (HF7-22)
# current outputs while the export warns that the change register has no new row (HF8-18)
NO_NEW_ROW = "no new change row"
WIDTHS = (40.0, 14.0, 18.0, 16.0, 18.0, 20.0, 18.0, 44.0, 24.0, 44.0, 90.0, 24.0)  # mm, in .ods
FIELD_WIDTH = 36.0  # mm: the column of an own field of the harnesses (R74)
SUFFIXES = (".ods", ".csv", ".tsv")
CONFIG_FOLDER = "config"  # the config folder of a project: next to its harnesses


class DiagramFinding(Protocol):
    """A warning of the block diagram against the harnesses (`hds.block_verify.Finding`)."""

    def text(self) -> str: ...

    def to_dict(self) -> dict[str, str]: ...


class ProjectError(ValueError):
    """The folder (or the config or outputs folder) does not exist, holds no harness, or the
    table cannot be written."""


# The output states, in the order a person must act on them.
NOT_EXPORTED, UNREADABLE, MODIFIED, MISSING, STALE, FAILED, CURRENT = (
    "not exported",
    "unreadable",
    "modified",
    "missing",
    "stale",
    "check failed",
    "current",
)


@dataclass(frozen=True)
class HarnessStatus:
    """One row. `problem` is set (and the counts are None) for a harness that cannot be read."""

    file: str
    kind: str | None = None
    revision: str | None = None
    sub_version: str | None = None  # the latest row of the change register (HF7-22)
    errors: int | None = None
    warnings: int | None = None
    not_checked: int | None = None
    blockers: tuple[Blocker, ...] = ()
    mass_g: Decimal = Decimal(0)  # the total of the mass lines that have a mass
    mass_missing: int = 0  # the mass lines without a mass
    outputs: str = ""
    notes: tuple[str, ...] = ()
    tests: PlanResults | None = None  # the written results of the plan (R49)
    problem: str | None = None
    register_note: str = ""  # the "no new row" warning of the export, while it stands (HF8-18)
    # the own fields of the harness (R74): (name, value as typed), and the names its kind has
    fields: tuple[tuple[str, str | int | float], ...] = ()
    has_fields: tuple[str, ...] = ()

    @property
    def ready(self) -> bool:
        """No open release blocker, and the harness can be read."""
        return self.problem is None and not self.blockers

    @property
    def ok(self) -> bool:
        """No open error, and the harness can be read."""
        return self.problem is None and not self.errors

    def note(self) -> str:
        if self.problem is not None:
            return f"cannot be read: {self.problem}"
        tests = (self.tests.note,) if self.tests is not None and self.tests.note else ()
        return "; ".join((*self.notes, *tests))

    def cells(self) -> tuple[str, ...]:
        def n(v: int | None) -> str:
            return "" if v is None else str(v)

        read = self.problem is None
        return (
            self.file,
            self.kind or "",
            self.revision or "",
            n(self.errors),
            n(self.warnings),
            n(self.not_checked),
            str(len(self.blockers)) if read else "",
            mass_text(self.mass_g, self.mass_missing) if read else "",
            self.outputs,
            self.tests.text() if self.tests is not None else "",
            self.note(),
            (self.sub_version or NO_REGISTER) if read else "",
        )

    def field_cells(self, defs: Sequence[HarnessField]) -> tuple[str, ...]:
        """The values of the own fields `defs` as cells ("" for no value). A number shows without
        its unit: the column heading names it (`Mass measured [g]` over `412.5`, R130)."""
        got = dict(self.fields)
        return tuple(field_text(got.get(f.name)) for f in defs)

    def row(self, defs: Sequence[HarnessField]) -> tuple[str, ...]:
        """The cells of the row with the columns of the own fields `defs` before *Note*."""
        cells = self.cells()
        return (*cells[:NOTE_AT], *self.field_cells(defs), *cells[NOTE_AT:])

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"file": self.file, "kind": self.kind, "revision": self.revision}
        if self.problem is not None:
            return {**out, "ready": False, "problem": self.problem}
        return {
            **out,
            "ready": self.ready,
            "counts": {
                "errors": self.errors,
                "warnings": self.warnings,
                "not_checked": self.not_checked,
                "blockers": len(self.blockers),
            },
            "blockers": [b.to_dict() for b in self.blockers],
            "mass": _mass_dict(self.mass_g, self.mass_missing),
            "outputs": {"status": self.outputs, "notes": list(self.notes)},
            **({"tests": self.tests.to_dict()} if self.tests is not None else {}),
            **({"fields": dict(self.fields)} if self.fields else {}),
            "sub_version": self.sub_version,
        }


def _mass_dict(total: Decimal, missing: int) -> dict[str, Any]:
    """The mass for JSON: `mass_g` as exact decimal text, `complete`, `lines_without_mass`."""
    return {"mass_g": number_text(total), "complete": not missing, "lines_without_mass": missing}


@dataclass(frozen=True)
class ProjectStatus:
    folder: Path
    config: Path | None  # the config folder that was used
    outputs: Path  # the folder of the provenance files
    rows: tuple[HarnessStatus, ...] = field(default_factory=tuple)
    # the inline connectors whose pair does not match (warnings `inline-pair`, R31)
    inline: tuple[PairFinding, ...] = ()
    # the links built without a wire for a line of their type (warnings `link-line-missing`, R71)
    lines: tuple[LineFinding, ...] = ()
    # the redundant pairs of the block diagram that share a harness or a box connector
    # (warnings `redundant-shared`, R72; `hds.block_verify.with_redundant` fills it)
    redundant: tuple[DiagramFinding, ...] = ()
    # the own fields of the harnesses (R74): one column each, before Note
    fields: tuple[HarnessField, ...] = ()

    @property
    def columns(self) -> tuple[str, ...]:
        """`COLUMNS` with a column per own field of the harnesses before *Note*."""
        return (*COLUMNS[:NOTE_AT], *(f.label for f in self.fields), *COLUMNS[NOTE_AT:])

    @property
    def widths(self) -> tuple[float, ...]:
        return (*WIDTHS[:NOTE_AT], *(FIELD_WIDTH for _ in self.fields), *WIDTHS[NOTE_AT:])

    @property
    def ready(self) -> bool:
        """Every harness can be read and has no open release blocker (`--release`: code 0)."""
        return all(r.ready for r in self.rows)

    @property
    def ok(self) -> bool:
        """Every harness can be read and has no open error (code 0 without `--release`)."""
        return all(r.ok for r in self.rows)

    def mass(self) -> tuple[Decimal, int, int]:
        """The mass of the project: (the total of the harnesses that can be read, their lines
        without a mass, the harnesses that cannot be read and are not counted)."""
        read = [r for r in self.rows if r.problem is None]
        total = sum((r.mass_g for r in read), Decimal(0))
        return total, sum(r.mass_missing for r in read), len(self.rows) - len(read)

    def mass_line(self) -> str:
        """`Mass: 1234.5 g.`, or the total so far and why it is incomplete."""
        total, missing, unread = self.mass()
        if not missing and not unread:
            return f"Mass: {number_text(total)} g."
        why = []
        if missing:
            why.append(f"{missing} line{'' if missing == 1 else 's'} without a mass")
        if unread:
            why.append(f"{unread} harness{'' if unread == 1 else 'es'} not counted")
        return f"Mass: at least {number_text(total)} g, incomplete ({', '.join(why)})."

    def _mass_json(self) -> dict[str, Any]:
        total, missing, unread = self.mass()
        out = _mass_dict(total, missing)
        out["complete"] = not missing and not unread
        return {**out, "harnesses_not_counted": unread}

    def summary(self) -> str:
        k = len(self.rows)
        bad = [r for r in self.rows if r.problem is not None]
        blocked = [r for r in self.rows if r.problem is None and r.blockers]
        ready = k - len(bad) - len(blocked)
        line = (
            f"{k} harness{'' if k == 1 else 'es'}: {ready} without a blocker, "
            f"{len(blocked)} with blockers"
        )
        if bad:
            line += f", {len(bad)} that cannot be read"
        line += "."
        counts: dict[str, int] = {}
        for r in self.rows:
            if r.problem is None:
                counts[r.outputs] = counts.get(r.outputs, 0) + 1
        order = (CURRENT, STALE, MODIFIED, MISSING, FAILED, NOT_EXPORTED, UNREADABLE)
        parts = [f"{counts[s]} {s}" for s in order if s in counts]
        unmoved = sum(1 for r in self.rows if r.outputs == CURRENT and r.register_note)
        if unmoved and parts and parts[0].endswith(CURRENT):  # current, with the warning (HF8-18)
            parts[0] += f" ({unmoved} with {NO_NEW_ROW})"
        if parts:
            line += f" Outputs: {', '.join(parts)}."
        if self.inline:
            n = len(self.inline)
            line += f" {n} inline pair{' does' if n == 1 else 's do'} not match."
        if self.lines:
            n = len(self.lines)
            line += f" {n} link{' misses' if n == 1 else 's miss'} a line."
        if self.redundant:
            n = len(self.redundant)
            word = " shares" if n == 1 else "s share"
            line += f" {n} redundant pair{word} a harness or connector."
        tests = self.tests_line()
        if tests:
            line += f" {tests}."
        return f"{line} {self.mass_line()}"

    def tests_line(self) -> str:
        """`Test results: 12 of 40 rows filled in, in 2 of 14 plans` over the harnesses that can
        be read, with the plans that are not counted (R49); empty when no harness can be read."""
        return results_summary([r.tests for r in self.rows if r.tests is not None])

    def _where(self) -> str:
        config = (
            str(self.config)
            if self.config is not None
            else f"none (no folder {CONFIG_FOLDER}/ in {self.folder}; give --config)"
        )
        return f"config: {config}; outputs: {self.outputs}"

    def to_text(self, release: bool = False) -> str:
        """The table, aligned in columns (`-` for a value that is not given), then the summary.
        With `release`, each open blocker of each harness under the table."""
        at = self.columns.index(COLUMNS[NOTE_AT])  # Note goes under the table
        heads = (*self.columns[:at], *self.columns[at + 1 :])
        table: list[tuple[str, ...]] = [heads]
        notes: list[str] = []
        for r in self.rows:
            cells = r.row(self.fields)
            if r.problem is not None:
                table.append((r.file, *("-" for _ in heads[1:])))
            else:
                table.append(tuple(c or "-" for c in (*cells[:at], *cells[at + 1 :])))
            if cells[at]:
                notes.append(f"  {r.file}: {cells[at]}")
        widths = [max(len(row[i]) for row in table) for i in range(len(heads))]
        lines = [f"Status of the harnesses in {self.folder} ({self._where()})", ""]
        lines += ["  ".join(c.ljust(w) for c, w in zip(row, widths, strict=True)).rstrip()
                  for row in table]  # fmt: skip
        if notes:
            lines += ["", "Notes:", *notes]
        if self.inline:
            lines += ["", "Inline pairs (warnings):", *(f"  {f.text()}" for f in self.inline)]
        if self.lines:
            lines += ["", "Link lines (warnings):", *(f"  {f.text()}" for f in self.lines)]
        if self.redundant:
            lines += ["", "Redundant pairs (warnings):", *(f"  {f.text()}" for f in self.redundant)]
        if release:
            for r in self.rows:
                if r.blockers:
                    lines += ["", f"Blockers of {r.file}:"]
                    lines += [f"  {r.file}: {b.line()}" for b in r.blockers]
        lines += ["", self.summary()]
        return "\n".join(lines) + "\n"

    def to_dict(self) -> dict[str, Any]:
        return {
            "format": FORMAT,
            "format_version": FORMAT_VERSION,
            "folder": self.folder.resolve().name,
            "config": None if self.config is None else file_label(self.config, self.folder),
            "outputs": file_label(self.outputs, self.folder)
            if self.outputs.resolve() != self.folder.resolve()
            else ".",
            "ready": self.ready,
            "ok": self.ok,
            "summary": self.summary(),
            "mass": self._mass_json(),
            "tests": self._tests_json(),
            "harnesses": [r.to_dict() for r in self.rows],
            **({"inline_pairs": [f.data() for f in self.inline]} if self.inline else {}),
            **({"link_lines": [f.data() for f in self.lines]} if self.lines else {}),
            **(
                {"redundant_shared": [f.to_dict() for f in self.redundant]}
                if self.redundant
                else {}
            ),
        }

    def _tests_json(self) -> dict[str, Any]:
        """The tests of the plans that are counted, and how many plans are in each state."""
        found = [r.tests for r in self.rows if r.tests is not None]
        counted = [t for t in found if t.counted]
        states: dict[str, int] = {}
        texts: dict[str, int] = {}
        for t in found:
            states[t.state] = states.get(t.state, 0) + 1
        for t in counted:
            for text, n in t.texts:
                texts[text] = texts.get(text, 0) + n
        out: dict[str, Any] = {
            "written": sum(t.written for t in counted),
            "total": sum(t.total for t in counted),
            "plans": states,
            "results": dict(sorted(texts.items(), key=lambda kv: (-kv[1], kv[0]))),
        }
        if counted and all(t.judged for t in counted):  # by the team's words (R143)
            out["passed"] = sum(t.passed or 0 for t in counted)
            out["failed"] = sum(t.failed or 0 for t in counted)
            out["other"] = sum(t.other for t in counted)
            out["not_written"] = out["total"] - out["written"]
        return out

    def json(self) -> str:
        return json.dumps(self.to_dict(), indent=2, ensure_ascii=False) + "\n"


# ---- reading ------------------------------------------------------------------------------------
def revision_of(view: HarnessView) -> str | None:
    """The last entry of the WireViz `metadata.revisions` (the revision that the drawing shows),
    or None when the metadata gives none."""
    metadata = view.yaml_data.get("metadata")
    revisions = metadata.get("revisions") if isinstance(metadata, dict) else None
    if not isinstance(revisions, dict) or not revisions:
        return None
    key = str(list(revisions)[-1]).strip()
    return key or None


@dataclass(frozen=True)
class OutputState:
    """The state of the outputs of one harness in its outputs folder, the same for `drc
    --project` and `export --project` (HF5-05): `state` (one of the words above), `notes` (why),
    `changed` (the outputs that an export would replace: changed after the export, or the plan
    with written test results) and `filled` (the written test results of the plan). The status
    table adds a note on `filled`; `export --project` says it in its own words.
    `register_note`: the warning of the export that the harness changed since its latest change
    version was exported and the change register has no new row
    (`hds.provenance.register_not_moved`, HF7-01); it stands until the register has a new row,
    also while the outputs are current, and is the last of the `notes` (HF8-18)."""

    state: str
    notes: tuple[str, ...] = ()
    changed: tuple[str, ...] = ()
    filled: int = 0
    register_note: str = ""  # the export's "no new row" warning, which stands (HF8-18)


#: the outputs that every export of a harness writes, the provenance file aside (the names of
#: `hds.export.output_names`; a test keeps them the same)
EXPORT_SUFFIXES = (".svg", ".png", ".html", ".bom.tsv", ".ods", ".drc.txt", ".drc.json")


def checked_outputs(path: Path, inputs_now: Sequence[InputFile]) -> OutputCheck:
    """`hds.provenance.check_outputs`, and the outputs that every export writes
    (`EXPORT_SUFFIXES`) but the provenance file at `path` does not list: `missing` when they
    are gone, `old` when a file of an earlier export is there. 6.45 and older wrote a
    provenance file also after the drawing failed, which then called the harness current
    without its drawing (V645-S-05). ValueError when the file cannot be read."""
    check = check_outputs(path, inputs_now)
    stem = Path(path).name.removesuffix(SUFFIX)
    listed = {*check.current, *check.stale, *check.modified, *check.missing}
    folder = Path(path).parent
    for suffix in EXPORT_SUFFIXES:
        name = f"{stem}{suffix}"
        if name not in listed:
            (check.old if (folder / name).is_file() else check.missing).append(name)
    return check


def output_state(view: HarnessView, folder: Path) -> OutputState:
    """The state of the outputs of `view` in `folder`, from its provenance file. A plan with
    written test results alone is test records, not a changed output: `current`, with a note
    on its results. An input that changed since the export (`stale`: export again) is shown
    before an output changed by hand (`modified`), whose note stays."""
    plan = plan_path(folder, view.name)
    filled = written_results(plan) or 0
    path = provenance_path(folder, view.name)
    if not path.is_file():
        return OutputState(NOT_EXPORTED, (), (plan.name,) if filled else (), filled)
    try:
        check: OutputCheck = checked_outputs(path, view_inputs(view))
    except (OSError, ValueError) as exc:
        return OutputState(UNREADABLE, (" ".join(str(exc).split()),), (), filled)
    notes = [*check.reasons, *check.failed]
    changed = list(check.modified)
    if filled and plan.name not in changed:
        changed.append(plan.name)  # written results are protected also when the bytes match
    by_hand = [f for f in check.modified if not (f == plan.name and filled)]
    if by_hand:
        notes.append(f"modified: {', '.join(by_hand)} (changed after the export)")
    if check.missing:
        notes.append(f"missing: {', '.join(check.missing)}")
    if check.old:  # a label list or a PDF of an earlier export beside the outputs (HF9-06)
        notes.append(f"old: {', '.join(check.old)} ({OLD_OUTPUT})")
    if check.reasons:
        state = STALE
    elif by_hand:
        state = MODIFIED
    elif check.missing:
        state = MISSING
    elif check.stale:
        state = STALE
    elif check.failed:
        state = FAILED
    elif check.old:
        state = STALE
    else:
        state = CURRENT
    register = register_not_moved(read_quietly(path), view) or ""
    if register:
        notes.append(register)
    return OutputState(state, tuple(notes), tuple(changed), filled, register)


def _outputs(view: HarnessView, folder: Path) -> tuple[str, tuple[str, ...], str]:
    """The output state of `view` from its provenance file in `folder`, why, and the "no new
    row" warning of the change register (HF8-18)."""
    found = output_state(view, folder)
    n = found.filled
    held = (f"its plan holds {n} written test result{'' if n == 1 else 's'}",) if n else ()
    return found.state, (*found.notes, *held), found.register_note


@dataclass(frozen=True)
class LineFinding:
    """A link of the block diagram that a harness builds without a wire for a line of its
    interface type (`link-line-missing`, roadmap R71)."""

    harness: str
    interface: str
    missing: tuple[str, ...]
    message: str

    def text(self) -> str:
        return f"{self.harness}: WARNING link-line-missing {self.interface}: {self.message}"

    def data(self) -> dict[str, Any]:
        return {
            "harness": self.harness,
            "interface": self.interface,
            "missing": list(self.missing),
            "message": self.message,
        }


def _row(
    path: Path,
    config: Path | None,
    outputs: Path | None,
    reports: MutableMapping[str, DrcReport] | None = None,
) -> tuple[HarnessStatus, HarnessView | None]:
    """One row; `outputs` None: the outputs folder of the last export of the harness, next to it
    or in a subfolder (`hds.ods.outputs_folder`, HF3-19); `reports` gets the rule report."""
    try:
        view = load_harness(path, None, config)
    except (OSError, ValueError) as exc:
        return HarnessStatus(path.name, problem=" ".join(str(exc).split())), None
    report = run_drc(view)
    if reports is not None:
        reports[path.name] = report
    rc = release_check(view, report)
    place = path.parent
    if outputs is None:
        outputs = outputs_folder(place, view.name)
    state, notes, register = _outputs(view, outputs)
    if outputs.resolve() != place.resolve() and outputs.parent.resolve() == place.resolve():
        notes = (f"outputs in {outputs.name}/ (the folder of the last export)", *notes)
    budget = harness_budget(view)
    tests = plan_results(view, outputs)
    return HarnessStatus(
        file=path.name,
        kind=view.meta.harness.kind,
        revision=revision_of(view),
        sub_version=latest.version if (latest := view.meta.latest_change) else None,
        errors=len(report.errors),
        warnings=len(report.warnings),
        not_checked=sum(r.status == "not_checked" for r in report.rules),
        blockers=tuple(rc.blockers),
        mass_g=budget.total_g,
        mass_missing=budget.missing,
        outputs=state,
        notes=notes,
        register_note=register,
        tests=tests,
        fields=view.meta.harness.fields,
        has_fields=tuple(f.name for f in view.config.types.fields_of_kind(view.meta.harness.kind)),
    ), view


# The links of the block diagram that the harnesses build without a wire for a line of their
# interface type, from the folder, the config folder and the views (R71):
# `hds.block_verify.link_lines`, a layer above.
LinkLines = Callable[[Path, Path | None, Sequence[tuple[str, HarnessView]]], Sequence[LineFinding]]


def read_status(
    folder: str | Path,
    config: str | Path | None = None,
    outputs: str | Path | None = None,
    link_lines: LinkLines | None = None,
    reports: MutableMapping[str, DrcReport] | None = None,
    step: Callable[[int, int], None] | None = None,
    views: MutableMapping[str, HarnessView] | None = None,
) -> ProjectStatus:
    """The status table of the `.yml` files of `folder` (see the module). `config` is the config
    folder (default: `config/` in `folder` when it exists); `outputs` the folder of the provenance
    files (default: `folder`); `link_lines` adds the links that miss a line (R71,
    `hds.block_verify.link_lines`; None: not checked); `reports` gets the rule report of each
    harness that was read, by file name, for a caller that needs them again (the project report:
    the rules run once per harness, PERF-01); `step(k, n)` is called before harness k of n is
    read (the progress of the project report); `views` gets the view of each harness that was
    read, with the config folder, by file name (the project report reads each harness once,
    R204). Reads only. A folder that does not
    exist or holds no `.yml` file, and a `config` or `outputs` folder that does not exist, is a
    `ProjectError`. The rules of all harnesses read the folder once (`folder_run`, SPD-04), and
    each sheet of a plan is parsed once (`reading_once`)."""
    with folder_run(), reading_once():
        return _read_status(folder, config, outputs, link_lines, reports, step, views)


def _read_status(
    folder: str | Path,
    config: str | Path | None,
    outputs: str | Path | None,
    link_lines: LinkLines | None,
    reports: MutableMapping[str, DrcReport] | None,
    step: Callable[[int, int], None] | None,
    views: MutableMapping[str, HarnessView] | None,
) -> ProjectStatus:
    """`read_status` (within `folder_run` and `reading_once`)."""
    root = Path(folder)
    if not root.is_dir():
        raise ProjectError(f"There is no folder {root}.")
    if config is None:
        conf = root / CONFIG_FOLDER if (root / CONFIG_FOLDER).is_dir() else None
    else:
        conf = Path(config)
        if not conf.is_dir():
            raise ProjectError(f"There is no config folder {conf}.")
    out = root if outputs is None else Path(outputs)
    if not out.is_dir():
        raise ProjectError(f"There is no outputs folder {out}.")
    paths = sorted((p for p in root.glob("*.yml") if p.is_file()), key=lambda p: p.name)
    if not paths:
        raise ProjectError(f"There is no .yml file in {root}: give the folder of the harnesses.")
    read = []
    for k, p in enumerate(paths, 1):
        if step is not None:
            step(k, len(paths))
        read.append(_row(p, conf, None if outputs is None else out, reports))
    views_read = [
        (p.name, view) for p, (_, view) in zip(paths, read, strict=True) if view is not None
    ]
    if views is not None:
        views.update(views_read)
    unread = [p.name for p, (_, view) in zip(paths, read, strict=True) if view is None]
    pairs = inline_pairs(views_read, unread)
    lines = tuple(link_lines(root, conf, views_read)) if link_lines is not None else ()
    defs = next((v.config.types.harness_fields for _, v in views_read), ())
    rows = []
    for row, _ in read:
        mine = len(pairs.findings_of(row.file)) + sum(f.harness == row.file for f in lines)
        if mine and row.warnings is not None:
            row = replace(row, warnings=row.warnings + mine)
        rows.append(row)
    return ProjectStatus(root, conf, out, tuple(rows), pairs.findings, lines=lines, fields=defs)


# ---- writing ------------------------------------------------------------------------------------
def _delimited(status: ProjectStatus, delimiter: str) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=delimiter, lineterminator="\n")
    w.writerow(status.columns)
    for r in status.rows:
        w.writerow(r.row(status.fields))
    return buf.getvalue()


def status_sheet(status: ProjectStatus, title: str | None = None) -> Sheet:
    """The sheet *Status*; a kind or revision that is not given reads `to fill in` (rule 5).
    `title` is the page header (default: the title of the table)."""
    rows: list[Sequence[str]] = []
    first = NOTE_AT  # the column of the first own field
    note = list(status.columns).index(COLUMNS[NOTE_AT])
    for r in status.rows:
        cells = list(r.row(status.fields))
        if r.problem is None:
            cells[1] = cells[1] or TO_FILL
            cells[2] = cells[2] or TO_FILL
            for n, f in enumerate(status.fields, start=first):
                if f.name in r.has_fields:  # its kind has the field: a value is wanted
                    cells[n] = cells[n] or TO_FILL
        # a value that is not given reads `-`, as in the text table and the Sub-Version of a
        # harness without a register; a blank Note stays blank (VIS6-17: Sub-Version printed
        # `-` and Mass measured nothing for the same "none")
        rows.append([c or (c if n == note else NO_REGISTER) for n, c in enumerate(cells)])
    if title is None:
        title = status_title(status)
    return table_sheet(title, "Status", status.columns, rows, status.widths)


def status_title(status: ProjectStatus) -> str:
    return f"Status of the harnesses of {status.folder.resolve().name}"


def status_ods(status: ProjectStatus) -> bytes:
    """The `.ods` bytes: one sheet *Status* (`status_sheet`). The same table always gives the
    same bytes."""
    return tables_ods(status_title(status), (status_sheet(status),))


def write_status(status: ProjectStatus, path: str | Path) -> Path:
    """Write the table to `path`: `.ods`, `.csv` (comma) or `.tsv` (tab). Returns the path."""
    p = Path(path)
    suffix = p.suffix.lower()
    if suffix not in SUFFIXES:
        raise ProjectError(f"{p.name}: write a .ods, .csv or .tsv file.")
    p.parent.mkdir(parents=True, exist_ok=True)
    if suffix == ".ods":
        atomic_write_bytes(p, status_ods(status), backup=False)
    else:
        atomic_write(p, _delimited(status, "\t" if suffix == ".tsv" else ","), backup=False)
    return p


__all__ = [
    "COLUMNS",
    "EXPORT_SUFFIXES",
    "checked_outputs",
    "FORMAT",
    "FORMAT_VERSION",
    "HarnessStatus",
    "ProjectError",
    "ProjectStatus",
    "read_status",
    "revision_of",
    "status_ods",
    "status_sheet",
    "write_status",
]
