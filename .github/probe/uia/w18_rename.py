# W18 (R205): Rename signal in the background (R203, PR 837) with a held worker (as a big
# project): what is said while it lists and renames, where the focus goes, the outcome.
from common_win import *
import time
import hds.gui.signal_rename_dialog as srd
_plan = srd.plan_rename
def slow(*a, **k):
    out = _plan(*a, **k); time.sleep(4); return out
srd.plan_rename = slow
proj = scratch("w18")
app, w = window()
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QPushButton
def dlg():
    return next((t for t in tops() if t is not w and t.windowTitle() == "Rename signal"), None)
def script():
    yield 1500
    w.open_project(proj); yield 2500
    w.open_file(proj / "W104.yml"); yield 3000
    w.activateWindow(); key("ctrl+2"); yield 800
    QTimer.singleShot(0, act(w, "Rename signal…").trigger); yield 2500; focus("rename open")
    typ("GND"); yield 800; key("Tab"); yield 800; typ("SIG_GND"); yield 800
    key("Return"); yield 1200; focus("listing (worker held)")
    d = dlg(); say("  outcome:", d.outcome.text()[:200], "| progress:", d.progress.text()[:100])
    yield 5000; focus("after list"); say("  outcome:", d.outcome.text()[:300])
    btn = next((b for b in d.findChildren(QPushButton) if b.text().replace("&", "") == "Rename"), None)
    btn.setFocus(); yield 800; focus("rename button"); key("space"); yield 1200; focus("renaming")
    say("  outcome:", d.outcome.text()[:200], "| progress:", d.progress.text()[:100])
    yield 6000; focus("after rename"); say("  outcome:", d.outcome.text()[:400])
    yield ck("w18-00-renamed")
run(script, app)
