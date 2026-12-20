# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The change register against the delivered record (HF7-01, HF7-04, HF7-05, HF7-20, HF7-22;
R-HFF-23 to R-HFF-26), on a copy of the flatsat example (W201 has the register SV001, SV002).

- HF7-01: a harness changed after its latest change row was exported warns at the next export
  (the command line, the result, *Start here*), until the register has a new row; the
  provenance records the latest change version and the harness as designed.
- HF7-04: a new register row over a filled plan rewrites the plan and carries the written
  results over; any other change still refuses.
- HF7-05: a register row whose revision or sheets name nothing of the harness and its plan is
  a warning and a row of *Start here*.
- HF7-20: the Notes legend names the sub-versions and Design > Change register….
- HF7-22: the project status has the Sub-Version as its last column."""

from __future__ import annotations

import csv
import io
import json
import shutil
from pathlib import Path

import pytest
from test_plan_results import edit_test_sheet

from hds.adapter import load_harness
from hds.cli import main
from hds.export import ExportResult, export_harness, keeps_plan
from hds.odf_read import ods_rows
from hds.ods import plan_results, written_results
from hds.provenance import FORMAT_VERSION, check_outputs, read_provenance, view_inputs

needs_dot = pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz dot is missing")
FLATSAT = Path(__file__).resolve().parents[1] / "src" / "hds" / "examples" / "flatsat"
LENGTH = "    length: 2.5\n"
SV003 = "- version: SV003\n  date: '2026-12-20'\n  by: EXAMPLE\n  text: W1 longer (EXAMPLE)\n"
NOTE = "W201 changed since SV002 was exported, but the change register has no new row"


@pytest.fixture
def work(tmp_path: Path) -> Path:
    root = tmp_path / "fs"
    shutil.copytree(FLATSAT, root)
    return root


def _export(work: Path, name: str = "W201") -> ExportResult:
    return export_harness(work / f"{name}.yml", work / "out", config_dir=work / "config")


def _edit(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def _add_row(work: Path, row: str = SV003) -> None:
    side = work / "W201.meta.yaml"
    _edit(side, "layout:\n", f"{row}layout:\n")


def _start_rows(plan: Path) -> dict[str, tuple[str, str]]:
    out = {}
    for _, cells in ods_rows(plan, "Start here"):
        if len(cells) >= 3 and cells[0]:
            out[cells[0]] = (cells[1], cells[2])
    return out


# ---- R-HFF-23: a harness changed without a new change row (HF7-01) ------------------------------
@needs_dot
def test_a_harness_changed_without_a_new_change_row_warns(work: Path) -> None:
    first = _export(work)
    assert first.register_note == ""
    prov = read_provenance(work / "out" / "W201.provenance.json")
    assert prov["format_version"] == FORMAT_VERSION == 2  # read by the export --check of today
    record = prov["change_register"]
    assert record["latest_version"] == "SV002"
    assert record["design_sha256"] == record["version_design_sha256"]
    # the register is no design change: a check of the outputs is unchanged
    view = load_harness(work / "W201.yml", None, work / "config")
    assert check_outputs(work / "out" / "W201.provenance.json", view_inputs(view)).ok

    _edit(work / "W201.yml", LENGTH, "    length: 3.5\n")
    result = _export(work)
    assert result.register_note.startswith(NOTE)
    assert "Design > Change register… (Suggest from Git… can write it)" in result.register_note
    assert result.register_note in result.warnings
    assert result.plan_problems == []
    rows = _start_rows(work / "out" / "W201.ods")
    assert rows["Change register without a new row"] == ("1", result.register_note)

    # the warning stays at the next export until the register has a new row
    again = _export(work)
    assert again.register_note == result.register_note
    _add_row(work)
    done = _export(work)
    assert done.register_note == ""
    assert "Change register without a new row" not in _start_rows(work / "out" / "W201.ods")


@needs_dot
def test_the_command_line_says_it(work: Path, capsys: pytest.CaptureFixture[str]) -> None:
    args = ["export", str(work / "W201.yml"), "-o", str(work / "out")]
    args += ["--config", str(work / "config")]
    assert main(args) == 0
    _edit(work / "W201.yml", LENGTH, "    length: 3.5\n")
    capsys.readouterr()
    main(args)
    assert NOTE in capsys.readouterr().err


@needs_dot
def test_no_warning_for_a_harness_without_a_register(work: Path) -> None:
    _export(work, "W101")
    yml = work / "W101.yml"
    text = yml.read_text(encoding="utf-8")
    yml.write_text(text.replace("length: ", "length: 1", 1), encoding="utf-8")
    result = _export(work, "W101")
    assert result.register_note == ""
    prov = read_provenance(work / "out" / "W101.provenance.json")
    assert prov["change_register"]["latest_version"] is None


# ---- R-HFF-24: a new register row over a filled plan (HF7-04) -----------------------------------
@needs_dot
def test_a_new_register_row_carries_the_written_results_over(
    work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _export(work)
    plan = work / "out" / "W201.ods"
    edit_test_sheet(plan, ["PASS", "PASS 0.1 Ohm"])
    _add_row(work)
    assert keeps_plan(work / "W201.yml", work / "out", work / "config") == 2
    capsys.readouterr()
    args = ["export", str(work / "W201.yml"), "-o", str(work / "out")]
    assert main([*args, "--config", str(work / "config")]) == 0
    out = capsys.readouterr().out
    assert "plan rewritten for the change register; 2 written results carried over" in out
    assert written_results(plan) == 2
    view = load_harness(work / "W201.yml", None, work / "config")
    got = plan_results(view, work / "out")
    assert got.state == "written" and got.written == 2 and not got.harness_changed
    cover = [cells for _, cells in ods_rows(plan, "Cover")]
    assert any("SV003" in cells for cells in cover)
    assert list((work / "out").glob("W201.results-*.ods"))  # the old plan is kept too


@needs_dot
def test_the_result_says_how_many_were_carried(work: Path) -> None:
    _export(work)
    edit_test_sheet(work / "out" / "W201.ods", ["PASS"])
    _add_row(work)
    result = _export(work)
    assert result.refused == [] and result.carried == 1 and result.plan_problems == []
    assert result.plan_kept is None


@needs_dot
def test_a_design_change_with_a_register_row_still_refuses(work: Path) -> None:
    _export(work)
    edit_test_sheet(work / "out" / "W201.ods", ["PASS"])
    _add_row(work)
    _edit(work / "W201.yml", LENGTH, "    length: 3.5\n")
    assert keeps_plan(work / "W201.yml", work / "out", work / "config") is None
    result = _export(work)
    assert result.refused == ["W201.ods"] and result.carried is None


# ---- R-HFF-25: a register row that names nothing of the harness (HF7-05) ------------------------
@needs_dot
def test_a_row_with_an_unknown_revision_or_sheet_is_a_warning(work: Path) -> None:
    _add_row(work, SV003 + "  revision: B\n  sheets: W201, CON_NOPE-J9, all\n")
    result = _export(work)
    assert result.plan_problems == []
    assert result.register_problems == [
        "SV003: revision B is not a revision of the harness (A)",
        "SV003: CON_NOPE-J9 is not a sheet of this plan",
    ]
    assert "W201: change register: SV003: CON_NOPE-J9 is not a sheet of this plan" in (
        result.warnings
    )
    count, where = _start_rows(work / "out" / "W201.ods")["Change register rows to check"]
    assert count == "2" and "correct them in Design > Change register…" in where


@needs_dot
def test_the_rows_of_the_example_are_fine(work: Path) -> None:
    result = _export(work)
    assert result.register_problems == []
    assert "Change register rows to check" not in _start_rows(work / "out" / "W201.ods")


# ---- R-HFF-26: the Notes legend and the project status (HF7-20, HF7-22) -------------------------
def test_the_notes_legend_names_the_sub_versions() -> None:
    from hds.ods.layout53 import LEGEND as WRITTEN
    from hds.ods.verify53 import LEGEND as CHECKED

    for lines in (WRITTEN, CHECKED):
        [line] = [t for t in lines if t.startswith("The change register lists")]
        assert "sub-versions" in line and "Design > Change register…" in line


def test_the_project_status_shows_the_sub_version_last(work: Path, tmp_path: Path) -> None:
    from hds.project_status import COLUMNS, read_status, write_status

    assert COLUMNS[-1] == "Sub-Version"
    status = read_status(work)
    rows = {r.file: r for r in status.rows}
    assert rows["W201.yml"].row(status.fields)[-1] == "SV002"
    assert rows["W101.yml"].row(status.fields)[-1] == "-"
    table = list(csv.reader(io.StringIO(write_status(status, tmp_path / "s.csv").read_text())))
    assert table[0][-1] == "Sub-Version" and table[0][-2] == "Note"
    data = json.loads(status.json())
    by_file = {h["file"]: h for h in data["harnesses"]}
    assert by_file["W201.yml"]["sub_version"] == "SV002"
    assert by_file["W101.yml"]["sub_version"] is None
    text = status.to_text().splitlines()
    head = next(line for line in text if line.startswith("Harness"))
    assert head.rstrip().endswith("Sub-Version")
