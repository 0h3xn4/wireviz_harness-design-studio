"""Throwaway (thread "Find what slows HDS down", 2027-01-01): the Workbench steps that lag.py does
not time, and a long session with memory.

Usage: python gui2.py PROJECT_FOLDER OUT.json [--cycles N] [--skip-session]

Steps (each: the call, then the loop until its worker is done; the heartbeat records every stall
of the window over 50 ms meanwhile):
- open the project, wait until the head is idle;
- Propose harnesses panel (System tab): shown, first proposal in;
- Check (Ctrl+R) of the block diagram; Go to (Ctrl+P) with its index; Find in the diagram;
- undo and redo of 5 block moves;
- open the biggest harness: Check of the harness, Export (folder, worker), the Overview, Wires,
  Pin matrix tabs;
- File > Project report (worker, a .ods);
- a long session of N cycles: move a block and wait for the lines, a Notes text + Enter, open
  one of 5 harnesses, change a wire colour, save, all tabs once; per cycle its time, the
  process memory and the number of Python objects;
- the memory after the project is closed (an empty window) and gc.
"""

from __future__ import annotations

import gc
import json
import os
import statistics
import sys
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ARGS = sys.argv[1:]
folder = Path(ARGS[0]).resolve()
out_path = Path(ARGS[1])
OUT: dict = {"python": sys.version.split()[0], "platform": sys.platform, "project": folder.name}


def rss_mb() -> float:
    if sys.platform == "win32":
        import ctypes
        import ctypes.wintypes as wt

        class PMC(ctypes.Structure):
            _fields_ = [("cb", wt.DWORD), ("PageFaultCount", wt.DWORD),
                        ("PeakWorkingSetSize", ctypes.c_size_t),
                        ("WorkingSetSize", ctypes.c_size_t),
                        ("a", ctypes.c_size_t), ("b", ctypes.c_size_t), ("c", ctypes.c_size_t),
                        ("d", ctypes.c_size_t), ("PagefileUsage", ctypes.c_size_t),
                        ("PeakPagefileUsage", ctypes.c_size_t)]

        pmc = PMC()
        pmc.cb = ctypes.sizeof(PMC)
        k32 = ctypes.windll.kernel32
        k32.GetCurrentProcess.restype = wt.HANDLE
        f = ctypes.windll.psapi.GetProcessMemoryInfo
        f.argtypes = [wt.HANDLE, ctypes.c_void_p, wt.DWORD]
        f(k32.GetCurrentProcess(), ctypes.byref(pmc), pmc.cb)
        return round(pmc.PagefileUsage / 2**20, 1)  # private bytes
    for line in Path("/proc/self/status").read_text().splitlines():
        if line.startswith("VmRSS:"):
            return round(int(line.split()[1]) / 1024, 1)
    return -1.0


from PySide6.QtCore import QElapsedTimer, QEvent, QPoint, QPointF, Qt, QTimer  # noqa: E402
from PySide6.QtGui import QMouseEvent  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from hds.gui import app as gapp  # noqa: E402
from hds.gui import window_base  # noqa: E402

window_base.LOCK_FILES = False
OUT["rss_before_qt_window_mb"] = rss_mb()
qapp = gapp.application()
win = gapp.create_window()
win.resize(1600, 1000)
win.show()
qapp.processEvents()
OUT["rss_empty_window_mb"] = rss_mb()

clock = QElapsedTimer()
clock.start()
_last = [clock.elapsed()]
_stalls: list[float] = []


def _beat() -> None:
    now = clock.elapsed()
    if now - _last[0] > 50:
        _stalls.append(now - _last[0])
    _last[0] = now


hb = QTimer()
hb.timeout.connect(_beat)
hb.start(5)


def loop(seconds: float, until=None) -> dict:
    """Run the event loop until `until()` (checked every ~1 ms) or `seconds`; the wall time and
    the stalls of the window meanwhile."""
    _stalls.clear()
    _last[0] = clock.elapsed()
    t0 = time.perf_counter()
    done = None
    while time.perf_counter() - t0 < seconds:
        qapp.processEvents()
        if until is not None and until():
            done = time.perf_counter() - t0
            break
        time.sleep(0.0005)
    return {"done_s": None if done is None else round(done, 3),
            "longest_ms": round(max(_stalls, default=0)),
            "blocked_s": round(sum(_stalls) / 1000, 3), "stalls": len(_stalls)}


def step(fn, until=None, seconds: float = 300.0) -> dict:
    """The call itself (ms), then the loop until `until()`."""
    t0 = time.perf_counter()
    res = fn()
    call = time.perf_counter() - t0
    after = loop(seconds, until) if until is not None else loop(0.3)
    total = time.perf_counter() - t0 - (0 if until is not None else 0.3)
    return {"call_ms": round(call * 1000, 1), "total_s": round(total, 3), **after,
            "_res": res}


