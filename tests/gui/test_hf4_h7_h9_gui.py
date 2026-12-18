# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""HF4 batches H7, H8 and H9 in the Workbench (R-HF-64 to R-HF-69).

- H7: Add connector from a device entry names it `PCDU_J4` with its mates (HF4-05); File > New
  with a project on the System tab takes its config and library (HF4-19); the project update
  leaves a `differs` connector unticked (HF4-09).
- H8: typing in a "several values" field and erasing it changes nothing (HF4-10); a folded
  subsystem is marked in the Subsystem choice and unfolds when blocks move into it (HF4-13);
  `1.200` and `2.000` are refused with both readings (HF4-14).
- H9: the start card names Block diagram…, the Diagram menu offers Create diagram before a
  diagram, one name for the Types window, and actions with nothing to act on are greyed (HF4-21).

All values are EXAMPLE data."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

from hds.blocks import FILE_NAME
from hds.gui import strings as S
from hds.gui.add_connector_dialog import AddConnectorDialog
from hds.gui.block_editor import BlockEditor
from hds.gui.block_fields import parse_value
from hds.gui.main_window import MainWindow

ROOT = Path(__file__).resolve().parents[2]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"

TYPES = {
    "block_types": {
        "flight": {"fields": [{"name": "Power", "unit": "W", "kind": "number", "sum": True}]}
    },
}
DIAGRAM = """\
format: 1
subsystems:
  Avionics: {x: 0, y: 0, width: 500, height: 200}
  AOCS: {x: 0, y: 400, width: 300, height: 200, folded: true}
blocks:
  OBC: {type: flight, models: [FM], subsystem: Avionics, fields: {Power: 5},
    x: 30, y: 60, width: 150, height: 60}
  PCDU: {type: flight, models: [FM, EM], fields: {Power: 7}, notes: Main bus,
    x: 600, y: 60, width: 150, height: 60}
  RW1: {type: flight, subsystem: AOCS, x: 30, y: 460, width: 150, height: 60}
interfaces:
- {id: IF-1, from: OBC, to: PCDU, name: 28 V power, type: power}
"""


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    out = tmp_path / "project"
    (out / "config").mkdir(parents=True)
    (out / FILE_NAME).write_text(DIAGRAM, encoding="utf-8")
    (out / "config" / "types.json").write_text(json.dumps(TYPES), encoding="utf-8")
    return out


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    out = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, out)
    return out


def _editor(folder: Path, qtbot: object) -> BlockEditor:
    editor = BlockEditor(folder, lock_files=False)
    qtbot.addWidget(editor)  # type: ignore[attr-defined]
    editor.load()
    editor.show()
    QApplication.processEvents()
    return editor


# ---- H7 --------------------------------------------------------------------------------------
def test_add_connector_from_a_device_entry_gives_its_mates(
    window: MainWindow, flatsat: Path
) -> None:
    """HF4-05: picking PCDU:J4 names the connector PCDU_J4 and says what it plugs into."""
    assert window.open_file(flatsat / "W101.yml")
    window.actions_["add_connector"].trigger()
    dialog = window.dialogs["add_connector"]
    assert isinstance(dialog, AddConnectorDialog)
    dialog.source.setCurrentIndex(dialog.source.findData("PCDU:J4"))
    assert dialog.name.text() == "PCDU_J4"
    assert "plugs into PCDU J4" in dialog.part_note.text()
    assert dialog.submit() == "PCDU_J4"
    meta = window.store.doc.meta.connector("PCDU_J4")
    assert (meta.mates_device, meta.mates_connector) == ("PCDU", "J4")


def test_file_new_with_a_project_open_takes_its_config(window: MainWindow, flatsat: Path) -> None:
    """HF4-19: File > New after Open project: the library of the project is there."""
    assert window.open_project(flatsat)
    assert window.open_file(flatsat / "W101.yml")
    window.ask_unsaved = lambda: "discard"  # type: ignore[method-assign]
    assert window.new_file()
    assert window.config_dir == flatsat / "config"
    assert window.project_folder() == flatsat.resolve()
    assert window.connector_library() is not None
    assert "flatsat" in window.statusBar().currentMessage()


# ---- H8 --------------------------------------------------------------------------------------
def test_typing_and_erasing_a_several_values_field_changes_nothing(
    folder: Path, qtbot: object
) -> None:
    """HF4-10: "5", Backspace, leave: each block keeps its own Power."""
    editor = _editor(folder, qtbot)
    editor.canvas.select(["block:OBC", "block:PCDU"])
    page = editor.properties.several_page
    steps = editor.undo_stack.count()
    edit = page.fields.edits["Power"]
    edit.setText("")
    edit.setModified(True)  # typed and erased again
    edit.editingFinished.emit()
    assert editor.undo_stack.count() == steps
    assert dict(editor.diagram.block("OBC").fields) == {"Power": 5}  # type: ignore[union-attr]
    assert dict(editor.diagram.block("PCDU").fields) == {"Power": 7}  # type: ignore[union-attr]
    assert editor.last_message.startswith("Nothing changed: Power")
    page = editor.properties.several_page
    page.notes.setText("")
    page.notes.setModified(True)
    page.notes.editingFinished.emit()
    assert editor.undo_stack.count() == steps
    assert editor.diagram.block("PCDU").notes == "Main bus"  # type: ignore[union-attr]
    # the explicit way takes the value away from all, in one undo step
    page.fields.clear_on_all("Power")
    assert editor.undo_stack.count() == steps + 1
    assert dict(editor.diagram.block("OBC").fields) == {}  # type: ignore[union-attr]
    assert dict(editor.diagram.block("PCDU").fields) == {}  # type: ignore[union-attr]
    editor.properties.several_page.clear_notes()
    assert editor.diagram.block("PCDU").notes is None  # type: ignore[union-attr]


