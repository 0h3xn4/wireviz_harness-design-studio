# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Edit > Rename signal… (roadmap R179): rename a signal in every harness of the project folder.

The person types (or takes from the selected pin or wire) the old name and the new one, and
**List places** (or Enter in a field) lists every pin label and wire label of the project that is
the old name, case and all, per harness (`hds.signal_rename.plan_rename`); the case twins, which
are not changed; and what else names the signal (config files, library entries, sidecar
functions), which a person changes there. Nothing is written before **Rename**, and Rename is
greyed while the names typed are not those of the list, or while the rename cannot go ahead (the
new name is a signal already of a harness that holds the old one, a file cannot be written).

Rename reads the project again: when the list would differ, it shows the new list and writes
nothing. Else every other harness that changes is written as one step (`write_rename`: all files
or none, each with its `.bak`), then the open harness changes in the Workbench in one undo step
(saved when it was saved before, else left unsaved).

Human factors: one harness of a chain missed, or a case twin (`Vbat`) taken by a
search-and-replace, leaves a chain with two names, and the bench probes the wrong pin list. The
list first, the twins shown and not changed, and a stop at a name clash keep one name per
signal."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QFormLayout,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QWidget,
)

from hds.files import PairError, files_message
from hds.gui import strings as S
from hds.gui.a11y import field_help, tab_readable
from hds.gui.commands import DocStore
from hds.gui.dialogs import Dialog, _button_row, note_label
from hds.gui.theme import mark
from hds.signal_rename import RenameError, RenamePlan, apply_rename, plan_rename, write_rename

PLACES_LINES = 14  # the height of the list, in lines; it scrolls past them
PLACES_CHARS = 90  # its width, in characters


def plan_lines(plan: RenamePlan) -> list[str]:
    """The list of the window: per harness its places, then the case twins, what else names the
    signal, and the harnesses that cannot be read."""
    lines: list[str] = []
    for change in plan.changes:
        head = S.SIGREN_HARNESS if change.writable else S.SIGREN_HARNESS_LEFT
        lines.append(head.format(name=change.harness))
        lines += [f"    {p.change(plan.new)}" for p in change.places]
        if change.refused:
            lines.append(f"    {change.refused}")
    if plan.twins:
        lines.append(S.SIGREN_TWINS)
        lines += [f"    {p.full()}" for p in plan.twins]
    if plan.also:
        lines.append(S.SIGREN_ALSO)
        lines += [f"    {line}" for line in plan.also]
    if plan.problems:
        lines.append(S.SIGREN_UNREAD)
        lines += [f"    {path.name}: {why}" for path, why in plan.problems]
    return lines


