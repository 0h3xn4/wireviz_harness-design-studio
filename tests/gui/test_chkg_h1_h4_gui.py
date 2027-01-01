# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""R185 batches H1 and H4 in the Workbench (findings of the R184 check pass):

- CHKG-01: Rename signal names a new name that is already a signal of another harness;
- CHKG-02: after a rename that wrote other harnesses, the outcome and the undo step say that
  Ctrl+Z takes back the open harness only, and the close question names an unsaved rename;
- A11Y-90, A11Y-92: a one-sentence intro, the folder line, outcome and list after a frameless
  box (left out of the dialog text NVDA reads again), the folder before Old name in the Tab
  order and named in the outcome;
- CHKG-13: Go to on a part row that names no item clears the selection of the harness before.

All values are EXAMPLE data."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QWidget

from hds.gui import strings as S
from hds.gui.go_to import PART
from hds.gui.main_window import MainWindow
from hds.gui.signal_rename_dialog import SignalRenameDialog, plan_lines
from hds.gui.window_header import WindowHeader
from hds.signal_rename import plan_rename

FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def fs(tmp_path: Path) -> Path:
    folder = tmp_path / "fs"
    shutil.copytree(FLATSAT, folder)
    return folder


def _dialog(window: MainWindow) -> SignalRenameDialog:
    dialog = window.show_rename_signal()
    assert isinstance(dialog, SignalRenameDialog)
    QApplication.processEvents()
    return dialog


def _before(dialog: SignalRenameDialog, widget: QWidget) -> QWidget | None:
    """The widget right before `widget` in the column of the window."""
    box = dialog.box
    items = [box.itemAt(i).widget() for i in range(box.count())]
    return items[items.index(widget) - 1]


def _next_stop(widget: QWidget) -> QWidget:
    """The next widget that Tab stops on after `widget`."""
    w = widget.nextInFocusChain()
    while not w.focusPolicy() & Qt.FocusPolicy.TabFocus:
        w = w.nextInFocusChain()
    return w


# ---- CHKG-01 ------------------------------------------------------------------------------
def test_the_window_names_a_new_name_of_another_harness(window: MainWindow, fs: Path) -> None:
    assert window.open_file(fs / "W101.yml")
    dialog = _dialog(window)
    dialog.old.setText("+28V_OBC")
    dialog.new.setText("+28V_ADCS")
    dialog.list_places()
    assert dialog.outcome.text().startswith(
        "+28V_OBC -> +28V_ADCS: 2 labels in 1 harness; +28V_ADCS is already a signal of W102."
    )
    text = dialog.places.toPlainText()
    assert S.SIGREN_JOINED + "\n    W102: connector PCDU_J3 pin 1: pin label +28V_ADCS" in text
    assert dialog.rename_button.isEnabled()  # a chain may be joined under one name


def test_the_list_words_the_twins_by_where_they_are(tmp_path: Path) -> None:
    text = (
        "connectors:\n  X1:\n    pincount: 2\n    pinlabels: [VBAT, Vbat]\n  X2:\n    pincount: 2\n"
        "cables:\n  W1: {wirecount: 2}\nconnections:\n  - [X1: [1-2], W1: [1-2], X2: [1-2]]\n"
    )
    (tmp_path / "H1.yml").write_text(text, encoding="utf-8")
    (tmp_path / "H2.yml").write_text(text.replace("VBAT", "+5V"), encoding="utf-8")
    lines = plan_lines(plan_rename(tmp_path, "VBAT", "+28V_BAT"))
    assert lines[lines.index(S.SIGREN_TWINS_BESIDE) + 1].startswith("    H1:")
    assert lines[lines.index(S.SIGREN_TWINS) + 1].startswith("    H2:")


