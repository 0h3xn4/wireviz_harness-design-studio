# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Two findings of the Windows pass on 6.42.0 (WIN42-01, WIN42-02).

WIN42-01: in Propose harnesses, a box connector or a Kind chosen by keyboard (Alt+Down, Enter)
makes a new proposal, and the panel builds its drop-downs again. The focus went to the last
"Kind of harness-N" box, and the next Down arrow changed the kind of that harness. Now the focus
stays on the new drop-down of the same question or the same row.

WIN42-02: when Graphviz `dot` does not answer, the check at the start ran `dot` twice (2 s each)
in the window thread: the Workbench froze for about 4 s on every start. Now the check runs in a
worker; the home screen says what it found when the answer comes, and says nothing before."""

from __future__ import annotations

import shutil
import threading
from pathlib import Path
from typing import Any

import pytest
from conftest import make_active  # the conftest of tests/gui (its folder is on sys.path)
from PySide6.QtCore import Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QComboBox

from hds.gui import graphviz_check, main_window
from hds.gui import strings as S
from hds.gui.block_editor import BlockEditor
from hds.gui.main_window import MainWindow
from hds.gui.proposal_dialog import ProposePanel
from hds.proposal import Proposal

ROOT = Path(__file__).resolve().parents[2]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def plan(tmp_path: Path) -> Path:
    """The flatsat with its block diagram, config and library and no harness."""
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


def _panel(qtbot: Any, folder: Path) -> ProposePanel:
    blocks = BlockEditor(folder, lock_files=False)
    qtbot.addWidget(blocks)
    blocks.load()
    blocks.read_harnesses()
    facts = blocks.proposal_facts()
    assert facts is not None
    panel = ProposePanel(folder, blocks.diagram, facts, ["Flatsat", "Bench"], "Flatsat")
    qtbot.addWidget(panel)
    panel.show()
    qtbot.waitExposed(panel)
    _settled(qtbot, panel)
    return panel


def _ask_box(panel: ProposePanel, link: str) -> QComboBox:
    for n in range(panel.asks.rowCount()):
        box = panel.asks.cellWidget(n, 2)
        if isinstance(box, QComboBox) and box.accessibleName().endswith(f"{link} PCDU"):
            return box
    raise AssertionError(f"no question for {link}")


def _kind_boxes(panel: ProposePanel) -> list[QComboBox]:
    boxes = (panel.table.cellWidget(n, panel.COL_KIND) for n in range(panel.table.rowCount()))
    return [b for b in boxes if isinstance(b, QComboBox)]


# ---- WIN42-01: the focus stays on the drop-down that was used -----------------------------------
def test_a_box_connector_chosen_by_keyboard_keeps_the_focus_on_its_question(
    qtbot: Any, plan: Path
) -> None:
    panel = _panel(qtbot, plan)
    panel.model_box.setCurrentIndex(0)  # every model not built yet: rows with a Kind box too
    _settled(qtbot, panel)
    assert _kind_boxes(panel), "the test needs a Kind box after the questions"
    box = _ask_box(panel, "IF-6")
    make_active(qtbot, box)
    box.setFocus(Qt.FocusReason.TabFocusReason)
    assert QApplication.focusWidget() is box
    box.setCurrentIndex(box.findData("J5"))  # as Alt+Down, Down, Enter do
    _settled(qtbot, panel)
    now = _ask_box(panel, "IF-6")
    # the same questions: the drop-down is kept (W422-05); else it is made again
    assert QApplication.focusWidget() is now and now.currentData() == "J5"
    kinds = {b: b.currentData() for b in _kind_boxes(panel)}
    QTest.keyClick(QApplication.focusWidget(), Qt.Key.Key_Down)  # the next arrow: this question
    assert {b: b.currentData() for b in kinds} == kinds


def test_a_kind_chosen_by_keyboard_keeps_the_focus_on_the_kind_of_its_row(
    qtbot: Any, plan: Path
) -> None:
    panel = _panel(qtbot, plan)
    panel.model_box.setCurrentIndex(0)
    p = _settled(qtbot, panel)
    n = next(k for k, r in enumerate(p.rows) if r.links == ("IF-11",))
    box = panel.table.cellWidget(n, panel.COL_KIND)
    assert isinstance(box, QComboBox) and box.currentData() == "Bench"
    assert len(_kind_boxes(panel)) >= 2 and _kind_boxes(panel)[-1] is not box
    name = box.accessibleName()
    make_active(qtbot, box)
    box.setFocus(Qt.FocusReason.TabFocusReason)
    box.setCurrentIndex(box.findData("Flatsat"))
    p = _settled(qtbot, panel)
    focus = QApplication.focusWidget()
    assert isinstance(focus, QComboBox)  # the same box, kept (W422-05), or the new one
    assert focus.accessibleName() == name and focus.currentData() == "Flatsat"


def test_the_focus_elsewhere_stays_where_it_is_after_a_new_proposal(qtbot: Any, plan: Path) -> None:
    panel = _panel(qtbot, plan)
    make_active(qtbot, panel.goals)
    panel.goals.setFocus(Qt.FocusReason.TabFocusReason)
    _ask_box(panel, "IF-6").setCurrentIndex(1)  # e.g. a change made by the mouse
    _settled(qtbot, panel)
    assert QApplication.focusWidget() is panel.goals


# ---- WIN42-02: the check of Graphviz at the start runs in a worker ------------------------------
def test_the_start_check_of_graphviz_does_not_hold_the_window(
    qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    answer = threading.Event()
    threads: list[threading.Thread] = []

    def slow(timeout: float = 5.0) -> str:
        threads.append(threading.current_thread())
        answer.wait(10)  # a `dot` that does not answer, until the test lets it
        return graphviz_check.NO_ANSWER

    monkeypatch.setattr(main_window, "GRAPHVIZ_CHECK_MS", 0)
    monkeypatch.setattr(graphviz_check, "state", slow)
    win = MainWindow()
    qtbot.addWidget(win)
    win.show()
    qtbot.waitUntil(lambda: bool(threads))
    status = win.start_card.status_box
    try:
        assert threads[0] is not threading.main_thread()
        # the window answers meanwhile and says nothing yet about Graphviz
        beat: list[bool] = []
        QTimer.singleShot(0, lambda: beat.append(True))
        qtbot.waitUntil(lambda: bool(beat), timeout=1000)
        assert not status.isVisibleTo(win)
    finally:
        answer.set()
    qtbot.waitUntil(lambda: status.isVisibleTo(win))
    text = win.start_card.status_label.text()
    assert text == S.START_DOT_NO_ANSWER.format(seconds="2")
    win.graphviz_jobs.wait()


def test_a_graphviz_that_answers_later_leaves_the_card_without_a_word(
    qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(main_window, "GRAPHVIZ_CHECK_MS", 0)
    monkeypatch.setattr(graphviz_check, "state", lambda timeout=5.0: graphviz_check.READY)
    win = MainWindow()
    qtbot.addWidget(win)
    win.show()
    qtbot.waitUntil(lambda: win.graphviz_checked is not None)
    assert win.graphviz_checked is True
    assert not win.start_card.status_box.isVisibleTo(win)


def test_an_answer_older_than_a_check_asked_since_is_dropped(
    qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The check in the worker answers after a check asked in the window thread since (the
    tests ask so): the newer answer stays on the card."""
    answer = threading.Event()
    started = threading.Event()

    def slow(timeout: float = 5.0) -> str:
        started.set()
        answer.wait(10)
        return graphviz_check.MISSING

    monkeypatch.setattr(main_window, "GRAPHVIZ_CHECK_MS", 0)
    monkeypatch.setattr(graphviz_check, "state", slow)
    win = MainWindow()
    qtbot.addWidget(win)
    win.show()
    qtbot.waitUntil(started.is_set)
    monkeypatch.setattr(graphviz_check, "state", lambda timeout=5.0: graphviz_check.READY)
    assert win.check_graphviz()
    answer.set()
    win.graphviz_jobs.wait()
    QApplication.processEvents()
    assert win.graphviz_checked is True
    assert not win.start_card.status_box.isVisibleTo(win)


# ---- WIN42-07: the Change… menu has a name ------------------------------------------------------
def test_the_change_menu_is_named_after_its_harness(qtbot: Any, plan: Path) -> None:
    panel = _panel(qtbot, plan)
    panel.table.setCurrentCell(0, panel.COL_NAME)
    row = panel.current_row()
    assert row is not None
    menu = panel.change_menu()
    assert menu is not None
    assert menu.accessibleName() == S.PROP_CHANGE_MENU.format(name=row.name)
    assert menu.accessibleName() == f"Change {row.name}"
