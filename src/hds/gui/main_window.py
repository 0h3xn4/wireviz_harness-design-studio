# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The main window of the Workbench.

One toolbar (file name and saved state, Undo, Redo, Add connector, Add splice, Wire, Check,
Export), three tabs (Harness, Wires, Preview), the Inspector on the right and a one-line status
bar. The window always starts with an empty document; it opens a file only when the person asks
(File > Open, or a file name on the command line). The look (colours, fonts, icons) comes from
`hds.gui.theme` and `hds.gui.icons`."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Literal

import yaml
from PySide6.QtCore import Qt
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
from hds.gui.preview_pane import PreviewPane
from hds.gui.theme import current_theme, mark
from hds.gui.theme.tokens import LOGO_SIZE
from hds.gui.wires_table import WiresTable
from hds.meta import MetaError
from hds.yaml_writer import DocError, HarnessDoc

FILE_FILTER = "WireViz harness (*.yml *.yaml);;All files (*)"
OPEN_ERRORS = (DocError, HarnessError, MetaError, OSError, yaml.YAMLError, UnicodeDecodeError)

Answer = Literal["save", "discard", "cancel"]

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

        self.canvas = HarnessCanvas(self.store)
        self.wires = WiresTable(self.store)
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
        try:
            self.store.open(path)
        except OPEN_ERRORS as exc:
            self.show_message(f"Cannot open {Path(path).name}: {exc}")
            return False
        self.tabs.setCurrentWidget(self.harness_page)
        self.canvas.fit()
        self.show_message(f"Opened {Path(path).name}.")
        return True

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
        try:
            self.store.save(path)
        except (DocError, HarnessError, MetaError, OSError) as exc:
            self.show_message(f"Cannot save {path.name}: {exc}")
            return False
        self.show_message(f"Saved {path.name}.")
        return True

    def closeEvent(self, event: QCloseEvent) -> None:
        if not self.confirm_discard():
            event.ignore()
            return
        for dialog in self.dialogs.values():
            dialog.close()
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
