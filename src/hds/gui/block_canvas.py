# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The canvas of the block diagram editor (`hds.gui.block_window`), draw.io-like.

It shows exactly the drawing that `blocks export` writes: the shapes of
`hds.block_outputs.drawing` (frames, interface lines, blocks, labels, the title and the legend),
in the units of the file (the canvas subtracts the origin of the drawing). So the SVG and PNG of
the diagram are what the person sees.

- Click selects a block, a frame or an interface (Ctrl+click adds); a drag on empty ground
  selects what lies fully inside the rubber band.
- Drag a block or a frame to move it (with the other selected ones); it goes into the frame
  under its centre (`hds.block_edit.drop`). A dashed outline shows where it lands.
- Drag the square at the bottom right corner of one selected block or frame to resize it.
- Drag from the edge of a block (or anywhere on a block in Link mode) to another block to add an
  interface. Esc stops.
- Double-click empty ground: a new flight unit there. Double-click an item: its name (the
  window puts the cursor in the Name field).
- Ctrl+wheel zooms, the middle button pans.

With `editable` False (the System tab of the Workbench, `hds.gui.system_tab`) nothing moves,
resizes or is added: click selects, a double-click asks for the item (`name_requested`) and a drag
from a block to another one asks for their link (`link_requested`).

The canvas holds no diagram of its own: it shows the diagram that the window gives
(`show_diagram`) and asks the window for each change (`edit_requested`)."""

from __future__ import annotations

from collections.abc import Callable, Mapping

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (
    QAction,
    QBrush,
    QColor,
    QContextMenuEvent,
    QFont,
    QFontMetricsF,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
    QWheelEvent,
)
from PySide6.QtWidgets import (
    QGraphicsItem,
    QGraphicsPathItem,
    QGraphicsRectItem,
    QGraphicsScene,
    QGraphicsView,
    QMenu,
    QStyleOptionGraphicsItem,
    QWidget,
)

from hds import block_edit
from hds.block_outputs import FRAME_HEAD, PAPER, Line, LinkStatus, Rect, Text, drawing
from hds.blocks import Box, Diagram
from hds.gui import strings as S
from hds.gui.theme import current_theme

KEY = 0  # the data of an item: the key of the diagram item that it draws (`item_key`)
EDGE = 9.0  # a press this near the border of a block starts a link
HANDLE = 9.0  # the size of the resize square
DRAG_START = 4  # pixels of the screen before a press becomes a drag
ZOOM_STEP = 1.2
MIN_ZOOM, MAX_ZOOM = 0.1, 6.0
ROOM = 400.0  # free canvas round the drawing, to drop new blocks


def _select() -> QColor:
    """The colour of the selection (the accent of the theme)."""
    return current_theme().color("accent")


def _target() -> QColor:
    """The colour of the block that a link would end at."""
    return current_theme().color("canvas.target")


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
        self.colour = QColor(shape.colour)
        self.back = None if shape.back is None else QColor(shape.back)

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


def _pen(colour: str, width: float, dashes: tuple[float, ...] = ()) -> QPen:
    pen = QPen(QColor(colour), width)
    pen.setCapStyle(Qt.PenCapStyle.FlatCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    if dashes:
        pen.setDashPattern([d / width for d in dashes])  # Qt counts dashes in pen widths
    return pen


class BlockCanvas(QGraphicsView):
    """The canvas: see the module."""

    selection_changed = Signal(list)  # the keys of the selected items
    #: a change: a function from the diagram to the new diagram, the undo text, and the keys to
    #: select after it (None: keep the selection)
    edit_requested = Signal(object, str, object)
    add_requested = Signal(float, float)  # a double-click on empty ground, in file units
    link_requested = Signal(str, str)  # from block, to block
    name_requested = Signal(str)  # a double-click on an item: its key
    message = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setScene(QGraphicsScene(self))
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        self.setBackgroundBrush(QBrush(QColor(PAPER)))
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setDragMode(QGraphicsView.DragMode.NoDrag)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.diagram = Diagram()
        self.status: Mapping[str, LinkStatus] | None = None
        self.selected: list[str] = []
        self.link_mode = False
        # False: the System tab of the Workbench: no move, resize or new block; a drag from a
        # block to another one still asks for a link (`link_requested`)
        self.editable = True
        self.item_actions: list[QAction] = []  # the menu of an item (right click)
        self.ground_actions: list[QAction] = []  # the menu of empty ground
        self.frame_actions: list[QAction] = []  # added to the menu of a subsystem frame
        self.overlay: list[QGraphicsItem] = []
        self._items: dict[str, list[QGraphicsItem]] = {}
        self._press: QPoint | None = None  # where the left button went down (view)
        self._press_scene = QPointF()
        self._mode: str | None = None  # "move", "resize", "link", "band", "pan" while dragging
        self._link_from: str | None = None
        self._target: str | None = None
        self._ghosts: list[QGraphicsItem] = []
        self._pan_from: QPoint | None = None

    # ---- showing the diagram -----------------------------------------------------------------
    def show_diagram(
        self,
        diagram: Diagram,
        selected: list[str] | None = None,
        status: Mapping[str, LinkStatus] | None = None,
    ) -> None:
        """Draw `diagram` (the whole scene again: a block diagram is small), then select
        `selected` (None: what is still there of the selection). `status`: the state of each
        interface (`hds.block_verify.link_status`), drawn as `blocks export` would; None: the
        plan."""
        self.diagram = diagram
        self.status = status
        scene = self.scene()
        self._clear_drag()
        scene.clear()
        self.overlay = []
        self._items = {}
        d = drawing(diagram, status)
        dx, dy = d.origin
        for z, s in enumerate(d.shapes):
            item: QGraphicsItem
            if isinstance(s, Rect):
                path = QPainterPath()
                path.addRoundedRect(
                    QRectF(s.x - dx, s.y - dy, s.width, s.height), s.radius, s.radius
                )
                shape = QGraphicsPathItem(path)
                shape.setBrush(QBrush(QColor(s.fill)))
                shape.setPen(_pen(s.stroke, s.stroke_width))
                item = shape
            elif isinstance(s, Line):
                path = QPainterPath(QPointF(s.points[0][0] - dx, s.points[0][1] - dy))
                for x, y in s.points[1:]:
                    path.lineTo(x - dx, y - dy)
                line = QGraphicsPathItem(path)
                line.setPen(_pen(s.colour, s.width, s.dashes))
                item = line
            else:
                item = TextItem(s, dx, dy)
            item.setZValue(z)
            if s.key is not None:
                item.setData(KEY, s.key)
                self._items.setdefault(s.key, []).append(item)
            scene.addItem(item)
        rect = scene.itemsBoundingRect().adjusted(-ROOM, -ROOM, ROOM, ROOM)
        scene.setSceneRect(rect.united(QRectF(-ROOM, -ROOM, 2 * ROOM, 2 * ROOM)))
        keep = self.selected if selected is None else selected
        self.select([k for k in keep if self.has(k)], emit=True)

    def has(self, key: str) -> bool:
        kind, name = kind_of(key), name_of(key)
        if kind == "block":
            return self.diagram.block(name) is not None
        if kind == "subsystem":
            return self.diagram.subsystem(name) is not None
        return kind == "interface" and self.diagram.interface(name) is not None

    def items_of(self, key: str) -> list[QGraphicsItem]:
        """The items that draw the diagram item `key`."""
        return list(self._items.get(key, []))

    def box_of(self, key: str) -> Box | None:
        item = self.diagram.block(name_of(key)) if kind_of(key) == "block" else None
        if kind_of(key) == "subsystem":
            item = self.diagram.subsystem(name_of(key))  # type: ignore[assignment]
        return None if item is None else item.box

    # ---- selection -------------------------------------------------------------------------
    def select(self, keys: list[str], emit: bool = True) -> None:
        self.selected = list(dict.fromkeys(keys))
        for item in self.overlay:
            self.scene().removeItem(item)
        self.overlay = []
        pen = QPen(_select(), 2.0, Qt.PenStyle.DashLine)
        pen.setCosmetic(True)
        for key in self.selected:
            box = self.box_of(key)
            if box is not None:
                mark = QGraphicsRectItem(
                    QRectF(box.x, box.y, box.width, box.height).adjusted(-3, -3, 3, 3)
                )
                mark.setPen(pen)
                mark.setZValue(10_000)
                self.scene().addItem(mark)
                self.overlay.append(mark)
            else:
                for item in self.items_of(key):
                    if isinstance(item, QGraphicsPathItem):
                        glow = QGraphicsPathItem(item.path())
                        sel = _select()
                        wide = QPen(QColor(sel.red(), sel.green(), sel.blue(), 90), 9.0)
                        wide.setCapStyle(Qt.PenCapStyle.RoundCap)
                        glow.setPen(wide)
                        glow.setZValue(item.zValue() - 0.5)
                        self.scene().addItem(glow)
                        self.overlay.append(glow)
        handle = self.handle_rect()
        if handle is not None:
            square = QGraphicsRectItem(handle)
            square.setBrush(QBrush(_select()))
            square.setPen(QPen(Qt.PenStyle.NoPen))
            square.setZValue(10_001)
            self.scene().addItem(square)
            self.overlay.append(square)
        if emit:
            self.selection_changed.emit(list(self.selected))

    def handle_rect(self) -> QRectF | None:
        """The resize square of the one selected block or frame (None: none)."""
        if len(self.selected) != 1 or not self.editable:
            return None
        box = self.box_of(self.selected[0])
        if box is None:
            return None
        return QRectF(
            box.x + box.width - HANDLE / 2, box.y + box.height - HANDLE / 2, HANDLE, HANDLE
        )

    def key_at(self, pos: QPointF) -> str | None:
        """The key of the topmost diagram item at the scene point `pos` (lines with a little
        room on each side)."""
        room = 4.0
        area = QRectF(pos.x() - room, pos.y() - room, 2 * room, 2 * room)
        for item in self.scene().items(area, Qt.ItemSelectionMode.IntersectsItemShape):
            key = item.data(KEY)
            if not isinstance(key, str):
                continue
            if kind_of(key) == "interface" or item.contains(item.mapFromScene(pos)):
                return key
        return None

    def block_at(self, pos: QPointF) -> str | None:
        """The name of the block at the scene point `pos` (frames and lines do not count)."""
        for b in reversed(self.diagram.blocks):
            box = b.box
            if box is not None and QRectF(box.x, box.y, box.width, box.height).contains(pos):
                return b.name
        return None

    def on_edge(self, block: str, pos: QPointF) -> bool:
        """True when `pos` is near the border of the block (a press there starts a link)."""
        b = self.diagram.block(block)
        if b is None or b.box is None:
            return False
        r = QRectF(b.box.x, b.box.y, b.box.width, b.box.height)
        inner = r.adjusted(EDGE, EDGE, -EDGE, -EDGE)
        return r.contains(pos) and not inner.contains(pos)

    # ---- zoom ------------------------------------------------------------------------------
    def zoom(self) -> float:
        return self.transform().m11()

    def _zoom_by(self, factor: float) -> None:
        now = self.zoom()
        factor = max(MIN_ZOOM / now, min(MAX_ZOOM / now, factor))
        self.scale(factor, factor)

    def zoom_in(self) -> None:
        self._zoom_by(ZOOM_STEP)

    def zoom_out(self) -> None:
        self._zoom_by(1 / ZOOM_STEP)

    def fit(self) -> None:
        """Show the whole drawing (not more than 100 %)."""
        rect = QRectF()
        for items in self._items.values():
            for item in items:
                rect = rect.united(item.sceneBoundingRect())
        if rect.isEmpty():
            self.resetTransform()
            self.centerOn(0.0, 0.0)
            return
        self.fitInView(rect.adjusted(-20, -20, 20, 20), Qt.AspectRatioMode.KeepAspectRatio)
        if self.zoom() > 1.0:
            self.resetTransform()
            self.centerOn(rect.center())

    def wheelEvent(self, event: QWheelEvent) -> None:
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self._zoom_by(ZOOM_STEP if event.angleDelta().y() > 0 else 1 / ZOOM_STEP)
            event.accept()
            return
        super().wheelEvent(event)

    # ---- link mode -------------------------------------------------------------------------
    def set_link_mode(self, on: bool) -> None:
        self.link_mode = on
        self.viewport().setCursor(Qt.CursorShape.CrossCursor if on else Qt.CursorShape.ArrowCursor)
        if on:
            self.message.emit(S.BLK_LINK_HINT)

    # ---- the mouse -------------------------------------------------------------------------
    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.MiddleButton:
            self._mode, self._pan_from = "pan", event.position().toPoint()
            event.accept()
            return
        if event.button() != Qt.MouseButton.LeftButton:
            super().mousePressEvent(event)
            return
        self.setFocus()
        pos = self.mapToScene(event.position().toPoint())
        self._press, self._press_scene = event.position().toPoint(), pos
        handle = self.handle_rect()
        if handle is not None and handle.adjusted(-2, -2, 2, 2).contains(pos):
            self._mode = "resize"
            event.accept()
            return
        key = self.key_at(pos)
        add = bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier)
        block = self.block_at(pos)
        if block is not None and (self.link_mode or self.on_edge(block, pos)) and not add:
            self._mode, self._link_from = "link", block
            event.accept()
            return
        if key is None:
            if not add:
                self.select([])
            self._mode = "band"
        else:
            if add:
                keys = [k for k in self.selected if k != key]
                if key not in self.selected:
                    keys.append(key)
                self.select(keys)
            elif key not in self.selected:
                self.select([key])
            moves = self.editable and kind_of(key) != "interface"
            self._mode = "move" if moves else None
        event.accept()

    def _moving(self) -> list[str]:
        return [name_of(k) for k in self.selected if kind_of(k) in ("block", "subsystem")]

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._mode == "pan" and self._pan_from is not None:
            delta = event.position().toPoint() - self._pan_from
            self._pan_from = event.position().toPoint()
            across, down = self.horizontalScrollBar(), self.verticalScrollBar()
            across.setValue(across.value() - delta.x())
            down.setValue(down.value() - delta.y())
            return
        if self._press is None or self._mode is None:
            super().mouseMoveEvent(event)
            return
        if (event.position().toPoint() - self._press).manhattanLength() < DRAG_START:
            return
        pos = self.mapToScene(event.position().toPoint())
        self._clear_ghosts()
        if self._mode == "move":
            dx = block_edit.snap(pos.x() - self._press_scene.x())
            dy = block_edit.snap(pos.y() - self._press_scene.y())
            moved = self.diagram.move(self._moving(), dx, dy)
            for name in self._moving_all():
                item = moved.block(name) or moved.subsystem(name)
                if item is not None and item.box is not None:
                    self._ghost(QRectF(item.box.x, item.box.y, item.box.width, item.box.height))
        elif self._mode == "resize":
            box = self.box_of(self.selected[0])
            if box is not None:
                dx, dy = pos.x() - self._press_scene.x(), pos.y() - self._press_scene.y()
                w, h = max(block_edit.MIN_W, box.width + dx), max(block_edit.MIN_H, box.height + dy)
                self._ghost(QRectF(box.x, box.y, w, h))
        elif self._mode == "band":
            self._ghost(QRectF(self._press_scene, pos).normalized(), band=True)
        elif self._mode == "link" and self._link_from is not None:
            start = self.box_of(f"block:{self._link_from}")
            if start is not None:
                path = QPainterPath(QPointF(*start.centre))
                path.lineTo(pos)
                line = QGraphicsPathItem(path)
                pen = QPen(_select(), 2.0, Qt.PenStyle.DashLine)
                pen.setCosmetic(True)
                line.setPen(pen)
                line.setZValue(10_002)
                self.scene().addItem(line)
                self._ghosts.append(line)
            target = self.block_at(pos)
            self._target = target if target != self._link_from else None
            if self._target is not None:
                box = self.box_of(f"block:{self._target}")
                if box is not None:
                    self._ghost(QRectF(box.x, box.y, box.width, box.height), colour=_target())
        event.accept()

    def _moving_all(self) -> list[str]:
        names = set(self._moving())
        for n in list(names):
            if self.diagram.subsystem(n) is not None:
                names.update(self.diagram.inside(n))
        return sorted(names)

    def _ghost(self, rect: QRectF, band: bool = False, colour: QColor | None = None) -> None:
        item = QGraphicsRectItem(rect)
        colour = colour if colour is not None else _select()
        pen = QPen(colour, 1.5 if band else 2.0, Qt.PenStyle.DashLine)
        pen.setCosmetic(True)
        item.setPen(pen)
        if band:
            item.setBrush(QBrush(QColor(colour.red(), colour.green(), colour.blue(), 30)))
        item.setZValue(10_002)
        self.scene().addItem(item)
        self._ghosts.append(item)

    def _clear_ghosts(self) -> None:
        for item in self._ghosts:
            self.scene().removeItem(item)
        self._ghosts = []

    def _clear_drag(self) -> None:
        self._clear_ghosts()
        self._press, self._mode, self._link_from, self._target = None, None, None, None
        self._pan_from = None

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        mode, press = self._mode, self._press
        if mode == "pan":
            self._clear_drag()
            return
        if event.button() != Qt.MouseButton.LeftButton or press is None or mode is None:
            self._clear_drag()
            super().mouseReleaseEvent(event)
            return
        pos = self.mapToScene(event.position().toPoint())
        dragged = (event.position().toPoint() - press).manhattanLength() >= DRAG_START
        start, source, target = self._press_scene, self._link_from, self._target
        self._clear_drag()
        if mode == "move" and dragged:
            self.move_selection(pos.x() - start.x(), pos.y() - start.y())
        elif mode == "resize" and dragged:
            self.resize_selected(pos.x() - start.x(), pos.y() - start.y())
        elif mode == "band" and dragged:
            band = QRectF(start, pos).normalized()
            keys = [
                k
                for k in self._items
                if kind_of(k) != "interface"
                and (box := self.box_of(k)) is not None
                and band.contains(QRectF(box.x, box.y, box.width, box.height))
            ]
            add = bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier)
            self.select([*self.selected, *keys] if add else keys)
        elif mode == "link":
            if source is not None and target is not None:
                self.link_requested.emit(source, target)
            elif not dragged and source is not None:
                self.select([f"block:{source}"])
        event.accept()

    def move_selection(self, dx: float, dy: float) -> None:
        """Move the selected blocks and frames by (dx, dy) and drop them (one undo step)."""
        names = self._moving()
        if not names or (block_edit.snap(dx) == 0 and block_edit.snap(dy) == 0):
            return
        self.edit_requested.emit(lambda d: block_edit.drop(d, names, dx, dy), S.BLK_UNDO_MOVE, None)

    def resize_selected(self, dw: float, dh: float) -> None:
        """Make the one selected block or frame `dw` wider and `dh` higher (one undo step)."""
        if len(self.selected) != 1:
            return
        key = self.selected[0]
        box = self.box_of(key)
        if box is None:
            return
        new = Box(box.x, box.y, box.width + dw, box.height + dh)
        name = name_of(key)
        self.edit_requested.emit(
            lambda d: block_edit.resize(d, name, new), S.BLK_UNDO_RESIZE.format(name=name), None
        )

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            return
        pos = self.mapToScene(event.position().toPoint())
        key = self.key_at(pos)
        if key is None or kind_of(key) == "subsystem" and self._in_frame_ground(key, pos):
            if self.editable:
                self.add_requested.emit(pos.x(), pos.y())
        else:
            self.select([key])
            self.name_requested.emit(key)
        event.accept()

    def _in_frame_ground(self, key: str, pos: QPointF) -> bool:
        """True when `pos` is inside the frame `key`, below the line of its name."""
        box = self.box_of(key)
        return box is not None and pos.y() > box.y + FRAME_HEAD

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape:
            if self._mode is not None:
                self._clear_drag()
            elif self.link_mode:
                self.set_link_mode(False)
            else:
                self.select([])
            event.accept()
            return
        super().keyPressEvent(event)

    def contextMenuEvent(self, event: QContextMenuEvent) -> None:
        pos = self.mapToScene(event.pos())
        key = self.key_at(pos)
        if key is not None and key not in self.selected:
            self.select([key])
        actions = self.item_actions if key is not None else self.ground_actions
        if key is not None and kind_of(key) == "subsystem":
            actions = [*actions, *self.frame_actions]
        if not actions:
            return
        menu = QMenu(self)
        for act in actions:
            menu.addAction(act)
        menu.popup(event.globalPos())


Edit = Callable[[Diagram], Diagram]
