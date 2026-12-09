# SPDX-License-Identifier: GPL-3.0-only
"""The Preview tab: the WireViz diagram of the document, drawn by `wireviz.parse()`.

A change starts a timer (about 400 ms); when it ends, a worker thread asks WireViz for the SVG.
Nothing is drawn while the tab is hidden: the tab draws when it is shown. The worker gets the
document of the store as it is (the store never changes a document in place) and copies it
itself, so the edit does not wait for a copy. A result that belongs to an older document is
dropped. When Graphviz `dot` is not installed, the
tab shows one line that tells how to install it."""

from __future__ import annotations

import copy
import io
import sys
import threading
from pathlib import Path
from typing import Any, TextIO

from PySide6.QtCore import QByteArray, QObject, QRunnable, Qt, QThreadPool, QTimer, Signal
from PySide6.QtGui import QShowEvent
from PySide6.QtSvgWidgets import QSvgWidget
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from hds.gui import graphviz_check
from hds.gui import strings as S
from hds.gui.commands import DocStore
from hds.gui.theme import current_theme, mark
from wireviz import wireviz  # the core engine draws the diagram

DELAY_MS = 400
EMPTY_TEXT = S.PREVIEW_EMPTY


class _QuietThreads(io.TextIOBase):
    """`sys.stdout` that drops what the preview threads print (WireViz prints its warnings) and
    passes everything else on. `contextlib.redirect_stdout` is not safe in a thread: it swaps
    `sys.stdout` for the whole program."""

    def __init__(self, base: TextIO) -> None:
        super().__init__()
        self.base = base
        self.quiet: set[int] = set()

    def write(self, s: str) -> int:
        if threading.get_ident() in self.quiet:
            return len(s)
        return self.base.write(s)

    def flush(self) -> None:
        self.base.flush()


_lock = threading.Lock()


def _quiet_stdout() -> _QuietThreads:
    with _lock:
        out = sys.stdout
        if isinstance(out, _QuietThreads):
            return out
        quiet = _QuietThreads(out)
        sys.stdout = quiet
        return quiet


def render_svg(data: dict[str, Any], base_dir: Path | None = None) -> str:
    """The SVG of a WireViz harness dict. Raises what WireViz raises."""
    quiet = _quiet_stdout()
    me = threading.get_ident()
    quiet.quiet.add(me)
    try:
        images: list[Any] = [base_dir] if base_dir is not None else []  # a new list each call
        svg = wireviz.parse(copy.deepcopy(data), return_types="svg", image_paths=images)
    finally:
        quiet.quiet.discard(me)
    return svg if isinstance(svg, str) else bytes(svg).decode("utf-8")


class _Relay(QObject):
    done = Signal(int, str, str)  # generation, svg, problem


class _Job(QRunnable):
    def __init__(
        self, relay: _Relay, generation: int, data: dict[str, Any], base: Path | None
    ) -> None:
        super().__init__()
        self.relay = relay
        self.generation = generation
        self.data = data
        self.base = base

    def run(self) -> None:
        if not graphviz_check.dot_available():
            self.relay.done.emit(self.generation, "", graphviz_check.INSTALL_HINT)
            return
        try:
            svg = render_svg(self.data, self.base)
        except Exception as exc:  # WireViz raises plain Exception for every input problem
            text = " ".join(str(exc).split()) or type(exc).__name__
            self.relay.done.emit(self.generation, "", S.PREVIEW_FAILED.format(error=text))
            return
        self.relay.done.emit(self.generation, svg, "")


class PreviewPane(QWidget):
    """Shows the WireViz SVG of the document. `rendered` is emitted when the view changed."""

    rendered = Signal()

    def __init__(self, store: DocStore, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.store = store
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(1)
        self._relay = _Relay(self)
        self._relay.done.connect(self._done, Qt.ConnectionType.QueuedConnection)
        self._generation = 0
        self._busy = False
        self._again = False
        self._dirty = True
        self.last_svg = ""
        self.message_label = QLabel(EMPTY_TEXT, self)
        self.message_label.setWordWrap(True)
        self.message_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        mark(self.message_label, "muted")
        self.svg_widget = QSvgWidget(self)
        self.svg_widget.renderer().setAspectRatioMode(Qt.AspectRatioMode.KeepAspectRatio)
        self.svg_widget.hide()
        layout = QVBoxLayout(self)
        gap = current_theme().space(16)
        layout.setContentsMargins(gap, gap, gap, gap)
        layout.addWidget(self.message_label)
        layout.addWidget(self.svg_widget, 1)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(DELAY_MS)
        self._timer.timeout.connect(self._auto)
        store.changed.connect(self._schedule)

    # ---- public -------------------------------------------------------------------------------
    def refresh(self) -> None:
        """Draw the diagram of the document now (in the worker thread)."""
        self._timer.stop()
        self._dirty = False
        self._generation += 1
        if self.store.is_empty:
            self._show("", EMPTY_TEXT)
            return
        if self._busy:
            self._again = True  # the running job is stale; start again when it ends
            return
        self._start()

    @property
    def busy(self) -> bool:
        return self._busy

    # ---- inside -------------------------------------------------------------------------------
    def _schedule(self) -> None:
        self._dirty = True
        self._timer.start()

    def _auto(self) -> None:
        if self.isVisible():
            self.refresh()

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        if self._dirty and not self._timer.isActive():
            self._timer.start()

    def _start(self) -> None:
        self._busy = True
        self._again = False
        path = self.store.path
        job = _Job(
            self._relay,
            self._generation,
            self.store.doc.data,  # never changed in place; `render_svg` copies it
            path.parent if path is not None else None,
        )
        self._pool.start(job)

    def _done(self, generation: int, svg: str, problem: str) -> None:
        self._busy = False
        if self._again or generation != self._generation:
            if not self.store.is_empty:  # a newer document waits: draw that one
                self._start()
            return
        self._show(svg, problem)

    def _show(self, svg: str, problem: str) -> None:
        self.last_svg = svg
        if svg:
            self.svg_widget.load(QByteArray(svg.encode("utf-8")))
            self.svg_widget.renderer().setAspectRatioMode(Qt.AspectRatioMode.KeepAspectRatio)
            self.svg_widget.show()
            self.message_label.hide()
        else:
            self.svg_widget.hide()
            self.message_label.setText(problem)
            self.message_label.show()
        self.rendered.emit()
