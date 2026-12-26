# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Batch H3 of the R184 check pass (R185) in File > Changes in the project since…: Export… is
greyed when the revision or the folder changes after a list (CHKG-10), and the intro is one
short sentence with the rest on List changes, with the outcome after a frameless box so that
NVDA does not read it again on each Tab (A11Y-91). EXAMPLE values only."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from PySide6.QtWidgets import QWidget
from test_project_diff_gui import _plain, _project

from hds.gui import strings as S
from hds.gui.main_window import MainWindow
from hds.gui.project_diff_dialog import ProjectDiffDialog

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="Git is not installed")


def _listed(window: MainWindow, tmp_path: Path) -> tuple[ProjectDiffDialog, Path]:
    folder = _project(tmp_path)
    dialog = window.show_project_diff()
    assert isinstance(dialog, ProjectDiffDialog)
    dialog.folder.edit.setText(str(folder))
    dialog.fill_tags()
    dialog.rev.setEditText("v1")
    assert dialog.list_changes() is not None and dialog.export_button.isEnabled()
    return dialog, folder


def test_another_revision_greys_export_until_listed_again(
    window: MainWindow, tmp_path: Path
) -> None:
    dialog, _ = _listed(window, tmp_path)
    listed = dialog.summary.toPlainText()
    dialog.rev.setEditText("v2")
    assert dialog.found is None and not dialog.export_button.isEnabled()
    assert _plain(dialog.outcome.text()) == S.PDIFF_RELIST
    assert dialog.summary.toPlainText() == listed  # the old list stays to read
    assert dialog.export(tmp_path / "x.txt") is not None  # lists v2 first, then writes
    assert dialog.found is not None and dialog.found.rev == "v2"
    assert "since v2" in (tmp_path / "x.txt").read_text(encoding="utf-8").splitlines()[0]


def test_typing_the_same_revision_again_keeps_the_list(window: MainWindow, tmp_path: Path) -> None:
    dialog, _ = _listed(window, tmp_path)
    found = dialog.found
    dialog.rev.setEditText("v1")
    assert dialog.found is found and dialog.export_button.isEnabled()


def test_another_folder_greys_export(window: MainWindow, tmp_path: Path) -> None:
    dialog, folder = _listed(window, tmp_path)
    dialog.folder.edit.setText(str(folder.parent))
    assert dialog.found is None and not dialog.export_button.isEnabled()
    assert _plain(dialog.outcome.text()) == S.PDIFF_RELIST


def test_the_intro_is_one_short_sentence_and_the_rest_is_on_list_changes(
    window: MainWindow,
) -> None:
    assert len(S.PDIFF_TEXT.split()) < 25 and S.PDIFF_TEXT.count(".") == 1
    dialog = window.show_project_diff()
    assert isinstance(dialog, ProjectDiffDialog)
    assert dialog.list_button.accessibleDescription() == S.PDIFF_LIST_HELP
    assert "writes nothing" in S.PDIFF_LIST_HELP
    box = dialog.box
    widgets = [box.itemAt(i).widget() for i in range(box.count())]
    at = widgets.index(dialog.outcome)
    before = widgets[at - 1]
    assert type(before) is QWidget  # a frameless box right before the outcome
    assert dialog.folder.isAncestorOf(dialog.folder.edit) and before.isAncestorOf(dialog.folder)
    assert before.isAncestorOf(dialog.rev)
    assert dialog.outcome.focusPolicy() != dialog.outcome.focusPolicy().NoFocus  # a Tab stop


def test_the_rename_window_names_the_harnesses_with_a_filled_in_plan(tmp_path: Path) -> None:
    """CHKG-03: a rename of a harness whose plan holds results gives renamed tests, not tests to
    repeat, and the Rename signal window says so before Rename."""
    from test_plan_results import edit_test_sheet

    from hds.adapter import load_harness
    from hds.gui.signal_rename_dialog import plan_lines
    from hds.ods import write_plan
    from hds.signal_rename import plan_rename

    text = (
        "connectors:\n  X1:\n    pincount: 2\n    pinlabels: [VBAT, GND]\n  X2:\n    pincount: 2\n"
        "cables:\n  W1: {wirecount: 2}\nconnections:\n  - [X1: [1-2], W1: [1-2], X2: [1-2]]\n"
    )
    for stem in ("H1", "H2"):
        (tmp_path / f"{stem}.yml").write_text(text, encoding="utf-8")
    write_plan(load_harness(tmp_path / "H1.yml"), tmp_path / "H1.ods")
    edit_test_sheet(tmp_path / "H1.ods", ["PASS"] * 4)
    lines = plan_lines(plan_rename(tmp_path, "GND", "SIG_GND"))
    assert S.SIGREN_PLANS.format(names="H1") in lines


def test_the_change_list_follows_a_frameless_box(window: MainWindow) -> None:
    """A11Y-93: NVDA read the whole change list as dialog text when Tab wrapped from Close to
    the folder; a list right after a plain QWidget is left out of it."""
    dialog = window.show_project_diff()
    assert isinstance(dialog, ProjectDiffDialog)
    box = dialog.box
    widgets = [box.itemAt(i).widget() for i in range(box.count())]
    before = widgets[widgets.index(dialog.summary) - 1]
    assert type(before) is QWidget and before.objectName() == "pdiff_list_gap"
