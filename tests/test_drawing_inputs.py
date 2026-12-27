# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""`drawing_inputs` holds what the drawing of a block diagram reads (LAG3-04, roadmap R232: with
right-angle lines the System tab drew 400 links again for 9 s after an edit of the notes of a
block, which no shape shows). Diagrams with the same inputs draw the same; a change that a shape
shows changes the inputs. All values are EXAMPLE data."""

from __future__ import annotations

import os
import random
import shutil
from dataclasses import replace
from pathlib import Path

import pytest

from hds import block_edit
from hds.block_outputs import drawing, drawing_inputs
from hds.blocks import RIGHT_ANGLE, Box, Diagram, load_blocks

ROOT = Path(__file__).resolve().parents[1]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"


def _diagram(folder: Path = FLATSAT) -> Diagram:
    return block_edit.placed(load_blocks(folder / "system.blocks.yaml"))


def _unseen(d: Diagram, rng: random.Random) -> Diagram:
    """`d` with new notes, requirements or own fields on some of its items."""
    blocks = tuple(
        replace(b, notes=f"note {rng.random()}", reqs=(f"REQ-{rng.randrange(99)}",))
        if rng.random() < 0.3
        else b
        for b in d.blocks
    )
    links = tuple(
        replace(i, notes=f"link note {rng.random()}") if rng.random() < 0.3 else i
        for i in d.interfaces
    )
    frames = tuple(
        replace(s, notes=f"frame {rng.random()}") if rng.random() < 0.5 else s for s in d.subsystems
    )
    return replace(d, blocks=blocks, interfaces=links, subsystems=frames)


@pytest.mark.parametrize("lines", ["straight", RIGHT_ANGLE])
def test_notes_and_requirements_draw_the_same(lines: str) -> None:
    """R-PERF-89: 20 diagrams with other notes, requirements and own fields have the inputs of
    the first and give its drawing, with and without a status."""
    first = replace(_diagram(), lines=lines)
    rng = random.Random(4)
    for _ in range(20):
        other = _unseen(first, rng)
        assert other != first
        assert drawing_inputs(other) == drawing_inputs(first)
        assert drawing(other) == drawing(first)


def test_what_a_shape_shows_changes_the_inputs() -> None:
    """R-PERF-89: a moved block, a new name, model, type, link name or line style, a folded
    frame and a new title each change the inputs."""
    d = _diagram()
    b, i, s = d.blocks[0], d.interfaces[0], d.subsystems[0]
    box = b.box or Box(0, 0, 100, 60)
    changed = [
        replace(d, blocks=(replace(b, box=replace(box, x=box.x + 10)), *d.blocks[1:])),
        replace(d, blocks=(replace(b, models=("EM",)), *d.blocks[1:])),
        replace(d, blocks=(replace(b, library="OTHER-DEVICE"), *d.blocks[1:])),
        replace(d, interfaces=(replace(i, name="Other name"), *d.interfaces[1:])),
        replace(d, interfaces=(replace(i, route=((1.0, 2.0),)), *d.interfaces[1:])),
        replace(d, subsystems=(replace(s, folded=not s.folded), *d.subsystems[1:])),
        replace(d, title="Another title"),
        replace(d, lines=RIGHT_ANGLE if d.lines != RIGHT_ANGLE else "straight"),
    ]
    for other in changed:
        assert drawing_inputs(other) != drawing_inputs(d)


def test_a_changed_team_picture_changes_the_inputs(tmp_path: Path) -> None:
    """R-PERF-89: the drawing reads a team picture from its file, so its time and size count."""
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)
    icons = sorted((folder / "config" / "icons").glob("*.svg"))
    if not icons:
        pytest.skip("the flatsat example has no team picture")
    d = _diagram(folder)
    before = drawing_inputs(d)
    icon = icons[0]
    icon.write_text(icon.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    st = icon.stat()
    os.utime(icon, ns=(st.st_atime_ns, st.st_mtime_ns + 10**9))
    assert drawing_inputs(d) != before
