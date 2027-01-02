# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The values to fill in in the head of the System tab come from the counts kept in the user's
cache folder when a project opens again (LAG3-05: 17-28 s of counting after each open of a
400-harness project on Windows), and they are the counts of a fresh count, also after a change
made outside HDS while the program was closed. All values are EXAMPLE data."""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path
from typing import Any

import pytest
from PySide6.QtWidgets import QApplication

from hds import count_cache
from hds.gui import fill_count
from hds.gui.block_editor import BlockEditor
from hds.gui.main_window import MainWindow

FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"


def _system(window: MainWindow, folder: Path) -> BlockEditor:
    assert window.open_file(folder / "W106.yml")
    editor = window.show_block_diagram()
    assert editor is not None
    editor.show_model.setCurrentIndex(editor.show_model.findData(""))  # every model: the count
    QApplication.processEvents()
    return editor


def _count(editor: BlockEditor) -> int:
    for _ in range(3):
        total = editor.fill_total()
        if total is not None:
            return total
        assert editor._fill is not None
        editor._fill.finish()
    raise AssertionError("the values to fill in were not counted")


def _reopened(editor: BlockEditor) -> int:
    """The count as after a new start: nothing kept in memory, every harness read again."""
    count_cache._entries.clear()
    count_cache._loaded_from.clear()
    editor._fill = None
    editor.read_harnesses(force=True)
    return _count(editor)


def test_a_project_opened_again_takes_the_kept_counts(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-PERF-100: once counted, the project counts nothing again at its next open: the head
    shows the same total from the cache file; after the config of a kind changed outside HDS
    the total is the one of a count with no cache."""
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)
    editor = _system(window, folder)
    first = _count(editor)
    assert count_cache.cache_file().is_file()

    counted: list[int] = []
    real = fill_count.count_values_apart

    def counting(view: Any) -> tuple[int, int]:
        counted.append(1)
        return real(view)

    monkeypatch.setattr(fill_count, "count_values_apart", counting)
    assert _reopened(editor) == first
    assert counted == []  # every harness from the cache

    plan = folder / "config" / "kinds" / "Bench" / "plan.json"
    data = json.loads(plan.read_text("utf-8"))
    for key in [k for k in data if k.startswith("cover_")]:
        data[key] = None  # no value for Bench (6.48.0: a left-out key takes the base value)
    plan.write_text(json.dumps(data, indent=2), "utf-8")
    st = plan.stat()
    os.utime(plan, ns=(st.st_atime_ns, st.st_mtime_ns + 2_000_000_000))
    changed = _reopened(editor)
    assert counted  # the Bench harnesses were counted again
    assert changed > first  # their cover values are to fill in now
    monkeypatch.setattr(count_cache, "CACHE_FILE", tmp_path / "empty" / count_cache.FILE_NAME)
    assert changed == _reopened(editor)  # the count of a session with no cache
