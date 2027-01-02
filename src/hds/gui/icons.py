# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
# ruff: noqa: E501  (one icon path per line)
"""The icons of the Workbench (the icon set of HDS 5.3): vector icons painted with QPainter.

Each icon is a few SVG path strings in a 24 x 24 grid, turned into a `QPainterPath` once and
drawn as strokes with round caps, in any colour and size. A `QIcon` made here paints itself in
the colour of a theme token at paint time, so it follows the light and the dark theme.

    icon("undo")                      -> QIcon in the text colour
    icon("error", "status.critical")  -> QIcon in a status colour
    pixmap("info", 16, colour)        -> QPixmap

The geometry is from the Lucide icon set (ISC licence), which includes icons from Feather (MIT
licence), except the icons at the end of `ICONS` (own geometry, drawn for HDS). Both licence texts, with their copyright notices, ship as package data in
`hds/gui/resources/LICENSE-icons.txt`.
"""

from __future__ import annotations

import math
import re
from typing import Final

from PySide6.QtCore import QPointF, QRect, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QIconEngine, QPainter, QPainterPath, QPen, QPixmap

from hds.gui.theme import ThemeManager, current_theme

GRID: Final = 24.0  # the drawing grid of the icons

# name -> path strings in the 24 x 24 grid (the comment names the Lucide icon)
ICONS: Final[dict[str, tuple[str, ...]]] = {
    # ---- files ----
    # file-plus
    "new": (
        "M6 22a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h8a2.4 2.4 0 0 1 1.704.706l3.588 3.588A2.4 2.4 0 0 1 20 8v12a2 2 0 0 1-2 2z",
        "M14 2v5a1 1 0 0 0 1 1h5",
        "M9 15h6",
        "M12 18v-6",
    ),
    # folder-open
    "open": (
        "m6 14 1.5-2.9A2 2 0 0 1 9.24 10H20a2 2 0 0 1 1.94 2.5l-1.54 6a2 2 0 0 1-1.95 1.5H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h3.9a2 2 0 0 1 1.69.9l.81 1.2a2 2 0 0 0 1.67.9H18a2 2 0 0 1 2 2v2",
    ),
    # save
    "save": (
        "M15.2 3a2 2 0 0 1 1.4.6l3.8 3.8a2 2 0 0 1 .6 1.4V19a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2z",
        "M17 21v-7a1 1 0 0 0-1-1H8a1 1 0 0 0-1 1v7",
        "M7 3v4a1 1 0 0 0 1 1h7",
    ),
    # file-pen
    "save-as": (
        "M12.659 22H18a2 2 0 0 0 2-2V8a2.4 2.4 0 0 0-.706-1.706l-3.588-3.588A2.4 2.4 0 0 0 14 2H6a2 2 0 0 0-2 2v9.34",
        "M14 2v5a1 1 0 0 0 1 1h5",
        "M10.378 12.622a1 1 0 0 1 3 3.003L8.36 20.637a2 2 0 0 1-.854.506l-2.867.837a.5.5 0 0 1-.62-.62l.836-2.869a2 2 0 0 1 .506-.853z",
    ),
    # file-output
    "export": (
        "M4.226 20.925A2 2 0 0 0 6 22h12a2 2 0 0 0 2-2V8a2.4 2.4 0 0 0-.706-1.706l-3.588-3.588A2.4 2.4 0 0 0 14 2H6a2 2 0 0 0-2 2v3.127",
        "M14 2v5a1 1 0 0 0 1 1h5",
        "m5 11-3 3",
        "m5 17-3-3h10",
    ),
    # folder-output
    "export-project": (
        "M2 7.5V5a2 2 0 0 1 2-2h3.9a2 2 0 0 1 1.69.9l.81 1.2a2 2 0 0 0 1.67.9H20a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H4a2 2 0 0 1-1.73-1",
        "M2 13h10",
        "m5 10-3 3 3 3",
    ),
    # log-out
    "quit": (
        "m16 17 5-5-5-5",
        "M21 12H9",
        "M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4",
    ),
    # book-open
    "example": (
        "M12 7v14",
        "M3 18a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1h5a4 4 0 0 1 4 4a4 4 0 0 1 4-4h5a1 1 0 0 1 1 1v13a1 1 0 0 1-1 1h-6a3 3 0 0 0-3 3a3 3 0 0 0-3-3z",
    ),
    # layout-panel-top: the start card with its row of example and manual (REC-20)
    "start-row": (
        "M4 3h16a1 1 0 0 1 1 1v5a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1z",
        "M4 14h5a1 1 0 0 1 1 1v5a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1v-5a1 1 0 0 1 1-1z",
        "M15 14h5a1 1 0 0 1 1 1v5a1 1 0 0 1-1 1h-5a1 1 0 0 1-1-1v-5a1 1 0 0 1 1-1z",
    ),
    # history
    "recent": (
        "M3 12a9 9 0 1 0 9-9a9.75 9.75 0 0 0-6.74 2.74L3 8",
        "M3 3v5h5",
        "M12 7v5l4 2",
    ),
    # ---- edit ----
    # search
    "search": (
        "M3 11a8 8 0 1 0 16 0a8 8 0 1 0-16 0",
        "m21 21-4.34-4.34",
    ),
    # arrow-left-right
    "connect": (
        "M8 3 4 7l4 4",
        "M4 7h16",
        "m16 21 4-4-4-4",
        "M20 17H4",
    ),
    # undo-2
    "undo": (
        "M9 14 4 9l5-5",
        "M4 9h10.5a5.5 5.5 0 0 1 5.5 5.5a5.5 5.5 0 0 1-5.5 5.5H11",
    ),
    # redo-2
    "redo": (
        "m15 14 5-5-5-5",
        "M20 9H9.5A5.5 5.5 0 0 0 4 14.5A5.5 5.5 0 0 0 9.5 20H13",
    ),
    # plug
    "connector": (
        "M12 22v-5",
        "M15 8V2",
        "M17 8a1 1 0 0 1 1 1v4a4 4 0 0 1-4 4h-4a4 4 0 0 1-4-4V9a1 1 0 0 1 1-1z",
        "M9 8V2",
    ),
    # link (two ends joined)
    "splice": (
        "M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71",
        "M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71",
    ),
    # library
    "library": (
        "m16 6 4 14",
        "M12 6v14",
        "M8 8v12",
        "M4 4v16",
    ),
    # cable
    "wire": (
        "M17 19a1 1 0 0 1-1-1v-2a2 2 0 0 1 2-2h2a2 2 0 0 1 2 2v2a1 1 0 0 1-1 1z",
        "M17 21v-2",
        "M19 14V6.5a1 1 0 0 0-7 0v11a1 1 0 0 1-7 0V10",
        "M21 21v-2",
        "M3 5V3",
        "M4 10a2 2 0 0 1-2-2V6a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2a2 2 0 0 1-2 2z",
        "M7 5V3",
    ),
    # drawn for HDS (not Lucide): pins on two sides joined by wires, not the cable of "wire"
    "connect-pins": (
        "M3 5h2v2H3z",
        "M3 11h2v2H3z",
        "M3 17h2v2H3z",
        "M19 5h2v2h-2z",
        "M19 11h2v2h-2z",
        "M19 17h2v2h-2z",
        "M7 6h10",
        "M7 12h10",
        "M7 18h10",
    ),
    # zoom-in
    "zoom-in": (
        "M3 11a8 8 0 1 0 16 0a8 8 0 1 0-16 0",
        "m21 21-4.35-4.35",
        "M11 8v6",
        "M8 11h6",
    ),
    # zoom-out
    "zoom-out": (
        "M3 11a8 8 0 1 0 16 0a8 8 0 1 0-16 0",
        "m21 21-4.35-4.35",
        "M8 11h6",
    ),
    # maximize
    "fit": (
        "M8 3H5a2 2 0 0 0-2 2v3",
        "M21 8V5a2 2 0 0 0-2-2h-3",
        "M3 16v3a2 2 0 0 0 2 2h3",
        "M16 21h3a2 2 0 0 0 2-2v-3",
    ),
    # merge (inputs that join into one output)
    "joint": (
        "m8 6 4-4 4 4",
        "M12 2v10.3a4 4 0 0 1-1.172 2.872L4 22",
        "m20 22-5-5",
    ),
    # split (one cable into single wires)
    "ungroup": (
        "M16 3h5v5",
        "M8 3H3v5",
        "M12 22v-8.3a4 4 0 0 0-1.172-2.872L3 3",
        "m15 9 6-6",
    ),
    # copy
    "copy": (
        "M10 8h10a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H10a2 2 0 0 1-2-2V10a2 2 0 0 1 2-2z",
        "M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2",
    ),
    # scissors
    "cut": (
        "M3 6a3 3 0 1 0 6 0a3 3 0 1 0-6 0",
        "M8.12 8.12 12 12",
        "M20 4 8.12 15.88",
        "M3 18a3 3 0 1 0 6 0a3 3 0 1 0-6 0",
        "M14.8 14.8 20 20",
    ),
    # clipboard-paste
    "paste": (
        "M11 14h10",
        "M16 4h2a2 2 0 0 1 2 2v1.344",
        "m17 18 4-4-4-4",
        "M8 4H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 1.793-1.113",
        "M9 2h6a1 1 0 0 1 1 1v2a1 1 0 0 1-1 1H9a1 1 0 0 1-1-1V3a1 1 0 0 1 1-1z",
    ),
    # trash-2
    "delete": (
        "M10 11v6",
        "M14 11v6",
        "M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6",
        "M3 6h18",
        "M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2",
    ),
    # square-dashed
    "select-all": (
        "M5 3a2 2 0 0 0-2 2",
        "M19 3a2 2 0 0 1 2 2",
        "M21 19a2 2 0 0 1-2 2",
        "M5 21a2 2 0 0 1-2-2",
        "M9 3h1",
        "M9 21h1",
        "M14 3h1",
        "M14 21h1",
        "M3 9v1",
        "M21 9v1",
        "M3 14v1",
        "M21 14v1",
    ),
    # ---- design ----
    # list-checks
    "check": (
        "M13 5h8",
        "M13 12h8",
        "M13 19h8",
        "m3 17 2 2 4-4",
        "m3 7 2 2 4-4",
    ),
    # sliders-horizontal
    "config": (
        "M10 5H3",
        "M12 19H3",
        "M14 3v4",
        "M16 17v4",
        "M21 12h-9",
        "M21 19h-5",
        "M21 5h-7",
        "M8 10v4",
        "M8 12H3",
    ),
    # ---- help ----
    # circle-help
    "help": (
        "M2 12a10 10 0 1 0 20 0a10 10 0 1 0 -20 0",
        "M9.09 9a3 3 0 0 1 5.83 1c0 2-3 3-3 3",
        "M12 17h.01",
    ),
    # info
    "info": (
        "M2 12a10 10 0 1 0 20 0a10 10 0 1 0 -20 0",
        "M12 16v-4",
        "M12 8h.01",
    ),
    # ---- tabs ----
    # workflow
    "harness": (
        "M5 3h4a2 2 0 0 1 2 2v4a2 2 0 0 1 -2 2h-4a2 2 0 0 1 -2 -2v-4a2 2 0 0 1 2 -2z",
        "M7 11v4a2 2 0 0 0 2 2h4",
        "M15 13h4a2 2 0 0 1 2 2v4a2 2 0 0 1 -2 2h-4a2 2 0 0 1 -2 -2v-4a2 2 0 0 1 2 -2z",
    ),
    # several harnesses at once: two ends that each lead to one harness end (R70)
    "harnesses": (
        "M4 3h3a1.5 1.5 0 0 1 1.5 1.5v3a1.5 1.5 0 0 1 -1.5 1.5h-3a1.5 1.5 0 0 1 -1.5 -1.5v-3"
        "a1.5 1.5 0 0 1 1.5 -1.5z",
        "M17 3h3a1.5 1.5 0 0 1 1.5 1.5v3a1.5 1.5 0 0 1 -1.5 1.5h-3a1.5 1.5 0 0 1 -1.5 -1.5v-3"
        "a1.5 1.5 0 0 1 1.5 -1.5z",
        "M10.5 15h3a1.5 1.5 0 0 1 1.5 1.5v3a1.5 1.5 0 0 1 -1.5 1.5h-3a1.5 1.5 0 0 1 -1.5 -1.5v-3"
        "a1.5 1.5 0 0 1 1.5 -1.5z",
        "M5.5 9v4a2 2 0 0 0 2 2h1.5",
        "M18.5 9v4a2 2 0 0 1 -2 2h-1.5",
    ),
    # Propose harnesses… (R222): the goals in their order (three lines, the first the longest)
    # beside two harness ends joined into one harness
    "propose-harnesses": (
        "M3 5h7",
        "M3 10h5",
        "M3 15h3",
        "M16 3h3a1.5 1.5 0 0 1 1.5 1.5v3a1.5 1.5 0 0 1 -1.5 1.5h-3a1.5 1.5 0 0 1 -1.5 -1.5v-3"
        "a1.5 1.5 0 0 1 1.5 -1.5z",
        "M16 15h3a1.5 1.5 0 0 1 1.5 1.5v3a1.5 1.5 0 0 1 -1.5 1.5h-3a1.5 1.5 0 0 1 -1.5 -1.5v-3"
        "a1.5 1.5 0 0 1 1.5 -1.5z",
        "M17.5 9v6",
    ),
    # network: the block diagram of the project (three blocks and their links)
    "blocks": (
        "M10 2h4a1 1 0 0 1 1 1v4a1 1 0 0 1-1 1h-4a1 1 0 0 1-1-1v-4a1 1 0 0 1 1-1z",
        "M3 16h4a1 1 0 0 1 1 1v4a1 1 0 0 1-1 1h-4a1 1 0 0 1-1-1v-4a1 1 0 0 1 1-1z",
        "M17 16h4a1 1 0 0 1 1 1v4a1 1 0 0 1-1 1h-4a1 1 0 0 1-1-1v-4a1 1 0 0 1 1-1z",
        "M5 16v-3a1 1 0 0 1 1-1h12a1 1 0 0 1 1 1v3",
        "M12 12V8",
    ),
    # table
    "wires": (
        "M12 3v18",
        "M5 3h14a2 2 0 0 1 2 2v14a2 2 0 0 1 -2 2h-14a2 2 0 0 1 -2 -2v-14a2 2 0 0 1 2 -2z",
        "M3 9h18",
        "M3 15h18",
    ),
    # eye
    "preview": (
        "M2.062 12.348a1 1 0 0 1 0-.696 10.75 10.75 0 0 1 19.876 0 1 1 0 0 1 0 .696 10.75 10.75 0 0 1-19.876 0",
        "M9 12a3 3 0 1 0 6 0a3 3 0 1 0 -6 0",
    ),
    # grid-3x3: the Pin matrix
    "pin_matrix": (
        "M5 3h14a2 2 0 0 1 2 2v14a2 2 0 0 1 -2 2h-14a2 2 0 0 1 -2 -2v-14a2 2 0 0 1 2 -2z",
        "M3 9h18",
        "M3 15h18",
        "M9 3v18",
        "M15 3v18",
    ),
    # ---- states of a finding ----
    # octagon-x
    "error": (
        "m15 9-6 6",
        "M2.586 16.726A2 2 0 0 1 2 15.312V8.688a2 2 0 0 1 .586-1.414l4.688-4.688A2 2 0 0 1 8.688 2h6.624a2 2 0 0 1 1.414.586l4.688 4.688A2 2 0 0 1 22 8.688v6.624a2 2 0 0 1-.586 1.414l-4.688 4.688a2 2 0 0 1-1.414.586H8.688a2 2 0 0 1-1.414-.586z",
        "m9 9 6 6",
    ),
    # triangle-alert
    "warning": (
        "m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3",
        "M12 9v4",
        "M12 17h.01",
    ),
    # circle-check
    "pass": (
        "M2 12a10 10 0 1 0 20 0a10 10 0 1 0 -20 0",
        "m16 9-5.5 5.5L8 12",
    ),
    # circle-dashed
    "not-checked": (
        "M10.1 2.182a10 10 0 0 1 3.8 0",
        "M13.9 21.818a10 10 0 0 1-3.8 0",
        "M17.609 3.721a10 10 0 0 1 2.69 2.7",
        "M2.182 13.9a10 10 0 0 1 0-3.8",
        "M20.279 17.609a10 10 0 0 1-2.7 2.69",
        "M21.818 10.1a10 10 0 0 1 0 3.8",
        "M3.721 6.391a10 10 0 0 1 2.7-2.69",
        "M6.391 20.279a10 10 0 0 1-2.69-2.7",
    ),
    # settings (Edit > Preferences…)
    "preferences": (
        "M12.22 2h-.44a2 2 0 0 0-2 2v.18a2 2 0 0 1-1 1.73l-.43.25a2 2 0 0 1-2 0l-.15-.08a2 2 0 0 0-2.73.73l-.22.38a2 2 0 0 0 .73 2.73l.15.1a2 2 0 0 1 1 1.72v.51a2 2 0 0 1-1 1.74l-.15.09a2 2 0 0 0-.73 2.73l.22.38a2 2 0 0 0 2.73.73l.15-.08a2 2 0 0 1 2 0l.43.25a2 2 0 0 1 1 1.73V20a2 2 0 0 0 2 2h.44a2 2 0 0 0 2-2v-.18a2 2 0 0 1 1-1.73l.43-.25a2 2 0 0 1 2 0l.15.08a2 2 0 0 0 2.73-.73l.22-.39a2 2 0 0 0-.73-2.73l-.15-.08a2 2 0 0 1-1-1.74v-.5a2 2 0 0 1 1-1.74l.15-.09a2 2 0 0 0 .73-2.73l-.22-.38a2 2 0 0 0-2.73-.73l-.15.08a2 2 0 0 1-2 0l-.43-.25a2 2 0 0 1-1-1.73V4a2 2 0 0 0-2-2z",
        "M9 12a3 3 0 1 0 6 0a3 3 0 1 0 -6 0",
    ),
    # ---- drawn for HDS (own geometry, GPL-3.0 like the code; not from Lucide): one icon per
    # meaning, so that no two menu entries share an icon (visual audit VIS-25) ----
    # a tray with an arrow going in
    "import": (
        "M3 14v4.5A1.5 1.5 0 0 0 4.5 20h15a1.5 1.5 0 0 0 1.5-1.5V14",
        "M12 3.5V14",
        "m7.5 9.5 4.5 4.5 4.5-4.5",
    ),
    # a sheet with an arrow coming in from the left
    "import-tool": (
        "M9 3.5h6.5L20 8v11.5a1 1 0 0 1-1 1H9a1 1 0 0 1-1-1V15",
        "M15 3.5V8h5",
        "M3 11.5h9",
        "m9 8.5 3 3-3 3",
    ),
    # four tiles: a set of ready parts
    "templates": (
        "M4 4h6.5v6.5H4z",
        "M13.5 4H20v6.5h-6.5z",
        "M4 13.5h6.5V20H4z",
        "M13.5 13.5H20V20h-6.5z",
    ),
    # a box with its connector pins below
    "devices": (
        "M4.5 5h15a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1h-15a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1z",
        "M8 17v3.5",
        "M12 17v3.5",
        "M16 17v3.5",
        "M8 11h8",
    ),
    # a tag
    "types": (
        "M3.5 4.5v6.2a1 1 0 0 0 .3.7l9 9a1 1 0 0 0 1.4 0l6.3-6.3a1 1 0 0 0 0-1.4l-9-9a1 1 0 0 0-.7-.3H4.5a1 1 0 0 0-1 1z",
        "M8 8h.01",
    ),
    # a stack of three sheets: a shared standard
    "standards": (
        "m12 3.5 8.5 4.5-8.5 4.5L3.5 8z",
        "m3.5 12 8.5 4.5 8.5-4.5",
        "m3.5 16 8.5 4.5 8.5-4.5",
    ),
    # a wire cut in two by a slash (not two plates: that reads as a capacitor)
    "split": (
        "M2.5 12h6.5",
        "M15 12h6.5",
        "m10 16.5 4-9",
    ),
    # three wires in a sleeve: a cable
    "cable": (
        "M2.5 8h19",
        "M2.5 12h19",
        "M2.5 16h19",
        "M8.5 5.5h7a1 1 0 0 1 1 1v11a1 1 0 0 1-1 1h-7a1 1 0 0 1-1-1v-11a1 1 0 0 1 1-1z",
    ),
    # three wires tied together at one point: a bundle
    "bundle": (
        "M2.5 6c5 0 6 6 9.5 6",
        "M2.5 12H12",
        "M2.5 18c5 0 6-6 9.5-6",
        "M12 12h9.5",
    ),
    # a sheet with a small bar chart
    "report": (
        "M6 3h12a1 1 0 0 1 1 1v16a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1z",
        "M9 17v-3",
        "M12 17v-7",
        "M15 17v-5",
    ),
    # blocks lined up at a line on the left
    "align-left": (
        "M4 3v18",
        "M8 6h11v4H8z",
        "M8 14h7v4H8z",
    ),
    # blocks lined up at a line on the top
    "align-top": (
        "M3 4h18",
        "M6 8h4v11H6z",
        "M14 8h4v7h-4z",
    ),
    # blocks lined up at a line on the right
    "align-right": (
        "M20 3v18",
        "M5 6h11v4H5z",
        "M9 14h7v4H9z",
    ),
    # blocks lined up at a line on the bottom
    "align-bottom": (
        "M3 20h18",
        "M6 5h4v11H6z",
        "M14 9h4v7h-4z",
    ),
    # blocks centred on one vertical line (a column)
    "align-centre": (
        "M12 3v18",
        "M6 6h12v4H6z",
        "M8 14h8v4H8z",
    ),
    # blocks centred on one horizontal line (a row)
    "align-middle": (
        "M3 12h18",
        "M6 6h4v12H6z",
        "M14 8h4v8h-4z",
    ),
    # three blocks with the same gaps from left to right
    "spread-across": (
        "M3 8h4v8H3z",
        "M10 8h4v8h-4z",
        "M17 8h4v8h-4z",
    ),
    # three blocks with the same gaps from top to bottom
    "spread-down": (
        "M8 3h8v4H8z",
        "M8 10h8v4H8z",
        "M8 17h8v4H8z",
    ),
    # two blocks of one size under a size mark
    "same-size": (
        "M4 4h16",
        "M4 2.5v3",
        "M20 2.5v3",
        "M4 9h7v11H4z",
        "M13 9h7v11h-7z",
    ),
    # one framed part with an arrow out of it
    "export-part": (
        "M4 4h9v9H4z",
        "M13 13l7 7",
        "M20 14.5V20h-5.5",
    ),
    # a dashed (marked) part with an arrow out of it: a picture with the changes marked (R73)
    "export-changes": (
        "M4 4h3",
        "M10 4h3",
        "M13 4v3",
        "M13 10v3",
        "M7 13H4",
        "M4 13v-3",
        "M4 7V4",
        "M13 13l7 7",
        "M20 14.5V20h-5.5",
    ),
    # a picture: a frame, a hill and a sun
    "picture": (
        "M4 5h16a1 1 0 0 1 1 1v12a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1z",
        "m3.5 17 5.5-5.5 4 4 2.5-2.5 5 5",
        "M15.5 9h.01",
    ),
    # a link of the block diagram: two blocks and the line between them (POL-08)
    "link": (
        "M3 9h5v6H3z",
        "M16 9h5v6h-5z",
        "M8 12h8",
    ),
    # Next block (Tab, R86): an arrow from the left into a block
    "next-block": (
        "M3 12h9",
        "m9 8.5 3.5 3.5L9 15.5",
        "M15 7h6v10h-6z",
    ),
    # Previous block (Shift+Tab, R86): an arrow from the right into a block
    "previous-block": (
        "M21 12h-9",
        "m15 8.5-3.5 3.5 3.5 3.5",
        "M3 7h6v10H3z",
    ),
    # Keep in selection (Ctrl+Space, HF7-11): a selected (dashed) block and a plus
    "keep-selected": (
        "M3 7h1.5",
        "M3 17h1.5",
        "M3 7v10",
        "M11 7v10",
        "M9.5 7H11",
        "M9.5 17H11",
        "M14 12h7",
        "M17.5 8.5v7",
    ),
    # Link selected blocks (R86): two selected (dashed) blocks and the line between them
    "link-selected": (
        "M3 9h1.5",
        "M3 15h1.5",
        "M3 9v6",
        "M8 9v6",
        "M6.5 9H8",
        "M6.5 15H8",
        "M16 9h1.5",
        "M16 15h1.5",
        "M16 9v6",
        "M21 9v6",
        "M19.5 9H21",
        "M19.5 15H21",
        "M8 12h8",
    ),
    # implement: an arrow into a harness bracket (an interface goes into the open harness)
    "implement": (
        "M3 12h10",
        "m10 8.5 3.5 3.5-3.5 3.5",
        "M16 4h4v16h-4",
    ),
    # a list: three rows with their bullets (Export list)
    "list": (
        "M9 6h12",
        "M9 12h12",
        "M9 18h12",
        "M4 6h.01",
        "M4 12h.01",
        "M4 18h.01",
    ),
    # read again: a circle with its arrow head
    "refresh": (
        "M20 12a8 8 0 1 1-2.35-5.65",
        "M20 4v4h-4",
    ),
    # find command: a prompt in a window (a command typed by its name)
    "command": (
        "M5 4h14a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2z",
        "m7 9 3 3-3 3",
        "M13 15h4",
    ),
    # a subsystem frame: a frame with its name tab and one block inside
    "frame": (
        "M5 3h14a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2z",
        "M7 7h5",
        "M8 12h8v5H8z",
    ),
    # fold a subsystem (R59): a frame closing into a box (arrows pointing in)
    "fold": (
        "M5 3h14a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2z",
        "M9 9h6v6H9z",
        "m6 6 2 2",
        "m18 6-2 2",
    ),
    # unfold a subsystem (R59): a box opening into a frame (arrows pointing out)
    "unfold": (
        "M5 3h14a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2z",
        "M9 9h6v6H9z",
        "M6 18l2-2",
        "M18 18l-2-2",
    ),
    # unfold every folded subsystem (R59): two boxes opening
    "unfold-all": (
        "M3 7h12v12H3z",
        "M9 3h12v12",
        "M7 11h4v4H7z",
    ),
    # redundant copies: a block, its copy below it and a plus (Add copies…, R38)
    "redundant": (
        "M3 3h12v6H3z",
        "M3 14h12v6H3z",
        "M9 9v5",
        "M20 14v6",
        "M17 17h6",
    ),
    # a redundant pair: two parallel links joined by a bracket (Mark as redundant pair, R72)
    "redundant-pair": (
        "M3 7h14",
        "M3 17h14",
        "M17 7a5 5 0 0 1 0 10",
        "M21 12h.01",
    ),
    # a redundant pair taken apart: two parallel links and a stroke through (R72)
    "unpair": (
        "M3 7h14",
        "M3 17h14",
        "M4 21 20 3",
    ),
    # insert a subsystem: an arrow down into a frame that holds a block (Insert subsystem…, R39)
    "insert-frame": (
        "M9 4H5a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V6a2 2 0 0 0-2-2h-4",
        "M12 2v9",
        "m9 8 3 3 3-3",
        "M8 14h8v4H8z",
    ),
    # a push pin: a head, a body that widens and the needle (a pinned recent file)
    "pin": (
        "M8 3h8",
        "M10 3v6l-3 4h10l-3-4V3",
        "M12 13v8",
    ),
    # a window with a cross: close the harness and go back to the start card
    "close": (
        "M5 4h14a1 1 0 0 1 1 1v14a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1z",
        "m9 9 6 6",
        "m15 9-6 6",
    ),
    # a device (a box with its pins) and an arrow into it: save connectors as one device
    "save-device": (
        "M4.5 12h15a1 1 0 0 1 1 1v6.5a1 1 0 0 1-1 1h-15a1 1 0 0 1-1-1V13a1 1 0 0 1 1-1z",
        "M8 16.5h8",
        "M12 2.5v7",
        "m8.5 6.5 3.5 3.5 3.5-3.5",
    ),
    # a list of IDs (small boxes) with their titles (lines): the requirements of the project
    "requirements": (
        "M4 4h4v4H4z",
        "M11 6h9",
        "M4 10h4v4H4z",
        "M11 12h9",
        "M4 16h4v4H4z",
        "M11 18h9",
    ),
    # a sheet with a folded corner and its rows, and a pen on it: the change register (R110)
    "change-register": (
        "M14 3H6a1 1 0 0 0-1 1v16a1 1 0 0 0 1 1h5",
        "M14 3v5h5",
        "M14 3l5 5v3",
        "M8 11h6",
        "M8 15h3",
        "m13.5 20.5 1-3.5 5-5 2.5 2.5-5 5z",
    ),
    # a box (a part) and two arrows round in a circle: the parts of the project, swapped (R99)
    "parts": (
        "M9 9h6v6H9z",
        "M4 12a8 8 0 0 1 14.5-4.6",
        "m18.5 3.5v4h-4",
        "M20 12a8 8 0 0 1-14.5 4.6",
        "m5.5 20.5v-4h4",
    ),
    # a list with an arrow coming in from the left: read a list back (Import list…)
    "import-list": (
        "M12 6h9",
        "M12 12h9",
        "M12 18h9",
        "M3 12h6",
        "m6.5 9 3 3-3 3",
    ),
    # go to (R76): a target with its cross hairs (an item of the project found and gone to)
    "go-to": (
        "M2 12h3",
        "M19 12h3",
        "M12 2v3",
        "M12 19v3",
        "M19 12a7 7 0 1 1-14 0a7 7 0 1 1 14 0",
        "M15 12a3 3 0 1 1-6 0a3 3 0 1 1 6 0",
    ),
    # rename a signal (R179): pencil-line, a pen over the line of a name
    "rename-signal": (
        "M13 21h8",
        "M21.174 6.812a1 1 0 0 0-3.986-3.987L3.842 16.174a2 2 0 0 0-.5.83l-1.321 4.352a.5.5 0 0 0 .623.622l4.353-1.32a2 2 0 0 0 .83-.497z",
        "m15 5 4 4",
    ),
    # connection overview (R102): a box left, a joint in the middle, a box right, grouped lines
    "overview": (
        "M3 5h4v14H3z",
        "M17 5h4v14h-4z",
        "M14 12a2 2 0 1 1-4 0a2 2 0 1 1 4 0",
        "M7 9h3l1 1.3",
        "M7 15h3l1-1.3",
        "M14 12h3",
    ),
    # arrange blocks (R104 TPL-20): two boxes left, a joint in the middle, two boxes right
    # the pins of a device and where one goes: a connector face with three pins, an arrow out
    # (Pins of OBC…, R155)
    "device-pins": (
        "M3 5h8v14H3z",
        "M7 9h.01",
        "M7 12h.01",
        "M7 15h.01",
        "M11 12h10",
        "m18 9 3 3-3 3",
    ),
    # the pins of one link (Pins of IF-5…, R202): two connector faces with two pins each, a
    # wire from each pin to the pin across
    "link-pins": (
        "M2 5h6v14H2z",
        "M16 5h6v14h-6z",
        "M5 9h.01",
        "M5 15h.01",
        "M19 9h.01",
        "M19 15h.01",
        "M8 9h8",
        "M8 15h8",
    ),
    "arrange": (
        "M2 4h5v6H2z",
        "M2 14h5v6H2z",
        "M17 4h5v6h-5z",
        "M17 14h5v6h-5z",
        "M13.5 12a1.5 1.5 0 1 1-3 0a1.5 1.5 0 1 1 3 0",
        "M7 7l3.7 4",
        "M7 17l3.7-4",
        "M13.3 11 17 7",
        "M13.3 13 17 17",
    ),
    # the retest list (R168): a sheet with its rows and an arrow round in a circle (tests to do
    # again)
    "retest": (
        "M3 3h10v18H3z",
        "M6 8h4",
        "M6 12h4",
        "M6 16h2",
        "M21 16a4 4 0 1 1-1.2-2.8",
        "M20 10v3.2h-3.2",
    ),
    # a sheet with its rows and a delta (a change) beside it: the changes of the project since
    # a revision (R181)
    "project-changes": (
        "M3 3h10v18H3z",
        "M6 8h4",
        "M6 12h4",
        "M6 16h4",
        "M17.5 11l4 8h-8z",
    ),
    # two sheets side by side with an equals sign between them that is not quite one: compare
    # the open harness with another file (REC-19)
    "compare-file": (
        "M2 4h7v16H2z",
        "M15 4h7v16h-7z",
        "M10.5 10h3",
        "M10.5 14h3",
    ),
    # arrow-up, arrow-down: move the goal up or down in Propose harnesses (VIS10-24)
    "arrow-up": (
        "m5 12 7-7 7 7",
        "M12 19V5",
    ),
    "arrow-down": (
        "M12 5v14",
        "m19 12-7 7-7-7",
    ),
    # the ports of a block (VIS10-15): the edge of a block with a port on it, and a plus, a pen
    # or a minus beside it (Add port…, Edit port…, Remove port)
    "port-add": (
        "M3 4h8v16H3z",
        "M11 10h4v4h-4z",
        "M20 9v6",
        "M17 12h6",
    ),
    "port-edit": (
        "M3 4h8v16H3z",
        "M11 10h4v4h-4z",
        "M22 15l-5 5h-2v-2l5-5z",
    ),
    "port-remove": (
        "M3 4h8v16H3z",
        "M11 10h4v4h-4z",
        "M17 12h6",
    ),
    # a link between two ends on one straight line (Straighten link, VIS10-15)
    "straighten": (
        "M2 12a2 2 0 1 0 4 0a2 2 0 1 0-4 0",
        "M18 12a2 2 0 1 0 4 0a2 2 0 1 0-4 0",
        "M6 12h12",
    ),
}


