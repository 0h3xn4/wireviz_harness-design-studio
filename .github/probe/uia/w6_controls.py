# W6: plain Qt controls (no hds code) for the platform notes: closed combo box arrows (P4), empty
# line edits after a combo (P2), a QTableWidget refill (P5), an announcement, a menu item key (P1).
# Then the Types window Section change (A11Y3-03).
from common_win import *
from PySide6.QtWidgets import (QApplication, QDialog, QFormLayout, QLineEdit, QComboBox,
    QTableWidget, QTableWidgetItem, QPushButton, QMenuBar, QVBoxLayout, QLabel)
from PySide6.QtGui import QAccessible, QAccessibleAnnouncementEvent, QAction, QKeySequence
from PySide6.QtCore import Qt, QTimer
proj = scratch("w6")
app, w = window()
A = [["data", "data", "TX+, TX-"], ["can", "CAN bus", "CAN_H, CAN_L"]]
B = [["FM", "flight model harness", "yes"], ["EM", "engineering model", "yes"], ["Bench", "EGSE bench cable", "no"]]
def fill(t, rows):
    t.setRowCount(len(rows))
    for r, row in enumerate(rows):
        for c, text in enumerate(row):
            t.setItem(r, c, QTableWidgetItem(text))
def script():
    yield 1500
    d = QDialog(w); d.setWindowTitle("Plain form"); lay = QVBoxLayout(d)
    mb = QMenuBar(d); m = mb.addMenu("&Plain"); a1 = QAction("&New thing…", d); a1.setShortcut(QKeySequence("Ctrl+Shift+N")); m.addAction(a1)
    lay.setMenuBar(mb)
    f = QFormLayout(); lay.addLayout(f)
    c1 = QComboBox(); c1.addItems(["SAS_OUT", "S1", "S2"]); f.addRow("From connector", c1)
    e1 = QLineEdit(); e1.setPlaceholderText("1-4"); f.addRow("From pins", e1)
    e2 = QLineEdit(); f.addRow("To pins", e2)
    box = QComboBox(); box.addItems(["Interface types", "Harness kinds"]); f.addRow("Section", box)
    t = QTableWidget(0, 3); t.setHorizontalHeaderLabels(["Name", "Text", "Third"]); t.setAccessibleName("Types")
    t.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows); lay.addWidget(t)
    box.currentIndexChanged.connect(lambda i: fill(t, A if i == 0 else B))
    fill(t, A)
    lab = QLabel("result line"); lay.addWidget(lab)
    btn = QPushButton("Announce"); lay.addWidget(btn)
    def ann():
        ev = QAccessibleAnnouncementEvent(lab, "Plain announcement: 3 found")
        ev.setPoliteness(QAccessible.AnnouncementPoliteness.Polite)
        QAccessible.updateAccessibility(ev)
    btn.clicked.connect(ann)
    d.resize(600, 420); d.show(); d.activateWindow(); yield 1500
    c1.setFocus(Qt.FocusReason.TabFocusReason); yield 1000; focus("combo")
    for k in ["Down", "Down", "Up"]:
        key(k); yield 900; focus(f"closed combo {k}")
    key("alt+Down"); yield 900; focus("combo open")
    key("Down"); yield 800; key("Return"); yield 800; focus("combo picked")
    for i in range(3):
        key("Tab"); yield 800; focus(f"form Tab {i+1}")
    yield ck("w6-00-plain-form")
    t.setFocus(Qt.FocusReason.TabFocusReason); t.selectRow(0); yield 1000; focus("plain table A")
    box.setFocus(Qt.FocusReason.BacktabFocusReason); yield 800
    key("Down"); yield 1200; say("rows now:", t.rowCount(), t.item(0, 0).text())
    key("Tab"); yield 1200; focus("plain table B")
    key("Down"); yield 900; key("Up"); yield 900; focus("plain B Up")
    yield ck("w6-01-plain-refill")
    btn.setFocus(); yield 600; key("space"); yield 1500
    key("alt"); yield 800; key("Down"); yield 1000; focus("plain menu")
    yield ck("w6-02-plain-menu")
    key("Escape"); yield 500; key("Escape"); yield 500
    d.close(); yield 800
    w.open_project(proj); yield 2500
    w.activateWindow(); key("ctrl+1"); yield 1000
    QTimer.singleShot(0, act(w, "Types of the project…").trigger); yield 3000
    td = [x for x in tops() if x is not w][-1]
    sec = getattr(td, "section", None); say("types window:", type(td).__name__, sec)
    if sec is not None:
        sec.setFocus(Qt.FocusReason.TabFocusReason); yield 1000; focus("types section")
        for k in ["Down", "Down"]:
            key(k); yield 1200; focus(k)
        key("Tab"); yield 1500; focus("types table")
        key("Down"); yield 1000; key("Up"); yield 1000; focus("types Up")
        yield ck("w6-03-types")
run(script, app)
