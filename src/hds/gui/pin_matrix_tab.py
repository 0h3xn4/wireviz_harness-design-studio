# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The Pin matrix tab: the quick review table of the harness, read only.

The same content as the sheet *Pin matrix* of the harness plan (`hds.pin_matrix`, which the
test compares with the plan): one block per connector or splice, a row per wire at its A end
(pin, pin label, wire, colour, colour name, gauge, length, unit), and the far pin and pin label
in the column pair of the far connector; `not connected` for a pin without a wire.

- The table follows the document: after each change (edit, undo, redo, open) it reads the
  harness again. While the tab is hidden it only notes the change and reads the harness when it
  shows (about 0.1 s for 2,000 wires).
- A double click (or Enter) on the row of a wire selects that wire on the canvas (the signal
  `show_items`, which the main window connects to its Find and show); the row of a shield
  selects its cable; the row of a pin without a wire selects the pin, and a heading row its
  connector (UX-WIRES-11: such a row did nothing)."""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import (
    QAbstractTableModel,
    QModelIndex,
    QPersistentModelIndex,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import QFont, QKeyEvent, QShowEvent
from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QTableView, QVBoxLayout, QWidget

from hds.adapter import HarnessError, view_of
from hds.gui import strings as S
from hds.gui.a11y import mark_sheet
from hds.gui.commands import DocStore, cable_id, conn_id, pin_id, wire_id
from hds.gui.dialogs import note_label
from hds.gui.theme import current_theme
from hds.meta import MetaError
from hds.pin_matrix import PinMatrix, pin_matrix

_Index = QModelIndex | QPersistentModelIndex


def without_pictures(data: dict[str, Any]) -> dict[str, Any]:
    """The harness without the `image` of its parts: the Pin matrix shows no picture, and a
    picture path of a harness without a file yet (an import) is relative to another folder."""
    out = dict(data)
    for section in ("connectors", "cables"):
        items = data.get(section)
        if isinstance(items, dict):
            out[section] = {
                name: {k: v for k, v in attrs.items() if k != "image"}
                if isinstance(attrs, dict)
                else attrs
                for name, attrs in items.items()
            }
    return out


class PinMatrixModel(QAbstractTableModel):
    """The rows of a `PinMatrix`. The heading row of a block spans all the columns.

    A far-end cell of a pin row is read by a screen reader with its far connector ("PCDU_J7:
    pin 3"): the column heading only says "Far end 1: pin", and which connector that is stands
    in the far row of the block, above (A11Y2-11)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.matrix = PinMatrix((), ())
        self._far_rows: list[int | None] = []
        self._bold = QFont()
        self._bold.setBold(True)

    def set_matrix(self, matrix: PinMatrix) -> None:
        if matrix == self.matrix:
            return
        self.beginResetModel()
        self.matrix = matrix
        self._far_rows = []
        far: int | None = None
        for n, row in enumerate(matrix.rows):
            if row.kind == "heading":
                far = None
            elif row.kind == "far":
                far = n
            self._far_rows.append(far)
        self.endResetModel()

    def _spoken(self, row: int, column: int, text: str) -> str | None:
        """The text a screen reader reads for a far-end cell of a pin row: the far connector's
        heading of the column, then the value. None for any other cell (its text)."""
        far = self._far_rows[row] if row < len(self._far_rows) else None
        if not text or far is None or self.matrix.rows[row].kind != "pin":
            return None
        heads = self.matrix.rows[far].cells
        head = heads[column] if column < len(heads) else ""
        return f"{head} {text}" if head else None

    def rowCount(self, parent: _Index = QModelIndex()) -> int:  # noqa: B008
        return 0 if parent.isValid() else len(self.matrix.rows)

    def columnCount(self, parent: _Index = QModelIndex()) -> int:  # noqa: B008
        return 0 if parent.isValid() else len(self.matrix.head)

    def headerData(
        self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole
    ) -> Any:
        if role != Qt.ItemDataRole.DisplayRole or orientation != Qt.Orientation.Horizontal:
            return None
        return self.matrix.head[section]

    def flags(self, index: _Index) -> Qt.ItemFlag:
        if not index.isValid():
            return Qt.ItemFlag.NoItemFlags
        return Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable  # read only

    def data(self, index: _Index, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if not index.isValid():
            return None
        row = self.matrix.rows[index.row()]
        if role in (
            Qt.ItemDataRole.DisplayRole,
            Qt.ItemDataRole.ToolTipRole,
            Qt.ItemDataRole.AccessibleTextRole,
        ):
            cells = row.cells
            text = cells[index.column()] if index.column() < len(cells) else ""
            if role == Qt.ItemDataRole.AccessibleTextRole:
                return self._spoken(index.row(), index.column(), text)
            return (text or None) if role == Qt.ItemDataRole.ToolTipRole else text
        if role == Qt.ItemDataRole.FontRole and row.kind != "pin":
            return self._bold
        if role == Qt.ItemDataRole.BackgroundRole and row.kind != "pin":
            return current_theme().color("bg.hover")
        return None


class _View(QTableView):
    """Enter on a row does what a double click does."""

    activated_row = Signal(int)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and self.currentIndex().isValid():
            self.activated_row.emit(self.currentIndex().row())
            event.accept()
            return
        super().keyPressEvent(event)


class PinMatrixTab(QWidget):
    """The Pin matrix tab of the main window. See the module text."""

    show_items = Signal(list)  # the selection ids to select and show on the canvas

    def __init__(self, store: DocStore, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.store = store
        self._stale = True
        self.problem = ""  # why the harness cannot be read now ("" when it can)
        self.model = PinMatrixModel(self)
        self.view = _View(self)
        mark_sheet(self.view, S.SHEET_KEYS)  # Tab between cells, Ctrl+Tab leaves
        self.view.setObjectName("pin_matrix")
        self.view.setModel(self.model)
        self.view.setAccessibleName(S.PIN_MATRIX_TABLE)
        self.view.setToolTip(S.PIN_MATRIX_TIP)
        self.view.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.view.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.view.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.view.setWordWrap(False)
        self.view.verticalHeader().setVisible(False)
        header = self.view.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header.setStretchLastSection(True)
        self.view.doubleClicked.connect(lambda index: self.activate(index.row()))
        self.view.activated_row.connect(self.activate)
        self.note = note_label(S.PIN_MATRIX_TEXT)
        self.note.setObjectName("pin_matrix_note")
        layout = QVBoxLayout(self)
        gap = current_theme().space(8)
        layout.setContentsMargins(gap, gap, gap, 0)
        layout.setSpacing(gap)
        layout.addWidget(self.note)
        layout.addWidget(self.view, 1)
        self._timer = QTimer(self)  # several changes in one moment: one read
        self._timer.setSingleShot(True)
        self._timer.setInterval(0)
        self._timer.timeout.connect(self.refresh)
        store.changed.connect(self._changed)

    def _changed(self) -> None:
        self._stale = True
        if self.isVisible():
            self._timer.start()

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        if self._stale:
            self.refresh()

    def refresh(self) -> None:
        """Read the harness again and show its Pin matrix."""
        self._timer.stop()
        self._stale = False
        doc = self.store.doc
        try:
            matrix = pin_matrix(view_of(without_pictures(doc.data), doc.meta))
        except (HarnessError, MetaError, ValueError) as exc:  # kept: show the last good rows
            self.problem = str(exc)
            self.note.setText(S.PIN_MATRIX_PROBLEM.format(error=exc))
            return
        self.problem = ""
        self.note.setText(S.PIN_MATRIX_TEXT if matrix.rows else S.PIN_MATRIX_EMPTY)
        first = self.model.columnCount() == 0
        self.model.set_matrix(matrix)
        self.view.clearSpans()
        for r, row in enumerate(matrix.rows):
            if row.kind == "heading" and len(matrix.head) > 1:
                self.view.setSpan(r, 0, 1, len(matrix.head))
        if first and matrix.rows:
            self.view.resizeColumnsToContents()

    def activate(self, row: int) -> bool:
        """Select the wire of table row `row` on the canvas; a row without a wire selects its
        pin, a heading row its connector. False when the row is not in the table."""
        rows = self.model.matrix.rows
        if not 0 <= row < len(rows):
            return False
        line = rows[row]
        if line.wire is None:
            pin = line.cells[0] if line.kind == "pin" and line.cells else ""
            item = pin_id(line.connector, pin) if pin else conn_id(line.connector)
            self.show_items.emit([item])
            return True
        cable, wire = line.wire
        item = cable_id(cable) if wire == "s" else wire_id(cable, int(wire))
        self.show_items.emit([item])
        return True
