# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The widget style: Fusion, with check boxes and radio buttons drawn from the palette, and the
gaps of layouts on the 4 px grid of the tokens.

The platform styles draw these with the window colour darkened, which leaves an unticked box
invisible on the dark theme. Here each state is painted with `QPainter` in the palette's colours
(a visible border, a tick, a dash or a dot inside, never colour alone), so a palette change is
enough to follow the theme. One style on Ubuntu and Windows: the look comes from the tokens.

The colours come from the application palette, not from the palette of the widget: the style
sheet gives item views a light selection colour as their Highlight, which made a ticked box in a
list almost invisible next to an unticked one (VIS-13).
"""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QPainter, QPalette, QPen
from PySide6.QtWidgets import (
    QApplication,
    QProxyStyle,
    QStyle,
    QStyleHintReturn,
    QStyleOption,
    QWidget,
)

from hds.gui.theme.tokens import (
    ICON_SIZE,
    LAYOUT_MARGIN,
    LAYOUT_SPACING,
    RADIUS_CONTROL,
)

_SIZE_METRICS = (
    QStyle.PixelMetric.PM_IndicatorWidth,
    QStyle.PixelMetric.PM_IndicatorHeight,
    QStyle.PixelMetric.PM_ExclusiveIndicatorWidth,
    QStyle.PixelMetric.PM_ExclusiveIndicatorHeight,
)
_ICON_METRICS = (
    QStyle.PixelMetric.PM_SmallIconSize,
    QStyle.PixelMetric.PM_ToolBarIconSize,
    QStyle.PixelMetric.PM_ButtonIconSize,
    QStyle.PixelMetric.PM_TabBarIconSize,
)
_MARGIN_METRICS = (
    QStyle.PixelMetric.PM_LayoutLeftMargin,
    QStyle.PixelMetric.PM_LayoutTopMargin,
    QStyle.PixelMetric.PM_LayoutRightMargin,
    QStyle.PixelMetric.PM_LayoutBottomMargin,
)
_SPACING_METRICS = (
    QStyle.PixelMetric.PM_LayoutHorizontalSpacing,
    QStyle.PixelMetric.PM_LayoutVerticalSpacing,
)
_BOXES = (
    QStyle.PrimitiveElement.PE_IndicatorCheckBox,
    QStyle.PrimitiveElement.PE_IndicatorItemViewItemCheck,
)


class ThemeStyle(QProxyStyle):
    """Fusion plus the theme's indicators and icon sizes."""

    def __init__(self) -> None:
        super().__init__("Fusion")

    def polish(self, target: object) -> object:  # type: ignore[override]
        """Fusion's polish; a widget also gets the keyboard rules of `hds.gui.a11y` (Tab leaves
        a table of a form, A11Y-01), so every table of every window follows them."""
        if isinstance(target, QWidget):
            from hds.gui.a11y import keyboard_tables  # a11y imports no theme: no cycle

            keyboard_tables(target)
        return super().polish(target)  # type: ignore[call-overload]

    def styleHint(
        self,
        hint: QStyle.StyleHint,
        option: QStyleOption | None = None,
        widget: QWidget | None = None,
        returnData: QStyleHintReturn | None = None,
    ) -> int:
        # typing the start of an item in an open menu goes to it ("Ex" to Export…), so a menu is
        # quick by keyboard without a mnemonic letter on each item (A11Y-13)
        if hint == QStyle.StyleHint.SH_Menu_KeyboardSearch:
            return 1
        return super().styleHint(hint, option, widget, returnData)

    def pixelMetric(
        self,
        metric: QStyle.PixelMetric,
        option: QStyleOption | None = None,
        widget: QWidget | None = None,
    ) -> int:
        if metric in _SIZE_METRICS or metric in _ICON_METRICS:
            return ICON_SIZE
        # the gaps of a layout that sets none: on the 4 px grid of the tokens (POL-03)
        if metric in _MARGIN_METRICS:
            return LAYOUT_MARGIN
        if metric in _SPACING_METRICS:
            return LAYOUT_SPACING
        return super().pixelMetric(metric, option, widget)

    def drawPrimitive(
        self,
        element: QStyle.PrimitiveElement,
        option: QStyleOption,
        painter: QPainter,
        widget: QWidget | None = None,
    ) -> None:
        if element in _BOXES:
            self._draw(painter, option, round_=False)
        elif element == QStyle.PrimitiveElement.PE_IndicatorRadioButton:
            self._draw(painter, option, round_=True)
        else:
            super().drawPrimitive(element, option, painter, widget)

    def _draw(self, p: QPainter, option: QStyleOption, *, round_: bool) -> None:
        state = option.state
        pal = QApplication.palette()  # not the item view's: its Highlight is the selection
        enabled = bool(state & QStyle.StateFlag.State_Enabled)
        on = bool(state & QStyle.StateFlag.State_On)
        part = bool(state & QStyle.StateFlag.State_NoChange)
        group = QPalette.ColorGroup.Active if enabled else QPalette.ColorGroup.Disabled
        border = pal.color(group, QPalette.ColorRole.Shadow)  # border.control
        accent = pal.color(group, QPalette.ColorRole.Highlight)
        tick = pal.color(group, QPalette.ColorRole.HighlightedText)
        if not enabled:  # disabled: the muted tone for the outline, the tick and the fill
            border = accent = pal.color(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text)
            tick = pal.color(QPalette.ColorRole.Base)
        rect = QRectF(option.rect)
        edge = float(min(rect.width(), rect.height()))
        box = QRectF(
            rect.center().x() - edge * 0.44,
            rect.center().y() - edge * 0.44,
            edge * 0.88,
            edge * 0.88,
        )
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        filled = on or part
        p.setPen(QPen(accent if filled else border, max(1.0, edge / 10)))
        p.setBrush(accent if filled and not round_ else pal.color(QPalette.ColorRole.Base))
        if round_:
            p.drawEllipse(box)
            if on:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(accent)
                p.drawEllipse(box.adjusted(edge * 0.24, edge * 0.24, -edge * 0.24, -edge * 0.24))
        else:
            radius = RADIUS_CONTROL * edge / ICON_SIZE / 2
            p.drawRoundedRect(box, radius, radius)
            if filled:
                pen = QPen(tick, max(1.5, edge / 8))
                pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
                p.setPen(pen)
                x, y, w = box.x(), box.y(), box.width()
                if part:
                    p.drawLine(
                        QPointF(x + w * 0.28, y + w * 0.5), QPointF(x + w * 0.72, y + w * 0.5)
                    )
                else:
                    p.drawPolyline(
                        [
                            QPointF(x + w * 0.24, y + w * 0.52),
                            QPointF(x + w * 0.42, y + w * 0.70),
                            QPointF(x + w * 0.76, y + w * 0.30),
                        ]
                    )
        p.restore()
