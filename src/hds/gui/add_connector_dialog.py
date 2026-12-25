# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The window Add connector: a connector from the parts list or the library, or a new one."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from typing import Any

from PySide6.QtCore import QEvent, Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QCompleter,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QWidget,
)

from hds.drc.parts import wireviz_part
from hds.gui import strings as S
from hds.gui.a11y import status_hushed
from hds.gui.commands import EDIT_ERRORS, DocStore, conn_id
from hds.gui.dialogs import (
    Dialog,
    _button_row,
    fit_popup,
    note_label,
    part_details,
    part_item,
    parts_for,
    place_new,
)
from hds.gui.theme import current_theme, mark
from hds.library import Library, LibraryEntry, add_entry, entry_device, next_entry_name
from hds.yaml_writer import HarnessDoc


# ---- add a connector ----------------------------------------------------------------------------
class AddConnectorDialog(Dialog):
    """From library (a connector of the connector library, `hds.library`), name, pins (`8`,
    `1-8`, `A1-A8`, `1, 2, GND`), type, subtype and, when a reviewed `parts.json` is loaded, the
    part: the generic parts of the materials list first, marked "(generic)" (R98). A picked part
    goes into the sidecar `part_id` and into the WireViz part fields `pn` (the part ID), `mpn`
    and `manufacturer` (`hds.drc.parts.wireviz_part`), so that the WireViz BOM lists it. "Add"
    adds one connector in one undo step; the dialog stays open for the next one.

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
        refused: Callable[[], bool] = lambda: False,
    ) -> None:
        super().__init__(S.ADD_CONNECTOR_TITLE, parent)
        self.store = store
        self.refused = refused  # True (and the status bar says why): Add changes nothing now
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
        label = form.labelForField(source_row)
        if isinstance(label, QLabel):
            label.setBuddy(self.source)  # the box, not its row: a screen reader names it so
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
            self.part.addItem(part_item(pid, rec), pid)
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
        text = part_details(pid, self._parts.get(pid)) if pid else ""
        if pid:
            fields = ", ".join(
                f"{k} {v}" for k, v in wireviz_part(pid, self._parts.get(pid)).items()
            )
            text += " " + S.PART_WRITES.format(fields=fields, pid=pid)
        self.part_note.setText(text)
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
        """Add the connector. Returns its name, or None (the reason is shown in the dialog, or
        in the status bar when the connection overview shows: FU-02)."""
        with status_hushed():  # the note says it; the status bar only shows it (A11Y3-04)
            refused = self.refused()
        if refused:  # the window was opened on the drawing and stays open (HF8-09)
            # it says why itself, not only the status bar: no stale "Added XJ1." (HF9-15)
            self.note.setText(
                S.OVERVIEW_REFUSED.format(what=S.OVERVIEW_REFUSED_WHAT["add_connector"])
            )
            return None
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
                doc.set_connector(cid, **wireviz_part(part, self._parts.get(part)))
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
