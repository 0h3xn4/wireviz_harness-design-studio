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
  fails the check of the sidecar, nothing changes and the window tells why.
- A team's pin table pastes as it is (R104 TPL-05). A block that starts in the column Pin is
  matched to the rows by its pin names, in any order; a pin that the connector does not have
  changes nothing. A first row of headings (`Pinout`, `Function`, `Direction`, ...: the column
  titles, their keys, and the headings of `hds.pin_words` and `naming.json` `pin_columns`) puts
  each column into its own column, wherever the paste starts. Without headings, **Paste with
  columns…** of the window lets the person pick the column of each pasted column.
- The Direction column reads the team's words (`PWR-IN`, `I/O`, `-`) through the direction
  words (`hds.pin_words`, `naming.json` `direction_words`): the direction, the role when the
  role cell is not given, and the word kept in the notes; the outcome says what each word
  became. A word that the table does not hold changes nothing and is named.
- An empty cell means "not given": it removes the value. The table fills in nothing.
- An empty Role cell shows, muted, the role that the reviewed `role_map` of `config/naming.json`
  gives the signal name, as `return (auto)` (REQ-GUI-19). It is a hint, not a value: it is not
  written, copied or read by the rules. Type the role to state it.
- In the window, Ctrl+Z and Ctrl+Shift+Z (Ctrl+Y) undo and redo the document, as in the main
  window; in a cell that is being edited they undo the typing (UX-WIRES-08)."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QComboBox,
    QDialogButtonBox,
    QFormLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from hds.gui import strings as S
from hds.gui.a11y import mark_sheet
from hds.gui.cell_table import CellModel, CellTable, Hints, clipboard_cells
from hds.gui.commands import EDIT_ERRORS, DocStore
from hds.gui.dialogs import Dialog, _button_row, note_label, undo_keys
from hds.gui.inspector_fields import PIN_FIELDS, label_of, set_pin_meta
from hds.gui.lookup import auto_role
from hds.meta import DIRECTIONS, PinMeta
from hds.pin_words import (
    NONE_WORD,
    DirectionWord,
    column_aliases,
    column_key,
    direction_words,
    note_with_word,
    read_direction,
)
from hds.yaml_writer import DocError, HarnessDoc

# The direction words and the column headings that the table reads (`hds.config.pin_table_words`)
Words = tuple[Mapping[str, DirectionWord], Mapping[str, str]]
PIN_KEY = "pin"  # the key of the column Pin in a paste by columns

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
    own = doc.meta.pins.get(cid, {})
    blank: dict[str, Any] | None = None  # the values of a pin with no record (most pins)
    for pin in doc.pins(cid):
        record = own.get(str(pin))
        if record is not None:
            values = record.to_dict()
        else:
            values = blank = PinMeta().to_dict() if blank is None else blank
        cells = [
            signals.get(pin, "") if c.key == "signal" else _text(values.get(c.key)) for c in columns
        ]
        rows.append([pin, *cells])
    return rows


def role_hints(doc: HarnessDoc, cid: str, table: dict[str, str]) -> Hints:
    """The hints of the pin table of `cid`: `return? (proposed, not stated)` in the Role cell of
    each pin with no stated role whose signal name the reviewed `role_map` (`table`) gives a
    role (HF10-09)."""
    column = 1 + [c.key for c in pin_table_columns()].index("role")
    out: Hints = {}
    for row, pin in enumerate(doc.pins(cid)):
        role = auto_role(doc, cid, pin, table)
        if role:
            out[(row, column)] = (S.AUTO_ROLE_VALUE.format(value=role), S.AUTO_ROLE_TIP)
    return out


def built_in_words() -> Words:
    """The built-in direction words and headings (no config folder)."""
    return direction_words(), column_aliases()


