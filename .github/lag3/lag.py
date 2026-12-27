"""Throwaway lag probe for the HDS Workbench (thread "Find why HDS is slow", 2026-12-26; R229
2026-12-27: the phases after opening a project (status, test plans, to-fill-in count) are timed
from the head line, and --system-only skips the harness steps for the right-angle project).

Usage: python lag.py PROJECT_FOLDER OUT.json [--profile] [--harness NAME.yml]
       python lag.py --start OUT.json        (time to a shown, idle window; run in a new process)

Times the six actions Burki named: start, open a project, drag a block, type, switch tabs,
Preview. Each action is timed as the input event plus Qt processing and painting until the
event queue is empty (what a person waits for). A heartbeat timer records every stall of the
main thread over 50 ms while the program settles after an action (work started by timers or
worker threads). With --profile, each action also runs once under cProfile and its time is
split by where it is spent (hds, wireviz, yaml, Qt calls, Graphviz/subprocess, disk, other).
"""

from __future__ import annotations

import cProfile
import json
import os
import pstats
import statistics
import sys
import time
from pathlib import Path

T_PROCESS = time.perf_counter()
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ARGS = sys.argv[1:]
PROFILE = "--profile" in ARGS
OUT: dict = {"python": sys.version.split()[0], "platform": sys.platform,
             "qpa": os.environ.get("QT_QPA_PLATFORM")}


def category(key: tuple, name: str) -> str:
    f = key[0].replace("\\", "/")
    if "/wireviz/" in f:
        return "wireviz"
    if "/hds/" in f:
        return "hds"
    if "yaml" in f or "yaml" in name:
        return "yaml"
    if "PySide6" in name or "Shiboken" in name or "shiboken" in f or "PySide6" in f:
        return "qt"
    if any(w in name for w in ("waitpid", "_posixsubprocess", "select.poll", "select.select",
                               "WaitForSingleObject", "_winapi", "subprocess", "fork_exec",
                               "CreateProcess")) or "subprocess" in f:
        return "subprocess"
    if any(w in name for w in ("posix.stat", "nt.stat", "io.open", "method 'read' of",
                               "method 'write' of", "posix.listdir", "nt.listdir",
                               "posix.scandir", "nt.scandir", "posix.lstat", "nt.lstat",
                               "posix.replace", "nt.replace", "fsync", "_io.", "os.stat")):
        return "disk"
    if "pickle" in name or "re." in name or "sre" in f:
        return "python-other"
    return "python-other"


def split(prof: cProfile.Profile) -> dict:
    st = pstats.Stats(prof)
    cats: dict[str, float] = {}
    hot: list[tuple[float, str]] = []
    total = 0.0
    for key, (cc, nc, tt, ct, callers) in st.stats.items():  # type: ignore[attr-defined]
        name = pstats.func_std_string(key)
        c = category(key, name)
        cats[c] = cats.get(c, 0.0) + tt
        total += tt
        hot.append((tt, f"{c}: {name} x{nc}"))
    hot.sort(reverse=True)
    cum = sorted(((v[3], pstats.func_std_string(k)) for k, v in st.stats.items()  # type: ignore
                  if "/hds/" in k[0].replace("\\", "/") or "/wireviz/" in k[0].replace("\\", "/")),
                 reverse=True)
    return {"total": round(total, 4),
            "share": {k: round(v / total, 3) for k, v in sorted(cats.items(), key=lambda x: -x[1])}
            if total else {},
            "own_top": [f"{t:.3f}s {n}" for t, n in hot[:25]],
            "cum_top": [f"{t:.3f}s {n}" for t, n in cum[:30]]}


if ARGS and ARGS[0] == "--start":
    out_path = Path(ARGS[1])
    t_imp0 = time.perf_counter()
    from PySide6.QtWidgets import QApplication  # noqa: E402

    t_qt = time.perf_counter()
    from hds.gui import app as gapp  # noqa: E402

    t_hds = time.perf_counter()
    qapp = gapp.application()
    t_app = time.perf_counter()
    win = gapp.create_window()
    t_win = time.perf_counter()
    win.show()
    qapp.processEvents()
    t_shown = time.perf_counter()
    # settle 4 s and record stalls (the Graphviz check runs after the window shows)
    from PySide6.QtCore import QElapsedTimer, QTimer  # noqa: E402

    stalls: list[float] = []
    clock = QElapsedTimer()
    clock.start()
    last = [clock.elapsed()]

    def beat() -> None:
        now = clock.elapsed()
        if now - last[0] > 50:
            stalls.append(now - last[0])
        last[0] = now

    hb = QTimer()
    hb.timeout.connect(beat)
    hb.start(5)
    end = time.perf_counter() + 4
    while time.perf_counter() < end:
        qapp.processEvents()
        time.sleep(0.002)
    OUT["start"] = {"import_qt": t_qt - t_imp0, "import_hds_gui": t_hds - t_qt,
                    "application": t_app - t_hds, "window": t_win - t_app,
                    "show_paint": t_shown - t_win, "to_shown_in_process": t_shown - T_PROCESS,
                    "stalls_after_ms": stalls}
    out_path.write_text(json.dumps(OUT, indent=1))
    print(json.dumps(OUT["start"], indent=1))
    win.close()
    sys.exit(0)

