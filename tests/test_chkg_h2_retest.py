# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Batch H2 of the R184 check pass (R185): the retest list after a signal rename (CHKG-03), a
filled-in plan kept under another name (CHKG-06) and the `--write` hint of the project form
(CHKG-07). EXAMPLE values only."""

from __future__ import annotations

from pathlib import Path

import pytest
from test_plan_results import edit_test_sheet
from test_retest_project import THREE, _harness

from hds.adapter import load_harness
from hds.cli import main
from hds.odf_read import ods_rows
from hds.ods import read_project_retest, read_retest, write_retest
from hds.ods.retest import COMPARED, NO_PLAN, OTHER_NAME, PROJECT_HEAD, RENAMED


def _rename(yml: Path, old: str, new: str) -> None:
    yml.write_text(yml.read_text("utf-8").replace(old, new), "utf-8")


# ---- CHKG-03: a rename alone is no test to repeat -----------------------------------------------
def test_a_rename_alone_gives_renamed_tests_with_both_names_and_nothing_to_repeat(
    tmp_path: Path,
) -> None:
    yml = _harness(tmp_path, "W004", plan=True, results=True)
    _rename(yml, "RTN,", "SIG_GND,")  # J1 pin 2 only: its net, same pins
    found = read_retest(load_harness(yml), tmp_path / "W004.ods")
    assert found.counts_text() == "0 new, 0 changed, 2 renamed, 0 gone, 4 unchanged tests"
    assert found.to_repeat == 0 and found.different
    renamed = found.of(RENAMED)
    assert {r.why for r in renamed} == {"signal RTN to SIG_GND"}
    assert all(r.result == "PASS" for r in renamed)  # the result before, to read
    lines = found.lines()
    assert any(
        line.strip().startswith("renamed")
        and "signal RTN to SIG_GND (same pins, not to repeat)" in line
        for line in lines
    )
    # the tests that the rename did not touch stay out of the list (no "the harness changed" note)
    assert not any("the tests are the same" in n for n in found.notes)
    out = write_retest(found, tmp_path / "W004.retest.ods")
    assert [c for _, c in ods_rows(out, "Retest") if c and c[0].isdigit()] == []
    states = [c[7] for _, c in ods_rows(out, "Unchanged and gone") if len(c) > 7 and c[0].isdigit()]
    assert states.count("renamed, same pins: signal RTN to SIG_GND") == 2


def test_a_real_change_beside_a_rename_is_still_changed(tmp_path: Path) -> None:
    """Another wire for the same pins and a new name: the wire change makes it changed."""
    yml = _harness(tmp_path, "W004", plan=True, results=True)
    text = (
        THREE.replace("wirecount: 3", "wirecount: 4")
        .replace("[RD, BK, WH]", "[RD, BK, WH, GN]")
        .replace("    - W1: [1-3]", "    - W1: [1, 2, 4]")
        .replace("SIG,", "DATA,")
        .replace("W1:", "W004C:")
    )
    yml.write_text(text, "utf-8")
    found = read_retest(load_harness(yml), tmp_path / "W004.ods")
    (cont,) = [r for r in found.of("changed") if r.expected == "continuity"]
    assert cont.why == "wires W004C:3 to W004C:4; signal SIG to DATA"
    assert [r.expected for r in found.of(RENAMED)] == ["isolation"]  # same pins, new name


def test_the_project_counts_a_rename_only_harness_apart_and_writes_no_list(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    w1 = _harness(tmp_path, "W001", plan=True, results=True)
    _harness(tmp_path, "W002", plan=True, results=True)
    _rename(w1, "RTN,", "SIG_GND,")
    found = read_project_retest(tmp_path)
    row = found.rows[0]
    assert row.renamed_only and not row.changed and row.to_repeat == 0
    assert row.state_text() == "signals renamed, same pins (2 renamed, 4 unchanged tests)"
    assert found.summary() == (
        "0 of 2 harnesses changed since the filled-in plan (0 tests to repeat); 1 plan up to "
        "date; 1 with signals renamed only (2 tests, same pins, not to repeat)"
    )
    cells = dict(zip(PROJECT_HEAD, row.row(), strict=True))
    assert (cells["Renamed"], cells["To repeat"], cells["Changed"]) == ("2", "0", "0")
    assert found.write() == [] and found.write_hint() == ""
    assert main(["plan", "--retest", "--project", str(tmp_path)]) == 0
    assert "--write writes" not in capsys.readouterr().out


def test_the_status_of_a_renamed_plan_counts_the_renamed_tests(tmp_path: Path) -> None:
    from hds.ods import plan_results

    yml = _harness(tmp_path, "W004", plan=True, results=True)
    _rename(yml, "RTN,", "SIG_GND,")
    got = plan_results(load_harness(yml), tmp_path)
    assert got.retest == (0, 0, 0, 2)
    assert got.to_dict()["retest"] == {"new": 0, "changed": 0, "gone": 0, "renamed": 2}


# ---- CHKG-06: a filled-in plan under another name -----------------------------------------------
@pytest.fixture
def renamed_plan(tmp_path: Path) -> Path:
    """W004 with its filled plan kept as W004-filled.ods, then reworked; W005 not exported."""
    yml = _harness(tmp_path, "W004", plan=True, results=True)
    (tmp_path / "W004.ods").rename(tmp_path / "W004-filled.ods")
    _harness(tmp_path, "W005", plan=False, results=False)
    yml.write_text(yml.read_text("utf-8").replace("    - J2: [1-3]", "    - J2: [1, 2, 4]"))
    return tmp_path


def test_a_plan_under_another_name_is_named_and_counted_apart(renamed_plan: Path) -> None:
    found = read_project_retest(renamed_plan)
    w104, w105 = found.rows
    assert w104.state == OTHER_NAME and w105.state == NO_PLAN
    assert w104.notes() == [
        "W004-filled.ods holds 6 results of W004 but is not W004.ods: compare with plan "
        "--retest W004.yml --plan W004-filled.ods, or rename it"
    ]
    assert w105.notes() == ["no W005.ods"]
    assert found.summary() == (
        "0 of 2 harnesses changed since the filled-in plan (0 tests to repeat); 1 plan with "
        "results under another name; 1 without a plan with results"
    )
    assert found.any_plan  # the report gets the sheet Retest
    assert dict(zip(PROJECT_HEAD, w104.row(), strict=True))["Plan read"] == ""


def test_a_plan_under_another_name_in_the_outputs_folder_is_found(tmp_path: Path) -> None:
    yml = _harness(tmp_path, "W004", plan=True, results=True)
    (tmp_path / "out").mkdir()
    (tmp_path / "W004.ods").rename(tmp_path / "out" / "W004 signed.ods")
    found = read_project_retest(tmp_path)
    assert found.rows[0].state == OTHER_NAME
    assert "out/W004 signed.ods holds 6 results of W004" in found.rows[0].note
    del yml


def test_the_plan_of_another_harness_or_without_results_is_not_named(tmp_path: Path) -> None:
    _harness(tmp_path, "W001", plan=True, results=True)
    _harness(tmp_path, "W002", plan=True, results=False)
    (tmp_path / "W001.ods").rename(tmp_path / "copy-of-W001.ods")
    (tmp_path / "W002.ods").rename(tmp_path / "W002-empty.ods")
    found = read_project_retest(tmp_path)
    assert [r.state for r in found.rows] == [OTHER_NAME, NO_PLAN]
    assert "W001" in found.rows[0].note and found.rows[1].notes() == ["no W002.ods"]


def test_the_single_form_names_the_plan_under_another_name(
    renamed_plan: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["plan", str(renamed_plan / "W004.yml"), "--retest"]) == 1
    err = capsys.readouterr().err
    assert "W004.ods: no such plan" in err and "W004-filled.ods holds 6 results of W004" in err
    # and with --plan it compares as before
    assert main(["plan", str(renamed_plan / "W004.yml"), "--retest", "--plan",
                 str(renamed_plan / "W004-filled.ods")]) == 0  # fmt: skip
    assert "1 new, 3 changed, 1 gone, 2 unchanged tests" in capsys.readouterr().out


# ---- CHKG-07: the project form says that --write writes the lists -------------------------------
def test_the_project_form_names_write_for_several_changed_harnesses(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    for stem in ("W001", "W002"):
        yml = _harness(tmp_path, stem, plan=True, results=True)
        yml.write_text(yml.read_text("utf-8").replace("    - J2: [1-3]", "    - J2: [1, 2, 4]"))
    found = read_project_retest(tmp_path)
    assert [r.state for r in found.rows] == [COMPARED, COMPARED]
    assert main(["plan", "--retest", "--project", str(tmp_path)]) == 0
    out = capsys.readouterr().out.splitlines()
    assert out[-1] == (
        "--write writes the retest lists of the 2 changed harnesses next to their plans."
    )
    assert not list(tmp_path.glob("*.retest-*.ods"))
    assert main(["plan", "--retest", "--project", str(tmp_path), "--write"]) == 0
    assert "--write writes" not in capsys.readouterr().out


def test_the_harnesses_with_a_filled_in_plan_are_named(tmp_path: Path) -> None:
    from hds.ods.retest import with_filled_plan

    _harness(tmp_path, "W001", plan=True, results=True)
    _harness(tmp_path, "W002", plan=True, results=False)
    _harness(tmp_path, "W003", plan=False, results=False)
    assert with_filled_plan(tmp_path, ["W001", "W002", "W003"]) == ["W001"]


def test_the_rename_window_names_the_harnesses_with_a_filled_in_plan(tmp_path: Path) -> None:
    """CHKG-03: a rename of a harness whose plan holds results gives renamed tests, not tests to
    repeat, and the Rename signal window says so before Rename."""
    from hds.gui import strings as S
    from hds.gui.signal_rename_dialog import plan_lines
    from hds.ods import write_plan
    from hds.signal_rename import plan_rename

    text = (
        "connectors:\n  X1:\n    pincount: 2\n    pinlabels: [VBAT, GND]\n  X2:\n    pincount: 2\n"
        "cables:\n  W1: {wirecount: 2}\nconnections:\n  - [X1: [1-2], W1: [1-2], X2: [1-2]]\n"
    )
    for stem in ("H1", "H2"):
        (tmp_path / f"{stem}.yml").write_text(text, encoding="utf-8")
    write_plan(load_harness(tmp_path / "H1.yml"), tmp_path / "H1.ods")
    edit_test_sheet(tmp_path / "H1.ods", ["PASS"] * 4)
    lines = plan_lines(plan_rename(tmp_path, "GND", "SIG_GND"))
    assert S.SIGREN_PLANS.format(names="H1") in lines
