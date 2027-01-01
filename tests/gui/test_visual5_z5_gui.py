# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Visual audit 5, batch Z5: dialogs and theme.

- VIS5-05: the look-alike note of a new interface type was cut after two lines and pushed OK and
  Cancel out of their box; the line preview was a lighter rectangle in the dark theme.
- VIS5-09: the Export result named the revision but not the Sub-Version that the PDF frame prints.
- VIS5-10: the focus frame of a tree row covered the top and bottom of its text.
- VIS5-13: the Types window made small showed less than one row with blank room above the buttons.
- VIS5-14: Export window: the two paper boxes did not line up, the result did not name the overview
  PDF, the intro did not name the PDFs, and a narrow window cut the result.
- VIS5-16: a zoom by keyboard on the Harness tab kept the view centre, so the selected block left
  the view.
- VIS5-17: Export project showed an empty list and "Export 0 harnesses" while it read the folder.
- VIS5-18: the frame of a checked menu entry with an icon touched its label.

Each test fails on master before batch Z5. EXAMPLE data only (flatsat)."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import pytest
from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtGui import QColor, QCursor, QImage
from PySide6.QtWidgets import (
    QApplication,
    QDialogButtonBox,
    QLabel,
    QMenu,
    QPushButton,
    QScrollArea,
    QStyle,
    QStyleOptionViewItem,
    QTreeWidget,
    QTreeWidgetItem,
)

from hds.gui import strings as S
from hds.gui.commands import conn_id
from hds.gui.export_dialog import ExportDialog
from hds.gui.icons import icon
from hds.gui.main_window import MainWindow
from hds.gui.project_export_dialog import ProjectExportDialog
from hds.gui.theme import apply_theme, current_theme
from hds.gui.theme.tokens import FOCUS_RING
from hds.gui.types_dialog import EntryDialog, TypesDialog
from hds.vocabulary import InterfaceType

FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"
THEMES = ("light", "dark")


def _pump(times: int = 10) -> None:
    for _ in range(times):
        QApplication.processEvents()


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)
    return folder


# ---- VIS5-05 ------------------------------------------------------------------------------------
@pytest.mark.parametrize("mode", THEMES)
def test_the_look_alike_note_shows_whole_and_the_buttons_stay_in_their_box(
    qtbot: Any, qapp: QApplication, mode: str
) -> None:
    apply_theme(qapp, mode)
    try:
        power = InterfaceType("power", "power", "#c0392b", 3.5, ())
        entry = EntryDialog("interface_types", None, others=[power])
        qtbot.addWidget(entry)
        entry.show()
        _pump()
        entry.dashes_field.setText("solid")  # empty is the automatic pattern (REC-18)
        entry.colour.setText("#d03a2b")  # nearly the colour of power, solid like it
        _pump()
        note = entry.look_alike
        assert note.isVisible() and "Give it other dashes" in note.text()
        assert note.height() >= note.heightForWidth(note.width()), (note.size(), note.text())
        box = entry.findChild(QDialogButtonBox)
        assert box is not None
        for button in box.findChildren(QPushButton):
            assert box.rect().contains(button.geometry()), (button.geometry(), box.rect())
        # the preview of the line is drawn on the dialog background, not a lighter rectangle
        pic = entry.preview.pixmap().toImage()
        assert pic.pixelColor(1, 1).alpha() == 0
        # the note goes again: no blank room is kept for it
        high = entry.height()
        entry.colour.setText("#1f5fbf")
        _pump()
        assert not note.isVisible()
        assert entry.height() < high
    finally:
        apply_theme(qapp, "light")


# ---- VIS5-09 and VIS5-14 (the result after an export) -------------------------------------------
def test_the_export_result_names_the_sub_version_and_the_overview_pdf(
    window: MainWindow, flatsat: Path
) -> None:
    assert window.open_file(flatsat / "W201.yml")
    dialog = window.show_export()
    dialog.folder.edit.setText(str(flatsat / "out"))
    dialog.overview_tick.setChecked(True)
    dialog.overview_option.paper_box.setCurrentText("A4")
    dialog._open_errors = lambda: 0  # type: ignore[method-assign]
    result = dialog.export(wait=True)
    assert result is not None
    text = dialog.outcome.text()
    # the latest change of the register (SV002), as the PDF frame prints it, before the P/N
    assert "On the drawing: Revision A (2026-12-15), Sub-Version SV002, P/N W201." in text, text
    # the overview PDF: its file, its paper and its pages
    assert "W201.overview.pdf" in text and "A4" in text and "1 page" in text, text


def test_the_drawing_line_is_unchanged_without_a_change_register() -> None:
    from hds.gui.export_dialog import drawing_line

    line = "Revision A (2026-12-15), P/N W201"
    assert drawing_line(line, None) == line
    assert drawing_line(line, "SV002") == "Revision A (2026-12-15), Sub-Version SV002, P/N W201"
    assert drawing_line("Revision B", "SV003") == "Revision B, Sub-Version SV003"


