# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""A large SVG of the Preview (pictures of connectors and cables: WireViz embeds each picture once
per use) is read for the picture beside the window (LAG-06: 12 uses of a 4.9 MB photo gave a
78.6 MB SVG that held the window for about 2 s after each change). The window answers while it is
read, the old picture stays until the new one is there, an older reading that ends late is
dropped, the picture is the one a reading in the window gives, and a small SVG is read at once as
before. All values are EXAMPLE data."""

from __future__ import annotations

import threading
from typing import Any

import pytest
from PySide6.QtCore import QMetaObject, QObject, Qt, QTimer, Slot
from PySide6.QtGui import QImage, QPainter
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication
from shiboken6 import isValid

import hds.gui.preview_pane as pp
from hds.gui import graphviz_check
from hds.gui.commands import DocStore
from hds.gui.preview_pane import PreviewPane
from wireviz import wireviz

GATE_S = 20  # a held reader gives up after this long, so a broken test fails instead of hanging
SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="20">'
    '<rect width="{w}" height="20" fill="#336699"/></svg>'
)


class Gate(QObject):
    """Holds the thread of the SVG reader until the test opens it: a slot queued there before
    the reading of the picture waits on an event."""

    def __init__(self) -> None:
        super().__init__()
        self.opened = threading.Event()
        self.holding = threading.Event()

    @Slot()
    def hold(self) -> None:
        self.holding.set()
        self.opened.wait(GATE_S)


def _gate() -> Gate:
    thread, _reader = pp.svg_reader()
    gate = Gate()
    gate.moveToThread(thread)
    QMetaObject.invokeMethod(gate, "hold", Qt.ConnectionType.QueuedConnection)
    assert gate.holding.wait(5)
    return gate


@pytest.fixture
def pane(qtbot: Any, store: DocStore, monkeypatch: pytest.MonkeyPatch) -> PreviewPane:
    """A Preview whose WireViz gives an SVG as wide as the number of connectors times 40."""
    monkeypatch.setattr(graphviz_check, "dot_available", lambda **_kw: True)
    monkeypatch.setattr(
        wireviz, "parse", lambda inp, **_kw: SVG.format(w=40 * len(inp.get("connectors", {})))
    )
    p = PreviewPane(store)
    qtbot.addWidget(p)
    p.resize(600, 400)
    p.show()
    return p


def _connectors(store: DocStore, n: int) -> None:
    for k in range(len(store.doc.data.get("connectors", {})), n):
        store.apply("add", lambda d, k=k: d.add_connector(f"J{k + 1}", "1-3"))


def test_a_large_svg_is_read_beside_the_window(
    qtbot: Any, store: DocStore, pane: PreviewPane, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-PERF-52: an SVG larger than `SVG_IN_WINDOW` is read in the thread of the SVG reader:
    while it is read the window goes on with its events and the pane is busy; then the picture
    shows, read by a renderer that now belongs to the window thread."""
    monkeypatch.setattr(pp, "SVG_IN_WINDOW", 10)
    _connectors(store, 1)
    gate = _gate()
    pane.refresh()
    qtbot.waitUntil(lambda: not pane._busy, timeout=5000)  # WireViz is done; the reading waits
    fired: list[bool] = []
    QTimer.singleShot(0, lambda: fired.append(True))
    qtbot.waitUntil(lambda: bool(fired), timeout=2000)  # the window is not held by the reading
    assert pane.busy and pane.last_svg == "" and not pane.svg_widget.isVisibleTo(pane)
    with qtbot.waitSignal(pane.rendered, timeout=5000):
        gate.opened.set()
    assert not pane.busy
    assert pane.last_svg == SVG.format(w=40)
    assert pane.svg_widget.isVisibleTo(pane) and pane.svg_widget.renderer().isValid()
    # the renderer stays in the thread of the reader, with no parent (LAG2-07: no Python there)
    assert pane.svg_widget.renderer().thread() is pp.svg_reader()[0]
    assert pane.svg_widget.renderer().defaultSize().width() == 40


