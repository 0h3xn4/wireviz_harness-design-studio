# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Visual audit 5, batch Z4, in the Workbench: the connection overview and the pin face.

- VIS5-06: the overview opened with a dashed focus ring on the first box while another box was
  selected, and the first Tab went to "2 of 6": the keyboard starts at the selected box (or line),
  and the ring shows only once the keyboard is used (Tab into the view, a key), not on opening
  the overview or on a click.
- VIS5-07: the focus ring of a line was the padded run of the line: it struck through the
  signal names under its label and ran through the joint and into the box: it goes round the
  line and its labels, stops at the joint and at the box, and crosses no other text.
- VIS5-08: the pin face legend drew "no role or signal" and "hollow: no wire" as almost the same
  small circle, and neither looked like the thick grey ring of a pin with no wire: each legend
  symbol is drawn as the pins it names; a hollow pin with no role adds no "no role" entry.

EXAMPLE data only (flatsat)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from conftest import make_active  # the conftest of tests/gui (its folder is on sys.path)
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QImage, QPainterPath, QPainterPathStroker
from PySide6.QtWidgets import (
    QApplication,
    QGraphicsEllipseItem,
    QGraphicsRectItem,
    QGraphicsSimpleTextItem,
    QLineEdit,
    QVBoxLayout,
    QWidget,
)

from hds.gui import strings as S
from hds.gui.commands import DocStore, conn_id
from hds.gui.overview_view import KEY, OverviewView
from hds.gui.pin_face_view import NEUTRAL, RING_SHARE, FacePanel
from hds.gui.theme import current_theme

FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"


def _pump(times: int = 10) -> None:
    for _ in range(times):
        QApplication.processEvents()


def _hosted(qtbot: Any, store: DocStore) -> tuple[QWidget, QLineEdit, OverviewView]:
    """The overview under a line edit (the widget before it in the Tab order)."""
    host = QWidget()
    box = QVBoxLayout(host)
    before = QLineEdit()
    view = OverviewView(store)
    box.addWidget(before)
    box.addWidget(view)
    qtbot.addWidget(host)
    host.resize(1100, 800)
    host.show()
    _pump()
    make_active(qtbot, host)
    before.setFocus()
    qtbot.waitUntil(before.hasFocus)
    return host, before, view


# ---- VIS5-06 ------------------------------------------------------------------------------------
def test_the_overview_opens_at_the_selection_with_no_ring(qtbot: Any, store: DocStore) -> None:
    store.open(FLATSAT / "W101.yml")
    _host, _before, view = _hosted(qtbot, store)
    order = view.walk_order()
    assert order[0] == "node:OBC_J1" and "node:PCDU_J2" in order
    store.select([conn_id("PCDU_J2")])
    messages: list[str] = []
    store.message.connect(messages.append)
    view.setFocus(Qt.FocusReason.OtherFocusReason)  # as View > Connection overview gives it
    qtbot.waitUntil(view.hasFocus)
    assert view.focus_ring is None  # no dashed ring on another box than the selected one
    assert view.current == "node:PCDU_J2"
    qtbot.keyClick(view, Qt.Key.Key_Tab)  # the first Tab: the ring on PCDU_J2 (not "2 of 6")
    assert view.current == "node:PCDU_J2" and view.focus_ring is not None
    at = order.index("node:PCDU_J2") + 1
    assert f"({at} of {len(order)})" in messages[-1]
    qtbot.keyClick(view, Qt.Key.Key_Up)  # the next key walks on from it
    assert view.current == order[at - 2] and view.focus_ring is not None


def test_a_click_shows_no_ring_and_tab_goes_on_from_it(qtbot: Any, store: DocStore) -> None:
    store.open(FLATSAT / "W101.yml")
    _host, _before, view = _hosted(qtbot, store)
    qtbot.keyClick(_before, Qt.Key.Key_Tab)  # Tab into the view: the ring on the first box
    qtbot.waitUntil(view.hasFocus)
    assert view.current == "node:OBC_J1" and view.focus_ring is not None
    box = view.boxes["TRX_J1"]
    point = view.mapFromScene(box.sceneBoundingRect().center())
    qtbot.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, pos=point)
    assert store.selection == [conn_id("TRX_J1")]
    assert view.current == "node:TRX_J1" and view.focus_ring is None  # a click: no ring
    order = view.walk_order()
    qtbot.keyClick(view, Qt.Key.Key_Tab)  # the ring on the clicked box, then on to the next
    assert view.current == "node:TRX_J1" and view.focus_ring is not None
    qtbot.keyClick(view, Qt.Key.Key_Tab)
    assert view.current == order[order.index("node:TRX_J1") + 1]
    assert view.focus_ring is not None


