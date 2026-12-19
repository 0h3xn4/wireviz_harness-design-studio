# SPDX-License-Identifier: GPL-3.0-only
"""The Harness canvas: blocks, pin dots, wires by drag and by wire mode, moves, selection and the
inline editors. Every change is one undo step of the store."""

from __future__ import annotations

from typing import Any

import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtWidgets import QApplication

from hds.gui.commands import DocStore
from hds.gui.harness_canvas import HarnessCanvas
from hds.gui.harness_canvas_items import AddPinItem, PinField, wire_colours
from hds.yaml_writer import HarnessDoc


def two_connectors(store: DocStore) -> None:
    def build(d: HarnessDoc) -> None:
        d.add_connector("J1", "1-4", type="D-sub")
        d.add_connector("J2", "1-4")
        d.add_splice("S1")

    store.apply("Set up", build)
    store.undo_stack.clear()


@pytest.fixture
def canvas(qtbot: Any, store: DocStore) -> HarnessCanvas:
    two_connectors(store)
    view = HarnessCanvas(store)
    qtbot.addWidget(view)
    view.resize(1100, 700)
    view.show()
    qtbot.waitExposed(view)
    view.fit()
    return view


def at(view: HarnessCanvas, p: QPointF) -> QPoint:
    return view.mapFromScene(p)


def drag(qtbot: Any, view: HarnessCanvas, a: QPointF, b: QPointF, steps: int = 4) -> None:
    vp = view.viewport()
    qtbot.mousePress(vp, Qt.MouseButton.LeftButton, pos=at(view, a))
    for i in range(1, steps + 1):
        qtbot.mouseMove(vp, at(view, a + (b - a) * (i / steps)))
    qtbot.mouseRelease(vp, Qt.MouseButton.LeftButton, pos=at(view, b))
    QApplication.processEvents()


def dot_pos(view: HarnessCanvas, cid: str, pin: str, side: int = 1) -> QPointF:
    return view.pin_dot(cid, pin, side).scenePos()


def test_one_block_per_connector_with_dots_on_both_sides(canvas: HarnessCanvas) -> None:
    assert set(canvas.blocks) == {"J1", "J2", "S1"}
    j1 = canvas.block("J1")
    assert sorted(p for p, _ in j1.dots) == ["1", "1", "2", "2", "3", "3", "4", "4"]
    assert (
        canvas.pin_dot("J1", "1", -1).scenePos().x() < canvas.pin_dot("J1", "1", 1).scenePos().x()
    )
    # a splice is small and has no "+ pin" row
    s1 = canvas.block("S1")
    assert s1.rect().width() < j1.rect().width()
    assert not any(isinstance(c, AddPinItem) for c in s1.rows.childItems())
    assert any(isinstance(c, AddPinItem) for c in j1.rows.childItems())


def test_blocks_do_not_overlap(canvas: HarnessCanvas) -> None:
    rects = [b.sceneBoundingRect() for b in canvas.blocks.values()]
    for i, r in enumerate(rects):
        assert not any(r.intersects(o) for o in rects[i + 1 :])


def test_drag_pin_to_pin_makes_one_wire_in_one_undo_step(
    qtbot: Any, canvas: HarnessCanvas, store: DocStore
) -> None:
    drag(qtbot, canvas, dot_pos(canvas, "J1", "1"), dot_pos(canvas, "J2", "2", -1))
    wires = store.doc.wires()
    assert [(w.from_connector, w.from_pin, w.to_connector, w.to_pin) for w in wires] == [
        ("J1", "1", "J2", "2")
    ]
    assert store.undo_stack.count() == 1
    assert (wires[0].cable, wires[0].wire) in canvas.wires
    assert store.selection == [f"wire:{wires[0].cable}:1"]
    assert canvas.wire_item(wires[0].cable, 1).isSelected()
    store.undo_stack.undo()
    assert store.doc.wires() == [] and canvas.wires == {}


