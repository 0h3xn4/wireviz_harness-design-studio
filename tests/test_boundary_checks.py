# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The check pass findings on the boundary of a subsystem (R170, batch K6 of
`audit/checks-6.41`): two subsystems whose names give one sheet name (CHKF-15), one unreadable
harness (CHKF-16), the column that says how a link is drawn (CHKF-17) and the mark of the boundary
frame in the picture (CHKF-18). The devices and harnesses are EXAMPLE data."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from hds import cli
from hds.block_boundary import NOT_KNOWN, boundary, folder_verification, subsystem_key
from hds.block_highlight import BOUNDARY, Highlight, faint_of, lit, parse_highlight
from hds.block_outputs import FRAME_STROKE, MARK, Rect, drawing, item_key
from hds.blocks import FILE_NAME, load_blocks
from hds.odf_read import ods_rows, sheet_names
from hds.project_report import read_report, write_report

ROOT = Path(__file__).resolve().parents[1]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def project(tmp_path: Path) -> Path:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)
    return folder


def _rename(project: Path, old: str, new: str) -> None:
    assert cli.main(["blocks", "rename", old, new, str(project)]) == 0


def _boundary_sheets(path: Path) -> list[str]:
    return [n for n in sheet_names(path) if n.startswith("Boundary ")]


