# W20 (R206 re-check): Pins of a link after PR 845/846 with NVDA: head and hint not read again on
# Tab (A11Y-106), the filter that matched nothing cleared (A11Y-109), Tab into the list reads the
# current row once (R-A11Y-111/112), Enter names the wire (A11Y-108); Pins of a device Tab walk.
from common_win import *
proj = scratch("w20")
app, w = window()
from PySide6.QtCore import QTimer
def script():
    yield 1500
    w.open_project(proj); yield 2500
    w.activateWindow(); key("ctrl+1"); yield 1500
    ed = w.system.editor
    QTimer.singleShot(0, lambda: ed.show_link_pins("IF-8")); yield 3000
    pw = ed.link_window; focus("link pins window"); say("head:", pw.head.text()[:200])
    for k in ["Down", "Down", "Down"]:
        key(k); yield 1200; focus(k)
    say("current row:", pw.current_row())
    yield ck("w20-00-window")
    say("TAB WALK (current row 3 of the list)")
    for i in range(8):
        key("Tab"); yield 1000; f = focus(f"Tab {i+1}")
        if f is pw.list: say("  LIST current:", pw.list.currentItem().text(0) if pw.list.currentItem() else None)
    say("SHIFT+TAB back into the list")
    pw.open_button.setFocus(); yield 800
    for i in range(3):
        key("shift+Tab"); yield 1000; focus(f"shift+Tab {i+1}")
    pw.text.setFocus(); yield 800
    say("NO MATCH typ zzz"); typ("zzz"); yield 2500; focus("after zzz"); say("  note:", pw.note.text()[:120])
    say("CLEAR (hint must not be said again)"); key("ctrl+a", "backspace"); yield 2500; focus("cleared")
    say("ENTER on row 2"); key("Down"); yield 900; key("Down"); yield 900; key("Return"); yield 3500
    focus("after Enter"); say("status:", w.statusBar().currentMessage()[:200])
    yield ck("w20-01-opened")
    w.activateWindow(); key("ctrl+1"); yield 1500
    QTimer.singleShot(0, lambda: ed.show_device_pins("OBC")); yield 3000
    dw = ed.pins_window; focus("device pins window"); say("head:", dw.head.text()[:200] if hasattr(dw, "head") else "")
    for k in ["Down", "Down"]:
        key(k); yield 1000
    say("DEVICE TAB WALK")
    for i in range(6):
        key("Tab"); yield 1000; focus(f"dev Tab {i+1}")
    yield ck("w20-02-device")
    key("escape"); yield 1000
run(script, app)
