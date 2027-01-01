# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The edit commands of the main window: add a splice or solder joint, split a
wire, copy, cut and paste, group and ungroup wires, delete, select all, connect, undo and redo,
zoom (a layer of `hds.gui.main_window.MainWindow`, see `hds.gui.window_base`)."""

from __future__ import annotations

from collections.abc import Collection
from typing import Literal

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QComboBox,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QTextEdit,
)

from hds.clipboard import CLIPBOARD_MARK, copy_items, paste_items
from hds.gui import strings as S
from hds.gui.a11y import name_controls
from hds.gui.commands import EDIT_ERRORS, cable_id, conn_id, split_id, wire_id
from hds.gui.dialogs import BLOCK_STEP, MessageBox, place_new
from hds.gui.edit_dialogs import ConnectDialog, ConnectPinsDialog, JointDialog
from hds.gui.harness_canvas_items import GAP, free_offset, row_shapes, shapes_rect
from hds.gui.pin_table import PinTableDialog
from hds.gui.project_commands import ProjectCommands
from hds.meta import Point
from hds.yaml_writer import (
    DocError,
    GroupedPart,
    HarnessDoc,
    grouped_part_data,
    ungrouped_part_data,
)


def _count(n: int, one: str, many: str) -> str:
    """`one` for 1, else `many` with `n` ("1 connector", "2 connectors"; UX-CANVAS-08)."""
    return one if n == 1 else many.format(n=n)


def _connectors_text(
    doc: HarnessDoc, conns: Collection[str], counted: Collection[tuple[str, int]]
) -> str:
    """The deleted connectors in words, with the wires at them that go with them and are not
    `counted` already ("1 connector with 2 wires at them", HF6-10)."""
    what = _count(len(conns), S.N_CONNECTOR, S.N_CONNECTORS)
    at = {
        (w.cable, w.wire)
        for w in doc.wires()
        if {w.from_connector, w.to_connector} & set(conns) and (w.cable, w.wire) not in counted
    }
    if not at:
        return what
    return S.WITH_THEIR_WIRES.format(what=what, wires=_count(len(at), S.N_WIRE, S.N_WIRES))


class EditCommands(ProjectCommands):
    # ---- edits ------------------------------------------------------------------------------
    def add_splice(self) -> str | None:
        if not self._harness_tab(S.SPLICE_WHAT):  # not into a harness that is not shown (HF3-14)
            return None
        if self._refused_on_overview("add_splice"):  # no splice comes in unseen (HF8-09)
            return None
        if self._refused_without_types():  # not S1 instead of the team's SP1 (UPG-09)
            return None

        prefix = self.store.types().splice_prefix  # config/types.json (R111)

        def edit(doc: HarnessDoc) -> str:
            cid = doc.add_splice(prefix=prefix)
            place_new(doc, cid)
            return cid

        cid = self.store.apply(S.UNDO_ADD_SPLICE, edit)
        if cid is not None:
            self.store.select([conn_id(cid)])
            self.show_message(S.ADDED_SPLICE.format(cid=cid))
        return cid

    def split_wire(self) -> str | None:
        """Cut the selected wire at a new splice (`HarnessDoc.split_wire`) in one undo step and
        select the splice. Returns its name."""
        if self._refused_on_overview("split_wire"):  # a line there selects wires (HF8-09)
            return None
        if self._refused_without_types():  # the new splice takes its name from them (UPG-09)
            return None
        wires = [split_id(i) for i in self.store.selection if i.startswith("wire:")]
        if len(wires) != 1 or len(self.store.selection) != 1:
            self.show_message(S.SELECT_ONE_WIRE)
            return None
        _, cable, wire = wires[0]
        prefix = self.store.types().splice_prefix  # config/types.json (R111)

        def edit(doc: HarnessDoc) -> tuple[str, tuple[str, int]]:
            w = doc.wire(cable, int(wire))
            sid, new = doc.split_wire(cable, int(wire), prefix=prefix)
            ends = [
                doc.meta.layout[c]
                for c in (w.from_connector, w.to_connector)
                if c is not None and c in doc.meta.layout
            ]
            if len(ends) == 2:  # between the two ends, a little below them
                a, b = ends
                doc.meta.layout[sid] = Point((a.x + b.x) / 2, (a.y + b.y) / 2 + BLOCK_STEP / 2)
            else:
                place_new(doc, sid)
            return sid, new

        what = S.UNDO_SPLIT_WIRE.format(cable=cable, wire=wire)
        made = self.store.apply(what, edit)
        if made is None:
            return None
        sid, new = made
        self.store.select([conn_id(sid)])
        new_wire = f"{new[0]}:{new[1]}"
        self.show_message(S.SPLIT_WIRE_DONE.format(cable=cable, wire=wire, cid=sid, new=new_wire))
        return sid

    # ---- copy, cut and paste ----------------------------------------------------------------
    def _text_field(self) -> QLineEdit | QTextEdit | QPlainTextEdit | None:
        """The text field that has the focus (also the line of a combo box or a spin box), or
        None. Copy, Cut and Paste of the Edit menu act on its text."""
        widget = self.focusWidget()
        if isinstance(widget, QComboBox):
            return widget.lineEdit()
        if isinstance(widget, QAbstractSpinBox):
            return widget.findChild(QLineEdit)
        if isinstance(widget, QLineEdit | QTextEdit | QPlainTextEdit):
            return widget
        return None

    def _in_wires_table(self) -> bool:
        widget = self.focusWidget()
        return widget is not None and (widget is self.wires.view or self.wires.isAncestorOf(widget))

    def copy(self) -> str | None:
        """Edit > Copy (Ctrl+C on the canvas): the selected connectors, the wires between them
        and the selected cables go to the clipboard as text (`hds.clipboard.copy_items`). In a
        text field the text is copied; in the Wires table its rows. Returns the clipboard text
        of the harness, or None."""
        field = self._text_field()
        if field is not None:
            field.copy()
            return None
        if (editor := self.diagram_editor()) is not None:
            editor.copy()
            return None
        if self._in_wires_table():
            self.wires.copy_selection()
            return None
        return self.copy_selection()

    def _copy_ids(self) -> tuple[list[str], list[str]]:
        """The selected connectors and cables, in the order of the document."""
        doc = self.store.doc
        chosen = {split_id(i)[:2] for i in self.store.selection}
        conns = [c for c in doc.connectors if ("conn", c) in chosen]
        cables = [c for c in doc.cables if ("cable", c) in chosen]
        return conns, cables

    def copy_selection(self) -> str | None:
        """Copy the selected connectors (with the wires between them) and cables of the harness
        to the clipboard. Returns the text, or None when nothing is selected or it fails."""
        conns, cables = self._copy_ids()
        if not conns and not cables:
            self.show_message(S.SELECT_TO_COPY)
            return None
        try:
            text = copy_items(self.store.doc, conns, cables)
        except EDIT_ERRORS as exc:
            self.show_message(S.EDIT_FAILED.format(what=S.ACTIONS["copy"][0], error=exc))
            return None
        canvas = self.canvas
        self._copied = (text, [canvas.block(c).sceneBoundingRect() for c in conns])
        QGuiApplication.clipboard().setText(text)
        self.show_message(S.COPIED_ITEMS.format(what=self._what(conns, cables)))
        return text

    @staticmethod
    def _what(conns: list[str], cables: list[str]) -> str:
        parts = [_count(len(conns), S.N_CONNECTOR, S.N_CONNECTORS)] if conns else []
        parts += [_count(len(cables), S.N_CABLE, S.N_CABLES)] if cables else []
        return S.AND.join(parts)

    def cut(self) -> bool:
        """Edit > Cut (Ctrl+X on the canvas): copy, then remove the selected connectors (with
        their wires) and cables in one undo step. In a text field the text is cut. On the
        connection overview, which changes nothing, it says so, as Delete does (HF7-08)."""
        field = self._text_field()
        if field is not None:
            field.cut()
            return False
        if (editor := self.diagram_editor()) is not None:
            editor.cut()
            return False
        if self._in_wires_table():
            return False  # the rows of the table are not cut; Delete removes wires
        if not self._harness_tab(S.CUT_WHAT):  # Pin matrix, Preview: the harness is not shown
            return False
        if self._on_overview():  # the overview changes nothing, as Delete there (HF7-08)
            self.show_message(S.OVERVIEW_CUT)
            return False
        conns, cables = self._copy_ids()
        lost = self._wires_left_behind(conns, cables)
        if self.copy_selection() is None:
            return False

        def edit(doc: HarnessDoc) -> bool:
            for cid in conns:
                doc.remove_connector(cid)
            for cable in cables:
                if cable not in doc.cables:
                    continue  # its wires went with the connectors
                for w in reversed(doc.wires()):
                    if w.cable == cable:
                        doc.remove_wire(w.cable, w.wire)
                if cable in doc.cables:  # a cable without wires
                    del doc.cables[cable]
                    doc.meta.wires.pop(cable, None)
                    doc.meta.accessories.pop(cable, None)
            return True

        what = self._what(conns, cables)
        if self.store.apply(S.UNDO_CUT.format(what=what), edit) is None:
            return False
        self.store.select([])
        if lost:  # the wires that go with the connectors and do not come back (HF3-14)
            wires = ", ".join(lost[:6]) + (S.AND_N_MORE.format(n=len(lost) - 6) if lost[6:] else "")
            self.show_message(S.CUT_DONE_WIRES.format(what=what, n=len(lost), wires=wires))
        else:
            self.show_message(S.CUT_DONE.format(what=what))
        return True

    def _wires_left_behind(self, conns: list[str], cables: list[str]) -> list[str]:
        """The wires (`W1:2`) that a Cut of `conns` and `cables` removes and a Paste does not
        bring back: a wire at a cut connector whose other end is not cut with it (Paste brings
        back only the wires between pasted connectors)."""
        cut = set(conns)
        out: list[str] = []
        for w in self.store.doc.wires():
            ends = {w.from_connector, w.to_connector} - {None}
            if ends & cut and not ends <= cut and w.cable not in cables:
                out.append(f"{w.cable}:{w.wire}")
        return out

    def paste(self) -> list[str] | None:
        """Edit > Paste (Ctrl+V on the canvas): the connectors and cables of the clipboard come
        in with new names (`hds.clipboard.paste_items`), in one undo step, near the copied blocks
        or in the middle of the view, where they cover no block; they are selected. In a text
        field the text is pasted. A clipboard without `CLIPBOARD_MARK` changes nothing, and so
        does a paste on the connection overview (HF7-08)."""
        field = self._text_field()
        if field is not None:
            field.paste()
            return None
        if (editor := self.diagram_editor()) is not None:
            editor.paste()
            return None
        text = QGuiApplication.clipboard().text()
        if self._in_wires_table() and not text.startswith(CLIPBOARD_MARK):
            self.wires.paste_text(text)
            return None
        if not self._harness_tab(S.PASTE_WHAT):  # not into a harness that is not shown (HF3-14)
            return None
        if self._on_overview():  # no connector comes in where the drawing is not shown (HF7-08)
            self.show_message(S.OVERVIEW_PASTE)
            return None
        return self.paste_text(text)

    def paste_text(self, text: str) -> list[str] | None:
        """Paste the clipboard text `text` of `hds.clipboard.copy_items` (see `paste`). Returns the
        new names, or None when nothing changed."""
        if not text.startswith(CLIPBOARD_MARK):
            self.show_message(S.CLIPBOARD_NOT_HDS)
            return None
        canvas = self.canvas
        taken = [b.sceneBoundingRect() for b in canvas.blocks.values()]
        copied = self._copied[1] if self._copied is not None and self._copied[0] == text else []
        centre = canvas.mapToScene(canvas.viewport().rect().center())

        def edit(doc: HarnessDoc) -> list[str]:
            names = paste_items(doc, text)
            conns = [n for n in names if n in doc.connectors]
            if len(copied) == len(conns) and conns:  # near the copied blocks
                shapes = [QRectF(r) for r in copied]
                start = QPointF(GAP / 2, GAP / 2)
            else:  # in a row in the middle of the view
                shapes = row_shapes([len(doc.pins(c)) for c in conns])
                start = centre - shapes_rect(shapes).center() if shapes else QPointF()
            offset = free_offset(taken, shapes, start)
            for cid, shape in zip(conns, shapes, strict=True):
                corner = shape.topLeft() + offset
                doc.meta.layout[cid] = Point(round(corner.x()), round(corner.y()))
            return names

        names = self.store.apply(S.UNDO_PASTE_ITEMS, edit)
        if names is None:
            return None
        doc = self.store.doc
        conns = [conn_id(n) for n in names if n in doc.connectors]
        self.store.select(conns or [cable_id(n) for n in names if n in doc.cables])
        self.show_message(S.PASTED_ITEMS.format(names=", ".join(names)))
        return names

    # ---- group wires, ungroup a cable -------------------------------------------------------
    def _harness_tab(self, what: str) -> bool:
        """True on the tabs that show the harness selection (Harness, Wires). On another tab
        (System, Pin matrix, Preview) a harness edit would change what the person cannot see,
        and the undo key of the System tab would not take it back: the status bar says where
        `what` works instead (HF2-13)."""
        if self.tabs.currentWidget() in (self.harness_page, self.wires):
            return True
        self.show_message(S.HARNESS_TABS_ONLY.format(what=what))
        return False

    def _shown_selection(self) -> tuple[list[str], int]:
        """The selection that a harness edit acts on, and how many selected wires it leaves out.
        On the Wires tab: the wire rows the table shows only (a filter hides the others; a
        cable counts when all its wires show, else its shown wires), no connector or pin, as the
        table shows none (HF2-02). Elsewhere: the whole selection."""
        selection = list(self.store.selection)
        if self.tabs.currentWidget() is not self.wires:
            return selection, 0
        shown = set(self.wires.model.ids)
        out: list[str] = []
        left = 0
        for item in selection:
            kind = split_id(item)
            if kind[0] == "wire" and kind[2].isdigit():
                if (kind[1], int(kind[2])) in shown:
                    out.append(item)
                else:
                    left += 1
            elif kind[0] == "cable":
                mine = [
                    (c, n)
                    for c, n in ((w.cable, w.wire) for w in self.store.wires())
                    if c == kind[1]
                ]
                visible = [k for k in mine if k in shown]
                if len(visible) == len(mine):
                    out.append(item)
                else:
                    out += [wire_id(c, n) for c, n in visible]
                    left += len(mine) - len(visible)
        return list(dict.fromkeys(out)), left

    def _selected_wires(self) -> list[tuple[str, int]]:
        """The selected wires (also the wires of a selected cable), in the order of the file;
        on the Wires tab only those its rows show (HF2-02)."""
        chosen = set(self._shown_selection()[0])
        return list(
            dict.fromkeys(
                (w.cable, w.wire)
                for w in self.store.wires()
                if wire_id(w.cable, w.wire) in chosen or cable_id(w.cable) in chosen
            )
        )

    def group_wires(self, bundle: bool = False) -> str | None:
        """Move the selected wires into one new cable (`bundle`: a WireViz bundle) in one undo
        step (`HarnessDoc.group_wires`); select it. Returns its name."""
        if not self._harness_tab(S.GROUP_WHAT):
            return None
        if self._refused_on_overview("group_bundle" if bundle else "group_cable"):  # HF8-09
            return None
        wires = self._selected_wires()
        if len(wires) < (1 if bundle else 2):  # one wire makes a one-wire bundle (REC-15)
            self.show_message(S.SELECT_WIRES_BUNDLE if bundle else S.SELECT_TWO_WIRES)
            return None
        if len(wires) == 1:
            return self._bundle_one(wires[0])
        try:
            part = grouped_part_data(self.store.doc, wires, bundle=bundle)
        except DocError:
            part = GroupedPart({}, (), bundle)
        bundle = part.bundle  # wires of bundles stay in a bundle (HF2-14)
        what = (S.UNDO_GROUP_BUNDLE if bundle else S.UNDO_GROUP_CABLE).format(n=len(wires))
        cable = self.store.apply(what, lambda d: d.group_wires(wires, bundle=bundle))
        if cable is None:
            return None
        self.store.select([cable_id(cable)])
        done = S.GROUPED_BUNDLE if bundle else S.GROUPED_CABLE
        text = done.format(n=len(wires), cable=cable)
        if part.dropped:  # the part data that the new cable does not get, named (HF2-14)
            fields = S.AND.join(S.PART_FIELD_NAMES.get(k, k) for k in part.dropped)
            text += " " + S.GROUP_DROPPED.format(cable=cable, fields=fields)
        self.show_message(text)
        return cable

    def _bundle_one(self, wire: tuple[str, int]) -> str | None:
        """Group into a bundle of one wire (REC-15): the one wire of a cable makes that cable a
        bundle under its own name; a wire of a bigger cable goes into a new one-wire bundle.
        One undo step; the bundle is selected. Returns its name."""
        cable = wire[0]
        attrs = self.store.doc.cables[cable]
        if attrs.get("category") == "bundle" and int(attrs.get("wirecount") or 0) == 1:
            self.show_message(S.BUNDLE_ALREADY.format(cable=cable))
            return None
        what = S.UNDO_BUNDLE_ONE.format(wire=f"{cable}:{wire[1]}")
        made = self.store.apply(what, lambda d: d.group_wires([wire], bundle=True))
        if made is None:
            return None
        self.store.select([cable_id(made)])
        self.show_message(S.BUNDLED_ONE.format(cable=made))
        return str(made)

    def ungroup_cable(self) -> list[tuple[str, int]] | None:
        """Give each wire of the selected cable a cable of its own, in one undo step
        (`HarnessDoc.ungroup_cable`); select the wires. Returns them."""
        if not self._harness_tab(S.UNGROUP_WHAT):
            return None
        if self._refused_on_overview("ungroup_cable"):  # HF8-09
            return None
        cables = {c for c, _ in self._selected_wires()}
        cables |= {split_id(i)[1] for i in self._shown_selection()[0] if i.startswith("cable:")}
        if len(cables) != 1:
            self.show_message(S.SELECT_ONE_CABLE)
            return None
        cable = cables.pop()
        try:
            dropped = ungrouped_part_data(self.store.doc, cable).dropped
        except DocError:
            dropped = ()
        made = self.store.apply(
            S.UNDO_UNGROUP.format(cable=cable), lambda d: d.ungroup_cable(cable)
        )
        if made is None:
            return None
        self.store.select([wire_id(c, w) for c, w in made])
        names = ", ".join(c for c, _ in made)
        text = S.UNGROUPED.format(cable=cable, names=names)
        if dropped:  # the part data of the whole cable fits no single wire: named (HF3-10)
            fields = S.AND.join(S.PART_FIELD_NAMES.get(k, k) for k in dropped)
            text += " " + S.UNGROUP_DROPPED.format(cable=cable, fields=fields)
        self.show_message(text)
        return made

    # ---- solder joint -----------------------------------------------------------------------
    def ask_solder_joint(self) -> JointDialog | None:
        """Insert > Add solder joint…: the number of inputs and outputs, then Add. None (and no
        window) on the connection overview (HF8-09)."""
        if self._refused_on_overview("add_solder_joint"):
            return None
        dialog = self._dialog("solder_joint", lambda: JointDialog(self.add_solder_joint, self))
        assert isinstance(dialog, JointDialog)
        return dialog

    def add_solder_joint(self, inputs: int = 2, outputs: int = 1) -> str | None:
        """A new solder joint with `inputs` inputs and `outputs` outputs
        (`HarnessDoc.add_solder_joint`) in one undo step, placed and selected, named with the
        joint name prefix of the project (`joint_prefix` of config/types.json). Returns its
        name. None on the connection overview, which writes nothing (HF8-09)."""
        if self._refused_on_overview("add_solder_joint"):  # its window may be open still
            return None
        if self._refused_without_types():  # the joint takes its name from them (UPG-09)
            return None
        prefix = self.store.types().joint_prefix  # config/types.json (R104 TPL-21)

        def edit(doc: HarnessDoc) -> str:
            cid = doc.add_solder_joint(inputs, outputs, prefix=prefix)
            place_new(doc, cid)
            return cid

        cid = self.store.apply(S.UNDO_ADD_JOINT.format(n=inputs, m=outputs), edit)
        if cid is not None:
            self.store.select([conn_id(cid)])
            self.show_message(S.ADDED_JOINT.format(cid=cid, n=inputs, m=outputs))
        return cid

    def zoom(self, how: Literal["in", "out", "fit"]) -> None:
        """Zoom in, out or fit: the diagram on the Preview tab, else the canvas."""
        if (editor := self.diagram_editor()) is not None:
            blocks = editor.canvas
            {"in": blocks.zoom_in, "out": blocks.zoom_out, "fit": blocks.fit_all}[how]()
            return
        if self.tabs.currentWidget() is self.preview:
            view = self.preview.svg_widget
            {"in": view.zoom_in, "out": view.zoom_out, "fit": view.fit}[how]()
            return
        if self.harness_page.currentWidget() is self.overview:
            ov = self.overview
            {"in": ov.zoom_in, "out": ov.zoom_out, "fit": ov.fit}[how]()
            return
        canvas = self.canvas
        {"in": canvas.zoom_in, "out": canvas.zoom_out, "fit": canvas.fit}[how]()

    def arrange_blocks(self) -> bool:
        """View > Arrange blocks (R104 TPL-20): the near connectors left, the splices and
        joints in the middle, the far connectors right, ordered so that fewer wires cross
        (`HarnessCanvas.arrange`). One undo step; the places are saved as a move by hand. The
        wire canvas shows, fitted to the window."""
        if self.actions_["connection_overview"].isChecked():
            self.show_overview(False)  # the blocks are on the wire canvas
        self.tabs.setCurrentWidget(self.harness_page)
        done = self.canvas.arrange()
        if done:
            self.canvas.fit()
        self.show_message(S.ARRANGED if done else S.ARRANGED_ALREADY)
        return done

    def show_overview(self, on: bool | None = None) -> None:
        """View > Connection overview (R102): the overview of the harness in place of the wire
        canvas on the Harness tab, or the canvas again (`on`: None follows the check item). The
        file does not change; a wire mode ends."""
        act = self.actions_["connection_overview"]
        on = act.isChecked() if on is None else on
        act.setChecked(on)
        if on and self.canvas.wire_mode:
            self.canvas.stop_wire()
        self.tabs.setCurrentWidget(self.harness_page)
        if not self.store.is_empty:
            self.harness_page.setCurrentWidget(self.overview if on else self.canvas)
            (self.overview if on else self.canvas).setFocus(Qt.FocusReason.OtherFocusReason)
        self.filter_box.setVisible(not self.store.is_empty and not on)
        for key in ("next_connector", "previous_connector"):  # Tab walks the canvas only (R109)
            self.actions_[key].setEnabled(not on and bool(self.store.doc.connectors))
        if on and self.store.is_empty:  # no line to click on the start card (VIS4-23)
            self.show_message(S.OVERVIEW_NO_HARNESS)
        else:
            self.show_message(S.OVERVIEW_SHOWN if on else S.OVERVIEW_HIDDEN)

    def start_wire(self) -> None:
        """Wire mode on the canvas: click (or drag from) a pin, then a second pin. The pressed
        Wire button (or W) again ends it (UX-CANVAS-03)."""
        if self.canvas.wire_mode and not self.actions_["wire"].isChecked():
            self.canvas.stop_wire()
            return
        if self.actions_["connection_overview"].isChecked():
            self.show_overview(False)  # wires are drawn on the canvas
        self.tabs.setCurrentWidget(self.harness_page)
        self.canvas.start_wire()
        self.actions_["wire"].setChecked(self.canvas.wire_mode)

    def undo(self) -> None:
        """Edit > Undo, with what was undone in the status bar (UX-CANVAS-07); on the System
        tab the undo of the diagram. What the step changed is selected again (and brought into
        view)."""
        self.store.finish_pending()  # a run of arrow keys is a step of its own first (R109)
        self.undo_on(self._undo_stack())

    def redo(self) -> None:
        """Edit > Redo, with what was done again in the status bar (UX-CANVAS-07); on the System
        tab the redo of the diagram."""
        self.store.finish_pending()
        self.redo_on(self._undo_stack())

    def _reveal_restored(self, ids: list[str]) -> None:
        """Undo or Redo selected `ids` again: bring them into view on the canvas when it shows
        and they are out of view (the change may have been off screen)."""
        if ids and self.tabs.currentWidget() is self.harness_page:
            self.canvas.reveal(ids)

    def ask_delete_pin_wires(self, pins: list[tuple[str, str]], wires: int) -> bool:
        """True when the person deletes pins together with the wires on them."""
        names = ", ".join(f"{c}:{p}" for c, p in pins)
        box = MessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle(S.DELETE_PINS_TITLE)
        box.setText(
            S.DELETE_PINS_TEXT.format(names=names, wires=_count(wires, S.N_WIRE, S.N_WIRES))
        )
        go = box.addButton(S.DELETE_PINS_AND_WIRES, QMessageBox.ButtonRole.DestructiveRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        name_controls(box)
        box.exec()
        return box.clickedButton() is go

    def _delete_targets(
        self, chosen: list[str]
    ) -> tuple[list[str], list[tuple[str, str]], list[tuple[str, int]], list[str]]:
        """The connectors, pins (not of a chosen connector), wires (with those of a chosen
        cable) and cables that a Delete of the ids `chosen` removes."""
        conns: list[str] = []
        pins: list[tuple[str, str]] = []
        wires: list[tuple[str, int]] = []
        cables: list[str] = []
        for item in chosen:
            kind = split_id(item)
            if kind[0] == "conn":
                conns.append(kind[1])
            elif kind[0] == "pin":
                pins.append((kind[1], kind[2]))
            elif kind[0] == "wire":
                wires.append((kind[1], int(kind[2])))
            elif kind[0] == "cable":
                cables.append(kind[1])
        pins = [(c, p) for c, p in pins if c not in conns]
        for w in self.store.wires():  # a cable goes with its wires (AUD-58)
            if w.cable in cables and (w.cable, w.wire) not in wires:
                wires.append((w.cable, w.wire))
        return conns, pins, wires, cables

    def _on_overview(self) -> bool:
        """True while the Harness tab shows the connection overview, which reads the harness
        and writes nothing into it (R102, HF6-10)."""
        return (
            self.tabs.currentWidget() is self.harness_page
            and self.harness_page.currentWidget() is self.overview
        )

    def _refused_without_types(self) -> bool:
        """True, and the status bar says why, while config/types.json cannot be read: the
        shipped types stand in, and an edit that takes a name from them would write a name
        outside the team's standard (a splice S1 for SP1) that is found late (UPG-09). The
        other edits go on."""
        problem = self.store.types_problem()
        if problem is None:
            return False
        self.show_message(problem)
        return True

    def _refused_on_overview(self, key: str) -> bool:
        """True, and the status bar says why, while the connection overview shows: the Add,
        Connect, Split and Group actions `key` change nothing there, as Cut, Paste and Delete
        (HF7-08). They stay enabled, as Cut does, so that the menu says why (HF8-09). Wire and
        Arrange show the wire drawing instead: what they do is seen there."""
        if not self._on_overview():
            return False
        self.show_message(S.OVERVIEW_REFUSED.format(what=S.OVERVIEW_REFUSED_WHAT[key]))
        return True

    def delete_selection(self) -> bool:
        """Remove the selected connectors, pins, wires and cables (with their wires) in one
        undo step. A pin with wires goes only when the person says so; its wires go with it."""
        held = self.focusWidget()
        if (editor := self.diagram_editor()) is not None:
            if (
                held is not None
                and editor.isAncestorOf(held)
                and not editor.canvas.isAncestorOf(held)
                and held is not editor.canvas
            ):
                # Delete in a field of the Properties or the toolbar is no delete of the
                # selected block or link (HF5-08), as on the Harness tab (UX-CANVAS-10)
                self.show_message(S.SYS_DELETE_IN_FIELD)
                return False
            return editor.delete_selection() > 0
        if held is not None and self.filter_box.isAncestorOf(held):
            return False  # Delete in the Show box is no delete of the harness (UX-CANVAS-10)
        if not self._harness_tab(S.DELETE_WHAT):
            return False
        if self._on_overview():
            self.show_message(S.OVERVIEW_DELETE)
            return False
        chosen, left = self._shown_selection()
        conns, pins, wires, cables = self._delete_targets(chosen)
        if not conns and not wires and not pins and not cables:
            self.show_message(S.SELECT_TO_DELETE_SHOWN if left else S.SELECT_TO_DELETE)
            return False
        doc = self.store.doc
        on_pins = {
            (w.cable, w.wire)
            for c, p in pins
            if c in doc.connectors
            for w in doc.wires_at(c, p)
            if (w.cable, w.wire) not in wires
        }
        if on_pins and not self.ask_delete_pin_wires(pins, len(on_pins)):
            self.show_message(S.NOTHING_DELETED)
            return False

        def edit(doc: HarnessDoc) -> bool:
            for cable, n in wires:
                if any((w.cable, w.wire) == (cable, n) for w in doc.wires()):
                    doc.remove_wire(cable, n)
            for cid, pin in pins:
                doc.remove_pin(cid, pin, with_wires=True)
            for cid in conns:
                if cid in doc.connectors:
                    doc.remove_connector(cid)
            for cable in cables:  # a cable without wires left
                if cable in doc.cables:
                    del doc.cables[cable]
                    doc.meta.wires.pop(cable, None)
                    doc.meta.accessories.pop(cable, None)
            return True

        parts = [_connectors_text(doc, conns, {*wires, *on_pins})] if conns else []
        parts += [_count(len(cables), S.N_CABLE, S.N_CABLES)] if cables else []
        parts += [_count(len(pins), S.N_PIN, S.N_PINS)] if pins else []
        n_wires = len(wires) + len(on_pins)
        parts += [_count(n_wires, S.N_WIRE, S.N_WIRES)] if n_wires else []
        what = S.AND.join(parts)
        if self.store.apply(S.UNDO_DELETE.format(what=what), edit) is None:
            return False
        self.store.select([])
        text = S.DELETED.format(what=what)
        if left:  # the filter of the Wires tab hides them: they stay (HF2-02)
            text += " " + S.HIDDEN_LEFT.format(wires=_count(left, S.N_WIRE, S.N_WIRES))
        self.show_message(text)
        return True

    def show_items(self, ids: list[str]) -> bool:
        """Select the items of `ids` and show them on the canvas (Find, Show in the Check
        window). A filter that would fade them is turned off."""
        ids = [i for i in ids if self.store.exists(i)]
        if not ids:
            self.show_message(S.NOT_IN_HARNESS)
            return False
        self.tabs.setCurrentWidget(self.harness_page)
        if self.canvas.filter is not None:
            self.set_filter(None)
        self.store.select(ids)
        self.canvas.show_items(ids)
        first = split_id(ids[0])
        what = ":".join(first[1:]).lstrip(":")
        more = S.AND_MORE.format(n=len(ids) - 1) if len(ids) > 1 else ""
        self.show_message(S.SELECTED.format(what=what, more=more))
        return True

    def select_all(self) -> None:
        if (editor := self.diagram_editor()) is not None:
            editor.select_all()
            return
        if self.tabs.currentWidget() is self.wires:  # the rows it shows, as a spreadsheet does
            self.wires.select_shown()
            return
        doc = self.store.doc
        self.store.select(
            [conn_id(c) for c in doc.connectors] + [wire_id(w.cable, w.wire) for w in doc.wires()]
        )

    def connect_by_signals(self) -> ConnectDialog | None:
        """The proposal of wires between the two selected connectors (none on the connection
        overview, HF8-09)."""
        if self._refused_on_overview("connect_signals"):
            return None
        conns = [split_id(i)[1] for i in self.store.selection if i.startswith("conn:")]
        if len(conns) != 2 or len(self.store.selection) != 2:
            self.show_message(S.SELECT_TWO)
            return None
        old = self.dialogs.pop("connect", None)
        if old is not None:
            old.close()
            old.deleteLater()
        a, b = conns
        dialog = self._dialog(
            "connect",
            lambda: ConnectDialog(
                self.store,
                a,
                b,
                self,
                self.naming(),
                refused=lambda: self._refused_on_overview("connect_signals"),  # FU-02
            ),
        )
        assert isinstance(dialog, ConnectDialog)
        return dialog

    def connect_pins(self, from_cid: str | None = None) -> ConnectPinsDialog | None:
        """The window that connects lists or ranges of pins. When it opens first, the selected
        connectors (one or two) are its From and To connectors. `from_cid` (or the connector
        whose menu is open on the canvas) is its From connector. None (no window) on the
        connection overview, which writes nothing (HF8-09)."""
        if self._refused_on_overview("connect_pins"):
            return None
        from_cid = from_cid or self.canvas.menu_cid
        dialog = self._dialog(
            "connect_pins",
            lambda: ConnectPinsDialog(
                self.store,
                self,
                lambda: self.parts,
                refused=lambda: self._refused_on_overview("connect_pins"),  # FU-02
            ),
        )
        assert isinstance(dialog, ConnectPinsDialog)
        if from_cid is not None:
            dialog.set_from(from_cid)
        return dialog

    def show_pin_table(self, cid: str) -> PinTableDialog:
        """The pin table of connector `cid` (one window; it shows the last connector asked)."""
        old = self.dialogs.get("pin_table")
        if isinstance(old, PinTableDialog) and old.cid != cid:
            self.dialogs.pop("pin_table")
            old.close()
            old.deleteLater()
        dialog = self._dialog(
            "pin_table",
            lambda: PinTableDialog(
                self.store, cid, self, roles=lambda: self.roles, words=lambda: self.pin_words
            ),
        )
        assert isinstance(dialog, PinTableDialog)
        return dialog
