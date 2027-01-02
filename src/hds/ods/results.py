# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""How far testing got: the written *Result* cells of the *Test* sheet of a filled-in plan
(roadmap R49), and the copy of a filled-in plan that a replace keeps (HF3-01, HF3-04).

    plan_results(view, folder)   # -> PlanResults: "12 of 40 written: "PASS" 12", "not exported"
    keep_old_plan(path)          # -> W101.results-2026-12-18.ods, before a plan is replaced
    carried_results(view, path)  # -> the Result and Checked by of each test row (HF7-04)

The plan of a harness is `<stem>.ods` in the outputs folder (where `export` and `plan` write
it). The person who tests writes a *Result* (and *Checked by*) in the rows of the *Test* sheet.
This module only counts: a test is a row whose *Expected* is `continuity` or `isolation` (the
rows that say why a net has no test are not tests), and its result is written when its *Result*
cell holds any text. The tool does not judge pass or fail (rule 5): the person writes what they
measured. So that "8 of 8 written" is not read as "8 passed", each distinct *Result* text is
listed with its count (`"PASS" 6, "FAIL 0.0 MOhm" 1, "TBD" 1`, HF3-06). The columns are found
by their headings, so a column that the person inserts (a measured value) is not read as the
results (HF3-17).

The tests of the plan must still be the tests of the harness: the tool cells of each row
(*Test* to *Expected*) are compared with the rows that the harness gives now
(`hds.ods.plan.continuity_body`), in any order (the person may sort the sheet). When a row of
the harness is missing or a test row differs (a wire, a pin or a signal changed since the
export), the results were written for other tests, and the state is `plan changed since
export`. A test row typed twice (a retest after rework) is one test with two results, and a row
that is no row of the export (a note) is named and not counted (HF3-16). When the tests are the
same but the plan was made for another revision of the harness (the *Version* of its *Cover*),
the results were measured on another article: `plan of an older revision`, not counted (HF3-18).
When the harness or its sidecar changed after the export that wrote the plan, its results are
marked as written for the harness as it was (HF5-05), unless only the change register changed:
then the next export carries them over (`hds.ods.carry.carries_plan`), and the note says so
(HF8-12). The same when the plan was written by another version of HDS and the harness and its
tests are the same (V645-U-01). When something else changed (the design, a config or library
file, another output), the note gives that reason and the copy that an export with --force
keeps (`hds.ods.carry.carry_reason`); when the plan holds no result, it names the newest copy
of an earlier plan that holds some (`<stem>.results-<date>.ods`).

