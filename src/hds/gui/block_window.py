# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The block diagram editor of the Workbench (File > Block diagram…, R25).

A systems engineer draws the one block diagram of a project here, as quickly as in draw.io:
devices (flight units, EGSE, GSE, facility), subsystem frames that nest, and typed interfaces
between devices ("OBC to payload, RS422 data"; "PCDU to payload, 28 V power"). No connectors, no
pins and no wires: the AIT engineer builds the harness of each interface the usual way. The
diagram is the file `system.blocks.yaml` of the project folder (`hds.blocks`); the window finds
it there, or starts an empty one that the first Save writes.

One window per project folder, beside the harness window (so the AIT engineer sees the plan
while building a harness):

- **Toolbar:** Save, Undo, Redo; Unit, EGSE, GSE, Facility (a new block in the middle of the
  view; `B` adds a unit; the Add menu has the block types of the project, `config/types.json`,
  and Edit > Types… adds, renames and removes them through every file of the project);
  Subsystem (a frame, round the selected blocks when some are selected);
  Link (`L`) and the type of a new link; Delete; Zoom; Check.
- **Canvas** (`hds.gui.block_canvas`): exactly the drawing that `blocks export` writes.
- **Properties** at the right: of the selected block (name, type, models FM/EM/QM/Flatsat and
  those of the project,
  subsystem, library device, requirements, notes, its interfaces), frame (name, the frame it is
  inside, notes), interface (its two blocks, name, type, requirements, notes, the harnesses it
  needs per model), or of the diagram (title) when nothing is selected. A change is one undo
  step. Requirements are the requirement IDs with a comma between them (roadmap R27).
- **Edit:** undo and redo, cut, copy and paste (through the system clipboard, as diagram text),
  delete, select all, align left and top, snap to a grid of 10.
- **File:** Save (`Ctrl+S`), Export picture… (SVG or PNG, the renderer of `blocks export`),
  Export subsystem picture… (one subsystem with its partners, as `blocks export --subsystem`;
  also in the menu of a frame and of the Export button; R29), Export list… (`.ods`, `.csv`,
  `.txt`, `.json`), Copy as picture (for slides).
- **Check:** the problems of the diagram (`Diagram.check`, with the library and the known
  requirement IDs of the config folder of the project) and the harnesses of the folder against
  it (`hds.block_verify`), in a window that is not modal.

**Connect the dots** (roadmap R26), for the AIT engineer: **Show** on the toolbar turns the plan
into the status of each planned interface, for all models or for one (FM, EM, QM, Flatsat): a
line with its harness is solid with the harness name, a line with no harness yet is grey and
dashed ("not built yet"), a problem is magenta (`hds.block_verify`); the lines of the harness
that is open in the Workbench have a yellow halo. The Properties of a block list its interfaces with
their state, those of an interface the harnesses per model. **New harness…** (`Ctrl+Shift+H`)
makes a harness for the selected interfaces with only its end connectors (`hds.block_harness`;
the window asks for the kind and the library connectors of each end) and opens it in the
Workbench, not saved; **Implement in open harness** adds the selected interfaces to
`harness.implements` of the harness open in the Workbench. The harnesses are read from the folder
when the status is shown, and again when the window becomes active after a harness changed on
disk.

