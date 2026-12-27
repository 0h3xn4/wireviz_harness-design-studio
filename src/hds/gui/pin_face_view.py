# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The pin face of a connector in the Inspector (roadmap R101).

`FacePanel` sits in the Inspector of one connector (after its notes) and of the pins of one
connector (on top). It reads the sidecar `rows` of the connector (`hds.pin_rows`); the places of
the pins come from `hds.pin_face`, which the PDF of the connection overview (R102) draws too.

- A connector with rows: a choice **View** (Mating face, pin side / Mating face, socket side /
  Wire side) and the picture `PinFaceView`. The picture paints its own title, which names the
  connector and its insert ("J1 (socket insert)"); the side is the choice right above it, and
  the accessible description names it too (visual audit 4 VIS4-26: the title repeated it). Each
  pin is a circle with its pin name, filled in the colour of its group (`hds.pin_face.group_of`):
  the role class of its net in the colour of that class, the same as in the connection overview
  (`class.power`, `class.return`, `class.signal`, `class.shield`; `pin_classes`), else its signal
  name in a colour of the face palette, else the neutral fill. A palette colour is never given
  twice: the signal names past the end of the palette share one legend entry, a neutral fill
  with a dashed outline, and the tooltip names the signal of each pin (VIS4-03: the colours
  repeated and followed the order of the pins, so blue was power on one connector and a sense
  line on the next). A pin without a wire is hollow. Beside each pin a small mark repeats its
  group without colour (A11Y-04, A11Y-08): the letter of its role class (P power, R return, S
  signal, SH shield, as on the overview PDF), the number of its signal group, or `?` for a
  wired pin with neither. A legend line names the groups with their marks.
  Hover a pin: pin, signal, role, its colour class and far end(s). Click a pin: it is selected
  (the Harness tab marks it, and the Inspector shows its fields with this face on top);
  Ctrl+click adds it to the selection or takes it out. The selected pins are ringed in the
  accent colour. By keyboard (A11Y-07): Tab gives the picture the focus, the arrow keys move a
  dashed focus ring from pin to pin, the status bar and the accessible description say the
  pin as its tooltip does, and Enter shows the pin's row in the Pins table of the Inspector
  (when the Inspector shows a pin, Enter selects that pin).
- The insert comes from the WireViz subtype (`hds.pin_face.insert_of`: female, socket,
  receptacle or F is a socket insert; male, pin, plug or M a pin insert, any case; WireViz has
  no gender field). The view first shows the connector's own mating face. When the subtype names
  neither, the insert is not known: the title says "insert not known: set the subtype", the
  view shows the rows as written (the pin face) or the socket face, and the wire side (which
  needs the insert) cannot be chosen. The choice is remembered (QSettings `pin_face/view`)
  relative to the insert: "own mating face", "mating partner's face" or "wire side", so a
  socket connector still opens on its socket face after a pin connector was shown on its pin face.
- A connector without rows: the line "No face rows given" and the button "Set rows…", which goes
  to the field Pin rows of the connector (the one place where rows are typed, with its check of
  the text form; one undo step). Nothing guesses rows.

The panel only reads the document; the click changes only the selection of the store."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, NamedTuple

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QFocusEvent,
    QFont,
    QFontInfo,
    QFontMetricsF,
    QHelpEvent,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QPen,
    QStandardItemModel,
)
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

from hds.gui import recent
from hds.gui import strings as S
from hds.gui.a11y import say_description, status_hushed
from hds.gui.commands import DocStore, pin_id, split_id
from hds.gui.lookup import auto_role
from hds.gui.theme import current_theme, mark
from hds.gui.theme.tokens import FACE_TOKENS, contrast
from hds.overview import CLASS_MARKS, UNKNOWN, net_classes, role_class
from hds.pin_face import (
    ROLE_CLASSES,
    SIDES,
    Face,
    Group,
    Insert,
    Side,
    face_places,
    group_of,
    group_slots,
    insert_of,
)
from hds.pin_rows import RowLayout, natural_key

if TYPE_CHECKING:
    from hds.adapter import WireView

#: The QSettings key of the remembered view: `own`, `partner` or `wire`.
VIEW_KEY = "pin_face/view"
VIEWS = ("own", "partner", "wire")
PIN_SHARE = 0.42  # the radius of a pin, in pitches
MARK_SHARE = 0.34  # the letter of the mark beside a pin, in pitches (as on the overview PDF)
MARK_AT = 0.36  # the mark sits this far right and down of the pin centre, in pitches
MAX_PITCH_LINES = 2.6  # the largest pitch, in lines of the base font
RING_SHARE = 0.28  # the ring of a pin with no wire, in parts of its radius
LEGEND_SHARE = 0.42  # the radius of a legend symbol, in lines of the legend font


