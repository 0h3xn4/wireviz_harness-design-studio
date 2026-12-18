# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The main window of the Workbench.

One toolbar (file name and saved state, Undo, Redo, Check, Export, Add connector, Add splice,
Solder joint, Wire, Connect pins, Block diagram), the tabs (System, Harness, Wires, Pin matrix,
Preview), the Inspector on the right and a one-line status bar. Undo and Redo show their icon
only. On the System tab the toolbar keeps Undo, Redo and Check (they act on the diagram there)
and steps the harness tools, Export and Block diagram aside (POL-01). The System tab
(`hds.gui.system_tab`) shows the block diagram of the project as the canvas of the harness work.
Insert > Connector library opens the library window
(`hds.gui.library_window`), Insert > Devices the devices of the library (`hds.gui.device_window`).
File > New (and "New harness…" of the start card) asks for the kind of the new harness in one
small dialog. Insert > Split wire at a splice (also in the menu of a wire on the canvas and of the
Wires tab) cuts the selected wire at a new splice and selects it, so that the Inspector shows
its termination. Edit > Copy, Cut and Paste (Ctrl+C, Ctrl+X, Ctrl+V on the canvas) copy the
selected connectors through the system clipboard (`hds.clipboard.copy_items`, `paste_items`); Insert
> Group into one cable, Group into a bundle and Ungroup cable (also in the menu of a wire) call
`group_wires` and `ungroup_cable`; Insert > Add solder joint… asks for the number of inputs. The
window always starts with an empty document; it opens a file only when the person asks (File >
Open, File > Open example…, a file of File > Open recent or of the start card, or a file name on
the command line). File > Import reads the harness files and the part templates of the tool
format (`hds.gui.tool_import_gui`); a fourth tab, Pin matrix (after Wires), is the quick review
table (`hds.gui.pin_matrix_tab`). The look (colours, fonts, icons) comes from `hds.gui.theme` and
`hds.gui.icons`.

Design > Check against ICD… asks for an ICD wire list or KiCad netlist and compares the harness
with it in a read-only window (`hds.gui.dialogs.IcdDialog`, the logic of `verify --against`); it
stores nothing and remembers no path.

More on the Harness tab: the Show box (`hds.gui.lookup` filter options) fades what one pin role,
connector or cable does not use; Edit > Find and Show in the Check window select an item and
scroll to it. The status bar shows the author of the last Git commit of the folder of the file
(`hds.git_author`, read from `.git` without Git and without the network).

A file that cannot be written opens read-only: the title says so, and Save is Save as.

File safety (`hds.files`): an open file has a lock file next to it, so a second Workbench that
opens it asks first. When the window comes back to the front and the file changed on disk, the
window asks to reload it; a save over a changed file asks too. Work that is not saved goes into
an autosave copy next to the file once a minute; the window offers that copy when the person
opens the file again (never at start-up: the window always starts empty). Work on a harness
without a file name goes into a copy in the settings folder (`hds.gui.untitled`); the start card
offers a copy that a Workbench left behind (Restore or Delete copy), and the window stays empty
until the person chooses.

The block diagram of the project is drawn, changed and used on the System tab
(`hds.gui.system_tab`, `hds.gui.block_editor`), in this window: there is no second window and no
Save for it (every change is written at once). Block diagram on the toolbar (also on the start
card, in the File menu and Ctrl+Shift+B) shows the System tab of the folder of the open harness,
with the interfaces that the harness implements selected; with no harness open, the person
chooses the project folder. Its tooltip says what a click shows. While the System tab shows,
Undo, Redo, Cut, Copy, Paste, Delete, Select all, Zoom and Check of the Workbench (and their
keys) act on the diagram, the Inspector of the harness steps aside for the Properties of the
diagram, and the Diagram menu has the actions of the diagram. Open project… of the System tab,
File > Open, Open recent and a file name on the command line open the project of a
`system.blocks.yaml` on the System tab (`open_project`); the recent list keeps the block diagrams
that were opened, and opening a harness whose folder has a diagram says so.

The start card on the empty Harness tab is the home screen (`hds.gui.start_card`): the recent
files first (Enter opens the last work), New harness…, Open… and Block diagram…, the example at
first start. File > Close (Ctrl+W) closes the harness and goes back to it; the Inspector steps
aside while it shows.

