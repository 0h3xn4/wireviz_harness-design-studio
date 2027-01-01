# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The window of a whole device (`NewDeviceDialog`, New device… and Edit device… of the devices
window): its name, the table of its connectors and the pins of the selected one, saved to the
library; and what changed on the disk while it was open (`device_changes`, `changes_text`)."""

from __future__ import annotations

import copy
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QFormLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QWidget,
)

from hds.gui import strings as S
from hds.gui.a11y import name_controls
from hds.gui.cell_table import CellModel, CellTable, put_block
from hds.gui.device_window_base import (
    _PART_KEYS,
    CONNECTOR_KEYS,
    CONNECTOR_WIDTH,
    PIN_KEYS,
    PIN_WIDTH,
    WINDOW_ONLY_KEYS,
    _number_text,
    ask_replace,
    device_exists,
)
from hds.gui.dialogs import Dialog, MessageBox, _button_row, note_label, undo_keys, widen
from hds.gui.inspector_fields import became_list, split_name_note
from hds.gui.theme import mark
from hds.library import (
    DEVICE_FIELDS,
    DeviceConnector,
    DevicePin,
    LibraryError,
    merged_device,
    read_device,
    save_device,
    snapshot,
)
from hds.meta import interface_text, interface_value


def _interface_notes(
    connectors: Sequence[DeviceConnector], loaded: Sequence[DeviceConnector | None]
) -> str:
    """What a save did to the interface names of the connectors: a name with a comma split into
    several (PRW-15), and the first list in the device, which HDS 6.40 and older cannot read
    (UPG-11); each note with a space before it, or ""."""
    pairs = list(zip(connectors, loaded, strict=False))
    text = "".join(
        " " + note
        for c, was in pairs
        if was is not None and (note := split_name_note(was.interface, c.interface))
    )
    if any(became_list(was.interface if was else None, c.interface) for c, was in pairs):
        text += " " + S.INTERFACE_LIST_OLDER_DEVICE
    return text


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
MIN_ROWS = 2  # the fewest whole rows that each table of the window shows (VIS7-05)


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
        # the one header (VIS10-04): one sentence, the rest behind How this works (F1)
        head = self.add_header(S.NEW_DEVICE_TEXT, S.NEW_DEVICE_MORE)
        text = head.line
        head.setMinimumWidth(text.fontMetrics().averageCharWidth() * 70)
        # every line of the note at the narrowest width: a small window cut it mid-line (VIS7-05)
        text.setMinimumHeight(text.heightForWidth(text.fontMetrics().averageCharWidth() * 50))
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
        undo_keys(self, self.undo, self.redo)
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
        # never less than two whole rows: a small window shrank the tables to half a row and
        # kept empty space instead (VIS7-05); the window's minimum height follows
        table.min_rows = MIN_ROWS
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
            self.pin_table.setAccessibleName(S.DEVICE_PINS)
            return
        self.pin_table.setEnabled(True)
        self.pins_label.setText(S.PINS_OF.format(cid=self.connector_rows[c][0]))
        # the table's own name says whose pins too: "Pins of the connector" did not (A11Y3-10)
        self.pin_table.setAccessibleName(self.pins_label.text())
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
            for key in (*DEVICE_FIELDS, *WINDOW_ONLY_KEYS, "manufacturer"):
                if v[key]:
                    fields[key] = v[key]
                else:
                    fields.pop(key, None)
            extras = {p.pin: p.extra for p in was.pins} if was is not None else {}
            interface = interface_value(v["interface"])
            if was is not None and v["interface"] == (interface_text(was.interface) or ""):
                interface = was.interface  # a cell not edited keeps its value (PRW-15)
            out.append(
                DeviceConnector(
                    v["id"],
                    interface=interface,
                    pins=tuple(self._pin(p, extras) for p in pins),
                    manufacturer=v["manufacturer"] or None,
                    fields=fields,
                    attrs=dict(was.attrs) if was is not None else {},
                    base=was.base if was is not None else None,
                    **{k: v[k] or None for k in _PART_KEYS},
                )
            )
        return out

    def _names_twice(self) -> str:
        """The first interface cell that names one interface twice ("": none)."""
        column = CONNECTOR_KEYS.index("interface")
        for row in self.connector_rows:
            names = [t.strip() for t in row[column].split(",") if t.strip()]
            for name in names:
                if names.count(name) > 1:
                    return S.INTERFACE_NAME_TWICE.format(connector=row[0], name=name)
        return ""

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
            if key == "interface":  # several names: "A, B" (decision D4)
                value = interface_text(c.interface)
            elif key in ("id", *_PART_KEYS):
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
        twice = self._names_twice()
        if twice:  # refused as the Inspector refuses it, not dropped (PRW-15)
            self.outcome.setText(S.CANNOT_SAVE_DEVICE.format(error=twice))
            return None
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
        users = drifted_harnesses(project, folder, written.stem) if replace and project else []
        if users:  # the harnesses that now differ from the device (HF2-11, CHK-A04)
            text += " " + S.DEVICE_USED_BY.format(names=", ".join(users))
        if overwritten:
            text += " " + S.DEVICE_OTHER_CHANGE_KEPT.format(file=f"{written.name}.bak")
        text += _interface_notes(connectors, self.loaded)
        self.outcome.setText(text)
        self.baseline = self._typed()  # in the library now: Close does not ask
        if self.editing == written.stem:
            self.watch_disk()
        self.saved.emit(written.stem)
        return written


def drifted_harnesses(project: Path, folder: Path, device: str) -> list[str]:
    """The harnesses of the folder `project` whose connectors of `device` differ from the
    library `folder` now: their Check shows library-drift (CHK-A04). None of them when the
    library cannot be read."""
    from hds.library import LibraryError, load_library
    from hds.library_users import device_drift

    try:
        lib = load_library(folder)
    except LibraryError:
        return []
    return device_drift(project, lib, device)
