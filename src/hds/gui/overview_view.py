# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The connection overview on the Harness tab (roadmap R102): View > Connection overview shows
it in place of the wire canvas, and the same entry shows the canvas again.

The picture comes from `hds.overview` (the second exception of CLAUDE.md rule 1), read through
the adapter from the document in the editor (the unsaved edits too): one box per connector with
its connector label (R100) and the item number of *used Connectors*, the joints and splices as
circles, the wires between the same two ends grouped by role class into one line `7 x power`
with its signals under it, labelled beside each box it reaches, coloured by class (theme tokens
`class.*`: power red, return black (the ink in the dark theme), signal green, shield grey,
unknown grey and dashed; the label names the class, so colour is never the only cue).

- Click a line (or its label): its wires are selected in the store, so the Wires tab and the
  canvas show them selected. Click a box or a joint: the connector is selected, and the Inspector
  shows it with its pin face (R101). Ctrl+click adds to the selection.
- Hover a line: the tooltip lists its wires and their ends.
- Ctrl+wheel zooms; View > Zoom in, Zoom out and Fit to window act on it while it shows.

It only reads the document: the file never changes. While it is hidden it notes a change and
draws again when it shows."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPainterPathStroker,
    QPen,
    QShowEvent,
    QWheelEvent,
)
from PySide6.QtWidgets import (
    QGraphicsEllipseItem,
    QGraphicsItem,
    QGraphicsPathItem,
    QGraphicsRectItem,
    QGraphicsScene,
    QGraphicsSimpleTextItem,
    QGraphicsView,
    QWidget,
)

from hds.gui import strings as S
from hds.gui.commands import DocStore, cable_id, conn_id, wire_id
from hds.gui.theme import current_theme
from hds.overview import (
    ID_SIZE,
    ITEM_R,
    ITEM_SIZE,
    JOINT_HEAD,
    LABEL_SIZE,
    LINE_SIZE,
    SUB_GAP,
    SUB_SIZE,
    UNKNOWN,
    Layout,
    Overview,
    WireGroup,
    layout,
    overview,
)

KEY = 0  # the data slot of an item: "group:<n>" or "node:<id>"
ZOOM_STEP = 1.25
ZOOM_RANGE = (0.1, 4.0)
LINE_WIDTH = 2.5
SELECTED_WIDTH = 5.0
HIT_WIDTH = 12.0  # a click this close to a line hits it


def selection_ids(group: WireGroup) -> list[str]:
    """The store selection of the wires of a line: `wire:W1:2`, or `cable:W1` for a shield."""
    out = []
    for wid in group.wires:
        cable, _, wire = wid.rpartition(":")
        out.append(
            cable_id(cable) if wire == "s" or not wire.isdigit() else wire_id(cable, int(wire))
        )
    return out


class _LineItem(QGraphicsPathItem):
    """A grouped line: it is hit along its run, not in the area its corners enclose."""

    def shape(self) -> QPainterPath:
        stroker = QPainterPathStroker()
        stroker.setWidth(HIT_WIDTH)
        return stroker.createStroke(self.path())


