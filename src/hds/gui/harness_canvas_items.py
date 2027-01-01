# SPDX-License-Identifier: GPL-3.0-only
"""The items of the Harness tab canvas (`hds.gui.harness_canvas`): the sizes, the pin dots and
fields, the block of a connector and its label, the wire, the cable tag, the inline editor of a
pin, and the geometry that tests a wire against a block (roadmap R108)."""

from __future__ import annotations

from collections.abc import Collection, Mapping
from typing import TYPE_CHECKING, Any, NamedTuple

from PySide6.QtCore import QEvent, QPointF, QRectF, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QFontMetricsF,
    QKeyEvent,
    QPainter,
    QPainterPath,
    QPainterPathStroker,
    QPen,
)
from PySide6.QtWidgets import (
    QGraphicsEllipseItem,
    QGraphicsItem,
    QGraphicsPathItem,
    QGraphicsRectItem,
    QGraphicsSimpleTextItem,
    QLineEdit,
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
    pin_id,
)
from hds.gui.theme import current_theme
from hds.gui.theme.tokens import RADIUS_CONTROL
from hds.yaml_writer import HarnessDoc

if TYPE_CHECKING:
    from hds.gui.harness_canvas_base import CanvasBase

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
        canvas: CanvasBase,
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
        self._type = str(c["type"]) if show_type else None  # in the title
        self._splice_type = c.get("type") if self.is_splice else None  # in the tooltip
        title = self._title(cid)
        title_w = QFontMetricsF(bold).horizontalAdvance(title) + 20
        if self.is_splice:
            self._body_w = 60.0  # the width without the title
            pin_w = 0.0
        else:
            pin_w = max(fm.horizontalAdvance(p) for p in pins) + 14 if pins else 20.0
            sig_w = max([fm.horizontalAdvance(s) for s in signals.values()] + [40.0]) + 14
            self._body_w = max(130.0, pin_w + sig_w + 16)
        self._pin_w = pin_w
        self._bare_w = self._body_w  # the width without the title and the label
        self._body_w = self._labelled_w(label, fm)
        width = max(self._body_w, title_w)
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
        head = self.head_item = QGraphicsSimpleTextItem(title, self)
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
        self.add_pin: AddPinItem | None = None
        if not fixed:
            self.add_pin = AddPinItem(
                self, QRectF(8, top0 + len(pins) * ROW, width - 16, ROW), font
            )

    def _title(self, cid: str) -> str:
        return cid if self._type is None else f"{cid}  {self._type}"

    def _labelled_w(self, label: str, fm: QFontMetricsF) -> float:
        """The width without the title: the block grows to show its label, up to LABEL_WIDTH."""
        if not label:
            return self._bare_w
        return max(self._bare_w, min(fm.horizontalAdvance(label) + 20, LABEL_WIDTH))

    def rename(self, cid: str, label: str | None = None) -> bool:
        """Show the block as the block of `cid`, the new name of its connector, with its label
        `label` (None: the label stays), when it keeps its width: the same items as a block made
        for `cid` (R232: a rename of a connector of 1,244 pins made its block and routed its
        wires again, 0.3 s of each Enter; LAG3-03: also when its label names it). False, with
        nothing changed, when the label line comes or goes (another height). Another width
        moves the right dots and widens the signal fields and the "+ pin" row, as a block made
        for `cid` has them; its wires are routed again (`CanvasSync._rename_block`)."""
        label = self.label if label is None else label
        if bool(label) != bool(self.label):  # the label line comes or goes: another height
            return False
        title = self._title(cid)
        label_item = self.label_item
        body_w = self._body_w
        if label_item is not None:
            body_w = self._labelled_w(label, QFontMetricsF(label_item.font()))
        width = max(body_w, QFontMetricsF(self.head_item.font()).horizontalAdvance(title) + 20)
        if width != self.rect().width():
            self._set_width(width)
        self.cid = cid
        self.head_item.setText(title)
        if self._splice_type:
            self.setToolTip(f"{cid}: {self._splice_type}")
        if label_item is not None:
            fm = QFontMetricsF(label_item.font())
            label_item.setText(fm.elidedText(label, Qt.TextElideMode.ElideMiddle, width - 20))
            self.setToolTip(S.BLOCK_LABEL_TIP.format(label=label))
        self._body_w, self.label = body_w, label
        self.key = (*self.key[:5], label)
        for dot in self.dots.values():
            dot.cid = cid
            dot.setToolTip(f"{cid}:{dot.pin}")
            if dot.state != "normal":  # a new block shows no pin as selected or as a target
                dot.set_state("normal")
        for fields in self.fields.values():
            for field in fields:
                field.cid = cid
        if self.add_pin is not None:
            self.add_pin.cid = cid
        return True

    def _set_width(self, width: float) -> None:
        """The block `width` wide, its items placed as `__init__` places them."""
        rect = self.rect()
        self.setRect(QRectF(0, 0, width, rect.height()))
        for fields in self.fields.values():
            signal = fields[1]
            r = signal.rect()
            signal.setRect(QRectF(r.left(), r.top(), width - 16 - self._pin_w, r.height()))
        for (_pin, side), dot in self.dots.items():
            if side == 1:
                dot.setPos(QPointF(width, dot.pos().y()))
        if self.add_pin is not None:
            r = self.add_pin.rect()
            self.add_pin.setRect(QRectF(r.left(), r.top(), width - 16, r.height()))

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
SELECTED_HALO_WIDTH = 18  # px: the band 9 px on each side, wider than the dashed outline (10)


