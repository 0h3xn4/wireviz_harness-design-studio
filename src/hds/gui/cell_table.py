# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""A small table of text cells: the authors and revisions of the Inspector and the pin table.

The table holds no data of its own. The owner shows the rows of the document with `set_rows`.
An edit of a cell calls `on_edit(row, column, text)`, and a paste (Ctrl+V, a block of
tab-separated cells from a spreadsheet) calls `on_paste(row, column, cells)` at the current
cell. Delete empties the current cell (an edit to ""); the key stays in the table, so that it
never deletes what the canvas has selected. These functions make the change through
`DocStore.apply` (one undo step) and show the document again. After a change the model tells
the view only what changed (REQ-PERF-01).

An empty cell may show a hint (`set_rows(rows, hints)`): a muted text with a tooltip, such as
`return (auto)`. A hint is not a value: an edit of the cell starts empty, and a copy or a paste
does not see it."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from heapq import nlargest
from typing import Any

from PySide6.QtCore import (
    QAbstractTableModel,
    QEvent,
    QModelIndex,
    QPersistentModelIndex,
    QSize,
    Qt,
)
from PySide6.QtGui import QBrush, QFont, QFontMetricsF, QGuiApplication, QKeyEvent, QKeySequence
from PySide6.QtWidgets import (
    QAbstractItemDelegate,
    QAbstractItemView,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTableView,
    QWidget,
)

from hds.gui import strings as S
from hds.gui.theme import current_theme

_Index = QModelIndex | QPersistentModelIndex
#: on_edit(row, column, text) -> True when the document changed
EditFn = Callable[[int, int, str], bool]
#: on_paste(row, column, cells) -> True when the document changed
PasteFn = Callable[[int, int, list[list[str]]], bool]
#: (row, column) -> (the hint text, its tooltip) of an empty cell
Hints = dict[tuple[int, int], tuple[str, str]]
HINT = "text.muted"  # the colour token of a hint


def clipboard_cells(text: str) -> list[list[str]]:
    """The cells of a tab-separated text (a block copied from a spreadsheet), one list for each
    line. The line break at the end is not a line. Each cell is without outer spaces."""
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    while lines and not lines[-1].strip():
        lines.pop()
    return [[cell.strip() for cell in line.split("\t")] for line in lines]


def put_block(
    rows: Sequence[Sequence[str]],
    row: int,
    column: int,
    block: Sequence[Sequence[str]],
    width: int,
    first: str,
) -> tuple[list[list[str]], list[int | None]] | str:
    """`rows` (of `width` cells) with the cells of `block` put in from (`row`, `column`), and for
    each row of the result its row in `rows` (None: a row added at the end). A row whose first
    cell becomes empty is removed. A text is the reason of a refusal: no cell there, a block
    too wide, or a new row without its first cell (the text `first`). The tables that a person
    types into with an empty last row use it (a device made by hand, the requirements)."""
    if not 0 <= row <= len(rows) or not 0 <= column < width:
        return S.PASTE_SELECT_CELL
    widest = max((len(line) for line in block), default=0)
    if column + widest > width:
        return S.PASTE_TOO_WIDE.format(columns=widest, room=width - column)
    new = [list(r) + [""] * (width - len(r)) for r in rows]
    for i, line in enumerate(block):
        r = row + i
        if r == len(new):
            new.append([""] * width)
        for j, text in enumerate(line):
            new[r][column + j] = text.strip()
        if r >= len(rows) and not new[r][0]:
            return first
    kept = [i for i, r in enumerate(new) if r[0]]
    return [new[i] for i in kept], [i if i < len(rows) else None for i in kept]


