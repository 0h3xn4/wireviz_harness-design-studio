# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""How far testing got: the written *Result* cells of the *Test* sheet of a filled-in plan
(roadmap R49).

    plan_results(view, folder)   # -> PlanResults: "12 of 40 written", "not exported", ...

The plan of a harness is `<stem>.ods` in the outputs folder (where `export` and `plan` write
it). The person who tests writes a *Result* (and *Checked by*) in the rows of the *Test* sheet.
This module only counts: a test is a row whose *Expected* is `continuity` or `isolation` (the
rows that say why a net has no test are not tests), and its result is written when its *Result*
cell holds any text. The tool does not judge pass or fail (rule 5): the person writes what they
measured, and a written result counts whatever it says.

The tests of the plan must still be the tests of the harness: the tool cells of each row
(*Test* to *Expected*) are compared with the rows that the harness gives now
(`hds.ods.plan.continuity_body`), in any order (the person may sort the sheet). When they
differ (a wire, a pin or a signal changed since the export), the results were written for other
tests, and the state is `plan changed since export`. Nothing is stored and nothing is written:
the count is made from the person's own spreadsheet each time."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from hds.adapter import HarnessView
from hds.odf_read import OdsError, ods_rows
from hds.ods.odf import number
from hds.ods.plan import CONTINUITY, ISOLATION, TEST, TEST_HEAD, continuity_body

# The states, in the order a person must act on them; WRITTEN reads "N of M written".
NOT_EXPORTED = "not exported"
UNREADABLE = "cannot be read"
CHANGED = "plan changed since export"
NO_TESTS = "no tests"
WRITTEN = "written"
STATES = (NOT_EXPORTED, UNREADABLE, CHANGED, NO_TESTS, WRITTEN)

TOOL_COLUMNS = len(TEST_HEAD) - 2  # Test to Expected; Result and Checked by are the person's
RESULT = TEST_HEAD.index("Result")
EXPECTED = TEST_HEAD.index("Expected")
TESTS = (CONTINUITY, ISOLATION)


@dataclass(frozen=True)
class PlanResults:
    """What the *Test* sheet of the plan of one harness holds. `written` and `total` count the
    tests of the plan (also for CHANGED, where they are the tests of the old plan)."""

    state: str
    written: int = 0
    total: int = 0
    note: str = ""

    @property
    def counted(self) -> bool:
        """The tests of the plan are those of the harness: its counts go into a total."""
        return self.state == WRITTEN

    def text(self) -> str:
        """The cell of the status table: `12 of 40 written`, or the state."""
        if self.state == WRITTEN:
            return f"{self.written} of {self.total} written"
        return self.state

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"status": self.state, "written": self.written, "total": self.total}
        if self.note:
            out["note"] = self.note
        return out


def plan_path(folder: str | Path, stem: str) -> Path:
    """The plan of the harness `stem` in the outputs folder `folder`."""
    return Path(folder) / f"{stem}.ods"


def _shown(v: object) -> str:
    return number(v) if isinstance(v, int | float) and not isinstance(v, bool) else str(v)


def expected_rows(view: HarnessView) -> list[tuple[str, ...]]:
    """The tool cells (*Test* to *Expected*) of each row of the *Test* sheet of the harness now,
    as text, as a reader of the `.ods` file sees them."""
    out = []
    for row in continuity_body(view):
        cells = [_shown(c.value) if c is not None else "" for c in row[:TOOL_COLUMNS]]
        out.append(tuple(cells))
    return out


def _sheet_rows(path: Path) -> list[list[str]]:
    """The rows under the column headings of the *Test* sheet, each padded to the headings."""
    rows = [cells for _, cells in ods_rows(path, TEST)]
    head = list(TEST_HEAD[:TOOL_COLUMNS])
    start = next((k for k, cells in enumerate(rows) if cells[:TOOL_COLUMNS] == head), None)
    if start is None:
        raise OdsError(f"{path.name}: the sheet {TEST} has no row of column headings.")
    body = []
    for cells in rows[start + 1 :]:
        padded = (cells + [""] * len(TEST_HEAD))[: max(len(cells), len(TEST_HEAD))]
        if any(c.strip() for c in padded[:TOOL_COLUMNS]):
            body.append(padded)
    return body


def plan_results(view: HarnessView, folder: str | Path) -> PlanResults:
    """The written results of the plan of `view` in the outputs folder `folder` (see the
    module). Reads only."""
    path = plan_path(folder, view.name)
    if not path.is_file():
        return PlanResults(NOT_EXPORTED)
    try:
        rows = _sheet_rows(path)
    except (OSError, OdsError) as exc:
        return PlanResults(UNREADABLE, note=" ".join(str(exc).split()))
    tests = [r for r in rows if r[EXPECTED].strip() in TESTS]
    written = sum(bool(r[RESULT].strip()) for r in tests)
    found = Counter(tuple(c.strip() for c in r[:TOOL_COLUMNS]) for r in rows)
    if found != Counter(expected_rows(view)):
        note = (
            f"{path.name}: the tests of the harness changed since the plan was exported "
            f"({written} of {len(tests)} results written for the old tests); export again "
            "and write the results for the new tests"
        )
        return PlanResults(CHANGED, written, len(tests), note)
    if not tests:
        return PlanResults(NO_TESTS)
    return PlanResults(WRITTEN, written, len(tests))


def results_summary(results: list[PlanResults]) -> str:
    """The total of several harnesses in one line: `Tests: 12 of 40 written` and the plans
    that are not counted (`2 not exported, 1 plan changed since export`); empty without any."""
    if not results:
        return ""
    counted = [r for r in results if r.counted]
    written = sum(r.written for r in counted)
    total = sum(r.total for r in counted)
    other = Counter(r.state for r in results if r.state not in (WRITTEN, NO_TESTS))
    parts = [f"{other[s]} {s}" for s in STATES if other[s]]
    line = f"Tests: {written} of {total} written" if counted else "Tests: none counted"
    if parts:
        line += f" ({', '.join(parts)})"
    return line


__all__ = [
    "CHANGED",
    "NOT_EXPORTED",
    "NO_TESTS",
    "UNREADABLE",
    "WRITTEN",
    "PlanResults",
    "expected_rows",
    "plan_path",
    "plan_results",
    "results_summary",
]
