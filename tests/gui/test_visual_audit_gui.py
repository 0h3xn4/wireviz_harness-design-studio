# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The fixes of the visual audit of the Workbench (VIS-xx in the audit report): every arrow,
tick and line of text shows, nothing is cut off or drawn over something else. Each test failed
before its fix."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from PySide6.QtCore import QPoint, QSize, Qt
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QComboBox,
    QFormLayout,
    QSpinBox,
    QTreeWidget,
    QTreeWidgetItem,
    QWidget,
)

from hds.gui import strings as S
from hds.gui.app import START_MOST, START_SHARE, start_size
from hds.gui.commands import DocStore, wire_id
from hds.gui.edit_dialogs import ConnectDialog, ExampleDialog, FindDialog
from hds.gui.export_dialog import ExportDialog
from hds.gui.harness_canvas_items import WireItem
from hds.gui.inspector_widgets import ElidedButton
from hds.gui.main_window import MainWindow
from hds.gui.standards_dialog import SaveForm, StandardsDialog
from hds.gui.start_card import StartCard
from hds.gui.theme import current_theme
from hds.gui.theme.qss import stylesheet
from hds.gui.types_dialog import TypesDialog
from hds.gui.wires_table import WiresTable

EXAMPLES = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples"


def _pump() -> None:
    for _ in range(5):
        QApplication.processEvents()


def _count(image: QImage, rect: tuple[int, int, int, int], near: QColor, tol: int = 60) -> int:
    """The pixels of `image` in `rect` (x, y, w, h) whose colour is within `tol` of `near`."""
    x0, y0, w, h = rect
    n = 0
    for x in range(max(0, x0), min(image.width(), x0 + w)):
        for y in range(max(0, y0), min(image.height(), y0 + h)):
            c = image.pixelColor(x, y)
            diff = abs(c.red() - near.red()) + abs(c.green() - near.green())
            if diff + abs(c.blue() - near.blue()) < tol:
                n += 1
    return n


def _copy_example(tmp_path: Path, name: str) -> Path:
    for f in EXAMPLES.glob(name.replace(".yml", ".*")):
        shutil.copy(f, tmp_path / f.name)
    return tmp_path / name


# ---- theme --------------------------------------------------------------------------------------
def test_spin_box_shows_its_step_arrows(qtbot: object) -> None:
    """VIS-08: the arrows are the chevrons of the package, drawn in buttons 20 px wide (they were
    drawn in a 5 px rect and hardly showed)."""
    sheet = stylesheet()
    assert "chevron-up.svg" in sheet and "chevron-down.svg" in sheet
    box = QSpinBox()
    qtbot.addWidget(box)  # type: ignore[attr-defined]
    box.resize(160, 32)
    box.show()
    _pump()
    image = box.grab().toImage()
    grey = QColor("#838B95")  # the colour of the chevrons
    right = (image.width() - 20, 0, 18, image.height())
    assert _count(image, right, grey, tol=90) >= 6  # 0 before the fix


