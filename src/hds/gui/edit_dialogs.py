# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Three small windows of the Workbench: Find, Open example and Connect by signal names.

- `FindDialog` (Edit > Find, Ctrl+F): type a part of a name or a signal; the list shows the
  connectors, pins, cables and wires that hold it. Click a row (or press Enter) to select the
  item and show it on the canvas.
- `ExampleDialog` (File > Open example…): choose an example and a folder; "Copy and open" copies
  the `.yml`, its sidecar and the config folder into that folder (`hds.example_copy`) and opens
  the copy. One dialog, no steps.
- `ConnectDialog` (Edit > Connect by signal names…): for two connectors, the list of the wires
  between pins with the same signal name (or the two ends of one line, TX and RX). Clear the
  rows you do not want; "Add wires" adds the others in one undo step.

Each dialog is non-modal (`hds.gui.dialogs.Dialog`)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFormLayout,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QWidget,
)

from hds.example_copy import Example, ExampleError, copy_example, list_examples
from hds.gui.commands import DocStore, wire_id
from hds.gui.dialogs import Dialog, _button_row, _FolderRow, note_label
from hds.gui.lookup import Match, find_items, signal_matches
from hds.gui.theme import mark
from hds.yaml_writer import HarnessDoc

ITEM = Qt.ItemDataRole.UserRole


class FindDialog(Dialog):
    """Find a connector, a pin (by its name or signal), a cable or a wire by name."""

    show_items = Signal(list)  # list[str] of selection ids

    def __init__(self, store: DocStore, parent: QWidget | None = None) -> None:
        super().__init__("Find", parent)
        self.store = store
        self.text = QLineEdit()
        self.text.setPlaceholderText("A name or a signal, for example J1, J1:3, CAN_H or W2")
        self.text.setAccessibleName("Find")
        self.box.addWidget(self.text)
        self.results = QListWidget()
        self.results.setAccessibleName("Found items")
        self.box.addWidget(self.results, 1)
        self.note = note_label()
        self.box.addWidget(self.note)
        self.show_button = QPushButton("Show")
        mark(self.show_button, "primary")
        close = QPushButton("Close")
        self.show_button.clicked.connect(self.show_current)
        close.clicked.connect(self.close)
        self.box.addLayout(_button_row(self.show_button, close))
        self.text.textChanged.connect(self.search)
        self.text.returnPressed.connect(self._first)
        self.results.itemActivated.connect(lambda _item: self.show_current())
        self.results.itemClicked.connect(lambda _item: self.show_current())
        store.changed.connect(self.search)
        self.search()

    def present(self) -> None:
        super().present()
        self.text.setFocus()
        self.text.selectAll()

    def search(self) -> int:
        """List the items that hold the text. Returns how many there are."""
        found = find_items(self.store.doc, self.text.text())
        self.results.clear()
        for f in found:
            item = QListWidgetItem(f.text)
            item.setData(ITEM, f.item)
            self.results.addItem(item)
        if not self.text.text().strip():
            self.note.setText("Type a part of a name or a signal.")
        else:
            self.note.setText(f"{len(found)} found." if found else "Nothing found.")
        self.show_button.setEnabled(bool(found))
        return len(found)

    def _first(self) -> None:
        if self.results.count() and self.results.currentRow() < 0:
            self.results.setCurrentRow(0)
        self.show_current()

    def show_current(self) -> str | None:
        """Select the current item of the list and show it on the canvas."""
        item = self.results.currentItem()
        if item is None:
            return None
        target = str(item.data(ITEM))
        self.show_items.emit([target])
        return target


