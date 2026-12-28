# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The values still to fill in of a project (roadmap R157): `drc --project DIR --to-fill-in`,
the sheet *To fill in* of the project report.

The list holds the cells that the plan of each harness reads `to fill in` (exactly those that
its *Start here* counts), grouped per harness, sheet and heading with the items, the cells, what
waits on them and where they are filled in, and the rules not checked for a missing value. It
counts what the team has not given, suggests no value, blocks nothing and writes nothing next to
the harnesses. All values are EXAMPLE data."""

from __future__ import annotations

import csv
import json
import shutil
from pathlib import Path

import pytest
from test_interfaces import sheets

from hds import cli
from hds.adapter import load_harness
from hds.example_copy import EXAMPLES
from hds.ods.plan import OTHER_VALUES, TO_FILL, VALUES_FOR_MAKING, plan_values, plan_workbook
from hds.open_values import (
    COLUMNS,
    FORMAT,
    NO_VALUE,
    RULES,
    WIDTHS,
    OpenValuesError,
    cell_runs,
    count_values,
    read_open_values,
    write_open_values,
)
from hds.project_report import read_report

PROJECT = EXAMPLES / "project"
FLATSAT = EXAMPLES / "flatsat"


@pytest.fixture
def project(tmp_path: Path) -> Path:
    folder = tmp_path / "project"
    shutil.copytree(PROJECT, folder)
    return folder


def _files(folder: Path) -> dict[str, bytes]:
    return {p.name: p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()}


def _start_here_count(path: Path) -> int:
    """The two counts of values to fill in on the sheet Start here of the plan of `path`."""
    view = load_harness(path, None, path.parent / "config")
    start = next(s for s in plan_workbook(view).sheets if s.name == "Start here")
    counts = {r[0].value: r[1].value for r in start.rows if r and r[0] is not None and len(r) > 1}
    return int(counts[VALUES_FOR_MAKING]) + int(counts[OTHER_VALUES])  # type: ignore[call-overload]


def test_each_harness_counts_what_start_here_of_its_plan_counts() -> None:
    """R-FILL-01: the values of a harness are the cells that Start here of its plan counts, so
    the list and the plan give one number; the count without rules is the same."""
    found = read_open_values(PROJECT)
    for h in found.harnesses:
        path = PROJECT / h.file
        assert h.values == _start_here_count(path) > 0, h.file
        view = load_harness(path, None, PROJECT / "config")
        assert count_values(view) == h.values
    assert found.values == sum(h.values for h in found.harnesses) == 359


def test_the_cells_are_grouped_per_sheet_and_heading_with_items_and_where_to_fill_in() -> None:
    """R-FILL-02: one row per harness, sheet and heading: the count, the items as the
    Workbench names them, the cells as runs, what waits (manufacture split as Start here does)
    and where the value is filled in."""
    w001 = read_open_values(PROJECT).harnesses[0]
    rows = {(r.sheet, r.missing): r for r in w001.rows if r.kind == "value"}
    strip = rows[("Cut list", "Strip A [mm]")]
    assert strip.count == 5
    assert strip.items == ("W1:1", "W1:2", "W1:3", "W1:4", "W1:5")
    assert strip.cells_text() == "J5:J9"
    assert strip.waits_on == "Cut list of the plan, for manufacture"
    assert "strip_a_mm" in strip.fill_in and strip.fill_in.startswith("Inspector of the wire")
    here = rows[("Production", "Length to (here)")]
    assert here.items[:2] == ("P1.1", "P1.2") and here.count == 10
    assert "length_to" in here.fill_in
    budget = rows[("Budget", "Mass per piece [g]")]
    assert budget.items == ("connector P1", "connector P2")
    assert budget.waits_on == "Budget of the plan"  # not for manufacture
    assert "config/parts.json" in budget.fill_in
    labels = rows[("Labels", "Label")]
    assert labels.items[:3] == ("W001", "W1:1 A", "W1:1 B")
    con = rows[("CON_OBC-J3", "Connector Type")]
    assert con.items == () and con.cells == ("B6",) and "box_type" in con.fill_in
    # every value row names a heading of the plan: nothing suggests or invents a value
    for r in w001.rows:
        assert TO_FILL not in r.missing and r.count >= 1


def test_cell_runs_join_rows_of_one_column() -> None:
    assert cell_runs(["E6", "E7", "E8", "E10", "F2"]) == "E6:E8, E10, F2"
    assert cell_runs([]) == ""


def test_the_rules_listed_wait_on_a_value_and_the_others_are_only_counted() -> None:
    """R-FILL-03: the rules not checked for a missing value are listed with the config file or
    the sidecar; the analyses outside the tool and the rules that no value of the harness can
    let run (outside this harness, all harnesses, which wires make a circuit) are left out and
    counted."""
    project = read_open_values(PROJECT)
    rules = [r for r in project.rows if r.kind == "rule"]
    assert rules and all(r.sheet == RULES and r.count == 1 for r in rules)
    assert not any(NO_VALUE.search(r.missing) for r in rules)
    assert not any(
        r.rule in {"thermal-analysis", "multipactor", "bundle-separation"} for r in rules
    )
    found = read_open_values(FLATSAT)
    assert found.left_out > 0
    assert "need data outside the harness" in found.summary()
    by_rule = {r.rule: r for r in project.rows if r.kind == "rule"}
    assert by_rule["wire-colour"].fill_in == "config/colours.json (Config and parts…)"
    assert by_rule["emc-mixed"].fill_in == "the sidecar (Inspector)"


def test_the_complete_example_has_only_the_places_of_its_splices_to_fill_in() -> None:
    """The flatsat example is complete: only the Workmanship locations of its splices and
    joints, which WireViz holds no place for, are left, to write by hand."""
    found = read_open_values(FLATSAT)
    values = [r for r in found.rows if r.kind == "value"]
    assert [(r.place, r.sheet, r.missing) for r in values] == [
        ("W104.yml", "Workmanship", "Location"),
        ("W201.yml", "Workmanship", "Location"),
        ("W206.yml", "Workmanship", "Location"),
    ]
    assert all(r.fill_in.startswith("by hand on the printed plan") for r in values)


def test_a_value_given_leaves_the_list(project: Path) -> None:
    """R-FILL-04: the list follows the files: a strip length typed in the sidecar is gone from
    the list and from the count (two cells: Production and Cut list show it)."""
    before = read_open_values(project).harnesses[0]
    side = project / "W001.meta.yaml"
    text = side.read_text(encoding="utf-8")
    old = '"1": {twisted_group: TP1}'
    assert old in text
    side.write_text(text.replace(old, '"1": {twisted_group: TP1, strip_a_mm: 4}'), "utf-8")
    after = read_open_values(project).harnesses[0]
    rows = {(r.sheet, r.missing): r for r in after.rows}
    assert "W1:1" not in rows[("Cut list", "Strip A [mm]")].items
    assert rows[("Cut list", "Strip A [mm]")].count == 4
    assert after.values == before.values - 2


def test_the_list_is_read_only_and_writes_ods_csv_and_tsv(project: Path, tmp_path: Path) -> None:
    """R-FILL-05: nothing is written next to the harnesses; the sheet *To fill in* and the
    same columns in CSV and TSV."""
    before = _files(project)
    found = read_open_values(project)
    assert _files(project) == before
    ods = write_open_values(found, tmp_path / "out" / "fill.ods")
    rows = [r for r in sheets(ods.read_bytes())["To fill in"] if any(r)]
    assert rows[0] == list(COLUMNS)  # the title is in the page header
    assert len(rows) - 1 == len(found.rows) + 1  # the last row: the Mate values, not counted
    assert rows[-1][:4] == ["project", "Mate", "Expected", "18"]
    for suffix, delim in ((".csv", ","), (".tsv", "\t")):
        path = write_open_values(found, tmp_path / f"fill{suffix}")
        table = list(csv.reader(path.read_text(encoding="utf-8").splitlines(), delimiter=delim))
        assert table[0] == list(COLUMNS) and len(table) == len(found.rows) + 2
    with pytest.raises(OpenValuesError, match=r"fill\.txt: write a \.ods, \.csv or \.tsv"):
        write_open_values(found, tmp_path / "fill.txt")
    assert read_open_values(project).to_text() == found.to_text()  # the same every time


def test_the_command_prints_writes_and_blocks_nothing(
    project: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """R-FILL-06: `drc --project DIR --to-fill-in [FILE]`: text, JSON or a file; code 0 with
    open values; wrong use code 2."""
    assert cli.main(["drc", "--project", str(project), "--to-fill-in"]) == 0
    text = capsys.readouterr().out
    assert "W001.yml: 181 values to fill in" in text
    assert "Cut list: Strip A [mm], 5 (W1:1, W1:2, W1:3, W1:4, W1:5)" in text
    assert "the Check window lists them). Not counted: the Expected values" in text
    assert text.rstrip().endswith("which you write on the bench sheet from your procedure.")
    assert cli.main(["drc", "--project", str(project), "--to-fill-in", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["format"] == FORMAT and data["format_version"] == 1
    assert data["values"] == 359 and data["harnesses"][0]["file"] == "W001.yml"
    assert data["mate_expected"] == {"count": 18, "matings": 6, "counted": False}
    out = tmp_path / "fill.ods"
    assert cli.main(["drc", "--project", str(project), "--to-fill-in", str(out)]) == 0
    printed = capsys.readouterr().out.splitlines()
    assert printed[0] == f"wrote {out}" and printed[1].startswith("359 values to fill in")
    for wrong in (
        ["--to-fill-in", "--release"],
        ["--to-fill-in", "--export", str(tmp_path / "s.ods")],
        ["--to-fill-in", str(out), "--json"],
    ):
        assert cli.main(["drc", "--project", str(project), *wrong]) == 2, wrong
    assert cli.main(["drc", str(project / "W001.yml"), "--to-fill-in"]) == 2


def test_a_harness_that_cannot_be_read_is_listed_and_the_others_still_are(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (project / "W009.yml").write_text("connectors: [not a mapping\n", encoding="utf-8")
    found = read_open_values(project)
    assert [h.file for h in found.unread] == ["W009.yml"]
    assert found.values == 359 and not found.ok
    assert "1 harness cannot be read and is not counted" in found.summary()
    assert cli.main(["drc", "--project", str(project), "--to-fill-in"]) == 1
    assert "W009.yml: cannot be read:" in capsys.readouterr().out


def test_wrong_folders() -> None:
    with pytest.raises(OpenValuesError, match="There is no folder"):
        read_open_values(PROJECT / "nothing")
    with pytest.raises(OpenValuesError, match="There is no config folder"):
        read_open_values(PROJECT, PROJECT / "nothing")


def test_the_project_report_has_the_sheet_and_a_line(tmp_path: Path) -> None:
    """R-FILL-07: File > Project report… holds the sheet *To fill in* of the command, after
    Status, and a line on *Report*."""
    report = read_report(PROJECT)
    names = report.sheet_names()
    assert names.index("To fill in") == names.index("Status") + 1
    got = sheets(report.ods())
    command = sheets(write_open_values(read_open_values(PROJECT), tmp_path / "f.ods").read_bytes())
    assert got["To fill in"] == command["To fill in"]
    lines = {r[0]: r[1] for r in got["Report"] if len(r) > 1}
    assert lines["To fill in"] == read_open_values(PROJECT).summary()
    assert lines["Sheet To fill in"].startswith("the plan cells that read to fill in")


def test_the_plan_values_are_the_cells_of_the_plan() -> None:
    """R-FILL-08: `plan_values` gives the cells of the written plan that read `to fill in` (the
    plan itself is built as before, its Start here count unchanged)."""
    path = PROJECT / "W001.yml"
    view = load_harness(path, None, PROJECT / "config")
    book = {s.name: s for s in plan_workbook(view).sheets}
    for sheet, cell, _heading, _item in plan_values(view):
        col = "".join(ch for ch in cell if ch.isalpha())
        row = int(cell[len(col) :]) - 1
        c = 0
        for ch in col:
            c = c * 26 + ord(ch) - 64
        got = book[sheet].rows[row][c - 1]
        assert got is not None and got.value == TO_FILL, (sheet, cell)


def test_the_list_always_says_that_the_mate_expected_values_are_not_counted() -> None:
    """R-GAPF-07 (CHK-01): the Expected cells of the sheet Mate are no plan cells and HDS stores
    no expected value, so they stay uncounted; the summary, the sheet, the text and the JSON
    always say so, with their number and where they are written."""
    found = read_open_values(FLATSAT)
    assert (found.values, found.on_paper) == (0, 3)  # the count is unchanged (HF10-03: apart)
    line = (
        "Not counted: the Expected values of the sheet Mate (266 pins at 30 matings), which you "
        "write on the bench sheet from your procedure."
    )
    assert found.summary().endswith(line) and found.to_text().rstrip().endswith(line)
    assert found.to_dict()["mate_expected"] == {"count": 266, "matings": 30, "counted": False}
    last = found.table()[-1]
    assert last[:4] == ("flatsat", "Mate", "Expected", "266")
    assert "not counted" in last[6] and "wires --project" in last[7]  # entry 8


def test_rules_that_apply_only_to_power_pins_are_counted_apart() -> None:
    """R-GAPF-08 (CHK-06): a harness with no power pin and no voltage level does not list the
    power and level rules as values to fill in: they are counted apart, and the summary says
    why. The complete flatsat example then lists no rule at all."""
    found = read_open_values(FLATSAT)
    assert not [r for r in found.rows if r.kind == "rule"]
    assert found.not_for == 12 and found.to_dict()["rules_not_for_this_harness"] == 12
    assert "12 apply only to a harness with power pins or voltage levels" in found.summary()
    project = read_open_values(PROJECT)
    assert project.not_for == 1
    assert "1 applies only to a harness with power pins" in project.summary()


def test_each_rule_names_the_field_that_lets_it_run() -> None:
    """R-GAPF-09 (CHK-C07): a rule that waits on a pin value names the pin data of the
    connector, one that waits on a part rating names the part and config/parts.json; the
    column Missing is wide enough for the reasons."""
    by_rule = {r.rule: r for r in read_open_values(PROJECT).rows if r.kind == "rule"}
    pins = "Inspector of the connector: Pin data (sidecar connectors.<c>.pins.<p>)"
    assert by_rule["current-over-contact"].fill_in == pins
    assert by_rule["voltage-drop"].fill_in == pins
    part = "Inspector: Part (sidecar part_id), its ratings in config/parts.json"
    assert by_rule["part-unapproved"].fill_in == part
    assert by_rule["wire-voltage"].fill_in == part
    # wide enough for the reasons, and Fill in at and Waits on got room from it (VIS8-07)
    assert WIDTHS[COLUMNS.index("Missing")] >= 60
    assert WIDTHS[COLUMNS.index("Fill in at")] >= 100 and WIDTHS[COLUMNS.index("Waits on")] > 60
