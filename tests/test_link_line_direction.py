# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""`wire-direction` and the pins named after the lines of a link (follow-up of PR 972): a new
harness of a link names its pins to fill in after the lines of the link type (`TX+` at both
ends). There the name is that of the line, not the direction of the pin, so a wire whose two
pins carry the name of the same line of a link the harness builds, with no direction stated,
is reported as not checked ("direction not stated"), never as a warning and never as passed.
Every other case keeps its result. The devices and values are EXAMPLE data."""

from __future__ import annotations

import json
import shutil
from dataclasses import replace
from pathlib import Path

import pytest

from hds.adapter import load_harness
from hds.block_harness import BatchRow, make_harnesses
from hds.blocks import FILE_NAME, blocks_path, load_blocks, project_types
from hds.drc import RULES
from hds.drc.context import Ctx
from hds.meta import PinMeta
from hds.yaml_writer import HarnessDoc

PLAN = """\
format: 1
title: Line names (EXAMPLE)
blocks:
  OBC: {type: flight, models: [FM]}
  TRX: {type: flight, models: [FM]}
interfaces:
- {id: IF-1, from: OBC, to: TRX, name: RS422 TM, type: data}
"""
LINES = ["TX+", "TX-", "RX+", "RX-", "GND"]


@pytest.fixture
def project(tmp_path: Path) -> Path:
    folder = tmp_path / "proj"
    (folder / "config").mkdir(parents=True)
    (folder / FILE_NAME).write_text(PLAN, encoding="utf-8")
    types = {"interface_types": {"data": {"lines": LINES}}}
    (folder / "config" / "types.json").write_text(json.dumps(types), encoding="utf-8")
    diagram = load_blocks(blocks_path(folder), project_types(folder / "config"))
    make_harnesses(diagram, folder, [BatchRow("IF-1", "", "W1", "FM")], None)
    return folder


def _wire(folder: Path, pairs: list[tuple[str, str]], edit=None) -> Path:  # type: ignore[no-untyped-def]
    """W1 with a wire OBC:a -> TRX:b for each pair (pins by number), then `edit`, saved."""
    path = folder / "W1.yml"
    doc = HarnessDoc.load(path)
    for a, b in pairs:
        doc.add_wire(("OBC", a), ("TRX", b))
    if edit is not None:
        edit(doc)
    doc.save(path)
    return path


def _direction(path: Path) -> tuple[list[str], list[str]]:
    """The messages of the findings and of the not-checked lines of `wire-direction`."""
    rule = next(r for r in RULES if r.id == "wire-direction")
    out = rule.run(Ctx(load_harness(path), None, drawing=False))
    return [f.message for f in out.hits], [s.reason for s in out.skips]


def test_a_straight_link_harness_is_not_checked_and_not_warned(project: Path) -> None:
    """TX+ to TX+ … GND to GND, as New harness… names them: no warning, one not-checked line
    that says why and how to set the direction."""
    path = _wire(project, [(str(n), str(n)) for n in range(1, 6)])
    hits, skips = _direction(path)
    assert hits == []
    said = [s for s in skips if "direction not stated" in s]
    assert len(said) == 1 and "for 4 net(s)" in said[0]  # GND names no direction: as before
    assert "line TX+ of IF-1" in said[0] and "Inspector" in said[0]


def test_a_stated_direction_keeps_the_rule_as_strict(project: Path) -> None:
    def state(doc: HarnessDoc) -> None:
        doc.meta.pins.setdefault("OBC", {})["1"] = PinMeta(direction="out")

    path = _wire(project, [("1", "1")], state)
    hits, skips = _direction(path)
    assert len(hits) == 1 and "2 outputs" in hits[0]
    assert not any("direction not stated" in s for s in skips)


def test_two_different_lines_of_the_link_stay_strict(project: Path) -> None:
    """TX+ to TX- (a shifted row): both read as outputs, warned as before."""
    path = _wire(project, [("1", "2")])
    hits, _ = _direction(path)
    assert len(hits) == 1 and "2 outputs" in hits[0]


def test_tx_to_tx_without_a_link_keeps_its_warning(project: Path, tmp_path: Path) -> None:
    """The same names typed by hand in a folder without the block diagram: no link, so the
    names are read as directions as before."""
    _wire(project, [("1", "1")])
    alone = tmp_path / "alone"
    alone.mkdir()
    for name in ("W1.yml", "W1.meta.yaml"):
        shutil.copy(project / name, alone / name)
    hits, skips = _direction(alone / "W1.yml")
    assert len(hits) == 1 and "2 outputs" in hits[0]
    assert not any("direction not stated" in s for s in skips)


def test_a_harness_that_builds_no_link_keeps_its_warning(project: Path) -> None:
    def untie(doc: HarnessDoc) -> None:
        doc.meta.harness = replace(doc.meta.harness, implements=())
        for cid in ("OBC", "TRX"):
            doc.meta.connectors[cid] = replace(doc.meta.connector(cid), interface=None)

    path = _wire(project, [("1", "1")], untie)
    hits, _ = _direction(path)
    assert len(hits) == 1 and "2 outputs" in hits[0]


def test_a_library_connector_names_its_pins_as_the_device_does(project: Path) -> None:
    """A connector with a library record (`mates_connector`): its TX+ is the transmit pin of
    the device, so TX+ to TX+ is a real crossing and stays warned."""

    def library(doc: HarnessDoc) -> None:
        doc.meta.connectors["TRX"] = replace(doc.meta.connector("TRX"), mates_connector="J1")

    path = _wire(project, [("1", "1")], library)
    hits, _ = _direction(path)
    assert len(hits) == 1 and "2 outputs" in hits[0]


def test_a_line_name_at_one_end_only_stays_strict(project: Path) -> None:
    """OBC TX+ to a TRX pin renamed DOUT: not one line at both ends, judged from the names."""

    def rename(doc: HarnessDoc) -> None:
        doc.set_signal("TRX", "1", "DOUT")

    path = _wire(project, [("1", "1")], rename)
    hits, _ = _direction(path)
    assert len(hits) == 1 and "2 outputs" in hits[0]
