# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The keyboard of the System tab (roadmap R86): the arrow keys move the selection (a run of
presses is one undo step, written once when the keys stop), Tab and Shift+Tab walk the blocks,
Enter goes to the Properties and Esc back, and Link selected blocks (Ctrl+Shift+L) links two
selected blocks. The keys act only while the canvas has the focus, and none of them takes a key
that the Workbench already uses."""

from __future__ import annotations

from pathlib import Path

import pytest
from conftest import make_active  # the conftest of tests/gui (its folder is on sys.path)
from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMenu, QWidget

from hds.block_edit import GRID, NUDGE_BIG, placed
from hds.blocks import FILE_NAME, Diagram, load_blocks
from hds.gui import strings as S
from hds.gui.block_canvas_commands import NUDGE_PAUSE
from hds.gui.block_editor import BlockEditor
from hds.gui.command_search import commands
from hds.gui.main_window import MainWindow

SMALL = """\
format: 1
title: Small (EXAMPLE)
subsystems:
  Avionics: {x: 0, y: 0, width: 400, height: 200}
blocks:
  OBC: {type: flight, models: [FM], subsystem: Avionics, x: 30, y: 60, width: 150, height: 60}
  PCDU: {type: flight, models: [FM], x: 600, y: 60, width: 150, height: 60}
  Payload: {type: flight, models: [FM], x: 640, y: 300, width: 200, height: 80}
  PSU: {type: egse, x: 1200, y: 500, width: 150, height: 60}
