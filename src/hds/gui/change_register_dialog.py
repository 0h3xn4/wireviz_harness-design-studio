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
  wrote (HF7-15); a block that would replace filled cells asks first and adds the pasted rows
  at the end by default, and a replace names the rows pasted over (HF8-11);
- *Suggest from Git…* asks for a Git tag or revision (the newest tag first) and adds a row whose
  text names what changed in the harness since then (`hds.change_register.suggest_from_git`,
  the unsaved document counts as it is); it writes only when asked, and the person reads the
  text and changes it; in a folder that is not in a Git repository it asks nothing and says so;
  a text that names the same changes as the latest row asks before a second row (HF8-27).

*What changed* takes the free width and wraps its words; the line above the table names the
WireViz revisions that the plan's Change_Register prints before these rows (read only here);
the window made small keeps three rows in sight (visual audit 5). The line under it names
the pattern of a new version and where it comes from, and a version typed in another form is
kept and said (HF7-06), as a version that does not move forward (HF8-02); *Add change*
prefills the latest WireViz revision (HF7-05). The window opens no higher than the screen
(`hds.gui.dialogs.widen`, HF8-13).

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

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QResizeEvent
from PySide6.QtWidgets import (
    QHeaderView,
    QInputDialog,
    QLayoutItem,
    QMessageBox,
    QPushButton,
    QWidget,
)

from hds.adapter import HarnessView, view_of
from hds.change_register import (
    COLUMNS,
    VersionPattern,
    change_rows,
    changes_of_rows,
    next_version,
    off_pattern_note,
    suggest_from_git,
    version_order_note,
)
from hds.config import CHANGE_VERSION_DEFAULT
from hds.git_show import git_show, git_tags, git_work_tree
from hds.gui import strings as S
from hds.gui.a11y import name_controls
from hds.gui.cell_table import CellModel, CellTable, Hints
from hds.gui.commands import DocStore
from hds.gui.dialogs import (
    Dialog,
    MessageBox,
    OutcomeLabel,
    _button_row,
    note_label,
    widen,
)
from hds.gui.preferences import your_name
from hds.gui.theme import mark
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


def _words(items: list[str]) -> str:
    """`date, by and what changed`."""
    if len(items) < 2:
        return "".join(items)
    return f"{', '.join(items[:-1])} {S.CHG_AND} {items[-1]}"


def _heads(columns: list[str]) -> str:
    """The column heads in quotes, `"Date", "By" and "What changed"`: lower-cased in the
    sentence they read as words ("replace the what changed of SV001", VIS7-14)."""
    return _words([f'"{c}"' for c in columns])


_SINCE = re.compile(r"^Since .+?: ")


