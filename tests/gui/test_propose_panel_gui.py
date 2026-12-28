# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Propose harnesses… beside the diagram (SE day walk R238, batch B3): a panel on the System tab
in the place of the Properties, not a window over the canvas (HF10-13, decision D3); the
proposal stays after Create and Export… writes it for the review (HF10-20, decision D4); Create
has Alt+C (HF10-14). EXAMPLE data."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import pytest
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QAbstractButton, QApplication, QLabel, QWidget

from hds import block_edit
from hds.block_outputs import item_key
from hds.gui.block_harness_commands import PROPOSAL_CANVAS_LEAST
from hds.gui.main_window import MainWindow
from hds.gui.manual_window import TAB_TOPICS
from hds.gui.proposal_dialog import ProposePanel
from hds.proposal import Proposal

ROOT = Path(__file__).resolve().parents[2]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def plan(tmp_path: Path) -> Path:
    """The flatsat with its block diagram, config and library and no harness (as the fixture
    of test_proposal_gui)."""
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


def test_the_proposal_is_a_panel_beside_the_canvas(
    window: MainWindow, qtbot: Any, plan: Path
) -> None:
    """HF10-13: no window over the diagram: the panel takes the place of the Properties, the
    canvas stays shown beside it and takes clicks; a row selects its links there and a link
    selected there selects its row."""
    blocks, panel = _open(window, qtbot, plan)
    assert QApplication.activeModalWidget() is None
    assert panel.window() is window  # part of the main window, no window of its own
    assert blocks.side.currentWidget() is panel
    assert not blocks.properties.isVisible()
    assert panel.isVisible() and blocks.canvas.isVisible()
    canvas = blocks.canvas.geometry()
    area = panel.mapTo(blocks, panel.rect().topLeft())
    assert canvas.width() >= PROPOSAL_CANVAS_LEAST
    assert canvas.right() < area.x()  # beside, not over
    # a row shows its links on the canvas
    p = panel.proposal
    assert p is not None
    n = next(k for k, r in enumerate(p.rows) if len(r.links) > 1)
    panel.table.setCurrentCell(n, panel.COL_LINKS)
    keys = {item_key("interface", i) for i in p.rows[n].links}
    assert set(blocks.canvas.selected) == keys
    # a link selected on the canvas selects the row of its harness
    other = next(k for k, r in enumerate(p.rows) if k != n)
    blocks.canvas.select([item_key("interface", p.rows[other].links[0])])
    QApplication.processEvents()
    assert panel.table.currentRow() == other
    # the menu action again: the panel stays, the focus goes into its goals
    blocks.actions_["propose_harnesses"].trigger()
    assert blocks.proposal_panel is panel


def test_esc_goes_to_the_canvas_and_close_brings_the_properties_back(
    window: MainWindow, qtbot: Any, plan: Path
) -> None:
    blocks, panel = _open(window, qtbot, plan)
    panel.set_goals(("apart", "fewest"))
    _settled(qtbot, panel)
    sizes = blocks._side_sizes
    back: list[bool] = []
    panel.back.connect(lambda: back.append(True))
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    QTest.keyClick(panel.goals, Qt.Key.Key_Escape)
    assert back == [True]
    assert blocks.proposal_panel is panel and panel.ticked_goals() == ["apart", "fewest"]
    panel.close_button.click()
    QApplication.processEvents()
    assert blocks.proposal_panel is None
    assert blocks.side.currentIndex() == 0
    assert blocks.splitter.sizes() == sizes or sum(blocks.splitter.sizes()) == sum(sizes or [])
    assert not list(plan.glob("*.yml"))  # Close writes nothing


def test_the_proposal_follows_a_change_of_the_diagram(
    window: MainWindow, qtbot: Any, plan: Path
) -> None:
    """The canvas stays usable beside the panel: a link drawn there is in the next proposal."""
    blocks, panel = _open(window, qtbot, plan)
    before = {i for r in panel.proposal.rows for i in r.links}  # type: ignore[union-attr]
    taken = blocks.taken_link_ids()
    iid = block_edit.free_link_id(blocks.diagram, taken)
    assert blocks.apply(
        lambda d: block_edit.add_link(d, "OBC", "TRX", "RS422 spare", "data", taken)[0], "link"
    )
    blocks.follow_proposal()  # what the timer does once the changes stop
    p = _settled(qtbot, panel)
    assert iid not in before and iid in {i for r in p.rows for i in r.links}


