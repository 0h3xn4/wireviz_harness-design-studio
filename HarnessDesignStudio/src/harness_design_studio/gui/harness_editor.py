# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The harness editor: a drawing of one harness, pin by pin (design of 5.4.0, part D1; D-278).

The owner's words of 2026-12-07: "the tool should have a dedicated harness creation feature, where
the user can basically create a diagram of the pin to pin connections, dragging each pin from one
connector to another and defining all its parameters".

- Each connector of the harness is a block: a header (its name, and the device connector it plugs
  into, or "not plugged in") and one row per pin (the pin and its signal), with a pin dot on both
  sides of the block.
- Press on a pin dot, drag, and let go on a pin dot of another connector (or of the same one): the
  wire is made in one undo step (`wires.plan_add_wire`). The pins it can go to light up while you
  drag; letting go anywhere else makes nothing; Esc stops.
- Click a wire (Shift for more, or drag a box): the panel on the right edits every field of the
  selected wires at once (`wire_editor.WireEditor`).
- Blocks can be dragged anywhere. Where a block is goes into `diagram/marks.json` as an offset mark
  `hpos:<connector ID>` from where the editor puts it: like every mark it is outside the model hash
  and never in an output file, and a tool that does not know the kind keeps it. No format change.

    editor = HarnessEditor(ctl, theme)
    editor.show_harness("H01")
