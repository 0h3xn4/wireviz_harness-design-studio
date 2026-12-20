# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The canvas of the block diagram editor on the System tab (`hds.gui.block_editor`),
draw.io-like.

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
  interface. A link let go a few pixels beside a block (`NEAR`) goes to that block. A link let go
  on empty ground adds a new plain block there with the link to it (roadmap R37, 5.3
  REQ-GUI-28: the loose end; `ground_link_requested`); a dashed outline shows where the block
  will be. Esc stops and adds nothing.
- Double-click empty ground: a new flight unit there. Double-click an item: its name (the
  window puts the cursor in the Name field). Double-click a folded frame (roadmap R59): it
  unfolds (`unfold_requested`). What a folded frame holds is not drawn and cannot be selected
  or hit; a link to it is drawn to its box, without its bend points.
- Ctrl+wheel zooms, the middle button pans.
- **Keyboard** (roadmap R86), only while the canvas has the focus, so that the keys keep their
  meaning in a field of the Properties: the arrow keys move the selected blocks and frames by
  one grid step, Shift+arrow by five (`nudge_requested`; the window makes a run of presses one
  undo step and writes it once when the keys stop, `nudge_ended`); with nothing to move they
  scroll, as before. Tab and Shift+Tab select the next and the previous block in reading order,
  then the links (`walk`, through the actions of the window); Ctrl+Space keeps the walked item
  in the selection, so the next Tab adds the next one to it (`keep_walked`, HF7-11: two blocks
  to link, two links to pair, blocks to align); Enter moves the focus to the Properties
  (`properties_requested`). The key of Link selected blocks with a selection that is not two
  blocks says in the status bar what to select (the menu entry is greyed then).
- **Ports** (`hds.block_ports`, given with `show_diagram`): the box connectors of a block, drawn
  as tabs across its edge like puzzle pieces: where its link meets the block, else along the
  bottom edge. A port that a harness builds a link through is filled in the colour of the link
  type, a port that serves a planned link is outlined in that colour, a free one grey. A drag
  from a port starts a link from it: the ports of the other block that fit (the same interface
  name) light up, and the link snaps to the port under the mouse, else to the best fitting one
  (`port_link_requested`). Any port can still go to any block. A double-click on a port asks
  for its name and interface (`port_edit_requested`); the right-click menu of a port and of a
  block (`port_actions`, `block_actions`) adds, edits and removes ports.
- **The menu of the selection by keyboard** (HF8-14): the Menu key and Shift+F10 open the menu
  of the item walked to (else the last selected one), placed at it, not the item under the
  pointer; with nothing selected, the menu of empty ground in the middle of the view
  (`open_selection_menu`). A port cannot be walked to, so the menu of a block holds Edit port…
  and Remove port too (the window asks which port); an entry that needs a point of the canvas
  (`point_actions`: Add bend point) is left out.
- **Bend points** of a link (`Interface.route`): the one selected link shows a small square at
  each bend point. Drag a square to move it, drag the selected link elsewhere to add one there,
  double-click a square to take it away; the right-click menu of a link adds one at the click
  (`link_actions`), the menu of a square removes it or straightens the link (`bend_actions`).
  Each is one undo step.

The canvas of the System tab is edited in place. `editable` False is only for a diagram open
read-only (another Workbench holds it): nothing moves, resizes or is added; click selects, a
double-click asks for the item (`name_requested`) and a drag from a block to another one asks for
their link (`link_requested`).

The canvas holds no diagram of its own: it shows the diagram that the window gives
(`show_diagram`) and asks the window for each change (`edit_requested`)."""

from __future__ import annotations

from collections.abc import Callable, Mapping

from PySide6.QtCore import QPoint, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QAccessible,
    QAccessibleEvent,
    QAction,
    QBrush,
    QColor,
    QContextMenuEvent,
    QFocusEvent,
    QFont,
    QFontMetricsF,
    QKeyEvent,
    QKeySequence,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPainterPathStroker,
    QPen,
    QResizeEvent,
    QShowEvent,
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
from hds.block_outputs import (
    BLOCK_H,
    BLOCK_W,
    FRAME_FILLS,
    FRAME_HEAD,
    FRAME_STROKE,
    INK,
    MUTED,
    PAPER,
    PARTNER_INK,
    ChangeMarks,
    Icon,
    Line,
    LinkStatus,
    Rect,
    Text,
    bundles,
    drawing,
    drawn_lines,
)
from hds.block_ports import Port, fitting
from hds.blocks import Box, Diagram
from hds.gui import strings as S
from hds.gui.a11y import plural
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
    exported SVG and PNG stay as they are."""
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