When the team gives its own words for a passed and a failed test (`plan.json` `result_words`,
roadmap R143, for example PASS and FAIL), each test is counted by the first word of its result
(`hds.config.ResultWords`): `6 passed, 1 failed, 1 other ("TBD" 1), 2 not written of 10`, so
that a failed test is counted where people look and "8 of 8 written" is not read as "8 passed".
A test written in several rows counts with the result written lowest in the sheet (the retest
after rework). The words are the team's; without the key nothing is judged, as above.
Nothing is stored and nothing is written: the count is made from the person's own spreadsheet
each time."""

from __future__ import annotations

import datetime as _dt
import os
import shutil
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from hds.adapter import HarnessView
from hds.config import Config, ResultWords, result_words
from hds.odf_read import OdsError, ods_rows, ods_sheet_names
from hds.ods.plan import (
    CONTINUITY,
    ISOLATION,
    TEST,
    TEST_HEAD,
    TO_FILL,
    continuity_body,
    tool_texts,
)

# The states, in the order a person must act on them; WRITTEN reads "N of M written".
NOT_EXPORTED = "not exported"
UNREADABLE = "cannot be read"
CHANGED = "plan changed since export"
OLD_REVISION = "plan of an older revision"
NO_TESTS = "no tests"
WRITTEN = "written"
STATES = (NOT_EXPORTED, UNREADABLE, CHANGED, OLD_REVISION, NO_TESTS, WRITTEN)

TOOL_COLUMNS = len(TEST_HEAD) - 2  # Test to Expected; Result and Checked by are the person's
TOOL_HEAD = TEST_HEAD[:TOOL_COLUMNS]
RESULT_HEAD = "Result"
CHECKED_HEAD = "Checked by"
EXPECTED = TEST_HEAD.index("Expected")
TESTS = (CONTINUITY, ISOLATION)
COVER, VERSION = "Cover", "Version"  # the sheet and label of the revision (hds.ods.layout53)
CELL_TEXTS = 3  # the Result texts shown in the cell; the note lists all of them
TEXT_CHARS = 24  # a longer Result text is cut in the cell
HARNESS_CHANGED = "harness changed since this plan"  # HF5-05
# the note when only the change register changed since the plan, so its results stay (HF8-12)
REGISTER_ONLY = (
    "only the change register changed since this plan; the next export carries the results over"
)
# where the list of the tests to repeat is, after the counts of a changed plan (R168)
RETEST_HINT = "see the retest list"
# the note when the plan was written by another version of HDS and the harness and its tests are
# the same, so its results stay (V645-U-01)
VERSION_ONLY = (
    "written by {old}; the harness and its tests are the same, so the next export carries the "
    "results over"
)
# the note when the next export does not carry the results over for another reason (V645-U-01)
NOT_CARRIED = (
    "the next export does not carry the results over: {reason}; with --force it keeps this "
    "plan as {copy}"
)
# where the results of an earlier plan are when the plan holds none (V645-U-01)
KEPT_COPY = "earlier results are in the kept copy {name}"
SPREADSHEET_COPIES = (".xlsx", ".xls")  # where results may be when the .ods holds none (HF3-26)


@dataclass(frozen=True)
class PlanResults:
    """What the *Test* sheet of the plan of one harness holds. `written` and `total` count the
    tests of the plan (also for CHANGED, where they are the tests of the old plan); `texts` each
    distinct *Result* text with its count, the most frequent first; `revision` the revision of
    the plan for OLD_REVISION (empty: the plan has none)."""

    state: str
    written: int = 0
    total: int = 0
    note: str = ""
    texts: tuple[tuple[str, int], ...] = ()
    revision: str = ""
    # the harness or its sidecar changed after the export that wrote the plan (HF5-05): the
    # written results are for the harness as it was
    harness_changed: bool = False
    # the team's words (plan.json result_words, R143) and the written tests that count as passed
    # and as failed by them; None without the words (nothing judged)
    words: ResultWords | None = None
    passed: int | None = None
    failed: int | None = None
    # CHANGED: the new, changed, gone and renamed tests of the harness against the plan (R168,
    # `hds.ods.retest`; renamed: only the signal name changed, CHKG-03); None for the other states
    retest: tuple[int, int, int, int] | None = None

    @property
    def judged(self) -> bool:
        """The tests are counted by the team's words (R143)."""
        return self.passed is not None and self.failed is not None

    @property
    def other(self) -> int:
        """The written tests whose result is no word of the team (0 without the words)."""
        return self.written - (self.passed or 0) - (self.failed or 0) if self.judged else 0

    @property
    def counted(self) -> bool:
        """The tests of the plan are those of the harness: its counts go into a total."""
        return self.state == WRITTEN

    def text(self) -> str:
        """The cell of the status table: `12 of 40 written: "PASS" 11, "FAIL" 1`, or the state."""
        if self.state == WRITTEN:
            text = self.counts_text() if self.judged else None
            text = text or f"{self.written} of {self.total} written{self._texts_cell()}"
        elif self.state == OLD_REVISION:
            plan = f"rev {self.revision}" if self.revision else "no revision"
            text = self.counts_text() or f"{self.written} of {self.total} written"
            text = f"{text} (plan of {plan})"
        elif self.state == CHANGED and self.retest is not None:
            return f"{self.state}: {self.retest_text()}; {RETEST_HINT}"
        else:
            return self.state
        return f"{text} ({HARNESS_CHANGED})" if self.harness_changed else text

    def retest_text(self) -> str:
        """`3 new, 2 changed, 1 gone tests` for CHANGED (R168), with `4 renamed` before `gone`
        when a test is renamed (CHKG-03); else empty."""
        if self.retest is None:
            return ""
        new, changed, gone, renamed = self.retest
        more = f"{renamed} renamed, " if renamed else ""
        return f"{new} new, {changed} changed, {more}{gone} gone tests"

    def counts_text(self) -> str:
        """`6 passed, 1 failed, 1 other ("TBD" 1), 2 not written of 10` by the team's words
        (R143): passed and failed always, other (with its texts) and not written when there are
        some; empty without the words."""
        if not self.judged:
            return ""
        parts = [f"{self.passed} passed", f"{self.failed} failed"]
        if self.other:
            others = [(t, n) for t, n in self.texts if self.kind(t) == "other"]
            shown = [f'"{_cut(t)}" {n}' for t, n in others[:CELL_TEXTS]]
            if len(others) > CELL_TEXTS:
                more = len(others) - CELL_TEXTS
                shown.append(f"{more} more text{'' if more == 1 else 's'}")
            parts.append(f"{self.other} other" + (f" ({', '.join(shown)})" if shown else ""))
        if self.total > self.written:
            parts.append(f"{self.total - self.written} not written")
        return f"{', '.join(parts)} of {self.total}"

    def kind(self, text: str) -> str:
        """What the *Result* text counts as by the team's words: `passed`, `failed` or
        `other`; empty without the words (R143)."""
        return self.words.kind(text) if self.words is not None else ""

    def _texts_cell(self) -> str:
        if not self.texts:
            return ""
        shown = [f'"{_cut(t)}" {n}' for t, n in self.texts[:CELL_TEXTS]]
        more = len(self.texts) - CELL_TEXTS
        if more > 0:
            shown.append(f"{more} more text{'' if more == 1 else 's'}")
        return ": " + ", ".join(shown)

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"status": self.state, "written": self.written, "total": self.total}
        if self.texts:
            out["results"] = dict(self.texts)
        if self.judged:
            out["passed"], out["failed"], out["other"] = self.passed, self.failed, self.other
            out["not_written"] = self.total - self.written
        if self.state == OLD_REVISION:
            out["plan_revision"] = self.revision or None
        if self.harness_changed:
            out["harness_changed"] = True
        if self.retest is not None:
            new, changed, gone, renamed = self.retest
            out["retest"] = {"new": new, "changed": changed, "gone": gone}
            if renamed:
                out["retest"]["renamed"] = renamed
        if self.note:
            out["note"] = self.note
        return out


