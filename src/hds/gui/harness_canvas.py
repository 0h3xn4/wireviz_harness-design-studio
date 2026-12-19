# SPDX-License-Identifier: GPL-3.0-only
"""The Harness tab: an open canvas with one block per connector and the wires between pins.

- A block shows the connector name, its pins (pin name and signal) with a dot on each side, and
  a "+ pin" row (not on a splice). Drag a block to move it; the position goes to `meta.layout`
  (one undo step on release, for all the blocks that moved).
- Drag from a pin dot to another pin dot to make a wire (one undo step). While you drag, the
  pins you can drop on are green. Esc stops. A pin that has wires can get more (fan-out).
- `start_wire()` (menu Wire): click a pin, then click a second pin.
- Rubber band and Ctrl+click select; the selection is the store selection (`conn:J1`,
  `wire:W1:1`; a click on a pin dot selects `pin:J1:3`).
- Double-click a pin name to rename the pin, or the space after it to set the signal.
- Right-click a wire: it is selected, and a menu shows `wire_actions` (the main window gives
  "Split wire at a splice", "Group into one cable", "Group into a bundle" and "Ungroup cable").
- Right-click a block: it is selected, and a menu shows `block_actions` (the main window gives
  "Connect pins…" with that connector as From, "Copy" and "Cut"); `menu_cid` names the
  connector while the menu is open. A block that is not a `style: simple` splice also has the
  check item "Treat as solder joint" (`HarnessDoc.set_joint`, one undo step): all pins of the
  connector are then one node, for example an imported lap splice part.
- A solder joint (`HarnessDoc.add_solder_joint`) is a block with its pins IN1… and OUT (or
  OUT1, OUT2, … for several outputs), without the "+ pin" row. Its menu has "Add input", "Add
  output", "Remove input" and "Remove output" (`change_joint`, one undo step each); a pin with
  wires is not removed, and the message names its wires.
- `free_offset` finds a place where new blocks cover no block (Paste).
- `arrange()` (View > Arrange blocks, R104 TPL-20) puts the blocks in three columns, the near
  connectors left, the splices and joints in the middle, the far connectors right
  (`hds.gui.harness_arrange`), saved in `meta.layout` in one undo step. A harness with no
  stored place opens in those columns (not saved); a block dragged there saves the places of
  the blocks the canvas placed too. A wire between two blocks that a splice or joint stands
  between is led round it through the free space of its column (`_detour`): a wire drawn over
  a block reads as landing on its pins.
- Ctrl+wheel zooms, the middle button pans, `fit()` shows all.
- `set_filter()` (the Show box of the Harness tab) fades what one pin role, connector or cable
  does not use; the file does not change. `show_items()` scrolls to the items of a selection
  (Edit > Find, Show in the Check window).
- Below the zoom `DETAIL_SCALE` the pin rows are too small to read: the blocks show their title
  only. This keeps a harness of 20,000 wires fast to draw (REQ-PERF-01).

The canvas only reads the document; every change goes through `DocStore.apply`. After a change
`sync()` makes, changes or removes only the blocks and wires whose content changed, and moves and
routes again only what moved. The result is the same as a build from nothing (`rebuild()`);
tests/gui/test_canvas_sync.py compares the two."""

from __future__ import annotations

from collections.abc import Collection, Mapping
from typing import Any, NamedTuple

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
    QPainterPathStroker,
    QPaintEvent,
    QPen,
    QTransform,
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
    QLineEdit,
    QMenu,
    QStyle,
    QStyleOptionGraphicsItem,
    QWidget,
)

from hds.colours import COLOUR_HEX
from hds.config import (
    LABEL_DEFAULT,
    LABEL_OPEN_ROLES,
    connector_label_text,
    label_mpn,
    label_pattern_fields,
    not_connected_text,
)
from hds.gui import strings as S
from hds.gui.commands import (
    DocStore,
    apply_pigtail_colours,
    change_joint_pins,
    conn_id,
    pin_id,
    split_id,
    wire_id,
)
from hds.gui.harness_arrange import arrange
from hds.gui.lookup import FilterOption, filter_items
from hds.gui.theme import current_theme
from hds.gui.theme.tokens import RADIUS_CONTROL
from hds.meta import Point
from hds.yaml_writer import JOINT_MIN_PINS, HarnessDoc

ROW = 20.0  # height of one pin row
HEAD = 26.0  # height of the block title
DOT = 5.0  # radius of a pin dot
LABEL_WIDTH = 320.0  # a block grows up to this width for its label; a longer one is shortened
GAP = 90.0  # space between blocks placed by the canvas
STUB = 40.0  # length of a wire with one end only
DETOUR = 24.0  # the space between a wire led round a splice or joint and its block
CLEAR = 10.0  # a wire nearer than this to a splice or joint is led round it (the click band 5)
CURVE_STEPS = 48  # the points of a wire tested against a splice or joint in its way
FADE = 0.18  # the opacity of what the Show filter does not keep
DETAIL_SCALE = 0.3  # below this zoom the pin rows are not drawn (too small to read)
ZOOM_STEP = 1.25  # Zoom in and Zoom out of the View menu
ZOOM_RANGE = (0.1, 4.0)  # the smallest and largest zoom

End = tuple[str, str]  # (connector, pin)
WireKey = tuple[str, int, int]  # (cable, wire, n): n counts the sets of the same wire (0 first)


_COLOURS: dict[str, QColor] = {}  # "#rrggbb" -> colour: made once, not once per item
_BRUSHES: dict[str, QBrush] = {}
_PENS: dict[tuple[str, float], QPen] = {}


def _c(token: str) -> QColor:
    """The colour of a theme token now (the canvas is drawn again when the theme changes). Do
    not change the colour you get: it is shared."""
    hexa = current_theme().tokens[token]
    colour = _COLOURS.get(hexa)
    if colour is None:
        colour = _COLOURS[hexa] = QColor(hexa)
    return colour


def _brush(token: str) -> QBrush:
    hexa = current_theme().tokens[token]
    brush = _BRUSHES.get(hexa)
    if brush is None:
        brush = _BRUSHES[hexa] = QBrush(QColor(hexa))
    return brush


def _pen(token: str, width: float) -> QPen:
    key = (current_theme().tokens[token], width)
    pen = _PENS.get(key)
    if pen is None:
        pen = _PENS[key] = QPen(QColor(key[0]), width)
    return pen


_NO_PEN = QPen(Qt.PenStyle.NoPen)
_DOT_TOKENS = {"target": "canvas.target", "hover": "canvas.drop", "selected": "accent"}


def free_offset(
    taken: list[QRectF], shapes: list[QRectF], start: QPointF, step: float = GAP / 2
) -> QPointF:
    """The first offset `start + k * (step, step)` (k = 0, 1, ...) at which none of `shapes`
    (scene rectangles of new blocks) meets a rectangle of `taken` (with a margin of a quarter
    of `GAP`)."""
    margin = GAP / 4
    near = [r.adjusted(-margin, -margin, margin, margin) for r in taken]
    offset = QPointF(start)
    for _ in range(1000):
        if not any(s.translated(offset).intersects(r) for s in shapes for r in near):
            break
        offset += QPointF(step, step)
    return offset


def row_shapes(pins: list[int], width: float = 200.0) -> list[QRectF]:
    """The rectangles of new blocks with `pins` pins each, in a row from (0, 0); a block is
    about `width` wide (its true width comes with its pin names)."""
    out = []
    for i, n in enumerate(pins):
        out.append(QRectF(i * (width + GAP), 0, width, HEAD + ROW * (n + 1)))
    return out


def shapes_rect(shapes: list[QRectF]) -> QRectF:
    """The rectangle around `shapes`."""
    rect = QRectF()
    for shape in shapes:
        rect = rect.united(shape)
    return rect


def wire_colours(code: str | None) -> list[QColor]:
    """`GNYE` -> [green, yellow]; an unknown or empty code -> []."""
    if not code:
        return []
    out = []
    for i in range(0, len(code) - 1, 2):
        hexa = COLOUR_HEX.get(code[i : i + 2].upper())
        if hexa:
            out.append(QColor(str(hexa)))
    return out


# ---- scene items ---------------------------------------------------------------------------------
class PinDot(QGraphicsEllipseItem):
    """The dot of a pin on one side of a block. Wires start and end here."""

    def __init__(
        self, block: BlockItem, pin: str, side: int, centre: QPointF, wired: bool = False
    ) -> None:
        super().__init__(-DOT, -DOT, 2 * DOT, 2 * DOT, block.rows)
        self.cid = block.cid
        self.pin = pin
        self.side = side  # -1 left, +1 right
        self.wired = wired
        self.setPos(centre)
        self.setZValue(2)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setToolTip(f"{self.cid}:{pin}")
        self.set_state("normal")

    @property
    def end(self) -> End:
        return (self.cid, self.pin)

    def set_state(self, state: str) -> None:
        """normal, target (a valid drop), hover (the drop under the mouse) or selected."""
        self.state = state
        token = _DOT_TOKENS.get(state, "canvas.ink" if self.wired else "canvas.block")
        self.setBrush(_brush(token))
        self.setPen(_pen("canvas.ink", 1.2))
        scale = 1.5 if state in ("target", "hover") else 1.0
        self.setScale(scale * (1.3 if state == "hover" else 1.0))


class PinField(QGraphicsRectItem):
    """The pin name (`kind == "pin"`) or the signal (`kind == "signal"`) of one pin row."""

    def __init__(
        self,
        block: BlockItem,
        pin: str,
        kind: str,
        rect: QRectF,
        text: str,
        font: QFont,
        height: float | None = None,  # the height of a line of `font` (when known)
    ) -> None:
        super().__init__(rect, block.rows)
        self.cid = block.cid
        self.pin = pin
        self.kind = kind
        self.value = text
        self.setPen(_NO_PEN)
        label = QGraphicsSimpleTextItem(text, self)
        label.setFont(font)
        label.setBrush(_brush("canvas.signal" if kind == "signal" else "canvas.ink"))
        h = QFontMetricsF(font).height() if height is None else height
        label.setPos(rect.left() + 2, rect.top() + (rect.height() - h) / 2)
        self.setToolTip(S.RENAME_PIN_TIP if kind == "pin" else S.SET_SIGNAL_TIP)


