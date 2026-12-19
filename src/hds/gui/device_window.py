# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The devices of the connector library in the Workbench (Insert > Devices…, `hds.library`).

A device is an entry file of the library with the connectors of one unit, for example a board
(`OBC.yml` with J1, J101, J102). Two small non-modal windows:

- `DeviceWindow`: the library folder, the devices, the connectors of the selected device with a
  tick box each (ID, interface, type; a connector that `exclude` of `config/library.json` names
  starts unticked and has the note "excluded"), and the pins of the selected connector (pin,
  function, direction, level, description). "Add to harness" adds the ticked connectors with
  `hds.library.add_device` in ONE undo step (`<DEVICE>_<CONNECTOR>`, with the sidecar mates);
  a name that is taken changes nothing and the window tells why. "Import table…" reads a device
  table (`.csv` or `.ods`) with `hds.library.import_device`; a row with a problem is named and
  nothing is written. A KiCad netlist (`.net`) opens `KicadImportDialog`. "New device…" opens
  the second window empty, "Edit device…" with the selected device ("Remove device…" removes it
  from the library after a question that names the harnesses of the folder that use it; the
  files keep their `.bak`), and Insert > Save as
  device… (`save_selection_as_device`) with the connectors selected in the harness
  (`hds.library.device_from_harness`).
- `NewDeviceDialog`: a whole device in the tool (example gap G4): its name, a table of its
  connectors (`CONNECTOR_KEYS`: ID, interface, the WireViz part, the box connector, the part ID,
  the ICD, depth, length point, mating cycles, pin rows) and, for the selected connector, a
  table of its pins (`PIN_KEYS`: pin, signal, function, direction, level, role, current,
  description, contact part, colour, notes). Type in the empty last row to add a row; clear the
  first cell of a row to remove it; Ctrl+V pastes a block of cells from a spreadsheet. "Save to
  library" writes the device with `hds.library.save_device`. What a loaded device holds beyond
  the columns (a picture, notes, other sidecar fields) is kept as it was. One Manufacturer column
  gives both the WireViz `manufacturer` and the sidecar one (the harness plan reads that).
- `KicadImportDialog`: the import of a device from a KiCad netlist. A netlist has all the parts of
  the board; the person ticks the connectors that go off the board (the first ticks are those of
  `hds.library.kicad_default_selection` with `exclude` and `kicad` of `config/library.json`; an
  unticked one tells why). The device name (default: the board title, else the file name), the
  candidate connectors (ID, interface, type, number of pins) and the pins of the selected one as
  `hds.library.kicad_device_connectors` maps them (the level is "to fill in"). "Import" writes
  the ticked connectors with `hds.library.import_kicad`.