def _cut(text: str) -> str:
    one = " ".join(text.split())
    return one if len(one) <= TEXT_CHARS else one[: TEXT_CHARS - 1] + "…"


def texts_note(texts: Sequence[tuple[str, int]]) -> str:
    """`Result texts: "PASS" 6, "FAIL 0.0 MOhm" 1 (not judged by the tool)`."""
    listed = ", ".join(f'"{" ".join(t.split())}" {n}' for t, n in texts)
    return f"Result texts: {listed} (not judged by the tool)"


def plan_path(folder: str | Path, stem: str) -> Path:
    """The plan of the harness `stem` in the outputs folder `folder`."""
    return Path(folder) / f"{stem}.ods"


def output_places(folder: str | Path) -> list[Path] | None:
    """Where the outputs of the harnesses of the project `folder` can be (HF3-19): `folder`
    itself, then its direct subfolders that are not hidden and not `config/`, by name; None when
    the folder cannot be listed. The kind of each entry comes with the listing (`os.scandir`), so
    a folder of a few hundred files is not asked for each one again (LAG-04)."""
    root = Path(folder)
    try:
        with os.scandir(root) as entries:
            subs = [
                e.name
                for e in entries
                if not e.name.startswith(".") and e.name != "config" and e.is_dir()
            ]
    except OSError:
        return None
    return [root, *sorted(root / n for n in subs)]


