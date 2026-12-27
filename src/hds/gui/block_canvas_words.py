# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The accessible description of the canvas of the block diagram and when a screen reader says
it (`hds.gui.block_canvas_base`): what the canvas shows (`describe`) is said when it changes (on
Windows also while the canvas has the focus, A11YWIN-01). While a drawing follows from the
worker the description ends in `S.SYS_CANVAS_DRAWING_FOLLOWS`, which is not said: NVDA+Tab on
the canvas says it, and one notice per change would be chatty (LAG3-08)."""

from __future__ import annotations

from typing import Protocol

from hds.gui import strings as S
from hds.gui.a11y import say_description


class Described(Protocol):
    def describe(self) -> str: ...

    def drawing_follows(self) -> bool: ...

    def accessibleDescription(self) -> str: ...  # noqa: N802 (Qt)

    def setAccessibleDescription(self, text: str) -> None: ...  # noqa: N802 (Qt)


class CanvasWords:
    """The description of `canvas`, without the end that says that the drawing follows."""

    def __init__(self, canvas: Described) -> None:
        self.canvas = canvas
        self.described: str | None = None

    def announce(self) -> None:
        """Set the description, and say it when what the canvas shows changed."""
        text = self.canvas.describe()
        if text != self.described:
            self.described = text
            say_description(self.canvas, self._with_drawing(text), spoken=text)  # type: ignore[arg-type]
        else:
            self.follow_drawing()

    def follow_drawing(self) -> None:
        """Add or take away the end that says that the drawing follows, with no notice."""
        if self.described is None:
            return
        text = self._with_drawing(self.described)
        if text != self.canvas.accessibleDescription():
            self.canvas.setAccessibleDescription(text)

    def _with_drawing(self, text: str) -> str:
        follows = self.canvas.drawing_follows()
        return f"{text} {S.SYS_CANVAS_DRAWING_FOLLOWS}" if follows else text
