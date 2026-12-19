# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Where a library entry is used in the project, and its update in every harness (R68).

The Library window shows under the preview of a connector entry the harnesses of the project
folder that use it ("Used in 6 harnesses of flatsat (2 changed here): ..."), read from the
files (`hds.library_users`), with the open harness as it is now. "Update harnesses of the
project…" opens `ProjectUpdateDialog`: each harness whose connector differs from the entry, with
a tick, its connectors, their state and what changes. A harness whose connector was changed
here, or that differs with no record of the add (`differs`, HF4-09), starts unticked and says
why; the open harness with unsaved edits cannot be ticked. "Update ticked harnesses" writes
each ticked file once, with its `.bak`; the open harness is updated in one undo step and saved.
Nothing is written before the click."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QPushButton, QTreeWidget, QTreeWidgetItem, QWidget

from hds.gui import strings as S
from hds.gui.commands import DocStore
from hds.gui.dialogs import Dialog, _button_row, note_label
from hds.gui.theme import mark
from hds.library import Library, LibraryError, update_entry
from hds.library_users import (
    EDITED,
    KEPT,
    HarnessUpdate,
    UpdatePlan,
    Users,
    plan_update,
    write_update,
)
from hds.yaml_writer import HarnessDoc

MAX_NAMES = 8  # the most users that the Used in line names


def open_docs(store: DocStore, folder: Path) -> dict[str, HarnessDoc]:
    """The open harness by its name, when it is a harness of `folder`: read as it is now."""
    path = store.path
    if path is None or path.parent.resolve() != folder.resolve() or path.suffix != ".yml":
        return {}
    return {path.name.removesuffix(".yml"): store.doc}


def open_unsaved(store: DocStore, folder: Path) -> str | None:
    """The name of the open harness when it is a harness of `folder` with unsaved edits."""
    docs = open_docs(store, folder)
    return next(iter(docs)) if docs and not store.is_saved else None


def users_text(users: Users, entry: str) -> str:
    """The Used in line of the Library window for `entry`."""
    folder = users.folder.name or str(users.folder)
    uses = users.of(entry)
    if not uses:
        text = S.USED_IN_NONE.format(folder=folder)
    else:
        names = [
            S.USED_NAME.format(
                harness=u.harness, connector=u.connector, state=S.USED_STATES.get(u.state, u.state)
            )
            for u in uses
        ]
        shown = "; ".join(names[:MAX_NAMES])
        if len(names) > MAX_NAMES:
            shown += S.USED_MORE.format(n=len(names) - MAX_NAMES)
        n = len(users.harnesses(entry))
        edited = len(users.edited(entry))
        text = (S.USED_IN_ONE if n == 1 else S.USED_IN_N).format(
            n=n,
            folder=folder,
            edited=S.USED_EDITED.format(n=edited) if edited else "",
            names=shown,
        )
    if users.problems:
        path, why = users.problems[0]
        text += S.USED_UNREADABLE.format(n=len(users.problems), name=path.name, why=why)
    return text


