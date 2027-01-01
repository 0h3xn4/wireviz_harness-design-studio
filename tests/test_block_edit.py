# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The edits of the block diagram editor (roadmap R25, `hds.block_edit` and the canvas edits of
`hds.blocks.Diagram`): every item gets a place, a dropped block goes into the frame under it, a
frame moves with what it holds and grows round it, resize, align, copy and paste. Each edit
returns a new diagram; the file of an edited diagram reads back the same, and the drawing of
`blocks export` is drawn from its places."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from hds import block_edit
from hds.block_edit import (
    GRID,
    MIN_H,
    MIN_W,
    add_block,
    add_linked_block,
    add_subsystem,
    align,
    bounds,
    drop,
    fit_frames,
    frame_at,
    placed,
    resize,
    snap,
)
from hds.block_outputs import FRAME_HEAD, FRAME_PAD, drawing, item_key, svg
from hds.blocks import (
    FILE_NAME,
    Block,
    BlocksError,
    Box,
    Diagram,
    Subsystem,
    dump_blocks,
    load_blocks,
    save_blocks,
)

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "src" / "hds" / "examples" / FILE_NAME


def _diagram() -> Diagram:
    """Two frames (Avionics inside Spacecraft) and three blocks with places, and a link."""
    d = Diagram(
        "Test",
        (
            Subsystem("Spacecraft", box=Box(0, 0, 600, 400)),
            Subsystem("Avionics", "Spacecraft", box=Box(20, 30, 300, 200)),
        ),
        (
            Block("OBC", "flight", ("FM", "EM"), "Avionics", box=Box(40, 60, 150, 60)),
            Block("PCDU", "flight", ("FM",), "Spacecraft", box=Box(400, 60, 150, 60)),
            Block("PSU", "egse", box=Box(800, 60, 150, 60)),
        ),
    )
    d, _ = d.add_interface("OBC", "PCDU", "28 V power", "power")
    d, _ = d.add_interface("PSU", "PCDU", "Bench power", "power")
    return d


def test_placed_gives_every_item_the_place_of_the_drawing() -> None:
    d = load_blocks(EXAMPLE)
    assert not d.has_layout()
    p = placed(d)
    assert p.has_layout()
    # the frames hold what they hold
    for s in p.subsystems:
        assert s.box is not None
        for kid in p.children(s.name):
            assert kid.box is not None
            assert kid.box.x >= s.box.x and kid.box.x + kid.box.width <= s.box.x + s.box.width
            assert kid.box.y >= s.box.y and kid.box.y + kid.box.height <= s.box.y + s.box.height
    # the drawing of the placed diagram is the drawing of the file before: nothing moved
    assert svg(p) == svg(d)
    assert placed(p) is p and placed(Diagram()) == Diagram()


def test_a_dropped_block_goes_into_the_frame_under_its_centre() -> None:
    d = _diagram()
    # PCDU (in Spacecraft) into Avionics
    out = drop(d, ["PCDU"], -300, 100)
    pcdu = out.block("PCDU")
    assert pcdu is not None and pcdu.subsystem == "Avionics"
    assert pcdu.box == Box(100, 160, 150, 60)
    # out of every frame: at the top
    out = drop(d, ["OBC"], 1000, 0)
    assert out.block("OBC") is not None and out.block("OBC").subsystem is None  # type: ignore[union-attr]
    # the old diagram is unchanged (undo keeps it)
    assert d.block("PCDU").subsystem == "Spacecraft"  # type: ignore[union-attr]


def test_a_frame_moves_with_all_it_holds_and_its_routes() -> None:
    d = _diagram()
    d = d.update_interface(replace(d.interfaces[0], route=((300.0, 100.0),)))
    out = drop(d, ["Spacecraft"], 100, 50)
    for name in ("Spacecraft", "Avionics", "OBC", "PCDU"):
        old = d.block(name) or d.subsystem(name)
        new = out.block(name) or out.subsystem(name)
        assert old is not None and new is not None and old.box and new.box
        assert (new.box.x - old.box.x, new.box.y - old.box.y) == (100, 50)
    assert out.block("PSU").box == d.block("PSU").box  # type: ignore[union-attr]
    assert out.interfaces[0].route == ((400.0, 150.0),)  # both ends moved
    assert out.subsystem("Spacecraft").parent is None  # type: ignore[union-attr]
    # a move is snapped to the grid
    assert drop(d, ["PSU"], 13, 26).block("PSU").box == Box(810, 90, 150, 60)  # type: ignore[union-attr]


