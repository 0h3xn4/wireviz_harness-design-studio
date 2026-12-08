# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The connector library window of the Workbench (`hds.library`).

A non-modal window: the library folder, a search box, the entries, a preview of the pins of the
selected entry (pin, pin label, sidecar pin data), "Add to harness" (one undo step; the next free
name) and "Save selection" (the selected connector of the harness goes to the library)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QLineEdit, QPushButton, QTreeWidget, QTreeWidgetItem, QWidget

from hds.gui.commands import EDIT_ERRORS, DocStore, conn_id, split_id
from hds.gui.dialogs import Dialog, _button_row, _FolderRow, note_label, place_new
from hds.gui.theme import mark
from hds.library import Library, LibraryEntry, add_entry, load_library, save_entry
from hds.yaml_writer import HarnessDoc

ENTRY_COLUMNS = ("Entry", "Type", "Pins")
PIN_COLUMNS = ("Pin", "Pin label", "Pin data")


def pin_data(entry: LibraryEntry, pin: str) -> str:
    """The sidecar data of a pin in one line (`direction: out, level: 28V`)."""
    return ", ".join(f"{k}: {v}" for k, v in entry.pin(pin).to_dict().items())


class LibraryWindow(Dialog):
    """Search the connector library, preview an entry, add it to the harness, save a connector
    of the harness to the library."""

    added = Signal(str)  # the name of the new connector

    def __init__(
        self,
        store: DocStore,
        config_folder: Callable[[], Path | None] = lambda: None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__("Connector library", parent)
        self.store = store
        self.config_folder = config_folder
        self.library: Library | None = None
        self.box.addWidget(
            note_label(
                "The library is a folder of WireViz .yml files. Each connector in them is an "
                "entry. Its pin data is in the .meta.yaml file next to it."
            )
        )
        self.folder = _FolderRow("Library folder")
        self.box.addWidget(self.folder)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search: name, type, part, pin or pin label")
        self.search.setClearButtonEnabled(True)
        self.box.addWidget(self.search)
        self.entries = QTreeWidget()
        self.entries.setHeaderLabels(list(ENTRY_COLUMNS))
        self.entries.setRootIsDecorated(False)
        self.box.addWidget(self.entries, 1)
        self.preview = QTreeWidget()
        self.preview.setHeaderLabels(list(PIN_COLUMNS))
        self.preview.setRootIsDecorated(False)
        self.box.addWidget(self.preview, 1)
        self.outcome = note_label()
        # a line of about 70 characters; a width in characters follows the font and the scale
        self.outcome.setMinimumWidth(self.outcome.fontMetrics().averageCharWidth() * 70)
        self.box.addWidget(self.outcome)
        self.save_name = QLineEdit()
        self.save_name.setPlaceholderText("Entry name for Save selection (default: connector)")
        self.box.addWidget(self.save_name)
        self.add_button = QPushButton("Add to harness")
        mark(self.add_button, "primary")
        self.save_button = QPushButton("Save selection")
        self.save_button.setToolTip("Save the selected connector of the harness to the library")
        close = QPushButton("Close")
        self.add_button.clicked.connect(self.add_selected)
        self.save_button.clicked.connect(self.save_selection)
        close.clicked.connect(self.close)
        self.box.addLayout(_button_row(self.add_button, self.save_button, close))
        self.folder.edit.textChanged.connect(self.refresh)
        self.search.textChanged.connect(self.fill)
        self.entries.currentItemChanged.connect(self._show_preview)
        store.selection_changed.connect(self._update_buttons)
        self._update_buttons()

    # ---- the library ------------------------------------------------------------------------
    def present(self) -> None:
        if not self.folder.edit.text():
            from hds.config import ConfigError, library_folder

            try:
                folder = library_folder(self.config_folder())
            except ConfigError as exc:
                self.outcome.setText(str(exc))
                folder = None
            if folder is not None:
                self.folder.edit.setText(str(folder))  # refresh() follows
        else:
            self.refresh()  # the files can have changed since the window was open
        super().present()

    def refresh(self) -> Library | None:
        """Read the library folder again."""
        folder = self.folder.folder()
        self.library = None
        if folder is None:
            self.outcome.setText("Choose the library folder.")
        elif not folder.is_dir():
            self.outcome.setText(f"There is no folder {folder}.")
        else:
            try:
                self.library = load_library(folder)
            except (OSError, ValueError) as exc:
                self.outcome.setText(f"Cannot read the library: {exc}")
                self.fill()
                return None
            problems = self.library.problems
            text = f"{len(self.library.entries)} entries."
            if problems:
                path, why = problems[0]
                text += f" {len(problems)} files cannot be read. First: {path.name}: {why}"
            self.outcome.setText(text)
        self.fill()
        return self.library

    def fill(self) -> None:
        """List the entries that match the search."""
        current = self.selected_entry()
        self.entries.clear()
        found = self.library.search(self.search.text()) if self.library else []
        items = []
        for e in found:
            item = QTreeWidgetItem(
                [e.name, ", ".join(x for x in (e.type, e.subtype) if x), str(len(e.pins))]
            )
            item.setData(0, Qt.ItemDataRole.UserRole, e.name)
            self.entries.addTopLevelItem(item)
            items.append(item)
        keep = [i for i, e in zip(items, found, strict=True) if current and e.name == current.name]
        if keep or items:
            self.entries.setCurrentItem((keep or items)[0])
        for i in range(len(ENTRY_COLUMNS)):
            self.entries.resizeColumnToContents(i)
        self._show_preview()

    def selected_entry(self) -> LibraryEntry | None:
        item = self.entries.currentItem()
        if item is None or self.library is None:
            return None
        name = item.data(0, Qt.ItemDataRole.UserRole)
        return next((e for e in self.library.entries if e.name == name), None)

    def select_entry(self, name: str) -> bool:
        for i in range(self.entries.topLevelItemCount()):
            item = self.entries.topLevelItem(i)
            if item is not None and item.data(0, Qt.ItemDataRole.UserRole) == name:
                self.entries.setCurrentItem(item)
                return True
        return False

    def _show_preview(self) -> None:
        self.preview.clear()
        entry = self.selected_entry()
        if entry is not None:
            for pin in entry.pins:
                row = [pin, entry.signals.get(pin, ""), pin_data(entry, pin)]
                self.preview.addTopLevelItem(QTreeWidgetItem(row))
            for i in range(len(PIN_COLUMNS)):
                self.preview.resizeColumnToContents(i)
        self._update_buttons()

    # ---- add and save -----------------------------------------------------------------------
    def selected_connector(self) -> str | None:
        """The connector of the first selected connector or pin of the harness."""
        for item in self.store.selection:
            kind, *rest = split_id(item)
            if kind in ("conn", "pin") and rest[0] in self.store.doc.connectors:
                return rest[0]
        return None

    def _update_buttons(self) -> None:
        self.add_button.setEnabled(self.selected_entry() is not None)
        self.save_button.setEnabled(self.selected_connector() is not None)

    def add_selected(self) -> str | None:
        """Add the selected entry to the harness in one undo step. Returns the new name."""
        entry = self.selected_entry()
        if entry is None:
            self.outcome.setText("Select an entry.")
            return None

        def edit(doc: HarnessDoc) -> str:
            cid = add_entry(doc, entry)
            place_new(doc, cid)
            return cid

        cid = self.store.apply(f"Add {entry.name} from the library", edit)
        if cid is None:
            self.outcome.setText(f"Cannot add {entry.name}; see the status bar.")
            return None
        self.store.select([conn_id(cid)])
        self.outcome.setText(f"Added {cid} from the entry {entry.name}.")
        self.store.message.emit(f"Added connector {cid} from the library.")
        self.added.emit(cid)
        return cid

    def save_selection(self) -> Path | None:
        """Save the selected connector of the harness to the library. Returns the entry file."""
        cid = self.selected_connector()
        folder = self.folder.folder()
        if cid is None:
            self.outcome.setText("Select a connector of the harness.")
            return None
        if folder is None:
            self.outcome.setText("Choose the library folder.")
            return None
        name = self.save_name.text().strip() or None
        try:
            path, _ = save_entry(self.store.doc, cid, folder, name)
        except (*EDIT_ERRORS, OSError) as exc:
            self.outcome.setText(f"Cannot save {cid}: {exc}")
            return None
        self.save_name.clear()
        self.search.clear()
        self.refresh()
        self.select_entry(path.stem)
        self.outcome.setText(f"Saved {cid} to the library as {path.name}.")
        self.store.message.emit(f"Saved connector {cid} to the library.")
        return path
