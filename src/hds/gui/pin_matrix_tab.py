# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The Pin matrix tab: the quick review table of the harness, read only.

The same content as the sheet *Pin matrix* of the harness plan (`hds.pin_matrix`, which the
test compares with the plan): one block per connector or splice, a row per wire at its A end
(pin, pin label, wire, colour, colour name, gauge, length, unit), and the far pin and pin label
in the column pair of the far connector; `not connected` for a pin without a wire.

- The table follows the document: after each change (edit, undo, redo, open) it reads the
  harness again. While the tab is hidden it only notes the change and reads the harness when it
  shows. A harness of `IN_WINDOW_WIRES` wires or more is read in a worker thread (0.15-0.2 s
  for 1,244 wires; the window was held that long at each switch to the tab, LAG2-06): the last
  rows stay, the note says that the harness is read, and the new rows replace them.
- A double click (or Enter) on the row of a wire selects that wire on the canvas (the signal
  `show_items`, which the main window connects to its Find and show); the row of a shield
  selects its cable; the row of a pin without a wire selects the pin, and a heading row its
  connector (UX-WIRES-11: such a row did nothing)."""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import (
    QAbstractTableModel,
    QCoreApplication,
    QEvent,
    QModelIndex,
    QObject,
    QPersistentModelIndex,
    QRunnable,
    Qt,
    QThreadPool,
    QTimer,
    Signal,
)
from PySide6.QtGui import QFont, QKeyEvent, QPaintEvent, QResizeEvent, QShowEvent
from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QTableView, QVBoxLayout, QWidget

from hds.adapter import HarnessError, view_of
from hds.gui import strings as S
from hds.gui.a11y import mark_sheet
from hds.gui.cell_table import MANY_ROWS, measured_rows, widest_hint
from hds.gui.commands import DocStore, cable_id, conn_id, pin_id, wire_id
from hds.gui.dialogs import note_label
from hds.gui.fill_count import _window_first
from hds.gui.theme import current_theme
from hds.meta import MetaError
from hds.pin_matrix import NOT_CONNECTED, PinMatrix, pin_matrix
from hds.yaml_writer import HarnessDoc

_Index = QModelIndex | QPersistentModelIndex

# A harness with this many wires or more is read in a worker thread; a smaller one in the window
# thread (under 30 ms), so that the rows are there at once.
IN_WINDOW_WIRES = 300
AFTER_PAINT_MS = 100  # the longest the worker waits for the table to be painted

# the Pin matrix of a document, or why it cannot be read
Reading = PinMatrix | HarnessError | MetaError | ValueError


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


def wire_count(doc: HarnessDoc) -> int:
    """The number of wires of the `connections` of `doc` (a quick count, before any check)."""
    sets = doc.data.get("connections")
    return sum(len(c) for c in sets if isinstance(c, list)) if isinstance(sets, list) else 0


def read_matrix(doc: HarnessDoc) -> Reading:
    """The Pin matrix of `doc`, or the error that says why the harness cannot be read."""
    try:
        return pin_matrix(view_of(without_pictures(doc.data), doc.meta))
    except (HarnessError, MetaError, ValueError) as exc:
        return exc


class _Relay(QObject):
    done = Signal(int, object)  # the number of the reading, its `Reading`


class _Job(QRunnable):
    """Reads the Pin matrix of a document in a worker thread. The document is not changed: an
    edit makes a new document (`DocStore.apply`)."""

    def __init__(self, relay: _Relay, number: int, doc: HarnessDoc) -> None:
        super().__init__()
        self.relay, self.number, self.doc = relay, number, doc

    def run(self) -> None:
        with _window_first(waits=False):  # the window thread gets Python first (LAG-10)
            result = read_matrix(self.doc)
        try:
            self.relay.done.emit(self.number, result)
        except RuntimeError:  # the tab was closed meanwhile
            pass


class PinMatrixModel(QAbstractTableModel):
    """The rows of a `PinMatrix`. The heading row of a block spans all the columns.

    A far-end cell of a pin row is read by a screen reader with its far connector ("PCDU_J7:
    pin 3"): the column heading only says "Far end 1: pin", and which connector that is stands
    in the far row of the block, above (A11Y2-11)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.matrix = PinMatrix((), ())
        self._far_rows: list[int | None] = []
        self.bold = QFont()
        self.bold.setBold(True)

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

    def text(self, row: int, column: int) -> str:
        """The text of a cell ("" past the cells of its row)."""
        cells = self.matrix.rows[row].cells
        return cells[column] if column < len(cells) else ""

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
            return self.bold
        if role == Qt.ItemDataRole.BackgroundRole and row.kind != "pin":
            return current_theme().color("bg.hover")
        if role == Qt.ItemDataRole.ForegroundRole and row.kind == "pin":
            # a pin without a wire in muted ink, so that the wired pins stand out (VIS10-23)
            cells = row.cells
            text = cells[index.column()] if index.column() < len(cells) else ""
            if text == NOT_CONNECTED:
                return current_theme().color("text.muted")
        return None


class _View(QTableView):
    """Enter on a row does what a double click does. The width of a column of 200 or more rows
    comes from its widest texts (`widest_hint`, the same width as Qt's; Qt asked the delegate
    for up to 1,000 cells of each column, 0.4 s for a harness of 1,244 wires, LAG2-06)."""

    activated_row = Signal(int)
    painted = Signal()
    last_need = 0  # px: the width of the heading or widest text of the last column

    def paintEvent(self, event: QPaintEvent) -> None:
        super().paintEvent(event)
        self.painted.emit()

    def fit_last(self) -> None:
        """The last column reaches to the right edge, but it is never made narrower than it
        needs: squeezed into a laptop-wide window it cut its heading ("ar end 1: pin labe",
        V645-V-03). Then it keeps its width and the table scrolls sideways."""
        header = self.horizontalHeader()
        last = header.count() - 1
        if last < 0 or not self.last_need:
            return
        others = sum(header.sectionSize(c) for c in range(last) if not header.isSectionHidden(c))
        room = self.viewport().width()
        stretch = others + self.last_need <= room
        if stretch and others + header.sectionSize(last) < room:
            # sized to its contents after the stretch was set, it kept that size and left a
            # gap at the right edge of a wide window: stretched again, it reaches the edge
            header.setStretchLastSection(False)
        if header.stretchLastSection() != stretch:
            header.setStretchLastSection(stretch)
        if not stretch and header.sectionSize(last) != self.last_need:
            header.resizeSection(last, self.last_need)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self.fit_last()

    def sizeHintForColumn(self, column: int) -> int:
        model = self.model()
        count = model.rowCount()
        if (
            not isinstance(model, PinMatrixModel)
            or count < MANY_ROWS
            or not 0 <= column < model.columnCount()
            or self.horizontalHeader().resizeContentsPrecision() == 0
        ):
            return int(super().sizeHintForColumn(column))
        rows = model.matrix.rows
        span = model.columnCount()
        spans = {r: span for r, row in enumerate(rows) if row.kind == "heading"} if span > 1 else {}
        plain = self.font()

        def font(row: int) -> QFont:
            return plain if rows[row].kind == "pin" else model.bold

        return widest_hint(self, column, measured_rows(self, count), model.text, font, spans)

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
        header.sectionResized.connect(self._column_resized)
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
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(1)
        self._relay = _Relay(self)
        self._relay.done.connect(self._read, Qt.ConnectionType.QueuedConnection)
        self._number = 0  # the number of the newest reading
        self._running = False  # a reading to come from the worker
        self._started = False  # and the worker has it
        self._after_paint = QTimer(self)  # the worker starts after the next paint of the table
        self._after_paint.setSingleShot(True)
        self._after_paint.setInterval(AFTER_PAINT_MS)  # or after this, when no paint comes
        self._after_paint.timeout.connect(self._start)
        self.view.painted.connect(self._painted)

    def _column_resized(self, column: int, _old: int, _new: int) -> None:
        """A column before the last one made wider or narrower: the last one follows."""
        if column < self.view.horizontalHeader().count() - 1:
            self.view.fit_last()

    def _changed(self) -> None:
        self._stale = True
        if self.isVisible():
            self._timer.start()

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        if self._stale:
            self.refresh()

    @property
    def reading(self) -> bool:
        """True while the worker reads the harness (the rows shown are older)."""
        return self._running

    def refresh(self) -> None:
        """Read the harness again and show its Pin matrix: at once for a small harness, from the
        worker for a big one (`IN_WINDOW_WIRES`)."""
        self._timer.stop()
        self._stale = False
        doc = self.store.doc
        self._number += 1
        if wire_count(doc) < IN_WINDOW_WIRES:
            self._show(read_matrix(doc))  # a reading on its way is dropped (its number)
            return
        rows = self.model.rowCount() > 0
        self.note.setText(S.PIN_MATRIX_READING_OLD if rows else S.PIN_MATRIX_READING)
        if not self._running:
            # once the tab is painted: a paint beside the worker waits for Python at each of
            # its many calls into Python (the model, the style): 0.2 s instead of 0.03 s
            self._running = True
            self._after_paint.start()

    def wait(self) -> None:
        """Wait for the reading of the worker and show it (the tests, a shut-down)."""
        while self._running:
            if not self._pool.activeThreadCount():  # not started yet
                self._start()
            self._pool.waitForDone()
            QCoreApplication.sendPostedEvents(None, QEvent.Type.MetaCall)  # its result

    def _painted(self) -> None:
        if self._after_paint.isActive():
            self._after_paint.setInterval(0)  # when the paint has ended
            self._after_paint.start()
            self._after_paint.setInterval(AFTER_PAINT_MS)

    def _start(self) -> None:
        self._after_paint.stop()
        if self._started or not self._running:  # `wait` started it, or it was dropped
            return
        self._running = self._started = True
        self._pool.start(_Job(self._relay, self._number, self.store.doc))

    def _read(self, number: int, result: Reading) -> None:
        self._running = self._started = False
        if number != self._number:  # a newer change came: read the document of now
            if self._stale or wire_count(self.store.doc) < IN_WINDOW_WIRES:
                return  # read when the tab shows, or it was read in the window thread
            self._running = True
            self._start()
            return
        self._show(result)

    def _show(self, result: Reading) -> None:
        if not isinstance(result, PinMatrix):  # kept: show the last good rows
            self.problem = str(result)
            self.note.setText(S.PIN_MATRIX_PROBLEM.format(error=result))
            return
        matrix = result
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
            last = self.model.columnCount() - 1
            header = self.view.horizontalHeader()
            need = max(self.view.sizeHintForColumn(last), header.sectionSizeHint(last))
            self.view.last_need = need
            self.view.fit_last()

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
