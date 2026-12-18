# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Roadmap R90: the trace matrix says per requirement what is built and what was written. The
column *Built by* names the harnesses that build each item with their model (from `blocks
verify` for a block or an interface, the harness itself for a harness row) and the links still
to build; *Test results* gives, for each of those harnesses, the count of the written *Result*
cells of its plan with the texts people typed (R49). The tool never says "verified" (rule 5).
EXAMPLE data only."""

from __future__ import annotations

import csv
import io
import json
import shutil
from pathlib import Path

import pytest
from test_interfaces import sheets
from test_plan_results import edit_test_sheet

from hds.adapter import load_harness
from hds.blocks import FILE_NAME
from hds.cli import main
from hds.ods import write_plan
from hds.project_report import read_report, write_report
from hds.provenance import provenance_path
from hds.trace import (
    NO_INTERFACE,
    NO_MODEL,
    NOT_BUILT,
    NOT_CHECKED,
    TRACE_COLUMNS,
    read_trace,
    write_trace,
)

PLAN = """\
format: 1
title: Built by (EXAMPLE)
blocks:
  OBC: {type: flight, models: [FM, EM], reqs: [REQ-OBC-001]}
  PCDU: {type: flight, models: [FM, EM]}
  Payload: {type: flight, models: [FM]}
  Camera: {type: flight, models: [QM]}
  Spare: {type: flight, models: [FM], reqs: [REQ-SPR-001]}
  EGSE: {type: egse}
interfaces:
- {id: IF-1, from: OBC, to: PCDU, name: 28 V power, type: power, reqs: [REQ-PWR-010]}
- {id: IF-2, from: OBC, to: Payload, name: RS422 data, type: data, reqs: [REQ-COM-012]}
- {id: IF-3, from: OBC, to: EGSE, name: Test UART, type: data, reqs: [REQ-TST-001]}
- {id: IF-4, from: Payload, to: Camera, name: Video, type: data, reqs: [REQ-VID-001]}
"""
TWO_WIRES = """\
connectors:
  X1: {pins: [1, 2]}
  X2: {pins: [1, 2]}
cables:
  W1: {wirecount: 2}
connections:
  - - X1: [1, 2]
    - W1: [1, 2]
    - X2: [1, 2]