def test_tab_into_the_view_starts_at_the_selected_line(qtbot: Any, store: DocStore) -> None:
    store.open(FLATSAT / "W201.yml")
    _host, before, view = _hosted(qtbot, store)
    assert view.lay is not None
    k = len(view.lay.routes) - 1
    view.choose(f"group:{k}")  # the wires of the last line selected
    qtbot.keyClick(before, Qt.Key.Key_Tab)
    qtbot.waitUntil(view.hasFocus)
    assert view.current == f"group:{k}" and view.focus_ring is not None


# ---- VIS5-07 ------------------------------------------------------------------------------------
def _outline(path: QPainterPath) -> QPainterPath:
    stroker = QPainterPathStroker()
    stroker.setWidth(1.0)
    return stroker.createStroke(path)


def test_the_ring_of_a_line_holds_its_labels_and_crosses_no_text(
    qtbot: Any, store: DocStore
) -> None:
    for name in ("W201.yml", "W101.yml", "W204.yml"):
        store.open(FLATSAT / name)
        _host, before, view = _hosted(qtbot, store)
        qtbot.keyClick(before, Qt.Key.Key_Tab)
        qtbot.waitUntil(view.hasFocus)
        assert view.lay is not None
        scene = view.scene()
        texts = [i for i in scene.items() if isinstance(i, QGraphicsSimpleTextItem)]
        shapes = [
            i for i in scene.items()
            if isinstance(i, (QGraphicsRectItem, QGraphicsEllipseItem))
            and isinstance(i.data(KEY), str) and i.data(KEY).startswith("node:")
            and i in view.boxes.values()
        ]  # fmt: skip
        for k in range(len(view.lay.routes)):
            key = f"group:{k}"
            view.set_current(key)
            ring = view.focus_ring
            assert ring is not None, (name, key)
            area, edge = ring.path(), _outline(ring.path())
            own = [t for t in texts if t.data(KEY) == key]
            assert own, (name, key)
            for t in own:  # the count line and the signal line of each label
                assert area.contains(t.sceneBoundingRect()), (name, key, t.text())
            for t in texts:
                if t.data(KEY) != key:
                    rect = t.sceneBoundingRect()
                    assert not edge.intersects(rect), (name, key, t.text())
            for shape in shapes:  # the ring stops at a joint and at a box
                inner = shape.sceneBoundingRect().adjusted(2, 2, -2, -2)
                if isinstance(shape, QGraphicsEllipseItem):
                    circle = QPainterPath()
                    circle.addEllipse(inner)
                    assert not edge.intersects(circle), (name, key, shape.data(KEY))
                else:
                    assert not edge.intersects(inner), (name, key, shape.data(KEY))
        _host.close()


# ---- VIS5-08 ------------------------------------------------------------------------------------
def _connector(doc: Any) -> None:
    """J1 (rows 1:4 / 5:8): 1 power, 2 wired with no role or signal, 3 to 8 free (no role)."""
    doc.add_connector("J1", "8")
    doc.set_connector("J1", type="D-sub", subtype="male")
    doc.add_connector("J2", "8")
    doc.set_signal("J1", "1", "V28")
    for pin in "12":
        doc.add_wire(("J1", pin), ("J2", pin))
    doc.meta.connectors["J1"] = doc.meta.connector("J1").read(
        "connectors.J1", {"rows": "1:4 / 5:8"}
    )
    doc.meta.pins.setdefault("J1", {})["1"] = doc.meta.pin("J1", "1").read(
        "pins.J1.1", {"role": "power"}
    )


def _picture(qtbot: Any, store: DocStore, setup: Any) -> Any:
    store.apply("set-up", setup)
    panel = FacePanel(store, "J1", roles=dict, set_rows=lambda _c: None)
    qtbot.addWidget(panel)
    panel.resize(420, 500)
    panel.show()
    _pump()
    picture = panel.picture
    width = 420
    picture.resize(width, picture.heightForWidth(width))
    return picture


