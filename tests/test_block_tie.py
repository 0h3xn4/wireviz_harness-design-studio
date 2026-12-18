# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Connect the dots (roadmap R26): the explicit tie of a harness to the interfaces of the block
diagram that it implements (sidecar `harness.implements`), the rule `interface-tie` and the
release check, `blocks verify` with the tie, the status of each link on the drawing, and a new
harness for interfaces with only its end connectors. The devices and all values are EXAMPLE
data."""

from __future__ import annotations

import json
import shutil
from dataclasses import replace
from pathlib import Path

import pytest
import yaml

from hds.adapter import load_harness
from hds.block_harness import EndChoice, NewHarnessError, default_ends, new_harness
from hds.block_outputs import DONE, NOT_NEEDED, OPEN, PROBLEM, drawing, svg
from hds.block_verify import ANY, STARTED, link_status, verify
from hds.blocks import FILE_NAME, Diagram, load_blocks
from hds.cli import main
from hds.connection_list import load_views
from hds.drc import release_check, run_drc
from hds.library import import_device, load_library
from hds.meta import Meta, MetaError, dump_meta, load_meta
from hds.project_status import read_status
from hds.schema import meta_schema
from wireviz import wireviz

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "tests" / "fixtures" / "project"
TABLE = ROOT / "tests" / "fixtures" / "devices" / "obc_example.csv"

PLAN = """\
format: 1
title: Tie test (EXAMPLE)
blocks:
  OBC: {type: flight, models: [FM, EM]}
  PCDU: {type: flight, models: [FM, EM]}
  Payload: {type: flight, models: [FM]}
  EGSE: {type: egse}
