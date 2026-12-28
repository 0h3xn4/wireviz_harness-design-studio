# P30 (A11Y4, R239): Propose harnesses by keyboard with Orca: rank goals, Up/Down, Save for team,
# Change…, Compare… and its window. Data: flatsat without its harness files (fictitious).
from common_win import *
proj = scratch("w10")
for p in list(proj.glob("W*.yml")) + list(proj.glob("W*.meta.yaml")):
    p.unlink()
app, w = window()
from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import QListWidget, QDialog
def dlg(name):
    for t in tops():
        if t.objectName() == name:
            return t
def goals(D):
    g = D.findChild(QListWidget, "propose_goals")
    return [(g.item(i).text(), g.item(i).checkState() == Qt.CheckState.Checked) for i in range(g.count())], g.currentRow()
def script():
    yield 1500
    ed = w.show_block_diagram(proj); yield 3000
    w.activateWindow(); yield 800
    QTimer.singleShot(0, ed.actions_["propose_harnesses"].trigger); yield 5000
    D = dlg("block_propose_harnesses"); say("window:", D.windowTitle()); focus("open")
    say("goals", goals(D))
    yield ck("w10-00-open")
    say("--- arrows in the goal list")
    for i in range(5):
        key("Down"); yield 900; say("  cur", goals(D)[1])
    say("--- space: untick current (row 4)")
    key("space"); yield 1500; say("goals", goals(D))
    key("Up"); yield 900
    say("--- space: tick? toggles row 3")
    key("space"); yield 1500; say("goals", goals(D))
    say("--- Ctrl+Up moves the current goal up")
    key("ctrl+Up"); yield 1500; say("goals", goals(D))
    key("ctrl+Up"); yield 1500; say("goals", goals(D))
    yield ck("w10-01-moved")
    say("--- Tab walk through the window")
    for i in range(18):
        key("Tab"); yield 800; focus(f"Tab {i+1}")
    yield ck("w10-02-walked")
    say("--- Save for team (Alt+T)")
    key("alt+t"); yield 2500; focus("after alt+t")
    say("tops:", [f"{type(t).__name__}:{t.windowTitle()}" for t in tops()])
    yield ck("w10-03-team-question")
    key("Tab"); yield 800; focus("q tab")
    key("Escape"); yield 1500; focus("after escape question")
    say("team note:", D.team_note.text())
    say("--- Compare… via focus + space")
    D.compare.setFocus(Qt.FocusReason.TabFocusReason); yield 800; focus("compare btn")
    key("space"); yield 6000
    C = dlg("propose_compare"); say("compare:", C.windowTitle() if C else None); focus("compare open")
    if C:
        t = C.table
        say("  compare cells:", [[t.item(r, c).text() if t.item(r, c) else "" for c in range(t.columnCount())] for r in range(t.rowCount())])
        say("  vheads:", [t.verticalHeaderItem(r).text() for r in range(t.rowCount())])
        yield ck("w10-04-compare")
        for k in ("Down", "Down", "Right", "Down", "Right"):
            key(k); yield 900; say("  cell", t.currentRow(), t.currentColumn())
        for i in range(6):
            key("Tab"); yield 800; focus(f"cmp Tab {i+1}")
        key("Escape"); yield 1500
    focus("back")
    say("other compare text:", D.others.text(), "|", D.score.text(), "|", D.working.text())
    say("--- Change… on row 1")
    D.table.setFocus(Qt.FocusReason.TabFocusReason); D.table.selectRow(0); yield 1200; focus("table")
    key("Down"); yield 900; key("Right"); yield 900; key("Right"); yield 900
    D.change.setFocus(Qt.FocusReason.TabFocusReason); yield 600
    key("space"); yield 1800; focus("change menu")
    for i in range(4):
        key("Down"); yield 700
    yield ck("w10-05-change-menu")
    key("Escape"); yield 1000; key("Escape"); yield 1500
    say("tops end:", [t.windowTitle() for t in tops()])
    say("=== PART 2: ticked goal moves, harness row tick, Create button name")
    QTimer.singleShot(0, ed.actions_["propose_harnesses"].trigger); yield 5000
    D = dlg("block_propose_harnesses"); focus("open2"); say("goals", goals(D))
    key("ctrl+Down"); yield 2000; say("goals", goals(D)); focus("after ctrl+down")
    key("ctrl+Down"); yield 2000; say("goals", goals(D))
    key("Tab"); yield 700; key("Tab"); yield 900; focus("down btn")
    key("space"); yield 2000; say("goals", goals(D))
    key("shift+Tab"); yield 700; key("shift+Tab"); yield 1200; focus("back in list")
    D.table.setFocus(Qt.FocusReason.TabFocusReason); yield 1200
    D.table.setCurrentCell(0, 0); yield 900; focus("table")
    key("space"); yield 1500
    say("harness-1 checked:", D.table.item(0, 0).checkState(), "ok text:", D.ok.text(), "ok name:", D.ok.accessibleName())
    key("space"); yield 1500
    for i in range(6):
        key("Tab"); yield 800; focus(f"p2 Tab {i+1}")
    yield ck("w10-06-part2")
    key("Escape"); yield 1500
    say("tops end2:", [t.windowTitle() for t in tops()])
run(script, app)
