# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""View > Arrange blocks and the first places of a harness without a stored layout (R104 TPL-20):
the near connectors left, the splices and joints in the middle, the far connectors right, so that
a wire is not drawn over a block that it does not end on (it would read as landing on that
block's pins). The harness is invented: the size of a team template (five connectors, three
solder joints, 127 wires)."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import pytest
from PySide6.QtCore import QPointF, QRectF

from hds.adapter import view_of
from hds.gui import strings as S
from hds.gui.commands import DocStore
from hds.gui.harness_arrange import CHANNEL, DocumentSides, arrange, columns
from hds.gui.harness_canvas import HarnessCanvas
from hds.harness_sides import harness_sides
from hds.meta import Point
from hds.yaml_writer import HarnessDoc

FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"
NEAR = ["EX_CAP", "EX_PWR", "EX_SEP"]
FAR = ["EX_AUX", "EX_LOAD"]
JOINTS = ["SJ1", "SJ2", "SJ3"]


def build(d: HarnessDoc) -> None:
    """The connectors first and the joints last, as an import writes them: one row of blocks
    would put the joints at the right end, behind the far connector."""
    for cid, pins in (
        ("EX_PWR", "37"),
        ("EX_SEP", "37"),
        ("EX_CAP", "25"),
        ("EX_LOAD", "61"),
        ("EX_AUX", "25"),
    ):
        d.add_connector(cid, pins)
    plan = (  # joint: (inputs, outputs)
        ("SJ1", [("EX_PWR", n) for n in range(1, 9)] + [("EX_SEP", n) for n in range(1, 9)],
         [("EX_LOAD", n) for n in range(1, 9)]),
        ("SJ2", [("EX_PWR", n) for n in range(9, 17)] + [("EX_SEP", n) for n in range(9, 17)],
         [("EX_LOAD", n) for n in range(9, 17)]),
        ("SJ3", [("EX_CAP", n) for n in range(1, 13)], [("EX_LOAD", n) for n in range(17, 29)]),
    )  # fmt: skip
    for jid, ins, outs in plan:
        d.add_solder_joint(len(ins), len(outs), cid=jid)
        for k, (cid, n) in enumerate(ins, start=1):
            d.add_wire((cid, str(n)), (jid, f"IN{k}"))
        for k, (cid, n) in enumerate(outs, start=1):
            d.add_wire((jid, f"OUT{k}"), (cid, str(n)))
    for a, b, first, count in (
        ("EX_PWR", "EX_LOAD", (17, 29), 21),
        ("EX_SEP", "EX_AUX", (17, 1), 21),
        ("EX_CAP", "EX_LOAD", (13, 49), 13),
    ):
        for k in range(count):
            d.add_wire((a, str(first[0] + k)), (b, str(first[1] + k)))


def _store() -> DocStore:
    store = DocStore()
    store.apply("Build", build)
    store.undo_stack.clear()
    return store


def _crossings(canvas: HarnessCanvas) -> list[tuple[str, str]]:
    """(wire, block) for each wire drawn over a block that it does not end on."""
    out = []
    for (cable, wire, _n), item in canvas._items.items():
        ends = {e[0] for e in canvas._ends[(cable, wire, _n)] if e is not None}
        shape = item.mapToScene(item.shape())
        for cid, block in canvas.blocks.items():
            if cid not in ends and shape.intersects(block.sceneBoundingRect()):
                out.append((f"{cable}:{wire}", cid))
    return out


def test_the_columns_are_near_joints_far_in_the_order_of_the_overview() -> None:
    doc = _store().doc
    assert len(doc.wires()) == 127
    left, middle, right = columns(DocumentSides(doc))
    assert left == NEAR and sorted(middle) == JOINTS and sorted(right) == FAR
    # the joint of the cable-side inputs first: SJ3 reaches EX_CAP, the top near block
    assert middle[0] == "SJ3"


def test_the_light_view_gives_the_sides_of_the_adapter() -> None:
    doc = _store().doc
    ours = harness_sides(DocumentSides(doc))
    theirs = harness_sides(view_of(doc.wireviz_data(), doc.meta))
    assert (ours.near, ours.far, ours.conflicts) == (theirs.near, theirs.far, theirs.conflicts)


def test_a_harness_without_a_layout_opens_in_three_columns(qtbot: Any) -> None:
    store = _store()
    canvas = HarnessCanvas(store)
    qtbot.addWidget(canvas)
    assert not store.doc.meta.layout  # nothing is written: the places are the canvas's
    rect = {cid: QRectF(b.pos(), b.rect().size()) for cid, b in canvas.blocks.items()}
    near_right = max(rect[c].right() for c in NEAR)  # the places are whole pixels: 1 px slack
    assert near_right + CHANNEL <= min(rect[c].left() for c in JOINTS) + 1
    assert max(rect[c].right() for c in JOINTS) + CHANNEL <= min(rect[c].left() for c in FAR) + 1
    for column in (NEAR, JOINTS, FAR):  # no block over another
        tops = sorted(column, key=lambda c: rect[c].top())
        for upper, lower in zip(tops, tops[1:], strict=False):
            assert rect[upper].bottom() < rect[lower].top()
    # no wire to or from a joint runs over another block; before, 115 wires ran over blocks
    crossing = _crossings(canvas)
    assert all(set(w[1:]) for w in crossing)
    assert not [c for c in crossing if c[1] not in JOINTS], crossing


