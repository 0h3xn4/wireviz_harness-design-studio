# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""A harness made from a link, in the Workbench (V645-B-01, -02, -03): New harness… offers the
pins of each end without a library device (one per line of the link type), the Harness tab puts
the from-block left and the to-block right, the Inspector of a connector has a Pins field, and
a block that gets pins ("+ pin", the Pins field) pushes the blocks under it down instead of
growing over them. The devices and values are EXAMPLE data."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QLineEdit

from hds.block_harness import EndChoice
from hds.blocks import FILE_NAME
from hds.gui import strings as S
from hds.gui.block_harness_commands import LinkHarnessDialog
from hds.gui.commands import DocStore
from hds.gui.harness_arrange import ROW_GAP
from hds.gui.harness_canvas import HarnessCanvas
from hds.gui.harness_canvas_items import ROW, AddPinItem
from hds.gui.main_window import MainWindow
from hds.meta import Point
from hds.yaml_writer import HarnessDoc

PLAN = """\
format: 1
title: Camera recorder (EXAMPLE)
blocks:
  DREC: {type: flight, models: [FM]}
  CAM: {type: flight, models: [FM]}
interfaces:
- {id: IF-1, from: DREC, to: CAM, name: Video, type: data}
"""


def _build_stack(d: HarnessDoc) -> None:
    d.add_connector("CAM", "1")
    d.add_connector("DREC", "1")
    d.meta.layout["CAM"] = Point(0, 0)
    d.meta.layout["DREC"] = Point(0, 100)


def _stacked(store: DocStore) -> None:
    """CAM over DREC, 30 px apart, as the finding's walk left them (V645-B-02)."""

    store.apply("Set up", _build_stack)
    store.undo_stack.clear()


@pytest.fixture
def canvas(qtbot: Any, store: DocStore) -> HarnessCanvas:
    view = HarnessCanvas(store)
    _stacked(store)
    qtbot.addWidget(view)
    view.resize(900, 700)
    view.show()
    qtbot.waitExposed(view)
    view.fit()
    return view


def _gap(view: HarnessCanvas) -> float:
    """The space between the bottom of CAM and the top of DREC."""
    return view.block("DREC").pos().y() - view.block("CAM").sceneBoundingRect().bottom()


def _plus(view: HarnessCanvas, cid: str) -> AddPinItem:
    return next(c for c in view.block(cid).rows.childItems() if isinstance(c, AddPinItem))


def test_plus_pin_pushes_the_block_below_down(qtbot: Any, canvas: HarnessCanvas) -> None:
    """V645-B-02: three real clicks on CAM's "+ pin" give CAM 4 pins; before, the second pin
    made CAM overlap DREC and the third click selected DREC."""
    store = canvas.store
    for n in range(3):
        plus = _plus(canvas, "CAM")
        at = canvas.mapFromScene(plus.sceneBoundingRect().center())
        qtbot.mouseClick(canvas.viewport(), Qt.MouseButton.LeftButton, pos=at)
        QApplication.processEvents()
        assert store.doc.pins("CAM") == [str(p) for p in range(1, n + 3)]
    assert _gap(canvas) == pytest.approx(ROW_GAP, abs=1)  # the gap of Arrange, not overlapping
    moved = store.doc.meta.layout["DREC"].y
    assert moved > 100
    assert store.undo_stack.count() == 3  # one step per pin, with the move
    store.undo_stack.undo()
    assert store.doc.meta.layout["DREC"].y == moved - ROW


def test_a_block_far_enough_below_stays(qtbot: Any, canvas: HarnessCanvas) -> None:
    store = canvas.store
    store.apply("Move", lambda d: d.meta.layout.__setitem__("DREC", Point(0, 400)))
    canvas.room_for_pins(store.doc, {"CAM": 1})  # asks nothing of a far block
    pin = store.apply("Add", lambda d: canvas._add_pin(d, "CAM"))
    assert pin == "2" and store.doc.meta.layout["DREC"] == Point(0, 400)


