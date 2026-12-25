# W10 (R174): Go to with the R169 signal rows: a typed signal, Up/Down, Enter opens the harness
# with the wire selected; a signal of a chain (two harnesses); part of a name; a CLI wildcard;
# Find of the signal in the open harness.
from common_win import *
proj = scratch("w10")
app, w = window()
from PySide6.QtCore import QTimer
def st(tag):
    say(f"  {tag} status:", w.statusBar().currentMessage()[:200]); say("  title:", w.windowTitle())
def goto():
    QTimer.singleShot(0, act(w, "Go to…").trigger)
def script():
    yield 1500
    w.open_project(proj); yield 2500
    w.activateWindow(); key("ctrl+2"); yield 1000
    goto(); yield 2000; focus("goto empty")
    typ("+28V_OBC"); yield 2500; focus("goto typed +28V_OBC")
    for k in ["Down", "Up"]:
        key(k); yield 1300; focus(k)
    yield ck("w10-00-goto-signal")
    key("Return"); yield 4000; focus("after Enter"); st("opened")
    yield ck("w10-01-opened")
    goto(); yield 2000
    typ("RTN_BAT"); yield 2500; focus("goto RTN_BAT")
    for k in ["Down", "Down", "Up"]:
        key(k); yield 1300; focus(k)
    yield ck("w10-02-chain")
    key("Return"); yield 4000; focus("after Enter chain"); st("chain")
    goto(); yield 2000
    typ("28V"); yield 2500; focus("goto 28V")
    key("Down"); yield 1300; focus("Down")
    key("ctrl+a"); yield 300; typ("+28V*"); yield 2500; focus("goto +28V*")
    yield ck("w10-03-wildcard")
    key("Escape"); yield 1200
    w.activateWindow(); key("ctrl+2"); yield 800
    QTimer.singleShot(0, act(w, "Find…").trigger); yield 2000; focus("find")
    typ("RTN_BAT"); yield 2500; focus("find typed")
    for k in ["Down", "Return"]:
        key(k); yield 1300; focus(k); st(k)
    yield ck("w10-04-find")
    key("Escape"); yield 1000
run(script, app)
