# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""A rename carries through the project in the Workbench (roadmap R43): a block renamed on the
System tab, a connector renamed in the Inspector and a harness saved under a new name show the
list of the other sidecars that name them, then *Change them too* or *Only here*. Nothing
changes before the list was shown; Undo of a block rename writes the sidecars back; the partner
of a renamed connector follows at the save. EXAMPLE data only (tests/fixtures/inline)."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication, QLineEdit

from hds.gui import strings as S
from hds.gui.block_editor import BlockEditor
from hds.gui.carry_dialog import MAX_LINES, carry_text
from hds.gui.commands import conn_id
from hds.gui.main_window import MainWindow
from hds.meta import load_meta
from hds.project_rename import Plan, plan_device

FIX = Path(__file__).resolve().parents[1] / "fixtures" / "inline"


@pytest.fixture
def project(tmp_path: Path) -> Path:
    folder = tmp_path / "project"
    shutil.copytree(FIX, folder)
    return folder


class Asked:
    """A stand-in for the question: records each plan and answers `answer`."""

    def __init__(self, answer: bool) -> None:
        self.answer = answer
        self.plans: list[tuple[list[str], str, str]] = []

    def __call__(self, plan: Plan, old: str, new: str, *_why: str) -> bool:
        self.plans.append((plan.lines, old, new))
        return self.answer


def _device(project: Path, harness: str = "W010", connector: str = "J2") -> str | None:
    return load_meta(project / f"{harness}.meta.yaml").connectors[connector].mates_device


def _partner(project: Path) -> tuple[str | None, str | None]:
    rec = load_meta(project / "W011.meta.yaml").connectors["J5"]
    return rec.mates_harness, rec.mates_connector


def _editor(project: Path, qtbot: object, answer: bool) -> tuple[BlockEditor, Asked]:
    editor = BlockEditor(project, lock_files=False)
    qtbot.addWidget(editor)  # type: ignore[attr-defined]
    editor.load()
    asked = Asked(answer)
    editor.ask_carry = asked  # type: ignore[method-assign]
    return editor, asked


def _rename_block(editor: BlockEditor, old: str, new: str, twice: bool = False) -> None:
    editor.canvas.select([f"block:{old}"])
    QApplication.processEvents()
    field = editor.properties.block_name
    field.setText(new)
    field.editingFinished.emit()
    if twice:
        field.editingFinished.emit()


# ---- the System tab ---------------------------------------------------------------------------
def test_a_block_rename_shows_the_list_and_carries_through(project: Path, qtbot: object) -> None:
    editor, asked = _editor(project, qtbot, True)
    _rename_block(editor, "OBC", "OBC-A")
    assert asked.plans == [(["W010.meta.yaml: J2 mates_device OBC -> OBC-A"], "OBC", "OBC-A")]
    assert _device(project) == "OBC-A"
    assert editor.diagram.block("OBC-A") is not None
    assert "W010.meta.yaml changed too" in editor.last_message
    assert "not-in-diagram" not in [f.code for f in editor.harness_verification().findings]


def test_undo_of_the_block_rename_writes_the_sidecars_back(project: Path, qtbot: object) -> None:
    before = (project / "W010.meta.yaml").read_text(encoding="utf-8")
    editor, _ = _editor(project, qtbot, True)
    _rename_block(editor, "OBC", "OBC-A")
    editor.undo_stack.undo()
    assert (project / "W010.meta.yaml").read_text(encoding="utf-8") == before
    assert editor.diagram.block("OBC") is not None
    assert S.CARRY_UNDONE.format(files="W010.meta.yaml", old="OBC") == editor.last_message
    editor.undo_stack.redo()
    assert _device(project) == "OBC-A"


def test_only_here_renames_the_block_and_leaves_the_sidecars(project: Path, qtbot: object) -> None:
    before = (project / "W010.meta.yaml").read_text(encoding="utf-8")
    editor, asked = _editor(project, qtbot, False)
    _rename_block(editor, "OBC", "OBC-A")
    assert len(asked.plans) == 1
    assert editor.diagram.block("OBC-A") is not None
    assert (project / "W010.meta.yaml").read_text(encoding="utf-8") == before
    assert editor.last_message == S.CARRY_KEPT.format(files="W010.meta.yaml", old="OBC")


def test_the_question_comes_once_and_not_for_a_name_no_sidecar_gives(
    project: Path, qtbot: object
) -> None:
    editor, asked = _editor(project, qtbot, True)
    _rename_block(editor, "OBC", "OBC-A", twice=True)
    assert len(asked.plans) == 1
    (project / "W011.meta.yaml").write_text("harness: {kind: FM}\n", encoding="utf-8")
    _rename_block(editor, "Payload", "Payload-1")
    assert len(asked.plans) == 1  # no sidecar names Payload now: no question
    assert editor.diagram.block("Payload-1") is not None


