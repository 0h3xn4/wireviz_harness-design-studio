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
stacks = open(out.with_suffix(".stacks.txt"), "w", encoding="utf-8")
dumping = [False]


def beat() -> None:
    now = clock.elapsed()
    if now - last[0] > 50:
        stalls.append((now / 1000, now - last[0]))
    last[0] = now
    if dumping[0]:
        faulthandler.dump_traceback_later(0.08, repeat=False, file=stacks)


hb = QTimer()
hb.timeout.connect(beat)
hb.start(5)
names = [b.name for b in editor.diagram.blocks]
name = names[len(names) // 2]
canvas.select([f"block:{name}"])
run(0.5)
if ready is not None and go is not None:
    ready.write_text("ready")
    while not go.exists():
        run(0.1)
    run(1.0)
field = editor.properties.block_notes
rows = []
if "--profile" in sys.argv:
    import cProfile
    import pstats
    field.setFocus()
    run(0.2)
    QTest.keyClick(field, "z")
    prof = cProfile.Profile()
    prof.enable()
    QTest.keyClick(field, Qt.Key.Key_Return)
    qapp.processEvents()
    prof.disable()
    with open(out.with_suffix(".enter-profile.txt"), "w") as f:
        pstats.Stats(prof, stream=f).sort_stats("cumulative").print_stats(45)
    run(60, until=lambda: not follows())
    run(1.0)
for k in range(8):
    field.setFocus()
    run(0.2)
    QTest.keyClick(field, chr(ord("a") + k))
    run(0.3)
    stalls.clear()
    stacks.write(f"\n===== ENTER {k} at {clock.elapsed() / 1000:.3f}\n")
    stacks.flush()
    dumping[0] = True
    faulthandler.dump_traceback_later(0.08, repeat=False, file=stacks)
    t0 = clock.elapsed() / 1000
    a = time.perf_counter()
    QTest.keyClick(field, Qt.Key.Key_Return)
    qapp.processEvents()
    sync = time.perf_counter() - a
    shown = None
    while time.perf_counter() - a < 60:
        qapp.processEvents()
        if shown is None and not follows():
            shown = time.perf_counter() - a
            break
        time.sleep(0.001)
    run(1.5)
    dumping[0] = False
    faulthandler.cancel_dump_traceback_later()
    rows.append({"enter_sync_ms": round(sync * 1000, 1),
                 "shown_after_ms": round(shown * 1000) if shown is not None else None,
                 "stalls": [(round((s - t0) * 1000), d) for s, d in stalls]})
    print(json.dumps(rows[-1]), flush=True)
stacks.close()
res = {"open_s": round(opened, 2), "blocks": len(editor.diagram.blocks),
       "links": len(editor.diagram.interfaces), "enters": rows}
out.write_text(json.dumps(res, indent=1))
win.store.undo_stack.setClean()
win.close()
