# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Human factors audit 8, batch N8 (R-HFF-55): the connection overview and the harness canvas.

- HF8-09: the connection overview only reads the harness. Cut, Paste and Delete said so there
  (HF7-08), but Add splice added a splice that the overview did not draw, and Add solder joint,
  Add connector and Connect pins opened their windows. Every Insert entry that writes into the
  harness (Add connector, Add splice, Add solder joint, Connect by signal names, Connect pins,
  Split wire, Group as cable or bundle, Ungroup cable) now changes nothing there and says so in
  the words of Cut. Wire and Arrange show the wire drawing, as before.
- HF8-29: a keyboard zoom kept a selected connector in view (VIS5-16), but a selected wire (as
  Go to, Find or the Wires tab select it), cable or pin left the view after a few Ctrl++.

Each test fails before the fix. EXAMPLE data only (a copy of the flatsat example, or invented
connectors)."""

from __future__ import annotations

import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import QApplication

from hds.gui import strings as S
from hds.gui.commands import cable_id, conn_id, wire_id
from hds.gui.main_window import MainWindow
from hds.meta import Point
from hds.yaml_writer import HarnessDoc

FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"


def _pump(times: int = 10) -> None:
    for _ in range(times):
        QApplication.processEvents()


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder, ignore=shutil.ignore_patterns("inputs"))
    return folder


# ---- HF8-09: the Insert entries on the connection overview ---------------------------------------
def _harness(doc: HarnessDoc) -> bool:
    doc.add_connector("J1", "1-4", type="EXAMPLE plug")
    doc.add_connector("J2", "1-4")
    doc.add_wire(("J1", "1"), ("J2", "1"))
    doc.add_wire(("J1", "2"), ("J2", "2"))
    doc.meta.layout["J1"] = Point(0, 0)
    doc.meta.layout["J2"] = Point(400, 0)
    return True


def _overview(window: MainWindow, qtbot: Any) -> MainWindow:
    assert window.store.apply("set-up", _harness)
    window.store.undo_stack.clear()
    window.tabs.setCurrentWidget(window.harness_page)
    window.show_overview(True)
    assert window.harness_page.currentWidget() is window.overview
    qtbot.waitUntil(lambda: window.overview.lay is not None)
    return window


def _wires(window: MainWindow) -> list[str]:
    return [wire_id(w.cable, w.wire) for w in window.store.wires()]


def _two_connectors(window: MainWindow) -> list[str]:
    return [conn_id("J1"), conn_id("J2")]


def _one_wire(window: MainWindow) -> list[str]:
    return _wires(window)[:1]


def _one_cable(window: MainWindow) -> list[str]:
    return [cable_id(window.store.wires()[0].cable)]


#: each Insert entry that writes into the harness, and the selection that lets it act
WRITERS: dict[str, Callable[[MainWindow], list[str]]] = {
    "add_connector": _two_connectors,
    "add_splice": _two_connectors,
    "add_solder_joint": _two_connectors,
    "connect_signals": _two_connectors,
    "connect_pins": _two_connectors,
    "split_wire": _one_wire,
    "group_cable": _wires,
    "group_bundle": _wires,
    "ungroup_cable": _one_cable,
}

#: the windows that the entries open
WINDOWS = {
    "add_connector": "add_connector",
    "add_solder_joint": "solder_joint",
    "connect_signals": "connect",
    "connect_pins": "connect_pins",
}


def _state(window: MainWindow) -> tuple[list[str], list[tuple[str, int]], list[str]]:
    doc = window.store.doc
    return sorted(doc.connectors), [(w.cable, w.wire) for w in doc.wires()], sorted(doc.cables)


@pytest.mark.parametrize("key", sorted(WRITERS))
def test_an_insert_entry_changes_nothing_on_the_connection_overview(
    window: MainWindow, qtbot: Any, key: str
) -> None:
    """Fails before: Add splice, Split wire and Group changed the harness from the overview, and
    Add connector, Add solder joint, Connect by signal names and Connect pins opened their
    windows there."""
    store = _overview(window, qtbot).store
    store.select(WRITERS[key](window))
    before = _state(window)
    action = window.actions_[key]
    assert action.isEnabled()  # as Cut: the menu and the button say why (HF7-08)
    action.trigger()
    _pump()
    assert _state(window) == before
    assert store.undo_stack.count() == 0 and store.is_saved
    assert key not in WINDOWS or WINDOWS[key] not in window.dialogs
    message = window.statusBar().currentMessage()
    assert message == S.OVERVIEW_REFUSED.format(what=S.OVERVIEW_REFUSED_WHAT[key]), message
    assert message.startswith(S.OVERVIEW_CUT.split(" to cut")[0])  # the words of Cut
    assert window.harness_page.currentWidget() is window.overview


def test_the_entries_act_again_on_the_wire_drawing(window: MainWindow, qtbot: Any) -> None:
    store = _overview(window, qtbot).store
    window.show_overview(False)
    sid = window.add_splice()
    assert sid is not None and sid in store.doc.connectors
    assert window.ask_solder_joint() is not None
    assert window.add_connector() is not None
    assert window.connect_pins() is not None


def test_an_open_joint_window_adds_no_joint_on_the_overview(window: MainWindow, qtbot: Any) -> None:
    """The Add solder joint window opened on the drawing stays open; its Add on the overview
    adds nothing, as the entry there."""
    store = _overview(window, qtbot).store
    window.show_overview(False)
    dialog = window.ask_solder_joint()
    assert dialog is not None
    window.show_overview(True)
    assert window.add_solder_joint(2, 1) is None
    assert sorted(store.doc.connectors) == ["J1", "J2"] and store.undo_stack.count() == 0
    what = S.OVERVIEW_REFUSED_WHAT["add_solder_joint"]
    assert window.statusBar().currentMessage() == S.OVERVIEW_REFUSED.format(what=what)


def test_the_wire_tab_and_the_drawing_are_not_refused(window: MainWindow, qtbot: Any) -> None:
    """The refusal holds where the overview shows only: Add splice from the Wires tab adds, as
    before (HF3-14), with the overview turned on for the Harness tab."""
    store = _overview(window, qtbot).store
    window.tabs.setCurrentWidget(window.wires)
    assert window.add_splice() is not None
    assert store.undo_stack.count() == 1


# ---- HF8-29: a keyboard zoom keeps the selection in view -----------------------------------------
def _mouse_away(canvas: Any) -> None:
    """The mouse away from the canvas, as after keyboard work (as in test_visual5_z5_gui)."""
    window = canvas.window().frameGeometry()
    screen = canvas.screen().geometry()
    for spot in (window.bottomRight() + QPoint(8, 8), window.topRight() + QPoint(8, 0)):
        if screen.contains(spot):
            QCursor.setPos(spot)
            break
    _pump()
    canvas.viewport().setAttribute(Qt.WidgetAttribute.WA_UnderMouse, False)


def _far_cable(doc: HarnessDoc) -> bool:
    """J1 and J2 at the left, J3 and J4 far at the bottom right with the cable K of two wires
    between them (invented connectors)."""
    for cid, x, y in (("J1", 0, 0), ("J2", 400, 0), ("J3", 3000, 2000), ("J4", 3400, 2000)):
        doc.add_connector(cid, "1-4")
        doc.meta.layout[cid] = Point(x, y)
    doc.add_wire(("J1", "1"), ("J2", "1"))
    doc.add_wire(("J3", "1"), ("J4", "1"))
    doc.add_wire(("J3", "2"), ("J4", "2"))
    far = [(w.cable, w.wire) for w in doc.wires() if w.from_connector == "J3"]
    doc.group_wires(far, bundle=False)
    return True


def _shown(canvas: Any, item: str) -> bool:
    """True when a piece of the selected `item` is drawn in the view."""
    view = canvas.mapToScene(canvas.viewport().rect()).boundingRect()
    kind, _, rest = item.partition(":")
    if kind in ("wire", "cable"):
        wires = [
            w
            for (c, n), w in canvas.wires.items()
            if (kind == "wire" and rest == f"{c}:{n}") or (kind == "cable" and rest == c)
        ]
        assert wires, item
        return any(w.mapToScene(w.path()).intersects(view) for w in wires)
    return view.intersects(canvas.items_rect([item]))


@pytest.mark.parametrize(
    ("harness", "item"),
    [("W104.yml", "wire:C2:3"), ("W104.yml", "pin:PCDU_J5:9"), ("", "cable:")],
    ids=["wire", "pin", "cable"],
)
def test_a_keyboard_zoom_keeps_the_selected_item_in_view(
    window: MainWindow, flatsat: Path, harness: str, item: str
) -> None:
    """Fails before: only a selected connector was brought back; the wire C2:3 of W104 (as in
    the audit), a pin and a cable far from the centre left the view after a few Ctrl++."""
    if harness:
        assert window.open_file(flatsat / harness)
    else:
        assert window.store.apply("set-up", _far_cable)
        cables = {w.cable for w in window.store.wires() if w.from_connector == "J3"}
        assert len(cables) == 1
        item += cables.pop()
    window.tabs.setCurrentWidget(window.harness_page)
    canvas = window.canvas
    _pump()
    canvas.fit()
    _pump()
    _mouse_away(canvas)
    assert not canvas.viewport().underMouse()
    window.store.select([item])
    _pump()
    assert _shown(canvas, item)
    for _ in range(8):
        window.zoom("in")
        _pump(2)
        assert _shown(canvas, item), (item, canvas.transform().m11())
