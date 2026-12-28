# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The same block diagram file is parsed once when two parts of the Workbench read it one after
the other (LAG4-03: the Inspector and the System tab each read the diagram of the project when a
harness file opens, 90 ms each for 400 links in a Linux container). The diagram is the one a
fresh read gives; a changed file, another file or a file that cannot be read is read as before.
All values are EXAMPLE data."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

import hds.blocks.files as bf
from hds.blocks import BlocksError, Diagram, load_blocks

EXAMPLE = Path(__file__).resolve().parents[1] / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    out = tmp_path / "flatsat"
    shutil.copytree(EXAMPLE, out)
    return out


class _Parses:
    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.count = 0
        self.real = Diagram.from_dict
        monkeypatch.setattr(bf.Diagram, "from_dict", self)

    def __call__(self, data: object) -> Diagram:
        self.count += 1
        return self.real(data)  # type: ignore[arg-type]


def _fresh(path: Path) -> Diagram:
    bf._last_read = None
    return load_blocks(path)


def test_the_same_file_twice_is_parsed_once_and_equals_a_fresh_read(
    folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-PERF-121: a second read of an unchanged file takes the diagram of the first; both equal
    a fresh read, with the types of the project, and their file text is the same."""
    path = folder / "system.blocks.yaml"
    fresh = _fresh(path)
    bf._last_read = None
    parses = _Parses(monkeypatch)
    first, second = load_blocks(path), load_blocks(path)
    assert parses.count == 1
    assert first == second == fresh
    assert first.to_dict() == second.to_dict() == fresh.to_dict()
    assert first.types == fresh.types and second.check() == fresh.check()


def test_a_changed_file_is_read_again(folder: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """R-PERF-121: a file whose text changed is parsed again, and so is the text of before in
    another folder (only the last text read is kept)."""
    path = folder / "system.blocks.yaml"
    load_blocks(path)
    parses = _Parses(monkeypatch)
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace("title: ", "title: Changed ", 1), encoding="utf-8")
    changed = load_blocks(path)
    assert parses.count == 1 and changed.title is not None and changed.title.startswith("Changed")
    other = folder / "copy" / "system.blocks.yaml"
    other.parent.mkdir()
    other.write_text(text, encoding="utf-8")
    load_blocks(other, changed.types)
    assert parses.count == 2


def test_a_file_that_cannot_be_read_still_says_why(folder: Path) -> None:
    """R-PERF-121: an error is not kept: the same broken text says the same each time."""
    path = folder / "system.blocks.yaml"
    load_blocks(path)
    path.write_text("blocks: [\n", encoding="utf-8")
    for _ in range(2):
        with pytest.raises(BlocksError) as raised:
            load_blocks(path)
        assert "system.blocks.yaml" in str(raised.value)
