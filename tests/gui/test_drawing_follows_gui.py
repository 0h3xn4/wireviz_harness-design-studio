# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""While the drawing of a big block diagram follows from the worker, the head of the System tab
says so (CHKI-06, roadmap R230): the canvas keeps the lines and link colours of before the change
for the 2 to 8 s of the drawing of 400 links, and the busy pointer over the canvas was the only
sign, not seen when the person works with the keyboard or in the Properties, and not heard with a
screen reader. All values are EXAMPLE data."""

from __future__ import annotations

import shutil
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from PySide6.QtWidgets import QApplication

from hds.blocks import FILE_NAME
from hds.gui import a11y, block_editor_head
from hds.gui import strings as S
from hds.gui.block_editor import BlockEditor
from hds.gui.block_editor_head import head_spoken
from hds.gui.main_window import MainWindow

PROJECT = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "project"
PLAN = """\
format: 1
title: Drawing follows (EXAMPLE)
blocks:
  OBC: {type: flight, models: [FM], x: 40, y: 40, width: 160, height: 80}
  PCDU: {type: flight, models: [FM], x: 400, y: 40, width: 160, height: 80}
  Payload: {type: flight, models: [FM], x: 40, y: 300, width: 160, height: 80}
interfaces:
- {id: IF-1, from: OBC, to: PCDU, name: 28 V power, type: power}
- {id: IF-2, from: OBC, to: Payload, name: RS422 data, type: data}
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
    return blocks


def test_the_head_says_that_the_drawing_follows(system: BlockEditor) -> None:
    """R-CHKI-06: a change of a slow diagram (drawn in the worker) puts "Drawing…" into the
    head, which stays while the drawing follows; once the drawing is shown the head is as
    before. A diagram that draws at once never shows it."""
    canvas = system.canvas
    assert S.BLK_DRAWING_FOLLOWS not in system.counts.text()
    canvas.select(["block:OBC"])
    canvas.move_selection(40, 20)  # drawn at once
    assert not canvas.drawing_follows()
    assert S.BLK_DRAWING_FOLLOWS not in system.counts.text()
    canvas.slow = True
    canvas.move_selection(40, 20)
    assert canvas.drawing_follows()
    assert S.BLK_DRAWING_FOLLOWS in system.counts.text()
    # a screen reader reads the text of the label, without how far a count is (LAG3-07)
    assert system.counts.accessibleName() == head_spoken(system.counts.text())
    assert S.BLK_DRAWING_FOLLOWS in system.counts.accessibleName()
    canvas.finish_drawing()
    assert not canvas.drawing_follows()
    assert S.BLK_DRAWING_FOLLOWS not in system.counts.text()


def test_the_drawing_description_says_that_the_drawing_follows_without_a_notice(
    system: BlockEditor, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-A11Y-121 (LAG3-08): while a drawing follows from the worker, the description of the
    drawing ends in "Drawing: the lines and colours follow.", so NVDA+Tab on it says so; that
    end is never announced (one notice per change would be chatty), and it goes once the
    drawing is shown."""
    said: list[str] = []
    monkeypatch.setattr(a11y, "announce", lambda widget, text: said.append(text))
    monkeypatch.setattr(a11y, "sys", SimpleNamespace(platform="win32"))  # NVDA's platform
    monkeypatch.setattr(a11y, "has_focus_in", lambda widget: True)
    canvas = system.canvas
    canvas.select(["block:OBC"])
    selected = canvas.accessibleDescription()
    assert S.SYS_CANVAS_DRAWING_FOLLOWS not in selected
    said.clear()
    canvas.slow = True
    canvas.move_selection(40, 20)
    assert canvas.drawing_follows()
    assert canvas.accessibleDescription() == f"{selected} {S.SYS_CANVAS_DRAWING_FOLLOWS}"
    assert not any(S.SYS_CANVAS_DRAWING_FOLLOWS in text for text in said)
    canvas.finish_drawing()
    QApplication.processEvents()
    assert canvas.accessibleDescription() == selected == canvas.describe()
    canvas.select(["block:PCDU"])  # a new selection is said, without the drawing
    assert said[-1] == canvas.describe()


def test_the_status_of_a_big_project_is_said_once_when_it_comes_late(
    system: BlockEditor, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-A11Y-121 (LAG3-08): the status of the links read beside the window is said once when
    it comes more than 2 s after the opening (a screen reader user heard nothing of it); a
    quick reading says nothing."""
    said: list[str] = []
    monkeypatch.setattr(block_editor_head, "announce", lambda widget, text: said.append(text))
    assert system.verification is not None
    block_editor_head.say_status_in(system, time.monotonic())  # a quick reading
    block_editor_head.say_status_in(system, None)  # no reading after an opening
    assert said == []
    block_editor_head.say_status_in(system, time.monotonic() - 3.0)
    status = block_editor_head.status_whole(system)  # the whole sentence (VIS10-19)
    assert status is not None and said == [S.SYS_STATUS_IN.format(status=status)]
    system._reading_since = time.monotonic() - 3.0
    system._harnesses_read()
    assert system._reading_since is None  # said at most once for an opening