def test_arrange_saves_the_places_in_one_undo_step(qtbot: Any) -> None:
    store = _store()
    canvas = HarnessCanvas(store)
    qtbot.addWidget(canvas)
    first = {cid: b.pos() for cid, b in canvas.blocks.items()}
    store.apply("Move", lambda d: d.meta.layout.update({"SJ1": Point(5000, 5000)}))
    assert canvas.block("SJ1").pos() == QPointF(5000, 5000)
    assert canvas.arrange()
    assert store.undo_stack.count() == 2
    layout = store.doc.meta.layout
    assert set(layout) == set(store.doc.connectors)
    assert {cid: QPointF(p.x, p.y) for cid, p in layout.items()} == first
    assert not canvas.arrange()  # in place already: no second undo step
    store.undo_stack.undo()
    assert canvas.block("SJ1").pos() == QPointF(5000, 5000)


def test_arrange_places_are_the_function_of_the_sizes() -> None:
    doc = _store().doc
    sizes = {cid: (100.0, 50.0) for cid in doc.connectors}
    places = arrange(doc, sizes)
    assert places["EX_CAP"] == (0.0, 0.0)
    assert {places[c][0] for c in JOINTS} == {100.0 + CHANNEL}
    assert {places[c][0] for c in FAR} == {2 * (100.0 + CHANNEL)}


@pytest.mark.parametrize("grow", [0, 2, 4])  # the block sizes of another font (Windows, a theme)
@pytest.mark.parametrize("top", [100, 300, 500, 700])
def test_a_wire_is_led_round_a_joint_in_its_way_after_each_change(
    qtbot: Any, grow: int, top: int
) -> None:
    """Moving a joint into the way of wires between two connectors leads them round it, at
    once while it is dragged and after the move is saved, as a build from nothing does."""
    from test_canvas_sync import canvas_state

    store = _store()
    quick, full = HarnessCanvas(store), HarnessCanvas(store)
    for view in (quick, full):
        if grow:
            font = view.font()
            font.setPointSizeF(font.pointSizeF() + grow)
            view.setFont(font)
            view.sync()  # a new font draws all again
    store.changed.disconnect(full.sync)
    store.changed.connect(full.rebuild)
    for view in (quick, full):
        qtbot.addWidget(view)
    assert canvas_state(quick) == canvas_state(full)
    assert quick._detoured  # the wires from EX_PWR to EX_LOAD pass the column of joints
    before = set(quick._detoured)
    # the drag: SJ2 into the channel between the joints and the far connectors, in the band of
    # those wires and of the wires from the joints to EX_LOAD (the canvas routes on each move)
    middle = max(quick.block(c).pos().x() + quick.block(c).rect().width() for c in JOINTS)
    far = min(quick.block(c).pos().x() for c in FAR)
    width = quick.block("SJ2").rect().width()
    target = QPointF(round((middle + far - width) / 2), top)  # in the middle of the channel
    assert middle + 20 < target.x() and target.x() + width + 20 < far  # clear of both columns
    quick.block("SJ2").setPos(target)
    dragged = {k: [quick._items[k].path().elementAt(i) for i in range(3)] for k in quick._items}
    assert quick._detoured != before
    assert not _crossings(quick)
    store.apply("Move", lambda d: d.meta.layout.update({"SJ2": Point(target.x(), target.y())}))
    assert canvas_state(quick) == canvas_state(full)
    saved = {k: [quick._items[k].path().elementAt(i) for i in range(3)] for k in quick._items}
    assert dragged == saved
    assert not _crossings(quick) and not _crossings(full)
    store.undo_stack.undo()
    assert canvas_state(quick) == canvas_state(full)
    assert quick._detoured == before


def test_view_arrange_blocks_in_the_workbench(window: Any, tmp_path: Path) -> None:
    """The menu entry on the flatsat harness W201: SAS_OUT (near, its sidecar plan_side) left,
    the solder joint S1 in the middle, PCDU_J7 right; one undo step, saved with the file; the
    wire canvas shows again in place of the connection overview."""
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder, ignore=shutil.ignore_patterns("inputs"))
    window.open_file(folder / "W201.yml")
    act = window.actions_["arrange"]
    assert act.isEnabled() and act.text() == S.ACTIONS["arrange"][0]
    assert act.shortcut().toString() == "Ctrl+Shift+A"
    window.store.apply("Move", lambda d: d.meta.layout.update({"S1": Point(40, 900)}))
    window.show_overview(True)
    count = window.store.undo_stack.count()
    act.trigger()
    assert window.harness_page.currentWidget() is window.canvas
    assert window.store.undo_stack.count() == count + 1
    assert window.store.undo_stack.undoText() == S.UNDO_ARRANGE
    layout = window.store.doc.meta.layout
    assert layout["SAS_OUT"].x < layout["S1"].x < layout["PCDU_J7"].x
    assert window.statusBar().currentMessage() == " ".join(S.ARRANGED.split())
    act.trigger()  # in place already: no step, and the status bar says so
    assert window.store.undo_stack.count() == count + 1
    assert window.statusBar().currentMessage() == S.ARRANGED_ALREADY
    window.go_to_tab(window.system)
    assert not act.isEnabled()  # the blocks of the System tab have their own Align