A device of the same name is replaced only when the person says so. The device files are pure
WireViz (the data of the pins is in the sidecar next to them); the windows fill in no value."""

from __future__ import annotations

import copy
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut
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
from shiboken6 import isValid

from hds.config import KicadSettings
from hds.file_names import windows_device
from hds.gui import strings as S
from hds.gui.a11y import name_controls
from hds.gui.cell_table import CellModel, CellTable, put_block
from hds.gui.commands import EDIT_ERRORS, DocStore, conn_id, split_id
from hds.gui.dialogs import (
    Dialog,
    MessageBox,
    _button_row,
    _FolderRow,
    note_label,
    place_new,
    widen,
)
from hds.gui.theme import current_theme, mark
from hds.library import (
    DEVICE_FIELDS,
    ENTRY_SUFFIXES,
    Device,
    DeviceConnector,
    DevicePin,
    KicadBoard,
    KicadConnector,
    Library,
    LibraryError,
    add_device,
    check_name,
    device_connectors,
    device_from_harness,
    devices,
    harnesses_using_device,
    import_device,
    import_kicad,
    kicad_default_selection,
    kicad_device_connectors,
    kicad_unticked_reason,
    load_library,
    merged_device,
    read_device,
    read_kicad_netlist,
    save_device,
    snapshot,
)
from hds.yaml_writer import HarnessDoc

ITEM = Qt.ItemDataRole.UserRole
# The columns of the connector table and of the pin table of `NewDeviceDialog`: the fields of
# `hds.library.DeviceConnector` (`id`, `interface`, the WireViz part, `DEVICE_FIELDS`) and of
# `hds.library.DevicePin`.
CONNECTOR_KEYS = (
    "id", "interface", "type", "subtype", "box_type", "box_gender", "pn", "manufacturer", "mpn",
    "part_id", "icd_doc", "icd_version", "icd_link", "depth_mm", "length_to",
    "max_mating_cycles", "rows",
)  # fmt: skip
PIN_KEYS = (
    "pin", "signal", "function", "direction", "level", "role", "current_a", "description",
    "contact_part", "colour", "notes",
)  # fmt: skip
CONNECTOR_WIDTH = len(CONNECTOR_KEYS)
PIN_WIDTH = len(PIN_KEYS)
_PART_KEYS = ("type", "subtype", "pn", "mpn")  # WireViz; manufacturer is WireViz and sidecar

NETLIST_SUFFIXES = (".net",)  # a KiCad netlist; any other file is a device table
_NOT_IN_NAME = re.compile(r"[^A-Za-z0-9_.+-]+")


def device_exists(folder: Path, name: str) -> bool:
    """True when the library folder has an entry file `name` (`.yml` or `.yaml`)."""
    return any((folder / f"{name.strip()}{s}").exists() for s in ENTRY_SUFFIXES)


def ask_replace(parent: QWidget, name: str) -> bool:
    """True when the person replaces the device `name` of the library."""
    box = MessageBox(parent)
    box.setIcon(QMessageBox.Icon.Warning)
    box.setWindowTitle(S.REPLACE_TITLE)
    box.setText(S.REPLACE_TEXT.format(name=name))
    go = box.addButton(S.REPLACE, QMessageBox.ButtonRole.DestructiveRole)
    box.addButton(QMessageBox.StandardButton.Cancel)
    name_controls(box)
    box.exec()
    return box.clickedButton() is go


def valid_name(*texts: str | None) -> str:
    """The first of `texts` that makes a valid device name when each run of other characters
    becomes `_` (a board title "OBC board" gives `OBC_board`). Empty when none does."""
    for text in texts:
        name = _NOT_IN_NAME.sub("_", (text or "").strip()).strip("._")
        if windows_device(name) is not None:  # a board titled "AUX" is not offered as AUX.yml
            continue
        try:
            return check_name(name)
        except LibraryError:
            continue
    return ""


def _tree(headers: Sequence[str], name: str) -> QTreeWidget:
    tree = QTreeWidget()
    tree.setHeaderLabels(list(headers))
    tree.setRootIsDecorated(False)
    tree.setAccessibleName(name)
    return tree


def _item(tree: QTreeWidget, key: str) -> QTreeWidgetItem | None:
    """The row of `tree` whose key (the data of column 0) is `key`."""
    for i in range(tree.topLevelItemCount()):
        item = tree.topLevelItem(i)
        if item is not None and item.data(0, ITEM) == key:
            return item
    return None


def _tick(tree: QTreeWidget, key: str, on: bool) -> bool:
    item = _item(tree, key)
    if item is None:
        return False
    item.setCheckState(0, Qt.CheckState.Checked if on else Qt.CheckState.Unchecked)
    return True


def _ticked(tree: QTreeWidget) -> list[str]:
    """The keys of the ticked rows of `tree`, in their order."""
    out = []
    for i in range(tree.topLevelItemCount()):
        item = tree.topLevelItem(i)
        if item is not None and item.checkState(0) == Qt.CheckState.Checked:
            out.append(str(item.data(0, ITEM)))
    return out


def _number_text(value: object) -> str:
    """A value of a table cell: `9.5`, `500`, `1.5`; a whole float without `.0`."""
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def box_text(meta: object) -> str:
    """The box connector of a device connector: its type and gender (`D-sub 9 male`)."""
    words = [getattr(meta, "box_type", None), getattr(meta, "box_gender", None)]
    return " ".join(str(w) for w in words if w)


def _fit(tree: QTreeWidget) -> None:
    for i in range(tree.columnCount()):
        tree.resizeColumnToContents(i)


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
        # the open windows of "Edit device…" (by device) and "Save as device…": each keeps
        # what was typed until it is closed
        self.drafts: list[NewDeviceDialog] = []
        self.kicad_dialog: KicadImportDialog | None = None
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
        self.edit_button = QPushButton(S.EDIT_DEVICE)
        self.edit_button.setToolTip(S.EDIT_DEVICE_TIP)
        self.remove_button = QPushButton(S.REMOVE_DEVICE)
        self.remove_button.setToolTip(S.REMOVE_DEVICE_TIP)
        self.import_button = QPushButton(S.IMPORT_TABLE)
        self.import_button.setToolTip(S.IMPORT_TABLE_TIP)
        close = QPushButton(S.CLOSE)
        self.add_button.clicked.connect(self.add_selected)
        self.new_button.clicked.connect(self.new_device)
        self.edit_button.clicked.connect(lambda: self.edit_device())
        self.remove_button.clicked.connect(lambda: self.remove_device())
        self.import_button.clicked.connect(lambda: self.import_table())
        close.clicked.connect(self.close)
        self.box.addLayout(
            _button_row(
                self.add_button,
                self.new_button,
                self.edit_button,
                self.remove_button,
                self.import_button,
                close,
            )
        )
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
                n = len(devices(self.library))
                text = S.ONE_DEVICE if n == 1 else S.N_DEVICES.format(n=n)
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
                        box_text(e.connector_meta),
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
        return _item(self.connectors, connector)

    def tick(self, connector: str, on: bool = True) -> bool:
        """Tick (or untick) a connector of the selected device. False when there is none."""
        return _tick(self.connectors, connector, on)

    def ticked(self) -> list[str]:
        """The ticked connectors, in the order of the device."""
        return _ticked(self.connectors)

    def _show_pins(self) -> None:
        self.pins.clear()
        device = self.selected_device()
        item = self.connectors.currentItem()
        if device is not None and item is not None:
            entry = device.entry(str(item.data(0, ITEM)))
            for pin in entry.pins:
                rec = entry.pin(pin)
                row = [
                    pin,
                    entry.signals.get(pin),
                    rec.function,
                    rec.direction,
                    rec.level,
                    rec.role,
                    _number_text(rec.current_a),
                    rec.description,
                ]
                self.pins.addTopLevelItem(QTreeWidgetItem([x or "" for x in row]))
            for i in range(len(S.DEVICE_PIN_COLUMNS)):
                self.pins.resizeColumnToContents(i)
        self._update_buttons()

    def _update_buttons(self) -> None:
        self.add_button.setEnabled(self.selected_device() is not None and bool(self.ticked()))
        self.edit_button.setEnabled(self.selected_device() is not None)
        self.remove_button.setEnabled(self.selected_device() is not None)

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
        """Import a device table (`.csv` or `.ods`) as the device of the name field (default:
        the file name). Returns the device file; None when nothing was written (the window tells
        why). A KiCad netlist (`.net`) opens the window of `import_netlist` and writes nothing
        yet."""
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
        if table.suffix.lower() in NETLIST_SUFFIXES:
            self.import_netlist(table)
            return None
        name = self.import_name.text().strip() or table.stem
        replace = device_exists(folder, name)
        if replace and not self.ask_replace(name):
            self.outcome.setText(S.NOT_REPLACED.format(name=name))
            return None
        from hds.config import ConfigError, load_config, pin_table_words

        report: list[str] = []
        try:  # the team's headings and direction words (naming.json, R104 TPL-05)
            words, aliases = pin_table_words(load_config(self.config_folder()))
            written, _ = import_device(
                table, folder, name, replace_device=replace, words=words, aliases=aliases,
                report=report,
            )  # fmt: skip
        except (LibraryError, ConfigError, OSError) as exc:  # DeviceTableError names the row
            self.outcome.setText(S.CANNOT_IMPORT.format(error=exc))
            return None
        self._imported(str(written))
        if report:
            self.outcome.setText(
                f"{self.outcome.text()} {S.DIRECTION_WORDS_BECAME.format(words='; '.join(report))}"
            )
        return written

    def import_netlist(self, path: str | Path) -> KicadImportDialog | None:
        """Read a KiCad netlist and open the window where the person ticks the connectors to
        import. None when the netlist or `config/library.json` cannot be read (the window tells
        why; nothing is written)."""
        from hds.config import ConfigError, library_exclude, library_kicad

        try:
            settings = library_kicad(self.config_folder())
            exclude = library_exclude(self.config_folder())
            board = read_kicad_netlist(path, settings)
            dialog = KicadImportDialog(
                board,
                settings,
                exclude,
                self.folder.folder,
                lambda name: self.ask_replace(name),
                self.import_name.text().strip(),
                self,
            )
        except (LibraryError, ConfigError, OSError) as exc:  # KicadError names the file
            self.outcome.setText(S.CANNOT_IMPORT.format(error=exc))
            return None
        if self.kicad_dialog is not None:
            self.kicad_dialog.close()
            self.kicad_dialog.deleteLater()
        self.kicad_dialog = dialog
        dialog.imported.connect(self._imported)
        dialog.present()
        return dialog

    def _imported(self, path: str) -> None:
        """List and select the device just written to `path`."""
        written = Path(path)
        self.import_name.clear()
        self.refresh()
        self.select_device(written.stem)
        self.outcome.setText(S.IMPORTED_DEVICE.format(name=written.stem, file=written.name))

    def new_device(self) -> NewDeviceDialog:
        """The window that makes a device by hand (one window; it keeps what was typed)."""
        if self.new_dialog is None:
            self.new_dialog = NewDeviceDialog(
                self.folder.folder, lambda name: self.ask_replace(name), self, project=self.project
            )
            self.new_dialog.saved.connect(self._saved)
        self.new_dialog.present()
        return self.new_dialog

    def _draft(self, title: str, name: str, connectors: list[DeviceConnector]) -> NewDeviceDialog:
        """A window of a device to check and save, with `connectors` in its tables."""
        dialog = NewDeviceDialog(
            self.folder.folder,
            lambda n: self.ask_replace(n),
            self,
            title=title,
            project=self.project,
        )
        dialog.saved.connect(self._saved)
        dialog.name.setText(name)
        dialog.load(connectors)
        dialog.forgets_on_close = True  # Close, Esc or the window's X ask first (HF4-08)
        self.drafts.append(dialog)
        dialog.finished.connect(lambda *_: self._forget(dialog))
        return dialog

    def project(self) -> Path | None:
        """The folder of the open harness: its harnesses are those a device change concerns."""
        path = self.store.path
        return None if path is None else Path(path).parent

    def confirm_drafts(self) -> bool:
        """True when the device windows can go with the Workbench: each one whose tables hold
        changes that are not in the library asks Save to library / Discard / Cancel first
        (HF4-08). False: the person chose Cancel, or the save was refused."""
        windows = [*self.drafts, *([self.new_dialog] if self.new_dialog is not None else [])]
        return all(d.may_close() for d in windows if isValid(d))

    def _forget(self, dialog: NewDeviceDialog) -> None:
        if dialog in self.drafts:
            self.drafts.remove(dialog)
            dialog.deleteLater()

    def edit_device(self, name: str | None = None) -> NewDeviceDialog | None:
        """The window of the device `name` (default: the selected one) with all its data, to
        change and save again. A device that is open in such a window shows that window again
        (with what was typed). None when there is no such device (the window tells why)."""
        device = self.selected_device() if name is None else None
        if name is not None and self.select_device(name):
            device = self.selected_device()
        if device is None:
            self.outcome.setText(S.SELECT_DEVICE)
            return None
        for d in self.drafts:
            if d.editing == device.name and d.isVisible():
                d.present()
                return d
        dialog = self._draft(
            S.EDIT_DEVICE_TITLE.format(name=device.name),
            device.name,
            device_connectors(device),
        )
        dialog.editing = device.name
        dialog.watch_disk()  # a change of the files since then is not overwritten (HF2-12)
        dialog.set_note(S.EDIT_DEVICE_NOTE.format(name=device.name))
        dialog.present()
        return dialog

    def ask_remove_device(self, name: str, users: list[str]) -> bool:
        """True when the person removes the device `name` (Cancel is the default); the
        question names the harnesses of the folder that use it."""
        box = MessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle(S.REMOVE_DEVICE_TITLE)
        text = S.REMOVE_DEVICE_TEXT.format(name=name)
        if users:
            text += " " + S.REMOVE_DEVICE_USED.format(harnesses=", ".join(users))
        box.setText(text)
        go = box.addButton(S.REMOVE_DEVICE_GO, QMessageBox.ButtonRole.DestructiveRole)
        cancel = box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(cancel)
        name_controls(box)
        box.exec()
        return box.clickedButton() is go

    def remove_device(self, name: str | None = None) -> bool:
        """Remove device…: the device `name` (default: the selected one) goes from the library
        after a question; its files keep their `.bak`. False when nothing was removed."""
        from hds.library import harnesses_using_device, remove_device

        if name is not None:
            self.select_device(name)
        device = self.selected_device()
        folder = self.folder.folder()
        if device is None or folder is None:
            self.outcome.setText(S.SELECT_DEVICE)
            return False
        path = self.store.path
        users = harnesses_using_device(path.parent, device.name) if path is not None else []
        if not self.ask_remove_device(device.name, users):
            self.outcome.setText(S.REMOVE_DEVICE_KEPT.format(name=device.name))
            return False
        try:
            remove_device(folder, device.name)
        except (LibraryError, OSError) as exc:
            self.outcome.setText(S.CANNOT_REMOVE_DEVICE.format(error=exc))
            return False
        self.refresh()
        self.outcome.setText(S.REMOVED_DEVICE.format(name=device.name, file=device.file.name))
        return True

    def save_selection_as_device(self) -> NewDeviceDialog | None:
        """Insert > Save as device…: the connectors selected in the harness in a window, as the
        connectors of one device (`hds.library.device_from_harness`), to check and save to the
        library. None when no connector is selected (the status bar says what to do)."""
        doc = self.store.doc
        cids = []
        for item in self.store.selection:
            kind, *rest = split_id(item)
            if kind in ("conn", "pin") and rest[0] in doc.connectors:
                cids.append(rest[0])
        if not cids:
            self.store.message.emit(S.SAVE_AS_DEVICE_NONE)
            return None
        try:
            name, connectors = device_from_harness(doc, cids)
        except LibraryError as exc:
            self.store.message.emit(str(exc))
            return None
        dialog = self._draft(S.SAVE_AS_DEVICE_TITLE, name, connectors)
        dialog.present()
        self.store.message.emit(S.SAVE_AS_DEVICE_STATUS)
        return dialog

    def _saved(self, name: str) -> None:
        self.refresh()
        self.select_device(name)


@dataclass(frozen=True)
class _State:
    """The tables of a device window at one step (Ctrl+Z puts it back)."""

    connectors: list[list[str]]
    pins: list[list[list[str]]]
    loaded: list[DeviceConnector | None]
    current: int | None


def _pins_text(n: int) -> str:
    return S.N_PIN if n == 1 else S.N_PINS.format(n=n)


MAX_CHANGES = 12  # the most differences that the question of a changed device lists


def _value_text(value: object) -> str:
    text = _number_text(value)
    return text if text else S.DEVICE_VALUE_NONE


def _pin_changes(cid: str, old: DeviceConnector, new: DeviceConnector) -> list[str]:
    out: list[str] = []
    before = {p.pin: p for p in old.pins}
    after = {p.pin: p for p in new.pins}
    added = [p for p in after if p not in before]
    gone = [p for p in before if p not in after]
    if added:
        out.append(S.DEVICE_PINS_NEW.format(cid=cid, pins=", ".join(added)))
    if gone:
        out.append(S.DEVICE_PINS_GONE.format(cid=cid, pins=", ".join(gone)))
    for pin, was in before.items():
        now = after.get(pin)
        if now is None:
            continue
        for key in PIN_KEYS[1:]:
            a, b = _value_text(getattr(was, key)), _value_text(getattr(now, key))
            if a != b:
                where = S.DEVICE_PIN_PLACE.format(cid=cid, pin=pin)
                out.append(S.DEVICE_VALUE_CHANGED.format(where=where, key=key, old=a, new=b))
    return out


def device_changes(old: Sequence[DeviceConnector], new: Sequence[DeviceConnector]) -> list[str]:
    """What differs between two readings of one device, one line per change, in the order of
    the device: a connector that is new or gone, and each value of a connector (the columns of
    the window and its other fields) and of a pin as "J2: pn A → B" (HF3-13). Empty: none."""
    out: list[str] = []
    before = {c.id: c for c in old}
    after = {c.id: c for c in new}
    for cid, was in before.items():
        now = after.get(cid)
        if now is None:
            out.append(S.DEVICE_CONNECTOR_GONE_ON_DISK.format(cid=cid))
            continue
        a_cells = NewDeviceDialog._connector_cells(was)
        b_cells = NewDeviceDialog._connector_cells(now)
        for key, a, b in zip(CONNECTOR_KEYS, a_cells, b_cells, strict=True):
            if a != b:
                out.append(
                    S.DEVICE_VALUE_CHANGED.format(
                        where=cid,
                        key=key,
                        old=a or S.DEVICE_VALUE_NONE,
                        new=b or S.DEVICE_VALUE_NONE,
                    )
                )
        others = sorted(set(was.fields) | set(now.fields))
        for key in others:
            if key in CONNECTOR_KEYS:
                continue
            a, b = _value_text(was.fields.get(key)), _value_text(now.fields.get(key))
            if a != b:
                out.append(S.DEVICE_VALUE_CHANGED.format(where=cid, key=key, old=a, new=b))
        out += _pin_changes(cid, was, now)
    out += [S.DEVICE_CONNECTOR_NEW_ON_DISK.format(cid=c) for c in after if c not in before]
    return out


def changes_text(changes: Sequence[str]) -> str:
    """The lines of `device_changes` for the question, at most MAX_CHANGES of them."""
    if not changes:
        return S.DEVICE_CHANGES_UNKNOWN
    shown = [f"• {line}" for line in changes[:MAX_CHANGES]]
    if len(changes) > MAX_CHANGES:
        shown.append(S.CARRY_MORE.format(n=len(changes) - MAX_CHANGES))
    return "\n".join(shown)


class NewDeviceDialog(Dialog):
    """A device made by hand: its name, its connectors and the pins of each. Nothing goes into
    the library before "Save to library"."""

    saved = Signal(str)  # the name of the device written

    def __init__(
        self,
        folder: Callable[[], Path | None],
        confirm_replace: Callable[[str], bool] | None = None,
        parent: QWidget | None = None,
        title: str = S.NEW_DEVICE_TITLE,
        project: Callable[[], Path | None] = lambda: None,
    ) -> None:
        super().__init__(title, parent)
        self.folder = folder
        self.project = project
        self.confirm_replace = confirm_replace or (lambda name: ask_replace(self, name))
        # the steps of the tables, for Ctrl+Z and Ctrl+Shift+Z in this window (HF2-11)
        self.history: list[_State] = []
        self.future: list[_State] = []
        # the bytes of the device files when Edit device… opened them (HF2-12), and the device
        # as read then: the question names what changed on disk since (HF3-13)
        self.disk: dict[Path, bytes | None] | None = None
        self.disk_device: list[DeviceConnector] | None = None
        self.connector_rows: list[list[str]] = []  # the cells of CONNECTOR_KEYS
        self.pin_rows: list[list[list[str]]] = []  # for each connector: its pin rows (PIN_KEYS)
        # for each connector: the device connector it was loaded from (what it holds beyond
        # the columns is kept), None for a row typed here
        self.loaded: list[DeviceConnector | None] = []
        # the device that this window edits (its name when it was opened); a save under this
        # name replaces it without a question
        self.editing: str | None = None
        # True: the window is forgotten when it closes (Edit device…, Save as device…), so its
        # Close asks first when the tables hold changes (HF4-08); False: New device… keeps
        # what was typed while hidden
        self.forgets_on_close = False
        self.baseline: tuple[str, list[list[str]], list[list[list[str]]]] = ("", [], [])
        text = note_label(S.NEW_DEVICE_TEXT)
        text.setMinimumWidth(text.fontMetrics().averageCharWidth() * 70)
        self.box.addWidget(text)
        self.note = note_label()
        self.note.setVisible(False)
        self.box.addWidget(self.note)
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
        self.connector_table.cells.tips = dict(S.NEW_CONNECTOR_TIPS)
        self.box.addWidget(self.connector_table, 1)
        self.pins_label = QLabel(S.SELECT_CONNECTOR_FOR_PINS)
        self.box.addWidget(self.pins_label)
        self.pin_table = self._table(
            S.NEW_PIN_COLUMNS, S.DEVICE_PINS, self.edit_pin, self.paste_pins
        )
        self.pin_table.cells.tips = dict(S.NEW_PIN_TIPS)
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
        for table in (self.connector_table, self.pin_table):
            table.resizeColumnsToContents()  # each header in full
        for standard, slot in (
            (QKeySequence.StandardKey.Undo, self.undo),
            (QKeySequence.StandardKey.Redo, self.redo),
        ):
            for sequence in QKeySequence.keyBindings(standard):
                QShortcut(sequence, self, slot)
        widen(self, 120)
        self.baseline = self._typed()

    def _typed(self) -> tuple[str, list[list[str]], list[list[list[str]]]]:
        """What the window holds now: the name and the cells of the two tables."""
        return (
            self.name.text().strip(),
            copy.deepcopy(self.connector_rows),
            copy.deepcopy(self.pin_rows),
        )

    @property
    def unsaved(self) -> bool:
        """True when the name or the tables differ from what was loaded or last saved."""
        return self._typed() != self.baseline

    def ask_unsaved(self) -> str:
        """The tables hold changes that are not in the library: "save", "discard" or
        "cancel" (the default is Save to library)."""
        box = MessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle(S.DEVICE_UNSAVED_TITLE)
        name = self.name.text().strip() or self.editing or S.NEW_DEVICE_TITLE
        box.setText(S.DEVICE_UNSAVED_TEXT.format(name=name))
        save = box.addButton(S.SAVE_DEVICE, QMessageBox.ButtonRole.AcceptRole)
        discard = box.addButton(S.DEVICE_DISCARD, QMessageBox.ButtonRole.DestructiveRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(save)
        name_controls(box)
        box.exec()
        clicked = box.clickedButton()
        return "save" if clicked is save else "discard" if clicked is discard else "cancel"

    def may_close(self) -> bool:
        """True when the window can go: nothing typed is unsaved, it was saved now, or the
        person discards it (HF4-08). The window shows itself for the question."""
        if not self.unsaved:
            return True
        self.present()
        answer = self.ask_unsaved()
        if answer == "save":
            return self.save() is not None
        if answer == "discard":
            self.baseline = self._typed()
            return True
        return False

    def reject(self) -> None:
        """Close, Esc and the window's X: a window that forgets its tables asks first when they
        hold unsaved changes (HF4-08)."""
        if self.forgets_on_close and not self.may_close():
            return
        super().reject()

    def _table(
        self,
        headers: Sequence[str],
        name: str,
        edit: Callable[[int, int, str], bool],
        paste: Callable[[int, int, list[list[str]]], bool],
    ) -> CellTable:
        table = CellTable(CellModel(headers, self, on_edit=edit), name, on_paste=paste, fit_rows=6)
        # characters: the table asks for no more than the text above it (it fits the screen at
        # 200 %); the window opens wider where the screen has room (`widen`), and the other
        # columns scroll into view
        table.widest_table = 70
        header = table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header.setStretchLastSection(True)
        return table

    # ---- what is shown ----------------------------------------------------------------------
    def set_note(self, text: str) -> None:
        """A line above the tables (what Save does when the device is edited)."""
        self.note.setText(text)
        self.note.setVisible(bool(text))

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
        """`rows` with the cells of `block` put in (`hds.gui.cell_table.put_block`)."""
        return put_block(rows, row, column, block, width, first)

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

    # ---- undo and redo in the window (HF2-11) -----------------------------------------------
    def _state(self) -> _State:
        return _State(
            copy.deepcopy(self.connector_rows),
            copy.deepcopy(self.pin_rows),
            list(self.loaded),
            self.current_connector(),
        )

    def _put_state(self, state: _State) -> None:
        self.connector_rows = copy.deepcopy(state.connectors)
        self.pin_rows = copy.deepcopy(state.pins)
        self.loaded = list(state.loaded)
        self._show()
        if state.current is not None and state.current < len(self.connector_rows):
            self.select_connector(state.current)

    def _step(self, before: _State) -> None:
        self.history.append(before)
        self.future.clear()

    def undo(self) -> bool:
        """Ctrl+Z: the tables as they were before the last change (nothing is written)."""
        if not self.history:
            self.outcome.setText(S.NOTHING_TO_UNDO)
            return False
        self.future.append(self._state())
        self._put_state(self.history.pop())
        self.outcome.setText(S.DEVICE_UNDONE)
        return True

    def redo(self) -> bool:
        """Ctrl+Shift+Z (Ctrl+Y): the change that Ctrl+Z took back, again."""
        if not self.future:
            self.outcome.setText(S.NOTHING_TO_REDO)
            return False
        self.history.append(self._state())
        self._put_state(self.future.pop())
        self.outcome.setText(S.DEVICE_REDONE)
        return True

    def _connectors(self, row: int, column: int, block: list[list[str]]) -> bool:
        current = self.current_connector()
        before = self._state()
        result = self._change(self.connector_rows, row, column, block, CONNECTOR_WIDTH)
        if result is None:
            self._show()
            return False
        new, kept = result
        self._step(before)
        gone = [k for k in range(len(self.connector_rows)) if k not in kept]
        self.pin_rows = [self.pin_rows[k] if k is not None else [] for k in kept]
        self.loaded = [self.loaded[k] if k is not None else None for k in kept]
        removed = [(before.connectors[k][0], len(before.pins[k])) for k in gone]
        self.connector_rows = new
        self._show()
        if current is not None and current in kept:
            self.select_connector(kept.index(current))
        if removed:  # a cleared ID removes the connector with its pins: say so (HF2-11)
            names = S.AND.join(
                S.DEVICE_CONNECTOR_GONE.format(cid=cid or "?", pins=_pins_text(n))
                for cid, n in removed
            )
            self.outcome.setText(S.CONNECTORS_REMOVED.format(what=names))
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
        before = self._state()
        result = self._change(self.pin_rows[c], row, column, block, PIN_WIDTH)
        if result is not None:
            self._step(before)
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
        """The connectors as typed (the checks are those of `save_device`), with what a loaded
        connector holds beyond the columns."""
        out = []
        for row, pins, was in zip(self.connector_rows, self.pin_rows, self.loaded, strict=True):
            v = dict(zip(CONNECTOR_KEYS, row, strict=True))
            fields = dict(was.fields) if was is not None else {}
            for key in (*DEVICE_FIELDS, "manufacturer"):
                if v[key]:
                    fields[key] = v[key]
                else:
                    fields.pop(key, None)
            extras = {p.pin: p.extra for p in was.pins} if was is not None else {}
            out.append(
                DeviceConnector(
                    v["id"],
                    interface=v["interface"] or None,
                    pins=tuple(self._pin(p, extras) for p in pins),
                    manufacturer=v["manufacturer"] or None,
                    fields=fields,
                    attrs=dict(was.attrs) if was is not None else {},
                    base=was.base if was is not None else None,
                    **{k: v[k] or None for k in _PART_KEYS},
                )
            )
        return out

    @staticmethod
    def _pin(cells: list[str], extras: dict[str, Any]) -> DevicePin:
        v = {k: (text or None) for k, text in zip(PIN_KEYS, cells, strict=True)}
        pin = v.pop("pin") or ""
        return DevicePin(pin, extra=extras.get(pin, {}), **v)

    def load(self, connectors: Sequence[DeviceConnector]) -> None:
        """Show `connectors` (of a device table, a library device, the harness) in the tables."""
        self.connector_rows = [self._connector_cells(c) for c in connectors]
        self.pin_rows = [
            [[_number_text(getattr(p, k)) for k in PIN_KEYS] for p in c.pins] for c in connectors
        ]
        self.loaded = list(connectors)
        self.history.clear()
        self.future.clear()
        self._show()
        if connectors:
            self.select_connector(0)
        self.baseline = self._typed()
        for table in (self.connector_table, self.pin_table):
            table.resizeColumnsToContents()
            for c in range(table.cells.columnCount()):  # a long value shows whole in its tooltip
                most = table.fontMetrics().averageCharWidth() * 28
                table.setColumnWidth(c, min(table.columnWidth(c), most))

    @staticmethod
    def _connector_cells(c: DeviceConnector) -> list[str]:
        cells = []
        for key in CONNECTOR_KEYS:
            if key in ("id", "interface", *_PART_KEYS):
                value = getattr(c, key)
            elif key == "manufacturer":
                value = c.manufacturer or c.fields.get("manufacturer")
            else:
                value = c.fields.get(key)
            cells.append(_number_text(value))
        return cells

    def watch_disk(self) -> None:
        """Remember the device files as they are now (Edit device… opened them): Save then sees
        a change made since in another window or on the System tab (HF2-12)."""
        folder = self.folder()
        self.disk = snapshot(folder, self.editing) if folder and self.editing else None
        self.disk_device = None
        if self.disk is not None and folder and self.editing:
            try:
                self.disk_device = read_device(folder, self.editing)
            except LibraryError:
                self.disk_device = None

    def ask_changed(self, name: str, changes: Sequence[str] = ()) -> str | None:
        """The device files changed since this window opened them (`changes`: what differs on
        disk, `device_changes`): "reload" (read the device again; Ctrl+Z brings back what was
        typed here), "replace" (save this window's device anyway) or None (Cancel, the
        default)."""
        box = MessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle(S.DEVICE_CHANGED_TITLE)
        box.setText(S.DEVICE_CHANGED_TEXT.format(name=name, changes=changes_text(changes)))
        reload = box.addButton(S.DEVICE_RELOAD, QMessageBox.ButtonRole.ActionRole)
        replace = box.addButton(S.DEVICE_REPLACE_ANYWAY, QMessageBox.ButtonRole.DestructiveRole)
        cancel = box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(cancel)
        name_controls(box)
        box.exec()
        clicked = box.clickedButton()
        return "reload" if clicked is reload else "replace" if clicked is replace else None

    def ask_update(self, name: str, new: list[str], dropped: list[str]) -> str | None:
        """A save under the name of another device that has connectors this one has not:
        "update" (write `new` into it, keep the others: the default), "replace" (the whole
        device, `dropped` go) or None (Cancel) (HF2-03)."""
        box = MessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle(S.REPLACE_TITLE)
        box.setText(
            S.DEVICE_UPDATE_TEXT.format(name=name, new=", ".join(new), dropped=", ".join(dropped))
        )
        update = box.addButton(
            S.DEVICE_UPDATE.format(new=", ".join(new), name=name),
            QMessageBox.ButtonRole.AcceptRole,
        )
        replace = box.addButton(S.DEVICE_REPLACE_ALL, QMessageBox.ButtonRole.DestructiveRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(update)
        name_controls(box)
        box.exec()
        clicked = box.clickedButton()
        return "update" if clicked is update else "replace" if clicked is replace else None

    def _reload_device(self, folder: Path, name: str) -> None:
        """Read again: the device as it is on disk, as one undo step of the window, so that
        Ctrl+Z brings back what was typed here (HF3-13)."""
        try:
            connectors = read_device(folder, name)
        except LibraryError as exc:
            self.outcome.setText(S.CANNOT_SAVE_DEVICE.format(error=exc))
            return
        typed = self._state()
        history = list(self.history)  # `load` empties the list
        self.load(connectors)
        self.history = [*history, typed]
        self.watch_disk()
        self.outcome.setText(S.DEVICE_RELOADED.format(name=name) + " " + S.DEVICE_RELOAD_UNDO)

    def _disk_changes(self, folder: Path, name: str) -> list[str]:
        """What differs between the device as this window read it and as it is on disk now."""
        if self.disk_device is None:
            return []
        try:
            now = read_device(folder, name)
        except LibraryError as exc:
            return [str(exc)]
        return device_changes(self.disk_device, now)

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
        connectors = self.device()
        updated: list[str] = []
        overwritten = False  # Replace anyway over a change made on disk since (HF3-13)
        if replace and name == self.editing and self.disk is not None:
            if snapshot(folder, name) != self.disk:  # changed since the window opened it
                choice = self.ask_changed(name, self._disk_changes(folder, name))
                if choice == "reload":
                    self._reload_device(folder, name)
                    return None
                if choice is None:
                    self.outcome.setText(S.NOT_REPLACED.format(name=name))
                    return None
                overwritten = True
        elif replace and name != self.editing:
            try:
                old = read_device(folder, name)
            except LibraryError:
                old = []
            ids = [c.id for c in connectors]
            dropped = [c.id for c in old if c.id not in ids]
            if dropped:
                choice = self.ask_update(name, ids, dropped)
                if choice is None:
                    self.outcome.setText(S.NOT_REPLACED.format(name=name))
                    return None
                if choice == "update":
                    connectors, updated = merged_device(old, connectors), ids
            elif not self.confirm_replace(name):
                self.outcome.setText(S.NOT_REPLACED.format(name=name))
                return None
        try:
            written, _ = save_device(folder, name, connectors, replace_device=replace)
        except (LibraryError, OSError) as exc:
            self.outcome.setText(S.CANNOT_SAVE_DEVICE.format(error=exc))
            return None
        if updated:
            text = S.DEVICE_UPDATED.format(
                new=", ".join(updated), name=written.stem, file=written.name
            )
        else:
            text = S.SAVED_DEVICE.format(name=written.stem, file=written.name)
        project = self.project()
        users = harnesses_using_device(project, written.stem) if replace and project else []
        if users:  # the harnesses that the change concerns (HF2-11)
            text += " " + S.DEVICE_USED_BY.format(names=", ".join(users))
        if overwritten:
            text += " " + S.DEVICE_OTHER_CHANGE_KEPT.format(file=f"{written.name}.bak")
        self.outcome.setText(text)
        self.baseline = self._typed()  # in the library now: Close does not ask
        if self.editing == written.stem:
            self.watch_disk()
        self.saved.emit(written.stem)
        return written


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
            row = [c.ref, rec.interface or "", rec.type or "", str(len(c.pins)), self.note(c)]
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
