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

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTreeWidgetItem,
    QWidget,
)
from shiboken6 import isValid

from hds.gui import strings as S
from hds.gui.a11y import field_help, name_controls
from hds.gui.commands import EDIT_ERRORS, DocStore, conn_id, split_id
from hds.gui.device_window_base import (
    ITEM,
    NETLIST_SUFFIXES,
    _item,
    _number_text,
    _tick,
    _ticked,
    _tree,
    ask_replace,
    box_text,
    device_exists,
    plain_folder,
)
from hds.gui.dialogs import Dialog, MessageBox, _button_row, _FolderRow, note_label, place_new
from hds.gui.kicad_import_dialog import KicadImportDialog
from hds.gui.library_offer import ask_use_library, offer_library
from hds.gui.new_device_dialog import NewDeviceDialog
from hds.gui.theme import current_theme, mark
from hds.library import (
    Device,
    DeviceConnector,
    Library,
    LibraryError,
    add_device,
    device_connectors,
    device_from_harness,
    devices,
    import_device,
    load_library,
    read_kicad_netlist,
)
from hds.meta import interface_text
from hds.yaml_writer import HarnessDoc


class DeviceWindow(Dialog):
    """List the devices of the library, add ticked connectors of one to the harness, import a
    device table, make a device by hand."""

    added = Signal(list)  # the names of the new connectors
    library_written = Signal(Path)  # the config folder whose library.json names the library

    def __init__(
        self,
        store: DocStore,
        config_folder: Callable[[], Path | None] = lambda: None,
        parent: QWidget | None = None,
        project_folder: Callable[[], Path | None] = lambda: None,
    ) -> None:
        super().__init__(S.DEVICES_TITLE, parent)
        self.store = store
        self.config_folder = config_folder
        self.project_folder = project_folder
        self.library: Library | None = None
        self.devices: list[Device] = []
        self.new_dialog: NewDeviceDialog | None = None
        # the open windows of "Edit device…" (by device) and "Save as device…": each keeps
        # what was typed until it is closed
        self.drafts: list[NewDeviceDialog] = []
        self.kicad_dialog: KicadImportDialog | None = None
        head = self.add_header(S.DEVICES_TEXT)  # the one header (VIS10-04)
        # a line of about 70 characters; a width in characters follows the font and the scale
        head.setMinimumWidth(head.line.fontMetrics().averageCharWidth() * 70)
        self.folder = _FolderRow(S.LIBRARY_FOLDER)
        self.box.addWidget(self.folder)
        self.device_list = _tree(S.DEVICE_COLUMNS, S.DEVICE_LIST)
        self.connectors = _tree(S.DEVICE_CONNECTOR_COLUMNS, S.DEVICE_CONNECTORS)
        field_help(self.connectors, S.DEVICE_CONNECTORS_HELP)  # the intro is short (A11YWIN-03)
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
        self.folder.chosen.connect(self.offer_library)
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
                self.folder.edit.setText(str(plain_folder(folder)))  # refresh() follows
            elif not self.outcome.text():
                self.refresh()  # tells the person to choose the folder
        else:
            self.refresh()  # the files can have changed since the window was open
        super().present()

    # ---- the library of the project (WALK-04) ------------------------------------------------
    def offer_library(self, folder: Path) -> Path | None:
        """A library folder chosen with Choose…: one question whether the project uses it, then
        `library.folder` in its `library.json` (`hds.gui.library_offer`). Returns the config
        folder written (None: nothing written)."""
        text, written = offer_library(
            self, folder, self.config_folder(), self.project_folder(), self.ask_use_library
        )
        if text:  # after the device count of the folder
            self.outcome.setText(f"{self.outcome.text()} {text}".strip())
        if written is not None:
            self.library_written.emit(written)
        return written

    def ask_use_library(self, text: str) -> bool:
        return ask_use_library(self, text)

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
                        interface_text(e.connector_meta.interface) or "",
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
        notes: list[str] = []
        try:  # the team's headings and direction words (naming.json, R104 TPL-05)
            words, aliases = pin_table_words(load_config(self.config_folder()))
            written, _ = import_device(
                table, folder, name, replace_device=replace, words=words, aliases=aliases,
                report=report, notes=notes,
            )  # fmt: skip
        except (LibraryError, ConfigError, OSError) as exc:  # DeviceTableError names the row
            self.outcome.setText(S.CANNOT_IMPORT.format(error=exc))
            return None
        self._imported(str(written))
        if report:
            self.outcome.setText(
                f"{self.outcome.text()} {S.DIRECTION_WORDS_BECAME.format(words='; '.join(report))}"
            )
        for note in notes:  # signal names under function (WALKWIN-02)
            self.outcome.setText(f"{self.outcome.text()} {S.IMPORT_TABLE_NOTE.format(note=note)}")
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
