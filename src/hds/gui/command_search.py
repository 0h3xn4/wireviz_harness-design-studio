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
from hds.gui.dialogs import Dialog, note_label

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


class CommandSearch(Dialog):
    """The window of Find command…: a filter field over the list of the commands."""

    ROLE = Qt.ItemDataRole.UserRole

    def __init__(self, bar: QMenuBar, parent: QWidget | None = None) -> None:
        super().__init__(S.COMMAND_SEARCH_TITLE, parent)
        self.bar = bar
        self.all: list[Command] = []
        self.text = QLineEdit()
        self.text.setObjectName("command_search_text")
        self.text.setPlaceholderText(S.COMMAND_SEARCH_PLACEHOLDER)
        self.text.setAccessibleName(S.COMMAND_SEARCH_TITLE)
        self.text.setClearButtonEnabled(True)
        self.box.addWidget(self.text)
        self.results = QTreeWidget()
        self.results.setObjectName("command_search_list")
        self.results.setAccessibleName(S.COMMAND_SEARCH_LIST)
        self.results.setColumnCount(2)
        self.results.setHeaderLabels([S.COMMAND_SEARCH_COMMAND, S.COMMAND_SEARCH_KEY])
        self.results.setRootIsDecorated(False)
        self.results.setUniformRowHeights(True)
        header = self.results.header()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.box.addWidget(self.results, 1)
        self.note = note_label()
        self.box.addWidget(self.note)
        self.text.textChanged.connect(lambda _t: self.search())
        self.text.installEventFilter(self)  # Up, Down and Enter act on the list
        self.results.itemActivated.connect(lambda item, _col: self.run_item(item))
        self.results.itemClicked.connect(lambda item, _col: self.run_item(item))
        width = self.fontMetrics().averageCharWidth() * 64
        self.resize(width, width * 3 // 4)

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
        first = next((it for it in self._items() if it.flags() & _ENABLED), None)
        if first is not None:
            self.results.setCurrentItem(first)
        if not found:
            self.note.setText(S.COMMAND_SEARCH_NONE)
        else:
            self.note.setText(S.COMMAND_SEARCH_HINT)
        return len(found)

    def _items(self) -> list[QTreeWidgetItem]:
        n = self.results.topLevelItemCount()
        return [it for i in range(n) if (it := self.results.topLevelItem(i)) is not None]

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

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if watched is self.text and isinstance(event, QKeyEvent):
            if event.type() == QEvent.Type.KeyPress:
                key = event.key()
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
                return


_ENABLED = Qt.ItemFlag.ItemIsEnabled