def test_a_refused_block_rename_asks_nothing(project: Path, qtbot: object) -> None:
    editor, asked = _editor(project, qtbot, True)
    _rename_block(editor, "OBC", "Payload")
    assert asked.plans == []
    assert _device(project) == "OBC"


def test_the_question_names_the_values_and_cuts_a_long_list(project: Path) -> None:
    plan = plan_device(project, "OBC", "OBC-A")
    text = carry_text(plan, "OBC", "OBC-A", S.CARRY_WHY_BLOCK)
    assert "W010.meta.yaml: J2 mates_device OBC -> OBC-A" in text
    assert "Change them to OBC-A too?" in text
    long = Plan(changes=plan.changes * (MAX_LINES + 3))
    assert S.CARRY_MORE.format(n=3) in carry_text(long, "OBC", "OBC-A", "")


# ---- the Workbench ----------------------------------------------------------------------------
def _rename_connector(window: MainWindow, old: str, new: str) -> None:
    window.store.select([conn_id(old)])
    QApplication.processEvents()
    editor = window.inspector.editors["id"]
    assert isinstance(editor, QLineEdit)
    editor.setText(new)
    editor.setModified(True)
    editor.editingFinished.emit()


def test_the_partner_follows_a_connector_rename_at_the_save(
    window: MainWindow, project: Path
) -> None:
    asked = Asked(True)
    window.ask_carry = asked  # type: ignore[method-assign]
    assert window.open_file(project / "W010.yml")
    _rename_connector(window, "P5", "P6")
    assert asked.plans == [(["W011.meta.yaml: J5 mates_connector P5 -> P6"], "P5", "P6")]
    assert _partner(project) == ("W010", "P5")  # nothing changes before the save
    _rename_connector(window, "P6", "P7")  # approved before: it follows without a question
    assert len(asked.plans) == 1
    assert window.save()
    assert _partner(project) == ("W010", "P7")
    assert "W011.meta.yaml changed too" in window.statusBar().currentMessage()


def test_undo_of_a_connector_rename_leaves_the_partner(window: MainWindow, project: Path) -> None:
    window.ask_carry = Asked(True)  # type: ignore[method-assign]
    assert window.open_file(project / "W010.yml")
    _rename_connector(window, "P5", "P6")
    window.store.undo_stack.undo()
    assert window.save()
    assert _partner(project) == ("W010", "P5")


def test_only_here_keeps_the_partner_of_a_renamed_connector(
    window: MainWindow, project: Path
) -> None:
    window.ask_carry = Asked(False)  # type: ignore[method-assign]
    assert window.open_file(project / "W010.yml")
    _rename_connector(window, "P5", "P6")
    assert window.save()
    assert _partner(project) == ("W010", "P5")


def test_save_as_in_the_folder_asks_and_the_partner_names_the_new_file(
    window: MainWindow, project: Path
) -> None:
    asked = Asked(True)
    window.ask_carry = asked  # type: ignore[method-assign]
    assert window.open_file(project / "W010.yml")
    assert window.save_as(project / "W020.yml")
    assert asked.plans == [(["W011.meta.yaml: J5 mates_harness W010 -> W020"], "W010", "W020")]
    assert _partner(project) == ("W020", "P5")


def test_save_as_only_here_and_into_another_folder_keep_the_partner(
    window: MainWindow, project: Path, tmp_path: Path
) -> None:
    asked = Asked(False)
    window.ask_carry = asked  # type: ignore[method-assign]
    assert window.open_file(project / "W010.yml")
    assert window.save_as(project / "W020.yml")
    assert _partner(project) == ("W010", "P5")
    other = tmp_path / "other"
    other.mkdir()
    assert window.save_as(other / "W030.yml")
    assert len(asked.plans) == 1  # another folder: no sidecar there names it
    assert _partner(project) == ("W010", "P5")


def test_the_open_harness_follows_a_block_rename(window: MainWindow, project: Path) -> None:
    """Saved work is read again; unsaved work gets the value as one undo step."""
    assert window.open_file(project / "W010.yml")
    editor = window.show_block_diagram(project)
    assert editor is not None
    editor.ask_carry = Asked(True)  # type: ignore[method-assign]
    _rename_block(editor, "OBC", "OBC-A")
    assert window.store.is_saved
    assert window.store.doc.meta.connector("J2").mates_device == "OBC-A"
    window.store.apply("edit", lambda d: d.set_connector("P5", type="Panel jack"))
    _rename_block(editor, "OBC-A", "OBC-B")
    assert not window.store.is_saved
    assert window.store.doc.meta.connector("J2").mates_device == "OBC-B"
    assert not window.store.disk_changed()
    assert window.save()
    assert _device(project) == "OBC-B"