def _read_words(
    doc: HarnessDoc,
    cid: str,
    cells: dict[tuple[str, str], str],
    words: Mapping[str, DirectionWord],
    became: dict[str, int] | None,
) -> dict[tuple[str, str], str]:
    """The cells with each Direction cell read as a team word (R104 TPL-05, TPL-13): the
    direction; the role of the word when the paste gives no role of the pin; the word kept in the
    notes. Raises `DocError` that names the pin for a word that the table does not hold."""
    out = dict(cells)
    titles = {c.key: c.title for c in pin_table_columns()}
    for (pin, key), text in cells.items():
        if key != "direction":
            continue
        try:
            word = read_direction(text, words)
        except ValueError as exc:
            raise DocError(
                S.PIN_CELL_PROBLEM.format(cid=cid, pin=pin, column=titles[key], error=exc)
            ) from exc
        if word is None:
            continue
        out[(pin, key)] = word.direction or ""
        if word.role and not cells.get((pin, "role"), "").strip():
            out[(pin, "role")] = word.role
        notes = cells.get((pin, "notes"), doc.meta.pin(cid, pin).notes or "")
        kept = note_with_word(notes, word.word) or ""
        if kept != notes or (pin, "notes") in cells:
            out[(pin, "notes")] = kept
        if became is not None and word.word.casefold() != (word.direction or ""):
            became[word.became()] = became.get(word.became(), 0) + 1
    return out


