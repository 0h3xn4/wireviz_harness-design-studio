# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Human factors audit 3, batch G3 (import, config and naming), in the Workbench.

- HF3-20: Save As of an open harness into another project takes the config folder of the new
  place (or none), as Open does, and the status bar says so. Task: start a harness of a new
  project from one of an old project (Open, Save As into the new folder), then Check. Likely
  error: assuming the saved file now works with the new project's config. Consequence: the old
  project's approved parts, derating and naming styles for the rest of the session.
- HF3-21: the rename question of a block lists `config/naming.json` with the sidecars, and says
  why it changes."""

from __future__ import annotations

import shutil
from pathlib import Path

from hds import project_rename
from hds.gui import strings as S
from hds.gui.carry_dialog import carry_text
from hds.gui.main_window import MainWindow

FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"


def _config(folder: Path) -> Path:
    (folder / "config").mkdir(parents=True)
    return folder / "config"


def test_save_as_into_another_project_takes_its_config(window: MainWindow, tmp_path: Path) -> None:
    old = tmp_path / "old"
    shutil.copytree(FLATSAT, old)
    assert window.open_file(old / "W101.yml")
    assert window.config_dir == old / "config"
    new = tmp_path / "new"
    config_new = _config(new)
    assert window.save_as(new / "W101.yml")
    assert window.config_dir == config_new
    message = window.statusBar().currentMessage()
    assert S.CONFIG_NEXT_TO in message and "new folder" in message  # in words (PATHS-07)
    # into a folder without config/: none, as Open gives
    bare = tmp_path / "bare"
    bare.mkdir()
    assert window.save_as(bare / "W101.yml")
    assert window.config_dir is None
    # a Save As in the same folder keeps the config folder the person chose
    chosen = _config(tmp_path / "chosen")
    window.set_config_dir(chosen)
    assert window.save_as(bare / "W101b.yml")
    assert window.config_dir == chosen


def test_the_rename_question_lists_naming_json(tmp_path: Path) -> None:
    folder = tmp_path / "fs"
    shutil.copytree(FLATSAT, folder)
    plan = project_rename.plan_device(folder, "RW1", "RW1-FM")
    text = carry_text(plan, "RW1", "RW1-FM", S.CARRY_WHY_BLOCK)
    assert "naming.json: devices RW1 -> RW1-FM" in text
    assert S.CARRY_WHY_NAMING in text


# ---- a block rename carried into unsaved work (as HF3-12) --------------------------------------
INLINE = Path(__file__).resolve().parents[1] / "fixtures" / "inline"


def test_a_block_rename_goes_under_the_unsaved_edits(window: MainWindow, tmp_path: Path) -> None:
    """Task: edit the open harness, rename a block on the System tab, then Ctrl+Z in the main
    window to take back the own last edit. Likely error: Ctrl+Z takes back the rename instead
    (a sidecar that names a device the diagram no longer has). Consequence: the harness is no
    longer tied to its link, found only at blocks verify."""
    project = tmp_path / "project"
    shutil.copytree(INLINE, project)
    assert window.open_file(project / "W010.yml")
    editor = window.show_block_diagram(project)
    assert editor is not None
    editor.ask_carry = lambda *_a: True  # type: ignore[method-assign]
    window.store.apply("edit", lambda d: d.set_connector("P5", type="Panel jack"))
    steps = window.store.undo_stack.count()
    editor.rename("OBC", "OBC-A")
    assert window.store.undo_stack.count() == steps  # no step of its own
    assert window.store.doc.meta.connector("J2").mates_device == "OBC-A"
    assert "System tab" in window.statusBar().currentMessage()
    window.store.undo_stack.undo()  # the person's own edit goes, the rename stays
    assert window.store.doc.data["connectors"]["P5"].get("type") != "Panel jack"
    assert window.store.doc.meta.connector("J2").mates_device == "OBC-A"
    assert window.store.is_saved  # the file on disk has the rename: nothing left to save
