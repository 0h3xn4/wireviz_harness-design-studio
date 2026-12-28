# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""R-PERF-90 (LAG3-03): Enter in the Name field of one connector keeps the fields of the
Inspector and shows the connector under its new name in them. The panel is the one that a new
build makes for the new name (every widget, text, name, tooltip, value, row and state), and the
buttons, the face, the pin table and the accessories act on the new name. EXAMPLE data only."""

from __future__ import annotations

from typing import Any

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (
    QAbstractButton,
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QLabel,
    QLineEdit,
    QWidget,
)

from hds.gui.commands import DocStore, conn_id, pin_id
from hds.gui.inspector import Inspector
from hds.yaml_writer import HarnessDoc

TABLE = {"*_RTN": "return"}


def _harness(doc: HarnessDoc) -> None:
    doc.add_connector("J1", "9", type="D-sub 9 (EXAMPLE)", subtype="male")
    doc.add_connector("J2", "9", type="D-sub 9 (EXAMPLE)", subtype="female")
    for pin, signal in (("1", "V28_EX"), ("2", "V28_EX_RTN"), ("3", "CAN_H")):
        doc.set_signal("J1", pin, signal)
    doc.add_wire(("J1", "1"), ("J2", "1"))  # type: ignore[attr-defined]
    doc.add_wire(("J1", "2"), ("J2", "2"))  # type: ignore[attr-defined]
    doc.meta.connectors["J1"] = doc.meta.connector("J1").read(
        "connectors.J1", {"rows": "1:5 / 6:9"}
    )
    doc.meta.pins.setdefault("J1", {})["1"] = doc.meta.pin("J1", "1").read(
        "pins.J1.1", {"role": "power"}
    )
    doc.set_accessory("connector", "J1", 0, "type", "Backshell (EXAMPLE)")
    doc.add_splice("S1")
    doc.add_wire(("J2", "3"), ("S1", "1"))  # type: ignore[attr-defined]
    doc.add_solder_joint(cid="SJ1")
    doc.add_wire(("J2", "4"), ("SJ1", "IN1"))  # type: ignore[attr-defined]


@pytest.fixture
def inspector(qtbot: Any, store: DocStore) -> Inspector:
    store.apply("set-up", _harness)
    widget = Inspector(store, roles=lambda: TABLE)
    widget.resize(380, 900)
    qtbot.addWidget(widget)
    widget.show()
    qtbot.waitExposed(widget)
    return widget


def _enter(inspector: Inspector, key: str, text: str) -> None:
    editor = inspector.editors[key]
    assert isinstance(editor, QLineEdit)
    editor.setFocus(Qt.FocusReason.TabFocusReason)
    editor.setText(text)
    editor.setModified(True)
    editor.editingFinished.emit()


def _value(value: object) -> object:
    """A cell value to compare: a brush by its colour (its object differs at each read)."""
    if isinstance(value, QBrush):
        return value.color().name(QColor.NameFormat.HexArgb)
    return str(value)


def _model_rows(view: QAbstractItemView) -> list[list[object]]:
    model = view.model()
    if model is None:
        return []
    roles = (
        Qt.ItemDataRole.DisplayRole,
        Qt.ItemDataRole.ToolTipRole,
        Qt.ItemDataRole.ForegroundRole,
        Qt.ItemDataRole.AccessibleTextRole,
    )
    return [
        [
            _value(model.data(model.index(r, c), role))
            for c in range(model.columnCount())
            for role in roles
        ]
        for r in range(model.rowCount())
    ]


def _widget(w: QWidget, host: QWidget) -> tuple[object, ...]:
    state: list[object] = [
        type(w).__name__,
        w.objectName(),
        w.isVisibleTo(host),
        w.isEnabled(),
        w.accessibleName(),
        w.accessibleDescription(),
        w.toolTip(),
        w.property("tone"),
        w.font().toString(),
    ]
    if isinstance(w, QLabel | QAbstractButton):
        state.append(w.text())
    if isinstance(w, QLineEdit):
        state += [w.text(), w.placeholderText(), w.isModified(), w.isReadOnly()]
    if isinstance(w, QCheckBox):
        state.append(w.isChecked())
    if isinstance(w, QComboBox):
        state += [w.currentIndex(), w.currentText(), [w.itemText(i) for i in range(w.count())]]
    if isinstance(w, QAbstractItemView):
        current = w.currentIndex()
        selected = sorted((i.row(), i.column()) for i in w.selectedIndexes())
        state += [_model_rows(w), (current.row(), current.column()), selected]
    return tuple(state)


def _panel(inspector: Inspector) -> list[object]:
    """Everything the panel shows and holds for the selection."""
    host = inspector.scroll_area.widget()
    assert host is not None
    face = inspector.face_panel
    pins = inspector.pin_panel
    # the focus of the panel's own window, as the Inspector reads it (`_focused_key`): the
    # application's focus widget is None on Windows while another window is active
    focus = inspector.window().focusWidget()
    held = next((k for k, e in inspector.editors.items() if e is focus), None)
    return [
        inspector.title.text(),
        inspector.scroll_area.accessibleDescription(),
        inspector._kind,
        inspector._targets,
        inspector._accessory_target,
        dict(inspector.refused),
        list(inspector.editors),
        sorted(inspector.joint_buttons),
        None
        if face is None
        else (
            face.cid,
            face.side,
            face.picture.title,
            face.picture.description,
            face.picture.current,
            sorted(face.picture.selected),
            {p: (i.wired, i.tip) for p, i in face.picture.pins.items()},
        ),
        None if pins is None else (pins.cid, pins.model.rows, pins.outcome.text(), pins.became),
        held,
        [_widget(w, host) for w in host.findChildren(QWidget)],
    ]


def _same_once_drawn(qtbot: Any, inspector: Inspector, kept: list[object]) -> None:
    """The panel is `kept` once its new fields are drawn: a filled field takes its description
    when it is drawn (`hds.gui.a11y.placeholder_hints`), which xcb does a moment later."""
    try:
        qtbot.waitUntil(lambda: _panel(inspector) == kept, timeout=3000)
    except qtbot.TimeoutError:
        pass
    assert _panel(inspector) == kept


@pytest.mark.parametrize("cid", ["J1", "J2", "S1", "SJ1"])
def test_a_rename_shows_the_panel_that_a_new_build_makes(
    inspector: Inspector, qtbot: Any, cid: str
) -> None:
    store = inspector.store
    store.select([conn_id(cid)])
    fields = dict(inspector.editors)
    _enter(inspector, "id", f"{cid}X")
    assert f"{cid}X" in store.doc.connectors and store.selection == [conn_id(f"{cid}X")]
    assert inspector.editors == fields  # the same fields: none was made again
    QApplication.processEvents()
    kept = _panel(inspector)
    inspector.rebuild()
    assert inspector.editors["id"] is not fields["id"]
    _same_once_drawn(qtbot, inspector, kept)


def test_the_kept_fields_act_on_the_new_name(
    inspector: Inspector, qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = inspector.store
    store.select([conn_id("J1")])
    _enter(inspector, "id", "P7")
    asked: list[str] = []
    inspector.pin_table_requested.connect(asked.append)
    assert inspector.pin_button is not None
    inspector.pin_button.click()
    assert asked == ["P7"]
    said: list[str] = []
    store.message.connect(said.append)
    monkeypatch.setattr(QApplication.clipboard(), "setText", lambda _t: None)
    assert inspector.hash_button is not None
    inspector.hash_button.click()
    assert said and "P7" in said[-1]
    assert inspector.accessories is not None
    assert inspector.set_accessory_cell(0, 0, "Strain relief (EXAMPLE)")
    assert store.doc.accessories("connector", "P7")[0]["type"] == "Strain relief (EXAMPLE)"
    face = inspector.face_panel
    assert face is not None
    face.pin_entered.emit("3")  # Enter on pin 3 of the face: its row in the pin table
    assert inspector.pin_panel is not None
    assert inspector.pin_panel.table.currentIndex().row() == 2
    store.select([pin_id("P7", "2")])
    assert face is not inspector.face_panel  # another selection builds the panel


def test_the_joint_buttons_add_pins_to_the_new_name(inspector: Inspector) -> None:
    store = inspector.store
    store.select([conn_id("SJ1")])
    _enter(inspector, "id", "SJ9")
    before = list(store.doc.pins("SJ9"))
    inspector.joint_buttons["input"].click()
    assert len(store.doc.pins("SJ9")) == len(before) + 1


def test_a_rename_into_other_fields_builds_the_panel(inspector: Inspector, qtbot: Any) -> None:
    """Undo of a rename selects the old name: the panel is built for it, as before."""
    store = inspector.store
    store.select([conn_id("J1")])
    _enter(inspector, "id", "P7")
    store.undo_stack.undo()
    assert "J1" in store.doc.connectors
    assert inspector.title.text().endswith("J1")
    qtbot.waitUntil(lambda: inspector.editors["id"].accessibleDescription() != "")
    kept = _panel(inspector)
    inspector.rebuild()
    _same_once_drawn(qtbot, inspector, kept)


def test_after_enter_the_name_is_not_selected(inspector: Inspector, qtbot: Any) -> None:
    """WA-05: after Enter the Name field kept the focus with the whole new name selected, so a
    key typed to mend a typo replaced the name (and a further Enter renamed the connector to that
    one letter). The cursor is at the end of the name, nothing is selected."""
    inspector.store.select([conn_id("J1")])
    editor = inspector.editors["id"]
    assert isinstance(editor, QLineEdit)
    inspector.activateWindow()
    editor.setFocus(Qt.FocusReason.MouseFocusReason)
    qtbot.waitUntil(editor.hasFocus)
    editor.end(False)
    qtbot.keyClicks(editor, "Q")
    qtbot.keyClick(editor, Qt.Key.Key_Return)
    assert inspector.store.selection == [conn_id("J1Q")]
    assert editor.hasFocus() and editor.text() == "J1Q"
    assert editor.selectedText() == "" and editor.cursorPosition() == len("J1Q")
    qtbot.keyClicks(editor, "2")  # the key typed next adds to the name
    assert editor.text() == "J1Q2"
