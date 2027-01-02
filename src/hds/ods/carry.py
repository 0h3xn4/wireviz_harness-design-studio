# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""What a plan written again after a change of the change register only carries over from the
plan that people filled in (HF7-04, HF8-08).

    carry = plan_carry(view, Path("out/W201.ods"), exported="SV002")
    carry.results    # the Result and Checked by of each test row (`carried_results`, HF7-04)
    carry.cells      # the other typed cells, at their place in the new plan (HF8-08)
    carry.left       # the typed cells that the new plan does not carry, by sheet and cell

When only the change register (or the layout of the connection overview) changed since the last
export, the tests and every other row of the plan are the same: the export writes the plan again
with the new register and carries over what the bench typed. A typed cell is a cell of the filled
plan whose text differs from the plan that the last export wrote: that plan is made again here
from the harness with the change register as it was then (its rows up to the version that was
exported), so the cells that the register fills (the Sub-Version, the heading of the harness
sheet, a cover text with the version) are not taken for typed cells.

Each row of the filled plan is matched with the row of the plan of the export that has the same
tool cells (on a work sheet the columns are found by their headings, so a column that the person
inserted stays apart; the rows may be sorted). A typed cell in a cell that the tool leaves empty
or writes as `to fill in` (the *Done* ticks and the joint *Location* of *Workmanship*, a *Label*,
a fill-in of the *Cover*) is carried to the same cell of the new plan. Every other typed cell (a
tool value written over, a row or a column that the plan does not have, a cell of
*Change_Register*: the register is kept in the sidecar) is not carried: `left` names it by its
cell in the filled plan, which the export keeps as `<stem>.results-<date>.ods`. Formula cells
are not compared (the spreadsheet computes them again). *Start here* and *Provenance* are written
from the open items and the input files of this export and are not compared. A plan written up to
6.41 lists each `to fill in` cell on its own row of *Review*, where the plan of now groups them by
sheet and heading (LAG-08): those rows are the tool's and are passed over; a text typed into one
of their empty columns is not carried and named.

The same holds across an update of HDS (V645-U-01): when the plan was written by another
version of HDS (or of WireViz or Graphviz) and the harness, its sidecar design and every other
input are the same, the export carries the results over too (`PlanCarry.old_version` names the
version). The plan of the export is then made again by this version, so what the other version
wrote differently is compared with care: the version line of the *Cover* is read with the
versions of now, and the rows of *Review* (the rule report of the version that wrote it) are not
compared; only a text in a column that the person added there is named. A test result is still
carried only to the test with the same tool cells (*Test* to *Expected*), and only when the test
rows of the plan are exactly those that this version makes for the harness (`test_carry`).
`carry_reason` says why an export does not carry the results over.

`plan_carry` gives None, so that the export refuses without --force as before, when a typed cell
cannot be matched reliably: two rows of the plan fit it, two typed rows fit one row, the column
headings of a work sheet are gone, the test rows are not exactly those of the harness (or of
another revision), or the plan cannot be read; and when the plan holds nothing typed."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from hds.adapter import HarnessView
from hds.odf_read import OdsError, ods_rows, ods_sheet_names
from hds.ods.layout53 import REGISTER
from hds.ods.odf import Cell, Sheet, Workbook, column, number
from hds.ods.plan import (
    HEAD,
    OLD_VALUE_KIND,
    PROVENANCE,
    REVIEW,
    START,
    TEST,
    TO_FILL,
    plan_workbook,
)
from hds.ods.results import CHECKED_HEAD, RESULT_HEAD, plan_path, test_carry, written_results

Spot = tuple[int, int]  # (row, column) of a sheet, from 0
CarriedCells = dict[str, dict[Spot, str]]  # sheet -> the typed text of each carried cell

SKIPPED = (START, PROVENANCE)  # written from this export: not compared
TOOL_ONLY = (REGISTER,)  # compared, but nothing is carried into it (the sidecar holds it)
OWN_TEST = (RESULT_HEAD, CHECKED_HEAD)  # of the Test sheet: carried by `results`
WHOLE_SHEET = "a sheet the new plan does not have"

KEY, FILL, NONE, FORMULA = range(4)  # the kind of a cell of the plan of the export