class CellModel(QAbstractTableModel):
    """Rows of text cells under `headers`. Columns in `read_only` cannot be edited."""

    def __init__(
        self,
        headers: Sequence[str],
        parent: QWidget | None = None,
        read_only: Sequence[int] = (),
        on_edit: EditFn | None = None,
    ) -> None:
        super().__init__(parent)
        self.headers = list(headers)
        self.read_only = set(read_only)
        self.on_edit = on_edit
        self.rows: list[list[str]] = []
        self.tips: dict[int, str] = {}  # column -> tooltip of its header
        # column -> its name for a screen reader when the header alone is ambiguous (A11Y3-13:
        # "Part" beside "Part number"); the header shows the short text
        self.spoken: dict[int, str] = {}
        self.hints: Hints = {}

    def set_rows(self, rows: Sequence[Sequence[str]], hints: Hints | None = None) -> None:
        """Show `rows`, with `hints` in empty cells. The view hears of the rows that changed
        only."""
        new = [list(r) + [""] * (len(self.headers) - len(r)) for r in rows]
        old = self.rows
        last = len(self.headers) - 1
        new_hints = dict(hints or {})
        moved = {r for (r, _), h in (self.hints.items() ^ new_hints.items())}
        self.hints = new_hints
        if len(new) == len(old):
            changed = [
                i for i, (a, b) in enumerate(zip(old, new, strict=True)) if a != b or i in moved
            ]
            self.rows = new
            if changed:
                self.dataChanged.emit(self.index(changed[0], 0), self.index(changed[-1], last))
            return
        start = 0
        while start < min(len(new), len(old)) and new[start] == old[start]:
            start += 1
        if len(new) > len(old):
            self.beginInsertRows(QModelIndex(), start, start + len(new) - len(old) - 1)
            self.rows = new
            self.endInsertRows()
        else:
            self.beginRemoveRows(QModelIndex(), start, start + len(old) - len(new) - 1)
            self.rows = new
            self.endRemoveRows()
        if new:  # the rows after the change may show other values
            self.dataChanged.emit(self.index(0, 0), self.index(len(new) - 1, last))

    def text(self, row: int, column: int) -> str:
        return self.rows[row][column]

    def shown(self, row: int, column: int) -> str:
        """The text the cell shows: its value, else its hint."""
        text = self.rows[row][column]
        hint = None if text else self.hints.get((row, column))
        return hint[0] if hint else text

    def shown_column(self, column: int, rows: range) -> list[str]:
        """`shown(row, column)` of each of `rows` (a range with step 1), in one pass."""
        start = rows.start
        cells = [r[column] for r in self.rows[start : rows.stop]]
        for (row, col), hint in self.hints.items():
            if col == column and rows.start <= row < rows.stop and hint and not cells[row - start]:
                cells[row - start] = hint[0]
        return cells

    # ---- Qt model -----------------------------------------------------------------------------
    def rowCount(self, parent: _Index = QModelIndex()) -> int:  # noqa: B008
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent: _Index = QModelIndex()) -> int:  # noqa: B008
        return 0 if parent.isValid() else len(self.headers)

    def headerData(
        self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole
    ) -> Any:
        if orientation != Qt.Orientation.Horizontal:
            return str(section + 1) if role == Qt.ItemDataRole.DisplayRole else None
        if role == Qt.ItemDataRole.DisplayRole:
            return self.headers[section]
        if role == Qt.ItemDataRole.ToolTipRole:
            return self.tips.get(section)
        if role == Qt.ItemDataRole.AccessibleTextRole:
            return self.spoken.get(section)
        return None

    def flags(self, index: _Index) -> Qt.ItemFlag:
        if not index.isValid():
            return Qt.ItemFlag.NoItemFlags
        flags = Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
        if index.column() not in self.read_only and self.on_edit is not None:
            flags |= Qt.ItemFlag.ItemIsEditable
        return flags

    def data(self, index: _Index, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if not index.isValid():
            return None
        text = self.rows[index.row()][index.column()]
        hint = None if text else self.hints.get((index.row(), index.column()))
        if role == Qt.ItemDataRole.EditRole:
            return text
        if role == Qt.ItemDataRole.DisplayRole:
            return hint[0] if hint else text
        if role == Qt.ItemDataRole.ToolTipRole:
            return hint[1] if hint else text or None
        if role == Qt.ItemDataRole.ForegroundRole and hint:
            return QBrush(current_theme().color(HINT))
        return None

    def setData(self, index: _Index, value: Any, role: int = Qt.ItemDataRole.EditRole) -> bool:
        if role != Qt.ItemDataRole.EditRole or not index.isValid() or self.on_edit is None:
            return False
        if index.column() in self.read_only:
            return False
        text = str(value if value is not None else "").strip()
        if text == self.rows[index.row()][index.column()]:
            return False
        return self.on_edit(index.row(), index.column(), text)


def editor_name(model: CellModel, row: int, column: int) -> str:
    """The name of the editor of a cell for a screen reader: its column and its row by the first
    cell ("Function of Pin 1"); by number when the row has no first cell or the first cell is
    edited (HF8-32)."""
    column_title = model.spoken.get(column, model.headers[column])
    key = model.text(row, 0) if 0 <= row < len(model.rows) else ""
    if column == 0 or not key:
        return S.CELL_EDITOR_ROW.format(column=column_title, row=row + 1)
    return S.CELL_EDITOR_NAME.format(column=column_title, row=f"{model.headers[0]} {key}")


class _NamedEditors(QStyledItemDelegate):
    """The cells of a `CellTable` as Qt draws them; each editor gets the name of its cell before
    it takes the focus (HF8-32: an unnamed edit field was announced)."""

    def __init__(self, model: CellModel, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.cells = model

    def createEditor(
        self,
        parent: QWidget,
        option: QStyleOptionViewItem,
        index: QModelIndex | QPersistentModelIndex,
    ) -> QWidget:
        editor = super().createEditor(parent, option, index)
        editor.setAccessibleName(editor_name(self.cells, index.row(), index.column()))
        return editor


# from this many rows a column is as wide as its widest texts, measured from the text first
# (LAG2-03: Qt asked the model for every role of every cell, 0.4 s for a connector of 1,244 pins
# at each Enter in the Inspector)
MANY_ROWS = 200
TOP_TEXTS = 8  # the widest texts of a column whose cells are measured as Qt measures them


def measured_rows(view: QTableView, count: int) -> range:
    """The rows of which `QTableView.sizeHintForColumn` measures the cells of a table of
    `count` rows with no hidden row, up to the `resizeContentsPrecision` of its header (1,000
    rows): from the top row in view down to the last row in view (of a hidden table: to the
    last row), then one row below and one above in turn while there are rows on both sides."""
    header = view.verticalHeader()
    limit = view.horizontalHeader().resizeContentsPrecision()
    top = max(0, header.visualIndexAt(0))
    bottom = header.visualIndexAt(view.viewport().height())
    last = count - 1
    if not view.isVisible() or bottom == -1:
        bottom = last
    if limit > 0:
        bottom = min(bottom, top + limit - 1)
    done = bottom - top + 1
    while done != limit and (top > 0 or bottom < last):
        if (done % 2 and top > 0) or bottom == last:
            top -= 1
        else:
            bottom += 1
        done += 1
    return range(top, bottom + 1)


def widest_hint(
    view: QTableView,
    column: int,
    rows: Iterable[int],
    text: Callable[[int, int], str],
    font: Callable[[int], QFont] | None = None,
    spans: Mapping[int, int] | None = None,
    column_texts: Sequence[str] | None = None,
) -> int:
    """`QTableView.sizeHintForColumn(column)` over `rows` (`measured_rows`), with the delegate
    asked for the cells of the `TOP_TEXTS` widest texts only (`text(row, column)` in the font
    `font(row)`, else the font of the view): the other cells are narrower. `spans`: row -> the
    width of a span that starts at column 0 of that row; as Qt, such a cell asks for its width
    less the widths of the columns after column 0 that it covers (LAG2-03, LAG2-06).
    `column_texts`: `text(row, column)` of each of `rows` with no span, when the caller has
    them at hand (`CellModel.shown_column`)."""
    view.ensurePolished()  # as Qt: the font of the style
    plain = view.font()
    widths: dict[tuple[str, str], float] = {}  # (font, text) -> its width: texts repeat
    metrics: dict[str, QFontMetricsF] = {}

    def advance(row: int) -> float:
        words = text(row, column)
        f = plain if font is None else font(row)
        key = (f.key(), words)
        width = widths.get(key)
        if width is None:
            m = metrics.get(key[0])
            if m is None:
                m = metrics[key[0]] = QFontMetricsF(f)
            width = widths[key] = m.horizontalAdvance(words)
        return width

    spanning = spans if spans is not None and column == 0 else {}
    plain_rows = [r for r in rows if r not in spanning]
    option = QStyleOptionViewItem()
    view.initViewItemOption(option)
    model = view.model()

    def asked(row: int) -> int:
        index = model.index(row, column)
        return int(view.itemDelegateForIndex(index).sizeHint(option, index).width())

    hint = 0
    if font is None:  # one font: each text measured once, no `QFont.key` per row (R232)
        texts = [text(r, column) for r in plain_rows] if column_texts is None else column_texts
        measure = QFontMetricsF(plain).horizontalAdvance
        width_of = {t: measure(t) for t in set(texts)}
        width_at = [width_of[t] for t in texts]
        # as sorted(..., reverse=True)[:TOP_TEXTS]: of equal widths the upper row first
        top = [
            plain_rows[i] for i in nlargest(TOP_TEXTS, range(len(texts)), key=width_at.__getitem__)
        ]
    else:
        top = sorted(plain_rows, key=advance, reverse=True)[:TOP_TEXTS]
    for row in top:
        hint = max(hint, asked(row))
    by_width: dict[int, list[int]] = {}
    for row in rows:
        if row in spanning:
            by_width.setdefault(spanning[row], []).append(row)
    for width, span_rows in by_width.items():
        # Qt takes the widths of columns 1 to `width` (one past the span: 0 past the end)
        covered = sum(view.columnWidth(c) for c in range(1, width + 1) if c < model.columnCount())
        for row in sorted(span_rows, key=advance, reverse=True)[:TOP_TEXTS]:
            hint = max(hint, asked(row) - covered)
    return hint + 1 if view.showGrid() else hint


class CellTable(QTableView):
    """A view of a `CellModel`: Ctrl+V pastes a block at the current cell. With `fit_rows`, the
    size it asks for is the width of all its columns and the height of up to `fit_rows` rows
    (more rows scroll); with `widest_column` (characters) no column asks for more.

    Each cell editor has the name of its cell. In a table of a form, where Tab leaves the table
    (A11Y-01), Tab in a cell editor sets the value and closes the editor on its cell, as Enter
    does; in a sheet (`mark_sheet`, Tab between cells) it opens the next cell (HF8-32)."""

    def __init__(
        self,
        model: CellModel,
        name: str,
        parent: QWidget | None = None,
        on_paste: PasteFn | None = None,
        fit_rows: int | None = None,
    ) -> None:
        super().__init__(parent)
        self.cells = model
        self.on_paste = on_paste
        self.fit_rows = fit_rows
        self.widest_column: int | None = None  # characters: the widest column it asks for
        # characters: the widest the table asks to be (a table of many columns scrolls)
        self.widest_table: int | None = None
        # rows: the fewest whole rows that the table shows, under its header and above its
        # scroll bar, when its window is made small (VIS7-05); None: Qt's minimum
        self.min_rows: int | None = None
        self.setModel(model)
        self.setItemDelegate(_NamedEditors(model, self))
        self.setAccessibleName(name)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectItems)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setEditTriggers(
            QAbstractItemView.EditTrigger.DoubleClicked
            | QAbstractItemView.EditTrigger.EditKeyPressed
            | QAbstractItemView.EditTrigger.AnyKeyPressed
        )
        self.setWordWrap(False)
        self.verticalHeader().setVisible(False)
        # (column, rows measured) -> its width from `sizeHintForColumn`
        self._widths: dict[tuple[int, int, int, int], int] = {}
        for signal in (
            model.modelReset,
            model.dataChanged,
            model.rowsInserted,
            model.rowsRemoved,
            model.layoutChanged,
        ):
            signal.connect(self._widths.clear)

    def sizeHintForColumn(self, column: int) -> int:
        """As Qt's, but in a table of `MANY_ROWS` or more only the cells of the `TOP_TEXTS`
        widest texts (by the font) of the rows that Qt measures (`measured_rows`) are measured
        as Qt measures a cell (`widest_hint`), and the width is kept until the rows change. The
        width is the same as Qt's."""
        model = self.cells
        count = model.rowCount()
        if (
            count < MANY_ROWS
            or not 0 <= column < model.columnCount()
            or self.horizontalHeader().resizeContentsPrecision() == 0
        ):
            return int(super().sizeHintForColumn(column))
        rows = measured_rows(self, count)
        key = (column, rows.start, rows.stop, len(rows))
        kept = self._widths.get(key)
        if kept is None:
            kept = self._widths[key] = widest_hint(
                self, column, rows, model.shown, column_texts=model.shown_column(column, rows)
            )
        return kept

    def changeEvent(self, event: QEvent) -> None:
        if event.type() in (QEvent.Type.FontChange, QEvent.Type.StyleChange):
            self._widths.clear()
        super().changeEvent(event)

    def sizeHint(self) -> QSize:
        hint = super().sizeHint()
        if self.fit_rows is None:
            return hint
        frame = 2 * self.frameWidth()
        bar = self.verticalScrollBar().sizeHint().width()
        header = self.horizontalHeader()
        need = [
            max(self.sizeHintForColumn(c), header.sectionSizeHint(c))
            for c in range(self.cells.columnCount())
        ]
        if self.widest_column is not None:  # a longer value shows whole in its tooltip
            most = self.fontMetrics().averageCharWidth() * self.widest_column
            need = [min(n, most) for n in need]
        if need and header.stretchLastSection():  # a stretched section is at least this wide
            need[-1] = max(need[-1], header.defaultSectionSize())
        columns = sum(need)
        width = columns + frame + bar
        if self.widest_table is not None:
            width = min(width, self.fontMetrics().averageCharWidth() * self.widest_table)
        rows = min(self.cells.rowCount(), self.fit_rows)
        height = self.horizontalHeader().height() + frame
        height += sum(self.rowHeight(r) for r in range(rows))
        height += self.horizontalScrollBar().sizeHint().height()
        return QSize(max(hint.width(), width), max(hint.height(), height))

    def minimumSizeHint(self) -> QSize:
        hint = super().minimumSizeHint()
        if self.min_rows is None:
            return hint
        height = self.horizontalHeader().sizeHint().height() + 2 * self.frameWidth()
        height += self.verticalHeader().defaultSectionSize() * self.min_rows
        height += self.horizontalScrollBar().sizeHint().height()
        return QSize(hint.width(), max(hint.height(), height))

    def closeEditor(self, editor: QWidget, hint: QAbstractItemDelegate.EndEditHint) -> None:
        """Tab in a cell editor of a form table: the value is set (the delegate committed it)
        and the editor closes on its cell, with the keys in the table; no editor of the next
        cell opens unasked (HF8-32). In a sheet Tab goes on to the next cell as Qt does."""
        moves = (
            QAbstractItemDelegate.EndEditHint.EditNextItem,
            QAbstractItemDelegate.EndEditHint.EditPreviousItem,
        )
        if hint not in moves or self.tabKeyNavigation():
            super().closeEditor(editor, hint)
            return
        had = self.window().focusWidget() is editor  # also while the window is not active
        super().closeEditor(editor, QAbstractItemDelegate.EndEditHint.NoHint)
        if had:
            self.setFocus(Qt.FocusReason.OtherFocusReason)

    def paste_text(self, text: str) -> bool:
        """Paste the tab-separated `text` at the current cell. True when the document changed."""
        if self.on_paste is None:
            return False
        index = self.currentIndex()
        row, column = (index.row(), index.column()) if index.isValid() else (-1, -1)
        return self.on_paste(row, column, clipboard_cells(text))

    @staticmethod
    def _is_delete(event: QKeyEvent) -> bool:
        return event.key() == Qt.Key.Key_Delete and not (
            event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
        )

    def event(self, event: QEvent) -> bool:
        # Delete is a key of the table here, not the shortcut of the window (Edit > Delete)
        if (
            event.type() == QEvent.Type.ShortcutOverride
            and isinstance(event, QKeyEvent)
            and self._is_delete(event)
            and self.cells.on_edit is not None
        ):
            event.accept()
            return True
        return super().event(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if self._is_delete(event) and self.cells.on_edit is not None:
            index = self.currentIndex()
            if index.isValid() and self.cells.flags(index) & Qt.ItemFlag.ItemIsEditable:
                self.cells.setData(index, "", Qt.ItemDataRole.EditRole)
            event.accept()
            return
        if self.on_paste is not None and event.matches(QKeySequence.StandardKey.Paste):
            self.paste_text(QGuiApplication.clipboard().text())
            event.accept()
            return
        if event.matches(QKeySequence.StandardKey.Copy):  # the value, never a hint
            index = self.currentIndex()
            if index.isValid():
                QGuiApplication.clipboard().setText(self.cells.text(index.row(), index.column()))
            event.accept()
            return
        super().keyPressEvent(event)
