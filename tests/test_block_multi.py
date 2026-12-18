# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""One change on several items of the block diagram (roadmap R69, `hds.block_edit.edit_many`):
each item that the change fits gets it in one new diagram, an item that has it already is in
neither list, an item that it does not fit is named and left as it is. EXAMPLE data only."""

from __future__ import annotations

import pytest

from hds import block_edit
from hds.blocks import Block, BlocksError, Diagram, Interface, Subsystem

D = Diagram(
    subsystems=(Subsystem("Avionics"),),
    blocks=(
        Block("OBC", "flight", ("FM",), subsystem="Avionics", reqs=("REQ-1",)),
        Block("PCDU", "flight", ("EM",), notes="Main bus"),
        Block("CCS", "egse"),
    ),
    interfaces=(Interface("IF-1", "OBC", "PCDU", "Power", "power", reqs=("REQ-1",)),),
)
BLOCKS = [("block", "OBC"), ("block", "PCDU"), ("block", "CCS")]


def test_a_model_goes_to_each_block_that_can_have_models() -> None:
    out = block_edit.edit_many(D, BLOCKS, block_edit.set_model("FM", True))
    assert out.changed == ("PCDU",) and out.skipped == ("CCS",)
    assert out.diagram.block("PCDU").models == ("FM", "EM")  # type: ignore[union-attr]  # list order
    assert out.diagram.block("CCS").models == ()  # type: ignore[union-attr]
    off = block_edit.edit_many(out.diagram, BLOCKS, block_edit.set_model("FM", False))
    assert off.changed == ("OBC", "PCDU") and off.skipped == ()
    assert D.block("OBC").models == ("FM",)  # type: ignore[union-attr]  # the model is immutable


def test_type_subsystem_notes_and_fields() -> None:
    out = block_edit.edit_many(D, BLOCKS[:2], block_edit.set_type("egse"))
    assert out.diagram.block("OBC").type == "egse"  # type: ignore[union-attr]
    assert out.diagram.block("OBC").models == ()  # type: ignore[union-attr]  # no models
    out = block_edit.edit_many(D, BLOCKS, block_edit.set_subsystem("Avionics"))
    assert out.changed == ("PCDU", "CCS")
    with pytest.raises(BlocksError):
        block_edit.edit_many(D, BLOCKS, block_edit.set_subsystem("Nowhere"))
    items = [*BLOCKS, ("interface", "IF-1"), ("subsystem", "Avionics")]
    out = block_edit.edit_many(D, items, block_edit.set_notes("EXAMPLE"))
    assert len(out.changed) == 5
    out = block_edit.edit_many(D, items, block_edit.set_field("Power", 5.0))
    assert out.skipped == ("Avionics",)
    assert dict(out.diagram.interface("IF-1").fields) == {"Power": 5.0}  # type: ignore[union-attr]
    out = block_edit.edit_many(D, [("interface", "IF-1")], block_edit.set_type("data"))
    assert out.diagram.interface("IF-1").type == "data"  # type: ignore[union-attr]


def test_requirement_ids_are_added_or_taken_away() -> None:
    items = [("block", "OBC"), ("block", "PCDU"), ("interface", "IF-1"), ("subsystem", "Avionics")]
    out = block_edit.edit_many(D, items, block_edit.set_req("REQ-1", True))
    assert out.changed == ("PCDU",) and out.skipped == ("Avionics",)
    out = block_edit.edit_many(out.diagram, items, block_edit.set_req("REQ-1", False))
    assert out.changed == ("OBC", "PCDU", "IF-1")
    with pytest.raises(BlocksError):
        block_edit.edit_many(D, [("block", "Nope")], block_edit.set_notes(None))
