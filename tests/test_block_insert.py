# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Insert subsystem… (roadmap R39, 5.3 REQ-LIB-05 "a subsystem library of devices and connections
in a shared folder"): a subsystem of any `system.blocks.yaml` (another project, a folder on a
shared drive, a team standard) is copied into the diagram with its nested frames, its blocks and
the interfaces between them. `hds.block_edit.insertion` says what will be added before anything
changes: the names that clash and their new names (never merged), the interfaces to blocks
outside the subsystem that are left out, the requirement IDs that are not copied.
`insert_subsystem` adds it as one change; the source file is only read. The names are EXAMPLE
data."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
import yaml

from hds.block_edit import GRID, Insertion, insert_subsystem, insertion, placed
from hds.blocks import (
    FILE_NAME,
    Block,
    BlocksError,
    Box,
    Diagram,
    Subsystem,
    dump_blocks,
    load_blocks,
)

SOURCE = """\
format: 1
title: Standard EPS (EXAMPLE)
subsystems:
  EPS: {x: 0, y: 0, width: 600, height: 300}
  Batteries: {parent: EPS, x: 20, y: 40, width: 260, height: 200}
  Other: {x: 0, y: 400, width: 300, height: 200}
blocks:
  PCDU: {type: flight, models: [FM, EM], subsystem: EPS, library: PCDU-EXAMPLE, reqs: [EPS-001],
    notes: Power unit (EXAMPLE), x: 350, y: 80, width: 150, height: 60}
  BAT1: {type: flight, models: [FM], subsystem: Batteries, x: 50, y: 80, width: 150, height: 60}
  OBC: {type: flight, models: [FM], subsystem: Other, x: 30, y: 460, width: 150, height: 60}
interfaces:
- {id: IF-1, from: BAT1, to: PCDU, name: Battery line, type: power, reqs: [EPS-002],
   route: [[250, 110], [300, 110]]}
- {id: IF-7, from: PCDU, to: OBC, name: 28 V power, type: power}
"""

TARGET = Diagram(
    "Mission (EXAMPLE)",
    (Subsystem("Avionics", box=Box(0, 0, 400, 200)),),
    (
        Block("OBC", "flight", ("FM",), "Avionics", box=Box(30, 60, 150, 60)),
        Block("PCDU", "flight", ("FM",), box=Box(500, 60, 150, 60)),
    ),
)


@pytest.fixture
def source(tmp_path: Path) -> Diagram:
    path = tmp_path / "standard" / FILE_NAME
    path.parent.mkdir()
    path.write_text(SOURCE, encoding="utf-8")
    return load_blocks(path)


def test_the_insertion_says_what_it_adds_and_what_it_leaves_out(source: Diagram) -> None:
    ins = insertion(TARGET, source, "EPS")
    assert isinstance(ins, Insertion) and ins.subsystem == "EPS"
    # the subsystem with all it holds, nested frames too, and the links between its blocks
    assert [s.name for s in ins.part.subsystems] == ["EPS", "Batteries"]
    assert [b.name for b in ins.part.blocks] == ["PCDU", "BAT1"]
    assert [i.id for i in ins.part.interfaces] == ["IF-1"]
    # a link to a block outside the subsystem is left out, and said
    assert [i.id for i in ins.left_out] == ["IF-7"]
    # a name that the diagram has already gets a free name: renamed, never merged
    assert ins.renames == {"EPS": "EPS", "Batteries": "Batteries", "PCDU": "PCDU 2", "BAT1": "BAT1"}
    assert ins.clashes == ("PCDU",)
    # the requirement IDs belong to the project of the file: not copied, but counted
    assert ins.reqs_left_out == 2
    assert all(not b.reqs for b in ins.part.blocks) and all(not i.reqs for i in ins.part.interfaces)


def test_insert_adds_the_subsystem_as_one_change_with_new_names_and_ids(
    source: Diagram,
) -> None:
    ins = insertion(TARGET, source, "EPS")
    out, names, ids = insert_subsystem(TARGET, ins)
    assert names == ["EPS", "Batteries", "PCDU 2", "BAT1"] and ids == ["IF-1"]
    eps, bats = out.subsystem("EPS"), out.subsystem("Batteries")
    assert eps is not None and eps.parent is None
    assert bats is not None and bats.parent == "EPS"
    pcdu2, bat1 = out.block("PCDU 2"), out.block("BAT1")
    assert pcdu2 is not None and bat1 is not None
    assert (pcdu2.type, pcdu2.models, pcdu2.library, pcdu2.subsystem, pcdu2.notes) == (
        "flight",
        ("FM", "EM"),
        "PCDU-EXAMPLE",
        "EPS",
        "Power unit (EXAMPLE)",
    )
    assert pcdu2.reqs == () and bat1.subsystem == "Batteries"
    link = out.interface("IF-1")
    assert link is not None and link.ends == ("BAT1", "PCDU 2") and link.reqs == ()
    assert (link.name, link.type) == ("Battery line", "power")
    # the PCDU of the diagram is untouched: nothing merged
    assert out.block("PCDU") == TARGET.block("PCDU")
    # the rest of the diagram is as before (one change, one undo step)
    kept = replace(
        out,
        subsystems=tuple(s for s in out.subsystems if s.name not in names),
        blocks=tuple(b for b in out.blocks if b.name not in names),
        interfaces=tuple(i for i in out.interfaces if i.id not in ids),
    )
    assert kept == TARGET
    # the file of the result reads back the same
    text = dump_blocks(out)
    assert dump_blocks(Diagram.from_dict(yaml.safe_load(text))) == text


