# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The bundled fonts: Inter for the interface and JetBrains Mono for IDs, pin numbers and paths.

Both are under the SIL Open Font License 1.1; the font files and their licence texts are package
data (`hds/gui/resources/fonts/`). They are read from the installed package and registered with
`QFontDatabase`; nothing is fetched and no system font is needed. When the files are missing the
interface falls back to the system font.
"""

from __future__ import annotations

from importlib import resources
from typing import TYPE_CHECKING

from PySide6.QtCore import QByteArray
from PySide6.QtGui import QFont, QFontDatabase

from hds.gui.theme.tokens import FONT_MONO, FONT_UI

if TYPE_CHECKING:  # importlib.resources.abc is new in Python 3.11
    from importlib.resources.abc import Traversable

UI_FAMILY = FONT_UI
MONO_FAMILY = FONT_MONO
FONT_FILES = (
    "Inter-Regular.ttf",
    "Inter-Medium.ttf",
    "Inter-SemiBold.ttf",
    "JetBrainsMono-Regular.ttf",
    "JetBrainsMono-Medium.ttf",
)
LICENCE_FILES = ("OFL-1.1-Inter.txt", "OFL-1.1-JetBrains-Mono.txt")

_loaded: list[str] | None = None


def fonts_folder() -> Traversable:
    """The folder of the bundled fonts inside the installed package."""
    return resources.files("hds.gui").joinpath("resources").joinpath("fonts")


def load_fonts() -> list[str]:
    """Register the bundled fonts once (needs a QGuiApplication); the family names available."""
    global _loaded
    if _loaded is not None:
        return _loaded
    families: list[str] = []
    folder = fonts_folder()
    for name in FONT_FILES:
        entry = folder.joinpath(name)
        if not entry.is_file():
            continue
        fid = QFontDatabase.addApplicationFontFromData(QByteArray(entry.read_bytes()))
        if fid >= 0:
            families += [x for x in QFontDatabase.applicationFontFamilies(fid) if x not in families]
    _loaded = families
    return families


def ui_family() -> str:
    """Inter when it is bundled and loaded, otherwise the system's default font."""
    if UI_FAMILY in load_fonts():
        return UI_FAMILY
    return QFontDatabase.systemFont(QFontDatabase.SystemFont.GeneralFont).family()


def mono_family() -> str:
    """JetBrains Mono when it is bundled and loaded, otherwise the system's fixed-width font."""
    if MONO_FAMILY in load_fonts():
        return MONO_FAMILY
    return QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont).family()


def weight(value: int) -> QFont.Weight:
    """The Qt weight for one of the three weights of the design language (400, 500, 600)."""
    return {400: QFont.Weight.Normal, 500: QFont.Weight.Medium, 600: QFont.Weight.DemiBold}[value]
