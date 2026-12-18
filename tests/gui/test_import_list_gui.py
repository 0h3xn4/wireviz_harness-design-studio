# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Diagram > Import list… of the System tab (roadmap R62): the changes show first, *Remove what
the file does not list* is off, Apply makes the import one undo step saved at once (with
`.bak`), Cancel changes nothing, and a file that is no list is said in the status bar. The names
are EXAMPLE data."""

from __future__ import annotations

import csv
import io
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

from hds.block_import import ListImport
from hds.block_outputs import LIST_COLUMNS, list_rows
from hds.blocks import FILE_NAME, load_blocks
from hds.gui import strings as S
from hds.gui.block_editor import BlockEditor
from hds.gui.import_list_dialog import ImportListDialog

SMALL = """\
format: 1
title: Import (EXAMPLE)
subsystems:
  Avionics: {x: 0, y: 0, width: 420, height: 200}
blocks:
  OBC: {type: flight, models: [FM], subsystem: Avionics, x: 30, y: 60, width: 150, height: 60}
  PCDU: {type: flight, models: [FM], x: 600, y: 60, width: 150, height: 60}
  SCOE: {type: egse, x: 600, y: 300, width: 150, height: 60}
interfaces:
- {id: IF-1, from: OBC, to: PCDU, name: 28 V power, type: power}
- {id: IF-2, from: SCOE, to: OBC, name: TM/TC, type: data}
"""


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    out = tmp_path / "project"
    out.mkdir()
    (out / FILE_NAME).write_text(SMALL, encoding="utf-8")
    return out


def _open(folder: Path, qtbot: object) -> BlockEditor:
    window = BlockEditor(folder, lock_files=False)
    qtbot.addWidget(window)  # type: ignore[attr-defined]
    window.load()
    window.resize(1300, 800)
    window.show()
    QApplication.processEvents()
    return window


def _list(folder: Path, drop: str = "") -> Path:
    """The list of the diagram with a new block STR and its link, without the row `drop`."""
    rows = [list(r) for r in list_rows(load_blocks(folder / FILE_NAME)) if r[0] != drop]
    new = dict.fromkeys(LIST_COLUMNS, "")
    new.update(
        {"From": "OBC", "To": "STR", "To type": "flight unit", "To subsystem": "Avionics",
         "Interface": "RS422 attitude", "Interface type": "data"}
    )  # fmt: skip
    rows.append([new[c] for c in LIST_COLUMNS])
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(LIST_COLUMNS)
    w.writerows(rows)
    path = folder.parent / "list.csv"
    path.write_text(buf.getvalue(), encoding="utf-8")
    return path


def test_the_menu_has_import_list_next_to_export_list(folder: Path, qtbot: object) -> None:
    window = _open(folder, qtbot)
    menu = list(window.MENU)
    assert menu.index("import_list") == menu.index("export_list") + 1
    assert window.actions_["import_list"].text() == "Import list…"


def test_the_dialog_shows_the_changes_and_removal_is_off(folder: Path, qtbot: object) -> None:
    window = _open(folder, qtbot)
    path = _list(folder, drop="IF-2")
    from hds.block_import import plan_import, read_list

    rows = read_list(path)
    dialog = ImportListDialog(lambda r: plan_import(window.diagram, rows, folder, r), window)
    qtbot.addWidget(dialog)  # type: ignore[attr-defined]
    assert not dialog.remove.isChecked()
    text = dialog.changes.toPlainText()
    assert "added: STR" in text and "stays, not in the file (2): SCOE, IF-2" in text
    assert "removed" not in text and dialog.apply_button.isEnabled()
    dialog.remove.setChecked(True)  # each removal shows before anything changes
    text = dialog.changes.toPlainText()
    assert "removed: SCOE" in text and "removed: IF-2" in text
    assert dialog.chosen.remove and "removed" in dialog.head.text()


def test_apply_is_one_undo_step_saved_at_once(
    folder: Path, qtbot: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    window = _open(folder, qtbot)
    before = (folder / FILE_NAME).read_text(encoding="utf-8")
    seen: list[ListImport] = []

    def ask(plan: object) -> ListImport:
        result = plan(False)  # type: ignore[operator]
        seen.append(result)
        return result  # type: ignore[no-any-return]

    monkeypatch.setattr(window, "ask_import_list", ask)
    assert window.import_list(_list(folder, drop="IF-2"))
    assert window.diagram.block("STR") is not None and window.diagram.interface("IF-2")
    assert window.canvas.selected == ["block:STR"]
    on_disk = load_blocks(folder / FILE_NAME)
    assert on_disk.block("STR") is not None
    assert (folder / f"{FILE_NAME}.bak").read_text(encoding="utf-8") == before
    assert "Imported list.csv: 2 added" in window.last_message
    window.undo_stack.undo()  # one undo takes it all back
    assert window.diagram.block("STR") is None
    assert load_blocks(folder / FILE_NAME).block("STR") is None
    assert seen and not seen[0].remove


def test_cancel_and_a_file_that_is_no_list_change_nothing(
    folder: Path, qtbot: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    window = _open(folder, qtbot)
    before = window.diagram
    monkeypatch.setattr(window, "ask_import_list", lambda plan: None)
    assert not window.import_list(_list(folder))
    assert window.diagram == before and not window.undo_stack.canUndo()
    bad = folder.parent / "notes.csv"
    bad.write_text("Name,Value\n", encoding="utf-8")
    assert not window.import_list(bad)
    assert window.last_message.startswith(S.BLK_IMPORT_LIST_FAILED.split("{")[0])
    # a list that changes nothing says so and asks nothing
    monkeypatch.setattr(window, "ask_import_list", BlockEditor.ask_import_list.__get__(window))
    same = folder.parent / "same.csv"
    from hds.block_outputs import write_list

    write_list(window.diagram, same)
    assert not window.import_list(same)
    assert "nothing in the diagram changes" in window.last_message