def test_frames_grow_round_what_they_hold_and_never_shrink() -> None:
    d = _diagram()
    out = drop(d, ["OBC"], 0, 300)  # below Avionics, still in Spacecraft
    obc = out.block("OBC")
    assert obc is not None and obc.subsystem == "Spacecraft" and obc.box is not None
    out = drop(d, ["OBC"], 0, 140)  # half out of Avionics, centre still in it
    obc, avionics = out.block("OBC"), out.subsystem("Avionics")
    assert obc and avionics and obc.box and avionics.box and obc.subsystem == "Avionics"
    assert avionics.box.y + avionics.box.height == obc.box.y + obc.box.height + FRAME_PAD
    spacecraft = out.subsystem("Spacecraft")
    assert spacecraft and spacecraft.box
    assert spacecraft.box.y + spacecraft.box.height >= avionics.box.y + avionics.box.height
    assert fit_frames(out) == out
    small = d.with_boxes({"Avionics": Box(20, 30, 10, 10)})
    grown = fit_frames(small).subsystem("Avionics")
    assert grown and grown.box
    # its top left corner stays; it grows to the right and down round OBC
    assert grown.box == Box(20, 30, 40 + 150 + FRAME_PAD - 20, 60 + 60 + FRAME_PAD - 30)


def test_resize_snaps_and_keeps_the_smallest_size() -> None:
    d = _diagram()
    out = resize(d, "PSU", Box(800, 60, 203, 77))
    assert out.block("PSU").box == Box(800, 60, 200, 80)  # type: ignore[union-attr]
    out = resize(d, "PSU", Box(800, 60, 2, -5))
    assert out.block("PSU").box == Box(800, 60, MIN_W, MIN_H)  # type: ignore[union-attr]
    assert snap(14.9) == 10 and snap(15.1) == 20 and GRID == 10


def test_a_new_block_gets_a_free_name_and_the_frame_under_it() -> None:
    d = _diagram()
    d1, name = add_block(d, "flight", (100, 180))
    assert name == "Unit" and d1.block("Unit").subsystem == "Avionics"  # type: ignore[union-attr]
    d2, name2 = add_block(d1, "flight", (2000, 2000))
    assert name2 == "Unit 2" and d2.block("Unit 2").subsystem is None  # type: ignore[union-attr]
    d3, name3 = add_block(d2, "egse", (0, 0))
    assert name3 == "EGSE" and d3.block("EGSE").type == "egse"  # type: ignore[union-attr]
    box = d2.block("Unit 2").box  # type: ignore[union-attr]
    assert box is not None and box.centre[0] == pytest.approx(2000, abs=GRID)
    assert d3.has_layout()
    assert d.free_name("OBC") == "OBC 2" and d.free_name("New") == "New"


def test_a_link_let_go_on_empty_ground_adds_a_plain_block_and_the_link() -> None:
    """R37 (5.3 REQ-GUI-28): the loose end of a link is a new plain block with a free name,
    in the frame under the drop point, and one interface to it: one change of the diagram."""
    d = _diagram()
    d1, name, iid = add_linked_block(d, "OBC", "flight", (2000, 2000), None, "data")
    assert name == "Unit" and iid == "IF-3"
    block = d1.block("Unit")
    assert block is not None and block.type == "flight" and block.models == ()
    assert block.subsystem is None and block.library is None
    assert block.box is not None and block.box.centre[0] == pytest.approx(2000, abs=GRID)
    iface = d1.interface("IF-3")
    assert iface is not None and iface.ends == ("OBC", "Unit")
    assert iface.name is None and iface.type == "data"
    # the only difference to the diagram before: the block and the link (one undo step)
    assert replace(d1, blocks=d.blocks, interfaces=d.interfaces) == d
    # inside a frame: the new block goes into it; a name for the link (from a port)
    d2, name2, iid2 = add_linked_block(d1, "PSU", "egse", (100, 180), "Bench power", "power")
    assert name2 == "EGSE" and d2.block("EGSE").subsystem == "Avionics"  # type: ignore[union-attr]
    assert d2.interface(iid2).name == "Bench power"  # type: ignore[union-attr]
    with pytest.raises(BlocksError, match="Nobody"):
        add_linked_block(d, "Nobody", "flight", (0, 0))


def test_a_new_subsystem_goes_round_the_selected_blocks() -> None:
    d = _diagram()
    out, name = add_subsystem(d, (0, 0), ["PSU"])
    frame = out.subsystem(name)
    assert name == "Subsystem" and frame is not None and frame.parent is None
    assert out.block("PSU").subsystem == name  # type: ignore[union-attr]
    assert frame.box == Box(
        800 - FRAME_PAD, 60 - FRAME_HEAD, 150 + 2 * FRAME_PAD, 60 + FRAME_HEAD + FRAME_PAD
    )
    # round a block in a frame: the new frame sits in that frame
    out, name = add_subsystem(d, (0, 0), ["OBC"])
    assert out.subsystem(name).parent == "Avionics"  # type: ignore[union-attr]
    assert out.path("OBC") == ("Spacecraft", "Avionics", name)
    # an empty frame where the person is
    out, name = add_subsystem(d, (700, 500), [])
    assert out.subsystem(name).box == Box(700, 500, 260, 170)  # type: ignore[union-attr]