# ---- CHKG-02 ------------------------------------------------------------------------------
def test_ctrl_z_after_a_project_rename_is_worded_as_the_open_harness_only(
    window: MainWindow, fs: Path
) -> None:
    """Human factors: "Ctrl+Z takes it back" was read as "the rename is undone", while the other
    five harnesses kept SIG_GND on disk."""
    assert window.open_file(fs / "W104.yml")
    dialog = _dialog(window)
    dialog.old.setText("GND")
    dialog.new.setText("SIG_GND")
    dialog.list_places()
    assert dialog.rename() is True
    outcome = dialog.outcome.text()
    assert "W104 is open: changed and saved. Ctrl+Z takes back W104 only" in outcome
    assert "To take the rename back, rename SIG_GND to GND." in outcome
    undo = window.store.undo_stack.undoText()
    assert undo == (
        "Rename signal GND to SIG_GND in W104 only (W105, W106, W204, W205, … still have SIG_GND)"
    )
    window.undo()  # the status bar says Undone: with the step, so it names the others too
    assert window.statusBar().currentMessage() == S.UNDONE.format(what=undo)


def test_the_close_question_names_an_unsaved_rename_of_the_open_harness(
    window: MainWindow, fs: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert window.open_file(fs / "W104.yml")
    window.store.apply("Signal", lambda d: d.set_signal("OBC_J2", "1", "CAN_X"))  # unsaved
    dialog = _dialog(window)
    dialog.old.setText("GND")
    dialog.new.setText("SIG_GND")
    dialog.list_places()
    assert dialog.rename() is True
    assert "W104 is open: changed, not saved yet. Ctrl+Z takes back W104 only" in (
        dialog.outcome.text()
    )
    steps = window._unsaved_renames()
    assert steps == [window.store.undo_stack.undoText()]
    asked: list[str] = []

    def fake_exec(box: object) -> int:
        asked.append(box.informativeText())  # type: ignore[attr-defined]
        return 0x00400000  # Cancel

    monkeypatch.setattr("hds.gui.file_commands.MessageBox.exec", fake_exec)
    assert window.ask_unsaved() == "cancel"
    assert asked == [S.SIGREN_UNSAVED_NOTE.format(step=steps[0])]
    window.store.undo_stack.undo()  # the rename taken back here: nothing to name
    assert window._unsaved_renames() == []


# ---- A11Y-90, A11Y-92 ---------------------------------------------------------------------
def test_the_intro_is_one_short_sentence_and_the_rest_is_on_the_fields() -> None:
    assert S.SIGREN_TEXT.count(". ") == 0 and len(S.SIGREN_TEXT.split()) < 25
    assert "case" in S.SIGREN_OLD_HELP and "List places" in S.SIGREN_OLD_HELP
    assert "one signal" in S.SIGREN_NEW_HELP


def test_folder_outcome_and_list_follow_a_frameless_box_and_the_folder_comes_first(
    window: MainWindow, fs: Path
) -> None:
    assert window.open_file(fs / "W202.yml")
    dialog = _dialog(window)
    for line in (dialog.folder_label, dialog.outcome, dialog.places):
        box = _before(dialog, line)
        # a plain box: UIA group (P-W5); the window header (VIS10-04) is a plain QWidget to Qt's
        # accessibility too (no accessible interface of its own)
        assert box is not None and type(box) in (QWidget, WindowHeader)
    assert _next_stop(dialog.folder_label) is dialog.old  # A11Y-92
    dialog.old.setText("+BAT")
    dialog.new.setText("+28V_BAT")
    dialog.list_places()
    assert f"Rename writes these harnesses of {fs.name} as one step" in dialog.outcome.text()


# ---- CHKG-13 ------------------------------------------------------------------------------
def test_a_part_row_with_no_item_clears_the_selection_of_the_harness_before(
    window: MainWindow, fs: Path
) -> None:
    assert window.open_file(fs / "W206.yml")
    window.store.select(["cable:W1"])
    folder, targets = window.go_to_index()
    row = next(t for t in targets if t.kind == PART and t.where == "W206.yml" and not t.items)
    assert row.said == S.GO_TO_PART_SAID_NONE.format(part=row.name, harness="W206")
    assert window.go_to_target(folder, row)
    QApplication.processEvents()
    assert window.store.path == fs / "W206.yml"
    assert window.store.selection == []
    assert window.statusBar().currentMessage() == row.said
