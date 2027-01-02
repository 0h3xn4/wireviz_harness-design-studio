# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""A new harness of a link without a library device (V645-B-01, V645-B-03): each connector to
fill in gets one pin for each line of the link type (or the pins typed in New harness…), and
the from-block stands at the near end, the to-block at the far end, so that the Harness tab
shows them left and right before the first wire. The harness stays pure WireViz (rule 3).
`room_below` makes room under a block that grows (V645-B-02). The devices and values are
EXAMPLE data."""

from __future__ import annotations

from pathlib import Path

import pytest

from hds.block_harness import (
    EndChoice,
    NewHarnessError,
    end_pins,
    end_side,
    interfaces_of,
    make_harnesses,
    new_harness,
    pins_text,
)
from hds.blocks import blocks_path, load_blocks, project_types
from hds.gui.harness_arrange import ROW_GAP, DocumentSides, columns, room_below
from hds.harness_sides import harness_sides
from wireviz import wireviz

ROOT = Path(__file__).resolve().parents[1]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture(scope="module")
def diagram():  # type: ignore[no-untyped-def]
    return load_blocks(blocks_path(FLATSAT), project_types(FLATSAT / "config"))


def test_a_connector_to_fill_in_has_one_pin_per_line_of_the_link_type(diagram) -> None:  # type: ignore[no-untyped-def]
    """V645-B-01: IF-8 (RS422: TX+, TX-, RX+, RX-, GND) without a library: 5 pins at each end,
    not the one pin on which every signal, pasted wire and Connect pins was refused."""
    doc = new_harness(diagram, ["IF-8"], "FM")
    assert list(doc.connectors) == ["OBC", "TRX"]
    assert doc.pins("OBC") == ["1", "2", "3", "4", "5"]
    assert doc.pins("TRX") == ["1", "2", "3", "4", "5"]
    assert doc.meta.connectors["OBC"].interface == "RS422 TM/TC"


def test_a_type_without_lines_gives_one_pin_and_typed_pins_win(diagram) -> None:  # type: ignore[no-untyped-def]
    doc = new_harness(diagram, ["IF-10"], "FM")  # SpaceWire: no lines in the types
    assert doc.pins("OBC") == ["1"] and doc.pins("CAMERA") == ["1"]
    ends = [EndChoice("OBC", pins="1-9"), EndChoice("CAMERA", pins="A, B, GND")]
    doc = new_harness(diagram, ["IF-10"], "FM", ends)
    assert doc.pins("OBC") == [str(n) for n in range(1, 10)]
    assert doc.pins("CAMERA") == ["A", "B", "GND"]
    with pytest.raises(NewHarnessError, match="CAMERA"):  # refused as Add connector refuses
        new_harness(diagram, ["IF-10"], "FM", [EndChoice("OBC"), EndChoice("CAMERA", pins="1-")])


def test_the_lines_of_several_links_at_one_block_add_up(diagram) -> None:  # type: ignore[no-untyped-def]
    chosen = interfaces_of(diagram, ["IF-6", "IF-8"])  # OBC: CAN (3 lines) and RS422 (5)
    assert end_pins(diagram, chosen, "OBC") == 8
    assert end_pins(diagram, chosen, "PCDU") == 3
    assert pins_text(1) == "1" and pins_text(8) == "1-8"
    doc = new_harness(diagram, ["IF-6", "IF-8"], "FM")
    assert len(doc.pins("OBC")) == 8 and len(doc.pins("PCDU")) == 3


def test_the_from_block_is_near_and_the_to_block_far(diagram) -> None:  # type: ignore[no-untyped-def]
    """V645-B-03: before, both ends had no side, so the Harness tab stood them in one column
    and the first wires looped round and crossed a block head."""
    doc = new_harness(diagram, ["IF-8"], "FM")
    assert doc.meta.connectors["OBC"].plan_side == "near"
    assert doc.meta.connectors["TRX"].plan_side == "far"
    left, middle, right = columns(DocumentSides(doc))
    assert (left, middle, right) == (["OBC"], [], ["TRX"])
    # PCDU starts IF-7 and ends IF-6: no side, its wires decide
    chosen = interfaces_of(diagram, ["IF-6", "IF-7"])
    assert end_side(chosen, "PCDU") is None
    assert end_side(chosen, "OBC") == "near" and end_side(chosen, "ADCS") == "far"


def test_a_new_link_harness_is_pure_wireviz_and_wired_keeps_its_ends(
    diagram,  # type: ignore[no-untyped-def]
    tmp_path: Path,
) -> None:
    """Rule 3: the .yml parses with upstream WireViz; the sides are sidecar data. Once wired,
    IF-5 (PCDU to CAMERA) keeps PCDU near, although CAMERA comes first by name (the end that
    the wiring alone gave near before)."""
    from hds.adapter import load_harness
    from hds.block_harness import BatchRow
    from hds.yaml_writer import HarnessDoc

    made = make_harnesses(diagram, tmp_path, [BatchRow("IF-5", "", "W1", "FM")], None)
    yml = tmp_path / "W1.yml"
    assert [m.path.name for m in made] == ["W1.yml"]
    doc = HarnessDoc.load(yml)
    assert doc.meta.connectors["PCDU"].plan_side == "near"
    assert doc.meta.connectors["CAMERA"].plan_side == "far"
    assert "plan_side" not in yml.read_text(encoding="utf-8")
    doc.add_wire(("CAMERA", "1"), ("PCDU", "1"))  # drawn from the far end
    doc.save(yml)
    wireviz.parse(yml, return_types="harness")  # upstream WireViz reads it as it is
    sides = harness_sides(load_harness(yml))
    assert sides.near == ("PCDU",) and sides.far == ("CAMERA",) and not sides.conflicts


def test_room_below_moves_the_block_under_a_grown_block() -> None:
    """V645-B-02: CAM (y 0, 4 rows) over DREC 30 px below; two more rows (40 px) push DREC
    down by 40, and the block under DREC with it; a block beside the column stays."""
    rects = {
        "CAM": (0.0, 0.0, 150.0, 100.0),
        "DREC": (0.0, 130.0, 150.0, 100.0),
        "LOW": (20.0, 260.0, 100.0, 60.0),
        "FAR": (500.0, 130.0, 150.0, 100.0),
    }
    assert room_below(rects, {"CAM": 40.0}) == {"DREC": 170.0, "LOW": 300.0}
    # far enough below: nothing moves
    assert room_below(rects | {"DREC": (0.0, 400.0, 150.0, 100.0)}, {"CAM": 40.0}) == {}
    # a block nearer than ROW_GAP keeps its smaller distance
    near = rects | {"DREC": (0.0, 110.0, 150.0, 100.0)}
    assert room_below(near, {"CAM": 20.0})["DREC"] == 130.0
    # two grown blocks in one column: the lower one moves and grows, and pushes the next
    both = room_below(rects, {"CAM": 20.0, "DREC": 20.0})
    assert both == {"DREC": 150.0, "LOW": 300.0}
    assert room_below(rects, {"CAM": 0.0}) == {} and ROW_GAP == 30.0


def test_the_pins_to_fill_in_are_named_after_the_lines(diagram) -> None:  # type: ignore[no-untyped-def]
    """Burki's yes (2027-01-02): the pins of a connector to fill in get the line names as
    signals (WireViz pinlabels), link after link at a block with several links."""
    doc = new_harness(diagram, ["IF-8"], "FM")
    lines = {"1": "TX+", "2": "TX-", "3": "RX+", "4": "RX-", "5": "GND"}
    assert doc.signals("OBC") == lines and doc.signals("TRX") == lines
    assert doc.connectors["OBC"]["pinlabels"] == ["TX+", "TX-", "RX+", "RX-", "GND"]
    doc = new_harness(diagram, ["IF-6", "IF-8"], "FM")
    assert list(doc.signals("OBC").values()) == [
        "CAN_H", "CAN_L", "GND", "TX+", "TX-", "RX+", "RX-", "GND"
    ]  # fmt: skip
    assert new_harness(diagram, ["IF-10"], "FM").signals("OBC") == {}  # no lines, no names


def test_typed_pins_get_the_lines_that_match(diagram) -> None:  # type: ignore[no-untyped-def]
    """More pins than lines: the rest stay unnamed; fewer: the first lines; a pin typed as a
    line keeps that line and the others go in order."""
    ends = [EndChoice("OBC", pins="1-8"), EndChoice("TRX", pins="1-3")]
    doc = new_harness(diagram, ["IF-8"], "FM", ends)
    assert doc.signals("OBC") == {"1": "TX+", "2": "TX-", "3": "RX+", "4": "RX-", "5": "GND"}
    assert doc.signals("TRX") == {"1": "TX+", "2": "TX-", "3": "RX+"}
    ends = [EndChoice("OBC", pins="GND, A, B"), EndChoice("TRX")]
    doc = new_harness(diagram, ["IF-8"], "FM", ends)
    assert doc.signals("OBC") == {"GND": "GND", "A": "TX+", "B": "TX-"}


def test_a_library_device_keeps_its_own_pin_names(diagram) -> None:  # type: ignore[no-untyped-def]
    """The names of a library device win: its connectors get the same signals as with types
    that list no lines."""
    from hds.block_harness import default_ends, project_library

    library = project_library(FLATSAT, FLATSAT / "config")
    plain = load_blocks(blocks_path(FLATSAT), project_types(None))  # the shipped types: no lines
    doc = new_harness(diagram, ["IF-8"], "FM", default_ends(diagram, ["IF-8"], library), library)
    same = new_harness(plain, ["IF-8"], "FM", default_ends(plain, ["IF-8"], library), library)
    from_library = [c for c, m in doc.meta.connectors.items() if m.mates_connector]
    assert from_library
    for cid in from_library:
        assert doc.connectors[cid].get("pinlabels") == same.connectors[cid].get("pinlabels")
