# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Align, spread and same size of the block diagram (roadmap R58, `hds.block_edit`): right,
bottom and the centres line up, spread gives the same gaps, same size takes the size of the first
one, each snapped to the grid, and no block or frame ever changes its subsystem by them (task:
tidy a sketched diagram for a review; a block moved by eye into another frame would change its
subsystem without notice)."""

from __future__ import annotations

import pytest

from hds.block_edit import (
    ALIGNS,
    GRID,
    SPREADS,
    align,
    placed_tops,
    same_size,
    snap,
    spread,
)
from hds.blocks import Block, Box, Diagram, Subsystem, dump_blocks, load_blocks


def _diagram() -> Diagram:
    """Avionics inside Spacecraft, OBC in Avionics, PCDU in Spacecraft, PSU on top."""
    d = Diagram(
        "Test",
        (
            Subsystem("Spacecraft", box=Box(0, 0, 600, 400)),
            Subsystem("Avionics", "Spacecraft", box=Box(20, 30, 300, 200)),
        ),
        (
            Block("OBC", "flight", ("FM",), "Avionics", box=Box(40, 60, 150, 60)),
            Block("PCDU", "flight", ("FM",), "Spacecraft", box=Box(400, 120, 160, 80)),
            Block("PSU", "egse", box=Box(800, 300, 150, 56)),
        ),
    )
    d, _ = d.add_interface("OBC", "PCDU", "28 V power", "power")
    d, _ = d.add_interface("PSU", "PCDU", "Bench power", "power")
    return d


def _parents(d: Diagram) -> dict[str, str | None]:
    return {n: d.parent_of(n) for n in d.names()}


def _box(d: Diagram, name: str) -> Box:
    item = d.block(name) or d.subsystem(name)
    assert item is not None and item.box is not None
    return item.box


def test_align_right_and_bottom_take_the_outermost_edge() -> None:
    d = _diagram()
    out = align(d, ["OBC", "PCDU", "PSU"], "right")
    assert {_box(out, n).x + _box(out, n).width for n in ("OBC", "PCDU", "PSU")} == {950}
    out = align(d, ["OBC", "PCDU", "PSU"], "bottom")
    assert {_box(out, n).y + _box(out, n).height for n in ("OBC", "PCDU", "PSU")} == {356}
    # only the one direction moves, the sizes stay
    for n in ("OBC", "PCDU", "PSU"):
        assert _box(out, n).x == _box(d, n).x
        assert _box(out, n).width == _box(d, n).width


def test_align_centres_puts_them_on_one_grid_line() -> None:
    d = _diagram()
    out = align(d, ["OBC", "PSU"], "centre")
    # the box round them is 40 .. 950: its centre 495 snaps to the grid
    centre = snap(495)
    assert centre % GRID == 0
    assert _box(out, "OBC").centre[0] == _box(out, "PSU").centre[0] == centre
    out = align(d, ["PCDU", "PSU"], "middle")
    assert _box(out, "PCDU").centre[1] == _box(out, "PSU").centre[1] == snap((120 + 356) / 2)
    # blocks of different heights stay centred exactly (56 high: the place is off the grid)
    assert _box(out, "PSU").y + 28 == _box(out, "PCDU").y + 40


@pytest.mark.parametrize("how", ALIGNS)
def test_align_never_changes_a_subsystem(how: str) -> None:
    d = _diagram()
    out = align(d, ["OBC", "PCDU", "PSU"], how)
    assert _parents(out) == _parents(d)
    # the frames still hold what they hold: they grew round it
    for s in out.subsystems:
        for kid in out.children(s.name):
            assert kid.box is not None and s.box is not None
            assert s.box.x <= kid.box.x and kid.box.x + kid.box.width <= s.box.x + s.box.width


def test_a_block_aligned_over_a_frame_stays_out_of_it() -> None:
    """PSU (on top of the diagram) aligned left and top with OBC lands on the Avionics frame:
    it does not go into it, as a drag would put it."""
    d = _diagram()
    out = align(align(d, ["OBC", "PSU"], "left"), ["OBC", "PSU"], "top")
    assert _box(out, "PSU").x == 40 and _box(out, "PSU").y == 60
    assert out.parent_of("PSU") is None
    assert out.parent_of("OBC") == "Avionics"


def test_a_frame_aligns_with_all_it_holds() -> None:
    d = _diagram()
    out = align(d, ["Avionics", "PSU"], "top")
    assert _box(out, "Avionics").y == 30
    assert _box(out, "OBC") == _box(d, "OBC")  # Avionics is highest: nothing moves in it
    out = align(d, ["Avionics", "PSU"], "bottom")
    shift = 356 - (30 + 200)
    assert _box(out, "OBC").y == 60 + shift
    # an item inside a frame that is selected too moves only with the frame
    assert align(d, ["Avionics", "OBC", "PSU"], "bottom") == out


def test_align_wants_two_items_and_a_known_way() -> None:
    d = _diagram()
    assert align(d, ["PSU"], "right") == d
    assert align(d, ["PSU", "nothing"], "right") == d
    with pytest.raises(ValueError):
        align(d, ["PSU", "PCDU"], "diagonal")


def test_spread_across_gives_the_same_gaps_and_keeps_the_ends() -> None:
    d = _diagram()
    out = spread(d, ["PSU", "OBC", "PCDU"], "across")
    obc, pcdu, psu = (_box(out, n) for n in ("OBC", "PCDU", "PSU"))
    assert obc.x == 40 and psu.x == 800  # the outer ones stay
    gaps = (pcdu.x - (obc.x + obc.width), psu.x - (pcdu.x + pcdu.width))
    assert abs(gaps[0] - gaps[1]) <= GRID
    assert pcdu.x % GRID == 0
    assert pcdu.y == 120  # across moves only across
    assert _parents(out) == _parents(d)


def test_spread_down_follows_the_order_from_top_to_bottom() -> None:
    d = _diagram().with_boxes({"PSU": Box(800, 600, 150, 56)})
    out = spread(d, ["OBC", "PCDU", "PSU"], "down")
    obc, pcdu, psu = (_box(out, n) for n in ("OBC", "PCDU", "PSU"))
    assert obc.y == 60 and psu.y == 600
    gaps = (pcdu.y - (obc.y + obc.height), psu.y - (pcdu.y + pcdu.height))
    assert abs(gaps[0] - gaps[1]) <= GRID
    assert pcdu.x == 400
    assert _parents(out) == _parents(d)


def test_spread_of_crowded_blocks_leaves_one_grid_step() -> None:
    d = _diagram().with_boxes(
        {"OBC": Box(0, 500, 150, 60), "PCDU": Box(20, 500, 150, 60), "PSU": Box(40, 500, 150, 60)}
    )
    out = spread(d, ["OBC", "PCDU", "PSU"], "across")
    obc, pcdu, psu = (_box(out, n) for n in ("OBC", "PCDU", "PSU"))
    assert pcdu.x == obc.x + obc.width + GRID
    assert psu.x == pcdu.x + pcdu.width + GRID


def test_spread_wants_three_items_and_a_known_way() -> None:
    d = _diagram()
    assert spread(d, ["OBC", "PSU"], "across") == d
    with pytest.raises(ValueError):
        spread(d, ["OBC", "PCDU", "PSU"], "sideways")
    assert set(SPREADS) == {"across", "down"}


def test_same_size_takes_the_first_one_and_keeps_the_corners() -> None:
    d = _diagram()
    out = same_size(d, ["PCDU", "OBC", "PSU"])
    for n in ("OBC", "PSU"):
        assert (_box(out, n).width, _box(out, n).height) == (160, 80)
        assert (_box(out, n).x, _box(out, n).y) == (_box(d, n).x, _box(d, n).y)
    assert _box(out, "PCDU") == _box(d, "PCDU")
    assert _parents(out) == _parents(d)
    # the order counts: the first one gives the size
    out = same_size(d, ["PSU", "PCDU"])
    assert (_box(out, "PCDU").width, _box(out, "PCDU").height) == (150, 56)
    assert same_size(d, ["PSU"]) == d


def test_same_size_never_makes_a_frame_smaller_than_what_it_holds() -> None:
    d = _diagram()
    out = same_size(d, ["PSU", "Avionics"])
    avionics, obc = _box(out, "Avionics"), _box(out, "OBC")
    assert avionics.x <= obc.x and obc.x + obc.width <= avionics.x + avionics.width
    assert avionics.y <= obc.y and obc.y + obc.height <= avionics.y + avionics.height
    # a block inside a frame that is given too keeps its size
    out = same_size(d, ["PSU", "Avionics", "OBC"])
    assert _box(out, "OBC") == _box(d, "OBC")


def test_placed_tops_leaves_out_what_a_given_frame_holds() -> None:
    d = _diagram()
    assert [n for n, _ in placed_tops(d, ["Spacecraft", "OBC", "PSU"])] == ["PSU", "Spacecraft"]


def test_the_tidied_diagram_reads_back_the_same(tmp_path: object) -> None:
    from pathlib import Path

    path = Path(str(tmp_path)) / "system.blocks.yaml"
    d = spread(
        align(_diagram(), ["OBC", "PCDU", "PSU"], "middle"), ["OBC", "PCDU", "PSU"], "across"
    )
    path.write_text(dump_blocks(d), encoding="utf-8")
    assert load_blocks(path) == d
