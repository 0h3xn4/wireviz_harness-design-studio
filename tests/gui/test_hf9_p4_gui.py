# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Human factors audit 9, batch P4 (R-HFF-84 to R-HFF-89): the keys of the Workbench.

- HF9-11 (D6, R-HFF-84): Ctrl+Space, the key that keeps a walked block or link in the selection
  of the System canvas, pressed a focused button of the Properties once Tab had left the canvas:
  *Swap ends* turned a link round, saved at once, with no word. Now Ctrl+Space presses no button
  of the System tab (Space alone does) and the status bar says why; *Swap ends* says what it did.
- HF9-12 (R-HFF-85): in Find, Down to a row and Enter showed the row after it. Now Enter shows
  the row chosen with Up or Down, and Enter again the next one; the note says the keys.
- HF9-13 (R-HFF-86): a value the Inspector refused (`12,5` in *Depth (mm)*): the second Save said
  "Saved W101.yml." and the close went on with no question; the typed text was gone. Now each
  Save names the field that keeps the value of the file, and the close asks.
- HF9-15 (R-HFF-87): Add connector, Connect pins and Connect by signal names, opened before the
  connection overview, kept their old note ("Added XJ1.") when Add was refused there. Now the
  window says why itself.
- HF9-24 (R-HFF-88): after Cancel in "Change the other files too?" for a connector rename, Redo
  made the rename again with no question. Now Cancel leaves nothing to redo.
- HF9-25 (R-HFF-89): the first Down in the Multiplier cell of the accessories wrote `pincount`
  and closed the editor. Now the arrows choose and Enter (or Tab) sets the value.

