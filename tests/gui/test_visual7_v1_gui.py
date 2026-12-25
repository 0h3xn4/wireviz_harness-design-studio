# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Visual audit 7, batch V1 (VIS7-01): opening a harness cut the right side of the drawing. The
canvas was fitted before the Inspector appeared beside it; now a fit is done again as the size
of the canvas settles, until the person zooms, clicks, scrolls or types on it. Each test fails
before the fix. The project is the flatsat example (EXAMPLE data)."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from PySide6.QtCore import QRectF, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from hds.gui.main_window import MainWindow

FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def fs(tmp_path: Path) -> Path:
    folder = tmp_path / "fs"
    shutil.copytree(FLATSAT, folder, ignore=shutil.ignore_patterns("out"))
    return folder


def _settle() -> None:
    for _ in range(10):
        QApplication.processEvents()


def _shown(window: MainWindow) -> QRectF:
    canvas = window.canvas
    return canvas.mapToScene(canvas.viewport().rect()).boundingRect()


@pytest.mark.parametrize("name", ["W201.yml", "W101.yml"])
def test_an_opened_harness_shows_whole_once_the_inspector_is_there(
    window: MainWindow, fs: Path, name: str
) -> None:
    window.resize(1280, 728)
    _settle()
    before = window.canvas.size()
    assert window.open_file(fs / name)
    _settle()
    assert window.canvas.size() != before  # the Inspector took its place: the canvas changed
    assert _shown(window).contains(window.canvas.content_rect())


def test_a_new_size_fits_again_until_the_person_zooms(window: MainWindow, fs: Path) -> None:
    assert window.open_file(fs / "W201.yml")
    _settle()
    window.resize(900, 700)
    _settle()
    assert _shown(window).contains(window.canvas.content_rect())  # still fitted
    window.canvas.zoom_in()
    zoom = window.canvas.transform().m11()
    window.resize(1300, 800)
    _settle()
    assert window.canvas.transform().m11() == pytest.approx(zoom)  # the chosen zoom stays


def test_a_click_on_the_canvas_keeps_the_view(window: MainWindow, fs: Path) -> None:
    assert window.open_file(fs / "W201.yml")
    _settle()
    canvas = window.canvas
    QTest.mouseClick(
        canvas.viewport(), Qt.MouseButton.LeftButton, pos=canvas.viewport().rect().topLeft()
    )
    zoom = canvas.transform().m11()
    window.resize(700, 600)
    _settle()
    assert canvas.transform().m11() == pytest.approx(zoom)
    window.canvas.fit()  # View > Fit fits again, and keeps fitting as the size settles
    window.resize(1300, 800)
    _settle()
    assert _shown(window).contains(canvas.content_rect())