class AddPinItem(QGraphicsRectItem):
    """The "+ pin" row at the bottom of a block."""

    def __init__(self, block: BlockItem, rect: QRectF, font: QFont) -> None:
        super().__init__(rect, block.rows)
        self.cid = block.cid
        self.setPen(QPen(Qt.PenStyle.NoPen))
        label = QGraphicsSimpleTextItem(S.ADD_PIN_ROW, self)
        label.setFont(font)
        label.setBrush(QBrush(_c("text.muted")))
        h = QFontMetricsF(font).height()
        label.setPos(rect.left() + 2, rect.top() + (rect.height() - h) / 2)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(S.ADD_PIN_TIP)


BlockKey = tuple[Any, Any, tuple[str, ...], tuple[str, ...], bool, str]


class LabelRule(NamedTuple):
    """How the blocks name their connector label (R100), read from the config of the harness:
    the label format (`label_format`), the reviewed parts (for the MPN), the patterns of
    `label_not_connected` and the short names of the pin roles (`label_open_roles`)."""

    fmt: str
    parts: dict[str, dict[str, Any]]
    patterns: tuple[str, ...]
    role_names: Mapping[str, str] = LABEL_OPEN_ROLES


def block_label(
    doc: HarnessDoc, cid: str, name: str, rule: LabelRule | None, own: Collection[str]
) -> str:
    """The connector label of `cid` as the harness plan writes it (`connector_label_text`), ""
    for a splice, a solder joint, a format that gives none or no rule. `name`: the harness name
    (the file name without `.yml`), `own`: the pins of `cid` that have a wire (`wired_pins`)."""
    c = doc.connectors[cid]
    if rule is None or c.get("style") == "simple" or doc.is_joint(cid):
        return ""
    m = doc.meta.connector(cid)
    no = ""
    if rule.fmt == LABEL_DEFAULT or "no" in (label_pattern_fields(rule.fmt) or ()):
        pins = doc.pins(cid)
        roles = {p: doc.meta.pin(cid, p).role for p in pins if p not in own}  # the rest is wired
        no = not_connected_text(rule.patterns, pins, doc.signals(cid), own, roles, rule.role_names)
    values = {
        "harness": name,
        "device": m.mates_device or m.mates_harness,
        "connector": m.mates_connector,
        "id": cid,
        "type": None if c.get("type") is None else str(c.get("type")),
        "label": m.label,
        "mpn": label_mpn(c.get("mpn"), m.part_id, rule.parts),
        "no": no,
    }
    return connector_label_text(rule.fmt, values) or ""


def wired_pins(wired: set[End]) -> dict[str, set[str]]:
    """The pins that have a wire, by connector: one pass over the wire ends. Before, each
    block label went through all wire ends of the harness (200 connectors x 40,000 ends in the
    harness of REQ-PERF-01, about 0.4 s of each edit)."""
    out: dict[str, set[str]] = {}
    for cid, pin in wired:
        out.setdefault(cid, set()).add(pin)
    return out


def block_key(doc: HarnessDoc, cid: str, pins: list[str], label: str = "") -> BlockKey:
    """All that a block shows of connector `cid`: style, type, pins and their signals, whether
    it is a solder joint, and its label. A block is made again only when this changes."""
    c = doc.connectors[cid]
    signals = doc.signals(cid)
    return (
        c.get("style"),
        c.get("type"),
        tuple(pins),
        tuple(signals.get(p, "") for p in pins),
        doc.is_joint(cid),
        label,
    )


def _extent(item: QGraphicsItem) -> QRectF:
    """The area of the scene that `item` and all its children (also the hidden pin rows) can
    cover, with a margin of 1: `QGraphicsScene.items(rect)` finds an item that only touches the
    rect, and an item drawn with a pen reaches half its width outside its rect."""
    rect = item.sceneBoundingRect().united(item.mapRectToScene(item.childrenBoundingRect()))
    return rect.adjusted(-1.0, -1.0, 1.0, 1.0)


class BlockItem(QGraphicsRectItem):
    """One connector (or splice): title, pin rows, pin dots. The pin rows (with the dots and the
    "+ pin" row) are children of `rows`, which the canvas hides below `DETAIL_SCALE`."""

    def __init__(
        self,
        canvas: HarnessCanvas,
        doc: HarnessDoc,
        cid: str,
        font: QFont,
        wired: set[End] | None = None,  # the pins that have a wire (their dots are filled)
        label: str = "",  # the connector label of the plan (R100): a second line of the title
    ) -> None:
        super().__init__()
        self.canvas = canvas
        self.cid = cid
        self.dots: dict[tuple[str, int], PinDot] = {}
        self.fields: dict[str, list[PinField]] = {}
        c = doc.connectors[cid]
        self.is_splice = c.get("style") == "simple"
        pins = doc.pins(cid)
        signals = doc.signals(cid)
        self.key = block_key(doc, cid, pins, label)
        self.label = label
        self.is_joint = self.key[4]
        fixed = self.is_splice or self.is_joint  # no "+ pin" row
        self.rows = QGraphicsRectItem(self)  # draws nothing; holds the pin rows
        self.rows.setPen(QPen(Qt.PenStyle.NoPen))
        self.rows.setFlag(QGraphicsItem.GraphicsItemFlag.ItemHasNoContents)
        self.rows.setVisible(canvas.detail)
        fm = QFontMetricsF(font)
        line = fm.height()
        wired = wired or set()
        bold = QFont(font)
        bold.setBold(True)
        # A splice block stays small: it shows its ID only; the type is in the tooltip.
        show_type = bool(c.get("type")) and not self.is_splice
        title = f"{cid}  {c['type']}" if show_type else cid
        title_w = QFontMetricsF(bold).horizontalAdvance(title) + 20
        if self.is_splice:
            width = max(60.0, title_w)
            pin_w = 0.0
        else:
            pin_w = max(fm.horizontalAdvance(p) for p in pins) + 14 if pins else 20.0
            sig_w = max([fm.horizontalAdvance(s) for s in signals.values()] + [40.0]) + 14
            width = max(130.0, pin_w + sig_w + 16, title_w)
        if label:  # the block grows to show its label, up to LABEL_WIDTH
            width = max(width, min(fm.horizontalAdvance(label) + 20, LABEL_WIDTH))
        # The label is a second line of the title, in the same size as the pin names, so it
        # stays as readable as the title at a small zoom; the block grows for it up to
        # LABEL_WIDTH, a longer label is shortened in the middle (the MPN in front and the place
        # at the end stay) and the tooltip holds it all.
        self.head = HEAD + (line if label else 0.0)
        top0 = self.head
        rows = len(pins) + (0 if fixed else 1)
        self.setRect(QRectF(0, 0, width, top0 + ROW * rows))
        self.setBrush(QBrush(_c("canvas.splice" if self.is_splice else "canvas.block")))
        self.setPen(QPen(_c("border.control"), 1.2))
        self.setFlags(
            QGraphicsItem.GraphicsItemFlag.ItemIsMovable
            | QGraphicsItem.GraphicsItemFlag.ItemIsSelectable
            | QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges
        )
        self.setZValue(1)
        if self.is_splice and c.get("type"):
            self.setToolTip(f"{cid}: {c['type']}")
        head = QGraphicsSimpleTextItem(title, self)
        head.setFont(bold)
        head.setBrush(QBrush(_c("canvas.ink")))
        head.setPos(10, (HEAD - QFontMetricsF(bold).height()) / 2)
        self.label_item: QGraphicsSimpleTextItem | None = None
        if label:
            shown = fm.elidedText(label, Qt.TextElideMode.ElideMiddle, width - 20)
            self.label_item = QGraphicsSimpleTextItem(shown, self)
            self.label_item.setFont(font)
            self.label_item.setBrush(QBrush(_c("canvas.ink")))
            self.label_item.setPos(10, HEAD - 4)
            self.setToolTip(S.BLOCK_LABEL_TIP.format(label=label))
        for i, p in enumerate(pins):
            top = top0 + i * ROW
            y = top + ROW / 2
            if not self.is_splice:
                self.fields[p] = [
                    PinField(self, p, "pin", QRectF(8, top, pin_w, ROW), p, font, line),
                    PinField(
                        self,
                        p,
                        "signal",
                        QRectF(8 + pin_w, top, width - 16 - pin_w, ROW),
                        signals.get(p, ""),
                        font,
                        line,
                    ),
                ]
            on = (cid, p) in wired
            for side, x in ((-1, 0.0), (1, width)):
                self.dots[(p, side)] = PinDot(self, p, side, QPointF(x, y), on)
        if not fixed:
            AddPinItem(self, QRectF(8, top0 + len(pins) * ROW, width - 16, ROW), font)

    def dot(self, pin: str, side: int) -> PinDot:
        return self.dots[(pin, side)]

    def paint(
        self,
        painter: QPainter,
        option: QStyleOptionGraphicsItem,
        widget: QWidget | None = None,
    ) -> None:
        """A card with rounded corners and a line under the title; the accent marks a selected
        block (the look of HDS 5.3)."""
        r = self.rect()
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setBrush(self.brush())
        painter.setPen(QPen(_c("accent"), 2.5) if selected else self.pen())
        painter.drawRoundedRect(r, RADIUS_CONTROL, RADIUS_CONTROL)
        if not self.is_splice:
            painter.setPen(QPen(_c("border.strong"), 1))
            painter.drawLine(QPointF(r.left() + 1, self.head), QPointF(r.right() - 1, self.head))

    def itemChange(self, change: QGraphicsItem.GraphicsItemChange, value: Any) -> Any:
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionHasChanged:
            self.canvas._block_moved(self.cid)
        return super().itemChange(change, value)


WireLook = tuple[End | None, End | None, Any, Any]  # ends, colour code, signal


SELECTED_HALO_ALPHA = 70  # of 255: the band under a selected wire


