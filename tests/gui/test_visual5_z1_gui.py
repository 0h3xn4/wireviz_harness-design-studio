# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Design > Change register… after visual audit 5 (batch Z1, `hds.gui.change_register_dialog`).

VIS5-01: the column *What changed* takes the free width and shows its text whole (wrapped), its
header and every other header are not cut, and the in-place editor is as wide as the column.
VIS5-11: Suggest from Git… in a folder outside Git asks nothing and says so in plain words.
VIS5-12: the window names the WireViz revisions that the plan's Change_Register prints first.
VIS5-13: the window made as small as it goes still shows three rows of the register, and no
blank room stays between the table and the buttons. Each test fails on 6.35.0. All values are
EXAMPLE data."""

from __future__ import annotations

import datetime
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
from PySide6.QtCore import QRect, Qt
from PySide6.QtWidgets import QApplication, QInputDialog, QLineEdit

from hds.git_show import git_work_tree
from hds.gui import strings as S
from hds.gui.change_register_dialog import TEXT, ChangeRegisterDialog
from hds.gui.main_window import MainWindow

YML = """\
connectors:
  J1: {pincount: 2}
  J2: {pincount: 2}
cables:
  W1: {wirecount: 1}
connections:
  - [{J1: [1]}, {W1: [1]}, {J2: [1]}]
"""
REVISIONS = """\
metadata:
  revisions:
    A: {date: 2026-12-15, name: EXAMPLE, changelog: First issue}
"""
LONG = "Remote sense line joined to +SA at the solder joint S1 (EXAMPLE)"
META = (
    "changes:\n"
    f"  - {{version: SV001, date: 2026-12-01, by: EXAMPLE AIT engineer, text: {LONG},"
    " sheets: all}\n"
    "  - {version: SV002, date: 2026-12-02, by: EXAMPLE, text: First issue for the flatsat}\n"
    "  - {version: SV003, date: 2026-12-03, by: EXAMPLE, text: Shield added}\n"
    "  - {version: SV004, date: 2026-12-04, by: EXAMPLE, text: Pin 2 added}\n"
)


@pytest.fixture
def folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    out = tmp_path / "project"
    out.mkdir()
    (out / "W1.yml").write_text(YML, encoding="utf-8")
    (out / "W1.meta.yaml").write_text(META, encoding="utf-8")
    # Git looks for no repository above the temporary folder (a test run inside a checkout)
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    return out


def _open(window: MainWindow, folder: Path) -> ChangeRegisterDialog:
    assert window.open_file(folder / "W1.yml")
    window.actions_["change_register"].trigger()
    QApplication.processEvents()
    dialog = window.dialogs["change_register"]
    assert isinstance(dialog, ChangeRegisterDialog)
    dialog.today = lambda: datetime.date(2026, 12, 19)
    QApplication.processEvents()
    return dialog


def test_what_changed_takes_the_room_and_shows_its_text_whole(
    window: MainWindow, folder: Path
) -> None:
    dialog = _open(window, folder)
    table = dialog.table
    header = table.horizontalHeader()
    widths = [header.sectionSize(c) for c in range(header.count())]
    assert widths[TEXT] == max(widths), widths
    for c in range(header.count()):  # no header text is cut
        assert widths[c] >= header.sectionSizeHint(c), (c, widths)
    # the long text shows whole: wrapped in its cell, the row as high as its lines
    margin = 2 * (table.style().pixelMetric(table.style().PixelMetric.PM_FocusFrameHMargin) + 1)
    room = table.fontMetrics().boundingRect(
        QRect(0, 0, widths[TEXT] - margin, 10_000), int(Qt.TextFlag.TextWordWrap), LONG
    )
    assert room.height() <= table.rowHeight(0), (room, table.rowHeight(0))
    # the in-place editor of a change text is as wide as the column, not a box of 12 characters
    index = table.cells.index(1, TEXT)
    table.setCurrentIndex(index)
    table.edit(index)
    QApplication.processEvents()
    editor = next(e for e in table.viewport().findChildren(QLineEdit) if e.isVisible())
    assert editor.width() >= widths[TEXT] - 10  # the frame of the cell
    assert editor.width() >= table.fontMetrics().averageCharWidth() * 28  # it was 12


@pytest.mark.skipif(shutil.which("git") is None, reason="needs Git")
def test_suggest_outside_git_asks_nothing_and_says_so(
    window: MainWindow, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert not git_work_tree(folder)
    asked: list[Any] = []

    def ask(*args: Any) -> tuple[str, bool]:
        asked.append(args)
        return "HEAD", True

    monkeypatch.setattr(QInputDialog, "getItem", ask)
    dialog = _open(window, folder)
    assert dialog.suggest() is None
    assert asked == []
    assert dialog.outcome.text() == S.CHG_NOT_IN_GIT
    assert "fatal" not in dialog.outcome.text()


def test_the_window_names_the_revisions_the_sheet_prints(window: MainWindow, folder: Path) -> None:
    (folder / "W1.yml").write_text(YML + REVISIONS, encoding="utf-8")
    (folder / "W1.meta.yaml").unlink()
    dialog = _open(window, folder)
    line = dialog.harness_label.text()
    assert "Change_Register" in line
    assert "A (2026-12-15: First issue)" in line
    # read only: the revision is no row of the register, so an edit or a paste never touches it
    assert dialog.rows() == []


def test_the_smallest_window_shows_three_rows_and_no_blank_above_the_buttons(
    window: MainWindow, folder: Path
) -> None:
    dialog = _open(window, folder)
    dialog.resize(480, 1)  # as small as the window goes
    QApplication.processEvents()
    table = dialog.table
    seen = [
        r
        for r in range(table.cells.rowCount())
        if table.rowViewportPosition(r) >= 0
        and table.rowViewportPosition(r) + table.rowHeight(r) <= table.viewport().height()
    ]
    assert len(seen) >= 3, (seen, dialog.size(), table.viewport().height())
    # the outcome line is empty: the table reaches down to the buttons
    buttons = dialog.add_button.mapTo(dialog, dialog.add_button.rect().topLeft()).y()
    bottom = table.geometry().bottom()
    assert buttons - bottom <= dialog.box.spacing() + 2, (bottom, buttons)


@pytest.mark.skipif(shutil.which("git") is None, reason="needs Git")
def test_git_work_tree_knows_a_folder_in_git(folder: Path) -> None:
    assert not git_work_tree(folder)
    assert not git_work_tree(folder / "no-such-folder")
    subprocess.run(["git", "init", "-q"], cwd=folder, check=True, capture_output=True)
    assert git_work_tree(folder)
