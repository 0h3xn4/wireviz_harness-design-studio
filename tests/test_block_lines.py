# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Right-angle lines in the block diagram (`lines: right-angle` of `system.blocks.yaml`,
`hds.block_outputs`): each interface line is made of horizontal and vertical runs that go around
the blocks; `lines: straight`, and a file without the key, draw as before.

What a person relies on: no line passes behind a block that it does not join (it would look like
a link to that block), the ends on one side of a block stay apart (each its own port), a label
is never cut off at the edge of the picture, the same file gives the same bytes, and the choice
is a look that `blocks diff` does not list as a change of the plan."""

from __future__ import annotations

import copy
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

import pytest
import yaml

from hds import schema
from hds.block_changes import compare
from hds.block_edit import placed
from hds.block_outputs import SPREAD, Line, Text, drawing, layout, svg, text_width
from hds.block_outputs.routes import _lines
from hds.blocks import (
    FILE_NAME,
    LINE_STYLES,
    RIGHT_ANGLE,
    STRAIGHT,
    Block,
    BlocksError,
    Box,
    Diagram,
    Interface,
    dump_blocks,
    load_blocks,
)
from hds.cli import main

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "src" / "hds" / "examples"
DIAGRAMS = {
    "satellite": EXAMPLES / FILE_NAME,
    "project": EXAMPLES / "project" / FILE_NAME,
    "flatsat": EXAMPLES / "flatsat" / FILE_NAME,
}


def _square(path: Path, routes: bool = True) -> Diagram:
    d = replace(load_blocks(path), lines=RIGHT_ANGLE)
    if not routes:
        d = replace(d, interfaces=tuple(replace(i, route=()) for i in d.interfaces))
    return d


def _behind(p: tuple[float, float], q: tuple[float, float], box: Box) -> bool:
    """True when the run from `p` to `q` passes through the inside of `box`."""
    x0, y0, x1, y1 = box.x + 1, box.y + 1, box.x + box.width - 1, box.y + box.height - 1
    if p[1] == q[1]:
        lo, hi = sorted((p[0], q[0]))
        return y0 < p[1] < y1 and lo < x1 and hi > x0
    lo, hi = sorted((p[1], q[1]))
    return x0 < p[0] < x1 and lo < y1 and hi > y0


CASES = [
    pytest.param(path, routes, id=f"{name}{'' if routes else '-no-routes'}")
    for name, path in DIAGRAMS.items()
    for routes in (True, False)
    if routes or name == "flatsat"  # only the flatsat example has routes in its file
]


# ---- the file -----------------------------------------------------------------------------------
def test_the_lines_key_reads_and_writes_and_an_old_file_stays_byte_for_byte() -> None:
    raw = {"format": 1, "lines": "right-angle", "blocks": {"A": {"type": "egse"}}}
    d = Diagram.from_dict(raw)
    assert d.lines == RIGHT_ANGLE
    assert "lines: right-angle" in dump_blocks(d)
    assert Diagram.from_dict(yaml.safe_load(dump_blocks(d))) == d
    assert Diagram.from_dict({"format": 1, "lines": "straight"}).lines == STRAIGHT
    # a file of an older version: no key, straight lines, and no key is written back
    text = (EXAMPLES / FILE_NAME).read_text(encoding="utf-8")
    old = load_blocks(EXAMPLES / FILE_NAME)
    assert old.lines == STRAIGHT and "lines:" not in text and "lines:" not in dump_blocks(old)
    assert LINE_STYLES == (STRAIGHT, RIGHT_ANGLE)


@pytest.mark.parametrize("value", ["diagonal", "Right-angle", "", 1, True, None, ["straight"]])
def test_a_wrong_lines_value_is_an_error_that_quotes_nothing(value: object) -> None:
    with pytest.raises(BlocksError) as err:
        Diagram.from_dict({"format": 1, "lines": value})
    assert str(err.value) == "lines: give straight or right-angle."


def test_the_schema_knows_the_lines_key() -> None:
    jsonschema = pytest.importorskip("jsonschema")
    validator = jsonschema.Draft202012Validator(schema.blocks_schema())
    base = {"format": 1, "blocks": {"A": {"type": "egse"}}}
    for value in LINE_STYLES:
        assert not list(validator.iter_errors({**base, "lines": value}))
    assert list(validator.iter_errors({**base, "lines": "diagonal"}))


def test_edits_copies_and_the_subsystem_view_keep_the_lines() -> None:
    d = replace(load_blocks(EXAMPLES / FILE_NAME), lines=RIGHT_ANGLE)
    assert d.add_block(Block("New", "egse")).lines == RIGHT_ANGLE
    assert d.rename("OBC", "OBC-A").lines == RIGHT_ANGLE
    assert d.part(["Avionics"]).lines == RIGHT_ANGLE
    assert d.paste(d.part(["OBC"]), 10, 10)[0].lines == RIGHT_ANGLE
    assert placed(d).lines == RIGHT_ANGLE
    view = drawing(d, subsystem="Power")
    lines = [s for s in view.shapes if isinstance(s, Line)]
    assert lines and all(_square_line(_without_jumps(s.points)) for s in lines)


def test_blocks_diff_does_not_list_the_lines() -> None:
    old = load_blocks(EXAMPLES / FILE_NAME)
    assert compare(".", "HEAD", old, replace(old, lines=RIGHT_ANGLE)).items == ()


# ---- the drawing --------------------------------------------------------------------------------
def _square_line(points: tuple[tuple[float, float], ...] | list[tuple[float, float]]) -> bool:
    return all(
        abs(p[0] - q[0]) < 1e-6 or abs(p[1] - q[1]) < 1e-6
        for p, q in zip(points, points[1:], strict=False)
    )


def _without_jumps(points: Sequence[tuple[float, float]]) -> list[tuple[float, float]]:
    """The points of a drawn line without its jumps over crossing lines (tests/test_block_jumps.py):
    the points at a slanted step are left out."""

    def slanted(p: tuple[float, float], q: tuple[float, float]) -> bool:
        return abs(p[0] - q[0]) > 1e-6 and abs(p[1] - q[1]) > 1e-6

    keep = [points[0]]
    for k in range(1, len(points) - 1):
        if not (slanted(points[k - 1], points[k]) or slanted(points[k], points[k + 1])):
            keep.append(points[k])
    return [*keep, points[-1]]


@pytest.mark.parametrize(("path", "routes"), CASES)
def test_right_angle_lines_have_only_level_and_upright_runs(path: Path, routes: bool) -> None:
    d = _square(path, routes)
    lines = _lines(d, layout(d))
    assert len(lines) == len(d.interfaces)
    for i, pts, _ in lines:
        assert len(pts) >= 2 and _square_line(pts), (i.id, pts)
    # and the same in the shapes that the canvas, the SVG and the PNG draw
    for s in drawing(d).shapes:
        if isinstance(s, Line):
            assert _square_line(_without_jumps(s.points)), s


@pytest.mark.parametrize(("path", "routes"), CASES)
def test_no_right_angle_line_passes_behind_a_block(path: Path, routes: bool) -> None:
    d = _square(path, routes)
    boxes = layout(d)
    for i, pts, _ in _lines(d, boxes):
        for b in d.blocks:
            for p, q in zip(pts, pts[1:], strict=False):
                assert not _behind(p, q, boxes[b.name]), (i.id, b.name, p, q)


def _side_of(name: str, box: Box, p: tuple[float, float]) -> tuple[str, str, float] | None:
    """The side of `box` that the point `p` is on, and where along it; None: not on it."""
    x, y = p
    on_x = box.x - 1e-6 <= x <= box.x + box.width + 1e-6
    on_y = box.y - 1e-6 <= y <= box.y + box.height + 1e-6
    for side, at, edge, where in (
        ("left", y, abs(x - box.x), on_y),
        ("right", y, abs(x - box.x - box.width), on_y),
        ("top", x, abs(y - box.y), on_x),
        ("bottom", x, abs(y - box.y - box.height), on_x),
    ):
        if edge < 1e-6 and where:
            return name, side, at
    return None


@pytest.mark.parametrize(("path", "routes"), [c for c in CASES if not c.values[1]])
def test_the_line_ends_on_one_side_of_a_block_stay_apart(path: Path, routes: bool) -> None:
    d = _square(path, routes)
    boxes = layout(d)
    ends: dict[tuple[str, str], list[float]] = {}
    for i, pts, _ in _lines(d, boxes):
        for p in (pts[0], pts[-1]):  # (a line may run from its "to" block)
            name, side, at = next(e for n in i.ends if (e := _side_of(n, boxes[n], p)))
            ends.setdefault((name, side), []).append(at)
    for (name, side), places in ends.items():
        places.sort()
        gaps = [b - a for a, b in zip(places, places[1:], strict=False)]
        assert all(g >= SPREAD - 1e-6 for g in gaps), (name, side, places)


def test_a_pair_with_several_links_gets_lines_side_by_side() -> None:
    d = Diagram(
        blocks=(
            Block("OBC", "flight", ("FM",), box=Box(0, 0, 150, 56)),
            Block("Payload", "flight", ("FM",), box=Box(400, 200, 150, 56)),
        ),
        interfaces=tuple(
            Interface(f"IF-{n}", "OBC", "Payload", f"Link {n}", "data") for n in (1, 2, 3)
        ),
        lines=RIGHT_ANGLE,
    )
    lines = _lines(d, layout(d))
    runs = {tuple(pts) for _, pts, _ in lines}
    assert len(runs) == 3
    # the ends on one side of the OBC are SPREAD apart (R254: the lines may leave by more than
    # one side, nested so that none crosses another)
    ends: dict[str, list[float]] = {}
    for _, pts, _ in lines:
        (x, y), (nx, _ny) = pts[0], pts[1]
        side, at = ("right", y) if x == 150 and nx > x else ("bottom", x) if y == 56 else ("?", 0)
        ends.setdefault(side, []).append(at)
    assert "?" not in ends
    for found in ends.values():
        found.sort()
        assert all(b - a >= SPREAD for a, b in zip(found, found[1:], strict=False))
    for n, (_, a, _) in enumerate(lines):
        for _, b, _ in lines[n + 1 :]:
            for (p, q), (r, t) in (
                (u, v) for u in zip(a, a[1:], strict=False) for v in zip(b, b[1:], strict=False)
            ):
                level, upright = (p, q), (r, t)
                if p[1] != q[1]:
                    level, upright = (r, t), (p, q)
                if level[0][1] != level[1][1] or upright[0][0] != upright[1][0]:
                    continue
                x0, x1 = sorted((level[0][0], level[1][0]))
                y0, y1 = sorted((upright[0][1], upright[1][1]))
                assert not (x0 < upright[0][0] < x1 and y0 < level[0][1] < y1)


def test_two_facing_blocks_get_one_straight_run() -> None:
    d = Diagram(
        blocks=(
            Block("A", "egse", box=Box(0, 0, 150, 56)),
            Block("B", "egse", box=Box(400, 10, 150, 56)),
        ),
        interfaces=(Interface("IF-1", "A", "B", "Power", "power"),),
        lines=RIGHT_ANGLE,
    )
    ((_, pts, _),) = _lines(d, layout(d))
    assert len(pts) == 2 and pts[0][1] == pts[1][1] and {pts[0][0], pts[1][0]} == {150, 400}


def test_a_line_goes_around_a_block_between_its_two_blocks() -> None:
    """Three blocks in a row: the line from the first to the third does not run behind the
    middle one (the straight line does)."""
    row = [Block(n, "egse", box=Box(x, 0, 150, 56)) for n, x in (("A", 0), ("M", 300), ("C", 600))]
    d = Diagram(blocks=tuple(row), interfaces=(Interface("IF-1", "A", "C", "Data", "data"),))
    middle = layout(d)["M"]
    ((_, straight, _),) = _lines(d, layout(d))
    assert _behind(straight[0], straight[-1], middle)
    ((_, pts, _),) = _lines(replace(d, lines=RIGHT_ANGLE), layout(d))
    assert _square_line(pts) and len(pts) > 2
    assert not any(_behind(p, q, middle) for p, q in zip(pts, pts[1:], strict=False))


def test_a_label_is_never_cut_off_at_the_edge_of_the_picture() -> None:
    for path in DIAGRAMS.values():
        dr = drawing(_square(path, routes=False))
        for s in dr.shapes:
            if isinstance(s, Text) and s.anchor == "middle":
                half = text_width(s.text, s.size) / 2
                assert s.x - half >= 0 and s.x + half <= dr.width, (path, s.text)


def test_the_same_file_gives_the_same_bytes_and_straight_stays_as_before() -> None:
    d = _square(DIAGRAMS["satellite"], routes=False)
    assert svg(d) == svg(replace(d))
    assert svg(d) != svg(replace(d, lines=STRAIGHT))
    # the straight drawing is the golden picture (tests/test_block_subsystem.py; since 6.23 with
    # the jumps where two lines cross)
    golden = (ROOT / "tests" / "fixtures" / "blocks" / "example.svg").read_text(encoding="utf-8")
    assert svg(load_blocks(DIAGRAMS["satellite"])) == golden


def test_blocks_export_follows_the_file(tmp_path: Path) -> None:
    folder = tmp_path / "p"
    folder.mkdir()
    raw = yaml.safe_load((EXAMPLES / FILE_NAME).read_text(encoding="utf-8"))
    for style in LINE_STYLES:
        data = copy.deepcopy(raw)
        data["lines"] = style
        (folder / FILE_NAME).write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
        assert main(["blocks", "export", str(folder), "--svg"]) == 0
        out = (folder / "system.blocks.svg").read_text(encoding="utf-8")
        assert out == svg(Diagram.from_dict(data))
