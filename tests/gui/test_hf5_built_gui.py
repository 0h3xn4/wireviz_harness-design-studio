# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Human factors audit 5, batch J2 (HF5-02) on the System tab: a link whose harness has no wire
between its blocks yet is counted as started in the head, Highlight > Not built yet lights it,
and the Properties name the harness with "(no wire yet)". EXAMPLE data only."""

from __future__ import annotations

from pathlib import Path

from hds.blocks import FILE_NAME
from hds.gui.main_window import MainWindow

PLAN = """\
format: 1
title: Started (EXAMPLE)
blocks:
  OBC: {type: flight, models: [FM]}
  PCDU: {type: flight, models: [FM]}
  TRX: {type: flight, models: [FM]}
interfaces:
- {id: IF-1, from: OBC, to: PCDU, name: 28 V power, type: power}
- {id: IF-2, from: OBC, to: TRX, name: RS422 data, type: data}
"""
WIRED = """\
connectors:
  X1: {pins: [1, 2]}
  X2: {pins: [1, 2]}
cables:
  W1: {wirecount: 2}
connections:
  - - X1: [1, 2]
    - W1: [1, 2]
    - X2: [1, 2]
"""
EMPTY = "connectors:\n  X1: {pins: [1, 2]}\n  X2: {pins: [1, 2]}\n"


def _harness(folder: Path, name: str, iid: str, device: str, yml: str) -> None:
    (folder / f"{name}.yml").write_text(yml, encoding="utf-8")
    (folder / f"{name}.meta.yaml").write_text(
        f"harness: {{kind: FM, implements: [{iid}]}}\n"
        "connectors:\n"
        "  X1: {mates_device: OBC, mates_connector: J1}\n"
        f"  X2: {{mates_device: {device}, mates_connector: J1}}\n",
        encoding="utf-8",
    )


def test_a_link_with_no_wire_is_started_on_the_system_tab(
    window: MainWindow, tmp_path: Path
) -> None:
    folder = tmp_path / "project"
    folder.mkdir()
    (folder / FILE_NAME).write_text(PLAN, encoding="utf-8")
    _harness(folder, "W001", "IF-1", "PCDU", WIRED)
    _harness(folder, "W002", "IF-2", "TRX", EMPTY)
    assert window.open_project(folder)
    window.tabs.setCurrentWidget(window.system)
    editor = window.system.editor
    assert editor is not None
    assert "links built 1 of 2 · 1 started (no wire yet)" in editor.head_text()
    assert "1 done, 1 started (no wire yet), 0 open" in editor.counts.toolTip()
    assert editor.open_links() == {"IF-2"}
    assert "W002 (no wire yet)" in editor.state_text("IF-2")