class Look(NamedTuple):
    """How a pin (or the legend symbol of its kind) is drawn: the pen of its outline, its fill
    and the radius of the circle that the pen strokes."""

    pen: QPen
    brush: QColor
    radius: float


def view_of(side: Side, insert: Insert) -> str:
    """The remembered view of a side: `own` (the mating face of the connector's own insert),
    `partner` (the mating face of the other insert) or `wire`."""
    if side == "wire_side":
        return "wire"
    own = "socket_face" if insert == "socket" else "pin_face"
    return "own" if side == own else "partner"


def side_of(view: str, insert: Insert) -> Side:
    """The side of a remembered view for a connector with `insert` (an unknown view: own)."""
    if view == "wire":
        return "wire_side"
    own: Side = "socket_face" if insert == "socket" else "pin_face"
    if view == "partner":
        return "pin_face" if own == "socket_face" else "socket_face"
    return own


NEUTRAL = "canvas.splice"  # the fill of a pin with no colour of its own


def _wire_order(w: WireView) -> tuple[object, ...]:
    """The order in which the connection overview reads the wires (`hds.overview`)."""
    return (natural_key(w.cable), w.wire == "s", natural_key(w.wire))


def pin_classes(store: DocStore, cid: str) -> dict[str, str]:
    """The role class of each pin of connector `cid`, as the connection overview (R102) colours
    it: a pin with a wire has the class of its net (`hds.overview.net_classes`, which may be
    `unknown`), a pin without a wire the class of its stated role. Read through the adapter;
    while the harness cannot be read (an edit half done), the stated roles alone."""
    from hds.adapter import HarnessError, view_of
    from hds.meta import MetaError

    doc = store.doc
    stated = {p: role_class(doc.meta.pin(cid, p).role) for p in doc.pins(cid)}
    out: dict[str, str] = {}
    try:
        view = view_of(doc.wireviz_data(), doc.meta)
        wires = sorted(view.wires(), key=_wire_order)
        classes = net_classes(view, wires)
    except (HarnessError, MetaError, OSError, ValueError):
        wires, classes = [], {}
    for w in wires:
        for c, p in ((w.from_connector, w.from_pin), (w.to_connector, w.to_pin)):
            if c == cid and p is not None:
                out.setdefault(str(p), classes[w.id])
    for p, k in stated.items():
        if k is not None:
            out.setdefault(p, k)
    return out


def remembered_view() -> str:
    value = recent.settings().value(VIEW_KEY, "own")
    return value if isinstance(value, str) and value in VIEWS else "own"


@dataclass(frozen=True)
class PinInfo:
    """What the picture shows of one pin."""

    group: Group | None
    wired: bool
    tip: str


