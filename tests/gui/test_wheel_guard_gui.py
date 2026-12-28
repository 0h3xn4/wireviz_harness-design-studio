# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The mouse wheel scrolls and never changes a value (AIT-01, HF10-01; `hds.gui.wheel_guard`).

User task: reach a field low in the Inspector (Pigtail lead length, Plan side, Notes) with the
mouse wheel, the normal way on a 1080 px screen. Likely human error: none needed; the pointer
rests wherever the panel puts a box. Consequence before the fix: one notch turned a connector
from socket to plug, gave a wire another part number and changed the length reference, the plan
side, the template and the sheet size, and the next Ctrl+S wrote it. EXAMPLE data only."""

from __future__ import annotations

import shutil
from collections.abc import Iterator
from pathlib import Path

import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QStandardItemModel, QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QAbstractItemView,
    QAbstractSlider,
    QAbstractSpinBox,
    QApplication,
    QComboBox,
    QDateEdit,
    QDial,
    QDoubleSpinBox,
    QScrollArea,
    QScrollBar,
    QSlider,
    QSpinBox,
    QStyleOptionViewItem,
    QVBoxLayout,
    QWidget,
)
from pytestqt.qtbot import QtBot

from hds.example_copy import EXAMPLES
from hds.gui.block_dialogs import CopiesDialog
from hds.gui.block_editor import BlockEditor
from hds.gui.edit_dialogs import JointDialog
from hds.gui.inspector_widgets import ChoiceDelegate
from hds.gui.main_window import MainWindow
from hds.gui.proposal_dialog import ProposeDialog
from hds.gui.wheel_guard import is_guarded, is_guarded_kind


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    root = tmp_path / "flatsat"
    shutil.copytree(EXAMPLES / "flatsat", root)
    return root


def _wheel(widget: QWidget, notches: int) -> bool:
    """One wheel event of `notches` notches (negative: down) over the middle of `widget`, as the
    mouse sends it; True when the widget took it (False: Qt hands it to the widget under it)."""
    pos = QPointF(widget.width() / 2, widget.height() / 2)
    event = QWheelEvent(
        pos,
        widget.mapToGlobal(pos),
        QPoint(0, 0),
        QPoint(0, 120 * notches),
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
        Qt.ScrollPhase.NoScrollPhase,
        False,
    )
    QApplication.sendEvent(widget, event)
    QApplication.processEvents()
    return event.isAccepted()


def _value(widget: QWidget) -> object:
    if isinstance(widget, QComboBox):
        return (widget.currentIndex(), widget.currentText())
    if isinstance(widget, QAbstractSpinBox):
        return widget.text()
    if isinstance(widget, QAbstractSlider):
        return widget.value()
    raise AssertionError(widget)


def _controls(root: QWidget | None = None) -> list[QWidget]:
    """The visible, enabled controls under `root` (or of every window) that a wheel would
    change."""
    widgets = root.findChildren(QWidget) if root is not None else QApplication.allWidgets()
    return [w for w in widgets if is_guarded_kind(w) and w.isVisible() and w.isEnabled()]


def _assert_wheel_changes_nothing(widget: QWidget, *, focused: bool = False) -> None:
    """Down and up, with the box closed: the value stays and the event goes on to the panel."""
    name = widget.objectName() or widget.accessibleName() or type(widget).__name__
    if focused:
        widget.setFocus()
    before = _value(widget)
    for notches in (-1, -1, 1, 3):
        taken = _wheel(widget, notches)
        assert _value(widget) == before, f"{name}: the wheel changed {before!r}"
        assert not taken, f"{name}: the wheel was taken by the box"
    assert is_guarded(widget), name
    assert widget.focusPolicy() != Qt.FocusPolicy.WheelFocus, name  # no focus from the wheel


def _inspector_case(window: MainWindow, folder: Path, yml: str, select: str | None) -> list[str]:
    """Open `yml`, select `select` and roll the wheel over every box of the Inspector; the file
    stays saved. The names of the boxes rolled over."""
    assert window.open_file(folder / yml, confirmed=True)
    QApplication.processEvents()
    window.store.select([select] if select else [])
    QApplication.processEvents()
    assert window.store.is_saved
    names = []
    for focused in (False, True):
        boxes = _controls(window.inspector)
        assert boxes
        for box in boxes:
            _assert_wheel_changes_nothing(box, focused=focused)
            names.append(box.objectName())
            assert window.store.is_saved, f"{box.objectName()}: the harness became unsaved"
    return names


def test_the_wheel_over_a_connector_box_of_the_inspector_changes_nothing(
    window: MainWindow, flatsat: Path
) -> None:
    """Fails before the fix: one notch turned length_to rear -> face, the Part FS-MD09-F ->
    FS-MD09-M and the plan side 'not given' -> near (AIT-01)."""
    names = _inspector_case(window, flatsat, "W104.yml", "conn:ADCS_J2")
    for name in ("inspector_length_to", "inspector_part_id", "inspector_plan_side"):
        assert name in names


def test_the_wheel_over_a_wire_box_of_the_inspector_changes_nothing(
    window: MainWindow, flatsat: Path
) -> None:
    """Fails before the fix: one notch gave wire W1:2 the Part FS-W20 instead of FS-W18."""
    assert "inspector_part_id" in _inspector_case(window, flatsat, "W203.yml", "wire:W1:2")


def test_the_wheel_over_a_harness_box_of_the_inspector_changes_nothing(
    window: MainWindow, flatsat: Path
) -> None:
    """Fails before the fix: one notch changed the template din-6771 -> simple and the sheet
    size A3 -> A2."""
    names = _inspector_case(window, flatsat, "W201.yml", None)
    for name in ("inspector_template_name", "inspector_template_sheetsize"):
        assert name in names


def test_the_wheel_over_a_box_of_the_system_tab_changes_nothing(
    window: MainWindow, flatsat: Path
) -> None:
    """The Type box of a block or a link (HF6-09) changed with the focus; now it never does,
    and neither does any other box of the Properties."""
    assert window.open_project(flatsat)
    editor = window.system.editor
    assert editor is not None
    window.tabs.setCurrentWidget(window.system)
    QApplication.processEvents()
    diagram = editor.diagram.to_dict()
    for selected in (["block:OBC"], ["interface:IF-3"], ["block:OBC", "block:PCDU"]):
        editor.canvas.select(selected)
        QApplication.processEvents()
        boxes = _controls(editor.properties)
        assert boxes, selected
        for box in boxes:
            _assert_wheel_changes_nothing(box)
            _assert_wheel_changes_nothing(box, focused=True)
    assert editor.diagram.to_dict() == diagram


@pytest.fixture
def windows_open(window: MainWindow, flatsat: Path) -> Iterator[MainWindow]:
    """The project with W104 open and every window with boxes shown, a table cell editor too."""
    assert window.open_project(flatsat)
    assert window.open_file(flatsat / "W104.yml", confirmed=True)
    window.store.select(["conn:ADCS_J2"])
    for show in (
        window.show_export,
        window.show_export_project,
        window.show_config,
        window.show_types,
        window.show_change_register,
        window.show_library,
        window.show_devices,
        window.show_requirements,
        window.show_project_report,
        window.show_retest,
        window.show_standards,
    ):
        show()
        QApplication.processEvents()
    for view in QApplication.allWidgets():  # one cell editor of each table that has one
        if not (isinstance(view, QAbstractItemView) and view.isVisible()):
            continue
        model = view.model()
        if model is None or model.rowCount() == 0:
            continue
        editable = [
            model.index(0, col)
            for col in range(model.columnCount())
            if model.flags(model.index(0, col)) & Qt.ItemFlag.ItemIsEditable
        ]
        if editable:
            view.setCurrentIndex(editable[0])
            view.edit(editable[0])
            QApplication.processEvents()
    yield window
    for dialog in list(window.dialogs.values()):
        if dialog is not None:
            dialog.close()


def test_the_wheel_changes_no_box_of_any_window(windows_open: MainWindow) -> None:
    """Every drop-down, number field and cell editor of every window shown has the guard; one
    left out (a box of its own style, a control kind not in `GUARDED`) fails here. The Export
    paper box, the Types window and the Change register cells were not covered by AIT-01."""
    boxes = _controls()
    windows = {b.window().windowTitle() for b in boxes}
    names = {b.objectName() for b in boxes}
    # how many show differs by platform (11 on Windows, 13 on Linux): the known ones must be there
    assert {"inspector_length_to", "inspector_part_id", "export_pdf_paper"} <= names, names
    assert len(windows) >= 4, windows
    for box in boxes:
        _assert_wheel_changes_nothing(box)
    assert windows_open.store.is_saved


def test_the_wheel_changes_no_number_field_and_no_cell_choice(
    windows_open: MainWindow, flatsat: Path, qtbot: QtBot
) -> None:
    """The number fields (joint inputs and outputs, copies, library quantity, most plugs of
    Propose harnesses) and the choice box of a table cell (the accessory multiplier)."""
    shown: list[QWidget] = [JointDialog(lambda _i, _o: None)]
    blocks = BlockEditor(flatsat, lock_files=False)
    qtbot.addWidget(blocks)
    blocks.load()
    blocks.read_harnesses()
    shown.append(CopiesDialog(blocks.diagram, "OBC"))
    facts = blocks.proposal_facts()
    assert facts is not None
    shown.append(ProposeDialog(flatsat, blocks.diagram, facts, ["Flatsat"], "Flatsat"))
    library = windows_open.show_library()
    shown.append(library)
    host = QWidget()
    lay = QVBoxLayout(host)
    delegate = ChoiceDelegate(("pincount", "length"))
    model = QStandardItemModel(1, 1)
    editor = delegate.createEditor(host, QStyleOptionViewItem(), model.index(0, 0))
    assert isinstance(editor, QComboBox)
    lay.addWidget(editor)
    shown.append(host)
    for widget in shown:
        qtbot.addWidget(widget)
        widget.show()
    QApplication.processEvents()
    spins = [s for w in shown for s in _controls(w) if isinstance(s, QAbstractSpinBox)]
    assert len(spins) >= 4, spins
    assert is_guarded(library.quantity)  # enabled once a part is chosen
    for control in [*spins, editor]:
        _assert_wheel_changes_nothing(control)
        _assert_wheel_changes_nothing(control, focused=True)
    assert windows_open.store.is_saved


def test_a_new_box_of_any_kind_is_guarded_without_a_call(qtbot: object) -> None:
    """A control made later, in any window, gets the guard from the style; a scroll bar does
    not (its wheel is scrolling)."""
    page = QWidget()
    lay = QVBoxLayout(page)
    controls: list[QWidget] = []
    for kind in (QComboBox, QSpinBox, QDoubleSpinBox, QDateEdit, QSlider, QDial):
        control = kind()
        if isinstance(control, QComboBox):
            control.addItems(["socket", "plug", "free"])
            control.setEditable(kind is QComboBox and not controls)
        lay.addWidget(control)
        controls.append(control)
    bar = QScrollBar()
    lay.addWidget(bar)
    page.show()
    QApplication.processEvents()
    for made in controls:
        _assert_wheel_changes_nothing(made)
        _assert_wheel_changes_nothing(made, focused=True)
    assert not is_guarded(bar)
    assert _wheel(bar, -1) and bar.value() > 0  # a scroll bar scrolls
    page.close()


def test_the_wheel_over_a_box_scrolls_the_panel(qtbot: object) -> None:
    """The guard leaves the event to the panel: the scroll area under the box scrolls (Qt hands
    an event that the box did not take to its parent, as for a label)."""
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.resize(300, 200)
    inner = QWidget()
    lay = QVBoxLayout(inner)
    box = QComboBox()
    box.addItems(["rear", "face"])
    lay.addWidget(box)
    for _ in range(30):
        filler = QSpinBox()
        lay.addWidget(filler)
    area.setWidget(inner)
    area.show()
    QApplication.processEvents()
    assert not _wheel(box, -1)  # the box left it ...
    _wheel(area.viewport(), -1)  # ... and Qt gives it to the panel, which scrolls
    assert area.verticalScrollBar().value() > 0
    assert box.currentText() == "rear"
    area.close()


def test_the_keys_and_an_open_list_work_as_before(qtbot: object) -> None:
    """The arrow keys still choose in a focused box and step a number field; the wheel inside
    an open list scrolls that list."""
    page = QWidget()
    lay = QVBoxLayout(page)
    box = QComboBox()
    box.addItems([f"part {i}" for i in range(100)])
    spin = QSpinBox()
    lay.addWidget(box)
    lay.addWidget(spin)
    page.show()
    QApplication.processEvents()
    box.setFocus()
    QTest.keyClick(box, Qt.Key.Key_Down)
    assert box.currentIndex() == 1
    spin.setFocus()
    QTest.keyClick(spin, Qt.Key.Key_Up)
    assert spin.value() == 1
    box.showPopup()
    QApplication.processEvents()
    view = box.view()
    assert view.isVisible() and not is_guarded(view)
    bar = view.verticalScrollBar()
    start = bar.value()
    assert _wheel(view.viewport(), -3)
    assert bar.value() > start  # the open list scrolled
    box.hidePopup()
    assert box.currentIndex() == 1
    page.close()
