# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Update from library when both sides changed (roadmap R147, the rest of HF3-24): with the
sidecar library_sections each line of the question says which side changed it, and Take library
changes only takes the library's lines and keeps the harness's own in one undo step. Keep my
edit stays the default.

The flatsat devices, harnesses and values are EXAMPLE data, not a real design."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication, QMessageBox

from hds.gui import strings as S
from hds.gui.commands import conn_id
from hds.gui.library_window import MERGE, LibraryWindow
from hds.gui.main_window import MainWindow
from hds.library import entry_sections, load_library

FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def fs(tmp_path: Path) -> Path:
    folder = tmp_path / "fs"
    shutil.copytree(FLATSAT, folder)
    return folder


def _start(window: MainWindow, fs: Path) -> LibraryWindow:
    """W101 open; OBC_J1 got a deliberate fix of the label of pin 3, and the ICD update changed
    the MPN of its library entry: both sides changed."""
    window.open_file(fs / "W101.yml")
    window.activateWindow()
    window.tabs.setCurrentWidget(window.harness_page)
    QApplication.processEvents()
    window.store.apply("fix", lambda doc: doc.set_signal("OBC_J1", "3", "RTN_FIXED"))
    path = fs / "library" / "OBC.yml"
    text = path.read_text(encoding="utf-8")
    assert "mpn: EX-DS09S-BS\n" in text
    path.write_text(text.replace("mpn: EX-DS09S-BS\n", "mpn: EX-DS09S-BS-V4\n", 1), "utf-8")
    dialog = window.show_library()
    QApplication.processEvents()
    assert isinstance(dialog, LibraryWindow)
    window.store.select([conn_id("OBC_J1")])
    return dialog


def test_take_library_changes_only_keeps_the_fix_made_here(
    window: MainWindow, fs: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    dialog = _start(window, fs)
    seen: list[tuple[str, str, list[str], str]] = []

    def shown(box: QMessageBox) -> int:
        buttons = [b.text() for b in box.buttons()]
        seen.append((box.text(), box.informativeText(), buttons, box.defaultButton().text()))
        next(b for b in box.buttons() if b.text() == S.UPDATE_TAKE_CHANGES).click()
        return 0

    monkeypatch.setattr(QMessageBox, "exec", shown)
    count = window.store.undo_stack.count()
    taken = dialog.update_selection()
    ((text, lines, buttons, default),) = seen
    assert "Each line says which side changed it" in text
    assert "The list mixes both changes" not in text
    assert "(library changed)" in lines and "(changed here)" in lines
    assert S.UPDATE_SHOW_ENTRY not in buttons
    assert S.UPDATE_TAKE_LIBRARY in buttons and default == S.UPDATE_KEEP_EDIT
    assert taken and all("(library changed)" in t for t in taken)
    doc = window.store.doc
    assert doc.connectors["OBC_J1"]["mpn"] == "EX-DS09S-BS-V4"
    assert doc.signals("OBC_J1")["3"] == "RTN_FIXED"
    entry = load_library(fs / "library").find("OBC:J1")
    assert doc.meta.connector("OBC_J1").library_sections == entry_sections(entry)
    assert window.store.undo_stack.count() == count + 1
    assert "Kept the lines changed in this harness: 1 in OBC_J1." in dialog.outcome.text()
    window.store.undo_stack.undo()
    assert window.store.doc.connectors["OBC_J1"]["mpn"] == "EX-DS09S-BS"
    assert window.store.doc.signals("OBC_J1")["3"] == "RTN_FIXED"


def test_the_question_still_keeps_the_edit_by_default(
    window: MainWindow, fs: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    dialog = _start(window, fs)
    monkeypatch.setattr(QMessageBox, "exec", lambda box: 0)  # no click: as Esc
    count = window.store.undo_stack.count()
    assert dialog.update_selection() is None
    assert window.store.doc.connectors["OBC_J1"]["mpn"] == "EX-DS09S-BS"
    assert window.store.undo_stack.count() == count


def test_several_connectors_can_take_the_library_changes_only(
    window: MainWindow, fs: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    dialog = _start(window, fs)
    window.store.apply("fix", lambda doc: doc.set_signal("TRX_J1", "3", "RTN_B"))
    path = fs / "library" / "TRX.yml"
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace("mpn: EX-DS09S-BS\n", "mpn: EX-DS09S-BS-V4\n", 1), "utf-8")
    dialog.refresh()
    asked: list[bool] = []

    def ask(asks: list[tuple[str, str, str, list[str]]], *, can_merge: bool = False) -> str:
        asked.append(can_merge)
        return MERGE

    monkeypatch.setattr(dialog, "confirm_updates", ask)
    window.store.select([conn_id("OBC_J1"), conn_id("TRX_J1")])
    assert dialog.update_selection()
    assert asked == [True]
    doc = window.store.doc
    assert [doc.connectors[c]["mpn"] for c in ("OBC_J1", "TRX_J1")] == ["EX-DS09S-BS-V4"] * 2
    assert (doc.signals("OBC_J1")["3"], doc.signals("TRX_J1")["3"]) == ("RTN_FIXED", "RTN_B")
