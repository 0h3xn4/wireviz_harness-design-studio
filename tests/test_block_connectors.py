# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The box connectors of each built link (roadmap R30): for each planned interface and model that
a harness builds, `blocks verify` names the box connectors at both ends ("OBC J5 - PCDU J1",
`not given` when the sidecar names none); the JSON has the key `connectors` per model, the
*Planned interfaces* sheet the column *Box connectors*, and the status drawing writes the
connector name at each end of a built line. The plan drawing stays as it was.

The devices and connectors are EXAMPLE data (tests/fixtures/project), not a real design."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from hds.block_harness import new_harness
from hds.block_outputs import Text, drawing, svg
from hds.block_verify import ANY, OPEN, link_status, verify
from hds.blocks import FILE_NAME, load_blocks
from hds.cli import main
from hds.connection_list import load_views
from hds.project_report import PLANNED_COLUMNS, planned_rows

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "tests" / "fixtures" / "project"

PLAN = """\
format: 1
title: Box connectors (EXAMPLE)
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


def _head(folder: Path, name: str, head: str) -> None:
    meta = folder / f"{name}.meta.yaml"
    meta.write_text(head + "\n" + meta.read_text(encoding="utf-8"), "utf-8")


def _set(folder: Path, name: str, old: str, new: str) -> None:
    meta = folder / f"{name}.meta.yaml"
    text = meta.read_text(encoding="utf-8")
    assert old in text
    meta.write_text(text.replace(old, new), "utf-8")


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """W001 FM (OBC J5 - PCDU J1 power, OBC J4 - PCDU J3 CAN, tied by name), W003 FM tied
    explicitly to IF-3 and IF-4, W004 EM (EGSE P1 - OBC J8)."""
    folder = tmp_path / "project"
    shutil.copytree(PROJECT, folder)
    _head(folder, "W001", "harness: {kind: FM}")
    _head(folder, "W003", "harness: {kind: FM, implements: [IF-3, IF-4]}")
    _head(folder, "W004", "harness: {kind: EM}")
    (folder / FILE_NAME).write_text(PLAN, encoding="utf-8")
    return folder


def _verify(folder: Path):  # type: ignore[no-untyped-def]
    d = load_blocks(folder / FILE_NAME)
    return d, verify(d, load_views(folder))


def _connectors(result) -> dict[str, list[tuple[str, tuple, tuple]]]:  # type: ignore[no-untyped-def]
    return {p.interface.id: [(s.model, *s.connectors) for s in p.states] for p in result.planned}


def test_each_built_link_names_its_box_connectors_at_both_ends(project: Path) -> None:
    _, result = _verify(project)
    assert _connectors(result) == {
        # one harness, two interfaces of one pair: each gets the connectors of its own name
        "IF-1": [("FM", ("J5",), ("J1",)), ("EM", (), ())],
        "IF-2": [("FM", ("J4",), ("J3",)), ("EM", (), ())],
        # explicit tie; the ends follow the direction of the interface (from, to)
        "IF-3": [("FM", ("J7",), ("J1",))],
        "IF-4": [("FM", ("J2",), ("J2",))],
        "IF-5": [(ANY, ("P1",), ("J8",))],
        "IF-6": [("FM", (), ())],
    }
    p = result.planned_of("IF-1")
    assert p.states[0].ends_text(p.interface) == "OBC J5 - PCDU J1"
    assert p.states[1].ends_text(p.interface) == ""  # open: nothing built


def test_a_box_connector_that_the_sidecar_does_not_name_is_not_given(project: Path) -> None:
    old = "X8: {mates_device: Payload, mates_connector: J1,"
    _set(project, "W003", old, "X8: {mates_device: Payload,")
    _, result = _verify(project)
    p = result.planned_of("IF-3")
    assert p.states[0].connectors == (("J7",), (None,))
    assert p.states[0].ends_text(p.interface) == "OBC J7 - Payload not given"


def test_a_box_connector_that_is_not_named_is_not_drawn_at_its_line_end(project: Path) -> None:
    """V645-B-05: no bold "not given" at the line end on the System tab or in the picture; the
    Check text and the Properties still say it (`ends_text`, above)."""
    old = "X8: {mates_device: Payload, mates_connector: J1,"
    _set(project, "W003", old, "X8: {mates_device: Payload,")
    d, result = _verify(project)
    fm = link_status(result, "FM")
    assert fm["IF-3"].ends == ("J7", "")
    assert _end_labels(drawing(d, fm).shapes, "IF-3") == ["J7"]
    assert "not given" not in svg(d, fm)


def test_a_tied_harness_without_wires_names_its_end_connectors(project: Path) -> None:
    d = load_blocks(project / FILE_NAME)
    new_harness(d, ["IF-2"], "EM").save(project / "W010.yml")
    obc = "    mates_device: OBC\n"
    _set(project, "W010", obc, obc + "    mates_connector: J4\n")
    _, result = _verify(project)
    em = result.planned_of("IF-2").states[1]
    assert (em.model, em.harnesses) == ("EM", ("W010.yml",))
    assert em.connectors == (("J4",), (None,))  # no wire yet: the end connectors of the harness


def test_the_text_and_the_json_of_verify_give_the_box_connectors(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["blocks", "verify", str(project)]) == 0
    out = capsys.readouterr().out
    assert "IF-1  OBC - PCDU: 28 V power (power): FM: W001.yml (OBC J5 - PCDU J1); EM: open" in out
    assert "IF-5  EGSE - OBC: Test UART (data): any: W004.yml (EGSE P1 - OBC J8)" in out
    assert main(["blocks", "verify", str(project), "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["format"] == "hds-blocks-verify" and data["version"] == 1
    first = data["interfaces"][0]
    assert first["models"] == [
        {
            "model": "FM",
            "state": "done",
            "harnesses": ["W001.yml"],
            "connectors": {"from": ["J5"], "to": ["J1"]},
        },
        {"model": "EM", "state": "open", "harnesses": [], "connectors": {"from": [], "to": []}},
    ]


def test_the_planned_interfaces_sheet_has_the_box_connectors(project: Path) -> None:
    _, result = _verify(project)
    assert PLANNED_COLUMNS[-1] == "Box connectors"
    rows = {(r[0], r[5]): r for r in planned_rows(result)}
    assert rows[("IF-1", "FM")][-1] == "OBC J5 - PCDU J1"
    assert rows[("IF-1", "EM")][-1] == ""
    assert rows[("IF-4", "FM")][-1] == "Payload J2 - PCDU J2"
    assert all(len(r) == len(PLANNED_COLUMNS) for r in rows.values())


def _end_labels(shapes: object, iid: str) -> list[str]:
    key = f"interface:{iid}"
    labels = [s for s in shapes if isinstance(s, Text) and s.key == key]  # type: ignore[attr-defined]
    return [s.text for s in labels if ": " not in s.text]  # not the label of the line


def test_the_status_drawing_names_the_connector_at_each_end(project: Path) -> None:
    d, result = _verify(project)
    plan = svg(d)
    fm = link_status(result, "FM")
    assert fm["IF-1"].ends == ("J5", "J1") and fm["IF-6"].ends == ("", "")
    shown = drawing(d, fm)
    assert sorted(_end_labels(shown.shapes, "IF-1")) == ["J1", "J5"]
    assert _end_labels(shown.shapes, "IF-6") == []  # open: no connector
    # the label of an end sits nearer to its own block than to the other one
    j5 = next(s for s in shown.shapes if isinstance(s, Text) and s.text == "J5")
    ends = ("block:OBC", "block:PCDU")
    boxes = {s.key: s for s in shown.shapes if type(s).__name__ == "Rect" and s.key in ends}

    def gap(key: str) -> float:
        b = boxes[key]
        return abs(j5.x - (b.x + b.width / 2)) + abs(j5.y - (b.y + b.height / 2))

    assert gap("block:OBC") < gap("block:PCDU")
    # All models: only where every model shown uses the same connectors
    every = link_status(result, None)
    assert every["IF-1"].ends == ("", "")  # FM built, EM open
    assert every["IF-5"].ends == ("P1", "J8")  # a link to the EGSE: one harness of any kind
    # the plan has no connector names and stays as it was
    assert drawing(d) == drawing(d, None)
    assert svg(d) == plan and ">J5<" not in plan
    em = link_status(result, "EM")
    assert em["IF-1"].state == OPEN and em["IF-1"].ends == ("", "")


def test_a_connector_name_sits_in_its_block_or_on_the_line_when_the_block_has_no_room(
    project: Path,
) -> None:
    d, result = _verify(project)
    shown = drawing(d, link_status(result, "FM"))
    j5 = next(s for s in shown.shapes if isinstance(s, Text) and s.text == "J5")
    obc = next(s for s in shown.shapes if type(s).__name__ == "Rect" and s.key == "block:OBC")
    assert obc.x < j5.x < obc.x + obc.width and obc.y < j5.y < obc.y + obc.height
    assert j5.back is None  # a port of the block
    long = "J5 MAIN POWER CONNECTOR OF THE EXAMPLE UNIT"
    _set(project, "W001", "mates_connector: J5,", f"mates_connector: {long},")
    d, result = _verify(project)
    shown = drawing(d, link_status(result, "FM"))
    there = next(s for s in shown.shapes if isinstance(s, Text) and s.text == long)
    assert there.back is not None  # on the line, off the block
    assert not (obc.x < there.x < obc.x + obc.width and obc.y < there.y < obc.y + obc.height)
