# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The application icon and logo (the logo of HDS 5.3).

The logo shows what the program does: a device connector with pins (left), a bundle of three
wires held by a tie, a branch point that splits the bundle to two connectors (right), a check mark
for the design-rule checks, and an orbit and a star for the spacecraft. A lighter rim keeps the
tile visible on the dark panels of Ubuntu and Windows.

The one drawing is `hds/gui/resources/harness-design-studio.svg` (package data); the installers
use the same file. Qt SVG is already needed by the Preview tab, so the icon is rendered from it.
"""

from __future__ import annotations

from importlib import resources

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

SIZES = (16, 24, 32, 48, 64, 128, 256)
SVG_NAME = "harness-design-studio.svg"


def logo_svg() -> bytes:
    """The bytes of the logo SVG shipped with the package."""
    return resources.files("hds.gui").joinpath("resources").joinpath(SVG_NAME).read_bytes()


def logo_pixmap(size: int, dpr: float = 1.0) -> QPixmap:
    """The logo as a square pixmap of `size` logical px (needs a QGuiApplication)."""
    side = max(1, round(size * dpr))
    pm = QPixmap(side, side)
    pm.fill(Qt.GlobalColor.transparent)
    renderer = QSvgRenderer(QByteArray(logo_svg()))
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(p, QRectF(0, 0, side, side))
    p.end()
    pm.setDevicePixelRatio(dpr)
    return pm


def app_icon() -> QIcon:
    """The logo at 16 to 256 px, for the window and the task bar (needs a QGuiApplication)."""
    icon = QIcon()
    for size in SIZES:
        icon.addPixmap(logo_pixmap(size))
    return icon
