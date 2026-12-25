# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Update from library (roadmap R4): the library window takes the library version of the selected
connector in one undo step; a connector that matches its entry is left as it is."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication, QMessageBox

from hds.gui.commands import conn_id
from hds.gui.library_window import KEEP, TAKE, LibraryWindow
from hds.gui.main_window import MainWindow

EXAMPLE_LIBRARY = Path(__file__).resolve().parents[1] / "fixtures" / "library"


def _open(window: MainWindow, folder: Path) -> LibraryWindow:
    window.actions_["library"].trigger()
    dialog = window.dialogs["library"]
    assert isinstance(dialog, LibraryWindow)
    dialog.folder.edit.setText(str(folder))
    QApplication.processEvents()
    return dialog


def test_update_from_library_is_one_undo_step(window: MainWindow, tmp_path: Path) -> None:
    lib = tmp_path / "lib"
    shutil.copytree(EXAMPLE_LIBRARY, lib)
    store = window.store
    dialog = _open(window, lib)
    assert not dialog.update_button.isEnabled()  # nothing of the harness is selected
    assert dialog.add_selected() == "J1"
    assert store.doc.meta.connector("J1").library == "dsub9_female"
    assert store.selection == [conn_id("J1")]
    assert dialog.update_button.isEnabled()
    assert dialog.update_selection() == []
    assert store.undo_stack.count() == 1  # it matches: no undo step
    assert "nothing to update" in dialog.outcome.text()

    entry = lib / "dsub9_female.yml"
    text = entry.read_text(encoding="utf-8")
    entry.write_text(text.replace("[PWR, RTN,", "[PWR_28V, RTN,"), encoding="utf-8")
    dialog.refresh()
    taken = dialog.update_selection()
    assert taken == [
        "pin label of pin 1: PWR in the harness, PWR_28V in the library (library changed)"
    ]
    assert store.undo_stack.count() == 2
    assert store.doc.signals("J1")["1"] == "PWR_28V"
    assert dialog.outcome.text().startswith("Updated J1 from the entry dsub9_female:")
    store.undo_stack.undo()
    assert store.doc.signals("J1")["1"] == "PWR"


def test_a_connector_without_a_library_entry_cannot_be_updated(window: MainWindow) -> None:
    store = window.store
    dialog = _open(window, EXAMPLE_LIBRARY)
    store.apply("add", lambda doc: doc.add_connector("X1", "2"))
    store.select([conn_id("X1")])
    assert not dialog.update_button.isEnabled()
    assert dialog.update_selection() is None
    assert "X1 names no library entry" in dialog.outcome.text()
    assert store.undo_stack.count() == 1


def test_update_asks_before_it_overwrites_an_edit_made_here(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R47 (5.3 REQ-LIB-07): a connector changed in the harness since the add is not overwritten
    without a question; the default answer keeps the edit."""
    lib = tmp_path / "lib"
    shutil.copytree(EXAMPLE_LIBRARY, lib)
    store = window.store
    dialog = _open(window, lib)
    assert dialog.add_selected() == "J1"
    store.apply("fix", lambda doc: doc.set_signal("J1", "1", "PWR_FIX"))
    asked: list[tuple[str, str, str, list[str]]] = []

    def answer(take: bool) -> None:
        def ask(cid: str, entry: str, why: str, found: list[str], **_: object) -> str:
            asked.append((cid, entry, why, found))
            return TAKE if take else KEEP

        monkeypatch.setattr(dialog, "confirm_update", ask)

    answer(False)
    count = store.undo_stack.count()
    assert dialog.update_selection() is None
    assert asked[0][:2] == ("J1", "dsub9_female")
    assert "changed in this harness" in asked[0][2]
    assert asked[0][3] == [
        "pin label of pin 1: PWR_FIX in the harness, PWR in the library (changed here)"
    ]
    assert store.doc.signals("J1")["1"] == "PWR_FIX"
    assert store.undo_stack.count() == count
    assert "keeps its edit" in dialog.outcome.text()
    answer(True)
    assert dialog.update_selection()
    assert store.doc.signals("J1")["1"] == "PWR"
    assert store.undo_stack.count() == count + 1


def test_the_question_keeps_the_edit_by_default(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    dialog = _open(window, EXAMPLE_LIBRARY)
    seen: list[tuple[str, str, str]] = []

    def shown(box: QMessageBox) -> int:  # no click: as Esc or closing the box
        seen.append((box.defaultButton().text(), box.escapeButton().text(), box.informativeText()))
        return 0

    monkeypatch.setattr(QMessageBox, "exec", shown)
    assert dialog.confirm_update("J1", "dsub9_female", "why", ["a", "b"]) == KEEP
    assert seen == [("Keep my edit", "Keep my edit", "a\nb")]
