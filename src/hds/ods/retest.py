# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Which tests to repeat after a change (roadmap R168): the test rows of a filled-in plan against
the tests of the harness now.

    found = read_retest(view, plan)   # -> Retest: 3 new, 2 changed, 1 gone, 12 unchanged tests
    write_retest(found, path)         # -> W101.retest-2026-12-25.ods

After a rework the bench must know which tests to repeat. The status says `plan changed since
export`; this module says which tests. A test is a row of the sheet *Test* whose *Expected* is
`continuity` or `isolation` (`hds.ods.results`). Its row number (*Test*) and its net name (*Net*)
are places in the list and change when a net is added before it, so a test is known by its ends:

- a **continuity** test by its two pins (*From* and *To*, in either order). It is **changed**
  when it runs through other wires (*Wires*).
- an **isolation** test by the first pin of its net (*From*). It is measured between the pins of
  its net and the pins of all other nets, so it is **changed** when the pins of its net changed,
  or when the pins of the other nets changed (a wire moved to a pin that was free, a net added or
  gone). The pins of each net are read from the rows of the sheet (the *From* and *To* of its
  continuity rows and the *From* of its isolation row).

A test whose only change is its *Signal* (a signal renamed, roadmap R179) is **renamed, same
pins** (CHKG-03): the bench measures the same pins against the same value, so it is listed with
the old and the new name and counted apart, not as a test to repeat.

A test of the harness that the plan does not have is **new**; a test of the plan that the harness
no longer has is **gone** (with the result written for it); the others are **unchanged**, with
the result written before the change. A test typed in several rows (a retest after rework)
counts with the result written lowest in the sheet, as `hds.ods.results` counts it.

Nothing is carried over (decision D2, rule 5): the tool does not judge which results a rework
disturbed. The list says which tests are new or changed, and that the results of the unchanged
ones were measured before the change; the team decides. The plan and the harness are only read;
the list is a new file (`<stem>.retest-<date>.ods`, never written over the plan).

