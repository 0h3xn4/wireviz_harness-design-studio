# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The devices of the connector library in the Workbench (Edit > Devices…, `hds.library`).

A device is an entry file of the library with the connectors of one unit, for example a board
(`OBC.yml` with J1, J101, J102). Two small non-modal windows:

- `DeviceWindow`: the library folder, the devices, the connectors of the selected device with a
  tick box each (ID, interface, type; a connector that `exclude` of `config/library.json` names
  starts unticked and has the note "excluded"), and the pins of the selected connector (pin,
  function, direction, level, description). "Add to harness" adds the ticked connectors with
  `hds.library.add_device` in ONE undo step (`<DEVICE>_<CONNECTOR>`, with the sidecar mates);
  a name that is taken changes nothing and the window tells why. "Import table…" reads a device
  table (CSV) with `hds.library.import_device`; a row with a problem is named and nothing is
  written. "New device…" opens the second window.
- `NewDeviceDialog`: a device made by hand: its name, a table of its connectors (ID, interface,
  type) and, for the selected connector, a table of its pins (pin, function, direction, level,
  description). Type in the empty last row to add a row; clear the first cell of a row to remove
  it; Ctrl+V pastes a block of cells from a spreadsheet. "Save to library" writes the device with
  `hds.library.save_device`.

