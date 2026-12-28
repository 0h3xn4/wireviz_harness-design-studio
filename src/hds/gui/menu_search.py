# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Type-ahead in an open menu (HF7-12, decision D7; first promised by A11Y-13).

With a menu open, the letters typed within a short pause go to the first enabled entry whose
text starts with them ("Ex" to Export…, case and the `&` of a mnemonic ignored). The entry is
made active as by the arrow keys, never run, and a submenu is not opened: Enter runs the entry,
Right opens the submenu. HF10-19: when the entry was reached by its underlined letter (`T` of
*Type of a new link*, which no other entry underlines) and the next letter goes to no entry of
the menu, that letter opens the submenu and goes on into it, as in any menu (`Alt+G`, `T`, `D`);
`Hi` still goes to *Highlight*. The same letter again goes to the next entry that starts with
it, and a whole name to the entry of that name ("wire" to *Wire*, also below *Wires*). A first
letter that no entry starts with but an enabled entry underlines is left to Qt, so an underlined
letter still works there; Alt+letter on the menu bar is not touched.

HF8-05: letters that no enabled entry starts with (a typo, or the word of a greyed entry such as
*Undo* with nothing to undo) jump nowhere: no entry is active, so Enter runs nothing, a tip at
the menu says that nothing matched or that the entry is greyed now, and the next letters go on
from these (before, a new search from the last letter took "undo" to *Delete*). HF8-06: a letter
typed in an open menu is the menu's (its `ShortcutOverride` is taken), and a letter the menu does
not use is not passed on to the menu bar, so no shortcut of the canvas behind the menu runs (`B`
added a block, `L` link mode, `W` wire mode, and *Wire* could not be reached by `w`).

