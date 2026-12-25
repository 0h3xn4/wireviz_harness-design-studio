# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Visual audit 2, batches V3 to V5 (VIS2-08, VIS2-09, VIS2-10, VIS2-13, VIS2-15, VIS2-17 to
VIS2-22): fields, lists and tables that were squeezed, cut or drawn over. Each test fails before
the fix. The project is the flatsat example (EXAMPLE data)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from PySide6.QtCore import QModelIndex, QPoint, Qt
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QLineEdit,
    QStyle,
    QStyleOptionViewItem,
)

from hds.blocks import FILE_NAME
from hds.gui import strings as S
from hds.gui.add_connector_dialog import AddConnectorDialog
from hds.gui.block_dialogs import InsertSubsystemDialog
from hds.gui.block_editor import BlockEditor
from hds.gui.dialogs import fit_placeholders
from hds.gui.harness_fields import HarnessFieldForm, HarnessFieldsDialog
from hds.gui.inspector_widgets import ElidedCombo
from hds.gui.library_users import ProjectUpdateDialog
from hds.gui.main_window import MainWindow
from hds.gui.types_dialog import EntryDialog, TypesDialog
from hds.vocabulary import InterfaceType

FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def fs(tmp_path: Path) -> Path:
    folder = tmp_path / "fs"
    shutil.copytree(FLATSAT, folder)
    return folder


def _editor(folder: Path, qtbot: object) -> BlockEditor:
    window = BlockEditor(folder, lock_files=False)
    qtbot.addWidget(window)  # type: ignore[attr-defined]
    window.load()
    window.resize(1366, 768)
    window.show()
    QApplication.processEvents()
    return window


# ---- V3 ----------------------------------------------------------------------------------------
def test_the_requirement_id_field_of_several_items_takes_its_whole_row(
    fs: Path, qtbot: object
) -> None:
    """VIS2-13: the field was about 90 px wide ("such as …"), the two buttons beside it."""
    editor = _editor(fs, qtbot)
    keys = [f"block:{b.name}" for b in editor.diagram.blocks[:3]]
    editor.canvas.select(keys)
    QApplication.processEvents()
    page = editor.properties.several_page
    assert editor.properties.pages.currentWidget() is page
    field, add, remove = page.req_id, page.req_add, page.req_remove
    bottom = field.mapTo(page, QPoint(0, field.height())).y()
    assert add.mapTo(page, QPoint(0, 0)).y() >= bottom  # the buttons below the field
    assert remove.mapTo(page, QPoint(0, 0)).y() >= bottom
    assert field.width() >= page.req_box.width() - 2  # the whole width of its row
    metrics = field.fontMetrics()
    assert field.width() > metrics.horizontalAdvance(S.MULTI_REQ_PLACEHOLDER[:12])


def test_a_bend_handle_of_the_selected_link_does_not_cover_its_label(
    fs: Path, qtbot: object
) -> None:
    """VIS2-15: the handles of the selected link were drawn over its label ("W20▫"); the label
    moves off them while the link is selected and goes back after."""
    editor = _editor(fs, qtbot)
    canvas = editor.canvas
    label = next(i.id for i in editor.diagram.interfaces if i.route and i.name == "Battery line")
    key = f"interface:{label}"
    texts = [t for t in canvas.items_of(key) if type(t).__name__ == "TextItem"]
    assert texts
    before = [t.pos() for t in texts]
    canvas.select([key])
    QApplication.processEvents()
    assert canvas.bend_items
    handles = [b.sceneBoundingRect() for b in canvas.bend_items.values()]
    for text in texts:
        rect = text.sceneBoundingRect()
        assert not any(h.intersects(rect) for h in handles), text.text  # type: ignore[attr-defined]
    canvas.select([])
    assert [t.pos() for t in texts] == before


# ---- V4 ----------------------------------------------------------------------------------------
def _types(fs: Path, qtbot: object, section: str) -> TypesDialog:
    dialog = TypesDialog(fs, fs / "config")
    qtbot.addWidget(dialog)  # type: ignore[attr-defined]
    dialog.section.setCurrentIndex(dialog.section.findData(section))
    dialog.show()
    QApplication.processEvents()
    return dialog


def test_the_text_of_an_interface_type_is_not_squeezed_by_its_lines(
    fs: Path, qtbot: object
) -> None:
    """VIS2-09: a long Lines list took the room of the Text column ("po…", "dis…")."""
    dialog = _types(fs, qtbot, "interface_types")
    table = dialog.table
    metrics = table.fontMetrics()
    for row in range(table.rowCount()):
        text = table.item(row, 1).text()
        assert table.columnWidth(1) >= metrics.horizontalAdvance(text), text
        lines = table.item(row, 2).text()
        if lines:
            assert table.item(row, 2).toolTip() == lines  # the whole list as a tip
    assert table.columnWidth(2) <= metrics.averageCharWidth() * 22


def test_the_harness_kinds_show_their_own_fields(fs: Path, qtbot: object) -> None:
    """VIS2-10: the Fields column was empty on every harness kind."""
    dialog = _types(fs, qtbot, "harness_kinds")
    fields = {
        dialog.table.item(r, 0).text(): dialog.table.item(r, 6).text()
        for r in range(dialog.table.rowCount())
    }
    for kind, text in fields.items():
        want = ", ".join(f.label for f in dialog.types.fields_of_kind(kind))
        assert text == want, kind
    assert any(fields.values())


