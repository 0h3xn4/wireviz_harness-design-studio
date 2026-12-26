# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The window Check against ICD: the harness against an ICD wire list or a KiCad netlist."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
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
    config_line,
    document_view,
    note_label,
)
from hds.gui.icons import icon


# ---- check against an ICD ------------------------------------------------------------------------
def ask_icd_file(parent: QWidget, start: Path | None) -> Path | None:
    """The ICD file that the person chooses (a wire list or a KiCad netlist), or None. The file
    dialog starts in `start` (the folder of the harness); no path is remembered."""
    chosen, _ = QFileDialog.getOpenFileName(
        parent, S.ICD_CHOOSE, str(start) if start is not None else "", S.ICD_FILTER
    )
    return Path(chosen) if chosen else None


def _connections(n: int) -> str:
    return S.ICD_ONE_CONNECTION if n == 1 else S.ICD_CONNECTIONS.format(n=n)


class IcdDialog(Dialog):
    """Design > Check against ICD…: compares the harness, as Save and Export would write it, with
    an ICD wire list (`.csv`, `.tsv`, `.xlsx`, `.ods`) or a KiCad netlist (`.net`), with the
    logic of `harness-design-studio verify --against` (`hds.verify_icd.verify`, the signal map of
    the reviewed `naming.json` and the KiCad settings of `library.json` of the config folder). It
    lists each difference (kind, ICD rows, harness wires, text) read-only. The ICD is read for
    this check only: the window keeps its path while it is open (for "Check again"), nothing is
    stored, and the `.yml` and the sidecar are not written. "Show" selects the wires of the
    selected difference on the canvas (`show_items`); "Copy" puts the report of the command on
    the clipboard."""

    show_items = Signal(list)  # list[str] of selection ids

    def __init__(
        self,
        store: DocStore,
        config_dir: Callable[[], Path | None] = lambda: None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(S.ICD_TITLE, parent)
        self.store = store
        self.config_dir = config_dir
        self.icd: Path | None = None
        self.result: Any = None  # the last `hds.verify_icd.Verification`
        self.stale = False  # the harness changed after the check: the list is old
        self.config_line = note_label()
        self.box.addWidget(self.config_line)
        self.file_line = note_label(S.ICD_NO_FILE)
        self.choose_button = QPushButton(S.ICD_CHOOSE_BUTTON)
        file_row = QHBoxLayout()
        file_row.addWidget(self.file_line, 1)
        file_row.addWidget(self.choose_button, 0, Qt.AlignmentFlag.AlignTop)
        self.box.addLayout(file_row)
        self.summary = note_label(S.ICD_STORES_NOTHING)
        self.box.addWidget(self.summary)
        self.renamed = note_label()
        self.renamed.setVisible(False)
        self.box.addWidget(self.renamed)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(list(S.ICD_COLUMNS))
        self.tree.setAccessibleName(S.ICD_DIFFERENCES)
        self.tree.setRootIsDecorated(False)
        self.tree.setWordWrap(True)
        self.tree.itemSelectionChanged.connect(self._update_buttons)
        self.tree.itemActivated.connect(lambda *_: self.show_selected())  # double-click, Enter
        self._fade = _fade(self.tree)
        self.box.addWidget(self.tree, 1)
        self.resize(*_check_size(self))
        self.recheck = _Recheck(self, lambda: self.run())
        self.note = note_label(S.ICD_SELECT)
        self.box.addWidget(self.note)
        self.run_button = QPushButton(icon("check"), S.CHECK_AGAIN)
        self.show_button = QPushButton(S.SHOW)
        self.show_button.setToolTip(S.ICD_SHOW_TIP)
        self.copy_button = QPushButton(S.ICD_COPY)
        self.copy_button.setToolTip(S.ICD_COPY_TIP)
        close = QPushButton(S.CLOSE)
        self.choose_button.clicked.connect(lambda _checked=False: self.choose())
        self.run_button.clicked.connect(lambda _checked=False: self.run())
        self.show_button.clicked.connect(self.show_selected)
        self.copy_button.clicked.connect(self.copy)
        close.clicked.connect(self.close)
        for b in (self.choose_button, self.run_button, self.show_button, self.copy_button, close):
            b.setAutoDefault(False)  # Enter in the list shows the difference; it presses no button
        self.box.addLayout(_button_row(self.run_button, self.show_button, self.copy_button, close))
        self._findings: list[Any] = []
        store.changed.connect(self._stale)
        self._update_buttons()

    def choose(self) -> Any:
        """Ask for the ICD file and check against it; None when the person cancels."""
        path = self.store.path
        chosen = ask_icd_file(self, path.parent if path is not None else None)
        return self.run(chosen) if chosen is not None else None

    def _stale(self) -> None:
        """The harness changed: the differences are old. Grey them until the next check, which
        runs by itself soon unless the last one was slow (UX-CHECK-01)."""
        if self.icd is not None and (self.result is not None or self.stale):
            self.stale = True
            self.tree.setEnabled(False)
            self._fade.setEnabled(True)
            self._update_buttons()
            soon = self.recheck.start()
            self.summary.setText(S.CHECK_RUNNING if soon else self.recheck.stale_text())

    def run(self, icd: Path | None = None) -> Any:
        """Check the harness against `icd` (default: the ICD of the last check). Returns the
        `Verification`, or None when the check cannot run (the window says why). With the same
        ICD, the selected difference and the scroll position stay."""
        same = icd is None or (self.icd is not None and Path(icd) == self.icd)
        restore = _keep_place(self.tree) if same else None
        result = self.recheck.timed(lambda: self._run(icd))
        if restore is not None:
            restore()
        return result

    def _run(self, icd: Path | None) -> Any:
        from hds.config import library_kicad
        from hds.verify_icd import verify

        if icd is not None:
            self.icd = Path(icd)
        self.show_file()
        self.tree.clear()
        self.tree.setEnabled(True)
        self._fade.setEnabled(False)
        self.stale = False
        self._findings = []
        self.result = None
        self.renamed.setVisible(False)
        doc = self.store.doc
        path = self.store.path
        line = config_line(self.config_dir(), doc.meta.harness.kind, path is not None, path)
        self.config_line.setText(breakable(line))
        self._update_buttons()
        if self.icd is None:
            return None
        try:
            view = document_view(self.store, self.config_dir())
            result = verify(view, self.icd, library_kicad(self.config_dir()))
        except (OSError, ValueError) as exc:  # IcdError, WiresError, HarnessError, ConfigError
            self.summary.setText(breakable(S.ICD_CANNOT_RUN.format(error=exc)))
            return None
        path = self.store.path
        self.result = replace(result, harness=path.name if path is not None else S.UNTITLED)
        self._fill(self.result)
        return self.result

    def show_file(self) -> None:
        """The line of the ICD file; a long path breaks at its separators (`breakable`)."""
        self.file_line.setText(
            breakable(S.ICD_FILE.format(path=self.icd)) if self.icd is not None else S.ICD_NO_FILE
        )

    def _fill(self, result: Any) -> None:
        connections = _connections(result.connections)
        n = len(result.findings)
        if result.ok:
            self.summary.setText(S.ICD_MATCH.format(connections=connections))
        else:
            counts = ", ".join(f"{v} {k}" for k, v in result.counts().items())
            text = S.ICD_ONE_DIFFERENT if n == 1 else S.ICD_DIFFERENT
            self.summary.setText(text.format(n=n, counts=counts, connections=connections))
        if result.renamed:
            self.renamed.setText(breakable(S.ICD_RENAMED.format(lines="; ".join(result.renamed))))
            self.renamed.setVisible(True)
        for f in result.findings:
            icd_text, wires = ", ".join(f.icd), ", ".join(f.harness)
            item = QTreeWidgetItem(self.tree, [f.kind, icd_text, wires, f.message])
            item.setData(0, _KEY, (f.kind, icd_text, wires, f.message))
            item.setToolTip(3, f.message)
            item.setData(0, Qt.ItemDataRole.UserRole, len(self._findings))
            self._findings.append(f)
        width = max(self.width(), self.tree.viewport().width())
        for column, share in ((0, 6), (1, 5), (2, 5)):
            self.tree.resizeColumnToContents(column)
            most = max(80, width // share)
            if self.tree.columnWidth(column) > most:
                self.tree.setColumnWidth(column, most)
        self._update_buttons()

    def selected_finding(self) -> Any:
        items = self.tree.selectedItems()
        if len(items) != 1:
            return None
        index = items[0].data(0, Qt.ItemDataRole.UserRole)
        return self._findings[index] if isinstance(index, int) else None

    def targets_of(self, finding: Any) -> list[str]:
        from hds.gui.lookup import target_items

        return target_items(self.store.doc, "+".join(finding.harness))

    def _update_buttons(self) -> None:
        f = None if self.stale else self.selected_finding()
        self.run_button.setEnabled(self.icd is not None)
        self.copy_button.setEnabled(self.result is not None and not self.stale)
        self.show_button.setEnabled(f is not None and bool(self.targets_of(f)))
        if f is None:
            self.note.setText(S.ICD_SELECT)
        else:  # the whole text of the difference (the column may cut it off)
            self.note.setText(" ".join([f.message, *([] if f.harness else [S.ICD_NO_WIRES])]))

    def show_selected(self) -> list[str]:
        """Select the wires of the selected difference on the canvas. Returns the selection
        ids."""
        f = None if self.stale else self.selected_finding()
        ids = self.targets_of(f) if f is not None else []
        if not ids:
            self.note.setText(S.ICD_NO_WIRES)
            return []
        self.show_items.emit(ids)
        return ids

    def copy(self) -> str:
        """Put the report on the clipboard, as `verify --against` prints it. Returns the text."""
        if self.result is None or self.stale:
            return ""
        text = str(self.result.to_text())
        QGuiApplication.clipboard().setText(text)
        self.note.setText(S.ICD_COPIED)
        return text
