"""Throwaway (thread "Find what slows HDS down", 2027-01-01): time every command-line step of HDS
on the probe projects, with the peak memory of each process. Read-only for the product: each
step runs on a fresh copy of the project, as a new process of the given Python.

Usage: python cli.py PYTHON PROJECTS_ROOT OUT.json [project ...]

Linux: peak memory from os.wait4 (ru_maxrss). Windows: PeakWorkingSetSize of the process handle.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

py, root, out = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])
projects = sys.argv[4:] or ["ex", "s030", "m150", "l400", "w2000", "d400"]
WIN = sys.platform == "win32"
TIMEOUT = float(os.environ.get("CLI_TIMEOUT", "900"))


def peak_windows(proc: subprocess.Popen) -> float | None:
    import ctypes
    import ctypes.wintypes as wt

    class PMC(ctypes.Structure):
        _fields_ = [("cb", wt.DWORD), ("PageFaultCount", wt.DWORD),
                    ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                    ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                    ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]

    pmc = PMC()
    pmc.cb = ctypes.sizeof(PMC)
    ok = ctypes.windll.psapi.GetProcessMemoryInfo(int(proc._handle), ctypes.byref(pmc), pmc.cb)
    return round(pmc.PeakWorkingSetSize / 2**20, 1) if ok else None


WRAP = r"""
import atexit, sys
def _peak():
    if sys.platform == "win32":
        import ctypes, ctypes.wintypes as wt
        class PMC(ctypes.Structure):
            _fields_ = [("cb", wt.DWORD), ("PageFaultCount", wt.DWORD),
                        ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                        ("a", ctypes.c_size_t), ("b", ctypes.c_size_t), ("c", ctypes.c_size_t),
                        ("d", ctypes.c_size_t), ("PagefileUsage", ctypes.c_size_t),
                        ("PeakPagefileUsage", ctypes.c_size_t)]
        pmc = PMC(); pmc.cb = ctypes.sizeof(PMC)
        k32 = ctypes.windll.kernel32
        k32.GetCurrentProcess.restype = wt.HANDLE
        f = ctypes.windll.psapi.GetProcessMemoryInfo
        f.argtypes = [wt.HANDLE, ctypes.c_void_p, wt.DWORD]
        f(k32.GetCurrentProcess(), ctypes.byref(pmc), pmc.cb)
        mb = pmc.PeakWorkingSetSize / 2**20
    else:
        import resource
        mb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    sys.stdout.flush()
    sys.stderr.write("\n@@PEAK %.1f\n" % mb)
atexit.register(_peak)
from hds.cli import main
sys.exit(main(sys.argv[1:]))
"""


def run(args: list[str], cwd: Path) -> dict:
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen" if not WIN else "windows",
               PYTHONUTF8="1")
    t0 = time.perf_counter()
    proc = subprocess.Popen([py, "-c", WRAP, *args], cwd=cwd, env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if WIN:
        try:
            outb, _ = proc.communicate(timeout=TIMEOUT)
        except subprocess.TimeoutExpired:
            proc.kill()
            outb, _ = proc.communicate()
            return {"timeout": TIMEOUT}
        secs = time.perf_counter() - t0
        peak = peak_windows(proc)
        code = proc.returncode
    else:
        import threading

        buf: list[bytes] = []
        th = threading.Thread(target=lambda: buf.append(proc.stdout.read()))  # type: ignore
        th.start()
        killer = threading.Timer(TIMEOUT, proc.kill)
        killer.start()
        _pid, status, ru = os.wait4(proc.pid, 0)
        killer.cancel()
        secs = time.perf_counter() - t0
        proc.returncode = os.waitstatus_to_exitcode(status)
        th.join()
        outb = b"".join(buf)
        peak = round(ru.ru_maxrss / 1024, 1)
        code = proc.returncode
    text = outb.decode("utf-8", "replace")
    if "@@PEAK " in text:
        head, _, tail = text.rpartition("@@PEAK ")
        try:
            peak = float(tail.split()[0])  # the Python process itself (not dot)
        except (ValueError, IndexError):
            pass
        text = head
    return {"s": round(secs, 3), "peak_mb": peak, "exit": code,
            "tail": text[-300:] if code not in (0, 1) else text[-120:]}


def steps(p: Path) -> list[tuple[str, list[str], bool]]:
    """(name, args, needs a fresh copy)."""
    ymls = sorted(p.glob("*.yml"))
    big = max(ymls, key=lambda q: q.stat().st_size).name
    mid = sorted(ymls, key=lambda q: q.stat().st_size)[len(ymls) // 2].name
    blocks = (p / "system.blocks.yaml").exists()
    s: list[tuple[str, list[str], bool]] = [
        ("version", ["--version"], False),
        ("render_big", ["render", big], True),
        ("drc_big", ["drc", big], False),
        ("drc_folder", ["drc", "--project", "."], False),
        ("to_fill_in", ["drc", "--project", ".", "--to-fill-in"], False),
        ("plan_big", ["plan", big, "--force"], True),
        ("export_big", ["export", big, "--force"], True),
        ("export_big_pdf_overview_labels", ["export", big, "--force", "--pdf", "--overview-pdf"],
         True),
        ("export_mid", ["export", mid, "--force"], True),
        ("export_check_project", ["export", "--project", ".", "--check"], False),
        ("parts_used", ["parts", "used", "EX-*", "--project", "."], False),
        ("diff_two", ["diff", mid, big], False),
    ]
    if blocks:
        s += [
            ("blocks_check", ["blocks", "check", "."], False),
            ("blocks_list", ["blocks", "list", "."], False),
            ("blocks_list_ods", ["blocks", "list", ".", "--export", "probe-list.ods"], True),
            ("blocks_verify", ["blocks", "verify", "."], False),
            ("blocks_export_svg_png", ["blocks", "export", ".", "-o", "probe-out"], True),
            ("blocks_export_pdf", ["blocks", "export", ".", "--pdf", "-o", "probe-out"], True),
            ("blocks_propose", ["blocks", "propose", "."], False),
        ]
    if os.environ.get("CLI_PROJECT_EXPORT") and p.name in os.environ["CLI_PROJECT_EXPORT"].split(","):
        s.append(("export_project_all", ["export", "--project", ".", "--all", "--force"], True))
    return s


OUT: dict = {"python": py, "platform": sys.platform, "projects": {}}
for name in projects:
    src = root / name
    res: dict = {}
    shared = Path(tempfile.mkdtemp(prefix=f"cli-{name}-"))
    shutil.copytree(src, shared / name)
    for step, args, fresh in steps(src):
        if fresh:
            tmp = Path(tempfile.mkdtemp(prefix=f"cli-{name}-{step}-"))
            shutil.copytree(src, tmp / name)
            cwd = tmp / name
        else:
            cwd = shared / name
        try:
            r = run(args, cwd)
        except Exception as exc:  # noqa: BLE001 (a probe: write what failed and go on)
            r = {"error": repr(exc)}
        res[step] = r
        print(name, step, json.dumps({k: v for k, v in r.items() if k != "tail"}), flush=True)
        if fresh:
            shutil.rmtree(cwd.parent, ignore_errors=True)
        out.write_text(json.dumps(OUT | {"projects": OUT["projects"] | {name: res}}, indent=1))
    OUT["projects"][name] = res
    shutil.rmtree(shared, ignore_errors=True)
out.write_text(json.dumps(OUT, indent=1))
print("written", out)
