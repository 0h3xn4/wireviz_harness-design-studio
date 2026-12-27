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

from PySide6.QtCore import QEvent, QPointF, QRectF, Qt
from PySide6.QtGui import (
    QContextMenuEvent,
    QFocusEvent,
    QKeyEvent,
    QKeySequence,
    QMouseEvent,
    QPainterPath,
    QPen,
)
from PySide6.QtWidgets import QGraphicsPathItem

from hds import block_edit
from hds.block_outputs import BLOCK_H, BLOCK_W
from hds.gui import strings as S
from hds.gui.block_canvas_items import BEND_SIZE, DRAG_START, _select, _target, kind_of, name_of
from hds.gui.block_canvas_view import BlockCanvasView
from hds.gui.fill_count import window_in_use


class BlockCanvas(BlockCanvasView):
    """The canvas: see the module."""

    # ---- the mouse -------------------------------------------------------------------------
    def mousePressEvent(self, event: QMouseEvent) -> None:
        window_in_use()  # the readers in the background wait (LAG-10)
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

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if event.buttons() != Qt.MouseButton.NoButton:
            window_in_use()  # a drag: the readers in the background wait (LAG-10)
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
                dx, dy = (
                    pos.x() - self._press_scene.x(),
                    pos.y() - self._press_scene.y(),
                )
                w, h = (
                    max(block_edit.MIN_W, box.width + dx),
                    max(block_edit.MIN_H, box.height + dy),
                )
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

    def focusOutEvent(self, event: QFocusEvent) -> None:
        self.nudge_ended.emit()  # the focus away (a field, a menu, another window): run over
        super().focusOutEvent(event)

    def event(self, event: QEvent) -> bool:
        if event.type() == QEvent.Type.ShortcutOverride and isinstance(event, QKeyEvent):
            if self.held_text(event):  # to keyPressEvent, not to a command such as B (WALK-03)
                event.accept()
                return True
        return super().event(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        self._fit_on_show = False  # the person works on the view: its zoom stays
        if self.held_text(event):
            self.guard_typing()  # the rest of the name is held too
            self.message.emit(S.BLK_TYPED_NOT_LINKED)
            event.accept()
            return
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