def set_pin_cells(
    doc: HarnessDoc,
    cid: str,
    cells: dict[tuple[str, str], str],
    words: Mapping[str, DirectionWord] | None = None,
    became: dict[str, int] | None = None,
) -> int:
    """Set the cells {(pin, column key): text} of the pin table of `cid` ("" = not given). A
    Direction cell is read as a direction word (`words`, default the built-in ones; `became`
    counts what each word that is not a plain direction became). Raises `DocError` (or the error
    of the sidecar check) that names the pin and the column. Returns the count of cells set."""
    if cid not in doc.connectors:
        raise DocError(S.PIN_TABLE_GONE.format(cid=cid))
    titles = {c.key: c.title for c in pin_table_columns()}
    cells = _read_words(doc, cid, cells, direction_words() if words is None else words, became)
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
        words: Callable[[], Words] = built_in_words,
    ) -> None:
        super().__init__(parent)
        self.store = store
        self.cid = cid
        self.roles = roles  # the reviewed role_map of the config folder (hints)
        self.words = words  # the direction words and headings of naming.json (R104 TPL-05)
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
        """Set `cells` in one undo step; on a problem show it and change nothing. The outcome
        says what each direction word became."""
        problem: list[str] = []
        cid = self.cid
        words = self.words()[0]
        became: dict[str, int] = {}

        def edit(doc: HarnessDoc) -> int:
            became.clear()
            try:
                return set_pin_cells(doc, cid, cells, words, became)
            except EDIT_ERRORS as exc:
                problem.append(str(exc))
                raise

        done = self.store.apply(what, edit)
        if done is None:
            self.outcome.setText(S.NOT_CHANGED_NOTHING.format(error=problem[0] if problem else ""))
            self.refresh()
            return False
        self.became = [f"{b} ({n})" for b, n in became.items()]
        self.outcome.setText(self._became_text())
        return True

    became: list[str] = []  # what each direction word of the last edit became

    def _became_text(self) -> str:
        if not self.became:
            return ""
        return S.DIRECTION_WORDS_BECAME.format(words="; ".join(self.became))

    def edit_cell(self, row: int, column: int, text: str) -> bool:
        """Set one cell (one undo step). True when the document changed."""
        if column == 0 or not 0 <= row < len(self.model.rows):
            return False
        pin = self.model.text(row, 0)
        col = self.columns[column - 1]
        what = S.UNDO_PIN_CELL.format(column=col.title.lower(), cid=self.cid, pin=pin)
        return self._apply(what, {(pin, col.key): text})

    def _refuse(self, error: str) -> bool:
        self.outcome.setText(S.NOT_CHANGED_NOTHING.format(error=error))
        return False

    def keys(self) -> list[str]:
        """The keys of the columns of the table, the column Pin first (`PIN_KEY`)."""
        return [PIN_KEY, *(c.key for c in self.columns)]

    def heading_keys(self, line: list[str]) -> list[str | None] | None:
        """The column keys of a first row of headings (None for an empty heading); None when
        the row is no row of headings (a heading of the pin, or two headings of columns). A
        heading that is no column is a `DocError`."""
        keys, aliases = self.keys(), self.words()[1]
        titles = {c.title: c.key for c in self.columns} | {S.PIN: PIN_KEY}
        found: list[str | None] = []
        for text in line:
            key = titles.get(text.strip()) or column_key(text, keys, aliases)
            found.append(key if text.strip() else None)
        named = [k for k in found if k is not None]
        if len(named) < 2 and PIN_KEY not in named:
            return None
        unknown = [t for t, k in zip(line, found, strict=True) if t.strip() and k is None]
        if unknown:
            raise DocError(S.PASTE_UNKNOWN_HEADING.format(heading=unknown[0]))
        twice = [k for k in named if named.count(k) > 1]
        if twice:
            # the column as the table shows it, not its file key (HF8-31)
            heading = self.titles().get(twice[0], twice[0])
            raise DocError(S.PASTE_HEADING_TWICE.format(heading=heading))
        return found

    def titles(self) -> dict[str, str]:
        """The title of each column key, Pin first."""
        return {PIN_KEY: S.PIN} | {c.key: c.title for c in self.columns}

    def paste_columns(self, row: int, keys: list[str | None], block: list[list[str]]) -> bool:
        """Paste `block` with the column key of each of its columns (`keys`; None: left out), in
        ONE undo step. With a column Pin, each row goes to the pin it names, in any order; else
        the rows go in from `row`. Two pasted columns for one column of the table are refused
        (HF6-08): the later one would win without a word."""
        clash = column_clash(keys, self.titles())
        if clash:
            return self._refuse(clash)
        rows = self.model.rows
        pins = [r[0] for r in rows]
        block = [line for line in block if any(c.strip() for c in line)]
        if not block:
            return self._refuse(S.PASTE_NO_CELLS)
        cells: dict[tuple[str, str], str] = {}
        seen: dict[str, int] = {}
        for i, line in enumerate(block):
            if PIN_KEY in keys:
                pin = line[keys.index(PIN_KEY)].strip() if keys.index(PIN_KEY) < len(line) else ""
                if pin not in pins:
                    return self._refuse(
                        S.PASTE_NO_SUCH_PIN.format(row=i + 1, pin=pin, cid=self.cid)
                    )
                if pin in seen:
                    return self._refuse(
                        S.PASTE_PIN_TWICE.format(row=i + 1, pin=pin, first=seen[pin] + 1)
                    )
                seen[pin] = i
            else:
                if not 0 <= row + i < len(rows):
                    return self._refuse(
                        S.PASTE_TOO_BIG.format(
                            rows=len(block),
                            columns=len(keys),
                            room_rows=len(rows) - row,
                            room_columns=len(keys),
                        )  # fmt: skip
                    )
                pin = pins[row + i]
            for key, text in zip(keys, line, strict=False):
                if key is not None and key != PIN_KEY:
                    cells[(pin, key)] = text.strip()
        if not cells:
            return self._refuse(S.PIN_NAME_READ_ONLY)
        ok = self._apply(S.UNDO_PIN_PASTE.format(n=len(cells), cid=self.cid), cells)
        if ok:
            done = (S.PASTED_CELLS.format(n=len(cells)), self._became_text())
            self.outcome.setText(" ".join(t for t in done if t))
        return ok

    def paste_cells(self, row: int, column: int, block: list[list[str]]) -> bool:
        """Paste `block` (rows of cells) from cell (`row`, `column`), in ONE undo step. Refused,
        with nothing changed, when the block does not fit or a value fails the check. A first
        row of headings, or a block that starts in the column Pin, is pasted by columns and pin
        names (`paste_columns`)."""
        rows = self.model.rows
        if not block or not any(any(c for c in line) for line in block):
            return self._refuse(S.PASTE_NO_CELLS)
        try:
            heading = self.heading_keys(block[0])
        except DocError as exc:
            return self._refuse(str(exc))
        if heading is not None:  # a team's table with its headings: wherever the paste starts
            return self.paste_columns(max(row, 0), heading, block[1:])
        if not 0 <= row < len(rows) or not 0 <= column < len(self.model.headers):
            return self._refuse(S.PASTE_SELECT_CELL)
        width = max(len(line) for line in block)
        if column == 0 and width <= len(self.model.headers):  # by pin name, in any order
            return self.paste_columns(row, list(self.keys()[:width]), block)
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
                cells[(pin, self.columns[column + j - 1].key)] = text
        if not cells:
            self.outcome.setText(S.NOT_CHANGED_NOTHING.format(error=S.PIN_NAME_READ_ONLY))
            return False
        ok = self._apply(S.UNDO_PIN_PASTE.format(n=len(cells), cid=self.cid), cells)
        if ok:
            done = (S.PASTED_CELLS.format(n=len(cells)), self._became_text())
            self.outcome.setText(" ".join(t for t in done if t))
        return ok