class ExampleDialog(Dialog):
    """Copy an example into a folder and open the copy."""

    def __init__(
        self,
        open_copy: Callable[[Path, Path | None], bool],
        parent: QWidget | None = None,
        examples: list[Example] | None = None,
    ) -> None:
        super().__init__("Open example", parent)
        self.open_copy = open_copy
        self.examples = examples if examples is not None else list_examples()
        self.box.addWidget(
            note_label(
                "Choose an example and a folder. The example, its sidecar and its config folder "
                "are copied into the folder, then the copy opens. All data of the examples is "
                "fictitious (EXAMPLE)."
            )
        )
        self.list = QListWidget()
        self.list.setAccessibleName("Examples")
        for ex in self.examples:
            item = QListWidgetItem(f"{ex.path.name}: {ex.about}" if ex.about else ex.path.name)
            item.setData(ITEM, ex.name)
            self.list.addItem(item)
        if self.examples:
            self.list.setCurrentRow(0)
        self.box.addWidget(self.list, 1)
        self.folder = _FolderRow("Folder for the copy")
        form = QFormLayout()
        form.addRow("Copy into", self.folder)
        self.box.addLayout(form)
        self.outcome = note_label()
        self.box.addWidget(self.outcome)
        self.copy_button = QPushButton("Copy and open")
        mark(self.copy_button, "primary")
        close = QPushButton("Close")
        self.copy_button.clicked.connect(self.copy)
        close.clicked.connect(self.close)
        self.box.addLayout(_button_row(self.copy_button, close))
        if not self.examples:
            self.outcome.setText("The examples are not installed.")
            self.copy_button.setEnabled(False)

    def chosen(self) -> Example | None:
        item = self.list.currentItem()
        if item is None:
            return None
        name = item.data(ITEM)
        return next((e for e in self.examples if e.name == name), None)

    def copy(self) -> Path | None:
        """Copy the chosen example and open it. Returns the new `.yml`, or None."""
        example = self.chosen()
        folder = self.folder.folder()
        if example is None:
            self.outcome.setText("Choose an example.")
            return None
        if folder is None:
            self.outcome.setText("Choose a folder for the copy.")
            return None
        try:
            yml, config = copy_example(example, folder)
        except ExampleError as exc:
            self.outcome.setText(str(exc))
            return None
        if not self.open_copy(yml, config):
            self.outcome.setText(f"Copied to {folder}. The copy is not open.")
            return yml
        self.outcome.setText(f"Copied {example.path.name} to {folder} and opened it.")
        self.close()
        return yml


class ConnectDialog(Dialog):
    """The wires between two connectors by equal (or matching) signal names."""

    def __init__(self, store: DocStore, a: str, b: str, parent: QWidget | None = None) -> None:
        super().__init__("Connect by signal names", parent)
        self.store = store
        self.a, self.b = a, b
        self.box.addWidget(
            note_label(
                f"Wires between {a} and {b}, by signal names. Each wire is a cable of its own. "
                "Clear the rows you do not want."
            )
        )
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels([f"{a} pin", "Signal", f"{b} pin", "Signal", "Match"])
        self.tree.setRootIsDecorated(False)
        self.tree.setAccessibleName("Proposed wires")
        self.box.addWidget(self.tree, 1)
        self.outcome = note_label()
        self.box.addWidget(self.outcome)
        self.add_button = QPushButton("Add wires")
        mark(self.add_button, "primary")
        close = QPushButton("Close")
        self.add_button.clicked.connect(self.add)
        close.clicked.connect(self.close)
        self.box.addLayout(_button_row(self.add_button, close))
        self.matches: list[Match] = []
        store.changed.connect(self.fill)
        self.fill()

    def fill(self) -> list[Match]:
        """Show the proposal for the document as it is now."""
        self.tree.clear()
        doc = self.store.doc
        if self.a not in doc.connectors or self.b not in doc.connectors:
            self.matches = []
            self.outcome.setText("A connector is no longer in the harness.")
        else:
            self.matches = signal_matches(doc, self.a, self.b)
            words = {"equal": "same name", "counterpart": "two ends of a line"}
            for m in self.matches:
                row = [m.pin_a, m.signal_a, m.pin_b, m.signal_b, words[m.relation]]
                item = QTreeWidgetItem(self.tree, row)
                item.setCheckState(0, Qt.CheckState.Checked)
            self.outcome.setText(
                f"{len(self.matches)} wires to add."
                if self.matches
                else "No pins of the two connectors have matching signal names (or they have "
                "wires between them already)."
            )
        for col in range(self.tree.columnCount()):
            self.tree.resizeColumnToContents(col)
        self.add_button.setEnabled(bool(self.matches))
        return self.matches

    def chosen(self) -> list[Match]:
        out = []
        for i, m in enumerate(self.matches):
            item = self.tree.topLevelItem(i)
            if item is not None and item.checkState(0) == Qt.CheckState.Checked:
                out.append(m)
        return out

    def add(self) -> list[tuple[str, int]]:
        """Add the checked wires in one undo step. Returns the new wires."""
        chosen = self.chosen()
        if not chosen:
            self.outcome.setText("Check at least one row.")
            return []
        a, b = self.a, self.b

        def edit(doc: HarnessDoc) -> list[tuple[str, int]]:
            return [doc.add_wire((a, m.pin_a), (b, m.pin_b)) for m in chosen]

        made = self.store.apply(f"Connect {a} and {b} by signal names", edit)
        if made is None:
            return []
        self.store.select([wire_id(*w) for w in made])
        self.store.message.emit(f"Added {len(made)} wires between {a} and {b}.")
        self.fill()
        self.outcome.setText(f"Added {len(made)} wires. " + self.outcome.text())
        return made