"""

from collections.abc import Callable, Sequence

from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtGui import QBrush, QKeyEvent, QPainterPath, QPainterPathStroker, QPen
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFormLayout,
    QGraphicsEllipseItem,
    QGraphicsItem,
    QGraphicsLineItem,
    QGraphicsPathItem,
    QGraphicsRectItem,
    QGraphicsScene,
    QGraphicsSceneMouseEvent,
    QGraphicsSimpleTextItem,
    QGraphicsView,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from harness_design_studio.core import own_design, wires
from harness_design_studio.core.manual_harness import plan_add_loose_end
from harness_design_studio.core.model import Connector, Harness, Project, Wire
from harness_design_studio.gui import strings
from harness_design_studio.gui.controller import EditorController
from harness_design_studio.gui.devices_dialogs import _field, _PlannerDialog
from harness_design_studio.gui.theme import ThemeManager
from harness_design_studio.gui.wire_editor import WireEditor

MARK_KIND = "hpos"  # the offset of a connector block from where the editor puts it
BLOCK_W = 180.0
HEADER_H = 40.0
ROW_H = 20.0
GAP_X = 140.0  # between two columns of blocks: room for the wires
DOT_R = 5.0
MIN_FIT, MAX_FIT = 0.85, 1.5  # Fit keeps the pin names readable


def mark_id(connector_id: str) -> str:
    return f"{MARK_KIND}:{connector_id}"


def home_position(index: int) -> QPointF:
    """Where the editor puts the block of the `index`-th connector: side by side, left to right."""
    return QPointF(index * (BLOCK_W + GAP_X), 0.0)


class PinDot(QGraphicsEllipseItem):
    """The dot of one pin on one side of its block: where a wire starts and ends."""

    def __init__(self, block: ConnectorBlock, pin_id: str, side: int, y: float) -> None:
        x = 0.0 if side < 0 else BLOCK_W
        super().__init__(x - DOT_R, y - DOT_R, 2 * DOT_R, 2 * DOT_R, block)
        self.block, self.pin_id, self.side = block, pin_id, side
        self.setAcceptHoverEvents(True)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setToolTip(strings.HE_DOT_TIP.format(pin=pin_id))
        self.lit(False)

    @property
    def connector_id(self) -> str:
        return self.block.connector_id

    def centre(self) -> QPointF:
        return self.mapToScene(self.rect().center())

    def lit(self, on: bool) -> None:
        theme = self.block.theme
        self.setBrush(QBrush(theme.color("accent" if on else "bg.surface")))
        self.setPen(QPen(theme.color("accent" if on else "border.control"), 1.5))


class ConnectorBlock(QGraphicsRectItem):
    """One connector: a header and one row per pin, with a dot on both sides of each row."""

    def __init__(self, theme: ThemeManager, c: Connector, plugs_into: str, home: QPointF) -> None:
        rows = max(1, len(c.pins))
        super().__init__(0, 0, BLOCK_W, HEADER_H + rows * ROW_H)
        self.theme, self.connector_id, self.home = theme, c.id, home
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsMovable, True)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges, True)
        self.setBrush(QBrush(theme.color("bg.surface")))
        self.setPen(QPen(theme.color("border.strong"), 1.2))
        self.setToolTip(strings.HE_BLOCK_TIP)
        title = QGraphicsSimpleTextItem(c.name, self)
        title.setFont(theme.font("base", bold=True))
        title.setBrush(QBrush(theme.color("text.primary")))
        title.setPos(10, 4)
        sub = QGraphicsSimpleTextItem(plugs_into, self)
        sub.setBrush(QBrush(theme.color("text.muted")))
        sub.setPos(10, 21)
        line = QGraphicsLineItem(0, HEADER_H, BLOCK_W, HEADER_H, self)
        line.setPen(QPen(theme.color("border.subtle"), 1))
        self.dots: dict[tuple[str, int], PinDot] = {}
        for i, pin in enumerate(c.pins):
            y = HEADER_H + i * ROW_H + ROW_H / 2
            label = QGraphicsSimpleTextItem(pin.id, self)
            label.setBrush(QBrush(theme.color("text.primary")))
            label.setPos(12, y - 8)
            if pin.signal:
                sig = QGraphicsSimpleTextItem(pin.signal, self)
                sig.setBrush(QBrush(theme.color("text.secondary")))
                sig.setPos(BLOCK_W - 12 - sig.boundingRect().width(), y - 8)
            for side in (-1, 1):
                self.dots[(pin.id, side)] = PinDot(self, pin.id, side, y)
        self.setPos(home)

    def itemChange(self, change: QGraphicsItem.GraphicsItemChange, value: object) -> object:
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionHasChanged:
            scene = self.scene()
            if isinstance(scene, HarnessScene):
                scene.route_wires()
        return super().itemChange(change, value)

    def mouseReleaseEvent(self, event: QGraphicsSceneMouseEvent) -> None:
        super().mouseReleaseEvent(event)
        scene = self.scene()
        if isinstance(scene, HarnessScene) and self.pos() != scene.placed.get(self.connector_id):
            off = self.pos() - self.home
            scene.blockMoved.emit(self.connector_id, off.x(), off.y())


class WireItem(QGraphicsPathItem):
    """One wire, drawn from the facing sides of its two blocks."""

    def __init__(self, theme: ThemeManager, w: Wire) -> None:
        super().__init__()
        self.theme, self.wire_id, self.wire = theme, w.id, w
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable, True)
        self.setZValue(-1)  # under the blocks, so the dots stay easy to reach
        ends = f"{w.from_connector}.{w.from_pin} → {w.to_connector}.{w.to_pin}"
        self.setToolTip(f"{w.id}  {w.signal or ''}\n{ends}".replace("  \n", "\n"))
        self._style()

    def _style(self) -> None:
        colour = self.theme.color("accent" if self.isSelected() else "text.secondary")
        self.setPen(QPen(colour, 3.0 if self.isSelected() else 1.6))

    def itemChange(self, change: QGraphicsItem.GraphicsItemChange, value: object) -> object:
        if change == QGraphicsItem.GraphicsItemChange.ItemSelectedHasChanged:
            self._style()
        return super().itemChange(change, value)

    def shape(self) -> QPainterPath:  # an easy target: 10 px wide
        stroker = QPainterPathStroker()
        stroker.setWidth(10)
        return stroker.createStroke(self.path())


class HarnessScene(QGraphicsScene):
    """The blocks and wires of one harness, and the drag from pin to pin."""

    wireRequested = Signal(str, str, str, str)  # from connector, from pin, to connector, to pin
    blockMoved = Signal(str, float, float)  # connector ID, offset from its home

    def __init__(self, theme: ThemeManager) -> None:
        super().__init__()
        self.theme = theme
        self.blocks: dict[str, ConnectorBlock] = {}
        self.wire_items: dict[str, WireItem] = {}
        self.placed: dict[str, QPointF] = {}
        self._drag: tuple[PinDot, QGraphicsLineItem] | None = None
        self._lit: PinDot | None = None

    def build(self, project: Project, h: Harness | None) -> None:
        self.cancel_drag()
        self.clear()
        self.blocks, self.wire_items, self.placed = {}, {}, {}
        if h is None:
            return
        for i, c in enumerate(h.connectors):
            block = ConnectorBlock(self.theme, c, _plugs_into(project, c), home_position(i))
            mark = project.diagram_marks.get(mark_id(c.id))
            if mark is not None and mark.dx is not None and mark.dy is not None:
                block.setPos(block.home + QPointF(mark.dx, mark.dy))
            self.addItem(block)
            self.blocks[c.id] = block
            self.placed[c.id] = block.pos()
        for w in h.wires:
            item = WireItem(self.theme, w)
            self.addItem(item)
            self.wire_items[w.id] = item
        self.route_wires()

    def route_wires(self) -> None:
        for item in self.wire_items.values():
            w = item.wire
            a, b = self.blocks.get(w.from_connector), self.blocks.get(w.to_connector)
            if a is None or b is None:
                item.setPath(QPainterPath())
                continue
            if a is b:  # a loop on one block: out of its right side and back
                pa, pb = a.dots[(w.from_pin, 1)].centre(), b.dots[(w.to_pin, 1)].centre()
                bend = 60.0
                path = QPainterPath(pa)
                path.cubicTo(pa + QPointF(bend, 0), pb + QPointF(bend, 0), pb)
            else:
                right = b.pos().x() >= a.pos().x()
                da = a.dots.get((w.from_pin, 1 if right else -1))
                db = b.dots.get((w.to_pin, -1 if right else 1))
                if da is None or db is None:
                    item.setPath(QPainterPath())
                    continue
                pa, pb = da.centre(), db.centre()
                bend = max(40.0, abs(pb.x() - pa.x()) / 2)
                sign = 1.0 if right else -1.0
                path = QPainterPath(pa)
                path.cubicTo(pa + QPointF(sign * bend, 0), pb - QPointF(sign * bend, 0), pb)
            item.setPath(path)

    # ---- the drag from pin to pin ------------------------------------------------------------
    def _dot_at(self, pos: QPointF) -> PinDot | None:
        for item in self.items(pos):
            if isinstance(item, PinDot):
                return item
        return None

    def start_drag(self, dot: PinDot) -> None:
        line = QGraphicsLineItem()
        line.setPen(QPen(self.theme.color("accent"), 2, Qt.PenStyle.DashLine))
        start = dot.centre()
        line.setLine(start.x(), start.y(), start.x(), start.y())
        self.addItem(line)
        self._drag = (dot, line)
        dot.lit(True)

    def cancel_drag(self) -> None:
        if self._drag is not None:
            dot, line = self._drag
            if line.scene() is self:
                self.removeItem(line)
            if dot.scene() is self:
                dot.lit(False)
        if self._lit is not None and self._lit.scene() is self:
            self._lit.lit(False)
        self._drag, self._lit = None, None

    def finish_drag(self, pos: QPointF) -> bool:
        """Let go at `pos`: a wire is asked for when a pin dot is there. True: one was."""
        if self._drag is None:
            return False
        start = self._drag[0]
        end = self._dot_at(pos)
        self.cancel_drag()
        if end is None or (end.connector_id, end.pin_id) == (start.connector_id, start.pin_id):
            return False
        self.wireRequested.emit(start.connector_id, start.pin_id, end.connector_id, end.pin_id)
        return True

    def mousePressEvent(self, event: QGraphicsSceneMouseEvent) -> None:
        dot = self._dot_at(event.scenePos())
        if dot is not None and event.button() == Qt.MouseButton.LeftButton:
            self.start_drag(dot)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QGraphicsSceneMouseEvent) -> None:
        if self._drag is None:
            super().mouseMoveEvent(event)
            return
        start, line = self._drag
        a, b = start.centre(), event.scenePos()
        line.setLine(a.x(), a.y(), b.x(), b.y())
        under = self._dot_at(b)
        if under is not self._lit:
            if self._lit is not None and self._lit is not start:
                self._lit.lit(False)
            self._lit = under
            if under is not None:
                under.lit(True)
        event.accept()

    def mouseReleaseEvent(self, event: QGraphicsSceneMouseEvent) -> None:
        if self._drag is not None:
            self.finish_drag(event.scenePos())
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape and self._drag is not None:
            self.cancel_drag()
            event.accept()
            return
        super().keyPressEvent(event)

    def selected_wires(self) -> list[str]:
        return sorted(i.wire_id for i in self.selectedItems() if isinstance(i, WireItem))


def _plugs_into(project: Project, c: Connector) -> str:
    """The second line of a block's header."""
    if c.mates_with:
        mate = project.connectors.get(c.mates_with)
        unit = project.units.get(mate.unit_id) if mate is not None and mate.unit_id else None
        if mate is not None:
            where = f"{unit.name} {mate.name}" if unit is not None else mate.name
            return strings.HE_PLUGS_INTO.format(where)
    return strings.HE_NOT_PLUGGED


