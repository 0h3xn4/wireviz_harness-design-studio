# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The side panel of the System tab works out the free pins of the selected device only
(LAG3-02, roadmap R232: after each save it joined the rows of all harnesses, 37 % of a save of
400 harnesses on Windows). The rows are those of all free pins of the folder for that device.
All values are EXAMPLE data."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from hds.blocks import load_blocks
from hds.connection_list import load_views
from hds.free_pins import FreePinsCache, free_pins_of, read_free_pins

ROOT = Path(__file__).resolve().parents[1]
FOLDERS = [
    ROOT / "src" / "hds" / "examples" / "flatsat",
    ROOT / "src" / "hds" / "examples" / "project",
    ROOT / "tests" / "fixtures" / "project",
]


def _devices(folder: Path, blocks: list[str]) -> list[str]:
    everything = read_free_pins(folder)
    named = {f.device for f in everything}
    return sorted(named | set(blocks) | {d.lower() for d in named} | {"NO-SUCH-DEVICE"})


@pytest.mark.parametrize("source", FOLDERS, ids=lambda p: p.name)
def test_the_free_pins_of_one_device_are_those_of_all(source: Path, tmp_path: Path) -> None:
    """R-PERF-88: for each device of the folder (and a name in another case, and an unknown
    one), the rows of the cache are those of all free pins of the folder for that device."""
    folder = tmp_path / source.name
    shutil.copytree(source, folder)
    plan = folder / "system.blocks.yaml"
    blocks = [b.name for b in load_blocks(plan).blocks] if plan.is_file() else []
    views = load_views(folder)
    everything = read_free_pins(folder)
    cache = FreePinsCache()
    for device in _devices(folder, blocks):
        assert cache.of(folder, views, blocks, "key", device) == free_pins_of(everything, device)


def test_a_name_in_another_case_counts_for_its_device(tmp_path: Path) -> None:
    """R-PERF-88: a sidecar that names the device only in another case (`obc` for OBC) counts
    for the box connector of the device, also when only that device is worked out."""
    folder = tmp_path / "flatsat"
    shutil.copytree(FOLDERS[0], folder)
    meta = next(p for p in sorted(folder.glob("*.meta.yaml")) if "device: OBC" in p.read_text())
    meta.write_text(meta.read_text().replace("device: OBC", "device: obc", 1))
    blocks = [b.name for b in load_blocks(folder / "system.blocks.yaml").blocks]
    everything = read_free_pins(folder)
    assert any(f.near for f in free_pins_of(everything, "OBC"))
    got = FreePinsCache().of(folder, load_views(folder), blocks, "key", "OBC")
    assert got == free_pins_of(everything, "OBC")
