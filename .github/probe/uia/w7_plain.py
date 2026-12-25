# W7: plain Qt controls, no hds code at all, for the Windows platform questions of R149:
# (a) a focused widget whose accessible description changes (DescriptionChanged), one whose name
# changes (NameChanged), one that announces; (b) F10 and a submenu item with a mnemonic only;
# (c) a dialog opened while the tab bar of the main window has the focus; (d) a dialog with a
# description and nested row widgets: is the dialog said again on Tab?
import common_win as cw
from common_win import ck, focus, key, run, say
from PySide6.QtCore import Qt
from PySide6.QtGui import (QAccessible, QAccessibleAnnouncementEvent, QAccessibleEvent, QAction,
                           QKeySequence, QShortcut)
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QFormLayout,
                               QHBoxLayout, QLabel, QLineEdit, QMainWindow, QPushButton,
                               QTabWidget, QVBoxLayout, QWidget)

app = QApplication([])
app.setApplicationName("Plain Qt")


class Walker(QWidget):
    """Arrows change which of 5 items is current; `how` says it: description, name, announce."""

    def __init__(self, name, how):
        super().__init__()
        self.how, self.i = how, 0
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName(name)
        self.setAccessibleDescription("5 items. The arrow keys walk them.")
        self.setMinimumHeight(40)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key.Key_Right, Qt.Key.Key_Down):
            self.i = self.i % 5 + 1
            text = f"Item {self.i} (of 5)"
            if self.how == "description":
                self.setAccessibleDescription(text)
                QAccessible.updateAccessibility(QAccessibleEvent(self, QAccessible.Event.DescriptionChanged))
            elif self.how == "name":
                self.setAccessibleName(f"{self.how} walker: {text}")
                QAccessible.updateAccessibility(QAccessibleEvent(self, QAccessible.Event.NameChanged))
            else:
                ev = QAccessibleAnnouncementEvent(self, text)
                ev.setPoliteness(QAccessible.AnnouncementPoliteness.Polite)
                QAccessible.updateAccessibility(ev)
            say(f"  {self.how} walker -> {text}")
            return
        super().keyPressEvent(e)


w = QMainWindow()
w.setWindowTitle("Plain main window")
m = w.menuBar().addMenu("&File")
m.addAction(QAction("&New", w))
m.addAction(QAction("&Open", w))
rec = m.addMenu("Open &recent")
rec.addAction(QAction("&1 first.yml", w))
rec.addAction(QAction("&2 second.yml", w))
tabs = QTabWidget()
page = QWidget()
lay = QVBoxLayout(page)
walkers = [Walker("description walker", "description"), Walker("name walker", "name"),
           Walker("announce walker", "announce")]
for x in walkers:
    lay.addWidget(x)
tabs.addTab(page, "First")
tabs.addTab(QLabel("second page"), "Second")
w.setCentralWidget(tabs)


def make_dialog():
    d = QDialog(w)
    d.setWindowTitle("Plain dialog")
    d.setAccessibleDescription("A long introduction of this dialog: it says what the dialog does "
                               "and how the fields work, in two or three sentences.")
    v = QVBoxLayout(d)
    v.addWidget(QLabel("A long introduction of this dialog (shown)."))
    f = QFormLayout()
    v.addLayout(f)
    f.addRow("Folder", row := QWidget())
    h = QHBoxLayout(row)
    h.setContentsMargins(0, 0, 0, 0)
    e = QLineEdit("C:/work")
    h.addWidget(e)
    b = QPushButton("Choose")
    h.addWidget(b)
    c = QComboBox()
    c.addItems(["A3", "A4"])
    f.addRow("Paper", c)
    f.addRow("Pins", QLineEdit())
    f.addRow(QCheckBox("Also a PDF"))
    v.addWidget(QPushButton("Close"))
    d.resize(420, 300)
    d.show()
    d.activateWindow()
    e.setFocus()
    say("plain dialog shown")
    return d


QShortcut(QKeySequence("Ctrl+D"), w, make_dialog)
w.resize(700, 500)
w.show()
w.activateWindow()
cw._main = w


def script():
    yield 1500
    walkers[0].setFocus(Qt.FocusReason.TabFocusReason); yield 1200; focus("description walker")
    for _ in range(3):
        key("Right"); yield 900
    walkers[1].setFocus(Qt.FocusReason.TabFocusReason); yield 1200; focus("name walker")
    for _ in range(3):
        key("Right"); yield 900
    walkers[2].setFocus(Qt.FocusReason.TabFocusReason); yield 1200; focus("announce walker")
    for _ in range(3):
        key("Right"); yield 900
    yield ck("w7-00-walkers")
    key("f10"); yield 1000; focus("F10")
    key("Down"); yield 1000; focus("F10 Down")
    key("Escape"); yield 500; key("Escape"); yield 600
    key("alt"); yield 900; key("Down"); yield 900
    for k in ["Down", "Down", "Right"]:
        key(k); yield 900; focus(k)
    yield ck("w7-01-submenu")
    key("Escape"); yield 500; key("Escape"); yield 500; key("Escape"); yield 800
    tabs.tabBar().setFocus(Qt.FocusReason.TabFocusReason); yield 1200; focus("tab bar")
    key("ctrl+d"); yield 2000; focus("dialog")
    for i in range(8):
        key("Tab"); yield 800; focus(f"dialog Tab {i + 1}")
    yield ck("w7-02-dialog")
    key("Escape"); yield 1200; focus("after Esc")


run(script, app)
