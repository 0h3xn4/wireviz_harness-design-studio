# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The team's own words for a test result (roadmap R143, HF3 "a team list can come later"):
`plan.json` `result_words` names the words of a passed and of a failed test. When it is set, the
test results of `drc --project`, the System tab head and the project report count each test by
the first word of its *Result* (`6 passed, 1 failed, 1 other ("TBD" 1), 2 not written of 10`),
so that "8 of 8 written" is not read as "8 passed". Without the key nothing is judged, as
before. No word is built in. EXAMPLE values only."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from test_hf3_results import append_row
from test_plan_results import edit_test_sheet
from test_release_check import CLOSED

from hds.adapter import load_harness
from hds.cli import main
from hds.config import ConfigError, ResultWords, load_config, plan_edits, result_words
from hds.ods import plan_results, results_summary, write_plan
from hds.ods.results import WRITTEN, PlanResults
from hds.project_report import read_report, result_rows
from hds.project_status import read_status

WORDS = {"passed": ["PASS", "OK"], "failed": ["FAIL", "NOK"]}


def _words(config: Path, words: object = WORDS) -> None:
    config.mkdir(exist_ok=True)
    data = {"placeholder": False, "result_words": words}
    (config / "plan.json").write_text(json.dumps(data), encoding="utf-8")


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    """W001 (2 continuity and 2 isolation tests) with its plan W001.ods."""
    root = tmp_path / "project"
    root.mkdir()
    (root / "W001.yml").write_text(CLOSED, encoding="utf-8")
    write_plan(load_harness(root / "W001.yml"), root / "W001.ods")
    return root


def _results(folder: Path) -> PlanResults:
    view = load_harness(folder / "W001.yml", config_dir=folder / "config")
    return plan_results(view, folder)


# ---- R-TST-07: the key and its check ----------------------------------------------------------
def test_no_word_is_built_in(tmp_path: Path) -> None:
    assert result_words(load_config(None)) is None
    config = tmp_path / "config"
    config.mkdir()
    (config / "plan.json").write_text(json.dumps({"placeholder": False}), encoding="utf-8")
    assert result_words(load_config(config)) is None


def test_the_words_are_read_from_plan_json(tmp_path: Path) -> None:
    _words(tmp_path / "config")
    got = result_words(load_config(tmp_path / "config"))
    assert got == ResultWords(("PASS", "OK"), ("FAIL", "NOK"))


@pytest.mark.parametrize(
    "words",
    [
        ["PASS"],  # not a mapping
        {"passed": ["PASS"]},  # failed missing
        {"passed": ["PASS"], "failed": []},  # no word
        {"passed": ["PASS"], "failed": ["FAIL"], "open": ["TBD"]},  # unknown kind
        {"passed": ["IN ORDER"], "failed": ["FAIL"]},  # a word with a space
        {"passed": ["PASS"], "failed": ["pass"]},  # the same word in both, any case
        {"passed": ["OK", "ok"], "failed": ["FAIL"]},  # twice in one kind
        {"passed": [":"], "failed": ["FAIL"]},  # only punctuation
    ],
)
def test_a_wrong_list_of_words_is_refused(tmp_path: Path, words: object) -> None:
    _words(tmp_path / "config", words)
    with pytest.raises(ConfigError, match="result_words"):
        load_config(tmp_path / "config")


def test_the_config_window_sets_the_words(tmp_path: Path) -> None:
    """Design > Config and parts… sets `plan.result_words` as any other key (plan_edits)."""
    config = tmp_path / "config"
    edits = [
        ("plan.result_words", '{"passed": ["i.O."], "failed": ["n.i.O."]}'),
        ("plan.placeholder", "false"),
    ]
    plan_edits(config, edits).write()
    assert result_words(load_config(config)) == ResultWords(("i.O.",), ("n.i.O.",))


# ---- R-TST-08: a Result counts by its first word ----------------------------------------------
def test_the_first_word_counts_in_any_case_with_punctuation_cut() -> None:
    words = ResultWords(("PASS", "OK"), ("FAIL", "NOK"))
    assert words.kind("pass") == "passed"
    assert words.kind("PASS: 0.2 Ohm") == "passed"
    assert words.kind("  Ok.") == "passed"
    assert words.kind("FAIL open at J1-3") == "failed"
    assert words.kind("NOK") == "failed"
    assert words.kind("0.2 Ohm PASS") == "other"  # only the first word counts
    assert words.kind("PASSED") == "other"  # a whole word, not the start of one
    assert words.kind("TBD") == "other"
    assert words.kind("") == "other"


