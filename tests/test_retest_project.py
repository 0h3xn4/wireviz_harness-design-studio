# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The tests to repeat of every harness of a project (roadmap R180, `read_project_retest`,
`plan --retest --project DIR`, the sheet *Retest* of the project report): R168's comparison for
each harness with a filled-in plan, one row for every harness, also those without a plan with
results and those whose plan is up to date, so that the list is visibly complete. Nothing is
carried over (decision D2 of ROADMAP-6.41). EXAMPLE values only."""

from __future__ import annotations

import datetime as dt
import shutil
from pathlib import Path

import pytest
from test_plan_results import edit_test_sheet

from hds.adapter import load_harness
from hds.cli import main
from hds.odf_read import ods_rows, ods_sheet_names
from hds.ods import read_project_retest, write_plan
from hds.ods.retest import COMPARED, NO_PLAN, PROJECT_HEAD, UNREADABLE
from hds.project_report import read_report, write_report

# three nets J1.n to J2.n through W1: 3 continuity tests, 3 isolation tests
THREE = """\
connectors:
  J1: {pins: [1, 2, 3, 4], pinlabels: [PWR, RTN, SIG, SPARE]}
  J2: {pins: [1, 2, 3, 4], pinlabels: [PWR, RTN, SIG, SPARE]}
cables:
  W1: {wirecount: 3, colors: [RD, BK, WH], gauge: 0.5 mm2, length: 1, length_unit: m}
connections:
  - - J1: [1-3]
    - W1: [1-3]
    - J2: [1-3]