_TOKEN = re.compile(r"\s*,?\s*([MmLlHhVvCcSsQqTtAaZz])")
_NUMBER = re.compile(r"\s*,?\s*([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)")
_FLAG = re.compile(r"\s*,?\s*([01])")
_ARGS = {"M": 2, "L": 2, "H": 1, "V": 1, "C": 6, "S": 4, "Q": 4, "T": 2, "A": 7, "Z": 0}


def _arc(
    path: QPainterPath,
    p1: tuple[float, float],
    radii: tuple[float, float],
    rotation: float,
    large: bool,
    sweep: bool,
    p2: tuple[float, float],
) -> None:
    """Add an SVG elliptical arc (end-point form) to a path as cubic curves."""
    (x1, y1), (x2, y2) = p1, p2
    rx, ry = abs(radii[0]), abs(radii[1])
    if (x1, y1) == (x2, y2):
        return
    if rx == 0 or ry == 0:
        path.lineTo(x2, y2)
        return
    phi = math.radians(rotation)
    cp, sp = math.cos(phi), math.sin(phi)
    dx, dy = (x1 - x2) / 2, (y1 - y2) / 2
    x1p, y1p = cp * dx + sp * dy, -sp * dx + cp * dy
    scale = (x1p / rx) ** 2 + (y1p / ry) ** 2
    if scale > 1:
        rx, ry = rx * math.sqrt(scale), ry * math.sqrt(scale)
    num = rx * rx * ry * ry - rx * rx * y1p * y1p - ry * ry * x1p * x1p
    den = rx * rx * y1p * y1p + ry * ry * x1p * x1p
    coef = math.sqrt(max(0.0, num / den)) * (-1 if large == sweep else 1)
    cxp, cyp = coef * rx * y1p / ry, -coef * ry * x1p / rx
    cx, cy = cp * cxp - sp * cyp + (x1 + x2) / 2, sp * cxp + cp * cyp + (y1 + y2) / 2
    ux, uy = (x1p - cxp) / rx, (y1p - cyp) / ry
    vx, vy = (-x1p - cxp) / rx, (-y1p - cyp) / ry
    theta = math.atan2(uy, ux)
    delta = math.atan2(vy, vx) - theta
    if not sweep and delta > 0:
        delta -= 2 * math.pi
    elif sweep and delta < 0:
        delta += 2 * math.pi
    n = max(1, math.ceil(abs(delta) / (math.pi / 2) - 1e-9))
    step = delta / n
    k = 4 / 3 * math.tan(step / 4)

    def point(angle: float, dr: float = 0.0) -> tuple[float, float]:
        ex, ey = rx * math.cos(angle), ry * math.sin(angle)
        tx, ty = -rx * math.sin(angle), ry * math.cos(angle)
        return (
            cx + cp * (ex + dr * tx) - sp * (ey + dr * ty),
            cy + sp * (ex + dr * tx) + cp * (ey + dr * ty),
        )

    for i in range(n):
        a0, a1 = theta + i * step, theta + (i + 1) * step
        c1, c2, end = point(a0, k), point(a1, -k), point(a1)
        path.cubicTo(QPointF(*c1), QPointF(*c2), QPointF(*end))


