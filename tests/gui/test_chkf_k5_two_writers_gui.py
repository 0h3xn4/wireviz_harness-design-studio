# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""R175 batch K5: the R174 check pass findings CHKF-11 and CHKF-13 on the System tab
(R-CHKF-11, R-CHKF-13).

CHKF-11: a change on the System tab wrote the whole diagram over a file that another program
had changed since (another Workbench after Edit anyway, `blocks rename`): the other blocks were
gone without a word. Now the change is put on the file as it is on the disk, and a change of
the same item there and here is not written. CHKF-13: a read-only diagram stayed old until the
window was activated, and Edit anyway said only "the last change saved wins". EXAMPLE data."""

from __future__ import annotations

import shutil
from dataclasses import replace
from pathlib import Path

import pytest

from hds.blocks import FILE_NAME, blocks_path
from hds.files import FileLock
from hds.gui import strings as S
from hds.gui.block_editor import BlockEditor
from hds.gui.main_window import MainWindow
from hds.gui.system_tab import READ_ONLY_LOOK_MS

ROOT = Path(__file__).resolve().parents[2]
PROJECT = ROOT / "tests" / "fixtures" / "project"
PLAN = """\
format: 1
title: Two writers (EXAMPLE)
blocks:
  OBC: {type: flight, models: [FM, EM]}
  PCDU: {type: flight, models: [FM, EM]}
interfaces:
- {id: IF-1, from: OBC, to: PCDU, name: 28 V power, type: power}
"""


@pytest.fixture
def project(tmp_path: Path) -> Path:
    folder = tmp_path / "project"
    shutil.copytree(PROJECT, folder)
    (folder / FILE_NAME).write_text(PLAN, encoding="utf-8")
    return folder


def _editor(window: MainWindow, project: Path) -> BlockEditor:
    assert window.open_project(project)
    editor = window.system.editor
    assert editor is not None
    return editor


def _other_writes(project: Path, old: str, new: str) -> None:
    """Another program changes the file (its size changes, so the time stamp does too)."""
    path = project / FILE_NAME
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new), encoding="utf-8")


def test_a_change_here_is_put_on_the_file_that_another_program_changed(
    window: MainWindow, project: Path
) -> None:
    editor = _editor(window, project)
    _other_writes(project, "interfaces:", "  Spare: {type: flight, models: [FM]}\ninterfaces:")
    assert editor.changed_on_disk()
    name = editor.add_block("flight")
    assert name is not None and name != "Spare"
    text = (project / FILE_NAME).read_text(encoding="utf-8")
    assert "Spare:" in text and f"{name}:" in text  # both blocks, none lost
    assert {b.name for b in editor.diagram.blocks} >= {"Spare", name}
    assert editor.last_message == S.SYS_MERGED
    assert not editor.changed_on_disk() and editor.save_error is None
    assert editor.undo_stack.count() == 0  # its steps held diagrams without Unit


def test_a_rename_on_the_command_line_and_a_change_here_stay_together(
    window: MainWindow, project: Path
) -> None:
    editor = _editor(window, project)
    _other_writes(project, "PCDU", "PCDU2")  # as blocks rename writes it
    assert editor.add_block("flight") is not None
    text = (project / FILE_NAME).read_text(encoding="utf-8")
    assert "PCDU2" in text and "PCDU:" not in text and "to: PCDU2" in text


def test_the_same_item_changed_there_and_here_is_not_written(
    window: MainWindow, project: Path
) -> None:
    editor = _editor(window, project)
    _other_writes(project, "title: Two writers (EXAMPLE)", "title: Theirs (EXAMPLE)")
    on_disk = (project / FILE_NAME).read_bytes()
    assert editor.apply(lambda d: replace(d, title="Mine (EXAMPLE)"), "Title")
    assert (project / FILE_NAME).read_bytes() == on_disk  # theirs stays
    assert editor.save_error is not None and "title" in editor.save_error
    assert editor.last_message.startswith(S.BLK_SAVE_FAILED.split("{", 1)[0])
    assert editor.diagram.title == "Mine (EXAMPLE)"  # kept here, as not saved


def test_a_read_only_diagram_reads_the_file_again_when_the_other_one_writes(
    window: MainWindow, project: Path
) -> None:
    path = blocks_path(project)
    other = FileLock(path)
    assert other.acquire()
    try:
        window.system.lock_files = True
        editor = _editor(window, project)
        assert editor.read_only
        assert window.system.read_only_look.isActive()
        assert window.system.read_only_look.interval() == READ_ONLY_LOOK_MS
        assert not window.system.look_read_only()  # nothing changed
        _other_writes(project, "interfaces:", "  Spare: {type: flight}\ninterfaces:")
        assert window.system.look_read_only()
        assert "Spare" in {b.name for b in editor.diagram.blocks}
        assert editor.last_message == S.SYS_RELOADED
    finally:
        window.system.close_project()
        other.release()


def test_two_new_blocks_of_the_same_name_are_a_conflict(window: MainWindow, project: Path) -> None:
    editor = _editor(window, project)
    _other_writes(project, "interfaces:", "  Unit: {type: egse}\ninterfaces:")
    assert editor.add_block("flight") == "Unit"  # the first name of a new block, here too
    assert editor.save_error is not None and "blocks.Unit" in editor.save_error
    assert "Unit: {type: egse}" in (project / FILE_NAME).read_text(encoding="utf-8")


def test_edit_anyway_says_what_happens_to_the_other_changes() -> None:
    tip = S.SYS_EDIT_ANYWAY_TIP
    assert "last change saved wins" not in tip
    assert "the changes saved there stay" in tip
