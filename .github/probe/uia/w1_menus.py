# W1: menus by keyboard (A11Y2 P1/P3 on Windows): Alt, Down into File, arrows, Right to the next
# menu, Esc; F10; Alt+F; does UIA carry the key of a menu item (AcceleratorKey)? Help > Find command.
from common_win import *
proj = scratch("w1")
app, w = window()
from PySide6.QtCore import QTimer
def script():
    yield 1500
    w.open_project(proj); yield 2000
    w.open_file(proj / "W201.yml"); yield 3000
    w.activateWindow(); yield 500
    key("alt"); yield 1000; focus("alt")
    key("Down"); yield 1200; focus("alt Down")
    yield ck("w1-00-file-menu")
    for k in ["Down", "Down", "Down", "Right", "Down", "Right"]:
        key(k); yield 800; focus(k)
    yield ck("w1-01-third-menu")
    key("Escape"); yield 600; key("Escape"); yield 600; key("Escape"); yield 800; focus("Esc x3")
    key("f10"); yield 1000; focus("F10")
    key("Down"); yield 1000; focus("F10 Down")
    yield ck("w1-02-f10")
    key("Escape"); yield 600; key("Escape"); yield 800
    key("alt+f"); yield 1200; focus("alt+f")
    yield ck("w1-03-alt-f")
    key("Escape"); yield 600; key("Escape"); yield 800
    key("ctrl+shift+p"); yield 2000; focus("find command")
    typ("export"); yield 2000; focus("typed export")
    for k in ["Down", "Down", "Up"]:
        key(k); yield 900; focus(k)
    yield ck("w1-04-find-command")
    key("Escape"); yield 1000; focus("after Esc")
run(script, app)