The window title names the folder of the file too (two copies of one file look different), and
View > Zoom in, Zoom out and Fit to window zoom the canvas (or the diagram of the Preview tab)."""

from __future__ import annotations

import contextlib
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Literal

from PySide6.QtCore import QEvent, QObject, QPointF, QRectF, QSize, QStandardPaths, Qt, QTimer
from PySide6.QtGui import (
    QAction,
    QCloseEvent,
    QGuiApplication,
    QKeySequence,
    QPainter,
    QPaintEvent,
    QResizeEvent,
    QShortcut,
    QShowEvent,
    QUndoStack,
)
from PySide6.QtWidgets import (
    QAbstractItemDelegate,
    QAbstractItemView,
    QAbstractSpinBox,
    QApplication,
    QComboBox,
    QFileDialog,
    QGraphicsView,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QSplitter,
    QStackedWidget,
    QStyle,
    QStyleOptionToolButton,
    QTabWidget,
    QTextEdit,
    QToolBar,
    QToolButton,
    QWidget,
)

from hds import project_rename
from hds.adapter import HarnessError, ToolFormatError, config_for
from hds.blocks import FILE_NAME as BLOCKS_FILE
from hds.blocks import BlocksError, Diagram, blocks_path, load_blocks
from hds.clipboard import CLIPBOARD_MARK, copy_items, paste_items
from hds.config import ConfigError, project_types, reviewed_parts, role_map
from hds.example_copy import Example, ExampleError, copy_example, list_examples
from hds.files import FileLock, LockInfo, disk_message
from hds.git_author import last_author
from hds.gui import graphviz_check, tool_import_gui, untitled
from hds.gui import strings as S
from hds.gui.a11y import name_controls
from hds.gui.appicon import app_icon
from hds.gui.block_editor import BlockEditor
from hds.gui.carry_dialog import ask_carry, files_text
from hds.gui.command_search import CommandSearch
from hds.gui.commands import EDIT_ERRORS, DocStore, cable_id, conn_id, split_id, wire_id
from hds.gui.device_window import DeviceWindow
from hds.gui.dialogs import (
    BLOCK_STEP,
    AddConnectorDialog,
    CheckDialog,
    ConfigDialog,
    Dialog,
    ExportDialog,
    IcdDialog,
    ProjectReportDialog,
    TextDialog,
    about_text,
    ask_icd_file,
    config_line,
    place_new,
)
from hds.gui.edit_dialogs import (
    FIND_DIAGRAM,
    FIND_HARNESS,
    FIND_NO_DIAGRAM,
    ConnectDialog,
    ConnectPinsDialog,
    ExampleDialog,
    FindDialog,
    JointDialog,
    NewHarnessDialog,
)
from hds.gui.harness_canvas import (
    GAP,
    HarnessCanvas,
    free_offset,
    row_shapes,
    shapes_rect,
)
from hds.gui.icons import icon
from hds.gui.inspector import Inspector, set_connector_meta, set_harness_meta
from hds.gui.library_window import LibraryWindow
from hds.gui.lookup import FilterOption, Found, filter_options
from hds.gui.pin_matrix_tab import PinMatrixTab
from hds.gui.pin_table import PinTableDialog
from hds.gui.preview_pane import ZOOM_KEYS, PreviewPane
from hds.gui.recent import RecentFiles
from hds.gui.start_card import OPEN_ERRORS, StartCard, recent_name, recent_text
from hds.gui.status_fields import StatusFields
from hds.gui.system_tab import SystemTab
from hds.gui.theme import current_theme, mark
from hds.gui.wires_table import WiresTable
from hds.meta import MetaError, Point, meta_path_for
from hds.signal_names import BUILT_IN, Naming, naming_of
from hds.vocabulary import SHIPPED, Types
from hds.yaml_writer import DocError, GroupedPart, HarnessDoc, grouped_part_data, rename_reqs

FILE_FILTER = S.FILE_FILTER
OPEN_FILTER = S.OPEN_FILTER  # File > Open: a harness or the block diagram of a project

Answer = Literal["save", "discard", "cancel"]
RestoreAnswer = Literal["restore", "delete", "keep"]

#: Write a lock file next to each open file. (The GUI tests switch it off for the shared fixtures.)
LOCK_FILES = True
#: The time from the first change that is not saved to its autosave copy.
AUTOSAVE_MS = 60_000
#: When the start card asks whether Graphviz is there: after the window shows, not before.
GRAPHVIZ_CHECK_MS = 300
#: The example that the first start offers (a complete project).
SAMPLE_EXAMPLE = "flatsat"

# action -> icon (hds.gui.icons)
ACTION_ICONS = {
    "new": "new",
    "open": "open",
    "save": "save",
    "save_as": "save-as",
    "export": "export",
    "close": "close",
    "quit": "quit",
    "undo": "undo",
    "redo": "redo",
    "add_connector": "connector",
    "add_splice": "splice",
    "library": "library",
    "wire": "wire",
    "delete": "delete",
    "select_all": "select-all",
    "check": "check",
    "check_icd": "wires",  # a check against a wire list
    "config": "config",
    "types": "types",
    "standards": "standards",
    "help": "help",
    "about": "info",
    "open_example": "example",
    "open_recent": "recent",
    "find": "search",
    "find_command": "command",
    "connect_signals": "connect",
    "connect_pins": "connect-pins",
    "zoom_in": "zoom-in",
    "zoom_out": "zoom-out",
    "fit": "fit",
    "devices": "devices",
    "save_device": "save-device",
    "requirements": "requirements",
    "split_wire": "split",
    "copy": "copy",
    "cut": "cut",
    "paste": "paste",
    "add_solder_joint": "joint",
    "group_cable": "cable",
    "group_bundle": "bundle",
    "ungroup_cable": "ungroup",
    "import": "import",
    "import_tool": "import-tool",
    "import_templates": "templates",
    "block_diagram": "blocks",
    "project_report": "report",
    # View > a tab (R35): the icon of the tab
    "tab_system": "blocks",
    "tab_harness": "harness",
    "tab_wires": "wires",
    "tab_pin_matrix": "pin_matrix",
    "tab_preview": "preview",
}
TAB_ICONS = ("harness", "wires", "pin_matrix", "preview")
#: The actions of View that show each tab, in the order of the tabs (Ctrl+1 to Ctrl+5, R35)
TAB_ACTIONS = ("tab_system", "tab_harness", "tab_wires", "tab_pin_matrix", "tab_preview")
_WATCHED = "hds_status_watch"  # a view whose zoom and keys the status bar follows
#: The toolbar from left to right (None: a separator). Undo and Redo show their icon only (known
#: by their icon; the tooltip names what they undo): a pair, never one with a text and one
#: without (POL-02). Undo, Redo and Check stay in their place on every tab.
TOOLBAR: tuple[str | None, ...] = (
    "undo",
    "redo",
    None,
    "check",
    "export",
    None,
    "add_connector",
    "add_splice",
    "add_solder_joint",
    "wire",
    "connect_pins",
    None,
    "block_diagram",
)
ICON_ONLY_TOOLS = ("undo", "redo")

#: The windows (keys of `MainWindow.dialogs`) whose buttons make harness changes: Ctrl+Z and
#: Ctrl+Shift+Z there undo and redo the harness (`MainWindow._harness_undo_keys`). The Pin table
#: and Check windows have these keys of their own. Types, Config and Standards are not here:
#: their changes are no harness edits, and Ctrl+Z there must not take one back unseen.
HARNESS_WINDOWS = frozenset(
    ("add_connector", "solder_joint", "connect", "connect_pins", "devices", "library")
)
#: The tools of the harness: the System tab does not show them (the diagram has its own toolbar
#: under the tabs, and two "Export" buttons that do different things would sit on one screen).
HARNESS_TOOLS = (
    "export",
    "add_connector",
    "add_splice",
    "add_solder_joint",
    "wire",
    "connect_pins",
    "block_diagram",
)
#: The toolbar buttons that show their icon only when the toolbar is too narrow for all texts, in
#: the order they lose their text: the least needed first.
COMPACT_TOOLS = ("add_splice", "add_solder_joint", "connect_pins", "block_diagram")


def _tool_width(button: QToolButton, text: bool) -> int:
    """The width `button.sizeHint()` has with its text beside the icon, or with its icon only
    (the computation of `QToolButton::sizeHint`), whatever it shows now."""
    opt = QStyleOptionToolButton()
    button.initStyleOption(opt)
    width = opt.iconSize.width()
    height = opt.iconSize.height()
    if text:
        fm = button.fontMetrics()
        size = fm.size(Qt.TextFlag.TextShowMnemonic, button.text())
        width += 4 + size.width() + 2 * fm.horizontalAdvance(" ")
        height = max(height, size.height())
        opt.toolButtonStyle = Qt.ToolButtonStyle.ToolButtonTextBesideIcon
    else:
        opt.toolButtonStyle = Qt.ToolButtonStyle.ToolButtonIconOnly
        opt.text = ""
    hint = button.style().sizeFromContents(
        QStyle.ContentsType.CT_ToolButton, opt, QSize(width, height), button
    )
    return hint.width()


def folder_text(path: Path) -> str:
    """The last two folders of the folder of `path` (`projB/rev_B`), or its one folder."""
    folder = path.resolve().parent if not path.is_absolute() else path.parent
    parts = [p for p in folder.parts[-2:] if p not in (folder.anchor, "")]
    return "/".join(parts) if parts else str(folder)


class FileLabel(QLabel):
    """The file name at the left of the toolbar. It gives way to the buttons: when the toolbar
    is too narrow for both (a long name at a large text size), the name is shortened in the
    middle with "…". `text()` is the whole name; the tooltip and the window title show it too."""

    MIN_CHARS = 8  # the shortest name shown

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.room = 0  # the width the toolbar leaves for the name (0: no limit)

    def minimumSizeHint(self) -> QSize:
        m = self.contentsMargins()
        width = self.fontMetrics().averageCharWidth() * self.MIN_CHARS + m.left() + m.right()
        return QSize(width, super().minimumSizeHint().height())

    def sizeHint(self) -> QSize:
        hint = super().sizeHint()
        if self.room > 0:
            hint.setWidth(max(min(hint.width(), self.room), self.minimumSizeHint().width()))
        return hint

    def shown_text(self) -> str:
        """The name as it is drawn: whole, or shortened in the middle to the width."""
        width = self.contentsRect().width()
        return self.fontMetrics().elidedText(self.text(), Qt.TextElideMode.ElideMiddle, width)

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


class FilterBox(QWidget):
    """The Show box at the right of the tab bar: its label and its choice. Its label gives way
    when the tabs have no room for it (a large text size); the choice keeps its accessible name
    and tooltip."""

    def __init__(self, label: QLabel, choice: QComboBox, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.label, self.choice = label, choice
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, current_theme().space(4), 0)
        row.addWidget(label)
        row.addWidget(choice)

    def width_for(self, with_label: bool) -> int:
        layout = self.layout()
        assert layout is not None
        m = layout.contentsMargins()
        width = self.choice.sizeHint().width() + m.left() + m.right()
        if with_label:
            width += self.label.sizeHint().width() + layout.spacing()
        return width


class Tabs(QTabWidget):
    """The tabs. They are at least as wide as the tab bar and the Show box at its right (its
    choice at least), so the box never covers a tab (a large text size gives the Inspector more
    room)."""

    def minimumSizeHint(self) -> QSize:
        hint = super().minimumSizeHint()
        corner = self.cornerWidget(Qt.Corner.TopRightCorner)
        if corner is None or corner.isHidden():
            return hint
        width = corner.width_for(False) if isinstance(corner, FilterBox) else 0
        need = self.tabBar().sizeHint().width() + (width or corner.sizeHint().width())
        return QSize(max(hint.width(), need), hint.height())

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self.fit_corner()

    def fit_corner(self) -> None:
        """Show the label of the Show box when the tabs have room for it."""
        corner = self.cornerWidget(Qt.Corner.TopRightCorner)
        if isinstance(corner, FilterBox):
            room = self.width() - self.tabBar().sizeHint().width()
            fits = room >= corner.width_for(True)
            if corner.label.isVisibleTo(corner) != fits:
                corner.label.setVisible(fits)
            if corner.isVisible() and corner.width() != corner.sizeHint().width():
                # the tabs place the box again at its new width (the Inspector came back
                # beside the start card and made the tabs narrower)
                QApplication.sendEvent(self, QEvent(QEvent.Type.LayoutRequest))


def documents_folder() -> Path:
    """The Documents folder of the person (their home folder when the system names none)."""
    where = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)
    return Path(where) if where else Path.home()


def _count(n: int, one: str, many: str) -> str:
    """`one` for 1, else `many` with `n` ("1 connector", "2 connectors"; UX-CANVAS-08)."""
    return one if n == 1 else many.format(n=n)


class MainWindow(QMainWindow):
    def __init__(self, store: DocStore | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.store = store if store is not None else DocStore(self)
        self.config_dir: Path | None = None
        self._parts_kind: str | None = None  # the harness kind of `parts` and `roles`
        self.error_box: QMessageBox | None = None  # the last failed Open or Save (not modal)
        self._message_fresh = False  # a message of the action that runs now (see `_edited`)
        self.dialogs: dict[str, Dialog] = {}
        # the project folder of a new harness made from the block diagram (R26), until it is saved
        self.new_folder: Path | None = None
        # the file that Save As suggests for a new harness made by an import, until it is saved
        self.save_hint: Path | None = None
        self.actions_: dict[str, QAction] = {}
        self.lock: FileLock | None = None
        self.parts: dict[str, dict[str, object]] = {}
        # the block types, models, interface types and harness kinds of the config folder
        self.types: Types = SHIPPED
        self.roles: dict[str, str] = {}  # the reviewed role_map of naming.json (REQ-GUI-19)
        self.recent = RecentFiles(self)
        self._git_path: Path | None = None
        self._git_author: str | None = None
        self._checking_disk = False
        self._shown = False  # the first show gives the focus to the start card
        # the text of the last Copy and the places of its blocks: Paste puts the new blocks
        # near them
        self._copied: tuple[str, list[QRectF]] | None = None
        self.autosave_timer = QTimer(self)
        self.autosave_timer.setSingleShot(True)
        self.autosave_timer.setInterval(AUTOSAVE_MS)
        self.autosave_timer.timeout.connect(self.autosave_now)
        self.untitled = untitled.UntitledAutosave()  # the copy of work without a file name

        self.canvas = HarnessCanvas(self.store)
        self.wires = WiresTable(self.store, config_dir=lambda: self.config_dir)
        self.preview = PreviewPane(self.store)
        self.pin_matrix = PinMatrixTab(self.store)
        self.inspector = Inspector(
            self.store,
            parts=lambda: self.parts,
            roles=lambda: self.roles,
            diagram=self.project_diagram,
            types=lambda: self.types,
        )
        self.start_card = StartCard()
        self.harness_page = QStackedWidget()
        self.harness_page.addWidget(self.start_card)
        self.harness_page.addWidget(self.canvas)
        self.tabs = Tabs()
        self.tabs.setDocumentMode(True)
        self.tabs.tabBar().setAccessibleName(S.TAB_BAR)
        for page, label, name in zip(
            (self.harness_page, self.wires, self.pin_matrix, self.preview),
            S.TABS,
            TAB_ICONS,
            strict=True,
        ):
            self.tabs.addTab(page, icon(name), label)
        # the System tab first: the block diagram of the project, the canvas of the harness work
        self.system = SystemTab(
            config_folder=lambda: self.config_dir, types=lambda: self.types, lock_files=LOCK_FILES
        )
        self.tabs.insertTab(0, self.system, icon("blocks"), S.SYS_TAB)
        self.tabs.setTabToolTip(0, S.SYS_TAB_TIP)
        self.tabs.setCurrentWidget(self.harness_page)  # the window starts empty (rule 7)
        self.tabs.currentChanged.connect(self._tab_changed)
        self._make_filter()
        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.addWidget(self.tabs)
        self.splitter.addWidget(self.inspector)
        self.splitter.setStretchFactor(0, 1)
        self.splitter.setStretchFactor(1, 0)
        self.splitter.setSizes([960, 340])  # room for the values of the Inspector (VIS-11)
        self.setCentralWidget(self.splitter)

        self._make_actions()
        self._make_menus()
        self._make_toolbar()
        self.statusBar().setSizeGripEnabled(False)
        # mode, selection and zoom, always in view (POL-06)
        self.status_fields = StatusFields()
        self.statusBar().addPermanentWidget(self.status_fields)
        self.git_label = QLabel()
        self.git_label.setObjectName("git_author")
        mark(self.git_label, "muted")
        self.statusBar().addPermanentWidget(self.git_label)
        self.setWindowIcon(app_icon())

        card = self.start_card
        card.open_button.clicked.connect(lambda: self.open_file())
        card.new_button.clicked.connect(self.ask_new)
        card.blocks_button.clicked.connect(lambda: self.open_project())
        card.example_button.clicked.connect(self.show_examples)
        card.help_button.clicked.connect(self.show_getting_started)
        card.sample_button.clicked.connect(lambda: self.open_sample())
        card.pin_requested.connect(self.pin_recent)
        card.remove_requested.connect(self.remove_recent)
        card.clear_requested.connect(self.recent.clear)
        self.system.open_harness_requested.connect(self.open_file)
        self.system.new_harness_requested.connect(self.new_harness_from_links)
        self.system.implement_requested.connect(self.implement_interfaces)
        self.system.types_written.connect(self.types_written)
        self.system.sidecars_written.connect(self.sidecars_followed)
        self.system.choose_requested.connect(lambda: self.open_project())
        self.system.create_requested.connect(lambda: self.create_project_diagram())
        self.system.editor_changed.connect(self._update_state)
        self.system.diagram_created.connect(self._remember_diagram)
        self.system.message.connect(self.show_message)
        self.store.path_changed.connect(self._update_system)
        self.start_card.recent_list.itemActivated.connect(self._open_recent_item)
        self.start_card.recent_list.itemClicked.connect(self._open_recent_item)
        self.start_card.restore_button.clicked.connect(self.restore_untitled)
        self.start_card.delete_kept_button.clicked.connect(self.delete_untitled)
        self.recent.changed.connect(self._update_recent)
        self.store.changed.connect(self._update_state)
        self.store.changed.connect(self._start_autosave)
        self.store.path_changed.connect(self._update_title)
        self.store.message.connect(self.show_message)
        self.store.changed.connect(self._edited)
        self.store.changed.connect(self._fill_filter)
        self.inspector.pin_table_requested.connect(self.show_pin_table)
        self.inspector.diagram_requested.connect(self.show_in_block_diagram)
        self.inspector.connector_renamed.connect(self.connector_renamed)
        self.store.path_changed.connect(self._tell_system)
        self.store.changed.connect(self._update_block_action)
        self.store.path_changed.connect(self._update_block_action)
        self.pin_matrix.show_items.connect(self.show_items)
        self.store.selection_changed.connect(lambda _s: self._update_status_fields())
        self.store.restored.connect(self._reveal_restored)
        self.canvas.wire_mode_changed.connect(lambda _on: self._update_status_fields())
        self.system.editor_changed.connect(self._watch_editor)
        self._watch_view(self.canvas)
        self._watch_view(self.preview.svg_widget)
        # the menu of the Wires tab and of a wire on the canvas (right click)
        self.wires.view.setContextMenuPolicy(Qt.ContextMenuPolicy.ActionsContextMenu)
        self.wires.view.addAction(self.actions_["connect_pins"])
        self.wires.view.addAction(self.actions_["split_wire"])
        group = ("group_cable", "group_bundle", "ungroup_cable")
        for key in group:
            self.wires.view.addAction(self.actions_[key])
        self.wires.paste_items = self.paste_text  # a paste of copied connectors in the table
        self.canvas.wire_actions = [self.actions_[k] for k in ("split_wire", *group)]
        self.canvas.block_actions = [
            self.actions_[k] for k in ("connect_pins", "copy", "cut", "save_device")
        ]
        self._update_recent()
        self._update_kept()
        sample = self.sample_example()
        card.set_sample(sample.about if sample is not None else None)
        # Graphviz can stop the work (Preview, Export): asked once the window shows
        QTimer.singleShot(GRAPHVIZ_CHECK_MS, self, self.check_graphviz)
        self._update_state()
        self._update_title()
        self._update_block_action()
        self.menuBar().setAccessibleName(S.MENU_BAR)
        name_controls(self)

    # ---- actions ----------------------------------------------------------------------------
    def _action(
        self,
        key: str,
        slot: Callable[[], object],
        shortcut: QKeySequence.StandardKey | str | None = None,
    ) -> QAction:
        """The action `key`; its text and tooltip are those of `S.ACTIONS`."""
        text, tip = S.ACTIONS[key]
        act = QAction(text, self)
        act.setObjectName(f"action_{key}")
        if shortcut is not None:
            act.setShortcut(QKeySequence(shortcut))
        if tip:  # a tooltip only: a status tip would erase the message of the status bar
            act.setToolTip(tip)
        act.triggered.connect(lambda _checked=False: slot())
        if key in ACTION_ICONS:
            act.setIcon(icon(ACTION_ICONS[key]))
        self.actions_[key] = act
        return act

    def _make_actions(self) -> None:
        sk = QKeySequence.StandardKey
        a = self._action
        a("new", self.ask_new, sk.New)
        a("open", lambda: self.open_file(), sk.Open)
        a("open_example", self.show_examples)
        a("block_diagram", self.open_project_diagram, "Ctrl+Shift+B")
        a("save", self.save, sk.Save)
        a("save_as", lambda: self.save_as(), sk.SaveAs)
        a("export", self.show_export, "Ctrl+E")
        a("project_report", self.show_project_report)
        a("close", self.close_harness, sk.Close)
        a("quit", self.close, sk.Quit)
        a("undo", self.undo, sk.Undo)
        a("redo", self.redo, sk.Redo)
        a("add_connector", self.add_connector, "Ctrl+K")
        a("add_splice", self.add_splice, "Ctrl+J")
        a("add_solder_joint", self.ask_solder_joint)
        a("split_wire", self.split_wire)
        a("library", self.show_library, "Ctrl+L")
        a("devices", self.show_devices)
        a("save_device", lambda: self.save_as_device())
        wire = a("wire", self.start_wire, "W")
        # one key without a modifier: it acts on the canvas only, so that W can be typed in a
        # table cell or a field
        wire.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self.canvas.addAction(wire)
        # the button is pressed while wire mode is on: the mode is always visible (UX-CANVAS-03)
        wire.setCheckable(True)
        self.canvas.wire_mode_changed.connect(wire.setChecked)
        a("connect_signals", self.connect_by_signals)
        a("connect_pins", lambda: self.connect_pins())
        # Ctrl+G: the usual key of Group; it acts on the wires selected on the canvas or in the
        # Wires tab (two at least, else the status bar says so)
        a("group_cable", lambda: self.group_wires(bundle=False), "Ctrl+G")
        a("group_bundle", lambda: self.group_wires(bundle=True))
        a("ungroup_cable", self.ungroup_cable)
        # Copy, Cut and Paste: the keys act on the canvas only (and on what it holds); in a
        # text field or a table they keep their normal meaning
        for key, slot, keys in (
            ("copy", self.copy, sk.Copy),
            ("cut", self.cut, sk.Cut),
            ("paste", self.paste, sk.Paste),
        ):
            act = a(key, slot, keys)
            act.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            self.canvas.addAction(act)
            self.system.addAction(act)  # the block diagram of the System tab
        a("find", self.show_find, sk.Find)
        a("find_command", self.show_command_search, "Ctrl+Shift+P")
        a("delete", self.delete_selection, sk.Delete)
        a("select_all", self.select_all, sk.SelectAll)
        # zoom and fit of the canvas, from the keyboard too (AUD-60)
        zoom_in = a("zoom_in", lambda: self.zoom("in"), ZOOM_KEYS["zoom_in"])
        # Ctrl+= too: the + of many keyboards needs Shift
        zoom_in.setShortcuts([QKeySequence(ZOOM_KEYS["zoom_in"]), QKeySequence("Ctrl+=")])
        a("zoom_out", lambda: self.zoom("out"), ZOOM_KEYS["zoom_out"])
        a("fit", lambda: self.zoom("fit"), ZOOM_KEYS["fit"])
        self._make_tab_actions()
        a("check", self.show_check, "Ctrl+R")
        a("check_icd", lambda: self.check_icd())
        a("config", self.show_config)
        a("types", lambda: self.show_types())
        a("standards", lambda: self.show_standards())
        a("requirements", lambda: self.show_requirements())
        a("help", self.show_getting_started, sk.HelpContents)
        a("about", self.show_about)
        a("import_tool", lambda: tool_import_gui.import_harness(self))
        a("import_templates", lambda: tool_import_gui.import_templates(self))
        self.import_menu = QMenu(S.MENU_IMPORT, self)
        self.import_menu.setObjectName("menu_import")
        for key in ("import_tool", "import_templates"):
            self.import_menu.addAction(self.actions_[key])
        imports = self.import_menu.menuAction()
        imports.setObjectName("action_import")
        imports.setIcon(icon(ACTION_ICONS["import"]))
        self.actions_["import"] = imports
        self.recent_menu = QMenu(S.OPEN_RECENT, self)
        self.recent_menu.setObjectName("menu_open_recent")
        recent = self.recent_menu.menuAction()
        recent.setObjectName("action_open_recent")
        recent.setIcon(icon(ACTION_ICONS["open_recent"]))
        self.actions_["open_recent"] = recent
        stack = self.store.undo_stack
        for signal in (
            stack.canUndoChanged,
            stack.canRedoChanged,
            stack.undoTextChanged,
            stack.redoTextChanged,
        ):
            signal.connect(lambda *_a: self._update_undo())
        self.diagram_menu = QMenu(S.MENU_DIAGRAM, self)
        self.diagram_menu.setObjectName("menu_diagram")
        self.diagram_menu.aboutToShow.connect(self._fill_diagram_menu)

    def _make_tab_actions(self) -> None:
        """View > System, Harness, Wires, Pin matrix and Preview, with Ctrl+1 to Ctrl+5 in the
        order of the tabs (roadmap R35, REQ-REACH-02 of 5.3): a tab can be reached from the
        menu bar, by a key and by Find command, not only by a click on the tab bar. The text and
        the icon are those of the tab, so a renamed tab renames its entry."""
        for n, key in zip(range(self.tabs.count()), TAB_ACTIONS, strict=True):
            page = self.tabs.widget(n)
            label = self.tabs.tabText(n)
            act = QAction(icon(ACTION_ICONS[key]), label, self)
            act.setObjectName(f"action_{key}")
            act.setShortcut(QKeySequence(f"Ctrl+{n + 1}"))
            act.setToolTip(S.TAB_ACTION_TIP.format(tab=label.replace("&", "")))
            act.triggered.connect(lambda _checked=False, p=page: self.go_to_tab(p))
            self.actions_[key] = act

    def go_to_tab(self, page: QWidget) -> None:
        """Show the tab `page` and put the keyboard focus into it (the canvas, the table, the
        diagram), so that the next key acts there and not on the tab bar (UX-CANVAS-01)."""
        self.tabs.setCurrentWidget(page)
        target: QWidget | None = None
        if page is self.system:
            canvas = self.system.canvas
            target = canvas if canvas is not None else self.system.note_button
        elif page is self.harness_page:
            if self.harness_page.currentWidget() is self.canvas:
                target = self.canvas
            elif not self.start_card.focus_first():
                target = self.start_card
        elif page is self.wires:
            target = self.wires.view
        elif page is self.pin_matrix:
            target = self.pin_matrix.view
        elif page is self.preview:
            target = self.preview.svg_widget
        if target is None or not target.isVisible():
            target = page  # the Preview while it draws: it passes the focus on when it shows
        target.setFocus(Qt.FocusReason.ShortcutFocusReason)

    def _make_menus(self) -> None:
        bar = self.menuBar()
        groups: dict[str, list[str | None]] = {
            S.MENU_FILE: [
                "new",
                "open",
                "open_example",
                "open_recent",
                "import",
                "block_diagram",
                "close",
                "save",
                "save_as",
                "export",
                "project_report",
                None,
                "quit",
            ],
            # Edit: change what is there; Insert: add parts and wires; View: the zoom (POL-09,
            # Burki's choice 2026-12-16). The keys are the same in every menu.
            S.MENU_EDIT: [
                "undo",
                "redo",
                None,
                "cut",
                "copy",
                "paste",
                "delete",
                None,
                "select_all",
                "find",
            ],
            S.MENU_INSERT: [
                "add_connector",
                "add_splice",
                "add_solder_joint",
                None,
                "library",
                "devices",
                "save_device",
                None,
                "wire",
                "connect_signals",
                "connect_pins",
                None,
                "split_wire",
                "group_cable",
                "group_bundle",
                "ungroup_cable",
            ],
            # View: each tab (Ctrl+1 to Ctrl+5), then the zoom (R35, REQ-REACH-02)
            S.MENU_VIEW: [*TAB_ACTIONS, None, "zoom_in", "zoom_out", "fit"],
            S.MENU_DESIGN: ["check", "check_icd", "config", "types", "standards", "requirements"],
            S.MENU_HELP: ["find_command", None, "help", "about"],
        }
        for title, keys in groups.items():
            if title == S.MENU_HELP:  # the block diagram of the System tab before Help
                bar.addMenu(self.diagram_menu)
            menu = bar.addMenu(title)
            for key in keys:
                if key is None:
                    menu.addSeparator()
                else:
                    menu.addAction(self.actions_[key])
        self.actions_["check"].setText(S.CHECK_MENU)
        self.actions_["check"].setIconText(S.CHECK_ICON_TEXT)

    def _make_toolbar(self) -> None:
        bar = QToolBar(S.TOOLBAR)
        bar.setObjectName("main_toolbar")
        bar.setMovable(False)
        bar.setFloatable(False)
        bar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        theme = current_theme()
        self.file_label = FileLabel()
        self.file_label.setObjectName("file_label")
        self.file_label.setContentsMargins(theme.space(4), 0, theme.space(12), 0)
        mark(self.file_label, "heading")
        bar.addWidget(self.file_label)
        # the toolbar in its order; a separator is an action of the toolbar only
        self._tool_order: list[QAction] = []
        for key in TOOLBAR:
            act = bar.addSeparator() if key is None else self.actions_[key]
            if key is not None:
                bar.addAction(act)
            self._tool_order.append(act)
        self.actions_["export"].setIconText(S.EXPORT_ICON_TEXT)
        self.actions_["block_diagram"].setIconText(S.BLOCKS_ICON_TEXT)
        self.actions_["add_solder_joint"].setIconText(S.JOINT_ICON_TEXT)
        self.actions_["connect_pins"].setIconText(S.CONNECT_PINS_ICON_TEXT)
        for key in ICON_ONLY_TOOLS:
            button = bar.widgetForAction(self.actions_[key])
            if isinstance(button, QToolButton):
                button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        self.addToolBar(bar)
        self.toolbar = bar
        bar.installEventFilter(self)

    def _fit_tools_to_tab(self) -> None:
        """The harness tools on the harness tabs only (POL-01): on the System tab the toolbar
        keeps Undo, Redo and Check, which act on the diagram there. The actions stay in the
        menus and keep their keys; only their toolbar buttons step aside."""
        bar = getattr(self, "toolbar", None)
        if bar is None:
            return
        system = self.tabs.currentWidget() is self.system
        hidden = {self.actions_[k] for k in HARNESS_TOOLS} if system else set()
        shown = set(bar.actions())
        changed = False
        for act in self._tool_order:
            if act in hidden and act in shown:
                bar.removeAction(act)
                shown.discard(act)
                changed = True
        # from the right: the action after each one is in the toolbar when it goes in
        for i in range(len(self._tool_order) - 1, -1, -1):
            act = self._tool_order[i]
            if act.isSeparator() or act in hidden or act in shown:
                continue
            after = next((a for a in self._tool_order[i + 1 :] if a in shown), None)
            if after is None:
                bar.addAction(act)
            else:
                bar.insertAction(after, act)
            shown.add(act)
            changed = True
        # a separator shows when a button shows on each side of it
        groups: list[list[QAction]] = [[]]
        seps: list[QAction] = []
        for act in self._tool_order:
            if act.isSeparator():
                seps.append(act)
                groups.append([])
            else:
                groups[-1].append(act)
        for i, sep in enumerate(seps):
            left = any(a not in hidden for g in groups[: i + 1] for a in g)
            right = any(a not in hidden for g in groups[i + 1 :] for a in g)
            sep.setVisible(left and right)
        if changed:
            name_controls(bar)
            self._fit_file_label()

    # ---- the fields of the status bar (POL-06) --------------------------------------------------
    def _watch_view(self, view: QGraphicsView) -> None:
        """Follow the zoom of `view` (a repaint of its viewport after a zoom) and its keys
        (Esc ends a mode) for the fields of the status bar."""
        if view.property(_WATCHED):
            return
        view.setProperty(_WATCHED, True)
        view.viewport().setProperty(_WATCHED, True)
        view.viewport().installEventFilter(self)
        view.installEventFilter(self)

    def _watch_editor(self) -> None:
        editor = self.system.editor
        if editor is not None and not editor.canvas.property(_WATCHED):
            self._watch_view(editor.canvas)
            editor.canvas.selection_changed.connect(lambda _k: self._update_status_fields())
            editor.actions_["link"].toggled.connect(lambda _on: self._update_status_fields())
        self._update_status_fields()

    def _update_status_fields(self) -> None:
        """The mode, the selection and the zoom of the tab that shows."""
        fields = getattr(self, "status_fields", None)
        if fields is None:
            return
        page = self.tabs.currentWidget()
        editor = self.diagram_editor()
        if editor is not None:
            blocks = editor.canvas
            fields.set_mode(S.MODE_LINK if blocks.link_mode else "")
            fields.set_selection(blocks.selected)
            fields.set_zoom(blocks.transform().m11())
            return
        empty = self.store.is_empty
        on_canvas = page is self.harness_page and not empty
        fields.set_mode(S.MODE_WIRE if on_canvas and self.canvas.wire_mode else "")
        fields.set_selection([] if empty or page is self.system else self.store.selection)
        if on_canvas:
            fields.set_zoom(self.canvas.transform().m11())
        elif page is self.preview and self.preview.svg_widget.isVisible():
            fields.set_zoom(self.preview.svg_widget.transform().m11())
        else:
            fields.set_zoom(None)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if watched.property(_WATCHED) and event.type() in (
            QEvent.Type.Paint,
            QEvent.Type.KeyPress,
            QEvent.Type.Show,
        ):
            # after the event: a zoom repaints, Esc ends a mode
            QTimer.singleShot(0, self._update_status_fields)
        if watched is getattr(self, "toolbar", None) and event.type() in (
            QEvent.Type.Resize,
            QEvent.Type.LayoutRequest,
            QEvent.Type.FontChange,
        ):
            self._fit_file_label()
        return super().eventFilter(watched, event)

    def _fit_file_label(self) -> int:
        """Leave the buttons of the toolbar their whole width; the file name gets the rest.
        When the buttons with their texts leave the name less than its whole width (a long name,
        a large text size, a small screen), the buttons of `COMPACT_TOOLS` but the last show
        their icon only, one after the other in that order, until the name fits; when even its
        shortest width does not fit, the last one too (the tooltip and the accessible name keep
        the text). Returns the width for the name."""
        bar = self.toolbar
        layout = bar.layout()
        if layout is None:
            return 0
        style = bar.style()
        m = layout.contentsMargins()
        fixed = layout.spacing() * len(bar.actions()) + m.left() + m.right()
        fixed += style.pixelMetric(QStyle.PixelMetric.PM_ToolBarExtensionExtent, None, bar)
        fixed += 2 * style.pixelMetric(QStyle.PixelMetric.PM_ToolBarFrameWidth, None, bar)
        compact = [
            b
            for k in COMPACT_TOOLS
            if isinstance(b := bar.widgetForAction(self.actions_[k]), QToolButton)
        ]
        # the width of each compact button with its text and with its icon only
        full = [_tool_width(b, text=True) for b in compact]
        bare = [_tool_width(b, text=False) for b in compact]
        others = sum(
            w.sizeHint().width()
            for a in bar.actions()
            if (w := bar.widgetForAction(a)) is not None
            and w is not self.file_label
            and w not in compact
        )
        room = bar.width() - fixed - others - sum(full)
        icon_only = 0  # how many of `compact` show their icon only
        # the whole file name first: all but the last of `compact` (Block diagram) may give their
        # text for it; then the shortest name: the last one too
        whole = QLabel.sizeHint(self.file_label).width()
        shortest = self.file_label.minimumSizeHint().width()
        for need, most in ((whole, len(compact) - 1), (shortest, len(compact))):
            while room < need and icon_only < most:
                room += full[icon_only] - bare[icon_only]
                icon_only += 1
        restyled = False
        for i, b in enumerate(compact):
            wanted = (
                Qt.ToolButtonStyle.ToolButtonIconOnly
                if i < icon_only
                else Qt.ToolButtonStyle.ToolButtonTextBesideIcon
            )
            if b.toolButtonStyle() != wanted:
                b.setToolButtonStyle(wanted)
                restyled = True
        used = fixed + sum(
            w.sizeHint().width()
            for a in bar.actions()
            if (w := bar.widgetForAction(a)) is not None and w is not self.file_label
        )
        room = max(bar.width() - used, 0)
        if room != self.file_label.room:
            self.file_label.room = room
            self.file_label.updateGeometry()
            restyled = True
        if restyled:  # place the buttons and the name now, not after more event passes
            layout.invalidate()
            layout.activate()
        return room

    def _make_filter(self) -> None:
        """The Show box at the right of the tab bar: all, a pin role, a connector or a cable."""
        label = QLabel(S.SHOW_LABEL)
        self.show_filter = QComboBox()
        self.show_filter.setObjectName("show_filter")
        self.show_filter.setAccessibleName(S.SHOW_LABEL)
        self.show_filter.setToolTip(S.SHOW_TIP)
        self.show_filter.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.show_filter.setMinimumContentsLength(10)
        label.setBuddy(self.show_filter)
        self.filter_box = FilterBox(label, self.show_filter)
        self.tabs.setCornerWidget(self.filter_box, Qt.Corner.TopRightCorner)
        self._options: list[FilterOption] = []
        self.show_filter.activated.connect(lambda i: self.set_filter(self._option(i)))
        self._fill_filter()

    def _option(self, index: int) -> FilterOption | None:
        return self._options[index - 1] if 0 < index <= len(self._options) else None

    def _fill_filter(self) -> None:
        current = self.canvas.filter
        options = filter_options(self.store.doc)
        if options == self._options and self.show_filter.count() == len(options) + 1:
            return  # the same choices: the box stays as it is (most edits)
        self._options = options
        self.show_filter.blockSignals(True)
        self.show_filter.clear()
        self.show_filter.addItem(S.SHOW_ALL)
        for option in self._options:
            self.show_filter.addItem(option.text)
        index = self._options.index(current) + 1 if current in self._options else 0
        self.show_filter.setCurrentIndex(index)
        self.show_filter.blockSignals(False)
        if index == 0 and current is not None:
            self.canvas.set_filter(None)

    def set_filter(self, option: FilterOption | None) -> None:
        """Show what `option` keeps on the canvas and fade the rest (None: all)."""
        self.canvas.set_filter(option)
        index = self._options.index(option) + 1 if option in self._options else 0
        self.show_filter.setCurrentIndex(index)
        self.show_message(
            S.SHOWING.format(what=option.text) if option is not None else S.SHOWING_ALL
        )

    # ---- state ------------------------------------------------------------------------------
    def _update_state(self, keep_tab_bar: bool = False) -> None:
        empty = self.store.is_empty
        home = self.harness_page.currentWidget() is self.start_card
        self.harness_page.setCurrentWidget(self.start_card if empty else self.canvas)
        if empty and not home:  # back on the start card (Close): Enter opens the last work
            held = self.focusWidget()
            if held is None or held is self.canvas or not held.isVisible():
                self.start_card.focus_first()
        for key in (
            "delete",
            "select_all",
            "wire",
            "check",
            "check_icd",
            "export",
            "find",
            "connect_signals",
            "split_wire",
            "group_cable",
            "group_bundle",
            "ungroup_cable",
            "copy",
            "cut",
            "zoom_in",
            "zoom_out",
            "fit",
        ):
            self.actions_[key].setEnabled(not empty)
        # Connect pins needs a connector to choose (AUD-58)
        self.actions_["connect_pins"].setEnabled(bool(self.store.doc.connectors))
        self.filter_box.setVisible(not empty and self.tabs.currentWidget() is self.harness_page)
        editor = self.diagram_editor()
        if editor is not None:  # the keys of the Workbench act on the diagram
            for key in ("delete", "select_all", "copy", "cut", "zoom_in", "zoom_out", "fit"):
                self.actions_[key].setEnabled(True)
            self.actions_["check"].setEnabled(True)
            self.actions_["find"].setEnabled(True)  # Find searches the diagram (R44)
        elif self.tabs.currentWidget() is self.system:
            for key in ("delete", "select_all", "copy", "cut", "zoom_in", "zoom_out", "fit"):
                self.actions_[key].setEnabled(False)
            self.actions_["find"].setEnabled(False)
        # the Properties of the diagram take the place of the Inspector of the harness; the
        # start card needs no Inspector (a calm home screen)
        current = self.tabs.currentWidget()
        self.inspector.setVisible(
            current is not self.system and not (empty and current is self.harness_page)
        )
        self._fit_tools_to_tab()
        self._update_status_fields()
        # the Diagram menu only while there is a diagram (an empty window stays small: rule 7)
        self.diagram_menu.menuAction().setVisible(self.system.editor is not None)
        self._update_undo()
        self.tabs.fit_corner()
        self._focus_canvas(keep_tab_bar)
        self._refresh_find()

    def diagram_editor(self) -> BlockEditor | None:
        """The block diagram editor when the System tab shows one (the keys act on it)."""
        if self.tabs.currentWidget() is not self.system:
            return None
        return self.system.editor

    def _update_undo(self) -> None:
        """Undo and Redo of the harness, or of the diagram while the System tab shows it."""
        with contextlib.suppress(RuntimeError):  # a stack that Qt is taking down at exit
            self._set_undo()

    def _set_undo(self) -> None:
        stack = self._undo_stack()
        undo, redo = self.actions_["undo"], self.actions_["redo"]
        undo.setEnabled(stack.canUndo())
        redo.setEnabled(stack.canRedo())
        undo.setToolTip(S.UNDO_TIP.format(what=stack.undoText()).strip())
        redo.setToolTip(S.REDO_TIP.format(what=stack.redoText()).strip())

    def _undo_stack(self) -> QUndoStack:
        """The undo stack that Edit > Undo and Redo act on: the diagram's on the System tab."""
        editor = self.diagram_editor()
        return editor.undo_stack if editor is not None else self.store.undo_stack

    def _fill_diagram_menu(self) -> None:
        menu = self.diagram_menu
        menu.clear()
        if self.system.editor is not None:
            self.system.editor.fill_menu(menu)

    def _update_title(self) -> None:
        title = self.store.title()
        path = self.store.path
        self.file_label.setText(title)
        tip = str(path) if path else S.NOT_SAVED_YET
        if self.store.read_only:
            tip += S.READ_ONLY_TIP
        self.file_label.setToolTip(tip)
        if path is not None:  # the folder too: two copies of one file look different (AUD-64)
            title = S.TITLE_WITH_FOLDER.format(title=title, folder=folder_text(path))
        self.setWindowTitle(S.WINDOW_TITLE.format(title=title))
        self.show_git_author()

    def show_git_author(self, again: bool = False) -> str | None:
        """The author of the last Git commit of the folder of the file, in the status bar. The
        `.git` files are read when the file changes (or `again`), not at each edit."""
        path = self.store.path
        if path != self._git_path or again:
            self._git_path = path
            self._git_author = last_author(path.parent) if path is not None else None
        author = self._git_author
        self.git_label.setText(S.LAST_COMMIT.format(author=author) if author else "")
        self.git_label.setToolTip(S.LAST_COMMIT_TIP if author else "")
        return author

    def _update_recent(self) -> None:
        files = self.recent.files()
        pinned = self.recent.pinned()
        self.start_card.set_recent(files, pinned)
        menu = self.recent_menu
        menu.clear()
        for i, f in enumerate(files, start=1):
            act = menu.addAction(recent_text(f, i))
            if f in pinned:
                act.setIcon(icon("pin"))
            act.setToolTip(str(f))
            act.triggered.connect(lambda _c=False, p=f: self.open_recent(p))
        if not files:
            none = menu.addAction(S.NO_RECENT)
            none.setEnabled(False)
        menu.addSeparator()
        clear = menu.addAction(S.CLEAR_LIST_KEEP_PINS if pinned else S.CLEAR_LIST)
        clear.setObjectName("action_clear_recent")
        clear.setEnabled(len(files) > len(pinned))
        clear.triggered.connect(lambda _c=False: self.recent.clear())

    def pin_recent(self, path: Path, on: bool = True) -> None:
        """Pin a file of the recent list to its top (`on` False: unpin it)."""
        self.recent.pin(path, on)
        text = S.PINNED_FILE if on else S.UNPINNED_FILE
        self.show_message(text.format(name=recent_name(path)))

    def remove_recent(self, path: Path) -> None:
        """Take a file off the recent list (the file stays on the disk)."""
        self.recent.remove(path)
        self.show_message(S.REMOVED_FILE.format(name=recent_name(path)))

    def _open_recent_item(self, item: QListWidgetItem) -> None:
        self.open_recent(Path(str(item.data(Qt.ItemDataRole.UserRole))))

    def open_recent(self, path: Path) -> bool:
        """Open a file of the recent list; a file that is gone is taken off the list (a pinned
        one stays: its drive may only be away)."""
        if not path.is_file():
            if path in self.recent.pinned():
                self.show_message(S.RECENT_PINNED_GONE.format(name=recent_name(path)))
                return False
            self.recent.remove(path)
            self.show_message(S.NO_LONGER_ON_DISK_LIST.format(name=path.name))
            return False
        return self.open_file(path)

    def show_message(self, text: str) -> None:
        self.statusBar().showMessage(" ".join(text.split()))
        self._message_fresh = True
        QTimer.singleShot(0, self._message_aged)

    def _message_aged(self) -> None:
        self._message_fresh = False

    def _edited(self) -> None:
        """The document changed: a message of an earlier action (an error that was solved) goes;
        a message of this action stays. A new harness kind reads the part list of its kind."""
        if not self._message_fresh:
            self.statusBar().clearMessage()
        if self.store.doc.meta.harness.kind != self._parts_kind:
            self.load_parts()

    def show_error(self, text: str) -> None:
        """A failed Open or Save: in the status bar and in a box that is not modal (the status
        bar alone is easy to miss)."""
        self.show_message(text)
        box = self.error_box
        if box is None:
            box = self.error_box = QMessageBox(self)
            box.setIcon(QMessageBox.Icon.Warning)
            box.setWindowTitle(S.ERROR_TITLE)
            box.setStandardButtons(QMessageBox.StandardButton.Ok)
            box.setModal(False)
            box.setWindowModality(Qt.WindowModality.NonModal)
        box.setText(" ".join(text.split()))
        name_controls(box)
        box.show()
        box.raise_()

    def event(self, event: QEvent) -> bool:
        if event.type() == QEvent.Type.StatusTip:  # a hover over a menu: keep the message
            return True
        return super().event(event)

    def config_text(self) -> str:
        """The config folder and the kind of the harness, in one line."""
        return config_line(self.config_dir, self.store.doc.meta.harness.kind)

    @staticmethod
    def config_next_to(path: Path) -> Path | None:
        """The config folder of a harness: `config/` next to its file, when it exists (D7)."""
        folder = path.parent / "config"
        return folder if folder.is_dir() else None

    def commit_edits(self) -> str | None:
        """Take the value that is still being typed (in the Inspector or in a table cell), as
        Enter would. Returns the message when it is refused, else None."""
        errors: list[str] = []

        def failed(text: str) -> None:
            errors.append(text)

        self.store.failed.connect(failed)
        try:
            focus = QApplication.focusWidget()
            view = focus.parentWidget() if focus is not None else None
            while view is not None and not isinstance(view, QAbstractItemView):
                view = view.parentWidget()
            if (
                focus is not None
                and view is not None
                and view.state() == QAbstractItemView.State.EditingState
            ):
                view.commitData(focus)
                view.closeEditor(focus, QAbstractItemDelegate.EndEditHint.NoHint)
            self.inspector.commit_pending()
        finally:
            self.store.failed.disconnect(failed)
        return errors[0] if errors else None

    def _start_autosave(self) -> None:
        if not self.autosave_timer.isActive() and (
            self.store.path is not None or not self.store.is_empty
        ):
            self.autosave_timer.start()

    def autosave_now(self) -> bool:
        """Write the autosave copy of work that is not saved: next to the file, or, for a
        harness without a file name, in the settings folder (`hds.gui.untitled`, D16). Returns
        True when a copy was written."""
        if self.store.path is not None:
            self.untitled.drop()
            return self.store.write_autosave()
        if self.store.is_saved or self.store.is_empty:
            self.untitled.drop()
            return False
        try:
            self.untitled.write(self.store.doc)
        except OSError as exc:
            self.show_message(S.NO_AUTOSAVE.format(error=disk_message(exc, self.untitled.yml)))
            return False
        return True

    def _update_kept(self) -> list[untitled.Kept]:
        copies = untitled.kept_copies()
        self.start_card.set_kept(copies)
        return copies

    def restore_untitled(self) -> bool:
        """Restore the newest kept copy of unsaved work as a harness without a file name (not
        saved), after the question about unsaved work. The copy becomes the copy of this
        window. True when it was restored."""
        copies = untitled.kept_copies()
        if not copies:
            self.show_message(S.NO_KEPT_COPY)
            self._update_kept()
            return False
        kept = copies[0]
        try:
            doc = kept.load()
        except OPEN_ERRORS as exc:
            self.show_error(S.KEPT_UNREADABLE.format(name=kept.copies[0].name, error=exc))
            return False
        if not self.confirm_discard():
            return False
        self.open_new_document(doc, S.UNDO_RESTORE_KEPT)
        self.set_config_dir(None)
        self.autosave_now()  # this window keeps it now
        kept.remove()
        self._update_kept()
        self.show_message(S.RESTORED_KEPT)
        return True

    def ask_delete_kept(self, kept: untitled.Kept) -> bool:
        """True when the person deletes the kept copy `kept` (Cancel is the default): it is
        the only copy of that work, and a delete has no undo (UX-FILES-05)."""
        try:
            what = S.KEPT_WHAT.format(n=len(kept.load().connectors))
        except OPEN_ERRORS:
            what = kept.copies[0].name
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle(S.DELETE_KEPT_TITLE)
        when = kept.when.strftime("%Y-%m-%d %H:%M")
        box.setText(S.DELETE_KEPT_TEXT.format(when=when, what=what))
        go = box.addButton(S.DELETE_KEPT, QMessageBox.ButtonRole.DestructiveRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(QMessageBox.StandardButton.Cancel)
        name_controls(box)
        box.exec()
        return box.clickedButton() is go

    def delete_untitled(self) -> bool:
        """Delete the newest kept copy of unsaved work, after a question. True when one was
        deleted."""
        copies = untitled.kept_copies()
        if copies and not self.ask_delete_kept(copies[0]):
            return False
        if copies:
            copies[0].remove()
            self.show_message(S.DELETED_KEPT)
        self._update_kept()
        return bool(copies)

    def _tab_changed(self, index: int) -> None:
        if self.tabs.widget(index) is self.preview:
            self.preview.refresh()
        if self.tabs.widget(index) is self.system:
            self.system.refresh()  # a harness saved since: the status of its links
        if self.tabs.widget(index) is not self.harness_page and self.canvas.wire_mode:
            self.canvas.stop_wire()  # no wire mode that waits out of sight (UX-CANVAS-03)
        # a person who goes through the tabs with the arrow keys keeps the tab bar
        self._update_state(keep_tab_bar=True)

    def _focus_canvas(self, keep_tab_bar: bool = False) -> None:
        """The canvas takes the keyboard focus when it shows and nothing else holds the focus
        (the tab bar, the start card, a hidden widget): W, Delete and Ctrl+C then act on the
        canvas, also after a dialog closes (UX-CANVAS-01). A text field keeps its focus."""
        if self.tabs.currentWidget() is not self.harness_page:
            return
        if self.harness_page.currentWidget() is not self.canvas:
            return
        held = self.focusWidget()
        if (
            held is None
            or not held.isVisible()
            or (held is self.tabs.tabBar() and not keep_tab_bar)
            or self.start_card.isAncestorOf(held)
        ):
            self.canvas.setFocus(Qt.FocusReason.OtherFocusReason)

    # ---- files ------------------------------------------------------------------------------
    def ask_unsaved(self) -> Answer:
        """Ask once what to do with unsaved changes."""
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle(S.UNSAVED_TITLE)
        box.setText(S.UNSAVED_TEXT.format(name=self.store.title().rstrip(" *")))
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

    def ask_waiting_rows(self, n: int) -> bool:
        """True when the person discards the pasted rows that wait in the Wires tab."""
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle(S.WAITING_TITLE)
        box.setText(S.WAITING_TEXT.format(n=n))
        go = box.addButton(S.DISCARD_ROWS, QMessageBox.ButtonRole.DestructiveRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        name_controls(box)
        box.exec()
        return box.clickedButton() is go

    def confirm_discard(self) -> bool:
        """True when the work can go: it is saved, saved now, or the person discards it. Pasted
        wire rows that wait (not in the harness) are asked about first."""
        waiting = self.wires.waiting_rows()
        if waiting and not self.ask_waiting_rows(waiting):
            self.tabs.setCurrentWidget(self.wires)
            return False
        if not self.store.is_saved:
            answer = self.ask_unsaved()
            if answer == "save":
                if not self.save():
                    return False
            elif answer != "discard":
                return False
        if waiting:
            self.wires.clear_waiting()
        return True

    def ask_new(self) -> NewHarnessDialog:
        """The dialog of File > New: the kind of the new harness, then "Create"."""
        dialog = self._dialog(
            "new", lambda: NewHarnessDialog(self.new_file, self, kinds=lambda: self.types)
        )
        assert isinstance(dialog, NewHarnessDialog)
        return dialog

    def new_file(self, kind: str | None = None) -> bool:
        """An empty harness of the kind `kind` (sidecar `harness.kind`; None: not set), after
        the question about unsaved work."""
        if not self.confirm_discard():
            return False
        self.store.new(kind)
        self.new_folder = None
        self.save_hint = None
        self.untitled.drop()  # the work before was saved or discarded
        self._hold(None)
        self.set_config_dir(None)  # a new harness has no folder yet: no config of another one
        self.show_message(S.NEW_HARNESS_KIND.format(kind=kind) if kind else S.NEW_HARNESS)
        return True

    def close_harness(self) -> bool:
        """File > Close: after the question about unsaved work, close the harness and show the
        start card (the home screen)."""
        name = self.store.title().rstrip(" *")
        if self.store.is_empty and self.store.path is None:
            self.tabs.setCurrentWidget(self.harness_page)
            self.start_card.focus_first()
            return True
        if not self.confirm_discard():
            return False
        self.store.new(None)
        self.new_folder = None
        self.save_hint = None
        self.untitled.drop()  # the work before was saved or discarded
        self._hold(None)
        self.set_config_dir(None)
        self.tabs.setCurrentWidget(self.harness_page)
        self.start_card.focus_first()
        self.show_message(S.CLOSED_HARNESS.format(name=name))
        return True

    def open_new_document(self, doc: HarnessDoc, what: str, suggest: Path | None = None) -> None:
        """`doc` as a new harness that is not saved (an import): the person saves it. Ask about
        unsaved work first (`confirm_discard`). `suggest` is the file that Save As offers. The
        config folder is the one next to `suggest`, else none: never that of the harness open
        before (D7, HF2-07)."""
        self.store.new_from(doc, what)
        self.save_hint = suggest
        self.set_config_dir(self.config_next_to(suggest) if suggest is not None else None)
        self._hold(None)
        self.tabs.setCurrentWidget(self.harness_page)
        self.canvas.fit()

    def start_folder(self) -> Path:
        """Where the Open and Save dialogs start: the folder of the open harness, of the links
        of a new one, of the newest recent file that is still there, else Documents. Never the
        working folder of the process (UX-FILES-06)."""
        if self.store.path is not None:
            return self.store.path.parent
        if self.new_folder is not None:
            return self.new_folder
        for f in self.recent.files():
            if f.parent.is_dir():
                return f.parent
        return documents_folder()

    def open_file(self, path: str | Path | None = None) -> bool:
        """Open the harness `path` (None: the person chooses a file). A `system.blocks.yaml`
        opens the block diagram editor of its folder instead; the open harness stays."""
        if path is None:
            start = str(self.start_folder())
            chosen, _ = QFileDialog.getOpenFileName(self, S.OPEN_TITLE, start, OPEN_FILTER)
            if not chosen:
                return False
            path = chosen
        p = Path(path)
        if p.name == BLOCKS_FILE:
            return self.open_project(p.parent)
        if not self.confirm_discard():
            return False
        lock = self._free_lock(p)
        if lock is False:
            return False
        try:
            self.store.open(p)
        except ToolFormatError:  # a harness of the tool format: import it (nothing is changed)
            return tool_import_gui.open_tool_harness(self, p)
        except OSError as exc:
            error = disk_message(exc, p, writing=False)
            self.show_error(S.CANNOT_OPEN.format(name=p.name, error=error))
            return False
        except OPEN_ERRORS as exc:
            self.show_error(S.CANNOT_OPEN.format(name=p.name, error=exc))
            return False
        self._hold(lock if not self.store.read_only else None)
        self.save_hint = None
        self.untitled.drop()
        self.recent.add(p)
        self.set_config_dir(self.config_next_to(p))  # D7: never the folder of another harness
        self.tabs.setCurrentWidget(self.harness_page)
        self.canvas.fit()
        if self.store.read_only:
            opened = S.OPENED_READ_ONLY.format(name=p.name)
        else:
            opened = S.OPENED.format(name=p.name)
        has_blocks = S.HAS_BLOCKS if self.system.has_diagram else ""
        self.show_message(f"{opened} {self.config_text()}. {has_blocks}")
        self.offer_autosave()
        return True

    # ---- lock, change on disk, autosave -----------------------------------------------------
    def _free_lock(self, path: Path) -> FileLock | None | Literal[False]:
        """A new lock for `path` when no other Workbench holds it, or when the person opens it
        anyway; False when the person cancels; None without lock files."""
        if not LOCK_FILES:
            return None
        if self.lock is not None and self.lock.path == path:
            return self.lock
        lock = FileLock(path)
        holder = lock.holder()
        if holder is not None and not self.ask_locked(path, holder):
            self.show_message(S.OPEN_ELSEWHERE.format(name=path.name))
            return False
        return lock

    def _hold(self, lock: FileLock | None) -> None:
        """Release the lock of the file before and hold `lock`."""
        if self.lock is not None and self.lock is not lock:
            self.lock.release()
        self.lock = lock
        if lock is not None:
            lock.acquire()

    def ask_locked(self, path: Path, holder: LockInfo) -> bool:
        """True when the person opens a file that another Workbench holds."""
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle(S.LOCKED_TITLE)
        box.setText(S.LOCKED_TEXT.format(name=path.name, holder=holder.describe()))
        go = box.addButton(S.OPEN_ANYWAY, QMessageBox.ButtonRole.AcceptRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        name_controls(box)
        box.exec()
        return box.clickedButton() is go

    def ask_reload(self, path: Path) -> bool:
        """True when the person reloads a file that changed on disk."""
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle(S.CHANGED_TITLE)
        lose = S.RELOAD_LOSES if not self.store.is_saved else ""
        box.setText(S.RELOAD_TEXT.format(name=path.name, lose=lose))
        go = box.addButton(S.RELOAD, QMessageBox.ButtonRole.AcceptRole)
        box.addButton(S.KEEP_MINE, QMessageBox.ButtonRole.RejectRole)
        name_controls(box)
        box.exec()
        return box.clickedButton() is go

    def ask_overwrite(self, path: Path) -> bool:
        """True when the person saves over a file that changed on disk."""
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle(S.CHANGED_TITLE)
        box.setText(S.OVERWRITE_TEXT.format(name=path.name))
        go = box.addButton(S.SAVE_OVER, QMessageBox.ButtonRole.AcceptRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        name_controls(box)
        box.exec()
        return box.clickedButton() is go

    def ask_restore(self, path: Path, when: str) -> RestoreAnswer:
        """What to do with the autosave copy of `path`."""
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle(S.AUTOSAVE_TITLE)
        box.setText(S.AUTOSAVE_TEXT.format(name=path.name, when=when))
        restore = box.addButton(S.RESTORE, QMessageBox.ButtonRole.AcceptRole)
        delete = box.addButton(S.DELETE_COPY, QMessageBox.ButtonRole.DestructiveRole)
        box.addButton(S.NOT_NOW, QMessageBox.ButtonRole.RejectRole)
        name_controls(box)
        box.exec()
        if box.clickedButton() is restore:
            return "restore"
        return "delete" if box.clickedButton() is delete else "keep"

    def offer_autosave(self) -> bool:
        """Offer the autosave copy of the open file. True when it was restored."""
        path = self.store.path
        files = self.store.autosave_files()
        if path is None or files is None:
            return False
        try:
            doc = self.store.read_autosave()
        except OPEN_ERRORS as exc:
            self.show_message(S.AUTOSAVE_UNREADABLE.format(name=files[0].name, error=exc))
            return False
        if doc is None:
            return False
        when = datetime.fromtimestamp(files[0].stat().st_mtime).strftime("%Y-%m-%d %H:%M")
        answer = self.ask_restore(path, when)
        if answer == "restore":
            self.store.restore(doc)
            self.show_message(S.RESTORED.format(name=path.name))
            return True
        if answer == "delete":
            self.store.drop_autosave()
            self.show_message(S.DELETED_AUTOSAVE.format(name=path.name))
        return False

    def check_disk(self) -> bool:
        """Ask to reload when the open file changed on disk. True when it was reloaded."""
        path = self.store.path
        if self._checking_disk or path is None or not self.store.disk_changed():
            return False
        self._checking_disk = True
        try:
            if not path.is_file():
                self.store.accept_disk()
                self.show_message(S.NO_LONGER_ON_DISK.format(name=path.name))
                return False
            if not self.ask_reload(path):
                self.store.accept_disk()
                self.show_message(S.KEPT_MINE.format(name=path.name))
                return False
            try:
                self.store.reload()
            except OPEN_ERRORS as exc:
                self.store.accept_disk()
                self.show_message(S.CANNOT_RELOAD.format(name=path.name, error=exc))
                return False
            self.show_message(S.RELOADED.format(name=path.name))
            return True
        finally:
            self._checking_disk = False

    def changeEvent(self, event: QEvent) -> None:
        super().changeEvent(event)
        if event.type() == QEvent.Type.ActivationChange and self.isActiveWindow():
            self.check_disk()
            if self.store.path is not None:
                self.show_git_author(again=True)  # a commit made while the window was away
            self._update_block_action()  # a block diagram saved while the window was away
            self.system.refresh()  # a diagram or a harness changed while the window was away

    def save(self) -> bool:
        error = self.commit_edits()  # the value still being typed goes into the file
        if error is not None:
            self.show_error(S.NOT_SAVED_EDIT.format(error=error))
            return False
        if self.store.path is None or self.store.read_only:
            return self.save_as()
        return self._save_to(self.store.path)

    def save_as(self, path: str | Path | None = None) -> bool:
        error = self.commit_edits()
        if error is not None:
            self.show_error(S.NOT_SAVED_EDIT.format(error=error))
            return False
        if path is None:
            start = str(
                self.store.path or self.save_hint or self.start_folder() / S.DEFAULT_FILE_NAME
            )
            chosen, _ = QFileDialog.getSaveFileName(self, S.SAVE_TITLE, start, FILE_FILTER)
            if not chosen:
                return False
            path = chosen
        p = Path(path)
        if p.suffix.lower() not in (".yml", ".yaml"):
            p = p.with_name(p.name + ".yml")
        return self._save_to(p)

    def _save_to(self, path: Path) -> bool:
        lock = self.lock
        if path == self.store.path:
            if self.store.disk_changed() and not self.ask_overwrite(path):
                self.show_message(S.NOT_SAVED_CHANGED.format(name=path.name))
                return False
        else:
            free = self._free_lock(path)
            if free is False:
                return False
            lock = free
        moved = path != self.store.path
        before, carry = self.store.path, dict(self.store.carry)
        try:
            self.store.save(path)
        except OSError as exc:
            self.show_error(S.CANNOT_SAVE.format(name=path.name, error=disk_message(exc, path)))
            return False
        except (DocError, HarnessError, MetaError) as exc:
            self.show_error(S.CANNOT_SAVE.format(name=path.name, error=exc))
            return False
        self._hold(lock)
        self.untitled.drop()  # the work has a file name now
        self.recent.add(path)
        if moved and (self.config_dir is None or before is None):
            # the config folder of the new place (D7); a harness that had no file yet (an
            # import, a new harness) takes the one next to its first file (HF2-07)
            folder = self.config_next_to(path)
            if folder is not None:
                self.set_config_dir(folder)
        note = self.carry_after_save(before, path, carry)
        waiting = self.wires.waiting_rows()
        if waiting:
            self.show_message(S.SAVED_ROWS_WAIT.format(name=path.name, n=waiting) + note)
        else:
            self.show_message(S.SAVED.format(name=path.name) + note)
        return True

    # ---- a rename that the other sidecars follow (R43) ----------------------------------------
    def ask_carry(self, plan: project_rename.Plan, old: str, new: str, why: str) -> bool:
        """True when the person changes the other sidecars that name `old` too."""
        return ask_carry(self, plan, old, new, why)

    def connector_renamed(self, old: str, new: str) -> None:
        """A connector of the open harness got a new name: when other sidecars of the folder
        name it (an inline pair), the person sees the list and chooses. They follow at the next
        save of the harness, so that the files on disk always agree."""
        path, carry = self.store.path, self.store.carry
        if path is None:
            return  # a harness without a file name: no other sidecar can name it
        if any(v == old for v in carry.values()):  # the person said yes before: it follows
            self.store.carry = project_rename.follow(carry, old, new)
            return
        try:
            plan = project_rename.plan_connector(path.parent, path.stem, old, new)
        except project_rename.ProjectRenameError:
            return
        if plan.empty:
            return
        why = S.CARRY_WHY_CONNECTOR.format(name=path.name)
        if self.ask_carry(plan, old, new, why):
            self.store.carry = project_rename.follow(carry, old, new)
            self.show_message(S.CARRY_ON_SAVE.format(files=files_text(plan.files), name=path.name))
        else:
            self.show_message(S.CARRY_KEPT.format(files=files_text(plan.files), old=old))

    def carry_after_save(self, before: Path | None, path: Path, carry: dict[str, str]) -> str:
        """After a save: the other sidecars of the folder follow the connector renames that the
        person chose to carry (`carry`), and, after Save as under a new name in the same folder,
        the new file name when the person says so. Returns the note for the status bar ("" when
        nothing changed)."""
        if before is None or before.parent.resolve() != path.parent.resolve():
            return ""  # a new file, or another folder: no sidecar there names this harness
        doc = self.store.doc
        moves = {k: v for k, v in carry.items() if v in doc.connectors and k not in doc.connectors}
        try:
            plan = project_rename.plan_harness(path.parent, before.stem, path.stem, moves)
        except project_rename.ProjectRenameError:
            return ""
        if plan.empty:
            return ""
        if before.stem != path.stem:  # Save as: the old file stays, so ask
            why = S.CARRY_WHY_HARNESS.format(old=before.stem)
            if not self.ask_carry(plan, before.stem, path.stem, why):
                return " " + S.CARRY_KEPT.format(files=files_text(plan.files), old=before.stem)
        try:
            done = project_rename.apply(plan)
        except OSError as exc:
            self.show_error(S.CARRY_FAILED.format(error=disk_message(exc, path)))
            return ""
        self.system.refresh()
        return " " + S.CARRY_DONE.format(files=files_text([p.name for p in done])) if done else ""

    def sidecars_followed(self, changes: list[project_rename.Change]) -> None:
        """Sidecars of the folder were written to follow a rename of the block diagram. When one
        of them is the sidecar of the open harness: saved work is read again; unsaved work gets
        the same values as one undo step, so that its save keeps them."""
        path = self.store.path
        if path is None:
            return
        meta = meta_path_for(path).resolve()
        mine = [c for c in changes if c.path.resolve() == meta]
        if not mine or not self.store.disk_changed():
            return
        if self.store.is_saved:
            try:
                self.store.reload()
            except OPEN_ERRORS as exc:
                self.store.accept_disk()
                self.show_message(S.CANNOT_RELOAD.format(name=path.name, error=exc))
                return
            self.show_message(S.CARRY_FOLLOWED.format(name=path.name))
            return

        def edit(doc: HarnessDoc) -> bool:
            for c in mine:
                rec = doc.meta.connector(c.connector) if c.connector in doc.connectors else None
                if rec is not None and getattr(rec, c.key) == c.old:
                    set_connector_meta(doc, c.connector, c.key, c.new)
            return True

        self.store.apply(S.CARRY_UNDO_TEXT.format(old=mine[0].old, new=mine[0].new), edit)
        self.store.accept_disk()
        self.show_message(S.CARRY_FOLLOWED_OPEN.format(name=path.name))

    def showEvent(self, event: QShowEvent) -> None:  # noqa: N802 (Qt name)
        """The first show: the last work of the start card holds the keyboard focus (Enter
        opens it)."""
        super().showEvent(event)
        if not self._shown:
            self._shown = True
            if self.harness_page.currentWidget() is self.start_card:
                QTimer.singleShot(0, self, self.start_card.focus_first)

    def closeEvent(self, event: QCloseEvent) -> None:
        if not self.confirm_discard():
            event.ignore()
            return
        for dialog in self.dialogs.values():
            dialog.close()
        self.autosave_timer.stop()
        self.system.close_project()  # the diagram is saved at each change: its lock goes
        self.store.drop_autosave()  # the work is saved, or the person discarded it
        self.untitled.drop()
        self._hold(None)
        event.accept()

    # ---- edits ------------------------------------------------------------------------------
    def add_connector(self) -> AddConnectorDialog:
        dialog = self._dialog(
            "add_connector",
            lambda: AddConnectorDialog(self.store, self, parts=lambda: self.parts),
        )
        assert isinstance(dialog, AddConnectorDialog)
        return dialog

    def add_splice(self) -> str | None:
        def edit(doc: HarnessDoc) -> str:
            cid = doc.add_splice()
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
        wires = [split_id(i) for i in self.store.selection if i.startswith("wire:")]
        if len(wires) != 1 or len(self.store.selection) != 1:
            self.show_message(S.SELECT_ONE_WIRE)
            return None
        _, cable, wire = wires[0]

        def edit(doc: HarnessDoc) -> tuple[str, tuple[str, int]]:
            w = doc.wire(cable, int(wire))
            sid, new = doc.split_wire(cable, int(wire))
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
        their wires) and cables in one undo step. In a text field the text is cut."""
        field = self._text_field()
        if field is not None:
            field.cut()
            return False
        if (editor := self.diagram_editor()) is not None:
            editor.cut()
            return False
        if self._in_wires_table():
            return False  # the rows of the table are not cut; Delete removes wires
        conns, cables = self._copy_ids()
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
            return True

        what = self._what(conns, cables)
        if self.store.apply(S.UNDO_CUT.format(what=what), edit) is None:
            return False
        self.store.select([])
        self.show_message(S.CUT_DONE.format(what=what))
        return True

    def paste(self) -> list[str] | None:
        """Edit > Paste (Ctrl+V on the canvas): the connectors and cables of the clipboard come
        in with new names (`hds.clipboard.paste_items`), in one undo step, near the copied blocks
        or in the middle of the view, where they cover no block; they are selected. In a text
        field the text is pasted. A clipboard without `CLIPBOARD_MARK` changes nothing."""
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
        wires = self._selected_wires()
        if len(wires) < 2:
            self.show_message(S.SELECT_TWO_WIRES)
            return None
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

    def ungroup_cable(self) -> list[tuple[str, int]] | None:
        """Give each wire of the selected cable a cable of its own, in one undo step
        (`HarnessDoc.ungroup_cable`); select the wires. Returns them."""
        if not self._harness_tab(S.UNGROUP_WHAT):
            return None
        cables = {c for c, _ in self._selected_wires()}
        cables |= {split_id(i)[1] for i in self._shown_selection()[0] if i.startswith("cable:")}
        if len(cables) != 1:
            self.show_message(S.SELECT_ONE_CABLE)
            return None
        cable = cables.pop()
        made = self.store.apply(
            S.UNDO_UNGROUP.format(cable=cable), lambda d: d.ungroup_cable(cable)
        )
        if made is None:
            return None
        self.store.select([wire_id(c, w) for c, w in made])
        names = ", ".join(c for c, _ in made)
        self.show_message(S.UNGROUPED.format(cable=cable, names=names))
        return made

    # ---- solder joint -----------------------------------------------------------------------
    def ask_solder_joint(self) -> JointDialog:
        """Insert > Add solder joint…: the number of inputs, then Add."""
        dialog = self._dialog("solder_joint", lambda: JointDialog(self.add_solder_joint, self))
        assert isinstance(dialog, JointDialog)
        return dialog

    def add_solder_joint(self, inputs: int = 2) -> str | None:
        """A new solder joint with `inputs` inputs and one output (`HarnessDoc.add_solder_joint`)
        in one undo step, placed and selected. Returns its name."""

        def edit(doc: HarnessDoc) -> str:
            cid = doc.add_solder_joint(inputs)
            place_new(doc, cid)
            return cid

        cid = self.store.apply(S.UNDO_ADD_JOINT.format(n=inputs), edit)
        if cid is not None:
            self.store.select([conn_id(cid)])
            self.show_message(S.ADDED_JOINT.format(cid=cid, n=inputs))
        return cid

    def zoom(self, how: Literal["in", "out", "fit"]) -> None:
        """Zoom in, out or fit: the diagram on the Preview tab, else the canvas."""
        if (editor := self.diagram_editor()) is not None:
            blocks = editor.canvas
            {"in": blocks.zoom_in, "out": blocks.zoom_out, "fit": blocks.fit}[how]()
            return
        if self.tabs.currentWidget() is self.preview:
            view = self.preview.svg_widget
            {"in": view.zoom_in, "out": view.zoom_out, "fit": view.fit}[how]()
            return
        canvas = self.canvas
        {"in": canvas.zoom_in, "out": canvas.zoom_out, "fit": canvas.fit}[how]()

    def start_wire(self) -> None:
        """Wire mode on the canvas: click (or drag from) a pin, then a second pin. The pressed
        Wire button (or W) again ends it (UX-CANVAS-03)."""
        if self.canvas.wire_mode and not self.actions_["wire"].isChecked():
            self.canvas.stop_wire()
            return
        self.tabs.setCurrentWidget(self.harness_page)
        self.canvas.start_wire()
        self.actions_["wire"].setChecked(self.canvas.wire_mode)

    def undo(self) -> None:
        """Edit > Undo, with what was undone in the status bar (UX-CANVAS-07); on the System
        tab the undo of the diagram. What the step changed is selected again (and brought into
        view)."""
        self.undo_on(self._undo_stack())

    def redo(self) -> None:
        """Edit > Redo, with what was done again in the status bar (UX-CANVAS-07); on the System
        tab the redo of the diagram."""
        self.redo_on(self._undo_stack())

    def undo_on(self, stack: QUndoStack) -> None:
        """Undo the last step of `stack` and say in the status bar what it took back."""
        if not stack.canUndo():
            self.show_message(S.NOTHING_TO_UNDO)
            return
        what = stack.undoText()
        stack.undo()
        self.show_message(S.UNDONE.format(what=what))

    def redo_on(self, stack: QUndoStack) -> None:
        """Redo the next step of `stack` and say in the status bar what it did again."""
        if not stack.canRedo():
            self.show_message(S.NOTHING_TO_REDO)
            return
        what = stack.redoText()
        stack.redo()
        self.show_message(S.REDONE.format(what=what))

    def _reveal_restored(self, ids: list[str]) -> None:
        """Undo or Redo selected `ids` again: bring them into view on the canvas when it shows
        and they are out of view (the change may have been off screen)."""
        if ids and self.tabs.currentWidget() is self.harness_page:
            self.canvas.reveal(ids)

    def _harness_undo_keys(self, dialog: Dialog) -> None:
        """Ctrl+Z and Ctrl+Shift+Z (Ctrl+Y) in a window that makes harness changes undo and
        redo the harness, as in the main window: the keys of the main window do not reach
        another window. Always the harness, also while the System tab shows the diagram."""
        stack = self.store.undo_stack
        for standard, slot in (
            (QKeySequence.StandardKey.Undo, lambda: self.undo_on(stack)),
            (QKeySequence.StandardKey.Redo, lambda: self.redo_on(stack)),
        ):
            for sequence in QKeySequence.keyBindings(standard):
                QShortcut(sequence, dialog, slot)

    def ask_delete_pin_wires(self, pins: list[tuple[str, str]], wires: int) -> bool:
        """True when the person deletes pins together with the wires on them."""
        names = ", ".join(f"{c}:{p}" for c, p in pins)
        box = QMessageBox(self)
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

    def delete_selection(self) -> bool:
        """Remove the selected connectors, pins, wires and cables (with their wires) in one
        undo step. A pin with wires goes only when the person says so; its wires go with it."""
        if (editor := self.diagram_editor()) is not None:
            return editor.delete_selection() > 0
        held = self.focusWidget()
        if held is not None and self.filter_box.isAncestorOf(held):
            return False  # Delete in the Show box is no delete of the harness (UX-CANVAS-10)
        if not self._harness_tab(S.DELETE_WHAT):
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
            return True

        parts = [_count(len(conns), S.N_CONNECTOR, S.N_CONNECTORS)] if conns else []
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

    # ---- dialogs ----------------------------------------------------------------------------
    def _dialog(self, key: str, make: Callable[[], Dialog]) -> Dialog:
        dialog = self.dialogs.get(key)
        if dialog is None:
            dialog = self.dialogs[key] = make()
            if key in HARNESS_WINDOWS:
                self._harness_undo_keys(dialog)
        dialog.present()
        return dialog

    def show_check(self) -> CheckDialog | TextDialog:
        """Check (Ctrl+R): the rules of the harness, or the check of the block diagram while the
        System tab shows it."""
        if (editor := self.diagram_editor()) is not None:
            return editor.show_check()
        self.commit_edits()  # check what the person sees (a refused value is in the message)

        def make() -> CheckDialog:
            d = CheckDialog(self.store, lambda: self.config_dir, self)
            d.show_items.connect(self.show_items)
            return d

        dialog = self._dialog("check", make)
        assert isinstance(dialog, CheckDialog)
        return dialog

    def check_icd(self, path: str | Path | None = None) -> IcdDialog | None:
        """Design > Check against ICD…: ask for the ICD file (`path` skips the question) and
        check the harness against it in the ICD window. None when the person cancels."""
        self.commit_edits()  # check what the person sees
        if path is None:
            start = self.store.path.parent if self.store.path is not None else None
            chosen = ask_icd_file(self, start)
            if chosen is None:
                return None
            path = chosen

        def make() -> IcdDialog:
            d = IcdDialog(self.store, lambda: self.config_dir, self)
            d.show_items.connect(self.show_items)
            return d

        dialog = self._dialog("check_icd", make)
        assert isinstance(dialog, IcdDialog)
        dialog.run(Path(path))
        return dialog

    def show_find(self) -> FindDialog:
        """Edit > Find (Ctrl+F): one window that follows the shown tab. It finds in the harness,
        or in the block diagram while the System tab shows (roadmap R44)."""

        def make() -> FindDialog:
            d = FindDialog(self.store, self, self.find_scope, self.find_in_diagram)
            d.show_items.connect(self.show_items)
            d.show_keys.connect(self.show_diagram_items)
            return d

        dialog = self._dialog("find", make)
        assert isinstance(dialog, FindDialog)
        return dialog

    def find_scope(self) -> str:
        """What Find searches now: the block diagram while the System tab shows (nothing while
        the project has no diagram yet), else the harness."""
        if self.tabs.currentWidget() is not self.system:
            return FIND_HARNESS
        return FIND_DIAGRAM if self.diagram_editor() is not None else FIND_NO_DIAGRAM

    def find_in_diagram(self, text: str) -> list[Found]:
        editor = self.diagram_editor()
        return [] if editor is None else editor.find_text(text)

    def show_diagram_items(self, keys: list[str]) -> bool:
        """Select the items `keys` of the block diagram and show them (Find on the System tab).
        The System tab stays; an item that is gone says so in the status bar."""
        editor = self.diagram_editor()
        shown = [] if editor is None else editor.show_keys(keys)
        if not shown:
            self.show_message(S.NOT_IN_DIAGRAM)
            return False
        more = S.AND_MORE.format(n=len(shown) - 1) if len(shown) > 1 else ""
        self.show_message(S.SELECTED.format(what=shown[0].partition(":")[2], more=more))
        return True

    def _refresh_find(self) -> None:
        """The open Find window follows the tab and the diagram that it shows."""
        dialog = getattr(self, "dialogs", {}).get("find")
        if isinstance(dialog, FindDialog) and dialog.isVisible():
            dialog.search()

    def show_command_search(self) -> CommandSearch:
        """Help > Find command… (Ctrl+Shift+P): every command of the menus by its name (POL-05).
        The commands are read from the menus each time it opens."""
        self.commit_edits()

        def make() -> CommandSearch:
            return CommandSearch(self.menuBar(), self)

        dialog = self._dialog("find_command", make)
        assert isinstance(dialog, CommandSearch)
        return dialog

    def show_examples(self) -> ExampleDialog:
        dialog = self._dialog(
            "examples",
            lambda: ExampleDialog(
                self.open_example_copy, self, base=documents_folder() / S.EXAMPLES_FOLDER
            ),
        )
        assert isinstance(dialog, ExampleDialog)
        return dialog

    def sample_example(self) -> Example | None:
        """The example that the first start offers (None when it does not ship)."""
        return next((e for e in list_examples() if e.name == SAMPLE_EXAMPLE), None)

    def open_sample(self) -> bool:
        """Open the example of the first start in one click: copy it into the examples folder of
        Documents (as Open example… proposes) and open the copy. When it cannot be copied there
        (a changed copy is there already), the Open example dialog shows why."""
        example = self.sample_example()
        if example is None:
            return False
        folder = documents_folder() / S.EXAMPLES_FOLDER / example.name
        try:
            path, config = copy_example(example, folder)
        except ExampleError as exc:
            dialog = self.show_examples()
            for row in range(dialog.list.count()):
                if dialog.list.item(row).data(Qt.ItemDataRole.UserRole) == example.name:
                    dialog.list.setCurrentRow(row)
            dialog.outcome.setText(str(exc))
            return False
        return self.open_example_copy(path, config)

    def check_graphviz(self) -> bool:
        """Ask whether Graphviz `dot` runs; the start card says so when it does not (Preview and
        Export cannot draw)."""
        ok = graphviz_check.dot_available(timeout=2.0)
        self.start_card.set_graphviz(ok)
        return ok

    def open_example_copy(self, path: Path, config: Path | None) -> bool:
        """Open the copy of an example and use its config folder. The copy of an example project
        (`path` is its `system.blocks.yaml`) opens its block diagram."""
        if path.name == BLOCKS_FILE:
            if config is not None:
                self.set_config_dir(config)
            if self.show_block_diagram(path.parent) is None:
                return False
            self.show_message(
                S.OPENED_EXAMPLE_PROJECT.format(folder=path.parent, config=config or "-")
            )
            return True
        if not self.open_file(path):
            return False
        if config is not None:
            self.set_config_dir(config)
            self.show_message(S.OPENED_EXAMPLE.format(name=path.name, config=config))
        return True

    def connect_by_signals(self) -> ConnectDialog | None:
        """The proposal of wires between the two selected connectors."""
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
            "connect", lambda: ConnectDialog(self.store, a, b, self, self.naming())
        )
        assert isinstance(dialog, ConnectDialog)
        return dialog

    def connect_pins(self, from_cid: str | None = None) -> ConnectPinsDialog:
        """The window that connects lists or ranges of pins. When it opens first, the selected
        connectors (one or two) are its From and To connectors. `from_cid` (or the connector
        whose menu is open on the canvas) is its From connector."""
        from_cid = from_cid or self.canvas.menu_cid
        dialog = self._dialog("connect_pins", lambda: ConnectPinsDialog(self.store, self))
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
            "pin_table", lambda: PinTableDialog(self.store, cid, self, roles=lambda: self.roles)
        )
        assert isinstance(dialog, PinTableDialog)
        return dialog

    def show_project_report(self) -> ProjectReportDialog:
        """File > Project report…: one .ods file on all harnesses of a folder (works without an
        open harness too)."""
        dialog = self._dialog("project_report", lambda: ProjectReportDialog(self.store, self))
        assert isinstance(dialog, ProjectReportDialog)
        return dialog

    def show_export(self) -> ExportDialog:
        self.commit_edits()
        dialog = self._dialog(
            "export",
            lambda: ExportDialog(self.store, lambda: self.config_dir, self, save=self.save),
        )
        assert isinstance(dialog, ExportDialog)
        return dialog

    def show_config(self) -> ConfigDialog:
        def make() -> ConfigDialog:
            d = ConfigDialog(self.config_dir, self, current=lambda: self.config_dir)
            d.folder_changed.connect(self.set_config_dir)
            d.config_written.connect(self._config_written)
            return d

        dialog = self._dialog("config", make)
        assert isinstance(dialog, ConfigDialog)
        return dialog

    def show_types(self) -> Dialog | None:
        """Design > Types of the project…: the block types, models, interface types and harness
        kinds of the project folder of the open harness (`hds.gui.types_dialog`). A rename can
        change the sidecar of the open harness, so unsaved work is saved first."""
        from hds.gui.types_dialog import TypesDialog

        folder = self.project_folder()
        if folder is None:
            folder = self.ask_project_folder()
            if folder is None:
                return None
        if not self.store.is_saved and self.store.path is not None:
            if not self.save():
                self.show_message(S.TYPES_SAVE_HARNESS)
                return None
        config = self.config_dir or Path(folder) / "config"
        old = self.dialogs.get("types")
        if isinstance(old, TypesDialog) and (old.folder, old.config_dir) != (Path(folder), config):
            old.close()
            del self.dialogs["types"]

        def make() -> Dialog:
            d = TypesDialog(Path(folder), config, self)
            d.changed.connect(self.types_written)
            return d

        dialog = self._dialog("types", make)
        if isinstance(dialog, TypesDialog):
            dialog.reload()
        return dialog

    def show_standards(self) -> Dialog:
        """Design > Team standards…: save the config folder as a team standard, or apply one to
        it (`hds.gui.standards_dialog`); after an apply the config is read again."""
        from hds.gui.standards_dialog import StandardsDialog

        def make() -> Dialog:
            d = StandardsDialog(lambda: self.config_dir, self)
            d.applied.connect(self.standard_applied)
            return d

        dialog = self._dialog("standards", make)
        if isinstance(dialog, StandardsDialog):
            dialog.reload()
        return dialog

    def standard_applied(self, config: object) -> None:
        """A standard was written into the config folder `config`: use it and read it again."""
        self.set_config_dir(config)
        self.types_written()

    def types_written(self) -> None:
        """The types of the project changed (`config/types.json`, maybe sidecars, the diagram):
        read the types, the open harness and the block diagram of the System tab again."""
        self.load_parts()
        self.inspector.rebuild()
        path = self.store.path
        if path is not None and self.store.disk_changed():
            try:
                self.store.reload()
            except OPEN_ERRORS as exc:
                self.store.accept_disk()
                self.show_message(S.CANNOT_RELOAD.format(name=path.name, error=exc))
        if self.system.editor is not None:
            self.system.editor.types_changed()

    def _config_written(self, folder: object) -> None:
        """The Config window wrote files of `folder`: read them again when the rules use it."""
        if self.config_dir is not None and Path(str(folder)).resolve() == self.config_dir.resolve():
            self.load_parts()

    def add_connector_parts(self) -> None:
        dialog = self.dialogs.get("add_connector")
        if isinstance(dialog, AddConnectorDialog):
            dialog.fill_parts()

    def show_library(self) -> LibraryWindow:
        def make() -> LibraryWindow:
            d = LibraryWindow(self.store, lambda: self.config_dir, self)
            d.device_requested.connect(self.show_device)
            return d

        dialog = self._dialog("library", make)
        assert isinstance(dialog, LibraryWindow)
        return dialog

    def show_device(self, folder: str, name: str) -> DeviceWindow:
        """Insert > Devices… with the device `name` of the library `folder` selected."""
        dialog = self.show_devices()
        if folder and dialog.folder.folder() != Path(folder):
            dialog.folder.edit.setText(folder)
        dialog.select_device(name)
        return dialog

    def ask_project_folder(self) -> Path | None:
        """The project folder of the block diagram when no harness is open (None: cancelled)."""
        name = QFileDialog.getExistingDirectory(self, S.BLK_FOLDER_TITLE, str(Path.cwd()))
        return Path(name) if name else None

    def show_block_diagram(self, folder: str | Path | None = None) -> BlockEditor | None:
        """The block diagram of the project folder `folder` (default: the folder of the open
        harness, else the person chooses one) on the System tab, where it is edited. Returns its
        editor (None: no diagram yet, or it cannot be read: the tab says why and offers to
        create it or to read it again)."""
        if folder is None:
            folder = self.project_folder()
        if not self.open_project(folder):
            return None
        return self.system.editor

    def create_project_diagram(self, folder: str | Path | None = None) -> BlockEditor | None:
        """Create diagram… with no project: the person chooses the folder, then its block
        diagram starts on the System tab (an existing one opens)."""
        if not self.open_project(folder):
            return None
        if self.system.editor is None:
            self.system.create_diagram()
        self._remember_diagram(self.system.folder or Path(str(folder)))
        return self.system.editor

    def open_project(self, folder: str | Path | None = None) -> bool:
        """Show the block diagram of the project folder `folder` (None: the person chooses one)
        on the System tab, the canvas of the harness work; the harness that is open stays. With
        no harness open, the folder is the project of the next new harness (its Save folder and
        config)."""
        if folder is None:
            folder = self.ask_project_folder()
            if folder is None:
                return False
        key = Path(folder).resolve()
        if self.store.path is None and self.store.is_empty:
            self.new_folder = key
            self.set_config_dir(self.config_next_to(key / S.DEFAULT_FILE_NAME))
        self.system.set_folder(key, self._open_harness_in(key))
        self._remember_diagram(key)
        self.tabs.setCurrentWidget(self.system)
        editor = self.system.editor
        if editor is not None:
            editor.canvas.fit()
            QTimer.singleShot(0, editor.canvas.fit)  # again once the tab has its size
        if not self.statusBar().currentMessage().startswith(S.SYS_ERRORS.split("{")[0]):
            self.show_message(S.SYS_OPENED.format(folder=key))
        return True

    def _update_system(self) -> None:
        """The System tab follows the project of the open harness (it keeps the last project
        while no harness is open) and reads the saved harnesses again for the status."""
        folder = self.project_folder()
        with contextlib.suppress(RuntimeError):  # the tab that Qt is taking down at exit
            if folder is not None:
                self.system.set_folder(folder, self._open_harness_in(folder.resolve()))
            elif self.system.folder is not None:
                self.system.refresh()

    def _remember_diagram(self, folder: Path) -> None:
        """Put the block diagram of `folder` on the recent list once it is a file, and tell the
        Block diagram action (a first Save turns "start" into "open")."""
        path = blocks_path(folder)
        with contextlib.suppress(RuntimeError):  # the window that Qt is taking down at exit
            if path.is_file():
                self.recent.add(path)
            self._update_block_action()

    def open_project_diagram(self) -> BlockEditor | None:
        """Block diagram (toolbar, File menu, start card, Ctrl+Shift+B): the System tab with the
        block diagram of the project of the open harness, with the interfaces that it implements
        selected; with no harness open, the System tab of the last project, else the person
        chooses the project folder."""
        folder = self.project_folder() or self.system.folder
        ids = list(self.store.doc.meta.harness.implements)
        if folder is not None and ids and blocks_path(folder).is_file():
            return self.show_in_block_diagram(ids)
        return self.show_block_diagram(folder)

    def _update_block_action(self) -> None:
        """The tooltip of Block diagram says what a click opens now."""
        act = self.actions_.get("block_diagram")
        if act is None:
            return
        folder = self.project_folder()
        if folder is None:
            tip = S.BLOCKS_TIP_CHOOSE
        elif not blocks_path(folder).is_file():
            tip = S.BLOCKS_TIP_START.format(folder=folder)
        elif ids := self.store.doc.meta.harness.implements:
            tip = S.BLOCKS_TIP_SELECT.format(folder=folder, ids=", ".join(ids))
        else:
            tip = S.BLOCKS_TIP_OPEN.format(folder=folder)
        if act.toolTip() != tip:
            act.setToolTip(tip)

    # ---- the harness and the block diagram of its project (R26) -------------------------------
    def project_folder(self) -> Path | None:
        """The project folder of the open harness: its folder, or the folder of the block
        diagram that a new harness was made from."""
        path = self.store.path
        return path.parent if path is not None else self.new_folder

    def project_diagram(self) -> tuple[Diagram | None, str | None]:
        """The block diagram of the project folder of the open harness, or why there is none."""
        folder = self.project_folder()
        if folder is None:
            return None, None
        path = blocks_path(folder)
        if not path.is_file():
            return None, S.IMPLEMENTS_NO_DIAGRAM
        try:
            return load_blocks(path, self.types if self.config_dir else None), None
        except (OSError, BlocksError) as exc:
            return None, S.IMPLEMENTS_UNREADABLE.format(error=exc)

    def _open_harness_in(self, folder: Path) -> str | None:
        path = self.store.path
        if path is None or path.parent.resolve() != folder:
            return None
        return path.name

    def _tell_system(self) -> None:
        """The file name or the saved state changed: the System tab highlights the open harness
        and reads the harnesses again for the status."""
        if self.store.path is not None:
            self.new_folder = None
            self.save_hint = None
        editor = self.system.editor
        if editor is None or self.system.folder is None:
            return
        with contextlib.suppress(RuntimeError):  # the tab that Qt is taking down
            editor.set_open_harness(self._open_harness_in(self.system.folder))
            if self.store.is_saved:
                editor.harnesses_changed()

    def show_in_block_diagram(self, ids: list[str]) -> BlockEditor | None:
        """The System tab with the block diagram of the project and the interfaces `ids`
        selected."""
        editor = self.show_block_diagram(self.project_folder())
        if editor is not None:
            editor.select_interfaces(ids)
        return editor

    def new_harness_from_links(self, doc: HarnessDoc, folder: Path) -> bool:
        """A new harness made from interfaces of the block diagram of `folder`: open, not saved
        (Save asks for its name in `folder`), after the question about unsaved work."""
        if not self.confirm_discard():
            return False
        ids = ", ".join(doc.meta.harness.implements)
        self.store.new_from(doc, S.NEW_FROM_LINKS.format(ids=ids))
        self.untitled.drop()
        self._hold(None)
        self.new_folder = Path(folder)
        self.set_config_dir(self.config_next_to(self.new_folder / S.DEFAULT_FILE_NAME))
        self.tabs.setCurrentWidget(self.harness_page)
        self.canvas.fit()
        kind = doc.meta.harness.kind or S.NOT_SET
        self.show_message(S.NEW_FROM_LINKS_DONE.format(kind=kind, ids=ids, folder=folder))
        self.raise_()
        self.activateWindow()
        return True

    def implement_interfaces(self, ids: list[str]) -> bool:
        """Add the interfaces `ids` to `harness.implements` of the open harness (one undo step)."""
        if self.store.path is None and self.store.is_empty:
            self.show_message(S.IMPLEMENT_NO_HARNESS)
            return False
        have = list(self.store.doc.meta.harness.implements)
        new = [i for i in ids if i not in have]
        if not new:
            self.show_message(S.IMPLEMENT_NOTHING_NEW.format(ids=", ".join(ids)))
            return False

        def edit(doc: HarnessDoc) -> bool:
            set_harness_meta(doc, "implements", [*have, *new])
            return True

        if self.store.apply(S.UNDO_IMPLEMENT.format(ids=", ".join(new)), edit) is None:
            return False
        self.show_message(S.IMPLEMENTED.format(ids=", ".join([*have, *new])))
        return True

    def show_devices(self) -> DeviceWindow:
        dialog = self._dialog(
            "devices", lambda: DeviceWindow(self.store, lambda: self.config_dir, self)
        )
        assert isinstance(dialog, DeviceWindow)
        return dialog

    def save_as_device(self) -> Dialog | None:
        """Insert > Save as device… (and the menu of a connector on the canvas): the connectors
        selected in the harness in a window, as the connectors of one device of the library,
        to check and save (`DeviceWindow.save_selection_as_device`). Without a selected
        connector the status bar says what to do and no window opens."""
        self.commit_edits()
        if not any(split_id(i)[0] in ("conn", "pin") for i in self.store.selection):
            self.show_message(S.SAVE_AS_DEVICE_NONE)
            return None
        return self.show_devices().save_selection_as_device()

    def show_requirements(self) -> Dialog | None:
        """Design > Requirements…: the known requirement IDs of the project
        (`config/requirements.csv` of the config folder; without one, `config/` in the project
        folder, made with the first requirement), saved at each change
        (`hds.gui.requirements_dialog`). None: no project folder was chosen."""
        from hds.gui.requirements_dialog import RequirementsDialog

        config = self.config_dir
        if config is None:
            folder = self.project_folder() or self.ask_project_folder()
            if folder is None:
                self.show_message(S.REQS_NO_FOLDER)
                return None
            config = Path(folder) / "config"
        old = self.dialogs.get("requirements")
        if isinstance(old, RequirementsDialog) and old.config_dir != config:
            old.close()
            del self.dialogs["requirements"]

        def make() -> Dialog:
            d = RequirementsDialog(config, self, project=self.project_folder)
            d.changed.connect(lambda: self._requirements_written(config))
            d.files_followed.connect(self.requirement_followed)
            return d

        fresh = "requirements" not in self.dialogs
        dialog = self._dialog("requirements", make)
        if isinstance(dialog, RequirementsDialog) and not fresh:
            dialog.reload()  # the file can have changed since the window was open
        return dialog

    def requirement_followed(self, changes: list[project_rename.Change]) -> None:
        """Design > Requirements… renamed an ID in files of the project (or took it back,
        HF2-15). The sidecar of the open harness: saved work is read again, unsaved work gets
        the same IDs as one undo step. The block diagram is read again."""
        path = self.store.path
        meta = meta_path_for(path).resolve() if path is not None else None
        mine = [c for c in changes if meta is not None and c.path.resolve() == meta]
        if path is not None and mine and self.store.disk_changed():
            if self.store.is_saved:
                try:
                    self.store.reload()
                except OPEN_ERRORS as exc:
                    self.store.accept_disk()
                    self.show_message(S.CANNOT_RELOAD.format(name=path.name, error=exc))
            else:
                ids = {c.old: c.new for c in mine}
                undo = S.CARRY_UNDO_TEXT.format(old=mine[0].old, new=mine[0].new)
                self.store.apply(undo, lambda d: rename_reqs(d, ids))
                self.store.accept_disk()
        if any(c.path.name == BLOCKS_FILE for c in changes):
            self.system.refresh(force=True)

    def _requirements_written(self, config: Path) -> None:
        """The first requirement made the config folder of the project: the rules read it."""
        if self.config_dir is None and config.is_dir():
            self.set_config_dir(config)

    def set_config_dir(self, folder: object) -> None:
        self.config_dir = Path(str(folder)) if folder is not None else None
        self.load_parts()

    def naming(self) -> Naming:
        """How the project writes its signal names (the reviewed naming.json of the config
        folder, `hds.signal_names`), for Connect by signal names, as the rules read it."""
        try:
            f = config_for(self.config_dir, self.store.doc.meta).file("naming")
        except (ConfigError, OSError):
            return BUILT_IN  # the message comes from load_parts
        return naming_of(f.values()) if f.usable else BUILT_IN

    def load_parts(self) -> int:
        """The parts of the reviewed parts.json of the config folder, for the part pickers, and
        the reviewed role_map of naming.json, for the (auto) roles."""
        self._parts_kind = self.store.doc.meta.harness.kind
        old = (self.parts, self.roles, self.types)
        try:
            self.types = project_types(self.config_dir)
        except ConfigError:
            self.types = SHIPPED  # the message comes from config_for below
        try:
            config = config_for(self.config_dir, self.store.doc.meta)  # the files of its kind
            self.parts = dict(reviewed_parts(config))
            self.roles = role_map(config)
        except (ConfigError, OSError) as exc:
            self.parts = {}
            self.roles = {}
            self.show_message(S.PARTS_UNREADABLE.format(error=exc))
        if (self.parts, self.roles, self.types) != old:  # the pickers and role hints change
            self.inspector.rebuild()
        self.add_connector_parts()
        return len(self.parts)

    def show_getting_started(self) -> TextDialog:
        dialog = self._dialog(
            "help", lambda: TextDialog(S.GETTING_STARTED_TITLE, S.GETTING_STARTED, self)
        )
        assert isinstance(dialog, TextDialog)
        return dialog

    def show_about(self) -> TextDialog:
        dialog = self._dialog("about", lambda: TextDialog(S.ABOUT_TITLE, about_text(), self))
        assert isinstance(dialog, TextDialog)
        return dialog
