# W2: System tab by keyboard: Ctrl+1, Tab walk over blocks and links, Enter on a block, Tab
# through Properties; a link's Properties (Shield row, Between + Swap ends after Notes, A11Y3-02).
from common_win import *
proj = scratch("w2")
app, w = window()
from PySide6.QtWidgets import QPushButton
from PySide6.QtCore import Qt
def script():
    yield 1500
    w.open_project(proj); yield 2500
    w.activateWindow(); yield 300
    key("ctrl+1"); yield 1500; focus("ctrl+1")
    yield ck("w2-00-system")
    ed = w.system.editor
    order = ed.canvas.walk_order(); say("walk order:", order[:30])
    for i in range(14):
        key("Tab"); yield 700; say("  walked:", ed.canvas.walked); focus(f"walk {i+1}")
    yield ck("w2-01-walked")
    key("shift+Tab"); yield 700; focus("shift+Tab")
    ed.canvas.setFocus(); key("Escape"); yield 500
    for i in range(3):
        key("Tab"); yield 500
    say("  walked before Enter:", ed.canvas.walked)
    key("Return"); yield 1500; focus("after Enter")
    yield ck("w2-02-block-props")
    for i in range(14):
        key("Tab"); yield 600; focus(f"props Tab {i+1}")
    # a link's Properties
    ed.canvas.setFocus(); key("Escape"); yield 600
    links = [i for i, x in enumerate(order) if str(x).startswith("IF") or "link" in str(type(x)).lower()]
    say("link positions:", links[:5])
    n = (links[0] + 1) if links else 13
    for i in range(n):
        key("Tab"); yield 350
    yield 800; say("walked:", ed.canvas.walked)
    key("Return"); yield 1500; focus("link props")
    yield ck("w2-03-link-props")
    for i in range(20):
        key("Tab"); yield 600; focus(f"link props Tab {i+1}")
    sw = [b for b in w.findChildren(QPushButton) if b.text().replace("&", "") == "Swap ends" and b.isVisible()]
    if sw:
        sw[0].setFocus(Qt.FocusReason.TabFocusReason); yield 900; focus("swap")
        key("space"); yield 1800; say("  status:", w.statusBar().currentMessage()[:300]); focus("after swap")
        key("ctrl+z"); yield 1500; say("  status:", w.statusBar().currentMessage()[:300])
    yield ck("w2-04-after-swap")
run(script, app)