def test_create_keeps_the_proposal_and_export_writes_it(
    window: MainWindow, qtbot: Any, plan: Path
) -> None:
    """HF10-20: after Create the goal order, the rows and the score stay, with the harnesses
    made from them; Export… writes them (text or JSON) for the review. A change of a goal ends
    it, and the next proposal leaves the created links as built."""
    blocks, panel = _open(window, qtbot, plan)
    panel.model_box.setCurrentIndex(panel.model_box.findData("Flatsat"))
    panel.set_goals(("apart", "fewest"))
    p = _settled(qtbot, panel)
    score = panel.score.text()
    assert p.count == 2
    panel.confirm = lambda _t: True  # type: ignore[method-assign]  # the CAN ends to fill in
    assert panel.create_ticked()
    made = sorted(x.stem for x in plan.glob("*.yml"))
    assert made == ["harness-1", "harness-2"]
    QApplication.processEvents()
    blocks.follow_proposal()  # the harnesses changed: the proposal stays as it was
    assert panel.proposal is p and panel.score.text() == score
    assert panel.created == ("harness-1", "harness-2")
    assert panel.kept.isVisible() and "Created harness-1, harness-2" in panel.kept.text()
    assert not panel.ok.isEnabled() and panel.export_button.isEnabled()
    assert not panel.create_ticked()  # no second Create of the same rows
    text = panel.export(plan / "proposal.txt")
    assert text is not None
    record = text.read_text(encoding="utf-8")
    assert record.startswith("Propose harnesses: flatsat\nWritten by Harness Design Studio ")
    assert "Created from this proposal: harness-1, harness-2." in record
    assert "Power and signals apart first, then fewest harnesses" in record
    assert "together: " in record and "Score: 2 harnesses" in record
    assert "Wrote the proposal to" in panel.others.text()
    data = json.loads(panel.export(plan / "proposal.json").read_text(encoding="utf-8"))  # type: ignore[union-attr]
    assert data["format"] == "hds-proposal" and data["created"] == ["harness-1", "harness-2"]
    assert [h["name"] for h in data["harnesses"]] == ["harness-1", "harness-2"]
    # a change ends the kept proposal; the created links are built now
    panel.set_goals(("fewest",))
    p2 = _settled(qtbot, panel)
    assert panel.created == () and not panel.kept.isVisible()
    assert p2.rows == () and len(p2.built) >= 10


def test_create_has_alt_c_and_the_panel_letters_are_free_in_the_window(
    window: MainWindow, qtbot: Any, plan: Path
) -> None:
    """HF10-14: Create had no Alt letter. The panel is part of the main window now, so its
    letters must be no letter of another control or menu that shows."""
    _blocks, panel = _open(window, qtbot, plan)
    mine = {
        panel.ok: "Alt+C",
        panel.save_team: "Alt+T",
        panel.export_button: "Alt+X",
    }
    for button, key in mine.items():
        assert QKeySequence.mnemonic(button.text()).toString() == key, button.text()
    taken: dict[str, list[str]] = {}
    texts: list[tuple[QWidget, str]] = [
        (w, w.text())
        for w in window.findChildren(QWidget)
        if isinstance(w, (QAbstractButton, QLabel)) and w.isVisible()
    ]
    texts += [(window, a.text()) for a in window.menuBar().actions()]
    for widget, text in texts:
        key = QKeySequence.mnemonic(text).toString()
        if key:
            taken.setdefault(key, []).append(f"{type(widget).__name__}:{text}")
    for key in mine.values():
        assert len(taken[key]) == 1, taken[key]


def test_f1_in_the_panel_opens_its_part_of_the_manual(
    window: MainWindow, qtbot: Any, plan: Path
) -> None:
    blocks, panel = _open(window, qtbot, plan)
    panel.goals.setFocus()
    qtbot.waitUntil(lambda: window.focusWidget() is panel.goals)
    assert window.help_topic() == TAB_TOPICS["propose"]
    assert TAB_TOPICS["propose"][1] == "propose-harnesses"
    blocks.canvas.setFocus()
    qtbot.waitUntil(lambda: window.focusWidget() is blocks.canvas)
    assert window.help_topic() == TAB_TOPICS["system"]


def test_a_diagram_with_errors_holds_the_proposal(
    window: MainWindow, qtbot: Any, plan: Path
) -> None:
    blocks, panel = _open(window, qtbot, plan)
    blocks.proposal_facts = lambda: None  # type: ignore[method-assign]
    blocks._proposal_of = None
    blocks.follow_proposal()
    assert panel.held and panel.error.text().startswith("No proposal: the diagram has errors")
    assert not panel.ok.isEnabled() and not panel.create_ticked()


def test_create_stays_in_sight_on_a_laptop_screen(
    window: MainWindow, qtbot: Any, plan: Path
) -> None:
    """1366 x 768, the window maximised: the parts scroll, the buttons do not, and the proposal
    shows."""
    window.resize(1366, 728)  # maximised, under a task bar
    QApplication.processEvents()
    blocks, panel = _open(window, qtbot, plan)
    QApplication.processEvents()
    for button in (panel.ok, panel.close_button, panel.export_button):
        assert button.isVisible() and not button.visibleRegion().isEmpty()
        bottom = button.mapTo(window, button.rect().bottomLeft()).y()
        assert bottom <= window.height()
    assert blocks.canvas.width() >= PROPOSAL_CANVAS_LEAST
    assert not panel.table.visibleRegion().isEmpty()
