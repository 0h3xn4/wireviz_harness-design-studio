# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""R191 upgrade check findings (UPG): a save keeps what the file holds.

UPG-01: a connection set that places a connector alone (`- [J1]`: a library device, a connector
with no wire yet) survives a load and a save, so the connector stays in the WireViz drawing and
the BOM."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
import yaml

from hds.adapter import parse_harness
from hds.yaml_writer import HarnessDoc
from hds.yaml_writer.values import normalise
from wireviz.wv_bom import bom_list

ROOT = Path(__file__).parent
LIBRARY = ROOT / "fixtures" / "library"
FLATSAT = ROOT.parent / "src" / "hds" / "examples" / "flatsat" / "library"
ALONE_FILES = [
    LIBRARY / "dsub9_female.yml",
    LIBRARY / "terminal_pair.yml",
    *sorted(FLATSAT.glob("*.yml")),
]


def _drawn(path: Path) -> tuple[list[str], list[tuple[str, ...]]]:
    """The connectors that WireViz draws and its BOM rows, for the file `path`."""
    harness = parse_harness(path, path.parent)
    return sorted(harness.connectors), [tuple(map(str, row)) for row in bom_list(harness.bom())]


@pytest.mark.parametrize("path", ALONE_FILES, ids=lambda p: f"{p.parent.name}/{p.name}")
def test_upg01_a_save_keeps_a_connector_that_stands_alone(path: Path, tmp_path: Path) -> None:
    """R-UPG-01, R-UPG-02: open, save with no edit: the same connectors and BOM as before."""
    for f in path.parent.iterdir():
        if f.is_file():
            shutil.copy2(f, tmp_path / f.name)
    copy = tmp_path / path.name
    before = _drawn(copy)
    assert before[0], "the file places at least one connector"
    doc = HarnessDoc.load(copy)
    doc.save(copy)
    assert _drawn(copy) == before
    HarnessDoc.load(copy).save(copy)  # and again: the normal form is stable
    assert _drawn(copy) == before


def test_upg01_normalise_writes_the_alone_set_once() -> None:
    raw = yaml.safe_load((LIBRARY / "terminal_pair.yml").read_text(encoding="utf-8"))
    n = normalise(raw, LIBRARY)
    assert n["connections"] == [["X1"], ["TP"]]
    assert normalise(n, LIBRARY) == n
    h1, h2 = parse_harness(raw, LIBRARY), parse_harness(n, LIBRARY)
    assert sorted(h1.connectors) == sorted(h2.connectors) == ["TP", "X1"]


def test_upg01_alone_set_with_a_wire_is_not_written_twice() -> None:
    """A connector that gets a wire is no longer alone: the set `[J1]` goes at the next read."""
    raw = {
        "connectors": {"J1": {"pincount": 2}, "J2": {"pincount": 2}},
        "cables": {"W1": {"wirecount": 1}},
        "connections": [["J1"], [{"J1": [1]}, {"W1": [1]}, {"J2": [1]}]],
    }
    n = normalise(raw)
    assert ["J1"] not in n["connections"] and len(n["connections"]) == 1


def test_upg03_rename_and_remove_follow_the_alone_set(tmp_path: Path) -> None:
    """R-UPG-03: a rename or a removal of the connector changes its set `[J1]` too, so that
    WireViz still reads the file."""
    path = tmp_path / "dsub9_female.yml"
    shutil.copy2(LIBRARY / "dsub9_female.yml", path)
    doc = HarnessDoc.load(path)
    doc.rename_connector("J1", "J7")
    assert doc.data["connections"] == [["J7"]]
    doc.check()
    doc.save(path)
    assert _drawn(path)[0] == ["J7"]
    doc.add_connector("J8", "2")
    doc.remove_connector("J7")
    assert doc.data["connections"] == []
    doc.check()