For a whole project (roadmap R180), `read_project_retest(folder)` makes the comparison for each
harness of the folder that has a filled-in plan, against the plan of its last export, and lists
every harness, also those without a plan with results and those whose plan is up to date, so
that the list is visibly complete: a harness that mates a reworked box connector is not
forgotten. A harness whose filled-in plan is kept under another name (`W104-filled.ods`: its
*Provenance* names the harness) is named with that plan and counted apart, never as a harness
without a plan (CHKG-06); it is not compared, as the team says which plan holds its results.
`plan --retest --project DIR` prints it, and the project report has it as the sheet *Retest*."""

from __future__ import annotations

import datetime as _dt
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from hds.adapter import HarnessView
from hds.odf_read import OdsError, ods_rows
from hds.ods.layout53 import PLAN_LINE
from hds.ods.odf import Sheet
from hds.ods.plan import CONTINUITY, ISOLATION, PROVENANCE, TEST, TEST_HEAD, TEST_WIDTHS
from hds.ods.results import (
    CHECKED_HEAD,
    COVER,
    EXPECTED,
    TESTS,
    TOOL_HEAD,
    _harness_revision,
    _plan_revision,
    _Row,
    _sheet_rows,
    expected_rows,
    harness_changed_since,
    outputs_folder,
    plan_path,
    written_results,
)
from hds.ods.table import table_sheet, tables_ods
from hds.pin_rows import natural_key

NEW, CHANGED, GONE, UNCHANGED = "new", "changed", "gone", "unchanged"
RENAMED = "renamed"  # only the signal name changed: the same pins, not to repeat (CHKG-03)
KINDS = (NEW, CHANGED, GONE, UNCHANGED)  # counted always; RENAMED is counted when there is one
TO_REPEAT = (NEW, CHANGED)
DIFFERENT = (NEW, CHANGED, RENAMED, GONE)  # the plan and the harness differ
SAME_PINS = "same pins"  # the note of a renamed test
NBSP = "\u00a0"  # between the + or - of a pin change and its pin (VIS8-05)
# the places of the tool cells (TOOL_HEAD: Test, Net, Wires, From, To, Signal, Expected)
NUMBER, NET, WIRES, FROM, TO, SIGNAL = (TOOL_HEAD.index(h) for h in TOOL_HEAD[:6])

RETEST_SHEET = "Retest"
OTHER_SHEET = "Unchanged and gone"
NOTES_SHEET = "Notes"
CHANGE_HEAD = "Change"
BEFORE_HEAD = "Result before the change"
STATE_HEAD = "State"
# the new and changed tests in the layout of the sheet Test (Result and Checked by empty), then
# what changed and the result written before the change (a changed test only)
RETEST_HEAD = (*TEST_HEAD, CHANGE_HEAD, BEFORE_HEAD)
RETEST_WIDTHS = (*TEST_WIDTHS, 60, 36)
# the gone and the unchanged tests as the plan has them, with the result written for them
# before the change, under headings that say so: "Result" and "Checked by" are the fields to
# fill in of the sheet Retest (VIS8-06); State is wide enough for "renamed, same pins: signal
# GND to SIG_GND" on two lines
CHECKED_BEFORE_HEAD = f"{CHECKED_HEAD} (before)"
OTHER_HEAD = (*TOOL_HEAD, STATE_HEAD, BEFORE_HEAD, CHECKED_BEFORE_HEAD)
OTHER_WIDTHS = (*TEST_WIDTHS[: len(TOOL_HEAD)], 45, 36, 30)
NOTES_HEAD = ("Item", "Value")
NOTES_WIDTHS = (50, 200)
SUFFIX = ".retest"  # W101.retest-2026-12-25.ods
HARNESS_FILE = "Harness file"  # the row of the sheet Provenance that names the harness file
NOTHING_CARRIED = (
    "Nothing is carried over. The results of the unchanged tests were measured before the "
    "change: whether the rework disturbed them is for the team to decide."
)
ISOLATION_NOTE = (
    "An isolation test is changed when the pins of its net or the pins of the other nets "
    "changed: it is measured between them."
)


@dataclass(frozen=True)
class RetestRow:
    """One test: `change` (NEW, CHANGED, RENAMED, GONE or UNCHANGED); `tool` its tool cells
    (*Test* to *Expected*) as the harness has them now, as the plan has them for GONE; `why` what
    changed (CHANGED, RENAMED); `result` and `checked` what the plan holds for it (written
    before the change)."""

    change: str
    tool: tuple[str, ...]
    why: str = ""
    result: str = ""
    checked: str = ""

    @property
    def expected(self) -> str:
        return self.tool[EXPECTED]

    def text(self) -> str:
        """`changed  1  N1  J1.1 to J2.1  continuity: wires W1:1 to W1:2`, one line."""
        t = self.tool
        far = f" to {t[TO]}" if t[TO] else ""
        line = f"{self.change:<9} {t[NUMBER]:>3}  {t[NET]:<4} {t[FROM]}{far}  {t[EXPECTED]}"
        if self.why:
            line += f": {self.why}"
        if self.change == RENAMED:
            line += f" ({SAME_PINS}, not to repeat)"
        if self.result and self.change in (GONE, UNCHANGED, RENAMED):
            line += f' (result before: "{" ".join(self.result.split())}")'
        return line


@dataclass(frozen=True)
class Retest:
    """The tests of the harness `harness` against the plan `plan` (see the module)."""

    harness: str
    plan: Path
    rows: tuple[RetestRow, ...]
    notes: tuple[str, ...] = ()

    def of(self, *kinds: str) -> list[RetestRow]:
        return [r for r in self.rows if r.change in kinds]

    def count(self, kind: str) -> int:
        return sum(r.change == kind for r in self.rows)

    @property
    def to_repeat(self) -> int:
        """The new and the changed tests."""
        return len(self.of(*TO_REPEAT))

    @property
    def different(self) -> bool:
        """True when a test is new, changed, renamed or gone."""
        return bool(self.of(*DIFFERENT))

    def counts_text(self) -> str:
        """`3 new, 2 changed, 1 gone, 12 unchanged tests`; `0 new, 0 changed, 4 renamed, 0 gone,
        8 unchanged tests` when a test is renamed (CHKG-03)."""
        kinds = (NEW, CHANGED, RENAMED, GONE, UNCHANGED) if self.count(RENAMED) else KINDS
        return ", ".join(f"{self.count(k)} {k}" for k in kinds) + " tests"

    def lines(self) -> list[str]:
        """The counts, then one line per new, changed, renamed and gone test, then the notes."""
        out = [f"retest: {self.counts_text()}"]
        out += [f"  {r.text()}" for r in self.of(NEW, CHANGED, RENAMED, GONE)]
        out += [f"note: {n}" for n in self.notes]
        return out

    def sheets(self, title: str) -> tuple[Sheet, ...]:
        """*Retest* (the new and changed tests to repeat, Result and Checked by empty),
        *Unchanged and gone* (with the results written before) and *Notes*."""
        repeat = [
            (*r.tool, "", "", r.change + (f": {r.why}" if r.why else ""), r.result)
            for r in self.of(*TO_REPEAT)
        ]
        other = [
            (*r.tool, _state(r), r.result, r.checked)
            for r in [*self.of(RENAMED), *self.of(GONE), *self.of(UNCHANGED)]
        ]
        notes = [
            ("Harness", self.harness),
            ("Plan compared", self.plan.name),
            ("Tests", self.counts_text()),
            *(("Note", n) for n in self.notes),
        ]
        return (
            table_sheet(title, RETEST_SHEET, RETEST_HEAD, repeat, RETEST_WIDTHS),
            table_sheet(title, OTHER_SHEET, OTHER_HEAD, other, OTHER_WIDTHS),
            table_sheet(title, NOTES_SHEET, NOTES_HEAD, notes, NOTES_WIDTHS),
        )


def _state(row: RetestRow) -> str:
    """The *State* cell of the sheet *Unchanged and gone*: `renamed, same pins: signal GND to
    SIG_GND` for a renamed test, else its change."""
    return f"{RENAMED}, {SAME_PINS}: {row.why}" if row.change == RENAMED else row.change


def _key(tool: tuple[str, ...]) -> tuple[str, ...]:
    """What a test is, whatever its row number and net name (see the module)."""
    if tool[EXPECTED] == ISOLATION:
        return (ISOLATION, tool[FROM])
    return (CONTINUITY, *sorted((tool[FROM], tool[TO]), key=natural_key))


def _net_pins(tools: Sequence[tuple[str, ...]]) -> dict[str, frozenset[str]]:
    """The pins of each net, as the test rows name them."""
    out: dict[str, set[str]] = {}
    for t in tools:
        pins = out.setdefault(t[NET], set())
        pins.add(t[FROM])
        if t[EXPECTED] == CONTINUITY:
            pins.add(t[TO])
    return {net: frozenset(p - {""}) for net, p in out.items()}


def _pins_change(before: frozenset[str], now: frozenset[str]) -> str:
    """`+ J1.4, - J1.3`: the pins that came and went; a no-break space after the sign keeps it
    with its pin where a line wraps, in the sheet and in the window (VIS8-05)."""
    came = [f"+{NBSP}{p}" for p in sorted(now - before, key=natural_key)]
    went = [f"-{NBSP}{p}" for p in sorted(before - now, key=natural_key)]
    return ", ".join(came + went)


class _Side:
    """The tests of one side (the plan or the harness now) and the pins of their nets."""

    def __init__(self, tools: Sequence[tuple[str, ...]]) -> None:
        self.tests = [t for t in tools if t[EXPECTED] in TESTS]
        self.pins = _net_pins(self.tests)
        self.all_pins = frozenset(p for pins in self.pins.values() for p in pins)

    def own(self, tool: tuple[str, ...]) -> frozenset[str]:
        return self.pins.get(tool[NET], frozenset())

    def others(self, tool: tuple[str, ...]) -> frozenset[str]:
        return self.all_pins - self.own(tool)


def _why(old: tuple[str, ...], new: tuple[str, ...], before: _Side, now: _Side) -> str:
    """What changed between the plan's row `old` and the row of the harness now `new` of the
    same test; empty: nothing."""
    out = []
    if new[EXPECTED] == ISOLATION:
        own = _pins_change(before.own(old), now.own(new))
        if own:
            out.append(f"pins of the net {own}")
        others = _pins_change(before.others(old), now.others(new))
        if others:
            out.append(f"pins of the other nets {others}")
    elif old[WIRES] != new[WIRES]:
        out.append(f"wires {old[WIRES] or '-'} to {new[WIRES] or '-'}")
    if signal := _signal_change(old, new):
        out.append(signal)
    return "; ".join(out)


def compare(plan_rows: Sequence[_Row], now: Sequence[tuple[str, ...]]) -> tuple[RetestRow, ...]:
    """The tests of the harness now (`now`: the tool cells of the rows of its sheet *Test*,
    `expected_rows`) against the rows of the filled-in plan: new, changed and unchanged in the
    order of the harness, then gone in the order of the plan."""
    ordered = sorted((r for r in plan_rows if r.tool[EXPECTED] in TESTS), key=lambda r: r.number)
    before = _Side([r.tool for r in ordered])
    current = _Side(list(dict.fromkeys(now)))
    planned: dict[tuple[str, ...], _Row] = {}
    written: dict[tuple[str, ...], _Row] = {}
    for r in ordered:
        planned.setdefault(_key(r.tool), r)
        if r.result:  # the result written lowest in the sheet counts (a retest)
            written[_key(r.tool)] = r
    out: list[RetestRow] = []
    seen: set[tuple[str, ...]] = set()
    for tool in current.tests:
        key = _key(tool)
        if key in seen:
            continue
        seen.add(key)
        old = planned.get(key)
        if old is None:
            out.append(RetestRow(NEW, tool))
            continue
        got = written.get(key, old)
        why = _why(old.tool, tool, before, current)
        if not why:
            change = UNCHANGED
        elif why == _signal_change(old.tool, tool):  # the same pins, only another name
            change = RENAMED
        else:
            change = CHANGED
        out.append(RetestRow(change, tool, why, got.result, got.checked))
    for key, old in planned.items():
        if key not in seen:
            got = written.get(key, old)
            out.append(RetestRow(GONE, old.tool, "", got.result, got.checked))
    return tuple(out)


def _signal_change(old: tuple[str, ...], new: tuple[str, ...]) -> str:
    """`signal GND to SIG_GND` when the signal of the two rows differs, else empty."""
    if old[SIGNAL] == new[SIGNAL]:
        return ""
    return f"signal {old[SIGNAL] or '-'} to {new[SIGNAL] or '-'}"


def repeat_counts(plan_rows: Sequence[_Row], view: HarnessView) -> tuple[int, int, int, int]:
    """The new, changed, gone and renamed tests of the harness against the rows of its plan, for
    the status of a changed plan (`hds.ods.results`)."""
    rows = compare(plan_rows, expected_rows(view))
    return tuple(sum(r.change == k for r in rows) for k in (NEW, CHANGED, GONE, RENAMED))  # type: ignore[return-value]


def kept_copies(folder: str | Path, stem: str) -> list[Path]:
    """The copies of filled-in plans that a replace kept (`<stem>.results-<date>.ods`,
    `hds.ods.results.copy_name`) in `folder`, the newest last."""
    try:
        found = list(Path(folder).glob(f"{stem}.results-*.ods"))
    except OSError:
        return []
    return sorted(found, key=lambda p: (p.stat().st_mtime_ns, p.name))


def default_plan(view: HarnessView, folder: str | Path) -> tuple[Path, str]:
    """The filled-in plan to compare the harness with, and a note when it is not the plan of the
    outputs folder: the plan `<stem>.ods` of the folder of the last export of the project
    `folder` (`outputs_folder`) when it holds a written result; else, when an export replaced
    it and kept the old one, the newest kept copy (`<stem>.results-<date>.ods`); else the plan,
    with a note that names a filled-in plan of the harness under another name (CHKG-06)."""
    plan, note = _default_plan(view.name, folder)
    if not note and not written_results(plan):
        harness = view.path.name if view.path is not None else f"{view.name}.yml"
        note = OtherPlans(folder).note(harness, plan)
    return plan, note


def _default_plan(stem: str, folder: str | Path) -> tuple[Path, str]:
    """`default_plan` of the harness `stem` (its file name without `.yml`)."""
    out = outputs_folder(folder, stem)
    plan = plan_path(out, stem)
    if written_results(plan):
        return plan, ""
    copies = kept_copies(out, stem)
    if copies:
        where = f"{plan.name} holds no result" if plan.is_file() else f"no {plan.name}"
        return copies[-1], f"{where}; compared with {copies[-1].name}, the plan the export kept"
    return plan, ""


def with_filled_plan(folder: str | Path, stems: Sequence[str]) -> list[str]:
    """The harnesses `stems` of the project `folder` whose plan of the last export (or the copy
    an export kept) holds a written result: after a signal rename their tests are renamed, not
    changed (CHKG-03), for the Rename signal window to name them."""
    return [s for s in stems if written_results(_default_plan(s, folder)[0])]


def read_retest(view: HarnessView, plan: str | Path, outputs: str | Path | None = None) -> Retest:
    """The tests of `view` against the filled-in plan `plan` (see the module). `outputs`: the
    folder of the export that wrote the plan, to say when the harness changed after it although
    its tests are the same (default: the folder of the plan). Raises OSError or OdsError when
    the plan cannot be read."""
    path = Path(plan)
    if not path.is_file():
        raise OdsError(f"{path.name}: no such plan; export the harness first.")
    other = _other_harness(path, view.name)
    if other is not None:  # CHKF-06
        raise OdsError(
            f"{path.name} is the plan of {other}, not of {view.name}: its results are not those "
            f"of {view.name}. Choose the filled-in plan of {view.name}."
        )
    rows = compare(_sheet_rows(path), expected_rows(view))
    notes = []
    planned, now = _plan_revision(path), _harness_revision(view)
    if planned is not None and planned != now:
        notes.append(
            f"{path.name} is the plan of {f'revision {planned}' if planned else 'no revision'}, "
            f"the harness is now {f'revision {now}' if now else 'without a revision'}"
        )
    folder = Path(outputs) if outputs is not None else path.parent
    same = not any(r.change in DIFFERENT for r in rows)
    if same and path == plan_path(folder, view.name) and harness_changed_since(view, folder):
        notes.append(
            "the tests are the same, but the harness changed after the export that wrote the "
            "plan (a part, a length or a sidecar value)"
        )
    if not any(r.change == GONE or r.result for r in rows):
        notes.append(f"{path.name} holds no written result in its sheet {TEST}")
    notes += [ISOLATION_NOTE, NOTHING_CARRIED]
    return Retest(view.name, path, rows, tuple(notes))


def plan_harness(path: Path) -> str | None:
    """The harness that the plan `path` is of: the stem of the *Harness file* row of its sheet
    *Provenance* (`W001.yml` -> `W001`); else, for a plan without it, the name of the line
    `<name> Harness Plan` of its *Cover*; None when the plan has neither: then it is not compared
    (CHKF-06: the plan of W002, picked by mistake for W001, passed as 0 changed with the results
    of W002). The Cover line is only the fallback, because a team may write its own line there
    (`plan.json` `cover_plan_line`, such as `FS-EGSE-{harness} Harness Plan`)."""
    return _provenance_harness(path) or _cover_harness(path)


def _provenance_harness(path: Path) -> str | None:
    """The stem of the harness file that the *Provenance* of the plan names, or None."""
    try:
        for _, cells in ods_rows(path, PROVENANCE):
            if len(cells) > 1 and cells[0].strip() == HARNESS_FILE and cells[1].strip():
                return Path(cells[1].strip().replace("\\", "/")).stem or None
    except (OSError, OdsError):
        return None
    return None


def _cover_harness(path: Path) -> str | None:
    """The name of the line `<name> Harness Plan` of the *Cover* of the plan, or None."""
    head, _, tail = PLAN_LINE.partition("{name}")
    try:
        for _, cells in ods_rows(path, COVER):
            for cell in cells:
                text = cell.strip()
                if text.startswith(head) and text.endswith(tail) and len(text) > len(tail):
                    return text[len(head) : len(text) - len(tail)].strip() or None
    except (OSError, OdsError):
        return None
    return None


def _other_harness(path: Path, name: str) -> str | None:
    """The harness that the plan `path` is of when it is not the harness `name`, else None. A
    plan known only by its Cover line is of `name` when the line holds `name` as a word (a
    team's own line, `FS-EGSE-W204 Harness Plan`, holds the harness name among its own words)."""
    stem = _provenance_harness(path)
    if stem is not None:
        return None if stem.casefold() == name.casefold() else stem
    other = _cover_harness(path)
    if other is None or _holds_word(other, name):
        return None
    return other


def retest_name(plan: str | Path, stem: str, day: _dt.date | None = None) -> Path:
    """`W101.retest-2026-12-25.ods` next to the plan (`-2`, `-3`, ... when one of that day exists
    already): a list is never written over another one."""
    folder = Path(plan).parent
    stamp = (day or _dt.date.today()).isoformat()
    out = folder / f"{stem}{SUFFIX}-{stamp}.ods"
    k = 2
    while out.exists():
        out = folder / f"{stem}{SUFFIX}-{stamp}-{k}.ods"
        k += 1
    return out


def write_retest(found: Retest, path: str | Path) -> Path:
    """Write the retest list as `.ods` at `path` (never over the plan it compares)."""
    from hds.files import atomic_write_bytes

    p = Path(path)
    if p.resolve() == found.plan.resolve():
        raise ValueError(f"{p.name} is the plan that is compared; choose another file.")
    title = f"Retest list of {found.harness}"
    atomic_write_bytes(p, tables_ods(title, found.sheets(title)), backup=False)
    return p


# ---- the whole project (roadmap R180) -----------------------------------------------------------
CONFIG_FOLDER = "config"  # the config folder of a project: next to its harnesses
COMPARED, NO_PLAN, UNREADABLE = "compared", "no plan with results", "cannot be read"
OTHER_NAME = "plan with results under another name"  # CHKG-06: named, not compared
UP_TO_DATE = "plan up to date"
RENAMED_ONLY = "signals renamed, same pins"  # CHKG-03: nothing to repeat
PROJECT_SHEET = "Retest"
PROJECT_HEAD = (
    "Harness", "State", "To repeat", "New", "Changed", "Renamed", "Gone", "Unchanged",
    "Plan read", "Note",
)  # fmt: skip
PROJECT_WIDTHS = (34.0, 70.0, 18.0, 14.0, 18.0, 18.0, 14.0, 20.0, 60.0, 150.0)
_PROJECT_KINDS = (NEW, CHANGED, RENAMED, GONE, UNCHANGED)  # the count columns of the sheet
# the notes of every list, said once for the project and not on each row
_GENERAL = (ISOLATION_NOTE, NOTHING_CARRIED)


@dataclass(frozen=True)
class HarnessRetest:
    """The retest of one harness of a project: `state` COMPARED (`found` holds the tests), NO_PLAN
    (no plan, or a plan without a written result: there is nothing to repeat, the plan is still
    to be tested), OTHER_NAME (no plan of the last export with results, but a plan of the
    harness with results under another name: `note` names it, CHKG-06) or UNREADABLE (the
    harness or its plan; `note` says why). `plan`: the plan that was read or looked for; `note`:
    which plan was compared, or why there is none."""

    file: str
    state: str
    found: Retest | None = None
    plan: Path | None = None
    note: str = ""

    @property
    def to_repeat(self) -> int:
        return self.found.to_repeat if self.found is not None else 0

    @property
    def changed(self) -> bool:
        """True when the plan and the harness differ in a test to repeat or gone: a test is new,
        changed or gone."""
        return self.found is not None and bool(self.found.of(NEW, CHANGED, GONE))

    @property
    def renamed_only(self) -> bool:
        """True when only signal names changed: the tests are the same pins (CHKG-03)."""
        return self.found is not None and not self.changed and bool(self.found.of(RENAMED))

    def state_text(self) -> str:
        """`1 new, 3 changed, 1 gone, 22 unchanged tests`, `plan up to date (22 unchanged
        tests)`, `signals renamed, same pins (4 renamed, 18 unchanged tests)`, `no plan with
        results`, `plan with results under another name` or `cannot be read`."""
        if self.found is None:
            return self.state
        if self.changed:
            return self.found.counts_text()
        unchanged = self.found.count(UNCHANGED)
        if self.renamed_only:
            renamed = self.found.count(RENAMED)
            return f"{RENAMED_ONLY} ({renamed} renamed, {unchanged} unchanged tests)"
        return f"{UP_TO_DATE} ({unchanged} unchanged tests)"

    def notes(self) -> list[str]:
        """What the row needs said: which plan, why none, and the notes of its list (the plan of
        another revision, a harness changed after the export) without the general ones."""
        out = [self.note] if self.note else []
        if self.found is not None:
            out += [n for n in self.found.notes if n not in _GENERAL]
        return out

    def line(self) -> str:
        """`W101.yml: 1 new, 3 changed, 1 gone, 22 unchanged tests`."""
        return f"{self.file}: {self.state_text()}"

    def row(self) -> tuple[str, ...]:
        f = self.found
        counts = (
            (str(f.to_repeat), *(str(f.count(k)) for k in _PROJECT_KINDS))
            if f is not None
            else ("",) * (1 + len(_PROJECT_KINDS))
        )
        compared = self.state not in (NO_PLAN, OTHER_NAME)
        plan = self.plan.name if self.plan is not None and compared else ""
        return (self.file, self.state_text(), *counts, plan, "; ".join(self.notes()))


@dataclass(frozen=True)
class ProjectRetest:
    """The retest of every harness of the folder `folder`, in the order of the file names."""

    folder: Path
    rows: tuple[HarnessRetest, ...]

    def of(self, *states: str) -> list[HarnessRetest]:
        return [r for r in self.rows if r.state in states]

    @property
    def any_plan(self) -> bool:
        """True when a harness has a plan with results (compared or not readable)."""
        return any(r.state != NO_PLAN for r in self.rows)

    @property
    def changed(self) -> list[HarnessRetest]:
        """The harnesses with a new, changed or gone test: those whose list `write` writes."""
        return [r for r in self.rows if r.changed]

    def summary(self) -> str:
        """`2 of 14 harnesses changed since the filled-in plan (9 tests to repeat); 1 plan up to
        date; 1 with signals renamed only (4 tests, not to repeat); 1 plan with results under
        another name; 9 without a plan with results`: every harness is counted, so the list is
        visibly complete."""
        repeat = [r for r in self.rows if r.changed]
        tests = sum(r.to_repeat for r in repeat)
        n = len(self.rows)
        out = [
            f"{len(repeat)} of {n} harness{'' if n == 1 else 'es'} changed since the filled-in "
            f"plan ({tests} test{'' if tests == 1 else 's'} to repeat)"
        ]
        same = sum(1 for r in self.of(COMPARED) if not r.changed and not r.renamed_only)
        if same:
            out.append(f"{same} plan{'' if same == 1 else 's'} up to date")
        renamed = [r for r in self.rows if r.renamed_only]
        if renamed:
            k = sum(r.found.count(RENAMED) for r in renamed if r.found is not None)
            out.append(
                f"{len(renamed)} with signals renamed only ({k} test{'' if k == 1 else 's'}, "
                "same pins, not to repeat)"
            )
        if other := len(self.of(OTHER_NAME)):
            out.append(f"{other} plan{'' if other == 1 else 's'} with results under another name")
        if none := len(self.of(NO_PLAN)):
            out.append(f"{none} without a plan with results")
        if bad := len(self.of(UNREADABLE)):
            out.append(f"{bad} cannot be read")
        return "; ".join(out)

    def lines(self) -> list[str]:
        """One line per harness and its notes, then the summary and the general notes."""
        out: list[str] = []
        for r in self.rows:
            out.append(r.line())
            out += [f"  note: {n}" for n in r.notes()]
        out.append(f"retest: {self.summary()}")
        out += [f"note: {n}" for n in _GENERAL]
        return out

    def sheet(self, title: str) -> Sheet:
        """The sheet *Retest* of the project report: one row per harness, every harness."""
        rows = [r.row() for r in self.rows]
        return table_sheet(title, PROJECT_SHEET, PROJECT_HEAD, rows, PROJECT_WIDTHS)

    def write_hint(self) -> str:
        """The line that says `--write` writes the lists, when a harness has tests to repeat
        or gone (CHKG-07: the single form writes its list without being asked); else empty."""
        n = len(self.changed)
        if not n:
            return ""
        return (
            f"--write writes the retest list{'' if n == 1 else 's'} of the {n} changed "
            f"harness{'' if n == 1 else 'es'} next to {'its plan' if n == 1 else 'their plans'}."
        )

    def write(self, day: _dt.date | None = None) -> list[Path]:
        """Write the retest list of each harness with a new, changed or gone test next to its
        plan (`retest_name`); a plan up to date gets none. Returns the files written."""
        out = []
        for r in self.rows:
            if r.found is not None and r.changed:
                out.append(write_retest(r.found, retest_name(r.found.plan, r.found.harness, day)))
        return out


class OtherPlans:
    """The `.ods` files of a project folder and of its direct subfolders (not hidden, not
    `config/`), each read once, to find the filled-in plan of a harness kept under another name
    (CHKG-06: `W104-filled.ods`, `W104 signed.ods`). A file is a plan of the harness when its
    *Provenance* names the harness file, or, for a plan without it, when its *Cover* line holds
    the harness name as a word (as `plan_harness`). Retest lists are left out."""

    def __init__(self, folder: str | Path) -> None:
        self.folder = Path(folder)
        self._files: list[tuple[Path, str | None, str | None]] | None = None

    def _read(self) -> list[tuple[Path, str | None, str | None]]:
        if self._files is not None:
            return self._files
        places = [self.folder]
        try:
            places += sorted(
                p
                for p in self.folder.iterdir()
                if p.is_dir() and not p.name.startswith(".") and p.name != CONFIG_FOLDER
            )
        except OSError:
            pass
        files: list[tuple[Path, str | None, str | None]] = []
        for place in places:
            try:
                found = sorted(place.glob("*.ods"), key=lambda p: p.name)
            except OSError:
                continue
            for p in found:
                if p.name.startswith(".") or f"{SUFFIX}-" in p.name or not p.is_file():
                    continue
                stem = _provenance_harness(p)
                files.append((p, stem, None if stem else _cover_harness(p)))
        self._files = files
        return files

    def of(self, stem: str, skip: Path | None = None) -> list[tuple[Path, int]]:
        """The plans of the harness `stem` with written results, and how many each holds,
        without `skip` (the plan of its last export)."""
        out = []
        for path, named, cover in self._read():
            if skip is not None and path == skip:
                continue
            if named is not None:
                mine = named.casefold() == stem.casefold()
            else:
                mine = cover is not None and _holds_word(cover, stem)
            if mine and (n := written_results(path)):
                out.append((path, n))
        return out

    def note(self, harness: str, plan: Path) -> str:
        """The note of a harness whose plan of the last export `plan` holds no result, when a
        plan of it with results is kept under another name; else empty."""
        found = self.of(Path(harness).stem, plan)
        if not found:
            return ""
        path, n = max(found, key=lambda pn: (pn[1], pn[0].name))
        name = self._rel(path)
        more = len(found) - 1
        also = f" ({more} more plan{'' if more == 1 else 's'} of it with results)" if more else ""
        return (
            f"{name} holds {n} result{'' if n == 1 else 's'} of {Path(harness).stem} but is not "
            f"{self._rel(plan)}{also}: compare with plan --retest {harness} --plan {name}, or "
            "rename it"
        )

    def _rel(self, path: Path) -> str:
        try:
            return path.relative_to(self.folder).as_posix()
        except ValueError:
            return str(path)


def _holds_word(text: str, word: str) -> bool:
    """True when `text` holds `word` as a word, case ignored (`FS-EGSE-W204` holds `W204`)."""
    return re.search(rf"(?<![^\W_]){re.escape(word)}(?![^\W_])", text, re.I) is not None


def _harness_retest(
    path: Path,
    config: Path | None,
    others: OtherPlans | None = None,
    read: HarnessView | None = None,
) -> HarnessRetest:
    """The retest of the harness file `path` against the filled-in plan of its last export. The
    harness is read only when it has a plan with a written result. `others`: the plans of the
    folder, to name a plan of the harness under another name. `read`: the view of `path` with
    `config`, read just before (not read again)."""
    from hds.adapter import load_harness

    plan, note = _default_plan(path.stem, path.parent)
    written = written_results(plan)
    if not plan.is_file() or written == 0:
        other = (others or OtherPlans(path.parent)).note(path.name, plan)
        if other:
            return HarnessRetest(path.name, OTHER_NAME, plan=plan, note=other)
        why = f"no {plan.name}" if not plan.is_file() else f"{plan.name} holds no result"
        return HarnessRetest(path.name, NO_PLAN, plan=plan, note=why)
    try:
        view = read if read is not None else load_harness(path, None, config)
    except (OSError, ValueError) as exc:
        return HarnessRetest(path.name, UNREADABLE, plan=plan, note=" ".join(str(exc).split()))
    try:
        found = read_retest(view, plan, outputs_folder(path.parent, view.name))
    except (OSError, OdsError) as exc:
        return HarnessRetest(path.name, UNREADABLE, plan=plan, note=" ".join(str(exc).split()))
    where = f"compared with {plan.name}"
    if plan.parent.resolve() != path.parent.resolve():
        where = f"compared with {plan.parent.name}/{plan.name}"
    return HarnessRetest(path.name, COMPARED, found, plan, note or where)


def read_project_retest(
    folder: str | Path,
    config: str | Path | None = None,
    no_config: bool = False,
    views: Mapping[str, HarnessView] | None = None,
) -> ProjectRetest:
    """The retest of each `.yml` file of `folder` (not of its subfolders) against the filled-in
    plan of its last export, as `read_retest` makes it for one harness (with the check that the
    plan is of that harness, CHKF-06). `config`: the config folder (default: `config/` in
    `folder` when it exists; `no_config`: none, as `--config none`). Reads only. Raises
    FileNotFoundError for a folder that does not exist or holds no `.yml` file. `views`: the
    views of the files of `folder` read just before with the same config folder, by file name
    (the status table of the project report): they are not read again (R204)."""
    root = Path(folder)
    if not root.is_dir():
        raise FileNotFoundError(f"There is no folder {root}.")
    if no_config:
        conf = None
    elif config is None:
        conf = root / CONFIG_FOLDER if (root / CONFIG_FOLDER).is_dir() else None
    else:
        conf = Path(config)
        if not conf.is_dir():
            raise FileNotFoundError(f"There is no config folder {conf}.")
    paths = sorted((p for p in root.glob("*.yml") if p.is_file()), key=lambda p: p.name)
    if not paths:
        raise FileNotFoundError(
            f"There is no .yml file in {root}: give the folder of the harnesses."
        )
    others = OtherPlans(root)  # read only when a harness has no plan with results
    known = views or {}

    def read(path: Path) -> HarnessView | None:
        view = known.get(path.name)
        return view if view is not None and view.path == path else None

    return ProjectRetest(root, tuple(_harness_retest(p, conf, others, read(p)) for p in paths))


__all__ = [
    "CHANGED",
    "GONE",
    "KINDS",
    "HarnessRetest",
    "OtherPlans",
    "ProjectRetest",
    "NEW",
    "RENAMED",
    "UNCHANGED",
    "Retest",
    "RetestRow",
    "compare",
    "default_plan",
    "kept_copies",
    "plan_harness",
    "read_project_retest",
    "read_retest",
    "repeat_counts",
    "retest_name",
    "with_filled_plan",
    "write_retest",
]