class WireItem(QGraphicsPathItem):
    """One wire, drawn in its WireViz colour (grey when it has none)."""

    def __init__(self, cable: str, wire: int, colours: list[QColor], tip: str) -> None:
        super().__init__()
        self.cable = cable
        self.wire = wire
        self.colours = colours
        self.look: WireLook | None = None  # what the canvas drew it from (see `sync`)
        # `paint` draws with its own pens. This pen only sets the bounding box: the path and
        # 6 px around it (Qt keeps the box; no call into Python for it at each paint).
        self.setPen(QPen(Qt.GlobalColor.transparent, 12))
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable)
        self.setZValue(0)
        self.setToolTip(tip)

    def set_look(self, colours: list[QColor], tip: str) -> None:
        """New colours and tooltip, in place (the item keeps its place in the stack)."""
        self.colours = colours
        self._pens = None
        self.setToolTip(tip)
        self.update()

    _pens: tuple[str, list[QPen]] | None = None  # (theme name, pens): made at the first paint

    def pens(self) -> list[QPen]:
        """The pens of `paint`: selected, casing, colour and (two colours) the dashes. They are
        made once for each theme and colour, not at each paint. The selected pen draws a dashed
        outline around the wire in the ink colour: a solid line in the accent blue would look
        like a blue (BU) wire (AUD-63)."""
        name = current_theme().name
        if self._pens is None or self._pens[0] != name:
            main = self.colours[0] if self.colours else _c("wire.none")
            pens = [
                QPen(_c("canvas.ink"), 1.5, Qt.PenStyle.DashLine, Qt.PenCapStyle.FlatCap),
                QPen(_c("wire.casing"), 4.5, c=Qt.PenCapStyle.RoundCap),
                QPen(main, 2.5, c=Qt.PenCapStyle.RoundCap),
            ]
            if len(self.colours) > 1:
                pens.append(
                    QPen(self.colours[1], 2.5, Qt.PenStyle.DashLine, Qt.PenCapStyle.FlatCap)
                )
            self._pens = (name, pens)
        return self._pens[1]

    def shape(self) -> QPainterPath:
        stroker = QPainterPathStroker()
        stroker.setWidth(10)
        return stroker.createStroke(self.path())

    def paint(
        self,
        painter: QPainter,
        option: QStyleOptionGraphicsItem,
        widget: QWidget | None = None,
    ) -> None:
        path = self.path()
        pens = self.pens()
        painter.setBrush(Qt.BrushStyle.NoBrush)
        if self.isSelected():  # an outline 5 px on each side of the wire
            stroker = QPainterPathStroker()
            stroker.setWidth(10)
            stroker.setCapStyle(Qt.PenCapStyle.RoundCap)
            outline = stroker.createStroke(path).simplified()
            # a pale accent band under the dashes: the dashes alone were hard to see on a white
            # (WH) wire (VIS-23); a pale wide band does not look like a blue wire (AUD-63)
            halo = QColor(_c("accent"))  # a copy: the colour of `_c` is shared
            halo.setAlpha(SELECTED_HALO_ALPHA)
            painter.fillPath(outline, halo)
            painter.setPen(pens[0])
            painter.drawPath(outline)
        for pen in pens[1:]:
            painter.setPen(pen)
            painter.drawPath(path)


class CableTag(QGraphicsSimpleTextItem):
    """The name of a cable on the canvas, on a small card so that the wires under it do not
    hide it."""

    PAD = 3.0

    def boundingRect(self) -> QRectF:
        p = self.PAD
        return super().boundingRect().adjusted(-p, -p / 2, p, p / 2)

    def paint(
        self,
        painter: QPainter,
        option: QStyleOptionGraphicsItem,
        widget: QWidget | None = None,
    ) -> None:
        painter.setPen(QPen(_c("border.strong"), 1))
        painter.setBrush(_brush("canvas.block"))
        painter.drawRoundedRect(self.boundingRect(), 3, 3)
        super().paint(painter, option, widget)  # type: ignore[arg-type]


class _InlineEditor(QLineEdit):
    """The line editor for a pin name or a signal. Enter or a click elsewhere keeps the text;
    Esc drops it."""

    def __init__(self, canvas: HarnessCanvas, field: PinField) -> None:
        super().__init__(field.value, canvas.viewport())
        self.canvas = canvas
        self.cid = field.cid
        self.pin = field.pin
        self.kind = field.kind
        self.old = field.value
        self._done = False
        name = S.INLINE_PIN if field.kind == "pin" else S.INLINE_SIGNAL
        self.setAccessibleName(name.format(cid=field.cid, pin=field.pin))
        self.editingFinished.connect(self.commit)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.close_editor()
            return
        super().keyPressEvent(event)

    def commit(self) -> None:
        if self._done:
            return
        new = self.text().strip()
        cid, pin, old = self.cid, self.pin, self.old
        store = self.canvas.store
        self.close_editor()
        if new == old:
            return
        if self.kind == "pin":

            def rename(d: HarnessDoc) -> bool:
                d.rename_pin(cid, pin, new)
                return True

            if store.apply(S.UNDO_RENAME_PIN.format(cid=cid, pin=pin), rename):
                store.select([pin_id(cid, new)])
        else:
            what = S.UNDO_SET_SIGNAL.format(cid=cid, pin=pin)
            store.apply(what, lambda d: d.set_signal(cid, pin, new))

    def close_editor(self) -> None:
        if self._done:
            return
        self._done = True
        if self.canvas.editor is self:
            self.canvas.editor = None
        self.hide()
        self.deleteLater()
        self.canvas.setFocus()


GRID_CELL = 256.0  # the size of a cell of the grid of blocks that the tag search reads


