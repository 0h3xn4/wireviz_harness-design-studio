# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Human factors audit 10 (R238), batches B1 (rest), B2 and B6: the confirm boxes and small
Workbench problems of the AIT and SE days on 6.41.1 (`audit/hf10/HF10-findings.md`).

- HF10-06: Ctrl+E (Export…) did nothing while the focus was in an Inspector field on Linux.
- HF10-12: Enter on the confirm box of Types (Edit) and Team standards (Apply) picked Cancel.
- HF10-15: Save this config as standard named no file; HF10-16: *No standard in this folder yet*
  stayed after Change folder… found one.
- HF10-07: Find opened again with the same text: Enter showed the second row.
- HF10-10: the YAML note said Quote them writes each word "as its line says", but the line said
  only `010 is read as 8`.
- HF10-11: *PDF for print* started unticked for a harness whose last export wrote a PDF.
- HF10-19: the underlined letter of a menu entry with a submenu only made it active.

Each test fails before its fix. EXAMPLE data only (copies of the flatsat example)."""

from __future__ import annotations

import json
import shutil
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import make_active  # the conftest of tests/gui (its folder is on sys.path)
from PySide6.QtCore import QEvent, QPoint, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLineEdit, QMenu, QMessageBox

from hds import standards as st
from hds.example_copy import EXAMPLES
from hds.gui import strings as S
from hds.gui.export_dialog import ExportDialog
from hds.gui.main_window import MainWindow
from hds.gui.standards_dialog import StandardsDialog
from hds.gui.types_dialog import TypesDialog
from hds.gui.yaml_words_note import words_lines
from hds.yaml_words import harness_words


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    root = tmp_path / "flatsat"
    shutil.copytree(EXAMPLES / "flatsat", root, ignore=shutil.ignore_patterns("inputs"))
    return root


def _answer_box(
    monkeypatch: pytest.MonkeyPatch, press: Callable[[QMessageBox], None]
) -> list[QMessageBox]:
    """Answer each next message box with `press` (shown, so that its default button takes
    Enter, but without an event loop of its own); returns the boxes."""
    seen: list[QMessageBox] = []

    def answer(box: QMessageBox) -> int:
        box.show()
        seen.append(box)
        press(box)
        box.hide()
        return 0

    monkeypatch.setattr(QMessageBox, "exec", answer)
    return seen


def _enter(box: QMessageBox) -> None:
    QTest.keyClick(box, Qt.Key.Key_Return)


def _plain(text: str) -> str:
    return text.replace("&", "")


# ---- HF10-06: Ctrl+E from an Inspector field -----------------------------------------------------
def _inspector_text_field(window: MainWindow, flatsat: Path) -> QLineEdit:
    assert window.open_file(flatsat / "W104.yml")
    window.store.select(["conn:ADCS_J2"])
    QApplication.processEvents()
    fields = [e for e in window.inspector.editors.values() if isinstance(e, QLineEdit)]
    assert fields
    return fields[0]


def test_ctrl_e_in_an_inspector_field_is_left_to_the_window(
    window: MainWindow, flatsat: Path
) -> None:
    """A text field on X11 takes Ctrl+E as "end of line" in its ShortcutOverride; the field
    keys of the Inspector hand it back to the window (End still goes to the end)."""
    field = _inspector_text_field(window, flatsat)
    keys = window.inspector._keys
    ctrl_e = QKeyEvent(
        QEvent.Type.ShortcutOverride, Qt.Key.Key_E, Qt.KeyboardModifier.ControlModifier
    )
    ctrl_e.accept()  # as the text field of X11 does
    assert keys.eventFilter(field, ctrl_e)
    assert not ctrl_e.isAccepted()  # the shortcut of the window runs: Export…
    end = QKeyEvent(QEvent.Type.ShortcutOverride, Qt.Key.Key_End, Qt.KeyboardModifier.NoModifier)
    end.accept()
    assert not keys.eventFilter(field, end) and end.isAccepted()  # the key of the field


def test_ctrl_e_in_an_inspector_field_opens_export(
    window: MainWindow, flatsat: Path, qtbot: Any
) -> None:
    field = _inspector_text_field(window, flatsat)
    field.setFocus()
    make_active(qtbot, field)
    QTest.keyClick(field, Qt.Key.Key_E, Qt.KeyboardModifier.ControlModifier)
    dialog = window.dialogs.get("export")
    assert isinstance(dialog, ExportDialog)
    qtbot.waitUntil(dialog.isVisible)
    dialog.close()


# ---- HF10-12: Enter on the confirm boxes --------------------------------------------------------
def _types(flatsat: Path, qtbot: Any, section: str) -> TypesDialog:
    dialog = TypesDialog(flatsat, flatsat / "config")
    qtbot.addWidget(dialog)
    dialog.show()
    dialog.section.setCurrentIndex(dialog.section.findData(section))
    return dialog


def _choose(dialog: TypesDialog, key: str) -> None:
    rows = [dialog.table.item(n, 0).text() for n in range(dialog.table.rowCount())]
    dialog.table.setCurrentCell(rows.index(key), 0)


def _types_json(flatsat: Path) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(
        (flatsat / "config" / "types.json").read_text(encoding="utf-8")
    )
    return data


def test_enter_on_the_confirm_box_of_a_category_edit_writes_types_json(
    flatsat: Path, qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The SE day, S12: Types > Edit *discrete*, Category signal, Enter (OK), Enter: the change
    is written (it was *Nothing changed.*)."""
    dialog = _types(flatsat, qtbot, "interface_types")
    _choose(dialog, "discrete")
    entry = dialog.selected()
    assert entry is not None
    dialog.ask_entry = lambda _x: replace(entry, category="signal")  # type: ignore[method-assign]
    boxes = _answer_box(monkeypatch, _enter)
    assert dialog.edit()
    assert len(boxes) == 1
    default = boxes[0].defaultButton()
    assert default is not None and _plain(default.text()) == "Change"
    assert default.text() == S.TYPES_CONFIRM == "&Change"  # Alt+C too
    assert _types_json(flatsat)["interface_types"]["discrete"]["category"] == "signal"
    assert dialog.outcome.text() != S.TYPES_CANCELLED