class SignalRenameDialog(Dialog):
    """Edit > Rename signal…: the old and the new name, the list of places, and Rename."""

    renamed = Signal()  # harness files of the project were written

    def __init__(
        self,
        store: DocStore,
        folder: Callable[[], Path | None],
        parent: QWidget | None = None,
        save: Callable[[], object] | None = None,
    ) -> None:
        super().__init__(S.SIGREN_TITLE, parent)
        self.store = store
        self.folder = folder
        self.save = save or store.save
        self.plan: RenamePlan | None = None
        self.box.addWidget(note_label(S.SIGREN_TEXT))
        self.folder_label = tab_readable(note_label())
        self.box.addWidget(self.folder_label)
        form = QFormLayout()
        self.old = QLineEdit()
        self.old.setAccessibleName(S.SIGREN_OLD)
        field_help(self.old, S.SIGREN_OLD_HELP)
        self.new = QLineEdit()
        self.new.setAccessibleName(S.SIGREN_NEW)
        field_help(self.new, S.SIGREN_NEW_HELP)
        width = self.old.fontMetrics().averageCharWidth() * 40
        for edit, label in ((self.old, S.SIGREN_OLD), (self.new, S.SIGREN_NEW)):
            edit.setMinimumWidth(width)
            edit.returnPressed.connect(self.list_places)
            edit.textEdited.connect(lambda _text: self._names_changed())
            form.addRow(label, edit)
        self.box.addLayout(form)
        self.outcome = tab_readable(note_label())
        self.box.addWidget(self.outcome)
        self.places = QPlainTextEdit()
        self.places.setReadOnly(True)
        self.places.setAccessibleName(S.SIGREN_PLACES)
        self.places.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        metrics = self.places.fontMetrics()
        self.places.setMinimumWidth(metrics.averageCharWidth() * PLACES_CHARS)
        self.places.setFixedHeight(metrics.lineSpacing() * PLACES_LINES)
        self.places.setVisible(False)
        self.box.addWidget(self.places)
        self.list_button = QPushButton(S.SIGREN_LIST)
        self.list_button.setAutoDefault(False)
        self.list_button.clicked.connect(lambda _checked=False: self.list_places())
        self.rename_button = QPushButton(S.SIGREN_GO)
        self.rename_button.setAutoDefault(False)  # no default button that writes (A11Y-09)
        mark(self.rename_button, "primary")
        self.rename_button.clicked.connect(lambda _checked=False: self.rename())
        close = QPushButton(S.CLOSE)
        close.setAutoDefault(False)
        close.clicked.connect(self.close)
        self.box.addLayout(_button_row(self.list_button, self.rename_button, close))
        self._show(S.SIGREN_TYPE)

    # ---- the window -----------------------------------------------------------------------
    def fill(self, old: str | None) -> None:
        """Take `old` (the signal of the selected pin or wire) as the old name; the list of the
        names before is dropped."""
        if old:
            self.old.setText(old)
            self.new.clear()
            self.plan = None
            self._show(S.SIGREN_TYPE)

    def present(self) -> None:
        folder = self.folder()
        self.folder_label.setText(S.SIGREN_FOLDER.format(folder=folder) if folder else "")
        super().present()
        target = self.new if self.old.text().strip() else self.old
        target.setFocus()

    def _names(self) -> tuple[str, str]:
        return self.old.text().strip(), self.new.text().strip()

    def _names_changed(self) -> None:
        if self.plan is not None and (self.plan.old, self.plan.new) != self._names():
            self._show(S.SIGREN_RELIST, self.places.toPlainText().splitlines())

    def _current(self) -> bool:
        """True when the list is of the names typed now."""
        return self.plan is not None and (self.plan.old, self.plan.new) == self._names()

    def _open_name(self, folder: Path) -> str | None:
        """The open harness when it is a harness of `folder` (its name without `.yml`)."""
        path = self.store.path
        if path is None or path.parent.resolve() != folder.resolve():
            return None
        return path.name.removesuffix(".yml")

    def _plan(self) -> RenamePlan | None:
        folder = self.folder()
        if folder is None:
            self._show(S.SIGREN_NO_FOLDER)
            return None
        folder = Path(folder)
        old, new = self._names()
        name = self._open_name(folder)
        docs = {name: self.store.doc} if name is not None else {}
        writable = {name: not self.store.read_only} if name is not None else {}
        try:
            return plan_rename(folder, old, new, docs, writable)
        except RenameError as exc:
            self.plan = None
            self._show(str(exc))
            return None

    def list_places(self) -> RenamePlan | None:
        """List places (or Enter): the plan of the names typed, shown; nothing is written."""
        plan = self._plan()
        if plan is None:
            return None
        self.plan = plan
        why = plan.blocked()
        line = (
            S.SIGREN_BLOCKED.format(summary=plan.summary(), why=why)
            if why
            else S.SIGREN_READY.format(summary=plan.summary())
        )
        self._show(line, plan_lines(plan))
        return plan

    def rename(self) -> bool:
        """Rename: the project read again; when the list would differ, the new list is shown and
        nothing is written. Else the other harnesses are written as one step, then the open
        harness changes in one undo step. True when anything was renamed."""
        if not self._current() or self.plan is None or self.plan.blocked():
            return False
        shown = plan_lines(self.plan)
        listed = self.plan.folder
        plan = self._plan()
        if plan is None:
            return False
        if plan_lines(plan) != shown or plan.blocked() or plan.folder != listed:
            self.plan = plan
            why = plan.blocked()
            line = S.SIGREN_BLOCKED.format(summary=plan.summary(), why=why) if why else ""
            self._show(f"{S.SIGREN_CHANGED} {line}".strip(), plan_lines(plan))
            return False
        name = self._open_name(plan.folder)
        try:
            write_rename(plan, skip={name} if name is not None else ())
        except RenameError as exc:
            self._show(S.SIGREN_FAILED.format(why=exc), shown)
            return False
        except PairError as exc:
            self._show(S.SIGREN_FAILED.format(why=files_message(exc)), shown)
            return False
        done = [c.harness for c in plan.changes if c.harness != name]
        messages: list[str] = []
        if name is not None and any(c.harness == name for c in plan.changes):
            was_saved = self.store.is_saved
            text = S.SIGREN_UNDO.format(old=plan.old, new=plan.new)
            if self.store.apply(text, lambda d: apply_rename(d, plan.old, plan.new)) is not None:
                done.append(name)
                if was_saved:
                    self.save()
                    messages.append(S.SIGREN_OPEN_SAVED.format(name=name))
                else:
                    messages.append(S.SIGREN_OPEN_UNSAVED.format(name=name))
        names = ", ".join(sorted(done))
        messages.insert(0, S.SIGREN_DONE.format(old=plan.old, new=plan.new, names=names))
        self.plan = None
        self._show(" ".join(messages), shown)
        self.renamed.emit()
        return True

    def _show(self, line: str, lines: list[str] | None = None) -> None:
        ready = self._current() and self.plan is not None and not self.plan.blocked()
        self.rename_button.setEnabled(ready)
        self.outcome.setText(line)
        self.places.setPlainText("\n".join(lines or []))
        self.places.setVisible(bool(lines))
        self.adjustSize()
