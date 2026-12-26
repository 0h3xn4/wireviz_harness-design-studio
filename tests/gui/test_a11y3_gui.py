# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Accessibility audit 3 (roadmap R148, R-A11Y-50 to R-A11Y-65): what a screen reader hears of
the newest controls. The audit listened with Orca; these tests read the same texts and
announcements through `QAccessible` and the announce calls (the source of what Qt puts on the
bus).

- A11Y3-01: Up and Down in Find, Go to and Find command say the row they chose; Find on the
  System tab says which port it selected.
- A11Y3-02: the facts of a link in the Properties (Between, Harnesses needed, Status, Lines,
  Shield) and Swap ends are on the Tab path after Name.
- A11Y3-03: a table filled again is cleared first (the model is reset), and keeps its row.
- A11Y3-04: a line shown in a window of its own is not said again by the status bar; the box of
  a failed Save says it once and goes at the next try.
- A11Y3-05: the pin face says each pin once.
- A11Y3-06: Find says only the count per typed letter; the keys are in its description.
- A11Y3-07: a Tab step on a canvas is one sentence: the item and its place.
- A11Y3-08: after Export and Write report the focus is back on the button.
- A11Y3-09: Export project passes no focus along its ticks while it reads the folder.
- A11Y3-10 .. A11Y3-16: names and words (pins table, Edit type, "1 wire", Part ID column, Export
  text, filled fields described before the focus, empty highlight).

Each test fails before the fix. All values are EXAMPLE data (a copy of the flatsat example)."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import pytest
from conftest import make_active  # the conftest of tests/gui (its folder is on sys.path)
from PySide6.QtCore import QModelIndex, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QWidget,
)

from hds.gui import a11y, command_search, dialogs, edit_dialogs, window_base
from hds.gui import strings as S
from hds.gui.a11y import refill_rows, status_hushed
from hds.gui.cell_table import editor_name
from hds.gui.dialogs import MessageBox
from hds.gui.lookup import find_items
from hds.gui.main_window import MainWindow
from hds.gui.new_device_dialog import NewDeviceDialog
from hds.gui.types_dialog import EntryDialog
from hds.yaml_writer import ACCESSORY_COLUMN_KEYS, ACCESSORY_PART

FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    root = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, root, ignore=shutil.ignore_patterns("inputs"))
    return root


def _said(monkeypatch: pytest.MonkeyPatch, *modules: Any) -> list[str]:
    """What the modules ask a screen reader to say, in order."""
    said: list[str] = []
    for module in modules:
        monkeypatch.setattr(module, "announce", lambda _w, text: said.append(text))
    return said


def _system(window: MainWindow, flatsat: Path) -> Any:
    assert window.open_project(flatsat)
    window.tabs.setCurrentWidget(window.system)
    QApplication.processEvents()
    editor = window.diagram_editor()
    assert editor is not None
    return editor


