# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Human factors audit 5, batch J2 (HF5-02): a harness that names a link in
`harness.implements` but has no wire between its two blocks yet (as Diagram > New harnesses…
writes it) is *started*, not *done*: `blocks verify` counts it apart, the drawing does not draw
it as built, and the trace matrix says "(no wire yet)" with the JSON state `not-wired`.
EXAMPLE data only."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from hds.adapter import load_harness
from hds.block_verify import DONE, OPEN, STARTED, link_status, verify
from hds.blocks import FILE_NAME, load_blocks
from hds.trace import read_trace

PLAN = """\
format: 1
title: Started (EXAMPLE)
blocks:
  OBC: {type: flight, models: [FM], reqs: [REQ-OBC-001]}
  PCDU: {type: flight, models: [FM]}
  TRX: {type: flight, models: [FM]}
interfaces:
- {id: IF-1, from: OBC, to: PCDU, name: 28 V power, type: power, reqs: [REQ-PWR-010]}
- {id: IF-2, from: OBC, to: TRX, name: RS422 data, type: data, reqs: [REQ-COM-012]}
"""
WIRED = """\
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
EMPTY = """\
connectors:
  X1: {pins: [1, 2]}
  X2: {pins: [1, 2]}
"""


def _harness(folder: Path, name: str, iid: str, device: str, yml: str, reqs: str = "[]") -> None:
    (folder / f"{name}.yml").write_text(yml, encoding="utf-8")
    (folder / f"{name}.meta.yaml").write_text(
        f"harness: {{kind: FM, implements: [{iid}], reqs: {reqs}}}\n"
        "connectors:\n"
        "  X1: {mates_device: OBC, mates_connector: J1}\n"
        f"  X2: {{mates_device: {device}, mates_connector: J1}}\n",
        encoding="utf-8",
    )


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """W001 builds IF-1 with two wires; W002 names IF-2 but holds only its end connectors."""
    folder = tmp_path / "project"
    folder.mkdir()
    (folder / FILE_NAME).write_text(PLAN, encoding="utf-8")
    _harness(folder, "W001", "IF-1", "PCDU", WIRED)
    _harness(folder, "W002", "IF-2", "TRX", EMPTY, "[REQ-W002-001]")
    return folder


def _verified(folder: Path):  # type: ignore[no-untyped-def]
    views = [(p.name, load_harness(p)) for p in sorted(folder.glob("*.yml"))]
    return verify(load_blocks(folder / FILE_NAME), views)


def test_a_harness_with_no_wire_is_started_not_done(project: Path) -> None:
    v = _verified(project)
    states = {p.interface.id: p.states[0].state for p in v.planned}
    assert states == {"IF-1": DONE, "IF-2": STARTED}
    assert v.counts() == (1, 0) and v.started() == 1
    assert "1 done, 1 started (no wire yet) and 0 open" in v.text()
    data = json.loads(v.json())
    assert (data["done"], data["started"], data["open"]) == (1, 1, 0)
    line = next(x for x in v.text().splitlines() if x.startswith("IF-2 "))
    assert line.endswith("FM: W002.yml (OBC J1 - TRX J1) (no wire yet)")
    # the drawing does not draw it as a built line
    status = link_status(v)
    assert status["IF-1"].state == DONE
    assert status["IF-2"].state == OPEN and "no wire yet" in status["IF-2"].text
    # the not-wired finding stays
    assert any(f.code == "not-wired" and f.target == "IF-2" for f in v.findings)


def test_wiring_the_harness_makes_the_link_done(project: Path) -> None:
    (project / "W002.yml").write_text(WIRED, encoding="utf-8")
    v = _verified(project)
    assert v.counts() == (2, 0) and v.started() == 0
    assert "2 done and 0 open" in v.text()


def test_the_trace_matrix_says_no_wire_yet(project: Path) -> None:
    trace = read_trace(project)
    built = {(r.requirement, r.harness, r.item): r.built_text() for r in trace.rows}
    assert built[("REQ-COM-012", FILE_NAME, "interface IF-2 (OBC ↔ TRX, RS422 data)")] == (
        "W002 FM (no wire yet)"
    )
    assert built[("REQ-PWR-010", FILE_NAME, "interface IF-1 (OBC ↔ PCDU, 28 V power)")] == (
        "W001 FM"
    )
    assert built[("REQ-OBC-001", FILE_NAME, "block OBC")] == "W001 FM, W002 FM (no wire yet)"
    assert built[("REQ-W002-001", "W002.yml", "harness")] == "W002 FM (no wire yet)"
    rows = json.loads(trace.json())["rows"]
    row = next(r for r in rows if r["requirement"] == "REQ-COM-012")
    assert row["built_by"] == [{"harness": "W002.yml", "model": "FM", "state": "not-wired"}]
    assert row["not_built"] == []
