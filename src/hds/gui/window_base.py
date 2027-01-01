# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The state of the main window of the Workbench and what every part of it needs.

The main window (`hds.gui.main_window.MainWindow`) is built in layers, one class per module, each
on top of the one below it; a layer calls only itself and the layers below it:

    WindowBase       hds.gui.window_base      the state, the status bar message, errors, the
                                              Show box, the registry of the windows, undo/redo
    FileCommands     hds.gui.file_commands    new, open, save, Save As, close, locks, autosave
                                              and untitled copies, recent files, the config
    ProjectCommands  hds.gui.project_commands the project, its block diagram and the examples
    EditCommands     hds.gui.edit_commands    the edits of the harness (add, copy, cut, paste,
                                              group, delete, connect, undo, zoom)
    DialogCommands   hds.gui.dialog_commands  the windows of the menus (Check, Find, Export,
                                              Config, Types, Library, Devices, About, ...)
    WindowActions    hds.gui.window_actions   the actions, the menus and the toolbar
    MainWindow       hds.gui.main_window      the widgets, the signals, the state of the window

`WindowBase` names the widgets and the state that `MainWindow.__init__` makes, so that each
layer knows them. The settings of this module (`LOCK_FILES`, `documents_folder`) are read here
at the time of use: the GUI tests change them on this module."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from PySide6.QtCore import QEvent, QRect, QRectF, QSize, QStandardPaths, Qt, QTimer
from PySide6.QtGui import (
    QAction,
    QPainter,
    QPaintEvent,
    QResizeEvent,
    QUndoStack,
)
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QSplitter,
    QStackedWidget,
    QStatusBar,
    QStyle,
    QStyleOption,
    QTabWidget,
    QToolBar,
    QToolButton,
    QWidget,
)

from hds.connection_list import ViewCache
from hds.device_pins import ProjectPinsCache
from hds.files import FileLock
from hds.gui import strings as S
from hds.gui.a11y import announce, name_controls, status_hushed, status_said, text_changed
from hds.gui.block_editor import BlockEditor
from hds.gui.commands import DocStore
from hds.gui.dialogs import Dialog, MessageBox, config_line, undo_keys
from hds.gui.fill_count import window_busy, window_free
from hds.gui.go_to import GoToCache
from hds.gui.go_to_warm import GoToWarm
from hds.gui.graphviz_check import StartChecks
from hds.gui.harness_canvas import HarnessCanvas
from hds.gui.inspector import Inspector
from hds.gui.lookup import FilterOption, filter_options
from hds.gui.overview_view import OverviewView
from hds.gui.pin_matrix_tab import PinMatrixTab
from hds.gui.preview_pane import PreviewPane
from hds.gui.recent import RecentFiles
from hds.gui.start_card import StartCard
from hds.gui.status_fields import StatusFields
from hds.gui.system_tab import SystemTab
from hds.gui.theme import current_theme
from hds.gui.untitled import UntitledAutosave
from hds.gui.wires_table import WiresTable
from hds.vocabulary import Types

#: Write a lock file next to each open file. (The GUI tests switch it off for the shared fixtures.)
LOCK_FILES = True

#: The windows (keys of `MainWindow.dialogs`) whose buttons make harness changes: Ctrl+Z and
#: Ctrl+Shift+Z there undo and redo the harness (`MainWindow._harness_undo_keys`). The Pin table
#: and Check windows have these keys of their own. Types, Config and Standards are not here:
#: their changes are no harness edits, and Ctrl+Z there must not take one back unseen.
HARNESS_WINDOWS = frozenset(
    (
        "add_connector",
        "solder_joint",
        "connect",
        "connect_pins",
        "devices",
        "library",
        "change_register",
    )
)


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


