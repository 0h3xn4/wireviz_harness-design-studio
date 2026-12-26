# W16 (R205): the typed count once typing pauses (R203, R-A11Y-96) in Go to, Find and Find
# command: a burst of keys, then Esc right after typing.
from common_win import *
proj = scratch("w16")
app, w = window()
def script():
    yield 1500
    w.open_project(proj); yield 2500
    w.open_file(proj / "W101.yml"); yield 3000
    w.activateWindow(); key("ctrl+2"); yield 1000
    key("ctrl+p"); yield 2000; focus("go to open")
    say("BURST +28V_OBC"); typ("+28V_OBC"); yield 2500; focus("after burst")
    key("ctrl+a", "backspace"); yield 1200
    say("BURST RTN then Down at once"); typ("RTN"); key("down"); yield 2500; focus("after RTN+Down")
    key("escape"); yield 1500; focus("go to closed")
    key("ctrl+p"); yield 2000
    say("BURST W1 then Esc at once"); typ("W1"); key("escape"); yield 2500; focus("after W1+Esc")
    key("ctrl+f"); yield 2000; focus("find open")
    say("BURST PCDU"); typ("PCDU"); yield 2500; focus("find after burst")
    key("ctrl+a", "backspace"); yield 800
    say("BURST qqq (nothing found)"); typ("qqq"); yield 2500; focus("find after qqq")
    key("escape"); yield 1500
    key("ctrl+shift+p"); yield 2000; focus("find command open")
    say("BURST export"); typ("export"); yield 2500; focus("command after burst")
    key("escape"); yield 1500; focus("end")
run(script, app)
