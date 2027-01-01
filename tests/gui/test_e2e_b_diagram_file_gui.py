# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""End-to-end test of 6.43.1, fix batch B: the file of the block diagram on the System tab
(R-E2E-B-01, R-E2E-B-02, R-E2E-B-03).

E2E-S-01: a `system.blocks.yaml` that could not be read (Git conflict markers, a typo from a
text editor) was written over by the next change on the System tab; no file kept the blocks of
the colleague. Now the next change keeps the damaged file as a copy beside it first and says so.
E2E-S-13: the head said "Saved" while the file on disk could not be read. E2E-S-10: the merge
with a change of another program saved a link to a block that the other program had renamed,
and the message of the step replaced the merge message. EXAMPLE data."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from hds.blocks import FILE_NAME, load_blocks
from hds.gui import strings as S
from hds.gui.block_editor import BlockEditor
from hds.gui.main_window import MainWindow

ROOT = Path(__file__).resolve().parents[2]
PROJECT = ROOT / "tests" / "fixtures" / "project"
PLAN = """\
format: 1
title: Damaged file (EXAMPLE)
blocks:
  OBC: {type: flight, models: [FM, EM]}
  PCDU: {type: flight, models: [FM, EM]}
interfaces:
- {id: IF-1, from: OBC, to: PCDU, name: 28 V power, type: power}
"""
CONFLICT = """\
<<<<<<< HEAD
  Mine: {type: flight}
=======
  STAR-TRACKER: {type: flight, models: [FM]}
>>>>>>> colleague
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


def _damage(project: Path) -> str:
    """A Git merge leaves conflict markers in the file (the blocks of the colleague in them)."""
    path = project / FILE_NAME
    text = path.read_text(encoding="utf-8").replace("interfaces:", CONFLICT + "interfaces:")
    path.write_text(text, encoding="utf-8")
    return text


def _copies(project: Path) -> list[Path]:
    return sorted(project.glob(f"{FILE_NAME}.unreadable-*"))


@pytest.mark.parametrize("come_back", [True, False], ids=["window-activated", "no-return"])
def test_a_damaged_file_is_kept_as_a_copy_before_the_next_change_writes(
    window: MainWindow, project: Path, come_back: bool
) -> None:
    editor = _editor(window, project)
    assert editor.add_block("flight") is not None  # the first change: the session's one .bak
    damaged = _damage(project)
    if come_back:
        window.system.refresh()
        assert editor.unreadable is not None
        assert S.SYS_STATE_UNREADABLE in editor.head_text()  # not "Saved" (E2E-S-13)
        assert S.SYS_STATE_SAVED not in editor.head_text()
        assert "copy" in editor.counts.toolTip()
    name = editor.add_block("egse")
    assert name is not None
    copies = _copies(project)
    assert len(copies) == 1
    assert copies[0].read_text(encoding="utf-8") == damaged  # the colleague's blocks are kept
    written = load_blocks(project / FILE_NAME)  # the file can be read again
    assert name in {b.name for b in written.blocks}
    assert copies[0].name in editor.last_message
    assert editor.unreadable is None and editor.save_error is None
    assert S.SYS_STATE_SAVED in editor.head_text()
    assert editor.add_block("egse") is not None  # a readable file again: no second copy
    assert len(_copies(project)) == 1


def test_no_copy_no_write(window: MainWindow, project: Path) -> None:
    """When the copy cannot be made, the damaged file is not written over (NOT SAVED)."""
    editor = _editor(window, project)
    damaged = _damage(project)
    window.system.refresh()
    blocker = project / "blocked"
    blocker.mkdir()

    def refuse(_src: object, _dst: object) -> None:
        raise PermissionError(13, "Permission denied", str(blocker))

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr("hds.gui.block_file_commands.shutil.copy2", refuse)
        assert editor.add_block("egse") is not None  # kept here, as not saved
    assert (project / FILE_NAME).read_text(encoding="utf-8") == damaged
    assert editor.save_error is not None and "no copy" in editor.save_error
    assert S.SYS_STATE_NOT_SAVED in editor.head_text()


def test_a_merge_that_would_save_a_dangling_link_is_not_written(
    window: MainWindow, project: Path
) -> None:
    editor = _editor(window, project)
    path = project / FILE_NAME
    # blocks rename OBC OBC-A in a terminal, with no return to the window
    path.write_text(PLAN.replace("OBC", "OBC-A"), encoding="utf-8")
    on_disk = path.read_bytes()
    assert editor.link("OBC", "PCDU") is not None  # OBC is gone on the disk
    assert path.read_bytes() == on_disk  # no link to a block that is no more
    assert "unknown-block" in (editor.save_error or "")
    assert S.SYS_STATE_NOT_SAVED in editor.head_text()
    assert S.SYS_MERGED not in editor.last_message


def test_the_merge_message_stays_beside_the_message_of_the_step(
    window: MainWindow, project: Path
) -> None:
    editor = _editor(window, project)
    path = project / FILE_NAME
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace("interfaces:", "  Spare: {type: egse}\ninterfaces:"), "utf-8")
    iid = editor.link("OBC", "PCDU")
    assert iid is not None
    assert S.SYS_MERGED in editor.last_message  # no longer replaced by "Added IF-2 …"
    assert iid in editor.last_message
    assert "Spare" in path.read_text(encoding="utf-8")
