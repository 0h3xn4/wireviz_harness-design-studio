# P33 (A11Y4): the start card with a Graphviz dot that does not answer (fake dot that sleeps,
# first on the PATH), then Help > About by keyboard.
import os
FAKE = os.path.join(os.environ.get("RUNNER_TEMP", "."), "fakedot"); os.makedirs(FAKE, exist_ok=True); open(os.path.join(FAKE, "dot.bat"), "w").write("@ping -n 60 127.0.0.1 >nul\r\n"); os.environ["PATH"] = FAKE + os.pathsep + os.environ["PATH"]
from common_win import *
proj = scratch("w12")
app, w = window()
from PySide6.QtCore import QTimer, Qt
def script():
    yield 9000
    say("start status visible:", w.start_card.status_box.isVisible(), w.start_card.status_label.text())
    focus("start")
    yield ck("w12-00-start")
    say("--- Tab walk of the start card")
    for i in range(10):
        key("Tab"); yield 700; focus(f"Tab {i+1}")
    say("--- Help menu: Alt+H")
    key("alt+h"); yield 1500
    for i in range(8):
        key("Up"); yield 600
    yield ck("w12-01-help")
    key("Escape"); yield 600; key("Escape"); yield 600
    from PySide6.QtGui import QAction
    a = [x for x in w.findChildren(QAction) if x.text().replace("&", "").startswith("About")]
    say("about actions:", [x.text() for x in a])
    QTimer.singleShot(0, a[0].trigger); yield 2500
    focus("about"); say("tops:", [type(t).__name__ + ":" + t.windowTitle() for t in tops()])
    yield ck("w12-02-about")
    for i in range(6):
        key("Tab"); yield 800; focus(f"about Tab {i+1}")
    say("--- read the text by arrows (if focus in text)")
    for i in range(6):
        key("Down"); yield 600
    key("ctrl+End"); yield 1000
    key("Escape"); yield 1500
    say("tops end:", [t.windowTitle() for t in tops()])
run(script, app)
