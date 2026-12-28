# R252 (W422): CHKK-03 on the published 6.42.2 wheel with NVDA: a wire end moved by keyboard on
# the Wires tab onto another pin of a LIBRARY connector (W203 W1:2 To PCDU_J8:3 -> PCDU_J8:2;
# PCDU_J8 has library PCDU:J8): the question "Move the pin data too?", which button is the
# default and what NVDA says, then Enter. Data: the flatsat example (fictitious).
from common_win import *

proj = scratch("w31")
app, w = window()
w.showMaximized()
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QPushButton  # noqa: E402


def pins():
    d = w.store.doc
    return {k: v.to_dict().get("role") for k, v in d.meta.pins.get("PCDU_J8", {}).items()}


def box_state():
    for t in tops():
        if t is w:
            continue
        bs = [b for b in t.findChildren(QPushButton) if b.isVisible()]
        say("  box:", type(t).__name__, repr(t.windowTitle()),
            [(b.text(), "DEFAULT" if b.isDefault() else "", "FOCUS" if b.hasFocus() else "") for b in bs])


def script():
    yield 1500
    ok = w.open_file(proj / "W203.yml"); yield 3000
    say("opened:", ok, w.windowTitle())
    say("meta library of PCDU_J8:", getattr(w.store.doc.meta.connectors.get("PCDU_J8"), "library", None))
    say("pin data PCDU_J8 before:", pins())
    wt = w.wires
    w.tabs.setCurrentWidget(wt); yield 1500
    m = wt.model
    target = None
    for r in range(m.rowCount()):
        cells = [m.index(r, c).data() for c in range(3)]
        if str(cells[1]).startswith("PCDU_J8:3"):
            target = r
            say("row", r, cells)
    if target is None:
        say("NO ROW W1:2 -> PCDU_J8:3"); return
    wt.view.setFocus(Qt.FocusReason.TabFocusReason)
    wt.view.setCurrentIndex(m.index(target, 1)); yield 1000
    focus("To cell")
    key("f2"); yield 700
    key("ctrl+a"); yield 300
    typ("PCDU_J8:2"); yield 800
    key("Return"); yield 3000
    focus("question"); box_state()
    yield ck("w31-00-question")
    key("Return"); yield 2500
    focus("after Enter"); say("tops:", [t.windowTitle() for t in tops() if t is not w])
    say("pin data PCDU_J8 after Enter:", pins())
    say("status:", w.statusBar().currentMessage()[:200])
    say("row To now:", m.index(target, 1).data())
    yield ck("w31-01-after")


run(script, app)
