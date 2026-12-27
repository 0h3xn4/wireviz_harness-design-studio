"""Throwaway (R223): find the pause after Enter on a big System tab.

Usage: python pause.py PROJECT OUT.json [READY_FILE GO_FILE]

Opens the project, waits until it is quiet, (optionally) writes READY_FILE and waits for GO_FILE
(so py-spy can attach for the Enters only), then presses Enter in the Notes of a block 8 times
(a new value each time). For each Enter it records the time of the key, when the drawing from
the worker is shown, and every main-thread stall over 50 ms with its start relative to the key.
faulthandler dumps the Python stack of every thread when the window thread does not run its
5 ms heartbeat for 80 ms (the watchdog runs without the GIL), into OUT.stacks.txt.
"""

from __future__ import annotations

import faulthandler
import json
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QElapsedTimer, Qt, QTimer  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from hds.gui import app as gapp  # noqa: E402
from hds.gui import window_base  # noqa: E402

folder, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2])
ready = Path(sys.argv[3]) if len(sys.argv) > 4 else None
go = Path(sys.argv[4]) if len(sys.argv) > 4 else None
window_base.LOCK_FILES = False
qapp = gapp.application()
win = gapp.create_window()
win.resize(1600, 1000)
win.show()
qapp.processEvents()
t = time.perf_counter()
win.open_project(folder)
qapp.processEvents()
opened = time.perf_counter() - t
editor = win.system.editor
canvas = editor.canvas


def follows() -> bool:
    f = getattr(canvas, "drawing_follows", None)
    return bool(f and f())


def run(seconds: float, until=None) -> None:
    end = time.perf_counter() + seconds
    while time.perf_counter() < end:
        qapp.processEvents()
        if until is not None and until():
            return
        time.sleep(0.001)


run(120, until=lambda: not follows())
run(12)  # plans, counts
clock = QElapsedTimer()
clock.start()
last = [clock.elapsed()]
stalls: list[tuple[float, int]] = []
all_stalls: list[tuple[float, int]] = []  # (wall-clock start, ms)
stacks = open(out.with_suffix(".stacks.txt"), "w", encoding="utf-8")
dumping = [False]


def beat() -> None:
    now = clock.elapsed()
    if now - last[0] > 50:
        if dumping[0] and now - last[0] > 80:
            stacks.write(f"----- the stall above: {now - last[0]} ms, ended at {now / 1000:.3f}\n")
            stacks.flush()
        stalls.append((now / 1000, now - last[0]))
        all_stalls.append((round(time.time() - (now - last[0]) / 1000, 3), now - last[0]))
    last[0] = now
    if dumping[0]:
        faulthandler.dump_traceback_later(0.08, repeat=True, file=stacks)


import gc
import threading

gc_log: list = []
_gc_t = {}


def _gc_cb(phase, info):
    if phase == "start":
        _gc_t["t"] = time.perf_counter()
    else:
        d = (time.perf_counter() - _gc_t.get("t", time.perf_counter())) * 1000
        if d > 20 or info.get("generation") == 2:
            gc_log.append({"wall": round(time.time() - d / 1000, 3), "gen": info.get("generation"),
                           "ms": round(d, 1), "collected": info.get("collected"),
                           "thread": threading.current_thread().name})


gc.callbacks.append(_gc_cb)
if "--freeze" in sys.argv:  # prototype of the proposed fix: keep what the open made out of the scans
    gc.collect()
    gc.freeze()
hb = QTimer()
hb.timeout.connect(beat)
hb.start(5)
names = [b.name for b in editor.diagram.blocks]
name = names[len(names) // 2]
canvas.select([f"block:{name}"])
run(0.5)
def fill_state():
    f = getattr(editor, "_fill", None)
    views = editor.views or []
    r = getattr(editor, "_reading", None) or getattr(editor, "_plans", None)
    return None if f is None else (f.counted(views), len(views), f._job is not None, bool(r is not None and (getattr(r, "_job", None) is not None or getattr(r, "_todo", None))))


enter_walls: list[float] = []


def enters(label, count):
    rows = []
    field = editor.properties.block_notes
    for k in range(count):
        field.setFocus()
        run(0.2)
        QTest.keyClick(field, chr(ord("a") + k))
        run(0.3)
        stalls.clear()
        stacks.write(f"\n===== {label} ENTER {k} at {clock.elapsed() / 1000:.3f}\n")
        stacks.flush()
        dumping[0] = True
        faulthandler.dump_traceback_later(0.08, repeat=True, file=stacks)
        t0 = clock.elapsed() / 1000
        prof = None
        if "--profile" in sys.argv and label == "after count" and k == 1:
            import cProfile
            prof = cProfile.Profile()
            prof.enable()
        a = time.perf_counter()
        QTest.keyClick(field, Qt.Key.Key_Return)
        qapp.processEvents()
        sync = time.perf_counter() - a
        if prof is not None:
            import pstats
            prof.disable()
            with open(out.with_suffix(".enter-profile.txt"), "w") as f:
                st = pstats.Stats(prof, stream=f)
                st.sort_stats("cumulative").print_stats(70)
                st.sort_stats("tottime").print_stats(30)
        shown = None
        while time.perf_counter() - a < 60:
            qapp.processEvents()
            if not follows():
                shown = time.perf_counter() - a
                break
            time.sleep(0.001)
        run(1.5)
        dumping[0] = False
        faulthandler.cancel_dump_traceback_later()
        rows.append({"phase": label, "fill": fill_state(), "enter_sync_ms": round(sync * 1000, 1),
                     "shown_after_ms": round(shown * 1000) if shown is not None else None,
                     "stalls": [(round((s - t0) * 1000), d) for s, d in stalls]})
        print(json.dumps(rows[-1]), flush=True)
    return rows


t_wall0 = time.time()
if ready is not None and go is not None:
    ready.write_text(str(os.getpid()))
    while not go.exists():
        run(0.1)
    run(1.0)
mark = time.time()
rows = enters("while counting", 0 if "--profile" in sys.argv else 6)
t_wait = time.perf_counter()
while True:
    st = fill_state()
    if st is None or (st[0] == st[1] and not st[2]) or time.perf_counter() - t_wait > 600:
        break
    run(0.5)
count_done_s = round(time.perf_counter() - t, 1)
run(2.0)
rows += enters("after count", 3 if "--profile" in sys.argv else 8)
stacks.close()
res = {"gc": gc_log, "gc_counts": gc.get_count(), "gc_threshold": gc.get_threshold(), "objects": len(gc.get_objects()), "enter_walls": enter_walls, "all_stalls_wall": all_stalls, "go_wall": mark, "open_s": round(opened, 2), "count_done_s": count_done_s, "blocks": len(editor.diagram.blocks),
       "links": len(editor.diagram.interfaces), "enters": rows}
out.write_text(json.dumps(res, indent=1))
win.store.undo_stack.setClean()
win.close()
