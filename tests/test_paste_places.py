# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Where a Paste on the System tab lands (visual audit 3, VIS3-01 and VIS3-22):
`hds.block_edit.paste_offset`. Each paste goes where its blocks lie on no block, so a second paste
never stacks exactly on the first one; the Paste after Cut puts the items back at their old places
when those are free. The names are EXAMPLE data."""

from __future__ import annotations

from hds.block_edit import (
    PASTE_STEP,
    PASTE_TRIES,
    cut_links,
    paste_cut,
    paste_offset,
)
from hds.block_edit.base import _overlap
from hds.blocks import Block, Box, Diagram, Subsystem


def _diagram() -> Diagram:
    """OBC in the frame Avionics, linked to a PCDU outside it."""
    d = Diagram(
        "Paste places (EXAMPLE)",
        (Subsystem("Avionics", box=Box(0, 0, 400, 300)),),
        (
            Block("OBC", "flight", ("FM",), "Avionics", box=Box(40, 60, 150, 60)),
            Block("PCDU", "flight", ("FM",), box=Box(600, 60, 150, 60)),
        ),
    )
    d, _ = d.add_interface("OBC", "PCDU", "28 V power", "power")
    return d


def _paste(d: Diagram, part: Diagram, cut=None) -> tuple[Diagram, list[str]]:  # type: ignore[no-untyped-def]
    dx, dy = paste_offset(d, part, cut)
    out, names, _ = paste_cut(d, part, cut, dx, dy)
    return out, names


def _boxes(d: Diagram) -> list[Box]:
    return [b.box for b in d.blocks if b.box is not None]


def test_copy_paste_twice_gives_three_blocks_none_on_another() -> None:
    d = _diagram()
    part = d.part(["PCDU"])
    one, names1 = _paste(d, part)
    two, names2 = _paste(one, part)
    assert names1 == ["PCDU 2"] and names2 == ["PCDU 3"]
    places = [two.block(n).box for n in ("PCDU", "PCDU 2", "PCDU 3")]  # type: ignore[union-attr]
    assert len({(b.x, b.y) for b in places}) == 3  # type: ignore[union-attr]
    for i, a in enumerate(places):
        for b in places[i + 1 :]:
            assert not _overlap(a, b)  # type: ignore[arg-type]


def test_the_first_paste_takes_the_nearest_free_step() -> None:
    d = _diagram()
    # PCDU is 60 high: two steps down and right clear it, and nothing else is there
    assert paste_offset(d, d.part(["PCDU"]), None) == (2 * PASTE_STEP, 2 * PASTE_STEP)


def test_paste_after_cut_goes_back_to_the_old_place() -> None:
    d = _diagram()
    part = d.part(["OBC"])
    after = d.remove("OBC")
    cut = cut_links(d, after, ["OBC"])
    assert paste_offset(after, part, cut) == (0.0, 0.0)
    out, names = _paste(after, part, cut)
    assert names == ["OBC"]
    assert out.block("OBC").box == d.block("OBC").box  # type: ignore[union-attr]
    assert out.block("OBC").subsystem == "Avionics"  # type: ignore[union-attr]
    assert out.interface("IF-1") is not None
    # the second paste of the same items is a copy, and it lies on no block
    again, names2 = _paste(out, part, cut)
    assert names2 == ["OBC 2"]
    copy = again.block("OBC 2").box  # type: ignore[union-attr]
    assert not any(_overlap(copy, b) for b in _boxes(out))  # type: ignore[arg-type]


def test_a_cut_frame_pasted_twice_does_not_stack() -> None:
    d = _diagram()
    part = d.part(["Avionics"])
    after = d.remove("OBC").remove("Avionics")
    cut = cut_links(d, after, ["Avionics"])
    moved, _ = _paste(after, part, cut)
    assert moved.subsystem("Avionics").box == d.subsystem("Avionics").box  # type: ignore[union-attr]
    copy, names = _paste(moved, part, cut)
    assert set(names) == {"Avionics 2", "OBC 2"}
    frame = copy.subsystem("Avionics 2").box  # type: ignore[union-attr]
    assert frame is not None
    assert not _overlap(frame, moved.subsystem("Avionics").box)  # type: ignore[arg-type]
    assert not any(_overlap(frame, b) for b in _boxes(moved))


def test_a_taken_old_place_moves_the_paste_back_on() -> None:
    d = _diagram()
    part = d.part(["OBC"])
    after = d.remove("OBC")
    cut = cut_links(d, after, ["OBC"])
    # a new block now stands where OBC was
    after = after.add_block(Block("TRX", "flight", (), "Avionics", box=Box(40, 60, 150, 60)))
    dx, dy = paste_offset(after, part, cut)
    assert (dx, dy) != (0.0, 0.0)
    out, _ = _paste(after, part, cut)
    obc = out.block("OBC").box  # type: ignore[union-attr]
    assert not _overlap(obc, out.block("TRX").box)  # type: ignore[arg-type]


def test_a_crowded_diagram_puts_the_paste_to_its_right() -> None:
    # a wall of blocks along the diagonal of every step tried
    span = (PASTE_TRIES + 3) * PASTE_STEP
    d = Diagram(
        "Crowded (EXAMPLE)",
        (),
        (Block("BIG", "flight", (), box=Box(0, 0, span, span)),),
    )
    part = Diagram("part", (), (Block("X", "flight", (), box=Box(10, 10, 60, 30)),))
    dx, dy = paste_offset(d, part, None)
    assert dy == 0.0 and 10 + dx >= span
