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
from hds.gui.block_canvas import BlockCanvas
from hds.gui.main_window import MainWindow


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    root = tmp_path / "flatsat"
    shutil.copytree(EXAMPLES / "flatsat", root)
    return root


def _fit_zoom(canvas: BlockCanvas) -> float:
    """The zoom that Fit gives now (the view is put back as it was)."""
    keep = canvas.transform()
    canvas._fit_view()
    zoom = canvas.zoom()
    canvas.setTransform(keep)
    return zoom


def test_system_tab_first_shown_after_a_harness_is_fitted(
    window: MainWindow, flatsat: Path, qtbot: object
) -> None:
    assert window.open_file(flatsat / "W101.yml")
    editor = window.system.editor
    assert editor is not None and not editor.canvas.isVisible()
    hidden = editor.canvas.zoom()
    window.tabs.setCurrentWidget(window.system)
    canvas = editor.canvas
    qtbot.waitUntil(canvas.isVisible)  # type: ignore[attr-defined]
    # the same zoom as Fit now: not the one of the hidden view (0.24 instead of 0.55)
    qtbot.waitUntil(lambda: abs(canvas.zoom() - _fit_zoom(canvas)) < 0.01)  # type: ignore[attr-defined]
    assert canvas.zoom() > hidden


def test_a_zoom_the_person_chose_stays(window: MainWindow, flatsat: Path, qtbot: object) -> None:
    assert window.open_file(flatsat / "W101.yml")
    editor = window.system.editor
    assert editor is not None
    window.tabs.setCurrentWidget(window.system)
    canvas = editor.canvas
    qtbot.waitUntil(lambda: abs(canvas.zoom() - _fit_zoom(canvas)) < 0.01)  # type: ignore[attr-defined]
    canvas.zoom_in()
    zoomed = canvas.zoom()
    width = canvas.width()
    window.resize(window.width() - 100, window.height())
    qtbot.waitUntil(lambda: canvas.width() != width)  # type: ignore[attr-defined]
    QApplication.processEvents()
    assert abs(canvas.zoom() - zoomed) < 1e-6