# ---- VIS5-10 ------------------------------------------------------------------------------------
def _text_rect(tree: QTreeWidget, focus: bool) -> QRect:
    opt = QStyleOptionViewItem()
    index = tree.model().index(0, 0)
    opt.rect = tree.visualRect(index)
    opt.index = index
    opt.text = index.data()
    opt.features |= QStyleOptionViewItem.ViewItemFeature.HasDisplay
    if focus:
        opt.state |= QStyle.StateFlag.State_HasFocus
    return QRect(tree.style().subElementRect(QStyle.SubElement.SE_ItemViewItemText, opt, tree))


def test_the_focus_frame_of_a_tree_row_leaves_its_text_whole(qtbot: Any) -> None:
    tree = QTreeWidget()
    tree.setHeaderHidden(True)
    qtbot.addWidget(tree)
    first = QTreeWidgetItem(["Findings (0)"])
    tree.addTopLevelItem(first)
    tree.addTopLevelItem(QTreeWidgetItem(["Errors (2)"]))
    tree.show()
    tree.setFocus()
    tree.setCurrentItem(first)
    _pump()
    row = tree.visualItemRect(first)
    focused = _text_rect(tree, True)
    assert focused.height() >= tree.fontMetrics().height(), (focused, row)
    assert focused == _text_rect(tree, False)  # the frame takes no room from the text
    # the text lies inside the frame (the ring width from the top and the bottom of the row)
    assert focused.top() >= row.top() + FOCUS_RING and focused.bottom() <= row.bottom() - FOCUS_RING


# ---- VIS5-13 ------------------------------------------------------------------------------------
def test_the_small_types_window_shows_three_rows_and_no_blank_above_the_buttons(
    qtbot: Any, flatsat: Path
) -> None:
    dialog = TypesDialog(flatsat, flatsat / "config")
    qtbot.addWidget(dialog)
    dialog.present()
    dialog.resize(560, 1)  # as small as the window goes
    _pump()
    table = dialog.table
    assert table.rowCount() >= 3
    seen = [
        r
        for r in range(table.rowCount())
        if table.rowViewportPosition(r) >= 0
        and table.rowViewportPosition(r) + table.rowHeight(r) <= table.viewport().height()
    ]
    assert len(seen) >= 3, (seen, dialog.size(), table.viewport().height())
    # the outcome line is empty: the table reaches down to the buttons
    buttons = dialog.add_button.mapTo(dialog, dialog.add_button.rect().topLeft()).y()
    assert buttons - table.geometry().bottom() <= dialog.box.spacing() + 2
    dialog.close()


# ---- VIS5-14 ------------------------------------------------------------------------------------
def test_the_paper_boxes_line_up_and_the_intro_names_the_pdfs(qtbot: Any, store: Any) -> None:
    dialog = ExportDialog(store)
    qtbot.addWidget(dialog)
    dialog.present()
    _pump()

    def left(option: Any) -> int:
        return option.paper_box.mapTo(dialog, QPoint(0, 0)).x()

    assert left(dialog.pdf_option) == left(dialog.overview_option)
    texts = " ".join(label.text() for label in dialog.findChildren(QLabel) if label.isVisible())
    assert "PDF" in S.EXPORT_TEXT and "PDF" in texts


def test_the_project_export_paper_boxes_line_up(qtbot: Any, store: Any) -> None:
    dialog = ProjectExportDialog(store)
    qtbot.addWidget(dialog)
    dialog.present()
    _pump()
    pdf, overview = dialog.pdf_option.paper_box, dialog.overview_option.paper_box
    assert pdf.mapTo(dialog, QPoint(0, 0)).x() == overview.mapTo(dialog, QPoint(0, 0)).x()


def test_a_narrow_export_window_keeps_the_whole_result_in_reach(qtbot: Any, store: Any) -> None:
    dialog = ExportDialog(store)
    qtbot.addWidget(dialog)
    dialog.present()
    _pump()
    dialog._show(
        [
            "Exported 9 outputs and the provenance file to /tmp/EXAMPLE/flatsat/out/W201.",
            "Design rules: no open error.",
            "On the drawing: Revision A (2026-12-15), Sub-Version SV002, P/N W201.",
            "PDF for print: W201.pdf, A3 landscape, 1 page, smallest text 2.1 mm. Print it at "
            "100 % (actual size).",
            "Connection overview: W201.overview.pdf, A4, 1 page.",
        ]
    )
    dialog.state.setText(
        "The 9 outputs in this folder are current.\n"
        "The last export of W201 went to out (0 written results)."
    )
    _pump()  # the window grew to its texts; then the person makes it narrow and low
    dialog.resize(520, 380)
    _pump()
    label = dialog.outcome
    # the result is whole (it scrolls when the window is too low for it)
    assert label.height() >= label.heightForWidth(label.width()), (label.size(), dialog.size())
    area = label.parentWidget().parentWidget() if label.parentWidget() else None
    assert isinstance(area, QScrollArea)
    view = area.viewport()
    if label.height() > view.height():  # a scroll bar brings the rest into view
        assert area.verticalScrollBar().maximum() > 0
    # the area lies inside the window, above the buttons
    bottom = area.mapTo(dialog, QPoint(0, area.height())).y()
    assert bottom <= dialog.export_button.mapTo(dialog, QPoint(0, 0)).y()


