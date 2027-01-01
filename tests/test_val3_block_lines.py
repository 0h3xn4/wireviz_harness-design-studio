# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Validation findings of the block diagram drawing (G-01, Shapely checks of the SVG).

- VAL3-01: a right-angle line ran 1 px inside the top of four blocks (gen150, U53-U66 at the
  top + 1) and was taken as "on the border", so the router looked for no way around, and nothing
  told the user. A run more than `HIDE_INSIDE` inside a block now passes behind it, and a line
  that still does (no way around) gets a notice in `blocks export` and the Check of the System
  tab.
- VAL3-02: a jump of a line 4 px beside a block reached 1 px into the block. It now jumps to
  the other side, or lower, when the usual side would come into a block.
- VAL3-03: touching blocks gave no warning. `blocks check` warns `blocks-touch`.

Diagrams that were clean keep the same SVG bytes. The blocks are EXAMPLE data."""

from __future__ import annotations

import hashlib
import random
import shutil
from pathlib import Path

import pytest

from hds.block_outputs import hidden_lines, write_drawing
from hds.block_outputs.jumps import JUMP, JUMP_CLEAR, _jump_points
from hds.block_outputs.router import _run_hides
from hds.blocks import Box, blocks_path, load_blocks, project_types
from hds.cli import main

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "src" / "hds" / "examples"


# ---- VAL3-01: a run 1 px inside a block passes behind it ----
def test_a_run_just_inside_a_block_passes_behind_it() -> None:
    block = Box(1000.0, 345.0, 150.0, 56.0)  # gen150: U78, top at y = 345
    along = (True, 346.0, 900.0, 1300.0)  # U53-U66 at the top + 1, past the whole block
    assert _run_hides(along, block)
    assert _run_hides((True, 345.5, 900.0, 1300.0), block)  # gen400: 0.5 px inside
    assert not _run_hides((True, 345.0, 900.0, 1300.0), block)  # on the border line
    assert not _run_hides((True, 340.0, 900.0, 1300.0), block)  # beside it
    # a line that ends on the top of the block is not behind it
    assert not _run_hides((False, 1075.0, 200.0, 345.0), block)
    # nor one that ends on its left side, in the middle
    assert not _run_hides((True, 373.0, 800.0, 1000.0), block)


TOUCHING = """\
format: 1
title: Touching blocks (EXAMPLE)
lines: right-angle
blocks:
  N1: {type: flight, models: [FM], x: 100, y: 100, width: 150, height: 70}
  N2: {type: flight, models: [FM], x: 250, y: 100, width: 150, height: 70}
  N3: {type: flight, models: [FM], x: 400, y: 100, width: 150, height: 70}
  W: {type: flight, models: [FM], x: 100, y: 170, width: 150, height: 70}
  M: {type: flight, models: [FM], x: 250, y: 170, width: 150, height: 70}
  E: {type: flight, models: [FM], x: 400, y: 170, width: 150, height: 70}
  S1: {type: flight, models: [FM], x: 100, y: 240, width: 150, height: 70}
  S2: {type: flight, models: [FM], x: 250, y: 240, width: 150, height: 70}
  S3: {type: flight, models: [FM], x: 400, y: 240, width: 150, height: 70}
  Z: {type: flight, models: [FM], x: 900, y: 170, width: 150, height: 70}
