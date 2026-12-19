# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Design > Change register…: the changes of the open harness for the cable maker (roadmap R110).

The register is the sidecar list `changes` (`hds.meta.Change`, `hds.change_register`): one row
per version (`SV001`, `SV002` …, the pattern of `plan.json` `change_version`) with its date, who
made it, what changed, the WireViz revision it belongs to and the sheets it touches. The window
is a table of these columns:

- *Add change* adds a row with the next version, today's date and the name of the row before
  it, and starts the edit of its text: the person sees each value and changes it in place;
- a cell is typed in place; the empty last row adds a row (with the next version when none is
  typed); Ctrl+V pastes a block of cells from a spreadsheet (an old register) and fills in no
  date or name, so an old change never gets today's date;
- an empty version, or *Remove change*, takes the row out;
- *Suggest from Git…* asks for a Git tag or revision (the newest tag first) and adds a row whose
  text names what changed in the harness since then (`hds.change_register.suggest_from_git`,
  the unsaved document counts as it is); it writes only when asked, and the person reads the
  text and changes it.

Each change is one step of the harness undo (Ctrl+Z in the window too) and is kept with File >
Save, as every other edit of the harness. A value the sidecar refuses (a version twice, a day not
in the form 2026-12-31) changes nothing and the window says why. The window follows the
document: Undo, Redo and another open harness show at once.

