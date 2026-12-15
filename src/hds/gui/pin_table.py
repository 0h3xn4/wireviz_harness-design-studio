# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The pin table of one connector: in the Inspector when one connector is selected
(`PinTablePanel`), and in a larger window that the button "Pin table…" of the Inspector opens
(`PinTableDialog`, the same panel).

One row for each pin. The column Pin shows the pin name (rename a pin on the canvas); the other
columns are `pin_table_columns()`: the pin label (the WireViz `pinlabels`) and the sidecar pin
fields of a pinout (`pins.<connector>.<pin>`: function, direction, level, role, description,
shared and notes; the column Shared shows and takes `true` or `false`).

- Edit a cell in place: one undo step.
- Select a cell and paste (Ctrl+V) a block of tab-separated cells from a spreadsheet: the block
  goes in from that cell, as ONE undo step. When the block does not fit the table, or a value
  fails the check of the sidecar, nothing changes and the window tells why. A block that starts
  in the column Pin must give the pin names of its rows as they are.
- An empty cell means "not given": it removes the value. The table fills in nothing.
- An empty Role cell shows, muted, the role that the reviewed `role_map` of `config/naming.json`
  gives the signal name, as `return (auto)` (REQ-GUI-19). It is a hint, not a value: it is not
  written, copied or read by the rules. Type the role to state it.
- In the window, Ctrl+Z and Ctrl+Shift+Z (Ctrl+Y) undo and redo the document, as in the main
  window; in a cell that is being edited they undo the typing (UX-WIRES-08)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QHeaderView, QLabel, QPushButton, QVBoxLayout, QWidget

from hds.gui import strings as S
from hds.gui.cell_table import CellModel, CellTable, Hints
from hds.gui.commands import EDIT_ERRORS, DocStore
from hds.gui.dialogs import Dialog, _button_row, note_label
from hds.gui.inspector import PIN_FIELDS, label_of, set_pin_meta
from hds.gui.lookup import auto_role
from hds.meta import DIRECTIONS
from hds.yaml_writer import DocError, HarnessDoc

_SPECS = {f.key: f for f in PIN_FIELDS}
VISIBLE_ROWS = 12  # the rows that the window shows when it opens; more rows scroll
WIDEST_COLUMN = 24  # characters: a longer value shows whole in its tooltip


@dataclass(frozen=True)
class PinColumn:
    """A column of the pin table: `key` is `signal` (the WireViz pin label) or a field of the
    sidecar `PinMeta`."""

    key: str
    title: str
    tip: str = ""


def pin_table_columns() -> list[PinColumn]:
    """The columns of the pin table after the column Pin, in their order.

    This is the one place to add a column. A field of the sidecar `PinMeta` needs only one more
    entry here, such as `PinColumn("description", label_of("description"))`: the reading, the
    editing and the paste of the table use this list."""
    return [
        PinColumn("signal", S.PIN_LABEL),
        PinColumn("function", label_of("function")),
        PinColumn("direction", label_of("direction"), ", ".join(DIRECTIONS)),
        PinColumn("level", label_of("level")),
        PinColumn("role", label_of("role")),
        PinColumn("description", label_of("description")),
        PinColumn("shared", S.SHARED_COLUMN, S.SHARED_COLUMN_TIP),
        PinColumn("notes", S.NOTES_COLUMN),
    ]


def _text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def pin_rows(doc: HarnessDoc, cid: str) -> list[list[str]]:
    """The rows of the pin table of `cid`: the pin, then the values of `pin_table_columns()`."""
    columns = pin_table_columns()
    signals = doc.signals(cid)
    rows = []
    for pin in doc.pins(cid):
        values = doc.meta.pin(cid, pin).to_dict()
        cells = [
            signals.get(pin, "") if c.key == "signal" else _text(values.get(c.key)) for c in columns
        ]
        rows.append([pin, *cells])
    return rows


def role_hints(doc: HarnessDoc, cid: str, table: dict[str, str]) -> Hints:
    """The hints of the pin table of `cid`: `return (auto)` in the Role cell of each pin with no
    stated role whose signal name the reviewed `role_map` (`table`) gives a role."""
    column = 1 + [c.key for c in pin_table_columns()].index("role")
    out: Hints = {}
    for row, pin in enumerate(doc.pins(cid)):
        role = auto_role(doc, cid, pin, table)
        if role:
            out[(row, column)] = (S.AUTO_VALUE.format(value=role), S.AUTO_ROLE_TIP)
    return out


