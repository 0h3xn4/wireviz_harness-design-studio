# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The items of the canvas of the block diagram (`hds.gui.block_canvas`), no layer of it: the
sizes and keys of the canvas, the colours of the drawing on the screen (`screen`,
`line_colour`, light and dark), the key of an item (`kind_of`, `name_of`), the text item
(`TextItem`) and the picture of a block type."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QGraphicsItem, QGraphicsPathItem, QStyleOptionGraphicsItem, QWidget

from hds.block_outputs import (
    FRAME_FILLS,
    FRAME_STROKE,
    INK,
    MARK,
    MUTED,
    PAPER,
    PARTNER_INK,
    Icon,
    Line,
    Rect,
    Shape,
    Text,
)
from hds.blocks import Diagram
from hds.gui.theme import current_theme

KEY = 0  # the data of an item: the key of the diagram item that it draws (`item_key`)
PORT = 1  # the data of a port item: (block, connector)
BEND = 2  # the data of a bend handle: (interface id, index in its route)
BEND_SIZE = 8.0  # a bend handle of the selected link: a square of this size (file units)
PORT_W, PORT_H = 14.0, 8.0  # a port: a tab across the edge of its block (file units)
PORT_GAP = 34.0  # between the ports on one edge (room for the name beside a tab)
PORT_FREE = FRAME_STROKE  # the outline of a port that serves no link (the drawing's grey)
PORT_TEXT = 8.0  # the size of the name of a port
EDGE = 9.0  # a press this near the border of a block starts a link
HANDLE = 9.0  # the size of the resize square
DRAG_START = 4  # pixels of the screen before a press becomes a drag
NEAR = 12  # pixels of the screen: a link let go this near a block goes to it (a near miss)
ZOOM_STEP = 1.2
MIN_ZOOM, MAX_ZOOM = 0.1, 6.0
ROOM = 400.0  # free canvas round the drawing, to drop new blocks
# the opacity of an item that a highlight leaves out (roadmap R57): 0.4 keeps a faint label
# readable (about 2.6:1 instead of 1.6:1 at 0.2) while it still recedes (A11Y-15)
FAINT = 0.4


def _select() -> QColor:
    """The colour of the selection (the accent of the theme)."""
    return current_theme().color("accent")


def _target() -> QColor:
    """The colour of the block that a link would end at."""
    return current_theme().color("canvas.target")


LINK_GLOW = 9.0  # the width of the soft glow under a selected link, in drawing units
DARK_LIFT = 0.3  # how far a line colour goes toward white on the dark paper


def _dark() -> bool:
    return current_theme().name == "dark"


def screen(colour: str, key: str | None = None) -> QColor:
    """`colour` of the drawing as the canvas shows it. In the dark theme the paper, the frames,
    the texts on the paper and the lines take the colours of the theme (the canvas was a white
    pane in a dark window: VIS-01); a block keeps its fill and the dark ink of its texts. The
    marks (the boundary frame and its name, the outlines of Changed since…) take the accent of
    the theme: the accent of the light paper was 2.9:1 on a dark frame (VIS8-02). The exported
    SVG and PNG stay as they are."""
    if not _dark():
        return QColor(colour)
    tokens = current_theme().tokens
    on_paper = key is None or kind_of(key) != "block"
    paper = {
        PAPER: "bg.surface",
        FRAME_FILLS[0]: "bg.raised",
        FRAME_FILLS[1]: "bg.hover",
        FRAME_STROKE: "border.strong",
    }
    ink = {INK: "text.primary", MUTED: "text.muted", PARTNER_INK: "text.muted"}
    low = colour.lower()
    if low == MARK.lower():
        return QColor(tokens["accent"])
    if low in paper:
        return QColor(tokens[paper[low]])
    if on_paper and low in ink:
        return QColor(tokens[ink[low]])
    return QColor(colour)


def line_colour(colour: str) -> QColor:
    """A line (or the label of a line) on the paper: lighter in the dark theme, so that dark
    type colours (data blue, other grey) stay visible."""
    c = QColor(colour)
    if not _dark():
        return c
    k = DARK_LIFT
    return QColor(
        round(c.red() + (255 - c.red()) * k),
        round(c.green() + (255 - c.green()) * k),
        round(c.blue() + (255 - c.blue()) * k),
    )


def kind_of(key: str) -> str:
    return key.partition(":")[0]


def name_of(key: str) -> str:
    return key.partition(":")[2]