def test_valid_targets_are_highlighted_and_esc_cancels(
    qtbot: Any, canvas: HarnessCanvas, store: DocStore
) -> None:
    vp = canvas.viewport()
    src = canvas.pin_dot("J1", "1")
    qtbot.mousePress(vp, Qt.MouseButton.LeftButton, pos=at(canvas, src.scenePos()))
    qtbot.mouseMove(vp, at(canvas, src.scenePos() + QPointF(60, 30)))
    targets = canvas.targets()
    assert canvas.dragging
    assert targets and all(t.state in ("target", "hover") for t in targets)
    assert all(t.end != ("J1", "1") for t in targets)
    assert ("J2", "3") in {t.end for t in targets} and ("S1", "1") in {t.end for t in targets}
    qtbot.keyClick(canvas, Qt.Key.Key_Escape)
    assert not canvas.dragging and canvas.targets() == []
    assert all(d.state == "normal" for b in canvas.blocks.values() for d in b.dots.values())
    qtbot.mouseRelease(vp, Qt.MouseButton.LeftButton, pos=at(canvas, dot_pos(canvas, "J2", "1")))
    assert store.doc.wires() == [] and store.undo_stack.count() == 0


def test_drop_on_nothing_or_on_the_same_pin_makes_no_wire(
    qtbot: Any, canvas: HarnessCanvas, store: DocStore
) -> None:
    a = dot_pos(canvas, "J1", "1")
    drag(qtbot, canvas, a, a + QPointF(30, 200))
    drag(qtbot, canvas, a, dot_pos(canvas, "J1", "1", -1))  # the other dot of the same pin
    assert store.doc.wires() == [] and store.undo_stack.count() == 0


def test_click_on_a_pin_selects_it(qtbot: Any, canvas: HarnessCanvas, store: DocStore) -> None:
    vp = canvas.viewport()
    qtbot.mouseClick(vp, Qt.MouseButton.LeftButton, pos=at(canvas, dot_pos(canvas, "J2", "3")))
    assert store.selection == ["pin:J2:3"]
    assert canvas.pin_dot("J2", "3").state == "selected"
    assert store.doc.wires() == []


def test_wire_mode_click_then_click(qtbot: Any, canvas: HarnessCanvas, store: DocStore) -> None:
    messages: list[str] = []
    store.message.connect(messages.append)
    canvas.start_wire()
    assert canvas.wire_mode and "Esc" in messages[-1]
    vp = canvas.viewport()
    qtbot.mouseClick(vp, Qt.MouseButton.LeftButton, pos=at(canvas, dot_pos(canvas, "J1", "2")))
    assert canvas.dragging  # the first pin waits for the second click
    qtbot.mouseMove(vp, at(canvas, dot_pos(canvas, "S1", "1", -1)))
    qtbot.mouseClick(vp, Qt.MouseButton.LeftButton, pos=at(canvas, dot_pos(canvas, "S1", "1", -1)))
    w = store.doc.wires()
    assert [(x.from_connector, x.from_pin, x.to_connector, x.to_pin) for x in w] == [
        ("J1", "2", "S1", "1")
    ]
    assert canvas.wire_mode and store.undo_stack.count() == 1  # it stays (UX-CANVAS-03)


def test_wire_mode_esc_stops(qtbot: Any, canvas: HarnessCanvas, store: DocStore) -> None:
    canvas.start_wire()
    vp = canvas.viewport()
    qtbot.mouseClick(vp, Qt.MouseButton.LeftButton, pos=at(canvas, dot_pos(canvas, "J1", "2")))
    qtbot.keyClick(canvas, Qt.Key.Key_Escape)
    assert not canvas.wire_mode and not canvas.dragging
    qtbot.mouseClick(vp, Qt.MouseButton.LeftButton, pos=at(canvas, dot_pos(canvas, "J2", "2")))
    assert store.doc.wires() == []


def test_moving_blocks_is_one_undo_step_saved_in_layout(
    qtbot: Any, canvas: HarnessCanvas, store: DocStore
) -> None:
    j1 = canvas.block("J1")
    start = j1.scenePos()
    grip = start + QPointF(12, 8)  # the title of the block
    drag(qtbot, canvas, grip, grip + QPointF(120, 80))
    p = store.doc.meta.layout["J1"]
    assert (p.x, p.y) == (round(start.x() + 120), round(start.y() + 80))
    assert store.undo_stack.count() == 1
    assert canvas.block("J1").scenePos() == QPointF(p.x, p.y)
    store.undo_stack.undo()
    assert "J1" not in store.doc.meta.layout
    assert canvas.block("J1").scenePos() == start


