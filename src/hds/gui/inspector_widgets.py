# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The widgets that the Inspector (`hds.gui.inspector`) builds its fields with: a note as tall as
its text (`FitNote`), a button and a choice box that cut a long text with an ellipsis
(`ElidedButton`, `ElidedCombo`), the choice editor of a table cell (`ChoiceDelegate`), and the
wrapped labels and button rows of its form (roadmap R132)."""

from __future__ import annotations

from typing import cast

from PySide6.QtCore import (
    QAbstractItemModel,
    QEvent,
    QModelIndex,
    QObject,
    QPersistentModelIndex,
    QSize,
    Qt,
    QTimer,
)
from PySide6.QtGui import QHelpEvent, QPaintEvent, QResizeEvent
from PySide6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionButton,
    QStyleOptionComboBox,
    QStyleOptionViewItem,
    QStylePainter,
    QToolTip,
    QWidget,
)

from hds.gui.cell_table import CellModel, editor_name
from hds.gui.theme import current_theme


class FitNote(QLabel):
    """A word-wrapped note that is as tall as its text at its width. A form row of a wrapped
    label got the height of the width the form had first; when the label column or the scroll
    bar then took room, the note kept that height and its first and last lines were cut: the
    part note under Part lost the line "Generic part" (visual audit 4 VIS4-10)."""

    def __init__(self, text: str = "", parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setWordWrap(True)

    def _fit(self) -> None:
        need = self.heightForWidth(self.width()) if self.text() else 0
        if need != self.minimumHeight():
            self.setMinimumHeight(max(need, 0))

    def setText(self, text: str) -> None:  # noqa: N802 (Qt name)
        super().setText(text)
        self._fit()

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802 (Qt name)
        super().resizeEvent(event)
        self._fit()


class ElidedButton(QPushButton):
    """A button whose text is shortened in the middle ("…") when the panel is narrower than
    the text (a long cable name at a large text size). `text()` and the accessible name are the
    whole text."""

    MIN_CHARS = 12

    def __init__(self, text: str, parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        policy = self.sizePolicy()
        policy.setHorizontalPolicy(QSizePolicy.Policy.Preferred)  # it may be narrower than its text
        self.setSizePolicy(policy)

    def minimumSizeHint(self) -> QSize:
        hint = super().minimumSizeHint()
        short = self.fontMetrics().averageCharWidth() * self.MIN_CHARS
        return QSize(min(hint.width(), short), hint.height())

    def _option(self) -> QStyleOptionButton:
        option = QStyleOptionButton()
        self.initStyleOption(option)
        room = self.style().subElementRect(QStyle.SubElement.SE_PushButtonContents, option, self)
        if self.fontMetrics().horizontalAdvance(option.text) > room.width():
            option.text = self.fontMetrics().elidedText(
                option.text, Qt.TextElideMode.ElideMiddle, room.width()
            )
        return option

    def shown_text(self) -> str:
        """The text as the button paints it."""
        return self._option().text

    def paintEvent(self, event: QPaintEvent) -> None:
        QStylePainter(self).drawControl(QStyle.ControlElement.CE_PushButton, self._option())


class ElidedCombo(QComboBox):
    """A combo box whose current text is cut at the right ("…") when the panel is narrower
    than the text, instead of being clipped mid-letter (VIS2-22: "Flatsat: flatsat harnes")."""

    def _option(self) -> QStyleOptionComboBox:
        option = QStyleOptionComboBox()
        self.initStyleOption(option)
        room = self.style().subControlRect(
            QStyle.ComplexControl.CC_ComboBox, option, QStyle.SubControl.SC_ComboBoxEditField, self
        )
        if self.fontMetrics().horizontalAdvance(option.currentText) > room.width():
            option.currentText = self.fontMetrics().elidedText(
                option.currentText, Qt.TextElideMode.ElideRight, room.width()
            )
        return option

    def shown_text(self) -> str:
        """The text as the box paints it."""
        return self._option().currentText

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QStylePainter(self)
        option = self._option()
        painter.drawComplexControl(QStyle.ComplexControl.CC_ComboBox, option)
        painter.drawControl(QStyle.ControlElement.CE_ComboBoxLabel, option)


class _ChoiceBox(QComboBox):
    """The choice box of a table cell. `from_list` is True while the choice that Qt says
    (`activated`) comes from its open list (a click or Enter there): the list hides itself right
    before it says the choice. A closed box says a choice on each arrow key or typed letter too,
    and those only change the box (HF9-25)."""

    from_list = False

    def hidePopup(self) -> None:
        super().hidePopup()
        self.from_list = True
        QTimer.singleShot(0, self, self._list_done)  # dropped with the box

    def _list_done(self) -> None:
        self.from_list = False


class ChoiceDelegate(QStyledItemDelegate):
    """The editor of a table cell that holds one of a few words: a choice box of an empty
    choice and `choices`. A choice from the open list (Alt+Down, a click) is set at once; the
    arrows and a typed letter choose in the closed box, and Enter, Tab or another cell sets it:
    the first Down wrote `pincount` and closed the editor, and the next one moved a row down
    (HF9-25)."""

    def __init__(self, choices: tuple[str, ...], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.choices = choices

    def createEditor(
        self,
        parent: QWidget,
        option: QStyleOptionViewItem,
        index: QModelIndex | QPersistentModelIndex,
    ) -> QWidget:
        box = _ChoiceBox(parent)
        box.addItems(["", *self.choices])
        model = index.model()
        if isinstance(model, CellModel):  # named as every other cell editor (HF8-32, FU-01)
            box.setAccessibleName(editor_name(model, index.row(), index.column()))
        box.activated.connect(lambda _i: self._choose(box))
        return box

    def _choose(self, box: _ChoiceBox) -> None:
        if not box.from_list:
            return  # an arrow key or a letter in the closed box: chosen, not set yet
        box.from_list = False
        self.commitData.emit(box)
        self.closeEditor.emit(box)

    def setEditorData(self, editor: QWidget, index: QModelIndex | QPersistentModelIndex) -> None:
        if isinstance(editor, QComboBox):
            text = str(index.data(Qt.ItemDataRole.EditRole) or "")
            found = editor.findText(text)
            if found < 0 and text:  # a value of the file that is not a choice
                editor.addItem(text)
                found = editor.count() - 1
            editor.setCurrentIndex(max(found, 0))

    def setModelData(
        self,
        editor: QWidget,
        model: QAbstractItemModel,
        index: QModelIndex | QPersistentModelIndex,
    ) -> None:
        if isinstance(editor, QComboBox):
            model.setData(index, editor.currentText(), Qt.ItemDataRole.EditRole)


LABEL_CHARS = 16  # a field label wraps at about this many characters


def section_head(text: str) -> QLabel:
    """The head of a section of the Inspector ("Own fields (in the .meta.yaml file)", "WireViz
    metadata (in the .yml file)"): in the weight of the Face and Pins headings, with room
    above it. Muted and small, it read as the help of a field (VIS10-08)."""
    head = QLabel(text)
    head.setWordWrap(True)
    head.setFont(current_theme().font("base", weight=600))
    head.setContentsMargins(0, current_theme().space(8), 0, 0)
    return head


class CutValueTip(QObject):
    """The tooltip of a text field or choice of the Inspector that its value does not fit:
    the whole value first, then the help of the field (VIS10-08: "W104 CAN bus: OBC to F" read
    as a whole title). The tooltip property stays the help, so a screen reader says no more."""

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if event.type() != QEvent.Type.ToolTip or not isinstance(event, QHelpEvent):
            return False
        if isinstance(watched, QLineEdit):
            value = watched.text()
        elif isinstance(watched, QComboBox):
            value = watched.currentText()
        else:
            return False
        widget = cast(QWidget, watched)
        room = widget.contentsRect().width() - 2 * current_theme().space(8)
        if isinstance(watched, QComboBox):
            room -= current_theme().space(24)  # the drop-down button
        if not value or widget.fontMetrics().horizontalAdvance(value) <= room:
            return False  # it fits: the help alone
        own = widget.toolTip()
        QToolTip.showText(event.globalPos(), f"{value}\n\n{own}" if own else value, widget)
        return True


def _wrap_labels(form: QFormLayout) -> None:
    """Wrap the field labels at `LABEL_CHARS` characters: the longest label ("Checked on
    (YYYY-MM-DD)") set the width of the label column and left the fields 84 px (VIS-11)."""
    for row in range(form.rowCount()):
        item = form.itemAt(row, QFormLayout.ItemRole.LabelRole)
        label = item.widget() if item is not None else None
        if not isinstance(label, QLabel) or not label.text():
            continue
        metrics = label.fontMetrics()
        cap = metrics.averageCharWidth() * LABEL_CHARS
        if metrics.horizontalAdvance(label.text()) > cap:  # a short label stays on one line
            label.setWordWrap(True)
            label.setFixedWidth(cap)


def _button_row(form: QFormLayout, button: QPushButton) -> None:
    """A button on a row of its own, from the left edge: in the field column it needed the
    label column beside it, and at a large text size the panel had no room left (VIS-11)."""
    button.setSizePolicy(QSizePolicy.Policy.Maximum, button.sizePolicy().verticalPolicy())
    form.addRow(button)


_CLEAR_KEYS = (Qt.Key.Key_Delete, Qt.Key.Key_Backspace)