class TextItem(QGraphicsItem):
    """A `hds.block_outputs.Text`: anchored at its start or middle, `y` is its middle; an
    optional box behind it (the label of a line)."""

    def __init__(self, shape: Text, dx: float, dy: float) -> None:
        super().__init__()
        self.text = shape.text
        self.font = QFont()
        self.font.setPixelSize(max(1, round(shape.size)))
        self.font.setBold(shape.bold)
        metrics = QFontMetricsF(self.font)
        self.width = metrics.horizontalAdvance(shape.text)
        self.height = metrics.height()
        self.ascent = metrics.ascent()
        left = shape.x - dx - (self.width / 2 if shape.anchor == "middle" else 0.0)
        self.setPos(left, shape.y - dy - self.height / 2)
        on_line = shape.key is not None and kind_of(shape.key) == "interface"
        self.colour = line_colour(shape.colour) if on_line else screen(shape.colour, shape.key)
        self.back = None if shape.back is None else screen(shape.back, shape.key)

    def boundingRect(self) -> QRectF:
        return QRectF(-3.0, 0.0, self.width + 6.0, self.height)

    def paint(
        self,
        painter: QPainter,
        option: QStyleOptionGraphicsItem,
        widget: QWidget | None = None,
    ) -> None:
        if self.back is not None:
            painter.fillRect(self.boundingRect(), self.back)
        painter.setFont(self.font)
        painter.setPen(self.colour)
        painter.drawText(QPointF(0.0, self.ascent), self.text)


def _pen(colour: str | QColor, width: float, dashes: tuple[float, ...] = ()) -> QPen:
    pen = QPen(QColor(colour), width)
    pen.setCapStyle(Qt.PenCapStyle.FlatCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    if dashes:
        pen.setDashPattern([d / width for d in dashes])  # Qt counts dashes in pen widths
    return pen


def _icon_item(s: Icon, dx: float, dy: float) -> QGraphicsPathItem:
    """The picture of a block type (R36): in the colour of the block outline, which keeps its
    colour in the dark theme as the block does (`screen`)."""
    path = QPainterPath()
    for st in s.strokes:
        path.moveTo(st[0][0] - dx, st[0][1] - dy)
        for x, y in st[1:]:
            path.lineTo(x - dx, y - dy)
    item = QGraphicsPathItem(path)
    # the legend (no key) is on the paper: lighter in the dark theme, as a line
    colour = screen(s.colour, s.key) if s.key is not None else line_colour(s.colour)
    pen = QPen(colour, s.width)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    item.setPen(pen)
    if s.filled:
        item.setBrush(QBrush(colour))
    return item


Edit = Callable[[Diagram], Diagram]


def shape_item(s: Shape, dx: float, dy: float) -> QGraphicsItem:
    """The item of the canvas that draws the shape `s` of a drawing with the origin (dx, dy)."""
    if isinstance(s, Rect):
        path = QPainterPath()
        path.addRoundedRect(QRectF(s.x - dx, s.y - dy, s.width, s.height), s.radius, s.radius)
        shape = QGraphicsPathItem(path)
        shape.setBrush(QBrush(screen(s.fill, s.key)))
        shape.setPen(_pen(screen(s.stroke, s.key), s.stroke_width))
        return shape
    if isinstance(s, Line):
        path = QPainterPath(QPointF(s.points[0][0] - dx, s.points[0][1] - dy))
        for x, y in s.points[1:]:
            path.lineTo(x - dx, y - dy)
        line = QGraphicsPathItem(path)
        line.setPen(_pen(line_colour(s.colour), s.width, s.dashes))
        return line
    if isinstance(s, Icon):
        return _icon_item(s, dx, dy)
    return TextItem(s, dx, dy)


def port_tab(
    pt: QPointF, side: str, colour: QColor, fill: QColor, free: bool, tip: str
) -> QGraphicsPathItem:
    """The tab of a port at the point `pt` of the edge `side` of its block: outside the edge,
    so it covers no text of the block; dashed when the port is free."""
    across = side in ("top", "bottom")
    w, h = (PORT_W, PORT_H) if across else (PORT_H, PORT_W)
    out = PORT_H / 2 - 1.5
    nx, ny = {"top": (0, -out), "bottom": (0, out), "left": (-out, 0)}.get(side, (out, 0))
    cx, cy = pt.x() + nx, pt.y() + ny
    path = QPainterPath()
    path.addRoundedRect(QRectF(cx - w / 2, cy - h / 2, w, h), 2.5, 2.5)
    item = QGraphicsPathItem(path)
    pen = QPen(colour, 1.6)
    if free:
        pen.setStyle(Qt.PenStyle.DashLine)
    item.setPen(pen)
    item.setBrush(QBrush(fill))
    item.setToolTip(tip)
    item.setCursor(Qt.CursorShape.CrossCursor)
    return item
