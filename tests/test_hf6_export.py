# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Export of extra outputs over a filled plan, and the paper of the text rule (HF6-03, HF6-04;
R-HF-95, R-HF-96). A plan with written test results of a harness that did not change since the
plan was made stays as people filled it in when the export writes the PDF or the overview PDF
too (no --force, no side copy, the status still counts the results). The rule pdf-text-size
judges the paper of the PDF of the same export and names it; a height below the limit never
prints as the limit. All names are EXAMPLE names."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from test_plan_results import edit_test_sheet
from test_release_check import CLOSED

from hds.adapter import load_harness
from hds.cli import main
from hds.drc import run_drc
from hds.export import export_harness, keeps_plan
from hds.ods import written_results
from hds.print_sheet import below_text, small_text_warning
from hds.project_status import output_state

needs_dot = pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz dot is missing")


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    root = tmp_path / "project"
    root.mkdir()
    (root / "W001.yml").write_text(CLOSED, encoding="utf-8")
    return root


def _exported_and_filled(folder: Path) -> Path:
    out = folder / "out"
    result = export_harness(folder / "W001.yml", out)
    assert not result.refused and not result.failed
    plan = out / "W001.ods"
    edit_test_sheet(plan, ["PASS", "PASS"])
    return plan


# ---- R-HF-95: the filled plan stays -------------------------------------------------------------
@needs_dot
def test_the_pdf_is_added_and_the_filled_plan_stays(folder: Path) -> None:
    plan = _exported_and_filled(folder)
    filled = plan.read_bytes()
    result = export_harness(folder / "W001.yml", folder / "out", pdf=True)
    assert result.refused == [] and result.plan_kept == 2
    assert plan.read_bytes() == filled and written_results(plan) == 2
    assert (folder / "out" / "W001.pdf").is_file()
    assert not list((folder / "out").glob("W001.results-*"))
    # the status reads the results; the outputs are current
    state = output_state(load_harness(folder / "W001.yml"), folder / "out")
    assert state.state == "current" and state.filled == 2


@needs_dot
def test_the_overview_pdf_is_added_too(folder: Path) -> None:
    plan = _exported_and_filled(folder)
    result = export_harness(folder / "W001.yml", folder / "out", overview_pdf=True)
    assert result.plan_kept == 2 and written_results(plan) == 2
    assert (folder / "out" / "W001.overview.pdf").is_file()


@needs_dot
def test_a_changed_harness_still_refuses(folder: Path) -> None:
    _exported_and_filled(folder)
    (folder / "W001.yml").write_text(CLOSED.replace("SIG]", "DATA]"), encoding="utf-8")
    assert keeps_plan(folder / "W001.yml", folder / "out") is None
    result = export_harness(folder / "W001.yml", folder / "out", pdf=True)
    assert result.refused == ["W001.ods"] and result.plan_kept is None


@needs_dot
def test_the_cli_says_plan_kept(folder: Path, capsys: pytest.CaptureFixture[str]) -> None:
    plan = _exported_and_filled(folder)
    assert main(["export", str(folder / "W001.yml"), "-o", str(folder / "out"), "--pdf"]) == 0
    out = capsys.readouterr().out
    assert f"plan kept: {plan} (2 written results;" in out
    assert f"wrote {plan}" not in out


# ---- R-HF-96: the paper of pdf-text-size ---------------------------------------------------------
def test_a_height_below_the_limit_never_reads_as_the_limit() -> None:
    assert below_text(1.96, 2.0) == "1.96"
    assert below_text(1.5, 2.0) == "1.5"
    assert below_text(1.999, 2.0) == "1.99"
    text = small_text_warning("W.pdf", "A4", 1.96, 2.0, {"A3": 2.8, "A4": 1.96})
    assert text is not None and "1.96 mm on A4, below the team limit of 2 mm" in text


@needs_dot
def test_the_rule_judges_the_paper_of_the_export(tmp_path: Path) -> None:
    from hds.print_sheet import drawing_size, text_by_paper, title_frame

    src = Path(__file__).resolve().parents[1] / "src" / "hds" / "examples" / "project"
    work = tmp_path / "fs"
    shutil.copytree(src, work)
    view = load_harness(work / "W001.yml", None, work / "config")
    size, dpi, font = drawing_size(view)
    by_paper = text_by_paper(size, dpi, font, title_frame(view)[0])
    # a drawing too large for its paper is split at its natural size, never shrunk (VIS4-01):
    # the paper changes the text only of a small drawing that is enlarged on it
    assert by_paper["A3"] > by_paper["A4"]
    limit = round((by_paper["A4"] + by_paper["A3"]) / 2, 3)  # A3 passes, A4 does not
    plan = work / "config" / "plan.json"
    data = json.loads(plan.read_text(encoding="utf-8"))
    data["pdf_min_text_mm"] = limit
    plan.write_text(json.dumps(data), encoding="utf-8")
    view = load_harness(work / "W001.yml", None, work / "config")
    assert [f for f in run_drc(view).findings if f.rule_id == "pdf-text-size"] == []
    [f] = [f for f in run_drc(view, "A4").findings if f.rule_id == "pdf-text-size"]
    assert " on A4, below the team limit" in f.message
    # the export writes the same into its rule report
    result = export_harness(
        work / "W001.yml", work / "out", config_dir=work / "config", pdf=True, paper="A4"
    )
    report = json.loads((work / "out" / "W001.drc.json").read_text(encoding="utf-8"))
    assert any(x["rule_id"] == "pdf-text-size" for x in report["findings"]), result.failed