def test_the_cell_counts_passed_failed_other_and_not_written(folder: Path) -> None:
    _words(folder / "config")
    edit_test_sheet(folder / "W001.ods", ["PASS", "fail: open", "TBD"])
    got = _results(folder)
    assert got.state == WRITTEN and (got.passed, got.failed, got.other) == (1, 1, 1)
    assert got.text() == '1 passed, 1 failed, 1 other ("TBD" 1), 1 not written of 4'


def test_all_passed_reads_as_passed_and_failed_always_shows(folder: Path) -> None:
    _words(folder / "config")
    edit_test_sheet(folder / "W001.ods", ["PASS", "OK", "pass", "ok 1 GOhm"])
    assert _results(folder).text() == "4 passed, 0 failed of 4"


def test_without_the_words_nothing_is_judged(folder: Path) -> None:
    edit_test_sheet(folder / "W001.ods", ["PASS", "FAIL"])
    got = _results(folder)
    assert got.words is None and got.passed is None and not got.judged
    assert got.text() == '2 of 4 written: "FAIL" 1, "PASS" 1'
    assert "passed" not in got.to_dict()


# ---- R-TST-09: a retest counts with its lowest result --------------------------------------------
def test_a_retest_counts_with_the_result_written_lowest(folder: Path) -> None:
    _words(folder / "config")
    edit_test_sheet(folder / "W001.ods", ["FAIL open"])
    append_row(folder / "W001.ods", copy_first_test="PASS after rework")
    got = _results(folder)
    assert (got.written, got.passed, got.failed) == (1, 1, 0)
    assert "each test counts once, with the result written lowest in the sheet" in got.note


# ---- R-TST-10: status table, JSON and summary ----------------------------------------------------
def test_the_summary_counts_by_the_words() -> None:
    words = ResultWords(("PASS",), ("FAIL",))
    a = PlanResults(WRITTEN, 3, 4, words=words, passed=2, failed=1)
    b = PlanResults(WRITTEN, 1, 2, words=words, passed=0, failed=0)
    assert results_summary([a, b]) == (
        "Test results: 2 passed, 1 failed, 1 other, 2 not written of 6 tests, in 2 of 2 plans"
    )
    plain = PlanResults(WRITTEN, 1, 2)  # a plan of a kind without the words
    assert results_summary([a, plain]).startswith("Test results: 4 of 6 rows filled in")


def test_drc_project_counts_by_the_words(folder: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _words(folder / "config")
    edit_test_sheet(folder / "W001.ods", ["PASS", "FAIL", "PASS"])
    status = read_status(folder)
    assert status.rows[0].tests is not None
    assert status.rows[0].tests.text() == "2 passed, 1 failed, 1 not written of 4"
    assert main(["drc", "--project", str(folder), "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    one = data["harnesses"][0]["tests"]
    assert (one["passed"], one["failed"], one["other"], one["not_written"]) == (2, 1, 0, 1)
    assert one["results"] == {"FAIL": 1, "PASS": 2}  # the texts stay
    project = data["tests"]
    assert (project["passed"], project["failed"], project["not_written"]) == (2, 1, 1)
    assert "Test results: 2 passed, 1 failed, 1 not written of 4 tests" in data["summary"]


# ---- R-TST-11: project report --------------------------------------------------------------------
def test_the_project_report_says_what_each_text_counts_as(folder: Path) -> None:
    _words(folder / "config")
    edit_test_sheet(folder / "W001.ods", ["PASS", "FAIL", "TBD"])
    report = read_report(folder)
    counts = '1 passed, 1 failed, 1 other ("TBD" 1), 1 not written of 4'
    assert result_rows(report.status) == [
        ("W001.yml", counts, "FAIL", "1", "failed"),
        ("W001.yml", counts, "PASS", "1", "passed"),
        ("W001.yml", counts, "TBD", "1", "other"),
    ]
    assert report.ods()  # the sheet with the column Counts as is written


# ---- R-TST-12: the System tab reads the words of the project config ------------------------
def test_the_words_of_a_given_config_count(folder: Path) -> None:
    """The System tab reads the harnesses without their config and gives the config of the
    project to the count (the head follows a change of plan.json)."""
    _words(folder / "config")
    edit_test_sheet(folder / "W001.ods", ["PASS", "NOK"])
    view = load_harness(folder / "W001.yml")  # no config: nothing judged
    assert not plan_results(view, folder).judged
    got = plan_results(view, folder, load_config(folder / "config"))
    assert got.text() == "1 passed, 1 failed, 2 not written of 4"