interfaces:
- {id: IF-1, from: OBC, to: PCDU, name: 28 V power, type: power}
- {id: IF-2, from: OBC, to: PCDU, name: CAN bus, type: data}
- {id: IF-3, from: OBC, to: Payload, name: RS422 data, type: data}
- {id: IF-4, from: Payload, to: PCDU, name: 28V power, type: power}
- {id: IF-5, from: EGSE, to: OBC, name: Test UART, type: data}
- {id: IF-6, from: OBC, to: Payload, name: RS422 data redundant, type: data}
"""


def _harness(folder: Path, name: str, head: str) -> None:
    """Put `head` (a `harness:` line) at the top of the sidecar of `name`."""
    meta = folder / f"{name}.meta.yaml"
    meta.write_text(head + "\n" + meta.read_text(encoding="utf-8"), "utf-8")


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """The example project: W001 FM (OBC-PCDU), W003 FM ties to IF-3, IF-4 and IF-6
    explicitly, W004 EM (EGSE-OBC), and the plan above."""
    folder = tmp_path / "project"
    shutil.copytree(PROJECT, folder)
    _harness(folder, "W001", "harness: {kind: FM}")
    _harness(folder, "W003", "harness: {kind: FM, implements: [IF-3, IF-4, IF-6]}")
    _harness(folder, "W004", "harness: {kind: EM}")
    (folder / FILE_NAME).write_text(PLAN, encoding="utf-8")
    return folder


def _set(folder: Path, name: str, old: str, new: str) -> None:
    meta = folder / f"{name}.meta.yaml"
    meta.write_text(meta.read_text(encoding="utf-8").replace(old, new), "utf-8")


def _tie(folder: Path, name: str) -> list[tuple[str, str, str]]:
    report = run_drc(load_harness(folder / f"{name}.yml"))
    return [
        (f.severity, f.target, f.message) for f in report.findings if f.rule_id == "interface-tie"
    ]


def _verify(folder: Path):  # type: ignore[no-untyped-def]
    d = load_blocks(folder / FILE_NAME)
    return d, verify(d, load_views(folder))


# ---- the sidecar field --------------------------------------------------------------------------
def test_implements_is_a_strict_list_of_interface_ids() -> None:
    m = Meta.from_dict({"harness": {"kind": "FM", "implements": ["IF-1", "IF-3"]}})
    assert m.harness.implements == ("IF-1", "IF-3")
    assert "implements:\n  - IF-1\n  - IF-3" in dump_meta(m)
    assert Meta.from_dict({"harness": {"implements": []}}).is_empty()  # no list: no key
    assert Meta.from_dict({"harness": {"implements": None}}).harness.implements == ()
    for bad, why in (
        ("IF-1", "give a list of interface ids"),
        (["IF-1", "IF-1"], "in the list twice"),
        (["IF 1"], "letters, digits"),
        ([True], "give an interface id"),
    ):
        with pytest.raises(MetaError, match=why):
            Meta.from_dict({"harness": {"implements": bad}})
    node = meta_schema()["properties"]["harness"]["properties"]["implements"]
    assert node["anyOf"][0]["type"] == "array" and node["anyOf"][0]["uniqueItems"] is True


# ---- the rule interface-tie ---------------------------------------------------------------------
def test_the_rule_is_not_checked_without_implements(project: Path) -> None:
    report = run_drc(load_harness(project / "W001.yml"))
    skipped = {n.rule_id: n.reason for n in report.not_checked}
    assert "harness.implements" in skipped["interface-tie"]
    assert _tie(project, "W003") == []  # a good tie: no finding
    assert "interface-tie" not in {
        n.rule_id for n in run_drc(load_harness(project / "W003.yml")).not_checked
    }


def test_a_tie_that_the_harness_does_not_build_is_an_error_and_blocks_a_release(
    project: Path,
) -> None:
    # W004 joins EGSE and OBC, not PCDU; IF-9 is not in the diagram; IF-1 needs FM or EM
    _set(project, "W004", "harness: {kind: EM}", "harness: {kind: TVAC, implements: [IF-1, IF-9]}")
    found = _tie(project, "W004")
    assert [(s, t) for s, t, _ in found] == [
        ("error", "IF-1"),
        ("error", "IF-1"),
        ("error", "IF-9"),
    ]
    assert "no connector of it mates PCDU" in found[0][2]
    assert "TVAC harness" in found[1][2] and "FM, EM" in found[1][2]
    assert "does not have" in found[2][2]
    view = load_harness(project / "W004.yml")
    check = release_check(view, run_drc(view))
    assert not check.ready and "interface-tie" in {b.rule_id for b in check.blockers}
    # the status table of the project (drc --project) counts them as blockers of W004
    row = next(r for r in read_status(project).rows if r.file == "W004.yml")
    assert "interface-tie" in {b.rule_id for b in row.blockers} and not row.ready


def test_two_harnesses_of_one_kind_for_one_interface_and_a_harness_without_kind(
    project: Path,
) -> None:
    _set(project, "W001", "harness: {kind: FM}", "harness: {kind: FM, implements: [IF-1]}")
    _harness(project, "W002", "harness: {implements: [IF-1]}")
    # W002 mates only the OBC (an error), and it has no kind (a warning)
    found = {
        (sev, "has no kind" in msg, "mates PCDU" in msg) for sev, _, msg in _tie(project, "W002")
    }
    assert found == {("warning", True, False), ("error", False, True)}
    _set(
        project, "W002", "harness: {implements: [IF-1]}", "harness: {kind: FM, implements: [IF-1]}"
    )
    twice = [f for f in _tie(project, "W001") if "both implement" in f[2]]
    assert twice and "W001.yml and W002.yml" in twice[0][2]
    # an EM harness for the same interface is no twin
    _set(project, "W002", "kind: FM", "kind: EM")
    assert not [f for f in _tie(project, "W001") if "both implement" in f[2]]


def test_a_harness_with_implements_in_a_folder_without_diagram(project: Path) -> None:
    (project / FILE_NAME).unlink()
    found = _tie(project, "W003")
    assert found and found[0][1] == "harness.implements" and "no block diagram" in found[0][2]
    (project / FILE_NAME).write_text("format: 1\nblocks: [\n", "utf-8")
    assert "cannot be read" in _tie(project, "W003")[0][2]


# ---- blocks verify with the tie -----------------------------------------------------------------
def test_an_explicit_tie_wins_over_the_interface_names(project: Path) -> None:
    _, result = _verify(project)
    states = {
        p.interface.id: [(s.model, s.state, s.harnesses) for s in p.states] for p in result.planned
    }
    # W003 names IF-3, IF-4 and IF-6: IF-6 counts although no connector names "redundant"
    assert states["IF-6"] == [("FM", DONE, ("W003.yml",))]
    assert states["IF-3"] == [("FM", DONE, ("W003.yml",))]
    assert states["IF-1"] == [("FM", DONE, ("W001.yml",)), ("EM", OPEN, ())]  # by name
    assert states["IF-5"] == [(ANY, DONE, ("W004.yml",))]
    assert result.covers["W003.yml"] == ("IF-3", "IF-4", "IF-6")
    assert result.covers["W001.yml"] == ("IF-1", "IF-2")
    assert result.errors == ()


def test_a_problem_shows_on_the_interface_and_verify_gives_1(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # W004 claims IF-1 (OBC-PCDU) but mates EGSE and OBC; its EGSE link is then not listed
    _set(project, "W004", "harness: {kind: EM}", "harness: {kind: EM, implements: [IF-1]}")
    _, result = _verify(project)
    p = result.planned_of("IF-1")
    assert p is not None and p.problem
    assert [(s.model, s.state) for s in p.states] == [("FM", DONE), ("EM", PROBLEM)]
    codes = {(f.code, f.severity, f.target) for f in result.findings}
    assert ("not-joined", "error", "IF-1") in codes
    assert ("not-listed", "warning", "EGSE - OBC") in codes
    assert result.problems("EM") == 1 and result.problems("FM") == 0
    assert "1 of them with a problem" in result.text()
    assert main(["blocks", "verify", str(project)]) == 1
    assert "ERROR not-joined IF-1" in capsys.readouterr().out


def test_the_json_of_verify_has_the_problems(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _set(project, "W004", "harness: {kind: EM}", "harness: {kind: EM, implements: [IF-1]}")
    assert main(["blocks", "verify", str(project), "--json"]) == 1
    data = json.loads(capsys.readouterr().out)
    first = data["interfaces"][0]
    assert first["id"] == "IF-1" and first["problem"] is True and data["problems"] == 1
    em = {"model": "EM", "state": "problem", "harnesses": [], "connectors": {"from": [], "to": []}}
    assert em in first["models"]


def test_a_tied_harness_without_wires_is_still_to_be_built(project: Path) -> None:
    d = load_blocks(project / FILE_NAME)
    doc = new_harness(d, ["IF-2"], "EM")
    doc.save(project / "W010.yml")
    _, result = _verify(project)
    p = result.planned_of("IF-2")
    assert p is not None and [(s.model, s.state, s.harnesses) for s in p.states][1] == (
        "EM",
        STARTED,  # named, but no wire yet: not done (HF5-02)
        ("W010.yml",),
    )
    assert ("not-wired", "IF-2") in {(f.code, f.target) for f in result.findings}
    assert _tie(project, "W010") == []  # it mates OBC and PCDU: the tie is good


# ---- the status on the drawing -----------------------------------------------------------------
def test_link_status_per_model_and_the_open_harness(project: Path) -> None:
    _, result = _verify(project)
    every = link_status(result, None, "W003.yml")
    assert every["IF-1"].state == OPEN and every["IF-1"].text == "FM W001; EM not built yet"
    assert every["IF-3"].state == DONE and every["IF-3"].text == "W003"
    assert every["IF-3"].highlight and not every["IF-1"].highlight
    em = link_status(result, "EM")
    assert em["IF-3"].state == NOT_NEEDED  # the payload has no EM
    assert em["IF-5"].state == DONE  # a link to the EGSE counts for every model
    fm = link_status(result, "FM")
    assert fm["IF-1"] == type(fm["IF-1"])(DONE, "W001", False, ("J5", "J1"))


def test_the_drawing_shows_the_status_and_the_plan_stays_as_it_was(project: Path) -> None:
    d, result = _verify(project)
    plan = drawing(d)
    assert drawing(d, None) == plan
    status = link_status(result, None, "W003.yml")
    shown = drawing(d, status)
    labels = {s.key: s.text for s in shown.shapes if hasattr(s, "text") and ": " in s.text}
    assert labels["interface:IF-1"] == "28 V power: FM W001; EM not built yet"
    assert labels["interface:IF-3"] == "RS422 data: W003"
    lines = [s for s in shown.shapes if type(s).__name__ == "Line" and s.key == "interface:IF-3"]
    assert len(lines) == 2 and lines[0].colour == "#ffc845"  # the halo under the line
    out = svg(d, status)
    assert "not built yet" in out and "harness built" in out  # the legend explains the states
    assert "not built yet" not in svg(d)


# ---- a new harness from interfaces --------------------------------------------------------------
@pytest.fixture
def library(tmp_path: Path) -> Path:
    folder = tmp_path / "lib"
    import_device(TABLE, folder, "OBC")
    return folder


DEVICE_PLAN = """\
format: 1
blocks:
  OBC: {type: flight, models: [FM, EM]}
  Payload: {type: flight, models: [FM]}
