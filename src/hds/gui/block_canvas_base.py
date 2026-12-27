# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The lowest layer of the canvas of the block diagram (`hds.gui.block_canvas`, roadmap R137): its
state and signals, the diagram drawn (faint parts, ports, change marks), the selection and its
marks, the words a screen reader hears, and the bend points of the selected link."""

from __future__ import annotations

import time
from collections.abc import Mapping
from typing import cast

from PySide6.QtCore import QPoint, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QAction,
    QBrush,
    QColor,
    QPainter,
    QPainterPathStroker,
    QPen,
)
from PySide6.QtWidgets import (
    QApplication,
    QGraphicsItem,
    QGraphicsPathItem,
    QGraphicsRectItem,
    QGraphicsScene,
    QGraphicsView,
    QMenu,
    QWidget,
)

from hds.block_outputs import (
    MUTED,
    PAPER,
    ChangeMarks,
    Drawing,
    LinkStatus,
    Shape,
    Text,
    bundles,
    drawn_lines,
    item_key,
)
from hds.block_ports import Port, fitting
from hds.blocks import Box, Diagram
from hds.gui import strings as S
from hds.gui.a11y import plural, say_description
from hds.gui.block_canvas_items import (
    BEND,
    BEND_SIZE,
    FAINT,
    HANDLE,
    KEY,
    LINK_GLOW,
    PORT,
    PORT_FREE,
    PORT_GAP,
    PORT_H,
    PORT_TEXT,
    PORT_W,
    ROOM,
    TextItem,
    _select,
    kind_of,
    line_colour,
    name_of,
    port_tab,
    screen,
    shape_item,
)
from hds.gui.block_drawing_job import DrawingJobs, DrawingRequest
from hds.gui.theme import current_theme

# a drawing longer than this makes the next ones in a worker, so the window answers meanwhile
# (300 to 400 links, or right-angle lines: 1 to 10 s); the window thread draws again once the
# last DRAWINGS_SEEN took less than QUICK_AGAIN of it (LAG-01, LAG-10)
BACKGROUND_AFTER_S = 0.25
QUICK_AGAIN = 0.5
DRAWINGS_SEEN = 3


class BlockCanvasBase(QGraphicsView):
    """The state of the canvas, the diagram drawn and the selection (roadmap R137): the lowest
    layer of `BlockCanvas`."""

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
    drawn = Signal()  # a drawing made in the worker is shown (`show_diagram`)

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
        self.boundary = ""  # the subsystem whose boundary Highlight shows (R170, CHKF-18)
        self.selected: list[str] = []
        # the keyboard selection (HF7-11): the item that Tab walked to last (`walk`) and the
        # items that Ctrl+Space kept in the selection (`keep_walked`); both go when the
        # selection changes in another way (a click, Esc, Go to, an edit)
        self.walked: str | None = None
        self.kept: list[str] = []
        # the selection that the Tab walk made and its line, the description while it holds
        self.walk_said: tuple[tuple[str, ...], str] | None = None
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
        self._described: str | None = None  # the description, without the drawing (`_announce`)
        self._items: dict[str, list[QGraphicsItem]] = {}
        # the items of the last drawing by shape, with the theme, font and origin they were made
        # in: kept for the next drawing (`_build`)
        self._kept: dict[Shape, list[QGraphicsItem]] = {}
        self._kept_look: tuple[object, ...] = ()
        self._kept_ports: dict[tuple[object, ...], list[QGraphicsItem]] = {}
        # the items moved to the new place of their block before the drawing came (`_move_ahead`)
        self._ahead: list[tuple[QGraphicsItem, QPointF]] = []
        self._drawn_lines: tuple[Diagram, dict[str, str | None]] | None = None
        # the drawing that the canvas shows or waits for, and whether the last one took longer
        # than BACKGROUND_AFTER_S: the next is then made in a worker (`DrawingJobs`)
        self._request: DrawingRequest | None = None
        self.slow = False
        self._times: list[float] = []  # how long the last drawings took (`_took`)
        self._drawing = DrawingJobs(self)
        self._waiting: DrawingRequest | None = None  # for the worker, once the change is done
        self._drawing.drawn.connect(self._drawn)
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
        self.show_diagram(
            self.diagram, None, self.status, self.ports, self.lit, self.marks, self.boundary
        )

    # ---- showing the diagram -----------------------------------------------------------------
    def show_diagram(
        self,
        diagram: Diagram,
        selected: list[str] | None = None,
        status: Mapping[str, LinkStatus] | None = None,
        ports: Mapping[str, tuple[Port, ...]] | None = None,
        lit: frozenset[str] | None = None,
        marks: ChangeMarks | None = None,
        boundary: str = "",
    ) -> None:
        """Draw `diagram` (the whole scene again: a block diagram is small), then select
        `selected` (None: what is still there of the selection). `status`: the state of each
        interface (`hds.block_verify.link_status`), drawn as `blocks export` would; None: the
        plan. `ports`: the ports of the blocks (`hds.block_ports.block_ports`; None: none). `lit`:
        the keys of the items that a highlight keeps as they are, the rest is drawn faint (None:
        no highlight; roadmap R57). `marks`: the changes since a revision, outlined and named in
        a line under the title as in the exported picture (Changed since…, VIS3-07). `boundary`:
        the subsystem whose boundary Highlight shows, its frame marked as in the picture (R170,
        CHKF-18)."""
        before, self.diagram = self.diagram, diagram
        self.boundary = boundary
        self.status = status
        self.lit = lit
        self.marks = marks
        self.ports = ports or {}
        self._clear_drag()
        request = DrawingRequest(diagram, status, marks, boundary)
        self._request = request
        self._drawing.stop()  # the drawing of an older state is wanted no more
        keep = self.selected if selected is None else selected
        if self.slow:  # a big diagram: drawn in a worker, the window answers (LAG-01, LAG-10)
            # the worker starts when the window has done the rest of the change (the side
            # panel, the head, the save): beside a running worker each took twice as long, and
            # the scan of the folder for the side panel up to ten times (LAG-10)
            if self._waiting is None:
                QTimer.singleShot(0, self, self._ask)  # dropped with the canvas
            self._waiting = request
            # the pointer says that the drawing follows (the lines still go where they went): a
            # drop that seems to have done nothing is not made twice
            self.viewport().setCursor(Qt.CursorShape.BusyCursor)
            self._move_ahead(before)
            self.select([k for k in keep if self.has(k)], emit=True)
            return
        start = time.perf_counter()
        d = request.draw()
        self._took(time.perf_counter() - start)
        self._build(d)
        self.select([k for k in keep if self.has(k)], emit=True)

    def _drawn(self, request: DrawingRequest, d: Drawing, seconds: float) -> None:
        """The drawing of `request` made in the worker: shown when it is the newest request,
        with the selection of now. A diagram that draws quickly again is drawn here again."""
        self._took(seconds)
        if request is not self._request:  # drawn here meanwhile
            return
        self.viewport().setCursor(
            Qt.CursorShape.CrossCursor if self.link_mode else Qt.CursorShape.ArrowCursor
        )
        self._build(d)
        self.select([k for k in self.selected if self.has(k)], emit=False)
        self._describe_drawing()  # no longer follows
        self.drawn.emit()

    def _move_ahead(self, before: Diagram) -> None:
        """While the drawing is made in the worker: the items of each block and frame that only
        moved (the same size) go to its new place at once, with the ports of a block, so that a
        dropped block stays where it was dropped (it went back to its old place for the 2 to
        10 s of the drawing of a big diagram). The lines follow with the drawing; until then the
        moved items are kept apart (`_ahead`) and go back before the drawing is shown."""
        moves: dict[str, QPointF] = {}
        pairs: list[tuple[str, str, Box | None, Box | None]] = []
        for b in self.diagram.blocks:
            old = before.block(b.name)
            pairs.append(("block", b.name, None if old is None else old.box, b.box))
        for f in self.diagram.subsystems:
            frame = before.subsystem(f.name)
            pairs.append(("subsystem", f.name, None if frame is None else frame.box, f.box))
        for kind, name, then, now in pairs:
            if then is None or now is None or (then.width, then.height) != (now.width, now.height):
                continue
            if (then.x, then.y) != (now.x, now.y):
                moves[item_key(kind, name)] = QPointF(now.x - then.x, now.y - then.y)
        if not moves:
            return
        for item in self.scene().items():
            port = item.data(PORT)
            key = item.data(KEY) if port is None else item_key("block", port[0])
            by = moves.get(key) if isinstance(key, str) else None
            if by is not None and item.parentItem() is None:
                self._ahead.append((item, item.pos()))
                item.setPos(item.pos() + by)

    def _took(self, seconds: float) -> None:
        """A drawing took `seconds`: the canvas is slow while one of the last DRAWINGS_SEEN
        took longer than BACKGROUND_AFTER_S, and stays slow until they all took less than
        QUICK_AGAIN of it (the first drawing of a big diagram places every
        label, the next only the labels around a change: a quick redraw is no sign that the
        next change draws quickly)."""
        self._times = [*self._times, seconds][-DRAWINGS_SEEN:]
        self.slow = max(self._times) > BACKGROUND_AFTER_S * (QUICK_AGAIN if self.slow else 1.0)

    def _ask(self) -> None:
        """Give the newest request to the worker (`show_diagram`)."""
        request, self._waiting = self._waiting, None
        if request is not None and request is self._request:
            self._drawing.ask(request)

    def drawing_follows(self) -> bool:
        """True while a drawing is still to come from the worker."""
        return self._waiting is not None or self._drawing.busy()

    def finish_drawing(self) -> None:
        """Wait for the drawing made in the worker and show it (a test, a picture of the canvas;
        nothing to wait for while the diagram draws quickly)."""
        self._ask()
        self._drawing.finish()

    def _build(self, d: Drawing) -> None:
        """The items of the drawing `d` on the scene, in place of all items before. An item of
        the drawing before whose shape is in `d` again stays on the scene, with the place of the
        shape in `d` (its z value): only the items of the shapes that changed are made again, so
        a change in a big diagram shows sooner (LAG-01; a new item costs its making and the
        working out of its outline). The scene is the same as one made from nothing: nothing
        else is kept, the faint look and the tooltips are set again, and in another theme or
        font every item is made again."""
        scene = self.scene()
        # the items moved ahead of the drawing and a label lifted off the bend handles go back
        for item, pos in [*self._ahead[::-1], *self._lifted]:
            if item.scene() is scene:
                item.setPos(pos)
        self._ahead = []
        look = (current_theme().name, QApplication.font().key(), d.origin)
        kept = self._kept if self._kept_look == look else {}
        ports = self._kept_ports if self._kept_look == look else {}
        self.overlay = []
        self._lifted = []
        self._items = {}
        chosen: list[QGraphicsItem | None] = []
        for s in d.shapes:
            same = kept.get(s)
            chosen.append(same.pop() if same else None)
        stays = {id(item) for item in chosen if item is not None}
        stays |= {id(item) for items in ports.values() for item in items}
        for item in scene.items():  # the rest goes: the items of before, ports, marks
            if item.parentItem() is None and id(item) not in stays:
                scene.removeItem(item)
        dx, dy = d.origin
        self._kept, self._kept_look = {}, look
        for z, (s, old) in enumerate(zip(d.shapes, chosen, strict=True)):
            item = old if old is not None else shape_item(s, dx, dy)
            if old is None:
                if s.key is not None:
                    item.setData(KEY, s.key)
                scene.addItem(item)
            else:
                if item.opacity() != 1.0:
                    item.setOpacity(1.0)
                if item.toolTip():
                    item.setToolTip("")
            item.setZValue(z)
            self._kept.setdefault(s, []).append(item)
            if s.key is not None:
                self._items.setdefault(s.key, []).append(item)
        for iid, members in bundles(self.diagram).items():  # what a bundle line draws (HF4-12)
            tip = S.BLK_BUNDLE_TIP.format(n=len(members), ids=", ".join(members))
            for drawn in self._items.get(f"interface:{iid}", []):
                drawn.setToolTip(tip)
        self._draw_ports(len(d.shapes), ports)
        self._fade()
        rect = scene.itemsBoundingRect().adjusted(-ROOM, -ROOM, ROOM, ROOM)
        scene.setSceneRect(rect.united(QRectF(-ROOM, -ROOM, 2 * ROOM, 2 * ROOM)))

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

        def away(
            pt: QPointF,
        ) -> float:  # how far the point is from the block (0: on it)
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

    def _draw_ports(self, z: int, kept: dict[tuple[object, ...], list[QGraphicsItem]]) -> None:
        """The tab and the name of each port; a tab or name of before that is the same again
        (`kept`) stays on the scene. The tabs and names stack in the order they are made, so
        an overlap looks as on a scene made from nothing."""
        self.port_items = {}
        scene = self.scene()
        made: dict[tuple[object, ...], list[QGraphicsItem]] = {}
        order: list[QGraphicsItem] = []

        def kept_item(key: tuple[object, ...]) -> QGraphicsItem | None:
            same = kept.get(key)
            if not same:
                return None
            item = same.pop()
            if item.opacity() != 1.0:
                item.setOpacity(1.0)
            return item

        def new_item(key: tuple[object, ...], item: QGraphicsItem) -> QGraphicsItem:
            item.setData(PORT, key[1:3])
            scene.addItem(item)
            return item

        for block, ports in self.ports.items():
            places = self.port_places(block)
            b = self.diagram.block(block)
            if b is None or b.box is None or self.hidden(block):
                continue
            for port in ports:
                if port.connector not in places:
                    continue
                pt, side = places[port.connector]
                colour = self._link_colour(port.links[0]) if port.links else screen(PORT_FREE)
                fill = colour if port.built else screen(PAPER)
                tip = self.port_tip(port)
                key: tuple[object, ...] = ("tab", block, port.connector, pt.x(), pt.y(), side)
                key += (colour.rgba(), fill.rgba(), port.free, tip)
                item = kept_item(key) or new_item(
                    key, port_tab(pt, side, colour, fill, port.free, tip)
                )
                made.setdefault(key, []).append(item)
                order.append(item)
                self.port_items[(block, port.connector)] = (cast(QGraphicsPathItem, item), pt)
                if not self._end_named(port):
                    key = ("name", block, port.connector, pt.x(), pt.y(), side)
                    item = kept_item(key) or new_item(key, self._port_label(port, pt, side))
                    made.setdefault(key, []).append(item)
                    order.append(item)
        for items in kept.values():  # a tab or name of before that is not there again
            for item in items:
                scene.removeItem(item)
        tabs = sum(1 for item in order if isinstance(item, QGraphicsPathItem))
        n = {True: 0, False: 0}
        for item in order:  # tabs over the drawing, names over the tabs, each in its order
            is_tab = isinstance(item, QGraphicsPathItem)
            share = n[is_tab] / ((tabs if is_tab else len(order) - tabs) + 1)
            item.setZValue(z + (1 if is_tab else 2) + share)
            n[is_tab] += 1
        self._kept_ports = made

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

    def _port_label(self, port: Port, pt: QPointF, side: str) -> QGraphicsItem:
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
        return label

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
        return self.drawn_lines().get(name) == name

    def drawn_lines(self) -> dict[str, str | None]:
        """`drawn_lines` of the diagram, worked out once for each diagram: the Tab order and
        the head asked it for each link, so a head refresh took items x links (LAG-12)."""
        known = self._drawn_lines
        if known is None or known[0] is not self.diagram:
            known = self._drawn_lines = (self.diagram, drawn_lines(self.diagram))
        return known[1]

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
        walked = self.walk_said
        if walked is not None and walked[0] == tuple(self.selected):
            return walked[1]  # the Tab walk's line: the selection and its place in one (A11Y3-07)
        self.walk_said = None  # the selection changed in another way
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
        """Set the description and tell a screen reader that it changed (on Windows also
        announced while the canvas has the focus: A11YWIN-01). While a drawing follows from the
        worker the description ends in `S.SYS_CANVAS_DRAWING_FOLLOWS`, which is not announced:
        NVDA+Tab on the canvas says it (LAG3-08); one notice per change would be chatty."""
        text = self.describe()
        if text != self._described:
            self._described = text
            say_description(self, self._with_drawing(text), spoken=text)
        else:
            self._describe_drawing()

    def _with_drawing(self, text: str) -> str:
        return f"{text} {S.SYS_CANVAS_DRAWING_FOLLOWS}" if self.drawing_follows() else text

    def _describe_drawing(self) -> None:
        """Add or take away the end of the description that says that the drawing follows,
        with no announcement (`_announce`)."""
        text = self._with_drawing(self._described if self._described is not None else "")
        if self._described is not None and text != self.accessibleDescription():
            self.setAccessibleDescription(text)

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
                item.pos().x(),
                item.pos().y() - (rect.bottom() - min(h.top() for h in hit)),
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
            box.x + box.width - HANDLE / 2,
            box.y + box.height - HANDLE / 2,
            HANDLE,
            HANDLE,
        )

    def _clear_ghosts(self) -> None:
        for item in self._ghosts:
            self.scene().removeItem(item)
        self._ghosts = []

    def _clear_drag(self) -> None:
        self._clear_ghosts()
        self._press, self._mode, self._link_from, self._target = None, None, None, None
        self._link_port, self._bend = None, None
        self._pan_from = None
