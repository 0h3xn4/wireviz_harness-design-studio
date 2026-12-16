# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The line labels of the block diagram (`hds.block_outputs.drawing`) never cover a block, in the
canvas, the SVG and the PNG alike (they draw the same shapes).

What a person relies on: the name and the models of every block stay readable. A short line
between two blocks side by side has no room for its label on the line, so the label goes just
above or below it, off the blocks ("Battery line: W202" covered BOB and BATSIM in the flatsat
example with right-angle lines, 6.23.0)."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from hds.block_outputs import Rect, Text, drawing, text_width
from hds.block_verify import link_status, verify
from hds.blocks import (
    FILE_NAME,
    LINE_STYLES,
    MODELS,
    Block,
    Box,
    Diagram,
    Interface,
    load_blocks,
)
from hds.connection_list import load_views

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "src" / "hds" / "examples"
DIAGRAMS = {
    "satellite": EXAMPLES / FILE_NAME,
    "project": EXAMPLES / "project" / FILE_NAME,
    "flatsat": EXAMPLES / "flatsat" / FILE_NAME,
}


def _labels_on_blocks(diagram: Diagram, **kwargs: object) -> list[tuple[str, str]]:
    """The line labels that cover a block: (label, block key)."""
    d = drawing(diagram, **kwargs)  # type: ignore[arg-type]
    names = {i.label for i in diagram.interfaces}
    rects = [s for s in d.shapes if isinstance(s, Rect) and (s.key or "").startswith("block:")]
    out = []
    for t in d.shapes:
        if not isinstance(t, Text) or not (t.key or "").startswith("interface:"):
            continue
        if t.text.split(": ")[0] not in names and t.text not in names:
            continue  # a box connector name at a line end (inside its block on purpose)
        half, high = text_width(t.text, t.size) / 2, t.size * 1.5 / 2
        for r in rects:
            if (
                t.x - half < r.x + r.width
                and r.x < t.x + half
                and t.y - high < r.y + r.height
                and r.y < t.y + high
            ):
                out.append((t.text, str(r.key)))
    return out


def test_the_label_of_a_short_line_between_two_blocks_goes_off_the_blocks() -> None:
    near = (
        Block("BOB", "egse", box=Box(0, 0, 150, 70)),
        Block("BATSIM", "egse", box=Box(165, 0, 150, 70)),
    )
    d = Diagram(
        blocks=near, interfaces=(Interface("IF-1", "BATSIM", "BOB", "Battery line", "power"),)
    )
    for style in LINE_STYLES:
        assert _labels_on_blocks(replace(d, lines=style)) == [], style


@pytest.mark.parametrize("name", sorted(DIAGRAMS))
@pytest.mark.parametrize("style", LINE_STYLES)
def test_no_label_of_an_example_covers_a_block(name: str, style: str) -> None:
    path = DIAGRAMS[name]
    d = replace(load_blocks(path), lines=style)
    assert _labels_on_blocks(d) == []
    for sub in d.subsystems:
        assert _labels_on_blocks(d, subsystem=sub.name) == [], sub.name
    views = load_views(path.parent)
    if not views:
        return
    result = verify(d, views)
    for model in (None, *MODELS):
        assert _labels_on_blocks(d, status=link_status(result, model)) == [], model


def test_the_flatsat_battery_line_label_sits_beside_its_short_line() -> None:
    """The label goes just above or below the short line, not far away from it."""
    path = DIAGRAMS["flatsat"]
    d = load_blocks(path)
    status = link_status(verify(d, load_views(path.parent)), None)
    dr = drawing(d, status)
    dx, dy = dr.origin
    bob, batsim = (d.block(n) for n in ("BOB", "BATSIM"))
    assert bob is not None and batsim is not None and bob.box and batsim.box
    (label,) = [
        s for s in dr.shapes if isinstance(s, Text) and s.text.startswith("Battery line: W202")
    ]
    gap = (bob.box.x + bob.box.width + batsim.box.x) / 2 + dx
    assert abs(label.x - gap) < text_width(label.text, label.size)
    top, bottom = bob.box.y + dy, bob.box.y + bob.box.height + dy
    assert top - 3 * label.size <= label.y <= bottom + 3 * label.size
