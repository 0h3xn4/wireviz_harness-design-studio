# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Diagram > Propose harnesses… (roadmap R222): the person ticks goals and puts them in order;
the window shows the harnesses proposed, why their links are together, the box connectors to
choose and the score. The proposal is worked out in a worker, so the window stays usable; Create
writes the ticked rows as New harnesses… writes them. EXAMPLE data."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QComboBox, QWidget

from hds.gui.a11y import unnamed
from hds.gui.block_editor import BlockEditor
from hds.gui.main_window import MainWindow
from hds.gui.proposal_dialog import ProposePanel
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
    (folder / "config" / "proposal.json").unlink()  # the team's goals: tested on their own (D7)
    shutil.copytree(FLATSAT / "library", folder / "library")
    return folder


def _one_name_each(folder: Path) -> None:
    """The PCDU of `folder` as before decision D4: one interface name per connector, so that J2
    and J3 have the name of no link (a copy of the helper of tests/test_proposal.py)."""
    pcdu = folder / "library" / "PCDU.meta.yaml"
    text = pcdu.read_text(encoding="utf-8")
    for names, one in (
        ("    - 28 V power OBC\n    - 28 V power TRX\n", " 28 V power out A\n"),
        ("    - 28 V power ADCS\n    - 28 V power wheel\n", " 28 V power out B\n"),
    ):
        text = text.replace(f"interface:\n{names}", f"interface:{one}")
    pcdu.write_text(text, encoding="utf-8")


def _settled(qtbot: object, dialog: ProposePanel) -> Proposal:
    """Wait for the worker and let its answer arrive."""
    dialog.jobs.wait()
    qtbot.waitUntil(lambda: not dialog.working.text())  # type: ignore[attr-defined]
    assert not dialog.working.text() and dialog.proposal is not None
    return dialog.proposal


def _dialog(qtbot: object, folder: Path) -> tuple[BlockEditor, ProposePanel]:
    blocks = BlockEditor(folder, lock_files=False)
    qtbot.addWidget(blocks)  # type: ignore[attr-defined]
    blocks.load()
    blocks.read_harnesses()
    facts = blocks.proposal_facts()
    assert facts is not None
    dialog = ProposePanel(folder, blocks.diagram, facts, ["Flatsat", "Bench"], "Flatsat")
    qtbot.addWidget(dialog)  # type: ignore[attr-defined]
    return blocks, dialog


def _item(dialog: ProposePanel, goal: str):  # type: ignore[no-untyped-def]
    for n in range(dialog.goals.count()):
        item = dialog.goals.item(n)
        if item.data(Qt.ItemDataRole.UserRole) == goal:
            return item
    raise AssertionError(goal)


def _tab_after(dialog: ProposePanel, widget: QWidget) -> QWidget | None:
    """The next control Tab reaches after `widget` (its own inner parts skipped)."""
    w = widget.nextInFocusChain()
    while w is not widget:
        inner = widget.isAncestorOf(w) and not isinstance(w, QComboBox)
        if not inner and w.focusPolicy() & Qt.FocusPolicy.TabFocus and w.isVisibleTo(dialog):
            return w
        w = w.nextInFocusChain()
    return None


def _choose(qtbot: object, dialog: ProposePanel, link: str, conn: str) -> None:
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
    # the start: no goal ticked, as on the command line: one harness per link, but the links
    # through one box connector together: PCDU J2 is named for IF-1 and IF-2 (PRW-11, D4)
    assert dialog.ticked_goals() == [] and p.count == 8
    assert dialog.ok.accessibleName() == "Create 8" and dialog.ok.isEnabled()
    assert dialog.focusWidget() is dialog.goals or not dialog.isVisible()
    assert not dialog.compare.isEnabled()  # one goal or none: nothing to compare (PRW-09)
    # the box connectors HDS cannot tell are asked, with "a connector to fill in"
    assert dialog.asks_box.isVisibleTo(dialog) and dialog.asks.rowCount() == 2  # two CAN bus
    _choose(qtbot, dialog, "IF-6", "J5")
    _choose(qtbot, dialog, "IF-7", "J6")
    assert not any(a.open for a in _settled(qtbot, dialog).asks)
    assert dialog.asks.rowCount() == 2  # an answered question stays, to be changed
    # a goal ticked goes below the goals ticked before it, with its rank (PRW-07)
    dialog.max_plugs.setValue(4)
    for goal in ("apart", "plugs", "fewest"):
        _item(dialog, goal).setCheckState(Qt.CheckState.Checked)
        _settled(qtbot, dialog)
    assert dialog.ticked_goals() == ["apart", "plugs", "fewest"]
    assert _item(dialog, "apart").text() == "1. Power and signals apart"
    assert _item(dialog, "fewest").text() == "3. Fewest harnesses"
    assert _item(dialog, "one-type").text() == "One link type per harness"
    assert dialog.compare.isEnabled()
    _item(dialog, "plugs").setCheckState(Qt.CheckState.Unchecked)
    assert dialog.ticked_goals() == ["apart", "fewest"]
    # the goals of the flatsat in their order, and the most plugs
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
    assert dialog.table.rowCount() == 7 and dialog.ok.accessibleName() == "Create 7"
    assert dialog.sentence.text().startswith("Power and signals apart first")
    assert "together: IF-1 and IF-2 both pass PCDU J2" in dialog.table.item(0, 4).text()  # type: ignore[union-attr]
    # a name and a tick the person changed stay with their row on the next proposal
    dialog.table.item(0, dialog.COL_NAME).setText("W101")  # type: ignore[union-attr]
    dialog.table.item(1, dialog.COL_NAME).setCheckState(Qt.CheckState.Unchecked)  # type: ignore[union-attr]
    assert dialog.ok.accessibleName() == "Create 6"
    dialog.same.setChecked(False)
    _settled(qtbot, dialog)
    assert dialog.rows()[0].name == "W101" and not dialog.rows()[1].tick


