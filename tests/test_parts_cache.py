# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Saving one harness of a big project works out again only what that harness changes (LAG2-02,
roadmap R225: a save in a project of 150 harnesses compared every harness with the block diagram
again and made the free pins of every harness again, 1.4-1.9 s on Windows, 400 harnesses 3.5-4.5
s). The pins of the devices, the links of each harness, the nets and the connection list rows
are kept for each harness whose view, and the views and pairs of the harnesses that matched
inline pairs join to it, did not change. The results are the same as when all of it is worked out
again: after a save, a new pair, a pair that went, a new and a removed harness. All values are
EXAMPLE data."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

import hds.interfaces as interfaces
from hds.block_verify import PartsCache, view_parts
from hds.connection_list import ProjectNets, ViewCache, connection_list
from hds.free_pins import FreePinsCache, block_names, free_pins, free_pins_of
from hds.mate_sheet import box_pin_lists

FLATSAT = Path(__file__).resolve().parents[1] / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    out = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, out)
    return out


class Counted:
    """`_pins_of` of `hds.interfaces` that keeps the harnesses it was called for."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.real = interfaces._pins_of
        self.calls: list[str] = []
        monkeypatch.setattr(interfaces, "_pins_of", self)

    def __call__(self, project: object, harness: str) -> object:
        self.calls.append(harness)
        return self.real(project, harness)  # type: ignore[arg-type]


def _edit(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def _steps(folder: Path) -> list[tuple[str, object]]:
    """Changes of the folder, one after the other: what the person does between two saves."""
    w101 = folder / "W101.meta.yaml"
    w204 = folder / "W204.meta.yaml"
    w205 = folder / "W205.meta.yaml"
    return [
        ("nothing", lambda: None),
        ("a comment in a harness", lambda: _edit(folder / "W102.yml", "\n", "\n# saved\n")),
        ("a sidecar field", lambda: _edit(w101, "label: ", "label: NEW ")),
        ("a pair that goes", lambda: _edit(w204, "harness: W205", "harness: W299")),
        ("a pair that comes back", lambda: _edit(w204, "harness: W299", "harness: W205")),
        ("a removed harness", lambda: (folder / "W103.yml").rename(folder / "W103.yml.off")),
        ("a new harness", lambda: (folder / "W103.yml.off").rename(folder / "W103.yml")),
        # the far ends of W204 beyond the pair name the device of W205
        (
            "the other harness of a pair",
            lambda: _edit(w205, "mates_device: OBC", "mates_device: OBC2"),
        ),
    ]


def test_the_parts_after_each_save_are_those_worked_out_again(
    folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-PERF-70: after each change the kept parts equal `view_parts` of all harnesses, and a
    save of a harness without an inline pair works out the pins of that harness only."""
    reader, cache = ViewCache(), PartsCache()
    counted = Counted(monkeypatch)
    cache.parts(reader.load(folder))  # the folder as it opened
    for what, step in _steps(folder):
        step()  # type: ignore[operator]
        views = reader.load(folder)
        counted.calls.clear()
        kept = cache.parts(views)
        worked = list(counted.calls)
        assert kept == view_parts(views), what
        if what == "nothing":
            assert worked == []  # the parts of before
        if what == "a comment in a harness":
            assert worked == ["W102.yml"]


def test_the_free_pins_after_each_save_are_those_worked_out_again(folder: Path) -> None:
    """R-PERF-70: the free pins of the side panel after each change are those of the
    connection list of all harnesses made again."""
    reader, cache = ViewCache(), FreePinsCache()
    blocks = sorted(block_names(folder))
    for n, (what, step) in enumerate(_steps(folder)):
        step()  # type: ignore[operator]
        views = reader.load(folder)
        lists = box_pin_lists(folder)
        project = ProjectNets(views)
        again = free_pins(connection_list(folder, views, project), lists, blocks, project)
        for device in sorted({f.device for f in again}):
            got = cache.of(folder, views, blocks, ("step", n), device)
            assert got == free_pins_of(again, device), what