"""
# the far end of wire 3 moved from J2 pin 3 to the free pin 4 (a rework at a box connector)
MOVED = THREE.replace("    - J2: [1-3]", "    - J2: [1, 2, 4]")
RESULTS = ["PASS"] * 6


def _harness(root: Path, stem: str, plan: bool, results: bool) -> Path:
    yml = root / f"{stem}.yml"
    yml.write_text(THREE.replace("W1:", f"{stem}C:").replace("- W1", f"- {stem}C"), "utf-8")
    if plan:
        write_plan(load_harness(yml), root / f"{stem}.ods")
        if results:
            edit_test_sheet(root / f"{stem}.ods", RESULTS)
    return yml


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """W001 (filled plan, then reworked), W002 (filled plan, unchanged), W003 (not exported),
    W004 (a plan without a result)."""
    root = tmp_path / "project"
    root.mkdir()
    w1 = _harness(root, "W001", plan=True, results=True)
    _harness(root, "W002", plan=True, results=True)
    _harness(root, "W003", plan=False, results=False)
    _harness(root, "W004", plan=True, results=False)
    w1.write_text(w1.read_text("utf-8").replace("    - J2: [1-3]", "    - J2: [1, 2, 4]"), "utf-8")
    return root


def test_every_harness_is_listed_with_its_state(project: Path) -> None:
    found = read_project_retest(project)
    assert [(r.file, r.state) for r in found.rows] == [
        ("W001.yml", COMPARED),
        ("W002.yml", COMPARED),
        ("W003.yml", NO_PLAN),
        ("W004.yml", NO_PLAN),
    ]
    w1, w2, w3, w4 = found.rows
    assert w1.state_text() == "1 new, 3 changed, 1 gone, 2 unchanged tests"
    assert w1.to_repeat == 4 and w1.changed
    assert w2.state_text() == "plan up to date (6 unchanged tests)"
    assert not w2.changed and w2.to_repeat == 0
    assert w3.state_text() == "no plan with results" and w3.notes() == ["no W003.ods"]
    assert w4.notes() == ["W004.ods holds no result"]
    assert found.summary() == (
        "1 of 4 harnesses changed since the filled-in plan (4 tests to repeat); "
        "1 plan up to date; 2 without a plan with results"
    )
    assert found.any_plan


def test_the_comparison_is_that_of_one_harness(project: Path) -> None:
    """The project list gives each harness the counts of `plan FILE --retest` (R168)."""
    from hds.ods import default_plan, read_retest

    view = load_harness(project / "W001.yml")
    plan, _ = default_plan(view, project)
    one = read_retest(view, plan)
    row = read_project_retest(project).rows[0]
    assert row.found is not None
    assert row.found.counts_text() == one.counts_text()
    assert [r.tool for r in row.found.rows] == [r.tool for r in one.rows]


def test_plan_retest_project_prints_one_line_per_harness_and_writes_nothing(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    before = sorted(p.name for p in project.iterdir())
    assert main(["plan", "--retest", "--project", str(project)]) == 0
    out = capsys.readouterr().out.splitlines()
    assert out[0] == "W001.yml: 1 new, 3 changed, 1 gone, 2 unchanged tests"
    assert "  note: compared with W001.ods" in out
    assert "W002.yml: plan up to date (6 unchanged tests)" in out
    assert "W003.yml: no plan with results" in out
    assert "  note: no W003.ods" in out
    assert any(line.startswith("retest: 1 of 4 harnesses changed") for line in out)
    assert out[-2].startswith("note: Nothing is carried over.")
    # CHKG-07: the project form writes only with --write, and says so
    assert out[-1] == "--write writes the retest list of the 1 changed harness next to its plan."
    assert sorted(p.name for p in project.iterdir()) == before


def test_write_writes_the_list_of_each_changed_harness_next_to_its_plan(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    plans = {p: p.read_bytes() for p in project.glob("*.ods")}
    assert main(["plan", "--retest", "--project", str(project), "--write"]) == 0
    day = dt.date.today().isoformat()
    written = sorted(p.name for p in project.glob("*.retest-*.ods"))
    assert written == [f"W001.retest-{day}.ods"]  # W002 is up to date: no list
    assert f"wrote {project / written[0]}" in capsys.readouterr().out
    assert ods_sheet_names(project / written[0]) == ["Retest", "Unchanged and gone", "Notes"]
    assert {p: p.read_bytes() for p in plans} == plans  # the plans are only read


def test_a_plan_that_cannot_be_read_or_is_of_another_harness_gives_code_1(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    shutil.copy(project / "W002.ods", project / "W004.ods")  # the plan of W002 as W004's
    found = read_project_retest(project)
    w4 = found.rows[3]
    assert w4.state == UNREADABLE
    assert "W004.ods is the plan of W002, not of W004" in w4.notes()[0]
    assert found.summary().endswith("1 cannot be read")
    assert main(["plan", "--retest", "--project", str(project)]) == 1
    assert "W004.yml: cannot be read" in capsys.readouterr().out


def test_a_plan_in_the_outputs_folder_of_the_last_export_is_found(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = tmp_path / "project"
    root.mkdir()
    yml = _harness(root, "W001", plan=False, results=False)
    assert main(["export", str(yml), "-o", str(root / "out")]) == 0
    edit_test_sheet(root / "out" / "W001.ods", RESULTS)
    yml.write_text(MOVED.replace("W1:", "W001C:").replace("- W1", "- W001C"), "utf-8")
    capsys.readouterr()
    row = read_project_retest(root).rows[0]
    assert row.state == COMPARED and row.plan == root / "out" / "W001.ods"
    assert row.notes()[0] == "compared with out/W001.ods"
    assert row.row()[PROJECT_HEAD.index("Plan read")] == "W001.ods"


def test_the_usage_of_the_option(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    yml, folder = str(project / "W001.yml"), str(project)
    assert main(["plan", "--project", folder]) == 2  # export --project writes the plans
    assert main(["plan", yml, "--retest", "--project", folder]) == 2
    assert main(["plan", "--retest", "--project", folder, "--plan", yml]) == 2
    assert main(["plan", "--retest", "--project", folder, "-o", "x.ods"]) == 2
    assert main(["plan", "--retest", "--project", folder, "--force"]) == 2
    assert main(["plan", yml, "--retest", "--write"]) == 2
    assert main(["plan"]) == 2
    assert main(["plan", "--retest", "--project", str(project / "nothing")]) == 1
    capsys.readouterr()


def test_the_project_report_has_the_sheet_retest(project: Path, tmp_path: Path) -> None:
    report = read_report(project)
    assert "Retest" in report.sheet_names()
    names = report.sheet_names()
    assert names.index("Retest") == names.index("Status") + 2  # after Test results
    lines = dict(report.lines())
    assert lines["Retest"].startswith("1 of 4 harnesses changed since the filled-in plan")
    assert lines["Retest"].endswith("; see the sheet Retest")
    path = write_report(report, tmp_path / "report.ods")
    rows = [cells for _, cells in ods_rows(path, "Retest")]
    head = next(i for i, c in enumerate(rows) if c[: len(PROJECT_HEAD)] == list(PROJECT_HEAD))
    body = [cells for cells in rows[head + 1 :] if cells and cells[0]]
    assert [cells[0] for cells in body] == ["W001.yml", "W002.yml", "W003.yml", "W004.yml"]
    assert body[0][1:8] == [
        "1 new, 3 changed, 1 gone, 2 unchanged tests", "4", "1", "3", "0", "1", "2",
    ]  # fmt: skip
    report_rows = [cells for _, cells in ods_rows(path, "Report")]
    assert any(cells[:1] == ["Sheet Retest"] for cells in report_rows)


def test_a_project_without_a_plan_with_results_has_no_retest_sheet(tmp_path: Path) -> None:
    root = tmp_path / "project"
    root.mkdir()
    _harness(root, "W001", plan=False, results=False)
    _harness(root, "W002", plan=True, results=False)
    report = read_report(root)
    assert "Retest" not in report.sheet_names()
    assert dict(report.lines())["Retest"] == (
        "0 of 2 harnesses changed since the filled-in plan (0 tests to repeat); "
        "2 without a plan with results"
    )
