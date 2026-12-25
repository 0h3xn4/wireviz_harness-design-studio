# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The links across the boundary of a subsystem (roadmap R170): the interfaces with one block
inside a subsystem (at any depth) and one outside, the ICD between its team and the others, as a
list (`blocks list --boundary NAME`), a sheet *Boundary NAME* (Export list…, `blocks list
--export FILE.ods`, the project report), a highlight (`boundary:NAME`) and its picture. Nothing
is stored in `system.blocks.yaml`. The devices and harnesses are EXAMPLE data.

The golden picture is `tests/fixtures/blocks/flatsat.highlight-boundary-Payload.svg` (the
flatsat example); refresh it with `HDS_UPDATE_GOLDEN=1 pytest tests/test_block_boundary.py` when
the drawing changes on purpose."""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

import pytest

from hds import cli
from hds.block_boundary import (
    BOUNDARY_COLUMNS,
    BOUNDARY_FORMAT,
    NOT_KNOWN,
    boundaries,
    boundary,
    boundary_sheets,
    crossing,
    folder_verification,
    sheet_name,
)
from hds.block_highlight import (
    BOUNDARY,
    LINK_KINDS,
    Highlight,
    faint_of,
    highlight_choices,
    highlight_name,
    highlight_slug,
    lit,
    parse_highlight,
    state_line,
)
from hds.block_outputs import FAINT_LEGEND, item_key, svg
from hds.block_verify import Verification, verify
from hds.blocks import FILE_NAME, Diagram, load_blocks
from hds.connection_list import load_views
from hds.odf_read import ods_rows, sheet_names
from hds.project_report import read_report

ROOT = Path(__file__).resolve().parents[1]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"
GOLDEN = ROOT / "tests" / "fixtures" / "blocks"
UPDATE = os.environ.get("HDS_UPDATE_GOLDEN") == "1"
SUBSYSTEMS = ["Flatsat table", "Power", "AOCS", "Avionics", "Payload", "EGSE bench"]

# A small diagram with a nested subsystem: Payload holds Optics, which holds CAM; a link drawn
# from inside and one drawn into it; a link between two blocks inside; names with signs.
NESTED = """\
format: 1
title: Nested (EXAMPLE)
subsystems:
  Platform: {}
  Payload: {}
  Optics: {parent: Payload}
  "Sensors [A/B]": {}
blocks:
  PCDU: {type: pcdu, models: [FM], subsystem: Platform}
  OBC: {type: obc, models: [FM], subsystem: Platform}
  PDU: {type: pcdu, models: [FM], subsystem: Payload}
  CAM: {type: camera, models: [FM], subsystem: Optics}
  STR: {type: other, models: [FM], subsystem: "Sensors [A/B]"}
  SCOE: {type: scoe}
interfaces:
  - {id: IF-1, from: PCDU, to: PDU, type: power, name: Payload power}
  - {id: IF-2, from: CAM, to: OBC, type: spacewire, name: Image data, reqs: [REQ-ICD-7]}
  - {id: IF-3, from: PDU, to: CAM, type: power, name: Camera power}
  - {id: IF-4, from: OBC, to: STR, type: data}
  - {id: IF-5, from: SCOE, to: CAM, type: debug}
