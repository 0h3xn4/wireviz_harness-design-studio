# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The question before a list is read back into the block diagram (Diagram > Import list…,
roadmap R62): the list of the changes (`hds.block_import.ListImport.lines`) first, then **Apply
changes** or **Cancel**. Nothing changes before the person has seen the list.

*Remove what the file does not list* is off when the dialog opens, so that an old copy of the
list does not take newer blocks and interfaces away; ticking it shows each removal in the list
before anything changes. *Rename and change the sidecars too* shows only when the list renames a
block that harness sidecars name (`mates_device`): on (as it opens), the block is renamed and
the sidecars with it in the same step, as the rename in the Properties does; off, the old block
stays (HF6-11). Esc is *Cancel*.

The dialog is a modal `QDialog` (`hds.gui.block_dialogs._Ask`, as New harness… and Add
copies…), not an `hds.gui.dialogs.Dialog`: those never block, and their `exec` raises, which
made Import list… fail before it showed anything (VIS2-01). The change lines wrap at the width
of the dialog, so the end of a long line (type, harness) is never hidden (VIS2-07)."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtWidgets import QCheckBox, QDialog, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget

from hds.block_import import ListImport
from hds.gui import strings as S
from hds.gui.a11y import name_controls
from hds.gui.block_dialogs import _Ask
from hds.gui.dialogs import _button_row, note_label
from hds.gui.theme import current_theme, mark

# the change lines wrap; this many average characters fit on one line before they do
LINE_CHARS = 90


class ImportListDialog(_Ask):
    """The changes of an import, with the choice to remove what the file does not list and to
    carry renames into the sidecars. `plan(remove, carry)` gives the import for the choices;
    `chosen` is the import shown now."""

    def __init__(
        self, plan: Callable[[bool, bool], ListImport], parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(S.IMPORT_LIST_TITLE)
        theme = current_theme()
        self.box = QVBoxLayout(self)
        gap = theme.space(16)
        self.box.setContentsMargins(gap, gap, gap, gap)
        self.box.setSpacing(theme.space(12))
        self.plan = plan
        self.chosen = plan(False, True)
        self.head = note_label("")
        self.box.addWidget(self.head)
        self.changes = QPlainTextEdit()
        self.changes.setObjectName("import_list_changes")
        self.changes.setReadOnly(True)
        self.changes.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.changes.setAccessibleName(S.IMPORT_LIST_CHANGES)
        chars = self.changes.fontMetrics().averageCharWidth()
        self.changes.setMinimumSize(chars * LINE_CHARS, chars * 30)
        self.box.addWidget(self.changes, 1)
        self.remove = QCheckBox(S.IMPORT_LIST_REMOVE)
        self.remove.setObjectName("import_list_remove")
        self.remove.setToolTip(S.IMPORT_LIST_REMOVE_TIP)
        self.remove.setChecked(False)
        self.remove.toggled.connect(self._replan)
        self.box.addWidget(self.remove)
        self.carry = QCheckBox(S.IMPORT_LIST_CARRY)
        self.carry.setObjectName("import_list_carry")
        self.carry.setToolTip(S.IMPORT_LIST_CARRY_TIP)
        self.carry.setChecked(True)
        self.carry.setVisible(self.chosen.files is not None)  # only when a rename needs it
        self.carry.toggled.connect(self._replan)
        self.box.addWidget(self.carry)
        self.apply_button = QPushButton(S.IMPORT_LIST_APPLY)
        mark(self.apply_button, "primary")  # the one main action of the window (VIS10-05)
        self.apply_button.setObjectName("import_list_apply")
        self.apply_button.clicked.connect(self.accept)
        cancel = QPushButton(S.CANCEL)
        cancel.clicked.connect(self.reject)
        self.box.addLayout(_button_row(self.apply_button, cancel))
        self.setModal(True)
        self._fill()
        name_controls(self)

    def _replan(self, _on: bool) -> None:
        self.chosen = self.plan(self.remove.isChecked(), self.carry.isChecked())
        self._fill()

    def _fill(self) -> None:
        r = self.chosen
        self.head.setText(S.IMPORT_LIST_HEAD.format(file=r.source.name, counts=r.counts()))
        self.changes.setPlainText("\n".join(r.lines()))
        self.apply_button.setEnabled(r.changed)
        self.apply_button.setDefault(r.changed)


def ask_import(parent: QWidget, plan: Callable[[bool, bool], ListImport]) -> ListImport | None:
    """The import to apply after the person saw its changes (None: Cancel or Esc)."""
    dialog = ImportListDialog(plan, parent)
    if dialog.exec() != QDialog.DialogCode.Accepted or not dialog.chosen.changed:
        return None
    return dialog.chosen
