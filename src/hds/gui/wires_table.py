# SPDX-License-Identifier: GPL-3.0-only
"""The Wires tab: one row per wire, the columns of `hds.wires_io.COLUMNS`.

- Edit a cell to change the wire (one undo step).
- The last line is empty: type From and To (`J1:3`, a splice by its name) to add a wire.
- Paste (Ctrl+V) rows from a spreadsheet or a CSV/TSV text: all rows go in as ONE undo step.
  When a row has a problem, nothing is added: the pasted rows stay below the wires, a bad row is
  red and its tooltip tells the reason; the text under the table tells it too, and the row
  header marks a red row "!" and a row that only waits "…". Correct a cell and the rows are
  tried again; Delete removes rows that are not added. The main window asks before rows that
  wait are lost.
- A length shows with its unit; a bare number for a cable whose length is not in metres is
  refused (`commands.length_entry`). A gauge or length is a value of the whole cable: the
  message says so when the cable has more wires.
- A paste of connectors copied on the canvas (a text that starts with
  `hds.clipboard.CLIPBOARD_MARK`) goes to `paste_items` (the main window: Paste).
- The selection is the store selection (`wire:W1:1`), the same as on the canvas.
- After a change the model tells the view only what changed: the rows that changed, or the rows
  added or removed in one place; only a larger change resets the model (REQ-PERF-01).
- A paste applies the signal map of the config folder (`naming.json`, as `wires --import`); the
  message lists each rename.
- Keyboard (UX-WIRES-01..03): after a wire went in from the new line (Enter or Tab), the cursor
  is on the new line again, in From, ready for the next wire. Correcting a red row keeps the
  cursor. A refused edit (Enter or Tab) opens the cell again with the refused text; Esc gives the
  old value back. A selected cable selects all its rows (UX-WIRES-04). A wire between two pins
  that have a wire already is added, and the message says so (UX-WIRES-06, as on the canvas).

- Sort and filter: a click on a column heading sorts the wires by that column (natural order:
  J1:2 before J1:10), a second click sorts down, a third gives the file order back. The filter
  field above the table shows only the wires with the text in any cell (Esc clears it). Rows
  that wait and the new line always stay below the wires, whatever the sort or filter. While a
  filter hides wires, the line under the field says how many are hidden, so that a hidden wire is
  not taken for a missing one. Sort and filter change only the view, never the file.

Reading and applying the rows is `hds.wires_io`; this file has no parser of its own."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

from PySide6.QtCore import (
    QAbstractTableModel,
    QEvent,
    QItemSelection,
    QItemSelectionModel,
    QModelIndex,
    QObject,
    QPersistentModelIndex,
    Qt,
    QTimer,
)
from PySide6.QtGui import QBrush, QGuiApplication, QKeyEvent, QKeySequence
from PySide6.QtWidgets import (
    QAbstractItemDelegate,
    QAbstractItemView,
    QHeaderView,
    QLabel,
    QLineEdit,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from hds import wires_io
from hds.adapter import HarnessError, config_for
from hds.clipboard import CLIPBOARD_MARK
from hds.config import ConfigError, signal_map
from hds.drc import pin_section
from hds.gui import empty_cables
from hds.gui import strings as S
from hds.gui.a11y import mark_sheet
from hds.gui.cell_table import MANY_ROWS, measured_rows, widest_hint
from hds.gui.commands import (
    DocStore,
    cable_field_message,
    length_entry,
    split_id,
    wire_id,
)
from hds.gui.theme import current_theme, mark
from hds.pigtail import recolour_wire
from hds.vocabulary import Types
from hds.wires_io import COLUMNS, WireRow, WiresError, header
from hds.yaml_writer import DocError, HarnessDoc, PinUse, Wire, yaml_pin

_ATTR = {  # column -> WireRow attribute
    "From": "from_end",
    "To": "to_end",
    "Cable": "cable",
    "Signal": "signal",
    "Colour": "colour",
    "Gauge": "gauge",
    "Length": "length",
    "Part": "part",
    "Note": "note",
}
_FIELD = {  # column -> `HarnessDoc.set_wire` field
    "Signal": "signal",
    "Colour": "colour",
    "Gauge": "gauge",
    "Length": "length",
    "Part": "part_id",
    "Note": "note",
}
_ROW_PROBLEM = re.compile(r"^Row (\d+): (.*)$", re.S)
_DIGITS = re.compile(r"(\d+)")
# theme tokens: a row with a problem, a row that waits, the hint in the new line
BAD, WAITING, HINT = "diff.removed", "diff.changed", "text.muted"
_Index = QModelIndex | QPersistentModelIndex


# the pin data fields of the sidecar in the words of the Inspector (HF10-04)
_PIN_WORDS = {"current_a": "current", "contact_part": "contact part"}


def _end(text: str) -> tuple[str, str] | None:
    t = text.strip()
    if not t:
        return None
    cid, _, pin = t.partition(":")
    return (cid.strip(), pin.strip() or "1")


def _moved_end(
    doc: HarnessDoc, text: str, old: tuple[str, str] | None, what: str
) -> tuple[str, str] | None:
    """The new end of a wire typed in its From or To cell. A connector without a pin (`J2`)
    keeps the pin of the old end when the connector has it, takes the pin of a splice, and is
    refused otherwise: it meant pin 1 without a word, also when a wire was there (E2E-H-17)."""
    end = _end(text)
    if end is None or ":" in text or end[0] not in doc.connectors:
        return end
    cid = end[0]
    pins = doc.pins(cid)
    if old is not None and old[1] in pins:
        return (cid, old[1])
    if doc.connectors[cid].get("style") == "simple" and pins:
        return (cid, pins[0])
    raise DocError(S.END_NEEDS_PIN.format(end=what, cid=cid, pin=pins[0] if pins else "1"))


def natural_key(text: str) -> tuple[tuple[int, int | str], ...]:
    """The sort key of a cell: numbers by value, the rest by text without case (J1:2 before
    J1:10, W2 before W10); an empty cell sorts last."""
    if not text:
        return ((2, ""),)
    return tuple(
        (0, int(part)) if part.isdigit() else (1, part.casefold())
        for part in _DIGITS.split(text)
        if part
    )


def row_matches(row: WireRow, text: str) -> bool:
    """True when `text` (no case) is in a cell of `row` (the filter of the Wires tab)."""
    needle = text.casefold()
    return any(needle in (cell or "").casefold() for cell in row.cells())


def _with(row: WireRow, column: str, text: str) -> WireRow:
    """The row with one cell changed."""
    change: dict[str, Any] = {_ATTR[column]: text}
    return replace(row, **change)


def _runs(rows: list[int]) -> list[tuple[int, int]]:
    """Sorted row numbers as runs (first, last): [1, 2, 3, 7] -> [(1, 3), (7, 7)]."""
    out: list[tuple[int, int]] = []
    for r in rows:
        if out and out[-1][1] == r - 1:
            out[-1] = (out[-1][0], r)
        else:
            out.append((r, r))
    return out


_BARE_NUMBER = re.compile(r"\d+(?:\.\d+)?")


def _shown_length(text: str) -> str:
    """A length cell as it is shown: a bare number is in metres (WireViz), so it shows "m"."""
    return f"{text} m" if _BARE_NUMBER.fullmatch(text.strip()) else text


def parallel(wires: list[Wire], a: tuple[str, str], b: tuple[str, str]) -> list[str]:
    """The wires (`W1:2`) of `wires` between the pins `a` and `b` (either way round)."""
    ends = {a, b}
    return [
        f"{w.cable}:{w.wire}"
        for w in wires
        if {(str(w.from_connector), str(w.from_pin)), (str(w.to_connector), str(w.to_pin))} == ends
    ]


def added_text(before: list[Wire], wire: Wire) -> str:
    """The message for `wire`, added to a harness with the wires `before`: its name and ends,
    or the note that it runs parallel to wires between the same pins (AUD-55, UX-WIRES-06)."""
    new = f"{wire.cable}:{wire.wire}"
    a = f"{wire.from_connector}:{wire.from_pin}" if wire.from_connector is not None else "-"
    b = f"{wire.to_connector}:{wire.to_pin}" if wire.to_connector is not None else "-"
    same: list[str] = []
    if wire.from_connector is not None and wire.to_connector is not None:
        same = parallel(
            before,
            (wire.from_connector, str(wire.from_pin)),
            (wire.to_connector, str(wire.to_pin)),
        )
    if same:
        return S.WIRE_PARALLEL.format(a=a, b=b, wires=", ".join(same), new=new)
    return S.ADDED_WIRE.format(wire=new, a=a, b=b)


class WiresModel(QAbstractTableModel):
    """Rows: the wires of the document, then the rows that wait (not added), then the new line."""

    def __init__(self, table: WiresTable) -> None:
        super().__init__(table)
        self.table = table
        self.store = table.store
        self.rows: list[WireRow] = []
        self.ids: list[tuple[str, int]] = []
        self.waiting: list[WireRow] = []  # pasted or typed rows that are not added
        self.problems: dict[int, str] = {}  # waiting row line -> reason
        self.draft = WireRow(line=0)
        self._row_index: dict[tuple[str, int], list[int]] | None = None
        # the view only: sort column (None: file order), down, filter text; `total` wires in all
        self.sort_column: int | None = None
        self.sort_down = False
        self.filter_text = ""
        self.total = 0
        self.reload()

    # ---- content ------------------------------------------------------------------------------
    def reload(self) -> None:
        """Read the wires of the document. The view hears of the rows that changed only: the
        result is the same as a reset."""
        doc = self.store.doc
        wires = self.store.wires()
        rows = wires_io.doc_to_rows(doc, wires)
        ids = [(w.cable, w.wire) for w in wires]
        self.total = len(ids)
        rows, ids = self._shown(rows, ids)
        old_rows, old_ids = self.rows, self.ids
        self._row_index = None
        last = len(COLUMNS) - 1
        if ids == old_ids:
            changed = [i for i, (a, b) in enumerate(zip(old_rows, rows, strict=True)) if a != b]
            self.rows = rows
            if changed:
                self.dataChanged.emit(self.index(changed[0], 0), self.index(changed[-1], last))
            return
        start = 0  # the rows before `start` and the last `end` rows keep their wire
        while start < min(len(ids), len(old_ids)) and ids[start] == old_ids[start]:
            start += 1
        end = 0
        while (
            end < min(len(ids), len(old_ids)) - start
            and ids[len(ids) - 1 - end] == old_ids[len(old_ids) - 1 - end]
        ):
            end += 1
        removed = len(old_ids) - start - end
        added = len(ids) - start - end
        if removed and added:
            self.beginResetModel()
            self.rows, self.ids = rows, ids
            self.endResetModel()
            return
        if removed:
            self.beginRemoveRows(QModelIndex(), start, start + removed - 1)
            self.rows, self.ids = rows, ids
            self.endRemoveRows()
        else:
            self.beginInsertRows(QModelIndex(), start, start + added - 1)
            self.rows, self.ids = rows, ids
            self.endInsertRows()
        if rows:  # a row that stays may show other values (the gauge of its cable)
            self.dataChanged.emit(self.index(0, 0), self.index(len(rows) - 1, last))

    def _shown(
        self, rows: list[WireRow], ids: list[tuple[str, int]]
    ) -> tuple[list[WireRow], list[tuple[str, int]]]:
        """The wires as the view shows them: filtered, then sorted (stable: equal cells keep
        the file order)."""
        if not self.filter_text and self.sort_column is None:
            return rows, ids
        pairs = list(zip(rows, ids, strict=True))
        text = self.filter_text.strip()
        if text:
            pairs = [p for p in pairs if row_matches(p[0], text)]
        if self.sort_column is not None:
            attr = _ATTR[COLUMNS[self.sort_column]]
            pairs.sort(
                key=lambda p: natural_key((getattr(p[0], attr) or "").strip()),
                reverse=self.sort_down,
            )
            if self.sort_down:  # empty cells last both ways
                filled = [p for p in pairs if (getattr(p[0], attr) or "").strip()]
                pairs = filled + [p for p in pairs if not (getattr(p[0], attr) or "").strip()]
        return [p[0] for p in pairs], [p[1] for p in pairs]

    def rows_of(self, key: tuple[str, int]) -> list[int]:
        """The table rows of wire `key` (cable, wire)."""
        if self._row_index is None:
            index: dict[tuple[str, int], list[int]] = {}
            for r, k in enumerate(self.ids):
                index.setdefault(k, []).append(r)
            self._row_index = index
        return self._row_index.get(key, [])

    def kind(self, row: int) -> str:
        if row < len(self.rows):
            return "wire"
        if row < len(self.rows) + len(self.waiting):
            return "waiting"
        return "new"

    def row_of(self, row: int) -> WireRow:
        k = self.kind(row)
        if k == "wire":
            return self.rows[row]
        if k == "waiting":
            return self.waiting[row - len(self.rows)]
        return self.draft

    def problem(self, row: int) -> str | None:
        if self.kind(row) == "new":
            return self.problems.get(0)
        if self.kind(row) == "waiting":
            return self.problems.get(self.row_of(row).line)
        return None

    # ---- Qt model -----------------------------------------------------------------------------
    def _first_pin(self) -> str:
        """The first pin of the harness for the hint of the new row (J1:1 when it has none): the
        hint named J1:1 also when the harness has no J1 (VIS-24)."""
        doc = self.store.doc
        for cid in doc.connectors:
            pins = doc.pins(cid)
            if pins:
                return f"{cid}:{pins[0]}"
        return "J1:1"

    def rowCount(self, parent: _Index = QModelIndex()) -> int:  # noqa: B008
        return 0 if parent.isValid() else len(self.rows) + len(self.waiting) + 1

    def columnCount(self, parent: _Index = QModelIndex()) -> int:  # noqa: B008
        return 0 if parent.isValid() else len(COLUMNS)

    def headerData(
        self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole
    ) -> Any:
        if role != Qt.ItemDataRole.DisplayRole:
            return None
        if orientation == Qt.Orientation.Horizontal:
            return header(COLUMNS[section])  # "Wire label" for the column Signal (AUD-22)
        k = self.kind(section)
        if k == "waiting":  # a row with a problem, or a good row that waits for the others
            return "!" if self.problem(section) else "…"
        return str(section + 1) if k == "wire" else "+"

    def flags(self, index: _Index) -> Qt.ItemFlag:
        if not index.isValid():
            return Qt.ItemFlag.NoItemFlags
        return Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsEditable

    def data(self, index: _Index, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if not index.isValid():
            return None
        row, col = index.row(), COLUMNS[index.column()]
        if role == Qt.ItemDataRole.DisplayRole:
            return self.shown(row, index.column())
        text = getattr(self.row_of(row), _ATTR[col]) or ""
        kind = self.kind(row)
        problem = self.problem(row)
        if role == Qt.ItemDataRole.EditRole:
            return text
        if role == Qt.ItemDataRole.ToolTipRole:
            return problem
        if role == Qt.ItemDataRole.BackgroundRole:
            if problem:
                return QBrush(current_theme().color(BAD))
            if kind == "waiting":
                return QBrush(current_theme().color(WAITING))
            return None
        if role == Qt.ItemDataRole.ForegroundRole:
            if kind == "new" and not text:
                return QBrush(current_theme().color(HINT))
            return None
        return None

    def shown(self, row: int, column: int) -> str:
        """The text that cell (`row`, `column`) shows."""
        col = COLUMNS[column]
        text = getattr(self.row_of(row), _ATTR[col]) or ""
        if not text and col == "From" and self.kind(row) == "new" and not self._draft_has_text():
            return S.NEW_WIRE_HINT.format(pin=self._first_pin())
        return _shown_length(text) if col == "Length" else text

    def shown_column(self, column: int, rows: range) -> list[str]:
        """`shown(row, column)` of each of `rows` (a range with step 1), the wires in one pass."""
        col = COLUMNS[column]
        attr = _ATTR[col]
        wires = range(rows.start, min(rows.stop, len(self.rows)))
        texts = [getattr(self.rows[r], attr) or "" for r in wires]
        if col == "Length":
            texts = [_shown_length(t) for t in texts]
        return texts + [
            self.shown(r, column) for r in range(max(rows.start, len(self.rows)), rows.stop)
        ]

    def _draft_has_text(self) -> bool:
        return any(self.draft.cells())

    def setData(self, index: _Index, value: Any, role: int = Qt.ItemDataRole.EditRole) -> bool:
        if role != Qt.ItemDataRole.EditRole or not index.isValid():
            return False
        row, col = index.row(), COLUMNS[index.column()]
        text = str(value if value is not None else "").strip()
        kind = self.kind(row)
        old = getattr(self.row_of(row), _ATTR[col]) or ""
        if text == old and kind != "waiting":
            return False
        if kind == "wire":
            key = self.ids[row]
            if not self.table.edit_wire(key, col, text):
                self.table.retry = (row, index.column(), text)  # the cell opens again with it
            elif self.sort_column is not None or self.filter_text:
                moved = self.rows_of(key)  # the wire moved in the sorted view: the cursor follows
                if moved and moved[0] != row:
                    self.table.after_edit = (moved[0], index.column())
            return True
        if kind == "waiting":
            i = row - len(self.rows)
            self.waiting[i] = _with(self.waiting[i], col, text)
            if self.table.try_waiting():
                self.table.after_edit = (self.rowCount() - 1, 0)  # all went in: the new line
            return True
        self.draft = _with(self.draft, col, text)
        self.dataChanged.emit(self.index(row, 0), self.index(row, len(COLUMNS) - 1))
        if (
            (self.draft.from_end or "").strip()
            and (self.draft.to_end or "").strip()
            and self.table.add_draft()
        ):
            self.table.after_edit = (self.rowCount() - 1, 0)  # the next wire, From
        return True


class _View(QTableView):
    def __init__(self, table: WiresTable) -> None:
        super().__init__(table)
        self.table = table

    def sizeHintForColumn(self, column: int) -> int:
        """As Qt's, but in a table of `MANY_ROWS` or more only the cells of the widest texts of
        the rows that Qt measures are measured as Qt measures a cell (`widest_hint`): the same
        width (R232: Qt asked the model for every role of 1,000 rows of each column, 0.6 s of
        the opening of a harness of 1,244 wires)."""
        model = self.table.model
        count = model.rowCount()
        if (
            count < MANY_ROWS
            or not 0 <= column < model.columnCount()
            or self.horizontalHeader().resizeContentsPrecision() == 0
        ):
            return int(super().sizeHintForColumn(column))
        rows = measured_rows(self, count)
        return widest_hint(
            self, column, rows, model.shown, column_texts=model.shown_column(column, rows)
        )

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.matches(QKeySequence.StandardKey.Paste):
            text = QGuiApplication.clipboard().text()
            if text.startswith(CLIPBOARD_MARK) and self.table.paste_items is not None:
                self.table.paste_items(text)
            elif text:
                self.table.paste_text(text)
            event.accept()
            return
        if event.matches(QKeySequence.StandardKey.Copy):
            self.table.copy_selection()
            event.accept()
            return
        if event.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace) and self.table.drop_waiting():
            event.accept()
            return
        super().keyPressEvent(event)

    def closeEditor(self, editor: QWidget, hint: QAbstractItemDelegate.EndEditHint) -> None:
        """After an edit: a refused text opens the cell again (Enter, Tab); a wire that went in
        from the new line puts the cursor on the new line, in From (UX-WIRES-01..03)."""
        table = self.table
        retry, table.retry = table.retry, None
        target, table.after_edit = table.after_edit, None
        no_hint = QAbstractItemDelegate.EndEditHint.NoHint
        if retry is not None and hint != no_hint:  # not on a click elsewhere (focus out)
            super().closeEditor(editor, no_hint)
            row, column, text = retry
            index = self.model().index(row, column)
            self.setCurrentIndex(index)
            self.edit(index)
            again = self.indexWidget(index)
            if isinstance(again, QLineEdit):
                again.setText(text)
            return
        if target is None:
            # Qt gives the focus back to the table only when the editor `hasFocus()`, which is
            # False while the window is not active (a window manager that activates it late):
            # the focus then went to the filter box. Enter and Esc keep the keys in the table
            # whether the window is active or not.
            had = self.window().focusWidget() is editor
            super().closeEditor(editor, hint)
            keep = (
                QAbstractItemDelegate.EndEditHint.SubmitModelCache,
                QAbstractItemDelegate.EndEditHint.RevertModelCache,
            )
            if had and hint in keep and self.state() != self.State.EditingState:
                self.setFocus()
            return
        super().closeEditor(editor, no_hint)
        index = self.model().index(*target)
        sm = self.selectionModel()
        if index.isValid() and sm is not None:
            sm.setCurrentIndex(index, QItemSelectionModel.SelectionFlag.NoUpdate)
        if hint != no_hint:  # Enter or Tab: the keys stay in the table (a removed row took
            self.setFocus()  # its editor, and the focus, with it)


class WiresTable(QWidget):
    def __init__(
        self,
        store: DocStore,
        parent: QWidget | None = None,
        config_dir: Callable[[], Path | None] = lambda: None,
    ) -> None:
        super().__init__(parent)
        self.store = store
        self.config_dir = config_dir
        self.renames: list[str] = []  # the renames of the signal map in the last paste
        # Paste of the clipboard text of `hds.clipboard.copy_items` (the main window sets it)
        self.paste_items: Callable[[str], object] | None = None
        self._syncing = False
        # set during an edit, read when its editor closes (`_View.closeEditor`)
        self.after_edit: tuple[int, int] | None = None  # (row, column) of the cursor
        self.retry: tuple[int, int, str] | None = None  # a refused text: (row, column, text)
        self.model = WiresModel(self)
        self.view = _View(self)
        mark_sheet(self.view, S.SHEET_KEYS)  # Tab between cells, Ctrl+Tab leaves
        self.view.setModel(self.model)
        self.view.setAccessibleName(S.WIRES_TABLE)
        self.view.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.view.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.view.setEditTriggers(
            QAbstractItemView.EditTrigger.DoubleClicked
            | QAbstractItemView.EditTrigger.EditKeyPressed
            | QAbstractItemView.EditTrigger.AnyKeyPressed
        )
        self.view.setAlternatingRowColors(True)
        self.view.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.view.horizontalHeader().setStretchLastSection(True)
        self.view.setWordWrap(False)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        # the filter of the view (Esc clears it) and the line that says what it hides
        self.filter = QLineEdit()
        self.filter.setObjectName("wires_filter")
        self.filter.setPlaceholderText(S.WIRES_FILTER_PLACEHOLDER)
        self.filter.setAccessibleName(S.WIRES_FILTER)
        self.filter.setToolTip(S.WIRES_FILTER_TIP)
        self.filter.setClearButtonEnabled(True)
        self.filter.textChanged.connect(self.set_filter)
        self.filter.installEventFilter(self)
        self.filter_note = QLabel()
        self.filter_note.setObjectName("wires_filter_note")
        self.filter_note.setWordWrap(True)
        self.filter_note.hide()
        layout.addWidget(self.filter)
        layout.addWidget(self.filter_note)
        layout.addWidget(self.view)
        self.setFocusProxy(self.view)  # the tab gives the keys to the table, not to the filter
        heading = self.view.horizontalHeader()
        heading.setSectionsClickable(True)
        heading.setSortIndicatorShown(False)
        heading.setToolTip(S.WIRES_SORT_TIP)
        heading.sectionClicked.connect(self.sort_by)
        # the reason of a red row as a text (a tooltip alone cannot be read with the keyboard)
        self.problem_text = QLabel()
        self.problem_text.setObjectName("wires_problem")
        self.problem_text.setWordWrap(True)
        self.problem_text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        mark(self.problem_text, "muted")
        self.problem_text.hide()
        layout.addWidget(self.problem_text)
        self._fitted_for = store.path  # the file the columns were fitted to
        store.changed.connect(self._reload)
        store.selection_changed.connect(self._show_selection)
        self._selection_model().selectionChanged.connect(self._table_selection)
        self._fit_columns()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if (
            watched is self.filter
            and isinstance(event, QKeyEvent)
            and event.type() == QEvent.Type.KeyPress
            and event.key() == Qt.Key.Key_Escape
            and self.filter.text()
        ):
            self.filter.clear()  # Esc clears the filter: all wires show again
            return True
        return super().eventFilter(watched, event)

    # ---- sort and filter (the view only) ------------------------------------------------------
    def sort_by(self, column: int) -> None:
        """A click on heading `column`: sort up, then down, then the file order again."""
        model = self.model
        if model.sort_column != column:
            model.sort_column, model.sort_down = column, False
        elif not model.sort_down:
            model.sort_down = True
        else:
            model.sort_column, model.sort_down = None, False
        heading = self.view.horizontalHeader()
        if model.sort_column is None:
            heading.setSortIndicatorShown(False)
            self.store.message.emit(S.WIRES_FILE_ORDER)
        else:
            order = Qt.SortOrder.DescendingOrder if model.sort_down else Qt.SortOrder.AscendingOrder
            heading.setSortIndicator(column, order)
            heading.setSortIndicatorShown(True)
            name = header(COLUMNS[column])
            text = S.WIRES_SORTED_DOWN if model.sort_down else S.WIRES_SORTED_UP
            self.store.message.emit(text.format(column=name))
        self._reload()

    def set_filter(self, text: str) -> None:
        """Show only the wires with `text` in a cell ("" shows all)."""
        if self.filter.text() != text:
            self.filter.setText(text)  # comes back here through textChanged
            return
        self.model.filter_text = text
        self._reload()

    def _show_filter(self) -> None:
        """The line under the filter: how many wires it hides (none: hidden)."""
        model = self.model
        hidden = model.total - len(model.rows) if model.filter_text.strip() else 0
        self.filter_note.setText(
            S.WIRES_FILTERED.format(
                shown=len(model.rows), total=model.total, text=model.filter_text.strip()
            )
            if hidden
            else ""
        )
        self.filter_note.setVisible(bool(hidden))

    def _selection_model(self) -> QItemSelectionModel:
        sm = self.view.selectionModel()
        assert sm is not None
        return sm

    # ---- public -------------------------------------------------------------------------------
    def paste_text(self, text: str) -> bool:
        """Add or update the wires of a CSV/TSV text in ONE undo step. When a row has a problem
        nothing changes, the rows wait in the table (bad rows red) and the result is False."""
        try:
            rows = wires_io.parse_wire_text(text)
            names = signal_map(config_for(self.config_dir(), self.store.doc.meta))
        except (WiresError, ConfigError) as exc:
            self.store.message.emit(S.PASTE_PROBLEM.format(error=exc))
            return False
        if not rows:
            self.store.message.emit(S.PASTE_NO_WIRE)
            return False
        rows, self.renames = wires_io.rename_signals(rows, names)
        self._set_waiting(list(rows), {})
        return self.try_waiting()

    def _renamed(self) -> str:
        """The renames of the signal map, for the message ("" when there is none)."""
        if not self.renames:
            return ""
        lines = [r.removeprefix("Row ").replace(": signal ", ": ") for r in self.renames]
        return S.RENAMED_BY_MAP.format(renames="; ".join(lines))

    def try_waiting(self) -> bool:
        """Apply the waiting rows (all or nothing)."""
        rows = list(self.model.waiting)
        problems = wires_io.apply_rows(self.store.doc.copy(), rows).problems
        if problems:
            self._keep(rows, problems)
            return False
        n = len(rows)
        what = (S.UNDO_PASTE if n != 1 else S.UNDO_PASTE_ONE).format(n=n)
        types = self.store.types()
        before = _cable_values(self.store.doc)
        result = self.store.apply(what, lambda d: self._apply(d, rows, types))
        if result is None:
            return False
        self._set_waiting([], {})
        self.store.message.emit(
            S.PASTED.format(added=result.added, updated=result.updated, renamed=self._renamed())
            + self._cables_set(before)
        )
        self.renames = []
        return True

    def _cables_set(self, before: dict[str, dict[str, object]]) -> str:
        """A gauge or length that the paste gave a cable that was there before is the value of
        all its wires: say so, as the Inspector does (DOCS-03); "" when none changed."""
        doc = self.store.doc
        now = _cable_values(doc)
        said = [
            cable_field_message(doc, cable, key)
            for cable, old in before.items()
            if cable in now
            for key in ("gauge", "length")
            if old[key] != now[cable][key]
        ]
        return "".join(f" {m}" for m in said if m)

    def waiting_rows(self) -> int:
        """The number of pasted or typed rows that wait (they are not in the harness)."""
        return len(self.model.waiting)

    def clear_waiting(self) -> None:
        """Forget the rows that wait (the person discarded them)."""
        self._set_waiting([], {})

    def drop_waiting(self) -> bool:
        """Delete the selected rows that wait (not added). False when none is selected."""
        rows = {i.row() for i in self._selection_model().selectedRows()}
        start = len(self.model.rows)
        drop = {r - start for r in rows if self.model.kind(r) == "waiting"}
        if not drop:
            return False
        waiting = [r for i, r in enumerate(self.model.waiting) if i not in drop]
        kept = {r.line for r in waiting}
        self._set_waiting(waiting, {k: v for k, v in self.model.problems.items() if k in kept})
        return True

    def copy_selection(self) -> None:
        rows = sorted({i.row() for i in self._selection_model().selectedRows()})
        lines = ["\t".join(header(c) for c in COLUMNS)]
        lines += ["\t".join(self.model.row_of(r).cells()) for r in rows]
        QGuiApplication.clipboard().setText("\n".join(lines) + "\n")

    def edit_wire(self, key: tuple[str, int], column: str, text: str) -> bool:
        """Change one cell of a wire (one undo step). False when it was refused (the message
        says why)."""
        cable, wire = key
        if column in _FIELD:
            field = _FIELD[column]
            whole = field in ("gauge", "length")  # a value of the whole cable

            def edit(d: HarnessDoc) -> bool:
                value = length_entry(d, cable, text) if field == "length" else text
                d.set_wire(cable, wire, **{field: value})
                return True

            what = (
                S.UNDO_SET_CABLE_FIELD.format(field=column.lower(), cable=cable)
                if whole
                else S.UNDO_SET_CELL.format(column=column.lower(), cable=cable, wire=wire)
            )
            done = self.store.apply(what, edit) is not None
            if done:
                note = cable_field_message(self.store.doc, cable, field) if whole else None
                said = self._cell_done(cable, wire, column, text)
                self.store.message.emit(f"{said} {note}" if note else said)
            return done
        types = self.store.types()
        w = self.store.doc.wire(cable, wire)
        end = (w.from_connector, w.from_pin) if column == "From" else (w.to_connector, w.to_pin)
        left = None if end[0] is None else (str(end[0]), str(end[1]))

        def move(d: HarnessDoc) -> bool:
            done = self._move_wire(d, cable, wire, column, text)
            if column in ("From", "To"):  # an end on a pigtail pin takes its colour (R94)
                recolour_wire(d, types, cable, wire)
            return done

        moved = self.store.apply(
            S.UNDO_CHANGE_CELL.format(column=column.lower(), cable=cable, wire=wire), move
        )
        if moved is not None:
            now = self._end_now(cable, wire, column) if column in ("From", "To") else None
            said = f"{now[0]}:{now[1]}" if now is not None else text  # with its pin (E2E-H-17)
            self.store.message.emit(self._cell_done(cable, wire, column, said))
            if column in ("From", "To") and left is not None:
                self._offer_pin_data((cable, wire), left, now)
            if column == "Cable":  # the cable it left may have no wire now (REC-11)
                empty_cables.offer_removal(self.store, self, [cable])
        return moved is not None

    # ---- the pin data of a moved wire end (HF10-04) -------------------------------------------
    def pin_data_offer(
        self, key: tuple[str, int], left: tuple[str, str], now: tuple[str, str] | None
    ) -> str | None:
        """The text of the offer to move the signal name and the pin data with a wire end that
        moved from pin `left` to pin `now` of the same connector, or None when there is nothing
        to offer: another connector (its contacts may differ), a new pin that has a signal name
        or pin data of its own, an old pin with none, or one that another wire still uses."""
        doc = self.store.doc
        if now is None or now[0] != left[0] or now[1] == left[1] or left[0] not in doc.connectors:
            return None
        cid = left[0]
        pins = doc.pins(cid)
        if left[1] not in pins or now[1] not in pins:
            return None
        if not doc.pin_has_data(cid, left[1]) or doc.pin_has_data(cid, now[1]):
            return None
        if self._pin_users(cid, left[1]) != []:  # a wire, a shield, a mate or a loop (CHKK-01)
            return None
        return self._pin_data_what(cid, left[1])

    def _pin_users(self, cid: str, pin: str) -> list[PinUse] | None:
        """What is on pin `pin` of `cid` (`HarnessDoc.pin_users`), or None when WireViz cannot
        read the document (then nothing is offered)."""
        try:
            return self.store.doc.pin_users(cid, pin)
        except HarnessError:
            return None

    def _pin_data_notes(
        self, key: tuple[str, int], left: tuple[str, str], now: tuple[str, str], what: str
    ) -> tuple[list[str], bool]:
        """The sentences that the question adds, and whether Keep is the default: what else is
        on the new pin and then shares the data (CHKK-02), and a library entry that gives the
        old pin its data, so that the mating part still has it there (CHKK-03: Keep is the
        default then)."""
        doc, cid = self.store.doc, left[0]
        notes: list[str] = []
        me = f"{key[0]}:{key[1]}"
        users = [u for u in self._pin_users(cid, now[1]) or [] if u != ("wire", me)]
        if users:
            names = S.AND.join(S.PIN_USE_WORDS[u.kind].format(name=u.name) for u in users)
            signal = doc.signals(cid).get(left[1])
            then = S.PIN_DATA_THEN_SIGNAL.format(signal=signal) if signal else S.PIN_DATA_THEN_DATA
            also = S.PIN_DATA_ALSO_ONE if len(users) == 1 else S.PIN_DATA_ALSO_MANY
            notes.append(also.format(users=names, new=f"{cid}:{now[1]}", then=then))
        entry = self._library_gives(cid, left[1])
        if entry is not None:
            device = doc.meta.connector(cid).mates_device
            words = S.PIN_DATA_LIBRARY_DEVICE if device else S.PIN_DATA_LIBRARY
            notes.append(words.format(entry=entry, old=f"{cid}:{left[1]}", device=device, cid=cid))
        return notes, entry is not None

    def _library_gives(self, cid: str, pin: str) -> str | None:
        """The library entry that gives pin `pin` of `cid` its label or pin data, as the sidecar
        records it at the add or update (`library_sections` has `pin <pin>`; a sidecar with no
        sections cannot tell, so the entry counts), else None."""
        rec = self.store.doc.meta.connector(cid)
        if not rec.library:
            return None
        sections = dict(rec.library_sections)
        return rec.library if not sections or pin_section(pin) in sections else None

    def _pin_data_what(self, cid: str, pin: str) -> str:
        """`the signal RTN_BAT and the pin data (role, level)`: what pin `pin` of `cid` holds."""
        doc = self.store.doc
        parts = []
        signal = doc.signals(cid).get(pin)
        if signal:
            parts.append(S.PIN_DATA_SIGNAL.format(signal=signal))
        rec = doc.meta.pins.get(cid, {}).get(pin)
        fields = list(rec.to_dict()) if rec is not None else []
        if fields:
            words = ", ".join(_PIN_WORDS.get(f, f.replace("_", " ")) for f in fields)
            parts.append(S.PIN_DATA_FIELDS.format(fields=words))
        return S.AND.join(parts)

    def _offer_pin_data(
        self, key: tuple[str, int], left: tuple[str, str], now: tuple[str, str] | None
    ) -> None:
        """Offer the move once the edit is over (the cell editor closes first, then the box
        asks): nothing moves without a yes, and the move is one more step of Undo."""
        if self.pin_data_offer(key, left, now) is None:
            return
        QTimer.singleShot(0, self, lambda: self.ask_pin_data(key, left, now))

    def ask_pin_data(
        self, key: tuple[str, int], left: tuple[str, str], now: tuple[str, str] | None
    ) -> bool:
        """Ask whether the signal name and the pin data go with the moved wire end; True when
        they moved."""
        what = self.pin_data_offer(key, left, now)  # still so: nothing changed meanwhile
        if what is None or now is None:
            return False
        cid, old, new = left[0], f"{left[0]}:{left[1]}", f"{now[0]}:{now[1]}"
        text = S.PIN_DATA_MOVE_TEXT.format(cable=key[0], wire=key[1], new=new, old=old, what=what)
        notes, keep = self._pin_data_notes(key, left, now, what)
        if notes:
            first, _, rest = text.partition("\n\n")
            text = " ".join([first, *notes]) + "\n\n" + rest
        if not self.confirm_pin_data(text, new, old, keep=keep):
            self.store.message.emit(S.PIN_DATA_KEPT.format(old=old, what=what, cid=cid))
            return False

        def edit(d: HarnessDoc) -> bool:
            d.move_pin_data(cid, left[1], now[1])
            return True

        if self.store.apply(S.UNDO_MOVE_PIN_DATA.format(old=old, new=new), edit) is None:
            return False
        self.store.message.emit(S.PIN_DATA_MOVED.format(what=what, old=old, new=new))
        return True

    def confirm_pin_data(self, text: str, new: str, old: str, *, keep: bool = False) -> bool:
        """The question of `ask_pin_data`: Move or Keep (Esc). Move is the default (Enter),
        Keep when `keep` (the library gives the old pin its data, CHKK-03)."""
        from PySide6.QtWidgets import QMessageBox

        from hds.gui.a11y import name_controls
        from hds.gui.dialogs import MessageBox

        box = MessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle(S.PIN_DATA_MOVE_TITLE)
        box.setText(text)
        go = box.addButton(S.PIN_DATA_MOVE_GO.format(new=new), QMessageBox.ButtonRole.AcceptRole)
        stay = box.addButton(
            S.PIN_DATA_MOVE_KEEP.format(old=old), QMessageBox.ButtonRole.RejectRole
        )
        box.setDefaultButton(stay if keep else go)
        box.setEscapeButton(stay)
        name_controls(box)
        box.exec()
        return box.clickedButton() is go

    def _end_now(self, cable: str, wire: int, column: str) -> tuple[str, str] | None:
        """The From (`column`) or To end of the wire after an edit, as (connector, pin)."""
        w = self.store.doc.wire(cable, wire)
        if column == "From":
            cid, pin = w.from_connector, w.from_pin
        else:
            cid, pin = w.to_connector, w.to_pin
        return None if cid is None else (str(cid), str(pin))

    @staticmethod
    def _cell_done(cable: str, wire: int, column: str, text: str) -> str:
        """The outcome line of a cell edit, as a paste has one ("W1:2: To is now PL_J2:3."): an
        edit said nothing, and the person was not sure that it took (WALK-11)."""
        if not text:
            return S.WIRE_CELL_CLEARED.format(cable=cable, wire=wire, column=column)
        return S.WIRE_CELL_DONE.format(cable=cable, wire=wire, column=column, value=text)

    def add_draft(self) -> bool:
        """Add the wire typed on the new line. True when it went in; the message names it and
        says when it runs parallel to a wire that was there (UX-WIRES-06, -10)."""
        draft = self.model.draft
        problems = wires_io.apply_rows(self.store.doc.copy(), [draft]).problems
        if problems:
            self.model.problems[0] = "\n".join(p.removeprefix("Row: ") for p in problems)
            self.store.message.emit(S.NEW_WIRE_PROBLEM.format(problem=self.model.problems[0]))
            self._refresh_row(self.model.rowCount() - 1)
            return False
        before = self.store.wires()
        types = self.store.types()
        result = self.store.apply(S.UNDO_ADD_WIRE, lambda d: self._apply(d, [draft], types))
        if result is None:
            return False
        self.model.draft = WireRow(line=0)
        self.model.problems.pop(0, None)
        self._set_waiting(self.model.waiting, self.model.problems)
        old = {(w.cable, w.wire) for w in before}
        new = [w for w in self.store.wires() if (w.cable, w.wire) not in old]
        if new:
            self.store.message.emit(added_text(before, new[0]))
            return True
        # the row matched a wire between the same pins (as a pasted row does): say so, and show
        # that wire, instead of nothing (UX-WIRES-06)
        a, b = _end(draft.from_end or ""), _end(draft.to_end or "")
        same = parallel(self.store.wires(), a, b) if a is not None and b is not None else []
        if same:
            cable, number = same[0].rsplit(":", 1)
            self.store.select([wire_id(cable, int(number))])
            self.store.message.emit(
                S.WIRE_THERE.format(
                    a=f"{a[0]}:{a[1]}" if a else "-",
                    b=f"{b[0]}:{b[1]}" if b else "-",
                    wire=same[0],
                    what=S.WIRE_UPDATED if result.updated else S.WIRE_UNCHANGED,
                )
            )
        return True

    # ---- edits --------------------------------------------------------------------------------
    @staticmethod
    def _apply(
        doc: HarnessDoc, rows: list[WireRow], types: Types | None = None
    ) -> wires_io.WireImport:
        """Apply the rows; with `types`, a wire without a colour on a pigtail pin gets the colour
        of its code (R94)."""
        result = wires_io.apply_rows(doc, rows, types)
        if result.problems:
            raise DocError("; ".join(result.problems))
        return result

    @staticmethod
    def _move_wire(doc: HarnessDoc, cable: str, wire: int, column: str, text: str) -> bool:
        """New ends (From, To) or a new cable for a wire. True when done (`DocStore.apply`
        returns the result: None would read as refused, and the cell opened again)."""
        w = doc.wire(cable, wire)
        a = None if w.from_connector is None else (w.from_connector, str(w.from_pin))
        b = None if w.to_connector is None else (w.to_connector, str(w.to_pin))
        if column == "Cable":  # the wire moves: make it again in the other cable
            doc.move_wire(cable, wire, text or None)
            return True
        if column == "From":
            a = _moved_end(doc, text, a, S.END_FROM)
        else:
            b = _moved_end(doc, text, b, S.END_TO)
        for end, what in ((a, S.END_FROM), (b, S.END_TO)):
            if end is not None:
                if end[0] not in doc.connectors:
                    raise DocError(S.END_NO_CONNECTOR.format(end=what, cid=end[0]))
                if end[1] not in doc.pins(end[0]):
                    raise DocError(S.END_NO_PIN.format(end=what, cid=end[0], pin=end[1]))
        if a is None and b is None:
            raise DocError(S.WIRE_NEEDS_END)
        if a == b:
            raise DocError(S.WIRE_SAME_PIN)
        entry: list[dict[str, list[Any]]] = []
        if a is not None:
            entry.append({a[0]: [yaml_pin(a[1])]})
        entry.append({cable: [wire]})
        if b is not None:
            entry.append({b[0]: [yaml_pin(b[1])]})
        doc.data["connections"][w.index] = entry
        return True

    def _keep(self, rows: list[WireRow], problems: list[str]) -> None:
        lines = {r.line for r in rows}
        mapped: dict[int, list[str]] = {}
        general: list[str] = []
        for p in problems:
            m = _ROW_PROBLEM.match(p)
            if m and int(m.group(1)) in lines:
                mapped.setdefault(int(m.group(1)), []).append(m.group(2))
            else:
                general.append(p)
        if general:
            for line in lines:
                mapped.setdefault(line, []).extend(general)
        self._set_waiting(rows, {k: "\n".join(v) for k, v in mapped.items()})
        bad = len(self.model.problems)
        text = S.ROWS_WITH_PROBLEM if bad != 1 else S.ROWS_WITH_PROBLEM_ONE
        self.store.message.emit(text.format(n=bad, renamed=self._renamed()))

    # ---- view ---------------------------------------------------------------------------------
    def _set_waiting(self, rows: list[WireRow], problems: dict[int, str]) -> None:
        """Show the rows that wait. While their number stays, or when all of them went, the
        rows change in place: the cursor stays (a reset lost it, UX-WIRES-01, -02)."""
        model = self.model
        start, old = len(model.rows), len(model.waiting)
        last_column = len(COLUMNS) - 1
        self._syncing = True
        try:
            if len(rows) == old:
                model.waiting, model.problems = rows, problems
                last = model.rowCount() - 1
                model.dataChanged.emit(model.index(start, 0), model.index(last, last_column))
                model.headerDataChanged.emit(Qt.Orientation.Vertical, start, last)
            elif not rows:
                model.beginRemoveRows(QModelIndex(), start, start + old - 1)
                model.waiting, model.problems = rows, problems
                model.endRemoveRows()
                last = model.rowCount() - 1  # the new line (its problem went too)
                model.dataChanged.emit(model.index(last, 0), model.index(last, last_column))
            else:
                model.beginResetModel()
                model.waiting, model.problems = rows, problems
                model.endResetModel()
        finally:
            self._syncing = False
        self._show_problem()
        self._show_selection(self.store.selection)

    def _show_problem(self) -> None:
        """The text under the table: how many rows wait, and the reason of the first red row."""
        rows = self.model.waiting
        bad = [r for r in rows if r.line in self.model.problems]
        if not rows or not bad:
            self.problem_text.hide()
            self.problem_text.setText("")
            return
        first = bad[0]
        problem = "; ".join(self.model.problems[first.line].split("\n"))
        self.problem_text.setText(
            S.WAITING_ROWS.format(n=len(rows), bad=len(bad), row=first.line, problem=problem)
        )
        self.problem_text.show()

    def _refresh_row(self, row: int) -> None:
        self.model.dataChanged.emit(
            self.model.index(row, 0), self.model.index(row, len(COLUMNS) - 1)
        )
        self.model.headerDataChanged.emit(Qt.Orientation.Vertical, row, row)

    def _fit_columns(self) -> None:
        self.view.resizeColumnsToContents()
        header = self.view.horizontalHeader()
        for col in range(len(COLUMNS)):
            header.resizeSection(col, max(70, min(220, header.sectionSize(col))))

    def _reload(self) -> None:
        before = self.model.rowCount()
        self._syncing = True
        try:
            self.model.reload()
        finally:
            self._syncing = False
        # fit the columns to a harness that was opened or got its first wires; later edits keep
        # the widths the person chose (only the construction fitted them, to the empty table, so
        # From, To and Cable stayed cut off: VIS-15)
        if self.store.path != self._fitted_for or before <= 1 < self.model.rowCount():
            self._fitted_for = self.store.path
            self._fit_columns()
        self._show_filter()
        self._show_selection(self.store.selection)

    def select_shown(self) -> None:
        """Select all: the wire rows the table shows (a filter hides the others), as Ctrl+A in
        a spreadsheet does. The connectors are not in the table: they are left out (HF2-02)."""
        self.store.select([wire_id(c, n) for c, n in self.model.ids])

    def _table_selection(self) -> None:
        if self._syncing:
            return
        rows = sorted({i.row() for i in self._selection_model().selectedRows()})
        ids = [wire_id(*self.model.ids[r]) for r in rows if self.model.kind(r) == "wire"]
        others = [s for s in self.store.selection if not s.startswith("wire:")]
        if ids or any(self.model.kind(r) != "wire" for r in rows):
            others = []  # a click in the table chooses wires only
        self.store.select(others + ids)

    def _show_selection(self, ids: list[str]) -> None:
        rows: set[int] = set()
        for item in ids:
            parts = split_id(item)
            if parts[0] == "wire" and parts[2].isdigit() and str(int(parts[2])) == parts[2]:
                rows.update(self.model.rows_of((parts[1], int(parts[2]))))
            elif parts[0] == "cable":  # all its wires: grouped wires stay shown (UX-WIRES-04)
                rows.update(r for r, (cable, _) in enumerate(self.model.ids) if cable == parts[1])
        selection = QItemSelection()
        last = len(COLUMNS) - 1
        for first, final in _runs(sorted(rows)):  # one range for each run of rows
            selection.select(self.model.index(first, 0), self.model.index(final, last))
        self._syncing = True
        try:
            self._selection_model().select(
                selection,
                QItemSelectionModel.SelectionFlag.ClearAndSelect
                | QItemSelectionModel.SelectionFlag.Rows,
            )
        finally:
            self._syncing = False


def _cable_values(doc: HarnessDoc) -> dict[str, dict[str, object]]:
    """The gauge and the length (with its unit) of each cable of `doc`."""
    return {
        name: {
            "gauge": (c.get("gauge"), c.get("gauge_unit")),
            "length": (c.get("length"), c.get("length_unit")),
        }
        for name, c in doc.cables.items()
        if isinstance(c, dict)
    }