def test_the_inspector_has_a_pins_field(window: MainWindow) -> None:
    """V645-B-01: the count of pins in the Inspector; a larger one adds pins (with room made
    under the block), a smaller one is refused with the way to remove a pin."""

    def build(d: HarnessDoc) -> None:
        _build_stack(d)
        d.add_splice("S1")

    window.store.apply("Set up", build)
    window.store.undo_stack.clear()
    QApplication.processEvents()
    window.store.select(["conn:CAM"])
    QApplication.processEvents()
    ins = window.inspector
    editor = ins.editors["pins"]
    assert isinstance(editor, QLineEdit) and editor.text() == "1"
    assert editor.toolTip() == S.PIN_COUNT_TIP
    assert ins.set_value("pins", "4")
    assert window.store.doc.pins("CAM") == ["1", "2", "3", "4"]
    QApplication.processEvents()
    assert _gap(window.canvas) == pytest.approx(ROW_GAP, abs=1)
    assert window.store.undo_stack.count() == 1
    messages: list[str] = []
    window.store.message.connect(messages.append)
    assert not ins.set_value("pins", "2")
    assert window.store.doc.pins("CAM") == ["1", "2", "3", "4"]
    assert "CAM has 4 pins" in messages[-1] and "Delete" in messages[-1]
    window.store.select(["conn:S1"])  # a splice has its one pin
    QApplication.processEvents()
    assert "pins" not in window.inspector.editors


def test_the_new_harness_window_offers_the_pins_of_an_end(qtbot: Any) -> None:
    ends = [EndChoice("DREC", pins="1-5"), EndChoice("CAM", pins="1-5")]
    dialog = LinkHarnessDialog(["IF-1"], ["FM"], "FM", ends)
    qtbot.addWidget(dialog)
    assert dialog.pins["DREC"].text() == "1-5"
    assert dialog.pins["CAM"].accessibleName() == S.BLK_NEW_PINS.format(block="CAM")
    dialog.pins["CAM"].setText("A, B, GND")
    assert dialog.ends() == [EndChoice("DREC", pins="1-5"), EndChoice("CAM", pins="A, B, GND")]
    from hds.gui.a11y import unnamed

    assert not unnamed(dialog)


def test_a_harness_of_a_link_has_its_pins_and_its_ends_apart(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """V645-B-01 and -03 in a blank project with no connector library: the link type names 4
    lines, so each end gets 4 pins; DREC (from) stands left of CAM (to), although CAM comes
    first by name."""
    project = tmp_path / "camproj"
    (project / "config").mkdir(parents=True)
    (project / FILE_NAME).write_text(PLAN, encoding="utf-8")
    types = {"interface_types": {"data": {"lines": ["D+", "D-", "PWR", "GND"]}}}
    (project / "config" / "types.json").write_text(json.dumps(types), encoding="utf-8")
    blocks = window.show_block_diagram(project)
    assert blocks is not None
    QApplication.processEvents()
    offered: list[list[EndChoice]] = []

    def answer(
        ids: list[str], kinds: list[str], ends: list[EndChoice]
    ) -> tuple[str | None, list[EndChoice]]:
        offered.append(ends)
        return "FM", ends

    monkeypatch.setattr(blocks, "ask_new_harness", answer)
    blocks.canvas.select(["interface:IF-1"])
    blocks.actions_["new_harness"].trigger()
    QApplication.processEvents()
    assert offered == [[EndChoice("DREC", pins="1-4"), EndChoice("CAM", pins="1-4")]]
    doc = window.store.doc
    assert doc.pins("DREC") == ["1", "2", "3", "4"] and doc.pins("CAM") == ["1", "2", "3", "4"]
    assert doc.meta.connectors["DREC"].plan_side == "near"
    window.canvas.sync()
    left, right = window.canvas.block("DREC"), window.canvas.block("CAM")
    assert left.sceneBoundingRect().right() < right.sceneBoundingRect().left()
