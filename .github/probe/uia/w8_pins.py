# W8 (R162): Pins of a device (R155): select OBC on the System tab by keyboard, open Pins of
# OBC… from the Properties panel button, the filter field, Up/Down, Enter opens the harness, Tab
# walk of the window, Esc.
from common_win import *
proj = scratch("w8")
app, w = window()
from PySide6.QtWidgets import QPushButton
from PySide6.QtCore import Qt, QTimer
def script():
    yield 1500
    w.open_project(proj); yield 2500
    w.activateWindow(); key("ctrl+1"); yield 1500
    ed = w.system.editor
    order = ed.canvas.walk_order()
    n = order.index("block:OBC") + 1 if "block:OBC" in order else 4
    key("Escape"); yield 400
    for i in range(n):
        key("Tab"); yield 400
    yield 600; say("walked:", ed.canvas.walked)
    key("Return"); yield 1500; focus("block props")
    btn = w.findChild(QPushButton, "block_device_pins"); say("pins button:", btn, btn and btn.text())
    if btn is not None:
        btn.setFocus(Qt.FocusReason.TabFocusReason); yield 1000; focus("pins button")
        key("space"); yield 3000
    else:
        QTimer.singleShot(0, ed.show_device_pins); yield 3000
    say("tops:", [f"{type(t).__name__}:{t.windowTitle()}" for t in tops()]); focus("pins window")
    yield ck("w8-00-pins-window")
    typ("J1"); yield 2000; focus("typed J1")
    for k in ["Down", "Down", "Up"]:
        key(k); yield 1200; focus(k)
    key("Return"); yield 3000; focus("after Enter")
    say("status:", w.statusBar().currentMessage()[:200])
    say("tops:", [f"{type(t).__name__}:{t.windowTitle()}" for t in tops()])
    yield ck("w8-01-opened")
    pw = [t for t in tops() if t is not w]
    if pw:
        pw[-1].activateWindow(); yield 800
        for i in range(9):
            key("Tab"); yield 700; focus(f"pins Tab {i+1}")
        key("Escape"); yield 1200; focus("after Esc")
run(script, app)
