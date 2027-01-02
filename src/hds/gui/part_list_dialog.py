# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Parts list… of the Config window: add, change and remove one part of `parts.json` (REC-06).

Before, a part record could only come from a list made in another program (Import parts…): a
person who starts a blank project without a spreadsheet of the right headings could not add the
one connector the project needs, and a correction (a rating, the mark unverified after checking
the data sheet) was an edit of that file and a new import, or a hand edit of `parts.json` past
the checks.

The window lists the parts of `parts.json` of the config folder. Choosing a row fills the form
below it; **New part** empties it. **Save part…** writes the part of the form (a new one, or the
one of its ID) and **Remove part…** removes it, each after a question that names the file and the
change (`hds.drc.parts.plan_part`: the checks of the loader, all or nothing). The form holds the
fields that the tools read (`FIELDS`, the ratings of `RATING_KEYS`, the masses, the plan number,
the marks unverified and generic) and the source of the values (`_sources.<part ID>`, REC-05);
any other key of a stored record is kept. Nothing is filled in: an empty field is left out.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QFormLayout,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QWidget,
)

from hds.config import PLAN_NO_KEY, RATING_KEYS, ConfigError
from hds.drc.parts import FIELDS, PART_MARKS, PartEdit, part_source, plan_part
from hds.gui import strings as S
from hds.gui.a11y import field_help, name_controls, refill_rows
from hds.gui.dialogs import Dialog, MessageBox, _button_row, note_label, widen
from hds.gui.theme import mark

#: The columns of the list: part ID and the fields that tell parts apart.
LIST_FIELDS = ("category", "part_number", "manufacturer", "description", "approval")


def read_parts(folder: Path | None) -> tuple[dict[str, dict[str, Any]], str]:
    """The parts of `parts.json` in `folder` and "" , or ({}, why it cannot be read)."""
    if folder is None:
        return {}, ""
    path = folder / "parts.json"
    if not path.is_file():
        return {}, ""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return {}, S.PARTLIST_UNREADABLE.format(error=exc)
    parts = data.get("parts") if isinstance(data, dict) else None
    if not isinstance(parts, dict):
        return {}, ""
    return {str(k): dict(v) for k, v in parts.items() if isinstance(v, dict)}, ""


def _number(text: str, key: str, whole: bool = False) -> float | int | None:
    """The number typed for `key` (None for an empty field); raises ValueError with the words
    for the person."""
    text = text.strip().replace(",", ".")
    if not text:
        return None
    try:
        value = float(text)
    except ValueError:
        raise ValueError(S.PARTLIST_NOT_NUMBER.format(field=key, text=text)) from None
    if whole:
        if not value.is_integer() or value < 1:
            raise ValueError(S.PARTLIST_NOT_WHOLE.format(field=key, text=text))
        return int(value)
    if value < 0:
        raise ValueError(S.PARTLIST_NOT_NUMBER.format(field=key, text=text))
    return value


def _number_text(value: object) -> str:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return ""
    return str(int(value)) if float(value).is_integer() else str(value)


