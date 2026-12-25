# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The window **Pins of OBC…** of the System tab (roadmap R155): every pin of each connector of
the device of a block and where it goes through all harnesses of the folder (`hds.device_pins`).

One row per pin and harness connector on it: connector, pin, signal, harness, wire, far end
(with the joints and the harnesses passed through inline pairs), or `free`, `spare`, `pins not
known`. A filter field narrows the rows (all of its words, any order and case, as Go to…). Up
and Down in the field choose a row and say it; Enter (in the field or the list) or a double click
opens the harness of the row on the Harness tab with its wire selected, and the window stays open
for the next pin. A row without a harness says that there is nothing to open.

For a screen reader the list has a name and each row reads as one sentence (`J4 pin 3, CAN_H:
W101.yml P1 (Flatsat), wire W1:2, far end ...`), as the findings of Check do (A11Y-19). The window
only reads: it changes no file."""

from __future__ import annotations

from collections.abc import Callable, Sequence

from PySide6.QtCore import QEvent, QObject, Qt, QTimer, Signal
from PySide6.QtGui import QHideEvent, QKeyEvent
from PySide6.QtWidgets import (
    QDialogButtonBox,
    QHeaderView,
    QLineEdit,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QWidget,
)

from hds.device_pins import DevicePin
from hds.gui import strings as S
from hds.gui.a11y import announce
from hds.gui.dialogs import Dialog, note_label

#: reads the rows of a device and the line above them (`hds.device_pins.device_pins_summary`)
Reader = Callable[[str], tuple[list[DevicePin], str]]
_ROW = Qt.ItemDataRole.UserRole
WATCH_MS = 2000  # how often an open window looks whether a harness changed (CHK-02)


def pin_matches(row: DevicePin, text: str) -> bool:
    """Whether the row holds every word of `text` (any order and case)."""
    words = row.words()
    return all(w in words for w in text.casefold().split())


class DevicePinsWindow(Dialog):
    """Pins of a device (see the module). `reader` gives the rows of a device; `open_requested`
    asks to open a harness (its file name) with the items selected (`hds.gui.commands` ids)."""

    NAME = "device_pins"
    open_requested = Signal(str, list)

    def __init__(self, reader: Reader, parent: QWidget | None = None) -> None:
        super().__init__(S.DEVPINS_WINDOW.format(device=""), parent)
        self.setObjectName(self.NAME)
        self.reader = reader
        # the rows follow a changed harness or library: when the window comes to the front and
        # on a timer while it shows (the reader reads only what changed): CHK-02
        self.watch = QTimer(self)
        self.watch.setInterval(WATCH_MS)
        self.watch.timeout.connect(lambda: self.follow())
        self.device = ""
        self.rows: list[DevicePin] = []
        self.head = note_label()
        self.head.setObjectName("device_pins_head")
        self.box.addWidget(self.head)
        self.text = QLineEdit()
        self.text.setObjectName("device_pins_filter")
        self.text.setPlaceholderText(S.DEVPINS_PLACEHOLDER)
        self.text.setClearButtonEnabled(True)
        self.box.addWidget(self.text)
        self.list = QTreeWidget()
        self.list.setObjectName("device_pins_list")
        self.list.setColumnCount(len(S.DEVPINS_COLUMNS))
        self.list.setHeaderLabels(list(S.DEVPINS_COLUMNS))
        self.list.setRootIsDecorated(False)
        self.list.setUniformRowHeights(True)
        self.list.setAlternatingRowColors(True)
        header = self.list.header()
        header.setStretchLastSection(True)
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.box.addWidget(self.list, 1)
        self.note = note_label()
        self.note.setObjectName("device_pins_note")
        self.box.addWidget(self.note)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        self.open_button = QPushButton(S.DEVPINS_OPEN)
        self.open_button.setObjectName("device_pins_open")
        self.open_button.setAutoDefault(False)
        buttons.addButton(self.open_button, QDialogButtonBox.ButtonRole.ActionRole)
        buttons.rejected.connect(self.close)
        self.open_button.clicked.connect(lambda: self.open_current())
        self.box.addWidget(buttons)
        self.text.textChanged.connect(lambda _t: self.typed())
        self.text.installEventFilter(self)  # Up, Down and Enter act on the list
        self.list.itemActivated.connect(lambda item, _c: self.open_item(item))  # Enter, double
        self.list.currentItemChanged.connect(lambda *_: self._update_open())
        width = self.fontMetrics().averageCharWidth() * 130
        height = width // 2
        if (screen := self.screen()) is not None:
            room = screen.availableGeometry()
            width, height = min(width, room.width() * 7 // 8), min(height, room.height() * 3 // 4)
        self.resize(width, height)

    # ---- showing --------------------------------------------------------------------------
    def show_device(self, device: str, select: tuple[str, str] | None = None) -> None:
        """Read the pins of `device`, show them (the filter is kept for the same device and
        cleared for another) and select the pin `select` (box connector, pin) when given."""
        if device != self.device:
            self.text.blockSignals(True)
            self.text.clear()
            self.text.blockSignals(False)
        self.device = device
        self.setWindowTitle(S.DEVPINS_WINDOW.format(device=device))
        self.text.setAccessibleName(S.DEVPINS_FILTER.format(device=device))
        self.list.setAccessibleName(S.DEVPINS_TABLE.format(device=device))
        self.read_again(select)

    def read_again(self, select: tuple[str, str] | None = None) -> None:
        """Read the rows again (a harness may have been saved since) and keep the selected
        pin."""
        if select is None and (row := self.current_row()) is not None:
            select = (row.box_connector, row.pin)
        self.rows, head = self.reader(self.device)
        self.head.setText(head)
        if select is not None and not any(
            (r.box_connector, r.pin) == select for r in self._shown()
        ):
            self.text.blockSignals(True)
            self.text.clear()  # the pin asked for must be seen
            self.text.blockSignals(False)
        self.search(select)

    def _shown(self) -> list[DevicePin]:
        text = self.text.text()
        return [r for r in self.rows if pin_matches(r, text)]

    def search(self, select: tuple[str, str] | None = None) -> int:
        """List the rows that hold the words of the filter. Returns how many."""
        found = self._shown()
        self.list.clear()
        current: QTreeWidgetItem | None = None
        for row in found:
            item = QTreeWidgetItem(list(row.cells()))
            item.setData(0, _ROW, row)
            item.setData(0, Qt.ItemDataRole.AccessibleTextRole, row.sentence())
            for column in (2, 5, 6):  # the long ones: whole in the tooltip
                if item.text(column):
                    item.setToolTip(column, item.text(column))
            self.list.addTopLevelItem(item)
            if current is None and select is not None and (row.box_connector, row.pin) == select:
                current = item
        if current is None and self.list.topLevelItemCount():
            current = self.list.topLevelItem(0)
        if current is not None:
            self.list.setCurrentItem(current)
            self.list.scrollToItem(current)
        for column in range(self.list.columnCount() - 1):
            self.list.resizeColumnToContents(column)
            self.list.setColumnWidth(column, min(self.list.columnWidth(column), self.width() // 3))
        self.note.setText(S.DEVPINS_HINT if found else S.DEVPINS_NONE)
        self._update_open()
        return len(found)

    def typed(self) -> int:
        """Filter again after a key and say how many rows match (as Go to…, A11Y2-05)."""
        n = self.search()
        if n:
            announce(self.text, S.N_FOUND.format(n=n))
        return n

    def present(self) -> None:
        super().present()
        self.text.setFocus()
        self.watch.start()

    def follow(self) -> bool:
        """Read the rows again when a harness or the library changed since they were read (a
        saved wire, a harness moved out): the old far end or free pin must never stay on the
        screen (CHK-02). Returns whether it read again."""
        if not self.device or not self.isVisible():
            return False
        rows, head = self.reader(self.device)
        if rows == self.rows and head == self.head.text():
            return False  # the list, its selection and its scroll stay as they are
        self.read_again()
        return True

    def changeEvent(self, event: QEvent) -> None:
        super().changeEvent(event)
        if event.type() == QEvent.Type.ActivationChange and self.isActiveWindow():
            self.follow()

    def hideEvent(self, event: QHideEvent) -> None:
        self.watch.stop()
        super().hideEvent(event)

    # ---- the rows -------------------------------------------------------------------------
    def current_row(self) -> DevicePin | None:
        item = self.list.currentItem()
        row = item.data(0, _ROW) if item is not None else None
        return row if isinstance(row, DevicePin) else None

    def _items(self) -> list[QTreeWidgetItem]:
        n = self.list.topLevelItemCount()
        return [it for i in range(n) if (it := self.list.topLevelItem(i)) is not None]

    def _update_open(self) -> None:
        row = self.current_row()
        self.open_button.setEnabled(row is not None and row.wired)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if watched is self.text and isinstance(event, QKeyEvent):
            if event.type() == QEvent.Type.KeyPress:
                key = event.key()
                if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                    self.open_current()
                    return True
                if key in (Qt.Key.Key_Down, Qt.Key.Key_Up):
                    self.step(1 if key == Qt.Key.Key_Down else -1)
                    return True
        return super().eventFilter(watched, event)

    def step(self, by: int) -> str:
        """Choose the next (or the previous) row from the filter and say it with its place:
        the focus stays in the field (A11Y3-01). Returns what was said."""
        items = self._items()
        if not items:
            return ""
        now = self.list.currentItem()
        row = (items.index(now) + by) % len(items) if now in items else 0
        self.list.setCurrentItem(items[row])
        self.list.scrollToItem(items[row])
        spoken = str(items[row].data(0, Qt.ItemDataRole.AccessibleTextRole))
        text = S.ROW_OF.format(text=spoken, row=row + 1, n=len(items))
        announce(self.text, text)
        return text

    def open_item(self, item: QTreeWidgetItem | None) -> bool:
        if item is not None:
            self.list.setCurrentItem(item)
        return self.open_current()

    def open_current(self) -> bool:
        """Ask to open the harness of the selected row with its wire selected; a row without a
        harness says that there is nothing to open. False when nothing was asked."""
        row = self.current_row()
        if row is None:
            return False
        if not row.wired:
            text = S.DEVPINS_NO_HARNESS.format(place=row.place, device=row.device)
            self.note.setText(text)
            announce(self.list if self.list.hasFocus() else self.text, text)
            return False
        self.note.setText(
            S.DEVPINS_OPENING.format(harness=row.harness, place=row.place, device=row.device)
        )
        self.open_requested.emit(row.harness, list(row.items()))
        return True

    def rows_shown(self) -> Sequence[DevicePin]:
        """The rows in the list now (for tests and the caller)."""
        return [r for it in self._items() if isinstance(r := it.data(0, _ROW), DevicePin)]
