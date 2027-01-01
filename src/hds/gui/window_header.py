# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The one header of a window of the Workbench (visual audit 10, VIS10-04, decision D2).

A window opened with a paragraph of two to five lines in full ink, and nothing in it was larger
or bolder than the body: every window read as one block of text, and the one sentence that
mattered was skipped. Each window now starts with the same three parts:

- its title, in the `section` size at weight 600 (`HeadText`);
- one sentence, in `text.secondary` (a `NoteLabel`: it wraps and can be copied);
- *How this works (F1)*, a ghost button that opens the part of the user manual about the window,
  as F1 does (`hds.gui.manual_window.HelpKey`). The rest of the old paragraph is its tooltip
  (wrapped) and its accessible description, so that nothing is lost: seen on hover, heard on
  the button.

Screen readers (A11Y behaviour kept): the title is painted, not a label, so a screen reader does
not hear the window title twice (it has the title of the window already); the sentence is the
static text of the window, as the one-sentence intros before it (A11YWIN-03: NVDA reads the
whole static text of a dialog again on some Tab moves, so it stays one sentence). The button is
the last Tab stop of the window (after Close), so that the focus a window gives its first field
or table does not change, and Tab from the last button reaches it; F1 works anywhere.

The About window gets a header of its own (VIS10-14, mock-up M4): the logo, the name in the
`title` size and the version line, all painted: the text field under it keeps everything for
the screen readers (A11Y4-09, W422-04), which hear it as before.

