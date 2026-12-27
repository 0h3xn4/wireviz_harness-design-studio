# SPDX-License-Identifier: GPL-3.0-only
"""The Preview tab draws the document with `wireviz.parse()` in a worker thread; without
Graphviz it shows how to install it. Also `graphviz_check.dot_available`."""

from __future__ import annotations

import shutil
import subprocess
import threading
import time
from typing import Any

import pytest
from PySide6.QtWidgets import QApplication

from hds.gui import graphviz_check
from hds.gui.commands import DocStore
from hds.gui.preview_pane import DELAY_MS, EMPTY_TEXT, PreviewPane
from hds.yaml_writer import HarnessDoc
from wireviz import wireviz

SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="40" height="20">'
    '<rect width="40" height="20" fill="#{n:06d}"/></svg>'
)


class Spy:
    """Stands in for `wireviz.parse`: records the calls and returns a small SVG that holds the
    number of connectors."""

    def __init__(self, delay: float = 0.0, fail: str | None = None) -> None:
        self.calls: list[tuple[dict[str, Any], dict[str, Any]]] = []
        self.threads: list[int] = []
        self.delay = delay
        self.fail = fail

    def __call__(self, inp: dict[str, Any], **kwargs: Any) -> str:
        self.calls.append((inp, kwargs))
        self.threads.append(threading.get_ident())
        time.sleep(self.delay)
        if self.fail:
            raise Exception(self.fail)
        return SVG.format(n=len(inp.get("connectors", {})))


def one_connector(store: DocStore, cid: str = "J1") -> None:
    store.apply("add", lambda d: d.add_connector(cid, "1-3"))


@pytest.fixture
def pane(qtbot: Any, store: DocStore) -> PreviewPane:
    p = PreviewPane(store)
    qtbot.addWidget(p)
    p.resize(600, 400)
    p.show()
    return p


def test_preview_calls_wireviz_parse_and_shows_the_svg(
    qtbot: Any, monkeypatch: pytest.MonkeyPatch, store: DocStore, pane: PreviewPane
) -> None:
    spy = Spy()
    monkeypatch.setattr(wireviz, "parse", spy)
    monkeypatch.setattr(graphviz_check, "dot_available", lambda **_kw: True)
    one_connector(store)
    with qtbot.waitSignal(pane.rendered, timeout=5000):
        pane.refresh()
    assert len(spy.calls) == 1
    data, kwargs = spy.calls[0]
    assert kwargs["return_types"] == "svg"
    assert "J1" in data["connectors"]
    assert data is not store.doc.data  # WireViz gets a copy
    assert spy.threads[0] != threading.get_ident()  # drawn in a worker thread
    assert pane.last_svg == SVG.format(n=1)
    assert pane.svg_widget.isVisibleTo(pane) and not pane.message_label.isVisibleTo(pane)
    assert pane.svg_widget.renderer().isValid()


def test_changes_are_debounced(
    qtbot: Any, monkeypatch: pytest.MonkeyPatch, store: DocStore, pane: PreviewPane
) -> None:
    spy = Spy()
    monkeypatch.setattr(wireviz, "parse", spy)
    monkeypatch.setattr(graphviz_check, "dot_available", lambda **_kw: True)
    with qtbot.waitSignal(pane.rendered, timeout=DELAY_MS + 5000):
        one_connector(store, "J1")
        one_connector(store, "J2")
        one_connector(store, "J3")
    assert len(spy.calls) == 1
    assert pane.last_svg == SVG.format(n=3)


def test_stale_results_are_dropped(
    qtbot: Any, monkeypatch: pytest.MonkeyPatch, store: DocStore, pane: PreviewPane
) -> None:
    spy = Spy(delay=0.3)
    monkeypatch.setattr(wireviz, "parse", spy)
    monkeypatch.setattr(graphviz_check, "dot_available", lambda **_kw: True)
    one_connector(store, "J1")
    shown: list[str] = []
    pane.rendered.connect(lambda: shown.append(pane.last_svg))
    pane.refresh()
    assert pane.busy
    one_connector(store, "J2")
    pane.refresh()  # the first job is stale now
    qtbot.waitUntil(lambda: bool(shown), timeout=5000)
    # R9: no fixed wait. One worker thread draws the jobs in turn, so both have ended; deliver
    # what they still queued before the check
    assert pane._pool.waitForDone(5000) and not pane.busy
    QApplication.processEvents()
    assert shown == [SVG.format(n=2)]  # the result of the old document never showed
    assert len(spy.calls) == 2


def test_dot_missing_shows_how_to_install_graphviz(
    qtbot: Any, monkeypatch: pytest.MonkeyPatch, store: DocStore, pane: PreviewPane
) -> None:
    spy = Spy()
    monkeypatch.setattr(wireviz, "parse", spy)
    monkeypatch.setattr(graphviz_check, "dot_available", lambda **_kw: False)
    one_connector(store)
    with qtbot.waitSignal(pane.rendered, timeout=5000):
        pane.refresh()
    assert spy.calls == []
    text = pane.message_label.text()
    assert text == graphviz_check.INSTALL_HINT
    assert "apt install graphviz" in text and "winget" in text and "\n" not in text
    assert pane.message_label.isVisibleTo(pane) and not pane.svg_widget.isVisibleTo(pane)


