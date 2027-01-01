# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Accessibility audit 4 and visual audit 9 (roadmap R239, fixed by R242): Propose harnesses,
Compare goal orders, the Category of a link type, the start card and Pins of a link, with a
screen reader and on a laptop screen. EXAMPLE data (the flatsat example)."""

from __future__ import annotations

import shutil
import sys
from pathlib import Path
from typing import Any

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QCompleter,
    QListWidgetItem,
    QTableWidget,
    QWidget,
)

from hds.gui import strings as S
from hds.gui.block_editor import BlockEditor
from hds.gui.main_window import MainWindow
from hds.gui.proposal_dialog import (
    ASK_ROWS_MOST,
    PROPOSAL_ROWS_LEAST,
    CompareDialog,
    ProposePanel,
)
from hds.gui.types_dialog import EntryDialog
from hds.proposal import Proposal
from hds.vocabulary import load_types

ROOT = Path(__file__).resolve().parents[2]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"


def _one_name_each(folder: Path) -> None:
    """The PCDU of `folder` with one interface name per connector, so that box connectors are
    to choose (as the helper of test_proposal_gui)."""
    pcdu = folder / "library" / "PCDU.meta.yaml"
    text = pcdu.read_text(encoding="utf-8")
    for names, one in (
        ("    - 28 V power OBC\n    - 28 V power TRX\n", " 28 V power out A\n"),
        ("    - 28 V power ADCS\n    - 28 V power wheel\n", " 28 V power out B\n"),
    ):
        text = text.replace(f"interface:\n{names}", f"interface:{one}")
    pcdu.write_text(text, encoding="utf-8")


def _settled(qtbot: Any, dialog: ProposePanel) -> Proposal:
    """Wait for the worker and let its answer arrive."""
    dialog.jobs.wait()
    qtbot.waitUntil(lambda: not dialog.working.text())
    assert dialog.proposal is not None
    return dialog.proposal


def _dialog(qtbot: Any, folder: Path) -> tuple[BlockEditor, ProposePanel]:
    blocks = BlockEditor(folder, lock_files=False)
    qtbot.addWidget(blocks)
    blocks.load()
    blocks.read_harnesses()
    facts = blocks.proposal_facts()
    assert facts is not None
    dialog = ProposePanel(folder, blocks.diagram, facts, ["Flatsat", "Bench"], "Flatsat")
    qtbot.addWidget(dialog)
    return blocks, dialog


def _item(dialog: ProposePanel, goal: str) -> QListWidgetItem:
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


def _rows_in_sight(table: QTableWidget) -> int:
    """The rows of `table` shown whole in its viewport."""
    port = table.viewport().height()
    tops = [(table.rowViewportPosition(r), table.rowHeight(r)) for r in range(table.rowCount())]
    return sum(1 for top, h in tops if 0 <= top and top + h <= port)


def _said(monkeypatch: pytest.MonkeyPatch, module: str) -> list[str]:
    said: list[str] = []
    monkeypatch.setattr(f"{module}.announce", lambda _w, text: said.append(text))
    return said


# ---- A11Y4-01: the goal list changes in place ----
def test_a_tick_or_a_move_of_a_goal_changes_the_list_in_place(qtbot: Any, plan: Path) -> None:
    """A list that was cleared and filled again made a screen reader read the whole window
    again (intro, list, help) after each tick or move; the items are changed in place now."""
    _blocks, dialog = _dialog(qtbot, plan)
    _settled(qtbot, dialog)
    model = dialog.goals.model()
    rebuilt: list[str] = []
    model.rowsRemoved.connect(lambda *_a: rebuilt.append("removed"))
    model.rowsInserted.connect(lambda *_a: rebuilt.append("inserted"))
    model.modelReset.connect(lambda: rebuilt.append("reset"))
    _item(dialog, "apart").setCheckState(Qt.CheckState.Checked)
    _item(dialog, "fewest").setCheckState(Qt.CheckState.Checked)
    _settled(qtbot, dialog)
    assert dialog.ticked_goals() == ["apart", "fewest"]
    assert dialog.goals.item(0).text() == "1. Power and signals apart"
    dialog.goals.setCurrentRow(0)
    dialog.move_goal(1)
    _settled(qtbot, dialog)
    assert dialog.ticked_goals() == ["fewest", "apart"]
    assert dialog.goals.item(1).text() == "2. Power and signals apart"
    assert dialog.goals.currentRow() == 1  # the moved goal stays current
    _item(dialog, "apart").setCheckState(Qt.CheckState.Unchecked)
    _settled(qtbot, dialog)
    assert dialog.ticked_goals() == ["fewest"] and rebuilt == []
    # the intro is one sentence below 25 words; the rest is help of the table and of Create
    intro = S.PROP_INTRO.format(folder="flatsat")
    assert len(intro.split()) < 25 and intro.count(". ") == 0
    assert "No file is overwritten" in dialog.ok.toolTip()
    assert dialog.table.accessibleDescription() == S.PROP_TABLE_HELP


# ---- A11Y4-02 and A11Y4-03: Create says what it does; a row ticked or left out is said ----
def test_create_is_named_by_its_text_and_a_row_ticked_off_is_said(
    qtbot: Any, plan: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    said = _said(monkeypatch, "hds.gui.proposal_dialog")
    _blocks, dialog = _dialog(qtbot, plan)
    p = _settled(qtbot, dialog)
    assert dialog.ok.accessibleName() == f"Create {p.count}"
    assert dialog.ok.accessibleName() == dialog.ok.text().replace("&", "")  # not "OK"
    said.clear()
    name = dialog.table.item(1, dialog.COL_NAME)
    assert name is not None
    name.setCheckState(Qt.CheckState.Unchecked)
    assert dialog.ok.accessibleName() == f"Create {p.count - 1}"
    assert said == [f"{name.text()} left out, Create {p.count - 1}"]
    name.setText("W102")  # a new name alone says nothing
    assert len(said) == 1
    name.setCheckState(Qt.CheckState.Checked)
    assert said[-1] == f"W102 ticked, Create {p.count}"


# ---- A11Y4-04: the Kind choices follow their table and carry the harness name ----
def test_the_kind_choices_come_after_the_table_with_their_harness(qtbot: Any, plan: Path) -> None:
    _blocks, dialog = _dialog(qtbot, plan)
    dialog.model_box.setCurrentIndex(0)  # every model not built yet: a Bench harness
    p = _settled(qtbot, dialog)
    n = next(k for k, r in enumerate(p.rows) if r.links == ("IF-11",))
    box = dialog.table.cellWidget(n, dialog.COL_KIND)
    assert isinstance(box, QComboBox)
    assert _tab_after(dialog, dialog.table) is box  # not after Cancel
    if sys.platform.startswith("linux"):  # Orca reads the value as the name of a combo
        assert box.accessibleDescription().startswith(f"Kind of {p.rows[n].name}")
    item = dialog.table.item(n, dialog.COL_NAME)
    assert item is not None
    item.setText("BENCH-1")
    assert box.accessibleName() == "Kind of BENCH-1"


# ---- A11Y4-05 and VIS9-02: Compare ----
def test_compare_shows_every_goal_result_whole(qtbot: Any, plan: Path) -> None:
    _blocks, dialog = _dialog(qtbot, plan)
    _settled(qtbot, dialog)
    dialog.max_plugs.setValue(4)
    dialog.set_goals(("one-type", "apart", "fewest", "plugs", "subsystem"))
    _settled(qtbot, dialog)
    got: list[list[Proposal]] = []
    dialog.choose_order = lambda proposals: got.append(proposals)  # type: ignore[assignment,method-assign,func-returns-value]
    dialog.ask_compare()
    _settled(qtbot, dialog)
    compare = CompareDialog(got[0])
    qtbot.addWidget(compare)
    compare.show()
    qtbot.waitExposed(compare)
    QApplication.processEvents()
    table = compare.table
    count = table.item(1, 0)
    assert count is not None and count.text() == f"{got[0][0].count} harnesses"
    for row in range(table.rowCount()):
        assert table.rowHeight(row) >= table.sizeHintForRow(row)  # no result cut ("…: met")
    assert _rows_in_sight(table) == table.rowCount()  # the last goal row too


# ---- VIS9-01 and VIS9-04: a laptop screen and a small window ----
def test_a_laptop_screen_shows_rows_of_the_proposal_and_every_question(
    qtbot: Any, plan: Path
) -> None:
    """1366 x 768: the window gets 90 % of the screen (1229 x 691)."""
    _one_name_each(plan)  # six box connectors to choose
    _blocks, dialog = _dialog(qtbot, plan)
    dialog.resize(1229, 691)
    dialog.show()
    qtbot.waitExposed(dialog)
    p = _settled(qtbot, dialog)
    QApplication.processEvents()
    assert len(p.asks) > ASK_ROWS_MOST
    # For model sits beside the goals now: Tab follows the band from left to right
    assert _tab_after(dialog, dialog.save_team) is dialog.model_box
    assert _rows_in_sight(dialog.asks) >= ASK_ROWS_MOST
    assert _rows_in_sight(dialog.table) >= PROPOSAL_ROWS_LEAST
    # the line between the questions and the proposal moves: more questions in sight, and
    # the proposal keeps its least rows
    dialog.split.setSizes([10_000, 1])
    QApplication.processEvents()
    assert _rows_in_sight(dialog.asks) > ASK_ROWS_MOST
    assert dialog.table.height() >= dialog.table.minimumHeight()


def test_a_small_window_keeps_its_parts_apart(qtbot: Any, plan: Path) -> None:
    _blocks, dialog = _dialog(qtbot, plan)
    dialog.show()
    qtbot.waitExposed(dialog)
    _settled(qtbot, dialog)
    dialog.set_goals(("apart", "plugs", "fewest", "one-type", "subsystem"))
    _settled(qtbot, dialog)
    for width in (760, 400):
        dialog.resize(width, 560)
        QApplication.processEvents()
        dialog.layout().activate()

        def span(w: Any) -> tuple[int, int]:
            top = w.mapTo(dialog, w.rect().topLeft()).y()
            return top, top + w.height()

        # Up and Down beside the goals, Save for team on the line above them (VIS10-24)
        column = [dialog.save_team, dialog.up, dialog.down]
        for a, b in zip(column, column[1:], strict=False):
            assert span(a)[1] <= span(b)[0]
        assert span(dialog.save_team)[1] <= span(dialog.goals)[0]
        # the settings scroll above the proposal, the score lines below it out of the scroll
        # (PROP6-02); Create stays in sight below them (HF10-13)
        order = [dialog.goals, dialog.sentence]
        for a, b in zip(order, order[1:], strict=False):
            assert span(a)[1] <= span(b)[0], (a.objectName(), b.objectName())
        order = [dialog.body, dialog.table, dialog.notes, dialog.ok]
        for a, b in zip(order, order[1:], strict=False):
            assert span(a)[1] <= span(b)[0], (a.objectName(), b.objectName())
        # the score begins in sight; a long one scrolls in its lines
        assert span(dialog.notes)[0] <= span(dialog.score)[0] < span(dialog.notes)[1]
        assert span(dialog.ok)[1] <= dialog.height()
        assert dialog.sentence.height() >= dialog.sentence.heightForWidth(dialog.sentence.width())


# ---- A11Y4-07, A11Y4-08 and VIS9-03: the Category of a link type ----
def test_the_category_note_is_said_and_shown_whole(
    qtbot: Any, plan: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    said = _said(monkeypatch, "hds.gui.a11y")
    config = plan / "config"
    can = next(i for i in load_types(config).interface_types if i.key == "can")
    entry = EntryDialog("interface_types", can, config_dir=config)
    qtbot.addWidget(entry)
    entry.show()
    qtbot.waitExposed(entry)
    completer = entry.category_field.completer()
    assert completer is not None
    assert completer.completionMode() == QCompleter.CompletionMode.PopupCompletion
    assert completer.popup().accessibleName() == S.TYPES_CATEGORY_LIST
    # the person types in the field: its focus as a desktop gives it to an active window, which
    # an X server without a window manager may not make the entry window
    monkeypatch.setattr(entry.category_field, "hasFocus", lambda: True)
    for n in range(1, 6):  # typed letter by letter: said once, after the last letter
        entry.category_field.setText("sgnal"[:n])
    note = entry.category_note.text()
    assert note.startswith("sgnal is not a category")
    assert entry.category_said.pending == note and said == []
    qtbot.waitUntil(lambda: said == [note])
    QApplication.processEvents()
    label = entry.category_note
    assert label.height() >= label.heightForWidth(label.width())  # its last line too
    # the note is said at once when the person leaves the field
    entry.category_field.setText("powr")
    assert entry.category_said.pending
    entry.category_field.editingFinished.emit()
    assert said[-1] == entry.category_note.text() and not entry.category_said.pending
    entry.category_field.setText("signal")
    assert entry.category_note.isHidden() and not entry.category_said.pending


# ---- A11Y4-06: the start card says that Graphviz cannot draw ----
def test_the_start_card_says_once_that_graphviz_did_not_answer(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    said = _said(monkeypatch, "hds.gui.start_card")
    card = window.start_card
    card.set_graphviz(True)
    assert said == []
    card.set_graphviz(False, "Graphviz did not answer.")
    card.set_graphviz(False, "Graphviz did not answer.")  # the same again: said once
    assert said == ["Graphviz did not answer."]


# ---- VIS9-06 and VIS9-07: words ----
def test_the_reading_line_and_the_about_text() -> None:
    assert "rows above may be old" in S.LINKPINS_READING  # the line is under the rows
    about = S.ABOUT.format(version="X", wireviz="Y")
    assert "(ISC, MIT)\n\nThe rules and manuals refer" in about  # not one of the credits
