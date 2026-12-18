# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The question before a list is read back into the block diagram (Diagram > Import list…,
roadmap R62): the list of the changes (`hds.block_import.ListImport.lines`) first, then **Apply
changes** or **Cancel**. Nothing changes before the person has seen the list.

*Remove what the file does not list* is off when the dialog opens, so that an old copy of the
list does not take newer blocks and interfaces away; ticking it shows each removal in the list
before anything changes. Esc is *Cancel*."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QPlainTextEdit, QPushButton, QWidget

from hds.block_import import ListImport
from hds.gui import strings as S
from hds.gui.a11y import name_controls
from hds.gui.dialogs import Dialog, _button_row, note_label


class ImportListDialog(Dialog):
    """The changes of an import, with the choice to remove what the file does not list.
    `plan(remove)` gives the import for the choice; `chosen` is the import shown now."""

    def __init__(self, plan: Callable[[bool], ListImport], parent: QWidget | None = None) -> None:
        super().__init__(S.IMPORT_LIST_TITLE, parent)
        self.plan = plan
        self.chosen = plan(False)
        self.head = note_label("")
        self.box.addWidget(self.head)
        self.changes = QPlainTextEdit()
        self.changes.setObjectName("import_list_changes")
        self.changes.setReadOnly(True)
        self.changes.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.changes.setAccessibleName(S.IMPORT_LIST_CHANGES)
        chars = self.changes.fontMetrics().averageCharWidth()
        self.changes.setMinimumSize(chars * 80, chars * 30)
        self.box.addWidget(self.changes, 1)
        self.remove = QCheckBox(S.IMPORT_LIST_REMOVE)
        self.remove.setObjectName("import_list_remove")
        self.remove.setToolTip(S.IMPORT_LIST_REMOVE_TIP)
        self.remove.setChecked(False)
        self.remove.toggled.connect(self._replan)
        self.box.addWidget(self.remove)
        self.apply_button = QPushButton(S.IMPORT_LIST_APPLY)
        self.apply_button.setObjectName("import_list_apply")
        self.apply_button.clicked.connect(self.accept)
        cancel = QPushButton(S.CANCEL)
        cancel.clicked.connect(self.reject)
        self.box.addLayout(_button_row(self.apply_button, cancel))
        self.setModal(True)
        self.setWindowModality(Qt.WindowModality.ApplicationModal)
        self._fill()
        name_controls(self)

    def _replan(self, remove: bool) -> None:
        self.chosen = self.plan(remove)
        self._fill()

    def _fill(self) -> None:
        r = self.chosen
        self.head.setText(S.IMPORT_LIST_HEAD.format(file=r.source.name, counts=r.counts()))
        self.changes.setPlainText("\n".join(r.lines()))
        self.apply_button.setEnabled(r.changed)
        self.apply_button.setDefault(r.changed)


def ask_import(parent: QWidget, plan: Callable[[bool], ListImport]) -> ListImport | None:
    """The import to apply after the person saw its changes (None: Cancel or Esc)."""
    dialog = ImportListDialog(plan, parent)
    if dialog.exec() != Dialog.DialogCode.Accepted or not dialog.chosen.changed:
        return None
    return dialog.chosen
