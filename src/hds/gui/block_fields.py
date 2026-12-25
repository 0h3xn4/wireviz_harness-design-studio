# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Your own fields of blocks and links in the Workbench (roadmap R48).

- `FieldRows`: the rows of the own fields in the side panel of the System tab. Each own field of
  the type of the selected block or link is one row (*Power [W]*); a value of a field that its
  type does not list is a row too, marked, so that nothing in the file is hidden (clearing it
  takes it out). A number field takes only a number (`12.5`, `12,5`, or `12.5 W` with the unit
  of the field); a text that may be a thousands-grouped number (`1,200`: 1.2 or 1200?) is
  refused, never guessed (HF3-07). A refused text says why in the status bar and stays in the
  field, marked, until the next edit or another item is shown, so that nobody takes the old value
  for the new one. Every change is one undo step of the editor and is saved at once, as every
  other change of the side panel.
- `FieldsDialog`: **Fields…** of the Types window: the fields of one block type or interface
  type, added, changed, renamed and removed. A rename takes the values of the diagram along; a
  removal of a field that holds values asks first, and its values go too (`hds.types_edit`).

No field is built in and no value is judged (rule 5): the fields hold what people type."""

from __future__ import annotations

from collections.abc import Callable, Collection, Sequence
from dataclasses import replace
from typing import TYPE_CHECKING

from PySide6.QtCore import (
    QEvent,
    QModelIndex,
    QObject,
    QPersistentModelIndex,
    QPoint,
    QStringListModel,
    Qt,
)
from PySide6.QtGui import QAction, QKeyEvent, QWheelEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QCompleter,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QWidget,
)

from hds import types_edit
from hds.blocks import FieldValue, FieldValues, number_text
from hds.field_numbers import AmbiguousNumber, read_number
from hds.gui import strings as S
from hds.gui.a11y import follow_rows, name_controls, refill_rows, text_changed
from hds.gui.dialogs import Dialog, MessageBox, _button_row, fit_placeholders, note_label
from hds.gui.icons import icon
from hds.vocabulary import (
    BlockType,
    FieldDef,
    InterfaceType,
    TypesError,
    check_name,
    item,
    with_fields,
)

if TYPE_CHECKING:
    from hds.gui.types_dialog import TypesDialog


class ReqCompleter(QCompleter):
    """The requirement IDs of `config/requirements.csv` offered while an ID is typed in
    `field` (HF5-22). The field holds IDs with a comma between them; the completer completes
    the last one. The IDs are read again (`ids`) each time the field gets the focus, so that a
    change of the file shows without a new project."""

    def __init__(self, field: QLineEdit, ids: Callable[[], Sequence[str] | None]) -> None:
        super().__init__(field)
        self._ids = ids
        self._list = QStringListModel(self)
        self.setModel(self._list)
        self.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.setFilterMode(Qt.MatchFlag.MatchStartsWith)
        field.setCompleter(self)
        field.installEventFilter(self)

    def refresh(self) -> None:
        self._list.setStringList(list(self._ids() or ()))

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802
        if event.type() == QEvent.Type.FocusIn:
            self.refresh()
        return super().eventFilter(watched, event)

    def splitPath(self, path: str) -> list[str]:  # noqa: N802
        return [path.rsplit(",", 1)[-1].strip()]

    def pathFromIndex(self, index: QModelIndex | QPersistentModelIndex) -> str:  # noqa: N802
        chosen = super().pathFromIndex(index)
        field = self.widget()
        text = field.text() if isinstance(field, QLineEdit) else ""
        head, comma, _ = text.rpartition(",")
        return f"{head}, {chosen}" if comma else chosen


def unknown_reqs_text(added: Sequence[str], known: Collection[str] | None) -> str | None:
    """The status bar sentence on requirement IDs just typed that `config/requirements.csv`
    does not hold (HF5-22); None when all are known or the project has no such file."""
    if known is None:
        return None
    unknown = [r for r in dict.fromkeys(added) if r not in known]
    if not unknown:
        return None
    k = len(unknown)
    return S.BLK_REQS_UNKNOWN.format(
        ids=", ".join(unknown), verb="is" if k == 1 else "are", s="" if k == 1 else "s"
    )


def parse_value(text: str, number: bool, unit: str = "") -> FieldValue | None:
    """The value that a person typed: None for an empty text; for a number field a number (a
    decimal comma is a point; a whole number stays whole; the unit `unit` of the field may
    follow, `12.5 W`). A text that may be a thousands-grouped number (`1,200`, `1.200,5`) is
    refused, not guessed (HF3-07); so is a point with three digits that end in 0 (`1.200`,
    `2.000`: HF4-14). Raises `ValueError` with the reason."""
    text = text.strip()
    if not text:
        return None
    if "\n" in text:
        raise ValueError(S.FIELD_BAD_TEXT)
    if not number:
        return text
    unit = unit.strip()
    bad = S.FIELD_BAD_NUMBER_UNIT.format(unit=unit) if unit else S.FIELD_BAD_NUMBER
    try:  # one rule with Import list (HF5-07)
        return read_number(text, unit)
    except AmbiguousNumber as exc:
        raise ValueError(_ambiguous(exc)) from None
    except ValueError:
        raise ValueError(bad) from None


def _ambiguous(exc: AmbiguousNumber) -> str:
    """Why `1,200` or `1.200` is refused: its two readings, to type one of them."""
    if not exc.readings:
        return S.FIELD_AMBIGUOUS_ANY.format(text=exc.text)
    a, b = exc.readings
    return S.FIELD_AMBIGUOUS.format(text=exc.text, a=a, b=b)


def edit_text(value: FieldValue | None) -> str:
    """The value as a person types it (no unit): `12.5`, `OBC-100`."""
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    return number_text(value)


class FieldRows:
    """The rows of the own fields of one item in the form `form` of the side panel, after the
    row of `anchor`. `changed(name, value)` is called after an edit (None: the value is taken
    out); `refused(reason)` when a typed value cannot be used. With `only_typed` (several items
    selected, R69) a field changes only after the person typed in it, so that a field that shows
    "several values" is never written by leaving it, nor by typing and erasing again: an empty
    field of `several` changes nothing (HF4-10). Its context menu "Clear on all selected"
    (`clear_on_all`) takes the value away from each item."""

    # the tooltips of a field of the type and of a value of a field the type does not list
    tip = S.FIELD_TIP
    unknown_tip = S.FIELD_UNKNOWN_TIP

    def __init__(
        self,
        form: QFormLayout,
        anchor: QWidget,
        changed: Callable[[str, FieldValue | None], None],
        refused: Callable[[str], None],
        only_typed: bool = False,
    ) -> None:
        self.only_typed = only_typed
        self.form = form
        self.anchor = anchor
        self.changed = changed
        self.refused = refused
        self.edits: dict[str, QLineEdit] = {}  # field name -> its field
        self._signs: dict[str, QAction] = {}  # field name -> the warning sign of a refusal
        self._shape: tuple[tuple[str, str, bool, bool], ...] = ()
        self._numbers: dict[str, bool] = {}
        self._units: dict[str, str] = {}
        self._filling = False
        self._owner: object = None
        # field name -> the refused text, kept in the field while the same item is shown
        self.refused_texts: dict[str, str] = {}
        self._several: set[str] = set()  # the fields that show "several values"

    def show(
        self,
        defs: tuple[FieldDef, ...],
        values: FieldValues,
        owner: object = None,
        several: Collection[str] = (),
    ) -> None:
        """Show the fields `defs` of the type with the values `values` of the item `owner`; the
        rows are made again only when the fields change (so that a field keeps the focus while
        the panel fills). A refused text stays in its field while `owner` stays the same. A
        field of `several` (the selected items differ, R69) is empty and says so."""
        if owner != self._owner:
            self.refused_texts = {}
        self._owner = owner
        self._several = set(several)
        self._units = {f.name: f.unit for f in defs}
        listed = {f.name for f in defs}
        extra = tuple(k for k, _v in values if k not in listed)
        shape = (
            *((f.name, f.label, f.number, False) for f in defs),
            *((k, k, False, True) for k in extra),
        )
        if shape != self._shape:
            self._rebuild(shape)
        self._filling = True
        try:
            got = dict(values)
            for name, edit in self.edits.items():
                kept = self.refused_texts.get(name)
                edit.setText(edit_text(got.get(name)) if kept is None else kept)
                self._mark(name, kept is not None)
                if name in several:
                    edit.setPlaceholderText(S.MULTI_SEVERAL)
                else:
                    number = self._numbers.get(name, False)
                    edit.setPlaceholderText(S.FIELD_NUMBER_PLACEHOLDER if number else "")
                if not edit.hasFocus():
                    edit.setCursorPosition(0)
        finally:
            self._filling = False

    def _rebuild(self, shape: tuple[tuple[str, str, bool, bool], ...]) -> None:
        for edit in self.edits.values():
            self.form.removeRow(edit)
        self.edits = {}
        self._signs = {}
        self._numbers = {}
        names = {n for n, *_ in shape}
        self.refused_texts = {k: v for k, v in self.refused_texts.items() if k in names}
        pos: tuple[int, object] = self.form.getWidgetPosition(self.anchor)  # type: ignore[assignment]
        row = int(pos[0])
        for n, (name, label, number, unknown) in enumerate(shape, start=1):
            edit = QLineEdit()
            text = S.FIELD_UNKNOWN.format(name=name) if unknown else label
            edit.setAccessibleName(text)
            if number:
                edit.setPlaceholderText(S.FIELD_NUMBER_PLACEHOLDER)
            edit.setToolTip(self.unknown_tip if unknown else self.tip)
            edit.editingFinished.connect(lambda name=name: self._edited(name))
            if self.only_typed:
                edit.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
                edit.customContextMenuRequested.connect(
                    lambda pos, name=name: self._menu(name, pos)
                )
            self.form.insertRow(row + n, QLabel(text), edit)
            self.edits[name] = edit
            self._numbers[name] = number
        self._shape = shape
        follow_rows(self.form)  # the new rows in the Tab order where they show (A11Y-12)

    def _mark(self, name: str, refused: bool) -> None:
        """Mark the field `name` as holding a refused text (a red frame, and the reason in its
        tooltip), or take the mark off."""
        edit = self.edits[name]
        edit.setProperty("refused", refused)  # the theme draws it framed (status.critical)
        edit.style().unpolish(edit)
        edit.style().polish(edit)
        # a second cue besides the red frame: a warning sign in the field (A11Y-14)
        sign = self._signs.get(name)
        if refused and sign is None:
            sign = edit.addAction(
                icon("warning", "status.critical"), QLineEdit.ActionPosition.TrailingPosition
            )
            sign.setToolTip(S.FIELD_REFUSED_SIGN)
            self._signs[name] = sign
        elif not refused and sign is not None:
            edit.removeAction(sign)
            del self._signs[name]
        if not refused:
            unknown = self._shape and any(n == name and u for n, _l, _num, u in self._shape)
            edit.setToolTip(self.unknown_tip if unknown else self.tip)
            self._say_reason(edit, "")

    @staticmethod
    def _say_reason(edit: QLineEdit, reason: str) -> None:
        """The reason of a refusal is the field's accessible description (A11Y-14; the status
        bar says it aloud too); taking the mark off clears it."""
        if edit.accessibleDescription() == reason:
            return
        edit.setAccessibleDescription(reason)
        text_changed(edit, description=True)

    def _label(self, name: str) -> str:
        return next((label for n, label, *_ in self._shape if n == name), name)

    def _menu(self, name: str, pos: QPoint) -> None:
        """The context menu of a field on the page of several items: the usual entries and
        "Clear on all selected"."""
        edit = self.edits.get(name)
        if edit is None:
            return
        menu = edit.createStandardContextMenu()
        menu.addSeparator()
        menu.addAction(S.MULTI_CLEAR_ALL, lambda: self.clear_on_all(name))
        menu.exec(edit.mapToGlobal(pos))
        menu.deleteLater()

    def clear_on_all(self, name: str) -> None:
        """Take the value of the field `name` away from each selected item (the explicit way;
        an empty field of several values changes nothing)."""
        if name in self.edits and not self._filling:
            self.refused_texts.pop(name, None)
            self.changed(name, None)

    def _edited(self, name: str) -> None:
        edit = self.edits.get(name)
        if edit is None or self._filling or (self.only_typed and not edit.isModified()):
            return
        if self.only_typed and name in self._several and not edit.text().strip():
            # typed and erased again: nothing changes (HF4-10); the panel shows it as it was
            edit.setModified(False)
            self.refused_texts.pop(name, None)
            self.refused(S.MULTI_LEFT_EMPTY.format(name=self._label(name)))
            return
        try:
            value = parse_value(
                edit.text(), self._numbers.get(name, False), self._units.get(name, "")
            )
        except ValueError as exc:
            reason = S.FIELD_REFUSED.format(name=name, error=exc)
            self.refused_texts[name] = edit.text()
            self._mark(name, True)
            edit.setToolTip(reason)
            self._say_reason(edit, reason)
            self.refused(reason)
            return
        if self.refused_texts.pop(name, None) is not None:
            self._mark(name, False)
        self.changed(name, value)

    def labels(self) -> list[str]:
        """The texts of the rows, in their order (for tests and the screen reader)."""
        return [self.edits[n].accessibleName() for n in self.edits]


class FieldForm(QDialog):
    """Add or change one field: its name (only when it is new: a new name goes through
    Rename…), unit, whether it holds a number and whether it is added up: per subsystem for a
    block type, over the links of each block for an interface type (`links`, R60). Without
    `sums` (an own field of the harnesses, R74) the form has no sum."""

    def __init__(
        self,
        old: FieldDef | None,
        parent: QWidget | None = None,
        links: bool = False,
        sums: bool = True,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(S.FIELD_ADD_TITLE if old is None else S.FIELD_EDIT_TITLE)
        form = QFormLayout(self)
        self.name = QLineEdit(old.name if old else "")
        self.name.setEnabled(old is None)
        self.name.setPlaceholderText(S.FIELD_NAME_PLACEHOLDER)
        form.addRow(S.FIELD_NAME, self.name)
        self.unit = QLineEdit(old.unit if old else "")
        self.unit.setPlaceholderText(S.FIELD_UNIT_PLACEHOLDER)
        form.addRow(S.FIELD_UNIT, self.unit)
        self.number = QCheckBox(S.FIELD_IS_NUMBER)
        self.number.setChecked(bool(old and old.number))
        form.addRow("", self.number)
        self.sum = QCheckBox(S.FIELD_IS_LINK_SUM if links else S.FIELD_IS_SUM)
        self.sum.setChecked(bool(old and old.sum))
        self.sum.setToolTip(S.FIELD_LINK_SUM_TIP if links else S.FIELD_SUM_TIP)
        if sums:
            form.addRow("", self.sum)
        else:
            self.sum.hide()
        self.number.toggled.connect(lambda _on: self._sum_state())
        self._sum_state()
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)
        fit_placeholders(self)
        name_controls(self)

    def exec(self) -> int:
        """Modal to the main window only: the manual (F1, a window of its own) can still be
        scrolled and searched while this window asks (HF5-16)."""
        self.setWindowModality(Qt.WindowModality.WindowModal)
        return super().exec()

    def _sum_state(self) -> None:
        self.sum.setEnabled(self.number.isChecked())
        if not self.number.isChecked():
            self.sum.setChecked(False)

    def field(self) -> FieldDef:
        """The field of the form. Raises `TypesError`."""
        name = check_name(S.FIELD_NAME, self.name.text().strip())
        unit = self.unit.text().strip()
        if "\n" in unit:
            raise TypesError(S.FIELD_BAD_UNIT)
        number = self.number.isChecked()
        return FieldDef(name, unit, number, number and self.sum.isChecked())


class FieldsDialog(Dialog):
    """The own fields of the type `key` of `section` (`block_types` or `interface_types`) of the
    Types window `owner` (see the module). The changes go through the Types window, which shows
    what they write and asks first."""

    def __init__(self, owner: TypesDialog, section: str, key: str) -> None:
        super().__init__(S.FIELDS_TITLE.format(type=key), owner)
        self.owner = owner
        self.section = section
        self.key = key
        what = S.FIELDS_OF_BLOCKS if section == "block_types" else S.FIELDS_OF_LINKS
        self.box.addWidget(note_label(S.FIELDS_NOTE.format(what=what)))
        self.table = QTableWidget(0, len(S.FIELDS_COLUMNS))
        self.table.setHorizontalHeaderLabels(list(S.FIELDS_COLUMNS))
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setAccessibleName(S.FIELDS_TABLE)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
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
        self.resize(560, 340)
        name_controls(self)

    # ---- showing -----------------------------------------------------------------------------
    def fields(self) -> tuple[FieldDef, ...]:
        x = item(self.owner.types, self.section, self.key)
        return x.fields if isinstance(x, (BlockType, InterfaceType)) else ()

    def fill(self, select: str | None = None) -> None:
        defs = self.fields()
        refill_rows(self.table, len(defs))  # not read from the fill before (A11Y3-03)
        for r, f in enumerate(defs):
            kind = S.FIELD_KIND_NUMBER if f.number else S.FIELD_KIND_TEXT
            cells = (f.name, f.unit, kind, S.YES if f.sum else "")
            for c, text in enumerate(cells):
                cell = QTableWidgetItem(text)
                cell.setFlags(cell.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.table.setItem(r, c, cell)
            if f.name == select:
                self.table.selectRow(r)
        self.table.resizeColumnsToContents()
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)

    def selected(self) -> FieldDef | None:
        row = self.table.currentRow()
        defs = self.fields()
        return defs[row] if 0 <= row < len(defs) else None

    # ---- asking (tests replace these) ----------------------------------------------------------
    def ask_field(self, old: FieldDef | None) -> FieldDef | None:
        """The field of the form (None: cancelled). Raises `TypesError`."""
        form = FieldForm(old, self, links=self.section == "interface_types")
        if form.exec() != QDialog.DialogCode.Accepted:
            return None
        return form.field()

    def ask_text(self, title: str, label: str, now: str = "") -> str | None:
        text, ok = QInputDialog.getText(self, title, label, QLineEdit.EchoMode.Normal, now)
        return text.strip() if ok and text.strip() else None

    def ask_scope(self, name: str, others: list[str]) -> bool | None:
        """Whether a change of the field `name` acts on this type only (False, the default) or
        on the other types `others` that have a field of that name too (True); None: cancelled
        (HF3-08)."""
        box = MessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle(S.FIELD_SCOPE_TITLE)
        box.setText(S.FIELD_SCOPE_TEXT.format(name=name, type=self.key, n=len(others)))
        box.setInformativeText(", ".join(others))
        one = box.addButton(S.FIELD_SCOPE_ONE, QMessageBox.ButtonRole.AcceptRole)
        every = box.addButton(
            S.FIELD_SCOPE_ALL.format(name=name), QMessageBox.ButtonRole.AcceptRole
        )
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(one)
        name_controls(box)
        box.exec()
        clicked = box.clickedButton()
        return False if clicked is one else True if clicked is every else None

    def _scope(self, name: str) -> bool | None:
        """`ask_scope` when other types have a field `name`; else False (this type only)."""
        others = types_edit.same_field_types(self.owner.types, self.section, self.key, name)
        if not others:
            return False
        every = self.ask_scope(name, others)
        if every is None:
            self.outcome.setText(S.TYPES_CANCELLED)
        return every

    def ask_drop(self, name: str, used: list[str]) -> bool:
        """Whether the values of the field `name` (in `used`) go with it."""
        box = MessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle(S.FIELD_REMOVE_TITLE)
        box.setText(S.FIELD_DROP_TEXT.format(name=name, n=len(used)))
        box.setInformativeText("\n".join(used))
        go = box.addButton(S.FIELD_DROP, QMessageBox.ButtonRole.DestructiveRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(QMessageBox.StandardButton.Cancel)
        name_controls(box)
        box.exec()
        return box.clickedButton() is go

    # ---- the changes -------------------------------------------------------------------------
    def _run(self, make: object, select: str | None) -> bool:
        done = self.owner._run(make, self.key)
        self.outcome.setText(self.owner.outcome.text())
        self.fill(select)
        return done

    def _set(self, defs: list[FieldDef], select: str) -> bool:
        try:
            types = with_fields(self.owner.types, self.section, self.key, defs)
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
        if new == old:
            self.outcome.setText(S.TYPES_NOTHING)
            return False
        every = self._scope(old.name)
        if every is None:
            return False
        owner, section, key = self.owner, self.section, self.key
        return self._run(
            lambda: types_edit.plan_field_change(
                owner.folder, owner.config_dir, section, key, new, all_types=every
            ),
            old.name,
        )

    def rename(self) -> bool:
        old = self.selected()
        if old is None:
            self.outcome.setText(S.TYPES_CHOOSE)
            return False
        new = self.ask_text(
            S.FIELD_RENAME_TITLE, S.FIELD_RENAME_TEXT.format(name=old.name), old.name
        )
        if new is None or new == old.name:
            return False
        every = self._scope(old.name)
        if every is None:
            return False
        owner, section, key = self.owner, self.section, self.key
        return self._run(
            lambda: types_edit.plan_field_rename(
                owner.folder, owner.config_dir, section, key, old.name, new, all_types=every
            ),
            new,
        )

    def remove(self) -> bool:
        old = self.selected()
        if old is None:
            self.outcome.setText(S.TYPES_CHOOSE)
            return False
        owner, section, key = self.owner, self.section, self.key
        used = types_edit.field_uses(owner.folder, owner.config_dir, section, key, old.name)
        if used and not self.ask_drop(old.name, used):
            self.outcome.setText(S.TYPES_CANCELLED)
            return False
        return self._run(
            lambda: types_edit.plan_field_remove(
                owner.folder, owner.config_dir, section, key, old.name, drop_values=bool(used)
            ),
            None,
        )


class TypeBox(QComboBox):
    """The Type choice of a block or a link: an arrow key opens its list instead of changing the
    type at once, and the wheel changes nothing while the box has no focus (HF6-09). After Enter
    on the canvas, the name and Tab, the arrow keys meant to move the block changed its planned
    type without a word."""

    STEPS = (
        Qt.Key.Key_Up,
        Qt.Key.Key_Down,
        Qt.Key.Key_Left,
        Qt.Key.Key_Right,
        Qt.Key.Key_PageUp,
        Qt.Key.Key_PageDown,
        Qt.Key.Key_Home,
        Qt.Key.Key_End,
    )

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802 (Qt)
        if event.key() in self.STEPS and not event.modifiers():
            if event.key() in (Qt.Key.Key_Up, Qt.Key.Key_Down):
                self.showPopup()  # the list: the person sees the types and picks one
            event.accept()
            return
        super().keyPressEvent(event)

    def wheelEvent(self, event: QWheelEvent) -> None:  # noqa: N802 (Qt)
        if not self.hasFocus():
            event.ignore()  # the Properties scroll; the type stays
            return
        super().wheelEvent(event)
