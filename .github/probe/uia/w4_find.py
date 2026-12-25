# W4: Find on the Harness and System tabs (A11Y3-01: Up/Down said), Go to typed, a question box
# on Close after a change.
from common_win import *
proj = scratch("w4")
app, w = window()
from PySide6.QtWidgets import QMessageBox
from PySide6.QtCore import QTimer
def script():
    yield 1500
    w.open_project(proj); yield 2000
    w.open_file(proj / "W201.yml"); yield 3000
    w.activateWindow(); key("ctrl+2"); yield 800
    QTimer.singleShot(0, act(w, "Find…").trigger); yield 2000; focus("find")
    typ("RTN"); yield 2500; focus("typed RTN")
    for k in ["Down", "Down", "Up", "Return"]:
        key(k); yield 1300; focus(k); say("  status:", w.statusBar().currentMessage()[:200])
    yield ck("w4-00-find")
    key("Escape"); yield 1000
    w.activateWindow(); key("ctrl+1"); yield 1200
    QTimer.singleShot(0, act(w, "Find…").trigger); yield 2000; focus("sys find")
    typ("OBC"); yield 2500
    for k in ["Down", "Return"]:
        key(k); yield 1300; focus(k); say("  status:", w.statusBar().currentMessage()[:200])
    yield ck("w4-01-sysfind")
    key("Escape"); yield 1000
    QTimer.singleShot(0, act(w, "Go to…").trigger); yield 2000
    typ("OBC"); yield 2500; focus("goto typed")
    key("Down"); yield 1000; focus("goto Down")
    yield ck("w4-02-goto")
    key("Escape"); yield 1000
    w.activateWindow(); key("ctrl+2"); yield 600
    key("Escape"); yield 400; key("Tab"); yield 600; key("Return"); yield 1000; focus("insp name")
    key("End"); yield 200; typ("X"); yield 600; key("Return"); yield 1200
    QTimer.singleShot(0, act(w, "Close").trigger); yield 2500
    mb = [t for t in tops() if isinstance(t, QMessageBox)]
    say("question:", [m.text()[:300] for m in mb]); focus("question")
    yield ck("w4-03-question")
    for i in range(3):
        key("Tab"); yield 600; focus(f"q Tab {i+1}")
    key("Escape"); yield 1200; focus("after Esc")
run(script, app)
