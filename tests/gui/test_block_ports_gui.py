# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The ports of the blocks on the canvases (puzzle pieces): the connectors of the library device
of a block, drawn as tabs on its edge where its links meet it; a drag from a port to another
block snaps to the port that fits, adds a link named after the interface of the port in the
editor, and takes the planned link with those end connectors on the System tab. Any port can
still go to any block. The devices and values are EXAMPLE data."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from hds.block_harness import EndChoice
from hds.blocks import FILE_NAME, load_blocks
from hds.gui.block_canvas import BlockCanvas
from hds.gui.block_editor import BlockEditor
from hds.gui.main_window import MainWindow
from hds.library import import_device

ROOT = Path(__file__).resolve().parents[2]
TABLE = ROOT / "tests" / "fixtures" / "devices" / "obc_example.csv"

PLAN = """\
format: 1
title: Ports (EXAMPLE)
blocks:
  OBC: {type: flight, models: [FM], x: 0, y: 0, width: 200, height: 80}
  Payload: {type: flight, models: [FM], x: 400, y: 0, width: 200, height: 80}
  PCDU: {type: flight, models: [FM], x: 0, y: 260, width: 200, height: 80}
interfaces:
- {id: IF-1, from: OBC, to: Payload, name: UART1 (EXAMPLE), type: data}
"""


@pytest.fixture
def project(tmp_path: Path) -> Path:
    folder = tmp_path / "project"
    (folder / "config").mkdir(parents=True)
    (folder / "config" / "library.json").write_text(json.dumps({"folder": "lib"}), "utf-8")
    for device in ("OBC", "Payload"):  # the same connectors, for the example
        import_device(TABLE, folder / "config" / "lib", device)
    (folder / FILE_NAME).write_text(PLAN, encoding="utf-8")
    return folder


def _editor(window: MainWindow, project: Path) -> BlockEditor:
    blocks = window.show_block_diagram(project)
    assert blocks is not None and blocks is window.system.editor
    QApplication.processEvents()
    return blocks


def _view_point(canvas: BlockCanvas, scene: QPointF) -> QPoint:
    return canvas.mapFromScene(scene)


def test_the_blocks_show_the_connectors_of_their_device(window: MainWindow, project: Path) -> None:
    canvas = _editor(window, project).canvas
    assert sorted(canvas.port_items) == [
        ("OBC", "J1"),
        ("OBC", "J101"),
        ("OBC", "J102"),
        ("Payload", "J1"),
        ("Payload", "J101"),
        ("Payload", "J102"),
    ]
    # the port of IF-1 sits where its line meets the block: the right edge of OBC
    item, at = canvas.port_items[("OBC", "J101")]
    assert at.x() == pytest.approx(200.0)
    assert "UART1 (EXAMPLE)" in item.toolTip() and "Planned: IF-1" in item.toolTip()
    # a free port waits on the bottom edge, outlined
    free, spot = canvas.port_items[("OBC", "J102")]
    assert spot.y() == pytest.approx(80.0) and "Free" in free.toolTip()
    assert free.pen().style() == Qt.PenStyle.DashLine
    assert canvas.port_at(at) == ("OBC", "J101")
    assert "PCDU" not in {b for b, _ in canvas.port_items}  # no device: no ports


def test_a_drag_from_a_port_snaps_to_the_port_that_fits(window: MainWindow, project: Path) -> None:
    blocks = _editor(window, project)
    canvas = blocks.canvas
    canvas.resize(900, 600)
    canvas.fit()
    QApplication.processEvents()
    got: list[tuple[str, str, object, object]] = []
    canvas.port_link_requested.disconnect()
    canvas.port_link_requested.connect(lambda a, b, p, q: got.append((a, b, p, q)))
    _item, start = canvas.port_items[("OBC", "J102")]
    end = QPointF(500.0, 40.0)  # the middle of Payload, on no port
    vp = canvas.viewport()
    QTest.mousePress(
        vp, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, _view_point(canvas, start)
    )
    QTest.mouseMove(vp, _view_point(canvas, QPointF(300.0, 40.0)))
    QTest.mouseMove(vp, _view_point(canvas, end))
    assert canvas._ghosts  # the line, the target and the port that fits light up
    QTest.mouseRelease(
        vp, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, _view_point(canvas, end)
    )
    assert got == [("OBC", "Payload", "J102", "J102")]  # snapped to the CAN port
    assert canvas.snapped_port("OBC", None, "Payload", end) is None  # no port: no snap


def test_a_port_link_in_the_editor_is_named_after_the_port(
    window: MainWindow, project: Path
) -> None:
    blocks = _editor(window, project)
    iid = blocks.port_link("OBC", "Payload", "J102", "J102", kind="data")
    assert iid == "IF-2"
    new = blocks.diagram.interface("IF-2")
    assert new is not None and new.name == "CAN (EXAMPLE)" and new.type == "data"
    assert "Both ports" in blocks.last_message
    # both ports serve it now: no connector is written into the diagram
    ports = blocks.canvas.ports
    assert [p.links for p in ports["OBC"] if p.connector == "J102"] == [("IF-2",)]
    # written at once (no Save)
    assert not blocks.is_modified()
    assert "J102" not in (project / FILE_NAME).read_text(encoding="utf-8")
    assert load_blocks(project / FILE_NAME).interface("IF-2") is not None
    # any port to any block: a port without a fitting partner still links, unnamed if needed
    other = blocks.port_link("OBC", "PCDU", "J1", None, kind="power")
    link = blocks.diagram.interface(other or "")
    assert link is not None and link.name == "Interdeck (EXAMPLE)"


def test_a_link_from_a_port_let_go_on_empty_ground_is_named_after_the_port(
    window: MainWindow, project: Path
) -> None:
    """R37: the loose end of a link from a port is a new block, the link named after the port."""
    blocks = _editor(window, project)
    assert blocks.link_to_ground("OBC", "J102", 900.0, 400.0, kind="data") == "Unit"
    new = blocks.diagram.interface("IF-2")
    assert new is not None and new.ends == ("OBC", "Unit") and new.name == "CAN (EXAMPLE)"
    assert load_blocks(project / FILE_NAME).block("Unit") is not None


def test_a_drag_on_the_system_tab_starts_the_harness_with_those_ports(
    window: MainWindow, project: Path
) -> None:
    assert window.open_project(project)
    tab = window.system
    assert ("OBC", "J101") in tab.canvas.port_items
    asked: list[list[EndChoice]] = []

    def answer(
        ids: list[str], kinds: list[str], ends: list[EndChoice]
    ) -> tuple[str, list[EndChoice]]:
        asked.append(ends)
        return "FM", ends

    editor = tab.editor
    assert editor is not None
    editor.ask_new_harness = answer  # type: ignore[method-assign]
    # the dragged ports serve the planned link IF-1: the drag builds it, it adds no link
    assert editor.port_link("OBC", "Payload", "J101", "J101") == "IF-1"
    assert [i.id for i in editor.diagram.interfaces] == ["IF-1"]
    assert editor.canvas.selected == ["interface:IF-1"]
    ends = {e.block: e.connectors for e in asked[0]}
    assert ends == {"OBC": ("J101",), "Payload": ("J101",)}
    doc = window.store.doc
    assert doc.meta.harness.implements == ("IF-1",)
    assert sorted(doc.connectors) == ["OBC_J101", "Payload_J101"]  # the two dragged ports