def test_the_preview_checks_graphviz_once_not_before_each_drawing(
    qtbot: Any, monkeypatch: pytest.MonkeyPatch, store: DocStore, pane: PreviewPane
) -> None:
    """R-DOT-14 (DOTSTOP-04): each check is one more `dot` that can hang while it exits, so the
    Preview checks once per `dot` of the PATH; a missing one is checked again at each drawing
    (a Graphviz installed while the Workbench runs is found), another one on the PATH anew."""
    spy = Spy()
    monkeypatch.setattr(wireviz, "parse", spy)
    asked: list[float] = []
    answer = [False]

    def available(timeout: float = 5.0) -> bool:
        asked.append(timeout)
        return answer[0]

    path = ["/opt/a/dot"]
    monkeypatch.setattr(graphviz_check, "dot_available", available)
    monkeypatch.setattr(graphviz_check.shutil, "which", lambda _name: path[0])
    for n, (ready, checks, drawn) in enumerate([(False, 1, 0), (True, 2, 1), (True, 2, 2)]):
        answer[0] = ready
        one_connector(store, f"J{n + 1}")
        with qtbot.waitSignal(pane.rendered, timeout=5000):
            pane.refresh()
        assert (len(asked), len(spy.calls)) == (checks, drawn), n
    path[0] = "/opt/b/dot"  # another Graphviz on the PATH
    one_connector(store, "J9")
    with qtbot.waitSignal(pane.rendered, timeout=5000):
        pane.refresh()
    assert (len(asked), len(spy.calls)) == (3, 3)


def test_wireviz_error_is_one_line_and_no_crash(
    qtbot: Any, monkeypatch: pytest.MonkeyPatch, store: DocStore, pane: PreviewPane
) -> None:
    monkeypatch.setattr(wireviz, "parse", Spy(fail="bad\nthing"))
    monkeypatch.setattr(graphviz_check, "dot_available", lambda **_kw: True)
    one_connector(store)
    with qtbot.waitSignal(pane.rendered, timeout=5000):
        pane.refresh()
    assert pane.message_label.text() == "WireViz cannot draw this harness: bad thing"


def test_empty_document_needs_no_drawing(
    qtbot: Any, monkeypatch: pytest.MonkeyPatch, store: DocStore, pane: PreviewPane
) -> None:
    spy = Spy()
    monkeypatch.setattr(wireviz, "parse", spy)
    with qtbot.waitSignal(pane.rendered, timeout=1000):
        pane.refresh()
    assert spy.calls == [] and pane.message_label.text() == EMPTY_TEXT


def test_hidden_pane_waits_until_shown(
    qtbot: Any, monkeypatch: pytest.MonkeyPatch, store: DocStore
) -> None:
    spy = Spy()
    monkeypatch.setattr(wireviz, "parse", spy)
    monkeypatch.setattr(graphviz_check, "dot_available", lambda **_kw: True)
    p = PreviewPane(store)
    qtbot.addWidget(p)
    one_connector(store)
    # R9: wait for the timer itself, not for a fixed time that a busy machine can overrun
    assert p._timer.isActive()
    with qtbot.waitSignal(p._timer.timeout, timeout=DELAY_MS + 5000):
        pass
    assert p._pool.waitForDone(5000)
    QApplication.processEvents()
    assert spy.calls == [] and not p.busy
    with qtbot.waitSignal(p.rendered, timeout=DELAY_MS + 5000):
        p.show()
    assert len(spy.calls) == 1


@pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz dot is not installed")
def test_real_wireviz_svg_of_the_bench(
    qtbot: Any,
    store: DocStore,
    pane: PreviewPane,
    bench_yml: Any,
    capfd: pytest.CaptureFixture[str],
) -> None:
    store.open(bench_yml)
    with qtbot.waitSignal(pane.rendered, timeout=30000):
        pane.refresh()
    assert "<svg" in pane.last_svg and "J1" in pane.last_svg
    assert pane.svg_widget.renderer().isValid()
    print("still printing")  # the quiet stdout of the worker lets the main thread print
    assert "still printing" in capfd.readouterr().out


def test_render_does_not_change_the_document(
    qtbot: Any, monkeypatch: pytest.MonkeyPatch, store: DocStore, pane: PreviewPane
) -> None:
    def mutate(inp: dict[str, Any], **kwargs: Any) -> str:
        inp["connectors"].clear()
        return SVG.format(n=0)

    monkeypatch.setattr(wireviz, "parse", mutate)
    monkeypatch.setattr(graphviz_check, "dot_available", lambda **_kw: True)
    one_connector(store)
    before = HarnessDoc(dict(store.doc.data)).to_yaml()
    with qtbot.waitSignal(pane.rendered, timeout=5000):
        pane.refresh()
    assert store.doc.to_yaml() == before


# ---- graphviz_check -----------------------------------------------------------------------------
@pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz dot is not installed")
def test_dot_available_with_graphviz() -> None:
    assert graphviz_check.dot_available() is True


def test_dot_not_on_path(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(graphviz_check.shutil, "which", lambda _name: None)
    assert graphviz_check.dot_available() is False


def test_dot_that_hangs_or_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    from hds import dot_limit

    monkeypatch.setattr(graphviz_check.shutil, "which", lambda _name: "/x/dot")

    def hang(_cmd: Any, seconds: float) -> Any:  # the wait of the drawings (CHKH-13)
        raise dot_limit.DotStopped(seconds)

    monkeypatch.setattr(dot_limit, "run_limited", hang)
    # stopped twice: not "missing" (DOTSTOP-04); the drawings try it with their own limit
    assert graphviz_check.state(timeout=0.1) == graphviz_check.NO_ANSWER
    assert graphviz_check.dot_available(timeout=0.1) is True

    def broken(*_a: Any, **_kw: Any) -> Any:
        return subprocess.CompletedProcess(["dot", "-V"], 1, b"", b"error")

    monkeypatch.setattr(dot_limit, "run_limited", broken)
    assert graphviz_check.dot_available() is False
