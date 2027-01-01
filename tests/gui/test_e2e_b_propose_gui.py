# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""End-to-end test of 6.43.1, fix batch B, on the System tab: Propose harnesses and New
harnesses… (R-E2EB-06, R-E2EB-07, R-E2EB-08).

E2E-S-03: Propose harnesses stayed as it was after Edit port… renamed a port, and Create wrote
the old connector name. E2E-S-08: a harness of the folder that cannot be read gave "the diagram
has errors" in Propose harnesses and New harnesses…, while Check found none. E2E-S-04: Add
copies… gave a new link the id of a link that a harness still implements. EXAMPLE data."""

from __future__ import annotations

import shutil
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from PySide6.QtWidgets import QApplication

from hds.blocks import FILE_NAME
from hds.gui.block_editor import BlockEditor
from hds.gui.main_window import MainWindow
from hds.gui.proposal_dialog import ProposePanel
from hds.meta import load_meta
from hds.proposal import Proposal

ROOT = Path(__file__).resolve().parents[2]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def plan(tmp_path: Path) -> Path:
    """The flatsat with its block diagram, config and library, no harness and no team goals."""
    folder = tmp_path / "flatsat"
    folder.mkdir()
    shutil.copy(FLATSAT / FILE_NAME, folder)
    shutil.copytree(FLATSAT / "config", folder / "config")
    (folder / "config" / "proposal.json").unlink()
    shutil.copytree(FLATSAT / "library", folder / "library")
    return folder


def _settled(qtbot: Any, panel: ProposePanel) -> Proposal:
    panel.jobs.wait()
    qtbot.waitUntil(lambda: not panel.working.text())
    assert panel.proposal is not None
    return panel.proposal


def _open(window: MainWindow, qtbot: Any, plan: Path) -> tuple[BlockEditor, ProposePanel]:
    blocks = window.show_block_diagram(plan)
    assert blocks is not None
    QApplication.processEvents()
    blocks.actions_["propose_harnesses"].trigger()
    panel = blocks.proposal_panel
    assert isinstance(panel, ProposePanel)
    _settled(qtbot, panel)
    return blocks, panel


def test_a_port_renamed_while_the_proposal_shows_makes_it_work_out_again(
    window: MainWindow, qtbot: Any, plan: Path
) -> None:
    blocks, panel = _open(window, qtbot, plan)
    assert not blocks._proposal_stale()
    assert blocks.edit_port("PCDU", "J4", name="J4X") == "J4X"
    assert blocks._proposal_stale()  # the library changed: the proposal is of the port before
    panel.confirm = lambda _t: True  # type: ignore[method-assign]  # ends to fill in
    assert not panel.create_ticked()  # nothing written with the old port ...
    assert not list(plan.glob("*.yml"))
    assert "library" in blocks.last_message
    _settled(qtbot, panel)  # ... a new proposal first
    assert not blocks._proposal_stale()
    assert panel.create_ticked()
    pcdu = {
        m.mates_connector
        for p in plan.glob("*.meta.yaml")
        for m in load_meta(p).connectors.values()
        if m.mates_device == "PCDU"
    }
    assert "J4X" in pcdu and "J4" not in pcdu


def test_an_unreadable_harness_is_named_not_the_diagram(plan: Path, qtbot: Any) -> None:
    shutil.copy(FLATSAT / "W101.yml", plan)
    shutil.copy(FLATSAT / "W101.meta.yaml", plan)
    (plan / "W150.yml").write_text("connectors: [\n", encoding="utf-8")  # a broken file
    blocks = BlockEditor(plan, lock_files=False)
    qtbot.addWidget(blocks)
    blocks.load()
    assert blocks.propose_harnesses() == []
    assert "W150.yml" in blocks.last_message
    assert "cannot be read" in blocks.last_message
    assert "the diagram has errors" not in blocks.last_message
    assert blocks.new_harnesses(rows=[]) == []
    assert "W150.yml" in blocks.last_message
    assert blocks.last_message.startswith("No new harnesses")


def test_add_copies_takes_no_id_that_a_harness_builds(
    window: MainWindow, qtbot: Any, tmp_path: Path
) -> None:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)
    blocks = window.show_block_diagram(folder)
    assert blocks is not None
    QApplication.processEvents()
    assert "IF-16" in blocks.taken_link_ids()  # W206 implements it
    assert blocks.apply(
        lambda d: replace(d, interfaces=tuple(i for i in d.interfaces if i.id != "IF-16")),
        "Delete IF-16",
    )
    assert blocks.diagram.next_interface_id() == "IF-16"
    blocks.ask_copies = lambda _b: (["TRX-B"], None, False)  # type: ignore[assignment,method-assign,return-value]
    assert blocks.add_copies("TRX") == ["TRX-B"]
    new = [i.id for i in blocks.diagram.interfaces if "TRX-B" in i.ends]
    assert new and "IF-16" not in new