def outputs_folder(folder: str | Path, stem: str, places: Sequence[Path] | None = None) -> Path:
    """The outputs folder of the last export of the harness `stem` of the project `folder`
    (HF3-19): `folder` itself or one of its direct subfolders (`out/`, `outputs/`; not hidden,
    not `config/`) that holds `<stem>.provenance.json`, the newest when several do; else the one
    that holds the plan `<stem>.ods` (`folder` first); else `folder`. `places`: the
    `output_places` of `folder` when the caller has them (one listing for all harnesses)."""
    from hds.provenance import provenance_path

    root = Path(folder)
    found = output_places(root) if places is None else list(places)
    if found is None:
        return root
    places = found
    stamped: list[tuple[int, int, Path]] = []
    for k, place in enumerate(places):
        try:
            stamped.append((provenance_path(place, stem).stat().st_mtime_ns, -k, place))
        except OSError:
            continue
    if stamped:
        return max(stamped)[2]
    return next((p for p in places if plan_path(p, stem).is_file()), root)


def expected_rows(view: HarnessView) -> list[tuple[str, ...]]:
    """The tool cells (*Test* to *Expected*) of each row of the *Test* sheet of the harness now,
    as text, as a reader of the `.ods` file sees them."""
    return [tool_texts(row) for row in continuity_body(view)]


@dataclass(frozen=True)
class _Row:
    number: int  # the row number in the sheet
    tool: tuple[str, ...]  # the cells of the tool columns, in the order of TOOL_HEAD
    result: str
    checked: str = ""  # the cell Checked by ("" without the column)


def _sheet_rows(path: Path) -> list[_Row]:
    """The rows under the column headings of the *Test* sheet. The columns are found by their
    headings (a column the person inserted is skipped). Raises OdsError when the sheet has no
    row of headings or no column *Result*."""
    rows = list(ods_rows(path, TEST))
    heads = [{c.strip() for c in cells} for _, cells in rows]
    start = next((k for k, h in enumerate(heads) if h.issuperset(TOOL_HEAD)), None)
    if start is None:
        raise OdsError(f"{path.name}: the sheet {TEST} has no row of column headings.")
    names = [c.strip() for c in rows[start][1]]
    if RESULT_HEAD not in names:
        raise OdsError(f"{path.name}: the sheet {TEST} has no column {RESULT_HEAD}.")
    tool_at = [names.index(h) for h in TOOL_HEAD]
    result_at = names.index(RESULT_HEAD)
    checked_at = names.index(CHECKED_HEAD) if CHECKED_HEAD in names else None

    def cell(cells: list[str], i: int) -> str:
        return cells[i].strip() if i < len(cells) else ""

    body = []
    for n, cells in rows[start + 1 :]:
        tool = tuple(cell(cells, i) for i in tool_at)
        if any(tool):
            checked = cell(cells, checked_at) if checked_at is not None else ""
            body.append(_Row(n, tool, cell(cells, result_at), checked))
    return body


def _rows_text(numbers: Sequence[int]) -> str:
    return ("row " if len(numbers) == 1 else "rows ") + ", ".join(map(str, numbers))


def _plan_revision(path: Path) -> str | None:
    """The *Version* of the *Cover* of the plan (empty: the plan has none, `to fill in`); None
    when the plan has no such cell (a plan made before the 5.3 layout): not compared."""
    try:
        for _, cells in ods_rows(path, COVER):
            names = [c.strip() for c in cells]
            if VERSION in names:
                after = [c for c in names[names.index(VERSION) + 1 :] if c]
                value = after[0] if after else ""
                return "" if value == TO_FILL else value
    except (OSError, OdsError):
        return None
    return None


def _elsewhere(path: Path) -> str:
    """Where results may be when the plan holds none (HF3-26): a spreadsheet copy next to it
    (`W101.xlsx`) or a copied sheet (`Test (2)`). Empty when there is none."""
    for suffix in SPREADSHEET_COPIES:
        other = path.with_suffix(suffix)
        if other.is_file():
            return f"results may be in {other.name}; save it as .ods ({path.name}) to count them"
    if path.is_file():
        try:
            names = ods_sheet_names(path)
        except (OSError, OdsError):
            return ""
        copies = [n for n in names if n != TEST and n.startswith(TEST)]
        if copies:
            return (
                f"results may be in the sheet {copies[0]} of {path.name}; only the sheet "
                f"{TEST} is counted"
            )
    kept = kept_copy(path)
    return KEPT_COPY.format(name=kept.name) if kept is not None else ""


