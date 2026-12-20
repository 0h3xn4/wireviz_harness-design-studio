# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The change register against the filled plan, the status and the checks (HF8-08, HF8-12,
HF8-18; R-HFF-53, R-HFF-54), on a copy of the flatsat example (W201 has the register SV001,
SV002).

- HF8-08: a register-only export over a filled plan carries the bench-typed cells that match a
  row of the new plan (the Workmanship *Done* ticks and joint locations) and names every typed
  cell it does not carry; a typed row that two rows fit still refuses without --force.
- HF8-12: after a register-only change the project status does not say that the results were
  written for an older harness when the export carries them over.
- HF8-18: `export --check`, `export --project --check` and the project status name the "no new
  row" warning while it stands."""

from __future__ import annotations

import re
import shutil
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest
from test_plan_results import edit_test_sheet

from hds.adapter import load_harness
from hds.cli import main
from hds.export import ExportResult, export_harness, keeps_plan
from hds.odf_read import ods_rows
from hds.ods import plan_results

needs_dot = pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz dot is missing")
FLATSAT = Path(__file__).resolve().parents[1] / "src" / "hds" / "examples" / "flatsat"
SV003 = "- version: SV003\n  date: '2026-12-20'\n  by: EXAMPLE\n  text: typo fix (EXAMPLE)\n"
LENGTH = "    length: 2.5\n"
NO_ROW = "W201 changed since SV002 was exported, but the change register has no new row"
NS = {
    "table": "urn:oasis:names:tc:opendocument:xmlns:table:1.0",
    "text": "urn:oasis:names:tc:opendocument:xmlns:text:1.0",
    "office": "urn:oasis:names:tc:opendocument:xmlns:office:1.0",
}


def _q(prefix: str, name: str) -> str:
    return f"{{{NS[prefix]}}}{name}"


def set_cells(path: Path, sheet: str, cells: dict[tuple[int, int], str]) -> None:
    """Type `cells` ((row, column) from 1, as the sheet shows them) into the sheet `sheet` of
    the plan, as a person does in LibreOffice."""
    with zipfile.ZipFile(path) as z:
        items = [(i, z.read(i.filename)) for i in z.infolist()]
    xml = dict((i.filename, d) for i, d in items)["content.xml"].decode("utf-8")
    for prefix, uri in re.findall(r'xmlns:([\w-]+)="([^"]+)"', xml):
        ET.register_namespace(prefix, uri)
    root = ET.fromstring(xml)
    table = next(t for t in root.iter(_q("table", "table")) if t.get(_q("table", "name")) == sheet)
    rows = list(table.iter(_q("table", "table-row")))
    tags = (_q("table", "table-cell"), _q("table", "covered-table-cell"))
    for (r, c), text in cells.items():
        while len(rows) < r:  # a row under the last one of the plan
            rows.append(ET.SubElement(table, _q("table", "table-row")))
        row = rows[r - 1]
        assert row.get(_q("table", "number-rows-repeated")) is None
        for cell in [x for x in row if x.tag in tags]:  # one element per cell
            n = int(cell.attrib.pop(_q("table", "number-columns-repeated"), "1"))
            at = list(row).index(cell)
            for k in range(1, n):
                row.insert(at + k, ET.fromstring(ET.tostring(cell)))
        own = [x for x in row if x.tag in tags]
        while len(own) < c:
            own.append(ET.SubElement(row, _q("table", "table-cell")))
        cell = own[c - 1]
        for child in list(cell):
            cell.remove(child)
        cell.set(_q("office", "value-type"), "string")
        ET.SubElement(cell, _q("text", "p")).text = text
    new = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    with zipfile.ZipFile(path, "w") as z:
        for info, data in items:
            z.writestr(info, new if info.filename == "content.xml" else data)


def _cell(path: Path, sheet: str, r: int, c: int) -> str:
    for n, cells in ods_rows(path, sheet):
        if n == r:
            return cells[c - 1] if c <= len(cells) else ""
    return ""


@pytest.fixture
def work(tmp_path: Path) -> Path:
    root = tmp_path / "fs"
    shutil.copytree(FLATSAT, root)
    return root


def _export(work: Path, **kw: object) -> ExportResult:
    return export_harness(work / "W201.yml", work / "out", config_dir=work / "config", **kw)  # type: ignore[arg-type]


