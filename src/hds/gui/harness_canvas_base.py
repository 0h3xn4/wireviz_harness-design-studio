# SPDX-License-Identifier: GPL-3.0-only
"""The state of the Harness tab canvas and what every part of it needs: the items by name, the
selection drawn, the Show filter, the routes of the wires (also round a splice or joint), the
cable tags and the pin rows by zoom.

The canvas (`hds.gui.harness_canvas.HarnessCanvas`) is built in layers, one class per module, each
on top of the one below it; a layer calls only itself and the layers below it (roadmap R108):

    CanvasBase      hds.gui.harness_canvas_base  the state, the routes, the cable tags
    CanvasSync      hds.gui.harness_canvas_sync  the view (fit, zoom, filter, show) and the
                                                 build and the sync from the document
    HarnessCanvas   hds.gui.harness_canvas       the user: selection, wire drawing, mouse and
                                                 keys, the inline editor, the menus of a wire
                                                 and of a block

The items it draws (blocks, pin dots, wires, cable tags) are `hds.gui.harness_canvas_items`."""

from __future__ import annotations

from PySide6.QtCore import QPoint, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QAction,
    QFont,
    QPainter,
    QPainterPath,
    QPainterPathStroker,
)
from PySide6.QtWidgets import (
    QGraphicsItem,
    QGraphicsPathItem,
    QGraphicsScene,
    QGraphicsView,
    QWidget,
)

from hds.gui import strings as S
from hds.gui.a11y import plural
from hds.gui.commands import (
    DocStore,
    conn_id,
    split_id,
    wire_id,
)
from hds.gui.harness_arrange import arrange
from hds.gui.harness_canvas_items import (
    CLEAR,
    DETAIL_SCALE,
    DETOUR,
    FADE,
    STUB,
    BlockItem,
    CableTag,
    Curve,
    End,
    LabelRule,
    PinDot,
    WireItem,
    WireKey,
    WireLook,
    _brush,
    _cells,
    _curve_hits,
    _extent,
    _InlineEditor,
    _lead_round,
    _round_hits,
    block_label,
    wired_pins,
)
from hds.gui.lookup import FilterOption, filter_items
from hds.gui.status_fields import selection_text
from hds.yaml_writer import HarnessDoc

TAG_WIRE_CLEAR = 6.0  # px: the width of a wire (its casing and a little) that a tag keeps off
# the search for a place on no wire only up to this many drawn wires: the scene's index returns
# every wire in a place, and at 20,000 wires opening took ten minutes (REQ-PERF-01)
TAG_CLEAR_MOST = 400


