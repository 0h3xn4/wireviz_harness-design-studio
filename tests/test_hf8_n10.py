# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Export project for the connection overview over a filled plan (HF8-24, R-HFF-58). An export
of a harness that did not change keeps the filled plan as people filled it in (HF6-03): the
bench work is never written over. Such a plan was made without the overview, so it does not name
the overview PDF that the export adds beside it; the result line of `export --project` (and of
File > Export project…) says so, so that the bench does not look for it in the plan. A plan that
names the overview already says nothing more. All names are EXAMPLE names."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from test_plan_results import edit_test_sheet
from test_release_check import CLOSED

from hds.cli import main
from hds.export import export_harness
from hds.project_export import KEPT_PLAN_NO_OVERVIEW, export_item, list_project

needs_dot = pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz dot is missing")


@pytest.fixture
def project(tmp_path: Path) -> Path:
    root = tmp_path / "project"
    root.mkdir()
    for name in ("W101", "W102"):
        (root / f"{name}.yml").write_text(CLOSED, encoding="utf-8")
    return root


def _run(capsys: pytest.CaptureFixture[str], *args: str) -> tuple[int, str, str]:
    code = main(["export", *args])
    got = capsys.readouterr()
    return code, got.out, got.err


@needs_dot
def test_an_overview_only_export_over_a_kept_plan_says_the_plan_does_not_name_it(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _run(capsys, "--project", str(project))[0] == 0  # no overview yet
    plan = project / "W101.ods"
    edit_test_sheet(plan, ["PASS", "PASS"])
    filled = plan.read_bytes()
    item = list_project(project).item("W101.yml")
    assert item is not None and item.keeps and not item.plan_overview
    code, out, _ = _run(capsys, "--project", str(project), "--overview-pdf")
    assert code == 0
    note = KEPT_PLAN_NO_OVERVIEW.format(file="W101.overview.pdf")
    line = next(t for t in out.splitlines() if t.startswith("W101.yml: wrote"))
    assert line.endswith(f"; overview A3, 1 page; {note}"), line
    assert (project / "W101.overview.pdf").is_file()
    assert plan.read_bytes() == filled  # the bench work stays as it was
    # W102 has no filled plan: its plan was written again and names the overview
    assert "does not name" not in next(t for t in out.splitlines() if t.startswith("W102.yml"))


@needs_dot
def test_a_kept_plan_that_names_the_overview_says_nothing_more(project: Path) -> None:
    out = project / "out"
    export_harness(project / "W101.yml", out, overview_pdf=True)  # the plan names it
    edit_test_sheet(out / "W101.ods", ["PASS"])
    listing = list_project(project)
    item = listing.item("W101.yml")
    assert item is not None and item.keeps and item.plan_overview
    done = export_item(item, config=listing.config, every=True, overview_pdf=True)
    assert done.result is not None and done.result.plan_kept == 1
    assert done.unnamed_overview == ""
    assert "does not name" not in done.line(project)
