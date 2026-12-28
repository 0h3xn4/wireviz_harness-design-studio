# R252 (W422): WIN42-01 on the published 6.42.2 wheel with NVDA: the box connector choices of the
# Propose harnesses panel by keyboard (Alt+Down, Down, Enter; then Down on the closed combo; then
# Tab to the next one), where the focus goes and whether a Kind of harness changed.
# Data: the flatsat example without its harness files (fictitious).
from common_win import *

proj = scratch("w30")
for p in list(proj.glob("W*.yml")) + list(proj.glob("W*.meta.yaml")):
    p.unlink()
app, w = window()
w.showMaximized()
from PySide6.QtCore import QTimer, Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QComboBox  # noqa: E402


def boxes(P):
    out = []
    for r in range(P.asks.rowCount()):
        c = P.asks.cellWidget(r, 2)
        if isinstance(c, QComboBox):
            out.append((r, c.accessibleName(), c.currentText()[:50]))
    return out


def kinds(P):
    out = []
    for r in range(P.table.rowCount()):
        c = P.table.cellWidget(r, P.COL_KIND)
        if isinstance(c, QComboBox):
            out.append(c.currentText())
    return out


def where(P, tag):
    f = focus(tag)
    owner = None
    for r in range(P.asks.rowCount()):
        if P.asks.cellWidget(r, 2) is f:
            owner = f"asks row {r}"
    for r in range(P.table.rowCount()):
        if P.table.cellWidget(r, P.COL_KIND) is f:
            owner = f"KIND row {r}"
    say(f"  FOCUS OWNER {tag}: {owner}")
    return owner


def script():
    yield 1500
    ed = w.show_block_diagram(proj)
    yield 5000
    w.activateWindow()
    yield 800
    QTimer.singleShot(0, ed.actions_["propose_harnesses"].trigger)
    yield 6000
    P = ed.proposal_panel
    say("panel:", P is not None)
    if P is None:
        return
    b0, k0 = boxes(P), kinds(P)
    say("boxes:", b0)
    say("kinds:", k0)
    if not b0:
        say("no box connector to choose")
        return
    first = P.asks.cellWidget(b0[0][0], 2)
    P.asks.setCurrentCell(b0[0][0], 2)
    first.setFocus(Qt.FocusReason.TabFocusReason); yield 1000
    where(P, "first box")
    yield ck("w30-00-first")
    say("--- 1. Alt+Down, Down, Enter on the first box")
    key("alt+Down"); yield 1500
    key("Down"); yield 800
    key("Return"); yield 3000
    o1 = where(P, "after choice 1")
    say("boxes:", boxes(P)); say("kinds:", kinds(P)); say("ports:", dict(P.ports))
    yield ck("w30-01-chosen")
    say("--- 2. Down on the closed combo (changes the choice where the focus is)")
    b1, k1 = boxes(P), kinds(P)
    key("Down"); yield 3000
    o2 = where(P, "after Down")
    b2, k2 = boxes(P), kinds(P)
    say("boxes:", b2); say("kinds:", k2)
    say("RESULT kinds changed by Down:", [(i, a, b) for i, (a, b) in enumerate(zip(k1, k2)) if a != b])
    say("RESULT boxes changed by Down:", [(a, b) for a, b in zip(b1, b2) if a != b])
    yield ck("w30-02-down")
    say("--- 3. Tab to the next control, then a choice there if it is a box")
    key("Tab"); yield 1200
    o3 = where(P, "after Tab")
    f = QApplication.focusWidget()
    if o3 and o3.startswith("asks"):
        key("alt+Down"); yield 1500
        key("Down"); yield 800
        key("Return"); yield 3000
        o4 = where(P, "after choice 3")
        say("boxes:", boxes(P)); say("kinds:", kinds(P))
    else:
        o4 = None
        say("  Tab went to", type(f).__name__ if f else None, f.accessibleName() if f else "")
    yield ck("w30-03-next")
    say("RESULT focus owners:", o1, o2, o3, o4)
    say("RESULT kinds start vs end:", k0, kinds(P))


run(script, app)
