# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Validation findings of the harness proposal (G-03).

VAL3-10: when the library names both links of a redundant pair on one box connector, the rule
"one plug per box connector" puts the pair in one harness. The row said so as a problem but
stayed ticked, so Create and `--create` built it unread. It is not ticked now, and the problem
names the box connector. The devices are EXAMPLE data."""

from __future__ import annotations

from pathlib import Path

from hds.blocks import blocks_path, load_blocks, project_types
from hds.proposal import Settings, propose_for, read_facts

REDCONTRA = """\
format: 1
title: redundant pair on one connector (EXAMPLE)
blocks:
  A: {type: flight, models: [FM], library: A}
  B: {type: flight, models: [FM], library: B}
interfaces:
- {id: IF-1, from: A, to: B, name: P nominal, type: power, redundant_with: IF-2}
- {id: IF-2, from: A, to: B, name: P redundant, type: power}
"""
DEVICE_YML = "connectors:\n  J1:\n    type: D-sub 9\n    pins: [1,2,3,4,5,6,7,8,9]\n"
DEVICE_META = "connectors:\n  J1:\n    interface: [P nominal, P redundant]\n"


def _folder(tmp_path: Path) -> Path:
    folder = tmp_path / "redcontra"
    (folder / "config").mkdir(parents=True)
    (folder / "library").mkdir()
    (folder / "system.blocks.yaml").write_text(REDCONTRA, encoding="utf-8")
    (folder / "config" / "library.json").write_text(
        '{"placeholder": false, "folder": "../library"}', encoding="utf-8"
    )
    for name in ("A", "B"):
        (folder / "library" / f"{name}.yml").write_text(DEVICE_YML, encoding="utf-8")
        (folder / "library" / f"{name}.meta.yaml").write_text(DEVICE_META, encoding="utf-8")
    return folder


def test_a_redundant_pair_on_one_box_connector_is_not_ticked(tmp_path: Path) -> None:
    folder = _folder(tmp_path)
    d = load_blocks(blocks_path(folder), project_types(folder / "config"))
    p = propose_for(d, read_facts(folder, d, []), Settings(goals=("fewest",), model="FM"))
    (row,) = p.rows
    assert row.links == ("IF-1", "IF-2")
    assert not row.tick
    (problem,) = [t for t in row.problems if "redundant pair" in t]
    assert problem.startswith("IF-1 and IF-2 are a redundant pair")
    assert "A J1" in problem and "B J1" in problem and "not ticked" in problem
