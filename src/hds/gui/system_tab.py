# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The System tab of the Workbench: the block diagram of the project, where the systems engineer
draws it and the AIT engineer and the harness designer build from it, in one view.

It shows the block diagram (`system.blocks.yaml`, `hds.blocks`) of the project folder: the folder
of the open harness, or a folder that the person opened as a project. The diagram is edited right
here (`hds.gui.block_editor.BlockEditor`): every change is written at once, so the harness work
uses it at once, with no Save and no loading step. There is no second window.

- **No project:** the tab says so and offers **Open project…** and **Create diagram…** (the
  person chooses the folder, then the diagram starts).
- **A project without a diagram:** the tab offers **Create diagram**; a diagram is made only by
  this click, never by itself.
- **A diagram that cannot be read:** the tab says why and offers **Read again** (after the file
  was fixed).

From the diagram the harness work starts: a double-click on a link opens its harness or starts
it (`BlockEditor.activate`); see `hds.gui.block_editor` for the rest."""

from __future__ import annotations

import contextlib
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from hds.blocks import BlocksError, Diagram, blocks_path
from hds.gui import gc_quiet
from hds.gui import strings as S
from hds.gui.a11y import set_text
from hds.gui.block_editor import BlockEditor
from hds.gui.block_editor_base import ALL, CutStore
from hds.gui.icons import icon
from hds.gui.theme import current_theme, mark
from hds.newer_files import says_newer
from hds.vocabulary import SHIPPED, Types

NOTE_ICON_PX = 48  # the icon of the empty System tab, as the logo of the start card
NOTE_CHARS = 72  # the widest line of its text, in average characters

READ_ONLY_LOOK_MS = 2000  # how often a read-only diagram looks at its file (CHKF-13)

__all__ = ["ALL", "SystemTab"]


class SystemTab(QWidget):
    """The block diagram of the project, edited in place (see the module)."""

    open_harness_requested = Signal(object)  # the path of a harness of the folder
    show_in_harness_requested = Signal(object, list)  # a harness and the items to select (R155)
    harnesses_ready = Signal()  # the editor read the harnesses of a big folder (SPD-01)
    new_harness_requested = Signal(object, object)  # HarnessDoc, project folder
    implement_requested = Signal(list)  # interface ids for harness.implements
    types_written = Signal()  # config/types.json (and maybe files of the project) changed
    sidecars_written = Signal(list)  # sidecars that follow a rename (hds.project_rename.Change)
    choose_requested = Signal()  # no project yet: the person chooses a folder
    create_requested = Signal()  # no project yet: choose a folder, then create its diagram
    editor_changed = Signal()  # another editor (or none), or the state of the editor changed
    diagram_created = Signal(object)  # the folder whose diagram Create diagram wrote
    message = Signal(str)

    def __init__(
        self,
        config_folder: Callable[[], Path | None] = lambda: None,
        types: Callable[[], Types] = lambda: SHIPPED,
        lock_files: bool = True,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("system_tab")
        self.config_folder = config_folder
        self.types = types
        self.lock_files = lock_files
        self.folder: Path | None = None
        self.open_harness: str | None = None  # the file name of the harness open in the folder
        self.editor: BlockEditor | None = None
        self.problem: str | None = None  # why the diagram cannot be shown
        self.cuts = CutStore()  # the last Cut, for the editors of all projects (HF5-03)
        # the next editor reads the harnesses beside the window (the file the Workbench
        # starts with, `hds.gui.app.open_first`, SPD-08)
        self.beside_once = False

        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(0)
        self.pages = QStackedWidget()
        self.pages.setAccessibleName(S.SYS_PAGES)  # not "layered pane" (A11Y2-10)
        self.note = QWidget()  # no project, no diagram or an unreadable one
        notes = QVBoxLayout(self.note)
        notes.addStretch(1)
        # the empty state of the start card (VIS10-07): the icon of the tab, the text in a
        # column that can be read (one line of 130 characters before) and the main action blue
        self.note_icon = QLabel()
        self.note_icon.setObjectName("system_note_icon")
        self._draw_note_icon()
        current_theme().changed.connect(self._draw_note_icon)  # light or dark
        notes.addWidget(self.note_icon, 0, Qt.AlignmentFlag.AlignHCenter)
        self.note_label = QLabel()
        self.note_label.setObjectName("system_note")
        self.note_label.setWordWrap(True)
        self.note_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.note_label.setMaximumWidth(
            self.note_label.fontMetrics().averageCharWidth() * NOTE_CHARS
        )
        mark(self.note_label, "muted")
        column = QHBoxLayout()  # the text takes half the width, at most NOTE_CHARS, centred
        column.addStretch(1)
        column.addWidget(self.note_label, 2)
        column.addStretch(1)
        notes.addLayout(column)
        self.note_button = QPushButton()
        self.note_button.setObjectName("system_note_button")
        self.note_button.clicked.connect(self._note_action)
        mark(self.note_button, "primary")
        notes.addWidget(self.note_button, 0, Qt.AlignmentFlag.AlignHCenter)
        self.second_button = QPushButton(S.SYS_CREATE_IN)
        self.second_button.setObjectName("system_create_in")
        self.second_button.setToolTip(S.SYS_CREATE_IN_TIP)
        self.second_button.clicked.connect(self.create_requested.emit)
        notes.addWidget(self.second_button, 0, Qt.AlignmentFlag.AlignHCenter)
        notes.addStretch(2)
        self.pages.addWidget(self.note)
        box.addWidget(self.pages, 1)
        # a diagram shown read-only (another Workbench has it) is read again when that one
        # writes it, also while this window stays in front (R175, CHKF-13): a cheap look at
        # the time stamp of the file every READ_ONLY_LOOK_MS
        self.read_only_look = QTimer(self)
        self.read_only_look.setInterval(READ_ONLY_LOOK_MS)
        self.read_only_look.timeout.connect(self.look_read_only)
        self.read_only_look.start()
        self.set_folder(None)

    def look_read_only(self) -> bool:
        """Read the diagram again when it is shown read-only and its file changed on the disk.
        True when it was read again."""
        editor = self.editor
        with contextlib.suppress(RuntimeError):  # the tab that Qt is taking down
            if editor is not None and editor.read_only and editor.path.is_file():
                if editor.changed_on_disk():
                    return editor.reload()
        return False

    # ---- what the tab shows ------------------------------------------------------------------
    @property
    def has_diagram(self) -> bool:
        return self.editor is not None

    @property
    def diagram(self) -> Diagram | None:
        return None if self.editor is None else self.editor.diagram

    @property
    def canvas(self):  # type: ignore[no-untyped-def]  # noqa: ANN201 (a BlockCanvas)
        return None if self.editor is None else self.editor.canvas

    def set_folder(self, folder: Path | None, open_harness: str | None = None) -> None:
        """Show the block diagram of the project folder `folder` (None: no project);
        `open_harness`: the file name of the harness open in the Workbench, in that folder."""
        folder = Path(folder).resolve() if folder is not None else None
        changed = folder != self.folder
        self.folder, self.open_harness = folder, open_harness
        if changed:
            self._drop_editor()
            self.problem = None
            self._open()
        elif self.editor is not None:
            self.editor.set_open_harness(open_harness)
            self.refresh()
        else:
            self._open()

    def commit_pending(self) -> str | None:
        """Take the value still being typed in the Properties of the diagram (no Enter yet), as
        Enter would, before the project goes (HF4-07). Returns why it was refused, else None."""
        return None if self.editor is None else self.editor.properties.commit_pending()

    def _drop_editor(self) -> None:
        editor = self.editor
        if editor is None:
            return
        editor.properties.commit_pending()  # what is typed is not lost without a word (HF4-07)
        self.editor = None
        gc_quiet.thaw_when_gone(editor)  # collected once the editor went (LAG2-05, CHKI-02)
        editor.close_editor()
        self.pages.removeWidget(editor)
        editor.hide()
        editor.deleteLater()
        self.editor_changed.emit()

    def _open(self, create: bool = False) -> bool:
        """Open the diagram of the folder in the editor (with `create`, a new empty one, written
        at once); else show why there is none."""
        folder = self.folder
        if folder is None:
            self._show_note(S.SYS_NO_PROJECT, S.SYS_CHOOSE, second=True)
            return False
        path = blocks_path(folder)
        if not create and not path.is_file():
            self._show_note(S.SYS_NO_DIAGRAM.format(folder=folder), S.SYS_CREATE)
            return False
        editor = BlockEditor(folder, self.config_folder, self.lock_files, self)
        editor.cuts = self.cuts
        editor.beside_once = self.beside_once  # the Workbench starts with a file (SPD-08)
        try:
            editor.load()
        except (OSError, BlocksError) as exc:
            editor.close_editor()
            editor.deleteLater()
            self.problem = str(exc)
            text = S.SYS_UNREADABLE_NEWER if says_newer(str(exc)) else S.SYS_UNREADABLE
            self._show_note(text.format(error=exc), S.SYS_READ_AGAIN)
            return False
        if create and not editor.save():
            editor.close_editor()
            editor.deleteLater()
            self._show_note(S.SYS_NO_DIAGRAM.format(folder=folder), S.SYS_CREATE)
            return False
        self.problem = None
        editor.set_open_harness(self.open_harness)
        editor.open_harness_requested.connect(self.open_harness_requested.emit)
        editor.show_in_harness_requested.connect(self.show_in_harness_requested.emit)
        editor.harnesses_ready.connect(self.harnesses_ready.emit)
        editor.new_harness_requested.connect(self.new_harness_requested.emit)
        editor.implement_requested.connect(self.implement_requested.emit)
        editor.types_written.connect(self.types_written.emit)
        editor.sidecars_written.connect(self.sidecars_written.emit)
        editor.message.connect(self.message.emit)
        editor.state_changed.connect(self.editor_changed.emit)
        self.editor = editor
        self.pages.addWidget(editor)
        self.pages.setCurrentWidget(editor)
        errors = editor._errors()
        if errors:
            self.message.emit(S.SYS_ERRORS.format(n=errors))
        self.editor_changed.emit()
        return True

    def create_diagram(self) -> bool:
        """Create diagram: an empty diagram of the folder, written at once (the click is the
        only way a diagram is made)."""
        if self.folder is None or self.editor is not None:
            return False
        if blocks_path(self.folder).is_file():
            return self._open()
        if not self._open(create=True):
            return False
        if self.editor is not None:
            # the keys go to the new diagram, as after Ctrl+1; else the focus fell from the
            # hidden button to the toolbar box Type of a new link (HF7-23)
            self.editor.canvas.setFocus(Qt.FocusReason.OtherFocusReason)
        self.message.emit(S.SYS_CREATED.format(path=blocks_path(self.folder)))
        self.diagram_created.emit(self.folder)
        return True

    def refresh(self, force: bool = False) -> None:
        """The Workbench came back to the front, or a harness was saved: read the diagram again
        when another program changed it, and the harnesses of the folder for the status."""
        editor = self.editor
        if editor is None:
            if self.folder is not None and (force or blocks_path(self.folder).is_file()):
                self._open()
            return
        with contextlib.suppress(RuntimeError):
            if not editor.path.is_file():  # the file went (moved, deleted, Git)
                self._drop_editor()
                self._open()
                return
            if force or editor.changed_on_disk():
                editor.reload()
            elif editor.harnesses_on_disk_changed():
                editor.harnesses_changed()

    def _show_note(self, text: str, button: str, second: bool = False) -> None:
        self.note_label.setText(text)
        set_text(self.note_button, button)  # the name a screen reader says too (VAL3-11)
        self.second_button.setVisible(second)
        self.pages.setCurrentWidget(self.note)
        self.editor_changed.emit()

    def _draw_note_icon(self) -> None:
        with contextlib.suppress(RuntimeError):  # a tab that Qt is taking down
            side = NOTE_ICON_PX
            self.note_icon.setPixmap(icon("blocks", "text.muted").pixmap(side, side))

    def _note_action(self) -> None:
        if self.folder is None:
            self.choose_requested.emit()
        elif self.problem is not None:
            self.problem = None
            self._open()
        else:
            self.create_diagram()

    # ---- for the Workbench ---------------------------------------------------------------------
    def select_interfaces(self, ids: list[str]) -> None:
        if self.editor is not None:
            self.editor.select_interfaces(ids)

    def close_project(self) -> None:
        """The Workbench closes: the lock of the diagram goes."""
        self._drop_editor()
