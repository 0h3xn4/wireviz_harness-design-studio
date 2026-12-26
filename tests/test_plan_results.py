# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""How far testing got (roadmap R49): the status table (`drc --project`) counts the written
*Result* cells of the *Test* sheet of each filled-in plan, `12 of 40 written`, and says when a
plan is not exported, cannot be read or no longer holds the tests of the harness. The tool counts
what the person wrote and does not judge pass or fail. Nothing is stored. EXAMPLE values only."""

from __future__ import annotations

import csv
import io
import json
import re
import shutil
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest
from test_release_check import CLOSED, YML

from hds.adapter import load_harness
from hds.cli import main
from hds.odf_read import OdsError, ods_rows
from hds.ods import plan_results, results_summary, write_plan
from hds.ods.results import CHANGED, NO_TESTS, NOT_EXPORTED, UNREADABLE, WRITTEN, PlanResults
from hds.project_status import COLUMNS, read_status, status_ods

NS = {
    "office": "urn:oasis:names:tc:opendocument:xmlns:office:1.0",
    "table": "urn:oasis:names:tc:opendocument:xmlns:table:1.0",
    "text": "urn:oasis:names:tc:opendocument:xmlns:text:1.0",
}
ONE_PIN = "connectors:\n  J1: {pins: [1]}\ncables:\n  W1: {wirecount: 1}\nconnections:\n  - - J1: [1]\n    - W1: [1]\n"  # fmt: skip  # noqa: E501


def _q(prefix: str, name: str) -> str:
    return f"{{{NS[prefix]}}}{name}"


def edit_test_sheet(path: Path, results: list[str] | None = None, reverse: bool = False) -> None:
    """Do to the plan what a person does in LibreOffice: write `results` into the *Result*
    cells of the first tests (rows with *Expected* `continuity` or `isolation`), and with
    `reverse` sort the rows under the headings the other way round."""
    with zipfile.ZipFile(path) as z:
        items = [(i, z.read(i.filename)) for i in z.infolist()]
    xml = dict((i.filename, d) for i, d in items)["content.xml"].decode("utf-8")
    for prefix, uri in re.findall(r'xmlns:([\w-]+)="([^"]+)"', xml):
        ET.register_namespace(prefix, uri)
    root = ET.fromstring(xml)
    sheet = next(t for t in root.iter(_q("table", "table")) if t.get(_q("table", "name")) == "Test")
    rows = list(sheet.iter(_q("table", "table-row")))  # the headings are in the header rows
    texts = [["".join(c.itertext()) for c in r if c.tag == _q("table", "table-cell")] for r in rows]
    head = next(k for k, t in enumerate(texts) if t[:1] == ["Test"])
    body = [r for r, t in zip(rows[head + 1 :], texts[head + 1 :], strict=True) if any(t)]
    todo = list(results or [])
    for row in body:
        cells = [c for c in row if c.tag == _q("table", "table-cell")]
        if todo and "".join(cells[6].itertext()) in ("continuity", "isolation"):
            cells[7].set(_q("office", "value-type"), "string")
            ET.SubElement(cells[7], _q("text", "p")).text = todo.pop(0)
    assert not todo, "fewer tests than results"
    if reverse:
        parent = next(e for e in sheet.iter() if body[0] in list(e))
        assert all(row in list(parent) for row in body)
        at = list(parent).index(body[0])
        for row in body:
            parent.remove(row)
        for k, row in enumerate(reversed(body)):
            parent.insert(at + k, row)
    new = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    with zipfile.ZipFile(path, "w") as z:
        for info, data in items:
            z.writestr(info, new if info.filename == "content.xml" else data)


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    """W001 (two nets: 2 continuity and 2 isolation tests) with its plan W001.ods; W002 (one net
    ends open: 1 continuity and 2 isolation tests) without a plan."""
    root = tmp_path / "project"
    root.mkdir()
    (root / "W001.yml").write_text(CLOSED, encoding="utf-8")
    (root / "W002.yml").write_text(YML, encoding="utf-8")
    write_plan(load_harness(root / "W001.yml"), root / "W001.ods")
    return root


def cells(root: Path, outputs: Path | None = None) -> dict[str, dict[str, str]]:
    status = read_status(root, outputs=outputs)
    return {r.file: dict(zip(COLUMNS, r.cells(), strict=True)) for r in status.rows}


def test_a_plan_just_exported_has_no_result_written(folder: Path) -> None:
    got = plan_results(load_harness(folder / "W001.yml"), folder)
    assert got == PlanResults(WRITTEN, 0, 4)
    assert got.text() == "0 of 4 written"


def test_a_harness_without_a_plan_is_not_exported(folder: Path) -> None:
    got = plan_results(load_harness(folder / "W002.yml"), folder)
    assert got.state == NOT_EXPORTED and got.text() == "not exported"


def test_every_written_result_counts_whatever_it_says(folder: Path) -> None:
    """The person writes what they measured; the tool does not judge pass or fail."""
    edit_test_sheet(folder / "W001.ods", ["0.1 ohm", "FAIL: open", "  "])
    got = plan_results(load_harness(folder / "W001.yml"), folder)
    assert got.text() == '2 of 4 written: "0.1 ohm" 1, "FAIL: open" 1'  # blanks: not written


def test_a_sorted_test_sheet_still_counts(folder: Path) -> None:
    edit_test_sheet(folder / "W001.ods", ["ok", "ok", "ok"], reverse=True)
    got = plan_results(load_harness(folder / "W001.yml"), folder)
    assert got.text() == '3 of 4 written: "ok" 3'


def test_a_plan_whose_tests_changed_is_not_counted(folder: Path) -> None:
    """A signal changed after the export: the results were written for other tests."""
    edit_test_sheet(folder / "W001.ods", ["ok"])
    (folder / "W001.yml").write_text(CLOSED.replace("SIG]", "DATA]"), encoding="utf-8")
    got = plan_results(load_harness(folder / "W001.yml"), folder)
    assert got.state == CHANGED
    # the counts of the retest list (R168): the signal of one net changed, so its continuity
    # test and its isolation test are renamed, the same pins (CHKG-03)
    assert got.text() == (
        "plan changed since export: 0 new, 0 changed, 2 renamed, 0 gone tests; see the retest list"
    )
    assert (got.written, got.total) == (1, 4)
    assert "W001.ods" in got.note and "1 of 4 results written for the old tests" in got.note


def test_a_plan_that_cannot_be_read_says_why(folder: Path) -> None:
    (folder / "W001.ods").write_bytes(b"not a zip")
    got = plan_results(load_harness(folder / "W001.yml"), folder)
    assert got.state == UNREADABLE and "W001.ods" in got.note


def test_a_table_without_a_test_sheet_cannot_be_read(folder: Path) -> None:
    from hds.ods import table_ods

    (folder / "W001.ods").write_bytes(table_ods("W001", "Status", ("A",), [("1",)], (20.0,)))
    got = plan_results(load_harness(folder / "W001.yml"), folder)
    assert got.state == UNREADABLE and "no sheet Test" in got.note


def test_a_harness_without_a_test_has_no_tests(tmp_path: Path) -> None:
    (tmp_path / "W009.yml").write_text(ONE_PIN, encoding="utf-8")
    write_plan(load_harness(tmp_path / "W009.yml"), tmp_path / "W009.ods")
    assert plan_results(load_harness(tmp_path / "W009.yml"), tmp_path).state == NO_TESTS


def test_the_summary_adds_the_counted_plans_and_names_the_others() -> None:
    assert results_summary([]) == ""
    both = [PlanResults(WRITTEN, 3, 4), PlanResults(WRITTEN, 0, 8), PlanResults(NO_TESTS)]
    assert results_summary(both) == "Test results: 3 of 12 rows filled in, in 2 of 3 plans"
    other = [*both, PlanResults(NOT_EXPORTED), PlanResults(NOT_EXPORTED), PlanResults(CHANGED)]
    assert results_summary(other) == (
        "Test results: 3 of 12 rows filled in, in 2 of 6 plans (2 not exported, 1 plan changed "
        "since export)"
    )
    assert results_summary([PlanResults(NOT_EXPORTED)]) == (
        "Test results: none counted (1 not exported)"
    )


def test_the_status_table_has_the_column_test_results(folder: Path) -> None:
    edit_test_sheet(folder / "W001.ods", ["ok", "ok"])
    assert COLUMNS[-3:] == ("Test results", "Note", "Sub-Version")
    got = cells(folder)
    assert got["W001.yml"]["Test results"] == '2 of 4 written: "ok" 2'
    assert got["W002.yml"]["Test results"] == "not exported"
    status = read_status(folder)
    assert (
        "Test results: 2 of 4 rows filled in, in 1 of 2 plans (1 not exported)." in status.summary()
    )
    text = status.to_text()
    assert "Test results" in text.splitlines()[2] and "2 of 4 written" in text


def test_the_plan_is_read_in_the_outputs_folder(folder: Path, tmp_path: Path) -> None:
    out = tmp_path / "out"
    out.mkdir()
    shutil.move(folder / "W001.ods", out / "W001.ods")
    assert cells(folder)["W001.yml"]["Test results"] == "not exported"
    assert cells(folder, out)["W001.yml"]["Test results"] == "0 of 4 written"


def test_a_changed_plan_says_why_in_the_note(folder: Path) -> None:
    (folder / "W001.yml").write_text(CLOSED.replace("SIG]", "DATA]"), encoding="utf-8")
    row = cells(folder)["W001.yml"]
    assert row["Test results"].startswith("plan changed since export: ")
    assert "the tests of the harness changed since the plan was exported" in row["Note"]


def test_the_json_csv_and_ods_carry_the_test_results(
    folder: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    edit_test_sheet(folder / "W001.ods", ["ok"])
    assert main(["drc", "--project", str(folder), "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    by = {h["file"]: h for h in data["harnesses"]}
    assert by["W001.yml"]["tests"] == {
        "status": "written",
        "written": 1,
        "total": 4,
        "results": {"ok": 1},
    }
    assert by["W002.yml"]["tests"] == {"status": "not exported", "written": 0, "total": 0}
    assert data["tests"] == {
        "written": 1,
        "total": 4,
        "plans": {"written": 1, "not exported": 1},
        "results": {"ok": 1},
    }
    out = tmp_path / "status.csv"
    assert main(["drc", "--project", str(folder), "--export", str(out)]) == 0
    table = list(csv.reader(io.StringIO(out.read_text(encoding="utf-8"))))
    assert table[0][-3:] == ["Test results", "Note", "Sub-Version"]
    assert table[1][-3] == '1 of 4 written: "ok" 1'
    ods = tmp_path / "status.ods"
    ods.write_bytes(status_ods(read_status(folder)))
    sheet = [row for _, row in ods_rows(ods)]
    assert any(row[-3:] == ["Test results", "Note", "Sub-Version"] for row in sheet)
    assert any('1 of 4 written: "ok" 1' in row for row in sheet)


def test_reading_the_results_writes_nothing(folder: Path) -> None:
    edit_test_sheet(folder / "W001.ods", ["ok"])
    before = {p.name: p.read_bytes() for p in folder.iterdir()}
    read_status(folder)
    assert {p.name: p.read_bytes() for p in folder.iterdir()} == before


def test_ods_rows_reads_a_sheet_by_name(folder: Path) -> None:
    rows = [r for _, r in ods_rows(folder / "W001.ods", "Test")]
    assert any(r[:2] == ["Test", "Net"] for r in rows)
    with pytest.raises(OdsError, match="no sheet Nowhere"):
        list(ods_rows(folder / "W001.ods", "Nowhere"))


def _rows_whole(monkeypatch: pytest.MonkeyPatch, path: Path, sheet: str) -> list[list[str]]:
    """The rows of `sheet` read from the whole `content.xml` (no cut)."""
    import hds.odf_read as odf_read

    with monkeypatch.context() as m:
        m.setattr(odf_read, "_one_sheet", lambda data, name: None)
        return [r for _, r in ods_rows(path, sheet)]


def test_the_test_sheet_is_read_alone_with_the_rows_of_the_whole_file(
    folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Roadmap R55: a reader of one sheet parses only that sheet of `content.xml`, with the same
    rows as a read of the whole file; also after LibreOffice-like edits of the sheet."""
    from hds.odf_read import _one_sheet

    plan = folder / "W001.ods"
    with zipfile.ZipFile(plan) as z:
        data = z.read("content.xml")
    part = _one_sheet(data, "Test")
    assert part is not None and len(part) < len(data) / 3
    for sheet in ("Test", "Cover", "BOM"):
        assert [r for _, r in ods_rows(plan, sheet)] == _rows_whole(monkeypatch, plan, sheet)
    edit_test_sheet(plan, ["pass", "12 MOhm"], reverse=True)
    rows = [r for _, r in ods_rows(plan, "Test")]
    assert rows == _rows_whole(monkeypatch, plan, "Test")
    assert any("12 MOhm" in r for r in rows)
    assert plan_results(load_harness(folder / "W001.yml"), folder).written == 2


