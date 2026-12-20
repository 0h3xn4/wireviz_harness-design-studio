# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Type-ahead in an open menu (HF7-12, decision D7; first promised by A11Y-13).

With a menu open, the letters typed within a short pause go to the first enabled entry whose
text starts with them ("Ex" to Export…, case and the `&` of a mnemonic ignored). The entry is
made active as by the arrow keys, never run, and a submenu is not opened: Enter runs the entry,
Right opens the submenu. The same letter again goes to the next entry that starts with it. A
first letter that no entry starts with is left to Qt, so an underlined letter still works there;
Alt+letter on the menu bar is not touched.

Qt's own search (`SH_Menu_KeyboardSearch`) counts the typed letters anywhere in an entry, so
"Ex" went to *Open example…* and "Ne" opened *Type of a new link*. The style installs this
filter on every menu it polishes (`hds.gui.theme.style`), so the menus made later (a filled
Diagram menu, a context menu) have it too.
"""

from __future__ import annotations

import time

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QAction, QKeyEvent
from PySide6.QtWidgets import QApplication, QMenu, QWidget

PAUSE_S = 1.0  # typed letters are kept this long after the last one
_OTHER_KEYS = (
    Qt.KeyboardModifier.ControlModifier
    | Qt.KeyboardModifier.AltModifier
    | Qt.KeyboardModifier.MetaModifier
)


def _plain(action: QAction) -> str:
    """The text of an entry as it reads: no `&` of a mnemonic (`&&` is one `&`), lower case."""
    return action.text().replace("&&", "\0").replace("&", "").replace("\0", "&").casefold()


def _entries(menu: QMenu) -> list[QAction]:
    return [a for a in menu.actions() if a.isVisible() and a.isEnabled() and not a.isSeparator()]


class MenuSearch(QObject):
    """The event filter of the menus: one for the whole program (only one menu takes keys at a
    time), with the letters typed so far and the menu they were typed in."""

    def __init__(self) -> None:
        super().__init__()
        self.typed = ""
        self._menu: QMenu | None = None
        self._last = 0.0

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if not isinstance(watched, QMenu):
            return False
        kind = event.type()
        if kind in (QEvent.Type.Show, QEvent.Type.Hide):
            if watched is self._menu:
                self.typed = ""  # a menu opened again starts from no letters
            return False
        if kind == QEvent.Type.KeyPress and isinstance(event, QKeyEvent):
            return self.key(watched, event)
        return False

    def key(self, menu: QMenu, event: QKeyEvent) -> bool:
        """True: the key went to an entry (or was taken by a search that goes on)."""
        text = event.text()
        if len(text) != 1 or not text.isprintable() or event.modifiers() & _OTHER_KEYS:
            return False
        now = time.monotonic()
        going_on = menu is self._menu and bool(self.typed) and now - self._last <= PAUSE_S
        if text == " " and not going_on:
            return False  # Space alone keeps its own meaning
        typed = (self.typed if going_on else "") + text.casefold()
        entries = _entries(menu)
        found = next((a for a in entries if _plain(a).startswith(typed)), None)
        if found is None and len(set(typed)) == 1:
            # the same letter again: the next entry that starts with it, round to the first
            same = [a for a in entries if _plain(a).startswith(typed[0])]
            if same:
                active = menu.activeAction()
                at = same.index(active) + 1 if active in same else 0
                found, typed = same[at % len(same)], typed[0]
        if found is None and going_on:
            # no entry goes on with this letter: a new search from it
            typed = text.casefold()
            found = next((a for a in entries if _plain(a).startswith(typed)), None)
        if found is None and not going_on:
            self.typed = ""
            return False  # no entry starts with it: Qt's own keys (a mnemonic letter)
        self._menu, self._last = menu, now
        if found is None:
            self.typed = ""
            return True  # within a search: the key does nothing rather than run an entry
        self.typed = typed
        go_to(menu, found)
        return True


def go_to(menu: QMenu, action: QAction) -> None:
    """Make `action` the active entry of `menu` as the arrow keys do: not run, and a submenu
    stays closed. (`QMenu.setActiveAction` opens the submenu of the entry at once.)"""
    for _ in range(len(menu.actions()) + 1):
        if menu.activeAction() is action:
            return
        QApplication.sendEvent(
            menu, QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Down, Qt.KeyboardModifier.NoModifier)
        )


_SEARCH = MenuSearch()


def type_ahead(widget: QWidget) -> None:
    """Give the menu `widget` the type-ahead (any other widget is left as it is)."""
    if isinstance(widget, QMenu):
        widget.installEventFilter(_SEARCH)