Qt's own search (`SH_Menu_KeyboardSearch`) counts the typed letters anywhere in an entry, so
"Ex" went to *Open example…* and "Ne" opened *Type of a new link*. The style installs this
filter on every menu it polishes (`hds.gui.theme.style`), so the menus made later (a filled
Diagram menu, a context menu) have it too.
"""

from __future__ import annotations

import time

from PySide6.QtCore import QEvent, QObject, QPoint, Qt
from PySide6.QtGui import QAction, QKeyEvent
from PySide6.QtWidgets import QApplication, QMenu, QStyle, QToolTip, QWidget
from shiboken6 import isValid

from hds.gui import strings as S
from hds.gui.a11y import announce

PAUSE_S = 1.0  # typed letters are kept this long after the last one
_OTHER_KEYS = (
    Qt.KeyboardModifier.ControlModifier
    | Qt.KeyboardModifier.AltModifier
    | Qt.KeyboardModifier.MetaModifier
)


def _letter(event: QKeyEvent) -> bool:
    """A key that types one letter (digit, sign, Space), without Ctrl, Alt or Meta."""
    text = event.text()
    return len(text) == 1 and text.isprintable() and not event.modifiers() & _OTHER_KEYS


def _shown(action: QAction) -> str:
    """The text of an entry as it reads: no `&` of a mnemonic (`&&` is one `&`)."""
    return action.text().replace("&&", "\0").replace("&", "").replace("\0", "&")


def _plain(action: QAction) -> str:
    """The text of an entry as it reads, in lower case."""
    return _shown(action).casefold()


def _name(action: QAction) -> str:
    """The whole name of an entry: its plain text without the `…` of an entry that asks more."""
    return _plain(action).removesuffix("...").removesuffix("…").rstrip()


def _mnemonic(action: QAction) -> str:
    """The underlined letter of an entry (the one after a single `&`), in lower case, or ""."""
    text, at = action.text(), 0
    while (at := text.find("&", at)) != -1 and at + 1 < len(text):
        if text[at + 1] != "&":
            return text[at + 1].casefold()
        at += 2
    return ""


def _visible(menu: QMenu) -> list[QAction]:
    return [a for a in menu.actions() if a.isVisible() and not a.isSeparator()]


def _entries(menu: QMenu) -> list[QAction]:
    return [a for a in _visible(menu) if a.isEnabled()]


def _first(entries: list[QAction], typed: str) -> QAction | None:
    """The entry of that very name ("wire" to *Wire*, also below *Wires*), else the first entry
    that starts with the letters."""
    exact = next((a for a in entries if _name(a) == typed), None)
    return exact or next((a for a in entries if _plain(a).startswith(typed)), None)


def _search(menu: QMenu, typed: str) -> tuple[QAction | None, str, QAction | None]:
    """The enabled entry the letters go to (or None), the letters kept, and the greyed entry
    they name when no enabled entry is found."""
    shown = _visible(menu)
    entries = [a for a in shown if a.isEnabled()]
    greyed = [a for a in shown if not a.isEnabled()]
    found = _first(entries, typed)
    # the whole name of a greyed entry stops there: "export" with Export… greyed does not go on
    # to Export project… (HF8-05)
    stop = next((a for a in greyed if _name(a) == typed), None)
    if stop is not None:
        return (found if found is not None and _name(found) == typed else None), typed, stop
    if found is None and len(set(typed)) == 1:
        # the same letter again: the next entry that starts with it, round to the first
        same = [a for a in entries if _plain(a).startswith(typed[0])]
        if same:
            active = menu.activeAction()
            found = same[(same.index(active) + 1 if active in same else 0) % len(same)]
        typed = typed[0]
    if found is None:
        stop = next((a for a in greyed if _plain(a).startswith(typed)), None)
    return found, typed, stop


def _underlined_only(menu: QMenu, typed: str) -> bool:
    """No entry starts with the letter, but an enabled entry underlines it (its mnemonic)."""
    shown = _visible(menu)
    return not any(_plain(a).startswith(typed) for a in shown) and any(
        _mnemonic(a) == typed for a in shown if a.isEnabled()
    )


def _opens_by_underline(menu: QMenu, found: QAction, typed: str) -> bool:
    """`found` has a submenu and `typed` is its underlined letter, which no other enabled entry of
    `menu` underlines (HF10-19)."""
    if found.menu() is None or _mnemonic(found) != typed:
        return False
    return sum(1 for a in _entries(menu) if _mnemonic(a) == typed) == 1


class MenuSearch(QObject):
    """The event filter of the menus: one for the whole program (only one menu takes keys at a
    time), with the letters typed so far and the menu they were typed in."""

    def __init__(self) -> None:
        super().__init__()
        self.typed = ""
        self._menu: QMenu | None = None
        self._last = 0.0
        self._tip: QMenu | None = None  # the menu that shows the tip "no entry"
        # the entry with a submenu that its underlined letter made active (HF10-19)
        self._underlined: QAction | None = None

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if not isinstance(watched, QMenu):
            return False
        kind = event.type()
        if kind in (QEvent.Type.Show, QEvent.Type.Hide):
            if watched is self._menu:
                self.typed = ""  # a menu opened again starts from no letters
                self._underlined = None
            if watched is self._tip:
                self._hide_tip()
            return False
        if kind == QEvent.Type.ShortcutOverride and isinstance(event, QKeyEvent):
            if _letter(event):
                # HF8-06: a letter typed in an open menu is for the menu, never for a shortcut
                # of the canvas behind it (B adds a block, L link mode, W wire mode)
                event.accept()
                return True
            return False
        if kind == QEvent.Type.KeyPress and isinstance(event, QKeyEvent):
            return self.key(watched, event)
        return False

    def key(self, menu: QMenu, event: QKeyEvent) -> bool:
        """True: the key went to an entry (or was taken by the search)."""
        if not _letter(event):
            return False
        text = event.text()
        now = time.monotonic()
        going_on = menu is self._menu and bool(self.typed) and now - self._last <= PAUSE_S
        if text == " " and not going_on:
            # Space alone keeps its own meaning: where it runs the active entry, Qt runs it;
            # elsewhere it does nothing (Qt would pass it on to the menu bar and its shortcuts)
            hint = QStyle.StyleHint.SH_Menu_SpaceActivatesItem
            return not menu.style().styleHint(hint, None, menu)
        typed = (self.typed if going_on else "") + text.casefold()
        found, typed, greyed = _search(menu, typed)
        underlined, self._underlined = self._underlined, None
        if found is None and underlined is not None and menu.activeAction() is underlined:
            return self._into_submenu(menu, underlined, event)
        if found is None and not going_on and _underlined_only(menu, typed):
            self.typed = ""
            return False  # no entry starts with it, but an enabled one underlines it: Qt's key
        self._menu, self._last, self.typed = menu, now, typed
        if found is None:
            # HF8-05: no entry goes on with these letters, or only a greyed one: no jump to an
            # unrelated entry (a new search from the last letter took "undo" to Delete); no
            # entry is active, so Enter runs nothing, and the search goes on from these letters
            self._nothing(menu, typed, greyed)
            return True
        self._hide_tip()
        go_to(menu, found)
        if len(typed) == 1 and _opens_by_underline(menu, found, typed):
            self._underlined = found
        return True

    def _into_submenu(self, menu: QMenu, action: QAction, event: QKeyEvent) -> bool:
        """Open the submenu of `action` (as Right does) and give it the key `event`: the letter
        after an underlined letter goes on into the submenu (HF10-19)."""
        self.typed = ""
        self._hide_tip()
        QApplication.sendEvent(
            menu, QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Right, Qt.KeyboardModifier.NoModifier)
        )
        sub = action.menu()
        if isinstance(sub, QMenu) and sub.isVisible():
            key = QKeyEvent(QEvent.Type.KeyPress, event.key(), event.modifiers(), event.text())
            QApplication.sendEvent(sub, key)
        return True

    def _nothing(self, menu: QMenu, typed: str, greyed: QAction | None) -> None:
        """No entry is active, and a tip at the menu (and the screen reader) says why."""
        menu.setActiveAction(None)  # type: ignore[arg-type]
        if greyed is not None:
            text = S.MENU_SEARCH_GREYED.format(typed=typed, entry=_shown(greyed))
        else:
            text = S.MENU_SEARCH_NONE.format(typed=typed)
        QToolTip.showText(menu.mapToGlobal(QPoint(menu.width(), 0)), text, menu)
        self._tip = menu
        announce(menu, text)

    def _hide_tip(self) -> None:
        if self._tip is not None:
            self._tip = None
            QToolTip.hideText()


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
    """Give the menu `widget` the type-ahead (any other widget is left as it is). At the exit of
    Python the C++ side of the search goes first, while Qt still polishes the menus it tears
    down (seen on Windows): such a menu is left without it (R-BLD-58)."""
    if isinstance(widget, QMenu) and isValid(_SEARCH):
        widget.installEventFilter(_SEARCH)