_COPIES: dict[Path, tuple[int, dict[str, list[Path]]]] = {}  # folder -> (its mtime, copies)


def kept_copy(path: str | Path) -> Path | None:
    """The newest copy `<stem>.results-<date>.ods` of an earlier plan next to the plan `path`
    that holds a written result (`keep_old_plan`, V645-U-01); None when there is none. The
    folder is listed once while it does not change (the status asks for each harness)."""
    p = Path(path)
    try:
        stamp = p.parent.stat().st_mtime_ns
        cached = _COPIES.get(p.parent)
        if cached is None or cached[0] != stamp:
            found: dict[str, list[Path]] = {}
            with os.scandir(p.parent) as entries:
                for e in entries:
                    stem, dot, rest = e.name.partition(".results-")
                    if dot and rest.endswith(".ods"):
                        found.setdefault(stem, []).append(Path(e.path))
            _COPIES[p.parent] = cached = (stamp, found)
        copies = sorted(cached[1].get(p.stem, []), key=lambda c: c.stat().st_mtime_ns)
    except OSError:
        return None
    return next((c for c in reversed(copies) if written_results(c)), None)


def _join(*notes: str) -> str:
    return "; ".join(n for n in notes if n)


def plan_results(
    view: HarnessView, folder: str | Path, config: Config | None = None
) -> PlanResults:
    """The written results of the plan of `view` in the outputs folder `folder` (see the
    module). The team's words for a test result (R143) come from `config` (default: the config
    of the view). Reads only."""
    path = plan_path(folder, view.name)
    if not path.is_file():
        return PlanResults(NOT_EXPORTED, note=_elsewhere(path))
    try:
        rows = _sheet_rows(path)
    except (OSError, OdsError) as exc:
        return PlanResults(UNREADABLE, note=_join(" ".join(str(exc).split()), _elsewhere(path)))
    expected = list(dict.fromkeys(expected_rows(view)))
    known = set(expected)
    found = {r.tool for r in rows}
    test_rows = [r for r in rows if r.tool[EXPECTED] in TESTS]
    texts = Counter(r.result for r in test_rows if r.result)
    order = tuple(sorted(texts.items(), key=lambda kv: (-kv[1], kv[0])))
    if any(t not in found for t in expected) or any(r.tool not in known for r in test_rows):
        written = sum(bool(r.result) for r in test_rows)
        note = (
            f"{path.name}: the tests of the harness changed since the plan was exported "
            f"({written} of {len(test_rows)} results written for the old tests); export again "
            f"(it keeps a copy of the old plan with its results: {path.stem}.results-<date>.ods) "
            "and write the results for the new tests; the retest list says which tests are new, "
            f"changed or gone (plan {view.path.name if view.path else view.name} --retest, or "
            "File > Retest list…)"
        )
        from hds.ods.retest import repeat_counts  # it reads the plan with this module

        retest = repeat_counts(rows, view)
        return PlanResults(CHANGED, written, len(test_rows), note, order, retest=retest)
    if not any(t[EXPECTED] in TESTS for t in expected):
        return PlanResults(NO_TESTS)
    words = result_words(view.config if config is None else config)
    found_results = _counted(view, path, rows, expected, order, words)
    if found_results.written:
        return _carry_note(view, Path(folder), path, found_results)
    return found_results