folder = Path(ARGS[0]).resolve()
out_path = Path(ARGS[1])
harness_name = ARGS[ARGS.index("--harness") + 1] if "--harness" in ARGS else None

from PySide6.QtCore import QElapsedTimer, QEvent, QPoint, QPointF, Qt, QTimer  # noqa: E402
from PySide6.QtGui import QMouseEvent  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QLineEdit  # noqa: E402

from hds.gui import app as gapp  # noqa: E402
from hds.gui import window_base  # noqa: E402

window_base.LOCK_FILES = False
qapp = gapp.application()
win = gapp.create_window()
win.resize(1600, 1000)
win.show()
qapp.processEvents()

# ---- heartbeat stall monitor --------------------------------------------------------------------
clock = QElapsedTimer()
clock.start()
_last = [clock.elapsed()]
_stalls: list[float] = []
_stall_at: list[float] = []


def _beat() -> None:
    now = clock.elapsed()
    if now - _last[0] > 50:
        _stalls.append(now - _last[0])
        _stall_at.append(now)
    _last[0] = now


hb = QTimer()
hb.timeout.connect(_beat)
hb.start(5)


def pump() -> None:
    qapp.processEvents()
    qapp.processEvents()


def settle(seconds: float, until=None) -> dict:
    """Run the event loop for `seconds` (or until `until()` is true) and return the stalls."""
    _stalls.clear()
    _stall_at.clear()
    _last[0] = clock.elapsed()
    c0 = clock.elapsed()
    t0 = time.perf_counter()
    end = t0 + seconds
    done_at = None
    while time.perf_counter() < end:
        qapp.processEvents()
        if until is not None and until():
            done_at = time.perf_counter() - t0
            break
        time.sleep(0.001)
    return {"stalls_ms": [round(s) for s in _stalls], "blocked_s": round(sum(_stalls) / 1000, 3),
            "longest_ms": round(max(_stalls, default=0)),
            "last_stall_end_s": round((_stall_at[-1] - c0) / 1000, 2) if _stall_at else None,
            "done_after_s": done_at}


def timed(fn) -> float:
    t = time.perf_counter()
    fn()
    pump()
    return time.perf_counter() - t


def follows() -> bool:
    ed = win.system.editor
    f = getattr(getattr(ed, "canvas", None), "drawing_follows", None)
    return bool(f and f())


def shown_after(seconds: float = 60.0) -> dict:
    """Run the loop until no drawing follows from the worker (6.39), then 1.5 s more; the
    stalls of the whole time."""
    _stalls.clear()
    _last[0] = clock.elapsed()
    t0 = time.perf_counter()
    done = None
    while time.perf_counter() - t0 < seconds:
        qapp.processEvents()
        if done is None and not follows():
            done = time.perf_counter() - t0
            end = time.perf_counter() + 1.5
        if done is not None and time.perf_counter() > end:
            break
        time.sleep(0.001)
    return {"drawing_shown_after_s": round(done, 3) if done is not None else None,
            "stalls_ms": [round(s) for s in _stalls], "longest_ms": round(max(_stalls, default=0)),
            "blocked_s": round(sum(_stalls) / 1000, 3)}


profiles: dict[str, dict] = {}


def profiled(name: str, fn) -> None:
    if not PROFILE:
        return
    p = cProfile.Profile()
    p.enable()
    try:
        fn()
        pump()
    finally:
        p.disable()
    profiles[name] = split(p)


def stats(xs: list[float]) -> dict:
    xs = [round(x * 1000, 1) for x in xs]
    return {"n": len(xs), "median_ms": statistics.median(xs) if xs else None,
            "p90_ms": sorted(xs)[int(0.9 * (len(xs) - 1))] if xs else None,
            "max_ms": max(xs) if xs else None}


