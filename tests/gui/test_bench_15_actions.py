# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The bench harness (tests/fixtures/bench.yml: two connectors, a splice, five wires in four
cables) is made from an empty window in at most 15 user actions.

Counting rule: one click on a button, a menu item, a toolbar button or a tab is one action; one
dialog submit (the fields typed and the submit click) is one action; one paste is one action;
one file dialog answer is one action."""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QFileDialog

from hds.adapter import load_harness
from hds.gui.add_connector_dialog import AddConnectorDialog
from hds.gui.main_window import MainWindow
from hds.yaml_writer import HarnessDoc, connection_set, harness_connections

BUDGET = 15

WIRE_LIST = """\
From\tTo\tCable\tSignal\tColour\tGauge\tLength
J1:1\tJ2:1\tW1\t\tRD\t0.5 mm2\t1.2
J1:2\tJ2:2\tW2\t\tBK\t0.5 mm2\t1.2
J1:3\tJ2:3\tC1\t\tWH\t0.25 mm2\t1.2
J1:4\tJ2:4\tC1\t\tGN\t0.25 mm2\t1.2
J2:5\tS1\tW3\t\tGNYE\t0.5 mm2\t0.3
"""


class Actions:
    def __init__(self) -> None:
        self.log: list[str] = []

    def __call__(self, what: str) -> None:
        self.log.append(what)
        QApplication.processEvents()


def _ends(doc: HarnessDoc) -> set[tuple[str, frozenset[tuple[str | None, str | None]]]]:
    return {
        (w.cable, frozenset({(w.from_connector, w.from_pin), (w.to_connector, w.to_pin)}))
        for w in doc.wires()
    }


def test_bench_in_15_actions(
    window: MainWindow,
    bench_yml: Path,
    tmp_path: Path,
    qtbot: object,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    act = Actions()

    add = window.toolbar.widgetForAction(window.actions_["add_connector"])
    qtbot.mouseClick(add, Qt.MouseButton.LeftButton)  # type: ignore[attr-defined]
    act("click Add connector on the toolbar")
    dialog = window.dialogs["add_connector"]
    assert isinstance(dialog, AddConnectorDialog)
    for cid, pins, subtype in (("J1", "1-4", "female"), ("J2", "1-5", "male")):
        assert dialog.name.text() == cid  # the dialog proposes the next name
        dialog.pins.setText(pins)
        dialog.type.setText("D-sub")
        dialog.subtype.setText(subtype)
        qtbot.mouseClick(dialog.add_button, Qt.MouseButton.LeftButton)  # type: ignore[attr-defined]
        act(f"submit connector {cid}")
    qtbot.mouseClick(dialog.close_button, Qt.MouseButton.LeftButton)  # type: ignore[attr-defined]
    act("close the dialog")
    assert not dialog.isVisible()

    window.actions_["add_splice"].trigger()
    act("toolbar Add splice")

    window.tabs.setCurrentWidget(window.wires)
    act("click the Wires tab")
    assert window.wires.paste_text(WIRE_LIST)
    act("paste the wire list")

    out = tmp_path / "bench_made.yml"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: (str(out), ""))
    window.actions_["save_as"].trigger()
    act("File > Save as")
    act("file dialog: answer the file name")

    print(f"\nbench actions: {len(act.log)} of {BUDGET}: {act.log}")
    assert len(act.log) <= BUDGET
    assert window.store.is_saved and out.is_file()

    # WireViz reads the saved file, and it has the connections of the bench harness
    made = load_harness(out)
    assert {c.id for c in made.connectors()} == {"J1", "J2", "S1"}
    bench = HarnessDoc.load(bench_yml)
    saved = HarnessDoc.load(out)
    assert _ends(saved) == _ends(bench)
    assert connection_set(list(harness_connections(saved.data))) == connection_set(
        list(harness_connections(bench.data))
    )
    for cable in ("W1", "W2", "C1", "W3"):
        for key in ("colors", "gauge", "length"):
            assert saved.cables[cable].get(key) == bench.cables[cable].get(key), (cable, key)
