# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Human factors audit 8, batch N12 (R-HFF-60, R-HFF-61): the Inspector refusal and Find.

- HF8-30 (D6): a value that the Inspector refuses (`abc` in *Depth (mm)*) named the field twice
  (`Set depth (mm): Depth (mm): 'abc' is not a number.`), and the field showed the old value
  again, so the person had to remember what was refused. Now the message names the field once,
  and the refused text stays in the field with the red frame and the warning sign, as in the
  Properties of the System tab, until the next value is taken or another item is shown. Save and
  close behave as on the System tab: the first one with the refused text says why and stays; the
  file keeps its value.
- HF8-16 (D5): Edit > Find with a signal name (`RTN_SA`) listed the two pins only; the wire
  between them, which the bench names by that signal, was not listed. Now the wire is listed
  too, under the signal of the pins at its ends.

Each test fails before the fix. EXAMPLE data only (a copy of the flatsat example, or invented
connectors)."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication, QLineEdit

from hds.gui import strings as S
from hds.gui.commands import conn_id, pin_id, wire_id
from hds.gui.edit_dialogs import FindDialog
from hds.gui.lookup import find_items
from hds.gui.main_window import MainWindow
from hds.yaml_writer import HarnessDoc

FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder, ignore=shutil.ignore_patterns("inputs"))
    return folder


# ---- HF8-16: Find lists a wire by the signal of its end pins ------------------------------------
def test_find_lists_the_wire_under_the_signal_of_its_end_pins() -> None:
    doc = HarnessDoc.load(FLATSAT / "W201.yml")
    found = find_items(doc, "rtn_sa")
    items = [f.item for f in found]
    assert pin_id("SAS_OUT", "4") in items and pin_id("PCDU_J7", "3") in items  # as before
    assert wire_id("W1", 3) in items
    row = next(f.text for f in found if f.item == wire_id("W1", 3))
    assert row == "Wire W1:3  RTN_SA  SAS_OUT:4 - PCDU_J7:3"
    # the pins first, then the wire, as the list always ran (connectors, pins, cables, wires)
    assert items.index(wire_id("W1", 3)) > items.index(pin_id("PCDU_J7", "3"))


def _wired(doc: HarnessDoc) -> None:
    doc.add_connector("J1", "1, 2")
    doc.add_connector("J2", "1, 2")
    doc.set_signal("J1", "1", "SENSE_A")
    doc.set_signal("J2", "1", "SENSE_B")
    doc.set_signal("J1", "2", "LOOP")
    doc.add_wire(("J1", "1"), ("J2", "1"))
    doc.add_wire(("J1", "2"), ("J2", "2"))


def test_a_wire_shows_both_end_signals_and_its_own_label_first() -> None:
    doc = HarnessDoc()
    _wired(doc)
    rows = {f.item: f.text for f in find_items(doc, "sense")}
    assert rows[wire_id("W1", 1)] == "Wire W1:1  SENSE_A / SENSE_B  J1:1 - J2:1"
    rows = {f.item: f.text for f in find_items(doc, "loop")}
    assert rows[wire_id("W2", 1)] == "Wire W2:1  LOOP  J1:2 - J2:2"
    # a wire with a label of its own shows the label, and names the pin signal that matched
    doc.set_wire("W1", 1, signal="ADC_IN")
    rows = {f.item: f.text for f in find_items(doc, "sense_b")}
    assert rows[wire_id("W1", 1)].startswith("Wire W1:1  ADC_IN  J1:1 - J2:1")
    assert "SENSE_B" in rows[wire_id("W1", 1)]
    assert wire_id("W2", 1) not in rows


def test_find_in_the_workbench_selects_the_wire_found_by_its_signal(
    window: MainWindow, flatsat: Path
) -> None:
    assert window.open_file(flatsat / "W201.yml")
    dialog = window.show_find()
    assert isinstance(dialog, FindDialog)
    dialog.text.setText("RTN_SA")
    texts = [dialog.results.item(i).text() for i in range(dialog.results.count())]
    row = texts.index("Wire W1:3  RTN_SA  SAS_OUT:4 - PCDU_J7:3")
    dialog.results.setCurrentRow(row)
    assert dialog.show_current() == wire_id("W1", 3)
    assert window.store.selection == [wire_id("W1", 3)]
    assert "colour" in window.inspector.editors  # the wire Inspector: Colour is there


