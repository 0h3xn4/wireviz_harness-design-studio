# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The connector library window of the Workbench (`hds.library`).

A non-modal window: the library folder, a search box (`hds.library.search_library`: name or part
number, also type, pin or pin label), the items with their kind (device, connector or cable), a
preview of the selected item (the pins of a connector with their sidecar data, the wires of a
cable with their colour and part data, the connectors of a device), "Add to harness" and "Save
selection".

- "Add to harness": a connector gets the next free name, a cable the next free name `W<n>`
  (`hds.library.add_cable`; it has no wires yet); each is one undo step. The Quantity field
  next to it (1 to 50) adds that many connectors of the entry in one undo step
  (`hds.library.add_entries`), in a row, and selects them all. A device opens Insert >
  Devices… with that device selected (`device_requested`): there the person ticks its
  connectors.
- "Save selection": the selected connector (or cable) of the harness goes to the library.
- "Update from library": the selected connector of the harness takes the version of the library
  entry that its sidecar `library` names (`hds.library.update_entry`, rule library-drift), in
  one undo step; a connector that matches its entry is left as it is.
- "Used in" (R68): under the preview of a connector entry, the harnesses of the project folder
  (the folder of the open harness) that use it, with their state; "Update harnesses of the
  project…" opens the list with ticks (`hds.gui.library_users`)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTreeWidget,
    QTreeWidgetItem,
    QWidget,
)

from hds.drc import SIDE_WORDS
from hds.gui import strings as S
from hds.gui.a11y import field_help, name_controls
from hds.gui.commands import EDIT_ERRORS, DocStore, cable_id, conn_id, split_id
from hds.gui.dialogs import Dialog, MessageBox, _button_row, _FolderRow, note_label, place_new
from hds.gui.inspector_fields import became_list
from hds.gui.library_offer import ask_use_library, offer_library
from hds.gui.library_users import ProjectUpdateDialog, open_docs, users_text
from hds.gui.theme import mark
from hds.library import (
    CableEntry,
    Device,
    Library,
    LibraryEntry,
    LibraryError,
    LibraryItem,
    add_cable,
    add_entries,
    changed,
    drift,
    load_library,
    merge_entry,
    mergeable,
    record_saved_entry,
    save_cable,
    save_entry,
    search_library,
    update_entry,
)
from hds.library_users import library_users
from hds.meta import interface_text
from hds.yaml_writer import HarnessDoc

ENTRY_COLUMNS = S.ENTRY_COLUMNS
PIN_COLUMNS = S.PIN_COLUMNS
ITEM = Qt.ItemDataRole.UserRole
MAX_QUANTITY = 50  # the most connectors of one entry that one Add to harness adds
# one connector of an update: its name, its entry, what differs, which side changed
_Update = tuple[str, LibraryEntry, list[str], str | None]
# The answers to the question of an update over an edit made here (`confirm_update`): take the
# whole library version, take only the library's lines and keep the harness's own (R147), keep.
TAKE, MERGE, KEEP = "take", "merge", "keep"


def pin_data(entry: LibraryEntry, pin: str) -> str:
    """The sidecar data of a pin in one line (`direction: out, level: 28V`)."""
    return ", ".join(f"{k}: {v}" for k, v in entry.pin(pin).to_dict().items())


def item_row(item: LibraryItem) -> list[str]:
    """The row of a library item: name, kind, type and size."""
    kind = S.ITEM_KINDS.get(item.kind, item.kind)
    thing = item.item
    if isinstance(thing, Device):
        types = dict.fromkeys(e.type for e in thing.entries if e.type)
        return [item.name, kind, ", ".join(types), S.N_CONNECTORS_SIZE.format(n=len(thing.entries))]
    if isinstance(thing, CableEntry):
        what = ", ".join(x for x in (thing.type, thing.gauge) if x)
        return [item.name, kind, what, S.N_WIRES_SIZE.format(n=thing.wirecount)]
    what = ", ".join(x for x in (thing.type, thing.subtype) if x)
    return [item.name, kind, what, S.N_PINS_SIZE.format(n=len(thing.pins))]