# ---- R-BOUND-09 (CHKF-15): sheet names of their own -------------------------------------------
def test_two_subsystems_with_one_sheet_name_still_give_the_list_and_the_report(
    project: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _rename(project, "Power", "Power/Data")
    _rename(project, "Avionics", "Power-Data")
    capsys.readouterr()
    target = tmp_path / "list.ods"
    assert cli.main(["blocks", "list", str(project), "--export", str(target)]) == 0
    got = _boundary_sheets(target)
    assert "Boundary Power-Data" in got and "Boundary Power-Data (2)" in got
    assert len(got) == len(set(got))
    report = read_report(project)
    written = write_report(report, tmp_path / "report.ods")
    assert _boundary_sheets(written) == got
    sheet = next(s for s in report.sheets() if s.name == "Boundary Power-Data (2)")
    assert sheet.page is not None and "boundary of Power-Data" in sheet.page.header
    first = next(s for s in report.sheets() if s.name == "Boundary Power-Data")
    assert first.page is not None and "boundary of Power/Data" in first.page.header


def test_subsystems_that_differ_only_in_case_get_two_sheets_and_need_the_exact_name(
    project: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _rename(project, "Avionics", "power")
    capsys.readouterr()
    target = tmp_path / "list.ods"
    assert cli.main(["blocks", "list", str(project), "--export", str(target)]) == 0
    got = _boundary_sheets(target)
    assert "Boundary Power" in got and "Boundary power (2)" in got
    assert cli.main(["blocks", "list", str(project), "--boundary", "POWER"]) == 2
    err = capsys.readouterr().err
    assert "Power and power differ only in case: give the exact name" in err
    assert cli.main(["blocks", "list", str(project), "--boundary", "power"]) == 0
    assert capsys.readouterr().out.startswith("Boundary of power ")
    d = load_blocks(project / FILE_NAME)
    names = [s.name for s in d.subsystems]
    assert subsystem_key("power", names) == "power" and subsystem_key("Power", names) == "Power"
    with pytest.raises(ValueError, match="differ only in case"):
        parse_highlight("boundary:POWER", d.types, subsystems=names)


# ---- R-BOUND-10 (CHKF-16): one unreadable harness ---------------------------------------------
def test_an_unreadable_harness_leaves_the_builders_of_the_others(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (project / "W103.yml").write_text("connectors: [this is not a harness\n", encoding="utf-8")
    d = load_blocks(project / FILE_NAME)
    verification, why, unread = folder_verification(project, d)
    assert verification is not None and unread == ("W103.yml",)
    assert why.startswith("a harness cannot be read: W103.yml")
    got = boundary(d, "Payload", verification, why, unread)
    built = {b.interface.id: b for b in got.links}
    assert built["IF-10"].built == "Flatsat W107" and built["IF-10"].known
    assert built["IF-5"].built == f"Flatsat {NOT_KNOWN} (W103.yml cannot be read)"
    assert not built["IF-5"].known
    assert "Built by: not known where W103.yml could build the link" in got.text()
    assert cli.main(["blocks", "list", str(project), "--boundary", "Payload", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["built_by_known"] is False and data["unread"] == ["W103.yml"]
    links = {x["id"]: x for x in data["links"]}
    assert links["IF-10"]["built_by"] == "Flatsat W107" and links["IF-10"]["built_by_known"]
    assert links["IF-5"]["built_by_known"] is False
    target = project / "list.ods"
    assert cli.main(["blocks", "list", str(project), "--export", str(target)]) == 0
    assert "notice: Built by of the sheets Boundary may say not known" in capsys.readouterr().out
    rows = [cells for _n, cells in ods_rows(target, "Boundary Payload")]
    assert any("Flatsat W107" in r for r in rows)


def test_a_diagram_with_errors_still_leaves_every_builder_unknown(project: Path) -> None:
    text = (project / FILE_NAME).read_text(encoding="utf-8")
    (project / FILE_NAME).write_text(text.replace("to: CAMERA,", "to: NOBODY,", 1))
    d = load_blocks(project / FILE_NAME)
    verification, why, unread = folder_verification(project, d)
    assert verification is None and unread == () and "has errors" in why
    got = boundary(d, "Power", verification, why, unread)
    assert all(b.built == NOT_KNOWN and not b.known for b in got.links)
    assert got.data()["links"][0]["built_by"] is None


# ---- R-BOUND-11 (CHKF-17): the block a link is drawn from -------------------------------------
def test_the_list_names_the_block_a_link_is_drawn_from(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    d = load_blocks(project / FILE_NAME)
    got = boundary(d, "Payload")
    rows = {r[0]: dict(zip(got.columns(), r, strict=True)) for r in got.rows()}
    assert "Drawn" not in got.columns()
    assert rows["IF-5"]["Link drawn from"] == "PCDU"  # outside, into the payload
    assert rows["IF-10"]["Link drawn from"] == "OBC"
    assert "inside" not in rows["IF-5"]["Link drawn from"]
    assert cli.main(["blocks", "list", str(project), "--boundary", "Payload", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["links"][0]["drawn_from"] == "PCDU" and "drawn" not in data["links"][0]
    assert "link drawn from PCDU" in got.text() and "drawn to inside" not in got.text()


# ---- R-BOUND-12 (CHKF-18): the boundary frame is marked ---------------------------------------
def _frame(shapes: object, name: str) -> Rect:
    key = item_key("subsystem", name)
    return next(s for s in shapes if isinstance(s, Rect) and s.key == key)  # type: ignore[attr-defined]


def test_the_picture_marks_the_frame_of_the_boundary(project: Path) -> None:
    d = load_blocks(project / FILE_NAME)
    hl = Highlight(BOUNDARY, subsystem="Payload")
    faint = faint_of(lit(d, hl), "Highlight", "across the boundary of Payload", hl)
    assert faint.boundary == "Payload"
    shapes = drawing(d, faint=faint).shapes
    frame = _frame(shapes, "Payload")
    assert (frame.stroke, frame.stroke_width) == (MARK, 3.0)
    other = _frame(shapes, "Avionics")  # lit for its blocks, not the boundary
    assert (other.stroke, other.stroke_width) == (FRAME_STROKE, 1.0)
    plain = _frame(drawing(d).shapes, "Payload")
    assert plain.stroke == FRAME_STROKE
    kind = Highlight("types", types=("power",))
    assert faint_of(lit(d, kind), "x", "power", kind).boundary == ""
