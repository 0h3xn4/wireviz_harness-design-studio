# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The values to fill in in the head of the System tab follow a change of the config of a kind of
harness, `config/kinds/<KIND>/` (CHKI-04, roadmap R230): the files that make the tab read the
harnesses again, and the key of the count, held only `config/*.json`, so after the Bench team's
standard changed outside HDS the head kept the old count. All values are EXAMPLE data."""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

from hds.gui.block_editor import BlockEditor
from hds.gui.block_editor_base import folder_key
from hds.gui.main_window import MainWindow

FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"
COVER = ("cover_company", "cover_contact", "cover_document_number", "cover_release", "cover_title")


@pytest.fixture
def flatsat(window: MainWindow, tmp_path: Path) -> tuple[BlockEditor, Path]:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)
    assert window.open_file(folder / "W106.yml")
    editor = window.show_block_diagram()
    assert editor is not None
    editor.show_model.setCurrentIndex(editor.show_model.findData(""))  # every model: the count
    QApplication.processEvents()
    return editor, folder


def _count(editor: BlockEditor) -> int:
    for _ in range(3):
        total = editor.fill_total()
        if total is not None:
            return total
        assert editor._fill is not None
        editor._fill.finish()
    raise AssertionError("the values to fill in were not counted")


def _fresh(editor: BlockEditor) -> int:
    """The count with nothing kept: every harness read and counted again."""
    editor._fill = None
    editor.read_harnesses(force=True)
    return _count(editor)


def test_the_count_follows_the_config_of_a_kind_changed_outside(
    flatsat: tuple[BlockEditor, Path], window: MainWindow
) -> None:
    """R-CHKI-04: the Bench team sets its cover values to null in config/kinds/Bench/plan.json
    (a team standard taken with git; a key left out takes the base value since 6.48.0): after
    the window comes back to the front the head counts as a fresh count does."""
    editor, folder = flatsat
    before = _count(editor)
    plan = folder / "config" / "kinds" / "Bench" / "plan.json"
    data = json.loads(plan.read_text("utf-8"))
    for key in COVER:
        data[key] = None
    plan.write_text(json.dumps(data, indent=2), "utf-8")
    st = plan.stat()
    os.utime(plan, ns=(st.st_atime_ns, st.st_mtime_ns + 2_000_000_000))
    assert "config/kinds/Bench/plan.json" in [k[0] for k in folder_key(folder)]
    assert editor.harnesses_on_disk_changed()
    window.system.refresh()
    QApplication.processEvents()
    after = _count(editor)
    assert after > before  # each Bench harness has its cover values to fill in now
    assert after == _fresh(editor)
