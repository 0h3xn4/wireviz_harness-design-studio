# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Diagram > Propose harnesses… (roadmap R222): the person ticks goals and puts them in order;
the window shows the harnesses proposed, why their links are together, the box connectors to
choose and the score. The proposal is worked out in a worker, so the window stays usable; Create
writes the ticked rows as New harnesses… writes them. EXAMPLE data."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QComboBox

from hds.gui.a11y import unnamed
from hds.gui.block_editor import BlockEditor
from hds.gui.main_window import MainWindow
from hds.gui.proposal_dialog import ProposeDialog
from hds.proposal import Proposal
from hds.yaml_writer import HarnessDoc

ROOT = Path(__file__).resolve().parents[2]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def plan(tmp_path: Path) -> Path:
    """The flatsat with its block diagram, config and library and no harness."""
    folder = tmp_path / "flatsat"
    folder.mkdir()
    shutil.copy(FLATSAT / "system.blocks.yaml", folder)
    shutil.copytree(FLATSAT / "config", folder / "config")
    shutil.copytree(FLATSAT / "library", folder / "library")
    return folder


def _settled(qtbot: object, dialog: ProposeDialog) -> Proposal:
    """Wait for the worker and let its answer arrive."""
    dialog.jobs.wait()
    qtbot.waitUntil(lambda: not dialog.working.text())  # type: ignore[attr-defined]
    assert not dialog.working.text() and dialog.proposal is not None
    return dialog.proposal


def _dialog(qtbot: object, folder: Path) -> tuple[BlockEditor, ProposeDialog]:
    blocks = BlockEditor(folder, lock_files=False)
    qtbot.addWidget(blocks)  # type: ignore[attr-defined]
    blocks.load()
    blocks.read_harnesses()
    facts = blocks.proposal_facts()
    assert facts is not None
    dialog = ProposeDialog(folder, blocks.diagram, facts, ["Flatsat", "Bench"], "Flatsat")
    qtbot.addWidget(dialog)  # type: ignore[attr-defined]
    return blocks, dialog


def _choose(qtbot: object, dialog: ProposeDialog, link: str, conn: str) -> None:
    for n in range(dialog.asks.rowCount()):
        box = dialog.asks.cellWidget(n, 2)
        assert isinstance(box, QComboBox)
        if box.accessibleName().endswith(f"{link} PCDU"):
            box.setCurrentIndex(box.findData(conn))
            _settled(qtbot, dialog)
            return
    raise AssertionError(f"no question for {link}")


def test_the_window_proposes_in_a_worker_and_follows_the_goals(qtbot: object, plan: Path) -> None:
    _blocks, dialog = _dialog(qtbot, plan)
    assert not unnamed(dialog)
    p = _settled(qtbot, dialog)
    # the start: Fewest harnesses ticked, one harness for the model
    assert dialog.ticked_goals() == ["fewest"] and p.count == 1
    assert dialog.ok.text() == "Create 1" and dialog.ok.isEnabled()
    # the box connectors HDS cannot tell are asked, with "a connector to fill in"
    assert dialog.asks_box.isVisibleTo(dialog) and dialog.asks.rowCount() == 6
    for link, conn in (("IF-1", "J2"), ("IF-2", "J2"), ("IF-3", "J3"), ("IF-4", "J3")):
        _choose(qtbot, dialog, link, conn)
    _choose(qtbot, dialog, "IF-6", "J5")
    _choose(qtbot, dialog, "IF-7", "J6")
    assert not any(a.open for a in _settled(qtbot, dialog).asks)
    assert dialog.asks.rowCount() == 6  # an answered question stays, to be changed
    # the goals of the flatsat in their order, and the most plugs
    dialog.max_plugs.setValue(4)
    dialog.set_goals(("fewest", "apart", "one-type", "plugs"))
    _settled(qtbot, dialog)
    assert "meeting it costs" in dialog.score.text()
    dialog.goals.setCurrentRow(0)
    for _ in range(3):
        dialog.move_goal(1)  # Fewest down to the end: the current goal moves with the button
    dialog.move_goal(1)  # past the ticked goals into the unticked ones: no change in order
    assert dialog.ticked_goals() == ["apart", "one-type", "plugs", "fewest"]
    p = _settled(qtbot, dialog)
    assert [r.links for r in p.rows][0] == ("IF-1", "IF-2") and p.count == 7
    assert dialog.table.rowCount() == 7 and dialog.ok.text() == "Create 7"
    assert dialog.sentence.text().startswith("Power and signals apart first")
    assert "together: IF-1 and IF-2 both pass PCDU J2" in dialog.table.item(0, 4).text()  # type: ignore[union-attr]
    # a name and a tick the person changed stay with their row on the next proposal
    dialog.table.item(0, dialog.COL_NAME).setText("W101")  # type: ignore[union-attr]
    dialog.table.item(1, dialog.COL_NAME).setCheckState(Qt.CheckState.Unchecked)  # type: ignore[union-attr]
    assert dialog.ok.text() == "Create 6"
    dialog.same.setChecked(False)
    _settled(qtbot, dialog)
    assert dialog.rows()[0].name == "W101" and not dialog.rows()[1].tick


