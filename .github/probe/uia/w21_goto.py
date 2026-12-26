# W21 (R206 re-check): Go to says its cut note with the count once typing pauses (A11Y-107).
from common_win import *
proj = scratch("w21")
app, w = window()
def script():
    yield 1500
    w.open_project(proj); yield 2500
    w.open_file(proj / "W101.yml"); yield 3000
    w.activateWindow(); key("ctrl+2"); yield 1000
    key("ctrl+p"); yield 2000; focus("go to open")
    say("BURST RTN (the note after R must not be said)"); typ("RTN"); yield 2500; focus("after RTN")
    key("ctrl+a", "backspace"); yield 1500
    say("ONE KEY R (a cut list: note with the count, once)"); typ("R"); yield 2500; focus("after R")
    key("ctrl+a", "backspace"); yield 1500
    say("BURST qqq (nothing found)"); typ("qqq"); yield 2500; focus("after qqq")
    key("escape"); yield 1500; focus("end")
run(script, app)
