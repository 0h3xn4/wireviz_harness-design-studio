# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""A note, a requirement ID or an own field of a block, frame or link does not compare the
harnesses with the block diagram again, and the check of a diagram is worked out once (LAG2-04,
roadmap R225: an Enter in the Notes of a block of a diagram of 400 links held the window 0.3 to
0.57 s on Windows, most of it a comparison that gave the same result). The comparison is the one
`verify` gives for the diagram as it is now, with its links. All values are EXAMPLE data."""

from __future__ import annotations

import random
from dataclasses import replace
from pathlib import Path

import pytest

import hds.block_verify as bv
import hds.blocks.model as model
from hds import block_edit
from hds.block_verify import VerifyCache
from hds.blocks import Diagram, load_blocks
from hds.connection_list import load_views

EXAMPLES = Path(__file__).resolve().parents[1] / "src" / "hds" / "examples"


def _noted(d: Diagram, rng: random.Random, n: int) -> Diagram:
    """`d` with a new note, requirement IDs and own fields on some blocks, frames and links,
    and sometimes a new title."""
    blocks = tuple(
        replace(b, notes=f"note {n}", reqs=(f"REQ-{n}",), fields=(("Mass", n),))
        if rng.random() < 0.3
        else b
        for b in d.blocks
    )
    frames = tuple(
        replace(s, notes=f"frame {n}") if rng.random() < 0.3 else s for s in d.subsystems
    )
    links = tuple(
        replace(i, notes=f"link {n}", reqs=(f"REQ-{n}",), fields=(("Length", f"{n} m"),))
        if rng.random() < 0.3
        else i
        for i in d.interfaces
    )
    title = f"Title {n}" if rng.random() < 0.3 else d.title
    return replace(d, blocks=blocks, subsystems=frames, interfaces=links, title=title)


@pytest.mark.parametrize("project", ["flatsat", "project"])
def test_a_note_gives_the_comparison_of_the_diagram_as_it_is(
    project: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-PERF-72: after each change of notes, requirement IDs, own fields or the title the kept
    comparison equals `verify` of the changed diagram (its planned links are the links of the
    changed diagram, with their notes), without comparing again; a change of what `verify`
    reads (a link renamed) compares again."""
    folder = EXAMPLES / project
    views = load_views(folder)
    d = block_edit.placed(load_blocks(folder / "system.blocks.yaml"))
    cache = VerifyCache()
    cache.verify(d, views)
    calls: list[int] = []
    real = bv.verify
    monkeypatch.setattr(bv, "verify", lambda *a, **k: calls.append(1) or real(*a, **k))
    rng = random.Random(7)
    for n in range(12):
        d = _noted(d, rng, n)
        got = cache.verify(d, views)
        assert calls == []
        assert got == real(d, views), n
        assert all(p.interface is d.interface(p.interface.id) for p in got.planned)
    first = d.interfaces[0]
    renamed = replace(d, interfaces=(replace(first, name="RENAMED"), *d.interfaces[1:]))
    assert cache.verify(renamed, views) == real(renamed, views)
    assert calls == [1]


def test_the_check_of_a_diagram_is_worked_out_once(monkeypatch: pytest.MonkeyPatch) -> None:
    """R-PERF-72: `Diagram.check()` without a library and requirements is worked out once per
    diagram and gives an equal list each time (a new list: the caller may change it); with a
    library it is worked out each time; an edit (a new diagram) is checked again."""
    d = load_blocks(EXAMPLES / "project" / "system.blocks.yaml")
    calls: list[int] = []
    real = model._block_problems
    monkeypatch.setattr(model, "_block_problems", lambda x: calls.append(1) or real(x))
    first = d.check()
    second = d.check()
    assert first == second and first is not second and len(calls) == 1
    d.check(library=["OBC"])
    assert len(calls) == 2
    edited = replace(d, title="Another (EXAMPLE)")
    assert edited.check() == first and len(calls) == 3


def test_the_reading_order_is_worked_out_once_per_diagram() -> None:
    """R-PERF-72: the order that Tab walks is worked out once for the last diagram asked; the
    same order as worked out again, a new list each time."""
    d = block_edit.placed(load_blocks(EXAMPLES / "flatsat" / "system.blocks.yaml"))
    first = block_edit.reading_order(d)
    second = block_edit.reading_order(d)
    assert first == second and first is not second
    moved = replace(d, blocks=tuple(reversed(d.blocks)))
    assert block_edit.reading_order(moved) == block_edit.base._reading_order(moved)