class PinFaceView(QWidget):
    """The picture of one face: title, pins and legend. It scales with its width (the height
    follows: `heightForWidth`) and never asks for more width than the panel has.

    The keyboard (A11Y-07): it takes the focus by Tab and by a click; the arrow keys move a
    focus ring between the pins (left and right in reading order, up and down to the nearest
    pin of the row above or below), the accessible description and the status bar say the
    tooltip text of the pin, and Enter asks for the pin's row in the Pins table
    (`pin_entered`). Each pin carries a mark beside it (A11Y-04, A11Y-08): the letter of its
    role class (`hds.overview.CLASS_MARKS`), the number of its signal group, or `?` for a wired
    pin with neither; the legend says the same marks."""

    pin_clicked = Signal(str, bool)  # the pin, and True for Ctrl+click (add or take out)
    pin_entered = Signal(str)  # Enter on the pin with the focus ring
    message = Signal(str)  # a line for the status bar (the pin with the focus ring)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.face: Face | None = None
        self.title = ""
        self.pins: dict[str, PinInfo] = {}
        self.slots: dict[Group, int | None] = {}
        self.numbers: dict[Group, int] = {}  # the number of each signal group (A11Y-08)
        self.selected: set[str] = set()
        self.current: str | None = None  # the pin with the focus ring
        self.description = ""
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)
        policy = QSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)
        self.setObjectName("inspector_face_picture")

    def set_face(
        self, face: Face, title: str, pins: dict[str, PinInfo], description: str = ""
    ) -> None:
        self.face, self.title, self.pins = face, title, pins
        groups = [pins[p.pin].group for p in face.places]
        self.slots = group_slots(groups, len(FACE_TOKENS))
        self.numbers = {g: n for n, g in enumerate(self.slots, 1)}
        self.description = description or title
        if self.current not in pins:
            self.current = None
        self._describe()
        self.updateGeometry()
        self.update()

    # ---- the marks and the keyboard -----------------------------------------------------------
    def mark_of(self, pin: str) -> str:
        """The mark beside a pin: the letter of its role class, the number of its signal group,
        `?` for a wired pin with no group, "" for a pin with no wire and no group."""
        info = self.pins.get(pin)
        if info is None:
            return ""
        if info.group is None:
            return CLASS_MARKS[UNKNOWN] if info.wired else ""
        if info.group.kind == "role":
            return CLASS_MARKS[info.group.name]
        return str(self.numbers.get(info.group, ""))

    def reading_order(self) -> list[str]:
        """The pins top down, each row left to right, as the picture shows them."""
        if self.face is None:
            return []
        return [p.pin for p in sorted(self.face.places, key=lambda p: (p.y, p.x))]

    def _next(self, key: int) -> str | None:
        order = self.reading_order()
        if not order:
            return None
        if self.current not in order:
            return order[0]
        at = order.index(self.current)
        if key == Qt.Key.Key_Right:
            return order[min(at + 1, len(order) - 1)]
        if key == Qt.Key.Key_Left:
            return order[max(at - 1, 0)]
        assert self.face is not None
        places = {p.pin: p for p in self.face.places}
        here = places[self.current]
        up = key == Qt.Key.Key_Up
        rows = [p for p in places.values() if (p.y < here.y - 0.25 if up else p.y > here.y + 0.25)]
        if not rows:
            return self.current
        return min(rows, key=lambda p: (abs(p.y - here.y), abs(p.x - here.x), p.x)).pin

    def set_current(self, pin: str | None, *, quiet: bool = False) -> None:
        """Put the focus ring on `pin` (None: no ring) and say it (`quiet`: the focus comes in,
        and its event reads the description: no announcement too, A11YWIN-07)."""
        self.current = pin if pin in self.pins else None
        self._describe(quiet=quiet)
        if self.current is not None:
            if self.hasFocus():  # its description says the pin; the status bar shows it only
                with status_hushed():  # (A11Y3-05: each pin was said twice)
                    self.message.emit(self.status_text())
            else:
                self.message.emit(self.status_text())
        self.update()

    def status_text(self) -> str:
        """The line of the pin with the focus ring: its tooltip text, its place, the key."""
        if self.current is None:
            return S.FACE_KEYS
        order = self.reading_order()
        tip = "; ".join(self.pins[self.current].tip.splitlines())
        at = order.index(self.current) + 1 if self.current in order else 0
        return S.FACE_FOCUS_AT.format(tip=tip, at=at, of=len(order))

    def _describe(self, *, quiet: bool = False) -> None:
        """The side and the title; with a focus ring, the pin as its tooltip says it too. On
        Windows a new pin is also announced while the face has the focus (A11YWIN-02: the
        arrows were silent with NVDA; the status bar stays hushed, A11Y3-05): the pin alone,
        the side and connector are heard with the focus (A11YWIN-10)."""
        if self.current is None:
            say_description(self, self.description, quiet=quiet)
        else:
            line = self.status_text()
            say_description(self, f"{self.description}. {line}", spoken=line, quiet=quiet)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802 (Qt name)
        key = event.key()
        if key in (Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Up, Qt.Key.Key_Down):
            self.set_current(self._next(key))
            event.accept()
            return
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and self.current is not None:
            self.pin_entered.emit(self.current)
            event.accept()
            return
        super().keyPressEvent(event)

    def focusInEvent(self, event: QFocusEvent) -> None:  # noqa: N802 (Qt name)
        super().focusInEvent(event)
        if self.current is None:
            order = self.reading_order()
            first = [p for p in order if p in self.selected] or order
            self.set_current(first[0] if first else None, quiet=True)
        else:
            self.update()

    def focusOutEvent(self, event: QFocusEvent) -> None:  # noqa: N802 (Qt name)
        super().focusOutEvent(event)
        self.update()  # the ring shows only while the picture has the focus

    def set_selected(self, pins: set[str]) -> None:
        self.selected = set(pins)
        self.update()

    # ---- geometry -----------------------------------------------------------------------------
    def _pad(self) -> float:
        return float(current_theme().space(4))

    def _title_font(self) -> QFont:
        return current_theme().font("base", weight=600)

    def _legend_font(self) -> QFont:
        return current_theme().font("small")

    def _title_rect(self, width: float) -> QRectF:
        fm = QFontMetricsF(self._title_font())
        room = QRectF(0, 0, max(width, 1.0), 1e6)
        flags = int(Qt.TextFlag.TextWordWrap)
        return fm.boundingRect(room, flags, self.title)

    def _pitch(self, width: float) -> float:
        if self.face is None:
            return 0.0
        largest = QFontMetricsF(current_theme().font("base")).height() * MAX_PITCH_LINES
        room = max(width - 2 * self._pad(), 1.0)
        return max(min(largest, room / (self.face.width + 1)), 1.0)

    def swatch(self, group: Group | None) -> tuple[str, bool]:
        """The fill token of a group and whether its outline is dashed: the class colour of a
        role, the palette colour of a signal name, the neutral fill with a dashed outline for a
        signal name past the end of the palette, the neutral fill for no group."""
        if group is None:
            return NEUTRAL, False
        if group.kind == "role":
            return f"class.{group.name}", False
        slot = self.slots.get(group)
        return (NEUTRAL, True) if slot is None else (FACE_TOKENS[slot], False)

    def legend_items(self) -> list[tuple[str, bool, str, bool]]:
        """(fill token, dashed, text, hollow) of each legend entry: the role classes in the
        order of the overview, the signal names with a palette colour, the other signal names
        in one entry, no group (a wired pin with no role or signal; a pin with no wire is the
        hollow entry), hollow. Each symbol is drawn as the pins it names (`legend_look`,
        visual audit 5 VIS5-08), so no two entries share a fill and an outline."""
        groups = {info.group for info in self.pins.values()}

        def marked(mark: str, text: str) -> str:
            return S.FACE_LEGEND_MARK.format(mark=mark, text=text) if mark else text

        items = [
            (f"class.{k}", False, marked(CLASS_MARKS[k], S.FACE_LEGEND_ROLES[k]), False)
            for k in ROLE_CLASSES
            if Group("role", k) in groups
        ]
        named = [(g, n) for g, n in self.slots.items()]
        items += [
            (FACE_TOKENS[n], False, marked(str(self.numbers[g]), g.name), False)
            for g, n in named
            if n is not None
        ]
        others = ", ".join(marked(str(self.numbers[g]), g.name) for g, n in named if n is None)
        if others:
            items.append((NEUTRAL, True, S.FACE_LEGEND_OTHER.format(names=others), False))
        if any(i.group is None and i.wired for i in self.pins.values()):
            items.append((NEUTRAL, False, marked(CLASS_MARKS[UNKNOWN], S.FACE_LEGEND_NONE), False))
        if any(not info.wired for info in self.pins.values()):
            items.append((NEUTRAL, False, S.FACE_LEGEND_HOLLOW, True))
        return items

    def _legend_layout(self, width: float, top: float) -> tuple[list[tuple[QRectF, int]], float]:
        """The rectangle of each legend entry (swatch and text) and the bottom of the legend."""
        fm = QFontMetricsF(self._legend_font())
        line = fm.height()
        gap = float(current_theme().space(8))
        x, y = 0.0, top
        out: list[tuple[QRectF, int]] = []
        for k, (_, _, text, _) in enumerate(self.legend_items()):
            w = line + fm.horizontalAdvance(" ") + fm.horizontalAdvance(text)
            w = min(w, max(width, line))  # a longer entry is cut with "…" (its tooltip names it)
            if x > 0 and x + w > width:
                x, y = 0.0, y + line
            out.append((QRectF(x, y, w, line), k))
            x += w + gap
        return out, (y + line if out else top)

    def _legend_top(self, width: float) -> float:
        _, pitch, top, _ = self._layout(width)
        rows = self.face.height if self.face is not None else 0.0
        return top + (rows + 1) * pitch + 3 * self._pad()

    def legend_symbol(self, k: int) -> tuple[QPointF, float]:
        """The centre and the radius of the symbol of legend entry `k`."""
        width = float(self.width())
        fm = QFontMetricsF(self._legend_font())
        radius = fm.height() * LEGEND_SHARE
        for rect, n in self._legend_layout(width, self._legend_top(width))[0]:
            if n == k:
                return QPointF(rect.x() + fm.height() / 2, rect.center().y()), radius
        raise IndexError(k)

    def _layout(self, width: float) -> tuple[QRectF, float, float, float]:
        """The title rectangle, the pitch, the top of the face and the total height."""
        title = self._title_rect(width)
        pitch = self._pitch(width)
        top = title.height() + self._pad()
        face_h = ((self.face.height if self.face else 0.0) + 1) * pitch + 2 * self._pad()
        _, bottom = self._legend_layout(width, top + face_h + self._pad())
        return title, pitch, top, bottom

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        return int(self._layout(float(width))[3]) + 1

    def sizeHint(self) -> QSize:
        width = current_theme().space(32) * 8
        return QSize(width, self.heightForWidth(width))

    def minimumSizeHint(self) -> QSize:
        return QSize(current_theme().space(32) * 2, self.heightForWidth(self.width() or 240))

    def _centres(self) -> dict[str, QPointF]:
        if self.face is None:
            return {}
        width = float(self.width())
        _, pitch, top, _ = self._layout(width)
        left = (width - self.face.width * pitch) / 2
        y0 = top + self._pad() + pitch / 2
        return {p.pin: QPointF(left + p.x * pitch, y0 + p.y * pitch) for p in self.face.places}

    def pin_at(self, pos: QPointF) -> str | None:
        """The pin under the point (within its circle), or None."""
        radius = self._pitch(float(self.width())) * PIN_SHARE
        for pin, c in self._centres().items():
            if (c.x() - pos.x()) ** 2 + (c.y() - pos.y()) ** 2 <= radius * radius:
                return pin
        return None

    def centre_of(self, pin: str) -> QPointF | None:
        return self._centres().get(pin)

    # ---- painting -----------------------------------------------------------------------------
    def fill_of(self, pin: str) -> str:
        """The fill token of a pin (see `swatch`)."""
        info = self.pins.get(pin)
        return self.swatch(info.group if info is not None else None)[0]

    @staticmethod
    def _pen(colour: QColor, width: float, dashed: bool) -> QPen:
        pen = QPen(colour, width)
        if dashed:
            pen.setStyle(Qt.PenStyle.DashLine)
        return pen

    def _look(self, token: str, dashed: bool, wired: bool, radius: float) -> Look:
        """A pin of the fill `token` with a wire: filled, a thin ink outline (dashed for a
        signal name past the end of the palette); without a wire: hollow, a thick ring of its
        colour (grey for no group) on the paper."""
        theme = current_theme()
        if not wired:
            ring = max(radius * RING_SHARE, 1.5)
            edge = token if token != NEUTRAL else "wire.none"
            pen = self._pen(theme.color(edge), ring, dashed)
            return Look(pen, theme.color("canvas.block"), radius - ring / 2)
        pen = self._pen(theme.color("canvas.ink"), 1.5 if dashed else 1.0, dashed)
        return Look(pen, theme.color(token), radius)

    def pin_look(self, pin: str, radius: float) -> Look:
        """How `pin` is drawn at `radius` (see `_look`)."""
        info = self.pins.get(pin)
        token, dashed = self.swatch(info.group if info is not None else None)
        return self._look(token, dashed, info is None or info.wired, radius)

    def legend_look(self, k: int, radius: float) -> Look:
        """How the symbol of legend entry `k` is drawn at `radius`: as the pins it names
        (VIS5-08: "no role or signal" and "hollow: no wire" were the same small circle)."""
        token, dashed, _text, hollow = self.legend_items()[k]
        return self._look(token, dashed, not hollow, radius)

    def _ink_on(self, token: str) -> str:
        """The text colour on a fill: ink or block, whichever reads better."""
        tokens = current_theme().tokens
        fill = tokens[token]
        ink = contrast(fill, tokens["canvas.ink"])
        block = contrast(fill, tokens["canvas.block"])
        return "canvas.ink" if ink >= block else "canvas.block"

    def _pin_font(self, radius: float) -> QFont:
        """The mono caption font, made smaller until the longest pin name fits in a pin."""
        font = current_theme().font("caption", mono=True)
        names = [p.pin for p in self.face.places] if self.face else []
        fm = QFontMetricsF(font)
        longest = max((fm.horizontalAdvance(n) for n in names), default=1.0)
        scale = min(1.7 * radius / max(longest, 1.0), 1.5 * radius / fm.height(), 1.0)
        font.setPixelSize(max(int(QFontInfo(font).pixelSize() * scale), 1))
        return font

    def paintEvent(self, event: QPaintEvent) -> None:
        theme = current_theme()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        width = float(self.width())
        title, pitch, top, _ = self._layout(width)
        painter.setFont(self._title_font())
        painter.setPen(theme.color("text.primary"))
        painter.drawText(
            QRectF(0, 0, width, title.height()), int(Qt.TextFlag.TextWordWrap), self.title
        )
        if self.face is None:
            return
        radius = pitch * PIN_SHARE
        centres = self._centres()
        # the insert: a rounded outline (a circle for rings) around the pins
        pad = self._pad()
        xs = [c.x() for c in centres.values()]
        ys = [c.y() for c in centres.values()]
        shell = QRectF(
            min(xs) - pitch / 2 - pad / 2,
            min(ys) - pitch / 2 - pad / 2,
            max(xs) - min(xs) + pitch + pad,
            max(ys) - min(ys) + pitch + pad,
        )
        painter.setPen(QPen(theme.color("border.strong"), 1.5))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        if self.face.rings:
            side = max(shell.width(), shell.height())
            painter.drawEllipse(shell.center(), side / 2, side / 2)
        else:
            painter.drawRoundedRect(shell, pitch / 3, pitch / 3)
        painter.setFont(self._pin_font(radius))
        ring = max(radius * RING_SHARE, 1.5)
        for pin, c in centres.items():
            info = self.pins.get(pin)
            token, _dashed = self.swatch(info.group if info is not None else None)
            look = self.pin_look(pin, radius)  # hollow: a ring of the group colour
            painter.setPen(look.pen)
            painter.setBrush(look.brush)
            painter.drawEllipse(c, look.radius, look.radius)
            wired = info is None or info.wired
            text = self._ink_on(token) if wired else "canvas.ink"
            if pin in self.selected:
                painter.setPen(QPen(theme.color("accent"), max(radius * 0.22, 2.0)))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawEllipse(c, radius + ring, radius + ring)
            if pin == self.current and self.hasFocus():  # the focus ring of the keyboard
                painter.setPen(self._pen(theme.color("focus"), max(radius * 0.16, 2.0), True))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawEllipse(c, radius + 2.2 * ring, radius + 2.2 * ring)
            painter.setPen(theme.color(text))
            box = QRectF(c.x() - radius, c.y() - radius, 2 * radius, 2 * radius)
            painter.drawText(box, int(Qt.AlignmentFlag.AlignCenter), pin)
        self._paint_marks(painter, centres, pitch)
        self._paint_legend(painter, width, self._legend_top(width))

    def mark_rect(self, centre: QPointF, pitch: float, mark: str) -> QRectF:
        """The frame of the mark of a pin: at its lower right, inside the room of its pitch."""
        size = pitch * MARK_SHARE
        h = size * 1.15
        font = self._mark_font(pitch)
        w = max(h, QFontMetricsF(font).horizontalAdvance(mark) + size * 0.45)
        c = QPointF(centre.x() + MARK_AT * pitch, centre.y() + MARK_AT * pitch)
        return QRectF(c.x() - w / 2, c.y() - h / 2, w, h)

    def _mark_font(self, pitch: float) -> QFont:
        font = current_theme().font("caption", weight=600)
        font.setPixelSize(max(round(pitch * MARK_SHARE), 6))
        return font

    def _paint_marks(self, painter: QPainter, centres: dict[str, QPointF], pitch: float) -> None:
        """The mark beside each pin (A11Y-04, A11Y-08): drawn after all pins, so that a pin of
        the next row never covers it."""
        theme = current_theme()
        painter.setFont(self._mark_font(pitch))
        for pin, c in centres.items():
            mark = self.mark_of(pin)
            if not mark:
                continue
            info = self.pins.get(pin)
            token, dashed = self.swatch(info.group if info is not None else None)
            edge = token if token != NEUTRAL else "wire.none"
            rect = self.mark_rect(c, pitch, mark)
            painter.setPen(self._pen(theme.color(edge), 1.2, dashed))
            painter.setBrush(theme.color("canvas.block"))
            painter.drawRoundedRect(rect, rect.height() * 0.25, rect.height() * 0.25)
            painter.setPen(theme.color("canvas.ink"))
            painter.drawText(rect, int(Qt.AlignmentFlag.AlignCenter), mark)

    def _paint_legend(self, painter: QPainter, width: float, top: float) -> None:
        theme = current_theme()
        painter.setFont(self._legend_font())
        fm = QFontMetricsF(self._legend_font())
        items = self.legend_items()
        rects, _ = self._legend_layout(width, top)
        for rect, k in rects:
            text = items[k][2]
            r = fm.height() * LEGEND_SHARE
            c = QPointF(rect.x() + fm.height() / 2, rect.center().y())
            look = self.legend_look(k, r)  # as the pins it names (VIS5-08)
            painter.setPen(look.pen)
            painter.setBrush(look.brush)
            painter.drawEllipse(c, look.radius, look.radius)
            painter.setPen(theme.color("text.secondary"))
            left = rect.x() + fm.height() + fm.horizontalAdvance(" ")
            room = max(rect.right() - left, 1.0)
            shown = fm.elidedText(text, Qt.TextElideMode.ElideRight, room)
            text_rect = QRectF(left, rect.y(), room + 1, rect.height())
            painter.drawText(text_rect, int(Qt.AlignmentFlag.AlignVCenter), shown)

    # ---- pointer ------------------------------------------------------------------------------
    def event(self, event: QEvent) -> bool:
        if event.type() == QEvent.Type.ToolTip and isinstance(event, QHelpEvent):
            pin = self.pin_at(QPointF(event.pos()))
            info = self.pins.get(pin) if pin is not None else None
            if info is not None:
                QToolTip.showText(event.globalPos(), info.tip, self)
            else:
                QToolTip.hideText()
                event.ignore()
            return True
        return super().event(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        over = self.pin_at(event.position()) is not None
        self.setCursor(Qt.CursorShape.PointingHandCursor if over else Qt.CursorShape.ArrowCursor)
        super().mouseMoveEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        pin = self.pin_at(event.position())
        if pin is None or event.button() != Qt.MouseButton.LeftButton:
            super().mousePressEvent(event)
            return
        add = bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier)
        self.current = pin  # the keys go on from the clicked pin
        self.pin_clicked.emit(pin, add)


