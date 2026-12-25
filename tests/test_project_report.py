# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The project report of a folder (roadmap R22, `hds.project_report`): one `.ods` file with the
sheet *Report*, the status table of `drc --project`, the sheets of `wires --project`, the trace
matrix of `--trace` and the result of `blocks verify`, each the same as the command writes it.
A part that cannot be made is left out and *Report* says why. Read only.

All values are EXAMPLE data (tests/fixtures/project), not a real design."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from test_block_verify import PLAN, _kind
from test_interfaces import sheets

from hds.block_verify import verify
from hds.blocks import FILE_NAME, load_blocks
from hds.connection_list import load_views
from hds.interfaces import project_ods, read_interfaces
from hds.project_parts import read_parts
from hds.project_report import (
    NO_MODEL,
    PLANNED_COLUMNS,
    ProjectError,
    default_name,
    planned_rows,
    read_report,
    write_report,
)
from hds.project_status import read_status, status_ods
from hds.trace import read_trace

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "tests" / "fixtures" / "project"
KNOWN = "id,title\nREQ-1,One (EXAMPLE)\nREQ-2,Two (EXAMPLE)\n"


@pytest.fixture
def plain(tmp_path: Path) -> Path:
    """The example project as it is: no config folder, no block diagram, no requirement IDs."""
    folder = tmp_path / "plain"
    shutil.copytree(PROJECT, folder)
    return folder


@pytest.fixture
def full(tmp_path: Path) -> Path:
    """The example project with harness kinds, the block diagram of test_block_verify, a known
    requirement list and two requirement IDs on W002 (REQ-9 is not in the list)."""
    folder = tmp_path / "full"
    shutil.copytree(PROJECT, folder)
    _kind(folder, "W001", "FM")
    _kind(folder, "W003", "FM")
    _kind(folder, "W004", "EM")
    (folder / FILE_NAME).write_text(PLAN, encoding="utf-8")
    (folder / "config").mkdir()
    (folder / "config" / "requirements.csv").write_text(KNOWN, encoding="utf-8")
    meta = folder / "W002.meta.yaml"
    meta.write_text("harness: {reqs: [REQ-1, REQ-9]}\n" + meta.read_text("utf-8"), "utf-8")
    return folder


def _files(folder: Path) -> dict[str, bytes]:
    return {
        str(p.relative_to(folder)): p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()
    }


def _padded(rows: list[list[str]], n: int) -> list[list[str]]:
    """The rows with the empty cells at the end that the `.ods` does not write."""
    return [r + [""] * (n - len(r)) for r in rows]


def _report(rows: list[list[str]]) -> dict[str, str]:
    return {r[0]: r[1] for r in rows[1:]}


def test_the_report_of_a_plain_project_holds_status_and_interfaces(
    plain: Path, tmp_path: Path
) -> None:
    before = _files(plain)
    report = read_report(plain)
    out = write_report(report, tmp_path / "out" / "report.ods")
    assert _files(plain) == before  # nothing is written next to the harnesses
    got = sheets(out.read_bytes())
    assert list(got) == [
        "Report", "Status", "To fill in", "Interfaces", "Devices", "Connections", "Mate",
        "Chain test", "Free pins", "Parts",
    ]  # fmt: skip
    # each sheet is the one that the command writes
    status = sheets(status_ods(read_status(plain)))
    assert got["Status"] == status["Status"]
    project = sheets(project_ods(read_interfaces(plain)))
    for name in ("Interfaces", "Devices", "Connections", "Mate", "Chain test", "Free pins"):
        assert got[name] == project[name], name
    lines = _report(got["Report"])
    assert lines["Folder"] == "plain"
    assert lines["Config folder"] == "none (no config/ folder)"
    assert lines["Harnesses"] == read_status(plain).summary()
    assert lines["Interfaces"].startswith("6 interfaces between 4 devices")
    assert lines["Mate"].startswith("22 wired pins, 0 not wired, at 11 matings")
    assert lines["Mate"].endswith("is not known (pins not known).")  # no library (R144)
    assert (
        lines["Chain test"] == "no net runs through a matched inline pair (sidecar mates_harness)."
    )
    assert lines["Sheet Mate"].startswith("safe-to-mate")
    assert lines["Requirements"] == (
        "not in this report: no item names a requirement ID and there is no config/requirements.csv"
    )
    assert (
        lines["Block diagram"] == f"not in this report: the folder has no block diagram {FILE_NAME}"
    )
    assert lines["Sheet Status"].endswith("(drc --project)")
    assert "Sheet Trace matrix" not in lines
    # the parts list of wires --project --parts (R99)
    assert got["Parts"] == sheets(read_parts(plain).ods())["Parts"]
    assert lines["Parts"] == read_parts(plain).summary()


