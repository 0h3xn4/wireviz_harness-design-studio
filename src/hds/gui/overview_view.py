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
unknown indigo (violet in the dark theme) and dashed; the label names the class, so colour is
never the only cue).

- Click a line (or its label): its wires are selected in the store, so the Wires tab and the
  canvas show them selected. Click a box or a joint: the connector is selected, and the Inspector
  shows it with its pin face (R101). Ctrl+click adds to the selection.
- Hover a line: the tooltip lists its first TIP_WIRES wires and their ends, then how many more
  (VIS4-16: a group of 45 wires gave a tooltip taller than the screen; the Wires tab lists all).
- Keyboard (A11Y-06): Tab, Shift+Tab and the arrow keys walk the boxes and lines in reading
  order (each box, then the lines that leave it to the right), with a dashed focus ring;
  Tab after the last one (Shift+Tab before the first) leaves the view. Enter selects the
  current one, as a click does. The status bar and the accessible description name it
  ("power, 7 wires VBUS, J1 to J5"). The walk starts at the selected box (or the line of the
  selected wires), and the ring shows only once the keyboard is used (the first key shows it
  on the current one, the next keys walk on): not when the overview opens, not after a click
  (visual audit 5 VIS5-06: a ring on the first box beside the selection on another one read as
  a second selection). The ring of a line goes round the line and its labels and stops at the
  boxes and joints (VIS5-07: it struck through the signal names).
- Ctrl+wheel zooms; View > Zoom in, Zoom out and Fit to window act on it while it shows.

It only reads the document: the file never changes. While it is hidden it notes a change and
draws again when it shows."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFocusEvent,
    QFont,
    QKeyEvent,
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
from hds.gui.commands import DocStore, cable_id, conn_id, split_id, wire_id
from hds.gui.theme import current_theme
from hds.overview import (
    CLASS_WORDS,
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
    item_note,
    layout,
    overview,
)

