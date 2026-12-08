# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The look of the Workbench (the design of HDS 5.3): tokens, palette, style sheet, widget style,
bundled fonts and the manager that follows the light or dark scheme of the system.

`tokens.py` is the one source of colours, type sizes, gaps and radii; it imports no Qt. Import
the manager and the helpers from here (`from hds.gui.theme import current_theme`).
"""

from hds.gui.theme.manager import MODES, ThemeManager, apply_theme, current_theme, mark, os_scheme
from hds.gui.theme.palette import ROLES, build_palette
from hds.gui.theme.qss import stylesheet

__all__ = [
    "MODES",
    "ROLES",
    "ThemeManager",
    "apply_theme",
    "build_palette",
    "current_theme",
    "mark",
    "os_scheme",
    "stylesheet",
]