class CanvasBase(QGraphicsView):
    # True: wire mode began; False: it ended (the Wire button of the toolbar shows it, UX-CANVAS-03)
    wire_mode_changed = Signal(bool)

    def __init__(self, store: DocStore, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.store = store
        # the selection that the Tab walk made and its line, the description while it holds
        self.walk_said: tuple[tuple[str, ...], str] | None = None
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
        # a fit is done again as the size of the canvas settles (the Inspector appears after a
        # file opened: the drawing was cut at the right, VIS7-01), until the person zooms,
        # clicks, scrolls or types on it; the size of the canvas at the last of these fits
        self._fit_pending = False
        self._fitted_at = QSize()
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
        self._renamed: dict[str, str] = {}  # old -> new name of a block kept by the last sync
        self._tag_dirty: list[QRectF] = []  # where blocks went or left since the last full pass
        # cables with a wire that took another way at the same ends (led round a splice or no
        # more): the middle of the cable moved, so its tag is placed again (WA-04)
        self._tag_reshaped: set[str] = set()
        self._tag_detail: bool | None = None  # the pin rows shown at the last full pass
        self._grid: dict[tuple[int, int], list[QRectF]] = {}  # the blocks, for the tag search
        self.editor: _InlineEditor | None = None
        self.wire_actions: list[QAction] = []  # the menu of a wire (right click)
        self.block_actions: list[QAction] = []  # the menu of a block (right click)
        self.menu_cid: str | None = None  # the connector whose menu is open

    # ---- public -------------------------------------------------------------------------------
    @property
    def wire_mode(self) -> bool:
        return self._wire_mode

    @property
    def dragging(self) -> bool:
        return self._src is not None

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

    def arranged(self) -> dict[str, QPointF]:
        """The place of each block in the three columns of `hds.gui.harness_arrange`: the near
        connectors left, the splices and joints in the middle, the far connectors right."""
        sizes = {cid: (b.rect().width(), b.rect().height()) for cid, b in self.blocks.items()}
        places = arrange(self.store.doc, sizes)
        return {cid: QPointF(round(x), round(y)) for cid, (x, y) in places.items()}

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
        before = self._wired
        if self._renamed:  # a block kept by `_rename_block` has its dots drawn already
            before = {(self._renamed.get(cid, cid), pin) for cid, pin in before}
        for end in before ^ wired:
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
        """What the canvas shows, in one sentence (its accessible description), after what is
        selected (A11Y-03, R109): a screen reader says what an arrow key or Delete acts on."""
        doc = self.store.doc
        if not doc.connectors:
            return S.CANVAS_EMPTY
        walked = self.walk_said
        if walked is not None and walked[0] == tuple(self.store.selection):
            # the Tab walk's line: the selection and its place in one (A11Y3-07)
            return walked[1] + self._filter_words()
        self.walk_said = None  # the selection changed in another way
        selected = self.selection_words()
        if selected:  # not the counts again at each step of the Tab walk (A11Y2-01)
            return selected.strip() + self._filter_words()
        return self._content_words()

    def selection_words(self) -> str:
        """ "Selected: connector J1. " (the name of one item, else the counts); "" for none."""
        ids = self.store.selection
        if not ids:
            return ""
        if len(ids) == 1:
            parts = split_id(ids[0])
            kind = parts[0]
            if kind == "conn" and self._is_joint_block(parts[1]):
                kind = "splice"
            words = S.CANVAS_SELECTED_ONE.get(kind)
            if words is not None:
                return S.CANVAS_SELECTED.format(what=words.format(name=":".join(parts[1:])))
        return S.CANVAS_SELECTED_MANY.format(what=selection_text(ids))

    def _is_joint_block(self, cid: str) -> bool:
        block = self.blocks.get(cid)
        return block is not None and (block.is_splice or block.is_joint)

    def _content_words(self) -> str:
        doc = self.store.doc
        splices = sum(
            1
            for cid, c in doc.connectors.items()
            if c.get("style") == "simple" or doc.is_joint(cid)
        )
        text = S.CANVAS_CONTENT.format(
            connectors=plural(len(doc.connectors) - splices, "connector"),
            splices=plural(splices, "splice"),
            wires=plural(len(self.wires), "wire"),
        )
        return text + self._filter_words()

    def _filter_words(self) -> str:
        """ " Show: power." while a Show filter hides wires, else ""."""
        return "" if self._filter is None else S.CANVAS_FILTERED.format(what=self._filter.text)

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
        if key[0] not in self._tag_reshaped and item.path() != path:
            self._tag_reshaped.add(key[0])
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
                label.setToolTip(
                    S.FOUND_CABLE.format(cable=cable, wires=plural(len(items), "wire"), shield="")
                )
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
                or cable in self._tag_reshaped
                or any(span.intersects(r) for r in dirty)
            ):
                place, self._tag_spans[cable] = self._tag_place(items, label.boundingRect())
                label.setPos(place)
                self._tag_keys[cable] = key
            self._tag_reshaped.discard(cable)
        if only is None:
            self._tag_dirty, self._tag_detail = [], self.detail
            self._tag_reshaped.clear()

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

        stroker = QPainterPathStroker()
        stroker.setWidth(TAG_WIRE_CLEAR)

        def wires_at(rect: QRectF) -> bool:  # a wire drawn under the rect (its casing)
            for item in self._scene.items(rect):
                if isinstance(item, WireItem) and item.isVisible():
                    if stroker.createStroke(item.path()).intersects(rect):
                        return True
            return False

        steps = (0, 1, -1, 2, -2, 3, -3, 4, -4, 5, -5, 6, -6, 7, -7, 8, -8)
        # first a place along the cable on no wire: at the middle the tag sat on a wire where
        # the wires cross (VIS10-12); else the first place off the blocks, as before
        if len(self._items) <= TAG_CLEAR_MOST:
            for step in steps:
                place = at(0.5 + step * 0.05)
                rect = box.translated(place)
                if not blocks_at(rect) and not wires_at(rect):
                    return place, span
        for step in steps:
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
