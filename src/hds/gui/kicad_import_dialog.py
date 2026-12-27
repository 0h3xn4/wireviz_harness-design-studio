# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The import of a device from a KiCad netlist (`KicadImportDialog`): the connectors that go off
the board ticked, the device name, the pins as they are mapped, the ticked connectors written."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFormLayout, QLineEdit, QPushButton, QTreeWidgetItem, QWidget

from hds.config import KicadSettings
from hds.gui import strings as S
from hds.gui.device_window_base import (
    ITEM,
    _fit,
    _item,
    _tick,
    _ticked,
    _tree,
    ask_replace,
    device_exists,
    valid_name,
)
from hds.gui.dialogs import Dialog, _button_row, note_label
from hds.gui.theme import mark
from hds.library import (
    KicadBoard,
    KicadConnector,
    LibraryError,
    check_name,
    import_kicad,
    kicad_default_selection,
    kicad_device_connectors,
    kicad_unticked_reason,
)
from hds.meta import interface_text


class KicadImportDialog(Dialog):
    """The connectors of a KiCad netlist, ticked as `config/library.json` sets them. "Import"
    writes the ticked ones as a device of the library; nothing is written before."""

    imported = Signal(str)  # the device file written

    def __init__(
        self,
        board: KicadBoard,
        settings: KicadSettings,
        exclude: Sequence[str],
        folder: Callable[[], Path | None],
        confirm_replace: Callable[[str], bool] | None = None,
        name: str = "",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(S.KICAD_TITLE, parent)
        self.board = board
        self.settings = settings
        self.exclude = tuple(exclude)
        self.folder = folder
        self.confirm_replace = confirm_replace or (lambda name: ask_replace(self, name))
        refs = [c.ref for c in board.connectors]
        # the connectors as the device gets them (KicadError for a bad netlist)
        self.records = (
            {c.id: c for c in kicad_device_connectors(board, refs, settings)} if refs else {}
        )
        self.first = kicad_default_selection(board, settings, self.exclude)
        text = note_label(S.KICAD_TEXT)
        text.setMinimumWidth(text.fontMetrics().averageCharWidth() * 70)
        self.box.addWidget(text)
        form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.name = QLineEdit(name or valid_name(board.title, board.source.stem))
        self.name.setPlaceholderText(S.DEVICE_NAME_PLACEHOLDER)
        form.addRow(S.DEVICE_NAME, self.name)
        self.box.addLayout(form)
        self.connectors = _tree(S.KICAD_COLUMNS, S.KICAD_CONNECTORS)
        self.box.addWidget(self.connectors, 1)
        self.pins = _tree(S.KICAD_PIN_COLUMNS, S.DEVICE_PINS)
        self.box.addWidget(self.pins, 1)
        self.outcome = note_label()
        self.box.addWidget(self.outcome)
        self.import_button = QPushButton(S.IMPORT)
        mark(self.import_button, "primary")
        cancel = QPushButton(S.CANCEL)
        self.import_button.clicked.connect(lambda: self.do_import())
        cancel.clicked.connect(self.close)
        self.box.addLayout(_button_row(self.import_button, cancel))
        self._fill()
        self.connectors.currentItemChanged.connect(lambda *_: self._show_pins())
        self.connectors.itemChanged.connect(lambda *_: self._update_buttons())
        self._show_pins()

    def note(self, connector: KicadConnector) -> str:
        """Why `connector` starts unticked, as `kicad_unticked_reason` tells it ("" when it
        starts ticked)."""
        reason = kicad_unticked_reason(connector, self.settings, self.exclude)
        if reason is None:
            return ""
        field = self.settings.select_field
        notes = {
            "exclude of library.json": S.EXCLUDED_NOTE,
            "exclude_footprints of library.json": S.FOOTPRINT_EXCLUDED_NOTE,
            f"the field {field} is not set": S.NO_FIELD_NOTE.format(field=field),
        }
        return notes.get(reason, reason)

    def _fill(self) -> None:
        file = self.board.source.name
        for c in self.board.connectors:
            rec = self.records[c.ref]
            row = [
                c.ref,
                interface_text(rec.interface) or "",
                rec.type or "",
                str(len(c.pins)),
                self.note(c),
            ]
            item = QTreeWidgetItem(row)
            item.setData(0, ITEM, c.ref)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            ticked = c.ref in self.first
            item.setCheckState(0, Qt.CheckState.Checked if ticked else Qt.CheckState.Unchecked)
            self.connectors.addTopLevelItem(item)
        _fit(self.connectors)
        top = self.connectors.topLevelItem(0)
        if top is None:
            patterns = ", ".join(self.settings.references)
            self.outcome.setText(S.KICAD_NO_CONNECTORS.format(file=file, patterns=patterns))
        else:
            self.connectors.setCurrentItem(top)
            n, first = len(self.board.connectors), len(self.first)
            self.outcome.setText(S.KICAD_READ.format(file=file, n=n, ticked=first))

    def connector_item(self, ref: str) -> QTreeWidgetItem | None:
        return _item(self.connectors, ref)

    def tick(self, ref: str, on: bool = True) -> bool:
        """Tick (or untick) a connector. False when the netlist has no such connector."""
        return _tick(self.connectors, ref, on)

    def ticked(self) -> list[str]:
        """The ticked connectors, in the order of the netlist."""
        return _ticked(self.connectors)

    def _show_pins(self) -> None:
        self.pins.clear()
        item = self.connectors.currentItem()
        if item is not None:
            for p in self.records[str(item.data(0, ITEM))].pins:
                row = [p.pin, p.function, p.direction, p.level or S.TO_FILL_IN, p.description]
                self.pins.addTopLevelItem(QTreeWidgetItem([x or "" for x in row]))
            _fit(self.pins)
        self._update_buttons()

    def _update_buttons(self) -> None:
        self.import_button.setEnabled(bool(self.ticked()))

    def do_import(self) -> Path | None:
        """Write the ticked connectors as the device of the name field. Returns its file; None
        when nothing was written (the window tells why)."""
        folder = self.folder()
        if folder is None:
            self.outcome.setText(S.CHOOSE_LIBRARY)
            return None
        refs = self.ticked()
        if not refs:
            self.outcome.setText(S.TICK_A_CONNECTOR)
            return None
        if not self.name.text().strip():
            self.outcome.setText(S.GIVE_DEVICE_NAME)
            return None
        try:
            name = check_name(self.name.text())
        except LibraryError as exc:
            self.outcome.setText(S.CANNOT_IMPORT.format(error=exc))
            return None
        replace = device_exists(folder, name)
        if replace and not self.confirm_replace(name):
            self.outcome.setText(S.NOT_REPLACED.format(name=name))
            return None
        try:
            written, _ = import_kicad(
                self.board.source,
                folder,
                name,
                refs=refs,
                settings=self.settings,
                exclude=self.exclude,
                replace_device=replace,
            )
        except (LibraryError, OSError) as exc:  # KicadError names the file
            self.outcome.setText(S.CANNOT_IMPORT.format(error=exc))
            return None
        self.imported.emit(str(written))
        self.close()
        return written
