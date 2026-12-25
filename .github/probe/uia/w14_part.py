# W14 (R184): Go to with the R182 part rows: a typed part number, Up/Down, Enter (said line);
# a wildcard; a bundle row.
from common_win import *
proj = scratch("w14")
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
    typ("EX-DS09S-BS"); yield 2500; focus("goto typed part")
    for k in ["Down", "Down", "Up"]:
        key(k); yield 1300; focus(k)
    yield ck("w14-00-goto-part")
    key("Return"); yield 4000; focus("after Enter"); st("opened")
    yield ck("w14-01-opened")
    goto(); yield 2000
    typ("*RG316*"); yield 2500; focus("goto *RG316*")
    key("Down"); yield 1300; focus("Down")
    key("Return"); yield 4000; focus("after Enter cable"); st("cable")
    goto(); yield 2000
    typ("EX-M-HS-MARK"); yield 2500; focus("goto accessory")
    key("Down"); yield 1300; focus("Down")
    key("Return"); yield 4000; focus("after Enter accessory"); st("accessory")
    yield ck("w14-02-accessory")
run(script, app)
