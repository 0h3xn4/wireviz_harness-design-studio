# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""HF3 batch G1: plans that people filled in are never lost, and the test results count reads
what the cells say (HF3-01, HF3-04, HF3-06, HF3-16, HF3-17, HF3-18, HF3-19, HF3-26)."""

from __future__ import annotations

import json
import re
import shutil
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest
from test_plan_results import edit_test_sheet
from test_release_check import CLOSED

from hds.adapter import load_harness
from hds.cli import main
from hds.export import export_harness, modified_outputs
from hds.ods import plan_results, results_summary, write_plan, written_results
from hds.ods.results import OLD_REVISION, UNREADABLE, WRITTEN, PlanResults, copy_name
from hds.project_report import read_report, result_rows
from hds.project_status import read_status

NS = {
    "office": "urn:oasis:names:tc:opendocument:xmlns:office:1.0",
    "table": "urn:oasis:names:tc:opendocument:xmlns:table:1.0",
    "text": "urn:oasis:names:tc:opendocument:xmlns:text:1.0",
}
REV = "metadata:\n  revisions:\n    {rev}: {{date: 2026-12-01, changelog: first}}\n"


def _q(prefix: str, name: str) -> str:
    return f"{{{NS[prefix]}}}{name}"


def _edit(path: Path, fn) -> None:  # type: ignore[no-untyped-def]
    """Apply `fn(root)` to content.xml of the `.ods` at `path`."""
    with zipfile.ZipFile(path) as z:
        items = [(i, z.read(i.filename)) for i in z.infolist()]
    xml = dict((i.filename, d) for i, d in items)["content.xml"].decode("utf-8")
    for prefix, uri in re.findall(r'xmlns:([\w-]+)="([^"]+)"', xml):
        ET.register_namespace(prefix, uri)
    root = ET.fromstring(xml)
    fn(root)
    new = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    with zipfile.ZipFile(path, "w") as z:
        for info, data in items:
            z.writestr(info, new if info.filename == "content.xml" else data)


def _test_sheet(root: ET.Element) -> ET.Element:
    return next(t for t in root.iter(_q("table", "table")) if t.get(_q("table", "name")) == "Test")


def _cell(text: str) -> ET.Element:
    c = ET.Element(_q("table", "table-cell"), {_q("office", "value-type"): "string"})
    if text:
        ET.SubElement(c, _q("text", "p")).text = text
    return c


def _texts(row: ET.Element) -> list[str]:
    return ["".join(c.itertext()) for c in row if c.tag == _q("table", "table-cell")]


def append_row(path: Path, cells: list[str] | None = None, copy_first_test: str = "") -> None:
    """Add a row under the last row of the *Test* sheet: `cells`, or a copy of the first test
    row with the Result `copy_first_test` (a retest)."""

    def fn(root: ET.Element) -> None:
        sheet = _test_sheet(root)
        rows = list(sheet.iter(_q("table", "table-row")))
        tests = [r for r in rows if _texts(r)[6:7] in (["continuity"], ["isolation"])]
        parent = next(e for e in sheet.iter() if tests[-1] in list(e))
        at = list(parent).index(tests[-1]) + 1
        new = ET.Element(_q("table", "table-row"))
        texts = cells if cells is not None else [*_texts(tests[0])[:7], copy_first_test]
        for t in texts:
            new.append(_cell(t))
        parent.insert(at, new)

    _edit(path, fn)


def insert_column(path: Path, at: int, heading: str, values: list[str]) -> None:
    """Insert a column at index `at` of each row of the *Test* sheet from its headings on:
    `heading` in the heading row and `values` in the first test rows."""

    def fn(root: ET.Element) -> None:
        rows = list(_test_sheet(root).iter(_q("table", "table-row")))
        head = next(k for k, r in enumerate(rows) if _texts(r)[:1] == ["Test"])
        todo = list(values)
        for k, row in enumerate(rows[head:]):
            cells = [c for c in row if c.tag == _q("table", "table-cell")]
            if len(cells) <= at:
                continue
            text = heading if k == 0 else ""
            if k and todo and _texts(row)[6:7] in (["continuity"], ["isolation"]):
                text = todo.pop(0)
            row.insert(list(row).index(cells[at]), _cell(text))

    _edit(path, fn)


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    root = tmp_path / "project"
    root.mkdir()
    (root / "W001.yml").write_text(CLOSED, encoding="utf-8")
    write_plan(load_harness(root / "W001.yml"), root / "W001.ods")
    return root


def view(folder: Path):  # type: ignore[no-untyped-def]
    return load_harness(folder / "W001.yml")


# ---- HF3-01: `plan` refuses to write over test records ------------------------------------------
def test_plan_refuses_to_replace_a_plan_with_written_results(
    folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    edit_test_sheet(folder / "W001.ods", ["PASS", "PASS"])
    before = (folder / "W001.ods").read_bytes()
    assert main(["plan", str(folder / "W001.yml")]) == 1
    err = capsys.readouterr().err
    assert "holds 2 written test results" in err and "nothing written" in err
    assert "--force" in err and "W001.results-" in err
    assert (folder / "W001.ods").read_bytes() == before
    assert sorted(p.name for p in folder.iterdir()) == ["W001.ods", "W001.yml"]


def test_plan_force_keeps_a_dated_copy_of_the_results(
    folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    edit_test_sheet(folder / "W001.ods", ["PASS", "PASS"])
    before = (folder / "W001.ods").read_bytes()
    assert main(["plan", str(folder / "W001.yml"), "--force"]) == 0
    copies = sorted(folder.glob("W001.results-*.ods"))
    assert len(copies) == 1 and copies[0].read_bytes() == before
    assert f"kept a copy of the old plan as {copies[0]}" in capsys.readouterr().out
    assert written_results(folder / "W001.ods") == 0
    # a second replace on the same day does not overwrite the first copy
    edit_test_sheet(folder / "W001.ods", ["again"])
    assert main(["plan", str(folder / "W001.yml"), "--force"]) == 0
    assert len(list(folder.glob("W001.results-*.ods"))) == 2


def test_plan_without_results_replaces_without_a_copy(folder: Path) -> None:
    assert main(["plan", str(folder / "W001.yml")]) == 0
    assert not list(folder.glob("W001.results-*"))


def test_copy_names_never_clash(tmp_path: Path) -> None:
    import datetime as dt

    plan = tmp_path / "W1.ods"
    day = dt.date(2026, 12, 18)
    assert copy_name(plan, day).name == "W1.results-2026-12-18.ods"
    (tmp_path / "W1.results-2026-12-18.ods").write_bytes(b"x")
    assert copy_name(plan, day).name == "W1.results-2026-12-18-2.ods"


# ---- HF3-04: export --force and Replace keep the old plan ---------------------------------------
def test_export_refuses_over_a_filled_plan_made_by_plan(folder: Path) -> None:
    """No provenance file (the plan came from `plan`): the results still stop the export."""
    edit_test_sheet(folder / "W001.ods", ["PASS"])
    assert modified_outputs(folder, "W001") == ["W001.ods"]
    result = export_harness(folder / "W001.yml", folder, view=view(folder))
    assert result.refused == ["W001.ods"]


def test_export_force_keeps_the_filled_plan(folder: Path) -> None:
    edit_test_sheet(folder / "W001.ods", ["PASS", "FAIL"])
    before = (folder / "W001.ods").read_bytes()
    result = export_harness(folder / "W001.yml", folder, view=view(folder), force=True)
    assert result.kept is not None and result.kept.read_bytes() == before
    assert result.kept_written == 2
    assert result.kept.name.startswith("W001.results-")
    assert written_results(folder / "W001.ods") == 0


def test_cli_export_names_the_written_results(
    folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    edit_test_sheet(folder / "W001.ods", ["PASS"])
    assert main(["export", str(folder / "W001.yml")]) == 1
    err = capsys.readouterr().err
    assert "holds 1 written test result." in err and "W001.results-<date>.ods" in err


def test_the_changed_note_says_the_export_keeps_the_results(folder: Path) -> None:
    edit_test_sheet(folder / "W001.ods", ["ok"])
    (folder / "W001.yml").write_text(CLOSED.replace("SIG]", "DATA]"), encoding="utf-8")
    got = plan_results(view(folder), folder)
    assert "keeps a copy of the old plan with its results: W001.results-<date>.ods" in got.note


# ---- HF3-06: the Result texts are shown, not only counted ---------------------------------------
def test_each_result_text_is_listed_with_its_count(folder: Path) -> None:
    edit_test_sheet(folder / "W001.ods", ["PASS", "FAIL 0.0 MOhm", "TBD", "PASS"])
    got = plan_results(view(folder), folder)
    assert got.texts == (("PASS", 2), ("FAIL 0.0 MOhm", 1), ("TBD", 1))
    assert got.text() == '4 of 4 written: "PASS" 2, "FAIL 0.0 MOhm" 1, "TBD" 1'
    assert got.to_dict()["results"] == {"PASS": 2, "FAIL 0.0 MOhm": 1, "TBD": 1}


def test_many_texts_are_cut_in_the_cell_and_listed_in_the_note(folder: Path) -> None:
    edit_test_sheet(folder / "W001.ods", ["a", "b", "c", "d"])
    got = plan_results(view(folder), folder)
    assert got.text() == '4 of 4 written: "a" 1, "b" 1, "c" 1, 1 more text'
    assert 'Result texts: "a" 1, "b" 1, "c" 1, "d" 1 (not judged by the tool)' in got.note


def test_the_summary_cannot_be_read_as_passed() -> None:
    results = [PlanResults(WRITTEN, 8, 8, texts=(("PASS", 8),)), PlanResults("not exported")]
    line = results_summary(results)
    assert line == "Test results: 8 of 8 rows filled in, in 1 of 2 plans (1 not exported)"
    assert "plans in out/" in results_summary(results, ("out/",))


def test_drc_project_json_carries_the_texts(
    folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    edit_test_sheet(folder / "W001.ods", ["PASS", "FAIL"])
    assert main(["drc", "--project", str(folder), "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["harnesses"][0]["tests"]["results"] == {"FAIL": 1, "PASS": 1}
    assert data["tests"]["results"] == {"FAIL": 1, "PASS": 1}
    assert "Test results: 2 of 4 rows filled in, in 1 of 1 plans" in data["summary"]


def test_the_project_report_has_a_sheet_of_result_texts(folder: Path) -> None:
    edit_test_sheet(folder / "W001.ods", ["PASS", "FAIL"])
    report = read_report(folder)
    assert "Test results" in report.sheet_names()
    assert result_rows(report.status) == [
        ("W001.yml", "2 of 4 written", "FAIL", "1"),
        ("W001.yml", "2 of 4 written", "PASS", "1"),
    ]


# ---- HF3-16: a retest row or a note row is not "changed" ----------------------------------------
def test_a_retest_row_is_one_test_with_two_results(folder: Path) -> None:
    edit_test_sheet(folder / "W001.ods", ["FAIL"])
    append_row(folder / "W001.ods", copy_first_test="PASS after rework")
    got = plan_results(view(folder), folder)
    assert got.state == WRITTEN and (got.written, got.total) == (1, 4)
    assert dict(got.texts) == {"FAIL": 1, "PASS after rework": 1}
    assert "repeat a test; each test counts once" in got.note


def test_a_note_row_is_named_and_not_counted(folder: Path) -> None:
    edit_test_sheet(folder / "W001.ods", ["PASS"])
    append_row(folder / "W001.ods", ["Tested 2026-12-20 on bench 2, meter SN 1234"])
    got = plan_results(view(folder), folder)
    assert got.state == WRITTEN and (got.written, got.total) == (1, 4)
    assert "are no rows of the export; not counted" in got.note


# ---- HF3-17: the Result column is found by its heading ------------------------------------------
def test_a_column_inserted_before_result_is_not_read_as_results(folder: Path) -> None:
    insert_column(folder / "W001.ods", 7, "Measured [Ohm]", ["0.1", "0.2"])
    assert plan_results(view(folder), folder).text() == "0 of 4 written"
    edit_test_sheet(folder / "W001.ods", [])  # nothing; then results in the moved column


def test_results_in_the_moved_result_column_count(folder: Path) -> None:
    insert_column(folder / "W001.ods", 7, "Measured [Ohm]", [])

    def fill(root: ET.Element) -> None:
        for row in _test_sheet(root).iter(_q("table", "table-row")):
            cells = [c for c in row if c.tag == _q("table", "table-cell")]
            if _texts(row)[6:7] == ["continuity"]:
                ET.SubElement(cells[8], _q("text", "p")).text = "PASS"

    _edit(folder / "W001.ods", fill)
    got = plan_results(view(folder), folder)
    assert got.text() == '2 of 4 written: "PASS" 2'


def test_a_sheet_without_a_result_column_cannot_be_read(folder: Path) -> None:
    def rename(root: ET.Element) -> None:
        for row in _test_sheet(root).iter(_q("table", "table-row")):
            for c in row:
                p = c.find(_q("text", "p"))
                if p is not None and p.text == "Result":
                    p.text = "Outcome"

    _edit(folder / "W001.ods", rename)
    got = plan_results(view(folder), folder)
    assert got.state == UNREADABLE and "has no column Result" in got.note


# ---- HF3-18: a plan of another revision is not counted ------------------------------------------
def test_a_plan_of_an_older_revision_is_not_counted(folder: Path) -> None:
    (folder / "W001.yml").write_text(REV.format(rev="A") + CLOSED, encoding="utf-8")
    write_plan(view(folder), folder / "W001.ods")
    edit_test_sheet(folder / "W001.ods", ["PASS", "PASS", "PASS", "PASS"])
    assert plan_results(view(folder), folder).state == WRITTEN
    (folder / "W001.yml").write_text(REV.format(rev="B") + CLOSED, encoding="utf-8")
    got = plan_results(view(folder), folder)
    assert got.state == OLD_REVISION and not got.counted
    assert got.text() == "4 of 4 written (plan of rev A)"
    assert "W001.ods is the plan of revision A, the harness is now revision B" in got.note
    assert got.to_dict()["plan_revision"] == "A"
    assert "1 plan of an older revision" in results_summary([got])


def test_a_plan_without_revision_for_a_harness_with_one(folder: Path) -> None:
    edit_test_sheet(folder / "W001.ods", ["PASS"])
    (folder / "W001.yml").write_text(REV.format(rev="B") + CLOSED, encoding="utf-8")
    got = plan_results(view(folder), folder)
    assert got.state == OLD_REVISION and got.text() == "1 of 4 written (plan of no revision)"


# ---- HF3-19: plans in the folder of the last export ---------------------------------------------
def test_the_project_finds_plans_in_the_folder_of_the_last_export(folder: Path) -> None:
    out = folder / "out"
    (folder / "W001.ods").unlink()
    export_harness(folder / "W001.yml", out, view=view(folder))
    edit_test_sheet(out / "W001.ods", ["PASS"])
    status = read_status(folder)
    row = status.rows[0]
    assert row.tests is not None and row.tests.text() == '1 of 4 written: "PASS" 1'
    assert "outputs in out/ (the folder of the last export)" in row.note()
    # the provenance of out/ is read too; a filled plan alone is test records (HF5-05)
    assert row.outputs == "current"
    assert "its plan holds 1 written test result" in row.note()
    assert "1 of 4 rows filled in" in read_report(folder).status.summary()


def test_the_given_outputs_folder_wins(folder: Path, tmp_path: Path) -> None:
    out = folder / "out"
    (folder / "W001.ods").unlink()
    export_harness(folder / "W001.yml", out, view=view(folder))
    other = tmp_path / "other"
    other.mkdir()
    assert read_status(folder, outputs=other).rows[0].tests.state == "not exported"  # type: ignore[union-attr]


# ---- HF3-26: results in an .xlsx or a copied sheet ----------------------------------------------
def test_an_xlsx_next_to_the_plan_is_named(folder: Path) -> None:
    (folder / "W001.xlsx").write_bytes(b"PK")
    got = plan_results(view(folder), folder)
    assert "results may be in W001.xlsx; save it as .ods (W001.ods) to count them" in got.note
    shutil.move(folder / "W001.ods", folder / "gone.ods")
    assert "W001.xlsx" in plan_results(view(folder), folder).note


def test_a_copied_test_sheet_is_named(folder: Path) -> None:
    def copy_sheet(root: ET.Element) -> None:
        import copy

        sheet = _test_sheet(root)
        parent = next(e for e in root.iter() if sheet in list(e))
        twin = copy.deepcopy(sheet)
        twin.set(_q("table", "name"), "Test (2)")
        parent.insert(list(parent).index(sheet) + 1, twin)

    _edit(folder / "W001.ods", copy_sheet)
    got = plan_results(view(folder), folder)
    assert got.text() == "0 of 4 written"
    assert "results may be in the sheet Test (2) of W001.ods" in got.note
