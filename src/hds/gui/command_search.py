# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Help > Find command… (Ctrl+Shift+P): every command of the menus of a window, found by its
name (POL-05).

The list is made from the menu bar each time the window opens, so it holds the same commands,
names, icons and keys as the menus (the Diagram menu too, and Open recent). Each row shows the
menu path (with the icon of the menu) and the key. The words of the filter must all be in the
path, in any order and case.
Enter (or a click) runs the command and closes the window; a command that is greyed out in its
menu is greyed out here and does not run. Nothing is stored and nothing new is done: the window
only triggers the actions of the menus.

`ListSearch` is the shared part: the filter field, the list and its keys (Up, Down, Enter). Edit >
Go to… (`hds.gui.go_to`, roadmap R76) is built on it too.
"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QEvent, QObject, Qt, QTimer
from PySide6.QtGui import QAction, QKeyEvent, QKeySequence
from PySide6.QtWidgets import (
    QHeaderView,
    QLineEdit,
    QMenu,
    QMenuBar,
    QTreeWidget,
    QTreeWidgetItem,
    QWidget,
)

from hds.gui import strings as S
from hds.gui.a11y import TypedCount, announce
from hds.gui.dialogs import Dialog, EmptyNote, note_label

SEPARATOR = " › "


@dataclass(frozen=True)
class Command:
    """One entry of a menu: its path ("Insert › Add connector"), its key and its action."""

    path: str
    keys: str
    action: QAction


def _plain(text: str) -> str:
    """A menu text without its mnemonic marks (`&File` -> File; `&&` stays one `&`)."""
    return text.replace("&&", "\0").replace("&", "").replace("\0", "&")


def commands(bar: QMenuBar) -> list[Command]:
    """The commands of the menus of `bar`, in menu order (submenus included, separators and
    hidden entries left out)."""
    out: list[Command] = []

    def walk(menu: QMenu, path: list[str]) -> None:
        menu.aboutToShow.emit()  # menus that fill themselves when they open (Diagram)
        for act in menu.actions():
            if act.isSeparator() or not act.isVisible():
                continue
            name = _plain(act.text())
            sub = act.menu()
            if isinstance(sub, QMenu):
                walk(sub, [*path, name])
                continue
            keys = act.shortcut().toString(QKeySequence.SequenceFormat.NativeText)
            out.append(Command(SEPARATOR.join([*path, name]), keys, act))

    for top in bar.actions():
        menu = top.menu()
        if isinstance(menu, QMenu) and top.isVisible():
            walk(menu, [_plain(top.text())])
    return out


def matches(path: str, text: str) -> bool:
    """True when every word of `text` is in `path` (any order, any case)."""
    low = path.lower()
    return all(word in low for word in text.lower().split())