def test_changes_by_hand_and_compare(qtbot: object, plan: Path) -> None:
    _one_name_each(plan)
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


# ---- the first-time walk (audit PRW, roadmap R222) ----
def test_enter_creates_nothing_and_keys_move_the_goals(qtbot: object, plan: Path) -> None:
    """PRW-04: Create is no default button; PRW-08: Ctrl+Up/Down move a goal, and the box
    connector combos follow their table in the Tab order."""
    from PySide6.QtTest import QTest

    _one_name_each(plan)
    _blocks, dialog = _dialog(qtbot, plan)
    dialog.show()
    qtbot.waitExposed(dialog)  # type: ignore[attr-defined]
    _settled(qtbot, dialog)
    assert not dialog.ok.isDefault() and not dialog.ok.autoDefault()
    for widget in (dialog.model_box, dialog.goals):
        widget.setFocus()
        QTest.keyClick(widget, Qt.Key.Key_Return)
    assert dialog.isVisible() and dialog.created_rows is None
    assert not list(plan.glob("*.yml"))
    dialog.set_goals(("apart", "fewest"))
    _settled(qtbot, dialog)
    dialog.goals.setCurrentRow(0)
    QTest.keyClick(dialog.goals, Qt.Key.Key_Down, Qt.KeyboardModifier.ControlModifier)
    assert dialog.ticked_goals() == ["fewest", "apart"]
    assert dialog.goals.currentItem().data(Qt.ItemDataRole.UserRole) == "apart"
    QTest.keyClick(dialog.goals, Qt.Key.Key_Up, Qt.KeyboardModifier.AltModifier)
    assert dialog.ticked_goals() == ["apart", "fewest"]
    _settled(qtbot, dialog)
    first = dialog.asks.cellWidget(0, 2)
    assert _tab_after(dialog, dialog.asks) is first  # not after Cancel (the chain, so that it
    # does not hang on which window the desktop makes active)
    # a combo names what each connector is for (PRW-05)
    assert isinstance(first, QComboBox) and first.itemText(1).startswith("J2: 28 V power out A")


def test_the_kind_of_a_bench_harness_is_chosen_in_its_row(qtbot: object, plan: Path) -> None:
    """PRW-02: the Kind cell of a harness to test equipment is a combo."""
    _blocks, dialog = _dialog(qtbot, plan)
    dialog.model_box.setCurrentIndex(0)  # every model not built yet
    p = _settled(qtbot, dialog)
    n = next(k for k, r in enumerate(p.rows) if r.links == ("IF-11",))
    assert p.rows[n].kind == "Bench"
    box = dialog.table.cellWidget(n, dialog.COL_KIND)
    assert isinstance(box, QComboBox) and box.currentData() == "Bench"
    assert box.accessibleName() == f"Kind of {p.rows[n].name}"
    assert dialog.table.cellWidget(0, dialog.COL_KIND) is None  # a Flatsat row: its model
    box.setCurrentIndex(box.findData("Flatsat"))
    p = _settled(qtbot, dialog)
    assert next(r for r in p.rows if "IF-11" in r.links).kind == "Flatsat"


def test_create_asks_while_box_connectors_are_open(qtbot: object, plan: Path) -> None:
    """PRW-03: the plug counts are not final while connectors are to choose: ask once."""
    _one_name_each(plan)
    _blocks, dialog = _dialog(qtbot, plan)
    _settled(qtbot, dialog)
    asked: list[str] = []

    def no(text: str) -> bool:
        asked.append(text)
        return False

    dialog.confirm = no  # type: ignore[method-assign]
    dialog.create_ticked()
    assert dialog.created_rows is None
    assert asked and asked[0].startswith("6 box connectors are still to choose")
    dialog.confirm = lambda _t: True  # type: ignore[method-assign]
    dialog.create_ticked()
    assert dialog.created_rows is not None


