# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Roadmap R20: requirement IDs on the harness, a connector and a wire (sidecar `reqs`), the known
list of the project (`config/requirements.csv`), the rule `req-unknown`, the plan sheet
*Requirements* and the project trace matrix (`wires --project DIR --trace FILE`). EXAMPLE data
only."""

from __future__ import annotations

import csv
import shutil
import zipfile
from pathlib import Path

import pytest
import yaml

from hds import cli, schema
from hds.adapter import load_harness
from hds.drc import run_drc
from hds.meta import ConnectorMeta, HarnessMeta, Meta, MetaError, WireMeta, dump_meta
from hds.ods import verify_plan, write_plan
from hds.ods.plan import plan_workbook
from hds.provenance import stamp
from hds.reqs import RequirementsError, load_requirements, parse_requirements
from hds.trace import NOT_TRACED, UNKNOWN, read_trace, write_trace

FIXTURES = Path(__file__).parent / "fixtures"
SIDE = {
    "harness": {"kind": "EM", "reqs": ["REQ-HAR-001"]},
    "connectors": {"J1": {"mates_device": "OBC", "reqs": ["REQ-PWR-010", "REQ-XXX-999"]}},
    "wires": {
        "C1": {
            "1": {"twisted_group": "TP1", "reqs": ["REQ-EMC-020"]},
            "2": {"twisted_group": "TP1", "reqs": ["REQ-EMC-020"]},
        }
    },
}
KNOWN = (
    "id;title\n"
    "REQ-PWR-010;Redundant power lines on separate connectors (EXAMPLE)\n"
    "REQ-EMC-020;HK bus twisted and shielded (EXAMPLE)\n"
    "REQ-HAR-001;Each harness has a label (EXAMPLE)\n"
    "REQ-THM-005;Not traced (EXAMPLE)\n"
)


def _project(tmp_path: Path, known: str | None = KNOWN, side: dict | None = None) -> Path:
    folder = tmp_path / "harnesses"
    folder.mkdir()
    shutil.copy(FIXTURES / "bench.yml", folder / "bench.yml")
    (folder / "bench.meta.yaml").write_text(yaml.safe_dump(side or SIDE), encoding="utf-8")
    (folder / "config").mkdir()
    if known is not None:
        (folder / "config" / "requirements.csv").write_text(known, encoding="utf-8")
    return folder


# ---- the sidecar field ------------------------------------------------------------------------


def test_reqs_is_a_strict_list_on_the_harness_a_connector_and_a_wire() -> None:
    m = Meta.from_dict(SIDE)
    assert m.harness.reqs == ("REQ-HAR-001",)
    assert m.connector("J1").reqs == ("REQ-PWR-010", "REQ-XXX-999")
    assert m.wire("C1", 2).reqs == ("REQ-EMC-020",)
    again = Meta.from_dict(yaml.safe_load(dump_meta(m)))
    assert again.to_dict() == m.to_dict()
    assert m.to_dict()["connectors"]["J1"]["reqs"] == ["REQ-PWR-010", "REQ-XXX-999"]
    assert HarnessMeta.read("harness", {"reqs": []}).reqs is None  # an empty list is no value
    assert WireMeta.read("w", {"reqs": [101]}).reqs == ("101",)  # a number is its text
    for bad, words in (
        ("REQ-1", "give a list of requirement IDs"),
        (["REQ-1", "REQ-1"], r"reqs\[1\]: this requirement ID is in the list twice"),
        (["REQ-1, REQ-2"], r"reqs\[0\]: give a requirement ID .* no comma"),
        ([" REQ-1"], r"reqs\[0\]: give a requirement ID"),
        ([""], r"reqs\[0\]: give a requirement ID"),
        (["A\nB"], r"reqs\[0\]: give a requirement ID"),
        ([["REQ-1"]], r"reqs\[0\]: give a text"),
    ):
        with pytest.raises(MetaError, match=words):
            ConnectorMeta.read("connectors.J1", {"reqs": bad})


def test_the_schema_gives_reqs_as_a_list_of_unique_ids() -> None:
    props = schema.meta_schema()["properties"]
    for node in (
        props["harness"],
        props["connectors"]["additionalProperties"],
        props["wires"]["additionalProperties"]["additionalProperties"],
    ):
        reqs = node["properties"]["reqs"]["anyOf"][0]
        assert reqs["type"] == "array" and reqs["uniqueItems"] is True


# ---- the known list -----------------------------------------------------------------------------


def test_the_known_list_reads_a_strict_table(tmp_path: Path) -> None:
    p = tmp_path / "requirements.csv"
    k = parse_requirements("﻿ID,Title\nREQ-1,One\n\nREQ-2,\n", p)
    assert k.ids == ("REQ-1", "REQ-2") and k.title("REQ-1") == "One" and k.title("REQ-2") == ""
    assert parse_requirements("id\tTITLE\nREQ-1\tOne, with a comma\n", p).title("REQ-1") == (
        "One, with a comma"
    )
    assert parse_requirements("id\nREQ-1\n", p).ids == ("REQ-1",)
    for text, words in (
        ("", "line 1: give the heading row"),
        ("id,title,owner\nREQ-1,a,b\n", "line 1: the heading row is id, or id and title"),
        ("name\nREQ-1\n", "line 1: the heading row is id"),
        ("id;title,x\n", "line 1: the heading row mixes separators"),
        ("id,title\nREQ-1,a\nREQ-1,b\n", "line 3: the requirement ID is in the file twice"),
        ("id,title\nREQ-1,a,b\n", "line 2: the row has more cells"),
        ("id,title\n REQ-1,a\n", "line 2: give a requirement ID"),
        ("id,title\nREQ-1,a\n,title only\n", "line 3: give a requirement ID"),
    ):
        with pytest.raises(RequirementsError, match=words):
            parse_requirements(text, p)
    assert load_requirements(tmp_path) is None  # no file
    assert load_requirements(None) is None
    p.write_bytes(b"id\nREQ-\xff\n")
    with pytest.raises(RequirementsError, match="line 2: the file is not UTF-8"):
        load_requirements(tmp_path)


# ---- the rule -----------------------------------------------------------------------------------


def _rule(view):  # type: ignore[no-untyped-def]
    report = run_drc(view)
    found = [(f.target, f.message) for f in report.findings if f.rule_id == "req-unknown"]
    skipped = [n.reason for n in report.not_checked if n.rule_id == "req-unknown"]
    status = next(r.status for r in report.rules if r.rule_id == "req-unknown")
    return found, skipped, status


def test_req_unknown_warns_about_an_id_that_the_list_does_not_have(tmp_path: Path) -> None:
    folder = _project(tmp_path)
    view = load_harness(folder / "bench.yml", config_dir=folder / "config")
    found, skipped, status = _rule(view)
    assert found == [
        ("J1", "connector J1 names the requirement ID REQ-XXX-999, not in config/requirements.csv")
    ]
    assert skipped == [] and status == "fail"
    side = folder / "bench.meta.yaml"
    data = yaml.safe_load(side.read_text(encoding="utf-8"))
    data["waivers"] = [{"rule_id": "req-unknown", "target": "J1", "reason": "New ID (EXAMPLE)"}]
    side.write_text(yaml.safe_dump(data), encoding="utf-8")
    view = load_harness(folder / "bench.yml", config_dir=folder / "config")
    report = run_drc(view)
    assert [f.target for f in report.waived if f.rule_id == "req-unknown"] == ["J1"]


def test_req_unknown_is_not_checked_without_ids_or_without_the_list(tmp_path: Path) -> None:
    found, skipped, status = _rule(load_harness(FIXTURES / "bench.yml"))
    assert (found, status) == ([], "not_checked")
    assert skipped == ["No harness, connector or wire names a requirement ID (sidecar reqs)"]
    folder = _project(tmp_path, known=None)
    found, skipped, status = _rule(load_harness(folder / "bench.yml", config_dir=folder / "config"))
    assert (found, status) == ([], "not_checked")
    assert "there is no config/requirements.csv" in skipped[0]
    (folder / "config" / "requirements.csv").write_text("id\nREQ-1\nREQ-1\n", encoding="utf-8")
    found, skipped, _ = _rule(load_harness(folder / "bench.yml", config_dir=folder / "config"))
    assert found == [] and "config/requirements.csv, line 3" in skipped[0]


# ---- the plan and the provenance ----------------------------------------------------------------


def test_the_plan_has_the_sheet_requirements_only_when_an_item_names_one(tmp_path: Path) -> None:
    plain = plan_workbook(load_harness(FIXTURES / "bench.yml"))
    assert "Requirements" not in [s.name for s in plain.sheets]
    folder = _project(tmp_path)
    view = load_harness(folder / "bench.yml", config_dir=folder / "config")
    names = [s.name for s in plan_workbook(view).sheets]
    assert names[names.index("Test") + 1 : names.index("Test") + 3] == ["Requirements", "Review"]
    sheet = next(s for s in plan_workbook(view).sheets if s.name == "Requirements")
    rows = [tuple(c.value if c else None for c in r) for r in sheet.rows]
    head = rows.index(("Harness", "Requirement", "Title", "Item"))
    assert rows[head + 1 :] == [
        ("bench.yml", "REQ-HAR-001", "Each harness has a label (EXAMPLE)", "harness"),
        ("bench.yml", "REQ-PWR-010", "Redundant power lines on separate connectors (EXAMPLE)",
         "connector J1"),
        ("bench.yml", "REQ-XXX-999", "not in config/requirements.csv", "connector J1"),
        ("bench.yml", "REQ-EMC-020", "HK bus twisted and shielded (EXAMPLE)", "wire C1:1"),
        ("bench.yml", "REQ-EMC-020", "HK bus twisted and shielded (EXAMPLE)", "wire C1:2"),
    ]  # fmt: skip
    out = write_plan(view, tmp_path / "bench_plan.ods")
    assert verify_plan(out, view) == []  # the independent check knows the sheet
    inputs = [i["file"] for i in stamp(view)["inputs"]]
    assert "config/requirements.csv" in inputs
    without = load_harness(folder / "bench.yml")  # no config folder: no titles
    out = write_plan(without, tmp_path / "bench_plain.ods")
    assert verify_plan(out, without) == []


def test_the_plan_check_finds_a_requirements_sheet_that_is_wrong(tmp_path: Path) -> None:
    folder = _project(tmp_path)
    view = load_harness(folder / "bench.yml", config_dir=folder / "config")
    out = write_plan(view, tmp_path / "bench_plan.ods")
    (folder / "config" / "requirements.csv").write_text(
        KNOWN.replace("(EXAMPLE)\nREQ-EMC", "(CHANGED)\nREQ-EMC"), encoding="utf-8"
    )
    changed = load_harness(folder / "bench.yml", config_dir=folder / "config")
    assert any("Requirements" in p for p in verify_plan(out, changed))


# ---- the trace matrix ---------------------------------------------------------------------------


def test_the_trace_matrix_lists_traced_untraced_and_unknown_ids(tmp_path: Path) -> None:
    folder = _project(tmp_path)
    shutil.copy(FIXTURES / "bench.yml", folder / "spare.yml")  # a harness without reqs
    trace = read_trace(folder)
    assert [r.cells()[:4] for r in trace.rows] == [
        ("REQ-EMC-020", "HK bus twisted and shielded (EXAMPLE)", "bench.yml", "wire C1:1"),
        ("REQ-EMC-020", "HK bus twisted and shielded (EXAMPLE)", "bench.yml", "wire C1:2"),
        ("REQ-HAR-001", "Each harness has a label (EXAMPLE)", "bench.yml", "harness"),
        ("REQ-PWR-010", "Redundant power lines on separate connectors (EXAMPLE)", "bench.yml",
         "connector J1"),
        ("REQ-THM-005", "Not traced (EXAMPLE)", "", NOT_TRACED),
        ("REQ-XXX-999", UNKNOWN, "bench.yml", "connector J1"),
    ]  # fmt: skip
    assert trace.not_traced == ("REQ-THM-005",) and trace.unknown == ("REQ-XXX-999",)
    assert trace.summary() == (
        "requirements: 4 IDs traced to 4 items in 2 harness files; 1 of 4 known not traced; "
        "1 not in config/requirements.csv"
    )
    (folder / "config" / "requirements.csv").unlink()
    bare = read_trace(folder)
    assert [r.title for r in bare.rows] == [""] * 5 and bare.not_traced == ()
    assert "nothing is listed as not traced" in bare.summary()


def test_the_trace_matrix_is_written_as_ods_tsv_or_csv(tmp_path: Path) -> None:
    folder = _project(tmp_path)
    trace = read_trace(folder)
    tsv = write_trace(trace, tmp_path / "out" / "trace.tsv")
    rows = list(csv.reader(tsv.read_text(encoding="utf-8").splitlines(), delimiter="\t"))
    head = ["Requirement", "Title", "Harness", "Item", "Built by", "Test results"]
    assert rows[0] == head and len(rows) == 7
    first = write_trace(trace, tmp_path / "a.ods").read_bytes()
    assert write_trace(trace, tmp_path / "b.ods").read_bytes() == first  # the same bytes
    with zipfile.ZipFile(tmp_path / "a.ods") as z:
        assert b"Trace matrix" in z.read("content.xml")
    with pytest.raises(ValueError, match="write the trace matrix to a .ods"):
        write_trace(trace, tmp_path / "trace.txt")


def test_wires_project_trace_on_the_command_line(tmp_path: Path, capsys) -> None:  # type: ignore[no-untyped-def]
    folder = _project(tmp_path)
    out = tmp_path / "trace.csv"
    assert cli.main(["wires", "--project", str(folder), "--trace", str(out)]) == 0
    text = capsys.readouterr().out
    assert f"wrote {out}" in text and "1 of 4 known not traced" in text
    head = "Requirement,Title,Harness,Item,Built by,Test results\n"
    assert out.read_text(encoding="utf-8").startswith(head)
    other = tmp_path / "other"
    other.mkdir()
    (other / "requirements.csv").write_text("id\nREQ-EMC-020\n", encoding="utf-8")
    args = ["wires", "--project", str(folder), "--trace", str(out), "--config", str(other)]
    assert cli.main(args) == 0
    assert "3 not in config/requirements.csv" in capsys.readouterr().out
    for extra in (["--format", "json"], ["--export", "x.tsv"], ["--since", "HEAD"]):
        assert cli.main(["wires", "--project", str(folder), "--trace", str(out), *extra]) == 2
    assert cli.main(["wires", "--project", str(folder), "--trace", "trace.txt"]) == 2
    assert cli.main(["wires", str(folder / "bench.yml"), "--trace", str(out)]) == 2
    (folder / "config" / "requirements.csv").write_text("name\nREQ-1\n", encoding="utf-8")
    assert cli.main(["wires", "--project", str(folder), "--trace", str(out)]) == 1
    assert "config/requirements.csv, line 1" in capsys.readouterr().err


def test_config_checks_the_known_list(tmp_path: Path, capsys) -> None:  # type: ignore[no-untyped-def]
    folder = _project(tmp_path)
    assert cli.main(["config", str(folder / "config")]) == 0
    assert "checked requirements.csv: 4 requirement IDs" in capsys.readouterr().out
    (folder / "config" / "requirements.csv").write_text("id\nREQ-1\nREQ-1\n", encoding="utf-8")
    assert cli.main(["config", str(folder / "config")]) == 1
    assert "line 3" in capsys.readouterr().err
