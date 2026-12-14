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
  view; `B` adds a unit); Subsystem (a frame, round the selected blocks when some are selected);
  Link (`L`) and the type of a new link; Delete; Zoom; Check.
- **Canvas** (`hds.gui.block_canvas`): exactly the drawing that `blocks export` writes.
- **Properties** at the right: of the selected block (name, type, models FM/EM/QM/Flatsat,
  subsystem, library device, notes, its interfaces), frame (name, the frame it is inside,
  notes), interface (its two blocks, name, type, notes, the harnesses it needs per model), or of
  the diagram (title) when nothing is selected. A change is one undo step.
- **Edit:** undo and redo, cut, copy and paste (through the system clipboard, as diagram text),
  delete, select all, align left and top, snap to a grid of 10.
- **File:** Save (`Ctrl+S`), Export picture… (SVG or PNG, the renderer of `blocks export`),
  Export list… (`.ods`, `.csv`, `.txt`, `.json`), Copy as picture (for slides).
- **Check:** the problems of the diagram (`Diagram.check`, with the library of the config folder
  of the project) and the harnesses of the folder against it (`hds.block_verify`), in a window
  that is not modal.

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
from PySide6.QtCore import QPointF, Qt, QTimer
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
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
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
from hds.block_outputs import item_key, list_rows, models_text, png, write_drawing, write_list
from hds.blocks import (
    BLOCK_TYPES,
    FILE_NAME,
    INTERFACE_TYPES,
    MODELS,
    TYPE_NAMES,
    BlocksError,
    Diagram,
    blocks_path,
    dump_blocks,
    load_blocks,
    save_blocks,
)
from hds.files import AUTOSAVE_SUFFIX, FileLock, atomic_write, disk_message
from hds.gui import strings as S
from hds.gui.a11y import name_controls
from hds.gui.appicon import app_icon
from hds.gui.block_canvas import BlockCanvas, kind_of, name_of
from hds.gui.dialogs import TextDialog, note_label
from hds.gui.icons import icon
from hds.gui.theme import current_theme

