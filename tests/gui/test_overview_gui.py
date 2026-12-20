# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""R102: the connection overview on the Harness tab (R-OVW-09 to R-OVW-12).

View > Connection overview shows the overview in place of the wire canvas and back; a click on
a grouped line selects its wires in the store (the Wires tab follows), a click on a box selects
the connector (the Inspector shows it); the tooltip of a line lists its wires; the file never
changes; it draws in the light and the dark theme; File > Export… has the tick that writes the
overview PDF. EXAMPLE data only."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import pytest
from PySide6.QtCore import QPointF, Qt
from PySide6.QtWidgets import QApplication, QGraphicsSimpleTextItem

from hds.gui import export_dialog
from hds.gui import strings as S
from hds.gui.commands import DocStore, conn_id, wire_id
from hds.gui.main_window import MainWindow
from hds.gui.overview_view import OverviewView, selection_ids
from hds.gui.theme import apply_theme
from hds.meta import PinMeta
from hds.overview import SIDE_NAMES
from hds.yaml_writer import HarnessDoc

FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"


def _harness(doc: HarnessDoc) -> None:
    for cid in ("EGSE_A", "UNIT"):
        doc.add_connector(cid, "4")
    for pin in ("1", "2"):
        doc.set_signal("EGSE_A", pin, "VBUS")
        doc.meta.pins.setdefault("EGSE_A", {})[pin] = PinMeta(role="power")
        doc.add_wire(("EGSE_A", pin), ("UNIT", pin))  # type: ignore[attr-defined]
    doc.set_signal("EGSE_A", "3", "DATA")
    doc.add_wire(("EGSE_A", "3"), ("UNIT", "3"))  # type: ignore[attr-defined]


@pytest.fixture
def view(qtbot: Any, store: DocStore) -> OverviewView:
    store.apply("set-up", _harness)
    widget = OverviewView(store)
    widget.resize(900, 600)
    qtbot.addWidget(widget)
    widget.show()
    return widget


def _line_point(view: OverviewView, text: str) -> QPointF:
    assert view.lay is not None
    route = next(r for r in view.lay.routes if r.group.text == text)
    (x0, y0), (x1, y1) = route.points[0], route.points[1]
    return QPointF((x0 + x1) / 2, (y0 + y1) / 2)


def test_the_wires_are_drawn_as_grouped_lines(view: OverviewView) -> None:
    assert view.lay is not None and not view.problem
    assert {r.group.text for r in view.lay.routes} == {"2 x power", "1 x no role"}
    assert {r.group.sub for r in view.lay.routes} == {"VBUS", "DATA"}
    assert len(view.lines) == 2 and set(view.boxes) == {"EGSE_A", "UNIT"}
    # TPL-07: the colour of the class, an unknown class dashed; both ends of a line labelled
    power = next(k for k, r in enumerate(view.lay.routes) if r.group.klass == "power")
    loose = next(k for k, r in enumerate(view.lay.routes) if r.group.klass == "unknown")
    assert view.lines[power].pen().color() == view.colour_of("power")
    assert view.lines[power].pen().style() == Qt.PenStyle.SolidLine
    assert view.lines[loose].pen().style() == Qt.PenStyle.DashLine
    assert all(len(r.labels) == 2 for r in view.lay.routes)


def test_a_click_on_a_line_selects_its_wires(view: OverviewView, store: DocStore) -> None:
    pos = view.mapFromScene(_line_point(view, "2 x power"))
    from pytestqt.qtbot import QtBot

    QtBot.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, pos=pos)
    want = set(selection_ids(next(r.group for r in view.lay.routes if r.group.count == 2)))  # type: ignore[union-attr]
    assert set(store.selection) == want and len(want) == 2
    assert all(item.startswith("wire:") for item in want)
    vbus = next(k for k, r in enumerate(view.lay.routes) if r.group.count == 2)  # type: ignore[union-attr]
    assert view.lines[vbus].pen().widthF() > 3  # marked as selected


def test_a_click_on_a_box_selects_the_connector(view: OverviewView, store: DocStore) -> None:
    place = view.lay.place_of("UNIT")  # type: ignore[union-attr]
    assert place is not None
    assert view.key_at(QPointF(place.x + 5, place.y + place.height - 5)) == "node:UNIT"
    assert view.choose("node:UNIT") == [conn_id("UNIT")]
    assert view.choose("node:EGSE_A", add=True) == [conn_id("UNIT"), conn_id("EGSE_A")]


