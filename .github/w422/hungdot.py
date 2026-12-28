"""THROWAWAY (R246): the INSTALLED frozen 6.42.0 when its Graphviz does not answer.

Usage: python hungdot.py PROGRAM_FOLDER HARNESS.yml OUT.json

The workflow puts a stand-in dot.exe (sleeps 10 min, built with csc) in graphviz\\bin of the
install. From outside the process (no probe code in the program):
1. start without a file: the start card's Graphviz text (UI Automation), and how long the window
   does not answer (SendMessageTimeout WM_NULL every 20 ms) over 35 s;
2. start with HARNESS.yml, then Ctrl+E (SendInput) after 15 s: the Export window and the
   main thread's stalls over 60 s; the UIA texts at 5 s and 50 s after Ctrl+E.
"""

from __future__ import annotations

import sys

sys.coinit_flags = 0

import ctypes  # noqa: E402
import ctypes.wintypes as wt  # noqa: E402
import json  # noqa: E402
import subprocess  # noqa: E402
import threading  # noqa: E402
import time  # noqa: E402
from pathlib import Path  # noqa: E402

import comtypes.client  # noqa: E402

comtypes.client.GetModule("UIAutomationCore.dll")
from comtypes.gen import UIAutomationClient as U  # noqa: E402

user32 = ctypes.WinDLL("user32", use_last_error=True)
uia = comtypes.client.CreateObject(U.CUIAutomation, interface=U.IUIAutomation)
EnumWindowsProc = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
CT = {getattr(U, n): n[4:-13] for n in dir(U) if n.startswith("UIA_") and n.endswith("ControlTypeId")}


def windows_of(pid: int) -> list[int]:
    found: list[int] = []

    def cb(hwnd, _l):
        p = wt.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(p))
        if p.value == pid and user32.IsWindowVisible(hwnd) and user32.GetWindowTextLengthW(hwnd) > 0:
            found.append(hwnd)
        return True

    user32.EnumWindows(EnumWindowsProc(cb), 0)
    return found


def title(hwnd: int) -> str:
    buf = ctypes.create_unicode_buffer(512)
    user32.GetWindowTextW(hwnd, buf, 512)
    return buf.value


def texts(pid: int) -> list[str]:
    out: list[str] = []
    cond = uia.CreatePropertyCondition(30002, pid)  # ProcessId
    tops = uia.GetRootElement().FindAll(2, cond)
    for i in range(tops.Length if tops else 0):
        top = tops.GetElement(i)
        out.append(f"window: {top.CurrentName!r}")
        arr = top.FindAll(4, uia.CreateTrueCondition())
        for j in range(min(arr.Length if arr else 0, 600)):
            e = arr.GetElement(j)
            try:
                if e.CurrentIsOffscreen:
                    continue
                n = e.CurrentName
                if n:
                    out.append(f"  [{CT.get(e.CurrentControlType, e.CurrentControlType)}] {n[:300]}")
            except Exception:  # noqa: BLE001
                pass
    return out


class Watch(threading.Thread):
    def __init__(self, hwnd: int, t0: float) -> None:
        super().__init__(daemon=True)
        self.hwnd, self.t0, self.stalls, self.stop = hwnd, t0, [], False

    def run(self) -> None:
        r = wt.DWORD()
        while not self.stop:
            a = time.perf_counter()
            user32.SendMessageTimeoutW(self.hwnd, 0, 0, 0, 2, 120_000, ctypes.byref(r))
            took = time.perf_counter() - a
            if took > 0.05:
                self.stalls.append((round(a - self.t0, 2), round(took * 1000)))
            time.sleep(0.02)


def start(exe: Path, args: list[str]) -> tuple[subprocess.Popen, int, float, float]:
    t0 = time.perf_counter()
    p = subprocess.Popen([str(exe), *args])
    while time.perf_counter() - t0 < 120:
        w = windows_of(p.pid)
        if w:
            return p, w[0], t0, time.perf_counter() - t0
        time.sleep(0.05)
    return p, 0, t0, -1.0


def ctrl_e(hwnd: int) -> None:
    VK_MENU, VK_CONTROL, VK_E = 0x12, 0x11, 0x45
    ke = user32.keybd_event
    ke(VK_MENU, 0, 0, 0)
    ke(VK_MENU, 0, 2, 0)
    user32.SetForegroundWindow(hwnd)
    time.sleep(0.4)
    ke(VK_CONTROL, 0, 0, 0)
    ke(VK_E, 0, 0, 0)
    ke(VK_E, 0, 2, 0)
    ke(VK_CONTROL, 0, 2, 0)


def summary(st: list) -> dict:
    return {"stalls_over_50ms": len(st), "longest_ms": max((s[1] for s in st), default=0),
            "blocked_s": round(sum(s[1] for s in st) / 1000, 2), "stalls": st[:20]}


def main() -> None:
    folder, harness, out = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
    exe = folder / "harness-design-studio-gui.exe"
    res: dict = {}

    p, hwnd, t0, tw = start(exe, [])
    res["start_window_s"] = round(tw, 2)
    w = Watch(hwnd, t0)
    w.start()
    time.sleep(12)
    res["start_texts_12s"] = texts(p.pid)
    time.sleep(23)
    res["start_texts_35s"] = texts(p.pid)
    w.stop = True
    res["start"] = summary(w.stalls)
    res["dot_processes_after_start"] = subprocess.run(
        ["tasklist", "/FI", "IMAGENAME eq dot.exe"], capture_output=True, text=True).stdout.count("dot.exe")
    subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
    time.sleep(2)

    p, hwnd, t0, tw = start(exe, [harness])
    res["file_window_s"] = round(tw, 2)
    w = Watch(hwnd, t0)
    w.start()
    time.sleep(15)
    res["title_before"] = title(hwnd)
    res["texts_before_export"] = [t for t in texts(p.pid) if "Graphviz" in t or "dot" in t or "window:" in t]
    t_e = time.perf_counter() - t0
    ctrl_e(hwnd)
    res["ctrl_e_at_s"] = round(t_e, 2)
    time.sleep(5)
    res["export_texts_5s"] = texts(p.pid)
    time.sleep(45)
    res["export_texts_50s"] = texts(p.pid)
    w.stop = True
    time.sleep(0.5)
    res["with_file"] = summary(w.stalls)
    res["stalls_after_ctrl_e"] = summary([s for s in w.stalls if s[0] >= t_e])
    subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
    out.write_text(json.dumps(res, indent=1), encoding="utf-8")
    print(json.dumps(res, indent=1))


main()
