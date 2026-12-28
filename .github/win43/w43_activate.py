# THROWAWAY probe (thread "Fix the last small Windows problems", 2026-12-28), not product code.
# WIN42-04: what makes the main window active again (UIA WINDOW-OPENED + focus) ~20 ms after a
# window opens. Logs, with the same clock as reader.py: the Win32 activation messages of our
# windows (from the window procedure, with the foreground window), Qt's activation and focus
# events of the top-level windows, the accessible "active" state of the main window, and each
# Python call of activateWindow / raise_ with its caller.
# WIN42-05: the text of the line at the caret on a blank line of About (reader "caret").
import ctypes
import time
import traceback
from ctypes import wintypes

from common_win import *  # noqa: F403

app, w = window()  # noqa: F405

from PySide6.QtCore import QAbstractNativeEventFilter, QEvent, QObject, Qt, QTimer  # noqa: E402
from PySide6.QtGui import QAccessible, QGuiApplication, QTextCursor, QWindow  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog, QLabel, QMessageBox, QVBoxLayout, QWidget  # noqa: E402

from hds.gui.dialogs import MessageBox, TextDialog, about_text  # noqa: E402

u32 = ctypes.WinDLL("user32")
u32.GetForegroundWindow.restype = wintypes.HWND
u32.GetActiveWindow.restype = wintypes.HWND
u32.GetFocus.restype = wintypes.HWND
MAIN = int(w.winId())


def wtitle(h):
    if not h:
        return "-"
    h = int(h)
    if h == MAIN:
        return "MAIN"
    buf = ctypes.create_unicode_buffer(80)
    u32.GetWindowTextW(h, buf, 80)
    return f"{h:x}:{buf.value[:30]!r}"


def acc_active(widget):
    try:
        i = QAccessible.queryAccessibleInterface(widget)
        return i.state().active if i is not None else "?"
    except Exception as exc:  # noqa: BLE001
        return f"<{type(exc).__name__}>"


def state():
    aw = QApplication.activeWindow()
    fw = QGuiApplication.focusWindow()
    return (f"fg={wtitle(u32.GetForegroundWindow())} act={wtitle(u32.GetActiveWindow())} "
            f"qtActive={aw.windowTitle()[:25] if aw else None!r} "
            f"qtFocusWin={fw.title()[:25] if fw else None!r} main.isActive={w.isActiveWindow()} "
            f"main.acc.active={acc_active(w)}")


def where():
    st = [f for f in traceback.extract_stack()[:-3] if "site-packages" not in f.filename
          or "hds" in f.filename]
    return " < ".join(f"{f.filename.rsplit(chr(92), 1)[-1]}:{f.lineno}:{f.name}" for f in st[-5:][::-1])


def rec(text):
    t = time.time()
    stamp = f"{t:.3f} {time.strftime('%H:%M:%S', time.gmtime(t))}.{int(t * 1000) % 1000:03d}"
    with open(OUT / "events.log", "a", encoding="utf-8") as f:  # noqa: F405
        f.write(f"{stamp}   QT {text}\n")


WM = {0x0006: "WM_ACTIVATE", 0x0086: "WM_NCACTIVATE", 0x0007: "WM_SETFOCUS",
      0x0008: "WM_KILLFOCUS", 0x001C: "WM_ACTIVATEAPP", 0x0018: "WM_SHOWWINDOW",
      0x000A: "WM_ENABLE", 0x0021: "WM_MOUSEACTIVATE", 0x0047: "WM_WINDOWPOSCHANGED"}


class Native(QAbstractNativeEventFilter):
    def nativeEventFilter(self, etype, message):  # noqa: N802
        try:
            msg = wintypes.MSG.from_address(int(message))
            name = WM.get(msg.message)
            if name is not None:
                extra = ""
                if msg.message == 0x0047:  # only z-order / activation changes
                    flags = ctypes.c_uint.from_address(int(msg.lParam) + 32).value
                    if flags & 0x0004 and flags & 0x0010:  # NOZORDER + NOACTIVATE
                        return False, 0
                    extra = f" flags={flags:#x}"
                rec(f"NATIVE {name} hwnd={wtitle(msg.hWnd)} w={int(msg.wParam or 0):#x} "
                    f"l={int(msg.lParam or 0):#x}{extra} | {state()} | py: {where()}")
        except Exception:  # noqa: BLE001
            rec("NATIVE error " + traceback.format_exc(limit=1).replace("\n", " "))
        return False, 0


QT_TYPES = {QEvent.Type.WindowActivate: "WindowActivate",
            QEvent.Type.WindowDeactivate: "WindowDeactivate",
            QEvent.Type.ActivationChange: "ActivationChange",
            QEvent.Type.WindowBlocked: "WindowBlocked",
            QEvent.Type.WindowUnblocked: "WindowUnblocked",
            QEvent.Type.Show: "Show", QEvent.Type.FocusIn: "FocusIn"}


