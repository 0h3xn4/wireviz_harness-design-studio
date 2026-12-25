# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Visual audit 7, batch V2 (VIS7-02, VIS7-03, VIS7-04, VIS7-15): the System tab. Each test
fails before the fix. The project is the flatsat example (EXAMPLE data).

- VIS7-02: "Take from all" of several selected items was cut ("ake from al") when the
  Properties panel showed its scroll bar: the two buttons have a row of the whole panel width.
- VIS7-03: the Diagram menu was 832 px high and split into two columns on a 768 px screen; it
  holds no copies of the Edit menu any more.
- VIS7-04: every submenu of the Diagram menu has one underlined letter, the actions none.
- VIS7-15: with a highlight on, the state line of the System tab lost the open harness."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from PySide6.QtCore import QPoint
from PySide6.QtWidgets import QApplication, QMenu

from hds.gui import strings as S
from hds.gui.block_editor import BlockEditor
from hds.gui.block_highlight import NOT_BUILT, Highlight

FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"
EDIT_MENU = ("undo", "redo", "cut", "copy", "paste", "delete", "select_all")


@pytest.fixture
def fs(tmp_path: Path) -> Path:
    folder = tmp_path / "fs"
    shutil.copytree(FLATSAT, folder)
    return folder


def _editor(folder: Path, qtbot: object, width: int = 1366) -> BlockEditor:
    window = BlockEditor(folder, lock_files=False)
    qtbot.addWidget(window)  # type: ignore[attr-defined]
    window.load()
    window.resize(width, 768)
    window.show()
    QApplication.processEvents()
    return window


def _menu(editor: BlockEditor) -> QMenu:
    menu = QMenu()
    editor.fill_menu(menu)
    return menu


# ---- VIS7-02 -----------------------------------------------------------------------------------
@pytest.mark.parametrize("width", [1366, 900])
def test_the_requirement_buttons_of_several_items_are_whole(
    fs: Path, qtbot: object, width: int
) -> None:
    editor = _editor(fs, qtbot, width)
    editor.canvas.select([f"block:{b.name}" for b in editor.diagram.blocks[:3]])
    QApplication.processEvents()
    page = editor.properties.several_page
    assert editor.properties.pages.currentWidget() is page
    field = page.req_id
    for button in (page.req_add, page.req_remove):
        assert button.isVisible()
        assert button.width() >= button.sizeHint().width(), button.text()
        top = button.mapTo(page, QPoint(0, 0)).y()
        assert top >= field.mapTo(page, QPoint(0, field.height())).y()  # below the field
    # the buttons are in a row of the whole panel width, at its right end
    assert page.req_buttons.width() >= page.req_box.width()
    right = page.req_remove.mapTo(page, QPoint(page.req_remove.width(), 0)).x()
    assert right <= page.req_id.mapTo(page, QPoint(field.width(), 0)).x() + 1


# ---- VIS7-03 -----------------------------------------------------------------------------------
def test_the_diagram_menu_fits_a_768_px_screen_in_one_column(fs: Path, qtbot: object) -> None:
    editor = _editor(fs, qtbot)
    menu = _menu(editor)
    assert menu.sizeHint().height() < 700
    shown = {a.objectName() for a in menu.actions()} | {
        k for k, a in editor.actions_.items() if a in menu.actions()
    }
    for key in EDIT_MENU:
        assert key not in editor.MENU and key not in shown, key
    # the rest is all still there
    for key in ("types", "copy_picture", "import_list", "check", "open_harness"):
        assert editor.actions_[key] in menu.actions(), key


# ---- VIS7-04 -----------------------------------------------------------------------------------
def test_every_diagram_submenu_has_one_underlined_letter(fs: Path, qtbot: object) -> None:
    editor = _editor(fs, qtbot)
    menu = _menu(editor)
    subs = [a.menu() for a in menu.actions() if isinstance(a.menu(), QMenu)]
    assert len(subs) >= 8
    letters = []
    for sub in subs:
        assert isinstance(sub, QMenu)
        title = sub.title().replace("&&", "")
        assert title.count("&") == 1, title
        letters.append(title[title.index("&") + 1].lower())
    assert len(letters) == len(set(letters)), letters  # no two the same
    for action in menu.actions():
        if action.menu() is None and not action.isSeparator():
            assert "&" not in action.text().replace("&&", ""), action.text()
    assert S.BLK_MENU_HL.replace("&", "") == S.BLK_HL
    assert S.BLK_MENU_SHOW.replace("&", "") == S.BLK_SHOW
    assert S.BLK_MENU_LINK_TYPE.replace("&", "") == S.BLK_LINK_TYPE


# ---- VIS7-15 -----------------------------------------------------------------------------------
@pytest.mark.parametrize("width", [1280, 1366])
def test_the_state_line_keeps_the_open_harness_with_a_highlight_on(
    fs: Path, qtbot: object, width: int
) -> None:
    editor = _editor(fs, qtbot, width)
    editor.set_open_harness("W201.yml")
    editor.set_highlight(Highlight(NOT_BUILT))
    QApplication.processEvents()
    label = editor.counts
    assert editor.highlight_text() in label.text()  # the head still names the highlight
    shown = label.shown_text()
    assert shown.endswith(S.BLK_OPEN_HARNESS.format(name="W201.yml")), shown
    assert shown.startswith(S.SYS_STATE_SAVED), shown
    assert label.text() in label.toolTip()  # the state whole in the tooltip
