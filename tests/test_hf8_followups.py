# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""FU-03 of ROADMAP-6.37.md (rest of HF8-24): the export of one harness keeps a filled plan of a
harness that did not change (HF6-03) and writes the connection overview PDF beside it. That plan
was made without the overview and does not name it; the `plan kept:` line of `export` now says
so, as the result line of `export --project` does. A plan that names the overview says nothing
more. All names are EXAMPLE names."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from test_plan_results import edit_test_sheet
from test_release_check import CLOSED

from hds.cli import main
from hds.export import KEPT_PLAN_NO_OVERVIEW, export_harness

needs_dot = pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz dot is missing")


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    root = tmp_path / "project"
    root.mkdir()
    (root / "W203.yml").write_text(CLOSED, encoding="utf-8")
    return root


@needs_dot
def test_the_plan_kept_line_says_the_plan_does_not_name_the_overview(
    folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Fails before: the line said `plan kept: ...` and nothing of the overview."""
    out = folder / "out"
    assert main(["export", str(folder / "W203.yml"), "-o", str(out)]) == 0  # no overview yet
    plan = out / "W203.ods"
    edit_test_sheet(plan, ["PASS"])
    filled = plan.read_bytes()
    capsys.readouterr()
    args = ["export", str(folder / "W203.yml"), "-o", str(out), "--overview-pdf"]
    assert main(args) == 0
    lines = capsys.readouterr().out.splitlines()
    line = next(t for t in lines if t.startswith("plan kept:"))
    note = KEPT_PLAN_NO_OVERVIEW.format(file="W203.overview.pdf")
    assert line.startswith(f"plan kept: {plan} (1 written result;"), line
    assert line.endswith(f"; {note})"), line
    assert (out / "W203.overview.pdf").is_file()
    assert plan.read_bytes() == filled  # the bench work stays as it was


@needs_dot
def test_a_kept_plan_that_names_the_overview_says_nothing_more(folder: Path) -> None:
    out = folder / "out"
    export_harness(folder / "W203.yml", out, overview_pdf=True)  # the plan names it
    edit_test_sheet(out / "W203.ods", ["PASS"])
    result = export_harness(folder / "W203.yml", out, overview_pdf=True)
    assert result.plan_kept == 1 and result.unnamed_overview == ""
    line = result.plan_line(out / "W203.ods")
    assert line is not None and "does not name" not in line


@needs_dot
def test_a_kept_plan_without_an_overview_export_says_nothing_of_it(folder: Path) -> None:
    out = folder / "out"
    export_harness(folder / "W203.yml", out)
    edit_test_sheet(out / "W203.ods", ["PASS"])
    result = export_harness(folder / "W203.yml", out, pdf=True)
    assert result.plan_kept == 1 and result.overview is None and result.unnamed_overview == ""