# ---- A11Y3-01 (R-A11Y-50) -----------------------------------------------------------------------
def test_up_and_down_in_find_say_the_row_chosen(
    window: MainWindow, flatsat: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert window.open_file(flatsat / "W201.yml")
    finder = window.show_find()
    finder.text.setText("RTN")
    n = finder.results.count()
    assert n > 1
    said = _said(monkeypatch, edit_dialogs)
    QTest.keyClick(finder.text, Qt.Key.Key_Down)
    QTest.keyClick(finder.text, Qt.Key.Key_Down)
    second = " ".join(finder.results.item(1).text().split())
    assert said == [
        S.ROW_OF.format(text=" ".join(finder.results.item(0).text().split()), row=1, n=n),
        S.ROW_OF.format(text=second, row=2, n=n),
    ]
    QTest.keyClick(finder.text, Qt.Key.Key_Up)
    assert said[-1].endswith(f"(1 of {n})")
    finder.close()


def test_find_on_the_system_tab_says_the_port_it_selected(
    window: MainWindow, flatsat: Path
) -> None:
    editor = _system(window, flatsat)
    found = [f for f in editor.find_text("J1") if f.what]
    assert found, "a port row"
    first = found[0]
    assert first.what.startswith("port J1 of ")
    finder = window.show_find()
    finder.text.setText("J1")
    row = next(
        i for i in range(finder.results.count()) if finder.results.item(i).text() == first.text
    )
    finder.results.setCurrentRow(row)
    finder.show_current()
    assert window.statusBar().currentMessage().startswith(f"Selected {first.what}")
    # a block row still says the block
    assert window.show_diagram_items(["block:OBC"])
    assert window.statusBar().currentMessage().startswith("Selected OBC")
    finder.close()


def test_up_and_down_in_go_to_and_find_command_say_the_row(
    window: MainWindow, flatsat: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert window.open_project(flatsat)
    said = _said(monkeypatch, command_search)
    go_to = window.show_go_to()
    go_to.text.setText("OBC")
    n = go_to.results.topLevelItemCount()
    QTest.keyClick(go_to.text, Qt.Key.Key_Down)
    item = go_to.results.currentItem()
    assert item is not None
    words = " ".join(f"{item.text(0)}, {item.text(1)}".split())
    assert said[-1] == S.ROW_OF.format(text=words, row=2, n=n)
    go_to.close()
    finder = window.show_command_search()
    finder.text.setText("export")
    QTest.keyClick(finder.text, Qt.Key.Key_Down)
    QTest.keyClick(finder.text, Qt.Key.Key_Up)
    assert said[-1].startswith(finder.results.currentItem().text(0))  # type: ignore[union-attr]
    n = finder.results.topLevelItemCount()
    assert said[-1].endswith(f" of {n})") and said[-2].endswith(f" of {n})")  # each said
    finder.close()


# ---- A11Y3-02 (R-A11Y-51) -----------------------------------------------------------------------
def _tab_walk(start: QWidget, steps: int) -> list[QWidget]:
    out, w = [], start
    for _ in range(steps):
        w = w.nextInFocusChain()
        if w.isVisible() and w.isEnabled() and w.focusPolicy() & Qt.FocusPolicy.TabFocus:
            out.append(w)
    return out


def test_the_facts_of_a_link_are_on_the_tab_path(window: MainWindow, flatsat: Path) -> None:
    editor = _system(window, flatsat)
    editor.canvas.select(["interface:IF-1"])
    QApplication.processEvents()
    props = editor.properties
    facts = [props.ends, props.needs, props.if_status, props.if_lines]
    assert all(f.text() for f in facts)
    walk = _tab_walk(props.if_name, 60)
    for fact in facts:
        assert fact in walk, fact.text()
        assert fact.focusPolicy() & Qt.FocusPolicy.TabFocus
        assert fact.textInteractionFlags() & Qt.TextInteractionFlag.TextSelectableByKeyboard
    # after the fields, in the order shown: Between, then Swap ends, before Implement
    order = [walk.index(w) for w in (props.if_notes, props.ends, props.swap, props.needs)]
    assert order == sorted(order)
    assert walk.index(props.if_lines) < walk.index(props.implement_button)
    assert props.if_shield.focusPolicy() & Qt.FocusPolicy.TabFocus  # R145's row too
    assert props.block_links.focusPolicy() & Qt.FocusPolicy.TabFocus


# ---- A11Y3-03 (R-A11Y-52) -----------------------------------------------------------------------
def test_a_table_filled_again_is_cleared_first_and_keeps_its_row(qtbot: Any) -> None:
    table = QTableWidget(0, 2)
    qtbot.addWidget(table)
    resets: list[int] = []
    table.model().modelReset.connect(lambda: resets.append(1))
    refill_rows(table, 3)
    for r in range(3):
        table.setItem(r, 0, QTableWidgetItem(f"old {r}"))
    table.selectRow(1)
    refill_rows(table, 2)  # the new fill: the old cells are gone, not only written over
    assert resets and table.rowCount() == 2
    assert table.item(0, 0) is None
    assert table.currentRow() == 1 and table.selectionModel().isRowSelected(1, QModelIndex())


def test_the_types_table_is_reset_when_the_section_changes(
    window: MainWindow, flatsat: Path
) -> None:
    assert window.open_project(flatsat)
    types = window.show_types()
    assert types is not None
    table = types.table  # type: ignore[attr-defined]
    resets: list[int] = []
    table.model().modelReset.connect(lambda: resets.append(1))
    section = types.section  # type: ignore[attr-defined]
    section.setCurrentIndex(section.findData("harness_kinds"))
    assert resets
    keys = {table.item(r, 0).text() for r in range(table.rowCount())}
    assert "FM" in keys
    types.close()


# ---- A11Y3-04 (R-A11Y-53) -----------------------------------------------------------------------
def test_a_hushed_status_message_is_shown_and_not_said(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    said = _said(monkeypatch, window_base)
    with status_hushed():
        window.show_message("Exporting: the BOM (EXAMPLE)")
        window.show_message("Exporting: the BOM (EXAMPLE)")  # the same again: still quiet
    bar = window.statusBar()
    assert bar.currentMessage() == "Exporting: the BOM (EXAMPLE)"
    assert bar.accessibleDescription() == "Exporting: the BOM (EXAMPLE)"
    assert said == [] and a11y.status_said()
    window.show_message("Wrote 7 files.")
    assert said == ["Wrote 7 files."]


def test_the_export_steps_are_said_by_the_window_only(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    said = _said(monkeypatch, window_base)
    export = window.show_export()
    export._step("the BOM")
    assert window.statusBar().currentMessage() == S.EXPORT_RUNNING.format(step="the BOM")
    assert said == []
    export.close()


def test_a_failed_save_is_said_once_and_its_box_goes_at_the_next_try(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    said = _said(monkeypatch, window_base)
    window.show_error("Not saved (EXAMPLE): the name is refused.")
    box = window.error_box
    assert box is not None and box.isVisible()
    assert said == []  # the box says it
    monkeypatch.setattr(window, "commit_edits", lambda: "the name is refused")
    window.save()  # the next try: the old box goes, the new one comes
    assert box.isVisible()
    monkeypatch.setattr(window, "commit_edits", lambda: None)
    monkeypatch.setattr(window, "save_as", lambda path=None: True)
    window.save()
    assert not box.isVisible()


# ---- A11Y3-05 (R-A11Y-54) -----------------------------------------------------------------------
def test_the_pin_face_says_each_pin_once(
    window: MainWindow, flatsat: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert window.open_file(flatsat / "W201.yml")
    window.store.select(["conn:PCDU_J7"])
    QApplication.processEvents()
    panel = window.inspector.face_panel
    assert panel is not None
    picture = panel.picture
    order = picture.reading_order()
    assert len(order) > 1
    said = _said(monkeypatch, window_base)
    monkeypatch.setattr(picture, "hasFocus", lambda: True)
    picture.set_current(order[1])
    assert said == []  # its description says the pin
    assert window.statusBar().currentMessage() == picture.status_text()
    assert picture.status_text() in picture.accessibleDescription()
    monkeypatch.setattr(picture, "hasFocus", lambda: False)
    picture.set_current(order[0])  # a click elsewhere: the status bar says it
    assert said == [picture.status_text()]


# ---- A11Y3-06 (R-A11Y-55) -----------------------------------------------------------------------
def test_find_says_only_the_count_per_letter(
    window: MainWindow, flatsat: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert window.open_file(flatsat / "W201.yml")
    said = _said(monkeypatch, edit_dialogs, dialogs, a11y)
    finder = window.show_find()
    assert finder.accessibleDescription() == S.FIND_KEYS.strip()
    finder.text.setText("R")
    finder.text.setText("RT")
    finder.count_said.flush()  # once typing pauses (R-A11Y-96): the count of "RT" only
    assert said == [S.N_FOUND.format(n=finder.results.count())], said
    assert not [s for s in said if S.FIND_KEYS.strip() in s]
    assert finder.note.text().startswith(S.N_FOUND.format(n=finder.results.count()))
    finder.text.setText("zzzz-nothing")
    finder.count_said.flush()
    assert said[-1] == finder.note.text()  # why nothing: said once
    finder.close()


# ---- A11Y3-07 (R-A11Y-56) -----------------------------------------------------------------------
def test_a_tab_step_on_the_system_canvas_is_one_sentence(
    window: MainWindow, flatsat: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    editor = _system(window, flatsat)
    said = _said(monkeypatch, window_base)
    canvas = editor.canvas
    key = canvas.walk()
    assert key is not None
    text = canvas.accessibleDescription()
    assert "(1 of " in text and "Selected" not in text
    assert said == []  # the status bar shows it, the description says it
    assert window.statusBar().currentMessage() == " ".join(text.split())
    canvas.select(["block:OBC", "block:PCDU"])  # selected another way: named as before
    assert canvas.accessibleDescription() == "2 items selected."


# ---- A11Y3-08 (R-A11Y-57) -----------------------------------------------------------------------
def test_after_a_report_the_focus_is_on_the_button_again(
    window: MainWindow, flatsat: Path, qtbot: Any, tmp_path: Path
) -> None:
    assert window.open_project(flatsat)
    report = window.show_project_report()
    make_active(qtbot, report)
    report.write_button.setFocus()
    report._busy(True, tmp_path)
    report._busy(False)
    assert report.focusWidget() is report.write_button
    report.close()


def test_after_an_export_the_focus_is_on_the_button_again(window: MainWindow, qtbot: Any) -> None:
    export = window.show_export()
    make_active(qtbot, export)
    export.export_button.setFocus()
    export._busy(True)
    export._busy(False)
    assert export.focusWidget() is export.export_button
    export.close()


# ---- A11Y3-09 (R-A11Y-58) -----------------------------------------------------------------------
def test_export_project_passes_no_focus_along_its_ticks_while_busy(
    window: MainWindow, flatsat: Path, qtbot: Any
) -> None:
    assert window.open_project(flatsat)
    dialog = window.show_export_project()
    dialog.refresh(wait=True)
    make_active(qtbot, dialog)
    dialog.table.setFocus()
    seen: list[QWidget | None] = []
    QApplication.instance().focusChanged.connect(lambda _old, new: seen.append(new))  # type: ignore[union-attr]
    dialog._set_busy(True)
    assert dialog.pdf_option not in seen and dialog.overview_option not in seen
    dialog._set_busy(False)
    assert dialog.focusWidget() is dialog.table
    dialog.close()


# ---- A11Y3-10 .. A11Y3-16 (R-A11Y-59 .. R-A11Y-65) ----------------------------------------------
def test_the_pins_table_of_a_device_says_whose_pins(qtbot: Any, tmp_path: Path) -> None:
    d = NewDeviceDialog(lambda: tmp_path)
    qtbot.addWidget(d)
    d.edit_connector(0, 0, "J1")
    d.edit_connector(1, 0, "J2")
    d.select_connector(1)
    assert d.pin_table.accessibleName() == S.PINS_OF.format(cid="J2")
    d.select_connector(0)
    assert d.pin_table.accessibleName() == S.PINS_OF.format(cid="J1")


def test_the_edit_type_window_names_the_entry(window: MainWindow, flatsat: Path) -> None:
    assert window.open_project(flatsat)
    types = window.show_types()
    assert types is not None
    kinds = types.types.harness_kinds  # type: ignore[attr-defined]
    entry = next(k for k in kinds if k.key == "FM")
    dialog = EntryDialog("harness_kinds", entry, types)
    assert dialog.windowTitle() == "Edit type FM"
    dialog.close()
    types.close()


def test_one_wire_is_singular(window: MainWindow, flatsat: Path) -> None:
    assert window.open_file(flatsat / "W207.yml")
    rows = [f.text for f in find_items(window.store.doc, "C1") if f.text.startswith("Cable ")]
    assert rows and "1 wires" not in " ".join(rows)
    assert any("(1 wire" in r for r in rows)


def test_the_part_column_is_named_for_the_mass_budget(window: MainWindow, flatsat: Path) -> None:
    assert window.open_file(flatsat / "W201.yml")
    window.store.select(["conn:PCDU_J7"])
    QApplication.processEvents()
    table = window.inspector.accessories
    assert table is not None
    model = table.cells
    column = ACCESSORY_COLUMN_KEYS.index(ACCESSORY_PART)
    spoken = model.headerData(column, Qt.Orientation.Horizontal, Qt.ItemDataRole.AccessibleTextRole)
    assert spoken == S.ACCESSORY_PART_SPOKEN and "Part number" not in spoken
    assert model.headerData(column, Qt.Orientation.Horizontal) == "Part"  # shown as before
    assert editor_name(model, 0, column).startswith(S.ACCESSORY_PART_SPOKEN)


def test_the_export_text_names_the_label_list() -> None:
    assert "label list" in " ".join(S.EXPORT_TEXT.split())


def test_a_filled_field_is_described_before_it_gets_the_focus(qtbot: Any) -> None:
    host = QWidget()
    other = QLineEdit(host)  # holds the focus, as the canvas does while the Inspector fills
    edit = QLineEdit(host)
    edit.move(0, 40)
    edit.setAccessibleName("Name")
    edit.setPlaceholderText(S.NOT_GIVEN)
    qtbot.addWidget(host)
    host.show()
    qtbot.waitExposed(host)  # xcb draws only a mapped window
    other.setFocus()
    edit.blockSignals(True)  # as the Inspector fills its fields
    edit.setText("PCDU_J7")
    edit.blockSignals(False)
    assert not edit.hasFocus()
    # drawn: the description follows before any focus
    qtbot.waitUntil(lambda: edit.accessibleDescription() == "Name", timeout=3000)
    assert not edit.hasFocus()


def test_an_empty_highlight_offers_the_whole_diagram_first(
    window: MainWindow, flatsat: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    editor = _system(window, flatsat)
    seen: dict[str, str] = {}

    def look(box: QMessageBox) -> int:
        seen["text"] = box.text()
        default = box.defaultButton()
        assert isinstance(default, QPushButton)
        seen["default"] = default.text()
        default.click()
        return 0

    monkeypatch.setattr(MessageBox, "exec", look)
    assert editor.ask_highlighted_picture("not built yet", empty=True) is False
    assert seen["default"] == S.BLK_EXPORT_WHOLE and "holds nothing" in seen["text"]
    assert editor.ask_highlighted_picture("power") is True
    assert seen["default"] == S.BLK_EXPORT_HIGHLIGHTED


def test_the_read_only_lines_of_a_form_are_stops_in_its_order(qtbot: Any) -> None:
    host = QWidget()
    qtbot.addWidget(host)
    label = a11y.tab_readable(QLabel("Between OBC and PCDU (EXAMPLE)", host))
    assert label.focusPolicy() == Qt.FocusPolicy.StrongFocus
