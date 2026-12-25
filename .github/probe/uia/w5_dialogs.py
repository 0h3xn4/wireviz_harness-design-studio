# W5: windows and dialogs from the menus (W201 open): what UIA gives on open, the first Tab stops,
# Esc. ITEMS overrides the list ("|" between texts).
import os
from common_win import *
proj = scratch("w5")
app, w = window()
from PySide6.QtWidgets import QMessageBox
from PySide6.QtCore import QTimer
ITEMS = os.environ.get("ITEMS", "Check ECSS rules|Export…|Types of the project…|Config and parts…|"
    "Requirements…|Change register…|Connector library…|Devices…|About|Export project…|"
    "Check against ICD…|Add connector|Connect pins…").split("|")
TABS = int(os.environ.get("TABS", "10"))
def close_rest():
    for t in tops():
        if t is not w:
            say("  closing left-over", type(t).__name__, t.windowTitle()); t.close()
def script():
    yield 1500
    w.open_project(proj); yield 2000
    w.open_file(proj / "W201.yml"); yield 3000
    for i, text in enumerate(ITEMS):
        a = act(w, text)
        if a is None:
            continue
        say(f"=== OPEN {text} (enabled {a.isEnabled()}, shortcut {a.shortcut().toString()})")
        w.activateWindow(); yield 400
        QTimer.singleShot(0, a.trigger); yield 3000
        say("  tops:", [f"{type(t).__name__}:{t.windowTitle()}" for t in tops()])
        focus("on open")
        yield ck(f"w5-{i:02d}-" + text.replace(" ", "_").replace("…", "")[:30])
        for j in range(TABS):
            key("Tab"); yield 500; focus(f"Tab {j+1}")
        key("Escape"); yield 1200
        mb = [t for t in tops() if isinstance(t, QMessageBox)]
        if mb:
            say("  question after Esc:", [m.text()[:200] for m in mb]); key("Escape"); yield 1000
        close_rest(); yield 800
run(script, app)
