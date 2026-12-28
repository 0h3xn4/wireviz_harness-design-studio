# W10 (R229, 2026-12-27): what NVDA says while HDS 6.40.1 works in the background.
# A: the head line of the System tab has the focus (Tab reaches it, CHK-C06) while a 400-harness
#    project is read: "Status: reading the harnesses", then "Tests: reading the plans" and
#    "values to fill in: counting (k of 400)", then the final line.
# B: the focus is on the block diagram (a keyboard user at work) while the same is read again.
# C: the Pin matrix of the 1,244-wire harness after a change ("Reading the harness…", PR 880).
# D: the Preview of that harness after a change ("Drawing the diagram…").
# E: Pins of IF-1 (flatsat) when the harness files change on disk ("A harness changed: reading
#    the pins again…", CHKI-03).
# All data: generated EXAMPLE projects and the flatsat example (fictitious).
import os
import shutil
from pathlib import Path

from common_win import *  # noqa: F403

P = Path(os.environ["LAG_PROJECTS"])


def copy(name, as_name=None):
    d = WORK / (as_name or name)
    shutil.rmtree(d, ignore_errors=True)
    shutil.copytree(P / name, d)
    return d


big_a = copy("l400", "l400a")
big_b = copy("l400", "l400b")
wide = copy("w2000")
flat = scratch("w10flat")
app, w = window()
from PySide6.QtCore import Qt, QTimer  # noqa: E402

_last = {"head": None, "pm": None, "pv": None, "lp": None}


def watch():
    """Log every change of the background texts on the Qt side (to line up with NVDA's log)."""
    try:
        ed = w.system.editor
        h = ed.counts.text() if ed is not None else None
        if h != _last["head"]:
            _last["head"] = h
            say(f"QT HEAD: {h!r}")
        pm = getattr(getattr(w, "pin_matrix", None), "note", None)
        t = pm.text() if pm is not None else None
        if t != _last["pm"]:
            _last["pm"] = t
            say(f"QT PINMATRIX NOTE: {t!r}")
        lw = getattr(ed, "link_window", None) if ed is not None else None
        r = lw.reading.text() if lw is not None and hasattr(lw, "reading") else None
        if r != _last["lp"]:
            _last["lp"] = r
            say(f"QT LINKPINS READING: {r!r}")
    except Exception as exc:  # noqa: BLE001 (probe)
        say("watch error", exc)


tick = QTimer()
tick.timeout.connect(watch)
tick.start(50)


def head_has(*words):
    ed = w.system.editor
    t = ed.counts.text() if ed is not None else ""
    return any(x in t for x in words)


def until(cond, seconds, tag):
    """Yield until cond() is true (100 ms steps), at most `seconds`."""
    import time as _t

    t0 = _t.time()
    while not cond() and _t.time() - t0 < seconds:
        yield 100
    say(f"UNTIL {tag}: {'met' if cond() else 'TIMEOUT'} after {_t.time() - t0:.1f} s")


def script():
    yield 1500
    # ---- A: focus on the head line while the project is read --------------------------------
    say("=== A head line focused")
    w.open_project(big_a)
    yield 200
    w.activateWindow()
    key("ctrl+1")
    yield 300
    w.system.editor.counts.setFocus(Qt.FocusReason.TabFocusReason)
    yield 1200
    focus("A head right after open")
    yield ck("w10-00-reading")
    yield from until(lambda: not head_has("reading the harnesses"), 90, "A status in")
    yield 2500
    focus("A head after status")
    yield ck("w10-01-status-in")
    yield from until(lambda: not head_has("reading the plans", "counting ("), 150, "A all in")
    yield 3000
    focus("A head all in")
    key("shift+Tab")
    yield 1000
    focus("A shift+Tab")
    key("Tab")
    yield 1500
    focus("A Tab back to head")
    yield ck("w10-02-all-in")
    # ---- B: focus on the block diagram while another copy is read --------------------------
    say("=== B canvas focused")
    w.open_project(big_b)
    yield 200
    w.activateWindow()
    key("ctrl+1")
    yield 300
    w.system.editor.canvas.setFocus(Qt.FocusReason.TabFocusReason)
    yield 500
    key("Tab")
    yield 1200
    focus("B canvas walk 1")
    yield from until(lambda: not head_has("reading the harnesses"), 90, "B status in")
    yield 2500
    focus("B after status")
    yield from until(lambda: not head_has("reading the plans", "counting ("), 150, "B all in")
    yield 3000
    focus("B all in")
    # ---- C: Pin matrix of the 1,244-wire harness after a change ----------------------------
    say("=== C pin matrix")
    target = max(wide.glob("*.yml"), key=lambda p: p.stat().st_size)
    w.open_file(target)
    yield 4000
    w.activateWindow()
    key("ctrl+4")
    yield 6000
    focus("C pin matrix first")
    key("ctrl+2")
    yield 1500
    w.store.apply("probe", lambda d: d.set_wire(next(iter(d.data["cables"])), 1, colour="VT"))
    yield 500
    key("ctrl+4")
    yield 300
    focus("C pin matrix right after change")
    yield 6000
    focus("C pin matrix 6 s later")
    yield ck("w10-03-pinmatrix")
    # ---- D: Preview of that harness after a change -----------------------------------------
    say("=== D preview")
    key("ctrl+2")
    yield 1500
    w.store.apply("probe2", lambda d: d.set_wire(next(iter(d.data["cables"])), 1, colour="RD"))
    yield 300
    key("ctrl+5")
    yield 400
    focus("D preview at once")
    yield 20000
    focus("D preview 20 s later")
    yield ck("w10-04-preview")
    w.store.undo_stack.setClean()
    # ---- E: Pins of IF-1 while the harness files change on disk ----------------------------
    say("=== E pins of a link")
    w.open_project(flat)
    yield 3000
    w.activateWindow()
    key("ctrl+1")
    yield 800
    ed = w.system.editor
    lw = ed.show_link_pins("IF-1")
    yield 3000
    say("tops:", [f"{type(t).__name__}:{t.windowTitle()}" for t in tops()])
    focus("E pins window")
    if lw is not None:
        lw.activateWindow()
        yield 800
        key("Tab")
        yield 800
        focus("E pins Tab")
        for yml in sorted(flat.glob("*.yml")):
            with open(yml, "a", encoding="utf-8") as f:
                f.write("\n# R229 probe: changed outside HDS\n")
        say("E harness files changed on disk")
        yield 8000
        focus("E 8 s after the change")
        yield ck("w10-05-linkpins")
        key("Escape")
        yield 1000
    say("=== end")


run(script, app)