@dataclass(frozen=True)
class PlanCarry:
    """What the new plan carries over from the filled plan (see the module). `results`: the
    *Result* and *Checked by* of each test row by its tool cells; `cells`: the other typed
    cells, sheet -> (row, column) of the new plan -> text; `left`: the typed cells not
    carried, (sheet, the cells in the filled plan, `F6`)."""

    results: dict[tuple[str, ...], tuple[str, str]] = field(default_factory=dict)
    cells: CarriedCells = field(default_factory=dict)
    left: tuple[tuple[str, tuple[str, ...]], ...] = ()
    # the programs that wrote the filled plan when they are not those of now (V645-U-01):
    # `Harness Design Studio 6.43.1` (`hds.provenance.version_change`); empty when the same
    old_version: str = ""

    @property
    def written(self) -> int:
        """The written *Result* cells carried over."""
        return sum(1 for result, _ in self.results.values() if result)

    @property
    def typed(self) -> int:
        """The typed cells carried over besides *Result* and *Checked by*."""
        return sum(len(spots) for spots in self.cells.values())

    @property
    def left_count(self) -> int:
        return sum(len(refs) for _, refs in self.left)

    def typed_text(self) -> str:
        """`Workmanship 3, Labels 1`: the typed cells carried, by sheet."""
        return ", ".join(f"{name} {len(spots)}" for name, spots in self.cells.items())

    def left_text(self) -> str:
        """`Workmanship F9; Labels G8, G9`: the typed cells not carried, by sheet."""
        return "; ".join(f"{name} {', '.join(refs)}" for name, refs in self.left)


def then_view(view: HarnessView, exported: str | None) -> HarnessView | None:
    """`view` with the change register as it was at the export of the version `exported` (its
    rows up to that version, compared without case; none for None); None when the register no
    longer has that version (then the plan of the export cannot be made again)."""
    changes = list(view.meta.changes)
    if exported is None:
        kept = changes[:0]
    else:
        at = [k for k, c in enumerate(changes) if c.version.casefold() == exported.casefold()]
        if not at:
            return None
        kept = changes[: at[-1] + 1]
    return replace(view, meta=replace(view.meta, changes=kept))


def _text(cell: Cell) -> str:
    v = cell.value
    return number(v) if isinstance(v, int | float) and not isinstance(v, bool) else str(v)


def _kinds(row: Sequence[Cell | None]) -> list[tuple[str, int]]:
    out = []
    for cell in row:
        if cell is None:
            out.append(("", NONE))
        elif cell.formula:
            out.append((_text(cell), FORMULA))
        else:
            text = _text(cell)
            out.append((text, FILL if text in ("", TO_FILL) else KEY))
    return out


def _head_row(sheet: Sheet) -> int | None:
    """The row of the column headings of a work sheet (every cell in the style of a heading)."""
    for r, row in enumerate(sheet.rows):
        cells = [c for c in row if c is not None]
        if len(cells) > 1 and all(c.style == HEAD for c in cells):
            return r
    return None


class _Unsure(Exception):
    """A typed cell cannot be matched reliably: the export refuses without --force."""


@dataclass
class _Diff:
    carried: dict[tuple[str, int, int], str] = field(default_factory=dict)  # then-plan spots
    left: dict[str, list[str]] = field(default_factory=dict)

    def leave(self, sheet: str, ref: str) -> None:
        self.left.setdefault(sheet, []).append(ref)