def test_the_lines_placeholder_shows_whole(qtbot: object) -> None:
    """VIS2-17: "… GND (empty: not check…" was cut."""
    form = EntryDialog(
        "interface_types", InterfaceType("can", "CAN bus", "#1f6fd1", 1.5, ()), None, None
    )
    qtbot.addWidget(form)  # type: ignore[attr-defined]
    fit_placeholders(form)
    form.show()
    QApplication.processEvents()
    field = form.lines_field
    need = field.fontMetrics().horizontalAdvance(field.placeholderText())
    assert field.width() > need


def test_the_kind_ticks_of_a_harness_field_have_air_between_them(qtbot: object) -> None:
    """VIS2-18: the ticks touched each other."""
    form = HarnessFieldForm(None, ("FM", "EM", "Flatsat", "Bench"))
    qtbot.addWidget(form)  # type: ignore[attr-defined]
    assert form.kinds.spacing() > 0


def test_the_harness_fields_table_draws_no_focus_frame(fs: Path, qtbot: object) -> None:
    """VIS2-21: the current cell was drawn like a raised button; the row that Edit acts on now
    shows as selected."""
    types = _types(fs, qtbot, "harness_kinds")
    dialog = types.show_fields()
    assert isinstance(dialog, HarnessFieldsDialog)
    qtbot.addWidget(dialog)  # type: ignore[attr-defined]
    table = dialog.table
    table.setCurrentCell(0, 0)
    dialog.fill()
    option = QStyleOptionViewItem()
    option.state |= QStyle.StateFlag.State_HasFocus
    index = table.model().index(0, 0, QModelIndex())
    table.itemDelegate().initStyleOption(option, index)  # type: ignore[attr-defined]
    assert not option.state & QStyle.StateFlag.State_HasFocus
    assert table.selectionModel().isRowSelected(0, QModelIndex())


def test_the_own_harness_fields_have_a_heading_and_the_kind_is_cut_at_the_right(
    window: MainWindow, fs: Path
) -> None:
    """VIS2-22: Serial number and Cable maker followed Harness requirements with no heading;
    the kind read "Flatsat: flatsat harnes"."""
    assert window.open_file(fs / "W101.yml")
    window.store.select([])
    QApplication.processEvents()
    rows = window.inspector.harness_rows
    assert rows is not None and rows.edits
    assert rows.heading is not None and rows.heading.text() == S.HFIELD_HEADING
    form = rows.form
    first = next(iter(rows.edits.values()))
    assert form.getWidgetPosition(rows.heading)[0] == form.getWidgetPosition(first)[0] - 1
    box = window.inspector.editors["harness_kind"]
    assert isinstance(box, ElidedCombo)
    box.resize(box.fontMetrics().averageCharWidth() * 10, box.height())
    shown = box.shown_text()
    assert shown != box.currentText() and shown.endswith("…")


# ---- V5 ----------------------------------------------------------------------------------------
def test_the_library_list_is_as_wide_as_its_entries_and_cut_at_the_right(
    window: MainWindow, fs: Path, tmp_path: Path
) -> None:
    """VIS2-08: the middle of "ADCS:J1: D-sub 9, female, …" was cut (female/male hidden)."""
    config = tmp_path / "config"
    config.mkdir()
    (config / "library.json").write_text(
        json.dumps({"folder": str(fs / "library")}), encoding="utf-8"
    )
    window.set_config_dir(config)
    window.actions_["add_connector"].trigger()
    dialog = window.dialogs["add_connector"]
    assert isinstance(dialog, AddConnectorDialog)
    combo: QComboBox = dialog.source
    assert combo.count() > 1
    view = combo.view()
    assert view.textElideMode() == Qt.TextElideMode.ElideRight
    metrics = combo.fontMetrics()
    widest = max(metrics.horizontalAdvance(combo.itemText(n)) for n in range(combo.count()))
    screen = combo.screen().availableGeometry().width() * 3 // 4
    assert view.minimumWidth() >= min(widest, screen)


def test_nothing_to_update_shows_no_empty_tables(window: MainWindow, fs: Path) -> None:
    """VIS2-19: two big empty tables, the "nothing to update" note at the bottom."""
    assert window.open_file(fs / "W101.yml")
    dialog = window.show_library()
    QApplication.processEvents()
    assert dialog is not None and dialog.library is not None
    entry = dialog.library.entries[0].name
    update = ProjectUpdateDialog(window.store, dialog.library, fs / "nowhere", entry, window)
    update.show()
    QApplication.processEvents()
    assert update.plan is not None and not update.plan.updates
    assert update.harnesses.isHidden() and update.changes.isHidden()
    assert update.outcome.text()


def test_insert_subsystem_starts_wide_enough(fs: Path, tmp_path: Path, qtbot: object) -> None:
    """VIS2-20: the window opened at its least size (480 px), Note column cut."""
    editor = _editor(fs, qtbot)
    source = tmp_path / "other" / FILE_NAME
    source.parent.mkdir()
    shutil.copy(fs / FILE_NAME, source)
    dialog = InsertSubsystemDialog(editor.diagram, editor.diagram, source, lambda _d: [], editor)
    qtbot.addWidget(dialog)  # type: ignore[attr-defined]
    screen = dialog.screen().availableGeometry().width()
    chars = dialog.fontMetrics().averageCharWidth()
    assert dialog.width() >= min(screen * 2 // 3, chars * 110) - 1
    assert dialog.width() > chars * 60


def test_no_line_edit_of_these_dialogs_cuts_its_placeholder(qtbot: object) -> None:
    form = EntryDialog("interface_types", None, None, None)
    qtbot.addWidget(form)  # type: ignore[attr-defined]
    for edit in form.findChildren(QLineEdit):
        text = edit.placeholderText()
        assert len(text) <= 60, text