def test_enter_on_the_confirm_box_of_a_remove_or_rename_changes_nothing(
    flatsat: Path, qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A rename or a remove changes the harnesses and files of the project: Cancel stays the
    default there, so Enter, Enter never removes a type."""
    dialog = _types(flatsat, qtbot, "interface_types")
    before = (flatsat / "config" / "types.json").read_bytes()
    _choose(dialog, "discrete")
    dialog.ask_text = lambda *_a: "discrete2"  # type: ignore[method-assign]
    boxes = _answer_box(monkeypatch, _enter)
    assert not dialog.rename()
    assert dialog.outcome.text() == S.TYPES_CANCELLED
    _choose(dialog, "discrete")
    dialog.ask_replacement = lambda *_a: "data"  # type: ignore[method-assign]
    assert not dialog.remove()
    assert dialog.outcome.text() == S.TYPES_CANCELLED
    assert len(boxes) == 2
    assert all(b.defaultButton() is b.button(QMessageBox.StandardButton.Cancel) for b in boxes)
    assert (flatsat / "config" / "types.json").read_bytes() == before
    assert not dialog.safe_plan  # set only while the box of a safe change asks


def _standards(qtbot: Any, config: Path, folder: Path) -> StandardsDialog:
    dialog = StandardsDialog(lambda: config, None)
    qtbot.addWidget(dialog)
    dialog.ask_folder = lambda _t: folder  # type: ignore[method-assign]
    assert dialog.change_folder()
    return dialog


def test_enter_on_apply_writes_the_goals_of_the_team(
    flatsat: Path, tmp_path: Path, qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The SE day, S13: on the second seat, Apply to this config…, Enter: proposal.json is
    written (it was *Nothing written.*). Replace the files that differ too is never the
    default."""
    folder = tmp_path / "standards"
    st.apply(st.save_plan(flatsat / "config", folder, "Flatsat team"))
    seat2 = tmp_path / "seat2" / "config"
    shutil.copytree(flatsat / "config", seat2)
    (seat2 / "proposal.json").unlink()
    types = json.loads((seat2 / "types.json").read_text(encoding="utf-8"))
    differs = json.dumps(types, indent=1)  # one file that differs and stays
    (seat2 / "types.json").write_text(differs, encoding="utf-8")
    dialog = _standards(qtbot, seat2, folder)
    dialog.select("Flatsat team")
    boxes = _answer_box(monkeypatch, _enter)
    assert dialog.apply(), dialog.outcome.text()
    assert (seat2 / "proposal.json").is_file()
    assert (seat2 / "types.json").read_text(encoding="utf-8") == differs
    default = boxes[0].defaultButton()
    assert default is not None and default.text() == S.STD_CONFIRM == "&Write"
    assert _plain(S.STD_REPLACE_TOO) in [_plain(b.text()) for b in boxes[0].buttons()]
    assert not dialog.safe_plan


def test_enter_on_the_replace_question_of_save_keeps_the_standard(
    flatsat: Path, tmp_path: Path, qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path / "standards"
    dialog = _standards(qtbot, flatsat / "config", folder)
    dialog.ask_save = lambda: ("Flatsat team", "1", "")  # type: ignore[method-assign]
    assert dialog.save()
    dialog.ask_save = lambda: ("Flatsat team", "2", "")  # type: ignore[method-assign]
    boxes = _answer_box(monkeypatch, _enter)
    assert not dialog.save()  # it would replace the standard: Cancel is the default
    assert boxes[0].defaultButton() is boxes[0].button(QMessageBox.StandardButton.Cancel)
    found = st.find(folder, "Flatsat team")
    assert found is not None and found.version == "1"


# ---- HF10-15 and HF10-16: the lines of Team standards -------------------------------------------
def test_save_names_the_files_it_wrote(flatsat: Path, tmp_path: Path, qtbot: Any) -> None:
    dialog = _standards(qtbot, flatsat / "config", tmp_path / "standards")
    dialog.ask_save = lambda: ("Flatsat team", "1", "")  # type: ignore[method-assign]
    assert dialog.save()
    text = dialog.outcome.text()
    assert text.startswith("Saved the standard Flatsat team in ")
    named = text.split(": ", 1)[1].rstrip(".").split(", ")
    assert "proposal.json" in named and "types.json" in named
    assert not any(n.startswith("Flatsat team/") for n in named)


def test_the_no_standard_line_goes_when_change_folder_finds_one(
    flatsat: Path, tmp_path: Path, qtbot: Any
) -> None:
    shared = tmp_path / "shared"
    st.apply(st.save_plan(flatsat / "config", shared, "Flatsat team"))
    dialog = _standards(qtbot, flatsat / "config", tmp_path / "empty")
    assert dialog.outcome.text() == S.STD_NONE
    dialog.ask_folder = lambda _t: shared  # type: ignore[method-assign]
    assert dialog.change_folder()
    assert dialog.table.rowCount() == 1
    assert dialog.outcome.text() == ""


# ---- HF10-07: Find opened again starts at the first row -----------------------------------------
def test_find_opened_again_with_the_same_text_shows_the_first_row(
    window: MainWindow, flatsat: Path
) -> None:
    assert window.open_file(flatsat / "W104.yml")
    finder = window.show_find()
    finder.text.setText("ADCS_J2")
    assert finder.results.count() > 1
    shown: list[list[str]] = []
    finder.show_items.connect(shown.append)
    QTest.keyClick(finder.text, Qt.Key.Key_Return)
    first = shown[-1]
    finder.close()
    finder = window.show_find()
    assert finder.text.text() == "ADCS_J2"
    QTest.keyClick(finder.text, Qt.Key.Key_Return)
    assert shown[-1] == first  # it was the second row (Pin ADCS_J2:1)
    assert finder.results.currentRow() == 0
    QTest.keyClick(finder.text, Qt.Key.Key_Return)  # Enter again steps on, as before
    assert finder.results.currentRow() == 1
    finder.close()


# ---- HF10-10: the line of the YAML note says what Quote them writes -----------------------------
def test_each_line_of_the_yaml_note_says_what_quote_them_writes() -> None:
    text = "connectors:\n  X1: {type: Relay header, pinlabels: [NO, NC], pins: [1, 010]}\n"
    lines = words_lines(harness_words(text, "relay.yml"), short=True)
    assert "X1 pinlabels: NO is read as false; Quote them writes 'NO'" in lines
    assert "X1 pins: 010 is read as 8; Quote them writes 10" in lines
    assert "as its line above says" in S.QUOTE_TEXT


# ---- HF10-11: PDF for print as the last export of the harness -----------------------------------
def test_export_ticks_pdf_for_print_when_the_last_export_wrote_one(
    window: MainWindow, flatsat: Path
) -> None:
    from hds.export import export_harness

    export_harness(flatsat / "W104.yml", flatsat / "out", pdf=True)
    assert (flatsat / "out" / "W104.pdf").is_file()
    assert window.open_file(flatsat / "W104.yml")
    dialog = window.show_export()
    assert dialog.folder.folder() == flatsat / "out"
    assert dialog.pdf_option.pdf
    assert not dialog.pdf_option.remembered()  # not remembered for the other harnesses
    dialog.close()
    assert window.open_file(flatsat / "W201.yml")  # never exported: the remembered tick
    dialog = window.show_export()
    assert not dialog.pdf_option.pdf
    dialog.close()


# ---- HF10-19: the underlined letter of a submenu entry, then a letter of the submenu ------------
def _menu(qtbot: Any) -> tuple[QMenu, QMenu, QMenu]:
    menu = QMenu()
    qtbot.addWidget(menu)
    menu.addAction("Add block")
    high = menu.addMenu("&Highlight")
    high.addAction("Harness kind")
    high.addAction("Interface type")
    kinds = menu.addMenu("&Type of a new link")
    for name in ("power", "data", "discrete"):
        kinds.addAction(name)
    menu.addAction("Types of the project…")
    menu.popup(QPoint(10, 10))
    qtbot.waitUntil(menu.isVisible)
    return menu, high, kinds


def test_the_underlined_letter_then_a_letter_of_its_submenu_goes_into_it(qtbot: Any) -> None:
    """The SE day, step 2: Alt+G, T, D (D of *data*): the submenu opens and D goes to *data*;
    before, D went nowhere."""
    menu, _high, kinds = _menu(qtbot)
    make_active(qtbot, menu)
    QTest.keyClicks(menu, "t")
    assert menu.activeAction() is kinds.menuAction()
    assert not kinds.isVisible()  # T alone still only makes it active
    QTest.keyClicks(menu, "d")
    assert kinds.isVisible()
    active = kinds.activeAction()
    assert active is not None and active.text() == "data"
    menu.close()


def test_letters_that_go_on_in_the_menu_still_go_to_its_entries(qtbot: Any) -> None:
    menu, high, kinds = _menu(qtbot)
    make_active(qtbot, menu)
    QTest.keyClicks(menu, "Hi")  # Hi is Highlight: H opens no submenu
    assert menu.activeAction() is high.menuAction()
    assert not high.isVisible() and not kinds.isVisible()
    menu.close()
    qtbot.waitUntil(lambda: not menu.isVisible())
    menu.popup(QPoint(10, 10))
    qtbot.waitUntil(menu.isVisible)
    make_active(qtbot, menu)
    QTest.keyClicks(menu, "types")  # Types of the project… is reached by its letters
    active = menu.activeAction()
    assert active is not None and active.text() == "Types of the project…"
    assert not kinds.isVisible()
    menu.close()
