# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""End-to-end test of 6.43.1, fix batch C in the Workbench (R-E2EC-03, R-E2EC-07).

- E2E-H-04: a text with `&`, `<` or `>` that Graphviz cannot draw (`Smith & Sons`) was accepted
  by the Inspector and saved; neither upstream WireViz nor the Preview could draw the harness
  after that. Every edit of the Workbench goes through `DocStore.apply`, which now refuses such a
  text with what to type instead; a text that the file held already does not stop other edits.
  The Preview names the text in plain words.
- E2E-H-17: typing only `J2` in the To cell of the Wires table moved the wire to pin 1, also when
  another wire was on pin 1. It now keeps the pin of the old end and names it.

Each test fails before the fix. All values are EXAMPLE data (invented connectors)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import yaml
from PySide6.QtWidgets import QApplication

from hds.gui import strings as S
from hds.gui.commands import conn_id
from hds.gui.main_window import MainWindow
from hds.yaml_writer import HarnessDoc


def _build(d: HarnessDoc) -> bool:
    d.add_connector("J1", "1-4")
    d.add_connector("J2", "1-4")
    d.add_wire(("J1", "1"), ("J2", "1"), cable="W1")
    d.add_wire(("J1", "2"), ("J2", "2"), cable="W1")
    return True


def _done(window: MainWindow, edit: Callable[[HarnessDoc], object]) -> bool:
    """Whether the store took `edit` (`DocStore.apply` returns None when it refuses)."""
    return window.store.apply("edit", lambda d: edit(d) or True) is not None


# ---- E2E-H-04 ------------------------------------------------------------------------------------
def test_the_inspector_refuses_a_manufacturer_that_cannot_be_drawn(window: MainWindow) -> None:
    """Fails before: `Smith & Sons` was set, saved, and the harness could not be drawn."""
    assert window.store.apply("set-up", _build)
    window.tabs.setCurrentWidget(window.harness_page)
    window.store.select([conn_id("J1")])
    QApplication.processEvents()
    steps = window.store.undo_stack.count()
    assert not window.inspector.set_value("bom_manufacturer", "Smith & Sons")
    assert "manufacturer" not in window.store.doc.connectors["J1"]
    assert window.store.undo_stack.count() == steps
    message = window.statusBar().currentMessage()
    assert "the text “Smith & Sons” holds “&”, which WireViz cannot draw" in message
    assert "write “and” for “&”" in message
    assert window.inspector.set_value("bom_manufacturer", "Smith and Sons")
    assert window.store.doc.connectors["J1"]["manufacturer"] == "Smith and Sons"


def test_every_edit_path_is_refused_by_the_store(window: MainWindow) -> None:
    """A pin label typed in the Wires table, a cable type, a notes text: the store refuses each,
    so no edit path of the Workbench can leave a harness that cannot be drawn."""
    assert window.store.apply("set-up", _build)
    for edit in (
        lambda d: d.set_signal("J1", "1", "PWR&RTN"),
        lambda d: d.set_cable("W1", type="D-sub <9>"),
        lambda d: d.set_connector_notes("J2", "keep > 5 mm"),
    ):
        assert not _done(window, edit)
    assert _done(window, lambda d: d.set_signal("J1", "1", "PWR_RTN"))


def test_a_text_that_the_file_held_already_does_not_stop_other_edits(
    window: MainWindow, tmp_path: Path
) -> None:
    """A hand-written file with `A & B` opens, and its other values can be edited; the rule
    text-not-drawable names the text (Check)."""
    yml = tmp_path / "h.yml"
    data = {
        "connectors": {
            "J1": {"pins": [1, 2], "manufacturer": "A & B"},
            "J2": {"pins": [1, 2]},
        },
        "cables": {"W1": {"wirecount": 1}},
        "connections": [[{"J1": [1]}, {"W1": [1]}, {"J2": [1]}]],
    }
    yml.write_text(yaml.safe_dump(data), encoding="utf-8")
    assert window.open_file(yml)
    assert _done(window, lambda d: d.set_connector("J1", mpn="P-1"))
    assert not _done(window, lambda d: d.set_connector("J1", mpn="P<1"))


def test_the_preview_names_the_text_that_stops_the_drawing() -> None:
    """Fails before: "WireViz cannot draw this harness: Command '[PosixPath('dot'), ..." with the
    raw Graphviz text."""
    from hds.gui.preview_pane import _Job, _Relay

    data = {
        "connectors": {"J1": {"pins": [1], "notes": "a < b"}, "J2": {"pins": [1]}},
        "cables": {"W1": {"wirecount": 1}},
        "connections": [[{"J1": [1]}, {"W1": [1]}, {"J2": [1]}]],
    }
    relay = _Relay()
    got: list[str] = []
    relay.done.connect(lambda _n, _svg, problem, _w: got.append(problem))
    _Job(relay, 1, data, None).run()
    assert len(got) == 1
    assert got[0].startswith(S.PREVIEW_FAILED.format(error="Connector J1, notes: the text"))
    assert "holds “<”, which WireViz cannot draw" in got[0]
    assert "dot" not in got[0]


# ---- E2E-H-17 ------------------------------------------------------------------------------------
def test_a_connector_typed_without_a_pin_keeps_the_pin_of_the_old_end(window: MainWindow) -> None:
    """Fails before: `J2` moved W1:2 from J2:2 to J2:1, where W1:1 is, and the status said "To is
    now J2."."""
    assert window.store.apply("set-up", _build)
    assert _done(window, lambda d: d.add_connector("J3", "1-4"))
    window.tabs.setCurrentWidget(window.wires)
    model = window.wires.model
    row = model.rows_of(("W1", 2))[0]
    assert model.setData(model.index(row, 1), "J3")
    w = window.store.doc.wire("W1", 2)
    assert (w.to_connector, str(w.to_pin)) == ("J3", "2")
    assert window.statusBar().currentMessage() == S.WIRE_CELL_DONE.format(
        cable="W1", wire=2, column="To", value="J3:2"
    )


def test_a_connector_without_the_old_pin_asks_for_the_pin(window: MainWindow) -> None:
    def build(d: HarnessDoc) -> bool:
        d.add_connector("J1", "1-4")
        d.add_connector("J2", "1-4")
        d.add_connector("J5", "1-3")
        d.add_wire(("J1", "1"), ("J2", "1"), cable="W1")
        d.add_wire(("J1", "2"), ("J2", "4"), cable="W1")
        return True

    assert window.store.apply("set-up", build)
    window.tabs.setCurrentWidget(window.wires)
    model = window.wires.model
    row = model.rows_of(("W1", 2))[0]
    model.setData(model.index(row, 1), "J5")  # J5 has no pin 4: refused, the cell stays open
    assert S.END_NEEDS_PIN.format(end=S.END_TO, cid="J5", pin="1") in (
        window.statusBar().currentMessage()
    )
    w = window.store.doc.wire("W1", 2)
    assert (w.to_connector, str(w.to_pin)) == ("J2", "4")
    assert model.setData(model.index(row, 1), "J5:3")
    w = window.store.doc.wire("W1", 2)
    assert (w.to_connector, str(w.to_pin)) == ("J5", "3")