def test_two_selected_blocks_move_in_one_step(
    qtbot: Any, canvas: HarnessCanvas, store: DocStore
) -> None:
    store.select(["conn:J1", "conn:J2"])
    assert canvas.block("J1").isSelected() and canvas.block("J2").isSelected()
    before = {cid: canvas.block(cid).scenePos() for cid in ("J1", "J2", "S1")}
    grip = canvas.block("J1").scenePos() + QPointF(12, 8)
    vp = canvas.viewport()
    qtbot.mousePress(
        vp, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.ControlModifier, at(canvas, grip)
    )
    for i in range(1, 5):
        qtbot.mouseMove(vp, at(canvas, grip + QPointF(0, 25 * i)))
    qtbot.mouseRelease(
        vp,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.ControlModifier,
        at(canvas, grip + QPointF(0, 100)),
    )
    layout = store.doc.meta.layout
    for cid in ("J1", "J2"):
        assert (layout[cid].x, layout[cid].y) == (before[cid].x(), before[cid].y() + 100)
    # S1 stayed where the canvas put it, and keeps that place in the sidecar (R104 TPL-20)
    assert (layout["S1"].x, layout["S1"].y) == (before["S1"].x(), before["S1"].y())
    assert store.undo_stack.count() == 1
    store.undo_stack.undo()
    assert not store.doc.meta.layout


def test_wires_follow_a_moved_block(qtbot: Any, canvas: HarnessCanvas, store: DocStore) -> None:
    store.apply("w", lambda d: d.add_wire(("J1", "1"), ("J2", "1")))
    item = canvas.wire_item("W1", 1)
    before = item.path().pointAtPercent(1.0)
    grip = canvas.block("J2").scenePos() + QPointF(12, 8)
    drag(qtbot, canvas, grip, grip + QPointF(0, 150))
    after = canvas.wire_item("W1", 1).path().pointAtPercent(1.0)
    assert after.y() == pytest.approx(before.y() + 150, abs=1)


def test_rubber_band_selects_blocks_and_wires(
    qtbot: Any, canvas: HarnessCanvas, store: DocStore
) -> None:
    store.apply("w", lambda d: d.add_wire(("J1", "1"), ("J2", "1")))
    rect = canvas.scene().itemsBoundingRect()
    a = rect.topLeft() - QPointF(20, 20)
    b = rect.bottomRight() + QPointF(20, 20)
    canvas.fit()
    drag(qtbot, canvas, a, b, steps=8)
    assert set(store.selection) == {"conn:J1", "conn:J2", "conn:S1", "wire:W1:1"}


def test_store_selection_shows_on_canvas_and_back(canvas: HarnessCanvas, store: DocStore) -> None:
    store.apply("w", lambda d: d.add_wire(("J1", "1"), ("J2", "1")))
    store.select(["wire:W1:1"])
    assert canvas.wire_item("W1", 1).isSelected() and not canvas.block("J1").isSelected()
    canvas.block("J2").setSelected(True)
    assert set(store.selection) == {"wire:W1:1", "conn:J2"}
    store.select([])
    assert not canvas.wire_item("W1", 1).isSelected()


def test_double_click_pin_name_renames_the_pin(
    qtbot: Any, canvas: HarnessCanvas, store: DocStore
) -> None:
    store.apply("w", lambda d: d.add_wire(("J1", "2"), ("J2", "1")))
    field = next(
        c
        for c in canvas.block("J1").rows.childItems()
        if isinstance(c, PinField) and c.kind == "pin" and c.pin == "2"
    )
    qtbot.mouseDClick(
        canvas.viewport(),
        Qt.MouseButton.LeftButton,
        pos=at(canvas, field.sceneBoundingRect().center()),
    )
    editor = canvas.editor
    assert editor is not None and editor.text() == "2"
    editor.setText("A2")
    qtbot.keyClick(editor, Qt.Key.Key_Return)
    assert store.doc.pins("J1") == ["1", "A2", "3", "4"]
    assert store.doc.wires()[0].from_pin == "A2"  # the wire keeps its pin
    assert store.selection == ["pin:J1:A2"]
    assert canvas.editor is None


def test_double_click_signal_sets_the_signal(
    qtbot: Any, canvas: HarnessCanvas, store: DocStore
) -> None:
    field = next(
        c
        for c in canvas.block("J2").rows.childItems()
        if isinstance(c, PinField) and c.kind == "signal" and c.pin == "3"
    )
    editor = canvas.edit_field(field)
    editor.setText("CAN_H")
    qtbot.keyClick(editor, Qt.Key.Key_Return)
    assert store.doc.signals("J2") == {"3": "CAN_H"}
    assert store.undo_stack.count() == 1


