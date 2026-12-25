# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""R161 check pass, batch G4 (file safety), in the Workbench.

- CHK-B01: the System tab opened a write-protected `system.blocks.yaml` for editing and replaced
  it at the first change. It opens read-only now, says why, and asks whether to make the file
  writable (one click, no dead end; Burki: no roadblocks).
- CHK-B04: the first change on the System tab dropped the comment lines at the top of the file.
- CHK-B05: Enter on "File is open" (Open anyway) and on "changed on disk" (Save over it)
  pressed the risky button; Cancel is the default and the Esc button now."""

from __future__ import annotations

import os
import shutil
import stat
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication, QMessageBox

from hds.blocks import FILE_NAME, load_blocks
from hds.files import LockInfo, backup_path
from hds.gui import strings as S
from hds.gui.block_editor import BlockEditor
from hds.gui.block_editor_base import read_only_text
from hds.gui.main_window import MainWindow

ROOT = Path(__file__).resolve().parents[2]
FIX = ROOT / "tests" / "fixtures"
HEAD = "# EXAMPLE: a note written by hand.\n# It stays after a change on the System tab.\n"
SMALL = """\
format: 1
title: Small (EXAMPLE)
blocks:
  OBC: {type: flight, models: [FM], x: 30, y: 60, width: 150, height: 60}
  PCDU: {type: flight, models: [FM], x: 600, y: 60, width: 150, height: 60}
interfaces:
- {id: IF-1, from: OBC, to: PCDU, name: 28 V power, type: power}
"""


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    out = tmp_path / "project"
    out.mkdir()
    (out / FILE_NAME).write_text(HEAD + SMALL, encoding="utf-8")
    return out


def _open(folder: Path, qtbot: object) -> BlockEditor:
    window = BlockEditor(folder, lock_files=False)
    qtbot.addWidget(window)  # type: ignore[attr-defined]
    window.load()
    return window


# ---- CHK-B01 -------------------------------------------------------------------------------------
def test_a_write_protected_diagram_opens_read_only_and_asks(folder: Path, qtbot: object) -> None:
    path = folder / FILE_NAME
    os.chmod(path, stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)  # 444, a released baseline
    before = path.read_bytes()
    window = _open(folder, qtbot)
    window.show()
    QApplication.processEvents()
    assert window.read_only and window.lock_row.isVisible()
    assert window.lock_label.text() == S.SYS_PROTECTED.format(name=FILE_NAME)
    assert window.edit_anyway_button.text() == S.SYS_MAKE_WRITABLE
    assert window.edit_anyway_button.isVisible()
    assert window.counts.text().startswith(S.SYS_STATE_READ_ONLY)
    assert window.add_block("flight") is None and not window.save()
    assert path.read_bytes() == before and not backup_path(path).exists()
    assert read_only_text(window) == S.SYS_PROTECTED.format(name=FILE_NAME)
    # Make writable: one click, then the diagram is edited as any other
    window.edit_anyway_button.click()
    assert not window.read_only and window.lock_row.isHidden()
    assert os.stat(path).st_mode & stat.S_IWUSR
    assert window.add_block("flight") == "Unit"
    assert load_blocks(path).block("Unit") is not None
    assert backup_path(path).read_bytes() == before


def test_a_folder_that_takes_no_file_opens_read_only(
    folder: Path, qtbot: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    import hds.gui.block_file_commands as commands

    real = os.access
    monkeypatch.setattr(
        commands.os, "access", lambda p, m: False if Path(p) == folder else real(p, m)
    )
    window = _open(folder, qtbot)
    assert window.read_only
    assert window.lock_label.text() == S.SYS_FOLDER_READ_ONLY.format(folder=folder)
    assert window.edit_anyway_button.isHidden()  # nothing to click


# ---- CHK-B04 -------------------------------------------------------------------------------------
def test_a_change_on_the_system_tab_keeps_the_comments(folder: Path, qtbot: object) -> None:
    path = folder / FILE_NAME
    window = _open(folder, qtbot)
    assert window.add_block("flight") == "Unit"
    assert path.read_text(encoding="utf-8").startswith(HEAD)
    window.undo_stack.undo()
    text = path.read_text(encoding="utf-8")
    assert text.startswith(HEAD) and load_blocks(path).block("Unit") is None


# ---- CHK-B05 -------------------------------------------------------------------------------------
def _defaults(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, str]]:
    seen: list[tuple[str, str]] = []

    def answer(box: QMessageBox) -> int:
        default, escape = box.defaultButton(), box.escapeButton()
        cancel = box.button(QMessageBox.StandardButton.Cancel)
        seen.append(("default", "Cancel" if default is cancel else default.text()))
        seen.append(("escape", "Cancel" if escape is cancel else escape.text()))
        box.done(0)
        return 0

    monkeypatch.setattr(QMessageBox, "exec", answer)
    return seen


def test_open_anyway_and_save_over_it_default_to_cancel(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    shutil.copy(FIX / "bench.yml", tmp_path / "bench.yml")
    bench = tmp_path / "bench.yml"
    seen = _defaults(monkeypatch)
    holder = LockInfo(4242, "bench-pc", "2026-12-25 10:00 UTC", "token")
    assert not window.ask_locked(bench, holder)
    assert seen == [("default", "Cancel"), ("escape", "Cancel")]
    seen.clear()
    assert window.open_file(bench)
    assert not window.ask_overwrite(bench)
    assert seen == [("default", "Cancel"), ("escape", "Cancel")]
