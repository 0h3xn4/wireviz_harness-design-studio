# P32 (A11Y4): Types window: the interface types table with Category, the entry form's Category
# field (completer, note under it for an unknown word), Save for team question if any.
from common_win import *
proj = scratch("w11")
app, w = window()
from PySide6.QtWidgets import QApplication, QLineEdit, QLabel
from PySide6.QtGui import QAction
from PySide6.QtCore import QTimer, Qt
def act(text):
    for a in w.findChildren(QAction):
        if a.text().replace("&", "").split("\t")[0] == text:
            return a
def script():
    yield 1500
    w.open_project(proj); yield 2500
    w.activateWindow(); key("ctrl+1"); yield 1200
    QTimer.singleShot(0, act("Types of the project…").trigger); yield 3000
    d = [t for t in tops() if t is not w][-1]; say("window:", d.windowTitle()); focus("open")
    idx = d.section.findData("interface_types")
    d.section.setFocus(Qt.FocusReason.TabFocusReason); yield 600
    d.section.setCurrentIndex(idx); yield 1500
    d.table.setFocus(Qt.FocusReason.TabFocusReason); d.table.setCurrentCell(0, 0); yield 1500; focus("table")
    heads = [d.table.horizontalHeaderItem(c).text() for c in range(d.table.columnCount())]; say("heads", heads)
    for r in range(min(4, d.table.rowCount())):
        say("  row", r, [d.table.item(r, c).text() if d.table.item(r, c) else "" for c in range(d.table.columnCount())])
    col = heads.index("Category, lines, shield") if "Category, lines, shield" in heads else 0
    say("--- Right to the Category column", col)
    for i in range(col):
        key("Right"); yield 700
    key("Down"); yield 1000; key("Down"); yield 1000
    yield ck("w11-00-table")
    d.table.setCurrentCell(0, 0); yield 500
    d.edit_button.setFocus(Qt.FocusReason.TabFocusReason); yield 600
    key("space"); yield 2500; focus("entry open")
    e = [t for t in tops() if t is not w and t is not d]
    say("tops:", [t.windowTitle() for t in tops()])
    yield ck("w11-01-entry")
    for i in range(14):
        key("Tab"); yield 650
        f = focus(f"entry Tab {i+1}")
        if f is not None and f.objectName() == "" and isinstance(f, QLineEdit) and "Category" in f.accessibleName():
            break
    E = QApplication.activeWindow()
    cat = E.findChild(QLineEdit, "types_category") or getattr(E, "category_field", None)
    say("category field:", cat, cat.accessibleName() if cat else None, cat.placeholderText() if cat else None)
    if cat is not None:
        cat.setFocus(Qt.FocusReason.TabFocusReason); yield 1200; focus("category")
        key("ctrl+a"); yield 400; key("BackSpace"); yield 600
        typ("sgnal"); yield 2500
        note = E.findChild(QLabel, "types_category_note")
        say("note:", note.isVisible(), note.text()); say("desc:", cat.accessibleDescription())
        yield ck("w11-02-typo")
        key("Tab"); yield 900; focus("after category"); key("shift+Tab"); yield 1200; focus("back on category")
        key("ctrl+a"); yield 300; key("BackSpace"); yield 600; typ("po"); yield 2000; focus("completer")
        say("tops:", [type(t).__name__ + ":" + t.windowTitle() for t in tops()])
        key("Down"); yield 900; key("Down"); yield 900; key("Escape"); yield 900
    key("Escape"); yield 1200; key("Escape"); yield 1200
    say("tops end:", [t.windowTitle() for t in tops()])
run(script, app)