def test_the_old_picture_stays_and_a_late_reading_is_dropped(
    qtbot: Any, store: DocStore, pane: PreviewPane, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-PERF-52: after a change the old picture stays (marked out of date) while the new SVG is
    read; when a newer drawing comes before the reading ends, the older reading is dropped and
    the newest picture shows."""
    monkeypatch.setattr(pp, "SVG_IN_WINDOW", 10)
    _connectors(store, 1)
    with qtbot.waitSignal(pane.rendered, timeout=5000):
        pane.refresh()
    gate = _gate()
    _connectors(store, 2)
    pane.refresh()
    qtbot.waitUntil(lambda: not pane._busy, timeout=5000)
    first = pane._reading
    assert first and pane.stale and pane.last_svg == SVG.format(w=40)  # the old one stays
    _connectors(store, 3)
    pane.refresh()
    qtbot.waitUntil(lambda: not pane._busy and pane._reading != first, timeout=5000)
    with qtbot.waitSignal(pane.rendered, timeout=5000):
        gate.opened.set()
    for _ in range(5):
        QApplication.processEvents()
    assert pane.last_svg == SVG.format(w=120) and not pane.busy and not pane.stale
    assert pane.svg_widget.renderer().defaultSize().width() == 120


def test_the_picture_read_beside_the_window_is_the_one_read_in_it(
    qtbot: Any, store: DocStore, pane: PreviewPane, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-PERF-52: the picture of a renderer of the reader paints the same pixels as a renderer
    that read the same SVG in the window thread."""
    monkeypatch.setattr(pp, "SVG_IN_WINDOW", 10)
    _connectors(store, 2)
    with qtbot.waitSignal(pane.rendered, timeout=5000):
        pane.refresh()

    def pixels(renderer: QSvgRenderer) -> QImage:
        image = QImage(80, 20, QImage.Format.Format_ARGB32)
        image.fill(0)
        painter = QPainter(image)
        renderer.render(painter)
        painter.end()
        return image

    here = QSvgRenderer(pp._bytes(pane.last_svg))
    assert pixels(pane.svg_widget.renderer()) == pixels(here)


def test_a_small_svg_is_read_at_once_as_before(
    qtbot: Any, store: DocStore, pane: PreviewPane
) -> None:
    """R-PERF-52: an SVG of at most `SVG_IN_WINDOW` (a usual harness) is read in the window
    thread when it comes, without the reader."""
    assert pp.SVG_IN_WINDOW >= 200_000
    _connectors(store, 1)
    with qtbot.waitSignal(pane.rendered, timeout=5000):
        pane.refresh()
    assert not pane._reader_connected and pane._reading == 0
    assert pane.svg_widget.renderer().defaultSize().width() == 40


def _grab(pane: PreviewPane) -> QImage:
    return pane.svg_widget.viewport().grab().toImage()


def test_a_large_svg_is_drawn_beside_the_window_for_the_fitted_view(
    qtbot: Any, store: DocStore, pane: PreviewPane, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-PERF-53: when the view shows a fitted picture, the reader also draws the new picture for
    the view (LAG-07), and the view shows that drawing in place of the SVG item: the same pixels
    as the item draws. A zoom gives the item back."""
    monkeypatch.setattr(pp, "SVG_IN_WINDOW", 10)
    _connectors(store, 2)
    with qtbot.waitSignal(pane.rendered, timeout=5000):
        pane.refresh()  # the first picture: the view was hidden, nothing to draw for
    assert pane.svg_widget._drawing is None
    _connectors(store, 3)
    with qtbot.waitSignal(pane.rendered, timeout=5000):
        pane.refresh()
    view = pane.svg_widget
    assert view._drawing is not None and not view._item.isVisible()
    assert view.renderer().thread() is pp.svg_reader()[0] and view.renderer().parent() is None
    drawn = _grab(pane)
    view._drop_drawing()
    assert view._drawing is None and view._item.isVisible()
    assert _grab(pane) == drawn  # the item paints what the drawing showed
    view.zoom_in()
    assert view._drawing is None


def test_the_drawing_stays_while_the_next_picture_is_drawn(
    qtbot: Any, store: DocStore, pane: PreviewPane, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-PERF-53: finding the fitted view of the next picture puts the view back at once, so the
    drawing of the old picture stays shown (else the window drew the whole old SVG again); a
    picture drawn for another size of the view is not shown."""
    monkeypatch.setattr(pp, "SVG_IN_WINDOW", 10)
    _connectors(store, 1)
    with qtbot.waitSignal(pane.rendered, timeout=5000):
        pane.refresh()
    _connectors(store, 2)
    with qtbot.waitSignal(pane.rendered, timeout=5000):
        pane.refresh()
    view = pane.svg_widget
    old = view._drawing
    assert old is not None
    before = view.viewportTransform()
    drawing = view.drawing_for(QSvgRenderer(pp._bytes(SVG.format(w=400))))
    assert drawing is not None and view._drawing is old and view.viewportTransform() == before
    assert drawing.transform != before
    drawing.painter.end()
    pane.resize(500, 300)
    QApplication.processEvents()
    assert view._drawing is None  # the view changed size: the old drawing only stands in
    renderer = QSvgRenderer(pp._bytes(SVG.format(w=400)))
    view.use(renderer, drawing)  # drawn for the size of before: not shown
    assert view._drawing is None and view._item.isVisible()


def test_a_pane_leaves_the_readings_of_another_pane_alone(
    qtbot: Any, store: DocStore, pane: PreviewPane, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-PERF-52: the SVG reader is one for the program, so every pane hears of every reading;
    a second pane (another window) must not delete the renderer of a reading it did not start
    (it was deleted while the first pane showed it, and the next paint crashed)."""
    monkeypatch.setattr(pp, "SVG_IN_WINDOW", 10)
    other = PreviewPane(DocStore())
    qtbot.addWidget(other)
    other._show(SVG.format(w=80), "", [])  # connects the other pane to the reader
    qtbot.waitUntil(lambda: not other.busy, timeout=5000)
    _connectors(store, 2)
    with qtbot.waitSignal(pane.rendered, timeout=5000):
        pane.refresh()
    for _ in range(5):
        QApplication.processEvents()  # a deleteLater of the other pane would run here
    # the drawing of the first picture for the view of the pane (LAG2-07) ends too
    qtbot.waitUntil(lambda: pane._started == set() and other._started == set(), timeout=5000)
    renderer = pane.svg_widget.renderer()
    assert isValid(renderer) and renderer.isValid()
    assert renderer.defaultSize().width() == 80


def _drawn_twice(qtbot: Any, store: DocStore, pane: PreviewPane) -> None:
    """A picture read beside the window and drawn for the fitted view (the second picture: the
    view had no size at the first)."""
    _connectors(store, 2)
    with qtbot.waitSignal(pane.rendered, timeout=5000):
        pane.refresh()
    _connectors(store, 3)
    with qtbot.waitSignal(pane.rendered, timeout=5000):
        pane.refresh()
    qtbot.waitUntil(lambda: pane.svg_widget.has_drawing and not pane._redrawing, timeout=5000)


def test_a_new_size_of_the_view_is_drawn_beside_the_window(
    qtbot: Any, store: DocStore, pane: PreviewPane, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-PERF-82 (LAG2-07): when the view of a picture drawn beside the window changes its size
    (the window, a switch from the System tab, whose page has no Inspector beside it), the old
    drawing stands in, stretched, and the reader draws the picture for the new size; the SVG item
    does not draw the whole SVG in the window thread. The new drawing shows the same pixels as
    the item. Back at the size of before, the drawing of before shows at once."""
    monkeypatch.setattr(pp, "SVG_IN_WINDOW", 10)
    _drawn_twice(qtbot, store, pane)
    view = pane.svg_widget
    first = view._drawing
    assert first is not None
    pane.resize(700, 500)
    QApplication.processEvents()
    assert view.waiting and not view._item.isVisible() and pane._redrawing
    _grab(pane)  # the stretched picture paints
    qtbot.waitUntil(lambda: view.has_drawing, timeout=5000)
    assert not view.waiting and not view._item.isVisible() and pane._started == set()
    assert view._drawing is not first and view.fits(view._drawing)
    drawn = _grab(pane)
    view._drop_drawing()
    assert _grab(pane) == drawn  # the item paints what the drawing showed
    pane.resize(600, 400)  # no drawing to stand in: the item draws, a drawing comes for later
    QApplication.processEvents()
    pane.resize(700, 500)
    QApplication.processEvents()
    qtbot.waitUntil(lambda: view.has_drawing and not pane._redrawing, timeout=5000)
    assert view.fits(view._drawing)
    pane.resize(800, 500)
    QApplication.processEvents()
    assert view.waiting
    pane.resize(700, 500)  # before the new drawing came: the one of this size shows
    QApplication.processEvents()
    assert view.has_drawing and not view.waiting
    qtbot.waitUntil(lambda: pane._started == set(), timeout=5000)
    assert view.has_drawing and view.fits(view._drawing)  # the late drawing is not shown
    view.zoom_in()  # a zoom gives the item back
    assert not view.has_drawing and not view.waiting and view._item.isVisible()


def test_a_new_picture_drops_the_drawing_for_a_new_size(
    qtbot: Any, store: DocStore, pane: PreviewPane, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-PERF-82: a new picture that comes while the picture of before is drawn for a new size
    shows; the drawing of the old picture is dropped when it comes."""
    monkeypatch.setattr(pp, "SVG_IN_WINDOW", 10)
    _drawn_twice(qtbot, store, pane)
    gate = _gate()
    try:
        pane.resize(700, 500)
        QApplication.processEvents()
        assert pane._redrawing
        _connectors(store, 5)
        pane.refresh()
        qtbot.waitUntil(lambda: pane._reading != 0, timeout=5000)
    finally:
        gate.opened.set()
    qtbot.waitUntil(lambda: not pane.busy and pane._started == set(), timeout=5000)
    assert pane.svg_widget.renderer().defaultSize().width() == 200 and not pane._redrawing
    assert not pane.svg_widget.waiting


def test_a_switch_to_the_preview_shows_the_picture_without_drawing_it_again(
    qtbot: Any, store: DocStore, pane: PreviewPane
) -> None:
    """R-PERF-82 (LAG2-07): bringing up the Preview (its tab) draws the document only when the
    picture is older than it or there is none; an up-to-date picture shows as it is (each switch
    drew the whole diagram again). An older picture is drawn again after the view painted it."""
    starts: list[int] = []
    real = pane._start
    pane._start = lambda: (starts.append(1), real())[1]  # type: ignore[method-assign]
    _connectors(store, 2)
    pane.bring_up()
    assert starts == [] and pane._after_paint.isActive()  # the first picture: the tab paints
    assert pane.message_label.text() == pp.S.PREVIEW_DRAWING  # first, with its message (LAG2-06)
    qtbot.waitUntil(lambda: bool(pane.last_svg) and not pane.busy, timeout=5000)
    assert starts == [1]
    pane.bring_up()
    pane.bring_up(quiet=True)
    QApplication.processEvents()
    assert starts == [1]
    _connectors(store, 3)  # the picture is out of date now
    pane._timer.stop()
    pane.bring_up()
    assert starts == [1] and pane._after_paint.isActive()  # the old picture paints first
    qtbot.waitUntil(lambda: len(starts) == 2 and not pane.busy, timeout=5000)
    assert pane.svg_widget.renderer().defaultSize().width() == 120 and not pane.stale


def test_a_widget_of_qtbot_is_held_until_the_test_ends(qtbot: Any, store: DocStore) -> None:
    """The widgets of `qtbot.addWidget` stay until the test ends, also when the test holds them
    no more (`_deleted_at_the_end`): the garbage collector deleted one in the middle of its own
    paint after a test (Windows runner, PR 877)."""
    import gc
    import weakref

    pane = PreviewPane(store)
    qtbot.addWidget(pane)
    held = weakref.ref(pane)
    del pane
    gc.collect()
    assert held() is not None and isValid(held())


def test_the_first_large_picture_waits_for_its_drawing(
    qtbot: Any, store: DocStore, pane: PreviewPane, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-PERF-83 (LAG2-06): the first picture of a large SVG comes before the view has its size,
    so it has no drawing yet: the view stays empty until the reader drew it (a moment later),
    instead of the SVG item drawing the whole SVG in the window thread at its first paint (120 to
    190 ms for 1,244 wires, the window held). Then the drawing shows the picture of the item."""
    monkeypatch.setattr(pp, "SVG_IN_WINDOW", 10)
    view = pane.svg_widget
    shown: list[tuple[bool, bool, bool]] = []
    pane.rendered.connect(
        lambda: shown.append((view.waiting, view.has_drawing, view._item.isVisible()))
    )
    _connectors(store, 2)
    with qtbot.waitSignal(pane.rendered, timeout=5000):
        pane.refresh()
    assert shown == [(True, False, False)]  # shown empty: the item does not draw
    qtbot.waitUntil(lambda: view.has_drawing and not pane._redrawing, timeout=5000)
    assert not view.waiting and not view._item.isVisible() and view.fits(view._drawing)
    drawn = _grab(pane)
    view._drop_drawing()
    assert view._item.isVisible() and _grab(pane) == drawn


def test_the_counts_in_the_background_wait_while_the_preview_draws(
    qtbot: Any, store: DocStore, pane: PreviewPane, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-PERF-83 (LAG2-06): while the Preview draws a harness, the readers in the background
    (the count of the values to fill in, the plans) start no new harness: beside such a count
    the window stalled up to 0.2 s while a harness of 1,244 wires was drawn (two Python workers
    took the interpreter from the window thread in turn). They read on once it is shown."""
    from hds.gui import fill_count

    seen: list[int] = []
    drawing = threading.Event()
    go = threading.Event()

    def parse(inp: dict[str, Any], **_kw: Any) -> str:
        seen.append(fill_count._drawings[0])
        drawing.set()
        go.wait(GATE_S)
        return SVG.format(w=40 * len(inp.get("connectors", {})))

    monkeypatch.setattr(wireviz, "parse", parse)
    fill_count.window_waits()
    _connectors(store, 2)
    pane.refresh()
    assert drawing.wait(5)
    waited = threading.Event()
    reader = threading.Thread(target=lambda: (fill_count._wait_quiet(), waited.set()))
    reader.start()
    assert not waited.wait(0.3)  # a reader waits while the Preview draws
    go.set()
    qtbot.waitUntil(lambda: bool(pane.last_svg) and not pane.busy, timeout=5000)
    assert seen == [1] and fill_count._drawings[0] == 0
    assert fill_count._quiet_until[0] > 0  # and a moment more: the window shows the picture
    fill_count.window_waits()
    assert waited.wait(5)
    reader.join(5)


def test_a_first_large_picture_made_out_of_sight_waits_for_its_drawing(
    qtbot: Any, store: DocStore, pane: PreviewPane, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-PERF-91 (LAG3-06): the first large picture made while the tab of the Preview is not
    shown (an edit and a save on the Harness tab) stays held: at the switch to the tab the view
    shows empty and its first paint asks for the drawing, instead of the SVG item drawing the
    whole SVG in the window thread (115-125 ms for 1,244 wires here, 359 ms on Windows). The
    SVG item never paints; the drawing is the picture of the item."""
    monkeypatch.setattr(pp, "SVG_IN_WINDOW", 10)
    view = pane.svg_widget
    QApplication.processEvents()
    pane.hide()  # another tab
    _connectors(store, 2)
    with qtbot.waitSignal(pane.rendered, timeout=5000):
        pane.refresh()
    QApplication.processEvents()
    assert view.waiting and not view._item.isVisible()
    items: list[bool] = []
    view.painted.connect(lambda: items.append(view._item.isVisible()))
    pane.show()
    qtbot.waitUntil(lambda: view.has_drawing and not pane._redrawing, timeout=5000)
    assert items and not any(items)  # the item did not draw
    assert view.fits(view._drawing)
    drawn = _grab(pane)
    view._drop_drawing()
    assert view._item.isVisible() and _grab(pane) == drawn


def test_a_new_picture_made_out_of_sight_is_drawn_for_the_view(
    qtbot: Any, store: DocStore, pane: PreviewPane, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-PERF-91: once the view was shown, a new picture made while the tab is not shown is
    drawn beside the window for that view; the switch shows the drawing at once."""
    monkeypatch.setattr(pp, "SVG_IN_WINDOW", 10)
    view = pane.svg_widget
    _connectors(store, 2)
    pane.refresh()
    qtbot.waitUntil(lambda: view.has_drawing and not pane._redrawing, timeout=5000)
    pane.hide()
    _connectors(store, 3)
    with qtbot.waitSignal(pane.rendered, timeout=5000):
        pane.refresh()
    qtbot.waitUntil(lambda: view.has_drawing and not pane._redrawing, timeout=5000)
    pane.show()
    QApplication.processEvents()
    assert view.has_drawing and view.fits(view._drawing) and not view._item.isVisible()
    assert view.renderer().defaultSize().width() == 120
