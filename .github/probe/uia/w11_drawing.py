# W11 (R229, 2026-12-27, run on the branch of PR 897): what NVDA says of "Drawing: the lines and
# colours follow" (CHKI-06) on a 400-link diagram with right-angle lines (the drawing comes
# seconds after a change).
# F: Enter in the Notes of a block (focus stays in the field).
# G: the same, then the person goes to the head line (focus set there as Tab would).
# H: a block moved with an arrow key on the block diagram (focus on the canvas).
# All data: a generated EXAMPLE project (fictitious).
import os
import shutil
from pathlib import Path

from common_win import *  # noqa: F403

P = Path(os.environ["LAG_PROJECTS"])
proj = WORK / "l400r"
shutil.rmtree(proj, ignore_errors=True)
shutil.copytree(P / "l400r", proj)
app, w = window()
from PySide6.QtCore import Qt, QTimer  # noqa: E402

_last = {"head": None, "follows": None}


def watch():
    try:
        ed = w.system.editor
        h = ed.counts.text() if ed is not None else None
        if h != _last["head"]:
            _last["head"] = h
            say(f"QT HEAD: {h!r}")
        f = bool(ed is not None and ed.canvas.drawing_follows())
        if f != _last["follows"]:
            _last["follows"] = f
            say(f"QT DRAWING FOLLOWS: {f}")
    except Exception as exc:  # noqa: BLE001 (probe)
        say("watch error", exc)


tick = QTimer()
tick.timeout.connect(watch)
tick.start(50)


def until(cond, seconds, tag):
    import time as _t

    t0 = _t.time()
    while not cond() and _t.time() - t0 < seconds:
        yield 100
    say(f"UNTIL {tag}: {'met' if cond() else 'TIMEOUT'} after {_t.time() - t0:.1f} s")


def quiet():
    ed = w.system.editor
    t = ed.counts.text() if ed is not None else ""
    return not ed.canvas.drawing_follows() and not any(
        x in t for x in ("reading the harnesses", "reading the plans", "counting (")
    )


def script():
    yield 1500
    w.open_project(proj)
    yield 500
    w.activateWindow()
    key("ctrl+1")
    yield 500
    yield from until(quiet, 240, "open quiet")
    yield 2000
    ed = w.system.editor
    names = [b.name for b in ed.diagram.blocks]
    name = names[len(names) // 2]
    ed.canvas.select([f"block:{name}"])
    yield 800
    field = ed.properties.block_notes
    # ---- F: Enter in the Notes of a block ----------------------------------------------------
    say("=== F Enter in Notes")
    field.setFocus(Qt.FocusReason.TabFocusReason)
    yield 1000
    focus("F notes")
    typ("probe ")
    yield 500
    key("Return")
    yield 300
    focus("F right after Enter")
    yield from until(lambda: not ed.canvas.drawing_follows(), 60, "F drawn")
    yield 2500
    focus("F after drawing")
    # ---- G: Enter, then to the head line -----------------------------------------------------
    say("=== G Enter, then the head line")
    field.setFocus(Qt.FocusReason.TabFocusReason)
    yield 800
    typ("x")
    yield 400
    key("Return")
    yield 400
    ed.counts.setFocus(Qt.FocusReason.TabFocusReason)
    yield 600
    focus("G head while drawing")
    yield ck("w11-00-head-drawing")
    yield from until(lambda: not ed.canvas.drawing_follows(), 60, "G drawn")
    yield 2500
    focus("G head after drawing")
    # ---- H: arrow key on the block diagram ---------------------------------------------------
    say("=== H arrow on the canvas")
    ed.canvas.setFocus(Qt.FocusReason.TabFocusReason)
    yield 800
    ed.canvas.select([f"block:{name}"])
    yield 800
    focus("H canvas")
    key("Right")
    yield 300
    focus("H right after arrow")
    yield from until(lambda: not ed.canvas.drawing_follows(), 60, "H drawn")
    yield 2500
    focus("H after drawing")
    say("=== end")


run(script, app)
