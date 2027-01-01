"""Throwaway (thread "Find what slows HDS down", 2027-01-01): profiles of single Workbench calls
that hold the window (cProfile, main thread only matters: each call is synchronous).

Usage: python guiprof.py PROJECT_FOLDER OUT.json
Calls, after the project is open and idle: Check of the block diagram (twice), Go to (twice),
open the biggest harness, its Check, a save of it.
"""

from __future__ import annotations

import cProfile
import json
import os
import pstats
import sys
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
folder, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2])
from hds.gui import app as gapp  # noqa: E402
from hds.gui import window_base  # noqa: E402

window_base.LOCK_FILES = False
qapp = gapp.application()
win = gapp.create_window()
win.resize(1600, 1000)
win.show()


def loop(s: float) -> None:
    end = time.perf_counter() + s
    while time.perf_counter() < end:
        qapp.processEvents()
        time.sleep(0.001)


OUT: dict = {}


def prof(name: str, fn) -> object:
    p = cProfile.Profile()
    t0 = time.perf_counter()
    p.enable()
    res = fn()
    qapp.processEvents()
    p.disable()
    wall = time.perf_counter() - t0
    st = pstats.Stats(p)
    cum = sorted(((v[3], f"{k[0].split('/src/')[-1].split('site-packages/')[-1]}:{k[1]} {k[2]} x{v[1]}")
                  for k, v in st.stats.items()), reverse=True)  # type: ignore[attr-defined]
    OUT[name] = {"wall_profiled_s": round(wall, 3), "cum_top": [f"{t:.3f}s {n}" for t, n in cum[:35]]}
    print(name, OUT[name]["wall_profiled_s"], flush=True)
    out.write_text(json.dumps(OUT, indent=1))
    return res


win.open_project(folder)
loop(float(os.environ.get("SETTLE", "25")))
for k in (1, 2):
    d = prof(f"check_diagram_{k}", lambda: win.show_check())
    d.close()  # type: ignore[union-attr]
    loop(0.5)
for k in (1, 2):
    d = prof(f"go_to_{k}", lambda: win.show_go_to())
    d.close()  # type: ignore[union-attr]
    loop(0.5)
big = max(folder.glob("*.yml"), key=lambda p: p.stat().st_size)
prof("open_biggest", lambda: win.open_file(big))
loop(3)
win.tabs.setCurrentIndex(1)
loop(1)
d = prof("check_harness", lambda: win.show_check())
d.close()  # type: ignore[union-attr]
cab = next(iter(win.store.doc.data.get("cables", {})), None)
if cab:
    win.store.apply("probe", lambda doc: doc.set_wire(cab, 1, colour="VT"))
prof("save", lambda: win.save())
loop(3)
win.store.undo_stack.setClean()
win.close()
