# R246 (WIN42): the AIT tasks of the published 6.42.0 that changed, on Windows with NVDA:
# A. a wire end moved on the Wires tab by keyboard (W203 W1:2 To PCDU_J8:3 -> PCDU_J8:2):
#    the question "Move the pin data too?", what NVDA says, Enter;
# B. REAL wheel events (SendInput MOUSEEVENTF_WHEEL at the control, as a mouse gives them)
#    over every drop-down and number field in sight: Inspector of a connector, Export window,
#    the System tab Properties of a block and of a link; closed and focused;
# C. Enter on the confirm boxes of Types (Add/Edit/Set prefix form = safe, rename = unsafe)
#    and of Team standards (Apply = safe, with "Replace the files that differ too").
# Data: the flatsat example (fictitious).
from common_win import *
from common_win import _send  # noqa: E402 (private names are not in *)

proj = scratch("w21")
app, w = window()
w.showMaximized()
import ctypes  # noqa: E402

from PySide6.QtCore import QPoint, QTimer, Qt  # noqa: E402
from PySide6.QtWidgets import QAbstractSpinBox, QApplication, QComboBox, QScrollArea, QSlider, QWidget  # noqa: E402

from hds.gui.wheel_guard import is_guarded, is_guarded_kind  # noqa: E402

user32 = ctypes.WinDLL("user32", use_last_error=True)
MOUSEEVENTF_WHEEL = 0x0800


def value(x):
    if isinstance(x, QComboBox):
        return (x.currentIndex(), x.currentText())
    if isinstance(x, QAbstractSpinBox):
        return x.text()
    if isinstance(x, QSlider):
        return x.value()
    return None


def wheel_at(x, notches):
    c = x.rect().center()
    g = x.mapToGlobal(c)
    dpr = x.devicePixelRatioF()
    user32.SetCursorPos(int(g.x() * dpr), int(g.y() * dpr))
    i = INPUT(type=0)
    i.mi = MOUSEINPUT(0, 0, ctypes.c_uint32(120 * notches).value, MOUSEEVENTF_WHEEL, 0, 0)
    _send([i])


def in_sight(x):
    if not (x.isVisible() and x.isEnabled()) or x.visibleRegion().isEmpty():
        return False
    g = x.mapToGlobal(x.rect().center())
    at = QApplication.widgetAt(g)
    return at is not None and (at is x or x.isAncestorOf(at))


def roll(tag, top):
    """One notch down, then up, over each guarded kind in sight in `top`, closed then focused."""
    take_foreground()
    seen = skipped = changed = unguarded = 0
    for focused in (False, True):
        for x in top.findChildren(QWidget):
            if not isinstance(x, (QComboBox, QAbstractSpinBox, QSlider)) or not is_guarded_kind(x):
                continue
            if not (x.isVisible() and x.isEnabled()):
                continue
            if not in_sight(x):
                a = x.parentWidget()
                while a is not None:
                    if isinstance(a, QScrollArea):
                        a.ensureWidgetVisible(x)
                    a = a.parentWidget()
                QApplication.processEvents()
            if not in_sight(x):
                skipped += 1
                if not focused:
                    say(f"  out of sight {tag}: {x.objectName() or x.accessibleName() or type(x).__name__}")
                continue
            seen += 1
            name = x.objectName() or x.accessibleName() or type(x).__name__
            if not is_guarded(x):
                unguarded += 1
                say(f"  UNGUARDED {tag}: {name}")
            if focused:
                x.setFocus(Qt.FocusReason.TabFocusReason)
                QApplication.processEvents()
            before = value(x)
            for n in (-1, 1):
                wheel_at(x, n)
                t0 = time.time()
                while time.time() - t0 < 0.15:
                    QApplication.processEvents()
                if value(x) != before:
                    changed += 1
                    say(f"  CHANGED {tag} ({'focused' if focused else 'closed'}): {name} {before} -> {value(x)}")
                    break
    say(f"WHEEL {tag}: {seen} rolls over controls in sight (closed + focused), {skipped} out of sight, "
        f"{changed} changed, {unguarded} unguarded; window modified: {w.isWindowModified()} title: {w.windowTitle()[:80]}")


def boxes_up():
    return [f"{type(t).__name__}:{t.windowTitle()}" for t in tops() if t is not w]