class HarnessConnectorDialog(_PlannerDialog):
    """A connector for the harness: its name and its pins as typed (`own_design.parse_pins`)."""

    quiet_at_open = True

    def __init__(self, parent: QWidget | None, theme: ThemeManager, project: Project, hid: str) -> None:  # fmt: skip
        super().__init__(parent, theme, strings.HE_ADD_CONNECTOR, "harness-editor-add-connector")
        self.project, self.hid = project, hid
        form = QFormLayout()
        h = project.harnesses[hid]
        k = len(h.connectors) + 1
        while any(c.name.casefold() == f"p{k}" for c in h.connectors):
            k += 1
        self.name = _field(QLineEdit(f"P{k}"), strings.OWN_CONNECTOR, strings.OWN_CONNECTOR_TIP)
        self.name.setObjectName("harness-editor-connector-name")
        self.pins = _field(
            QLineEdit(), strings.OWN_PINS, strings.OWN_PINS_TIP, strings.OWN_PINS_HINT
        )
        self.pins.setObjectName("harness-editor-connector-pins")
        form.addRow(strings.OWN_CONNECTOR, self.name)
        form.addRow(strings.OWN_PINS, self.pins)
        self.lay.addLayout(form)
        for w in (self.name, self.pins):
            w.textChanged.connect(self.revalidate)
        self.setMinimumWidth(420)
        self._finish(strings.HE_ADD_CONNECTOR_OK)
        self.pins.setFocus()

    def plan(self) -> list:  # type: ignore[type-arg]
        rows, _notes = own_design.parse_pins(self.pins.text())
        ops, _cid = plan_add_loose_end(
            self.project,
            self.hid,
            pin_ids=[r.id for r in rows],
            signals={r.id: r.signal for r in rows if r.signal},
            name=self.name.text().strip() or None,
        )
        return ops

    def check(self) -> str | None:
        self.plan()
        return None


