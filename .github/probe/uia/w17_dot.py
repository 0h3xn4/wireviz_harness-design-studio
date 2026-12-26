# W17 (R205): a Graphviz dot that never answers (R200, PR 835), stand-in in this process with a
# short limit: Check (window thread blocked? Windows "not responding"?), Export (what is said,
# Try again), the Preview message. A thread logs IsHungAppWindow of the Workbench.
from common_win import *
import sys, threading, time
from pathlib import Path
LIMIT = 8.0
stand = WORK / "stand_in_dot.py"; WORK.mkdir(parents=True, exist_ok=True)
stand.write_text("import time\ntime.sleep(600)\n", encoding="utf-8")
from hds import dot_limit
dot_limit.limit = lambda _size=0: LIMIT
from graphviz.backend import dot_command
_real = dot_command.command
dot_command.command = lambda *a, **k: [sys.executable, str(stand), *map(str, _real(*a, **k)[1:])]
proj = scratch("w17")
app, w = window()
hung = []
def watch():
    import ctypes
    u = ctypes.WinDLL("user32")
    hwnd = int(w.winId()); was = False
    while True:
        h = bool(u.IsHungAppWindow(hwnd))
        if h != was:
            say(f"  WINDOWS IsHungAppWindow -> {h}"); was = h
        time.sleep(0.25)
threading.Thread(target=watch, daemon=True).start()
def script():
    yield 1500
    w.open_file(proj / "W101.yml"); yield 3000
    w.activateWindow(); key("ctrl+2"); yield 1000
    say("CHECK (Ctrl+R) with the stand-in dot"); t0 = time.time()
    key("ctrl+r"); yield 200
    yield 1000; say(f"  check back after {time.time()-t0:.1f} s"); focus("check window")
    yield 3000
    tw = [t for t in tops() if t is not w]
    if tw:
        say("  check summary:", getattr(tw[-1], "summary", None) and tw[-1].summary.text()[:200])
    key("escape"); yield 1500
    say("EXPORT (Ctrl+E)"); key("ctrl+e"); yield 2500; focus("export window")
    e = next((t for t in tops() if t is not w and hasattr(t, "export_button")), None)
    if e is not None:
        e.export_button.setFocus(); yield 600; focus("export button")
        t0 = time.time(); key("space")
        for _ in range(90):
            yield 1000
            if e.export_button.text().replace("&", "") != "Export" and e.export_button.isEnabled():
                break
        say(f"  export done after {time.time()-t0:.1f} s; button: {e.export_button.text()!r}"); focus("after export")
        yield ck("w17-00-export")
        key("shift+tab"); yield 800; focus("shift+Tab"); key("tab"); yield 800; focus("Tab back")
        key("escape"); yield 1500
    say("PREVIEW (Ctrl+5)"); w.activateWindow(); key("ctrl+5"); yield 1000; focus("preview")
    yield int(LIMIT * 1000) + 6000; focus("preview after limit")
    say("  preview message:", w.preview.message_label.text()[:300])
    yield ck("w17-01-preview")
run(script, app)