def test_align_lines_up_the_selection() -> None:
    d = _diagram()
    out = align(d, ["PCDU", "PSU"], "top")
    assert out.block("PSU").box.y == out.block("PCDU").box.y == 60  # type: ignore[union-attr]
    out = align(d.move(["PSU"], 0, 300), ["PCDU", "PSU"], "left")
    assert out.block("PSU").box.x == 400  # type: ignore[union-attr]
    assert align(d, ["PSU"], "left") == d
    with pytest.raises(ValueError):
        align(d, ["PSU", "PCDU"], "diagonal")
    assert bounds(d, ["OBC", "PSU"]) == Box(40, 60, 910, 60)
    assert bounds(d, []) is None


def test_copy_and_paste_give_new_names_and_ids() -> None:
    d = _diagram()
    part = d.part(["Avionics", "PCDU"])
    assert {b.name for b in part.blocks} == {"OBC", "PCDU"}
    assert [s.name for s in part.subsystems] == ["Avionics"]
    assert part.subsystem("Avionics").parent is None  # type: ignore[union-attr]
    assert [i.from_block for i in part.interfaces] == ["OBC"]  # only the link inside the part
    out, names = d.paste(part, 30, 30)
    assert names == ["Avionics 2", "OBC 2", "PCDU 2"]
    assert out.block("OBC 2").subsystem == "Avionics 2"  # type: ignore[union-attr]
    assert out.block("PCDU 2").subsystem is None  # type: ignore[union-attr]
    new = out.interfaces[-1]
    assert (new.id, new.from_block, new.to_block) == ("IF-3", "OBC 2", "PCDU 2")
    assert out.block("OBC 2").box == Box(70, 90, 150, 60)  # type: ignore[union-attr]
    # nothing broken; the copy at 30, 30 overlaps its original, which is a warning (VAL3-03)
    touch = [p for p in out.check() if p.code == "blocks-touch"]
    assert [p.target for p in touch] == ["OBC / OBC 2", "PCDU / PCDU 2"]
    assert [p for p in out.check() if p.code != "blocks-touch"] == d.check()
    with pytest.raises(BlocksError):
        d.paste(part, into="Nowhere")


def test_inside_and_set_parent() -> None:
    d = _diagram()
    assert set(d.inside("Spacecraft")) == {"Avionics", "OBC", "PCDU"}
    assert d.inside("Avionics") == ("OBC",)
    out = d.set_parent("Avionics", None)
    assert out.path("OBC") == ("Avionics",)
    with pytest.raises(BlocksError):
        d.set_parent("Spacecraft", "Avionics")  # in itself
    with pytest.raises(BlocksError):
        d.set_parent("Nothing", None)
    assert frame_at(d, (50, 70)) == "Avionics"
    assert frame_at(d, (50, 70), exclude=["Spacecraft"]) is None
    assert frame_at(d, (500, 300)) == "Spacecraft"


def test_an_edited_diagram_reads_back_the_same_and_draws_from_its_places(tmp_path: Path) -> None:
    d = placed(load_blocks(EXAMPLE))
    d = drop(d, ["OBC"], 40, 20)
    d, _ = add_block(d, "gse", (-300, -300))
    d = d.rename("GSE", "Charger cart")
    d, iface = d.add_interface("Charger cart", "Battery", "Charge line 2", "power")
    path = tmp_path / FILE_NAME
    save_blocks(path, d)
    back = load_blocks(path)
    assert back == d and dump_blocks(back) == dump_blocks(d)
    shapes = drawing(back)
    keyed = {s.key for s in shapes.shapes if s.key}
    assert item_key("block", "Charger cart") in keyed and item_key("interface", iface.id) in keyed
    dx, dy = shapes.origin
    cart = next(
        s
        for s in shapes.shapes
        if s.key == item_key("block", "Charger cart") and hasattr(s, "radius")
    )
    box = back.block("Charger cart").box  # type: ignore[union-attr]
    assert box is not None and (cart.x - dx, cart.y - dy) == (box.x, box.y)  # type: ignore[union-attr]


def test_the_new_names_follow_the_type() -> None:
    assert block_edit.NEW_NAMES == {
        "flight": "Unit",
        "egse": "EGSE",
        "gse": "GSE",
        "facility": "Facility",
    }