class ListSearch(Dialog):
    """A filter field over a list of rows that Enter (or a click) acts on: the shared part of
    Find command… and Go to… (roadmap R76). Up and Down in the field move through the rows
    that are not greyed out; a subclass fills the list in `search` and acts in `run_item`."""

    ROLE = Qt.ItemDataRole.UserRole
    NAME = "list_search"  # the object names of the field and the list begin with it

    def __init__(
        self,
        title: str,
        placeholder: str,
        list_name: str,
        headers: tuple[str, str],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(title, parent)
        self.text = QLineEdit()
        self.text.setObjectName(f"{self.NAME}_text")
        self.text.setPlaceholderText(placeholder)
        self.text.setAccessibleName(title)
        self.text.setClearButtonEnabled(True)
        self.box.addWidget(self.text)
        self.count_said = TypedCount(self.text)  # once typing pauses (R-A11Y-96)
        self.results = QTreeWidget()
        self.results.setObjectName(f"{self.NAME}_list")
        self.results.setAccessibleName(list_name)
        self.results.setColumnCount(2)
        self.results.setHeaderLabels(list(headers))
        self.empty_note = EmptyNote(self.results, S.LIST_EMPTY)  # not a blank box (VIS10-07)
        self.results.setRootIsDecorated(False)
        self.results.setUniformRowHeights(True)
        header = self.results.header()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.box.addWidget(self.results, 1)
        self.note = note_label()
        self.box.addWidget(self.note)
        self.text.textChanged.connect(lambda _t: self.typed())
        self.text.installEventFilter(self)  # Up, Down and Enter act on the list
        self.results.itemActivated.connect(lambda item, _col: self.run_item(item))
        self.results.itemClicked.connect(lambda item, _col: self.run_item(item))
        # wide enough for the part of a row that tells it from the others ("Link IF-12 (SAS ↔
        # PCDU, Solar array input)"), at most 3/4 of the screen (VIS3-12)
        width = self.fontMetrics().averageCharWidth() * 96
        height = width * 3 // 4
        if (screen := self.screen()) is not None:
            room = screen.availableGeometry()
            width, height = min(width, room.width() * 3 // 4), min(height, room.height() * 3 // 4)
        self.resize(width, height)

    def typed(self) -> int:
        """Filter again after a key in the field and say how many rows match ("3 found."), as
        Find does: the note only changes when nothing matches, so a screen reader heard nothing
        while there were rows, and Enter went to the first one unheard (A11Y2-05). The count is
        said once typing pauses (R-A11Y-96); with no row the note says why, and no count waits
        to come after it."""
        n = self.search()
        if n:
            self.count_said.later(S.N_FOUND.format(n=n))
        else:
            self.count_said.cancel()
        return n

    def search(self) -> int:
        """Fill the list with the rows that match the filter. Returns how many there are."""
        raise NotImplementedError

    def run_item(self, item: QTreeWidgetItem | None) -> bool:
        """Act on the row `item` (False when it cannot be acted on)."""
        raise NotImplementedError

    def select_first(self) -> None:
        """Make the first row that is not greyed out the current one."""
        first = next((it for it in self._items() if it.flags() & _ENABLED), None)
        if first is not None:
            self.results.setCurrentItem(first)

    def _items(self) -> list[QTreeWidgetItem]:
        n = self.results.topLevelItemCount()
        return [it for i in range(n) if (it := self.results.topLevelItem(i)) is not None]

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if watched is self.text and isinstance(event, QKeyEvent):
            if event.type() == QEvent.Type.KeyPress:
                key = event.key()
                if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Down, Qt.Key.Key_Up):
                    self.count_said.cancel()  # the row is said or acted on instead
                if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                    self.run_item(self.results.currentItem())
                    return True
                if key in (Qt.Key.Key_Down, Qt.Key.Key_Up):
                    self._move(1 if key == Qt.Key.Key_Down else -1)
                    return True
        return super().eventFilter(watched, event)

    def _move(self, by: int) -> None:
        items = self._items()
        if not items:
            return
        now = self.results.currentItem()
        row = items.index(now) if now in items else -1
        for _ in items:  # the next row that is not greyed out (it wraps)
            row = (row + by) % len(items)
            if items[row].flags() & _ENABLED:
                self.results.setCurrentItem(items[row])
                self.say_row(items[row], row, len(items))
                return

    def say_row(self, item: QTreeWidgetItem, row: int, n: int) -> str:
        """Say the row that Up or Down chose, with its place ("Zoom in, Ctrl++ (3 of 12)"): the
        focus stays in the field, so a screen reader said nothing (A11Y3-01). Returns it."""
        cells = [" ".join(item.text(c).split()) for c in range(self.results.columnCount())]
        text = S.ROW_OF.format(text=", ".join(c for c in cells if c), row=row + 1, n=n)
        announce(self.text, text)
        return text


class CommandSearch(ListSearch):
    """The window of Find command…: a filter field over the list of the commands."""

    NAME = "command_search"

    def __init__(self, bar: QMenuBar, parent: QWidget | None = None) -> None:
        super().__init__(
            S.COMMAND_SEARCH_TITLE,
            S.COMMAND_SEARCH_PLACEHOLDER,
            S.COMMAND_SEARCH_LIST,
            (S.COMMAND_SEARCH_COMMAND, S.COMMAND_SEARCH_KEY),
            parent,
        )
        self.bar = bar
        self.all: list[Command] = []

    def present(self) -> None:
        """Read the menus again (what is enabled now), clear the filter and show."""
        self.all = commands(self.bar)
        self.text.clear()
        self.search()
        super().present()
        self.text.setFocus()

    def search(self) -> int:
        """List the commands that match the filter. Returns how many there are."""
        text = self.text.text()
        self.results.clear()
        found = [c for c in self.all if matches(c.path, text)]
        for c in found:
            item = QTreeWidgetItem([c.path, c.keys])
            item.setIcon(0, c.action.icon())
            item.setData(0, self.ROLE, c)
            tip = c.action.toolTip()
            if tip and tip != _plain(c.action.text()):
                item.setToolTip(0, tip)
            if not c.action.isEnabled():
                item.setFlags(item.flags() & ~_ENABLED)
            self.results.addTopLevelItem(item)
        self.select_first()
        if not found:
            self.note.setText(S.COMMAND_SEARCH_NONE)
        else:
            self.note.setText(S.COMMAND_SEARCH_HINT)
        return len(found)

    def run_item(self, item: QTreeWidgetItem | None) -> bool:
        """Run the command of `item` and close (False when it is greyed out)."""
        if item is None:
            return False
        command = item.data(0, self.ROLE)
        if not isinstance(command, Command) or not command.action.isEnabled():
            self.note.setText(S.COMMAND_SEARCH_OFF)
            return False
        self.close()
        # after the window closed, so that a dialog of the command comes to the front
        QTimer.singleShot(0, command.action.trigger)
        return True


_ENABLED = Qt.ItemFlag.ItemIsEnabled
