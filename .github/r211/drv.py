"""R211 walk driver (copy of the R189 driver: Windows or offscreen, in-process). Not product code.
On the Windows platform the static QFileDialog functions open the NATIVE Windows dialog: it is
answered by native_accept (Win32 calls from a Qt timer: the file name box gets the path, then OK).
Keys and clicks go through QTest into the widget a person would use; modal windows are handled
from QTimer steps, as the R149 probe does. Each step is timed (tool time, not human time)."""
import os, sys, time, json, tempfile, traceback
from pathlib import Path
OUTD = Path(os.environ.get("WALK_OUT", "/home/user/walk/out")); OUTD.mkdir(parents=True, exist_ok=True)
SHOTS = OUTD / "shots"; SHOTS.mkdir(exist_ok=True)
WIN = sys.platform == "win32"
if WIN:
    HOME = Path(os.environ["USERPROFILE"])
else:
    HOME = Path(os.environ.get("WALK_HOME") or tempfile.mkdtemp(prefix="newuser-"))
    os.environ["HOME"] = str(HOME); os.environ["XDG_CONFIG_HOME"] = str(HOME / ".config")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
NATIVE = WIN and os.environ["QT_QPA_PLATFORM"] == "windows"
(HOME / "Documents").mkdir(parents=True, exist_ok=True)
LOG = OUTD / "walk.log"
T0 = time.time()
TIMES = []

def say(*a):
    line = f"{time.time()-T0:7.1f}s " + " ".join(str(x) for x in a)
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as f: f.write(line + "\n")

from PySide6.QtCore import Qt, QTimer, QPoint
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (QApplication, QWidget, QPushButton, QLabel, QLineEdit, QFormLayout,
    QAbstractButton, QComboBox, QDialog, QFileDialog, QMessageBox, QPlainTextEdit, QTextEdit, QCheckBox)
from PySide6.QtGui import QAction

W = None
class Timer:
    def __init__(self, name): self.name = name; self.t = time.time(); say(f">> {name}")
    def done(self, note=""):
        dt = time.time() - self.t; TIMES.append((self.name, round(dt, 2), note)); say(f"<< {self.name}: {dt:.2f} s {note}")
        (OUTD / "times.json").write_text(json.dumps(TIMES, indent=1))
        return dt

def window():
    global W
    from hds.gui.app import application, create_window
    app = application(); W = create_window(); W.resize(1366, 768); W.show(); W.activateWindow()
    app.processEvents(); return app, W

def tops(): return [w for w in QApplication.topLevelWidgets() if w.isVisible()]
def dlg(part=None):
    for t in tops():
        if t is W: continue
        if part is None or part in t.windowTitle(): return t
    return None
def focusw(): return QApplication.focusWidget()
def fdesc(tag=""):
    w = focusw()
    s = "None" if w is None else f"{type(w).__name__}#{w.objectName()} '{w.accessibleName()}' in [{w.window().windowTitle()[:40]}]"
    say(f"   focus {tag}: {s}"); return w
def key(*seq, target=None):
    for combo in seq:
        parts = combo.split("+"); mods = Qt.KeyboardModifier.NoModifier
        for p in parts[:-1]:
            mods |= {"ctrl": Qt.KeyboardModifier.ControlModifier, "shift": Qt.KeyboardModifier.ShiftModifier,
                     "alt": Qt.KeyboardModifier.AltModifier}[p.lower()]
        k = parts[-1]
        kk = {"tab": Qt.Key.Key_Tab, "return": Qt.Key.Key_Return, "enter": Qt.Key.Key_Return, "escape": Qt.Key.Key_Escape,
              "esc": Qt.Key.Key_Escape, "space": Qt.Key.Key_Space, "up": Qt.Key.Key_Up, "down": Qt.Key.Key_Down,
              "left": Qt.Key.Key_Left, "right": Qt.Key.Key_Right, "delete": Qt.Key.Key_Delete, "f2": Qt.Key.Key_F2,
              "backspace": Qt.Key.Key_Backspace, "home": Qt.Key.Key_Home, "end": Qt.Key.Key_End}.get(k.lower())
        tgt = target or focusw() or QApplication.activeWindow() or W
        if kk is not None: QTest.keyClick(tgt, kk, mods)
        else: QTest.keyClick(tgt, k, mods)