def test_the_inserted_part_keeps_its_layout_on_free_ground(source: Diagram) -> None:
    ins = insertion(TARGET, source, "EPS")
    out, names, ids = insert_subsystem(TARGET, ins)
    eps, bat1, pcdu2 = out.subsystem("EPS"), out.block("BAT1"), out.block("PCDU 2")
    assert eps and eps.box and bat1 and bat1.box and pcdu2 and pcdu2.box
    # right of everything that was there, with room between, on the grid
    right = max(b.box.x + b.box.width for b in TARGET.items() if b.box)
    assert eps.box.x >= right + 2 * GRID and eps.box.x % GRID == 0
    # the layout inside is that of the file, moved as one
    src_eps = placed(source).subsystem("EPS")
    src_bat = placed(source).block("BAT1")
    assert src_eps and src_eps.box and src_bat and src_bat.box
    dx, dy = eps.box.x - src_eps.box.x, eps.box.y - src_eps.box.y
    assert (bat1.box.x - src_bat.box.x, bat1.box.y - src_bat.box.y) == (dx, dy)
    assert out.interface("IF-1").route == ((250 + dx, 110 + dy), (300 + dx, 110 + dy))  # type: ignore[union-attr]
    # into an empty diagram: where it was in the file
    empty, _n, _i = insert_subsystem(Diagram(), insertion(Diagram(), source, "Batteries"))
    assert empty.subsystem("Batteries").box == placed(source).subsystem("Batteries").box  # type: ignore[union-attr]
    assert empty.subsystem("Batteries").parent is None  # type: ignore[union-attr]


def test_the_new_names_can_be_changed_and_a_bad_name_is_refused(source: Diagram) -> None:
    ins = insertion(TARGET, source, "EPS")
    out, names, _ids = insert_subsystem(TARGET, ins, {"PCDU": "PCDU-B", "EPS": "EPS nominal"})
    assert names == ["EPS nominal", "Batteries", "PCDU-B", "BAT1"]
    assert out.block("PCDU-B").subsystem == "EPS nominal"  # type: ignore[union-attr]
    assert out.subsystem("Batteries").parent == "EPS nominal"  # type: ignore[union-attr]
    with pytest.raises(BlocksError, match="OBC: the diagram already has"):
        insert_subsystem(TARGET, ins, {"BAT1": "OBC"})
    with pytest.raises(BlocksError, match="BAT1 is given twice"):
        insert_subsystem(TARGET, ins, {"PCDU": "BAT1"})
    with pytest.raises(BlocksError, match="not empty"):
        insert_subsystem(TARGET, ins, {"PCDU": " "})
    with pytest.raises(BlocksError, match="Nothing: not in the subsystem"):
        insert_subsystem(TARGET, ins, {"Nothing": "X"})


def test_only_a_subsystem_of_the_file_can_be_inserted(source: Diagram) -> None:
    with pytest.raises(BlocksError, match="PCDU: the file has no subsystem of that name"):
        insertion(TARGET, source, "PCDU")
    # a subsystem that holds nothing is a frame alone
    lone = Diagram(None, (Subsystem("Spare", box=Box(0, 0, 200, 100)),))
    ins = insertion(TARGET, lone, "Spare")
    out, names, ids = insert_subsystem(TARGET, ins)
    assert names == ["Spare"] and ids == [] and out.subsystem("Spare") is not None


def test_the_same_file_can_give_a_second_copy_of_a_subsystem(source: Diagram) -> None:
    """Inserting from the diagram itself (a second EPS): every name clashes and is renamed."""
    d = placed(source)
    ins = insertion(d, d, "Batteries")
    assert ins.renames == {"Batteries": "Batteries 2", "BAT1": "BAT1 2"}
    out, names, _ids = insert_subsystem(d, ins)
    assert out.block("BAT1 2").subsystem == "Batteries 2"  # type: ignore[union-attr]
    assert out.block("BAT1") == d.block("BAT1")