Human factors: task: tell the cable maker what changed since the last delivery; likely error
without it: the change is typed by hand into the exported spreadsheet and the next export writes
a plan without it; consequence: the bench builds the old version or does not know what to rework.
Here the change belongs to the harness, and the plan and the PDF print it each time."""

from __future__ import annotations

import datetime
import re
import shutil
from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHeaderView, QInputDialog, QPushButton, QWidget

from hds.adapter import HarnessView, view_of
from hds.change_register import (
    COLUMNS,
    change_rows,
    changes_of_rows,
    next_version,
    suggest_from_git,
)
from hds.config import CHANGE_VERSION_DEFAULT
from hds.git_show import git_show, git_tags
from hds.gui import strings as S
from hds.gui.a11y import name_controls
from hds.gui.cell_table import CellModel, CellTable, Hints
from hds.gui.commands import DocStore
from hds.gui.dialogs import Dialog, _button_row, note_label, widen
from hds.meta import Change, MetaError
from hds.yaml_writer import HarnessDoc

WIDTH = len(COLUMNS)
VERSION, DATE, BY, TEXT = 0, 1, 2, 3
#: the columns that show `to fill in` when empty: the plan asks for them
ASKED = (DATE, BY, TEXT)
_PATH = re.compile(r"changes\[(\d+)\]\.(\w+)")


def readable(error: str) -> str:
    """A sidecar error in the words of the window: `changes[2].date: ...` reads `Row 3, Date:
    ...`."""

    def name(m: re.Match[str]) -> str:
        field = m.group(2)
        column = S.CHG_COLUMNS[COLUMNS.index(field)] if field in COLUMNS else field
        return f"Row {int(m.group(1)) + 1}, {column}"

    text = _PATH.sub(name, error)
    return re.sub(r"changes\[(\d+)\]", lambda m: f"Row {int(m.group(1)) + 1}", text)


class ChangeRegisterDialog(Dialog):
    """The change register of the harness of `store`; `pattern()` gives the version pattern of
    the team (`hds.config.change_version`) and `view()` the view of the open document for a
    suggestion (`hds.gui.dialogs.document_view`)."""

    def __init__(
        self,
        store: DocStore,
        pattern: Callable[[], str] | None = None,
        view: Callable[[], HarnessView] | None = None,
        parent: QWidget | None = None,
        today: Callable[[], datetime.date] = datetime.date.today,
    ) -> None:
        super().__init__(S.CHG_TITLE, parent)
        self.store = store
        self.pattern = pattern or (lambda: CHANGE_VERSION_DEFAULT)
        self.view = view
        self.today = today
        text = note_label(S.CHG_TEXT)
        text.setMinimumWidth(text.fontMetrics().averageCharWidth() * 80)
        self.box.addWidget(text)
        self.harness_label = note_label()
        self.box.addWidget(self.harness_label)
        model = CellModel(S.CHG_COLUMNS, self, on_edit=self.edit)
        model.tips = dict(enumerate(S.CHG_COLUMN_TIPS))
        self.table = CellTable(model, S.CHG_TABLE, on_paste=self.paste, fit_rows=12)
        self.table.widest_column = 50
        self.table.widest_table = 110
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header.setStretchLastSection(True)
        self.table.selectionModel().currentChanged.connect(lambda *_a: self._update_buttons())
        self.box.addWidget(self.table, 1)
        self.outcome = note_label()
        self.box.addWidget(self.outcome)
        self.add_button = QPushButton(S.CHG_ADD)
        self.add_button.setToolTip(S.CHG_ADD_TIP)
        self.add_button.clicked.connect(lambda: self.add_change())
        self.suggest_button = QPushButton(S.CHG_SUGGEST)
        self.suggest_button.setToolTip(S.CHG_SUGGEST_TIP)
        self.suggest_button.clicked.connect(lambda: self.suggest())
        self.remove_button = QPushButton(S.CHG_REMOVE)
        self.remove_button.setToolTip(S.CHG_REMOVE_TIP)
        self.remove_button.clicked.connect(lambda: self.remove_change())
        close = QPushButton(S.CLOSE)
        close.clicked.connect(self.close)
        self.box.addLayout(
            _button_row(self.add_button, self.suggest_button, self.remove_button, close)
        )
        # Ctrl+Z and Ctrl+Shift+Z: the main window gives this window the keys of the harness undo
        # (`hds.gui.window_base.HARNESS_WINDOWS`)
        store.changed.connect(self.refresh)
        store.path_changed.connect(self.refresh)
        name_controls(self)
        self.refresh()
        widen(self, 120)

    # ---- the table --------------------------------------------------------------------------
    @property
    def changes(self) -> list[Change]:
        return list(self.store.doc.meta.changes)

    def rows(self) -> list[list[str]]:
        """The rows of the register as the table shows them (without the empty last row)."""
        return change_rows(self.changes)

    def refresh(self) -> None:
        """Show the register of the document (after an edit, Undo, Redo or another harness)."""
        rows = self.rows()
        hints: Hints = {
            (r, c): (S.CHG_TO_FILL, S.CHG_TO_FILL_TIP)
            for r, row in enumerate(rows)
            for c in ASKED
            if not row[c]
        }
        self.table.cells.set_rows([*rows, []], hints)
        path = self.store.path
        name = path.stem if path is not None else S.UNTITLED
        changes = self.changes
        if not changes:
            line = S.CHG_HARNESS_NONE.format(name=name)
        elif len(changes) == 1:
            line = S.CHG_HARNESS_ONE.format(name=name)
        else:
            line = S.CHG_HARNESS.format(name=name, n=len(changes), latest=changes[-1].version)
        self.harness_label.setText(line)
        self._update_buttons()

    def _update_buttons(self) -> None:
        index = self.table.currentIndex()
        self.remove_button.setEnabled(index.isValid() and index.row() < len(self.changes))

    def _apply(self, rows: list[list[str]], what: str) -> bool:
        """Write the register of `rows` into the sidecar in one undo step `what`; False (the
        window says why) when the sidecar refuses it."""
        try:
            changes = changes_of_rows(rows)
        except MetaError as exc:
            self.outcome.setText(S.CHG_NOT_CHANGED.format(error=readable(str(exc))))
            self.refresh()
            return False

        def edit(doc: HarnessDoc) -> bool:
            doc.meta.changes = changes
            return True

        done = self.store.apply(what, edit) is not None
        if not done:
            self.refresh()
        return done

    def edit(self, row: int, column: int, text: str) -> bool:
        """Set one cell: the empty last row adds a row (the next version when none is typed),
        an empty version removes its row."""
        rows = self.rows()
        if not 0 <= row <= len(rows) or not 0 <= column < WIDTH:
            return False
        if row == len(rows):
            if not text:
                return False
            new = [""] * WIDTH
            new[VERSION] = next_version(self.changes, self.pattern())
            new[column] = text
            done = self._apply([*rows, new], S.CHG_UNDO_ADD.format(version=new[VERSION]))
            if done:
                self.outcome.setText(S.CHG_ADDED.format(version=new[VERSION]))
            return done
        version = rows[row][VERSION]
        if column == VERSION and not text:
            del rows[row]
            done = self._apply(rows, S.CHG_UNDO_REMOVE.format(version=version))
            if done:
                self.outcome.setText(S.CHG_REMOVED.format(version=version))
            return done
        rows[row][column] = text
        what = S.CHG_UNDO_SET.format(version=version, column=S.CHG_COLUMNS[column].lower())
        done = self._apply(rows, what)
        if done:
            self.outcome.setText("")
        return done

    def paste(self, row: int, column: int, block: list[list[str]]) -> bool:
        """Paste a block of cells from a spreadsheet at (`row`, `column`); a row added at the end
        without a version gets the next one. No date and no name are filled in: the rows of an
        old register keep what they say."""
        rows = self.rows()
        widest = max((len(line) for line in block), default=0)
        if not 0 <= row <= len(rows) or not 0 <= column < WIDTH:
            self.outcome.setText(S.CHG_NOT_CHANGED.format(error=S.PASTE_SELECT_CELL))
            return False
        if column + widest > WIDTH:
            error = S.PASTE_TOO_WIDE.format(columns=widest, room=WIDTH - column)
            self.outcome.setText(S.CHG_NOT_CHANGED.format(error=error))
            return False
        if not any(any(c.strip() for c in line) for line in block):
            self.outcome.setText(S.CHG_NOT_CHANGED.format(error=S.PASTE_NO_CELLS))
            return False
        added: list[int] = []
        for i, line in enumerate(block):
            r = row + i
            if r == len(rows):
                rows.append([""] * WIDTH)
                added.append(r)
            for j, text in enumerate(line):
                rows[r][column + j] = text.strip()
        for r in added:  # the next version after the rows above it, never one that is taken
            if not rows[r][VERSION]:
                above = [Change(x[VERSION]) for x in rows[:r] if x[VERSION]]
                everywhere = {x[VERSION] for x in rows if x[VERSION]}
                version = next_version(above, self.pattern())
                while version in everywhere:
                    above.append(Change(version))
                    version = next_version(above, self.pattern())
                rows[r][VERSION] = version
        rows = [r for r in rows if r[VERSION]]
        return self._apply(rows, S.CHG_UNDO_PASTE)

    # ---- the buttons ------------------------------------------------------------------------
    def add_change(self, text: str = "") -> str | None:
        """Add a row with the next version, today's date, the name of the row before and `text`,
        in one undo step; the edit of its text starts. The version, or None (refused)."""
        rows = self.rows()
        version = next_version(self.changes, self.pattern())
        new = [""] * WIDTH
        new[VERSION] = version
        new[DATE] = self.today().isoformat()
        new[BY] = rows[-1][BY] if rows else ""
        new[TEXT] = text
        if not self._apply([*rows, new], S.CHG_UNDO_ADD.format(version=version)):
            return None
        self.outcome.setText(S.CHG_ADDED.format(version=version))
        index = self.table.cells.index(len(rows), TEXT)
        self.table.setCurrentIndex(index)
        if not text and self.isVisible():
            self.table.edit(index)
        return version

    def remove_change(self) -> str | None:
        """Take the selected row out (one undo step). The version removed, or None."""
        index = self.table.currentIndex()
        rows = self.rows()
        if not index.isValid() or index.row() >= len(rows):
            self.outcome.setText(S.CHG_NO_SELECTION)
            return None
        version = rows[index.row()][VERSION]
        del rows[index.row()]
        if not self._apply(rows, S.CHG_UNDO_REMOVE.format(version=version)):
            return None
        self.outcome.setText(S.CHG_REMOVED.format(version=version))
        return version

    def ask_revision(self) -> str | None:
        """The Git tag or revision to compare with: the tags of the repository that hold the
        harness, the newest first (HEAD when there is none); any revision can be typed. None:
        cancelled, or no file, no Git (the window says why)."""
        path = self.store.path
        if path is None:
            self.outcome.setText(S.CHG_NEEDS_SAVED)
            return None
        if shutil.which("git") is None:
            self.outcome.setText(S.CHG_NO_GIT)
            return None
        tags = [t for t in git_tags(path.parent) if self._has_file(t)]
        label = S.CHG_ASK_LABEL if tags else S.CHG_ASK_LABEL_NO_TAGS
        got, ok = QInputDialog.getItem(self, S.CHG_ASK_TITLE, label, tags or ["HEAD"], 0, True)
        if not ok or not got.strip():
            return None
        return got.strip()

    def _has_file(self, rev: str) -> bool:
        path = self.store.path
        if path is None:
            return False
        try:
            return git_show(rev, f"./{path.name}", path.parent) is not None
        except OSError:
            return False

    def suggest(self, rev: str | None = None) -> str | None:
        """Suggest from Git…: a new row (`add_change`) whose text names what changed in the
        harness since the Git revision `rev` (None: ask for it). The version added, or None
        (cancelled, nothing changed, or the revision cannot be read: the window says why)."""
        path = self.store.path
        if rev is None:
            rev = self.ask_revision()
            if rev is None:
                return None
        if path is None:
            self.outcome.setText(S.CHG_NEEDS_SAVED)
            return None
        try:
            now = self._view()
            text = suggest_from_git(path, rev, now)
        except (OSError, ValueError) as exc:
            self.outcome.setText(S.CHG_GIT_FAILED.format(rev=rev, error=exc))
            return None
        if not text:
            self.outcome.setText(S.CHG_NO_DIFFERENCE.format(rev=rev))
            return None
        version = self.add_change(text)
        if version is not None:
            self.outcome.setText(S.CHG_SUGGESTED.format(version=version, rev=rev))
            self.table.setFocus(Qt.FocusReason.OtherFocusReason)
        return version

    def _view(self) -> HarnessView:
        if self.view is not None:
            return self.view()
        doc = self.store.doc
        return view_of(doc.wireviz_data(), doc.meta, path=self.store.path)
