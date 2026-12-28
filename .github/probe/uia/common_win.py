"""Workbench side of the R149 Windows UI Automation probe (temporary, not product code).

A scenario script drives the Workbench from QTimers (steps also run inside modal loops);
`yield ck(name)` asks the UIA reader (the other process, reader.py) to dump the tree and waits
until it is written. Keys go through SendInput, as a person types them, when the Workbench has
the system foreground; otherwise through QTest into Qt's focus widget (logged as such).
All data: the flatsat example (fictitious)."""

import ctypes
import os
import shutil
import sys
import time
import traceback
from ctypes import wintypes
from pathlib import Path

OUT = Path(os.environ.get("A11Y_OUT", "probe-out"))
CKD = OUT / "ck"
REPO = Path(os.environ.get("A11Y_REPO", Path(__file__).resolve().parents[3]))
FS = REPO / "src/hds/examples/flatsat"
WORK = Path(os.environ.get("RUNNER_TEMP", os.environ.get("TEMP", "."))) / "a11y-work"

user32 = ctypes.WinDLL("user32", use_last_error=True)


def say(*a):
    print(*a, flush=True)
    t = time.time()
    stamp = f"{t:.3f} {time.strftime('%H:%M:%S', time.gmtime(t))}.{int(t * 1000) % 1000:03d}"
    with open(OUT / "events.log", "a", encoding="utf-8") as f:
        f.write(f"{stamp}   ## " + " ".join(str(x) for x in a) + "\n")


def scratch(name):
    d = WORK / name
    shutil.rmtree(d, ignore_errors=True)
    shutil.copytree(FS, d)
    return d


# ---- keys -----------------------------------------------------------------------------------------