interfaces:
- {id: IF-1, from: M, to: Z, name: M to Z, type: data}
- {id: IF-2, from: N1, to: N2, name: N1 to N2, type: power}
"""

APART = (
    "\n".join(  # the same blocks with a gap of 60 between them
        line.replace(", x: 100,", ", x: 100,")
        .replace(", x: 250,", ", x: 310,")
        .replace(", x: 400,", ", x: 520,")
        .replace(", y: 170,", ", y: 230,")
        .replace(", y: 240,", ", y: 360,")
        if line.startswith("  ") and "Z:" not in line
        else line
        for line in TOUCHING.splitlines()
    )
    + "\n"
)


def _folder(tmp_path: Path, text: str, name: str = "d") -> Path:
    folder = tmp_path / name
    folder.mkdir()
    (folder / "system.blocks.yaml").write_text(text, encoding="utf-8")
    return folder


def test_a_line_with_no_way_around_gets_a_notice(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = _folder(tmp_path, TOUCHING)
    d = load_blocks(blocks_path(folder))
    hidden = hidden_lines(d)
    assert [(i, b) for i, b, _ in hidden] == [("IF-1", "E")]  # M is closed in by 8 blocks
    assert main(["blocks", "export", "--svg", str(folder), "-o", str(tmp_path / "out")]) == 0
    out = capsys.readouterr().out
    assert "notice: IF-1 passes behind E at " in out
    assert "No way around was found" in out


def test_lines_with_a_way_around_get_no_notice(tmp_path: Path) -> None:
    d = load_blocks(blocks_path(_folder(tmp_path, APART)))
    assert hidden_lines(d) == []
    for example in (EXAMPLES / "flatsat", EXAMPLES / "project"):
        diagram = load_blocks(blocks_path(example), project_types(example / "config"))
        assert hidden_lines(diagram) == [], example.name


def test_straight_lines_get_no_notice(tmp_path: Path) -> None:
    d = load_blocks(blocks_path(_folder(tmp_path, TOUCHING.replace("lines: right-angle\n", ""))))
    assert hidden_lines(d) == []  # a straight line runs from block to block by design


def test_the_check_of_the_system_tab_names_a_hidden_line(tmp_path: Path, qtbot: object) -> None:
    from hds.gui import strings as S
    from hds.gui.block_editor import BlockEditor

    folder = _folder(tmp_path, TOUCHING)
    editor = BlockEditor(folder, lock_files=False)
    qtbot.addWidget(editor)  # type: ignore[attr-defined]
    editor.load()
    text = editor.check_text()
    assert S.BLK_CHECK_HEAD_HIDDEN.format(link="IF-1", block="E") in text
    assert "IF-1 passes behind E at " in text
    assert editor.check_status == "warning"


# ---- VAL3-03: blocks that touch or overlap ----
def test_blocks_that_touch_or_overlap_are_a_warning(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    overlap = TOUCHING.replace("x: 900, y: 170", "x: 500, y: 200")  # Z over E
    d = load_blocks(blocks_path(_folder(tmp_path, overlap)))
    text = {p.target: p.message for p in d.check() if p.code == "blocks-touch"}
    assert {p.severity for p in d.check() if p.code == "blocks-touch"} == {"warning"}
    assert text["E / Z"].startswith("the blocks E and Z overlap")
    assert text["N1 / N2"].startswith("the blocks N1 and N2 touch")
    assert text["N1 / M"].startswith("the blocks N1 and M touch")  # at a corner
    assert text["S3 / Z"].startswith("the blocks S3 and Z overlap")
    assert len(text) == 12 + 8 + 2  # the sides and corners of the grid, Z over E and S3
    main(["blocks", "check", str(tmp_path / "d")])
    assert "WARNING blocks-touch N1 / N2: the blocks N1 and N2 touch" in capsys.readouterr().out


def test_blocks_apart_or_placed_by_hds_are_no_warning(tmp_path: Path) -> None:
    d = load_blocks(blocks_path(_folder(tmp_path, APART)))
    assert not [p for p in d.check() if p.code == "blocks-touch"]
    unplaced = "\n".join(
        line.split(", x:")[0] + "}" if line.startswith("  ") and ", x:" in line else line
        for line in TOUCHING.splitlines()
    )
    d = load_blocks(blocks_path(_folder(tmp_path, unplaced + "\n", "auto")))
    assert not [p for p in d.check() if p.code == "blocks-touch"]
    for example in (EXAMPLES / "flatsat", EXAMPLES / "project"):
        diagram = load_blocks(blocks_path(example), project_types(example / "config"))
        assert not [p for p in diagram.check() if p.code == "blocks-touch"], example.name


# ---- VAL3-02: a jump keeps off a block beside the run ----
def _arc(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
    return points[1:-1]


def test_a_jump_beside_a_block_goes_to_the_other_side() -> None:
    p, q = (0.0, 405.0), (200.0, 405.0)  # a level run 4 px under a block (allsides, gen150)
    hops = [(100.0, JUMP)]
    free = _jump_points(p, q, hops)
    assert min(y for _, y in free) == pytest.approx(405.0 - JUMP)  # to the top, as before
    block = Box(50.0, 345.0, 150.0, 56.0)  # bottom at y = 401
    moved = _jump_points(p, q, hops, [block])
    assert max(y for _, y in _arc(moved)) == pytest.approx(405.0 + JUMP)  # to the bottom
    assert all(y >= 405.0 - 1e-9 for _, y in moved)


def test_a_jump_between_two_blocks_is_made_lower() -> None:
    p, q = (0.0, 405.0), (200.0, 405.0)
    above, below = Box(50.0, 345.0, 150.0, 56.0), Box(50.0, 409.0, 150.0, 56.0)  # 4 px each
    points = _jump_points(p, q, [(100.0, JUMP)], [above, below])
    height = max(abs(y - 405.0) for _, y in points)
    assert 0 < height <= 4.0 - JUMP_CLEAR + 1e-9
    for x, y in _arc(points):
        for b in (above, below):
            assert not (b.x < x < b.x + b.width and b.y < y < b.y + b.height)


def _all_sides(folder: Path) -> None:
    """The diagram `allsides` of the validation (one hub, 12 blocks around it, 26 links)."""
    types = ["data", "power", "discrete", "analog", "rf", "other"]
    out = ["format: 1", "title: Ports on all sides (EXAMPLE)", "lines: right-angle", "blocks:"]
    out.append("  HUB: {type: flight, models: [FM], x: 500, y: 400, width: 150, height: 70}")
    around = [(-400, -250), (0, -250), (400, -250), (-400, 0), (400, 0), (-400, 250), (0, 250)]
    around += [(400, 250), (-200, -250), (200, 250), (-400, 125), (400, -125)]
    links = []
    for i, (dx, dy) in enumerate(around, 1):
        out.append(f"  P{i}: {{type: egse, x: {500 + dx}, y: {400 + dy}, width: 150, height: 70}}")
        links += [("HUB", f"P{i}", types[i % 6]), ("HUB", f"P{i}", "power")]
    links += [("P1", "P2", "data"), ("P6", "P7", "data")]
    out.append("interfaces:")
    for n, (a, b, t) in enumerate(links, 1):
        out.append(f"- {{id: IF-{n}, from: {a}, to: {b}, name: L{n} {t}, type: {t}}}")
    folder.mkdir()
    (folder / "system.blocks.yaml").write_text("\n".join(out) + "\n", encoding="utf-8")


def test_no_jump_of_allsides_comes_into_a_block(tmp_path: Path) -> None:
    from hds.block_outputs.base import Line, Rect
    from hds.block_outputs.picture import drawing

    folder = tmp_path / "allsides"
    _all_sides(folder)
    shapes = drawing(load_blocks(blocks_path(folder))).shapes
    boxes: dict[str, Rect] = {}
    for s in shapes:
        if isinstance(s, Rect) and (s.key or "").startswith("block:"):
            kept = boxes.get(str(s.key))
            if kept is None or s.width * s.height > kept.width * kept.height:
                boxes[str(s.key)] = s
    assert len(boxes) == 13
    for line in (s for s in shapes if isinstance(s, Line)):
        for x, y in line.points:
            for b in boxes.values():
                inside = (
                    b.x + 0.5 < x < b.x + b.width - 0.5 and b.y + 0.5 < y < b.y + b.height - 0.5
                )
                assert not inside, (line.key, b.key, x, y)


# ---- clean diagrams keep their bytes ----
def _generated(folder: Path) -> None:
    """gen16 of the validation: 10 blocks, 16 seeded links, HDS places the blocks."""
    rnd = random.Random(16)
    types = ["data", "power", "discrete", "analog", "rf", "other"]
    subs = {"S1": {}}
    out = ["format: 1", "title: Generated 16 links (G-01)", "lines: right-angle", "subsystems:"]
    out += [f"  {name}: {{}}" for name in subs]
    out.append("blocks:")
    names = []
    for i in range(1, 11):
        sub = f", subsystem: S{rnd.randint(1, 1)}" if rnd.random() < 0.7 else ""
        out.append(f"  U{i}: {{type: flight, models: [FM]{sub}}}")
        names.append(f"U{i}")
    out.append("interfaces:")
    for n in range(1, 17):
        a, b = rnd.sample(names, 2)
        t = rnd.choice(types)
        out.append(f"- {{id: IF-{n}, from: {a}, to: {b}, name: L{n} {t}, type: {t}}}")
    folder.mkdir()
    (folder / "system.blocks.yaml").write_text("\n".join(out) + "\n", encoding="utf-8")


# SHA-256 of the SVG written by HDS 6.45.0 (master 89da6d0), before these fixes
CLEAN = {
    "flatsat": "7b45a5372d0b6441776efb2a09f5cc0c4a0d459711ab34e57a5477310891fdb9",
    "project": "4865cb964ff8d482a447f4c34cc21a8444782d8d073cc980544fd87181f8febe",
    "example": "49209855d246f2e62df326141cb5c86e6d105ab63a43afe48e21a76dc65598e0",
    "gen16": "2b4f96b0f108814f94b1550721b1a66af36b7b19e4b2acf6e97ee326a552bb75",
}


def _clean_folder(name: str, tmp_path: Path) -> Path:
    if name in ("flatsat", "project"):
        folder = tmp_path / name
        shutil.copytree(EXAMPLES / name, folder)
        return folder
    if name == "example":
        folder = tmp_path / name
        folder.mkdir()
        text = (EXAMPLES / "system.blocks.yaml").read_text(encoding="utf-8")
        text = text.replace("\nblocks:", "\nlines: right-angle\nblocks:", 1)
        (folder / "system.blocks.yaml").write_text(text, encoding="utf-8")
        return folder
    folder = tmp_path / name
    _generated(folder)
    return folder


@pytest.mark.parametrize("name", list(CLEAN))
def test_clean_diagrams_keep_the_bytes_of_their_svg(name: str, tmp_path: Path) -> None:
    folder = _clean_folder(name, tmp_path)
    d = load_blocks(blocks_path(folder), project_types(folder / "config"))
    path = write_drawing(d, tmp_path / f"{name}.svg")
    assert hashlib.sha256(path.read_bytes()).hexdigest() == CLEAN[name]


# ---- VAL3-13: two linked blocks on one place ----
ONE_PLACE = """\
format: 1
title: One place (EXAMPLE)
lines: right-angle
blocks:
  A: {type: flight, models: [FM], x: 330, y: 390, width: 150, height: 70}
  B: {type: flight, models: [FM], x: 330, y: 390, width: 150, height: 70}
  C: {type: flight, models: [FM], x: 700, y: 390, width: 150, height: 70}