def _carry_note(view: HarnessView, folder: Path, path: Path, found: PlanResults) -> PlanResults:
    """`found` with the note on the written results when the harness, an input or the version
    of HDS changed after the export that wrote the plan at `path`: the next export carries them
    over (HF8-12, V645-U-01), or why not (`hds.ods.carry.carry_reason`); marked as written for
    the harness as it was when its design changed (HF5-05)."""
    from hds.ods.carry import carries_plan, carry_reason  # they read the plan with this module
    from hds.provenance import DESIGN_CHANGED, provenance_path, read_quietly, version_change

    doc = read_quietly(provenance_path(folder, view.name))
    if doc is None or not (_inputs_changed(view, doc) or version_change(doc)):
        return found
    carry = carries_plan(folder, view)
    if carry is not None and carry.written:  # the decision of the export (HF8-12)
        text = VERSION_ONLY.format(old=carry.old_version) if carry.old_version else REGISTER_ONLY
        return replace(found, note=_join(f"{path.name}: {text}", found.note))
    reason = carry_reason(folder, view)
    if not reason:
        return found
    if reason.endswith(DESIGN_CHANGED):
        note = f"{path.name}: {reason}; its results were written for the harness as it was"
        return replace(found, harness_changed=True, note=_join(note, found.note))
    note = NOT_CARRIED.format(reason=reason, copy=f"{path.stem}.results-<date>.ods")
    return replace(found, note=_join(f"{path.name}: {note}", found.note))


def _inputs_changed(view: HarnessView, doc: dict[str, Any]) -> bool:
    """True when an input file of `view` differs from those of the provenance `doc`."""
    from hds.provenance import view_inputs

    then = {
        (str(x.get("role", "")), str(x.get("file"))): x.get("sha256")
        for x in doc.get("inputs") or []
        if isinstance(x, dict)
    }
    try:
        now = {(i.role, i.file): i.sha256 for i in view_inputs(view)}
    except (OSError, ValueError):
        return False
    return then != now


def harness_changed_since(view: HarnessView, folder: str | Path) -> bool:
    """True when the harness file or its sidecar differs from the inputs that the provenance
    file of the last export into `folder` recorded (HF5-05). False without a provenance file
    (a plan made by `plan` alone) or when it cannot be read."""
    from hds.provenance import provenance_path, read_provenance, view_inputs

    prov = provenance_path(Path(folder), view.name)
    if not prov.is_file():
        return False
    roles = ("harness", "sidecar")
    try:
        then = {
            (str(x.get("role", "")), str(x.get("file"))): x.get("sha256")
            for x in read_provenance(prov).get("inputs") or []
            if x.get("role") in roles
        }
        now = {(i.role, i.file): i.sha256 for i in view_inputs(view) if i.role in roles}
    except (OSError, ValueError):
        return False
    return then != now


def _counted(
    view: HarnessView,
    path: Path,
    rows: list[_Row],
    expected: list[tuple[str, ...]],
    order: tuple[tuple[str, int], ...],
    words: ResultWords | None,
) -> PlanResults:
    """The plan holds the rows of the harness (`expected`): count the tests, name the repeated
    and the extra rows, and compare the revision of the plan with the harness."""
    want = [t for t in expected if t[EXPECTED] in TESTS]
    test_rows = [r for r in rows if r.tool[EXPECTED] in TESTS]
    last = {r.tool: r.result for r in sorted(test_rows, key=lambda r: r.number) if r.result}
    written = sum(t in last for t in want)
    judged: dict[str, Any] = {}
    if words is not None:
        kinds = Counter(words.kind(last[t]) for t in want if t in last)
        judged = {"words": words, "passed": kinds["passed"], "failed": kinds["failed"]}
    seen: Counter[tuple[str, ...]] = Counter(r.tool for r in test_rows)
    repeated = [r.number for r in test_rows if seen[r.tool] > 1]
    known = set(expected)
    extra = [r.number for r in rows if r.tool not in known]
    notes = [texts_note(order) if len(order) > CELL_TEXTS else ""]
    if repeated:
        once = "each test counts once"
        if words is not None:
            once += ", with the result written lowest in the sheet"
        notes.append(f"{_rows_text(repeated)} repeat a test; {once}")
    if extra:
        notes.append(f"{_rows_text(extra)} of {TEST} are no rows of the export; not counted")
    if not written:
        notes.append(_elsewhere(path))
    now = _harness_revision(view)
    planned = _plan_revision(path)
    if planned is not None and planned != now:
        then = f"revision {planned}" if planned else "no revision"
        notes.insert(
            0,
            f"{path.name} is the plan of {then}, the harness is now "
            f"{f'revision {now}' if now else 'without a revision'}: the results were written "
            "for the article of the plan; export the plan of this revision and test it",
        )
        return PlanResults(
            OLD_REVISION, written, len(want), _join(*notes), order, planned, **judged
        )
    return PlanResults(WRITTEN, written, len(want), _join(*notes), order, **judged)


