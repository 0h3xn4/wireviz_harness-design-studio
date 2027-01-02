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
- **Keyboard** (roadmap R109, as R86 on the System tab), only while the canvas has the focus, so
  that the keys keep their meaning in a field: the arrow keys move the selected connectors,
  splices and joints by `NUDGE_STEP`, Shift+arrow by `NUDGE_BIG` steps (with nothing to move
  they scroll, as before). The blocks move at once, as in a drag; a run of presses is saved as
  one undo step when it ends (`end_nudge`: a pause of `NUDGE_PAUSE` ms, another key, a click,
  the focus away, or anything that changes, saves or asks about the document:
  `DocStore.set_pending`). `walk()` (Edit > Next connector and Previous connector, Tab and
  Shift+Tab) selects the next block in the order of Arrange (`harness_arrange.walk_order`) and
  names it in the status bar; after the last one (before the first one) the key moves the focus
  on from the canvas, so that Tab never traps the keyboard (A11Y-05). Enter asks for the fields
  of the Inspector (`inspector_requested`). The accessible description names the selection and
  is announced when it changes (A11Y-03).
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

from collections.abc import Mapping

from PySide6.QtCore import QEvent, QPoint, QPointF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QAction,
    QContextMenuEvent,
    QFocusEvent,
    QHideEvent,
    QKeyEvent,
    QMouseEvent,
    QPainterPath,
    QPen,
    QWheelEvent,
)
from PySide6.QtWidgets import (
    QGraphicsItem,
    QGraphicsPathItem,
    QMenu,
    QWidget,
)

from hds.gui import strings as S
from hds.gui.a11y import say_description, status_hushed
from hds.gui.commands import (
    DocStore,
    apply_pigtail_colours,
    change_joint_pins,
    conn_id,
    pin_id,
    split_id,
    wire_id,
)
from hds.gui.fill_count import window_in_use
from hds.gui.harness_arrange import DocumentSides, columns, room_below, walk_order
from hds.gui.harness_canvas_items import (
    ROW,
    AddPinItem,
    BlockItem,
    PinDot,
    PinField,
    WireItem,
    _c,
    _InlineEditor,
)
from hds.gui.harness_canvas_sync import CanvasSync
from hds.gui.theme import current_theme
from hds.meta import Point
from hds.yaml_writer import JOINT_MIN_PINS, HarnessDoc

NUDGE_STEP = 10.0  # an arrow key moves the selected blocks by this much (R109)
NUDGE_BIG = 5  # Shift+arrow moves by this many steps
NUDGE_PAUSE = 800  # ms without an arrow key that end a run of them (one undo step)
ARROWS: dict[Qt.Key, tuple[int, int]] = {
    Qt.Key.Key_Left: (-1, 0),
    Qt.Key.Key_Right: (1, 0),
    Qt.Key.Key_Up: (0, -1),
    Qt.Key.Key_Down: (0, 1),
}
_MODIFIER_KEYS = (Qt.Key.Key_Shift, Qt.Key.Key_Control, Qt.Key.Key_Alt, Qt.Key.Key_Meta)


def nudge_where(dx: float, dy: float) -> str:
    """ "3 right, 1 down" for a move of (dx, dy) steps; "back where it was" for none."""
    steps = [
        (S.BLK_NUDGE_RIGHT if d > 0 else S.BLK_NUDGE_LEFT).format(n=abs(round(d)))
        if axis == "x"
        else (S.BLK_NUDGE_DOWN if d > 0 else S.BLK_NUDGE_UP).format(n=abs(round(d)))
        for axis, d in (("x", dx), ("y", dy))
        if round(d)
    ]
    return ", ".join(steps) or S.BLK_NUDGE_BACK