class FacePanel(QWidget):
    """The face section of the Inspector for connector `cid` (see the module text)."""

    pin_entered = Signal(str)  # Enter on a pin of the picture (the Inspector shows its row)

    def __init__(
        self,
        store: DocStore,
        cid: str,
        roles: Callable[[], dict[str, str]],
        set_rows: Callable[[str], None],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.store, self.cid, self.roles = store, cid, roles
        self.setObjectName("inspector_face")
        theme = current_theme()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(theme.space(4))
        # with rows: the choice of the side and the picture
        self.with_rows = QWidget()
        box = QVBoxLayout(self.with_rows)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(theme.space(4))
        line = QHBoxLayout()
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(theme.space(8))
        label = QLabel(S.FACE_VIEW)
        self.side_box = QComboBox()
        self.side_box.setObjectName("inspector_face_side")
        for side in SIDES:
            self.side_box.addItem(S.FACE_SIDES[side], side)
        self.side_box.setToolTip(S.FACE_VIEW_TIP)
        self.side_box.setAccessibleName(S.FACE_VIEW)
        label.setBuddy(self.side_box)
        line.addWidget(label)
        line.addWidget(self.side_box, 1)
        box.addLayout(line)
        self.picture = PinFaceView()
        self.picture.setAccessibleName(S.FACE_NAME.format(cid=cid))
        self.picture.setToolTip(S.FACE_TIP_CLICK)
        self.picture.pin_clicked.connect(self._clicked)
        self.picture.message.connect(store.message.emit)  # the pin with the focus ring
        self.picture.pin_entered.connect(self.pin_entered.emit)
        box.addWidget(self.picture)
        self.not_in_rows = QLabel()
        self.not_in_rows.setWordWrap(True)
        mark(self.not_in_rows, "muted")
        box.addWidget(self.not_in_rows)
        outer.addWidget(self.with_rows)
        # without rows: the line and the button
        self.without_rows = QWidget()
        lower = QHBoxLayout(self.without_rows)
        lower.setContentsMargins(0, 0, 0, 0)
        lower.setSpacing(theme.space(8))
        self.no_rows = QLabel(S.FACE_NO_ROWS)
        self.no_rows.setWordWrap(True)
        mark(self.no_rows, "muted")
        self.set_rows_button = QPushButton(S.FACE_SET_ROWS)
        self.set_rows_button.setObjectName("inspector_face_set_rows")
        self.set_rows_button.setToolTip(S.FACE_SET_ROWS_TIP)
        self.set_rows_button.clicked.connect(lambda: set_rows(self.cid))
        lower.addWidget(self.no_rows, 1)
        lower.addWidget(self.set_rows_button)
        outer.addWidget(self.without_rows)
        self.insert: Insert | None = "pin"
        self.side: Side = "pin_face"
        self._unknown_side: Side = "pin_face"  # the side chosen while the insert is not known
        self.refresh()
        self.side_box.currentIndexChanged.connect(self._side_chosen)

    def rename(self, cid: str) -> None:
        """Show the connector under its new name `cid`, as a new panel of it does (the
        Inspector keeps its fields when the connector is renamed, LAG3-03)."""
        self.cid = cid
        self.picture.setAccessibleName(S.FACE_NAME.format(cid=cid))
        self.picture.current = None
        self._unknown_side = "pin_face"
        self.refresh()

    def layout_of(self) -> RowLayout | None:
        doc = self.store.doc
        if self.cid not in doc.connectors:
            return None
        return doc.meta.connector(self.cid).rows

    def has_rows(self) -> bool:
        return self.layout_of() is not None

    def _pin_info(self, layout: RowLayout) -> dict[str, PinInfo]:
        doc = self.store.doc
        signals = doc.signals(self.cid)
        table = self.roles()
        classes = pin_classes(self.store, self.cid)
        out: dict[str, PinInfo] = {}
        for pin in layout.names():
            stated = doc.meta.pin(self.cid, pin).role
            auto = "" if stated else auto_role(doc, self.cid, pin, table)
            signal = signals.get(pin) or ""
            lines = [S.FACE_TIP_PIN.format(pin=pin)]
            if signal:
                lines.append(S.FACE_TIP_SIGNAL.format(signal=signal))
            if stated:
                lines.append(S.FACE_TIP_ROLE.format(role=stated))
            elif auto:
                lines.append(S.FACE_TIP_ROLE_AUTO.format(role=auto))
            group = group_of(classes.get(pin), signal)
            if group is not None and group.kind == "role":
                lines.append(S.FACE_TIP_CLASS.format(klass=group.name))
            wires = doc.wires_at(self.cid, pin)
            for w in wires:
                far = (
                    (w.to_connector, w.to_pin)
                    if (w.from_connector, w.from_pin) == (self.cid, pin)
                    else (w.from_connector, w.from_pin)
                )
                end = ":".join(str(x) for x in far if x is not None) or "-"
                lines.append(S.FACE_TIP_END.format(end=end, wire=w.id))
            if not wires:
                lines.append(S.FACE_TIP_NO_WIRE)
            out[pin] = PinInfo(group, bool(wires), "\n".join(lines))
        return out

    def refresh(self) -> None:
        """Read the connector again (rows, subtype, signals, roles, wires, selection)."""
        layout = self.layout_of()
        self.with_rows.setVisible(layout is not None)
        self.without_rows.setVisible(layout is None)
        if layout is None:
            return
        doc = self.store.doc
        self.insert = insert_of(doc.connectors[self.cid].get("subtype"))
        known = self.insert is not None
        self.side = (
            side_of(remembered_view(), self.insert)
            if self.insert is not None
            else self._unknown_side
        )
        self._wire_side_enabled(known)
        self.side_box.blockSignals(True)
        self.side_box.setCurrentIndex(SIDES.index(self.side))
        self.side_box.blockSignals(False)
        face = face_places(layout, self.side, self.insert or "pin")
        if self.insert is None:
            title = S.FACE_TITLE_UNKNOWN.format(cid=self.cid)
        else:
            title = S.FACE_TITLE.format(cid=self.cid, insert=S.FACE_INSERTS[self.insert])
        side = S.FACE_SIDES[self.side]
        described = S.FACE_DESCRIPTION.format(side=side, title=title)
        self.picture.set_face(face, title, self._pin_info(layout), described)
        loose = sorted((p for p in doc.pins(self.cid) if layout.row_of(p) is None), key=natural_key)
        self.not_in_rows.setText(S.FACE_NOT_IN_ROWS.format(pins=", ".join(loose)) if loose else "")
        self.not_in_rows.setVisible(bool(loose))
        self.picture.set_selected(
            {
                p[2]
                for p in map(split_id, self.store.selection)
                if p[0] == "pin" and p[1] == self.cid
            }
        )

    def _wire_side_enabled(self, on: bool) -> None:
        """The wire side can be chosen only when the insert is known (TPL-09)."""
        model = self.side_box.model()
        item = (
            model.item(SIDES.index("wire_side")) if isinstance(model, QStandardItemModel) else None
        )
        if item is not None:
            item.setEnabled(on)
            item.setToolTip("" if on else S.FACE_WIRE_SIDE_UNKNOWN)

    def _side_chosen(self, index: int) -> None:
        side = self.side_box.itemData(index)
        if side not in SIDES:
            return
        if self.insert is None:  # an unknown insert: this panel only, nothing remembered
            self._unknown_side = side if side != "wire_side" else "pin_face"
        else:
            recent.settings().setValue(VIEW_KEY, view_of(side, self.insert))
        self.refresh()

    def _clicked(self, pin: str, add: bool) -> None:
        pid = pin_id(self.cid, pin)
        ids = list(self.store.selection) if add else []
        if add and not all(i.startswith(f"pin:{self.cid}:") for i in ids):
            ids = []  # Ctrl+click adds pins of this connector only
        ids = [i for i in ids if i != pid] if pid in ids else [*ids, pid]
        self.store.select(ids)


__all__ = ["VIEW_KEY", "FacePanel", "PinFaceView", "pin_classes", "side_of", "view_of"]
