# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""LAG-01 and LAG-12 (speed audit R220): the drawing of a big block diagram took 3-5 s on each
change (the label places and the right-angle lines were looked for against every other label and
line). The labels are now placed through a grid of cells, the places that nothing changed around
are kept, and the right-angle lines are found through grids of runs and blocks; the verification
of a diagram whose blocks only moved is kept, the text of a diagram is written once per change,
and the line list of the canvas once per drawing.

Nothing that is drawn or written changes: `DRAWINGS` holds the SHA-256 of the SVG of generated
diagrams (straight and right-angle lines, with a status, a halo and connector names at the line
ends) as 6.38.1 drew them, before the change (the right-angle ones as the steadier lines of R254
draw them), also after one block moved twice and back (the kept places). A deliberate change of
the drawing refreshes them with `HDS_UPDATE_GOLDEN=1 pytest tests/test_lag01_drawing.py`."""

from __future__ import annotations

import hashlib
import importlib
import json
import os
import sys
from dataclasses import replace
from pathlib import Path
from types import ModuleType

import pytest
import yaml

import hds.block_outputs.labels as labels
from hds.block_outputs import DONE, OPEN, LinkStatus
from hds.block_outputs.render import svg
from hds.block_verify import VerifyCache, verify, without_places
from hds.blocks import FILE_NAME, Diagram, blocks_from_text, dump_blocks

ROOT = Path(__file__).resolve().parents[1]
DRAWINGS = ROOT / "tests" / "fixtures" / "blocks" / "lag01-drawings.json"
UPDATE = os.environ.get("HDS_UPDATE_GOLDEN") == "1"


def _project_generator() -> ModuleType:
    here = str(ROOT / "tests")
    if here not in sys.path:
        sys.path.insert(0, here)
    return importlib.import_module("project_generator")


def big_diagram(lines: str, blocks: int = 40, links: int = 90) -> Diagram:
    """A generated diagram (`tests/project_generator.py`) of `blocks` blocks in 4 subsystems and
    `links` links, with straight or right-angle lines."""
    gen = _project_generator()
    size = gen.Size(blocks=blocks, subsystems=4, harnesses=10, pairs=0, open=links - 10)
    data = gen.diagram(size)
    if lines == "right-angle":
        data["lines"] = "right-angle"
    return blocks_from_text(Path(FILE_NAME), yaml.safe_dump(data, sort_keys=False))


def status_of(diagram: Diagram) -> dict[str, LinkStatus]:
    """Two of three links built by a harness (a name on the line), the rest open; every
    seventh in the open harness, and the box connectors at the ends of most (R30)."""
    ends = ("J1", "J12 power", "P3", "X", "CONNECTOR-LONG-NAME-17", "")
    return {
        i.id: LinkStatus(
            DONE if n % 3 else OPEN,
            f"FM H{n:03d}" if n % 3 else "",
            n % 7 == 0,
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


def sequence(lines: str) -> dict[str, str]:
    """The SHA-256 of the SVG of a diagram, after one block moved, after it moved again, and
    back at the start: each drawn after the one before (the places kept from it)."""
    d = big_diagram(lines)
    status = status_of(d)
    k = len(d.blocks) // 2
    once = moved(d, k, 40, -20)
    steps = {"first": d, "moved": once, "moved again": moved(once, k, 25, 0), "back": d}
    return {
        f"{lines} {name}": hashlib.sha256(svg(step, status).encode("utf-8")).hexdigest()
        for name, step in steps.items()
    }


def _forget_places() -> None:
    labels._PLACED.clear()
    labels._SPOTS.clear()


@pytest.mark.parametrize("lines", ["straight", "right-angle"])
def test_a_big_diagram_is_drawn_as_before(lines: str) -> None:
    """Each drawing of the sequence is the SVG of 6.38.1, byte for byte."""
    _forget_places()
    found = sequence(lines)
    known = json.loads(DRAWINGS.read_text(encoding="utf-8")) if DRAWINGS.is_file() else {}
    if UPDATE:
        known.update(found)
        DRAWINGS.write_text(json.dumps(known, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    assert DRAWINGS.is_file(), f"{DRAWINGS} is missing: run HDS_UPDATE_GOLDEN=1 pytest {__file__}"
    assert found == {k: known[k] for k in found}


def test_kept_label_places_are_the_places_found_afresh() -> None:
    """A drawing made with the places kept from the drawings before it is the drawing made with
    nothing kept."""
    d = big_diagram("straight")
    status = status_of(d)
    k = len(d.blocks) // 3
    _forget_places()
    svg(d, status)
    svg(moved(d, k, 30, 30), status)
    warm = svg(moved(d, k, 30, 45), status)
    _forget_places()
    assert svg(moved(d, k, 30, 45), status) == warm


def test_the_verification_is_kept_while_only_places_change() -> None:
    """The cache gives the verification of `verify` again for a diagram whose blocks only moved,
    and verifies again when anything else changed (here a link)."""
    d = big_diagram("straight", blocks=12, links=20)
    cache = VerifyCache()
    first = cache.verify(d, [])
    assert first == verify(d, [])
    again = moved(d, 3, 50, 0)
    assert without_places(again) == without_places(d)
    assert cache.verify(again, []) is first
    one = d.interfaces[0]
    renamed = replace(
        d, interfaces=type(d.interfaces)([replace(one, name="Renamed"), *d.interfaces[1:]])
    )
    assert cache.verify(renamed, []) is not first
    assert cache.verify(renamed, []) == verify(renamed, [])


def test_the_text_of_a_diagram_is_written_once_per_change() -> None:
    """`dump_blocks` gives the same text for the same diagram without writing it again, and a
    new text for a changed one."""
    d = big_diagram("straight", blocks=12, links=20)
    text = dump_blocks(d)
    assert dump_blocks(d) is text
    other = moved(d, 2, 10, 0)
    assert dump_blocks(other) != text
    assert dump_blocks(d) == text
