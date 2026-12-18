# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Roadmap R27: requirement IDs on the blocks and the interfaces of the block diagram
(`system.blocks.yaml`, `reqs`): the strict field, the warning `req-unknown` of `blocks check`,
the column *Requirements* of `blocks list`, the JSON Schema, and the rows of the trace matrix
(`wires --project --trace`, the project report). EXAMPLE data only."""

from __future__ import annotations

import copy
import csv
import io
import json
import shutil
from pathlib import Path
from typing import Any

import pytest
import yaml
from test_interfaces import sheets

from hds import schema
from hds.block_outputs import LIST_COLUMNS, list_csv, list_data, list_rows, list_text
from hds.blocks import (
    FILE_NAME,
    BlocksError,
    Diagram,
    dump_blocks,
    load_blocks,
    reqs_from_text,
)
from hds.cli import main
from hds.connection_list import ProjectError
from hds.project_report import read_report, write_report
from hds.reqs import load_requirements
from hds.trace import NOT_TRACED, UNKNOWN, read_trace, trace_of

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "tests" / "fixtures" / "project"

PLAN = """\
format: 1
title: Requirements (EXAMPLE)
blocks:
  OBC: {type: flight, models: [FM, EM], reqs: [REQ-OBC-001, REQ-SYS-001]}
  PCDU: {type: flight, models: [FM, EM]}
  Payload: {type: flight, models: [FM]}
  EGSE: {type: egse, reqs: [REQ-GSE-001]}
