# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Screen readers and small text (REQ-M7-01).

- Every control of the main window (empty, and with each kind of selection in the Inspector),
  of every dialog and of every question box has an accessible name (`hds.gui.a11y`).
- The canvas tells what it shows in its accessible description.
- No text of the Workbench is smaller than 10 px at 100 to 200 % interface scale."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path
from types import SimpleNamespace

import pytest
from PySide6.QtGui import QFont, QFontInfo
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QGraphicsSimpleTextItem,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QToolButton,
    QTreeWidget,
    QWidget,
)

from hds.files import LockInfo
from hds.gui import a11y, tool_import_gui
from hds.gui import strings as S
from hds.gui.check_dialog import WaiveDialog
from hds.gui.commands import cable_id, conn_id, pin_id, wire_id
from hds.gui.main_window import MainWindow
from hds.gui.theme.tokens import TYPE_SCALE

MIN_PX = 10
NETLIST = Path(__file__).resolve().parents[1] / "fixtures" / "kicad" / "example_obc_v6.net"
SCALES = [1.0, 1.25, 1.5, 1.75, 2.0]


def _names(widgets: list[QWidget]) -> list[str]:
    return [
        f"{type(w).__name__} {w.objectName()!r} in {type(w.window()).__name__}" for w in widgets
    ]


def _fill(window: MainWindow) -> None:
    """Two connectors with signals, a splice and two wires in one shielded cable."""

    def edit(doc: object) -> None:
        doc.add_connector("J1", "1-3")  # type: ignore[attr-defined]
        doc.add_connector("J2", "1-3")  # type: ignore[attr-defined]
        for pin, sig in (("1", "CAN_H"), ("2", "CAN_L")):
            doc.set_signal("J1", pin, sig)  # type: ignore[attr-defined]
            doc.set_signal("J2", pin, sig)  # type: ignore[attr-defined]
        doc.add_splice()  # type: ignore[attr-defined]
        doc.add_wire(("J1", "3"), ("J2", "3"))  # type: ignore[attr-defined]

    window.store.apply("set-up", edit)


def _dialogs(window: MainWindow) -> dict[str, QWidget]:
    """Every window of the Workbench, open."""
    store = window.store
    found: dict[str, Callable[[], QWidget]] = {
        "add connector": window.add_connector,
        "check": window.show_check,
        "export": window.show_export,
        "config": window.show_config,
        "library": window.show_library,
        "devices": window.show_devices,
        "new harness": window.ask_new,
        "add solder joint": window.ask_solder_joint,
        "find": window.show_find,
        "open example": window.show_examples,
        "getting started": window.show_getting_started,
        "about": window.show_about,
    }
    out = {name: make() for name, make in found.items()}
    store.select([conn_id("J1"), conn_id("J2")])
    connect = window.connect_by_signals()
    assert connect is not None
    out["connect"] = connect
    out["connect pins"] = window.connect_pins()
    out["pin table"] = window.show_pin_table("J1")
    out["new device"] = window.show_devices().new_device()
    kicad = window.show_devices().import_netlist(NETLIST)
    assert kicad is not None
    out["import from kicad"] = kicad
    finding = SimpleNamespace(rule_id="R-1", target="J1:1", message="m")
    waive = WaiveDialog(store, finding, window)
    waive.present()
    out["waive"] = waive
    QApplication.processEvents()
    return out


# ---- names ---------------------------------------------------------------------------------------


def test_the_walk_finds_a_control_without_a_name(qtbot: object) -> None:
    host = QWidget()
    qtbot.addWidget(host)  # type: ignore[attr-defined]
    edit, button, combo = QLineEdit(host), QPushButton("&Save as…", host), QComboBox(host)
    combo.setEditable(True)  # its line edit is a part of the combo box, not a control
    assert set(map(id, a11y.unnamed(host))) == {id(edit), id(button), id(combo)}
    a11y.name_controls(host)
    assert button.accessibleName() == "Save as"
    assert set(map(id, a11y.unnamed(host))) == {id(edit), id(combo)}


