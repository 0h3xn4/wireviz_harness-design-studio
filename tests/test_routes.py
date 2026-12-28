# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""R254: the right-angle lines of the block diagram (`hds.block_outputs.routes`) stay where they
were when a block away from them moves, so that a systems engineer who tidies a diagram for a
review does not hunt for lines that they did not touch (LAG4-01, the R248 trial).

Pinned on the generated project of `tests/project_generator.py` (80 blocks, 150 links, right
angle): the same file always gives the same lines, whatever was drawn before; no line runs behind
a block and no two lines share a track; after one block moves, at least 90 % of the lines away
from it (none of their runs within 40 px of the block before or after) are drawn exactly as before
(the 6.42 router kept 69 % of all other lines at the median). The flatsat example keeps the lines
of 6.42 (`tests/fixtures/blocks/flatsat-lines.json`)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
import yaml

from hds.block_outputs import routes
from hds.block_outputs.jumps import shared_tracks
from hds.block_outputs.placement import layout
from hds.block_outputs.router import _run_hides, _runs
from hds.blocks import Box, Diagram
from hds.blocks.files import blocks_from_text, load_blocks

ROOT = Path(__file__).resolve().parents[1]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat" / "system.blocks.yaml"
PROJECT = ROOT / "src" / "hds" / "examples" / "project" / "system.blocks.yaml"
FLATSAT_LINES = ROOT / "tests" / "fixtures" / "blocks" / "flatsat-lines.json"
AWAY = 40.0  # a line is away from a moved block when none of its runs comes nearer
KEPT = 0.9  # the share of the lines away from a moved block that stay (the R248 gate)


def _generated() -> Diagram:
    here = str(ROOT / "tests")
    if here not in sys.path:
        sys.path.insert(0, here)
    import project_generator as gen

    data = gen.diagram(gen.Size())
    data["lines"] = "right-angle"
    return blocks_from_text(Path("system.blocks.yaml"), yaml.safe_dump(data, sort_keys=False))


@pytest.fixture(scope="module")
def generated() -> Diagram:
    return _generated()


def _points(diagram: Diagram) -> dict[str, list[tuple[float, float]]]:
    return {i.id: [(x, y) for x, y in p] for i, p, _ in routes._lines(diagram, layout(diagram))}


def _near(points: list[tuple[float, float]], box: Box) -> bool:
    x0, y0 = box.x - AWAY, box.y - AWAY
    x1, y1 = box.x + box.width + AWAY, box.y + box.height + AWAY
    for level, at, lo, hi in _runs(points):
        if level and y0 <= at <= y1 and lo <= x1 and hi >= x0:
            return True
        if not level and x0 <= at <= x1 and lo <= y1 and hi >= y0:
            return True
    return False


