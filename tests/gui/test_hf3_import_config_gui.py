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
    assert str(config_new) in message and "new folder" in message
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
