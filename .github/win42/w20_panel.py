# R246 (WIN42): the Propose harnesses PANEL of the published 6.42.0 by keyboard with NVDA:
# open (what NVDA says last, A11Y4-10), the side panel name (PROP6-07), goals, Tab walk, the
# box connector choices by keyboard and their names, Change..., Compare..., Esc to the canvas,
# the menu command again, Create (Alt+C), Export... (Alt+X; the save dialog is answered by
# the probe), Close (Alt+O). Data: the flatsat example without its harness files (fictitious).
from common_win import *

proj = scratch("w20")
for p in list(proj.glob("W*.yml")) + list(proj.glob("W*.meta.yaml")):
    p.unlink()
app, w = window()
w.showMaximized()
from PySide6.QtCore import QTimer, Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QComboBox  # noqa: E402


def goals(P):
    g = P.goals
    return [(g.item(i).text()[:40], g.item(i).checkState() == Qt.CheckState.Checked) for i in range(g.count())], g.currentRow()


def boxes(P):
    out = []
    for r in range(P.asks.rowCount()):
        c = P.asks.cellWidget(r, 2)
        if isinstance(c, QComboBox):
            out.append((r, c.accessibleName(), c.currentText()[:60], c.count()))
    return out


def files():
    return sorted(p.name for p in proj.glob("W*.yml"))


def boxes_up():
    return [f"{type(t).__name__}:{t.windowTitle()}" for t in tops() if t is not w]


def script():
    yield 1500
    ed = w.show_block_diagram(proj)
    yield 5000
    w.activateWindow()
    yield 800
    say("side name before:", ed.side.accessibleName())
    focus("before open")
    say("--- open by the menu: Alt + Diagram menu letter, then the item (keyboard)")
    act_ = ed.actions_["propose_harnesses"]
    say("action text:", act_.text(), "shortcut:", act_.shortcut().toString())
    QTimer.singleShot(0, act_.trigger)
    yield 6000
    P = ed.proposal_panel
    say("panel:", P is not None)
    if P is None:
        return
    focus("open")
    say("side name:", ed.side.accessibleName(), "| heading:", P.heading.text(), "| panel name:", P.accessibleName())
    say("goals", goals(P))
    say("asks visible:", P.asks_box.isVisible(), "rows:", P.asks.rowCount(), "boxes:", boxes(P))
    say("table rows:", P.table.rowCount(), "create:", P.ok.text(), P.ok.isEnabled(), "export enabled:", P.export_button.isEnabled())
    yield ck("w20-00-open")
    say("--- arrows and a tick in the goal list, Ctrl+Up")
    for i in range(3):
        key("Down"); yield 900
    key("space"); yield 1500
    key("space"); yield 1500
    key("ctrl+Up"); yield 1500
    say("goals", goals(P))
    yield ck("w20-01-goals")
    say("--- Tab walk through the panel")
    for i in range(24):
        key("Tab"); yield 700
        focus(f"Tab {i + 1}")
    yield ck("w20-02-walked")
    say("--- the box connector choices by keyboard")
    bx = boxes(P)
    if bx:
        first = P.asks.cellWidget(bx[0][0], 2)
        P.asks.setCurrentCell(0, 0); P.asks.setFocus(Qt.FocusReason.TabFocusReason); yield 800; focus("asks table")
        if not first.hasFocus():
            first.setFocus(Qt.FocusReason.TabFocusReason); yield 800
        focus("first box")
        say("first box has focus:", first.hasFocus())
        key("alt+Down"); yield 1500
        focus("list open")
        yield ck("w20-03-box-open")
        key("Down"); yield 800; key("Return"); yield 2500
        focus("after choice")
        say("boxes after choice:", boxes(P), "ports:", dict(P.ports))
        yield ck("w20-04-box-chosen")
    else:
        say("no box connector to choose in this proposal")
    say("--- Change... on the first proposal row")
    P.table.setFocus(Qt.FocusReason.TabFocusReason); P.table.setCurrentCell(0, 1); yield 1200; focus("table")
    P.change.setFocus(Qt.FocusReason.TabFocusReason); yield 700
    key("space"); yield 1800; focus("change menu")
    for i in range(3):
        key("Down"); yield 700
    yield ck("w20-05-change-menu")
    key("Escape"); yield 1200; focus("after menu escape")
    say("--- Compare...")
    P.compare.setFocus(Qt.FocusReason.TabFocusReason); yield 700
    key("space"); yield 7000
    focus("compare open"); say("tops:", boxes_up())
    yield ck("w20-06-compare")
    key("Escape"); yield 1500; focus("after compare escape")
    w.activateWindow(); yield 500
    say("--- Esc in the panel: back to the canvas, the panel stays")
    P.goals.setFocus(Qt.FocusReason.TabFocusReason); yield 700
    key("Escape"); yield 1500
    focus("after Esc"); say("panel shown:", ed.side.currentWidget() is P, "side name:", ed.side.accessibleName())
    yield ck("w20-07-esc")
    say("--- the menu command again: focus in the goals")
    QTimer.singleShot(0, act_.trigger); yield 2500
    focus("menu again"); say("same panel:", ed.proposal_panel is P)
    yield ck("w20-08-again")
    say("--- Create (Alt+C)")
    if QApplication.focusWidget() is None:
        say("  (no focus after the menu command: the goals get it for Alt+C)")
        P.goals.setFocus(Qt.FocusReason.OtherFocusReason); yield 600
    before = files()
    key("alt+c"); yield 5000
    focus("after create"); say("tops:", boxes_up())
    if boxes_up():
        yield ck("w20-09a-create-question")
        key("Return"); yield 4000; focus("after Enter on the question")
    say("files before:", before, "after:", files())
    say("kept line:", P.kept.text()[:300], "| create:", P.ok.text(), P.ok.isEnabled())
    yield ck("w20-09-created")
    say("--- Export... (Alt+X), the save dialog answered with proposal-r246.txt")
    target = proj / "proposal-r246.txt"
    P.ask_path = lambda: target
    P.goals.setFocus(Qt.FocusReason.TabFocusReason); yield 600
    key("alt+x"); yield 4000
    focus("after export"); say("tops:", boxes_up())
    say("export file:", target.exists(), target.stat().st_size if target.exists() else 0)
    if target.exists():
        say("export head:", target.read_text(encoding="utf-8").splitlines()[:4])
    yield ck("w20-10-exported")
    say("--- Close (Alt+O)")
    key("alt+o"); yield 2500
    focus("after close"); say("panel:", ed.proposal_panel is not None, "side name:", ed.side.accessibleName())
    yield ck("w20-11-closed")


run(script, app)
