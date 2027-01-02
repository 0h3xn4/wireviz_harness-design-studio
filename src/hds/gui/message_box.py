"""The message and question box of the Workbench (HF6-14, VIS10-16): modal to its own window,
with the line icons of the theme in place of Qt's stock bitmaps."""

from __future__ import annotations

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QShowEvent
from PySide6.QtWidgets import QLabel, QMessageBox, QStyle

from hds.gui.icons import icon

__all__ = ["MESSAGE_ICONS", "MessageBox"]

# the line icon and its colour token for each kind of message box (VIS10-16)
MESSAGE_ICONS: dict[QMessageBox.Icon, tuple[str, str]] = {
    QMessageBox.Icon.Question: ("help", "accent"),
    QMessageBox.Icon.Information: ("info", "accent"),
    QMessageBox.Icon.Warning: ("warning", "status.caution"),
    QMessageBox.Icon.Critical: ("error", "status.critical"),
}
_REDRAW_ICON = (QEvent.Type.StyleChange, QEvent.Type.PaletteChange, QEvent.Type.FontChange)


class MessageBox(QMessageBox):
    """A message or question box of the Workbench (HF6-14): modal to its own window only, so
    the manual (F1, a window of its own) can still be scrolled, searched and followed while the
    box waits. A QMessageBox is modal to the whole program by default; a box without a parent
    stays so."""

    def setIcon(self, kind: QMessageBox.Icon) -> None:  # noqa: N802 (Qt name)
        """The kind of the box as Qt keeps it (its sound, `icon()`, what a screen reader
        says), drawn with the line icons of the Workbench in the theme colours, not Qt's stock
        bitmap (VIS10-16)."""
        super().setIcon(kind)
        self._line_icon()

    def _line_icon(self) -> None:
        name = MESSAGE_ICONS.get(self.icon())
        label = self.findChild(QLabel, "qt_msgboxex_icon_label")
        if name is not None and label is not None:
            side = self.style().pixelMetric(QStyle.PixelMetric.PM_MessageBoxIconSize, None, self)
            label.setPixmap(icon(*name).pixmap(side, side))

    def changeEvent(self, event: QEvent) -> None:  # noqa: N802 (Qt name)
        """Qt draws its stock bitmap again when the box is polished on show (a style change)
        and when the theme changes; the line icon goes back on top (VIS10-16)."""
        super().changeEvent(event)
        if event.type() in _REDRAW_ICON:
            self._line_icon()

    def showEvent(self, event: QShowEvent) -> None:  # noqa: N802 (Qt name)
        super().showEvent(event)
        self._line_icon()

    def exec(self) -> int:
        app_modal = self.windowModality() == Qt.WindowModality.ApplicationModal
        if self.parentWidget() is not None and app_modal:
            self.setWindowModality(Qt.WindowModality.WindowModal)
        return super().exec()
