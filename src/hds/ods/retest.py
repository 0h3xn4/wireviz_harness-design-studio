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
  when it runs through other wires (*Wires*) or has another *Signal*.
- an **isolation** test by the first pin of its net (*From*). It is measured between the pins of
  its net and the pins of all other nets, so it is **changed** when the pins of its net changed,
  when the pins of the other nets changed (a wire moved to a pin that was free, a net added or
  gone), or when its *Signal* changed. The pins of each net are read from the rows of the sheet
  (the *From* and *To* of its continuity rows and the *From* of its isolation row).

A test of the harness that the plan does not have is **new**; a test of the plan that the harness
no longer has is **gone** (with the result written for it); the others are **unchanged**, with
the result written before the change. A test typed in several rows (a retest after rework)
counts with the result written lowest in the sheet, as `hds.ods.results` counts it.

Nothing is carried over (decision D2, rule 5): the tool does not judge which results a rework
disturbed. The list says which tests are new or changed, and that the results of the unchanged
ones were measured before the change; the team decides. The plan and the harness are only read;
the list is a new file (`<stem>.retest-<date>.ods`, never written over the plan)."""

from __future__ import annotations

import datetime as _dt
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from hds.adapter import HarnessView
from hds.odf_read import OdsError, ods_rows
from hds.ods.layout53 import PLAN_LINE
from hds.ods.odf import Sheet
from hds.ods.plan import CONTINUITY, ISOLATION, TEST, TEST_HEAD, TEST_WIDTHS
from hds.ods.results import (
    CHECKED_HEAD,
    COVER,
    EXPECTED,
    RESULT_HEAD,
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
KINDS = (NEW, CHANGED, GONE, UNCHANGED)
TO_REPEAT = (NEW, CHANGED)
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
OTHER_HEAD = (*TOOL_HEAD, STATE_HEAD, RESULT_HEAD, CHECKED_HEAD)
OTHER_WIDTHS = (*TEST_WIDTHS[: len(TOOL_HEAD)], 22, 36, 36)
NOTES_HEAD = ("Item", "Value")
NOTES_WIDTHS = (50, 200)
SUFFIX = ".retest"  # W101.retest-2026-12-25.ods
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
    """One test: `change` (NEW, CHANGED, GONE or UNCHANGED); `tool` its tool cells (*Test* to
    *Expected*) as the harness has them now, as the plan has them for GONE; `why` what changed
    (CHANGED); `result` and `checked` what the plan holds for it (written before the change)."""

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
        if self.result and self.change in (GONE, UNCHANGED):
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

    def counts_text(self) -> str:
        """`3 new, 2 changed, 1 gone, 12 unchanged tests`."""
        return ", ".join(f"{self.count(k)} {k}" for k in KINDS) + " tests"

    def lines(self) -> list[str]:
        """The counts, then one line per new, changed and gone test, then the notes."""
        out = [f"retest: {self.counts_text()}"]
        out += [f"  {r.text()}" for r in self.of(NEW, CHANGED, GONE)]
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
            (*r.tool, r.change, r.result, r.checked) for r in [*self.of(GONE), *self.of(UNCHANGED)]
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
    """`+ J1.4, - J1.3`: the pins that came and went."""
    came = [f"+ {p}" for p in sorted(now - before, key=natural_key)]
    went = [f"- {p}" for p in sorted(before - now, key=natural_key)]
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
    if old[SIGNAL] != new[SIGNAL]:
        out.append(f"signal {old[SIGNAL] or '-'} to {new[SIGNAL] or '-'}")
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
        out.append(RetestRow(CHANGED if why else UNCHANGED, tool, why, got.result, got.checked))
    for key, old in planned.items():
        if key not in seen:
            got = written.get(key, old)
            out.append(RetestRow(GONE, old.tool, "", got.result, got.checked))
    return tuple(out)


def repeat_counts(plan_rows: Sequence[_Row], view: HarnessView) -> tuple[int, int, int]:
    """The new, changed and gone tests of the harness against the rows of its plan, for the
    status of a changed plan (`hds.ods.results`)."""
    rows = compare(plan_rows, expected_rows(view))
    return tuple(sum(r.change == k for r in rows) for k in (NEW, CHANGED, GONE))  # type: ignore[return-value]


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
    it and kept the old one, the newest kept copy (`<stem>.results-<date>.ods`); else the plan."""
    out = outputs_folder(folder, view.name)
    plan = plan_path(out, view.name)
    if written_results(plan):
        return plan, ""
    copies = kept_copies(out, view.name)
    if copies:
        where = f"{plan.name} holds no result" if plan.is_file() else f"no {plan.name}"
        return copies[-1], f"{where}; compared with {copies[-1].name}, the plan the export kept"
    return plan, ""


def read_retest(view: HarnessView, plan: str | Path, outputs: str | Path | None = None) -> Retest:
    """The tests of `view` against the filled-in plan `plan` (see the module). `outputs`: the
    folder of the export that wrote the plan, to say when the harness changed after it although
    its tests are the same (default: the folder of the plan). Raises OSError or OdsError when
    the plan cannot be read."""
    path = Path(plan)
    if not path.is_file():
        raise OdsError(f"{path.name}: no such plan; export the harness first.")
    other = plan_harness(path)
    if other is not None and other.casefold() != view.name.casefold():  # CHKF-06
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
    same = not any(r.change in (NEW, CHANGED, GONE) for r in rows)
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
    """The harness that the plan `path` is of, from the line `<name> Harness Plan` of its
    *Cover*; None when the plan has no such line (a plan made before the 5.3 layout, or a
    Cover that a person changed): then it is not compared (CHKF-06: the plan of W002, picked
    by mistake for W001, passed as 0 changed with the results of W002)."""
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


__all__ = [
    "CHANGED",
    "GONE",
    "KINDS",
    "NEW",
    "UNCHANGED",
    "Retest",
    "RetestRow",
    "compare",
    "default_plan",
    "kept_copies",
    "plan_harness",
    "read_retest",
    "repeat_counts",
    "retest_name",
    "write_retest",
]