class PasteWiresDialog(_PlannerDialog):
    """Many wires at once: one line per wire, `P1.3 P2.5 signal`, typed or pasted from a
    spreadsheet (`own_design.plan_wire_list`). OK stays off while a line cannot be a wire."""

    quiet_at_open = True

    def __init__(self, parent: QWidget | None, theme: ThemeManager, project: Project, hid: str) -> None:  # fmt: skip
        super().__init__(parent, theme, strings.HE_PASTE_TITLE, "harness-editor-paste-wires")
        self.project, self.hid = project, hid
        intro = QLabel(strings.HE_PASTE_INTRO)
        intro.setWordWrap(True)
        self.lay.addWidget(intro)
        self.text = QPlainTextEdit()
        self.text.setObjectName("harness-editor-paste-text")
        self.text.setAccessibleName(strings.HE_PASTE_TITLE)
        self.text.setPlaceholderText(strings.HE_PASTE_PLACEHOLDER)
        self.text.textChanged.connect(self.revalidate)
        self.lay.addWidget(self.text)
        self.setMinimumSize(480, 360)
        self._finish(strings.HE_PASTE_OK)
        self.text.setFocus()

    def plan(self) -> list:  # type: ignore[type-arg]
        ops, _problems = own_design.plan_wire_list(self.project, self.hid, self.text.toPlainText())
        return ops

    def check(self) -> str | None:
        ends, problems = own_design.parse_wire_list(self.project, self.hid, self.text.toPlainText())
        if self.ok is not None:
            self.ok.setText(
                strings.HE_PASTE_OK_N.format(len(ends)) if ends else strings.HE_PASTE_OK
            )
        if problems:
            more = len(problems) - 3
            tail = [strings.HE_PASTE_MORE.format(more)] if more > 0 else []
            return "\n".join(problems[:3] + tail)
        return None if ends else strings.HE_PASTE_NEED