def test_the_tooltip_of_a_line_lists_its_wires(view: OverviewView) -> None:
    vbus = next(k for k, r in enumerate(view.lay.routes) if r.group.count == 2)  # type: ignore[union-attr]
    tip = view.lines[vbus].toolTip()
    assert "2 x power" in tip and "EGSE_A.1 – UNIT.1" in tip and "EGSE_A.2 – UNIT.2" in tip


def test_the_view_follows_the_document(view: OverviewView, store: DocStore, qtbot: Any) -> None:
    store.apply("wire", lambda d: d.add_wire(("EGSE_A", "4"), ("UNIT", "4")))
    qtbot.waitUntil(lambda: any(r.group.count == 2 and r.group.klass == "unknown"
                                for r in view.lay.routes))  # type: ignore[union-attr]  # fmt: skip


@pytest.mark.parametrize("theme", ["light", "dark"])
@pytest.mark.parametrize("ratio", [1.0, 2.0])
def test_it_draws_in_both_themes(view: OverviewView, theme: str, ratio: float) -> None:
    app = QApplication.instance()
    assert isinstance(app, QApplication)
    apply_theme(app, theme)
    try:
        view.refresh()
        image = view.grab().toImage()
        assert not image.isNull()
        assert view.backgroundBrush().color() != view.colour_of(None)
        assert len(view.lines) == 2
        view.scale(ratio, ratio)
    finally:
        apply_theme(app, "light")


def test_the_menu_entry_switches_the_harness_tab(
    window: MainWindow, tmp_path: Path, qtbot: Any
) -> None:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder, ignore=shutil.ignore_patterns("inputs"))
    yml = folder / "W201.yml"
    window.open_file(yml)
    before = yml.read_bytes()
    act = window.actions_["connection_overview"]
    assert act.isCheckable() and not act.isChecked() and act.isEnabled()
    assert act.text() == S.ACTIONS["connection_overview"][0]
    act.trigger()
    assert window.harness_page.currentWidget() is window.overview
    assert not window.filter_box.isVisible()
    ov = window.overview
    qtbot.waitUntil(lambda: ov.lay is not None)
    texts = {(r.group.a, r.group.text) for r in ov.lay.routes}  # type: ignore[union-attr]
    assert ("S1", "2 x power") in texts  # the two outputs of the solder joint S1
    window.zoom("in")
    window.zoom("fit")
    ov.choose(next(f"group:{k}" for k, r in enumerate(ov.lay.routes) if r.group.a == "S1"))  # type: ignore[union-attr]
    assert set(window.store.selection) == {wire_id("W2", 1), wire_id("W2", 2)}
    ov.choose("node:PCDU_J7")
    assert window.inspector.isVisible()
    act.trigger()
    assert window.harness_page.currentWidget() is window.canvas
    window.show_overview(True)
    window.start_wire()  # a wire is drawn on the canvas
    assert window.harness_page.currentWidget() is window.canvas and not act.isChecked()
    window.canvas.stop_wire()
    assert yml.read_bytes() == before  # the file never changes


def test_the_face_side_words_are_those_of_the_inspector() -> None:
    assert SIDE_NAMES == S.FACE_SIDES


def test_the_export_window_offers_the_overview_pdf(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder, ignore=shutil.ignore_patterns("inputs"))
    window.open_file(folder / "W201.yml")
    got: dict[str, object] = {}

    def fake(yml: Path, out: Path, **kwargs: object) -> export_dialog.ExportResult:
        got.update(kwargs)
        return export_dialog.ExportResult(out, yml.stem)

    monkeypatch.setattr(export_dialog, "export_harness", fake)
    monkeypatch.setattr(export_dialog.ExportDialog, "_open_errors", lambda self: 0)
    dialog = window.show_export()
    assert not dialog.overview_tick.isChecked()  # off by default
    assert dialog.overview_tick.text() == S.EXPORT_OVERVIEW
    dialog.folder.edit.setText(str(tmp_path / "out"))
    dialog.export(wait=True)
    assert got["overview_pdf"] is False
    dialog.overview_tick.setChecked(True)
    dialog.export(wait=True)
    assert got["overview_pdf"] is True


def test_the_view_says_what_the_circled_number_counts(view: OverviewView) -> None:
    """VIS6-04: the circled number is the No. of used Connectors of the plan, not the BOM Id;
    a line under the picture and the tooltip of the number say so."""
    from hds.overview import item_note

    assert view.ov is not None
    note = item_note(view.ov)
    assert note is not None  # each box of the fixture has a number
    texts = [i.text() for i in view.scene().items() if isinstance(i, QGraphicsSimpleTextItem)]
    assert note in texts
    assert "not the BOM Id" in S.OVERVIEW_ITEM_TIP
