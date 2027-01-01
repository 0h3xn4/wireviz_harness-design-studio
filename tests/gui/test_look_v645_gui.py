# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The look fixes of batch F6 of the 6.45.0 check: the line icons of a question stay once the
box is shown and its buttons carry no stock bitmap (VIS10-16), the Kind boxes of New harnesses
are as wide as their text inside the cell (VIS10-18), the parts list lines of the Inspector with
columns as wide as their headings and a table as high as its rows (V645-V-01), one main button
in Edit <key> and Parts list (V645-V-02) and the last column of the Pin matrix never narrower
than its heading (V645-V-03). EXAMPLE data only."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import pytest
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication, QLabel, QMessageBox, QPushButton, QStyle

from hds.gui import strings as S
from hds.gui.block_editor import BlockEditor
from hds.gui.block_harness_commands import ManyHarnessDialog
from hds.gui.commands import DocStore
from hds.gui.config_value_editor import ValueEditor
from hds.gui.dialogs import MessageBox
from hds.gui.icons import icon
from hds.gui.inspector import Inspector
from hds.gui.inspector_fields import ACCESSORY_ROWS
from hds.gui.main_window import MainWindow
from hds.gui.message_box import MESSAGE_ICONS
from hds.gui.part_list_dialog import PartListDialog

FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)
    return folder


def _line_icon(box: QMessageBox) -> bool:
    label = box.findChild(QLabel, "qt_msgboxex_icon_label")
    assert label is not None
    side = box.style().pixelMetric(QStyle.PixelMetric.PM_MessageBoxIconSize, None, box)
    want = icon(*MESSAGE_ICONS[box.icon()]).pixmap(side, side).toImage()
    return label.pixmap().toImage() == want


# ---- VIS10-16 -----------------------------------------------------------------------------------
@pytest.mark.parametrize("kind", list(MESSAGE_ICONS))
def test_the_line_icon_stays_once_the_box_is_shown(qtbot: Any, kind: QMessageBox.Icon) -> None:
    """Qt put its stock bitmap back on the style change that comes when the box is polished
    on show under the theme (and when the theme changes): the test before looked only before
    show(). The style change is sent here, as the Workbench gets it in exec()."""
    box = MessageBox()
    qtbot.addWidget(box)
    box.setIcon(kind)
    box.setText("EXAMPLE question?")
    box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
    box.show()
    qtbot.waitExposed(box)
    QApplication.processEvents()
    for change in (QEvent.Type.StyleChange, QEvent.Type.PaletteChange):
        QApplication.sendEvent(box, QEvent(change))
        assert box.icon() == kind and _line_icon(box), change
    box.setFont(QFont(box.font().family(), box.font().pointSize() + 1))  # a font change too
    QApplication.processEvents()
    assert _line_icon(box)


def test_the_buttons_of_a_box_carry_no_stock_bitmap(qtbot: Any) -> None:
    box = MessageBox()
    qtbot.addWidget(box)
    box.setStandardButtons(QMessageBox.StandardButton.Ok | QMessageBox.StandardButton.Cancel)
    box.show()
    qtbot.waitExposed(box)
    hint = QStyle.StyleHint.SH_DialogButtonBox_ButtonsHaveIcons
    assert QApplication.style().styleHint(hint) == 0
    assert all(b.icon().isNull() for b in box.buttons())


# ---- VIS10-18 -----------------------------------------------------------------------------------
def test_the_kind_boxes_of_new_harnesses_show_their_whole_text(qtbot: Any, flatsat: Path) -> None:
    """The column was as wide as a box, but a box sits inside the focus ring of its cell: it
    was 76 px where "Flatsat" needs 81."""
    blocks = BlockEditor(flatsat, lock_files=False)
    qtbot.addWidget(blocks)
    blocks.load()
    blocks.read_harnesses()
    dialog = ManyHarnessDialog(
        flatsat,
        lambda m: blocks.batch_rows_for(None, m),
        blocks.built_text,
        list(blocks.types.offered_kinds()),
        "Flatsat",
    )
    qtbot.addWidget(dialog)
    dialog.show()
    qtbot.waitExposed(dialog)
    QApplication.processEvents()
    assert dialog.table.rowCount()
    for n in range(dialog.table.rowCount()):
        box = dialog.table.cellWidget(n, dialog.COL_KIND)
        assert box is not None
        assert box.width() >= box.minimumSizeHint().width(), (box.currentText(), box.width())