def guess_columns(
    block: list[list[str]], pins: list[str], words: Mapping[str, DirectionWord]
) -> list[str | None]:
    """The column key that Paste with columns… preselects for each pasted column (VIS4-15):
    None (leave out) unless the values say what the column is. The first column is Pin when
    each of its values is a pin name of the connector; a column whose values are all direction
    words (`naming.json` `direction_words`, at least one that is not `-`) is Direction; a column
    of `true` and `false` only is Shared. Each key once, the first column that fits. Colour
    codes, notes and names are left out: the pin table has no colour column, and a text column
    cannot be told from another by its values (a guess by position wrote colours into Function
    and notes into Direction)."""
    width = max((len(line) for line in block), default=0)
    out: list[str | None] = []
    for j in range(width):
        values = [line[j].strip() for line in block if j < len(line) and line[j].strip()]
        out.append(_guess(j, values, pins, words) if values else None)
    seen: set[str] = set()
    for j, key in enumerate(out):  # each key once: the first column keeps it
        if key is not None and key in seen:
            out[j] = None
        elif key is not None:
            seen.add(key)
    return out


def _guess(
    j: int, values: list[str], pins: list[str], words: Mapping[str, DirectionWord]
) -> str | None:
    if j == 0 and all(v in pins for v in values):
        return PIN_KEY
    if {v.casefold() for v in values} <= {"true", "false"}:
        return "shared"
    try:
        read = [read_direction(v, words) for v in values]
    except ValueError:
        return None
    if any(w is not None and w.word != NONE_WORD for w in read):
        return "direction"
    return None


def column_clash(keys: list[str | None], titles: Mapping[str, str]) -> str:
    """The refusal when two or more pasted columns go to one column of the table ("" when none
    does), naming the pasted columns and the column (HF6-08)."""
    for key in dict.fromkeys(k for k in keys if k is not None):
        columns = [str(j + 1) for j, k in enumerate(keys) if k == key]
        if len(columns) > 1:
            named = ", ".join(columns[:-1]) + S.AND + columns[-1]
            return S.PASTE_COLUMNS_TWICE.format(columns=named, column=titles.get(key, key))
    return ""


class ColumnPickDialog(Dialog):
    """Paste with columns…: the column of the pin table for each column of a pasted block
    without headings (R104 TPL-05). Each pasted column shows its first values and a choice of
    the columns (Pin, the columns of the table, or left out); a column Pin matches the rows by
    their pin names. Every choice starts at "leave out" unless the values say what the column
    is (`guess_columns`, VIS4-15: a guess by position wrote colours into Function), and a
    preview line shows what the first row becomes. While two columns go to one column of the
    table, the window says so (HF6-08); Paste is off then and while nothing would be pasted."""

    SHOWN = 3  # values of each pasted column that the choice shows

    def __init__(self, panel: PinTablePanel, block: list[list[str]], parent: QWidget | None = None):
        super().__init__(S.PASTE_COLUMNS_TITLE, parent)
        self.block = block
        self.keys = panel.keys()
        self.titles = panel.titles()
        titles = [S.PIN, *(c.title for c in panel.columns)]
        self.box.addWidget(note_label(S.PASTE_COLUMNS_TEXT))
        form = QFormLayout()
        self.choices: list[QComboBox] = []
        width = max(len(line) for line in block)
        pins = [r[0] for r in panel.model.rows]
        guessed = guess_columns(block, pins, panel.words()[0])
        for j in range(width):
            values = [line[j] for line in block if j < len(line) and line[j].strip()]
            combo = QComboBox()
            combo.addItem(S.PASTE_LEAVE_OUT, None)
            for key, title in zip(self.keys, titles, strict=True):
                combo.addItem(title, key)
            combo.setCurrentIndex(max(combo.findData(guessed[j]), 0))
            combo.setAccessibleName(S.PASTE_COLUMN_NAME.format(n=j + 1))
            combo.currentIndexChanged.connect(lambda _i: self.show_preview())
            shown = ", ".join(values[: self.SHOWN]) + (" …" if len(values) > self.SHOWN else "")
            form.addRow(S.PASTE_COLUMN_LABEL.format(n=j + 1, values=shown or "—"), combo)
            self.choices.append(combo)
        self.box.addLayout(form)
        self.preview = note_label()  # what the first row becomes
        self.box.addWidget(self.preview)
        self.clash = note_label("")  # two pasted columns on one column of the table (HF6-08)
        self.box.addWidget(self.clash)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        self.go = buttons.button(QDialogButtonBox.StandardButton.Ok)
        self.go.setText(S.PASTE_GO)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        self.box.addWidget(buttons)
        self.show_preview()

    def chosen(self) -> list[str | None]:
        """The column key of each pasted column (None: left out)."""
        return [c.currentData() for c in self.choices]

    def show_preview(self) -> None:
        """The preview line (the first non-empty row with the column each cell goes to), the
        clash line, and Paste on only when something is pasted and nothing clashes."""
        keys = self.chosen()
        first = next((line for line in self.block if any(c.strip() for c in line)), [])
        cells = [
            S.PASTE_PREVIEW_CELL.format(column=self.titles[k], value=v.strip() or "—")
            for k, v in zip(keys, first, strict=False)
            if k is not None
        ]
        pasted = any(k is not None and k != PIN_KEY for k in keys)
        self.preview.setText(
            S.PASTE_PREVIEW.format(cells="; ".join(cells)) if pasted else S.PASTE_PREVIEW_NONE
        )
        clash = column_clash(keys, self.titles)
        self.clash.setText(clash)
        self.clash.setVisible(bool(clash))
        self.go.setEnabled(pasted and not clash)