def set_pin_cells(doc: HarnessDoc, cid: str, cells: dict[tuple[str, str], str]) -> int:
    """Set the cells {(pin, column key): text} of the pin table of `cid` ("" = not given).
    Raises `DocError` (or the error of the sidecar check) that names the pin and the column.
    Returns the count of cells set."""
    if cid not in doc.connectors:
        raise DocError(S.PIN_TABLE_GONE.format(cid=cid))
    titles = {c.key: c.title for c in pin_table_columns()}
    for (pin, key), text in cells.items():
        try:
            if key == "signal":
                doc.set_signal(cid, pin, text.strip() or None)
            else:
                set_pin_meta(doc, cid, pin, key, _SPECS[key].value(text))
        except EDIT_ERRORS as exc:
            raise DocError(
                S.PIN_CELL_PROBLEM.format(cid=cid, pin=pin, column=titles[key], error=exc)
            ) from exc
    return len(cells)


class PinTablePanel(QWidget):
    """The pin table of connector `cid` with its line of outcome: an edit of a cell and a paste
    are one undo step each. It follows the document (undo, redo, other edits). `fit_rows` is the
    count of rows it shows before it scrolls."""

    def __init__(
        self,
        store: DocStore,
        cid: str,
        parent: QWidget | None = None,
        fit_rows: int = VISIBLE_ROWS,
        name: str = S.PIN_TABLE_NAME,
        roles: Callable[[], dict[str, str]] = dict,
    ) -> None:
        super().__init__(parent)
        self.store = store
        self.cid = cid
        self.roles = roles  # the reviewed role_map of the config folder (hints)
        self.columns = pin_table_columns()
        model = CellModel(
            [S.PIN, *(c.title for c in self.columns)], self, read_only=(0,), on_edit=self.edit_cell
        )
        model.tips = {i + 1: c.tip for i, c in enumerate(self.columns) if c.tip}
        self.table = CellTable(model, name, on_paste=self.paste_cells, fit_rows=fit_rows)
        self.table.setObjectName("pin_table")
        self.table.widest_column = WIDEST_COLUMN
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header.setStretchLastSection(True)
        self.outcome = note_label()
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.addWidget(self.table, 1)
        box.addWidget(self.outcome)
        store.changed.connect(self.refresh)
        self.refresh()
        self.fit_columns()

    def fit_columns(self) -> None:
        """Each column as wide as its contents, at most `WIDEST_COLUMN` characters."""
        self.table.resizeColumnsToContents()
        widest = self.table.fontMetrics().averageCharWidth() * WIDEST_COLUMN
        header = self.table.horizontalHeader()
        for c in range(self.model.columnCount()):
            if header.sectionSize(c) > widest:
                header.resizeSection(c, widest)
        self.table.updateGeometry()

    @property
    def model(self) -> CellModel:
        return self.table.cells

    def refresh(self) -> None:
        """Show the pins of the document as it is now."""
        doc = self.store.doc
        if self.cid not in doc.connectors:
            self.model.set_rows([])
            self.table.setEnabled(False)
            self.outcome.setText(S.PIN_TABLE_GONE.format(cid=self.cid))
            return
        self.table.setEnabled(True)
        self.model.set_rows(pin_rows(doc, self.cid), role_hints(doc, self.cid, self.roles()))

    def _apply(self, what: str, cells: dict[tuple[str, str], str]) -> bool:
        """Set `cells` in one undo step; on a problem show it and change nothing."""
        problem: list[str] = []
        cid = self.cid

        def edit(doc: HarnessDoc) -> int:
            try:
                return set_pin_cells(doc, cid, cells)
            except EDIT_ERRORS as exc:
                problem.append(str(exc))
                raise

        done = self.store.apply(what, edit)
        if done is None:
            self.outcome.setText(S.NOT_CHANGED_NOTHING.format(error=problem[0] if problem else ""))
            self.refresh()
            return False
        self.outcome.setText("")
        return True

    def edit_cell(self, row: int, column: int, text: str) -> bool:
        """Set one cell (one undo step). True when the document changed."""
        if column == 0 or not 0 <= row < len(self.model.rows):
            return False
        pin = self.model.text(row, 0)
        col = self.columns[column - 1]
        what = S.UNDO_PIN_CELL.format(column=col.title.lower(), cid=self.cid, pin=pin)
        return self._apply(what, {(pin, col.key): text})

    def paste_cells(self, row: int, column: int, block: list[list[str]]) -> bool:
        """Paste `block` (rows of cells) from cell (`row`, `column`), in ONE undo step. Refused,
        with nothing changed, when the block does not fit or a value fails the check."""
        rows = self.model.rows
        if not block or not any(any(c for c in line) for line in block):
            self.outcome.setText(S.NOT_CHANGED_NOTHING.format(error=S.PASTE_NO_CELLS))
            return False
        if not 0 <= row < len(rows) or not 0 <= column < len(self.model.headers):
            self.outcome.setText(S.NOT_CHANGED_NOTHING.format(error=S.PASTE_SELECT_CELL))
            return False
        width = max(len(line) for line in block)
        room_rows, room_columns = len(rows) - row, len(self.model.headers) - column
        if len(block) > room_rows or width > room_columns:
            error = S.PASTE_TOO_BIG.format(
                rows=len(block),
                columns=width,
                room_rows=room_rows,
                room_columns=room_columns,
            )
            self.outcome.setText(S.NOT_CHANGED_NOTHING.format(error=error))
            return False
        cells: dict[tuple[str, str], str] = {}
        for i, line in enumerate(block):
            pin = rows[row + i][0]
            for j, text in enumerate(line):  # a short line leaves the cells right of it
                col = column + j
                if col == 0:  # the column Pin: the names must be those of the rows
                    if text != pin:
                        error = S.PASTE_PIN_MISMATCH.format(row=row + i + 1, text=text, pin=pin)
                        self.outcome.setText(S.NOT_CHANGED_NOTHING.format(error=error))
                        return False
                    continue
                cells[(pin, self.columns[col - 1].key)] = text
        if not cells:
            self.outcome.setText(S.NOT_CHANGED_NOTHING.format(error=S.PIN_NAME_READ_ONLY))
            return False
        ok = self._apply(S.UNDO_PIN_PASTE.format(n=len(cells), cid=self.cid), cells)
        if ok:
            self.outcome.setText(S.PASTED_CELLS.format(n=len(cells)))
        return ok