interfaces:
- {id: IF-1, from: OBC, to: Payload, name: UART1 (example), type: data}
- {id: IF-2, from: Payload, to: OBC, name: CAN (EXAMPLE), type: data}
"""


def test_a_new_harness_has_only_its_end_connectors(library: Path) -> None:
    lib = load_library(library)
    d = Diagram.from_dict(yaml.safe_load(DEVICE_PLAN))
    ends = default_ends(d, ["IF-1"], lib)
    assert ends[0].block == "OBC" and ends[0].device == "OBC"
    assert ends[0].connectors == ("J101",)  # its interface name is that of IF-1
    assert [c for c, _ in ends[0].options] == ["J1", "J101", "J102"]
    assert ends[1] == EndChoice("Payload")  # no library device
    doc = new_harness(d, ["IF-1", "IF-2"], "FM", library=lib)
    assert list(doc.connectors) == ["OBC_J101", "OBC_J102", "Payload"]
    assert doc.cables == {} and doc.data["connections"] == []  # no cable, no wire
    m = doc.meta.connector("OBC_J101")
    assert (m.mates_device, m.mates_connector, m.library) == ("OBC", "J101", "OBC:J101")
    payload = doc.meta.connector("Payload")
    assert payload.mates_device == "Payload" and payload.interface is None  # two interfaces
    assert doc.pins("Payload") == ["1"]  # one pin to replace: WireViz needs one
    assert doc.meta.harness.kind == "FM" and doc.meta.harness.implements == ("IF-1", "IF-2")
    wireviz.parse(doc.to_yaml(), return_types="harness")  # rule 3: pure WireViz
    # the person chooses other connectors; none: a connector to fill in
    chosen = new_harness(d, ["IF-1"], "EM", [replace_end(ends[0], ("J1",)), ends[1]], lib)
    assert list(chosen.connectors) == ["OBC_J1", "Payload"]
    assert chosen.meta.connector("Payload").interface == "UART1 (example)"
    none = new_harness(d, ["IF-1"], None, [replace_end(ends[0], ()), ends[1]], lib)
    assert list(none.connectors) == ["OBC", "Payload"]
    assert none.meta.harness.kind is None
    with pytest.raises(NewHarnessError, match="no interface IF-7"):
        new_harness(d, ["IF-7"], "FM")
    with pytest.raises(NewHarnessError, match="Select one or more"):
        new_harness(d, [], "FM")


def replace_end(end: EndChoice, connectors: tuple[str, ...]) -> EndChoice:
    return replace(end, connectors=connectors)


def test_a_new_harness_saves_with_a_strict_sidecar(tmp_path: Path) -> None:
    d = Diagram.from_dict(yaml.safe_load(DEVICE_PLAN))
    doc = new_harness(d, ["IF-2"], "FM")
    path = tmp_path / "W020.yml"
    doc.save(path)
    side = load_meta(tmp_path / "W020.meta.yaml")
    assert side.harness.implements == ("IF-2",)
    assert side.connector("Payload").interface == "CAN (EXAMPLE)"
