# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Visual audit 10, batch B (the small fixes of the look): one blue main action per window and
a disabled one that looks disabled (VIS10-05), one empty state (VIS10-07), an Inspector that
does not cut its values (VIS10-08), a selected wire that can be seen (VIS10-11), a cable tag off
the wires (VIS10-12) and the goals of Propose harnesses in sight on a laptop (VIS10-24).
EXAMPLE data."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from PySide6.QtCore import QEvent, QPoint
from PySide6.QtGui import QHelpEvent, QPainterPathStroker
from PySide6.QtWidgets import QApplication, QLineEdit, QPushButton, QToolButton, QWidget

from hds.gui import strings as S
from hds.gui.block_editor import BlockEditor
from hds.gui.block_harness_commands import ManyHarnessDialog
from hds.gui.dialogs import EmptyNote
from hds.gui.harness_canvas_base import TAG_WIRE_CLEAR
from hds.gui.harness_canvas_items import SELECTED_HALO_WIDTH, WireItem
from hds.gui.inspector_widgets import CutValueTip, section_head
from hds.gui.main_window import MainWindow
from hds.gui.theme.qss import stylesheet

ROOT = Path(__file__).resolve().parents[2]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)
    return folder


def _primaries(root: QWidget) -> list[QPushButton]:
    return [b for b in root.findChildren(QPushButton) if b.property("primary") is True]


# ---- VIS10-05 -----------------------------------------------------------------------------------
def test_each_window_with_an_action_marks_one_main_action(
    window: MainWindow, flatsat: Path, qtbot: object
) -> None:
    window.open_file(flatsat / "W104.yml")
    QApplication.processEvents()
    register = window.show_change_register()
    assert _primaries(register) == [register.add_button]  # type: ignore[attr-defined]
    types = window.show_types()
    assert types is not None
    assert _primaries(types) == [types.add_button]  # type: ignore[attr-defined]
    check = window.show_check()
    assert _primaries(check) == [check.run_button]
    for dialog in (register, types, check):
        dialog.close()
    blocks = BlockEditor(flatsat, lock_files=False)
    qtbot.addWidget(blocks)  # type: ignore[attr-defined]
    blocks.load()
    blocks.read_harnesses()
    many = ManyHarnessDialog(
        flatsat,
        lambda m: blocks.batch_rows_for(None, m),
        blocks.built_text,
        list(blocks.types.offered_kinds()),
        "Flatsat",
    )
    qtbot.addWidget(many)  # type: ignore[attr-defined]
    assert _primaries(many) == [many.ok]


def test_a_disabled_main_action_looks_like_any_disabled_button() -> None:
    from hds.gui.theme.palette import role

    start = 'QPushButton[primary="true"]:disabled'
    rule = next(x for x in stylesheet().splitlines() if x.startswith(start))
    # the fill of every button, not the grey of a pressed one
    assert f"background: {role('bg.raised')};" in rule
    assert role("bg.hover") not in rule


# ---- VIS10-07 -----------------------------------------------------------------------------------
def test_the_empty_system_tab_has_the_empty_state_of_the_start_card(window: MainWindow) -> None:
    tab = window.system
    window.tabs.setCurrentWidget(tab)
    QApplication.processEvents()
    assert tab.note_icon.isVisibleTo(tab) and not tab.note_icon.pixmap().isNull()
    assert tab.note_button.property("primary") is True
    widest = tab.note_label.fontMetrics().averageCharWidth() * 72
    assert tab.note_label.width() <= widest + 1  # a column, not one line of 130 characters


def test_empty_lists_say_so_inside_them(window: MainWindow, flatsat: Path) -> None:
    find = window.show_find()
    note = find.findChild(EmptyNote)
    assert note is not None and note.isVisibleTo(find) and note.text() == S.LIST_EMPTY
    window.open_file(flatsat / "W104.yml")
    QApplication.processEvents()
    find.text.setText("CAN")
    find.search()
    assert find.results.count() and not note.isVisibleTo(find)
    find.close()
    standards = window.show_standards()
    table_note = standards.findChild(EmptyNote)
    assert table_note is not None and table_note.text() == S.STD_EMPTY
    assert table_note.isVisibleTo(standards) == (standards.table.rowCount() == 0)  # type: ignore[attr-defined]
    standards.close()