File safety as for a harness: a lock file while the window is open (a second Workbench opens the
diagram read-only), an autosave copy `system.blocks.yaml.autosave` of unsaved work once a minute
(offered when the diagram is opened again), and a question before unsaved work is closed."""

from __future__ import annotations

import contextlib
from collections.abc import Callable
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import Literal

import yaml
from PySide6.QtCore import QEvent, QPointF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QAction,
    QCloseEvent,
    QGuiApplication,
    QImage,
    QKeySequence,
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
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSplitter,
    QStackedWidget,
    QToolBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from hds import block_edit
from hds.adapter import HarnessView
from hds.block_harness import EndChoice, NewHarnessError, default_ends, interfaces_of, new_harness
from hds.block_outputs import (
    LinkStatus,
    item_key,
    list_rows,
    models_text,
    png,
    reqs_text,
    subsystem_stem,
    write_drawing,
    write_list,
)
from hds.block_ports import Port, block_ports, port_of
from hds.block_verify import (
    ANY,
    DONE,
    OPEN,
    Verification,
    link_status,
    short,
    verify,
)
from hds.blocks import (
    BLOCK_TYPES,
    FILE_NAME,
    MODELS,
    BlocksError,
    Diagram,
    blocks_path,
    dump_blocks,
    load_blocks,
    project_types,
    reqs_from_text,
    save_blocks,
)
from hds.files import AUTOSAVE_SUFFIX, FileLock, atomic_write, disk_message
from hds.gui import strings as S
from hds.gui.a11y import name_controls
from hds.gui.appicon import app_icon
from hds.gui.block_canvas import BlockCanvas, kind_of, name_of
from hds.gui.dialogs import TextDialog, note_label
from hds.gui.icons import icon, swatch_icon
from hds.gui.theme import current_theme
from hds.library import Library
from hds.vocabulary import SHIPPED, BlockType, InterfaceType, Types

AUTOSAVE_MS = 60_000
COMBO_CHARS = 6  # the toolbar choices when the window is narrow
QWIDGETSIZE_MAX = (1 << 24) - 1  # no maximum width (Qt's QWIDGETSIZE_MAX)
STEM = FILE_NAME.removesuffix(".yaml")  # the outputs: system.blocks.svg, .png, .ods, ...
CLIP_MARK = "#hds-blocks-part\n"  # the first line of copied blocks on the clipboard
ICONS = {
    "save": "save",
    "export": "export",
    "export_subsystem": "export-part",
    "export_list": "wires",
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
    "add_subsystem": "blocks",
    "link": "wire",
    "zoom_in": "zoom-in",
    "zoom_out": "zoom-out",
    "fit": "fit",
    "check": "check",
    "new_harness": "harness",
    "implement": "connect",
    "refresh": "recent",
}
ICON_ONLY_FIRST = (
    "save",
    "undo",
    "redo",
    "delete",
    "fit",
    "export",
)  # well-known icons: text goes first
Answer = Literal["save", "discard", "cancel"]
RestoreAnswer = Literal["restore", "delete", "keep"]
ALL = ""  # the Show choice "All models" (None is the plan)


class _Step(QUndoCommand):
    """One change of the diagram: the window shows `before` on undo and `after` on redo."""

    def __init__(self, window: BlockWindow, before: Diagram, after: Diagram, text: str) -> None:
        super().__init__(text)
        self.editor, self.before, self.after = window, before, after
        self.selected: list[str] | None = None

    def redo(self) -> None:
        self.editor._show(self.after, self.selected)

    def undo(self) -> None:
        self.editor._show(self.before, None)


def type_text(t: BlockType | InterfaceType) -> str:
    """The text of a block or interface type in a choice box; a type that no list of the
    project has says so."""
    return t.name if t.known else S.BLK_TYPE_UNKNOWN.format(type=t.key)


def autosave_path(path: Path) -> Path:
    return path.with_name(path.name + AUTOSAVE_SUFFIX)


class Properties(QWidget):
    """The properties of the selection: one page per kind of item (see the module)."""

    def __init__(self, window: BlockWindow) -> None:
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
        self.counts = note_label()
        form.addRow(self.counts)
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
        if not sel:
            self.title.setText(d.title or "")
            self.counts.setText(
                S.BLK_COUNTS.format(
                    blocks=len(d.blocks),
                    subsystems=len(d.subsystems),
                    interfaces=len(d.interfaces),
                )
            )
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
            self._set_choices(
                self.block_type,
                [(type_text(t), t.key) for t in types.offered_block_types([block.type])],
                block.type,
            )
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
        self._apply(
            lambda d: d.rename(old, new),
            S.BLK_UNDO_EDIT.format(name=old),
            [f"{kind_of(key)}:{new}"],
        )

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
        if new != iface:
            self._apply(
                lambda d: d.update_interface(new), S.BLK_UNDO_EDIT.format(name=iface.id), [key]
            )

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


class BlockWindow(QMainWindow):
    """The block diagram editor of one project folder: see the module."""

    #: a new harness for interfaces of the diagram (`HarnessDoc`) and the project folder
    new_harness_requested = Signal(object, object)
    #: interface ids to add to `harness.implements` of the harness open in the Workbench
    implement_requested = Signal(list)
    #: the types of the project were changed (config/types.json, maybe sidecars)
    types_written = Signal()

    def __init__(
        self,
        folder: Path,
        config_folder: Callable[[], Path | None] = lambda: None,
        lock_files: bool = True,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowFlag(Qt.WindowType.Window, True)
        self.folder = Path(folder)
        self.path = blocks_path(self.folder)
        self.config_folder = config_folder
        self.read_only = False
        self.lock: FileLock | None = None
        # the block types, models and interface types of the project (config/types.json)
        self.types = SHIPPED
        self.type_actions: list[QAction] = []  # Add > a block of each type of the project
        self.types_dialog: QDialog | None = None
        self.diagram = Diagram()
        self.undo_stack = QUndoStack(self)
        self.actions_: dict[str, QAction] = {}
        self.link_type = QComboBox()
        self.check_dialog: TextDialog | None = None
        self._library: list[str] | None = None
        self._lib: Library | None | bool = False  # False: not read yet
        # the status of the planned interfaces (R26): the Show choice, the harnesses of the
        # folder (read when the status is shown) and the result of the comparison
        self.show_model = QComboBox()
        self.views: list[tuple[str, HarnessView]] | None = None
        self.views_error: str | None = None
        self._views_key: tuple[tuple[str, int, int], ...] | None = None
        self.verification: Verification | None = None
        self.status: dict[str, LinkStatus] | None = None
        self.open_harness: str | None = None  # the file name of the harness open in the Workbench
        self.autosave_timer = QTimer(self)
        self.autosave_timer.setSingleShot(True)
        self.autosave_timer.setInterval(AUTOSAVE_MS)
        self.autosave_timer.timeout.connect(self.autosave_now)

        self.canvas = BlockCanvas()
        self.canvas.setAccessibleName(S.BLK_CANVAS)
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
        self.setCentralWidget(split)
        self._make_actions()
        self._make_menus_and_toolbar()
        self.statusBar().setSizeGripEnabled(False)
        self.counts = QLabel()
        # not at the very edge of the window (VIS-27)
        self.counts.setContentsMargins(0, 0, current_theme().space(12), 0)
        self.statusBar().addPermanentWidget(self.counts)
        self.setWindowIcon(app_icon())

        self.canvas.selection_changed.connect(lambda _k: self._selection())
        self.show_model.activated.connect(lambda _i: self.refresh_status())
        self.canvas.edit_requested.connect(self.apply)
        self.canvas.add_requested.connect(lambda x, y: self.add_block(self.first_type(), (x, y)))
        self.canvas.link_requested.connect(self.link)
        self.canvas.port_link_requested.connect(self.port_link)
        self.canvas.name_requested.connect(lambda _k: self.properties.focus_name())
        self.canvas.message.connect(self.show_message)
        self.canvas.item_actions = [
            self.actions_[k] for k in ("cut", "copy", "delete", "align_left", "align_top")
        ]
        self.canvas.ground_actions = [
            self.actions_[k] for k in ("add_flight", "add_egse", "add_gse", "add_facility", "paste")
        ]
        self.canvas.frame_actions = [self.actions_["export_subsystem"]]
        self.undo_stack.cleanChanged.connect(lambda _c: self._stack_changed(False))
        self.undo_stack.indexChanged.connect(lambda _i: self._stack_changed(True))
        if lock_files:
            self._take_lock()
        self._update_title()
        from hds.gui.app import start_size  # noqa: PLC0415 (app imports the windows)

        self.resize(start_size(self, 1280, 800))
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
        sk = QKeySequence.StandardKey
        a = self._action
        a("save", self.save, sk.Save)
        a("export", lambda: self.export_picture())
        a("export_subsystem", lambda: self.export_subsystem_picture())
        a("export_list", lambda: self.export_list())
        a("copy_picture", self.copy_picture)
        a("close", self.close, sk.Close)
        a("undo", self.undo_stack.undo, sk.Undo)
        a("redo", self.undo_stack.redo, sk.Redo)
        for key, slot, keys in (
            ("cut", self.cut, sk.Cut),
            ("copy", self.copy, sk.Copy),
            ("paste", self.paste, sk.Paste),
            ("delete", self.delete_selection, sk.Delete),
            ("select_all", self.select_all, sk.SelectAll),
        ):
            act = a(key, slot, keys)
            # in a field of the Properties the keys keep their normal meaning
            act.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            self.canvas.addAction(act)
        a("align_left", lambda: self.align("left"))
        a("align_top", lambda: self.align("top"))
        for kind in BLOCK_TYPES:
            a(f"add_{kind}", lambda k=kind: self.add_block(k))  # type: ignore[misc]
        unit = self.actions_["add_flight"]
        unit.setShortcut(QKeySequence("B"))
        unit.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self.canvas.addAction(unit)
        a("add_subsystem", self.add_subsystem)
        link = a("link", lambda: None, "L")
        link.setCheckable(True)
        link.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        link.toggled.connect(self.canvas.set_link_mode)
        self.canvas.addAction(link)
        zoom_in = a("zoom_in", self.canvas.zoom_in, "Ctrl++")
        zoom_in.setShortcuts([QKeySequence("Ctrl++"), QKeySequence("Ctrl+=")])
        a("zoom_out", self.canvas.zoom_out, "Ctrl+-")
        a("fit", self.canvas.fit, "Ctrl+0")
        a("check", self.show_check, "Ctrl+R")
        a("new_harness", lambda: self.new_harness(), "Ctrl+Shift+H")
        a("implement", lambda: self.implement())
        a("refresh", lambda: self.refresh_status(reread=True), "F5")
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

    def _make_menus_and_toolbar(self) -> None:
        bar = self.menuBar()
        bar.setAccessibleName(S.MENU_BAR)
        groups: dict[str, list[str | None]] = {
            S.BLK_MENU_FILE: [
                "save",
                None,
                "export",
                "export_subsystem",
                "export_list",
                "copy_picture",
                None,
                "close",
            ],
            S.BLK_MENU_EDIT: [
                "undo",
                "redo",
                None,
                "cut",
                "copy",
                "paste",
                "delete",
                "select_all",
                None,
                "align_left",
                "align_top",
                None,
                "types",
            ],
            S.BLK_MENU_ADD: [
                "add_flight",
                "add_egse",
                "add_gse",
                "add_facility",
                "add_subsystem",
                "link",
            ],
            S.BLK_MENU_VIEW: ["zoom_in", "zoom_out", "fit", None, "check", "refresh"],
            S.BLK_MENU_HARNESS: ["new_harness", "implement"],
        }
        self.menus: dict[str, QMenu] = {}
        for title, keys in groups.items():
            menu = bar.addMenu(title)
            self.menus[title] = menu
            for key in keys:
                if key is None:
                    menu.addSeparator()
                else:
                    menu.addAction(self.actions_[key])
        tools = QToolBar(S.BLK_TOOLBAR)
        tools.setObjectName("block_toolbar")
        tools.setMovable(False)
        tools.setFloatable(False)
        tools.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        for key in ("save", "undo", "redo", None, "add_flight", "add_egse", "add_gse"):
            if key is None:
                tools.addSeparator()
            else:
                tools.addAction(self.actions_[key])
        tools.addAction(self.actions_["add_facility"])
        tools.addAction(self.actions_["add_subsystem"])
        tools.addSeparator()
        tools.addAction(self.actions_["link"])
        tools.addWidget(self.link_type)
        tools.addAction(self.actions_["delete"])
        tools.addSeparator()
        tools.addAction(self.actions_["fit"])
        tools.addAction(self.actions_["check"])
        tools.addAction(self.actions_["export"])
        tools.addSeparator()
        show = QLabel(S.BLK_SHOW)
        show.setBuddy(self.show_model)
        tools.addWidget(show)
        tools.addWidget(self.show_model)
        tools.addAction(self.actions_["new_harness"])
        self.actions_["fit"].setIconText(S.BLK_FIT_ICON_TEXT)
        self.actions_["export"].setIconText(S.BLK_EXPORT_ICON_TEXT)
        export_button = tools.widgetForAction(self.actions_["export"])
        if isinstance(export_button, QToolButton):  # the whole picture, or one subsystem
            export_menu = QMenu(export_button)
            export_menu.addAction(self.actions_["export"])
            export_menu.addAction(self.actions_["export_subsystem"])
            export_button.setMenu(export_menu)
            export_button.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        self.addToolBar(tools)
        self.toolbar = tools

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self.fit_toolbar()

    def fit_toolbar(self) -> None:
        """Texts beside the icons when they fit the window; else first the buttons with a
        well-known icon (Save, Undo, Redo, Delete, Fit) show their icon only, then all of them
        (the tooltips and the menus keep the texts): no button goes into the extension menu."""
        bar = self.toolbar
        bar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        for box in (self.link_type, self.show_model):
            box.setMinimumWidth(0)
            box.setMaximumWidth(QWIDGETSIZE_MAX)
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
                act.setIcon(swatch_icon(t.fill, t.stroke))
        add_menu = self.menus.get(S.BLK_MENU_ADD)
        for act in self.type_actions:
            if add_menu is not None:
                add_menu.removeAction(act)
            act.deleteLater()
        self.type_actions = []
        for t in self.types.offered_block_types():
            if t.key in shipped:
                continue
            act = QAction(S.BLK_ADD_TYPE.format(type=t.name), self)
            act.setObjectName(f"block_action_add_type_{t.key}")
            act.setIcon(swatch_icon(t.fill, t.stroke))
            act.triggered.connect(lambda _c=False, k=t.key: self.add_block(k))
            self.type_actions.append(act)
        if add_menu is not None and self.type_actions:
            add_menu.insertActions(self.actions_["add_subsystem"], self.type_actions)
        visible = [self.actions_[f"add_{k}"] for k in shipped if f"add_{k}" in self.actions_]
        self.canvas.ground_actions = [
            *(a for a in visible if a.isVisible()),
            *self.type_actions,
            self.actions_["paste"],
        ]
        self.fill_link_types()
        self.fill_show_model()

    def types_dir(self) -> Path:
        """The config folder of the project, where config/types.json is."""
        return self.config_folder() or (self.folder / "config")

    def show_types(self) -> QDialog | None:
        """Edit > Types…: the types of the project (`hds.gui.types_dialog.TypesDialog`). Unsaved
        work is saved first: a rename changes the diagram file too."""
        from hds.gui.types_dialog import TypesDialog

        if self.read_only:
            self.show_message(S.TYPES_READ_ONLY)
            return None
        if self.is_modified() and (self.ask_unsaved() != "save" or not self.save()):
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
        self._show(block_edit.placed(diagram), [])
        self.undo_stack.clear()
        self.undo_stack.setClean()

    # ---- the file --------------------------------------------------------------------------
    def _take_lock(self) -> None:
        lock = FileLock(self.path)
        holder = lock.holder()
        if holder is not None:
            self.read_only = True
            self.show_message(S.BLK_LOCKED.format(holder=holder.describe()))
            return
        if lock.acquire():
            self.lock = lock

    def load(self) -> None:
        """Read the diagram of the folder (an empty one when there is none yet); offer the
        autosave copy of unsaved work. Raises `BlocksError` and `OSError`. With harnesses in the
        folder, the lines show their status for all models (else the plan)."""
        self.types = project_types(self.types_dir())
        self.refresh_types()
        diagram = (
            load_blocks(self.path, self.types) if self.path.is_file() else Diagram(types=self.types)
        )
        has_harnesses = any(self.folder.glob("*.yml"))
        self.show_model.setCurrentIndex(self.show_model.findData(ALL if has_harnesses else None))
        copy = autosave_path(self.path)
        if copy.is_file() and not self.read_only:
            when = datetime.fromtimestamp(copy.stat().st_mtime).strftime("%Y-%m-%d %H:%M")
            answer = self.ask_restore(when)
            if answer == "restore":
                try:
                    kept = load_blocks(copy, self.types)
                except (OSError, BlocksError) as exc:
                    self.show_message(S.BLK_UNREADABLE.format(error=exc))
                else:
                    self._show(block_edit.placed(diagram), [])
                    self.apply(lambda _d: kept, S.BLK_UNDO_RESTORE, [])
                    return
            elif answer == "delete":
                with contextlib.suppress(OSError):
                    copy.unlink()
        self._show(block_edit.placed(diagram), [])
        self.undo_stack.clear()
        self.undo_stack.setClean()
        self.canvas.fit()

    def ask_restore(self, when: str) -> RestoreAnswer:
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle(S.BLK_RESTORE_TITLE)
        box.setText(S.BLK_RESTORE_TEXT.format(when=when))
        restore = box.addButton(S.BLK_RESTORE, QMessageBox.ButtonRole.AcceptRole)
        delete = box.addButton(S.BLK_DELETE_COPY, QMessageBox.ButtonRole.DestructiveRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        name_controls(box)
        box.exec()
        if box.clickedButton() is restore:
            return "restore"
        if box.clickedButton() is delete:
            return "delete"
        return "keep"

    def is_modified(self) -> bool:
        return not self.undo_stack.isClean()

    def save(self) -> bool:
        if self.read_only:
            return False
        try:
            save_blocks(self.path, self.diagram)
        except OSError as exc:
            self.show_message(S.BLK_SAVE_FAILED.format(error=disk_message(exc, self.path)))
            return False
        self.undo_stack.setClean()
        with contextlib.suppress(OSError):
            autosave_path(self.path).unlink()
        self.show_message(S.BLK_SAVED.format(path=self.path))
        return True

    def autosave_now(self) -> bool:
        if not self.is_modified() or self.read_only:
            return False
        try:
            atomic_write(autosave_path(self.path), dump_blocks(self.diagram), backup=False)
        except OSError:
            return False
        return True

    def ask_unsaved(self) -> Answer:
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle(S.UNSAVED_TITLE)
        box.setText(S.BLK_UNSAVED_TEXT)
        box.setStandardButtons(
            QMessageBox.StandardButton.Save
            | QMessageBox.StandardButton.Discard
            | QMessageBox.StandardButton.Cancel
        )
        box.setDefaultButton(QMessageBox.StandardButton.Save)
        name_controls(box)
        answer = box.exec()
        if answer == QMessageBox.StandardButton.Save:
            return "save"
        if answer == QMessageBox.StandardButton.Discard:
            return "discard"
        return "cancel"

    def closeEvent(self, event: QCloseEvent) -> None:
        if self.is_modified() and not self.read_only:
            answer = self.ask_unsaved()
            if answer == "cancel" or (answer == "save" and not self.save()):
                event.ignore()
                return
        self.autosave_timer.stop()
        self.undo_stack.blockSignals(True)  # no title update while the window is taken down
        with contextlib.suppress(OSError):
            autosave_path(self.path).unlink()
        if self.lock is not None:
            self.lock.release()
            self.lock = None
        super().closeEvent(event)

    # ---- showing ---------------------------------------------------------------------------
    def _show(self, diagram: Diagram, selected: list[str] | None) -> None:
        if diagram.types is not self.types:  # an undo step keeps the types of now
            diagram = replace(diagram, types=self.types)
        self.diagram = diagram
        problems = diagram.check()
        errors = sum(p.severity == "error" for p in problems)
        self._compare(errors)
        self.canvas.show_diagram(diagram, selected, self.status, self.ports())
        self._selection()
        counts = S.BLK_PROBLEMS.format(errors=errors, warnings=len(problems) - errors)
        if self.verification is not None:
            model = self.model()
            done, opened = self.verification.counts(model or None)
            counts += " · " + S.BLK_STATUS_COUNTS.format(
                done=done, open=opened, problems=self.verification.problems(model or None)
            )
            if self.open_harness:
                counts += " · " + S.BLK_OPEN_HARNESS.format(name=self.open_harness)
        self.counts.setText(counts)

    def _selection(self) -> None:
        links = bool(self.selected_interfaces())
        self.actions_["new_harness"].setEnabled(links)
        self.actions_["implement"].setEnabled(links)
        self.properties.fill()

    # ---- the status of the planned interfaces (R26) ----------------------------------------
    def model(self) -> str | None:
        """The Show choice: None for the plan, `ALL` ("") for every model, or a model."""
        data = self.show_model.currentData()
        return None if data is None else str(data)

    def _harness_key(self) -> tuple[tuple[str, int, int], ...]:
        out = []
        for path in sorted(self.folder.glob("*.yml")) + sorted(self.folder.glob("*.meta.yaml")):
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
        from hds.connection_list import load_views

        self._views_key = key
        self.views, self.views_error = [], None
        if not any(name.endswith(".yml") for name, _, _ in key):
            return
        try:
            self.views = load_views(self.folder)
        except (OSError, ValueError) as exc:
            self.views_error = str(exc)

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

    def refresh_status(self, reread: bool = False) -> None:
        """Show the status for the Show choice (read the harnesses again with `reread`)."""
        if self.model() is not None:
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
        """A harness of the folder was saved: read the harnesses again when the status shows."""
        if self.model() is not None:
            self.read_harnesses()
            self._show(self.diagram, None)

    def changeEvent(self, event: QEvent) -> None:
        super().changeEvent(event)
        if (
            event.type() == QEvent.Type.ActivationChange
            and self.isActiveWindow()
            and self.model() is not None
            and self._harness_key() != self._views_key
        ):
            self.refresh_status()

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

    def kind_choices(self, ids: list[str]) -> list[str]:
        """The harness kinds for a new harness of the interfaces `ids` (`harness_kinds`)."""
        return harness_kinds(self.diagram, self.types, ids)

    def ask_new_harness(
        self, ids: list[str], kinds: list[str], ends: list[EndChoice]
    ) -> tuple[str | None, list[EndChoice]] | None:
        """Ask for the kind and the end connectors of a new harness (None: cancelled)."""
        dialog = LinkHarnessDialog(ids, kinds, self.model(), ends, self)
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
        connectors: sent to the Workbench (`new_harness_requested`). With `ask`, the person
        chooses the kind and the connectors first. Returns the new `HarnessDoc` (None: none)."""
        ids = ids if ids is not None else self.selected_interfaces()
        if not ids:
            self.show_message(S.BLK_SELECT_LINKS)
            return None
        library = self.library()
        try:
            ends = ends if ends is not None else default_ends(self.diagram, ids, library)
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

    def _stack_changed(self, edited: bool) -> None:
        # the undo stack also sends its signals while Qt takes the window down (its children
        # are gone by then): nothing to show any more
        with contextlib.suppress(RuntimeError):
            if edited:
                self._changed()
            else:
                self._update_title()

    def _changed(self) -> None:
        self._update_title()
        if self.is_modified() and not self.read_only:
            self.autosave_timer.start()

    def _update_title(self) -> None:
        title = S.BLK_TITLE.format(folder=self.folder.resolve().name or str(self.folder))
        if self.read_only:
            title += S.BLK_READ_ONLY_SUFFIX
        elif self.is_modified():
            title = S.UNSAVED_SUFFIX.format(name=title)
        self.setWindowTitle(title)
        self.actions_["save"].setEnabled(not self.read_only)

    def show_message(self, text: str) -> None:
        self.statusBar().showMessage(text, 15_000)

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
        self, edit: Callable[[Diagram], Diagram], text: str, select: list[str] | None = None
    ) -> bool:
        """Make the change `edit` one undo step. A change that the model refuses changes
        nothing; the status bar tells why."""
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
        step = _Step(self, self.diagram, after, text)
        step.selected = select
        self.undo_stack.push(step)
        return True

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

    def ports(self) -> dict[str, tuple[Port, ...]]:
        """The ports of the blocks: the connectors of their library devices and of the built
        harnesses (for the Show choice), `hds.block_ports`."""
        model = self.model()
        return block_ports(self.diagram, self.library(), self.verification, model or None)

    def port_link(
        self, a: str, b: str, from_port: str | None, to_port: str | None, kind: str | None = None
    ) -> str | None:
        """A link dragged from a port of block `a` to block `b` (snapped to its port `to_port`):
        a new interface named after the interface of the ports, so that both fit it. The type is
        that of the toolbar; the name and the type stay editable."""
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

    def delete_selection(self) -> int:
        keys = list(self.canvas.selected)
        if not keys:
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

        self.apply(edit, S.BLK_UNDO_DELETE.format(n=len(keys)), [])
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
        """The problems of the diagram, then the harnesses of the folder against it."""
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
            from hds.block_verify import verify
            from hds.connection_list import load_views

            try:
                result = verify(self.diagram, load_views(self.folder))
            except (OSError, ValueError) as exc:
                lines.append(S.BLK_CHECK_UNREADABLE.format(error=exc))
            else:
                lines.append(result.text().rstrip("\n"))
        return "\n".join(lines)

    def show_check(self) -> TextDialog:
        text = self.check_text()
        if self.check_dialog is None:
            self.check_dialog = TextDialog(S.BLK_CHECK_TITLE, text, self)
        else:
            self.check_dialog.text.setText(text)
        self.check_dialog.present()
        return self.check_dialog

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
