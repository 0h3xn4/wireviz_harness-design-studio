# W9 (R162, Graphviz on the runner): the Preview (Ctrl+5) while it draws and when drawn; Export…
# run to the end (Export button by Space); File > Project report… written (the save dialog
# takes the default name with Enter).
from common_win import *
proj = scratch("w9")
app, w = window()
from PySide6.QtWidgets import QPushButton
from PySide6.QtCore import Qt, QTimer
def script():
    yield 1500
    w.open_project(proj); yield 2000
    w.open_file(proj / "W201.yml"); yield 3000
    w.activateWindow(); key("ctrl+2"); yield 1000
    key("ctrl+5"); yield 600; focus("ctrl+5 at once")
    yield 6000; focus("ctrl+5 after 6 s")
    key("Tab"); yield 800; focus("preview Tab")
    key("shift+Tab"); yield 800; focus("preview shift+Tab")
    yield ck("w9-00-preview")
    key("ctrl+2"); yield 800
    QTimer.singleShot(0, act(w, "Export…").trigger); yield 2500; focus("export open")
    d = [t for t in tops() if t is not w][-1]
    eb = getattr(d, "export_button", None); say("export button:", eb)
    if eb is not None:
        eb.setFocus(Qt.FocusReason.TabFocusReason); yield 800; focus("export button")
        key("space"); yield 25000; focus("export done")
        say("status:", w.statusBar().currentMessage()[:300])
        yield ck("w9-01-export-done")
        for i in range(3):
            key("Tab"); yield 700; focus(f"after export Tab {i+1}")
    key("Escape"); yield 1500
    QTimer.singleShot(0, act(w, "Project report…").trigger); yield 3000; focus("report open")
    d = [t for t in tops() if t is not w][-1]
    say("report window:", type(d).__name__, d.windowTitle())
    for i in range(6):
        key("Tab"); yield 600; focus(f"report Tab {i+1}")
    wb = getattr(d, "write_button", None)
    if wb is not None:
        wb.setFocus(Qt.FocusReason.TabFocusReason); yield 800; focus("write button")
        key("space"); yield 4000; focus("save dialog?")
        yield ck("w9-02-save-dialog")
        key("Return"); yield 20000; focus("report done")
        say("status:", w.statusBar().currentMessage()[:300])
        yield ck("w9-03-report-done")
    key("Escape"); yield 1200; focus("after Esc")
run(script, app)
