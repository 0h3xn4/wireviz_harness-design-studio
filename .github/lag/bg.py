"""Throwaway: after opening a project, how long the main thread keeps stalling (worker threads
holding the GIL) and how slow a mouse move on the block diagram is meanwhile.

Usage: python bg.py PROJECT OUT.json [SECONDS]
"""

from __future__ import annotations

import json
import os
import sys
import threading
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QElapsedTimer, QEvent, QPoint, QPointF, Qt, QTimer  # noqa: E402
from PySide6.QtGui import QMouseEvent  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from hds.gui import app as gapp  # noqa: E402
from hds.gui import window_base  # noqa: E402

folder, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2])
seconds = float(sys.argv[3]) if len(sys.argv) > 3 else 40.0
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
canvas = win.system.editor.canvas
names = [b.name for b in win.system.editor.diagram.blocks]
name = names[len(names) // 2]
box = canvas.box_of(f"block:{name}")
vp = canvas.viewport()
start = canvas.mapFromScene(QPointF(box.x + box.width / 2, box.y + box.height / 2))


def mouse(kind, pos, button, buttons) -> None:
    ev = QMouseEvent(kind, QPointF(pos), QPointF(vp.mapToGlobal(pos)), button, buttons,
                     Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(vp, ev)


canvas.select([f"block:{name}"])
mouse(QEvent.Type.MouseButtonPress, start, Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton)
qapp.processEvents()
clock = QElapsedTimer()
clock.start()
last = [0]
stalls: list[tuple[float, int]] = []
moves: list[tuple[float, float]] = []


def beat() -> None:
    now = clock.elapsed()
    if now - last[0] > 50:
        stalls.append((round(now / 1000, 2), now - last[0]))
    last[0] = now


hb = QTimer()
hb.timeout.connect(beat)
hb.start(5)
threads_seen: set[str] = set()
t0 = time.perf_counter()
i = 0
while time.perf_counter() - t0 < seconds:
    i += 1
    p = start + QPoint(3 * (i % 40) + 10, 2 * (i % 40) + 10)
    a = time.perf_counter()
    mouse(QEvent.Type.MouseMove, p, Qt.MouseButton.NoButton, Qt.MouseButton.LeftButton)
    qapp.processEvents()
    moves.append((round(a - t0, 2), round((time.perf_counter() - a) * 1000, 1)))
    threads_seen |= {th.name for th in threading.enumerate()}
    time.sleep(0.016)  # a mouse sends about 60 moves a second
mouse(QEvent.Type.MouseButtonRelease, start, Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton)
win.store.undo_stack.setClean()
slow = [m for m in moves if m[1] > 33]
res = {"open_s": round(opened, 2), "stalls": stalls,
       "moves_over_33ms": len(slow), "moves": len(moves),
       "last_slow_move_at_s": slow[-1][0] if slow else None,
       "move_ms_first_5s": sorted(m[1] for m in moves if m[0] < 5)[len([m for m in moves if m[0] < 5]) // 2] if moves else None,
       "move_ms_after_last_stall": sorted(m[1] for m in moves if not stalls or m[0] > stalls[-1][0] + 0.5)[:1],
       "threads": sorted(threads_seen)}
out.write_text(json.dumps(res, indent=1))
print(json.dumps({k: v for k, v in res.items() if k != "stalls"}), "stalls:", len(stalls),
      "last stall at", stalls[-1] if stalls else None)
win.close()