def test_combo_box_draws_its_chevron_without_a_square_edge(qtbot: object) -> None:
    """VIS-12: the drop-down has no border of its own inside the round frame."""
    sheet = stylesheet()
    assert "QComboBox::drop-down" in sheet and "QComboBox::down-arrow" in sheet
    box = QComboBox()
    qtbot.addWidget(box)  # type: ignore[attr-defined]
    box.addItems(["All models", "FM"])
    box.resize(200, 32)
    box.show()
    _pump()
    image = box.grab().toImage()
    # the column 21 px from the right (where the edge of the drop-down was) is the field colour
    # in the middle third of the box
    field = current_theme().color("bg.surface")
    column = (image.width() - 22, image.height() // 3, 1, image.height() // 3)
    assert _count(image, column, field, tol=30) == image.height() // 3


def test_a_ticked_box_in_a_list_is_filled_with_the_accent(qtbot: object) -> None:
    """VIS-13: a list's style sheet palette made a ticked box pale (selection colour)."""
    tree = QTreeWidget()
    qtbot.addWidget(tree)  # type: ignore[attr-defined]
    tree.setHeaderLabels(["Connector"])
    item = QTreeWidgetItem(["J1"])
    item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
    item.setCheckState(0, Qt.CheckState.Checked)
    tree.addTopLevelItem(item)
    tree.resize(200, 120)
    tree.show()
    _pump()
    rect = tree.visualItemRect(item)
    image = tree.viewport().grab().toImage()
    accent = current_theme().color("accent")
    assert _count(image, (0, rect.y(), 40, rect.height()), accent) >= 30


# ---- dialogs ------------------------------------------------------------------------------------
def test_the_export_result_shows_all_its_lines(qtbot: object) -> None:
    """VIS-06: the folder state appeared after the result and the dialog did not grow."""
    dialog = ExportDialog(DocStore())
    qtbot.addWidget(dialog)  # type: ignore[attr-defined]
    dialog.present()
    _pump()
    dialog._show(
        [
            "Exported 7 outputs and the provenance file to /tmp/a/folder/out.",
            "Wrote the harness file W001.yml into the folder.",
            "Design rules: 1 open error(s). Read the rule report before you hand over.",
            "No revision: the drawing shows none. Add one under Revisions in the Inspector.",
        ]
    )
    dialog.state.setText("The 7 outputs in this folder are current.")
    dialog.state.setVisible(True)
    _pump()
    label = dialog.outcome
    assert label.height() >= label.heightForWidth(label.width())


def test_a_folder_field_has_room_for_a_path(qtbot: object) -> None:
    """VIS-16: the folder field of Export showed about 20 characters."""
    dialog = ExportDialog(DocStore())
    qtbot.addWidget(dialog)  # type: ignore[attr-defined]
    dialog.present()
    _pump()
    edit = dialog.folder.edit
    assert edit.width() >= edit.fontMetrics().averageCharWidth() * 40


@pytest.mark.parametrize("which", ["find", "save_form"])
def test_placeholders_show_whole(which: str, qtbot: object) -> None:
    """VIS-16: the hints of Find and of the Version field of a standard were cut off."""
    dialog: QWidget = FindDialog(DocStore()) if which == "find" else SaveForm()
    qtbot.addWidget(dialog)  # type: ignore[attr-defined]
    dialog.show()
    _pump()
    edit = dialog.text if which == "find" else dialog.version  # type: ignore[attr-defined]
    text = edit.placeholderText()
    assert text
    assert edit.width() >= edit.fontMetrics().horizontalAdvance(text) + 16


def test_the_example_list_wraps_instead_of_scrolling_sideways(qtbot: object) -> None:
    """VIS-17."""
    dialog = ExampleDialog(lambda _p, _c: True)
    qtbot.addWidget(dialog)  # type: ignore[attr-defined]
    dialog.present()
    _pump()
    assert dialog.list.wordWrap()
    assert not dialog.list.horizontalScrollBar().isVisible()


def test_connect_by_signal_names_shows_every_column(qtbot: object) -> None:
    """VIS-18: the last column was cut, with a sideways scroll bar on the empty table."""
    store = DocStore()
    store.apply("set-up", lambda d: (d.add_connector("P1", "1-2"), d.add_connector("P2", "1-2")))
    dialog = ConnectDialog(store, "P1", "P2")
    qtbot.addWidget(dialog)  # type: ignore[attr-defined]
    dialog.present()
    _pump()
    header = dialog.tree.header()
    assert header.length() <= dialog.tree.viewport().width() + 1
    assert not dialog.tree.horizontalScrollBar().isVisible()


def test_types_and_standards_tables_fill_the_window(tmp_path: Path, qtbot: object) -> None:
    """VIS-14: the columns stopped short of the right edge of the window."""
    types = TypesDialog(tmp_path, tmp_path / "config")
    standards = StandardsDialog(lambda: None)
    for dialog in (types, standards):
        qtbot.addWidget(dialog)  # type: ignore[attr-defined]
        dialog.present()
        _pump()
        table = dialog.table
        assert table.horizontalHeader().length() >= table.viewport().width() - 1
    # the last column takes the rest; Text keeps its contents' width (VIS2-09)
    assert types.table.horizontalHeader().stretchLastSection()


def test_types_table_shows_each_colour_as_a_swatch(tmp_path: Path, qtbot: object) -> None:
    dialog = TypesDialog(tmp_path, tmp_path / "config")
    qtbot.addWidget(dialog)  # type: ignore[attr-defined]
    item = dialog.table.item(0, 3)
    assert item is not None and item.text().startswith("#")
    assert QColor(item.data(Qt.ItemDataRole.DecorationRole)).name() == item.text().lower()


# ---- main window --------------------------------------------------------------------------------
def test_inspector_fields_have_room_and_show_the_start(tmp_path: Path, qtbot: object) -> None:
    """VIS-11: the longest label made the fields 84 px wide; a long value showed its end."""
    window = MainWindow()
    qtbot.addWidget(window)  # type: ignore[attr-defined]
    window.resize(1280, 736)
    window.show()
    window.ask_unsaved = lambda: "discard"  # type: ignore[method-assign]
    assert window.open_file(_copy_example(tmp_path, "signal_pair.yml"))
    for selection in ([], ["conn:J1"]):
        window.store.select(selection)
        _pump()
        for key, editor in window.inspector.editors.items():
            if editor.isVisible() and not editor.inherits("QCheckBox"):
                assert editor.width() >= 150, (selection, key, editor.width())
    window.store.select([])
    _pump()
    title = window.inspector.editors["title"]
    assert title.text() and title.cursorPosition() == 0  # type: ignore[union-attr]


def test_wires_tab_fits_its_columns_to_the_opened_harness(qtbot: object) -> None:
    """VIS-15: only the empty table was fitted, so long names were cut ("CONNECT…")."""
    store = DocStore()
    table = WiresTable(store)
    qtbot.addWidget(table)  # type: ignore[attr-defined]
    table.resize(1000, 400)
    table.show()
    name = "CONNECTOR_OF_THE_OBC_J1"

    def edit(d: object) -> None:
        d.add_connector(name, "1-2")  # type: ignore[attr-defined]
        d.add_connector("J2", "1-2")  # type: ignore[attr-defined]
        d.add_wire((name, "1"), ("J2", "1"), cable="W1")  # type: ignore[attr-defined]

    store.apply("set-up", edit)
    _pump()
    header = table.view.horizontalHeader()
    text = f"{name}:1"
    assert header.sectionSize(0) >= table.view.fontMetrics().horizontalAdvance(text)


def test_new_wire_hint_names_a_pin_of_the_harness(qtbot: object) -> None:
    """VIS-24: the hint said J1:1 also in a harness of P1 and P2."""
    store = DocStore()
    table = WiresTable(store)
    qtbot.addWidget(table)  # type: ignore[attr-defined]
    assert table.model.data(table.model.index(0, 0)) == "new wire: J1:1"
    store.apply("set-up", lambda d: d.add_connector("P1", "1-2"))
    assert table.model.data(table.model.index(0, 0)) == "new wire: P1:1"


def test_singular_counts() -> None:
    """VIS-24: "1 devices.", "1 entries.", "1 more copies"."""
    assert S.ONE_DEVICE == "1 device." and S.ONE_ENTRY == "1 entry."
    assert S.KEPT_ONE_MORE == "; 1 more copy"


def test_the_cable_tag_stays_off_the_connectors(tmp_path: Path, qtbot: object) -> None:
    """VIS-09: in splice_ground the tag W1 sat on J2 and hid its pin label GND."""
    window = MainWindow()
    qtbot.addWidget(window)  # type: ignore[attr-defined]
    window.resize(1280, 736)
    window.show()
    window.ask_unsaved = lambda: "discard"  # type: ignore[method-assign]
    assert window.open_file(_copy_example(tmp_path, "splice_ground.yml"))
    _pump()
    canvas = window.canvas
    assert canvas.cable_labels

    def check() -> None:
        for tag in canvas.cable_labels.values():
            box = tag.sceneBoundingRect()
            for cid, block in canvas.blocks.items():
                assert not box.intersects(block.sceneBoundingRect()), cid

    check()
    # the gap between the blocks narrower than the tag (other fonts, Windows): above them
    blocks = sorted(canvas.blocks.values(), key=lambda b: b.sceneBoundingRect().left())
    for left, right in zip(blocks, blocks[1:], strict=False):
        gap = right.sceneBoundingRect().left() - left.sceneBoundingRect().right()
        right.moveBy(-gap + 4, 0)
    canvas._place_cable_labels()
    check()


def test_the_canvas_shows_no_scroll_bars(qtbot: object) -> None:
    """VIS-22: the 200 000 px scene showed bars with a tiny thumb also when all fits."""
    window = MainWindow()
    qtbot.addWidget(window)  # type: ignore[attr-defined]
    off = Qt.ScrollBarPolicy.ScrollBarAlwaysOff
    assert window.canvas.horizontalScrollBarPolicy() == off
    assert window.canvas.verticalScrollBarPolicy() == off


def test_a_selected_wire_has_an_accent_band(tmp_path: Path, qtbot: object) -> None:
    """VIS-23: a selected wire had only a thin dashed outline (hard to see on a WH wire)."""
    window = MainWindow()
    qtbot.addWidget(window)  # type: ignore[attr-defined]
    window.resize(1000, 600)
    window.show()
    window.ask_unsaved = lambda: "discard"  # type: ignore[method-assign]
    assert window.open_file(_copy_example(tmp_path, "power_lead.yml"))
    window.canvas.fit()
    _pump()
    item = next(i for i in window.canvas.scene().items() if isinstance(i, WireItem))
    window.store.select([wire_id(item.cable, item.wire)])
    _pump()
    middle = window.canvas.mapFromScene(item.path().pointAtPercent(0.5))
    image = window.canvas.viewport().grab().toImage()
    accent = current_theme().color("accent")
    background = current_theme().color("bg.canvas")
    halo = QColor(
        (accent.red() * 70 + background.red() * 185) // 255,
        (accent.green() * 70 + background.green() * 185) // 255,
        (accent.blue() * 70 + background.blue() * 185) // 255,
    )
    near = (middle.x() - 10, middle.y() - 8, 20, 16)
    assert _count(image, near, halo, tol=40) >= 10


def test_the_window_fits_a_small_laptop_screen(qtbot: object) -> None:
    """VIS-19: 1280 x 800 was taller than a 1366 x 768 screen."""
    window = MainWindow()
    qtbot.addWidget(window)  # type: ignore[attr-defined]
    screen = window.screen()
    assert screen is not None
    room = screen.availableGeometry()
    size = start_size(window, 1280, 800)
    assert size.width() <= room.width() and size.height() <= room.height() - 40
    # a larger screen: 80 % of it, up to 1800 x 1100 (VIS10-22)
    wide = max(1280, min(START_MOST[0], int(room.width() * START_SHARE)))
    high = max(800, min(START_MOST[1], int(room.height() * START_SHARE)))
    assert size == QSize(min(wide, room.width()), min(high, room.height() - 40))


def test_the_recent_list_is_as_wide_as_its_paths(tmp_path: Path, qtbot: object) -> None:
    """VIS-10: the list was 256 px wide and its sideways bar covered the last row."""
    card = StartCard()
    qtbot.addWidget(card)  # type: ignore[attr-defined]
    card.resize(900, 700)
    card.show()
    deep = tmp_path / "a_project_folder_with_a_long_name" / "harnesses"
    files = [deep / "W001.yml", deep / "W002.yml"]
    card.set_recent(files)
    _pump()
    lst = card.recent_list
    assert lst.width() > 256
    assert lst.horizontalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAlwaysOff
    assert lst.visualItemRect(lst.item(1)).bottom() <= lst.viewport().height()
    assert lst.indexAt(QPoint(5, lst.visualItemRect(lst.item(1)).center().y())).row() == 1


def test_inspector_buttons_and_check_boxes_take_rows_of_their_own(
    tmp_path: Path, qtbot: object
) -> None:
    """VIS-11 follow-up: with short labels the field column got so narrow at the panel's
    minimum that "Pin table…" (Windows, 150 %) and "Shared by design" (200 %) were cut. Beside
    an empty label they needed the label column too; on a row of their own they do not."""
    from test_dialogs_layout import NAME, _clipped, _window

    for selection in (f"conn:{NAME}", f"pin:{NAME}:1", "conn:S1"):
        folder = tmp_path / selection.replace(":", "_")
        folder.mkdir()
        window = _window(folder, selection)
        qtbot.addWidget(window)  # type: ignore[attr-defined]
        form = window.inspector.scroll_area.widget().layout()
        assert isinstance(form, QFormLayout)
        beside = []
        for button in window.inspector.scroll_area.widget().findChildren(QAbstractButton):
            _row, role = form.getWidgetPosition(button)
            if role == QFormLayout.ItemRole.FieldRole and not isinstance(button, ElidedButton):
                beside.append(button.text())
        assert not beside, (selection, beside)
        assert not _clipped(window.inspector), (selection, _clipped(window.inspector))
        window.close()
