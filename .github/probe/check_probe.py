"""R194 A11Y-100 probe (temporary, removed before the merge; adapted from the R189 walk) (temporary probe, not product code): a first-time user on the frozen .zip.

    python frozen_walk.py <program folder> <out folder>

Starts the frozen Workbench of the .zip with an empty PATH (no Python, no Graphviz), as a person
who unzipped it and double-clicked the program, and walks: start card -> Open the example ->
Check -> Go to W101 -> Check -> Export -> File > Project report… -> Write report… . Keys go
through SendInput as a person types them; what the window shows is read through UI Automation
(the API of NVDA and Narrator). Each step is timed; a screenshot of each step is printed as
base64 (artifacts cannot be fetched from the audit container)."""

import base64
import ctypes
import io
import os
import subprocess
import sys
import time
from ctypes import wintypes
from pathlib import Path

import comtypes.client

comtypes.client.GetModule("UIAutomationCore.dll")
from comtypes.gen import UIAutomationClient as U  # noqa: E402

OUT = Path(sys.argv[1]).resolve()
OUT.mkdir(parents=True, exist_ok=True)
uia = comtypes.client.CreateObject(U.CUIAutomation, interface=U.IUIAutomation)
root = uia.GetRootElement()
user32 = ctypes.WinDLL("user32", use_last_error=True)
T0 = time.time()
LOG = OUT / "walk.log"


def say(*a):
    line = f"{time.time() - T0:8.2f}s " + " ".join(str(x) for x in a)
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


# ---- keys (SendInput, as in the R149 probe) ----------------------------------------------------
class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class _U(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", wintypes.DWORD), ("u", _U)]


VK = {"tab": 9, "return": 13, "enter": 13, "escape": 27, "esc": 27, "space": 32, "down": 0x28,
      "up": 0x26, "left": 0x25, "right": 0x27, "ctrl": 0x11, "shift": 0x10, "alt": 0x12,
      "f1": 0x70, "f10": 0x79, "home": 0x24, "end": 0x23, "delete": 0x2E}
EXT = {0x25, 0x26, 0x27, 0x28, 0x24, 0x23, 0x2E}


def _vk(n):
    return VK[n.lower()] if n.lower() in VK else user32.VkKeyScanW(ord(n)) & 0xFF


def _ki(vk, up=False, scan=0, uni=False):
    i = INPUT(type=1)
    fl = (2 if up else 0) | (1 if vk in EXT else 0) | (4 if uni else 0)
    i.ki = KEYBDINPUT(vk, scan, fl, 0, 0)
    return i


def _send(ins):
    arr = (INPUT * len(ins))(*ins)
    user32.SendInput(len(ins), arr, ctypes.sizeof(INPUT))


def key(*seq):
    for combo in seq:
        vks = [_vk(p) for p in combo.split("+")]
        _send([_ki(v) for v in vks] + [_ki(v, True) for v in reversed(vks)])
        time.sleep(0.15)


def typ(text):
    ins = []
    for ch in text:
        ins += [_ki(0, False, ord(ch), True), _ki(0, True, ord(ch), True)]
    _send(ins)
    time.sleep(0.2)


# ---- UIA ---------------------------------------------------------------------------------------
PID = [0]


def wins():
    cond = uia.CreatePropertyCondition(30002, PID[0])
    arr = root.FindAll(U.TreeScope_Children, cond)
    return [arr.GetElement(i) for i in range(arr.Length)]


def texts(e, depth=0, acc=None, limit=4000):
    acc = [] if acc is None else acc
    if len(acc) > limit:
        return acc
    try:
        n = e.CurrentName
        ct = e.CurrentControlType
    except Exception:
        return acc
    acc.append(("  " * depth) + f"[{ct}] {n}")
    walker = uia.ControlViewWalker
    c = walker.GetFirstChildElement(e)
    while c is not None:
        texts(c, depth + 1, acc, limit)
        try:
            c = walker.GetNextSiblingElement(c)
        except Exception:
            break
    return acc


def all_text():
    lines = []
    for w in wins():
        lines += texts(w)
    return "\n".join(lines)


def find(name_part, ctype=None):
    for w in wins():
        cond = uia.CreateTrueCondition()
        arr = w.FindAll(U.TreeScope_Descendants, cond)
        for i in range(arr.Length):
            e = arr.GetElement(i)
            try:
                if name_part in (e.CurrentName or "") and (ctype is None or e.CurrentControlType == ctype):
                    return e
            except Exception:
                pass
    return None


def window_titles():
    return [w.CurrentName for w in wins()]


def wait(pred, timeout, what):
    t = time.time()
    while time.time() - t < timeout:
        try:
            r = pred()
        except Exception as exc:  # element gone
            r = None
        if r:
            say(f"  waited {time.time() - t:.1f}s for {what}")
            return r
        time.sleep(0.25)
    say(f"  TIMEOUT {timeout}s waiting for {what}")
    return None


def focused():
    try:
        e = uia.GetFocusedElement()
        return f"{e.CurrentControlType}:{e.CurrentName!r}"
    except Exception:
        return "?"


def shot(name):
    try:
        from PIL import ImageGrab
        im = ImageGrab.grab()
        im = im.convert("RGB")
        im.thumbnail((1600, 1000))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=70)
        (OUT / f"{name}.jpg").write_bytes(buf.getvalue())
        print(f"@@@@ SHOT {name} " + base64.b64encode(buf.getvalue()).decode(), flush=True)
    except Exception as exc:
        say("shot failed", exc)


def dump(name):
    t = all_text()
    (OUT / f"{name}.tree.txt").write_text(t, encoding="utf-8")
    print(f"@@@@ TREE {name}\n{t}\n@@@@ END", flush=True)


def fg():
    hwnd = None
    for w in wins():
        try:
            hwnd = w.CurrentNativeWindowHandle
            break
        except Exception:
            pass
    if hwnd:
        _send([_ki(0x12), _ki(0x12, True)])
        user32.SetForegroundWindow(hwnd)


STEPS = []


def step(name, t):
    STEPS.append((name, t))
    say(f"STEP {name}: {t:.1f} s")


# ---- the probe: the Check of the System tab with NVDA -------------------------------------------
import shutil
work = Path(os.environ["RUNNER_TEMP"]) / "proj"
shutil.copytree(Path("src/hds/examples/flatsat"), work / "flatsat")
t = time.time()
proc = subprocess.Popen([sys.executable, "-c", "import sys; from hds.gui.app import main; sys.exit(main(sys.argv[1:]))",
                         str(work / "flatsat" / "system.blocks.yaml")], cwd=str(work))
PID[0] = proc.pid
ok = wait(lambda: find("done"), 60, "the System tab of the flatsat")
time.sleep(3)
say("titles", window_titles(), "focus", focused())
shot("p-00-system")
print("@@@@ MARK before-check", flush=True)
fg()
t = time.time()
key("ctrl+r")
ok = wait(lambda: any("Check of the block diagram" in (n or "") for n in window_titles()), 60, "Check window")
say(f"check window after {time.time() - t:.1f}s")
time.sleep(4)
say("focus", focused())
dump("p-01-check")
shot("p-01-check")
print("@@@@ MARK tab-1", flush=True)
key("tab"); time.sleep(2); say("focus", focused())
key("tab"); time.sleep(2); say("focus", focused())
key("tab"); time.sleep(2); say("focus", focused())
key("down"); time.sleep(1.5); say("focus", focused())
key("escape"); time.sleep(1)
proc.kill()
say("done")