def test_inline_editor_esc_and_bad_name(qtbot: Any, canvas: HarnessCanvas, store: DocStore) -> None:
    messages: list[str] = []
    store.message.connect(messages.append)
    rows = canvas.block("J1").rows.childItems()
    field = next(c for c in rows if isinstance(c, PinField) and c.kind == "pin")
    editor = canvas.edit_field(field)
    editor.setText("X9")
    qtbot.keyClick(editor, Qt.Key.Key_Escape)
    assert store.doc.pins("J1") == ["1", "2", "3", "4"] and canvas.editor is None
    editor = canvas.edit_field(field)
    editor.setText("2")  # taken
    qtbot.keyClick(editor, Qt.Key.Key_Return)
    assert store.doc.pins("J1") == ["1", "2", "3", "4"]
    assert store.undo_stack.count() == 0 and "already has a pin 2" in messages[-1]


def test_plus_row_adds_a_pin(qtbot: Any, canvas: HarnessCanvas, store: DocStore) -> None:
    plus = next(c for c in canvas.block("J2").rows.childItems() if isinstance(c, AddPinItem))
    qtbot.mouseClick(
        canvas.viewport(),
        Qt.MouseButton.LeftButton,
        pos=at(canvas, plus.sceneBoundingRect().center()),
    )
    assert store.doc.pins("J2") == ["1", "2", "3", "4", "5"]
    assert store.selection == ["pin:J2:5"]
    assert ("5", 1) in canvas.block("J2").dots
    assert store.undo_stack.count() == 1


def test_wires_are_drawn_in_their_wireviz_colour(canvas: HarnessCanvas, store: DocStore) -> None:
    store.apply("w", lambda d: d.add_wire(("J1", "1"), ("J2", "1"), colour="RD"))
    store.apply("w", lambda d: d.add_wire(("J1", "2"), ("J2", "2"), colour="GNYE"))
    store.apply("w", lambda d: d.add_wire(("J1", "3"), ("J2", "3")))
    assert canvas.wire_item("W1", 1).colours == wire_colours("RD")
    assert [c.name() for c in canvas.wire_item("W2", 1).colours] == [
        c.name() for c in wire_colours("GNYE")
    ]
    assert len(wire_colours("GNYE")) == 2
    assert canvas.wire_item("W3", 1).colours == []
    assert wire_colours("??") == [] and wire_colours(None) == []
    canvas.viewport().repaint()  # paints selected and plain wires without an error
    store.select(["wire:W2:1"])
    canvas.viewport().repaint()


def test_wired_dots_are_filled(canvas: HarnessCanvas, store: DocStore) -> None:
    store.apply("w", lambda d: d.add_wire(("J1", "1"), ("J2", "1")))
    assert canvas.pin_dot("J1", "1").wired and not canvas.pin_dot("J1", "2").wired


def test_a_wire_with_one_end_is_a_stub(canvas: HarnessCanvas, store: DocStore) -> None:
    store.apply("w", lambda d: d.add_wire(("J1", "4"), None))
    assert not canvas.wire_item("W1", 1).path().isEmpty()


def test_layout_from_meta_is_used(qtbot: Any, store: DocStore) -> None:
    two_connectors(store)

    def place(d: HarnessDoc) -> None:
        from hds.meta import Point

        d.meta.layout["J2"] = Point(-500, 300)

    store.apply("place", place)
    view = HarnessCanvas(store)
    qtbot.addWidget(view)
    assert view.block("J2").scenePos() == QPointF(-500, 300)


def test_fit_and_zoom_do_not_fail_on_an_empty_document(qtbot: Any, store: DocStore) -> None:
    view = HarnessCanvas(store)
    qtbot.addWidget(view)
    view.show()
    view.fit()
    assert view.blocks == {} and view.transform().m11() == 1.0
    view.start_wire()
    qtbot.keyClick(view, Qt.Key.Key_Escape)
    assert not view.wire_mode


def test_open_file_then_new_redraws(qtbot: Any, store: DocStore, bench_yml: Any) -> None:
    view = HarnessCanvas(store)
    qtbot.addWidget(view)
    store.open(bench_yml)
    assert set(view.blocks) == {"J1", "J2", "S1"}
    assert len(view.wires) == 5
    store.new()
    assert view.blocks == {} and view.wires == {}