interfaces:
- {id: IF-1, from: A, to: B, name: A to B, type: data}
- {id: IF-2, from: B, to: A, name: B to A, type: power}
- {id: IF-3, from: A, to: C, name: A to C, type: data}
"""


@pytest.mark.parametrize("lines", ["right-angle", "straight"])
def test_two_linked_blocks_on_one_place_draw(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], lines: str
) -> None:
    folder = _folder(tmp_path, ONE_PLACE.replace("right-angle", lines))
    out = tmp_path / "out"
    assert main(["blocks", "export", "--svg", "--png", str(folder), "-o", str(out)]) == 0
    assert (out / "system.blocks.svg").is_file() and (out / "system.blocks.png").is_file()
    # a line is never said to pass behind its own blocks
    assert "passes behind" not in capsys.readouterr().out
    assert hidden_lines(load_blocks(blocks_path(folder))) == []


def test_two_blocks_on_one_place_are_a_warning(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    d = load_blocks(blocks_path(_folder(tmp_path, ONE_PLACE)))
    found = [(p.code, p.target) for p in d.check() if p.code.startswith("blocks-")]
    assert found == [("blocks-one-place", "A / B")]
    main(["blocks", "check", str(tmp_path / "d")])
    assert "the blocks A and B are on one place" in capsys.readouterr().out