INPUT_KEYBOARD = 1
KEYEVENTF_EXTENDEDKEY = 0x1
KEYEVENTF_KEYUP = 0x2
KEYEVENTF_UNICODE = 0x4


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class _U(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", wintypes.DWORD), ("u", _U)]


VK = {
    "tab": 0x09, "return": 0x0D, "enter": 0x0D, "escape": 0x1B, "esc": 0x1B, "space": 0x20,
    "backspace": 0x08, "delete": 0x2E, "home": 0x24, "end": 0x23, "pageup": 0x21,
    "pagedown": 0x22, "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28, "insert": 0x2D,
    "ctrl": 0x11, "shift": 0x10, "alt": 0x12, "menu": 0x5D, "apps": 0x5D,
}
EXTENDED = {0x2E, 0x24, 0x23, 0x21, 0x22, 0x25, 0x26, 0x27, 0x28, 0x2D, 0x5D}
for _i in range(1, 13):
    VK[f"f{_i}"] = 0x6F + _i


def _vk(name):
    n = name.lower()
    if n in VK:
        return VK[n]
    if len(name) == 1:
        r = user32.VkKeyScanW(ord(name))
        return r & 0xFF
    raise ValueError(name)


def _ki(vk, up):
    flags = (KEYEVENTF_KEYUP if up else 0) | (KEYEVENTF_EXTENDEDKEY if vk in EXTENDED else 0)
    i = INPUT(type=INPUT_KEYBOARD)
    i.ki = KEYBDINPUT(vk, 0, flags, 0, 0)
    return i


def _send(inputs):
    arr = (INPUT * len(inputs))(*inputs)
    n = user32.SendInput(len(inputs), arr, ctypes.sizeof(INPUT))
    if n != len(inputs):
        say(f"  SendInput sent {n}/{len(inputs)} err {ctypes.get_last_error()}")


_main = None  # the main window, for the foreground check


def ours_foreground():
    fg = user32.GetForegroundWindow()
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(fg, ctypes.byref(pid))
    return pid.value == os.getpid()


def take_foreground():
    """Ask Windows for the foreground (the Alt press lets a process that did not get the last
    input take it)."""
    if _main is None or ours_foreground():
        return True
    hwnd = int(_main.winId())
    _send([_ki(0x12, False), _ki(0x12, True)])
    user32.SetForegroundWindow(hwnd)
    return ours_foreground()


def _qt_key(combo):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    parts = combo.split("+")
    mods = Qt.KeyboardModifier.NoModifier
    for p in parts[:-1]:
        mods |= {"ctrl": Qt.KeyboardModifier.ControlModifier,
                 "shift": Qt.KeyboardModifier.ShiftModifier,
                 "alt": Qt.KeyboardModifier.AltModifier}[p.lower()]
    k = parts[-1]
    qk = {"tab": Qt.Key.Key_Tab, "return": Qt.Key.Key_Return, "escape": Qt.Key.Key_Escape,
          "space": Qt.Key.Key_Space, "up": Qt.Key.Key_Up, "down": Qt.Key.Key_Down,
          "left": Qt.Key.Key_Left, "right": Qt.Key.Key_Right, "home": Qt.Key.Key_Home,
          "end": Qt.Key.Key_End, "backspace": Qt.Key.Key_Backspace, "f2": Qt.Key.Key_F2,
          "f10": Qt.Key.Key_F10, "alt": Qt.Key.Key_Alt}.get(k.lower())
    target = QApplication.focusWidget() or QApplication.activeWindow()
    if target is None:
        say("  QT KEY: no target"); return
    if qk is not None:
        QTest.keyClick(target, qk, mods)
    else:
        QTest.keyClick(target, k, mods)


def key(*seq):
    """Press each key or combination ("ctrl+1", "Tab", "shift+Tab") in turn."""
    if not take_foreground():
        say(f"  KEY via Qt (no foreground): {seq}")
        for combo in seq:
            _qt_key(combo)
        return
    inputs = []
    for combo in seq:
        vks = [_vk(p) for p in combo.split("+")]
        inputs += [_ki(v, False) for v in vks]
        inputs += [_ki(v, True) for v in reversed(vks)]
    _send(inputs)


def typ(text):
    if not take_foreground():
        say(f"  TYPE via Qt (no foreground): {text!r}")
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QApplication
        QTest.keyClicks(QApplication.focusWidget(), text)
        return
    inputs = []
    for ch in text:
        for up in (False, True):
            i = INPUT(type=INPUT_KEYBOARD)
            i.ki = KEYBDINPUT(0, ord(ch), KEYEVENTF_UNICODE | (KEYEVENTF_KEYUP if up else 0), 0, 0)
            inputs.append(i)
    _send(inputs)


# ---- checkpoints and Qt state -----------------------------------------------------------------------


class ck:
    def __init__(self, name, what="tree"):
        self.name = name
        CKD.mkdir(parents=True, exist_ok=True)
        (CKD / f"{name}.req").write_text(what)
        say(f"CHECKPOINT {name}")


def focus(tag=""):
    from PySide6.QtWidgets import QApplication
    w = QApplication.focusWidget()
    if w is None:
        say(f"  QT FOCUS {tag}: None"); return None
    say(f"  QT FOCUS {tag}: {type(w).__name__}#{w.objectName()} name={w.accessibleName()!r} "
        f"desc={w.accessibleDescription()[:80]!r} in [{w.window().windowTitle()[:50]}] "
        f"fg={'ours' if ours_foreground() else 'OTHER'}")
    return w


def tops():
    from PySide6.QtWidgets import QApplication
    return [w for w in QApplication.topLevelWidgets() if w.isVisible()]


def act(w, text):
    from PySide6.QtGui import QAction
    for a in w.findChildren(QAction):
        if a.text().replace("&", "").split("\t")[0] == text:
            return a
    say("NO ACTION", text)
    return None


def window():
    global _main
    from hds.gui.app import application, create_window
    app = application()
    w = create_window()
    w.resize(1400, 900)
    w.show(); w.raise_(); w.activateWindow()
    app.processEvents()
    _main = w
    say("window up; foreground ours:", ours_foreground())
    return app, w


def run(script, app):
    from PySide6.QtCore import QTimer
    gen = script()

    def step():
        try:
            r = next(gen)
        except StopIteration:
            say("== done"); app.exit(0); return
        except Exception:
            traceback.print_exc(); say("== EXCEPTION " + traceback.format_exc().replace("\n", " | ")); app.exit(1); return
        if isinstance(r, ck):
            t0 = time.time()

            def wait():
                if (CKD / f"{r.name}.done").exists() or time.time() - t0 > 90:
                    if time.time() - t0 > 90:
                        say("  checkpoint TIMEOUT", r.name)
                    QTimer.singleShot(50, step)
                else:
                    QTimer.singleShot(100, wait)
            QTimer.singleShot(100, wait)
        else:
            QTimer.singleShot(int(r or 0), step)

    QTimer.singleShot(1500, step)
    QTimer.singleShot(600000, lambda: (say("== TIMEOUT"), app.exit(2)))
    sys.exit(app.exec())