class Filter(QObject):
    def eventFilter(self, obj, ev):  # noqa: N802
        name = QT_TYPES.get(ev.type())
        if name is not None and isinstance(obj, QWidget):
            if name == "FocusIn" or obj.isWindow():
                if name != "Show" or obj.isWindow():
                    rec(f"EVENT {name} {type(obj).__name__}#{obj.objectName()} "
                        f"[{obj.window().windowTitle()[:30]}] | {state()}")
        elif name is not None and isinstance(obj, QWindow) and name != "FocusIn":
            rec(f"EVENT {name} QWindow {obj.title()[:30]!r} | {state()}")
        return False


native = Native()
app.installNativeEventFilter(native)
filt = Filter()
app.installEventFilter(filt)
QGuiApplication.instance().focusWindowChanged.connect(
    lambda win: rec(f"SIGNAL focusWindowChanged -> {win.title()[:30] if win else None!r} | {state()}"))
app.focusChanged.connect(
    lambda old, new: rec(f"SIGNAL focusChanged {type(old).__name__ if old else None} -> "
                         f"{type(new).__name__ if new else None} [{new.window().windowTitle()[:30] if new else ''}]"))


def wrap(cls, name):
    orig = getattr(cls, name)

    def call(self, *a, **k):
        rec(f"CALL {type(self).__name__}.{name} [{self.windowTitle()[:30] if isinstance(self, QWidget) else ''}] | py: {where()}")
        return orig(self, *a, **k)

    setattr(cls, name, call)


wrap(QWidget, "activateWindow")
wrap(QWidget, "raise_")
wrap(QWindow, "requestActivate")

SPACED = "\n".join(line if line.strip() else " " for line in about_text().split("\n"))


def to_block(view, n):
    c = view.textCursor()
    c.movePosition(QTextCursor.MoveOperation.Start)
    for _ in range(n):
        c.movePosition(QTextCursor.MoveOperation.NextBlock)
    view.setTextCursor(c)
    say(f"  caret block {view.textCursor().blockNumber()} pos {view.textCursor().position()} "  # noqa: F405
        f"text={view.textCursor().block().text()!r}")


def close_modal_later(ms=2500):
    def go():
        m = QApplication.activeModalWidget()
        say("  closing modal", type(m).__name__ if m else None)  # noqa: F405
        if m is not None:
            m.reject()
    QTimer.singleShot(ms, go)


def script():
    yield 2000
    say("=== start", state())  # noqa: F405
    # S1: Help > About, the real path (show_about -> Dialog.present: show, raise_, activateWindow)
    say("=== S1 About by its action")  # noqa: F405
    about = [a for a in w.findChildren(__import__("PySide6.QtGui", fromlist=["QAction"]).QAction)
             if a.text().replace("&", "").startswith("About")][0]
    QTimer.singleShot(0, about.trigger)
    yield 3000
    focus("S1")  # noqa: F405
    d = w.dialogs.get("about")
    if d is not None:
        for n in (1, 2, 3):
            to_block(d.text, n)
            yield 700
            yield ck(f"s1-caret-block{n}", "caret")  # noqa: F405
        d.close()
    yield 2500
    # S2: the same TextDialog, shown with show() only (no raise_, no activateWindow), with a space
    # on each blank line
    say("=== S2 TextDialog show() only, blank lines as one space")  # noqa: F405
    d2 = TextDialog("About (spaced)", SPACED, w)
    d2.show()
    yield 3000
    focus("S2")  # noqa: F405
    for n in (1, 2, 3):
        to_block(d2.text, n)
        yield 700
        yield ck(f"s2-caret-block{n}", "caret")  # noqa: F405
    d2.close()
    yield 2500
    # S3: the same TextDialog with present() (show, raise_, activateWindow), as About
    say("=== S3 TextDialog present()")  # noqa: F405
    d3 = TextDialog("About (present)", about_text(), w)
    d3.present()
    yield 3000
    d3.close()
    yield 2500
    # S4: a plain non-modal QDialog with show() only (no hds code)
    say("=== S4 plain QDialog show()")  # noqa: F405
    d4 = QDialog(w)
    d4.setWindowTitle("Plain dialog")
    QVBoxLayout(d4).addWidget(QLabel("A plain dialog."))
    d4.show()
    yield 3000
    d4.close()
    yield 2500
    # S5: QMessageBox.question, application modal (as Create harnesses)
    say("=== S5 QMessageBox.question (application modal)")  # noqa: F405
    close_modal_later()
    QMessageBox.question(w, "Create harnesses", "Create 10 harness files anyway?")
    yield 2500
    # S6: hds MessageBox().exec(), window modal (not read twice in R246)
    say("=== S6 MessageBox.exec (window modal)")  # noqa: F405
    box = MessageBox(w)
    box.setWindowTitle("Window modal")
    box.setText("A window-modal question.")
    box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
    close_modal_later()
    box.exec()
    yield 2500
    # S7: QMessageBox application modal shown with exec() (not the static helper)
    say("=== S7 QMessageBox().exec (application modal)")  # noqa: F405
    box7 = QMessageBox(QMessageBox.Icon.Question, "App modal", "An application-modal box.",
                       QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, w)
    close_modal_later()
    box7.exec()
    yield 2500
    say("=== end", state())  # noqa: F405


run(script, app)  # noqa: F405
