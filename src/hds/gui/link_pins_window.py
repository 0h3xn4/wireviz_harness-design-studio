# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The window **Pins of IF-5…** of the System tab (roadmap R202): the as-built pin table of one
link of the block diagram, as the harnesses of the folder build it (`hds.link_pins`).

One section per model that the link needs (`Flatsat`, `EM`, `FM`, `any`), with its state in one
line, and in it one row per pair of box pins that a wire of a harness of that model joins: the
box connector and pin at the from block, the signal, the line of the interface type, the box
connector and pin at the to block, the harnesses and the wires; then the lines of the type that
no wire carries (`missing`), or `open` and `no wire yet`. The headings name the two blocks
(`PCDU connector`, `CAMERA pin`). A filter field narrows the rows (all of its words, any order
and case, as Pins of OBC…); Up and Down in the field choose a row and say it; Enter (in the field
or the list) or a double click opens the harness of the row on the Harness tab with its wire
selected, and the window stays open for the next row. **Export…** writes the rows shown as
`.ods`, `.csv` or `.tsv`: with a filter only those, and the title line of the file names it.

For a screen reader the list has a name and each row reads as one sentence (`PCDU J4 pin 1 to
CAMERA J1 pin 1, +28V_CAM, not a line of the type: W103.yml (Flatsat), wire W1:1.`), with the
model first when the link has several. The head line and the note each come right after a
frameless box, so that NVDA leaves them out of the dialog text that it reads again on some Tab
moves (P-W5, A11Y-106: about 50 words twice per round of Tab); the head line is a Tab stop of
its own. The hint is not said again when the note goes back to it after a filter that matched
nothing (A11Y-109), and Enter names the wire to be selected in the line said first (A11Y-108).
The window follows a saved harness, as Pins of OBC… does. It only reads: it changes no file."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, Qt, QTimer, Signal
from PySide6.QtGui import QHideEvent, QKeyEvent
from PySide6.QtWidgets import (
    QDialogButtonBox,
    QFileDialog,
    QHeaderView,
    QLineEdit,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QWidget,
)

from hds.gui import strings as S
from hds.gui.a11y import TypedCount, announce, plural, tab_readable, wrapped_tip
from hds.gui.dialogs import Dialog, NoteLabel, frameless_box, note_label
from hds.link_pins import (
    EXPORT_SUFFIXES,
    LinkPin,
    LinkPins,
    link_pins_file_name,
    link_pins_title,
    write_link_pins,
)

#: reads the pins of a link and the line above them: (None, why) when they cannot be listed
Reader = Callable[[str], tuple[LinkPins | None, str]]
_ROW = Qt.ItemDataRole.UserRole
WATCH_MS = 2000  # how often an open window looks whether a harness changed (as Pins of OBC…)
# a reading of the pins again is said when it still runs after this long (LAG3-09, as TypedCount)
READING_SAID_AFTER_MS = 500
COLUMN_CHARS = 28  # every column is fitted to its contents up to this many letters
#: the file type picked in the save dialog -> the suffix added to a name typed without one
FILTER_SUFFIXES = dict(zip(S.DEVPINS_EXPORT_FILTER.split(";;"), EXPORT_SUFFIXES, strict=True))


def row_matches(row: LinkPin, text: str) -> bool:
    """Whether the row holds every word of `text` (any order and case)."""
    words = row.words()
    return all(w in words for w in text.casefold().split())