def _render(picture: Any) -> QImage:
    image = QImage(picture.size(), QImage.Format.Format_ARGB32)
    image.fill(0)
    picture.render(image)
    return image


def _near(a: QColor, b: QColor, tol: int = 40) -> bool:
    return all(abs(x - y) <= tol for x, y in zip(a.getRgb()[:3], b.getRgb()[:3], strict=True))


def _ring_colour(image: QImage, centre: QPointF, radius: float, colour: QColor) -> QColor:
    """The pixel along the right radius of a circle (from its middle to past its edge) nearest
    to `colour`: the ring is thin in the legend, and fonts differ by platform."""
    want = colour.getRgb()[:3]
    y = round(centre.y())
    xs = range(round(centre.x() + radius * 0.4), round(centre.x() + radius) + 2)
    return min(
        (image.pixelColor(x, y) for x in xs),
        key=lambda c: sum(abs(x - y) for x, y in zip(c.getRgb()[:3], want, strict=True)),
    )


def test_each_legend_symbol_is_drawn_as_its_pins(qtbot: Any, store: DocStore) -> None:
    picture = _picture(qtbot, store, _connector)
    items = picture.legend_items()
    texts = [text for _t, _d, text, _h in items]
    hollow = next(k for k, it in enumerate(items) if it[3])
    none = next(k for k, it in enumerate(items) if it[2].endswith(S.FACE_LEGEND_NONE))
    assert texts[hollow] == S.FACE_LEGEND_HOLLOW
    image = _render(picture)
    tokens = current_theme().tokens
    grey, block = QColor(tokens["wire.none"]), QColor(tokens["canvas.block"])
    # the hollow symbol: the grey ring of a pin with no wire (pin 3), with the paper inside
    centre, radius = picture.legend_symbol(hollow)
    pin = picture.centre_of("3")
    pin_r = picture._pitch(float(picture.width())) * 0.42
    assert _near(_ring_colour(image, pin, pin_r, grey), grey, 24)
    assert _near(_ring_colour(image, centre, radius, grey), grey, 24)
    assert _near(image.pixelColor(centre.toPoint()), block)
    # the same pen: the ring follows the rule of the face (RING_SHARE of the radius, at least
    # 1.5 px), thicker than the outline of a wired pin
    look, pin_look = picture.legend_look(hollow, radius), picture.pin_look("3", pin_r)
    assert look.pen.color().name() == pin_look.pen.color().name() == grey.name()
    assert look.pen.widthF() == pytest.approx(max(radius * RING_SHARE, 1.5))
    assert pin_look.pen.widthF() == pytest.approx(max(pin_r * RING_SHARE, 1.5))
    assert look.pen.widthF() >= 1.5 * picture.legend_look(none, radius).pen.widthF()
    # "no role or signal": the neutral disc of the wired pin 2
    neutral = QColor(tokens[NEUTRAL])
    centre, radius = picture.legend_symbol(none)
    assert _near(image.pixelColor(centre.toPoint()), neutral, 12)
    pin2 = picture.centre_of("2")
    assert _near(image.pixelColor(pin2.toPoint() + QPointF(0, pin_r * 0.6).toPoint()), neutral, 12)
    disc, pin_disc = picture.legend_look(none, radius), picture.pin_look("2", pin_r)
    assert disc.brush.name() == pin_disc.brush.name()


def _only_free(doc: Any) -> None:
    """J1: 1 power and wired, 2 to 8 free with no role (the SAS_OUT case of the audit)."""
    doc.add_connector("J1", "8")
    doc.add_connector("J2", "8")
    doc.set_signal("J1", "1", "V28")
    doc.add_wire(("J1", "1"), ("J2", "1"))
    doc.meta.connectors["J1"] = doc.meta.connector("J1").read(
        "connectors.J1", {"rows": "1:4 / 5:8"}
    )
    doc.meta.pins.setdefault("J1", {})["1"] = doc.meta.pin("J1", "1").read(
        "pins.J1.1", {"role": "power"}
    )


def test_hollow_pins_with_no_role_add_no_no_role_entry(qtbot: Any, store: DocStore) -> None:
    picture = _picture(qtbot, store, _only_free)
    texts = [text for _t, _d, text, _h in picture.legend_items()]
    assert S.FACE_LEGEND_HOLLOW in texts
    assert not any(t.endswith(S.FACE_LEGEND_NONE) for t in texts)