def _ods(path: Path, body: str) -> Path:
    content = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        f'<office:document-content xmlns:office="{NS["office"]}" xmlns:table="{NS["table"]}" '
        f'xmlns:text="{NS["text"]}"><office:body><office:spreadsheet>{body}'
        "</office:spreadsheet></office:body></office:document-content>"
    )
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("mimetype", "application/vnd.oasis.opendocument.spreadsheet")
        z.writestr("content.xml", content)
    return path


def _sheet(name: str, cells: list[str], inner: str = "") -> str:
    tds = "".join(f"<table:table-cell><text:p>{c}</text:p></table:table-cell>" for c in cells)
    return f'<table:table table:name="{name}"><table:table-row>{tds}</table:table-row>{inner}</table:table>'  # noqa: E501


def test_a_sheet_the_cut_is_not_sure_of_is_read_from_the_whole_file(tmp_path: Path) -> None:
    """Roadmap R55: a comment, a CDATA section, a name that needs escaping or a sheet that nests a
    table is read from the whole file, so the rows are always those of the file."""
    from hds.odf_read import _one_sheet

    nested = _sheet("Test", ["a"], inner=_sheet("Inner", ["x"])) + _sheet("Other", ["z"])
    path = _ods(tmp_path / "nested.ods", nested)
    assert [r for _, r in ods_rows(path, "Test")] == [["a"], ["x"]]
    assert [r for _, r in ods_rows(path, "Other")] == [["z"]]
    commented = "<!-- " + _sheet("Test", ["fake"]) + " -->" + _sheet("Test", ["real"])
    assert _one_sheet(commented.encode(), "Test") is None
    path = _ods(tmp_path / "comment.ods", commented)
    assert [r for _, r in ods_rows(path, "Test")] == [["real"]]
    assert _one_sheet(b"<office:document-content>", 'A"B') is None
    with pytest.raises(OdsError, match="no sheet Nowhere"):
        list(ods_rows(_ods(tmp_path / "one.ods", _sheet("Test", ["a"])), "Nowhere"))