class LinkPinsWindow(Dialog):
    """Pins of a link (see the module). `reader` gives the pins of a link; `open_requested`
    asks to open a harness (its file name) with the items selected (`hds.gui.commands` ids)."""

    NAME = "link_pins"
    open_requested = Signal(str, list)

    def __init__(
        self,
        reader: Reader,
        parent: QWidget | None = None,
        ready: Callable[[str], bool] | None = None,
    ) -> None:
        super().__init__(S.LINKPINS_WINDOW.format(iid=""), parent)
        self.setObjectName(self.NAME)
        self.reader = reader
        # whether `reader` answers at once; False: it reads in a worker and calls `follow`
        # again when it is done (CHKH-11). None: it always answers at once
        self.ready = ready
        self.watch = QTimer(self)
        self.watch.setInterval(WATCH_MS)
        self.watch.timeout.connect(lambda: self.follow())
        self.iid = ""
        self.folder: Path | None = None  # the project folder: where Export… starts
        self.pins: LinkPins | None = None
        self.head = tab_readable(note_label())  # a Tab stop of its own (A11Y-106)
        self.head.setObjectName("link_pins_head")
        self.box.addWidget(frameless_box())  # the head line comes right after a box (P-W5)
        self.box.addWidget(self.head)
        self.text = QLineEdit()
        self.text.setObjectName("link_pins_filter")
        self.text.setPlaceholderText(S.LINKPINS_PLACEHOLDER)
        self.text.setClearButtonEnabled(True)
        self.count_said = TypedCount(self.text)  # once typing pauses (R-A11Y-96)
        self.box.addWidget(self.text)
        self.list = QTreeWidget()
        self.list.setObjectName("link_pins_list")
        self.list.setColumnCount(len(S.LINKPINS_COLUMNS))
        self.list.setRootIsDecorated(False)
        self.list.setItemsExpandable(False)
        self.list.setAlternatingRowColors(True)
        header = self.list.header()
        header.setStretchLastSection(True)
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.box.addWidget(frameless_box(self.list), 1)  # the note comes right after a box (P-W5)
        self.note = note_label()
        self.note.setObjectName("link_pins_note")
        self.box.addWidget(self.note)
        # shown while a saved harness is read again in a worker: the rows may be old (CHKH-11)
        self.reading = NoteLabel()
        self.reading.setObjectName("link_pins_reading")
        # said by the window, once a reading takes long (`_say_reading`): the label said it too,
        # so NVDA spoke it twice, also of a reading of 20 ms (LAG3-09)
        self.reading.say = False
        self.box.addWidget(self.reading)
        self._reading_said = False  # the reading line was said: its end is said too
        self._reading_notice = QTimer(self)
        self._reading_notice.setSingleShot(True)
        self._reading_notice.setInterval(READING_SAID_AFTER_MS)
        self._reading_notice.timeout.connect(self._say_reading)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        self.open_button = QPushButton(S.DEVPINS_OPEN)
        self.open_button.setObjectName("link_pins_open")
        self.open_button.setAutoDefault(False)
        buttons.addButton(self.open_button, QDialogButtonBox.ButtonRole.ActionRole)
        self.export_button = QPushButton(S.DEVPINS_EXPORT)
        self.export_button.setObjectName("link_pins_export")
        self.export_button.setAutoDefault(False)
        wrapped_tip(self.export_button, S.DEVPINS_EXPORT_TIP)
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
        width = self.fontMetrics().averageCharWidth() * 140
        height = width // 2
        if (screen := self.screen()) is not None:
            room = screen.availableGeometry()
            width, height = min(width, room.width() * 7 // 8), min(height, room.height() * 3 // 4)
        self.resize(width, height)

    # ---- showing --------------------------------------------------------------------------
    def show_link(self, iid: str) -> None:
        """Read the pins of the link `iid` and show them (the filter is kept for the same link
        and cleared for another)."""
        if iid != self.iid:
            self.text.blockSignals(True)
            self.text.clear()
            self.text.blockSignals(False)
        self.iid = iid
        self.setWindowTitle(S.LINKPINS_WINDOW.format(iid=iid))
        self.text.setAccessibleName(S.LINKPINS_FILTER.format(iid=iid))
        self.list.setAccessibleName(S.LINKPINS_TABLE.format(iid=iid))
        self.read_again()

    def read_again(self) -> None:
        """Read the pins again (a harness may have been saved since) and keep the selected
        row when it is still there."""
        keep = self.current_row()
        self.reading.clear()  # read now: the rows are those of the harnesses as they are
        self.pins, head = self.reader(self.iid)
        self.head.setText(head)
        self._headings()
        self.search(keep)

    def _headings(self) -> None:
        i = self.pins.interface if self.pins is not None else None
        a, b = (i.from_block, i.to_block) if i is not None else ("From", "To")
        self.list.setHeaderLabels([c.format(a=a, b=b) for c in S.LINKPINS_COLUMNS])

    def all_rows(self) -> tuple[LinkPin, ...]:
        return self.pins.rows if self.pins is not None else ()

    def search(self, keep: LinkPin | None = None) -> int:
        """List the rows that hold the words of the filter, under the line of their model.
        Returns how many rows."""
        self.list.clear()
        text = self.text.text()
        current: QTreeWidgetItem | None = None
        shown = 0
        pins = self.pins
        for section in pins.sections if pins is not None else ():
            rows = [r for r in section.rows if row_matches(r, text)]
            if not rows:
                continue
            head = QTreeWidgetItem([section.text(pins.lines if pins is not None else ())])
            head.setFlags(Qt.ItemFlag.ItemIsEnabled)  # a section line is not chosen
            font = head.font(0)
            font.setBold(True)
            head.setFont(0, font)
            self.list.addTopLevelItem(head)
            head.setFirstColumnSpanned(True)
            for row in rows:
                item = QTreeWidgetItem(list(row.cells()))
                item.setData(0, _ROW, row)
                sentence = row.sentence(pins.interface, pins.several) if pins else ""
                item.setData(0, Qt.ItemDataRole.AccessibleTextRole, sentence)
                for column in (2, 6, 7, 8):  # the long ones: whole in the tooltip
                    if item.text(column):
                        item.setToolTip(column, item.text(column))
                head.addChild(item)
                shown += 1
                if current is None and keep is not None and row == keep:
                    current = item
            head.setExpanded(True)
        items = self._items()
        if current is None and items:
            current = items[0]
        if current is not None:
            self.list.setCurrentItem(current)
            self.list.scrollToItem(current)
        cap = self.list.fontMetrics().averageCharWidth() * COLUMN_CHARS
        for column in range(self.list.columnCount() - 1):
            self.list.resizeColumnToContents(column)
            self.list.setColumnWidth(column, min(self.list.columnWidth(column), cap))
        note = self.note
        if isinstance(note, NoteLabel):  # the hint again is not said: the count follows (A11Y-109)
            note.say = not shown
        note.setText(S.LINKPINS_HINT if shown else S.LINKPINS_NONE)
        if isinstance(note, NoteLabel):
            note.say = True
        if pins is None:
            note.setText("")
        self._update_open()
        self.export_button.setEnabled(bool(shown))
        return shown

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
        """Read the pins again when a harness or the diagram changed since they were read: an
        old pin must never stay on the screen (as CHK-02). Returns whether it read again."""
        if not self.iid or not self.isVisible():
            return False
        if self.ready is not None and not self.ready(self.iid):
            if self.reading.text() != S.LINKPINS_READING:  # said once, not at each look (CHKI-03)
                self.reading.setText(S.LINKPINS_READING)  # the worker calls follow when done
                self._reading_notice.start()  # said when the reading takes long (LAG3-09)
            return False
        self.reading.clear()
        pins, head = self.reader(self.iid)
        if pins == self.pins and head == self.head.text():
            self._reading_done()
            return False  # the list, its selection and its scroll stay as they are
        self.read_again()
        self._reading_done()
        return True

    def _spoken_here(self) -> QWidget:
        return self.list if self.list.hasFocus() else self.text

    def _say_reading(self) -> None:
        """Say the reading line when the reading still runs `READING_SAID_AFTER_MS` after it
        began: a quick one ends before anyone could act on old rows (LAG3-09)."""
        if self.reading.text() == S.LINKPINS_READING and self.isVisible():
            announce(self._spoken_here(), S.LINKPINS_READING)
            self._reading_said = True

    def _reading_done(self) -> None:
        """The pins are read again: a reading that was said says that the rows are new."""
        self._reading_notice.stop()
        if self._reading_said:
            self._reading_said = False
            rows = plural(len(self.rows_shown()), "row")
            announce(self._spoken_here(), S.LINKPINS_READ_DONE.format(rows=rows))

    def changeEvent(self, event: QEvent) -> None:
        super().changeEvent(event)
        if event.type() == QEvent.Type.ActivationChange and self.isActiveWindow():
            self.follow()

    def hideEvent(self, event: QHideEvent) -> None:
        self.watch.stop()
        super().hideEvent(event)

    # ---- the rows -------------------------------------------------------------------------
    def current_row(self) -> LinkPin | None:
        item = self.list.currentItem()
        row = item.data(0, _ROW) if item is not None else None
        return row if isinstance(row, LinkPin) else None

    def _items(self) -> list[QTreeWidgetItem]:
        """The row items (not the section lines), in order."""
        out: list[QTreeWidgetItem] = []
        for i in range(self.list.topLevelItemCount()):
            head = self.list.topLevelItem(i)
            if head is not None:
                out += [c for k in range(head.childCount()) if (c := head.child(k)) is not None]
        return out

    def rows_shown(self) -> Sequence[LinkPin]:
        """The rows in the list now (for Export…, the tests and the caller)."""
        return [r for it in self._items() if isinstance(r := it.data(0, _ROW), LinkPin)]

    def _update_open(self) -> None:
        row = self.current_row()
        self.open_button.setEnabled(row is not None and bool(row.harness))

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
        if item is not None and isinstance(item.data(0, _ROW), LinkPin):
            self.list.setCurrentItem(item)
        return self.open_current()

    def open_current(self) -> bool:
        """Ask to open the harness of the selected row with its wires selected (the harness
        alone for a missing line or a harness with no wire yet); a model that no harness builds
        says so. False when nothing was asked."""
        row = self.current_row()
        if row is None:
            return False
        if not row.harness:  # only a model that no harness builds (`open`) has none
            self._say(S.LINKPINS_NO_HARNESS.format(iid=self.iid, model=row.model))
            return False
        words = {"harness": row.harness, "iid": self.iid, "model": row.model}
        wires = ", ".join(w for w in row.wires if ":" in w)  # said first: A11Y-108
        if wires:
            self.note.setText(S.LINKPINS_OPENING_WIRE.format(wires=wires, **words))
        else:
            self.note.setText(S.LINKPINS_OPENING.format(**words))
        self.open_requested.emit(row.harness, list(row.items()))
        return True

    # ---- Export… --------------------------------------------------------------------------
    def export_title(self) -> str:
        """The title line of the file: the link, the folder, how many rows of how many, and
        the filter when one applies."""
        folder = self.folder.name if self.folder is not None else ""
        if self.pins is None:
            return ""
        shown, total = len(self.rows_shown()), len(self.all_rows())
        return link_pins_title(self.pins, folder, shown, total, self.text.text())

    def ask_export_path(self) -> Path | None:
        """The file the person names, `IF-5-pins.ods` in the project folder at first (with the
        filter of the window in it, `IF-5-GND-pins.ods`); a name typed without a known suffix
        gets the one of the file type picked. None: nothing chosen, or a name whose file is
        there already after the suffix was added (the dialog did not ask about that name)."""
        start = (self.folder or Path.home()) / link_pins_file_name(self.iid, self.text.text())
        name, picked = QFileDialog.getSaveFileName(
            self, S.LINKPINS_EXPORT_TITLE.format(iid=self.iid), str(start),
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
        self.follow()  # a harness changed since the last look: the rows of now (CHKI-03)
        rows = list(self.rows_shown())
        if not rows or self.pins is None:
            return None
        if self.reading.text():  # the rows shown may be old: not on a bench sheet (CHKI-03)
            self._say(S.LINKPINS_EXPORT_WAIT)
            return None
        target = Path(path) if path is not None else self.ask_export_path()
        if target is None:
            return None  # ask_export_path said why
        title = self.export_title()
        try:
            written = write_link_pins(self.pins, rows, title, target)
        except (OSError, ValueError) as exc:
            self._say(S.DEVPINS_EXPORT_FAILED.format(name=target.name, error=exc))
            return None
        self._say(S.DEVPINS_EXPORTED.format(name=written.name, title=title))
        return written

    def _say(self, text: str) -> None:
        self.note.setText(text)
        announce(self.list if self.list.hasFocus() else self.text, text)
