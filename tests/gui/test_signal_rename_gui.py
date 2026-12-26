# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Edit > Rename signal… (roadmap R179) in the Workbench: the old name comes from the selected
pin or wire, List places shows every place first and writes nothing, Rename is greyed until the
list is of the names typed and the rename can go ahead, the other harnesses are written as one
step and the open harness changes in one undo step. All values are EXAMPLE data."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

from hds.gui import strings as S
from hds.gui.main_window import MainWindow
from hds.gui.signal_rename_dialog import SignalRenameDialog

FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def fs(tmp_path: Path) -> Path:
    folder = tmp_path / "fs"
    shutil.copytree(FLATSAT, folder)
    return folder


def _files(folder: Path) -> dict[str, bytes]:
    return {p.name: p.read_bytes() for p in folder.iterdir() if p.is_file()}


def _dialog(window: MainWindow) -> SignalRenameDialog:
    dialog = window.show_rename_signal()
    assert isinstance(dialog, SignalRenameDialog)
    QApplication.processEvents()
    return dialog


def test_the_entry_is_in_the_edit_menu(window: MainWindow) -> None:
    act = window.actions_["rename_signal"]
    assert act.text() == S.ACTIONS["rename_signal"][0] == "Rename signal…"
    edit = next(m for m in window.menuBar().actions() if m.text() == S.MENU_EDIT)
    assert act in edit.menu().actions()


def test_the_selected_pin_fills_in_the_old_name_and_the_list_comes_first(
    window: MainWindow, fs: Path
) -> None:
    assert window.open_file(fs / "W202.yml")
    window.store.select(["pin:BATSIM_OUT:1"])
    before = _files(fs)
    dialog = _dialog(window)
    assert dialog.old.text() == "+BAT" and dialog.new.text() == ""
    assert str(fs) in dialog.folder_label.text()
    assert not dialog.rename_button.isEnabled()
    dialog.new.setText("+28V_BAT")
    dialog.list_places()
    text = dialog.places.toPlainText()
    assert "W202:\n    connector BATSIM_OUT pin 1: pin label +BAT -> +28V_BAT" in text
    assert "W203:" in text and "library entry BATSIM gives pin 1 the label +BAT" in text
    assert dialog.outcome.text().startswith("+BAT -> +28V_BAT: 4 labels in 2 harnesses.")
    assert dialog.rename_button.isEnabled()
    assert _files(fs) == before  # the list writes nothing
    # a name typed after the list greys Rename until the places are listed again
    dialog.new.setText("+28V_BAT2")
    dialog.new.textEdited.emit("+28V_BAT2")
    assert not dialog.rename_button.isEnabled()
    assert dialog.outcome.text() == S.SIGREN_RELIST
    assert dialog.rename() is False and _files(fs) == before


def test_rename_writes_the_others_and_the_open_harness_in_one_undo_step(
    window: MainWindow, fs: Path
) -> None:
    assert window.open_file(fs / "W202.yml")
    window.store.select(["wire:W1:1"])  # a wire without a label: the label of its first end
    dialog = _dialog(window)
    assert dialog.old.text() == "+BAT"
    dialog.new.setText("+28V_BAT")
    assert dialog.list_places() is not None
    assert dialog.rename() is True
    words = {"name": "W202", "old": "+BAT", "new": "+28V_BAT"}
    assert dialog.outcome.text() == (  # Ctrl+Z takes back W202 only (CHKG-02)
        "Renamed +BAT to +28V_BAT in W202, W203. " + S.SIGREN_OPEN_SAVED_ONLY.format(**words)
    )
    assert "+BAT" not in (fs / "W203.yml").read_text(encoding="utf-8")
    assert (fs / "W203.yml.bak").is_file()
    assert window.store.doc.signals("BATSIM_OUT")["1"] == "+28V_BAT"
    assert "+28V_BAT" in (fs / "W202.yml").read_text(encoding="utf-8")  # it was saved: saved
    assert window.store.undo_stack.undoText() == (
        "Rename signal +BAT to +28V_BAT in W202 only (W203 still has +28V_BAT)"
    )
    window.store.undo_stack.undo()
    assert window.store.doc.signals("BATSIM_OUT")["1"] == "+BAT"
    assert not dialog.rename_button.isEnabled()  # done: list again for the next one


def test_a_clash_greys_rename_and_says_why(window: MainWindow, fs: Path) -> None:
    """Human factors: two signals never become one without a word."""
    assert window.open_file(fs / "W104.yml")
    before = _files(fs)
    dialog = _dialog(window)
    dialog.old.setText("CAN_H")
    dialog.new.setText("CAN_L")
    dialog.list_places()
    assert not dialog.rename_button.isEnabled()
    assert "Nothing can be renamed: CAN_L is already a signal" in dialog.outcome.text()
    assert dialog.rename() is False
    assert _files(fs) == before


def test_rename_reads_the_project_again_and_writes_nothing_when_it_changed(
    window: MainWindow, fs: Path
) -> None:
    assert window.open_file(fs / "W101.yml")
    dialog = _dialog(window)
    dialog.old.setText("+BAT")
    dialog.new.setText("+28V_BAT")
    dialog.list_places()
    text = (fs / "W203.yml").read_text(encoding="utf-8")
    (fs / "W203.yml").write_text(text.replace("+BAT", "+BATX"), encoding="utf-8")
    before = _files(fs)
    assert dialog.rename() is False
    assert dialog.outcome.text().startswith(S.SIGREN_CHANGED)
    assert "W203" not in dialog.places.toPlainText()
    assert _files(fs) == before
    assert dialog.rename_button.isEnabled()  # the new list can be renamed now