def wire_rows(cable: CableEntry) -> list[list[str]]:
    """The preview of a cable: each wire with its colour and the sidecar part data, then the
    shield when it has one."""
    colours = cable.attrs.get("colors")
    colours = colours if isinstance(colours, list) else []
    rows = []
    for n in range(1, cable.wirecount + 1):
        data = cable.wire_meta.get(str(n))
        rows.append(
            [
                str(n),
                str(colours[n - 1]) if n <= len(colours) else "",
                ", ".join(f"{k}: {v}" for k, v in data.to_dict().items()) if data else "",
            ]
        )
    if cable.attrs.get("shield"):
        data = cable.wire_meta.get("s")
        text = ", ".join(f"{k}: {v}" for k, v in data.to_dict().items()) if data else ""
        rows.append([S.SHIELD, "", text])
    return rows


class LibraryWindow(Dialog):
    """Search the connector library, preview an entry, add it to the harness, save a connector
    of the harness to the library."""

    added = Signal(str)  # the name of the new connector or cable
    device_requested = Signal(str, str)  # the library folder and the name of a device
    library_written = Signal(Path)  # the config folder whose library.json names the library

    def __init__(
        self,
        store: DocStore,
        config_folder: Callable[[], Path | None] = lambda: None,
        parent: QWidget | None = None,
        project_folder: Callable[[], Path | None] = lambda: None,
    ) -> None:
        super().__init__(S.LIBRARY_TITLE, parent)
        self.store = store
        self.config_folder = config_folder
        self.project_folder = project_folder
        self.project_update: ProjectUpdateDialog | None = None
        self.library: Library | None = None
        self.items: list[LibraryItem] = []
        self.box.addWidget(note_label(S.LIBRARY_TEXT))
        self.folder = _FolderRow(S.LIBRARY_FOLDER)
        self.box.addWidget(self.folder)
        self.search = QLineEdit()
        self.search.setPlaceholderText(S.LIBRARY_SEARCH)
        self.search.setAccessibleName(S.LIBRARY_SEARCH_NAME)
        self.search.setClearButtonEnabled(True)
        self.box.addWidget(self.search)
        self.entries = QTreeWidget()
        self.entries.setHeaderLabels(list(ENTRY_COLUMNS))
        self.entries.setRootIsDecorated(False)
        self.entries.setAccessibleName(S.LIBRARY_ENTRIES)
        field_help(self.entries, S.LIBRARY_ENTRIES_HELP)  # the intro is one sentence (A11YWIN-03)
        self.box.addWidget(self.entries, 1)
        self.preview = QTreeWidget()
        self.preview.setHeaderLabels(list(PIN_COLUMNS))
        self.preview.setRootIsDecorated(False)
        self.preview.setAccessibleName(S.LIBRARY_PREVIEW)
        self.box.addWidget(self.preview, 1)
        self.used = note_label()  # Used in: the harnesses of the project with this entry (R68)
        self.used.setAccessibleName(S.UPDATE_PROJECT_LIST)
        self.project_button = QPushButton(S.UPDATE_PROJECT)
        self.project_button.setToolTip(S.UPDATE_PROJECT_TIP)
        self.project_button.clicked.connect(self.show_project_update)
        used_row = _button_row(self.project_button)
        used_row.insertWidget(0, self.used, 1)
        self.box.addLayout(used_row)
        self.outcome = note_label()
        # a line of about 70 characters; a width in characters follows the font and the scale
        self.outcome.setMinimumWidth(self.outcome.fontMetrics().averageCharWidth() * 70)
        self.box.addWidget(self.outcome)
        self.save_name = QLineEdit()
        self.save_name.setPlaceholderText(S.SAVE_NAME_PLACEHOLDER)
        self.save_name.setAccessibleName(S.SAVE_NAME)
        self.box.addWidget(self.save_name)
        self.add_button = QPushButton(S.ADD_TO_HARNESS)
        mark(self.add_button, "primary")
        self.save_button = QPushButton(S.SAVE_SELECTION)
        self.save_button.setToolTip(S.SAVE_SELECTION_TIP)
        self.shown_entry: str | None = None  # "Show the library entry" of the last question
        self.update_button = QPushButton(S.UPDATE_FROM_LIBRARY)
        self.update_button.setToolTip(S.UPDATE_FROM_LIBRARY_TIP)
        close = QPushButton(S.CLOSE)
        self.add_button.clicked.connect(self.add_selected)
        self.save_button.clicked.connect(self.save_selection)
        self.update_button.clicked.connect(self.update_selection)
        close.clicked.connect(self.close)
        self.quantity = QSpinBox()
        self.quantity.setRange(1, MAX_QUANTITY)
        self.quantity.setValue(1)
        self.quantity.setToolTip(S.QUANTITY_TIP)
        quantity = QLabel(S.QUANTITY)
        quantity.setBuddy(self.quantity)
        row = _button_row(self.add_button, self.save_button, self.update_button, close)
        row.insertWidget(1, quantity)
        row.insertWidget(2, self.quantity)
        self.box.addLayout(row)
        self.folder.edit.textChanged.connect(self.refresh)
        self.folder.chosen.connect(self.offer_library)
        self.search.textChanged.connect(self.fill)
        self.entries.currentItemChanged.connect(self._show_preview)
        # double-click or Enter on an entry adds it, as "Add to harness" (UX-FILES-08)
        self.entries.itemActivated.connect(lambda *_: self.add_selected())
        store.selection_changed.connect(self._update_buttons)
        self._update_buttons()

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
        else:
            self.refresh()  # the files can have changed since the window was open
        super().present()

    def refresh(self) -> Library | None:
        """Read the library folder again."""
        folder = self.folder.folder()
        self.library = None
        if folder is None:
            self.outcome.setText(S.CHOOSE_LIBRARY)
        elif not folder.is_dir():
            self.outcome.setText(S.NO_FOLDER.format(folder=folder))
        else:
            try:
                self.library = load_library(folder)
            except (OSError, ValueError) as exc:
                self.outcome.setText(S.CANNOT_READ_LIBRARY.format(error=exc))
                self.fill()
                return None
            problems = self.library.problems
            n = len(self.library.entries) + len(self.library.cables)
            text = S.ONE_ENTRY if n == 1 else S.N_ENTRIES.format(n=n)
            if problems:
                path, why = problems[0]
                text += S.UNREADABLE_FILES.format(n=len(problems), name=path.name, why=why)
            if self.library.words:  # R167
                first = self.library.words[0].text
                text += S.LIBRARY_WORDS.format(n=len(self.library.words), first=first)
            self.outcome.setText(text)
        self.fill()
        return self.library

    def exclude(self) -> tuple[str, ...]:
        """The `exclude` of `config/library.json` (empty when it cannot be read)."""
        from hds.config import ConfigError, library_exclude

        try:
            return library_exclude(self.config_folder())
        except ConfigError:
            return ()  # the Devices window tells why

    def fill(self) -> None:
        """List the devices, connectors and cables that match the search."""
        current = self.selected_item()
        self.entries.clear()
        found = (
            search_library(self.library, self.search.text(), self.exclude()) if self.library else []
        )
        self.items = found
        rows = []
        for f in found:
            row = QTreeWidgetItem(item_row(f))
            row.setData(0, ITEM, f.name)
            row.setData(1, ITEM, f.kind)
            self.entries.addTopLevelItem(row)
            rows.append(row)
        keep = [
            r
            for r, f in zip(rows, found, strict=True)
            if current and (f.kind, f.name) == (current.kind, current.name)
        ]
        if keep or rows:
            self.entries.setCurrentItem((keep or rows)[0])
        for i in range(len(ENTRY_COLUMNS)):
            self.entries.resizeColumnToContents(i)
        self._show_preview()

    def selected_item(self) -> LibraryItem | None:
        """The selected device, connector or cable."""
        row = self.entries.currentItem()
        if row is None:
            return None
        key = (row.data(1, ITEM), row.data(0, ITEM))
        return next((f for f in self.items if (f.kind, f.name) == key), None)

    def selected_entry(self) -> LibraryEntry | None:
        """The selected connector entry (None for a device or a cable)."""
        item = self.selected_item()
        return item.item if item is not None and isinstance(item.item, LibraryEntry) else None

    def select_entry(self, name: str, kind: str | None = None) -> bool:
        """Select the item `name` (of the kind `kind`, when given; a connector first)."""
        order = [kind] if kind else ["connector", "cable", "device"]
        for k in order:
            for i in range(self.entries.topLevelItemCount()):
                row = self.entries.topLevelItem(i)
                if row is not None and (row.data(1, ITEM), row.data(0, ITEM)) == (k, name):
                    self.entries.setCurrentItem(row)
                    return True
        return False

    def _show_preview(self) -> None:
        self.preview.clear()
        item = self.selected_item()
        thing = item.item if item is not None else None
        rows: list[list[str]] = []
        headers = PIN_COLUMNS
        if isinstance(thing, LibraryEntry):
            rows = [[p, thing.signals.get(p, ""), pin_data(thing, p)] for p in thing.pins]
        elif isinstance(thing, CableEntry):
            headers = S.WIRE_COLUMNS
            rows = wire_rows(thing)
        elif isinstance(thing, Device):
            headers = S.DEVICE_PREVIEW_COLUMNS
            rows = [
                [e.connector, interface_text(e.connector_meta.interface) or "", e.type or ""]
                for e in thing.entries
            ]
        self.preview.setHeaderLabels(list(headers))
        self._show_users(thing.name if isinstance(thing, LibraryEntry) else None)
        for row in rows:
            self.preview.addTopLevelItem(QTreeWidgetItem(row))
        for i in range(len(headers)):
            self.preview.resizeColumnToContents(i)
        self._update_buttons()

    # ---- where the entry is used (R68) --------------------------------------------------------
    def _project(self) -> Path | None:
        folder = self.project_folder()
        return folder if folder is not None and folder.is_dir() else None

    def _show_users(self, entry: str | None) -> None:
        """The Used in line of the connector entry `entry` (hidden for a device or a cable)."""
        folder = self._project()
        self.used.setVisible(entry is not None)
        self.project_button.setVisible(entry is not None)
        self.project_button.setEnabled(entry is not None and folder is not None)
        if entry is None or self.library is None:
            return
        if folder is None:
            self.used.setText(S.USED_NO_PROJECT)
            return
        users = library_users(folder, self.library, entry, open_docs(self.store, folder))
        self.used.setText(users_text(users, entry))

    def show_project_update(self) -> ProjectUpdateDialog | None:
        """Update harnesses of the project…: the harnesses that use the selected connector entry,
        with ticks."""
        entry = self.selected_entry()
        folder = self._project()
        if entry is None or folder is None or self.library is None:
            self.outcome.setText(S.SELECT_ENTRY if entry is None else S.USED_NO_PROJECT)
            return None
        if self.project_update is not None:
            self.project_update.close()
        dialog = ProjectUpdateDialog(self.store, self.library, folder, entry.name, self)
        dialog.updated.connect(self._show_preview)
        self.project_update = dialog
        dialog.present()
        return dialog

    # ---- add and save -----------------------------------------------------------------------
    def selected_connector(self) -> str | None:
        """The connector of the first selected connector or pin of the harness."""
        found = self.selected_connectors()
        return found[0] if found else None

    def selected_connectors(self) -> list[str]:
        """The connectors of the selected connectors and pins of the harness, in the order of
        the selection, each once."""
        out: list[str] = []
        for item in self.store.selection:
            kind, *rest = split_id(item)
            if kind in ("conn", "pin") and rest[0] in self.store.doc.connectors:
                out.append(rest[0])
        return list(dict.fromkeys(out))

    def selected_cable(self) -> str | None:
        """The cable of the harness when the selection is that cable or wires of it only."""
        cables = set()
        for item in self.store.selection:
            kind, *rest = split_id(item)
            if kind not in ("cable", "wire"):
                return None
            cables.add(rest[0])
        if len(cables) == 1 and next(iter(cables)) in self.store.doc.cables:
            return next(iter(cables))
        return None

    def _update_buttons(self) -> None:
        self.add_button.setEnabled(self.selected_item() is not None)
        self.quantity.setEnabled(self.selected_entry() is not None)  # connectors only
        cid = self.selected_connector()
        self.save_button.setEnabled(cid is not None or self.selected_cable() is not None)
        self.update_button.setEnabled(
            any(self.store.doc.meta.connector(c).library for c in self.selected_connectors())
        )

    def add_selected(self) -> str | None:
        """Add the selected item to the harness. A connector or a cable is one undo step;
        returns its new name (the first one, when Quantity adds more connectors). A device
        opens Insert > Devices… (`device_requested`); returns None."""
        item = self.selected_item()
        if item is None:
            self.outcome.setText(S.SELECT_ENTRY)
            return None
        if isinstance(item.item, Device):
            folder = self.folder.folder()
            self.outcome.setText(S.DEVICE_IN_DEVICES.format(name=item.name))
            self.device_requested.emit(str(folder or ""), item.name)
            return None
        if isinstance(item.item, CableEntry):
            return self._add_cable(item.item)
        entry = item.item
        count = self.quantity.value()

        def edit(doc: HarnessDoc) -> list[str]:
            cids = add_entries(doc, entry, count)
            for cid in cids:  # in a row, to the right of the blocks
                place_new(doc, cid)
            return cids

        what = S.UNDO_ADD_ENTRY if count == 1 else S.UNDO_ADD_ENTRIES
        cids = self.store.apply(what.format(entry=entry.name, n=count), edit)
        if not cids:
            self.outcome.setText(S.CANNOT_ADD_ENTRY.format(entry=entry.name))
            return None
        self.store.select([conn_id(c) for c in cids])
        names = ", ".join(cids)
        if len(cids) == 1:
            self.outcome.setText(S.ADDED_FROM_ENTRY.format(cid=names, entry=entry.name))
            self.store.message.emit(S.ADDED_FROM_LIBRARY.format(cid=names))
        else:
            self.outcome.setText(S.ADDED_ENTRIES.format(cids=names, entry=entry.name))
            self.store.message.emit(S.ADDED_N_FROM_LIBRARY.format(n=len(cids), cids=names))
        for cid in cids:
            self.added.emit(cid)
        return cids[0]

    def _add_cable(self, entry: CableEntry) -> str | None:
        """Add the cable `entry` with the next free name in one undo step; select it."""
        cable = self.store.apply(
            S.UNDO_ADD_CABLE.format(entry=entry.name), lambda doc: add_cable(doc, entry)
        )
        if cable is None:
            self.outcome.setText(S.CANNOT_ADD_ENTRY.format(entry=entry.name))
            return None
        self.store.select([cable_id(cable)])
        self.outcome.setText(S.ADDED_CABLE_FROM_ENTRY.format(cable=cable, entry=entry.name))
        self.store.message.emit(S.ADDED_CABLE_FROM_LIBRARY.format(cable=cable))
        self.added.emit(cable)
        return cable

    def save_selection(self) -> Path | None:
        """Save the selected connector (or cable) of the harness to the library. Returns the
        entry file."""
        cid = self.selected_connector()
        cable = self.selected_cable() if cid is None else None
        folder = self.folder.folder()
        if cid is None and cable is not None:
            cid = cable
        if cid is None:
            self.outcome.setText(S.SELECT_HARNESS_CONNECTOR)
            return None
        if folder is None:
            self.outcome.setText(S.CHOOSE_LIBRARY)
            return None
        name = self.save_name.text().strip() or None
        try:
            if cable is not None:
                path, _ = save_cable(self.store.doc, cid, folder, name)
            else:
                path, _ = save_entry(self.store.doc, cid, folder, name)
        except (*EDIT_ERRORS, OSError) as exc:
            self.outcome.setText(S.CANNOT_SAVE_ENTRY.format(cid=cid, error=exc))
            return None
        if cable is None and record_saved_entry(self.store.doc.copy(), cid, path):
            # saved under the entry it names: the connector records the new hash (HF3-02)
            saved_cid = cid
            self.store.apply(
                S.UNDO_RECORD_ENTRY.format(cid=cid, entry=path.stem),
                lambda doc: record_saved_entry(doc, saved_cid, path),
            )
        self.save_name.clear()
        self.search.clear()
        self.refresh()
        self.select_entry(path.stem, "cable" if cable is not None else "connector")
        self.outcome.setText(S.SAVED_ENTRY.format(cid=cid, name=path.name))
        saved = S.SAVED_CABLE_TO_LIBRARY if cable is not None else S.SAVED_TO_LIBRARY
        self.store.message.emit(saved.format(cid=cid))
        return path

    def confirm_update(
        self, cid: str, entry: str, why: str, found: list[str], *, can_merge: bool = False
    ) -> str:
        """Ask before the update overwrites a connector that was changed in the harness since
        the add (sidecar library_hash, 5.3 REQ-LIB-07): `TAKE` the library version, `KEEP` the
        edit (the default button) or, with `can_merge` (the sidecar has library_sections and
        both sides changed, R147), `MERGE`: take the library's lines and keep the harness's own.
        When both sides changed and the lines cannot tell their side, the question says that
        the list mixes both and offers to show the entry in this window to compare (HF3-24)."""
        both = why == SIDE_WORDS["both"]
        return self._ask_update(
            S.UPDATE_CHANGED_HERE.format(cid=cid, entry=entry, why=why),
            found,
            mixed=both,
            entry=entry if both and not can_merge else None,
            can_merge=can_merge and both,
        )

    def _ask_update(
        self,
        text: str,
        lines: list[str],
        *,
        mixed: bool,
        entry: str | None = None,
        can_merge: bool = False,
    ) -> str:
        """The question of `confirm_update` and `confirm_updates`: Take library version, with
        `can_merge` Take library changes only (R147), Keep my edit (the default, also Esc) and,
        with `entry`, Show the library entry (it selects the entry in this window; nothing
        changes). Returns `TAKE`, `MERGE` or `KEEP`."""
        shown = lines[:12]
        more = [S.AND_N_MORE.format(n=len(lines) - len(shown)).lstrip("; ")] if lines[12:] else []
        box = MessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle(S.UPDATE_CHANGED_HERE_TITLE)
        tail = S.UPDATE_MARKED if can_merge else S.UPDATE_MIXED if mixed else ""
        box.setText(text + tail)
        box.setInformativeText("\n".join([*shown, *more]))
        take = box.addButton(S.UPDATE_TAKE_LIBRARY, QMessageBox.ButtonRole.AcceptRole)
        merge = (
            box.addButton(S.UPDATE_TAKE_CHANGES, QMessageBox.ButtonRole.ApplyRole)
            if can_merge
            else None
        )
        keep = box.addButton(S.UPDATE_KEEP_EDIT, QMessageBox.ButtonRole.RejectRole)
        show = (
            box.addButton(S.UPDATE_SHOW_ENTRY, QMessageBox.ButtonRole.HelpRole)
            if entry is not None
            else None
        )
        box.setDefaultButton(keep)
        box.setEscapeButton(keep)
        name_controls(box)
        box.exec()
        clicked = box.clickedButton()
        if show is not None and clicked is show:
            assert entry is not None
            self.search.clear()
            self.select_entry(entry, "connector")
            self.shown_entry = entry
            return KEEP
        if merge is not None and clicked is merge:
            return MERGE
        return TAKE if clicked is take else KEEP

    def confirm_updates(
        self, asks: list[tuple[str, str, str, list[str]]], *, can_merge: bool = False
    ) -> str:
        """One question for several connectors changed in the harness (HF3-25): each one with
        its entry, its side and what the update would overwrite. `TAKE` takes the library
        version of all of them; `MERGE` (with `can_merge`: each one has library_sections and
        one changed on both sides, R147) takes only the library's lines of each; `KEEP` (the
        default) keeps them, and the others are still updated."""
        lines: list[str] = []
        for cid, entry, side, found in asks:
            lines.append(S.UPDATE_ONE_OF_MANY.format(cid=cid, entry=entry, why=SIDE_WORDS[side]))
            lines += [f"  {line}" for line in found]
        mixed = any(side == "both" for _, _, side, _ in asks)
        return self._ask_update(
            S.UPDATE_CHANGED_HERE_MANY.format(n=len(asks)),
            lines,
            mixed=mixed,
            can_merge=can_merge and mixed,
        )

    def update_selection(self) -> list[str] | None:
        """Each selected connector of the harness that names a library entry (the sidecar
        `library`) takes the version of its entry, all in one undo step (HF3-25). Connectors
        changed in the harness since the add are asked about first, in one question; Keep
        leaves them and updates the others. Returns what differed (for several connectors each
        line starts with the connector), empty when all match the entries (then nothing
        changes), or None when nothing can be updated."""
        named = self._named_selection()
        if named is None:
            return None
        plan = self._update_plan(named)
        if plan is None:
            return None
        if not plan:
            if len(named) == 1:
                entry_name = self.store.doc.meta.connector(named[0]).library
                self.outcome.setText(S.ENTRY_MATCHES.format(cid=named[0], entry=entry_name))
            else:
                self.outcome.setText(S.ENTRIES_MATCH.format(cids=", ".join(named)))
            return []
        kept, merged = self._ask_kept(plan)
        plan = [p for p in plan if p[0] not in {c for c, _ in kept}]
        if not plan:
            self._say_kept(kept)
            return None
        return self._take(plan, kept, merged)

    def _named_selection(self) -> list[str] | None:
        """The selected connectors that name a library entry; None (and the reason in the
        window) when there are none or no library is open."""
        cids = self.selected_connectors()
        if not cids:
            self.outcome.setText(S.SELECT_HARNESS_CONNECTOR)
            return None
        named = [c for c in cids if self.store.doc.meta.connector(c).library]
        if not named:
            self.outcome.setText(S.NO_LIBRARY_ENTRY.format(cid=cids[0]))
            return None
        if self.library is None:
            self.outcome.setText(S.CHOOSE_LIBRARY)
            return None
        return named

    def _update_plan(self, named: list[str]) -> list[_Update] | None:
        """For each connector of `named` that differs from its entry: the connector, the entry,
        what differs and which side changed. None when an entry cannot be found."""
        assert self.library is not None
        plan: list[_Update] = []
        for cid in named:
            name = self.store.doc.meta.connector(cid).library
            assert name is not None
            try:
                entry = self.library.find(name)
            except LibraryError as exc:
                self.outcome.setText(S.CANNOT_UPDATE_ENTRY.format(cid=cid, error=exc))
                return None
            found = drift(self.store.doc, cid, entry)
            if found:
                plan.append((cid, entry, found, changed(self.store.doc, cid, entry)))
        return plan

    def _ask_kept(self, plan: list[_Update]) -> tuple[list[tuple[str, str]], set[str]]:
        """Ask about the connectors of `plan` changed in the harness (one question): the
        connectors and sides that keep their edit (empty when the person takes the library),
        and the connectors that take only the library's lines (Take library changes only)."""
        asks = [(c, e.name, side, f) for c, e, f, side in plan if side in ("here", "both")]
        if not asks:
            return [], set()
        can_merge = all(mergeable(self.store.doc, c) for c, _, _, _ in asks)
        if len(asks) == 1:
            cid, name, side, found = asks[0]
            answer = self.confirm_update(cid, name, SIDE_WORDS[side], found, can_merge=can_merge)
        else:
            answer = self.confirm_updates(asks, can_merge=can_merge)
        if answer == MERGE:
            return [], {c for c, _, _, _ in asks}
        return ([] if answer == TAKE else [(c, side) for c, _, side, _ in asks]), set()

    def _say_kept(self, kept: list[tuple[str, str]]) -> None:
        cid, side = kept[0]
        if self.shown_entry is not None:
            self.outcome.setText(S.UPDATE_COMPARE.format(cid=cid, entry=self.shown_entry))
            self.shown_entry = None
        elif len(kept) == 1:
            kept_text = S.UPDATE_KEPT_BOTH if side == "both" else S.UPDATE_KEPT
            self.outcome.setText(kept_text.format(cid=cid))
        else:
            self.outcome.setText(S.UPDATES_KEPT.format(cids=", ".join(c for c, _ in kept)))

    def _take(
        self, plan: list[_Update], kept: list[tuple[str, str]], merged: set[str] | None = None
    ) -> list[str] | None:
        """Take the library version of each connector of `plan` in one undo step; a connector
        of `merged` takes only the lines that changed in the library (R147, `merge_entry`)."""
        merged = merged or set()
        own: dict[str, list[str]] = {}

        def take(doc: HarnessDoc, cid: str, entry: LibraryEntry) -> list[str]:
            if cid not in merged:
                return update_entry(doc, cid, entry, force=True)
            taken, own[cid] = merge_entry(doc, cid, entry)
            return taken

        def edit(doc: HarnessDoc) -> list[tuple[str, list[str]]]:
            own.clear()
            return [(c, take(doc, c, e)) for c, e, _, _ in plan]

        if len(plan) == 1:
            what_undo = S.UNDO_UPDATE_ENTRY.format(cid=plan[0][0], entry=plan[0][1].name)
        else:
            what_undo = S.UNDO_UPDATE_ENTRIES.format(n=len(plan))
        before = {c: self._interface_of(c) for c, _, _, _ in plan}
        taken = self.store.apply(what_undo, edit)
        if taken is None:
            self.outcome.setText(S.UPDATE_FAILED.format(cid=plan[0][0]))
            return None
        if len(taken) == 1:
            cid, lines = taken[0]
            what = "; ".join(lines[:3])
            if len(lines) > 3:
                what += S.AND_N_MORE.format(n=len(lines) - 3)
            text = S.UPDATED_FROM_ENTRY.format(cid=cid, entry=plan[0][1].name, what=what)
            if not lines:  # a merge where each library change is in a section changed here too
                text = S.MERGED_NOTHING.format(cid=cid, entry=plan[0][1].name)
            self.store.message.emit(S.UPDATED_FROM_LIBRARY.format(cid=cid))
            result = lines
        else:
            names = ", ".join(c for c, _ in taken)
            text = S.UPDATED_MANY.format(n=len(taken), cids=names)
            self.store.message.emit(S.UPDATED_MANY_FROM_LIBRARY.format(n=len(taken), cids=names))
            result = [f"{c}: {line}" for c, lines in taken for line in lines]
        if kept:
            text += " " + S.UPDATES_KEPT.format(cids=", ".join(c for c, _ in kept))
        if any(own.values()):
            n = sum(len(lines) for lines in own.values())
            text += " " + S.UPDATE_KEPT_OWN.format(n=n, cids=", ".join(c for c in own if own[c]))
        if any(became_list(was, self._interface_of(c)) for c, was in before.items()):
            text += " " + S.INTERFACE_LIST_OLDER  # a colleague on 6.40 cannot open it (UPG-11)
        self.outcome.setText(text)
        return result

    def _interface_of(self, cid: str) -> object:
        """The interface of the connector `cid` of the open harness (one name, several, None)."""
        doc = self.store.doc
        return doc.meta.connector(cid).interface if cid in doc.connectors else None
