# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The block diagram of a project, edited in place on the System tab of the Workbench (R25,
R26; since 6.21 no window of its own).

A systems engineer draws the one block diagram of a project here, as quickly as in draw.io, and
the AIT engineer uses it at once, in the same view, with no Save and no loading step: devices
(flight units, EGSE, GSE, facility), subsystem frames that nest, and typed interfaces between
devices ("OBC to payload, RS422 data"; "PCDU to payload, 28 V power"). No connectors, no pins and
no wires: the AIT engineer builds the harness of each interface the usual way. The diagram is the
file `system.blocks.yaml` of the project folder (`hds.blocks`).

Everyone edits: there is no edit mode and no lock for a role. Human factors instead of a lock:

- **Every change is written at once** (the head says "Saved"); a write that fails says so in the
  head and in the status bar. The first write of a session keeps the file as it was opened in
  `system.blocks.yaml.bak`, a way back after the session.
- **Undo takes any change back** (Ctrl+Z on the System tab, also in the Diagram menu; the
  tooltip of the head names what Undo takes back), also a move by a slip of the mouse.
- **Deleting a link that a harness builds asks first** (a block or a frame takes its links with
  it): the harness stays, its tie to the plan would break.
- A diagram that another Workbench has open shows read-only with a line that says who has it
  and **Edit anyway** (the last write wins).
- A file changed by another program (Git, an editor) is read again when the Workbench comes back
  to the front.

The parts:

- **Head:** the title and the folder; the state (saved, problems, the status counts).
- **Toolbar:** Undo, Redo; Unit, EGSE, GSE, Facility (a new block in the middle of the view; `B`
  adds a unit; the Add menu has the block types of the project, `config/types.json`, and Types…
  adds, renames and removes them through every file of the project); Subsystem (a frame, round
  the selected blocks when some are selected); Link (`L`) and the type of a new link; Delete;
  Fit; Check; Export (picture, subsystem picture, list, copy as picture); Show; Open harness;
  New harness….
- **Canvas** (`hds.gui.block_canvas`): exactly the drawing that `blocks export` writes. A
  double-click on empty ground adds a unit; on a block or a frame it puts the cursor in its
  Name; on a link it opens its harness (a menu when there are several), or starts it when it has
  none (**New harness…**).
- **Properties** at the right: of the selected block (name, type, models, subsystem, library
  device, requirements, notes, its interfaces), frame (name, the frame it is inside, notes),
  interface (its two blocks, name, type, requirements, notes, the harnesses it needs per model,
  its status), or of the diagram (title) when nothing is selected. A change is one undo step. A
  new block is a plain named box until the person chooses its library device.
- **Diagram menu** of the Workbench (`fill_menu`): the same actions, with Align, Export list…,
  Copy as picture, Read harnesses again and Implement in open harness.

