# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Pins of a device on the System tab (roadmap R155): **Pins of OBC…** in the menu of a block,
in Diagram > Port and as a button of the side panel opens one window with every pin of each
connector of the device and where it goes over all harnesses of the folder. The filter narrows the
rows; Up and Down say the chosen row with its place; Enter or a double click opens the harness on
the Harness tab with the wire selected and the window stays; a free pin says that there is
nothing to open. **Edit > Go to…** finds a device pin (`OBC J4 3`) and opens the same row. The
list has a name and each row reads as one sentence. All values are EXAMPLE data."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from hds.blocks import FILE_NAME, load_blocks
from hds.device_pins import read_project_pins
from hds.gui import a11y, device_pins_window
from hds.gui import strings as S
from hds.gui.block_editor import BlockEditor
from hds.gui.device_pins_window import DevicePinsWindow
from hds.gui.go_to import PIN, go_to_matches, project_targets
from hds.gui.main_window import MainWindow

FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def fs(tmp_path: Path) -> Path:
    folder = tmp_path / "fs"
    shutil.copytree(FLATSAT, folder)
    return folder


def _files(folder: Path) -> dict[str, bytes]:
    return {
        p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()
    }


def _open(folder: Path, qtbot: Any) -> BlockEditor:
    editor = BlockEditor(folder, lock_files=False)
    qtbot.addWidget(editor)
    editor.load()
    editor.resize(1400, 900)
    editor.show()
    QApplication.processEvents()
    return editor


def _select(editor: BlockEditor, key: str) -> None:
    editor.canvas.select([])
    QApplication.processEvents()
    editor.canvas.select([key])
    QApplication.processEvents()