KEY = 0  # the data slot of an item: "group:<n>" or "node:<id>"
ZOOM_STEP = 1.25
ZOOM_RANGE = (0.1, 4.0)
LINE_WIDTH = 2.5
SELECTED_WIDTH = 5.0
HIT_WIDTH = 12.0  # a click this close to a line hits it
NOTE_ROW = 22.0  # the lines under the picture, one under the other
TIP_WIRES = 12  # the wires that the tooltip of a line lists (VIS4-16)
FOCUS_PAD = 5.0  # the focus ring around a box, a joint or a line (A11Y-06)
LABEL_RING_PAD = 3.0  # the focus ring of a line around its label text (VIS5-07)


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
        self.current: str | None = None  # the box or line of the keyboard (A11Y-06)
        self.keyboard = False  # the keyboard is used: the focus ring shows (VIS5-06)
        self.focus_ring: QGraphicsPathItem | None = None
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleDescription(S.OVERVIEW_KEYS)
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
        self.lines, self.boxes, self.focus_ring = {}, {}, None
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
        notes = []
        if self.ov.open_wires:
            wires = ", ".join(self.ov.open_wires)
            notes.append(S.OVERVIEW_OPEN.format(n=len(self.ov.open_wires), wires=wires))
        items = item_note(self.ov)  # what the number in the circle counts (VIS6-04)
        if items is not None:
            notes.append(items)
        for k, note in enumerate(notes):
            y = self.lay.height + k * NOTE_ROW
            self._text(note, LINE_SIZE, theme.color("text.muted"), 24.0, y)
        scene.setSceneRect(scene.itemsBoundingRect().adjusted(-24, -24, 24, 24))
        self.mark_selection()
        self.focus_ring = None
        if self.current not in self.walk_order():
            self.current = None
        self._show_focus()

    def _tip(self, group: WireGroup) -> str:
        """The line, then its first TIP_WIRES wires and how many more (VIS4-16)."""
        shown = list(group.details[:TIP_WIRES])
        if len(group.details) > TIP_WIRES:
            shown.append(S.OVERVIEW_TIP_MORE.format(n=len(group.details) - TIP_WIRES))
        return "\n".join((S.OVERVIEW_LINE_TIP.format(text=group.text), *shown))

    def _draw_lines(self) -> None:
        assert self.lay is not None
        for k, r in enumerate(self.lay.routes):
            path = QPainterPath(QPointF(*r.points[0]))
            for pt in r.points[1:]:
                path.lineTo(QPointF(*pt))
            item = _LineItem(path)
            pen = QPen(self.colour_of(r.group.klass), LINE_WIDTH)
            pen.setCapStyle(Qt.PenCapStyle.FlatCap)
            pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)  # square corners, also when thick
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

    # ---- the keyboard (A11Y-06) ---------------------------------------------------------------
    def walk_order(self) -> list[str]:
        """The keys in reading order: each node (near end, joints, far end, top down), then the
        lines that leave it to the right, top down."""
        if self.lay is None or self.ov is None:
            return []
        leaving: dict[str, list[tuple[float, int]]] = {}
        for k, r in enumerate(self.lay.routes):
            leaving.setdefault(r.group.a, []).append((r.points[0][1], k))
        out = []
        for n in self.ov.nodes:
            out.append(f"node:{n.id}")
            out += [f"group:{k}" for _y, k in sorted(leaving.get(n.id, []))]
        return out

    def describe(self, key: str) -> str:
        """What `key` is, in words: "power, 7 wires VBUS, J1 to J5"; "J1, label, 3 lines"."""
        assert self.lay is not None and self.ov is not None
        kind, _, name = key.partition(":")
        if kind == "group":
            g = self.lay.routes[int(name)].group
            s = "" if g.count == 1 else "s"
            klass = CLASS_WORDS[g.klass]
            return S.OVERVIEW_FOCUS_LINE.format(
                klass=klass, count=g.count, s=s, signals=g.sub, a=g.a, b=g.b
            )
        n = self.ov.node(name)
        count = len(self.ov.groups_of(name))
        s = "" if count == 1 else "s"
        if n is not None and n.joint:
            return S.OVERVIEW_FOCUS_JOINT.format(cid=name, count=count, s=s)
        label = (n.label if n is not None else "") or name
        return S.OVERVIEW_FOCUS_NODE.format(cid=name, label=label, count=count, s=s)

    def set_current(self, key: str | None) -> None:
        """Put the focus ring on `key` (None: none), bring it into view and say it: the status
        line says it. The description of the view stays its keys; set to the same text as well,
        each box or line was read twice (A11Y2-04)."""
        order = self.walk_order()
        self.current = key if key in order else None
        self._show_focus()
        if self.current is None:
            return
        text = S.OVERVIEW_FOCUS_AT.format(
            what=self.describe(self.current), at=order.index(self.current) + 1, of=len(order)
        )
        self.store.message.emit(text)

    def selected_key(self) -> str | None:
        """The first box or line in reading order that holds the selection: a selected
        connector (or a pin of it), a line with a selected wire. None when nothing of the
        overview is selected (VIS5-06: the keyboard starts there)."""
        chosen = set(self.store.selection)
        if self.lay is None or not chosen:
            return None
        pins = {split_id(s)[1] for s in chosen if s.startswith("pin:")}
        for key in self.walk_order():
            kind, _, name = key.partition(":")
            if kind == "node":
                if conn_id(name) in chosen or name in pins:
                    return key
            elif chosen & set(selection_ids(self.lay.routes[int(name)].group)):
                return key
        return None

    def _focus_item(self, key: str) -> QGraphicsItem | None:
        kind, _, name = key.partition(":")
        return self.lines.get(int(name)) if kind == "group" else self.boxes.get(name)

    def _line_ring(self, key: str, line: _LineItem) -> QPainterPath:
        """The area that the focus ring of a line encloses: the run of the line and the text of
        each of its labels (the count line and the signal line), cut back at the boxes and the
        joints, so that the ring crosses neither its own signal names nor the joint nor a box
        (VIS5-07)."""
        stroker = QPainterPathStroker()
        stroker.setWidth(HIT_WIDTH + FOCUS_PAD)
        stroker.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
        stroker.setCapStyle(Qt.PenCapStyle.FlatCap)
        area = stroker.createStroke(line.path())
        for item in self.scene().items():
            if isinstance(item, QGraphicsSimpleTextItem) and item.data(KEY) == key:
                pad = LABEL_RING_PAD
                label = QPainterPath()
                label.addRect(item.sceneBoundingRect().adjusted(-pad, -pad, pad, pad))
                area = area.united(label)
        for node in self.boxes.values():
            shape = QPainterPath()
            if isinstance(node, QGraphicsEllipseItem):
                shape.addEllipse(node.sceneBoundingRect())
            else:
                shape.addRect(node.sceneBoundingRect())
            area = area.subtracted(shape)
        return area.simplified()

    def _show_focus(self) -> None:
        """The dashed focus ring around the current box or line, while the view has the focus
        and the keyboard is used (VIS5-06: not on opening, not after a click)."""
        if self.focus_ring is not None:
            self.scene().removeItem(self.focus_ring)
            self.focus_ring = None
        item = self._focus_item(self.current) if self.current is not None else None
        if item is None or not self.hasFocus() or not self.keyboard:
            return
        path = QPainterPath()
        if isinstance(item, _LineItem):
            assert self.current is not None
            path = self._line_ring(self.current, item)
        else:
            rect = item.sceneBoundingRect().adjusted(-FOCUS_PAD, -FOCUS_PAD, FOCUS_PAD, FOCUS_PAD)
            path.addRoundedRect(rect, FOCUS_PAD, FOCUS_PAD)
        ring = QGraphicsPathItem(path)
        pen = QPen(current_theme().color("focus"), 2.0)
        pen.setStyle(Qt.PenStyle.DashLine)
        pen.setCosmetic(True)
        ring.setPen(pen)
        ring.setZValue(4.0)  # over the labels
        self.scene().addItem(ring)
        self.focus_ring = ring
        self.ensureVisible(ring, 24, 24)

    def walk(self, back: bool = False) -> bool:
        """The next (`back`: the previous) box or line in reading order. False when there is
        none (the end of the order: Tab leaves the view)."""
        order = self.walk_order()
        if not order:
            return False
        if self.current not in order:
            self.set_current(order[-1] if back else order[0])
            return True
        at = order.index(self.current) + (-1 if back else 1)
        if not 0 <= at < len(order):
            return False
        self.set_current(order[at])
        return True

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802 (Qt name)
        key = event.key()
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and self.current is not None:
            self.keyboard = True
            self._show_focus()
            add = bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier)
            self.choose(self.current, add)
            event.accept()
            return
        if key in (Qt.Key.Key_Down, Qt.Key.Key_Right, Qt.Key.Key_Up, Qt.Key.Key_Left):
            if not self._reveal():
                self.walk(back=key in (Qt.Key.Key_Up, Qt.Key.Key_Left))  # stops at the ends
            event.accept()
            return
        super().keyPressEvent(event)

    def focusNextPrevChild(self, next: bool) -> bool:  # noqa: N802, A002 (Qt names)
        """Tab and Shift+Tab walk the boxes and lines; past the last (or before the first) one
        they leave the view, so the keyboard is never trapped here."""
        if self.hasFocus() and (self._reveal() or self.walk(back=not next)):
            return True
        return super().focusNextPrevChild(next)

    def _reveal(self) -> bool:
        """The first key after opening or a click: the ring shows on the current box or line
        (the selected one) and the key moves no further, so that the walk never skips it
        (VIS5-06). False when the ring showed already (the key walks on)."""
        if self.keyboard:
            return False
        self.keyboard = True
        if self.current not in self.walk_order():
            return False
        self.set_current(self.current)
        return True

    def focusInEvent(self, event: QFocusEvent) -> None:  # noqa: N802 (Qt name)
        """The walk starts at the selected box or line (else where it was, else at the first or,
        by Shift+Tab, the last one); the ring shows when the focus came by Tab (VIS5-06)."""
        super().focusInEvent(event)
        reason = event.reason()
        back = reason == Qt.FocusReason.BacktabFocusReason
        self.keyboard = back or reason == Qt.FocusReason.TabFocusReason
        picked = self.selected_key()
        if picked is not None:
            self.current = picked
        order = self.walk_order()
        if self.current is None and order and self.keyboard:
            self.current = order[-1] if back else order[0]
        if self.keyboard and self.current is not None:
            self.set_current(self.current)  # the ring, and the status bar says it
        else:
            self._show_focus()

    def focusOutEvent(self, event: QFocusEvent) -> None:  # noqa: N802 (Qt name)
        super().focusOutEvent(event)
        self._show_focus()  # the ring shows only while the view has the focus

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802 (Qt name)
        if event.button() == Qt.MouseButton.LeftButton:
            self.keyboard = False  # a click shows the selection, not the ring (VIS5-06)
            key = self.key_at(self.mapToScene(event.position().toPoint()))
            if key is not None:
                self.current = key  # the keys go on from the clicked box or line
                self.choose(key, bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier))
                self._show_focus()
                event.accept()
                return
            self._show_focus()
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
