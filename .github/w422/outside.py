"""THROWAWAY (R252): About and the User manual (Getting started) of the INSTALLED frozen 6.42.2,
driven from outside the process as a person does (SendInput keys), read as a UIA client does
(the focus, the line at the caret from the TextPattern), while NVDA runs and logs its speech.

    python outside.py PROGRAM_FOLDER OUT_FOLDER

Every step is a line "STEP <name>" in OUT/events.log with the same clock as NVDA's log, so the
speech between two steps is what NVDA said for that key."""

import ctypes
import ctypes.wintypes as wt
import subprocess
import sys
import time
from pathlib import Path

FOLDER, OUTDIR = Path(sys.argv[1]), Path(sys.argv[2])
sys.argv = [sys.argv[0], "outside", str(OUTDIR)]
sys.path.insert(0, str(Path(__file__).parent))
import reader as R  # noqa: E402  (UIA client: log, describe, caret, dump, handlers)

user32 = ctypes.WinDLL("user32", use_last_error=True)
EnumWindowsProc = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
VK = {"down": 0x28, "up": 0x26, "tab": 0x09, "esc": 0x1B, "enter": 0x0D, "home": 0x24,
      "end": 0x23, "ctrl": 0x11, "alt": 0x12, "shift": 0x10, "f1": 0x70, "h": 0x48, "a": 0x41}
EXT = {0x28, 0x26, 0x24, 0x23}


def windows_of(pid):
    found = []

    def cb(hwnd, _l):
        p = wt.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(p))
        if p.value == pid and user32.IsWindowVisible(hwnd) and user32.GetWindowTextLengthW(hwnd) > 0:
            found.append(hwnd)
        return True

    user32.EnumWindows(EnumWindowsProc(cb), 0)
    return found


def title(h):
    b = ctypes.create_unicode_buffer(256)
    user32.GetWindowTextW(h, b, 256)
    return b.value


def press(combo, wait=0.7):
    vks = [VK[k] for k in combo.split("+")]
    R.log(f"STEP   key {combo}")
    ke = user32.keybd_event
    for v in vks:
        ke(v, 0, 1 if v in EXT else 0, 0)
    for v in reversed(vks):
        ke(v, 0, (1 if v in EXT else 0) | 2, 0)
    time.sleep(wait)


def fore(h):
    user32.keybd_event(0x12, 0, 0, 0)
    user32.keybd_event(0x12, 0, 2, 0)
    user32.SetForegroundWindow(h)
    time.sleep(0.5)


def line_at_caret():
    try:
        e = R.uia.GetFocusedElement()
        tp = e.GetCurrentPattern(10014).QueryInterface(R.U.IUIAutomationTextPattern)
        r = tp.GetSelection().GetElement(0).Clone()
        r.ExpandToEnclosingUnit(3)
        return r.GetText(-1)
    except Exception as exc:  # noqa: BLE001
        return f"<{type(exc).__name__}>"


def focused():
    try:
        return R.describe(R.uia.GetFocusedElement())
    except Exception as exc:  # noqa: BLE001
        return f"<{type(exc).__name__}>"


def find_aid(part):
    for w in R.child_windows():
        arr = w.FindAll(4, R.uia.CreateTrueCondition())
        for i in range(arr.Length if arr else 0):
            e = arr.GetElement(i)
            try:
                if part in (e.CurrentAutomationId or ""):
                    return e
            except Exception:  # noqa: BLE001
                pass
    return None


def walk_lines(tag, key, most):
    """Press `key` until the line at the caret stays the same three times; log each line."""
    lines, same = [], 0
    first = line_at_caret()
    R.log(f"LINE   {tag} start: {first!r}")
    lines.append(first)
    for i in range(most):
        press(key, 0.6)
        ln = line_at_caret()
        R.log(f"LINE   {tag} {key} {i + 1}: {ln!r}")
        same = same + 1 if ln == lines[-1] else 0
        lines.append(ln)
        if same >= 7:
            break
    return lines


def main():
    exe = FOLDER / "harness-design-studio-gui.exe"
    handlers = R.register()  # noqa: F841 (kept alive)
    p = subprocess.Popen([str(exe)])
    R.CHILD_PID[0] = p.pid
    t0 = time.time()
    while not windows_of(p.pid) and time.time() - t0 < 90:
        time.sleep(0.2)
    main_h = windows_of(p.pid)[0]
    R.log(f"STEP   window up after {time.time() - t0:.1f} s: {title(main_h)!r}")
    time.sleep(10)
    fore(main_h)
    R.log("STEP   focus at start: " + focused())

    # About by the keyboard: Alt+H opens Help, Up goes to its last item (About), Enter
    press("alt+h", 1.2)
    press("up", 0.8)
    R.log("STEP   menu item: " + focused())
    press("enter", 2.5)
    tops = [title(h) for h in windows_of(p.pid)]
    R.log(f"STEP   windows after About: {tops}")
    R.dump("w422-about-open")
    R.log("STEP   About focus: " + focused())
    down = walk_lines("about", "down", 50)
    press("ctrl+end", 1.0)
    R.log(f"LINE   about ctrl+end: {line_at_caret()!r}")
    up = walk_lines("about", "up", 8)
    press("ctrl+home", 1.0)
    R.log(f"LINE   about ctrl+home: {line_at_caret()!r}")
    press("tab", 1.0)
    R.log("STEP   About Tab: " + focused())
    press("shift+tab", 1.0)
    R.log("STEP   About Shift+Tab: " + focused())
    seen = [ln for i, ln in enumerate(down) if i == 0 or ln != down[i - 1]]
    R.log("RESULT about distinct lines by Down: " + str(len(seen)))
    R.log("RESULT about lines read twice in a row by Down (end excluded): "
          + str(sum(1 for i in range(1, len(down) - 2) if down[i] == down[i - 1])))
    (OUTDIR / "about-lines.txt").write_text("\n".join(repr(x) for x in down) + "\n--- up\n"
                                            + "\n".join(repr(x) for x in up), encoding="utf-8")
    press("esc", 1.5)
    R.log(f"STEP   windows after Esc: {[title(h) for h in windows_of(p.pid)]}")

    # the User manual from the start card (F1): the Getting started page
    fore(main_h)
    press("f1", 4.0)
    R.log(f"STEP   windows after F1: {[title(h) for h in windows_of(p.pid)]}")
    R.dump("w422-manual-open")
    R.log("STEP   manual focus: " + focused())
    for i in range(6):
        press("tab", 0.8)
        R.log(f"STEP   manual Tab {i + 1}: " + focused())
    page = find_aid("manual_page")
    if page is not None:
        try:
            page.SetFocus()
            time.sleep(0.8)
        except Exception as exc:  # noqa: BLE001
            R.log(f"STEP   page SetFocus: {exc}")
    R.log("STEP   manual page focus: " + focused())
    walk_lines("manual", "down", 12)
    press("esc", 1.5)
    R.log(f"STEP   windows after Esc: {[title(h) for h in windows_of(p.pid)]}")
    time.sleep(1)
    subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
    R.log("STEP   done")


main()
