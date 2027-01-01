# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The project of the main window: the block diagram of its folder on the System tab, a new
harness from links of the diagram, and the examples (a layer of
`hds.gui.main_window.MainWindow`, see `hds.gui.window_base`)."""

from __future__ import annotations

import contextlib
import stat
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QFileDialog
from shiboken6 import isValid

from hds.blocks import FILE_NAME as BLOCKS_FILE
from hds.blocks import BlocksError, Diagram, blocks_path, load_blocks
from hds.example_copy import Example, ExampleError, copy_example, list_examples
from hds.files import same_file
from hds.gui import strings as S
from hds.gui import window_base
from hds.gui.block_editor import BlockEditor
from hds.gui.block_editor_base import cut_waiting
from hds.gui.check_dialog import CheckDialog
from hds.gui.config_dialog import ConfigDialog
from hds.gui.device_window import DeviceWindow
from hds.gui.edit_dialogs import ExampleDialog
from hds.gui.file_commands import FileCommands
from hds.gui.inspector_fields import set_harness_meta
from hds.gui.recent import kept_path, short_folder
from hds.yaml_writer import HarnessDoc

#: The example that the first start offers (a complete project).
SAMPLE_EXAMPLE = "flatsat"


class ProjectCommands(FileCommands):
    # the block diagram `project_diagram` read last: (file, its time and size, the types), the
    # diagram (immutable)
    _diagram_read: tuple[tuple[Path, int, int, Any], Diagram] | None = None

    def show_examples(self) -> ExampleDialog:
        dialog = self._dialog(
            "examples",
            lambda: ExampleDialog(
                self.open_example_copy,
                self,
                base=window_base.documents_folder() / S.EXAMPLES_FOLDER,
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
        folder = window_base.documents_folder() / S.EXAMPLES_FOLDER / example.name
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

    def ask_project_folder(self) -> Path | None:
        """The project folder of the block diagram when no harness is open (None: cancelled).
        The dialog starts where Open starts (the folder of the newest recent file, else
        Documents), never in the working folder of the process: a program started from the menu
        has the program folder there, and a project made in it is lost with an update
        (WALK-08)."""
        start = str(self.start_folder())
        name = QFileDialog.getExistingDirectory(self, S.BLK_FOLDER_TITLE, start)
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
        if key != self.system.folder and not self.confirm_close_project():
            return False  # a value typed on the System tab was refused (HF4-07)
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
            # the folder as the person opened it (a mapped drive keeps its letter, PATHS-06),
            # by its last two folders, as the window title (PATHS-07)
            shown = short_folder(kept_path(folder))
            opened = S.SYS_OPENED.format(folder=shown)
            if editor is None and self.system.problem is not None:
                opened = S.SYS_OPENED_UNREADABLE.format(folder=shown)
            # a Cut of the project before, with links: they come back only there (HF5-03)
            clip = QGuiApplication.clipboard().text()
            waiting = cut_waiting(
                self.system.cuts.record, blocks_path(key), clip, S.SYS_CUT_PENDING
            )
            self.show_message(opened if waiting is None else f"{opened} {waiting}")
        return True

    def confirm_close_project(self) -> bool:
        """True when the project of the System tab can go: a value still being typed in its
        Properties is taken first; a refused one says why and the window stays (HF4-07)."""
        error = self.system.commit_pending()
        if error is None:
            return True
        self.tabs.setCurrentWidget(self.system)
        self.show_error(S.NOT_CLOSED_SYSTEM_EDIT.format(error=error))
        return False

    def confirm_drafts(self) -> bool:
        """True when the device windows (Edit device…, New device…) can go: each one with typed
        tables that are not in the library asks Save to library / Discard / Cancel (HF4-08);
        a waive window with a typed reason asks Waive / Discard / Cancel (HF5-29); the Config
        window, Types… and Parts of the project with typed text ask Set / Discard / Cancel
        (HF6-17)."""
        devices = self.dialogs.get("devices")
        if isinstance(devices, DeviceWindow) and not devices.confirm_drafts():
            return False
        config = self.dialogs.get("config")  # a value typed and not set yet (HF6-17)
        if isinstance(config, ConfigDialog) and not config.may_close():
            return False
        # a prefix typed in Types… (of the System tab, and of Design > Types… on the Harness tab,
        # HF7-07) and a replacement typed in Parts of the project (HF6-17); each window once
        editor = self.system.editor
        windows: list[object] = []
        for typed in (
            getattr(editor, "types_dialog", None),
            self.dialogs.get("types"),
            self.dialogs.get("project_parts"),
        ):
            if typed is not None and all(typed is not w for w in windows):
                windows.append(typed)
        for typed in windows:
            may_close = getattr(typed, "may_close", None) if isValid(typed) else None
            if may_close is not None and not may_close():
                return False
        check = self.dialogs.get("check")
        return not isinstance(check, CheckDialog) or check.confirm_waiver()

    def typed_drafts(self) -> list[str]:
        """The titles of the windows that hold typed text which `confirm_drafts` would ask
        about, without asking: a session end cannot ask, and the start card of the next
        Workbench names them (CHKH-06)."""
        names: list[str] = []
        devices = self.dialogs.get("devices")
        if isinstance(devices, DeviceWindow):
            new = [devices.new_dialog] if devices.new_dialog is not None else []
            names += [d.windowTitle() for d in [*devices.drafts, *new] if isValid(d) and d.unsaved]
        config = self.dialogs.get("config")
        if isinstance(config, ConfigDialog) and config.isVisible() and config.typed:
            names.append(config.windowTitle())
        editor = self.system.editor
        seen: list[object] = []
        for typed in (
            getattr(editor, "types_dialog", None),
            self.dialogs.get("types"),
            self.dialogs.get("project_parts"),
        ):
            if typed is None or any(typed is w for w in seen) or not isValid(typed):
                continue
            seen.append(typed)
            prefixes = getattr(typed, "typed_prefixes", None)
            held = prefixes() if prefixes is not None else getattr(typed, "typed", False)
            if held and typed.isVisible():
                names.append(typed.windowTitle())
        check = self.dialogs.get("check")
        waive = check.waive_dialog if isinstance(check, CheckDialog) else None
        if waive is not None and isValid(waive) and waive.isVisible() and waive.typed:
            names.append(waive.windowTitle())
        return names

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

    # ---- the windows that write into the project follow it (V645-R-02) ----------------------
    def takes_config(self, folder: Path) -> bool:
        """True when the written config folder `folder` becomes the config of the open harness:
        it uses none yet, and `folder` is `config` of its project (or the project folder itself,
        as the person chose in the Config window: REC-03), or no project is known. A window
        left open across Save As wrote into the old project, and the new harness took that
        config (V645-R-02)."""
        if self.config_dir is not None or not folder.is_dir():
            return False
        project = self.project_folder() or self.system.folder
        if project is None:
            return True
        return any(same_file(folder, p) for p in (project / "config", project))

    #: the project that the open Config and Types windows write into
    _windows_project: Path | None = None

    def dialogs_follow_project(self) -> None:
        """When the project of the open harness changed (Open, New, Save As into another
        folder), the open Config window shows the config folder of the new project, and the
        open Types window the types of the new project (unless a prefix typed there waits to be
        set: it then says which project it shows). Both wrote into the old project
        (V645-R-02)."""
        project = self.project_folder() or self.system.folder
        if project == self._windows_project:
            return
        old, self._windows_project = self._windows_project, project
        if old is None:
            return  # the first project: no window was aimed at another one
        from hds.gui.types_dialog import TypesDialog

        config = self.dialogs.get("config")
        if isinstance(config, ConfigDialog) and config.isVisible():
            where = str(project) if project is not None else S.CONFIG_NO_PROJECT
            config.retarget(S.CONFIG_PROJECT_CHANGED.format(project=where))
        types = self.dialogs.get("types")
        if project is not None and isinstance(types, TypesDialog) and types.isVisible():
            types.follow_project(project, self.config_dir or project / "config")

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
        try:
            found = path.stat()
        except OSError:
            found = None
        if found is None or not stat.S_ISREG(found.st_mode):
            return None, S.IMPLEMENTS_NO_DIAGRAM
        types = self.types if self.config_dir else None
        # read again only when the file changed: the inspector asks on each edit of the harness,
        # twice, and a diagram of 80 blocks took 25-35 ms to read and parse each time (more where
        # an antivirus looks at each opened file)
        key = (path, found.st_mtime_ns, found.st_size, types)
        kept = self._diagram_read
        if kept is not None and kept[0][:3] == key[:3] and kept[0][3] is types:
            return kept[1], None
        try:
            diagram = load_blocks(path, types)
        except (OSError, BlocksError) as exc:
            return None, S.IMPLEMENTS_UNREADABLE.format(error=exc)
        self._diagram_read = (key, diagram)
        return diagram, None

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
