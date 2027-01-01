# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The middle layer of the canvas of the block diagram (`hds.gui.block_canvas`, roadmap R137), on
`BlockCanvasBase`: what lies under a point, zoom and fit, the edits that a drag asks for (move,
resize, bend points), the walk by keyboard and the menu of the selection; and a change that
draws nothing new (the notes of a block) keeps the drawing (LAG3-04)."""

from __future__ import annotations

import time
from collections.abc import Mapping
from dataclasses import replace
from typing import Any

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import (
    QAction,
    QBrush,
    QColor,
    QKeyEvent,
    QKeySequence,
    QPen,
    QResizeEvent,
    QShowEvent,
    QWheelEvent,
)
from PySide6.QtWidgets import (
    QApplication,
    QGraphicsItem,
    QGraphicsPathItem,
    QGraphicsRectItem,
    QMenu,
)

from hds import block_edit
from hds.block_outputs import (
    FRAME_HEAD,
    ChangeMarks,
    Drawing,
    Line,
    LinkStatus,
    folded_view,
    item_key,
    layout,
    quick_lines,
)
from hds.block_ports import Port, fitting
from hds.blocks import Box, Diagram
from hds.gui import strings as S
from hds.gui.a11y import status_hushed
from hds.gui.block_canvas_base import BlockCanvasBase
from hds.gui.block_canvas_items import (
    EDGE,
    KEY,
    MAX_ZOOM,
    MIN_ZOOM,
    NEAR,
    PORT,
    ZOOM_STEP,
    _select,
    _target,
    kind_of,
    name_of,
    shape_item,
)
from hds.gui.block_drawing_job import DrawingRequest
from hds.gui.theme import current_theme

# how long text typed after a refused Link selected blocks is held back from the canvas commands,
# counted from the refusal and again from each held key (WALK-03)
TYPING_GUARD_S = 3.0
_MODIFIER_KEYS = (Qt.Key.Key_Shift, Qt.Key.Key_Control, Qt.Key.Key_Alt, Qt.Key.Key_Meta)
#: the diagram opens at this zoom at least (VIS10-03): the names of the links, the ports and the
#: second line of a block, about 11 px at 100 %, are about 8 px here; a laptop opened the flatsat
#: example at 53 % (5 to 6 px)
OPEN_FLOOR = 0.75


class BlockCanvasView(BlockCanvasBase):
    """What lies under a point, zoom and fit, the edits a drag asks for, the walk by keyboard and
    the menus (roadmap R137), on `BlockCanvasBase`."""

    _shown: tuple[DrawingRequest, Drawing] | None = None  # the request and drawing on the scene
    _shown_look: tuple[object, ...] = ()  # the theme, font, ports and highlight it was built in
    _ask_on_show = False  # a drawing waits for the hidden tab to show (`_ask`)
    _fit_floor = True  # the fit of an opening (`fit`), not the Fit of the person (`fit_all`)
    # the lines of a moved block drawn before the drawing comes (`_show_quick`, LAG4-01): their
    # points, their items, and the items of the drawing shown that they hide
    # (these class values stay empty: `_drop_quick` gives each canvas its own)
    _quick_points: dict[str, tuple[tuple[float, float], ...]] = {}
    _quick_items: list[QGraphicsItem] = []
    _quick_hidden: list[QGraphicsItem] = []
    # the lines of the drawing shown, by link (`_lines_of`)
    _quick_lines_of: tuple[Drawing, dict[str, Any]] | None = None

    # ---- a change that draws nothing new (LAG3-04) --------------------------------------------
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
        """`BlockCanvasBase.show_diagram`, but when the drawing would be the one of the last
        request (`DrawingRequest.same`: only the notes, requirements or own fields of an item
        changed), nothing is drawn again: the drawing on its way stays wanted, or the scene
        stays (made again from the drawing it shows when the ports, the highlight, the theme or
        the font changed). With right-angle lines 400 links took 7-9 s to draw again after an
        edit of the notes of a block."""
        last, shown = self._request, self._shown
        follows = self.drawing_follows()
        request = DrawingRequest(diagram, status, marks, boundary)
        on_scene = shown is not None and shown[0] is last
        if last is None or not (follows or on_scene) or not last.same(request):
            before = self.diagram
            super().show_diagram(diagram, selected, status, ports, lit, marks, boundary)
            if self.drawing_follows():
                self._show_quick(before)
            return
        self.diagram, self.boundary, self.status, self.lit = diagram, boundary, status, lit
        self.marks, self.ports = marks, ports or {}
        self._clear_drag()
        keep = self.selected if selected is None else selected
        if not follows and shown is not None and self._look() != self._shown_look:
            self._build(shown[1])
        self.select([k for k in keep if self.has(k)], emit=True)

    def _look(self) -> tuple[object, ...]:
        """What the scene shows besides the drawing: the theme, the font, ports and highlight."""
        font = QApplication.font().key()
        return (current_theme().name, font, dict(self.ports), self.lit)

    def _build(self, d: Drawing) -> None:
        self._drop_quick()
        super()._build(d)
        self._shown = (self._request, d) if self._request is not None else None
        self._shown_look = self._look()

    # ---- the lines of a moved block at once (LAG4-01) -----------------------------------------
    def _show_quick(self, before: Diagram) -> None:
        """While the drawing of a change follows from the worker: the lines of each block that
        only moved (`_move_ahead` put its items in the new place) are routed at once around the
        lines shown (`quick_lines`) and drawn in place of their old lines, with the look of the
        drawing shown, until the drawing comes (`_build`). With 400 right-angle links the drawing
        took 12 s on a Windows runner, while the lines of the dropped block stayed at its old
        place. Only the scene shows them: what is saved, exported or printed is made from the
        diagram (`drawing`), never from the scene. Labels and jumps of these lines come with
        the drawing; folded subsystems draw what the canvas cannot route here: nothing then."""
        shown = self._shown
        diagram = self.diagram
        quick = self._quick_points
        if shown is None or folded_view(diagram)[2]:
            self._drop_quick()
            return
        moved = set()
        for b in diagram.blocks:
            old = before.block(b.name)
            if old is None or old.box is None or b.box is None:
                continue
            then, now = old.box, b.box
            if (then.width, then.height) == (now.width, now.height) and (then.x, then.y) != (
                now.x,
                now.y,
            ):
                moved.add(b.name)
        ids = {i.id for i in diagram.interfaces if moved & {i.from_block, i.to_block}}
        if not ids and not quick:
            return
        d = shown[1]
        lines_of = self._lines_of(d)
        kept = {iid: pts for iid, (pts, _) in lines_of.items()}
        kept.update(quick)
        new = quick_lines(diagram, layout(diagram), kept, ids)
        alive = {i.id for i in diagram.interfaces}
        points = {k: tuple(v) for k, v in {**quick, **new}.items() if k in alive}
        self._drop_quick()
        self._quick_points = points
        lines = {item_key("interface", iid) for iid in {*quick, *points}}
        for iid, pts in points.items():
            key = item_key("interface", iid)
            for s in lines_of.get(iid, ((), ()))[1]:
                was = self._kept.get(s)
                item = shape_item(replace(s, points=pts), 0.0, 0.0)
                item.setData(KEY, key)
                if was:
                    item.setZValue(was[0].zValue())
                    item.setOpacity(was[0].opacity())
                self.scene().addItem(item)
                self._quick_items.append(item)
            for item in self._items.get(key, []):
                if item.isVisible():
                    item.setVisible(False)
                    self._quick_hidden.append(item)
        if lines & set(self.selected):  # the selection of a link glows on its quick line
            self.select(list(self.selected), emit=False)

    def _lines_of(
        self, d: Drawing
    ) -> dict[str, tuple[tuple[tuple[float, float], ...], tuple[Line, ...]]]:
        """The line of each link as the drawing `d` shows it (the band and the halo come first:
        the points of the last), as points from its origin, and all its `Line` shapes; worked
        out once per drawing (SPD-06: each drop went through the 137,000 points of the lines
        of a diagram of 658 links)."""
        last = self._quick_lines_of
        if last is not None and last[0] is d:
            return last[1]
        ox, oy = d.origin
        points: dict[str, tuple[tuple[float, float], ...]] = {}
        shapes: dict[str, list[Line]] = {}
        for s in d.shapes:
            if isinstance(s, Line) and s.key is not None and kind_of(s.key) == "interface":
                iid = name_of(s.key)
                points[iid] = tuple((x - ox, y - oy) for x, y in s.points)
                shapes.setdefault(iid, []).append(s)
        out = {iid: (pts, tuple(shapes[iid])) for iid, pts in points.items()}
        self._quick_lines_of = (d, out)
        return out

    def items_of(self, key: str) -> list[QGraphicsItem]:
        """`BlockCanvasBase.items_of`, but the quick lines of `key` in place of the items that
        they hide: the selection glows on the line that shows (PR919-03)."""
        quick = [item for item in self._quick_items if item.data(KEY) == key]
        return quick or super().items_of(key)

    def _drop_quick(self) -> None:
        """Take the lines of `_show_quick` off the scene and show the items they stood for."""
        scene = self.scene()
        for item in self._quick_items:
            if item.scene() is scene:
                scene.removeItem(item)
        for item in self._quick_hidden:
            item.setVisible(True)
        self._quick_items, self._quick_hidden, self._quick_points = [], [], {}

    def quick_lines_shown(self) -> dict[str, tuple[tuple[float, float], ...]]:
        """The points of each line that `_show_quick` draws until the drawing comes."""
        return dict(self._quick_points)

    def key_at(self, pos: QPointF) -> str | None:
        """The key of the topmost diagram item at the scene point `pos` (lines with a little
        room on each side)."""
        room = 4.0
        area = QRectF(pos.x() - room, pos.y() - room, 2 * room, 2 * room)
        for item in self.scene().items(area, Qt.ItemSelectionMode.IntersectsItemShape):
            key = item.data(KEY)
            if not isinstance(key, str) or not item.isVisible():  # (hidden by a quick line)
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
        """Show the diagram as it opens: its blocks, links and frames with the title above them
        (the title was cut at the top: VIS-04), not more than 100 % and, when they do not fit,
        not less than `OPEN_FLOOR`, from their top left corner, with the scroll bars (VIS10-03:
        the whole drawing opened at 53 % on a laptop, with 5 to 6 px names). The legend below
        the drawing is left out: the Fit of the person shows it too (`fit_all`). A fit while the
        canvas is hidden is done again when it shows, and as its size settles, until the person
        zooms, clicks, scrolls or types on it (VIS3-10: it showed at 24 %)."""
        self._fit_floor = True
        if not self.isVisible():
            self._fit_on_show = True
        self._fit_view()

    def fit_all(self) -> None:
        """Fit to window (the button, Ctrl+0): the whole drawing with its title and legend,
        whatever the zoom it takes (not more than 100 %)."""
        self._fit_floor = False
        if not self.isVisible():
            self._fit_on_show = True
        self._fit_view()

    def fit_rect(self) -> QRectF:
        """What the fit shows: everything on the canvas but the legend below the drawing (the
        items with no key below the blocks, links and ports) when the fit is the one of an
        opening (`fit`), else everything."""
        scene = self.scene()
        if not self._items:
            return QRectF()
        if not self._fit_floor:
            return scene.itemsBoundingRect()
        drawn, keyless = QRectF(), []
        for item in scene.items():
            if item.parentItem() is not None or not item.isVisible():
                continue
            if item.data(KEY) is not None or item.data(PORT) is not None:
                drawn = drawn.united(item.sceneBoundingRect())
            else:
                keyless.append(item.sceneBoundingRect())
        if drawn.isEmpty():
            return scene.itemsBoundingRect()
        for r in keyless:  # the title and the legend rows under it stay; the legend goes
            if r.bottom() <= drawn.top() + 0.5:
                drawn = drawn.united(r)
        return drawn

    def _fit_view(self) -> None:
        rect = self.fit_rect()
        if rect.isEmpty():
            self.resetTransform()
            self.centerOn(0.0, 0.0)
            return
        self.fitInView(rect.adjusted(-20, -20, 20, 20), Qt.AspectRatioMode.KeepAspectRatio)
        zoom = self.zoom()
        if zoom > 1.0 or (self._fit_floor and zoom < OPEN_FLOOR):
            self.resetTransform()
            if zoom < 1.0:
                self.scale(OPEN_FLOOR, OPEN_FLOOR)
            self.centerOn(self._start_point(rect))

    def _start_point(self, rect: QRectF) -> QPointF:
        """The centre of the view on `rect` at the zoom now: its centre where it fits, else
        its top and left edge in view, so that the title shows and the reading starts where the
        drawing starts (VIS-04: a cut title)."""
        seen = self.mapToScene(self.viewport().rect()).boundingRect()
        margin = 20.0
        x, y = rect.center().x(), rect.center().y()
        if rect.width() + 2 * margin > seen.width():
            x = rect.left() - margin + seen.width() / 2
        if rect.height() + 2 * margin > seen.height():
            y = rect.top() - margin + seen.height() / 2
        return QPointF(x, y)

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        if self._fit_on_show:  # once the layout gave the viewport its size
            QTimer.singleShot(0, self, self._fit_when_shown)  # dropped with the view
        if self._ask_on_show:  # the drawing kept while the tab was hidden (LAG4-03)
            self._ask_on_show = False
            QTimer.singleShot(0, self, self._ask)

    # ---- a hidden tab keeps its drawing (LAG4-03) ------------------------------------------
    def _ask(self) -> None:
        """`BlockCanvasBase._ask`, but a canvas on a hidden tab of a shown window (the System
        tab while the person looks at a harness) gives its drawing to the worker only when it
        shows: started with a harness file of a 400-harness project, the drawing of the hidden
        System tab took the lock of Python from the window thread, which stopped for 0.4 to 1.1
        s right after the harness showed. What waits for the drawing (`finish_drawing`) gets it
        at once, as before."""
        if self._waiting is not None and self.window().isVisible() and not self.isVisible():
            self._ask_on_show = True
            return
        super()._ask()

    def finish_drawing(self) -> None:
        self._ask_on_show = False
        BlockCanvasBase._ask(self)
        self._drawing.finish()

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

    def _moving(self) -> list[str]:
        return [name_of(k) for k in self.selected if kind_of(k) in ("block", "subsystem")]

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
            lambda d: block_edit.resize(d, name, new),
            S.BLK_UNDO_RESIZE.format(name=name),
            None,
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
            lambda d: block_edit.straighten(d, iid),
            S.BLK_UNDO_STRAIGHTEN.format(id=iid),
            None,
        )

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
        chosen = list(dict.fromkeys([*kept, key]))
        words = S.BLK_WALKED_LINK if kind_of(key) == "interface" else S.BLK_WALKED
        at_now = dict(name=self.walk_name(key), at=order.index(key) + 1, of=len(order))
        if [k for k in kept if k != key]:
            words = S.BLK_WALKED_WITH
            at_now["n"] = len(chosen)
        line = words.format(**at_now)
        # one sentence per step: the canvas description is the walk's line, and the status bar
        # shows it without saying it again; the line came late, after the next Tab (A11Y3-07)
        self.walk_said = (tuple(chosen), line)
        self.select(chosen)
        self.walked, self.kept = key, kept
        self._style_marks()
        self.reveal([key])
        with status_hushed():
            self.message.emit(line)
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
        self.guard_typing()
        return True

    def guard_typing(self) -> None:
        """After a refused Link selected blocks: the text typed at once after it (the name of
        the link that was not made) is not taken as commands of the canvas until another key
        (Tab, an arrow, Esc, Ctrl+Space) or `TYPING_GUARD_S` seconds without a letter. The B of
        "Bench power" added a block, written at once (WALK-03)."""
        self._typing_guard = time.monotonic() + TYPING_GUARD_S

    def held_text(self, event: QKeyEvent) -> bool:
        """Whether the key `event` is text typed while the guard of `guard_typing` holds (a key
        that is not text ends the guard)."""
        if time.monotonic() > getattr(self, "_typing_guard", 0.0):
            return False
        mods = event.modifiers() & ~(
            Qt.KeyboardModifier.ShiftModifier | Qt.KeyboardModifier.KeypadModifier
        )
        text = event.text()
        if mods != Qt.KeyboardModifier.NoModifier or not text or not text.isprintable():
            if event.key() not in _MODIFIER_KEYS:
                self._typing_guard = 0.0
            return False
        return True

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
        self.menu_port, self.menu_bend = (
            None,
            None,
        )  # the last right click does not count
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