class WireItem(QGraphicsPathItem):
    """One wire, drawn in its WireViz colour (grey when it has none)."""

    def __init__(self, cable: str, wire: int, colours: list[QColor], tip: str) -> None:
        super().__init__()
        self.cable = cable
        self.wire = wire
        self.colours = colours
        self.look: WireLook | None = None  # what the canvas drew it from (see `sync`)
        # `paint` draws with its own pens. This pen only sets the bounding box: the path and
        # the band of a selected wire around it, plus 1 px (Qt keeps the box; no call into
        # Python for it at each paint).
        self.setPen(QPen(Qt.GlobalColor.transparent, SELECTED_HALO_WIDTH + 2))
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
            stroker.setCapStyle(Qt.PenCapStyle.RoundCap)
            # a pale accent band under the dashes, wider than them: the dashes alone were hard
            # to see on a white (WH) wire (VIS-23), and a band only as wide as the dashes still
            # was beside wires that run side by side (VIS10-11); a pale wide band does not look
            # like a blue wire (AUD-63)
            stroker.setWidth(SELECTED_HALO_WIDTH)
            band = stroker.createStroke(path).simplified()
            halo = QColor(_c("accent"))  # a copy: the colour of `_c` is shared
            halo.setAlpha(SELECTED_HALO_ALPHA)
            painter.fillPath(band, halo)
            stroker.setWidth(10)
            outline = stroker.createStroke(path).simplified()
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

    def __init__(self, canvas: CanvasBase, field: PinField) -> None:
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

    def event(self, event: QEvent) -> bool:
        """Tab and Shift+Tab keep the text, as Enter does, and go back to the canvas: they are
        not the Next connector key of the canvas around the editor (R109)."""
        tab = isinstance(event, QKeyEvent) and event.key() in (Qt.Key.Key_Tab, Qt.Key.Key_Backtab)
        if tab and event.type() == QEvent.Type.ShortcutOverride:
            event.accept()
            return True
        if tab and event.type() == QEvent.Type.KeyPress:
            self.commit()
            return True
        return super().event(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.close_editor()
            return
        super().keyPressEvent(event)
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            event.accept()  # the canvas must not take it as "to the Inspector" (R109)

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
