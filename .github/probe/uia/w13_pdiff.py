# W13 (R184): File > Changes in the project since… (R181) over a Git copy of the flatsat with a tag
# CDR and a renamed signal since: Enter lists, Tab walk, what is said; a typed revision that is
# not there.
from common_win import *
import subprocess
proj = scratch("w13")
def git(*a):
    r = subprocess.run(["git", "-c", "user.name=probe", "-c", "user.email=probe@example.invalid", *a],
                       cwd=proj, capture_output=True, text=True)
    say("git", a[0], r.returncode, r.stderr[:200])
git("init", "-q", "."); git("add", "-A"); git("commit", "-qm", "base"); git("tag", "CDR")
from hds.signal_rename import plan_rename, write_rename
write_rename(plan_rename(proj, "GND", "SIG_GND"))
for p in proj.glob("*.bak"):
    p.unlink()
app, w = window()
from PySide6.QtCore import QTimer
def dlg():
    return next((t for t in tops() if t is not w and "Changes in the project" in t.windowTitle()), None)
def script():
    yield 1500
    w.open_project(proj); yield 2500
    w.activateWindow(); key("ctrl+1"); yield 800
    QTimer.singleShot(0, act(w, "Changes in the project since…").trigger); yield 2500; focus("pdiff open")
    yield ck("w13-00-open")
    for i in range(4):
        key("Tab"); yield 900; focus(f"open Tab {i+1}")
    d = dlg()
    if d is not None:
        d.rev.setFocus(); yield 800; focus("rev field")
    key("Return"); yield 6000; focus("after Enter (List changes)")
    say("outcome:", d.outcome.text()[:300] if d else None)
    yield ck("w13-01-listed")
    for i in range(7):
        key("Tab"); yield 900; focus(f"listed Tab {i+1}")
    if d is not None:
        d.rev.setFocus(); yield 600
    key("ctrl+a"); typ("PDR"); yield 800; key("Return"); yield 4000; focus("after PDR")
    say("outcome:", d.outcome.text()[:300] if d else None)
    say("export enabled:", d.export_button.isEnabled() if d else None)
    yield ck("w13-02-no-rev")
    key("Escape"); yield 1500; focus("after Esc")
run(script, app)