Each test fails before the fix. EXAMPLE data only (a copy of the flatsat example, or invented
values)."""

from __future__ import annotations

import hashlib
import shutil
from pathlib import Path

import pytest
from conftest import make_active  # the conftest of tests/gui (its folder is on sys.path)
from PySide6.QtCore import Qt
from PySide6.QtGui import QStandardItem, QStandardItemModel
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QComboBox, QLineEdit, QMessageBox, QTableView

from hds.blocks import FILE_NAME, load_blocks
from hds.gui import strings as S
from hds.gui.block_editor import BlockEditor
from hds.gui.commands import conn_id, wire_id
from hds.gui.edit_dialogs import FindDialog
from hds.gui.inspector_widgets import ChoiceDelegate
from hds.gui.main_window import MainWindow
from hds.meta import load_meta

FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder, ignore=shutil.ignore_patterns("inputs"))
    return folder


def _md5(path: Path) -> str:
    return hashlib.md5(path.read_bytes()).hexdigest()  # noqa: S324 - a test of "unchanged"


# ---- HF9-11 (D6): Ctrl+Space presses no button of the System tab --------------------------------
def _system(folder: Path, qtbot: object) -> BlockEditor:
    editor = BlockEditor(folder, lock_files=False)
    qtbot.addWidget(editor)  # type: ignore[attr-defined]
    editor.load()
    editor.resize(1300, 800)
    editor.show()
    QApplication.processEvents()
    return editor


def test_ctrl_space_on_swap_ends_changes_no_link(flatsat: Path, qtbot: object) -> None:
    """The audit case: link IF-16 selected, the focus on *Swap ends*, Ctrl+Space."""
    editor = _system(flatsat, qtbot)
    diagram = flatsat / FILE_NAME
    before = _md5(diagram)
    editor.canvas.select(["interface:IF-16"])
    QApplication.processEvents()
    swap = editor.properties.swap
    assert swap.isVisible() and swap.isEnabled()
    swap.setFocus()
    make_active(qtbot, editor)
    QTest.keyClick(swap, Qt.Key.Key_Space, Qt.KeyboardModifier.ControlModifier)
    QApplication.processEvents()
    assert _md5(diagram) == before  # the link keeps its direction
    link = editor.diagram.interface("IF-16")
    assert link is not None and (link.from_block, link.to_block) == ("JTAG-PROBE", "OBC")
    assert editor.undo_stack.count() == 0
    assert editor.last_message == S.KEEP_ONLY_ON_CANVAS.format(button=S.BLK_SWAP)


def test_space_alone_still_presses_swap_ends_and_says_so(flatsat: Path, qtbot: object) -> None:
    editor = _system(flatsat, qtbot)
    editor.canvas.select(["interface:IF-16"])
    QApplication.processEvents()
    swap = editor.properties.swap
    swap.setFocus()
    make_active(qtbot, editor)
    QTest.keyClick(swap, Qt.Key.Key_Space)
    QApplication.processEvents()
    link = load_blocks(flatsat / FILE_NAME).interface("IF-16")
    assert link is not None and (link.from_block, link.to_block) == ("OBC", "JTAG-PROBE")
    assert editor.last_message == S.BLK_SWAPPED.format(name="IF-16", a="OBC", b="JTAG-PROBE")


def test_ctrl_space_still_keeps_a_walked_block_on_the_canvas(flatsat: Path, qtbot: object) -> None:
    editor = _system(flatsat, qtbot)
    canvas = editor.canvas
    canvas.setFocus()
    for _ in range(2):
        make_active(qtbot, editor)
        QTest.keyClick(canvas, Qt.Key.Key_Tab)
    make_active(qtbot, editor)
    QTest.keyClick(canvas, Qt.Key.Key_Space, Qt.KeyboardModifier.ControlModifier)
    make_active(qtbot, editor)
    QTest.keyClick(canvas, Qt.Key.Key_Tab)
    assert len(canvas.selected) == 2


# ---- HF9-12: Find shows the row chosen with Up and Down ----------------------------------------
def _find(window: MainWindow, folder: Path) -> FindDialog:
    assert window.open_file(folder / "W201.yml")
    dialog = window.show_find()
    assert isinstance(dialog, FindDialog)
    return dialog


def test_find_down_to_the_wire_then_enter_shows_the_wire(
    window: MainWindow, flatsat: Path, qtbot: object
) -> None:
    dialog = _find(window, flatsat)
    dialog.text.setText("RTN_SA")
    texts = [dialog.results.item(i).text() for i in range(dialog.results.count())]
    assert texts[2] == "Wire W1:3  RTN_SA  SAS_OUT:4 - PCDU_J7:3"
    assert dialog.note.text() == S.N_FOUND.format(n=3) + S.FIND_KEYS

    def key(k: Qt.Key) -> None:
        make_active(qtbot, dialog)  # the Find window keeps the keys, as for a person
        QTest.keyClick(dialog.text, k)

    for _ in range(3):
        key(Qt.Key.Key_Down)
    assert dialog.results.currentRow() == 2
    key(Qt.Key.Key_Return)
    assert window.store.selection == [wire_id("W1", 3)]
    # Enter again: the next match, as before (it wraps)
    key(Qt.Key.Key_Return)
    assert dialog.results.currentRow() == 0
    key(Qt.Key.Key_Return)
    assert dialog.results.currentRow() == 1
    assert window.store.selection == [dialog.results.item(1).data(Qt.ItemDataRole.UserRole)]


# ---- HF9-13: a refused Inspector value is named at each Save and asked about at the close --------
def _refuse_depth(window: MainWindow, text: str = "12,5") -> QLineEdit:
    window.store.select([conn_id("OBC_J1")])
    editor = window.inspector.editors["depth_mm"]
    assert isinstance(editor, QLineEdit) and editor.text() == "9.5"
    editor.setFocus()
    editor.selectAll()
    editor.insert(text)
    editor.editingFinished.emit()  # Tab: refused, the text stays
    return editor


def test_every_save_names_the_refused_field_that_keeps_its_value(
    window: MainWindow, flatsat: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert window.open_file(flatsat / "W101.yml")
    errors: list[str] = []
    monkeypatch.setattr(window, "show_error", errors.append)
    editor = _refuse_depth(window)
    assert not window.save()  # the first Save says why and stays (HF8-30)
    assert len(errors) == 1
    assert window.save()  # the second saves the rest...
    note = S.REFUSED_KEPT.format(label="Depth (mm)", kept="9.5", typed="12,5")
    # ...and says that the file keeps 9.5, not a bare "Saved W101.yml."
    # (with no other change, the file is not written again: UPG-02)
    message = S.NOTHING_TO_SAVE.format(name="W101.yml")
    assert window.statusBar().currentMessage() == message + " " + note
    assert window.save()
    assert window.statusBar().currentMessage().endswith(note)
    assert load_meta(flatsat / "W101.meta.yaml").connectors["OBC_J1"].depth_mm == 9.5
    assert editor.text() == "12,5" and editor.property("refused") is True


def test_close_with_a_refused_value_asks_each_time(
    window: MainWindow, flatsat: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert window.open_file(flatsat / "W101.yml")
    monkeypatch.setattr(window, "show_error", lambda _text: None)
    _refuse_depth(window)
    assert not window.confirm_discard()  # said once (HF8-30)
    asked: list[list[str]] = []

    def ask(lines: list[str], answer: bool) -> bool:
        asked.append(lines)
        return answer

    monkeypatch.setattr(window, "ask_drop_refused", lambda lines: ask(lines, False))
    assert not window.confirm_discard()  # Cancel: the typed text stays to correct
    assert not window.confirm_discard()  # and the next close asks again
    note = S.REFUSED_KEPT.format(label="Depth (mm)", kept="9.5", typed="12,5")
    assert asked == [[note], [note]]
    monkeypatch.setattr(window, "ask_drop_refused", lambda lines: ask(lines, True))
    assert window.confirm_discard()  # Discard the typed value: the work can go


def test_the_close_question_has_discard_and_cancel(
    window: MainWindow, flatsat: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[tuple[str, list[str]]] = []

    def answer(box: QMessageBox) -> int:
        box.show()
        seen.append((box.text(), [b.text().replace("&", "") for b in box.buttons()]))
        QTest.keyClick(box, Qt.Key.Key_Escape)
        box.hide()
        return 0

    monkeypatch.setattr(QMessageBox, "exec", answer)
    assert window.ask_drop_refused(["Depth (mm) keeps 9.5: '12,5' was not taken."]) is False
    assert len(seen) == 1
    text, buttons = seen[0]
    assert "Depth (mm) keeps 9.5" in text
    assert S.CONFIG_TYPED_DISCARD in buttons and len(buttons) == 2


# ---- HF9-15: the windows say themselves why Add changes nothing on the overview ----------------
def test_windows_opened_before_the_overview_say_why_add_is_refused(
    window: MainWindow, flatsat: Path
) -> None:
    assert window.open_file(flatsat / "W101.yml")
    add = window.add_connector()
    add.name.setText("XJ1")
    add.pins.setText("1-4")
    assert add.submit() == "XJ1"
    pins = window.connect_pins("XJ1")
    other = next(c for c in window.store.doc.connectors if c != "XJ1")
    pins.to_cid.setCurrentIndex(pins.to_cid.findText(other))
    pins.from_pins.setText("1")
    pins.to_pins.setText("1")
    assert pins.add()
    window.store.select([conn_id(c) for c in list(window.store.doc.connectors)[:2]])
    signals = window.connect_by_signals()
    assert signals is not None
    window.show_overview(True)
    QApplication.processEvents()
    count = window.store.undo_stack.count()
    add.name.setText("XJ2")
    assert add.submit() is None
    what = S.OVERVIEW_REFUSED_WHAT
    assert add.note.text() == S.OVERVIEW_REFUSED.format(what=what["add_connector"])
    pins.from_pins.setText("2")
    pins.to_pins.setText("2")
    assert pins.add() == []
    assert pins.outcome.text() == S.OVERVIEW_REFUSED.format(what=what["connect_pins"])
    assert signals.add() == []
    assert signals.outcome.text() == S.OVERVIEW_REFUSED.format(what=what["connect_signals"])
    assert window.store.undo_stack.count() == count  # nothing written (FU-02)


# ---- HF9-24: Cancel after a connector rename leaves nothing to redo -----------------------------
def test_redo_after_a_cancelled_connector_rename_does_not_rename(
    window: MainWindow, flatsat: Path
) -> None:
    asked: list[str] = []

    def ask(*args: object, **_kw: object) -> None:
        asked.append(str(args[1:3]))
        return None  # Cancel (Esc)

    window.ask_carry = ask  # type: ignore[method-assign]
    assert window.open_file(flatsat / "W204.yml")
    window.store.select([conn_id("P2")])
    QApplication.processEvents()
    field = window.inspector.editors["id"]
    assert isinstance(field, QLineEdit)
    field.setText("P2X")
    field.setModified(True)
    field.editingFinished.emit()
    assert len(asked) == 1
    assert "P2" in window.store.doc.connectors and "P2X" not in window.store.doc.connectors
    assert not window.store.undo_stack.canRedo()
    assert not window.actions_["redo"].isEnabled()
    window.store.undo_stack.redo()  # Edit > Redo (Ctrl+Shift+Z) anyway
    assert "P2" in window.store.doc.connectors and "P2X" not in window.store.doc.connectors
    assert window.store.is_saved
    assert window.store.carry == {}


# ---- HF9-25: the arrows choose a Multiplier, Enter sets it --------------------------------------
def test_down_down_enter_in_the_multiplier_cell_sets_populated(qtbot: object) -> None:
    model = QStandardItemModel(2, 1)
    for row in range(2):
        model.setItem(row, 0, QStandardItem(""))
    view = QTableView()
    qtbot.addWidget(view)  # type: ignore[attr-defined]
    view.setModel(model)
    view.setItemDelegateForColumn(0, ChoiceDelegate(("pincount", "populated", "unpopulated"), view))
    view.show()
    QApplication.processEvents()
    index = model.index(0, 0)
    view.setCurrentIndex(index)
    view.edit(index)
    QApplication.processEvents()
    box = view.indexWidget(index) or QApplication.focusWidget()
    assert isinstance(box, QComboBox)
    make_active(qtbot, view)
    QTest.keyClick(box, Qt.Key.Key_Down)
    assert model.item(0, 0).text() == ""  # not written yet: the editor stays open
    assert view.state() == QTableView.State.EditingState
    QTest.keyClick(box, Qt.Key.Key_Down)
    assert box.currentText() == "populated"
    QTest.keyClick(box, Qt.Key.Key_Return)
    QApplication.processEvents()
    assert model.item(0, 0).text() == "populated"
    assert model.item(1, 0).text() == ""
    assert view.currentIndex().row() == 0  # the cursor stays on the row


def test_a_choice_from_the_open_list_is_set_at_once(qtbot: object) -> None:
    model = QStandardItemModel(1, 1)
    model.setItem(0, 0, QStandardItem(""))
    view = QTableView()
    qtbot.addWidget(view)  # type: ignore[attr-defined]
    view.setModel(model)
    view.setItemDelegateForColumn(0, ChoiceDelegate(("pincount", "populated", "unpopulated"), view))
    view.show()
    index = model.index(0, 0)
    view.edit(index)
    QApplication.processEvents()
    box = view.indexWidget(index) or QApplication.focusWidget()
    assert isinstance(box, QComboBox)
    box.showPopup()
    box.hidePopup()  # a click on an item of the list hides it, then says which one
    box.setCurrentIndex(3)
    box.activated.emit(3)
    QApplication.processEvents()
    assert model.item(0, 0).text() == "unpopulated"