class _Compare:
    """Match the rows of one sheet `name` of the filled plan with the sheet `then` of the plan
    of the export and note each typed cell in `d` (see the module). `work`: a work sheet (column
    headings; the rows above them are not compared)."""

    def __init__(
        self,
        name: str,
        old: list[tuple[int, list[str]]],
        then: Sheet,
        work: bool,
        d: _Diff,
        stamps: Sequence[tuple[str, str]] = (),
    ) -> None:
        self.name, self.old, self.d = name, old, d
        self.stamps = stamps  # (text of the version that wrote the plan, text of now)
        # the rule report of another version: only a column that the person added is named
        self.loose = bool(stamps) and name == REVIEW
        self.rows = [_kinds(r) for r in then.rows]
        self.t_head = self.o_head = -1
        self.colmap: dict[int, int] | None = None  # old column -> column of `then` (None: same)
        if work:
            self._headings(then)
        self.skip: set[int] = set()
        if name == TEST and self.t_head >= 0:
            head = self.rows[self.t_head]
            self.skip = {c for c, (text, _) in enumerate(head) if text in OWN_TEST}
        rows = self.rows
        self.body = [i for i in range(self.t_head + 1, len(rows)) if _keyed(rows[i])]
        self.used: set[int] = set()

    def _headings(self, then: Sheet) -> None:
        at = _head_row(then)
        if at is None:
            raise _Unsure
        self.t_head = at
        heads = {text: c for c, (text, _) in reversed(list(enumerate(self.rows[at])))}
        found = next(
            ((n, cells) for n, cells in self.old if set(heads) <= {x.strip() for x in cells}),
            None,
        )
        if found is None:
            raise _Unsure  # the headings of the sheet are gone: nothing can be matched
        self.o_head = found[0] - 1
        self.colmap = {}
        for j, text in enumerate(found[1]):
            c = heads.get(text.strip())
            if c is not None and c not in self.colmap.values():
                self.colmap[j] = c

    def kind(self, i: int, c: int) -> tuple[str, int]:
        return self.rows[i][c] if c < len(self.rows[i]) else ("", NONE)

    def typed(self, i: int, vals: dict[int, str]) -> list[int]:
        """The columns where the typed row `vals` differs from the row `i` of the plan."""
        out = []
        for c, text in vals.items():
            t, k = self.kind(i, c)
            if text.strip() and k != FORMULA and text != t:
                out.append(c)
        return out

    def run(self) -> None:
        for n, cells in self.old:
            if n - 1 > self.o_head:  # not the title, the note, the search boxes, the headings
                self._row(n, cells)

    def _values(self, cells: list[str]) -> tuple[dict[int, str], dict[int, int], list[int]]:
        """The texts of an old row by column of the plan, the old column of each, and the old
        columns with text that the plan does not have."""
        vals: dict[int, str] = {}
        back: dict[int, int] = {}
        extra: list[int] = []
        for j, text in enumerate(cells):
            c = j if self.colmap is None else self.colmap.get(j)
            if c is None:
                if text.strip():
                    extra.append(j)
            elif c not in self.skip:
                vals[c], back[c] = text, j
        return vals, back, extra

    def _now(self, text: str) -> str:
        """`text` with the versions of the programs that wrote the plan read as those of now
        (the version line of the *Cover*, V645-U-01)."""
        for then, now in self.stamps:
            text = text.replace(then, now)
        return text

    def _row(self, n: int, cells: list[str]) -> None:
        raw, back, extra = self._values(cells)
        if self.loose:  # the rows of another version: only what the person added is named
            for j in extra:
                self.d.leave(self.name, f"{column(j)}{n}")
            return
        vals = {c: self._now(t) for c, t in raw.items()}
        if not any(t.strip() for t in vals.values()) and not extra:
            return
        aligned = n - 1 - self.o_head + self.t_head
        fits = [
            i
            for i in self.body
            if all(vals.get(c, "") == t for c, (t, k) in enumerate(self.rows[i]) if k == KEY)
        ]
        exact = [i for i in fits if not self.typed(i, vals)]
        if exact and not extra:
            self.used.add(aligned if aligned in exact else exact[0])
            return
        if aligned in fits:
            pick: int | None = aligned
        elif len(fits) > 1:
            raise _Unsure  # two rows of the plan fit the typed row
        else:
            pick = fits[0] if fits else None
        refs = list(extra)
        if pick is None:  # a row the plan does not have: what differs from the row at its place
            refs += [back[c] for c in self._other(aligned, vals)]
        else:
            if pick in self.used:
                raise _Unsure  # two typed rows fit one row of the plan
            self.used.add(pick)
            for c in self.typed(pick, vals):
                if self.kind(pick, c)[1] == FILL and self.name not in TOOL_ONLY:
                    self.d.carried[self.name, pick, c] = raw[c]
                else:
                    refs.append(back[c])
        for j in refs:
            self.d.leave(self.name, f"{column(j)}{n}")

    def _other(self, at: int, vals: dict[int, str]) -> list[int]:
        """The typed columns of a row that no row of the plan fits: those that differ from the
        row `at` of the plan at its place (every one when there is none)."""
        if not 0 <= at < len(self.rows):
            return [c for c, text in vals.items() if text.strip()]
        out = []
        for c, text in vals.items():
            t, k = self.kind(at, c)
            if text.strip() and k != FORMULA and t != text:
                out.append(c)
        return out


