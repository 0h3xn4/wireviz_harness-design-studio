# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The window **Pins of OBC…** of the System tab (roadmap R155): every pin of each connector of
the device of a block and where it goes through all harnesses of the folder (`hds.device_pins`).

One row per pin and harness connector on it: connector, pin, signal, harness, wire, far end
(with the joints and the harnesses passed through inline pairs), or `free`, `spare`, `pins not
known`. A filter field narrows the rows (all of its words, any order and case, as Go to…). Up
and Down in the field choose a row and say it; Enter (in the field or the list) or a double click
opens the harness of the row on the Harness tab with its wire selected, and the window stays open
for the next pin. A row without a harness says that there is nothing to open. **Export…** writes
the rows shown as `.ods`, `.csv` or `.tsv` (R171): with a filter only those, and the title line of
the file names the filter, so that a filtered list is never handed on as the whole pin-out.

For a screen reader the list has a name and each row reads as one sentence (`J4 pin 3, CAN_H:
W101.yml P1 (Flatsat), wire W1:2, far end ...`), as the findings of Check do (A11Y-19). The window
only reads: it changes no file."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from pathlib import Path

from PySide6.QtCore import (
    QEvent,
    QModelIndex,
    QObject,
    QPersistentModelIndex,
    QRect,
    QSize,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import QFontMetrics, QHideEvent, QKeyEvent
from PySide6.QtWidgets import (
    QDialogButtonBox,
    QFileDialog,
    QHeaderView,
    QLineEdit,
    QPushButton,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTreeWidget,
    QTreeWidgetItem,
    QWidget,
)

from hds.device_pins import (
    EXPORT_SUFFIXES,
    DevicePin,
    device_pins_file_name,
    device_pins_title,
    write_device_pins,
)
from hds.gui import strings as S
from hds.gui.a11y import TypedCount, announce, tab_readable, wrapped_tip
from hds.gui.dialogs import Dialog, frameless_box, note_label


class WrapDelegate(QStyledItemDelegate):
    """The cells of one column of a tree, as tall as their text wrapped at the column width: a
    `QTreeView` asks a delegate for the height of a row with no width (VIS8-03)."""

    def __init__(self, tree: QTreeWidget) -> None:
        super().__init__(tree)
        self.tree = tree

    def sizeHint(
        self, option: QStyleOptionViewItem, index: QModelIndex | QPersistentModelIndex
    ) -> QSize:
        width = self.tree.columnWidth(index.column())
        opt = QStyleOptionViewItem(option)
        opt.rect = QRect(0, 0, width, ROW_ROOM)
        hint = super().sizeHint(opt, index)
        # the text is painted inside the 2 px item frame of the style sheet and Qt's text
        # margins, which the size of the style does not take off before it wraps: at some
        # widths the row was a line too low and the last line cut with "…" (seen on Windows
        # once the table frame became 1 px, VIS10-06)
        text = str(index.data(Qt.ItemDataRole.DisplayRole) or "")
        metrics = QFontMetrics(opt.font)
        room = QRect(0, 0, max(1, width - TEXT_ROOM), ROW_ROOM)
        lines = metrics.boundingRect(room, int(Qt.TextFlag.TextWordWrap), text).height()
        need = lines + max(0, hint.height() - metrics.height())  # the same padding above, below
        return QSize(hint.width(), max(hint.height(), need))


#: reads the rows of a device and the line above them (`hds.device_pins.device_pins_summary`)
Reader = Callable[[str], tuple[list[DevicePin], str]]
_ROW = Qt.ItemDataRole.UserRole
WATCH_MS = 2000  # how often an open window looks whether a harness changed (CHK-02)
FAR_END = 5  # the column of the far end: the longest (via a splice), it takes the free room
COLUMN_CHARS = 32  # every other column is fitted to its contents up to this many letters
ROW_ROOM = 10_000  # the height a wrapped cell may take when its height is asked
TEXT_ROOM = 12  # the item frame (2 x 2 px) and the text margins of Qt (2 x 4 px) of a cell
#: the file type picked in the save dialog -> the suffix added to a name typed without one
FILTER_SUFFIXES = dict(zip(S.DEVPINS_EXPORT_FILTER.split(";;"), EXPORT_SUFFIXES, strict=True))


def pin_matches(row: DevicePin, text: str) -> bool:
    """Whether the row holds every word of `text` (any order and case); a first word `any`
    only says to look in every column (`filter_connector`)."""
    words = row.words()
    wanted = text.casefold().split()
    if wanted[:1] == [S.DEVPINS_ANY]:
        wanted = wanted[1:]
    return all(w in words for w in wanted)


def filter_connector(rows: Sequence[DevicePin], text: str) -> str | None:
    """The connector of the device that the filter `text` names alone (`J1`, any case), or
    None. Such a filter lists the rows of that connector only: `J1` matched the far ends
    `JTAG-PROBE J1` of other connectors too, and Export wrote 23 rows as the pins of J1, 14 of
    them of other connectors (R175, CHKF-14). `any J1` looks in every column."""
    want = text.strip().casefold()
    if not want or " " in want:
        return None
    return next((r.box_connector for r in rows if r.box_connector.casefold() == want), None)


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
        self.folder: Path | None = None  # the project folder: where Export… starts
        self.rows: list[DevicePin] = []
        # the head line and the note each right after a frameless box, the head line a Tab stop
        # of its own: NVDA read both again on Tab into the filter and the list (P-W5, A11Y-106)
        self.head = tab_readable(note_label())
        self.head.setObjectName("device_pins_head")
        self.box.addWidget(frameless_box())
        self.box.addWidget(self.head)
        self.text = QLineEdit()
        self.text.setObjectName("device_pins_filter")
        self.text.setPlaceholderText(S.DEVPINS_PLACEHOLDER)
        self.text.setClearButtonEnabled(True)
        self.count_said = TypedCount(self.text)  # once typing pauses (R-A11Y-96)
        self.box.addWidget(self.text)
        self.list = QTreeWidget()
        self.list.setObjectName("device_pins_list")
        self.list.setColumnCount(len(S.DEVPINS_COLUMNS))
        self.list.setHeaderLabels(list(S.DEVPINS_COLUMNS))
        self.list.setRootIsDecorated(False)
        # a long far end (three ends via a splice) wraps onto a second line instead of ending
        # in "…" (VIS8-03): the rows are as tall as their text
        self.list.setWordWrap(True)
        self.list.setUniformRowHeights(False)
        self.list.setItemDelegateForColumn(FAR_END, WrapDelegate(self.list))
        self.list.setAlternatingRowColors(True)
        header = self.list.header()
        # Far end takes the free room, not Notes: a far end after a splice was cut while Notes
        # ("free") had room to spare (VIS8-03)
        header.setStretchLastSection(False)
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(FAR_END, QHeaderView.ResizeMode.Stretch)
        # the heights of the wrapped rows follow the width of their column
        self.relayout = QTimer(self)
        self.relayout.setSingleShot(True)
        self.relayout.setInterval(0)
        self.relayout.timeout.connect(self.list.doItemsLayout)
        header.sectionResized.connect(lambda *_: self.relayout.start())
        self.box.addWidget(frameless_box(self.list), 1)
        self.note = note_label()
        self.note.setObjectName("device_pins_note")
        self.box.addWidget(self.note)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        self.open_button = QPushButton(S.DEVPINS_OPEN)
        self.open_button.setObjectName("device_pins_open")
        self.open_button.setAutoDefault(False)
        buttons.addButton(self.open_button, QDialogButtonBox.ButtonRole.ActionRole)
        self.export_button = QPushButton(S.DEVPINS_EXPORT)
        self.export_button.setObjectName("device_pins_export")
        self.export_button.setAutoDefault(False)
        wrapped_tip(self.export_button, S.DEVPINS_EXPORT_TIP)  # VIS8-13
        self.export_button.setAccessibleName(S.DEVPINS_EXPORT.rstrip("…"))  # as it reads
        buttons.addButton(self.export_button, QDialogButtonBox.ButtonRole.ActionRole)
        self.export_button.clicked.connect(lambda: self.export())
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
        connector = filter_connector(self.rows, text)
        if connector is not None:
            return [r for r in self.rows if r.box_connector == connector]
        return [r for r in self.rows if pin_matches(r, text)]

    def _scope_note(self, found: Sequence[DevicePin]) -> str:
        """The line under the list while the filter is a connector name with rows of other
        connectors that name it too; "" else."""
        connector = filter_connector(self.rows, self.text.text())
        if connector is None:
            return ""
        others = [r for r in self.rows if r.box_connector != connector]
        more = sum(1 for r in others if pin_matches(r, connector))
        return S.DEVPINS_SCOPED.format(connector=connector, n=len(found), m=more) if more else ""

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
        cap = self.list.fontMetrics().averageCharWidth() * COLUMN_CHARS
        for column in range(self.list.columnCount()):
            if column != FAR_END:
                self.list.resizeColumnToContents(column)
                self.list.setColumnWidth(column, min(self.list.columnWidth(column), cap))
        self.note.setText((self._scope_note(found) or S.DEVPINS_HINT) if found else S.DEVPINS_NONE)
        self._update_open()
        self.export_button.setEnabled(bool(found))
        return len(found)

    def typed(self) -> int:
        """Filter again after a key and say how many rows match (as Go to…, A11Y2-05), once
        typing pauses (R-A11Y-96)."""
        n = self.search()
        if n:
            self.count_said.later(S.N_FOUND.format(n=n))
        else:
            self.count_said.cancel()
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
                if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Down, Qt.Key.Key_Up):
                    self.count_said.cancel()  # the row is said or opened instead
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

    # ---- Export… --------------------------------------------------------------------------
    def export_title(self) -> str:
        """The title line of the file: the device, the folder, how many rows of how many, and
        the filter when one applies (R171)."""
        folder = self.folder.name if self.folder is not None else ""
        connector = filter_connector(self.rows, self.text.text())
        return device_pins_title(
            self.device, folder, len(self.rows_shown()), len(self.rows), self.text.text(),
            connector or "",
        )  # fmt: skip

    def ask_export_path(self) -> Path | None:
        """The file the person names, `OBC-pins.ods` in the project folder at first (with the
        filter of the window in it, `OBC-J4-pins.ods`); a name
        typed without a known suffix gets the one of the file type picked. None: nothing
        chosen, or a name whose file is there already after the suffix was added (the dialog
        did not ask about that name)."""
        start = (self.folder or Path.home()) / device_pins_file_name(self.device, self.text.text())
        name, picked = QFileDialog.getSaveFileName(
            self, S.DEVPINS_EXPORT_TITLE.format(device=self.device), str(start),
            S.DEVPINS_EXPORT_FILTER,
        )  # fmt: skip
        if not name:
            self._say(S.DEVPINS_EXPORT_CANCELLED)
            return None
        path = Path(name)
        if path.suffix.lower() not in EXPORT_SUFFIXES:
            path = path.with_name(path.name + FILTER_SUFFIXES.get(picked, ".ods"))
            if path.exists():
                self._say(S.DEVPINS_EXPORT_EXISTS.format(name=path.name))
                return None
        return path

    def export(self, path: str | Path | None = None) -> Path | None:
        """Write the rows shown to `path` (None: ask) with the title line; say what was
        written, or why not. Returns the path written, or None."""
        rows = list(self.rows_shown())
        if not rows:
            return None
        target = Path(path) if path is not None else self.ask_export_path()
        if target is None:
            return None  # ask_export_path said why
        title = self.export_title()
        try:
            written = write_device_pins(rows, title, self.device, target)
        except (OSError, ValueError) as exc:
            self._say(S.DEVPINS_EXPORT_FAILED.format(name=target.name, error=exc))
            return None
        self._say(S.DEVPINS_EXPORTED.format(name=written.name, title=title))
        return written

    def _say(self, text: str) -> None:
        self.note.setText(text)
        announce(self.list if self.list.hasFocus() else self.text, text)

    def rows_shown(self) -> Sequence[DevicePin]:
        """The rows in the list now (for tests and the caller)."""
        return [r for it in self._items() if isinstance(r := it.data(0, _ROW), DevicePin)]
