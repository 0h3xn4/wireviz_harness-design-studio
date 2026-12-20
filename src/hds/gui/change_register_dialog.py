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
- an empty version typed in place, or *Remove change*, takes the row out; a paste never does
  (a blank version pasted over a row keeps its version, HF7-02), and it names the rows it
  wrote (HF7-15);
- *Suggest from Git…* asks for a Git tag or revision (the newest tag first) and adds a row whose
  text names what changed in the harness since then (`hds.change_register.suggest_from_git`,
  the unsaved document counts as it is); it writes only when asked, and the person reads the
  text and changes it; in a folder that is not in a Git repository it asks nothing and says so.

*What changed* takes the free width and wraps its words; the line above the table names the
WireViz revisions that the plan's Change_Register prints before these rows (read only here);
the window made small keeps three rows in sight (visual audit 5). The line under it names
the pattern of a new version and where it comes from, and a version typed in another form is
kept and said (HF7-06); *Add change* prefills the latest WireViz revision (HF7-05).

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
from collections.abc import Callable, Mapping
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHeaderView, QInputDialog, QPushButton, QWidget

from hds.adapter import HarnessView, view_of
from hds.change_register import (
    COLUMNS,
    VersionPattern,
    change_rows,
    changes_of_rows,
    next_version,
    off_pattern_note,
    suggest_from_git,
)
from hds.config import CHANGE_VERSION_DEFAULT
from hds.git_show import git_show, git_tags, git_work_tree
from hds.gui import strings as S
from hds.gui.a11y import name_controls
from hds.gui.cell_table import CellModel, CellTable, Hints
from hds.gui.commands import DocStore
from hds.gui.dialogs import Dialog, OutcomeLabel, _button_row, note_label, widen
from hds.meta import Change, MetaError
from hds.yaml_writer import HarnessDoc

WIDTH = len(COLUMNS)
VERSION, DATE, BY, TEXT, REVISION, SHEETS = range(6)
FIT = (VERSION, DATE, REVISION)  # as wide as their values
SHARED = (BY, SHEETS)  # a share of the width, their words wrap
SHARE = 14  # characters: the widest *Sheets* starts
BY_SHARE = 22  # characters: the widest *By* starts; a name fits on one line (VIS6-12)
LEAST_ROWS = 3  # the rows the window made small keeps in sight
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


#: the versions a paste line names; more are counted
MOST_LISTED = 6


def _listed(versions: list[str]) -> str:
    """`SV001, SV002` (the first `MOST_LISTED`, then `and 4 more`)."""
    shown = ", ".join(versions[:MOST_LISTED])
    more = len(versions) - MOST_LISTED
    return f"{shown} and {more} more" if more > 0 else shown


def latest_revision(data: Mapping[str, Any]) -> str:
    """The latest WireViz revision of the harness `data`: the last key of `metadata.revisions`
    in the order of the file ("" without one). *Add change* prefills it (HF7-05)."""
    metadata = data.get("metadata")
    raw = metadata.get("revisions") if isinstance(metadata, Mapping) else None
    return str(list(raw)[-1]) if isinstance(raw, Mapping) and raw else ""


def wireviz_revisions(data: Mapping[str, Any]) -> list[str]:
    """The revisions of WireViz `metadata.revisions` of the harness `data`, in the order of the
    file, each as `A (2026-12-15: First issue)` (the parts that are given): the sheet
    Change_Register of the plan prints them before the rows of the register (VIS5-12)."""
    metadata = data.get("metadata")
    raw = metadata.get("revisions") if isinstance(metadata, Mapping) else None
    if not isinstance(raw, Mapping):
        return []
    out: list[str] = []
    for key, value in raw.items():
        rec = value if isinstance(value, Mapping) else {"changelog": value}
        parts = [" ".join(str(rec[k]).split()) for k in ("date", "changelog") if rec.get(k)]
        out.append(f"{key} ({': '.join(parts)})" if parts else str(key))
    return out


