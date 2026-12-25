# W3: Harness tab by keyboard: W201, Ctrl+2, canvas Tab walk, Enter to the Inspector, its fields,
# a refused connector name (announcement), Wires (Ctrl+3), Pin matrix (Ctrl+4), Preview (Ctrl+5),
# Connection overview, the pin face arrows.
from common_win import *
proj = scratch("w3")
app, w = window()
from PySide6.QtWidgets import QWidget
from PySide6.QtCore import QTimer, Qt
def script():
    yield 1500
    w.open_project(proj); yield 2000
    w.open_file(proj / "W201.yml"); yield 3000
    w.activateWindow(); yield 300
    key("ctrl+2"); yield 1200; focus("ctrl+2")
    yield ck("w3-00-harness")
    for i in range(5):
        key("Tab"); yield 900; focus(f"canvas Tab {i+1}")
    key("Return"); yield 1200; focus("after Enter")
    yield ck("w3-01-inspector")
    for i in range(22):
        key("Tab"); yield 600; focus(f"insp Tab {i+1}")
    key("ctrl+2"); yield 800
    key("Escape"); yield 500; key("Tab"); yield 700; key("Return"); yield 1000; focus("name field?")
    key("ctrl+a"); yield 500
    typ("PCDU_J7"); yield 1500; key("Return"); yield 2000; focus("after refused Enter")
    say("status:", w.statusBar().currentMessage())
    yield ck("w3-02-refused")
    key("Escape"); yield 800; key("Escape"); yield 800; focus("Esc 2")
    key("ctrl+3"); yield 1500; focus("ctrl+3")
    yield ck("w3-03-wires")
    for k in ["Down", "Down", "Right", "Right", "Tab"]:
        key(k); yield 600; focus(k)
    key("ctrl+Tab"); yield 800; focus("ctrl+Tab")
    key("ctrl+4"); yield 1500; focus("ctrl+4")
    for k in ["Down", "Right", "Right"]:
        key(k); yield 600; focus(k)
    yield ck("w3-04-pinmatrix")
    key("ctrl+5"); yield 2500; focus("ctrl+5")
    key("Tab"); yield 700; focus("preview Tab")
    key("ctrl+2"); yield 1000
    a = act(w, "Connection overview")
    if a: QTimer.singleShot(0, a.trigger)
    yield 2000; focus("overview")
    for i in range(3):
        key("Tab"); yield 700; focus(f"overview Tab {i+1}")
    yield ck("w3-05-overview")
    if a: QTimer.singleShot(0, a.trigger)
    yield 1500
    w.activateWindow(); key("ctrl+2"); yield 800; key("Escape"); yield 400
    for i in range(3):
        key("Tab"); yield 700
    key("Return"); yield 1200
    face = w.findChild(QWidget, "inspector_face_picture"); say("face:", face)
    if face is not None:
        face.setFocus(Qt.FocusReason.TabFocusReason); yield 1200; focus("face")
        for k in ["Right", "Right", "Down", "Left"]:
            key(k); yield 900; focus(k)
        yield ck("w3-06-face")
run(script, app)
