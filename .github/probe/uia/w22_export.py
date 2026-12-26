# W22 (R206 re-check of A11Y-110, PR 842; was W19 of R205): Export with a dot that never answers (stand-in, limit 8 s): (a) one Space: which
# window is active after the freeze, what the Try again button says; (b) Space again while the
# window does not answer (a person presses again): does the queued key close the window?
from common_win import *
import sys, threading, time
LIMIT = 8.0
stand = WORK / "stand_in_dot.py"; WORK.mkdir(parents=True, exist_ok=True)
stand.write_text("import time\ntime.sleep(600)\n", encoding="utf-8")
from hds import dot_limit
dot_limit.limit = lambda _size=0: LIMIT
from graphviz.backend import dot_command
_real = dot_command.command
dot_command.command = lambda *a, **k: [sys.executable, str(stand), *map(str, _real(*a, **k)[1:])]
proj = scratch("w22")
app, w = window()
from PySide6.QtWidgets import QApplication
def state(tag, e):
    aw = QApplication.activeWindow()
    say(f"  {tag}: active={aw.windowTitle() if aw else None!r} export visible={e.isVisible()} button={e.export_button.text()!r} name={e.export_button.accessibleName()!r}")
def busy_wait(e, limit=40):
    for _ in range(limit):
        yield 1000
        if not e.export_button.text().replace("&", "").startswith("Exporting"):
            return
def script():
    yield 1500
    w.open_file(proj / "W101.yml"); yield 3000
    w.activateWindow(); key("ctrl+2"); yield 800
    for case in ("Space, then Space again after 2 s", "Space, then Esc after 2 s (window closed while it runs)"):
        say(f"CASE {case}")
        w.activateWindow(); key("ctrl+e"); yield 2500
        e = next(t for t in tops() if t is not w and hasattr(t, "export_button"))
        e.export_button.setFocus(); yield 800; focus("export button")
        key("space"); yield 2000
        state("running", e); focus("running")
        if "Esc" in case:
            say("  Esc while it runs"); key("escape"); yield 1000
            say("  export visible:", e.isVisible())
            for _ in range(20):
                yield 1000
                if not e.export_button.text().replace("&", "").startswith("Exporting"):
                    break
            yield 3000; say("  status:", w.statusBar().currentMessage()[:300]); focus("after the closed export")
        else:
            say("  second Space (while it runs)"); key("space")
            yield from busy_wait(e)
            yield 1500; state("after the export", e); focus("after export")
            key("shift+tab"); yield 800; focus("shift+Tab"); key("tab"); yield 800; focus("Tab")
            yield ck("w22-a")
            e.close(); yield 1500
run(script, app)
