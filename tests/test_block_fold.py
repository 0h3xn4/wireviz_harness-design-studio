# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Fold a subsystem (roadmap R59): `folded: true` on a subsystem of system.blocks.yaml draws it
as one box with its links to the outside (bundled by partner and type), the exported pictures
follow, and the editor edits (`hds.block_edit.fold`, `unfold`, `unfold_for`) keep what the frame
holds in place."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from hds import block_edit
from hds.block_changes import compare
from hds.block_outputs import (
    FOLD_LEGEND,
    FOLDED,
    OPEN,
    PROBLEM,
    LinkStatus,
    Rect,
    Text,
    drawing,
    folded_size,
    folded_view,
    item_key,
    png,
    subsystem_view,
    svg,
)
from hds.blocks import BlocksError, Diagram, blocks_from_text, dump_blocks
from hds.schema import blocks_schema

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "src" / "hds" / "examples" / "system.blocks.yaml"
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"


def _example() -> Diagram:
    return block_edit.placed(blocks_from_text(EXAMPLE, EXAMPLE.read_text(encoding="utf-8")))


def _texts(d: Diagram, status: dict[str, LinkStatus] | None = None) -> list[Text]:
    return [s for s in drawing(d, status).shapes if isinstance(s, Text)]


def test_folded_is_read_written_and_strict() -> None:
    text = "format: 1\nsubsystems:\n  Power: {folded: true}\n  Avionics: {}\n"
    d = blocks_from_text(Path("x.yaml"), text)
    power, avionics = d.subsystem("Power"), d.subsystem("Avionics")
    assert power is not None and power.folded
    assert avionics is not None and not avionics.folded
    out = dump_blocks(d)
    assert "folded: true" in out and out.count("folded") == 1  # only a folded one says so
    assert blocks_from_text(Path("x.yaml"), out) == d
    with pytest.raises(BlocksError, match=r"subsystems\.Power\.folded: give true or false"):
        blocks_from_text(Path("x.yaml"), "format: 1\nsubsystems:\n  Power: {folded: yes please}\n")


def test_the_schema_knows_folded() -> None:
    sub = blocks_schema()["properties"]["subsystems"]["additionalProperties"]
    assert sub["properties"]["folded"]["anyOf"][0]["type"] == "boolean"


def test_fold_of_names_the_outermost_folded_frame() -> None:
    d = _example()
    d = d.update_subsystem(replace(d.subsystem("Avionics"), folded=True))  # type: ignore[arg-type]
    assert d.fold_of("OBC") == "Avionics" and d.shown_as("OBC") == "Avionics"
    assert d.fold_of("Avionics") is None  # drawn, as its box
    assert d.fold_of("PCDU") is None and d.shown_as("PCDU") == "PCDU"
    d = d.update_subsystem(replace(d.subsystem("Spacecraft"), folded=True))  # type: ignore[arg-type]
    assert d.fold_of("OBC") == "Spacecraft"  # nested frames fold with their parent
    assert d.fold_of("Avionics") == "Spacecraft"


def test_a_folded_frame_is_one_box_with_its_outside_links() -> None:
    d = block_edit.fold(_example(), ["Power"])
    power = d.subsystem("Power")
    assert power is not None and power.folded and power.box is not None
    w, h = folded_size(d, "Power")
    assert power.box.width >= w and power.box.height >= h
    shapes = drawing(d).shapes
    keys = {s.key for s in shapes}
    assert item_key("subsystem", "Power") in keys
    for hidden in ("PCDU", "Battery", "Solar array"):  # not drawn
        assert item_key("block", hidden) not in keys
    texts = [s.text for s in shapes if isinstance(s, Text)]
    assert "3 blocks inside" in texts
    # IF-9, IF-10, IF-11 are inside Power: not drawn
    for iid in ("IF-9", "IF-10", "IF-11"):
        assert item_key("interface", iid) not in keys
    # PCDU to Payload (IF-3) and to OBC (IF-4, IF-5) end at the box; IF-16 (charger to battery)
    assert "28 V power" in texts and "Charge line" in texts
    view, _, folds = folded_view(d)
    assert set(folds) == {"Power"} and folds["Power"].blocks == 3
    ends = {(i.from_block, i.to_block) for i in view.interfaces}
    assert ("Power", "Payload") in ends and ("Battery charger", "Power") in ends
    assert FOLD_LEGEND in texts  # the legend says what a folded box is