def _old_value_rows(
    old: list[tuple[int, list[str]]],
) -> tuple[list[tuple[int, list[str]]], list[str]]:
    """The rows of *Review* of a plan without those that a plan written up to 6.41 has for each
    `to fill in` cell (LAG-08): the plan of now lists these cells grouped by sheet and heading,
    so such a row is the tool's own and not typed. A text typed into one of its empty columns
    (Rule, Requirement, a column after Text) is not carried and named (`F15`)."""
    kept, typed = [], []
    for n, cells in old:
        if not cells or cells[0] != OLD_VALUE_KIND:
            kept.append((n, cells))
            continue
        empty = [j for j in range(2, len(cells)) if j != 4]  # the columns the tool left empty
        typed += [f"{column(j)}{n}" for j in empty if cells[j].strip()]
    return kept, typed


def _keyed(row: list[tuple[str, int]]) -> bool:
    return any(k == KEY for _, k in row)


def _work_sheets(book: Workbook) -> set[str]:
    """The work sheets of a plan: those after the sheets in the layout of HDS 5.3."""
    names = [s.name for s in book.sheets]
    return set(names[names.index(START) :]) if START in names else set()


def plan_carry(
    view: HarnessView,
    path: str | Path,
    *,
    exported: str | None = None,
    overview: str | None = None,
    overview_then: str | None = None,
    old_version: str = "",
    stamps: Sequence[tuple[str, str]] = (),
) -> PlanCarry | None:
    """What the plan of `view` written again carries over from the filled plan at `path` (see
    the module). `exported`: the latest change version of the export that wrote that plan;
    `overview_then`, `overview`: the connection overview that the plan of that export and the
    new plan name; `old_version`: the programs that wrote it when they are not those of now
    (`hds.provenance.version_change`), with `stamps`, their version texts and those of now
    (V645-U-01). None when a typed cell cannot be matched reliably or nothing was typed."""
    p = Path(path)
    results = test_carry(view, p)
    if results is None:
        return None
    then = then_view(view, exported) or view
    then_book = plan_workbook(then, overview_then)
    now_book = plan_workbook(view, overview)
    then_sheets = {s.name: s for s in then_book.sheets}
    now_sheets = {s.name: s for s in now_book.sheets}
    work = _work_sheets(then_book)
    d = _Diff()
    try:
        names = ods_sheet_names(p)
        for name in names:
            if name in SKIPPED:
                continue
            old = list(ods_rows(p, name))
            if name == REVIEW:  # a plan of 6.41 or older: a row per open cell
                old, typed = _old_value_rows(old)
                for ref in typed:
                    d.leave(name, ref)
            if name not in then_sheets:
                if any(t.strip() for _, cells in old for t in cells):
                    d.leave(name, WHOLE_SHEET)
                continue
            _Compare(name, old, then_sheets[name], name in work, d, stamps).run()
    except (OSError, OdsError, _Unsure):
        return None
    cells: CarriedCells = {}
    for (name, r, c), text in d.carried.items():
        now = now_sheets.get(name)
        same = now is not None and len(now.rows) == len(then_sheets[name].rows)
        if now is not None and same and r < len(now.rows) and c < len(now.rows[r]):
            target = _kinds(now.rows[r])[c]
            if target[1] == FILL:
                cells.setdefault(name, {})[r, c] = text
                continue
        d.leave(name, f"{column(c)}{r + 1}")
    left = tuple((name, tuple(refs)) for name, refs in d.left.items())
    carry = PlanCarry(results, cells, left, old_version)
    if not (carry.results or carry.cells or carry.left):
        return None  # nothing typed that the new plan would lose: as before
    return carry


# ---- the decision of an export (`hds.export`), also for the status and the export list ---------
OVERVIEW_SUFFIX = ".overview.pdf"  # the connection overview of an export (`hds.export`)


def changed_outputs(out_dir: Path, stem: str) -> list[str]:
    """The outputs in `out_dir` that were changed after the last export of `stem` (a plan that
    people filled in, for example), from its provenance file, and the plan `<stem>.ods` when it
    holds written test results also without a provenance file (made by `plan`, HF3-01). An export
    would replace them (`hds.export.modified_outputs`)."""
    from hds.provenance import modified_outputs, provenance_path

    out = modified_outputs(provenance_path(out_dir, stem))
    plan = plan_path(out_dir, stem)
    if plan.name not in out and written_results(plan):
        out.append(plan.name)
    return out


