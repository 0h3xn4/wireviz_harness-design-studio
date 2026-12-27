# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""REQ-PERF-01: after each edit, undo and redo the canvas and the Wires table change only what
changed (`HarnessCanvas.sync`, `WiresModel.reload`). The result must be the same as a build from
nothing: here one canvas follows the store with `sync` and a second one draws all again
(`rebuild`) after each change; their items must be the same, item by item. A new Wires table
must show the same rows as the one that followed the changes. The undo store keeps snapshots: an
undo and a redo must give back the documents exactly. The Pin matrix tab, which follows the store,
must show the rows of a Pin matrix made from nothing after each change. The data is EXAMPLE
data."""

from __future__ import annotations

import gc
import tempfile
import weakref
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from hds.adapter import view_of
from hds.clipboard import copy_items, paste_items
from hds.config import LABEL_DEFAULT
from hds.gui import metadata
from hds.gui.commands import (
    FULL_COLLECTION_AFTER,
    DocStore,
    Snapshot,
    cable_id,
    conn_id,
    pin_id,
    wire_id,
)
from hds.gui.harness_canvas import HarnessCanvas
from hds.gui.harness_canvas_items import BlockItem, LabelRule, PinField, WireItem
from hds.gui.inspector_fields import set_harness_meta
from hds.gui.lookup import filter_options
from hds.gui.pin_matrix_tab import PinMatrixTab
from hds.gui.pin_table import set_pin_cells
from hds.gui.wires_table import WiresTable
from hds.library import (
    DeviceConnector,
    DevicePin,
    add_device,
    add_entries,
    find_device,
    load_library,
    save_device,
)
from hds.meta import Point
from hds.pin_matrix import pin_matrix
from hds.wires_io import add_links, plan_links
from hds.yaml_writer import HarnessDoc, copy_data

EXAMPLE_LIBRARY = Path(__file__).resolve().parents[1] / "fixtures" / "library"


def _rect(r: Any) -> tuple[float, ...]:
    return (round(r.x(), 3), round(r.y(), 3), round(r.width(), 3), round(r.height(), 3))


def _path(item: WireItem) -> list[tuple[int, float, float]]:
    p = item.path()
    return [
        (int(p.elementAt(i).type.value), round(p.elementAt(i).x, 3), round(p.elementAt(i).y, 3))
        for i in range(p.elementCount())
    ]


def _text_children(item: Any) -> list[tuple[str, tuple[float, ...], str]]:
    return [
        (c.text(), (round(c.pos().x(), 3), round(c.pos().y(), 3)), c.brush().color().name())
        for c in item.childItems()
        if hasattr(c, "text")
    ]


def canvas_state(canvas: HarnessCanvas) -> dict[str, Any]:
    """Everything the canvas shows, item by item, in a form that compares."""
    blocks = {}
    for cid, b in canvas.blocks.items():
        blocks[cid] = {
            "key": b.key,
            "pos": (b.pos().x(), b.pos().y()),
            "rect": _rect(b.rect()),
            "brush": b.brush().color().name(),
            "selected": b.isSelected(),
            "opacity": b.opacity(),
            "tip": b.toolTip(),
            "title": _text_children(b),
            "rows_visible": b.rows.isVisible(),
            "rows": [
                (
                    type(c).__name__,
                    getattr(c, "pin", None),
                    getattr(c, "kind", None),
                    _rect(c.rect()) if hasattr(c, "rect") else None,
                    (round(c.pos().x(), 3), round(c.pos().y(), 3)),
                    c.opacity(),
                    c.toolTip(),
                    _text_children(c),
                )
                for c in b.rows.childItems()
            ],
            "dots": {
                k: (
                    d.wired,
                    d.state,
                    d.brush().color().name(),
                    d.scale(),
                    _rect(d.sceneBoundingRect()),
                )
                for k, d in b.dots.items()
            },
            "fields": {p: [(f.kind, f.value) for f in fs] for p, fs in b.fields.items()},
        }
    wires = [
        (
            key,
            _path(item),
            [c.name() for c in item.colours],
            item.toolTip(),
            item.isSelected(),
            item.opacity(),
        )
        for key, item in canvas._items.items()
    ]
    ids = {id(v) for v in canvas._items.values()}
    stack = []
    for item in canvas.scene().items(Qt.SortOrder.AscendingOrder):
        if isinstance(item, BlockItem):
            stack.append(("block", item.cid))
        elif isinstance(item, WireItem):
            stack.append(("wire", item.cable, item.wire))
    return {
        "blocks": blocks,
        "block_order": list(canvas.blocks),
        "wires": wires,
        "public": {k: (v.cable, v.wire, id(v) in ids) for k, v in canvas.wires.items()},
        "ends": dict(canvas._ends),
        "auto": {k: (v.x(), v.y()) for k, v in canvas._auto.items()},
        "stack": stack,
        # the tag of each cable of two or more wires, where it was placed (AUD-60, VIS-09)
        "tags": {
            cable: (tag.text(), round(tag.pos().x(), 3), round(tag.pos().y(), 3))
            for cable, tag in canvas.cable_labels.items()
        },
        "description": canvas.accessibleDescription(),
        "items": len(canvas.scene().items()),
    }


def table_state(table: WiresTable) -> dict[str, Any]:
    m = table.model
    cells = [[m.data(m.index(r, c)) for c in range(m.columnCount())] for r in range(m.rowCount())]
    heads = [m.headerData(r, Qt.Orientation.Vertical) for r in range(m.rowCount())]
    return {"rows": list(m.rows), "ids": list(m.ids), "cells": cells, "heads": heads}


def _setup(d: HarnessDoc) -> None:
    d.add_connector("J1", "1-6", type="EXAMPLE plug")
    d.add_connector("J2", "1-6")
    d.add_connector("J3", "1-4")
    d.add_splice("S1")
    d.set_signal("J1", "1", "PWR_A")
    d.set_signal("J2", "2", "RTN_A")
    d.add_wire(("J1", "1"), ("J2", "1"), colour="RD", signal="PWR_A")
    d.add_wire(("J1", "2"), ("J2", "2"), colour="BK")
    d.add_wire(("J1", "3"), ("J3", "1"), cable="C1", colour="WH")
    d.add_wire(("J1", "4"), ("J3", "2"), cable="C1", colour="GN")
    d.add_wire(("J2", "5"), ("S1", "1"), colour="GNYE")
    d.add_wire(("J3", "3"), None)  # one end only: a stub
    d.meta.layout["J2"] = Point(500, 40)


# Each step: a name and what it does to the store (an edit, an undo, a redo or a selection).
Step = tuple[str, Callable[[DocStore], object]]


def _apply(text: str, edit: Callable[[HarnessDoc], object]) -> Callable[[DocStore], object]:
    return lambda s: s.apply(text, edit)


def _paste_pins(d: HarnessDoc) -> None:  # a paste into the pin table
    set_pin_cells(
        d, "J1", {("3", "signal"): "SIG_PASTE", ("3", "direction"): "out", ("4", "function"): "EX"}
    )


def _connect(
    a: str, pins_a: str, cable: str, b: str, pins_b: str
) -> Callable[[HarnessDoc], object]:
    return lambda d: add_links(d, plan_links(d, a, pins_a, cable, "", b, pins_b))


def _split(d: HarnessDoc) -> None:  # Split wire at a splice: the first wire with two ends
    w = next(w for w in d.wires() if w.from_connector and w.to_connector)
    d.split_wire(w.cable, w.wire, termination="crimp")


def _terminate(d: HarnessDoc) -> None:  # the termination of a splice in the Inspector
    sid = next(c for c, a in d.connectors.items() if a.get("style") == "simple")
    d.set_splice_termination(sid, "solder")


def _pin_fields(d: HarnessDoc) -> None:  # description and shared in the pin table
    cid = next(c for c, a in d.connectors.items() if a.get("style") != "simple")
    pin = d.pins(cid)[0]
    set_pin_cells(d, cid, {(pin, "description"): "EX", (pin, "shared"): "true"})


def _add_device(d: HarnessDoc) -> None:  # Edit > Devices…, Add to harness
    pins = (DevicePin("1", function="TX_EX"), DevicePin("2", description="EX"))
    with tempfile.TemporaryDirectory() as folder:
        save_device(folder, "DEV", [DeviceConnector("J1", "UART (EXAMPLE)", "EX", pins)])
        add_device(d, find_device(load_library(folder), "DEV"))


def _group(bundle: bool) -> Callable[[HarnessDoc], object]:
    """Group into one cable (or a bundle): the first two wires of the file."""
    return lambda d: d.group_wires([(w.cable, w.wire) for w in d.wires()[:2]], bundle=bundle)


def _ungroup(d: HarnessDoc) -> None:  # Ungroup cable: the first cable with two wires or more
    counts = Counter(w.cable for w in d.wires())
    d.ungroup_cable(next(c for c, n in counts.items() if n > 1))


def _paste(d: HarnessDoc) -> None:  # Copy and Paste of the first two connectors
    paste_items(d, copy_items(d, list(d.connectors)[:2]))


def _add_entries(d: HarnessDoc) -> None:  # the Quantity field of the library window
    entry = load_library(EXAMPLE_LIBRARY).entries[0]
    for cid in add_entries(d, entry, 3):
        d.meta.layout[cid] = Point(100 * len(d.meta.layout), 600)


def _move(d: HarnessDoc) -> None:
    d.meta.layout["J1"] = Point(-300, 200)


def _move_auto(d: HarnessDoc) -> None:
    d.meta.layout["J3"] = Point(900, 300)


def _rename_splice(d: HarnessDoc) -> None:
    d.rename_connector(next(c for c, a in d.connectors.items() if a.get("style") == "simple"), "S9")


STEPS: list[Step] = [
    ("rename a signal", _apply("s", lambda d: d.set_signal("J1", "2", "SIG_EXAMPLE"))),
    ("wire colour", _apply("c", lambda d: d.set_wire("C1", 1, colour="VT"))),
    ("wire signal", _apply("w", lambda d: d.set_wire("W2", 1, signal="RTN_B"))),
    ("select a wire", lambda s: s.select([wire_id("W1", 1)])),
    ("metadata title", _apply("t", lambda d: metadata.set_value(d, ("title",), "EXAMPLE"))),
    ("metadata author", _apply("o", lambda d: metadata.set_table_cell(d, "authors", 0, 0, "Ex"))),
    ("paste into the pin table", _apply("v", _paste_pins)),
    ("connect pins into a cable", _apply("l", _connect("J1", "5-6", "C1", "J3", "4-3"))),
    ("connect pins, a cable each", _apply("e", _connect("J2", "3-4", "", "J3", "3"))),
    ("undo", lambda s: s.undo_stack.undo()),
    ("redo", lambda s: s.undo_stack.redo()),
    ("add a wire", _apply("a", lambda d: d.add_wire(("J1", "5"), ("J3", "4")))),
    (
        "add a wire to a cable",
        _apply("b", lambda d: d.add_wire(("J1", "6"), ("J2", "6"), cable="C1")),
    ),
    ("select a pin and a cable", lambda s: s.select([pin_id("J1", "1"), cable_id("C1")])),
    ("delete a wire", _apply("d", lambda d: d.remove_wire("W2", 1))),
    ("undo", lambda s: s.undo_stack.undo()),
    ("redo", lambda s: s.undo_stack.redo()),
    ("move a block", _apply("m", _move)),
    ("place a block", _apply("p", _move_auto)),
    ("add a pin", _apply("+", lambda d: d.add_pin("J2"))),
    ("rename a pin", _apply("r", lambda d: d.rename_pin("J1", "1", "A1"))),
    ("rename a connector", _apply("n", lambda d: d.rename_connector("J3", "P9"))),
    ("add a connector", _apply("k", lambda d: d.add_connector("J4", "1-3"))),
    ("select a connector", lambda s: s.select([conn_id("J4"), wire_id("C1", 2)])),
    ("split a wire at a splice", _apply("sp", _split)),
    ("splice termination", _apply("st", _terminate)),
    ("pin description and shared", _apply("pd", _pin_fields)),
    ("add the connectors of a device", _apply("dv", _add_device)),
    ("harness kind", _apply("hk", lambda d: set_harness_meta(d, "kind", "FM"))),
    ("add a solder joint", _apply("sj", lambda d: d.add_solder_joint(3))),
    ("group into one cable", _apply("gc", _group(False))),
    ("group into a bundle", _apply("gb", _group(True))),
    ("undo", lambda s: s.undo_stack.undo()),
    ("redo", lambda s: s.undo_stack.redo()),
    ("ungroup a cable", _apply("ug", _ungroup)),
    ("paste connectors", _apply("pa", _paste)),
    ("add three connectors of an entry", _apply("ae", _add_entries)),
    ("undo", lambda s: s.undo_stack.undo()),
    ("redo", lambda s: s.undo_stack.redo()),
    (
        "remove a pin with its wires",
        _apply("x", lambda d: d.remove_pin("J1", "4", with_wires=True)),
    ),
    ("delete a connector", _apply("y", lambda d: d.remove_connector("J2"))),
    ("undo", lambda s: s.undo_stack.undo()),
    ("undo", lambda s: s.undo_stack.undo()),
    ("undo", lambda s: s.undo_stack.undo()),
    ("redo", lambda s: s.undo_stack.redo()),
    ("select nothing", lambda s: s.select([])),
    ("undo to the start", lambda s: s.undo_stack.setIndex(0)),
    ("redo to the end", lambda s: s.undo_stack.setIndex(s.undo_stack.count())),
    # R232: a rename keeps the block when its width stays (`BlockItem.rename`)
    ("select a pin", lambda s: s.select([pin_id("J1", "2")])),
    (
        "rename a connector with a pin selected",
        _apply("n2", lambda d: d.rename_connector("J1", "J7")),
    ),
    ("rename a splice", _apply("n3", _rename_splice)),
    ("rename to a wider title", _apply("n4", lambda d: d.rename_connector("J7", "J7_" + "X" * 40))),
    ("undo", lambda s: s.undo_stack.undo()),
]


@pytest.fixture
def pair(qtbot: Any, store: DocStore) -> tuple[HarnessCanvas, HarnessCanvas, WiresTable]:
    """A canvas that follows the store with `sync`, one that draws all again each time, and a
    Wires table."""
    store.apply("set up", _setup)
    store.undo_stack.clear()
    quick = HarnessCanvas(store)
    full = HarnessCanvas(store)
    store.changed.disconnect(full.sync)
    store.changed.connect(full.rebuild)
    table = WiresTable(store)
    for w in (quick, full, table):
        qtbot.addWidget(w)
    for view in (quick, full):
        view.resize(900, 600)
        view.show()
        qtbot.waitExposed(view)  # a view that is not exposed yet (xcb) paints nothing
    return quick, full, table


def test_each_change_gives_the_canvas_and_table_of_a_full_build(
    qtbot: Any, store: DocStore, pair: tuple[HarnessCanvas, HarnessCanvas, WiresTable]
) -> None:
    quick, full, table = pair
    docs = [(store.doc.to_yaml(), store.doc.to_meta())]
    assert canvas_state(quick) == canvas_state(full)
    for name, step in STEPS:
        step(store)
        QApplication.processEvents()
        if store.undo_stack.index() == len(docs):
            docs.append((store.doc.to_yaml(), store.doc.to_meta()))
        # undo and redo give back the document of that step exactly
        assert (store.doc.to_yaml(), store.doc.to_meta()) == docs[store.undo_stack.index()], name
        assert canvas_state(quick) == canvas_state(full), name
        fresh = WiresTable(store)
        qtbot.addWidget(fresh)
        assert table_state(table) == table_state(fresh), name


def test_the_pin_matrix_tab_follows_each_change(qtbot: Any, store: DocStore) -> None:
    store.apply("set up", _setup)
    store.undo_stack.clear()
    tab = PinMatrixTab(store)
    qtbot.addWidget(tab)
    tab.show()
    for name, step in STEPS:
        step(store)
        QApplication.processEvents()  # the tab reads the harness once after a change
        doc = store.doc
        assert tab.model.matrix == pin_matrix(view_of(doc.data, doc.meta)), name
        assert tab.problem == "", name


def test_the_show_filter_and_the_zoom_stay_after_a_change(
    store: DocStore, pair: tuple[HarnessCanvas, HarnessCanvas, WiresTable]
) -> None:
    quick, full, _ = pair
    option = next(o for o in filter_options(store.doc) if o.kind == "cable" and o.value == "C1")
    for view in (quick, full):
        view.set_filter(option)
    assert canvas_state(quick) == canvas_state(full)
    store.apply("c", lambda d: d.set_wire("W1", 1, colour="BU"))
    assert canvas_state(quick) == canvas_state(full)
    assert quick.faded(quick.wire_item("W1", 1)) and not quick.faded(quick.wire_item("C1", 1))
    for view in (quick, full):
        view.set_filter(None)
        view.scale(0.1, 0.1)
        view.fit()
    store.apply("a", lambda d: d.add_connector("J9", "1-2"))
    assert canvas_state(quick) == canvas_state(full)


def test_small_zoom_hides_the_pin_rows(
    qtbot: Any, store: DocStore, pair: tuple[HarnessCanvas, HarnessCanvas, WiresTable]
) -> None:
    quick, _, _ = pair
    block = quick.block("J1")
    assert quick.detail and block.rows.isVisible()
    quick.scale(0.2, 0.2)  # a zoom past the canvas's own zoom: the next paint sees it
    quick.viewport().update()
    qtbot.waitUntil(lambda: not quick.detail)
    assert not block.rows.isVisible()
    store.apply("a", lambda d: d.add_connector("J9", "1-2"))
    assert not quick.block("J9").rows.isVisible()
    quick.scale(10, 10)
    quick.viewport().update()
    qtbot.waitUntil(lambda: quick.detail)
    assert quick.detail and quick.block("J9").rows.isVisible() and block.rows.isVisible()
    field = next(c for c in block.rows.childItems() if isinstance(c, PinField))
    assert field.isVisible()


def test_an_edit_changes_only_its_items(
    store: DocStore, pair: tuple[HarnessCanvas, HarnessCanvas, WiresTable]
) -> None:
    quick, _, table = pair
    blocks = dict(quick.blocks)
    wires = dict(quick.wires)
    resets: list[str] = []
    table.model.modelReset.connect(lambda: resets.append("reset"))
    store.apply("c", lambda d: d.set_wire("C1", 1, colour="VT"))
    assert quick.blocks == blocks and quick.wires == wires  # the same items, one recoloured
    assert [c.name() for c in quick.wire_item("C1", 1).colours] != []
    store.apply("s", lambda d: d.set_signal("J3", "4", "SIG_EXAMPLE"))
    assert quick.block("J3") is not blocks["J3"]  # its pin rows changed
    assert all(quick.block(c) is blocks[c] for c in ("J1", "J2", "S1"))
    store.apply("a", lambda d: d.add_wire(("J1", "5"), ("J3", "4")))
    store.undo_stack.undo()
    store.undo_stack.redo()
    assert resets == []  # the table never reset for these
    assert all(quick.wires[k] is wires[k] for k in wires)


def test_a_rename_keeps_the_block_and_routes_no_wire(
    store: DocStore,
    pair: tuple[HarnessCanvas, HarnessCanvas, WiresTable],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """R232: a rename of a connector of 1,244 pins made its block and routed its wires again
    (0.3 s of each Enter in the Inspector). The block stays and shows the new name; no wire is
    routed; the canvas is the one of a full build (`test_each_change_...`)."""
    quick, full, _ = pair  # J2 has a place of its own: it stays where it is
    block = quick.block("J2")
    routed: list[object] = []
    route = quick._route
    monkeypatch.setattr(quick, "_route", lambda key: (routed.append(key), route(key)))
    store.apply("n", lambda d: d.rename_connector("J2", "J8"))
    assert quick.block("J8") is block and block.cid == "J8"
    assert routed == []
    assert canvas_state(quick) == canvas_state(full)
    store.apply("n", lambda d: d.rename_connector("J8", "J8_" + "X" * 40))  # a wider title
    assert quick.block("J8_" + "X" * 40) is block  # wider: its wires are routed (LAG3-03)
    assert routed != []
    assert canvas_state(quick) == canvas_state(full)


@pytest.mark.parametrize("cid", ["J1", "J2"])  # J1 placed by the canvas, J2 by hand
def test_a_rename_keeps_the_block_when_its_label_names_it(
    store: DocStore,
    pair: tuple[HarnessCanvas, HarnessCanvas, WiresTable],
    monkeypatch: pytest.MonkeyPatch,
    cid: str,
) -> None:
    """LAG3-03: the label of a block names its connector when the connector mates no device
    connector (`EX-1 [harness:J1]`), so each rename made the block of a connector of 1,244 pins
    again (0.1-0.3 s). The block stays, also when the new name or label makes it wider or
    narrower: the right dots move, the wires of the block alone are routed again, and the canvas
    is the one of a full build."""
    quick, full, _ = pair
    store.apply("mpn", lambda d: d.set_connector(cid, mpn="EX-CIRC-6 (EXAMPLE)"))
    for view in (quick, full):
        view.set_label_rule(LabelRule(LABEL_DEFAULT, {}, ()))
    block = quick.block(cid)
    assert cid in block.label
    routed: list[object] = []
    route = quick._route
    monkeypatch.setattr(quick, "_route", lambda key: (routed.append(key), route(key)))
    old = cid
    widths: list[float] = []
    for new in (cid + "Q", cid + "_" + "W" * 30, cid + "_LONG", "K"):
        routed.clear()
        width = block.rect().width()
        store.apply("n", lambda d, a=old, b=new: d.rename_connector(a, b))
        assert quick.block(new) is block and new in block.label
        assert canvas_state(quick) == canvas_state(full), new
        if block.rect().width() == width:
            assert routed == []
        else:  # only the wires of the block
            widths.append(block.rect().width())
            assert routed
            assert all(any(e is not None and e[0] == new for e in quick._ends[k]) for k in routed)
        old = new
    assert len(widths) >= 2  # wider and narrower


FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"


def test_a_wider_splice_places_the_tag_of_a_cable_that_no_more_goes_round_it(
    qtbot: Any, store: DocStore
) -> None:
    """WA-04: a rename that makes splice S1 of the flatsat W201 wider leads wire 3 of W1 (between
    two other connectors) the short way, not round the splice: its ends stay, so the tag of W1
    stayed at the middle of the old way, 17 points below where a build from nothing puts it.
    Also after undo and redo. The data is the EXAMPLE flatsat."""
    store.open(FLATSAT / "W201.yml")
    quick = HarnessCanvas(store)
    full = HarnessCanvas(store)
    store.changed.disconnect(full.sync)
    store.changed.connect(full.rebuild)
    for view in (quick, full):
        qtbot.addWidget(view)
        view.resize(900, 600)
        view.show()
        qtbot.waitExposed(view)
    assert canvas_state(quick) == canvas_state(full)
    width = quick.block("S1").rect().width()
    store.apply("n", lambda d: d.rename_connector("S1", "S1_" + "X" * 30))
    QApplication.processEvents()
    assert quick.block("S1_" + "X" * 30).rect().width() > width
    assert canvas_state(quick) == canvas_state(full)
    for step in (store.undo_stack.undo, store.undo_stack.redo):
        step()
        QApplication.processEvents()
        assert canvas_state(quick) == canvas_state(full), step


def test_store_keeps_snapshots_that_give_back_the_document(store: DocStore) -> None:
    store.apply("set up", _setup)
    doc = store.doc
    snap = Snapshot(doc)
    back = snap.doc()
    assert back is not doc
    assert back.data == doc.data and back.meta == doc.meta
    assert back.to_yaml() == doc.to_yaml() and back.to_meta() == doc.to_meta()
    assert 0 < len(snap)
    # the document of the store does not change in place: an edit makes a new one
    before = store.doc
    yml = before.to_yaml()
    store.apply("c", lambda d: d.set_wire("W1", 1, colour="BU"))
    assert store.doc is not before and before.to_yaml() == yml
    assert store.wires() is store.wires()  # read once per document


def test_the_store_collects_cycles_less_often_and_frees_the_old_document_at_once(
    qtbot: Any,
) -> None:
    """REQ-PERF-01: each edit makes a new document; a full collection of reference cycles (about
    0.3 s over a harness of 20,000 wires) came in most edits. The Workbench waits for 100 younger
    collections instead of 10 (never fewer, the other thresholds stay, the collector stays on);
    the old document needs no collection: it is freed by reference counting at once."""
    old = gc.get_threshold()
    try:
        gc.set_threshold(old[0], old[1], 10)
        store = DocStore()
        assert gc.get_threshold() == (old[0], old[1], FULL_COLLECTION_AFTER) and gc.isenabled()
        gc.set_threshold(old[0], old[1], 500)
        DocStore()
        assert gc.get_threshold() == (old[0], old[1], 500)  # a higher value is kept
    finally:
        gc.set_threshold(*old)
    store.apply("set up", _setup)
    before = weakref.ref(store.doc)
    gc.disable()
    try:
        store.apply("c", lambda d: d.set_wire("W1", 1, colour="BU"))
        assert before() is None  # freed without a collection: a document holds no cycles
    finally:
        gc.enable()


def test_copy_data_is_a_deep_copy_that_keeps_shared_values() -> None:
    shared = ["RD", "BK"]
    data: dict[str, Any] = {"a": shared, "b": {"c": shared, "d": (1, [2])}, 3: None}
    out = copy_data(data)
    assert out == data
    assert out["a"] is out["b"]["c"] and out["a"] is not shared
    assert out["b"]["d"][1] is not data["b"]["d"][1]


def test_a_document_with_one_wire_in_two_sets_draws_both(
    tmp_path: Path, qtbot: Any, store: DocStore
) -> None:
    yml = tmp_path / "h.yml"
    yml.write_text(
        "connectors:\n  X1: {pins: [1, 2]}\n  X2: {pins: [1, 2]}\n"
        "cables:\n  W1: {wirecount: 1}\n"
        "connections:\n  - [{X1: [1]}, {W1: [1]}]\n  - [{W1: [1]}, {X2: [1]}]\n",
        encoding="utf-8",
    )
    store.open(yml)
    quick = HarnessCanvas(store)
    qtbot.addWidget(quick)
    assert len(quick._items) == len([w for w in store.wires() if w.cable == "W1"])
    store.select([wire_id("W1", 1)])
    assert all(item.isSelected() for item in quick._items.values())


def _tags(canvas: HarnessCanvas) -> dict[str, tuple[float, float]]:
    tags = canvas.cable_labels.items()
    return {c: (round(t.pos().x(), 3), round(t.pos().y(), 3)) for c, t in tags}


def _cables(d: HarnessDoc) -> None:
    """Cable C1 of two wires between J1 and J2, cable C2 of two wires between J1 and J4 far below,
    and J3 with no wire, far away."""
    for cid, pins in (("J1", "1-4"), ("J2", "1-2"), ("J3", "1-2"), ("J4", "1-2")):
        d.add_connector(cid, pins)
    d.add_wire(("J1", "1"), ("J2", "1"), cable="C1", colour="RD")
    d.add_wire(("J1", "2"), ("J2", "2"), cable="C1", colour="BK")
    d.add_wire(("J1", "3"), ("J4", "1"), cable="C2", colour="WH")
    d.add_wire(("J1", "4"), ("J4", "2"), cable="C2", colour="GN")
    d.meta.layout.update(J1=Point(0, 0), J2=Point(700, 0), J3=Point(0, 1500), J4=Point(700, 3000))


def test_an_edit_places_again_only_the_tags_that_a_changed_block_touches(
    qtbot: Any, store: DocStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    """REQ-PERF-01: a rename of a signal makes its block again; before, that placed the tag of
    every cable again (2,000 tags, 0.35 s on 20,000 wires). Now only the tags whose search the
    block's old or new area touches are placed again, and the tags stay where a build from
    nothing puts them: also after a block was dragged into a tag (the drop is an edit that moves
    no block of the document) and after the zoom hid the pin rows."""
    store.apply("set up", _cables)
    store.undo_stack.clear()
    quick = HarnessCanvas(store)
    full = HarnessCanvas(store)
    store.changed.disconnect(full.sync)
    store.changed.connect(full.rebuild)
    for view in (quick, full):
        qtbot.addWidget(view)
        view.resize(900, 600)
        view.show()
        qtbot.waitExposed(view)
    assert set(quick.cable_labels) == {"C1", "C2"} and _tags(quick) == _tags(full)
    placed: list[int] = []
    real = HarnessCanvas._tag_place

    def counted(self: HarnessCanvas, items: list[WireItem], box: Any) -> Any:
        if self is quick:
            placed.append(len(items))
        return real(self, items, box)

    monkeypatch.setattr(HarnessCanvas, "_tag_place", counted)
    # a rename of a signal on J3 (no wire, far from both cables): its block is made again
    old_block = quick.blocks["J3"]
    store.apply("s", lambda d: d.set_signal("J3", "1", "SIG_EXAMPLE"))
    QApplication.processEvents()
    assert quick.blocks["J3"] is not old_block  # made again
    assert placed == [] and _tags(quick) == _tags(full)
    # the same on J4: its block is in the search of the tag of C2 only
    store.apply("s", lambda d: d.set_signal("J4", "1", "SIG_EXAMPLE"))
    QApplication.processEvents()
    assert len(placed) <= 1 and _tags(quick) == _tags(full)
    # J3 dragged onto the tag of C1 and dropped (as the canvas does: the block is there, then
    # the drop writes the layout); then the tag of C1 is placed off J3
    placed.clear()
    tag = quick.cable_labels["C1"].sceneBoundingRect()
    block = quick.blocks["J3"]
    block.setPos(tag.center() - block.rect().center())
    store.apply("m", lambda d: d.meta.layout.update(J3=Point(block.pos().x(), block.pos().y())))
    QApplication.processEvents()
    assert placed and _tags(quick) == _tags(full)
    assert not quick.cable_labels["C1"].sceneBoundingRect().intersects(block.sceneBoundingRect())
    # the zoom hides the pin rows: the next edit places the tags as a build at this zoom
    for view in (quick, full):
        while view.detail:
            view.zoom_out()
    assert not quick.detail and not full.detail
    store.apply("c", lambda d: d.set_wire("C1", 1, colour="VT"))
    QApplication.processEvents()
    assert _tags(quick) == _tags(full)
    for cable in ("C1", "C2"):  # the tag is placed again when its own wires change
        placed.clear()
        store.apply("c", lambda d, cable=cable: d.set_wire(cable, 2, colour="YE"))
        QApplication.processEvents()
        assert _tags(quick) == _tags(full)