def test_every_control_of_the_empty_window_has_a_name(window: MainWindow) -> None:
    assert not a11y.unnamed(window), _names(a11y.unnamed(window))
    buttons = [b for b in window.toolbar.findChildren(QToolButton) if b.defaultAction()]
    assert {b.accessibleName() for b in buttons} >= {
        "Undo",
        "Add connector",
        "Solder joint",
        "Connect pins",
        "Check",
        "Export",
    }
    # a start card button is named by its text, without its key
    assert window.start_card.new_button.accessibleName() == S.START_NEW
    assert window.canvas.accessibleName() == S.CANVAS
    assert window.tabs.tabBar() in a11y.controls(window)
    assert window.tabs.tabBar().accessibleName() == S.TAB_BAR


@pytest.mark.parametrize(
    "selection",
    [
        [conn_id("J1")],
        [pin_id("J1", "1")],
        [conn_id("S1")],
        [wire_id("W1", 1)],
        [cable_id("W1")],
        [conn_id("J1"), wire_id("W1", 1)],
        [],
    ],
    ids=["connector", "pin", "splice", "wire", "cable", "mixed", "harness"],
)
def test_every_field_of_the_inspector_has_the_name_of_its_label(
    window: MainWindow, selection: list[str]
) -> None:
    _fill(window)
    window.store.select(selection)
    QApplication.processEvents()
    assert not a11y.unnamed(window), _names(a11y.unnamed(window))
    for key, editor in window.inspector.editors.items():
        assert editor.accessibleName(), key
    if selection == [conn_id("J1")]:
        assert window.inspector.editors["id"].accessibleName() == S.FIELD_LABELS["id"]
    if not selection:
        label = window.inspector.editors["harness_label"]
        assert label.accessibleName() == S.FIELD_LABELS["harness_label"]
        tables = window.inspector.tables
        assert [t.accessibleName() for t in tables.values()] == [S.AUTHORS, S.REVISIONS]
    if selection == [pin_id("J1", "1")]:
        assert window.inspector.editors["shared"].accessibleName() == S.SHARED_BY_DESIGN
    if selection == [conn_id("S1")]:
        box = window.inspector.editors["splice_termination"]
        assert box.accessibleName() == S.FIELD_LABELS["splice_termination"]
    if not selection:
        box = window.inspector.editors["harness_kind"]
        assert box.accessibleName() == S.FIELD_LABELS["harness_kind"]
    if selection == [conn_id("J1")]:
        button = window.inspector.pin_button
        assert button is not None and button.accessibleName() == "Pin table"
        panel = window.inspector.pin_panel  # the pin table in the Inspector
        assert panel is not None and panel.table.accessibleName() == S.PIN_PANEL_NAME.format(
            cid="J1"
        )
        notes = window.inspector.editors["connector_notes"]
        assert notes.accessibleName() == S.CONNECTOR_NOTES


def test_every_control_of_every_dialog_has_a_name(window: MainWindow) -> None:
    _fill(window)
    dialogs = _dialogs(window)
    assert len(dialogs) == 18
    for name, dialog in dialogs.items():
        assert dialog.isVisible(), name
        assert not a11y.unnamed(dialog), (name, _names(a11y.unnamed(dialog)))
        assert dialog.findChildren(QPushButton), name
    check = dialogs["check"].findChild(QTreeWidget)
    assert check is not None and check.accessibleName() == S.FINDINGS


def test_the_pin_matrix_tab_and_the_import_menu_have_names(window: MainWindow) -> None:
    _fill(window)
    window.tabs.setCurrentWidget(window.pin_matrix)
    QApplication.processEvents()
    assert window.pin_matrix.view.accessibleName() == S.PIN_MATRIX_TABLE
    assert window.pin_matrix.model.rowCount() > 0
    assert not a11y.unnamed(window), _names(a11y.unnamed(window))
    for key in ("import", "import_tool", "import_templates"):
        assert window.actions_[key].text(), key


def test_the_inline_editor_of_the_canvas_has_a_name(window: MainWindow) -> None:
    _fill(window)
    field = window.canvas.block("J1").fields["1"][1]  # the signal of J1:1
    editor = window.canvas.edit_field(field)
    assert editor.accessibleName() == S.INLINE_SIGNAL.format(cid="J1", pin="1")