interfaces:
- {id: IF-1, from: OBC, to: PCDU, name: 28 V power, type: power, reqs: [REQ-PWR-010]}
- {id: IF-2, from: OBC, to: PCDU, name: CAN bus, type: data}
- {id: IF-3, from: OBC, to: Payload, type: data, reqs: [REQ-COM-012, REQ-XXX-999]}
"""
KNOWN = (
    "id,title\n"
    "REQ-OBC-001,The OBC (EXAMPLE)\n"
    "REQ-SYS-001,The system (EXAMPLE)\n"
    "REQ-PWR-010,Redundant power (EXAMPLE)\n"
    "REQ-COM-012,RS422 to the payload (EXAMPLE)\n"
    "REQ-HAR-001,Each harness has a label (EXAMPLE)\n"
    "REQ-THM-005,Not traced (EXAMPLE)\n"
)


def _raw() -> dict[str, Any]:
    return yaml.safe_load(PLAN)


def _diagram() -> Diagram:
    return Diagram.from_dict(_raw())


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """The example project with the block diagram above, a known list and one requirement ID on
    the harness W001 (which implements IF-1)."""
    folder = tmp_path / "project"
    shutil.copytree(PROJECT, folder)
    (folder / FILE_NAME).write_text(PLAN, encoding="utf-8")
    (folder / "config").mkdir()
    (folder / "config" / "requirements.csv").write_text(KNOWN, encoding="utf-8")
    meta = folder / "W001.meta.yaml"
    side = "harness: {implements: [IF-1], reqs: [REQ-HAR-001, REQ-PWR-010]}\n"
    meta.write_text(side + meta.read_text("utf-8"), "utf-8")
    return folder


# ---- the field ----------------------------------------------------------------------------------
def test_blocks_and_interfaces_take_a_list_of_requirement_ids() -> None:
    d = _diagram()
    assert d.block("OBC").reqs == ("REQ-OBC-001", "REQ-SYS-001")  # type: ignore[union-attr]
    assert d.block("PCDU").reqs == ()  # type: ignore[union-attr]
    assert d.interface("IF-1").reqs == ("REQ-PWR-010",)  # type: ignore[union-attr]
    assert d.interface("IF-2").reqs == ()  # type: ignore[union-attr]
    assert d.items_with_reqs() == [
        ("block", "OBC", ("REQ-OBC-001", "REQ-SYS-001")),
        ("block", "EGSE", ("REQ-GSE-001",)),
        ("interface", "IF-1", ("REQ-PWR-010",)),
        ("interface", "IF-3", ("REQ-COM-012", "REQ-XXX-999")),
    ]
    # the text of the file keeps the IDs in flow style, and reads back the same
    text = dump_blocks(d)
    assert "reqs: [REQ-OBC-001, REQ-SYS-001]" in text
    assert "reqs: [REQ-PWR-010]" in text
    assert Diagram.from_dict(yaml.safe_load(text)) == d
    # a number is read as its text, as in the sidecar
    raw = _raw()
    raw["blocks"]["PCDU"]["reqs"] = [12]
    assert Diagram.from_dict(raw).block("PCDU").reqs == ("12",)  # type: ignore[union-attr]


def test_an_empty_list_is_no_key_and_a_file_without_reqs_is_unchanged() -> None:
    raw = _raw()
    raw["blocks"]["OBC"]["reqs"] = []
    raw["interfaces"][0]["reqs"] = None
    d = Diagram.from_dict(raw)
    assert d.block("OBC").reqs == () and d.interface("IF-1").reqs == ()  # type: ignore[union-attr]
    text = dump_blocks(d)
    assert "REQ-OBC-001" not in text and "REQ-PWR-010" not in text
    # the example of the tool has no reqs: its text is written as before
    example = ROOT / "src" / "hds" / "examples" / FILE_NAME
    assert "reqs" not in example.read_text(encoding="utf-8")
    assert "reqs" not in dump_blocks(load_blocks(example))


@pytest.mark.parametrize(
    ("value", "message"),
    [
        ("REQ-1", r"blocks\.OBC\.reqs: give a list of requirement IDs"),
        (["REQ-1, REQ-2"], r"blocks\.OBC\.reqs\[0\]: give a requirement ID .*no comma"),
        ([" REQ-1"], r"blocks\.OBC\.reqs\[0\]: .*no spaces at the ends"),
        (["REQ-1\nREQ-2"], r"blocks\.OBC\.reqs\[0\]: .*no line break"),
        ([""], r"blocks\.OBC\.reqs\[0\]: give a requirement ID"),
        (["REQ-1", "REQ-1"], r"blocks\.OBC\.reqs\[1\]: this requirement ID is in the list twice"),
        ([["REQ-1"]], r"blocks\.OBC\.reqs\[0\]: give a text, not a list"),
    ],
)
def test_a_wrong_list_on_a_block_is_refused_with_its_path(value: object, message: str) -> None:
    raw = _raw()
    raw["blocks"]["OBC"]["reqs"] = value
    with pytest.raises(BlocksError, match=message):
        Diagram.from_dict(raw)


def test_a_wrong_list_on_an_interface_names_the_file_and_the_line(tmp_path: Path) -> None:
    path = tmp_path / FILE_NAME
    path.write_text(PLAN.replace("REQ-PWR-010]", "REQ-PWR-010, REQ-PWR-010]"), encoding="utf-8")
    with pytest.raises(BlocksError, match=r"system\.blocks\.yaml.*interfaces\[0\]\.reqs\[1\]"):
        load_blocks(path)


def test_the_editor_text_is_split_at_the_commas() -> None:
    assert reqs_from_text("x", " REQ-1 ,REQ-2,, ") == ("REQ-1", "REQ-2")
    assert reqs_from_text("x", "  ") == ()
    with pytest.raises(BlocksError, match=r"x\[1\]: this requirement ID is in the list twice"):
        reqs_from_text("x", "REQ-1, REQ-1")


# ---- the check ----------------------------------------------------------------------------------
def test_check_warns_about_an_id_that_the_known_list_does_not_have(tmp_path: Path) -> None:
    (tmp_path / "requirements.csv").write_text(KNOWN, encoding="utf-8")
    known = load_requirements(tmp_path)
    assert known is not None
    d = _diagram()
    found = [p for p in d.check(requirements=known.ids) if p.code == "req-unknown"]
    assert [(p.severity, p.target, p.message) for p in found] == [
        (
            "warning",
            "EGSE",
            "the block names the requirement ID REQ-GSE-001, not in config/requirements.csv.",
        ),
        (
            "warning",
            "IF-3",
            "the interface names the requirement ID REQ-XXX-999, not in config/requirements.csv.",
        ),
    ]
    # without the known list, nothing is checked
    assert not [p for p in d.check() if p.code == "req-unknown"]
    # two unknown IDs of one item are one warning
    two = [p for p in d.check(requirements=()) if p.target == "OBC" and p.code == "req-unknown"]
    assert [p.message for p in two] == [
        "the block names the requirement IDs REQ-OBC-001 and REQ-SYS-001, not in "
        "config/requirements.csv."
    ]


def test_blocks_check_on_the_command_line(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["blocks", "check", str(project)]) == 0
    out = capsys.readouterr().out
    assert "WARNING req-unknown EGSE: the block names the requirement ID REQ-GSE-001" in out
    assert "WARNING req-unknown IF-3: the interface names" in out
    assert out.rstrip().endswith("; requirement IDs checked")
    assert main(["blocks", "check", str(project), "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["requirements"] == "checked"
    assert sum(p["code"] == "req-unknown" for p in data["problems"]) == 2
    # without the known list: not checked, and the summary says why
    (project / "config" / "requirements.csv").unlink()
    assert main(["blocks", "check", str(project)]) == 0
    out = capsys.readouterr().out
    assert "req-unknown" not in out
    assert out.rstrip().endswith(
        "; requirement IDs not checked (there is no config/requirements.csv)"
    )
    # a list that cannot be read: not checked, with its reason
    (project / "config" / "requirements.csv").write_text("name\nREQ-1\n", encoding="utf-8")
    assert main(["blocks", "check", str(project), "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["requirements"].startswith("not checked (config/requirements.csv, line 1:")
    # --config names another config folder
    other = project.parent / "cfg"
    other.mkdir()
    (other / "requirements.csv").write_text("id\nREQ-GSE-001\n", encoding="utf-8")
    assert main(["blocks", "check", str(project), "--config", str(other), "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    unknown = {p["target"] for p in data["problems"] if p["code"] == "req-unknown"}
    assert unknown == {"OBC", "IF-1", "IF-3"}


def test_a_diagram_without_ids_keeps_its_summary(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    d = _diagram()
    plain = Diagram(
        d.title,
        d.subsystems,
        tuple(b.__class__(**{**b.__dict__, "reqs": ()}) for b in d.blocks),
        tuple(i.__class__(**{**i.__dict__, "reqs": ()}) for i in d.interfaces),
    )
    (project / FILE_NAME).write_text(dump_blocks(plain), encoding="utf-8")
    assert main(["blocks", "check", str(project), "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["requirements"] == ("not checked (no block or interface names a requirement ID)")
    assert main(["blocks", "check", str(project)]) == 0
    assert "requirement IDs" not in capsys.readouterr().out


# ---- the list and the schema --------------------------------------------------------------------
def test_the_list_has_a_requirements_column() -> None:
    d = _diagram()
    assert LIST_COLUMNS[-2:] == ("Requirements", "Notes")
    rows = {r[0] or r[1]: r for r in list_rows(d)}
    col = LIST_COLUMNS.index("Requirements")
    assert rows["IF-1"][col] == "REQ-PWR-010"
    assert rows["IF-2"][col] == ""
    assert rows["IF-3"][col] == "REQ-COM-012, REQ-XXX-999"
    assert rows["EGSE"][col] == "REQ-GSE-001"  # a block without an interface: its own IDs
    table = list(csv.reader(io.StringIO(list_csv(d))))
    assert table[0] == list(LIST_COLUMNS) and all(len(r) == len(LIST_COLUMNS) for r in table)
    text = list_text(d)
    assert "OBC (flight unit; FM, EM; requirements REQ-OBC-001, REQ-SYS-001;" in text
    assert "(data; harness per model: FM; requirements REQ-COM-012, REQ-XXX-999)" in text
    assert "CAN bus (data; harness per model: FM, EM)\n" in text
    data = list_data(d)
    assert data["blocks"][0]["reqs"] == ["REQ-OBC-001", "REQ-SYS-001"]
    assert data["blocks"][1]["reqs"] == []
    assert [i["reqs"] for i in data["interfaces"]] == [
        ["REQ-PWR-010"],
        [],
        ["REQ-COM-012", "REQ-XXX-999"],
    ]


def test_the_schema_gives_reqs_on_blocks_and_interfaces() -> None:
    jsonschema = pytest.importorskip("jsonschema")
    validator = jsonschema.Draft202012Validator(schema.blocks_schema())
    assert list(validator.iter_errors(_raw())) == []
    for change in (
        lambda r: r["blocks"]["OBC"].update(reqs="REQ-1"),
        lambda r: r["blocks"]["OBC"].update(reqs=["REQ-1", "REQ-1"]),
        lambda r: r["interfaces"][0].update(reqs=["REQ-1, REQ-2"]),
        lambda r: r["interfaces"][0].update(reqs=[" REQ-1"]),
    ):
        raw = copy.deepcopy(_raw())
        change(raw)
        assert list(validator.iter_errors(raw)), raw
        with pytest.raises(BlocksError):
            Diagram.from_dict(raw)


# ---- the trace matrix ---------------------------------------------------------------------------
def test_the_trace_matrix_lists_the_blocks_and_interfaces(project: Path) -> None:
    trace = read_trace(project)
    rows = [r.cells()[:4] for r in trace.rows]
    assert ("REQ-OBC-001", "The OBC (EXAMPLE)", FILE_NAME, "block OBC") in rows
    assert ("REQ-SYS-001", "The system (EXAMPLE)", FILE_NAME, "block OBC") in rows
    assert ("REQ-GSE-001", UNKNOWN, FILE_NAME, "block EGSE") in rows
    assert (
        "REQ-COM-012",
        "RS422 to the payload (EXAMPLE)",
        FILE_NAME,
        "interface IF-3 (OBC ↔ Payload)",
    ) in rows
    assert ("REQ-XXX-999", UNKNOWN, FILE_NAME, "interface IF-3 (OBC ↔ Payload)") in rows
    # the interface first, then the harness that implements it: side by side, nothing copied
    pwr = [r for r in rows if r[0] == "REQ-PWR-010"]
    assert pwr == [
        (
            "REQ-PWR-010",
            "Redundant power (EXAMPLE)",
            FILE_NAME,
            "interface IF-1 (OBC ↔ PCDU, 28 V power)",
        ),
        ("REQ-PWR-010", "Redundant power (EXAMPLE)", "W001.yml", "harness"),
    ]
    assert [r for r in rows if r[2] == "W001.yml"] == [
        ("REQ-HAR-001", "Each harness has a label (EXAMPLE)", "W001.yml", "harness"),
        ("REQ-PWR-010", "Redundant power (EXAMPLE)", "W001.yml", "harness"),
    ]
    # a requirement that only the block diagram names is traced; one that nothing names is not
    assert trace.not_traced == ("REQ-THM-005",)
    assert ("REQ-THM-005", "Not traced (EXAMPLE)", "", NOT_TRACED) in rows
    assert set(trace.unknown) == {"REQ-GSE-001", "REQ-XXX-999"}
    assert trace.summary() == (
        "requirements: 7 IDs traced to 5 items in 4 harness files and system.blocks.yaml; "
        "1 of 6 known not traced; 2 not in config/requirements.csv"
    )


def test_without_a_diagram_the_matrix_is_as_before(project: Path) -> None:
    (project / FILE_NAME).unlink()
    trace = read_trace(project)
    assert all(r.harness != FILE_NAME for r in trace.rows)
    assert "system.blocks.yaml" not in trace.summary()
    views_only = trace_of(project, [], trace.known)
    assert all(r.item == NOT_TRACED for r in views_only.rows)


def test_a_diagram_that_cannot_be_read_stops_the_matrix(
    project: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (project / FILE_NAME).write_text(PLAN.replace("[REQ-GSE-001]", "REQ-GSE-001"), "utf-8")
    with pytest.raises(ProjectError, match=r"system\.blocks\.yaml.*No trace matrix was made"):
        read_trace(project)
    out = tmp_path / "trace.csv"
    assert main(["wires", "--project", str(project), "--trace", str(out)]) == 1
    assert not out.exists()
    assert "blocks.EGSE.reqs" in capsys.readouterr().err


def test_the_trace_file_and_the_project_report_have_the_diagram_rows(
    project: Path, tmp_path: Path
) -> None:
    out = tmp_path / "trace.csv"
    assert main(["wires", "--project", str(project), "--trace", str(out)]) == 0
    table = [r[:4] for r in csv.reader(io.StringIO(out.read_text(encoding="utf-8")))]
    assert ["REQ-OBC-001", "The OBC (EXAMPLE)", FILE_NAME, "block OBC"] in table
    report = read_report(project)
    assert report.trace is not None
    got = sheets(write_report(report, tmp_path / "r.ods").read_bytes())
    rows = got["Trace matrix"]
    assert rows == sheets(read_trace(project).ods())["Trace matrix"]
    assert ["REQ-GSE-001", UNKNOWN, FILE_NAME, "block EGSE"] in [r[:4] for r in rows]
    lines = {r[0]: r[1] for r in got["Report"][1:]}
    assert lines["Requirements"].endswith(
        "and system.blocks.yaml; 1 of 6 known not traced; 2 not in config/requirements.csv"
    )
    # a diagram with errors is not verified, but its IDs are still traced
    broken = PLAN.replace("to: PCDU, name: CAN bus", "to: Nowhere, name: CAN bus")
    (project / FILE_NAME).write_text(broken, encoding="utf-8")
    report = read_report(project)
    assert report.verification is None and report.trace is not None
    assert any(r.harness == FILE_NAME for r in report.trace.rows)