def safe(name: str, fn) -> object:
    try:
        r = fn()
        res = r.pop("_res", None) if isinstance(r, dict) else None
        OUT[name] = r
    except Exception as exc:  # noqa: BLE001 (a probe: write what failed and go on)
        import traceback

        OUT[name] = {"error": f"{type(exc).__name__}: {exc}",
                     "trace": traceback.format_exc()[-1200:]}
        res = None
    print(name, json.dumps(OUT[name])[:400], flush=True)
    out_path.write_text(json.dumps(OUT, indent=1))
    return res


def editor():
    return win.system.editor


def follows() -> bool:
    ed = editor()
    f = getattr(getattr(ed, "canvas", None), "drawing_follows", None)
    return bool(f and f())


def drawn() -> bool:
    """No drawing follows, or the System tab is not shown (a hidden canvas draws when shown)."""
    return not follows() or win.tabs.currentIndex() != 0


def head_busy() -> bool:
    ed = editor()
    lab = getattr(ed, "counts", None) if ed is not None else None
    h = (lab.toolTip() or lab.text()) if lab is not None else ""
    return any(w in h for w in ("reading the harnesses", "reading the plans", "counting ("))



# ---- Verify 6.45 (audit only): the SPD rows, same code for 6.43.1 and 6.45.0 -----------------
_idle_since = [None]


def _idle_for(s: float) -> bool:
    now = time.perf_counter()
    if _idle_since[0] is None:
        _idle_since[0] = now
    return now - _idle_since[0] >= s


def open_project() -> dict:
    _idle_since[0] = None
    r = step(lambda: win.open_project(folder),
             until=lambda: not follows() and not head_busy() and _idle_for(1.5), seconds=600)
    r["rss_mb"] = rss_mb()
    return r


WANT = set(ARGS[2].split(",")) if len(ARGS) > 2 else {"goto", "check", "drop", "save", "h014", "report", "close"}
safe("open_project", open_project)
if "goto_early" in WANT:  # Ctrl+P about 1.5 s after the status showed (a warm-up worker may run)
    def _early() -> dict:
        holder: dict = {}
        r = step(lambda: holder.setdefault("d", win.show_go_to()), until=lambda: True)
        holder["d"].close()
        return {"call_ms": r["call_ms"], "longest_ms": r["longest_ms"]}
    safe("go_to_early", _early)
loop(3.0)  # let a warm-up worker (6.45) finish, as a person reads the diagram first
ed = editor()
canvas = ed.canvas
OUT["blocks"], OUT["links"] = len(ed.diagram.blocks), len(ed.diagram.interfaces)
import hashlib


def go_to() -> dict:
    res = []
    for _ in range(3):
        holder: dict = {}
        r = step(lambda: holder.setdefault("d", win.show_go_to()), until=lambda: True)
        d = holder["d"]
        rows = getattr(d, "_targets", None) or getattr(d, "targets", None)
        res.append({"call_ms": r["call_ms"], "longest_ms": r["longest_ms"]})
        d.close()
        loop(0.2)
    return {"runs": res}


def check_diagram() -> dict:
    res = []
    for _ in range(3):
        win.tabs.setCurrentIndex(0)
        loop(0.1)
        holder: dict = {}
        r = step(lambda: holder.setdefault("d", win.show_check()), until=lambda: True)
        d = holder["d"]
        res.append({"call_ms": r["call_ms"], "longest_ms": r["longest_ms"]})
        d.close()
        loop(0.2)
    return {"runs": res, "text_sha": hashlib.sha1(ed.check_text().encode()).hexdigest()[:12]}