def test_compare_names_your_order(qtbot: object) -> None:
    """PRW-12: the first column is the order of the window, with no Use button."""
    from hds.gui.proposal_dialog import CompareDialog
    from hds.proposal import Settings

    def made(goals: tuple[str, ...]) -> Proposal:
        return Proposal(Settings(goals), (), (), (), (), ())

    dialog = CompareDialog([made(("fewest", "apart")), made(("apart", "fewest"))])
    qtbot.addWidget(dialog)  # type: ignore[attr-defined]
    assert dialog.table.horizontalHeaderItem(0).text() == "Your order"
    assert dialog.findChild(QWidget, "propose_compare_use_1") is None
    assert dialog.findChild(QWidget, "propose_compare_use_2") is not None


def test_the_first_name_numbers_the_rows(qtbot: object, plan: Path, tmp_path: Path) -> None:
    """PRW-13, R227: as in New harnesses…, a folder with no numbered harness gets a First name
    field; the names follow it, also on the next proposal."""
    _blocks, dialog = _dialog(qtbot, plan)
    _settled(qtbot, dialog)
    assert dialog.new_series and not dialog.first.isHidden()
    assert not unnamed(dialog)
    dialog.first.setText("FS")
    dialog.first.editingFinished.emit()
    assert "FS has no number at its end" in dialog.error.text()
    dialog.first.setText("W101")
    dialog.first.editingFinished.emit()
    assert [r.name for r in dialog.rows()][:3] == ["W101", "W102", "W103"]
    assert dialog.error.text() == ""
    dialog.set_goals(("fewest",))
    _settled(qtbot, dialog)
    assert [r.name for r in dialog.rows()] == ["W101"]
    # a folder with its series: no field, the names follow the series of each kind
    full = tmp_path / "full"
    shutil.copytree(FLATSAT, full)
    _b2, other = _dialog(qtbot, full)
    assert not other.new_series and other.first.isHidden()


def test_save_for_team_writes_the_source_of_the_goals(qtbot: object, plan: Path) -> None:
    """REC-22: the Source of the team goals is written as the source of the goals and the most
    plugs; it shows the source of the file; empty, the sources of the file stay."""
    _blocks, dialog = _dialog(qtbot, plan)
    _settled(qtbot, dialog)
    assert dialog.team_source.text() == ""  # no team file yet
    dialog.set_goals(("plugs", "fewest"))
    dialog.max_plugs.setValue(3)
    _settled(qtbot, dialog)
    dialog.team_source.setText("EXAMPLE: team meeting")
    assert dialog.save_for_team()
    team = plan / "config" / "proposal.json"
    saved = json.loads(team.read_text(encoding="utf-8"))
    both = {"goals": "EXAMPLE: team meeting", "max_plugs": "EXAMPLE: team meeting"}
    assert saved == {"_sources": both, "goals": ["plugs", "fewest"], "max_plugs": 3}
    # a source of another key, typed in the file, stays; the field shows the one of the goals
    saved["_sources"]["goals"] = "EXAMPLE: requirement REQ-1"
    saved["_sources"]["note"] = "EXAMPLE: kept"
    team.write_text(json.dumps(saved), encoding="utf-8")
    _blocks, again = _dialog(qtbot, plan)
    _settled(qtbot, again)
    assert again.team_source.text() == "EXAMPLE: requirement REQ-1"
    again.team_source.setText("")
    again.set_goals(("fewest",))
    _settled(qtbot, again)
    again.confirm_team = lambda _text: True  # type: ignore[method-assign]
    assert again.save_for_team()
    kept = json.loads(team.read_text(encoding="utf-8"))["_sources"]
    assert kept == {**both, "goals": "EXAMPLE: requirement REQ-1", "note": "EXAMPLE: kept"}


def test_the_window_starts_from_the_team_goals_and_saves_them(qtbot: object, plan: Path) -> None:
    """D7: config/proposal.json ticks its goals in its order at the start; Save for team writes
    the goals that count now."""
    shutil.copy(FLATSAT / "config" / "proposal.json", plan / "config")
    _blocks, dialog = _dialog(qtbot, plan)
    _settled(qtbot, dialog)
    assert dialog.ticked_goals() == ["apart", "one-type", "plugs", "fewest"]
    assert dialog.max_plugs.value() == 4
    assert dialog.team_note.text() == "These are the goals of the team (config/proposal.json)."
    dialog.set_goals(("fewest",))
    _settled(qtbot, dialog)
    dialog.confirm_team = lambda _text: True  # type: ignore[method-assign]
    assert dialog.save_for_team()
    saved = json.loads((plan / "config" / "proposal.json").read_text(encoding="utf-8"))
    sources = json.loads((FLATSAT / "config" / "proposal.json").read_text("utf-8"))["_sources"]
    assert saved == {"_sources": sources, "goals": ["fewest"], "max_plugs": 4}  # sources kept
    assert "Saved for the team in config/proposal.json: Fewest harnesses." == (
        dialog.team_note.text()
    )
    (plan / "config" / "proposal.json").write_text("{", encoding="utf-8")
    _blocks, broken = _dialog(qtbot, plan)
    _settled(qtbot, broken)
    assert broken.ticked_goals() == []
    assert broken.team_note.text().startswith("The goals of the team are not used:")
