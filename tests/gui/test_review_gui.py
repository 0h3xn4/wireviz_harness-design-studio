# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The review and import parts of the Workbench (wave 10):

- the Pin matrix tab (`hds.gui.pin_matrix_tab`): the rows of the plan's Pin matrix, read only,
  updated after each edit (also 2,000 wires, timed), a double click selects the wire;
- the pin table in the Inspector (`hds.gui.pin_table.PinTablePanel`) for one connector: edit,
  paste and the pin notes as one undo step each; Delete empties a cell and never deletes the
  connector; the connector Notes field (WireViz `notes`);
- File > Import (`hds.gui.tool_import_gui`): a harness of the tool format opens as a new unsaved
  harness with the notes in one message box, a save copies its pictures; the part templates go
  into a library folder, and an entry that is there is replaced only when the person says so.

Each `.yml` written parses with upstream WireViz (rule 3). All data is EXAMPLE data."""

from __future__ import annotations

import copy
import io
import shutil
import struct
import sys
import time
import zlib
from contextlib import redirect_stdout
from pathlib import Path
from typing import Any

import pytest
import yaml
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication, QKeySequence
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from hds.adapter import load_harness, view_of
from hds.gui import strings as S
from hds.gui import tool_import_gui
from hds.gui.commands import conn_id, wire_id
from hds.gui.main_window import MainWindow
from hds.gui.pin_matrix_tab import without_pictures
from hds.gui.pin_table import PinTableDialog, pin_rows, pin_table_columns
from hds.pin_matrix import NOT_CONNECTED, pin_matrix
from hds.tool_import import ToolHarnessDoc, import_tool_harness
from hds.yaml_writer import HarnessDoc
from wireviz import wireviz

ROOT = Path(__file__).resolve().parents[2]
TOOL = ROOT / "tests" / "fixtures" / "tool_format"
Boxes = list[tuple[str, str, str]]


def _upstream(path: Path) -> dict[str, Any]:
    """The `.yml` as upstream WireViz reads it (no hds code)."""
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    with redirect_stdout(io.StringIO()):
        wireviz.parse(copy.deepcopy(data), return_types="harness", image_paths=[path.parent])
    return dict(data)


def _harness(doc: HarnessDoc) -> None:
    doc.add_connector("J1", "1-4", type="EXAMPLE plug")
    doc.add_connector("J2", "1-4")
    doc.set_signal("J1", "1", "PWR_EX")
    doc.add_wire(("J1", "1"), ("J2", "2"), colour="RD")
    doc.add_wire(("J1", "2"), ("J2", "1"))


@pytest.fixture
def filled(window: MainWindow) -> MainWindow:
    window.store.apply("set-up", _harness)
    window.store.undo_stack.clear()
    return window


@pytest.fixture
def boxes(monkeypatch: pytest.MonkeyPatch) -> Boxes:
    """The message boxes shown (title, text, second text); each is closed without a button, but
    "Replace" is clicked when `answer.replace` is set, and the question about lengths without a
    unit (R45) is answered with "Metres (m)", the unit that WireViz reads."""
    shown: Boxes = []

    def answer(box: QMessageBox) -> int:
        shown.append((box.windowTitle(), box.text(), box.informativeText()))
        replace = [b for b in box.buttons() if b.text() == S.REPLACE]
        if replace and getattr(answer, "replace", False):
            replace[0].click()
        metres = [b for b in box.buttons() if b.text() == S.LENGTH_IN_M]
        if metres:
            metres[0].click()
        return 0

    monkeypatch.setattr(QMessageBox, "exec", answer)
    return shown


# ---- the Pin matrix tab -------------------------------------------------------------------------


def test_the_pin_matrix_tab_shows_the_rows_of_the_plan(window: MainWindow, bench_yml: Path) -> None:
    assert window.open_file(bench_yml)
    tab = window.pin_matrix
    window.tabs.setCurrentWidget(tab)
    QApplication.processEvents()
    assert window.tabs.tabText(window.tabs.indexOf(tab)) == "Pin matrix"
    want = pin_matrix(load_harness(bench_yml))
    assert tab.model.matrix == want
    m = tab.model
    assert [m.headerData(c, Qt.Orientation.Horizontal) for c in range(m.columnCount())] == list(
        want.head
    )
    first = want.rows[0]
    assert first.kind == "heading" and tab.view.columnSpan(0, 0) == m.columnCount()
    for r in range(m.rowCount()):  # read only
        assert not m.flags(m.index(r, 1)) & Qt.ItemFlag.ItemIsEditable
    assert tab.view.accessibleName() == S.PIN_MATRIX_TABLE


def test_the_pin_matrix_follows_edits_undo_and_redo(filled: MainWindow) -> None:
    window, store = filled, filled.store
    tab = window.pin_matrix
    window.tabs.setCurrentWidget(tab)
    QApplication.processEvents()

    def cells(pin: str) -> list[tuple[str, ...]]:
        return [r.cells for r in tab.model.matrix.rows if r.kind == "pin" and r.cells[0] == pin]

    assert cells("1")[0][:5] == ("1", "PWR_EX", "W1:1", "RD", "red")
    assert cells("3")[0][2] == NOT_CONNECTED
    store.apply("signal", lambda d: d.set_signal("J1", "1", "RTN_EX"))
    QApplication.processEvents()
    assert cells("1")[0][1] == "RTN_EX"
    store.undo_stack.undo()
    QApplication.processEvents()
    assert cells("1")[0][1] == "PWR_EX"
    # hidden, the tab only notes the change and reads the harness when it shows
    window.tabs.setCurrentWidget(window.harness_page)
    store.undo_stack.redo()
    QApplication.processEvents()
    assert cells("1")[0][1] == "PWR_EX"
    window.tabs.setCurrentWidget(tab)
    QApplication.processEvents()
    assert cells("1")[0][1] == "RTN_EX"


def test_a_double_click_on_a_wire_selects_it_on_the_canvas(filled: MainWindow) -> None:
    window, tab = filled, filled.pin_matrix
    window.tabs.setCurrentWidget(tab)
    QApplication.processEvents()
    rows = tab.model.matrix.rows
    at = next(i for i, r in enumerate(rows) if r.wire == ("W2", "1"))
    index = tab.model.index(at, 2)
    tab.view.doubleClicked.emit(index)  # what a double click on the row gives
    assert window.store.selection == [wire_id("W2", 1)]
    assert window.tabs.currentWidget() is window.harness_page
    window.tabs.setCurrentWidget(tab)
    assert tab.activate(0)  # a heading row selects its connector (UX-WIRES-11)
    assert window.store.selection == [conn_id(rows[0].connector)]


def test_the_pin_matrix_of_2000_wires_is_fast(window: MainWindow, tmp_path: Path) -> None:
    sys.path.insert(0, str(ROOT / "tools"))
    try:
        import make_large_harness as gen
    finally:
        sys.path.remove(str(ROOT / "tools"))
    out = tmp_path / "large.yml"
    gen.write(out, 20, 200, meta=True)
    assert window.open_file(out)
    tab = window.pin_matrix
    window.tabs.setCurrentWidget(tab)
    QApplication.processEvents()
    start = time.perf_counter()
    window.store.apply("signal", lambda d: d.set_signal(next(iter(d.connectors)), "1", "EX_S"))
    QApplication.processEvents()
    tab.wait()  # read in the worker (LAG2-06)
    seconds = time.perf_counter() - start
    print(f"Edit and Pin matrix of 2,000 wires: {seconds:.2f} s")
    assert sum(r.wire is not None for r in tab.model.matrix.rows) == 2000
    assert seconds < 6.0  # the limit of an edit (REQ-PERF-01); about 0.3 s measured


# ---- the pin table in the Inspector -------------------------------------------------------------


def test_one_connector_shows_its_pin_table_in_the_inspector(filled: MainWindow) -> None:
    window, store = filled, filled.store
    store.select([conn_id("J1")])
    QApplication.processEvents()
    panel = window.inspector.pin_panel
    assert panel is not None and panel.isVisible() and panel.cid == "J1"
    assert panel.model.headers[-1] == S.NOTES_COLUMN
    assert panel.model.rows == pin_rows(store.doc, "J1")
    assert panel.table.accessibleName() == S.PIN_PANEL_NAME.format(cid="J1")
    m = panel.model
    notes = m.headers.index(S.NOTES_COLUMN)
    assert m.setData(m.index(1, notes), "EXAMPLE pin note", Qt.ItemDataRole.EditRole)
    assert store.doc.meta.pin("J1", "2").notes == "EXAMPLE pin note"
    assert store.undo_stack.count() == 1
    assert panel.paste_cells(2, 2, [["EX function", "in", "5V"], ["EX return", "out", "GND"]])
    assert store.undo_stack.count() == 2  # the paste is one step
    assert store.doc.meta.pin("J1", "4").level == "GND"
    assert not panel.paste_cells(0, 3, [["sideways"]])  # the rules of the Pin table window
    assert store.undo_stack.count() == 2
    store.undo_stack.undo()
    assert panel.model.rows[3][2:5] == ["", "", ""]
    for kind in ([conn_id("J1"), conn_id("J2")], ["pin:J1:1"], []):
        store.select(kind)
        QApplication.processEvents()
        assert window.inspector.pin_panel is None


def test_delete_in_the_pin_table_empties_the_cell_only(filled: MainWindow) -> None:
    window, store = filled, filled.store
    store.select([conn_id("J1")])
    QApplication.processEvents()
    panel = window.inspector.pin_panel
    assert panel is not None
    table = panel.table
    table.setFocus()
    table.setCurrentIndex(panel.model.index(0, 1))  # the pin label PWR_EX
    QTest.keyClick(table, Qt.Key.Key_Delete)
    QApplication.processEvents()
    assert "J1" in store.doc.connectors  # not Edit > Delete of the connector
    assert store.doc.signals("J1").get("1", "") == ""
    assert store.undo_stack.count() == 1


def test_the_inspector_pin_table_shows_the_role_hint(filled: MainWindow) -> None:
    """REQ-GUI-19 in the Inspector: an empty Role cell shows the role of the reviewed
    role_map, muted; Ctrl+C copies the value, Delete writes nothing."""
    window, store = filled, filled.store
    window.roles = {"PWR_*": "power"}
    store.select([conn_id("J1")])
    QApplication.processEvents()
    panel = window.inspector.pin_panel
    assert panel is not None
    m = panel.model
    role = 1 + [c.key for c in pin_table_columns()].index("role")
    cell = m.index(0, role)
    assert m.data(cell, Qt.ItemDataRole.DisplayRole) == "power? (proposed, not stated)"
    assert m.data(cell, Qt.ItemDataRole.EditRole) == ""
    assert m.data(cell, Qt.ItemDataRole.ForegroundRole) is not None
    assert m.data(m.index(1, role), Qt.ItemDataRole.DisplayRole) == ""
    table = panel.table
    table.setFocus()
    table.setCurrentIndex(cell)
    QGuiApplication.clipboard().setText("x")
    QTest.keySequence(table, QKeySequence.StandardKey.Copy)
    assert QGuiApplication.clipboard().text() == ""  # the value, never the hint
    QTest.keyClick(table, Qt.Key.Key_Delete)
    assert store.undo_stack.count() == 0  # the hint is no value: nothing to empty
    assert store.doc.meta.pin("J1", "1").role is None
    assert m.setData(cell, "power", Qt.ItemDataRole.EditRole)
    assert m.data(cell, Qt.ItemDataRole.ForegroundRole) is None
    store.undo_stack.undo()
    assert m.data(cell, Qt.ItemDataRole.DisplayRole) == "power? (proposed, not stated)"


def test_the_connector_notes_field(filled: MainWindow, tmp_path: Path) -> None:
    window, store = filled, filled.store
    store.select([conn_id("J1")])
    QApplication.processEvents()
    editor = window.inspector.editors["connector_notes"]
    assert editor.accessibleName() == S.CONNECTOR_NOTES
    assert window.inspector.set_value("connector_notes", "EXAMPLE note")
    assert store.doc.connectors["J1"]["notes"] == "EXAMPLE note"
    assert store.undo_stack.count() == 1
    QApplication.processEvents()
    assert editor.text() == "EXAMPLE note"  # type: ignore[union-attr]
    assert window.save_as(tmp_path / "notes.yml")
    assert _upstream(tmp_path / "notes.yml")["connectors"]["J1"]["notes"] == "EXAMPLE note"
    assert window.inspector.set_value("connector_notes", "")
    assert "notes" not in store.doc.connectors["J1"]


def test_the_pin_table_window_is_still_there(filled: MainWindow) -> None:
    filled.store.select([conn_id("J2")])
    QApplication.processEvents()
    button = filled.inspector.pin_button
    assert button is not None
    button.click()
    dialog = filled.dialogs["pin_table"]
    assert isinstance(dialog, PinTableDialog) and dialog.cid == "J2"
    assert dialog.model.headers == filled.inspector.pin_panel.model.headers  # type: ignore[union-attr]


# ---- File > Import ------------------------------------------------------------------------------


def _png() -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(kind + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", crc)

    head = struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", head) + chunk(b"IDAT", zlib.compress(b"\0\0\0\0"))


@pytest.fixture
def tool(tmp_path: Path) -> Path:
    root = tmp_path / "tool"
    shutil.copytree(TOOL, root)
    (root / "templates" / "resources").mkdir()
    (root / "templates" / "resources" / "EX-D9F.png").write_bytes(_png())
    return root


def test_the_import_menu(window: MainWindow) -> None:
    menu = window.import_menu
    assert [a.text() for a in menu.actions()] == [
        S.ACTIONS["import_tool"][0],
        S.ACTIONS["import_templates"][0],
    ]
    assert window.actions_["import"].menu() is menu


def test_a_tool_harness_opens_as_a_new_unsaved_harness(
    window: MainWindow, tool: Path, tmp_path: Path, boxes: Boxes
) -> None:
    harness = tool / "EXAMPLE_harness.yaml"
    assert tool_import_gui.import_harness(window, harness, [tool / "templates"])
    store = window.store
    assert isinstance(store.doc, ToolHarnessDoc)
    assert store.path is None and not store.is_saved
    assert store.undo_stack.count() == 1
    assert store.undo_stack.undoText() == S.UNDO_IMPORT_TOOL.format(name=harness.name)
    assert store.doc.meta.pin("uD9F [EX1; DEV-A]", "4").level == "RS422"
    # BOX:1 has 3 pin levels for 4 pins: asked first (AUD-52); the box answers "Leave out";
    # then the unit of the length 100.0 (R45), answered "Metres (m)"
    assert [b[0] for b in boxes] == [
        S.BY_POSITION_TITLE,
        S.LENGTH_UNIT_TITLE,
        S.IMPORT_NOTES_TITLE,
    ]
    assert store.doc.cables["EXAMPLE wire, 24 AWG, red"]["length_unit"] == "m"
    assert boxes[0][1] == (  # its name in the tool file, with the counts
        "BOX:1 (S) [EX-P7.1] has 4 pins, but its pinlevel list has 3 values. Which value "
        "belongs to which pin is not sure, so the list is left out."
    )
    assert all(r.level is None for r in store.doc.meta.pins.get("BOX_1 (S) [EX-P7_1]", {}).values())
    title, text, notes = boxes[2]  # the notes, in one box
    assert title == S.IMPORT_NOTES_TITLE and harness.name in text
    assert notes.startswith("• ") and "pinlevel" not in store.doc.to_yaml()
    # an edit keeps the document of the import, so the save copies the pictures
    store.apply("signal", lambda d: d.set_signal("D9M [EX2; DEV-B]", "1", "EX_SIG"))
    assert isinstance(store.doc, ToolHarnessDoc)
    out = tmp_path / "out" / "imported.yml"
    out.parent.mkdir()
    assert window.save_as(out)
    assert store.is_saved and store.path == out
    data = _upstream(out)
    assert "pinlevel" not in out.read_text(encoding="utf-8")
    assert data["connectors"]["D9M [EX2; DEV-B]"]["pinlabels"][0] == "EX_SIG"
    assert (out.parent / "resources" / "EX-D9F.png").is_file()  # the picture of the part
    store.undo_stack.undo()
    store.undo_stack.undo()
    assert store.is_empty  # the import is one undo step after an empty harness


def test_a_misaligned_pin_list_is_read_by_position_only_when_the_person_says_so(
    window: MainWindow, tool: Path, boxes: Boxes, monkeypatch: pytest.MonkeyPatch
) -> None:
    """AUD-52, decision D20: the GUI asks, naming the parts; the default leaves the list out."""
    asked: list[list[tuple[str, str, int, int]]] = []

    def ask(_window: object, misfits: list[tuple[str, str, int, int]]) -> bool:
        asked.append(list(misfits))
        return True

    monkeypatch.setattr(tool_import_gui, "ask_by_position", ask)
    harness = tool / "EXAMPLE_harness.yaml"
    assert tool_import_gui.import_harness(window, harness, [tool / "templates"], length_unit="mm")
    assert asked == [[("BOX:1 (S) [EX-P7.1]", "pinlevel", 3, 4)]]
    pins = window.store.doc.meta.pins["BOX_1 (S) [EX-P7_1]"]
    assert {p: r.level for p, r in pins.items()} == {"1": "5V", "2": "5V", "3": "GND"}
    assert window.store.undo_stack.count() == 1  # one import, one undo step
    assert [b[0] for b in boxes] == [S.IMPORT_NOTES_TITLE]
    assert "They are read in" in boxes[0][2]  # the note says how they were read


def test_the_by_position_question_defaults_to_leaving_the_lists_out(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[QMessageBox] = []

    def answer(box: QMessageBox) -> int:
        seen.append(box)
        return 0

    monkeypatch.setattr(QMessageBox, "exec", answer)
    lists = [("X1", "pinlevel", 3, 4), ("X1", "pinlevel", 3, 4), ("X2", "pinfunction", 5, 4)]
    assert not tool_import_gui.ask_by_position(window, lists)
    box = seen[0]
    assert box.windowTitle() == S.BY_POSITION_TITLE
    assert box.text() == S.BY_POSITION_TEXT.format(n=2)  # each list once
    assert box.informativeText() == (
        "• X1: pinlevel has 3 values for 4 pins\n• X2: pinfunction has 5 values for 4 pins\n\n"
        + S.BY_POSITION_MORE
    )
    assert box.defaultButton().text() == S.LEAVE_OUT
    assert {b.text() for b in box.buttons()} == {S.READ_BY_POSITION, S.LEAVE_OUT}

    def read(box: QMessageBox) -> int:
        seen.append(box)
        next(b for b in box.buttons() if b.text() == S.READ_BY_POSITION).click()
        return 0

    monkeypatch.setattr(QMessageBox, "exec", read)
    assert tool_import_gui.ask_by_position(window, [("X1", "pinlevel", 3, 4)])
    assert seen[-1].text() == (
        "X1 has 4 pins, but its pinlevel list has 3 values. Which value belongs to which pin "
        "is not sure, so the list is left out."
    )
    assert seen[-1].informativeText() == S.BY_POSITION_MORE


def test_an_import_that_fails_changes_nothing(filled: MainWindow, tool: Path, boxes: Boxes) -> None:
    filled.store.undo_stack.setClean()
    before = filled.store.doc.to_yaml()
    assert not tool_import_gui.import_harness(filled, tool / "EXAMPLE_harness.yaml", [])
    assert [b[0] for b in boxes] == [S.TEMPLATES_MISSING_TITLE]  # closed without a button
    assert "• example_d9_female" in boxes[0][2]  # the template that is not found
    assert filled.store.doc.to_yaml() == before
    assert filled.statusBar().currentMessage() == S.IMPORT_NEEDS_TEMPLATES.format(
        name="EXAMPLE_harness.yaml"
    )


def test_the_import_asks_for_the_files_and_about_unsaved_work(
    filled: MainWindow, tool: Path, boxes: Boxes, monkeypatch: pytest.MonkeyPatch
) -> None:
    filled.store.apply("signal", lambda d: d.set_signal("J2", "1", "EX_UNSAVED"))
    asked: list[str] = []

    def files(_parent: object, title: str, *_a: object) -> tuple[list[str], str]:
        asked.append(title)
        if title == S.IMPORT_TOOL_TITLE:  # the harness file (the dialog takes several)
            return [str(tool / "EXAMPLE_harness.yaml")], ""
        return [str(f) for f in sorted((tool / "templates").glob("*.yaml"))], ""

    monkeypatch.setattr(QFileDialog, "getOpenFileNames", files)
    filled.ask_unsaved = lambda: "cancel"  # type: ignore[method-assign]
    assert not tool_import_gui.import_harness(filled)  # unsaved work, the person cancels
    assert not boxes and asked == [S.IMPORT_TOOL_TITLE]  # asked after the file is chosen
    asked.clear()
    filled.ask_unsaved = lambda: "discard"  # type: ignore[method-assign]
    assert tool_import_gui.import_harness(filled)
    # the templates folder next to the harness is found: no question about it
    assert asked == [S.IMPORT_TOOL_TITLE]
    assert "uD9F [EX1; DEV-A]" in filled.store.doc.connectors
    notes = boxes[-1]
    assert notes[0] == S.IMPORT_NOTES_TITLE
    assert notes[2].startswith(
        "• The parts come from the templates files templates/EXAMPLE_cables.yaml, "
        "templates/EXAMPLE_connectors.yaml of your WireViz tool."
    )


AIT = TOOL / "ait"  # copies of the files of an AIT engineer (tests/test_ait_files.py)


def _click(
    monkeypatch: pytest.MonkeyPatch, label: str | None, shown: list[tuple[str, str]]
) -> None:
    """Each message box records its title and text and is answered with the button `label`
    (None: closed without a button)."""

    def answer(box: QMessageBox) -> int:
        shown.append((box.windowTitle(), box.text()))
        for b in box.buttons():
            if b.text() == label:
                b.click()
        return 0

    monkeypatch.setattr(QMessageBox, "exec", answer)


def test_file_open_of_a_tool_harness_imports_it_at_once(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Before: "Import this harness?" with a wall of text, then a file dialog for a templates
    file that the person may not have, and a dead end without it."""
    shutil.copytree(AIT, tmp_path / "ait")
    harness = tmp_path / "ait" / "EXAMPLE_TH1-VRW_StandAlone.yaml"
    templates = tmp_path / "ait" / "templates" / "EXAMPLE_parts.yaml"
    shown: list[tuple[str, str]] = []

    def files(*_a: object) -> tuple[list[str], str]:
        raise AssertionError("the templates file next to the harness is found")

    monkeypatch.setattr(QFileDialog, "getOpenFileNames", files)
    _click(monkeypatch, None, shown)
    assert window.open_file(harness)
    assert [t for t, _ in shown] == [S.IMPORT_NOTES_TITLE]  # no question first
    store = window.store
    assert store.path is None and not store.is_saved
    assert "uD25F [TH1; VRW-D-6]" in store.doc.connectors
    assert store.doc.connectors["uD25F [TH1; VRW-D-6]"]["type"] == "EXAMPLE Micro-D 25 receptacle"
    assert harness.read_bytes() == (AIT / harness.name).read_bytes()  # the file is not changed
    # Save As offers <name>.yml next to the harness file
    offered: list[str] = []

    def save_name(_parent: object, _title: str, start: str, *_a: object) -> tuple[str, str]:
        offered.append(start)
        return "", ""

    monkeypatch.setattr(QFileDialog, "getSaveFileName", save_name)
    assert not window.save_as()
    assert offered == [str(harness.with_suffix(".yml"))]
    # a harness in another folder: the templates file of the last import is used
    store.undo_stack.setClean()
    window.ask_unsaved = lambda: "discard"  # type: ignore[method-assign]
    alone = tmp_path / "alone" / "EXAMPLE_HTV32-inside.yaml"
    alone.parent.mkdir()
    shutil.copy(AIT / alone.name, alone)
    shown.clear()
    assert window.open_file(alone)
    assert [t for t, _ in shown] == [S.IMPORT_NOTES_TITLE]
    assert tool_import_gui.remembered_templates() == [str(templates)]