def test_every_question_box_has_names(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    boxes: list[str] = []

    def answer(box: QMessageBox) -> int:
        assert not a11y.unnamed(box), (box.windowTitle(), _names(a11y.unnamed(box)))
        boxes.append(box.windowTitle())
        return int(QMessageBox.StandardButton.Cancel.value)

    monkeypatch.setattr(QMessageBox, "exec", answer)
    path = tmp_path / "a.yml"
    window.ask_unsaved()
    window.ask_locked(path, LockInfo(1, "host", "today", "t"))
    window.ask_reload(path)
    window.ask_overwrite(path)
    window.ask_restore(path, "today")
    window.ask_delete_pin_wires([("J1", "1")], 2)
    assert not window.show_devices().ask_replace("OBC")
    assert not tool_import_gui.ask_replace(window, "The library has EX_PART already.")
    tool_import_gui.show_failed(window, "EXAMPLE problem")
    assert S.IMPORT_TEMPLATES_REPLACE_TITLE in boxes and S.IMPORT_FAILED_TITLE in boxes
    assert len(boxes) == 9


def test_the_canvas_describes_what_it_shows(window: MainWindow) -> None:
    canvas = window.canvas
    assert canvas.accessibleDescription() == S.CANVAS_EMPTY
    _fill(window)
    want = S.CANVAS_CONTENT.format(connectors=2, splices=1, wires=1)
    assert canvas.accessibleDescription() == want == "2 connectors, 1 splices and 1 wires."
    window.store.undo_stack.undo()
    assert canvas.accessibleDescription() == S.CANVAS_EMPTY
    window.store.undo_stack.redo()
    option = next(o for o in window._options if o.kind == "connector")
    window.set_filter(option)
    assert canvas.accessibleDescription() == want + S.CANVAS_FILTERED.format(what=option.text)
    window.set_filter(None)
    assert canvas.accessibleDescription() == want


# ---- text size -----------------------------------------------------------------------------------


def test_the_smallest_step_of_the_type_scale_is_at_least_10_px() -> None:
    assert min(TYPE_SCALE.values()) >= MIN_PX


@pytest.fixture(params=SCALES, ids=[f"{round(s * 100)}%" for s in SCALES])
def scaled(request: pytest.FixtureRequest, qapp: QApplication) -> Iterator[float]:
    old = qapp.font()
    font = qapp.font()
    font.setPointSizeF(old.pointSizeF() * request.param)
    qapp.setFont(font)
    yield request.param
    qapp.setFont(old)


def _px(font: QFont) -> int:
    return QFontInfo(font).pixelSize()


def test_no_text_is_smaller_than_10_px(scaled: float, qtbot: object) -> None:
    window = MainWindow()
    qtbot.addWidget(window)  # type: ignore[attr-defined]
    window.resize(1440, 900)
    window.show()
    _fill(window)
    window.store.select([conn_id("J1")])
    windows = [window, *_dialogs(window).values()]
    QApplication.processEvents()
    small = []
    for top in windows:
        for w in [top, *top.findChildren(QWidget)]:
            if w.isVisibleTo(top) and _px(w.font()) < MIN_PX:
                small.append(f"{type(w).__name__} {w.objectName()!r}: {_px(w.font())} px")
        for tree in top.findChildren(QTreeWidget):
            for i in range(tree.topLevelItemCount()):
                item = tree.topLevelItem(i)
                if item is not None and _px(item.font(0)) < MIN_PX:
                    small.append(f"item {item.text(0)!r}: {_px(item.font(0))} px")
    for item in window.canvas.scene().items():
        if isinstance(item, QGraphicsSimpleTextItem) and _px(item.font()) < MIN_PX:
            small.append(f"canvas {item.text()!r}: {_px(item.font())} px")
    assert not small, (scaled, small)
    assert _px(window.canvas.font()) >= round(TYPE_SCALE["base"] * scaled) - 1
    window.ask_unsaved = lambda: "discard"  # type: ignore[method-assign]
    for top in windows:
        top.close()