AUTOSAVE_MS = 60_000
STEM = FILE_NAME.removesuffix(".yaml")  # the outputs: system.blocks.svg, .png, .ods, ...
CLIP_MARK = "#hds-blocks-part\n"  # the first line of copied blocks on the clipboard
ICONS = {
    "save": "save",
    "export": "export",
    "export_list": "wires",
    "copy_picture": "copy",
    "undo": "undo",
    "redo": "redo",
    "cut": "cut",
    "copy": "copy",
    "paste": "paste",
    "delete": "delete",
    "select_all": "select-all",
    "add_flight": "connector",
    "add_egse": "connector",
    "add_gse": "connector",
    "add_facility": "connector",
    "add_subsystem": "harness",
    "link": "wire",
    "zoom_in": "zoom-in",
    "zoom_out": "zoom-out",
    "fit": "fit",
    "check": "check",
}
ICON_ONLY_FIRST = ("save", "undo", "redo", "delete", "fit")  # well-known icons: text goes first
Answer = Literal["save", "discard", "cancel"]
RestoreAnswer = Literal["restore", "delete", "keep"]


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
        for t in BLOCK_TYPES:
            self.block_type.addItem(TYPE_NAMES[t], t)
        form.addRow(S.BLK_TYPE, self.block_type)
        models = QWidget()
        row = QHBoxLayout(models)
        row.setContentsMargins(0, 0, 0, 0)
        self.models: dict[str, QCheckBox] = {}
        for m in MODELS:
            tick = QCheckBox(m)
            tick.setAccessibleName(f"{S.BLK_MODELS} {m}")
            self.models[m] = tick
            row.addWidget(tick)
        row.addStretch(1)
        form.addRow(S.BLK_MODELS, models)
        self.block_parent = QComboBox()
        form.addRow(S.BLK_SUBSYSTEM, self.block_parent)
        self.library = QComboBox()
        self.library.setEditable(True)
        self.library.setToolTip(S.BLK_LIBRARY_TIP)
        form.addRow(S.BLK_LIBRARY, self.library)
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
        for t in INTERFACE_TYPES:
            self.if_type.addItem(t, t)
        form.addRow(S.BLK_TYPE, self.if_type)
        self.if_notes = QLineEdit()
        form.addRow(S.BLK_NOTES, self.if_notes)
        self.needs = note_label()
        form.addRow(S.BLK_HARNESSES, self.needs)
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
        for tick in self.models.values():
            tick.clicked.connect(lambda _on: self._block())
        self.block_parent.activated.connect(lambda _i: self._block())
        line = self.library.lineEdit()
        if line is not None:
            line.editingFinished.connect(self._block)
        self.library.activated.connect(lambda _i: self._block())
        self.block_notes.editingFinished.connect(self._block)
        self.sub_parent.activated.connect(lambda _i: self._subsystem())
        self.sub_notes.editingFinished.connect(self._subsystem)
        self.if_name.editingFinished.connect(self._interface)
        self.if_type.activated.connect(lambda _i: self._interface())
        self.if_notes.editingFinished.connect(self._interface)
        self.swap.clicked.connect(self._swap)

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
            self.block_type.setCurrentIndex(BLOCK_TYPES.index(block.type))
            for m, tick in self.models.items():
                tick.setChecked(m in block.models)
                tick.setEnabled(block.type == "flight" or m in block.models)
            self._parents(self.block_parent, block.subsystem, ())
            self.library.clear()
            self.library.addItem("", None)
            for dev in self.editor.library_devices():
                self.library.addItem(dev, dev)
            self.library.setEditText(block.library or "")
            self.block_notes.setText(block.notes or "")
            links = [
                f"{i.id} {i.other(block.name)}: {i.label} ({i.type})"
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
            self.if_type.setCurrentIndex(INTERFACE_TYPES.index(iface.type))
            self.if_notes.setText(iface.notes or "")
            self.needs.setText(models_text(d, iface))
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
        models = tuple(m for m in MODELS if self.models[m].isChecked()) if kind == "flight" else ()
        library = self.library.currentText().strip() or None
        new = replace(
            block,
            type=kind,
            models=models,
            subsystem=self.block_parent.currentData(),
            library=library,
            notes=self.block_notes.text().strip() or None,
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
        new = replace(
            iface,
            name=self.if_name.text().strip() or None,
            type=self.if_type.currentData(),
            notes=self.if_notes.text().strip() or None,
        )
        if new != iface:
            self._apply(
                lambda d: d.update_interface(new), S.BLK_UNDO_EDIT.format(name=iface.id), [key]
            )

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
        self.diagram = Diagram()
        self.undo_stack = QUndoStack(self)
        self.actions_: dict[str, QAction] = {}
        self.link_type = QComboBox()
        self.check_dialog: TextDialog | None = None
        self._library: list[str] | None = None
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
        self.statusBar().addPermanentWidget(self.counts)
        self.setWindowIcon(app_icon())

        self.canvas.selection_changed.connect(lambda _k: self._selection())
        self.canvas.edit_requested.connect(self.apply)
        self.canvas.add_requested.connect(lambda x, y: self.add_block("flight", (x, y)))
        self.canvas.link_requested.connect(self.link)
        self.canvas.name_requested.connect(lambda _k: self.properties.focus_name())
        self.canvas.message.connect(self.show_message)
        self.canvas.item_actions = [
            self.actions_[k] for k in ("cut", "copy", "delete", "align_left", "align_top")
        ]
        self.canvas.ground_actions = [
            self.actions_[k] for k in ("add_flight", "add_egse", "add_gse", "add_facility", "paste")
        ]
        self.undo_stack.cleanChanged.connect(lambda _c: self._stack_changed(False))
        self.undo_stack.indexChanged.connect(lambda _i: self._stack_changed(True))
        if lock_files:
            self._take_lock()
        self._update_title()
        self.resize(1280, 800)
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
        undo, redo = self.actions_["undo"], self.actions_["redo"]
        undo.setEnabled(False)
        redo.setEnabled(False)
        self.undo_stack.canUndoChanged.connect(undo.setEnabled)
        self.undo_stack.canRedoChanged.connect(redo.setEnabled)
        for t in INTERFACE_TYPES:
            self.link_type.addItem(t, t)
        self.link_type.setCurrentIndex(INTERFACE_TYPES.index("data"))
        self.link_type.setAccessibleName(S.BLK_LINK_TYPE)
        self.link_type.setToolTip(S.BLK_LINK_TYPE)

    def _make_menus_and_toolbar(self) -> None:
        bar = self.menuBar()
        bar.setAccessibleName(S.MENU_BAR)
        groups: dict[str, list[str | None]] = {
            S.BLK_MENU_FILE: ["save", None, "export", "export_list", "copy_picture", None, "close"],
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
            ],
            S.BLK_MENU_ADD: [
                "add_flight",
                "add_egse",
                "add_gse",
                "add_facility",
                "add_subsystem",
                "link",
            ],
            S.BLK_MENU_VIEW: ["zoom_in", "zoom_out", "fit", None, "check"],
        }
        for title, keys in groups.items():
            menu = bar.addMenu(title)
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
        self.actions_["fit"].setIconText(S.BLK_FIT_ICON_TEXT)
        self.actions_["export"].setIconText(S.BLK_EXPORT_ICON_TEXT)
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
        autosave copy of unsaved work. Raises `BlocksError` and `OSError`."""
        diagram = load_blocks(self.path) if self.path.is_file() else Diagram()
        copy = autosave_path(self.path)
        if copy.is_file() and not self.read_only:
            when = datetime.fromtimestamp(copy.stat().st_mtime).strftime("%Y-%m-%d %H:%M")
            answer = self.ask_restore(when)
            if answer == "restore":
                try:
                    kept = load_blocks(copy)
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
        self.diagram = diagram
        self.canvas.show_diagram(diagram, selected)
        self._selection()
        problems = diagram.check()
        errors = sum(p.severity == "error" for p in problems)
        self.counts.setText(S.BLK_PROBLEMS.format(errors=errors, warnings=len(problems) - errors))

    def _selection(self) -> None:
        self.properties.fill()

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

        name = self.diagram.free_name(block_edit.NEW_NAMES[kind])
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
            out = write_drawing(self.diagram, target)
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
        image = QImage.fromData(png(self.diagram))
        if image.isNull():
            return False
        QGuiApplication.clipboard().setImage(image)
        self.show_message(S.BLK_COPIED_PICTURE)
        return True

    # ---- the check -------------------------------------------------------------------------
    def check_text(self) -> str:
        """The problems of the diagram, then the harnesses of the folder against it."""
        library = self.library_devices() if self.diagram.library_links() else None
        problems = self.diagram.check(library or None)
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