interfaces:
- {id: IF-1, from: OBC, to: PCDU, name: 28 V power, type: power}
"""


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    out = tmp_path / "project"
    out.mkdir()
    (out / FILE_NAME).write_text(SMALL, encoding="utf-8")
    return out


def _open(folder: Path, qtbot: object, lock: bool = False) -> BlockEditor:
    window = BlockEditor(folder, lock_files=lock)
    qtbot.addWidget(window)  # type: ignore[attr-defined]
    window.load()
    window.resize(1300, 800)
    window.show()
    QApplication.processEvents()
    return window


def _on_disk(folder: Path) -> Diagram:
    return placed(load_blocks(folder / FILE_NAME))


def _x(d: Diagram, name: str) -> float:
    block = d.block(name)
    assert block is not None and block.box is not None
    return block.box.x


def _y(d: Diagram, name: str) -> float:
    block = d.block(name)
    assert block is not None and block.box is not None
    return block.box.y


def _focus_canvas(window: BlockEditor, qtbot: object) -> None:
    make_active(qtbot, window)
    window.canvas.setFocus()
    QApplication.processEvents()


def _press(window: BlockEditor, key: Qt.Key, mods: Qt.KeyboardModifier | None = None) -> None:
    QTest.keyClick(window.canvas, key, mods or Qt.KeyboardModifier.NoModifier)


# ---- R-KEY-01: arrows move the selection, Shift by five ----------------------------------------
def test_arrow_keys_move_the_selected_block_by_grid_steps(folder: Path, qtbot: object) -> None:
    window = _open(folder, qtbot)
    window.canvas.select(["block:PCDU"])
    _focus_canvas(window, qtbot)
    _press(window, Qt.Key.Key_Right)
    _press(window, Qt.Key.Key_Right)
    _press(window, Qt.Key.Key_Down, Qt.KeyboardModifier.ShiftModifier)
    assert _x(window.diagram, "PCDU") == 600 + 2 * GRID
    assert _y(window.diagram, "PCDU") == 60 + NUDGE_BIG * GRID
    assert window.canvas.selected == ["block:PCDU"]  # the selection stays for the next press
    # the status bar says what moved and how far in all, and how to take it back
    assert window.last_message == S.BLK_NUDGED.format(what="PCDU", where="2 right, 5 down")


def test_arrows_move_a_frame_with_what_it_holds(folder: Path, qtbot: object) -> None:
    window = _open(folder, qtbot)
    window.canvas.select(["subsystem:Avionics", "block:PSU"])
    _focus_canvas(window, qtbot)
    _press(window, Qt.Key.Key_Left)
    assert _x(window.diagram, "OBC") == 30 - GRID
    assert _x(window.diagram, "PSU") == 1200 - GRID
    assert "2 items" in window.last_message


def test_arrows_with_nothing_to_move_change_nothing(folder: Path, qtbot: object) -> None:
    window = _open(folder, qtbot)
    before = window.diagram
    _focus_canvas(window, qtbot)
    _press(window, Qt.Key.Key_Right)  # nothing selected: the view may scroll, nothing moves
    window.canvas.select(["interface:IF-1"])
    _press(window, Qt.Key.Key_Right)  # a link has no place of its own
    assert window.diagram == before
    assert window.undo_stack.count() == 0


# ---- R-KEY-02: one undo step per run, written once when the keys stop ---------------------------
def test_a_run_of_presses_is_one_undo_step_written_once(
    folder: Path, qtbot: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    window = _open(folder, qtbot)
    writes: list[Diagram] = []
    save = window.save

    def counted() -> bool:
        writes.append(window.diagram)
        return save()

    monkeypatch.setattr(window, "save", counted)
    window.canvas.select(["block:PCDU"])
    _focus_canvas(window, qtbot)
    for _ in range(4):
        _press(window, Qt.Key.Key_Up)
    assert window.undo_stack.count() == 1
    assert writes == []  # nothing written while the keys are pressed
    assert _y(_on_disk(folder), "PCDU") == 60
    # the keys stop: written once, as it is now
    qtbot.waitUntil(lambda: len(writes) == 1, timeout=NUDGE_PAUSE * 5)  # type: ignore[attr-defined]
    assert _y(_on_disk(folder), "PCDU") == 60 - 4 * GRID
    # one Ctrl+Z takes the whole run back, and that is written at once
    window.undo_stack.undo()
    assert _y(window.diagram, "PCDU") == 60
    assert _y(_on_disk(folder), "PCDU") == 60
    assert len(writes) == 2


def test_another_key_a_click_or_another_change_ends_the_run(folder: Path, qtbot: object) -> None:
    window = _open(folder, qtbot)
    window.canvas.select(["block:PCDU"])
    _focus_canvas(window, qtbot)
    _press(window, Qt.Key.Key_Right)
    _press(window, Qt.Key.Key_A)  # another key: the run is over, and written
    assert _x(_on_disk(folder), "PCDU") == 600 + GRID
    _press(window, Qt.Key.Key_Right)
    assert window.undo_stack.count() == 2  # a new run is a new step
    # another change in the middle of a run: the run ends and is written with it
    window.canvas.select(["block:PCDU", "block:Payload"])
    window.align("left")
    assert window.undo_stack.count() == 3
    _press(window, Qt.Key.Key_Down)
    assert window.undo_stack.count() == 4
    # Undo in the middle of a run takes the run back; the next press starts a new one
    window.undo_stack.undo()
    _press(window, Qt.Key.Key_Down)
    assert window.undo_stack.count() == 4 and window.undo_stack.index() == 4
    window.end_nudge()
    assert window.diagram == _on_disk(folder)


def test_a_run_still_open_is_written_when_the_tab_closes(folder: Path, qtbot: object) -> None:
    window = _open(folder, qtbot)
    window.canvas.select(["block:PCDU"])
    _focus_canvas(window, qtbot)
    _press(window, Qt.Key.Key_Left)
    window.close_editor()
    assert _x(_on_disk(folder), "PCDU") == 600 - GRID


# ---- R-KEY-03: the keys act only on the canvas -------------------------------------------------
def test_arrows_in_a_field_of_the_properties_move_no_block(folder: Path, qtbot: object) -> None:
    """The human-factors case of R86: an arrow pressed while the cursor is in the Name field
    moves the text cursor, never the block (an unseen move, written at once)."""
    window = _open(folder, qtbot)
    window.canvas.select(["block:PCDU"])
    make_active(qtbot, window)
    window.properties.focus_name()
    field = QApplication.focusWidget()
    assert field is not None and field is not window.canvas
    for key in (Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Up, Qt.Key.Key_Down):
        QTest.keyClick(field, key)
    assert _x(window.diagram, "PCDU") == 600 and _y(window.diagram, "PCDU") == 60
    assert window.undo_stack.count() == 0


def test_a_read_only_diagram_takes_no_arrow_move(folder: Path, qtbot: object) -> None:
    window = _open(folder, qtbot)
    window.read_only = True
    window.canvas.select(["block:PCDU"])
    _focus_canvas(window, qtbot)
    _press(window, Qt.Key.Key_Right)
    assert _x(window.diagram, "PCDU") == 600
    assert window.last_message.startswith(S.SYS_READ_ONLY.split("{")[0])


# ---- R-KEY-04: Tab and Shift+Tab walk the blocks -------------------------------------------------
def test_tab_walks_the_blocks_in_reading_order(folder: Path, qtbot: object) -> None:
    window = _open(folder, qtbot)
    _focus_canvas(window, qtbot)
    seen = []
    for _ in range(4):
        _press(window, Qt.Key.Key_Tab)
        seen.append(window.canvas.selected)
    # OBC (in the Avionics frame) and PCDU on the first row, then Payload, then PSU
    assert seen == [["block:OBC"], ["block:PCDU"], ["block:Payload"], ["block:PSU"]]
    assert window.canvas.hasFocus()  # Tab stays on the canvas while it walks
    QTest.keyClick(window.canvas, Qt.Key.Key_Backtab, Qt.KeyboardModifier.ShiftModifier)
    assert window.canvas.selected == ["block:Payload"]
    assert window.last_message == S.BLK_WALKED.format(name="Payload", at=3, of=5)  # and IF-1


def test_tab_brings_the_block_into_view(folder: Path, qtbot: object) -> None:
    window = _open(folder, qtbot)
    window.resize(500, 400)
    window.canvas.centerOn(0, 0)
    _focus_canvas(window, qtbot)
    for _ in range(4):
        # Tab is a shortcut of the window: on Windows another test process can take the
        # activation between two presses (the selection stayed empty on a master run of 6.47.0)
        make_active(qtbot, window.canvas)
        _press(window, Qt.Key.Key_Tab)
    assert window.canvas.selected == ["block:PSU"]
    view = window.canvas.mapToScene(window.canvas.viewport().rect()).boundingRect()
    box = window.canvas.items_of("block:PSU")[0].sceneBoundingRect()
    assert view.intersects(box)


def test_tab_on_a_diagram_without_blocks_moves_the_focus(tmp_path: Path, qtbot: object) -> None:
    out = tmp_path / "empty"
    out.mkdir()
    (out / FILE_NAME).write_text("format: 1\ntitle: Empty (EXAMPLE)\n", encoding="utf-8")
    window = _open(out, qtbot)
    assert not window.actions_["next_block"].isEnabled()
    assert not window.actions_["previous_block"].isEnabled()


# ---- R-KEY-05: Enter goes to the Properties, Esc back to the canvas -----------------------------
def test_enter_goes_to_the_name_and_esc_comes_back(folder: Path, qtbot: object) -> None:
    window = _open(folder, qtbot)
    _focus_canvas(window, qtbot)
    _press(window, Qt.Key.Key_Tab)
    _press(window, Qt.Key.Key_Return)
    assert QApplication.focusWidget() is window.properties.block_name
    QTest.keyClick(window.properties.block_name, Qt.Key.Key_Escape)
    assert window.canvas.hasFocus()
    assert window.canvas.selected == ["block:OBC"]  # Esc in the field keeps the selection


# ---- R-KEY-06: Link selected blocks -------------------------------------------------------------
def test_link_selected_blocks_adds_a_link_of_the_toolbar_type(folder: Path, qtbot: object) -> None:
    window = _open(folder, qtbot)
    index = window.link_type.findData("data")
    assert index >= 0
    window.link_type.setCurrentIndex(index)
    window.canvas.select(["block:Payload", "block:PCDU"])
    act = window.actions_["link_selected"]
    assert act.isEnabled()
    assert act.toolTip() == S.BLK_ACTIONS["link_selected"][1]
    _focus_canvas(window, qtbot)
    _press(
        window,
        Qt.Key.Key_L,
        Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier,
    )
    new = window.diagram.interface("IF-2")
    assert new is not None
    assert (new.from_block, new.to_block, new.type) == ("Payload", "PCDU", "data")
    assert window.canvas.selected == ["interface:IF-2"]  # selected, to be named
    assert QApplication.focusWidget() is window.properties.if_name
    window.undo_stack.undo()  # one undo step
    assert window.diagram.interface("IF-2") is None


def test_link_selected_blocks_is_greyed_and_says_why(folder: Path, qtbot: object) -> None:
    window = _open(folder, qtbot)
    act = window.actions_["link_selected"]
    for keys, words in (
        ([], "nothing is"),
        (["block:PCDU"], "1 block"),
        (["block:PCDU", "interface:IF-1"], "1 block of 2 items"),
        (["block:PCDU", "block:PSU", "block:Payload"], "3 blocks"),
        (["block:PCDU", "subsystem:Avionics"], "1 block of 2 items"),
        (["interface:IF-1"], "0 blocks of 1 item"),
    ):
        window.canvas.select(keys)
        assert not act.isEnabled(), keys
        # the right plural (visual audit 3, VIS3-16)
        assert act.toolTip() == S.BLK_LINK_SELECTED_WHY.format(selected=words)
    # the key with a wrong selection: nothing added, and the status bar says what to select
    window.canvas.select(["block:PCDU"])
    _focus_canvas(window, qtbot)
    _press(
        window,
        Qt.Key.Key_L,
        Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier,
    )
    assert window.diagram.interface("IF-2") is None
    assert window.last_message == S.BLK_LINK_SELECTED_WHY.format(selected="1 block")
    assert window.link_selected() is None  # called from elsewhere: the same word


def test_the_new_commands_have_icons_of_their_own() -> None:
    """Every command of the Diagram menu has an icon of its own (VIS-25; visual audit 3,
    VIS3-25)."""
    from hds.gui.block_editor_actions import ICONS
    from hds.gui.icons import ICONS as SHAPES

    names = [ICONS[k] for k in ("next_block", "previous_block", "link_selected")]
    assert all(n in SHAPES for n in names)
    others = [
        n for k, n in ICONS.items() if k not in ("next_block", "previous_block", "link_selected")
    ]
    assert len(set(names)) == 3 and not set(names) & set(others)


def test_link_selected_blocks_is_in_the_add_menu_and_the_menu_of_a_block(
    folder: Path, qtbot: object
) -> None:
    window = _open(folder, qtbot)
    act = window.actions_["link_selected"]
    assert act in window.add_menu.actions()
    assert window.add_menu.toolTipsVisible()  # the greyed entry says why
    assert act in window.canvas.block_actions


# ---- R-KEY-07: no clash with the keys of the Workbench, Find command lists the new ones ---------
def _keys_of(actions: list[QAction]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for act in actions:
        for seq in act.shortcuts():
            out.setdefault(seq.toString(QKeySequence.SequenceFormat.PortableText), []).append(
                act.objectName()
            )
    return out


def _canvas_only(act: QAction) -> list[QWidget]:
    """The widgets (not menus) that the key of `act` acts in, when it acts only while one of
    them (or a widget in it) has the focus; else []."""
    if act.shortcutContext() != Qt.ShortcutContext.WidgetWithChildrenShortcut:
        return []
    return [
        w for w in act.associatedObjects() if isinstance(w, QWidget) and not isinstance(w, QMenu)
    ]


def test_the_new_keys_take_no_key_of_the_workbench(project_window: MainWindow) -> None:
    window = project_window
    editor = window.system.editor
    assert editor is not None
    main = _keys_of(list(window.actions_.values()))
    for key in ("next_block", "previous_block", "link_selected", "keep_selected"):
        act = editor.actions_[key]
        for seq in act.shortcuts():
            text = seq.toString(QKeySequence.SequenceFormat.PortableText)
            for name in main.get(text, []):
                # one key on two canvases (Tab walks the blocks here and the connectors on the
                # Harness tab, R109): each acts only while its own canvas has the focus
                other = window.actions_[name.removeprefix("action_")]
                assert _canvas_only(act) == [editor.canvas], f"{key}: {text} is {name}"
                assert _canvas_only(other) == [window.canvas], f"{key}: {text} is {name}"
    # Ctrl+L stays the Library of the whole Workbench
    assert window.actions_["library"].shortcut() == QKeySequence("Ctrl+L")
    mine = _keys_of(list(editor.actions_.values()))
    assert all(len(v) == 1 for v in mine.values()), mine


def test_find_command_lists_the_new_commands_with_their_keys(project_window: MainWindow) -> None:
    window = project_window
    found = {c.action.objectName(): c for c in commands(window.menuBar())}
    for key, seq in (
        ("next_block", "Tab"),
        ("previous_block", "Shift+Tab"),
        ("link_selected", "Ctrl+Shift+L"),
        ("keep_selected", "Ctrl+Space"),
    ):
        entry = found[f"block_action_{key}"]
        assert QKeySequence(seq).toString(QKeySequence.SequenceFormat.NativeText) in entry.keys


@pytest.fixture
def project_window(window: MainWindow, folder: Path) -> MainWindow:
    assert window.open_project(folder)
    window.tabs.setCurrentWidget(window.system)
    QApplication.processEvents()
    return window