def test_links_of_one_partner_and_type_are_one_line() -> None:
    d = block_edit.fold(_example(), ["Avionics"])
    view, _, _ = folded_view(d)
    # OBC-Payload IF-1 and IF-2 (both data) become one line from Avionics to Payload
    data = [i for i in view.interfaces if {i.from_block, i.to_block} == {"Avionics", "Payload"}]
    assert len(data) == 1 and data[0].id == "IF-1" and data[0].name == "data (2 links)"
    assert data[0].route == ()
    # OBC-PCDU: IF-4 power, IF-5 discrete: two types, two lines
    pcdu = [i for i in view.interfaces if {i.from_block, i.to_block} == {"Avionics", "PCDU"}]
    assert sorted(i.type for i in pcdu) == ["discrete", "power"]
    # Transceiver-PCDU (IF-7 power) joins OBC-PCDU power (IF-4): same pair, same type
    power = next(i for i in pcdu if i.type == "power")
    assert power.name == "power (2 links)"
    assert "IF-6" not in {i.id for i in view.interfaces}  # OBC-Transceiver: inside


def test_the_folded_box_carries_the_worst_state() -> None:
    d = block_edit.fold(_example(), ["Avionics"])
    status = {
        "IF-1": LinkStatus("done", "W1"),
        "IF-2": LinkStatus(PROBLEM, "W2 is not EM"),
        "IF-6": LinkStatus(OPEN),
        "IF-8": LinkStatus(OPEN),
    }
    view, shown, folds = folded_view(d, status)
    assert folds["Avionics"].problems == 1 and folds["Avionics"].open == 2
    assert shown is not None and shown["IF-1"].state == PROBLEM  # the bundle: its worst
    texts = [t.text for t in _texts(d, status)]
    assert "1 problem" in texts
    box = [
        s
        for s in drawing(d, status).shapes
        if isinstance(s, Rect) and s.key == item_key("subsystem", "Avionics")
    ]
    assert box[-1].stroke_width > 2.0  # a problem draws the border too
    calm = {"IF-6": LinkStatus(OPEN)}
    assert "1 link not built yet" in [t.text for t in _texts(d, calm)]
    assert folded_view(d, None)[1] is None  # the plan stays the plan


def test_the_pictures_follow_and_are_stable() -> None:
    d = block_edit.fold(_example(), ["Avionics", "Power"])
    assert svg(d) == svg(d) and png(d) == png(d)
    assert svg(d) != svg(_example())
    assert "2 blocks" not in svg(_example())
    # a file read back draws the same picture
    again = blocks_from_text(Path("x.yaml"), dump_blocks(d))
    assert svg(again) == svg(d)


def test_a_subsystem_view_draws_its_own_subsystem_unfolded() -> None:
    d = block_edit.fold(_example(), ["Avionics", "Power"])
    view = subsystem_view(d, "Avionics").diagram
    avionics = view.subsystem("Avionics")
    assert avionics is not None and not avionics.folded
    keys = {s.key for s in drawing(d, subsystem="Avionics").shapes}
    assert item_key("block", "OBC") in keys and item_key("block", "Transceiver") in keys


def test_auto_layout_places_a_folded_frame_as_a_box() -> None:
    text = EXAMPLE.read_text(encoding="utf-8").replace(
        "Power: {parent: Spacecraft}", "Power: {parent: Spacecraft, folded: true}"
    )
    d = blocks_from_text(EXAMPLE, text)
    assert not d.has_layout()
    keys = {s.key for s in drawing(d).shapes}
    assert item_key("subsystem", "Power") in keys and item_key("block", "PCDU") not in keys
    placed = block_edit.placed(d)
    assert placed.has_layout()  # what it holds still gets places
    power = placed.subsystem("Power")
    assert power is not None and power.box is not None
    assert (power.box.width, power.box.height) == folded_size(d, "Power")


