# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The text of the block diagram file is written piece by piece (speed audit R220, after LAG-01):
each change on the System tab wrote the whole file text again (0.03 s for 150 links, 0.09 s for
400), now only the lines of the entries that changed (about 1-2 ms). The text is the text of the
file written in one go, byte for byte, here for random diagrams with awkward names and notes
(quotes, colons, YAML words, long and non-ASCII text, line breaks) and for generated ones."""

from __future__ import annotations

import importlib
import random
import sys
from dataclasses import replace
from pathlib import Path

import pytest
import yaml

import hds.blocks.files as files
from hds.blocks import FILE_NAME, BlocksError, blocks_from_text, dump_blocks

ROOT = Path(__file__).resolve().parents[1]
AWKWARD = [
    "Č Ω µ °C", "naïve — dash", "emoji 🚀", "it's", 'say "hi"', "a: b", "# hash", " lead",
    "trail ", "yes", "no", "null", "~", "007", "1e3", "0x1F", "-", "- x", "[x]", "{y}", "a,b",
    "*star", "&amp", "!bang", "%pc", "@at", "`tick`", "line\nbreak", "two\n\nbreaks", "tab\tx",
    "back\\slash", "", " ".join(["word"] * 300), "a" * 1200, "\u00a0nbsp", "é\u0301", "true",
    "On", "=", "<<", "?q", "|pipe", ">gt", "1.5", "-3", ".inf", "2026-12-26", "12:30", "a #b",
    "x" * 129,
]  # fmt: skip


def _random_text(rng: random.Random) -> str:
    """The text of a random diagram file (EXAMPLE data)."""
    subsystems = {
        f"{rng.choice(AWKWARD)} S{k}".replace("\n", " "): {} for k in range(rng.randint(0, 2))
    }
    blocks: dict[str, dict[str, object]] = {}
    for n in range(rng.randint(1, 6)):
        name = f"B{n}" if rng.random() < 0.5 else f"{rng.choice(AWKWARD)} {n}".replace("\n", " ")
        entry: dict[str, object] = {"type": rng.choice(["flight", "egse"]), "models": ["FM"]}
        if rng.random() < 0.7:
            entry["notes"] = rng.choice(AWKWARD)
        if subsystems and rng.random() < 0.4:
            entry["subsystem"] = rng.choice(list(subsystems))
        if rng.random() < 0.5:
            entry.update(x=rng.choice([0, 12.5, -3]), y=rng.randint(0, 900), width=160, height=80)
        blocks[name] = entry
    names = list(blocks)
    links = [
        {
            "id": f"IF-{k}",
            "from": rng.choice(names),
            "to": rng.choice(names),
            "name": rng.choice(AWKWARD) or "link",
            "type": rng.choice(["data", "power"]),
            **({"route": [[rng.randint(0, 500), 2.5]]} if rng.random() < 0.3 else {}),
        }
        for k in range(rng.randint(0, 5))
    ]
    data: dict[str, object] = {"format": 1, "title": rng.choice(AWKWARD)}
    if rng.random() < 0.4:
        data["lines"] = "right-angle"
    if subsystems:
        data["subsystems"] = subsystems
    data["blocks"] = blocks
    if links:
        data["interfaces"] = links
    return yaml.safe_dump(data, allow_unicode=True, sort_keys=False)


@pytest.mark.parametrize("seed", range(4))
def test_the_text_written_in_pieces_is_the_text_written_at_once(seed: int) -> None:
    rng = random.Random(seed)
    checked = 0
    for _ in range(80):
        try:
            diagram = blocks_from_text(Path(FILE_NAME), _random_text(rng))
        except BlocksError:
            continue
        assert files._dump(diagram) == files._dump_whole(diagram)
        checked += 1
    assert checked > 40


def test_a_moved_block_writes_the_same_text_as_at_once() -> None:
    here = str(ROOT / "tests")
    if here not in sys.path:
        sys.path.insert(0, here)
    gen = importlib.import_module("project_generator")
    data = gen.diagram(gen.Size(blocks=40, subsystems=4, harnesses=10, pairs=0, open=50))
    diagram = blocks_from_text(Path(FILE_NAME), yaml.safe_dump(data, sort_keys=False))
    assert dump_blocks(diagram) == files._dump_whole(diagram)
    blocks = list(diagram.blocks)
    box = blocks[7].box
    assert box is not None
    blocks[7] = replace(blocks[7], box=replace(box, x=box.x + 20))
    moved = replace(diagram, blocks=type(diagram.blocks)(blocks))
    assert dump_blocks(moved) == files._dump_whole(moved)
