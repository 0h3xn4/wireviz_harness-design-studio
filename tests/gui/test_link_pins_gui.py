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
import threading
from pathlib import Path
from typing import Any

import pytest
from PySide6.QtCore import QModelIndex, Qt
from PySide6.QtWidgets import QApplication, QTreeWidget, QWidget

from hds.gui import a11y, dialogs, link_pins_window
from hds.gui import strings as S
from hds.gui.a11y import plural
from hds.gui.block_editor import BlockEditor
from hds.gui.go_to import LINK, LINK_PINS, go_to_matches
from hds.gui.link_pins_window import LinkPinsWindow
from hds.gui.main_window import MainWindow
from hds.link_pins import MISSING, link_export_columns, read_link_pins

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
    assert win.note.text() == "Opening W103.yml at W1:2 for IF-5 (Flatsat)."  # A11Y-108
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
    assert win.pins is not None and tuple(rows[0]) == link_export_columns(win.pins.interface)
    assert rows[0][4] == "Signal (OBC / TRX)" and len(rows) == 2 and rows[1][5] == "GND"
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
    assert not win.follow()  # the check runs in a worker (CHKH-11), the rows say they may be old
    assert win.reading.text() == S.LINKPINS_READING and win.reading.isVisible()
    qtbot.waitUntil(lambda: [r.state for r in win.rows_shown()] == ["", MISSING])
    assert win.reading.text() == "" and not win.reading.isVisible()
    assert not win.follow()  # nothing changed since


