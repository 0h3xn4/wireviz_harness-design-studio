# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The values to fill in on the sheet *Review* of a plan, grouped by sheet and column heading
(LAG-08; R-LAG-01 to R-LAG-04), on a copy of the flatsat example and a generated harness.

Up to 6.41 *Review* had one row per `to fill in` cell: for a harness of 184 wires 6,688 rows, half
of the 6.2 MB plan. Now it has one row per sheet and heading: Item names the sheet and its cells as
runs (`Labels E6:E189`), Text the heading and the count. A plan written by 6.41 still opens: the
export over it carries the typed cells as before, and its results, retest and the count of values
to fill in are those of a plan written now."""

from __future__ import annotations

import importlib.util
import re
import shutil
import sys
import zipfile
from collections.abc import Iterator, Sequence
from pathlib import Path

import pytest
from test_hf8_register_plan import BENCH, set_cells
from test_plan_results import edit_test_sheet

import hds.ods.plan.workbook as workbook
import hds.ods.verify.other_sheets as verify_sheets
from hds.adapter import HarnessView, load_harness
from hds.drc import DrcReport
from hds.export import ExportResult, export_harness
from hds.odf_read import ods_rows
from hds.ods import (
    TO_FILL,
    PlanResults,
    cell_runs,
    plan_results,
    plan_value_count,
    plan_values,
    read_retest,
    verify_plan,
    write_plan,
)
from hds.ods.odf import Cell
from hds.ods.plan import CELL, OLD_VALUE_KIND, VALUES_KIND, Body, Value, plan_bytes, sources

needs_dot = pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz dot is missing")
ROOT = Path(__file__).resolve().parents[1]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"
GENERATOR = ROOT / "tests" / "project_generator.py"
SV003 = "- version: SV003\n  date: '2026-12-20'\n  by: EXAMPLE\n  text: typo fix (EXAMPLE)\n"


def _content(data: bytes) -> str:
    import io

    with zipfile.ZipFile(io.BytesIO(data)) as z:
        return z.read("content.xml").decode("utf-8")


def _sheet_xml(content: str, name: str) -> str:
    start = content.index(f'<table:table table:name="{name}"')
    return content[start : content.index("</table:table>", start)]


def _rows(path: Path, sheet: str) -> list[list[str]]:
    return [cells for _, cells in ods_rows(path, sheet)]


def _open_cells(path: Path) -> list[tuple[str, str]]:
    """Each cell of the plan that reads `to fill in`, read from the file: (sheet, `E6`)."""
    out = []
    content = _content(path.read_bytes())
    for name in re.findall(r'<table:table table:name="([^"]+)"', content):
        for n, cells in ods_rows(path, name):
            for c, text in enumerate(cells):
                if text == TO_FILL:
                    out.append((name, f"{_letters(c)}{n}"))
    return out


def _letters(c: int) -> str:
    name, c = "", c + 1
    while c:
        c, r = divmod(c - 1, 26)
        name = chr(65 + r) + name
    return name


def _expand(runs: str) -> list[str]:
    """The cells of `E6:E8, E10` one by one."""
    out = []
    for part in runs.split(", "):
        first, _, last = part.partition(":")
        col = first.rstrip("0123456789")
        a = int(first[len(col) :])
        b = int(last[len(col) :]) if last else a
        out += [f"{col}{r}" for r in range(a, b + 1)]
    return out


def _view(work: Path, name: str = "W201") -> HarnessView:
    return load_harness(work / f"{name}.yml", None, work / "config")


@pytest.fixture
def work(tmp_path: Path) -> Path:
    root = tmp_path / "fs"
    shutil.copytree(FLATSAT, root)
    side = root / "W201.meta.yaml"  # some values to fill in: no label of the harness, no part
    text = side.read_text(encoding="utf-8").replace("  label: W201 (EXAMPLE)\n", "", 1)
    side.write_text(text, encoding="utf-8")
    return root


# ---- the plan of 6.41: one row of Review per open cell (the code of 6.41, kept for the tests) --
def _review_641(
    view: HarnessView, report: DrcReport, values: Sequence[tuple[str, str, str]]
) -> Body:
    rows: list[tuple[Value, ...]] = []
    for f in report.findings:
        rows.append((f.severity, f.target, f.rule_id, f.requirement, f.message))
    for f in report.waived:
        rows.append(("waived", f.target, f.rule_id, f.requirement,
                     f"{f.message} Waived because: {f.waiver_reason}"))  # fmt: skip
    for w in report.ignored_waivers:
        rows.append(("waiver without effect", w.waiver.target, w.waiver.rule_id, "",
                     f"{w.why} (reason given: {w.waiver.reason})"))  # fmt: skip
    for n in report.not_checked:
        rows.append(("not checked", "", n.rule_id, n.requirement, n.reason))
    for m in report.notes:  # 6.46: the notes on the method, in a plan of 6.41 style too
        rows.append(("note on the method", "", m.rule_id, m.requirement, m.text))
    for sheet, cell, heading in values:
        rows.append((OLD_VALUE_KIND, f"{sheet} {cell}", "", "", heading))
    for item, text in sources(view):
        rows.append(("source", item, "", "", text))
    return [tuple(Cell(v, CELL) for v in row) for row in rows]


def _open_rows_641(open_cells: list[tuple[str, str, str]]) -> list[tuple[str, ...]]:
    return [(OLD_VALUE_KIND, f"{s} {cell}", "", "", h) for s, cell, h in open_cells]


def _write_as_641(mp: pytest.MonkeyPatch) -> None:
    mp.setattr(workbook, "review_body", _review_641)
    mp.setattr(verify_sheets, "_open_rows", _open_rows_641)


@pytest.fixture
def as_641(monkeypatch: pytest.MonkeyPatch) -> Iterator[pytest.MonkeyPatch]:
    """Write (and check) plans as 6.41 did, until `as_641.undo()`."""
    _write_as_641(monkeypatch)
    yield monkeypatch


def _export(work: Path, out: str = "out") -> ExportResult:
    return export_harness(work / "W201.yml", work / out, config_dir=work / "config")


# ---- R-LAG-01: one row per sheet and heading ----------------------------------------------------
def test_review_has_one_row_per_sheet_and_heading(work: Path, tmp_path: Path) -> None:
    view = _view(work)
    plan = write_plan(view, tmp_path / "W201.ods")
    rows = [r for r in _rows(plan, "Review") if r and r[0] == VALUES_KIND]
    assert not [r for r in _rows(plan, "Review") if r and r[0] == OLD_VALUE_KIND]
    values = plan_values(view)
    groups = list(dict.fromkeys((sheet, heading) for sheet, _, heading, _ in values))
    assert len(rows) == len(groups) > 1
    for row, (sheet, heading) in zip(rows, groups, strict=True):
        cells = [c for s, c, h, _ in values if (s, h) == (sheet, heading)]
        assert row[1] == f"{sheet} {cell_runs(cells)}"
        assert row[2:4] == ["", ""]
        noun = "cell" if len(cells) == 1 else "cells"
        assert row[4] == f"{heading}: {len(cells)} {noun}"
    assert verify_plan(plan, view) == []


def test_each_open_cell_is_found_from_its_row(work: Path, tmp_path: Path) -> None:
    """The human factor: the AIT engineer goes from the row to each cell (the Name Box takes
    `E6:E189`); every cell that reads `to fill in` is in exactly one row, none is made up."""
    view = _view(work)
    plan = write_plan(view, tmp_path / "W201.ods")
    named = []
    for row in _rows(plan, "Review"):
        if row and row[0] == VALUES_KIND:
            for sheet in sorted({s for s, _ in _open_cells(plan)}, key=len, reverse=True):
                if row[1].startswith(f"{sheet} "):
                    named += [(sheet, c) for c in _expand(row[1][len(sheet) + 1 :])]
                    break
    found = [(s, c) for s, c in _open_cells(plan) if s not in ("Review", "Start here")]
    assert sorted(named) == sorted(found)
    assert len(named) == len(set(named)) == plan_value_count(view)
    total = sum(
        int(r[4].rsplit(": ", 1)[1].split()[0])
        for r in _rows(plan, "Review")
        if r[0] == VALUES_KIND
    )
    assert total == len(named)


def test_runs_join_the_rows_of_one_column() -> None:
    assert cell_runs(["E6", "E7", "E8", "E10", "F2", "F3"]) == "E6:E8, E10, F2:F3"
    assert cell_runs(["AA9"]) == "AA9"


def test_the_check_finds_a_changed_grouped_row(work: Path, tmp_path: Path) -> None:
    view = _view(work)
    plan = write_plan(view, tmp_path / "W201.ods")
    rows = [r for r in _rows(plan, "Review") if r and r[0] == VALUES_KIND]
    content = _content(plan.read_bytes())
    old = f">{rows[0][4]}<"
    assert content.count(old) == 1
    with zipfile.ZipFile(plan) as z:
        items = [(i, z.read(i.filename)) for i in z.infolist()]
    with zipfile.ZipFile(plan, "w") as z:
        for info, data in items:
            if info.filename == "content.xml":
                data = data.replace(old.encode(), b">Label: 99 cells<")
            z.writestr(info, data)
    assert any(p.startswith("Review E") for p in verify_plan(plan, view))


# ---- R-LAG-02: the plan of a big harness is about half the size ---------------------------------
def test_the_plan_of_a_big_harness_is_half_the_size(
    tmp_path: Path, as_641: pytest.MonkeyPatch
) -> None:
    spec = importlib.util.spec_from_file_location(
        "gen_lag08", ROOT / "tests" / "project_generator.py"
    )
    assert spec is not None and spec.loader is not None
    gen = importlib.util.module_from_spec(spec)
    sys.modules["gen_lag08"] = gen
    spec.loader.exec_module(gen)
    gen.MIN_WIRES = gen.MAX_WIRES = 184
    gen.write(tmp_path, gen.Size(blocks=2, subsystems=1, harnesses=1, pairs=0, open=0))
    [yml] = sorted(tmp_path.glob("*.yml"))
    view = load_harness(yml, None, tmp_path / "config")
    then = _content(plan_bytes(view))
    as_641.undo()
    now = _content(plan_bytes(view))
    assert len(_sheet_xml(then, "Review")) > 40 * len(_sheet_xml(now, "Review"))
    assert len(now) < 0.6 * len(then)
    # the other sheets are the same
    assert then.replace(_sheet_xml(then, "Review"), "") == now.replace(
        _sheet_xml(now, "Review"), ""
    )


# ---- R-LAG-03: a plan of 6.41 that people filled in --------------------------------------------
@needs_dot
def test_a_filled_plan_of_641_carries_as_a_plan_of_now(
    work: Path, as_641: pytest.MonkeyPatch
) -> None:
    for out in ("old", "new"):
        if out == "new":
            as_641.undo()
            side = work / "W201.meta.yaml"
            side.write_text(
                side.read_text(encoding="utf-8").replace(SV003, "", 1), encoding="utf-8"
            )
        first = _export(work, out)
        assert first.plan_problems == []
        plan = work / out / "W201.ods"
        kinds = {r[0] for r in _rows(plan, "Review") if r}
        assert (OLD_VALUE_KIND in kinds) == (out == "old")
        edit_test_sheet(plan, ["pass", "pass"])
        set_cells(plan, "Workmanship", BENCH)
        side = work / "W201.meta.yaml"
        text = side.read_text(encoding="utf-8").replace("layout:\n", f"{SV003}layout:\n", 1)
        side.write_text(text, encoding="utf-8")
        if out == "old":
            as_641.undo()
        result = _export(work, out)
        assert result.refused == [] and result.plan_problems == [] and result.failed == []
        assert (result.carried, result.carried_cells, result.not_carried) == (2, 3, "")
        assert {r[0] for r in _rows(plan, "Review") if r} >= {VALUES_KIND}
        assert OLD_VALUE_KIND not in {r[0] for r in _rows(plan, "Review") if r}
        if out == "old":
            _write_as_641(as_641)


@needs_dot
def test_a_text_typed_into_an_old_row_is_still_named(
    work: Path, as_641: pytest.MonkeyPatch
) -> None:
    _export(work)
    plan = work / "out" / "W201.ods"
    rows = list(ods_rows(plan, "Review"))
    n = next(n for n, cells in rows if cells and cells[0] == OLD_VALUE_KIND)
    edit_test_sheet(plan, ["pass"])
    set_cells(plan, "Review", {(n, 3): "asked the supplier (EXAMPLE)"})
    side = work / "W201.meta.yaml"
    text = side.read_text(encoding="utf-8").replace("layout:\n", f"{SV003}layout:\n", 1)
    side.write_text(text, encoding="utf-8")
    as_641.undo()
    result = _export(work)
    assert result.refused == [] and result.plan_problems == []
    assert result.not_carried == f"Review C{n}"


# ---- R-LAG-04: results, retest and the count read a plan of 6.41 as one of now ------------------
@needs_dot
def test_results_retest_and_count_are_the_same_for_old_and_new_plans(
    work: Path, as_641: pytest.MonkeyPatch
) -> None:
    _export(work, "old")
    as_641.undo()
    _export(work, "new")
    view = _view(work)
    for out in ("old", "new"):
        edit_test_sheet(work / out / "W201.ods", ["pass", "fail"])
    old, new = plan_results(view, work / "old"), plan_results(view, work / "new")

    def seen(r: PlanResults) -> tuple[object, ...]:
        return (r.state, r.written, r.total, r.texts, r.harness_changed, r.retest)

    assert seen(old) == seen(new)
    assert old.written == 2
    retest_old = read_retest(view, work / "old" / "W201.ods")
    retest_new = read_retest(view, work / "new" / "W201.ods")
    assert retest_old.rows == retest_new.rows
    count = plan_value_count(view)
    for out in ("old", "new"):
        open_cells = [
            (s, c) for s, c in _open_cells(work / out / "W201.ods") if s not in ("Review",)
        ]
        assert len(open_cells) == count == len(plan_values(view))
