# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""A box connector taken twice (roadmap R85) in the Workbench: Check on the System tab lists the
warning `box-connector-shared`, and the rule report of the open harness names it once its box
connector is set to one that another harness of the same kind takes (the edit not saved yet).
The devices and connectors are EXAMPLE data (tests/fixtures/project)."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

from hds.blocks import FILE_NAME
from hds.gui import strings as S
from hds.gui.block_editor import BlockEditor

ROOT = Path(__file__).resolve().parents[2]
PROJECT = ROOT / "tests" / "fixtures" / "project"

PLAN = """\
format: 1
title: Box connectors (EXAMPLE)
blocks:
  OBC: {type: flight, models: [FM, EM], x: 30, y: 60, width: 150, height: 60}
  PCDU: {type: flight, models: [FM, EM], x: 600, y: 60, width: 150, height: 60}
  Payload: {type: flight, models: [FM], x: 300, y: 300, width: 150, height: 60}
interfaces:
- {id: IF-1, from: OBC, to: PCDU, name: 28 V power, type: power}
- {id: IF-2, from: OBC, to: PCDU, name: CAN bus, type: data}
- {id: IF-3, from: OBC, to: Payload, name: RS422 data, type: data}
- {id: IF-4, from: Payload, to: PCDU, name: 28V power, type: power}
"""


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    out = tmp_path / "project"
    shutil.copytree(PROJECT, out)
    for name in ("W001", "W002", "W003", "W004"):
        meta = out / f"{name}.meta.yaml"
        meta.write_text("harness: {kind: FM}\n" + meta.read_text(encoding="utf-8"), "utf-8")
    (out / FILE_NAME).write_text(PLAN, encoding="utf-8")
    return out


def test_system_tab_check_lists_a_box_connector_taken_twice(folder: Path, qtbot: object) -> None:
    window = BlockEditor(folder, lock_files=False)
    qtbot.addWidget(window)  # type: ignore[attr-defined]
    window.load()
    window.show()
    QApplication.processEvents()
    assert "box-connector-shared" not in window.check_text()
    meta = folder / "W003.meta.yaml"
    text = meta.read_text(encoding="utf-8")
    meta.write_text(text.replace("PCDU, mates_connector: J2", "PCDU, mates_connector: J3"), "utf-8")
    assert (
        "WARNING box-connector-shared PCDU J3: PCDU J3 takes W001 and W003, both FM: a box "
        "connector takes one plug, so only one of them can be mated."
    ) in window.check_text()


def test_system_tab_check_names_the_warning_in_its_first_line(folder: Path, qtbot: object) -> None:
    """VIS3-08: the first line counts the warning of the harnesses; "no problem" is not said
    above it."""
    window = BlockEditor(folder, lock_files=False)
    qtbot.addWidget(window)  # type: ignore[attr-defined]
    window.load()
    meta = folder / "W003.meta.yaml"
    text = meta.read_text(encoding="utf-8")
    meta.write_text(text.replace("PCDU, mates_connector: J2", "PCDU, mates_connector: J3"), "utf-8")
    lines = window.check_text().splitlines()
    assert lines[0].startswith("Found ") and "box-connector-shared PCDU J3" in lines[0]
    assert S.BLK_CHECK_CLEAN not in lines
    assert S.BLK_CHECK_DIAGRAM_CLEAN in lines