def test_changes_by_hand_and_compare(qtbot: object, plan: Path) -> None:
    _blocks, dialog = _dialog(qtbot, plan)
    _settled(qtbot, dialog)
    dialog.set_goals(())
    p = _settled(qtbot, dialog)
    assert p.count == 10  # no box connector chosen: no link must go with another
    eight = next(r for r in dialog.rows() if r.links == ("IF-8",))  # OBC - TRX
    ten = next(r for r in dialog.rows() if r.links == ("IF-10",))  # OBC - CAMERA
    dialog.move_link("IF-10", eight)
    p = _settled(qtbot, dialog)
    assert ("IF-8", "IF-10") in [r.links for r in p.rows]
    dialog.keep_alone("IF-10")
    assert ("IF-10",) in [r.links for r in _settled(qtbot, dialog).rows]
    dialog.merge(ten, eight)
    assert ("IF-8", "IF-10") in [r.links for r in _settled(qtbot, dialog).rows]
    # the menu offers only the harnesses that share a block with the link
    n = next(k for k, r in enumerate(dialog.rows()) if r.links == ("IF-9",))  # ADCS - RW1
    dialog.table.setCurrentCell(n, 0)
    menu = dialog.change_menu()
    assert menu is not None
    move = menu.actions()[0].menu()
    offered = [a.text() for a in move.actions()]  # type: ignore[union-attr]
    assert offered == [
        "a harness of its own",
        "harness-3 (IF-3)",
        "harness-4 (IF-4)",
        "harness-7 (IF-7)",
    ]
    dialog.forget()
    assert _settled(qtbot, dialog).count == 10
    # Compare… with one goal says why not; with more, the chosen order is taken
    dialog.ask_compare()
    assert "two goals" in dialog.error.text()
    dialog.set_goals(("fewest", "apart"))
    _settled(qtbot, dialog)
    seen: list[list[tuple[str, ...]]] = []

    def take(proposals: list[Proposal]) -> tuple[str, ...]:
        seen.append([x.settings.used_goals() for x in proposals])
        return proposals[1].settings.used_goals()

    dialog.choose_order = take  # type: ignore[method-assign]
    dialog.ask_compare()
    _settled(qtbot, dialog)
    assert seen == [[("fewest", "apart"), ("apart", "fewest")]]
    assert dialog.ticked_goals() == ["apart", "fewest"]


def test_propose_harnesses_writes_the_ticked_rows(window: MainWindow, plan: Path) -> None:
    blocks = window.show_block_diagram(plan)
    assert blocks is not None
    QApplication.processEvents()
    act = blocks.actions_["propose_harnesses"]
    assert act.isEnabled() and act.text() == "Propose harnesses…"
    assert "propose_harnesses" in blocks.MENU
    facts = blocks.proposal_facts()
    assert facts is not None
    from hds.proposal import Settings, propose_for

    p = propose_for(blocks.diagram, facts, Settings(("fewest",), model="Flatsat"))
    rows = [*p.rows]

    def answer(_facts: object) -> list[object]:
        return rows  # type: ignore[return-value]

    blocks.ask_proposal = answer  # type: ignore[method-assign,assignment]
    act.trigger()
    assert (plan / "harness-1.yml").is_file()
    doc = HarnessDoc.load(plan / "harness-1.yml")
    assert doc.meta.harness.implements == tuple(f"IF-{n}" for n in range(1, 11))
    assert "harness-1" in blocks.last_message
    assert blocks.harnesses_of("IF-5") == ["harness-1.yml"]
    # nothing ticked: nothing written
    assert blocks.propose_harnesses(rows=[]) == []
