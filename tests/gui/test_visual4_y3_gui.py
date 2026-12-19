# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Visual audit 4, batch Y3: the colours of the pin face (VIS4-03), the check mark of a checked
menu item with an icon (VIS4-09), the height of the part note of the Inspector (VIS4-10), and the
title and the Pins table of the pin face (VIS4-26). EXAMPLE data only."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import pytest
from PySide6.QtCore import QPoint
from PySide6.QtGui import QAction, QColor, QImage
from PySide6.QtWidgets import QApplication, QMenu

from hds.adapter import load_harness
from hds.gui import strings as S
from hds.gui.commands import DocStore, conn_id
from hds.gui.icons import icon
from hds.gui.inspector import Inspector
from hds.gui.main_window import MainWindow
from hds.gui.overview_view import OverviewView
from hds.gui.pin_face_view import FacePanel, pin_classes
from hds.gui.theme import apply_theme, current_theme
from hds.overview import overview
from hds.yaml_writer import HarnessDoc

FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"
THEMES = ("light", "dark")


def _pump(times: int = 10) -> None:
    for _ in range(times):
        QApplication.processEvents()


def _connector(
    doc: HarnessDoc, signals: list[str], roles: dict[str, str], rows: str, wired: int
) -> None:
    """J1 (a pin insert) with `signals` on its pins, the first `wired` pins wired to J2, the
    stated `roles` and the face `rows`."""
    n = len(signals)
    doc.add_connector("J1", str(n))
    doc.set_connector("J1", type="D-sub", subtype="male")
    doc.add_connector("J2", str(n))
    for i, signal in enumerate(signals, 1):
        if signal:
            doc.set_signal("J1", str(i), signal)
        if i <= wired:
            doc.add_wire(("J1", str(i)), ("J2", str(i)))  # type: ignore[attr-defined]
    doc.meta.connectors["J1"] = doc.meta.connector("J1").read("connectors.J1", {"rows": rows})
    for pin, role in roles.items():
        doc.meta.pins.setdefault("J1", {})[pin] = doc.meta.pin("J1", pin).read(
            f"pins.J1.{pin}", {"role": role}
        )


def _face(qtbot: Any, store: DocStore) -> FacePanel:
    panel = FacePanel(store, "J1", roles=dict, set_rows=lambda _c: None)
    qtbot.addWidget(panel)
    panel.resize(420, panel.heightForWidth(420) if panel.hasHeightForWidth() else 600)
    panel.show()
    _pump()
    return panel


def _pin_colours(panel: FacePanel) -> dict[str, QColor]:
    """The colour painted inside each pin (left of its number), read from the picture."""
    picture = panel.picture
    width = 420
    height = picture.heightForWidth(width)
    picture.resize(width, height)
    image = QImage(width, height, QImage.Format.Format_ARGB32)
    image.fill(0)
    picture.render(image)
    radius = picture._pitch(width) * 0.42
    out: dict[str, QColor] = {}
    assert picture.face is not None
    for place in picture.face.places:
        c = picture.centre_of(place.pin)
        assert c is not None
        out[place.pin] = image.pixelColor(int(c.x() - radius * 0.7), int(c.y()))
    return out


# ---- VIS4-03 ---------------------------------------------------------------------------------
@pytest.mark.parametrize("mode", THEMES)
def test_a_face_with_eight_groups_repeats_no_colour(
    qtbot: Any, qapp: QApplication, store: DocStore, mode: str
) -> None:
    """Two roles and six signal names: eight groups, eight colours, eight legend entries (the
    six places of the palette were dealt out in pin order and repeated from the seventh group)."""
    signals = ["V28", "V28_RTN", "SENSE_1", "SENSE_2", "TM_1", "TM_2", "CAN_H", "CAN_L"]
    roles = {"1": "power", "2": "return"}
    store.apply("set-up", lambda d: _connector(d, signals, roles, "1:4 / 5:8", wired=8))
    apply_theme(qapp, mode)
    try:
        panel = _face(qtbot, store)
        colours = _pin_colours(panel)
        assert len({c.name() for c in colours.values()}) == 8, colours
        entries = panel.picture.legend_items()
        assert len(entries) == 8
        assert len({token for token, *_ in entries}) == 8  # no two entries share a colour
    finally:
        apply_theme(qapp, "light")


def test_signal_names_past_the_palette_share_one_dashed_entry(qtbot: Any, store: DocStore) -> None:
    """Ten signal names: six palette colours, then one entry for the rest (neutral fill, dashed
    outline) that names them; the tooltip of each pin names its signal."""
    signals = [f"S{i}" for i in range(1, 11)]
    store.apply("set-up", lambda d: _connector(d, signals, {}, "1:5 / 6:10", wired=10))
    panel = _face(qtbot, store)
    entries = panel.picture.legend_items()
    looks = [(token, dashed) for token, dashed, _text, _hollow in entries]
    assert len(looks) == len(set(looks)) == 7
    # each signal name with its group number (A11Y-08)
    others = S.FACE_LEGEND_OTHER.format(names="7 S7, 8 S8, 9 S9, 10 S10")
    assert entries[-1][1] and entries[-1][2] == others
    assert "Signal: S9" in panel.picture.pins["9"].tip
    palette = [token for token, dashed, *_ in entries if not dashed]
    assert len(set(palette)) == 6