class PinTableDialog(Dialog):
    """The pin table of connector `cid` in a window of its own (the large view)."""

    def __init__(
        self,
        store: DocStore,
        cid: str,
        parent: QWidget | None = None,
        roles: Callable[[], dict[str, str]] = dict,
        words: Callable[[], Words] = built_in_words,
    ) -> None:
        super().__init__(S.PIN_TABLE_TITLE.format(cid=cid), parent)
        self.store = store
        self.cid = cid
        self.box.addWidget(note_label(S.PIN_TABLE_TEXT))
        self.panel = PinTablePanel(store, cid, self, roles=roles, words=words)
        mark_sheet(self.panel.table, S.SHEET_KEYS)  # the window is a sheet (A11Y-01)
        self.box.addWidget(self.panel, 1)
        self.paste_button = QPushButton(S.PASTE_COLUMNS)
        self.paste_button.setToolTip(S.PASTE_COLUMNS_TIP)
        self.paste_button.clicked.connect(lambda: self.paste_with_columns())
        close = QPushButton(S.CLOSE)
        close.clicked.connect(self.close)
        self.box.addLayout(_button_row(self.paste_button, close))
        self.column_dialog: ColumnPickDialog | None = None
        # the undo keys of the main window do not reach this window (UX-WIRES-08)
        stack = store.undo_stack
        undo_keys(self, stack.undo, stack.redo)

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

    def paste_with_columns(self, text: str | None = None) -> bool:
        """Paste with columns…: the block of the clipboard (or `text`). A first row of headings
        needs no pick and is pasted at once (True when the document changed); else the window
        `ColumnPickDialog` opens, and its Paste pastes with the columns picked there."""
        raw = QGuiApplication.clipboard().text() if text is None else text
        block = clipboard_cells(raw)
        if not block or not any(any(c.strip() for c in line) for line in block):
            return self.panel._refuse(S.PASTE_NO_CELLS)
        try:
            if self.panel.heading_keys(block[0]) is not None:
                return self.panel.paste_cells(0, 0, block)
        except DocError as exc:
            return self.panel._refuse(str(exc))
        if self.column_dialog is not None:
            self.column_dialog.close()
        self.column_dialog = ColumnPickDialog(self.panel, block, self)
        self.column_dialog.accepted.connect(self.apply_columns)
        self.column_dialog.present()
        return False

    def apply_columns(self) -> bool:
        """Paste the block of the open `ColumnPickDialog` with the columns picked in it."""
        dialog = self.column_dialog
        if dialog is None:
            return False
        row = max(self.table.currentIndex().row(), 0)
        return self.panel.paste_columns(row, dialog.chosen(), dialog.block)
