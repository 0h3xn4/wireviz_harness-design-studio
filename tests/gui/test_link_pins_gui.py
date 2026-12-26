# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Pins of a link on the System tab (roadmap R202): **Pins of IF-5…** in the menu of a link, in
Diagram > Link, as a button of the side panel and as a row of **Edit > Go to…** opens one window
with the pins of the link as its harnesses build it, one section per model. The headings name the
two blocks; the filter narrows the rows; Up and Down say the chosen row with its place; Enter
opens the harness with the wire selected and the window stays; Export… writes the rows shown.
The list has a name and each row reads as one sentence. All values are EXAMPLE data."""

from __future__ import annotations

import csv
import re
import shutil
from pathlib import Path
from typing import Any

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from hds.gui import a11y, link_pins_window
from hds.gui import strings as S
from hds.gui.block_editor import BlockEditor
from hds.gui.go_to import LINK, LINK_PINS, go_to_matches
from hds.gui.link_pins_window import LinkPinsWindow
from hds.gui.main_window import MainWindow
from hds.link_pins import EXPORT_COLUMNS, MISSING, read_link_pins

FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"
W103_WIRES = "- - PCDU_J4: [1, 3]\n  - W1: [1, 2]\n  - CAMERA_J1: [1, 3]"


@pytest.fixture
def fs(tmp_path: Path) -> Path:
    folder = tmp_path / "fs"
    shutil.copytree(FLATSAT, folder)
    return folder


def _em_fm(folder: Path) -> Path:
    """PCDU and CAMERA as EM and FM units: W103 builds IF-5 for EM, W113 for FM without RTN."""
    b = folder / "system.blocks.yaml"
    text = b.read_text(encoding="utf-8")
    for name in ("PCDU", "CAMERA"):
        text = re.sub(
            rf"(  {name}: \{{type: \w+, )models: \[Flatsat\]", r"\1models: [EM, FM]", text
        )
    b.write_text(text, encoding="utf-8")
    meta = folder / "W103.meta.yaml"
    meta.write_text(meta.read_text(encoding="utf-8").replace("kind: Flatsat", "kind: EM"), "utf-8")
    yml = (folder / "W103.yml").read_text(encoding="utf-8")
    yml = yml.replace(W103_WIRES, "- - PCDU_J4: [1]\n  - W1: [1]\n  - CAMERA_J1: [1]")
    (folder / "W113.yml").write_text(yml.replace("W103", "W113"), encoding="utf-8")
    fm = meta.read_text(encoding="utf-8").replace("kind: EM", "kind: FM").replace("W103", "W113")
    (folder / "W113.meta.yaml").write_text(fm, encoding="utf-8")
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
    monkeypatch.setattr(link_pins_window, "announce", lambda _w, text: said.append(text))
    monkeypatch.setattr(a11y, "announce", lambda _w, text: said.append(text))  # TypedCount
    return said


def test_pins_of_a_link_is_in_its_menu_the_link_menu_and_the_side_panel(
    fs: Path, qtbot: Any
) -> None:
    editor = _open(fs, qtbot)
    act = editor.actions_["link_pins"]
    assert not act.isEnabled() and act.text() == S.BLK_ACTIONS["link_pins"][0]
    _select(editor, "interface:IF-5")
    assert act.isEnabled() and act.text() == "Pins of IF-5…"
    assert act in editor.canvas.link_actions
    assert act in editor.link_menu.actions()
    p = editor.properties
    assert p.if_pins.text() == "Pins of IF-5…" and p.if_pins.accessibleName() == "Pins of IF-5"
    p.if_pins.click()
    win = editor.link_window
    assert isinstance(win, LinkPinsWindow) and win.isVisible()
    assert win.windowTitle() == "Pins of IF-5"
    assert win.head.text() == read_link_pins(fs, "IF-5").summary()
    _select(editor, "block:OBC")
    assert not act.isEnabled()


def test_the_window_names_both_blocks_and_reads_each_row_as_one_sentence(
    fs: Path, qtbot: Any
) -> None:
    editor = _open(fs, qtbot)
    win = editor.show_link_pins("IF-8")
    assert win is not None
    pins = read_link_pins(fs, "IF-8")
    assert list(win.rows_shown()) == list(pins.rows)
    headings = [win.list.headerItem().text(c) for c in range(win.list.columnCount())]
    assert headings[:2] == ["OBC connector", "OBC pin"]
    assert headings[4:6] == ["TRX connector", "TRX pin"]
    assert win.list.accessibleName() == S.LINKPINS_TABLE.format(iid="IF-8")
    assert win.text.accessibleName() == S.LINKPINS_FILTER.format(iid="IF-8")
    section = win.list.topLevelItem(0)
    assert section is not None and section.text(0).startswith("Flatsat: 5 pin pairs")
    item = section.child(0)
    assert item.data(0, Qt.ItemDataRole.AccessibleTextRole) == (
        "OBC J3 pin 1 to TRX J2 pin 3, TC_TX+ / TC_RX+, TX+: W105.yml (Flatsat), wire C1:1."
    )
    assert win.current_row() == pins.rows[0]  # a row, never the line of the model


def test_each_model_is_a_section_with_its_missing_line(fs: Path, qtbot: Any) -> None:
    editor = _open(_em_fm(fs), qtbot)
    win = editor.show_link_pins("IF-5")
    assert win is not None
    sections = [win.list.topLevelItem(i) for i in range(win.list.topLevelItemCount())]
    assert [s.text(0).split(":")[0] for s in sections if s is not None] == ["FM", "EM"]
    missing = [r for r in win.rows_shown() if r.state == MISSING]
    assert [(r.model, r.line) for r in missing] == [("FM", "RTN")]
    assert "missing RTN" in win.head.text()


def test_the_filter_narrows_the_rows_and_says_how_many(
    fs: Path, qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    said = _said(monkeypatch)
    editor = _open(fs, qtbot)
    win = editor.show_link_pins("IF-8")
    assert win is not None
    win.text.setText("tm_rx+")
    win.count_said.flush()  # said once typing pauses (R-A11Y-96)
    shown = win.rows_shown()
    assert [r.line for r in shown] == ["RX+"]
    assert said[-1] == S.N_FOUND.format(n=1)
    win.text.setText("nothing-like-this")
    assert win.rows_shown() == [] and win.note.text() == S.LINKPINS_NONE
    assert not win.open_button.isEnabled() and not win.export_button.isEnabled()


def test_up_and_down_in_the_filter_say_the_row_with_its_place(
    fs: Path, qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    said = _said(monkeypatch)
    editor = _open(fs, qtbot)
    win = editor.show_link_pins("IF-6")
    assert win is not None
    win.text.setFocus()
    rows = win.rows_shown()
    qtbot.keyClick(win.text, Qt.Key.Key_Down)
    assert win.current_row() == rows[1]
    text = rows[1].sentence(win.pins.interface) if win.pins else ""
    assert said[-1] == S.ROW_OF.format(text=text, row=2, n=len(rows))
    qtbot.keyClick(win.text, Qt.Key.Key_Up)
    assert said[-1].startswith("OBC J2 pin 2 to PCDU J5 pin 2, CAN_L, CAN_L: W104.yml")


def test_enter_opens_the_harness_with_the_wire_selected_and_the_window_stays(
    window: MainWindow, fs: Path, qtbot: Any
) -> None:
    assert window.open_project(fs)
    editor = window.system.editor
    assert editor is not None
    before = _files(fs)
    win = editor.show_link_pins("IF-5")
    assert win is not None
    win.text.setText("RTN")
    win.text.setFocus()
    qtbot.keyClick(win.text, Qt.Key.Key_Return)
    QApplication.processEvents()
    assert window.store.path == fs / "W103.yml"
    assert window.store.selection == ["wire:W1:2"]
    assert window.tabs.currentWidget() is window.harness_page
    assert win.isVisible()
    assert win.note.text() == "Opening W103.yml for IF-5 (Flatsat)."
    assert _files(fs) == before  # the window changes no file


def test_a_model_without_a_harness_says_there_is_nothing_to_open(
    fs: Path, qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    said = _said(monkeypatch)
    for name in ("W113.yml", "W113.meta.yaml"):
        (_em_fm(fs) / name).unlink()
    editor = _open(fs, qtbot)
    win = editor.show_link_pins("IF-5")
    assert win is not None
    win.text.setText("open")
    row = win.current_row()
    assert row is not None and (row.model, row.state) == ("FM", "open")
    assert not win.open_button.isEnabled() and not win.open_current()
    text = S.LINKPINS_NO_HARNESS.format(iid="IF-5", model="FM")
    assert win.note.text() == text and said[-1] == text


def test_export_writes_the_rows_shown_and_names_the_filter(
    fs: Path, qtbot: Any, tmp_path: Path
) -> None:
    editor = _open(fs, qtbot)
    win = editor.show_link_pins("IF-8")
    assert win is not None
    win.text.setText("GND")
    written = win.export(tmp_path / "IF-8-GND-pins.csv")
    assert written is not None
    rows = list(csv.reader(written.open(encoding="utf-8")))
    assert tuple(rows[0]) == EXPORT_COLUMNS and len(rows) == 2 and rows[1][5] == "GND"
    assert win.note.text().startswith("Wrote IF-8-GND-pins.csv: Pins of IF-8")
    assert '1 of 5 rows, only those with "GND"' in win.note.text()


def test_the_window_follows_a_saved_harness(fs: Path, qtbot: Any) -> None:
    editor = _open(fs, qtbot)
    win = editor.show_link_pins("IF-5")
    assert win is not None and len(win.rows_shown()) == 2
    yml = fs / "W103.yml"
    text = yml.read_text(encoding="utf-8").replace(
        W103_WIRES, "- - PCDU_J4: [1]\n  - W1: [1]\n  - CAMERA_J1: [1]"
    )
    yml.write_text(text, encoding="utf-8")
    assert win.follow()
    assert [r.state for r in win.rows_shown()] == ["", MISSING]
    assert not win.follow()  # nothing changed since


def test_a_harness_that_cannot_be_read_stops_the_list(fs: Path, qtbot: Any) -> None:
    editor = _open(fs, qtbot)
    (fs / "W107.yml").write_text("connectors: [\n", encoding="utf-8")
    win = editor.show_link_pins("IF-5")
    assert win is not None
    assert win.rows_shown() == []
    assert win.head.text().startswith("The pins of IF-5 cannot be listed: a harness")


def test_no_link_selected_says_what_to_select(fs: Path, qtbot: Any) -> None:
    editor = _open(fs, qtbot)
    said: list[str] = []
    editor.message.connect(said.append)
    assert editor.show_link_pins() is None
    assert said == [S.LINKPINS_SELECT_LINK]


def test_go_to_finds_the_pins_of_a_link_and_opens_them(window: MainWindow, fs: Path) -> None:
    assert window.open_project(fs)
    window.tabs.setCurrentWidget(window.system)
    folder, targets = window.go_to_index()
    assert not [t for t in go_to_matches(targets, "") if t.kind == LINK_PINS]
    found = go_to_matches(targets, "IF-5", diagram_first=True)
    assert [t.kind for t in found[:2]] == [LINK, LINK_PINS]  # the link first
    pins = go_to_matches(targets, "pins IF-5")[0]
    assert pins.kind == LINK_PINS and pins.text == "Pins of IF-5 (PCDU ↔ CAMERA, 28 V power camera)"
    assert folder is not None and window.go_to_target(folder, pins)
    editor = window.system.editor
    assert editor is not None and editor.link_window is not None
    assert editor.link_window.isVisible() and editor.link_window.iid == "IF-5"
    assert editor.canvas.selected == ["interface:IF-5"]