def typ(text, target=None): QTest.keyClicks(target or focusw(), text)
def shot(name, w=None):
    w = w or QApplication.activeModalWidget() or W
    p = SHOTS / f"{name}.jpg"; w.grab().save(str(p), "JPG", 70); say(f"   shot {p.name} [{w.windowTitle()[:50]}]"); return p
def desk(name):
    """the whole screen (Windows): native dialogs are not Qt widgets"""
    if not WIN or not NATIVE: return None
    try:
        from PIL import ImageGrab
        p = SHOTS / f"{name}.jpg"; ImageGrab.grab().convert("RGB").save(str(p), quality=65); say(f"   desk shot {p.name}"); return p
    except Exception as e: say("   desk shot failed", e)

# ---- native Windows file dialogs ----
NATIVE_SEEN = []
if WIN:
    import ctypes
    from ctypes import wintypes
    U = ctypes.windll.user32
    ENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def _cls(h):
        b = ctypes.create_unicode_buffer(256); U.GetClassNameW(h, b, 256); return b.value
    def _txt(h):
        n = U.SendMessageW(h, 0x000E, 0, 0)  # WM_GETTEXTLENGTH
        b = ctypes.create_unicode_buffer(n + 2); U.SendMessageW(h, 0x000D, n + 1, b); return b.value
    def _dialogs():
        pid = os.getpid(); out = []
        def cb(h, _l):
            p = wintypes.DWORD(); U.GetWindowThreadProcessId(h, ctypes.byref(p))
            if p.value == pid and U.IsWindowVisible(h) and _cls(h) == "#32770": out.append(h)
            return True
        U.EnumWindows(ENUMPROC(cb), 0); return out
    def _children(h):
        out = []
        def cb(c, _l): out.append(c); return True
        U.EnumChildWindows(h, ENUMPROC(cb), 0); return out
    def _name_edit(h):
        kids = _children(h)
        for c in kids:  # the file name box: Edit inside ComboBoxEx32 id 1148
            if _cls(c) == "Edit" and U.IsWindowVisible(c):
                par = U.GetParent(c); gp = U.GetParent(par)
                for a in (par, gp):
                    if a and _cls(a) == "ComboBoxEx32" and U.GetDlgCtrlID(a) == 1148: return c
        for c in kids:
            if _cls(c) == "Edit" and U.IsWindowVisible(c) and U.GetDlgCtrlID(c) in (1148, 1152): return c
        return None
def native_accept(path, tries=60, tag="dlg", ok_again=True):
    """poll (Qt timer) for a native dialog of this process; type path in its name box, press OK"""
    state = {"n": 0, "h": None, "phase": 0}
    def tick():
        state["n"] += 1
        ds = _dialogs()
        if state["phase"] == 0:
            if ds:
                h = ds[0]; state["h"] = h
                e = _name_edit(h)
                title = _txt(h)
                pre = _txt(e) if e else None
                say(f"   NATIVE DIALOG '{title}' name box {'found' if e else 'NOT found'} prefilled {pre!r} -> {path}")
                NATIVE_SEEN.append((title, pre, str(path)))
                desk(f"native-{tag}")
                if e:
                    U.SendMessageW(e, 0x000C, 0, ctypes.c_wchar_p(str(path)))  # WM_SETTEXT
                    ok = U.GetDlgItem(h, 1)
                    U.PostMessageW(ok, 0x00F5, 0, 0)  # BM_CLICK
                state["phase"] = 1
        elif state["phase"] >= 1:
            if state["h"] not in ds:
                say(f"   native dialog closed after {state['phase']} OK"); return
            if ok_again and state["phase"] < 3:
                # a folder dialog navigates into the typed folder first: OK again selects it
                say("   native dialog still open: OK again")
                U.PostMessageW(U.GetDlgItem(state["h"], 1), 0x00F5, 0, 0)
                state["phase"] += 1
            elif state["phase"] >= 3:
                say("   NATIVE DIALOG STUCK: Escape"); desk(f"native-stuck-{tag}")
                U.PostMessageW(state["h"], 0x0010, 0, 0); return  # WM_CLOSE
        if state["n"] < tries: QTimer.singleShot(400, tick)
        else: say("   NO NATIVE DIALOG seen")
    QTimer.singleShot(300, tick)
def choose(path, tag="dlg"):
    """answer the next file dialog with path: Qt dialog (offscreen) or native (Windows)"""
    if NATIVE: native_accept(path, tag=tag); return
    def tick(i=0):
        if file_dialog_accept(path): return
        if i < 40: QTimer.singleShot(250, lambda: tick(i + 1))
        else: say("   NO FILE DIALOG seen")
    QTimer.singleShot(250, tick)