def mouse(widget, kind, pos, buttons) -> None:
    ev = QMouseEvent(kind, QPointF(pos), QPointF(widget.mapToGlobal(pos)),
                     Qt.MouseButton.LeftButton if kind != QEvent.Type.MouseMove
                     else Qt.MouseButton.NoButton, buttons, Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(widget, ev)


def pick(k: int = 0) -> str:
    names = [b.name for b in ed.diagram.blocks]
    return names[(len(names) // 2 + 7 * k) % len(names)]


def drop() -> dict:
    res = []
    win.tabs.setCurrentIndex(0)
    loop(0.2)
    for c in range(3):
        name = pick(c)
        canvas.select([f"block:{name}"])
        box = canvas.box_of(f"block:{name}")
        canvas.centerOn(box.x + box.width / 2, box.y + box.height / 2)
        qapp.processEvents()
        vp = canvas.viewport()
        start = canvas.mapFromScene(QPointF(box.x + box.width / 2, box.y + box.height / 2))
        mouse(vp, QEvent.Type.MouseButtonPress, start, Qt.MouseButton.LeftButton)
        sign = 1 if c % 2 == 0 else -1
        for i in range(1, 11):
            mouse(vp, QEvent.Type.MouseMove, start + QPoint(sign * 3 * i, 2 * i), Qt.MouseButton.LeftButton)
            qapp.processEvents()
        t0 = time.perf_counter()
        mouse(vp, QEvent.Type.MouseButtonRelease, start + QPoint(sign * 30, 20), Qt.MouseButton.NoButton)
        rel = time.perf_counter() - t0
        r = loop(120.0, until=lambda: not follows())
        res.append({"release_ms": round(rel * 1000, 1), "lines_s": r["done_s"], "longest_ms": r["longest_ms"]})
        loop(1.0)
    return {"runs": res}


ymls = sorted(folder.glob("*.yml"))


def save_cycle() -> dict:
    res = []
    five = sorted(ymls, key=lambda p: p.stat().st_size)[-3:]
    for c, h in enumerate(five):
        win.open_file(h)
        loop(60.0, until=lambda: drawn() and not _busy(win.preview))
        cab = next(iter(win.store.doc.data.get("cables", {})), None)
        if cab is not None:
            win.store.apply("probe", lambda d, cab=cab, c=c: d.set_wire(cab, 1, colour="VT" if c % 2 else "RD"))
        t0 = time.perf_counter()
        win.save()
        save_s = time.perf_counter() - t0
        r = loop(60.0, until=lambda: not head_busy())
        win.tabs.setCurrentIndex(0)
        loop(0.1)
        holder: dict = {}
        rc = step(lambda: holder.setdefault("d", win.show_check()), until=lambda: True)
        holder["d"].close()
        res.append({"file": h.name, "kb": round(h.stat().st_size / 1024), "save_ms": round(save_s * 1000, 1),
                    "head_busy_after_save_s": r["done_s"], "after_save_longest_ms": r["longest_ms"],
                    "check_after_save_ms": rc["call_ms"]})
        loop(0.5)
    return {"runs": res}


def _busy(o) -> bool:
    b = getattr(o, "busy", False)
    return bool(b() if callable(b) else b)


def h014() -> dict:
    big = max(ymls, key=lambda p: p.stat().st_size)
    _idle_since[0] = None
    r = step(lambda: win.open_file(big), until=lambda: drawn() and _idle_for(0.5))
    out = {"open_s": r["total_s"], "file": big.name}
    chk = []
    for _ in range(3):
        holder: dict = {}
        rc = step(lambda: holder.setdefault("d", win.show_check()),
                  until=lambda: bool(getattr(holder.get("d"), "checked", True)))
        chk.append({"call_ms": rc["call_ms"], "longest_ms": rc["longest_ms"]})
        holder["d"].close()
        loop(0.2)
    out["check"] = chk
    d = win.show_export()
    loop(0.3)
    holder = {}
    rx = step(lambda: holder.setdefault("x", d.export()), until=lambda: not _busy(d), seconds=300)
    out["export_dialog"] = {"call_ms": rx["call_ms"], "total_s": rx["total_s"], "longest_ms": rx["longest_ms"]}
    d.close()
    loop(0.3)
    return out


def report() -> dict:
    win.tabs.setCurrentIndex(0)
    d = win.show_project_report()
    loop(0.3)
    rss0 = rss_mb()
    target = Path(os.environ.get("RUNNER_TEMP", "/tmp")) / f"probe-report-{folder.name}-{os.getpid()}.ods"
    r = step(lambda: d.write(target), until=lambda: not _busy(d), seconds=900)
    r.pop("_res", None)
    r["rss_before_mb"] = rss0
    r["rss_after_mb"] = rss_mb()
    gc.collect()
    r["rss_after_gc_mb"] = rss_mb()
    d.close()
    target.unlink(missing_ok=True)
    return r


def close_all() -> dict:
    win.store.undo_stack.setClean()
    before = rss_mb()
    win.system.close_project()
    win.new_file()
    loop(1.0)
    gc.collect()
    loop(0.5)
    return {"before_mb": before, "after_close_gc_mb": rss_mb()}


for key, name, fn in (("goto", "go_to", go_to), ("check", "check_diagram", check_diagram),
                      ("drop", "drop", drop), ("h014", "h014", h014), ("save", "save_cycle", save_cycle),
                      ("report", "project_report", report), ("close", "close", close_all)):
    if key in WANT:
        safe(name, fn)
win.store.undo_stack.setClean()
out_path.write_text(json.dumps(OUT, indent=1))
os._exit(0)
