# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Accessible names: each control of the Workbench has one, for screen readers.

A control is a widget that a person clicks or types into (`CONTROLS`). `name_controls(root)`
gives each control below `root` that has no accessible name the name that a person sees next to
it: the text of a button (without the `&` of the shortcut and the `…`), or the text of its label
(a `QFormLayout` row or a label with a buddy). Controls without such a text (lists, tables, the
canvas, a field without a label) get a name from `hds.gui.strings` where they are made. The
parts of a composite control (the line edit of a combo box, the scroll buttons of a tab bar, the
clear button of a line edit) and the internal widgets of Qt are not controls of their own.

`tests/gui/test_accessibility.py` walks every widget of the main window and of each dialog and
fails on a control without a name; it also walks the accessibility tree that a screen reader
sees, so the line edit of an editable combo box (it takes the combo box's name) and the text area
of a text window (it takes the window title) are covered too (A11Y-10). A note label (an outcome
line of a dialog) is hidden while it has no text, so a screen reader meets no empty text
(A11Y-20).

Tab and tables (A11Y-01, decision D1). Qt lets a table keep Tab: one press per cell, so the
fields below a table in a form (the Inspector, a dialog) were practically out of reach by
keyboard. `keyboard_tables`, called by the style for every widget it polishes, turns that off:
Tab and Shift+Tab leave the table, the arrows move between cells, typing or F2 edits. A table
that is an editing sheet (`mark_sheet`: the Wires tab, the Pin matrix, the Pin table window)
keeps Tab between its cells, and Ctrl+Tab / Ctrl+Shift+Tab leave it, as in Qt's own text
fields.

What a screen reader on Linux gets differs from the Qt names in two places (accessibility audit
2, read over the AT-SPI bus with Orca). A line edit without a description of its own is described
by its placeholder, also when it holds a value: a filled Inspector field was read "PCDU_J7, not
given" (A11Y2-02). `placeholder_hints`, called by the style for every widget, describes such a
field by its own name while it has text (a screen reader leaves that out as said already), so the
placeholder is only heard while it is shown. And Qt gives a combo box its current text as the
name; only a label whose buddy it is names it, so a box named by `setAccessibleName` alone was
read by its value ("Block types combo box", A11Y2-03): `name_controls` puts the name in front of
the description of such a box."""

from __future__ import annotations

import html
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from functools import partial

from PySide6.QtCore import QEvent, QItemSelectionModel, QModelIndex, QObject, Qt, QTimer
from PySide6.QtGui import (
    QAccessible,
    QAccessibleAnnouncementEvent,
    QAccessibleEvent,
    QFocusEvent,
    QKeyEvent,
    QKeySequence,
    QShortcut,
)
from PySide6.QtWidgets import (
    QAbstractButton,
    QAbstractItemView,
    QAbstractScrollArea,
    QAbstractSlider,
    QAbstractSpinBox,
    QApplication,
    QComboBox,
    QDialog,
    QFormLayout,
    QGraphicsView,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLayoutItem,
    QLineEdit,
    QMenuBar,
    QPlainTextEdit,
    QScrollArea,
    QScrollBar,
    QTabBar,
    QTableView,
    QTableWidget,
    QTextEdit,
    QToolButton,
    QWidget,
)

from hds.gui import strings as S

CONTROLS: tuple[type[QWidget], ...] = (
    QAbstractButton,
    QLineEdit,
    QComboBox,
    QAbstractSpinBox,
    QAbstractSlider,
    QAbstractItemView,
    QTabBar,
    QGraphicsView,
    QTextEdit,
    QPlainTextEdit,
    QMenuBar,
)
# a widget inside one of these is a part of it, not a control of its own
_COMPOSITE: tuple[type[QWidget], ...] = (
    QComboBox,
    QAbstractSpinBox,
    QTabBar,
    QLineEdit,
    QAbstractItemView,
)


def is_control(widget: QWidget) -> bool:
    """True for a control that needs a name of its own."""
    if not isinstance(widget, CONTROLS) or isinstance(widget, QScrollBar | QHeaderView):
        return False
    # internal widgets of Qt (the toolbar extension button, ...); the tab bar of a tab widget is
    # one too by its name, but it is a control
    if widget.objectName().startswith("qt_") and not isinstance(widget, QTabBar):
        return False
    parent = widget.parentWidget()
    while parent is not None:
        if isinstance(parent, _COMPOSITE):
            return False
        parent = parent.parentWidget()
    return True


def controls(root: QWidget) -> list[QWidget]:
    """The controls of `root` and of its children (hidden ones too)."""
    found = [root] if is_control(root) else []
    return found + [w for w in root.findChildren(QWidget) if is_control(w)]


def _plain(text: str) -> str:
    """A visible text as a name: no `&` of a shortcut, no `…`, no line break."""
    return " ".join(text.replace("&&", "\0").replace("&", "").replace("\0", "&").split()).rstrip(
        "…"
    )


def _buddies(root: QWidget) -> set[int]:
    """The ids of the widgets of `root` that a label names as its buddy (on Linux the only way a
    combo box gets its label as its name)."""
    return {id(b) for label in root.findChildren(QLabel) if (b := label.buddy()) is not None}


def name_in_description(combo: QComboBox) -> None:
    """Put the accessible name of `combo` in front of its description (its own, else its
    tooltip), once: on Linux a combo box without a label buddy is read by its value only, and
    the description is read after it ("A3 combo box. A3. Paper of the PDF", A11Y2-03)."""
    name = combo.accessibleName().strip()
    base = combo.accessibleDescription() or combo.toolTip()
    if not name or base.startswith(name):
        return
    combo.setAccessibleDescription(f"{name}. {base}" if base else name)


def _label_texts(root: QWidget) -> dict[int, str]:
    """The texts of the labels of `root` by the id of the widget they label."""
    out: dict[int, str] = {}
    for label in root.findChildren(QLabel):
        buddy = label.buddy()
        if buddy is not None and label.text():
            out[id(buddy)] = label.text()
    for form in root.findChildren(QFormLayout):
        for row in range(form.rowCount()):
            item = form.itemAt(row, QFormLayout.ItemRole.FieldRole)
            field = item.widget() if item is not None else None
            row_label = form.labelForField(field) if field is not None else None
            if isinstance(row_label, QLabel) and row_label.text():
                out[id(field)] = row_label.text()
    return out


def visible_name(widget: QWidget, labels: dict[int, str] | None = None) -> str:
    """The name a person sees for `widget`: its own text, or the text of its label."""
    if isinstance(widget, QToolButton) and widget.defaultAction() is not None:
        action = widget.defaultAction()
        return _plain(action.iconText() or action.text())
    if isinstance(widget, QAbstractButton) and widget.text():
        return _plain(widget.text())
    text = (labels or {}).get(id(widget), "")
    return _plain(text)


def set_text(button: QAbstractButton, text: str) -> None:
    """The text of `button` and its accessible name together: `name_controls` gives a button the
    name of its text once, so a button whose text changes later (Export to Try again, Export 3
    harnesses) kept its first name for a screen reader (A11Y-110)."""
    button.setText(text)
    button.setAccessibleName(_plain(text))


def name_controls(root: QWidget) -> int:
    """Give each control of `root` without an accessible name its visible name. Returns how many
    controls got a name. The parts that a screen reader still reaches as a field of their own
    get the name of their whole: the line edit of an editable combo box, and a scroll area that
    takes focus its owner's name (`area_name`)."""
    labels = _label_texts(root)
    named = 0
    for widget in controls(root):
        if widget.accessibleName():
            continue
        name = visible_name(widget, labels)
        if name:
            widget.setAccessibleName(name)
            named += 1
    buddies = _buddies(root.window()) if sys.platform.startswith("linux") else None
    for combo in [root, *root.findChildren(QComboBox)]:
        if not isinstance(combo, QComboBox):
            continue
        if buddies is not None and id(combo) not in buddies:
            name_in_description(combo)
        edit = combo.lineEdit()
        if edit is not None and not edit.accessibleName() and combo.accessibleName():
            edit.setAccessibleName(combo.accessibleName())
        _follow_empty_choices(combo)
    for view in [root, *root.findChildren(QAbstractScrollArea)]:
        port = view.viewport() if isinstance(view, QAbstractScrollArea) else None
        if (
            port is not None
            and port.focusPolicy() != Qt.FocusPolicy.NoFocus
            and not port.accessibleName()
            and view.accessibleName()
        ):
            port.setAccessibleName(view.accessibleName())  # the view and its viewport are one
    for area in [root, *root.findChildren(QScrollArea)]:
        if (
            isinstance(area, QScrollArea)
            and not isinstance(area, CONTROLS)
            and area.focusPolicy() & Qt.FocusPolicy.TabFocus
            and not area.accessibleName()
        ):
            name = area_name(area)
            if name:
                area.setAccessibleName(name)
    return named


def area_name(area: QScrollArea) -> str:
    """The name of a scroll area that takes focus: the name of its content or of the nearest
    named widget around it (the Inspector), else the title of a dialog (the text of a text
    window). Never the title of the main window, which names the open file and changes with it:
    the Inspector's area stayed "Untitled - Harness Design Studio" after a file was opened
    (HF7-25)."""
    inner = area.widget()
    if inner is not None and inner.accessibleName().strip():
        return _plain(inner.accessibleName())
    window = area.window()
    parent = area.parentWidget()
    while parent is not None and parent is not window:
        if parent.accessibleName().strip():
            return _plain(parent.accessibleName())
        parent = parent.parentWidget()
    if isinstance(window, QDialog) and window.windowTitle():
        return _plain(window.windowTitle())
    return ""


def _follow_empty_choices(combo: QComboBox) -> None:
    """The empty choice of a combo box (no subsystem, no device) is read as "None", also after
    the choices were filled again. Only the rows that came in are looked at: a filter box of
    2,000 names is filled one row at a time (a scan of all rows per row cost 2 s per edit on
    20,000 wires)."""
    if combo.property("hds_empty_named"):
        return
    combo.setProperty("hds_empty_named", True)
    model = combo.model()
    role = Qt.ItemDataRole.AccessibleTextRole

    def name_rows(first: int, last: int) -> None:
        rows = [
            r
            for r in range(max(first, 0), min(last, combo.count() - 1) + 1)
            if not combo.itemText(r).strip() and not combo.itemData(r, role)
        ]
        if not rows:
            return
        # quietly: an editable combo box puts the text of its current item into its line edit
        # on any change of that item, which wiped a typed interface name
        quiet = model.blockSignals(True)
        try:
            for row in rows:
                combo.setItemData(row, S.EMPTY_CHOICE, role)
        finally:
            model.blockSignals(quiet)

    model.rowsInserted.connect(lambda _parent, first, last: name_rows(first, last))
    model.dataChanged.connect(lambda top, bottom, *_r: name_rows(top.row(), bottom.row()))
    model.modelReset.connect(lambda: name_rows(0, combo.count() - 1))
    name_rows(0, combo.count() - 1)


# ---- focus order (A11Y-12) -----------------------------------------------------------------------


def _stops(item: QLayoutItem | None) -> list[QWidget]:
    """The controls that take Tab inside one layout item, in their order on the screen."""
    if item is None:
        return []
    widget = item.widget()
    if widget is not None:
        # a read-only line that Tab stops on (`tab_readable`) is a stop too
        found = [widget] if isinstance(widget, QLabel) else controls(widget)
        return [w for w in found if w.focusPolicy() & Qt.FocusPolicy.TabFocus]
    layout = item.layout()
    if layout is None:
        return []
    out: list[QWidget] = []
    for i in range(layout.count()):
        out += _stops(layout.itemAt(i))
    return out


def tab_readable(label: QLabel) -> QLabel:
    """Let Tab stop on the read-only line `label` of a form, so that a screen reader or a
    magnifier reaches it as it reaches the fields round it; the arrows move in its text. The
    facts of a link in the Properties (Between, Harnesses needed, Status, Lines, Shield) were
    skipped by Tab: heard by nobody (A11Y3-02). A hidden (empty) line is no stop. Returns it."""
    label.setTextInteractionFlags(
        Qt.TextInteractionFlag.TextSelectableByMouse
        | Qt.TextInteractionFlag.TextSelectableByKeyboard
    )
    label.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
    return label


def refill_rows(table: QTableWidget, rows: int) -> None:
    """Make `table` ready to be filled again with `rows` rows: its old cells are cleared
    first, so that a screen reader reads the new cells and row count. Items only set over the
    old ones left Qt's accessibility cache with the cells and count of the fill before (the
    Types table read an interface type's values after Section changed to Harness kinds,
    A11Y3-03). The clear resets the model, so the current cell and the selected rows are put
    back where they still are."""
    picks = table.selectionModel()
    current = (table.currentRow(), table.currentColumn())
    chosen = [(i.row(), i.column()) for i in picks.selectedIndexes()]
    table.clearContents()
    table.setRowCount(rows)
    model = table.model()
    if 0 <= current[0] < rows:
        here = model.index(current[0], max(current[1], 0))
        picks.setCurrentIndex(here, QItemSelectionModel.SelectionFlag.NoUpdate)
    for row, column in chosen:
        if row < rows:
            picks.select(model.index(row, column), QItemSelectionModel.SelectionFlag.Select)


def follow_rows(form: QFormLayout) -> None:
    """Make Tab go through the rows of `form` from top to bottom. Rows made or inserted after
    the form was built (the model ticks, the own fields) went to the end of the chain, so Tab
    jumped from Notes back up to the models (A11Y-12)."""
    chain: list[QWidget] = []
    roles = (
        QFormLayout.ItemRole.LabelRole,
        QFormLayout.ItemRole.FieldRole,
        QFormLayout.ItemRole.SpanningRole,
    )
    for row in range(form.rowCount()):
        for role in roles:
            chain += _stops(form.itemAt(row, role))
    for a, b in zip(chain, chain[1:], strict=False):
        QWidget.setTabOrder(a, b)


# ---- announcements (A11Y-03) ---------------------------------------------------------------------


def announce(widget: QWidget, text: str) -> None:
    """Ask a screen reader to say `text` (politely: after what it is saying), for a result or
    a refusal that appears in a label or the status bar without the focus moving there."""
    if text.strip() and widget.isVisible():
        event = QAccessibleAnnouncementEvent(widget, text)
        event.setPoliteness(QAccessible.AnnouncementPoliteness.Polite)
        QAccessible.updateAccessibility(event)


#: SystemParametersInfo: is a screen reader running? (NVDA, JAWS and Narrator set the flag.)
SPI_GETSCREENREADER = 0x0046


def screen_reader_running() -> bool:
    """Whether Windows says that a screen reader runs (the flag that NVDA, JAWS and Narrator
    set). False on Linux, where nothing here needs it."""
    if sys.platform != "win32":
        return False
    import ctypes

    flag = ctypes.c_int(0)
    ok = ctypes.windll.user32.SystemParametersInfoW(SPI_GETSCREENREADER, 0, ctypes.byref(flag), 0)
    return bool(ok) and bool(flag.value)


TYPED_PAUSE_MS = 150  # the pause after the last key before a filter field says its count


class TypedCount(QObject):
    """What a filter field found ("3 found."), said once the person stops typing: about
    `TYPED_PAUSE_MS` after the last key, not after each key (R-A11Y-96). NVDA drops a
    notification that comes less than about 20 ms after another (P-W8 of the Windows audit), so
    after a quick burst of keys the count that holds, the last one, was the one not heard, and
    the first count heard was taken as the result. The visible note still follows each key.

    `later(text)` waits again from now; `cancel()` drops what waits (the field was emptied,
    nothing is found and the note says why, or Up, Down or Enter say a row instead); `flush()`
    says what waits at once. Find, Go to, Find command and the Pins windows use it."""

    def __init__(self, widget: QWidget, pause_ms: int = TYPED_PAUSE_MS) -> None:
        super().__init__(widget)
        self.widget = widget
        self.text = ""
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(pause_ms)
        self.timer.timeout.connect(self._say)

    def later(self, text: str) -> None:
        """Say `text` once no key came for the pause (an empty text: say nothing)."""
        if not text.strip():
            self.cancel()
            return
        self.text = text
        self.timer.start()  # a running wait starts again

    def cancel(self) -> None:
        """Drop the text that waits."""
        self.timer.stop()
        self.text = ""

    @property
    def pending(self) -> str:
        """The text that waits to be said ("" when none)."""
        return self.text if self.timer.isActive() else ""

    def flush(self) -> str:
        """Say the text that waits now. Returns it ("" when none waited)."""
        if not self.timer.isActive():
            return ""
        self.timer.stop()
        return self._say()

    def _say(self) -> str:
        text, self.text = self.text, ""
        announce(self.widget, text)
        return text


_hushed = 0  # > 0: the status bar shows its messages without saying them (`status_hushed`)


@contextmanager
def status_hushed() -> Iterator[None]:
    """Inside: a new status bar message is shown (and kept as its description) but not said
    aloud, because what the person looks at says it already: the line of the Export or Project
    report window, the error box of a failed Save, the pin face's own description (A11Y3-04,
    A11Y3-05). Each was said twice, three times at Save."""
    global _hushed
    _hushed += 1
    try:
        yield
    finally:
        _hushed -= 1


def status_said() -> bool:
    """Whether a status bar message is said aloud now (False inside `status_hushed`)."""
    return _hushed == 0


def plural(n: int, word: str) -> str:
    """ "1 splice", "2 splices": a count read aloud with its noun in the right number
    (A11Y2-07: "1 splices" made a listener doubt the count)."""
    return f"{n} {word}" if n == 1 else f"{n} {word}s"


def wrapped_tip(widget: QWidget, text: str) -> None:
    """Give `widget` the tooltip `text` as rich text, which Qt wraps at about 80 letters (a plain
    tooltip is one line: 880 px at 100 %, VIS8-13), and the same words plain as its description
    for a screen reader."""
    widget.setToolTip(S.RICH_TIP.format(text=html.escape(text)))
    widget.setAccessibleDescription(text)


def text_changed(widget: QWidget, description: bool = False) -> None:
    """Tell a screen reader that the text (the name; `description`: the description) of
    `widget` changed."""
    kind = QAccessible.Event.DescriptionChanged if description else QAccessible.Event.NameChanged
    QAccessible.updateAccessibility(QAccessibleEvent(widget, kind))


class _CurrentOnFocus(QObject):
    """Says the current row of a list when the list gets the focus (see `current_on_focus`)."""

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if (
            isinstance(watched, QAbstractItemView)
            and isinstance(event, QFocusEvent)
            and event.type() == QEvent.Type.FocusIn
            and event.reason() != Qt.FocusReason.MouseFocusReason  # the click sets the row
        ):
            QTimer.singleShot(0, watched, partial(_tell_current, watched))  # after the list
        return False


def _tell_current(view: QAbstractItemView) -> None:
    here = view.currentIndex()
    if view.hasFocus() and here.isValid():
        # what Qt does when the current cell changes while the list has the focus: it tells
        # the reader the cell (and shows it). The current row, the selection and the signals
        # of the program stay as they were: a handler of a changed row (the pins of another
        # device, a proposed folder) does not run again.
        view.currentChanged(here, QModelIndex())


_CURRENT_ON_FOCUS = _CurrentOnFocus()


def current_on_focus(widget: QWidget) -> None:
    """Make a screen reader read the current row when the keyboard focus comes to the list
    `widget` (any other widget: nothing). Qt tells it the current cell only when the current
    row changes while the list has the focus; on Tab into a tree with sections Orca read the
    first line of the list instead and never the row that Enter opens: a section line of Pins
    of a link ("expanded", eight times "collapsed", "not selected"; R206), the first group of
    Check ECSS rules ("Findings (0) expanded") and the first part of the User manual contents
    ("Part A: the Workbench collapsed") while another row was current (R-A11Y-112). Called by
    the style for every widget it polishes, so each list of every window follows it; a list
    that Orca read right already (a table, a flat list) is read once, as before."""
    if isinstance(widget, QAbstractItemView):
        widget.installEventFilter(_CURRENT_ON_FOCUS)  # Qt keeps one filter however often


def has_focus_in(widget: QWidget) -> bool:
    """Whether the keyboard focus is on `widget` or on a widget inside it."""
    focus = QApplication.focusWidget()
    return focus is not None and (focus is widget or widget.isAncestorOf(focus))


def say_description(
    widget: QWidget, text: str, *, spoken: str | None = None, quiet: bool = False
) -> None:
    """Make `text` the accessible description of `widget` and tell a screen reader that it
    changed. On Linux that is heard: Orca reads a changed description of the focused widget.
    On Windows it is not: Qt 6.12 raises no UI Automation event for a description change, so
    NVDA (and Narrator) said nothing while Tab walked the blocks of the System tab, the
    connectors of the Harness canvas, the pins of the pin face or the state of the Preview
    (A11YWIN-01, -02, -04; P-W1 of the Windows audit, a plain Qt program does the same). There
    a changed text is also announced while the focus is in `widget` (a UIA notification, which
    NVDA speaks); not on Linux, where Orca would say it twice.

    `spoken`: the part of `text` that is new, said instead of the whole text (the pin of the
    pin face, not again its side and connector: A11YWIN-10). `quiet`: no announcement, for a
    text set while the focus comes in, which the focus event reads already (the pin face and the
    Preview said their line twice: A11YWIN-07)."""
    changed = text != widget.accessibleDescription()
    widget.setAccessibleDescription(text)
    text_changed(widget, description=True)
    if changed and not quiet and sys.platform == "win32" and has_focus_in(widget):
        announce(widget, text if spoken is None else spoken)


def field_help(widget: QWidget, text: str) -> None:
    """Explain `widget` with `text`: its tooltip (seen on hover) and its accessible description
    (heard once, when the focus comes to it). The part of a long dialog intro that is about one
    field goes there (A11YWIN-03): NVDA reads the whole static text of a dialog again on some
    Tab moves inside it (P-W5), so an intro of 45 words was heard 5 times in 10 Tabs, and the
    intro keeps only its first sentence."""
    widget.setToolTip(text)
    widget.setAccessibleDescription(text)


# ---- Tab and tables (A11Y-01) --------------------------------------------------------------------

SHEET = "hds_sheet"  # the property of a table that keeps Tab between its cells


def mark_sheet(view: QTableView, hint: str = "") -> None:
    """Make `view` an editing sheet: Tab moves between its cells, Ctrl+Tab leaves it. `hint`
    (the keys, for a screen reader) becomes its accessible description when it has none."""
    view.setProperty(SHEET, True)
    if hint and not view.accessibleDescription():
        view.setAccessibleDescription(hint)
    keyboard_tables(view)


class _LeaveSheet(QObject):
    """A Ctrl+Tab or Ctrl+Shift+Tab key press that reached a sheet moves the focus out of it. The
    shortcuts of `keyboard_tables` take the keys first; this is the way when a shortcut of the
    platform or of the window takes them instead."""

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if event.type() != QEvent.Type.KeyPress:
            return False
        if not isinstance(event, QKeyEvent) or not isinstance(watched, QTableView):
            return False
        mods = event.modifiers() & ~Qt.KeyboardModifier.ShiftModifier
        if mods != Qt.KeyboardModifier.ControlModifier or event.key() not in (
            Qt.Key.Key_Tab,
            Qt.Key.Key_Backtab,
        ):
            return False
        event.accept()
        forward = event.key() == Qt.Key.Key_Tab and not (
            event.modifiers() & Qt.KeyboardModifier.ShiftModifier
        )
        leave_table(watched, forward)
        return True


def _leave_by(shortcut: QShortcut, forward: bool) -> None:
    view = shortcut.parent()
    if isinstance(view, QTableView):
        leave_table(view, forward)


_LEAVE = _LeaveSheet()


def leave_table(view: QTableView, forward: bool = True) -> None:
    """Move the focus to the next (or the previous) widget after `view` in the focus chain of its
    window, not to its next cell. The chain is walked here, not by `focusNextPrevChild`, so the
    step is the same on every platform and also from the editor of a cell."""
    widget: QWidget = view
    for _ in range(10_000):  # a chain is a ring: it comes back to the view
        step = widget.nextInFocusChain() if forward else widget.previousInFocusChain()
        if step is None or step is view:
            return
        widget = step
        if (
            not view.isAncestorOf(widget)
            and widget.window() is view.window()
            and widget.isVisible()
            and widget.isEnabled()
            and widget.focusPolicy() & Qt.FocusPolicy.TabFocus
            and widget.focusProxy() is None
        ):
            reason = Qt.FocusReason.TabFocusReason if forward else Qt.FocusReason.BacktabFocusReason
            widget.setFocus(reason)
            return


def keyboard_tables(widget: QWidget) -> None:
    """Tab leaves a table in a form; a sheet (`mark_sheet`) keeps Tab and leaves on Ctrl+Tab.
    Called for every widget the style polishes, so each table of every window follows it."""
    if not isinstance(widget, QTableView):
        return
    sheet = bool(widget.property(SHEET))
    widget.setTabKeyNavigation(sheet)
    if sheet and not widget.property("hds_sheet_keys"):
        widget.setProperty("hds_sheet_keys", True)
        widget.installEventFilter(_LEAVE)
        for keys, forward in (("Ctrl+Tab", True), ("Ctrl+Shift+Tab", False)):
            # a shortcut of the sheet and its cell editors, before the Ctrl+Tab of QTabWidget
            shortcut = QShortcut(QKeySequence(keys), widget)
            shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            shortcut.activated.connect(partial(_leave_by, shortcut, forward))


# ---- Ctrl+Space on a button of the System tab (HF9-11, D6) ---------------------------------------

#: The object name of the System tab editor (`hds.gui.block_editor.BlockEditor`).
SYSTEM_EDITOR = "block_editor"
_PLAIN_SPACE = "hds_plain_space"  # the property of a button that has the filter below


class _PlainSpace(QObject):
    """Ctrl+Space keeps the walked block or link in the selection of the System canvas (HF7-11).
    One Tab too many put the focus on a button of the Properties, and Qt presses a button on
    Space with any modifier: the trained Ctrl+Space turned a link round (*Swap ends*) or tied it
    to the open harness, with no word (HF9-11). On the System tab a button takes Space alone;
    Ctrl+Space presses nothing there, and the status bar says why."""

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if event.type() != QEvent.Type.KeyPress or not isinstance(event, QKeyEvent):
            return False
        if event.key() != Qt.Key.Key_Space or not isinstance(watched, QAbstractButton):
            return False
        if not event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            return False
        editor = system_editor(watched)
        if editor is None:
            return False
        event.accept()
        say = getattr(editor, "show_message", None)
        if callable(say):
            say(S.KEEP_ONLY_ON_CANVAS.format(button=_plain(watched.text()) or watched.toolTip()))
        return True


_SPACE = _PlainSpace()


def system_editor(widget: QWidget) -> QWidget | None:
    """The System tab editor that holds `widget`, or None."""
    parent = widget.parentWidget()
    while parent is not None:
        if parent.objectName() == SYSTEM_EDITOR:
            return parent
        parent = parent.parentWidget()
    return None


def plain_space(widget: QWidget) -> None:
    """Called for every widget the style polishes: a button of the System tab is not pressed by
    Ctrl+Space (HF9-11). Where the button is is looked up at the key press: a button polished
    before it was put into the System tab follows it too."""
    if isinstance(widget, QAbstractButton) and not widget.property(_PLAIN_SPACE):
        widget.setProperty(_PLAIN_SPACE, True)
        widget.installEventFilter(_SPACE)


# ---- input boxes (HF7-25) ------------------------------------------------------------------------


class _InputBoxNames(QObject):
    """Names the controls of a `QInputDialog` each time it shows: its field gets the text of its
    label (the revision box of Changed since…, a name asked for), its buttons their text. The
    static `QInputDialog.getItem` and `getText` give no way to name them."""

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if isinstance(watched, QInputDialog) and event.type() == QEvent.Type.Show:
            name_input_box(watched)
            fit_input_box(watched)
        return False


INPUT_FIELD_CHARS = 40  # the least width of the field of an input box, in average characters


def fit_input_box(box: QInputDialog) -> None:
    """The field of the input box `box` at least `INPUT_FIELD_CHARS` characters wide: the
    subsystem picker of Export subsystem picture was 200 px wide, so the window manager cut
    its title (VIS10-17). The box lays itself out to its fields, so the field sets the width."""
    fields = (QComboBox, QLineEdit, QAbstractSpinBox)
    for field in box.findChildren(QWidget):
        if isinstance(field, fields) and not isinstance(field.parentWidget(), QComboBox):
            least = field.fontMetrics().averageCharWidth() * INPUT_FIELD_CHARS
            field.setMinimumWidth(max(field.minimumWidth(), least))


_INPUT_BOX = _InputBoxNames()


def name_input_box(box: QInputDialog) -> None:
    """The field of the input box `box` is named by its label, the rest as `name_controls`."""
    text = _plain(box.labelText())
    if text:
        fields = (QComboBox, QLineEdit, QAbstractSpinBox, QAbstractItemView)
        for field in box.findChildren(QWidget):
            if isinstance(field, fields) and field.accessibleName() != text:
                field.setAccessibleName(text)  # the box is used again with another label
    name_controls(box)


_HINTS = "hds_placeholder_hint"  # the property of a line edit whose description follows its text
_HINT_SET = "hds_placeholder_hint_set"  # the description that `_follow_placeholder` gave it


class _PlaceholderHints(QObject):
    """Follows the text of a line edit when it shows, when it is drawn and when it gets the
    focus: its placeholder may have been set after its text, and a text set with its signals
    blocked (the Inspector filling its fields) sends no signal. Drawn: a filled field is
    described right after its text is set, so that the change no longer comes with the focus,
    which made a screen reader read each filled field twice (A11Y3-15); the focus stays a last
    chance for a field that was not drawn since."""

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if isinstance(watched, QLineEdit) and event.type() in (
            QEvent.Type.Show,
            QEvent.Type.Paint,
            QEvent.Type.FocusIn,
        ):
            _follow_placeholder(watched)
        return False


_PLACEHOLDER_HINTS = _PlaceholderHints()


def placeholder_hints(widget: QWidget) -> None:
    """Called for every widget the style polishes: a line edit is only described by its
    placeholder while it is empty (A11Y2-02)."""
    if isinstance(widget, QLineEdit) and not widget.property(_HINTS):
        widget.setProperty(_HINTS, True)
        widget.textChanged.connect(partial(_follow_placeholder, widget))
        widget.installEventFilter(_PLACEHOLDER_HINTS)
        _follow_placeholder(widget)


def _follow_placeholder(edit: QLineEdit, *_: object) -> None:
    """Qt describes a line edit by its placeholder when it has no description and no tooltip,
    whatever it holds; while it has text, it is described by its own name instead, which a
    screen reader leaves out as said already (Orca reads a description of one space as
    "space"). A description that another part gave it is left alone, and so is a tooltip; once
    that part takes it off again (an empty description: a refused value of the Inspector was
    corrected), the field is followed again (R158: before, it was read "not given" for good)."""
    own = edit.accessibleDescription()
    if own and own != str(edit.property(_HINT_SET) or ""):
        return  # a description of its own
    filled = edit.text() and edit.placeholderText() and not edit.toolTip()
    want = edit.accessibleName() if filled else ""
    if own != want:
        edit.setAccessibleDescription(want)
        edit.setProperty(_HINT_SET, want)


def input_box_names(widget: QWidget) -> None:
    """Called for every widget the style polishes: an input box names its controls when it
    shows."""
    if isinstance(widget, QInputDialog):
        widget.installEventFilter(_INPUT_BOX)


def first_stop(root: QWidget) -> QWidget | None:
    """The first control inside `root` that Tab stops at (shown, enabled), in the Tab order;
    None when it has none."""
    w = root.nextInFocusChain()
    for _ in range(2000):
        if w is None or w is root:
            return None
        if (
            root.isAncestorOf(w)
            and w.isVisible()
            and w.isEnabled()
            and w.focusPolicy() & Qt.FocusPolicy.TabFocus
        ):
            return w
        w = w.nextInFocusChain()
    return None


def unnamed(root: QWidget) -> list[QWidget]:
    """The controls of `root` that have no accessible name."""
    return [w for w in controls(root) if not w.accessibleName().strip()]