A device of the same name is replaced only when the person says so. The device files are pure
WireViz (the data of the pins is in the sidecar next to them); the windows fill in no value."""

from __future__ import annotations

import copy
from collections.abc import Callable, Sequence
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QWidget,
)

from hds.gui import strings as S
from hds.gui.a11y import name_controls
from hds.gui.cell_table import CellModel, CellTable
from hds.gui.commands import EDIT_ERRORS, DocStore, conn_id
from hds.gui.dialogs import Dialog, _button_row, _FolderRow, note_label, place_new
from hds.gui.theme import current_theme, mark
from hds.library import (
    ENTRY_SUFFIXES,
    Device,
    DeviceConnector,
    DevicePin,
    Library,
    LibraryError,
    add_device,
    devices,
    import_device,
    load_library,
    save_device,
)
from hds.yaml_writer import HarnessDoc

ITEM = Qt.ItemDataRole.UserRole
CONNECTOR_WIDTH = len(S.NEW_CONNECTOR_COLUMNS)
PIN_WIDTH = len(S.NEW_PIN_COLUMNS)


def device_exists(folder: Path, name: str) -> bool:
    """True when the library folder has an entry file `name` (`.yml` or `.yaml`)."""
    return any((folder / f"{name.strip()}{s}").exists() for s in ENTRY_SUFFIXES)


def ask_replace(parent: QWidget, name: str) -> bool:
    """True when the person replaces the device `name` of the library."""
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Icon.Warning)
    box.setWindowTitle(S.REPLACE_TITLE)
    box.setText(S.REPLACE_TEXT.format(name=name))
    go = box.addButton(S.REPLACE, QMessageBox.ButtonRole.DestructiveRole)
    box.addButton(QMessageBox.StandardButton.Cancel)
    name_controls(box)
    box.exec()
    return box.clickedButton() is go


def _tree(headers: Sequence[str], name: str) -> QTreeWidget:
    tree = QTreeWidget()
    tree.setHeaderLabels(list(headers))
    tree.setRootIsDecorated(False)
    tree.setAccessibleName(name)
    return tree


class DeviceWindow(Dialog):
    """List the devices of the library, add ticked connectors of one to the harness, import a
    device table, make a device by hand."""

    added = Signal(list)  # the names of the new connectors

    def __init__(
        self,
        store: DocStore,
        config_folder: Callable[[], Path | None] = lambda: None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(S.DEVICES_TITLE, parent)
        self.store = store
        self.config_folder = config_folder
        self.library: Library | None = None
        self.devices: list[Device] = []
        self.new_dialog: NewDeviceDialog | None = None
        text = note_label(S.DEVICES_TEXT)
        # a line of about 70 characters; a width in characters follows the font and the scale
        text.setMinimumWidth(text.fontMetrics().averageCharWidth() * 70)
        self.box.addWidget(text)
        self.folder = _FolderRow(S.LIBRARY_FOLDER)
        self.box.addWidget(self.folder)
        self.device_list = _tree(S.DEVICE_COLUMNS, S.DEVICE_LIST)
        self.connectors = _tree(S.DEVICE_CONNECTOR_COLUMNS, S.DEVICE_CONNECTORS)
        lists = QHBoxLayout()  # the devices at the left of the connectors of the selected one
        lists.setSpacing(current_theme().space(8))
        lists.addWidget(self.device_list, 1)
        lists.addWidget(self.connectors, 2)
        self.box.addLayout(lists, 1)
        self.pins = _tree(S.DEVICE_PIN_COLUMNS, S.DEVICE_PINS)
        self.box.addWidget(self.pins, 1)
        self.outcome = note_label()
        self.box.addWidget(self.outcome)
        self.import_name = QLineEdit()
        self.import_name.setPlaceholderText(S.IMPORT_NAME_PLACEHOLDER)
        self.import_name.setAccessibleName(S.IMPORT_NAME)
        self.box.addWidget(self.import_name)
        self.add_button = QPushButton(S.ADD_TO_HARNESS)
        mark(self.add_button, "primary")
        self.new_button = QPushButton(S.NEW_DEVICE)
        self.import_button = QPushButton(S.IMPORT_TABLE)
        self.import_button.setToolTip(S.IMPORT_TABLE_TIP)
        close = QPushButton(S.CLOSE)
        self.add_button.clicked.connect(self.add_selected)
        self.new_button.clicked.connect(self.new_device)
        self.import_button.clicked.connect(lambda: self.import_table())
        close.clicked.connect(self.close)
        self.box.addLayout(_button_row(self.add_button, self.new_button, self.import_button, close))
        self.folder.edit.textChanged.connect(self.refresh)
        self.device_list.currentItemChanged.connect(self._show_device)
        self.connectors.currentItemChanged.connect(self._show_pins)
        self.connectors.itemChanged.connect(lambda *_: self._update_buttons())
        self._update_buttons()

    # ---- the library ------------------------------------------------------------------------
    def present(self) -> None:
        if not self.folder.edit.text():
            from hds.config import ConfigError, library_folder

            try:
                folder = library_folder(self.config_folder())
            except ConfigError as exc:
                self.outcome.setText(str(exc))
                folder = None
            if folder is not None:
                self.folder.edit.setText(str(folder))  # refresh() follows
            elif not self.outcome.text():
                self.refresh()  # tells the person to choose the folder
        else:
            self.refresh()  # the files can have changed since the window was open
        super().present()

    def exclude(self) -> tuple[str, ...]:
        """The `exclude` of `config/library.json` (empty when it cannot be read: the window
        tells why)."""
        from hds.config import ConfigError, library_exclude

        try:
            return library_exclude(self.config_folder())
        except ConfigError as exc:
            self.outcome.setText(S.EXCLUDE_UNREADABLE.format(error=exc))
            return ()

    def refresh(self) -> list[Device]:
        """Read the library folder again. Returns its devices."""
        folder = self.folder.folder()
        current = self.selected_device()
        self.library = None
        self.devices = []
        if folder is None:
            self.outcome.setText(S.CHOOSE_LIBRARY)
        elif not folder.is_dir():
            self.outcome.setText(S.NO_FOLDER.format(folder=folder))
        else:
            try:
                self.library = load_library(folder)
            except (OSError, ValueError) as exc:
                self.outcome.setText(S.CANNOT_READ_LIBRARY.format(error=exc))
            else:
                problems = self.library.problems
                text = S.N_DEVICES.format(n=len(devices(self.library)))
                if problems:
                    path, why = problems[0]
                    text += S.UNREADABLE_FILES.format(n=len(problems), name=path.name, why=why)
                self.outcome.setText(text)
                exclude = self.exclude()
                self.devices = devices(self.library, exclude)
        self.device_list.clear()
        for d in self.devices:
            item = QTreeWidgetItem([d.name, str(len(d.connectors))])
            item.setData(0, ITEM, d.name)
            self.device_list.addTopLevelItem(item)
        for i in range(len(S.DEVICE_COLUMNS)):
            self.device_list.resizeColumnToContents(i)
        top = self.device_list.topLevelItem(0)
        if not (current is not None and self.select_device(current.name)) and top is not None:
            self.device_list.setCurrentItem(top)
        self._show_device()
        return self.devices

    def selected_device(self) -> Device | None:
        item = self.device_list.currentItem()
        if item is None:
            return None
        name = item.data(0, ITEM)
        return next((d for d in self.devices if d.name == name), None)

    def select_device(self, name: str) -> bool:
        for i in range(self.device_list.topLevelItemCount()):
            item = self.device_list.topLevelItem(i)
            if item is not None and item.data(0, ITEM) == name:
                self.device_list.setCurrentItem(item)
                return True
        return False

    def _show_device(self) -> None:
        """The connectors of the selected device, ticked unless excluded."""
        device = self.selected_device()
        self.connectors.blockSignals(True)
        self.connectors.clear()
        if device is not None:
            for e in device.entries:
                excluded = e.connector in device.excluded
                item = QTreeWidgetItem(
                    [
                        e.connector,
                        e.connector_meta.interface or "",
                        e.type or "",
                        S.EXCLUDED_NOTE if excluded else "",
                    ]
                )
                item.setData(0, ITEM, e.connector)
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(
                    0, Qt.CheckState.Unchecked if excluded else Qt.CheckState.Checked
                )
                self.connectors.addTopLevelItem(item)
            for i in range(len(S.DEVICE_CONNECTOR_COLUMNS)):
                self.connectors.resizeColumnToContents(i)
            top = self.connectors.topLevelItem(0)
            if top is not None:
                self.connectors.setCurrentItem(top)
        self.connectors.blockSignals(False)
        self._show_pins()

    def connector_item(self, connector: str) -> QTreeWidgetItem | None:
        for i in range(self.connectors.topLevelItemCount()):
            item = self.connectors.topLevelItem(i)
            if item is not None and item.data(0, ITEM) == connector:
                return item
        return None

    def tick(self, connector: str, on: bool = True) -> bool:
        """Tick (or untick) a connector of the selected device. False when there is none."""
        item = self.connector_item(connector)
        if item is None:
            return False
        item.setCheckState(0, Qt.CheckState.Checked if on else Qt.CheckState.Unchecked)
        return True

    def ticked(self) -> list[str]:
        """The ticked connectors, in the order of the device."""
        out = []
        for i in range(self.connectors.topLevelItemCount()):
            item = self.connectors.topLevelItem(i)
            if item is not None and item.checkState(0) == Qt.CheckState.Checked:
                out.append(str(item.data(0, ITEM)))
        return out

    def _show_pins(self) -> None:
        self.pins.clear()
        device = self.selected_device()
        item = self.connectors.currentItem()
        if device is not None and item is not None:
            entry = device.entry(str(item.data(0, ITEM)))
            for pin in entry.pins:
                rec = entry.pin(pin)
                row = [pin, rec.function, rec.direction, rec.level, rec.description]
                self.pins.addTopLevelItem(QTreeWidgetItem([x or "" for x in row]))
            for i in range(len(S.DEVICE_PIN_COLUMNS)):
                self.pins.resizeColumnToContents(i)
        self._update_buttons()

    def _update_buttons(self) -> None:
        self.add_button.setEnabled(self.selected_device() is not None and bool(self.ticked()))

    # ---- add, import, new -------------------------------------------------------------------
    def add_selected(self) -> list[str] | None:
        """Add the ticked connectors of the selected device in ONE undo step. Returns the new
        names; None when nothing was added (the window tells why)."""
        device = self.selected_device()
        if device is None:
            self.outcome.setText(S.SELECT_DEVICE)
            return None
        wanted = self.ticked()
        if not wanted:
            self.outcome.setText(S.TICK_A_CONNECTOR)
            return None
        problem: list[str] = []

        def edit(doc: HarnessDoc) -> list[str]:
            try:
                names = add_device(doc, device, wanted)
            except EDIT_ERRORS as exc:
                problem.append(str(exc))
                raise
            for name in names:
                place_new(doc, name)
            return names

        what = S.UNDO_ADD_DEVICE.format(n=len(wanted), device=device.name)
        names = self.store.apply(what, edit)
        if names is None:
            self.outcome.setText(S.CANNOT_ADD_DEVICE.format(error=problem[0] if problem else ""))
            return None
        self.store.select([conn_id(n) for n in names])
        self.outcome.setText(S.ADDED_DEVICE.format(names=", ".join(names)))
        self.store.message.emit(S.ADDED_DEVICE_STATUS.format(n=len(names), device=device.name))
        self.added.emit(names)
        return names

    def ask_replace(self, name: str) -> bool:
        """True when the person replaces the device `name` of the library."""
        return ask_replace(self, name)

    def import_table(self, path: str | Path | None = None) -> Path | None:
        """Import a device table (CSV) as the device of the name field (default: the file name).
        Returns the device file; None when nothing was written (the window tells why)."""
        folder = self.folder.folder()
        if folder is None:
            self.outcome.setText(S.CHOOSE_LIBRARY)
            return None
        if path is None:
            chosen, _ = QFileDialog.getOpenFileName(self, S.IMPORT_TABLE, "", S.TABLE_FILTER)
            if not chosen:
                return None
            path = chosen
        table = Path(path)
        name = self.import_name.text().strip() or table.stem
        replace = device_exists(folder, name)
        if replace and not self.ask_replace(name):
            self.outcome.setText(S.NOT_REPLACED.format(name=name))
            return None
        try:
            written, _ = import_device(table, folder, name, replace_device=replace)
        except (LibraryError, OSError) as exc:  # DeviceTableError names the row
            self.outcome.setText(S.CANNOT_IMPORT.format(error=exc))
            return None
        self.import_name.clear()
        self.refresh()
        self.select_device(written.stem)
        self.outcome.setText(S.IMPORTED_DEVICE.format(name=written.stem, file=written.name))
        return written

    def new_device(self) -> NewDeviceDialog:
        """The window that makes a device by hand (one window; it keeps what was typed)."""
        if self.new_dialog is None:
            self.new_dialog = NewDeviceDialog(
                self.folder.folder, lambda name: self.ask_replace(name), self
            )
            self.new_dialog.saved.connect(self._saved)
        self.new_dialog.present()
        return self.new_dialog

    def _saved(self, name: str) -> None:
        self.refresh()
        self.select_device(name)


class NewDeviceDialog(Dialog):
    """A device made by hand: its name, its connectors and the pins of each. Nothing goes into
    the library before "Save to library"."""

    saved = Signal(str)  # the name of the device written

    def __init__(
        self,
        folder: Callable[[], Path | None],
        confirm_replace: Callable[[str], bool] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(S.NEW_DEVICE_TITLE, parent)
        self.folder = folder
        self.confirm_replace = confirm_replace or (lambda name: ask_replace(self, name))
        self.connector_rows: list[list[str]] = []  # ID, interface, type
        self.pin_rows: list[list[list[str]]] = []  # for each connector: its pin rows
        text = note_label(S.NEW_DEVICE_TEXT)
        text.setMinimumWidth(text.fontMetrics().averageCharWidth() * 70)
        self.box.addWidget(text)
        form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.name = QLineEdit()
        self.name.setPlaceholderText(S.DEVICE_NAME_PLACEHOLDER)
        form.addRow(S.DEVICE_NAME, self.name)
        self.box.addLayout(form)
        self.connector_table = self._table(
            S.NEW_CONNECTOR_COLUMNS, S.DEVICE_CONNECTORS, self.edit_connector, self.paste_connectors
        )
        self.connector_table.fit_rows = 4
        self.box.addWidget(self.connector_table, 1)
        self.pins_label = QLabel(S.SELECT_CONNECTOR_FOR_PINS)
        self.box.addWidget(self.pins_label)
        self.pin_table = self._table(
            S.NEW_PIN_COLUMNS, S.DEVICE_PINS, self.edit_pin, self.paste_pins
        )
        self.box.addWidget(self.pin_table, 2)
        self.outcome = note_label()
        self.box.addWidget(self.outcome)
        self.save_button = QPushButton(S.SAVE_DEVICE)
        mark(self.save_button, "primary")
        close = QPushButton(S.CLOSE)
        self.save_button.clicked.connect(self.save)
        close.clicked.connect(self.close)
        self.box.addLayout(_button_row(self.save_button, close))
        selection = self.connector_table.selectionModel()
        selection.currentRowChanged.connect(lambda *_: self._show_pins())
        self._show()

    def _table(
        self,
        headers: Sequence[str],
        name: str,
        edit: Callable[[int, int, str], bool],
        paste: Callable[[int, int, list[list[str]]], bool],
    ) -> CellTable:
        table = CellTable(CellModel(headers, self, on_edit=edit), name, on_paste=paste, fit_rows=6)
        header = table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header.setStretchLastSection(True)
        return table

    # ---- what is shown ----------------------------------------------------------------------
    def current_connector(self) -> int | None:
        """The row of the connector whose pins are shown (None: the empty last row or none)."""
        index = self.connector_table.currentIndex()
        row = index.row() if index.isValid() else -1
        return row if 0 <= row < len(self.connector_rows) else None

    def select_connector(self, row: int) -> None:
        self.connector_table.setCurrentIndex(self.connector_table.cells.index(row, 0))
        self._show_pins()

    def _show(self) -> None:
        self.connector_table.cells.set_rows([*self.connector_rows, []])
        self._show_pins()

    def _show_pins(self) -> None:
        c = self.current_connector()
        if c is None:
            self.pin_table.cells.set_rows([])
            self.pin_table.setEnabled(False)
            self.pins_label.setText(S.SELECT_CONNECTOR_FOR_PINS)
            return
        self.pin_table.setEnabled(True)
        self.pins_label.setText(S.PINS_OF.format(cid=self.connector_rows[c][0]))
        self.pin_table.cells.set_rows([*self.pin_rows[c], []])

    # ---- edits (in memory; nothing is written before Save) -----------------------------------
    @staticmethod
    def put(
        rows: list[list[str]],
        row: int,
        column: int,
        block: list[list[str]],
        width: int,
        first: str,
    ) -> tuple[list[list[str]], list[int | None]] | str:
        """`rows` with the cells of `block` put in from (`row`, `column`), and for each new row
        its row in `rows` (None: a row added at the end). A row whose first cell becomes empty
        is removed. A text is the reason of a refusal: a block too wide, or a new row without
        its first cell (`first`)."""
        if not 0 <= row <= len(rows) or not 0 <= column < width:
            return S.PASTE_SELECT_CELL
        widest = max((len(line) for line in block), default=0)
        if column + widest > width:
            return S.PASTE_TOO_WIDE.format(columns=widest, room=width - column)
        new = copy.deepcopy(rows)
        for i, line in enumerate(block):
            r = row + i
            if r == len(new):
                new.append([""] * width)
            for j, text in enumerate(line):
                new[r][column + j] = text.strip()
            if r >= len(rows) and not new[r][0]:
                return first
        kept = [i for i, r in enumerate(new) if r[0]]
        return [new[i] for i in kept], [i if i < len(rows) else None for i in kept]

    def _change(
        self, rows: list[list[str]], row: int, column: int, block: list[list[str]], width: int
    ) -> tuple[list[list[str]], list[int | None]] | None:
        first = S.CONNECTOR_FIRST if rows is self.connector_rows else S.PIN_FIRST
        result = self.put(rows, row, column, block, width, first)
        if isinstance(result, str):
            self.outcome.setText(S.NOT_CHANGED_NOTHING.format(error=result))
            return None
        self.outcome.setText("")
        return result

    def _connectors(self, row: int, column: int, block: list[list[str]]) -> bool:
        current = self.current_connector()
        result = self._change(self.connector_rows, row, column, block, CONNECTOR_WIDTH)
        if result is None:
            self._show()
            return False
        new, kept = result
        self.pin_rows = [self.pin_rows[k] if k is not None else [] for k in kept]
        self.connector_rows = new
        self._show()
        if current is not None and current in kept:
            self.select_connector(kept.index(current))
        return True

    def edit_connector(self, row: int, column: int, text: str) -> bool:
        """Set one cell of the connector table (the empty last row adds a connector)."""
        return self._connectors(row, column, [[text]])

    def paste_connectors(self, row: int, column: int, block: list[list[str]]) -> bool:
        if not any(any(c for c in line) for line in block):
            self.outcome.setText(S.NOT_CHANGED_NOTHING.format(error=S.PASTE_NO_CELLS))
            return False
        return self._connectors(row, column, block)

    def _pins(self, row: int, column: int, block: list[list[str]]) -> bool:
        c = self.current_connector()
        if c is None:
            self.outcome.setText(S.NOT_CHANGED_NOTHING.format(error=S.SELECT_CONNECTOR_FOR_PINS))
            return False
        result = self._change(self.pin_rows[c], row, column, block, PIN_WIDTH)
        if result is not None:
            self.pin_rows[c] = result[0]
        self._show_pins()
        return result is not None

    def edit_pin(self, row: int, column: int, text: str) -> bool:
        """Set one cell of the pin table of the selected connector (the empty last row adds a
        pin)."""
        return self._pins(row, column, [[text]])

    def paste_pins(self, row: int, column: int, block: list[list[str]]) -> bool:
        if not any(any(c for c in line) for line in block):
            self.outcome.setText(S.NOT_CHANGED_NOTHING.format(error=S.PASTE_NO_CELLS))
            return False
        return self._pins(row, column, block)

    # ---- the device -------------------------------------------------------------------------
    def device(self) -> list[DeviceConnector]:
        """The connectors as typed (the checks are those of `save_device`)."""
        out = []
        for (cid, interface, ctype), pins in zip(self.connector_rows, self.pin_rows, strict=True):
            out.append(
                DeviceConnector(
                    cid,
                    interface=interface or None,
                    type=ctype or None,
                    pins=tuple(
                        DevicePin(
                            p[0],
                            function=p[1] or None,
                            direction=p[2] or None,
                            level=p[3] or None,
                            description=p[4] or None,
                        )
                        for p in pins
                    ),
                )
            )
        return out

    def load(self, connectors: Sequence[DeviceConnector]) -> None:
        """Show `connectors` (for example of a device table) in the tables."""
        self.connector_rows = [[c.id, c.interface or "", c.type or ""] for c in connectors]
        self.pin_rows = [
            [
                [p.pin, p.function or "", p.direction or "", p.level or "", p.description or ""]
                for p in c.pins
            ]
            for c in connectors
        ]
        self._show()
        if connectors:
            self.select_connector(0)

    def save(self) -> Path | None:
        """Write the device to the library. Returns its file; None when nothing was written
        (the window tells why)."""
        folder = self.folder()
        name = self.name.text().strip()
        if folder is None:
            self.outcome.setText(S.CHOOSE_LIBRARY)
            return None
        if not name:
            self.outcome.setText(S.GIVE_DEVICE_NAME)
            return None
        replace = device_exists(folder, name)
        if replace and not self.confirm_replace(name):
            self.outcome.setText(S.NOT_REPLACED.format(name=name))
            return None
        try:
            written, _ = save_device(folder, name, self.device(), replace_device=replace)
        except (LibraryError, OSError) as exc:
            self.outcome.setText(S.CANNOT_SAVE_DEVICE.format(error=exc))
            return None
        self.outcome.setText(S.SAVED_DEVICE.format(name=written.stem, file=written.name))
        self.saved.emit(written.stem)
        return written