def script():
    yield 1500
    say("=== A. the moved wire end and its pin data")
    ok = w.open_file(proj / "W203.yml"); yield 3000
    say("opened:", ok, w.windowTitle())
    doc = w.store.doc
    say("signals PCDU_J8 before:", doc.signals("PCDU_J8"), "| pins meta:", {k: v.to_dict().get("role") for k, v in doc.meta.pins.get("PCDU_J8", {}).items()})
    wt = w.wires
    w.tabs.setCurrentWidget(wt)
    yield 1500
    m = wt.model
    target = None
    for r in range(m.rowCount()):
        cells = [m.index(r, c).data() for c in range(3)]
        if str(cells[1]).startswith("PCDU_J8:3"):
            target = r
            say("row", r, cells)
    if target is None:
        say("NO ROW W1:2 -> PCDU_J8:3")
    else:
        wt.view.setFocus(Qt.FocusReason.TabFocusReason)
        wt.view.setCurrentIndex(m.index(target, 1)); yield 1000
        focus("To cell")
        yield ck("w21-00-cell")
        key("f2"); yield 700
        key("ctrl+a"); yield 300
        typ("PCDU_J8:2"); yield 800
        key("Return"); yield 3000
        focus("question"); say("tops:", boxes_up())
        yield ck("w21-01-question")
        key("Return"); yield 2500
        focus("after Enter"); say("tops:", boxes_up())
        doc = w.store.doc
        say("signals PCDU_J8 after:", doc.signals("PCDU_J8"), "| pins meta:", {k: v.to_dict().get("role") for k, v in doc.meta.pins.get("PCDU_J8", {}).items()})
        say("status:", w.statusBar().currentMessage()[:200])
        yield ck("w21-02-moved")
        w.activateWindow(); wt.view.setFocus(Qt.FocusReason.OtherFocusReason); yield 800
        key("ctrl+z"); yield 1500
        say("after one Undo:", w.store.doc.signals("PCDU_J8"))
        key("ctrl+z"); yield 1500
        say("after two Undo:", w.store.doc.signals("PCDU_J8"), "row To:", m.index(target, 1).data())
    say("=== B. real wheel events")
    w.tabs.setCurrentWidget(w.harness_page)
    yield 1000
    w.store.select(["conn:PCDU_J8"]); yield 2000
    roll("Inspector of PCDU_J8", w)
    w.store.select(["wire:W1:2"]); yield 2000
    roll("Inspector of W1:2", w)
    ex = w.show_export(); yield 2500
    roll("Export window", ex)
    ex.close(); yield 800
    ed = w.show_block_diagram(proj); yield 6000
    ed.canvas.select(["block:" + ed.diagram.blocks[0].name]); ed.show_properties(); yield 2000
    roll("System tab, Properties of a block", w)
    ed.canvas.select(["interface:" + ed.diagram.interfaces[0].id]); ed.show_properties(); yield 2000
    roll("System tab, Properties of a link", w)
    say("=== C. Enter on the confirm boxes")
    w.tabs.setCurrentWidget(w.harness_page)
    yield 800
    td = w.show_types(); yield 2500
    say("types window:", td.windowTitle() if td else None)
    for safe in (True, False):
        got = []
        td.safe_plan = safe
        QTimer.singleShot(0, lambda: got.append(td.confirm(["Add the block type R246 (prefix R)", "(probe line)"])))
        yield 2000
        focus(f"types confirm safe={safe}"); yield ck(f"w21-03-types-{'safe' if safe else 'rename'}")
        key("Return"); yield 1500
        say(f"Types confirm, safe_plan={safe}: Enter gave", got, "(True = Change)")
    td.close(); yield 800
    sd = w.show_standards(); yield 2500
    say("standards window:", sd.windowTitle())
    got = []
    sd.safe_plan = True
    from hds.gui import strings as S
    other = getattr(S, "STD_REPLACE_TOO", "Replace the files that differ too")
    QTimer.singleShot(0, lambda: got.append(sd.confirm("Apply to this config", ["Add config/types.json"], other)))
    yield 2000
    focus("standards confirm"); yield ck("w21-04-standards-apply")
    key("Return"); yield 1500
    say("Standards confirm (Apply, safe): Enter gave", got, "(go = Write)")
    sd.close(); yield 800


run(script, app)
