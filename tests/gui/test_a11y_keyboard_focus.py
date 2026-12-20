# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Keyboard-only use and visible focus (accessibility audit R112, fix batches A1 and A2).

- A11Y-01 (R-A11Y-01): Tab leaves a table of a form (the Inspector, a dialog) in one press; an
  editing sheet (the Wires tab, the Pin matrix, the Pin table window) keeps Tab between its cells
  and Ctrl+Tab leaves it (decision D1).
- A11Y-02 (R-A11Y-02): the Harness canvas, the overview, the main tab bar and a table show a
  focus mark of at least 3:1 against what was there before, in the light and the dark theme.
- A11Y-10 (R-A11Y-10): every focusable node of the accessibility tree has a name (the line edit
  of an editable combo box, the text of a text window).
- A11Y-17 (R-A11Y-17): the tooltip roles of the palette are a readable pair.
- A11Y-20 (R-A11Y-20): an empty note label is hidden, so a screen reader meets no empty text.

The harness is invented: two connectors of three pins."""

from __future__ import annotations

import shutil
import warnings
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from conftest import make_active  # the conftest of tests/gui (its folder is on sys.path)
from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QAccessible, QAccessibleInterface, QImage, QPalette
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QComboBox, QTabBar, QTableView, QWidget

from hds.example_copy import EXAMPLES
from hds.gui import a11y
from hds.gui import strings as S
from hds.gui.commands import conn_id
from hds.gui.dialogs import TextDialog, note_label
from hds.gui.main_window import MainWindow
from hds.gui.theme import apply_theme
from hds.gui.theme.tokens import contrast

CTRL = Qt.KeyboardModifier.ControlModifier


def _build(window: MainWindow) -> None:
    def edit(doc: Any) -> None:
        doc.add_connector("J1", "1-3")
        doc.add_connector("J2", "1-3")
        doc.add_wire(("J1", "1"), ("J2", "1"))

    window.store.apply("set-up", edit)
    QApplication.processEvents()


@pytest.fixture
def win(window: MainWindow, qtbot: Any) -> MainWindow:
    _build(window)
    window.tabs.setCurrentWidget(window.harness_page)
    window.store.select([conn_id("J1")])
    QApplication.processEvents()
    make_active(qtbot, window)
    return window


def _inside(widget: QWidget | None, view: QWidget) -> bool:
    return widget is not None and (widget is view or view.isAncestorOf(widget))


def _focus(
    qtbot: Any, widget: QWidget, reason: Qt.FocusReason = Qt.FocusReason.TabFocusReason
) -> None:
    """Give `widget` the focus of the active window, as a Tab press does.

    On Windows the parallel test processes take the foreground from one another. A window that
    is not active only notes the focus (`setFocus`): the widget has no `hasFocus()`, draws no
    focus mark and a Tab press from it moves the focus nowhere. So make the window active right
    before, and let the caller turn no event loop (`processEvents`, `qtbot.wait`) until it has
    checked what it needs: only an event loop turn can bring the activation of another process
    in (as `_press` of test_harness_keys_gui.py, PR 730)."""
    make_active(qtbot, widget)
    widget.setFocus(reason)
    assert widget.hasFocus(), f"{widget!r} has no focus; focus is on {QApplication.focusWidget()!r}"


# ---- A11Y-01: Tab and tables ---------------------------------------------------------------------


def test_tab_leaves_the_pins_table_of_the_inspector_in_one_press(
    win: MainWindow, qtbot: Any
) -> None:
    table = win.inspector.findChild(QTableView, "inspector_pin_cells")
    assert table is not None
    table.setCurrentIndex(table.model().index(0, 1))
    QApplication.processEvents()
    _focus(qtbot, table)  # no event loop turn from here on: see `_focus`
    QTest.keyClick(table, Qt.Key.Key_Tab)
    gone_to = QApplication.focusWidget()
    assert gone_to is not None and not _inside(gone_to, table), "Tab stayed in the Pins table"
    QTest.keyClick(gone_to, Qt.Key.Key_Backtab)
    assert _inside(QApplication.focusWidget(), table), "Shift+Tab did not come back"
    # the arrows still move between the cells
    QTest.keyClick(table, Qt.Key.Key_Down)
    assert table.currentIndex().row() == 1


def test_every_table_of_a_form_lets_tab_go(win: MainWindow) -> None:
    tables = [t for t in win.findChildren(QTableView) if not t.property(a11y.SHEET)]
    assert tables
    for t in tables:
        t.ensurePolished()
        assert not t.tabKeyNavigation(), t.objectName() or t.accessibleName()


def test_the_wires_sheet_keeps_tab_and_ctrl_tab_leaves(win: MainWindow, qtbot: Any) -> None:
    win.tabs.setCurrentWidget(win.wires)
    QApplication.processEvents()
    view = win.wires.view
    assert view.property(a11y.SHEET) and view.tabKeyNavigation()
    assert view.accessibleDescription() == S.SHEET_KEYS
    view.setCurrentIndex(view.model().index(0, 0))
    QApplication.processEvents()
    tab = win.tabs.currentWidget()
    _focus(qtbot, view)  # no event loop turn until the checks: see `_focus`
    QTest.keyClick(view, Qt.Key.Key_Tab)
    assert view.hasFocus() and view.currentIndex().column() == 1  # the next cell
    QTest.keyClick(view, Qt.Key.Key_Tab, CTRL)
    where = (
        f"focus {QApplication.focusWidget()!r}, cell column {view.currentIndex().column()}, "
        f"active {QApplication.activeWindow() is win}/{view.isActiveWindow()}"
    )
    assert QApplication.focusWidget() is not None, f"Ctrl+Tab lost the focus: {where}"
    assert not _inside(QApplication.focusWidget(), view), f"Ctrl+Tab did not leave: {where}"
    assert win.tabs.currentWidget() is tab, "Ctrl+Tab switched the tab instead"
    # and back in, then out the other way
    QApplication.processEvents()
    _focus(qtbot, view)
    QTest.keyClick(view, Qt.Key.Key_Backtab, CTRL | Qt.KeyboardModifier.ShiftModifier)
    assert QApplication.focusWidget() is not None, "Ctrl+Shift+Tab lost the focus"
    assert not _inside(QApplication.focusWidget(), view), "Ctrl+Shift+Tab did not leave"
    QApplication.processEvents()
    assert win.tabs.currentWidget() is tab


def test_the_pin_matrix_and_the_pin_table_window_are_sheets(win: MainWindow) -> None:
    assert win.pin_matrix.view.property(a11y.SHEET)
    dialog = win.show_pin_table("J1")
    assert dialog is not None
    QApplication.processEvents()
    assert dialog.panel.table.property(a11y.SHEET) and dialog.panel.table.tabKeyNavigation()
    dialog.close()


# ---- HF8-32: Tab in a cell editor of a form table ------------------------------------------------
def test_tab_in_a_pin_cell_editor_of_the_inspector_sets_and_opens_no_other_editor(
    win: MainWindow, qtbot: Any
) -> None:
    """In a table of a form Tab is no key between cells (A11Y-01): Tab in the cell editor sets
    the value and closes the editor on its cell, as Enter does and as Tab in the pin editor of
    the canvas does (R109); the next Tab leaves the table. The editor has a name."""
    table = win.inspector.findChild(QTableView, "inspector_pin_cells")
    assert table is not None
    index = table.model().index(0, 1)  # Pin label of pin 1
    table.setCurrentIndex(index)
    QApplication.processEvents()
    _focus(qtbot, table)
    QTest.keyClick(table, Qt.Key.Key_F2)
    editor = table.indexWidget(index)
    assert editor is not None and editor.accessibleName() == "Pin label of Pin 1"
    editor.setText("NEW_EX")  # type: ignore[attr-defined]
    QTest.keyClick(editor, Qt.Key.Key_Tab)
    QApplication.processEvents()
    assert table.state() != QTableView.State.EditingState, "Tab opened another cell editor"
    assert table.indexWidget(table.model().index(0, 2)) is None
    assert table.currentIndex().row() == 0 and table.currentIndex().column() == 1
    assert win.focusWidget() is table
    assert table.model().index(0, 1).data() == "NEW_EX"


# ---- A11Y-02: a visible focus mark ---------------------------------------------------------------


def _shot(widget: QWidget) -> QImage:
    """`widget` with a margin of 4 pixels, drawn now: `grab` paints at once and turns no event
    loop, so the window stays active between `_focus` and the picture."""
    parent = widget.parentWidget() or widget
    return parent.grab(widget.geometry().adjusted(-4, -4, 4, 4)).toImage()


def _strong_changes(before: QImage, after: QImage) -> int:
    """The pixels that changed by at least 3:1 (WCAG 1.4.11 for a focus mark)."""
    n = 0
    for y in range(0, before.height()):
        for x in range(0, before.width()):
            a, b = before.pixelColor(x, y), after.pixelColor(x, y)
            if a != b and contrast(a.name(), b.name()) >= 3.0:
                n += 1
    return n


def _focus_mark(qtbot: Any, widget: QWidget, away: QWidget) -> int:
    """The pixels of `widget` that change by 3:1 when the focus comes to it by Tab."""
    QApplication.processEvents()  # what is pending, before the window is made active
    _focus(qtbot, away)
    before = _shot(widget)
    widget.setFocus(Qt.FocusReason.TabFocusReason)
    after = _shot(widget)
    assert widget.hasFocus(), f"no focus; focus is on {QApplication.focusWidget()!r}"
    return _strong_changes(before, after)


@pytest.fixture(params=["light", "dark"])
def themed(request: Any, win: MainWindow) -> Iterator[MainWindow]:
    app = QApplication.instance()
    assert isinstance(app, QApplication)
    apply_theme(app, request.param)
    QApplication.processEvents()
    yield win
    apply_theme(app, "light")


def test_the_canvas_tab_bar_overview_and_table_show_their_focus(
    themed: MainWindow, qtbot: Any
) -> None:
    win = themed
    bar = win.tabs.findChild(QTabBar)
    table = win.inspector.findChild(QTableView, "inspector_pin_cells")
    assert bar is not None and table is not None
    table.setCurrentIndex(table.model().index(0, 1))
    away = win.inspector.findChild(QComboBox) or bar
    for widget in (win.canvas, bar, table):
        # a ring all round (at least the length of two sides), not a stray pixel
        need = widget.width() + widget.height() if widget is not bar else 2 * 40
        assert _focus_mark(qtbot, widget, away) >= need, type(widget).__name__
    win.show_overview(True)
    QApplication.processEvents()
    ov = win.overview
    assert _focus_mark(qtbot, ov, bar) >= ov.width() + ov.height()
    win.show_overview(False)


def test_a_focused_selected_tab_differs_from_a_selected_tab(win: MainWindow, qtbot: Any) -> None:
    bar = win.tabs.findChild(QTabBar)
    assert bar is not None
    rect: QRect = bar.tabRect(bar.currentIndex())
    QApplication.processEvents()
    _focus(qtbot, win.canvas)  # no event loop turn until both pictures are taken
    before = bar.grab(rect).toImage()
    bar.setFocus(Qt.FocusReason.TabFocusReason)
    assert bar.hasFocus()
    after = bar.grab(rect).toImage()
    assert _strong_changes(before, after) >= rect.height()  # more than the old underline


def _another_program_takes_the_foreground() -> None:
    with warnings.catch_warnings():  # deprecated for programs; here it stands in another program
        warnings.simplefilter("ignore", DeprecationWarning)
        QApplication.setActiveWindow(None)
    assert QApplication.activeWindow() is None


def test_the_focus_mark_is_measured_also_after_another_program_took_the_foreground(
    win: MainWindow, qtbot: Any
) -> None:
    """On Windows CI a parallel test process took the foreground: the window was not active, the
    focus only noted, no focus mark drawn, and the check failed at random (2026-12-20, twice on
    master). `_focus_mark` makes the window active first and measures with no event loop turn."""
    bar = win.tabs.findChild(QTabBar)
    assert bar is not None
    _another_program_takes_the_foreground()
    assert _focus_mark(qtbot, win.canvas, bar) >= win.canvas.width() + win.canvas.height()
    _another_program_takes_the_foreground()
    table = win.inspector.findChild(QTableView, "inspector_pin_cells")
    assert table is not None
    _focus(qtbot, table)
    QTest.keyClick(table, Qt.Key.Key_Tab)
    assert QApplication.focusWidget() is not None
    assert not _inside(QApplication.focusWidget(), table)


# ---- A11Y-17: the tooltip pair -----------------------------------------------------------------


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_the_tooltip_roles_of_the_palette_are_readable(theme: str, qtbot: Any) -> None:
    app = QApplication.instance()
    assert isinstance(app, QApplication)
    apply_theme(app, theme)
    try:
        pal = app.palette()
        text = pal.color(QPalette.ColorRole.ToolTipText).name()
        base = pal.color(QPalette.ColorRole.ToolTipBase).name()
        assert contrast(text, base) >= 4.5
    finally:
        apply_theme(app, "light")


# ---- A11Y-10: names in the accessibility tree --------------------------------------------------


def _unnamed_focusable(root: QWidget) -> list[str]:
    """The focusable, visible nodes of the accessibility tree below `root` that have no name."""
    out: list[str] = []
    seen: set[int] = set()

    def walk(node: QAccessibleInterface | None, depth: int) -> None:
        if node is None or not node.isValid() or depth > 40:
            return
        obj = node.object()
        key = id(obj) if obj is not None else id(node)
        if key in seen:
            return
        seen.add(key)
        state = node.state()
        name = node.text(QAccessible.Text.Name).strip()
        if state.focusable and not state.invisible and not name:
            out.append(f"{node.role().name} {type(obj).__name__} {obj and obj.objectName()!r}")
        for i in range(node.childCount()):
            walk(node.child(i), depth + 1)

    walk(QAccessible.queryAccessibleInterface(root), 0)
    return out


def test_every_focusable_node_of_the_window_has_a_name(win: MainWindow) -> None:
    assert not _unnamed_focusable(win), _unnamed_focusable(win)


def test_every_focusable_node_of_every_dialog_has_a_name(window: MainWindow) -> None:
    from test_accessibility import _dialogs, _fill

    _fill(window)
    found = {name: _unnamed_focusable(d) for name, d in _dialogs(window).items()}
    assert not {k: v for k, v in found.items() if v}


def test_every_focusable_node_of_the_system_tab_has_a_name(
    window: MainWindow, tmp_path: Path
) -> None:
    root = tmp_path / "flatsat"  # the flatsat example: EXAMPLE data
    shutil.copytree(EXAMPLES / "flatsat", root)
    assert window.open_project(root)
    editor = window.system.editor
    assert editor is not None
    window.tabs.setCurrentWidget(window.system)
    editor.canvas.select(["block:OBC"])
    QApplication.processEvents()
    assert not _unnamed_focusable(window), _unnamed_focusable(window)


def test_an_editable_combo_box_names_its_line_edit(qtbot: Any) -> None:
    host = QWidget()
    qtbot.addWidget(host)
    combo = QComboBox(host)
    combo.setEditable(True)
    combo.setAccessibleName("Library device")
    a11y.name_controls(host)
    assert combo.lineEdit() is not None
    assert combo.lineEdit().accessibleName() == "Library device"


def test_the_text_of_a_text_window_has_the_window_title(win: MainWindow) -> None:
    about = win.show_about()
    QApplication.processEvents()
    assert isinstance(about, TextDialog)
    assert not _unnamed_focusable(about), _unnamed_focusable(about)
    about.close()


# ---- A11Y-20: empty notes ----------------------------------------------------------------------


def test_an_empty_note_is_hidden_until_it_has_text(qtbot: Any) -> None:
    host = QWidget()
    qtbot.addWidget(host)
    note = note_label()
    note.setParent(host)
    host.show()
    QApplication.processEvents()
    assert not note.isVisible()
    note.setText("wrote 7 files")
    assert note.isVisible()
    note.setText("")
    assert not note.isVisible()
    note.setText("again")
    assert note.isVisible()
    note.setVisible(False)  # the caller's choice is kept
    note.setText("more")
    assert not note.isVisible()