def test_the_check_after_a_saved_harness_runs_in_a_worker(
    fs: Path, qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """CHKH-11: with Pins of a link open, each saved harness checked the whole project again
    in the window thread (about 1 s on 150 harnesses), and keys typed meanwhile landed late.
    The first open (asked for) stays in the window thread; the check after a save does not."""
    from hds import link_pins as lp

    threads: list[bool] = []
    real = lp.verify
    monkeypatch.setattr(
        lp, "verify", lambda *a: threads.append(threading.current_thread() is main) or real(*a)
    )
    main = threading.main_thread()
    editor = _open(fs, qtbot)
    win = editor.show_link_pins("IF-5")
    assert win is not None and threads == [True]
    yml = fs / "W103.yml"
    yml.write_text(yml.read_text(encoding="utf-8") + "# saved again\n", encoding="utf-8")
    assert not win.follow() and not win.follow()  # one check on its way, not two
    qtbot.waitUntil(lambda: not win.reading.isVisible())
    assert threads == [True, False]
    assert len(win.rows_shown()) == 2  # the same rows, read from the new check
    assert win.follow() is False and threads == [True, False]


def test_a_check_that_stops_in_the_worker_is_made_again_in_the_window(
    fs: Path, qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A check that raised in the worker is not started there again and again: the window reads
    in its own thread once and shows what it gets, as before the worker."""
    from hds import link_pins as lp

    editor = _open(fs, qtbot)
    win = editor.show_link_pins("IF-5")
    assert win is not None
    calls: list[bool] = []
    real = lp.verify

    def once_broken(*a: Any) -> Any:
        calls.append(threading.current_thread() is threading.main_thread())
        if len(calls) == 1:
            raise ValueError("broken in the worker")
        return real(*a)

    monkeypatch.setattr(lp, "verify", once_broken)
    yml = fs / "W103.yml"
    yml.write_text(yml.read_text(encoding="utf-8") + "# saved again\n", encoding="utf-8")
    assert not win.follow()
    qtbot.waitUntil(lambda: not win.reading.isVisible())
    assert calls == [False, True] and len(win.rows_shown()) == 2


def test_a_harness_that_cannot_be_read_is_named_and_the_others_are_listed(
    fs: Path, qtbot: Any
) -> None:
    """CHKH-10: one unreadable harness anywhere in the folder emptied Pins of every link, and
    the person copied the table by hand. Now the rows of the others are listed and the head
    line names it, as a pin that it carries is missing."""
    editor = _open(fs, qtbot)
    (fs / "W107.yml").write_text("connectors: [\n", encoding="utf-8")
    win = editor.show_link_pins("IF-5")
    assert win is not None
    assert len(win.rows_shown()) == 2
    head = win.head.text()
    assert "Not counted, it cannot be read: W107.yml" in head, head
    assert "A pin that it carries is missing here." in head
    assert "not counted, cannot be read: W107.yml" in win.export_title()


def test_another_link_reads_only_its_rows(
    fs: Path, qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """CHKH-11: each link checked the whole project again in the window thread (about 1 s on
    150 harnesses). The check is made once per change of the harnesses."""
    from hds import link_pins as lp

    editor = _open(fs, qtbot)
    calls: list[int] = []
    real = lp.verify
    monkeypatch.setattr(lp, "verify", lambda *a: calls.append(1) or real(*a))
    assert editor.show_link_pins("IF-5") is not None
    assert editor.show_link_pins("IF-8") is not None
    assert editor.show_link_pins("IF-5") is not None
    assert len(calls) == 1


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


def test_the_head_line_and_the_note_come_right_after_a_box_and_the_head_is_a_tab_stop(
    fs: Path, qtbot: Any
) -> None:
    """A11Y-106: NVDA read the head line and the 25-word hint again on Tab into the filter and
    into the list (P-W5): about 50 words twice per round of Tab. Each now comes right after a
    frameless box, and the head line is a Tab stop of its own (as Rename signal, A11Y-90)."""
    editor = _open(fs, qtbot)
    win = editor.show_link_pins("IF-8")
    assert win is not None
    layout = win.box
    widgets = [layout.itemAt(k).widget() for k in range(layout.count())]
    for label in (win.head, win.note):
        before = widgets[widgets.index(label) - 1]
        assert before is not None and type(before) is QWidget, label.objectName()
    assert win.head.focusPolicy() == Qt.FocusPolicy.StrongFocus
    assert win.list.parentWidget() is widgets[widgets.index(win.note) - 1]


def test_the_hint_is_not_said_again_after_a_filter_that_matched_nothing(
    fs: Path, qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A11Y-109: clearing a filter that matched nothing read the 25-word hint before the count."""
    said: list[str] = []
    monkeypatch.setattr(dialogs, "announce", lambda _w, text: said.append(text))
    editor = _open(fs, qtbot)
    win = editor.show_link_pins("IF-8")
    assert win is not None
    win.text.setText("zzz")
    assert said == [S.LINKPINS_NONE]  # why nothing: said at once, as before
    win.text.setText("")
    assert win.note.text() == S.LINKPINS_HINT
    assert S.LINKPINS_HINT not in said


def test_tab_into_the_list_tells_the_reader_the_current_row(
    fs: Path, qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Orca check of R206: on Tab into the list Orca read the section line ("expanded", eight
    times "collapsed", "not selected") and never the row that Enter opens. Qt tells a reader the
    current cell only when it changes while the list has the focus: once the list has the focus
    the style gives Qt's cell report again (every list, R-A11Y-112), and the row, the selection
    and the signals of the window stay as they were."""
    told: list[QModelIndex] = []
    real = QTreeWidget.currentChanged

    def spy(view: QTreeWidget, current: QModelIndex, previous: QModelIndex) -> None:
        told.append(QModelIndex(current))
        real(view, current, previous)

    monkeypatch.setattr(QTreeWidget, "currentChanged", spy)
    editor = _open(fs, qtbot)
    win = editor.show_link_pins("IF-8")
    assert win is not None
    win.step(1)
    row = win.current_row()
    changed: list[object] = []
    win.list.currentItemChanged.connect(lambda item, _old: changed.append(item))
    win.activateWindow()
    told.clear()
    win.list.setFocus(Qt.FocusReason.TabFocusReason)
    qtbot.waitUntil(lambda: win.list.hasFocus())
    qtbot.waitUntil(lambda: told != [])
    assert told[-1] == win.list.currentIndex() and win.current_row() == row
    assert [it.isSelected() for it in win.list.selectedItems()] == [True]
    assert win.list.currentItem() in win.list.selectedItems()
    assert changed == []


def test_export_waits_while_the_pins_are_read_again(
    fs: Path, qtbot: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-CHKI-03: while a harness changed and the pins of the link are read again, Export writes
    nothing (the rows shown may be old) and says why; the reading line is said once. Once they
    are read, Export writes the rows."""
    said: list[str] = []
    monkeypatch.setattr(link_pins_window, "announce", lambda _w, text: said.append(text))
    editor = _open(fs, qtbot)
    win = editor.show_link_pins("IF-8")
    assert win is not None
    reading = [True]
    win.ready = lambda _iid: not reading[0]
    win.follow()
    win.follow()  # the timer looks again while it reads: said once only
    qtbot.waitUntil(lambda: said != [])  # once the reading takes long (LAG3-09)
    win.follow()
    assert said.count(S.LINKPINS_READING) == 1
    target = tmp_path / "pins.csv"
    assert win.export(target) is None
    assert not target.exists()
    assert win.note.text() == S.LINKPINS_EXPORT_WAIT
    reading[0] = False
    win.follow()  # the worker is done
    assert win.export(target) == target and target.exists()


def test_a_reading_is_said_once_only_when_it_takes_long(
    fs: Path, qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-A11Y-122 (LAG3-09): NVDA said "reading the pins again" twice (the line said itself and
    the window said it), also of a reading of 22 ms, and nothing when the rows were new. A quick
    reading now says nothing; a long one says the line once, and its end with the row count."""
    said: list[str] = []
    monkeypatch.setattr(link_pins_window, "announce", lambda _w, text: said.append(text))
    monkeypatch.setattr(dialogs, "announce", lambda _w, text: said.append(text))
    editor = _open(fs, qtbot)
    win = editor.show_link_pins("IF-8")
    assert win is not None
    reading = [True]
    win.ready = lambda _iid: not reading[0]
    said.clear()
    win.follow()  # a quick reading: done before the notice is due
    assert win._reading_notice.isActive() and said == []
    reading[0] = False
    win.follow()
    assert not win._reading_notice.isActive()  # the notice will not come
    assert said == [] and not win._reading_said
    reading[0] = True
    win.follow()
    qtbot.waitUntil(lambda: said != [])
    assert said == [S.LINKPINS_READING]
    reading[0] = False
    win.follow()
    rows = plural(len(win.rows_shown()), "row")
    assert said == [S.LINKPINS_READING, S.LINKPINS_READ_DONE.format(rows=rows)]
