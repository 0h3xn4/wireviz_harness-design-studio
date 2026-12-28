"""Throwaway: longest stalls of the window thread in a real Qt loop after opening.

python stall.py MODE PATH [SECONDS] [--tabs]   MODE = project | file
Heartbeat 5 ms; prints open time, stalls > 50 ms (start s after open, length ms), head text times.
"""
import os, sys, time
from pathlib import Path
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QElapsedTimer, QTimer
from hds.gui import app as gapp
from hds.gui import window_base
window_base.LOCK_FILES = False
mode, path = sys.argv[1], Path(sys.argv[2]).resolve()
secs = float(sys.argv[3]) if len(sys.argv) > 3 and not sys.argv[3].startswith("-") else 15
qapp = gapp.application(); win = gapp.create_window(); win.resize(1600, 1000); win.show(); qapp.processEvents()
clock = QElapsedTimer(); clock.start(); last = [0]; stalls = []; t0 = [0.0]
def beat():
    now = clock.elapsed()
    if now - last[0] > 50:
        stalls.append((round(time.perf_counter() - t0[0] - (now - last[0]) / 1000, 2), now - last[0]))
    last[0] = now
hb = QTimer(); hb.timeout.connect(beat)
tabs = []
def switch(i):
    a = time.perf_counter(); win.tabs.setCurrentIndex(i); qapp.processEvents(); tabs.append((i, round((time.perf_counter() - a) * 1000)))
def go():
    t0[0] = time.perf_counter()
    if mode == "project":
        win.open_project(path)
    else:
        win.open_file(path)
    print("open_s", round(time.perf_counter() - t0[0], 3), flush=True)
    last[0] = clock.elapsed(); hb.start(5)
    if "--tabs" in sys.argv:
        for at, i in ((500, 1), (1000, 0), (2000, 1), (2500, 0), (4000, 1), (4500, 0)):
            QTimer.singleShot(at, lambda i=i: switch(i))
    QTimer.singleShot(int(secs * 1000), qapp.quit)
QTimer.singleShot(0, go)
qapp.exec()
print("stalls", stalls)
print("worst", max([s for _, s in stalls], default=0), "tabs", tabs)
