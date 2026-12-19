# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Human factors audit 6, batch K6 (System tab editing).

HF6-09: an arrow key in the Type box of a block or a link opens its list instead of changing the
type, and a type changed in the Properties says so in the status bar. HF6-11: Import list offers
the rename of a block that harness sidecars name (also when the row turns From and To) and, with
*Rename and change the sidecars too*, renames it and the sidecars in one undo step. HF6-18: every
saved change of the requirement IDs says what was saved, so a warning about a typo does not stay
after its correction. EXAMPLE data only."""

from __future__ import annotations

import csv
import io
import shutil
from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from hds.block_import import ListImport, import_list
from hds.block_outputs import LIST_COLUMNS, list_rows
from hds.blocks import FILE_NAME, load_blocks
from hds.cli import main
from hds.example_copy import EXAMPLES
from hds.gui import strings as S
from hds.gui.block_editor import BlockEditor
from hds.gui.block_fields import TypeBox
from hds.gui.import_list_dialog import ImportListDialog
from hds.gui.main_window import MainWindow


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    root = tmp_path / "flatsat"
    shutil.copytree(EXAMPLES / "flatsat", root)
    return root


def _editor(window: MainWindow, folder: Path) -> BlockEditor:
    assert window.open_project(folder)
    editor = window.system.editor
    assert editor is not None
    return editor


# ---- HF6-09 -------------------------------------------------------------------------------------
@pytest.mark.parametrize("key", [Qt.Key.Key_Down, Qt.Key.Key_Up, Qt.Key.Key_Right])
def test_an_arrow_key_in_the_type_box_does_not_change_the_type(
    window: MainWindow, flatsat: Path, key: Qt.Key
) -> None:
    """Fails before the fix: Down, Down, Right turned the OBC into another type."""
    editor = _editor(window, flatsat)
    editor.canvas.select(["block:OBC"])
    box = editor.properties.block_type
    assert isinstance(box, TypeBox)
    box.setFocus()
    QTest.keyClick(box, key)
    box.hidePopup()
    assert editor.diagram.block("OBC").type == "obc"  # type: ignore[union-attr]
    editor.canvas.select(["interface:IF-3"])
    QTest.keyClick(editor.properties.if_type, key)
    editor.properties.if_type.hidePopup()
    assert editor.diagram.interface("IF-3").type == "power"  # type: ignore[union-attr]


def test_a_type_changed_in_the_properties_says_so(window: MainWindow, flatsat: Path) -> None:
    """Fails before the fix: the status bar kept an older line."""
    editor = _editor(window, flatsat)
    editor.canvas.select(["block:OBC"])
    box = editor.properties.block_type
    old = box.currentText()
    n = box.findData("radio")
    box.setCurrentIndex(n)
    box.activated.emit(n)
    assert editor.diagram.block("OBC").type == "radio"  # type: ignore[union-attr]
    assert editor.last_message == S.BLK_TYPE_CHANGED.format(
        name="OBC", old=old, new=box.itemText(n)
    )
    editor.canvas.select(["interface:IF-3"])
    combo = editor.properties.if_type
    was = combo.currentText()
    n = combo.findData("data")
    combo.setCurrentIndex(n)
    combo.activated.emit(n)
    assert editor.last_message == S.BLK_TYPE_CHANGED.format(
        name="IF-3", old=was, new=combo.itemText(n)
    )


# ---- HF6-18 -------------------------------------------------------------------------------------
def test_a_corrected_requirement_id_clears_the_warning(window: MainWindow, flatsat: Path) -> None:
    """Fails before the fix: the warning about SYS-9999 stayed after REQ-FS-010 was saved."""
    editor = _editor(window, flatsat)
    editor.canvas.select(["interface:IF-1"])
    field = editor.properties.if_reqs
    field.setText("SYS-9999")
    field.editingFinished.emit()
    assert "SYS-9999" in editor.last_message and "requirements.csv" in editor.last_message
    field.setText("REQ-FS-010")
    field.editingFinished.emit()
    assert editor.last_message == S.BLK_REQS_SAVED.format(name="IF-1", ids="REQ-FS-010")
    field.setText("")
    field.editingFinished.emit()
    assert editor.last_message == S.BLK_REQS_CLEARED.format(name="IF-1")
    editor.canvas.select(["block:OBC"])
    block = editor.properties.block_reqs
    block.setText("REQ-FS-001, REQ-FS-010")
    block.editingFinished.emit()
    assert editor.last_message == S.BLK_REQS_SAVED.format(name="OBC", ids="REQ-FS-001, REQ-FS-010")


# ---- HF6-11 -------------------------------------------------------------------------------------
TURNED = (("From", "To"), ("From type", "To type"), ("From subsystem", "To subsystem"))


def _renamed_list(folder: Path, old: str, new: str, turn: str = "") -> Path:
    """The list of the diagram with block `old` named `new`, and From and To of link `turn`
    the other way round (as the audit did it: swapped first, then renamed)."""
    rows = [list(r) for r in list_rows(load_blocks(folder / FILE_NAME))]
    head = list(LIST_COLUMNS)
    for r in rows:
        for col in ("From", "To"):
            if r[head.index(col)] == old:
                r[head.index(col)] = new
        if r[0] == turn:
            for a, b in TURNED:
                r[head.index(a)], r[head.index(b)] = r[head.index(b)], r[head.index(a)]
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(head)
    w.writerows(rows)
    path = folder.parent / "renamed.csv"
    path.write_text(buf.getvalue(), encoding="utf-8")
    return path


def test_a_rename_with_a_turned_row_is_still_a_rename(flatsat: Path) -> None:
    """Fails before the fix: TRX-A was added as a new block and TRX stayed."""
    d = load_blocks(flatsat / FILE_NAME)
    path = _renamed_list(flatsat, "TRX", "TRX-A", turn="IF-2")
    held = import_list(d, path, flatsat)
    assert held.held and held.held[0][:2] == ("TRX", "TRX-A")
    assert held.after.block("TRX-A") is None and not held.added
    done = import_list(d, path, flatsat, carry=True)
    assert done.renames == (("TRX", "TRX-A"),) and not done.held
    assert done.after.block("TRX") is None and done.after.block("TRX-A") is not None
    assert done.files is not None and "W101.meta.yaml" in done.files.files
    assert "IF-2" in done.swapped
    text = "\n".join(done.lines())
    assert "renamed: block TRX -> TRX-A" in text and "and in the sidecars" in text
    assert "mates_device: TRX" in (flatsat / "W101.meta.yaml").read_text(encoding="utf-8")


def test_the_window_offers_the_rename_and_applies_it_with_the_sidecars(
    window: MainWindow, flatsat: Path, monkeypatch: pytest.MonkeyPatch, qtbot: object
) -> None:
    editor = _editor(window, flatsat)
    path = _renamed_list(flatsat, "TRX", "TRX-A")
    shown: list[ImportListDialog] = []

    def ask(_parent, plan):  # type: ignore[no-untyped-def]
        dialog = ImportListDialog(plan, editor)
        qtbot.addWidget(dialog)  # type: ignore[attr-defined]
        shown.append(dialog)
        assert dialog.carry.isChecked() and not dialog.carry.isHidden()
        assert "renamed: block TRX -> TRX-A" in dialog.changes.toPlainText()
        dialog.carry.setChecked(False)  # off: offered only
        assert "rename offered: block TRX -> TRX-A" in dialog.changes.toPlainText()
        dialog.carry.setChecked(True)
        return dialog.chosen

    monkeypatch.setattr("hds.gui.block_editor_actions.ask_import", ask)
    assert editor.import_list(path)
    assert editor.diagram.block("TRX-A") is not None and editor.diagram.block("TRX") is None
    meta = flatsat / "W101.meta.yaml"
    assert "mates_device: TRX-A" in meta.read_text(encoding="utf-8")
    editor.undo_stack.undo()  # one step takes the diagram and the sidecars back
    assert editor.diagram.block("TRX") is not None
    assert "mates_device: TRX\n" in meta.read_text(encoding="utf-8")
    assert shown and isinstance(shown[0].chosen, ListImport)


def test_the_command_line_carries_the_rename_with_a_flag(flatsat: Path) -> None:
    path = _renamed_list(flatsat, "TRX", "TRX-A")
    assert main(["blocks", "import-list", str(path), str(flatsat)]) == 3  # offered, held back
    assert load_blocks(flatsat / FILE_NAME).block("TRX") is not None
    assert main(["blocks", "import-list", str(path), str(flatsat), "--carry-renames"]) == 0
    assert load_blocks(flatsat / FILE_NAME).block("TRX-A") is not None
    assert "mates_device: TRX-A" in (flatsat / "W101.meta.yaml").read_text(encoding="utf-8")
