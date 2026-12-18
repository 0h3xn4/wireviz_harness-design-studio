# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The small windows of the Workbench.

Every dialog is non-modal: it opens with `present()` (show, raise) and never blocks the main
window. Layouts and word wrap give the size; no dialog has a fixed size, so each one fits the
screen at 100, 125 and 150 % scale, also with long names."""

from __future__ import annotations

import getpass
import json
import time
from collections.abc import Callable, Sequence
from dataclasses import replace
from datetime import date
from pathlib import Path
from typing import Any

from PySide6.QtCore import (
    QCoreApplication,
    QEvent,
    QObject,
    QRunnable,
    QSize,
    Qt,
    QThreadPool,
    QTimer,
    Signal,
)
from PySide6.QtGui import QGuiApplication, QKeySequence, QShortcut, QShowEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QCompleter,
    QDialog,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QStyle,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from hds.drc import release_check, run_drc
from hds.drc.parts import ImportResult, import_parts
from hds.export import STEPS, ExportResult, export_harness, modified_outputs
from hds.gui import strings as S
from hds.gui.a11y import name_controls
from hds.gui.commands import EDIT_ERRORS, DocStore, conn_id
from hds.gui.icons import icon
from hds.gui.theme import current_theme, mark
from hds.library import Library, LibraryEntry, add_entry, entry_device, next_entry_name
from hds.meta import Point, Waiver
from hds.yaml_writer import HarnessDoc

# severity of a finding -> (icon, colour token); the word is in the row too, so colour is not the
# only carrier of the meaning
SEVERITY_ICONS = {
    "error": ("error", "status.critical"),
    "warning": ("warning", "status.caution"),
    "info": ("info", "status.standby"),
}

#: The height of the lowest screen that the Workbench supports (REQ-GUI-23: 1440 x 900).
SMALLEST_SCREEN_HEIGHT = 900

#: Space between two new blocks on the canvas (scene units).
BLOCK_STEP = 260.0

GETTING_STARTED = S.GETTING_STARTED


def place_new(doc: HarnessDoc, cid: str) -> None:
    """Put a new block to the right of the blocks that have a position."""
    if cid in doc.meta.layout:
        return
    xs = [p.x for k, p in doc.meta.layout.items() if k != cid]
    doc.meta.layout[cid] = Point(max(xs) + BLOCK_STEP if xs else 0.0, 0.0)


# ---- parts of a reviewed parts.json ------------------------------------------------------------
PART_KINDS = {"connector": ("connector",), "wire": ("wire", "cable")}


def parts_for(parts: dict[str, dict[str, Any]], kind: str) -> dict[str, dict[str, Any]]:
    """The parts that can be a `kind` ("connector" or "wire"): those whose category says so, and
    those with no category."""
    words = PART_KINDS.get(kind, ())
    out = {}
    for pid, rec in sorted(parts.items()):
        category = str(rec.get("category") or "").casefold()
        if not category or any(w in category for w in words):
            out[pid] = rec
    return out


def part_details(pid: str, rec: dict[str, Any] | None) -> str:
    """What a part of parts.json is, in one short text: description, maker, approval and
    ratings, as written. A value that the file does not give is "not given"; nothing is filled
    in."""
    if rec is None:
        return S.PART_NOT_LISTED.format(pid=pid)
    maker = rec.get("manufacturer") or S.NOT_GIVEN
    if rec.get("part_number"):
        maker += S.PART_NUMBER.format(number=rec["part_number"])
    approval = rec.get("approval") or S.NOT_RECORDED
    parts = [
        S.PART_WHAT.format(pid=pid, description=rec.get("description") or S.NO_DESCRIPTION),
        S.PART_MAKER.format(maker=maker),
        S.PART_APPROVAL.format(approval=approval),
    ]
    if rec.get("unverified") is True:
        parts.append(S.PART_UNVERIFIED)
    ratings = rec.get("ratings")
    if isinstance(ratings, dict) and ratings:
        rated = ", ".join(f"{k} {v}" for k, v in sorted(ratings.items()))
        parts.append(S.PART_RATINGS.format(ratings=rated))
    else:
        parts.append(S.PART_NO_RATINGS)
    return " ".join(parts)


def note_label(text: str = "") -> QLabel:
    """A label that wraps its words and whose text can be selected and copied."""
    label = QLabel(text)
    label.setWordWrap(True)
    label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    return label


FOLDER_CHARS = 40  # the width of a folder field, in characters
PLACEHOLDER_CHARS = 60  # a field is not made wider than this for its placeholder


def fit_placeholders(root: QWidget) -> None:
    """Make each text field of `root` (also the field of an editable combo box) wide enough
    for its placeholder text, up to `PLACEHOLDER_CHARS` characters: the hint ("empty: a cable
    for each wire", "such as 2 or 2026-12") was cut off in narrow dialogs (VIS-16)."""
    for edit in root.findChildren(QLineEdit):
        text = edit.placeholderText()
        if not text:
            continue
        metrics = edit.fontMetrics()
        room = current_theme().space(8) * 2 + 2 * edit.style().pixelMetric(
            QStyle.PixelMetric.PM_DefaultFrameWidth
        )
        need = min(metrics.horizontalAdvance(text), metrics.averageCharWidth() * PLACEHOLDER_CHARS)
        target: QWidget = edit
        parent = edit.parentWidget()
        if isinstance(parent, QComboBox) and parent.lineEdit() is edit:
            target = parent
            room += current_theme().space(24)  # the drop-down button
        if target.minimumWidth() < need + room:
            target.setMinimumWidth(need + room)


def fit_popup(combo: QComboBox) -> None:
    """Make the list of `combo` (and of its completer) as wide as its widest entry, at most 3/4
    of the screen, and cut a longer entry at the right: the middle of "ADCS:J1: D-sub 9, female,
    ..." was cut, which hid female/male and the pins (VIS2-08)."""
    metrics = combo.fontMetrics()
    widest = max(
        (metrics.horizontalAdvance(combo.itemText(n)) for n in range(combo.count())), default=0
    )
    room = current_theme().space(24) + combo.style().pixelMetric(
        QStyle.PixelMetric.PM_ScrollBarExtent
    )
    screen = combo.screen()
    cap = screen.availableGeometry().width() * 3 // 4 if screen is not None else widest + room
    views: list[QAbstractItemView | None] = [combo.view()]
    completer = combo.completer()
    if completer is not None:
        views.append(completer.popup())
    for view in views:
        if view is None:
            continue
        view.setTextElideMode(Qt.TextElideMode.ElideRight)
        view.setMinimumWidth(max(combo.width(), min(widest + room, cap)))


def breakable(text: str, longest: int = 16) -> str:
    """`text` with a zero-width space after `_ : - / .` in each word longer than `longest`
    characters, so that a word-wrapped label can break a long name (a 40-character connector
    ID) instead of growing wider than its panel."""

    def word(w: str) -> str:
        if len(w) <= longest:
            return w
        return "".join(c + "\u200b" if c in "_:-/." else c for c in w)

    return " ".join(word(w) for w in text.split(" "))


def _button_row(*buttons: QPushButton) -> QHBoxLayout:
    row = QHBoxLayout()
    row.setSpacing(current_theme().space(8))
    row.addStretch(1)
    for b in buttons:
        b.setAutoDefault(False)
        row.addWidget(b)
    return row


class Dialog(QDialog):
    """Base of every hds dialog: non-modal, movable and resizable. Open it with `present()`."""

    def __init__(self, title: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(False)
        self.setWindowModality(Qt.WindowModality.NonModal)
        self.setSizeGripEnabled(True)
        theme = current_theme()
        self.box = QVBoxLayout(self)
        gap = theme.space(16)
        self.box.setContentsMargins(gap, gap, gap, gap)
        self.box.setSpacing(theme.space(12))

    def present(self) -> None:
        self.show()
        self.raise_()
        self.activateWindow()

    def adjustSize(self) -> None:
        """The size of the content, as `QWidget.adjustSize`, but as high as the word-wrapped
        texts need up to the height of the screen: Qt stops at two thirds of the screen, which
        cuts texts off at a large text size (175 and 200 %)."""
        super().adjustSize()
        self.fit_height()

    def fit_height(self) -> None:
        """Make the dialog higher when its word-wrapped texts need it (up to the screen)."""
        layout = self.layout()
        screen = self.screen()
        if layout is None or screen is None or not layout.hasHeightForWidth():
            return
        need = layout.totalHeightForWidth(self.width())
        if need > self.height():
            room = (
                screen.availableGeometry().height() - self.frameGeometry().height() + self.height()
            )
            self.resize(self.width(), min(need, room))

    def showEvent(self, event: QShowEvent) -> None:
        name_controls(self)  # the controls made since the last time have a name too
        fit_placeholders(self)
        super().showEvent(event)
        self.fit_height()

    def event(self, event: QEvent) -> bool:
        """After a text changed (a result, a state line), the dialog grows to show all of it:
        the export result lost its last lines when the folder state appeared after it (VIS-06)."""
        done = super().event(event)
        if event.type() == QEvent.Type.LayoutRequest and self.isVisible():
            self.fit_height()
        return done

    def exec(self) -> int:
        raise RuntimeError(S.NO_BLOCKING)


def _fade(tree: QTreeWidget) -> QGraphicsOpacityEffect:
    """The effect that greys an old list (off at first). It is on the viewport, not on the tree:
    on the tree it turned the column header into a dark grey block (VIS-07)."""
    fade = QGraphicsOpacityEffect(tree.viewport())
    fade.setOpacity(0.4)
    fade.setEnabled(False)
    tree.viewport().setGraphicsEffect(fade)
    return fade


class _TextArea(QScrollArea):
    """The scroll area of a `TextDialog`: as wide as its text label wants and as high as the
    word-wrapped text needs, up to the height of the screen. A vertical scroll bar shows only
    when the screen is too low for the text (a large text size, such as 200 %)."""

    def __init__(self, label: QLabel) -> None:
        super().__init__()
        self.label = label
        self.setWidget(label)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        bar = self.verticalScrollBar().sizeHint().width()
        self.setMinimumWidth(label.minimumWidth() + bar)

    def sizeHint(self) -> QSize:
        label = self.label
        width = self.minimumWidth()
        need = label.heightForWidth(label.minimumWidth()) + 2 * self.frameWidth()
        # the rest of the dialog needs room too, on this screen and on the lowest screen that
        # the Workbench supports (1440 x 900, REQ-GUI-23)
        room = SMALLEST_SCREEN_HEIGHT
        screen = self.screen()
        if screen is not None:
            room = min(room, screen.availableGeometry().height())
        return QSize(width, min(need, room * 3 // 4))

    def minimumSizeHint(self) -> QSize:
        return QSize(self.minimumWidth(), self.label.fontMetrics().height() * 4)


class TextDialog(Dialog):
    """A short text (Getting started, About). The text scrolls when the screen is too low for it."""

    def __init__(
        self,
        title: str,
        text: str,
        parent: QWidget | None = None,
        buttons: Sequence[QPushButton] = (),
    ) -> None:
        super().__init__(title, parent)
        self.text = note_label(text)
        # plain text: Qt shows no HTML, so the text cannot load an image or open a link
        self.text.setTextFormat(Qt.TextFormat.PlainText)
        self.text.setOpenExternalLinks(False)
        # a line of about 70 characters; a width in characters follows the font and the scale
        self.text.setMinimumWidth(self.text.fontMetrics().averageCharWidth() * 70)
        self.area = _TextArea(self.text)
        self.box.addWidget(self.area, 1)
        close = QPushButton(S.CLOSE)
        close.clicked.connect(self.close)
        self.box.addLayout(_button_row(*buttons, close))  # `buttons`: before Close

    def fit_height(self) -> None:
        """As high as the text needs (the size hint of the scroll area), up to the screen."""
        layout = self.layout()
        screen = self.screen()
        if layout is None or screen is None:
            return
        need = layout.sizeHint().height()
        if need > self.height():
            room = (
                screen.availableGeometry().height() - self.frameGeometry().height() + self.height()
            )
            self.resize(self.width(), min(need, room))


def about_text() -> str:
    import hds
    import wireviz

    return S.ABOUT.format(version=hds.__version__, wireviz=wireviz.__version__)


# ---- add a connector ----------------------------------------------------------------------------
class AddConnectorDialog(Dialog):
    """From library (a connector of the connector library, `hds.library`), name, pins (`8`,
    `1-8`, `A1-A8`, `1, 2, GND`), type, subtype and, when a reviewed `parts.json` is loaded, the
    part (the sidecar `part_id`). "Add" adds one connector in one undo step; the dialog stays
    open for the next one.

    From library is the first row, so that the toolbar button leads to the library too: an
    entry fills the pins, type and subtype (read only; they come from the library with the pin
    labels and the part data, `hds.library.add_entry`), and the name follows the entry until the
    person types one. "Library…" opens Insert > Connector library… (`library_requested`) for the
    folder, the devices, the cables and the pins of each entry."""

    added = Signal(str)
    library_requested = Signal()

    def __init__(
        self,
        store: DocStore,
        parent: QWidget | None = None,
        parts: Callable[[], dict[str, dict[str, Any]]] = dict,
        library: Callable[[], Library | None] = lambda: None,
    ) -> None:
        super().__init__(S.ADD_CONNECTOR_TITLE, parent)
        self.store = store
        self.parts = parts
        self.library = library
        self._entries: dict[str, LibraryEntry] = {}
        self._shown: Library | None | bool = False  # the library listed (False: none yet)
        self._auto_name = ""  # the name that the dialog gave; a typed name is kept
        form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.source = QComboBox()
        self.source.setEditable(True)  # type a part of the name, type or part number
        self.source.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.source.setAccessibleName(S.FROM_LIBRARY)
        self.source.setToolTip(S.FROM_LIBRARY_TIP)
        self.source.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.source.setMinimumContentsLength(24)
        completer = self.source.completer()
        if completer is not None:  # an editable combo box has one
            completer.setFilterMode(Qt.MatchFlag.MatchContains)
            completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
            completer.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        self.source.currentIndexChanged.connect(self._source_changed)
        self.browse = QPushButton(S.BROWSE_LIBRARY)
        self.browse.setToolTip(S.BROWSE_LIBRARY_TIP)
        self.browse.setAutoDefault(False)
        self.browse.clicked.connect(self.library_requested)
        source_row = QHBoxLayout()
        source_row.setSpacing(current_theme().space(8))
        source_row.addWidget(self.source, 1)
        source_row.addWidget(self.browse)
        self.name = QLineEdit()
        self.pins = QLineEdit()
        self.pins.setPlaceholderText(S.PINS_PLACEHOLDER)
        self.type = QLineEdit()
        self.type.setPlaceholderText(S.NOT_GIVEN)
        self.subtype = QLineEdit()
        self.subtype.setPlaceholderText(S.NOT_GIVEN)
        self._parts: dict[str, dict[str, Any]] = {}
        self.part = QComboBox()
        self.part.setAccessibleName(S.PART)
        # a long description must not make the dialog wider than the screen
        self.part.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.part.setMinimumContentsLength(24)
        self.part.currentIndexChanged.connect(self._show_part)
        self.part_note = note_label()
        # about 60 characters a line: the text of a part stays short in height
        self.part_note.setMinimumWidth(self.part_note.fontMetrics().averageCharWidth() * 60)
        self.library_note = note_label()
        form.addRow(S.FROM_LIBRARY, source_row)
        form.addRow(self.library_note)
        form.addRow(S.NAME, self.name)
        form.addRow(S.PINS, self.pins)
        form.addRow(S.TYPE, self.type)
        form.addRow(S.SUBTYPE, self.subtype)
        form.addRow(S.PART, self.part)
        self.form = form
        self.box.addLayout(form)
        self.box.addWidget(self.part_note)
        self.note = note_label()
        self.box.addWidget(self.note)
        self.add_button = QPushButton(S.ADD)
        mark(self.add_button, "primary")
        self.close_button = QPushButton(S.CLOSE)
        self.add_button.clicked.connect(self.submit)
        self.close_button.clicked.connect(self.close)
        self.box.addLayout(_button_row(self.add_button, self.close_button))
        for edit in (self.name, self.pins, self.type, self.subtype):
            edit.returnPressed.connect(self.submit)
        self.fill_library()
        self.reset()

    def reset(self) -> None:
        """Empty fields for the next connector; a library entry that is picked stays picked."""
        self._auto_name = ""
        self.name.setText(self.store.doc.next_id("J"))
        for edit in (self.pins, self.type, self.subtype):
            edit.clear()
        self.fill_parts()
        self._source_changed()
        self.name.setFocus()
        self.name.selectAll()

    # ---- the connector library --------------------------------------------------------------
    def fill_library(self) -> int:
        """List the connectors of the library (`library()`); the picked one stays picked when it
        is still there. Returns the number of connectors."""
        lib = self.library()
        if lib is self._shown and self.source.count():
            return len(self._entries)  # the same read: the list and what is typed stay
        self._shown = lib
        keep = self.entry()
        self._entries = {e.name: e for e in lib.entries} if lib is not None else {}
        self.source.blockSignals(True)
        self.source.clear()
        self.source.addItem(S.NEW_CONNECTOR_ITEM, "")
        for name, entry in self._entries.items():
            self.source.addItem(S.LIBRARY_ITEM.format(name=name, what=entry_what(entry)), name)
        index = self.source.findData(keep.name) if keep is not None else 0
        self.source.setCurrentIndex(max(index, 0))
        self.source.blockSignals(False)
        fit_popup(self.source)
        self.source.setEnabled(bool(self._entries))
        if lib is None:
            self.library_note.setText(S.NO_LIBRARY_SET)
        elif not self._entries:
            self.library_note.setText(S.LIBRARY_EMPTY.format(folder=lib.folder))
        self.form.setRowVisible(self.library_note, not self._entries)
        self._source_changed()
        return len(self._entries)

    def entry(self) -> LibraryEntry | None:
        """The library entry that is picked (None: a new connector)."""
        return self._entries.get(str(self.source.currentData() or ""))

    def _source_changed(self) -> None:
        entry = self.entry()
        from_library = entry is not None
        for edit in (self.pins, self.type, self.subtype):
            if edit.isEnabled() == from_library:
                edit.setEnabled(not from_library)  # greyed: the library gives them
                edit.clear()  # neither the library values nor typed ones carry over
        self.form.setRowVisible(self.part, not from_library and bool(self._parts))
        if entry is not None:
            self.pins.setText(", ".join(entry.pins))
            self.pins.setCursorPosition(0)
            self.type.setText(entry.type or "")
            self.subtype.setText(entry.subtype or "")
        # the name follows the pick until the person types one
        auto = next_entry_name(self.store.doc, entry) if entry else self.store.doc.next_id("J")
        if self.name.text().strip() in ("", self._auto_name, self.store.doc.next_id("J")):
            self._auto_name = auto
            self.name.setText(auto)
        line = self.source.lineEdit()
        if line is not None:
            line.setCursorPosition(0)  # the name of the entry, not the end of a long text
        self._show_part()

    # ---- the parts of parts.json ------------------------------------------------------------
    def fill_parts(self) -> int:
        """The part list from the reviewed parts.json; the Part row is hidden without one."""
        parts = parts_for(self.parts(), "connector")
        self._parts = parts
        self.part.blockSignals(True)
        self.part.clear()
        self.part.addItem(S.NOT_GIVEN, "")
        for pid, rec in parts.items():
            desc = rec.get("description")
            self.part.addItem(S.PART_ITEM.format(pid=pid, description=desc) if desc else pid, pid)
            self.part.setItemData(
                self.part.count() - 1, part_details(pid, rec), Qt.ItemDataRole.ToolTipRole
            )
        self.part.blockSignals(False)
        self.form.setRowVisible(self.part, bool(parts) and self.entry() is None)
        self._show_part()
        return len(parts)

    def _show_part(self) -> None:
        entry = self.entry()
        if entry is not None:
            self.part_note.setText(entry_note(entry))
            self.part_note.setVisible(True)
            return
        pid = self.part.currentData() or ""
        self.part_note.setText(part_details(pid, self._parts.get(pid)) if pid else "")
        self.part_note.setVisible(bool(pid))

    def present(self) -> None:
        if not self.isVisible():
            self.fill_library()  # the library can have changed since the dialog was open
            self.reset()
            self.note.clear()
        super().present()

    def changeEvent(self, event: QEvent) -> None:
        """Back in the dialog: list the library again (an entry saved in the Connector library
        window shows at once; the library is read again only when its files changed)."""
        super().changeEvent(event)
        if event.type() == QEvent.Type.ActivationChange and self.isActiveWindow():
            self.fill_library()

    def _picked_text_fits(self) -> bool:
        """True when the text of From library is the picked item (or the picked item could be
        found by its text); a typed text that names no item must not add something else."""
        text = self.source.currentText().strip()
        if text == self.source.itemText(self.source.currentIndex()):
            return True
        index = self.source.findText(text, Qt.MatchFlag.MatchFixedString)
        if index < 0:
            return False
        self.source.setCurrentIndex(index)
        return True

    def submit(self) -> str | None:
        """Add the connector. Returns its name, or None (the reason is shown in the dialog)."""
        if not self._picked_text_fits():
            self.note.setText(S.PICK_FROM_LIST.format(text=self.source.currentText().strip()))
            return None
        entry = self.entry()
        cid = self.name.text().strip()
        pins = self.pins.text()
        ctype = self.type.text().strip() or None
        subtype = self.subtype.text().strip() or None
        part = str(self.part.currentData() or "") if self.form.isRowVisible(self.part) else ""

        def edit(doc: HarnessDoc) -> list[str]:
            if entry is not None:
                add_entry(doc, entry, cid)
                place_new(doc, cid)
                return []
            notes = doc.add_connector(cid, pins, type=ctype, subtype=subtype)
            place_new(doc, cid)
            if part:
                doc.meta.connectors[cid] = replace(doc.meta.connector(cid), part_id=part)
            return notes

        try:
            edit(self.store.doc.copy())
        except EDIT_ERRORS as exc:
            # a KeyError quotes its text: show the text itself, with the quotes it holds (AUD-56)
            self.note.setText(
                str(exc.args[0]) if isinstance(exc, KeyError) and exc.args else str(exc)
            )
            return None
        undo = (
            S.UNDO_ADD_ENTRY.format(entry=entry.name)
            if entry is not None
            else S.UNDO_ADD_CONNECTOR.format(cid=cid)
        )
        notes = self.store.apply(undo, edit)
        if notes is None:
            return None
        self.store.select([conn_id(cid)])
        if entry is not None:
            self.note.setText(S.ADDED_FROM_ENTRY.format(cid=cid, entry=entry.name))
            self.store.message.emit(S.ADDED_FROM_LIBRARY.format(cid=cid))
        else:
            self.note.setText(" ".join([S.ADDED.format(cid=cid), *notes]))
            self.store.message.emit(S.ADDED_CONNECTOR.format(cid=cid))
        self.added.emit(cid)
        self.reset()
        return cid


def entry_what(entry: LibraryEntry) -> str:
    """What a library connector is, in a few words: type, subtype, pins, part numbers."""
    n = len(entry.pins)
    pins = S.LIBRARY_ITEM_PIN if n == 1 else S.LIBRARY_ITEM_PINS.format(n=n)
    words = [entry.type, entry.subtype, pins, *entry.part_numbers()]
    return ", ".join(dict.fromkeys(w for w in words if w))  # a part number once


def entry_note(entry: LibraryEntry) -> str:
    """The text under the fields for a library connector: its file, part and pin labels, and
    the device connector it plugs into when it is a connector of a device (HF4-05)."""
    part = ", ".join(dict.fromkeys(entry.part_numbers())) or S.NOT_GIVEN
    labels = ", ".join(entry.signals[p] for p in entry.pins if entry.signals.get(p))
    labels = labels or S.NOT_GIVEN
    text = S.LIBRARY_ENTRY_NOTE.format(file=entry.file.name, part=part, labels=labels)
    device = entry_device(entry)
    if device is not None:
        text += S.LIBRARY_ENTRY_MATES.format(device=device, connector=entry.connector)
    return text


# ---- the rule check -----------------------------------------------------------------------------
class WaiveDialog(Dialog):
    """Asks the written reason for a waiver and who accepts it (both required). "Waive" adds it
    in one undo step, with the text of the finding and the day (`hds.drc.report.waiver_for`), so
    that the rule report shows "changed since waived" when the finding changes (D13)."""

    waived = Signal()

    def __init__(self, store: DocStore, finding: Any, parent: QWidget | None = None) -> None:
        super().__init__(S.WAIVE_TITLE, parent)
        self.store = store
        self.finding = finding
        self.rule_id = str(finding.rule_id)
        self.target = str(finding.target)
        # A target such as CONNECTOR:PIN is one long word; let the label break it after ":".
        shown = self.target.replace(":", ":\u200b")
        self.box.addWidget(note_label(S.WAIVE_TEXT.format(rule=self.rule_id, target=shown)))
        self.reason = QLineEdit()
        self.reason.setPlaceholderText(S.REASON_PLACEHOLDER)
        self.reason.setAccessibleName(S.REASON)
        self.box.addWidget(self.reason)
        self.by = QLineEdit(_login())
        self.by.setPlaceholderText(S.WAIVED_BY_PLACEHOLDER)
        self.by.setAccessibleName(S.WAIVED_BY)
        form = QFormLayout()
        form.addRow(S.WAIVED_BY, self.by)
        self.box.addLayout(form)
        self.error = note_label()
        self.box.addWidget(self.error)
        self.ok_button = QPushButton(S.WAIVE)
        mark(self.ok_button, "primary")
        cancel = QPushButton(S.CANCEL)
        self.ok_button.clicked.connect(self.submit)
        cancel.clicked.connect(self.close)
        self.reason.returnPressed.connect(self.submit)
        self.by.returnPressed.connect(self.submit)
        self.box.addLayout(_button_row(self.ok_button, cancel))

    def present(self) -> None:
        super().present()
        self.reason.setFocus()  # type the reason at once; Enter waives

    def submit(self) -> bool:
        reason = self.reason.text().strip()
        by = self.by.text().strip()
        if not reason:
            self.error.setText(S.REASON_MISSING)
            return False
        if not by:
            self.error.setText(S.BY_MISSING)
            return False
        # the record of `hds.drc.report.waiver_for` (that module is internal to hds.drc)
        f = self.finding
        waiver = Waiver(f.rule_id, f.target, reason, f.message, by, date.today().isoformat())
        # A waiver of the same rule and target that no longer applies (its finding changed) is
        # replaced: else it stays in "Waivers that no longer apply" for ever (UX-CHECK-07).
        old = [w for w in self.store.doc.meta.waivers if self.replaces(w)]

        def edit(doc: HarnessDoc) -> bool:
            doc.meta.waivers[:] = [w for w in doc.meta.waivers if w not in old]
            doc.meta.waivers.append(waiver)
            return True

        what = S.UNDO_WAIVE.format(rule=self.rule_id, target=self.target)
        if self.store.apply(what, edit) is None:
            return False
        done = S.WAIVED_REPLACED if old else S.WAIVED_DONE
        self.store.message.emit(done.format(rule=self.rule_id, target=self.target))
        self.waived.emit()
        self.close()
        return True

    def replaces(self, w: Waiver) -> bool:
        """`w` is an older waiver of this finding whose text is not the one waived now."""
        target = self.target.removeprefix("config/")
        return (
            w.rule_id == self.rule_id
            and w.target.removeprefix("config/") == target
            and w.finding is not None
            and w.finding != self.finding.message
        )


def _login() -> str:
    """The login name of the person, as a first value of "Waived by" (they can change it)."""
    try:
        return getpass.getuser()
    except (OSError, KeyError, ImportError):
        return ""


def config_line(folder: Path | None, kind: str | None, saved: bool = True) -> str:
    """One line on what the rules use: the config folder and the kind of the harness. An
    unsaved harness has no folder yet, so it has no config folder "next to" it (UX-CHECK-09)."""
    none = S.NO_CONFIG_FOLDER if saved else S.NO_CONFIG_UNTITLED
    return S.CONFIG_IN_USE.format(
        folder=folder if folder is not None else none, kind=kind or S.KIND_NOT_SET
    )


def _fix_text(fix: str) -> str:
    return S.HOW_TO_FIX.format(fix=fix) if fix else ""


# How long the Check and ICD windows wait after an edit before they check again, and the run
# time above which they do not check again by themselves (a very large harness): then the list
# greys and waits for "Check again", as before (UX-CHECK-01).
RECHECK_DELAY_MS = 400
RECHECK_SLOW_S = 1.0

_KEY = Qt.ItemDataRole.UserRole + 1  # (group, rule, target): the selection kept over a check
_TARGET = Qt.ItemDataRole.UserRole + 2  # the target that Show selects on the canvas
_WAIVERS = Qt.ItemDataRole.UserRole + 3  # index of the waivers that "Remove waiver" removes
# the keys of the groups of the Check window (not shown)
_G_FINDINGS, _G_WAIVED, _G_IGNORED, _G_CONFIG, _G_NOT_CHECKED = (
    "findings",
    "waived",
    "ignored",
    "config",
    "not_checked",
)


def document_view(store: DocStore, config_dir: Path | None) -> Any:
    """The view of the harness in the editor, as the rules read it: the unsaved document, the
    config of its kind and the path of its file (None while untitled). With the path the rules
    that read the folder (the block diagram, the harnesses it mates with) run as in `drc` on the
    saved file (UX-CHECK-04). Raises `HarnessError`, `ConfigError` or `OSError`."""
    from hds.adapter import config_for, view_of

    doc = store.doc
    config = config_for(config_dir, doc.meta)  # the files of its kind too
    return view_of(doc.wireviz_data(), doc.meta, config, store.path)


class _Recheck(QObject):
    """Runs the check of a window again shortly after the harness changed, while the window is
    open; the person keeps their place in the list (UX-CHECK-01). When the last check was slow,
    it does not: the window shows the list as old until "Check again"."""

    def __init__(self, dialog: QDialog, run: Callable[[], object]) -> None:
        super().__init__(dialog)
        self.dialog = dialog
        self.seconds = 0.0  # the time of the last check
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(RECHECK_DELAY_MS)
        self.timer.timeout.connect(run)

    def start(self) -> bool:
        """Check again soon; False when the window is closed or the last check was slow."""
        if not self.dialog.isVisible() or self.seconds > RECHECK_SLOW_S:
            return False
        self.timer.start()
        return True

    def stale_text(self) -> str:
        if self.seconds > RECHECK_SLOW_S and self.dialog.isVisible():
            return S.CHECK_STALE_SLOW.format(seconds=self.seconds)
        return S.CHECK_STALE

    def timed(self, run: Callable[[], Any]) -> Any:
        self.timer.stop()
        start = time.perf_counter()
        try:
            return run()
        finally:
            self.seconds = time.perf_counter() - start


def _keep_place(tree: QTreeWidget) -> Callable[[], None]:
    """Remember the selected row of `tree` (by its key) and the scroll position; the function
    that is returned selects it again after the list was made again. When the row is gone (the
    finding is fixed or waived), the row that took its place in its group is selected: the next
    finding."""
    bar = tree.verticalScrollBar()
    scroll = bar.value()
    item = tree.currentItem() if tree.selectedItems() else None
    key = item.data(0, _KEY) if item is not None else None
    parent = (item.parent() or tree.invisibleRootItem()) if item is not None else None
    group = parent.data(0, _KEY) if parent is not None else None
    row = parent.indexOfChild(item) if parent is not None and item is not None else -1

    def rows(of: QTreeWidgetItem) -> list[QTreeWidgetItem]:
        return [c for c in (of.child(i) for i in range(of.childCount())) if c is not None]

    def restore() -> None:
        bar.setValue(scroll)
        if key is None:
            return
        root = tree.invisibleRootItem()
        groups = [root, *rows(root)]
        found = next((c for g in groups for c in rows(g) if c.data(0, _KEY) == key), None)
        if found is None and row >= 0:
            home = next((g for g in groups if g.data(0, _KEY) == group), None)
            if home is not None and home.childCount():
                found = home.child(min(row, home.childCount() - 1))
        if found is not None:
            tree.setCurrentItem(found)
            bar.setValue(scroll)
            tree.scrollToItem(found)

    return restore


class CheckDialog(Dialog):
    """Runs the ECSS rules (`hds.drc.run_drc`) on the document and lists the findings, the
    waived findings with their reason, the config files that block a release and the rules that
    are not checked. "Show" (or a double-click, or Enter) selects the target of the selected item
    on the canvas (`show_items`). After an edit the window checks again by itself and keeps the
    selected item (UX-CHECK-01). "Remove waiver" takes the waiver of a waived item away in one
    undo step (UX-CHECK-03)."""

    show_items = Signal(list)  # list[str] of selection ids

    def __init__(
        self,
        store: DocStore,
        config_dir: Callable[[], Path | None] = lambda: None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(S.CHECK_TITLE, parent)
        self.store = store
        self.config_dir = config_dir
        self.report: Any = None
        self.stale = False  # the harness changed after the check: the list is old
        self.checked = False  # the window has checked once (an edit then checks again)
        self.recheck = _Recheck(self, self.run)
        self.config_line = note_label()
        self.box.addWidget(self.config_line)
        self.summary = note_label()
        self.box.addWidget(self.summary)
        self.release_line = note_label()  # the release check (`hds.drc.release`): stores nothing
        self.box.addWidget(self.release_line)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(list(S.CHECK_COLUMNS))
        self.tree.setAccessibleName(S.FINDINGS)
        self.tree.setRootIsDecorated(True)
        self.tree.setWordWrap(True)
        self.tree.itemSelectionChanged.connect(self._update_buttons)
        self.tree.itemActivated.connect(lambda *_: self.show_selected())  # double-click, Enter
        self._fade = _fade(self.tree)
        self.box.addWidget(self.tree, 1)
        self.resize(*_check_size(self))
        self.fix = note_label()  # how to fix the selected finding (the tool changes nothing)
        self.box.addWidget(self.fix)
        self.run_button = QPushButton(icon("check"), S.CHECK_AGAIN)
        self.show_button = QPushButton(S.SHOW)
        self.show_button.setToolTip(S.SHOW_FINDING_TIP)
        self.waive_button = QPushButton(S.WAIVE_MORE)
        self.unwaive_button = QPushButton(S.REMOVE_WAIVER)
        self.unwaive_button.setToolTip(S.REMOVE_WAIVER_TIP)
        close = QPushButton(S.CLOSE)
        self.run_button.clicked.connect(lambda _checked=False: self.run())
        self.show_button.clicked.connect(self.show_selected)
        self.waive_button.clicked.connect(self.waive_selected)
        self.unwaive_button.clicked.connect(self.remove_waiver)
        close.clicked.connect(self.close)
        buttons = (self.run_button, self.show_button, self.waive_button, self.unwaive_button)
        for b in (*buttons, close):
            b.setAutoDefault(False)  # Enter in the list shows the item; it presses no button
        self.box.addLayout(_button_row(*buttons, close))
        # Undo and Redo of the harness work here too: a waiver taken back, an edit of the canvas
        for keys, slot in (
            (QKeySequence.StandardKey.Undo, store.undo_stack.undo),
            (QKeySequence.StandardKey.Redo, store.undo_stack.redo),
        ):
            QShortcut(QKeySequence(keys), self, slot)
        self.waive_dialog: WaiveDialog | None = None
        self._findings: list[Any] = []  # the items that can be waived: findings, config blockers
        self._waivers: list[list[Waiver]] = []
        store.changed.connect(self._stale)
        self._update_buttons()

    def present(self) -> None:
        self.run()
        super().present()
        self.tree.setFocus()  # the arrow keys move in the list, Enter shows the item

    def _stale(self) -> None:
        """The harness changed: the findings are old. Grey them; Show and Waive are off until
        the next check, which runs by itself soon unless the last one was slow."""
        if self.checked:
            self._release(None)
            self.stale = True
            self.tree.setEnabled(False)
            self._fade.setEnabled(True)  # grey: the theme sets the text colour of the items
            self._update_buttons()
            soon = self.recheck.start()
            self.summary.setText(S.CHECK_RUNNING if soon else self.recheck.stale_text())

    def run(self) -> Any:
        """Run the rules. Returns the report, or None when the check cannot run. The selected
        item and the scroll position stay."""
        restore = _keep_place(self.tree)
        report = self.recheck.timed(self._run)
        restore()
        return report

    def _run(self) -> Any:
        from hds.adapter import HarnessError
        from hds.config import ConfigError

        self.checked = True
        self.tree.clear()
        self.tree.setEnabled(True)
        self._fade.setEnabled(False)
        self.stale = False
        self._findings = []
        self._waivers = []
        self.report = None
        self._release(None)
        self._update_buttons()
        doc = self.store.doc
        saved = self.store.path is not None
        self.config_line.setText(config_line(self.config_dir(), doc.meta.harness.kind, saved))
        try:
            view = document_view(self.store, self.config_dir())
            report = run_drc(view)
        except (HarnessError, ConfigError, OSError) as exc:
            self.summary.setText(S.CHECK_CANNOT_RUN.format(error=exc))
            return None
        self.report = report
        rc = release_check(view, report)
        self._fill(report, rc)
        self._release(rc)
        return report

    def _release(self, rc: Any) -> None:
        """The line of the release check: the blockers by kind; its tooltip lists each one.
        Empty without a check (none yet, an old one, or one that cannot run)."""
        if rc is None:
            self.release_line.setText("")
            self.release_line.setToolTip("")
            return
        if rc.ready:
            self.release_line.setText(S.RELEASE_NONE)
            self.release_line.setToolTip(S.RELEASE_TIP)
            return
        counts: dict[str, int] = {}
        for b in rc.blockers:
            kind = "error" if b.severity == "error" else b.rule_id
            counts[kind] = counts.get(kind, 0) + 1
        kinds = ", ".join(
            S.RELEASE_KIND.format(kind=S.RELEASE_KINDS.get(k, k), n=n) for k, n in counts.items()
        )
        self.release_line.setText(S.RELEASE_NOT_READY.format(kinds=kinds))
        self.release_line.setToolTip("\n".join([S.RELEASE_TIP, *(b.line() for b in rc.blockers)]))

    def _group(self, text: str, key: str) -> QTreeWidgetItem:
        item = QTreeWidgetItem(self.tree, [text])
        item.setFirstColumnSpanned(True)
        item.setExpanded(True)
        item.setFont(0, current_theme().font(weight=600))
        item.setData(0, _KEY, key)
        return item

    def _item(
        self, group: QTreeWidgetItem, texts: list[str], target: str, waivers: list[Waiver]
    ) -> QTreeWidgetItem:
        item = QTreeWidgetItem(group, texts)
        item.setData(0, _KEY, (group.data(0, _KEY), texts[0], texts[1]))
        item.setData(0, _TARGET, target)
        if waivers:
            item.setData(0, _WAIVERS, len(self._waivers))
            self._waivers.append(waivers)
        return item

    def _fill(self, report: Any, rc: Any = None) -> None:
        findings = list(report.findings)
        waived = list(report.waived)
        not_checked = list(report.not_checked)
        errors = sum(1 for f in findings if f.severity == "error")
        self.summary.setText(
            S.CHECK_SUMMARY.format(
                errors=errors,
                warnings=len(findings) - errors,
                waived=len(waived),
                not_checked=len(not_checked),
            )
        )
        self._fill_findings(findings)
        self._fill_waived(waived, list(rc.cleared) if rc is not None else [])
        ignored = list(getattr(report, "ignored_waivers", []))
        ignored += list(rc.ignored_waivers) if rc is not None else []
        self._fill_ignored(ignored)
        config = [b for b in rc.blockers if b.severity == "config"] if rc is not None else []
        self._fill_config(config)
        self._fill_not_checked(not_checked)
        self._fit_columns()
        self._update_buttons()

    def _fill_findings(self, findings: list[Any]) -> None:
        """The group of open findings; each one can be waived (a warning)."""
        group = self._group(S.GROUP_FINDINGS.format(n=len(findings)), _G_FINDINGS)
        for f in findings:
            rule = S.FINDING_RULE.format(severity=f.severity, rule=f.rule_id)
            item = self._item(group, [rule, f.target, f.message], f.target, [])
            item.setIcon(0, icon(*SEVERITY_ICONS.get(f.severity, SEVERITY_ICONS["info"])))
            tip = (f.message, f.requirement, _fix_text(getattr(f, "fix", "")))
            item.setToolTip(2, "\n".join(x for x in tip if x))
            item.setData(0, Qt.ItemDataRole.UserRole, len(self._findings))
            self._findings.append(f)

    def _fill_waived(self, waived: list[Any], cleared: list[Any]) -> None:
        """The group of waived findings and of config blockers that a waiver cleared."""
        waivers = list(self.store.doc.meta.waivers)
        config_cleared = [b for b in cleared if b.severity == "config"]
        group = self._group(S.GROUP_WAIVED.format(n=len(waived) + len(config_cleared)), _G_WAIVED)
        for f in waived:
            mine = [
                w
                for w in waivers
                if (w.rule_id, w.target) == (f.rule_id, f.target)
                and (w.finding is None or w.finding == f.message)
            ]
            text = _waived_text(f, mine[0] if mine else None)
            item = self._item(group, [f.rule_id, f.target, text], f.target, mine)
            item.setIcon(0, icon("pass", "status.normal"))
            item.setToolTip(2, "\n".join(x for x in (f.message, text) if x))
        for b in config_cleared:
            short = b.target.removeprefix("config/")
            mine = [
                w
                for w in waivers
                if w.rule_id == b.rule_id
                and w.target in (b.target, short)
                and (w.finding is None or w.finding == b.message)
            ]
            text = S.WAIVED_REASON.format(reason=b.reason or "")
            item = self._item(group, [b.rule_id, b.target, text], "", mine)
            item.setIcon(0, icon("pass", "status.normal"))
            item.setToolTip(2, f"{b.message}\n{text}")

    def _fill_ignored(self, ignored: list[Any]) -> None:
        """The group of waivers that no longer apply (they match nothing, are on an error, or
        their finding changed); none without such a waiver."""
        if not ignored:
            return
        group = self._group(S.GROUP_NO_LONGER.format(n=len(ignored)), _G_IGNORED)
        for iw in ignored:
            w = iw.waiver
            item = self._item(group, [w.rule_id, w.target, iw.why], w.target, [w])
            item.setIcon(0, icon("warning", "status.caution"))
            item.setToolTip(2, f"{iw.why}\n{S.WAIVED_REASON.format(reason=w.reason)}")

    def _fill_config(self, config: list[Any]) -> None:
        """The group of config blockers (a placeholder or missing config file); they are waived
        here, as `drc --release` reads them. None without such a blocker."""
        if not config:
            return
        group = self._group(S.GROUP_CONFIG_BLOCKERS.format(n=len(config)), _G_CONFIG)
        for b in config:
            item = self._item(group, [b.rule_id, b.target, b.message], "", [])
            item.setIcon(0, icon("warning", "status.caution"))
            item.setToolTip(2, f"{b.message}\n{S.CONFIG_BLOCKER_TIP}")
            item.setData(0, Qt.ItemDataRole.UserRole, len(self._findings))
            self._findings.append(b)

    def _fill_not_checked(self, not_checked: list[Any]) -> None:
        group = self._group(S.GROUP_NOT_CHECKED.format(n=len(not_checked)), _G_NOT_CHECKED)
        for n in not_checked:
            item = self._item(group, [n.rule_id, "", n.reason], "", [])
            item.setIcon(0, icon("not-checked", "state.notchecked"))
            item.setToolTip(2, f"{n.reason}\n{n.requirement}")

    def _fit_columns(self) -> None:
        """The Rule and Target columns as wide as their texts (up to a half and a quarter of
        the window); the Text column takes the rest."""
        width = max(self.width(), self.tree.viewport().width())
        for column, share in ((0, 2), (1, 4)):
            self.tree.resizeColumnToContents(column)
            most = max(120, width // share)
            if self.tree.columnWidth(column) > most:
                self.tree.setColumnWidth(column, most)

    def _selected_item(self) -> QTreeWidgetItem | None:
        items = [] if self.stale else self.tree.selectedItems()
        return items[0] if len(items) == 1 else None

    def selected_finding(self) -> Any:
        """The selected open finding or config blocker (the items that can be waived)."""
        item = self._selected_item()
        index = item.data(0, Qt.ItemDataRole.UserRole) if item is not None else None
        return self._findings[index] if isinstance(index, int) else None

    def selected_waivers(self) -> list[Waiver]:
        """The waivers of the selected waived item (or of a waiver that no longer applies)."""
        item = self._selected_item()
        index = item.data(0, _WAIVERS) if item is not None else None
        return list(self._waivers[index]) if isinstance(index, int) else []

    def _selected_target(self) -> str:
        item = self._selected_item()
        target = item.data(0, _TARGET) if item is not None else None
        return str(target) if target else ""

    def _update_buttons(self) -> None:
        f = self.selected_finding()
        self.waive_button.setEnabled(f is not None and f.severity in ("warning", "config"))
        self.show_button.setEnabled(bool(self._target_ids(self._selected_target())))
        self.unwaive_button.setEnabled(bool(self.selected_waivers()))
        fix = getattr(f, "fix", "") if f is not None else ""
        self.fix.setText(_fix_text(fix) if fix else S.SELECT_A_FINDING)

    def _target_ids(self, target: str) -> list[str]:
        from hds.gui.lookup import target_items

        return target_items(self.store.doc, target) if target else []

    def targets_of(self, finding: Any) -> list[str]:
        return self._target_ids(str(getattr(finding, "target", "")))

    def show_selected(self) -> list[str]:
        """Select the target of the selected item on the canvas. Returns the selection ids."""
        ids = self._target_ids(self._selected_target())
        if not ids:
            if self._selected_item() is not None:
                self.fix.setText(S.TARGET_NOT_ON_CANVAS)
            return []
        self.show_items.emit(ids)
        return ids

    def waive_selected(self) -> WaiveDialog | None:
        """Waive the selected warning (or config blocker). One at a time on purpose: each waiver
        records the text of the one finding that a person read and accepted (UX-CHECK-05)."""
        f = self.selected_finding()
        if f is None or f.severity not in ("warning", "config"):
            return None
        if self.waive_dialog is not None:
            self.waive_dialog.close()
            self.waive_dialog.deleteLater()
        self.waive_dialog = WaiveDialog(self.store, f, self)
        self.waive_dialog.waived.connect(self.run)
        self.waive_dialog.finished.connect(self._back)  # Waive or Cancel: back to the list
        self.waive_dialog.present()
        return self.waive_dialog

    def _back(self, *_: object) -> None:
        self.activateWindow()
        self.tree.setFocus()

    def remove_waiver(self) -> bool:
        """Remove the waiver(s) of the selected item from the sidecar in one undo step; the
        finding is open again. Edit > Undo (or Ctrl+Z here) brings the waiver back."""
        gone = self.selected_waivers()
        if not gone:
            return False
        rule, target = gone[0].rule_id, gone[0].target

        def edit(doc: HarnessDoc) -> bool:
            doc.meta.waivers[:] = [w for w in doc.meta.waivers if w not in gone]
            return True

        if self.store.apply(S.UNDO_REMOVE_WAIVER.format(rule=rule, target=target), edit) is None:
            return False
        self.store.message.emit(S.REMOVED_WAIVER.format(rule=rule, target=target))
        self.run()
        return True


def _waived_text(f: Any, w0: Waiver | None) -> str:
    """The text of a waived finding: its reason, who waived it and when (from the finding, else
    from its first waiver in the sidecar)."""
    reason = getattr(f, "waiver_reason", None) or (w0.reason if w0 else "")
    by = getattr(f, "waived_by", None) or (w0.waived_by if w0 else None)
    on = getattr(f, "waived_on", None) or (w0.waived_on if w0 else None)
    if by or on:
        return S.WAIVED_RECORD.format(reason=reason, by=by or "?", on=on or "?")
    return S.WAIVED_REASON.format(reason=reason)


def widen(dialog: QWidget, chars: int) -> None:
    """Make `dialog` about `chars` characters wide (of its font, so it follows the scale), never
    wider than the screen and never narrower than it is: a window of wide tables shows more of
    their columns at once."""
    want = dialog.fontMetrics().averageCharWidth() * chars
    screen = dialog.screen()
    if screen is not None:
        want = min(want, int(screen.availableGeometry().width() * 0.9))
    if want > dialog.width():
        dialog.resize(want, max(dialog.height(), dialog.sizeHint().height()))


def _check_size(dialog: QWidget) -> tuple[int, int]:
    """The first size of the Check window: room for the rule names and a few findings, never
    more than the screen."""
    width, height = 900, 520
    screen = dialog.screen()
    if screen is not None:
        room = screen.availableGeometry()
        width, height = min(width, room.width()), min(height, room.height())
    return width, height


# ---- check against an ICD ------------------------------------------------------------------------
def ask_icd_file(parent: QWidget, start: Path | None) -> Path | None:
    """The ICD file that the person chooses (a wire list or a KiCad netlist), or None. The file
    dialog starts in `start` (the folder of the harness); no path is remembered."""
    chosen, _ = QFileDialog.getOpenFileName(
        parent, S.ICD_CHOOSE, str(start) if start is not None else "", S.ICD_FILTER
    )
    return Path(chosen) if chosen else None


def _connections(n: int) -> str:
    return S.ICD_ONE_CONNECTION if n == 1 else S.ICD_CONNECTIONS.format(n=n)


class IcdDialog(Dialog):
    """Design > Check against ICD…: compares the harness, as Save and Export would write it, with
    an ICD wire list (`.csv`, `.tsv`, `.xlsx`, `.ods`) or a KiCad netlist (`.net`), with the
    logic of `harness-design-studio verify --against` (`hds.verify_icd.verify`, the signal map of
    the reviewed `naming.json` and the KiCad settings of `library.json` of the config folder). It
    lists each difference (kind, ICD rows, harness wires, text) read-only. The ICD is read for
    this check only: the window keeps its path while it is open (for "Check again"), nothing is
    stored, and the `.yml` and the sidecar are not written. "Show" selects the wires of the
    selected difference on the canvas (`show_items`); "Copy" puts the report of the command on
    the clipboard."""

    show_items = Signal(list)  # list[str] of selection ids

    def __init__(
        self,
        store: DocStore,
        config_dir: Callable[[], Path | None] = lambda: None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(S.ICD_TITLE, parent)
        self.store = store
        self.config_dir = config_dir
        self.icd: Path | None = None
        self.result: Any = None  # the last `hds.verify_icd.Verification`
        self.stale = False  # the harness changed after the check: the list is old
        self.config_line = note_label()
        self.box.addWidget(self.config_line)
        self.file_line = note_label(S.ICD_NO_FILE)
        self.choose_button = QPushButton(S.ICD_CHOOSE_BUTTON)
        file_row = QHBoxLayout()
        file_row.addWidget(self.file_line, 1)
        file_row.addWidget(self.choose_button, 0, Qt.AlignmentFlag.AlignTop)
        self.box.addLayout(file_row)
        self.summary = note_label(S.ICD_STORES_NOTHING)
        self.box.addWidget(self.summary)
        self.renamed = note_label()
        self.renamed.setVisible(False)
        self.box.addWidget(self.renamed)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(list(S.ICD_COLUMNS))
        self.tree.setAccessibleName(S.ICD_DIFFERENCES)
        self.tree.setRootIsDecorated(False)
        self.tree.setWordWrap(True)
        self.tree.itemSelectionChanged.connect(self._update_buttons)
        self.tree.itemActivated.connect(lambda *_: self.show_selected())  # double-click, Enter
        self._fade = _fade(self.tree)
        self.box.addWidget(self.tree, 1)
        self.resize(*_check_size(self))
        self.recheck = _Recheck(self, lambda: self.run())
        self.note = note_label(S.ICD_SELECT)
        self.box.addWidget(self.note)
        self.run_button = QPushButton(icon("check"), S.CHECK_AGAIN)
        self.show_button = QPushButton(S.SHOW)
        self.show_button.setToolTip(S.ICD_SHOW_TIP)
        self.copy_button = QPushButton(S.ICD_COPY)
        self.copy_button.setToolTip(S.ICD_COPY_TIP)
        close = QPushButton(S.CLOSE)
        self.choose_button.clicked.connect(lambda _checked=False: self.choose())
        self.run_button.clicked.connect(lambda _checked=False: self.run())
        self.show_button.clicked.connect(self.show_selected)
        self.copy_button.clicked.connect(self.copy)
        close.clicked.connect(self.close)
        for b in (self.choose_button, self.run_button, self.show_button, self.copy_button, close):
            b.setAutoDefault(False)  # Enter in the list shows the difference; it presses no button
        self.box.addLayout(_button_row(self.run_button, self.show_button, self.copy_button, close))
        self._findings: list[Any] = []
        store.changed.connect(self._stale)
        self._update_buttons()

    def choose(self) -> Any:
        """Ask for the ICD file and check against it; None when the person cancels."""
        path = self.store.path
        chosen = ask_icd_file(self, path.parent if path is not None else None)
        return self.run(chosen) if chosen is not None else None

    def _stale(self) -> None:
        """The harness changed: the differences are old. Grey them until the next check, which
        runs by itself soon unless the last one was slow (UX-CHECK-01)."""
        if self.icd is not None and (self.result is not None or self.stale):
            self.stale = True
            self.tree.setEnabled(False)
            self._fade.setEnabled(True)
            self._update_buttons()
            soon = self.recheck.start()
            self.summary.setText(S.CHECK_RUNNING if soon else self.recheck.stale_text())

    def run(self, icd: Path | None = None) -> Any:
        """Check the harness against `icd` (default: the ICD of the last check). Returns the
        `Verification`, or None when the check cannot run (the window says why). With the same
        ICD, the selected difference and the scroll position stay."""
        same = icd is None or (self.icd is not None and Path(icd) == self.icd)
        restore = _keep_place(self.tree) if same else None
        result = self.recheck.timed(lambda: self._run(icd))
        if restore is not None:
            restore()
        return result

    def _run(self, icd: Path | None) -> Any:
        from hds.config import library_kicad
        from hds.verify_icd import verify

        if icd is not None:
            self.icd = Path(icd)
        self.show_file()
        self.tree.clear()
        self.tree.setEnabled(True)
        self._fade.setEnabled(False)
        self.stale = False
        self._findings = []
        self.result = None
        self.renamed.setVisible(False)
        doc = self.store.doc
        line = config_line(self.config_dir(), doc.meta.harness.kind, self.store.path is not None)
        self.config_line.setText(breakable(line))
        self._update_buttons()
        if self.icd is None:
            return None
        try:
            view = document_view(self.store, self.config_dir())
            result = verify(view, self.icd, library_kicad(self.config_dir()))
        except (OSError, ValueError) as exc:  # IcdError, WiresError, HarnessError, ConfigError
            self.summary.setText(breakable(S.ICD_CANNOT_RUN.format(error=exc)))
            return None
        path = self.store.path
        self.result = replace(result, harness=path.name if path is not None else S.UNTITLED)
        self._fill(self.result)
        return self.result

    def show_file(self) -> None:
        """The line of the ICD file; a long path breaks at its separators (`breakable`)."""
        self.file_line.setText(
            breakable(S.ICD_FILE.format(path=self.icd)) if self.icd is not None else S.ICD_NO_FILE
        )

    def _fill(self, result: Any) -> None:
        connections = _connections(result.connections)
        n = len(result.findings)
        if result.ok:
            self.summary.setText(S.ICD_MATCH.format(connections=connections))
        else:
            counts = ", ".join(f"{v} {k}" for k, v in result.counts().items())
            text = S.ICD_ONE_DIFFERENT if n == 1 else S.ICD_DIFFERENT
            self.summary.setText(text.format(n=n, counts=counts, connections=connections))
        if result.renamed:
            self.renamed.setText(breakable(S.ICD_RENAMED.format(lines="; ".join(result.renamed))))
            self.renamed.setVisible(True)
        for f in result.findings:
            icd_text, wires = ", ".join(f.icd), ", ".join(f.harness)
            item = QTreeWidgetItem(self.tree, [f.kind, icd_text, wires, f.message])
            item.setData(0, _KEY, (f.kind, icd_text, wires, f.message))
            item.setToolTip(3, f.message)
            item.setData(0, Qt.ItemDataRole.UserRole, len(self._findings))
            self._findings.append(f)
        width = max(self.width(), self.tree.viewport().width())
        for column, share in ((0, 6), (1, 5), (2, 5)):
            self.tree.resizeColumnToContents(column)
            most = max(80, width // share)
            if self.tree.columnWidth(column) > most:
                self.tree.setColumnWidth(column, most)
        self._update_buttons()

    def selected_finding(self) -> Any:
        items = self.tree.selectedItems()
        if len(items) != 1:
            return None
        index = items[0].data(0, Qt.ItemDataRole.UserRole)
        return self._findings[index] if isinstance(index, int) else None

    def targets_of(self, finding: Any) -> list[str]:
        from hds.gui.lookup import target_items

        return target_items(self.store.doc, "+".join(finding.harness))

    def _update_buttons(self) -> None:
        f = None if self.stale else self.selected_finding()
        self.run_button.setEnabled(self.icd is not None)
        self.copy_button.setEnabled(self.result is not None and not self.stale)
        self.show_button.setEnabled(f is not None and bool(self.targets_of(f)))
        if f is None:
            self.note.setText(S.ICD_SELECT)
        else:  # the whole text of the difference (the column may cut it off)
            self.note.setText(" ".join([f.message, *([] if f.harness else [S.ICD_NO_WIRES])]))

    def show_selected(self) -> list[str]:
        """Select the wires of the selected difference on the canvas. Returns the selection
        ids."""
        f = None if self.stale else self.selected_finding()
        ids = self.targets_of(f) if f is not None else []
        if not ids:
            self.note.setText(S.ICD_NO_WIRES)
            return []
        self.show_items.emit(ids)
        return ids

    def copy(self) -> str:
        """Put the report on the clipboard, as `verify --against` prints it. Returns the text."""
        if self.result is None or self.stale:
            return ""
        text = str(self.result.to_text())
        QGuiApplication.clipboard().setText(text)
        self.note.setText(S.ICD_COPIED)
        return text


# ---- export -------------------------------------------------------------------------------------
class _ExportRelay(QObject):
    step = Signal(str)
    done = Signal(object)  # ExportResult or the exception that stopped the export


class _ExportJob(QRunnable):
    """`hds.export.export_harness` in a worker thread: the window stays responsive (AUD-27)."""

    def __init__(self, relay: _ExportRelay, yml: Path, folder: Path, config: Path | None) -> None:
        super().__init__()
        self.relay = relay
        self.yml = yml
        self.folder = folder
        self.config = config

    def run(self) -> None:
        try:
            result: object = export_harness(
                self.yml,
                self.folder,
                config_dir=self.config,
                force=True,  # the window asked about changed outputs before
                progress=self.relay.step.emit,
            )
        except Exception as exc:  # shown in the window; the export of the CLI raises the same
            result = exc
        self.relay.done.emit(result)


def folder_state(store: DocStore, folder: Path | None, config_dir: Path | None = None) -> str:
    """One line on the outputs in `folder`, from its provenance file: current, or out of date
    against the document of the editor (as the export would write it) and the config folder.
    Empty when the folder holds no provenance file of this harness."""
    from hds.adapter import config_for
    from hds.provenance import (
        InputFile,
        check_outputs,
        input_files,
        provenance_path,
        sha256_bytes,
    )

    if folder is None:
        return ""
    stem = store.path.stem if store.path else "harness"
    prov = provenance_path(folder, stem)
    if not prov.is_file():
        return ""
    try:
        doc = [InputFile(f"{stem}.yml", "harness", sha256_bytes(store.doc.to_yaml().encode()))]
        meta = store.doc.to_meta()
        if meta is not None:
            doc.append(InputFile(f"{stem}.meta.yaml", "sidecar", sha256_bytes(meta.encode())))
        kind_config = config_for(config_dir, store.doc.meta)  # the files of its kind too
        # the config files and the library files of library-drift (roadmap R12)
        config = input_files(None, None, kind_config, base=folder, meta=store.doc.meta)
        result = check_outputs(prov, [*doc, *config])
    except (OSError, ValueError) as exc:
        return S.OUTPUTS_UNCHECKED.format(error=exc)
    if result.ok:
        return S.OUTPUTS_CURRENT.format(n=len(result.current))
    first = (result.lines() or [""])[0]
    return S.OUTPUTS_OUT_OF_DATE.format(first=first)


class _FolderRow(QWidget):
    """A folder field with a "Choose…" button."""

    def __init__(self, title: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.title = title
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        self.edit = QLineEdit()
        self.edit.setPlaceholderText(S.FOLDER)
        self.edit.setAccessibleName(title)
        # room for a path of about 40 characters: a narrow field showed its last 20 (VIS-16)
        self.edit.setMinimumWidth(self.edit.fontMetrics().averageCharWidth() * FOLDER_CHARS)
        self.button = QPushButton(icon("open"), S.CHOOSE)
        self.button.setAccessibleDescription(title)
        self.button.setAutoDefault(False)
        self.button.clicked.connect(self.choose)
        row.addWidget(self.edit, 1)
        row.addWidget(self.button)

    def choose(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, self.title, self.edit.text())
        if folder:
            self.edit.setText(folder)

    def folder(self) -> Path | None:
        text = self.edit.text().strip()
        return Path(text) if text else None


class ExportDialog(Dialog):
    """Choose a folder and write the WireViz outputs, the plan (.ods), the rule report and the
    provenance file (`hds.export`, the same as the command line). The questions come first (open
    rule errors, outputs changed by hand, another harness file of the same name), then the
    harness is saved or copied, then the export runs in a worker thread."""

    finished = Signal(object)  # ExportResult, or None when the export stopped

    def __init__(
        self,
        store: DocStore,
        config_dir: Callable[[], Path | None] = lambda: None,
        parent: QWidget | None = None,
        save: Callable[[], bool] | None = None,
    ) -> None:
        super().__init__(S.EXPORT_TITLE, parent)
        self.store = store
        self.config_dir = config_dir
        self.save = save or self._save
        self.exported: ExportResult | None = None
        self._lines: list[str] = []
        self._filled_for: Path | None = None
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(1)
        self._relay = _ExportRelay(self)
        self._relay.step.connect(self._step, Qt.ConnectionType.QueuedConnection)
        self._relay.done.connect(self._done, Qt.ConnectionType.QueuedConnection)
        self.config_line = note_label()
        self.box.addWidget(self.config_line)
        self.box.addWidget(note_label(S.EXPORT_TEXT))
        self.folder = _FolderRow(S.EXPORT_FOLDER)
        self.box.addWidget(self.folder)
        self.state = note_label()
        self.box.addWidget(self.state)
        self.folder.edit.textChanged.connect(self.check_folder)
        # Enter in the folder field exports, as the button (UX-FILES-01)
        self.folder.edit.returnPressed.connect(lambda: self.export())
        self.outcome = note_label()
        self.box.addWidget(self.outcome)
        self.export_button = QPushButton(S.EXPORT)
        mark(self.export_button, "primary")
        # the folder of the outputs on the clipboard, after an export (UX-FILES-04, rule 6)
        self.copy_button = QPushButton(S.COPY_FOLDER_PATH)
        self.copy_button.setVisible(False)
        self.copy_button.clicked.connect(self.copy_folder)
        close = QPushButton(S.CLOSE)
        self.export_button.clicked.connect(lambda _checked=False: self.export())
        close.clicked.connect(self.close)
        self.box.addLayout(_button_row(self.copy_button, self.export_button, close))

    def _save(self) -> bool:
        self.store.save()
        return True

    @property
    def busy(self) -> bool:
        return not self.export_button.isEnabled()

    def present(self) -> None:
        # the folder of this harness: a folder filled in for another harness is replaced (AUD-24)
        path = self.store.path
        if path != self._filled_for and not self.busy:
            self.folder.edit.setText(str(path.parent) if path is not None else "")
            self.outcome.setText("")
            self.copy_button.setVisible(False)
            self._filled_for = path
        self.check_folder()
        super().present()

    def copy_folder(self) -> str | None:
        """Put the folder of the last export on the clipboard. Returns it."""
        if self.exported is None:
            return None
        text = str(self.exported.folder)
        QGuiApplication.clipboard().setText(text)
        self.store.message.emit(S.PATH_COPIED.format(path=text))
        return text

    def check_folder(self) -> str:
        """Show whether the outputs in the folder are current (from its provenance file)."""
        self.config_line.setText(config_line(self.config_dir(), self.store.doc.meta.harness.kind))
        text = folder_state(self.store, self.folder.folder(), self.config_dir())
        self.state.setText(text)
        self.state.setVisible(bool(text))
        return text

    def confirm(self, title: str, text: str, go: str) -> bool:
        """Ask one question; True when the person chooses `go`."""
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle(title)
        box.setText(text)
        yes = box.addButton(go, QMessageBox.ButtonRole.AcceptRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(QMessageBox.StandardButton.Cancel)
        name_controls(box)
        box.exec()
        return box.clickedButton() is yes

    def _show(self, lines: list[str]) -> None:
        self.outcome.setText("\n".join(lines))
        self.adjustSize()  # the text of the outcome can be longer than before (AUD-57)

    def _open_errors(self) -> int:
        """The open errors of the harness in the editor (the same check as Check)."""
        from hds.adapter import HarnessError
        from hds.config import ConfigError

        try:
            return len(run_drc(document_view(self.store, self.config_dir())).errors)
        except (HarnessError, ConfigError, OSError):
            return 0  # the export itself reports why the harness cannot be read

    @staticmethod
    def _changed_text(folder: Path, stem: str, changed: list[str]) -> str:
        """The replace question: the changed outputs, and how many written test results the
        plan holds and where the export keeps it (HF3-04)."""
        from hds.ods import copy_name, plan_path, written_results

        text = S.ASK_CHANGED_TEXT.format(files=", ".join(changed))
        plan = plan_path(folder, stem)
        written = written_results(plan) if plan.name in changed else 0
        if written:
            text = S.ASK_CHANGED_PLAN.format(
                plan=plan.name, n=written, copy=copy_name(plan).name
            ) + ("\n\n" + text if len(changed) > 1 else "")
        return text

    def export(self, wait: bool = False) -> ExportResult | None:
        """Ask, save or copy the harness, and start the export. With `wait`, block until it is
        done and return its result (tests); else the result comes with `finished`."""
        folder = self.folder.folder()
        if self.busy:
            return None
        if folder is None:
            self._show([S.CHOOSE_A_FOLDER])
            return None
        if self.store.is_empty:
            self._show([S.EXPORT_EMPTY])
            return None
        stem = self.store.path.stem if self.store.path else "harness"
        yml = folder / f"{stem}.yml"
        own = self.store.path is not None and yml.resolve() == self.store.path.resolve()
        try:
            changed = modified_outputs(folder, stem)
            if changed and not self.confirm(
                S.ASK_CHANGED_TITLE, self._changed_text(folder, stem, changed), S.ASK_CHANGED_GO
            ):
                self._show([S.EXPORT_CANCELLED])
                return None
            errors = self._open_errors()
            if errors and not self.confirm(
                S.ASK_ERRORS_TITLE,
                S.ASK_ERRORS_TEXT.format(n=errors, name=yml.name),
                S.ASK_ERRORS_GO,
            ):
                self._show([S.EXPORT_CANCELLED])
                return None
            self._lines = []
            if own:  # the Save of the window: it asks about a file changed on disk (AUD-26)
                if not self.store.is_saved or self.store.disk_changed():
                    if not self.save():
                        self._show([S.EXPORT_NOT_SAVED])
                        return None
                    self._lines.append(S.EXPORT_SAVED_FIRST.format(name=yml.name))
            else:
                text = self.store.doc.to_yaml()
                if (
                    yml.is_file()
                    and yml.read_text(encoding="utf-8") != text
                    and not self.confirm(
                        S.ASK_YML_TITLE, S.ASK_YML_TEXT.format(name=yml.name), S.ASK_YML_GO
                    )
                ):  # another harness of the same name (AUD-62)
                    self._show([S.EXPORT_CANCELLED])
                    return None
                folder.mkdir(parents=True, exist_ok=True)
                self.store.doc.copy().save(yml)  # an export: the document keeps its folder
                self._lines.append(S.EXPORT_COPIED.format(name=yml.name))
        except (*EDIT_ERRORS, OSError) as exc:
            self._show([S.EXPORT_STOPPED.format(error=exc)])
            return None
        self.exported = None
        self._busy(True)
        self._pool.start(_ExportJob(self._relay, yml, folder, self.config_dir()))
        if wait:
            self.wait()
        return self.exported

    def wait(self) -> None:
        """Block until the running export is done and its result is shown."""
        self._pool.waitForDone()
        QCoreApplication.sendPostedEvents(self._relay)
        QCoreApplication.processEvents()

    def _busy(self, on: bool) -> None:
        self.export_button.setEnabled(not on)
        self.export_button.setText(S.EXPORT_BUSY if on else S.EXPORT)
        self.folder.setEnabled(not on)
        if on:
            self.copy_button.setVisible(False)  # the folder of the export before
            self.setCursor(Qt.CursorShape.BusyCursor)
            self._show([*self._lines, S.EXPORT_RUNNING.format(step=STEPS[0])])
        else:
            self.unsetCursor()

    def _step(self, name: str) -> None:
        self._show([*self._lines, S.EXPORT_RUNNING.format(step=name)])
        self.store.message.emit(S.EXPORT_RUNNING.format(step=name))

    def _done(self, result: object) -> None:
        self._busy(False)
        if not isinstance(result, ExportResult):
            self._show([*self._lines, S.EXPORT_STOPPED.format(error=result)])
            self.store.message.emit(S.EXPORT_STOPPED.format(error=result))
            self.finished.emit(None)
            return
        self.exported = result
        self.copy_button.setVisible(True)
        folder = result.folder
        n = len(result.files)
        lines = [
            S.EXPORT_WROTE.format(n=n, folder=folder)
            if result.provenance is not None
            else S.EXPORT_WROTE_NO_PROVENANCE.format(n=n, folder=folder),
            *self._lines,
        ]
        if result.kept is not None:
            n, name = result.kept_written, result.kept.name
            lines.append(
                S.EXPORT_KEPT_PLAN.format(n=n, name=name)
                if n
                else S.EXPORT_KEPT_CHANGED.format(name=name)
            )
        if result.rules is not None:
            errors = result.open_errors
            lines.append(S.EXPORT_RULES_OPEN.format(n=errors) if errors else S.EXPORT_RULES_CLEAN)
        if any(f.endswith(".svg") for f in map(str, result.files)):  # the drawing was made
            lines.append(
                S.EXPORT_REVISION.format(revision=result.revision)
                if result.revision
                else S.EXPORT_NO_REVISION
            )
        lines += [S.EXPORT_NOT_DONE.format(step=f) for f in result.failed]
        lines += [
            S.EXPORT_NOT_DONE.format(step=S.PLAN_CHECK.format(problem=p))
            for p in result.plan_problems
        ]
        self._show(lines)
        self.check_folder()
        self.store.message.emit(lines[0] if result.ok else S.EXPORT_SOME_FAILED)
        self.finished.emit(result)


# ---- File > Project report… ---------------------------------------------------------------------
class _ReportRelay(QObject):
    done = Signal(object)  # the Path written, or the exception that stopped the report


class _ReportJob(QRunnable):
    """`hds.project_report` in a worker thread: a folder of many harnesses takes a while, and the
    window stays responsive."""

    def __init__(self, relay: _ReportRelay, folder: Path, path: Path, force: bool = False) -> None:
        super().__init__()
        self.relay = relay
        self.folder = folder
        self.path = path
        self.force = force  # the person agreed to replace filled-in bench rows (HF4-01)

    def run(self) -> None:
        from hds.project_report import read_report, write_report

        try:
            report = read_report(self.folder)
            result: object = (write_report(report, self.path, self.force), report.lines())
        except Exception as exc:  # shown in the window, as the export does
            result = exc
        self.relay.done.emit(result)


class ProjectReportDialog(Dialog):
    """File > Project report…: choose the folder of the harnesses of a project and where to save,
    and write one `.ods` file (`hds.project_report`): the status table of `drc --project`, the
    interfaces, box pins and connection list of `wires --project`, the trace matrix of
    `--trace` and the check of `blocks verify`. One window, no steps; it keeps no path. The
    report reads the saved files: a harness of the folder that is open with unsaved changes is
    named, not saved."""

    finished = Signal(object)  # the Path written, or None

    def __init__(self, store: DocStore, parent: QWidget | None = None) -> None:
        super().__init__(S.REPORT_TITLE, parent)
        self.store = store
        self.written: Path | None = None
        self._kept: Path | None = None  # where the old filled-in report is kept (HF4-01)
        self._filled_for: Path | None = None
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(1)
        self._relay = _ReportRelay(self)
        self._relay.done.connect(self._done, Qt.ConnectionType.QueuedConnection)
        self.box.addWidget(note_label(S.REPORT_TEXT))
        self.folder = _FolderRow(S.REPORT_FOLDER)
        self.box.addWidget(self.folder)
        self.unsaved = note_label()
        self.box.addWidget(self.unsaved)
        self.folder.edit.textChanged.connect(self.check_folder)
        self.folder.edit.returnPressed.connect(lambda: self.write())  # Enter writes (UX-FILES-01)
        self.outcome = note_label()
        self.box.addWidget(self.outcome)
        # the summary of the written report, one line per part: it scrolls at a large text size
        self.summary = QPlainTextEdit()
        self.summary.setReadOnly(True)
        self.summary.setAccessibleName(S.REPORT_SUMMARY)
        self.summary.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.summary.setMinimumWidth(self.summary.fontMetrics().averageCharWidth() * 70)
        self.summary.setFixedHeight(self.summary.fontMetrics().lineSpacing() * 10)
        self.summary.setVisible(False)
        self.box.addWidget(self.summary)
        self.write_button = QPushButton(S.REPORT_WRITE)
        mark(self.write_button, "primary")
        # the path of the written report on the clipboard (UX-FILES-04, rule 6)
        self.copy_button = QPushButton(S.COPY_PATH)
        self.copy_button.setVisible(False)
        self.copy_button.clicked.connect(self.copy_path)
        close = QPushButton(S.CLOSE)
        self.write_button.clicked.connect(lambda _checked=False: self.write())
        close.clicked.connect(self.close)
        self.box.addLayout(_button_row(self.copy_button, self.write_button, close))

    @property
    def busy(self) -> bool:
        return not self.write_button.isEnabled()

    def present(self) -> None:
        # the folder of the open harness: a folder filled in for another harness is replaced
        path = self.store.path
        if path != self._filled_for and not self.busy:
            self.folder.edit.setText(str(path.parent) if path is not None else "")
            self.written = None
            self._show("")
            self._filled_for = path
        self.check_folder()
        super().present()

    def check_folder(self) -> str:
        """Name the open harness when it is in the folder and has unsaved changes."""
        folder = self.folder.folder()
        path = self.store.path
        text = ""
        if (
            folder is not None
            and path is not None
            and not self.store.is_saved
            and path.parent.resolve() == folder.resolve()
        ):
            text = S.REPORT_UNSAVED.format(name=path.name)
        self.unsaved.setText(text)
        self.unsaved.setVisible(bool(text))
        return text

    def copy_path(self) -> str | None:
        """Put the path of the last written report on the clipboard. Returns it."""
        if self.written is None:
            return None
        text = str(self.written)
        QGuiApplication.clipboard().setText(text)
        self.store.message.emit(S.PATH_COPIED.format(path=text))
        return text

    def _show(self, line: str, summary: list[str] | None = None) -> None:
        self.copy_button.setVisible(self.written is not None)
        self.outcome.setText(line)
        self.summary.setPlainText("\n".join(summary or []))
        self.summary.setVisible(bool(summary))
        self.adjustSize()

    def confirm(self, title: str, text: str, go: str) -> bool:
        """Ask one question; True when the person chooses `go` (Cancel is the default)."""
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle(title)
        box.setText(text)
        yes = box.addButton(go, QMessageBox.ButtonRole.AcceptRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(QMessageBox.StandardButton.Cancel)
        name_controls(box)
        box.exec()
        return box.clickedButton() is yes

    def ask_path(self, folder: Path) -> Path | None:
        """Where to save: a file dialog that starts with `<folder name>-project-report.ods` in
        the folder. No path is remembered."""
        from hds.project_report import SUFFIX, default_name

        chosen, _ = QFileDialog.getSaveFileName(
            self, S.REPORT_SAVE_TITLE, str(folder / default_name(folder)), S.REPORT_FILTER
        )
        if not chosen:
            return None
        path = Path(chosen)
        return path if path.suffix.lower() == SUFFIX else path.with_name(path.name + SUFFIX)

    def write(self, path: str | Path | None = None, wait: bool = False) -> Path | None:
        """Ask where to save (`path` skips the question) and write the report in a worker
        thread. With `wait`, block until it is written and return the path (tests); else the
        result comes with `finished`."""
        if self.busy:
            return None
        folder = self.folder.folder()
        if folder is None:
            self._show(S.CHOOSE_A_FOLDER)
            return None
        if not folder.is_dir():
            self._show(S.REPORT_NO_FOLDER.format(folder=folder))
            return None
        target = Path(path) if path is not None else self.ask_path(folder)
        if target is None:
            self._show(S.REPORT_CANCELLED)
            return None
        from hds.mate_sheet import bench_records
        from hds.ods import copy_name

        filled = bench_records(target)
        self._kept = copy_name(target) if filled != 0 else None
        if filled and not self.confirm(
            S.REPORT_BENCH_TITLE,
            S.REPORT_BENCH_TEXT.format(name=target.name, n=filled, copy=copy_name(target).name),
            S.REPORT_BENCH_GO,
        ):  # the bench rows of the old report are never replaced without a word (HF4-01)
            self._show(S.REPORT_CANCELLED)
            return None
        self.written = None
        self._busy(True, folder)
        self._pool.start(_ReportJob(self._relay, folder, target, force=True))
        if wait:
            self.wait()
        return self.written

    def wait(self) -> None:
        """Block until the running report is written and its result is shown."""
        self._pool.waitForDone()
        QCoreApplication.sendPostedEvents(self._relay)
        QCoreApplication.processEvents()

    def _busy(self, on: bool, folder: Path | None = None) -> None:
        self.write_button.setEnabled(not on)
        self.write_button.setText(S.REPORT_BUSY if on else S.REPORT_WRITE)
        self.folder.setEnabled(not on)
        if on:
            self.setCursor(Qt.CursorShape.BusyCursor)
            self._show(S.REPORT_RUNNING.format(folder=folder))
        else:
            self.unsetCursor()

    def _done(self, result: object) -> None:
        self._busy(False)
        if not isinstance(result, tuple):
            line = S.REPORT_STOPPED.format(error=result)
            self._show(line)
            self.store.message.emit(line)
            self.finished.emit(None)
            return
        path, lines = result
        self.written = path
        wrote = S.REPORT_WROTE.format(path=path)
        if self._kept is not None and self._kept.is_file():
            wrote += " " + S.REPORT_KEPT.format(copy=self._kept.name)
        self._show(wrote, [S.REPORT_LINE.format(part=p, result=r) for p, r in lines])
        self.store.message.emit(wrote)
        self.finished.emit(path)


# ---- config and parts ---------------------------------------------------------------------------
def edit_targets() -> list[str]:
    """Each FILE.KEY that the Config window can set, as `config --set` takes it (the config
    files and `library.json`; the source of a value is set in its own field)."""
    from hds.config import EDITABLE_FILES, settable

    return [f"{name}.{key}" for name in EDITABLE_FILES for key in settable(name)]


def import_summary(result: ImportResult) -> str:
    """One short text for the result of a parts import."""
    counts = [
        S.IMPORT_COUNT.format(n=len(names), what=key)
        for key, names in (
            ("added", result.added),
            ("updated", result.updated),
            ("unchanged", result.unchanged),
        )
    ]
    text = S.IMPORT_SUMMARY.format(counts=", ".join(counts))
    if result.problems:
        text += S.IMPORT_LEFT_OUT.format(n=len(result.problems), first=result.problems[0])
    return text


def library_text(folder: Path | None) -> str:
    """The parts library of `parts.json` (`_library`, typed by a person) and the last file that
    `import-parts` read (`_imports`), in one short text."""
    from hds.config import library_record

    lib, imports = library_record(folder)
    parts = [f"{k} {lib[k]}" for k in ("name", "version", "source", "date") if k in lib]
    text = S.LIBRARY_RECORD.format(record=", ".join(parts) if parts else S.LIBRARY_NOT_STATED)
    if imports:
        last = imports[-1]
        more = S.N_IMPORTS.format(n=len(imports)) if len(imports) > 1 else ""
        text += S.LAST_IMPORT.format(file=last["file"], sha=last["sha256"][:12], more=more)
    return text


def _value_text(value: object) -> str:
    """A value as a person types it: a text as it is, anything else as JSON."""
    if value is None:
        return ""
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)


class ConfigDialog(Dialog):
    """Choose the config folder, write the opt-in ECSS profile, import a parts list, set or unset
    one key (the planner of `config --set`).

    The config files are shared by every harness that uses the folder, so each write asks first
    and names the file with its old and new value (AUD-32). A folder that does not exist is made
    only when the person says so. Only "Use folder" changes the folder of the rules
    (`folder_changed`); a write emits `config_written` with its folder."""

    folder_changed = Signal(object)  # Path | None
    config_written = Signal(object)  # Path: the folder whose files were written

    def __init__(
        self,
        folder: Path | None = None,
        parent: QWidget | None = None,
        current: Callable[[], Path | None] | None = None,
    ) -> None:
        super().__init__(S.CONFIG_TITLE, parent)
        self.current = current  # the folder the Workbench uses now (shown at each present)
        self.box.addWidget(note_label(S.CONFIG_TEXT))
        self.folder = _FolderRow(S.CONFIG_FOLDER)
        if folder is not None:
            self.folder.edit.setText(str(folder))
        self.box.addWidget(self.folder)
        self.outcome = note_label()
        self.box.addWidget(self.outcome)
        self.use_button = QPushButton(S.USE_FOLDER)
        mark(self.use_button, "primary")
        self.profile_button = QPushButton(S.WRITE_PROFILE)
        self.profile_button.setToolTip(S.WRITE_PROFILE_TIP)
        self.parts_button = QPushButton(S.IMPORT_PARTS)
        close = QPushButton(S.CLOSE)
        self.use_button.clicked.connect(self.use_folder)
        self.profile_button.clicked.connect(self.write_profile)
        self.parts_button.clicked.connect(self.choose_parts)
        close.clicked.connect(self.close)
        self.box.addLayout(
            _button_row(self.use_button, self.profile_button, self.parts_button, close)
        )
        self.key = QComboBox()
        self.key.addItems(edit_targets())
        self.key.setAccessibleName(S.KEY)
        self.value = QLineEdit()
        self.value.setPlaceholderText(S.VALUE_PLACEHOLDER)
        self.value.setAccessibleName(S.VALUE)
        self.source = QLineEdit()  # `_sources.<key>`: where the value comes from (G6)
        self.source.setPlaceholderText(S.SOURCE_PLACEHOLDER)
        self.source.setAccessibleName(S.SOURCE)
        self.source.returnPressed.connect(lambda: self.set_value())
        form = QFormLayout()
        form.addRow(S.KEY, self.key)
        form.addRow(S.VALUE, self.value)
        form.addRow(S.SOURCE, self.source)
        self.box.addLayout(form)
        self.set_button = QPushButton(S.SET)
        self.set_button.setToolTip(S.SET_TIP)
        self.unset_button = QPushButton(S.UNSET)
        self.set_button.clicked.connect(self.set_value)
        self.unset_button.clicked.connect(self.unset_value)
        self.key.currentTextChanged.connect(self.show_value)
        # the values of the folder in the field, not of the folder before (UX-FILES-07)
        self.folder.edit.textChanged.connect(lambda _t: self.show_value())
        self.value.returnPressed.connect(lambda: self.set_value())  # Enter sets (UX-FILES-01)
        self.box.addLayout(_button_row(self.set_button, self.unset_button))
        self.library = note_label()
        self.box.addWidget(self.library)
        self.show_value()

    def present(self) -> None:
        if self.current is not None:  # the folder in use now, not the one of the last time
            folder = self.current()
            self.folder.edit.setText(str(folder) if folder is not None else "")
            self.outcome.setText("")
            self.show_value()
        super().present()

    def confirm(self, title: str, text: str, go: str) -> bool:
        """Ask one question; True when the person chooses `go` (Cancel is the default)."""
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle(title)
        box.setText(text)
        yes = box.addButton(go, QMessageBox.ButtonRole.AcceptRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(QMessageBox.StandardButton.Cancel)
        name_controls(box)
        box.exec()
        return box.clickedButton() is yes

    def _folder(self, create: bool) -> Path | None:
        """The folder of the field. `create`: a folder that does not exist is made when the
        person says so (a typing mistake must not make a folder)."""
        folder = self.folder.folder()
        if folder is None:
            self.outcome.setText(S.CHOOSE_A_FOLDER)
            return None
        if folder.is_dir():
            return folder
        if not create or not self.confirm(
            S.CREATE_FOLDER_TITLE, S.CREATE_FOLDER_TEXT.format(folder=folder), S.CREATE_FOLDER
        ):
            self.outcome.setText(S.NO_FOLDER.format(folder=folder))
            return None
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            self.outcome.setText(S.NOT_CHANGED.format(error=exc))
            return None
        return folder

    def _written(self, folder: Path, text: str) -> None:
        """After a write: the outcome, and a note when the rules use another folder."""
        current = self.current() if self.current is not None else folder
        if current is None or current.resolve() != folder.resolve():
            shown = current if current is not None else S.NO_CONFIG_FOLDER
            text = f"{text} {S.FOLDER_NOT_IN_USE.format(folder=shown)}"
        self.outcome.setText(text)
        self.config_written.emit(folder)
        self.show_value()

    def use_folder(self) -> Path | None:
        folder = self._folder(create=False)
        if folder is not None:
            self.folder_changed.emit(folder)
            self.outcome.setText(S.RULES_USE_FOLDER.format(folder=folder))
            self.show_value()
        return folder

    def show_value(self) -> None:
        """The value of the chosen key in the folder and its source, and the parts library."""
        from hds.config import current_value, source_target

        folder = self.folder.folder()
        key = self.key.currentText()
        self.value.setText(_value_text(current_value(folder, key)))
        source = source_target(key)
        self.source.setEnabled(source is not None)
        self.source.setText(str(current_value(folder, source) or "") if source else "")
        self.source.setToolTip("" if source else S.SOURCE_NONE)
        self.library.setText(library_text(folder))

    def _source_change(self, remove: bool) -> list[tuple[str, str | None]]:
        """The edit of the source of the chosen key: the typed source when it differs from the
        file; with `remove`, the source goes with its value."""
        from hds.config import current_value, source_target

        target = source_target(self.key.currentText())
        if target is None:
            return []
        old = str(current_value(self.folder.folder(), target) or "")
        new = "" if remove else self.source.text().strip()
        if new == old:
            return []
        return [(target, new or None)]

    def set_value(self) -> list[Path]:
        return self.edit(self.value.text())

    def unset_value(self) -> list[Path]:
        return self.edit(None)

    def edit(self, text: str | None) -> list[Path]:
        """Set (or with None remove) the chosen key and its source: the same planner and checks
        as `config --set`. A refused value changes no file. Asks first, with the file and the
        old and new value."""
        from hds.config import plan_edits

        folder = self._folder(create=True)
        if folder is None:
            return []
        changes = [(self.key.currentText(), text), *self._source_change(text is None)]
        try:
            plan = plan_edits(folder, changes)
        except (OSError, ValueError) as exc:
            self.outcome.setText(S.NOT_CHANGED.format(error=exc))
            return []
        lines = [e.text()[:1].upper() + e.text()[1:] + "." for e in plan.edits]
        changed = [e for e in plan.edits if e.changed]
        if changed:
            files = dict.fromkeys(str(folder / f"{e.file}.json") for e in changed)
            question = S.CONFIRM_SET_TEXT.format(changes=" ".join(lines), files=", ".join(files))
            reviewed = [
                f"{e.file}.json" for e in changed if e.key == "placeholder" and e.new is False
            ]
            if reviewed:
                question += "\n\n" + S.MARKS_REVIEWED.format(file=", ".join(reviewed))
            if not self.confirm(S.CONFIRM_CONFIG_TITLE, question, S.WRITE):
                self.outcome.setText(S.NOTHING_WRITTEN)
                return []
        try:
            written = plan.write()
        except (OSError, ValueError) as exc:
            self.outcome.setText(S.NOT_CHANGED.format(error=exc))
            return []
        self._written(folder, " ".join(lines + plan.notes()))
        return written

    def write_profile(self) -> list[Path]:
        from hds import config

        writer = getattr(config, "write_profile", None)
        profiles = getattr(config, "PROFILES", ())
        if writer is None or not profiles:
            self.outcome.setText(S.PROFILE_MISSING)
            return []
        folder = self._folder(create=True)
        if folder is None:
            return []
        if not self.confirm(
            S.CONFIRM_CONFIG_TITLE, S.CONFIRM_PROFILE_TEXT.format(folder=folder), S.WRITE
        ):
            self.outcome.setText(S.NOTHING_WRITTEN)
            return []
        try:
            written = list(getattr(config, "init_config", lambda d: [])(folder))
            written += list(writer(folder, profiles[0], False))
        except (OSError, ValueError) as exc:
            self.outcome.setText(S.CANNOT_WRITE_PROFILE.format(error=exc))
            return []
        self._written(folder, S.PROFILE_WRITTEN.format(n=len(set(written)), folder=folder))
        return written

    def choose_parts(self) -> None:
        source, _ = QFileDialog.getOpenFileName(self, S.IMPORT_PARTS_TITLE, "", S.PARTS_FILTER)
        if source:
            self.import_parts(Path(source))

    def import_parts(self, source: Path) -> ImportResult | None:
        folder = self._folder(create=True)
        if folder is None:
            return None
        text = S.CONFIRM_IMPORT_TEXT.format(source=source, file=folder / "parts.json")
        if not self.confirm(S.CONFIRM_CONFIG_TITLE, text, S.WRITE):
            self.outcome.setText(S.NOTHING_WRITTEN)
            return None
        try:
            result = import_parts(source, folder)
        except (OSError, ValueError) as exc:
            self.outcome.setText(S.CANNOT_IMPORT_PARTS.format(error=exc))
            return None
        self._written(folder, import_summary(result))
        return result
