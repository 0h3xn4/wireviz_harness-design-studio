# W23 (R-A11Y-112, PR 846): Tab into lists with a current row that is not the first: does NVDA read
# the current row, and only once? Check findings, manual contents, Types table, Parts table,
# Wires sheet, Library entries.
from common_win import *
proj = scratch("w23")
app, w = window()
from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import QTableView, QTreeWidget, QWidget
def prev_focusable(v):
    p = v.previousInFocusChain()
    for _ in range(400):
        if p is not v and not v.isAncestorOf(p) and p.isVisible() and p.isEnabled() and (p.focusPolicy() & Qt.FocusPolicy.TabFocus) and p.window() is v.window():
            return p
        p = p.previousInFocusChain()
def text_of(m, idx):
    return " | ".join(str(m.index(idx.row(), c, idx.parent()).data() or "") for c in range(min(3, m.columnCount(idx.parent()))))
def tab_into(tag, v, row=2, child=False):
    m = v.model()
    if m is None or m.rowCount() == 0:
        say(f"[{tag}] EMPTY"); return
    parent = v.rootIndex()
    if child:
        for r in range(m.rowCount()):
            if m.rowCount(m.index(r, 0)) > 0:
                parent = m.index(r, 0); v.expand(parent); break
    idx = m.index(min(row, m.rowCount(parent) - 1), 0, parent)
    v.setCurrentIndex(idx)
    p = prev_focusable(v)
    say(f"[{tag}] current=({text_of(m, idx)}) first=({text_of(m, m.index(0, 0))}) prev={type(p).__name__ if p else None}")
    if p is None: return
    v.window().activateWindow(); yield 500
    p.setFocus(Qt.FocusReason.TabFocusReason); yield 1500
    say(f"[{tag}] ---- Tab"); key("Tab"); yield 2500
    f = focus(tag); say(f"[{tag}] on view: {f is v}")
def top():
    return [t for t in tops() if t is not w][-1]
def script():
    yield 1500
    w.open_project(proj); yield 2500
    w.open_file(proj / "W201.yml"); yield 3000
    w.activateWindow(); yield 500
    QTimer.singleShot(0, act(w, "Check ECSS rules").trigger); yield 4000
    d = top(); yield from tab_into("check", d.tree, child=True); d.close(); yield 1500
    QTimer.singleShot(0, act(w, "User manual").trigger); yield 3000
    d = top(); yield from tab_into("manual", d.contents, row=3); d.close(); yield 1500
    QTimer.singleShot(0, act(w, "Types of the project…").trigger); yield 3000
    d = top(); yield from tab_into("types", d.table); d.close(); yield 1500
    QTimer.singleShot(0, act(w, "Parts of the project…").trigger); yield 3000
    d = top(); yield from tab_into("parts", d.table); d.close(); yield 1500
    QTimer.singleShot(0, act(w, "Connector library…").trigger); yield 3000
    d = top(); yield from tab_into("library", d.entries, row=3); d.close(); yield 1500
    w.activateWindow(); key("ctrl+3"); yield 1500
    wv = [v for v in w.findChildren(QTableView) if v.isVisible() and "wires" in type(v).__module__]
    if wv: yield from tab_into("wires", wv[0], row=3)
    yield ck("w23-end")
run(script, app)