def _moved(diagram: Diagram) -> list[str]:
    """Four blocks spread over the list of the generated project."""
    names = [b.name for b in diagram.blocks]
    return [names[len(names) * (k + 1) // 5] for k in range(4)]


def test_the_flatsat_keeps_its_lines() -> None:
    """The example of the manual and of every screenshot is drawn as 6.42 drew it."""
    routes._MEMO.clear()
    diagram = load_blocks(FLATSAT)
    pinned = json.loads(FLATSAT_LINES.read_text(encoding="utf-8"))
    assert {k: [list(p) for p in v] for k, v in _points(diagram).items()} == pinned


def test_lines_of_one_block_do_not_cross_where_a_way_around_crosses_nothing() -> None:
    """The small example project: the power lines of the PCDU go to the bottom of the OBC and of
    the payload, not across the two data lines between them into their sides (each line is
    found without the others; the crossings with the lines of its blocks rank its ways)."""
    routes._MEMO.clear()
    assert _crossings(list(_points(load_blocks(PROJECT)).values())) == 0


def _crossings(lines: list[list[tuple[float, float]]]) -> int:
    count = 0
    for n, a in enumerate(lines):
        for b in lines[n + 1 :]:
            for flat, at, lo, hi in _runs(a):
                for f2, at2, lo2, hi2 in _runs(b):
                    count += flat != f2 and lo2 < at < hi2 and lo < at2 < hi
    return count


def test_the_example_of_the_format_page_keeps_its_lines() -> None:
    """The example of docs/BLOCKS_FORMAT.md (*The file*; the README picture) is drawn as 6.42
    drew it: the two RS422 links between the payload and the OBC run as two straight parallel
    lines (a straight line may end `STRAIGHT_PAD` off the corners, as `_Router` places it)."""
    text = (ROOT / "docs" / "BLOCKS_FORMAT.md").read_text(encoding="utf-8")
    start = text.index("```yaml", text.index("## The file")) + len("```yaml")
    diagram = blocks_from_text(Path("system.blocks.yaml"), text[start : text.index("```", start)])
    routes._MEMO.clear()
    assert {k: [list(p) for p in v] for k, v in _points(diagram).items()} == {
        "IF-1": [[596.0, 60.0], [468.0, 60.0]],
        "IF-2": [[596.0, 74.0], [468.0, 74.0]],
        "IF-3": [[393.0, 196.0], [393.0, 82.0]],
        "IF-4": [[172.0, 54.0], [245.0, 54.0], [245.0, 224.0], [318.0, 224.0]],
    }


def test_a_line_that_does_not_fit_goes_around_the_lines_of_its_blocks() -> None:
    """Four links between two blocks whose sides overlap a little: two run straight, the third
    and fourth go around, not across the straight ones (the first way that fits crossed them)."""
    text = """format: 1
lines: right-angle
blocks:
  B1: {type: flight, x: 100, y: 84, width: 120, height: 70}
  B2: {type: flight, x: 373, y: 119, width: 150, height: 70}
interfaces:
- {id: IF-1, from: B2, to: B1, type: data}
- {id: IF-2, from: B2, to: B1, type: data}
- {id: IF-3, from: B1, to: B2, type: data}
- {id: IF-4, from: B2, to: B1, type: data}
"""
    routes._MEMO.clear()
    lines = list(_points(blocks_from_text(Path("system.blocks.yaml"), text)).values())
    assert _crossings(lines) == 0


def test_the_same_file_gives_the_same_lines_whatever_was_drawn_before(
    generated: Diagram,
) -> None:
    for name in _moved(generated):
        moved = generated.move([name], 30.0, 20.0)
        routes._MEMO.clear()
        _points(generated)  # the drawing before the move fills the memo, as in the Workbench
        after = _points(moved)
        routes._MEMO.clear()
        assert _points(moved) == after
        assert _points(moved) == after  # and again from a full memo


def test_no_line_behind_a_block_and_no_shared_track(generated: Diagram) -> None:
    for diagram in (generated, generated.move([_moved(generated)[1]], 30.0, 20.0)):
        boxes = layout(diagram)
        blocks = [boxes[b.name] for b in diagram.blocks]
        for line, pts in _points(diagram).items():
            assert not any(_run_hides(r, b) for r in _runs(pts) for b in blocks), line
        assert shared_tracks(diagram) == []


def test_a_full_channel_shares_no_track() -> None:
    """A generated project of 24 blocks and 50 links: more lines want the channel between the
    first two rows of blocks than fit 7 px apart. The lines that do not fit are routed again on
    lanes every 7 px, so none lies on the track of another (it would read as one link with a
    T-junction, HF3-09); before, 22 pairs of lines shared a track there."""
    here = str(ROOT / "tests")
    if here not in sys.path:
        sys.path.insert(0, here)
    import project_generator as gen

    data = gen.diagram(gen.Size(blocks=24, subsystems=3, harnesses=50, pairs=0, open=0))
    data["lines"] = "right-angle"
    diagram = blocks_from_text(Path("system.blocks.yaml"), yaml.safe_dump(data, sort_keys=False))
    routes._MEMO.clear()
    assert shared_tracks(diagram) == []
    boxes = layout(diagram)
    blocks = [boxes[b.name] for b in diagram.blocks]
    for line, pts in _points(diagram).items():
        assert not any(_run_hides(r, b) for r in _runs(pts) for b in blocks), line


def test_lines_away_from_a_moved_block_stay(generated: Diagram) -> None:
    routes._MEMO.clear()
    before = _points(generated)
    for name in _moved(generated):
        moved = generated.move([name], 30.0, 20.0)
        after = _points(moved)
        old, new = layout(generated)[name], layout(moved)[name]
        away = [
            i.id
            for i in generated.interfaces
            if name not in i.ends
            and not any(_near(p, box) for p in (before[i.id], after[i.id]) for box in (old, new))
        ]
        kept = sum(before[k] == after[k] for k in away)
        assert away and kept >= KEPT * len(away), (name, kept, len(away))


def test_the_memo_is_kept_small() -> None:
    routes._MEMO.clear()
    keep = routes._MEMO_MAX
    try:
        routes._MEMO_MAX = 3
        _points(load_blocks(FLATSAT))
        assert 0 < len(routes._MEMO) <= 3
    finally:
        routes._MEMO_MAX = keep
        routes._MEMO.clear()
