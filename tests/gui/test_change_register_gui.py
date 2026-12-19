# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Design > Change register… in the Workbench (roadmap R110, `hds.gui.change_register_dialog`).

Add change gives a row with the next version (the pattern of plan.json change_version), today's
date and the name of the row before; each edit, paste and removal is one step of the harness
undo and reaches the sidecar on save; a refused value changes nothing and says why; Suggest from
Git adds a row whose text names what changed since a tag. Each test fails on 6.33.0 (no change
register). All values are EXAMPLE data."""

from __future__ import annotations

import datetime
import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
from conftest import make_active  # the conftest of tests/gui (its folder is on sys.path)
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QMenu

from hds.gui import strings as S
from hds.gui.change_register_dialog import ChangeRegisterDialog
from hds.gui.main_window import MainWindow
from hds.meta import load_meta

YML = """\
connectors:
  J1: {pincount: 2}
  J2: {pincount: 2}
cables:
  W1: {wirecount: 1}
connections:
  - [{J1: [1]}, {W1: [1]}, {J2: [1]}]
"""
DAY = datetime.date(2026, 12, 19)


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    out = tmp_path / "project"
    out.mkdir()
    (out / "W1.yml").write_text(YML, encoding="utf-8")
    (out / "W1.meta.yaml").write_text(
        "changes:\n  - {version: SV001, date: 2026-12-01, by: EXAMPLE, text: First issue}\n",
        encoding="utf-8",
    )
    return out


def _open(window: MainWindow, folder: Path) -> ChangeRegisterDialog:
    assert window.open_file(folder / "W1.yml")
    window.actions_["change_register"].trigger()
    QApplication.processEvents()
    dialog = window.dialogs["change_register"]
    assert isinstance(dialog, ChangeRegisterDialog)
    dialog.today = lambda: DAY
    return dialog


def _rows(dialog: ChangeRegisterDialog) -> list[list[str]]:
    model = dialog.table.cells
    return [model.rows[r] for r in range(model.rowCount() - 1)]  # without the empty last row


def test_the_design_menu_opens_the_register_of_the_harness(
    window: MainWindow, folder: Path
) -> None:
    design = next(m for m in window.menuBar().findChildren(QMenu) if m.title() == S.MENU_DESIGN)
    assert window.actions_["change_register"] in design.actions()
    dialog = _open(window, folder)
    assert dialog.isVisible()
    assert _rows(dialog) == [["SV001", "2026-12-01", "EXAMPLE", "First issue", "", ""]]
    assert "W1" in dialog.harness_label.text()


def test_add_change_gives_the_next_version_today_and_one_undo_step(
    window: MainWindow, folder: Path
) -> None:
    dialog = _open(window, folder)
    assert dialog.add_change() == "SV002"
    assert _rows(dialog)[1] == ["SV002", "2026-12-19", "EXAMPLE", "", "", ""]
    assert window.store.undo_stack.undoText() == S.CHG_UNDO_ADD.format(version="SV002")
    # an empty text shows to fill in, as the plan asks for it
    index = dialog.table.cells.index(1, 3)
    assert dialog.table.cells.data(index) == S.CHG_TO_FILL
    assert dialog.edit(1, 3, "Pin 2 added (EXAMPLE)")
    window.store.undo_stack.undo()
    assert _rows(dialog)[1][3] == ""
    window.store.undo_stack.undo()
    assert len(_rows(dialog)) == 1
    window.store.undo_stack.redo()
    window.store.undo_stack.redo()
    window.store.save()
    saved = load_meta(folder / "W1.meta.yaml").changes
    assert [(c.version, c.text) for c in saved] == [
        ("SV001", "First issue"),
        ("SV002", "Pin 2 added (EXAMPLE)"),
    ]


def test_the_team_pattern_gives_the_version(window: MainWindow, folder: Path) -> None:
    config = folder / "config"
    config.mkdir()
    plan = {"placeholder": False, "change_version": "C-{n:02}"}
    (config / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
    dialog = _open(window, folder)
    assert dialog.add_change() == "C-01"


def test_typing_in_the_last_row_adds_and_an_empty_version_removes(
    window: MainWindow, folder: Path
) -> None:
    dialog = _open(window, folder)
    assert dialog.edit(1, 3, "Shield added (EXAMPLE)")
    assert _rows(dialog)[1] == ["SV002", "", "", "Shield added (EXAMPLE)", "", ""]
    assert dialog.edit(1, 0, "")
    assert [r[0] for r in _rows(dialog)] == ["SV001"]
    assert S.CHG_REMOVED.format(version="SV002") == dialog.outcome.text()
    dialog.table.setCurrentIndex(dialog.table.cells.index(0, 0))
    assert dialog.remove_change() == "SV001"
    assert _rows(dialog) == []


def test_a_refused_value_changes_nothing_and_says_why(window: MainWindow, folder: Path) -> None:
    dialog = _open(window, folder)
    steps = window.store.undo_stack.count()
    assert not dialog.edit(0, 1, "19.12.2026")
    assert "Row 1, Date" in dialog.outcome.text()
    dialog.add_change()
    assert not dialog.edit(1, 0, "SV001")  # a version twice
    assert "twice" in dialog.outcome.text()
    assert window.store.undo_stack.count() == steps + 1


def test_a_pasted_old_register_keeps_its_dates_and_gets_versions(
    window: MainWindow, folder: Path
) -> None:
    dialog = _open(window, folder)
    block = [["", "2026-11-02", "EXAMPLE", "Old change"], ["SV009", "", "", "Typed version"]]
    assert dialog.paste(1, 0, block)
    rows = _rows(dialog)
    assert rows[1][:4] == ["SV002", "2026-11-02", "EXAMPLE", "Old change"]
    assert rows[2][:4] == ["SV009", "", "", "Typed version"]  # no date filled in
    assert window.store.undo_stack.undoText() == S.CHG_UNDO_PASTE


def test_ctrl_z_in_the_window_takes_back_a_change(
    qtbot: Any, window: MainWindow, folder: Path
) -> None:
    dialog = _open(window, folder)
    dialog.add_change("Shield added (EXAMPLE)")
    assert len(_rows(dialog)) == 2
    make_active(qtbot, dialog.table)
    qtbot.keyClick(dialog.table, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
    assert len(_rows(dialog)) == 1


def _git(folder: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=EXAMPLE", "-c", "user.email=ex@example.org", *args],
        cwd=folder,
        check=True,
        capture_output=True,
    )


@pytest.mark.skipif(shutil.which("git") is None, reason="needs Git")
def test_suggest_from_git_adds_a_row_with_what_changed(window: MainWindow, folder: Path) -> None:
    _git(folder, "init", "-q")
    _git(folder, "add", ".")
    _git(folder, "commit", "-q", "-m", "first")
    _git(folder, "tag", "v1")
    dialog = _open(window, folder)
    # an unsaved edit of the open harness counts
    window.store.apply("pins", lambda doc: doc.data["connectors"]["J2"].update(pincount=3))
    assert dialog.suggest("v1") == "SV002"
    row = _rows(dialog)[1]
    assert row[:3] == ["SV002", "2026-12-19", "EXAMPLE"]
    assert row[3].startswith("Since v1: ") and "J2" in row[3]
    assert dialog.suggest("no-such-tag") is None
    assert "no-such-tag" in dialog.outcome.text()


def test_suggest_from_git_needs_a_saved_harness(window: MainWindow) -> None:
    window.actions_["change_register"].trigger()
    dialog = window.dialogs["change_register"]
    assert isinstance(dialog, ChangeRegisterDialog)
    assert dialog.suggest("HEAD") is None
    assert dialog.outcome.text() == S.CHG_NEEDS_SAVED
