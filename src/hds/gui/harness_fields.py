# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Your own fields of the harnesses in the Workbench (roadmap R74).

- `HarnessFieldsDialog`: **Fields…** of the Types window with *Harness kinds* chosen: the own
  fields of the harnesses (serial number, cable maker, test house …), added, changed, renamed
  and removed. Each field is for every kind, or for the kinds ticked in its form. A rename takes
  the values of the sidecars of the project folder along; a removal of a field that holds values
  asks first, and its values go too (`hds.types_edit`). The changes go through the Types window,
  which shows what they write and asks first.
- The values are typed in the side panel when nothing is selected (`hds.gui.inspector`, with the
  rows of `hds.gui.block_fields.FieldRows`), and they show in the status table, the project
  report and the cover of the plan.

No field is built in and no value is judged (rule 5): the fields hold what people type."""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

from PySide6.QtCore import QModelIndex, QPersistentModelIndex, Qt
from PySide6.QtWidgets import (
    QDialog,
    QFormLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTableWidget,
    QTableWidgetItem,
    QWidget,
)

from hds import types_edit
from hds.gui import strings as S
from hds.gui.a11y import name_controls, refill_rows
from hds.gui.block_fields import FieldForm, FieldRows
from hds.gui.dialogs import Dialog, MessageBox, _button_row, note_label
from hds.gui.theme import current_theme, mark
from hds.vocabulary import HarnessField, TypesError, with_harness_fields

if TYPE_CHECKING:
    from hds.gui.types_dialog import TypesDialog


class RowDelegate(QStyledItemDelegate):
    """Draws the cells of a table that selects whole rows without the focus frame of the
    current cell (VIS2-21: the current cell looked like a raised button)."""

    def initStyleOption(
        self, option: QStyleOptionViewItem, index: QModelIndex | QPersistentModelIndex
    ) -> None:
        super().initStyleOption(option, index)
        option.state &= ~QStyle.StateFlag.State_HasFocus


class HarnessFieldRows(FieldRows):
    """The rows of the own fields of the harness in the side panel (nothing selected): the rows
    of `FieldRows` with the words of the harness."""

    tip = S.HFIELD_TIP
    unknown_tip = S.HFIELD_UNKNOWN_TIP

    heading: QLabel | None = None

    def _rebuild(self, shape: tuple[tuple[str, str, bool, bool], ...]) -> None:
        if self.heading is not None:
            self.form.removeRow(self.heading)
            self.heading = None
        super()._rebuild(shape)
        if shape:  # a heading over the rows, as the WireViz metadata has (VIS2-22)
            pos: tuple[int, object] = self.form.getWidgetPosition(self.anchor)  # type: ignore[assignment]
            heading = QLabel(S.HFIELD_HEADING)
            heading.setWordWrap(True)
            heading.setToolTip(S.HFIELD_HEADING_TIP)
            mark(heading, "muted")
            self.form.insertRow(int(pos[0]) + 1, heading)
            self.heading = heading
        for name, _label, _number, unknown in shape:
            edit = self.edits.get(name)
            if edit is None:
                continue
            label = self.form.labelForField(edit)
            if unknown and isinstance(label, QLabel):
                text = S.HFIELD_UNKNOWN.format(name=name)
                label.setText(text)
                edit.setAccessibleName(text)


class HarnessFieldForm(FieldForm):
    """Add or change one field of the harnesses: the form of a block type field (no sum) and
    the harness kinds that have it (none ticked: every kind)."""

    def __init__(
        self, old: HarnessField | None, kinds: tuple[str, ...], parent: QWidget | None = None
    ) -> None:
        super().__init__(old, parent, sums=False)
        form = self.layout()
        assert isinstance(form, QFormLayout)
        self.kinds = QListWidget()
        self.kinds.setAccessibleName(S.HFIELD_KINDS)
        self.kinds.setToolTip(S.HFIELD_KINDS_TIP)
        ticked = set(old.kinds) if old else set()
        for k in (*kinds, *(k for k in (old.kinds if old else ()) if k not in kinds)):
            entry = QListWidgetItem(k)
            entry.setFlags(entry.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            entry.setCheckState(Qt.CheckState.Checked if k in ticked else Qt.CheckState.Unchecked)
            self.kinds.addItem(entry)
        # air between the ticks (VIS2-18: they touched each other)
        self.kinds.setSpacing(current_theme().space(4) // 2)
        self.kinds.setMaximumHeight(160)
        form.insertRow(form.rowCount() - 1, QLabel(S.HFIELD_KINDS), self.kinds)
        form.insertRow(form.rowCount() - 1, "", note_label(S.HFIELD_KINDS_NOTE))
        name_controls(self)

    def ticked(self) -> tuple[str, ...]:
        out = []
        for n in range(self.kinds.count()):
            entry = self.kinds.item(n)
            if entry is not None and entry.checkState() == Qt.CheckState.Checked:
                out.append(entry.text())
        return tuple(out)

    def tick(self, kinds: tuple[str, ...]) -> None:
        """Tick exactly the kinds `kinds` (for tests and keyboard users)."""
        for n in range(self.kinds.count()):
            entry = self.kinds.item(n)
            if entry is not None:
                on = entry.text() in kinds
                entry.setCheckState(Qt.CheckState.Checked if on else Qt.CheckState.Unchecked)

    def harness_field(self) -> HarnessField:
        """The field of the form. Raises `TypesError`."""
        f = self.field()
        return HarnessField(f.name, f.unit, f.number, kinds=self.ticked())


class HarnessFieldsDialog(Dialog):
    """The own fields of the harnesses of the Types window `owner` (see the module)."""

    def __init__(self, owner: TypesDialog) -> None:
        super().__init__(S.HFIELDS_TITLE, owner)
        self.owner = owner
        self.box.addWidget(note_label(S.HFIELDS_NOTE))
        self.table = QTableWidget(0, len(S.HFIELDS_COLUMNS))
        self.table.setHorizontalHeaderLabels(list(S.HFIELDS_COLUMNS))
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setAccessibleName(S.HFIELDS_TABLE)
        self.table.verticalHeader().setVisible(False)
        self.table.setItemDelegate(RowDelegate(self.table))
        self.box.addWidget(self.table, 1)
        self.outcome = note_label()
        self.box.addWidget(self.outcome)
        self.add_button = QPushButton(S.TYPES_ADD)
        self.edit_button = QPushButton(S.TYPES_EDIT)
        self.rename_button = QPushButton(S.TYPES_RENAME)
        self.remove_button = QPushButton(S.TYPES_REMOVE)
        close = QPushButton(S.CLOSE)
        self.add_button.clicked.connect(lambda: self.add())
        self.edit_button.clicked.connect(lambda: self.edit())
        self.rename_button.clicked.connect(lambda: self.rename())
        self.remove_button.clicked.connect(lambda: self.remove())
        close.clicked.connect(self.close)
        self.box.addLayout(
            _button_row(
                self.add_button, self.edit_button, self.rename_button, self.remove_button, close
            )
        )
        self.table.doubleClicked.connect(lambda _i: self.edit())
        self.fill()
        self.resize(600, 340)
        name_controls(self)

    # ---- showing -----------------------------------------------------------------------------
    def fields(self) -> tuple[HarnessField, ...]:
        return self.owner.types.harness_fields

    def fill(self, select: str | None = None) -> None:
        defs = self.fields()
        refill_rows(self.table, len(defs))  # not read from the fill before (A11Y3-03)
        for r, f in enumerate(defs):
            kind = S.FIELD_KIND_NUMBER if f.number else S.FIELD_KIND_TEXT
            kinds = ", ".join(f.kinds) if f.kinds else S.HFIELD_ALL_KINDS
            for c, text in enumerate((f.name, f.unit, kind, kinds)):
                cell = QTableWidgetItem(text)
                cell.setFlags(cell.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.table.setItem(r, c, cell)
            if f.name == select:
                self.table.selectRow(r)
        self.table.resizeColumnsToContents()
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        row = self.table.currentRow()
        if 0 <= row < len(defs) and not self.table.selectionModel().hasSelection():
            self.table.selectRow(row)  # the row that Edit and Remove act on shows as selected

    def selected(self) -> HarnessField | None:
        row = self.table.currentRow()
        defs = self.fields()
        return defs[row] if 0 <= row < len(defs) else None

    # ---- asking (tests replace these) ----------------------------------------------------------
    def ask_field(self, old: HarnessField | None) -> HarnessField | None:
        """The field of the form (None: cancelled). Raises `TypesError`."""
        form = HarnessFieldForm(old, self.owner.types.offered_kinds(), self)
        if form.exec() != QDialog.DialogCode.Accepted:
            return None
        return form.harness_field()

    def ask_text(self, title: str, label: str, now: str = "") -> str | None:
        text, ok = QInputDialog.getText(self, title, label, QLineEdit.EchoMode.Normal, now)
        return text.strip() if ok and text.strip() else None

    def ask_drop(self, name: str, used: list[str]) -> bool:
        """Whether the values of the field `name` (in `used`) go with it."""
        box = MessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle(S.FIELD_REMOVE_TITLE)
        box.setText(S.HFIELD_DROP_TEXT.format(name=name, n=len(used)))
        box.setInformativeText("\n".join(used))
        go = box.addButton(S.FIELD_DROP, QMessageBox.ButtonRole.DestructiveRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(QMessageBox.StandardButton.Cancel)
        name_controls(box)
        box.exec()
        return box.clickedButton() is go

    # ---- the changes -------------------------------------------------------------------------
    def _run(self, make: object, select: str | None) -> bool:
        done = self.owner._run(make, None)
        self.outcome.setText(self.owner.outcome.text())
        self.fill(select)
        return done

    def _set(self, defs: list[HarnessField], select: str) -> bool:
        try:
            types = with_harness_fields(self.owner.types, defs)
        except TypesError as exc:
            self.outcome.setText(S.TYPES_REFUSED.format(error=exc))
            return False
        config = self.owner.config_dir
        return self._run(lambda: types_edit.plan_change(config, types), select)

    def add(self) -> bool:
        try:
            new = self.ask_field(None)
        except TypesError as exc:
            self.outcome.setText(S.TYPES_REFUSED.format(error=exc))
            return False
        if new is None:
            return False
        if any(f.name == new.name for f in self.fields()):
            self.outcome.setText(S.TYPES_THERE.format(key=new.name))
            return False
        return self._set([*self.fields(), new], new.name)

    def edit(self) -> bool:
        old = self.selected()
        if old is None:
            self.outcome.setText(S.TYPES_CHOOSE)
            return False
        try:
            new = self.ask_field(old)
        except TypesError as exc:
            self.outcome.setText(S.TYPES_REFUSED.format(error=exc))
            return False
        if new is None:
            return False
        new = replace(new, name=old.name)
        return self._set([new if f.name == old.name else f for f in self.fields()], old.name)

    def rename(self) -> bool:
        old = self.selected()
        if old is None:
            self.outcome.setText(S.TYPES_CHOOSE)
            return False
        new = self.ask_text(
            S.FIELD_RENAME_TITLE, S.HFIELD_RENAME_TEXT.format(name=old.name), old.name
        )
        if new is None or new == old.name:
            return False
        owner = self.owner
        return self._run(
            lambda: types_edit.plan_harness_field_rename(
                owner.folder, owner.config_dir, old.name, new
            ),
            new,
        )

    def remove(self) -> bool:
        old = self.selected()
        if old is None:
            self.outcome.setText(S.TYPES_CHOOSE)
            return False
        owner = self.owner
        used = types_edit.harness_field_uses(owner.folder, old.name)
        if used and not self.ask_drop(old.name, used):
            self.outcome.setText(S.TYPES_CANCELLED)
            return False
        return self._run(
            lambda: types_edit.plan_harness_field_remove(
                owner.folder, owner.config_dir, old.name, drop_values=bool(used)
            ),
            None,
        )
