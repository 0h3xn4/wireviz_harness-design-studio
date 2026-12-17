# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Design > Requirements…: the known requirement IDs of the project in the Workbench (example gap
G5).

The list is `config/requirements.csv` of the config folder (`hds.reqs`): an ID and a title per
row, as the requirement tool of the team lists them. The rule `req-unknown` names an ID in a
harness or the block diagram that is not in it, and the trace matrix lists each one. The window
is a table of two columns: type in the empty last row to add a requirement, clear its ID to
remove it, Ctrl+V pastes a block of ID and title columns from a spreadsheet (a heading row
`id`, `title` at the top of the block is left out). Each change is saved at once
(`hds.reqs.write_requirements`, the file before in `.bak`): there is no Save to forget. A change
the file cannot take (an ID twice, an ID with a comma) changes nothing and the window says why.
A file that cannot be read is shown with its error and is not written."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QHeaderView, QPushButton, QWidget

from hds.gui import strings as S
from hds.gui.cell_table import CellModel, CellTable, put_block
from hds.gui.dialogs import Dialog, _button_row, note_label, widen
from hds.reqs import (
    COLUMNS,
    REQUIREMENTS_FILE,
    RequirementsError,
    load_requirements,
    write_requirements,
)

WIDTH = len(S.REQS_COLUMNS)


class RequirementsDialog(Dialog):
    """The requirements of the config folder `config_dir` as a table that saves each change."""

    changed = Signal()  # the file was written

    def __init__(self, config_dir: Path, parent: QWidget | None = None) -> None:
        super().__init__(S.REQS_TITLE, parent)
        self.config_dir = Path(config_dir)
        self.rows: list[list[str]] = []
        self.readable = True
        text = note_label(S.REQS_TEXT)
        text.setMinimumWidth(text.fontMetrics().averageCharWidth() * 70)
        self.box.addWidget(text)
        self.file_label = note_label()
        self.box.addWidget(self.file_label)
        self.table = CellTable(
            CellModel(S.REQS_COLUMNS, self, on_edit=self.edit),
            S.REQS_TABLE,
            on_paste=self.paste,
            fit_rows=12,
        )
        self.table.widest_column = 60
        self.table.widest_table = 70  # characters: as wide as the text above it
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header.setStretchLastSection(True)
        self.box.addWidget(self.table, 1)
        self.outcome = note_label()
        self.box.addWidget(self.outcome)
        close = QPushButton(S.CLOSE)
        close.clicked.connect(self.close)
        self.box.addLayout(_button_row(close))
        self.reload()
        widen(self, 110)

    @property
    def path(self) -> Path:
        return self.config_dir / REQUIREMENTS_FILE

    def reload(self) -> None:
        """Read the file again (it can have changed outside since the window was open)."""
        self.outcome.setText("")
        self.readable = True
        try:
            known = load_requirements(self.config_dir if self.config_dir.is_dir() else None)
        except RequirementsError as exc:
            self.readable = False
            self.rows = []
            self.outcome.setText(S.REQS_UNREADABLE.format(error=exc))
        else:
            self.rows = [[rid, known.title(rid)] for rid in known.ids] if known else []
        new = not self.path.is_file()
        label = S.REQS_NEW_FILE if new else S.REQS_FILE
        self.file_label.setText(label.format(file=self.path))
        self.table.setEnabled(self.readable)
        self._show()

    def _show(self) -> None:
        self.table.cells.set_rows([*self.rows, []] if self.readable else [])

    def requirements(self) -> list[tuple[str, str]]:
        """The requirements as the table shows them: (ID, title)."""
        return [(r[0], r[1]) for r in self.rows]

    def _put(self, row: int, column: int, block: list[list[str]]) -> bool:
        if not self.readable:
            return False
        result = put_block(self.rows, row, column, block, WIDTH, S.REQS_ID_FIRST)
        if isinstance(result, str):
            self.outcome.setText(S.REQS_NOT_SAVED.format(error=result))
            self._show()
            return False
        rows = result[0]
        try:
            path = write_requirements(self.config_dir, [(r[0], r[1]) for r in rows])
        except (RequirementsError, OSError) as exc:
            self.outcome.setText(S.REQS_NOT_SAVED.format(error=exc))
            self._show()
            return False
        self.rows = rows
        n = len(rows)
        saved = S.REQS_SAVED_ONE if n == 1 else S.REQS_SAVED
        self.outcome.setText(saved.format(n=n, file=path.name))
        self.file_label.setText(S.REQS_FILE.format(file=path))
        self._show()
        self.changed.emit()
        return True

    def edit(self, row: int, column: int, text: str) -> bool:
        """Set one cell (the empty last row adds a requirement; an empty ID removes one)."""
        return self._put(row, column, [[text]])

    def paste(self, row: int, column: int, block: list[list[str]]) -> bool:
        """Paste a block of cells; a heading row `id`, `title` at its top is left out."""
        if block and tuple(c.strip().casefold() for c in block[0]) in (COLUMNS[:1], COLUMNS):
            block = block[1:]
        if not any(any(c for c in line) for line in block):
            self.outcome.setText(S.REQS_NOT_SAVED.format(error=S.PASTE_NO_CELLS))
            return False
        return self._put(row, column, block)
