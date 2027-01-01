# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The small windows of the block diagram editor (`hds.gui.block_editor`) that ask before a
larger change: *Add copies…* (redundant copies of a block, roadmap R38) and *Insert subsystem…*
(a subsystem of another `system.blocks.yaml`, roadmap R39). Each one only asks and shows what
will happen; the change itself is an edit of `hds.block_edit`, one undo step."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QShowEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from hds import block_edit
from hds.blocks import BlocksError, Diagram, Interface, Problem, Subsystem
from hds.gui import strings as S
from hds.gui.a11y import name_controls
from hds.gui.dialogs import note_label
from hds.gui.theme import mark


class _Ask(QDialog):
    """A window that asks before a change of the diagram (modal, as New harness…): resizable,
    and as high as its word-wrapped texts need, up to the screen (as `hds.gui.dialogs.Dialog`:
    Qt stops at two thirds of the screen, which cuts texts off at 175 and 200 %). Modal to the
    main window only, so the manual (F1, a window of its own) can still be read (HF5-16)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setSizeGripEnabled(True)

    def exec(self) -> int:
        """Modal to the main window only: the manual (F1, a window of its own) can still be
        scrolled and searched while this window asks (HF5-16)."""
        self.setWindowModality(Qt.WindowModality.WindowModal)
        return super().exec()

    def adjustSize(self) -> None:
        super().adjustSize()
        self.fit_height()

    def fit_height(self) -> None:
        layout, screen = self.layout(), self.screen()
        if layout is None or screen is None or not layout.hasHeightForWidth():
            return
        need = layout.totalHeightForWidth(self.width())
        if need > self.height():
            room = (
                screen.availableGeometry().height() - self.frameGeometry().height() + self.height()
            )
            self.resize(self.width(), min(need, room))

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self.fit_height()

    def event(self, event: QEvent) -> bool:
        done = super().event(event)
        if event.type() == QEvent.Type.LayoutRequest and self.isVisible():
            self.fit_height()
        return done


class CopiesDialog(_Ask):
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
        # a list with a tick per link: it scrolls (a block may have many links, with long
        # names) instead of making the window wider or higher than the screen
        self.link_list = QListWidget()
        self.link_list.setAccessibleName(S.BLK_COPIES_LINKS)
        self.ticks: dict[str, QListWidgetItem] = {}
        for iface in diagram.interfaces_of(block):
            other = iface.other(block)
            text = S.BLK_COPIES_LINK_TO if iface.from_block == block else S.BLK_COPIES_LINK_FROM
            tick = QListWidgetItem(
                text.format(
                    id=iface.id,
                    name=f"{iface.name} " if iface.name else "",
                    type=iface.type,
                    other=other,
                )
            )
            tick.setToolTip(tick.text())
            tick.setFlags(tick.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            tick.setCheckState(Qt.CheckState.Checked)
            self.ticks[iface.id] = tick
            self.link_list.addItem(tick)
        if self.ticks:
            row = max(self.link_list.sizeHintForRow(0), self.fontMetrics().height())
            frame = 2 * self.link_list.frameWidth()
            self.link_list.setMinimumHeight(row * min(len(self.ticks), 6) + frame)
            box.addWidget(self.link_list, 1)
        else:
            self.link_list.hide()
            box.addWidget(note_label(S.BLK_COPIES_NO_LINKS.format(block=block)))
        self.note = note_label(S.BLK_COPIES_NOT_COPIED)
        box.addWidget(self.note)
        # off by default: a copy is not always the redundant side (R72)
        self.redundant_tick = QCheckBox(S.BLK_COPIES_REDUNDANT)
        self.redundant_tick.setToolTip(S.BLK_COPIES_REDUNDANT_TIP)
        self.redundant_tick.setVisible(bool(self.ticks))
        box.addWidget(self.redundant_tick)
        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        ok = self.buttons.button(QDialogButtonBox.StandardButton.Ok)
        if ok is not None:
            ok.setText(S.BLK_COPIES_ADD)
            mark(ok, "primary")  # the one main action of the window (VIS10-05)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        box.addWidget(self.buttons)
        self.count.valueChanged.connect(lambda _v: self._update())
        self.first.textChanged.connect(lambda _t: self._update())
        self.following.textChanged.connect(lambda _t: self._update())
        self._names: list[str] = []
        self._update()
        name_controls(self)
        # wide enough for the patterns and the link rows; the texts wrap in that width
        self.setMinimumWidth(self.fontMetrics().averageCharWidth() * 60)
        self.adjustSize()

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
        return [
            iid for iid, tick in self.ticks.items() if tick.checkState() == Qt.CheckState.Checked
        ]

    def redundant(self) -> bool:
        """True when the copied links are to be marked as redundant with the original (R72)."""
        return bool(self.ticks) and self.redundant_tick.isChecked()


def _link_text(i: Interface) -> str:
    return S.BLK_INSERT_LINK.format(
        id=i.id, name=f"{i.name} " if i.name else "", a=i.from_block, b=i.to_block
    )


INSERT_CHARS = 110  # the most width that Insert subsystem… starts with, in average characters


class InsertSubsystemDialog(_Ask):
    """Insert subsystem… (R39, 5.3 REQ-LIB-05): the subsystems of the chosen file; for the chosen
    one, each frame and block with the name it gets here (a name the diagram has is renamed,
    never merged; each name can be changed), the links it adds, the links to blocks outside it
    that are left out, the requirement IDs that are not copied, and what the check says after
    the insert. A name that cannot be used is said, and Insert stays off until it is put
    right."""

    def __init__(
        self,
        target: Diagram,
        source: Diagram,
        path: Path,
        check: Callable[[Diagram], list[Problem]],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(S.BLK_INSERT_TITLE)
        self.target = target
        self.source = source
        self.check = check
        self._before = check(target)
        self._insertion: block_edit.Insertion | None = None
        self._filling = False
        box = QVBoxLayout(self)
        # a long path wraps after a folder (a zero-width space after each separator), so it
        # never makes the window wider than the screen
        shown = str(path).replace("/", "/\u200b").replace("\\", "\\\u200b")
        box.addWidget(note_label(S.BLK_INSERT_FROM.format(path=shown)))
        form = QFormLayout()
        self.choice = QComboBox()
        self.choice.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.choice.setMinimumContentsLength(24)
        for depth, item in source.walk():
            if isinstance(item, Subsystem):
                self.choice.addItem("    " * depth + item.name, item.name)
        form.addRow(S.BLK_INSERT_SUBSYSTEM, self.choice)
        box.addLayout(form)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(list(S.BLK_INSERT_COLUMNS))
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setMinimumHeight(self.fontMetrics().height() * 6)
        # the columns scroll: long names never make the window wider than the screen
        self.table.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self.table.setAccessibleName(S.BLK_INSERT_TABLE)
        box.addWidget(self.table, 1)
        # the links, what is left out and what the check says: a list as long as the subsystem
        # has links, so it scrolls instead of growing the window past the screen
        details = QWidget()
        rows = QVBoxLayout(details)
        rows.setContentsMargins(0, 0, 0, 0)
        self.links = note_label()
        rows.addWidget(self.links)
        self.left = note_label()
        rows.addWidget(self.left)
        self.reqs = note_label()
        rows.addWidget(self.reqs)
        self.after = QLabel()
        self.after.setWordWrap(True)
        rows.addWidget(self.after)
        rows.addStretch(1)
        scroll = QScrollArea()
        scroll.setWidget(details)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setMinimumHeight(self.fontMetrics().height() * 6)
        scroll.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        box.addWidget(scroll, 1)
        self.problem = QLabel()
        self.problem.setWordWrap(True)
        mark(self.problem, "warning")
        box.addWidget(self.problem)
        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        ok = self.buttons.button(QDialogButtonBox.StandardButton.Ok)
        if ok is not None:
            ok.setText(S.BLK_INSERT_GO)
            mark(ok, "primary")  # the one main action of the window (VIS10-05)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        box.addWidget(self.buttons)
        self.choice.currentIndexChanged.connect(lambda _i: self._fill())
        self.table.itemChanged.connect(lambda _item: self._update())
        self._fill()
        name_controls(self)
        # wide enough for the four columns; the table and the lists scroll in what is left
        self.setMinimumWidth(self.fontMetrics().averageCharWidth() * 60)
        self.adjustSize()
        screen = self.screen()
        high = screen.availableGeometry().height() * 3 // 4 if screen is not None else 600
        # it starts at about 2/3 of the screen width, at most 110 characters wide: at its least
        # width the Note column and the links were cut (VIS2-20)
        wide = screen.availableGeometry().width() * 2 // 3 if screen is not None else 800
        wide = min(wide, self.fontMetrics().averageCharWidth() * INSERT_CHARS)
        self.resize(
            max(self.width(), wide),
            max(self.height(), min(high, self.fontMetrics().height() * 34)),
        )

    def subsystem(self) -> str | None:
        data = self.choice.currentData()
        return None if data is None else str(data)

    def _fill(self) -> None:
        name = self.subsystem()
        self._insertion = (
            None if name is None else block_edit.insertion(self.target, self.source, name)
        )
        ins = self._insertion
        self._filling = True
        self.table.setRowCount(0)
        if ins is not None:
            for row, item in enumerate(ins.part.items()):
                self.table.insertRow(row)
                kind = (
                    S.BLK_INSERT_KIND_SUBSYSTEM
                    if isinstance(item, Subsystem)
                    else S.BLK_INSERT_KIND_BLOCK
                )
                cells = [
                    QTableWidgetItem(item.name),
                    QTableWidgetItem(kind),
                    QTableWidgetItem(ins.renames[item.name]),
                    QTableWidgetItem(S.BLK_INSERT_RENAMED if item.name in ins.clashes else ""),
                ]
                for col, cell in enumerate(cells):
                    if col != 2:
                        cell.setFlags(cell.flags() & ~Qt.ItemFlag.ItemIsEditable)
                    self.table.setItem(row, col, cell)
            self.table.resizeColumnsToContents()
            links = ", ".join(_link_text(i) for i in ins.part.interfaces) or S.BLK_INSERT_NONE
            self.links.setText(S.BLK_INSERT_LINKS.format(links=links))
            left = ", ".join(_link_text(i) for i in ins.left_out)
            self.left.setText(
                S.BLK_INSERT_LEFT_OUT.format(subsystem=ins.subsystem, links=left) if left else ""
            )
            self.reqs.setText(S.BLK_INSERT_REQS.format(n=ins.reqs_left_out))
        self.left.setVisible(bool(self.left.text()))
        self.reqs.setVisible(ins is not None and ins.reqs_left_out > 0)
        self._filling = False
        self._update()

    def renames(self) -> dict[str, str]:
        """The name of each item here, by its name in the file (as the table shows it)."""
        out: dict[str, str] = {}
        for row in range(self.table.rowCount()):
            old, new = self.table.item(row, 0), self.table.item(row, 2)
            if old is not None and new is not None:
                out[old.text()] = new.text()
        return out

    def _update(self) -> None:
        if self._filling:
            return
        error = ""
        after: Diagram | None = None
        if self._insertion is not None:
            try:
                after = block_edit.insert_subsystem(self.target, self._insertion, self.renames())[0]
            except BlocksError as exc:
                error = str(exc)
        new = [p for p in self.check(after) if p not in self._before] if after else []
        self.after.setText(
            S.BLK_INSERT_AFTER.format(lines="\n".join(p.text() for p in new)) if new else ""
        )
        self.after.setVisible(bool(new))
        self.problem.setText(error)
        self.problem.setVisible(bool(error))
        ok = self.buttons.button(QDialogButtonBox.StandardButton.Ok)
        if ok is not None:
            ok.setEnabled(after is not None)


class PortDialog(_Ask):
    """Add port… and Edit port… of a block (System tab): the name of the port (a connector of the
    device of the block in the connector library) and the interface it serves, chosen from the
    names of the links of the block or typed (any name: the interface names are the person's).
    Edit port… also has Remove port. The window only asks; the editor writes the device."""

    REMOVE = 2  # the result of Remove port

    def __init__(
        self,
        block: str,
        device: str,
        name: str,
        interface: str | None,
        choices: list[str],
        shared: list[str],
        *,
        edit: bool = False,
        taken: tuple[str, ...] = (),
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        title = S.BLK_PORT_EDIT_TITLE if edit else S.BLK_PORT_ADD_TITLE
        self.setWindowTitle(title.format(block=block, port=name))
        self.taken = tuple(n for n in taken if n != name)
        box = QVBoxLayout(self)
        intro = S.BLK_PORT_INTRO.format(block=block, device=device)
        if shared:
            intro += " " + S.BLK_PORT_SHARED.format(blocks=", ".join(shared))
        box.addWidget(note_label(intro))
        form = QFormLayout()
        self.name = QLineEdit(name)
        self.name.setToolTip(S.BLK_PORT_NAME_TIP)
        form.addRow(S.BLK_PORT_NAME, self.name)
        self.interface = QComboBox()
        self.interface.setEditable(True)
        self.interface.addItem("")
        for c in choices:
            self.interface.addItem(c)
        self.interface.setEditText(interface or "")
        self.interface.setToolTip(S.BLK_PORT_INTERFACE_TIP)
        form.addRow(S.BLK_PORT_INTERFACE, self.interface)
        box.addLayout(form)
        self.problem = QLabel()
        self.problem.setWordWrap(True)
        mark(self.problem, "warning")
        box.addWidget(self.problem)
        box.addWidget(note_label(S.BLK_PORT_PINS))
        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        ok = self.buttons.button(QDialogButtonBox.StandardButton.Ok)
        if ok is not None:
            ok.setText(S.BLK_PORT_SAVE if edit else S.BLK_PORT_ADD)
            mark(ok, "primary")  # the one main action of the window (VIS10-05)
        if edit:
            remove = self.buttons.addButton(
                S.BLK_PORT_REMOVE, QDialogButtonBox.ButtonRole.DestructiveRole
            )
            remove.clicked.connect(lambda: self.done(self.REMOVE))
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        box.addWidget(self.buttons)
        self.name.textChanged.connect(lambda _t: self._update())
        self._update()
        name_controls(self)
        self.setMinimumWidth(self.fontMetrics().averageCharWidth() * 50)
        self.adjustSize()
        self.name.selectAll()
        self.name.setFocus()

    def _update(self) -> None:
        name = self.name.text().strip()
        error = ""
        if not name:
            error = S.BLK_PORT_NO_NAME
        elif name in self.taken:
            error = S.BLK_PORT_TAKEN.format(port=name)
        self.problem.setText(error)
        self.problem.setVisible(bool(error))
        ok = self.buttons.button(QDialogButtonBox.StandardButton.Ok)
        if ok is not None:
            ok.setEnabled(not error)

    def values(self) -> tuple[str, str]:
        """The name and the interface name as typed (spaces at the ends taken off)."""
        return self.name.text().strip(), self.interface.currentText().strip()
