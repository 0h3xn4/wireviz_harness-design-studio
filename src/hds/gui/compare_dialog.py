# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The window File > Compare with file… (REC-19): the open harness against another file of the
harness, such as a copy that a supplier or a colleague sent back, with the logic of
`harness-design-studio diff OLD NEW` (`hds.diff`)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QWidget,
)

from hds.gui import strings as S
from hds.gui.commands import DocStore
from hds.gui.dialogs import (
    _KEY,
    Dialog,
    _button_row,
    _check_size,
    _fade,
    _keep_place,
    _Recheck,
    breakable,
    document_view,
    note_label,
)
from hds.gui.icons import icon


def ask_compare_file(parent: QWidget, start: Path | None) -> Path | None:
    """The harness file (`.yml`) that the person chooses, or None. The file dialog starts in
    `start` (the folder of the open harness); no path is remembered."""
    chosen, _ = QFileDialog.getOpenFileName(
        parent, S.COMPARE_CHOOSE, str(start) if start is not None else "", S.COMPARE_FILTER
    )
    return Path(chosen) if chosen else None


class CompareDialog(Dialog):
    """File > Compare with file…: compares the open harness, as Save would write it (the unsaved
    edits too), with another harness file and its sidecar, as `diff` does (`hds.diff`). "Added"
    is in the other file and not in the open harness, "removed" the other way round. It lists
    each object that differs (kind, name, change, fields) read-only. The other file is read for
    this comparison only: the window keeps its path while it is open (for "Compare again"),
    nothing is stored and nothing is written. "Show" selects the connector, pin, cable or wire of
    the selected row on the canvas; "Copy" puts the report of the command on the clipboard."""

    show_items = Signal(list)  # list[str] of selection ids

    def __init__(
        self,
        store: DocStore,
        config_dir: Callable[[], Path | None] = lambda: None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(S.COMPARE_TITLE, parent)
        self.store = store
        self.config_dir = config_dir
        self.other: Path | None = None
        self.result: Any = None  # the last `hds.diff.HarnessDiff`
        self.stale = False  # the harness changed after the comparison: the list is old
        self.file_line = note_label(S.COMPARE_NO_FILE)
        self.choose_button = QPushButton(S.COMPARE_CHOOSE_BUTTON)
        file_row = QHBoxLayout()
        file_row.addWidget(self.file_line, 1)
        file_row.addWidget(self.choose_button, 0, Qt.AlignmentFlag.AlignTop)
        self.box.addLayout(file_row)
        self.summary = note_label(S.COMPARE_STORES_NOTHING)
        self.box.addWidget(self.summary)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(list(S.COMPARE_COLUMNS))
        self.tree.setAccessibleName(S.COMPARE_DIFFERENCES)
        self.tree.setRootIsDecorated(False)
        self.tree.setWordWrap(True)
        self.tree.itemSelectionChanged.connect(self._update_buttons)
        self.tree.itemActivated.connect(lambda *_: self.show_selected())  # double-click, Enter
        self._fade = _fade(self.tree)
        self.box.addWidget(self.tree, 1)
        self.resize(*_check_size(self))
        self.recheck = _Recheck(self, lambda: self.run())
        self.note = note_label(S.COMPARE_SELECT)
        self.box.addWidget(self.note)
        self.run_button = QPushButton(icon("check"), S.COMPARE_AGAIN)
        self.show_button = QPushButton(S.SHOW)
        self.show_button.setToolTip(S.COMPARE_SHOW_TIP)
        self.copy_button = QPushButton(S.ICD_COPY)
        self.copy_button.setToolTip(S.COMPARE_COPY_TIP)
        close = QPushButton(S.CLOSE)
        self.choose_button.clicked.connect(lambda _checked=False: self.choose())
        self.run_button.clicked.connect(lambda _checked=False: self.run())
        self.show_button.clicked.connect(self.show_selected)
        self.copy_button.clicked.connect(self.copy)
        close.clicked.connect(self.close)
        for b in (self.choose_button, self.run_button, self.show_button, self.copy_button, close):
            b.setAutoDefault(False)  # Enter in the list shows the row; it presses no button
        self.box.addLayout(_button_row(self.run_button, self.show_button, self.copy_button, close))
        self._changes: list[Any] = []
        store.changed.connect(self._stale)
        self._update_buttons()

    def choose(self) -> Any:
        """Ask for the other file and compare with it; None when the person cancels."""
        path = self.store.path
        chosen = ask_compare_file(self, path.parent if path is not None else None)
        return self.run(chosen) if chosen is not None else None

    def _stale(self) -> None:
        """The harness changed: the list is old. Grey it until the next comparison, which runs
        by itself soon unless the last one was slow (as the Check window, UX-CHECK-01)."""
        if self.other is not None and (self.result is not None or self.stale):
            self.stale = True
            self.tree.setEnabled(False)
            self._fade.setEnabled(True)
            self._update_buttons()
            soon = self.recheck.start()
            self.summary.setText(S.CHECK_RUNNING if soon else self.recheck.stale_text())

    def run(self, other: Path | None = None) -> Any:
        """Compare the open harness with `other` (default: the file of the last comparison).
        Returns the `HarnessDiff`, or None when it cannot run (the window says why)."""
        same = other is None or (self.other is not None and Path(other) == self.other)
        restore = _keep_place(self.tree) if same else None
        result = self.recheck.timed(lambda: self._run(other))
        if restore is not None:
            restore()
        return result

    def _run(self, other: Path | None) -> Any:
        from hds.diff import diff_views, load_file

        if other is not None:
            self.other = Path(other)
        self.file_line.setText(
            breakable(S.COMPARE_FILE.format(path=self.other))
            if self.other is not None
            else S.COMPARE_NO_FILE
        )
        self.tree.clear()
        self.tree.setEnabled(True)
        self._fade.setEnabled(False)
        self.stale = False
        self._changes = []
        self.result = None
        self._update_buttons()
        if self.other is None:
            return None
        path = self.store.path
        mine = path.name if path is not None else S.UNTITLED
        try:
            view = document_view(self.store, self.config_dir())
            result = diff_views(view, load_file(self.other), mine, str(self.other))
        except (OSError, ValueError) as exc:  # HarnessError, MetaError, a YAML error
            self.summary.setText(breakable(S.COMPARE_CANNOT_RUN.format(error=exc)))
            return None
        self.result = result
        self._fill(result, mine)
        return result

    def _fill(self, result: Any, mine: str) -> None:
        from hds.diff import fields_text

        if result.equal:
            self.summary.setText(S.COMPARE_EQUAL.format(name=mine))
        else:
            n = result.counts()
            self.summary.setText(S.COMPARE_DIFFERENT.format(name=mine, **n))
        for c in result.changes:
            fields = fields_text(c)
            item = QTreeWidgetItem(self.tree, [c.kind, c.id, S.COMPARE_CHANGE[c.change], fields])
            item.setData(0, _KEY, (c.kind, c.id, c.change, fields))
            item.setToolTip(3, fields)
            item.setData(0, Qt.ItemDataRole.UserRole, len(self._changes))
            self._changes.append(c)
        width = max(self.width(), self.tree.viewport().width())
        for column, share in ((0, 6), (1, 6), (2, 8)):
            self.tree.resizeColumnToContents(column)
            most = max(80, width // share)
            if self.tree.columnWidth(column) > most:
                self.tree.setColumnWidth(column, most)
        self._update_buttons()

    def selected_change(self) -> Any:
        items = self.tree.selectedItems()
        if len(items) != 1:
            return None
        index = items[0].data(0, Qt.ItemDataRole.UserRole)
        return self._changes[index] if isinstance(index, int) else None

    def targets_of(self, change: Any) -> list[str]:
        """The selection ids of the object of a row in the open harness (none when it is only in
        the other file, or names no part of the canvas)."""
        from hds.gui.lookup import target_items

        name = change.id.split(" -> ")[0] if change.kind == "mate" else change.id
        if change.kind in ("harness", "sidecar harness", "waiver", "change"):
            return []
        return target_items(self.store.doc, name)

    def _update_buttons(self) -> None:
        from hds.diff import fields_text

        c = None if self.stale else self.selected_change()
        self.run_button.setEnabled(self.other is not None)
        self.copy_button.setEnabled(self.result is not None and not self.stale)
        self.show_button.setEnabled(c is not None and bool(self.targets_of(c)))
        if c is None:
            self.note.setText(S.COMPARE_SELECT)
        else:  # the whole row (the column may cut it off)
            self.note.setText(f"{c.kind} {c.id}: {S.COMPARE_CHANGE[c.change]}. {fields_text(c)}")

    def show_selected(self) -> list[str]:
        """Select the object of the selected row on the canvas. Returns the selection ids."""
        c = None if self.stale else self.selected_change()
        ids = self.targets_of(c) if c is not None else []
        if not ids:
            self.note.setText(S.COMPARE_NOTHING_TO_SHOW)
            return []
        self.show_items.emit(ids)
        return ids

    def copy(self) -> str:
        """Put the report on the clipboard, as `diff` prints it. Returns the text."""
        if self.result is None or self.stale:
            return ""
        text = str(self.result.to_text())
        QGuiApplication.clipboard().setText(text)
        self.note.setText(S.ICD_COPIED)
        return text
