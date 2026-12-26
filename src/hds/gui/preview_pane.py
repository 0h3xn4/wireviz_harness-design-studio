# SPDX-License-Identifier: GPL-3.0-only
"""The Preview tab: the WireViz diagram of the document, drawn by `wireviz.parse()`.

A change starts a timer (about 400 ms); when it ends, a worker thread asks WireViz for the SVG.
Nothing is drawn while the tab is hidden: the tab draws when it is shown. The worker gets the
document of the store as it is (the store never changes a document in place) and copies it
itself, so the edit does not wait for a copy. A result that belongs to an older document is
dropped. When Graphviz `dot` is not installed, the
tab shows one line that tells how to install it.

While the first diagram is drawn the tab says so; after an edit the old diagram stays, with a
line that says it is out of date, until the new one is there (AUD-33). The diagram is in a view
that zooms (Ctrl+wheel, the buttons, Fit) and moves with a drag. What WireViz prints while it
draws (its warnings: an unknown colour, a unit it ignores) is shown under the diagram (AUD-23).

A large SVG (pictures of connectors and cables: WireViz embeds each one once per use) is read
for the picture in a Qt thread of its own (`svg_reader`), so the window answers while it is read
(LAG-06); the old picture stays until the new one is there. The picture is the same."""

from __future__ import annotations

import atexit
import copy
import io
import itertools
import sys
import threading
from pathlib import Path
from typing import Any, TextIO