class ProjectUpdateDialog(Dialog):
    """The harnesses of the project that an update of one entry changes, with ticks."""

    updated = Signal()  # files were written (or the open harness changed)

    def __init__(
        self,
        store: DocStore,
        library: Library,
        folder: Path,
        entry: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(S.UPDATE_PROJECT_TITLE.format(entry=entry), parent)
        self.store = store
        self.library = library
        self.folder = folder
        self.entry = entry
        self.plan: UpdatePlan | None = None
        self.box.addWidget(note_label(S.UPDATE_PROJECT_TEXT.format(folder=folder, entry=entry)))
        self.harnesses = QTreeWidget()
        self.harnesses.setHeaderLabels(list(S.UPDATE_PROJECT_COLUMNS))
        self.harnesses.setRootIsDecorated(False)
        self.harnesses.setAccessibleName(S.UPDATE_PROJECT_LIST)
        self.box.addWidget(self.harnesses, 1)
        self.changes = QTreeWidget()
        self.changes.setHeaderLabels([S.UPDATE_PROJECT_CHANGES])
        self.changes.setRootIsDecorated(False)
        self.changes.setAccessibleName(S.UPDATE_PROJECT_CHANGES)
        self.box.addWidget(self.changes, 1)
        self.outcome = note_label()
        self.box.addWidget(self.outcome)
        self.update_button = QPushButton(S.UPDATE_TICKED)
        mark(self.update_button, "primary")
        close = QPushButton(S.CLOSE)
        self.update_button.clicked.connect(self.update_ticked)
        close.clicked.connect(self.close)
        self.box.addLayout(_button_row(self.update_button, close))
        self.harnesses.currentItemChanged.connect(self._show_changes)
        self.harnesses.itemChanged.connect(lambda *_: self._update_button())
        self.resize(self.fontMetrics().averageCharWidth() * 100, self.height())
        self.read()

    def read(self) -> UpdatePlan | None:
        """Read the project again and list what the update changes."""
        self.harnesses.clear()
        self.changes.clear()
        try:
            self.plan = plan_update(
                self.folder, self.library, self.entry, open_docs(self.store, self.folder)
            )
        except (LibraryError, OSError) as exc:
            self.plan = None
            self.outcome.setText(S.UPDATE_PROJECT_FAILED.format(entry=self.entry, error=exc))
            self._show_tables(False)
            self._update_button()
            return None
        unsaved = open_unsaved(self.store, self.folder)
        for item in self.plan.updates:
            states = dict.fromkeys(S.USED_STATES.get(u.state, u.state) for u in item.uses)
            note = ""
            if item.why:
                edited = any(u.state in EDITED for u in item.uses)
                note = S.UPDATE_PROJECT_EDITED if edited else S.UPDATE_PROJECT_DIFFERS
            row = QTreeWidgetItem(
                [item.harness, ", ".join(item.connectors), ", ".join(states), note]
            )
            row.setData(0, Qt.ItemDataRole.UserRole, item.harness)
            if item.harness == unsaved:
                row.setText(3, S.UPDATE_PROJECT_UNSAVED)
                row.setFlags(row.flags() & ~Qt.ItemFlag.ItemIsUserCheckable)
                row.setCheckState(0, Qt.CheckState.Unchecked)
                row.setDisabled(True)
            else:
                row.setFlags(row.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                row.setCheckState(
                    0, Qt.CheckState.Checked if item.ticked else Qt.CheckState.Unchecked
                )
            row.setToolTip(3, item.why)
            self.harnesses.addTopLevelItem(row)
        for i in range(len(S.UPDATE_PROJECT_COLUMNS)):
            self.harnesses.resizeColumnToContents(i)
        first = self.harnesses.topLevelItem(0)
        if first is not None:
            self.harnesses.setCurrentItem(first)
        self.outcome.setText(self._status())
        self._show_tables(bool(self.plan.updates))
        self._update_button()
        return self.plan

    def _show_tables(self, shown: bool) -> None:
        """Show the two tables only when the update changes a harness: with nothing to do the
        note stands in their place (VIS2-19: two big empty tables, the note at the bottom)."""
        self.harnesses.setVisible(shown)
        self.changes.setVisible(shown)
        if not shown:
            self.adjustSize()

    def _status(self) -> str:
        assert self.plan is not None
        folder = self.folder.name or str(self.folder)
        if not self.plan.updates and not self.plan.same:
            text = S.UPDATE_PROJECT_NONE.format(folder=folder, entry=self.entry)
        elif not self.plan.updates:
            text = S.UPDATE_PROJECT_NOTHING.format(folder=folder, entry=self.entry)
        else:
            text = S.UPDATE_PROJECT_SAME.format(names=", ".join(self.plan.same))
            text = text if self.plan.same else ""
        if self.plan.problems:
            path, why = self.plan.problems[0]
            text += S.USED_UNREADABLE.format(n=len(self.plan.problems), name=path.name, why=why)
        return text.strip()

    def _item(self, harness: str) -> HarnessUpdate | None:
        if self.plan is None:
            return None
        return next((u for u in self.plan.updates if u.harness == harness), None)

    def _show_changes(self) -> None:
        self.changes.clear()
        row = self.harnesses.currentItem()
        item = self._item(row.data(0, Qt.ItemDataRole.UserRole)) if row is not None else None
        if item is None:
            return
        for use in item.uses:
            for line in use.found:
                state = S.USED_STATES.get(use.state, use.state)
                text = f"{use.connector}: {line}"
                one = QTreeWidgetItem([text])
                if use.state in KEPT:
                    one.setToolTip(0, state)
                self.changes.addTopLevelItem(one)

    def ticked(self) -> list[str]:
        """The ticked harnesses, in list order."""
        out = []
        for i in range(self.harnesses.topLevelItemCount()):
            row = self.harnesses.topLevelItem(i)
            if row is not None and row.checkState(0) == Qt.CheckState.Checked:
                out.append(str(row.data(0, Qt.ItemDataRole.UserRole)))
        return out

    def set_ticked(self, harness: str, on: bool) -> None:
        """Tick (or untick) the harness `harness`, as a click on its box does."""
        for i in range(self.harnesses.topLevelItemCount()):
            row = self.harnesses.topLevelItem(i)
            if row is not None and row.data(0, Qt.ItemDataRole.UserRole) == harness:
                if row.flags() & Qt.ItemFlag.ItemIsUserCheckable:
                    row.setCheckState(0, Qt.CheckState.Checked if on else Qt.CheckState.Unchecked)

    def _update_button(self) -> None:
        self.update_button.setEnabled(bool(self.plan and self.plan.updates and self.ticked()))

    def update_ticked(self) -> list[str]:
        """Update the ticked harnesses: each file once with its `.bak`; the open harness in one
        undo step, then saved. Returns the harnesses updated."""
        if self.plan is None:
            return []
        pick = set(self.ticked())
        if not pick:
            self.outcome.setText(S.UPDATE_PROJECT_NONE_TICKED)
            return []
        docs = open_docs(self.store, self.folder)
        open_name = next(iter(docs), None)
        left: list[tuple[str, str]] = []
        done: list[str] = []
        if open_name in pick:
            pick.discard(open_name)
            why = self._update_open(open_name)
            if why:
                left.append((open_name, why))
            else:
                done.append(open_name)
        result = write_update(self.plan, pick)
        done += [h for h, _, _ in result.updated]
        left += [(h, why) for h, why in result.left if h in pick]
        text = ""
        if done:
            many = S.UPDATE_PROJECT_MANY.format(n=len(done))
            text = S.UPDATE_PROJECT_DONE.format(
                harnesses=S.UPDATE_PROJECT_ONE if len(done) == 1 else many,
                entry=self.entry,
                names=", ".join(done),
            )
            self.store.message.emit(text)
            self.updated.emit()
        if left:
            text += S.UPDATE_PROJECT_LEFT.format(items="; ".join(f"{h}: {w}" for h, w in left))
        self.read()
        self.outcome.setText(text.strip())
        return done

    def _update_open(self, harness: str) -> str:
        """Update the open harness in one undo step and save it; the reason when it cannot."""
        item = self._item(harness)
        assert item is not None and self.plan is not None
        if not self.store.is_saved:
            return S.UPDATE_PROJECT_UNSAVED
        entry = self.plan.entry

        def edit(doc: HarnessDoc) -> list[str]:
            return [
                line for c in item.connectors for line in update_entry(doc, c, entry, force=True)
            ]

        failed: list[str] = []
        self.store.failed.connect(failed.append)
        try:
            taken = self.store.apply(S.UNDO_UPDATE_PROJECT.format(entry=self.entry), edit)
        finally:
            self.store.failed.disconnect(failed.append)
        if taken is None:
            return (
                failed[0] if failed else S.UPDATE_PROJECT_FAILED.format(entry=self.entry, error="")
            )
        try:
            self.store.save()
        except (OSError, ValueError) as exc:
            return str(exc)
        return ""
