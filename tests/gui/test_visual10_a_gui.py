# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Visual audit 10, batch A (the small fixes): the Diagram menu only on the System tab
(VIS10-01), the zoom buttons of the Preview together (VIS10-10), the Check of the System tab
with its first line once and a status icon (VIS10-13), the Add and Port/Link entries of the
Diagram menu (VIS10-15), the line icons in the questions (VIS10-16), no gaps and no cramped
small windows (VIS10-17), no cut Kind boxes or headers (VIS10-18), the start size on a large
screen (VIS10-22) and the pins without a wire in muted ink (VIS10-23). EXAMPLE data."""

from __future__ import annotations

import shutil
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest
from PySide6.QtCore import QRect, Qt
from PySide6.QtWidgets import (
    QApplication,
    QInputDialog,
    QLabel,
    QMessageBox,
    QStyle,
    QWidget,
)

from hds.gui import strings as S
from hds.gui.app import START_MOST, start_size
from hds.gui.block_editor import BlockEditor
from hds.gui.block_file_commands import menu_name
from hds.gui.block_harness_commands import ManyHarnessDialog
from hds.gui.command_search import commands
from hds.gui.commands import DocStore
from hds.gui.device_window_base import _tree
from hds.gui.dialogs import MessageBox, ask_yes_no
from hds.gui.icons import icon
from hds.gui.main_window import MainWindow
from hds.gui.message_box import MESSAGE_ICONS
from hds.gui.pin_matrix_tab import PinMatrixModel
from hds.gui.project_diff_dialog import ProjectDiffDialog
from hds.gui.theme import current_theme
from hds.pin_matrix import NOT_CONNECTED, pin_matrix

ROOT = Path(__file__).resolve().parents[2]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)
    return folder


def _diagram(window: MainWindow, folder: Path) -> BlockEditor:
    editor = window.show_block_diagram(folder)
    assert editor is not None
    QApplication.processEvents()
    return editor


# ---- VIS10-01 -----------------------------------------------------------------------------------
def test_the_diagram_menu_shows_only_while_the_system_tab_shows(
    window: MainWindow, flatsat: Path
) -> None:
    _diagram(window, flatsat)
    assert window.tabs.currentWidget() is window.system
    assert window.diagram_menu.menuAction().isVisible()
    window.open_file(flatsat / "W104.yml")
    QApplication.processEvents()
    for page in (window.harness_page, window.wires, window.pin_matrix, window.preview):
        window.tabs.setCurrentWidget(page)
        QApplication.processEvents()
        # its entries would change the hidden diagram without a sign on the screen
        assert not window.diagram_menu.menuAction().isVisible(), page.objectName()
        paths = [c.path for c in commands(window.menuBar())]
        assert not any(p.startswith(f"{S.MENU_DIAGRAM.replace('&', '')} ") for p in paths)
    window.tabs.setCurrentWidget(window.system)
    QApplication.processEvents()
    assert window.diagram_menu.menuAction().isVisible()


# ---- VIS10-10 -----------------------------------------------------------------------------------
def test_the_zoom_buttons_of_the_preview_stay_together_at_the_left(window: MainWindow) -> None:
    preview = window.preview
    preview.zoom_row.show()
    preview.state_label.hide()
    preview.zoom_row.resize(1200, 40)
    layout = preview.zoom_row.layout()
    assert layout is not None
    layout.activate()
    buttons = [preview.zoom_buttons[k] for k in ("zoom_out", "zoom_in", "fit")]
    right = max(b.geometry().right() for b in buttons)
    assert right < preview.zoom_row.width() // 3, [b.geometry() for b in buttons]
    gaps = [
        b.geometry().left() - a.geometry().right()
        for a, b in zip(buttons, buttons[1:], strict=False)
    ]
    assert all(g <= current_theme().space(8) for g in gaps), gaps


# ---- VIS10-13 -----------------------------------------------------------------------------------
def test_the_check_of_the_system_tab_says_its_first_line_once_with_a_status_icon(
    window: MainWindow, flatsat: Path
) -> None:
    editor = _diagram(window, flatsat)
    dialog = editor.show_check()
    first = dialog.summary.text()
    assert first and not dialog.text.text().startswith(first)
    assert first not in dialog.text.text().splitlines()
    assert editor.check_status in ("pass", "warning", "error")
    assert dialog.status_icon.isVisibleTo(dialog)
    pixmap = dialog.status_icon.pixmap()
    assert pixmap is not None and not pixmap.isNull()
    # a clean result: the check mark of success
    dialog.set_report(f"{S.BLK_CHECK_NOTHING}\n\nThe block diagram:\nNo problem.", "pass")
    assert dialog.summary.text() == S.BLK_CHECK_NOTHING
    assert dialog.text.text() == "The block diagram:\nNo problem."
    # a report of one line still fills the field
    dialog.set_report("Only line")
    assert dialog.text.text() == "Only line" and not dialog.status_icon.isVisibleTo(dialog)
    dialog.close()


# ---- VIS10-15 -----------------------------------------------------------------------------------
def test_the_add_menu_names_the_own_types_without_a_verb() -> None:
    assert menu_name("on-board computer") == "On-board computer"
    assert menu_name("xTCA crate") == "xTCA crate"  # a name that mixes case on purpose
    assert menu_name("EGSE rack") == "EGSE rack"
    assert menu_name("") == ""


def test_the_add_port_and_link_submenus_are_alike(window: MainWindow, flatsat: Path) -> None:
    editor = _diagram(window, flatsat)
    texts = [a.text() for a in editor.add_menu.actions() if a.text()]
    assert not [t for t in texts if t.startswith("Add ") and t != "Add port…" and "cop" not in t]
    for menu in (editor.port_menu, editor.link_menu):
        entries = [a for a in menu.actions() if not a.isSeparator()]
        assert entries and all(not a.icon().isNull() for a in entries), menu.title()


# ---- VIS10-16 -----------------------------------------------------------------------------------
def test_questions_use_the_line_icons_and_keep_their_kind(qtbot: object) -> None:
    for kind, (name, token) in MESSAGE_ICONS.items():
        box = MessageBox()
        qtbot.addWidget(box)  # type: ignore[attr-defined]
        box.setIcon(kind)
        assert box.icon() == kind  # the sound and the role of the box stay Qt's
        label = box.findChild(QLabel, "qt_msgboxex_icon_label")
        assert label is not None
        side = box.style().pixelMetric(QStyle.PixelMetric.PM_MessageBoxIconSize, None, box)
        want = icon(name, token).pixmap(side, side).toImage()
        assert label.pixmap().toImage() == want, name


def test_yes_no_questions_are_message_boxes(qtbot: object, monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[MessageBox] = []

    def answer(box: MessageBox) -> int:
        seen.append(box)
        return int(box.defaultButton() is box.button(QMessageBox.StandardButton.Yes)) and int(
            QMessageBox.StandardButton.Yes
        )

    monkeypatch.setattr(MessageBox, "exec", answer)
    parent = QWidget()
    qtbot.addWidget(parent)  # type: ignore[attr-defined]
    assert ask_yes_no(parent, "Title", "Go on?")
    assert not ask_yes_no(parent, "Title", "Go on?", default_yes=False)
    assert all(b.icon() == QMessageBox.Icon.Question for b in seen)


# ---- VIS10-17 -----------------------------------------------------------------------------------
def test_changes_since_has_no_empty_room_before_its_buttons(qtbot: object) -> None:
    dialog = ProjectDiffDialog(DocStore(), lambda: None)
    qtbot.addWidget(dialog)  # type: ignore[attr-defined]
    dialog.present()
    QApplication.processEvents()
    box = dialog.box
    fields = box.itemAt(1).widget()
    assert fields is not None
    buttons = box.itemAt(box.count() - 1).geometry()
    gap = buttons.top() - fields.geometry().bottom()
    # 80 px before (VIS10-17); the spacing of the box alone is 36 to 41 px (Linux, Windows)
    assert gap <= 4 * current_theme().space(12), gap


def test_the_parts_window_says_what_comes_in_the_details(window: MainWindow, flatsat: Path) -> None:
    window.open_file(flatsat / "W104.yml")
    dialog = window.show_project_parts()
    assert dialog is not None
    assert dialog.details.text() == S.PPARTS_DETAILS_NONE
    assert dialog.details.property("muted") is True
    dialog.show_part("EX-TYPED-1")
    assert dialog.details.property("muted") is False
    dialog.close()


def test_the_find_examples_fit_the_find_field(window: MainWindow) -> None:
    from hds.gui.edit_dialogs import FIND_DIAGRAM, FIND_HARNESS

    dialog = window.show_find()
    field = dialog.text
    metrics = field.fontMetrics()
    for mode in (FIND_DIAGRAM, FIND_HARNESS):
        dialog._set_mode(mode)
        dialog.adjustSize()
        QApplication.processEvents()
        room = field.width() - 2 * current_theme().space(8)
        assert metrics.horizontalAdvance(field.placeholderText()) <= room, mode
    dialog.close()


def test_an_input_box_is_wide_enough_for_its_title(qtbot: object) -> None:
    box = QInputDialog()
    qtbot.addWidget(box)  # type: ignore[attr-defined]
    box.setWindowTitle("Export subsystem picture")
    box.setLabelText("Subsystem")
    box.setComboBoxItems(["Flatsat table"])
    box.show()
    QApplication.processEvents()
    assert box.width() >= box.fontMetrics().averageCharWidth() * 40, box.width()  # 200 before
    box.reject()


# ---- VIS10-18 -----------------------------------------------------------------------------------
def test_the_kind_boxes_of_new_harnesses_are_not_cut(qtbot: object, flatsat: Path) -> None:
    blocks = BlockEditor(flatsat, lock_files=False)
    qtbot.addWidget(blocks)  # type: ignore[attr-defined]
    blocks.load()
    blocks.read_harnesses()
    dialog = ManyHarnessDialog(
        flatsat,
        lambda m: blocks.batch_rows_for(None, m),
        blocks.built_text,
        list(blocks.types.offered_kinds()),
        "Flatsat",
    )
    qtbot.addWidget(dialog)  # type: ignore[attr-defined]
    dialog.show()
    QApplication.processEvents()
    width = dialog.table.columnWidth(dialog.COL_KIND)
    for n in range(dialog.table.rowCount()):
        box = dialog.table.cellWidget(n, dialog.COL_KIND)
        assert box is not None and width >= box.minimumSizeHint().width()


def test_the_device_columns_fit_their_headers_before_a_device_is_chosen(qtbot: object) -> None:
    tree = _tree(S.DEVICE_CONNECTOR_COLUMNS, "Connectors")
    qtbot.addWidget(tree)  # type: ignore[attr-defined]
    tree.resize(700, 300)
    tree.show()
    header = tree.header()
    for i in range(len(S.DEVICE_CONNECTOR_COLUMNS) - 1):
        assert header.sectionSize(i) >= header.sectionSizeHint(i), S.DEVICE_CONNECTOR_COLUMNS[i]


# ---- VIS10-22 -----------------------------------------------------------------------------------
def _on_screen(width: int, height: int) -> Any:
    screen = SimpleNamespace(availableGeometry=lambda: QRect(0, 0, width, height))
    return SimpleNamespace(screen=lambda: screen)


def test_the_window_starts_larger_on_a_large_screen() -> None:
    laptop = start_size(cast(QWidget, _on_screen(1366, 740)), 1280, 800)
    assert (laptop.width(), laptop.height()) == (1280, 700)  # as before (VIS-19)
    k150 = start_size(cast(QWidget, _on_screen(2560, 1400)), 1280, 800)
    assert (k150.width(), k150.height()) == START_MOST  # not a quarter of the screen
    k200 = start_size(cast(QWidget, _on_screen(1920, 1040)), 1280, 800)
    assert (k200.width(), k200.height()) == (1536, 832)


# ---- VIS10-23 -----------------------------------------------------------------------------------
def test_pins_without_a_wire_are_muted_in_the_pin_matrix(flatsat: Path) -> None:
    from hds.adapter import load_harness

    model = PinMatrixModel()
    model.set_matrix(pin_matrix(load_harness(flatsat / "W104.yml")))
    muted = current_theme().color("text.muted")
    found = wired = 0
    for r in range(model.rowCount()):
        for c in range(model.columnCount()):
            index = model.index(r, c)
            colour = model.data(index, Qt.ItemDataRole.ForegroundRole)
            if model.text(r, c) == NOT_CONNECTED:
                found += 1
                assert colour == muted
            elif model.text(r, c):
                wired += colour is None
    assert found and wired