class MessageBar(QStatusBar):
    """The status bar: a message too long for the room left of the fields (mode, selection,
    zoom) ends in "…" instead of running under them (VIS3-23); the tooltip has it whole.
    `currentMessage()` is the whole message."""

    LEFT = 6  # the margins of the message, as Qt draws it
    GAP = 8

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.messageChanged.connect(self.setToolTip)
        self.messageChanged.connect(self._announce)

    def showMessage(self, text: str, timeout: int | None = 0) -> None:
        """Show `text`; the same message again is said again too (HF7-24): a person who presses
        a key a second time because nothing seemed to happen hears the refusal once more. Qt
        sends `messageChanged` only for a new text."""
        same = bool(text) and text == self.currentMessage()
        super().showMessage(text, timeout or 0)
        if same and status_said():
            announce(self, text)

    def _announce(self, text: str) -> None:
        """A screen reader says each new message (a refusal, "wrote 7 files"): the status bar
        changes without the focus going there (A11Y-03)."""
        self.setAccessibleDescription(text)
        text_changed(self)
        if status_said():  # not when the window looked at says it already (A11Y3-04)
            announce(self, text)

    def message_rect(self) -> QRect:
        """Where the message is drawn: from the left edge to the first field that shows."""
        right = self.width() - self.LEFT
        for w in self.findChildren(QWidget, options=Qt.FindChildOption.FindDirectChildrenOnly):
            if w.isVisible() and w.width() > 0 and w.x() > self.LEFT:
                right = min(right, w.x() - self.GAP)
        return QRect(self.LEFT, 0, max(right - self.LEFT, 0), self.height())

    def shown_message(self) -> str:
        """The message as it is drawn: whole, or cut at the right with "…"."""
        rect = self.message_rect()
        return self.fontMetrics().elidedText(
            self.currentMessage(), Qt.TextElideMode.ElideRight, rect.width()
        )

    def paintEvent(self, event: QPaintEvent) -> None:
        if not self.currentMessage():
            super().paintEvent(event)
            return
        # as QStatusBar draws itself with a message (the panel, then the text), but the text
        # cut to its room
        painter = QPainter(self)
        opt = QStyleOption()
        opt.initFrom(self)
        self.style().drawPrimitive(QStyle.PrimitiveElement.PE_PanelStatusBar, opt, painter, self)
        painter.setPen(self.palette().windowText().color())
        painter.drawText(
            self.message_rect(),
            int(Qt.AlignmentFlag.AlignLeading | Qt.AlignmentFlag.AlignVCenter),
            self.shown_message(),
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


class TabCorner(QWidget):
    """The right end of the tab bar: the Show box on the Harness tab; Undo, Redo and Check on
    the System tab, where the toolbar of the Workbench steps aside (VIS10-02: the System tab
    stacked five bars above the diagram, and the toolbar held only the name of the harness,
    "Untitled" while none was open, beside Undo, Redo and Check). The actions are those of the
    toolbar and the menus, with their keys; nothing else moves and there is no new mode."""

    def __init__(self, filter_box: FilterBox, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.filter_box = filter_box
        self.tools = QWidget()
        self.tools.setObjectName("system_tools")
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        row.addWidget(filter_box)
        row.addWidget(self.tools)
        theme = current_theme()
        tools = QHBoxLayout(self.tools)
        tools.setContentsMargins(0, 0, theme.space(4), 0)
        tools.setSpacing(theme.space(4))
        self.tools.hide()

    def add_tool(self, action: QAction, with_text: bool, icon_size: QSize) -> QToolButton:
        """A flat button of `action` among the tools of the System tab: its icon, and its text
        too when `with_text` (Check), as on the toolbar. No focus stop of its own, as on the
        toolbar: the keys and the menus reach the actions."""
        button = QToolButton()
        button.setDefaultAction(action)
        button.setProperty("ghost", True)
        button.setAutoRaise(True)
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        button.setIconSize(icon_size)
        style = Qt.ToolButtonStyle.ToolButtonTextBesideIcon
        button.setToolButtonStyle(style if with_text else Qt.ToolButtonStyle.ToolButtonIconOnly)
        layout = self.tools.layout()
        assert layout is not None
        layout.addWidget(button)
        return button

    def buttons(self) -> list[QToolButton]:
        """The buttons of the tools of the System tab, left to right."""
        return self.tools.findChildren(QToolButton)

    def width_for(self, with_label: bool) -> int:
        """The width the corner needs: the tools of the System tab while they show, else the
        Show box (with its label or without)."""
        if self.tools.isVisibleTo(self):
            return self.tools.sizeHint().width()
        if self.filter_box.isVisibleTo(self):
            return self.filter_box.width_for(with_label)
        return 0


class Tabs(QTabWidget):
    """The tabs. They are at least as wide as the tab bar and the Show box (its choice at
    least) or the tools of the System tab at its right, so the corner never covers a tab (a
    large text size gives the Inspector more room)."""

    def minimumSizeHint(self) -> QSize:
        hint = super().minimumSizeHint()
        corner = self.cornerWidget(Qt.Corner.TopRightCorner)
        if corner is None or corner.isHidden():
            return hint
        width = corner.width_for(False) if isinstance(corner, (FilterBox, TabCorner)) else 0
        need = self.tabBar().sizeHint().width() + (width or corner.sizeHint().width())
        return QSize(max(hint.width(), need), hint.height())

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self.fit_corner()

    def fit_corner(self) -> None:
        """Show the label of the Show box when the tabs have room for it."""
        corner = self.cornerWidget(Qt.Corner.TopRightCorner)
        box = corner.filter_box if isinstance(corner, TabCorner) else corner
        if corner is not None and isinstance(box, FilterBox):
            room = self.width() - self.tabBar().sizeHint().width()
            fits = room >= box.width_for(True)
            if box.label.isVisibleTo(box) != fits:
                box.label.setVisible(fits)
                for w in (box, corner):  # the corner takes the new width of the box at once
                    layout = w.layout()
                    if layout is not None:
                        layout.invalidate()
                        layout.activate()
            if corner.isVisible() and corner.width() != corner.sizeHint().width():
                # the tabs place the box again at its new width (the Inspector came back
                # beside the start card and made the tabs narrower; the tools of the System
                # tab took the place of the Show box)
                QApplication.sendEvent(self, QEvent(QEvent.Type.LayoutRequest))


def documents_folder() -> Path:
    """The Documents folder of the person (their home folder when the system names none)."""
    where = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)
    return Path(where) if where else Path.home()


class WindowBase(QMainWindow):
    # the widgets and the state that MainWindow.__init__ makes; every layer uses them
    store: DocStore
    config_dir: Path | None
    _parts_kind: str | None  # the harness kind of `parts` and `roles`
    error_box: QMessageBox | None  # the last failed Open or Save (not modal)
    _message_fresh: bool  # a message of the action that runs now (see `_edited`)
    dialogs: dict[str, Dialog]
    # the project folder of a new harness made from the block diagram (R26), until it is saved
    new_folder: Path | None
    # the file that Save As suggests for a new harness made by an import, until it is saved
    save_hint: Path | None
    actions_: dict[str, QAction]
    lock: FileLock | None
    parts: dict[str, dict[str, object]]
    # the block types, models, interface types and harness kinds of the config folder
    types: Types
    types_problem: str | None  # why config/types.json cannot be read (UPG-09)
    config_problem: str | None  # why the config of the harness cannot be read (V645-R-06)
    session_ending: bool  # the questions of a session end are up (UPG-16)
    roles: dict[str, str]  # the reviewed role_map of naming.json (REQ-GUI-19)
    pin_words: Any  # direction words and pin table headings of naming.json (R104 TPL-05)
    recent: RecentFiles
    _git_path: Path | None
    _git_author: str | None
    _checking_disk: bool
    _shown: bool  # the first show gives the focus to the start card
    # the text of the last Copy and the places of its blocks: Paste puts the new blocks near them
    _copied: tuple[str, list[QRectF]] | None
    _pin_views: ViewCache  # the harnesses of the Go to… folder for its device pins (R155)
    _pin_cache: ProjectPinsCache
    _go_to_cache: GoToCache  # what Go to… read and made, kept while it holds (SPD-01)
    _go_to_warm: GoToWarm  # the worker that makes Go to… ready (SPD-01)
    autosave_timer: QTimer
    untitled: UntitledAutosave  # the copy of work without a file name
    canvas: HarnessCanvas
    overview: OverviewView  # View > Connection overview (R102)
    wires: WiresTable
    preview: PreviewPane
    pin_matrix: PinMatrixTab
    inspector: Inspector
    start_card: StartCard
    graphviz_jobs: StartChecks  # the check of Graphviz at the start, in a worker (WIN42-02)
    graphviz_asked: int  # the number of the newest check
    graphviz_checked: bool | None  # what the newest check found; None: no answer yet
    harness_page: QStackedWidget
    tabs: Tabs
    system: SystemTab
    splitter: QSplitter
    status_fields: StatusFields
    git_label: QLabel
    import_menu: QMenu
    recent_menu: QMenu
    diagram_menu: QMenu
    file_label: FileLabel
    _tool_order: list[QAction]
    toolbar: QToolBar
    show_filter: QComboBox
    filter_box: FilterBox
    tab_corner: TabCorner
    _options: list[FilterOption]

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
        self.tab_corner = TabCorner(self.filter_box)
        self.tabs.setCornerWidget(self.tab_corner, Qt.Corner.TopRightCorner)
        # Tab reaches the Show box above the canvas before the canvas, as it shows (A11Y-12)
        QWidget.setTabOrder(self.tabs.tabBar(), self.show_filter)
        self._options = []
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

    def diagram_editor(self) -> BlockEditor | None:
        """The block diagram editor when the System tab shows one (the keys act on it)."""
        if self.tabs.currentWidget() is not self.system:
            return None
        return self.system.editor

    def _undo_stack(self) -> QUndoStack:
        """The undo stack that Edit > Undo and Redo act on: the diagram's on the System tab."""
        editor = self.diagram_editor()
        return editor.undo_stack if editor is not None else self.store.undo_stack

    def statusBar(self) -> QStatusBar:  # noqa: N802 (Qt name)
        """The status bar of the window: a `MessageBar`, made on the first call."""
        bar = self.findChild(MessageBar, options=Qt.FindChildOption.FindDirectChildrenOnly)
        if bar is None:
            bar = MessageBar(self)
            self.setStatusBar(bar)
        return bar

    def show_message(self, text: str) -> None:
        self.statusBar().showMessage(" ".join(text.split()))
        self._message_fresh = True
        QTimer.singleShot(0, self, self._message_aged)  # dropped with the window

    def _message_aged(self) -> None:
        self._message_fresh = False

    def show_error(self, text: str) -> None:
        """A failed Open or Save: in the status bar and in a box that is not modal (the status
        bar alone is easy to miss). The box says it, so the status bar does not say it too
        (A11Y3-04: "Not saved: …" was heard three times)."""
        with status_hushed():
            self.show_message(text)
        box = self.error_box
        if box is None:
            box = self.error_box = MessageBox(self)
            box.setIcon(QMessageBox.Icon.Warning)
            box.setWindowTitle(S.ERROR_TITLE)
            box.setStandardButtons(QMessageBox.StandardButton.Ok)
            box.setModal(False)
            box.setWindowModality(Qt.WindowModality.NonModal)
        box.setText(" ".join(text.split()))
        name_controls(box)
        box.show()
        box.raise_()

    def close_error(self) -> None:
        """Close the box of the last failed Open or Save: a new try of Save or close stands for
        it (a correct field saves; a failed one opens the box again), so that the old box is
        not left over the close question, read as "frame 1 unfocused dialog" (A11Y3-04)."""
        if self.error_box is not None and self.error_box.isVisible():
            self.error_box.hide()

    def event(self, event: QEvent) -> bool:
        if event.type() == QEvent.Type.StatusTip:  # a hover over a menu: keep the message
            return True
        window_busy()  # a drawing in the worker lets the window paint first (LAG3-01)
        try:
            return super().event(event)
        finally:
            window_free()

    def config_text(self) -> str:
        """The config folder and the kind of the harness, in one line of the status bar: the
        folder `config` next to the harness in words, another by its last two folders (R216
        PATHS-07)."""
        path = self.store.path
        kind = self.store.doc.meta.harness.kind
        return config_line(self.config_dir, kind, harness=path, short=True)

    def dialogs_follow_project(self) -> None:
        """The open windows that write into the project follow a change of the project of the
        open harness (`DialogCommands` does it; V645-R-02)."""

    @staticmethod
    def config_next_to(path: Path) -> Path | None:
        """The config folder of a harness: `config/` next to its file, when it exists (D7)."""
        folder = path.parent / "config"
        return folder if folder.is_dir() else None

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

    def _harness_undo_keys(self, dialog: Dialog) -> None:
        """Ctrl+Z and Ctrl+Shift+Z (Ctrl+Y) in a window that makes harness changes undo and
        redo the harness, as in the main window: the keys of the main window do not reach
        another window. Always the harness, also while the System tab shows the diagram."""
        stack = self.store.undo_stack
        undo_keys(dialog, lambda: self.undo_on(stack), lambda: self.redo_on(stack))

    # ---- dialogs ----------------------------------------------------------------------------
    def _dialog(self, key: str, make: Callable[[], Dialog]) -> Dialog:
        dialog = self.dialogs.get(key)
        if dialog is None:
            dialog = self.dialogs[key] = make()
            if key in HARNESS_WINDOWS:
                self._harness_undo_keys(dialog)
        dialog.present()
        return dialog
