# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""R248 TRIAL: the steadier router for right-angle lines (`hds.block_outputs.steady`), which HDS
does not use yet. The same file gives the same lines whatever was drawn before; no line passes
behind a block; the lines of the flatsat example are the ones of today's router; a moved block
leaves most other lines in place."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import yaml

import hds.block_outputs.steady as S
from hds.block_outputs.placement import layout
from hds.block_outputs.router import _lines, _run_hides, _runs
from hds.blocks import Diagram
from hds.blocks.files import blocks_from_text, load_blocks

ROOT = Path(__file__).resolve().parents[1]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat" / "system.blocks.yaml"


def _generated() -> Diagram:
    spec = importlib.util.spec_from_file_location(
        "project_generator", ROOT / "tests" / "project_generator.py"
    )
    assert spec is not None and spec.loader is not None
    gen = importlib.util.module_from_spec(spec)
    sys.modules["project_generator"] = gen
    spec.loader.exec_module(gen)
    data = gen.diagram(gen.Size(blocks=30, subsystems=4, harnesses=40, pairs=2, open=10))
    data["lines"] = "right-angle"
    return blocks_from_text(Path("system.blocks.yaml"), yaml.safe_dump(data, sort_keys=False))


def _points(diagram: Diagram) -> dict[str, list[tuple[float, float]]]:
    return {i.id: list(p) for i, p, _ in S._steady_lines(diagram, layout(diagram))}


def test_flatsat_lines_are_todays() -> None:
    diagram = load_blocks(FLATSAT)
    today = {i.id: list(p) for i, p, _ in _lines(diagram, layout(diagram))}
    S._MEMO.clear()
    assert _points(diagram) == today


def test_same_file_same_lines_whatever_was_drawn_before() -> None:
    diagram = _generated()
    names = [b.name for b in diagram.blocks]
    for name in names[::7]:
        moved = diagram.move([name], 30.0, 20.0)
        S._MEMO.clear()
        _points(diagram)  # the drawing before the move fills the memo
        after = _points(moved)
        S._MEMO.clear()
        assert _points(moved) == after


def test_no_line_behind_a_block_and_most_lines_stay() -> None:
    diagram = _generated()
    boxes = layout(diagram)
    blocks = [boxes[b.name] for b in diagram.blocks]
    S._MEMO.clear()
    before = _points(diagram)
    for pts in before.values():
        assert not any(_run_hides(r, b) for r in _runs(pts) for b in blocks)
    name = diagram.blocks[len(diagram.blocks) // 2].name
    after = _points(diagram.move([name], 30.0, 20.0))
    others = [i.id for i in diagram.interfaces if name not in (i.from_block, i.to_block)]
    same = sum(before[k] == after[k] for k in others)
    assert same >= 0.8 * len(others)