def test_the_report_adds_the_trace_matrix_and_the_diagram_check(full: Path, tmp_path: Path) -> None:
    report = read_report(full)
    got = sheets(write_report(report, tmp_path / "r.ods").read_bytes())
    assert list(got) == [
        "Report",
        "Status",
        "To fill in",
        "Interfaces",
        "Devices",
        "Connections",
        "Mate",
        "Chain test",
        "Free pins",
        "Parts",
        "Trace matrix",
        "Planned interfaces",
    ]
    assert got["Trace matrix"] == sheets(read_trace(full).ods())["Trace matrix"]
    result = verify(load_blocks(full / FILE_NAME), load_views(full))
    assert got["Planned interfaces"][0] == list(PLANNED_COLUMNS)
    planned = _padded(got["Planned interfaces"], len(PLANNED_COLUMNS))
    assert planned[1:] == [list(r) for r in planned_rows(result)]
    # one row per planned interface and model: IF-1 OBC - PCDU has FM and EM
    if1 = [r[5:] for r in planned[1:] if r[0] == "IF-1"]
    assert if1 == [["FM", "done", "W001.yml", "OBC J5 - PCDU J1"], ["EM", "open", "", ""]]
    lines = _report(got["Report"])
    assert lines["Config folder"] == "config/"
    assert lines["Requirements"] == read_trace(full).summary()
    done, opened = result.counts()
    assert lines["Block diagram"] == (
        f"{len(result.planned)} planned interfaces; {done} done and {opened} open over all "
        f"models; {len(result.findings)} findings"
    )
    assert "Sheet Planned interfaces" in lines and "Sheet Diagram findings" not in lines


def test_diagram_findings_are_a_sheet_of_their_own(full: Path, tmp_path: Path) -> None:
    meta = full / "W003.meta.yaml"  # a kind that is no model of its blocks: a finding
    meta.write_text(meta.read_text("utf-8").replace("kind: FM", "kind: EM"), "utf-8")
    report = read_report(full)
    assert report.verification is not None and report.verification.findings
    got = sheets(report.ods())
    rows = got["Diagram findings"]
    assert rows[0] == ["Severity", "Code", "Target", "Message"]
    assert [r[1] for r in rows[1:]] == [f.code for f in report.verification.findings]


def test_a_planned_interface_without_a_model_in_common_is_one_row() -> None:
    from hds.block_verify import Planned, Verification
    from hds.blocks import Interface

    i = Interface("IF-9", "A", "B", name="Data", type="data")
    rows = planned_rows(Verification((), (Planned(i, (), ()),), ()))
    assert rows == [("IF-9", "A", "B", i.label, "data", "", NO_MODEL, "", "")]


def test_the_same_project_gives_the_same_bytes(full: Path) -> None:
    assert read_report(full).ods() == read_report(full).ods()


def test_a_harness_that_cannot_be_read_leaves_the_project_sheets_out(
    full: Path, tmp_path: Path
) -> None:
    (full / "W005.yml").write_text("connectors: [this is not a mapping\n", encoding="utf-8")
    report = read_report(full)
    got = sheets(report.ods())
    assert list(got) == ["Report", "Status", "To fill in"]  # the others still listed (R157)
    assert any(r[0] == "W005.yml" and r[2].startswith("cannot be read") for r in got["To fill in"])
    status = {r[0]: r for r in got["Status"][1:]}
    # the problem in its column; the empty cells after it are written too (VIS6-17)
    assert any(c.startswith("cannot be read") for c in status["W005.yml"])
    lines = _report(got["Report"])
    for part in ("Interfaces", "Requirements", "Block diagram"):
        assert lines[part].startswith("not in this report: a harness cannot be read (W005.yml"), (
            part
        )


def test_a_diagram_with_errors_or_an_unreadable_list_is_left_out(full: Path) -> None:
    (full / FILE_NAME).write_text(
        PLAN.replace("{id: IF-2, from: OBC, to: PCDU", "{id: IF-2, from: OBC, to: Nobody"),
        encoding="utf-8",
    )
    (full / "config" / "requirements.csv").write_text("id\nREQ-1\nREQ-1\n", encoding="utf-8")
    report = read_report(full)
    assert report.verification is None and report.trace is None
    lines = dict(report.lines())
    assert lines["Block diagram"].startswith(f"not in this report: {FILE_NAME} has 1 errors")
    assert "config/requirements.csv, line 3" in lines["Requirements"]
    assert "Trace matrix" not in report.sheet_names()
    (full / FILE_NAME).write_text("blocks: [\n", encoding="utf-8")
    lines = dict(read_report(full).lines())
    assert lines["Block diagram"].startswith(f"not in this report: {FILE_NAME} cannot be read")


def test_a_known_list_without_ids_still_gives_the_trace_matrix(plain: Path) -> None:
    (plain / "config").mkdir()
    (plain / "config" / "requirements.csv").write_text(KNOWN, encoding="utf-8")
    report = read_report(plain)
    assert report.trace is not None
    assert [r.harness for r in report.trace.rows] == ["", ""]  # both known IDs: not traced


def test_wrong_folders_and_file_names(plain: Path, tmp_path: Path) -> None:
    with pytest.raises(ProjectError, match="There is no folder"):
        read_report(tmp_path / "nothing")
    empty = tmp_path / "empty"
    empty.mkdir()
    with pytest.raises(ProjectError, match="no .yml file"):
        read_report(empty)
    with pytest.raises(ProjectError, match=r"report\.csv: write the project report to a \.ods"):
        write_report(read_report(plain), tmp_path / "report.csv")
    assert default_name(plain) == "plain-project-report.ods"