def parse_path(d: str) -> QPainterPath:
    """An SVG path string (M L H V C S Q T A Z, absolute and relative) as a `QPainterPath`."""
    path = QPainterPath()
    pos, n = 0, len(d)
    cmd = ""
    cur = start = (0.0, 0.0)
    last_c: tuple[float, float] | None = None  # last cubic control point (for S)
    last_q: tuple[float, float] | None = None  # last quadratic control point (for T)

    def number() -> float:
        nonlocal pos
        m = _NUMBER.match(d, pos)
        if m is None:
            raise ValueError(f"bad icon path at {pos}: {d!r}")
        pos = m.end()
        return float(m.group(1))

    def flag() -> bool:
        nonlocal pos
        m = _FLAG.match(d, pos)
        if m is None:
            raise ValueError(f"bad arc flag at {pos}: {d!r}")
        pos = m.end()
        return m.group(1) == "1"

    first = True
    while True:
        m = _TOKEN.match(d, pos)
        if m is not None:
            cmd, pos = m.group(1), m.end()
            first = True
        elif d[pos:].strip() == "":
            break
        elif not cmd or cmd in "Zz":
            raise ValueError(f"bad icon path at {pos}: {d!r}")
        rel = cmd.islower()
        up = cmd.upper()
        ox, oy = cur if rel else (0.0, 0.0)
        if up == "Z":
            path.closeSubpath()
            cur = start
            last_c = last_q = None
            cmd = "Z" if cmd == "Z" else "z"
            if d[pos:].strip() == "":
                break
            continue
        if up == "M":
            x, y = number() + ox, number() + oy
            if first:
                path.moveTo(x, y)
                start = (x, y)
            else:
                path.lineTo(x, y)
            cur, last_c, last_q = (x, y), None, None
            cmd = "l" if rel else "L"  # further pairs after a moveto are line-tos
        elif up == "L":
            cur = (number() + ox, number() + oy)
            path.lineTo(*cur)
            last_c = last_q = None
        elif up == "H":
            cur = (number() + ox, cur[1])
            path.lineTo(*cur)
            last_c = last_q = None
        elif up == "V":
            cur = (cur[0], number() + oy)
            path.lineTo(*cur)
            last_c = last_q = None
        elif up == "C":
            c1 = (number() + ox, number() + oy)
            c2 = (number() + ox, number() + oy)
            end = (number() + ox, number() + oy)
            path.cubicTo(QPointF(*c1), QPointF(*c2), QPointF(*end))
            cur, last_c, last_q = end, c2, None
        elif up == "S":
            c1 = (2 * cur[0] - last_c[0], 2 * cur[1] - last_c[1]) if last_c else cur
            c2 = (number() + ox, number() + oy)
            end = (number() + ox, number() + oy)
            path.cubicTo(QPointF(*c1), QPointF(*c2), QPointF(*end))
            cur, last_c, last_q = end, c2, None
        elif up == "Q":
            q = (number() + ox, number() + oy)
            end = (number() + ox, number() + oy)
            path.quadTo(QPointF(*q), QPointF(*end))
            cur, last_c, last_q = end, None, q
        elif up == "T":
            q = (2 * cur[0] - last_q[0], 2 * cur[1] - last_q[1]) if last_q else cur
            end = (number() + ox, number() + oy)
            path.quadTo(QPointF(*q), QPointF(*end))
            cur, last_c, last_q = end, None, q
        else:  # "A"
            rx, ry, rot = number(), number(), number()
            large, sweep = flag(), flag()
            end = (number() + ox, number() + oy)
            _arc(path, cur, (rx, ry), rot, large, sweep, end)
            cur, last_c, last_q = end, None, None
        first = False
        if pos >= n:
            break
    return path