# ---- HF8-30: an Inspector refusal names the field once and keeps the typed text ------------------
def _type_depth(window: MainWindow, text: str) -> QLineEdit:
    window.store.select([conn_id("OBC_J1")])
    editor = window.inspector.editors["depth_mm"]
    assert isinstance(editor, QLineEdit) and editor.text() == "9.5"
    editor.setFocus()
    editor.selectAll()
    editor.insert(text)  # typed, no Enter yet
    return editor


def test_a_refused_value_names_the_field_once_and_stays_in_the_field(
    window: MainWindow, flatsat: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    yml = flatsat / "W101.yml"
    assert window.open_file(yml)
    sidecar = (flatsat / "W101.meta.yaml").read_bytes()
    errors: list[str] = []
    monkeypatch.setattr(window, "show_error", errors.append)
    editor = _type_depth(window, "abc")
    assert not window.save()
    assert len(errors) == 1
    assert errors[0] == S.NOT_SAVED_EDIT.format(error="Depth (mm): 'abc' is not a number.")
    assert errors[0].casefold().count("depth (mm)") == 1
    # the refused text stays, framed red with the warning sign, the reason in its tooltip
    assert window.inspector.editors["depth_mm"] is editor
    assert editor.text() == "abc"
    assert editor.property("refused") is True
    assert editor.actions()  # the warning sign (a second cue besides the frame)
    assert "'abc' is not a number" in editor.toolTip()
    assert "'abc' is not a number" in editor.accessibleDescription()
    assert (flatsat / "W101.meta.yaml").read_bytes() == sidecar  # the file is never wrong
    # another edit of the harness shows the values again: the refused text stays
    window.store.apply("x", lambda d: d.set_connector("OBC_J1", subtype="EXAMPLE"))
    assert editor.text() == "abc" and editor.property("refused") is True
    # as on the System tab: once said, the next Save saves the rest; the file keeps 9.5
    assert window.save()
    assert len(errors) == 1
    assert "depth_mm: 9.5" in (flatsat / "W101.meta.yaml").read_text(encoding="utf-8")
    assert editor.text() == "abc" and editor.property("refused") is True


def test_a_taken_value_or_another_item_ends_the_refusal(window: MainWindow, flatsat: Path) -> None:
    assert window.open_file(flatsat / "W101.yml")
    editor = _type_depth(window, "12 mm")
    editor.editingFinished.emit()  # Enter or Tab
    assert editor.text() == "12 mm" and editor.property("refused") is True
    assert "Depth (mm)" in window.statusBar().currentMessage()
    assert window.statusBar().currentMessage().casefold().count("depth (mm)") == 1
    editor.selectAll()
    editor.insert("12")
    editor.editingFinished.emit()
    assert window.store.doc.meta.connector("OBC_J1").depth_mm == 12
    assert editor.text() == "12" and not editor.property("refused")
    assert not editor.actions() and editor.accessibleDescription() == ""
    # a refusal, then another connector and back: the field shows the file value again
    editor = _type_depth_again(window, "x")
    editor.editingFinished.emit()
    assert editor.property("refused") is True
    window.store.select([conn_id("PCDU_J2")])
    window.store.select([conn_id("OBC_J1")])
    QApplication.processEvents()
    editor = window.inspector.editors["depth_mm"]
    assert isinstance(editor, QLineEdit)
    assert editor.text() == "12" and not editor.property("refused")


def _type_depth_again(window: MainWindow, text: str) -> QLineEdit:
    editor = window.inspector.editors["depth_mm"]
    assert isinstance(editor, QLineEdit)
    editor.setFocus()
    editor.selectAll()
    editor.insert(text)
    return editor


def test_close_with_a_refused_value_stays_once_and_says_why(
    window: MainWindow, flatsat: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert window.open_file(flatsat / "W101.yml")
    errors: list[str] = []
    monkeypatch.setattr(window, "show_error", errors.append)
    editor = _type_depth(window, "abc")
    editor.editingFinished.emit()  # Tab away: refused, the text stays
    assert not window.confirm_discard()  # the close says why and the harness stays
    assert len(errors) == 1 and errors[0].startswith(S.NOT_CLOSED_EDIT.split("{")[0])
    assert errors[0].casefold().count("depth (mm)") == 1
    assert editor.text() == "abc" and editor.property("refused") is True
    # said once: the next close asks (HF9-13); Discard goes on, and the file keeps its value
    monkeypatch.setattr(window, "ask_drop_refused", lambda _lines: True)
    assert window.confirm_discard()
    assert len(errors) == 1
