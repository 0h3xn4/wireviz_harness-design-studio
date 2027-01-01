# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""SPD-06 (b) (speed audit of 6.43.1): after a block moved in a big block diagram, the labels of
its lines took 1.7 s (400 links) to 6.3 s (658 links, one big diagram) to be placed again. The
label places are now tested in groups (the places of a label above and below its line share
their cells), the memo of a label is compared in a shorter form, and a label whose cells held
the same in the last drawing, where nothing that changed since touches them, keeps its place
without comparing its cells again.

Nothing that is drawn changes: `DRAWINGS` holds the SHA-256 of the SVG of generated diagrams
with many crossing lines (straight and right-angle), each drawn after the one before (moves,
undo, another diagram, a subsystem view, other link states), as 6.43.1 drew them. A deliberate
change of the drawing refreshes them with
`HDS_UPDATE_GOLDEN=1 pytest tests/test_spd06_labels.py`."""

from __future__ import annotations

import hashlib
import importlib
import json
import math
import os
import random
import sys
from dataclasses import replace
from pathlib import Path
from types import ModuleType

import pytest
import yaml

import hds.block_outputs.label_cells as label_cells
import hds.block_outputs.labels as labels
from hds.block_outputs import DONE, OPEN, LinkStatus
from hds.block_outputs.render import svg
from hds.blocks import FILE_NAME, Box, Diagram, blocks_from_text

ROOT = Path(__file__).resolve().parents[1]
DRAWINGS = ROOT / "tests" / "fixtures" / "blocks" / "spd06-drawings.json"
UPDATE = os.environ.get("HDS_UPDATE_GOLDEN") == "1"


def _project_generator() -> ModuleType:
    here = str(ROOT / "tests")
    if here not in sys.path:
        sys.path.insert(0, here)
    return importlib.import_module("project_generator")


def dense_diagram(lines: str, blocks: int, links: int, subsystems: int = 3) -> Diagram:
    """A generated diagram (`tests/project_generator.py`) with more links than blocks, so that
    many lines cross (the crossings are boxes that the labels keep off)."""
    gen = _project_generator()
    size = gen.Size(blocks=blocks, subsystems=subsystems, harnesses=10, pairs=0, open=links - 10)
    data = gen.diagram(size)
    if lines == "right-angle":
        data["lines"] = "right-angle"
    return blocks_from_text(Path(FILE_NAME), yaml.safe_dump(data, sort_keys=False))


def status_of(diagram: Diagram, salt: int = 0) -> dict[str, LinkStatus]:
    """Two of three links built by a harness (a name on the line), the rest open; every
    seventh in the open harness, and box connectors at the ends of most (R30). `salt` gives
    other states and texts (other label widths)."""
    ends = ("J1", "J12 power", "P3", "X", "CONNECTOR-LONG-NAME-17", "")
    return {
        i.id: LinkStatus(
            DONE if (n + salt) % 3 else OPEN,
            f"FM H{n:03d}" if (n + salt) % 3 else "",
            n % 7 == salt % 7,
            (ends[n % 6], ends[n * 5 % 6]),
        )
        for n, i in enumerate(diagram.interfaces)
    }


def moved(diagram: Diagram, k: int, dx: float, dy: float) -> Diagram:
    """`diagram` with block number `k` moved by (dx, dy)."""
    blocks = list(diagram.blocks)
    b = blocks[k]
    assert b.box is not None
    blocks[k] = replace(b, box=replace(b.box, x=b.box.x + dx, y=b.box.y + dy))
    return replace(diagram, blocks=type(diagram.blocks)(blocks))


def forget() -> None:
    labels._PLACED.clear()
    labels._SPOTS.clear()
    labels._LAST[0] = None


SIZES = {"straight": (30, 80), "right-angle": (18, 36)}


def sequence(lines: str) -> dict[str, str]:
    """The SHA-256 of the SVG of each drawing of a session: moves of blocks, an undo, another
    diagram, a subsystem view and other link states in between; each drawn after the one
    before (the places kept from it)."""
    d = dense_diagram(lines, *SIZES[lines])
    other = dense_diagram("straight", 12, 20, 1)
    sub = d.subsystems[0].name
    k, j = len(d.blocks) // 2, len(d.blocks) // 3
    once = moved(d, k, 40, -20)
    twice = moved(once, j, -35, 25)
    steps: list[tuple[str, Diagram, dict[str, LinkStatus], str | None]] = [
        ("first", d, status_of(d), None),
        ("moved", once, status_of(d), None),
        ("moved another", twice, status_of(d), None),
        ("undo", once, status_of(d), None),
        ("redo", twice, status_of(d), None),
        ("other diagram", other, status_of(other), None),
        ("moved after the other", moved(twice, k, 10, 30), status_of(d), None),
        ("subsystem", twice, status_of(d), sub),
        ("other states", twice, status_of(d, 1), None),
        ("moved with other states", moved(twice, j, 60, 0), status_of(d, 1), None),
        ("back", d, status_of(d), None),
    ]
    return {
        f"{lines} {name}": hashlib.sha256(svg(step, st, view).encode("utf-8")).hexdigest()
        for name, step, st, view in steps
    }


@pytest.mark.parametrize("lines", ["straight", "right-angle"])
def test_a_dense_diagram_is_drawn_as_before(lines: str) -> None:
    """Each drawing of the session is the SVG of 6.43.1, byte for byte."""
    forget()
    found = sequence(lines)
    known = json.loads(DRAWINGS.read_text(encoding="utf-8")) if DRAWINGS.is_file() else {}
    if UPDATE:
        known.update(found)
        DRAWINGS.write_text(json.dumps(known, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    assert DRAWINGS.is_file(), f"{DRAWINGS} is missing: run HDS_UPDATE_GOLDEN=1 pytest {__file__}"
    assert found == {k: known[k] for k in found}


@pytest.mark.parametrize("lines", ["straight", "right-angle"])
def test_the_session_draws_what_a_fresh_start_draws(lines: str) -> None:
    """Every drawing of the session is the drawing made with nothing kept."""
    forget()
    warm = sequence(lines)
    for name in warm:
        assert name.startswith(lines)
    d = dense_diagram(lines, *SIZES[lines])
    k, j = len(d.blocks) // 2, len(d.blocks) // 3
    twice = moved(moved(d, k, 40, -20), j, -35, 25)
    forget()
    assert (
        hashlib.sha256(svg(twice, status_of(d)).encode("utf-8")).hexdigest()
        == warm[f"{lines} redo"]
    )
    forget()
    last = moved(twice, j, 60, 0)
    assert (
        hashlib.sha256(svg(last, status_of(d, 1)).encode("utf-8")).hexdigest()
        == warm[f"{lines} moved with other states"]
    )


def test_a_label_kept_through_a_move_is_not_compared_again() -> None:
    """After a block moved a little, the labels whose cells nothing changed in keep their
    places without `held` (it compared the cells of every label again: 1.2 s of a 658-link
    move)."""
    d = dense_diagram("straight", *SIZES["straight"])
    status = status_of(d)
    forget()
    svg(d, status)
    held, placed = [0], [0]
    real_held, real_place = label_cells._Index.held, labels._label_place

    def counted_held(self: label_cells._Index, *args: object, **kwargs: object) -> object:
        held[0] += 1
        return real_held(self, *args, **kwargs)  # type: ignore[arg-type]

    def counted_place(*args: object, **kwargs: object) -> object:
        placed[0] += 1
        return real_place(*args, **kwargs)  # type: ignore[arg-type]

    mp = pytest.MonkeyPatch()
    try:
        mp.setattr(label_cells._Index, "held", counted_held)
        mp.setattr(labels, "_label_place", counted_place)
        svg(moved(d, 9, 3, 0), status)
    finally:
        mp.undo()
    kept = len(d.interfaces) - placed[0]
    assert kept > 0
    # one comparison for each label placed again (its new memo); of the labels kept, only
    # those whose memo the last drawing does not vouch for (6.43.1: each of them)
    assert held[0] - placed[0] < kept


def _random_boxes(rng: random.Random, n: int, size: float) -> list[Box]:
    return [
        Box(rng.uniform(0, 400), rng.uniform(0, 300), rng.uniform(2, size), rng.uniform(2, size))
        for _ in range(n)
    ]


def _edges(b: Box) -> tuple[float, float, float, float]:
    return (b.x, b.y, b.x + b.width, b.y + b.height)


def test_the_grouped_tests_decide_as_the_single_ones() -> None:
    """`free_all` and `covers` give what `free` and `covered` give for each box, and note the
    same cells (`note`, the cells of `free`)."""
    rng = random.Random(6)
    for _ in range(40):
        taken = _random_boxes(rng, 120, 60)
        index = label_cells._Index(
            taken, [[(0.0, 0.0), (400.0, 300.0)], [(0.0, 300.0), (400.0, 0.0)]]
        )
        blocks = rng.randint(0, 60)
        # places as a label has them: on, above and below its line, and beside it
        boxes = []
        for _ in range(6):
            x, y, w, h = rng.uniform(0, 400), rng.uniform(0, 300), rng.uniform(20, 90), 15.0
            boxes += [
                (x - w / 2, y + k * h / 2, x + w / 2, y + k * h / 2 + h) for k in range(-9, 9)
            ]
            boxes += [(x + k * 7.5, y, x + k * 7.5 + w, y + h) for k in range(-6, 6)]
        for lo, hi in ((0, blocks), (blocks, len(taken)), (0, len(taken)), (5, blocks + 3)):
            index.read()
            single = [index.free(e, lo, hi) for e in boxes]
            noted = index.box_reads
            index.read()
            assert index.free_all(boxes, lo, hi) == single
            index.note(boxes)
            assert index.box_reads == noted
        index.read()
        single_areas = [index.covered(e, blocks, len(taken)) for e in boxes]
        noted = index.box_reads
        index.read()
        assert index.covers(boxes, blocks, len(taken)) == single_areas
        assert index.box_reads == noted
        index.reading = False


def test_the_short_memo_is_equal_when_the_long_one_is() -> None:
    """`held` tells the same boxes in the same order, the blocks among them and the runs of the
    own line apart, as the long form did."""
    rng = random.Random(3)
    lines = [[(0.0, 0.0), (100.0, 80.0), (200.0, 10.0)], [(0.0, 90.0), (300.0, 0.0)]]
    taken = _random_boxes(rng, 30, 40)
    index = label_cells._Index(taken, lines)
    cells = {(cx, cy) for cx in range(-1, 20) for cy in range(-1, 16)}
    same = index.held(cells, cells, 0, 10)
    assert label_cells._Index(list(taken), lines).held(cells, cells, 0, 10) == same
    assert index.held(cells, cells, 1, 10) != same  # the own line is another
    assert index.held(cells, cells, 0, 11) != same  # one more block
    swapped = [taken[1], taken[0], *taken[2:]]
    assert label_cells._Index(swapped, lines).held(cells, cells, 0, 10) != same  # another order
    assert label_cells._Index(taken, lines).held(cells, cells, 0, 10, same) == same
    assert label_cells._Index(swapped, lines).held(cells, cells, 0, 10, same) is None


def test_joined_spans_have_the_cells_of_their_spans() -> None:
    rng = random.Random(9)
    for _ in range(300):
        spans = [(a, a + rng.uniform(0, 50)) for a in (rng.uniform(-100, 100) for _ in range(8))]
        cells = {c for lo, hi in spans for c in label_cells._cell_range(lo, hi)}
        joined = label_cells._merged(list(spans))
        assert {c for lo, hi in joined for c in label_cells._cell_range(lo, hi)} == cells
        assert all(a[1] < b[0] for a, b in zip(joined, joined[1:], strict=False))


def _off_line_6_43_1(tries: tuple[float, ...], w: float, h: float) -> list[tuple[float, ...]]:
    """`labels._off_line` of 6.43.1: all far places, sorted by their distance."""
    far = [(t, 0.0, k * h / 2 * sign) for k in range(5, 25) for sign in (-1, 1) for t in tries]
    far += [
        (t, (w / 2 + k * h / 2) * sign, 0.0)
        for k in range(1, 13)
        for sign in (-1, 1)
        for t in tries
    ]
    return sorted(far, key=lambda place: math.hypot(place[1], place[2]))


def test_the_far_places_come_in_the_order_of_6_43_1() -> None:
    """The shifts are sorted once and taken at each part of the line: the same order as the
    sort of all places, also where a place beside the line is as far as one above it."""
    rng = random.Random(12)
    steps = [0.5 + k * 0.05 * sign for k in range(1, 10) for sign in (-1, 1)]
    for _ in range(1500):
        tries = (rng.choice([0.5, 0.25, rng.random()]), 0.5, *steps)
        h = rng.choice([15.0, 16.5, rng.uniform(5, 30)])
        w = rng.uniform(5, 300)
        if rng.random() < 0.4:  # a shift beside the line as far as one above it
            k, j = rng.randint(6, 24), rng.randint(1, 5)
            w = 2 * (k * h / 2 - j * h / 2)
        assert labels._off_line(tries, w, h) == _off_line_6_43_1(tries, w, h)