def named_changes(text: str) -> str:
    """The changes that a text of *Suggest from Git…* names, without its `Since <rev>: `: the
    same changes read alike since any revision (HF8-27)."""
    return _SINCE.sub("", text.strip(), count=1)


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
        # the one header (VIS10-04): the title with the harness, one sentence, the rest behind
        # How this works (F1)
        head = self.add_header(S.CHG_TEXT, S.CHG_MORE)
        # 8 characters wider than before VIS6-12: *By* takes up to 22 characters instead of 14,
        # and *What changed* keeps its room
        head.setMinimumWidth(head.line.fontMetrics().averageCharWidth() * 88)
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
        mark(self.add_button, "primary")  # the one main action of the window (VIS10-05)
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

    def _fit_minimum(self) -> None:
        """The smallest height of the window for its width counts the wrapped lines of the
        harness and the pattern as wrapped: Qt counts one line each, so made small the table
        lost its third row on Windows (VIS10-04, as the Settings window does: VIS4-20)."""
        box = self.box
        margins = box.contentsMargins()
        width = self.width() - margins.left() - margins.right()
        items: list[QLayoutItem] = []
        for i in range(box.count()):
            item = box.itemAt(i)
            if item is not None and not item.isEmpty():
                items.append(item)
        # each line as the layout gives it: at least its minimum, a wrapped one as high as its
        # lines (`totalMinimumHeightForWidth` counts the header 3 px lower than it is laid out)
        need = sum(
            max(item.minimumSize().height(), item.heightForWidth(width))
            if item.hasHeightForWidth()
            else item.minimumSize().height()
            for item in items
        )
        need += max(0, box.spacing()) * max(0, len(items) - 1) + margins.top() + margins.bottom()
        need = max(need, box.totalMinimumHeightForWidth(self.width()))
        if need != self.minimumHeight():
            self.setMinimumHeight(need)

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802 (Qt name)
        super().resizeEvent(event)
        if event.size().width() != event.oldSize().width():  # the texts wrap anew
            self._fit_minimum()

    def event(self, event: QEvent) -> bool:
        done = super().event(event)
        if event.type() == QEvent.Type.LayoutRequest:  # a text changed: it may wrap anew
            self._fit_minimum()
        return done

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
        if self.header is not None:
            self.header.set_title(S.CHG_HEAD.format(name=name), follow=False)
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
            new[BY] = your_name()  # "" without one: the cell stays empty, as before
            new[column] = text
            done = self._apply([*rows, new], S.CHG_UNDO_ADD.format(version=new[VERSION]))
            if done:
                added = S.CHG_ADDED.format(version=new[VERSION])
                self.outcome.setText(self._with_note(added, [row]))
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
            typed = [row] if column == VERSION else []
            self.outcome.setText(self._with_note("", typed))
        return done

    def _with_note(self, line: str, typed: list[int]) -> str:
        """`line` and the notes on the versions typed in the rows `typed` of the register: one
        that does not follow the pattern in use is kept as typed, and the person sees it
        (HF7-06: `SV-3` beside `SV003`); one whose number is not above the rows before it gets
        the note of `version_order_note` (HF8-02, D2: the row stays, an old register may be
        typed in order, but the cable maker would read the same or an older Sub-Version)."""
        changes = self.changes
        pattern = self._pattern()
        notes: list[str] = []
        for row in typed:
            if not 0 <= row < len(changes):
                continue
            version = changes[row].version
            notes += [off_pattern_note(version, pattern)]
            notes += [version_order_note(changes[:row], version, pattern)]
        return " ".join(x for x in [line, *notes] if x)

    def paste(self, row: int, column: int, block: list[list[str]]) -> bool:
        """Paste a block of cells from a spreadsheet at (`row`, `column`); a row added at the end
        without a version gets the next one. A paste never removes a row: a blank version pasted
        over a row keeps the version it had (HF7-02, D2; a typed clear removes it). No date and no
        name are filled in: the rows of an old register keep what they say. A paste that worked
        names the rows it wrote (HF7-15).

        A block of more than one cell that would replace filled cells of rows there asks first
        (`ask_paste_over`, HF8-11): pasted at the top instead of the empty last row, an old
        register rewrote the first issue while the window said "Pasted 1 row: SV001". The
        default adds the pasted rows at the end (the rows there stay as they are); Replace
        writes over them, and the window names the rows pasted over and what was replaced. A
        single cell pasted into a cell is an edit of that cell, as typing it: no question, but
        the window names what it replaced."""
        rows = self.rows()
        error = self._paste_refused(len(rows), row, column, block)
        if error:
            self.outcome.setText(S.CHG_NOT_CHANGED.format(error=error))
            return False
        over, columns = self._replaced(rows, row, column, block)
        at_end = False
        if over and sum(len(line) for line in block) > 1:
            answer = self.ask_paste_over([rows[r][VERSION] for r in over], columns)
            if answer == "cancel":
                self.outcome.setText(S.CHG_PASTE_CANCELLED)
                return False
            at_end = answer == "add"
        start = len(rows) if at_end else row
        added, typed = self._write_block(rows, start, column, block)
        if not self._apply(rows, S.CHG_UNDO_PASTE):
            return False
        pasted = [rows[r][VERSION] for r in range(start, start + len(block))]
        if at_end:
            said = S.CHG_PASTED_AT_END.format(versions=_listed(pasted))
        elif over:
            said = self._over_line(rows, over, columns, added, row, len(block))
        else:
            form = S.CHG_PASTED_ONE if len(pasted) == 1 else S.CHG_PASTED
            said = form.format(n=len(pasted), versions=_listed(pasted))
        self.outcome.setText(self._with_note(said, typed))
        return True

    @staticmethod
    def _paste_refused(count: int, row: int, column: int, block: list[list[str]]) -> str:
        """Why a paste at (`row`, `column`) of a register of `count` rows changes nothing ("" when
        it can go in)."""
        widest = max((len(line) for line in block), default=0)
        if not 0 <= row <= count or not 0 <= column < WIDTH:
            return S.PASTE_SELECT_CELL
        if column + widest > WIDTH:
            return S.PASTE_TOO_WIDE.format(columns=widest, room=WIDTH - column)
        if not any(any(c.strip() for c in line) for line in block):
            return S.PASTE_NO_CELLS
        return ""

    def _write_block(
        self, rows: list[list[str]], start: int, column: int, block: list[list[str]]
    ) -> tuple[list[int], list[int]]:
        """Write `block` into `rows` from row `start` (in place): the rows added at the end and
        the rows whose version was pasted. A blank version keeps the version of its row (never a
        removal, HF7-02); a row added without a version gets the next one after the rows above
        it, never one that is taken."""
        added: list[int] = []
        typed: list[int] = []
        for i, line in enumerate(block):
            r = start + i
            if r == len(rows):
                rows.append([""] * WIDTH)
                added.append(r)
            for j, text in enumerate(line):
                c = column + j
                if c == VERSION and not text.strip() and rows[r][VERSION]:
                    continue
                rows[r][c] = text.strip()
                if c == VERSION and rows[r][c]:
                    typed.append(r)
        for r in added:
            if not rows[r][VERSION]:
                above = [Change(x[VERSION]) for x in rows[:r] if x[VERSION]]
                everywhere = {x[VERSION] for x in rows if x[VERSION]}
                version = next_version(above, self._pattern())
                while version in everywhere:
                    above.append(Change(version))
                    version = next_version(above, self._pattern())
                rows[r][VERSION] = version
        return added, typed

    @staticmethod
    def _replaced(
        rows: list[list[str]], row: int, column: int, block: list[list[str]]
    ) -> tuple[list[int], list[str]]:
        """The rows there whose filled cells the paste would change, and the names of those
        columns (in the order of the table, lower case: `date`, `what changed`). A cell that is
        empty, or gets the value it has, is not replaced; a blank version keeps its row."""
        over: list[int] = []
        changed: set[int] = set()
        for i, line in enumerate(block):
            r = row + i
            if r >= len(rows):
                break
            hit = False
            for j, text in enumerate(line):
                c = column + j
                now, new = rows[r][c], text.strip()
                if not now or now == new or (c == VERSION and not new):
                    continue
                changed.add(c)
                hit = True
            if hit:
                over.append(r)
        names = [S.CHG_COLUMNS[c] for c in sorted(changed)]
        return over, names

    def _over_line(
        self,
        rows: list[list[str]],
        over: list[int],
        columns: list[str],
        added: list[int],
        row: int,
        count: int,
    ) -> str:
        """The outcome of a paste that replaced filled cells: the rows pasted over and what
        was replaced, the rows added (or none) and the rows only filled in (HF8-11)."""
        parts = [
            S.CHG_PASTED_OVER.format(
                versions=_listed([rows[r][VERSION] for r in over]), columns=_heads(columns)
            )
        ]
        filled = [r for r in range(row, row + count) if r not in over and r not in added]
        if filled:
            parts.append(
                S.CHG_PASTED_FILLED.format(versions=_listed([rows[r][VERSION] for r in filled]))
            )
        if added:
            parts.append(
                S.CHG_PASTED_ALSO_ADDED.format(versions=_listed([rows[r][VERSION] for r in added]))
            )
        else:
            parts.append(S.CHG_PASTED_NONE_ADDED)
        parts.append(S.CHG_PASTED_UNDO)
        return " ".join(parts)

    def ask_paste_over(self, versions: list[str], columns: list[str]) -> str:
        """HF8-11: a paste would replace the `columns` of the rows `versions`: "add" (the
        default: the pasted rows go to the end), "replace" or "cancel" (Esc)."""
        box = MessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle(S.CHG_PASTE_OVER_TITLE)
        box.setText(
            S.CHG_PASTE_OVER_TEXT.format(columns=_heads(columns), versions=_words(versions))
        )
        add = box.addButton(S.CHG_PASTE_AT_END, QMessageBox.ButtonRole.AcceptRole)
        replace = box.addButton(S.CHG_PASTE_REPLACE, QMessageBox.ButtonRole.DestructiveRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(add)
        name_controls(box)
        box.exec()
        clicked = box.clickedButton()
        return "add" if clicked is add else "replace" if clicked is replace else "cancel"

    # ---- the buttons ------------------------------------------------------------------------
    def add_change(self, text: str = "") -> str | None:
        """Add a row with the next version, today's date, the name of Edit > Preferences (else
        the name of the row before) and `text`, in one undo step; the edit of its text starts.
        The version, or None (refused). A row that copied the name of the row before named
        the colleague who wrote that row when another person added it."""
        rows = self.rows()
        version = next_version(self.changes, self._pattern())
        new = [""] * WIDTH
        new[VERSION] = version
        new[DATE] = self.today().isoformat()
        new[BY] = your_name() or (rows[-1][BY] if rows else "")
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
        changes = self.changes
        if changes and named_changes(changes[-1].text or "") == named_changes(text):
            latest = changes[-1].version
            if not self.ask_same_suggestion(latest):
                self.outcome.setText(S.CHG_SUGGEST_KEPT.format(version=latest))
                self.table.setCurrentIndex(self.table.cells.index(len(changes) - 1, TEXT))
                self.table.setFocus(Qt.FocusReason.OtherFocusReason)
                return None
        version = self.add_change(text)
        if version is not None:
            self.outcome.setText(S.CHG_SUGGESTED.format(version=version, rev=rev))
            self.table.setFocus(Qt.FocusReason.OtherFocusReason)
        return version

    def ask_same_suggestion(self, version: str) -> bool:
        """HF8-27: the suggested text names the same changes as the latest row `version` (a
        second Suggest with nothing new between): True adds another row anyway; the default
        keeps that row."""
        box = MessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle(S.CHG_SUGGEST_SAME_TITLE)
        box.setText(S.CHG_SUGGEST_SAME_TEXT.format(version=version))
        keep = box.addButton(
            S.CHG_SUGGEST_KEEP.format(version=version), QMessageBox.ButtonRole.RejectRole
        )
        add = box.addButton(S.CHG_SUGGEST_ADD_ANYWAY, QMessageBox.ButtonRole.AcceptRole)
        box.setDefaultButton(keep)
        box.setEscapeButton(keep)
        name_controls(box)
        box.exec()
        return box.clickedButton() is add

    def _view(self) -> HarnessView:
        if self.view is not None:
            return self.view()
        doc = self.store.doc
        return view_of(doc.wireviz_data(), doc.meta, path=self.store.path)
