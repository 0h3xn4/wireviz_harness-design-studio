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
`group_wires` and `ungroup_cable`; Insert > Add solder joint… asks for the inputs and outputs. The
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
until the person chooses. When the session ends (a Windows sign-out or restart, or a setup that
closes the program through the Restart Manager), the window writes the autosave copy at once, as
a safety net, and then asks as at every close (`session_end`, review list entry 4 of 6.38.0);
only a session manager that allows no question gets no question (INST-02 and INST-03): the file
itself is not written then. When the session goes on after all (the sign-out was called off),
the first key or mouse press of the person makes the close ask again (CHKH-06). Typed text of
the other windows (the tables of Edit device, a waiver reason, a Config value) has no copy: the
start card of the next Workbench names those windows after a session end without a question.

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

View > Connection overview (`hds.gui.overview_view`, R102) shows the harness on the Harness tab as
its connection overview in place of the wire canvas (the wires grouped by end pair and role
class, the joints as circles, the connector labels and item numbers); a click on a line selects
its wires.

The window title names the folder of the file too (two copies of one file look different), and
View > Zoom in, Zoom out and Fit to window zoom the canvas (or the diagram of the Preview tab).

The code of the window is in layers, one class per module, each on top of the one below it
(`hds.gui.window_base` lists them): the file commands (`hds.gui.file_commands`), the project
and its block diagram (`hds.gui.project_commands`), the edits (`hds.gui.edit_commands`), the
windows of the menus (`hds.gui.dialog_commands`) and the actions, menus and toolbar
(`hds.gui.window_actions`). This module makes the widgets and connects their signals."""

from __future__ import annotations

import contextlib
import sys
from collections.abc import Callable
from pathlib import Path, PurePath

from PySide6.QtCore import QEvent, QObject, Qt, QTimer
from PySide6.QtGui import QCloseEvent, QGuiApplication, QSessionManager, QShowEvent
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QGraphicsView,
    QLabel,
    QSplitter,
    QStackedWidget,
    QWidget,
)

from hds.connection_list import ViewCache
from hds.device_pins import ProjectPinsCache
from hds.git_author import last_author
from hds.gui import crash_copies, graphviz_check, recent, untitled, window_base
from hds.gui import strings as S
from hds.gui.a11y import name_controls
from hds.gui.appicon import app_icon
from hds.gui.commands import DocStore
from hds.gui.file_commands import session_gone_text
from hds.gui.fill_count import watch_window_thread, window_in_use
from hds.gui.go_to import GoToCache
from hds.gui.go_to_warm import GoToWarm
from hds.gui.harness_canvas import HarnessCanvas
from hds.gui.icons import icon
from hds.gui.inspector import Inspector
from hds.gui.overview_view import OverviewView
from hds.gui.pin_matrix_tab import PinMatrixTab
from hds.gui.pin_table import Words, built_in_words
from hds.gui.preview_pane import PreviewPane
from hds.gui.recent import RecentFiles
from hds.gui.start_card import StartCard
from hds.gui.status_fields import StatusFields
from hds.gui.system_tab import SystemTab
from hds.gui.theme import mark
from hds.gui.window_actions import WindowActions
from hds.gui.window_base import Tabs
from hds.gui.wires_table import WiresTable
from hds.provenance import read_graphviz_version_later
from hds.vocabulary import SHIPPED

#: The time from the first change that is not saved to its autosave copy.
AUTOSAVE_MS = 60_000

#: When the start card asks whether Graphviz is there: after the window shows, not before.
GRAPHVIZ_CHECK_MS = 300

#: After an answer to the questions of a session end, the time after which a Workbench that still
#: runs says that it was not closed: a session that ends closes it within a second or two, and a
#: setup that runs without its windows gives up after about 5 s and leaves the old program
#: (WIN42-06).
SESSION_GONE_MS = 10_000

TAB_ICONS = ("harness", "wires", "pin_matrix", "preview")

_WATCHED = "hds_status_watch"  # a view whose zoom and keys the status bar follows


def folder_text(path: PurePath) -> str:
    """The last two folders of the folder of `path` (`projB/rev_B`; on Windows `projB\\rev_B`, as
    every other path of the Workbench: WALKWIN-05), or its one folder."""
    folder = Path(path).resolve().parent if not path.is_absolute() else path.parent
    parts = [p for p in folder.parts[-2:] if p not in (folder.anchor, "")]
    return str(type(folder)(*parts)) if parts else str(folder)


# the settings key of the windows whose typed text a session end could not keep (CHKH-06)
DROPPED_KEY = "session/dropped_drafts"
# a person's input: after a session end, the session goes on (CHKH-06)
PERSON_INPUT = frozenset(
    {
        QEvent.Type.KeyPress,
        QEvent.Type.MouseButtonPress,
        QEvent.Type.NonClientAreaMouseButtonPress,  # the title bar, its X (Windows)
        QEvent.Type.TouchBegin,
        QEvent.Type.Wheel,
    }
)


class _SessionGoesOn(QObject):
    """Watches the whole application after a session end (CHKH-06): a key or mouse press means
    that a person works on, so the sign-out was called off, and the close must ask again. Only
    a person's input counts, not the window becoming active: a setup that closes other programs
    can make the Workbench active while the session ends, and a question then blocked the
    setup (INST-02)."""

    def __init__(self, parent: QObject, resumed: Callable[[], None]) -> None:
        super().__init__(parent)
        self.resumed = resumed

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802 (Qt name)
        if event.type() in PERSON_INPUT:
            self.resumed()
        return False


class MainWindow(WindowActions):
    def __init__(self, store: DocStore | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        watch_window_thread()  # a drawing in the worker lets the window thread go first (LAG4-03)
        self.store = store if store is not None else DocStore(self)
        self.config_dir = None
        self._parts_kind = None  # the harness kind of `parts` and `roles`
        self.error_box = None  # the last failed Open or Save (not modal)
        self._message_fresh = False  # a message of the action that runs now (see `_edited`)
        self.dialogs = {}
        # the project folder of a new harness made from the block diagram (R26), until it is saved
        self.new_folder = None
        # the file that Save As suggests for a new harness made by an import, until it is saved
        self.save_hint = None
        self.actions_ = {}
        self.lock = None
        self.parts = {}
        # the block types, models, interface types and harness kinds of the config folder
        self.types = SHIPPED
        self.store.types = lambda: self.types  # the pigtail colour codes of new wires (R94)
        # why config/types.json cannot be read (UPG-09): the edits that name things from it wait
        self.types_problem: str | None = None
        self.config_problem: str | None = None
        self.session_ending = False  # True while the questions of a session end are up (UPG-16)
        self.store.types_problem = self._types_problem_now
        self.roles = {}  # the reviewed role_map of naming.json (REQ-GUI-19)
        # the direction words and pin table headings of naming.json (R104 TPL-05)
        self.pin_words: Words = built_in_words()
        self.recent = RecentFiles(self)
        self._git_path = None
        self._git_author = None
        self._checking_disk = False
        self._shown = False  # the first show gives the focus to the start card
        # the text of the last Copy and the places of its blocks: Paste puts the new blocks
        # near them
        self._copied = None
        self._pin_views = ViewCache()  # Go to… device pins (R155): read again only when changed
        self._pin_cache = ProjectPinsCache()
        self._go_to_cache = GoToCache()  # Go to… reads a harness again only when it changed
        self._go_to_warm = GoToWarm(self)  # ... and a worker makes it ready (SPD-01)
        self._go_to_project: Path | None = None  # the project of the System tab they are for
        self.autosave_timer = QTimer(self)
        self.autosave_timer.setSingleShot(True)
        self.autosave_timer.setInterval(AUTOSAVE_MS)
        self.autosave_timer.timeout.connect(self.autosave_now)
        self.untitled = untitled.UntitledAutosave()  # the copy of work without a file name
        # INST-02: the session ends (a sign-out, a restart, the Restart Manager of a setup) and
        # the questions were answered, or nobody can answer and the copy of the unsaved work is
        # written: the close asks nothing
        self._session_copy = False
        self._session_watch = _SessionGoesOn(self, self._session_resumed)

        self.canvas = HarnessCanvas(self.store)
        self.overview = OverviewView(self.store, lambda: self.config_dir)
        self.wires = WiresTable(self.store, config_dir=lambda: self.config_dir)
        self.preview = PreviewPane(self.store)
        self.pin_matrix = PinMatrixTab(self.store)
        self.inspector = Inspector(
            self.store,
            parts=lambda: self.parts,
            roles=lambda: self.roles,
            words=lambda: self.pin_words,
            diagram=self.project_diagram,
            types=lambda: self.types,
        )
        self.start_card = StartCard()
        self.harness_page = QStackedWidget()
        self.harness_page.addWidget(self.start_card)
        self.harness_page.addWidget(self.canvas)
        self.harness_page.addWidget(self.overview)  # View > Connection overview (R102)
        self.tabs = Tabs()
        self.tabs.setDocumentMode(True)
        self.tabs.tabBar().setAccessibleName(S.TAB_BAR)
        self.tabs.setAccessibleName(S.TABS_NAME)
        # the page stacks get a word for a screen reader, not "layered pane" (A11Y2-10)
        self.harness_page.setAccessibleName(S.HARNESS_PAGE)
        tab_pages = self.tabs.findChild(QStackedWidget, "qt_tabwidget_stackedwidget")
        if tab_pages is not None:  # the page stack of QTabWidget, by its Qt name
            tab_pages.setAccessibleName(S.TAB_PAGES)
        for page, label, name in zip(
            (self.harness_page, self.wires, self.pin_matrix, self.preview),
            S.TABS,
            TAB_ICONS,
            strict=True,
        ):
            self.tabs.addTab(page, icon(name), label)
        # the System tab first: the block diagram of the project, the canvas of the harness work
        self.system = SystemTab(
            config_folder=lambda: self.config_dir,
            types=lambda: self.types,
            lock_files=window_base.LOCK_FILES,
        )
        self.tabs.insertTab(0, self.system, icon("blocks"), S.SYS_TAB)
        self.tabs.setTabToolTip(0, S.SYS_TAB_TIP)
        self.tabs.setCurrentWidget(self.harness_page)  # the window starts empty (rule 7)
        self.tabs.currentChanged.connect(self._tab_changed)
        app = QApplication.instance()
        if isinstance(app, QApplication):  # a click or Tab into a field: the readers wait
            app.focusChanged.connect(lambda *_: window_in_use())
        self._make_filter()
        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.addWidget(self.tabs)
        self.splitter.addWidget(self.inspector)
        self.splitter.setStretchFactor(0, 1)
        self.splitter.setStretchFactor(1, 0)
        # room for the values of the Inspector (VIS-11): about 400 px at 1280, where 340 cut
        # the title, the serial number and the kind of a harness (VIS10-08)
        self.splitter.setSizes([880, 400])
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
        card.help_button.clicked.connect(lambda: self.show_manual())
        card.config_requested.connect(self.setup_config)
        card.library_requested.connect(lambda folder: self.setup_config(folder, "library.folder"))
        card.diagram_requested.connect(self.setup_diagram)
        card.sample_button.clicked.connect(lambda: self.open_sample())
        card.pin_requested.connect(self.pin_recent)
        card.remove_requested.connect(self.remove_recent)
        card.clear_requested.connect(self.recent.clear)
        self.system.open_harness_requested.connect(self.open_file)
        # a row of Pins of OBC… (R155): the harness with the wire of the pin selected
        self.system.show_in_harness_requested.connect(self.show_in_harness)
        self.system.harnesses_ready.connect(self.warm_go_to)  # SPD-01
        self.system.editor_changed.connect(self._forget_go_to)  # V645-S-03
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
        self.store.changed.connect(self._session_resumed)
        app = QGuiApplication.instance()
        if isinstance(app, QGuiApplication):
            app.commitDataRequest.connect(self.session_end)
        # a step is on the stack only after `changed`: a title edit of a new harness counts
        # once it is (CHK-B13)
        self.store.undo_stack.indexChanged.connect(self._step_done)
        self.store.path_changed.connect(self._update_title)
        self.store.message.connect(self.show_message)
        self.store.changed.connect(self._edited)
        self.store.changed.connect(self._fill_filter)
        self.inspector.pin_table_requested.connect(self.show_pin_table)
        self.inspector.diagram_requested.connect(self.show_in_block_diagram)
        self.inspector.connector_renamed.connect(self.connector_renamed)
        self.inspector.canvas_requested.connect(self.focus_work)  # Esc in a field (R109)
        self.inspector.refusals_changed.connect(self._update_title)  # R158
        self.inspector.types_requested.connect(self.show_types_at)  # REC-17
        self.canvas.inspector_requested.connect(self.focus_inspector)  # Enter on the canvas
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
        self._show_dropped()
        sample = self.sample_example()
        card.set_sample(sample.about if sample is not None else None)
        # Graphviz can stop the work (Preview, Export): asked once the window shows, in a
        # worker, so that a `dot` that does not answer does not hold the window (WIN42-02)
        self.graphviz_asked = 0  # the number of the newest check of Graphviz
        self.graphviz_checked = None  # its answer; None: none came yet
        self.graphviz_jobs = graphviz_check.StartChecks(self, self._graphviz_answered)
        QTimer.singleShot(GRAPHVIZ_CHECK_MS, self, self.check_graphviz_later)
        # the version of Graphviz (provenance) in the background: a window that checks the
        # outputs never waits for a `dot` that does not answer (HF10-02)
        read_graphviz_version_later()
        self._update_state()
        self._update_title()
        self._update_block_action()
        self.menuBar().setAccessibleName(S.MENU_BAR)
        if sys.platform == "win32":
            # NVDA says each new ancestor of the focus: a named panel round the named area was
            # "Inspector, grouping. Inspector, grouping" (A11YWIN-05); the area alone is named
            self.inspector.scroll_area.setAccessibleName(S.INSPECTOR_NAME)
        else:
            self.inspector.setAccessibleName(S.INSPECTOR_NAME)  # also of its area (HF7-25)
        name_controls(self)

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

    def _forget_go_to(self) -> None:
        """The System tab shows another project, or none: what Go to… kept of the one before
        goes, and its warm-up stops (V645-S-03: 70-140 MB of a big project stayed after it was
        closed). Go to… reads again what it needs when it opens."""
        editor = self.system.editor
        folder = Path(editor.folder) if editor is not None else None
        if folder == self._go_to_project:
            return
        self._go_to_project = folder
        self._go_to_warm.call_off()
        self._go_to_cache.clear()
        self._pin_views = ViewCache()
        self._pin_cache = ProjectPinsCache()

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
            QTimer.singleShot(0, self, self._update_status_fields)  # dropped with the window
        if watched is getattr(self, "toolbar", None) and event.type() in (
            QEvent.Type.Resize,
            QEvent.Type.LayoutRequest,
            QEvent.Type.FontChange,
        ):
            self._fit_file_label()
        return super().eventFilter(watched, event)

    # ---- state ------------------------------------------------------------------------------
    def _update_state(self, keep_tab_bar: bool = False) -> None:
        empty = self.store.is_empty
        home = self.harness_page.currentWidget() is self.start_card
        overview = self.actions_["connection_overview"].isChecked()
        work = self.overview if overview else self.canvas
        self.harness_page.setCurrentWidget(self.start_card if empty else work)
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
            "compare_file",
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
            "connection_overview",
        ):
            self.actions_[key].setEnabled(not empty)
        # Arrange blocks: the blocks of the harness canvas, not those of the System tab
        self.actions_["arrange"].setEnabled(
            not empty and self.tabs.currentWidget() is not self.system
        )
        # Connect pins needs a connector to choose (AUD-58)
        self.actions_["connect_pins"].setEnabled(bool(self.store.doc.connectors))
        # Tab walks the connectors of the canvas while it shows one (else Tab moves the focus)
        walkable = bool(self.store.doc.connectors) and not overview
        walkable = walkable and self.tabs.currentWidget() is self.harness_page
        for key in ("next_connector", "previous_connector"):
            self.actions_[key].setEnabled(walkable)
        self.filter_box.setVisible(
            not empty and self.tabs.currentWidget() is self.harness_page and not overview
        )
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
        shown = current is not self.system and not (empty and current is self.harness_page)
        held = self.focusWidget()
        if (
            not shown
            and current is not None
            and held is not None
            and self.inspector.isAncestorOf(held)
        ):
            # the focus goes straight to the tab that shows, not first through the hidden panel
            # and the next widget of the chain (A11Y3 O1, R158: a magnifier jumped to 0,0)
            self.go_to_tab(current)
        self.inspector.setVisible(shown)
        self._fit_tools_to_tab()
        self._update_status_fields()
        # the Diagram menu only with a project on the System tab (an empty window stays small:
        # rule 7); before its diagram it holds Create diagram (HF4-21). On the other tabs its
        # entries would change the hidden diagram unseen (VIS10-01)
        has_project = self.system.editor is not None or self.system.folder is not None
        self.diagram_menu.menuAction().setVisible(has_project and current is self.system)
        self._update_undo()
        self.tabs.fit_corner()
        self._focus_canvas(keep_tab_bar)
        self._refresh_find()

    def _update_title(self) -> None:
        title = self.store.title()
        if self.store.is_saved and self.inspector.held_refusals():
            # a typed value that the file did not take is unsaved work too (R158, HF9-13 rest)
            title = S.UNSAVED_SUFFIX.format(name=title)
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

    def _types_problem_now(self) -> str | None:
        """Why config/types.json cannot be read, asked by an edit that needs the types: the file
        is read again first, so that the edit goes on once the file was fixed (or a newer HDS
        wrote it and was undone) without opening the project again (UPG-09)."""
        if self.types_problem is not None:
            self.load_parts()
        return self.types_problem

    def _edited(self) -> None:
        """The document changed: a message of an earlier action (an error that was solved) goes;
        a message of this action stays. A new harness kind reads the part list of its kind."""
        if not self._message_fresh:
            self.statusBar().clearMessage()
        if self.store.doc.meta.harness.kind != self._parts_kind:
            self.load_parts()

    def _tab_changed(self, index: int) -> None:
        window_in_use()  # the readers in the background wait while the tab draws (LAG-10)
        if self.tabs.widget(index) is self.preview:
            self.preview.bring_up(quiet=True)  # the focus coming in reads it (A11YWIN-07)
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

    def changeEvent(self, event: QEvent) -> None:
        super().changeEvent(event)
        if event.type() == QEvent.Type.ActivationChange and self.isActiveWindow():
            self.check_disk()
            if self.store.path is not None:
                self.show_git_author(again=True)  # a commit made while the window was away
            self._update_block_action()  # a block diagram saved while the window was away
            self.system.refresh()  # a diagram or a harness changed while the window was away

    def showEvent(self, event: QShowEvent) -> None:  # noqa: N802 (Qt name)
        """The first show: the last work of the start card holds the keyboard focus (Enter
        opens it)."""
        super().showEvent(event)
        if not self._shown:
            self._shown = True
            if self.harness_page.currentWidget() is self.start_card:
                QTimer.singleShot(0, self, self.start_card.focus_first)

    def session_end(self, manager: QSessionManager | None = None) -> bool:
        """INST-02, INST-03, review list entry 4 of 6.38.0: Windows (a sign-out, a restart, the
        Restart Manager of a setup, also of the setup wizard) or the desktop session ends the
        Workbench. First the unsaved work goes into its autosave copy, as a safety net: Windows
        can still end a program whose question nobody answers (a silent setup does after a
        while). Then the Workbench asks as at every close (Save / Discard / Cancel, and the
        typed text of the other windows), in front of the other windows. Save writes the file,
        Discard drops the copy, Cancel calls the session end off (`manager.cancel()`). After an
        answer the close that follows asks nothing more.

        When the session manager allows no question (`allowsInteraction()` false, a desktop
        session at its last step), nobody can answer: the copy holds the work and the close
        asks nothing. The person's file is not written; the start card says "unsaved changes
        kept" on the row of the file, and opening the file offers the copy, as after a crash; a
        harness without a file name (or whose folder takes no copy) gets the copy of the
        settings folder, which the start card offers. A value still being typed in the
        Inspector or a table goes into the copy too. The block diagram has no copy: it is
        written at each change. True when the work is kept, saved or discarded (or there was
        none); False when the person chose Cancel, or when no copy could be written and nobody
        can answer (the close then asks as before)."""
        with contextlib.suppress(Exception):  # a refused value: the copy holds the rest
            self.commit_edits()
        self.autosave_timer.stop()
        kept = self._write_session_copy()
        if manager is None or manager.allowsInteraction():
            return self._ask_at_session_end(manager)
        self._session_copy = kept
        if kept:  # else the close asks as before, also about the typed text
            self._keep_dropped(self.typed_drafts())
            self._watch_session()
        return kept

    def _write_session_copy(self) -> bool:
        """The copy of the unsaved work at a session end (none needed: True); False when no
        copy could be written."""
        store = self.store
        if store.path is not None and not store.read_only and store.write_autosave():
            self.untitled.drop()  # the copy next to the file stands for the work
            return True
        if store.is_saved and (store.path is not None or not store.has_work):
            store.drop_autosave()  # nothing to keep
            self.untitled.drop()
            return True
        # no file name, a read-only file, or a folder that takes no copy (a full disk)
        try:
            self.untitled.write(store.doc, crash_copies.origin_of(self))
        except OSError:
            return False
        return True

    def _ask_at_session_end(self, manager: QSessionManager | None) -> bool:
        """The questions of the close at a session end (review list entry 4 of 6.38.0). The
        window comes to the front first, so that a setup wizard does not hide the question. An
        answer (Save or Discard) lets the close go on without a second question; Cancel calls
        the session end off. The copy is kept until the answer, and dropped with it."""
        if self.isMinimized():
            self.showNormal()
        self.raise_()
        self.activateWindow()
        self.session_ending = True  # the questions say why they come now (UPG-16)
        try:
            go = self.confirm_close_project() and self.confirm_drafts() and self.confirm_discard()
        finally:
            self.session_ending = False
        if manager is not None:
            if not go:
                manager.cancel()
            manager.release()
        if not go:  # the person works on: the copy stays an autosave copy, the timer runs
            self._session_copy = False
            if not self.store.is_saved:
                self.autosave_timer.start()
            return False
        self.store.drop_autosave()  # the work is saved, or the person discarded it
        self.untitled.drop()
        self._keep_dropped([])
        self._session_copy = True  # answered: the close asks nothing more
        self._watch_session()
        QTimer.singleShot(SESSION_GONE_MS, self, self._session_gone)
        return True

    def _session_gone(self) -> None:
        """The Workbench still runs some seconds after the answer: the session end that asked
        did not close it (a setup without its windows gave up and changed nothing, another
        program called the sign-out off). The status line says so, so that nobody takes the
        program for updated (WIN42-06)."""
        self.show_message(session_gone_text())

    def _watch_session(self) -> None:
        """After a session end that the close follows without a question: a key or mouse press
        of a person means that the session goes on (CHKH-06)."""
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self._session_watch)

    def _session_resumed(self) -> None:
        """A change after the copy, or a key or mouse press of a person (CHKH-06): the session
        end was called off, so the close asks again, and the start card of the next Workbench
        names no dropped window."""
        if not self._session_copy:
            return
        self._session_copy = False
        app = QApplication.instance()
        if app is not None:
            app.removeEventFilter(self._session_watch)
        self._keep_dropped([])

    @staticmethod
    def _keep_dropped(names: list[str]) -> None:
        """Note the windows whose typed text the session end drops (none: forget the note)."""
        with contextlib.suppress(Exception):  # the note is a help, not the work
            store = recent.settings()
            if names:
                store.setValue(DROPPED_KEY, names)
            else:
                store.remove(DROPPED_KEY)
            store.sync()

    def _show_dropped(self) -> None:
        """The start card names the windows whose typed text the last session end dropped,
        once (CHKH-06)."""
        store = recent.settings()
        value = store.value(DROPPED_KEY, [])
        if isinstance(value, str):  # QSettings gives one text for a list of one
            names = [value]
        else:
            names = [str(v) for v in value] if isinstance(value, list) else []
        if names:
            store.remove(DROPPED_KEY)
            store.sync()
        self.start_card.set_dropped(names)

    def show_types_at(self, section: str) -> QDialog | None:
        """Design > Types of the project… at the list `section` (`terminations`,
        `harness_kinds`): "Add…" at the end of a list of the Inspector (REC-17)."""
        dialog = self.show_types()
        box = getattr(dialog, "section", None)
        if isinstance(box, QComboBox) and box.findData(section) >= 0:
            box.setCurrentIndex(box.findData(section))
        return dialog

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._session_copy:  # the session ends: the copy holds the work (INST-02)
            for dialog in self.dialogs.values():
                close = getattr(dialog, "close_now", dialog.close)
                close()
            self.system.close_project()
            self._go_to_warm.shut()
            self.untitled.release()  # kept for the start card of the next Workbench
            self._hold(None)
            event.accept()
            return
        if not self.confirm_close_project() or not self.confirm_drafts():
            event.ignore()
            return
        if not self.confirm_discard():
            event.ignore()
            return
        for dialog in self.dialogs.values():  # confirm_drafts asked about typed text
            close = getattr(dialog, "close_now", dialog.close)
            close()
        self.autosave_timer.stop()
        self.system.close_project()  # the diagram is saved at each change: its lock goes
        self._go_to_warm.shut()
        self.store.drop_autosave()  # the work is saved, or the person discarded it
        self.untitled.drop()
        self._hold(None)
        event.accept()