class HarnessCanvas(CanvasSync):
    inspector_requested = Signal()  # Enter: the focus to the fields of the Inspector (R109)

    def __init__(self, store: DocStore, parent: QWidget | None = None) -> None:
        super().__init__(store, parent)
        # a run of arrow keys (R109): where the moving blocks stood before it; None: no run
        self._nudge_from: dict[str, QPointF] | None = None
        self._nudge_timer = QTimer(self)
        self._nudge_timer.setSingleShot(True)
        self._nudge_timer.timeout.connect(self.end_nudge)
        store.room_for_pins = self.room_for_pins  # a block that grows pushes down (V645-B-02)
        # the columns of Arrange for the document they were read from (the Tab walk)
        self._walk_columns: tuple[HarnessDoc, tuple[list[str], list[str], list[str]]] | None = None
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
        store.selection_changed.connect(self._announce)
        self._scene.selectionChanged.connect(self._scene_selection)
        self.rebuild()
        self.centerOn(QPointF(200, 100))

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
        window_in_use()  # the readers in the background wait (LAG-10)
        self.keep_view()  # the person works on the view: its zoom stays (VIS7-01)
        self.end_nudge()  # a click ends a run of arrow keys (R109)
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
                pin = self.store.apply(
                    S.UNDO_ADD_PIN.format(cid=cid), lambda d: self._add_pin(d, cid)
                )
                if pin is not None:
                    self.store.select([pin_id(cid, pin)])
                event.accept()
                return
            self._moves = {cid: b.pos() for cid, b in self.blocks.items()}
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if event.buttons() != Qt.MouseButton.NoButton:
            window_in_use()  # a drag: the readers in the background wait (LAG-10)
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
        if before is not None:
            self._save_moves(before)

    def _add_pin(self, doc: HarnessDoc, cid: str) -> str:
        """ "+ pin": one more pin of `cid` in the edit `doc`, with room made under its block."""
        pin = doc.add_pin(cid)
        self.room_for_pins(doc, {cid: 1})
        return pin

    def room_for_pins(self, doc: HarnessDoc, rows: Mapping[str, int]) -> None:
        """In the edit `doc`: the blocks under the blocks of `rows` (connector -> pin rows
        added) move down so that the new rows do not cover them (`harness_arrange.room_below`,
        V645-B-02), saved in the sidecar `layout`; the blocks that the canvas placed keep their
        place too, as after a drag (R104 TPL-20)."""
        rects = {
            c: (b.pos().x(), b.pos().y(), b.rect().width(), b.rect().height())
            for c, b in self.blocks.items()
        }
        tops = room_below(rects, {c: n * ROW for c, n in rows.items()})
        if not tops:
            return
        layout = doc.meta.layout
        for c, b in self.blocks.items():
            if c in tops:
                layout[c] = Point(round(b.pos().x()), round(tops[c]))
            elif c not in layout and (c in rows or c in self._auto):
                layout[c] = Point(round(b.pos().x()), round(b.pos().y()))

    def _save_moves(self, before: dict[str, QPointF]) -> bool:
        """Save the places of the blocks that stand elsewhere than in `before` in the sidecar
        `layout`, in one undo step (a drag, a run of arrow keys). True when one moved."""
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
        return bool(moved_to)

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

    # ---- keyboard (R109) -----------------------------------------------------------------------
    def moving(self) -> list[str]:
        """The connectors that the arrow keys move: the selected blocks."""
        chosen = {split_id(s)[1] for s in self.store.selection if s.startswith("conn:")}
        return [cid for cid in self.blocks if cid in chosen]

    def nudge(self, dx: int, dy: int, big: bool = False) -> bool:
        """Move the selected blocks by (dx, dy) steps (`big`: `NUDGE_BIG` steps each), as an
        arrow key does. The blocks move now; the run is saved as one undo step when it ends
        (`end_nudge`). False when there is nothing to move (a wire in progress, a drag)."""
        names = self.moving()
        if not names or self._src is not None or self._moves is not None:
            return False
        if self._nudge_from is not None and set(self._nudge_from) != set(names):
            self.end_nudge()  # another selection: another run
        if self._nudge_from is None:
            self._nudge_from = {cid: self.blocks[cid].pos() for cid in names}
            self.store.set_pending(self.end_nudge)
        size = NUDGE_STEP * (NUDGE_BIG if big else 1)
        for cid in names:
            block = self.blocks[cid]
            block.setPos(block.pos() + QPointF(dx * size, dy * size))
        self.reveal([conn_id(cid) for cid in names])
        first = names[0]
        moved = self.blocks[first].pos() - self._nudge_from[first]
        what = first if len(names) == 1 else S.HKEY_NUDGE_MANY.format(n=len(names))
        where = nudge_where(moved.x() / NUDGE_STEP, moved.y() / NUDGE_STEP)
        self.store.message.emit(S.HKEY_NUDGED.format(what=what, where=where, step=int(NUDGE_STEP)))
        self._nudge_timer.start(NUDGE_PAUSE)
        return True

    def end_nudge(self) -> bool:
        """End a run of arrow keys: save where the blocks stand in one undo step. True when a
        block moved."""
        self._nudge_timer.stop()
        before, self._nudge_from = self._nudge_from, None
        if before is None:
            return False
        self.store.set_pending(None)
        before = {cid: p for cid, p in before.items() if cid in self.blocks}
        return self._save_moves(before)

    def walk_stops(self) -> list[tuple[str, str | None]]:
        """The blocks that Tab walks, in order, with their column of Arrange (R109)."""
        doc = self.store.doc
        if self._walk_columns is None or self._walk_columns[0] is not doc:
            self._walk_columns = (doc, columns(DocumentSides(doc)))
        places = {cid: (b.pos().x(), b.pos().y()) for cid, b in self.blocks.items()}
        return walk_order(self._walk_columns[1], places)

    def walk(self, back: bool = False) -> str | None:
        """Select the block after (`back`: before) the last selected one in the order of
        `walk_stops`, bring it into view and name it in the status bar; with no block selected
        the first (`back`: the last). After the last block (before the first) the focus moves on
        from the canvas, so that Tab never traps the keyboard. Returns the connector, or None."""
        stops = self.walk_stops()
        if not stops:
            return None
        order = [cid for cid, _ in stops]
        chosen = [split_id(s)[1] for s in self.store.selection if s.startswith("conn:")]
        at = [order.index(cid) for cid in chosen if cid in order]
        index = (len(order) - 1 if back else 0) if not at else at[-1] + (-1 if back else 1)
        if not 0 <= index < len(order):
            words = S.HKEY_LEFT_FIRST if back else S.HKEY_LEFT_LAST
            self.store.message.emit(words.format(name=order[at[-1]]))
            super().focusNextPrevChild(not back)
            return None
        cid, side = stops[index]
        place = S.HKEY_SIDES[side] if side is not None else S.HKEY_NOT_WIRED
        line = S.HKEY_WALKED.format(name=cid, at=index + 1, of=len(order), side=place)
        # one sentence per step: the canvas description is the walk's line, and the status bar
        # shows it without saying it again; the line came late, after the next Tab (A11Y3-07)
        self.walk_said = ((conn_id(cid),), line)
        self.store.select([conn_id(cid)])
        self.reveal([conn_id(cid)])
        with status_hushed():
            self.store.message.emit(line)
        return cid

    def _nudge_key(self, event: QKeyEvent) -> bool:
        """An arrow key (with Shift or nothing): True when it moved the selection."""
        step = ARROWS.get(Qt.Key(event.key()))
        mods = event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
        shift = mods == Qt.KeyboardModifier.ShiftModifier
        if step is None or not (shift or mods == Qt.KeyboardModifier.NoModifier):
            return False
        return self.nudge(*step, big=shift)

    def _announce(self, _ids: list[str] | None = None) -> None:
        """The accessible description names the selection; a screen reader hears the change
        (A11Y-03); on Windows it is also announced while the canvas has the focus
        (A11YWIN-01)."""
        say_description(self, self.describe())

    def event(self, event: QEvent) -> bool:
        if event.type() == QEvent.Type.ShortcutOverride and isinstance(event, QKeyEvent):
            key = Qt.Key(event.key())
            if key not in ARROWS and key not in _MODIFIER_KEYS:
                self.end_nudge()  # a shortcut (Ctrl+Z, Ctrl+S, Tab …) acts on the saved run
        return super().event(event)

    def focusOutEvent(self, event: QFocusEvent) -> None:
        self.end_nudge()  # the focus away (a field, a menu, another window): the run is over
        super().focusOutEvent(event)

    def hideEvent(self, event: QHideEvent) -> None:
        self.end_nudge()
        super().hideEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if Qt.Key(event.key()) not in _MODIFIER_KEYS:
            self.keep_view()
        if self._nudge_key(event):
            event.accept()
            return
        if Qt.Key(event.key()) not in _MODIFIER_KEYS:
            self.end_nudge()  # any other key ends a run of arrow keys
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and self._src is None:
            self.inspector_requested.emit()
            event.accept()
            return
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
        self.keep_view()
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            factor = 1.15 ** (event.angleDelta().y() / 120)
            scale = self.transform().m11() * factor
            if 0.1 <= scale <= 4:
                self.scale(factor, factor)
                self._update_detail()
            event.accept()
            return
        super().wheelEvent(event)