def test_without_its_templates_file_a_tool_harness_still_opens(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """No dead end: the person can choose the file, open without it, or cancel."""
    alone = tmp_path / "EXAMPLE_HTV32-inside.yaml"
    shutil.copy(AIT / alone.name, alone)
    shown: list[tuple[str, str]] = []
    seen: list[QMessageBox] = []

    def answer(label: str | None) -> None:
        def exec_(box: QMessageBox) -> int:
            seen.append(box)
            shown.append((box.windowTitle(), box.text()))
            for b in box.buttons():
                if b.text() == label:
                    b.click()
            return 0

        monkeypatch.setattr(QMessageBox, "exec", exec_)

    # Cancel: nothing opens, the status bar says so
    answer(None)
    assert not window.open_file(alone)
    assert window.store.is_empty
    box = seen[0]
    assert box.windowTitle() == S.TEMPLATES_MISSING_TITLE
    assert box.text() == S.TEMPLATES_MISSING_TEXT.format(name=alone.name, n=3)
    assert "• amphenol_865609PLTXLF_24_28" in box.informativeText()
    assert box.defaultButton().text() == S.CHOOSE_TEMPLATES
    assert {b.text() for b in box.buttons()} >= {S.CHOOSE_TEMPLATES, S.OPEN_WITHOUT_TEMPLATES}
    assert window.statusBar().currentMessage() == S.IMPORT_NEEDS_TEMPLATES.format(name=alone.name)
    # Open without it: the parts have the pins their wires use and a note on the drawing
    shown.clear()
    answer(S.OPEN_WITHOUT_TEMPLATES)
    assert window.open_file(alone)
    assert [t for t, _ in shown] == [S.TEMPLATES_MISSING_TITLE, S.IMPORT_NOTES_TITLE]
    doc = window.store.doc
    assert doc.connectors["Dsub9_1"]["pins"] == [1, 2, 3, 4]
    assert doc.connectors["Dsub9_1"]["notes"] == "Template amphenol_865609PLTXLF_24_28 not found"
    assert "the template is not found" in seen[-1].informativeText().splitlines()[0]
    # Choose file…: a file dialog; Cancel there comes back to the question
    window.store.undo_stack.setClean()
    window.ask_unsaved = lambda: "discard"  # type: ignore[method-assign]
    answers = iter([[], [str(AIT / "templates" / "EXAMPLE_parts.yaml")]])
    monkeypatch.setattr(QFileDialog, "getOpenFileNames", lambda *_a: (next(answers), ""))
    shown.clear()
    answer(S.CHOOSE_TEMPLATES)
    assert window.open_file(alone)
    assert [t for t, _ in shown] == [
        S.TEMPLATES_MISSING_TITLE,
        S.TEMPLATES_MISSING_TITLE,
        S.IMPORT_NOTES_TITLE,
    ]
    assert "notes" not in window.store.doc.connectors["Dsub9_1"]


def test_a_tool_harness_without_templates_asks_for_no_templates_file(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    shown: list[tuple[str, str]] = []
    _click(monkeypatch, None, shown)

    def files(*_a: object) -> tuple[list[str], str]:
        raise AssertionError("no templates file is needed")

    monkeypatch.setattr(QFileDialog, "getOpenFileNames", files)
    harness = AIT / "EXAMPLE_SAT_RW-D01-P02-H101.yaml"
    assert not window.open_file(harness)
    # VRWD6 [J1] has 24 levels for 25 pins: the question names it with the counts
    assert shown[0] == (
        S.BY_POSITION_TITLE,
        S.BY_POSITION_TEXT_ONE.format(part="VRWD6 [J1]", key="pinlevel", values=24, pins=25),
    )
    # then the unit of its lengths 100.0 (R45): closed without a button, nothing opens
    assert [t for t, _ in shown] == [S.BY_POSITION_TITLE, S.LENGTH_UNIT_TITLE]
    assert window.store.is_empty
    assert window.statusBar().currentMessage() == S.IMPORT_LENGTH_CANCELLED.format(
        name=harness.name
    )
    shown.clear()
    _click(monkeypatch, S.LENGTH_IN_MM, shown)
    assert window.open_file(harness)
    assert [t for t, _ in shown] == [
        S.BY_POSITION_TITLE,
        S.LENGTH_UNIT_TITLE,
        S.IMPORT_NOTES_TITLE,
    ]
    assert "BB-OSE (S) [AVI-D02(S)]" in window.store.doc.connectors
    cable = window.store.doc.cables["Shielded and twisted 2 wire"]
    assert (cable["length"], cable["length_unit"]) == (100, "mm")


def test_a_templates_file_without_the_template_asks_again(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    wrong = tmp_path / "other.yaml"
    wrong.write_text("connectors:\n  - &example_other {pincount: 1}\n", encoding="utf-8")
    harness = tmp_path / "in" / "EXAMPLE_HTV32-inside.yaml"  # no templates file next to it
    harness.parent.mkdir()
    shutil.copy(AIT / harness.name, harness)
    answers = iter([[str(wrong)], [str(AIT / "templates" / "EXAMPLE_parts.yaml")]])
    monkeypatch.setattr(QFileDialog, "getOpenFileNames", lambda *_a: (next(answers), ""))
    shown: list[tuple[str, str]] = []
    _click(monkeypatch, S.CHOOSE_TEMPLATES, shown)
    assert tool_import_gui.import_harness(window, harness)
    assert shown[0] == (
        S.TEMPLATES_MISSING_TITLE,
        S.TEMPLATES_MISSING_TEXT.format(name=harness.name, n=3),
    )
    assert shown[1] == (S.TEMPLATES_MISSING_TITLE, S.TEMPLATES_WRONG_TEXT.format(name=harness.name))
    assert "Tvac-inside" in window.store.doc.connectors
    # Cancel on the box: nothing is imported
    window.store.undo_stack.setClean()
    window.ask_unsaved = lambda: "discard"  # type: ignore[method-assign]
    before = window.store.doc.to_yaml()
    _click(monkeypatch, None, shown)
    assert not tool_import_gui.import_harness(window, harness, [wrong])
    assert window.store.doc.to_yaml() == before


def test_the_templates_go_into_the_library(
    window: MainWindow, tool: Path, tmp_path: Path, boxes: Boxes
) -> None:
    lib = tmp_path / "lib"
    written = tool_import_gui.import_templates(window, tool / "templates", lib)
    assert written and all(f.is_file() for f in written)
    assert boxes[-1][0] == S.IMPORT_TEMPLATES_TITLE
    assert S.IMPORT_TEMPLATES_WROTE.format(n=len(written), folder=lib) == boxes[-1][1]
    assert written[0].name in boxes[-1][2]  # the files written are listed
    for f in written:
        if f.suffix == ".yml":
            _upstream(f)
    # the entries are there now: the person is asked; Cancel writes nothing
    stamp = {f: f.stat().st_mtime_ns for f in written}
    assert tool_import_gui.import_templates(window, tool / "templates", lib) is None
    assert boxes[-2][0] == S.IMPORT_TEMPLATES_REPLACE_TITLE
    assert boxes[-1][0] == S.IMPORT_FAILED_TITLE
    assert {f: f.stat().st_mtime_ns for f in written} == stamp
    # Replace writes again what differs (a file that is the same is not written)
    changed = next(f for f in written if f.suffix == ".yml")
    changed.write_text(changed.read_text(encoding="utf-8") + "# EXAMPLE change\n", "utf-8")
    answer = QMessageBox.exec
    answer.replace = True  # type: ignore[attr-defined]
    again = tool_import_gui.import_templates(window, tool / "templates", lib)
    assert again == [changed]
    assert "# EXAMPLE change" not in changed.read_text(encoding="utf-8")
    assert boxes[-1][:2] == (
        S.IMPORT_TEMPLATES_TITLE,
        S.IMPORT_TEMPLATES_WROTE.format(n=1, folder=lib),
    )


def test_the_templates_import_asks_about_a_misaligned_list_before_it_writes(
    window: MainWindow, tool: Path, tmp_path: Path, boxes: Boxes, monkeypatch: pytest.MonkeyPatch
) -> None:
    """AUD-52: the question comes before anything is written; the answer goes to the import."""
    templates = tmp_path / "templates"
    shutil.copytree(tool / "templates", templates)
    part = templates / "EXAMPLE_connectors.yaml"
    text = part.read_text(encoding="utf-8")
    assert "pinlevel: [GND, 3V3, 3V3]" in text
    part.write_text(text.replace("pinlevel: [GND, 3V3, 3V3]", "pinlevel: [GND, 3V3]"), "utf-8")
    lib = tmp_path / "lib"
    answers: list[bool] = [False, True]
    asked: list[list[str]] = []

    def ask(_window: object, parts: list[str]) -> bool:
        asked.append(list(parts))
        assert not lib.exists() or not any(lib.rglob("*.yml"))  # nothing written yet
        return answers.pop(0)

    monkeypatch.setattr(tool_import_gui, "ask_by_position", ask)
    written = tool_import_gui.import_templates(window, templates, lib)
    assert written and len(asked) == 1 and len(asked[0]) == 1
    sensor = next(f for f in written if f.suffix == ".yml" and "sensor" in f.name.lower())
    assert "3V3" not in sensor.with_suffix(".meta.yaml").read_text(encoding="utf-8")
    shutil.rmtree(lib)
    written = tool_import_gui.import_templates(window, templates, lib)
    assert written and len(asked) == 2
    sensor = next(f for f in written if f.suffix == ".yml" and "sensor" in f.name.lower())
    assert "3V3" in sensor.with_suffix(".meta.yaml").read_text(encoding="utf-8")


def test_the_templates_import_asks_for_two_folders(
    window: MainWindow, tool: Path, tmp_path: Path, boxes: Boxes, monkeypatch: pytest.MonkeyPatch
) -> None:
    answers = iter([str(tool / "templates"), str(tmp_path / "lib")])
    asked: list[str] = []

    def folder(_parent: object, title: str, *_a: object) -> str:
        asked.append(title)
        return next(answers)

    monkeypatch.setattr(QFileDialog, "getExistingDirectory", folder)
    assert tool_import_gui.import_templates(window)
    assert asked == [S.IMPORT_TEMPLATES_SOURCE, S.IMPORT_LIBRARY_FOLDER]
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *_a: "")
    assert tool_import_gui.import_templates(window) is None  # Cancel: nothing


def test_view_of_the_imported_harness_has_a_pin_matrix(window: MainWindow, tool: Path) -> None:
    doc, _notes = import_tool_harness(tool / "EXAMPLE_harness.yaml", [tool / "templates"])
    window.open_new_document(doc, "import")
    window.tabs.setCurrentWidget(window.pin_matrix)
    QApplication.processEvents()
    assert window.pin_matrix.problem == ""
    assert window.pin_matrix.model.matrix == pin_matrix(
        view_of(without_pictures(doc.data), doc.meta)
    )
    assert any(r.wire is not None for r in window.pin_matrix.model.matrix.rows)
