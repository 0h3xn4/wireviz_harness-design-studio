# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The main window of the Workbench.

One toolbar (file name and saved state, Undo, Redo, Add connector, Add splice, Wire, Check,
Export), three tabs (Harness, Wires, Preview), the Inspector on the right and a one-line status
bar. Edit > Connector library opens the library window (`hds.gui.library_window`). The window
always starts with an empty document; it opens a file only when the person asks (File > Open,
or a file name on the command line). The look (colours, fonts, icons) comes from
`hds.gui.theme` and `hds.gui.icons`.

File safety (`hds.files`): an open file has a lock file next to it, so a second Workbench that
opens it asks first. When the window comes back to the front and the file changed on disk, the
window asks to reload it; a save over a changed file asks too. Work that is not saved goes into
an autosave copy next to the file once a minute; the window offers that copy when the person
opens the file again (never at start-up: the window always starts empty)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Literal

import yaml
from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtGui import QAction, QCloseEvent, QKeySequence
from PySide6.QtWidgets import (
    QFileDialog,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSplitter,
    QStackedWidget,
    QTabWidget,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from hds.adapter import HarnessError
from hds.files import FileLock, LockInfo, disk_message
from hds.gui.appicon import app_icon, logo_pixmap
from hds.gui.commands import DocStore, conn_id, wire_id
from hds.gui.dialogs import (
    GETTING_STARTED,
    AddConnectorDialog,
    CheckDialog,
    ConfigDialog,
    Dialog,
    ExportDialog,
    TextDialog,
    about_text,
    place_new,
)
from hds.gui.harness_canvas import HarnessCanvas
from hds.gui.icons import icon
from hds.gui.inspector import Inspector
from hds.gui.library_window import LibraryWindow
from hds.gui.preview_pane import PreviewPane
from hds.gui.theme import current_theme, mark
from hds.gui.theme.tokens import LOGO_SIZE
from hds.gui.wires_table import WiresTable
from hds.meta import MetaError
from hds.yaml_writer import DocError, HarnessDoc

FILE_FILTER = "WireViz harness (*.yml *.yaml);;All files (*)"
OPEN_ERRORS = (DocError, HarnessError, MetaError, OSError, yaml.YAMLError, UnicodeDecodeError)

Answer = Literal["save", "discard", "cancel"]
RestoreAnswer = Literal["restore", "delete", "keep"]

#: Write a lock file next to each open file. (The GUI tests switch it off for the shared fixtures.)
LOCK_FILES = True
#: The time from the first change that is not saved to its autosave copy.
AUTOSAVE_MS = 60_000

# action -> icon (hds.gui.icons)
ACTION_ICONS = {
    "new": "new",
    "open": "open",
    "save": "save",
    "save_as": "save-as",
    "export": "export",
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
    "config": "config",
    "help": "help",
    "about": "info",
}
TAB_ICONS = ("harness", "wires", "preview")


class StartCard(QWidget):
    """Shown on the Harness tab while the document is empty."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("start-card")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        theme = current_theme()
        box = QVBoxLayout(self)
        box.setSpacing(theme.space(12))
        box.addStretch(1)
        logo = QLabel()
        logo.setPixmap(logo_pixmap(LOGO_SIZE, self.devicePixelRatioF()))
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        box.addWidget(logo)
        text = QLabel("The harness is empty. Add a connector or open a WireViz .yml file.")
        text.setWordWrap(True)
        text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        mark(text, "muted")
        box.addWidget(text)
        self.add_button = QPushButton(icon("connector", "accent.text"), "Add connector")
        mark(self.add_button, "primary")
        self.open_button = QPushButton(icon("open"), "Open .yml")
        for b in (self.add_button, self.open_button):
            box.addWidget(b, 0, Qt.AlignmentFlag.AlignHCenter)
        box.addStretch(2)


class MainWindow(QMainWindow):
    def __init__(self, store: DocStore | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.store = store if store is not None else DocStore(self)
        self.config_dir: Path | None = None
        self.dialogs: dict[str, Dialog] = {}
        self.actions_: dict[str, QAction] = {}
        self.lock: FileLock | None = None
        self._checking_disk = False
        self.autosave_timer = QTimer(self)
        self.autosave_timer.setSingleShot(True)
        self.autosave_timer.setInterval(AUTOSAVE_MS)
        self.autosave_timer.timeout.connect(self.store.write_autosave)

        self.canvas = HarnessCanvas(self.store)
        self.wires = WiresTable(self.store, config_dir=lambda: self.config_dir)
        self.preview = PreviewPane(self.store)
        self.inspector = Inspector(self.store)
        self.start_card = StartCard()
        self.harness_page = QStackedWidget()
        self.harness_page.addWidget(self.start_card)
        self.harness_page.addWidget(self.canvas)
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        for page, label, name in zip(
            (self.harness_page, self.wires, self.preview),
            ("Harness", "Wires", "Preview"),
            TAB_ICONS,
            strict=True,
        ):
            self.tabs.addTab(page, icon(name), label)
        self.tabs.currentChanged.connect(self._tab_changed)
        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.addWidget(self.tabs)
        self.splitter.addWidget(self.inspector)
        self.splitter.setStretchFactor(0, 1)
        self.splitter.setStretchFactor(1, 0)
        self.splitter.setSizes([1000, 300])
        self.setCentralWidget(self.splitter)

        self._make_actions()
        self._make_menus()
        self._make_toolbar()
        self.statusBar().setSizeGripEnabled(False)
        self.setWindowIcon(app_icon())

        self.start_card.add_button.clicked.connect(self.add_connector)
        self.start_card.open_button.clicked.connect(lambda: self.open_file())
        self.store.changed.connect(self._update_state)
        self.store.changed.connect(self._start_autosave)
        self.store.path_changed.connect(self._update_title)
        self.store.message.connect(self.show_message)
        self._update_state()
        self._update_title()

    # ---- actions ----------------------------------------------------------------------------
    def _action(
        self,
        key: str,
        text: str,
        slot: Callable[[], object],
        shortcut: QKeySequence.StandardKey | str | None = None,
        tip: str = "",
    ) -> QAction:
        act = QAction(text, self)
        act.setObjectName(f"action_{key}")
        if shortcut is not None:
            act.setShortcut(QKeySequence(shortcut))
        if tip:
            act.setToolTip(tip)
            act.setStatusTip(tip)
        act.triggered.connect(lambda _checked=False: slot())
        if key in ACTION_ICONS:
            act.setIcon(icon(ACTION_ICONS[key]))
        self.actions_[key] = act
        return act

    def _make_actions(self) -> None:
        sk = QKeySequence.StandardKey
        a = self._action
        a("new", "New", self.new_file, sk.New)
        a("open", "Open…", lambda: self.open_file(), sk.Open)
        a("save", "Save", self.save, sk.Save)
        a("save_as", "Save as…", lambda: self.save_as(), sk.SaveAs)
        a("export", "Export…", self.show_export, "Ctrl+E", "Write the outputs into a folder")
        a("quit", "Quit", self.close, sk.Quit)
        a("undo", "Undo", self.store.undo_stack.undo, sk.Undo)
        a("redo", "Redo", self.store.undo_stack.redo, sk.Redo)
        a("add_connector", "Add connector", self.add_connector, "Ctrl+K", "Add a connector")
        a("add_splice", "Add splice", self.add_splice, "Ctrl+J", "Add a splice")
        a(
            "library",
            "Connector library…",
            self.show_library,
            "Ctrl+L",
            "Add connectors from a library folder, or save one to it",
        )
        a("wire", "Wire", self.start_wire, "W", "Drag from a pin to a pin to add a wire")
        a("delete", "Delete", self.delete_selection, sk.Delete)
        a("select_all", "Select all", self.select_all, sk.SelectAll)
        a("check", "Check", self.show_check, "Ctrl+R", "Check the ECSS rules")
        a("config", "Config and parts…", self.show_config)
        a("help", "Getting started", self.show_getting_started, sk.HelpContents)
        a("about", "About", self.show_about)
        stack = self.store.undo_stack
        undo, redo = self.actions_["undo"], self.actions_["redo"]
        undo.setEnabled(stack.canUndo())
        redo.setEnabled(stack.canRedo())
        stack.canUndoChanged.connect(undo.setEnabled)
        stack.canRedoChanged.connect(redo.setEnabled)
        stack.undoTextChanged.connect(lambda t: undo.setToolTip(f"Undo {t}".strip()))
        stack.redoTextChanged.connect(lambda t: redo.setToolTip(f"Redo {t}".strip()))

    def _make_menus(self) -> None:
        bar = self.menuBar()
        groups: dict[str, list[str | None]] = {
            "&File": ["new", "open", "save", "save_as", "export", None, "quit"],
            "&Edit": [
                "undo",
                "redo",
                None,
                "add_connector",
                "add_splice",
                "library",
                "wire",
                None,
                "delete",
                "select_all",
            ],
            "&Design": ["check", "config"],
            "&Help": ["help", "about"],
        }
        for title, keys in groups.items():
            menu = bar.addMenu(title)
            for key in keys:
                if key is None:
                    menu.addSeparator()
                else:
                    menu.addAction(self.actions_[key])
        self.actions_["check"].setText("Check ECSS rules")
        self.actions_["check"].setIconText("Check")

    def _make_toolbar(self) -> None:
        bar = QToolBar("Main")
        bar.setObjectName("main_toolbar")
        bar.setMovable(False)
        bar.setFloatable(False)
        bar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        theme = current_theme()
        self.file_label = QLabel()
        self.file_label.setObjectName("file_label")
        self.file_label.setContentsMargins(theme.space(4), 0, theme.space(12), 0)
        mark(self.file_label, "heading")
        bar.addWidget(self.file_label)
        for key in ("undo", "redo", "add_connector", "add_splice", "wire", "check", "export"):
            if key in ("add_connector", "check"):
                bar.addSeparator()
            bar.addAction(self.actions_[key])
        self.actions_["export"].setIconText("Export")
        self.addToolBar(bar)
        self.toolbar = bar

    # ---- state ------------------------------------------------------------------------------
    def _update_state(self) -> None:
        empty = self.store.is_empty
        self.harness_page.setCurrentWidget(self.start_card if empty else self.canvas)
        for key in ("delete", "select_all", "wire", "check", "export"):
            self.actions_[key].setEnabled(not empty)

    def _update_title(self) -> None:
        title = self.store.title()
        self.file_label.setText(title)
        self.file_label.setToolTip(str(self.store.path) if self.store.path else "Not saved yet")
        self.setWindowTitle(f"{title} - Harness Design Studio")

    def show_message(self, text: str) -> None:
        self.statusBar().showMessage(" ".join(text.split()))

    def _start_autosave(self) -> None:
        if self.store.path is not None and not self.autosave_timer.isActive():
            self.autosave_timer.start()

    def _tab_changed(self, index: int) -> None:
        if self.tabs.widget(index) is self.preview:
            self.preview.refresh()

    # ---- files ------------------------------------------------------------------------------
    def ask_unsaved(self) -> Answer:
        """Ask once what to do with unsaved changes."""
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle("Unsaved changes")
        box.setText(f"{self.store.title().rstrip(' *')} has changes that are not saved.")
        box.setStandardButtons(
            QMessageBox.StandardButton.Save
            | QMessageBox.StandardButton.Discard
            | QMessageBox.StandardButton.Cancel
        )
        box.setDefaultButton(QMessageBox.StandardButton.Save)
        answer = box.exec()
        if answer == QMessageBox.StandardButton.Save:
            return "save"
        if answer == QMessageBox.StandardButton.Discard:
            return "discard"
        return "cancel"

    def confirm_discard(self) -> bool:
        """True when the work can go: it is saved, saved now, or the person discards it."""
        if self.store.is_saved:
            return True
        answer = self.ask_unsaved()
        if answer == "save":
            return self.save()
        return answer == "discard"

    def new_file(self) -> bool:
        if not self.confirm_discard():
            return False
        self.store.new()
        self._hold(None)
        self.show_message("New harness.")
        return True

    def open_file(self, path: str | Path | None = None) -> bool:
        if not self.confirm_discard():
            return False
        if path is None:
            start = str(self.store.path.parent) if self.store.path else ""
            chosen, _ = QFileDialog.getOpenFileName(self, "Open harness", start, FILE_FILTER)
            if not chosen:
                return False
            path = chosen
        p = Path(path)
        lock = self._free_lock(p)
        if lock is False:
            return False
        try:
            self.store.open(p)
        except OSError as exc:
            self.show_message(f"Cannot open {p.name}: {disk_message(exc, p, writing=False)}")
            return False
        except OPEN_ERRORS as exc:
            self.show_message(f"Cannot open {p.name}: {exc}")
            return False
        self._hold(lock)
        self.tabs.setCurrentWidget(self.harness_page)
        self.canvas.fit()
        self.show_message(f"Opened {p.name}.")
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
            self.show_message(f"{path.name} is open in another Workbench; not opened here.")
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
        box.setWindowTitle("File is open")
        box.setText(
            f"{path.name} is open in another Workbench ({holder.describe()}). If you open it "
            "here too, one save can overwrite the changes of the other."
        )
        go = box.addButton("Open anyway", QMessageBox.ButtonRole.AcceptRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.exec()
        return box.clickedButton() is go

    def ask_reload(self, path: Path) -> bool:
        """True when the person reloads a file that changed on disk."""
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle("File changed on disk")
        lose = " Your changes that are not saved go." if not self.store.is_saved else ""
        box.setText(f"{path.name} changed on disk. Reload it?{lose}")
        go = box.addButton("Reload", QMessageBox.ButtonRole.AcceptRole)
        box.addButton("Keep mine", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        return box.clickedButton() is go

    def ask_overwrite(self, path: Path) -> bool:
        """True when the person saves over a file that changed on disk."""
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle("File changed on disk")
        box.setText(f"{path.name} changed on disk since you opened it. Save your version over it?")
        go = box.addButton("Save over it", QMessageBox.ButtonRole.AcceptRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.exec()
        return box.clickedButton() is go

    def ask_restore(self, path: Path, when: str) -> RestoreAnswer:
        """What to do with the autosave copy of `path`."""
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle("Autosave copy")
        box.setText(
            f"An autosave copy of {path.name} from {when} holds changes that were not saved. "
            "Restore it?"
        )
        restore = box.addButton("Restore", QMessageBox.ButtonRole.AcceptRole)
        delete = box.addButton("Delete the copy", QMessageBox.ButtonRole.DestructiveRole)
        box.addButton("Not now", QMessageBox.ButtonRole.RejectRole)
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
            self.show_message(f"The autosave copy {files[0].name} cannot be read: {exc}")
            return False
        if doc is None:
            return False
        when = datetime.fromtimestamp(files[0].stat().st_mtime).strftime("%Y-%m-%d %H:%M")
        answer = self.ask_restore(path, when)
        if answer == "restore":
            self.store.restore(doc)
            self.show_message(f"Restored the autosave copy of {path.name}. Save to keep it.")
            return True
        if answer == "delete":
            self.store.drop_autosave()
            self.show_message(f"Deleted the autosave copy of {path.name}.")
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
                self.show_message(f"{path.name} is no longer on the disk. Save to write it again.")
                return False
            if not self.ask_reload(path):
                self.store.accept_disk()
                self.show_message(f"Kept your version. A save writes it over {path.name}.")
                return False
            try:
                self.store.reload()
            except OPEN_ERRORS as exc:
                self.store.accept_disk()
                self.show_message(f"Cannot reload {path.name}: {exc}")
                return False
            self.show_message(f"Reloaded {path.name}.")
            return True
        finally:
            self._checking_disk = False

    def changeEvent(self, event: QEvent) -> None:
        super().changeEvent(event)
        if event.type() == QEvent.Type.ActivationChange and self.isActiveWindow():
            self.check_disk()

    def save(self) -> bool:
        if self.store.path is None:
            return self.save_as()
        return self._save_to(self.store.path)

    def save_as(self, path: str | Path | None = None) -> bool:
        if path is None:
            start = str(self.store.path) if self.store.path else "harness.yml"
            chosen, _ = QFileDialog.getSaveFileName(self, "Save harness", start, FILE_FILTER)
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
                self.show_message(f"Not saved: {path.name} changed on disk.")
                return False
        else:
            free = self._free_lock(path)
            if free is False:
                return False
            lock = free
        try:
            self.store.save(path)
        except OSError as exc:
            self.show_message(f"Cannot save {path.name}: {disk_message(exc, path)}")
            return False
        except (DocError, HarnessError, MetaError) as exc:
            self.show_message(f"Cannot save {path.name}: {exc}")
            return False
        self._hold(lock)
        self.show_message(f"Saved {path.name}.")
        return True

    def closeEvent(self, event: QCloseEvent) -> None:
        if not self.confirm_discard():
            event.ignore()
            return
        for dialog in self.dialogs.values():
            dialog.close()
        self.autosave_timer.stop()
        self.store.drop_autosave()  # the work is saved, or the person discarded it
        self._hold(None)
        event.accept()

    # ---- edits ------------------------------------------------------------------------------
    def add_connector(self) -> AddConnectorDialog:
        dialog = self._dialog("add_connector", lambda: AddConnectorDialog(self.store, self))
        assert isinstance(dialog, AddConnectorDialog)
        return dialog

    def add_splice(self) -> str | None:
        def edit(doc: HarnessDoc) -> str:
            cid = doc.add_splice()
            place_new(doc, cid)
            return cid

        cid = self.store.apply("Add splice", edit)
        if cid is not None:
            self.store.select([conn_id(cid)])
            self.show_message(f"Added splice {cid}.")
        return cid

    def start_wire(self) -> None:
        """Wire mode on the canvas: click (or drag from) a pin, then a second pin."""
        self.tabs.setCurrentWidget(self.harness_page)
        self.canvas.start_wire()

    def delete_selection(self) -> bool:
        """Remove the selected connectors and wires in one undo step."""
        conns: list[str] = []
        wires: list[tuple[str, int]] = []
        for item in self.store.selection:
            kind, _, rest = item.partition(":")
            if kind == "conn":
                conns.append(rest)
            elif kind == "wire":
                cable, _, n = rest.rpartition(":")
                wires.append((cable, int(n)))
        if not conns and not wires:
            self.show_message("Select connectors or wires to delete.")
            return False

        def edit(doc: HarnessDoc) -> bool:
            for cable, n in wires:
                if any((w.cable, w.wire) == (cable, n) for w in doc.wires()):
                    doc.remove_wire(cable, n)
            for cid in conns:
                if cid in doc.connectors:
                    doc.remove_connector(cid)
            return True

        parts = [f"{len(conns)} connectors"] if conns else []
        parts += [f"{len(wires)} wires"] if wires else []
        if self.store.apply(f"Delete {' and '.join(parts)}", edit) is None:
            return False
        self.store.select([])
        self.show_message(f"Deleted {' and '.join(parts)}.")
        return True

    def select_all(self) -> None:
        doc = self.store.doc
        self.store.select(
            [conn_id(c) for c in doc.connectors] + [wire_id(w.cable, w.wire) for w in doc.wires()]
        )

    # ---- dialogs ----------------------------------------------------------------------------
    def _dialog(self, key: str, make: Callable[[], Dialog]) -> Dialog:
        dialog = self.dialogs.get(key)
        if dialog is None:
            dialog = self.dialogs[key] = make()
        dialog.present()
        return dialog

    def show_check(self) -> CheckDialog:
        dialog = self._dialog(
            "check", lambda: CheckDialog(self.store, lambda: self.config_dir, self)
        )
        assert isinstance(dialog, CheckDialog)
        return dialog

    def show_export(self) -> ExportDialog:
        dialog = self._dialog(
            "export", lambda: ExportDialog(self.store, lambda: self.config_dir, self)
        )
        assert isinstance(dialog, ExportDialog)
        return dialog

    def show_config(self) -> ConfigDialog:
        def make() -> ConfigDialog:
            d = ConfigDialog(self.config_dir, self)
            d.folder_changed.connect(self.set_config_dir)
            return d

        dialog = self._dialog("config", make)
        assert isinstance(dialog, ConfigDialog)
        return dialog

    def show_library(self) -> LibraryWindow:
        dialog = self._dialog(
            "library", lambda: LibraryWindow(self.store, lambda: self.config_dir, self)
        )
        assert isinstance(dialog, LibraryWindow)
        return dialog

    def set_config_dir(self, folder: object) -> None:
        self.config_dir = Path(str(folder)) if folder is not None else None

    def show_getting_started(self) -> TextDialog:
        dialog = self._dialog("help", lambda: TextDialog("Getting started", GETTING_STARTED, self))
        assert isinstance(dialog, TextDialog)
        return dialog

    def show_about(self) -> TextDialog:
        dialog = self._dialog("about", lambda: TextDialog("About hds", about_text(), self))
        assert isinstance(dialog, TextDialog)
        return dialog