"""


@pytest.fixture(scope="module")
def flatsat() -> tuple[Diagram, Verification]:
    d = load_blocks(FLATSAT / FILE_NAME)
    return d, verify(d, load_views(FLATSAT))


@pytest.fixture
def project(tmp_path: Path) -> Path:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)
    return folder


@pytest.fixture
def nested(tmp_path: Path) -> Path:
    folder = tmp_path / "nested"
    folder.mkdir()
    (folder / FILE_NAME).write_text(NESTED, encoding="utf-8")
    return folder


def _ids(links: object) -> list[str]:
    return [getattr(i, "id", None) or i.interface.id for i in links]  # type: ignore[attr-defined]


# ---- R-BOUND-01: which links cross a boundary ---------------------------------------------------
def test_a_link_crosses_when_one_block_is_inside_at_any_depth(nested: Path) -> None:
    d = load_blocks(nested / FILE_NAME)
    assert _ids(crossing(d, "Payload")) == ["IF-1", "IF-2", "IF-5"]  # IF-3 is inside, both ends
    assert _ids(crossing(d, "Optics")) == ["IF-2", "IF-3", "IF-5"]  # PDU is outside Optics
    assert _ids(crossing(d, "Platform")) == ["IF-1", "IF-2", "IF-4"]
    assert crossing(d, "PCDU") == () and crossing(d, "Nope") == ()  # a block, no subsystem


def test_the_flatsat_boundaries(flatsat: tuple[Diagram, Verification]) -> None:
    d, v = flatsat
    assert _ids(crossing(d, "Payload")) == ["IF-5", "IF-10"]
    # the outer frame: the links to the EGSE bench, also those of blocks in inner subsystems
    assert _ids(crossing(d, "Flatsat table")) == ["IF-11", "IF-12", "IF-14", "IF-15", "IF-16"]
    assert _ids(crossing(d, "AOCS")) == ["IF-3", "IF-4", "IF-7"]  # folded: IF-9 stays inside
    assert [b.subsystem for b in boundaries(d, v)] == SUBSYSTEMS


# ---- R-BOUND-02: the rows: inside and outside, drawn, lines, requirements, built by ----------
def test_the_rows_name_both_sides_and_who_builds_them(
    flatsat: tuple[Diagram, Verification],
) -> None:
    d, v = flatsat
    got = boundary(d, "Payload", v)
    assert got.inside == ("CAMERA",)
    assert got.columns()[: len(BOUNDARY_COLUMNS)] == BOUNDARY_COLUMNS
    assert got.columns()[len(BOUNDARY_COLUMNS) :] == tuple(
        f.label for f in d.field_columns("interface")
    )
    first = dict(zip(got.columns(), got.rows()[0], strict=True))
    assert first["ID"] == "IF-5" and first["Interface type"] == "power"
    assert first["Inside block"] == "CAMERA" and first["Inside at"] == "Flatsat table > Payload"
    assert first["Outside block"] == "PCDU" and first["Outside at"] == "Flatsat table > Power"
    assert first["Link drawn from"] == "PCDU"  # drawn from the PCDU into the payload
    assert first["Lines"] == ", ".join(d.types.interface_lines("power"))
    assert first["Requirements"] == "REQ-FS-010"
    assert first["Built by"] == "Flatsat W103"
    second = dict(zip(got.columns(), got.rows()[1], strict=True))
    assert second["Built by"] == "Flatsat W107" and second["Data rate [Mbit/s]"] == "100 Mbit/s"
    assert got.summary() == (
        "Boundary of Payload (in Flatsat table): 2 of 16 links cross it; inside: CAMERA"
    )
    egse = boundary(d, "EGSE bench", v)
    assert dict(zip(egse.columns(), egse.rows()[0], strict=True))["Built by"] == "W207"


def test_drawn_and_top_level_in_a_nested_diagram(nested: Path) -> None:
    d = load_blocks(nested / FILE_NAME)
    got = boundary(d, "optics")  # the case of letters does not matter
    assert got.subsystem == "Optics"
    rows = {r[0]: dict(zip(got.columns(), r, strict=True)) for r in got.rows()}
    assert rows["IF-2"]["Link drawn from"] == "CAM" and rows["IF-3"]["Link drawn from"] == "PDU"
    assert rows["IF-5"]["Outside at"] == "top level"
    assert rows["IF-3"]["Built by"] == NOT_KNOWN  # the harnesses were not checked
    assert "Built by: not known (the harnesses were not checked)" in got.text()
    assert got.summary().startswith("Boundary of Optics (in Payload): 3 of 5 links cross it")
    assert boundary(d, "Platform").summary().startswith("Boundary of Platform (top level)")
    with pytest.raises(ValueError, match="no subsystem of that name.*Platform, Payload"):
        boundary(d, "PCDU")


# ---- R-BOUND-03: blocks list --boundary NAME --------------------------------------------------
def test_blocks_list_boundary_prints_text_and_json(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    before = (project / FILE_NAME).read_bytes()
    assert cli.main(["blocks", "list", str(project), "--boundary", "Payload"]) == 0
    said = capsys.readouterr().out
    assert said.splitlines()[0].startswith("Boundary of Payload (in Flatsat table): 2 of 16")
    assert "  IF-5  CAMERA (inside) - PCDU (Flatsat table > Power): " in said
    assert "link drawn from PCDU" in said and "built by Flatsat W103" in said
    assert cli.main(["blocks", "list", str(project), "--boundary", "payload", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["format"] == BOUNDARY_FORMAT and data["version"] == 1
    assert data["subsystem"] == "Payload" and data["path"] == ["Flatsat table"]
    assert data["built_by_known"] is True and data["inside"] == ["CAMERA"]
    assert [x["id"] for x in data["links"]] == ["IF-5", "IF-10"]
    assert data["links"][1]["built_by"] == "Flatsat W107"
    assert data["links"][1]["outside_path"] == ["Flatsat table", "Avionics"]
    assert (project / FILE_NAME).read_bytes() == before  # nothing is stored


@pytest.mark.parametrize("suffix", [".txt", ".csv", ".ods", ".json"])
def test_blocks_list_boundary_export(
    project: Path, tmp_path: Path, suffix: str, capsys: pytest.CaptureFixture[str]
) -> None:
    target = tmp_path / f"icd{suffix}"
    code = cli.main(
        ["blocks", "list", str(project), "--boundary", "Payload", "--export", str(target)]
    )
    assert code == 0
    said = capsys.readouterr().out
    assert f"wrote {target}" in said and "2 of 16 links cross it" in said
    if suffix == ".ods":
        assert sheet_names(target) == ["Boundary Payload"]
        rows = [cells for _n, cells in ods_rows(target, "Boundary Payload")]
        assert any("IF-10" in r for r in rows) and any("Flatsat W107" in r for r in rows)
    elif suffix == ".csv":
        lines = target.read_text(encoding="utf-8").splitlines()
        assert lines[0].startswith(",".join(BOUNDARY_COLUMNS)) and len(lines) == 3
    elif suffix == ".json":
        assert json.loads(target.read_text(encoding="utf-8"))["format"] == BOUNDARY_FORMAT
    else:
        assert "IF-5  CAMERA (inside)" in target.read_text(encoding="utf-8")


def test_a_wrong_name_or_json_with_export_gives_code_2(
    project: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["blocks", "list", str(project), "--boundary", "CAMERA"]) == 2
    err = capsys.readouterr().err
    assert "--boundary CAMERA" in err and "Flatsat table, Power, AOCS" in err
    target = tmp_path / "x.ods"
    code = cli.main(
        ["blocks", "list", str(project), "--boundary", "Payload", "--json", "--export", str(target)]
    )
    assert code == 2 and not target.exists()


def test_a_subsystem_that_no_link_crosses_says_so(
    nested: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    text = (nested / FILE_NAME).read_text(encoding="utf-8")
    (nested / FILE_NAME).write_text(
        text.replace("  Platform: {}\n", "  Platform: {}\n  Empty: {}\n")
    )
    assert cli.main(["blocks", "list", str(nested), "--boundary", "Empty"]) == 0
    said = capsys.readouterr().out
    assert "0 of 5 links cross it; inside: no block" in said
    assert "No link crosses the boundary of Empty." in said


# ---- R-BOUND-04: Built by not known --------------------------------------------------------------
def test_built_by_is_not_known_while_a_harness_cannot_be_read(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (project / "W999.yml").write_text("connectors: [this is not a harness\n", encoding="utf-8")
    d = load_blocks(project / FILE_NAME)
    verification, why, unread = folder_verification(project, d)
    assert verification is not None and unread == ("W999.yml",)  # the others are read (CHKF-16)
    assert why.startswith("a harness cannot be read")
    assert cli.main(["blocks", "list", str(project), "--boundary", "Power", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["unread"] == ["W999.yml"]
    # the harnesses read build every link of Power: W999 leaves nothing open
    assert data["built_by_known"] is True and all(x["built_by_known"] for x in data["links"])
    target = project / "list.ods"
    assert cli.main(["blocks", "list", str(project), "--export", str(target)]) == 0
    assert "notice: Built by of the sheets Boundary may say not known" in capsys.readouterr().out
    rows = [cells for _n, cells in ods_rows(target, "Boundary Power")]
    assert not any(any(NOT_KNOWN in c for c in cells) for cells in rows)


def test_a_folder_without_harnesses_builds_nothing_yet(nested: Path) -> None:
    d = load_blocks(nested / FILE_NAME)
    verification, why, unread = folder_verification(nested, d)
    assert verification is not None and why == "" and unread == ()
    got = boundary(d, "Payload", verification, why)
    assert {r[0]: r[10] for r in got.rows()}["IF-1"] == "FM not built yet"


# ---- R-BOUND-05: the sheets Boundary NAME -----------------------------------------------------
def test_the_list_ods_and_the_report_add_a_sheet_per_crossed_subsystem(
    project: Path, tmp_path: Path, nested: Path
) -> None:
    target = tmp_path / "blocks.ods"
    assert cli.main(["blocks", "list", str(project), "--export", str(target)]) == 0
    names = sheet_names(target)
    assert names[0] == "Interfaces"
    assert [n for n in names if n.startswith("Boundary ")] == [f"Boundary {s}" for s in SUBSYSTEMS]
    csv_target = tmp_path / "blocks.csv"  # one table: the csv list stays as it was
    assert cli.main(["blocks", "list", str(project), "--export", str(csv_target)]) == 0
    assert "Boundary" not in csv_target.read_text(encoding="utf-8")
    report = read_report(project)
    assert [n for n in report.sheet_names() if n.startswith("Boundary ")] == [
        f"Boundary {s}" for s in SUBSYSTEMS
    ]
    lines = dict(report.lines())
    assert lines["Boundaries"].startswith("Flatsat table 5 links, Power 9 links")
    about = dict(ods_rows_of(report))
    assert "Sheet Boundary Payload" in about
    d = load_blocks(nested / FILE_NAME)
    assert sheet_name("Sensors [A/B]") == "Boundary Sensors -A-B-"  # no sign a sheet refuses
    assert [s.name for s in boundary_sheets(d)][-1] == "Boundary Sensors -A-B-"


def ods_rows_of(report: object) -> list[tuple[str, str]]:
    """The rows (part, result) of the sheet *Report*."""
    sheet = report.sheets()[0]  # type: ignore[attr-defined]
    return [(str(r[0].value), str(r[1].value)) for r in sheet.rows[1:] if r[0] and r[1]]


# ---- R-BOUND-06: the highlight word boundary:NAME -------------------------------------------
def test_the_highlight_lights_the_links_their_ends_and_the_frame(
    flatsat: tuple[Diagram, Verification],
) -> None:
    d, _v = flatsat
    hl = parse_highlight("boundary:payload", d.types, subsystems=SUBSYSTEMS)
    assert hl == Highlight(BOUNDARY, subsystem="Payload") and hl.kind in LINK_KINDS
    got = lit(d, hl)
    assert (got.links, got.all_links) == (2, 16)
    for key in ("interface:IF-5", "interface:IF-10", "block:CAMERA", "block:PCDU", "block:OBC"):
        kind, name = key.split(":")
        assert item_key(kind, name) in got.keys
    assert item_key("subsystem", "Payload") in got.keys
    assert item_key("interface", "IF-1") not in got.keys
    what = highlight_name(hl, d.types)
    assert what == "across the boundary of Payload"
    assert state_line(hl, what, got) == "Highlight: across the boundary of Payload, 2 of 16 links"
    assert highlight_slug(hl) == "highlight-boundary-Payload"
    assert "boundary:SUBSYSTEM" in highlight_choices(d.types)
    with pytest.raises(ValueError, match=r"boundary:Nope: give a subsystem.*Payload"):
        parse_highlight("boundary:Nope", d.types, subsystems=SUBSYSTEMS)
    with pytest.raises(ValueError, match="no subsystem"):
        parse_highlight("boundary:X", d.types)


def test_a_folded_subsystem_lights_its_bundle_lines(flatsat: tuple[Diagram, Verification]) -> None:
    d, _v = flatsat
    got = lit(d, Highlight(BOUNDARY, subsystem="AOCS"))
    assert got.links == 3 and item_key("subsystem", "AOCS") in got.keys
    assert item_key("interface", "IF-9") not in got.keys  # inside AOCS: no line crosses


def test_a_boundary_with_no_link_says_so(nested: Path) -> None:
    text = (nested / FILE_NAME).read_text(encoding="utf-8")
    (nested / FILE_NAME).write_text(
        text.replace("  Platform: {}\n", "  Platform: {}\n  Empty: {}\n")
    )
    d = load_blocks(nested / FILE_NAME)
    hl = Highlight(BOUNDARY, subsystem="Empty")
    got = lit(d, hl)
    line = state_line(hl, highlight_name(hl, d.types), got)
    assert line == "Highlight: across the boundary of Empty, 0 of 5 links (no link crosses it)"
    assert got.keys == frozenset({item_key("subsystem", "Empty")})  # the frame still shows


# ---- R-BOUND-07: the picture -------------------------------------------------------------------
def test_the_golden_picture_of_the_payload_boundary(flatsat: tuple[Diagram, Verification]) -> None:
    d, _v = flatsat
    hl = Highlight(BOUNDARY, subsystem="Payload")
    got = lit(d, hl)
    what = highlight_name(hl, d.types)
    text = svg(d, faint=faint_of(got, state_line(hl, what, got), what, hl))
    path = GOLDEN / "flatsat.highlight-boundary-Payload.svg"
    if UPDATE:
        path.write_text(text, encoding="utf-8", newline="\n")
    assert path.is_file(), f"{path} is missing: run HDS_UPDATE_GOLDEN=1 pytest {__file__}"
    assert path.read_text(encoding="utf-8") == text, (
        "flatsat.highlight-boundary-Payload.svg differs from the golden picture; if the change "
        "is deliberate, refresh it with HDS_UPDATE_GOLDEN=1 (see the docstring of this test)"
    )


def test_blocks_export_highlight_boundary(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = project / "out"
    before = (project / FILE_NAME).read_bytes()
    code = cli.main(
        ["blocks", "export", str(project), "-o", str(out), "--highlight", "boundary:Payload"]
    )
    assert code == 0
    said = capsys.readouterr().out
    assert "Highlight: across the boundary of Payload, 2 of 16 links" in said
    text = (out / "system.blocks.highlight-boundary-Payload.svg").read_text(encoding="utf-8")
    assert "across the boundary of Payload" in text and FAINT_LEGEND in text
    assert (out / "system.blocks.highlight-boundary-Payload.png").read_bytes()[:4] == b"\x89PNG"
    assert not (out / "system.blocks.svg").exists()  # the plain picture is not replaced
    code = cli.main(
        ["blocks", "export", str(project), "-o", str(out), "--pdf", "--highlight"]
        + ["boundary:Flatsat table"]
    )
    assert code == 0
    pdf = out / "system.blocks.highlight-boundary-Flatsat-table.pdf"
    assert pdf.read_bytes().startswith(b"%PDF")
    code = cli.main(
        ["blocks", "export", str(project), "-o", str(out), "--highlight", "boundary:CAMERA"]
    )
    assert code == 2
    assert "give a subsystem after boundary:" in capsys.readouterr().err
    assert (project / FILE_NAME).read_bytes() == before  # nothing is stored