class PartListDialog(Dialog):
    """The parts of `parts.json` of the config folder `folder()` and the form of one part.
    `config_folder(create)` gives the config folder to write into (None: the person cancelled;
    with `create`, the Config window asks before it makes a folder). `written` has the config
    folder after each write."""

    written = Signal(object, str)  # the config folder, what was done

    def __init__(
        self,
        folder: Callable[[], Path | None],
        config_folder: Callable[[bool], Path | None],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(S.PARTLIST_TITLE, parent)
        self.folder = folder
        self.config_folder = config_folder
        self.parts: dict[str, dict[str, Any]] = {}
        self.add_header(S.PARTLIST_TEXT, S.PARTLIST_HOW)
        self.file_label = note_label()
        self.box.addWidget(self.file_label)
        self.table = QTableWidget(0, 1 + len(LIST_FIELDS))
        self.table.setHorizontalHeaderLabels(list(S.PARTLIST_COLUMNS))
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setAccessibleName(S.PARTLIST_TABLE)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.currentCellChanged.connect(lambda row, *_a: self.show_part(row))
        self.box.addWidget(self.table, 2)

        form_box = QWidget()
        form = QFormLayout(form_box)
        self.pid = QLineEdit()
        self.pid.setPlaceholderText(S.PARTLIST_ID_PLACEHOLDER)
        form.addRow(S.PARTLIST_ID, self.pid)
        self.texts: dict[str, QLineEdit | QComboBox] = {}
        for key in FIELDS:
            widget: QLineEdit | QComboBox
            if key in ("category", "approval"):  # the values the file has, or typed
                widget = QComboBox()
                widget.setEditable(True)
            else:
                widget = QLineEdit()
            self.texts[key] = widget
            form.addRow(S.PARTLIST_FIELDS.get(key, key), widget)
        field_help(self.texts["approval"], S.PARTLIST_APPROVAL_HELP)
        self.ratings: dict[str, QLineEdit] = {}
        for key in RATING_KEYS:
            edit = QLineEdit()
            words, unit = S.PART_RATING_WORDS.get(key, (key, ""))
            label = f"{words} ({unit})" if unit else words
            form.addRow(S.PARTLIST_RATING.format(rating=label), edit)
            field_help(edit, S.PARTLIST_RATING_HELP.format(key=key))
            self.ratings[key] = edit
        self.numbers: dict[str, QLineEdit] = {}
        for key in ("mass_g", "mass_g_per_m", PLAN_NO_KEY):
            edit = QLineEdit()
            form.addRow(S.PARTLIST_FIELDS[key], edit)
            self.numbers[key] = edit
        self.marks: dict[str, QCheckBox] = {}
        for key in PART_MARKS:
            box = QCheckBox(S.PARTLIST_FIELDS[key])
            box.setTristate(False)
            form.addRow("", box)
            self.marks[key] = box
        self.source = QLineEdit()
        self.source.setPlaceholderText(S.SOURCE_PLACEHOLDER)
        form.addRow(S.SOURCE, self.source)
        scroll = QScrollArea()
        scroll.setWidget(form_box)
        scroll.setWidgetResizable(True)
        self.box.addWidget(scroll, 3)

        self.outcome = note_label()
        self.box.addWidget(self.outcome)
        self.new_button = QPushButton(S.PARTLIST_NEW)
        self.save_button = QPushButton(S.PARTLIST_SAVE)
        mark(self.save_button, "primary")  # the one main action of the window (V645-V-02)
        self.remove_button = QPushButton(S.PARTLIST_REMOVE)
        close = QPushButton(S.CLOSE)
        self.new_button.clicked.connect(self.new_part)
        self.save_button.clicked.connect(lambda: self.save_part())
        self.remove_button.clicked.connect(lambda: self.remove_part())
        close.clicked.connect(self.close)
        self.box.addLayout(
            _button_row(self.new_button, self.save_button, self.remove_button, close)
        )
        name_controls(self)
        widen(self, 110)
        self.reload()

    # ---- the list -----------------------------------------------------------------------------
    def reload(self) -> None:
        """Read `parts.json` of the config folder again; the chosen part stays chosen."""
        keep = self.pid.text().strip()
        folder = self.folder()
        self.parts, problem = read_parts(folder)
        where = folder / "parts.json" if folder is not None else None
        line = S.PARTLIST_FILE.format(file=where, n=len(self.parts)) if where else ""
        self.file_label.setText(problem or line or S.CHOOSE_A_FOLDER)
        refill_rows(self.table, len(self.parts))
        self.table.blockSignals(True)
        for row, (pid, rec) in enumerate(sorted(self.parts.items())):
            for col, text in enumerate((pid, *(str(rec.get(k) or "") for k in LIST_FIELDS))):
                item = QTableWidgetItem(text)
                item.setToolTip(text)
                self.table.setItem(row, col, item)
        self.table.blockSignals(False)
        self.table.resizeColumnsToContents()
        for key in ("category", "approval"):
            combo = self.texts[key]
            assert isinstance(combo, QComboBox)
            text = combo.currentText()
            combo.clear()
            values = sorted({str(r.get(key)) for r in self.parts.values() if r.get(key)})
            combo.addItems(values)
            combo.setCurrentText(text)
        if keep in self.parts:
            self.choose(keep)

    def choose(self, pid: str) -> bool:
        """Choose the row of part `pid` (its form shows)."""
        for row in range(self.table.rowCount()):
            item = self.table.item(row, 0)
            if item is not None and item.text() == pid:
                self.table.setCurrentCell(row, 0)
                self.show_part(row)
                return True
        return False

    def show_part(self, row: int) -> None:
        item = self.table.item(row, 0) if row >= 0 else None
        if item is None:
            return
        pid = item.text()
        self.fill(pid, self.parts.get(pid) or {})

    # ---- the form -----------------------------------------------------------------------------
    def fill(self, pid: str, rec: dict[str, Any]) -> None:
        """Show part `pid` with the record `rec` in the form."""
        self.pid.setText(pid)
        for key, widget in self.texts.items():
            text = str(rec.get(key) or "")
            if isinstance(widget, QComboBox):
                widget.setCurrentText(text)
            else:
                widget.setText(text)
        found = rec.get("ratings")
        ratings: dict[str, Any] = found if isinstance(found, dict) else {}
        for key, edit in self.ratings.items():
            edit.setText(_number_text(ratings.get(key)))
        for key, edit in self.numbers.items():
            edit.setText(_number_text(rec.get(key)))
        for key, box in self.marks.items():
            box.setChecked(rec.get(key) is True)
        self.source.setText(part_source(self.folder(), pid) if pid else "")
        self.outcome.setText("")

    def new_part(self) -> None:
        """An empty form for a new part."""
        self.table.clearSelection()
        self.fill("", {})
        self.pid.setFocus()

    def record(self) -> dict[str, Any]:
        """The record of the form: each field typed, None for each field left empty (it is
        removed from a stored record). Raises ValueError for a number that is not one."""
        rec: dict[str, Any] = {}
        for key, widget in self.texts.items():
            text = widget.currentText() if isinstance(widget, QComboBox) else widget.text()
            rec[key] = text.strip() or None
        rec["ratings"] = {k: _number(e.text(), k) for k, e in self.ratings.items()}
        for key, edit in self.numbers.items():
            rec[key] = _number(edit.text(), key, whole=key == PLAN_NO_KEY)
        old = self.parts.get(self.pid.text().strip()) or {}
        for key, box in self.marks.items():
            # a mark is written when it is ticked, or when the stored record has it
            rec[key] = True if box.isChecked() else (False if key in old else None)
        return rec

    # ---- writing ------------------------------------------------------------------------------
    def confirm(self, title: str, text: str, go: str) -> bool:
        """Ask one question; True when the person chooses `go` (Cancel is the default)."""
        box = MessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle(title)
        box.setText(text)
        yes = box.addButton(go, QMessageBox.ButtonRole.AcceptRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(QMessageBox.StandardButton.Cancel)
        name_controls(box)
        box.exec()
        return box.clickedButton() is yes

    def _plan(self, remove: bool) -> tuple[Path, PartEdit] | None:
        pid = self.pid.text().strip()
        if not pid:
            self.outcome.setText(S.PARTLIST_NO_ID)
            return None
        try:
            record = None if remove else self.record()
        except ValueError as exc:
            self.outcome.setText(str(exc))
            return None
        folder = self.config_folder(not remove)
        if folder is None:
            return None
        source = None if remove else self.source.text().strip()
        try:
            return folder, plan_part(folder, pid, record, source)
        except (OSError, ConfigError) as exc:
            self.outcome.setText(S.NOT_CHANGED.format(error=exc))
            return None

    def save_part(self) -> Path | None:
        """Write the part of the form after the question (a new part, or the part of its ID)."""
        return self._write(remove=False)

    def remove_part(self) -> Path | None:
        """Remove the part of the form after the question."""
        return self._write(remove=True)

    def _write(self, remove: bool) -> Path | None:
        planned = self._plan(remove)
        if planned is None:
            return None
        folder, edit = planned
        if not edit.changed:
            self.outcome.setText(S.PARTLIST_NO_CHANGE.format(pid=edit.pid))
            return None
        done = "; ".join(edit.lines)
        text = S.PARTLIST_CONFIRM.format(changes=done[:1].upper() + done[1:], file=edit.path)
        if remove:
            text += "\n\n" + S.PARTLIST_REMOVE_NOTE
        if not self.confirm(S.PARTLIST_CONFIRM_TITLE, text, S.WRITE):
            self.outcome.setText(S.NOTHING_WRITTEN)
            return None
        try:
            path = edit.write()
        except OSError as exc:
            self.outcome.setText(S.NOT_CHANGED.format(error=exc))
            return None
        outcome = S.PARTLIST_DONE.format(changes=done, file=path)
        if edit.placeholder:
            outcome += " " + S.PARTLIST_PLACEHOLDER
        self.reload()
        if remove:
            self.new_part()
        self.outcome.setText(outcome)
        self.written.emit(folder, outcome)
        return path