def _stamps(before: dict[str, Any]) -> tuple[tuple[str, str], ...]:
    """The version texts of the programs of the export `before` and those of now, where they
    differ: how the version line of a plan of that export reads (V645-U-01)."""
    import hds
    from hds.provenance import TOOL_NAME, wireviz_version

    pairs = (
        (f"{TOOL_NAME} {before.get('tool_version')}", f"{TOOL_NAME} {hds.__version__}"),
        (f"WireViz {before.get('wireviz_version')}", f"WireViz {wireviz_version()}"),
    )
    return tuple((then, now) for then, now in pairs if then != now)


def carry_over(
    out_dir: Path,
    view: HarnessView,
    changed: Sequence[str],
    before: dict[str, Any] | None,
    overview: str | None = None,
) -> PlanCarry | None:
    """What the plan `<stem>.ods` in `out_dir` that people filled in carries over into the plan
    an export writes again (HF7-04, HF8-08; `plan_carry`): the plan is the only output changed
    after the last export (`changed`), and only the change register or the layout changed since
    that export, or the versions of HDS, WireViz or Graphviz (V645-U-01; `before`, its
    provenance: `hds.provenance.design_difference`). `overview`: the connection overview that
    the new plan names. None when the export must refuse without --force (a typed cell cannot
    be matched reliably, nothing is typed; `carry_reason` says why)."""
    from hds.provenance import design_difference, version_change

    plan = plan_path(out_dir, view.name)
    if list(changed) != [plan.name] or before is None or design_difference(before, view):
        return None
    record = before.get("change_register")
    exported = record.get("latest_version") if isinstance(record, dict) else None
    then = f"{view.name}{OVERVIEW_SUFFIX}"
    wrote = {o.get("file") for o in before.get("outputs") or [] if isinstance(o, dict)}
    old_version = version_change(before)
    return plan_carry(
        view,
        plan,
        exported=exported if isinstance(exported, str) else None,
        overview=overview,
        overview_then=then if then in wrote else None,
        old_version=old_version,
        stamps=_stamps(before) if old_version else (),
    )


def carries_plan(out_dir: Path, view: HarnessView) -> PlanCarry | None:
    """`carry_over` for the outputs of `view` in `out_dir` as they are now: what an export
    without --force carries over from the filled plan (the export list, the project status and
    `export --project --check` take the same decision as the export, HF7-04, HF8-12). None when
    it would not write the plan again with the cells carried over."""
    from hds.provenance import provenance_path, read_quietly

    folder = Path(out_dir)
    changed = changed_outputs(folder, view.name) if folder.is_dir() else []
    if not changed:
        return None
    return carry_over(folder, view, changed, read_quietly(provenance_path(folder, view.name)))


# ---- why an export does not carry the results over (V645-U-01) ---------------------------------
OTHER_OUTPUTS = "{files} changed after the export too"
TESTS_DIFFER = "its test rows are not exactly the tests that this version makes for the harness"
NOT_MATCHED = "a typed cell cannot be matched with a row of the new plan"
WRITTEN_BY = "written by {old}"


def carry_reason(out_dir: Path, view: HarnessView) -> str:
    """Why an export without --force into `out_dir` does not write the filled plan of `view`
    again with its results carried over, for a person (`hds.provenance.DESIGN_CHANGED`,
    `INPUT_CHANGED`, `OTHER_OUTPUTS`, `TESTS_DIFFER`, `NOT_MATCHED`, led by `written by
    Harness Design Studio 6.43.1; ` when another version wrote it). Empty when it carries them
    over, when the plan is not changed after the export, or without a provenance file (a plan
    made by `plan`)."""
    from hds.provenance import design_difference, provenance_path, read_quietly, version_change

    folder = Path(out_dir)
    plan = plan_path(folder, view.name)
    changed = changed_outputs(folder, view.name) if folder.is_dir() else []
    before = read_quietly(provenance_path(folder, view.name))
    if plan.name not in changed or before is None:
        return ""
    old = version_change(before)
    lead = WRITTEN_BY.format(old=old) + "; " if old else ""
    others = [n for n in changed if n != plan.name]
    why = design_difference(before, view)
    if why:
        return lead + why
    if others:
        return lead + OTHER_OUTPUTS.format(files=", ".join(others))
    if carry_over(folder, view, changed, before) is not None:
        return ""
    return lead + (TESTS_DIFFER if test_carry(view, plan) is None else NOT_MATCHED)


__all__ = [
    "OVERVIEW_SUFFIX",
    "CarriedCells",
    "PlanCarry",
    "carries_plan",
    "carry_over",
    "carry_reason",
    "changed_outputs",
    "plan_carry",
    "then_view",
]
