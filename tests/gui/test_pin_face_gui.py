# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The pin face of a connector in the Inspector (roadmap R101): the picture from the sidecar
`rows`, the side always named, the switch that mirrors, the click that selects a pin and back,
and the way to the rows when none are given. EXAMPLE data only."""

from __future__ import annotations

from typing import Any

import pytest
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QHelpEvent, QImage
from PySide6.QtWidgets import QApplication, QLineEdit, QToolTip

from hds.gui import recent
from hds.gui import strings as S
from hds.gui.commands import DocStore, conn_id, pin_id
from hds.gui.inspector import Inspector
from hds.gui.pin_face_view import VIEW_KEY, FacePanel, side_of, view_of
from hds.gui.theme import apply_theme
from hds.yaml_writer import HarnessDoc

TABLE = {"*_RTN": "return"}


def _harness(doc: HarnessDoc) -> None:
    doc.add_connector("J1", "9")
    doc.set_connector("J1", type="D-sub 9", subtype="male")
    doc.add_connector("J2", "9")
    doc.set_connector("J2", type="D-sub 9", subtype="female")
    doc.add_connector("J3", "2")
    for pin, signal in (("1", "V28_EX"), ("2", "V28_EX_RTN"), ("3", "CAN_H")):
        doc.set_signal("J1", pin, signal)
    doc.add_wire(("J1", "1"), ("J2", "1"))  # type: ignore[attr-defined]
    doc.add_wire(("J1", "2"), ("J2", "2"))  # type: ignore[attr-defined]
    doc.meta.connectors["J1"] = doc.meta.connector("J1").read(
        "connectors.J1", {"rows": "1:5 / 6:9"}
    )
    doc.meta.connectors["J2"] = doc.meta.connector("J2").read(
        "connectors.J2", {"rows": "1:5 / 6:9"}
    )
    doc.meta.pins.setdefault("J1", {})["1"] = doc.meta.pin("J1", "1").read(
        "pins.J1.1", {"role": "power"}
    )


@pytest.fixture
def inspector(qtbot: Any, store: DocStore) -> Inspector:
    store.apply("set-up", _harness)
    widget = Inspector(store, roles=lambda: TABLE)
    widget.resize(360, 900)
    qtbot.addWidget(widget)
    widget.show()
    return widget


def _face(inspector: Inspector) -> FacePanel:
    assert inspector.face_panel is not None
    return inspector.face_panel


def _x(panel: FacePanel, pin: str) -> float:
    c = panel.picture.centre_of(pin)
    assert c is not None
    return c.x()


def test_a_connector_with_rows_shows_its_face_with_the_side_named(inspector: Inspector) -> None:
    inspector.store.select([conn_id("J1")])
    panel = _face(inspector)
    assert panel.with_rows.isVisibleTo(inspector) and not panel.without_rows.isVisibleTo(inspector)
    assert panel.picture.title == "J1 (pin insert)"  # the side is the View choice (VIS4-26)
    assert panel.picture.accessibleDescription() == "Mating face, pin side · J1 (pin insert)"
    assert panel.side_box.currentText() == S.FACE_SIDES["pin_face"]
    assert _x(panel, "1") < _x(panel, "5")  # pin 1 at the left of the pin face
    info = panel.picture.pins
    assert info["1"].group is not None and info["1"].group.name == "power"
    # an auto role of the role_map colours nothing: the overview reads stated roles only (VIS4-03)
    assert info["2"].group is not None and info["2"].group.kind == "signal"
    assert info["3"].group is not None and info["3"].group.kind == "signal"
    assert info["1"].wired and not info["3"].wired  # pin 3 is hollow
    assert "Far end: J2:1" in info["1"].tip and "Signal: V28_EX" in info["1"].tip
    assert "Role: return (auto" in info["2"].tip and S.FACE_TIP_NO_WIRE in info["4"].tip
    assert panel.picture.heightForWidth(300) > 0


def test_a_socket_opens_on_its_socket_face(inspector: Inspector) -> None:
    inspector.store.select([conn_id("J2")])
    panel = _face(inspector)
    assert panel.side == "socket_face"
    assert panel.side_box.currentText() == S.FACE_SIDES["socket_face"]
    assert panel.picture.accessibleDescription().startswith(S.FACE_SIDES["socket_face"])
    assert _x(panel, "1") > _x(panel, "5")  # mirrored: pin 1 at the right


def test_the_switch_mirrors_names_the_side_and_is_remembered(inspector: Inspector) -> None:
    inspector.store.select([conn_id("J1")])
    panel = _face(inspector)
    left = _x(panel, "1")
    panel.side_box.setCurrentIndex(panel.side_box.findData("wire_side"))
    assert panel.picture.accessibleDescription() == "Wire side · J1 (pin insert)"
    assert _x(panel, "1") > left  # the rear of a pin insert is mirrored
    assert recent.settings().value(VIEW_KEY) == "wire"
    inspector.store.select([conn_id("J2")])  # the wire side of a socket: not mirrored
    panel = _face(inspector)
    assert panel.side == "wire_side" and panel.picture.title.endswith("(socket insert)")
    assert _x(panel, "1") < _x(panel, "5")
    panel.side_box.setCurrentIndex(panel.side_box.findData("pin_face"))  # the partner's face
    assert recent.settings().value(VIEW_KEY) == "partner"
    inspector.store.select([conn_id("J1")])
    assert _face(inspector).side == "socket_face"


def test_the_remembered_view_is_relative_to_the_insert() -> None:
    assert side_of("own", "socket") == "socket_face" and side_of("own", "pin") == "pin_face"
    assert side_of("partner", "pin") == "socket_face" and side_of("wire", "pin") == "wire_side"
    assert side_of("?", "pin") == "pin_face"
    for side in ("pin_face", "socket_face", "wire_side"):
        for insert in ("pin", "socket"):
            assert side_of(view_of(side, insert), insert) == side  # type: ignore[arg-type]


def test_a_click_selects_the_pin_and_a_canvas_selection_rings_it(
    qtbot: Any, inspector: Inspector
) -> None:
    store = inspector.store
    store.select([conn_id("J1")])
    panel = _face(inspector)
    centre = panel.picture.centre_of("3")
    assert centre is not None and panel.picture.pin_at(centre) == "3"
    qtbot.mouseClick(panel.picture, Qt.MouseButton.LeftButton, pos=centre.toPoint())
    assert store.selection == [pin_id("J1", "3")]
    panel = _face(inspector)  # the pin's Inspector shows the face of its connector on top
    assert panel.picture.selected == {"3"}
    centre = panel.picture.centre_of("7")
    assert centre is not None
    qtbot.mouseClick(
        panel.picture,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.ControlModifier,
        centre.toPoint(),
    )
    assert store.selection == [pin_id("J1", "3"), pin_id("J1", "7")]
    assert _face(inspector).picture.selected == {"3", "7"}
    store.select([pin_id("J1", "5")])  # as the Harness tab selects it
    assert _face(inspector).picture.selected == {"5"}
    assert panel.picture.pin_at(QPointF(-50, -50)) is None


def test_hover_shows_the_tooltip_of_the_pin(inspector: Inspector, monkeypatch: Any) -> None:
    inspector.store.select([conn_id("J1")])
    picture = _face(inspector).picture
    shown: list[str] = []
    monkeypatch.setattr(QToolTip, "showText", lambda _pos, text, *_a: shown.append(text))
    centre = picture.centre_of("1")
    assert centre is not None
    event = QHelpEvent(QEvent.Type.ToolTip, centre.toPoint(), picture.mapToGlobal(QPoint()))
    picture.event(event)
    assert shown and shown[0].startswith("Pin 1\nSignal: V28_EX\nRole: power")


def test_without_rows_set_rows_goes_to_the_rows_field(inspector: Inspector) -> None:
    store = inspector.store
    store.select([pin_id("J3", "1")])
    assert inspector.face_panel is None  # the pins of a connector without rows: no face
    store.select([conn_id("J3")])
    panel = _face(inspector)
    assert panel.without_rows.isVisibleTo(inspector) and not panel.with_rows.isVisibleTo(inspector)
    assert panel.no_rows.text() == S.FACE_NO_ROWS
    panel.set_rows_button.click()
    rows = inspector.editors["rows"]
    # the focus of the window (also while the window is not active, as on a CI X server)
    assert isinstance(rows, QLineEdit) and inspector.window().focusWidget() is rows
    assert not inspector.set_value("rows", "1 / 1")  # the check of the text form
    assert inspector.set_value("rows", "1 2")  # one undo step
    assert _face(inspector).with_rows.isVisibleTo(inspector)
    assert _face(inspector).picture.title == "J3 (insert not known: set the subtype)"
    store.undo_stack.undo()
    assert store.doc.meta.connector("J3").rows is None
    assert _face(inspector).without_rows.isVisibleTo(inspector)


def test_a_pin_in_no_row_is_named(inspector: Inspector) -> None:
    store = inspector.store
    store.select([conn_id("J1")])
    assert inspector.set_value("rows", "1:5 / 6:8")
    panel = _face(inspector)
    assert panel.not_in_rows.isVisibleTo(inspector)
    assert panel.not_in_rows.text() == S.FACE_NOT_IN_ROWS.format(pins="9")


def test_a_splice_has_no_face(qtbot: Any, store: DocStore) -> None:
    store.apply("set-up", lambda d: d.add_splice("S1"))  # type: ignore[attr-defined]
    widget = Inspector(store)
    qtbot.addWidget(widget)
    store.select([conn_id("S1")])
    assert widget.face_panel is None


@pytest.mark.parametrize("mode", ["light", "dark"])
@pytest.mark.parametrize("ratio", [1.0, 2.0])
def test_the_face_paints_in_both_themes_and_at_200_percent(
    inspector: Inspector, qapp: QApplication, mode: str, ratio: float
) -> None:
    apply_theme(qapp, mode)
    try:
        inspector.store.select([conn_id("J1")])
        picture = _face(inspector).picture
        width = 320
        height = picture.heightForWidth(width)
        picture.resize(width, height)
        image = QImage(int(width * ratio), int(height * ratio), QImage.Format.Format_ARGB32)
        image.setDevicePixelRatio(ratio)
        image.fill(0)
        picture.render(image)
        colours = {
            image.pixel(x, y)
            for x in range(0, image.width(), 3)
            for y in range(0, image.height(), 3)
        }
        assert len(colours) > 4  # the title, the fills, the outlines
        # the pins stay large enough to read their numbers at a panel width of 320 px
        assert picture._pitch(width) >= 20
    finally:
        apply_theme(qapp, "light")