from PySide6.QtCore import (
    Q_ARG,
    QByteArray,
    QCoreApplication,
    QMetaObject,
    QObject,
    QRunnable,
    Qt,
    QThread,
    QThreadPool,
    QTimer,
    Signal,
    Slot,
)
from PySide6.QtGui import QKeySequence, QPainter, QResizeEvent, QShowEvent, QWheelEvent
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtSvgWidgets import QGraphicsSvgItem
from PySide6.QtWidgets import (
    QGraphicsScene,
    QGraphicsView,
    QHBoxLayout,
    QLabel,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from hds import dot_limit
from hds.gui import graphviz_check
from hds.gui import strings as S
from hds.gui.a11y import say_description
from hds.gui.commands import DocStore
from hds.gui.icons import icon
from hds.gui.theme import current_theme, mark
from wireviz import wireviz  # the core engine draws the diagram

DELAY_MS = 400
# An SVG larger than this (bytes) is read for the picture beside the window (LAG-06): WireViz
# embeds each picture of a connector or cable once per use, so 12 uses of a 4.9 MB photo gave a
# 78.6 MB SVG that held the window for about 2 s each time it was read. A smaller one is read at
# once, as before (a harness without pictures gives well under 1 MB).
SVG_IN_WINDOW = 4_000_000
EMPTY_TEXT = S.PREVIEW_EMPTY
ZOOM_STEP = 1.25
ZOOM_RANGE = (0.05, 8.0)  # the smallest and largest zoom, as a factor of the SVG size
#: the keys of Zoom in, Zoom out and Fit to window: the View menu, the canvas and the Preview tab
ZOOM_KEYS = {"zoom_in": "Ctrl++", "zoom_out": "Ctrl+-", "fit": "Ctrl+0"}
ZOOM_ICONS = {"zoom_in": "zoom-in", "zoom_out": "zoom-out", "fit": "fit"}


class _QuietThreads(io.TextIOBase):
    """`sys.stdout` that drops what the preview threads print (WireViz prints its warnings) and
    passes everything else on. `contextlib.redirect_stdout` is not safe in a thread: it swaps
    `sys.stdout` for the whole program."""

    def __init__(self, base: TextIO) -> None:
        super().__init__()
        self.base = base
        self.quiet: dict[int, list[str]] = {}  # thread -> what it printed

    def write(self, s: str) -> int:
        kept = self.quiet.get(threading.get_ident())
        if kept is not None:
            kept.append(s)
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
    return render_with_warnings(data, base_dir)[0]


def render_with_warnings(
    data: dict[str, Any], base_dir: Path | None = None
) -> tuple[str, list[str]]:
    """The SVG of a WireViz harness dict and the lines WireViz printed while it drew it (its
    warnings). Raises what WireViz raises."""
    dot_limit.install()  # a dot that never answers is stopped (R200)
    quiet = _quiet_stdout()
    me = threading.get_ident()
    printed: list[str] = []
    quiet.quiet[me] = printed
    try:
        images: list[Any] = [base_dir] if base_dir is not None else []  # a new list each call
        svg = wireviz.parse(copy.deepcopy(data), return_types="svg", image_paths=images)
    finally:
        quiet.quiet.pop(me, None)
    lines = [line.strip() for line in "".join(printed).splitlines() if line.strip()]
    text = svg if isinstance(svg, str) else bytes(svg).decode("utf-8")
    return text, list(dict.fromkeys(lines))


class _SvgReader(QObject):
    """Reads an SVG into a `QSvgRenderer` in a Qt thread of its own (LAG-06). The renderer is
    moved into that thread and its C++ slot `load` is queued there, so the reading runs from the
    C++ event loop of the thread with no Python on its stack: the window thread keeps Python and
    answers (a Python worker would hold Python for the whole 2 s, PySide does not let go of it in
    `load`). Then `_hand`, queued after it, moves the renderer back to the window thread and says
    so with `ready` (the number of the reading, the renderer)."""

    ready = Signal(int, object)

    def __init__(self) -> None:
        super().__init__()
        self._renderers: dict[int, QSvgRenderer] = {}

    def read(self, number: int, svg: QByteArray, thread: QThread) -> None:
        """Start reading `svg` as reading `number` (called in the window thread)."""
        renderer = QSvgRenderer()
        renderer.moveToThread(thread)
        self._renderers[number] = renderer
        QMetaObject.invokeMethod(
            renderer, "load", Qt.ConnectionType.QueuedConnection, Q_ARG(QByteArray, svg)
        )
        QMetaObject.invokeMethod(
            self, "_hand", Qt.ConnectionType.QueuedConnection, Q_ARG(int, number)
        )

    @Slot(int)
    def _hand(self, number: int) -> None:
        """In the thread of the reader, after `load`: the renderer goes to the window thread."""
        renderer = self._renderers.pop(number)
        app = QCoreApplication.instance()
        if app is not None:
            renderer.moveToThread(app.thread())
        self.ready.emit(number, renderer)


def _bytes(svg: str) -> QByteArray:
    return QByteArray(svg.encode("utf-8"))


_reading: list[tuple[QThread, _SvgReader]] = []  # the one thread and reader, made when needed
_numbers = itertools.count(1)


def svg_reader() -> tuple[QThread, _SvgReader]:
    """The thread that reads large SVGs and its reader, started at the first use and stopped
    when the program ends."""
    if not _reading:
        thread = QThread()
        thread.setObjectName("hds-svg-reader")
        reader = _SvgReader()
        reader.moveToThread(thread)
        thread.start()
        _reading.append((thread, reader))
        atexit.register(_stop_reading)
    return _reading[0]


def _stop_reading() -> None:
    """Stop the thread of the SVG reader (at the end of the program: a running `QThread` that
    Python takes down ends the program with an error)."""
    while _reading:
        thread, _reader = _reading.pop()
        thread.quit()
        thread.wait()


class _Relay(QObject):
    # generation, (svg, its bytes) or "", problem, warnings; the SVG as a Python object: as `str`
    # Qt copied it into its own text and back, about 0.1 s for a picture of 80 MB (LAG-06)
    done = Signal(int, object, str, list)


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
            # not installed, or in a folder whose name Graphviz cannot read (R217)
            self.relay.done.emit(self.generation, "", graphviz_check.problem_text(), [])
            return
        try:
            svg, warnings = render_with_warnings(self.data, self.base)
        except dot_limit.DotStopped as exc:  # not quiet: say it was stopped (R200)
            text = S.PREVIEW_DOT_STOPPED.format(seconds=f"{exc.seconds:g}")
            self.relay.done.emit(self.generation, "", text, [])
            return
        except Exception as exc:  # WireViz raises plain Exception for every input problem
            text = " ".join(str(exc).split()) or type(exc).__name__
            self.relay.done.emit(self.generation, "", S.PREVIEW_FAILED.format(error=text), [])
            return
        # the bytes for Qt are made here too, not in the window thread (80 MB with pictures)
        self.relay.done.emit(self.generation, (svg, QByteArray(svg.encode("utf-8"))), "", warnings)


class SvgView(QGraphicsView):
    """The diagram: fitted to the view at first; Ctrl+wheel, `zoom_in`, `zoom_out` and `fit`
    change the zoom, a drag moves it. `zoom` is the factor of the SVG size."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._scene = QGraphicsScene(self)
        self.setScene(self._scene)
        self._renderer = QSvgRenderer(self)
        self._item: QGraphicsSvgItem | None = None
        self._fitted = True  # follow the size of the view until the person zooms
        self.setRenderHints(
            QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform
        )
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setToolTip(S.PREVIEW_ZOOM_TIP)

    def renderer(self) -> QSvgRenderer:
        return self._renderer

    @property
    def zoom(self) -> float:
        return float(self.transform().m11())

    def load(self, svg: bytes | QByteArray) -> None:
        """Show `svg`; the zoom stays as the person set it, else the diagram is fitted."""
        self._renderer.load(svg if isinstance(svg, QByteArray) else QByteArray(svg))
        self._show_renderer()

    def use(self, renderer: QSvgRenderer) -> None:
        """Show the SVG that `renderer` read already (`svg_reader`, LAG-06), as `load` shows it;
        the renderer of before goes."""
        old = self._renderer
        renderer.setParent(self)
        self._renderer = renderer
        self._show_renderer()
        old.deleteLater()

    def _show_renderer(self) -> None:
        self._renderer.setAspectRatioMode(Qt.AspectRatioMode.KeepAspectRatio)
        if self._item is None:
            self._item = QGraphicsSvgItem()
            self._item.setSharedRenderer(self._renderer)
            self._scene.addItem(self._item)
        else:
            self._item.setSharedRenderer(self._renderer)  # its size follows the new SVG
        self._scene.setSceneRect(self._item.boundingRect())
        if self._fitted:
            self.fit()

    def fit(self) -> None:
        """Show the whole diagram."""
        self._fitted = True
        if self._item is None or self._item.boundingRect().isEmpty():
            return
        self.fitInView(self._item, Qt.AspectRatioMode.KeepAspectRatio)

    def _scale(self, factor: float) -> None:
        low, high = ZOOM_RANGE
        factor = min(max(self.zoom * factor, low), high) / self.zoom
        self._fitted = False
        self.scale(factor, factor)

    def zoom_in(self) -> None:
        self._scale(ZOOM_STEP)

    def zoom_out(self) -> None:
        self._scale(1 / ZOOM_STEP)

    def wheelEvent(self, event: QWheelEvent) -> None:
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self._scale(ZOOM_STEP ** (event.angleDelta().y() / 120))
            event.accept()
            return
        super().wheelEvent(event)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        if self._fitted:
            self.fit()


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
        self.warnings: list[str] = []
        # the number of the large SVG read beside the window now (0: none), its SVG and warnings
        self._reading = 0
        self._read_for: tuple[str, list[str]] = ("", [])
        self._reader_connected = False
        self.message_label = QLabel(EMPTY_TEXT, self)
        self.message_label.setWordWrap(True)
        self.message_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        mark(self.message_label, "muted")
        # the pane takes the focus while there is no diagram (View > Preview): a screen reader
        # says its name and the message (HF7-25)
        self.setAccessibleName(S.PREVIEW_PANE)
        self.setAccessibleDescription(EMPTY_TEXT)
        # a Tab stop while it shows a message instead of the picture: Ctrl+5 gives it the focus
        # then, and UI Automation reported a pane without a focus policy as not focusable, so
        # NVDA said nothing (A11YWIN-04); with the picture, the picture takes the focus
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        # "out of date" over the old diagram while a new one is drawn
        self.state_label = QLabel(S.PREVIEW_STALE, self)
        self.state_label.setObjectName("preview_state")
        self.state_label.setWordWrap(True)
        mark(self.state_label, "muted")
        self.state_label.hide()
        self.svg_widget = SvgView(self)
        self.svg_widget.setObjectName("preview_view")
        self.svg_widget.setAccessibleName(S.PREVIEW_VIEW)
        self.svg_widget.hide()
        self.zoom_row = QWidget(self)
        row = QHBoxLayout(self.zoom_row)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(current_theme().space(4))
        # flat buttons with the icons of the Zoom entries of the View menu (POL-07); the tooltip
        # has the name and the key, the same keys as on the canvas
        self.zoom_buttons: dict[str, QToolButton] = {}
        for key, slot in (
            ("zoom_out", self.svg_widget.zoom_out),
            ("zoom_in", self.svg_widget.zoom_in),
            ("fit", self.svg_widget.fit),
        ):
            text, _tip = S.ACTIONS[key]
            button = QToolButton()
            button.setObjectName(f"preview_{key}")
            button.setIcon(icon(ZOOM_ICONS[key]))
            button.setText(text)
            button.setAccessibleName(text)
            keys = QKeySequence(ZOOM_KEYS[key]).toString(QKeySequence.SequenceFormat.NativeText)
            button.setToolTip(f"{text} ({keys})")
            mark(button, "ghost")
            button.clicked.connect(lambda _c=False, f=slot: f())
            row.addWidget(button)
            self.zoom_buttons[key] = button
        row.addStretch(1)
        self.zoom_row.hide()
        self.warnings_label = QLabel(self)
        self.warnings_label.setObjectName("preview_warnings")
        self.warnings_label.setWordWrap(True)
        self.warnings_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.warnings_label.hide()
        layout = QVBoxLayout(self)
        gap = current_theme().space(16)
        layout.setContentsMargins(gap, gap, gap, gap)
        layout.addWidget(self.message_label)
        layout.addWidget(self.state_label)
        layout.addWidget(self.zoom_row)
        layout.addWidget(self.svg_widget, 1)
        layout.addWidget(self.warnings_label)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(DELAY_MS)
        self._timer.timeout.connect(self._auto)
        store.changed.connect(self._schedule)

    # ---- public -------------------------------------------------------------------------------
    def refresh(self, *, quiet: bool = False) -> None:
        """Draw the diagram of the document now (in the worker thread). `quiet`: the pane was
        just shown (Ctrl+5 gives it the focus, whose event reads its message): "Drawing the
        diagram…" is not announced too (A11YWIN-07)."""
        self._timer.stop()
        self._dirty = False
        self._generation += 1
        if self.store.is_empty:
            self._show("", EMPTY_TEXT, [])
            return
        if not self.last_svg:  # nothing drawn yet: say that it is drawn (not "add a connector")
            self._say(S.PREVIEW_DRAWING, quiet=quiet)
        if self._busy:
            self._again = True  # the running job is stale; start again when it ends
            return
        self._start()

    @property
    def busy(self) -> bool:
        """True while WireViz draws the diagram or a large SVG of it is read (LAG-06)."""
        return self._busy or bool(self._reading)

    @property
    def stale(self) -> bool:
        """True while the diagram shown is older than the document."""
        return self.state_label.isVisibleTo(self)

    # ---- inside -------------------------------------------------------------------------------
    def _schedule(self) -> None:
        self._dirty = True
        if self.last_svg and not self.store.is_empty:
            self.state_label.show()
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
        doc = self.store.doc
        job = _Job(
            self._relay,
            self._generation,
            doc.wireviz_data(),  # never changed in place; `render_svg` copies it
            doc.base,
        )
        self._pool.start(job)

    def _say(self, text: str, *, quiet: bool = False) -> None:
        """The message of the pane, also as its accessible description; on Windows also
        announced while the pane or its picture has the focus (A11YWIN-04)."""
        self.message_label.setText(text)
        say_description(self, text, quiet=quiet)

    def _done(
        self,
        generation: int,
        drawn: tuple[str, QByteArray] | str,
        problem: str,
        warnings: list[str],
    ) -> None:
        self._busy = False
        if self._again or generation != self._generation:
            if not self.store.is_empty:  # a newer document waits: draw that one
                self._start()
            return
        svg, data = drawn if isinstance(drawn, tuple) else ("", None)
        self._show(svg, problem, warnings, data)

    def _show(
        self, svg: str, problem: str, warnings: list[str], data: QByteArray | None = None
    ) -> None:
        """Show `svg` (its bytes `data` when the worker made them) or the message `problem`."""
        if len(svg) > SVG_IN_WINDOW:  # read beside the window; the old picture stays (LAG-06)
            thread, reader = svg_reader()
            if not self._reader_connected:
                reader.ready.connect(self._svg_read, Qt.ConnectionType.QueuedConnection)
                self._reader_connected = True
            self._reading = next(_numbers)
            self._read_for = (svg, list(warnings))
            reader.read(self._reading, data if data is not None else _bytes(svg), thread)
            return
        self._reading = 0  # a reading that is still on its way is dropped
        self._present(svg, problem, warnings, data=data)

    def _svg_read(self, number: int, renderer: QSvgRenderer) -> None:
        """The reader read the SVG of reading `number`: show it, unless a newer result came."""
        if number != self._reading:
            renderer.deleteLater()
            return
        self._reading = 0
        svg, warnings = self._read_for
        self._read_for = ("", [])
        self._present(svg, "", warnings, renderer)

    def _present(
        self,
        svg: str,
        problem: str,
        warnings: list[str],
        renderer: QSvgRenderer | None = None,
        data: QByteArray | None = None,
    ) -> None:
        """Show `svg` (read already by `renderer`, else read here) or the message `problem`."""
        self.last_svg = svg
        self.warnings = list(warnings)
        self.state_label.setVisible(self._dirty and bool(svg))
        if svg:
            if renderer is not None:
                self.svg_widget.use(renderer)
            else:
                self.svg_widget.load(data if data is not None else _bytes(svg))
            self.svg_widget.show()
            if self.window().focusWidget() is self:  # View > Preview came before the drawing:
                self.svg_widget.setFocus(Qt.FocusReason.OtherFocusReason)  # the keys go to it (R35)
            self.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # the picture is the Tab stop now
            self.zoom_row.show()
            self.message_label.hide()
        else:
            self.svg_widget.hide()
            self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)  # the message is (A11YWIN-04)
            self.zoom_row.hide()
            self._say(problem)
            self.message_label.show()
        self.warnings_label.setText(
            S.PREVIEW_WARNINGS.format(text=" ".join(self.warnings)) if self.warnings else ""
        )
        self.warnings_label.setVisible(bool(self.warnings))
        self.rendered.emit()
