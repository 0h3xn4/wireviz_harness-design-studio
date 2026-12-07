# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The harness editor: drag from pin to pin, every wire field, blocks kept where you put them
(design of 5.4.0, part D1)."""

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QPointF  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog  # noqa: E402

from harness_design_studio.core.io.layout import mark_is_orphan  # noqa: E402
from harness_design_studio.core.model.review import DiagramMark  # noqa: E402
from harness_design_studio.core.own_design import ConnectorSpec  # noqa: E402
from harness_design_studio.gui.harness_editor import (  # noqa: E402
    HarnessConnectorDialog,
    WireItem,
    mark_id,
)
from harness_design_studio.gui.main_window import MainWindow  # noqa: E402
from tests.gui_helpers import make_window  # noqa: E402

PROGRAM_DEFAULT = MainWindow.workbench_default


@pytest.fixture
def win(qtbot, tmp_path, monkeypatch):  # type: ignore[no-untyped-def]
    monkeypatch.setattr(MainWindow, "workbench_default", PROGRAM_DEFAULT)
    monkeypatch.setattr(MainWindow, "start_with_sample", False)
    w = make_window(tmp_path)
    qtbot.addWidget(w)
    QApplication.processEvents()
    return w


def lead(win) -> str:  # type: ignore[no-untyped-def]
    hid = win.ctl.add_own_harness(
        "Test lead A", [ConnectorSpec("P1", "1-4"), ConnectorSpec("P2", "1, 2, 3, GND")]
    )
    assert hid
    win.show_harness_editor(hid)
    QApplication.processEvents()
    return str(hid)


def ids_of(win, hid: str) -> dict[str, str]:  # type: ignore[no-untyped-def]
    return {c.name: c.id for c in win.ctl.project.harnesses[hid].connectors}


def test_a_harness_shows_as_blocks_with_a_dot_on_each_side_of_each_pin(win) -> None:  # type: ignore[no-untyped-def]
    hid = lead(win)
    ed = win.harness_editor
    assert win.area() == "model" and win.main_tabs.currentWidget() is ed
    assert ed.harness_id() == hid and ed.view.isVisibleTo(ed)
    blocks = ed.scene.blocks
    assert len(blocks) == 2
    p2 = blocks[ids_of(win, hid)["P2"]]
    assert sorted(p for p, _s in p2.dots) == sorted(["1", "2", "3", "GND"] * 2)


def test_dragging_from_pin_to_pin_makes_a_wire_in_one_step(win) -> None:  # type: ignore[no-untyped-def]
    hid = lead(win)
    c = ids_of(win, hid)
    sc = win.harness_editor.scene
    start = sc.blocks[c["P1"]].dots[("3", 1)]
    end = sc.blocks[c["P2"]].dots[("GND", -1)]
    sc.start_drag(start)
    assert sc.finish_drag(end.centre())
    [w] = win.ctl.project.harnesses[hid].wires
    assert (w.from_connector, w.from_pin, w.to_connector, w.to_pin) == (
        c["P1"],
        "3",
        c["P2"],
        "GND",
    )
    assert w.manual and set(win.harness_editor.scene.wire_items) == {w.id}
    win.ctl.undo()
    assert not win.ctl.project.harnesses[hid].wires


def test_letting_go_on_empty_ground_or_esc_makes_nothing(win) -> None:  # type: ignore[no-untyped-def]
    hid = lead(win)
    sc = win.harness_editor.scene
    sc.start_drag(sc.blocks[ids_of(win, hid)["P1"]].dots[("1", 1)])
    assert not sc.finish_drag(QPointF(-5000, -5000))
    sc.start_drag(sc.blocks[ids_of(win, hid)["P1"]].dots[("1", 1)])
    sc.cancel_drag()
    assert not sc.finish_drag(QPointF(0, 0))
    assert not win.ctl.project.harnesses[hid].wires


def test_a_selected_wire_opens_all_its_fields_and_several_at_once(win) -> None:  # type: ignore[no-untyped-def]
    hid = lead(win)
    c = ids_of(win, hid)
    ed = win.harness_editor
    for pin_a, pin_b in (("1", "1"), ("2", "2")):
        assert ed.add_wire(c["P1"], pin_a, c["P2"], pin_b)
    items = [i for i in ed.scene.items() if isinstance(i, WireItem)]
    assert len(items) == 2
    for i in items:
        i.setSelected(True)
    QApplication.processEvents()
    assert sorted(ed.wire_editor._ids) == sorted(i.wire_id for i in items)


def test_a_moved_block_is_kept_as_a_mark_outside_the_model(win) -> None:  # type: ignore[no-untyped-def]
    hid = lead(win)
    cid = ids_of(win, hid)["P2"]
    ed = win.harness_editor
    ed.scene.blockMoved.emit(cid, 30.0, 120.0)
    mark = win.ctl.project.diagram_marks[mark_id(cid)]
    assert (mark.dx, mark.dy) == (30.0, 120.0)
    ed.refresh()
    block = ed.scene.blocks[cid]
    assert block.pos() == block.home + QPointF(30.0, 120.0)
    assert not mark_is_orphan(win.ctl.project, mark.id)
    assert mark_is_orphan(win.ctl.project, "hpos:GONE-P9")
    DiagramMark(id="hpos:X-P1", dx=1.0, dy=2.0)  # (an offset mark, as `pos:`)
    with pytest.raises(ValueError):
        DiagramMark(id="hpos:X-P1", t=0.5)


def test_add_connector_in_the_editor(win) -> None:  # type: ignore[no-untyped-def]
    hid = lead(win)
    ed = win.harness_editor

    def run(dlg: HarnessConnectorDialog) -> int:
        assert dlg.name.text() == "P3"
        dlg.pins.setText("8")
        return QDialog.DialogCode.Accepted

    win.run_dialog = run
    ed.add_connector_flow()
    h = win.ctl.project.harnesses[hid]
    assert [c.name for c in h.connectors] == ["P1", "P2", "P3"]
    assert len(ed.scene.blocks) == 3


def test_the_editor_says_what_to_do_with_no_harness(win) -> None:  # type: ignore[no-untyped-def]
    ed = win.harness_editor
    win.show_harness_editor()
    QApplication.processEvents()
    assert ed.empty.isVisibleTo(ed) and not ed.view.isVisibleTo(ed)
    assert not ed.add_btn.isEnabled()


def test_paste_wires_adds_them_in_one_step(win) -> None:  # type: ignore[no-untyped-def]
    from harness_design_studio.gui.harness_editor import PasteWiresDialog

    hid = lead(win)
    ed = win.harness_editor
    seen: list[PasteWiresDialog] = []

    def run(dlg: PasteWiresDialog) -> bool:
        seen.append(dlg)
        dlg.text.setPlainText("From\tTo\tSignal\nP1.1 P2.1 28V\nP1.9 P2.2")
        assert dlg.ok is not None and not dlg.ok.isEnabled()  # line 3: P1 has no pin 9
        dlg.text.setPlainText("P1.1 P2.1 28V\nP1.2 P2.GND RTN")
        assert dlg.ok.isEnabled() and dlg.ok.text() == "Add 2 wires"
        return True

    ed.run_dialog = run
    before = len(win.ctl.project.harnesses[hid].wires)
    ed.paste_wires_flow()
    assert seen and len(win.ctl.project.harnesses[hid].wires) == before + 2
    win.ctl.undo()
    assert len(win.ctl.project.harnesses[hid].wires) == before
