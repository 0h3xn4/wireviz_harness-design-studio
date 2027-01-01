# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""A link's id can be given and corrected (REC-09): `Diagram.set_interface_id` and the sidecars
that follow it (`hds.block_tie.plan_link_id`). EXAMPLE data only."""

from __future__ import annotations

from pathlib import Path

import pytest

from hds import project_rename
from hds.block_tie import KEY, WHERE, plan_link_id
from hds.blocks import BlocksError, Diagram, dump_blocks, load_blocks
from hds.meta import load_meta

PLAN = """\
format: 1
blocks:
  OBC: {type: flight, models: [FM]}
  PCDU: {type: flight, models: [FM]}
  TRX: {type: flight, models: [FM]}
interfaces:
- {id: IF-1, from: OBC, to: PCDU, type: power}
- {id: IF-2, from: OBC, to: TRX, type: data, redundant_with: IF-1}
- {id: IF-3, from: PCDU, to: TRX, type: data}
"""


@pytest.fixture
def diagram(tmp_path: Path) -> Diagram:
    path = tmp_path / "system.blocks.yaml"
    path.write_text(PLAN, encoding="utf-8")
    return load_blocks(path)


def test_a_link_takes_a_new_id_and_its_pair_follows(diagram: Diagram, tmp_path: Path) -> None:
    out = diagram.set_interface_id("IF-1", "IF-10")
    assert [i.id for i in out.interfaces] == ["IF-10", "IF-2", "IF-3"]
    assert out.interface("IF-2").redundant_with == "IF-10"  # type: ignore[union-attr]
    assert out.redundant_partners("IF-10") == ("IF-2",)
    assert out.set_interface_id("IF-2", " IF-2 ") is out.set_interface_id("IF-2", "IF-2")
    # it reads back as it was written
    again = tmp_path / "again.blocks.yaml"
    again.write_text(dump_blocks(out), encoding="utf-8")
    assert load_blocks(again) == out
    assert not [p for p in out.check() if p.severity == "error"]


@pytest.mark.parametrize(
    ("new", "why"),
    [
        ("IF-3", "IF-3 is the id of the link PCDU - TRX"),
        ("", "give an id of letters"),
        ("IF 9", "give an id of letters"),
        ("TRX", "is the name of a block or a subsystem"),
    ],
)
def test_an_id_that_cannot_be_taken_is_refused(diagram: Diagram, new: str, why: str) -> None:
    with pytest.raises(BlocksError, match=why):
        diagram.set_interface_id("IF-1", new)


def test_an_unknown_link_is_refused(diagram: Diagram) -> None:
    with pytest.raises(BlocksError, match="no interface of that id"):
        diagram.set_interface_id("IF-9", "IF-10")


def _sidecar(folder: Path, name: str, text: str) -> Path:
    path = folder / f"{name}.meta.yaml"
    path.write_text(text, encoding="utf-8")
    return path


def test_the_sidecars_that_name_the_old_id_follow(tmp_path: Path) -> None:
    one = _sidecar(
        tmp_path,
        "W001",
        "# the power harness\nharness:\n  kind: FM  # model\n  implements: [IF-1]\n",
    )
    two = _sidecar(tmp_path, "W002", "harness: {kind: FM, implements: [IF-2, IF-1, IF-10]}\n")
    other = _sidecar(tmp_path, "W003", "harness: {kind: FM, implements: [IF-3]}\n")
    bad = _sidecar(tmp_path, "W004", "harness: [IF-1\n")
    plan = plan_link_id(tmp_path, "IF-1", "IF-10")
    assert plan.lines[:2] == [
        "W001.meta.yaml: harness implements IF-1 -> IF-10",
        "W002.meta.yaml: harness implements IF-2, IF-1, IF-10 -> IF-2, IF-10",
    ]
    assert plan.lines[2].startswith(f"{bad.name}, line 2")
    assert plan.lines[2].endswith("(not read, left as it is)") and len(plan.lines) == 3
    assert all((c.connector, c.key) == (WHERE, KEY) for c in plan.changes)
    project_rename.apply(plan)
    assert one.read_text("utf-8") == (
        "# the power harness\nharness:\n  kind: FM  # model\n  implements: [IF-10]\n"
    )
    assert load_meta(two).harness.implements == ("IF-2", "IF-10")
    assert load_meta(other).harness.implements == ("IF-3",)
    back, left = project_rename.undo(plan)
    assert back == [one, two] and not left
    assert load_meta(one).harness.implements == ("IF-1",)


def test_no_sidecar_names_the_id(tmp_path: Path) -> None:
    _sidecar(tmp_path, "W001", "harness: {kind: FM, implements: [IF-3]}\n")
    assert plan_link_id(tmp_path, "IF-1", "IF-10").empty
    assert plan_link_id(tmp_path, "IF-3", "IF-3").empty
