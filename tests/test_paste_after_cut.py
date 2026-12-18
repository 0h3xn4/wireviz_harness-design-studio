# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Paste after Cut on the System tab is a move (roadmap R87, the rest of HF4-03):
`hds.block_edit.cut_links` and `paste_cut`. The Paste of cut items brings back each cut link
whose blocks are all there, with its own id when that id is free (the harnesses that build it and
its requirement IDs hold), else with the next free id; a link to a block that is gone stays away
and is named. The paste of a copy never takes the id of a link. The names are EXAMPLE data."""

from __future__ import annotations

from dataclasses import replace

from hds.block_edit import PASTE_STEP, CutLinks, LinksBack, cut_links, paste_cut
from hds.blocks import Block, Box, Diagram, Subsystem

STEP = PASTE_STEP


def _diagram() -> Diagram:
    """OBC in the frame Avionics, linked to PCDU (IF-1, with a requirement ID and a bend) and from
    an EGSE (IF-2); a second power link from SAS (IF-3) is the redundant pair of IF-1; and a
    camera with a link to the OBC (IF-4)."""
    d = Diagram(
        "Paste after cut (EXAMPLE)",
        (Subsystem("Avionics", box=Box(0, 0, 400, 300)),),
        (
            Block("OBC", "flight", ("FM",), "Avionics", box=Box(40, 60, 150, 60)),
            Block("PCDU", "flight", ("FM",), box=Box(600, 60, 150, 60)),
            Block("SCOE", "egse", box=Box(600, 300, 150, 60)),
            Block("SAS", "egse", box=Box(900, 300, 150, 60)),
            Block("CAM", "flight", box=Box(40, 400, 150, 60)),
        ),
    )
    d, _ = d.add_interface("OBC", "PCDU", "28 V power", "power")
    d, _ = d.add_interface("SCOE", "OBC", "TM/TC", "data")
    d, _ = d.add_interface("SAS", "PCDU", "28 V power B", "power")
    d, _ = d.add_interface("CAM", "OBC", "image data", "data")
    one = d.interface("IF-1")
    assert one is not None
    d = d.update_interface(replace(one, reqs=("SYS-010",), route=((500.0, 90.0),)))
    return d.mark_redundant("IF-3", "IF-1")


def _cut(d: Diagram, names: list[str]) -> tuple[Diagram, Diagram, CutLinks]:
    """The diagram after the Cut of `names`, the copied part and what the Cut took away."""
    part = d.part(names)
    after = d
    for n in sorted(names, key=lambda x: d.subsystem(x) is not None):
        after = after.remove(n)
    return after, part, cut_links(d, after, names)


def test_paste_after_cut_brings_the_links_back_with_their_ids() -> None:
    d = _diagram()
    after, part, cut = _cut(d, ["OBC"])
    assert [i.id for i in cut.links] == ["IF-1", "IF-2", "IF-4"]
    assert cut.pairs == (("IF-3", "IF-1"),)
    assert after.interface("IF-3").redundant_with is None  # type: ignore[union-attr]
    out, names, back = paste_cut(after, part, cut, STEP, STEP)
    assert names == ["OBC"]
    assert back == LinksBack(("IF-1", "IF-2", "IF-4"), (), (), (("IF-3", "IF-1"),))
    link = out.interface("IF-1")
    assert link is not None
    assert (link.from_block, link.to_block, link.name) == ("OBC", "PCDU", "28 V power")
    assert link.reqs == ("SYS-010",)
    assert link.route == ((500.0, 90.0),)  # the other end did not move: the bend stays
    assert out.redundant_partners("IF-1") == ("IF-3",)
    # the move is a move: the OBC is back in its frame, a little right and down
    obc = out.block("OBC")
    assert obc is not None and obc.subsystem == "Avionics"
    assert obc.box == Box(40 + STEP, 60 + STEP, 150, 60)
    assert {i.id for i in out.interfaces} == {i.id for i in d.interfaces}
    assert not [p for p in out.check() if p.severity == "error"]


def test_a_taken_id_gets_the_next_free_one_and_a_later_id_stays_its_own() -> None:
    d = _diagram()
    after, part, cut = _cut(d, ["OBC"])
    # in the meantime a new link takes IF-1 (and IF-2 stays free)
    taken = replace(after.interface("IF-3"), id="IF-1", name="new")  # type: ignore[type-var]
    after = replace(after, interfaces=(*after.interfaces, taken))
    out, _, back = paste_cut(after, part, cut, STEP, STEP)
    assert back is not None
    assert back.same == ("IF-2", "IF-4")
    assert back.renumbered == (("IF-1", "IF-5"),)
    assert out.interface("IF-5").from_block == "OBC"  # type: ignore[union-attr]
    assert out.interface("IF-1").name == "new"  # type: ignore[union-attr]
    # the pair partner of the old IF-1 is IF-3: it pairs with the renumbered link
    assert out.redundant_partners("IF-5") == ("IF-3",)


def test_a_link_to_a_block_that_is_gone_stays_away_and_is_named() -> None:
    d = _diagram()
    after, part, cut = _cut(d, ["OBC"])
    after = after.remove("SCOE")
    out, _, back = paste_cut(after, part, cut, STEP, STEP)
    assert back is not None
    assert back.gone == (("IF-2", "SCOE"),)
    assert back.same == ("IF-1", "IF-4")
    assert out.interface("IF-2") is None


def test_links_between_cut_blocks_move_with_them() -> None:
    d = _diagram()
    after, part, cut = _cut(d, ["OBC", "CAM"])
    out, names, back = paste_cut(after, part, cut, STEP, STEP)
    assert sorted(names) == ["CAM", "OBC"]
    assert back is not None and back.same == ("IF-1", "IF-2", "IF-4")
    cam = out.interface("IF-4")
    assert cam is not None and (cam.from_block, cam.to_block) == ("CAM", "OBC")


def test_a_cut_frame_goes_back_with_what_it_holds() -> None:
    d = _diagram()
    after, part, cut = _cut(d, ["Avionics", "OBC"])
    assert set(cut.names) == {"Avionics", "OBC"}
    out, _, back = paste_cut(after, part, cut, STEP, STEP)
    assert back is not None and back.same == ("IF-1", "IF-2", "IF-4")
    assert out.block("OBC").subsystem == "Avionics"  # type: ignore[union-attr]


def test_the_paste_of_a_copy_takes_no_link_id() -> None:
    d = _diagram()
    # a Copy: no record of a Cut, the links to blocks outside stay away and nothing is renamed
    out, names, back = paste_cut(d, d.part(["OBC"]), None, STEP, STEP)
    assert back is None and names == ["OBC 2"]
    assert len(out.interfaces) == len(d.interfaces)
    # after Undo of the Cut the names are taken again: the second Paste is a copy too
    _, part, cut = _cut(d, ["OBC"])
    out, names, back = paste_cut(d, part, cut, STEP, STEP)
    assert back is None and names == ["OBC 2"]
    assert len(out.interfaces) == len(d.interfaces)


def test_a_second_paste_after_one_cut_is_a_copy() -> None:
    d = _diagram()
    after, part, cut = _cut(d, ["OBC"])
    first, _, _ = paste_cut(after, part, cut, STEP, STEP)
    second, names, back = paste_cut(first, part, cut, STEP, STEP)
    assert back is None and names == ["OBC 2"]
    assert len(second.interfaces) == len(d.interfaces)


def test_a_folded_frame_takes_no_pasted_block() -> None:
    d = _diagram()
    after, part, cut = _cut(d, ["OBC"])
    avionics = after.subsystem("Avionics")
    assert avionics is not None
    after = replace(after, subsystems=(replace(avionics, folded=True),))
    out, _, back = paste_cut(after, part, cut, STEP, STEP)
    assert back is not None
    assert out.block("OBC").subsystem is None  # type: ignore[union-attr]
