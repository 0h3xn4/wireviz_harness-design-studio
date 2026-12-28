# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The Propose harnesses panel after its audit before 6.42.0 (PROP6-01 to PROP6-09): Create right
after a change works the proposal out again, the Properties stay in reach, the record follows the
files, the rows show on a laptop. EXAMPLE data."""

from __future__ import annotations

import json
import shutil
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QAbstractButton, QApplication, QLabel, QWidget

from hds import block_edit
from hds.block_outputs import item_key
from hds.gui.main_window import MainWindow
from hds.gui.proposal_dialog import ProposePanel, export_path
from hds.proposal import Proposal

ROOT = Path(__file__).resolve().parents[2]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def plan(tmp_path: Path) -> Path:
    """The flatsat with its block diagram, config and library, no harness and no team goals."""
    folder = tmp_path / "flatsat"
    folder.mkdir()
    shutil.copy(FLATSAT / "system.blocks.yaml", folder)
    shutil.copytree(FLATSAT / "config", folder / "config")
    (folder / "config" / "proposal.json").unlink()
    shutil.copytree(FLATSAT / "library", folder / "library")
    return folder


def _settled(qtbot: Any, panel: ProposePanel) -> Proposal:
    panel.jobs.wait()
    qtbot.waitUntil(lambda: not panel.working.text())
    assert panel.proposal is not None
    return panel.proposal


def _open(window: MainWindow, qtbot: Any, plan: Path) -> tuple[Any, ProposePanel]:
    blocks = window.show_block_diagram(plan)
    assert blocks is not None
    QApplication.processEvents()
    blocks.actions_["propose_harnesses"].trigger()
    panel = blocks.proposal_panel
    assert isinstance(panel, ProposePanel)
    _settled(qtbot, panel)
    return blocks, panel


def _apart(blocks: Any, panel: ProposePanel, qtbot: Any) -> Proposal:
    panel.model_box.setCurrentIndex(panel.model_box.findData("Flatsat"))
    panel.set_goals(("apart", "fewest"))
    return _settled(qtbot, panel)


def test_create_right_after_a_change_works_the_proposal_out_again(
    window: MainWindow, qtbot: Any, plan: Path
) -> None:
    """PROP6-01: Create pressed before the panel followed a change (within its 300 ms) said that
    the proposal is worked out again, but asked for none; the next Create wrote the old grouping
    (a power link among the signals) and the record called the goals met."""
    blocks, panel = _open(window, qtbot, plan)
    p = _apart(blocks, panel, qtbot)
    signals = next(r for r in p.rows if "IF-8" in r.links)
    assert len(signals.links) > 1  # IF-8 shares a harness with other signal links
    i8 = blocks.diagram.interface("IF-8")
    assert blocks.apply(lambda d: d.update_interface(replace(i8, type="power")), "type")
    panel.confirm = lambda _t: True  # type: ignore[method-assign]  # the CAN ends to fill in
    assert not panel.create_ticked()  # the diagram changed: nothing written ...
    assert not list(plan.glob("*.yml"))
    assert panel.working.text()  # ... and a new proposal is on its way
    p2 = _settled(qtbot, panel)
    assert p2 is not p
    row = next(r for r in p2.rows if "IF-8" in r.links)
    assert not set(row.links) & (set(signals.links) - {"IF-8"})  # power apart from signals
    assert not blocks._proposal_stale()
    assert panel.create_ticked()  # now Create writes the proposal of the diagram of now
    assert list(plan.glob("*.yml"))


def _create(blocks: Any, panel: ProposePanel, qtbot: Any) -> None:
    panel.confirm = lambda _t: True  # type: ignore[method-assign]  # the CAN ends to fill in
    assert panel.create_ticked()
    QApplication.processEvents()
    blocks.follow_proposal()  # the harnesses written: the proposal stays as it was


def test_after_create_the_rows_are_those_of_the_files(
    window: MainWindow, qtbot: Any, plan: Path
) -> None:
    """PROP6-04: the names and ticks of the kept rows could still be changed after Create, so
    Export… recorded a harness that does not exist and the created one as not ticked."""
    blocks, panel = _open(window, qtbot, plan)
    _apart(blocks, panel, qtbot)
    first = panel.table.item(0, panel.COL_NAME)
    first.setText("W900")
    _create(blocks, panel, qtbot)
    assert (plan / "W900.yml").exists()
    item = panel.table.item(0, panel.COL_NAME)
    assert not item.flags() & Qt.ItemFlag.ItemIsEditable
    assert not item.flags() & Qt.ItemFlag.ItemIsUserCheckable
    item.setText("RENAMED")  # as a delegate would, if it could
    item.setCheckState(Qt.CheckState.Unchecked)
    data = json.loads(panel.record(True))
    assert data["harnesses"][0]["name"] == "W900" and data["harnesses"][0]["tick"] is True
    assert "W900" in data["created"]
    # a change of the proposal gives editable rows again
    panel.set_goals(("fewest",))
    _settled(qtbot, panel)
    for n in range(panel.table.rowCount()):
        assert panel.table.item(n, panel.COL_NAME).flags() & Qt.ItemFlag.ItemIsEditable


def test_the_kept_proposal_says_that_the_diagram_changed(
    window: MainWindow, qtbot: Any, plan: Path
) -> None:
    """PROP6-05: a link drawn after Create was in no row and nothing said that the proposal
    shown is of the diagram before; Diagram > Propose harnesses… proposes again."""
    blocks, panel = _open(window, qtbot, plan)
    _apart(blocks, panel, qtbot)
    _create(blocks, panel, qtbot)
    assert not panel.outdated  # the harnesses written by Create change no diagram
    assert "It stays here until you change it" in panel.kept.text()
    taken = blocks.taken_link_ids()
    iid = block_edit.free_link_id(blocks.diagram, taken)
    assert blocks.apply(
        lambda d: block_edit.add_link(d, "OBC", "TRX", "RS422 spare", "data", taken)[0], "link"
    )
    blocks.follow_proposal()
    assert panel.outdated and panel.created
    assert "The diagram changed since" in panel.kept.text()
    assert panel.export_button.isEnabled()  # the record of what was created stays
    blocks.actions_["propose_harnesses"].trigger()
    p = _settled(qtbot, panel)
    assert panel.created == () and not panel.outdated
    assert iid in {i for r in p.rows for i in r.links}


def test_the_kept_proposal_is_current_again_after_the_change_is_undone(
    window: MainWindow, qtbot: Any, plan: Path
) -> None:
    """CHKK-04: Create, a link drawn, then Undo: the diagram equals the one Create wrote from,
    but the line still said that the diagram changed since."""
    blocks, panel = _open(window, qtbot, plan)
    _apart(blocks, panel, qtbot)
    _create(blocks, panel, qtbot)
    taken = blocks.taken_link_ids()
    assert blocks.apply(
        lambda d: block_edit.add_link(d, "OBC", "TRX", "RS422 spare", "data", taken)[0], "link"
    )
    blocks.follow_proposal()
    assert panel.outdated
    blocks.undo_stack.undo()
    blocks.follow_proposal()
    assert not panel.outdated and panel.created
    assert "It stays here until you change it" in panel.kept.text()
    assert "The diagram changed since" not in panel.kept.text()
    blocks.undo_stack.redo()  # and the change again says so again
    blocks.follow_proposal()
    assert panel.outdated and "The diagram changed since" in panel.kept.text()


def test_a_fixed_diagram_clears_the_error_of_the_kept_proposal(
    window: MainWindow, qtbot: Any, plan: Path
) -> None:
    """PROP6-06: after Create, a diagram error fixed again left the error line and Export… off."""
    blocks, panel = _open(window, qtbot, plan)
    _apart(blocks, panel, qtbot)
    _create(blocks, panel, qtbot)
    blocks.proposal_facts = lambda: None  # type: ignore[method-assign]  # errors
    blocks._proposal_of = None
    blocks.follow_proposal()
    assert panel.held and panel.error.isVisibleTo(panel)
    assert not panel.export_button.isEnabled()
    del blocks.proposal_facts  # fixed again
    blocks._proposal_of = None
    blocks.follow_proposal()
    assert not panel.held and not panel.error.text()
    assert panel.export_button.isEnabled() and panel.created


def test_the_properties_stay_in_reach_and_close_keeps_the_goals(
    window: MainWindow, qtbot: Any, plan: Path
) -> None:
    """PROP6-03: with the panel shown, a link drawn put the cursor into the hidden Name of the
    Properties (typing renamed the link unseen), Enter and a double-click on a block did the
    same, and Close, the only way to the Properties, lost the ranked goals."""
    blocks, panel = _open(window, qtbot, plan)
    panel.set_goals(("apart", "fewest"))
    _settled(qtbot, panel)
    blocks.canvas.setFocus()
    qtbot.waitUntil(lambda: window.focusWidget() is blocks.canvas)
    iid = blocks.link("OBC", "TRX")
    assert iid is not None
    QApplication.processEvents()
    focus = window.focusWidget()
    assert focus is None or focus.isVisible()  # never a hidden field
    assert window.focusWidget() is not blocks.properties.if_name
    # Enter on the canvas: the Properties, the panel open behind them with its goals
    blocks.canvas.properties_requested.emit()
    QApplication.processEvents()
    assert blocks.side.currentIndex() == 0 and blocks.properties.isVisible()
    assert blocks.proposal_panel is panel
    assert "stays open behind the Properties" in window.statusBar().currentMessage()
    # the focus widget of the window: hasFocus needs an active window, which xcb does not promise
    qtbot.waitUntil(lambda: window.focusWidget() is blocks.properties.if_name)
    assert blocks.properties.if_name.isVisible()
    # the menu brings the panel back as it was
    blocks.actions_["propose_harnesses"].trigger()
    assert blocks.side.currentWidget() is panel
    assert panel.ticked_goals() == ["apart", "fewest"]
    # a double-click on a block: the Properties too
    blocks.activate(item_key("block", "OBC"))
    assert blocks.side.currentIndex() == 0 and blocks.proposal_panel is panel
    blocks.actions_["propose_harnesses"].trigger()
    # Close, then open again: the same goals in the same order
    panel.max_plugs.setValue(3)
    panel.close_button.click()
    QApplication.processEvents()
    assert blocks.proposal_panel is None
    blocks.actions_["propose_harnesses"].trigger()
    again = blocks.proposal_panel
    assert isinstance(again, ProposePanel) and again is not panel
    assert again.ticked_goals() == ["apart", "fewest"] and again.max_plugs.value() == 3
    _settled(qtbot, again)


def test_the_panel_is_named_and_close_has_a_letter(
    window: MainWindow, qtbot: Any, plan: Path
) -> None:
    """PROP6-07: a screen reader never said Propose harnesses, and the scroll area of the panel
    was an unnamed Tab stop. PROP6-08: Close was 23 Tab steps after Export…; it has Alt+O."""
    blocks, panel = _open(window, qtbot, plan)
    assert blocks.side.accessibleName() == "Propose harnesses for flatsat"
    assert panel.body.focusPolicy() == Qt.FocusPolicy.NoFocus
    assert QKeySequence.mnemonic(panel.close_button.text()).toString() == "Alt+O"
    assert panel.close_button.accessibleName() == "Close"
    taken = [
        w.text()
        for w in window.findChildren(QWidget)
        if isinstance(w, (QAbstractButton, QLabel))
        and w.isVisible()
        and QKeySequence.mnemonic(w.text()).toString() == "Alt+O"
    ]
    taken += [
        a.text()
        for a in window.menuBar().actions()
        if QKeySequence.mnemonic(a.text()).toString() == "Alt+O"
    ]
    assert taken == ["Cl&ose"]
    blocks.show_properties()
    assert blocks.side.accessibleName() == "Side panel"
    blocks.actions_["propose_harnesses"].trigger()
    panel.close_button.click()
    QApplication.processEvents()
    assert blocks.side.accessibleName() == "Side panel"


def test_the_json_filter_writes_a_json_file() -> None:
    """PROP6-09: the JSON filter with the suggested .txt name wrote text."""
    assert export_path("/p/harness-proposal.txt", "JSON (*.json)") == Path(
        "/p/harness-proposal.json"
    )
    assert export_path("/p/review", "JSON (*.json)") == Path("/p/review.json")
    assert export_path("/p/a.json", "JSON (*.json)") == Path("/p/a.json")
    assert export_path("/p/a.txt", "Text (*.txt)") == Path("/p/a.txt")
    assert export_path("/p/a.json", "Text (*.txt)") == Path("/p/a.json")  # typed: stays JSON


def test_a_laptop_shows_rows_of_the_proposal_and_the_lines_under_it(
    window: MainWindow, qtbot: Any, plan: Path
) -> None:
    """PROP6-02: on a 1366 x 768 laptop with the team goals and four box connectors to choose,
    the settings and the questions scrolled with the proposal: about one row showed, and the
    score, Created … and Wrote the proposal … were below the fold."""
    shutil.copy(FLATSAT / "config" / "proposal.json", plan / "config")  # the team goals
    window.resize(1366, 728)  # maximised, under a task bar
    QApplication.processEvents()
    blocks, panel = _open(window, qtbot, plan)
    p = _settled(qtbot, panel)
    assert len(p.asks) >= 4 and len(p.rows) >= 8
    qtbot.waitUntil(lambda: not panel._fit_timer.isActive())  # the line above the proposal
    table = panel.table
    port = table.viewport().rect()
    seen = [
        n
        for n in range(table.rowCount())
        if port.intersects(table.visualItemRect(table.item(n, panel.COL_NAME)))
    ]
    assert len(seen) >= 4, seen
    assert not table.visibleRegion().isEmpty()
    assert not panel.goals.visibleRegion().isEmpty()  # the goals stay in sight too
    assert not panel.score.visibleRegion().isEmpty()
    panel.confirm = lambda _t: True  # type: ignore[method-assign]
    assert panel.create_ticked()
    assert panel.export(plan / "proposal.txt") is not None
    lines = (panel.score, panel.kept, panel.others)
    # the lines area grows with its lines once the layout has run
    qtbot.waitUntil(lambda: all(x.isVisible() and not x.visibleRegion().isEmpty() for x in lines))
    bottom = panel.ok.mapTo(window, panel.ok.rect().bottomLeft()).y()
    assert bottom <= window.height()