@pytest.mark.parametrize("mode", THEMES)
def test_a_role_pin_has_the_colour_of_the_overview(
    qtbot: Any, qapp: QApplication, store: DocStore, mode: str
) -> None:
    """The first pin is a return: it is painted in the return colour of the overview, not in
    the first colour of the palette; the power pin in the power colour, in both themes."""
    signals = ["GND", "V28", "CAN_H", "CAN_L"]
    roles = {"1": "return", "2": "power"}
    store.apply("set-up", lambda d: _connector(d, signals, roles, "1:4", wired=4))
    apply_theme(qapp, mode)
    try:
        panel = _face(qtbot, store)
        colours = _pin_colours(panel)
        assert colours["1"].name() == OverviewView.colour_of("return").name()
        assert colours["2"].name() == OverviewView.colour_of("power").name()
        assert colours["1"].name() == current_theme().color("class.return").name()
        assert "Colour: return" in panel.picture.pins["1"].tip
    finally:
        apply_theme(qapp, "light")


@pytest.mark.parametrize("name", sorted(p.name for p in FLATSAT.glob("*.yml")))
def test_every_pin_has_the_class_of_the_overview(name: str) -> None:
    """The face reads the class of each pin as the connection overview does (the net class of a
    wired pin, else the stated role), for every connector of the flatsat example."""
    store = DocStore()
    store.open(FLATSAT / name)
    ov = overview(load_harness(FLATSAT / name))
    for cid, classes in ov.pin_classes.items():
        mine = pin_classes(store, cid)
        assert {p: k for p, k in classes.items() if k != "unknown"} == {
            p: k for p, k in mine.items() if k != "unknown"
        }, cid


# ---- VIS4-09 ---------------------------------------------------------------------------------
def _row(menu: QMenu, action: QAction) -> QImage:
    menu.popup(QPoint(40, 40))
    _pump()
    image = menu.grab(menu.actionGeometry(action)).toImage()
    menu.hide()
    _pump()
    return image


@pytest.mark.parametrize("mode", THEMES)
def test_a_checked_menu_item_with_an_icon_shows_that_it_is_on(
    qtbot: Any, qapp: QApplication, mode: str
) -> None:
    """A checkable action with an icon drew its icon in place of the check box and looked the
    same on and off; the checked icon now has a frame (every such action: one style rule)."""
    apply_theme(qapp, mode)
    try:
        menu = QMenu()
        qtbot.addWidget(menu)
        action = menu.addAction(icon("overview"), "Connection overview")
        action.setCheckable(True)
        off = _row(menu, action)
        action.setChecked(True)
        on = _row(menu, action)
        assert off.size() == on.size() and off != on
    finally:
        apply_theme(qapp, "light")


def test_view_connection_overview_shows_that_it_is_on(qtbot: Any, tmp_path: Path) -> None:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)
    win = MainWindow()
    qtbot.addWidget(win)
    win.resize(1280, 736)
    win.show()
    assert win.open_file(folder / "W101.yml")
    action = win.actions_["connection_overview"]
    assert action.isCheckable() and not action.icon().isNull()
    menu = next(a.menu() for a in win.menuBar().actions() if a.text().replace("&", "") == "View")
    assert isinstance(menu, QMenu)
    win.show_overview(False)
    off = _row(menu, action)
    win.show_overview(True)
    on = _row(menu, action)
    assert action.isChecked() and off != on
    win.show_overview(False)


# ---- VIS4-10 ---------------------------------------------------------------------------------
def test_the_part_note_gets_the_height_it_needs(qtbot: Any, tmp_path: Path) -> None:
    """Four wires of a part with a long note: the note was 80 px high for 144 px of text, so its
    first and last lines were cut (the last one names a generic part)."""
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)
    win = MainWindow()
    qtbot.addWidget(win)
    win.resize(1366, 736)
    win.show()
    assert win.open_file(folder / "W101.yml")
    win.set_config_dir(folder / "config")
    for selection in (
        ["wire:W1:1"],
        [f"wire:{c}:{k}" for c in win.store.doc.cables for k in ("1", "2")],
    ):
        win.store.select(selection)
        _pump(20)
        note = win.inspector.part_note
        assert note is not None and note.isVisibleTo(win.inspector) and note.text()
        assert note.heightForWidth(note.width()) <= note.height(), selection


# ---- VIS4-26 ---------------------------------------------------------------------------------
def test_the_face_title_names_the_connector_and_the_pins_table_does_not_scroll(
    qtbot: Any, store: DocStore
) -> None:
    signals = [f"S{i}" for i in range(1, 16)]
    store.apply("set-up", lambda d: _connector(d, signals, {}, "1:8 / 9:15", wired=4))
    inspector = Inspector(store)
    qtbot.addWidget(inspector)
    inspector.resize(360, 700)
    inspector.show()
    store.select([conn_id("J1")])
    _pump()
    face = inspector.face_panel
    assert face is not None and face.picture.title == "J1 (pin insert)"
    assert not any(side in face.picture.title for side in S.FACE_SIDES.values())
    panel = inspector.pin_panel
    assert panel is not None
    table = panel.table
    assert table.model().rowCount() == 15
    assert table.verticalScrollBar().maximum() == 0  # every row shows; the Inspector scrolls
    assert table.rowAt(table.viewport().height() - 1) in (-1, 14)
    store.apply("add a pin", lambda d: d.add_pin("J1"))
    _pump()
    table = inspector.pin_panel.table  # type: ignore[union-attr]
    assert table.model().rowCount() == 16 and table.verticalScrollBar().maximum() == 0