"""
# name: (kind, interface, far device, box connector, requirement IDs of the harness)
HARNESSES = {
    "W001": ("FM", "IF-1", "PCDU", "J1", "[REQ-PWR-010]"),
    "W002": ("EM", "IF-1", "PCDU", "J2", "[]"),
    "W003": ("FM", "IF-2", "Payload", "J3", "[]"),
}


def _harness(
    folder: Path, name: str, kind: str, iid: str, device: str, box: str, reqs: str
) -> None:
    (folder / f"{name}.yml").write_text(TWO_WIRES, encoding="utf-8")
    (folder / f"{name}.meta.yaml").write_text(
        f"harness: {{kind: {kind}, implements: [{iid}], reqs: {reqs}}}\n"
        "connectors:\n"
        f"  X1: {{mates_device: OBC, mates_connector: {box}}}\n"
        f"  X2: {{mates_device: {device}, mates_connector: J1}}\n",
        encoding="utf-8",
    )


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """A block diagram with an FM and an EM model, W001 (FM) and W002 (EM) on IF-1, W003 (FM) on
    IF-2, the EGSE link IF-3 not built, IF-4 between blocks without a model in common, and the
    block Spare without a link."""
    folder = tmp_path / "project"
    folder.mkdir()
    (folder / FILE_NAME).write_text(PLAN, encoding="utf-8")
    for name, values in HARNESSES.items():
        _harness(folder, name, *values)
    return folder


def _built(folder: Path) -> dict[tuple[str, str, str], tuple[str, str]]:
    """(requirement, harness, item) -> (Built by, Test results)."""
    return {
        (r.requirement, r.harness, r.item): (r.built_text(), r.results_text())
        for r in read_trace(folder).rows
    }


def _plan(folder: Path, name: str, results: list[str], where: Path | None = None) -> None:
    """Export the plan of `name` (into `where`, default the folder) and write `results` into its
    first *Result* cells, as a person does in LibreOffice."""
    place = where or folder
    place.mkdir(exist_ok=True)
    out = write_plan(load_harness(folder / f"{name}.yml"), place / f"{name}.ods")
    edit_test_sheet(out, results)


# ---- Built by -----------------------------------------------------------------------------------
def test_an_interface_row_names_each_harness_with_its_model(project: Path) -> None:
    got = _built(project)
    power = got[("REQ-PWR-010", FILE_NAME, "interface IF-1 (OBC ↔ PCDU, 28 V power)")]
    assert power[0] == "W001 FM, W002 EM"
    # a harness row is built by the harness itself, with its kind
    assert got[("REQ-PWR-010", "W001.yml", "harness")][0] == "W001 FM"
    # a model that no harness builds yet is named, so EM alone is not read as done
    (project / "W002.yml").unlink()
    (project / "W002.meta.yaml").unlink()
    power = _built(project)[("REQ-PWR-010", FILE_NAME, "interface IF-1 (OBC ↔ PCDU, 28 V power)")]
    assert power[0] == f"W001 FM; {NOT_BUILT}: EM"


def test_a_block_row_lists_the_harnesses_of_its_links_and_what_is_still_open(
    project: Path,
) -> None:
    got = _built(project)
    assert got[("REQ-OBC-001", FILE_NAME, "block OBC")][0] == (
        f"W001 FM, W002 EM, W003 FM; {NOT_BUILT}: IF-3"
    )
    assert got[("REQ-SPR-001", FILE_NAME, "block Spare")] == (NO_INTERFACE, "")
    # a link to an EGSE block needs one harness of any kind
    assert got[("REQ-TST-001", FILE_NAME, "interface IF-3 (OBC ↔ EGSE, Test UART)")] == (
        NOT_BUILT,
        "",
    )
    assert got[("REQ-VID-001", FILE_NAME, "interface IF-4 (Payload ↔ Camera, Video)")] == (
        NO_MODEL,
        "",
    )


def test_a_problem_is_named_and_a_diagram_with_errors_is_not_compared(project: Path) -> None:
    _harness(project, "W004", "FM", "IF-1", "PCDU", "J4", "[]")  # a second FM harness on IF-1
    power = _built(project)[("REQ-PWR-010", FILE_NAME, "interface IF-1 (OBC ↔ PCDU, 28 V power)")]
    assert power[0] == "W001 FM (problem), W004 FM (problem), W002 EM"
    broken = PLAN.replace("from: Payload, to: Camera", "from: Payload, to: Nowhere")
    (project / FILE_NAME).write_text(broken, encoding="utf-8")
    got = _built(project)
    assert got[("REQ-OBC-001", FILE_NAME, "block OBC")] == (NOT_CHECKED, "")
    assert got[("REQ-PWR-010", "W001.yml", "harness")][0] == "W001 FM"  # harness rows stay
    assert "blocks check" in NOT_CHECKED


# ---- Test results -------------------------------------------------------------------------------
def test_each_harness_gives_the_result_texts_of_its_own_plan(project: Path) -> None:
    """Task: which requirements of IF-1 are tested on the FM? The EM plan is filled in, the FM
    plan is not: the cell must not let the EM results stand for the FM."""
    _plan(project, "W002", ["PASS", "PASS", "PASS", "PASS"])
    power = _built(project)[("REQ-PWR-010", FILE_NAME, "interface IF-1 (OBC ↔ PCDU, 28 V power)")]
    assert power[1] == 'W001 FM: not exported; W002 EM: 4 of 4 written: "PASS" 4'
    _plan(project, "W001", ["PASS", "0.2 ohm"])
    got = _built(project)
    power = got[("REQ-PWR-010", FILE_NAME, "interface IF-1 (OBC ↔ PCDU, 28 V power)")]
    assert power[1] == (
        'W001 FM: 2 of 4 written: "0.2 ohm" 1, "PASS" 1; W002 EM: 4 of 4 written: "PASS" 4'
    )
    assert got[("REQ-PWR-010", "W001.yml", "harness")][1] == (
        'W001 FM: 2 of 4 written: "0.2 ohm" 1, "PASS" 1'
    )
    assert "verified" not in " ".join(c for v in got.values() for c in v)


def test_the_plan_is_read_from_the_folder_of_the_last_export(project: Path) -> None:
    out = project / "out"
    _plan(project, "W003", ["PASS"], where=out)
    provenance_path(out, "W003").write_text("{}", encoding="utf-8")
    got = _built(project)
    assert got[("REQ-COM-012", FILE_NAME, "interface IF-2 (OBC ↔ Payload, RS422 data)")] == (
        "W003 FM",
        'W003 FM: 1 of 4 written: "PASS" 1',
    )


# ---- the files ----------------------------------------------------------------------------------
def test_csv_tsv_and_ods_have_the_two_columns_and_json_the_two_keys(
    project: Path, tmp_path: Path
) -> None:
    _plan(project, "W001", ["PASS"])
    trace = read_trace(project)
    assert TRACE_COLUMNS[-2:] == ("Built by", "Test results")
    rows = list(csv.reader(io.StringIO(write_trace(trace, tmp_path / "t.csv").read_text("utf-8"))))
    assert rows[0] == list(TRACE_COLUMNS)
    assert ["REQ-PWR-010", "", "W001.yml", "harness", "W001 FM",
            'W001 FM: 1 of 4 written: "PASS" 1'] in rows  # fmt: skip
    tsv = write_trace(trace, tmp_path / "t.tsv").read_text("utf-8").splitlines()
    assert tsv[0].split("\t") == list(TRACE_COLUMNS)
    first = write_trace(trace, tmp_path / "a.ods").read_bytes()
    assert write_trace(trace, tmp_path / "b.ods").read_bytes() == first
    assert sheets(first)["Trace matrix"][0] == list(TRACE_COLUMNS)
    data = json.loads(write_trace(trace, tmp_path / "t.json").read_text("utf-8"))
    assert (data["format"], data["format_version"]) == ("hds-trace-matrix", 1)
    assert data["summary"] == trace.summary() and len(data["rows"]) == len(trace.rows)
    power = next(r for r in data["rows"] if r["item"].startswith("interface IF-1"))
    assert power["built_by"] == [
        {"harness": "W001.yml", "model": "FM", "state": "done"},
        {"harness": "W002.yml", "model": "EM", "state": "done"},
    ]
    assert power["test_results"][0] == {
        "harness": "W001.yml", "model": "FM", "status": "written", "written": 1, "total": 4,
        "results": {"PASS": 1},
    }  # fmt: skip
    assert power["test_results"][1]["status"] == "not exported"
    obc = next(r for r in data["rows"] if r["item"] == "block OBC")
    assert obc["not_built"] == [{"interface": "IF-3", "model": "any"}]


def test_wires_project_trace_writes_json_on_the_command_line(
    project: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "trace.json"
    assert main(["wires", "--project", str(project), "--trace", str(out)]) == 0
    assert f"wrote {out}" in capsys.readouterr().out
    assert {"built_by", "test_results"} <= set(json.loads(out.read_text("utf-8"))["rows"][0])
    assert main(["wires", "--project", str(project), "--trace", str(tmp_path / "t.txt")]) == 2
    assert ".json" in capsys.readouterr().err


def test_the_project_report_has_the_same_trace_matrix(project: Path, tmp_path: Path) -> None:
    _plan(project, "W002", ["PASS", "FAIL open"])
    report = read_report(project)
    got = sheets(write_report(report, tmp_path / "r.ods").read_bytes())
    assert got["Trace matrix"] == sheets(read_trace(project).ods())["Trace matrix"]
    power = next(r for r in got["Trace matrix"] if r[3].startswith("interface IF-1"))
    tested = 'W001 FM: not exported; W002 EM: 2 of 4 written: "FAIL open" 1, "PASS" 1'
    assert power[4:] == ["W001 FM, W002 EM", tested]
    about = {r[0]: r[1] for r in got["Report"][1:]}
    assert "harness and model" in about["Sheet Trace matrix"]


def test_the_flatsat_example_names_a_harness_for_every_traced_link(tmp_path: Path) -> None:
    root = Path(__file__).resolve().parents[1] / "src" / "hds" / "examples" / "flatsat"
    folder = tmp_path / "flatsat"
    shutil.copytree(root, folder)
    rows = read_trace(folder).rows
    links = [r for r in rows if r.item.startswith("interface ")]
    assert links and all(r.built and not r.open and not r.note for r in links)
    assert all(r.results_text().count(": not exported") == len(r.built) for r in links)