def safe(name: str, fn) -> None:
    try:
        OUT[name] = fn()
    except Exception as exc:  # noqa: BLE001 (a probe: write what failed and go on)
        import traceback

        OUT[name] = {"error": f"{type(exc).__name__}: {exc}",
                     "trace": traceback.format_exc()[-1500:]}
    print(name, json.dumps(OUT[name])[:600], flush=True)


def head_text() -> str:
    ed = win.system.editor
    lab = getattr(ed, "counts", None) if ed is not None else None
    if lab is None:
        return ""
    return (lab.toolTip() or lab.text()).split("\n")[0]


def phases(already: float, seconds: float = 150.0) -> dict:
    """After open_project returned: run the loop until the head says no longer that it reads the
    harnesses, reads the plans or counts the values to fill in, and no drawing follows; the time
    (from the start of open_project) when each of these ended, the head texts in order, and the
    stalls of the whole time."""
    _stalls.clear()
    _stall_at.clear()
    _last[0] = clock.elapsed()
    t0 = time.perf_counter() - already
    words = {"status": "reading the harnesses", "plans": "reading the plans",
             "count": "counting (", "drawing": None}
    seen: dict[str, float | None] = {k: None for k in words}
    ended: dict[str, float | None] = {k: None for k in words}
    texts: list[tuple[float, str]] = []
    done = None
    while time.perf_counter() - t0 < seconds:
        qapp.processEvents()
        now = round(time.perf_counter() - t0, 3)
        h = head_text()
        if not texts or texts[-1][1] != h:
            texts.append((now, h[:300]))
        for k, w in words.items():
            on = follows() if w is None else (w in h)
            if on and seen[k] is None:
                seen[k] = now
            if not on and seen[k] is not None and ended[k] is None:
                ended[k] = now
        busy = any(seen[k] is not None and ended[k] is None for k in words)
        if not busy and now > 3.0 and done is None:
            done = now
            end = time.perf_counter() + 1.5
        if busy:
            done = None
        if done is not None and time.perf_counter() > end:
            break
        time.sleep(0.005)
    return {"seen_s": seen, "ended_s": ended, "all_done_s": done,
            "stalls_ms": [round(x) for x in _stalls], "longest_ms": round(max(_stalls, default=0)),
            "blocked_s": round(sum(_stalls) / 1000, 3), "head_texts": texts[:40]}


# ---- 2. open the project ------------------------------------------------------------------------
def open_project() -> dict:
    if "--profile-open" in ARGS:
        p = cProfile.Profile()
        p.enable()
    t = timed(lambda: win.open_project(folder))
    if "--profile-open" in ARGS:
        p.disable()
        profiles["open_project"] = split(p)
    t_open0 = t  # the time open_project took
    tab_now = [round(timed(lambda: win.tabs.setCurrentIndex(1)) * 1000, 1),
               round(timed(lambda: win.tabs.setCurrentIndex(0)) * 1000, 1)]
    after = phases(t_open0)
    after["tabs_right_after_open_ms"] = tab_now

    ed = win.system.editor
    return {"open_s": round(t, 3), "after": after,
            "blocks": len(ed.diagram.blocks) if ed else None,
            "links": len(ed.diagram.interfaces) if ed else None,
            "harnesses": len(getattr(ed, "views", {}) or {}) if ed else None}


safe("open_project", open_project)
editor = win.system.editor
canvas = editor.canvas


