# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The bend points of a link (`Interface.route`) edited on the canvas (`hds.block_edit`
add_bend, move_bend, remove_bend, straighten): on the grid, a new point goes where it
lengthens the line least, and the file keeps them as `route`. The blocks are EXAMPLE data."""

from __future__ import annotations

import pytest
import yaml

from hds import block_edit
from hds.blocks import BlocksError, Diagram, dump_blocks

PLAN = """\
format: 1
blocks:
  A: {type: flight, x: 0, y: 0, width: 100, height: 60}
  B: {type: flight, x: 400, y: 0, width: 100, height: 60}
interfaces:
- {id: IF-1, from: A, to: B, name: data (EXAMPLE), type: data}
"""


def _diagram() -> Diagram:
    return Diagram.from_dict(yaml.safe_load(PLAN))


def test_add_move_remove_and_straighten_bend_points() -> None:
    d, k = block_edit.add_bend(_diagram(), "IF-1", (203.0, 118.0))
    assert k == 0 and d.interface("IF-1").route == ((200.0, 120.0),)  # type: ignore[union-attr]
    # a point near A goes before the first one, a point near B after it
    d, k = block_edit.add_bend(d, "IF-1", (100.0, 120.0))
    assert k == 0
    d, k = block_edit.add_bend(d, "IF-1", (350.0, 120.0))
    assert k == 2
    route = d.interface("IF-1").route  # type: ignore[union-attr]
    assert route == ((100.0, 120.0), (200.0, 120.0), (350.0, 120.0))
    d = block_edit.move_bend(d, "IF-1", 1, (212.0, 150.0))
    assert d.interface("IF-1").route[1] == (210.0, 150.0)  # type: ignore[union-attr]
    assert "route: [[100, 120], [210, 150], [350, 120]]" in dump_blocks(d).replace("\n  ", " ")
    d = block_edit.remove_bend(d, "IF-1", 0)
    assert d.interface("IF-1").route == ((210.0, 150.0), (350.0, 120.0))  # type: ignore[union-attr]
    d = block_edit.straighten(d, "IF-1")
    assert d.interface("IF-1").route == ()  # type: ignore[union-attr]
    assert "route" not in dump_blocks(d)


def test_a_bend_point_that_is_not_there_is_refused() -> None:
    with pytest.raises(BlocksError, match="no bend point 1"):
        block_edit.move_bend(_diagram(), "IF-1", 0, (0.0, 0.0))
    with pytest.raises(BlocksError, match="no bend point 3"):
        block_edit.remove_bend(_diagram(), "IF-1", 2)
    with pytest.raises(BlocksError, match="IF-9"):
        block_edit.add_bend(_diagram(), "IF-9", (0.0, 0.0))