class PinTableDialog(Dialog):
    """The pin table of connector `cid` in a window of its own (the large view)."""

    def __init__(
        self,
        store: DocStore,
        cid: str,
        parent: QWidget | None = None,
        roles: Callable[[], dict[str, str]] = dict,
    ) -> None:
        super().__init__(S.PIN_TABLE_TITLE.format(cid=cid), parent)
        self.store = store
        self.cid = cid
        self.box.addWidget(note_label(S.PIN_TABLE_TEXT))
        self.panel = PinTablePanel(store, cid, self, roles=roles)
        self.box.addWidget(self.panel, 1)
        close = QPushButton(S.CLOSE)
        close.clicked.connect(self.close)
        self.box.addLayout(_button_row(close))
        # the undo keys of the main window do not reach this window (UX-WIRES-08)
        stack = store.undo_stack
        for key, slot in (
            (QKeySequence.StandardKey.Undo, stack.undo),
            (QKeySequence.StandardKey.Redo, stack.redo),
        ):
            for sequence in QKeySequence.keyBindings(key):
                QShortcut(sequence, self, slot)

    # the panel, as the window had them before
    @property
    def table(self) -> CellTable:
        return self.panel.table

    @property
    def model(self) -> CellModel:
        return self.panel.model

    @property
    def outcome(self) -> QLabel:
        return self.panel.outcome

    @property
    def columns(self) -> list[PinColumn]:
        return self.panel.columns

    @property
    def roles(self) -> Callable[[], dict[str, str]]:
        return self.panel.roles

    def refresh(self) -> None:
        self.panel.refresh()

    def edit_cell(self, row: int, column: int, text: str) -> bool:
        return self.panel.edit_cell(row, column, text)

    def paste_cells(self, row: int, column: int, block: list[list[str]]) -> bool:
        return self.panel.paste_cells(row, column, block)
