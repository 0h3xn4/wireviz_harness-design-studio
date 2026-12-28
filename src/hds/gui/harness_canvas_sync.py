# SPDX-License-Identifier: GPL-3.0-only
"""The view and the sync of the Harness tab canvas (`hds.gui.harness_canvas`, roadmap R108):
fit, zoom, the Show filter, Show in the canvas, the build from nothing (`rebuild`) and the sync of
only what changed (`sync`), the places of the blocks and Arrange."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QFont,
    QPaintEvent,
    QResizeEvent,
    QTransform,
)

from hds.gui import strings as S
from hds.gui.harness_canvas_base import CanvasBase
from hds.gui.harness_canvas_items import (
    GAP,
    ZOOM_RANGE,
    ZOOM_STEP,
    BlockItem,
    End,
    LabelRule,
    WireItem,
    WireKey,
    WireLook,
    block_key,
    wire_colours,
)
from hds.gui.lookup import FilterOption
from hds.meta import Point
from hds.yaml_writer import HarnessDoc


class CanvasSync(CanvasBase):
    def fit(self) -> None:
        """Show all the blocks. The fit is done again when the canvas gets another size (the
        Inspector that appears after a file opened, the window that the layout sizes), until
        the person zooms, clicks, scrolls or types on the canvas (VIS7-01)."""
        self._fit_pending = True
        self._fitted_at = self.size()
        self._fit_view()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        if self._fit_pending and self.size() != self._fitted_at:
            self._fitted_at = self.size()
            self._fit_view()

    def keep_view(self) -> None:
        """The person chose the view (a zoom, a click, a scroll, a key): a new size of the
        canvas no longer fits the drawing again."""
        self._fit_pending = False

    def _fit_view(self) -> None:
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
        self.keep_view()
        low, high = ZOOM_RANGE
        scale = self.transform().m11()
        factor = min(max(scale * factor, low), high) / scale
        self.scale(factor, factor)
        self._keep_selection_in_view()
        self._update_detail()

    def _keep_selection_in_view(self) -> None:
        """After a zoom by keyboard or menu with the mouse away from the canvas (the zoom then
        keeps the centre of the view), bring the selection back into view: the block that Tab
        chose left the view after a few Ctrl++ (VIS5-16), and so did a wire that Go to, Find or
        the Wires tab selected (HF8-29). Every kind counts: blocks, pins, wires and cables. With
        the mouse over the canvas the zoom keeps the point under it, as the person aims."""
        if self.viewport().underMouse():
            return
        ids = list(self.store.selection)
        rect = self.items_rect(ids)
        if rect.isNull():
            return
        view = self.mapToScene(self.viewport().rect()).boundingRect()
        if view.contains(rect):
            return
        if rect.width() <= view.width() and rect.height() <= view.height():
            spare = min(view.width() - rect.width(), view.height() - rect.height())
            margin = min(16, int(spare * self.transform().m11() / 2))
            self.ensureVisible(rect, margin, margin)  # the least move that shows all of it
        elif not self._wires_meet(ids, view):
            self.centerOn(self._selection_anchor(ids, rect))

    def _selected_wire_items(self, ids: list[str]) -> list[WireItem]:
        """The drawn wires of the selection ids (the wires of a selected cable too)."""
        found: list[WireItem] = []
        for item in ids:
            kind, _, rest = item.partition(":")
            if kind == "wire":
                cable, _, n = rest.rpartition(":")
                wire = self.wires.get((cable, int(n))) if n.isdigit() else None
                found += [wire] if wire is not None else []
            elif kind == "cable":
                found += [w for (c, _), w in self.wires.items() if c == rest]
        return found

    def _wires_meet(self, ids: list[str], view: QRectF) -> bool:
        """True when the selection is wires only and one of them is drawn in `view` (a long
        wire larger than the view is in view when a piece of it shows): the view stays."""
        if any(not i.startswith(("wire:", "cable:")) for i in ids):
            return False
        return any(w.mapToScene(w.path()).intersects(view) for w in self._selected_wire_items(ids))

    def _selection_anchor(self, ids: list[str], rect: QRectF) -> QPointF:
        """The point to centre on when the selection is larger than the view: the middle of its
        rectangle, or for wires only the middle of the first wire (the middle of the rectangle
        of a bent wire can lie away from the wire)."""
        if all(i.startswith(("wire:", "cable:")) for i in ids):
            wires = self._selected_wire_items(ids)
            if wires:
                return wires[0].mapToScene(wires[0].path().pointAtPercent(0.5))
        return rect.center()

    def zoom_in(self) -> None:
        """View > Zoom in (Ctrl++)."""
        self._zoom_by(ZOOM_STEP)

    def zoom_out(self) -> None:
        """View > Zoom out (Ctrl+-)."""
        self._zoom_by(1 / ZOOM_STEP)

    def set_filter(self, option: FilterOption | None) -> None:
        """Fade what `option` does not keep (None: show all). The document does not change."""
        self._filter = option
        self._apply_filter()
        self.setAccessibleDescription(self.describe())

    def show_items(self, ids: list[str]) -> bool:
        """Scroll so that the items of `ids` are in view (zoom out when they do not fit).
        Returns False when none of them is drawn."""
        rect = self.items_rect(ids)
        if rect.isNull():
            return False
        self.keep_view()  # Go to, Find, the Wires tab: the view shows what was asked for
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
        self._tag_dirty, self._tag_detail, self._tag_reshaped = [], None, set()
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
        self._renamed, resized = self._rename_block(doc, pins, labels)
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
        moved = made | resized  # a block of another width: its wires are routed again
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

    def _rename_block(
        self, doc: HarnessDoc, pins: dict[str, list[str]], labels: dict[str, str]
    ) -> tuple[dict[str, str], set[str]]:
        """After a rename of one connector, keep its block and show the new name on it
        (`BlockItem.rename`) when the block shows the same otherwise. Returns old -> new name of
        the block kept (else nothing), and the new name when the block got another width (its
        wires are routed again, as for a new block)."""
        gone = [cid for cid in self.blocks if cid not in pins]
        fresh = [cid for cid in doc.connectors if cid not in self.blocks]
        if len(gone) != 1 or len(fresh) != 1:
            return {}, set()
        old, new = gone[0], fresh[0]
        block = self.blocks[old]
        key = block_key(doc, new, pins[new], labels[new])
        width = block.rect().width()
        # the label may name the connector (`MPN [H:J1]`): it follows (LAG3-03)
        if block.key[:-1] != key[:-1] or not block.rename(new, labels[new]):
            return {}, set()
        self.blocks = {new if cid == old else cid: b for cid, b in self.blocks.items()}
        if old in self._extents:  # the same area: no tag moves for it (else `_note_block`)
            self._extents[new] = self._extents.pop(old)
        return {old: new}, ({new} if block.rect().width() != width else set())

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
        near = any(end is not None and end[0] in moved for end in (a, b))
        if item.look is None or item.look[:2] != look[:2]:
            # ends that only moved to the new name of a block kept by `_rename_block` are at
            # the same dots: no other route
            renamed = item.look is not None and bool(self._renamed)
            if renamed and item.look is not None:
                was = tuple(
                    None if e is None else (self._renamed.get(e[0], e[0]), e[1])
                    for e in item.look[:2]
                )
                renamed = was == look[:2]
            self._forget_ends(key)
            self._ends[key] = (a, b)
            for end in (a, b):
                if end is not None:
                    self._at_block.setdefault(end[0], set()).add(key)
            route = near or not renamed
        else:
            route = near
        item.look = look
        return route

    def paintEvent(self, event: QPaintEvent) -> None:
        self._update_detail()
        super().paintEvent(event)