def test_unfold_brings_the_frame_back_round_what_it_holds() -> None:
    d = _example()
    before = d.subsystem("Avionics")
    folded = block_edit.fold(d, ["Avionics"])
    after = block_edit.unfold(folded, ["Avionics"])
    sub = after.subsystem("Avionics")
    assert sub is not None and not sub.folded and sub.box is not None
    assert before is not None and before.box is not None
    assert (sub.box.x, sub.box.y) == (before.box.x, before.box.y)
    for name in ("OBC", "Transceiver", "Antenna"):  # the blocks never moved
        assert after.block(name) == d.block(name)
        box = after.block(name).box  # type: ignore[union-attr]
        assert box is not None
        assert sub.box.x <= box.x and box.x + box.width <= sub.box.x + sub.box.width
    assert block_edit.fold(folded, ["Avionics"]) == folded  # twice: no change
    assert block_edit.unfold(d, ["Avionics"]) == block_edit.fit_frames(d)
    assert block_edit.fold(d, ["OBC", "nothing"]) == block_edit.fit_frames(d)


def test_a_folded_frame_moves_with_what_it_holds() -> None:
    d = block_edit.fold(_example(), ["Avionics"])
    moved = block_edit.drop(d, ["Avionics"], 200, 0)
    obc, was = moved.block("OBC"), d.block("OBC")
    assert obc is not None and was is not None and obc.box and was.box
    assert obc.box.x == was.box.x + 200
    assert moved.block("OBC").subsystem == "Avionics"  # type: ignore[union-attr]


def test_nothing_drops_into_a_folded_frame() -> None:
    d = block_edit.fold(_example(), ["Avionics"])
    obc = d.block("OBC")
    assert obc is not None and obc.box is not None
    # where OBC is (hidden): the frame that holds the folded box, not Avionics
    assert block_edit.frame_at(d, obc.box.centre) != "Avionics"
    box = d.subsystem("Avionics").box  # type: ignore[union-attr]
    assert box is not None
    assert block_edit.frame_at(d, box.centre) == "Spacecraft"
    grown, name = block_edit.add_block(d, "flight", box.centre)
    assert grown.block(name).subsystem == "Spacecraft"  # type: ignore[union-attr]


def test_unfold_for_shows_a_hidden_item() -> None:
    d = block_edit.fold(_example(), ["Avionics"])
    d = block_edit.fold(d, ["Spacecraft"])
    assert block_edit.hidden(d, ["block:OBC", "block:Battery charger"]) == ["OBC"]
    assert block_edit.hidden(d, ["interface:IF-16"]) == ["Battery"]
    shown = block_edit.unfold_for(d, ["OBC"])
    assert shown.fold_of("OBC") is None
    assert not shown.subsystem("Spacecraft").folded  # type: ignore[union-attr]
    assert not shown.subsystem("Avionics").folded  # type: ignore[union-attr]
    assert shown.subsystem("Power").folded is False  # type: ignore[union-attr]
    assert block_edit.unfold_for(d, ["Battery charger"]) == d


def test_folded_is_not_a_change_of_the_plan() -> None:
    d = _example()
    changes = compare(Path("."), "HEAD", d, block_edit.fold(d, ["Power"]))
    assert not changes.changed


def test_the_flatsat_example_has_a_folded_frame() -> None:
    from hds.blocks import load_blocks, project_types

    d = load_blocks(FLATSAT / "system.blocks.yaml", project_types(FLATSAT / "config"))
    folded = [s.name for s in d.subsystems if s.folded]
    assert folded, "the flatsat example shows a folded subsystem (R59)"
    assert any(b.type == FOLDED for b in folded_view(d)[0].blocks)
