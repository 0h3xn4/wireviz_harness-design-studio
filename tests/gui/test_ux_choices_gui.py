# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The three UX choices Burki approved after the UX audit (UX-WIRES-12, UX-WIRES-13, UX-FILES-09):
sort and filter on the Wires tab (the view only), Ctrl+G for Group into one cable, and Open
example on the start card."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence

from hds.gui import strings as S
from hds.gui.main_window import MainWindow
from hds.gui.wires_table import natural_key
from hds.yaml_writer import HarnessDoc


def _wires(window: MainWindow) -> None:
    def build(d: HarnessDoc) -> None:
        for cid in ("J1", "J2", "J10"):
            d.add_connector(cid, "1-12")
        for pin in ("1", "2", "10", "3"):
            d.add_wire(("J1", pin), ("J2", pin))
        d.add_wire(("J10", "1"), ("J2", "11"))

    window.store.apply("Set up", build)
    window.tabs.setCurrentWidget(window.wires)


def _from(window: MainWindow) -> list[str]:
    return [r.from_end or "" for r in window.wires.model.rows]


def test_natural_key_puts_numbers_in_their_order() -> None:
    texts = ["J1:10", "J10:1", "J1:2", "", "j1:3"]
    assert sorted(texts, key=natural_key) == ["J1:2", "j1:3", "J1:10", "J10:1", ""]


def test_a_heading_click_sorts_up_down_then_file_order(window: MainWindow) -> None:
    _wires(window)
    file_order = ["J1:1", "J1:2", "J1:10", "J1:3", "J10:1"]
    assert _from(window) == file_order
    heading = window.wires.view.horizontalHeader()
    heading.sectionClicked.emit(0)
    assert _from(window) == ["J1:1", "J1:2", "J1:3", "J1:10", "J10:1"]
    assert heading.isSortIndicatorShown()
    assert window.statusBar().currentMessage() == S.WIRES_SORTED_UP.format(column="From")
    heading.sectionClicked.emit(0)
    assert _from(window) == ["J10:1", "J1:10", "J1:3", "J1:2", "J1:1"]
    heading.sectionClicked.emit(0)
    assert _from(window) == file_order and not heading.isSortIndicatorShown()
    # the view only: the file keeps its order
    assert [str(w.from_pin) for w in window.store.wires()] == ["1", "2", "10", "3", "1"]


def test_the_new_line_stays_last_and_a_typed_wire_goes_in_while_sorted(
    window: MainWindow,
) -> None:
    _wires(window)
    table = window.wires
    table.sort_by(0)
    model = table.model
    new = model.rowCount() - 1
    assert model.kind(new) == "new"
    model.setData(model.index(new, 0), "J1:4")
    model.setData(model.index(new, 1), "J2:4")
    assert len(window.store.wires()) == 6
    assert _from(window) == ["J1:1", "J1:2", "J1:3", "J1:4", "J1:10", "J10:1"]
    assert model.kind(model.rowCount() - 1) == "new"


def test_an_edit_in_a_sorted_view_moves_the_cursor_with_the_wire(window: MainWindow) -> None:
    _wires(window)
    table = window.wires
    table.sort_by(0)
    model = table.model
    row = _from(window).index("J1:1")
    model.setData(model.index(row, 0), "J1:11")  # sorts after J1:10 now
    assert model.rows_of(("W1", 1)) == [_from(window).index("J1:11")]
    assert table.after_edit == (_from(window).index("J1:11"), 0)


def test_the_filter_hides_wires_and_says_so_esc_shows_all(qtbot: Any, window: MainWindow) -> None:
    _wires(window)
    table = window.wires
    table.filter.setText("j10")
    assert _from(window) == ["J10:1"]
    assert table.filter_note.isVisibleTo(table)
    assert "1 of 5" in table.filter_note.text()
    assert table.model.kind(table.model.rowCount() - 1) == "new"  # still there
    qtbot.keyClick(table.filter, Qt.Key.Key_Escape)
    assert table.filter.text() == "" and len(_from(window)) == 5
    assert not table.filter_note.isVisibleTo(table)


def test_the_wires_tab_gives_its_keys_to_the_table(window: MainWindow) -> None:
    """The filter field does not take the focus from the table (UX-WIRES-01 stays)."""
    assert window.wires.focusProxy() is window.wires.view


def test_ctrl_g_groups_the_selected_wires_into_one_cable(window: MainWindow) -> None:
    _wires(window)
    act = window.actions_["group_cable"]
    assert act.shortcut() == QKeySequence("Ctrl+G")
    window.store.select(["wire:W1:1", "wire:W2:1"])
    act.trigger()
    cables = {
        w.cable
        for w in window.store.wires()
        if w.from_connector == "J1" and str(w.from_pin) in ("1", "2")
    }
    assert len(cables) == 1
    assert window.store.selection == [f"cable:{cables.pop()}"]
    window.store.select(["wire:W3:1"])
    act.trigger()  # one wire: nothing changes, and the status bar says why
    assert window.statusBar().currentMessage() == S.SELECT_TWO_WIRES


def test_ctrl_g_is_used_once(window: MainWindow) -> None:
    keys = [a.shortcut().toString() for a in window.actions_.values() if not a.shortcut().isEmpty()]
    assert keys.count("Ctrl+G") == 1


def test_the_start_card_opens_the_example_dialog(window: MainWindow, tmp_path: Path) -> None:
    window.recent.add(tmp_path / "a.yml")  # not the first start: the row to learn has it
    button = window.start_card.example_button
    assert button.isVisibleTo(window) and button.text() == S.START_EXAMPLE
    button.click()
    dialog = window.dialogs.get("examples")
    assert dialog is not None and dialog.isVisible()
    dialog.close()


def test_a_new_end_or_cable_in_the_wires_tab_does_not_open_the_cell_again(
    window: MainWindow,
) -> None:
    """A From, To or Cable edit that went in is not a refused edit: the cell must not open again
    with the typed text (the retry of UX-WIRES-03 took it for refused)."""
    _wires(window)
    table = window.wires
    model = table.model
    for column, text in ((0, "J1:4"), (1, "J2:5"), (2, "W9")):
        assert model.setData(model.index(0, column), text)
        assert table.retry is None
    assert window.store.doc.cables.get("W9") is not None