def test_a_folded_subsystem_is_marked_and_unfolds_when_blocks_move_in(
    folder: Path, qtbot: object
) -> None:
    """HF4-13: the blocks moved into AOCS stay in view."""
    editor = _editor(folder, qtbot)
    editor.canvas.select(["block:OBC", "block:PCDU"])
    page = editor.properties.several_page
    index = page.subsystem.findData("AOCS")
    assert page.subsystem.itemText(index) == S.FOLDED_CHOICE.format(name="AOCS")
    steps = editor.undo_stack.count()
    page.subsystem.activated.emit(index)
    d = editor.diagram
    assert d.block("OBC").subsystem == "AOCS"  # type: ignore[union-attr]
    assert not d.subsystem("AOCS").folded  # type: ignore[union-attr]
    assert editor.undo_stack.count() == steps + 1  # one undo step
    assert "AOCS was folded: unfolded" in editor.last_message
    editor.undo()
    assert editor.diagram.subsystem("AOCS").folded  # type: ignore[union-attr]
    assert editor.diagram.block("OBC").subsystem == "Avionics"  # type: ignore[union-attr]
    # one block: its Properties page does the same
    editor.canvas.select(["block:PCDU"])
    props = editor.properties
    combo = props.block_parent
    index = combo.findData("AOCS")
    assert combo.itemText(index) == S.FOLDED_CHOICE.format(name="AOCS")
    combo.setCurrentIndex(index)
    combo.activated.emit(index)
    assert editor.diagram.block("PCDU").subsystem == "AOCS"  # type: ignore[union-attr]
    assert not editor.diagram.subsystem("AOCS").folded  # type: ignore[union-attr]
    assert "unfolded" in editor.last_message


@pytest.mark.parametrize("text", ["1.200", "2.000", "-12.500", "1.200 W"])
def test_a_thousands_point_is_refused_with_both_readings(text: str) -> None:
    """HF4-14: 1.200 W from a German data sheet is 1200 W, not 1.2 W."""
    with pytest.raises(ValueError, match="1200|2000|12500"):
        parse_value(text, True, "W")


@pytest.mark.parametrize(("text", "value"), [("0.125", 0.125), ("1.125", 1.125), ("12.5", 12.5)])
def test_decimals_stay(text: str, value: float) -> None:
    assert parse_value(text, True, "W") == value


# ---- H9 --------------------------------------------------------------------------------------
def test_the_start_card_names_both_ways_in() -> None:
    assert "Block diagram…" in S.START_FIRST and "empty folder" in S.START_FIRST


def test_the_diagram_menu_offers_create_diagram_before_a_diagram(
    window: MainWindow, tmp_path: Path
) -> None:
    empty = tmp_path / "new project"
    empty.mkdir()
    assert not window.diagram_menu.menuAction().isVisible()  # an empty window stays small
    window.open_project(empty)
    QApplication.processEvents()
    assert window.diagram_menu.menuAction().isVisible()
    window._fill_diagram_menu()
    texts = [a.text() for a in window.diagram_menu.actions() if a.text()]
    assert texts == [S.SYS_CREATE, S.ACTIONS["types"][0]]
    create = next(a for a in window.diagram_menu.actions() if a.text() == S.SYS_CREATE)
    create.trigger()
    assert (empty / FILE_NAME).is_file() and window.system.editor is not None


def test_one_name_for_the_types_window() -> None:
    assert S.BLK_ACTIONS["types"][0] == S.ACTIONS["types"][0] == "Types of the project…"


def test_actions_with_nothing_to_act_on_are_greyed(tmp_path: Path, qtbot: object) -> None:
    empty = tmp_path / "p"
    empty.mkdir()
    (empty / FILE_NAME).write_text("format: 1\n", encoding="utf-8")
    editor = _editor(empty, qtbot)
    a = editor.actions_
    for key in ("cut", "copy", "delete", "select_all", "unfold_all", "align_left", "export"):
        assert not a[key].isEnabled(), key
    assert not editor.align_menu.isEnabled() and not editor.highlight_menu.isEnabled()
    assert a["paste"].isEnabled() and a["types"].isEnabled()


def test_selection_turns_the_actions_on(folder: Path, qtbot: object) -> None:
    editor = _editor(folder, qtbot)
    a = editor.actions_
    assert a["select_all"].isEnabled() and a["unfold_all"].isEnabled()
    assert not a["cut"].isEnabled() and not a["align_left"].isEnabled()
    editor.canvas.select(["block:OBC"])
    assert a["cut"].isEnabled() and a["copy"].isEnabled() and a["delete"].isEnabled()
    assert a["align_left"].isEnabled() and editor.align_menu.isEnabled()
    editor.canvas.select(["interface:IF-1"])
    assert a["delete"].isEnabled() and not a["align_left"].isEnabled()
