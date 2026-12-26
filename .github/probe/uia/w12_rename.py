# W12 (R184, re-run for PR 822): Edit > Rename signal… (R179): fields, Enter lists, Tab walk, Rename, what is said.
from common_win import *
proj = scratch("w12")
app, w = window()
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QPushButton
def st(tag):
    say(f"  {tag} status:", w.statusBar().currentMessage()[:200])
def dlg():
    return next((t for t in tops() if t is not w and t.windowTitle() == "Rename signal"), None)
def script():
    yield 1500
    w.open_project(proj); yield 2500
    w.open_file(proj / "W104.yml"); yield 3000
    w.activateWindow(); key("ctrl+2"); yield 800
    QTimer.singleShot(0, act(w, "Rename signal…").trigger); yield 2500; focus("rename open")
    yield ck("w12-00-open")
    key("shift+Tab"); yield 900; focus("open shift+Tab (folder line?)")
    key("Tab"); yield 900; focus("back to Old")
    typ("GND"); yield 1200; key("Tab"); yield 1000; focus("Tab to new")
    typ("SIG_GND"); yield 1200
    key("Return"); yield 4000; focus("after Enter (List places)")
    d = dlg(); say("outcome:", d.outcome.text()[:300] if d else None)
    yield ck("w12-01-listed")
    for i in range(7):
        key("Tab"); yield 900; focus(f"listed Tab {i+1}")
    d = dlg()
    btn = next((b for b in d.findChildren(QPushButton) if b.text().replace("&", "") == "Rename"), None) if d else None
    say("rename button:", btn and btn.isEnabled())
    if btn is not None:
        btn.setFocus(); yield 1000; focus("rename button")
        key("space"); yield 4000; focus("after Rename")
        say("outcome:", d.outcome.text()[:300]); st("renamed")
    yield ck("w12-02-renamed")
    key("shift+Tab"); yield 900; focus("shift+Tab")
    # names typed again after a list: the RELIST line
    d.old.setFocus(); yield 600; key("ctrl+a"); typ("CAN_L"); yield 800
    key("Tab"); yield 600; key("ctrl+a"); typ("CAN_LO"); yield 800
    key("Return"); yield 3000; focus("CAN list"); say("outcome:", d.outcome.text()[:300])
    key("ctrl+a"); typ("CAN_LOW"); yield 1500; focus("typed after list"); say("outcome:", d.outcome.text()[:300])
    yield ck("w12-03-relist")
    key("Escape"); yield 1500; focus("after Esc")
    w.activateWindow(); key("ctrl+z"); yield 2000; focus("after Ctrl+Z"); st("undo")
run(script, app)
