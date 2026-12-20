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
A file that cannot be read is shown with its error and is not written.

Ctrl+Z and Ctrl+Shift+Z (Ctrl+Y) undo and redo each change, and each step writes the file again
(HF2-04). When a removed ID is still named by a harness or the block diagram of the project, the
outcome line names them. When an ID gets a new name and the project names the old one, the
question of the renames of the project (`hds.gui.carry_dialog`) offers to change them too, as a
rename of a block does (`hds.project_rename.plan_requirement`, HF2-15); Ctrl+Z takes both back.
A project file that changed since the rename is left as it is by Ctrl+Z (or Ctrl+Shift+Z): the
outcome line and a message box name it and the ID it still names (HF3-11)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QHeaderView, QMessageBox, QPushButton, QWidget

from hds import project_rename
from hds.gui import strings as S
from hds.gui.a11y import name_controls
from hds.gui.carry_dialog import ask_carry, files_text
from hds.gui.cell_table import CellModel, CellTable, put_block
from hds.gui.dialogs import Dialog, MessageBox, _button_row, note_label, widen
from hds.reqs import (
    COLUMNS,
    REQUIREMENTS_FILE,
    RequirementsError,
    load_requirements,
    write_requirements,
)

WIDTH = len(S.REQS_COLUMNS)
MAX_USERS = 4  # more places are summed up in one


@dataclass
class _Step:
    """One change of the list: the rows before and after, and the renames of the project files
    that went with it (None: none)."""

    before: list[list[str]]
    after: list[list[str]]
    plans: list[project_rename.Plan]


def users_text(users: list[str]) -> str:
    """The places that name an ID, at most MAX_USERS, joined."""
    shown = users[:MAX_USERS]
    if len(users) > MAX_USERS:
        shown.append(S.REQS_MORE_USERS.format(n=len(users) - MAX_USERS))
    return ", ".join(shown)


