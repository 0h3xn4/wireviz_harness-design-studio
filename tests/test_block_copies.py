# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Redundant copies of a block (roadmap R38, 5.3 REQ-EDIT-03 "redundancy as a number of devices
(ID-R, ID-3 ...)"): `hds.block_edit.copy_names` and `add_copies`. The copies are plain blocks of
the same type, models, subsystem and library device, each with the links of the block that the
person keeps ticked; nothing in the file says they are copies. The names come from two patterns
that the person can change; the defaults follow 5.3 (`{name}-R`, then `{name}-{n}`). The names
are EXAMPLE data."""

from __future__ import annotations

from dataclasses import replace

import pytest

from hds.block_edit import (
    FIRST_COPY,
    MAX_COPIES,
    NEXT_COPY,
    add_copies,
    copy_names,
)
from hds.blocks import Block, BlocksError, Box, Diagram, Subsystem, dump_blocks


def _diagram() -> Diagram:
    """OBC in the frame Avionics with two links (to PCDU and from an EGSE), and a reaction
    wheel with no link. The OBC names a library device and requirement IDs."""
    d = Diagram(
        "Copies (EXAMPLE)",
        (Subsystem("Avionics", box=Box(0, 0, 400, 300)),),
        (
            Block(
                "OBC",
                "flight",
                ("FM", "EM"),
                "Avionics",
                library="OBC-EXAMPLE",
                notes="nominal unit",
                box=Box(40, 60, 150, 60),
                reqs=("SYS-001",),
            ),
            Block("PCDU", "flight", ("FM",), box=Box(600, 60, 150, 60)),
            Block("SCOE", "egse", box=Box(600, 300, 150, 60)),
            Block("RW", "flight", ("FM",), box=Box(900, 60, 150, 60)),
        ),
    )
    d, _ = d.add_interface("OBC", "PCDU", "28 V power", "power")
    d, _ = d.add_interface("SCOE", "OBC", "TM/TC", "data")
    return d


def test_the_names_follow_the_5_3_convention_and_the_patterns_can_be_changed() -> None:
    d = _diagram()
    assert (FIRST_COPY, NEXT_COPY) == ("{name}-R", "{name}-{n}")
    assert copy_names(d, "OBC", 1) == ["OBC-R"]
    assert copy_names(d, "OBC", 3) == ["OBC-R", "OBC-3", "OBC-4"]
    # never a fixed list: any pattern with {name} and {n} (n counts the devices: the copy is 2)
    assert copy_names(d, "RW", 3, "{name} B", "{name} {n}") == ["RW B", "RW 3", "RW 4"]
    assert copy_names(d, "RW", 2, "{name}-{n}", "{name}-{n}") == ["RW-2", "RW-3"]
    assert copy_names(d, "RW", 2, "Wheel {n}", "Wheel {n}") == ["Wheel 2", "Wheel 3"]
    assert MAX_COPIES == 9 and len(copy_names(d, "RW", MAX_COPIES)) == MAX_COPIES


@pytest.mark.parametrize(
    ("count", "first", "following", "error"),
    [
        (0, FIRST_COPY, NEXT_COPY, "1 to 9"),
        (10, FIRST_COPY, NEXT_COPY, "1 to 9"),
        (1, "{name}-{x}", NEXT_COPY, r"\{name\} and \{n\}"),
        (1, "{name", NEXT_COPY, r"\{name\} and \{n\}"),
        (1, "", NEXT_COPY, "give a name"),
        (3, FIRST_COPY, "{name}-B", "OBC-B is given twice"),
        (2, "{name}-3", NEXT_COPY, "OBC-3 is given twice"),
        (1, "PCDU", NEXT_COPY, "PCDU: the diagram already has"),
        (1, "{name}", NEXT_COPY, "OBC: the diagram already has"),
    ],
)
def test_a_name_that_cannot_be_used_is_refused_with_the_reason(
    count: int, first: str, following: str, error: str
) -> None:
    with pytest.raises(BlocksError, match=error):
        copy_names(_diagram(), "OBC", count, first, following)


def test_only_a_block_has_copies() -> None:
    with pytest.raises(BlocksError, match="Avionics: the diagram has no block"):
        copy_names(_diagram(), "Avionics", 1)
    with pytest.raises(BlocksError, match="Nobody"):
        add_copies(_diagram(), "Nobody", ["Nobody-R"])


def test_a_copy_is_a_plain_block_of_the_same_type_models_frame_and_device() -> None:
    d = _diagram()
    out, names, ids = add_copies(d, "OBC", ["OBC-R", "OBC-3"])
    assert names == ["OBC-R", "OBC-3"]
    obc = d.block("OBC")
    assert obc is not None and obc.box is not None
    for name in names:
        copy = out.block(name)
        assert copy is not None and copy.box is not None
        assert (copy.type, copy.models, copy.subsystem, copy.library) == (
            "flight",
            ("FM", "EM"),
            "Avionics",
            "OBC-EXAMPLE",
        )
        # the notes and the requirement IDs belong to the block, not to its copies
        assert copy.notes is None and copy.reqs == ()
        assert (copy.box.width, copy.box.height) == (obc.box.width, obc.box.height)
    # the copies stand below the block, one under the other, on no other block
    boxes = [b.box for b in out.blocks if b.box is not None]
    for i, a in enumerate(boxes):
        for b in boxes[i + 1 :]:
            assert (
                a.x + a.width <= b.x
                or b.x + b.width <= a.x
                or a.y + a.height <= b.y
                or b.y + b.height <= a.y
            ), (a, b)
    r, three = out.block("OBC-R"), out.block("OBC-3")
    assert r is not None and three is not None and r.box and three.box
    assert r.box.x == three.box.x == obc.box.x and obc.box.y < r.box.y < three.box.y
    # the frame grew round them
    frame = out.subsystem("Avionics")
    assert frame is not None and frame.box is not None
    assert frame.box.y + frame.box.height >= three.box.y + three.box.height
    # nothing marks them as copies: the file holds plain blocks
    assert "OBC-R:" in dump_blocks(out) and "redundant" not in dump_blocks(out)
    assert ids == ["IF-3", "IF-4", "IF-5", "IF-6"]


def test_each_copy_gets_the_ticked_links_of_the_block_in_their_direction() -> None:
    d = _diagram()
    out, names, ids = add_copies(d, "OBC", ["OBC-R"])
    assert ids == ["IF-3", "IF-4"]
    power, tmtc = out.interface("IF-3"), out.interface("IF-4")
    assert power is not None and tmtc is not None
    assert (power.ends, power.name, power.type) == (("OBC-R", "PCDU"), "28 V power", "power")
    assert (tmtc.ends, tmtc.name, tmtc.type) == (("SCOE", "OBC-R"), "TM/TC", "data")
    # only the ticked links (a cross-strapped link is drawn by hand)
    out2, _n, ids2 = add_copies(d, "OBC", ["OBC-R", "OBC-3"], links=["IF-2"])
    assert ids2 == ["IF-3", "IF-4"]
    assert [out2.interface(i).ends for i in ids2] == [("SCOE", "OBC-R"), ("SCOE", "OBC-3")]  # type: ignore[union-attr]
    out3, _n, ids3 = add_copies(d, "OBC", ["OBC-R"], links=[])
    assert ids3 == [] and out3.interfaces == d.interfaces
    # a link that is not one of the block's is refused
    with pytest.raises(BlocksError, match="IF-9"):
        add_copies(d, "OBC", ["OBC-R"], links=["IF-9"])
    with pytest.raises(BlocksError, match="IF-1: not a link of RW"):
        add_copies(d, "RW", ["RW-R"], links=["IF-1"])


def test_the_copies_are_one_change_and_leave_the_rest_of_the_diagram_alone() -> None:
    d = _diagram()
    out, names, ids = add_copies(d, "OBC", ["OBC-R"])
    kept = replace(
        out,
        blocks=tuple(b for b in out.blocks if b.name not in names),
        interfaces=tuple(i for i in out.interfaces if i.id not in ids),
        subsystems=d.subsystems,
    )
    assert kept == d
    # a taken or doubled name is refused, nothing half done
    with pytest.raises(BlocksError, match="PCDU"):
        add_copies(d, "OBC", ["OBC-R", "PCDU"])
    with pytest.raises(BlocksError, match="twice"):
        add_copies(d, "OBC", ["OBC-R", "OBC-R"])


def test_a_block_without_a_place_gets_copies_without_a_place() -> None:
    d = Diagram(None, (), (Block("OBC", "flight", ("FM",)), Block("PCDU", "flight", ("FM",))))
    d, _ = d.add_interface("OBC", "PCDU", None, "power")
    out, names, ids = add_copies(d, "OBC", ["OBC-R"])
    assert out.block("OBC-R") == Block("OBC-R", "flight", ("FM",))
    assert out.interface(ids[0]).ends == ("OBC-R", "PCDU")  # type: ignore[union-attr]


def test_a_copy_lands_in_no_other_frame_and_its_frame_grows_into_nothing() -> None:
    """A frame with a frame right below it (as AOCS above Avionics in the flatsat example): the
    copies go next to the block where their frame can grow without running into the other
    frame, never into the other frame."""
    d = Diagram(
        None,
        (
            Subsystem("AOCS", box=Box(0, 0, 600, 170)),
            Subsystem("Avionics", box=Box(0, 300, 600, 170)),
        ),
        (
            Block("ADCS", "flight", ("FM",), "AOCS", box=Box(30, 70, 150, 70)),
            Block("TRX", "flight", ("FM",), "Avionics", box=Box(30, 360, 150, 70)),
        ),
    )
    out, names, _ids = add_copies(d, "ADCS", ["ADCS-R", "ADCS-3", "ADCS-4"])
    avionics = out.subsystem("Avionics")
    aocs = out.subsystem("AOCS")
    assert avionics is not None and avionics.box is not None and avionics == d.subsystem("Avionics")
    assert aocs is not None and aocs.box is not None
    assert aocs.box.y + aocs.box.height <= avionics.box.y  # the frames still do not overlap
    for name in names:
        copy = out.block(name)
        assert copy is not None and copy.box is not None and copy.subsystem == "AOCS"
        b = copy.box
        assert b.y + b.height <= avionics.box.y, name  # not in the other frame


def test_a_second_add_copies_goes_on_counting_instead_of_refusing() -> None:
    """HF2-24: OBC-R is there, so the default names of the next copies are OBC-3, OBC-4 (the 5.3
    count of the devices goes on); a name the person wrote as it is stays refused."""
    d, _made, _ids = add_copies(_diagram(), "OBC", ["OBC-R"], [])
    assert copy_names(d, "OBC", 1) == ["OBC-3"]
    assert copy_names(d, "OBC", 2) == ["OBC-3", "OBC-4"]
    d, _made, _ids = add_copies(d, "OBC", ["OBC-3"], [])
    assert copy_names(d, "OBC", 1) == ["OBC-4"]
    with pytest.raises(BlocksError, match="OBC-R: the diagram already has"):
        copy_names(d, "OBC", 1, "OBC-R", "{name} B")
