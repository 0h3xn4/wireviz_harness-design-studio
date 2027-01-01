# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The harnesses of a project against its planned block diagram (roadmap R25, `blocks verify`):
a harness link implements a planned interface of the same pair of blocks with the same interface
name; per model, the harness kind counts; links that are not planned, devices that are no block,
links without a name and harness kinds that are no model of both blocks are findings. Read only:
no harness and no diagram is written."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from hds.block_verify import ANY, DONE, OPEN, same_name, verify
from hds.blocks import FILE_NAME, Diagram, load_blocks
from hds.cli import main
from hds.connection_list import load_views

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "tests" / "fixtures" / "project"

PLAN = """\
format: 1
title: Verify test (EXAMPLE)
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


def _kind(folder: Path, harness: str, kind: str) -> None:
    meta = folder / f"{harness}.meta.yaml"
    meta.write_text(f"harness: {{kind: {kind}}}\n" + meta.read_text(encoding="utf-8"), "utf-8")


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """The example project with kinds (W001 FM, W003 FM, W004 EM) and the plan above."""
    folder = tmp_path / "project"
    shutil.copytree(PROJECT, folder)
    _kind(folder, "W001", "FM")
    _kind(folder, "W003", "FM")
    _kind(folder, "W004", "EM")
    (folder / FILE_NAME).write_text(PLAN, encoding="utf-8")
    return folder


def _verify(folder: Path) -> tuple[Diagram, object]:
    d = load_blocks(folder / FILE_NAME)
    return d, verify(d, load_views(folder))


def _states(result: object) -> dict[str, list[tuple[str, str, tuple[str, ...]]]]:
    return {
        p.interface.id: [(s.model, s.state, s.harnesses) for s in p.states]
        for p in result.planned  # type: ignore[attr-defined]
    }


def test_names_compare_without_case_spaces_and_dashes() -> None:
    assert same_name("28V power", "28 V power")
    assert same_name("RS-422_data", "rs422 DATA")
    assert not same_name("RS422 data", "RS422 data redundant")
    assert not same_name(None, "x") and not same_name("", "")


def test_each_planned_interface_has_its_state_per_model(project: Path) -> None:
    _, result = _verify(project)
    assert _states(result) == {
        "IF-1": [("FM", DONE, ("W001.yml",)), ("EM", OPEN, ())],
        "IF-2": [("FM", DONE, ("W001.yml",)), ("EM", OPEN, ())],
        "IF-3": [("FM", DONE, ("W003.yml",))],
        "IF-4": [("FM", DONE, ("W003.yml",))],
        "IF-5": [(ANY, DONE, ("W004.yml",))],
        "IF-6": [("FM", OPEN, ())],
    }
    assert result.findings == ()  # type: ignore[attr-defined]
    assert result.counts() == (5, 3)  # type: ignore[attr-defined]
    assert result.counts("EM") == (1, 2)  # type: ignore[attr-defined]
    text = result.text()  # type: ignore[attr-defined]
    assert "IF-1  OBC - PCDU: 28 V power (power): FM: W001.yml (OBC J5 - PCDU J1); EM: open" in text
    assert text.endswith("5 done and 3 open; 0 findings\n")
    assert "IF-3" not in result.text("EM")  # type: ignore[attr-defined]  # Payload has no EM


def test_a_kind_that_is_no_model_of_both_blocks_is_a_finding(project: Path) -> None:
    meta = project / "W003.meta.yaml"
    meta.write_text(meta.read_text(encoding="utf-8").replace("kind: FM", "kind: EM"), "utf-8")
    _, result = _verify(project)
    codes = [(f.code, f.target) for f in result.findings]  # type: ignore[attr-defined]
    assert ("kind-not-model", "IF-3") in codes and ("kind-not-model", "IF-4") in codes
    assert _states(result)["IF-3"] == [("FM", OPEN, ())]


def test_a_link_that_is_not_planned_and_an_unknown_device_are_findings(project: Path) -> None:
    text = PLAN.replace("- {id: IF-2, from: OBC, to: PCDU, name: CAN bus, type: data}\n", "")
    text = text.replace("  EGSE: {type: egse}\n", "").replace(
        "- {id: IF-5, from: EGSE, to: OBC, name: Test UART, type: data}\n", ""
    )
    (project / FILE_NAME).write_text(text, encoding="utf-8")
    _, result = _verify(project)
    found = {(f.code, f.target) for f in result.findings}  # type: ignore[attr-defined]
    assert found == {("not-planned", "OBC - PCDU"), ("not-in-diagram", "EGSE")}
    msg = next(f.message for f in result.findings if f.code == "not-planned")  # type: ignore[attr-defined]
    assert "W001.yml" in msg and "CAN bus" in msg


def test_a_link_without_a_name_counts_for_the_one_open_interface(project: Path) -> None:
    meta = project / "W004.meta.yaml"
    meta.write_text(meta.read_text(encoding="utf-8").replace(", interface: Test UART", ""), "utf-8")
    _, result = _verify(project)
    assert _states(result)["IF-5"] == [(ANY, DONE, ("W004.yml",))]
    assert [(f.code, f.target) for f in result.findings] == [("not-named", "IF-5")]  # type: ignore[attr-defined]
    # with two planned interfaces open on the pair, it counts for none
    (project / FILE_NAME).write_text(
        PLAN + "- {id: IF-7, from: OBC, to: EGSE, name: Debug, type: data}\n", "utf-8"
    )
    _, result = _verify(project)
    assert _states(result)["IF-5"] == [(ANY, OPEN, ())]
    finding = result.findings[0]  # type: ignore[attr-defined]
    assert (finding.code, finding.target) == ("not-named", "EGSE - OBC")
    assert "IF-5, IF-7" in finding.message


def test_a_harness_without_kind_counts_for_no_model(project: Path) -> None:
    meta = project / "W001.meta.yaml"
    meta.write_text(meta.read_text(encoding="utf-8").replace("harness: {kind: FM}\n", ""), "utf-8")
    _, result = _verify(project)
    assert _states(result)["IF-1"] == [("FM", OPEN, ()), ("EM", OPEN, ())]
    assert [(f.code, f.target) for f in result.findings] == [("no-kind", "W001.yml")]  # type: ignore[attr-defined]


def test_verify_reads_only(project: Path) -> None:
    before = {p.name: p.read_bytes() for p in project.iterdir()}
    assert main(["blocks", "verify", str(project)]) == 0
    assert {p.name: p.read_bytes() for p in project.iterdir()} == before


def test_blocks_verify_on_the_command_line(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["blocks", "verify", str(project), "--model", "EM"]) == 0
    out = capsys.readouterr().out
    assert "IF-1  OBC - PCDU: 28 V power (power): EM: open" in out
    assert "1 done and 2 open for EM" in out
    assert main(["blocks", "verify", str(project), "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["format"] == "hds-blocks-verify" and data["version"] == 1
    assert (data["done"], data["open"], data["model"]) == (5, 3, None)
    first = data["interfaces"][0]
    assert first["id"] == "IF-1" and first["models"][0] == {
        "model": "FM",
        "state": "done",
        "harnesses": ["W001.yml"],
        "connectors": {"from": ["J5"], "to": ["J1"]},
    }
    # an error of the diagram: nothing is compared, code 1
    (project / FILE_NAME).write_text(
        PLAN.replace("from: OBC, to: PCDU, name: CAN", "from: OBC, to: OBC, name: CAN"), "utf-8"
    )
    assert main(["blocks", "verify", str(project)]) == 1
    err = capsys.readouterr().err
    assert "self-link" in err and "not verified" in err
    # no diagram, or a folder without harnesses
    (project / FILE_NAME).unlink()
    assert main(["blocks", "verify", str(project)]) == 1
    assert "no block diagram" in capsys.readouterr().err
    empty = project.parent / "empty"
    empty.mkdir()
    (empty / FILE_NAME).write_text(PLAN, "utf-8")
    # E2E-S-11: the planning phase, no harness yet, is not an error: each link is open, code 0
    assert main(["blocks", "verify", str(empty)]) == 0
    assert "6 planned interfaces, 0 harnesses; 0 done and 8 open" in capsys.readouterr().out