def status(): return W.statusBar().currentMessage()
def act(text, w=None):
    for a in (w or W).findChildren(QAction):
        if a.text().replace("&", "").split("\t")[0] == text: return a
    say("   NO ACTION", text); return None
def trig(text):
    a = act(text)
    if a is not None: QTimer.singleShot(0, a.trigger)
    return a
def buttons(d): return [b for b in d.findChildren(QAbstractButton) if b.isVisible()]
def button(d, text):
    for b in d.findChildren(QAbstractButton):
        if b.isVisible() and b.text().replace("&", "").strip().startswith(text): return b
    say(f"   NO BUTTON '{text}' in [{d.windowTitle()}]: {[b.text() for b in buttons(d)]}"); return None
def click(d, text):
    b = button(d, text)
    if b is not None:
        if not b.isEnabled(): say(f"   button '{text}' is DISABLED"); return None
        QTimer.singleShot(0, b.click)
    return b
def form_field(d, label):
    for fl in d.findChildren(QFormLayout):
        for r in range(fl.rowCount()):
            li = fl.itemAt(r, QFormLayout.ItemRole.LabelRole); fi = fl.itemAt(r, QFormLayout.ItemRole.FieldRole)
            if li and fi and li.widget() is not None and isinstance(li.widget(), QLabel):
                if li.widget().text().replace("&", "").rstrip(":").strip() == label:
                    return fi.widget() or (fi.layout().itemAt(0).widget() if fi.layout() else None)
    for w in d.findChildren(QWidget):
        if w.isVisible() and w.accessibleName() == label and not isinstance(w, QLabel): return w
    say(f"   NO FIELD '{label}' in [{d.windowTitle()}]"); return None
def set_text(w, text):
    if isinstance(w, QComboBox):
        if w.isEditable(): w.setFocus(); w.lineEdit().selectAll(); QTest.keyClicks(w.lineEdit(), text)
        else:
            i = w.findText(text)
            if i < 0: say(f"   combo has no '{text}': {[w.itemText(j) for j in range(w.count())][:20]}")
            else: w.setCurrentIndex(i)
    else:
        w.setFocus(); w.selectAll(); QTest.keyClicks(w, text)
def labels(d, n=40):
    out = [l.text() for l in d.findChildren(QLabel) if l.isVisible() and l.text().strip()]
    return out[:n]
def msgbox():
    m = QApplication.activeModalWidget()
    return m if isinstance(m, QMessageBox) else None
def answer_box(text_prefix, log=True):
    """Answer a QMessageBox that is open now with the button starting with text_prefix."""
    m = msgbox()
    if m is None: return None
    if log: say(f"   MSGBOX [{m.windowTitle()}] {m.text()[:400]!r} | info {m.informativeText()[:300]!r} | buttons {[b.text() for b in m.buttons()]}")
    for b in m.buttons():
        if b.text().replace("&", "").startswith(text_prefix): QTimer.singleShot(0, b.click); return b
    return None
def file_dialog_accept(path):
    d = QApplication.activeModalWidget()
    if isinstance(d, QFileDialog):
        say(f"   FILE DIALOG [{d.windowTitle()}] dir {d.directory().absolutePath()} -> {path}")
        if d.fileMode() == QFileDialog.FileMode.Directory:
            d.setDirectory(str(path))
        e = d.findChild(QLineEdit, "fileNameEdit")
        if e is not None:
            e.setText(str(path))
        else:
            d.selectFile(str(path))
        QTimer.singleShot(0, d.accept); return True
    return False
def wait_until(pred, timeout=60.0, poll=100):
    """yield from wait_until(...) in a script: polls without blocking the event loop."""
    t = time.time()
    while time.time() - t < timeout:
        try:
            r = pred()
        except Exception: r = None
        if r: return r
        yield poll
    say(f"   TIMEOUT {timeout}s"); return None

def run(script, app):
    gen = script()
    def step():
        try: r = next(gen)
        except StopIteration:
            say("== done"); app.exit(0); return
        except Exception:
            say("== EXCEPTION " + traceback.format_exc()); app.exit(1); return
        QTimer.singleShot(int(r or 0), step)
    QTimer.singleShot(800, step)
    QTimer.singleShot(1800000, lambda: (say("== TIMEOUT"), app.exit(2)))
    rc = app.exec()
    sys.stdout.flush(); os._exit(rc)