**Connect the dots** (roadmap R26): **Show** turns the plan into the status of each planned
interface, for all models or for one: a line with its harness is solid with the harness name, a
line with no harness yet is grey and dashed, a problem is magenta (`hds.block_verify`); the lines of
the harness that is open in the Workbench have a yellow halo. A drag from a port to a block whose
planned link that port serves builds that link (its harness opens or starts with the dragged
ports as end connectors); any other drag from a port, from the edge of a block or in Link mode
adds a link. **Implement in open harness** adds the selected interfaces to `harness.implements`
of the harness open in the Workbench. **Check** says which harnesses are tied to their links by
interface name only and offers **Tie by id…** (roadmap R54, `hds.block_tie`): after the list of
sidecars, it writes `harness.implements` into them as one undo step, so the tie no longer depends
on names."""

from __future__ import annotations

import contextlib
import os
import re
from collections.abc import Callable, Sequence
from dataclasses import replace
from pathlib import Path

import yaml
from PySide6.QtCore import QPoint, QPointF, Qt, Signal
from PySide6.QtGui import (
    QAction,
    QGuiApplication,
    QIcon,
    QImage,
    QKeySequence,
    QPainter,
    QPaintEvent,
    QResizeEvent,
    QUndoCommand,
    QUndoStack,
)
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QStackedWidget,
    QToolBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from hds import block_edit, project_rename
from hds.adapter import HarnessView
from hds.block_harness import (
    EndChoice,
    NewHarnessError,
    default_ends,
    device_of,
    interfaces_of,
    new_harness,
)
from hds.block_outputs import (
    LinkStatus,
    item_key,
    list_rows,
    models_text,
    png,
    reqs_text,
    subsystem_stem,
    sums_text,
    type_picture,
    write_drawing,
    write_list,
)
from hds.block_ports import Port, block_ports, port_of
from hds.block_tie import TieOffer
from hds.block_verify import (
    ANY,
    DONE,
    OPEN,
    Verification,
    link_status,
    same_name,
    short,
    verify,
)
from hds.blocks import (
    BLOCK_TYPES,
    FILE_NAME,
    LINE_STYLES,
    MODELS,
    NEW_LINES,
    RIGHT_ANGLE,
    STRAIGHT,
    BlocksError,
    Diagram,
    FieldValue,
    Interface,
    blocks_path,
    dump_blocks,
    load_blocks,
    project_types,
    reqs_from_text,
    with_field,
)
from hds.connection_list import ViewCache
from hds.files import FileLock, atomic_write, disk_message
from hds.gui import strings as S
from hds.gui.a11y import name_controls
from hds.gui.block_canvas import BlockCanvas, kind_of, name_of
from hds.gui.block_dialogs import CopiesDialog, InsertSubsystemDialog, PortDialog
from hds.gui.block_fields import FieldRows
from hds.gui.carry_dialog import MAX_LINES, ask_carry, files_text
from hds.gui.dialogs import TextDialog, note_label
from hds.gui.icons import icon, swatch_icon
from hds.gui.lookup import Found, find_in_diagram
from hds.gui.theme import current_theme, mark
from hds.library import (
    Library,
    LibraryError,
    add_device_port,
    check_name,
    edit_device_port,
    make_library,
    remove_device_port,
    restore,
    restore_checked,
    snapshot,
)
from hds.ods import PlanResults, plan_path, plan_results, results_summary
from hds.vocabulary import SHIPPED, BlockType, InterfaceType, Types

COMBO_CHARS = 6  # the toolbar choices when the window is narrow
QWIDGETSIZE_MAX = (1 << 24) - 1  # no maximum width (Qt's QWIDGETSIZE_MAX)
STEM = FILE_NAME.removesuffix(".yaml")  # the outputs: system.blocks.svg, .png, .ods, ...
CLIP_MARK = "#hds-blocks-part\n"  # the first line of copied blocks on the clipboard
ICONS = {
    "save": "save",
    "export": "export",
    "export_subsystem": "export-part",
    "export_list": "list",
    "copy_picture": "picture",
    "undo": "undo",
    "redo": "redo",
    "cut": "cut",
    "copy": "copy",
    "paste": "paste",
    "delete": "delete",
    "select_all": "select-all",
    "align_left": "align-left",
    "align_top": "align-top",
    "types": "types",
    "add_flight": "connector",
    "add_egse": "connector",
    "add_gse": "connector",
    "add_facility": "connector",
    "add_subsystem": "frame",
    "copies": "redundant",
    "insert_subsystem": "insert-frame",
    "link": "link",
    "zoom_in": "zoom-in",
    "zoom_out": "zoom-out",
    "fit": "fit",
    "check": "check",
    "new_harness": "harness",
    "implement": "implement",
    "refresh": "refresh",
    "open_harness": "open",
}
ICON_ONLY_FIRST = (
    "undo",
    "redo",
    "delete",
    "fit",
    "export",
    "check",
    "open_harness",
)  # well-known icons: text goes first
ALL = ""  # the Show choice "All models" (None is the plan)


class _Step(QUndoCommand):
    """One change of the diagram: the window shows `before` on undo and `after` on redo.

    The step keeps the selection too (UX-CANVAS-07): Undo selects again what was selected when
    the change was made (after Undo of a delete: the items that came back), Redo what was
    selected when the step was undone; both bring those items into view when they are out of
    it. The first redo (the push) selects `selected` (None: what is still there)."""

    def __init__(
        self,
        window: BlockEditor,
        before: Diagram,
        after: Diagram,
        text: str,
        files: project_rename.Plan | None = None,
    ) -> None:
        super().__init__(text)
        self.editor, self.before, self.after = window, before, after
        self.selected: list[str] | None = None
        self.selected_before = list(window.canvas.selected)
        # the sidecars that follow a rename (R43): written with the step, written back on Undo
        self.files = files
        self._pushed = False

    def redo(self) -> None:
        if self.files is not None:
            self.editor.carry_files(self.files, again=self._pushed)
        self.editor._show(self.after, self.selected)
        if self._pushed:
            self.editor.canvas.reveal(self.editor.canvas.selected)
        self._pushed = True

    def undo(self) -> None:
        if self.files is not None:
            self.editor.carry_files(self.files, back=True)
        self.selected = list(self.editor.canvas.selected)
        self.editor._show(self.before, self.selected_before)
        self.editor.canvas.reveal(self.editor.canvas.selected)


class _PortStep(_Step):
    """A change of a port: the files of a library device (and the diagram, when the block gets
    its `library` device; and the sidecars that follow a port rename, `plan`): undo writes the
    device files back as they were, redo as they were after the change (the first redo is the
    change itself, already written). The files are written back only when they still hold what
    the step left, byte for byte: a device edited since (Devices…, Edit device…, an editor) is
    left as it is, and a message box says so (HF2-01, HF2-12). Each replaced or removed device
    file keeps its `.bak`."""

    def __init__(
        self,
        window: BlockEditor,
        before: Diagram,
        after: Diagram,
        text: str,
        files: tuple[dict[Path, bytes | None], dict[Path, bytes | None]],
        plan: project_rename.Plan | None = None,
    ) -> None:
        super().__init__(window, before, after, text, plan)
        self.files_before, self.files_after = files

    def _write(self, expect: dict[Path, bytes | None], files: dict[Path, bytes | None]) -> None:
        try:
            _done, left = restore_checked(expect, files)
        except OSError as exc:
            self.editor.warn_files(
                S.BLK_PORT_FILES_FAILED.format(
                    error=disk_message(exc, Path(exc.filename or self.editor.folder))
                )
            )
            return
        if left:
            self.editor.warn_files(
                S.BLK_PORT_FILES_LEFT.format(files=files_text(sorted({p.name for p in left})))
            )

    def redo(self) -> None:
        if self._pushed:
            self._write(self.files_before, self.files_after)
        self.editor.library_changed()
        super().redo()

    def undo(self) -> None:
        self._write(self.files_after, self.files_before)
        self.editor.library_changed()
        super().undo()


class _TieStep(_Step):
    """Tie by id (R54): the sidecars of the harnesses tied by name get `harness.implements`.
    The diagram does not change; undo writes the sidecars back as they were, redo as the tie
    left them, each only while it holds what the step left (a sidecar saved since is left as
    it is, and a message box says so)."""

    def redo(self) -> None:
        if self.files is not None:
            self.editor.tie_files(self.files, again=self._pushed)
        files, self.files = self.files, None
        super().redo()
        self.files = files

    def undo(self) -> None:
        if self.files is not None:
            self.editor.tie_files(self.files, back=True)
        files, self.files = self.files, None
        super().undo()
        self.files = files


def device_name(block: str) -> str:
    """A device name for a block that has none: its name where that can be a file name, else
    its name with `_` for each run of other characters (`Battery simulator` ->
    `Battery_simulator`)."""
    name = re.sub(r"[^A-Za-z0-9_+.-]+", "_", block.strip()).strip("_.") or "Device"
    return name


def type_icon(types: Types, t: BlockType) -> QIcon:
    """The icon of a block type in a menu or a choice box: its colours and its picture (R36)."""
    pic = type_picture(types, t.key)
    if pic is None:
        return swatch_icon(t.fill, t.stroke)
    return swatch_icon(t.fill, t.stroke, pic.strokes, pic.filled)


def type_text(t: BlockType | InterfaceType) -> str:
    """The text of a block or interface type in a choice box; a type that no list of the
    project has says so."""
    return t.name if t.known else S.BLK_TYPE_UNKNOWN.format(type=t.key)


class Properties(QWidget):
    """The properties of the selection: one page per kind of item (see the module)."""

    def __init__(self, window: BlockEditor) -> None:
        super().__init__()
        self.editor = window
        self._filling = False
        theme = current_theme()
        box = QVBoxLayout(self)
        box.setContentsMargins(theme.space(8), theme.space(8), theme.space(8), theme.space(8))
        heading = QLabel(S.BLK_PANEL)
        heading.setProperty("heading", True)
        box.addWidget(heading)
        self.pages = QStackedWidget()
        box.addWidget(self.pages, 1)
        # the diagram (nothing selected)
        page, form = self._page()
        self.title = QLineEdit()
        form.addRow(S.BLK_DIAGRAM_TITLE, self.title)
        self.lines = QComboBox()  # how the links are drawn: right-angle or straight
        for style in LINE_STYLES[::-1]:
            self.lines.addItem(S.BLK_LINES_CHOICES[style], style)
        self.lines.setToolTip(S.BLK_LINES_TIP)
        form.addRow(S.BLK_LINES, self.lines)
        self.counts = note_label()
        form.addRow(self.counts)
        self.sums = note_label()  # the sums of the whole diagram (R48)
        self.sums.setToolTip(S.BLK_SUMS_TIP)
        form.addRow(S.BLK_SUMS, self.sums)
        self.diagram_form = form
        self.hint = note_label(S.BLK_EMPTY_HINT)
        form.addRow(self.hint)
        self.diagram_page = page
        # a block
        page, form = self._page()
        self.block_name = QLineEdit()
        form.addRow(S.BLK_NAME, self.block_name)
        self.block_type = QComboBox()
        self.block_type.setToolTip(S.BLK_TYPE_TIP)
        form.addRow(S.BLK_TYPE, self.block_type)
        models = QWidget()
        self.models_row = QHBoxLayout(models)
        self.models_row.setContentsMargins(0, 0, 0, 0)
        self.models: dict[str, QCheckBox] = {}
        self._set_models(MODELS)
        form.addRow(S.BLK_MODELS, models)
        self.block_parent = QComboBox()
        form.addRow(S.BLK_SUBSYSTEM, self.block_parent)
        self.library = QComboBox()
        self.library.setEditable(True)
        self.library.setToolTip(S.BLK_LIBRARY_TIP)
        form.addRow(S.BLK_LIBRARY, self.library)
        self.block_reqs = QLineEdit()
        self.block_reqs.setToolTip(S.BLK_REQS_TIP)
        form.addRow(S.BLK_REQS, self.block_reqs)
        # the own fields of its type (R48), as rows after Requirements
        self.block_fields = FieldRows(
            form, self.block_reqs, lambda n, v: self._field("block", n, v), self._refused
        )
        self.block_notes = QLineEdit()
        form.addRow(S.BLK_NOTES, self.block_notes)
        self.block_links = note_label()
        form.addRow(S.BLK_INTERFACES, self.block_links)
        self.block_page = page
        # a subsystem
        page, form = self._page()
        self.sub_name = QLineEdit()
        form.addRow(S.BLK_NAME, self.sub_name)
        self.sub_parent = QComboBox()
        form.addRow(S.BLK_PARENT, self.sub_parent)
        self.sub_notes = QLineEdit()
        form.addRow(S.BLK_NOTES, self.sub_notes)
        self.sub_sums = note_label()  # the number fields added up over its blocks (R48)
        self.sub_sums.setToolTip(S.BLK_SUMS_TIP)
        form.addRow(S.BLK_SUMS, self.sub_sums)
        self.sub_form = form
        self.sub_page = page
        # an interface
        page, form = self._page()
        self.ends = note_label()
        form.addRow(S.BLK_FROM_TO, self.ends)
        self.swap = QPushButton(S.BLK_SWAP)
        form.addRow(self.swap)
        self.if_name = QLineEdit()
        form.addRow(S.BLK_NAME, self.if_name)
        self.if_type = QComboBox()
        self.if_type.setToolTip(S.BLK_TYPE_TIP)
        form.addRow(S.BLK_TYPE, self.if_type)
        self.if_reqs = QLineEdit()
        self.if_reqs.setToolTip(S.BLK_REQS_TIP)
        form.addRow(S.BLK_REQS, self.if_reqs)
        self.if_fields = FieldRows(
            form, self.if_reqs, lambda n, v: self._field("interface", n, v), self._refused
        )
        self.if_notes = QLineEdit()
        form.addRow(S.BLK_NOTES, self.if_notes)
        self.needs = note_label()
        form.addRow(S.BLK_HARNESSES, self.needs)
        self.if_status = note_label()
        form.addRow(S.BLK_STATUS, self.if_status)
        self.new_button = QPushButton(S.BLK_ACTIONS["new_harness"][0])
        self.new_button.setToolTip(S.BLK_ACTIONS["new_harness"][1])
        form.addRow(self.new_button)
        self.implement_button = QPushButton(S.BLK_ACTIONS["implement"][0])
        self.implement_button.setToolTip(S.BLK_ACTIONS["implement"][1])
        form.addRow(self.implement_button)
        self.if_page = page
        # several items
        page, form = self._page()
        self.several = note_label()
        form.addRow(self.several)
        self.several_page = page

        self.title.editingFinished.connect(self._title)
        self.lines.activated.connect(lambda _i: self.editor.set_lines(self.lines.currentData()))
        self.block_name.editingFinished.connect(lambda: self._rename(self.block_name))
        self.sub_name.editingFinished.connect(lambda: self._rename(self.sub_name))
        self.block_type.activated.connect(lambda _i: self._block())
        self.block_parent.activated.connect(lambda _i: self._block())
        line = self.library.lineEdit()
        if line is not None:
            line.editingFinished.connect(self._block)
        self.library.activated.connect(lambda _i: self._block())
        self.block_reqs.editingFinished.connect(self._block)
        self.block_notes.editingFinished.connect(self._block)
        self.sub_parent.activated.connect(lambda _i: self._subsystem())
        self.sub_notes.editingFinished.connect(self._subsystem)
        self.if_name.editingFinished.connect(self._interface)
        self.if_type.activated.connect(lambda _i: self._interface())
        self.if_reqs.editingFinished.connect(self._interface)
        self.if_notes.editingFinished.connect(self._interface)
        self.swap.clicked.connect(self._swap)
        self.new_button.clicked.connect(lambda: self.editor.new_harness())
        self.implement_button.clicked.connect(lambda: self.editor.implement())

    def _set_models(self, models: tuple[str, ...]) -> None:
        """One tick per model to choose from (the models of the project and those the block
        lists); the ticks are made again only when the models change."""
        if tuple(self.models) == models:
            return
        while self.models_row.count():
            item = self.models_row.takeAt(0)
            widget = item.widget() if item is not None else None
            if widget is not None:
                widget.deleteLater()
        self.models = {}
        for m in models:
            tick = QCheckBox(m)
            tick.setAccessibleName(f"{S.BLK_MODELS} {m}")
            tick.clicked.connect(lambda _on: self._block())
            self.models[m] = tick
            self.models_row.addWidget(tick)
        self.models_row.addStretch(1)

    @staticmethod
    def _set_choices(combo: QComboBox, choices: list[tuple[str, str]], now: str) -> None:
        """Fill `combo` with (text, value) and choose `now`."""
        combo.clear()
        for text, value in choices:
            combo.addItem(text, value)
        combo.setCurrentIndex(max(0, combo.findData(now)))

    def _page(self) -> tuple[QWidget, QFormLayout]:
        page = QWidget()
        form = QFormLayout(page)
        form.setContentsMargins(0, 0, 0, 0)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.pages.addWidget(page)
        return page, form

    @property
    def diagram(self) -> Diagram:
        return self.editor.diagram

    def key(self) -> str | None:
        sel = self.editor.canvas.selected
        return sel[0] if len(sel) == 1 else None

    # ---- filling in ------------------------------------------------------------------------
    def fill(self) -> None:
        self._filling = True
        try:
            self._fill()
            for edit in self.findChildren(QLineEdit):  # the start of a long text (VIS-26)
                if not edit.hasFocus():
                    edit.setCursorPosition(0)
        finally:
            self._filling = False

    def _fill(self) -> None:
        d = self.diagram
        sel = self.editor.canvas.selected
        self.editor.show_lines(d.lines)
        if not sel:
            self.title.setText(d.title or "")
            self.lines.setCurrentIndex(self.lines.findData(d.lines))
            self.counts.setText(
                S.BLK_COUNTS.format(
                    blocks=len(d.blocks),
                    subsystems=len(d.subsystems),
                    interfaces=len(d.interfaces),
                )
            )
            sums = sums_text(d, None)
            self.sums.setText(sums)
            self.diagram_form.setRowVisible(self.sums, bool(sums))
            self.pages.setCurrentWidget(self.diagram_page)
            return
        if len(sel) > 1:
            self.several.setText(S.BLK_SEVERAL.format(n=len(sel)))
            self.pages.setCurrentWidget(self.several_page)
            return
        kind, name = kind_of(sel[0]), name_of(sel[0])
        block, sub, iface = d.block(name), d.subsystem(name), d.interface(name)
        if kind == "block" and block is not None:
            self.block_name.setText(block.name)
            types = d.types
            offered = types.offered_block_types([block.type])
            self._set_choices(self.block_type, [(type_text(t), t.key) for t in offered], block.type)
            for n, t in enumerate(offered):
                self.block_type.setItemIcon(n, type_icon(types, t))
            self._set_models(types.offered_models(block.models))
            has = d.has_models(block) or not types.is_block_type(block.type)
            for m, tick in self.models.items():
                tick.setChecked(m in block.models)
                tick.setEnabled(has or m in block.models)
            self._parents(self.block_parent, block.subsystem, ())
            self.library.clear()
            self.library.addItem("", None)
            for dev in self.editor.library_devices():
                self.library.addItem(dev, dev)
            self.library.setEditText(block.library or "")
            self.block_reqs.setText(reqs_text(block.reqs))
            self.block_fields.show(d.fields_of(block), block.fields)
            self.block_notes.setText(block.notes or "")
            links = [
                S.BLK_LINK_STATE.format(
                    id=i.id,
                    other=i.other(block.name),
                    name=i.label,
                    type=i.type,
                    state=self.editor.state_text(i.id),
                )
                if self.editor.verification is not None
                else f"{i.id} {i.other(block.name)}: {i.label} ({i.type})"
                for i in d.interfaces_of(block.name)
            ]
            self.block_links.setText("\n".join(links) if links else S.BLK_NO_INTERFACE)
            self.pages.setCurrentWidget(self.block_page)
        elif kind == "subsystem" and sub is not None:
            self.sub_name.setText(sub.name)
            self._parents(self.sub_parent, sub.parent, (sub.name, *d.inside(sub.name)))
            self.sub_notes.setText(sub.notes or "")
            sums = sums_text(d, sub.name)
            self.sub_sums.setText(sums)
            self.sub_form.setRowVisible(self.sub_sums, bool(sums))
            self.pages.setCurrentWidget(self.sub_page)
        elif kind == "interface" and iface is not None:
            self.ends.setText(S.BLK_FROM_TO_TEXT.format(a=iface.from_block, b=iface.to_block))
            self.if_name.setText(iface.name or "")
            self._set_choices(
                self.if_type,
                [(type_text(t), t.key) for t in d.types.offered_interface_types([iface.type])],
                iface.type,
            )
            self.if_reqs.setText(reqs_text(iface.reqs))
            self.if_fields.show(d.fields_of(iface), iface.fields)
            self.if_notes.setText(iface.notes or "")
            self.needs.setText(models_text(d, iface))
            self.if_status.setText(self.editor.status_text(iface.id))
            self.pages.setCurrentWidget(self.if_page)

    def _parents(self, combo: QComboBox, now: str | None, exclude: tuple[str, ...]) -> None:
        combo.clear()
        combo.addItem(S.BLK_TOP, None)
        for s in self.diagram.subsystems:
            if s.name not in exclude:
                combo.addItem(s.name, s.name)
        index = combo.findData(now)
        combo.setCurrentIndex(max(0, index))

    def focus_name(self) -> None:
        page = self.pages.currentWidget()
        field = {
            id(self.block_page): self.block_name,
            id(self.sub_page): self.sub_name,
            id(self.if_page): self.if_name,
            id(self.diagram_page): self.title,
        }.get(id(page))
        if field is not None:
            field.setFocus()
            field.selectAll()

    # ---- edits -----------------------------------------------------------------------------
    def _apply(self, edit: Callable[[Diagram], Diagram], text: str, select: list[str]) -> None:
        if not self._filling:
            self.editor.apply(edit, text, select)

    def _title(self) -> None:
        title = self.title.text().strip() or None
        if title != self.diagram.title:
            self._apply(lambda d: replace(d, title=title), S.BLK_UNDO_TITLE, [])

    def _rename(self, field: QLineEdit) -> None:
        key = self.key()
        if key is None or self._filling:
            return
        old, new = name_of(key), field.text().strip()
        if new == old:
            return
        self.editor.rename(old, new, [f"{kind_of(key)}:{new}"])

    def _block(self) -> None:
        key = self.key()
        block = None if key is None else self.diagram.block(name_of(key))
        if key is None or block is None or self._filling:
            return
        kind = self.block_type.currentData()
        types = self.diagram.types
        ticked = tuple(m for m, tick in self.models.items() if tick.isChecked())
        has = types.has_models(kind, ticked) if types.is_block_type(kind) else True
        models = ticked if has else ()
        library = self.library.currentText().strip() or None
        reqs = self._reqs(self.block_reqs, f"blocks.{block.name}.reqs")
        if reqs is None:
            return
        new = replace(
            block,
            type=kind,
            models=models,
            subsystem=self.block_parent.currentData(),
            library=library,
            notes=self.block_notes.text().strip() or None,
            reqs=reqs,
        )
        if new != block:
            self._apply(
                lambda d: d.update_block(new), S.BLK_UNDO_EDIT.format(name=block.name), [key]
            )

    def _subsystem(self) -> None:
        key = self.key()
        sub = None if key is None else self.diagram.subsystem(name_of(key))
        if key is None or sub is None or self._filling:
            return
        new = replace(
            sub, parent=self.sub_parent.currentData(), notes=self.sub_notes.text().strip() or None
        )
        if new != sub:
            self._apply(
                lambda d: d.update_subsystem(new), S.BLK_UNDO_EDIT.format(name=sub.name), [key]
            )

    def _interface(self) -> None:
        key = self.key()
        iface = None if key is None else self.diagram.interface(name_of(key))
        if key is None or iface is None or self._filling:
            return
        reqs = self._reqs(self.if_reqs, f"{iface.id}.reqs")
        if reqs is None:
            return
        new = replace(
            iface,
            name=self.if_name.text().strip() or None,
            type=self.if_type.currentData(),
            notes=self.if_notes.text().strip() or None,
            reqs=reqs,
        )
        if new != iface and not self._filling:
            self.editor.rename_interface(iface, new, [key])

    def _field(self, kind: str, name: str, value: FieldValue | None) -> None:
        """One own field of the selected block or link changed (R48): one undo step."""
        key = self.key()
        if key is None or self._filling:
            return
        d = self.diagram
        if kind == "block":
            block = d.block(name_of(key))
            if block is None or with_field(block.fields, name, value) == block.fields:
                return
            new_block = replace(block, fields=with_field(block.fields, name, value))
            self._apply(
                lambda d: d.update_block(new_block), S.BLK_UNDO_EDIT.format(name=block.name), [key]
            )
            return
        iface = d.interface(name_of(key))
        if iface is None or with_field(iface.fields, name, value) == iface.fields:
            return
        new_iface = replace(iface, fields=with_field(iface.fields, name, value))
        self._apply(
            lambda d: d.update_interface(new_iface), S.BLK_UNDO_EDIT.format(name=iface.id), [key]
        )

    def _refused(self, reason: str) -> None:
        """A typed value that cannot be used: the status bar says why, the panel fills again."""
        self.editor.show_message(reason)
        self.fill()

    def _reqs(self, field: QLineEdit, path: str) -> tuple[str, ...] | None:
        """The requirement IDs typed in `field`; None when they are refused (the status bar
        tells why, and the field shows the IDs of the diagram again)."""
        try:
            return reqs_from_text(path, field.text())
        except BlocksError as exc:
            self.editor.show_message(S.BLK_REFUSED.format(error=exc))
            self.fill()
            return None

    def _swap(self) -> None:
        key = self.key()
        iface = None if key is None else self.diagram.interface(name_of(key))
        if key is None or iface is None:
            return
        new = replace(
            iface, from_block=iface.to_block, to_block=iface.from_block, route=iface.route[::-1]
        )
        self._apply(lambda d: d.update_interface(new), S.BLK_UNDO_EDIT.format(name=iface.id), [key])


class ElidedLabel(QLabel):
    """A one-line label that ends in "…" when it is cut (the folder of the title stopped in the
    middle of a letter: VIS-28); the tooltip has the folder whole."""

    def shown_text(self) -> str:
        width = self.contentsRect().width()
        return self.fontMetrics().elidedText(self.text(), Qt.TextElideMode.ElideRight, width)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        self.style().drawItemText(
            painter,
            self.contentsRect(),
            int(self.alignment()),
            self.palette(),
            self.isEnabled(),
            self.shown_text(),
            self.foregroundRole(),
        )


def file_stamp(path: Path) -> tuple[int, int] | None:
    """When and how large the file `path` was written (None: no file)."""
    try:
        st = path.stat()
    except OSError:
        return None
    return st.st_mtime_ns, st.st_size


class BlockEditor(QWidget):
    """The block diagram of one project folder, edited in place on the System tab: see the
    module."""

    #: a new harness for interfaces of the diagram (`HarnessDoc`) and the project folder
    new_harness_requested = Signal(object, object)
    #: interface ids to add to `harness.implements` of the harness open in the Workbench
    implement_requested = Signal(list)
    #: the path of a harness of the folder to open in the Workbench
    open_harness_requested = Signal(object)
    #: the types of the project were changed (config/types.json, maybe sidecars)
    types_written = Signal()
    #: sidecars of the folder were written to follow a rename (R43): the changed values
    #: (`hds.project_rename.Change`, as they are on disk now)
    sidecars_written = Signal(list)
    #: a message for the status bar of the Workbench
    message = Signal(str)
    #: the undo steps, the saved state or the read-only state changed (the Workbench actions)
    state_changed = Signal()

    def __init__(
        self,
        folder: Path,
        config_folder: Callable[[], Path | None] = lambda: None,
        lock_files: bool = True,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("block_editor")
        self.folder = Path(folder)
        self.path = blocks_path(self.folder)
        self.config_folder = config_folder
        self.read_only = False
        self.lock: FileLock | None = None
        self.holder: str | None = None  # who holds the lock of another Workbench
        # the block types, models and interface types of the project (config/types.json)
        self.types = SHIPPED
        self.type_actions: list[QAction] = []  # Add > a block of each type of the project
        self.types_dialog: QDialog | None = None
        self.diagram = Diagram()
        self.undo_stack = QUndoStack(self)
        self.actions_: dict[str, QAction] = {}
        self.link_type = QComboBox()
        self.check_dialog: TextDialog | None = None
        self.tie_button: QPushButton | None = None  # Tie by id… of the Check window (R54)
        self.ties: TieOffer | None = None  # what Tie by id… writes (filled by the check)
        self._library: list[str] | None = None
        self._lib: Library | None | bool = False  # False: not read yet
        # the status of the planned interfaces (R26): the Show choice, the harnesses of the
        # folder (read when the status is shown) and the result of the comparison
        self.show_model = QComboBox()
        self.views: list[tuple[str, HarnessView]] | None = None
        self.views_error: str | None = None
        self.tests_line = ""  # the written results of the plans of the folder (R49)
        self._views_key: tuple[tuple[str, int, int], ...] | None = None
        self._view_cache = ViewCache()  # a harness is read again only when it changed (R55)
        self._results: dict[str, tuple[HarnessView, tuple[int, int] | None, PlanResults]] = {}
        self.verification: Verification | None = None
        self.status: dict[str, LinkStatus] | None = None
        self.open_harness: str | None = None  # the file name of the harness open in the Workbench
        self._pinned: dict[str, str] = {}  # block -> the port that a drag chose, for its harness
        # every change is written at once; the first write of a session keeps the file as it
        # was opened in system.blocks.yaml.bak (a way back after the session)
        self._backed_up = False
        self._carrying = False  # the question of a rename is open (R43)
        self.save_error: str | None = None  # why the last write failed (None: saved)
        self.stamp: tuple[int, int] | None = None  # the file as read or written last
        self.last_message = ""
        theme = current_theme()

        self.canvas = BlockCanvas()
        self.canvas.setObjectName("system_canvas")
        self.canvas.setAccessibleName(S.SYS_CANVAS)
        self.properties = Properties(self)
        split = QSplitter(Qt.Orientation.Horizontal)
        split.setChildrenCollapsible(False)
        split.addWidget(self.canvas)
        scroll = QScrollArea()  # the Properties scroll on a low screen at a large text size
        scroll.setWidget(self.properties)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        split.addWidget(scroll)
        split.setStretchFactor(0, 1)
        split.setStretchFactor(1, 0)
        split.setSizes([900, 320])
        self.splitter = split

        # the head: the title of the diagram and its folder, then the state (saved, problems,
        # status counts, what Undo takes back)
        head = QWidget()
        head.setObjectName("system_bar")
        row = QHBoxLayout(head)
        row.setContentsMargins(theme.space(8), theme.space(4), theme.space(12), theme.space(4))
        self.title = ElidedLabel()
        self.title.setObjectName("system_title")
        mark(self.title, "heading")
        # a long folder name is cut, not a reason for a wider window (the tooltip has it whole)
        self.title.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        row.addWidget(self.title, 1)
        self.counts = QLabel()
        self.counts.setObjectName("system_state")
        mark(self.counts, "muted")
        row.addWidget(self.counts)
        # the diagram is open in another Workbench: read-only here, until the person edits anyway
        self.lock_row = QWidget()
        self.lock_row.setObjectName("system_lock")
        lock_box = QHBoxLayout(self.lock_row)
        lock_box.setContentsMargins(theme.space(8), 0, theme.space(8), theme.space(4))
        self.lock_label = QLabel()
        self.lock_label.setWordWrap(True)
        mark(self.lock_label, "warning")
        lock_box.addWidget(self.lock_label, 1)
        self.edit_anyway_button = QPushButton(S.SYS_EDIT_ANYWAY)
        self.edit_anyway_button.setObjectName("system_edit_anyway")
        self.edit_anyway_button.setToolTip(S.SYS_EDIT_ANYWAY_TIP)
        self.edit_anyway_button.clicked.connect(self.edit_anyway)
        lock_box.addWidget(self.edit_anyway_button)
        self.lock_row.setVisible(False)

        self._make_actions()
        self._make_toolbar()
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(0)
        box.addWidget(head)
        box.addWidget(self.lock_row)
        box.addWidget(self.toolbar)
        box.addWidget(split, 1)

        self.canvas.selection_changed.connect(lambda _k: self._selection())
        self.show_model.activated.connect(lambda _i: self.refresh_status())
        self.canvas.edit_requested.connect(self.apply)
        self.canvas.add_requested.connect(lambda x, y: self.add_block(self.first_type(), (x, y)))
        self.canvas.link_requested.connect(self.link)
        self.canvas.port_link_requested.connect(self.port_link)
        self.canvas.ground_link_requested.connect(self.link_to_ground)
        self.canvas.name_requested.connect(self.activate)
        self.canvas.message.connect(self.show_message)
        self.canvas.item_actions = [
            self.actions_[k] for k in ("cut", "copy", "delete", "copies", "align_left", "align_top")
        ]
        self.canvas.ground_actions = [
            self.actions_[k]
            for k in (
                "add_flight",
                "add_egse",
                "add_gse",
                "add_facility",
                "paste",
                "insert_subsystem",
                "right_angle",
            )
        ]
        self.canvas.frame_actions = [self.actions_["export_subsystem"]]
        self.canvas.block_actions = [self.actions_["add_port"]]
        self.canvas.port_actions = [self.actions_[k] for k in ("edit_port", "remove_port")]
        self.canvas.link_actions = [self.actions_["add_bend"], self.actions_["straighten"]]
        self.canvas.bend_actions = [self.actions_[k] for k in ("remove_bend", "straighten")]
        self.canvas.port_edit_requested.connect(lambda b, c: self.edit_port(b, c))
        self.undo_stack.indexChanged.connect(lambda _i: self._stack_changed())
        if lock_files:
            self._take_lock()
        self._update_head()
        name_controls(self)

    # ---- actions ---------------------------------------------------------------------------
    def _action(
        self,
        key: str,
        slot: Callable[[], object],
        keys: str | QKeySequence.StandardKey | None = None,
    ) -> QAction:
        text, tip = S.BLK_ACTIONS[key]
        act = QAction(text, self)
        act.setObjectName(f"block_action_{key}")
        if keys is not None:
            act.setShortcut(QKeySequence(keys))
        if tip:
            act.setToolTip(tip)
        if key in ICONS:
            act.setIcon(icon(ICONS[key]))
        act.triggered.connect(lambda _checked=False: slot())
        self.actions_[key] = act
        return act

    def _make_actions(self) -> None:
        """The actions of the diagram. Undo, Redo, Cut, Copy, Paste, Delete, Select all, Zoom
        and Check have no keys of their own: the keys of the Workbench act on the diagram while
        the System tab shows (`MainWindow`), so one key never means two things."""
        a = self._action
        a("save", self.save)
        a("export", lambda: self.export_picture())
        a("export_subsystem", lambda: self.export_subsystem_picture())
        a("export_list", lambda: self.export_list())
        a("copy_picture", self.copy_picture)
        a("undo", self.undo_stack.undo)
        a("redo", self.undo_stack.redo)
        a("cut", self.cut)
        a("copy", self.copy)
        a("paste", self.paste)
        a("delete", self.delete_selection)
        a("select_all", self.select_all)
        a("align_left", lambda: self.align("left"))
        a("align_top", lambda: self.align("top"))
        square = a("right_angle", lambda: self.set_lines(self._lines_wanted()))
        square.setCheckable(True)
        for kind in BLOCK_TYPES:
            a(f"add_{kind}", lambda k=kind: self.add_block(k))  # type: ignore[misc]
        # one key without a modifier: it acts on the canvas only, so that B and L can be typed
        # in a field of the Properties
        unit = self.actions_["add_flight"]
        unit.setShortcut(QKeySequence("B"))
        unit.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self.canvas.addAction(unit)
        a("add_subsystem", self.add_subsystem)
        a("copies", lambda: self.add_copies()).setEnabled(False)  # one block selected: on
        a("insert_subsystem", lambda: self.insert_subsystem())
        a("add_port", lambda: self.add_port()).setEnabled(False)  # one block selected: on
        a("edit_port", lambda: self.edit_port(*(self.canvas.menu_port or ("", ""))))
        a("remove_port", lambda: self.remove_port(*(self.canvas.menu_port or ("", ""))))
        a("add_bend", self.add_bend_at_menu)
        a("remove_bend", self.remove_bend_at_menu)
        a("straighten", self.straighten_selected)
        link = a("link", lambda: None, "L")
        link.setCheckable(True)
        link.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        link.toggled.connect(self.canvas.set_link_mode)
        self.canvas.addAction(link)
        a("zoom_in", self.canvas.zoom_in)
        a("zoom_out", self.canvas.zoom_out)
        a("fit", self.canvas.fit)
        a("check", self.show_check)
        a("open_harness", lambda: self.open_selected())
        new = a("new_harness", lambda: self.new_harness(), "Ctrl+Shift+H")
        a("implement", lambda: self.implement())
        refresh = a("refresh", lambda: self.refresh_status(reread=True), "F5")
        for act in (new, refresh):
            act.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            self.addAction(act)
        a("types", lambda: self.show_types())
        self.fill_show_model()
        self.show_model.setAccessibleName(S.BLK_SHOW)
        self.show_model.setToolTip(S.BLK_SHOW_TIP)
        undo, redo = self.actions_["undo"], self.actions_["redo"]
        undo.setEnabled(False)
        redo.setEnabled(False)
        self.undo_stack.canUndoChanged.connect(undo.setEnabled)
        self.undo_stack.canRedoChanged.connect(redo.setEnabled)
        self.fill_link_types()
        self.link_type.setAccessibleName(S.BLK_LINK_TYPE)
        self.link_type.setToolTip(S.BLK_LINK_TYPE)
        self.add_menu = QMenu(S.BLK_MENU_ADD, self)
        self.add_menu.setObjectName("block_menu_add")
        for key in ("add_flight", "add_egse", "add_gse", "add_facility", "add_subsystem", "link"):
            self.add_menu.addAction(self.actions_[key])
        self.add_menu.addSeparator()
        self.add_menu.addAction(self.actions_["copies"])
        self.add_menu.addAction(self.actions_["add_port"])
        self.add_menu.addAction(self.actions_["insert_subsystem"])

    #: the Diagram menu of the Workbench (None: a line between groups)
    MENU: tuple[str | None, ...] = (
        "undo",
        "redo",
        None,
        "cut",
        "copy",
        "paste",
        "delete",
        "select_all",
        "align_left",
        "align_top",
        "right_angle",
        None,
        "check",
        "refresh",
        None,
        "open_harness",
        "new_harness",
        "implement",
        None,
        "export",
        "export_subsystem",
        "export_list",
        "copy_picture",
        None,
        "types",
    )

    def fill_menu(self, menu: QMenu) -> None:
        """Put the actions of the diagram into `menu` (the Diagram menu of the Workbench)."""
        menu.addMenu(self.add_menu)
        for key in self.MENU:
            if key is None:
                menu.addSeparator()
            else:
                menu.addAction(self.actions_[key])

    def _make_toolbar(self) -> None:
        tools = QToolBar(S.BLK_TOOLBAR)
        tools.setObjectName("block_toolbar")
        tools.setMovable(False)
        tools.setFloatable(False)
        tools.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        # Undo, Redo and Check are in the toolbar of the Workbench above the tabs, where they act
        # on the diagram while the System tab shows: not twice on one screen (POL-01)
        for key in ("add_flight", "add_egse", "add_gse"):
            tools.addAction(self.actions_[key])
        tools.addAction(self.actions_["add_facility"])
        tools.addAction(self.actions_["add_subsystem"])
        tools.addSeparator()
        tools.addAction(self.actions_["link"])
        tools.addWidget(self.link_type)
        tools.addAction(self.actions_["delete"])
        tools.addSeparator()
        tools.addAction(self.actions_["fit"])
        tools.addAction(self.actions_["export"])
        tools.addSeparator()
        show = QLabel(S.BLK_SHOW)
        show.setBuddy(self.show_model)
        tools.addWidget(show)
        tools.addWidget(self.show_model)
        tools.addAction(self.actions_["open_harness"])
        tools.addAction(self.actions_["new_harness"])
        self.actions_["fit"].setIconText(S.BLK_FIT_ICON_TEXT)
        self.actions_["export"].setIconText(S.BLK_EXPORT_ICON_TEXT)
        export_button = tools.widgetForAction(self.actions_["export"])
        if isinstance(export_button, QToolButton):  # the whole picture, or one subsystem
            export_menu = QMenu(export_button)
            export_menu.addAction(self.actions_["export"])
            export_menu.addAction(self.actions_["export_subsystem"])
            export_menu.addAction(self.actions_["export_list"])
            export_menu.addAction(self.actions_["copy_picture"])
            export_button.setMenu(export_menu)
            export_button.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        self.toolbar = tools

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self.fit_toolbar()

    def fit_toolbar(self) -> None:
        """Texts beside the icons when they fit the tab; else first the buttons with a
        well-known icon (Undo, Redo, Delete, Fit, Export) show their icon only, then all of them
        (the tooltips and the menus keep the texts): no button goes into the extension menu."""
        bar = self.toolbar
        bar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        for act in bar.actions():  # wider again: the texts come back
            button = bar.widgetForAction(act)
            if isinstance(button, QToolButton):
                button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        for box in (self.link_type, self.show_model):
            box.setMinimumWidth(0)
            box.setMaximumWidth(QWIDGETSIZE_MAX)
        if (layout := bar.layout()) is not None:
            layout.invalidate()
        if bar.sizeHint().width() <= self.width():
            return
        for key in ICON_ONLY_FIRST:
            button = bar.widgetForAction(self.actions_[key])
            if isinstance(button, QToolButton):
                button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        layout = bar.layout()
        if layout is not None:
            layout.invalidate()
        if bar.sizeHint().width() > self.width():
            bar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        if layout is not None:
            layout.invalidate()
        if bar.sizeHint().width() > self.width():  # then the two choices get shorter (New
            for box in (self.link_type, self.show_model):  # harness went into the extension
                narrow = box.fontMetrics().averageCharWidth() * COMBO_CHARS  # menu: VIS-05)
                box.setFixedWidth(narrow + current_theme().space(32))

    # ---- the types of the project ----------------------------------------------------------
    def first_type(self) -> str:
        """The block type that a double-click adds: a flight unit, or the first type offered."""
        offered = [t.key for t in self.types.offered_block_types()]
        return "flight" if "flight" in offered or not offered else offered[0]

    def fill_show_model(self) -> None:
        """Show: the plan, all models, then each model of the project and of the diagram."""
        now = self.show_model.currentData() if self.show_model.count() else None
        self.show_model.clear()
        self.show_model.addItem(S.BLK_SHOW_PLAN, None)
        self.show_model.addItem(S.BLK_SHOW_ALL, ALL)
        used = [m for b in self.diagram.blocks for m in b.models]
        for m in self.types.offered_models(used):
            self.show_model.addItem(m, m)
        self.show_model.setCurrentIndex(max(0, self.show_model.findData(now)))

    def fill_link_types(self) -> None:
        """The type of a new link: the interface types of the project (the one chosen stays
        when it is still there)."""
        now = self.link_type.currentData() if self.link_type.count() else "data"
        self.link_type.clear()
        for t in self.types.offered_interface_types():
            self.link_type.addItem(type_text(t), t.key)
        index = self.link_type.findData(now)
        self.link_type.setCurrentIndex(index if index >= 0 else 0)

    def refresh_types(self) -> None:
        """The choices that follow the types of the project: an Add entry for each type that is
        not shipped, the shipped ones that are hidden go, the type of a new link, Show."""
        shipped = [t.key for t in self.types.block_types if t.shipped]
        for t in self.types.block_types:
            act = self.actions_.get(f"add_{t.key}")
            if t.shipped and act is not None:
                act.setVisible(not t.hidden)
                act.setIcon(type_icon(self.types, t))
        for act in self.type_actions:
            self.add_menu.removeAction(act)
            act.deleteLater()
        self.type_actions = []
        for t in self.types.offered_block_types():
            if t.key in shipped:
                continue
            act = QAction(S.BLK_ADD_TYPE.format(type=t.name), self)
            act.setObjectName(f"block_action_add_type_{t.key}")
            act.setIcon(type_icon(self.types, t))
            act.triggered.connect(lambda _c=False, k=t.key: self.add_block(k))
            self.type_actions.append(act)
        if self.type_actions:
            self.add_menu.insertActions(self.actions_["add_subsystem"], self.type_actions)
        visible = [self.actions_[f"add_{k}"] for k in shipped if f"add_{k}" in self.actions_]
        self.canvas.ground_actions = [
            *(a for a in visible if a.isVisible()),
            *self.type_actions,
            self.actions_["paste"],
            self.actions_["insert_subsystem"],
            self.actions_["right_angle"],
        ]
        self.fill_link_types()
        self.fill_show_model()

    def types_dir(self) -> Path:
        """The config folder of the project, where config/types.json is."""
        return self.config_folder() or (self.folder / "config")

    def show_types(self) -> QDialog | None:
        """Types…: the types of the project (`hds.gui.types_dialog.TypesDialog`). The diagram
        is always saved, so a rename can change its file at once."""
        from hds.gui.types_dialog import TypesDialog

        if self.read_only:
            self.show_message(S.TYPES_READ_ONLY)
            return None
        if self.save_error is not None and not self.save():
            self.show_message(S.TYPES_SAVE_FIRST)
            return None
        dialog = TypesDialog(self.folder, self.types_dir(), self)
        dialog.changed.connect(self.types_changed)
        dialog.changed.connect(self.types_written.emit)
        dialog.show()
        self.types_dialog = dialog
        return dialog

    def types_changed(self) -> None:
        """The types of the project changed (and maybe the diagram file): read both again. The
        undo steps go: they hold the names of before."""
        try:
            self.types = project_types(self.types_dir())
            diagram = (
                load_blocks(self.path, self.types)
                if self.path.is_file()
                else replace(self.diagram, types=self.types)
            )
        except (OSError, BlocksError) as exc:
            self.show_message(S.BLK_UNREADABLE.format(error=exc))
            return
        self.refresh_types()
        if self.model() is not None:
            self.read_harnesses(force=True)
        self._reset(block_edit.placed(diagram))

    # ---- the file --------------------------------------------------------------------------
    def _take_lock(self) -> None:
        lock = FileLock(self.path)
        holder = lock.holder()
        if holder is not None:
            self.read_only = True
            self.holder = holder.describe()
            self.lock_label.setText(S.SYS_LOCKED.format(holder=self.holder))
            self.lock_row.setVisible(True)
            return
        if lock.acquire():
            self.lock = lock

    def edit_anyway(self) -> None:
        """Edit a diagram that another Workbench holds: the changes here are written (the last
        one written wins)."""
        if not self.read_only:
            return
        self.read_only = False
        self.lock_row.setVisible(False)
        self.show_message(S.SYS_EDITING_ANYWAY)
        self._update_head()

    def load(self) -> None:
        """Read the diagram of the folder (an empty one when there is none yet). Raises
        `BlocksError` and `OSError`. With harnesses in the folder, the lines show their status
        for all models (else the plan)."""
        self.types = project_types(self.types_dir())
        self.refresh_types()
        diagram = (
            load_blocks(self.path, self.types)
            if self.path.is_file()
            else Diagram(types=self.types, lines=NEW_LINES)  # a new diagram: right-angle lines
        )
        has_harnesses = any(self.folder.glob("*.yml"))
        self.show_model.setCurrentIndex(self.show_model.findData(ALL if has_harnesses else None))
        self._reset(block_edit.placed(diagram))
        self.canvas.fit()

    def _reset(self, diagram: Diagram) -> None:
        """Show `diagram` as read from the file: no undo steps (they hold another file)."""
        self._show(diagram, [])
        self.undo_stack.blockSignals(True)
        self.undo_stack.clear()
        self.undo_stack.blockSignals(False)
        self.actions_["undo"].setEnabled(False)
        self.actions_["redo"].setEnabled(False)
        self.stamp = file_stamp(self.path)
        self._update_head()

    def changed_on_disk(self) -> bool:
        """True when the file is not the one that the editor read or wrote last."""
        return file_stamp(self.path) != self.stamp

    def reload(self) -> bool:
        """Read the file again after another program (or Git) changed it. False: it cannot be
        read; the editor keeps what it shows and says why."""
        try:
            self.types = project_types(self.types_dir())
            diagram = load_blocks(self.path, self.types)
        except (OSError, BlocksError) as exc:
            self.stamp = file_stamp(self.path)  # ask once, not at each activation
            self.show_message(S.BLK_UNREADABLE.format(error=exc))
            return False
        self.refresh_types()
        self.read_harnesses(force=True)
        self._reset(block_edit.placed(diagram))
        self.show_message(S.SYS_RELOADED)
        return True

    def is_modified(self) -> bool:
        """True when the last change could not be written."""
        return self.save_error is not None

    def save(self) -> bool:
        """Write the diagram now (every change is written at once anyway)."""
        if self.read_only:
            return False
        try:
            written = atomic_write(self.path, dump_blocks(self.diagram), backup=not self._backed_up)
        except OSError as exc:
            self.save_error = disk_message(exc, self.path)
            self.show_message(S.BLK_SAVE_FAILED.format(error=self.save_error))
            self._update_head()
            return False
        self._backed_up = self._backed_up or written
        self.save_error = None
        self.stamp = file_stamp(self.path)
        self._update_head()
        return True

    def close_editor(self) -> None:
        """The System tab shows another folder or the Workbench closes: the lock goes."""
        if self.check_dialog is not None:
            self.check_dialog.close()
        if self.types_dialog is not None:
            self.types_dialog.close()
        self.undo_stack.blockSignals(True)
        if self.lock is not None:
            self.lock.release()
            self.lock = None

    # ---- showing ---------------------------------------------------------------------------
    def _show(self, diagram: Diagram, selected: list[str] | None) -> None:
        if diagram.types is not self.types:  # an undo step keeps the types of now
            diagram = replace(diagram, types=self.types)
        self.diagram = diagram
        errors = self._errors()
        self._compare(errors)
        self.canvas.show_diagram(diagram, selected, self.status, self.ports())
        self._selection()
        self._update_head()

    def head_text(self) -> str:
        """The state at the right of the head: saved, the problems, the status counts, the open
        harness and what Undo takes back."""
        problems = self.diagram.check()
        errors = sum(p.severity == "error" for p in problems)
        parts = []
        if self.read_only:
            parts.append(S.SYS_STATE_READ_ONLY)
        elif self.save_error is not None:
            parts.append(S.SYS_STATE_NOT_SAVED)
        else:
            parts.append(S.SYS_STATE_SAVED)
        parts.append(S.BLK_PROBLEMS.format(errors=errors, warnings=len(problems) - errors))
        if self.verification is not None:
            model = self.model()
            done, opened = self.verification.counts(model or None)
            parts.append(
                S.BLK_STATUS_COUNTS.format(
                    done=done, open=opened, problems=self.verification.problems(model or None)
                )
            )
            if self.tests_line:
                parts.append(self.tests_line)
            if self.open_harness:
                parts.append(S.BLK_OPEN_HARNESS.format(name=self.open_harness))
        return " · ".join(parts)

    def _update_head(self) -> None:
        with contextlib.suppress(RuntimeError):  # the head that Qt is taking down
            title = self.diagram.title or self.folder.resolve().name or str(self.folder)
            self.title.setText(S.SYS_TITLE.format(title=title, folder=self.folder))
            self.title.setToolTip(str(self.folder))
            self.counts.setText(self.head_text())
            tip = S.SYS_STATE_TIP.format(path=self.path)
            if self.undo_stack.canUndo():
                tip += "\n" + S.SYS_UNDO_TIP.format(what=self.undo_stack.undoText())
            self.counts.setToolTip(tip)
            undo, redo = self.actions_["undo"], self.actions_["redo"]
            undo.setToolTip(S.UNDO_TIP.format(what=self.undo_stack.undoText()).strip())
            redo.setToolTip(S.REDO_TIP.format(what=self.undo_stack.redoText()).strip())
            editing = not self.read_only
            for key in (
                "cut",
                "paste",
                "delete",
                "align_left",
                "align_top",
                "right_angle",
                "add_subsystem",
                "link",
                "types",
                *(f"add_{k}" for k in BLOCK_TYPES),
            ):
                self.actions_[key].setEnabled(editing)
            for act in self.type_actions:
                act.setEnabled(editing)
            self.canvas.editable = editing
            self.properties.setEnabled(editing)
            self.state_changed.emit()

    def _selection(self) -> None:
        ids = self.selected_interfaces()
        self.actions_["new_harness"].setEnabled(bool(ids))
        self.actions_["implement"].setEnabled(bool(ids))
        self.actions_["open_harness"].setEnabled(len(ids) == 1 and bool(self.harnesses_of(ids[0])))
        self.actions_["copies"].setEnabled(self.selected_block() is not None)
        self.actions_["add_port"].setEnabled(self.selected_block() is not None)
        self.actions_["straighten"].setEnabled(self._bent_link() is not None)
        self.properties.fill()

    def selected_block(self) -> str | None:
        """The block when exactly one block and nothing else is selected (None: else)."""
        keys = self.canvas.selected
        if len(keys) == 1 and kind_of(keys[0]) == "block":
            return name_of(keys[0])
        return None

    # ---- the status of the planned interfaces (R26) ----------------------------------------
    def model(self) -> str | None:
        """The Show choice: None for the plan, `ALL` ("") for every model, or a model."""
        data = self.show_model.currentData()
        return None if data is None else str(data)

    def _harness_key(self) -> tuple[tuple[str, int, int], ...]:
        out = []
        names = ("*.yml", "*.meta.yaml", "*.ods")  # the plans, for the written test results
        for path in [p for n in names for p in sorted(self.folder.glob(n))]:
            with contextlib.suppress(OSError):
                st = path.stat()
                out.append((path.name, st.st_mtime_ns, st.st_size))
        return tuple(out)

    def read_harnesses(self, force: bool = False) -> None:
        """Read the harnesses of the folder for the status (again only when a file changed, or
        with `force`)."""
        key = self._harness_key()
        if not force and key == self._views_key and self.views is not None:
            return
        self._views_key = key
        self.views, self.views_error, self.tests_line = [], None, ""
        if not any(name.endswith(".yml") for name, _, _ in key):
            return
        try:
            self.views = self._view_cache.load(self.folder)  # only the changed ones (R55)
        except (OSError, ValueError) as exc:
            self.views_error = str(exc)
            return
        self.tests_line = results_summary([self._plan_results(v) for _, v in self.views])

    def _plan_results(self, view: HarnessView) -> PlanResults:
        """The written results of the plan of `view` (R49), read again only when the harness or
        its plan changed (time or size, as `_harness_key`), not for each saved harness (R55)."""
        path = plan_path(self.folder, view.name)
        try:
            st = path.stat()
            stamp: tuple[int, int] | None = (st.st_mtime_ns, st.st_size)
        except OSError:
            stamp = None
        hit = self._results.get(view.name)
        if hit is not None and hit[0] is view and hit[1] == stamp:
            return hit[2]
        result = plan_results(view, self.folder)
        self._results[view.name] = (view, stamp, result)
        return result

    def harnesses_on_disk_changed(self) -> bool:
        return self._harness_key() != self._views_key

    def _compare(self, errors: int) -> None:
        """Compare the harnesses with the diagram for the Show choice (nothing for the plan,
        or while the diagram has errors)."""
        self.verification, self.status = None, None
        model = self.model()
        if model is None or errors:
            return
        if self.views is None:
            self.read_harnesses()
        if self.views_error is not None:
            return
        self.verification = verify(self.diagram, self.views or [])
        self.status = link_status(self.verification, model or None, self.open_harness)

    def harness_verification(self) -> Verification | None:
        """The harnesses of the folder against the diagram, also while Show is the plan (to
        open the harness of a link); None while the diagram has errors."""
        if self.verification is not None:
            return self.verification
        if self._errors():
            return None
        if self.views is None:
            self.read_harnesses()
        if self.views_error is not None:
            return None
        return verify(self.diagram, self.views or [])

    def refresh_status(self, reread: bool = False) -> None:
        """Show the status for the Show choice (read the harnesses again with `reread`)."""
        if self.model() is not None or reread:
            self.read_harnesses(force=reread)
            if self.views_error is not None:
                self.show_message(S.BLK_STATUS_UNREADABLE.format(error=self.views_error))
        self._show(self.diagram, None)

    def set_open_harness(self, name: str | None) -> None:
        """The file name of the harness open in the Workbench (its lines get a halo)."""
        if name != self.open_harness:
            self.open_harness = name
            if self.model() is not None:
                self._show(self.diagram, None)

    def harnesses_changed(self) -> None:
        """A harness of the folder was saved: read the harnesses again."""
        self.read_harnesses()
        self._show(self.diagram, None)

    def state_text(self, iid: str, ends: bool = False) -> str:
        """The state of an interface in one line, for the model shown ("" without status);
        with `ends`, the box connectors at both ends of each built model (roadmap R30)."""
        v = self.verification
        p = None if v is None else v.planned_of(iid)
        if p is None:
            return ""
        model = self.model() or None
        parts = []
        for st in p.shown(model):
            what = {
                DONE: ", ".join(short(h) for h in st.harnesses),
                OPEN: S.BLK_STATUS_OPEN,
            }.get(st.state, S.BLK_STATUS_PROBLEM)
            where = st.ends_text(p.interface) if ends and st.state == DONE else ""
            if where:
                what = S.BLK_STATUS_ENDS.format(what=what, ends=where)
            name = S.BLK_STATUS_ANY if st.model == ANY else st.model
            parts.append(S.BLK_STATUS_LINE.format(model=name, what=what))
        return "; ".join(parts) or S.BLK_STATUS_NOT_NEEDED

    def status_text(self, iid: str) -> str:
        """The state of an interface per model and its problems, for the Properties."""
        if self.model() is None:
            return S.BLK_STATUS_OFF
        if self.verification is None:
            if self.views_error is not None:
                return S.BLK_STATUS_UNREADABLE.format(error=self.views_error)
            return S.BLK_STATUS_ERRORS
        if not self.verification.harnesses:
            return S.BLK_STATUS_NONE
        p = self.verification.planned_of(iid)
        if p is None:
            return ""
        lines = self.state_text(iid, ends=True).split("; ")
        lines += [f.message for f in self.verification.findings if f.target == iid]
        return "\n".join(x for x in lines if x)

    def selected_interfaces(self) -> list[str]:
        return [name_of(k) for k in self.canvas.selected if kind_of(k) == "interface"]

    def library(self) -> Library | None:
        """The connector library of the project (None: none known)."""
        if self._lib is False:
            self._lib = project_library(self.folder, self.config_folder())
        return self._lib if isinstance(self._lib, Library) else None

    # ---- the harnesses of the links ----------------------------------------------------------
    def harnesses_of(self, iid: str) -> list[str]:
        """The harness files of the folder that build the interface `iid` for the model shown
        (every model while Show is the plan)."""
        v = self.harness_verification()
        planned = None if v is None else v.planned_of(iid)
        if planned is None:
            return []
        names: list[str] = []
        for st in planned.shown(self.model() or None):
            if st.state != OPEN:
                names += [h for h in st.harnesses if h not in names]
        return names

    def is_open(self, iid: str) -> bool:
        """True when the interface `iid` has no harness yet for the model shown."""
        v = self.harness_verification()
        planned = None if v is None else v.planned_of(iid)
        if planned is None:
            return True
        shown = planned.shown(self.model() or None)
        return not any(st.state == DONE for st in shown) and not self.harnesses_of(iid)

    def activate(self, key: str) -> None:
        """A double-click on `key`: a link opens its harness, or starts it when it has none; a
        block or a frame puts the cursor in its Name."""
        if kind_of(key) != "interface":
            self.properties.focus_name()
            return
        iid = name_of(key)
        names = self.harnesses_of(iid)
        if names:
            self.open_harness_of(iid, names)
        else:
            self.new_harness([iid])

    def link_between(
        self, a: str, b: str, from_port: str | None = None, to_port: str | None = None
    ) -> list[str]:
        """The planned links of the blocks `a` and `b` (selected; those that the ports serve
        first), and their harness as a double-click when there is one link: it opens, or it
        starts with the dragged ports as its end connectors. Adds no link."""
        ids = [
            i.id for i in self.diagram.interfaces if {i.from_block, i.to_block} == {a, b} and a != b
        ]
        if not ids:
            self.show_message(S.SYS_NO_LINK.format(a=a, b=b))
            return []
        served = self._served(a, b, from_port, to_port)
        if served & set(ids):
            ids = [i for i in ids if i in served]
        self.canvas.select([item_key("interface", i) for i in ids])
        if len(ids) == 1:
            self._pinned = {block: c for block, c in ((a, from_port), (b, to_port)) if c}
            try:
                self.activate(item_key("interface", ids[0]))
            finally:
                self._pinned = {}
        else:
            self.show_message(S.SYS_SEVERAL_LINKS.format(a=a, b=b, ids=", ".join(ids)))
        return ids

    def _served(self, a: str, b: str, from_port: str | None, to_port: str | None) -> set[str]:
        """The planned links between `a` and `b` that the ports `from_port` and `to_port`
        serve."""
        served: set[str] = set()
        for block, connector in ((a, from_port), (b, to_port)):
            port = port_of(self.canvas.ports, block, connector) if connector else None
            if port is not None:
                served |= set(port.links)
        between = {
            i.id for i in self.diagram.interfaces if {i.from_block, i.to_block} == {a, b} and a != b
        }
        return served & between

    def open_selected(self) -> bool:
        ids = self.selected_interfaces()
        if len(ids) != 1:
            return False
        names = self.harnesses_of(ids[0])
        return bool(names) and self.open_harness_of(ids[0], names)

    def choose_harness(self, iid: str, names: list[str]) -> str | None:
        """Which of the harnesses `names` of the interface `iid` to open (a menu)."""
        menu = QMenu(self)
        menu.setObjectName("system_choose_harness")
        for n in names:
            menu.addAction(short(n)).setData(n)
        chosen = menu.exec(self.canvas.mapToGlobal(QPoint(self.canvas.width() // 2, 40)))
        return None if chosen is None else str(chosen.data())

    def open_harness_of(self, iid: str, names: list[str]) -> bool:
        name = names[0] if len(names) == 1 else self.choose_harness(iid, names)
        if name is None:
            return False
        self.open_harness_requested.emit(self.folder / name)
        return True

    def kind_choices(self, ids: list[str]) -> list[str]:
        """The harness kinds for a new harness of the interfaces `ids` (`harness_kinds`)."""
        return harness_kinds(self.diagram, self.types, ids)

    def ask_new_harness(
        self, ids: list[str], kinds: list[str], ends: list[EndChoice]
    ) -> tuple[str | None, list[EndChoice]] | None:
        """Ask for the kind and the end connectors of a new harness (None: cancelled)."""
        dialog = LinkHarnessDialog(ids, kinds, self.model() or None, ends, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return None
        return dialog.kind(), dialog.ends()

    def new_harness(
        self,
        ids: list[str] | None = None,
        kind: str | None = None,
        ends: list[EndChoice] | None = None,
        ask: bool = True,
    ) -> object | None:
        """A new harness for the interfaces `ids` (default: the selected ones), with only its end
        connectors (the ports that a drag chose, else those of `default_ends`): sent to the
        Workbench (`new_harness_requested`). With `ask`, the person chooses the kind and the
        connectors first. Returns the new `HarnessDoc` (None: none)."""
        ids = ids if ids is not None else self.selected_interfaces()
        if not ids:
            self.show_message(S.BLK_SELECT_LINKS)
            return None
        library = self.library()
        try:
            if ends is None:
                ends = [
                    replace(e, connectors=(self._pinned[e.block],))
                    if e.block in self._pinned
                    and any(c == self._pinned[e.block] for c, _i in e.options)
                    else e
                    for e in default_ends(self.diagram, ids, library)
                ]
            if ask:
                answer = self.ask_new_harness(ids, self.kind_choices(ids), ends)
                if answer is None:
                    return None
                kind, ends = answer
            doc = new_harness(self.diagram, ids, kind, ends, library)
        except NewHarnessError as exc:
            self.show_message(S.BLK_NEW_FAILED.format(error=exc))
            return None
        self.new_harness_requested.emit(doc, self.folder)
        return doc

    def implement(self, ids: list[str] | None = None) -> list[str]:
        """Ask the Workbench to add the interfaces `ids` (default: the selected ones) to
        `harness.implements` of its open harness."""
        ids = ids if ids is not None else self.selected_interfaces()
        if not ids:
            self.show_message(S.BLK_SELECT_LINKS)
            return []
        self.implement_requested.emit(list(ids))
        return list(ids)

    def select_interfaces(self, ids: list[str]) -> None:
        """Select the interfaces `ids` (those that the diagram has) and show them."""
        keys = [item_key("interface", i) for i in ids if self.diagram.interface(i) is not None]
        self.canvas.select(keys)
        items = [it for k in keys for it in self.canvas.items_of(k)]
        if items:
            rect = items[0].sceneBoundingRect()
            for it in items[1:]:
                rect = rect.united(it.sceneBoundingRect())
            self.canvas.ensureVisible(rect)

    # ---- Find (Edit > Find on the System tab, roadmap R44) -----------------------------------
    def find_text(self, text: str) -> list[Found]:
        """The blocks, subsystems and links that hold `text`, with the harnesses of the folder
        that build each link (all models; none while the diagram has errors)."""
        v = self.harness_verification()
        built = {} if v is None else {p.interface.id: p.harnesses for p in v.planned}
        return find_in_diagram(self.diagram, text, built)

    def show_keys(self, keys: list[str]) -> list[str]:
        """Select the items `keys` that the diagram has, show them in the Properties and scroll
        them into view when they are out of view (the zoom stays). Returns the keys shown."""
        keys = [k for k in keys if self.canvas.has(k)]
        if keys:
            self.canvas.select(keys)
            self.canvas.reveal(keys)
        return keys

    def _stack_changed(self) -> None:
        """An edit, an undo or a redo: written at once (no Save, nothing to lose)."""
        # the undo stack also sends its signals while Qt takes the tab down (its children are
        # gone by then): nothing to write any more
        with contextlib.suppress(RuntimeError):
            if not self.read_only:
                self.save()
            self._update_head()

    def show_message(self, text: str) -> None:
        self.last_message = text
        self.message.emit(text)

    def warn_files(self, text: str) -> None:
        """Files of the project or the library were left as they are by an undo or a redo
        (they changed since the step): the status bar and a message box say which, so that
        nobody takes the undo for complete (HF2-01, HF2-22)."""
        self.show_message(text)
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle(S.FILES_LEFT_TITLE)
        box.setText(text)
        box.addButton(QMessageBox.StandardButton.Ok)
        name_controls(box)
        box.exec()

    def library_devices(self) -> list[str]:
        """The device names of the connector library of the project (empty: none known)."""
        if self._library is None:
            self._library = []
            from hds.config import ConfigError, library_folder
            from hds.library import LibraryError, devices, load_library

            config = self.config_folder() or (self.folder / "config")
            try:
                lib = library_folder(config) if config.is_dir() else None
                if lib is not None and lib.is_dir():
                    self._library = [d.name for d in devices(load_library(lib))]
            except (ConfigError, LibraryError, OSError):
                self._library = []
        return self._library

    def known_requirements(self) -> tuple[str, ...] | None:
        """The known requirement IDs of the project (`config/requirements.csv`); None when there
        is none or it cannot be read (the IDs of the diagram are then not checked)."""
        from hds.reqs import RequirementsError, load_requirements

        config = self.config_folder() or (self.folder / "config")
        try:
            known = load_requirements(config if config.is_dir() else None)
        except RequirementsError:
            return None
        return None if known is None else known.ids

    # ---- edits -----------------------------------------------------------------------------
    def apply(
        self,
        edit: Callable[[Diagram], Diagram],
        text: str,
        select: list[str] | None = None,
        files: project_rename.Plan | None = None,
    ) -> bool:
        """Make the change `edit` one undo step (written at once). A change that the model
        refuses changes nothing; the status bar tells why. Read-only: nothing changes."""
        if self.read_only:
            self.show_message(S.SYS_READ_ONLY.format(holder=self.holder or "-"))
            self.properties.fill()
            return False
        try:
            after = edit(self.diagram)
        except (BlocksError, ValueError) as exc:
            self.show_message(S.BLK_REFUSED.format(error=exc))
            self.properties.fill()
            return False
        if after == self.diagram:
            if select is not None:
                self.canvas.select(select)
            return False
        step = _Step(self, self.diagram, after, text, files)
        step.selected = select
        self.undo_stack.push(step)
        return True

    def rename(self, old: str, new: str, select: list[str] | None = None) -> bool:
        """Rename a block or a subsystem in one undo step. When sidecars of the folder name it
        (`mates_device`), the person sees the list first and chooses: *Change them too* writes
        them with the step (Undo writes them back), *Only here* leaves them (R43)."""
        text = S.BLK_UNDO_EDIT.format(name=old)

        def edit(d: Diagram) -> Diagram:
            return self.pinned(d, [old]).rename(old, new)

        try:
            self.diagram.rename(old, new)
            plan = project_rename.plan_device(self.folder, old, new)
        except (BlocksError, ValueError):  # the diagram says why
            return self.apply(edit, text, select)
        files: project_rename.Plan | None = None
        if not self.read_only and not plan.empty:
            if self._carrying:
                return False  # the question is open (the name field lost the focus to it)
            self._carrying = True
            try:
                carry = self.ask_carry(plan, old, new)
            finally:
                self._carrying = False
            if carry:
                files = plan
            else:
                self.show_message(S.CARRY_KEPT.format(files=files_text(plan.files), old=old))
        return self.apply(edit, text, select, files=files)

    def pinned(self, diagram: Diagram, blocks: Sequence[str]) -> Diagram:
        """`diagram` with `library: <device>` written into each block of `blocks` that has no
        `library` but a device of its name in the library (`device_of`), so that a rename or a
        copy keeps the ports of the block (HF2-09)."""
        lib = self.library()
        out = diagram
        for name in blocks:
            b = out.block(name)
            if b is None or b.library:
                continue
            device = device_of(out, name, lib)
            if device is not None:
                out = out.update_block(replace(b, library=device.name))
        return out

    def rename_interface(self, old: Interface, new: Interface, select: list[str]) -> bool:
        """Change a link (Properties). When its name changes and harnesses tied to it give the
        old name as the `interface:` of their connectors, the person sees the list first and
        chooses: *Change them too* writes them with the step (Undo writes them back), *Only
        here* leaves them (HF2-10). The library devices are not changed: they are shared."""
        text = S.BLK_UNDO_EDIT.format(name=old.id)
        files: project_rename.Plan | None = None
        if not self.read_only and old.name and new.name and old.name != new.name:
            plan, shared = self.interface_plan(old, new.name)
            if shared:
                self.show_message(S.CARRY_IF_SHARED.format(files=files_text(shared), old=old.name))
            if not plan.empty:
                if self._carrying:
                    return False
                self._carrying = True
                try:
                    carry = self.ask_carry(plan, old.name, new.name, S.CARRY_WHY_INTERFACE)
                finally:
                    self._carrying = False
                if carry:
                    files = plan
                else:
                    self.show_message(
                        S.CARRY_KEPT.format(files=files_text(plan.files), old=old.name)
                    )
        return self.apply(lambda d: d.update_interface(new), text, select, files=files)

    def interface_plan(self, iface: Interface, new: str) -> tuple[project_rename.Plan, list[str]]:
        """The sidecars of the harnesses tied to `iface` (explicitly or by name) whose
        connectors at its two blocks give its old name (`project_rename.plan_interface`), and
        the harnesses left out because they are tied to another interface of the same name too
        (a rename of one of them cannot tell which connector is which)."""
        empty = project_rename.Plan()
        if not iface.name:
            return empty, []
        self.read_harnesses()
        views = self.views or []
        try:
            covers = verify(self.diagram, views).covers if views else {}
        except (BlocksError, ValueError):
            return empty, []
        twins = {
            i.id
            for i in self.diagram.interfaces
            if i.id != iface.id and same_name(i.name, iface.name)
        }
        tied = [h for h, ids in covers.items() if iface.id in ids]
        shared = [h for h in tied if twins & set(covers[h])]
        mine = [h.removesuffix(".yml") for h in tied if h not in shared]
        ends = (iface.from_block, iface.to_block)
        try:
            plan = project_rename.plan_interface(
                self.folder, mine, iface.name, new, ends, same_name
            )
        except ValueError:
            plan = empty
        return plan, shared

    def ask_carry(
        self, plan: project_rename.Plan, old: str, new: str, why: str = S.CARRY_WHY_BLOCK
    ) -> bool:
        """True when the person changes the sidecars that name `old` too."""
        return ask_carry(self, plan, old, new, why)

    def carry_files(
        self, plan: project_rename.Plan, again: bool = False, back: bool = False
    ) -> None:
        """Write the sidecars of a rename (`again`: after an Undo; `back`: the Undo itself).
        A file that changed since is left as it is; the status bar says so."""
        try:
            if back:
                done, left = project_rename.undo(plan)
            elif again:
                done, left = project_rename.redo(plan)
            else:
                done, left = project_rename.apply(plan), []
        except OSError as exc:
            self.show_message(
                S.CARRY_FAILED.format(error=disk_message(exc, Path(exc.filename or self.folder)))
            )
            return
        names = [p.name for p in done]
        changes = [c.reverse() if back else c for c in plan.changes if c.path in done]
        if names:
            old = plan.changes[0].old
            self.show_message(
                S.CARRY_UNDONE.format(files=files_text(names), old=old)
                if back
                else S.CARRY_DONE.format(files=files_text(names))
            )
        if left:
            self.warn_files(S.CARRY_LEFT.format(files=files_text([p.name for p in left])))
        self.read_harnesses(force=True)
        if changes:
            self.sidecars_written.emit(changes)

    def _lines_wanted(self) -> str:
        return RIGHT_ANGLE if self.actions_["right_angle"].isChecked() else STRAIGHT

    def set_lines(self, style: str) -> bool:
        """Draw the links of the diagram `style` (`LINE_STYLES`): one undo step, written at
        once, as every change."""
        done = self.apply(lambda d: replace(d, lines=style), S.BLK_UNDO_LINES[style])
        self.show_lines(self.diagram.lines)
        return done

    def show_lines(self, style: str) -> None:
        """Tick Right-angle lines in the menus when the diagram draws them."""
        act = self.actions_.get("right_angle")
        if act is None:  # (the Properties fill before the actions are made)
            return
        act.blockSignals(True)
        act.setChecked(style == RIGHT_ANGLE)
        act.blockSignals(False)

    def view_centre(self) -> tuple[float, float]:
        c = self.canvas.mapToScene(self.canvas.viewport().rect().center())
        return c.x(), c.y()

    def add_block(self, kind: str, at: tuple[float, float] | None = None) -> str | None:
        where = at if at is not None else self.view_centre()
        if at is None:  # side by side when the button is pressed again
            taken = [b.box.centre for b in self.diagram.blocks if b.box is not None]
            x, y = block_edit.snap(where[0]), block_edit.snap(where[1])
            step = 4 * block_edit.GRID
            while any(abs(cx - x) < step / 2 and abs(cy - y) < step / 2 for cx, cy in taken):
                x, y = x + step, y + step
            where = (x, y)
        made: list[str] = []

        def edit(d: Diagram) -> Diagram:
            out, name = block_edit.add_block(d, kind, where)
            made.append(name)
            return out

        name = self.diagram.free_name(self.types.block_type(kind).new_name)
        if self.apply(edit, S.BLK_UNDO_ADD.format(name=name), [item_key("block", name)]):
            self.properties.focus_name()
            return made[0]
        return None

    def add_subsystem(self) -> str | None:
        around = [name_of(k) for k in self.canvas.selected if kind_of(k) != "interface"]
        name = self.diagram.free_name(block_edit.NEW_SUBSYSTEM)
        at = self.view_centre()
        if self.apply(
            lambda d: block_edit.add_subsystem(d, at, around)[0],
            S.BLK_UNDO_ADD.format(name=name),
            [item_key("subsystem", name)],
        ):
            self.properties.focus_name()
            return name
        return None

    def link(self, a: str, b: str, kind: str | None = None) -> str | None:
        """Add an interface from block `a` to block `b`, of the type of the toolbar."""
        kind = kind or str(self.link_type.currentData())
        iid = self.diagram.next_interface_id()
        if not self.apply(
            lambda d: d.add_interface(a, b, None, kind)[0],
            S.BLK_UNDO_LINK.format(id=iid),
            [item_key("interface", iid)],
        ):
            return None
        self.show_message(S.BLK_LINKED.format(id=iid, a=a, b=b))
        self.properties.focus_name()
        return iid

    def link_to_ground(
        self, source: str, port: str | None, x: float, y: float, kind: str | None = None
    ) -> str | None:
        """A link dragged from block `source` (from its port `port`, None: none) and let go on
        empty ground at (x, y) (roadmap R37, 5.3 REQ-GUI-28): a new plain block there, of the
        type of a double-click, and the link to it, of the type of the toolbar and named after
        the interface of the port. One undo step; the new block is selected with the cursor in
        its Name, and the status bar names both so that a stray block is seen at once. Returns
        the name of the new block (None: nothing added, as in a read-only diagram)."""
        pa = port_of(self.canvas.ports, source, port) if port else None
        name = pa.interface if pa else None
        link_type = kind or str(self.link_type.currentData())
        block_type = self.first_type()
        made: list[tuple[str, str]] = []

        def edit(d: Diagram) -> Diagram:
            out, block, iid = block_edit.add_linked_block(
                d, source, block_type, (x, y), name, link_type
            )
            made.append((block, iid))
            return out

        new = self.diagram.free_name(self.types.block_type(block_type).new_name)
        if not self.apply(
            edit,
            S.BLK_UNDO_ADD_LINKED.format(name=new, block=source),
            [item_key("block", new)],
        ):
            return None
        block, iid = made[-1]
        self.show_message(S.BLK_ADDED_LINKED.format(name=block, id=iid, block=source))
        self.properties.focus_name()
        return block

    def ask_copies(self, block: str) -> tuple[list[str], list[str]] | None:
        """Ask for the names of the copies of `block` and the links they get (None: cancelled)."""
        dialog = CopiesDialog(self.diagram, block, self)
        if dialog.exec() != QDialog.DialogCode.Accepted or not dialog.names():
            return None
        return dialog.names(), dialog.links()

    def add_copies(self, block: str | None = None) -> list[str]:
        """Add copies… (roadmap R38, 5.3 REQ-EDIT-03): redundant copies of `block` (default: the
        selected block) with the links the person keeps ticked (`hds.block_edit.add_copies`),
        one undo step, written at once. The copies are selected and the status bar names them.
        Returns their names (empty: nothing added)."""
        block = block or self.selected_block()
        if block is None or self.diagram.block(block) is None:
            self.show_message(S.BLK_COPIES_SELECT)
            return []
        if self.read_only:
            self.show_message(S.SYS_READ_ONLY.format(holder=self.holder or "-"))
            return []
        answer = self.ask_copies(block)
        if answer is None:
            return []
        names, links = answer
        made: list[tuple[list[str], list[str]]] = []

        def edit(d: Diagram) -> Diagram:
            out, new, ids = block_edit.add_copies(self.pinned(d, [block]), block, names, links)
            made.append((new, ids))
            return out

        if not self.apply(
            edit,
            S.BLK_UNDO_COPIES.format(block=block, names=", ".join(names)),
            [item_key("block", n) for n in names],
        ):
            return []
        new, ids = made[-1]
        self.show_message(S.BLK_COPIES_ADDED.format(names=", ".join(new), n=len(ids), block=block))
        return new

    def ask_subsystem_file(self) -> Path | None:
        """Ask for the block diagram file to insert a subsystem of (None: cancelled)."""
        name, _ = QFileDialog.getOpenFileName(
            self, S.BLK_INSERT_FILE_TITLE, str(self.folder.parent), S.BLK_INSERT_FILTER
        )
        return Path(name) if name else None

    def ask_insert(self, path: Path, source: Diagram) -> tuple[str, dict[str, str]] | None:
        """Ask which subsystem of `source` (the file `path`) to insert and the name of each of its
        items here (None: cancelled)."""
        library = self.library_devices() or None
        known = self.known_requirements()
        dialog = InsertSubsystemDialog(
            self.diagram, source, path, lambda d: d.check(library, known), self
        )
        if dialog.exec() != QDialog.DialogCode.Accepted or dialog.subsystem() is None:
            return None
        return str(dialog.subsystem()), dialog.renames()

    def insert_subsystem(self, path: str | Path | None = None) -> list[str]:
        """Insert subsystem… (roadmap R39, 5.3 REQ-LIB-05): a subsystem of the block diagram file
        `path` (None: ask), with its frames, blocks and the links between them, renamed where
        this diagram has the name (`hds.block_edit.insert_subsystem`). The file is only read; its
        requirement IDs are not copied. One undo step, written at once; the new items are
        selected. Returns their names (empty: nothing inserted)."""
        if self.read_only:
            self.show_message(S.SYS_READ_ONLY.format(holder=self.holder or "-"))
            return []
        chosen = Path(path) if path is not None else self.ask_subsystem_file()
        if chosen is None:
            return []
        try:
            source = load_blocks(chosen, self.diagram.types)
        except (BlocksError, OSError) as exc:
            self.show_message(S.BLK_INSERT_UNREADABLE.format(error=exc))
            return []
        if not source.subsystems:
            self.show_message(S.BLK_INSERT_NO_SUBSYSTEM.format(path=chosen))
            return []
        answer = self.ask_insert(chosen, source)
        if answer is None:
            return []
        subsystem, renames = answer
        try:
            ins = block_edit.insertion(self.diagram, source, subsystem)
            ins = block_edit.pin_devices(ins, self.library_devices())
            probe = block_edit.insert_subsystem(self.diagram, ins, renames)
        except BlocksError as exc:
            self.show_message(S.BLK_REFUSED.format(error=exc))
            return []
        after, names, ids = probe
        keys = [
            item_key("subsystem" if after.subsystem(n) is not None else "block", n) for n in names
        ]
        if not self.apply(lambda _d: after, S.BLK_UNDO_INSERT.format(subsystem=subsystem), keys):
            return []
        blocks = sum(after.block(n) is not None for n in names)
        self.show_message(
            S.BLK_INSERTED.format(subsystem=subsystem, path=chosen, blocks=blocks, links=len(ids))
        )
        return names

    def ports(self) -> dict[str, tuple[Port, ...]]:
        """The ports of the blocks: the connectors of their library devices and of the built
        harnesses (for the Show choice), `hds.block_ports`."""
        model = self.model()
        return block_ports(self.diagram, self.library(), self.verification, model or None)

    # ---- the ports of a block: connectors of its device in the library -----------------------
    def library_changed(self) -> None:
        """A device file of the library changed: read the library again for the ports."""
        self._lib = False
        self._library = None

    def library_dir(self) -> Path | None:
        """The connector library folder that `config/library.json` names (None: none). The
        folder need not exist yet."""
        from hds.config import ConfigError, library_folder

        config = self.config_folder() or (self.folder / "config")
        try:
            return library_folder(config) if config.is_dir() else None
        except ConfigError:
            return None

    def ask_make_library(self, folder: Path) -> bool:
        """True when the person makes the connector library of the project in `folder`."""
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle(S.BLK_PORT_LIBRARY_TITLE)
        box.setText(S.BLK_PORT_LIBRARY_TEXT.format(folder=folder))
        go = box.addButton(S.BLK_PORT_LIBRARY_GO, QMessageBox.ButtonRole.AcceptRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(go)
        name_controls(box)
        box.exec()
        return box.clickedButton() is go

    def ensure_library(self) -> Path | None:
        """The library folder; when the project has none, the person may make `library/` in
        the project folder (`config/library.json` then names it). None: no library."""
        known = self.library_dir()
        if known is not None:
            return known
        config = self.config_folder() or (self.folder / "config")
        if not self.ask_make_library(self.folder / "library"):
            self.show_message(S.BLK_PORT_NO_LIBRARY)
            return None
        try:
            rel = os.path.relpath(self.folder / "library", config)
            return make_library(config, Path(rel).as_posix())
        except (LibraryError, OSError, ValueError) as exc:
            self.show_message(S.BLK_REFUSED.format(error=exc))
            return None

    def device_for(self, block: str) -> tuple[str, bool]:
        """The library device of `block` and True when it exists: its device (`library`, else
        a device of its name), else the name it gets (`library`, else from its name)."""
        device = device_of(self.diagram, block, self.library())
        if device is not None:
            return device.name, True
        b = self.diagram.block(block)
        if b is not None and b.library:
            return b.library, False
        return device_name(block), False

    def sharing(self, block: str, device: str) -> list[str]:
        """The other blocks with the same library device (copies of one unit)."""
        lib = self.library()
        out = []
        for b in self.diagram.blocks:
            if b.name == block:
                continue
            d = device_of(self.diagram, b.name, lib)
            if (d.name if d else b.library) == device:
                out.append(b.name)
        return out

    def port_choices(self, block: str, now: str | None = None) -> list[str]:
        """The interface names to choose for a port of `block`: the names of its links (and
        the interface of the port now)."""
        names = [i.name for i in self.diagram.interfaces_of(block) if i.name]
        return list(dict.fromkeys([*([now] if now else []), *names]))

    def _port_change(
        self,
        text: str,
        device: str,
        write: Callable[[Path], object],
        block: str,
        plan: project_rename.Plan | None = None,
    ) -> object | None:
        """Run `write(library folder)` on the device files as one undo step; a block without a
        `library` device gets it, also when the device has the name of the block (a rename or
        a copy then keeps the ports, HF2-09). `plan`: the sidecars that follow (a port rename).
        None: nothing changed (the status bar tells why)."""
        if self.read_only:
            self.show_message(S.SYS_READ_ONLY.format(holder=self.holder or "-"))
            return None
        folder = self.ensure_library()
        if folder is None:
            return None
        before = snapshot(folder, device)
        try:
            out = write(folder)
        except (LibraryError, OSError) as exc:
            restore(before)
            self.show_message(S.BLK_REFUSED.format(error=exc))
            return None
        after_files = snapshot(folder, device)
        after = self.diagram
        b = self.diagram.block(block)
        if b is not None and not b.library:
            after = after.update_block(replace(b, library=device))
        step = _PortStep(self, self.diagram, after, text, (before, after_files), plan)
        step.selected = [item_key("block", block)]
        self.undo_stack.push(step)
        return out

    def add_port(
        self, block: str | None = None, name: str | None = None, interface: str | None = None
    ) -> str | None:
        """Add port…: a new connector of the device of `block` (default: the selected block),
        named `name` with the interface `interface`; without both the window asks. The device
        (and the library) is made when there is none. Returns the port name."""
        block = block or self.selected_block()
        if block is None or self.diagram.block(block) is None:
            self.show_message(S.BLK_PORT_SELECT_BLOCK)
            return None
        device, exists = self.device_for(block)
        try:
            check_name(device)
        except LibraryError as exc:
            self.show_message(S.BLK_REFUSED.format(error=exc))
            return None
        taken = tuple(p.connector for p in self.canvas.ports.get(block, ()) if p.device)
        if name is None and interface is None:
            free = 1
            while f"J{free}" in taken:
                free += 1
            dialog = PortDialog(
                block,
                device,
                f"J{free}",
                self._open_interface(block),
                self.port_choices(block),
                self.sharing(block, device),
                taken=taken,
                parent=self,
            )
            if dialog.exec() != QDialog.DialogCode.Accepted:
                return None
            name, interface = dialog.values()
        made = self._port_change(
            S.BLK_UNDO_PORT_ADD.format(block=block, port=name or ""),
            device,
            lambda folder: add_device_port(folder, device, name, interface),
            block,
        )
        if made is None:
            return None
        where = "" if exists else " " + S.BLK_PORT_NEW_DEVICE.format(device=device)
        self.show_message(S.BLK_PORT_ADDED.format(port=made, block=block, device=device) + where)
        return str(made)

    def _open_interface(self, block: str) -> str | None:
        """The name of the first link of `block` that no port serves yet (a new port's best
        guess; the person changes it)."""
        served = {iid for p in self.canvas.ports.get(block, ()) for iid in p.links}
        for i in self.diagram.interfaces_of(block):
            if i.id not in served and i.name:
                return i.name
        return None

    def ask_port_built(self, port: Port, text: str) -> bool:
        """True when the person changes a port that harnesses plug into (their sidecar keeps
        the old connector name)."""
        harnesses = ", ".join(short(h) for h in port.harnesses)
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle(S.BLK_PORT_BUILT_TITLE)
        box.setText(
            S.BLK_PORT_BUILT_TEXT.format(
                port=port.connector, block=port.block, harnesses=harnesses, what=text
            )
        )
        go = box.addButton(S.BLK_PORT_BUILT_GO, QMessageBox.ButtonRole.DestructiveRole)
        cancel = box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(cancel)
        name_controls(box)
        box.exec()
        return box.clickedButton() is go

    def _device_port(self, block: str, connector: str) -> Port | None:
        port = port_of(self.canvas.ports, block, connector)
        if port is None:
            self.show_message(S.BLK_PORT_UNKNOWN.format(port=connector, block=block))
            return None
        if not port.device:
            harnesses = ", ".join(short(h) for h in port.harnesses)
            self.show_message(
                S.BLK_PORT_FROM_HARNESS.format(port=connector, block=block, harnesses=harnesses)
            )
            return None
        return port

    def edit_port(
        self,
        block: str,
        connector: str,
        name: str | None = None,
        interface: str | None = None,
    ) -> str | None:
        """Edit port…: the name and the interface of a port (a double-click on it); without
        both the window asks (it can also remove the port). Returns the name after it."""
        port = self._device_port(block, connector)
        if port is None:
            return None
        device, _exists = self.device_for(block)
        if name is None and interface is None:
            taken = tuple(p.connector for p in self.canvas.ports.get(block, ()) if p.device)
            dialog = PortDialog(
                block,
                device,
                connector,
                port.interface,
                self.port_choices(block, port.interface),
                self.sharing(block, device),
                edit=True,
                taken=taken,
                parent=self,
            )
            result = dialog.exec()
            if result == PortDialog.REMOVE:
                return None if not self.remove_port(block, connector) else ""
            if result != QDialog.DialogCode.Accepted:
                return None
            name, interface = dialog.values()
        renamed = name is not None and name.strip() != connector
        plan: project_rename.Plan | None = None
        if renamed and name is not None:
            blocks = [block, *self.sharing(block, device)]
            try:
                found = project_rename.plan_port(self.folder, blocks, device, connector, name)
            except ValueError:
                found = project_rename.Plan()
            if not found.empty:
                if self.ask_carry(found, connector, name.strip(), S.CARRY_WHY_PORT):
                    plan = found
                else:
                    self.show_message(
                        S.CARRY_KEPT.format(files=files_text(found.files), old=connector)
                    )
            elif port.harnesses and not self.ask_port_built(port, S.BLK_PORT_RENAMING):
                self.show_message(S.BLK_PORT_KEPT)
                return None
        done = self._port_change(
            S.BLK_UNDO_PORT_EDIT.format(block=block, port=connector),
            device,
            lambda folder: edit_device_port(
                folder, device, connector, name=name, interface=interface
            ),
            block,
            plan,
        )
        if done is None:
            return None
        self.show_message(S.BLK_PORT_CHANGED.format(port=done, block=block, device=device))
        return str(done)

    def remove_port(self, block: str, connector: str) -> bool:
        """Remove port: the connector goes from the device of `block` (asks first when
        harnesses plug into it). The last port leaves the device with no ports: the device
        file stays, so the block keeps its device (HF2-21). Undo brings it back."""
        port = self._device_port(block, connector)
        if port is None:
            return False
        if port.harnesses and not self.ask_port_built(port, S.BLK_PORT_REMOVING):
            self.show_message(S.BLK_PORT_KEPT)
            return False
        device, _exists = self.device_for(block)
        done = self._port_change(
            S.BLK_UNDO_PORT_REMOVE.format(block=block, port=connector),
            device,
            lambda folder: remove_device_port(folder, device, connector),
            block,
        )
        if done is None:
            return False
        if done is True:
            self.show_message(
                S.BLK_PORT_REMOVED_LAST.format(port=connector, block=block, device=device)
            )
        else:
            self.show_message(S.BLK_PORT_REMOVED.format(port=connector, block=block, device=device))
        return True

    # ---- the bend points of a link ----------------------------------------------------------
    def _bent_link(self) -> str | None:
        """The one selected link when it has bend points."""
        ids = self.selected_interfaces()
        i = self.diagram.interface(ids[0]) if len(ids) == 1 else None
        return i.id if i is not None and i.route else None

    def add_bend_at_menu(self) -> None:
        """Add bend point (the menu of a link): at the point of the right click."""
        ids = self.selected_interfaces()
        if len(ids) == 1:
            self.canvas.add_bend(ids[0], self.canvas.menu_point)
            self.show_message(S.BLK_BEND_HINT)

    def remove_bend_at_menu(self) -> None:
        if self.canvas.menu_bend is not None:
            self.canvas.remove_bend(*self.canvas.menu_bend)

    def straighten_selected(self) -> None:
        iid = self.canvas.menu_bend[0] if self.canvas.menu_bend else self._bent_link()
        if iid is not None:
            self.canvas.straighten(iid)

    def port_link(
        self, a: str, b: str, from_port: str | None, to_port: str | None, kind: str | None = None
    ) -> str | None:
        """A link dragged from a port of block `a` to block `b` (snapped to its port `to_port`).
        When the ports serve a planned link between the two blocks, the drag builds it (as a
        double-click on that link: its harness opens or starts with these ports). Else it is a
        new interface named after the interface of the ports, so that both fit it, of the type
        of the toolbar; the name and the type stay editable."""
        if self._served(a, b, from_port, to_port):
            ids = self.link_between(a, b, from_port, to_port)
            return ids[0] if len(ids) == 1 else None
        ports = self.canvas.ports
        pa = port_of(ports, a, from_port) if from_port else None
        pb = port_of(ports, b, to_port) if to_port else None
        name = (pa.interface if pa else None) or (pb.interface if pb else None)
        kind = kind or str(self.link_type.currentData())
        iid = self.diagram.next_interface_id()
        if not self.apply(
            lambda d: d.add_interface(a, b, name, kind)[0],
            S.BLK_UNDO_LINK.format(id=iid),
            [item_key("interface", iid)],
        ):
            return None
        ends = S.BLK_PORT_ENDS.format(
            a=a, pa=from_port or S.BLK_NO_PORT, b=b, pb=to_port or S.BLK_NO_PORT
        )
        if name:
            self.show_message(S.BLK_PORT_LINKED.format(id=iid, ends=ends, name=name))
        else:
            self.show_message(S.BLK_PORT_LINKED_UNNAMED.format(id=iid, ends=ends))
            self.properties.focus_name()
        return iid

    def built_links(self, keys: list[str]) -> dict[str, list[str]]:
        """The links that the items `keys` delete (a block takes its links with it) and that a
        harness of the folder builds, with those harnesses: a delete would cut them off."""
        v = self.harness_verification()
        if v is None:
            return {}
        names = {name_of(k) for k in keys if kind_of(k) != "interface"}
        inside = set(names)
        for n in names:
            if self.diagram.subsystem(n) is not None:
                inside |= set(self.diagram.inside(n))
        ids = [name_of(k) for k in keys if kind_of(k) == "interface"]
        ids += [
            i.id
            for i in self.diagram.interfaces
            if (i.from_block in inside or i.to_block in inside) and i.id not in ids
        ]
        out: dict[str, list[str]] = {}
        for iid in ids:
            planned = v.planned_of(iid)
            if planned is None:
                continue
            files = [h for st in planned.shown(None) if st.state != OPEN for h in st.harnesses]
            if files:
                out[iid] = list(dict.fromkeys(files))
        return out

    def ask_delete_built(self, built: dict[str, list[str]]) -> bool:
        """True when the person deletes links that harnesses build (the harnesses stay; their
        tie to the plan breaks)."""
        lines = "\n".join(
            S.SYS_DELETE_BUILT_LINE.format(id=i, harnesses=", ".join(short(h) for h in hs))
            for i, hs in built.items()
        )
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle(S.SYS_DELETE_BUILT_TITLE)
        box.setText(S.SYS_DELETE_BUILT_TEXT.format(lines=lines))
        go = box.addButton(S.SYS_DELETE_BUILT_GO, QMessageBox.ButtonRole.DestructiveRole)
        cancel = box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(cancel)
        name_controls(box)
        box.exec()
        return box.clickedButton() is go

    def delete_selection(self) -> int:
        keys = list(self.canvas.selected)
        if not keys:
            return 0
        built = self.built_links(keys) if not self.read_only else {}
        if built and not self.ask_delete_built(built):
            self.show_message(S.SYS_DELETE_KEPT)
            return 0

        def edit(d: Diagram) -> Diagram:
            # interfaces first, then blocks (with their interfaces), then frames
            order = sorted(
                keys, key=lambda k: ("interface", "block", "subsystem").index(kind_of(k))
            )
            for k in order:
                n = name_of(k)
                if n in d.names() or d.interface(n) is not None:
                    d = d.remove(n)
            return d

        if self.apply(edit, S.BLK_UNDO_DELETE.format(n=len(keys)), []):
            self.show_message(S.SYS_DELETED.format(n=len(keys)))
        return len(keys)

    def select_all(self) -> None:
        keys = [f"subsystem:{s.name}" for s in self.diagram.subsystems]
        keys += [f"block:{b.name}" for b in self.diagram.blocks]
        self.canvas.select(keys)

    def align(self, how: str) -> None:
        names = [name_of(k) for k in self.canvas.selected if kind_of(k) != "interface"]
        self.apply(lambda d: block_edit.align(d, names, how), S.BLK_UNDO_ALIGN)

    # ---- the clipboard ---------------------------------------------------------------------
    def copy(self) -> int:
        names = [name_of(k) for k in self.canvas.selected if kind_of(k) != "interface"]
        part = self.diagram.part(names)
        n = len(part.blocks) + len(part.subsystems)
        if not n:
            return 0
        QGuiApplication.clipboard().setText(CLIP_MARK + dump_blocks(part))
        self.show_message(S.BLK_COPIED.format(n=n))
        return n

    def cut(self) -> int:
        if self.read_only:
            self.show_message(S.SYS_READ_ONLY.format(holder=self.holder or "-"))
            return 0
        n = self.copy()
        if n:
            keys = [k for k in self.canvas.selected if kind_of(k) != "interface"]
            names = [name_of(k) for k in keys]

            def edit(d: Diagram) -> Diagram:
                for name in sorted(names, key=lambda x: d.subsystem(x) is not None):
                    if name in d.names():
                        d = d.remove(name)
                return d

            self.apply(edit, S.BLK_UNDO_CUT.format(n=n), [])
        return n

    def paste(self) -> list[str]:
        text = QGuiApplication.clipboard().text()
        if not text.startswith(CLIP_MARK):
            self.show_message(S.BLK_NOTHING_TO_PASTE)
            return []
        try:
            part = Diagram.from_dict(yaml.safe_load(text))
        except (BlocksError, yaml.YAMLError):
            self.show_message(S.BLK_NOTHING_TO_PASTE)
            return []
        made: list[str] = []
        step = block_edit.PASTE_STEP

        def edit(d: Diagram) -> Diagram:
            out, names = d.paste(part, step, step)
            made[:] = names
            return block_edit.fit_frames(out)

        probe, names = self.diagram.paste(part, step, step)
        keys = [f"{'block' if probe.block(n) else 'subsystem'}:{n}" for n in names]
        if self.apply(edit, S.BLK_UNDO_PASTE.format(n=len(names)), keys):
            self.show_message(S.BLK_PASTED.format(n=len(made)))
        return made

    # ---- outputs ---------------------------------------------------------------------------
    def _errors(self) -> int:
        return sum(p.severity == "error" for p in self.diagram.check())

    def export_picture(self, path: str | Path | None = None) -> Path | None:
        if (n := self._errors()) > 0:
            self.show_message(S.BLK_EXPORT_ERRORS.format(n=n))
            return None
        if path is None:
            start = str(self.folder / f"{STEM}.svg")
            name, _ = QFileDialog.getSaveFileName(
                self, S.BLK_EXPORT_TITLE, start, S.BLK_EXPORT_FILTER
            )
            if not name:
                return None
            path = name
        target = Path(path)
        if target.suffix.lower() not in (".svg", ".png"):
            target = target.with_suffix(".svg")
        try:
            out = write_drawing(self.diagram, target, self.status)
        except OSError as exc:
            self.show_message(S.BLK_SAVE_FAILED.format(error=disk_message(exc, target)))
            return None
        self.show_message(S.BLK_WROTE.format(path=out))
        return out

    def selected_subsystem(self) -> str | None:
        """The one subsystem frame of the selection (None: none, or more than one)."""
        frames = [name_of(k) for k in self.canvas.selected if kind_of(k) == "subsystem"]
        return frames[0] if len(frames) == 1 else None

    def export_subsystem_picture(
        self, name: str | None = None, path: str | Path | None = None
    ) -> Path | None:
        """Write the picture of one subsystem with its partners (`blocks export --subsystem`):
        the subsystem `name`, else the selected frame, else the one the user picks."""
        if (n := self._errors()) > 0:
            self.show_message(S.BLK_EXPORT_ERRORS.format(n=n))
            return None
        names = [s.name for s in self.diagram.subsystems]
        if not names:
            self.show_message(S.BLK_NO_SUBSYSTEM)
            return None
        if name is None:
            name = self.selected_subsystem()
        if name is None:
            picked, ok = QInputDialog.getItem(
                self, S.BLK_PICK_SUBSYSTEM_TITLE, S.BLK_PICK_SUBSYSTEM, names, 0, False
            )
            if not ok or not picked:
                return None
            name = picked
        if self.diagram.subsystem(name) is None:
            return None
        if path is None:
            start = str(self.folder / f"{subsystem_stem(name)}.svg")
            chosen, _ = QFileDialog.getSaveFileName(
                self, S.BLK_EXPORT_SUBSYSTEM_TITLE.format(name=name), start, S.BLK_EXPORT_FILTER
            )
            if not chosen:
                return None
            path = chosen
        target = Path(path)
        if target.suffix.lower() not in (".svg", ".png"):
            target = target.with_suffix(".svg")
        try:
            out = write_drawing(self.diagram, target, self.status, subsystem=name)
        except OSError as exc:
            self.show_message(S.BLK_SAVE_FAILED.format(error=disk_message(exc, target)))
            return None
        self.show_message(S.BLK_WROTE.format(path=out))
        return out

    def export_list(self, path: str | Path | None = None) -> Path | None:
        if path is None:
            start = str(self.folder / f"{STEM}.ods")
            name, _ = QFileDialog.getSaveFileName(
                self, S.BLK_EXPORT_LIST_TITLE, start, S.BLK_EXPORT_LIST_FILTER
            )
            if not name:
                return None
            path = name
        target = Path(path)
        if target.suffix.lower() not in (".ods", ".csv", ".txt", ".json"):
            target = target.with_suffix(".ods")
        try:
            out = write_list(self.diagram, target)
        except OSError as exc:
            self.show_message(S.BLK_SAVE_FAILED.format(error=disk_message(exc, target)))
            return None
        self.show_message(S.BLK_WROTE.format(path=out))
        return out

    def copy_picture(self) -> bool:
        image = QImage.fromData(png(self.diagram, status=self.status))
        if image.isNull():
            return False
        QGuiApplication.clipboard().setImage(image)
        self.show_message(S.BLK_COPIED_PICTURE)
        return True

    # ---- the check -------------------------------------------------------------------------
    def check_text(self) -> str:
        """The problems of the diagram, then the harnesses of the folder against it, then the
        harnesses tied by name only that Tie by id… can tie by id (R54)."""
        self.ties = None
        library = self.library_devices() if self.diagram.library_links() else None
        known = self.known_requirements() if self.diagram.items_with_reqs() else None
        problems = self.diagram.check(library or None, known)
        lines = [S.BLK_CHECK_DIAGRAM]
        lines += [p.text() for p in problems] or [S.BLK_CHECK_CLEAN]
        lines += ["", S.BLK_CHECK_HARNESSES]
        if any(p.severity == "error" for p in problems):
            lines.append(S.BLK_CHECK_NOT_VERIFIED)
        elif not any(self.folder.glob("*.yml")):
            lines.append(S.BLK_CHECK_NO_HARNESS)
        else:
            from hds.block_tie import offer_ties
            from hds.block_verify import verify

            try:
                views = self._view_cache.load(self.folder)
                result = verify(self.diagram, views)
            except (OSError, ValueError) as exc:
                lines.append(S.BLK_CHECK_UNREADABLE.format(error=exc))
            else:
                lines.append(result.text().rstrip("\n"))
                self.ties = offer_ties(self.folder, self.diagram, views, result)
                lines += self._tie_lines(self.ties)
        return "\n".join(lines)

    @staticmethod
    def _tie_lines(offer: TieOffer) -> list[str]:
        """What the Check window says about the harnesses tied by name only."""
        if offer.empty and not offer.left:
            return []
        out = [""]
        if offer.ties:
            names = ", ".join(t.harness for t in offer.ties)
            out.append(S.BLK_TIE_OFFER.format(n=len(offer.ties), harnesses=names))
        if offer.left:
            out.append(S.BLK_TIE_LEFT_HEAD)
            out += [f"  {x.text()}" for x in offer.left]
        return out

    def show_check(self) -> TextDialog:
        text = self.check_text()
        if self.check_dialog is None:
            self.tie_button = QPushButton(S.BLK_TIE)
            self.tie_button.setToolTip(S.BLK_TIE_TIP)
            self.tie_button.clicked.connect(lambda: self.tie_by_id())
            self.check_dialog = TextDialog(S.BLK_CHECK_TITLE, text, self, [self.tie_button])
        else:
            self.check_dialog.text.setText(text)
        self._show_tie_button()
        self.check_dialog.present()
        return self.check_dialog

    def _show_tie_button(self) -> None:
        if self.tie_button is not None:
            self.tie_button.setVisible(self.ties is not None and not self.ties.empty)

    # ---- tie by id (R54) ---------------------------------------------------------------------
    def ask_tie(self, offer: TieOffer) -> bool:
        """True when the person writes the ties (*Tie by id*, the default); the question lists
        the sidecars that change first."""
        lines = offer.lines
        shown = lines[:MAX_LINES]
        if len(lines) > MAX_LINES:
            shown.append(S.CARRY_MORE.format(n=len(lines) - MAX_LINES))
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle(S.BLK_TIE_TITLE)
        box.setText(S.BLK_TIE_TEXT.format(lines="\n".join(shown)))
        go = box.addButton(S.BLK_TIE_GO, QMessageBox.ButtonRole.AcceptRole)
        cancel = box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(go)
        box.setEscapeButton(cancel)
        name_controls(box)
        box.exec()
        return box.clickedButton() is go

    def tie_by_id(self) -> bool:
        """Tie by id…: write `harness.implements` into the sidecars of the harnesses that the
        diagram ties by name only, after the list (one undo step). False: nothing written."""
        if self.read_only:
            self.show_message(S.SYS_READ_ONLY.format(holder=self.holder or "-"))
            return False
        self.check_text()  # the files can have changed since the Check window was filled
        offer = self.ties
        if offer is None or offer.empty:
            self.show_message(S.BLK_TIE_NOTHING)
            return False
        if not self.ask_tie(offer):
            self.show_message(S.BLK_TIE_KEPT)
            return False
        step = _TieStep(self, self.diagram, self.diagram, S.BLK_UNDO_TIE, offer.plan)
        step.selected = list(self.canvas.selected)
        self.undo_stack.push(step)
        if self.check_dialog is not None and self.check_dialog.isVisible():
            self.check_dialog.text.setText(self.check_text())
            self._show_tie_button()
        return True

    def tie_files(self, plan: project_rename.Plan, again: bool = False, back: bool = False) -> None:
        """Write the sidecars of a Tie by id (`again`: after an Undo; `back`: the Undo itself).
        A sidecar that changed since is left as it is, and a message box says so."""
        try:
            if back:
                done, left = project_rename.undo(plan)
            elif again:
                done, left = project_rename.redo(plan)
            else:
                done, left = project_rename.apply(plan), []
        except OSError as exc:
            self.show_message(
                S.CARRY_FAILED.format(error=disk_message(exc, Path(exc.filename or self.folder)))
            )
            return
        names = [p.name for p in done]
        if names:
            self.show_message(
                S.BLK_TIE_UNDONE.format(files=files_text(names))
                if back
                else S.BLK_TIE_DONE.format(n=len(names), files=files_text(names))
            )
        if left:
            self.warn_files(S.BLK_TIE_FILES_LEFT.format(files=files_text([p.name for p in left])))
        self.read_harnesses(force=True)
        changes = [c.reverse() if back else c for c in plan.changes if c.path in done]
        if changes:
            self.sidecars_written.emit(changes)

    def list_rows(self) -> list[tuple[str, ...]]:
        return list_rows(self.diagram)

    def point(self, x: float, y: float) -> QPointF:
        """The point of the view for the point (x, y) of the file (for tests)."""
        return QPointF(self.canvas.mapFromScene(QPointF(x, y)))


def project_library(folder: Path, config: Path | None) -> Library | None:
    """The connector library of the project folder `folder` (its config folder `config`, else
    `config/` in the folder); None: none known or unreadable."""
    from hds.config import ConfigError, library_folder
    from hds.library import LibraryError, load_library

    config = config or (folder / "config")
    try:
        lib = library_folder(config) if config.is_dir() else None
        if lib is not None and lib.is_dir():
            return load_library(lib)
    except (ConfigError, LibraryError, OSError):
        return None
    return None


def harness_kinds(diagram: Diagram, types: Types, ids: list[str]) -> list[str]:
    """The harness kinds for a new harness of the interfaces `ids`: the models that all of them
    need (for links between flight blocks), else every kind."""
    common: list[str] | None = None
    for i in interfaces_of(diagram, ids):
        need = diagram.needed_models(i)
        if need is None:
            continue
        common = [m for m in (need if common is None else common) if m in need]
    return list(common) if common else list(types.offered_kinds())


class LinkHarnessDialog(QDialog):
    """New harness… of the block diagram: the kind of the harness (the model it is for) and, per
    block at its ends, the connectors of the library device (ticked: those whose interface name
    is that of a selected interface)."""

    def __init__(
        self,
        ids: list[str],
        kinds: list[str],
        shown: str | None,
        ends: list[EndChoice],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(S.BLK_NEW_TITLE)
        self._ends = ends
        self.ticks: dict[str, dict[str, QCheckBox]] = {}
        box = QVBoxLayout(self)
        box.addWidget(note_label(S.BLK_NEW_INTRO.format(ids=", ".join(ids))))
        form = QFormLayout()
        self.kind_box = QComboBox()
        for k in kinds:
            self.kind_box.addItem(k, k)
        self.kind_box.addItem(S.NOT_SET, None)
        index = self.kind_box.findData(shown) if shown else -1
        self.kind_box.setCurrentIndex(max(0, index))
        form.addRow(S.BLK_NEW_KIND, self.kind_box)
        box.addLayout(form)
        for end in ends:
            heading = QLabel(S.BLK_NEW_END.format(block=end.block))
            heading.setProperty("heading", True)
            box.addWidget(heading)
            if end.device is None:
                box.addWidget(note_label(S.BLK_NEW_NO_DEVICE.format(block=end.block)))
                continue
            box.addWidget(note_label(S.BLK_NEW_DEVICE.format(device=end.device)))
            ticks: dict[str, QCheckBox] = {}
            for connector, iface in end.options:
                tick = QCheckBox(
                    S.BLK_NEW_CONNECTOR.format(
                        connector=connector, interface=iface or S.BLK_NEW_NO_INTERFACE
                    )
                )
                tick.setChecked(connector in end.connectors)
                ticks[connector] = tick
                box.addWidget(tick)
            if len(end.choose) > 1:  # more than one has the interface: not ticked (HF2-23)
                text = S.BLK_NEW_CHOOSE_ONE.format(n=len(end.choose), device=end.device)
                box.addWidget(note_label(text))
            box.addWidget(note_label(S.BLK_NEW_NONE_CHOSEN.format(block=end.block)))
            self.ticks[end.block] = ticks
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        ok = buttons.button(QDialogButtonBox.StandardButton.Ok)
        if ok is not None:
            ok.setText(S.BLK_NEW_CREATE)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        box.addWidget(buttons)
        name_controls(self)

    def kind(self) -> str | None:
        data = self.kind_box.currentData()
        return None if data is None else str(data)

    def ends(self) -> list[EndChoice]:
        out = []
        for end in self._ends:
            ticks = self.ticks.get(end.block)
            if ticks is None:
                out.append(end)
                continue
            chosen = tuple(c for c, tick in ticks.items() if tick.isChecked())
            out.append(replace(end, connectors=chosen))
        return out