def _harness_revision(view: HarnessView) -> str:
    from hds.ods.layout53 import latest_revision

    return latest_revision(view) or ""


def results_summary(results: list[PlanResults], places: Sequence[str] = ()) -> str:
    """The total of several harnesses in one line, worded so that it is not read as pass or
    complete (HF3-06): `Test results: 12 of 40 rows filled in, in 2 of 14 plans`, with the plans
    that are not counted (`12 not exported`) and the outputs folders other than the project
    folder (`plans in out/`, HF3-19); empty without any harness. When every counted plan is
    counted by the team's words (`plan.json` `result_words`, R143): `Test results: 12 passed,
    1 failed, 27 not written of 40 tests, in 2 of 14 plans`."""
    if not results:
        return ""
    counted = [r for r in results if r.counted]
    written = sum(r.written for r in counted)
    total = sum(r.total for r in counted)
    other = Counter(r.state for r in results if r.state not in (WRITTEN, NO_TESTS))
    parts = [f"{other[s]} {s}" for s in STATES if other[s]]
    if places:
        parts.append(f"plans in {', '.join(places)}")
    if counted and all(r.judged for r in counted):  # by the team's words (R143)
        plans = f"in {len(counted)} of {len(results)} plans"
        line = f"Test results: {judged_counts(counted)} tests, {plans}"
    elif counted:
        line = (
            f"Test results: {written} of {total} rows filled in, in {len(counted)} of "
            f"{len(results)} plans"
        )
    else:
        line = "Test results: none counted"
    if parts:
        line += f" ({', '.join(parts)})"
    return line


def results_head(results: list[PlanResults]) -> str:
    """The total of several harnesses for a short line, such as the head of the System tab
    (VIS8-01): what decides the work first, the failed count, then the plans counted, with no
    note of the plans that are not (`results_summary` has them): `Tests: 1 failed, 12 passed,
    27 not written of 40, in 2 of 14 plans`, `Tests: 12 of 40 rows filled in, in 2 of 14 plans`
    (a filled-in row is not a passed test, HF3-06), `Tests: none counted`; empty without any
    harness."""
    if not results:
        return ""
    counted = [r for r in results if r.counted]
    plans = f"in {len(counted)} of {len(results)} plans"
    if counted and all(r.judged for r in counted):  # by the team's words (R143)
        return f"Tests: {judged_counts(counted, failed_first=True)}, {plans}"
    if counted:
        written = sum(r.written for r in counted)
        total = sum(r.total for r in counted)
        return f"Tests: {written} of {total} rows filled in, {plans}"
    return "Tests: none counted"


def results_short(results: list[PlanResults]) -> str:
    """The total of several harnesses as a short pair with its number last, for the head of
    the System tab (VIS10-19): `tests passed 16 of 16`, `tests failed 1, passed 12 of 40` (a
    failed test is not read past), `test rows filled in 12 of 40` (a filled-in row is not a
    passed test, HF3-06), `tests: none counted`; empty without any harness. The plans counted,
    the other results and the rows not written are in `results_summary` (the tooltip)."""
    if not results:
        return ""
    counted = [r for r in results if r.counted]
    if not counted:
        return "tests: none counted"
    total = sum(r.total for r in counted)
    if all(r.judged for r in counted):  # by the team's words (R143)
        passed = sum(r.passed or 0 for r in counted)
        failed = sum(r.failed or 0 for r in counted)
        if failed:
            return f"tests failed {failed}, passed {passed} of {total}"
        return f"tests passed {passed} of {total}"
    return f"test rows filled in {sum(r.written for r in counted)} of {total}"