# ---- VIS10-08 -----------------------------------------------------------------------------------
def test_the_inspector_starts_wide_enough_for_its_values(qtbot: object, flatsat: Path) -> None:
    window = MainWindow()
    qtbot.addWidget(window)  # type: ignore[attr-defined]
    window.resize(1280, 728)
    window.show()
    window.open_file(flatsat / "W104.yml")
    QApplication.processEvents()
    sizes = window.splitter.sizes()
    assert sizes[1] >= 390, sizes  # 335 before (VIS10-08)


def test_the_section_heads_of_the_inspector_read_as_heads() -> None:
    head = section_head(S.HFIELD_HEADING)
    assert head.font().weight() >= 600 and head.property("muted") is not True


def test_a_cut_value_shows_whole_in_its_tooltip(
    qtbot: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    from hds.gui import inspector_widgets

    shown: list[str] = []
    monkeypatch.setattr(
        inspector_widgets.QToolTip, "showText", lambda _p, text, *_a: shown.append(text)
    )
    edit = QLineEdit("W104 CAN bus: OBC to PCDU and ADCS, with a long title")
    qtbot.addWidget(edit)  # type: ignore[attr-defined]
    edit.setToolTip("The title of the harness")
    edit.resize(120, 30)
    tip = CutValueTip()
    event = QHelpEvent(QEvent.Type.ToolTip, QPoint(1, 1), QPoint(1, 1))
    assert tip.eventFilter(edit, event)
    assert shown == [f"{edit.text()}\n\nThe title of the harness"]
    edit.setText("W104")
    assert not tip.eventFilter(edit, event)  # it fits: the help alone, as Qt shows it


# ---- VIS10-11 -----------------------------------------------------------------------------------
def test_a_selected_wire_has_a_band_wider_than_its_outline() -> None:
    assert SELECTED_HALO_WIDTH > 10  # wider than the dashed outline, 5 px on each side
    item = WireItem("W1", 1, [], "")
    assert item.pen().widthF() >= SELECTED_HALO_WIDTH  # the box holds the whole band


# ---- VIS10-12 -----------------------------------------------------------------------------------
def test_the_cable_tag_sits_on_no_wire(window: MainWindow, flatsat: Path) -> None:
    window.open_file(flatsat / "W204.yml")
    QApplication.processEvents()
    canvas = window.canvas
    assert canvas.cable_labels
    for cable, tag in canvas.cable_labels.items():
        rect = tag.sceneBoundingRect()
        for item in canvas.scene().items(rect):
            if isinstance(item, WireItem):
                stroker = QPainterPathStroker()
                stroker.setWidth(TAG_WIRE_CLEAR)
                assert not stroker.createStroke(item.path()).intersects(rect), (cable, item.wire)


# ---- VIS10-24 -----------------------------------------------------------------------------------
def test_the_goals_of_propose_show_whole_on_a_laptop(
    window: MainWindow, flatsat: Path, qtbot: object
) -> None:
    window.resize(1366, 728)
    editor = window.show_block_diagram(flatsat)
    assert editor is not None
    editor.propose_harnesses()
    panel = editor.proposal_panel
    assert panel is not None
    QApplication.processEvents()
    assert isinstance(panel.up, QToolButton) and not panel.up.icon().isNull()
    assert isinstance(panel.down, QToolButton) and not panel.down.icon().isNull()
    assert panel.up.accessibleName() == S.PROP_UP_NAME
    assert not panel.goals.horizontalScrollBar().isVisible()
    goals = panel.goals
    for n in range(goals.count()):
        rect = goals.visualItemRect(goals.item(n))
        assert goals.viewport().rect().contains(rect), goals.item(n).text()
    assert panel.save_team.property("ghost") is True
    panel.close()
    QApplication.processEvents()