# ---- VIS5-16 ------------------------------------------------------------------------------------
def _mouse_away(canvas: Any) -> None:
    """The mouse away from the canvas, as after keyboard work. An X server (xcb) puts its pointer
    where it was, often over the window: move it beside the window when the screen has room
    there; else (a window as big as the screen, off screen) Qt only forgets that it was over."""
    window = canvas.window().frameGeometry()
    screen = canvas.screen().geometry()
    for spot in (window.bottomRight() + QPoint(8, 8), window.topRight() + QPoint(8, 0)):
        if screen.contains(spot):
            QCursor.setPos(spot)
            break
    _pump()
    canvas.viewport().setAttribute(Qt.WidgetAttribute.WA_UnderMouse, False)


def test_a_keyboard_zoom_keeps_the_selected_block_in_view(
    window: MainWindow, flatsat: Path
) -> None:
    assert window.open_file(flatsat / "W201.yml")
    window.tabs.setCurrentWidget(window.harness_page)
    canvas = window.canvas
    _pump()
    canvas.fit()
    _pump()
    _mouse_away(canvas)  # as after keyboard work
    assert not canvas.viewport().underMouse()
    centre = canvas.mapToScene(canvas.viewport().rect().center())
    # the block farthest from the centre of the view (PCDU_J7 in the audit)
    far = max(
        canvas.blocks,
        key=lambda cid: (canvas.block(cid).sceneBoundingRect().center() - centre).manhattanLength(),
    )
    window.store.select([conn_id(far)])
    _pump()
    for _ in range(5):
        canvas.zoom_in()
    _pump()
    view = canvas.mapToScene(canvas.viewport().rect()).boundingRect()
    block = canvas.block(far).sceneBoundingRect()
    assert view.contains(block.center()), (far, view, block)
    if block.width() <= view.width() and block.height() <= view.height():
        assert view.contains(block), (far, view, block)


# ---- VIS5-17 ------------------------------------------------------------------------------------
def test_export_project_says_that_it_reads_the_folder(
    window: MainWindow, flatsat: Path, qtbot: Any
) -> None:
    assert window.open_file(flatsat / "W201.yml")
    dialog = window.show_export_project()
    _pump(2)  # the list is not there yet: the folder is read after a pause in the typing
    assert dialog.table.rowCount() == 0
    assert dialog.outcome.isVisible()
    assert dialog.outcome.text().startswith("Reading the harnesses of"), dialog.outcome.text()
    assert dialog.export_button.text() == S.PEXP_EXPORT_NO_LIST
    assert "0" not in dialog.export_button.text()
    qtbot.waitUntil(lambda: dialog.listing is not None and not dialog.busy, timeout=60_000)
    _pump()
    assert dialog.table.rowCount() > 0
    n = len(dialog.chosen())
    assert dialog.export_button.text() == S.PEXP_EXPORT.format(n=n, es="" if n == 1 else "es")
    dialog.close()


# ---- VIS5-18 ------------------------------------------------------------------------------------
def _row(menu: QMenu, action: Any) -> QImage:
    menu.popup(QPoint(40, 40))
    _pump()
    image = menu.grab(menu.actionGeometry(action)).toImage()
    menu.hide()
    _pump()
    return image


def _far(a: QColor, b: QColor) -> int:
    return abs(a.red() - b.red()) + abs(a.green() - b.green()) + abs(a.blue() - b.blue())


@pytest.mark.parametrize("mode", THEMES)
def test_the_frame_of_a_checked_menu_entry_leaves_room_before_its_label(
    qtbot: Any, qapp: QApplication, mode: str
) -> None:
    apply_theme(qapp, mode)
    try:
        menu = QMenu()
        qtbot.addWidget(menu)
        action = menu.addAction(icon("overview"), "Connection overview")
        action.setCheckable(True)
        action.setChecked(True)
        image = _row(menu, action)
        theme = current_theme()
        accent, text, back = (theme.color(k) for k in ("accent", "text.primary", "bg.raised"))
        w, h = image.width(), image.height()
        frame = [
            x
            for x in range(w)
            if sum(_far(image.pixelColor(x, y), accent) < 60 for y in range(h)) >= h // 3
        ]
        assert frame, "no frame round the icon"
        right = max(frame)

        def ink(c: QColor) -> bool:  # a pixel of the label: nearer the text than the rest
            return _far(c, text) < _far(c, back) and _far(c, text) < _far(c, accent)

        first = next(
            x for x in range(right + 1, w) if any(ink(image.pixelColor(x, y)) for y in range(h))
        )
        assert first - right - 1 >= FOCUS_RING + 2, (right, first)
    finally:
        apply_theme(qapp, "light")
