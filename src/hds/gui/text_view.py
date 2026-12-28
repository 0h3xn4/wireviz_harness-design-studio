# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The read-only text field of a text window (About, Getting started; `TextDialog`), whose lines
a screen reader reads with the arrows (A11Y4-09), and how it shows its text to NVDA and Orca
(WIN42-05, W422-02, W422-03). Split from `hds.gui.dialogs`, which builds `TextDialog` on it."""

from __future__ import annotations

import sys
from collections.abc import Callable

from PySide6.QtCore import QEvent, QRect, QSize, Qt
from PySide6.QtGui import QFontMetricsF, QResizeEvent, QShowEvent
from PySide6.QtWidgets import QPlainTextEdit

#: The height of the lowest screen that the Workbench supports (REQ-GUI-23: 1440 x 900).
SMALLEST_SCREEN_HEIGHT = 900

#: The platform where a `TextView` shows its text as UI Automation needs it (`shown_text`).
WINDOWS = sys.platform == "win32"
#: How many average characters a line of a `TextView` holds.
TEXT_VIEW_CHARS = 70


def shown_text(
    text: str, windows: bool = WINDOWS, fits: Callable[[str], bool] | None = None
) -> str:
    """`text` as a `TextView` shows it. On Windows only, two changes for UI Automation, whose
    line at the caret (Qt 6.12.1) is the text between two line breaks, not the line on the
    screen:

    - each empty line between two lines holds one space: the line at the caret of an empty line
      was the line before it, so NVDA said "WireViz 0.4.1" again for the blank line after it
      (WIN42-05); a line of one space is a line of its own, which NVDA says as "blank". Not on
      Linux: there Orca says "blank" for an empty line and nothing for a line of one space
      (W422-03);
    - a line longer than the field is broken into the lines that the field shows (`fits` says
      whether a line fits), so that NVDA reads each screen line once: it read the whole
      paragraph again at each Down arrow, the disclaimer of About five times (W422-02).

    Elsewhere the text is shown as it is: AT-SPI gives Orca the line on the screen."""
    if not windows:
        return text
    lines = text.split("\n")
    filled = [line or " " for line in lines[:-1]] + lines[-1:]
    if fits is None:
        return "\n".join(filled)
    return "\n".join(part for line in filled for part in _broken(line, fits))


def _broken(line: str, fits: Callable[[str], bool]) -> list[str]:
    """`line` in the parts that fit, broken after a space, as the field wraps it (a word longer
    than a line stays whole: the field breaks it)."""
    if fits(line):
        return [line]
    parts: list[str] = []
    rest = line
    while rest and not fits(rest):
        words = rest.split(" ")
        n = 1
        while n < len(words) and fits(" ".join(words[: n + 1])):
            n += 1
        parts.append(" ".join(words[:n]) + " ")  # the space stays at the end, as Qt wraps
        rest = " ".join(words[n:])
    if rest:
        parts.append(rest)
    return parts


class TextView(QPlainTextEdit):
    """The text of a `TextDialog` as a read-only text field with a caret: a screen reader reads
    it line by line with the arrows and again whenever the person wants, not once as static text
    when the window opens (A11Y4-09: the About text with the credits and the disclaimer is about
    1,900 characters). Plain text: no HTML, no picture, no link. A line of about 70 characters;
    as high as the word-wrapped text needs, up to three quarters of the screen, so that a
    vertical scroll bar shows only when the screen is too low for the text (a large text size,
    such as 200 %)."""

    def __init__(self, name: str, text: str) -> None:
        super().__init__()
        self.setReadOnly(True)
        self.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByKeyboard
            | Qt.TextInteractionFlag.TextSelectableByMouse
        )
        self.setTabChangesFocus(True)
        self.setAccessibleName(name)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        bar = self.verticalScrollBar().sizeHint().width()
        self.setMinimumWidth(self._line_width() + bar + self._frame())
        self.setText(text)

    def _line_width(self) -> int:
        """The width of a line of the text, in pixels (`TEXT_VIEW_CHARS` average characters)."""
        return self.fontMetrics().averageCharWidth() * TEXT_VIEW_CHARS

    def _frame(self) -> int:
        """The room of the frame, the margins and the padding of the theme, across."""
        margins = self.contentsMargins()
        doc = int(self.document().documentMargin())
        return margins.left() + margins.right() + 2 * doc

    def text(self) -> str:
        """The text as it was given (on Windows `toPlainText` has a space on each empty line
        and a line break where a long line wraps)."""
        return self._text

    def setText(self, text: str) -> None:  # noqa: N802 (Qt name)
        self._text = text
        self._broken_at = -1
        self._show_text()

    def _room(self) -> int:
        """The width that a line may take, in pixels: a line of `TEXT_VIEW_CHARS` characters,
        or less in a field that is narrower. Once the field has its size, the width of its
        view less the margins of the text (and less the room of the scroll bar when it does not
        show, so that a scroll bar that comes or goes breaks no line again): the frame and the
        padding of the theme made the view narrower than the line, and Qt wrapped three lines
        of About once more on Windows (W422-02)."""
        doc = 2 * int(self.document().documentMargin())
        room = self._line_width()
        if self.isVisible() and self.viewport().width() > doc:
            bar = self.verticalScrollBar()
            hidden = 0 if bar.isVisible() else bar.sizeHint().width()
            room = min(room, self.viewport().width() - doc - hidden)
        return room - 2  # some room for the rounding of the layout

    def _show_text(self) -> None:
        """Show the text (`shown_text`), with the lines broken for the room of now; the caret
        stays at the same character of the text."""
        room = self._room()
        if room == self._broken_at:
            return
        self._broken_at = room
        metrics = QFontMetricsF(self.font())
        before = self.toPlainText()[: self.textCursor().position()]
        letters = sum(not c.isspace() for c in before)  # the breaks add white space only
        self.setPlainText(
            shown_text(
                self._text,
                windows=WINDOWS,
                fits=lambda line: metrics.horizontalAdvance(line.rstrip()) <= room,
            )
        )
        if letters:
            shown, n, at = self.toPlainText(), 0, 0
            while at < len(shown) and n < letters:
                n += not shown[at].isspace()
                at += 1
            cursor = self.textCursor()
            cursor.setPosition(at)
            self.setTextCursor(cursor)

    def changeEvent(self, event: QEvent) -> None:  # noqa: N802 (Qt name)
        """A new font (a new text size of the theme): a new width, and on Windows the lines
        are broken again."""
        super().changeEvent(event)
        if event.type() == QEvent.Type.FontChange and hasattr(self, "_text"):
            bar = self.verticalScrollBar().sizeHint().width()
            self.setMinimumWidth(self._line_width() + bar + self._frame())
            if WINDOWS:
                self._show_text()

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802 (Qt name)
        super().resizeEvent(event)
        if WINDOWS and hasattr(self, "_text"):
            self._show_text()

    def showEvent(self, event: QShowEvent) -> None:  # noqa: N802 (Qt name)
        super().showEvent(event)
        if WINDOWS and hasattr(self, "_text"):
            self._show_text()  # the view has its real width now

    def _need(self, width: int) -> int:
        """The height that the whole text needs at the width `width`."""
        bar = self.verticalScrollBar().sizeHint().width()
        inner = max(1, width - self._frame() - bar)
        rect = self.fontMetrics().boundingRect(
            QRect(0, 0, inner, 1 << 20), int(Qt.TextFlag.TextWordWrap), self.toPlainText()
        )
        margins = self.contentsMargins()
        doc = int(self.document().documentMargin())
        return rect.height() + margins.top() + margins.bottom() + 2 * doc + 2

    def sizeHint(self) -> QSize:
        width = self.minimumWidth()
        # the rest of the dialog needs room too, on this screen and on the lowest screen that
        # the Workbench supports (1440 x 900, REQ-GUI-23)
        room = SMALLEST_SCREEN_HEIGHT
        screen = self.screen()
        if screen is not None:
            room = min(room, screen.availableGeometry().height())
        return QSize(width, min(self._need(width), room * 3 // 4))

    def minimumSizeHint(self) -> QSize:
        return QSize(self.minimumWidth(), self.fontMetrics().lineSpacing() * 4)
