# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""HF10-23 (R238, SE day step 1): the first edit of the flatsat example rewrote the layout of all
of `system.blocks.yaml` (31 lines added, 75 removed for one block) and moved the frame of the
EGSE bench (x 0 -> -3, width 1240 -> 1243), a noisy diff for the review board.

Each shipped example is written as the System tab writes it (one line per entry), and its frames
already hold what they hold with the room that an edit gives them, so an edit changes only the
lines of what it changes. EXAMPLE data only."""

from __future__ import annotations

from pathlib import Path

import pytest

from hds.block_edit.base import fit_frames
from hds.blocks.files import blocks_text, load_blocks
from hds.example_copy import EXAMPLES

FILES = sorted(EXAMPLES.rglob("system.blocks.yaml"))


def test_the_examples_have_a_block_diagram() -> None:
    assert EXAMPLES / "flatsat" / "system.blocks.yaml" in FILES


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.parent.name)
def test_an_example_is_written_as_the_system_tab_writes_it(path: Path) -> None:
    assert path.read_text(encoding="utf-8") == blocks_text(load_blocks(path), path)


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.parent.name)
def test_an_edit_moves_no_frame_of_an_example(path: Path) -> None:
    diagram = load_blocks(path)
    grown = fit_frames(diagram)
    moved = [s.name for s in diagram.subsystems if grown.subsystem(s.name) != s]
    assert moved == []


def test_the_egse_bench_lines_up_with_the_flatsat_table() -> None:
    diagram = load_blocks(EXAMPLES / "flatsat" / "system.blocks.yaml")
    table, bench = diagram.subsystem("Flatsat table"), diagram.subsystem("EGSE bench")
    assert table is not None and bench is not None and table.box and bench.box
    assert (bench.box.x, bench.box.width) == (table.box.x, table.box.width) == (0, 1240)