# ---- V645-V-01 ----------------------------------------------------------------------------------
def test_the_parts_list_lines_show_their_headings_whole(qtbot: Any) -> None:
    store = DocStore()
    ins = Inspector(store)
    qtbot.addWidget(ins)
    store.apply("set-up", lambda d: d.add_connector("J1", "1-2"))
    ins.resize(400, 900)
    ins.show()
    store.select([])
    table = ins.bom_items
    assert table is not None
    header = table.horizontalHeader()
    for column, name in enumerate(S.BOM_ITEM_COLUMNS):
        assert header.sectionSize(column) >= header.sectionSizeHint(column), name
    # the columns further right are seen to be there
    assert table.horizontalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAlwaysOn
    empty = table.height()  # one (empty) row: no room for four
    rows = [[f"Label {n} (EXAMPLE)", "1"] for n in range(ACCESSORY_ROWS + 2)]
    assert ins.paste_bom_items(0, 0, rows)
    QApplication.processEvents()
    table = ins.bom_items
    assert table is not None
    full = table.height()
    assert empty < full
    assert full - empty == (ACCESSORY_ROWS - 1) * table.verticalHeader().defaultSectionSize()
    # one heading style for the tables: Authors and Revisions as Parts list lines
    weights = {
        label.text(): label.font().weight()
        for label in ins.findChildren(QLabel)
        if label.text() in (S.AUTHORS, S.REVISIONS, S.BOM_ITEMS)
    }
    assert len(weights) == 3 and len(set(weights.values())) == 1, weights


# ---- V645-V-02 ----------------------------------------------------------------------------------
def _primary(root: Any) -> list[str]:
    return [b.text() for b in root.findChildren(QPushButton) if b.property("primary") is True]


def test_edit_and_parts_list_mark_one_main_button(qtbot: Any, tmp_path: Path) -> None:
    schema = {"type": "object", "additionalProperties": {"type": "number"}}
    editor = ValueEditor("derating.bundle_factor_by_count", schema, "EXAMPLE", "{}")
    qtbot.addWidget(editor)
    assert _primary(editor) == [S.VALUE_EDIT_SET]
    parts = PartListDialog(lambda: tmp_path, lambda _make: None)
    qtbot.addWidget(parts)
    assert _primary(parts) == [S.PARTLIST_SAVE]


# ---- V645-V-03 ----------------------------------------------------------------------------------
@pytest.mark.parametrize("opened", [1280, 1920])
def test_the_last_pin_matrix_column_is_never_narrower_than_its_heading(
    qtbot: Any, window: MainWindow, flatsat: Path, opened: int
) -> None:
    """Stretched to the right edge, the last column was squeezed to 114 px in a laptop-wide
    window ("ar end 1: pin labe", 138 needed); wide, it reaches the edge (opened in a wide
    window it kept its width and left a gap on the right)."""
    window.resize(opened, 728)
    window.open_file(flatsat / "W104.yml")
    QApplication.processEvents()
    window.tabs.setCurrentWidget(window.pin_matrix)
    tab = window.pin_matrix
    tab.wait()
    qtbot.waitUntil(lambda: not tab.reading, timeout=30_000)
    QApplication.processEvents()
    view, header = tab.view, tab.view.horizontalHeader()
    last = header.count() - 1
    need = max(header.sectionSizeHint(last), view.sizeHintForColumn(last))
    assert header.sectionSize(last) >= need
    right = header.sectionViewportPosition(last) + header.sectionSize(last)
    assert right >= view.viewport().width()
    for width in (1000, 1920, 1280):
        window.resize(width, 728)
        QApplication.processEvents()
        assert header.sectionSize(last) >= need, width
        right = header.sectionViewportPosition(last) + header.sectionSize(last)
        assert right >= view.viewport().width(), width  # no gap at the right edge