class HarnessEditor(QWidget):
    """The harness editor tab: a harness picker and tools, the drawing, and the wire panel."""

    def __init__(self, ctl: EditorController, theme: ThemeManager) -> None:
        super().__init__()
        self.ctl, self.theme = ctl, theme
        self.setObjectName("harness-editor")
        self._hid: str | None = None
        self.run_dialog: Callable[[QDialog], bool] = lambda dlg: bool(dlg.exec())
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        bar = QHBoxLayout()
        self.picker = QComboBox()
        self.picker.setObjectName("harness-editor-picker")
        self.picker.setAccessibleName(strings.HE_PICKER)
        self.picker.setToolTip(strings.HE_PICKER_TIP)
        self.picker.setMinimumWidth(220)
        self.picker.currentIndexChanged.connect(self._picked)
        self.add_btn = QPushButton(strings.HE_ADD_CONNECTOR)
        self.add_btn.setObjectName("harness-editor-add-connector")
        self.add_btn.setToolTip(strings.HE_ADD_CONNECTOR_TIP)
        self.add_btn.clicked.connect(lambda _c=False: self.add_connector_flow())
        self.paste_btn = QPushButton(strings.HE_PASTE)
        self.paste_btn.setObjectName("harness-editor-paste")
        self.paste_btn.setToolTip(strings.HE_PASTE_TIP)
        self.paste_btn.clicked.connect(lambda _c=False: self.paste_wires_flow())
        self.fit_btn = QPushButton(strings.FIT)
        self.fit_btn.setObjectName("harness-editor-fit")
        self.fit_btn.clicked.connect(lambda _c=False: self.fit())
        self.hint = QLabel(strings.HE_HINT)
        self.hint.setObjectName("harness-editor-hint")
        self.hint.setProperty("muted", True)
        bar.addWidget(self.picker)
        bar.addWidget(self.add_btn)
        bar.addWidget(self.paste_btn)
        bar.addWidget(self.hint, 1)
        bar.addWidget(self.fit_btn)
        root.addLayout(bar)
        self.scene = HarnessScene(theme)
        self.scene.wireRequested.connect(self.add_wire)
        self.scene.blockMoved.connect(self._moved)
        self.scene.selectionChanged.connect(self._selection)
        self.view = QGraphicsView(self.scene)
        self.view.setObjectName("harness-editor-view")
        self.view.setRenderHints(self.view.renderHints())
        self.view.setDragMode(QGraphicsView.DragMode.RubberBandDrag)
        self.view.setBackgroundBrush(QBrush(theme.color("bg.canvas")))
        self.empty = QLabel(strings.HE_EMPTY)
        self.empty.setObjectName("harness-editor-empty")
        self.empty.setWordWrap(True)
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setProperty("muted", True)
        self.wire_editor = WireEditor(ctl, theme)
        split = QSplitter()
        left = QWidget()
        lv = QVBoxLayout(left)
        lv.setContentsMargins(0, 0, 0, 0)
        lv.addWidget(self.view, 1)
        lv.addWidget(self.empty, 1)
        panel = QScrollArea()  # the wire form is long: it scrolls, it is never squeezed
        panel.setObjectName("harness-editor-panel")
        panel.setWidgetResizable(True)
        panel.setWidget(self.wire_editor)
        panel.setMinimumWidth(300)
        split.addWidget(left)
        split.addWidget(panel)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 1)
        split.setSizes([800, 320])
        root.addWidget(split, 1)
        ctl.changed.connect(lambda _d: self.refresh())
        self.refresh()

    # ---- what is shown ----------------------------------------------------------------------
    def harness_id(self) -> str | None:
        return self._hid

    def show_harness(self, harness_id: str | None) -> None:
        self._hid = harness_id
        self.refresh()

    def refresh(self) -> None:
        p = self.ctl.project
        if self._hid not in p.harnesses:
            self._hid = min(p.harnesses) if p.harnesses else None
        self.picker.blockSignals(True)
        self.picker.clear()
        for hid in sorted(p.harnesses):
            self.picker.addItem(f"{hid}  {p.harnesses[hid].name}", hid)
        if self._hid is not None:
            self.picker.setCurrentIndex(self.picker.findData(self._hid))
        self.picker.blockSignals(False)
        h = p.harnesses.get(self._hid) if self._hid else None
        selected = self.scene.selected_wires()
        self.scene.build(p, h)
        for wid in selected:
            if wid in self.scene.wire_items:
                self.scene.wire_items[wid].setSelected(True)
        has = h is not None
        self.view.setVisible(has)
        self.empty.setVisible(not has)
        self.picker.setEnabled(has)
        released = h is not None and h.status == "released"
        self.add_btn.setEnabled(has and not released and not self.ctl.read_only)
        self.paste_btn.setEnabled(self.add_btn.isEnabled())
        self.wire_editor.set_harness(self._hid)
        self.wire_editor.show_wires(self.scene.selected_wires())

    def fit(self) -> None:
        """Show the whole harness, but never smaller than can be read (it scrolls instead)."""
        rect = self.scene.itemsBoundingRect()
        if rect.isEmpty():
            return
        self.view.fitInView(rect.adjusted(-40, -40, 40, 40), Qt.AspectRatioMode.KeepAspectRatio)
        scale = self.view.transform().m11()
        if not MIN_FIT <= scale <= MAX_FIT:
            self.view.resetTransform()
            k = min(max(scale, MIN_FIT), MAX_FIT)
            self.view.scale(k, k)
            self.view.centerOn(rect.topLeft() + QPointF(rect.width() / 2, rect.height() / 2))

    # ---- edits ------------------------------------------------------------------------------
    def _picked(self, _i: int) -> None:
        hid = self.picker.currentData()
        if hid and hid != self._hid:
            self.show_harness(str(hid))
            self.fit()

    def add_wire(self, a_conn: str, a_pin: str, b_conn: str, b_pin: str) -> bool:
        """A wire from pin to pin of the shown harness, as one undo step."""
        hid = self._hid
        if hid is None:
            return False
        return self.ctl.attempt(
            strings.HE_STEP_WIRE.format(a=f"{a_conn}.{a_pin}", b=f"{b_conn}.{b_pin}"),
            lambda: wires.plan_add_wire(self.ctl.project, hid, a_conn, a_pin, b_conn, b_pin),
        )

    def paste_wires_flow(self) -> None:
        if self._hid is None:
            return
        dlg = PasteWiresDialog(self, self.theme, self.ctl.project, self._hid)
        if not self.run_dialog(dlg):
            return
        self.ctl.attempt(strings.HE_STEP_PASTE.format(self._hid), dlg.plan)

    def add_connector_flow(self) -> None:
        if self._hid is None:
            return
        dlg = HarnessConnectorDialog(self, self.theme, self.ctl.project, self._hid)
        if not self.run_dialog(dlg):
            return
        self.ctl.attempt(strings.HE_STEP_CONNECTOR.format(self._hid), dlg.plan)

    def _moved(self, connector_id: str, dx: float, dy: float) -> None:
        self.ctl.move_mark(mark_id(connector_id), dx, dy)

    def _selection(self) -> None:
        self.wire_editor.show_wires(self.scene.selected_wires())

    def select_wires(self, wire_ids: Sequence[str]) -> None:
        for wid, item in self.scene.wire_items.items():
            item.setSelected(wid in wire_ids)


__all__ = [
    "MARK_KIND",
    "HarnessConnectorDialog",
    "ConnectorBlock",
    "HarnessEditor",
    "HarnessScene",
    "PinDot",
    "WireItem",
    "home_position",
    "mark_id",
]