def _edit(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def _add_row(work: Path) -> None:
    _edit(work / "W201.meta.yaml", "layout:\n", f"{SV003}layout:\n")


# rows of Workmanship of W201: 6 `PCDU_J7 crimp` (E: Done), 8 `S1 joint` (D: Location, empty),
# 16 the row of the joint S1 (D: Location, `to fill in`)
BENCH = {(6, 5): "done", (8, 4): "200 mm from PCDU_J7", (16, 4): "at 200 mm"}


# ---- R-HFF-53: a register-only export carries the bench cells (HF8-08) --------------------------
@needs_dot
def test_a_register_only_export_carries_the_workmanship_cells(
    work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _export(work)
    plan = work / "out" / "W201.ods"
    edit_test_sheet(plan, ["pass", "pass"])
    set_cells(plan, "Workmanship", BENCH)
    _add_row(work)
    capsys.readouterr()
    args = ["export", str(work / "W201.yml"), "-o", str(work / "out")]
    assert main([*args, "--config", str(work / "config")]) == 0
    out = capsys.readouterr()
    assert "2 written results and 3 other typed cells carried over" in out.out
    assert "not carried" not in out.err
    for (r, c), text in BENCH.items():
        assert _cell(plan, "Workmanship", r, c) == text
    assert "SV003" in [c for _, cells in ods_rows(plan, "Cover") for c in cells]


@needs_dot
def test_the_result_counts_the_cells_and_the_plan_check_passes(work: Path) -> None:
    _export(work, overview_pdf=True)
    plan = work / "out" / "W201.ods"
    set_cells(plan, "Workmanship", BENCH)  # no test result: carried too (it refused before)
    _add_row(work)
    assert keeps_plan(work / "W201.yml", work / "out", work / "config") == 0
    result = _export(work, overview_pdf=True)
    assert result.refused == [] and result.plan_problems == [] and result.failed == []
    assert result.carried == 0 and result.carried_cells == 3 and result.not_carried == ""
    assert _cell(plan, "Workmanship", 6, 5) == "done"
    assert list((work / "out").glob("W201.results-*.ods"))


@needs_dot
def test_cover_and_label_fill_ins_are_carried(work: Path) -> None:
    side = work / "W201.meta.yaml"
    _edit(side, "  label: W201 (EXAMPLE)\n", "")
    _edit(side, "Serial number: FS-W201-001 (EXAMPLE), ", "")
    _export(work)
    plan = work / "out" / "W201.ods"
    assert _cell(plan, "Cover", 9, 6) == "to fill in" == _cell(plan, "Labels", 4, 5)
    set_cells(plan, "Cover", {(9, 6): "FS-W201-007"})
    set_cells(plan, "Labels", {(4, 5): "W201 bench"})
    _add_row(work)
    result = _export(work)
    assert result.refused == [] and result.plan_problems == [] and result.carried_cells == 2
    assert _cell(plan, "Cover", 9, 6) == "FS-W201-007"
    assert _cell(plan, "Labels", 4, 5) == "W201 bench"
    assert _cell(plan, "Cover", 8, 6) == "SV003"  # the register cell is the tool's, not typed


@needs_dot
def test_a_typed_cell_that_is_not_carried_is_named(work: Path) -> None:
    _export(work)
    plan = work / "out" / "W201.ods"
    edit_test_sheet(plan, ["pass"])
    set_cells(plan, "Workmanship", {(6, 5): "done", (7, 6): "see bench log 12"})  # F: no column
    set_cells(plan, "Labels", {(8, 5): "W201-W1-1 (new sleeve)"})  # over a tool value
    _add_row(work)
    result = _export(work)
    assert result.refused == [] and result.plan_problems == []
    assert result.carried == 1 and result.carried_cells == 1
    assert result.not_carried == "Labels E8; Workmanship F7"
    [note] = [w for w in result.warnings if "not carried" in w]
    assert note.startswith("W201.ods: 2 typed cells of the filled plan are not carried")
    assert "(Labels E8; Workmanship F7)" in note and "W201.results-" in note
    assert _cell(plan, "Labels", 8, 5) == "W201-W1-1"  # the tool value stays


@needs_dot
def test_a_typed_row_that_two_rows_fit_still_refuses(work: Path) -> None:
    _export(work)
    plan = work / "out" / "W201.ods"
    edit_test_sheet(plan, ["pass"])
    # a copy of the check row 18 typed into row 30, ticked: rows 18 and 30 fit, neither is sure
    row18 = [c for n, c in ods_rows(plan, "Workmanship") if n == 18][0]
    set_cells(plan, "Workmanship", {(30, 1): row18[0], (30, 2): row18[1], (30, 5): "done"})
    set_cells(plan, "Workmanship", {(18, 5): "done 2"})
    _add_row(work)
    result = _export(work)
    assert result.refused == ["W201.ods"]


@needs_dot
def test_project_check_names_the_carried_cells(
    work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _export(work)
    plan = work / "out" / "W201.ods"
    edit_test_sheet(plan, ["pass", "pass"])
    set_cells(plan, "Workmanship", {(6, 5): "done", (7, 6): "see bench log 12"})
    _add_row(work)
    capsys.readouterr()
    main(["export", "--project", str(work), "--check", "-o", str(work / "out")])
    out = capsys.readouterr().out
    line = next(t for t in out.splitlines() if t.startswith("W201.yml:"))
    assert "plan holds 2 written test results and 1 other typed cell" in line
    assert "the export carries them over into the new plan" in line
    assert "not carried: Workmanship F7" in line


# ---- R-HFF-54: the status and the checks agree with the register (HF8-12, HF8-18) ---------------
@needs_dot
def test_the_status_trusts_results_that_the_export_carries_over(work: Path) -> None:
    _export(work)
    plan = work / "out" / "W201.ods"
    edit_test_sheet(plan, ["pass", "pass"])
    _add_row(work)
    view = load_harness(work / "W201.yml", None, work / "config")
    got = plan_results(view, work / "out")
    assert got.state == "written" and got.written == 2 and not got.harness_changed
    assert "harness changed" not in got.text()
    assert "only the change register changed since this plan" in got.note
    assert "the next export carries the results over" in got.note
    assert "written for the harness as it was" not in got.note


@needs_dot
def test_a_design_change_still_says_the_harness_changed(work: Path) -> None:
    _export(work)
    edit_test_sheet(work / "out" / "W201.ods", ["pass"])
    _edit(work / "W201.yml", LENGTH, "    length: 3.5\n")
    view = load_harness(work / "W201.yml", None, work / "config")
    got = plan_results(view, work / "out")
    assert got.harness_changed and "written for the harness as it was" in got.note


@needs_dot
def test_check_and_status_name_the_missing_change_row(
    work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from hds.project_status import read_status

    _export(work)
    _edit(work / "W201.yml", LENGTH, "    length: 3.5\n")
    first = _export(work)
    assert NO_ROW in first.register_note
    second = _export(work)  # the warning holds on a second export
    assert NO_ROW in second.register_note
    capsys.readouterr()
    yml = str(work / "W201.yml")
    conf = ["--config", str(work / "config")]
    assert main(["export", yml, "-o", str(work / "out"), "--check", *conf]) == 0
    out = capsys.readouterr().out.strip().splitlines()
    assert re.fullmatch(r"\d+ output\(s\) are current; warning: " + NO_ROW + ".*", out[-1])
    main(["export", "--project", str(work), "--check", "-o", str(work / "out")])
    out = capsys.readouterr().out
    line = next(t for t in out.splitlines() if t.startswith("W201.yml:"))
    assert line.startswith("W201.yml: current (") and NO_ROW in line
    assert "current (1 with no new change row: W201.yml)." in out.splitlines()[-1]
    status = read_status(work, outputs=work / "out")
    row = next(r for r in status.rows if r.file == "W201.yml")
    assert row.outputs == "current" and NO_ROW in row.note()
    assert "(1 with no new change row)" in status.summary()


@needs_dot
def test_a_new_row_clears_the_warning_everywhere(
    work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from hds.project_status import read_status

    _export(work)
    _edit(work / "W201.yml", LENGTH, "    length: 3.5\n")
    _add_row(work)
    _export(work)
    capsys.readouterr()
    yml = str(work / "W201.yml")
    main(["export", yml, "-o", str(work / "out"), "--check", "--config", str(work / "config")])
    last = capsys.readouterr().out.strip().splitlines()[-1]
    assert re.fullmatch(r"\d+ output\(s\) are current\.", last)
    status = read_status(work, outputs=work / "out")
    row = next(r for r in status.rows if r.file == "W201.yml")
    assert "no new row" not in row.note() and "no new change row" not in status.summary()
