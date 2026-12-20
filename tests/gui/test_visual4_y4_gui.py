# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Visual audit 4, batch Y4, and accessibility batch A4, in the Workbench:

- VIS4-16: the tooltip of a line lists its first 12 wires, then "… and N more".
- VIS4-28: a selected (thick) line has square corners and meets a joint without a jog.
- A11Y-06: the connection overview by keyboard: Tab and the arrows walk the boxes and lines in
  reading order with a focus ring, Enter selects as a click does, the status bar and the
  accessible description name the current one; Tab leaves after the last one.
- A11Y-07: the pin face takes the focus, the arrows move a focus ring between the pins, the
  description and the status bar say the pin, Enter shows its row in the Pins table.
- A11Y-04, A11Y-08: each pin of the face carries the letter of its class or the number of its
  signal group, and the legend says the marks.

EXAMPLE data only."""

from __future__ import annotations

from typing import Any

import pytest
from conftest import make_active  # the conftest of tests/gui (its folder is on sys.path)
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication, QLineEdit, QVBoxLayout, QWidget

from hds.gui import strings as S
from hds.gui.commands import DocStore, conn_id, pin_id
from hds.gui.inspector import Inspector
from hds.gui.overview_view import TIP_WIRES, OverviewView
from hds.gui.pin_face_view import FacePanel
from hds.gui.theme import current_theme
from hds.meta import PinMeta
from hds.yaml_writer import HarnessDoc


def _pump(times: int = 10) -> None:
    for _ in range(times):
        QApplication.processEvents()


def _harness(doc: HarnessDoc, extra: int = 0) -> None:
    """EGSE_A (near) to UNIT (far): two power wires VBUS, one wire DATA with no role, and
    `extra` more wires with no role."""
    for cid in ("EGSE_A", "UNIT"):
        doc.add_connector(cid, str(4 + extra))
    for pin in ("1", "2"):
        doc.set_signal("EGSE_A", pin, "VBUS")
        doc.meta.pins.setdefault("EGSE_A", {})[pin] = PinMeta(role="power")
        doc.add_wire(("EGSE_A", pin), ("UNIT", pin))  # type: ignore[attr-defined]
    doc.set_signal("EGSE_A", "3", "DATA")
    doc.add_wire(("EGSE_A", "3"), ("UNIT", "3"))  # type: ignore[attr-defined]
    for k in range(extra):
        pin = str(5 + k)
        doc.set_signal("EGSE_A", pin, f"S{k}")
        doc.add_wire(("EGSE_A", pin), ("UNIT", pin))  # type: ignore[attr-defined]


def _view(qtbot: Any, store: DocStore) -> OverviewView:
    view = OverviewView(store)
    view.resize(900, 600)
    qtbot.addWidget(view)
    view.show()
    _pump()
    return view


# ---- VIS4-16 ---------------------------------------------------------------------------------
def test_the_tooltip_of_a_long_line_stops_after_twelve_wires(qtbot: Any, store: DocStore) -> None:
    store.apply("set-up", lambda d: _harness(d, extra=44))
    view = _view(qtbot, store)
    assert view.lay is not None
    k, route = next((k, r) for k, r in enumerate(view.lay.routes) if r.group.count == 45)
    tip = view.lines[k].toolTip().splitlines()
    assert len(tip) == 1 + TIP_WIRES + 1 == 14  # the line, 12 wires, how many more
    assert tip[-1] == S.OVERVIEW_TIP_MORE.format(n=45 - TIP_WIRES) == "… and 33 more"
    assert tip[1:-1] == list(route.group.details[:TIP_WIRES])
    short = next(k for k, r in enumerate(view.lay.routes) if r.group.count == 2)
    assert len(view.lines[short].toolTip().splitlines()) == 3  # a short line: every wire


# ---- VIS4-28 ---------------------------------------------------------------------------------
def test_a_thick_selected_line_has_square_corners(qtbot: Any, store: DocStore) -> None:
    store.apply("set-up", _harness)
    view = _view(qtbot, store)
    for line in view.lines.values():
        assert line.pen().joinStyle() == Qt.PenJoinStyle.MiterJoin


# ---- A11Y-06 ---------------------------------------------------------------------------------
def test_the_overview_walks_by_keyboard_and_enter_selects(qtbot: Any, store: DocStore) -> None:
    store.apply("set-up", _harness)
    host = QWidget()
    box = QVBoxLayout(host)
    before, after = QLineEdit(), QLineEdit()
    view = OverviewView(store)
    for w in (before, view, after):
        box.addWidget(w)
    qtbot.addWidget(host)
    host.resize(900, 700)
    host.show()
    _pump()
    messages: list[str] = []
    store.message.connect(messages.append)
    make_active(qtbot, host)  # an X server gives the focus to the active window only
    before.setFocus()
    qtbot.waitUntil(before.hasFocus)
    qtbot.keyClick(before, Qt.Key.Key_Tab)
    qtbot.waitUntil(view.hasFocus)
    order = view.walk_order()
    assert order[0] == "node:EGSE_A" and order[-1] == "node:UNIT"
    assert len(order) == 4  # two boxes, two lines, each once
    assert view.current == "node:EGSE_A" and view.focus_ring is not None  # visible focus
    qtbot.keyClick(view, Qt.Key.Key_Down)
    line = view.current
    assert line is not None and line.startswith("group:")
    described = messages[-1]  # the status line says it; the view keeps its keys (A11Y2-04)
    group = view.lay.routes[int(line.split(":")[1])].group  # type: ignore[union-attr]
    if group.klass == "power":
        assert described.startswith("power, 2 wires VBUS, EGSE_A to UNIT")
    assert f"(2 of {len(order)})" in described
    assert view.accessibleDescription() == S.OVERVIEW_KEYS
    qtbot.keyClick(view, Qt.Key.Key_Return)  # Enter: the same as a click on the line
    assert set(store.selection) == set(view.choose(line))
    assert store.selection and all(s.startswith("wire:") for s in store.selection)
    qtbot.keyClick(view, Qt.Key.Key_Tab)
    qtbot.keyClick(view, Qt.Key.Key_Tab)
    assert view.current == "node:UNIT" and view.hasFocus()
    qtbot.keyClick(view, Qt.Key.Key_Return)
    assert store.selection == [conn_id("UNIT")]
    qtbot.keyClick(view, Qt.Key.Key_Tab)  # past the last one: the focus leaves the view
    qtbot.waitUntil(after.hasFocus)
    assert view.focus_ring is None  # the ring shows only with the focus


# ---- A11Y-07, A11Y-04, A11Y-08 --------------------------------------------------------------
def _connector(doc: HarnessDoc) -> None:
    """J1 (a pin insert, rows 1:4 / 5:8): 1 power, 2 return, 3 and 4 the signals TM_1 and TM_2
    (no role), 5 wired with nothing, 6 to 8 free."""
    doc.add_connector("J1", "8")
    doc.set_connector("J1", type="D-sub", subtype="male")
    doc.add_connector("J2", "8")
    for pin, signal in (("1", "V28"), ("2", "V28_RTN"), ("3", "TM_1"), ("4", "TM_2")):
        doc.set_signal("J1", pin, signal)
    for pin in "12345":
        doc.add_wire(("J1", pin), ("J2", pin))  # type: ignore[attr-defined]
    doc.meta.connectors["J1"] = doc.meta.connector("J1").read(
        "connectors.J1", {"rows": "1:4 / 5:8"}
    )
    for pin, role in (("1", "power"), ("2", "return")):
        doc.meta.pins.setdefault("J1", {})[pin] = doc.meta.pin("J1", pin).read(
            f"pins.J1.{pin}", {"role": role}
        )


def test_each_pin_of_the_face_carries_its_mark(qtbot: Any, store: DocStore) -> None:
    store.apply("set-up", _connector)
    panel = FacePanel(store, "J1", roles=dict, set_rows=lambda _c: None)
    qtbot.addWidget(panel)
    panel.resize(420, 500)
    panel.show()
    _pump()
    picture = panel.picture
    marks = {p: picture.mark_of(p) for p in map(str, range(1, 9))}
    assert marks == {"1": "P", "2": "R", "3": "1", "4": "2", "5": "?", "6": "", "7": "", "8": ""}
    texts = [text for _token, _dashed, text, _hollow in picture.legend_items()]
    assert "P power (role)" in texts and "R return (role)" in texts
    assert "1 TM_1" in texts and "2 TM_2" in texts  # the signal groups numbered (A11Y-08)
    assert f"? {S.FACE_LEGEND_NONE}" in texts
    # the mark is painted: the frame beside pin 1 holds ink of the power colour
    width = 420
    picture.resize(width, picture.heightForWidth(width))
    image = QImage(picture.size(), QImage.Format.Format_ARGB32)
    image.fill(0)
    picture.render(image)
    centre = picture.centre_of("1")
    assert centre is not None
    rect = picture.mark_rect(centre, picture._pitch(width), "P").toRect()
    power = QColor(current_theme().tokens["class.power"])
    edge = [image.pixelColor(x, rect.center().y()) for x in range(rect.left() - 1, rect.left() + 2)]
    assert any(abs(c.red() - power.red()) < 40 and c.green() < 90 for c in edge), edge
    inner = {
        image.pixelColor(x, rect.center().y()).name()
        for x in range(rect.left() + 2, rect.right() - 1)
    }
    assert len(inner) > 1  # the paper of the frame and the ink of the letter


@pytest.mark.parametrize("show", ["conn", "pin"])
def test_the_pin_face_walks_by_keyboard(qtbot: Any, store: DocStore, show: str) -> None:
    store.apply("set-up", _connector)
    inspector = Inspector(store)
    qtbot.addWidget(inspector)
    inspector.resize(420, 900)
    inspector.show()
    store.select([conn_id("J1")] if show == "conn" else [pin_id("J1", "1")])
    _pump()
    face = inspector.face_panel
    assert face is not None
    picture = face.picture
    assert picture.focusPolicy() == Qt.FocusPolicy.StrongFocus
    messages: list[str] = []
    store.message.connect(messages.append)
    make_active(qtbot, inspector)  # an X server gives the focus to the active window only
    picture.setFocus()
    qtbot.waitUntil(picture.hasFocus)
    assert picture.current == "1"  # the first pin; with a pin selected, that pin
    qtbot.keyClick(picture, Qt.Key.Key_Right)
    assert picture.current == "2"
    assert "Pin 2" in picture.accessibleDescription() and "Role: return" in messages[-1]
    assert "(2 of 8)" in messages[-1]
    qtbot.keyClick(picture, Qt.Key.Key_Down)  # to the nearest pin of the row under it
    assert picture.current in ("5", "6")  # the rows of a D-type insert are staggered
    qtbot.keyClick(picture, Qt.Key.Key_Up)
    assert picture.current in ("1", "2")
    for _ in range(3):
        if picture.current != "3":
            qtbot.keyClick(picture, Qt.Key.Key_Right)
    assert picture.current == "3"
    qtbot.keyClick(picture, Qt.Key.Key_Return)
    if show == "conn":  # the row of pin 3 in the Pins table, with the focus
        pins = inspector.pin_panel
        assert pins is not None
        qtbot.waitUntil(pins.table.hasFocus)
        assert pins.model.text(pins.table.currentIndex().row(), 0) == "3"
    else:  # no Pins table: the pin is selected, as a click does
        assert store.selection == [pin_id("J1", "3")]
