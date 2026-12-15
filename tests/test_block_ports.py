# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The ports of the blocks (`hds.block_ports`): derived from the library device of each block
and from the box connectors that built harnesses mate; nothing is stored in the block diagram.
The devices and values are EXAMPLE data."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
import yaml

from hds.block_ports import block_ports, fitting, port_of, ports_of_link
from hds.block_verify import verify
from hds.blocks import Diagram, dump_blocks
from hds.connection_list import load_views
from hds.library import import_device, load_library

ROOT = Path(__file__).resolve().parents[1]
TABLE = ROOT / "tests" / "fixtures" / "devices" / "obc_example.csv"
PROJECT = ROOT / "tests" / "fixtures" / "project"

PLAN = """\
format: 1
blocks:
  OBC: {type: flight, models: [FM, EM]}
  Payload: {type: flight, models: [FM]}
  PCDU: {type: flight, models: [FM, EM]}
interfaces:
- {id: IF-1, from: OBC, to: Payload, name: uart1_(example), type: data}
- {id: IF-2, from: Payload, to: OBC, name: CAN (EXAMPLE), type: data}
- {id: IF-3, from: OBC, to: PCDU, name: 28 V power, type: power}
"""


@pytest.fixture
def library(tmp_path: Path) -> Path:
    folder = tmp_path / "lib"
    import_device(TABLE, folder, "OBC")
    return folder


def _diagram(text: str = PLAN) -> Diagram:
    return Diagram.from_dict(yaml.safe_load(text))


def test_a_block_without_device_or_harness_has_no_ports() -> None:
    assert block_ports(_diagram()) == {}


def test_the_ports_are_the_connectors_of_the_library_device(library: Path) -> None:
    d = _diagram()
    ports = block_ports(d, load_library(library))
    assert list(ports) == ["OBC"]  # Payload and PCDU have no device
    obc = ports["OBC"]
    assert [p.connector for p in obc] == ["J1", "J101", "J102"]
    j1, j101, j102 = obc
    assert j1.interface == "Interdeck (EXAMPLE)" and j1.free  # no link of that name
    # the same name without case, spaces, - and _ (as blocks verify compares them)
    assert j101.links == ("IF-1",) and not j101.built and j101.device
    assert j102.links == ("IF-2",)
    assert port_of(ports, "OBC", "J102") is j102 and port_of(ports, "OBC", "J9") is None
    assert ports_of_link(ports, d.interface("IF-1")) == ((j101,), ())  # type: ignore[arg-type]


def test_the_diagram_file_holds_no_port(library: Path) -> None:
    d = _diagram()
    before = dump_blocks(d)
    block_ports(d, load_library(library))
    assert dump_blocks(d) == before and "J101" not in before


def test_built_harnesses_add_their_box_connectors(tmp_path: Path) -> None:
    folder = tmp_path / "project"
    shutil.copytree(PROJECT, folder)
    meta = folder / "W001.meta.yaml"
    meta.write_text("harness: {kind: FM}\n" + meta.read_text("utf-8"), "utf-8")
    d = _diagram(
        "format: 1\nblocks:\n  OBC: {type: flight, models: [FM]}\n"
        "  PCDU: {type: flight, models: [FM]}\n"
        "interfaces:\n- {id: IF-1, from: OBC, to: PCDU, name: 28 V power, type: power}\n"
    )
    v = verify(d, load_views(folder))
    ports = block_ports(d, None, v, "FM")
    obc = port_of(ports, "OBC", "J5")
    pcdu = port_of(ports, "PCDU", "J1")
    assert obc is not None and pcdu is not None
    assert obc.built == ("IF-1",) and obc.harnesses == ("W001.yml",) and not obc.device
    assert pcdu.links == ("IF-1",)
    # another model: nothing built, so no port from a harness
    assert block_ports(d, None, v, "EM") == {}


def test_fitting_ports_have_the_same_interface_name(tmp_path: Path, library: Path) -> None:
    import_device(TABLE, library, "Payload")  # the same connectors, for the example
    ports = block_ports(_diagram(), load_library(library))
    pairs = fitting(ports, "OBC", "Payload", "J101")
    assert [(p.connector, q.connector) for p, q in pairs if p and q] == [("J101", "J101")]
    every = fitting(ports, "OBC", "Payload")
    assert [(p.connector, q.connector) for p, q in every if p and q] == [
        ("J1", "J1"),
        ("J101", "J101"),
        ("J102", "J102"),
    ]
    # no port fits: the pair holds None, a link never needs ports
    assert fitting(ports, "OBC", "PCDU", "J1") == [(port_of(ports, "OBC", "J1"), None)]
    assert fitting(ports, "PCDU", "OBC") == [(None, None)]