class ChangeRegisterDialog(Dialog):
    """The change register of the harness of `store`; `pattern()` gives the version pattern of
    the team (`hds.change_register.version_pattern`: the pattern and the line that says where it
    comes from; a bare pattern is taken too) and `view()` the view of the open document for a
    suggestion (`hds.gui.dialogs.document_view`)."""

    def __init__(
        self,
        store: DocStore,
        pattern: Callable[[], str | VersionPattern] | None = None,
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
        # 8 characters wider than before VIS6-12: *By* takes up to 22 characters instead of 14,
        # and *What changed* keeps its room
        text.setMinimumWidth(text.fontMetrics().averageCharWidth() * 88)
        self.box.addWidget(text)
        self.harness_label = note_label()
        self.box.addWidget(self.harness_label)
        # the pattern of a new version and where it comes from (HF7-06)
        self.pattern_label = note_label()
        self.box.addWidget(self.pattern_label)
        model = CellModel(S.CHG_COLUMNS, self, on_edit=self.edit)
        model.tips = dict(enumerate(S.CHG_COLUMN_TIPS))
        self.table = CellTable(model, S.CHG_TABLE, on_paste=self.paste, fit_rows=12)
        self.table.widest_column = 50
        self.table.widest_table = 110
        self._lay_out_columns()
        self.table.selectionModel().currentChanged.connect(lambda *_a: self._update_buttons())
        self.box.addWidget(self.table, 1)
        self.outcome = OutcomeLabel()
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
        store.path_changed.connect(self._fit_columns)
        name_controls(self)
        self.refresh()
        self._fit_columns()
        widen(self, 120)

    def _lay_out_columns(self) -> None:
        """*What changed* takes the free width and wraps its words, each row as high as its
        lines; *Version*, *Date* and *Revision* are as wide as their values; *By* and *Sheets*
        get a share the person can drag (`_fit_columns`), their words wrap too. The header text
        stays whole; the in-place editor is as wide as its column (VIS5-01: *What changed* was
        100 px, the header cut, the editor 12 characters, and *Sheets* took the free width)."""
        table = self.table
        table.setWordWrap(True)
        header = table.horizontalHeader()
        header.setStretchLastSection(False)
        header.setMinimumSectionSize(header.fontMetrics().averageCharWidth() * 6)
        for column in range(WIDTH):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.Interactive)
        for column in FIT:
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(TEXT, QHeaderView.ResizeMode.Stretch)
        rows = table.verticalHeader()
        rows.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        rows.sectionResized.connect(lambda *_a: self._keep_rows_in_sight())
        self._keep_rows_in_sight()

    def _keep_rows_in_sight(self) -> None:
        """The table is never lower than its header and its first `LEAST_ROWS` rows (a row of
        wrapped text counts up to two lines), so the window made small keeps three rows in
        sight (VIS5-13: it shrank to one row and a half)."""
        table = self.table
        one = table.verticalHeader().defaultSectionSize()
        count = min(LEAST_ROWS, table.cells.rowCount())
        heights = [min(table.rowHeight(r), 2 * one) for r in range(count)]
        heights += [one] * (LEAST_ROWS - count)
        least = sum(heights) + table.horizontalHeader().sizeHint().height()
        least += 2 * table.frameWidth()
        if least != table.minimumHeight():
            table.setMinimumHeight(least)

    def _fit_columns(self) -> None:
        """*By* and *Sheets* as wide as their header and values, at most `BY_SHARE` and `SHARE`
        characters (a longer value wraps); set for each harness, so a column the person dragged
        stays."""
        header = self.table.horizontalHeader()
        char = self.table.fontMetrics().averageCharWidth()
        for column in SHARED:
            most = char * (BY_SHARE if column == BY else SHARE)
            need = max(self.table.sizeHintForColumn(column), header.sectionSizeHint(column))
            header.resizeSection(column, min(need, max(most, header.sectionSizeHint(column))))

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
        revisions = wireviz_revisions(self.store.doc.data)
        if revisions:
            line += ". " + S.CHG_REVISIONS.format(revisions="; ".join(revisions))
        self.harness_label.setText(line)
        self._used = self._version_pattern()
        self.pattern_label.setText(self._pattern_line())
        self._update_buttons()

    def _version_pattern(self) -> VersionPattern:
        got = self.pattern()
        if isinstance(got, VersionPattern):
            return got
        return VersionPattern(got, S.CHG_PATTERN.format(pattern=got))

    def _pattern_line(self) -> str:
        """The version a new row gets and the one after it, then the pattern and where it
        comes from: the line showed only the format (`SV{n:03}`), which reads as text to type
        (VIS6-12)."""
        changes = self.changes
        first = next_version(changes, self._used.pattern)
        then = next_version([*changes, Change(first)], self._used.pattern)
        return S.CHG_NEXT_VERSION.format(version=first, then=then) + " " + self._used.note

    def _pattern(self) -> str:
        """The version pattern in use (read at the last refresh: the window follows the
        document, and a change of its kind refreshes it)."""
        return self._used.pattern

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
            new[VERSION] = next_version(self.changes, self._pattern())
            new[column] = text
            done = self._apply([*rows, new], S.CHG_UNDO_ADD.format(version=new[VERSION]))
            if done:
                added = S.CHG_ADDED.format(version=new[VERSION])
                self.outcome.setText(self._with_note(added, [new[VERSION]]))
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
            typed = [text] if column == VERSION else []
            self.outcome.setText(self._with_note("", typed))
        return done

    def _with_note(self, line: str, versions: list[str]) -> str:
        """`line` and a note for each of `versions` that does not follow the pattern in use:
        it is kept as typed, and the person sees it (HF7-06: `SV-3` beside `SV003`)."""
        notes = [n for v in versions if (n := off_pattern_note(v, self._pattern()))]
        return " ".join(x for x in [line, *notes] if x)

    def paste(self, row: int, column: int, block: list[list[str]]) -> bool:
        """Paste a block of cells from a spreadsheet at (`row`, `column`); a row added at the end
        without a version gets the next one. A paste never removes a row: a blank version pasted
        over a row keeps the version it had (HF7-02, D2; a typed clear removes it). No date and no
        name are filled in: the rows of an old register keep what they say. A paste that worked
        names the rows it wrote (HF7-15)."""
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
        typed: list[str] = []
        for i, line in enumerate(block):
            r = row + i
            if r == len(rows):
                rows.append([""] * WIDTH)
                added.append(r)
            for j, text in enumerate(line):
                c = column + j
                if c == VERSION and not text.strip() and rows[r][VERSION]:
                    continue  # never a removal: the row keeps its version
                rows[r][c] = text.strip()
                if c == VERSION:
                    typed.append(rows[r][c])
        for r in added:  # the next version after the rows above it, never one that is taken
            if not rows[r][VERSION]:
                above = [Change(x[VERSION]) for x in rows[:r] if x[VERSION]]
                everywhere = {x[VERSION] for x in rows if x[VERSION]}
                version = next_version(above, self._pattern())
                while version in everywhere:
                    above.append(Change(version))
                    version = next_version(above, self._pattern())
                rows[r][VERSION] = version
        if not self._apply(rows, S.CHG_UNDO_PASTE):
            return False
        pasted = [rows[r][VERSION] for r in range(row, row + len(block))]
        text = S.CHG_PASTED_ONE if len(pasted) == 1 else S.CHG_PASTED
        self.outcome.setText(
            self._with_note(text.format(n=len(pasted), versions=_listed(pasted)), typed)
        )
        return True

    # ---- the buttons ------------------------------------------------------------------------
    def add_change(self, text: str = "") -> str | None:
        """Add a row with the next version, today's date, the name of the row before and `text`,
        in one undo step; the edit of its text starts. The version, or None (refused)."""
        rows = self.rows()
        version = next_version(self.changes, self._pattern())
        new = [""] * WIDTH
        new[VERSION] = version
        new[DATE] = self.today().isoformat()
        new[BY] = rows[-1][BY] if rows else ""
        new[TEXT] = text
        new[REVISION] = latest_revision(self.store.doc.data)  # HF7-05: offered, can be changed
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
        if not git_work_tree(path.parent):  # not the raw "fatal: not a git repository" (VIS5-11)
            self.outcome.setText(S.CHG_NOT_IN_GIT)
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
        if shutil.which("git") is not None and not git_work_tree(path.parent):
            self.outcome.setText(S.CHG_NOT_IN_GIT)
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
