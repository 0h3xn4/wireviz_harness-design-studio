# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""LAG3-07: with the focus on the head line of the System tab, NVDA read the whole line again
(about 25 words) at each step of the count of the values to fill in, every 2 s, because each
new text of the line was a new name. The name of the line leaves out how far the count is; the
line and its tooltip keep the numbers. The devices and values are EXAMPLE data."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

from hds.blocks import FILE_NAME
from hds.gui import strings as S
from hds.gui.block_editor import BlockEditor
from hds.gui.block_editor_head import head_spoken
from hds.gui.main_window import MainWindow

ROOT = Path(__file__).resolve().parents[2]
PROJECT = ROOT / "tests" / "fixtures" / "project"
PLAN = """\
format: 1
title: Head test (EXAMPLE)
blocks:
  OBC: {type: flight, models: [FM]}
  PCDU: {type: flight, models: [FM]}
interfaces:
- {id: IF-1, from: OBC, to: PCDU, name: 28 V power, type: power}
"""


@pytest.fixture
def system(window: MainWindow, tmp_path: Path) -> BlockEditor:
    folder = tmp_path / "project"
    shutil.copytree(PROJECT, folder)
    (folder / FILE_NAME).write_text(PLAN, encoding="utf-8")
    assert window.open_file(folder / "W001.yml")
    blocks = window.show_block_diagram()
    assert blocks is not None
    QApplication.processEvents()
    if blocks._fill is not None:
        blocks._fill.finish()
    for _ in range(3):
        QApplication.processEvents()
    return blocks


def test_the_spoken_head_leaves_out_how_far_the_count_is() -> None:
    line = "Saved · 0 errors · " + S.BLK_TO_FILL_COUNTING.format(k=82, n=400)
    assert head_spoken(line) == "Saved · 0 errors · " + S.BLK_TO_FILL_COUNTING_SPOKEN
    assert head_spoken("Saved · 3 values to fill in") == "Saved · 3 values to fill in"


def test_the_head_line_gets_a_new_name_only_when_it_says_something_new(
    system: BlockEditor, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-A11Y-130: 20 steps of a count of 400 harnesses give the line 20 texts but one name;
    the end of the count gives it its last name."""
    names: list[str] = []
    texts: list[str] = []
    for k in range(0, 400, 20):
        counting = S.BLK_TO_FILL_COUNTING.format(k=k, n=400)
        monkeypatch.setattr(system, "fill_text", lambda c=counting: c)
        system._fill_progress()
        texts.append(system.counts.text())
        if not names or names[-1] != system.counts.accessibleName():
            names.append(system.counts.accessibleName())
    assert len(set(texts)) == 20 and all("of 400" in t for t in texts)
    assert len(names) == 1 and "of 400" not in names[0]
    assert S.BLK_TO_FILL_COUNTING_SPOKEN + " · " in names[0]
    monkeypatch.setattr(system, "fill_text", lambda: S.BLK_TO_FILL[1].format(n=7))
    system._update_head()
    assert system.counts.accessibleName() == system.counts.text()
    assert "of 400" in system.counts.toolTip() or system.counts.text() in system.counts.toolTip()
