# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Edit… of the Config window: a structured value in a small table, not one line of JSON.

REC-08 (human factors): about 30 keys of the config files hold a list, a list of pairs or a
mapping (`colours.signal_colours`, `segregation.level_pairs_to_separate`,
`derating.bundle_factor_by_count`, `naming.signal_map`, ...). Typed as one line of JSON, a lost
quote in 400 characters was refused with no position. This window shows such a value as rows:

- a list of texts: one column;
- a list of pairs: two columns;
- a mapping of a name to a text or a number: two columns;
- a mapping of a name to a list of texts: two columns, the texts separated by commas.

Any other value (the notes with headings, the families, the devices) is edited as JSON on
several lines, and a JSON slip is named with its line and column before anything is set.

The window writes nothing itself: **Set…** gives the value, as JSON, back to the Config window,
which sets it with the planner and the checks of `config --set` and asks first, as always."""

from __future__ import annotations

import json
from typing import Any

from PySide6.QtWidgets import (
    QAbstractItemView,
    QPlainTextEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QWidget,
)

from hds.gui import strings as S
from hds.gui.dialogs import Dialog, _button_row, note_label, widen
from hds.gui.theme import mark

#: The shapes that show as a table (the rest is JSON on several lines).
TABLE_SHAPES = ("list", "pairs", "map", "map_list")


def shape_of(schema: dict[str, Any]) -> str | None:
    """How the value of a key with the JSON Schema `schema` is edited: one of `TABLE_SHAPES`,
    "json" (a structured value of another form), or None (a single value: the Value field)."""
    kind = schema.get("type")
    if kind == "array":
        items = schema.get("items") or {}
        inner = items.get("items") or {}
        if (
            items.get("type") == "array"
            and items.get("minItems") == 2
            and items.get("maxItems") == 2
            and inner.get("type") == "string"
        ):
            return "pairs"
        if items.get("type") == "string" or "enum" in items:
            return "list"
        return "json"
    if kind == "object":
        extra = schema.get("additionalProperties")
        if schema.get("properties") or not isinstance(extra, dict):
            return "json"
        if extra.get("type") in ("string", "number"):
            return "map"
        if extra.get("type") == "array" and (extra.get("items") or {}).get("type") == "string":
            return "map_list"
        return "json"
    return None


def rows_of(shape: str, value: Any) -> list[list[str]] | None:
    """The rows of the table for `value`, or None when the value does not have the shape (then
    it is edited as JSON)."""
    if value is None:
        return []
    if shape == "list" and isinstance(value, list):
        return [[str(v)] for v in value] if all(isinstance(v, str) for v in value) else None
    if shape == "pairs" and isinstance(value, list):
        ok = all(isinstance(p, list) and len(p) == 2 for p in value)
        return [[str(a), str(b)] for a, b in value] if ok else None
    if shape == "map" and isinstance(value, dict):
        ok = all(_scalar(v) for v in value.values())
        return [[str(k), _number_text(v)] for k, v in value.items()] if ok else None
    if shape == "map_list" and isinstance(value, dict):
        ok = all(isinstance(v, list) for v in value.values())
        return [[str(k), ", ".join(str(x) for x in v)] for k, v in value.items()] if ok else None
    return None


def _scalar(value: object) -> bool:
    return isinstance(value, str | int | float) and not isinstance(value, bool)


def _number_text(value: object) -> str:
    if isinstance(value, float) and value.is_integer():
        return str(int(value)) if abs(value) < 1e15 else str(value)
    return str(value)


def value_of(shape: str, rows: list[list[str]], numbers: bool = False) -> tuple[Any, str]:
    """(the value of the table rows, "") with empty rows left out, or (None, what is wrong).
    `numbers`: the second column of a mapping holds numbers."""
    cells = [(n, [c.strip() for c in row]) for n, row in enumerate(rows, 1)]
    filled = [(n, row) for n, row in cells if any(row)]
    if not filled:
        return None, S.VALUE_EDIT_EMPTY
    if shape == "list":
        return [row[0] for _n, row in filled], ""
    for n, row in filled:
        if not all(row):
            return None, S.VALUE_EDIT_HALF.format(row=n)
    if shape == "pairs":
        return [[row[0], row[1]] for _n, row in filled], ""
    out: dict[str, Any] = {}
    for n, (name, text) in filled:
        if name in out:
            return None, S.VALUE_EDIT_TWICE.format(row=n, name=name)
        if shape == "map_list":
            out[name] = [x.strip() for x in text.split(",") if x.strip()]
        elif numbers:
            try:
                number = json.loads(text)
            except ValueError:
                number = None
            if not isinstance(number, int | float) or isinstance(number, bool):
                return None, S.VALUE_EDIT_NUMBER.format(row=n, text=text)
            out[name] = number
        else:
            out[name] = text
    return out, ""


class ValueEditor(Dialog):
    """The value of the key `key` (its JSON Schema `schema`, what it takes `what`) as rows or as
    JSON on several lines. `accepted` means: the value `text()` is to be set."""

    def __init__(
        self, key: str, schema: dict[str, Any], what: str, text: str, parent: QWidget | None = None
    ) -> None:
        super().__init__(S.VALUE_EDIT_TITLE.format(key=key), parent)
        self.key = key
        shape = shape_of(schema) or "json"
        extra = schema.get("additionalProperties")
        self.numbers = isinstance(extra, dict) and extra.get("type") == "number"
        try:
            current = json.loads(text) if text.strip() else None
        except ValueError:
            current = text if schema.get("type") == "string" else None
            if current is None:
                shape = "json"  # a typed slip shows as it is, with its position
        rows = rows_of(shape, current) if shape in TABLE_SHAPES else None
        if shape in TABLE_SHAPES and rows is None:
            shape = "json"
        self.shape = shape
        self.table: QTableWidget | None = None
        self.json_box: QPlainTextEdit | None = None
        if shape in TABLE_SHAPES:
            self.add_header(S.VALUE_EDIT_TEXT.format(what=what))
            columns = S.VALUE_EDIT_COLUMNS[shape]
            self.table = QTableWidget(0, len(columns))
            self.table.setHorizontalHeaderLabels(list(columns))
            self.table.setAccessibleName(S.VALUE_EDIT_TABLE.format(key=key))
            self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
            self.table.horizontalHeader().setStretchLastSection(True)
            for row in rows or []:
                self.add_row(row)
            if not rows:
                self.add_row()
            self.box.addWidget(self.table, 1)
            add = QPushButton(S.VALUE_EDIT_ADD)
            remove = QPushButton(S.VALUE_EDIT_REMOVE)
            add.clicked.connect(lambda: self.add_row())
            remove.clicked.connect(self.remove_row)
            self.box.addLayout(_button_row(add, remove))
        else:
            self.add_header(S.VALUE_EDIT_JSON_TEXT.format(what=what))
            self.json_box = QPlainTextEdit()
            self.json_box.setAccessibleName(S.VALUE_EDIT_JSON)
            self.json_box.setTabChangesFocus(True)
            pretty = (
                json.dumps(current, indent=2, ensure_ascii=False)
                if current is not None and not isinstance(current, str)
                else text
            )
            self.json_box.setPlainText(pretty)
            self.box.addWidget(self.json_box, 1)
        self.problem = note_label()
        self.box.addWidget(self.problem)
        self.set_button = QPushButton(S.VALUE_EDIT_SET)
        mark(self.set_button, "primary")  # the one main action of the window (V645-V-02)
        cancel = QPushButton(S.CANCEL)
        self.set_button.clicked.connect(self.try_set)
        cancel.clicked.connect(self.reject)
        self.box.addLayout(_button_row(self.set_button, cancel))
        widen(self, 80)

    # ---- the table ----------------------------------------------------------------------------
    def add_row(self, cells: list[str] | None = None) -> int:
        """Add a row (with `cells`) at the end; returns its index."""
        assert self.table is not None
        n = self.table.rowCount()
        self.table.insertRow(n)
        for c in range(self.table.columnCount()):
            text = cells[c] if cells is not None and c < len(cells) else ""
            self.table.setItem(n, c, QTableWidgetItem(text))
        return n

    def remove_row(self) -> None:
        """Remove the chosen rows (the current one when none is chosen)."""
        assert self.table is not None
        chosen = sorted({i.row() for i in self.table.selectedIndexes()}, reverse=True)
        if not chosen and self.table.currentRow() >= 0:
            chosen = [self.table.currentRow()]
        for row in chosen:
            self.table.removeRow(row)

    def rows(self) -> list[list[str]]:
        assert self.table is not None
        out = []
        for r in range(self.table.rowCount()):
            cells = []
            for c in range(self.table.columnCount()):
                item = self.table.item(r, c)
                cells.append(item.text() if item is not None else "")
            out.append(cells)
        return out

    # ---- the value ----------------------------------------------------------------------------
    def value_text(self) -> tuple[str, str]:
        """(the value as JSON, "") or ("", what is wrong)."""
        if self.json_box is not None:
            text = self.json_box.toPlainText()
            try:
                value = json.loads(text)
            except json.JSONDecodeError as exc:
                return "", S.VALUE_EDIT_JSON_ERROR.format(
                    error=exc.msg, line=exc.lineno, column=exc.colno
                )
            return json.dumps(value, ensure_ascii=False), ""
        value, problem = value_of(self.shape, self.rows(), self.numbers)
        if problem:
            return "", problem
        return json.dumps(value, ensure_ascii=False), ""

    def text(self) -> str:
        return self.value_text()[0]

    def try_set(self) -> bool:
        """Accept when the value can be read (the Config window then checks and sets it); else
        say what is wrong and stay open."""
        _text, problem = self.value_text()
        self.problem.setText(problem)
        if problem:
            return False
        self.accept()
        return True
