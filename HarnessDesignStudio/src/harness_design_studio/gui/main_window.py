# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Main window: top bar, banners, main tabs, project panel with the interface table, inspector, status bar."""

import contextlib
import hashlib
import html
import json
import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import date
from functools import partial
from pathlib import Path
from typing import Any

from pydantic import ValidationError
from PySide6.QtCore import (
    QByteArray,
    QEvent,
    QEventLoop,
    QObject,
    QSettings,
    QSize,
    QStandardPaths,
    Qt,
    QThread,
    QTimer,
    QUrl,
    Signal,
)
from PySide6.QtGui import (
    QAction,
    QActionGroup,
    QCloseEvent,
    QCursor,
    QGuiApplication,
    QKeySequence,
    QShowEvent,
)
from PySide6.QtWidgets import (
    QAbstractScrollArea,
    QApplication,
    QComboBox,
    QDialog,
    QDockWidget,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProgressDialog,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QToolBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from harness_design_studio import __version__
from harness_design_studio.core import (
    asbuilt,
    branching,
    cable_ends,
    checks,
    configcheck,
    device_library,
    document,
    drc,
    edit,
    library_import,
    library_link,
    library_pointer,
    manual_harness,
    part_approval,
    plan_config,
    review,
)
from harness_design_studio.core import label_format as core_label_format
from harness_design_studio.core import links as core_links
from harness_design_studio.core import signal_map as core_signal_map
from harness_design_studio.core import splices as core_splices
from harness_design_studio.core import templates as core_templates
from harness_design_studio.core import workflow as core_workflow
from harness_design_studio.core.commands import Op, Put
from harness_design_studio.core.drc import by_rule
from harness_design_studio.core.errors import HarnessError, ProjectLockedError
from harness_design_studio.core.generate import segmentation
from harness_design_studio.core.generate.engine import (
    GenerationCancelled,
    GenerationPlan,
    plan_generation,
)
from harness_design_studio.core.generate.lengths import length_reference
from harness_design_studio.core.import_record import CHANGED, CachedHasher, check_sources
from harness_design_studio.core.io.layout import model_hash
from harness_design_studio.core.io.migrate import current_version
from harness_design_studio.core.io.upgrade import UpgradeError, format_of
from harness_design_studio.core.links import far_device_names_on, natural_key
from harness_design_studio.core.model import Harness, Project
from harness_design_studio.core.model.physical import LOOSE_ROLE, TBD_PART_ID
from harness_design_studio.core.open_data import data_files
from harness_design_studio.core.outputs.build import (
    OutputsCancelled,
    OutputSet,
    build_outputs,
    drawings_exported,
    harness_plan_exported,
    icd_exported,
    write_outputs,
)
from harness_design_studio.core.outputs.verify import verify_outputs
from harness_design_studio.core.shield_ends import reference_wire
from harness_design_studio.core.validation import plan_notes
from harness_design_studio.core.vcs.hashing import content_hash
from harness_design_studio.core.vcs.lockview import field_lock_reason
from harness_design_studio.core.vcs.release import (
    asbuilt_gate_on,
    asbuilt_open,
    kind_again,
    last_baseline,
    loose_ends_of,
    pinout_note,
    plan_new_version,
    plan_release,
    plan_submit_review,
    release_blockers,
    review_note,
    role_blockers,
    unapproved_parts,
)
from harness_design_studio.core.vcs.report import baselines_of, changelog_rows, working_diff
from harness_design_studio.core.vcs.roles import distinct_roles_on
from harness_design_studio.core.vcs.versions import sort_versions
from harness_design_studio.core.verify import VerifyReport
from harness_design_studio.gui import (
    all_settings,
    areas,
    diagram_export,
    folders,
    recent,
    strings,
    weblinks,
)
from harness_design_studio.gui.asbuilt_page import AsBuiltPage
from harness_design_studio.gui.assumptions_dialog import AssumptionsDialog
from harness_design_studio.gui.cable_end_dialog import CableEndDialog
from harness_design_studio.gui.canvas import DiagramView, ZoomIndicator
from harness_design_studio.gui.checks_panel import ChecksPanel, PendingValuesLink
from harness_design_studio.gui.command_palette import CommandPalette, PaletteEntry
from harness_design_studio.gui.controller import (
    Delta,
    EditorController,
    NeedSaveAs,
    _plain,
    reason_of,
)
from harness_design_studio.gui.devices_dialogs import (
    AssignDialog,
    ContactDialog,
    DeviceCheckDialog,
    FillDialog,
    LibraryDialog,
    NewDeviceDialog,
    NewPartDialog,
    NewTypeDialog,
    PortDialog,
)
from harness_design_studio.gui.devices_view import DevicesView
from harness_design_studio.gui.dialog_base import InputGuard, run_dialog
from harness_design_studio.gui.dialogs import (
    Banner,
    ChangeDialog,
    ConfirmDialog,
    DiffDialog,
    GeneratePreviewDialog,
    GlossaryDialog,
    HistoryDialog,
    ImportDialog,
    IssuesDialog,
    NewInterfaceDialog,
    UpgradeDialog,
    WaiverDialog,
    WireColoursDialog,
)
from harness_design_studio.gui.export_dialog import ExportDialog, ExportResult
from harness_design_studio.gui.extensions_dialog import ExtensionsDialog, ask_to_trust_enabled
from harness_design_studio.gui.guide_window import GuideWindow
from harness_design_studio.gui.harness_editor import HarnessEditor
from harness_design_studio.gui.harness_view import HarnessView
from harness_design_studio.gui.icons import icon, icon_button, style_dock_buttons, tooltip_text
from harness_design_studio.gui.import_kinds import KINDS, parse_pairs
from harness_design_studio.gui.import_wizard import ImportWizard
from harness_design_studio.gui.inspector import Inspector, shield_group_of
from harness_design_studio.gui.interface_table import InterfaceTable
from harness_design_studio.gui.jobs import JobStatus
from harness_design_studio.gui.journal_dialog import JournalDialog
from harness_design_studio.gui.library_review import (
    Host,
    LibraryLinks,
    LinkInfo,
    notice_text,
    placed_at,
    plan_library_add,
    review_flow,
)
from harness_design_studio.gui.library_window import SETTINGS_FOLDER as LIBRARY_FOLDER_KEY
from harness_design_studio.gui.library_window import LibraryWindow, save_devices_asking
from harness_design_studio.gui.link_dialog import (
    CreateHarnessDialog,
    LinkDialog,
    harness_preview,
    needs_splice,
)
from harness_design_studio.gui.lists_panel import ListsPanel
from harness_design_studio.gui.new_project_dialog import (
    BLANK,
    NewProjectDialog,
    NewProjectRequest,
)
from harness_design_studio.gui.next_page import NextStepPage
from harness_design_studio.gui.next_step import NextInputs, NextProblem, next_step, todo_sentence
from harness_design_studio.gui.own_design_dialog import OwnDesignDialog
from harness_design_studio.gui.pages import HomePage
from harness_design_studio.gui.panels import ProblemsPanel, PropertiesPanel, category_icon
from harness_design_studio.gui.plan_pages import ExampleCodeDialog
from harness_design_studio.gui.problems_panel import ProblemsList, finding_why
from harness_design_studio.gui.project_tree import ProjectTree
from harness_design_studio.gui.rail import NavRail
from harness_design_studio.gui.release_text import plain_blocker
from harness_design_studio.gui.releases_panel import ReleasesPanel, harness_state
from harness_design_studio.gui.review_page import CONFIG_ROWS, ReviewInput, ReviewPage
from harness_design_studio.gui.roles import (
    AIT,
    ELECTRICAL,
    STARTS_ON_NEXT,
    SYSTEMS,
    clean_role,
    default_role,
    role_key,
)
from harness_design_studio.gui.row_layout_dialog import PinRowsDialog
from harness_design_studio.gui.settings_page import SCALES, SettingsPage
from harness_design_studio.gui.shell import (
    BannerStack,
    ElidedLabel,
    EmptyStateWidget,
    SlotTabs,
    auto_scale,
    refusal_harness,
    shrinkable,
)
from harness_design_studio.gui.theme import MODES, ThemeManager, mark_mono
from harness_design_studio.gui.theme.tokens import CATEGORIES
from harness_design_studio.gui.topbar import ShellStatus, TopBar
from harness_design_studio.gui.unit_table import UnitTable
from harness_design_studio.resources import guide_path

ARRANGE_IN_WORKER = 60  # a diagram with more units is arranged off the UI thread
STATE_VERSION = 3  # of the saved dock layout (`saveState`); change it when the docks change
LEGACY_LAST_PROJECT = "project/last"  # a settings key of 1.17 and before, removed at start (D-223)
WIDE_PX = 1222  # in UI-scale-free px: the right dock needs this much window width (the rail's 72 included)
MEDIUM_PX = 872  # ... and the left dock this much
# the left dock opens this wide on the Interfaces tab (if the window allows)
INTERFACE_DOCK_PX = 760
MAIN_TABS = ("diagram", "harness", "lists", "checks", "releases", "devices")  # Ctrl+1 ... Ctrl+6


@dataclass
class ViewSlot:
    """Where a view goes: the tab widget that holds it and the name of its tab there."""

    tabs: SlotTabs
    name: str
    title: str


def _lower_first(text: str) -> str:
    """ "Approved parts" -> "approved parts", but "KiCad netlist" stays."""
    first = text.split(" ", 1)[0]
    return text[0].lower() + text[1:] if first[1:].islower() else text


def _exec(dialog: QDialog) -> int:
    """The program's dialogs are windows that move on their own (`dialog_base.run_dialog`): never
    modal for the window system, which on GNOME would glue them to the main window."""
    return run_dialog(dialog)


def _no_file() -> str | None:
    return None


class PlanWorker(QThread):
    """Computes a generation plan off the UI thread. It works on a private copy of the project, so
    edits made meanwhile cannot change what it reads (the window refuses a plan made for an
    earlier state)."""

    progressed = Signal(float, str)

    def __init__(self, project: Project) -> None:
        super().__init__()
        self._project = project
        self._cancelled = False
        self.plan: GenerationPlan | None = None
        self.error: str | None = None

    def cancel(self) -> None:
        self._cancelled = True

    def run(self) -> None:
        try:
            self.plan = plan_generation(
                self._project, lambda: self._cancelled, lambda f, t: self.progressed.emit(f, t)
            )
        except GenerationCancelled:
            self.plan = None
        except Exception as exc:  # shown as the reason, never as "cancelled"
            self.plan = None
            self.error = reason_of(exc)


class ArrangeWorker(QThread):
    """Works out the tidy layout of a big diagram off the UI thread (it has no way to stop early)."""

    progressed = Signal(float, str)

    def __init__(self, project: Project) -> None:
        super().__init__()
        self._project = project
        self.ops: list[Op] | None = None
        self.error: str | None = None

    def cancel(self) -> None:
        return  # (the layout is one calculation; its result is simply not used)

    def run(self) -> None:
        try:
            self.ops = edit.ops_arrange(self._project)
        except Exception as exc:  # shown as the reason
            self.error = reason_of(exc)


class OutputsWorker(QThread):
    """Builds and independently verifies the output set off the UI thread (read-only)."""

    progressed = Signal(float, str)

    def __init__(
        self,
        project: Project,
        drawings: bool = True,
        harness_plan: bool = False,
        icd: bool = False,
    ) -> None:
        super().__init__()
        self._project = project
        self.drawings = drawings  # the PDF and SVG drawings of the harnesses (D-169)
        self.harness_plan = harness_plan  # one harness plan (.ods) per harness (3.0.0, D-242)
        self.icd = icd  # the interface control document, system/icd.pdf (5.3.0)
        self.open_data = False  # also make the open data (the files of `export-data`)
        self._cancelled = False
        self.data: dict[str, bytes] | None = None  # the open data, by file name, when asked for
        self.result: OutputSet | None = None
        self.report: VerifyReport | None = None
        self.error: str | None = None

    def cancel(self) -> None:
        self._cancelled = True

    def run(self) -> None:
        try:
            self.result = build_outputs(
                self._project,
                drawings=self.drawings,
                harness_plan=self.harness_plan,
                cancel=lambda: self._cancelled,
                icd_pdf=self.icd,
                progress=lambda f, t: self.progressed.emit(f, t),
            )
            self.progressed.emit(0.95, strings.PROGRESS_VERIFY)
            self.report = verify_outputs(self._project, self.result.files)
            if self.open_data and not self._cancelled:
                self.progressed.emit(0.97, strings.PROGRESS_OPEN_DATA)
                self.data = data_files(self._project)
        except OutputsCancelled:
            self.result = None
        except Exception as exc:  # shown as the reason, never as "cancelled"
            self.result = self.report = None
            self.error = reason_of(exc)


class HintLabel(QLabel):
    """The line of the tool row that says what to click while connecting. Its text wraps, and the
    row grows when the text needs more than the two lines it keeps free. With no room to read it
    in (a window too narrow for the tool row), it asks for no more height: the tooltip has it."""

    READABLE_CHARS = 10  # narrower than about ten letters, nothing of the hint can be read

    def __init__(self) -> None:
        super().__init__("")
        self.setWordWrap(True)

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        if width < self.fontMetrics().averageCharWidth() * self.READABLE_CHARS:
            return self.minimumHeight()
        return max(self.minimumHeight(), super().heightForWidth(width))


class ToastHost(QWidget):
    """Short messages over the diagram; an optional Undo button; they never block.

    At most two are shown (the oldest goes first), a repeated message is not shown twice, a new
    message with an Undo button replaces the older one that had one, and every message has a
    close button. A message is never wider than the area it lies over (its text wraps instead), so
    its buttons stay in view when a side panel makes the diagram narrow."""

    MAX_VISIBLE = 2
    MARGIN = 8  # px between a message and the edge of the area
    MAX_TEXT = 720  # px: the widest a message's text gets
    MIN_TEXT = 80  # px: the narrowest (an area narrower than its buttons cannot be helped)

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("toast-host")
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.messages: list[str] = []
        self._frames: list[tuple[QFrame, str, bool]] = []  # frame, text, has an Undo button
        self._persistent: list[QFrame] = []  # shown until closed or until `clear_persistent`
        # the area changes its width with the side panels (a scroll area's viewport has its new
        # width only after the area's own resize event, so that is the one to follow)
        self._area = parent.viewport() if isinstance(parent, QAbstractScrollArea) else parent
        self._area.installEventFilter(self)
        self.hide()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802
        if watched is self._area and event.type() == QEvent.Type.Resize:
            self.reposition()
        return False

    def _room(self) -> int:
        """The width a message may take: the area (without its scroll bar) less the margins."""
        return self._area.width() - 2 * self.MARGIN

    def _fit(self, frame: QFrame) -> None:
        """Give the text of a message the width that leaves its buttons inside the area."""
        label = frame.findChild(QLabel, "toast-text")
        row = frame.layout()
        if label is None or row is None:
            return
        frame.ensurePolished()
        row.invalidate()  # (a size hint cached before the last fit would count the old width)
        buttons = frame.sizeHint().width() - label.minimumWidth()  # margins, gaps and buttons
        width = max(self.MIN_TEXT, min(self.MAX_TEXT, self._room() - buttons))
        label.setFixedWidth(width)
        label.setMinimumHeight(label.heightForWidth(width))  # never cut a long message off
        row.activate()

    def record(self, text: str) -> None:
        """Note a message that is shown somewhere else (a banner): it joins `messages`, which is
        the log of everything the person was told, without a second pop-up."""
        self.messages.append(text)

    def clear_persistent(self) -> None:
        """Take down the messages that stay until something succeeds (refusals, errors)."""
        for frame in list(self._persistent):
            self._remove(frame)

    def show_message(
        self,
        text: str,
        undo: Callable[[], None] | None = None,
        ms: int = 5000,
        *,
        action: tuple[str, Callable[[], None]] | None = None,
    ) -> None:
        self.messages.append(text)
        self._frames = [f for f in self._frames if self._alive(f[0])]
        if undo is None and action is None and any(t == text for _f, t, _u in self._frames):
            return  # the same message is already showing (one with a new Undo replaces the old)
        if undo is not None:  # an older Undo would now undo the wrong thing
            for frame, _t, has_undo in list(self._frames):
                if has_undo:
                    self._remove(frame)
        while len(self._frames) >= self.MAX_VISIBLE:
            self._remove(self._frames[0][0])
        frame = QFrame()
        frame.setObjectName("toast")
        frame.setProperty("card", True)
        row = QHBoxLayout(frame)
        label = QLabel(text)
        label.setObjectName("toast-text")
        label.setWordWrap(True)
        label.setFixedWidth(self.MAX_TEXT)  # `_fit` narrows it once the buttons are in
        row.addWidget(label, 1)
        if undo is not None:
            b = QPushButton(strings.UNDO)
            b.setObjectName("toast-undo")
            b.setAccessibleName(strings.UNDO)

            def do() -> None:
                undo()
                self._remove(frame)

            b.clicked.connect(do)
            row.addWidget(b)
        if action is not None:  # one more button that does something about the message
            act_b = QPushButton(action[0])
            act_b.setObjectName("toast-action")
            act_b.setAccessibleName(action[0])

            def act_do() -> None:
                self._remove(frame)
                action[1]()

            act_b.clicked.connect(act_do)
            row.addWidget(act_b)
        close = QPushButton("×")
        close.setObjectName("toast-close")
        close.setFlat(True)
        close.setAccessibleName(strings.TOAST_CLOSE)
        close.setToolTip(strings.TOAST_CLOSE)
        close.clicked.connect(lambda: self._remove(frame))
        row.addWidget(close)
        self._fit(frame)
        self.lay.addWidget(frame)
        frame.show()  # a widget added to a visible parent is otherwise shown only later
        self._frames.append((frame, text, undo is not None))
        self.adjustSize()
        self.show()
        self.raise_()
        if ms > 0:  # ms == 0: stays until the person closes it or the next success
            QTimer.singleShot(ms, lambda: self._expire(frame))
        else:
            self._persistent.append(frame)
        self.reposition()

    @staticmethod
    def _alive(frame: QFrame) -> bool:
        try:
            return frame.parent() is not None
        except RuntimeError:  # deleted with its window
            return False

    def _remove(self, frame: QFrame) -> None:
        with contextlib.suppress(RuntimeError):
            self._frames = [f for f in self._frames if f[0] is not frame]
            self._persistent = [f for f in self._persistent if f is not frame]
            self.lay.removeWidget(frame)
            frame.hide()
            frame.deleteLater()
            QTimer.singleShot(0, self._shrink)

    def _expire(self, frame: QFrame) -> None:
        # the window may have been closed while the message was showing
        self._remove(frame)

    def _shrink(self) -> None:
        with contextlib.suppress(RuntimeError):
            if not self._frames:
                self.hide()
            self.adjustSize()

    def reposition(self) -> None:
        p = self.parentWidget()
        if p is not None:
            for frame, _t, _u in self._frames:
                with contextlib.suppress(RuntimeError):  # (a frame deleted with its window)
                    self._fit(frame)
            self.lay.invalidate()
            self.lay.activate()
            self.adjustSize()
            room = self._room() + 2 * self.MARGIN
            self.move(max(self.MARGIN, (room - self.width()) // 2), self.MARGIN)


class MainWindow(QMainWindow):
    #: The program starts with an empty project that is not saved yet, never with an example
    #: (feedback of 2026-12-07). The tests and the screenshot tools that were written against the
    #: built-in sample set this to True (tests/conftest.py); Help > Open the sample opens it.
    start_with_sample: bool = False
    #: The Workbench is the default screen for everyone (design of 5.4.0, D-278): the setting
    #: `ui/workbench` holds a person's choice; without one, this value counts. The GUI tests that
    #: were written against the full window set it to False (tests/conftest.py).
    workbench_default: bool = True

    def __init__(
        self,
        settings: QSettings,
        theme: ThemeManager,
        *,
        journal_delay_ms: int = 1500,
        first_run: bool | None = None,
    ) -> None:
        super().__init__()
        self.settings = settings
        self.theme = theme
        self._settings_were_empty = not settings.allKeys()  # a first run (see `_restore_role`)
        # `first_run=False` says this is not a first start: no question about the role
        self._first_start = first_run is not False
        self._role_to_ask = False  # a first start with no role set by the hook: Home asks once
        self._quick_left_next = False  # Quick mode was turned on from the Next step page
        # "systems" | "electrical", set from the settings in `_restore_settings`
        self.role = ELECTRICAL
        self._role_menus: dict[str, QMenu] = {}  # submenus the Systems engineer role hides
        self._role_removed: list[tuple[QMenu, QAction, QAction | None]] = []  # taken out of menus
        self.ctl = EditorController(journal_delay_ms)
        self.setObjectName("main-window")
        # Dialog hooks (tests replace these to drive the UI without blocking).
        self.run_dialog: Callable[[QDialog], int] = _exec
        self.ask_folder: Callable[[str], str | None] = self._ask_folder
        self.ask_text: Callable[[str, str, str], str | None] = self._ask_text
        self.ask_choice: Callable[[str, str, list[str]], int] = self._ask_choice
        # an older project format: "upgrade", "read_only" or "cancel" (asked once, on opening)
        self.ask_upgrade: Callable[[int, int], str] = self._ask_upgrade
        self.ask_file: Callable[[], str | None] = _no_file
        # the system's opener: the window hands it only a folder, through `folders.reveal_folder`
        self.open_url: Callable[[QUrl], bool] = folders.system_open
        self.guide_window: GuideWindow | None = None  # Help > User guide, while it is open
        self.compute_plan: Callable[[], GenerationPlan | None] = self._compute_plan
        self.compute_outputs: Callable[[], tuple[OutputSet, VerifyReport] | None] = (
            self._compute_outputs
        )
        self.palette_entries_extra: list[PaletteEntry] = []
        self.job_error: str | None = None  # why the last generation or export run failed
        # hooks for the import wizard's file chooser and the export dialog's worker (tests replace them)
        self.ask_import_file: Callable[[str, str], str | None] | None = None
        self.export_worker_factory: Callable[[Project], OutputsWorker] | None = None
        # file name for "Export table" of the Lists tab: (title, suggested name, filter) -> path
        self.ask_save_path: Callable[[str, str, str], str | None] = self._ask_save_path
        # file to read for "Add from library…" of the Devices tab: (title, filter) -> path
        self.ask_open_path: Callable[[str, str], str | None] = self._ask_open_path
        self.busy: str | None = None  # "generate" | "export" | "arrange" while a job runs
        self._view_slots: dict[str, ViewSlot] = {}
        self._facts_key: tuple[object, ...] | None = None
        self._facts_token: tuple[int, int] | None = None  # the state token of the last reading
        self._facts: tuple[str, str, str] = ("--------", "none", "none")
        self._facts_ms = 0.0  # what the last hash and status work cost (it sets the pause)
        self._outputs_epoch = 0  # bumped when files were written, to read the outputs state again
        self._dismissed_alert: tuple[bool, bool, str] | None = None
        self._check_asked = False  # the person pressed Check: say when it has finished
        self._next_finding: checks.Finding | None = None  # the problem on the Next step card
        self._import_hasher = CachedHasher()  # imported files are read again only when they change
        self._shown = False
        self._have_saved_state = False
        self._layout_class: tuple[bool, bool] | None = None
        self._left_width = 0  # the left panel's width before the Interfaces tab widened it
        self.command_palette: CommandPalette | None = None  # the Ctrl+K overlay, while it is open
        self._pane = 0
        self._area = areas.DEFAULT
        self._switching_area = False
        self.examples_folder: Callable[[], Path] = self._examples_folder  # (tests replace it)
        self.library_window: LibraryWindow | None = None  # made when first opened
        self._library_menu_actions: list[QAction] = []  # *From library* of Edit > Add device
        self._recent_shown: list[recent.RecentEntry] | None = None
        # the landing page of the program's start (`show_landing`): Home with no panels, top bar or
        # status bar around it; the docks' visibility to give back when it is left
        self._landing = False
        self._landing_docks: dict[QDockWidget, bool] = {}
        self._active_worker: PlanWorker | OutputsWorker | ArrangeWorker | None = None
        self._last_check = ""

        self._build_center()
        self._build_docks()
        self._build_actions()
        self._build_menus_and_toolbar()
        self._build_status()
        self.toasts = ToastHost(self.view)
        self._register_slots()
        self._install_default_views()
        self._build_library_links()
        self._show_area(areas.DEFAULT)

        self.ctl.message.connect(self._on_message)
        self.ctl.drcStateChanged.connect(self._on_check_state)
        self.ctl.stateChanged.connect(self._on_state)
        self.ctl.changed.connect(self._on_changed)
        self.ctl.selectionChanged.connect(self._on_selection)
        self.ctl.openRequested.connect(self._open_requested)
        self.ctl.problemsRequested.connect(self._show_problems)
        self.ctl.whyRequested.connect(self._show_why)
        self.props.deleteRequested.connect(self.delete_flow)
        self.props.portRequested.connect(self.choose_port_flow)
        self.ctl.connectChanged.connect(self._on_connect)
        self.ctl.cableHint.connect(self._on_cable_hint)
        self.ctl.linkRequested.connect(self.link_flow)
        self.ctl.linkSelectionChanged.connect(self._on_link_selection)
        self.ctl.modeChanged.connect(self._on_mode)
        self.interface_table.newInterfaceRequested.connect(self.new_interface_flow)
        self.unit_table.newUnitRequested.connect(lambda: self.menu_add.exec(QCursor.pos()))
        self.checks_panel.showRequested.connect(self.show_object)
        self.releases_panel.changeRequested.connect(self.change_flow)
        self.releases_panel.reviewPageRequested.connect(self.review_page_flow)
        self.pending_link.filterRequested.connect(self.show_unchecked)
        self.topbar.generateClicked.connect(self.act_generate.trigger)
        self.topbar.checkClicked.connect(self.act_check.trigger)
        self.topbar.releaseClicked.connect(self.act_release.trigger)
        self.topbar.exportClicked.connect(self.act_export.trigger)
        self.topbar.exportDiagramClicked.connect(self.act_export_diagram.trigger)
        self.alerts.dismissed.connect(self._alert_dismissed)
        shows = getattr(self.view, "showRequested", None)  # the canvas's "Show" plumbing
        if shows is not None:
            shows.connect(self.show_object)
        app = QApplication.instance()
        if isinstance(app, QApplication):
            app.focusChanged.connect(self._focus_changed)

        self._hash_timer = QTimer(self)
        self._hash_timer.setSingleShot(True)
        self._hash_timer.setInterval(250)
        self._hash_timer.timeout.connect(self._update_hash)

        self._default_state = self.saveState(STATE_VERSION)  # View > Reset layout goes back to it
        self._restore_settings()
        self._on_state()
        self._on_connect()
        self._on_selection()
        if self._first_start and not self.settings.value("legal/notice_done", False, bool):
            self._show_legal_notice()
        if self.start_with_sample:
            self.ctl.open_sample()
        self._open_for_role()
        self._update_hash()

    # ---- construction ------------------------------------------------------------------------
    def _build_center(self) -> None:
        shell = QWidget()
        shell.setObjectName("shell")
        outer = QVBoxLayout(shell)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.topbar = TopBar(
            self.theme
        )  # placed in the top tool bar (see _build_menus_and_toolbar)
        self.generate_btn = self.topbar.generate_btn
        self.banner = Banner()
        outer.addWidget(self.banner)
        self.alerts = BannerStack(self.theme)
        outer.addWidget(self.alerts)
        # the diagram page: the tool row and the canvas
        centre = QWidget()
        centre.setObjectName("diagram-page")
        lay = QVBoxLayout(centre)
        lay.setContentsMargins(0, 0, 0, 0)
        bar = QHBoxLayout()
        bar.setContentsMargins(
            self.theme.space(8), self.theme.space(4), self.theme.space(8), self.theme.space(4)
        )
        self.tool_select = QToolButton()
        self.tool_select.setText(strings.TOOL_SELECT)
        self.tool_select.setObjectName("tool-select")
        self.tool_select.setCheckable(True)
        self.tool_select.setChecked(True)
        self.tool_select.setProperty("toggle", True)
        self.tool_select.setToolTip(strings.TOOL_SELECT_TIP)
        self.tool_connect = QToolButton()
        self.tool_connect.setText(strings.TOOL_CONNECT)
        self.tool_connect.setObjectName("tool-connect")
        self.tool_connect.setCheckable(True)
        self.tool_connect.setProperty("toggle", True)
        self.tool_connect.setToolTip(strings.TOOL_CONNECT_TIP)
        self.tool_connect.setAccessibleName(strings.TOOL_CONNECT)
        self.tool_connect.setAccessibleDescription(strings.TOOL_CONNECT_TIP)
        # the arrow next to it lists the interface types (it was the palette's job)
        self.tool_connect.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        self.tool_select.clicked.connect(lambda: self.ctl.end_connect())
        self.tool_connect.clicked.connect(lambda: self.ctl.begin_link())
        # the Systems engineer role shows Select, Connect and Add device, and one More menu for the
        # rest (stage S2); both are hidden for the Electrical / AIT engineer role
        self.tool_add_device = QToolButton()
        self.tool_add_device.setObjectName("tool-add-device")
        self.tool_add_device.setText(strings.TOOL_ADD_DEVICE)
        self.tool_add_device.setToolTip(strings.TOOL_ADD_DEVICE_TIP)
        self.tool_add_device.setAccessibleName(strings.TOOL_ADD_DEVICE)
        self.tool_add_device.setVisible(False)
        self.tool_more = QToolButton()
        self.tool_more.setObjectName("tool-more")
        self.tool_more.setText(strings.TOOL_MORE)
        self.tool_more.setToolTip(strings.TOOL_MORE_TIP)
        self.tool_more.setAccessibleName(strings.TOOL_MORE)
        self.tool_more.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.tool_more.setVisible(False)
        self._told_properties = False
        self.hint = HintLabel()
        self.hint.setObjectName("hint")
        # the hint gives way: a long text never widens the tool row (and with it the window, which
        # would push "More" off the edge); it wraps in the room left and the tooltip has it whole
        self.hint.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.hint.setAccessibleName(strings.HINT)
        self.redundant_btn = QPushButton(strings.REDUNDANT_COPY)
        self.redundant_btn.setObjectName("redundant-copy")
        self.redundant_btn.clicked.connect(self._redundant_selected)
        self.delete_btn = QPushButton(strings.DELETE)
        self.delete_btn.setObjectName("delete")
        self.delete_btn.setProperty("danger", True)
        self.delete_btn.clicked.connect(self.delete_flow)
        self.zoom_in_btn = QToolButton()
        icon_button(self.zoom_in_btn, "zoom-in", self.theme, strings.ZOOM_IN, "Ctrl+=")
        self.zoom_out_btn = QToolButton()
        icon_button(self.zoom_out_btn, "zoom-out", self.theme, strings.ZOOM_OUT, "Ctrl+-")
        self.fit_btn = QToolButton()
        icon_button(self.fit_btn, "fit", self.theme, strings.FIT, "F", text=strings.FIT)
        bar.addWidget(self.tool_select)
        bar.addWidget(self.tool_connect)
        bar.addWidget(self.tool_add_device)
        self.tool_row = bar  # Arrange and the filters join it (they only act on the diagram)
        bar.addWidget(self.hint, 1)
        self.view = DiagramView(self.ctl, self.theme)
        self.view.setObjectName("diagram")
        self.view.addDeviceRequested.connect(self.add_device_flow)
        self.zoom_level = ZoomIndicator(self.view)  # "100 %"; View.zoomChanged(float) feeds it
        for w in (
            self.redundant_btn,
            self.delete_btn,
            self.zoom_out_btn,
            self.zoom_in_btn,
            self.fit_btn,
        ):
            bar.addWidget(w)
        bar.addWidget(self.tool_more)
        lay.addLayout(bar)
        self.zoom_in_btn.clicked.connect(lambda: self.view.zoom_by(1.2))
        self.zoom_out_btn.clicked.connect(lambda: self.view.zoom_by(1 / 1.2))
        self.fit_btn.clicked.connect(lambda _c=False: self.view.fit())
        lay.addWidget(self.view, 1)
        self.legend = self.view.legend.bar  # (the key is an overlay of the view now)
        self.diagram_page = centre
        # the main views: Diagram, Harness, Lists, Checks, Releases (the first two that are still
        # to come are empty slots with their tab hidden; see `install_view`)
        self.main_tabs = SlotTabs()
        self.main_tabs.setObjectName("main-tabs")
        self.main_tabs.setAccessibleName(strings.SHELL_MAIN_TABS)
        self.checks_panel = ChecksPanel(self.ctl, self.theme, settings=self.settings)
        self.releases_panel = ReleasesPanel(self.ctl, self.theme, settings=self.settings)
        self.main_tabs.add_slot(
            "diagram",
            strings.TAB_DIAGRAM,
            centre,
            tip=strings.TAB_TIP.format(strings.TAB_DIAGRAM, 1),
            shrink=False,  # the diagram page keeps its own minimum (its tool row)
        )
        self.harness_editor = HarnessEditor(self.ctl, self.theme)  # pin to pin (5.4.0, part D1)
        self.harness_editor.run_dialog = lambda dlg: (
            self.run_dialog(dlg) == QDialog.DialogCode.Accepted
        )
        self.main_tabs.add_slot(
            "wiring",
            strings.TAB_HARNESS_EDITOR,
            self.harness_editor,
            tip=strings.HE_HINT,
        )
        self.main_tabs.add_slot(
            "harness",
            strings.TAB_HARNESS,
            EmptyStateWidget(self.theme, strings.TAB_HARNESS, strings.EMPTY_VIEW_HARNESS, icon="harness"),
            installed=False,
            tip=strings.TAB_TIP.format(strings.TAB_HARNESS, 2),
        )  # fmt: skip
        self.main_tabs.add_slot(
            "lists",
            strings.TAB_LISTS,
            EmptyStateWidget(self.theme, strings.TAB_LISTS, strings.EMPTY_VIEW_LISTS, icon="list"),
            installed=False,
            tip=strings.TAB_TIP.format(strings.TAB_LISTS, 3),
        )  # fmt: skip
        self.main_tabs.add_slot("checks", strings.TAB_CHECKS, self.checks_panel, tip=strings.TAB_TIP.format(strings.TAB_CHECKS, 4))  # fmt: skip
        self.main_tabs.add_slot("releases", strings.TAB_RELEASES, self.releases_panel, tip=strings.TAB_TIP.format(strings.TAB_RELEASES, 5))  # fmt: skip
        self.main_tabs.add_slot(
            "devices",
            strings.TAB_DEVICES,
            EmptyStateWidget(self.theme, strings.TAB_DEVICES, strings.EMPTY_VIEW_DEVICES, icon="unit"),
            installed=False,
            tip=strings.TAB_TIP.format(strings.TAB_DEVICES, 6),
        )  # fmt: skip
        self.main_tabs.tabBar().setAccessibleName(strings.SHELL_MAIN_TABS)
        # the area pages: Home and Settings are pages of their own, every other area is a set of
        # tabs of main_tabs (`set_area`)
        self.home_page = HomePage(
            self.theme,
            new=lambda: self.act_new.trigger(),
            open_=lambda: self.act_open.trigger(),
            example=lambda: self.act_new_example.trigger(),
            sample=lambda: self.act_sample.trigger(),
            library=lambda: self.open_library_flow(),
            open_recent=lambda path: self.open_recent_flow(path),
            forget_recent=lambda path: self.forget_recent(path),
            open_example=lambda name: self.open_example_flow(name),
            clear_recent=self.clear_recent_flow,
            choose_role=self.choose_role_flow,
            features=self.new_from_feature_example_flow,
        )
        self.next_page = NextStepPage(
            self.theme,
            actions={
                "add_device": lambda: self.add_device_flow(),
                "new_harness": lambda: self.new_harness_flow(),
                "connect": lambda: self._next_connect(),
                "make_harness": lambda: self._next_make_harness(),
                "generate": lambda: self.generate_flow(),
                "check": lambda: self.check_flow(),
                "fix": lambda: self._next_fix(),
                "problem_show": lambda: self._next_problem_show(),
                "problem_waive": lambda: self._next_problem_waive(),
                "problem_approve": lambda: self._next_problem_approve(),
                "build_sheets": lambda: self.export_dialog_flow(),
                "release": lambda: self.review_page_flow(),
                "done": lambda: self._next_go("lists"),
                "show_everything": lambda: self.show_everything(),
                "library": lambda: self.open_library_flow(),
                "values": lambda: self.values_flow(),
                "asbuilt": lambda: self.set_area("asbuilt"),
            },
        )
        self.next_page.set_workflow_provider(self._workflow_report)
        self._build_review_page()
        self.asbuilt_page = AsBuiltPage(
            self.theme,
            actions={
                "import": lambda: self.asbuilt_import_flow(),
                "export": lambda: self.asbuilt_export_flow(),
            },
        )
        self.settings_page = SettingsPage(
            self.theme,
            set_role=lambda value: self.set_role(value),
            set_theme=lambda mode: self.set_theme_mode(mode),
            set_scale=lambda pct: self.scale_actions[pct].trigger(),
            set_reduce_motion=lambda on: self._set_checked(self.act_reduce_motion, on),
            set_mode=lambda mode: self._pick_mode(mode),
            set_snap=lambda on: self._set_checked(self.act_snap, on),
            set_labels=lambda on: self._set_checked(self.act_labels, on),
            set_connection_ends=lambda on: self._set_checked(self.act_connection_ends, on),
            set_problem_notices=lambda on: self._set_checked(self.act_problem_notices, on),
            set_quick=lambda on: self._set_checked(self.act_quick, on),
            open_values=lambda: self.values_flow(),
            choose_library_folder=lambda: self.choose_library_folder_flow(),
            clear_library_folder=lambda: self.set_library_folder(""),
            open_library=lambda: self.open_library_flow(),
            add_project_library=lambda: self.add_project_library_flow(),
            remove_project_library=lambda path: self.remove_project_library(path),
            set_segmentation=lambda mode: self.set_segmentation(mode),
            set_setting=lambda file, key, value: self.set_setting(file, key, value),
            open_setting_place=lambda place, file, key: self.open_setting_place(place, file, key),
            set_library=lambda n, v, src, d: self.set_library_info(n, v, src, d),
            set_label_format=lambda value: self.set_label_format(value),
            set_length_reference=lambda value: self.set_length_reference(value),
            set_checklist=lambda points: self.set_checklist(points),
            template_points=review.template_points,
            file_points=self._checklist_file_points,
            set_far_device_names=lambda on: self.set_far_device_names(on),
            set_signal_map=lambda text: self.set_signal_map(text),
            file_signal_map=self._signal_map_file_pairs,
            set_document_fields=self.set_document_fields,
            set_document_contact=self.set_document_contact,
            set_plan=self.set_plan_settings,
            use_example_code=self.example_code_flow,
            ask_text=self._settings_ask_text,
            clipboard=self._clipboard_text,
            shortcut_rows=self.shortcut_rows,
            settings_file=self.settings.fileName(),
        )
        shrinkable(self.home_page)  # a page never sets the minimum size of the window
        shrinkable(self.next_page)
        shrinkable(self.settings_page)
        shrinkable(self.asbuilt_page)
        shrinkable(self.review_page)
        self.area_stack = QStackedWidget()
        self.area_stack.setObjectName("area-stack")
        self.area_stack.addWidget(self.main_tabs)
        self.area_stack.addWidget(self.home_page)
        self.area_stack.addWidget(self.next_page)
        self.area_stack.addWidget(self.settings_page)
        self.area_stack.addWidget(self.asbuilt_page)
        self.area_stack.addWidget(self.review_page)
        outer.addWidget(self.area_stack, 1)
        self.main_tabs.currentChanged.connect(lambda _i: self._tab_changed())
        self.setCentralWidget(shell)

    def _build_docks(self) -> None:
        # left: the project tree (a slot, filled when it exists) and the interface table
        self.unit_table = UnitTable(self.ctl, self.settings)
        self.interface_table = InterfaceTable(self.ctl, self.settings)
        self.left_tabs = SlotTabs()
        self.left_tabs.setObjectName("left-tabs")
        self.left_tabs.setAccessibleName(strings.SHELL_LEFT_TABS)
        self.left_tabs.add_slot(
            "tree",
            strings.TAB_PROJECT,
            EmptyStateWidget(self.theme, strings.TAB_PROJECT, strings.EMPTY_VIEW_TREE, icon="tree"),
            installed=False,
        )
        self.left_tabs.add_slot(
            "units", strings.TAB_UNITS, self.unit_table, tip=strings.TAB_UNITS_TIP
        )
        self.left_tabs.add_slot(
            "interfaces",
            strings.TAB_INTERFACES,
            self.interface_table,
            tip=strings.TAB_INTERFACES_TIP,
        )
        self.dock_left = self._dock(
            strings.TAB_PROJECT,
            self.left_tabs,
            Qt.DockWidgetArea.LeftDockWidgetArea,
            "dock-project",
        )
        self.left_tabs.currentChanged.connect(lambda _i: self._left_tab_changed())
        # right: Inspector (the properties panel until the new one arrives), Why, Problems
        self.props = PropertiesPanel(self.ctl, self.theme)
        self.side_tabs = SlotTabs()
        self.side_tabs.setObjectName("side-tabs")
        self.side_tabs.setAccessibleName(strings.SHELL_RIGHT_TABS)
        self.side_tabs.add_slot("inspector", strings.TAB_INSPECTOR, self.props)
        self.side_tabs.add_slot(
            "why",
            strings.TAB_WHY,
            EmptyStateWidget(self.theme, strings.TAB_WHY, strings.EMPTY_VIEW_WHY, icon="info"),
            installed=False,
        )
        self.side_tabs.add_slot(
            "problems",
            strings.TAB_PROBLEMS,
            EmptyStateWidget(
                self.theme, strings.TAB_PROBLEMS, strings.EMPTY_VIEW_PROBLEMS, icon="warning"
            ),  # fmt: skip
            installed=False,
        )
        self.dock_right = self._dock(
            strings.TAB_INSPECTOR,
            self.side_tabs,
            Qt.DockWidgetArea.RightDockWidgetArea,
            "dock-properties",
        )
        # (280 px: the three tabs Project, Device list and Interfaces fit in a row, without arrows)
        self.dock_left.setMinimumWidth(280)
        self.dock_right.setMinimumWidth(260)
        self.resizeDocks([self.dock_left, self.dock_right], [280, 310], Qt.Orientation.Horizontal)
        # bottom: the Problems panel, closed until it is asked for (status bar, View menu, Ctrl+Shift+M)
        self.problems_list = ProblemsList(self.ctl, self.theme)
        self.dock_problems = self._dock(
            strings.PROBLEMS_PANEL_TITLE,
            self.problems_list,
            Qt.DockWidgetArea.BottomDockWidgetArea,
            "dock-problems",
        )
        self.dock_problems.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetClosable)
        self.dock_problems.setMinimumHeight(120)
        self.dock_problems.hide()
        self.problems_list.showRequested.connect(self.show_object)
        self.problems_list.detailsRequested.connect(self._problem_details)
        self.problems_list.joinRequested.connect(lambda box: self.join_flow(box))
        self.problems_list.segmentationRequested.connect(self.segmentation_flow)
        self.problems_list.connectorRequested.connect(self.show_connector)
        self.problems_list.rowsRequested.connect(self.pin_rows_flow)
        self.problems_list.deviceRequested.connect(self.show_device)

    def _dock(self, title: str, widget: QWidget, area: Qt.DockWidgetArea, name: str) -> QDockWidget:
        dock = QDockWidget(title, self)
        dock.setObjectName(name)
        dock.setWidget(widget)
        dock.setFeatures(
            QDockWidget.DockWidgetFeature.DockWidgetClosable
            | QDockWidget.DockWidgetFeature.DockWidgetMovable
        )
        self.addDockWidget(area, dock)
        style_dock_buttons(dock, self.theme, strings.DOCK_CLOSE)
        return dock

    def _build_status(self) -> None:
        sb = self.statusBar()
        self.status_saved = QLabel(strings.ALL_SAVED)
        self.status_sel = QLabel("")
        self.status_counts = QLabel("")
        self.status_hash = QLabel("")  # the model hash reads in the monospace font
        self.status_hash.setObjectName("status-hash")
        self.status_hash.setAccessibleName(strings.STATUS_HASH)
        mark_mono(self.status_hash)
        self.jobs = JobStatus(self.theme)  # what runs in the background, with Cancel
        sb.addWidget(self.jobs)
        for w in (self.status_saved, self.status_sel, self.status_counts, self.status_hash):
            sb.addWidget(w)
            w.setContentsMargins(self.theme.space(8), 0, self.theme.space(8), 0)
        # the project folder, in mono and cut in the middle when the window is narrow
        self.status_path = ElidedLabel("")
        self.status_path.setObjectName("status-path")
        self.status_path.setAccessibleName(strings.STATUS_PATH_NAME)
        mark_mono(self.status_path)
        self.status_path.setContentsMargins(self.theme.space(8), 0, self.theme.space(8), 0)
        sb.addWidget(self.status_path, 1)
        self.status_rules = QLabel(strings.STATUS_RULES.format(len(drc.RULES), __version__))
        self.status_rules.setObjectName("status-rules")
        self.status_rules.setAccessibleName(
            strings.STATUS_RULES.format(len(drc.RULES), __version__)
        )
        self.status_rules.setToolTip(strings.STATUS_RULES_TIP.format(len(drc.RULES), __version__))
        self.status_generated = QLabel("")
        self.status_generated.setObjectName("status-generated")
        mark_mono(self.status_generated)
        self.pending_link = PendingValuesLink(self.ctl, self.theme)
        self.pending_link.setObjectName("pending-values-link")
        for w in (self.status_rules, self.status_generated):
            w.setContentsMargins(self.theme.space(8), 0, self.theme.space(8), 0)
            sb.addPermanentWidget(w)
        self.problems_btn = QPushButton(strings.PROBLEMS_BUTTON.format(0))
        self.problems_btn.setObjectName("problems-button")
        self.problems_btn.setProperty("ghost", True)
        self.problems_btn.setProperty("toggle", True)
        self.problems_btn.setCheckable(True)
        self.problems_btn.setToolTip(strings.A_PROBLEMS_TIP)
        self.problems_btn.setAccessibleName(strings.A_PROBLEMS)
        self.problems_btn.clicked.connect(lambda _c=False: self.toggle_problems())
        self.dock_problems.visibilityChanged.connect(self.problems_btn.setChecked)
        self.offline = QToolButton()  # the program works offline: say so, plainly
        self.offline.setObjectName("offline-indicator")
        self.offline.setProperty("ghost", True)
        self.offline.setText(strings.OFFLINE_TEXT)
        self.offline.setIcon(icon("lock", self.theme))
        self.offline.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.offline.setToolTip(strings.OFFLINE_TIP)
        self.offline.setAccessibleName(f"{strings.OFFLINE_TEXT}. {strings.OFFLINE_TIP}")
        self.offline.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        sb.addPermanentWidget(self.problems_btn)
        sb.addPermanentWidget(self.offline)
        # the model hash, the rule count and the generation record are details: they stay in the
        # widgets (and in the tooltip of the counts) but take no room in the bar
        for w in (self.status_hash, self.status_rules, self.status_generated):
            w.setVisible(False)
        sb.addPermanentWidget(self.pending_link)
        sb.addPermanentWidget(self.zoom_level)  # "100 %" (the view's zoomChanged feeds it)

    def _left_tab_changed(self) -> None:
        self._sync_dock_titles()
        if not self.dock_left.isVisible():
            return
        if self.left_tabs.currentWidget() in (self.interface_table, self.unit_table):
            # the table has eight columns: give the left panel room for them (at most 55 % of the window)
            want = min(self.theme.px(INTERFACE_DOCK_PX), self.width() * 11 // 20)
            if self.dock_left.width() < want:
                if (
                    not self._left_width
                ):  # (going from one table to the other keeps the first width)
                    self._left_width = self.dock_left.width()
                self.resizeDocks([self.dock_left], [want], Qt.Orientation.Horizontal)
        elif self._left_width:  # back to the tree: the panel narrows to what it was
            self.resizeDocks([self.dock_left], [self._left_width], Qt.Orientation.Horizontal)
            self._left_width = 0

    def _sync_dock_titles(self) -> None:
        current = self.left_tabs.currentWidget()
        self.dock_left.setWindowTitle(
            strings.TAB_INTERFACES
            if current is self.interface_table
            else strings.TAB_UNITS
            if current is self.unit_table
            else strings.TAB_PROJECT  # fmt: skip
        )

    # ---- the slot registry: views that are written elsewhere plug in here --------------------------
    def _register_slots(self) -> None:
        """Name every place a later view goes. `install_view(name, widget)` fills one."""
        for name, tabs, title in (
            ("harness", self.main_tabs, strings.TAB_HARNESS),
            ("lists", self.main_tabs, strings.TAB_LISTS),
            ("devices", self.main_tabs, strings.TAB_DEVICES),
            ("tree", self.left_tabs, strings.TAB_PROJECT),
            ("inspector", self.side_tabs, strings.TAB_INSPECTOR),
            ("why", self.side_tabs, strings.TAB_WHY),
            ("problems", self.side_tabs, strings.TAB_PROBLEMS),
        ):
            self._view_slots[name] = ViewSlot(tabs, name, title)

    def view_slots(self) -> list[str]:
        """The names `install_view` accepts: harness, lists, tree, inspector, why, problems."""
        return sorted(self._view_slots)

    def view_installed(self, name: str) -> bool:
        """True when a real view (not the empty placeholder) fills the slot."""
        return self._view_slots[name].tabs.is_installed(name)

    def view_widget(self, name: str) -> QWidget:
        slot = self._view_slots[name]
        return slot.tabs.widget_of(name)

    def install_view(self, name: str, widget: QWidget, *, show: bool = False) -> None:
        """Plug a finished view into its slot: `harness` (HarnessView), `lists` (ListsPanel),
        `tree` (ProjectTree), `inspector` (Inspector), `why` (WhyPanel), `problems`. The tab shows
        from then on. A signal the widget has under one of the names `showRequested(str)`,
        `changeRequested(str, str)` or `exportRequested()` is connected to the window."""
        slot = self._view_slots[name]
        old = slot.tabs.widget_of(name)
        slot.tabs.install(name, widget, show=show)
        if not isinstance(old, EmptyStateWidget):  # a real panel it replaces stays alive, hidden
            old.hide()
        self._wire_view(widget)
        if name == "tree":
            slot.tabs.setCurrentWidget(widget)
            self._sync_dock_titles()
        self._update_view_actions()
        if hasattr(self, "_hash_timer"):  # (not while the window is still being built)
            self._update_hash()

    def _wire_view(self, widget: QWidget) -> None:
        """Connect the signals of a view that was plugged in. The views of this program are wired
        by `_wire_known_view`; any other widget may have `showRequested(str)`,
        `changeRequested(str, str)` or `exportRequested()`."""
        if self._wire_known_view(widget):
            return
        for signal_name, target in (
            ("showRequested", self.show_object),
            ("changeRequested", self.change_flow),
            ("exportRequested", self.export_dialog_flow),
        ):
            signal = getattr(widget, signal_name, None)
            if signal is not None:
                signal.connect(target)

    def _wire_known_view(self, widget: QWidget) -> bool:
        if isinstance(widget, HarnessView):
            widget.generateRequested.connect(lambda: self.act_generate.trigger())
            widget.exportRequested.connect(lambda: self.export_dialog_flow())
            widget.reviewRequested.connect(lambda hid: self.change_flow("review", hid))
            widget.releaseRequested.connect(lambda hid: self.change_flow("release", hid))
            widget.reviseRequested.connect(lambda hid: self.change_flow("revise", hid))
            widget.changesRequested.connect(lambda hid: self.change_flow("changes", hid))
            widget.historyRequested.connect(lambda hid: self.change_flow("history", hid))
            widget.deleteRequested.connect(lambda hid: self.change_flow("delete", hid))
            widget.newHarnessRequested.connect(self.new_harness_flow)
            widget.whyRequested.connect(lambda kind, ident: self._show_why(kind, ident))
            return True
        if isinstance(widget, ListsPanel):
            widget.generateRequested.connect(self.act_generate.trigger)
            widget.exportRequested.connect(self.act_export.trigger)
            widget.exportTableRequested.connect(lambda name, fmt: self.export_table_flow(name, fmt))
            return True
        if isinstance(widget, DevicesView):
            widget.addRequested.connect(lambda: self.menu_add.exec(QCursor.pos()))
            widget.duplicateRequested.connect(self._duplicate_device)
            widget.exportPinoutRequested.connect(self.export_pinout_flow)
            widget.saveToLibraryRequested.connect(self.save_device_to_library_flow)
            widget.addFromLibraryRequested.connect(self.add_from_library_flow)
            widget.whyRequested.connect(lambda kind, ident: self._show_why(kind, ident))
            widget.reviseRequested.connect(lambda hid: self.change_flow("revise", hid))
            widget.fillRequested.connect(self.fill_pins_flow)
            widget.assignRequested.connect(self.assign_pins_flow)
            widget.contactRequested.connect(self.contact_pins_flow)
            widget.newPartRequested.connect(self.new_part_flow)
            widget.newTypeRequested.connect(self.new_type_flow)
            widget.rowsRequested.connect(lambda cid: self.pin_rows_flow("connector", cid))
            widget.checkRequested.connect(self.device_check_flow)
            widget.checkClearRequested.connect(self.ctl.clear_device_checked)
            return True
        if isinstance(widget, ProjectTree):
            widget.selectionRequested.connect(self._tree_selected)
            widget.openRequested.connect(self._tree_opened)
            widget.importRequested.connect(self._tree_import)
            widget.addRequested.connect(self._tree_add)
            return True
        if isinstance(widget, Inspector):
            widget.reviseRequested.connect(lambda hid: self.change_flow("revise", hid))
            widget.showRequested.connect(lambda _kind, ident: self.show_object(ident))
            widget.rowsRequested.connect(self.pin_rows_flow)
            return True
        return False

    def _install_default_views(self) -> None:
        """Plug in the views: Harness, Lists, the project tree and the inspector (with its Why and
        Problems tabs; the Problems tab holds the problems list with the to-do items)."""
        self.harness_view = HarnessView(self.ctl, self.theme, self.settings)
        self.harness_view.wire_editor.run_dialog = lambda dlg: self.run_dialog(dlg)
        self.harness_view.routing.run_dialog = lambda dlg: self.run_dialog(dlg)
        self.harness_view.routing.ask_text = lambda t, label, d: self.ask_text(t, label, d)
        self.lists_panel = ListsPanel(self.ctl, self.theme, self.settings)
        self.lists_panel.files.ask_folder = lambda title: self.ask_folder(title)
        self.project_tree = ProjectTree(self.ctl, self.theme, self.settings)
        # the properties panel leaves its tab for the inspector that wraps it
        self.side_tabs.install("inspector", EmptyStateWidget(self.theme, strings.TAB_INSPECTOR, ""))
        self.problems = ProblemsPanel(self.ctl)
        self.problems.showRequested.connect(self.show_object)
        self.problems.waiveRequested.connect(self.waive_flow)
        self.problems.deviateRequested.connect(self.deviate_flow)
        self.problems.joinRequested.connect(lambda box: self.join_flow(box))
        self.problems.segmentationRequested.connect(self.segmentation_flow)
        self.inspector = Inspector(self.ctl, self.theme, props=self.props, problems=self.problems)
        self.inspector.plugRequested.connect(self.plug_loose_flow)
        self.inspector.link_box.copier = self._copy_link  # the editor opens no browser
        self.harness_view.routing.branchPicked.connect(
            lambda _hid, bid: self.inspector.show_object("branch_point", bid)
        )
        self.ctl.branchPicked.connect(lambda bid: self.inspector.show_object("branch_point", bid))
        self.ctl.joinRequested.connect(lambda box, keep: self.join_flow(box, keep))
        self.install_view("harness", self.harness_view)
        self.install_view("lists", self.lists_panel)
        self.devices_view = DevicesView(self.ctl, self.theme, self.settings)
        self.devices_view.copier = self._copy_link  # the source link of a connector's pinout
        self.install_view("devices", self.devices_view)
        self.install_view("tree", self.project_tree)
        self.install_view("inspector", self.inspector)
        self.project_tree.set_context_actions(self._tree_actions)
        self.project_tree.deleteRequested.connect(self._tree_delete)
        self.harness_view.selectionChanged.connect(self._drawing_selected)
        # the lock banner follows the harness chosen in Drawings and in Revisions
        self.harness_view.selector.currentIndexChanged.connect(
            lambda _i: self._update_lock_banner()
        )
        self.releases_panel.harness.currentIndexChanged.connect(
            lambda _i: self._update_lock_banner()
        )

    def _drawing_selected(self, kind: str, ident: str) -> None:
        """A wire, connector or pin picked in the drawing or its tables: the inspector shows the
        link a wire belongs to (the diagram selects it too) and the Why tab knows the object."""
        if kind == "wire":
            for h in self.ctl.project.harnesses.values():
                wire = next((w for w in h.wires if w.id == ident), None)
                if wire is not None and wire.interface_id in self.ctl.project.interfaces:
                    self.ctl.select("interface", wire.interface_id)
                    break
        if kind in ("wire", "connector", "pin"):
            self.inspector.show_object(kind, ident)

    # ---- what the new views ask for ----------------------------------------------------------------
    def _show_why(self, kind: str, ident: str) -> None:
        """The Why of a harness, wire, connector or pin: in the right dock's Why tab."""
        self.dock_right.show()
        self.inspector.show_object(kind, ident, tab="why")

    def _show_problems(self, object_id: str) -> None:
        """A badge on the diagram asked for the problems of an object: the right dock's Problems
        tab (the object is already selected, so the diagram keeps showing what they are about)."""
        self.dock_right.show()
        self.inspector.show_tab("problems")

    def _problem_details(self, object_id: str) -> None:
        """Shift+Enter or "Details and fixes" in the Problems panel: go to the object and open
        its problems as cards (fix, waive) in the inspector."""
        self.show_object(object_id)
        self._show_problems(object_id)

    def _tree_selected(self, kind: str, ident: str) -> None:
        if kind not in ("unit", "interface", "link"):  # (those the tree selects on the canvas)
            self.inspector.show_object(kind, ident)

    def _tree_opened(self, kind: str, ident: str) -> None:
        if kind in ("unit", "interface"):
            self.ctl.request_open(kind, ident)
        elif kind == "link":
            self.edit_link_flow(ident)
        elif kind == "harness":
            self._go_to_harness(ident)
        else:
            self.inspector.show_object(kind, ident)

    def _tree_actions(self, kind: str, ident: str) -> list[QAction]:
        """The change-control steps of a harness row in the tree's context menu."""
        if kind == "link":
            return self._link_actions(ident)
        h = self.ctl.project.harnesses.get(ident)
        if kind != "harness" or h is None:
            return []
        ro = self.ctl.read_only
        has_base = any(b.harness_id == ident for b in self.ctl.project.baselines.values())
        steps = (
            ("review", strings.A_REVIEW, h.status == "draft" and not ro),
            ("release", strings.A_RELEASE, h.status in ("draft", "in_review") and not ro),
            ("revise", strings.A_REVISE, h.status == "released" and not ro),
            ("changes", strings.A_CHANGES, has_base),
            ("history", strings.A_HISTORY, True),
            ("delete", strings.A_DELETE_HARNESS, h.status in ("draft", "in_review") and not ro),
        )
        out: list[QAction] = []
        for action, text, enabled in steps:
            act = QAction(text, self)
            act.setObjectName(f"tree-harness-{action}")
            act.setEnabled(enabled)
            act.triggered.connect(lambda _c=False, a=action: self.change_flow(a, ident))
            out.append(act)
        page = QAction(strings.A_REVIEW_PAGE, self)  # the Review page of this harness (4.3.0)
        page.setObjectName("tree-harness-review-page")
        page.setToolTip(strings.A_REVIEW_PAGE_TIP)
        page.triggered.connect(lambda _c=False: self.review_page_flow(ident))
        out.insert(2, page)
        return out

    def _tree_delete(self, kind: str, ident: str) -> None:
        """Delete pressed in the project tree on a unit or an interface: what is deleted is the
        row with the cursor (and the rest of a multiple selection made in the tree)."""
        if kind == "link":
            self.delete_link_flow(ident)
            return
        chosen = {(s.kind, s.id) for s in self.ctl.selected}
        if (kind, ident) not in chosen:
            self.ctl.select(kind, ident)
        self.delete_flow()

    def _tree_import(self, kind: str) -> None:
        if kind == "interfaces":
            self.import_interfaces_flow()
        else:
            self.import_wizard_flow({"engineering": "values"}.get(kind, kind))

    def _tree_add(self, kind: str) -> None:
        if kind == "interface":
            self.new_interface_flow()
        elif kind == "link":
            self.link_flow()
        else:
            self.menu_add.exec(QCursor.pos())  # which kind of unit

    # ---- connections: two connectors joined pin to pin (M2 of the workshop feedback) ----------------
    def link_flow(
        self, a_unit: str = "", a_connector: str = "", b_unit: str = "", b_connector: str = ""
    ) -> None:
        """Edit > Link connectors… (Ctrl+Shift+K), or the Connect tool after two devices: the
        window proposes the pairs by signal name; OK joins the connectors as one undo step."""
        if self.ctl.read_only:
            self.ctl.refuse_read_only()
            return
        if len(self.ctl.project.units) < 2:
            self.toasts.show_message(strings.LINK_NEED_TWO, None)
            return
        if self.quick_on():
            ends = self._quick_ends(a_unit, b_unit)
            if ends is not None:
                self.quick_link_flow(*ends, a_connector=a_connector, b_connector=b_connector)
                return
        dlg = LinkDialog(
            self,
            self.theme,
            self.ctl.project,
            a_unit=a_unit,
            a_connector=a_connector,
            b_unit=b_unit,
            b_connector=b_connector,
        )
        if self.run_dialog(dlg) != QDialog.DialogCode.Accepted:
            return
        lid = self.ctl.add_link(
            dlg.a_connector_id(),
            dlg.b_connector_id(),
            dlg.pairs(),
            dlg.name(),
            dlg.roles(),
            first=dlg.extra_ops,
        )
        if lid:
            self.view.focus_connection(lid)

    def _quick_ends(self, a_unit: str, b_unit: str) -> tuple[str, str] | None:
        """The two devices of a one-click connection: the ones the Connect tool gave, or, when the
        command was run without any (Ctrl+Shift+K, the menu) and the project has exactly two
        devices, those two. None: the person has to say which, and the window asks."""
        if a_unit and b_unit:
            return a_unit, b_unit
        units = sorted(self.ctl.project.units)
        if not a_unit and not b_unit and len(units) == 2:
            return units[0], units[1]
        return None

    def quick_link_flow(
        self, a_unit: str, b_unit: str, *, a_connector: str = "", b_connector: str = ""
    ) -> str | None:
        """Quick mode's Connect: join two devices with no window. A device without a connector gets
        a starter one, the connectors and pairs are the best the signal names (else the pin
        numbers) give, and it is ONE undo step. The toast says what was joined and offers Undo and
        **Edit pairs** (the Link connectors window). A connection with no pair is a valid
        connection. Returns the link ID, or None when it was refused (the reason is a message)."""
        try:
            plan = core_links.plan_quick_link(
                self.ctl.project, a_unit, b_unit, a_connector, b_connector
            )
        except (HarnessError, ValidationError) as exc:
            self._error(self._explain(exc, None))
            return None
        if not self.ctl.run(strings.STEP_ADD_LINK.format(plan.link_id), plan.ops):
            return None
        lid = plan.link_id
        self.ctl.select_link(lid)
        self.view.focus_connection(lid)
        parts = [strings.QL_CONNECTED.format(a=a_unit, b=b_unit)]
        parts.append(
            {
                "signals": strings.QL_PAIRS_SIGNALS,
                "numbers": strings.QL_PAIRS_NUMBERS,
                "none": strings.QL_PAIRS_NONE,
            }[plan.by].format(n=plan.pairs)
        )
        for cid in plan.added_connectors:
            parts.append(
                strings.QL_ADDED_CONNECTOR.format(
                    unit=self.ctl.project.connectors[cid].unit_id, connector=cid
                )
            )
        self.toasts.show_message(
            " ".join(parts),
            self._undo_of_last_change(),
            8000,
            action=(strings.QL_EDIT_PAIRS, partial(self.edit_link_flow, lid)),
        )
        return lid

    def _undo_of_last_change(self) -> Callable[[], None]:
        """The Undo of a toast for the change that was just made: once anything else has happened
        it says so and does nothing (it must never undo something that was not meant)."""
        revision = self.ctl.history.revision

        def undo_that_change() -> None:
            if self.ctl.history.revision == revision:
                self.ctl.undo()
            else:
                self.toasts.show_message(strings.UNDO_STALE, None)

        return undo_that_change

    def _chosen_link(self, link_id: str | None) -> str | None:
        lid = link_id or self.ctl.selected_link
        if lid is None or lid not in self.ctl.project.links:
            self.toasts.show_message(strings.LINK_PICK_ONE, None)
            return None
        return lid

    def edit_link_flow(self, link_id: str | None = None) -> None:
        """Edit the pairs, the name and the pin roles of a connection."""
        lid = self._chosen_link(link_id)
        if lid is None:
            return
        if self.ctl.read_only:
            self.ctl.refuse_read_only()
            return
        dlg = LinkDialog(self, self.theme, self.ctl.project, link_id=lid)
        if self.run_dialog(dlg) == QDialog.DialogCode.Accepted:
            self.ctl.edit_link(lid, dlg.pairs(), dlg.name(), dlg.roles())

    def rename_link_flow(self, link_id: str | None = None) -> None:
        lid = self._chosen_link(link_id)
        if lid is None:
            return
        if self.ctl.read_only:
            self.ctl.refuse_read_only()
            return
        name = self.ask_text(
            strings.LINK_RENAME_TITLE, strings.LINK_NAME, self.ctl.project.links[lid].name
        )
        if name is not None:
            self.ctl.rename_link(lid, name)

    def delete_link_flow(self, link_id: str | None = None) -> None:
        lid = self._chosen_link(link_id)
        if lid is None:
            return
        if self.ctl.read_only:
            self.ctl.refuse_read_only()
            return
        self.ctl.delete_link(lid)

    def create_harness_flow(self, link_id: str | None = None) -> None:
        """The one button that makes a harness from a connection: it says what will be added,
        asks once, and makes it as one undo step. Nothing makes a harness on its own."""
        lid = self._chosen_link(link_id)
        if lid is None:
            return
        if self.ctl.read_only:
            self.ctl.refuse_read_only()
            return
        project = self.ctl.project
        # a connection with a junction (format 5) asks for the splice part, the person's choice
        parts = core_splices.splice_parts(project) if needs_splice(project, lid) else []
        first = parts[0].id if parts else None
        try:
            sentence = harness_preview(project, lid, first)
        except edit.EditError as exc:
            self._error(str(exc))
            return
        dlg = CreateHarnessDialog(
            self, self.theme, sentence, parts, lambda part: harness_preview(project, lid, part)
        )
        if self.run_dialog(dlg) != QDialog.DialogCode.Accepted:
            return
        hid = self.ctl.create_harness_from_link(lid, dlg.splice_part())
        if hid is None:
            return
        if not self._stays_on_the_path():
            self.go_to("harness")
        self.harness_view.refresh()
        self.harness_view.select_harness(hid)

    def check_connections_flow(self) -> None:
        """Check my connections: the review of every connection, without changing anything. The
        findings are the cards of the Problems panel (filtered to the connections), where each
        one shows the connection on the diagram."""
        if not self.ctl.project.links:
            self.toasts.show_message(strings.LINK_CHECK_NONE, None)
            return
        # an info (a junction, format 5) is not a thing to look at
        found = [f for f in core_links.check_links(self.ctl.project) if f.severity != "info"]
        self.dock_problems.show()
        self.problems_list.show_filter("links")
        self.ctl.check_now()
        text = (
            strings.LINK_CHECK_FOUND[0 if len(found) == 1 else 1].format(len(found))
            if found
            else strings.LINK_CHECK_CLEAN
        )
        self.toasts.show_message(text, None, 8000)

    def show_link_harness_flow(self, link_id: str | None = None) -> None:
        """Show the harness that was made from a connection: the Harness tab opens on it."""
        lid = self._chosen_link(link_id)
        if lid is None:
            return
        hid = self.ctl.project.links[lid].harness_id
        if not hid or hid not in self.ctl.project.harnesses:
            self.toasts.show_message(strings.A_LINK_SHOW_HARNESS_NONE, None)
            return
        self._go_to_harness(hid)

    def bulk_wires_flow(self) -> None:
        """Edit > Edit all wires of the harness… (Ctrl+Shift+B): the Harness tab opens on the harness
        shown there and a window asks for the gauge, type, colour and length."""
        if self.ctl.read_only:
            self.ctl.refuse_read_only()
            return
        if not self.ctl.project.harnesses:
            self.toasts.show_message(strings.BULK_NO_HARNESS, None)
            return
        self.go_to("harness")
        self.harness_view.refresh()
        self.harness_view.wire_editor.bulk_edit()

    def _link_actions(self, link_id: str) -> list[QAction]:
        """The entries of a connection's row in the project tree."""
        link = self.ctl.project.links.get(link_id)
        if link is None:
            return []
        ro = self.ctl.read_only
        out: list[QAction] = []
        for name, text, slot, enabled in (
            ("edit", strings.A_LINK_EDIT, self.edit_link_flow, not ro),
            ("rename", strings.A_LINK_RENAME, self.rename_link_flow, not ro),
            (
                "harness",
                strings.A_LINK_HARNESS,
                self.create_harness_flow,
                not ro and not link.harness_id and bool(link.pairs),
            ),
            (
                "show-harness",
                strings.A_LINK_SHOW_HARNESS,
                self.show_link_harness_flow,
                bool(link.harness_id) and link.harness_id in self.ctl.project.harnesses,
            ),
            ("delete", strings.A_LINK_DELETE, self.delete_link_flow, not ro),
        ):
            act = QAction(text, self)
            act.setObjectName(f"tree-link-{name}")
            act.setEnabled(enabled)
            act.triggered.connect(lambda _c=False, f=slot: f(link_id))
            out.append(act)
        return out

    def _on_link_selection(self) -> None:
        """The Edit > Selected connection actions follow the connection that is picked."""
        c = self.ctl
        link = c.project.links.get(c.selected_link or "")
        have = link is not None and not c.read_only
        for act in (self.act_link_edit, self.act_link_rename, self.act_link_delete):
            act.setEnabled(have)
        self.act_link_harness.setEnabled(
            have and link is not None and not link.harness_id and bool(link.pairs)
        )
        made = link is not None and bool(link.harness_id) and link.harness_id in c.project.harnesses
        self.act_link_show_harness.setEnabled(made)
        # a disabled entry says why (feature audit of 5.1.0, F10)
        why = strings.WHY_SELECT_CONNECTION if link is None else ""
        why = why or (strings.WHY_READ_ONLY if c.read_only else "")
        for act, tip in (
            (self.act_link_edit, strings.A_LINK_EDIT_TIP),
            (self.act_link_rename, strings.A_LINK_RENAME_TIP),
            (self.act_link_delete, strings.A_LINK_DELETE_TIP),
        ):
            act.setToolTip(why or tip)
        if not why and link is not None:
            if link.harness_id:
                why = strings.WHY_LINK_HAS_HARNESS
            elif not link.pairs:
                why = strings.WHY_LINK_NO_PAIRS
        self.act_link_harness.setToolTip(why or strings.A_LINK_HARNESS_TIP)
        self.act_link_show_harness.setToolTip(
            strings.A_LINK_SHOW_HARNESS_TIP
            if made
            else strings.WHY_SELECT_CONNECTION
            if link is None
            else strings.A_LINK_SHOW_HARNESS_NONE
        )
        self.menu_connection.setEnabled(link is not None)
        self.menu_connection.menuAction().setToolTip(
            strings.M_CONNECTION_TIP if link is not None else strings.WHY_SELECT_CONNECTION
        )

    # ---- devices: a new device, parts, interface types, pins from a type or an interface -----------
    def add_device_flow(self) -> None:
        """Add > Device… (Ctrl+Shift+N): asks for the name (and the ID and subsystem), then adds
        an empty device in a free slot as one undo step and opens it in the Devices tab."""
        if self.ctl.read_only:
            self.ctl.refuse_read_only()
            return
        if self.quick_on():
            self._add_device_quick()
            return
        dlg = NewDeviceDialog(self, self.theme, self.ctl.project)
        if self.run_dialog(dlg) != QDialog.DialogCode.Accepted:
            return
        uid = self.ctl.add_device(
            count=dlg.count(), connector_part=dlg.connector_part(), **dlg.values()
        )
        if uid is None:
            return
        self.devices_view.show_unit(uid)
        if not self._stays_on_the_path():
            self.go_to("devices")
            self.devices_view.focus_name()

    def _add_device_quick(self, open_start: bool = False) -> None:
        """Add device in Quick mode: the window asks for a name (and a kind when wanted) only, the
        device gets a connector, and the diagram stays in front with the new device selected.
        `open_start`: the list *Start from* opens at the ground equipment (Ctrl+K)."""
        found = [(d.unit_id, d.name) for d in self.library_devices()]
        dlg = OwnDesignDialog(
            self, self.theme, self.ctl.project, "device", found, open_start=open_start
        )
        if self.run_dialog(dlg) != QDialog.DialogCode.Accepted:
            return
        if dlg.library_id():  # a device of the project's libraries (D-240)
            self.add_library_device_flow(dlg.library_id())
            return
        name = dlg.name.text().strip()
        if dlg.ground_id():  # ground equipment (design of 5.5.0, part E)
            uid = self.ctl.add_ground_device(dlg.ground_id(), name)
            if uid is None:
                return
            if self.quick_on():
                self._show_area("model", tab="diagram")
                self.view.focus_unit(uid)
            else:
                self.devices_view.show_unit(uid)
                self.go_to("devices")
            return
        if dlg.template_id():  # a kind of device: the connectors of its template
            uid = self.ctl.add_device_quick(name, dlg.template_id())
        elif dlg.specs():  # your own connectors and pins (design of 5.4.0, part C)
            uid = self.ctl.add_own_device(name, dlg.specs())
        else:  # no rows: one starter connector, so that Wire works at once
            uid = self.ctl.add_device_quick(name)
        if uid is None:
            return
        self._show_area("model", tab="diagram")
        self.view.focus_unit(uid)

    def add_ground_flow(self) -> None:
        """Add > Ground equipment… (and Ctrl+K *Add ground equipment*): the window of Add device
        with the list *Start from* open at the ground equipment (design of 5.5.0, part E)."""
        if self.ctl.read_only:
            self.ctl.refuse_read_only()
            return
        self._add_device_quick(open_start=True)

    def add_plug_flow(self, open_start: bool = True) -> None:
        """Add > Inhibit or enable plug…: the window of New harness with a plug chosen (design of 5.5.0,
        part E). On the Workbench, New harness offers the same choice."""
        if self.ctl.read_only:
            self.ctl.refuse_read_only()
            return
        dlg = OwnDesignDialog(self, self.theme, self.ctl.project, "harness", open_start=open_start)
        if self.run_dialog(dlg) != QDialog.DialogCode.Accepted:
            return
        self._own_harness_made(dlg)

    def _own_harness_made(self, dlg: OwnDesignDialog) -> None:
        if dlg.plug_id():
            hid = self.ctl.add_plug(
                dlg.plug_id(), dlg.plug_connector(), dlg.jumpers(), dlg.name.text().strip()
            )
        else:
            hid = self.ctl.add_own_harness(dlg.name.text().strip(), dlg.specs())
        if hid is None:
            return
        self.show_harness_editor(hid)

    def new_harness_flow(self) -> None:
        """Edit > New harness… (Ctrl+Shift+H): an empty harness made by hand, with no interface
        behind it; the Harness tab opens on its Connectors tab."""
        if self.ctl.read_only:
            self.ctl.refuse_read_only()
            return
        if self.quick_on():  # the Workbench: a name and its connectors in one window (part C)
            dlg = OwnDesignDialog(self, self.theme, self.ctl.project, "harness")
            if self.run_dialog(dlg) != QDialog.DialogCode.Accepted:
                return
            self._own_harness_made(dlg)
            return
        name = self.ask_text(strings.NEW_HARNESS_TITLE, strings.NEW_HARNESS_NAME, "")
        if not name:
            return
        try:
            ops, hid = manual_harness.plan_new_harness(self.ctl.project, name)
        except edit.EditError as exc:
            self._error(str(exc))
            return
        if not self.ctl.run(
            strings.STEP_NEW_HARNESS.format(hid), ops, message=strings.HARNESS_CREATED.format(hid)
        ):
            return
        self.go_to("harness")
        self.harness_view.refresh()
        self.harness_view.select_harness(hid)
        self.harness_view.show_connectors()

    def new_part_flow(self) -> str | None:
        """New part… (a connector part, with its mating half if asked): always pending and
        unverified. The part is chosen in the picker of the Devices tab afterwards."""
        if self.ctl.read_only:
            self.ctl.refuse_read_only()
            return None
        dlg = NewPartDialog(self, self.theme, self.ctl.project)
        if self.run_dialog(dlg) != QDialog.DialogCode.Accepted:
            return None
        pair, fields = dlg.values()
        pid = self.ctl.add_part(pair, **fields)
        if pid:
            self.devices_view.select_part(pid)
        return pid

    def new_type_flow(self) -> str | None:
        if self.ctl.read_only:
            self.ctl.refuse_read_only()
            return None
        dlg = NewTypeDialog(self, self.theme, self.ctl.project)
        if self.run_dialog(dlg) != QDialog.DialogCode.Accepted:
            return None
        return self.ctl.add_interface_type(**dlg.values())

    def fill_pins_flow(self, connector_id: str, pins: list[str]) -> None:
        """Fill from interface type… (Ctrl+L in the pin table)."""
        dlg = FillDialog(self, self.theme, self.ctl.project, connector_id, pins)
        accepted = self.run_dialog(dlg) == QDialog.DialogCode.Accepted
        if dlg.wants_new_type:
            if self.new_type_flow():
                self.fill_pins_flow(connector_id, pins)
            return
        if accepted:
            self.ctl.fill_pins(connector_id, pins, dlg.type_id(), fixed=dlg.fixed.isChecked())

    def contact_pins_flow(self, connector_id: str, pins: list[str]) -> None:
        """Cable contact… of the selected pins (the pin table's menu and button)."""
        dlg = ContactDialog(self, self.theme, self.ctl.project, connector_id, pins)
        if self.run_dialog(dlg) == QDialog.DialogCode.Accepted:
            self.ctl.set_pin_contacts(connector_id, pins, dlg.part_id())

    def assign_pins_flow(self, connector_id: str, pins: list[str]) -> None:
        """Assign to interface… (Ctrl+Enter in the pin table)."""
        dlg = AssignDialog(self, self.theme, self.ctl.project, connector_id, pins)
        accepted = self.run_dialog(dlg) == QDialog.DialogCode.Accepted
        if dlg.wants_new_interface:
            before = set(self.ctl.project.interfaces)
            self.new_interface_flow()
            if set(self.ctl.project.interfaces) != before:
                self.assign_pins_flow(connector_id, pins)
            return
        if accepted and dlg.port():  # a whole named port (D-237)
            self.ctl.assign_port(connector_id, dlg.port(), dlg.interface_id())
        elif accepted:
            chosen, signals = dlg.assignment()
            self.ctl.assign_pins(connector_id, chosen, dlg.interface_id(), signals)

    def pin_rows_flow(self, kind: str, object_id: str) -> bool:
        """*Edit rows…* of a box connector (the Devices tab, kind "connector") or of a connector
        part (the Inspector, kind "part"): the dialog *Pin rows of …* (format 4, design of 4.0.0
        section 9); what it ends with is one undo step through the plans of
        `core/row_layout_edit.py`. False when nothing changed."""
        if self.ctl.read_only:
            self.ctl.refuse_read_only()
            return False
        p = self.ctl.project
        if kind == "part" and object_id in p.parts:
            dlg = PinRowsDialog(self, self.theme, p, part=object_id)
        elif kind == "connector" and object_id in p.connectors:
            dlg = PinRowsDialog(self, self.theme, p, connector=object_id)
        else:
            return False
        if self.run_dialog(dlg) != QDialog.DialogCode.Accepted:
            return False
        if dlg.action == "back":
            return self.ctl.clear_row_layout(connector=object_id)
        try:
            layout = dlg.typed_rows()
        except ValueError as exc:  # (OK is off while the text is not rows)
            self.ctl.message.emit(str(exc), False)
            return False
        if dlg.action == "share":
            return self.ctl.share_rows_with_part(object_id, layout)
        target = {"part": object_id} if kind == "part" else {"connector": object_id}
        return self.ctl.set_row_layout(layout, **target)

    def device_check_flow(self, unit_id: str) -> bool:
        """*Mark as checked…* of a device (the Devices tab and the Library window; format 5, design
        of 5.0.0 section 8.2): who, the day (today proposed) and the ICD (proposed from the
        connectors), then one undo step through `device_check.plan_set_device_checked`. False
        when nothing changed."""
        if self.ctl.read_only:
            self.ctl.refuse_read_only()
            return False
        p = self.ctl.project
        if unit_id not in p.units:
            return False
        dlg = DeviceCheckDialog(self, self.theme, p, unit_id, date.today().isoformat())
        if self.run_dialog(dlg) != QDialog.DialogCode.Accepted:
            return False
        by, on, icd = dlg.values()
        return self.ctl.set_device_checked(unit_id, by, on, icd)

    def show_connector(self, object_id: str) -> None:
        """Show of a row layout check (design of 4.0.0 section 9): a device connector in the
        Devices tab, a cable connector or a part in the Inspector (the cable connector's harness
        in the Harness tab); anything else as any finding."""
        p = self.ctl.project
        box = p.connectors.get(object_id)
        if box is not None and box.unit_id is not None:
            self.go_to("devices")
            self.devices_view.select_connector(object_id)
            return
        kind = "part" if object_id in p.parts else "cable_end"
        found = cable_ends.connector_of(p, object_id)
        if kind == "cable_end" and found is None:
            self.show_object(object_id)
            return
        if found is not None:
            self.show_harness_view()
            select_harness = getattr(self.harness_target(), "select_harness", None)
            if select_harness is not None:
                select_harness(found[0].id)
        self.dock_right.show()
        self.inspector.show_object(kind, object_id, tab="inspector")

    def choose_port_flow(self, interface_id: str, connector_id: str) -> bool:
        """Choose port… of an interface end in the Inspector: the port's pins are locked to the
        interface, one undo step (D-237)."""
        if self.ctl.read_only:
            self.ctl.refuse_read_only()
            return False
        p = self.ctl.project
        if interface_id not in p.interfaces or connector_id not in p.connectors:
            return False
        dlg = PortDialog(self, self.theme, p, connector_id, interface_id)
        if self.run_dialog(dlg) != QDialog.DialogCode.Accepted or not dlg.port():
            return False
        return self.ctl.assign_port(connector_id, dlg.port(), interface_id)

    def _duplicate_device(self, unit_id: str) -> None:
        """Duplicate in the Devices tab: the same step as Edit > Duplicate on that unit."""
        self.ctl.select("unit", unit_id)
        self.ctl.duplicate_selected()

    def export_pinout_flow(self, unit_id: str) -> None:
        """ "Export pinout" of the Devices tab: ask where, then write the rows as they are shown."""
        suggested = f"{unit_id}_pinout.csv"
        path = self.ask_save_path(strings.DV_EXPORT_TITLE, suggested, strings.DV_EXPORT_FILTER)
        if not path:
            return
        try:
            written = self.devices_view.export_to(Path(path))
        except (OSError, ValueError) as exc:
            self._error(self._explain(exc, Path(path).parent))
            return
        self.toasts.show_message(strings.DV_EXPORTED.format(written.name), None)

    def save_device_to_library_flow(self, unit_id: str) -> None:
        """ "Save to library…" of the Devices tab: ask where, then add the device to that file."""
        path = self.ask_save_path(
            strings.DV_LIB_SAVE_TITLE,
            device_library.default_file_name([unit_id]),
            strings.DV_LIB_FILTER,
        )
        if not path:
            return
        target = Path(path)
        project = self.ctl.project
        try:
            done = save_devices_asking(
                self,
                self.run_dialog,
                lambda **kw: device_library.save_devices_to_file(target, project, [unit_id], **kw),
            )
        except (HarnessError, OSError) as exc:
            self._error(self._explain(exc, target.parent))
            return
        if done is None:  # cancelled at the question: nothing was written
            return
        if done.new_ids:
            message = strings.LIB_SAVED_AS_NEW.format(unit_id, target.name, done.new_ids[unit_id])
        else:
            message = strings.DV_LIB_SAVED.format(unit_id, target.name)
        self.toasts.show_message(" ".join([message, *done.notes]), None)

    # ---- the library window and its folder (workshop M4, D-175) -------------------------------------
    def library_folder(self) -> str:
        """The library folder of this person ('' while none is chosen); kept in the settings."""
        return str(self.settings.value(LIBRARY_FOLDER_KEY, "") or "")

    def set_library_folder(self, folder: str) -> None:
        """Use this folder as the library ('' for none): stored, shown on the Settings page and read
        by the library window if it is open. Nothing is written into the folder."""
        folder = folder.strip()
        if folder:
            self.settings.setValue(LIBRARY_FOLDER_KEY, folder)
        else:
            self.settings.remove(LIBRARY_FOLDER_KEY)
        self.settings_page.show_library_folder(folder)
        if self.library_window is not None:
            self.library_window.set_folder(folder)
        self.library_links.refresh()  # the person's folder is a library of the editor (D-240)

    def choose_library_folder_flow(self) -> None:
        """File > Library folder…: ask for the folder and use it."""
        path = self.ask_folder(strings.LIB_FOLDER_TITLE)
        if path:
            self.set_library_folder(path)

    def open_library_flow(self) -> None:
        """File > Library… (Ctrl+Shift+O): the library window, beside the editor, not modal."""
        win = self.library_window
        if win is None:
            win = LibraryWindow(self.ctl, self.theme, self.settings, self)
            win.run_dialog = lambda dlg: self.run_dialog(dlg)
            win.ask_choice = lambda title, text, buttons: self.ask_choice(title, text, buttons)
            win.copier = self._copy_link
            win.folderChangeRequested.connect(self.choose_library_folder_flow)
            win.libraryWritten.connect(lambda: self.library_links.refresh())
            win.checkRequested.connect(self.device_check_flow)
            self.library_window = win
        win.show()
        win.raise_()
        win.activateWindow()

    def add_from_library_flow(self) -> None:
        """ "Add from library…" of the Devices tab: choose a file, tick the devices, add them as
        one undo step."""
        if self.ctl.read_only:
            self.ctl.refuse_read_only()
            return
        path = self.ask_open_path(strings.DV_LIB_OPEN_TITLE, strings.DV_LIB_FILTER)
        if not path:
            return
        try:
            data = device_library.read_library(Path(path))
        except (HarnessError, OSError) as exc:
            self._error(self._explain(exc, Path(path).parent))
            return
        dlg = LibraryDialog(self, self.theme, self.ctl.project, data)
        if self.run_dialog(dlg) != QDialog.DialogCode.Accepted:
            return
        # one core function adds the devices with the import record of the file; a taken ID asks
        # what to do: add copies, adopt, or add under another ID (D-240)
        try:
            libs = library_link.file_library(Path(path), self.ctl.root)
            add = plan_library_add(self.library_host(), libs, dlg.selected())
        except (HarnessError, OSError) as exc:
            self._error(self._explain(exc, Path(path).parent))
            return
        if add is None or not add.ops:
            return
        if not self.ctl.run(add.label or strings.STEP_ADD_DEVICES, add.ops):
            return
        added = add.ids or add.adopted
        if not self._stays_on_the_path():
            self.go_to("devices")
        self.devices_view.show_unit(added[0])
        words = [strings.DV_LIB_ADDED.format(len(add.ids), Path(path).name)] if add.ids else []
        words += [strings.TAKEN_ADOPTED.format(u) for u in add.adopted]
        self.toasts.show_message(" ".join(words), None)

    # ---- the project's device libraries in the editor (D-240, pull request 4) -----------------------
    def _build_library_links(self) -> None:
        """The project's libraries and the states of its devices (read in a helper thread), the
        chips of the Inspector and the Devices tab, and the *From library* section of the diagram's
        *Add here*."""
        self.library_links = LibraryLinks(self.ctl, self.library_folder)
        self.library_links.ready.connect(self._library_ready)
        self.library_links.newer.connect(self._library_newer)
        for view in (self.inspector, self.devices_view):
            view.library_state = self._library_state
            view.libraryReviewRequested.connect(self.review_library_flow)
        self.view.library_devices = lambda: [
            (
                d.unit_id,
                strings.FROM_LIBRARY_ENTRY.format(id=d.unit_id, name=d.name),
                strings.FROM_LIBRARY_TIP.format(id=d.unit_id, library=d.library.name, file=d.file),
            )
            for d in self.library_devices()
        ]
        self.view.add_from_library = lambda uid, x, y: self.add_library_device_flow(uid, (x, y))
        self.library_links.refresh()

    def library_host(self) -> Host:
        return Host(self, self.theme, self.ctl, self.run_dialog, self.ask_choice)

    def _library_state(self, unit_id: str) -> tuple[library_link.LinkState | None, LinkInfo | None]:
        info = self.library_links.info
        return (info.state(unit_id) if info is not None else None), info

    def library_devices(self) -> list[library_link.LibraryDevice]:
        """The devices of the project's libraries that can be added, by ID (none while the
        libraries are not read yet)."""
        info = self.library_links.info
        return info.devices() if info is not None else []

    def _library_ready(self) -> None:
        """The states arrived: the chips, the notice and the Settings list follow."""
        self.inspector.refresh_library()
        self.devices_view.refresh_library()
        self._review_changed()  # (the column Library of the Review page)
        self._show_project_libraries()
        if self.alerts.is_showing("library"):
            info = self.library_links.info
            found = info.newer() if info is not None else []
            if found:
                self._library_newer(found)
            else:
                self.alerts.clear("library")

    def _library_newer(self, found: list[str]) -> None:
        """The notice of a project that opens: a library has a newer version of a device. It
        never applies anything; *Review…* shows the first one."""
        first = found[0]
        self.alerts.show_banner(
            "library",
            "info",
            notice_text(found),
            details=[strings.NOTICE_NEWER_DETAIL],
            actions=[(strings.NOTICE_REVIEW, lambda: self.review_library_flow(first))],
        )

    def _fill_library_menu(self) -> None:
        """Edit > Add device: the section *From library* with the devices of the project's
        libraries (made each time the menu opens, so it follows the libraries)."""
        for act in self._library_menu_actions:
            self.menu_add.removeAction(act)
            act.deleteLater()
        self._library_menu_actions = []
        found = self.library_devices()
        if not found:
            return
        self._library_menu_actions.append(self.menu_add.addSection(strings.FROM_LIBRARY))
        for d in found:
            act = QAction(
                strings.FROM_LIBRARY_ENTRY.format(id=d.unit_id, name=d.name), self.menu_add
            )
            act.setObjectName(f"menu-add-library-{d.unit_id}")
            act.setToolTip(
                strings.FROM_LIBRARY_TIP.format(id=d.unit_id, library=d.library.name, file=d.file)
            )
            act.setEnabled(not self.ctl.read_only)
            act.triggered.connect(partial(self.add_library_device_flow, d.unit_id))
            self.menu_add.addAction(act)
            self._library_menu_actions.append(act)

    def add_library_device_flow(self, unit_id: str, at: tuple[float, float] | None = None) -> None:
        """*From library* in a picker: add the library device with the record of its file, as one
        undo step; a taken ID asks what to do. `at` is a place on the diagram."""
        if self.ctl.read_only:
            self.ctl.refuse_read_only()
            return
        try:
            add = plan_library_add(self.library_host(), self.library_links.libraries(), [unit_id])
        except HarnessError as exc:
            self._error(str(exc))
            return
        if add is None or not add.ops:
            return
        ops = add.ops
        if at is not None and add.ids:
            ops = placed_at(self.ctl.project, ops, add.ids[0], *at)
        if not self.ctl.run(add.label, ops, message=add.message()):
            return
        first = (add.ids or add.adopted)[0]
        self.ctl.select("unit", first)
        if add.notes:
            self.toasts.show_message(" ".join([add.message(), *add.notes]), None, 8000)

    def review_library_flow(self, unit_id: str) -> None:
        """Review the library's version of a project device (the chip, the notice): take it, keep
        this project's, or save this project's to the library."""
        try:
            message, wrote = review_flow(
                self.library_host(),
                self.library_links.libraries(),
                unit_id,
                self.library_links.info,
            )
        except (HarnessError, OSError) as exc:
            self._error(self._explain(exc, None))
            return
        if wrote:
            self.library_links.refresh()
            if self.library_window is not None:
                self.library_window.refresh()
        if message:
            self.toasts.show_message(message, None)

    # ---- Settings > Project > Device libraries of this project (device-libraries.json) ------------
    def libraries_changed(self, *, notice: bool = False) -> None:
        """The project's libraries may be others now (a project opened, device-libraries.json
        written or copied): read them again, and the library window with them."""
        self.library_links.refresh(notice=notice)
        if self.library_window is not None:
            self.library_window.refresh()

    def project_libraries_flow(self) -> None:
        """File > Device libraries of this project…: the list on the Settings page."""
        self.set_area("settings")
        self.settings_page.show_section("project")
        self.settings_page.project_libraries.setFocus()

    def _project_paths(self) -> tuple[list[str], str]:
        root = self.ctl.root
        if root is None:
            return [], ""
        try:
            return library_pointer.read_pointer(root), ""
        except library_pointer.PointerError as exc:
            return [], f"{library_pointer.FILE}: {exc}"

    def _show_project_libraries(self, note: str = "") -> None:
        paths, problem = self._project_paths()
        why = (
            strings.SETTINGS_PROJECT_LIBRARIES_NO_FOLDER
            if self.ctl.root is None
            else strings.SETTINGS_PROJECT_LIBRARIES_READ_ONLY
            if self.ctl.read_only
            else problem
        )
        self.settings_page.show_project_libraries(paths, note, why)

    def _write_project_libraries(self, paths: list[str]) -> None:
        root = self.ctl.root
        if root is None:
            return
        try:
            library_pointer.write_pointer(root, paths)
        except (HarnessError, OSError) as exc:
            self._show_project_libraries(self._explain(exc, root))
            return
        n = len(paths)
        note = (
            strings.SETTINGS_PROJECT_LIBRARIES_WRITTEN_ONE
            if n == 1
            else strings.SETTINGS_PROJECT_LIBRARIES_WRITTEN.format(n)
        )
        self._show_project_libraries(note)
        self.toasts.show_message(note, None)
        self.libraries_changed()

    def add_project_library_flow(self) -> None:
        """*Add library…*: ask for a folder and name it in device-libraries.json, at once and
        outside undo."""
        root = self.ctl.root
        if root is None or self.ctl.read_only:
            return
        folder = self.ask_folder(strings.SETTINGS_PROJECT_LIBRARIES_TITLE)
        if not folder:
            return
        paths, problem = self._project_paths()
        if problem:
            self._show_project_libraries(problem)
            return
        try:
            path = library_pointer.relative_path(folder, root)
            library_pointer.pointer_document([*paths, path] if path not in paths else paths)
        except library_pointer.PointerError as exc:
            self._show_project_libraries(str(exc))
            return
        if path in paths:
            self._show_project_libraries()
            return
        self._write_project_libraries([*paths, path])

    def remove_project_library(self, path: str) -> None:
        """*Remove*: take the folder out of device-libraries.json, at once and outside undo."""
        if self.ctl.root is None or self.ctl.read_only:
            return
        paths, problem = self._project_paths()
        if problem or path not in paths:
            self._show_project_libraries(problem)
            return
        self._write_project_libraries([p for p in paths if p != path])

    def export_table_flow(self, name: str, fmt: str) -> None:
        """ "Export table" of the Lists tab: ask where, then write the rows as they are shown."""
        path = self.ask_save_path(
            strings.LISTS_EXPORT_TITLE, f"{name}.{fmt}", strings.LISTS_EXPORT_FILTER.get(fmt, "")
        )
        if not path:
            return
        try:
            written = self.lists_panel.export_to(Path(path), name)
        except (OSError, ValueError) as exc:
            self._error(self._explain(exc, Path(path).parent))
            return
        self.toasts.show_message(strings.LISTS_EXPORTED.format(written.name), None)

    @staticmethod
    def _ask_open_path(title: str, filters: str) -> str | None:
        path, _ = QFileDialog.getOpenFileName(None, title, "", filters)
        return path or None

    @staticmethod
    def _ask_save_path(title: str, suggested: str, filters: str) -> str | None:
        path, _ = QFileDialog.getSaveFileName(None, title, suggested, filters)
        return path or None

    # ---- actions -------------------------------------------------------------------------------
    def _act(
        self,
        text: str,
        slot: Callable[[], None],
        shortcut: str | QKeySequence.StandardKey | None = None,
        *,
        checkable: bool = False,
        name: str = "",
        only_in: tuple[QWidget, ...] = (),
    ) -> QAction:
        """An action on the window. With `only_in`, the shortcut works only while one of those
        widgets has the keyboard focus (so a bare F or Delete cannot act from another panel)."""
        a = QAction(text, self)
        if name:
            a.setObjectName(name)
        if shortcut is not None:
            a.setShortcut(QKeySequence(shortcut))
            a.setShortcutContext(
                Qt.ShortcutContext.WidgetShortcut if only_in else Qt.ShortcutContext.WindowShortcut
            )
        a.setCheckable(checkable)
        a.triggered.connect(lambda _c=False: slot())
        self.addAction(a)
        for widget in only_in:
            widget.addAction(a)
        return a

    def _build_actions(self) -> None:
        a = self._act
        self.act_new = a(strings.A_NEW, self.new_project_flow, "Ctrl+N", name="act-new")
        self.act_new_example = a(
            strings.A_NEW_EXAMPLE, self.new_from_example_flow, name="act-new-example"
        )
        self.act_open = a(strings.A_OPEN, self.open_flow, "Ctrl+O", name="act-open")
        self.act_save = a(strings.A_SAVE, self._save_copy_noop, "Ctrl+S", name="act-save")
        self.act_save_as = a(strings.A_SAVE_AS, self._save_copy, "Ctrl+Shift+S", name="act-save-as")
        self.act_import = a(
            strings.A_IMPORT, self.import_interfaces_flow, "Ctrl+Shift+I", name="act-import"
        )
        self.act_library = a(
            strings.A_LIBRARY, self.open_library_flow, "Ctrl+Shift+O", name="act-library"
        )
        self.act_library.setToolTip(strings.A_LIBRARY_TIP)
        self.act_library_folder = a(
            strings.A_LIBRARY_FOLDER, self.choose_library_folder_flow, name="act-library-folder"
        )
        self.act_library_folder.setToolTip(strings.A_LIBRARY_FOLDER_TIP)
        self.act_project_libraries = a(
            strings.A_PROJECT_LIBRARIES, self.project_libraries_flow, name="act-project-libraries"
        )
        self.act_project_libraries.setToolTip(strings.A_PROJECT_LIBRARIES_TIP)
        self.act_quit = a(strings.A_QUIT, self._quit, "Ctrl+Q", name="act-quit")
        self.act_undo = a(strings.UNDO, self.ctl.undo, "Ctrl+Z", name="act-undo")
        self.act_redo = a(strings.REDO, self.ctl.redo, "Ctrl+Y", name="act-redo")
        self.act_redo.setShortcuts([QKeySequence("Ctrl+Y"), QKeySequence("Ctrl+Shift+Z")])
        self.act_redo2 = self.act_redo  # (the second key is a second shortcut of Redo)
        self.act_delete = a(
            strings.DELETE,
            self.delete_flow,
            "Delete",
            name="act-delete",
            # not from other panels (the project tree reports its own Delete)
            only_in=(self.view, self.interface_table.view, self.unit_table.view),
        )
        self.act_redundant = a(
            strings.REDUNDANT_COPY, self._redundant_selected, name="act-redundant"
        )
        self.act_connect_tool = a(
            strings.TOOL_CONNECT, self.ctl.begin_link, "C", name="act-connect"
        )  # the pinout way; the interface types are in Edit > Connect with an interface type
        self.act_link_connectors = a(
            strings.A_LINK, self.link_flow, "Ctrl+Shift+K", name="act-link-connectors"
        )
        self.act_link_edit = a(strings.A_LINK_EDIT, self.edit_link_flow, name="act-link-edit")
        self.act_link_rename = a(
            strings.A_LINK_RENAME, self.rename_link_flow, name="act-link-rename"
        )
        self.act_link_harness = a(
            strings.A_LINK_HARNESS, self.create_harness_flow, name="act-link-harness"
        )
        self.act_link_show_harness = a(
            strings.A_LINK_SHOW_HARNESS, self.show_link_harness_flow, name="act-link-show-harness"
        )
        self.act_link_show_harness.setToolTip(strings.A_LINK_SHOW_HARNESS_TIP)
        self.act_link_delete = a(
            strings.A_LINK_DELETE, self.delete_link_flow, name="act-link-delete"
        )
        # the ends of cables drawn by hand, without the mouse (M4c): Edit > Cable ends
        self.act_leave_loose = a(
            strings.A_LEAVE_LOOSE, self.leave_loose_flow, name="act-leave-loose"
        )
        self.act_leave_loose.setToolTip(strings.A_LEAVE_LOOSE_TIP)
        self.act_plug_loose = a(
            strings.A_PLUG_LOOSE_MENU, self.plug_loose_flow, name="act-plug-loose"
        )
        self.act_plug_loose.setToolTip(strings.A_PLUG_LOOSE_TIP)
        self.act_unplug = a(strings.A_UNPLUG_MENU, self.unplug_flow, name="act-unplug")
        self.act_unplug.setToolTip(strings.A_UNPLUG_TIP)
        self.act_check_connections = a(
            strings.A_CHECK_CONNECTIONS, self.check_connections_flow, name="act-check-connections"
        )
        self.act_select_tool = a(strings.TOOL_SELECT, self.ctl.end_connect, name="act-select")
        self.act_add_zone = a(strings.A_ADD_ZONE, self.add_zone_flow, name="act-add-zone")
        # the three roles (D-176, S9): exclusive, checkable; View > Role and Settings are views of them
        self.act_role_systems = a(
            strings.ROLE_SYSTEMS,
            lambda: self.set_role(SYSTEMS),
            checkable=True,
            name="act-role-systems",
        )
        self.act_role_electrical = a(
            strings.ROLE_ELECTRICAL,
            lambda: self.set_role(ELECTRICAL),
            checkable=True,
            name="act-role-electrical",
        )
        self.act_role_ait = a(
            strings.ROLE_AIT, lambda: self.set_role(AIT), checkable=True, name="act-role-ait"
        )
        self.act_role_systems.setToolTip(strings.ROLE_SYSTEMS_TIP)
        self.act_role_electrical.setToolTip(strings.ROLE_ELECTRICAL_TIP)
        self.act_role_ait.setToolTip(strings.ROLE_AIT_TIP)
        rgroup = QActionGroup(self)
        rgroup.addAction(self.act_role_systems)
        rgroup.addAction(self.act_role_electrical)
        rgroup.addAction(self.act_role_ait)
        self.act_role_electrical.setChecked(True)
        self.act_guided = a(
            strings.GUIDED, lambda: self.ctl.set_mode("guided"), checkable=True, name="act-guided"
        )
        self.act_expert = a(
            strings.EXPERT, lambda: self.ctl.set_mode("expert"), checkable=True, name="act-expert"
        )
        group = QActionGroup(self)
        group.addAction(self.act_guided)
        group.addAction(self.act_expert)
        self.act_guided.setChecked(True)
        self.act_dark = a(strings.A_DARK, self._toggle_dark, checkable=True, name="act-dark")
        self.theme_actions: dict[str, QAction] = {}
        tgroup = QActionGroup(self)
        for mode, label in (
            ("system", strings.A_THEME_SYSTEM),
            ("light", strings.A_THEME_LIGHT),
            ("dark", strings.A_THEME_DARK),
        ):
            act = a(
                label, partial(self.set_theme_mode, mode), checkable=True, name=f"act-theme-{mode}"
            )
            tgroup.addAction(act)
            self.theme_actions[mode] = act
        self.theme_actions[self.theme.mode].setChecked(True)
        self.act_minimap = a(
            strings.A_MINIMAP, self._toggle_minimap, checkable=True, name="act-minimap"
        )
        self.act_labels = a(
            strings.A_LABELS, self._toggle_labels, checkable=True, name="act-labels"
        )
        self.act_connection_ends = a(
            strings.A_CONNECTION_ENDS,
            self._toggle_connection_ends,
            checkable=True,
            name="act-connection-ends",
        )
        self.act_connection_ends.setToolTip(strings.A_CONNECTION_ENDS_TIP)
        self.act_reduce_motion = a(
            strings.SETTINGS_REDUCE_MOTION,
            self._toggle_reduce_motion,
            checkable=True,
            name="act-reduce-motion",
        )
        self.act_minimap.setChecked(True)
        self.act_problem_notices = a(
            strings.A_PROBLEM_NOTICES,
            self._toggle_problem_notices,
            checkable=True,
            name="act-problem-notices",
        )
        self.act_problem_notices.setToolTip(strings.A_PROBLEM_NOTICES_TIP)
        self.act_problem_notices.setChecked(True)
        self.act_quick = a(strings.A_QUICK, self._toggle_quick, checkable=True, name="act-quick")
        self.act_quick.setToolTip(strings.A_QUICK_TIP)
        self.scale_actions: dict[int, QAction] = {}
        sgroup = QActionGroup(self)
        for pct in SCALES:
            act = a(
                f"{pct}%", partial(self.set_scale, pct), checkable=True, name=f"act-scale-{pct}"
            )
            sgroup.addAction(act)
            self.scale_actions[pct] = act
        self.scale_actions[100].setChecked(True)
        self.act_zoom_in = a(
            strings.ZOOM_IN, lambda: self.view.zoom_by(1.2), "Ctrl+=", name="act-zoom-in"
        )
        self.act_zoom_out = a(
            strings.ZOOM_OUT, lambda: self.view.zoom_by(1 / 1.2), "Ctrl+-", name="act-zoom-out"
        )
        self.act_fit = a(
            strings.A_FIT_ALL, lambda: self.view.fit(), "F", name="act-fit", only_in=(self.view,)
        )
        self.act_arrange = a(
            strings.A_ARRANGE, self.arrange_flow, "Ctrl+Shift+L", name="act-arrange"
        )
        self._build_canvas_actions()
        self.act_wire_colours = a(
            strings.A_WIRE_COLOURS, self.wire_colours_flow, name="act-wire-colours"
        )
        self.act_commands = a(strings.A_COMMANDS, self.open_commands, "Ctrl+K", name="act-commands")
        self.act_guide = a(strings.A_GUIDE, self.guide_flow, "F1", name="act-guide")
        self.act_glossary = a(strings.A_GLOSSARY, self.glossary_flow, name="act-glossary")
        self.act_assumptions = a(
            strings.A_ASSUMPTIONS, self.assumptions_flow, name="act-assumptions"
        )
        self.act_journal = a(strings.A_JOURNAL, self.history_flow, name="act-journal")
        self.act_extensions = a(strings.A_EXTENSIONS, self.extensions_flow, name="act-extensions")
        self.act_sample = a(strings.A_SAMPLE, self.sample_flow, name="act-sample")
        self.act_about = a(strings.A_ABOUT, self.about_flow, name="act-about")
        self.act_issues = a(strings.A_ISSUES, self.issues_flow, name="act-issues")
        self._build_shell_actions()

    # ---- shell actions: generate, check, export, change control, views, layout (ux/shell) ---------
    def _build_shell_actions(self) -> None:
        a = self._act
        self.act_generate = a(strings.A_GENERATE, self.generate_flow, "Ctrl+G", name="act-generate")
        self.act_check = a(strings.A_CHECK, self.check_flow, "F5", name="act-check")
        self.act_cancel_check = a(
            strings.A_CANCEL_CHECK, self.ctl.cancel_check, name="act-cancel-check"
        )
        self.act_export = a(strings.A_EXPORT, self.export_dialog_flow, "Ctrl+E", name="act-export")
        self.act_export_diagram = a(
            strings.A_EXPORT_DIAGRAM, self.export_diagram_flow, name="act-export-diagram"
        )
        self.act_export_diagram.setToolTip(strings.A_EXPORT_DIAGRAM_TIP)
        self.act_review = a(strings.A_REVIEW, partial(self.change_target, "review"), name="act-review")  # fmt: skip
        self.act_release = a(strings.A_RELEASE, partial(self.change_target, "release"), name="act-release")  # fmt: skip
        self.act_revise = a(strings.A_REVISE, partial(self.change_target, "revise"), name="act-revise")  # fmt: skip
        self.act_changes = a(strings.A_CHANGES, partial(self.harness_step, "changes"), name="act-changes")  # fmt: skip
        self.act_history = a(strings.A_HISTORY, partial(self.harness_step, "history"), name="act-history")  # fmt: skip
        self.act_delete_harness = a(strings.A_DELETE_HARNESS, partial(self.harness_step, "delete"), name="act-delete-harness")  # fmt: skip
        self.act_changes.setToolTip(strings.CHANGES_TIP)
        self.act_history.setToolTip(strings.HISTORY_TIP)
        self.act_delete_harness.setToolTip(strings.DELETE_HARNESS_TIP)
        self.act_values = a(strings.A_VALUES, self.values_flow, name="act-values")
        self.act_document = a(strings.A_DOCUMENT, self.document_flow, name="act-document")
        self.act_plan_settings = a(
            strings.A_PLAN_SETTINGS, self.harness_plan_flow, name="act-plan-settings"
        )
        self.act_document.setToolTip(strings.A_DOCUMENT_TIP)
        self.act_plan_settings.setToolTip(strings.A_PLAN_SETTINGS_TIP)
        self.act_new_interface = a(
            strings.A_NEW_INTERFACE, self.new_interface_flow, "Ctrl+I", name="act-new-interface"
        )
        self.act_add_device = a(
            strings.A_ADD_DEVICE, self.add_device_flow, "Ctrl+Shift+N", name="act-add-device"
        )
        self.act_add_device.setToolTip(f"{strings.A_ADD_DEVICE_TIP} (Ctrl+Shift+N)")
        self.act_new_harness = a(
            strings.A_NEW_HARNESS, self.new_harness_flow, "Ctrl+Shift+H", name="act-new-harness"
        )
        self.act_new_harness.setToolTip(f"{strings.A_NEW_HARNESS_TIP} (Ctrl+Shift+H)")
        self.act_add_ground = a(strings.A_ADD_GROUND, self.add_ground_flow, name="act-add-ground")
        self.act_add_ground.setToolTip(strings.A_ADD_GROUND_TIP)
        self.act_add_plug = a(strings.A_ADD_PLUG, self.add_plug_flow, name="act-add-plug")
        self.act_add_plug.setToolTip(strings.A_ADD_PLUG_TIP)
        self.act_bulk_wires = a(
            strings.A_BULK_WIRES, self.bulk_wires_flow, "Ctrl+Shift+B", name="act-bulk-wires"
        )
        self.act_bulk_wires.setToolTip(f"{strings.A_BULK_WIRES_TIP} (Ctrl+Shift+B)")
        self.act_problems = a(
            strings.A_PROBLEMS, self.toggle_problems, "Ctrl+Shift+M", name="act-problems"
        )
        self.act_reset_layout = a(
            strings.A_RESET_LAYOUT, self.reset_layout, name="act-reset-layout"
        )
        # the way back to the side panels in the Systems engineer role (stage S2); it exists, hidden
        # and disabled (so the palette skips it), in the Electrical / AIT engineer role
        self.act_show_panels = a(
            strings.A_SHOW_PANELS,
            lambda: self.show_panels(self.act_show_panels.isChecked()),
            checkable=True,
            name="act-show-panels",
        )
        self.act_show_panels.setToolTip(strings.SHOW_PANELS_TIP)
        self.act_show_panels.setEnabled(False)
        self.act_show_panels.setVisible(False)
        self.act_next_pane = a(strings.A_NEXT_PANE, partial(self._cycle, 1), "F6", name="act-next-pane")  # fmt: skip
        self.act_prev_pane = a(strings.A_PREV_PANE, partial(self._cycle, -1), "Shift+F6", name="act-prev-pane")  # fmt: skip
        self.go_actions: dict[str, QAction] = {}
        # the Next step page in every role's Go menu and in Ctrl+K (5.1.0: a role hides tools, never
        # places; in Quick mode the rail does not list it)
        self.act_go_next = a(strings.GO_NEXT, lambda: self.set_area("next"), name="act-go-next")
        self.act_go_next.setToolTip(strings.GO_NEXT_TIP)
        self.act_go_home = a(
            strings.GO_HOME, lambda: self.set_area("home"), "Ctrl+7", name="act-go-home"
        )
        self.act_go_settings = a(strings.GO_SETTINGS, lambda: self.set_area("settings"), "Ctrl+,", name="act-go-settings")  # fmt: skip
        # the as-built records (S9): the page, and the two files that go with it
        self.act_go_asbuilt = a(strings.GO_ASBUILT, lambda: self.set_area("asbuilt"), name="act-go-asbuilt")  # fmt: skip
        self.act_import_asbuilt = a(strings.A_IMPORT_ASBUILT, self.asbuilt_import_flow, name="act-import-asbuilt")  # fmt: skip
        self.act_import_asbuilt.setToolTip(strings.A_IMPORT_ASBUILT_TIP)
        self.act_export_asbuilt = a(strings.A_EXPORT_ASBUILT, self.asbuilt_export_flow, name="act-export-asbuilt")  # fmt: skip
        self.act_export_asbuilt.setToolTip(strings.A_EXPORT_ASBUILT_TIP)
        # the Review page of one harness (4.3.0; in no role's hidden list, so every menu lists it)
        self.act_go_review = a(strings.GO_REVIEW, lambda: self.review_page_flow(self.current_harness()), name="act-go-review")  # fmt: skip
        self.act_go_review.setToolTip(strings.GO_REVIEW_TIP)
        for k, (name, label) in enumerate(
            zip(
                MAIN_TABS,
                (
                    strings.A_GO_DIAGRAM,
                    strings.A_GO_HARNESS,
                    strings.A_GO_LISTS,
                    strings.A_GO_CHECKS,
                    strings.A_GO_RELEASES,
                    strings.A_GO_DEVICES,
                ),  # fmt: skip
                strict=True,
            ),
            start=1,
        ):
            self.go_actions[name] = a(label, partial(self._go_tab, name), f"Ctrl+{k}", name=f"act-go-{name}")  # fmt: skip
        self.act_go_interfaces = a(
            strings.A_GO_INTERFACES, self.show_interfaces, "Ctrl+Shift+T", name="act-go-interfaces"
        )
        self.act_go_units = a(
            strings.A_GO_UNITS, self.show_units, "Ctrl+Shift+J", name="act-go-units"
        )
        # File > Import: the existing dialog for interfaces, the wizard for the other kinds
        self.import_actions: dict[str, QAction] = {}
        for kind in KINDS:
            if kind.key == "interfaces":
                continue
            self.import_actions[kind.key] = a(
                f"{strings.A_IMPORT_PREFIX} {_lower_first(kind.title)}…",
                partial(self.import_wizard_flow, kind.key),
                name=f"act-import-{kind.key}",
            )
            self.import_actions[kind.key].setToolTip(kind.summary)
        self.act_import.setToolTip(strings.IMP_KIND_INTERFACES_TIP)
        # 5.2.0, design part E: works with no project open, and changes none
        self.act_import_templates = a(
            strings.A_IMPORT_TEMPLATES, self.save_import_templates_flow, name="act-import-templates"
        )
        self.act_import_templates.setToolTip(strings.A_IMPORT_TEMPLATES_TIP)

    # ---- canvas actions: selection, layout, navigation (one block, for the lead to merge) -----------
    def _build_canvas_actions(self) -> None:
        a, v = self._act, self.view
        self.act_select_all = a(
            strings.A_SELECT_ALL, self.ctl.select_all, "Ctrl+A", name="act-select-all", only_in=(v,)
        )
        self.act_duplicate = a(
            strings.A_DUPLICATE, self.duplicate_flow, "Ctrl+D", name="act-duplicate", only_in=(v,)
        )
        self.act_find = a(
            strings.A_FIND, v.search.open_bar, "Ctrl+F", name="act-find", only_in=(v,)
        )
        self.act_zoom_100 = a(strings.A_ZOOM_100, v.zoom_100, "Ctrl+0", name="act-zoom-100")
        self.act_zoom_selection = a(
            strings.A_ZOOM_SELECTION,
            v.zoom_to_selection,
            "Shift+F",
            name="act-zoom-selection",
            only_in=(v,),
        )
        self.act_legend = a(
            strings.A_LEGEND, self._toggle_legend, checkable=True, name="act-legend"
        )
        self.act_legend.setChecked(True)
        self.act_snap = a(strings.A_SNAP, self._toggle_snap, checkable=True, name="act-snap")
        self.act_snap.setChecked(True)
        self.align_actions: dict[str, QAction] = {}
        for mode, label in strings.ALIGN_NAMES.items():
            act = a(label, partial(self.align_flow, mode), name=f"act-align-{mode}")
            self.align_actions[mode] = act
        self.distribute_actions: dict[str, QAction] = {}
        for axis, label in strings.DISTRIBUTE_NAMES.items():
            act = a(label, partial(self.distribute_flow, axis), name=f"act-distribute-{axis}")
            self.distribute_actions[axis] = act
        for act, tip in (
            (self.act_select_all, strings.SELECT_ALL_TIP),
            (self.act_find, strings.FIND_TIP),
            (self.act_fit, strings.FIT_TIP),
            (self.act_zoom_100, strings.ZOOM_100_TIP),
            (self.act_zoom_selection, strings.ZOOM_SELECTION_TIP),
            (self.act_arrange, strings.ARRANGE_TIP),
        ):
            act.setToolTip(tip)
        v.menu_actions = {
            "delete": self.act_delete,
            "duplicate": self.act_duplicate,
            "redundant": self.act_redundant,
            "select_all": self.act_select_all,
            "find": self.act_find,
            "fit": self.act_fit,
            "zoom100": self.act_zoom_100,
            "zoom_selection": self.act_zoom_selection,
            "arrange": self.act_arrange,
            "link_edit": self.act_link_edit,
            "link_harness": self.act_link_harness,
            "link_show_harness": self.act_link_show_harness,
            "link_delete": self.act_link_delete,
            "leave_loose": self.act_leave_loose,
            "plug_loose": self.act_plug_loose,
            "unplug": self.act_unplug,
            "distribute_h": self.distribute_actions["horizontal"],
            "distribute_v": self.distribute_actions["vertical"],
            **{f"align_{m}": act for m, act in self.align_actions.items()},
        }

    def _unit_heights(self) -> dict[str, float]:
        """The heights the units are drawn at now (Guided and Expert differ)."""
        return {uid: it.height() for uid, it in self.view.dscene.unit_items.items()}

    def align_flow(self, mode: str) -> None:
        if self.ctl.read_only:
            self.ctl.refuse_read_only()
            return
        self.ctl.align_selected(mode, self._unit_heights())

    def distribute_flow(self, axis: str) -> None:
        if self.ctl.read_only:
            self.ctl.refuse_read_only()
            return
        self.ctl.distribute_selected(axis, self._unit_heights())

    def duplicate_flow(self) -> None:
        if self.ctl.read_only:
            self.ctl.refuse_read_only()
            return
        made = self.ctl.duplicate_selected()
        if made:
            self.view.focus_unit(made[-1])

    def arrange_flow(self) -> None:
        if self.ctl.read_only:
            self.ctl.refuse_read_only()
            return
        project = self.ctl.project
        if len(project.units) > ARRANGE_IN_WORKER:  # a big diagram takes a second or more
            token = self.ctl.state_token
            worker = ArrangeWorker(edit.clone_with(project, []))
            self._run_worker(worker, strings.ARRANGING, "arrange-progress")
            if worker.ops is None:
                self.toasts.show_message(strings.GEN_FAILED.format(worker.error or ""), None)
                return
            if token != self.ctl.state_token:
                self.toasts.show_message(strings.CHANGES_DURING_JOB, None)
                return
            ops = worker.ops
        else:
            ops = edit.ops_arrange(project)
        if not ops:
            self.toasts.show_message(strings.ARRANGE_NOTHING, None)
            return
        self.ctl.run(strings.ARRANGE_LABEL, ops, message=strings.ARRANGE_DONE)

    def guide_flow(self) -> None:
        """Help > User guide (F1): the bundled guide in a window of the program, beside the editor
        (one window; F1 again brings it to the front). No browser is started (D-250)."""
        path = guide_path()
        if path is None:
            self.toasts.show_message(strings.GUIDE_MISSING, None)
            return
        win = self.guide_window
        if win is None:
            win = GuideWindow(self.theme, self, path=path)
            win.copier = self._copy_link  # a web link in the guide is copied, never opened
            win.destroyed.connect(self._guide_closed)
            self.guide_window = win
        self.run_dialog(win)

    def _guide_closed(self, *_args: object) -> None:
        self.guide_window = None

    def _build_menus_and_toolbar(self) -> None:
        mb = self.menuBar()
        f = mb.addMenu(strings.M_FILE)
        for act in (self.act_new, self.act_new_example, self.act_open, self.act_sample):
            f.addAction(act)
        f.addSeparator()
        for act in (self.act_save, self.act_save_as):
            f.addAction(act)
        self.menu_import = f.addMenu(strings.M_IMPORT)
        self.menu_import.addAction(self.act_import)
        for act in self.import_actions.values():
            self.menu_import.addAction(act)
        self.menu_import.addAction(self.act_import_asbuilt)
        self.menu_import.addSeparator()
        self.menu_import.addAction(self.act_import_templates)
        f.addAction(self.act_export)
        f.addAction(self.act_export_diagram)
        f.addAction(self.act_export_asbuilt)
        f.addSeparator()
        f.addAction(self.act_library)
        f.addAction(self.act_library_folder)
        f.addAction(self.act_project_libraries)
        f.addSeparator()
        f.addAction(self.act_quit)
        e = mb.addMenu(strings.M_EDIT)
        for act in (
            self.act_undo,
            self.act_redo,
            self.act_select_all,
            self.act_duplicate,
            self.act_delete,
            self.act_redundant,
            self.act_find,
        ):
            e.addAction(act)
        e.addSeparator()
        e.addAction(self.act_new_interface)
        e.addAction(self.act_link_connectors)
        e.addAction(self.act_connect_tool)
        align_menu = e.addMenu(strings.A_ALIGN)
        for act in self.align_actions.values():
            align_menu.addAction(act)
        spread_menu = e.addMenu(strings.A_DISTRIBUTE)
        for act in self.distribute_actions.values():
            spread_menu.addAction(act)
        self._role_menus = {"align": align_menu, "distribute": spread_menu}
        e.addAction(self.act_add_zone)
        e.addAction(self.act_new_harness)
        e.addAction(self.act_bulk_wires)
        e.addAction(self.act_wire_colours)
        self.menu_add = e.addMenu(strings.M_ADD_UNIT)
        self.menu_add.addAction(self.act_add_device)
        self.menu_add.addAction(self.act_add_ground)
        self.menu_add.addAction(self.act_add_plug)
        self.menu_add.addSeparator()
        for tid, tpl in edit.TEMPLATES.items():
            act = self._act(tpl.label, partial(self._add_unit, tid), name=f"menu-add-{tid}")
            self.menu_add.addAction(act)
        self.menu_add.setToolTipsVisible(True)
        self._library_menu_actions = []
        self.menu_add.aboutToShow.connect(self._fill_library_menu)
        self.menu_connect = e.addMenu(strings.M_CONNECT_WITH_TYPE)  # the older, interface-first way
        self._role_menus["connect-with-type"] = self.menu_connect
        self.menu_connection = e.addMenu(strings.M_CONNECTION)
        for act in (
            self.act_link_edit,
            self.act_link_rename,
            self.act_link_harness,
            self.act_link_show_harness,
            self.act_link_delete,
        ):
            self.menu_connection.addAction(act)
        self.menu_cable_ends = e.addMenu(strings.M_CABLE_ENDS)
        self.menu_cable_ends.setObjectName("menu-cable-ends")
        self.menu_cable_ends.setToolTipsVisible(True)
        for act in (self.act_leave_loose, self.act_plug_loose, self.act_unplug):
            self.menu_cable_ends.addAction(act)
        self._rebuild_connect_menu()
        self.tool_connect.setMenu(self.menu_connect)
        v = mb.addMenu(strings.M_VIEW)
        v.addAction(self.act_show_panels)  # (the Systems engineer role only)
        v.addSeparator()
        self.menu_role = v.addMenu(strings.M_ROLE)
        self.menu_role.setObjectName("menu-role")
        self.menu_role.addAction(self.act_role_systems)
        self.menu_role.addAction(self.act_role_electrical)
        self.menu_role.addAction(self.act_role_ait)
        v.addSeparator()
        v.addAction(self.act_quick)
        v.addAction(self.act_problem_notices)
        v.addSeparator()
        v.addAction(self.act_guided)
        v.addAction(self.act_expert)
        v.addSeparator()
        theme_menu = v.addMenu(strings.A_THEME)
        for act in self.theme_actions.values():
            theme_menu.addAction(act)
        v.addAction(self.act_minimap)
        v.addAction(self.act_legend)
        v.addAction(self.act_snap)
        v.addAction(self.act_labels)
        v.addAction(self.act_connection_ends)
        v.addAction(self.act_reduce_motion)
        scale_menu = v.addMenu(strings.A_SCALE)
        for act in self.scale_actions.values():
            scale_menu.addAction(act)
        v.addSeparator()
        for act in (
            self.act_zoom_in,
            self.act_zoom_out,
            self.act_fit,
            self.act_zoom_100,
            self.act_zoom_selection,
            self.act_arrange,
        ):
            v.addAction(act)
        v.addSeparator()
        for dock in (self.dock_left, self.dock_right):
            v.addAction(dock.toggleViewAction())
        v.addAction(self.act_problems)
        v.addAction(self.act_reset_layout)
        d = mb.addMenu(strings.M_DESIGN)
        self.menu_design = d
        for act in (self.act_generate, self.act_check, self.act_cancel_check, self.act_export):
            d.addAction(act)
        d.addAction(self.act_check_connections)
        d.addSeparator()
        for act in (
            self.act_review,
            self.act_release,
            self.act_revise,
            self.act_changes,
            self.act_history,
            self.act_delete_harness,
        ):
            d.addAction(act)
        d.addSeparator()
        d.addAction(self.act_values)
        d.addAction(self.act_document)
        d.addAction(self.act_plan_settings)
        g = mb.addMenu(strings.M_GO)
        self.menu_go = g
        g.addAction(self.act_go_next)
        g.addAction(self.act_go_home)
        for act in self.go_actions.values():
            g.addAction(act)
        g.addAction(self.act_go_asbuilt)
        g.addAction(self.act_go_review)
        g.addAction(self.act_go_settings)
        g.addAction(self.act_go_interfaces)
        g.addAction(self.act_go_units)
        g.addSeparator()
        g.addAction(self.act_next_pane)
        g.addAction(self.act_prev_pane)
        h = mb.addMenu(strings.M_HELP)
        for act in (
            self.act_guide,
            self.act_commands,
            self.act_glossary,
            self.act_assumptions,
            self.act_journal,
            self.act_extensions,
            self.act_issues,
            self.act_about,
        ):
            h.addAction(act)
        # a disabled entry says why in its tooltip, so every menu shows the tooltips it was given
        # (an entry with none shows nothing; feature audit of 5.1.0, F10)
        for menu in mb.findChildren(QMenu):
            menu.setToolTipsVisible(True)

        # the top bar: one full-width row above everything (project, state, where you are, edit,
        # mode, search, the three jobs)
        tb = QToolBar(strings.TOOLBAR)
        tb.setObjectName("main-toolbar")
        tb.setMovable(False)
        tb.setFloatable(False)
        tb.addWidget(self.topbar)
        self.addToolBar(Qt.ToolBarArea.TopToolBarArea, tb)
        self.top_toolbar = tb
        self.rail = NavRail(self.theme)
        rail_bar = QToolBar(strings.RAIL_NAME)
        rail_bar.setObjectName("rail-toolbar")
        rail_bar.setMovable(False)
        rail_bar.setFloatable(False)
        rail_bar.addWidget(self.rail)
        self.addToolBar(Qt.ToolBarArea.LeftToolBarArea, rail_bar)
        self.rail_toolbar = rail_bar
        self.rail.select(self._area)
        self.rail.areaSelected.connect(self.set_area)
        self.act_undo.setIcon(icon("undo", self.theme))
        self.act_redo.setIcon(icon("redo", self.theme))
        self.act_redo.setToolTip(tooltip_text(strings.REDO, "Ctrl+Y"))
        for act, name in ((self.act_undo, "undo-button"), (self.act_redo, "redo-button")):
            button = QToolButton()
            button.setObjectName(name)
            button.setDefaultAction(act)
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
            button.setProperty("iconOnly", True)
            button.setFocusPolicy(
                Qt.FocusPolicy.StrongFocus
            )  # reachable with Tab, not only by shortcut
            self.topbar.add_edit(button)
        # the Role button: always visible, shows the role in words, one click lists the three
        # (View > Role and the Settings row stay; this is the same three exclusive actions)
        self.role_btn = QToolButton()
        self.role_btn.setObjectName("role-button")
        self.role_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.role_btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        self.role_btn.setToolTip(strings.ROLE_BUTTON_TIP)
        self.role_btn.setAccessibleName(strings.ROLE_BUTTON_NAME)
        self.role_btn.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.role_btn.setProperty("toggle", True)
        role_menu = QMenu(self.role_btn)
        role_menu.setObjectName("menu-role-button")
        role_menu.setToolTipsVisible(True)
        for act in (self.act_role_systems, self.act_role_electrical, self.act_role_ait):
            role_menu.addAction(act)
        role_menu.addSeparator()
        role_menu.addAction(self.act_quick)  # Quick mode: a view on top of any role
        self.role_btn.setMenu(role_menu)
        self.topbar.add_mode(self.role_btn)
        # the indicator of Quick mode (shown only while it is on; a click leaves it)
        self.quick_btn = QToolButton()
        self.quick_btn.setObjectName("quick-indicator")
        self.quick_btn.setText(strings.QUICK_INDICATOR)
        self.quick_btn.setToolTip(strings.QUICK_INDICATOR_TIP)
        self.quick_btn.setAccessibleName(strings.A_QUICK)
        self.quick_btn.setCheckable(True)
        self.quick_btn.setChecked(True)
        self.quick_btn.setProperty("toggle", True)
        self.quick_btn.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.quick_btn.clicked.connect(lambda _c=False: self.act_quick.trigger())
        self.topbar.add_end(self.quick_btn)
        self._build_workbench_bar()
        self.mode_guided = QToolButton()
        self.mode_guided.setObjectName("mode-guided")
        self.mode_guided.setText(strings.GUIDED)
        self.mode_guided.setCheckable(True)
        self.mode_guided.setProperty("toggle", True)
        self.mode_guided.setChecked(True)
        self.mode_guided.setToolTip(strings.GUIDED_TIP)
        self.mode_expert = QToolButton()
        self.mode_expert.setObjectName("mode-expert")
        self.mode_expert.setText(strings.EXPERT)
        self.mode_expert.setCheckable(True)
        self.mode_expert.setProperty("toggle", True)
        self.mode_expert.setToolTip(strings.EXPERT_TIP)
        self.mode_guided.clicked.connect(lambda: self._pick_mode("guided"))
        self.mode_expert.clicked.connect(lambda: self._pick_mode("expert"))
        self.topbar.add_mode(self.mode_guided)
        self.topbar.add_mode(self.mode_expert)
        # "Show panels": the way back to the project tree and the properties in the
        # Systems engineer role (stage S2); the button shows there only
        self.panels_btn = QToolButton()
        self.panels_btn.setObjectName("panels-button")
        self.panels_btn.setCheckable(True)
        self.panels_btn.clicked.connect(
            lambda _c=False: self.show_panels(self.panels_btn.isChecked())
        )
        icon_button(
            self.panels_btn,
            "panel-open",
            self.theme,
            strings.SHOW_PANELS_TIP,
            text=strings.SHOW_PANELS_BUTTON,
        )
        self.panels_btn.setAccessibleName(strings.SHOW_PANELS_BUTTON)
        self.panels_btn.setProperty("toggle", True)
        self.panels_btn.setVisible(False)
        self.topbar.add_mode(self.panels_btn)
        for dock in (self.dock_left, self.dock_right):
            dock.visibilityChanged.connect(self._on_dock_visibility)
        # the More menu of the diagram tool row (Systems engineer role): every tool the row leaves out
        self.menu_more = QMenu(self.tool_more)
        self.menu_more.setObjectName("menu-more")
        self.menu_more.setToolTipsVisible(True)
        for act in (self.act_redundant, self.act_delete):
            self.menu_more.addAction(act)
        self.menu_more.addSeparator()
        for act in (self.act_zoom_out, self.act_zoom_in, self.act_fit, self.act_arrange):
            self.menu_more.addAction(act)
        self.menu_more.addSeparator()
        self.menu_more_filter = self.menu_more.addMenu(strings.TOOL_MORE_FILTER)
        self.menu_more_filter.setObjectName("menu-more-filter")
        self.menu_more_filter.aboutToShow.connect(self._rebuild_more_filter)
        self.tool_more.setMenu(self.menu_more)
        self.tool_add_device.clicked.connect(lambda _c=False: self.act_add_device.trigger())
        self.act_add_device.changed.connect(
            lambda: self.tool_add_device.setEnabled(self.act_add_device.isEnabled())
        )
        self.arrange_btn = QToolButton()
        self.arrange_btn.setObjectName("arrange-button")
        self.arrange_btn.setDefaultAction(self.act_arrange)
        self.arrange_btn.setText(strings.A_ARRANGE)
        self.arrange_btn.setToolTip(strings.ARRANGE_TIP)
        self.arrange_btn.setAccessibleName(strings.A_ARRANGE)
        self.search_btn = QPushButton(strings.SEARCH_BUTTON)
        self.search_btn.setObjectName("search-button")
        icon_button(
            self.search_btn,
            "search",
            self.theme,
            strings.A_COMMANDS,
            "Ctrl+K",
            text=strings.SEARCH_BUTTON,
        )
        self.search_btn.clicked.connect(self.open_commands)
        self.topbar.add_search(self.search_btn)
        self.filter_combo = QComboBox()
        self.filter_combo.setObjectName("filter-kind")
        self.filter_combo.setAccessibleName(strings.FILTER_LABEL)
        self.filter_combo.setToolTip(strings.FILTER_TIP)
        for label, kind in (
            (strings.FILTER_ALL, None),
            (strings.FILTER_CLASS, "class"),
            (strings.FILTER_CONNECTOR, "connector"),
            (strings.FILTER_BUNDLE, "bundle"),
        ):
            self.filter_combo.addItem(label, kind)
        self.filter_combo.currentIndexChanged.connect(self._filter_kind_changed)
        self.filter_value = QComboBox()
        self.filter_value.setObjectName("filter-value")
        self.filter_value.setAccessibleName(strings.FILTER_VALUE)
        self.filter_value.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        self.filter_value.currentIndexChanged.connect(self._filter_changed)
        self.filter_value.setVisible(False)
        self.filter_value_action = self.filter_value  # (the toolbar action it once had)
        # Arrange and the filters act on the diagram only: they sit at the right end of the Model
        # area's tab bar (a corner widget), which has the room the diagram's tool row has not
        self.filter_combo.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.filter_combo.setMinimumContentsLength(10)
        self.diagram_tools = QWidget()
        self.diagram_tools.setObjectName("diagram-tools")
        row = QHBoxLayout(self.diagram_tools)
        row.setContentsMargins(self.theme.space(4), 0, self.theme.space(8), 0)
        row.setSpacing(self.theme.space(8))
        for w in (self.arrange_btn, self.filter_combo, self.filter_value):
            row.addWidget(w)
        self.main_tabs.setCornerWidget(self.diagram_tools, Qt.Corner.TopRightCorner)
        self._decorate_tooltips()

    def _decorate_tooltips(self) -> None:
        """Every action that has a shortcut says it in its tooltip: "text (shortcut)"."""
        for act, tip in (
            (self.act_generate, strings.GENERATE_TIP),
            (self.act_check, strings.TB_CHECK_TIP),
            (self.act_export, strings.TB_EXPORT_TIP),
            (self.act_reset_layout, strings.A_RESET_LAYOUT_TIP),
            (self.act_values, strings.A_VALUES_TIP),
        ):
            act.setToolTip(tip)
        for act in self.actions():
            key = act.shortcut().toString()
            if key and act.text().strip() and f"({key})" not in act.toolTip():
                act.setToolTip(tooltip_text(act.toolTip(), key))

    def _filter_options(self, kind: str) -> list[tuple[str, str]]:
        """(label, value) pairs for the second filter picker."""
        p = self.ctl.project
        if kind == "class":
            return [(i["label"], key) for key, i in CATEGORIES.items()]
        if kind == "connector":
            used = sorted(
                {
                    e.connector_id
                    for i in p.interfaces.values()
                    for e in i.endpoints
                    if e.connector_id
                }
            )
            return [(f"{c}  ({p.connectors[c].name})" if c in p.connectors else c, c) for c in used]
        return [
            (f"{h.id}  {h.name}", h.id) for h in sorted(p.harnesses.values(), key=lambda x: x.id)
        ]

    def _refresh_filter_values(self) -> None:
        kind = self.filter_combo.currentData()
        keep = self.filter_value.currentData()
        if kind:
            wanted = self._filter_options(kind)
            have = [
                (self.filter_value.itemText(k), self.filter_value.itemData(k))
                for k in range(self.filter_value.count())
            ]
            if wanted == have:
                return  # nothing to rebuild (edits are frequent)
        self.filter_value.blockSignals(True)
        self.filter_value.clear()
        if kind:
            for label, value in self._filter_options(kind):
                self.filter_value.addItem(label, value)
            at = self.filter_value.findData(keep)
            self.filter_value.setCurrentIndex(max(at, 0))
        self.filter_value.blockSignals(False)
        self.filter_value.setVisible(bool(kind) and self.filter_value.count() > 0)

    def _filter_kind_changed(self, _index: int) -> None:
        self._refresh_filter_values()
        self._filter_changed(0)

    def _set_filter(self, kind: str | None, value: str | None) -> None:
        """Show only one signal class, connector or bundle (or all): the same as the two pickers
        of the Model tab, which the Systems engineer role hides."""
        self.filter_combo.setCurrentIndex(max(self.filter_combo.findData(kind), 0))
        if kind and value is not None:
            at = self.filter_value.findData(value)
            if at >= 0:
                self.filter_value.setCurrentIndex(at)

    def _rebuild_more_filter(self) -> None:
        """The "Show only" entries of the More menu, ticked for the filter in force."""
        menu = self.menu_more_filter
        menu.clear()
        kind, value = self.filter_combo.currentData(), self.filter_value.currentData()
        everything = menu.addAction(strings.FILTER_ALL)
        everything.setCheckable(True)
        everything.setChecked(not kind)
        everything.triggered.connect(lambda _c=False: self._set_filter(None, None))
        for title, k in (
            (strings.FILTER_CLASS, "class"),
            (strings.FILTER_CONNECTOR, "connector"),
            (strings.FILTER_BUNDLE, "bundle"),
        ):
            sub = menu.addMenu(title)
            options = self._filter_options(k)
            sub.setEnabled(bool(options))
            for text, v in options:
                act = sub.addAction(text)
                act.setCheckable(True)
                act.setChecked(kind == k and value == v)
                act.triggered.connect(lambda _c=False, k=k, v=v: self._set_filter(k, v))

    def _filter_changed(self, _index: int) -> None:
        kind = self.filter_combo.currentData()
        self.view.dscene.set_filter(kind, self.filter_value.currentData() if kind else None)

    def _sync_connect_menu(self) -> None:
        """Tick the interface type the Connect tool is using (and none while it is off)."""
        c = self.ctl
        for act in self.menu_connect.actions():
            act.setChecked(
                c.tool == "connect"
                and act.objectName().removeprefix("menu-connect-") == c.connect_type
            )

    def _rebuild_connect_menu(self) -> None:
        for old in self.menu_connect.actions():  # `_act` also registered them on the window
            self.removeAction(old)
            old.deleteLater()
        self.menu_connect.clear()
        for tid, t in sorted(self.ctl.project.interface_types.items()):
            act = self._act(
                t.name,
                partial(self._toggle_connect, tid),
                checkable=True,
                name=f"menu-connect-{tid}",
            )
            act.setIcon(category_icon(t.category, self.theme))
            self.menu_connect.addAction(act)
        self._sync_connect_menu()

    # ---- state reactions ---------------------------------------------------------------------
    def _on_message(self, text: str, undoable: bool) -> None:
        undo_that_change = self._undo_of_last_change()  # (for the change it reports only)
        if not undoable:
            if text == strings.GEN_STALE:  # a plan made for an older design: it stays until redone
                self._job_failed(text, retry=self.generate_flow)
                return
            hid = refusal_harness(text)
            if hid is not None:  # a refusal because of a release: it says how to go on
                self.toasts.show_message(
                    text,
                    None,
                    0,
                    action=(strings.BN_START_REVISION, partial(self.change_flow, "revise", hid)),
                )
                return
        else:
            self.toasts.clear_persistent()  # a change went through: old refusals are history
        self.toasts.show_message(text, undo_that_change if undoable else None)

    def _on_state(self) -> None:
        c = self.ctl
        ro = c.read_only
        self.setWindowTitle(f"{c.title} — {strings.APP_TITLE}")
        self.act_undo.setEnabled(c.history.can_undo and not ro)
        self.act_redo.setEnabled(c.history.can_redo and not ro)
        self.act_save.setEnabled(not ro)
        self.act_import.setEnabled(not ro)
        for act in self.import_actions.values():
            act.setEnabled(not ro)
        self.act_new_interface.setEnabled(not ro)
        self.act_add_device.setEnabled(not ro)
        self.act_new_harness.setEnabled(not ro)
        self.act_add_ground.setEnabled(not ro)
        self.act_add_plug.setEnabled(not ro)
        self.act_bulk_wires.setEnabled(not ro)
        self.menu_add.setEnabled(not ro)  # the ways to add a unit and to connect (the Palette's)
        self.menu_connect.setEnabled(not ro)
        self.act_link_connectors.setEnabled(not ro)
        self._on_link_selection()
        self.act_generate.setEnabled(not ro)
        self.act_wire_colours.setEnabled(not ro)
        unsaved = strings.UNSAVED if c.autosaves else strings.UNSAVED_NO_JOURNAL
        self.status_saved.setText(unsaved if c.dirty else strings.ALL_SAVED)
        self._refresh_undo_actions()
        self._update_banner()
        self._update_problems_button()
        self._update_selection_actions()
        self._update_view_actions()
        self._update_lock_banner()
        self._set_cancel_check(c.drc_busy())
        # a newly opened project is read at once; an edit waits for the pause (hashing takes time)
        opened = self._facts_token is None or self._facts_token[0] != c.state_token[0]
        self._show_status(path=True, compute=opened)
        self._hash_timer.start()

    def _refresh_undo_actions(self) -> None:
        """ "Undo Move PDU2" / "Redo Move PDU2": the menu says which step it would run."""
        h = self.ctl.history
        undo_label, redo_label = h.next_undo_label, h.next_redo_label
        self.act_undo.setText(strings.UNDO_LABELLED.format(undo_label) if undo_label else strings.UNDO)  # fmt: skip
        self.act_redo.setText(strings.REDO_LABELLED.format(redo_label) if redo_label else strings.REDO)  # fmt: skip
        blocked = h.undo_blocked  # a disabled Undo must say why
        undo = self.act_undo.text() if h.can_undo else strings.UNDO_NOTHING
        redo = self.act_redo.text() if h.can_redo else strings.REDO_NOTHING
        self.act_undo.setToolTip(blocked or tooltip_text(undo, "Ctrl+Z"))
        self.act_redo.setToolTip(tooltip_text(redo, "Ctrl+Y"))

    def _quit(self) -> None:
        self.close()

    def _save_copy(self) -> None:
        self.save_as_flow()

    def _upgrade_open(self) -> None:
        """*Upgrade it to edit it*: the question of the opening again, for the project open now."""
        if self.ctl.root is not None:
            self.open_project(self.ctl.root, again=True)

    def _save_copy_noop(self) -> None:
        self.save_flow()

    def _update_banner(self) -> None:
        c = self.ctl
        if self._landing:  # nothing of the person's is open: the sample's notice waits
            self.banner.hide()
        elif c.read_only and c.read_only_cause == "older":
            self.banner.show_message(c.read_only_banner, strings.UPGRADE_ASK, self._upgrade_open)
        elif c.read_only:
            self.banner.show_message(c.read_only_banner, strings.SAVE_COPY, self._save_copy)
        elif c.project.recovered:
            self.banner.show_message(
                strings.BANNER_RECOVERED, strings.SHOW_DETAILS, self.issues_flow
            )
        elif c.sample:
            self.banner.show_message(
                strings.BANNER_SAMPLE_QUICK if self.quick_on() else strings.BANNER_SAMPLE,
                strings.SAVE_COPY,
                self._save_copy,
            )
        else:
            self.banner.hide()

    def _update_hash(self) -> None:
        """Read the model hash and the plan and output states now (cached by model state: the
        hashing of a big design takes a moment, so it runs once per state, after a short pause)
        and show them in the top bar, the banner and the status bar."""
        p = self.ctl.project
        self.status_counts.setText(
            strings.STATUS_COUNTS_NOHASH.format(
                strings.units_text(len(p.units)), strings.interfaces_text(len(p.interfaces))
            )
        )
        self._show_status(path=False)

    def _status_facts(self, compute: bool = True) -> tuple[str, str, str]:
        """(short model hash, generation status, outputs state) for the current model state.
        With `compute` False the last reading is returned as it is (an edit must not wait for a
        hash; the pause timer reads it a moment later)."""
        c = self.ctl
        key = (c.state_token, str(c.root), self._outputs_epoch)
        if key == self._facts_key or not compute:
            return self._facts
        started = time.perf_counter()
        try:
            digest = model_hash(c.project)[:8]
        except (
            ValueError,
            HarnessError,
        ):  # text that cannot be encoded: the save says so, the hash is a label
            digest = "--------"
        try:
            generation = c.generation_status()
        except ValueError, HarnessError:
            generation = "none"
        try:
            outputs = c.outputs_state()
        except ValueError, HarnessError, OSError:
            outputs = "none"
        self._facts_key, self._facts = key, (digest, generation, outputs)
        self._facts_token = c.state_token
        self._facts_ms = (time.perf_counter() - started) * 1000
        # a slow design waits longer before the next reading (4x what this one cost, 250 ms to 2 s)
        self._hash_timer.setInterval(int(min(2000, max(250, 4 * self._facts_ms))))
        return self._facts

    def shell_status(self, compute: bool = True) -> ShellStatus:
        """What the top bar, the banner and the status bar show now."""
        c = self.ctl
        digest, generation, outputs = self._status_facts(compute)
        record = c.project.generation
        status = ShellStatus(
            name=c.project.meta.name,
            model_hash=digest,
            dirty=c.dirty,
            read_only=c.read_only,
            generation=generation,
            outputs=outputs,
            running=self.busy,
            checking=c.drc_busy(),
            has_harnesses=bool(c.project.harnesses),
            units=len(c.project.units),
            interfaces=len(c.project.interfaces),
            links=len(c.project.links),
            generated_at=record.input_hash[:8] if record is not None else "",
            revision=self._revision_text(),
        )
        return replace(status, **self._workflow_facts())

    def _workflow_facts(self) -> dict[str, Any]:
        """What the Check and Release steps need: the rule results and the harness statuses."""
        c = self.ctl
        results = c.drc_rule_results() if c.drc_current else []
        summary = by_rule.summary(results) if results else None
        statuses = [h.status for h in c.project.harnesses.values()]
        return {
            "checked": bool(c.drc_current and results),
            "failed": summary.failed if summary else 0,
            "unchecked": (summary.not_checked + summary.pending) if summary else 0,
            "harnesses": len(statuses),
            "hand_made": sum(1 for h in c.project.harnesses.values() if not h.generated),
            "in_review": statuses.count("in_review"),
            "released": statuses.count("released"),
        }

    def _revision_text(self) -> str:
        """The lowest and the highest revision of the project, in the order of
        `versions.version_key` (the letter order: Z before AA)."""
        revs = sort_versions({h.version for h in self.ctl.project.harnesses.values()})
        if not revs:
            return ""
        return revs[0] if len(revs) == 1 else f"{revs[0]}-{revs[-1]}"

    def _show_status(self, *, path: bool, compute: bool = True) -> None:
        """Push the status into the top bar, the banner and the status bar."""
        status = self.shell_status(compute)
        self.topbar.apply(status)
        self._update_next(status)
        self._update_home()
        self.status_hash.setText(status.model_hash)
        self.status_counts.setToolTip(
            " · ".join(
                (
                    f"{strings.STATUS_HASH} {status.model_hash}",
                    self.status_rules.text(),
                    self.status_generated.text(),
                )
            )
        )
        if status.generated_at:
            self.status_generated.setText(strings.STATUS_GENERATED.format(status.generated_at))
            self.status_generated.setToolTip(strings.STATUS_GENERATED_TIP)
        elif status.interfaces == 0 and (
            status.links or (status.harnesses and status.hand_made == status.harnesses)
        ):  # connections and hand-made harnesses are not generated: they are not "not generated"
            self.status_generated.setText(strings.CHIP_BY_HAND)
            self.status_generated.setToolTip(strings.CHIP_BY_HAND_TIP)
        else:
            self.status_generated.setText(strings.STATUS_NOT_GENERATED)
            self.status_generated.setToolTip(strings.STATUS_NOT_GENERATED_TIP)
        if path:
            root = self.ctl.root
            if root is not None:
                self.status_path.set_full_text(str(root))
            else:
                self.status_path.set_full_text(
                    strings.STATUS_PATH_SAMPLE if self.ctl.sample else strings.STATUS_PATH_NONE
                )
        self._update_alerts(status)

    def _fit_status(self) -> None:
        """The status bar gives up its least important parts when the window is narrow, so what is
        left is never cut: the selection first, then the counts and the folder, then the save text
        (the top bar says it too). The job indicator, Problems, Offline, the pending-values link
        and the zoom stay."""
        eff = self.width() / self.theme.scale
        counts = self.role != SYSTEMS  # (the Systems engineer role shows no counts)
        self.status_sel.setVisible(counts and eff >= 1400)
        self.status_counts.setVisible(counts and eff >= 1250)
        self.status_path.setVisible(eff >= 1250)
        self.status_saved.setVisible(eff >= 1100)

    def _update_problems_button(self) -> None:
        # (the notes of the row layout checks and the infos of format 5 are rows of the Problems
        # list too: the two agree)
        n = (
            len(self.ctl.open_findings())
            + len(self.ctl.layout_notes())
            + len(self.ctl.check_notes())
        )
        self.problems_btn.setText(strings.PROBLEMS_BUTTON.format(n))

    # ---- Home: recent projects and the examples -------------------------------------------------
    @staticmethod
    def _examples_folder() -> Path:
        """Where "Try the flatsat example" puts its copy: Documents/Harness Design Studio."""
        docs = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)
        return Path(docs or str(Path.home())) / "Harness Design Studio"

    def open_example_flow(self, name: str) -> None:
        """Open a packaged example as a copy of its own in the examples folder (made the first time,
        opened as it is afterwards, so the person's changes to it stay)."""
        from harness_design_studio.core import templates

        if not self._confirm_discard():
            return
        dest = self.examples_folder() / name
        try:
            if not dest.exists():
                dest.parent.mkdir(parents=True, exist_ok=True)
                templates.create_project(dest, name)
        except (templates.TemplateError, OSError) as exc:
            self._error(str(exc))
            return
        self.open_project(dest)

    def open_recent_flow(self, path: str) -> None:
        if not Path(path).is_dir():
            self.toasts.show_message(strings.HOME_MISSING.format(path), None)
            return
        if self._confirm_discard():
            self.open_project(Path(path))

    def forget_recent(self, path: str) -> None:
        recent.forget(self.settings, path)
        self._update_home()

    def clear_recent_flow(self) -> bool:
        """Home's *Clear list*: asked first, then the list of recent projects is emptied (the names
        and folders kept in the settings). No project folder is touched; the project that is open
        stays open and comes back on the list the next time it is opened or saved."""
        choice = self.ask_choice(
            strings.HOME_CLEAR_TITLE,
            strings.HOME_CLEAR_BODY,
            [strings.HOME_CLEAR_OK, strings.CANCEL],
        )
        if choice != 0:
            return False
        recent.clear(self.settings)
        self._recent_shown = []
        self.home_page.set_recent([], exists=lambda _path: False)
        self.toasts.show_message(strings.HOME_CLEARED, None, 2500)
        return True

    # ---- the landing page: the start of the program -------------------------------------------
    def landing(self) -> bool:
        """True while the window shows the landing page of the program's start."""
        return self._landing

    def show_landing(self) -> None:
        """The start of the program (`app.main`): Home as a landing page. No project of the
        person's is opened (the last one is not opened again): Home shows New project, Open
        project, the examples and the recent projects, and nothing of a project around it (the
        panels, the top bar, the status bar and the sample's notice wait). Behind it is an empty
        project that is not saved yet, for a person who goes to the Model without opening anything:
        never an example. Opening or making a project, a change of role, an edit
        or going to another area ends the landing page and puts all of it back as it was."""
        if self._landing:
            return
        self._landing = True
        self._landing_docks = {
            d: d.isVisibleTo(self) for d in (self.dock_left, self.dock_right, self.dock_problems)
        }
        for dock in self._landing_docks:
            dock.hide()
        self.top_toolbar.hide()
        self.statusBar().hide()
        self.home_page.set_landing(True)
        self._update_banner()
        self._show_area("home")

    def _leave_landing(self) -> None:
        """The landing page ends: the panels, bars and notices come back as they were."""
        if not self._landing:
            return
        self._landing = False
        self.top_toolbar.show()
        self.statusBar().show()
        for dock, shown in self._landing_docks.items():
            dock.setVisible(shown)
        self._landing_docks = {}
        self.home_page.set_landing(False)
        self._update_banner()
        self._sync_panels_action()

    def _remember_current(self) -> None:
        c = self.ctl
        root = c.root
        if root is None:
            return
        statuses = [h.status for h in c.project.harnesses.values()]
        recent.remember(
            self.settings,
            recent.RecentEntry(
                path=str(root),
                name=c.project.meta.name,
                units=len(c.project.units),
                interfaces=len(c.project.interfaces),
                harnesses=len(statuses),
                draft=statuses.count("draft"),
                in_review=statuses.count("in_review"),
                released=statuses.count("released"),
            ),
        )

    def _update_home(self) -> None:
        c = self.ctl
        p = c.project
        root = c.root
        self._remember_current()
        entries = recent.load(self.settings)
        if entries != self._recent_shown:
            self._recent_shown = entries
            self.home_page.set_recent(entries, exists=lambda path: Path(path).is_dir())
        self.home_page.show_project(
            p.meta.name or strings.TB_UNSAVED_PROJECT,
            str(root) if root is not None else "",
            strings.HOME_SUMMARY.format(len(p.units), len(p.interfaces), len(p.harnesses)),
        )
        self._sync_settings_page()

    def _update_alerts(self, status: ShellStatus) -> None:
        """The persistent notice when the plans or the exported files no longer match the design:
        it stays (hidden only by the person, until the design changes again) and carries the
        buttons that fix it."""
        self._update_lock_banner()
        plans = status.generation == "stale"
        files = (status.has_harnesses or status.links > 0) and status.outputs in (
            "stale",
            "modified",
            "unreadable",
        )  # (connections alone are exported too)
        key = (plans, files, status.model_hash)
        if (
            self.ctl.read_only
            or not (plans or files)
            or self._dismissed_alert == key
            or not self.problem_notices_on()
        ):
            self.alerts.clear("stale")
            return
        if plans and files:
            text = strings.BN_BOTH_STALE
        elif plans:
            text = strings.BN_PLANS_STALE
        else:
            text = strings.BN_OUTPUTS_STALE
        details = []
        if status.generated_at:
            details.append(strings.BN_DETAIL_GENERATED.format(status.generated_at))
        elif not (status.harnesses and status.hand_made == status.harnesses):
            # (harnesses made from connections or by hand are never generated: no such line)
            details.append(strings.BN_DETAIL_NOT_GENERATED)
        actions: list[tuple[str, Callable[[], None]]] = []
        if plans:
            actions.append((strings.BN_GENERATE, self.act_generate.trigger))
        if files:
            actions.append((strings.BN_EXPORT, self.act_export.trigger))
            if plans:
                details.append(strings.BN_DETAIL_ORDER)
        self.alerts.show_banner("stale", "warning", text, details=details, actions=actions)

    def _locked_refs(self) -> list[tuple[str, str]]:
        """(harness, revision) of the released harnesses that lock what is in front of you: the
        harness shown in Drawings, the one chosen in Revisions, or the selected unit or link."""
        c = self.ctl
        released = {h.id: h.version for h in c.project.harnesses.values() if h.status == "released"}
        if not released:
            return []
        hid: str | None = None
        if self._area == "drawings" and self.view_installed("harness"):
            selector = getattr(self.harness_target(), "selector", None)
            hid = str(selector.currentData() or "") if selector is not None else None
        elif self._area == "revisions":
            hid = self.releases_panel.current_harness()
        elif self._area in ("model", "checks", "outputs"):
            s = c.selection
            if s is not None and s.kind in ("unit", "interface"):
                return [r for r in c.state_index().of(s.kind, s.id).locks]
            return []
        return [(hid, released[hid])] if hid in released else []

    def _update_lock_banner(self) -> None:
        """Released data is unmistakably locked: a banner over the work area says so and offers
        the way out, a new revision."""
        refs = self._locked_refs()
        if not refs:
            self.alerts.clear("locked")
            return
        text = (
            strings.LOCK_BANNER_ONE.format(*refs[0])
            if len(refs) == 1
            else strings.LOCK_BANNER_MANY.format(len(refs))
        )
        first = refs[0][0]
        actions: list[tuple[str, Callable[[], None]]] = []
        if not self.ctl.read_only:
            actions.append((strings.LOCK_BANNER_ACTION, lambda: self.change_flow("revise", first)))
        self.alerts.show_banner("locked", "info", text, actions=actions, dismissible=False)

    def _show_legal_notice(self) -> None:
        """The notice of the first start (the project status, the disclaimer and the intended use):
        a banner that does not block anything. Closing it is remembered on this computer only."""
        self.alerts.show_banner(
            "legal",
            "info",
            strings.LEGAL_NOTICE_TEXT,
            details=strings.LEGAL_NOTICE_DETAILS,
            actions=[(strings.LEGAL_NOTICE_ABOUT, self.about_flow)],
        )

    def _alert_dismissed(self, key: str) -> None:
        if key == "legal":
            self.settings.setValue("legal/notice_done", True)
        if key == "branching":
            self._remember_branching_notice()
        if key == "stale":
            status = self.shell_status()
            self._dismissed_alert = (
                status.generation == "stale",
                (status.has_harnesses or status.links > 0)
                and status.outputs in ("stale", "modified", "unreadable"),
                status.model_hash,
            )

    def _job_failed(self, message: str, *, retry: Callable[[], None] | None = None) -> None:
        """A generate or export that did not finish: a banner that stays until the next success
        (or until it is dismissed), not a message that fades. The words also go to the log of
        messages (`toasts.messages`) so nothing is told twice on screen."""
        self.toasts.record(message)
        self.alerts.show_banner(
            "job",
            "error",
            message,
            actions=[(strings.BN_RETRY, retry)] if retry is not None else [],
        )

    def _job_succeeded(self) -> None:
        self.alerts.clear("job")

    def _on_changed(self, delta: Delta) -> None:
        if self._landing:  # an edit (a menu or a key on the landing page): show what changed
            self._leave_landing()
        if self.filter_combo.currentData():  # connectors and harnesses come and go (generate, undo)
            before = self.filter_value.currentData()
            self._refresh_filter_values()
            if delta.full or self.filter_value.currentData() != before:
                self._filter_changed(0)
        if set(self.ctl.project.interface_types) != {
            a.objectName().removeprefix("menu-connect-") for a in self.menu_connect.actions()
        }:
            self._rebuild_connect_menu()
        self._update_selection_actions()
        p = self.ctl.project  # the counts follow every edit at once; only the hash waits
        self.status_counts.setText(
            strings.STATUS_COUNTS_NOHASH.format(
                strings.units_text(len(p.units)), strings.interfaces_text(len(p.interfaces))
            )
        )
        self.status_hash.setText("…")
        self.topbar.hash_label.setText("…")
        if self.area_stack.currentWidget() is self.settings_page:
            self._show_segmentation()  # (an undo can change it)
            self._show_plan_settings()

    def _on_selection(self) -> None:
        c = self.ctl
        s = c.selection
        self._update_lock_banner()
        if len(c.selected) > 1:
            self.status_sel.setText(strings.SELECTED_MANY.format(len(c.selected)))
        else:
            self.status_sel.setText(strings.SELECTED.format(s.id) if s else strings.NOTHING_SEL)
        if s is not None and s.kind == "unit":
            self.view.reveal(s.id)
        if s is not None and not self.dock_right.isVisibleTo(self) and not self._told_properties:
            self._told_properties = True
            if self.role == SYSTEMS:
                self.toasts.show_message(
                    strings.PROPERTIES_CLOSED,
                    None,
                    8000,
                    action=(strings.SHOW_PANELS_BUTTON, lambda: self.show_panels(True)),
                )
            else:
                self.toasts.show_message(strings.PROPERTIES_HIDDEN, None)
        self._update_selection_actions()

    def _update_selection_actions(self) -> None:
        c = self.ctl
        s, chosen = c.selection, c.selected
        units = [u for u in c.selected_ids("unit") if u in c.project.units]
        ro = c.read_only
        can_red = bool(
            s
            and len(chosen) == 1
            and s.kind == "unit"
            and s.id in c.project.units
            and c.project.units[s.id].side != "redundant"
            and f"{s.id}-R" not in c.project.units
        )
        self.redundant_btn.setEnabled(can_red and not ro)
        self.act_redundant.setEnabled(can_red and not ro)
        self.delete_btn.setEnabled(bool(s) and not ro)
        self.act_delete.setEnabled(bool(s) and not ro)
        self.act_duplicate.setEnabled(bool(units) and not ro)
        self.act_select_all.setEnabled(bool(c.project.units))
        self.act_arrange.setEnabled(bool(c.project.units))  # nothing to arrange yet
        for act in self.align_actions.values():
            act.setEnabled(len(units) >= 2 and not ro)
        for act in self.distribute_actions.values():
            act.setEnabled(len(units) >= 3 and not ro)
        # a disabled control must say why
        if ro:
            why_red = why_del = why_dup = why_align = why_spread = strings.WHY_READ_ONLY
        else:
            why_del = "" if s else strings.WHY_NO_SELECTION
            why_dup = "" if units else strings.WHY_NEED_UNIT_SELECTED
            why_align = "" if len(units) >= 2 else strings.WHY_NEED_TWO_UNITS
            why_spread = "" if len(units) >= 3 else strings.WHY_NEED_THREE_UNITS
            if len(chosen) > 1 or not (s and s.kind == "unit" and s.id in c.project.units):
                why_red = strings.WHY_SELECT_UNIT
            elif c.project.units[s.id].side == "redundant":
                why_red = strings.WHY_IS_REDUNDANT
            elif f"{s.id}-R" in c.project.units:
                why_red = strings.WHY_HAS_REDUNDANT.format(f"{s.id}-R")
            else:
                why_red = ""
        self.redundant_btn.setToolTip(why_red or strings.REDUNDANT_TIP)
        self.act_redundant.setToolTip(why_red or strings.REDUNDANT_TIP)
        self.act_arrange.setToolTip(
            strings.ARRANGE_TIP if c.project.units else strings.WHY_NOTHING_TO_ARRANGE
        )
        self.delete_btn.setToolTip(why_del or strings.DELETE_TIP)
        self.act_delete.setToolTip(why_del or strings.DELETE_TIP)
        self.act_duplicate.setToolTip(
            why_dup or tooltip_text(strings.DUPLICATE_TIP, self.act_duplicate.shortcut().toString())
        )
        for act in self.align_actions.values():
            act.setToolTip(why_align or act.text())
        for act in self.distribute_actions.values():
            act.setToolTip(why_spread or act.text())

    def _on_cable_hint(self, text: str) -> None:
        """What the status bar says while a cable is in hand on the diagram (nothing: it clears)."""
        if text:
            self.statusBar().showMessage(text)
        else:
            self.statusBar().clearMessage()

    def _on_connect(self) -> None:
        c = self.ctl
        self.tool_select.setChecked(c.tool == "select")
        self.tool_connect.setChecked(c.tool == "connect")
        self._sync_connect_menu()
        hint, warn = c.connect_hint_and_warning()
        self.hint.setText(hint)
        # reserve two lines so a short hint never makes the toolbar jump; a longer one that needs
        # more lines in a narrow window makes the row taller instead of being cut off
        two_lines = self.hint.fontMetrics().lineSpacing() * 2 + 4
        self.hint.setMinimumHeight(two_lines)
        self.hint.setToolTip(hint)
        self.hint.setProperty("error", warn)
        self.hint.style().unpolish(self.hint)
        self.hint.style().polish(self.hint)
        self.view.viewport().update()

    def _pick_mode(self, mode: str) -> None:
        self.ctl.set_mode(mode)
        self._on_mode()  # a click on the active button must not leave both unchecked

    def _on_mode(self) -> None:
        self.mode_guided.setChecked(self.ctl.mode == "guided")
        self.mode_expert.setChecked(self.ctl.mode == "expert")
        self.act_guided.setChecked(self.ctl.mode == "guided")
        self.act_expert.setChecked(self.ctl.mode == "expert")
        self.settings.setValue("ui/mode", self.ctl.mode)
        self._on_connect()

    # ---- editing flows -----------------------------------------------------------------------
    def _add_unit(self, template_id: str) -> None:
        uid = self.ctl.add_unit(template_id)
        if uid:
            self.view.focus_unit(uid)

    def _toggle_connect(self, type_id: str) -> None:
        if type_id not in self.ctl.project.interface_types:  # for example a stale palette entry
            self.toasts.show_message(strings.UNKNOWN_INTERFACE_TYPE.format(type_id), None)
            return
        if self.ctl.tool == "connect" and self.ctl.connect_type == type_id:
            self.ctl.end_connect()
        else:
            self.ctl.begin_connect(type_id)

    def _redundant_selected(self) -> None:
        s = self.ctl.selection
        if s and s.kind == "unit":
            self.ctl.redundant_copy(s.id)

    def delete_flow(self) -> None:
        """Delete what is selected, after saying what else goes with it."""
        c = self.ctl
        chosen = c.selected
        if not chosen:
            return
        if c.read_only:
            c.refuse_read_only()
            return
        project = c.project
        units = [u for u in c.selected_ids("unit") if u in project.units]
        links = [i for i in c.selected_ids("interface") if i in project.interfaces]
        # a unit that cannot be deleted, or a link that cannot: the edit itself says why
        if any(c.delete_impact(u).blocked_by_harnesses for u in units) or any(
            edit.interface_impact(project, i).blocked_by_harnesses for i in links
        ):
            c.delete_selected()
            return
        if len(chosen) == 1 and units:
            impact = c.delete_impact(units[0])
            ifs = ", ".join(f"<b>{i}</b>" for i in impact.interfaces)
            body = strings.DELETE_BODY.format(
                n=len(impact.interfaces),
                s="" if len(impact.interfaces) == 1 else "s",
                ifs=f": {ifs}" if ifs else "",
                c=len(impact.connectors),
            )
            title = strings.DELETE_TITLE.format(units[0])
        elif len(chosen) == 1:
            title, body = self._interface_delete_text(links[0])
        else:
            title, body = self._many_delete_text(units, links)
        dlg = ConfirmDialog(self, title, body, strings.DELETE)
        if self.run_dialog(dlg) != QDialog.DialogCode.Accepted:
            return
        c.delete_selected()

    def _plan_lines(self, interface_ids: list[str]) -> str:
        """For the delete question: the generated harnesses whose wires belong to these links."""
        wires: dict[str, int] = {}
        for iid in interface_ids:
            for hid, n in edit.interface_impact(self.ctl.project, iid).plan_wires.items():
                wires[hid] = wires.get(hid, 0) + n
        return "".join(strings.DELETE_IF_PLAN.format(h=h, n=n) for h, n in sorted(wires.items()))

    def _interface_delete_text(self, iid: str) -> tuple[str, str]:
        impact = edit.interface_impact(self.ctl.project, iid)
        a, b = (impact.ends + ("?", "?"))[:2]
        body = strings.DELETE_IF_BODY.format(
            iid=iid, type=impact.type_name, a=a, b=b, plans=self._plan_lines([iid])
        )
        return strings.DELETE_IF_TITLE.format(iid), body

    def _many_delete_text(self, units: list[str], links: list[str]) -> tuple[str, str]:
        project = self.ctl.project
        gone = {i for u in units for i in self.ctl.delete_impact(u).interfaces}
        every = sorted(gone | set(links))
        items = "".join(
            f"<li><b>{html.escape(u)}</b> (device {html.escape(project.units[u].name)})</li>"
            for u in sorted(units)
        )  # names are free text and the body is rich text: a name must not be read as markup
        for iid in sorted(set(links) - gone):
            impact = edit.interface_impact(project, iid)
            ends = html.escape(" to ".join(impact.ends))
            items += f"<li><b>{html.escape(iid)}</b> ({html.escape(impact.type_name)}, {ends})</li>"
        if gone:
            items += f"<li>{strings.interfaces_text(len(gone))} of the devices: {html.escape(', '.join(sorted(gone)))}</li>"  # fmt: skip
        n = len(self.ctl.selected)
        return strings.DELETE_MANY_TITLE.format(n), strings.DELETE_MANY_BODY.format(
            items=items, plans=self._plan_lines(every)
        )

    # ---- opening the plans from the diagram ---------------------------------------------------------
    def _harness_for(self, kind: str, ident: str) -> tuple[str, str | None] | None:
        """(harness, wire) that show a unit or a link in the plans, or None if none does."""
        project = self.ctl.project
        if kind == "interface":
            for hid in sorted(project.harnesses):
                h = project.harnesses[hid]
                wires = sorted(w.id for w in h.wires if w.interface_id == ident)
                if wires or ident in h.interfaces:
                    return hid, (wires[0] if wires else None)
            return None
        mine = {c.id for c in edit.unit_connectors(project, ident)}
        links = {
            i.id
            for i in project.interfaces.values()
            if any(e.unit_id == ident for e in i.endpoints)
        }
        for hid in sorted(project.harnesses):
            h = project.harnesses[hid]
            box_of = {c.id: c.mates_with for c in h.connectors}
            for w in sorted(h.wires, key=lambda x: x.id):
                ends = (w.from_connector, w.to_connector)
                if w.interface_id in links or any(e in mine or box_of.get(e) in mine for e in ends):
                    return hid, w.id
        return None

    def _open_requested(self, kind: str, ident: str) -> None:
        """Double-click or Enter on a unit or link: show it in the harness plans."""
        if kind == "link":  # a connection of two connectors: its pairs
            self.edit_link_flow(ident)
            return
        if kind == "harness":  # (the end of a cable drawn by hand: Show its harness)
            self._go_to_harness(ident)
            return
        found = self._harness_for(kind, ident)
        if found is None:
            self.toasts.show_message(
                strings.NOT_GENERATED.format(ident),
                None,
                8000,
                action=(strings.GENERATE, self.generate_flow),
            )
            return
        hid, wire = found
        self.show_harness_view()
        view = self.harness_target()
        select_harness = getattr(view, "select_harness", None)
        if select_harness is not None:
            select_harness(hid)
        select_wire = getattr(view, "select_wire", None)
        select_any = getattr(view, "select", None)
        if wire and select_wire is not None:
            select_wire(wire)
        elif wire and select_any is not None:
            select_any("wire", wire)

    def harness_target(self) -> QWidget:
        """The widget that shows harnesses: the Harness view."""
        return self.view_widget("harness")

    def generate_flow(self) -> None:
        if self.ctl.read_only:
            return
        self.job_error = None
        token = self.ctl.state_token
        plan = self.compute_plan()
        if plan is None:
            if self.job_error:
                self._job_failed(
                    strings.GEN_FAILED.format(self.job_error), retry=self.generate_flow
                )
            else:
                self.toasts.show_message(strings.GEN_CANCELLED, None)
            return
        if plan.empty and not self.ctl.plan_problems(plan):
            if self._apply_record_only(plan, token):
                self._job_succeeded()
                self._offer_branching()
            return
        accepted = self.run_dialog(GeneratePreviewDialog(self, plan)) == QDialog.DialogCode.Accepted
        if accepted and self.ctl.apply_generation(plan, token):
            self._job_succeeded()
            if not self._stays_on_the_path():
                self.show_harness_view()
            self._offer_branching()

    # ---- 2.4.0 (D-247): one harness that branches, offered once to a project that keeps pairs ----

    def _branching_key(self) -> str | None:
        """Where the window remembers that this project's notice was answered (QSettings, per
        project folder; never in the project's files). None for a project without a folder."""
        group = self._layout_group()
        return None if group is None else f"{group}/branching_notice_done"

    def branching_notice_done(self) -> bool:
        key = self._branching_key()
        return key is None or bool(self.settings.value(key, False, type=bool))

    def _offer_branching(self) -> None:
        """After Generate: a project in `per_connector_pair` whose device connector has the plugs
        of several harnesses of Generate gets, once, the notice that a new project makes one
        harness that branches there, with the button *Make one harness that branches*. Closing
        it or pressing the button is remembered for the project (QSettings), so it is not shown
        again; nothing is switched without the person's choice."""
        if self.ctl.read_only or self.branching_notice_done():
            return
        offer = branching.branch_offer(self.ctl.project)
        if offer is None:
            return
        self.alerts.show_banner(
            "branching",
            "info",
            strings.BRANCH_NOTICE.format(
                boxes=segmentation.words(list(offer.boxes)),
                has="has" if len(offer.boxes) == 1 else "have",
                harnesses=segmentation.words(list(offer.harness_ids)),
            ),
            details=[strings.BRANCH_NOTICE_DETAIL],
            actions=[(strings.BRANCH_NOTICE_ACTION, self.make_branching_flow)],
        )

    def _remember_branching_notice(self) -> None:
        key = self._branching_key()
        if key is not None:
            self.settings.setValue(key, True)

    def make_branching_flow(self) -> None:
        """The button of the notice: `segmentation.mode` = `per_connector_group` through the path
        of Settings > Project (`set_segmentation`, one undo step), then the offer to Generate
        again."""
        self._remember_branching_notice()
        self.set_segmentation(segmentation.GROUP_MODE)
        if segmentation.mode_of(self.ctl.project) != segmentation.GROUP_MODE:
            self.alerts.clear("branching")  # (refused: the message says why)
            return
        self.alerts.show_banner(
            "branching",
            "info",
            strings.BRANCH_NOTICE_DONE,
            actions=[(strings.BRANCH_NOTICE_GENERATE, self._generate_again)],
        )

    def _generate_again(self) -> None:
        self.alerts.clear("branching")
        self.generate_flow()

    def _apply_record_only(self, plan: GenerationPlan, token: tuple[int, int]) -> bool:
        """A plan that changes no harness. When the design did change since the last generation
        (a unit was renamed) only the record of what the plans were made from is out of date; it
        is brought up to date so the status says "up to date" and the notice goes away (the
        command line writes the record the same way)."""
        if plan.ops and plan.record != self.ctl.project.generation:
            if token != self.ctl.state_token:
                self.ctl.message.emit(strings.GEN_STALE, False)
                return False
            return self.ctl.run(
                strings.STEP_GENERATE, plan.ops, message=strings.GEN_UP_TO_DATE, undo=False
            )
        return self.ctl.apply_generation(plan, token)

    def show_harness_view(self) -> None:
        """Show the harnesses: the Harness tab."""
        self.main_tabs.show_slot("harness")

    def _compute_plan(self) -> GenerationPlan | None:
        """Plan in a worker thread behind a cancellable progress dialog; None if cancelled."""
        worker = PlanWorker(edit.clone_with(self.ctl.project, []))
        self._run_worker(worker, strings.GEN_RUNNING, "generate-progress")
        self.job_error = worker.error
        return worker.plan

    def _run_worker(
        self, worker: PlanWorker | OutputsWorker | ArrangeWorker, label: str, name: str
    ) -> None:
        self._active_worker = worker
        self._set_busy(
            "generate" if isinstance(worker, PlanWorker)
            else "export" if isinstance(worker, OutputsWorker) else "arrange"
        )  # fmt: skip
        try:
            self._run_worker_loop(worker, label, name)
        finally:
            self._active_worker = None
            self._set_busy(None)

    def _set_busy(self, kind: str | None) -> None:
        """A job runs (or has just ended): the chip says so and the buttons wait."""
        self.busy = kind
        self.topbar.update_status(running=kind)
        self._update_jobs()

    def _update_jobs(self) -> None:
        """The status bar's job indicator: the running job (generate, export, arrange or the rule
        check) with Cancel, or the last result."""
        if self.busy:
            text = {
                "generate": strings.JOB_GENERATING,
                "export": strings.JOB_EXPORTING,
                "arrange": strings.JOB_ARRANGING,
            }.get(self.busy, self.busy)
            worker = self._active_worker
            self.jobs.start(text, cancel=worker.cancel if worker is not None else None)
        elif self.ctl.drc_busy() and (self._check_asked or not self.quick_on()):
            # (Quick mode: the automatic check runs in the background without a word; a check the
            # person asked for still shows its progress)
            self.jobs.start(strings.JOB_CHECKING, cancel=self.ctl.cancel_check)
        else:
            self.jobs.finish()

    def _run_worker_loop(
        self, worker: PlanWorker | OutputsWorker | ArrangeWorker, label: str, name: str
    ) -> None:
        progress = QProgressDialog(label, strings.CANCEL, 0, 100, self)
        progress.setObjectName(name)
        # not modal for the window system (GNOME would glue it to the window): the guard keeps the
        # clicks and keys away from the window while the job runs, as the modality did
        progress.setWindowModality(Qt.WindowModality.NonModal)
        progress.setMinimumDuration(400)  # quick runs never flash a dialog
        guard = InputGuard(progress)
        loop = QEventLoop(self)

        def on_progress(fraction: float, text: str) -> None:
            try:
                progress.setValue(int(fraction * 100))
                progress.setLabelText(text)
            except RuntimeError:  # a late progress message after the dialog is gone
                return

        worker.progressed.connect(on_progress)
        progress.canceled.connect(worker.cancel)
        worker.finished.connect(loop.quit)
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(guard)
        try:
            worker.start()
            loop.exec()
            worker.wait()
        finally:
            if app is not None:
                app.removeEventFilter(guard)
        with contextlib.suppress(RuntimeError, TypeError):
            worker.progressed.disconnect(on_progress)  # no late messages into a closed dialog
        progress.reset()
        progress.deleteLater()

    def _user_name(self) -> str:
        """The name to put in the dialog: the one the person typed last time, else empty, so the
        person types one. No name is taken from Git or from the computer (decision D-222)."""
        return str(self.settings.value("ui/user", "") or "")

    def change_flow(self, action: str, hid: str) -> None:
        """Review, release, new revision, changes and change log for one harness."""
        project, today = self.ctl.project, self.ctl.today()
        folder = self.ctl.outputs_folder()
        if action == "history":
            rows = changelog_rows(project, hid)
            self.run_dialog(HistoryDialog(self, strings.HISTORY_TITLE.format(hid), rows))
            return
        if action == "changes":
            self._changes_flow(hid)
            return
        if action == "delete":
            self._delete_harness_flow(hid)
            return
        if hid not in project.harnesses:
            self.toasts.show_message(strings.NO_HARNESSES_FOR_ACTION, None)
            return
        again = action == "revise" and kind_again(project, hid)  # the kind chosen again (Q22)
        if action == "review":
            dlg = ChangeDialog(
                self,
                strings.REVIEW_TITLE.format(hid),
                by=self._user_name(),
                blockers=[],
                ask_comment=False,
                ok_text=strings.REVIEW_CONFIRM,
                rule_note=strings.ROLES_REVIEW_NOTE if distinct_roles_on(project) else "",
                note=pinout_note(project, hid),
            )
        elif action == "release":
            ticked = self.review_ticked(hid)  # the ticks of the Review page (4.3.0)
            # the dialog asks for the reason itself, so a stand-in keeps that blocker out of the list
            blockers = release_blockers(
                project, hid, by="x", comment="x" * 10, when=today, outputs_folder=folder,
                accept_placeholders="x" * 10, accept_unapproved_parts="x" * 10,
                accept_loose_ends="x" * 10, accept_asbuilt="x" * 10,
                check_roles=False,  # the names are asked for in the dialog, which checks them
                ticked=ticked,
            )  # fmt: skip
            listed = bool(review.points(project))
            harness = project.harnesses[hid]
            dlg = ChangeDialog.for_release(
                self,
                project,
                hid,
                strings.RELEASE_TITLE.format(hid),
                by=self._user_name(),
                blockers=[plain_blocker(b.message) for b in blockers],
                placeholders=project.placeholder_configs(),
                unapproved_parts=unapproved_parts(project, project.harnesses[hid]),
                loose_ends=loose_ends_of(project.harnesses[hid]),
                asbuilt=self._asbuilt_gate_text(hid),
                roles_check=(
                    (
                        lambda by, checker: [
                            b.message for b in role_blockers(project, harness, by or None, checker)
                        ]
                    )  # fmt: skip
                    if distinct_roles_on(project)
                    else None
                ),
                note=pinout_note(project, hid),
                review_note=(lambda by: review_note(project, by, ticked)) if listed else None,
                open_review=(lambda: self.review_page_flow(hid)) if listed else None,
            )
        elif again:
            base = last_baseline(project, hid)
            dlg = ChangeDialog.for_kind_again(
                self,
                hid,
                version=project.harnesses[hid].version,
                released=base.version if base is not None else "",
                by=self._user_name(),
            )
        else:
            dlg = ChangeDialog.for_revise(
                self, project, hid, strings.NEW_REV_TITLE.format(hid), by=self._user_name()
            )
        if self.run_dialog(dlg) != QDialog.DialogCode.Accepted:
            return
        by, checker, comment = dlg.values()
        self.settings.setValue("ui/user", by)
        if action == "review":
            plan = plan_submit_review(project, hid, by=by, when=today)
            msg = strings.REVIEW_SUBMITTED.format(hid)
        elif action == "release":
            plan = plan_release(
                project,
                hid,
                by=by,
                checker=checker or None,
                comment=comment,
                when=today,
                outputs_folder=folder,
                accept_placeholders=dlg.accepted_placeholders(),
                accept_unapproved_parts=dlg.accepted_unapproved_parts(),
                accept_loose_ends=dlg.accepted_loose_ends(),
                accept_asbuilt=dlg.accepted_asbuilt(),
                ticked=ticked,
            )
            msg = strings.RELEASE_DONE.format(hid)
        else:
            plan = plan_new_version(
                project, hid, kind=dlg.kind() or "", by=by, comment=comment, when=today
            )
            new = next(
                (
                    op.obj.version
                    for op in plan.ops
                    if isinstance(op, Put) and isinstance(op.obj, Harness)
                ),
                "",
            )
            msg = (
                strings.NV_AGAIN_DONE.format(hid, new)
                if again
                else strings.NEW_REV_STARTED.format(hid)
            )
        self.ctl.apply_change(plan, msg)

    def _asbuilt_gate_text(self, hid: str) -> str:
        """What stops the release of `hid` under the gate on as-built records, in words for the
        Release window ('' when the project does not set `release_requires_asbuilt` or the records
        are complete and within their tolerances)."""
        project = self.ctl.project
        if not asbuilt_gate_on(project):
            return ""
        state = asbuilt_open(project, hid)
        parts: list[str] = []
        if not state.started:
            parts.append(strings.ASBUILT_GATE_NONE.format(hid))
        elif state.incomplete:
            parts.append(
                strings.ASBUILT_GATE_MISSING.format(
                    hid, state.missing, state.stale, state.first_open
                )
            )
        if state.lengths_out:
            parts.append(
                strings.ASBUILT_GATE_OUT.format(len(state.lengths_out), hid, state.lengths_out[0])
            )
        return strings.ASBUILT_GATE_AND.join(parts)

    # ---- change control on "the" harness (menu, shortcut, Ctrl+K) ----------------------------------
    def current_harness(self) -> str | None:
        """The harness the person is looking at: the Review page's, the Harness view's, the
        Releases tab's, or the tree's; None when none is chosen."""
        project = self.ctl.project
        candidates: list[object] = []
        if self._area == "review":  # (the top bar's Release on the Review page: its harness)
            candidates.append(self.review_page.harness_id())
        if self.view_installed("harness"):
            view = self.view_widget("harness")
            candidates.append(
                getattr(view, "harness_id", getattr(view, "current_harness", lambda: None))()
            )
        if self.main_tabs.currentWidget() is self.releases_panel:
            candidates.append(self.releases_panel.current_harness())
        tree_row = self.project_tree.current()
        if tree_row is not None and tree_row[0] == "harness":
            candidates.append(tree_row[1])
        candidates.append(self.releases_panel.current_harness())
        for c in candidates:
            if isinstance(c, str) and c in project.harnesses:
                return c
        return None

    def change_target(self, action: str) -> None:
        """Review, release or revise "the" harness: the one in view, else the only one that the
        step applies to; with several, the Releases tab opens so one can be chosen."""
        project = self.ctl.project
        if not project.harnesses:
            self.toasts.show_message(strings.NO_HARNESSES_FOR_ACTION, None)
            return
        allowed = {
            "review": ("draft",),
            "release": ("draft", "in_review"),
            "revise": ("released",),
        }[action]
        fit = sorted(
            h
            for h, x in project.harnesses.items()
            if x.status in allowed or (action == "revise" and kind_again(project, h))
        )
        chosen = self.current_harness()
        if chosen is None or chosen not in fit:
            chosen = fit[0] if len(fit) == 1 else None
        if chosen is None:
            self.go_to("releases")
            self.toasts.show_message(strings.NO_HARNESS_FOR_ACTION, None)
            return
        self.change_flow(action, chosen)

    def harness_step(self, action: str) -> None:
        """Changes, change log or delete for "the" harness (menu, tree, Ctrl+K): the one in view,
        else the only one there is; with several, the Releases tab opens so one can be chosen."""
        project = self.ctl.project
        if not project.harnesses:
            self.toasts.show_message(strings.NO_HARNESSES_FOR_ACTION, None)
            return
        chosen = self.current_harness()
        if chosen is None and len(project.harnesses) == 1:
            chosen = next(iter(project.harnesses))
        if chosen is None:
            self.go_to("releases")
            self.toasts.show_message(strings.NO_HARNESS_FOR_ACTION, None)
            return
        if action == "delete" and self.ctl.read_only:
            self.ctl.refuse_read_only()
            return
        self.change_flow(action, chosen)

    def values_flow(self) -> None:
        """Open the engineering values (the window of the Checks tab)."""
        self.checks_panel.open_config()

    def set_segmentation(self, mode: str) -> None:
        """Settings > Project: how Generate groups interfaces into harnesses
        (`segmentation.mode`, one undo step; `configcheck.plan_set_choice` says why not)."""
        plan = configcheck.plan_set_choice(self.ctl.project, "segmentation", "mode", mode)
        if not plan.ok:
            self.ctl.message.emit(plan.error or "", False)
        elif plan.ops:
            words = mode.replace("_", " ")
            self.ctl.run(
                strings.STEP_SET_SEGMENTATION.format(words),
                plan.ops,
                message=strings.SEGMENTATION_SET.format(words),
            )
        self._show_segmentation()

    def _show_segmentation(self) -> None:
        p = self.ctl.project
        cfg = p.config.get("segmentation")
        raw = cfg.values.get("mode") if cfg is not None else None
        mode = raw if isinstance(raw, str) and raw else segmentation.MODES[0]
        why = (
            strings.WHY_READ_ONLY
            if self.ctl.read_only
            else field_lock_reason(p, "config", "segmentation", "mode") or ""
        )
        self.settings_page.show_segmentation(mode, why)
        self._show_label_format()
        self._show_length_reference()
        self._show_checklist()
        self._show_far_device_names()
        self._show_signal_map()
        self._show_all_settings()

    # ---- Settings > All settings (5.2.0, pull request 3; design section 4.3) ----------------
    def _show_all_settings(self) -> None:
        self.settings_page.show_all_settings(
            all_settings.setting_states(self.ctl.project, read_only=self.ctl.read_only)
        )
        self.settings_page.parts_library.show_library(
            self.ctl.project, strings.WHY_READ_ONLY if self.ctl.read_only else ""
        )

    def set_library_info(self, name: str, version: str, source: str, date: str) -> str | None:
        """Settings > Project, *Parts library*: the name, version, source and date of the library
        (`library_import.library_ops`, what `library DIR --library-name ...` sets; one undo step).
        An empty source or date is left as it is; the words of the check when it refuses."""
        from harness_design_studio.core.imports import ImportError_

        if self.ctl.read_only:
            return strings.WHY_READ_ONLY
        try:
            ops = library_import.library_ops(
                self.ctl.project,
                name=name or None,
                version=version or None,
                source=source or None,
                date=date or None,
            )
        except ImportError_ as exc:
            return str(exc)
        if ops:
            self.ctl.run(strings.STEP_SET_LIBRARY_INFO, ops, message=strings.LIBRARY_INFO_SET)
        self._show_segmentation()
        return None

    def set_setting(self, file: str, key: str, value: object) -> str | None:
        """A row of *All settings*: set one setting through `configcheck.plan_set_value`, one undo
        step *Set FILE.KEY*; the planner's words when it refuses (shown under the field)."""
        if self.ctl.read_only:
            return strings.WHY_READ_ONLY
        plan = configcheck.plan_set_value(self.ctl.project, file, key, value)
        if not plan.ok:
            return plan.error or ""
        if plan.ops:
            name = f"{file}.{key}"
            self.ctl.run(
                strings.STEP_SET_SETTING.format(name),
                plan.ops,
                message=(strings.SETTING_RESET if value is None else strings.SETTING_SET).format(
                    name
                ),
            )
        self._show_segmentation()
        return None

    def open_setting_place(self, place: str, file: str, key: str) -> None:
        """The link of a row whose setting has a place of its own: open that place at the value."""
        if place == "values":
            self.checks_panel.open_config(file, key)
        elif place == "wire_colours":
            self.wire_colours_flow()
        else:  # "project" or "harness_plan": a section of this page
            self.settings_page.show_section(place)

    def all_settings_flow(self) -> None:
        """Open *Settings > All settings* (the button *Change settings…* of the Assumptions window)."""
        self.set_area("settings")
        self.settings_page.show_section("all")
        self._show_segmentation()

    def segmentation_flow(self) -> None:
        """Open Settings at the choice of how interfaces are grouped into harnesses (the fix
        *Use per_connector_group* of a device connector with plugs of several harnesses)."""
        self.set_area("settings")
        self.settings_page.show_section("project")
        self._show_segmentation()
        self.settings_page.segmentation_combo.setFocus()

    # ---- the harness plans: Settings > Document and > Harness plan (3.0.0, D-242, section 10) ----
    def _plan_why_not(self) -> str:
        return strings.WHY_READ_ONLY if self.ctl.read_only else ""

    def _settings_ask_text(self, title: str, label: str, text: str) -> str | None:
        return self.ask_text(title, label, text)

    def _clipboard_text(self) -> str:
        return QApplication.clipboard().text()

    def _run_plan_ops(self, label: str, build: Callable[[], list[Op]], message: str) -> bool:
        """Build the ops of a change of the plans' data and run them as one undo step; a refusal
        is said like every refused edit, and the sections show the project again either way."""
        try:
            ops = build()
        except HarnessError as exc:  # (an EditError is one)
            self.ctl.message.emit(str(exc), False)
            self._show_plan_settings()
            return False
        ok = self.ctl.run(label, ops, message=message) if ops else True
        self._show_plan_settings()
        return ok

    def set_document_fields(self, fields: dict[str, str]) -> bool:
        """Settings > Document: the system code, title or company of every plan."""
        return self._run_plan_ops(
            strings.STEP_SET_DOCUMENT,
            partial(document.plan_document_edit, self.ctl.project, fields=fields),
            strings.DOCUMENT_SET,
        )

    def set_document_contact(self, lines: list[tuple[str, str]]) -> bool:
        """Settings > Document: every contact line, in order (one undo step)."""
        return self._run_plan_ops(
            strings.STEP_SET_DOCUMENT,
            partial(document.plan_document_edit, self.ctl.project, contact=lines),
            strings.DOCUMENT_SET,
        )

    def _copy_link(self, link: str) -> None:
        """A web link of a part or of a pinout's source, copied to the clipboard and said in the
        status bar: the editor opens no browser (the owner's decision of 2026-11-18)."""
        weblinks.system_clipboard(link)
        self.statusBar().showMessage(strings.LINK_COPIED.format(link), 5000)

    def set_plan_settings(self, **changes: Any) -> bool:
        """Settings > Harness plan: the colour rule, the codes or the note lines."""
        return self._run_plan_ops(
            strings.STEP_SET_PLAN_SETTINGS,
            partial(plan_config.plan_settings_edit, self.ctl.project, **changes),
            strings.PLAN_SETTINGS_SET,
        )

    def example_code_flow(self) -> bool:
        """*Use the example colour code…*: ask for the connector parts, then add the code of the
        users' template, marked as an example, and colour the ends by pin number (section 6)."""
        if self.ctl.read_only:
            return False
        p = self.ctl.project
        parts = [
            (x.id, x.description or "")
            for x in sorted(p.parts.values(), key=lambda x: x.id)
            if x.category == "connector"
        ]
        dlg = ExampleCodeDialog(self, parts)
        accepted = self.run_dialog(dlg) == QDialog.DialogCode.Accepted
        chosen = dlg.chosen()
        dlg.deleteLater()
        if not accepted or not chosen:
            return False
        return self._run_plan_ops(
            strings.STEP_USE_EXAMPLE_CODE,
            partial(plan_config.plan_example_code, p, chosen),
            strings.PLAN_EXAMPLE_DONE,
        )

    def plan_note_rows(self) -> list[tuple[str, str]]:
        """The notes of `check` on the plans (`validation.plan_notes`), worded for the screen."""
        out: list[tuple[str, str]] = []
        for issue in plan_notes(self.ctl.project):
            if issue.code == "plan_document_unknown":
                text = strings.DOC_UNKNOWN_PLAN.format(issue.object_id or "")
            elif issue.code == "plan_colour_example":
                name = (issue.object_id or "").removeprefix("harness_plan.colour_codes.")
                text = strings.PLAN_EXAMPLE_NOTE.format(name)
            else:
                text = issue.message
            out.append((issue.severity, text))
        return out

    def _show_plan_settings(self) -> None:
        p = self.ctl.project
        why = self._plan_why_not()
        doc = document.document_of(p)
        self.settings_page.document.show_document(
            {k: getattr(doc, k) for k in document.DOCUMENT_FIELDS},
            document.shown_when_empty(p),
            [(c.label, c.value) for c in doc.contact],
            document.unknown_plan_keys(p),
            why,
        )
        self.settings_page.harness_plan.show_plan(
            plan_config.plan_values(p), self.plan_note_rows(), why
        )

    def document_flow(self) -> None:
        """Design > Document data of the plans…: Settings at the Cover of every plan."""
        self.set_area("settings")
        self.settings_page.show_section("document")
        self._show_plan_settings()
        self.settings_page.document.edits["system"].setFocus()

    def harness_plan_flow(self) -> None:
        """Design > Harness plan settings…: Settings at the colour rule, codes and notes."""
        self.set_area("settings")
        self.settings_page.show_section("harness_plan")
        self._show_plan_settings()
        self.settings_page.harness_plan.rule_combo.setFocus()

    def check_flow(self) -> None:
        """Run the design rule check now; a toast says how it went when it has finished."""
        self._check_asked = True
        self.ctl.check_now()

    def _set_cancel_check(self, busy: bool) -> None:
        """*Cancel the running check* is on only while a check runs; off, its tooltip says why."""
        self.act_cancel_check.setEnabled(busy)
        self.act_cancel_check.setToolTip(
            strings.A_CANCEL_CHECK_TIP if busy else strings.WHY_NO_CHECK_RUNNING
        )

    def _on_check_state(self) -> None:
        busy = self.ctl.drc_busy()
        self.topbar.update_status(checking=busy)
        self._set_cancel_check(busy)
        if not busy and self.ctl.drc_current:
            self._last_check = strings.JOB_LAST_CHECK.format(time.strftime("%H:%M"))
            self.jobs.finish(self._last_check)
        self._update_jobs()
        self._update_problems_button()
        self._update_next(self.shell_status(compute=False))  # the Check step may be done now
        if self._check_asked and not busy and self.ctl.drc_current:
            self._check_asked = False
            results = self.ctl.drc_rule_results()
            summary = by_rule.summary(results)
            text = (
                strings.CHECK_FINISHED if summary.failed else strings.CHECK_FINISHED_CLEAN
            ).format(  # fmt: skip
                failed=summary.failed, unchecked=summary.not_checked + summary.pending
            )
            self.toasts.show_message(
                text, None, 8000, action=(strings.CHECK_SHOW, partial(self._go_tab, "checks"))
            )

    def show_unchecked(self, key: str = "unchecked") -> None:
        """The status-bar link: the Checks tab, filtered to the rules that could not be checked."""
        self.go_to("checks")
        self.checks_panel.set_result_filter(key)

    # ---- the main tabs ---------------------------------------------------------------------------
    def go_to(self, name: str) -> bool:
        """Show a main view: diagram, harness, lists, checks or releases (False and a note when
        the view is not installed)."""
        if self.main_tabs.is_installed(name):
            self._show_area(areas.area_of_tab(name), tab=name)
            return self.main_tabs.show_slot(name)
        title = {"lists": strings.TAB_LISTS}.get(name, name)
        self.toasts.show_message(strings.VIEW_NOT_INSTALLED.format(title), None)
        return False

    # ---- the role and the next step -------------------------------------------------------------------
    def _restore_role(self) -> None:
        """The role of this settings file. A stored role stands. Without one: a file that has values
        is an existing user (the choice of 1.7.0 carries over, anybody else is an Electrical / AIT
        engineer) and gets its role silently; a file with nothing stored gets the role the hook
        `roles.FIRST_RUN_ROLE` names, and with no hook Home asks once, on the page itself
        (`choose_role_flow`), and the window is an Electrical / AIT engineer until the person
        answers (or picks a role in View > Role, which answers it too)."""
        stored = clean_role(self.settings.value("ui/role", ""), "")
        if stored:
            self._apply_role(stored)
            return
        value = default_role(not self._settings_were_empty, self.settings.value("ui/workspace"))
        if value is None:
            self._role_to_ask = self._first_start and not self.quick_on()  # (no question in Quick)
            self.home_page.show_role_question(self._role_to_ask)
            self._apply_role(ELECTRICAL)  # (not stored: the answer is)
            return
        self.settings.setValue("ui/role", value)
        self._apply_role(value)

    def _apply_role(self, value: str) -> None:
        """What the role decides at once: the checked actions, the rail, the tool row of the
        diagram, the status bar and the way back to the panels (the panels, minimap and legend
        come from the layout memory, `_load_role_layout`)."""
        self.role = value
        systems = value == SYSTEMS
        self.act_role_systems.setChecked(systems)
        self.act_role_electrical.setChecked(value == ELECTRICAL)
        self.act_role_ait.setChecked(value == AIT)
        self.next_page.set_role(value)
        self.role_btn.setText(strings.ROLE_BUTTON.format(self._role_name(value)))
        for w in (self.redundant_btn, self.delete_btn, self.zoom_out_btn, self.zoom_in_btn):
            w.setVisible(not systems)
        self.fit_btn.setVisible(not systems)
        self.tool_add_device.setVisible(systems)
        self.tool_more.setVisible(systems)
        self.zoom_level.setVisible(not systems)
        self.act_show_panels.setVisible(systems)
        self.act_show_panels.setEnabled(systems)
        self.panels_btn.setVisible(systems)
        self._sync_panels_action()
        self._hide_menu_entries(value)
        self._update_crumbs()  # (Arrange and the filters of the Model tab)
        self._load_problem_notices()  # (each role has its own default and its own key)
        self._apply_quick()  # (the rail and the top bar: Quick mode is a view on top of the role)
        self._fit_status()

    @staticmethod
    def _role_name(value: str) -> str:
        """The role in words, as the menu and the first-start window say it."""
        return {
            SYSTEMS: strings.ROLE_SYSTEMS,
            ELECTRICAL: strings.ROLE_ELECTRICAL,
            AIT: strings.ROLE_AIT,
        }.get(value, strings.ROLE_ELECTRICAL)

    def _hide_menu_entries(self, role: str) -> None:
        """The Systems engineer role does not list the engineering entries of the menus
        (`areas.SYSTEMS_HIDDEN_ACTIONS`). They are taken out of the menus, not disabled or made
        invisible (Qt switches the shortcut of an invisible action off): the actions stay on the
        window, so the command palette (Ctrl+K) still lists and runs each one and the shortcuts
        work. The other role puts them back where they were."""
        for menu, act, before in reversed(self._role_removed):
            if before is None:
                menu.addAction(act)
            else:
                menu.insertAction(before, act)
        self._role_removed = []
        hidden = set(areas.hidden_actions_in(role))
        if not hidden:
            return
        submenus = [m.menuAction() for n, m in self._role_menus.items() if f"menu:{n}" in hidden]
        menus: list[QMenu] = []
        for top in self.menuBar().actions():
            m = top.menu()
            if isinstance(m, QMenu):
                menus.append(m)
        for menu in menus:  # (the submenus are found while the list grows)
            for a in menu.actions():
                sub = a.menu()
                if isinstance(sub, QMenu) and sub not in menus:
                    menus.append(sub)
        for menu in menus:
            entries = menu.actions()
            for k, act in enumerate(entries):
                if act.objectName() in hidden or act in submenus:
                    before = entries[k + 1] if k + 1 < len(entries) else None
                    self._role_removed.append((menu, act, before))
        for menu, act, _before in self._role_removed:
            menu.removeAction(act)

    def set_role(self, value: str, *, save_left: bool = True) -> None:
        """View > Role: store and apply the choice, and with it that role's own layout (panels,
        minimap, legend), at once. The layout of the role that is left is saved first, under its
        own keys (`save_left` False: nothing was set up yet, as at the first start). The open page
        stays; the next project that is opened shows the first page of the role."""
        value = clean_role(value, self.role)
        if self._role_to_ask:  # any choice of a role answers the question of the first start
            self._role_to_ask = False
            self.home_page.show_role_question(False)
        if value != self.role:
            self._leave_landing()  # (the layout of the role brings its panels and bars)
            if save_left:
                self._save_settings()  # the layout of the role being left
            self.settings.setValue("ui/role", value)
            self._apply_role(value)
            self._load_role_layout()
            self._restore_project_layout(with_area=False)
        else:
            self.settings.setValue("ui/role", value)
            self._apply_role(value)
        self._sync_settings_page()

    def choose_role_flow(self, value: str) -> None:
        """The answer to the question of the first start, *Who are you working as?*, a section of
        Home (the owner's feedback of 2026-11-17; it was a window of its own that a window manager
        attached to the main window and opened taller than it). The answer is stored and its layout
        applied at once; the section goes, and the window stays where it is: on the landing page,
        Home stays, with nothing opened, and the role's layout is there when the person goes on."""
        landing = self._landing
        self.set_role(value, save_left=False)
        if landing:
            self.show_landing()  # (`set_role` brought the role's panels back: put them away again)

    def _wkey(self, key: str) -> str:
        """A settings key of the layout, for the role that is open: the Electrical / AIT engineer
        keeps the keys the Full workspace had, the Systems engineer has keys of its own (the
        Simple workspace's; a layout saved in one never overwrites the other)."""
        return role_key(key, self.role)

    def _load_role_layout(self, *, initial: bool = False) -> None:
        """Minimap, legend and the panels of the role that is open: what was saved for it, or its
        start state (Electrical / AIT engineer: the usual panels for the window width; Systems
        engineer: every panel closed, minimap and legend off). `initial` is the call from the
        constructor."""
        simple = self.role == SYSTEMS
        for act, apply, key in (
            (self.act_minimap, self.view.set_minimap_wanted, "ui/minimap"),
            (self.act_legend, self.view.set_legend_wanted, "ui/legend"),
        ):
            wanted = bool(self.settings.value(self._wkey(key), not simple, bool))
            act.setChecked(wanted)
            apply(wanted and not self.quick_on())
        state = self.settings.value(self._wkey("ui/state"))
        try:  # a saved dock layout from a version with other docks is ignored
            restored = isinstance(state, QByteArray) and self.restoreState(state, STATE_VERSION)
        except TypeError:
            restored = False
        self._have_saved_state = restored
        if not restored:
            if not initial:
                self.restoreState(self._default_state, STATE_VERSION)
                for dock in (self.dock_left, self.dock_right):
                    dock.setFloating(False)
            if simple:
                self._close_panels()
        if self._shown:
            if simple or restored:
                self._layout_class = self._layout_class_now()
            else:
                self._layout_class = None
                self.auto_layout()
        self._sync_panels_action()

    def _close_panels(self) -> None:
        """Every dock closed: the start state of the Systems engineer role."""
        for dock in (self.dock_left, self.dock_right, self.dock_problems):
            dock.hide()

    def _panels_open(self) -> bool:
        return self.dock_left.isVisibleTo(self) or self.dock_right.isVisibleTo(self)

    def show_panels(self, on: bool) -> None:
        """Open or close the project tree and the inspector together (the Show panels toggle of
        the Systems engineer role; the Problems panel is its own toggle)."""
        self.dock_left.setVisible(on)
        self.dock_right.setVisible(on)
        self._sync_panels_action()

    def _on_dock_visibility(self, _visible: bool = False) -> None:
        # a bound method, not a lambda: Qt drops the connection when the window is deleted, so a dock
        # that is hidden while the program ends no longer calls into a window that is gone
        self._sync_panels_action()

    def _sync_panels_action(self) -> None:
        """Show panels is ticked while the tree or the inspector is open (also when the person
        opened or closed one with its own control)."""
        on = self._panels_open()
        self.act_show_panels.setChecked(on)
        self.panels_btn.setChecked(on)

    def _need_inspector(self) -> None:
        """A person went to an object to look at it or change it. The Systems engineer role keeps
        the side panels closed until asked for, so this is the asking: the inspector opens. The
        Electrical / AIT engineer role is left alone."""
        if self.role == SYSTEMS and not self.dock_right.isVisibleTo(self):
            self.dock_right.show()

    def _stays_on_the_path(self) -> bool:
        """True for the Systems engineer role: after a step (a device added, a connection made, the
        harnesses generated) the person stays on the Next step page or the diagram instead of being
        sent into a detail tab. From any other place the Next step page opens."""
        if self.role != SYSTEMS:
            return False
        if self._area not in ("next", "model"):
            self._show_area(self._start_area())
        return True

    def show_everything(self) -> None:
        """The link of the Next step page: the Electrical / AIT engineer role, on the diagram."""
        self.set_role(ELECTRICAL)
        self.set_area(areas.DEFAULT)

    def _open_for_role(self) -> None:
        """A project was opened: the Systems engineer and the AIT roles start on the next step (the
        Electrical engineer stays where it is, unless that is Home: a project opened from Home
        opens on the diagram). In Quick mode every role starts on the diagram: the Next step page
        and the areas of due diligence are not on the rail. The landing page ends here."""
        self._leave_landing()
        self.alerts.clear("branching")  # (the notice of the project that was open before)
        if self.quick_on():
            self._show_area("model", tab="diagram")
        elif self.role in STARTS_ON_NEXT:
            self._show_area("next")
        elif self._area == "home":
            self._show_area(areas.DEFAULT)

    def _start_area(self) -> str:
        """The page the Systems engineer and AIT roles start on: Next step, or the Model in Quick
        mode."""
        return "model" if self.quick_on() else "next"

    def _next_problem_facts(self) -> dict[str, Any]:
        """What the Next step page needs of the checks: how many rules failed with an error (they
        hold the page), how many with a warning or a note (they never do), and the first open
        problem for the card, errors first. The finding is kept in `_next_finding` so the buttons
        of the card can act on it."""
        c = self.ctl
        self._next_finding = None
        results = c.drc_rule_results() if c.drc_current else []
        failing = [r for r in results if r.status == "fail"]
        order = {"error": 0, "warning": 1, "info": 2}
        failing.sort(key=lambda r: order.get(r.severity, 3))
        errors = sum(1 for r in failing if r.severity == "error")
        facts: dict[str, Any] = {"failed": errors, "warned": len(failing) - errors, "problem": None}
        for r in failing:
            f = next((x for x in r.findings if x.waiver is None), None)
            if f is None:
                continue
            self._next_finding = f
            approve = ""
            if f.rule == "part-unapproved" and not part_approval.approval_blocker(c.project, f.object_id):  # fmt: skip
                approve = f.object_id
            facts["problem"] = NextProblem(
                f.id, f.rule, f.severity, f.title, todo_sentence(finding_why(f), f.fix_label), f.can_waive,
                approve, max(0, sum(x.count for x in failing) - 1),
            )  # fmt: skip
            break
        return facts

    def _next_problem_show(self) -> None:
        f = self._next_finding
        if f is not None and f.object_id:
            self.show_object(f.object_id)
        else:
            self._next_fix()

    def _next_problem_waive(self) -> None:
        f = self._next_finding
        if f is not None and f.can_waive and not self.ctl.read_only:
            self.waive_flow(f)

    def _next_problem_approve(self) -> None:
        """Approve the part of the first problem, after saying what that means. A person presses
        it; the program never approves a part by itself."""
        f = self._next_finding
        if f is None or f.rule != "part-unapproved" or self.ctl.read_only:
            return
        pid = f.object_id
        choice = self.ask_choice(
            strings.NEXT_PROBLEM_APPROVE_TITLE,
            strings.NEXT_PROBLEM_APPROVE_ASK.format(pid),
            [strings.NEXT_PROBLEM_APPROVE_YES, strings.CANCEL],
        )
        if choice == 0:
            self.ctl.approve_part(pid)

    def _next_inputs(self, s: ShellStatus) -> NextInputs:
        facts = self._next_problem_facts()
        return NextInputs(
            units=s.units,
            interfaces=s.interfaces,
            links=s.links,
            harnesses=s.harnesses,
            hand_made_harnesses=s.hand_made,
            generation=s.generation,
            running=s.running,
            checked=s.checked,
            unchecked=s.unchecked,
            outputs=s.outputs,
            in_review=s.in_review,
            released=s.released,
            read_only=s.read_only,
            has_folder=self.ctl.root is not None,
            **facts,
        )

    def _update_next(self, status: ShellStatus) -> None:
        self.next_page.show_next(next_step(self._next_inputs(status)))
        self.next_page.show_import_note(self._imports_changed_text())
        self.next_page.show_pending_values(len(configcheck.missing(self.ctl.project)))
        self.next_page.refresh_workflow()  # (only works anything out while it is open)

    def _workflow_report(self) -> core_workflow.WorkflowReport:
        """The workflow for the disclosure of the Next step page: the rule check as the editor has
        it (the rules are not run again), the outputs folder of the project."""
        c = self.ctl
        results = c.drc_rule_results() if c.drc_current else []
        failing = [r for r in results if r.status == "fail"]
        errors = sum(1 for r in failing if r.severity == "error")
        check = core_workflow.Check(c.drc_current, errors, len(failing) - errors)
        folder = c.root / "outputs" if c.root is not None else None
        return core_workflow.workflow_report(c.project, folder, check=check)

    # ---- the as-built records (S9) --------------------------------------------------------------
    def _update_asbuilt(self) -> None:
        """Show the report of the open project on the As-built page."""
        self.asbuilt_page.show_report(asbuilt.asbuilt_report(self.ctl.project))

    # ---- the Review page (4.3.0, milestone E3; docs/ait/DESIGN_4.3_REVIEW_VIEW.md, part C) ----------
    def _build_review_page(self) -> None:
        """The page and what its signals do; it follows the project, the checks and the libraries
        while it is the open area (`_review_changed`)."""
        page = ReviewPage(self.theme)
        self.review_page = page
        self._review_harness: str | None = None
        self._review_memory: dict[str, str] = {}  # the ticks of a project without a folder
        self._review_dropped: set[str] = set()  # harnesses whose ticks were dropped (R8)
        self._review_hash: tuple[tuple[int, ...], str] | None = None
        self._review_timer = QTimer(self)
        self._review_timer.setSingleShot(True)
        self._review_timer.setInterval(150)
        self._review_timer.timeout.connect(self._update_review)
        page.harnessPicked.connect(self._review_picked)
        page.releaseRequested.connect(lambda hid: self.change_flow("release", hid))
        page.checklistRequested.connect(self.checklist_flow)
        page.ticksChanged.connect(self.set_review_ticks)
        page.showRequested.connect(self.show_object)
        page.explainRequested.connect(lambda rule, oid: self.checks_panel.explain(rule, oid))
        page.waiveRequested.connect(lambda fid: self._review_finding(fid, self.waive_flow))
        page.deviateRequested.connect(lambda fid: self._review_finding(fid, self.deviate_flow))
        page.openShowRequested.connect(self._review_open_show)
        page.valueRequested.connect(self._review_value)
        page.showAllRequested.connect(self._review_show_all)
        page.copyRequested.connect(self._copy_link)
        page.sourceRequested.connect(self.show_connector)
        for signal in (self.ctl.changed, self.ctl.drcChanged, self.ctl.drcStateChanged):
            signal.connect(lambda *_a: self._review_changed())

    def _review_changed(self) -> None:
        if self._area == "review":
            self._review_timer.start()

    def _review_first(self) -> str | None:
        """The first harness in ID order that is not released, else the first."""
        p = self.ctl.project
        ids = sorted(p.harnesses, key=lambda x: (natural_key(x), x))
        return next(
            (i for i in ids if p.harnesses[i].status != "released"), ids[0] if ids else None
        )

    def review_page_flow(self, hid: str | None = None) -> None:
        """Open the Review page of `hid`; without one (the Next step page's button) of the first
        harness in ID order that is not released (design of 4.3.0, section 5.1)."""
        p = self.ctl.project
        self._review_harness = hid if hid in p.harnesses else self._review_first()
        self.set_area("review")

    def _review_picked(self, hid: str) -> None:
        self._review_harness = hid
        if self.releases_panel.current_harness() != hid:
            self.releases_panel.select_harness(hid)  # (the Versions show the same harness)
        self._update_review()

    def review_harness(self) -> str | None:
        """The harness the Review page shows (None for a project without a harness)."""
        return self.review_page.harness_id()

    def _update_review(self) -> None:
        """Show the Review page of the harness chosen: `review.review_view` over the findings the
        window already has (`ctl.findings()`), the ticks kept on this computer, the state of each
        device in the device library."""
        c, p = self.ctl, self.ctl.project
        ids = sorted(p.harnesses, key=lambda x: (natural_key(x), x))
        hid = self._review_harness
        if hid not in p.harnesses:
            hid = self.current_harness() or self._review_first()
        self._review_harness = hid
        texts = tuple(
            (i, f"{i}  {p.harnesses[i].label or p.harnesses[i].name}".strip()) for i in ids
        )
        if hid is None:
            self.review_page.show_input(ReviewInput(harnesses=texts, read_only=c.read_only))
            return
        found = c.findings()
        view = review.review_view(p, p.harnesses[hid], found)
        ticked = self._review_ticks(hid, view.points)
        library: dict[str, str] = {}
        info = self.library_links.info
        for row in view.block("sources").rows:
            box = p.connectors.get(row.ref)
            if row.cells[0] != "Device connector" or box is None:
                continue
            state = info.state(box.unit_id or "") if info is not None else None
            library[row.ref] = (
                strings.RV_LIBRARY_WAIT
                if info is None
                else strings.LINK_STATE_WORDS.get(state.state, state.state)
                if state is not None
                else strings.RV_LIBRARY_NONE
            )
        self.review_page.show_input(
            ReviewInput(
                harnesses=texts,
                view=view,
                state=harness_state(p, hid),
                ticked=ticked or frozenset(),
                dropped=hid in self._review_dropped,
                running=c.drc_busy(),
                read_only=c.read_only,
                findings={f.id: f for f in found},
                library=library,
            )
        )

    # the ticks: QSettings `layout/<hash>/review/<harness>` (in memory for a project without a
    # folder), with the list hash and the first 12 characters of content_hash they were made for;
    # never in the project, the model hash or a written file (design of 4.3.0, section 5.3)
    def _review_key(self, hid: str) -> str | None:
        group = self._layout_group()
        return None if group is None else f"{group}/review/{hid}"

    def _review_design(self) -> str:
        key = self.ctl.findings_key()[:3]  # (changes with every edit, undo and project)
        if self._review_hash is None or self._review_hash[0] != key:
            self._review_hash = (key, content_hash(self.ctl.project)[:12])
        return self._review_hash[1]

    def _review_ticks(self, hid: str, points: tuple[str, ...]) -> frozenset[int] | None:
        """The points ticked for `hid` on this computer, or None when none are kept. Ticks made
        for another list or another design are dropped, and the page says so (R8)."""
        if not points:
            return None
        key = self._review_key(hid)
        raw = str(self.settings.value(key, "") or "") if key else self._review_memory.get(hid, "")
        if not raw:
            return None
        try:
            data = json.loads(raw)
            stamp = (str(data["list"]), str(data["design"]))
            numbers = frozenset(int(n) for n in data["ticked"])
        except ValueError, KeyError, TypeError:
            stamp, numbers = ("", ""), frozenset()
        if stamp != (review.list_hash(points), self._review_design()):
            self._forget_review_ticks(hid)
            self._review_dropped.add(hid)
            return None
        return frozenset(n for n in numbers if 1 <= n <= len(points))

    def _forget_review_ticks(self, hid: str) -> None:
        key = self._review_key(hid)
        if key:
            self.settings.remove(key)
        self._review_memory.pop(hid, None)

    def set_review_ticks(self, hid: str, ticked: object) -> None:
        """Keep the ticks of the Review page for `hid` (the page calls this at every tick)."""
        points = review.points(self.ctl.project)
        if not points or not isinstance(ticked, frozenset):
            return
        value = json.dumps(
            {
                "list": review.list_hash(points),
                "design": self._review_design(),
                "ticked": sorted(n for n in ticked if isinstance(n, int)),
            }
        )
        key = self._review_key(hid)
        if key:
            self.settings.setValue(key, value)
        else:
            self._review_memory[hid] = value
        self._review_dropped.discard(hid)

    def review_ticked(self, hid: str) -> frozenset[int] | None:
        """What the release of `hid` records as ticked: the page's ticks, or None (no checklist,
        nothing ticked here, or ticks dropped after a change)."""
        return self._review_ticks(hid, review.points(self.ctl.project))

    def _review_finding(self, fid: str, flow: Callable[[object], None]) -> None:
        f = next((x for x in self.ctl.findings() if x.id == fid), None)
        if f is not None and not self.ctl.read_only:
            flow(f)

    def _review_value(self, ref: str) -> None:
        """*Supply value…* of an engineering value that is not set: the window of the values."""
        file, _dot, key = ref.partition(".")
        self.checks_panel.open_config(file or None, key or None)

    def _review_open_show(self, what: str, ref: str) -> None:
        """*Show* of a row of *Values still open*: its first item."""
        if what == CONFIG_ROWS[0]:
            self.values_flow()
        elif what == CONFIG_ROWS[1]:
            self._review_value(ref)
        elif ref in self.ctl.project.interface_types:
            self.inspector.show_object("interface_type", ref)
            self._need_inspector()
        elif ref in self.ctl.project.harnesses:
            self._review_show_all(what, ref)
        else:
            self.show_object(ref)

    def _review_show_all(self, what: str, ref: str) -> None:
        """*Show all* of a row of *Values still open*: where every item of it is listed."""
        hid = self._review_harness
        if what in CONFIG_ROWS:
            self.values_flow()
        elif ref in self.ctl.project.interface_types:
            self.go_to("lists")
        elif what == "As-built records":
            self.set_area("asbuilt")
        elif hid is not None:
            self._go_to_harness(hid)

    def checklist_flow(self) -> None:
        """*Edit the checklist…*: Settings > Project, at the review checklist."""
        self.set_area("settings")
        self.settings_page.show_section("project")
        self._show_segmentation()
        self.settings_page.pages["project"].ensureWidgetVisible(self.settings_page.checklist_box)
        self.settings_page.checklist_box.setFocus()

    # ---- Settings > Project: the review checklist and the label format (4.3.0, parts A and F) ----
    def _project_why_not(self, file: str, key: str) -> str:
        if self.ctl.read_only:
            return strings.WHY_READ_ONLY
        return field_lock_reason(self.ctl.project, "config", file, key) or ""

    def _show_label_format(self) -> None:
        self.settings_page.show_label_format(
            core_label_format.format_of(self.ctl.project),
            self._project_why_not("model", "label_format"),
        )

    def set_label_format(self, value: str) -> None:
        """Settings > Project: the text of the labels (`model.label_format`, one undo step)."""
        if value != core_label_format.format_of(self.ctl.project):
            plan = configcheck.plan_set_choice(self.ctl.project, "model", "label_format", value)
            if not plan.ok:
                self.ctl.message.emit(plan.error or "", False)
            elif plan.ops:
                self.ctl.run(
                    strings.STEP_SET_LABEL_FORMAT.format(value),
                    plan.ops,
                    message=strings.LABEL_FORMAT_SET.format(value),
                )
        self._show_label_format()

    # ---- Settings > Project: where the segments are measured to (5.0.0, part A, section 4.5) ----
    def _show_length_reference(self) -> None:
        self.settings_page.show_length_reference(
            length_reference(self.ctl.project),
            self._project_why_not("model", "length_reference"),
        )

    def set_length_reference(self, value: str) -> None:
        """Settings > Project: where a routing segment ends at a cable connector
        (`model.length_reference`, rear or face; one undo step through `plan_set_choice`). A
        choice equal to the one in force changes nothing, so the default is not written."""
        if value != length_reference(self.ctl.project):
            plan = configcheck.plan_set_choice(self.ctl.project, "model", "length_reference", value)
            if not plan.ok:
                self.ctl.message.emit(plan.error or "", False)
            elif plan.ops:
                words = strings.SETTINGS_LENGTH_REFERENCE_CHOICES.get(value, value)
                self.ctl.run(
                    strings.STEP_SET_LENGTH_REFERENCE.format(words),
                    plan.ops,
                    message=strings.LENGTH_REFERENCE_SET.format(words),
                )
        self._show_length_reference()

    def _show_checklist(self, error: str = "") -> None:
        points = review.points(self.ctl.project)
        self.settings_page.show_checklist(
            points,
            review.list_hash(points) if points else "",
            self._project_why_not(review.CHECKLIST_FILE, review.CHECKLIST_KEY),
            error,
        )

    def set_checklist(self, points: list[str]) -> None:
        """Settings > Project, *Save*: the points of the box as the project's review checklist
        (`configcheck.plan_set_checklist`, one undo step); an empty box takes it out. A refused
        list says why under the box."""
        plan = configcheck.plan_set_checklist(self.ctl.project, points)
        if not plan.ok:
            self._show_checklist(plan.error or "")
            return
        if plan.ops:
            label, message = (
                (strings.STEP_SET_CHECKLIST, strings.CHECKLIST_SET.format(len(points)))
                if points
                else (strings.STEP_CLEAR_CHECKLIST, strings.CHECKLIST_CLEARED)
            )
            self.ctl.run(label, plan.ops, message=message)
        self._show_checklist()

    def _checklist_file_points(self) -> list[str] | str | None:
        """*Take the points of a file…*: the list items of a text or Markdown file (None when the
        person closed the chooser, a sentence when the file gives no points)."""
        path = self.ask_open_path(
            strings.SETTINGS_CHECKLIST_FILE_TITLE, strings.SETTINGS_CHECKLIST_FILE_FILTER
        )
        return review.read_points(Path(path)) if path else None

    # ---- Settings > Project: names and ports (4.4.0, parts A and C, design sections 5.4 and 8) ----
    def _show_far_device_names(self) -> None:
        self.settings_page.show_far_device_names(
            far_device_names_on(self.ctl.project),
            self._project_why_not(configcheck.FAR_DEVICE_FILE, configcheck.FAR_DEVICE_KEY),
        )

    def set_far_device_names(self, on: bool) -> None:
        """Settings > Project, *Signal names name the far device*: `naming.far_device_names` on or
        off (`configcheck.plan_set_far_device_names`, one undo step; off takes the key out)."""
        if on != far_device_names_on(self.ctl.project):
            plan = configcheck.plan_set_far_device_names(self.ctl.project, on)
            if not plan.ok:
                self.ctl.message.emit(plan.error or "", False)
            elif plan.ops:
                label, message = (
                    (strings.STEP_FAR_DEVICE_ON, strings.FAR_DEVICE_SET_ON)
                    if on
                    else (strings.STEP_FAR_DEVICE_OFF, strings.FAR_DEVICE_SET_OFF)
                )
                self.ctl.run(label, plan.ops, message=message)
        self._show_far_device_names()

    def _show_signal_map(self, error: str = "") -> None:
        self.settings_page.show_signal_map(
            core_signal_map.table(self.ctl.project),
            self._project_why_not(core_signal_map.CONFIG_FILE, core_signal_map.CONFIG_KEY),
            error,
        )

    def set_signal_map(self, text: str) -> None:
        """Settings > Project, *Save* of the signal map: the `TEAM NAME = SIGNAL` lines of the box
        as the project's map (`configcheck.plan_set_signal_map`, one undo step); an empty box takes
        it out. A line that is not a pair, or a table the check refuses, says why under the box."""
        from harness_design_studio.core.imports import ImportError_

        try:
            table = parse_pairs(text, strings.SETTINGS_SIGNAL_MAP_PAIR)
        except ImportError_ as exc:
            self._show_signal_map(str(exc))
            return
        plan = configcheck.plan_set_signal_map(self.ctl.project, table or None)
        if not plan.ok:
            self._show_signal_map(plan.error or "")
            return
        if plan.ops:
            label, message = (
                (strings.STEP_SET_SIGNAL_MAP, strings.SIGNAL_MAP_SET.format(len(table)))
                if table
                else (strings.STEP_CLEAR_SIGNAL_MAP, strings.SIGNAL_MAP_CLEARED)
            )
            self.ctl.run(label, plan.ops, message=message)
        self._show_signal_map()

    def _signal_map_file_pairs(self) -> dict[str, str] | str | None:
        """*Take the names of a file…*: the pairs of a signal map file, read as
        `import-netlist --signal-map FILE` reads it (`core/signal_map.read_file`): None when the
        person closed the chooser, a sentence when the file gives no pair."""
        from harness_design_studio.core.imports import ImportError_

        path = self.ask_open_path(
            strings.SETTINGS_SIGNAL_MAP_FILE_TITLE, strings.SETTINGS_SIGNAL_MAP_FILE_FILTER
        )
        if not path:
            return None
        try:
            pairs = core_signal_map.read_file(Path(path))
        except ImportError_ as exc:
            return str(exc)
        return pairs or strings.SETTINGS_SIGNAL_MAP_EMPTY_FILE.format(Path(path).name)

    def asbuilt_import_flow(self) -> None:
        """Read a filled-in as-built sheet and keep its records (one undo step); a row the design
        cannot take is named and nothing is changed."""
        from harness_design_studio.core.imports import ImportError_

        c = self.ctl
        if c.read_only:
            self.toasts.show_message(strings.ASB_READ_ONLY, None)
            return
        path = self.ask_open_path(strings.ASB_IMPORT_TITLE, strings.ASB_FILE_FILTER)
        if not path:
            return
        try:
            imp = asbuilt.read_import(c.project, Path(path), c.root)
        except (ImportError_, HarnessError, OSError) as exc:
            self._error(strings.ASB_UNREADABLE.format(exc))
            return
        refused = [r for r in imp.plan.rows if not r.ok]
        if refused:
            self.toasts.show_message(strings.ASB_REFUSED.format(len(refused), f"row {refused[0].row_number}: {refused[0].message}"), None, 12000)  # fmt: skip
            return
        if not imp.ops:
            self.toasts.show_message(strings.ASB_UP_TO_DATE, None)
            return
        counts = imp.plan.counts()
        c.run("Import as-built records", imp.ops, message=strings.ASB_IMPORTED.format(counts["added"] + counts["changed"], counts["added"], counts["changed"]))  # fmt: skip
        self._update_asbuilt()

    def asbuilt_export_flow(self) -> None:
        """Save the sheet a technician fills in (CSV or Excel)."""
        path = self.ask_save_path(
            strings.ASB_EXPORT_TITLE, "asbuilt.csv", strings.ASB_EXPORT_FILTER
        )
        if not path:
            return
        target = Path(path)
        if target.suffix.lower() not in (".csv", ".xlsx"):
            target = target.with_suffix(".csv")
        try:
            target.write_bytes(asbuilt.template_bytes(self.ctl.project, target.suffix))
        except (OSError, HarnessError) as exc:
            self._error(self._explain(exc, target.parent))
            return
        self.toasts.show_message(strings.ASB_EXPORTED.format(target.name), None)

    def _imports_changed_text(self) -> str:
        """One line naming the imported files that have changed since they were imported ("" while
        none has, or the project has no import record: the screen stays as it is)."""
        project = self.ctl.project
        if not project.import_records:
            return ""
        names = [
            c.record.source_name
            for c in check_sources(project, self.ctl.root, hasher=self._import_hasher)
            if c.status == CHANGED
        ]
        if not names:
            return ""
        shown = ", ".join(names[:3]) + (f" and {len(names) - 3} more" if len(names) > 3 else "")
        if len(names) == 1:
            return strings.NEXT_IMPORTS_CHANGED[0].format(shown)
        return strings.NEXT_IMPORTS_CHANGED[1].format(len(names), shown)

    def _next_go(self, view: str) -> None:
        self.go_to(view)

    def _next_connect(self) -> None:
        """The Next step button "Connect two devices": the diagram with the Connect tool."""
        self.go_to("diagram")
        self.act_connect_tool.trigger()

    def _next_make_harness(self) -> None:
        """The Next step button "Create harness": the first connection that has no harness."""
        p = self.ctl.project
        todo = [lid for lid in sorted(p.links) if not p.links[lid].harness_id]
        if todo:
            self.create_harness_flow(todo[0])

    def _next_fix(self) -> None:
        """The Next step button "Show the problems": the Checks, filtered to what failed."""
        self.go_to("checks")
        self.checks_panel.set_result_filter("fail")

    # ---- areas -----------------------------------------------------------------------------------
    def area(self) -> str:
        """The key of the area that is open: home, model, checks, drawings, outputs, revisions or
        settings."""
        return self._area

    def set_area(self, key: str) -> None:
        """Open an area (the rail's buttons call this): its first view, or the view that was open
        last when it is in the area."""
        if key not in areas.KEYS:
            return
        self._show_area(key)

    def _show_area(self, key: str, *, tab: str | None = None) -> None:
        if key != "home":
            self._leave_landing()  # (going anywhere else is going to work)
        a = areas.area(key)
        self._area = key
        self._switching_area = True
        self.rail.select(key)
        if not a.tabs:
            pages = {
                "home": self.home_page,
                "next": self.next_page,
                "asbuilt": self.asbuilt_page,
                "review": self.review_page,
            }
            self.area_stack.setCurrentWidget(pages.get(key, self.settings_page))
            if key == "settings":
                self._show_segmentation()
                self._show_plan_settings()
            if key == "asbuilt":
                self._update_asbuilt()
            if key == "review":
                self._update_review()
        else:
            tabs = self.main_tabs
            tabs.set_filter(None)  # (every tab shows while one is chosen)
            names = tabs.names()
            want = tab
            if want is None:
                current = names[tabs.currentIndex()]
                want = current if current in a.tabs else next(
                    (n for n in a.tabs if tabs.is_installed(n)), None
                )  # fmt: skip
            if want is not None and tabs.is_installed(want):
                tabs.show_slot(want)
            tabs.set_filter(a.tabs)
            self.area_stack.setCurrentWidget(tabs)
        self._switching_area = False
        self._update_crumbs()
        self._update_lock_banner()

    def _tab_changed(self) -> None:
        """A tab was chosen (by a click, a shortcut or code): the rail follows it."""
        if self._switching_area:
            return
        names = self.main_tabs.names()
        i = self.main_tabs.currentIndex()
        if i < 0 or i >= len(names):
            return
        key = areas.area_of_tab(names[i])
        if key != self._area or self.area_stack.currentWidget() is not self.main_tabs:
            self._show_area(key, tab=names[i])
        else:
            self._update_crumbs()

    def _update_crumbs(self) -> None:
        a = areas.area(self._area)
        parts = [a.title]
        if a.tabs and len(a.tabs) > 1:
            names = self.main_tabs.names()
            i = self.main_tabs.currentIndex()
            if 0 <= i < len(names):
                parts.append(self.main_tabs.tabText(i))
        self.topbar.set_crumbs(strings.CRUMB_SEPARATOR.join(parts))
        names = self.main_tabs.names()
        i = self.main_tabs.currentIndex()
        on_diagram = 0 <= i < len(names) and names[i] == "diagram"
        self.diagram_tools.setVisible(on_diagram and self.role != SYSTEMS)

    def toggle_problems(self) -> None:
        """Show or hide the Problems panel at the bottom of the window."""
        show = not self.dock_problems.isVisible()
        self.dock_problems.setVisible(show)
        if show:
            self.resizeDocks([self.dock_problems], [self.theme.px(200)], Qt.Orientation.Vertical)

    def show_interfaces(self) -> None:
        """Go to the Interface table (the left panel's second tab) and put the keyboard in it."""
        self.dock_left.show()
        self.left_tabs.setCurrentWidget(self.interface_table)
        self.interface_table.view.setFocus()

    def show_units(self) -> None:
        """Go to the Unit table (the left panel's second tab) and put the keyboard in it."""
        self.dock_left.show()
        self.left_tabs.setCurrentWidget(self.unit_table)
        self.unit_table.view.setFocus()

    def _go_tab(self, name: str) -> None:
        self.go_to(name)

    def _cycle(self, step: int) -> None:
        self.cycle_panes(step)

    def _update_view_actions(self) -> None:
        self.go_actions["lists"].setEnabled(self.main_tabs.is_installed("lists"))
        has = bool(self.ctl.project.harnesses)
        self.act_release.setEnabled(has and not self.ctl.read_only)
        self.act_revise.setEnabled(has and not self.ctl.read_only)
        self.act_review.setEnabled(has and not self.ctl.read_only)
        self.act_history.setEnabled(has)
        self.act_changes.setEnabled(bool(self.ctl.project.baselines))
        self.act_changes.setToolTip(
            strings.CHANGES_TIP if self.ctl.project.baselines else strings.CHANGES_NONE_TIP
        )
        self.act_delete_harness.setEnabled(has and not self.ctl.read_only)

    # ---- export, import, new project ----------------------------------------------------------------
    def export_dialog_flow(self) -> None:
        """Export: one dialog to choose, run and read the result (the old `export_flow` stays for
        callers that bring their own worker). A project with no folder (the sample, a project that
        was never saved) first asks where to save it, and goes on to the dialog once it is saved;
        a cancelled chooser stops there."""
        p = self.ctl.project
        needs_folder = (
            self.ctl.outputs_folder() is None
            and bool(p.harnesses or p.links)
            and not self.ctl.read_only
            and not p.recovered
        )
        if needs_folder and not self.save_as_flow(strings.EXPORT_SAVE_AS_FOLDER):
            return
        dlg = ExportDialog(
            self.ctl,
            self.theme,
            self,
            settings=self.settings,
            worker_factory=self.export_worker_factory,
            ask_folder=self.ask_folder,
            opener=self.open_url,
            generate_first=lambda: QTimer.singleShot(0, self.generate_flow),
        )
        dlg.exported.connect(self._after_export)
        dlg.failed.connect(self._export_failed)
        self.run_dialog(dlg)
        dlg.deleteLater()

    def _show_folder(self, folder: Path) -> None:
        folders.reveal_folder(folder, self.open_url)  # a folder, never a file or a web address

    def export_diagram_flow(self) -> None:
        """File > Export diagram…: the block diagram as SVG, PDF and PNG in a place the person
        chooses. It needs no project folder, harness, check or resolved value; an empty project
        says there is nothing to draw yet."""
        project = self.ctl.project
        if not project.units:
            self.toasts.show_message(strings.QD_NOTHING, None)
            return
        path = self.ask_save_path(
            strings.QD_TITLE, diagram_export.suggested_name(project), strings.QD_FILTER
        )
        if not path:
            return
        try:
            written = diagram_export.write_diagram(project, path)
        except (HarnessError, OSError, ValueError) as exc:
            self._error(self._explain(exc, Path(path).parent))
            return
        folder = written[0].parent
        self.toasts.show_message(
            strings.QD_DONE.format(names=", ".join(w.name for w in written), folder=folder),
            None,
            10000,
            action=(strings.QD_SHOW_FOLDER, partial(self._show_folder, folder)),
        )

    def _after_export(self, result: object) -> None:
        self._outputs_epoch += 1  # files were written: read the outputs state again
        self._job_succeeded()
        if isinstance(result, ExportResult):
            self.toasts.show_message(strings.EXPORT_DONE.format(result.count, result.stamp), None)
        self.harness_view.refresh_status()  # the files changed, the design did not
        self.lists_panel.files.invalidate()
        self._update_hash()

    def _export_failed(self, reason: str) -> None:
        self._job_failed(strings.EXPORT_ERROR.format(reason), retry=self.export_dialog_flow)

    def import_wizard_flow(self, kind: str) -> None:
        """Import approved parts, segment lengths, ampacity values or a KiCad netlist."""
        if self.ctl.read_only:
            self.ctl.refuse_read_only()
            return
        pick = self.ask_import_file
        wizard = ImportWizard(self.ctl, self.theme, self, pick_file=pick, kind=kind)
        paste: list[bool] = []

        def ask_paste() -> None:
            paste.append(True)
            wizard.reject()

        wizard.pasteRequested.connect(ask_paste)
        wizard.templatesRequested.connect(self.save_import_templates_flow)
        self.run_dialog(wizard)
        wizard.deleteLater()
        if paste:  # "Paste table text instead": the older dialog, which also takes CSV text
            self.import_flow()

    def save_import_templates_flow(self) -> None:
        """File > Import > *Save the import templates…* and the button of the import wizard
        (5.2.0, design part E): the templates go into a new folder `import-templates` inside the
        folder a person chooses; the message names it and offers to open it."""
        chosen = self.ask_folder(strings.IMPORT_TEMPLATES_TITLE)
        if not chosen:
            return
        try:
            dest = core_templates.save_import_templates(Path(chosen))
        except (core_templates.TemplateError, OSError) as exc:
            why = exc.strerror if isinstance(exc, OSError) and exc.strerror else str(exc)
            self.toasts.show_message(strings.IMPORT_TEMPLATES_FAILED.format(why), None)
            return
        self.toasts.show_message(
            strings.IMPORT_TEMPLATES_SAVED.format(dest, dest / "README.md"),
            None,
            12000,
            action=(strings.IMPORT_TEMPLATES_OPEN, lambda: self._show_folder(dest)),
        )
        self.saved_import_templates = dest  # (for the tests)

    def import_interfaces_flow(self) -> None:
        """File > Import > Interfaces and Ctrl+Shift+I: the same wizard as every other kind."""
        self.import_wizard_flow("interfaces")

    def _delete_harness_flow(self, hid: str) -> None:
        h = self.ctl.project.harnesses.get(hid)
        if h is None:
            return
        body = strings.DELETE_HARNESS_BODY.format(hid, len(h.wires))
        dlg = ConfirmDialog(self, strings.DELETE_HARNESS_TITLE.format(hid), body, strings.DELETE)
        if self.run_dialog(dlg) != QDialog.DialogCode.Accepted:
            return
        try:
            ops = edit.ops_delete_harness(self.ctl.project, hid)
        except edit.EditError as exc:
            self._error(str(exc))
            return
        self.ctl.run(
            strings.STEP_DELETE.format(hid), ops, message=strings.HARNESS_DELETED.format(hid)
        )

    def _changes_flow(self, hid: str) -> None:
        project = self.ctl.project
        h = project.harnesses.get(hid)
        bases = baselines_of(project, hid)
        if h is None or not bases:
            self.toasts.show_message(strings.NO_BASELINE.format(hid), None)
            return
        revs = [b.version for b in bases]
        dlg = DiffDialog(
            self,
            strings.CHANGES_TITLE.format(hid),
            working_diff(project, h, bases[-1]),
            revs,
            revs[-1],
        )

        def recompute() -> None:
            base = next(b for b in bases if b.version == dlg.baseline.currentText())
            dlg.set_diff(working_diff(project, h, base))

        dlg.baseline.currentTextChanged.connect(lambda _t: recompute())
        dlg.markRequested.connect(self.ctl.set_marks)
        self.run_dialog(dlg)

    def export_flow(self) -> None:
        if self.ctl.read_only:  # the command line refuses the same two cases
            self.toasts.show_message(strings.EXPORT_READ_ONLY, None)
            return
        if self.ctl.project.recovered:
            self.toasts.show_message(strings.EXPORT_DAMAGED, None)
            return
        folder = self.ctl.outputs_folder()
        if folder is None:
            self.toasts.show_message(strings.EXPORT_SAVE_FIRST, None)
            return
        if not self.ctl.project.harnesses and not self.ctl.project.links:
            self.toasts.show_message(strings.EXPORT_NO_HARNESSES, None)
            return
        self.job_error = None
        token = self.ctl.state_token
        result = self.compute_outputs()
        if result is None:
            if self.job_error:
                self._job_failed(
                    strings.EXPORT_ERROR.format(self.job_error), retry=self.export_flow
                )
            else:
                self.toasts.show_message(strings.EXPORT_CANCELLED, None)
            return
        if token != self.ctl.state_token:  # edited while it was being built: it describes old data
            self.toasts.show_message(strings.CHANGES_DURING_JOB, None)
            return
        built, report = result
        if not report.ok:
            body = "<br>".join(i.message for i in report.errors[:6])
            self.run_dialog(ConfirmDialog(self, strings.EXPORT, body, strings.OK, danger=False))
            self._job_failed(
                strings.EXPORT_FAILED.format(len(report.errors)), retry=self.export_flow
            )
            return
        try:
            write_outputs(self.ctl.project, folder, built)
        except (HarnessError, OSError) as exc:
            self._error(self._explain(exc, folder))
            return
        self._outputs_epoch += 1
        self._job_succeeded()
        self.harness_view.refresh_status()
        self.lists_panel.files.invalidate()
        self.toasts.show_message(
            strings.EXPORT_DONE.format(len(built.files), built.stamp.short), None
        )

    def _compute_outputs(self) -> tuple[OutputSet, VerifyReport] | None:
        # the same set as the last export there: the drawings (D-169) and the harness plans (3.0.0)
        folder = self.ctl.outputs_folder()
        had = folder is not None and drawings_exported(folder)
        plans = folder is not None and harness_plan_exported(folder)
        icd = folder is not None and icd_exported(folder)
        worker = OutputsWorker(
            edit.clone_with(self.ctl.project, []), drawings=had, harness_plan=plans, icd=icd
        )
        self._run_worker(worker, strings.EXPORT_RUNNING, "export-progress")
        self.job_error = worker.error
        return (
            None
            if worker.result is None or worker.report is None
            else (worker.result, worker.report)
        )

    def waive_flow(self, finding: object) -> None:
        dlg = WaiverDialog(self, finding)  # type: ignore[arg-type]
        if self.run_dialog(dlg) == QDialog.DialogCode.Accepted:
            self.ctl.waive(finding, dlg.justification())  # type: ignore[arg-type]

    def deviate_flow(self, finding: object) -> None:
        dlg = WaiverDialog(self, finding)  # type: ignore[arg-type]
        if self.run_dialog(dlg) == QDialog.DialogCode.Accepted:
            self.ctl.deviate(finding, dlg.justification())  # type: ignore[arg-type]

    def new_interface_flow(self) -> None:
        dlg = NewInterfaceDialog(self, self.ctl.project)
        if self.run_dialog(dlg) == QDialog.DialogCode.Accepted:
            t, a, b = dlg.choice()
            self.ctl.add_interface_between(t, a, b)

    def wire_colours_flow(self) -> None:
        if self.ctl.read_only:
            return
        dlg = WireColoursDialog(self, self.ctl.project)
        if self.run_dialog(dlg) != QDialog.DialogCode.Accepted:
            return
        ops = edit.ops_set_wire_colours(self.ctl.project, dlg.colours())
        if ops and self.ctl.run(strings.WIRE_COLOURS_LABEL, ops):
            self.toasts.show_message(strings.WIRE_COLOURS_SET, None)

    def add_zone_flow(self) -> None:
        name = self.ask_text(strings.A_ADD_ZONE, strings.ZONE_NAME, "")
        if name:
            self.ctl.add_zone(name)

    def import_flow(self) -> None:
        if self.ctl.read_only:
            return
        dlg = ImportDialog(self, self.ctl.project, self.theme, self.ask_file)
        if self.run_dialog(dlg) == QDialog.DialogCode.Accepted and dlg.plan.ok_count:
            self.ctl.apply_import(dlg.plan)

    def show_object(self, object_id: str) -> None:
        if self._show_cable_end(object_id) or self._show_shield_group(object_id):
            return
        if object_id in self.ctl.project.links:  # a connection: on the diagram, picked
            self.main_tabs.show_slot("diagram")
            self.ctl.select_link(object_id)
            self.view.focus_connection(object_id)
            return
        place = drc.locate(self.ctl.project, object_id)
        if place is None:
            if not self._show_other_object(object_id):
                self.toasts.show_message(strings.NOTHING_TO_SHOW, None)
            return
        kind, target = place
        if kind == "harness":
            self.show_harness_view()
            select_harness = getattr(self.harness_target(), "select_harness", None)
            if select_harness is not None:
                select_harness(target)
            return
        self.main_tabs.show_slot(
            "diagram"
        )  # (from the Checks tab the object is shown on the diagram)
        self.ctl.select(kind, target)
        self._need_inspector()
        if kind == "unit":
            self.view.focus_unit(target)
        else:
            self.view.focus_link(target)

    def _show_shield_group(self, object_id: str) -> bool:
        """A finding or a note about a shield group (format 5, design of 5.0.0 section 7.5): its
        harness in the Harness tab with its lowest wire picked, so the Edit wire tab shows the
        group and *Change group…*, and the group in the Inspector with where its ends land. True
        when it went there."""
        found = shield_group_of(self.ctl.project, object_id)
        if found is None:
            return False
        h, s = found
        self.show_harness_view()
        view = self.harness_target()
        select_harness = getattr(view, "select_harness", None)
        if select_harness is not None:
            select_harness(h.id)
        wire = reference_wire(h, s)
        edit_wire = getattr(view, "edit_wire", None)
        if wire is not None and edit_wire is not None:
            edit_wire(wire.id)
        self.dock_right.show()
        self.inspector.show_object("shield_group", object_id, tab="inspector")
        return True

    def show_device(self, unit_id: str) -> None:
        """A device whose check is stale (`device_check_stale`, design of 5.0.0 section 8.3): the
        Devices tab on it, where *Mark as checked…* is; anything else as any finding."""
        if unit_id not in self.ctl.project.units:
            self.show_object(unit_id)
            return
        self.go_to("devices")
        self.devices_view.show_unit(unit_id)

    def _show_cable_end(self, object_id: str) -> bool:
        """A finding about a cable end drawn by hand (or the stand-in part of the loose ends, whose
        finding counts them): the end on the diagram, picked, or in the inspector when the diagram
        does not draw it. True when it went there."""
        p = self.ctl.project
        if object_id == TBD_PART_ID:
            loose = cable_ends.all_loose_ends(p)
            if not loose:
                return False
            object_id = loose[0][1].id
        found = cable_ends.connector_of(p, object_id)
        if found is None or (
            found[1].role != LOOSE_ROLE and object_id not in self.view.dscene.end_items
        ):
            return False
        self.ctl.select_end(object_id)
        self.inspector.show_object("cable_end", object_id, tab="inspector")
        self._need_inspector()
        if object_id in self.view.dscene.end_items:
            self.main_tabs.show_slot("diagram")
            self.view.focus_end(object_id)
        return True

    # ---- loose cable ends without the mouse (M4c): Edit > Cable ends -----------------------------
    def _port_choices(self, unit_id: str = "") -> list[tuple[str, str]]:
        """The device connectors a cable end can go into (pins, no cable plug on them yet), of one
        device or of all, by ID."""
        from harness_design_studio.core.integrity import mating_plugs

        p = self.ctl.project
        plugs = mating_plugs(p.harnesses.values())
        out = []
        for c in sorted(p.connectors.values(), key=lambda x: x.id):
            if c.role != "box" or not c.unit_id or not c.pins or c.id in plugs:
                continue
            if unit_id and c.unit_id != unit_id:
                continue
            out.append((strings.LE_PORT_ROW.format(unit=c.unit_id, name=c.name, id=c.id), c.id))
        return out

    def leave_loose_flow(self) -> None:
        """Edit > Cable ends > Leave a loose end…: a cable from a port whose far end stays loose
        (the port of the device that is selected, or any), as one undo step."""
        if self.ctl.read_only:
            self.ctl.refuse_read_only()
            return
        s = self.ctl.selection
        unit = s.id if s is not None and s.kind == "unit" else ""
        ports = (self._port_choices(unit) if unit else []) or self._port_choices()
        dlg = CableEndDialog(
            self, self.theme, strings.LE_LEAVE_TITLE, strings.LE_LEAVE_INTRO, strings.LE_LEAVE_OK,
            ports=ports,
        )  # fmt: skip
        if self.run_dialog(dlg) != QDialog.DialogCode.Accepted or not dlg.port():
            return
        if self.ctl.leave_loose_end(dlg.port()) is not None:
            self.main_tabs.show_slot("diagram")
            if self.ctl.selected_end is not None:
                self.view.focus_end(self.ctl.selected_end)

    def join_flow(self, box_id: str, keep_id: str = "") -> bool:
        """Join two harnesses drawn by hand that plug into the device connector `box_id` (one
        undo step). Without `keep_id` (the fix of the Problems panel) the harness with the lowest
        ID keeps the next one; with it (the diagram's *Join into one harness…*) the person chooses
        which of the others joins it. The reason is a message when it is refused."""
        if self.ctl.read_only:
            self.ctl.refuse_read_only()
            return False
        fix = branching.plug_fix(self.ctl.project, box_id)
        if fix is None or fix.kind != "join":
            self.ctl.message.emit(strings.JOIN_NO_OTHER.format(box=box_id), False)
            return False
        ids = fix.harness_ids
        keep = keep_id if keep_id in ids else ids[0]
        others = [h for h in ids if h != keep]
        other = others[0]
        if keep_id:
            buttons = [strings.JOIN_INTO.format(other=o, keep=keep) for o in others]
            pick = self.ask_choice(
                strings.JOIN_TITLE,
                strings.JOIN_QUESTION.format(box=box_id, keep=keep),
                [*buttons, strings.CANCEL],
            )
            if not 0 <= pick < len(others):
                return False
            other = others[pick]
        return self.ctl.join_harnesses(keep, other, box_id)

    def plug_loose_flow(self, end_id: str = "") -> None:
        """Edit > Cable ends > Plug loose end into… (and the inspector's button): the loose end
        that is picked, or one chosen, into a port chosen; one undo step."""
        if self.ctl.read_only:
            self.ctl.refuse_read_only()
            return
        p = self.ctl.project
        loose = cable_ends.all_loose_ends(p)
        ids = {c.id for _h, c in loose}
        end = end_id if end_id in ids else (self.ctl.selected_end or "")
        end = end if end in ids else ""
        rows = [
            (strings.LE_END_ROW.format(end=c.id, name=c.name, harness=hid), c.id)
            for hid, c in loose
        ]
        title = strings.LE_PLUG_TITLE_ONE.format(end=end) if end else strings.LE_PLUG_TITLE
        dlg = CableEndDialog(
            self, self.theme, title, strings.LE_PLUG_INTRO, strings.LE_PLUG_OK,
            ends=None if end else rows, ports=self._port_choices(),
        )  # fmt: skip
        if self.run_dialog(dlg) != QDialog.DialogCode.Accepted:
            return
        chosen = end or dlg.end()
        if chosen and dlg.port():
            self.ctl.plug_loose_end(chosen, connector_id=dlg.port())

    def unplug_flow(self, end_id: str = "") -> None:
        """Edit > Cable ends > Unplug a cable end…: the plugged end that is picked, or one chosen,
        becomes a loose end again (its pins and wires stay); one undo step. A harness made from a
        connection or by Generate refuses, with the reason."""
        if self.ctl.read_only:
            self.ctl.refuse_read_only()
            return
        p = self.ctl.project
        rows = []
        for hid in sorted(p.harnesses):
            h = p.harnesses[hid]
            if h.generated:
                continue
            for c in sorted(h.connectors, key=lambda x: x.id):
                if c.mates_with:
                    rows.append(
                        (
                            strings.LE_PLUGGED_ROW.format(end=c.id, port=c.mates_with, harness=hid),
                            c.id,
                        )
                    )
        ids = {r[1] for r in rows}
        end = end_id or (self.ctl.selected_end or "")
        if end in ids:
            self.ctl.unplug(end)
            return
        dlg = CableEndDialog(
            self, self.theme, strings.LE_UNPLUG_TITLE, strings.LE_UNPLUG_INTRO, strings.LE_UNPLUG_OK,
            ends=rows,
        )  # fmt: skip
        if self.run_dialog(dlg) == QDialog.DialogCode.Accepted and dlg.end():
            self.ctl.unplug(dlg.end())

    def _show_other_object(self, object_id: str) -> bool:
        """The things a finding can name that are not on the diagram or in a harness: a part (in
        Devices) and an engineering value file (its window). True when it went somewhere."""
        p = self.ctl.project
        if object_id in p.parts:
            self.go_to("devices")
            self.devices_view.select_part(object_id)
            return True
        if object_id in p.config:
            self.checks_panel.open_config(object_id)
            return True
        return False

    def open_commands(self) -> None:
        """Ctrl+K: the command palette, a non-modal overlay over the window (Ctrl+K again, Esc, a
        click elsewhere or any other move of the keyboard closes it)."""
        if self.command_palette is not None and self.command_palette.isVisible():
            self.command_palette.dismiss()
            return
        if self.command_palette is not None:
            self.command_palette.deleteLater()
        self.command_palette = CommandPalette(self, self.palette_entries())
        self.command_palette.open()

    def palette_entries(self) -> list[PaletteEntry]:
        """Everything Ctrl+K can do: every enabled action of the window with its shortcut
        (Generate, Check, Export, Release, Revise, imports, tabs, Reset layout ...), adding
        units and connecting with a type, and going to any harness, unit or interface."""
        e: list[PaletteEntry] = []
        for act in self.actions():
            if act.text() and act.isEnabled() and act.objectName().startswith(("act-", "menu-")):
                hint = act.shortcut().toString()
                e.append(PaletteEntry(act.text().replace("&", ""), act.trigger, hint))
        for tid, tpl in edit.TEMPLATES.items():
            e.append(
                PaletteEntry(f"{strings.ADD_UNIT_PREFIX} {tpl.label}", partial(self._add_unit, tid))
            )
        if not self.ctl.read_only:  # ground equipment (design of 5.5.0, part E)
            e.append(PaletteEntry(strings.A_ADD_GROUND_PALETTE, self.add_ground_flow))
        if not self.ctl.read_only:  # the devices of the project's libraries (D-240)
            for dev in self.library_devices():
                text = strings.FROM_LIBRARY_ENTRY.format(id=dev.unit_id, name=dev.name)
                e.append(
                    PaletteEntry(
                        f"{strings.FROM_LIBRARY_PALETTE} {text}",
                        partial(self.add_library_device_flow, dev.unit_id),
                    )
                )
        for tid, t in sorted(self.ctl.project.interface_types.items()):
            e.append(
                PaletteEntry(
                    f"{strings.CONNECT_PREFIX} {t.name}", partial(self._toggle_connect, tid)
                )
            )
        for hid, h in sorted(self.ctl.project.harnesses.items()):
            e.append(
                PaletteEntry(
                    f"{strings.A_GO_HARNESS_ID} {hid} ({h.name})", partial(self._go_to_harness, hid)
                )
            )
        for uid, u in sorted(self.ctl.project.units.items()):
            e.append(
                PaletteEntry(
                    f"{strings.GO_TO_UNIT} {uid} ({u.name})", partial(self.show_object, uid)
                )
            )
        for iid, i in sorted(self.ctl.project.interfaces.items()):
            e.append(
                PaletteEntry(
                    f"{strings.GO_TO_INTERFACE} {iid} ({i.name})", partial(self.show_object, iid)
                )
            )
        return e + self.palette_entries_extra

    def _go_to_harness(self, hid: str) -> None:
        self.show_harness_view()
        select_harness = getattr(self.harness_target(), "select_harness", None)
        if select_harness is not None:
            select_harness(hid)

    def glossary_flow(self) -> None:
        self.run_dialog(GlossaryDialog(self))

    def extensions_flow(self) -> None:
        """Help > Extensions: the declarative files and Python plug-ins of the open project, and
        the way to trust a plug-in (D-191 (5))."""
        self.run_dialog(ExtensionsDialog(self, self.theme, self.ctl))

    def assumptions_flow(self) -> None:
        """Help > Assumptions: what the tool assumes for the open project (D-191)."""
        self.run_dialog(
            AssumptionsDialog(
                self, self.theme, self.ctl.project, change_settings=self.all_settings_flow
            )
        )

    def history_flow(self) -> None:
        """Help > Change history: the journal of the open project, read-only, with a filter."""
        self.run_dialog(
            JournalDialog(self, self.theme, self.ctl.project, start_journal=self._start_journal)
        )

    def _start_journal(self) -> bool:
        """Start the journal of the open project and save it (the button of the History window)."""
        if self.ctl.read_only:
            return False
        try:
            if not self.ctl.start_journal():
                return False
        except (HarnessError, OSError) as exc:
            self._error(str(exc))
            return False
        self.toasts.show_message(strings.JOURNAL_STARTED, None)
        return True

    def about_flow(self) -> None:
        """About is a section of Settings, not a message box."""
        self.set_area("settings")
        self.settings_page.show_section("about")

    def issues_flow(self) -> None:
        r = self._last_issues
        dlg = IssuesDialog(self, r, self.ctl.project.recovered)
        dlg.saveCopyRequested.connect(self.save_as_flow)
        self.run_dialog(dlg)

    _last_issues: list = []  # type: ignore[type-arg]

    def sample_flow(self) -> None:
        if not self._confirm_discard():
            return
        self.ctl.open_sample()
        self._open_for_role()

    # ---- files ------------------------------------------------------------------------------
    def _ask_folder(self, title: str) -> str | None:
        path = QFileDialog.getExistingDirectory(self, title)
        return path or None

    def _ask_text(self, title: str, label: str, default: str) -> str | None:
        dlg = QInputDialog(self)  # (not the static getText: that one is modal)
        dlg.setWindowTitle(title)
        dlg.setLabelText(label)
        dlg.setTextValue(default)
        ok = self.run_dialog(dlg) == QDialog.DialogCode.Accepted
        text = dlg.textValue()
        return text if ok and text.strip() else None

    def _ask_choice(self, title: str, text: str, buttons: list[str]) -> int:
        box = QMessageBox(self)
        box.setWindowTitle(title)
        box.setText(text)
        created = [box.addButton(b, QMessageBox.ButtonRole.ActionRole) for b in buttons]
        run_dialog(box)  # (the answer is needed: it waits, but moves on its own)
        clicked = box.clickedButton()
        return created.index(clicked) if clicked in created else len(buttons) - 1

    def _ask_upgrade(self, old: int, new: int) -> str:
        dlg = UpgradeDialog(self, old, new)
        self.run_dialog(dlg)
        return dlg.choice

    def _confirm_discard(self) -> bool:
        if not self.ctl.dirty:
            return True
        choice = self.ask_choice(
            strings.UNSAVED_TITLE,
            strings.UNSAVED_BODY,
            [strings.SAVE, strings.DISCARD, strings.CANCEL],
        )
        if choice == 0:
            return self.save_flow()
        if choice == 1:  # an explicit "discard": the recovery journal must not offer it again
            self.ctl.discard_journal()
            return True
        return False

    def new_project_flow(self) -> None:
        if not self._confirm_discard():
            return
        self._new_project_dialog(None)

    def new_from_example_flow(self) -> None:
        """Start from a bundled example (the same ones as `harness-design-studio new --template`): the same
        dialog, with the first example ticked."""
        from harness_design_studio.core import templates

        if not self._confirm_discard():
            return
        self._new_project_dialog(
            next((t.name for t in templates.in_group(templates.START) if t.name != BLANK), None)
        )

    def new_from_feature_example_flow(self) -> None:
        """The same dialog with the first feature example chosen (Home's line of the feature
        examples, design of 5.1.0 section 6)."""
        from harness_design_studio.core import templates

        if not self._confirm_discard():
            return
        first = next(iter(templates.in_group(templates.FEATURE)), None)
        self._new_project_dialog(first.name if first is not None else None)

    def _new_project_dialog(self, template: str | None) -> None:
        """One dialog for folder, name and starting point (SH-18), then create and open it."""
        dlg = NewProjectDialog(
            self.theme,
            self,
            ask_folder=self.ask_folder,
            template=template or "blank",
        )
        if self.run_dialog(dlg) != QDialog.DialogCode.Accepted:
            return
        request = dlg.request()
        if request is None:
            return
        self._create_project(request)

    def _create_project(self, request: NewProjectRequest) -> None:
        from harness_design_studio.core import templates

        folder = request.folder
        try:
            if request.is_blank:
                self.ctl.new_project(folder, request.name)
            else:
                templates.create_project(folder, request.template, request.name, journal=True)
        except (HarnessError, OSError, ValidationError) as exc:
            self._error(self._explain(exc, folder))
            return
        if not request.is_blank and not self.open_project(folder):
            return
        self._open_for_role()
        self._last_issues = []

    def open_flow(self) -> None:
        folder = self.ask_folder(strings.OPEN_FOLDER)
        if not folder:
            return
        if self._is_open_here(Path(folder)):  # nothing to replace, so nothing to discard
            self.toasts.show_message(strings.ALREADY_OPEN, None)
            return
        if self._confirm_discard():
            self.open_project(Path(folder))

    def _is_open_here(self, folder: Path) -> bool:
        root = self.ctl.root
        try:
            return root is not None and folder.exists() and root.samefile(folder)
        except OSError:
            return False

    def open_project(self, folder: Path, *, again: bool = False) -> bool:
        """`again=True`: the project open now (read-only, in an older format) is opened anew."""
        if not again and self._is_open_here(folder):
            self.toasts.show_message(strings.ALREADY_OPEN, None)
            return True
        older = format_of(folder)
        upgrade_now = open_old_read_only = False
        if older is not None and older < current_version():
            answer = self.ask_upgrade(older, current_version())
            if answer == "cancel":
                return False
            upgrade_now, open_old_read_only = answer == "upgrade", answer == "read_only"
        self._save_project_layout()  # the project that is open now keeps its panels
        try:
            result = self.ctl.open_path(folder, read_only=open_old_read_only, upgrade=upgrade_now)
        except OSError as exc:
            self._error(self._explain(exc, folder))
            return False
        except UpgradeError as exc:
            self._error(strings.UPGRADE_FAILED.format(exc))
            return False
        except ProjectLockedError:
            choice = self.ask_choice(
                strings.LOCKED_TITLE, strings.LOCKED_BODY, [strings.OPEN_READ_ONLY, strings.CANCEL]
            )
            if choice != 0:
                return False
            try:
                result = self.ctl.open_path(folder, read_only=True)
            except HarnessError as exc:
                self._error(str(exc))
                return False
        except HarnessError as exc:
            self._error(str(exc))
            return False
        self._last_issues = result.issues
        self._leave_landing()  # before the project's own layout is put back
        self._restore_project_layout()
        self._open_for_role()
        if self.ctl.open_note and not (
            self.ctl.read_only and self.ctl.open_note == self.ctl.read_only_banner
        ):  # (the banner says it already, and stays)
            self.toasts.show_message(self.ctl.open_note, None, 10000)
        if self.ctl.upgraded is not None:
            done = self.ctl.upgraded
            self.toasts.show_message(
                strings.UPGRADED.format(
                    old=done.from_version, new=done.to_version, backup=done.backup
                )
                + (
                    strings.UPGRADED_EXPORT_AGAIN.format(old=done.outputs_version)
                    if done.outputs_version
                    else ""
                ),
                None,
                10000,
            )
        if self.ctl.journal_available():
            choice = self.ask_choice(
                strings.RESTORE_TITLE,
                strings.RESTORE_BODY_CHANGED
                if self.ctl.journal_base_changed()
                else strings.RESTORE_BODY,
                [strings.RESTORE, strings.DISCARD_CHANGES],
            )
            if choice == 0:
                if not self.ctl.restore_journal():
                    self.toasts.show_message(strings.RESTORE_FAILED, None, 8000)
            else:
                self.ctl.discard_journal()
        if result.has_errors and not self.ctl.project.recovered:
            self.toasts.show_message(strings.PROJECT_HAS_ERRORS, None, 8000)
        # a Python plug-in the project enables but this computer does not trust yet: name the code
        if ask_to_trust_enabled(self, self.theme, self.ctl, self.run_dialog):
            self.toasts.show_message(strings.EXT_TRUSTED_NOW, None, 4000)
        # the project's device libraries, read in a helper thread: a notice when one has a newer
        # version of a device of the project (it never applies anything; D-240)
        self.alerts.clear("library")
        self.libraries_changed(notice=True)
        return True

    def save_flow(self) -> bool:
        try:
            self.ctl.save()
        except NeedSaveAs:
            return self.save_as_flow()
        except (HarnessError, OSError, ValueError) as exc:
            self._on_save_error(exc)
            return False
        self.toasts.show_message(strings.SAVED, None, 2500)
        return True

    def save_as_flow(self, title: str | None = None) -> bool:
        folder = self.ask_folder(title or strings.SAVE_AS_FOLDER)
        if not folder:
            return False
        try:
            notes = self.ctl.save_as(Path(folder))
        except (HarnessError, OSError, ValueError) as exc:
            self._error(self._explain(exc, folder))
            return False
        self.toasts.show_message(" ".join([strings.SAVED, *notes]), None, 8000 if notes else 2500)
        self.libraries_changed()  # device-libraries.json came along, its paths rewritten
        return True

    def _on_save_error(self, exc: Exception) -> None:
        self._error(self._explain(exc, None))

    @staticmethod
    def _explain(exc: Exception, folder: str | Path | None) -> str:
        """An error as a sentence a person can act on (never a Python message)."""
        if isinstance(exc, HarnessError):
            return str(exc)
        if isinstance(exc, ValidationError):  # for example a project name that is too long
            return _plain(exc)
        if isinstance(exc, ValueError):  # for example a lone surrogate that cannot be encoded
            return strings.SAVE_BAD_TEXT
        where = f" in {folder}" if folder else ""
        reason = getattr(exc, "strerror", None) or strings.FOLDER_UNUSABLE
        return strings.FILE_ERROR.format(where=where, reason=reason)

    def _error(self, text: str) -> None:
        self.toasts.show_message(text, None, 10000)

    def check_disk(self) -> None:
        """Offer a safe reload when the project files changed outside the tool (e.g. a Git pull)."""
        if not self.ctl.disk_changed():
            return
        choice = self.ask_choice(
            strings.CHANGED_TITLE, strings.CHANGED_BODY, [strings.RELOAD, strings.KEEP_MINE]
        )
        if choice == 0:
            try:
                result = self.ctl.reload()
            except (HarnessError, OSError) as exc:  # for example the folder was deleted
                self.ctl.keep_mine()  # do not ask again about these files
                self._error(strings.RELOAD_FAILED.format(self._explain(exc, self.ctl.root)))
                return
            if result is not None:
                self._last_issues = result.issues
        else:
            self.ctl.keep_mine()  # the box closing re-activates the window: do not ask again
            self.toasts.show_message(strings.KEEP_MINE_NOTE, None, 8000)

    def event(self, event: QEvent) -> bool:
        if event.type() == QEvent.Type.WindowActivate:
            QTimer.singleShot(0, self.check_disk)
        return super().event(event)

    def closeEvent(self, event: QCloseEvent) -> None:
        if not self._confirm_discard():
            event.ignore()
            return
        if self.library_window is not None:
            self.library_window.close()  # keeps its own size and place, ends its helper thread
        self.library_links.wait(500)  # (a thread must not outlive the window that started it)
        self.ctl.release()
        self._save_settings()
        event.accept()

    # ---- settings, theme, scale -----------------------------------------------------------------
    def _restore_settings(self) -> None:
        # `project/last`, the folder of the project open when the program was closed (1.17 and
        # before; it was opened again at the next start), is read by nothing now: removed (D-223)
        if self.settings.contains(LEGACY_LAST_PROJECT):
            self.settings.remove(LEGACY_LAST_PROJECT)
        saved_theme = str(self.settings.value("ui/theme", "system"))
        mode_name = saved_theme if saved_theme in MODES else "system"  # default: the OS scheme
        saved_scale = self.settings.value("ui/scale")
        if saved_scale is None:  # never chosen: follow the screen (a 4K screen gets 200 %)
            scale = self._screen_scale()
        else:
            try:  # a hand-edited settings file must not stop the editor from starting
                scale = int(str(saved_scale))
            except ValueError:
                scale = 100
        if scale not in self.scale_actions:
            scale = 100
        mode = str(self.settings.value("ui/mode", "guided"))
        self.act_quick.setChecked(
            bool(self.settings.value("ui/workbench", self.workbench_default, bool))
        )
        self._restore_role()
        snap = bool(self.settings.value("ui/snap", True, bool))
        self.act_snap.setChecked(snap)
        self.view.set_snap(snap)
        labels = bool(self.settings.value("ui/labels", False, bool))
        self.act_labels.setChecked(labels)
        self.view.dscene.show_all_labels = labels
        ends = bool(self.settings.value("ui/connection_ends", False, bool))
        self.act_connection_ends.setChecked(ends)
        self.view.set_connection_ends(ends)
        reduce = bool(self.settings.value("ui/reduce_motion", False, bool))
        self.act_reduce_motion.setChecked(reduce)
        self.theme.set_reduce_motion(reduce)
        self.scale_actions[scale].setChecked(True)
        app = QApplication.instance()
        if isinstance(app, QApplication):
            self.theme.apply(app, mode_name, scale / 100)
        else:
            self.theme.mode = mode_name
        self._sync_theme_actions()
        self.theme.changed.connect(self._sync_theme_actions)
        self.ctl.set_mode(mode if mode in ("guided", "expert") else "guided")
        for toggled in (
            self.act_snap,
            self.act_labels,
            self.act_connection_ends,
            self.act_reduce_motion,
            self.act_problem_notices,
            self.act_quick,
        ):
            toggled.toggled.connect(lambda _on=False: self._sync_settings_page())
        self.act_role_systems.toggled.connect(lambda _on=False: self._sync_settings_page())
        self.theme.changed.connect(self._sync_settings_page)
        self._sync_settings_page()
        geo = self.settings.value("ui/geometry")
        try:
            restored = isinstance(geo, QByteArray) and self.restoreGeometry(geo)
        except TypeError:
            restored = False
        if not restored:
            self.resize(self._first_size())
        self._load_role_layout(initial=True)  # minimap, legend and docks of the role

    def _screen_scale(self) -> int:
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            return 100
        return auto_scale(screen.size().height(), screen.devicePixelRatio())

    def _first_size(self) -> QSize:
        """The window size when none was saved: 1360 x 860 at 100 %, scaled, and never more than
        the screen has room for."""
        want = QSize(self.theme.px(1360), self.theme.px(860))
        screen = QGuiApplication.primaryScreen()
        if screen is not None:
            room = screen.availableGeometry().size()
            if room.width() >= 1000 and room.height() >= 600:
                want = want.boundedTo(room)
        return want

    def _save_settings(self) -> None:
        """The window's own settings: its size and place, the panels of the role and of the open
        project. Never which project was open (the program starts on Home, D-223)."""
        self.settings.setValue("ui/geometry", self.saveGeometry())
        if not self._landing:  # (on the landing page the panels are put away: keep what is stored)
            self.settings.setValue(self._wkey("ui/state"), self.saveState(STATE_VERSION))
        self._save_project_layout()

    def _layout_group(self) -> str | None:
        """The settings group of this project's layout: the project folder, hashed (a path is not
        a safe key). None for a project that has no folder yet."""
        root = self.ctl.root
        if root is None:
            return None
        return "layout/" + hashlib.sha256(str(root).encode("utf-8")).hexdigest()[:12]

    def _save_project_layout(self) -> None:
        """The panels, the open area and the view, remembered per project (the window's own
        size is global). Nothing is written into the project."""
        group = self._layout_group()
        if group is None:
            return
        names = self.main_tabs.names()
        i = self.main_tabs.currentIndex()
        self.settings.setValue(self._wkey(f"{group}/state"), self.saveState(STATE_VERSION))
        self.settings.setValue(self._wkey(f"{group}/area"), self._area)
        self.settings.setValue(self._wkey(f"{group}/tab"), names[i] if 0 <= i < len(names) else "")
        self.settings.setValue(self._wkey(f"{group}/rail"), self.rail.collapsed)

    def _restore_project_layout(self, *, with_area: bool = True) -> None:
        """The panels, the open area and the rail of this project in the role that is open
        (`with_area` False: the panels only, for a switch of role, which leaves the page)."""
        group = self._layout_group()
        if group is None or not self.settings.contains(self._wkey(f"{group}/area")):
            return
        state = self.settings.value(self._wkey(f"{group}/state"))
        try:  # a layout from a version with other docks is ignored
            if isinstance(state, QByteArray):
                self.restoreState(state, STATE_VERSION)
        except TypeError:
            pass
        self._sync_panels_action()
        if not with_area:
            return
        self.rail.set_collapsed(bool(self.settings.value(self._wkey(f"{group}/rail"), False, bool)))
        area = str(self.settings.value(self._wkey(f"{group}/area"), areas.DEFAULT))
        tab = str(self.settings.value(self._wkey(f"{group}/tab"), "")) or None
        if area in areas.KEYS:
            self._show_area(area, tab=tab if tab in self.main_tabs.names() else None)

    def reset_layout(self) -> None:
        """View > Reset layout: the panels back where they start, the saved layout forgotten."""
        self.settings.remove(self._wkey("ui/state"))
        self._have_saved_state = False
        self.restoreState(self._default_state, STATE_VERSION)
        for dock in (self.dock_left, self.dock_right):
            dock.setFloating(False)
        if self.role == SYSTEMS:
            self._close_panels()
        self.main_tabs.show_slot("diagram")
        self._layout_class = None
        self.auto_layout()

    # ---- panels: F6 cycles through the diagram, the project panel, the inspector and the bottom ------
    def _panes(self) -> list[tuple[str, QWidget, QWidget]]:
        """(name, the area, what to show or focus) of every panel that is on screen now."""
        panes: list[tuple[str, QWidget, QWidget]] = [
            (strings.PANE_CANVAS, self.main_tabs, self.main_tabs.currentWidget())
        ]
        for name, dock, tabs in (
            (strings.PANE_TREE, self.dock_left, self.left_tabs),
            (strings.PANE_INSPECTOR, self.dock_right, self.side_tabs),
        ):
            if dock.isVisibleTo(self):
                panes.append((name, dock, tabs.currentWidget()))
        if self.dock_problems.isVisibleTo(self):
            panes.append((strings.PANE_PROBLEMS, self.dock_problems, self.problems_list))
        return panes

    @staticmethod
    def _first_focusable(root: QWidget) -> QWidget | None:
        """The first widget inside `root` that the Tab key reaches (root itself if it takes focus)."""
        tab = Qt.FocusPolicy.TabFocus
        if root.focusPolicy() & tab and root.isEnabled():
            return root
        w = root.nextInFocusChain()
        for _ in range(2000):
            if w is None or w is root:
                break
            if (
                root.isAncestorOf(w)
                and w.isVisibleTo(root)
                and w.isEnabled()
                and w.focusPolicy() & tab
            ):
                return w
            w = w.nextInFocusChain()
        return None

    def pane_of_focus(self) -> int:
        """Index in `_panes()` of the panel that holds the keyboard focus (the last one used when
        the focus is on something else, e.g. a menu)."""
        fw = QApplication.focusWidget()
        panes = self._panes()
        if fw is not None:
            for i, (_n, area, _w) in enumerate(panes):
                if area is fw or area.isAncestorOf(fw):
                    return i
        return min(self._pane, len(panes) - 1)

    def cycle_panes(self, step: int = 1) -> str:
        """F6 / Shift+F6: move the keyboard focus to the next / previous panel. Returns its name."""
        panes = self._panes()
        for k in range(1, len(panes) + 1):
            i = (self.pane_of_focus() + step * k) % len(panes)
            name, _area, content = panes[i]
            target = self.view if content is self.diagram_page else self._first_focusable(content)
            if target is None:
                continue
            target.setFocus(Qt.FocusReason.TabFocusReason)
            self._pane = i
            self.statusBar().showMessage(strings.PANE_FOCUSED.format(name), 2000)
            return name
        return ""

    def _focus_changed(self, _old: object, new: object) -> None:
        if isinstance(new, QWidget) and self.isAncestorOf(new):
            for i, (_n, area, _w) in enumerate(self._panes()):
                if area is new or area.isAncestorOf(new):
                    self._pane = i
                    return

    def _toggle_minimap(self) -> None:
        self.view.set_minimap_wanted(self.act_minimap.isChecked() and not self.quick_on())
        self.settings.setValue(self._wkey("ui/minimap"), self.act_minimap.isChecked())

    def _toggle_legend(self) -> None:
        self.view.set_legend_wanted(self.act_legend.isChecked() and not self.quick_on())
        self.settings.setValue(self._wkey("ui/legend"), self.act_legend.isChecked())

    def problem_notices_on(self) -> bool:
        """Whether the notices nobody asked for are shown (View > Show problem notices): the
        Problems button and its count, the count on the inspector tab, the status chip of the top
        bar, the chips and badges of the diagram, the pending-values link and the out-of-date
        banner. The Check button, the Checks area, the Problems panel and the banners that say why
        something cannot be done never look at it. Quick mode forces them off (the person's own
        choice stays stored and comes back when Quick mode is turned off)."""
        return self.act_problem_notices.isChecked() and not self.quick_on()

    def quick_on(self) -> bool:
        """Whether the Workbench is on (View > Workbench, the Full tool button, Settings; it took
        the place of Quick mode in 5.4.0, D-278). It is the default for everyone, stored as
        `ui/workbench` and not per role. It changes what the window shows and what Connect and Add
        device ask; never a project file, the model hash or a written output."""
        return self.act_quick.isChecked()

    def show_harness_editor(self, harness_id: str | None = None) -> None:
        """The Pin to pin tab of the Model area, on this harness (design of 5.4.0, part D1)."""
        if harness_id is not None:
            self.harness_editor.show_harness(harness_id)
        self._show_area("model", tab="wiring")
        self.harness_editor.fit()

    def workbench_on(self) -> bool:
        return self.quick_on()

    def _build_workbench_bar(self) -> None:
        """The Workbench's buttons in the top bar (Add device, Wire; Export is the bar's Export
        diagram for now) and its four short menus (design of 5.4.0, 4.1)."""
        self.act_wire = QAction(strings.WB_WIRE, self)
        self.act_wire.setObjectName("wb-wire")
        self.act_wire.setToolTip(strings.WB_WIRE_TIP)
        self.act_wire.triggered.connect(lambda _c=False: self.ctl.begin_link())
        self.wb_add_btn = QPushButton(strings.WB_ADD_DEVICE)
        self.wb_add_btn.setObjectName("wb-add-device")
        self.wb_add_btn.setToolTip(strings.WB_ADD_DEVICE_TIP)
        self.wb_add_btn.clicked.connect(lambda _c=False: self.act_add_device.trigger())
        self.wb_harness_btn = QPushButton(strings.WB_NEW_HARNESS)
        self.wb_harness_btn.setObjectName("wb-new-harness")
        self.wb_harness_btn.setToolTip(strings.WB_NEW_HARNESS_TIP)
        self.wb_harness_btn.clicked.connect(lambda _c=False: self.act_new_harness.trigger())
        self.wb_wire_btn = QPushButton(strings.WB_WIRE)
        self.wb_wire_btn.setObjectName("wb-wire")
        self.wb_wire_btn.setToolTip(strings.WB_WIRE_TIP)
        self.wb_wire_btn.clicked.connect(lambda _c=False: self.act_wire.trigger())
        self.wb_buttons = (self.wb_add_btn, self.wb_harness_btn, self.wb_wire_btn)
        self.view.newHarnessRequested.connect(self.act_new_harness.trigger)
        for button in self.wb_buttons:
            button.setVisible(False)
            self.topbar.add_work(button)
        mb = self.menuBar()
        self._full_menus = list(mb.actions())
        groups = (
            (strings.M_FILE, "file", (
                self.act_new, self.act_open, self.act_sample, None, self.act_save,
                self.act_save_as, None, self.act_export, self.act_export_diagram, None,
                self.act_quit,
            )),
            (strings.M_EDIT, "edit", (
                self.act_undo, self.act_redo, None, self.act_add_device, self.act_new_harness,
                self.act_wire,
                self.act_delete, self.act_select_all,
            )),
            (strings.M_VIEW, "view", (
                self.act_quick, None, self.act_zoom_in, self.act_zoom_out, self.act_fit, None,
                self.act_dark,
            )),
            (strings.M_HELP, "help", (self.act_guide, self.act_commands, self.act_about)),
        )  # fmt: skip
        self._workbench_menus: list[QAction] = []
        for title, key, entries in groups:
            menu = QMenu(title, self)
            menu.setObjectName(f"menu-wb-{key}")
            menu.setToolTipsVisible(True)
            for act in entries:
                if act is None:
                    menu.addSeparator()
                else:
                    menu.addAction(act)
            self._workbench_menus.append(menu.menuAction())

    def _apply_workbench_menus(self, on: bool) -> None:
        mb = self.menuBar()
        want = self._workbench_menus if on else self._full_menus
        if mb.actions() == want:
            return
        for act in list(mb.actions()):
            mb.removeAction(act)
        for act in want:
            mb.addAction(act)

    def _apply_workbench(self, on: bool) -> None:
        """What the Workbench takes away besides the rail and the top bar of Quick mode (design of
        5.4.0, 4.1): the role button, Guided and Expert, the redundant copy, the diagram filter,
        the legend, the map, the zone columns, the groups of the project tree other than Devices
        and Harnesses, the Device list and Interfaces tabs, the Why and Problems tabs, the
        inspector's chain, zone, subsystem and kind, the offline label, and all menus but four
        short ones. Each is a visibility, so the full tool comes back exactly as it was."""
        self.quick_btn.setText(strings.QUICK_INDICATOR if on else strings.WORKBENCH_INDICATOR)
        self.quick_btn.setToolTip(
            strings.QUICK_INDICATOR_TIP if on else strings.WORKBENCH_INDICATOR_TIP
        )
        self.quick_btn.setChecked(on)
        for button in self.wb_buttons:
            button.setVisible(on)
        self.role_btn.setVisible(not on)
        self.redundant_btn.setVisible(not on)
        self.filter_combo.setVisible(not on)
        if on:
            self.filter_value.setVisible(False)
        self.view.set_legend_wanted(self.act_legend.isChecked() and not on)
        self.view.set_minimap_wanted(self.act_minimap.isChecked() and not on)
        self.view.set_workbench(on)
        self.tool_select.setVisible(not on)  # (Wire in the top bar; Esc goes back to selecting)
        self.tool_connect.setVisible(not on)
        self.jobs.setVisible(not on)
        self.props.set_workbench(on)
        self.left_tabs.set_filter(["tree"] if on else None)  # (one tab left: no bar)
        if on and self.left_tabs.currentIndex() != self.left_tabs.index_of("tree"):
            self.left_tabs.setCurrentIndex(self.left_tabs.index_of("tree"))
        tabs = self.inspector.tabs
        for i in range(1, tabs.count()):
            tabs.setTabVisible(i, not on)
        if on:
            tabs.setCurrentIndex(0)
        tabs.tabBar().setVisible(not on)
        self.offline.setVisible(not on)
        self._apply_workbench_menus(on)

    def _toggle_quick(self) -> None:
        on = self.quick_on()
        self.settings.setValue("ui/workbench", on)
        if on:
            if self._area == "next":  # (a page Quick mode does not list: to the diagram, and back)
                self._quick_left_next = True
                self._show_area("model")
        elif self._quick_left_next:
            self._quick_left_next = False
            if self._area == "model":
                self._show_area("next")
        self._apply_quick()

    def _apply_quick(self) -> None:
        """Show Quick mode, or take it away again: the rail lists the Model, Home and Settings
        (the open area stays listed), the top bar keeps one Export diagram button, the problem
        notices are forced off. Called at the end of `_apply_role` and on a toggle; each part is a
        visibility or a state, so turning it off restores the layout of the role exactly."""
        quick = self.quick_on()
        self.rail.set_hidden(areas.hidden_in(self.role, quick))
        self.topbar.set_quick(quick)
        self._apply_workbench(quick)
        self.mode_guided.setVisible(not quick)
        self.mode_expert.setVisible(not quick)
        self.act_problem_notices.setEnabled(not quick)
        self.act_problem_notices.setToolTip(
            strings.A_PROBLEM_NOTICES_QUICK_TIP if quick else strings.A_PROBLEM_NOTICES_TIP
        )
        self.project_tree.set_quick(quick)  # (no "N pending" chips)
        self._update_jobs()  # (and no automatic "Checking the design rules" progress)
        self._apply_problem_notices()
        self._update_banner()
        self._sync_settings_page()

    def _load_problem_notices(self) -> None:
        """The value of the open role: stored under its own key, on for the Electrical / AIT
        engineer and off for the Systems engineer until the person says otherwise."""
        wanted = bool(
            self.settings.value(self._wkey("ui/problem_notices"), self.role != SYSTEMS, bool)
        )
        self.act_problem_notices.setChecked(wanted)
        self._apply_problem_notices()

    def _toggle_problem_notices(self) -> None:
        self.settings.setValue(self._wkey("ui/problem_notices"), self.problem_notices_on())
        self._apply_problem_notices()

    def _apply_problem_notices(self) -> None:
        """Show or hide every unrequested notice at once: a visibility change on each, one repaint
        of the diagram's marks that changed (no rebuild of the scene)."""
        on = self.problem_notices_on()
        self.problems_btn.setVisible(on)
        self.pending_link.set_suppressed(not on)
        self.topbar.set_notices(on)
        self.inspector.set_problem_counts(on)
        self.view.set_problem_notices(on)
        self._update_alerts(self.shell_status(compute=False))
        self._sync_settings_page()

    def _toggle_snap(self) -> None:
        self.view.set_snap(self.act_snap.isChecked())
        self.settings.setValue("ui/snap", self.act_snap.isChecked())

    def _toggle_labels(self) -> None:
        self.view.dscene.show_all_labels = self.act_labels.isChecked()
        self.settings.setValue("ui/labels", self.act_labels.isChecked())
        self.view.viewport().update()

    def _toggle_connection_ends(self) -> None:
        self.view.set_connection_ends(self.act_connection_ends.isChecked())
        self.settings.setValue("ui/connection_ends", self.act_connection_ends.isChecked())

    def _toggle_reduce_motion(self) -> None:
        self.theme.set_reduce_motion(self.act_reduce_motion.isChecked())
        self.settings.setValue("ui/reduce_motion", self.act_reduce_motion.isChecked())

    @staticmethod
    def _set_checked(act: QAction, on: bool) -> None:
        """Make a checkable action `on` through its own handler (a menu click would do the same)."""
        if act.isChecked() != on:
            act.trigger()

    def _sync_settings_page(self) -> None:
        self.settings_page.sync(
            theme_mode=self.theme.mode,
            scale=round(self.theme.scale * 100),
            mode=self.ctl.mode,
            role=self.role,
            reduce_motion=self.act_reduce_motion.isChecked(),
            snap=self.act_snap.isChecked(),
            labels=self.act_labels.isChecked(),
            connection_ends=self.act_connection_ends.isChecked(),
            problem_notices=self.act_problem_notices.isChecked(),
            quick=self.quick_on(),
        )
        self.settings_page.show_library_folder(self.library_folder())
        self._show_project_libraries()
        self._show_segmentation()
        self._show_plan_settings()

    def shortcut_rows(self) -> list[tuple[str, str]]:
        """Every action of the window that has a key: (name, key), by name."""
        rows = {
            (
                act.text().replace("&", ""),
                act.shortcut().toString(QKeySequence.SequenceFormat.NativeText),
            )
            for act in self.actions()
            if act.text() and not act.shortcut().isEmpty()
        }
        return sorted(rows, key=lambda r: (r[0].lower(), r[1]))

    def _sync_theme_actions(self) -> None:
        """Keep the Theme menu and the dark-theme toggle in step with the theme (also when the
        operating system changes its scheme while the mode is "system")."""
        self.theme_actions[self.theme.mode].setChecked(True)
        self.act_dark.setChecked(self.theme.name == "dark")

    def set_theme_mode(self, mode: str) -> None:
        """Choose "system" (follow the OS), "light" or "dark"; stored as `ui/theme`."""
        if mode not in MODES:
            return
        app = QApplication.instance()
        if isinstance(app, QApplication):
            self.theme.apply(app, mode)
        else:
            self.theme.mode = mode
        self._sync_theme_actions()
        self.settings.setValue("ui/theme", mode)
        self.view.viewport().update()

    def _toggle_dark(self) -> None:
        self.set_theme_mode("dark" if self.act_dark.isChecked() else "light")

    def set_scale(self, pct: int) -> None:
        """Set the interface size. Qt makes every widget read the new style sheet (about a second
        with the window full of tables), so the pointer shows that the program is busy."""
        app = QApplication.instance()
        QGuiApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            if isinstance(app, QApplication):
                self.theme.apply(app, None, pct / 100)
            self.settings.setValue("ui/scale", pct)
            self.auto_layout()
        finally:
            QGuiApplication.restoreOverrideCursor()

    def _layout_class_now(self) -> tuple[bool, bool]:
        eff_w = self.width() / self.theme.scale
        return (eff_w >= WIDE_PX, eff_w >= MEDIUM_PX)

    def auto_layout(self) -> None:
        """At high UI scale or small windows, hide secondary panels so the diagram keeps room:
        narrow windows lose the side panels (the diagram never shares its height with a bottom
        panel any more). Called on first show, when the window crosses one of those widths, and
        when the scale changes."""
        scale = self.theme.scale
        wide, medium = self._layout_class = self._layout_class_now()
        if self.role == SYSTEMS:  # (it closes what no longer fits, never opens a panel)
            wide = wide and self._dock_shown(self.dock_right)
            medium = medium and self._dock_shown(self.dock_left)
        if self._landing:  # the landing page has no panels: they come back like this
            self._landing_docks[self.dock_right] = wide
            self._landing_docks[self.dock_left] = medium
        else:
            was = (self.dock_left.isVisibleTo(self), self.dock_right.isVisibleTo(self))
            self.dock_right.setVisible(wide)
            self.dock_left.setVisible(medium)
            now = (self.dock_left.isVisibleTo(self), self.dock_right.isVisibleTo(self))
            if was != now and (was[0] and not now[0] or was[1] and not now[1]):
                self.toasts.show_message(strings.PANELS_HIDDEN, None)  # never hide them silently
        self.interface_table.scale_factor = scale
        self.unit_table.scale_factor = scale
        self.dock_left.setMinimumWidth(self.theme.px(280))
        self.dock_right.setMinimumWidth(self.theme.px(260))
        self.resizeDocks([self.dock_left], [self.theme.px(280)], Qt.Orientation.Horizontal)

    def _dock_shown(self, dock: QDockWidget) -> bool:
        """Whether a panel is open, or (on the landing page) is open again when the page ends."""
        if self._landing:
            return self._landing_docks.get(dock, False)
        return dock.isVisibleTo(self)

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        if not self._shown:
            self._shown = True
            if self._have_saved_state:  # the person's own layout stands
                self._layout_class = self._layout_class_now()
            else:
                self.auto_layout()

    def resizeEvent(self, event: object) -> None:
        super().resizeEvent(event)  # type: ignore[arg-type]
        self.toasts.reposition()
        self.rail.set_compact(self.height() < self.theme.px(640))
        self._fit_status()
        if self.command_palette is not None and self.command_palette.isVisible():
            self.command_palette.reposition()
        if self._shown and self._layout_class_now() != self._layout_class:
            if self._have_saved_state:  # (a saved layout is kept; only a crossing is acted on)
                self._have_saved_state = False
            self.auto_layout()