class RequirementsDialog(Dialog):
    """The requirements of the config folder `config_dir` as a table that saves each change."""

    changed = Signal()  # the file was written
    # the values of the project files written to follow a rename (`project_rename.Change`)
    files_followed = Signal(list)

    def __init__(
        self,
        config_dir: Path,
        parent: QWidget | None = None,
        project: Callable[[], Path | None] | None = None,
    ) -> None:
        super().__init__(S.REQS_TITLE, parent)
        self.config_dir = Path(config_dir)
        # the project folder: its harnesses and block diagram name the IDs
        self.project = project or (lambda: self.config_dir.parent)
        self.rows: list[list[str]] = []
        self.readable = True
        self.history: list[_Step] = []
        self.future: list[_Step] = []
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
        for standard, slot in (
            (QKeySequence.StandardKey.Undo, self.undo),
            (QKeySequence.StandardKey.Redo, self.redo),
        ):
            for sequence in QKeySequence.keyBindings(standard):
                QShortcut(sequence, self, slot)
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
            rows = [[rid, known.title(rid)] for rid in known.ids] if known else []
            if rows != self.rows:  # changed outside: the steps of before do not fit it
                self.history.clear()
                self.future.clear()
            self.rows = rows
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
        before = [list(r) for r in self.rows]
        renames, removed = self._renames(before, rows)
        # each question first: Cancel (Esc) in one takes the whole change back, nothing is
        # written (HF7-10)
        chosen: list[project_rename.Plan | None] = []
        for old, new in renames:
            answer = self._ask(old, new)
            if answer is False:
                self.outcome.setText(S.REQS_CARRY_CANCELLED.format(rid=old))
                self._show()
                return False
            chosen.append(answer if isinstance(answer, project_rename.Plan) else None)
        if not self._write(rows):
            return False
        plans: list[project_rename.Plan] = []
        notes: list[str] = []
        for (old, new), asked in zip(renames, chosen, strict=True):
            plan = self._carry(asked)
            if plan is not None:
                plans.append(plan)
                notes.append(
                    S.REQS_RENAMED_TOO.format(old=old, new=new, files=files_text(plan.files))
                )
            elif users := self._users(old):
                notes.append(S.REQS_STILL_NAMED.format(rid=old, users=users_text(users)))
        for rid in removed:
            if users := self._users(rid):
                notes.append(S.REQS_STILL_NAMED.format(rid=rid, users=users_text(users)))
        self.history.append(_Step(before, [list(r) for r in rows], plans))
        self.future.clear()
        if notes:
            self.outcome.setText(" ".join([self.outcome.text(), *notes, S.REQS_UNDO_HINT]))
        return True

    def _write(self, rows: list[list[str]]) -> bool:
        """Write `rows` to the file and show them; False (the window says why) when it cannot."""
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

    @staticmethod
    def _renames(
        before: list[list[str]], after: list[list[str]]
    ) -> tuple[list[tuple[str, str]], list[str]]:
        """The IDs that got a new name in their row (old, new) and the IDs that went."""
        new_ids = {r[0] for r in after}
        renames = []
        if len(before) == len(after):
            renames = [
                (b[0], a[0])
                for b, a in zip(before, after, strict=True)
                if b[0] != a[0] and b[0] and a[0] and b[0] not in new_ids
            ]
        renamed = {old for old, _ in renames}
        removed = [r[0] for r in before if r[0] not in new_ids and r[0] not in renamed]
        return renames, removed

    def _users(self, rid: str) -> list[str]:
        folder = self.project()
        return project_rename.requirement_users(folder, rid) if folder is not None else []

    def ask_carry(self, plan: project_rename.Plan, old: str, new: str) -> bool | None:
        """True when the person changes the ID in the project files too (the default), False
        for *Only here*, None for *Cancel* (Esc): the change is taken back (HF7-10)."""
        return ask_carry(self, plan, old, new, S.REQS_CARRY_WHY)

    def _ask(self, old: str, new: str) -> project_rename.Plan | bool:
        """Offer to rename `old` to `new` in the harnesses and the block diagram: the plan to
        write, True for nothing to write (nothing names it, the person said Only here, or it
        cannot), False for Cancel."""
        folder = self.project()
        if folder is None:
            return True
        try:
            plan = project_rename.plan_requirement(folder, old, new)
        except project_rename.ProjectRenameError:
            return True
        if plan.empty:
            return True
        answer = self.ask_carry(plan, old, new)
        if answer is None:
            return False
        return plan if answer else True

    def _carry(self, plan: project_rename.Plan | None) -> project_rename.Plan | None:
        """Write the rename `plan` the person chose into the project files; the plan written,
        or None (nothing to write)."""
        if plan is None:
            return None
        written = set(project_rename.apply(plan))
        self.files_followed.emit([c for c in plan.changes if c.path in written])
        return plan

    def undo(self) -> bool:
        """Ctrl+Z: the list as it was before the last change, written again (and the renames of
        the project files that went with it, taken back)."""
        if not self.history:
            self.outcome.setText(S.NOTHING_TO_UNDO)
            return False
        step = self.history[-1]
        if not self._write([list(r) for r in step.before]):
            return False
        self.history.pop()
        self.future.append(step)
        self._done(S.REQS_UNDONE, self._swap(step, back=True))
        return True

    def redo(self) -> bool:
        """Ctrl+Shift+Z (Ctrl+Y): the change that Ctrl+Z took back, written again."""
        if not self.future:
            self.outcome.setText(S.NOTHING_TO_REDO)
            return False
        step = self.future[-1]
        if not self._write([list(r) for r in step.after]):
            return False
        self.future.pop()
        self.history.append(step)
        self._done(S.REQS_REDONE, self._swap(step, back=False))
        return True

    def _swap(self, step: _Step, back: bool) -> list[str]:
        """Write the project files of `step` back (`back`) or again; a file that changed since is
        left (`project_rename.undo`). Returns, for each file left, its name and the ID it still
        names (HF3-11)."""
        changes: list[project_rename.Change] = []
        left: list[str] = []
        for plan in step.plans:
            done, missed = (project_rename.undo if back else project_rename.redo)(plan)
            changes += [c.reverse() if back else c for c in plan.changes if c.path in done]
            for path in dict.fromkeys(missed):
                ids = [c.new if back else c.old for c in plan.changes if c.path == path]
                rid = ids[0] if ids else ""
                left.append(S.REQS_LEFT_FILE.format(file=path.name, rid=rid))
        if changes:
            self.files_followed.emit(changes)
        return left

    def _done(self, text: str, left: list[str]) -> None:
        """The outcome of an undo or redo: `text`, and the files it had to leave, in the outcome
        line and a message box, so that nobody takes the undo for complete (HF3-11)."""
        if not left:
            self.outcome.setText(text)
            return
        warning = S.REQS_FILES_LEFT.format(files="; ".join(left))
        self.outcome.setText(f"{text} {warning}")
        self.warn_files(warning)

    def warn_files(self, text: str) -> None:
        """A message box: files of the project were left as they are by an undo or a redo."""
        box = MessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle(S.FILES_LEFT_TITLE)
        box.setText(text)
        box.addButton(QMessageBox.StandardButton.Ok)
        name_controls(box)
        box.exec()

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
