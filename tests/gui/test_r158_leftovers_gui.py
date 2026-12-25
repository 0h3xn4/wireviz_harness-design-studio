# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Roadmap R158, the leftovers of the audits (Workbench part, R-HFF-93 to R-HFF-95):

- HF9-13 rest (R-HFF-93): while the Inspector holds a text that the file did not take
  (`12,5` in *Depth (mm)*), the window title shows the `*` of unsaved work, also after a Save;
  only the Save text and the close question said it before.
- A11Y3 O1 (R-HFF-94): Ctrl+1 from a field of the Inspector put the focus first on the hidden
  Inspector or the next widget of the chain (a tab bar, *Type of a new link*), then on the System
  canvas; a magnifier jumped to the top left corner and back. Now the focus goes straight to the
  canvas.
- A11Y2-02 placeholder follow (R-HFF-95, probed with the accessible interface that the screen
  reader reads): once a refused value of the Inspector was corrected, its filled field was
  described by its placeholder ("not given") until the selection changed. Now it is described by
  its own name again.

Each test fails before the fix. EXAMPLE data only (a copy of the flatsat example)."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from conftest import make_active  # the conftest of tests/gui (its folder is on sys.path)
from PySide6.QtCore import Qt
from PySide6.QtGui import QAccessible
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLineEdit, QWidget

from hds.gui.commands import conn_id
from hds.gui.main_window import MainWindow

FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder, ignore=shutil.ignore_patterns("inputs"))
    return folder


def _depth(window: MainWindow) -> QLineEdit:
    window.store.select([conn_id("OBC_J1")])
    QApplication.processEvents()
    editor = window.inspector.editors["depth_mm"]
    assert isinstance(editor, QLineEdit) and editor.text() == "9.5"
    return editor


def _type(editor: QLineEdit, text: str) -> None:
    editor.setFocus()
    editor.selectAll()
    editor.insert(text)
    editor.editingFinished.emit()  # Tab
    QApplication.processEvents()


# ---- HF9-13 rest: the title marks a held refused value ------------------------------------------
def test_the_title_shows_the_star_while_a_refused_value_is_held(
    window: MainWindow, flatsat: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert window.open_file(flatsat / "W101.yml")
    monkeypatch.setattr(window, "show_error", lambda _text: None)
    assert window.store.is_saved and "*" not in window.windowTitle()
    editor = _depth(window)
    _type(editor, "12,5")  # refused: the file keeps 9.5
    assert window.store.is_saved  # nothing changed in the file...
    assert window.windowTitle().startswith("W101.yml *")  # ...but the typed text is unsaved work
    assert window.file_label.text() == "W101.yml *"
    window.save()  # the first Save says why and stays (HF8-30)
    assert window.save()  # the second saves the rest; the typed text is still not in the file
    assert window.windowTitle().startswith("W101.yml *")
    _type(editor, "10")  # a value that is taken: nothing is held, the title is the file's
    assert window.inspector.held_refusals() == []
    assert window.file_label.text() == window.store.title() == "W101.yml *"
    assert window.save()
    assert window.file_label.text() == "W101.yml"
    assert "*" not in window.windowTitle()


def test_another_selection_drops_the_held_text_and_the_star(
    window: MainWindow, flatsat: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert window.open_file(flatsat / "W101.yml")
    monkeypatch.setattr(window, "show_error", lambda _text: None)
    _type(_depth(window), "12,5")
    assert window.file_label.text() == "W101.yml *"
    window.store.select([conn_id("PCDU_J2")])  # the refused text goes (HF8-30)
    QApplication.processEvents()
    assert window.file_label.text() == "W101.yml"
    assert "*" not in window.windowTitle()


# ---- A11Y3 O1: Ctrl+1 from the Inspector goes straight to the System canvas ---------------------
def test_ctrl_1_from_an_inspector_field_focuses_the_canvas_at_once(
    window: MainWindow, flatsat: Path, qtbot: object
) -> None:
    assert window.open_file(flatsat / "W101.yml")
    editor = _depth(window)
    make_active(qtbot, window)  # under xcb the field gets its FocusIn once the window is active
    editor.setFocus()
    qtbot.waitUntil(editor.hasFocus)  # type: ignore[attr-defined]
    stops: list[str] = []
    app = QApplication.instance()
    assert isinstance(app, QApplication)
    # by name: under xcb the signal may hand over another Python wrapper of the same widget
    app.focusChanged.connect(lambda _old, new: stops.append(new.objectName() if new else ""))
    make_active(qtbot, window)
    QTest.keyClick(editor, Qt.Key.Key_1, Qt.KeyboardModifier.ControlModifier)
    QApplication.processEvents()
    assert window.tabs.currentWidget() is window.system
    canvas = window.system.canvas
    assert canvas is not None
    while stops and stops[0] == editor.objectName():  # a late FocusIn of the field itself
        stops.pop(0)
    # the focus leaving the program for a moment (the Windows runner takes the activation away
    # and gives it back: '' then the canvas again) is no stop on a widget of the program
    stops = [s for s in stops if s]
    stops = [s for i, s in enumerate(stops) if i == 0 or s != stops[i - 1]]
    # no stop on the hidden panel, the tab bar or a toolbar box
    assert stops == [canvas.objectName()]
    assert canvas.hasFocus()


# ---- A11Y2-02: a corrected refusal leaves the field described by its name -----------------------
def _description(widget: QWidget) -> str:
    face = QAccessible.queryAccessibleInterface(widget)
    assert face is not None
    return face.text(QAccessible.Text.Description)


def test_a_corrected_refusal_leaves_the_filled_field_described_by_its_name(
    window: MainWindow, flatsat: Path, monkeypatch: pytest.MonkeyPatch, qtbot: object
) -> None:
    assert window.open_file(flatsat / "W101.yml")
    monkeypatch.setattr(window, "show_error", lambda _text: None)
    editor = _depth(window)
    window.inspector.scroll_area.ensureWidgetVisible(editor)  # drawn, as a field one reads
    make_active(qtbot, window)  # under xcb a field of an inactive window gets no FocusIn
    editor.setFocus()
    wait = qtbot.waitUntil  # type: ignore[attr-defined]
    wait(lambda: _description(editor) == "Depth (mm)")  # filled: no "not given" (A11Y2-02)
    _type(editor, "12,5")
    assert _description(editor).startswith("Not taken: Depth (mm)")  # the reason (HF8-30)
    _type(editor, "10")  # corrected: set, the mark goes
    editor.clearFocus()
    make_active(qtbot, window)
    editor.setFocus()  # the next time the screen reader reads it
    editor.update()
    assert editor.text() == "10"
    wait(lambda: _description(editor) == "Depth (mm)")  # was "not given", the placeholder