class OverviewView(QGraphicsView):
    """The connection overview of the open harness. See the module text."""

    def __init__(
        self, store: DocStore, config_dir: object = None, parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self.store = store
        self.config_dir = config_dir if callable(config_dir) else (lambda: None)
        self.setObjectName("connection_overview")
        self.setAccessibleName(S.OVERVIEW_NAME)
        self.setScene(QGraphicsScene(self))
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.ov: Overview | None = None
        self.lay: Layout | None = None
        self.problem = ""  # why the harness cannot be read now ("" when it can)
        self.lines: dict[int, _LineItem] = {}
        self.boxes: dict[str, QGraphicsItem] = {}
        self._stale = True
        self._fitted = False
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(0)
        self._timer.timeout.connect(self.refresh)
        store.changed.connect(self._changed)
        store.selection_changed.connect(lambda _s: self.mark_selection())
        current_theme().changed.connect(self._redraw)

    # ---- reading ------------------------------------------------------------------------------
    def _changed(self) -> None:
        self._stale = True
        if self.isVisible():
            self._timer.start()

    def showEvent(self, event: QShowEvent) -> None:  # noqa: N802 (Qt name)
        super().showEvent(event)
        if self._stale:
            self.refresh()

    def refresh(self) -> None:
        """Read the harness of the editor again and draw its overview."""
        from hds.adapter import HarnessError
        from hds.config import ConfigError
        from hds.gui.dialogs import document_view
        from hds.meta import MetaError

        self._timer.stop()
        self._stale = False
        if self.store.is_empty:
            self.ov, self.lay, self.problem = None, None, ""
            self._redraw()
            return
        try:
            ov = overview(document_view(self.store, self.config_dir()))
        except (HarnessError, ConfigError, MetaError, OSError, ValueError) as exc:
            self.problem = str(exc)
            self._redraw()
            return
        self.problem = ""
        self.ov, self.lay = ov, layout(ov)
        self._redraw()
        if not self._fitted:
            self._fitted = True
            self.fit()

    # ---- drawing ------------------------------------------------------------------------------
    @staticmethod
    def colour_of(klass: str | None) -> QColor:
        """The colour of a role class in the current theme (`class.unknown` for none)."""
        return current_theme().color(f"class.{klass or UNKNOWN}")

    @staticmethod
    def _font(size: float, bold: bool = False) -> QFont:
        font = current_theme().font("base")
        font.setPixelSize(max(round(size), 1))
        font.setBold(bold)
        return font

    def _text(
        self, text: str, size: float, colour: QColor, x: float, y: float, bold: bool = False,
        centre: bool = False,
    ) -> QGraphicsSimpleTextItem:  # fmt: skip
        item = QGraphicsSimpleTextItem(text)
        item.setFont(self._font(size, bold))
        item.setBrush(QBrush(colour))
        rect = item.boundingRect()
        item.setPos(x - (rect.width() / 2 if centre else 0.0), y - rect.height() / 2)
        self.scene().addItem(item)
        return item

    def _redraw(self) -> None:
        scene = self.scene()
        scene.clear()
        self.lines, self.boxes = {}, {}
        theme = current_theme()
        self.setBackgroundBrush(theme.color("bg.canvas"))
        if self.problem:
            self._text(S.OVERVIEW_PROBLEM.format(error=self.problem), LABEL_SIZE,
                       theme.color("status.critical"), 0.0, 0.0)  # fmt: skip
            return
        if self.lay is None or self.ov is None:
            return
        if not self.ov.groups and not self.ov.nodes:
            self._text(S.OVERVIEW_EMPTY, LABEL_SIZE, theme.color("text.muted"), 0.0, 0.0)
            return
        self._draw_lines()
        self._draw_nodes()
        self._draw_labels()
        if self.ov.open_wires:
            wires = ", ".join(self.ov.open_wires)
            note = S.OVERVIEW_OPEN.format(n=len(self.ov.open_wires), wires=wires)
            self._text(note, LINE_SIZE, theme.color("text.muted"), 24.0, self.lay.height)
        scene.setSceneRect(scene.itemsBoundingRect().adjusted(-24, -24, 24, 24))
        self.mark_selection()

    def _tip(self, group: WireGroup) -> str:
        return "\n".join((S.OVERVIEW_LINE_TIP.format(text=group.text), *group.details))

    def _draw_lines(self) -> None:
        assert self.lay is not None
        for k, r in enumerate(self.lay.routes):
            path = QPainterPath(QPointF(*r.points[0]))
            for pt in r.points[1:]:
                path.lineTo(QPointF(*pt))
            item = _LineItem(path)
            pen = QPen(self.colour_of(r.group.klass), LINE_WIDTH)
            pen.setCapStyle(Qt.PenCapStyle.FlatCap)
            if r.group.klass == UNKNOWN:
                pen.setStyle(Qt.PenStyle.DashLine)
            item.setPen(pen)
            item.setData(KEY, f"group:{k}")
            item.setToolTip(self._tip(r.group))
            item.setCursor(Qt.CursorShape.PointingHandCursor)
            self.scene().addItem(item)
            self.lines[k] = item

    def _draw_nodes(self) -> None:
        assert self.lay is not None
        theme = current_theme()
        ink, block = theme.color("canvas.ink"), theme.color("canvas.block")
        for p in self.lay.places:
            n = p.node
            key = f"node:{n.id}"
            if n.joint:
                r = (p.height - JOINT_HEAD) / 2
                cx, cy = p.x + p.width / 2, p.y + JOINT_HEAD + r
                circle = QGraphicsEllipseItem(QRectF(cx - r, cy - r, 2 * r, 2 * r))
                circle.setPen(QPen(ink, 2.0))
                circle.setBrush(QBrush(block))
                self.scene().addItem(circle)
                item: QGraphicsItem = circle
                name = self._text(n.id, LABEL_SIZE, ink, cx, p.y + 7.0, bold=True, centre=True)
                name.setData(KEY, key)
            else:
                rect = QGraphicsRectItem(QRectF(p.x, p.y, p.width, p.height))
                rect.setPen(QPen(theme.color("border.strong"), 1.5))
                rect.setBrush(QBrush(block))
                self.scene().addItem(rect)
                item = rect
                for text, size, y, bold in ((n.label, LABEL_SIZE, 14.0, False),
                                            (n.id, ID_SIZE, 33.0, True)):  # fmt: skip
                    t = self._text(text, size, ink, p.x + 10.0, p.y + y, bold)
                    t.setData(KEY, key)
                if n.item is not None:
                    cx, cy = p.x + p.width - 10.0 - ITEM_R, p.y + 33.0
                    badge = QGraphicsEllipseItem(
                        QRectF(cx - ITEM_R, cy - ITEM_R, 2 * ITEM_R, 2 * ITEM_R)
                    )
                    badge.setPen(QPen(ink, 1.2))
                    badge.setData(KEY, key)
                    self.scene().addItem(badge)
                    t = self._text(str(n.item), ITEM_SIZE, ink, cx, cy, True, True)
                    t.setData(KEY, key)
                    badge.setToolTip(S.OVERVIEW_ITEM_TIP.format(n=n.item))
            item.setData(KEY, key)
            item.setToolTip(S.OVERVIEW_NODE_TIP.format(cid=n.id, label=n.label or n.id))
            item.setCursor(Qt.CursorShape.PointingHandCursor)
            self.boxes[n.id] = item

    def _draw_labels(self) -> None:
        assert self.lay is not None
        theme = current_theme()
        for k, r in enumerate(self.lay.routes):
            for x, y in r.labels:  # beside each box the line reaches (both ends of a line)
                t = self._text(r.group.text, LINE_SIZE, theme.color("text.primary"), x, y,
                               bold=True)  # fmt: skip
                sub = self._text(r.group.sub, SUB_SIZE, theme.color("text.muted"), x,
                                 y + SUB_GAP)  # fmt: skip
                for item in (t, sub):
                    rect = item.sceneBoundingRect().adjusted(-3, -1, 3, 1)
                    back = QGraphicsRectItem(rect)
                    back.setPen(QPen(Qt.PenStyle.NoPen))
                    back.setBrush(QBrush(theme.color("bg.canvas")))
                    item.setZValue(3.0)  # over the lines, also over a selected line
                    back.setZValue(2.5)
                    self.scene().addItem(back)
                    for one in (item, back):
                        one.setData(KEY, f"group:{k}")
                        one.setToolTip(self._tip(r.group))
                        one.setCursor(Qt.CursorShape.PointingHandCursor)

    def mark_selection(self) -> None:
        """Lines whose wires are all selected, and selected connectors, are marked."""
        if self.lay is None:
            return
        theme = current_theme()
        chosen = set(self.store.selection)
        for k, item in self.lines.items():
            ids = selection_ids(self.lay.routes[k].group)
            on = bool(ids) and set(ids) <= chosen
            pen = item.pen()
            pen.setWidthF(SELECTED_WIDTH if on else LINE_WIDTH)
            item.setPen(pen)
            item.setZValue(1.0 if on else 0.0)
        for cid, box in self.boxes.items():
            on = conn_id(cid) in chosen
            if isinstance(box, (QGraphicsRectItem, QGraphicsEllipseItem)):
                ink = theme.color("accent") if on else (
                    theme.color("canvas.ink") if isinstance(box, QGraphicsEllipseItem)
                    else theme.color("border.strong"))  # fmt: skip
                box.setPen(
                    QPen(
                        ink, 3.0 if on else (2.0 if isinstance(box, QGraphicsEllipseItem) else 1.5)
                    )
                )

    # ---- clicks, zoom -------------------------------------------------------------------------
    def key_at(self, pos: QPointF) -> str | None:
        """The key of the line or node under the scene point `pos`, or None."""
        for item in self.scene().items(pos):
            key = item.data(KEY)
            if isinstance(key, str):
                return key
        return None

    def choose(self, key: str, add: bool = False) -> list[str]:
        """Select what `key` names (`group:<n>`: its wires; `node:<id>`: the connector).
        Returns the new selection."""
        kind, _, name = key.partition(":")
        if kind == "group" and self.lay is not None:
            items = selection_ids(self.lay.routes[int(name)].group)
        else:
            items = [conn_id(name)]
        if add:
            items = list(dict.fromkeys([*self.store.selection, *items]))
        self.store.select(items)
        return list(self.store.selection)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802 (Qt name)
        if event.button() == Qt.MouseButton.LeftButton:
            key = self.key_at(self.mapToScene(event.position().toPoint()))
            if key is not None:
                self.choose(key, bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier))
                event.accept()
                return
        super().mousePressEvent(event)

    def wheelEvent(self, event: QWheelEvent) -> None:  # noqa: N802 (Qt name)
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self._zoom_by(1.15 ** (event.angleDelta().y() / 120))
            event.accept()
            return
        super().wheelEvent(event)

    def _zoom_by(self, factor: float) -> None:
        scale = self.transform().m11() * factor
        if ZOOM_RANGE[0] <= scale <= ZOOM_RANGE[1]:
            self.scale(factor, factor)

    def zoom_in(self) -> None:
        self._zoom_by(ZOOM_STEP)

    def zoom_out(self) -> None:
        self._zoom_by(1 / ZOOM_STEP)

    def fit(self) -> None:
        """Show the whole overview (at most twice its size)."""
        rect = self.scene().itemsBoundingRect()
        if rect.isEmpty():
            self.resetTransform()
            return
        self.fitInView(rect.adjusted(-24, -24, 24, 24), Qt.AspectRatioMode.KeepAspectRatio)
        if self.transform().m11() > 2.0:
            self.resetTransform()
            self.scale(2.0, 2.0)