def _said(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    said: list[str] = []
    monkeypatch.setattr(device_pins_window, "announce", lambda _w, text: said.append(text))
    monkeypatch.setattr(a11y, "announce", lambda _w, text: said.append(text))  # TypedCount
    return said


def test_pins_of_a_block_is_in_its_menu_the_port_menu_and_the_side_panel(
    fs: Path, qtbot: Any
) -> None:
    editor = _open(fs, qtbot)
    act = editor.actions_["device_pins"]
    assert not act.isEnabled() and act.text() == S.BLK_ACTIONS["device_pins"][0]
    _select(editor, "block:OBC")
    assert act.isEnabled() and act.text() == "Pins of OBC…"
    assert act in editor.canvas.block_actions
    assert act in editor.port_menu.actions()
    p = editor.properties
    assert p.block_form.isRowVisible(p.block_pins) and p.block_pins.text() == "Pins of OBC…"
    p.block_pins.click()
    win = editor.pins_window
    assert isinstance(win, DevicePinsWindow) and win.isVisible()
    assert win.windowTitle() == "Pins of OBC"
    assert win.head.text() == "OBC: 6 connectors, 66 pins: 33 wired, 33 free."
    _select(editor, "link:IF-1")
    assert not act.isEnabled()


def test_the_window_lists_every_pin_and_reads_each_row_as_one_sentence(
    fs: Path, qtbot: Any
) -> None:
    editor = _open(fs, qtbot)
    win = editor.show_device_pins("PCDU")
    assert win is not None
    rows = win.rows_shown()
    assert rows == read_project_pins(fs).of("PCDU")
    assert win.list.accessibleName() == S.DEVPINS_TABLE.format(device="PCDU")
    assert win.text.accessibleName() == S.DEVPINS_FILTER.format(device="PCDU")
    item = win.list.topLevelItem(0)
    assert item is not None
    assert item.data(0, Qt.ItemDataRole.AccessibleTextRole) == rows[0].sentence()
    assert [item.text(c) for c in range(win.list.columnCount())] == list(rows[0].cells())
    assert tuple(win.list.headerItem().text(c) for c in range(7)) == S.DEVPINS_COLUMNS


def test_the_filter_narrows_the_rows_and_says_how_many(
    fs: Path, qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    said = _said(monkeypatch)
    editor = _open(fs, qtbot)
    win = editor.show_device_pins("OBC")
    assert win is not None
    win.text.setText("strobe J4")  # the words in any order and case
    win.count_said.flush()  # said once typing pauses (R-A11Y-96)
    shown = win.rows_shown()
    assert shown and all(r.box_connector == "J4" for r in shown)
    assert said[-1] == S.N_FOUND.format(n=len(shown))
    win.text.setText("nothing-like-this")
    assert win.rows_shown() == [] and win.note.text() == S.DEVPINS_NONE
    assert not win.open_button.isEnabled()


def test_up_and_down_in_the_filter_say_the_row_with_its_place(
    fs: Path, qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    said = _said(monkeypatch)
    editor = _open(fs, qtbot)
    win = editor.show_device_pins("SCOE")
    assert win is not None
    win.text.setFocus()
    n = len(win.rows_shown())
    qtbot.keyClick(win.text, Qt.Key.Key_Down)
    second = win.rows_shown()[1]
    assert win.current_row() == second
    assert said[-1] == S.ROW_OF.format(text=second.sentence(), row=2, n=n)
    qtbot.keyClick(win.text, Qt.Key.Key_Up)
    assert said[-1].startswith("J1 pin 1, UMB_TM_IN+: W204.yml SCOE_J1 (Bench)")


def test_enter_opens_the_harness_with_the_wire_selected_and_the_window_stays(
    window: MainWindow, fs: Path, qtbot: Any
) -> None:
    assert window.open_project(fs)
    editor = window.system.editor
    assert editor is not None
    before = _files(fs)
    win = editor.show_device_pins("OBC", ("J1", "3"))
    assert win is not None and win.current_row() is not None
    win.text.setFocus()
    qtbot.keyClick(win.text, Qt.Key.Key_Return)
    QApplication.processEvents()
    assert window.store.path == fs / "W101.yml"
    assert window.store.selection == ["wire:W1:2"]
    assert window.tabs.currentWidget() is window.harness_page
    assert win.isVisible()  # for the next pin
    assert win.note.text() == "Opening W101.yml at J1 3 of OBC."
    assert _files(fs) == before  # the window changes no file


def test_a_free_pin_says_there_is_nothing_to_open(
    fs: Path, qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    said = _said(monkeypatch)
    editor = _open(fs, qtbot)
    asked: list[object] = []
    editor.show_in_harness_requested.connect(lambda p, i: asked.append((p, i)))
    win = editor.show_device_pins("OBC", ("J1", "2"))
    assert win is not None
    row = win.current_row()
    assert row is not None and (row.pin, row.wired) == ("2", False)
    assert not win.open_button.isEnabled()
    assert not win.open_current()
    text = S.DEVPINS_NO_HARNESS.format(place="J1 2", device="OBC")
    assert win.note.text() == text and said[-1] == text and asked == []


def test_the_window_reads_a_saved_harness_again(fs: Path, qtbot: Any) -> None:
    editor = _open(fs, qtbot)
    win = editor.show_device_pins("OBC", ("J4", "3"))
    assert win is not None
    row = win.current_row()
    assert row is not None and row.harness == "W107.yml"
    for name in ("W107.yml", "W107.meta.yaml"):
        (fs / name).unlink()
    editor.show_device_pins("OBC")
    row = win.current_row()
    assert row is not None and (row.box_connector, row.pin, row.wired) == ("J4", "3", False)


def test_a_harness_that_cannot_be_read_stops_the_list(fs: Path, qtbot: Any) -> None:
    """A list without that harness could call a pin free that it uses: none is shown."""
    editor = _open(fs, qtbot)
    (fs / "W107.yml").write_text("connectors: [\n", encoding="utf-8")
    win = editor.show_device_pins("OBC")
    assert win is not None
    assert win.rows_shown() == []
    assert win.head.text().startswith("The pins cannot be traced: a harness of the folder")


def test_no_block_selected_says_what_to_select(fs: Path, qtbot: Any) -> None:
    editor = _open(fs, qtbot)
    said: list[str] = []
    editor.message.connect(said.append)
    assert editor.show_device_pins() is None
    assert said == [S.DEVPINS_SELECT_BLOCK]


def test_go_to_finds_a_device_pin_and_opens_its_row(window: MainWindow, fs: Path) -> None:
    assert window.open_project(fs)
    window.tabs.setCurrentWidget(window.system)
    folder, targets = window.go_to_index()
    assert folder == fs.resolve()
    found = go_to_matches(targets, "OBC J4 3")
    first = found[0]
    assert first.kind == PIN and first.name == "OBC J4 3"
    assert first.text == "Pin J4 3 of OBC (INNER_SHIELD):  W107.yml OBC_J4 (Flatsat)"
    assert first.where == "W107.yml"
    assert not [t for t in go_to_matches(targets, "") if t.kind == PIN]  # once a word is typed
    free = next(t for t in targets if t.kind == PIN and t.name == "OBC J1 2")
    assert free.text.endswith(S.GO_TO_PIN_FREE) and free.where == S.GO_TO_PIN_LIBRARY
    assert window.go_to_target(folder, first)
    editor = window.system.editor
    assert editor is not None and editor.pins_window is not None
    row = editor.pins_window.current_row()
    assert row is not None and (row.device, row.box_connector, row.pin) == ("OBC", "J4", "3")
    assert window.tabs.currentWidget() is window.system
    assert editor.canvas.selected == ["block:OBC"]


def test_go_to_without_a_block_diagram_opens_the_harness_of_the_pin(
    window: MainWindow, fs: Path
) -> None:
    (fs / FILE_NAME).unlink()
    assert window.open_file(fs / "W101.yml")
    folder, targets = window.go_to_index()
    pin = next(t for t in targets if t.kind == PIN and t.name == "OBC J4 3")
    assert window.go_to_target(folder, pin)
    assert window.store.path == fs / "W107.yml"
    assert set(window.store.selection) == set(pin.items)


def test_go_to_lists_no_pins_while_a_harness_cannot_be_read(window: MainWindow, fs: Path) -> None:
    diagram = load_blocks(fs / FILE_NAME)
    targets = project_targets(fs, diagram, None, None, None, read_project_pins(fs))
    assert [t for t in targets if t.kind == PIN]
    assert not [t for t in project_targets(fs, diagram) if t.kind == PIN]
    assert window.open_file(fs / "W101.yml")  # Go to reads the folder itself (no System tab)
    assert window.project_pins(fs.resolve()) is not None
    (fs / "W107.yml").write_text("connectors: [\n", encoding="utf-8")
    assert window.project_pins(fs.resolve()) is None
    _, rows = window.go_to_index()
    assert rows and not [t for t in rows if t.kind == PIN]  # the rest is still listed
