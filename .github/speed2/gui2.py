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
CYCLES = int(ARGS[ARGS.index("--cycles") + 1]) if "--cycles" in ARGS else 30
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


# ---- open the project ---------------------------------------------------------------------------
def open_project() -> dict:
    r = step(lambda: win.open_project(folder),
             until=lambda: (time.sleep(0) or True) and not follows() and not head_busy()
             and _idle_for(1.0))
    r["rss_mb"] = rss_mb()
    return r


_idle_since = [None]


def _idle_for(s: float) -> bool:
    now = time.perf_counter()
    if _idle_since[0] is None:
        _idle_since[0] = now
    return now - _idle_since[0] >= s


safe("open_project", open_project)
ed = editor()
canvas = ed.canvas
OUT["blocks"], OUT["links"] = len(ed.diagram.blocks), len(ed.diagram.interfaces)


def pick(k: int = 0) -> str:
    names = [b.name for b in ed.diagram.blocks]
    return names[(len(names) // 2 + 7 * k) % len(names)]


def _busy(o) -> bool:
    b = getattr(o, "busy", False)
    return bool(b() if callable(b) else b)


# ---- Propose harnesses --------------------------------------------------------------------------
def propose() -> dict:
    facts = ed.proposal_facts()
    holder: dict = {}

    def show() -> None:
        holder["p"] = ed.show_proposal(facts)

    r = step(show, until=lambda: "p" in holder and not _busy(holder["p"].jobs))
    p = holder["p"]
    r["rows"] = len(p.rows()) if hasattr(p, "rows") else None
    t0 = time.perf_counter()
    ed.close_proposal()
    r["close_ms"] = round((time.perf_counter() - t0) * 1000, 1)
    loop(0.3)
    return r


safe("propose_panel", propose)


# ---- Check of the block diagram, Go to, Find ----------------------------------------------------
def check_diagram() -> dict:
    holder: dict = {}
    r = step(lambda: holder.setdefault("d", win.show_check()), until=lambda: True)
    d = holder["d"]
    r["kind"] = type(d).__name__
    loop(0.5)
    d.close()
    return r


safe("check_diagram", check_diagram)


def go_to() -> dict:
    holder: dict = {}
    r = step(lambda: holder.setdefault("d", win.show_go_to()), until=lambda: True)
    d = holder["d"]
    d.close()
    return r


safe("go_to", go_to)


def find() -> dict:
    t0 = time.perf_counter()
    found = win.find_in_diagram(pick(3)[:2])
    return {"call_ms": round((time.perf_counter() - t0) * 1000, 1), "found": len(found)}


safe("find_in_diagram", find)


# ---- undo / redo of block moves -----------------------------------------------------------------
def undo_redo() -> dict:
    moves = []
    for k in range(5):
        name = pick(k)
        t0 = time.perf_counter()
        canvas.select([f"block:{name}"])
        ed.nudge([name], 25.0, 15.0)
        moves.append(time.perf_counter() - t0)
        loop(120.0, until=lambda: not follows())
        loop(1.0)  # past NUDGE_PAUSE: each nudge its own undo step
    undos, redos = [], []
    for _ in range(5):
        r = step(lambda: ed.undo_stack.undo() if hasattr(ed, "undo_stack") else win.undo(),
                 until=lambda: not follows())
        undos.append(r)
    for _ in range(5):
        r = step(lambda: ed.undo_stack.redo() if hasattr(ed, "undo_stack") else win.redo(),
                 until=lambda: not follows())
        redos.append(r)
    return {"move_call_ms": [round(m * 1000, 1) for m in moves],
            "undo": [(u["call_ms"], u["total_s"], u["longest_ms"]) for u in undos],
            "redo": [(u["call_ms"], u["total_s"], u["longest_ms"]) for u in redos]}


safe("undo_redo_moves", undo_redo)

# ---- a harness ----------------------------------------------------------------------------------
ymls = sorted(folder.glob("*.yml"))
big = max(ymls, key=lambda p: p.stat().st_size)


def open_big() -> dict:
    r = step(lambda: win.open_file(big), until=lambda: drawn() and _idle_for(0.5))
    _idle_since[0] = None
    r["file"], r["kb"] = big.name, round(big.stat().st_size / 1024, 1)
    r["rss_mb"] = rss_mb()
    return r


_idle_since[0] = None
safe("open_biggest_harness", open_big)


def check_harness() -> dict:
    holder: dict = {}
    r = step(lambda: holder.setdefault("d", win.show_check()),
             until=lambda: bool(getattr(holder.get("d"), "checked", True)))
    d = holder["d"]
    r["kind"] = type(d).__name__
    d.close()
    return r


safe("check_harness", check_harness)


def export_harness() -> dict:
    d = win.show_export()
    loop(0.3)
    holder: dict = {}
    r = step(lambda: holder.setdefault("x", d.export()), until=lambda: not _busy(d))
    d.close()
    return r


safe("export_dialog_harness", export_harness)


def harness_tabs() -> dict:
    res: dict = {}
    for _ in range(2):
        for i in range(win.tabs.count()):
            label = win.tabs.tabText(i).replace("&", "")
            r = step(lambda i=i: win.tabs.setCurrentIndex(i),
                     until=lambda: not _busy(win.preview))
            res.setdefault(label, []).append((r["call_ms"], r["total_s"], r["longest_ms"]))
    win.tabs.setCurrentIndex(0)
    loop(0.3)
    return res


safe("tabs_with_biggest_harness", harness_tabs)


def report() -> dict:
    d = win.show_project_report()
    loop(0.3)
    rss0 = rss_mb()
    target = Path(os.environ.get("TMP", "/tmp")) / f"probe-report-{folder.name}.ods"
    if target.exists():
        target.unlink()
    r = step(lambda: d.write(target), until=lambda: not _busy(d), seconds=900)
    r["rss_before_mb"] = rss0
    r["written"] = target.exists()
    r["rss_after_mb"] = rss_mb()
    gc.collect()
    r["rss_after_gc_mb"] = rss_mb()
    d.close()
    return r


if "--skip-report" not in ARGS:
    safe("project_report", report)


# ---- long session -------------------------------------------------------------------------------
def mouse(widget, kind, pos: QPoint, buttons) -> None:
    ev = QMouseEvent(kind, QPointF(pos), QPointF(widget.mapToGlobal(pos)),
                     Qt.MouseButton.LeftButton if kind != QEvent.Type.MouseMove
                     else Qt.MouseButton.NoButton, buttons, Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(widget, ev)


def session() -> dict:
    five = sorted(ymls, key=lambda p: p.stat().st_size)[-5:]
    rows = []
    gc.collect()
    base_rss, base_obj = rss_mb(), len(gc.get_objects())
    for c in range(CYCLES):
        t0 = time.perf_counter()
        _stalls_all: list[float] = []
        win.tabs.setCurrentIndex(0)
        loop(0.05)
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
            mouse(vp, QEvent.Type.MouseMove, start + QPoint(sign * 3 * i, 2 * i),
                  Qt.MouseButton.LeftButton)
            qapp.processEvents()
        mouse(vp, QEvent.Type.MouseButtonRelease, start + QPoint(sign * 30, 20),
              Qt.MouseButton.NoButton)
        r_move = loop(120.0, until=lambda: not follows())
        field = ed.properties.block_notes
        field.setFocus()
        QTest.keyClicks(field, f"n{c}")
        QTest.keyClick(field, Qt.Key.Key_Return)
        r_note = loop(60.0, until=lambda: not follows())
        h = five[c % len(five)]
        win.open_file(h)
        r_open = loop(60.0, until=lambda: drawn() and not _busy(win.preview))
        cab = next(iter(win.store.doc.data.get("cables", {})), None)
        if cab is not None:
            win.store.apply("probe", lambda d, cab=cab, c=c:
                            d.set_wire(cab, 1, colour="VT" if c % 2 else "RD"))
        t_save = time.perf_counter()
        win.save()
        save_s = time.perf_counter() - t_save
        r_save = loop(30.0, until=lambda: drawn() and not head_busy())
        for i in range(win.tabs.count()):
            win.tabs.setCurrentIndex(i)
            loop(0.05)
        loop(5.0, until=lambda: not _busy(win.preview))
        win.tabs.setCurrentIndex(0)
        loop(0.05)
        cyc = time.perf_counter() - t0
        row = {"cycle": c, "s": round(cyc, 2), "move_lines_s": r_move["done_s"],
               "note_s": r_note["done_s"], "open_s": r_open["done_s"],
               "save_s": round(save_s, 3), "after_save_s": r_save["done_s"],
               "longest_ms": max(r_move["longest_ms"], r_note["longest_ms"],
                                 r_open["longest_ms"], r_save["longest_ms"]),
               "rss_mb": rss_mb()}
        if c % 5 == 4 or c == CYCLES - 1:
            gc.collect()
            row["objects"] = len(gc.get_objects())
            row["rss_after_gc_mb"] = rss_mb()
        rows.append(row)
        print("cycle", json.dumps(row), flush=True)
    secs = [r["s"] for r in rows]
    half = len(secs) // 2
    return {"base_rss_mb": base_rss, "base_objects": base_obj, "rows": rows,
            "first_half_median_s": statistics.median(secs[:half]) if half else None,
            "second_half_median_s": statistics.median(secs[half:]) if half else None,
            "rss_growth_mb": round(rows[-1]["rss_mb"] - base_rss, 1),
            "object_growth": rows[-1].get("objects", 0) - base_obj}


if "--skip-session" not in ARGS:
    safe("long_session", session)


def close_all() -> dict:
    win.store.undo_stack.setClean()
    before = rss_mb()
    t0 = time.perf_counter()
    win.system.close_project()
    win.new_file()
    loop(1.0)
    gc.collect()
    loop(0.5)
    return {"before_mb": before, "after_close_gc_mb": rss_mb(),
            "call_ms": round((time.perf_counter() - t0) * 1000, 1),
            "objects": len(gc.get_objects())}


safe("close", close_all)
OUT["peak_note"] = "rss_mb is VmRSS on Linux, private bytes on Windows"
out_path.write_text(json.dumps(OUT, indent=1))
win.store.undo_stack.setClean()
win.close()
print("written", out_path)