def _cells(rect: QRectF) -> list[tuple[int, int]]:
    """The cells of the grid of blocks that `rect` touches."""
    x0, x1 = int(rect.left() // GRID_CELL), int(rect.right() // GRID_CELL)
    y0, y1 = int(rect.top() // GRID_CELL), int(rect.bottom() // GRID_CELL)
    return [(x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)]


def _segment_hits(x0: float, y0: float, x1: float, y1: float, rect: QRectF) -> bool:
    """True when the line from (x0, y0) to (x1, y1) passes `rect` (Liang-Barsky clipping)."""
    lo, hi = 0.0, 1.0
    dx, dy = x1 - x0, y1 - y0
    for p, q in (
        (-dx, x0 - rect.left()),
        (dx, rect.right() - x0),
        (-dy, y0 - rect.top()),
        (dy, rect.bottom() - y0),
    ):
        if p == 0:
            if q < 0:
                return False
            continue
        r = q / p
        if p < 0:
            lo = max(lo, r)
        else:
            hi = min(hi, r)
        if lo > hi:
            return False
    return True


def _curve_hits(curve: tuple[QPointF, QPointF, QPointF, QPointF], rect: QRectF) -> bool:
    """True when the cubic curve of a wire (its ends and control points) passes `rect`: the
    curve as `CURVE_STEPS` straight pieces, each tested whole (a corner is not missed)."""
    (x0, y0), (x1, y1), (x2, y2), (x3, y3) = ((p.x(), p.y()) for p in curve)
    if max(x0, x1, x2, x3) < rect.left() or min(x0, x1, x2, x3) > rect.right():
        return False  # the curve stays within the hull of its points
    if max(y0, y1, y2, y3) < rect.top() or min(y0, y1, y2, y3) > rect.bottom():
        return False
    px, py = x0, y0
    for n in range(1, CURVE_STEPS + 1):
        t = n / CURVE_STEPS
        u = 1 - t
        x = u * u * u * x0 + 3 * u * u * t * x1 + 3 * u * t * t * x2 + t * t * t * x3
        y = u * u * u * y0 + 3 * u * u * t * y1 + 3 * u * t * t * y2 + t * t * t * y3
        if _segment_hits(px, py, x, y, rect):
            return True
        px, py = x, y
    return False


Curve = tuple[QPointF, QPointF, QPointF, QPointF]  # the ends and control points of a cubic


def _round_curves(
    pa: QPointF, pb: QPointF, sa: int, around: tuple[float, float, float]
) -> tuple[Curve, Curve]:
    """The two curves of a wire led round splices and joints (`HarnessCanvas._detour`): from
    its pin out to the side and down (or up) to its way, and from its way in to its other pin;
    a straight line joins them."""
    out, back, y = around
    k1 = abs(out - pa.x()) / 2  # the control points at the middle: the curve never runs past
    k2 = abs(pb.x() - back) / 2  # its ends sideways, into a block beside them
    lead_out = (pa, pa + QPointF(sa * k1, 0), QPointF(out - sa * k1, y), QPointF(out, y))
    lead_in = (QPointF(back, y), QPointF(back + sa * k2, y), pb + QPointF(-sa * k2, 0), pb)
    return lead_out, lead_in


def _round_hits(
    pa: QPointF, pb: QPointF, sa: int, around: tuple[float, float, float], rect: QRectF
) -> bool:
    """True when the way of a wire led round splices and joints passes `rect`."""
    lead_out, lead_in = _round_curves(pa, pb, sa, around)
    out, back, y = around
    return (
        _curve_hits(lead_out, rect)
        or _curve_hits(lead_in, rect)
        or _segment_hits(out, y, back, y, rect)
    )


def _lead_round(
    path: QPainterPath, pa: QPointF, pb: QPointF, sa: int, around: tuple[float, float, float]
) -> None:
    """The way of a wire round the splices and joints in its way: out to the side, below (or
    above, or between) them, and in again to its other pin."""
    lead_out, lead_in = _round_curves(pa, pb, sa, around)
    path.cubicTo(*lead_out[1:])
    path.lineTo(lead_in[0])
    path.cubicTo(*lead_in[1:])


# ---- the view ------------------------------------------------------------------------------------
class HarnessCanvas(QGraphicsView):
    # True: wire mode began; False: it ended (the Wire button of the toolbar shows it, UX-CANVAS-03)
    wire_mode_changed = Signal(bool)

    def __init__(self, store: DocStore, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.store = store
        self._scene = QGraphicsScene(self)
        self._scene.setSceneRect(QRectF(-100000, -100000, 200000, 200000))
        self.setScene(self._scene)
        # the canvas has no edge: scroll bars over 200 000 px showed a tiny thumb also when the
        # whole harness fits (VIS-22); the wheel, the keys and Fit still move the view
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setDragMode(QGraphicsView.DragMode.RubberBandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.FullViewportUpdate)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.blocks: dict[str, BlockItem] = {}
        self.wires: dict[tuple[str, int], WireItem] = {}  # the last set of each wire
        self._items: dict[WireKey, WireItem] = {}  # every wire item, in the order of the file
        self._ends: dict[WireKey, tuple[End | None, End | None]] = {}
        self._at_block: dict[str, set[WireKey]] = {}  # connector -> the wires that end on it
        self._wired: set[End] = set()  # the pins that have a wire
        self._dot_selection: set[tuple[str, str]] = set()  # the pins drawn as selected
        self._font: QFont | None = None  # the font of the blocks drawn now
        self._faded = False  # True when the Show filter faded items
        self.detail = True  # False below DETAIL_SCALE: the pin rows are hidden
        self._auto: dict[str, QPointF] = {}  # places given by the canvas (not saved)
        # the splice and joint blocks, and where they stand: a wire between two other blocks is
        # led round one that stands in its way (R104 TPL-20)
        self._joints: list[BlockItem] = []
        self._joint_state: tuple[tuple[str, float, float, float, float], ...] = ()
        self._detoured: set[WireKey] = set()  # the wires led round a splice or joint now
        self.label_rule: LabelRule | None = None  # the connector labels of the blocks (R100)
        self._held = False  # True while a file opens: `sync` waits for `release`
        self._stale = False  # a sync waits for `release`
        self._syncing = False
        self._placing = False  # True while `sync` places the blocks
        self._wire_mode = False
        self._src: PinDot | None = None
        self._armed = False  # the source stays after a click (wire mode)
        self._press_at = QPointF()
        self._temp: QGraphicsPathItem | None = None
        self._targets: list[PinDot] = []
        self._hover: PinDot | None = None
        self._moves: dict[str, QPointF] | None = None
        self._pan: QPoint | None = None
        self._filter: FilterOption | None = None
        # the name of each cable of two or more wires, as a tag on the cable (AUD-60)
        self.cable_labels: dict[str, CableTag] = {}
        # where each tag went, for which wire ends and size: an edit of 20 000 wires places only
        # the tags whose cable changed, or whose search (`_tag_place`) a changed block touches
        self._tag_keys: dict[str, tuple[object, ...]] = {}
        self._tag_spans: dict[str, QRectF] = {}  # cable -> the area its tag search looked at
        self._extents: dict[str, QRectF] = {}  # connector -> the area its block covers
        self._tag_dirty: list[QRectF] = []  # where blocks went or left since the last full pass
        self._tag_detail: bool | None = None  # the pin rows shown at the last full pass
        self._grid: dict[tuple[int, int], list[QRectF]] = {}  # the blocks, for the tag search
        self.editor: _InlineEditor | None = None
        self.wire_actions: list[QAction] = []  # the menu of a wire (right click)
        self.block_actions: list[QAction] = []  # the menu of a block (right click)
        self.menu_cid: str | None = None  # the connector whose menu is open
        self.joint_action = QAction(S.TREAT_AS_JOINT, self)  # in the menu of a block
        self.joint_action.setObjectName("action_treat_as_joint")
        self.joint_action.setCheckable(True)
        self.joint_action.setToolTip(S.TREAT_AS_JOINT_TIP)
        self.joint_action.triggered.connect(self._joint_toggled)
        # Add input, Add output, Remove input, Remove output: in the menu of a solder joint
        self.joint_pin_actions: dict[tuple[str, bool], QAction] = {}
        for key, text in S.JOINT_PIN_ACTIONS.items():
            action = QAction(text, self)
            action.setObjectName(f"action_{'add' if key[1] else 'remove'}_joint_{key[0]}")
            action.setToolTip(S.JOINT_PIN_TIPS[key])
            action.triggered.connect(lambda _on=False, k=key: self._joint_pin(*k))
            self.joint_pin_actions[key] = action
        # Apply pigtail colours: in the menu of a block whose connector has a pigtail code (R94)
        self.pigtail_action = QAction(S.APPLY_PIGTAIL, self)
        self.pigtail_action.setObjectName("action_apply_pigtail")
        self.pigtail_action.setToolTip(S.APPLY_PIGTAIL_TIP)
        self.pigtail_action.triggered.connect(self._pigtail_chosen)
        self.setAccessibleName(S.CANVAS)
        store.changed.connect(self.sync)
        current_theme().changed.connect(self.rebuild)
        store.selection_changed.connect(self._show_selection)
        self._scene.selectionChanged.connect(self._scene_selection)
        self.rebuild()
        self.centerOn(QPointF(200, 100))

    # ---- public -------------------------------------------------------------------------------
    @property
    def wire_mode(self) -> bool:
        return self._wire_mode

    @property
    def dragging(self) -> bool:
        return self._src is not None

    def start_wire(self) -> None:
        """Wire mode: a click (or drag) on a pin and a click on a second pin make a wire. The mode
        stays for the next wire until Esc or `stop_wire` (UX-CANVAS-03)."""
        self._cancel_wire()
        was = self._wire_mode
        self._wire_mode = True
        self.viewport().setCursor(Qt.CursorShape.CrossCursor)
        self.store.message.emit(S.WIRE_MODE)
        self.setFocus()
        if not was:
            self.wire_mode_changed.emit(True)

    def stop_wire(self, message: bool = True) -> None:
        """End wire mode (and a wire in progress); `message`: say so in the status bar."""
        was = self._wire_mode or self._src is not None
        self._cancel_wire()
        self._stop_wire_mode()
        if was and message:
            self.store.message.emit(S.WIRE_STOPPED)

    def content_rect(self) -> QRectF:
        """The scene rectangle of all the blocks (with their pin rows) and wires: the same as
        `QGraphicsScene.itemsBoundingRect`, without a sort of every item of the scene."""
        rect = QRectF()
        for block in self.blocks.values():
            rect = rect.united(block.sceneBoundingRect())
            rect = rect.united(block.mapRectToScene(block.childrenBoundingRect()))
        for wire in self._items.values():
            rect = rect.united(wire.sceneBoundingRect())
        if self._temp is not None:
            rect = rect.united(self._temp.sceneBoundingRect())
        return rect

    def fit(self) -> None:
        """Show all the blocks."""
        rect = self.content_rect()
        if rect.isEmpty():
            self.resetTransform()
            self.centerOn(QPointF(200, 100))
            self._update_detail()
            return
        rect = rect.adjusted(-40, -40, 40, 40)
        self.fitInView(rect, Qt.AspectRatioMode.KeepAspectRatio)
        if self.transform().m11() > 1.5:
            self.setTransform(QTransform.fromScale(1.5, 1.5))
            self.centerOn(rect.center())
        self._update_detail()

    def _zoom_by(self, factor: float) -> None:
        low, high = ZOOM_RANGE
        scale = self.transform().m11()
        factor = min(max(scale * factor, low), high) / scale
        self.scale(factor, factor)
        self._update_detail()

    def zoom_in(self) -> None:
        """View > Zoom in (Ctrl++)."""
        self._zoom_by(ZOOM_STEP)

    def zoom_out(self) -> None:
        """View > Zoom out (Ctrl+-)."""
        self._zoom_by(1 / ZOOM_STEP)

    def block(self, cid: str) -> BlockItem:
        return self.blocks[cid]

    def pin_dot(self, cid: str, pin: str, side: int = 1) -> PinDot:
        return self.blocks[cid].dot(str(pin), side)

    def wire_item(self, cable: str, wire: int) -> WireItem:
        return self.wires[(cable, wire)]

    def targets(self) -> list[PinDot]:
        """The pin dots you can drop the wire on now (empty when no wire is being drawn)."""
        return list(self._targets)

    # ---- the Show filter and show items -------------------------------------------------------
    @property
    def filter(self) -> FilterOption | None:
        return self._filter

    def set_filter(self, option: FilterOption | None) -> None:
        """Fade what `option` does not keep (None: show all). The document does not change."""
        self._filter = option
        self._apply_filter()
        self.setAccessibleDescription(self.describe())

    def _apply_filter(self) -> None:
        if self._filter is None and not self._faded:
            return  # nothing is faded, and a new item is not faded
        kept = filter_items(self.store.doc, self._filter) if self._filter is not None else None
        for cid, block in self.blocks.items():
            block.setOpacity(1.0 if kept is None or cid in kept.connectors else FADE)
            for pin, items in block.fields.items():
                on = kept is None or kept.pins is None or (cid, pin) in kept.pins
                for item in items:
                    item.setOpacity(1.0 if on else FADE)
        for key, wire in self._items.items():
            wire.setOpacity(1.0 if kept is None or key[:2] in kept.wires else FADE)
        self._faded = kept is not None

    def faded(self, item: QGraphicsItem) -> bool:
        """True when the Show filter fades `item` (a block, a pin field or a wire)."""
        return item.effectiveOpacity() < 1.0

    def items_rect(self, ids: list[str]) -> QRectF:
        """The scene rectangle of the items of the selection ids (empty when none is drawn)."""
        rect = QRectF()
        for item in ids:
            parts = split_id(item)
            shapes: list[QGraphicsItem] = []
            if parts[0] == "conn" and parts[1] in self.blocks:
                shapes.append(self.blocks[parts[1]])
            elif parts[0] == "pin" and parts[1] in self.blocks:
                block = self.blocks[parts[1]]
                shapes += [d for (p, _), d in block.dots.items() if p == parts[2]]
            elif parts[0] == "wire":
                found = self.wires.get((parts[1], int(parts[2]))) if parts[2].isdigit() else None
                if found is not None:
                    shapes.append(found)
            elif parts[0] == "cable":
                shapes += [w for (c, _), w in self.wires.items() if c == parts[1]]
            for shape in shapes:
                rect = rect.united(shape.sceneBoundingRect())
        return rect

    def show_items(self, ids: list[str]) -> bool:
        """Scroll so that the items of `ids` are in view (zoom out when they do not fit).
        Returns False when none of them is drawn."""
        rect = self.items_rect(ids)
        if rect.isNull():
            return False
        rect = rect.adjusted(-40, -40, 40, 40)
        view = self.mapToScene(self.viewport().rect()).boundingRect()
        if rect.width() > view.width() or rect.height() > view.height():
            self.fitInView(rect, Qt.AspectRatioMode.KeepAspectRatio)
        self.centerOn(rect.center())
        self._update_detail()
        return True

    def reveal(self, ids: list[str]) -> bool:
        """Bring the items of `ids` into view when some part of them is out of view (after Undo
        and Redo); the view does not move when they are all in it. Returns True when it moved."""
        rect = self.items_rect(ids)
        if rect.isNull():
            return False
        view = self.mapToScene(self.viewport().rect()).boundingRect()
        if view.contains(rect):
            return False
        return self.show_items(ids)

    # ---- build --------------------------------------------------------------------------------
    def rebuild(self) -> None:
        """Draw the whole document again from nothing (a new theme). A change of the document
        calls `sync`, which gives the same result."""
        self._cancel_wire()
        if self.editor is not None:
            self.editor.close_editor()
        self._syncing = True
        try:
            self._scene.clear()
        finally:
            self._syncing = False
        self.blocks, self.wires, self._items, self._ends, self._at_block = {}, {}, {}, {}, {}
        self._joints, self._joint_state, self._detoured = [], (), set()
        self.cable_labels = {}
        self._tag_keys, self._tag_spans, self._extents = {}, {}, {}
        self._tag_dirty, self._tag_detail = [], None
        self._wired, self._dot_selection = set(), set()
        self._font = None
        self.sync()

    def set_label_rule(self, rule: LabelRule | None) -> None:
        """Name the connector label of each block with `rule` (None: no label); the blocks whose
        label changes are made again. The blocks that the canvas placed (no saved place) are
        placed again, so that a block that grew for its label covers no other."""
        if rule != self.label_rule:
            self.label_rule = rule
            self._auto = {}
            self.sync()

    def hold(self) -> None:
        """Wait with `sync` until `release`: a file that opens draws once, with the label rule
        of its own config folder, not once before and once after it (REQ-PERF-01)."""
        self._held = True

    def release(self) -> None:
        """End `hold`; the sync that waited runs now."""
        self._held = False
        if self._stale:
            self._stale = False
            self.sync()

    def labels(self, doc: HarnessDoc, wired: set[End]) -> dict[str, str]:
        """The connector label of each block (`block_label`), "" for none."""
        if self.label_rule is None:
            return dict.fromkeys(doc.connectors, "")
        path = self.store.path
        name = path.stem if path is not None else "harness"  # as `HarnessView.name`
        own = wired_pins(wired)
        empty: frozenset[str] = frozenset()
        return {
            cid: block_label(doc, cid, name, self.label_rule, own.get(cid, empty))
            for cid in doc.connectors
        }

    def sync(self) -> None:
        """Bring the canvas to the document (after each change, undo and redo): make, change or
        remove the blocks and wires whose content changed, and place and route again only what
        moved. The result is the same as `rebuild`."""
        if self._held:
            self._stale = True
            return
        self._cancel_wire()
        if self.editor is not None:
            self.editor.close_editor()
        font = QFont(self.font())
        if self._font is not None and font != self._font:
            self._auto = {}  # the blocks change their size: the canvas places them again
            self.rebuild()
            return
        self._font = font
        doc = self.store.doc
        self._syncing = True
        try:
            pins = {cid: doc.pins(cid) for cid in doc.connectors}
            looks = self._wire_looks(doc, pins)
            wired = {e for look in looks.values() for e in look[:2] if e is not None}
            made, moved = self._sync_blocks(doc, pins, font, wired)
            for cid in moved:  # new or moved: their tags may need another place
                self._note_block(cid)
            if self._joints_changed():  # a wire may now pass a splice or joint, or no more:
                moved = moved | set(self.blocks)  # route the wires again
            if not self._sync_wires(looks, wired, made, moved):
                self._syncing = False
                self.rebuild()  # the wires changed their order: draw them again
                return
            self._place_cable_labels()
            self._apply_filter()
        finally:
            self._syncing = False
        self._show_selection(self.store.selection)
        self.setAccessibleDescription(self.describe())

    def _sync_blocks(
        self, doc: HarnessDoc, pins: dict[str, list[str]], font: QFont, wired: set[End]
    ) -> tuple[set[str], set[str]]:
        """Make the blocks that are new or changed, remove the ones that went, place them all as
        `rebuild` does. Returns the connectors whose block is new, and those whose block is new
        or moved."""
        labels = self.labels(doc, wired)
        stale = [
            cid
            for cid, block in self.blocks.items()
            if cid not in pins or block.key != block_key(doc, cid, pins[cid], labels[cid])
        ]
        for cid in stale:
            self._scene.removeItem(self.blocks.pop(cid))
            self._note_block(cid)
        layout = doc.meta.layout
        order = [c for c in doc.connectors if c in layout]
        order += [c for c in doc.connectors if c not in layout]
        stack = [c for c in self.blocks]  # the stacking order of the blocks that stay
        made: set[str] = set()
        for cid in order:
            if cid not in self.blocks:
                block = BlockItem(self, doc, cid, font, wired, labels[cid])
                self._scene.addItem(block)
                self.blocks[cid] = block
                stack.append(cid)
                made.add(cid)
        if stack != order:  # the same stacking order as a build from nothing
            for upper, lower in zip(reversed(order[1:]), reversed(order[:-1]), strict=True):
                self.blocks[lower].stackBefore(self.blocks[upper])
        self.blocks = {cid: self.blocks[cid] for cid in order}
        self._auto = {k: v for k, v in self._auto.items() if k in doc.connectors}
        if not layout and not self._auto and order:
            # no block has a place of its own (a harness opened without a stored layout, or
            # made by an import): the three columns of Arrange, not one row in which the wires
            # run over other blocks (R104 TPL-20)
            self._auto = self.arranged()
        moved = set(made)
        right = -GAP  # the right edge of the blocks placed so far
        placed = False
        self._placing = True
        try:
            for cid in order:
                block = self.blocks[cid]
                p = layout.get(cid)
                if p is not None:
                    pos = QPointF(p.x, p.y)
                elif cid in self._auto:
                    pos = self._auto[cid]
                else:
                    pos = self._auto[cid] = QPointF(right + GAP, 0)
                if cid in made or block.pos() != pos:
                    block.setPos(pos)
                    moved.add(cid)
                edge = float(pos.x() + block.rect().width())
                right = edge if not placed else max(right, edge)
                placed = True
        finally:
            self._placing = False
        return made, moved

    def arranged(self) -> dict[str, QPointF]:
        """The place of each block in the three columns of `hds.gui.harness_arrange`: the near
        connectors left, the splices and joints in the middle, the far connectors right."""
        sizes = {cid: (b.rect().width(), b.rect().height()) for cid, b in self.blocks.items()}
        places = arrange(self.store.doc, sizes)
        return {cid: QPointF(round(x), round(y)) for cid, (x, y) in places.items()}

    def arrange(self) -> bool:
        """View > Arrange blocks: put every block in its column (`arranged`) and save the places
        in the sidecar `layout`, as a move by hand does (one undo step). False when there is
        nothing to arrange, or every block stands in its place already."""
        if not self.blocks:
            return False
        places = self.arranged()
        layout = self.store.doc.meta.layout
        if all(
            (p := layout.get(cid)) is not None and QPointF(p.x, p.y) == places[cid]
            for cid in places
        ):
            return False

        def edit(d: HarnessDoc) -> None:
            for cid, p in places.items():
                d.meta.layout[cid] = Point(p.x(), p.y())

        self.store.apply(S.UNDO_ARRANGE, edit)
        return True

    def _wire_looks(self, doc: HarnessDoc, pins: dict[str, list[str]]) -> dict[WireKey, WireLook]:
        """What each wire item shows (ends, colour code, signal), in the order of the file. A
        wire with no end on a pin is not drawn."""
        pin_sets = {cid: set(p) for cid, p in pins.items()}
        cables = doc.cables
        looks: dict[WireKey, WireLook] = {}
        count: dict[tuple[str, int], int] = {}
        for w in self.store.wires():
            a = self._end(pin_sets, w.from_connector, w.from_pin)
            b = self._end(pin_sets, w.to_connector, w.to_pin)
            if a is None and b is None:
                continue
            c = cables[w.cable]
            n = w.wire - 1
            colours = c.get("colors", [])
            labels = c.get("wirelabels", [])
            colour = colours[n] if n < len(colours) and colours[n] else None
            signal = labels[n] if n < len(labels) and labels[n] else None
            k = count[(w.cable, w.wire)] = count.get((w.cable, w.wire), -1) + 1
            looks[(w.cable, w.wire, k)] = (a, b, colour, signal)
        return looks

    def _sync_wires(
        self,
        looks: dict[WireKey, WireLook],
        wired: set[End],
        made: set[str],
        moved: set[str],
    ) -> bool:
        """Make, change or remove the wire items; route the ones whose ends or blocks moved.
        False when the wires that stay changed their order (the caller draws all again)."""
        kept = [k for k in self._items if k in looks]
        if kept != [k for k in looks if k in self._items]:
            return False
        for key in [k for k in self._items if k not in looks]:
            self._scene.removeItem(self._items.pop(key))
            self._forget_ends(key)
        route: list[WireKey] = []
        new: list[WireKey] = []
        for key, look in looks.items():
            if key not in self._items:
                new.append(key)
            if self._sync_wire(key, look, moved):
                route.append(key)
        if new and len(new) < len(looks):  # the same stacking order as a build from nothing
            self._restack(set(new), looks)
        self._items = {k: self._items[k] for k in looks}
        self.wires = {(k[0], k[1]): item for k, item in self._items.items()}
        for key in route:
            self._route(key)
        self._sync_dots(wired, made)
        return True

    def _sync_wire(self, key: WireKey, look: WireLook, moved: set[str]) -> bool:
        """Make or change the item of one wire. True when it must be routed again: new, its
        ends changed, or a block at one of its ends moved."""
        item = self._items.get(key)
        a, b, colour, signal = look
        tip = S.WIRE_TIP.format(
            wire=f"{key[0]}:{key[1]}",
            colour=colour or S.NO_COLOUR_CODE,
            signal=f"  {signal}" if signal else "",
        )
        if item is None:
            item = WireItem(key[0], key[1], wire_colours(colour), tip)
            self._scene.addItem(item)
            self._items[key] = item
        elif item.look is not None and item.look[2:] != look[2:]:
            item.set_look(wire_colours(colour), tip)
        route = True
        if item.look is None or item.look[:2] != look[:2]:
            self._forget_ends(key)
            self._ends[key] = (a, b)
            for end in (a, b):
                if end is not None:
                    self._at_block.setdefault(end[0], set()).add(key)
        else:
            route = any(end is not None and end[0] in moved for end in (a, b))
        item.look = look
        return route

    def _restack(self, fresh: set[WireKey], looks: dict[WireKey, WireLook]) -> None:
        """Put each new wire item below the item that follows it in the file, as a build from
        nothing stacks them."""
        following: WireItem | None = None
        for key in reversed(looks):
            if key in fresh and following is not None:
                self._items[key].stackBefore(following)  # also below a new one after it
            following = self._items[key]

    def _forget_ends(self, key: WireKey) -> None:
        for end in self._ends.pop(key, (None, None)):
            if end is not None:
                keys = self._at_block.get(end[0])
                if keys is not None:
                    keys.discard(key)

    def _sync_dots(self, wired: set[End], made: set[str]) -> None:
        """Draw the dots of the pins that got their first wire or lost their last one as
        wired or not (a new block made its dots so)."""
        for end in self._wired ^ wired:
            block = self.blocks.get(end[0])
            if block is None or end[0] in made:
                continue
            for side in (-1, 1):
                dot = block.dots.get((end[1], side))
                if dot is not None:
                    dot.wired = end in wired
                    dot.set_state(dot.state)
        self._wired = wired  # a new block made its dots with `wired`

    def describe(self) -> str:
        """What the canvas shows, in one sentence (its accessible description)."""
        doc = self.store.doc
        if not doc.connectors:
            return S.CANVAS_EMPTY
        splices = sum(
            1
            for cid, c in doc.connectors.items()
            if c.get("style") == "simple" or doc.is_joint(cid)
        )
        text = S.CANVAS_CONTENT.format(
            connectors=len(doc.connectors) - splices, splices=splices, wires=len(self.wires)
        )
        if self._filter is not None:
            text += S.CANVAS_FILTERED.format(what=self._filter.text)
        return text

    @staticmethod
    def _end(pins: dict[str, set[str]], cid: str | None, pin: str | None) -> End | None:
        if cid is None or pin is None or cid not in pins:
            return None
        return (cid, pin) if pin in pins[cid] else None

    def _centre_x(self, cid: str) -> float:
        b = self.blocks[cid]
        return float(b.pos().x() + b.rect().width() / 2)

    def _route(self, key: WireKey) -> None:
        a, b = self._ends[key]
        item = self._items[key]
        path = QPainterPath()
        self._detoured.discard(key)
        if a is not None and b is not None:
            if a[0] == b[0]:
                sa = sb = 1
            else:
                sa = 1 if self._centre_x(b[0]) >= self._centre_x(a[0]) else -1
                sb = -sa
            pa = self.blocks[a[0]].dot(a[1], sa).scenePos()
            pb = self.blocks[b[0]].dot(b[1], sb).scenePos()
            dx = max(40.0, abs(pb.x() - pa.x()) / 2)
            c1, c2 = pa + QPointF(sa * dx, 0), pb + QPointF(sb * dx, 0)
            path.moveTo(pa)
            around = None if a[0] == b[0] else self._detour((a[0], b[0]), (pa, c1, c2, pb), sa)
            if around is None:
                path.cubicTo(c1, c2, pb)
            else:
                self._detoured.add(key)
                _lead_round(path, pa, pb, sa, around)
        else:
            end = a if a is not None else b
            assert end is not None
            pa = self.blocks[end[0]].dot(end[1], 1).scenePos()
            path.moveTo(pa)
            path.lineTo(pa + QPointF(STUB, 0))
            path.addEllipse(pa + QPointF(STUB, 0), 2.5, 2.5)
        item.prepareGeometryChange()
        item.setPath(path)

    # ---- wires led round splices and joints (R104 TPL-20) --------------------------------------
    def _joint_rects(self, skip: tuple[str, ...] = ()) -> list[QRectF]:
        return [QRectF(b.pos(), b.rect().size()) for b in self._joints if b.cid not in skip]

    def _joints_changed(self) -> bool:
        """Note the splice and joint blocks and where they stand; True when that changed."""
        self._joints = [b for b in self.blocks.values() if b.is_splice or b.is_joint]
        state = tuple(
            (b.cid, b.pos().x(), b.pos().y(), b.rect().width(), b.rect().height())
            for b in self._joints
        )
        changed = state != self._joint_state
        self._joint_state = state
        return changed

    def _detour(
        self, ends: tuple[str, str], curve: Curve, sa: int
    ) -> tuple[float, float, float] | None:
        """Where a wire between the blocks `ends` goes round the splices and joints that its
        curve would cross (a wire over a block reads as landing on its pins): the x where it
        leaves its line, the x where it comes back, and the y of its way through the columns of
        those blocks. The ways are the free spaces between two of them (or above or below them
        all), nearest first to where the wire would cross; the first way whose curves out and
        back in cross no other block is taken. A splice or joint that those curves would cross
        joins the blocks to go round. None when no splice or joint stands in its way."""
        if not self._joints:
            return None
        pa, pb = curve[0], curve[3]
        lo, hi = sorted((pa.x(), pb.x()))
        between = [
            r.adjusted(-CLEAR, -CLEAR, CLEAR, CLEAR)
            for r in self._joint_rects(ends)
            if lo < r.left() and r.right() < hi
        ]
        hit = [r for r in between if _curve_hits(curve, r)]
        if not hit:
            return None
        others = [
            QRectF(b.pos(), b.rect().size()).adjusted(-CLEAR, -CLEAR, CLEAR, CLEAR)
            for cid, b in self.blocks.items()
            if cid not in ends
        ]
        best: tuple[float, float, float] | None = None
        for _ in range(len(between)):  # each pass adds a splice or joint, or ends
            ways, band, xs = self._ways_round(hit, between, pa, pb, (lo, hi))
            first: list[QRectF] | None = None
            for y in ways:
                around = (*xs, y)
                blocked = [
                    r for r in others if r not in band and _round_hits(pa, pb, sa, around, r)
                ]
                if not blocked:
                    return around
                if first is None:
                    best, first = around, blocked
            grow = [r for r in first or () if r in between]
            if not grow:
                break  # only connectors stand in every way: the nearest way
            hit = band + grow
        return best

    @staticmethod
    def _ways_round(
        hit: list[QRectF],
        between: list[QRectF],
        pa: QPointF,
        pb: QPointF,
        span: tuple[float, float],
    ) -> tuple[list[float], list[QRectF], tuple[float, float]]:
        """The ways round the blocks `hit` (see `_detour`), nearest first; the blocks of their
        columns; the x where the wire leaves its line and where it comes back."""
        lo, hi = span
        left, right = min(r.left() for r in hit), max(r.right() for r in hit)
        band = [r for r in between if r.right() > left and r.left() < right]  # the columns
        left, right = min(r.left() for r in band), max(r.right() for r in band)
        spans: list[list[float]] = []  # the heights that the columns cover, joined
        for r in sorted(band, key=lambda r: r.top()):
            if spans and r.top() <= spans[-1][1]:
                spans[-1][1] = max(spans[-1][1], r.bottom())
            else:
                spans.append([r.top(), r.bottom()])
        ways = [spans[0][0] - DETOUR, spans[-1][1] + DETOUR]
        ways += [(upper[1] + lower[0]) / 2 for upper, lower in zip(spans, spans[1:], strict=False)]
        t = ((left + right) / 2 - pa.x()) / ((pb.x() - pa.x()) or 1.0)
        cross = pa.y() + t * (pb.y() - pa.y())  # where the straight wire meets the columns
        ways.sort(key=lambda w: (abs(w - cross), w))
        out = left - min(DETOUR, (left - lo) / 2)
        back = right + min(DETOUR, (hi - right) / 2)
        return ways, band, ((out, back) if pa.x() <= pb.x() else (back, out))

    def _reroute_round(self, cid: str) -> None:
        """A splice or joint block moved by hand: route the wires between two other blocks again
        that are led round a splice or joint now, or whose span covers the moved one."""
        self._joints_changed()
        block = self.blocks[cid]
        left, right = block.pos().x(), block.pos().x() + block.rect().width()
        for key, (a, b) in self._ends.items():
            if a is not None and b is not None and cid in (a[0], b[0]):
                continue  # `_block_moved` routes the wires of the block itself
            if key in self._detoured:
                self._route(key)
            elif a is not None and b is not None and a[0] != b[0]:
                xa, xb = sorted((self._centre_x(a[0]), self._centre_x(b[0])))
                if xa < right and left < xb:
                    self._route(key)

    def _note_block(self, cid: str) -> None:
        """Keep where the block of `cid` was and is now (none when it went) for the tags: a tag
        whose search looked at either area is placed again at the next full pass."""
        block = self.blocks.get(cid)
        new = None if block is None else _extent(block)
        old = self._extents.pop(cid, None)
        if new is not None:
            self._extents[cid] = new
        if old != new:
            self._tag_dirty.extend(r for r in (old, new) if r is not None)

    def _block_moved(self, cid: str) -> None:
        if self._placing:
            return  # `sync` routes the wires of the blocks it moved
        self._note_block(cid)
        block = self.blocks.get(cid)
        if block is not None and (block.is_splice or block.is_joint):
            self._reroute_round(cid)
        cables: set[str] = set()
        for key in self._at_block.get(cid, ()):
            if key in self._items:
                self._route(key)
                cables.add(key[0])
        if cables & set(self.cable_labels):
            self._place_cable_labels(cables)

    def _place_cable_labels(self, only: set[str] | None = None) -> None:
        """Put the name of each cable of two or more drawn wires on the middle of the cable, as a
        tag; remove the names of the others. `only`: place these cables only."""
        by_cable: dict[str, list[WireItem]] = {}
        for (cable, _w, _n), item in self._items.items():
            if only is None or cable in only:
                by_cable.setdefault(cable, []).append(item)
        if only is None:
            for cable in [c for c in self.cable_labels if len(by_cable.get(c, ())) < 2]:
                self._scene.removeItem(self.cable_labels.pop(cable))
                self._tag_keys.pop(cable, None)
                self._tag_spans.pop(cable, None)
        # the pin rows shown or hidden (zoom) change what the search finds: all tags again
        everywhere = self._tag_detail != self.detail
        dirty = self._tag_dirty
        self._grid = self._block_grid()
        for cable, items in by_cable.items():
            if len(items) < 2:
                continue
            label = self.cable_labels.get(cable)
            if label is None:
                label = CableTag(cable)
                label.setBrush(_brush("canvas.ink"))
                if self._font is not None:
                    label.setFont(self._font)
                label.setZValue(5)
                label.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
                label.setToolTip(S.FOUND_CABLE.format(cable=cable, n=len(items), shield=""))
                self._scene.addItem(label)
                self.cable_labels[cable] = label
            ends = []
            for item in items:
                path = item.path()
                first, last = path.elementAt(0), path.elementAt(path.elementCount() - 1)
                ends.append((first.x, first.y, last.x, last.y))
            key = (label.boundingRect().size().toTuple(), *ends)
            span = self._tag_spans.get(cable)
            if (
                everywhere
                or self._tag_keys.get(cable) != key
                or span is None
                or any(span.intersects(r) for r in dirty)
            ):
                place, self._tag_spans[cable] = self._tag_place(items, label.boundingRect())
                label.setPos(place)
                self._tag_keys[cable] = key
        if only is None:
            self._tag_dirty, self._tag_detail = [], self.detail

    def _block_grid(self) -> dict[tuple[int, int], list[QRectF]]:
        """The area of each block (`_extents`) in the cells of a grid that it touches: the tag
        search finds the blocks at a place without the wires there. The scene's index returned
        every wire in the place too, and a place in a channel of 20,000 wires between columns
        of blocks took seconds (REQ-PERF-01)."""
        grid: dict[tuple[int, int], list[QRectF]] = {}
        for rect in self._extents.values():
            for cell in _cells(rect):
                grid.setdefault(cell, []).append(rect)
        return grid

    def _tag_place(self, items: list[WireItem], box: QRectF) -> tuple[QPointF, QRectF]:
        """Where the tag of a cable goes: between its top and bottom wires at the middle of the
        wires, or further along them when a block is there (the tag hid pin labels: VIS-09).
        When the wires run inside blocks only, the tag goes above the cable. Also returns the
        area that the search looked at: the place stays the same while no block comes into it
        or leaves it."""
        span = QRectF()
        grid = self._grid

        def blocks_at(rect: QRectF) -> list[QRectF]:  # the grid of the blocks (`_block_grid`)
            nonlocal span
            span = span.united(rect)
            found: dict[int, QRectF] = {}
            for cell in _cells(rect):
                for r in grid.get(cell, ()):
                    if r.intersects(rect):
                        found[id(r)] = r
            return list(found.values())

        def at(t: float) -> QPointF:
            points = [i.path().pointAtPercent(t) for i in items]
            middle = QPointF(
                sum(p.x() for p in points) / len(points),
                (min(p.y() for p in points) + max(p.y() for p in points)) / 2,
            )
            return middle - QPointF(box.width() / 2, box.height() / 2)

        for step in (0, 1, -1, 2, -2, 3, -3, 4, -4, 5, -5, 6, -6, 7, -7, 8, -8):
            place = at(0.5 + step * 0.05)
            if not blocks_at(box.translated(place)):
                return place, span
        top = min(i.path().pointAtPercent(0.5).y() for i in items)
        place = QPointF(at(0.5).x(), top - box.height() - 2)
        for _ in self.blocks:  # above the blocks in the way (the gap is narrower than the tag)
            hit = blocks_at(box.translated(place))
            if not hit:
                break
            place.setY(min(r.top() for r in hit) - box.height() - 2)
        return place, span

    # ---- detail -------------------------------------------------------------------------------
    def _update_detail(self) -> None:
        """Hide the pin rows below `DETAIL_SCALE`, show them above."""
        detail = self.transform().m11() >= DETAIL_SCALE
        if detail != self.detail:
            self.detail = detail
            for block in self.blocks.values():
                block.rows.setVisible(detail)

    def paintEvent(self, event: QPaintEvent) -> None:
        self._update_detail()
        super().paintEvent(event)

    # ---- selection ----------------------------------------------------------------------------
    def _scene_selection(self) -> None:
        if self._syncing:
            return
        chosen = self._scene.selectedItems()
        blocks = {b.cid for b in chosen if isinstance(b, BlockItem)}
        wires = {(w.cable, w.wire) for w in chosen if isinstance(w, WireItem)}
        ids = [conn_id(cid) for cid in self.blocks if cid in blocks]
        if wires:
            ids += [wire_id(k[0], k[1]) for k in self._items if (k[0], k[1]) in wires]
        selection = self.store.selection
        shown = {s for s in selection if s.startswith(("conn:", "wire:"))}
        cables = {s[len("cable:") :] for s in selection if s.startswith("cable:")}
        if cables:
            shown |= {wire_id(k[0], k[1]) for k in self._items if k[0] in cables}
        if set(ids) == shown:  # e.g. Qt tells late about items of the last drawing
            return
        self.store.select(ids)

    def _show_selection(self, ids: list[str]) -> None:
        if self._held:  # the sync after `release` shows the selection
            self._stale = True
            return
        chosen = set(ids)
        pins = {(p[1], p[2]) for p in (split_id(i) for i in ids if i.startswith("pin:"))}
        cables = {split_id(i)[1] for i in ids if i.startswith("cable:")}
        self._syncing = True
        try:
            for item in self._scene.selectedItems():  # take away what is no longer chosen
                if isinstance(item, BlockItem):
                    keep = conn_id(item.cid) in chosen
                elif isinstance(item, WireItem):
                    keep = wire_id(item.cable, item.wire) in chosen or item.cable in cables
                else:
                    keep = False
                if not keep:
                    item.setSelected(False)
            for item_id in chosen:
                parts = split_id(item_id)
                if parts[0] == "conn" and parts[1] in self.blocks:
                    self.blocks[parts[1]].setSelected(True)
                elif parts[0] == "wire" and parts[2].isdigit():
                    for w in self._wire_items(parts[1], int(parts[2])):
                        w.setSelected(True)
            if cables:
                for w in self._items.values():
                    if w.cable in cables:
                        w.setSelected(True)
            for end in self._dot_selection - pins:
                for dot in self._dots(end):
                    if dot.state == "selected":
                        dot.set_state("normal")
            for end in pins:
                for dot in self._dots(end):
                    if dot.state == "normal":
                        dot.set_state("selected")
            self._dot_selection = pins
        finally:
            self._syncing = False

    def _wire_items(self, cable: str, wire: int) -> list[WireItem]:
        """The items of wire `cable:wire` (more than one when the wire is in more sets)."""
        out = []
        n = 0
        while (item := self._items.get((cable, wire, n))) is not None:
            out.append(item)
            n += 1
        return out

    def _dots(self, end: tuple[str, str]) -> list[PinDot]:
        block = self.blocks.get(end[0])
        if block is None:
            return []
        return [d for d in (block.dots.get((end[1], s)) for s in (-1, 1)) if d is not None]

    def _select_pin(self, dot: PinDot, add: bool) -> None:
        pid = pin_id(dot.cid, dot.pin)
        ids = self.store.selection if add else []
        ids = [i for i in ids if i != pid] if pid in ids else [*ids, pid]
        self.store.select(ids)
        self._show_selection(self.store.selection)

    # ---- wires --------------------------------------------------------------------------------
    def _begin_wire(self, dot: PinDot) -> None:
        self._cancel_wire()
        self._src = dot
        self._targets = [
            d for b in self.blocks.values() for d in b.dots.values() if d.end != dot.end
        ]
        for d in self._targets:
            d.set_state("target")
        self._temp = QGraphicsPathItem()
        self._temp.setPen(QPen(_c("canvas.target"), 2, Qt.PenStyle.DashLine))
        self._temp.setZValue(10)
        self._scene.addItem(self._temp)
        self._draw_temp(dot.scenePos())

    def _draw_temp(self, to: QPointF) -> None:
        if self._src is None or self._temp is None:
            return
        path = QPainterPath(self._src.scenePos())
        path.lineTo(to)
        self._temp.setPath(path)

    def _set_hover(self, dot: PinDot | None) -> None:
        if dot is self._hover:
            return
        if self._hover is not None and self._hover in self._targets:
            self._hover.set_state("target")
        self._hover = dot if dot in self._targets else None
        if self._hover is not None:
            self._hover.set_state("hover")

    def _cancel_wire(self) -> None:
        if self._temp is not None:
            if self._temp.scene() is self._scene:
                self._scene.removeItem(self._temp)
            self._temp = None
        for d in self._targets:
            d.set_state("normal")
        self._targets = []
        self._hover = None
        self._src = None
        self._armed = False

    def _stop_wire_mode(self) -> None:
        was = self._wire_mode
        self._wire_mode = False
        self.viewport().unsetCursor()
        if was:
            self.wire_mode_changed.emit(False)

    def _finish_wire(self, target: PinDot) -> None:
        assert self._src is not None
        a, b = self._src.end, target.end
        self._cancel_wire()  # wire mode stays for the next wire (UX-CANVAS-03)
        what = S.UNDO_ADD_WIRE_PINS.format(a=f"{a[0]}:{a[1]}", b=f"{b[0]}:{b[1]}")
        same = [
            f"{w.cable}:{w.wire}"
            for w in self.store.wires()
            if {(w.from_connector, str(w.from_pin)), (w.to_connector, str(w.to_pin))} == {a, b}
        ]
        made = self.store.apply_wiring(what, lambda d: d.add_wire(a, b))
        if made is not None:
            self.store.select([wire_id(*made)])
            ends = {"a": f"{a[0]}:{a[1]}", "b": f"{b[0]}:{b[1]}", "new": f"{made[0]}:{made[1]}"}
            # the result and what comes next, so that the mode is never a surprise (UX-CANVAS-03)
            added = S.WIRE_ADDED_NEXT if self._wire_mode else S.WIRE_ADDED
            self.store.message.emit(added.format(**ends))
            if same:  # parallel wires can be intended; say so, so that a slip is seen (AUD-55)
                parallel = S.WIRE_PARALLEL.format(wires=", ".join(same), **ends)
                more = S.WIRE_NEXT if self._wire_mode else ""
                self.store.message.emit(f"{parallel} {more}".strip())

    # ---- events -------------------------------------------------------------------------------
    def _item_at(self, pos: QPoint) -> QGraphicsItem | None:
        for item in self.items(pos):
            if item is self._temp:
                continue
            node: QGraphicsItem | None = item
            while node is not None:
                if isinstance(node, (PinDot, PinField, AddPinItem, BlockItem, WireItem)):
                    return node
                node = node.parentItem()
        return None

    def mousePressEvent(self, event: QMouseEvent) -> None:
        pos = event.position().toPoint()
        if event.button() == Qt.MouseButton.MiddleButton:
            self._pan = pos
            self.viewport().setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return
        if event.button() == Qt.MouseButton.LeftButton:
            item = self._item_at(pos)
            if self._src is not None and self._armed:  # the second click of wire mode
                if isinstance(item, PinDot) and item in self._targets:
                    self._finish_wire(item)
                else:
                    self._cancel_wire()
                event.accept()
                return
            if isinstance(item, PinDot):
                self._begin_wire(item)
                self._press_at = event.position()
                event.accept()
                return
            if isinstance(item, AddPinItem):
                cid = item.cid
                pin = self.store.apply(S.UNDO_ADD_PIN.format(cid=cid), lambda d: d.add_pin(cid))
                if pin is not None:
                    self.store.select([pin_id(cid, pin)])
                event.accept()
                return
            self._moves = {cid: b.pos() for cid, b in self.blocks.items()}
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        pos = event.position().toPoint()
        if self._pan is not None:
            delta = pos - self._pan
            self._pan = pos
            h, v = self.horizontalScrollBar(), self.verticalScrollBar()
            h.setValue(h.value() - delta.x())
            v.setValue(v.value() - delta.y())
            event.accept()
            return
        if self._src is not None:
            self._draw_temp(self.mapToScene(pos))
            item = self._item_at(pos)
            self._set_hover(item if isinstance(item, PinDot) else None)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        pos = event.position().toPoint()
        if event.button() == Qt.MouseButton.MiddleButton and self._pan is not None:
            self._pan = None
            if self._wire_mode:
                self.viewport().setCursor(Qt.CursorShape.CrossCursor)
            else:
                self.viewport().unsetCursor()
            event.accept()
            return
        if (
            self._src is not None
            and not self._armed
            and event.button() == Qt.MouseButton.LeftButton
        ):
            item = self._item_at(pos)
            moved = (event.position() - self._press_at).manhattanLength() > 4
            if isinstance(item, PinDot) and item in self._targets:
                self._finish_wire(item)
            elif not moved and isinstance(item, PinDot) and item.end == self._src.end:
                if self._wire_mode:
                    self._armed = True  # wait for the click on the second pin
                else:
                    src = self._src
                    self._cancel_wire()
                    self._select_pin(
                        src, bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier)
                    )
            else:
                self._cancel_wire()
            event.accept()
            return
        super().mouseReleaseEvent(event)
        before, self._moves = self._moves, None
        if before is None:
            return
        moved_to = {
            cid: QPointF(round(b.pos().x()), round(b.pos().y()))
            for cid, b in self.blocks.items()
            if cid in before and b.pos() != before[cid]
        }
        if moved_to:
            names = ", ".join(moved_to)
            # the blocks that the canvas placed keep their place too: the harness opens again
            # as the person saw it while they moved a block (R104 TPL-20)
            layout = self.store.doc.meta.layout
            kept = {
                cid: QPointF(round(b.pos().x()), round(b.pos().y()))
                for cid, b in self.blocks.items()
                if cid not in moved_to and cid not in layout and cid in self._auto
            }

            def move(d: HarnessDoc) -> None:
                for cid, p in (kept | moved_to).items():
                    d.meta.layout[cid] = Point(p.x(), p.y())

            self.store.apply(S.UNDO_MOVE.format(names=names), move)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        item = self._item_at(event.position().toPoint())
        if isinstance(item, PinField) and event.button() == Qt.MouseButton.LeftButton:
            self.edit_field(item)
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def edit_field(self, field: PinField) -> _InlineEditor:
        """Open the line editor on a pin name or a signal."""
        if self.editor is not None:
            self.editor.close_editor()
        editor = _InlineEditor(self, field)
        rect = self.mapFromScene(field.sceneBoundingRect()).boundingRect()
        editor.setGeometry(rect.adjusted(0, -2, 40, 2))
        editor.selectAll()
        editor.show()
        editor.setFocus()
        self.editor = editor
        return editor

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape and (self._src is not None or self._wire_mode):
            self.stop_wire()
            event.accept()
            return
        if event.key() == Qt.Key.Key_Escape and self.store.selection:  # (UX-CANVAS-09)
            self.store.select([])
            event.accept()
            return
        super().keyPressEvent(event)

    def wire_menu(self, pos: QPoint) -> QMenu | None:
        """The menu of the wire at `pos` (viewport coordinates), with `wire_actions`. The wire
        is selected first, unless it is in the selection already. None: no wire there."""
        item = self._item_at(pos)
        if not isinstance(item, WireItem) or not self.wire_actions:
            return None
        wid = wire_id(item.cable, item.wire)
        if wid not in self.store.selection:
            self.store.select([wid])
        menu = QMenu(self)
        menu.setAccessibleName(S.WIRE_MENU)
        for action in self.wire_actions:
            menu.addAction(action)
        return menu

    def block_menu(self, pos: QPoint) -> QMenu | None:
        """The menu of the block at `pos` (viewport coordinates), with `block_actions`; sets
        `menu_cid`. The block is selected first, unless it is in the selection already. None:
        no block there."""
        item = self._item_at(pos)
        while item is not None and not isinstance(item, BlockItem):
            item = item.parentItem()
        if not isinstance(item, BlockItem) or not self.block_actions:
            return None
        cid = conn_id(item.cid)
        if cid not in self.store.selection:
            self.store.select([cid])
        self.menu_cid = item.cid
        menu = QMenu(self)
        menu.setAccessibleName(S.CONNECTOR_MENU)
        for action in self.block_actions:
            menu.addAction(action)
        doc = self.store.doc
        if doc.connectors[item.cid].get("style") != "simple":  # a splice is one node already
            menu.addSeparator()
            self.joint_action.setChecked(doc.is_joint(item.cid))
            menu.addAction(self.joint_action)
        sides = doc.joint_sides(item.cid)
        if sides is not None:  # a solder joint of IN… and OUT… pins (R96)
            for (side, add), action in self.joint_pin_actions.items():
                fewer = len(sides[side == "output"]) > 1 and sum(map(len, sides)) > JOINT_MIN_PINS
                action.setEnabled(add or fewer)  # the doc refuses the rest with a message
                menu.addAction(action)
        if doc.meta.connector(item.cid).pigtail:  # a factory pigtail (R94)
            menu.addAction(self.pigtail_action)
        return menu

    def change_joint(self, cid: str, side: str, add: bool) -> str | None:
        """Add one input or output (`side`) to joint `cid`, or remove its last one, in one undo
        step (`hds.gui.commands.change_joint_pins`). Returns the pin, or None."""
        return change_joint_pins(self.store, cid, side, add)

    def _joint_pin(self, side: str, add: bool) -> None:
        if self.menu_cid is not None:
            self.change_joint(self.menu_cid, side, add)

    def set_joint(self, cid: str, on: bool) -> bool:
        """Treat connector `cid` as a solder joint (`on`: all its pins are one node) or as a
        connector again, in one undo step. True when it changed."""
        kind = "solder" if on else None
        what, done = (
            (S.UNDO_SET_JOINT, S.SET_JOINT_DONE) if on else (S.UNDO_UNSET_JOINT, S.UNSET_JOINT_DONE)
        )

        def edit(d: HarnessDoc) -> bool:
            d.set_joint(cid, kind)
            return True

        if self.store.apply(what.format(cid=cid), edit) is None:
            return False
        self.store.message.emit(done.format(cid=cid))
        return True

    def _pigtail_chosen(self) -> None:
        if self.menu_cid is not None:
            apply_pigtail_colours(self.store, self.menu_cid)

    def _joint_toggled(self, on: bool) -> None:
        if self.menu_cid is not None:
            self.set_joint(self.menu_cid, on)

    def contextMenuEvent(self, event: QContextMenuEvent) -> None:
        menu = self.wire_menu(event.pos()) or self.block_menu(event.pos())
        if menu is None:
            super().contextMenuEvent(event)
            return
        try:
            menu.exec(event.globalPos())
        finally:
            self.menu_cid = None
            menu.deleteLater()
        event.accept()

    def wheelEvent(self, event: QWheelEvent) -> None:
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            factor = 1.15 ** (event.angleDelta().y() / 120)
            scale = self.transform().m11() * factor
            if 0.1 <= scale <= 4:
                self.scale(factor, factor)
                self._update_detail()
            event.accept()
            return
        super().wheelEvent(event)
