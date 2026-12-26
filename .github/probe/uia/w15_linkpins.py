# W15 (R205): Pins of a link (R202, PR 836) and its typed count (R203, PR 837) with NVDA: the
# window, rows with Up/Down, a burst of keys, slow keys, no match, Tab walk, Enter, Esc.
from common_win import *
proj = scratch("w15")
app, w = window()
from PySide6.QtCore import QTimer
def script():
    yield 1500
    w.open_project(proj); yield 2500
    w.activateWindow(); key("ctrl+1"); yield 1500
    ed = w.system.editor
    QTimer.singleShot(0, lambda: ed.show_link_pins("IF-8")); yield 3000
    say("tops:", [f"{type(t).__name__}:{t.windowTitle()}" for t in tops()]); focus("link pins window")
    pw = ed.link_window
    say("head:", pw.head.text()[:300])
    yield ck("w15-00-window")
    for k in ["Down", "Down", "Down", "Up"]:
        key(k); yield 1200; focus(k)
    say("BURST typ TX+ (SendInput, ~10 ms)"); typ("TX+"); yield 2500; focus("after burst TX+")
    say("  rows shown:", len(pw.rows_shown()))
    key("ctrl+a", "backspace"); yield 1500; focus("cleared")
    say("SLOW G, N, D (500 ms apart)")
    for ch in "GND":
        typ(ch); yield 500
    yield 2000; focus("after slow GND"); say("  rows shown:", len(pw.rows_shown()))
    key("ctrl+a", "backspace"); yield 1200
    say("NO MATCH typ zzz"); typ("zzz"); yield 2500; focus("after zzz"); say("  note:", pw.note.text()[:200])
    key("ctrl+a", "backspace"); yield 1200
    say("ESC RIGHT AFTER TYPING (count waits 150 ms)"); typ("RX"); key("escape"); yield 2500; focus("after RX+Esc")
    QTimer.singleShot(0, lambda: ed.show_link_pins("IF-12")); yield 3000; focus("IF-12 window")
    say("head:", ed.link_window.head.text()[:300])
    for k in ["Down", "Down"]:
        key(k); yield 1200; focus(k)
    yield ck("w15-01-if12")
    for i in range(6):
        key("Tab"); yield 800; focus(f"Tab {i+1}")
    ed.link_window.text.setFocus(); yield 600
    key("Down"); yield 900; key("Return"); yield 3500; focus("after Enter (harness opened?)")
    say("status:", w.statusBar().currentMessage()[:200])
    say("tops:", [f"{type(t).__name__}:{t.windowTitle()}" for t in tops()])
    yield ck("w15-02-opened")
run(script, app)