_PATHS: dict[str, QPainterPath] = {}


def icon_path(name: str) -> QPainterPath:
    """The outline of an icon in the 24 x 24 grid (cached)."""
    path = _PATHS.get(name)
    if path is None:
        path = QPainterPath()
        for part in ICONS[name]:
            path.addPath(parse_path(part))
        _PATHS[name] = path
    return path


def stroke_width(size_px: float) -> float:
    """Line width in px for an icon of this size: Lucide's 2/24 of the size, never thinner than
    1.5 px, so small icons stay legible."""
    return max(1.5, size_px * 2 / GRID)


def draw_icon(
    painter: QPainter,
    name: str,
    rect: QRectF | tuple[float, float, float, float],
    colour: QColor,
    *,
    stroke: float | None = None,
) -> None:
    """Paint an icon centred in `rect`, as large as fits, in `colour`. `stroke` is the line width
    in px (default: `stroke_width` of the size)."""
    r = rect if isinstance(rect, QRectF) else QRectF(*rect)
    size = min(r.width(), r.height())
    if size <= 0:
        return
    scale = size / GRID
    width = stroke if stroke is not None else stroke_width(size)
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.translate(r.center().x() - size / 2, r.center().y() - size / 2)
    painter.scale(scale, scale)
    pen = QPen(colour, width / scale)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawPath(icon_path(name))
    painter.restore()