def pick_block() -> str:
    names = [b.name for b in editor.diagram.blocks]
    return names[len(names) // 2]


def mouse(widget, kind, pos: QPoint, buttons) -> None:
    ev = QMouseEvent(kind, QPointF(pos), QPointF(widget.mapToGlobal(pos)),
                     Qt.MouseButton.LeftButton if kind != QEvent.Type.MouseMove
                     else Qt.MouseButton.NoButton, buttons, Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(widget, ev)


# ---- 3. drag a block ----------------------------------------------------------------------------
def drag(steps: int = 40) -> dict:
    name = pick_block()
    canvas.select([f"block:{name}"])
    pump()
    box = canvas.box_of(f"block:{name}")
    canvas.centerOn(box.x + box.width / 2, box.y + box.height / 2)
    pump()
    vp = canvas.viewport()
    start = canvas.mapFromScene(QPointF(box.x + box.width / 2, box.y + box.height / 2))
    t_press = timed(lambda: mouse(vp, QEvent.Type.MouseButtonPress, start,
                                  Qt.MouseButton.LeftButton))
    moves = []
    for i in range(1, steps + 1):
        p = start + QPoint(3 * i, 2 * i)
        moves.append(timed(lambda p=p: mouse(vp, QEvent.Type.MouseMove, p,
                                             Qt.MouseButton.LeftButton)))
    end = start + QPoint(3 * steps, 2 * steps)
    t_rel = timed(lambda: mouse(vp, QEvent.Type.MouseButtonRelease, end,
                                Qt.MouseButton.NoButton))
    after = shown_after()
    moved = canvas.box_of(f"block:{name}")
    return {"block": name, "press_ms": round(t_press * 1000, 1), "move": stats(moves),
            "release_ms": round(t_rel * 1000, 1), "after_release": after,
            "moved": (moved.x, moved.y) != (box.x, box.y)}


safe("drag_block", drag)


def drag_profiled() -> None:
    name = pick_block()
    box = canvas.box_of(f"block:{name}")
    vp = canvas.viewport()
    start = canvas.mapFromScene(QPointF(box.x + box.width / 2, box.y + box.height / 2))
    mouse(vp, QEvent.Type.MouseButtonPress, start, Qt.MouseButton.LeftButton)
    pump()
    for i in range(1, 21):
        mouse(vp, QEvent.Type.MouseMove, start + QPoint(3 * i, 2 * i), Qt.MouseButton.LeftButton)
        pump()
    mouse(vp, QEvent.Type.MouseButtonRelease, start + QPoint(60, 40), Qt.MouseButton.NoButton)
    pump()


def moves_profiled() -> None:
    name = pick_block()
    box = canvas.box_of(f"block:{name}")
    vp = canvas.viewport()
    start = canvas.mapFromScene(QPointF(box.x + box.width / 2, box.y + box.height / 2))
    mouse(vp, QEvent.Type.MouseButtonPress, start, Qt.MouseButton.LeftButton)
    pump()
    p = cProfile.Profile()
    p.enable()
    for i in range(1, 21):
        mouse(vp, QEvent.Type.MouseMove, start + QPoint(3 * i, 2 * i), Qt.MouseButton.LeftButton)
        pump()
    p.disable()
    profiles["drag_moves_only_20"] = split(p)
    mouse(vp, QEvent.Type.MouseButtonRelease, start, Qt.MouseButton.NoButton)
    pump()


if PROFILE:
    try:
        moves_profiled()
    except Exception as exc:  # noqa: BLE001
        profiles["drag_moves_only_20"] = {"error": str(exc)}
    try:
        profiled("drag_block", drag_profiled)
    except Exception as exc:  # noqa: BLE001
        profiles["drag_block"] = {"error": str(exc)}


# ---- 4a. type in the Properties of a block (System tab) -----------------------------------------
def type_system(text: str = "Reaction wheel ") -> dict:
    name = pick_block()
    canvas.select([f"block:{name}"])
    pump()
    field: QLineEdit = editor.properties.block_notes
    field.setFocus()
    pump()
    keys = []
    for ch in text:
        keys.append(timed(lambda ch=ch: QTest.keyClick(field, ch)))
    t_enter = timed(lambda: QTest.keyClick(field, Qt.Key.Key_Return))
    after = shown_after()
    # five more Enters (another value each time), each with its stalls (the 190 ms pause)
    more = []
    for k in range(5):
        field.setFocus()
        pump()
        QTest.keyClick(field, chr(ord("a") + k))
        pump()
        t = timed(lambda: QTest.keyClick(field, Qt.Key.Key_Return))
        a = shown_after()
        more.append({"enter_ms": round(t * 1000, 1), **a})
    return {"keys": stats(keys), "enter_commit_ms": round(t_enter * 1000, 1),
            "after_enter": after, "more_enters": more}


safe("type_system", type_system)
if PROFILE:
    def _tp() -> None:
        field = editor.properties.block_notes
        field.setFocus()
        for ch in "abcdefgh":
            QTest.keyClick(field, ch)
            pump()
        QTest.keyClick(field, Qt.Key.Key_Return)
    profiled("type_system_commit", _tp)


if "--system-only" in ARGS:
    OUT["profiles"] = profiles
    out_path.write_text(json.dumps(OUT, indent=1))
    win.close()
    print("written", out_path)
    sys.exit(0)

# ---- 5a. switch tabs with only the project open -------------------------------------------------
def switch_tabs(rounds: int = 3) -> dict:
    out: dict[str, list[float]] = {}
    n = win.tabs.count()
    for _ in range(rounds):
        for i in [*range(1, n), 0]:
            label = win.tabs.tabText(i).replace("&", "")
            out.setdefault(label, []).append(timed(lambda i=i: win.tabs.setCurrentIndex(i)))
            settle(0.3)
    return {k: stats(v) for k, v in out.items()}


safe("switch_tabs_project_only", switch_tabs)

# ---- open a harness (the biggest one of the project) --------------------------------------------
ymls = sorted(p for p in folder.glob("*.yml"))
if harness_name:
    target = folder / harness_name
else:
    target = max(ymls, key=lambda p: p.stat().st_size)


def open_harness() -> dict:
    t = timed(lambda: win.open_file(target))
    after = shown_after()
    return {"file": target.name, "kb": round(target.stat().st_size / 1024, 1),
            "wires": len(win.store.wires()), "open_s": round(t, 3), "after": after}


safe("open_harness", open_harness)
if PROFILE:
    profiled("open_harness_again", lambda: win.open_file(target))
    settle(1.0)


# ---- 4b. type in the Inspector (Harness tab) ----------------------------------------------------
def type_harness(text: str = "SIG_EXAMPLE") -> dict:
    win.tabs.setCurrentIndex(1)
    pump()
    conns = [i for i in win.store.doc.data.get("connectors", {})]
    win.store.select([f"conn:{conns[0]}"])
    settle(0.3)
    edits = [e for e in win.inspector.findChildren(QLineEdit)
             if e.isVisible() and e.isEnabled() and not e.isReadOnly()]
    if not edits:
        return {"error": "no field"}
    field = edits[0]
    field.setFocus()
    pump()
    keys = [timed(lambda ch=ch: QTest.keyClick(field, ch)) for ch in text]
    t_enter = timed(lambda: QTest.keyClick(field, Qt.Key.Key_Return))
    after = shown_after()
    t_save = timed(lambda: win.save())
    after_save = shown_after()
    return {"field": field.accessibleName() or field.objectName(), "keys": stats(keys),
            "enter_commit_ms": round(t_enter * 1000, 1), "after_enter": after,
            "save_ms": round(t_save * 1000, 1), "after_save": after_save}


safe("type_harness", type_harness)
if PROFILE:
    def _th() -> None:
        edits = [e for e in win.inspector.findChildren(QLineEdit)
                 if e.isVisible() and e.isEnabled() and not e.isReadOnly()]
        f = edits[0]
        f.setFocus()
        for ch in "abcdef":
            QTest.keyClick(f, ch)
            pump()
        QTest.keyClick(f, Qt.Key.Key_Return)
    profiled("type_harness_commit", _th)
    profiled("save", lambda: win.save())


# ---- 5b. switch tabs with a harness open --------------------------------------------------------
safe("switch_tabs_with_harness", switch_tabs)


# ---- 6. Preview ---------------------------------------------------------------------------------
def preview() -> dict:
    idx = win.tabs.indexOf(win.preview)
    win.tabs.setCurrentIndex(1)
    settle(0.3)
    settle(5.0, until=lambda: not win.preview.busy and not win.preview._timer.isActive())
    win.store.apply("probe", lambda d: d.set_wire(next(iter(d.data["cables"])), 1, colour="VT"))
    before = win.preview.last_svg
    t_switch = timed(lambda: win.tabs.setCurrentIndex(idx))
    res = settle(60.0, until=lambda: win.preview.last_svg != before and not win.preview.busy)
    # an edit while the Preview shows: the timer, then the worker
    win.store.apply("probe2", lambda d: d.set_wire(next(iter(d.data["cables"])), 1, colour="RD"))
    t_edit = time.perf_counter()
    before = win.preview.last_svg
    res2 = settle(60.0, until=lambda: win.preview.last_svg != before and not win.preview.busy)
    return {"switch_ms": round(t_switch * 1000, 1), "first_drawing": res,
            "after_edit": res2, "edit_wall_s": round(time.perf_counter() - t_edit, 3)}


safe("preview", preview)
if PROFILE:
    from hds.gui import preview_pane

    def _pv() -> None:
        preview_pane.render_svg(win.store.doc.data, target.parent)
    profiled("preview_render_in_thread_body", _pv)

OUT["profiles"] = profiles
out_path.write_text(json.dumps(OUT, indent=1))
win.store.undo_stack.setClean()
win.close()
print("written", out_path)