No mode, no wizard, no new window (rule 7): text and layout only."""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QFont, QIcon, QPainter, QPaintEvent, QPalette, QResizeEvent
from PySide6.QtWidgets import (
    QHBoxLayout,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from hds.gui import strings as S
from hds.gui.a11y import wrapped_tip
from hds.gui.icons import icon
from hds.gui.theme import current_theme
from hds.gui.theme.manager import mark

#: the object names, for the style and the tests
TITLE_NAME = "window_header_title"
LINE_NAME = "window_header_line"
HELP_NAME = "window_header_help"


class HeadText(QWidget):
    """A line of text that only shows: painted in `font`, in the text colour of the palette
    (`muted`: the secondary one), cut with … when the window is too narrow (the full text is
    then its tooltip). It is not a label, so a screen reader meets no static text: the same
    words are in the title of the window or in a text field beside it."""

    def __init__(self, text: str, font: QFont, muted: bool = False) -> None:
        super().__init__()
        self._text = text
        self.muted = muted
        self.setFont(font)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)

    def text(self) -> str:
        return self._text

    def setText(self, text: str) -> None:  # noqa: N802 (Qt name)
        if text != self._text:
            self._text = text
            self.updateGeometry()
            self._follow_cut()
            self.update()

    def sizeHint(self) -> QSize:  # noqa: N802 (Qt name)
        metrics = self.fontMetrics()
        return QSize(metrics.horizontalAdvance(self._text) + 2, metrics.height())

    def minimumSizeHint(self) -> QSize:  # noqa: N802 (Qt name)
        metrics = self.fontMetrics()
        return QSize(metrics.horizontalAdvance("…") * 8, metrics.height())

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802 (Qt name)
        super().resizeEvent(event)
        self._follow_cut()

    def _follow_cut(self) -> None:
        """The whole text as the tooltip while it is cut."""
        cut = self.fontMetrics().horizontalAdvance(self._text) + 2 > self.width()
        self.setToolTip(self._text if cut else "")

    def paintEvent(self, _event: QPaintEvent) -> None:  # noqa: N802 (Qt name)
        painter = QPainter(self)
        painter.setFont(self.font())
        if self.muted:
            colour = current_theme().color("text.secondary")
        else:
            colour = self.palette().color(QPalette.ColorRole.WindowText)
        painter.setPen(colour)
        shown = self.fontMetrics().elidedText(self._text, Qt.TextElideMode.ElideRight, self.width())
        flags = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        painter.drawText(self.rect(), int(flags), shown)
        painter.end()


class WindowHeader(QWidget):
    """The header of a window: `title`, the sentence `line` and, when the window has a part of
    the manual, *How this works (F1)* with `more` (the rest of the old intro) as its tooltip and
    description. `help=False`: no button (a window whose manual part is the Quick start)."""

    def __init__(self, title: str, line: str, more: str = "", help: bool = True) -> None:  # noqa: A002
        from hds.gui.dialogs import NoteLabel  # dialogs builds headers: imported when made

        super().__init__()
        self.setObjectName("window_header")
        self.follows = False  # True: the title follows the title of the window (`Dialog`)
        theme = current_theme()
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)  # the gap of the window follows (space 12)
        box.setSpacing(theme.space(4))
        # the title and, at the right of it, How this works: the sentence under them keeps the
        # whole width (in a narrow window such as Connect pins it wrapped to four lines beside
        # the button)
        row = self.title_row = QHBoxLayout()
        row.setSpacing(theme.space(12))
        self.title = HeadText(title, theme.font("section", weight=600))
        self.title.setObjectName(TITLE_NAME)
        row.addWidget(self.title, 1, Qt.AlignmentFlag.AlignVCenter)
        self.help: QToolButton | None = None
        if help:
            self.help = QToolButton()
            self.help.setObjectName(HELP_NAME)
            self.help.setText(S.HEAD_HELP)
            self.help.setAccessibleName(S.HEAD_HELP)  # the words it shows (WCAG 2.5.3)
            self.help.setIcon(icon("help", "text.secondary"))
            self.help.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            self.help.setCursor(Qt.CursorShape.PointingHandCursor)
            mark(self.help, "ghost")
            wrapped_tip(self.help, more or S.HEAD_HELP_TIP)
            self.help.clicked.connect(self.open_help)
            row.addWidget(self.help, 0, Qt.AlignmentFlag.AlignVCenter)
        box.addLayout(row)
        self.line = NoteLabel(line)
        self.line.setObjectName(LINE_NAME)
        mark(self.line, "muted")
        box.addWidget(self.line)

    def minimumSizeHint(self) -> QSize:  # noqa: N802 (Qt name)
        """At least the height of the title row, as high as its button, and of the sentence at
        the narrowest width: the layout took the row lower than the button, and the header then
        took 3 px from the tables under it (the New device window made small, VIS7-05)."""
        hint = super().minimumSizeHint()
        row = max(self.title.sizeHint().height(), self.help.sizeHint().height() if self.help else 0)
        layout = self.layout()
        spacing = max(0, layout.spacing()) if layout is not None else 0
        # the sentence as it wraps at the narrowest width of the header: its own minimum is one
        # line, and a window made small then gave the table under it less than its rows
        # (Change register on Windows showed two rows of three, VIS5-13)
        width = max(self.minimumWidth(), hint.width())
        line = max(self.line.minimumSizeHint().height(), self.line.heightForWidth(width))
        least = row + spacing + line
        return QSize(hint.width(), max(hint.height(), least))

    def set_title(self, title: str, follow: bool | None = None) -> None:
        """Show `title`; `follow` False: the window title no longer replaces it."""
        if follow is not None:
            self.follows = follow
        self.title.setText(title)

    def set_line(self, line: str) -> None:
        self.line.setText(line)

    def open_help(self) -> None:
        """The part of the manual about the window, as F1 in it: the `HelpKey` of the main
        window finds it (a window of a message box finds the window it asks for)."""
        from hds.gui.manual_window import HelpKey

        window = self.window()
        main = window
        while (parent := main.parentWidget()) is not None:
            main = parent.window()
        key = main.findChild(HelpKey)
        if isinstance(key, HelpKey):
            key.show(key.topic_of(window))

    def last_in_tab_order(self) -> None:
        """Make the help button the last Tab stop of its window (after Close): the first
        field keeps the focus the window gives it, and the keys go to the work first. The
        button is taken out and put back, which puts it at the end of the focus chain of the
        window: `QWidget.setTabOrder` does not move a widget behind the last one of a window
        (Qt 6.12, checked with plain Qt)."""
        button = self.help
        if button is None:
            return
        window = self.window()
        last: QWidget | None = None
        step = window.nextInFocusChain()
        while step is not None and step is not window:
            if window.isAncestorOf(step) and step.focusPolicy() != Qt.FocusPolicy.NoFocus:
                last = step
            step = step.nextInFocusChain()
        if last is None or last is button:
            return
        index = self.title_row.indexOf(button)
        shown = not button.isHidden()
        button.setParent(None)
        self.title_row.insertWidget(index, button, 0, Qt.AlignmentFlag.AlignVCenter)
        button.setVisible(shown)


class _Logo(QWidget):
    """The logo, painted (sharp at 150 and 200 %: the icon picks its pixmap for the scale): not
    a label with a picture, which a screen reader names as an unnamed graphic."""

    def __init__(self, logo: QIcon, side: int) -> None:
        super().__init__()
        self.setObjectName("about_logo")
        self.logo = logo
        self.setFixedSize(side, side)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

    def paintEvent(self, _event: QPaintEvent) -> None:  # noqa: N802 (Qt name)
        painter = QPainter(self)
        self.logo.paint(painter, self.rect())
        painter.end()


class AboutHeader(QWidget):
    """The head of About (VIS10-14, mock-up M4): the 48 px logo, the name in the `title` size
    and `line` (the version, WireViz and the licence) in `text.secondary`, all painted: the
    text field under it says the same to a screen reader."""

    LOGO = 48

    def __init__(self, line: str) -> None:
        from hds.gui.appicon import app_icon

        super().__init__()
        self.setObjectName("about_header")
        theme = current_theme()
        box = QHBoxLayout(self)
        box.setContentsMargins(0, 0, 0, theme.space(4))
        box.setSpacing(theme.space(12))
        self.logo = _Logo(app_icon(), self.LOGO)
        box.addWidget(self.logo, 0, Qt.AlignmentFlag.AlignTop)
        names = QVBoxLayout()
        names.setSpacing(theme.space(4))
        self.name = HeadText(S.APP_NAME, theme.font("title", weight=600))
        self.name.setObjectName(TITLE_NAME)
        self.line = HeadText(line, theme.font("base"), muted=True)
        self.line.setObjectName(LINE_NAME)
        names.addStretch(1)
        names.addWidget(self.name)
        names.addWidget(self.line)
        names.addStretch(1)
        box.addLayout(names, 1)
