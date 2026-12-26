"""Throwaway (Windows): time the frozen Workbench of a release zip from the outside.

Usage: python frozen.py PROGRAM_FOLDER OUT.json [FILE_TO_OPEN] [WATCH_SECONDS]

Starts bin\\hds-gui.cmd (or the GUI .exe) and measures, from outside the process:
- when its first visible top-level window appears;
- how often and how long the window does not answer (SendMessageTimeout WM_NULL, 20 ms
  polling, a call that takes over 50 ms counts as a stall of the main thread) over the watch time.
This works on the unchanged installed program (no probe code inside it).
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import json
import subprocess
import sys
import time
from pathlib import Path

user32 = ctypes.windll.user32
WM_NULL, SMTO_ABORTIFHUNG = 0x0000, 0x0002
EnumWindowsProc = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)


def windows_of(pids: set[int]) -> list[int]:
    found: list[int] = []

    def cb(hwnd, _l):
        pid = wt.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value in pids and user32.IsWindowVisible(hwnd):
            n = user32.GetWindowTextLengthW(hwnd)
            if n > 0:
                found.append(hwnd)
        return True

    user32.EnumWindows(EnumWindowsProc(cb), 0)
    return found


def title(hwnd: int) -> str:
    buf = ctypes.create_unicode_buffer(512)
    user32.GetWindowTextW(hwnd, buf, 512)
    return buf.value


def tree_pids(root: int) -> set[int]:
    try:
        return _tree_pids(root)
    except Exception:  # noqa: BLE001 (no wmic on windows-2025; one-folder PyInstaller = one process)
        return {root}


def _tree_pids(root: int) -> set[int]:
    out = subprocess.run(["wmic", "process", "get", "ProcessId,ParentProcessId"],
                         capture_output=True, text=True).stdout.split()
    pairs = [(int(out[i]), int(out[i + 1])) for i in range(2, len(out) - 1, 2)
             if out[i].isdigit() and out[i + 1].isdigit()]
    pids = {root}
    grew = True
    while grew:
        grew = False
        for parent, pid in pairs:
            if parent in pids and pid not in pids:
                pids.add(pid)
                grew = True
    return pids


def main() -> None:
    folder, out = Path(sys.argv[1]), Path(sys.argv[2])
    target = sys.argv[3] if len(sys.argv) > 3 and sys.argv[3] != "-" else None
    watch = float(sys.argv[4]) if len(sys.argv) > 4 else 30.0
    exe = next(iter(sorted(folder.rglob("harness-design-studio-gui.exe"))), None) or next(
        iter(sorted(folder.rglob("*gui*.exe"))))
    args = [str(exe)] + ([target] if target else [])
    t0 = time.perf_counter()
    proc = subprocess.Popen(args, cwd=str(Path(target).parent) if target else None)
    hwnd = None
    pids = {proc.pid}
    while time.perf_counter() - t0 < 120:
        if int(time.perf_counter() - t0) % 2 == 0:
            pids = tree_pids(proc.pid)
        wins = windows_of(pids)
        if wins:
            hwnd = wins[0]
            break
        time.sleep(0.01)
    t_window = time.perf_counter() - t0
    res: dict = {"exe": exe.name, "file": target, "window_s": round(t_window, 2),
                 "title_first": title(hwnd) if hwnd else None}
    stalls: list[tuple[float, float]] = []
    answered_at = None
    w0 = time.perf_counter()
    result = wt.DWORD()
    while hwnd and time.perf_counter() - w0 < watch:
        a = time.perf_counter()
        ok = user32.SendMessageTimeoutW(hwnd, WM_NULL, 0, 0, SMTO_ABORTIFHUNG, 10_000,
                                        ctypes.byref(result))
        took = time.perf_counter() - a
        if took > 0.05:
            stalls.append((round(a - t0, 2), round(took * 1000)))
        if not ok and not user32.IsWindow(hwnd):
            break
        time.sleep(0.02)
    # the window title once the file is open (the title names the harness)
    res["title_end"] = title(hwnd) if hwnd else None
    res["stalls_over_50ms"] = len(stalls)
    res["blocked_s"] = round(sum(s[1] for s in stalls) / 1000, 2)
    res["longest_ms"] = max((s[1] for s in stalls), default=0)
    res["last_stall_at_s"] = stalls[-1][0] if stalls else None
    res["first_stalls"] = stalls[:15]
    res["answered_steadily_after_s"] = (round(stalls[-1][0] + stalls[-1][1] / 1000, 2)
                                        if stalls else round(t_window, 2))
    subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True)
    out.write_text(json.dumps(res, indent=1))
    print(json.dumps(res))


main()
