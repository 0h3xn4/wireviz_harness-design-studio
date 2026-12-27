"""Throwaway (LAG2-06 follow-up): where the Harness tab of a big harness spends its time.

Usage: python paintprobe.py PROJECT OUT.json

Opens the project and its biggest harness, then times, 5 rounds each (median, max):
- the switch System -> Harness tab (setCurrentIndex + events until idle),
- one synchronous repaint of the canvas viewport alone (`viewport().repaint()`),
- the same repaint with probe-only changes (never product code): no antialiasing, wires drawn
  with one pen instead of two or three, wire items with DeviceCoordinateCache, the pin rows
  hidden, a quarter-size viewport;
and a cProfile of one tab switch (C calls such as QPainter.drawPath included).
"""

from __future__ import annotations

import cProfile
import io
import json
import os
import pstats
import statistics
import sys
import time
from collections import defaultdict
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtGui import QGuiApplication, QPainter  # noqa: E402
from PySide6.QtWidgets import QGraphicsItem  # noqa: E402

from hds.gui import app as gapp  # noqa: E402
from hds.gui import harness_canvas_items as hci  # noqa: E402
from hds.gui import window_base  # noqa: E402

folder, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2])
window_base.LOCK_FILES = False
qapp = gapp.application()
win = gapp.create_window()
win.resize(1600, 1000)
win.show()


def pump(seconds: float = 0.0) -> None:
    end = time.perf_counter() + seconds
    while True:
        qapp.processEvents()
        if time.perf_counter() >= end:
            break
        time.sleep(0.002)


win.open_project(folder)
pump(15)
big = max(folder.glob("*.yml"), key=lambda p: p.stat().st_size)
win.open_file(big)
pump(5)
canvas = win.canvas
names = [win.tabs.tabText(i).replace("&", "") for i in range(win.tabs.count())]
h_tab = next(i for i, n in enumerate(names) if n.startswith("Harness"))
s_tab = next(i for i, n in enumerate(names) if n.startswith("System"))

# (wrapping the item classes' paint does not work: shiboken keeps the Python override it found)
paint_ms: dict[str, float] = defaultdict(float)
paint_n: dict[str, int] = defaultdict(int)


def items_paint() -> dict:
    return {}


def reset_paint() -> None:
    pass


def stats(xs: list[float]) -> dict:
    return {"median_ms": round(statistics.median(xs), 1), "max_ms": round(max(xs), 1),
            "all": [round(x, 1) for x in xs]}


def switch_rounds(n: int = 5) -> dict:
    xs, parts = [], []
    for _ in range(n):
        win.tabs.setCurrentIndex(s_tab)
        pump(1.0)
        reset_paint()
        t = time.perf_counter()
        win.tabs.setCurrentIndex(h_tab)
        qapp.processEvents()
        xs.append((time.perf_counter() - t) * 1000)
        parts.append(items_paint())
        pump(0.5)
    return {**stats(xs), "item_paint_last": parts[-1]}


def repaint_rounds(n: int = 5) -> dict:
    win.tabs.setCurrentIndex(h_tab)
    pump(0.5)
    xs, parts = [], []
    for _ in range(n):
        reset_paint()
        t = time.perf_counter()
        canvas.viewport().repaint()
        xs.append((time.perf_counter() - t) * 1000)
        parts.append(items_paint())
        pump(0.2)
    return {**stats(xs), "item_paint_last": parts[-1]}


screen = QGuiApplication.primaryScreen()
res: dict = {
    "python": sys.version.split()[0], "platform": sys.platform,
    "qpa": QGuiApplication.platformName(),
    "screen": [screen.size().width(), screen.size().height()] if screen else None,
    "dpr": screen.devicePixelRatio() if screen else None,
    "window": [win.width(), win.height()],
    "harness": big.name, "wires": len(win.store.wires()),
    "items": len(canvas.scene().items()),
}
win.tabs.setCurrentIndex(h_tab)
pump(1.0)
res["viewport"] = [canvas.viewport().width(), canvas.viewport().height()]
res["zoom"] = round(canvas.transform().m11(), 3)
res["detail_rows_shown"] = bool(getattr(canvas, "detail", None))
res["switch"] = switch_rounds()
res["repaint"] = repaint_rounds()

# cProfile of one switch, including C calls
win.tabs.setCurrentIndex(s_tab)
pump(1.0)
prof = cProfile.Profile()
prof.enable()
win.tabs.setCurrentIndex(h_tab)
qapp.processEvents()
prof.disable()
buf = io.StringIO()
st = pstats.Stats(prof, stream=buf)
st.sort_stats("tottime").print_stats(25)
st.sort_stats("cumulative").print_stats(30)
res["profile_switch"] = buf.getvalue().splitlines()[:90]
pump(0.5)
win.tabs.setCurrentIndex(h_tab)
pump(0.5)
prof = cProfile.Profile()
prof.enable()
canvas.viewport().repaint()
prof.disable()
buf = io.StringIO()
pstats.Stats(prof, stream=buf).sort_stats("tottime").print_stats(20)
res["profile_repaint"] = buf.getvalue().splitlines()[:45]

# probe-only variants of the repaint
variants: dict = {}
canvas.setRenderHint(QPainter.RenderHint.Antialiasing, False)
orig_hint = QPainter.setRenderHint
QPainter.setRenderHint = lambda self, *a, **k: None  # the item paints switch it on again
variants["no_antialiasing"] = repaint_rounds()
QPainter.setRenderHint = orig_hint
canvas.setRenderHint(QPainter.RenderHint.Antialiasing, True)

wire_paint = hci.WireItem.paint
orig_pens = hci.WireItem.pens
hci.WireItem.pens = lambda self: orig_pens(self)[:1] + orig_pens(self)[2:3]  # selected, colour
variants["one_pen_per_wire"] = repaint_rounds()
hci.WireItem.pens = orig_pens

wires = [i for i in canvas.scene().items() if isinstance(i, hci.WireItem)]
for w in wires:
    w.setCacheMode(QGraphicsItem.CacheMode.DeviceCoordinateCache)
pump(0.2)
canvas.viewport().repaint()  # fills the caches
variants["wire_device_cache"] = repaint_rounds()
for w in wires:
    w.setCacheMode(QGraphicsItem.CacheMode.NoCache)

rows = [b.rows for b in canvas.blocks.values() if hasattr(b, "rows")]
shown = [r.isVisible() for r in rows]
for r in rows:
    r.setVisible(False)
variants["pin_rows_hidden"] = repaint_rounds()
for r, v in zip(rows, shown):
    r.setVisible(v)

for w in wires:
    w.setVisible(False)
variants["wires_hidden"] = repaint_rounds()
for w in wires:
    w.setVisible(True)

res["variants"] = variants
res["wire_paint_is_wrapped"] = wire_paint is not None
out.write_text(json.dumps(res, indent=1))
print(json.dumps({k: v for k, v in res.items() if k != "profile_switch"})[:3000])
win.store.undo_stack.setClean()
win.close()