def pixmap(name: str, size: int, colour: QColor, dpr: float = 1.0) -> QPixmap:
    """An icon as a square pixmap of `size` logical px."""
    pm = QPixmap(round(size * dpr), round(size * dpr))
    pm.setDevicePixelRatio(dpr)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    draw_icon(p, name, QRectF(0, 0, size, size), colour)
    p.end()
    return pm


class ThemedIconEngine(QIconEngine):
    """Paints one icon at whatever size and in whatever colour the theme says at that moment, so
    a `QIcon` made once follows light and dark. Normal and active use `token`, disabled the muted
    tone, selected (a highlighted row or menu entry) the text colour."""

    def __init__(self, name: str, token: str = "text.primary", theme: ThemeManager | None = None):
        super().__init__()
        if name not in ICONS:
            raise KeyError(f"no icon named {name!r}")
        self.name, self.token, self._theme = name, token, theme

    @property
    def theme(self) -> ThemeManager:
        return self._theme if self._theme is not None else current_theme()

    def colour(self, mode: QIcon.Mode) -> QColor:
        if mode == QIcon.Mode.Disabled:
            c = self.theme.color("text.muted")
            c.setAlphaF(0.6)
            return c
        if mode == QIcon.Mode.Selected:
            return self.theme.color("text.primary")
        return self.theme.color(self.token)

    def paint(self, painter: QPainter, rect: QRect, mode: QIcon.Mode, state: QIcon.State) -> None:
        draw_icon(painter, self.name, QRectF(rect), self.colour(mode))

    def pixmap(self, size: QSize, mode: QIcon.Mode, state: QIcon.State) -> QPixmap:
        pm = QPixmap(size)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        self.paint(p, QRect(0, 0, size.width(), size.height()), mode, state)
        p.end()
        return pm

    def scaledPixmap(  # noqa: N802
        self, size: QSize, mode: QIcon.Mode, state: QIcon.State, scale: float
    ) -> QPixmap:
        """A sharp pixmap on a high-density display (2x: twice the pixels, same logical size)."""
        side = round(min(size.width(), size.height()) * scale)
        pm = QPixmap(side, side)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        self.paint(p, QRect(0, 0, side, side), mode, state)
        p.end()
        pm.setDevicePixelRatio(scale)
        return pm

    def actualSize(self, size: QSize, mode: QIcon.Mode, state: QIcon.State) -> QSize:  # noqa: N802
        side = min(size.width(), size.height())
        return QSize(side, side)

    def clone(self) -> ThemedIconEngine:
        return ThemedIconEngine(self.name, self.token, self._theme)


