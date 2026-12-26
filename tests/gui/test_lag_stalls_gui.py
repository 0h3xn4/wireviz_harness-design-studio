# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The small stalls of a change on the System tab (speed audit R220, after LAG-01): the side
panel was filled twice per change, and each fill listed the files of the folder twice to see
whether a harness changed (20-40 ms each on 150 harnesses); the crossings of the lines were
looked for again for the same lines, and the connector names at the line ends were checked
against every name box of the diagram. Now the side panel is filled once and lists the files
once, and the drawing is the same as before (`tests/test_lag01_drawing.py`). The devices and
values are EXAMPLE data."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import pytest
from PySide6.QtWidgets import QApplication

import hds.block_outputs.jumps as jumps
from hds.blocks import FILE_NAME
from hds.gui.block_editor import BlockEditor
from hds.gui.main_window import MainWindow
from hds.pin_rows import natural_key

ROOT = Path(__file__).resolve().parents[2]
PROJECT = ROOT / "tests" / "fixtures" / "project"
PLAN = """\
format: 1
title: Stalls test (EXAMPLE)
blocks:
  OBC: {type: flight, models: [FM]}
  PCDU: {type: flight, models: [FM]}
  Payload: {type: flight, models: [FM]}
interfaces:
- {id: IF-1, from: OBC, to: PCDU, name: 28 V power, type: power}
- {id: IF-2, from: OBC, to: Payload, name: RS422 data, type: data}
- {id: IF-3, from: Payload, to: PCDU, name: 28V power, type: power}
"""


@pytest.fixture
def system(window: MainWindow, tmp_path: Path) -> BlockEditor:
    folder = tmp_path / "project"
    shutil.copytree(PROJECT, folder)
    (folder / FILE_NAME).write_text(PLAN, encoding="utf-8")
    assert window.open_file(folder / "W001.yml")
    blocks = window.show_block_diagram()
    assert blocks is not None
    QApplication.processEvents()
    return blocks


def test_a_change_fills_the_side_panel_once(
    system: BlockEditor, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A moved block fills the side panel of the selected block once, and the panel lists the
    files of the folder once for its free pins (it listed them four times)."""
    system.canvas.select(["block:OBC"])
    QApplication.processEvents()
    calls = {"fill": 0, "files": 0}
    fill, files = system.properties.fill, system._harness_key

    def counted_fill(*args: Any, **kwargs: Any) -> Any:
        calls["fill"] += 1
        return fill(*args, **kwargs)

    def counted_files() -> Any:
        calls["files"] += 1
        return files()

    monkeypatch.setattr(system.properties, "fill", counted_fill)
    monkeypatch.setattr(system, "_harness_key", counted_files)
    system.canvas.move_selection(40, 0)
    QApplication.processEvents()
    obc = system.diagram.block("OBC")
    assert obc is not None and obc.box is not None
    assert calls["fill"] == 1
    assert calls["files"] <= 2  # the comparison of the harnesses and the free pins
    assert system.properties.block_name.text() == "OBC"


def test_the_crossings_of_the_same_lines_are_kept() -> None:
    """The crossings of the same lines are worked out once and given as new lists."""
    lines = [[(0.0, 0.0), (100.0, 0.0)], [(50.0, -50.0), (50.0, 50.0)]]
    jumps._CROSSED.clear()
    first = jumps._crossings(lines)
    assert len(first) == 1
    again = jumps._crossings([list(pts) for pts in lines])
    assert again == first and again is not first
    again.clear()
    assert jumps._crossings(lines) == first


def test_the_natural_key_is_kept() -> None:
    """`natural_key` gives the same key again without working it out (it is pure)."""
    assert natural_key("J10") is natural_key("J10")
    assert natural_key("J2") < natural_key("J10")