def judged_counts(results: Sequence[PlanResults], failed_first: bool = False) -> str:
    """The counts of several plans by the team's words (R143): `12 passed, 1 failed, 2 other,
    25 not written of 40` (other and not written when there are some)."""
    passed = sum(r.passed or 0 for r in results)
    failed = sum(r.failed or 0 for r in results)
    other = sum(r.other for r in results)
    missing = sum(r.total - r.written for r in results)
    parts = [f"{passed} passed", f"{failed} failed"]
    if failed_first:  # a failed test is not read past (VIS8-01)
        parts.reverse()
    if other:
        parts.append(f"{other} other")
    if missing:
        parts.append(f"{missing} not written")
    return f"{', '.join(parts)} of {sum(r.total for r in results)}"


# ---- the copy of a filled-in plan that a replace keeps (HF3-01, HF3-04) -------------------------
def written_results(path: str | Path) -> int | None:
    """The *Result* cells with text in the test rows of the plan at `path` (0 when there is no
    file); None when the file is not a plan that can be read."""
    p = Path(path)
    if not p.is_file():
        return 0
    try:
        rows = _sheet_rows(p)
    except (OSError, OdsError):
        return None
    return sum(bool(r.result) for r in rows if r.tool[EXPECTED] in TESTS)


def test_carry(
    view: HarnessView, path: str | Path
) -> dict[tuple[str, ...], tuple[str, str]] | None:
    """The *Result* and *Checked by* of each test row of the plan at `path` that holds either,
    by the tool cells of the row (*Test* to *Expected*), for the new plan of `view` to carry over
    (HF7-04, HF8-08; empty when none is written). None when they cannot be carried cell by cell:
    the plan cannot be read, its rows are not exactly the rows of the harness now (a row
    missing, changed, repeated for a retest or added as a note), or it is the plan of another
    revision."""
    p = Path(path)
    if not p.is_file():
        return None
    try:
        rows = _sheet_rows(p)
    except (OSError, OdsError):
        return None
    if Counter(r.tool for r in rows) != Counter(expected_rows(view)):
        return None
    planned = _plan_revision(p)
    if planned is not None and planned != _harness_revision(view):
        return None
    return {r.tool: (r.result, r.checked) for r in rows if r.result or r.checked}


def carried_results(
    view: HarnessView, path: str | Path
) -> dict[tuple[str, ...], tuple[str, str]] | None:
    """`test_carry` when the plan holds a written result (HF7-04); else None."""
    out = test_carry(view, path)
    if not out or not any(result for result, _ in out.values()):
        return None
    return out


def copy_name(path: str | Path, day: _dt.date | None = None) -> Path:
    """`W101.results-2026-12-18.ods` next to the plan `W101.ods` (`-2`, `-3`, ... when a copy of
    that day exists already): a second replace never overwrites the first copy."""
    p = Path(path)
    stamp = (day or _dt.date.today()).isoformat()
    out = p.with_name(f"{p.stem}.results-{stamp}{p.suffix}")
    k = 2
    while out.exists():
        out = p.with_name(f"{p.stem}.results-{stamp}-{k}{p.suffix}")
        k += 1
    return out


def keep_old_plan(path: str | Path, always: bool = False) -> Path | None:
    """Before the plan at `path` is replaced: copy it to `copy_name(path)` when it holds written
    results, cannot be read as a plan, or `always` (an output changed after the export), and
    return the copy; None when nothing was kept."""
    p = Path(path)
    if not p.is_file():
        return None
    written = written_results(p)
    if not always and written == 0:
        return None
    out = copy_name(p)
    shutil.copy2(p, out)
    return out


__all__ = [
    "CHANGED",
    "NOT_EXPORTED",
    "NO_TESTS",
    "OLD_REVISION",
    "UNREADABLE",
    "WRITTEN",
    "PlanResults",
    "carried_results",
    "copy_name",
    "expected_rows",
    "judged_counts",
    "keep_old_plan",
    "kept_copy",
    "outputs_folder",
    "plan_path",
    "plan_results",
    "results_head",
    "results_short",
    "results_summary",
    "test_carry",
    "texts_note",
    "written_results",
]
