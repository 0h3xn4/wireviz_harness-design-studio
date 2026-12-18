# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Visual audit 3, VIS3-10: the System tab filled while hidden (a harness of the project opened
first) fits the diagram to the view when it shows, not to the size the hidden view had; a zoom
the person chose stays.

All values are EXAMPLE data (the flatsat example), not a real design."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

from hds.example_copy import EXAMPLES
from hds.gui.main_window import MainWindow


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    root = tmp_path / "flatsat"
    shutil.copytree(EXAMPLES / "flatsat", root)
    return root


def _settle(qtbot: object) -> None:
    for _ in range(5):
        QApplication.processEvents()
        qtbot.wait(20)  # type: ignore[attr-defined]


def test_system_tab_first_shown_after_a_harness_is_fitted(
    window: MainWindow, flatsat: Path, qtbot: object
) -> None:
    assert window.open_file(flatsat / "W101.yml")
    _settle(qtbot)
    editor = window.system.editor
    assert editor is not None and not editor.canvas.isVisible()
    window.tabs.setCurrentWidget(window.system)
    _settle(qtbot)
    canvas = editor.canvas
    shown = canvas.zoom()
    canvas.fit()
    assert abs(canvas.zoom() - shown) < 0.01  # the same as Fit now: not the hidden view's zoom


def test_a_zoom_the_person_chose_stays(window: MainWindow, flatsat: Path, qtbot: object) -> None:
    assert window.open_file(flatsat / "W101.yml")
    _settle(qtbot)
    editor = window.system.editor
    assert editor is not None
    window.tabs.setCurrentWidget(window.system)
    _settle(qtbot)
    canvas = editor.canvas
    canvas.zoom_in()
    zoomed = canvas.zoom()
    window.resize(window.width() - 100, window.height())
    _settle(qtbot)
    assert abs(canvas.zoom() - zoomed) < 1e-6
