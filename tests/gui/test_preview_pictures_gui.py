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
    assert pane.svg_widget.renderer().thread() is QApplication.instance().thread()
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
    assert view.renderer().thread() is QApplication.instance().thread()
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
    assert view._drawing is None  # the view changed size: the item draws again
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
    renderer = pane.svg_widget.renderer()
    assert isValid(renderer) and renderer.isValid()
    assert renderer.defaultSize().width() == 80
    assert pane._started == set() and other._started == set()
