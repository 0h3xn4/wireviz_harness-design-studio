# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The small windows of the Workbench: their base `Dialog`, `TextDialog` and the helpers they
share.

Every dialog is non-modal: it opens with `present()` (show, raise) and never blocks the main
window. Layouts and word wrap give the size; no dialog has a fixed size, so each one fits the
screen at 100, 125 and 150 % scale, also with long names.

The larger windows have a module each, built on this one and on no other of them:
`add_connector_dialog`, `check_dialog`, `icd_dialog`, `export_dialog`, `report_dialog` and
`config_dialog` (roadmap R77)."""

from __future__ import annotations

import sys
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from PySide6.QtCore import QEvent, QObject, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QFontMetricsF,
    QKeyEvent,
    QKeySequence,
    QResizeEvent,
    QShortcut,
    QShowEvent,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QStyle,
    QToolButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from hds.drc.parts import generic_first, is_generic
from hds.gui import strings as S
from hds.gui.a11y import announce, name_controls, text_changed
from hds.gui.commands import DocStore
from hds.gui.icons import icon
from hds.gui.recent import short_folder
from hds.gui.theme import current_theme
from hds.meta import Point
from hds.yaml_writer import HarnessDoc

#: The height of the lowest screen that the Workbench supports (REQ-GUI-23: 1440 x 900).
SMALLEST_SCREEN_HEIGHT = 900

#: Space between two new blocks on the canvas (scene units).
BLOCK_STEP = 260.0

GETTING_STARTED = S.GETTING_STARTED


def place_new(doc: HarnessDoc, cid: str) -> None:
    """Put a new block to the right of the blocks that have a position."""
    if cid in doc.meta.layout:
        return
    xs = [p.x for k, p in doc.meta.layout.items() if k != cid]
    doc.meta.layout[cid] = Point(max(xs) + BLOCK_STEP if xs else 0.0, 0.0)


# ---- parts of a reviewed parts.json ------------------------------------------------------------
PART_KINDS = {"connector": ("connector",), "wire": ("wire", "cable")}


def parts_for(parts: dict[str, dict[str, Any]], kind: str) -> dict[str, dict[str, Any]]:
    """The parts that can be a `kind` ("connector" or "wire"): those whose category says so, and
    those with no category. The generic parts come first (R98), then the others, each by ID."""
    words = PART_KINDS.get(kind, ())
    out = {}
    for pid, rec in sorted(parts.items()):
        category = str(rec.get("category") or "").casefold()
        if not category or any(w in category for w in words):
            out[pid] = rec
    return generic_first(out)


def part_item(pid: str, rec: dict[str, Any]) -> str:
    """The text of a part in a part list: ID and description, "(generic)" for a generic part."""
    desc = rec.get("description")
    item = S.PART_ITEM.format(pid=pid, description=desc) if desc else pid
    return S.PART_GENERIC_ITEM.format(item=item) if is_generic(rec) else item


def part_details(pid: str, rec: dict[str, Any] | None) -> str:
    """What a part of parts.json is, in one short text: description, maker, approval and
    ratings, as written. A value that the file does not give is "not given"; nothing is filled
    in."""
    if rec is None:
        return S.PART_NOT_LISTED.format(pid=pid)
    maker = rec.get("manufacturer") or S.NOT_GIVEN
    if rec.get("part_number"):
        maker += S.PART_NUMBER.format(number=rec["part_number"])
    approval = rec.get("approval") or S.NOT_RECORDED
    parts = [
        S.PART_WHAT.format(pid=pid, description=rec.get("description") or S.NO_DESCRIPTION),
        S.PART_MAKER.format(maker=maker),
        S.PART_APPROVAL.format(approval=approval),
    ]
    if rec.get("unverified") is True:
        parts.append(S.PART_UNVERIFIED)
    if is_generic(rec):
        parts.append(S.PART_GENERIC)
    ratings = rec.get("ratings")
    if isinstance(ratings, dict) and ratings:
        rated = ", ".join(rating_text(k, v) for k, v in sorted(ratings.items()))
        parts.append(S.PART_RATINGS.format(ratings=rated))
    else:
        parts.append(S.PART_NO_RATINGS)
    return " ".join(parts)


def rating_text(key: str, value: object) -> str:
    """One rating of a part as a person reads it: `max temp 200 °C` for `max_temp_c: 200.0`,
    `shield insulated yes` for `true` (VIS7-08). A key that `S.PART_RATING_WORDS` does not name
    (the team's own) and a value that is not a number or a tick stay as written."""
    words = S.PART_RATING_WORDS.get(key)
    if isinstance(value, bool):
        shown = S.PART_RATING_YES if value else S.PART_RATING_NO
    elif isinstance(value, float) and value.is_integer():
        shown = str(int(value))  # 200.0 reads 200
    else:
        shown = str(value)
    if words is None:
        return f"{key} {shown}"
    name, unit = words
    if unit and isinstance(value, (int, float)) and not isinstance(value, bool):
        return f"{name} {shown} {unit}"
    return f"{name} {shown}"


class NoteLabel(QLabel):
    """A note: it wraps its words, its text can be selected and copied, and it is hidden while
    it has no text, so that a screen reader meets no empty text (an outcome line before the
    first result, A11Y-20). A hide or show by the caller is kept: the label only shows itself
    again when it was the one that hid itself."""

    #: a change of the text is said aloud in a window of its own; False: the window says it
    #: in its own words (Find says only the count per typed letter, A11Y3-06)
    say = True

    def __init__(self, text: str = "") -> None:
        super().__init__(text)
        self._self_hidden = False
        self.setWordWrap(True)
        self.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._follow_text()

    def setText(self, text: str) -> None:
        changed = text != self.text()
        super().setText(text)
        self._follow_text()
        if changed and self.isVisible():
            text_changed(self)
            # a result in a window of its own (Export, Project report…) is said aloud; the
            # notes of the main window change with each selection, the canvas and the status
            # bar say those (A11Y-03)
            if self.say and isinstance(self.window(), QDialog):
                announce(self, text)

    def clear(self) -> None:
        super().clear()
        self._follow_text()

    def setVisible(self, visible: bool) -> None:
        self._self_hidden = False  # the caller decides from now on
        self._keep_room(False)
        super().setVisible(visible)

    def _keep_room(self, keep: bool) -> None:
        policy = self.sizePolicy()
        policy.setRetainSizeWhenHidden(keep)
        self.setSizePolicy(policy)

    def _follow_text(self) -> None:
        """Hidden while empty, but keeping its room, so that nothing in the window moves when
        the text comes (a table under it kept its height: VIS4)."""
        if not self.text():
            if not self.isHidden() or not self.testAttribute(
                Qt.WidgetAttribute.WA_WState_ExplicitShowHide
            ):
                self._keep_room(True)
                super().setVisible(False)
                self._self_hidden = True
        elif self._self_hidden:
            self._self_hidden = False
            super().setVisible(True)
            self._keep_room(False)


class OutcomeLabel(NoteLabel):
    """The outcome line under a table: while it is empty it keeps no room, so that the table
    reaches down to the buttons (VIS5-13). The rows do not move when a text comes: the line is
    under them."""

    def _keep_room(self, keep: bool) -> None:
        super()._keep_room(False)


def note_label(text: str = "") -> QLabel:
    """A label that wraps its words and whose text can be selected and copied; hidden while it
    has no text (`NoteLabel`)."""
    return NoteLabel(text)


def frameless_box(*widgets: QWidget) -> QWidget:
    """A frameless box around `widgets` (none: an empty gap): NVDA leaves out of the dialog
    text that it reads again on some Tab moves the line right after such a box (P-W5): the head
    line and the note of Pins of a link and Pins of a device (A11Y-106), as in Rename signal."""
    box = QWidget()
    layout = QVBoxLayout(box)
    layout.setContentsMargins(0, 0, 0, 0)
    for w in widgets:
        layout.addWidget(w)
    return box


FOLDER_CHARS = 40  # the width of a folder field, in characters
PLACEHOLDER_CHARS = 60  # a field is not made wider than this for its placeholder


def fit_placeholders(root: QWidget) -> None:
    """Make each text field of `root` (also the field of an editable combo box) wide enough
    for its placeholder text, up to `PLACEHOLDER_CHARS` characters: the hint ("empty: a cable
    for each wire", "such as 2 or 2026-12") was cut off in narrow dialogs (VIS-16)."""
    for edit in root.findChildren(QLineEdit):
        text = edit.placeholderText()
        if not text:
            continue
        metrics = edit.fontMetrics()
        room = current_theme().space(8) * 2 + 2 * edit.style().pixelMetric(
            QStyle.PixelMetric.PM_DefaultFrameWidth
        )
        need = min(metrics.horizontalAdvance(text), metrics.averageCharWidth() * PLACEHOLDER_CHARS)
        target: QWidget = edit
        parent = edit.parentWidget()
        if isinstance(parent, QComboBox) and parent.lineEdit() is edit:
            target = parent
            room += current_theme().space(24)  # the drop-down button
        if target.minimumWidth() < need + room:
            target.setMinimumWidth(need + room)


def fit_popup(combo: QComboBox) -> None:
    """Make the list of `combo` (and of its completer) as wide as its widest entry, at most 3/4
    of the screen, and cut a longer entry at the right: the middle of "ADCS:J1: D-sub 9, female,
    ..." was cut, which hid female/male and the pins (VIS2-08)."""
    metrics = combo.fontMetrics()
    widest = max(
        (metrics.horizontalAdvance(combo.itemText(n)) for n in range(combo.count())), default=0
    )
    room = current_theme().space(24) + combo.style().pixelMetric(
        QStyle.PixelMetric.PM_ScrollBarExtent
    )
    screen = combo.screen()
    cap = screen.availableGeometry().width() * 3 // 4 if screen is not None else widest + room
    views: list[QAbstractItemView | None] = [combo.view()]
    completer = combo.completer()
    if completer is not None:
        views.append(completer.popup())
    for view in views:
        if view is None:
            continue
        view.setTextElideMode(Qt.TextElideMode.ElideRight)
        view.setMinimumWidth(max(combo.width(), min(widest + room, cap)))


def breakable(text: str, longest: int = 16) -> str:
    """`text` with a zero-width space after `_ : - / .` in each word longer than `longest`
    characters, so that a word-wrapped label can break a long name (a 40-character connector
    ID) instead of growing wider than its panel."""

    def word(w: str) -> str:
        if len(w) <= longest:
            return w
        return "".join(c + "\u200b" if c in "_:-/." else c for c in w)

    return " ".join(word(w) for w in text.split(" "))


def redo_keys() -> list[QKeySequence]:
    """The keys of Redo: those of the platform and always Ctrl+Y, as the manual names it.
    Under xcb on Linux the platform gives Ctrl+Shift+Z only (CHK-B06)."""
    keys = QKeySequence.keyBindings(QKeySequence.StandardKey.Redo)
    ctrl_y = QKeySequence("Ctrl+Y")
    return keys if ctrl_y in keys else [*keys, ctrl_y]


def undo_keys(widget: QWidget, undo: Callable[[], object], redo: Callable[[], object]) -> None:
    """Ctrl+Z and Ctrl+Shift+Z (Ctrl+Y) in `widget`, a window that the keys of the main window
    do not reach."""
    for sequence in QKeySequence.keyBindings(QKeySequence.StandardKey.Undo):
        QShortcut(sequence, widget, undo)
    for sequence in redo_keys():
        QShortcut(sequence, widget, redo)


def _button_row(*buttons: QPushButton) -> QHBoxLayout:
    row = QHBoxLayout()
    row.setSpacing(current_theme().space(8))
    row.addStretch(1)
    for b in buttons:
        b.setAutoDefault(False)
        row.addWidget(b)
    return row


class MessageBox(QMessageBox):
    """A message or question box of the Workbench (HF6-14): modal to its own window only, so
    the manual (F1, a window of its own) can still be scrolled, searched and followed while the
    box waits. A QMessageBox is modal to the whole program by default; a box without a parent
    stays so."""

    def exec(self) -> int:
        app_modal = self.windowModality() == Qt.WindowModality.ApplicationModal
        if self.parentWidget() is not None and app_modal:
            self.setWindowModality(Qt.WindowModality.WindowModal)
        return super().exec()


def ask_typed(parent: QWidget, title: str, text: str, go: str = S.SET) -> str:
    """Typed text that is not set yet would be lost (HF6-17): "set", "discard" or "cancel".
    The default is `go`, as Waive asks for a typed reason; Esc cancels."""
    box = MessageBox(parent)
    box.setIcon(QMessageBox.Icon.Question)
    box.setWindowTitle(title)
    box.setText(text)
    yes = box.addButton(go, QMessageBox.ButtonRole.AcceptRole)
    discard = box.addButton(S.CONFIG_TYPED_DISCARD, QMessageBox.ButtonRole.DestructiveRole)
    box.addButton(QMessageBox.StandardButton.Cancel)
    box.setDefaultButton(yes)
    name_controls(box)
    box.exec()
    clicked = box.clickedButton()
    return "set" if clicked is yes else "discard" if clicked is discard else "cancel"


class Dialog(QDialog):
    """Base of every hds dialog: non-modal, movable and resizable. Open it with `present()`."""

    def __init__(self, title: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(False)
        self.setWindowModality(Qt.WindowModality.NonModal)
        self.setSizeGripEnabled(True)
        theme = current_theme()
        self.box = QVBoxLayout(self)
        gap = theme.space(16)
        self.box.setContentsMargins(gap, gap, gap, gap)
        self.box.setSpacing(theme.space(12))
        self.asked = False  # the questions about typed text were asked already (close_now)

    def close_now(self) -> bool:
        """Close without asking again about typed text: the caller asked (closing the
        Workbench asks `confirm_drafts` first, HF6-17)."""
        self.asked = True
        try:
            return self.close()
        finally:
            self.asked = False

    def present(self) -> None:
        self.show()
        self.raise_()
        self.activateWindow()

    def adjustSize(self) -> None:
        """The size of the content, as `QWidget.adjustSize`, but as high as the word-wrapped
        texts need up to the height of the screen: Qt stops at two thirds of the screen, which
        cuts texts off at a large text size (175 and 200 %)."""
        super().adjustSize()
        self.fit_height()

    def fit_height(self) -> None:
        """Make the dialog higher when its word-wrapped texts need it (up to the screen)."""
        layout = self.layout()
        screen = self.screen()
        if layout is None or screen is None or not layout.hasHeightForWidth():
            return
        need = layout.totalHeightForWidth(self.width())
        if need > self.height():
            room = (
                screen.availableGeometry().height() - self.frameGeometry().height() + self.height()
            )
            self.resize(self.width(), min(need, room))

    def showEvent(self, event: QShowEvent) -> None:
        name_controls(self)  # the controls made since the last time have a name too
        fit_placeholders(self)
        super().showEvent(event)
        self.fit_height()

    def event(self, event: QEvent) -> bool:
        """After a text changed (a result, a state line), the dialog grows to show all of it:
        the export result lost its last lines when the folder state appeared after it (VIS-06)."""
        done = super().event(event)
        if event.type() == QEvent.Type.LayoutRequest and self.isVisible():
            self.fit_height()
        return done

    def keyPressEvent(self, event: QKeyEvent) -> None:
        """Enter (or the Enter of the keypad) presses the focused button, as Space does: Qt
        ignores Enter on a button that is not the default one, so Tab to Export and Enter did
        nothing (A11Y-09, decision D2). Enter in a field still presses no button: no window of
        hds has a default button that writes (a read-only window makes Close its default)."""
        mods = event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
        focus = self.focusWidget()
        if (
            event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
            and mods == Qt.KeyboardModifier.NoModifier
            and isinstance(focus, QPushButton | QToolButton)
            and focus.isEnabled()
            and focus.isVisible()
        ):
            focus.click()
            event.accept()
            return
        super().keyPressEvent(event)

    def exec(self) -> int:
        raise RuntimeError(S.NO_BLOCKING)


def _fade(tree: QTreeWidget) -> QGraphicsOpacityEffect:
    """The effect that greys an old list (off at first). It is on the viewport, not on the tree:
    on the tree it turned the column header into a dark grey block (VIS-07)."""
    fade = QGraphicsOpacityEffect(tree.viewport())
    fade.setOpacity(0.4)
    fade.setEnabled(False)
    tree.viewport().setGraphicsEffect(fade)
    return fade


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


class TextDialog(Dialog):
    """A short text (Getting started, About) in a read-only text field (`TextView`) that has the
    focus. The text scrolls when the screen is too low for it."""

    def __init__(
        self,
        title: str,
        text: str,
        parent: QWidget | None = None,
        buttons: Sequence[QPushButton] = (),
    ) -> None:
        super().__init__(title, parent)
        self.text = TextView(title, text)
        self.area = self.text  # the part that scrolls
        self.box.addWidget(self.text, 1)
        close = QPushButton(S.CLOSE)
        close.clicked.connect(self.close)
        self.box.addLayout(_button_row(*buttons, close))  # `buttons`: before Close
        close.setDefault(True)  # a text only: Enter closes it (A11Y-09)
        self.close_button = close
        self.text.setFocus()
        self._say_first = False

    def changeEvent(self, event: QEvent) -> None:  # noqa: N802 (Qt name)
        super().changeEvent(event)
        if event.type() == QEvent.Type.ActivationChange and self.isActiveWindow():
            if self._say_first and not WINDOWS:
                QTimer.singleShot(0, self, self._say_line)
            self._say_first = False

    def showEvent(self, event: QShowEvent) -> None:  # noqa: N802 (Qt name)
        self._say_first = True  # the first activation after the window shows
        super().showEvent(event)

    def _say_line(self) -> None:
        """Say the line at the caret of the text once the window is active (Linux). Orca took
        the text of the field, which reached it just before the focus, as the focus itself, and
        then said only "About Harness Design Studio dialog": not the first line, the version
        (W422-04); a person who pressed Down heard "WireViz 0.4.1" first. A focus event sent
        again is the focus Orca already has, and Orca says nothing for it. NVDA reads the whole
        text when the window opens: not on Windows."""
        if self.text.hasFocus():
            announce(self.text, self.text.textCursor().block().text())

    def fit_height(self) -> None:
        """As high as the text needs (the size hint of the text field), up to the screen."""
        layout = self.layout()
        screen = self.screen()
        if layout is None or screen is None:
            return
        need = layout.sizeHint().height()
        if need > self.height():
            room = (
                screen.availableGeometry().height() - self.frameGeometry().height() + self.height()
            )
            self.resize(self.width(), min(need, room))


class ReportView(QPlainTextEdit):
    """A long report as a read-only text field: a Tab stop whose lines a screen reader reads one
    by one with the arrows, not static text that it reads in full as the text of the window
    (A11Y-100). `text` and `setText` as a label has them."""

    def __init__(self, name: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setReadOnly(True)
        self.setAccessibleName(name)
        self.setFrameShape(QFrame.Shape.StyledPanel)
        metrics = self.fontMetrics()
        self.setMinimumWidth(metrics.averageCharWidth() * 80)
        self.setMinimumHeight(metrics.lineSpacing() * 12)

    def text(self) -> str:
        return self.toPlainText()

    def setText(self, text: str) -> None:  # noqa: N802 (Qt name)
        self.setPlainText(text)


class ReportDialog(Dialog):
    """A report that grows with the project (the Check of the System tab): its first line, the
    summary, as the one line of the window that a screen reader says when the window opens; the
    whole report in a read-only text field after a frameless box, which NVDA leaves out of the
    text of the window. As one label, NVDA read all of it (1,900 characters for the flatsat)
    before the first button (A11Y-100)."""

    def __init__(
        self,
        title: str,
        text: str,
        parent: QWidget | None = None,
        buttons: Sequence[QPushButton] = (),
    ) -> None:
        super().__init__(title, parent)
        self.summary = note_label()
        self.box.addWidget(self.summary)
        gap = QWidget()  # empty and frameless: what follows is not window text (A11Y-93)
        gap.setObjectName("report_gap")
        self.box.addWidget(gap)
        self.text = ReportView(S.REPORT_VIEW_NAME.format(title=title))
        self.box.addWidget(self.text, 1)
        close = QPushButton(S.CLOSE)
        close.clicked.connect(self.close)
        self.box.addLayout(_button_row(*buttons, close))  # `buttons`: before Close
        close.setDefault(True)
        self.close_button = close
        self.set_report(text)

    def set_report(self, text: str) -> None:
        """Show the report `text`: its first line as the summary, all of it in the field."""
        self.summary.setText(text.split("\n", 1)[0])
        self.text.setText(text)


def about_text() -> str:
    import hds
    import wireviz

    return S.ABOUT.format(version=hds.__version__, wireviz=wireviz.__version__)


def config_line(
    folder: Path | None,
    kind: str | None,
    saved: bool = True,
    harness: Path | None = None,
    short: bool = False,
) -> str:
    """One line on what the rules use: the config folder and the kind of the harness. An
    unsaved harness has no folder yet, so it has no config folder "next to" it (UX-CHECK-09). A
    folder `config` next to the harness file `harness` that the rules do not use (written after
    the open) is named, with the way to use it: "no config folder next to the harness" right
    after Write profile into it contradicted the file manager (WALK-05). `short`: for the status
    line, the folder `config` next to the harness in words and any other by its last two
    folders (R216 PATHS-07); the windows name the whole path."""
    none = S.NO_CONFIG_FOLDER if saved else S.NO_CONFIG_UNTITLED
    beside = harness.parent / "config" if harness is not None else None
    if folder is None and beside is not None and beside.is_dir():
        none = S.CONFIG_NOT_IN_USE.format(folder=short_folder(beside) if short else beside)
    shown: object = folder if folder is not None else none
    if short and folder is not None:
        shown = S.CONFIG_NEXT_TO if folder == beside else short_folder(folder)
    return S.CONFIG_IN_USE.format(folder=shown, kind=kind or S.KIND_NOT_SET)


# How long the Check and ICD windows wait after an edit before they check again, and the run
# time above which they do not check again by themselves (a very large harness): then the list
# greys and waits for "Check again", as before (UX-CHECK-01).
RECHECK_DELAY_MS = 400
RECHECK_SLOW_S = 1.0

_KEY = Qt.ItemDataRole.UserRole + 1  # (group, rule, target): the selection kept over a check


def document_view(store: DocStore, config_dir: Path | None) -> Any:
    """The view of the harness in the editor, as the rules read it: the unsaved document, the
    config of its kind and the path of its file (None while untitled). With the path the rules
    that read the folder (the block diagram, the harnesses it mates with) run as in `drc` on the
    saved file (UX-CHECK-04), with the words of the files on disk that YAML reads as something
    else (R167). Raises `HarnessError`, `ConfigError` or `OSError`."""
    from dataclasses import replace

    from hds.adapter import config_for, view_of

    doc = store.doc
    config = config_for(config_dir, doc.meta)  # the files of its kind too
    view = view_of(doc.wireviz_data(), doc.meta, config, store.path)
    return replace(view, yaml_words=store.yaml_words) if store.yaml_words else view


class _Recheck(QObject):
    """Runs the check of a window again shortly after the harness changed, while the window is
    open; the person keeps their place in the list (UX-CHECK-01). When the last check was slow,
    it does not: the window shows the list as old until "Check again"."""

    def __init__(self, dialog: QDialog, run: Callable[[], object]) -> None:
        super().__init__(dialog)
        self.dialog = dialog
        self.seconds = 0.0  # the time of the last check
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(RECHECK_DELAY_MS)
        self.timer.timeout.connect(run)

    def start(self) -> bool:
        """Check again soon; False when the window is closed or the last check was slow."""
        if not self.dialog.isVisible() or self.seconds > RECHECK_SLOW_S:
            return False
        self.timer.start()
        return True

    def stale_text(self) -> str:
        if self.seconds > RECHECK_SLOW_S and self.dialog.isVisible():
            return S.CHECK_STALE_SLOW.format(seconds=self.seconds)
        return S.CHECK_STALE

    def timed(self, run: Callable[[], Any]) -> Any:
        self.timer.stop()
        start = time.perf_counter()
        try:
            return run()
        finally:
            self.seconds = time.perf_counter() - start


def _keep_place(tree: QTreeWidget) -> Callable[[], None]:
    """Remember the selected row of `tree` (by its key), the rows that are open or closed (by
    their keys) and the scroll position; the function that is returned selects the row again
    after the list was made again, at any depth, and opens and closes the rows as they were.
    When the row is gone (the finding is fixed or waived), the row that took its place in its
    group is selected: the next finding."""
    bar = tree.verticalScrollBar()
    scroll = bar.value()
    item = tree.currentItem() if tree.selectedItems() else None
    key = item.data(0, _KEY) if item is not None else None
    parent = (item.parent() or tree.invisibleRootItem()) if item is not None else None
    group = parent.data(0, _KEY) if parent is not None else None
    row = parent.indexOfChild(item) if parent is not None and item is not None else -1

    def rows(of: QTreeWidgetItem) -> list[QTreeWidgetItem]:
        return [c for c in (of.child(i) for i in range(of.childCount())) if c is not None]

    def walk(of: QTreeWidgetItem) -> list[QTreeWidgetItem]:
        out: list[QTreeWidgetItem] = []
        for c in rows(of):
            out += [c, *walk(c)]
        return out

    opened = {
        k: c.isExpanded()
        for c in walk(tree.invisibleRootItem())
        if c.childCount() and (k := c.data(0, _KEY)) is not None and _hashable(k)
    }

    def restore() -> None:
        everything = walk(tree.invisibleRootItem())
        for c in everything:
            k = c.data(0, _KEY)
            if c.childCount() and k is not None and _hashable(k) and k in opened:
                c.setExpanded(opened[k])
        bar.setValue(scroll)
        if key is None:
            return
        root = tree.invisibleRootItem()
        found = next((c for c in everything if c.data(0, _KEY) == key), None)
        if found is None and row >= 0:
            home = next((g for g in [root, *everything] if g.data(0, _KEY) == group), None)
            if home is not None and home.childCount():
                found = home.child(min(row, home.childCount() - 1))
        if found is not None:
            tree.setCurrentItem(found)
            bar.setValue(scroll)
            tree.scrollToItem(found)

    return restore


def _hashable(value: object) -> bool:
    try:
        hash(value)
    except TypeError:
        return False
    return True


#: px of the screen height that a window opened by `widen` leaves for its title bar
FRAME_ROOM = 40


def widen(dialog: QWidget, chars: int) -> None:
    """Make `dialog` about `chars` characters wide (of its font, so it follows the scale), never
    wider than the screen and never narrower than it is: a window of wide tables shows more of
    their columns at once. It is never higher than the screen either (HF8-13): a table that
    asks for many rows of wrapped text made the change register 912 px high on a 768 px laptop
    screen, its buttons below the edge; the table scrolls instead."""
    want = dialog.fontMetrics().averageCharWidth() * chars
    screen = dialog.screen()
    room = None
    if screen is not None:
        geometry = screen.availableGeometry()
        want = min(want, int(geometry.width() * 0.9))
        room = max(geometry.height() - FRAME_ROOM, dialog.minimumHeight())
    width, height = dialog.width(), dialog.height()
    if want > width:
        width, height = want, max(height, dialog.sizeHint().height())
    if room is not None:
        height = min(height, room)
    if (width, height) != (dialog.width(), dialog.height()):
        dialog.resize(width, height)


def _check_size(dialog: QWidget) -> tuple[int, int]:
    """The first size of the Check window: room for the rule names and a few findings, never
    more than the screen."""
    width, height = 900, 520
    screen = dialog.screen()
    if screen is not None:
        room = screen.availableGeometry()
        width, height = min(width, room.width()), min(height, room.height())
    return width, height


class _FolderRow(QWidget):
    """A folder field with a "Choose…" button."""

    chosen = Signal(Path)  # a folder chosen with the button (not typed)

    def __init__(self, title: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.title = title
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        self.edit = QLineEdit()
        self.edit.setPlaceholderText(S.FOLDER)
        self.edit.setAccessibleName(title)
        # room for a path of about 40 characters: a narrow field showed its last 20 (VIS-16)
        self.edit.setMinimumWidth(self.edit.fontMetrics().averageCharWidth() * FOLDER_CHARS)
        self.button = QPushButton(icon("open"), S.CHOOSE)
        self.button.setAccessibleDescription(title)
        self.button.setAutoDefault(False)
        self.button.clicked.connect(self.choose)
        row.addWidget(self.edit, 1)
        row.addWidget(self.button)

    def choose(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, self.title, self.edit.text())
        if folder:
            self.edit.setText(folder)
            self.chosen.emit(Path(folder))

    def folder(self) -> Path | None:
        text = self.edit.text().strip()
        return Path(text) if text else None