def icon(name: str, token: str = "text.primary", theme: ThemeManager | None = None) -> QIcon:
    """A `QIcon` for the named icon in a token colour (default: the text colour). Without
    `theme` it follows the theme that was applied last (`current_theme()`)."""
    return QIcon(ThemedIconEngine(name, token, theme))


Strokes = tuple[tuple[tuple[float, float], ...], ...]


class SwatchIconEngine(QIconEngine):
    """A block of a type as an icon: a rounded box in the fill and outline colours of the type,
    so that the Add buttons of the block types differ (four plugs were alike: VIS-05); with the
    picture of the type (`strokes` in a box of 1 x 1, `hds.block_icons`, R36) inside it."""

    def __init__(self, fill: str, stroke: str, strokes: Strokes = (), filled: bool = False) -> None:
        super().__init__()
        self.fill, self.stroke = fill, stroke
        self.strokes, self.filled = strokes, filled

    def paint(self, painter: QPainter, rect: QRect, mode: QIcon.Mode, state: QIcon.State) -> None:
        side = min(rect.width(), rect.height())
        r = QRectF(rect).adjusted(0, 0, 0, 0)
        box = QRectF(
            r.center().x() - side * 0.42, r.center().y() - side * 0.3, side * 0.84, side * 0.6
        )
        fill, stroke = QColor(self.fill), QColor(self.stroke)
        if mode == QIcon.Mode.Disabled:
            fill.setAlphaF(0.4)
            stroke.setAlphaF(0.4)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(stroke, max(1.5, side / 12)))
        painter.setBrush(fill)
        if self.strokes:  # the picture needs the height of the icon
            box = QRectF(r.center().x() - side * 0.46, r.center().y() - side * 0.46,
                         side * 0.92, side * 0.92)  # fmt: skip
        painter.drawRoundedRect(box, side * 0.12, side * 0.12)
        if self.strokes:
            pic, half = QPainterPath(), side * 0.32
            x0, y0 = r.center().x() - half, r.center().y() - half
            for st in self.strokes:
                pic.moveTo(x0 + st[0][0] * 2 * half, y0 + st[0][1] * 2 * half)
                for x, y in st[1:]:
                    pic.lineTo(x0 + x * 2 * half, y0 + y * 2 * half)
            pen = QPen(stroke, max(1.0, side / 16))
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.setBrush(stroke if self.filled else Qt.BrushStyle.NoBrush)
            painter.drawPath(pic)
        painter.restore()

    def pixmap(self, size: QSize, mode: QIcon.Mode, state: QIcon.State) -> QPixmap:
        pm = QPixmap(size)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        self.paint(p, QRect(0, 0, size.width(), size.height()), mode, state)
        p.end()
        return pm

    def scaledPixmap(  # noqa: N802
        self, size: QSize, mode: QIcon.Mode, state: QIcon.State, scale: float
    ) -> QPixmap:
        side = round(min(size.width(), size.height()) * scale)
        pm = QPixmap(side, side)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        self.paint(p, QRect(0, 0, side, side), mode, state)
        p.end()
        pm.setDevicePixelRatio(scale)
        return pm

    def actualSize(self, size: QSize, mode: QIcon.Mode, state: QIcon.State) -> QSize:  # noqa: N802
        side = min(size.width(), size.height())
        return QSize(side, side)

    def clone(self) -> SwatchIconEngine:
        return SwatchIconEngine(self.fill, self.stroke, self.strokes, self.filled)


def swatch_icon(fill: str, stroke: str, strokes: Strokes = (), filled: bool = False) -> QIcon:
    """The icon of a block type: a box in its colours, with its picture when it has one
    (`SwatchIconEngine`)."""
    return QIcon(SwatchIconEngine(fill, stroke, strokes, filled))
