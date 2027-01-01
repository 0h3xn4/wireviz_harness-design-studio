# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""End-to-end test of 6.43.1, fix batch B: harnesses made from links, and the ids of new links
(R-E2EB-04, R-E2EB-05, R-E2EB-06).

E2E-S-02: New harness…, New harnesses…, Propose harnesses > Create and `blocks new-harness`
wrote `mates_device` = the library device, not the block: a renamed unit, a copy of Add
copies… or a block with an umlaut got `not-joined` from the first save. Now the end connectors
mate the block and are named after it. E2E-S-06: a block name that the diagram takes (`PCDU #2`,
`Bordrechner Ä`, CJK) made no harness at all. E2E-S-04: Add copies… and Insert subsystem… gave
new links the id of a link that a harness still implements. EXAMPLE data."""

from __future__ import annotations

import io
import shutil
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
from pathlib import Path

import pytest

from hds import block_edit
from hds.block_harness import connector_base, new_harness, project_library
from hds.blocks import Diagram, load_blocks
from hds.cli import main
from hds.meta import load_meta
from wireviz import wireviz

ROOT = Path(__file__).resolve().parents[1]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"


def _run(*args: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main(list(args))
    return code, out.getvalue(), err.getvalue()


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)
    return folder


def _mates(path: Path) -> dict[str, str | None]:
    meta = load_meta(path.with_suffix(".meta.yaml"))
    return {cid: m.mates_device for cid, m in meta.connectors.items()}


def test_a_harness_of_a_renamed_unit_mates_the_block(flatsat: Path) -> None:
    before = {p.name: p.read_bytes() for p in flatsat.glob("W1*")}
    assert _run("blocks", "rename", "CAMERA", "CAM-1", str(flatsat))[0] == 0
    for name in ("W103.yml", "W103.meta.yaml"):
        (flatsat / name).unlink()
    code, out, err = _run("blocks", "new-harness", "IF-5", str(flatsat))
    assert code == 0, err
    made = flatsat / "W108.yml"
    mates = _mates(made)
    assert mates.get("CAM-1_J1") == "CAM-1"  # the block, not the device CAMERA
    assert mates.get("PCDU_J4") == "PCDU"  # a block named as its device: as before
    wireviz.parse(made, return_types="harness")  # pure WireViz (rule 3)
    code, out, _ = _run("blocks", "verify", str(flatsat))
    assert "not-joined IF-5" not in out
    assert "W108.yml (PCDU J4 - CAM-1 J1)" in out
    # the harnesses that were there are left as they are (only the rename touched CAMERA's)
    for name, data in before.items():
        if name.startswith(("W103", "W108")) or "CAMERA" in data.decode("utf-8"):
            continue
        assert (flatsat / name).read_bytes() == data, name


def test_a_harness_of_a_copy_mates_the_copy(flatsat: Path) -> None:
    diagram = load_blocks(flatsat / "system.blocks.yaml")
    diagram, names, ids = block_edit.add_copies(diagram, "PCDU", ["PCDU-B"], ["IF-1"])
    assert names == ["PCDU-B"]
    library = project_library(flatsat)
    assert library is not None
    doc = new_harness(diagram, ids, "Flatsat", library=library)
    pcdu = [cid for cid in doc.connectors if cid.startswith("PCDU")]
    assert pcdu and all(cid.startswith("PCDU-B_") for cid in pcdu)
    assert {doc.meta.connectors[cid].mates_device for cid in pcdu} == {"PCDU-B"}
    assert {doc.meta.connectors[cid].library for cid in pcdu} != {None}  # still from the library


@pytest.mark.parametrize(
    ("block", "base"),
    [
        ("PCDU #2", "PCDU_2"),
        ("Bordrechner Ä", "Bordrechner_A"),
        ("Test: Rack", "Test_Rack"),
        ("Battery simulator", "Battery_simulator"),
        ("CAM-1", "CAM-1"),
        ("日本語ブロック", "X"),
    ],
)
def test_a_connector_name_is_made_of_any_block_name(block: str, base: str) -> None:
    assert connector_base(block) == base


def test_new_harness_takes_every_block_name_that_the_diagram_takes(tmp_path: Path) -> None:
    folder = tmp_path / "n"
    folder.mkdir()
    (folder / "system.blocks.yaml").write_text(
        "format: 1\n"
        "blocks:\n"
        "  Bordrechner Ä: {type: flight, models: [FM]}\n"
        '  "PCDU #2": {type: flight, models: [FM]}\n'
        "  OBC: {type: flight, models: [FM]}\n"
        "  日本語ブロック: {type: flight, models: [FM]}\n"
        "interfaces:\n"
        '- {id: IF-1, from: "PCDU #2", to: OBC, name: power, type: power}\n'
        "- {id: IF-2, from: Bordrechner Ä, to: OBC, name: data, type: data}\n"
        "- {id: IF-3, from: 日本語ブロック, to: OBC, name: data, type: data}\n",
        encoding="utf-8",
    )
    code, out, err = _run("blocks", "new-harness", "--not-built", str(folder))
    assert code == 0, err
    mates: dict[str, str | None] = {}
    for made in sorted(folder.glob("*.yml")):
        wireviz.parse(made, return_types="harness")
        mates |= _mates(made)
    assert mates["PCDU_2"] == "PCDU #2"
    assert mates["Bordrechner_A"] == "Bordrechner Ä"
    assert mates["X"] == "日本語ブロック"


def _without_if16(flatsat: Path) -> Diagram:
    diagram = load_blocks(flatsat / "system.blocks.yaml")
    return replace(diagram, interfaces=tuple(i for i in diagram.interfaces if i.id != "IF-16"))


def test_add_copies_takes_no_id_that_a_harness_implements(flatsat: Path) -> None:
    diagram = _without_if16(flatsat)  # W206 still implements it
    top = diagram.next_interface_id()
    assert top == "IF-16"
    _d, _names, ids = block_edit.add_copies(diagram, "TRX", ["TRX-B"], taken={"IF-16"})
    assert ids and "IF-16" not in ids


def test_insert_subsystem_takes_no_id_that_a_harness_implements(flatsat: Path) -> None:
    target = _without_if16(flatsat)
    source = load_blocks(FLATSAT / "system.blocks.yaml")
    ins = block_edit.insertion(target, source, "Avionics")
    _d, _names, ids = block_edit.insert_subsystem(target, ins, taken={"IF-16"})
    assert ids and "IF-16" not in ids
