# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""LAG-11 (speed audit R220): each new text in the head of the System tab (the count of the
values to fill in, `counting (12 of 150)`, Saved, the open harness) asked for a new layout that
went up to the tabs of the window, and Qt laid out and painted the whole tab page again: the
toolbar, the side panel and, on Windows, the drawing (40-150 ms on a 150-link project, every 2 s
while the count ran). The head row is now laid out in a box of its own: a new text lays out the
head row alone, and the head is as high as before. The devices and values are EXAMPLE data."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from PySide6.QtCore import QEvent, QObject
from PySide6.QtWidgets import QApplication

from hds.blocks import FILE_NAME
from hds.gui.block_editor import BlockEditor, HeadBar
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
    if blocks._fill is not None:  # the count of the values to fill in ends (it changes the head)
        blocks._fill.finish()
    for _ in range(3):
        QApplication.processEvents()
    return blocks


class _Events(QObject):
    """Counts the layout requests and the paints of the widgets it watches."""

    def __init__(self) -> None:
        super().__init__()
        self.seen: list[tuple[str, QObject]] = []

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if event.type() in (QEvent.Type.LayoutRequest, QEvent.Type.Paint):
            self.seen.append((event.type().name, watched))
        return False


def test_a_new_head_text_lays_out_the_head_alone(window: MainWindow, system: BlockEditor) -> None:
    """R-PERF-46: a longer state text widens the state at the right of the head and narrows the
    title, as before, but neither the editor nor the tabs are laid out again, and the toolbar is
    not painted again."""
    for _ in range(3):
        QApplication.processEvents()
    events = _Events()
    watched = [system, window.tabs, system.toolbar]
    for w in watched:
        w.installEventFilter(events)
    before = system.counts.width()
    system.counts.setText(system.counts.text() + " · values to fill in: counting (12 of 150)…")
    for _ in range(3):
        QApplication.processEvents()
    assert system.counts.width() > before  # the head row was laid out
    assert [(kind, w) for kind, w in events.seen if kind == "LayoutRequest"] == []
    assert [w for kind, w in events.seen if kind == "Paint" and w is system.toolbar] == []
    for w in watched:
        w.removeEventFilter(events)


def test_the_head_is_as_high_as_its_row(system: BlockEditor) -> None:
    """The box of the head gives the row the whole box and asks for the height the row asks
    for, also after the row asked for more (a larger font)."""
    bar = system.counts.parentWidget().parentWidget()
    assert isinstance(bar, HeadBar)
    assert bar.inner.geometry() == bar.rect()
    assert bar.height() == bar.inner.sizeHint().height()
    font = system.counts.font()
    font.setPointSizeF(font.pointSizeF() * 2)
    system.title.setFont(font)
    for _ in range(4):
        QApplication.processEvents()
    assert bar.height() == bar.inner.sizeHint().height()
    assert bar.inner.geometry() == bar.rect()
