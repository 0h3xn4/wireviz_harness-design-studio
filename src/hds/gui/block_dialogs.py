# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The small windows of the block diagram editor (`hds.gui.block_editor`) that ask before a
larger change: *Add copies…* (redundant copies of a block, roadmap R38). Each one only asks and
shows what will happen; the change itself is an edit of `hds.block_edit`, one undo step."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from hds import block_edit
from hds.blocks import BlocksError, Diagram
from hds.gui import strings as S
from hds.gui.a11y import name_controls
from hds.gui.dialogs import note_label
from hds.gui.theme import mark


class CopiesDialog(QDialog):
    """Add copies… of a block (R38, 5.3 REQ-EDIT-03): the number of copies, the name pattern
    of the first and of the next ones (5.3 defaults, editable), the names that this gives, and
    each link of the block with a tick (all ticked). A name that cannot be used is said under
    the names, and Add stays off until it is put right."""

    def __init__(self, diagram: Diagram, block: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(S.BLK_COPIES_TITLE.format(block=block))
        self.diagram = diagram
        self.block = block
        box = QVBoxLayout(self)
        box.addWidget(note_label(S.BLK_COPIES_INTRO.format(block=block)))
        form = QFormLayout()
        self.count = QSpinBox()
        self.count.setRange(1, block_edit.MAX_COPIES)
        self.count.setValue(1)
        form.addRow(S.BLK_COPIES_COUNT, self.count)
        self.first = QLineEdit(block_edit.FIRST_COPY)
        self.first.setToolTip(S.BLK_COPIES_PATTERN_TIP)
        form.addRow(S.BLK_COPIES_FIRST, self.first)
        self.following = QLineEdit(block_edit.NEXT_COPY)
        self.following.setToolTip(S.BLK_COPIES_PATTERN_TIP)
        form.addRow(S.BLK_COPIES_NEXT, self.following)
        box.addLayout(form)
        self.preview = QLabel()
        self.preview.setWordWrap(True)
        box.addWidget(self.preview)
        self.problem = QLabel()
        self.problem.setWordWrap(True)
        mark(self.problem, "warning")
        box.addWidget(self.problem)
        heading = QLabel(S.BLK_COPIES_LINKS)
        heading.setProperty("heading", True)
        box.addWidget(heading)
        self.ticks: dict[str, QCheckBox] = {}
        for iface in diagram.interfaces_of(block):
            other = iface.other(block)
            text = S.BLK_COPIES_LINK_TO if iface.from_block == block else S.BLK_COPIES_LINK_FROM
            tick = QCheckBox(
                text.format(
                    id=iface.id,
                    name=f"{iface.name} " if iface.name else "",
                    type=iface.type,
                    other=other,
                )
            )
            tick.setChecked(True)
            self.ticks[iface.id] = tick
            box.addWidget(tick)
        if not self.ticks:
            box.addWidget(note_label(S.BLK_COPIES_NO_LINKS.format(block=block)))
        self.note = note_label(S.BLK_COPIES_NOT_COPIED)
        box.addWidget(self.note)
        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        ok = self.buttons.button(QDialogButtonBox.StandardButton.Ok)
        if ok is not None:
            ok.setText(S.BLK_COPIES_ADD)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        box.addWidget(self.buttons)
        self.count.valueChanged.connect(lambda _v: self._update())
        self.first.textChanged.connect(lambda _t: self._update())
        self.following.textChanged.connect(lambda _t: self._update())
        self._names: list[str] = []
        self._update()
        name_controls(self)

    def _update(self) -> None:
        self.following.setEnabled(self.count.value() > 1)
        try:
            self._names = block_edit.copy_names(
                self.diagram,
                self.block,
                self.count.value(),
                self.first.text(),
                self.following.text(),
            )
            error = ""
        except BlocksError as exc:
            self._names = []
            error = str(exc)
        self.preview.setText(
            S.BLK_COPIES_NAMES.format(names=", ".join(self._names)) if self._names else ""
        )
        self.preview.setVisible(bool(self._names))
        self.problem.setText(error)
        self.problem.setVisible(bool(error))
        ok = self.buttons.button(QDialogButtonBox.StandardButton.Ok)
        if ok is not None:
            ok.setEnabled(bool(self._names))

    def names(self) -> list[str]:
        """The names of the copies (empty: a name cannot be used)."""
        return list(self._names)

    def links(self) -> list[str]:
        """The ids of the ticked links of the block, in the order of the file."""
        return [iid for iid, tick in self.ticks.items() if tick.isChecked()]
