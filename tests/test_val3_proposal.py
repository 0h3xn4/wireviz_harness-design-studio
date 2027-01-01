# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Validation findings of the harness proposal (G-03).

VAL3-10: when the library names both links of a redundant pair on one box connector, the rule
"one plug per box connector" puts the pair in one harness. The row said so as a problem but
stayed ticked, so Create and `--create` built it unread. It is not ticked now, and the problem
names the box connector. The devices are EXAMPLE data."""

from __future__ import annotations

import shutil
from pathlib import Path

from hds.blocks import blocks_path, load_blocks, project_types
from hds.proposal import Proposal, Settings, propose_for, read_facts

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


# ---- VAL3-09: the score says how far a goal is broken, not only how many harnesses ----
FLATSAT = Path(__file__).resolve().parents[1] / "src" / "hds" / "examples" / "flatsat"
PCDU_PORTS = {("IF-6", "PCDU"): "J5", ("IF-7", "PCDU"): "J6"}


def _flatsat(tmp_path: Path, **kw: object) -> Proposal:
    folder = tmp_path / "flatsat"
    folder.mkdir()
    shutil.copy(FLATSAT / "system.blocks.yaml", folder)
    shutil.copytree(FLATSAT / "config", folder / "config")
    (folder / "config" / "proposal.json").unlink()
    shutil.copytree(FLATSAT / "library", folder / "library")
    d = load_blocks(blocks_path(folder), project_types(folder / "config"))
    settings = Settings(**{"model": "Flatsat", "ports": PCDU_PORTS, **kw})  # type: ignore[arg-type]
    return propose_for(d, read_facts(folder, d, []), settings)


def test_the_score_gives_the_plugs_over_the_limit(tmp_path: Path) -> None:
    p = _flatsat(tmp_path, goals=("fewest", "plugs"), max_plugs=2)
    (row,) = p.rows  # all ten links in one harness
    over = len(row.plugs) - 2
    assert over > 1
    (plugs,) = [r for r in p.results if r.goal == "plugs"]
    assert plugs.value == 1  # one harness breaks the goal, as before
    assert plugs.breach == over
    assert plugs.text.endswith(f"1 harness has more than 2 plugs; {over} plugs over the limit)")
    (out,) = [r for r in p.to_dict()["score"] if r["goal"] == "plugs"]
    assert (out["value"], out["breach"]) == (1, over)


def test_the_score_gives_the_link_types_and_the_pairs_kept_apart(tmp_path: Path) -> None:
    p = _flatsat(tmp_path, goals=("fewest", "one-type", "apart"))
    (row,) = p.rows
    by_goal = {r.goal: r for r in p.results}
    types = by_goal["one-type"]
    assert types.value == 1 and types.breach is not None and types.breach >= 1
    kinds = "link type" if types.breach == 1 else "link types"
    assert types.text.endswith(f"; {types.breach} {kinds} more than one per harness)")
    apart = by_goal["apart"]
    assert apart.value == 1 and apart.breach is not None and apart.breach > 1
    assert f"; {apart.breach} pairs of links of categories kept apart)" in apart.text
    fewest = by_goal["fewest"]
    assert fewest.breach is None and "breach" not in fewest.to_dict()