class BlockCanvas(QGraphicsView):
    """The canvas: see the module."""

    selection_changed = Signal(list)  # the keys of the selected items
    #: a change: a function from the diagram to the new diagram, the undo text, and the keys to
    #: select after it (None: keep the selection)
    edit_requested = Signal(object, str, object)
    add_requested = Signal(float, float)  # a double-click on empty ground, in file units
    link_requested = Signal(str, str)  # from block, to block
    # from block, to block, and their ports (connector names, None: no port)
    port_link_requested = Signal(str, str, object, object)
    # a link let go on empty ground: from block, its port (None: no port), the point (file units)
    ground_link_requested = Signal(str, object, float, float)
    name_requested = Signal(str)  # a double-click on an item: its key
    port_edit_requested = Signal(str, str)  # a double-click on a port: (block, connector)
    highlight_end_requested = Signal()  # Esc with nothing selected while a highlight is on
    unfold_requested = Signal(str)  # a double-click on a folded frame (R59): its name
    # an arrow key (R86): the blocks and frames to move, and by how much (file units)
    nudge_requested = Signal(list, float, float)
    nudge_ended = Signal()  # a run of arrow keys is over: another key, a click, the focus away
    properties_requested = Signal()  # Enter: the focus to the Properties (R86)
    message = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setScene(QGraphicsScene(self))
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        self.setBackgroundBrush(QBrush(screen(PAPER)))
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setDragMode(QGraphicsView.DragMode.NoDrag)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.diagram = Diagram()
        self.status: Mapping[str, LinkStatus] | None = None
        # the keys of the items that a highlight keeps as they are (R57); None: no highlight
        self.lit: frozenset[str] | None = None
        # the changes since a revision outlined as in the exported picture (VIS3-07); None: none
        self.marks: ChangeMarks | None = None
        self.selected: list[str] = []
        # the keyboard selection (HF7-11): the item that Tab walked to last (`walk`) and the
        # items that Ctrl+Space kept in the selection (`keep_walked`); both go when the
        # selection changes in another way (a click, Esc, Go to, an edit)
        self.walked: str | None = None
        self.kept: list[str] = []
        # the frame of each selected block and the outline of each selected link, by key: the
        # walked item has a solid one, the others a dashed one (VIS6-15)
        self.selection_marks: dict[str, list[QGraphicsItem]] = {}
        self.link_mode = False
        # False: the System tab of the Workbench: no move, resize or new block; a drag from a
        # block to another one still asks for a link (`link_requested`)
        self.editable = True
        self.item_actions: list[QAction] = []  # the menu of an item (right click)
        self.ground_actions: list[QAction] = []  # the menu of empty ground
        # Link selected blocks (R86): its key reaches the canvas when the action is greyed,
        # and the canvas then says why (`keyPressEvent`)
        self.link_selected_action: QAction | None = None
        self.frame_actions: list[QAction] = []  # added to the menu of a subsystem frame
        self.port_actions: list[QAction] = []  # the menu of a port (right click)
        self.bend_actions: list[QAction] = []  # the menu of a bend point of a link
        self.link_actions: list[QAction] = []  # added to the menu of a link
        self.block_actions: list[QAction] = []  # added to the menu of a block
        # the entries that need a point of the canvas (Add bend point): not in a keyboard menu
        self.point_actions: list[QAction] = []
        self.context_menu: QMenu | None = None  # the menu open (or opened last) on the canvas
        # what the last right click was on: its point (file units), port and bend point
        self.menu_point: tuple[float, float] = (0.0, 0.0)
        self.menu_port: tuple[str, str] | None = None
        self.menu_bend: tuple[str, int] | None = None
        self.bend_items: dict[tuple[str, int], QGraphicsRectItem] = {}
        self._bend: tuple[str, int] | None = None  # the bend point that a drag moves
        self.overlay: list[QGraphicsItem] = []
        # the line labels moved off the bend handles of the selected link, and where they were
        self._lifted: list[tuple[QGraphicsItem, QPointF]] = []
        self._items: dict[str, list[QGraphicsItem]] = {}
        self._press: QPoint | None = None  # where the left button went down (view)
        self._press_scene = QPointF()
        self._mode: str | None = None  # "move", "resize", "link", "band", "pan" while dragging
        self._link_from: str | None = None
        self._link_port: str | None = None  # the port that a link drag started at
        self._target: str | None = None
        self.ports: Mapping[str, tuple[Port, ...]] = {}
        # a fit asked for while the canvas was hidden (a harness opened first): its viewport had
        # no real size, so the fit is done again when the canvas shows (VIS3-10)
        self._fit_on_show = False
        self._fitted_at = QSize()  # the size of the canvas at the last of these fits
        self.port_items: dict[tuple[str, str], tuple[QGraphicsPathItem, QPointF]] = {}
        self._ghosts: list[QGraphicsItem] = []
        self._pan_from: QPoint | None = None
        current_theme().changed.connect(self._retheme)

    def _retheme(self) -> None:
        """Draw again in the colours of the theme (light or dark)."""
        self.setBackgroundBrush(QBrush(screen(PAPER)))
        self.show_diagram(self.diagram, None, self.status, self.ports, self.lit, self.marks)

    # ---- showing the diagram -----------------------------------------------------------------
    def show_diagram(
        self,
        diagram: Diagram,
        selected: list[str] | None = None,
        status: Mapping[str, LinkStatus] | None = None,
        ports: Mapping[str, tuple[Port, ...]] | None = None,
        lit: frozenset[str] | None = None,
        marks: ChangeMarks | None = None,
    ) -> None:
        """Draw `diagram` (the whole scene again: a block diagram is small), then select
        `selected` (None: what is still there of the selection). `status`: the state of each
        interface (`hds.block_verify.link_status`), drawn as `blocks export` would; None: the
        plan. `ports`: the ports of the blocks (`hds.block_ports.block_ports`; None: none). `lit`:
        the keys of the items that a highlight keeps as they are, the rest is drawn faint (None:
        no highlight; roadmap R57). `marks`: the changes since a revision, outlined and named in
        a line under the title as in the exported picture (Changed since…, VIS3-07)."""
        self.diagram = diagram
        self.status = status
        self.lit = lit
        self.marks = marks
        self.ports = ports or {}
        scene = self.scene()
        self._clear_drag()
        scene.clear()
        self.overlay = []
        self._lifted = []
        self._items = {}
        d = drawing(diagram, status, marks=marks)
        dx, dy = d.origin
        for z, s in enumerate(d.shapes):
            item: QGraphicsItem
            if isinstance(s, Rect):
                path = QPainterPath()
                path.addRoundedRect(
                    QRectF(s.x - dx, s.y - dy, s.width, s.height), s.radius, s.radius
                )
                shape = QGraphicsPathItem(path)
                shape.setBrush(QBrush(screen(s.fill, s.key)))
                shape.setPen(_pen(screen(s.stroke, s.key), s.stroke_width))
                item = shape
            elif isinstance(s, Line):
                path = QPainterPath(QPointF(s.points[0][0] - dx, s.points[0][1] - dy))
                for x, y in s.points[1:]:
                    path.lineTo(x - dx, y - dy)
                line = QGraphicsPathItem(path)
                line.setPen(_pen(line_colour(s.colour), s.width, s.dashes))
                item = line
            elif isinstance(s, Icon):
                item = _icon_item(s, dx, dy)
            else:
                item = TextItem(s, dx, dy)
            item.setZValue(z)
            if s.key is not None:
                item.setData(KEY, s.key)
                self._items.setdefault(s.key, []).append(item)
            scene.addItem(item)
        for iid, members in bundles(diagram).items():  # what a bundle line draws (HF4-12)
            tip = S.BLK_BUNDLE_TIP.format(n=len(members), ids=", ".join(members))
            for drawn in self._items.get(f"interface:{iid}", []):
                drawn.setToolTip(tip)
        self._draw_ports(len(d.shapes))
        self._fade()
        rect = scene.itemsBoundingRect().adjusted(-ROOM, -ROOM, ROOM, ROOM)
        scene.setSceneRect(rect.united(QRectF(-ROOM, -ROOM, 2 * ROOM, 2 * ROOM)))
        keep = self.selected if selected is None else selected
        self.select([k for k in keep if self.has(k)], emit=True)

    def _fade(self) -> None:
        """Draw faint what the highlight leaves out: the items of the diagram, and the ports of
        a faint block or whose links are all faint (the title and the legend stay)."""
        if self.lit is None:
            return
        for key, items in self._items.items():
            if key not in self.lit:
                for item in items:
                    item.setOpacity(FAINT)
        lit = self.lit
        faint_ports = {
            (port.block, port.connector)
            for block, ports in self.ports.items()
            for port in ports
            if f"block:{block}" not in lit
            or (port.links and not any(f"interface:{i}" in lit for i in port.links))
        }
        for item in self.scene().items():  # the tab and the name of each faint port
            port = item.data(PORT)
            if port is not None and tuple(port) in faint_ports:
                item.setOpacity(FAINT)

    def is_faint(self, key: str) -> bool:
        """True when a highlight draws the item `key` faint."""
        return self.lit is not None and self.has(key) and key not in self.lit

    # ---- the ports ---------------------------------------------------------------------------
    def _entry(self, iid: str, block: str) -> QPointF | None:
        """Where the line of the interface `iid` meets the block `block` (None: not drawn)."""
        i = self.diagram.interface(iid)
        b = self.diagram.block(block)
        if i is None or b is None or b.box is None:
            return None
        r = QRectF(b.box.x, b.box.y, b.box.width, b.box.height)

        def away(pt: QPointF) -> float:  # how far the point is from the block (0: on it)
            dx = max(r.left() - pt.x(), 0.0, pt.x() - r.right())
            dy = max(r.top() - pt.y(), 0.0, pt.y() - r.bottom())
            return dx + dy

        for item in self.items_of(f"interface:{iid}"):
            if isinstance(item, QGraphicsPathItem) and item.path().elementCount() >= 2:
                path = item.path()
                ends = [path.elementAt(0), path.elementAt(path.elementCount() - 1)]
                # the end at the block: a line may run from its "to" block (the port of OBC
                # was drawn at the CAMERA end of the line, off the OBC box)
                return min((QPointF(e.x, e.y) for e in ends), key=away)
        return None

    def _link_colour(self, iid: str) -> QColor:
        i = self.diagram.interface(iid)
        if i is None:
            return screen(PORT_FREE)
        return line_colour(self.diagram.types.interface_type(i.type).colour)

    def port_places(self, block: str) -> dict[str, tuple[QPointF, str]]:
        """The anchor of each port of `block` on its edge and the edge (`top`, `bottom`,
        `left`, `right`): where its first link meets the block, else along the bottom edge."""
        b = self.diagram.block(block)
        if b is None or b.box is None or self.hidden(block):  # in a folded frame: none
            return {}
        box = b.box
        r = QRectF(box.x, box.y, box.width, box.height)
        out: dict[str, tuple[QPointF, str]] = {}
        taken: list[QPointF] = []

        def edge_of(pt: QPointF) -> tuple[QPointF, str]:
            sides = {
                "top": abs(pt.y() - r.top()),
                "bottom": abs(pt.y() - r.bottom()),
                "left": abs(pt.x() - r.left()),
                "right": abs(pt.x() - r.right()),
            }
            side = min(sides, key=lambda k: sides[k])
            x = min(max(pt.x(), r.left() + PORT_W), r.right() - PORT_W)
            y = min(max(pt.y(), r.top() + PORT_W), r.bottom() - PORT_W)
            if side in ("top", "bottom"):
                return QPointF(x, r.top() if side == "top" else r.bottom()), side
            return QPointF(r.left() if side == "left" else r.right(), y), side

        def free_spot(pt: QPointF, side: str) -> QPointF:
            along = side in ("top", "bottom")
            low, high = (r.left(), r.right()) if along else (r.top(), r.bottom())
            low, high = low + PORT_W, high - PORT_W

            def on_edge(d: float) -> QPointF:
                return QPointF(pt.x() + d, pt.y()) if along else QPointF(pt.x(), pt.y() + d)

            for step in range(41):
                d = PORT_GAP * ((step + 1) // 2) * (1 if step % 2 else -1)
                q = on_edge(d)
                at = q.x() if along else q.y()
                if not low <= at <= high:  # never past the corner: off the block (VIS-29)
                    continue
                if not any((t - q).manhattanLength() < PORT_GAP for t in taken):
                    return q
            return pt  # a full edge: on top of another port rather than off the block

        loose = []
        for port in self.ports.get(block, ()):
            entry = next(
                (e for iid in (*port.built, *port.links) if (e := self._entry(iid, block))),
                None,
            )
            if entry is None:
                loose.append(port)
                continue
            pt, side = edge_of(entry)  # where its line meets the block, not moved away from
            taken.append(pt)  # the line (the tab floated beside the line end: VIS-29)
            out[port.connector] = (pt, side)
        n = len(loose)
        for k, port in enumerate(loose):
            x = r.left() + r.width() * (k + 1) / (n + 1)
            pt = free_spot(QPointF(x, r.bottom()), "bottom")
            taken.append(pt)
            out[port.connector] = (pt, "bottom")
        return out

    def _draw_ports(self, z: int) -> None:
        self.port_items = {}
        scene = self.scene()
        for block, ports in self.ports.items():
            places = self.port_places(block)
            b = self.diagram.block(block)
            if b is None or b.box is None or self.hidden(block):
                continue
            for port in ports:
                if port.connector not in places:
                    continue
                pt, side = places[port.connector]
                across = side in ("top", "bottom")
                w, h = (PORT_W, PORT_H) if across else (PORT_H, PORT_W)
                # the tab sits outside the edge, so it covers no text of the block
                out = PORT_H / 2 - 1.5
                nx, ny = {"top": (0, -out), "bottom": (0, out), "left": (-out, 0)}.get(
                    side, (out, 0)
                )
                cx, cy = pt.x() + nx, pt.y() + ny
                path = QPainterPath()
                path.addRoundedRect(QRectF(cx - w / 2, cy - h / 2, w, h), 2.5, 2.5)
                item = QGraphicsPathItem(path)
                colour = self._link_colour(port.links[0]) if port.links else screen(PORT_FREE)
                pen = QPen(colour, 1.6)
                if port.free:
                    pen.setStyle(Qt.PenStyle.DashLine)
                item.setPen(pen)
                item.setBrush(QBrush(colour if port.built else screen(PAPER)))
                item.setZValue(z + 1)
                item.setData(PORT, (block, port.connector))
                item.setToolTip(self.port_tip(port))
                item.setCursor(Qt.CursorShape.CrossCursor)
                scene.addItem(item)
                self.port_items[(block, port.connector)] = (item, pt)
                if not self._end_named(port):
                    self._port_label(port, pt, side, z + 2)

    def _end_named(self, port: Port) -> bool:
        """True when the status drawing already writes the name of the port at a line end."""
        status = self.status or {}
        for iid in port.built:
            st = status.get(iid)
            i = self.diagram.interface(iid)
            if st is None or i is None:
                continue
            end = 0 if i.from_block == port.block else 1
            if st.ends[end]:
                return True
        return False

    def _port_label(self, port: Port, pt: QPointF, side: str, z: int) -> None:
        """The name of a port, outside its block beside the tab (so it covers no text of the
        block and runs across its line, not along it)."""
        text = Text(0.0, 0.0, port.connector, size=PORT_TEXT, colour=MUTED, back=PAPER)
        label = TextItem(text, 0.0, 0.0)
        gap = PORT_W / 2 + 3.0
        x, y = pt.x(), pt.y()
        if side in ("top", "bottom"):
            out = -PORT_H / 2 if side == "top" else PORT_H / 2
            x, y = x + gap, y + out - label.height / 2
        else:
            x = x - label.width - 2.0 if side == "left" else x + 2.0
            y = y - gap - label.height
        label.setPos(x, y)
        label.setZValue(z)
        label.setData(PORT, (port.block, port.connector))
        self.scene().addItem(label)

    @staticmethod
    def port_tip(port: Port) -> str:
        what = S.PORT_TIP_NAME.format(connector=port.connector)
        if port.interface:
            what = S.PORT_TIP_INTERFACE.format(what=what, interface=port.interface)
        if port.built:
            harnesses = ", ".join(h.removesuffix(".yml") for h in port.harnesses)
            what += S.PORT_TIP_BUILT.format(ids=", ".join(port.built), harnesses=harnesses)
        elif port.links:
            what += S.PORT_TIP_PLANNED.format(ids=", ".join(port.links))
        else:
            what += S.PORT_TIP_FREE
        if not port.device:
            what += S.PORT_TIP_NOT_IN_LIBRARY
        return what

    def port_at(self, pos: QPointF) -> tuple[str, str] | None:
        """The (block, connector) of the port at the scene point `pos` (with a little room)."""
        room = 3.0
        area = QRectF(pos.x() - room, pos.y() - room, 2 * room, 2 * room)
        for item in self.scene().items(area, Qt.ItemSelectionMode.IntersectsItemShape):
            data = item.data(PORT)
            if isinstance(data, (tuple, list)) and len(data) == 2:
                return str(data[0]), str(data[1])
        return None

    def snapped_port(self, source: str, port: str | None, target: str, pos: QPointF) -> str | None:
        """The port of `target` that a link from `source` (its port `port`) ends at when it is
        dropped at `pos`: the port under the mouse, else the best fitting one, else none."""
        hit = self.port_at(pos)
        if hit is not None and hit[0] == target:
            return hit[1]
        if port is None:
            return None
        best = fitting(self.ports, source, target, port)[0][1]
        return None if best is None else best.connector

    def has(self, key: str) -> bool:
        """True when the diagram has the item `key` and draws it (not inside a folded frame;
        a link with an end inside one is drawn to its box)."""
        kind, name = kind_of(key), name_of(key)
        if kind == "block":
            return self.diagram.block(name) is not None and not self.hidden(name)
        if kind == "subsystem":
            return self.diagram.subsystem(name) is not None and not self.hidden(name)
        if kind != "interface" or self.diagram.interface(name) is None:
            return False
        # a link of a bundle line to a folded box other than its first has no line of its own
        # (HF4-12): the bundle line draws it
        return drawn_lines(self.diagram).get(name) == name

    def line_keys(self, key: str) -> list[str]:
        """The keys that a click on the item `key` selects: a bundle line to a folded box
        selects all the links it draws (the multi page; Delete takes them all), any other item
        itself (HF4-12)."""
        if kind_of(key) != "interface":
            return [key]
        members = bundles(self.diagram).get(name_of(key), ())
        return [f"interface:{i}" for i in members] or [key]

    def hidden(self, name: str) -> bool:
        """True when the block or subsystem `name` is inside a folded frame (not drawn)."""
        return self.diagram.fold_of(name) is not None

    def folded_end(self, iid: str) -> bool:
        """True when the link `iid` ends at a folded frame (drawn to its box, without its bend
        points)."""
        i = self.diagram.interface(iid)
        return i is not None and (self.hidden(i.from_block) or self.hidden(i.to_block))

    def items_of(self, key: str) -> list[QGraphicsItem]:
        """The items that draw the diagram item `key`."""
        return list(self._items.get(key, []))

    def reveal(self, keys: list[str]) -> bool:
        """Bring the items `keys` into view when some part of them is out of view (after Undo
        and Redo); the view does not move when they are all in it. The zoom stays. Returns True
        when the view moved."""
        rect = QRectF()
        for key in keys:
            for item in self.items_of(key):
                rect = rect.united(item.sceneBoundingRect())
        if rect.isNull():
            return False
        view = self.mapToScene(self.viewport().rect()).boundingRect()
        if view.contains(rect):
            return False
        if rect.width() <= view.width() and rect.height() <= view.height():
            self.ensureVisible(rect, 20, 20)
        else:
            self.centerOn(rect.center())
        return True

    def box_of(self, key: str) -> Box | None:
        item = self.diagram.block(name_of(key)) if kind_of(key) == "block" else None
        if kind_of(key) == "subsystem":
            item = self.diagram.subsystem(name_of(key))  # type: ignore[assignment]
        return None if item is None else item.box

    # ---- selection -------------------------------------------------------------------------
    def select(self, keys: list[str], emit: bool = True) -> None:
        chosen = list(dict.fromkeys(keys))
        if chosen != self.selected:  # another selection: the keyboard starts again (HF7-11)
            self.walked, self.kept = None, []
        self.selected = chosen
        for item in self.overlay:
            self.scene().removeItem(item)
        self.overlay = []
        self.selection_marks = {}
        for key in self.selected:
            box = self.box_of(key)
            if box is not None:
                mark = QGraphicsRectItem(
                    QRectF(box.x, box.y, box.width, box.height).adjusted(-3, -3, 3, 3)
                )
                mark.setZValue(10_000)
                self.scene().addItem(mark)
                self.overlay.append(mark)
                self.selection_marks[key] = [mark]
            else:
                self.selection_marks[key] = self._mark_link(key)
        self._style_marks()
        handle = self.handle_rect()
        if handle is not None:
            square = QGraphicsRectItem(handle)
            square.setBrush(QBrush(_select()))
            square.setPen(QPen(Qt.PenStyle.NoPen))
            square.setZValue(10_001)
            self.scene().addItem(square)
            self.overlay.append(square)
        self._draw_bends()
        self._lift_labels()
        self._announce()
        if emit:
            self.selection_changed.emit(list(self.selected))

    def _mark_link(self, key: str) -> list[QGraphicsItem]:
        """Draw the selection of the link `key`: the soft accent glow under its line and an
        outline in the full accent colour round it, 3:1 on the paper and on the frame fills in
        both themes (the glow alone was 1.7:1 on a frame fill: VIS6-05). Returns the outlines."""
        sel = _select()
        outlines: list[QGraphicsItem] = []
        for item in self.items_of(key):
            if not isinstance(item, QGraphicsPathItem):
                continue
            glow = QGraphicsPathItem(item.path())
            wide = QPen(QColor(sel.red(), sel.green(), sel.blue(), 90), LINK_GLOW)
            wide.setCapStyle(Qt.PenCapStyle.RoundCap)
            glow.setPen(wide)
            glow.setZValue(item.zValue() - 0.5)
            stroker = QPainterPathStroker()
            stroker.setWidth(LINK_GLOW + 2)
            stroker.setCapStyle(Qt.PenCapStyle.RoundCap)
            stroker.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            outline = QGraphicsPathItem(stroker.createStroke(item.path()).simplified())
            outline.setZValue(item.zValue() - 0.4)
            for mark in (glow, outline):
                self.scene().addItem(mark)
                self.overlay.append(mark)
            outlines.append(outline)
        return outlines

    def _style_marks(self) -> None:
        """A solid accent frame (or outline) for the item that Tab walked to, a dashed one for
        the other selected items: Enter edits the walked one, and the kept ones looked the same
        (VIS6-15). A selection made with the mouse is dashed, as before."""
        for key, marks in self.selection_marks.items():
            style = Qt.PenStyle.SolidLine if key == self.walked else Qt.PenStyle.DashLine
            pen = QPen(_select(), 2.0, style)
            pen.setCosmetic(True)
            for mark in marks:
                if isinstance(mark, (QGraphicsRectItem, QGraphicsPathItem)):
                    mark.setPen(pen)

    # ---- what a screen reader hears (A11Y-03) -------------------------------------------------
    def describe(self) -> str:
        """What the canvas shows in one text (its accessible description), so a screen reader
        says what Delete or Enter acts on: what is selected; with nothing selected, what the
        diagram holds and the keys. Not both: the description is read again at each step of
        the Tab walk, and the 40 words of keys before each item hid its position (A11Y2-01)."""
        d = self.diagram
        if not d.blocks and not d.subsystems:
            return S.SYS_CANVAS_EMPTY
        selected = self.selection_words()
        if selected:
            return selected.strip()
        content = S.SYS_CANVAS_CONTENT.format(
            blocks=plural(len(d.blocks), "block"),
            subsystems=plural(len(d.subsystems), "subsystem"),
            links=plural(len(d.interfaces), "link"),
        )
        return content + S.SYS_CANVAS_KEYS

    def selection_words(self) -> str:
        """ "Selected: block OBC. " (one item), "3 items selected. ", or "" for none."""
        keys = self.selected
        if not keys:
            return ""
        if len(keys) > 1:
            return S.SYS_CANVAS_SELECTED_MANY.format(n=len(keys))
        kind, name = kind_of(keys[0]), name_of(keys[0])
        words = S.SYS_CANVAS_SELECTED_ONE.get(kind)
        if words is None:
            return S.SYS_CANVAS_SELECTED_MANY.format(n=1)
        if kind == "interface":
            link = self.diagram.interface(name)
            if link is not None:
                name = S.SYS_CANVAS_LINK.format(
                    name=link.name or link.id, a=link.from_block, b=link.to_block
                )
        return S.CANVAS_SELECTED.format(what=words.format(name=name))

    def _announce(self) -> None:
        """Set the description and tell a screen reader that it changed."""
        text = self.describe()
        if text == self.accessibleDescription():
            return
        self.setAccessibleDescription(text)
        QAccessible.updateAccessibility(
            QAccessibleEvent(self, QAccessible.Event.DescriptionChanged)
        )

    def _lift_labels(self) -> None:
        """Move the label of the selected link up off its bend handles while it is selected
        (VIS2-15: a handle on the label hid a letter, "Battery line: W20▫"); the label goes
        back when the selection changes. Only the canvas: the drawing and exports keep it."""
        for item, pos in self._lifted:
            if item.scene() is self.scene():
                item.setPos(pos)
        self._lifted = []
        iid = self.bend_link()
        if iid is None or not self.bend_items:
            return
        handles = [b.sceneBoundingRect().adjusted(-2, -2, 2, 2) for b in self.bend_items.values()]
        for item in self.items_of(f"interface:{iid}"):
            if not isinstance(item, TextItem):
                continue
            rect = item.sceneBoundingRect()
            hit = [h for h in handles if h.intersects(rect)]
            if not hit:
                continue
            self._lifted.append((item, item.pos()))
            item.setPos(
                item.pos().x(), item.pos().y() - (rect.bottom() - min(h.top() for h in hit))
            )

    # ---- the bend points of the selected link ---------------------------------------------------
    def bend_link(self) -> str | None:
        """The link whose bend points have handles: the one selected link (None: none)."""
        if len(self.selected) != 1 or not self.editable or kind_of(self.selected[0]) != "interface":
            return None
        iid = name_of(self.selected[0])
        return None if self.folded_end(iid) else iid

    def _draw_bends(self) -> None:
        self.bend_items = {}
        iid = self.bend_link()
        i = None if iid is None else self.diagram.interface(iid)
        if i is None:
            return
        pen = QPen(_select(), 1.5)
        pen.setCosmetic(True)
        for n, (x, y) in enumerate(i.route):
            square = QGraphicsRectItem(
                QRectF(x - BEND_SIZE / 2, y - BEND_SIZE / 2, BEND_SIZE, BEND_SIZE)
            )
            square.setBrush(QBrush(screen(PAPER)))
            square.setPen(pen)
            square.setZValue(10_001)
            square.setData(BEND, (i.id, n))
            square.setToolTip(S.BLK_BEND_TIP)
            square.setCursor(Qt.CursorShape.SizeAllCursor)
            self.scene().addItem(square)
            self.overlay.append(square)
            self.bend_items[(i.id, n)] = square

    def bend_at(self, pos: QPointF) -> tuple[str, int] | None:
        """The (interface id, index) of the bend handle at the scene point `pos`."""
        room = 2.0
        for key, item in self.bend_items.items():
            if item.rect().adjusted(-room, -room, room, room).contains(pos):
                return key
        return None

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
            if box is None or self.hidden(b.name):
                continue
            if QRectF(box.x, box.y, box.width, box.height).contains(pos):
                return b.name
        return None

    def block_near(self, pos: QPointF, other_than: str | None = None) -> str | None:
        """The block at the scene point `pos`, else the nearest one less than `NEAR` pixels of
        the screen away (a drag that misses its block by a hair still finds it). `other_than`
        does not count (the block that a link starts at)."""
        at = self.block_at(pos)
        if at is not None:
            return at if at != other_than else None
        room = NEAR / max(self.zoom(), 1e-6)
        best: tuple[float, str] | None = None
        for b in self.diagram.blocks:
            if b.box is None or b.name == other_than or self.hidden(b.name):
                continue
            dx = max(b.box.x - pos.x(), 0.0, pos.x() - (b.box.x + b.box.width))
            dy = max(b.box.y - pos.y(), 0.0, pos.y() - (b.box.y + b.box.height))
            away = (dx * dx + dy * dy) ** 0.5
            if away <= room and (best is None or away < best[0]):
                best = (away, b.name)
        return None if best is None else best[1]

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
        self._fit_on_show = False  # the person chose a zoom: it stays
        now = self.zoom()
        factor = max(MIN_ZOOM / now, min(MAX_ZOOM / now, factor))
        self.scale(factor, factor)

    def zoom_in(self) -> None:
        self._zoom_by(ZOOM_STEP)

    def zoom_out(self) -> None:
        self._zoom_by(1 / ZOOM_STEP)

    def fit(self) -> None:
        """Show the whole drawing (not more than 100 %): with its title and legend, which
        belong to no item (the title was cut at the top: VIS-04). A fit while the canvas is
        hidden is done again when it shows, and as its size settles, until the person zooms,
        clicks, scrolls or types on it (VIS3-10: it showed at 24 %)."""
        if not self.isVisible():
            self._fit_on_show = True
        self._fit_view()

    def _fit_view(self) -> None:
        rect = self.scene().itemsBoundingRect() if self._items else QRectF()
        if rect.isEmpty():
            self.resetTransform()
            self.centerOn(0.0, 0.0)
            return
        self.fitInView(rect.adjusted(-20, -20, 20, 20), Qt.AspectRatioMode.KeepAspectRatio)
        if self.zoom() > 1.0:
            self.resetTransform()
            self.centerOn(rect.center())

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        if self._fit_on_show:  # once the layout gave the viewport its size
            QTimer.singleShot(0, self._fit_when_shown)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        # the splitter of the tab gives the canvas its size in steps; only a new size of the
        # canvas itself counts (a scroll bar that comes or goes resizes the viewport: a fit on
        # that could swing between the two sizes)
        if self.size() != self._fitted_at:
            self._fit_when_shown()

    def _fit_when_shown(self) -> None:
        if self._fit_on_show and self.isVisible():
            self._fitted_at = self.size()
            self._fit_view()

    def wheelEvent(self, event: QWheelEvent) -> None:
        self._fit_on_show = False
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
        self._fit_on_show = False  # the person works on the view: its zoom stays
        if event.button() == Qt.MouseButton.MiddleButton:
            self._mode, self._pan_from = "pan", event.position().toPoint()
            event.accept()
            return
        self.nudge_ended.emit()  # a click ends a run of arrow keys (R86)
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
        bend = self.bend_at(pos)
        if bend is not None:  # a drag of a bend point of the selected link moves it
            self._mode, self._bend = "bend", bend
            event.accept()
            return
        key = self.key_at(pos)
        add = bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier)
        hit = self.port_at(pos)
        if hit is not None and not add:  # a drag from a port: a link from that connector
            self._mode, self._link_from, self._link_port = "link", hit[0], hit[1]
            event.accept()
            return
        if (
            key is not None
            and not add
            and key in self.selected
            and self.bend_link() == name_of(key)
        ):
            self._mode = "bend-new"  # a drag of the selected link adds a bend point
            event.accept()
            return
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
            line = self.line_keys(key)  # a bundle line: all its links (HF4-12)
            if add:
                keys = [k for k in self.selected if k not in line]
                if key not in self.selected:
                    keys += line
                self.select(keys)
            elif key not in self.selected:
                self.select(line)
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
        elif self._mode in ("bend", "bend-new"):
            x, y = block_edit.snap(pos.x()), block_edit.snap(pos.y())
            size = BEND_SIZE
            self._ghost(QRectF(x - size / 2, y - size / 2, size, size))
        elif self._mode == "link" and self._link_from is not None:
            start = self.box_of(f"block:{self._link_from}")
            anchor = self.port_items.get((self._link_from, self._link_port or ""))
            if start is not None:
                path = QPainterPath(anchor[1] if anchor else QPointF(*start.centre))
                path.lineTo(pos)
                line = QGraphicsPathItem(path)
                pen = QPen(_select(), 2.0, Qt.PenStyle.DashLine)
                pen.setCosmetic(True)
                line.setPen(pen)
                line.setZValue(10_002)
                self.scene().addItem(line)
                self._ghosts.append(line)
            self._target = self.block_near(pos, self._link_from)
            if self._target is not None:
                box = self.box_of(f"block:{self._target}")
                if box is not None:
                    self._ghost(QRectF(box.x, box.y, box.width, box.height), colour=_target())
                self._light_fitting(self._target, pos)
            elif self.editable and self.block_at(pos) is None:
                # empty ground: the outline of the new block that a release here adds (R37)
                self._ghost(QRectF(pos.x() - BLOCK_W / 2, pos.y() - BLOCK_H / 2, BLOCK_W, BLOCK_H))
        event.accept()

    def _light_fitting(self, target: str, pos: QPointF) -> None:
        """While a link from a port is dragged over `target`: its ports that fit glow, and the
        one that the link would snap to glows the most."""
        if self._link_from is None or self._link_port is None:
            return
        fits = [
            q.connector
            for _p, q in fitting(self.ports, self._link_from, target, self._link_port)
            if q is not None
        ]
        snap = self.snapped_port(self._link_from, self._link_port, target, pos)
        for connector in dict.fromkeys([*fits, *([snap] if snap else [])]):
            entry = self.port_items.get((target, connector))
            if entry is None:
                continue
            glow = QGraphicsPathItem(entry[0].path())
            colour = _target()
            wide = QPen(colour, 6.0 if connector == snap else 3.5)
            wide.setCosmetic(True)
            glow.setPen(wide)
            glow.setZValue(10_003)
            self.scene().addItem(glow)
            self._ghosts.append(glow)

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
        self._link_port, self._bend = None, None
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
        port, bend = self._link_port, self._bend
        self._clear_drag()
        if mode in ("bend", "bend-new"):
            self._release_bend(mode, bend, pos, dragged)
        elif mode == "move" and dragged:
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
                end = self.snapped_port(source, port, target, pos)
                if port is not None or end is not None:
                    self.port_link_requested.emit(source, target, port, end)
                else:
                    self.link_requested.emit(source, target)
            elif not dragged and source is not None:
                self.select([f"block:{source}"])
            elif source is not None and self.editable and self.block_at(pos) is None:
                # let go on empty ground: a new block there with the link (R37)
                self.ground_link_requested.emit(source, port, pos.x(), pos.y())
        event.accept()

    def _release_bend(
        self, mode: str, bend: tuple[str, int] | None, pos: QPointF, dragged: bool
    ) -> None:
        """The end of a drag of a bend point (it moves) or of the selected link (a new one)."""
        if not dragged:
            return
        if mode == "bend" and bend is not None:
            self.move_bend(bend[0], bend[1], (pos.x(), pos.y()))
        elif mode == "bend-new" and self.selected:
            self.add_bend(name_of(self.selected[0]), (pos.x(), pos.y()))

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

    def add_bend(self, iid: str, pt: tuple[float, float]) -> None:
        """A new bend point of the link `iid` at `pt` (one undo step)."""
        self.edit_requested.emit(
            lambda d: block_edit.add_bend(d, iid, pt)[0],
            S.BLK_UNDO_BEND_ADD.format(id=iid),
            None,
        )

    def move_bend(self, iid: str, index: int, pt: tuple[float, float]) -> None:
        """The bend point `index` of the link `iid` to `pt` (one undo step)."""
        self.edit_requested.emit(
            lambda d: block_edit.move_bend(d, iid, index, pt),
            S.BLK_UNDO_BEND_MOVE.format(id=iid),
            None,
        )

    def remove_bend(self, iid: str, index: int) -> None:
        """The link `iid` without its bend point `index` (one undo step)."""
        self.edit_requested.emit(
            lambda d: block_edit.remove_bend(d, iid, index),
            S.BLK_UNDO_BEND_REMOVE.format(id=iid),
            None,
        )

    def straighten(self, iid: str) -> None:
        """The link `iid` without bend points (one undo step)."""
        self.edit_requested.emit(
            lambda d: block_edit.straighten(d, iid), S.BLK_UNDO_STRAIGHTEN.format(id=iid), None
        )

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            return
        pos = self.mapToScene(event.position().toPoint())
        bend = self.bend_at(pos)
        if bend is not None and self.editable:  # a double-click takes a bend point away
            self.remove_bend(*bend)
            event.accept()
            return
        hit = self.port_at(pos)
        if hit is not None:  # a double-click on a port: its name and interface
            self.port_edit_requested.emit(*hit)
            event.accept()
            return
        key = self.key_at(pos)
        sub = None if key is None else self.diagram.subsystem(name_of(key))
        if key is not None and sub is not None and sub.folded:  # a folded frame: unfold it
            self.select([key])
            self.unfold_requested.emit(sub.name)
        elif key is None or kind_of(key) == "subsystem" and self._in_frame_ground(key, pos):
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

    # ---- the keyboard (roadmap R86) ---------------------------------------------------------
    ARROWS = {
        Qt.Key.Key_Left: (-1, 0),
        Qt.Key.Key_Right: (1, 0),
        Qt.Key.Key_Up: (0, -1),
        Qt.Key.Key_Down: (0, 1),
    }

    def walk_order(self) -> list[str]:
        """The keys that Tab walks: the drawn blocks (and folded frames) in reading order, then
        the drawn links in the order of the diagram (HF7-11)."""
        out = []
        for name in block_edit.reading_order(self.diagram):
            kind = "block" if self.diagram.block(name) is not None else "subsystem"
            out.append(f"{kind}:{name}")
        links = [f"interface:{i.id}" for i in self.diagram.interfaces]
        return out + [k for k in links if self.has(k)]

    def walk_name(self, key: str) -> str:
        """The name of a walked item for the status bar: a block by its name, a link by its
        name and its two ends ("28 V power (OBC to PCDU)")."""
        link = self.diagram.interface(name_of(key)) if kind_of(key) == "interface" else None
        if link is None:
            return name_of(key)
        words = dict(name=link.name or link.id, a=link.from_block, b=link.to_block)
        hidden = [end for end in (link.from_block, link.to_block) if self.hidden(end)]
        if hidden:  # its line is drawn to the box of the folded frame (VIS6-05)
            fold = self.diagram.fold_of(hidden[0])
            return S.SYS_CANVAS_LINK_FOLDED.format(**words, end=hidden[0], fold=fold)
        return S.SYS_CANVAS_LINK.format(**words)

    def walk(self, back: bool = False) -> str | None:
        """Select the next block in reading order (`back`: the previous one), then the links,
        from the item walked to last (else the last selected one), and bring it into view; with
        none selected the first (`back`: the last). The items kept with Ctrl+Space stay selected
        with it (`keep_walked`). After the last item (before the first) the focus moves on from
        the canvas, as on the Harness tab, so that Tab never traps the keyboard (A11Y-05).
        Returns its key (None: the diagram has no block, or the focus moved on)."""
        order = self.walk_order()
        here = [self.walked] if self.walked in order else self.selected
        at = [order.index(k) for k in here if k in order]
        if at and not 0 <= at[-1] + (-1 if back else 1) < len(order):
            words = S.SYS_LEFT_FIRST if back else S.SYS_LEFT_LAST
            self.message.emit(words.format(name=self.walk_name(order[at[-1]])))
            super().focusNextPrevChild(not back)
            return None
        key = block_edit.next_in_order(order, here, back)
        if key is None:
            return None
        kept = [k for k in self.kept if k in self.selected]
        self.select([*kept, key])
        self.walked, self.kept = key, kept
        self._style_marks()
        self.reveal([key])
        words = S.BLK_WALKED_LINK if kind_of(key) == "interface" else S.BLK_WALKED
        at_now = dict(name=self.walk_name(key), at=order.index(key) + 1, of=len(order))
        if [k for k in kept if k != key]:
            words = S.BLK_WALKED_WITH
            at_now["n"] = len(self.selected)
        self.message.emit(words.format(**at_now))
        return key

    def keep_walked(self) -> str | None:
        """Ctrl+Space (HF7-11): the item that Tab walked to stays in the selection, so that the
        next Tab adds the next item to it; on an item kept already, it goes out of the
        selection. With a selection made otherwise (a click, Go to), the selection stays and
        the next Tab adds to it. Returns the key of the item (None: nothing to keep)."""
        key = self.walked
        if key is None:
            if not self.selected:
                self.message.emit(S.BLK_KEEP_NONE)
                return None
            key = self.selected[-1]
            kept = list(self.selected)
        else:
            kept = [k for k in self.kept if k in self.selected]
        out = key in self.kept
        kept = [k for k in kept if k != key] if out else [*dict.fromkeys([*kept, key])]
        self.select(kept)
        self.walked, self.kept = key, kept
        self._style_marks()
        words = S.BLK_UNKEPT if out else S.BLK_KEPT
        self.message.emit(words.format(name=self.walk_name(key), n=len(self.selected)))
        return key

    def _nudge_key(self, event: QKeyEvent) -> bool:
        """An arrow key: True when it asked to move the selection (`nudge_requested`)."""
        step = self.ARROWS.get(Qt.Key(event.key()))
        mods = event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
        shift = mods == Qt.KeyboardModifier.ShiftModifier
        if step is None or not (shift or mods == Qt.KeyboardModifier.NoModifier):
            return False
        names = self._moving()
        if not names or not self.editable or self._mode is not None:
            return False  # nothing to move: the arrows scroll the view, as before
        size = block_edit.GRID * (block_edit.NUDGE_BIG if shift else 1)
        self.nudge_requested.emit(names, step[0] * size, step[1] * size)
        return True

    def _link_key_refused(self, event: QKeyEvent) -> bool:
        """The key of Link selected blocks while the action is greyed: the status bar says
        what to select (a greyed action takes no key, so it would do nothing without a word)."""
        act = self.link_selected_action
        if act is None or act.isEnabled() or act.shortcut().isEmpty():
            return False
        if QKeySequence(event.keyCombination()) != act.shortcut():
            return False
        self.message.emit(act.toolTip())
        return True

    def focusOutEvent(self, event: QFocusEvent) -> None:
        self.nudge_ended.emit()  # the focus away (a field, a menu, another window): run over
        super().focusOutEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        self._fit_on_show = False  # the person works on the view: its zoom stays
        if self._nudge_key(event):
            event.accept()
            return
        if event.key() not in (
            Qt.Key.Key_Shift,
            Qt.Key.Key_Control,
            Qt.Key.Key_Alt,
            Qt.Key.Key_Meta,
        ):
            self.nudge_ended.emit()  # any other key ends a run of arrow keys
        if QKeySequence(event.keyCombination()) == QKeySequence("Shift+F10"):
            self.open_selection_menu()  # the menu of the selection by keyboard (HF8-14)
            event.accept()
            return
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.properties_requested.emit()
            event.accept()
            return
        if self._link_key_refused(event):
            event.accept()
            return
        if event.key() == Qt.Key.Key_Escape:
            if self._mode is not None:
                self._clear_drag()
            elif self.link_mode:
                self.set_link_mode(False)
            elif self.selected or self.lit is None:
                self.select([])
            else:  # nothing selected: Esc ends the highlight (R57)
                self.highlight_end_requested.emit()
            event.accept()
            return
        super().keyPressEvent(event)

    def contextMenuEvent(self, event: QContextMenuEvent) -> None:
        if event.reason() == QContextMenuEvent.Reason.Keyboard:
            # the Menu key: the menu of the selection, not of the item under the pointer or of
            # the point Qt gives (it offered the ground menu, where Enter adds a block: HF8-14)
            self.open_selection_menu()
            return
        pos = self.mapToScene(event.pos())
        self.menu_point = (pos.x(), pos.y())
        self.menu_bend = self.bend_at(pos)
        self.menu_port = None if self.menu_bend else self.port_at(pos)
        if self.menu_bend is not None:
            actions = list(self.bend_actions)
        elif self.menu_port is not None:
            block = f"block:{self.menu_port[0]}"
            if block not in self.selected:
                self.select([block])
            actions = list(self.port_actions)
        else:
            key = self.key_at(pos)
            if key is not None and key not in self.selected:
                self.select([key])
            actions = self._menu_of(key)
        self._popup(actions, event.globalPos())

    def _menu_of(self, key: str | None) -> list[QAction]:
        """The entries of the menu of the item `key` (None: of empty ground)."""
        if key is None:
            return list(self.ground_actions)
        extra = {
            "subsystem": self.frame_actions,
            "interface": self.link_actions,
            "block": self.block_actions,
        }
        return [*self.item_actions, *extra.get(kind_of(key), [])]

    def open_selection_menu(self) -> QMenu | None:
        """The menu of the selection by keyboard (the Menu key, Shift+F10: HF8-14): of the item
        walked to (else the last selected one), brought into view and placed at it; with
        nothing selected the menu of empty ground, in the middle of the view. The menu of a
        block holds the port entries too, as a port cannot be walked to; the entries that need
        a point of the canvas are left out. Returns the menu (None: it has no entry)."""
        self.menu_port, self.menu_bend = None, None  # the last right click does not count
        key = self.walked if self.walked in self.selected else None
        if key is None and self.selected:
            key = self.selected[-1]
        view = self.viewport().rect()
        at = view.center()
        if key is not None:
            self.reveal([key])
            box = self.box_of(key)
            rect = QRectF()
            if box is not None:
                rect = QRectF(box.x, box.y, box.width, box.height)
            else:  # a link: round its drawn line
                for item in self.items_of(key):
                    rect = rect.united(item.sceneBoundingRect())
            if not rect.isNull() and view.contains(self.mapFromScene(rect.center())):
                at = self.mapFromScene(rect.center())
        point = self.mapToScene(at)
        self.menu_point = (point.x(), point.y())
        actions = self._menu_of(key)
        if key is not None and kind_of(key) == "block":
            actions += [a for a in self.port_actions if a not in actions]
        actions = [a for a in actions if a not in self.point_actions]
        return self._popup(actions, self.viewport().mapToGlobal(at))

    def _popup(self, actions: list[QAction], at: QPoint) -> QMenu | None:
        """Open a menu of `actions` at the global point `at` (None: no entry). A menu that is
        open already stays the one (a key and a menu event of one press open one menu)."""
        if not actions:
            return None
        old = self.context_menu
        if old is not None:
            if old.isVisible():
                return old
            old.deleteLater()
        menu = QMenu(self)
        menu.setObjectName("system_canvas_menu")
        for act in actions:
            menu.addAction(act)
        self.context_menu = menu
        menu.popup(at)
        return menu


Edit = Callable[[Diagram], Diagram]
