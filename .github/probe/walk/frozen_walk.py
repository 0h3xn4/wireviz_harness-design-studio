"""R189 Windows leg (temporary probe, not product code): a first-time user on the frozen .zip.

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

PROG = Path(sys.argv[1]).resolve()
OUT = Path(sys.argv[2]).resolve()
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


# ---- the walk ----------------------------------------------------------------------------------
env = {k: v for k, v in os.environ.items()
       if not k.upper().startswith(("PYTHON", "GVBINDIR", "QT_"))}
env["PATH"] = os.path.join(os.environ.get("SYSTEMROOT", r"C:\Windows"), "System32")
exe = PROG / "harness-design-studio-gui.exe"
say("start", exe, "exists", exe.exists())
t = time.time()
proc = subprocess.Popen([str(exe)], env=env, cwd=str(Path.home()))
PID[0] = proc.pid
w = wait(lambda: wins() and find("Open the example"), 90, "the start card with Open the example")
step("1 start the Workbench (double-click to start card)", time.time() - t)
fg()
time.sleep(1)
say("titles", window_titles(), "focus", focused())
dump("w-00-start")
shot("w-00-start")

# 2. Open the example (the button of the first start)
t = time.time()
b = find("Open the example")
if b is not None:
    try:
        b.SetFocus()
        time.sleep(0.3)
        key("space")
    except Exception as exc:
        say("open example button", exc)
ok = wait(lambda: find("Saved") or find("16 done") or find("done"), 120, "the System tab of the flatsat")
step("2 Open the example (System tab shows flatsat)", time.time() - t)
time.sleep(2)
say("titles", window_titles(), "focus", focused())
dump("w-01-example")
shot("w-01-example")

# 3. Check on the System tab
fg()
t = time.time()
key("ctrl+r")
ok = wait(lambda: any("Check" in (n or "") for n in window_titles()[1:]) or find("Planned interfaces"), 60, "Check window")
step("3 Check (Ctrl+R) on the System tab", time.time() - t)
time.sleep(2)
dump("w-02-check-system")
shot("w-02-check-system")
key("escape")
time.sleep(1)

# 4. Go to W101 and open it
fg()
t = time.time()
key("ctrl+p")
wait(lambda: any("Go to" in (n or "") for n in window_titles()), 20, "Go to")
typ("W101")
time.sleep(1.5)
key("return")
ok = wait(lambda: any("W101.yml" in (n or "") for n in window_titles()), 60, "W101 open (title)")
step("4 Go to W101, Enter, harness open", time.time() - t)
time.sleep(2)
dump("w-03-w101")
shot("w-03-w101")

# 5. Check the harness
t = time.time()
key("ctrl+r")
ok = wait(lambda: find("Release check"), 60, "Check ECSS rules with the release line")
step("5 Check (Ctrl+R) on W101", time.time() - t)
time.sleep(1.5)
dump("w-04-check-w101")
shot("w-04-check-w101")
key("escape")
time.sleep(1)

# 6. Export
fg()
t = time.time()
key("ctrl+e")
wait(lambda: any(n and n.startswith("Export") for n in window_titles()[1:]), 30, "Export window")
time.sleep(1.5)
dump("w-05-export-open")
shot("w-05-export-open")
eb = find("Export", 50000)  # a button named Export
t1 = time.time()
if eb is not None:
    try:
        eb.SetFocus(); time.sleep(0.3); key("space")
    except Exception as exc:
        say("export button", exc)
ok = wait(lambda: find("Exported") or find("Design rules"), 180, "Export result")
step("6 Export (Ctrl+E, Export) of W101", time.time() - t)
say(f"   of which export run {time.time() - t1:.1f} s")
time.sleep(1.5)
dump("w-06-export-done")
shot("w-06-export-done")
key("escape")
time.sleep(1)

# 7. File > Project report…
fg()
t = time.time()
key("alt+f")
time.sleep(0.8)
typ("Project r")
time.sleep(0.5)
key("return")
wait(lambda: any("Project report" in (n or "") for n in window_titles()), 30, "Project report window")
time.sleep(1.5)
dump("w-07-report-open")
shot("w-07-report-open")
wb = find("Write report", 50000)
if wb is not None:
    try:
        wb.SetFocus(); time.sleep(0.3); key("space")
    except Exception as exc:
        say("write report", exc)
save = wait(lambda: find("File name:") or find("File name"), 30, "the save dialog")
time.sleep(1)
dump("w-08-save-dialog")
shot("w-08-save-dialog")
target = Path(os.environ.get("RUNNER_TEMP", ".")) / "flatsat-report.ods"
typ(str(target))
time.sleep(0.5)
key("return")
t2 = time.time()
ok = wait(lambda: target.exists() and (find("Wrote") or find("written") or find("Report")), 300, "report written")
step("7 Project report… Write report… (to file written)", time.time() - t)
say(f"   of which writing {time.time() - t2:.1f} s; file exists {target.exists()} size {target.stat().st_size if target.exists() else 0}")
time.sleep(2)
dump("w-09-report-done")
shot("w-09-report-done")
key("escape")
time.sleep(1)

say("SUMMARY")
for n, tt in STEPS:
    say(f"  {tt:7.1f} s  {n}")
proc.kill()
