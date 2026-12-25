# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The keyboard of the Harness tab (roadmap R109, R-HKEY-01 to R-HKEY-08): the arrow keys move the
selected connectors, splices and joints (a run of presses is one undo step), Tab and Shift+Tab walk
the blocks in the order of Arrange and move on from the canvas after the last one, Enter goes to the
first field of the Inspector and Esc there comes back. The keys act only while the canvas has the
focus, and none of them takes a key that the Workbench already uses. The harness is invented (the
one of test_arrange_gui: five connectors and three solder joints)."""

from __future__ import annotations

import types
import warnings
from collections.abc import Iterator
from typing import Any

import pytest
from conftest import make_active  # the conftest of tests/gui (its folder is on sys.path)
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QAccessible, QKeySequence
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLineEdit
from test_arrange_gui import FAR, JOINTS, NEAR, build

from hds.gui import a11y
from hds.gui import strings as S
from hds.gui.command_search import commands
from hds.gui.harness_arrange import walk_order
from hds.gui.harness_canvas import NUDGE_BIG, NUDGE_PAUSE, NUDGE_STEP, nudge_where
from hds.gui.main_window import MainWindow
from hds.meta import Point

NO = Qt.KeyboardModifier.NoModifier
SHIFT = Qt.KeyboardModifier.ShiftModifier


_BOT: list[Any] = []  # the qtbot of the running test, for `_press`


@pytest.fixture
def win(window: MainWindow, qtbot: Any) -> Iterator[MainWindow]:
    """The main window with the invented harness, arranged (saved places), the canvas focused."""
    window.store.apply("Build", build)
    window.store.undo_stack.clear()
    QApplication.processEvents()
    assert window.canvas.arrange()
    window.store.undo_stack.clear()
    window.tabs.setCurrentWidget(window.harness_page)
    _focus(window, qtbot)
    _BOT[:] = [qtbot]
    yield window
    _BOT.clear()


def _focus(window: MainWindow, qtbot: Any) -> None:
    make_active(qtbot, window)
    window.canvas.setFocus()
    QApplication.processEvents()


def _press(window: MainWindow, key: Qt.Key, mods: Qt.KeyboardModifier = NO) -> None:
    """A key press of the user: on the active window, with no events run after it (R119).

    The parallel test processes take the foreground of Windows from one another. While another
    one has it, Qt has no active window: Tab, Shift+Tab and Ctrl+Z, which are shortcuts, then do
    nothing, and the canvas loses the focus, which ends a run of arrow keys as a switch to another
    program does. So the window is made the active one right before each press (no events in
    between), and no events run between the presses of a run: the keys act at once, and a test
    that needs the event loop (a pause that ends a run) waits for it itself."""
    make_active(_BOT[0], window)
    target = QApplication.focusWidget() or window.canvas
    QTest.keyClick(target, key, mods)


def _msg(window: MainWindow) -> str:
    return window.statusBar().currentMessage()


def _pos(window: MainWindow, cid: str) -> QPointF:
    return window.canvas.block(cid).pos()


def _saved(window: MainWindow, cid: str) -> QPointF:
    p = window.store.doc.meta.layout[cid]
    return QPointF(p.x, p.y)


def _order(window: MainWindow) -> list[str]:
    """The expected walk: the near column, the joints, the far column, each top to bottom."""
    pos = {cid: _pos(window, cid) for cid in window.canvas.blocks}
    return [
        cid
        for column in (NEAR, JOINTS, FAR)
        for cid in sorted(column, key=lambda c: (pos[c].y(), pos[c].x()))
    ]


# ---- R-HKEY-01: arrows move the selected blocks, Shift by five steps ----------------------------
def test_arrow_keys_move_the_selected_block_by_steps(win: MainWindow) -> None:
    start = _pos(win, "EX_PWR")
    win.store.select(["conn:EX_PWR"])
    _press(win, Qt.Key.Key_Right)
    _press(win, Qt.Key.Key_Right)
    _press(win, Qt.Key.Key_Down, SHIFT)
    assert _pos(win, "EX_PWR") - start == QPointF(2 * NUDGE_STEP, NUDGE_BIG * NUDGE_STEP)
    assert _msg(win) == S.HKEY_NUDGED.format(
        what="EX_PWR", where="2 right, 5 down", step=int(NUDGE_STEP)
    )
    _press(win, Qt.Key.Key_Left)
    _press(win, Qt.Key.Key_Left)
    _press(win, Qt.Key.Key_Up, SHIFT)
    assert _pos(win, "EX_PWR") == start
    assert "back where it was" in _msg(win)


def test_arrows_move_every_selected_block_and_the_wires_follow(win: MainWindow) -> None:
    starts = {cid: _pos(win, cid) for cid in ("EX_PWR", "SJ1")}
    wire = next(k for k, ends in win.canvas._ends.items() if {e[0] for e in ends if e} >= {"SJ1"})
    path = win.canvas._items[wire].path().boundingRect()
    win.store.select(["conn:EX_PWR", "conn:SJ1"])
    _press(win, Qt.Key.Key_Up)
    for cid, start in starts.items():
        assert _pos(win, cid) - start == QPointF(0, -NUDGE_STEP)
    assert win.canvas._items[wire].path().boundingRect() != path
    assert S.HKEY_NUDGE_MANY.format(n=2) in _msg(win)


def test_arrows_with_no_block_selected_move_nothing(win: MainWindow) -> None:
    starts = {cid: _pos(win, cid) for cid in win.canvas.blocks}
    for selection in ([], ["wire:W1:1"]):
        win.store.select(selection)
        _press(win, Qt.Key.Key_Right)
        assert {cid: _pos(win, cid) for cid in win.canvas.blocks} == starts
    win.canvas.end_nudge()
    assert win.store.undo_stack.count() == 0


def test_nudge_words() -> None:
    assert nudge_where(3, -1) == "3 right, 1 up"
    assert nudge_where(-2, 0) == "2 left"
    assert nudge_where(0, 0) == S.BLK_NUDGE_BACK


# ---- R-HKEY-02: a run of presses is one undo step ------------------------------------------------
def test_a_run_of_presses_is_one_undo_step(win: MainWindow, qtbot: Any) -> None:
    start = _pos(win, "EX_CAP")
    win.store.select(["conn:EX_CAP"])
    for _ in range(3):
        _press(win, Qt.Key.Key_Right)
    assert win.store.undo_stack.count() == 0  # the blocks moved; the step comes at the end
    # a pause ends the run: one step, saved in the sidecar layout
    qtbot.waitUntil(lambda: win.store.undo_stack.count() == 1, timeout=NUDGE_PAUSE + 2000)
    assert _saved(win, "EX_CAP") == start + QPointF(3 * NUDGE_STEP, 0)
    assert win.store.undo_stack.undoText() == S.UNDO_MOVE.format(names="EX_CAP")
    _press(win, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)  # one Ctrl+Z: the whole run
    assert _pos(win, "EX_CAP") == start
    assert _saved(win, "EX_CAP") == start


def test_another_key_a_click_or_the_focus_away_ends_the_run(win: MainWindow, qtbot: Any) -> None:
    win.store.select(["conn:EX_CAP"])
    _press(win, Qt.Key.Key_Right)
    _press(win, Qt.Key.Key_A)  # another key
    assert win.store.undo_stack.count() == 1
    _press(win, Qt.Key.Key_Right)
    corner = win.canvas.viewport().rect().topLeft()
    QTest.mouseClick(win.canvas.viewport(), Qt.MouseButton.LeftButton, NO, corner)
    assert win.store.undo_stack.count() == 2  # a click
    win.store.select(["conn:EX_CAP"])
    _focus(win, qtbot)
    _press(win, Qt.Key.Key_Right)
    win.filter_box.setFocus()  # the focus away
    QApplication.processEvents()
    assert win.store.undo_stack.count() == 3


def test_a_change_a_save_or_a_question_of_the_saved_state_takes_the_run_first(
    win: MainWindow, tmp_path: Any
) -> None:
    win.store.select(["conn:EX_CAP"])
    start = _pos(win, "EX_CAP")
    _press(win, Qt.Key.Key_Down)
    win.store.apply("Signal", lambda d: d.set_signal("EX_CAP", "1", "SIG_EXAMPLE"))
    assert [win.store.undo_stack.text(i) for i in range(2)] == ["Move EX_CAP", "Signal"]
    _press(win, Qt.Key.Key_Down)
    assert not win.store.is_saved  # asked before Close: the move counts
    assert win.store.undo_stack.count() == 3
    _press(win, Qt.Key.Key_Down)
    saved = win.store.save(tmp_path / "keys.yml")
    assert "EX_CAP" in saved.with_suffix(".meta.yaml").read_text(encoding="utf-8")
    assert _saved(win, "EX_CAP") == start + QPointF(0, 3 * NUDGE_STEP)
    assert win.store.is_saved
    win.store.select(["conn:EX_CAP"])
    _press(win, Qt.Key.Key_Down)
    win.undo()  # Edit > Undo with the mouse: the run first, then its undo
    assert _pos(win, "EX_CAP") == start + QPointF(0, 3 * NUDGE_STEP)
    assert win.store.is_saved


# ---- R-HKEY-03: Tab walks near, joints, far ------------------------------------------------------
def test_tab_walks_the_blocks_in_the_order_of_arrange(win: MainWindow) -> None:
    expected = _order(win)
    assert expected[: len(NEAR)] == NEAR  # Arrange stacks the near column in its order
    seen = []
    for _ in expected:
        _press(win, Qt.Key.Key_Tab)
        seen.append(win.store.selection[0].removeprefix("conn:"))
    assert seen == expected
    assert _msg(win) == S.HKEY_WALKED.format(
        name=expected[-1], at=len(expected), of=len(expected), side=S.HKEY_SIDES["far"]
    )
    for cid in reversed(expected[:-1]):
        _press(win, Qt.Key.Key_Tab, SHIFT)
        assert win.store.selection == [f"conn:{cid}"]
    assert win.canvas.hasFocus()


def test_a_key_after_another_program_took_the_foreground_still_walks(win: MainWindow) -> None:
    """R119 (R-BLD-51): on Windows the parallel test processes take the foreground from one
    another; a shortcut finds no active window then. `_press` makes the window active first."""
    order = _order(win)
    _press(win, Qt.Key.Key_Tab)
    with warnings.catch_warnings():  # deprecated for programs; here it stands in another program
        warnings.simplefilter("ignore", DeprecationWarning)
        QApplication.setActiveWindow(None)
    assert QApplication.activeWindow() is None
    _press(win, Qt.Key.Key_Tab)
    assert win.store.selection == [f"conn:{order[1]}"]


def test_the_walk_follows_a_block_moved_by_hand_in_its_column(win: MainWindow) -> None:
    top = min(_pos(win, c).y() for c in NEAR)
    win.store.apply("Move", lambda d: d.meta.layout.update({"EX_SEP": Point(0, top - 500)}))
    _press(win, Qt.Key.Key_Tab)
    assert win.store.selection == ["conn:EX_SEP"]  # the top of the near column now
    assert S.HKEY_SIDES["near"] in _msg(win)


def test_walk_order_reads_columns_then_places() -> None:
    places = {"A": (0.0, 100.0), "B": (0.0, 0.0), "J": (300.0, 50.0), "F": (600.0, 0.0)}
    places["X"] = (900.0, 0.0)  # in no column: last
    cols = (["A", "B"], ["J"], ["F"])
    assert walk_order(cols, places) == [
        ("B", "near"),
        ("A", "near"),
        ("J", "middle"),
        ("F", "far"),
        ("X", None),
    ]
    assert walk_order(cols, {}) == []


def test_tab_brings_the_block_into_view(win: MainWindow) -> None:
    far = _order(win)[-1]
    win.store.apply("Move", lambda d: d.meta.layout.update({far: Point(40000, 40000)}))
    win.store.select([f"conn:{_order(win)[-2]}"])
    _press(win, Qt.Key.Key_Tab)
    assert win.store.selection == [f"conn:{far}"]
    view = win.canvas.mapToScene(win.canvas.viewport().rect()).boundingRect()
    assert view.contains(win.canvas.block(far).sceneBoundingRect())


# ---- R-HKEY-04: no keyboard trap ----------------------------------------------------------------
def test_tab_after_the_last_block_moves_on_and_shift_tab_comes_back(win: MainWindow) -> None:
    order = _order(win)
    win.store.select([f"conn:{order[-1]}"])
    _press(win, Qt.Key.Key_Tab)
    assert not win.canvas.hasFocus()
    assert win.store.selection == [f"conn:{order[-1]}"]
    assert _msg(win) == S.HKEY_LEFT_LAST.format(name=order[-1])
    _press(win, Qt.Key.Key_Tab, SHIFT)
    assert win.canvas.hasFocus()
    _press(win, Qt.Key.Key_Escape)  # nothing selected: Tab starts again at the first
    _press(win, Qt.Key.Key_Tab)
    assert win.store.selection == [f"conn:{order[0]}"]
    _press(win, Qt.Key.Key_Tab, SHIFT)  # before the first: moves on backwards
    assert not win.canvas.hasFocus()
    assert _msg(win) == S.HKEY_LEFT_FIRST.format(name=order[0])


def test_tab_without_a_connector_moves_the_focus(window: MainWindow) -> None:
    for key in ("next_connector", "previous_connector"):
        assert not window.actions_[key].isEnabled()


def test_tab_on_another_tab_or_the_overview_is_not_the_walk(win: MainWindow) -> None:
    assert win.actions_["next_connector"].isEnabled()
    win.tabs.setCurrentWidget(win.wires)
    QApplication.processEvents()
    assert not win.actions_["next_connector"].isEnabled()
    win.tabs.setCurrentWidget(win.harness_page)
    win.show_overview(True)
    QApplication.processEvents()
    assert not win.actions_["next_connector"].isEnabled()


# ---- R-HKEY-05: Enter to the Inspector, Esc back ------------------------------------------------
def test_enter_goes_to_the_first_field_and_esc_comes_back(win: MainWindow) -> None:
    _press(win, Qt.Key.Key_Tab)
    chosen = list(win.store.selection)
    _press(win, Qt.Key.Key_Return)
    first = next(iter(win.inspector.editors.values()))
    assert QApplication.focusWidget() is first
    _press(win, Qt.Key.Key_Escape)
    assert win.canvas.hasFocus()
    assert win.store.selection == chosen  # Esc in the field keeps the selection


def test_esc_keeps_what_was_typed_in_the_field(win: MainWindow) -> None:
    win.store.select(["wire:W1:1"])
    _press(win, Qt.Key.Key_Return)
    field = QApplication.focusWidget()
    key = next(k for k, e in win.inspector.editors.items() if e is field)
    assert isinstance(field, QLineEdit), key
    field.selectAll()
    QTest.keyClicks(field, "12")
    _press(win, Qt.Key.Key_Escape)
    assert win.canvas.hasFocus()
    assert win.store.undo_stack.count() == 1  # taken, as with a click on the canvas


def test_enter_with_no_field_says_so(win: MainWindow) -> None:
    win.store.select(["conn:EX_CAP", "wire:W1:1"])  # mixed: the Inspector has no field
    _press(win, Qt.Key.Key_Return)
    if win.inspector.editors:
        pytest.skip("this selection has fields")  # pragma: no cover
    assert win.canvas.hasFocus()
    assert _msg(win) == S.HKEY_NOTHING_TO_EDIT


# ---- R-HKEY-06: the keys act on the canvas only -------------------------------------------------
def test_arrows_and_enter_in_a_field_of_the_inspector_move_no_block(win: MainWindow) -> None:
    win.store.select(["conn:EX_CAP"])
    start = _pos(win, "EX_CAP")
    _press(win, Qt.Key.Key_Return)
    field = QApplication.focusWidget()
    assert field is not win.canvas
    for key in (Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Up, Qt.Key.Key_Down):
        QTest.keyClick(field, key)
    assert _pos(win, "EX_CAP") == start
    assert win.store.undo_stack.count() == 0


def test_tab_and_enter_in_the_pin_editor_keep_the_text_and_stay(win: MainWindow) -> None:
    canvas = win.canvas
    field = canvas.block("EX_CAP").fields["1"][0]
    for key, mods in ((Qt.Key.Key_Tab, NO), (Qt.Key.Key_Return, NO)):
        editor = canvas.edit_field(field)
        editor.setText(f"P{int(key)}")
        make_active(_BOT[0], win)
        QTest.keyClick(editor, key, mods)
        QApplication.processEvents()
        assert canvas.editor is None  # taken and closed
        # back on the canvas, not on to the next block or the Inspector: the focus widget of the
        # window (hasFocus needs the active window, and another test process may hold it now)
        assert win.focusWidget() is canvas
        field = canvas.block("EX_CAP").fields[f"P{int(key)}"][0]
    assert win.store.undo_stack.count() == 2


def _keys_of(actions: list[Any]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for act in actions:
        for seq in act.shortcuts():
            out.setdefault(seq.toString(QKeySequence.SequenceFormat.PortableText), []).append(
                act.objectName()
            )
    return out


def test_the_new_keys_take_no_key_of_the_workbench(win: MainWindow) -> None:
    mine = ("next_connector", "previous_connector")
    others = _keys_of([a for k, a in win.actions_.items() if k not in mine])
    for key in mine:
        act = win.actions_[key]
        assert act.shortcutContext() == Qt.ShortcutContext.WidgetWithChildrenShortcut
        assert act in win.canvas.actions()  # the canvas only: Tab moves the focus elsewhere
        for seq in act.shortcuts():
            text = seq.toString(QKeySequence.SequenceFormat.PortableText)
            assert text not in others, f"{key}: {text} is {others.get(text)}"
    # Arrange blocks keeps its key; the arrows and Enter are no shortcut of the Workbench
    assert win.actions_["arrange"].shortcut() == QKeySequence("Ctrl+Shift+A")
    taken = set(others)
    for key in ("Left", "Right", "Up", "Down", "Shift+Left", "Shift+Down", "Return", "Enter"):
        assert key not in taken


# ---- R-HKEY-07: the selection is announced ------------------------------------------------------
def test_the_selection_is_named_and_announced(
    win: MainWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    sent: list[Any] = []
    spy = types.SimpleNamespace(
        Event=QAccessible.Event,
        AnnouncementPoliteness=QAccessible.AnnouncementPoliteness,
        # the canvas's own events (`a11y` also tells about the status bar)
        updateAccessibility=lambda e: sent.append(e) if e.object() is win.canvas else None,
    )
    monkeypatch.setattr(a11y, "QAccessible", spy)  # the canvas tells it through `a11y`
    # the description events; the Windows announcement is in test_a11ywin_gui.py (A11YWIN-01)
    monkeypatch.setattr(a11y, "sys", types.SimpleNamespace(platform="linux"))
    _press(win, Qt.Key.Key_Tab)
    first = _order(win)[0]
    text = win.canvas.accessibleDescription()
    # the walk's line: the connector and its place in one sentence (A11Y2-01, A11Y3-07)
    assert text.startswith(f"{first} (1 of ") and "Selected" not in text
    assert len(sent) == 1 and sent[0].type() == QAccessible.Event.DescriptionChanged
    win.store.select([f"conn:{first}"])  # the same selection: the same sentence, no new event
    assert win.canvas.accessibleDescription() == text and len(sent) == 1
    win.store.select([])
    win.store.select([f"conn:{first}"])  # selected another way: named as before
    assert (
        win.canvas.accessibleDescription()
        == S.CANVAS_SELECTED.format(what=f"connector {first}").strip()
    )
    sent.clear()
    win.store.select([f"conn:{JOINTS[0]}"])
    assert f"splice or joint {JOINTS[0]}" in win.canvas.accessibleDescription()
    win.store.select(["conn:EX_CAP", "conn:EX_PWR"])
    assert win.canvas.accessibleDescription() == "2 connectors selected."
    win.store.select([])
    assert win.canvas.accessibleDescription() == win.canvas._content_words()
    assert len(sent) == 3


# ---- R-HKEY-08: menu, Find command, icons -------------------------------------------------------
def test_the_walk_is_in_the_edit_menu_and_find_command(win: MainWindow) -> None:
    menus = [a.menu() for a in win.menuBar().actions() if a.menu() is not None]
    edit = next(m for m in menus if m.title() == S.MENU_EDIT)
    names = [a.objectName() for a in edit.actions()]
    assert names.index("action_next_connector") > names.index("action_go_to")
    assert "action_previous_connector" in names
    found = {c.action.objectName(): c for c in commands(win.menuBar())}
    for key, seq in (("next_connector", "Tab"), ("previous_connector", "Shift+Tab")):
        entry = found[f"action_{key}"]
        assert QKeySequence(seq).toString(QKeySequence.SequenceFormat.NativeText) in entry.keys
        assert not win.actions_[key].icon().isNull()
