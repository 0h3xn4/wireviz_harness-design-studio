# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The model part of the keyboard of the System tab (roadmap R86): an arrow key moves the
selection by grid steps and changes no subsystem (`block_edit.nudge`), and Tab walks the blocks
in reading order (`block_edit.reading_order`, `next_in_order`)."""

from __future__ import annotations

from pathlib import Path

from hds.block_edit import GRID, NUDGE_BIG, fold, next_in_order, nudge, placed, reading_order
from hds.blocks import Box, Diagram, blocks_from_text

SMALL = """\
format: 1
title: Small (EXAMPLE)
subsystems:
  Avionics: {x: 0, y: 0, width: 400, height: 200}
  Power: {x: 600, y: 400, width: 400, height: 200}
blocks:
  OBC: {type: flight, subsystem: Avionics, x: 30, y: 60, width: 150, height: 60}
  RIU: {type: flight, subsystem: Avionics, x: 220, y: 70, width: 150, height: 60}
  PCDU: {type: flight, x: 600, y: 60, width: 150, height: 60}
  Battery: {type: flight, subsystem: Power, x: 630, y: 460, width: 150, height: 60}
  Payload: {type: flight, x: 100, y: 300, width: 200, height: 80}
  PSU: {type: egse, x: 1200, y: 500, width: 150, height: 60}
interfaces:
- {id: IF-1, from: OBC, to: PCDU, name: 28 V power, type: power, route: [[400, 20]]}
"""


def _small() -> Diagram:
    return placed(blocks_from_text(Path("system.blocks.yaml"), SMALL))


def _box(d: Diagram, name: str) -> Box:
    item = d.block(name) or d.subsystem(name)
    assert item is not None and item.box is not None
    return item.box


# ---- R-KEY-01: an arrow key moves the selection by one grid step, Shift by five --------------
def test_nudge_moves_by_grid_steps() -> None:
    d = _small()
    out = nudge(d, ["PCDU"], GRID, 0)
    assert _box(out, "PCDU") == Box(610, 60, 150, 60)
    out = nudge(d, ["PCDU"], 0, -GRID * NUDGE_BIG)
    assert _box(out, "PCDU") == Box(600, 10, 150, 60)
    # a step that is less than half a grid step is no move at all
    assert nudge(d, ["PCDU"], GRID / 3, 0) == d
    assert nudge(d, [], GRID, 0) == d


def test_nudge_of_a_frame_moves_what_it_holds_once() -> None:
    d = _small()
    # the frame and one of its blocks are both selected: the block moves once, with its frame
    out = nudge(d, ["Avionics", "OBC"], GRID, GRID)
    assert _box(out, "Avionics") == Box(10, 10, 400, 200)
    assert _box(out, "OBC") == Box(40, 70, 150, 60)
    assert _box(out, "RIU") == Box(230, 80, 150, 60)


def test_nudge_moves_the_bend_points_of_a_link_whose_ends_both_move() -> None:
    d = _small()
    out = nudge(d, ["OBC", "PCDU"], GRID, 0)
    link = out.interface("IF-1")
    assert link is not None and link.route == ((410, 20),)
    # one end only: the bend point stays where the person put it
    out = nudge(d, ["PCDU"], GRID, 0)
    link = out.interface("IF-1")
    assert link is not None and link.route == ((400, 20),)


# ---- R-KEY-02: an arrow key never changes a subsystem -----------------------------------------
def test_nudge_changes_no_subsystem_and_the_frame_grows() -> None:
    d = _small()
    # Payload pushed right into the Power frame stays at the top of the diagram
    out = d
    for _ in range(60):
        out = nudge(out, ["Payload"], GRID, GRID)
    assert out.parent_of("Payload") is None
    # Battery pushed out of its frame stays in it, and the frame grows round it
    out = nudge(d, ["Battery"], -GRID * NUDGE_BIG * 4, 0)
    assert out.parent_of("Battery") == "Power"
    assert _box(out, "Power").x <= _box(out, "Battery").x


# ---- R-KEY-03: Tab walks the blocks in reading order --------------------------------------------
def test_reading_order_is_rows_top_to_bottom_and_frames_in_place() -> None:
    d = _small()
    # row 1: the Avionics frame (OBC, then RIU: 10 lower, still one row), PCDU; row 2: Payload,
    # the Power frame (Battery), PSU
    assert reading_order(d) == ["OBC", "RIU", "PCDU", "Payload", "Battery", "PSU"]


def test_a_folded_frame_is_one_stop_and_its_blocks_are_not() -> None:
    d = fold(_small(), ["Avionics"])
    order = reading_order(d)
    assert "OBC" not in order and "RIU" not in order
    assert order[0] == "Avionics"


def test_next_in_order_goes_round_and_back() -> None:
    order = ["A", "B", "C"]
    assert next_in_order(order, []) == "A"
    assert next_in_order(order, [], back=True) == "C"
    assert next_in_order(order, ["A"]) == "B"
    assert next_in_order(order, ["C"]) == "A"  # round from the end to the start
    assert next_in_order(order, ["A"], back=True) == "C"
    # from the last selected one that the order holds (a link of the selection has no stop)
    assert next_in_order(order, ["B", "IF-1", "A"]) == "B"
    assert next_in_order([], ["A"]) is None
