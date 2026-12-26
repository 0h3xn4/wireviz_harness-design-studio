# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The offline audit: run hds with the network blocked and report every attempt to use it.

Two targets:
- the source (default): each step runs `hds` from this checkout in its own Python process;
- an installed program (`--installed PROGRAM`, for example /usr/bin/harness-design-studio of the
  .deb): each step runs that program as a user does.

The lanes (each one adds evidence to the same report):

1. The audit hook (source only). Before the step's code is imported, the Python process installs
   an audit hook (`sys.addaudithook`, PEP 578). The hook records and BLOCKS (raises
   PermissionError):
   - sockets: socket.__new__ of a network family, socket.connect, socket.bind, socket.sendto,
     socket.sendmsg, and the name look-ups (getaddrinfo, gethostbyname, gethostbyaddr,
     getnameinfo);
   - the network clients of the standard library: urllib.Request, http.client, ftplib, smtplib,
     poplib, imaplib, nntplib, telnetlib;
   - webbrowser.open, os.startfile, Qt's QDesktopServices.openUrl (replaced by a recorder);
   - programs: subprocess.Popen, os.system, os.exec*, os.spawn*, os.posix_spawn, except the
     programs in tools/offline_audit_allow.json (only Graphviz `dot`) and the exact command lines
     in it (only the Windows version probe `cmd /c "ver"` of the standard library);
   - the import of Qt's network modules (QtNetwork, QtWebEngine*, QtWebSockets).
   At the end, each step writes the list of the native libraries (DLLs) loaded in its process.
2. strace (`--strace`, Linux; always on with `--installed` on Linux). Each step runs under
   `strace -f`. The report lists the files that the step opened, the libraries that it loaded,
   the programs that it started and each socket call. It fails on a connect, sendto, sendmsg or
   bind to an address that is not local (not AF_UNIX, AF_NETLINK or loopback), on any DNS packet
   (port 53, also to the local resolver), on a program other than the allowed ones, and on an
   opened file outside the work folder that no `path` entry of the allow-list names.
3. The network namespace (`--netns`, Linux): each step runs without a network (`unshare -rn`).
4. Canaries (the default steps). The fixture is copied with unique canary strings in the design
   data: the harness name (file name and title), a signal name and the sidecar notes. After the
   run, the audit scans every file written outside the project folder (the HOME, temp and XDG
   folders of the steps, and the system temp folders, the real HOME; on Windows APPDATA,
   LOCALAPPDATA, TEMP and the registry keys of HKCU\\Software) and fails when a canary is found
   there, except in a place that a `canary` entry of the allow-list names. The scan follows no
   symbolic link and no Windows junction (AppData\\Local holds junctions that point back to it).
5. Windows evidence (tools/offline_audit_windows.py --windows-evidence): firewall block rules,
   the Windows Filtering Platform and process-creation events of the run.

The steps (on a copy of the fixture tests/fixtures/bench.yml): `hds export`, `hds drc`, `hds plan`,
`hds blocks export` of a block diagram with pictures (one team SVG refers to a URL that holds a
canary: it is refused, never fetched) and the Workbench (offscreen, closed after --gui-seconds).
A static scan of src/hds and src/wireviz looks for imports of network modules and for calls that
open a URL (source only).

Limits: the audit hook sees Python code only. Native code (Qt's own C++ code, Graphviz) is seen by
strace, the network namespace and, on Windows, the firewall and its events.

Report: a text summary on stdout (`--json`: the JSON report). `--out FILE.json` writes the JSON
report and a Markdown summary next to it (FILE.md).

Exit code: 0 clean, 1 a network attempt or another finding (static scan, file, program, canary),
2 the audit is incomplete (a step failed for another reason, so the code it should have exercised
did not run).

Usage:
  python tools/offline_audit.py [--json] [--strace] [--netns] [--gui-seconds S] [--require-gui]
                                [--out FILE.json] [--installed PROGRAM]
  python tools/offline_audit.py --script some_script.py     # audit a script instead of the steps
"""

from __future__ import annotations

import argparse
import ast
import fnmatch
import importlib
import ipaddress
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
ALLOW_FILE = Path(__file__).resolve().with_name("offline_audit_allow.json")
FIXTURE = ROOT / "tests" / "fixtures" / "bench.yml"
STEP_TIMEOUT_S = 600
REPORT_VERSION = 2

# Modules a file of hds or wireviz must not import (the same list as tests/test_offline.py)
NETWORK_MODULES = (
    "socket", "ssl", "http", "urllib", "urllib3", "requests", "httpx", "aiohttp", "ftplib",
    "smtplib", "poplib", "imaplib", "nntplib", "telnetlib", "xmlrpc", "webbrowser", "websocket",
    "websockets", "asyncio", "PySide6.QtNetwork", "PySide6.QtNetworkAuth",
    "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtWebSockets",
    "PySide6.QtWebChannel",
)  # fmt: skip
NETWORK_CALLS = ("openUrl", "urlopen")
# A run-time import of these is a finding (the standard library imports `socket` by itself at times,
# so plain socket imports are reported as information only).
QT_NETWORK_IMPORTS = (
    "PySide6.QtNetwork", "PySide6.QtNetworkAuth", "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets", "PySide6.QtWebSockets", "PySide6.QtWebChannel",
)  # fmt: skip
# Loaded native libraries whose purpose is the network: shown in the report (information; the
# package build refuses those of hds, tools/freeze.py REFUSED_FILES)
NETWORK_LIBRARY = re.compile(
    r"(qt6?network|qtnetwork|qt6?web|_ssl|libssl|winhttp|wininet|libcurl|krb5|gssapi)", re.I
)
CANARY_PREFIX = "hdscanary"
STRACE_CALLS = "%network,open,openat,openat2,creat,execve,execveat"


# ---- the child side: the audit hook --------------------------------------------------------------
# This function runs in the audited process. It uses only `sys`, `os` and `json`, which are imported
# before the hook is installed.
def _split_command(line: str) -> tuple[str, str]:
    """A Windows command line -> (program, the rest). The first word may be quoted, as
    `subprocess` writes a program path with a space:
    `"C:\\Program Files\\Git\\bin\\git.EXE" -C ...`."""
    line = line.lstrip()
    if line.startswith('"'):
        end = line.find('"', 1)
        if end < 0:
            return line[1:], ""
        return line[1:end], line[end + 1 :].lstrip()
    parts = line.split(None, 1)
    return (parts[0], parts[1]) if len(parts) == 2 else (parts[0] if parts else "", "")


def install_hook(log_path: str, programs: list[str], commands: list[str] | None = None) -> None:
    allowed = {p.lower() for p in programs}
    allowed_lines = {c.lower() for c in commands or []}
    state = {"busy": False}
    network_events = {
        "socket.connect", "socket.bind", "socket.sendto", "socket.sendmsg", "socket.getaddrinfo",
        "socket.gethostbyname", "socket.gethostbyaddr", "socket.getnameinfo",
        "urllib.Request", "http.client.connect", "http.client.send", "ftplib.connect",
        "smtplib.connect", "poplib.connect", "imaplib.open", "nntplib.connect",
        "telnetlib.Telnet.open", "webbrowser.open", "os.startfile", "os.startfile/2",
    }  # fmt: skip
    local_families = {"AF_UNIX"}

    def program_name(prog: Any) -> str:
        if isinstance(prog, (bytes, bytearray)):
            prog = os.fsdecode(bytes(prog))
        name = str(prog).replace("\\", "/").rsplit("/", 1)[-1].lower()  # also a Windows path
        return name[:-4] if name.endswith(".exe") else name

    def first(args: Any) -> Any:
        if isinstance(args, (bytes, bytearray)):
            args = os.fsdecode(bytes(args))
        if isinstance(args, str):  # Windows: one command line
            return _split_command(args)[0]
        try:
            return list(args)[0]
        except (TypeError, IndexError):
            return ""

    def command_line(prog: Any, argv: Any) -> str:
        """`C:\\Windows\\system32\\cmd.exe /c "ver"` -> `cmd /c "ver"`: the program name and its
        arguments, as an allowed command line is written."""
        if isinstance(argv, (bytes, bytearray)):
            argv = os.fsdecode(bytes(argv))
        if isinstance(argv, str):
            rest = _split_command(argv)[1]
        else:
            rest = " ".join(str(a) for a in list(argv)[1:])
        return f"{program_name(prog)} {rest}".strip().lower()

    def write(kind: str, event: str, detail: str, blocked: bool) -> None:
        line = {"kind": kind, "event": event, "detail": detail[:500], "blocked": blocked}
        with open(log_path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(line) + "\n")

    def judge(event: str, args: tuple[Any, ...]) -> tuple[str, str] | None:
        """(kind, detail) of what the event is; kind "network" or "program" blocks it."""
        if event in network_events:
            return "network", repr(args)
        if event == "socket.__new__":
            family = getattr(args[1], "name", str(args[1])) if len(args) > 1 else "?"
            if family in local_families or family == "1":  # AF_UNIX is 1 on Linux and Windows
                return None
            return "network", f"socket family {family}"
        if event == "subprocess.Popen":
            executable, argv = args[0], args[1]
            prog = executable or first(argv)
            if program_name(prog) in allowed or command_line(prog, argv) in allowed_lines:
                return "allowed", f"{prog} {argv!r}"
            return "program", f"{prog} {argv!r}"
        if event in ("os.system", "os.exec", "os.spawn", "os.posix_spawn"):
            if event == "os.system":
                prog = first(args[0])
            elif event == "os.spawn":
                prog = args[1]
            else:
                prog = args[0]
            if event != "os.system" and program_name(prog) in allowed:
                return "allowed", repr(args[:2])
            return "program", f"{event} {args[:2]!r}"
        if event == "import" and args and isinstance(args[0], str):
            mod = args[0]
            if any(mod == q or mod.startswith(q + ".") for q in QT_NETWORK_IMPORTS):
                return "network", f"{mod} (imported by {importer()})"
            if mod in ("socket", "ssl", "http.client", "urllib.request", "webbrowser"):
                return "loaded", f"{mod} (imported by {importer()})"
        return None

    def importer() -> str:
        """The first frame outside the import machinery: who asked for the module."""
        frame: Any = sys._getframe(2)
        while frame is not None:
            name = frame.f_code.co_filename
            if not name.startswith("<frozen") and name != __file__:
                return f"{name}:{frame.f_lineno}"
            frame = frame.f_back
        return "?"

    def hook(event: str, args: tuple[Any, ...]) -> None:
        if state["busy"]:
            return
        state["busy"] = True
        try:
            try:
                verdict = judge(event, args)
            except Exception as exc:  # a strange event must not break the program
                verdict = ("note", f"hook could not judge the event: {exc!r}")
            if verdict is None:
                return
            kind, detail = verdict
            blocked = kind in ("network", "program")
            write(kind, event, detail, blocked)
        finally:
            state["busy"] = False
        if blocked:
            raise PermissionError(f"offline audit: {event} is blocked ({detail[:120]})")

    sys.addaudithook(hook)


def _patch_webbrowser() -> None:
    """`webbrowser.open` raises its audit event only when a browser is registered; on a runner
    without one it returns False silently. Replace it so that every call is seen."""
    webbrowser = importlib.import_module("webbrowser")  # imported to be replaced, never used

    def open_url(url: str, *_args: Any, **_kwargs: Any) -> bool:
        sys.audit("webbrowser.open", url)
        return False

    for name in ("open", "open_new", "open_new_tab"):
        setattr(webbrowser, name, open_url)


def loaded_modules(pid: int | None = None) -> list[str]:
    """The native libraries (DLLs, shared objects) loaded in a process (default: this one):
    /proc/<pid>/maps on Linux, EnumProcessModulesEx on Windows. Empty when it cannot be read."""
    if sys.platform.startswith("linux"):
        try:
            with open(f"/proc/{pid or 'self'}/maps", encoding="utf-8", errors="replace") as fh:
                lines = fh.read().splitlines()
        except OSError:
            return []
        found = {ln.split(None, 5)[5] for ln in lines if len(ln.split(None, 5)) == 6}
        return sorted(p for p in found if p.startswith("/") and ".so" in p.rsplit("/", 1)[-1])
    if sys.platform == "win32":
        return _windows_modules(pid)
    return []


def _windows_modules(pid: int | None) -> list[str]:
    import ctypes
    from ctypes import wintypes

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)  # type: ignore[attr-defined]
    psapi = ctypes.WinDLL("psapi", use_last_error=True)  # type: ignore[attr-defined]
    k32.OpenProcess.restype = wintypes.HANDLE
    k32.GetCurrentProcess.restype = wintypes.HANDLE
    psapi.EnumProcessModulesEx.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.HMODULE),
                                           wintypes.DWORD, ctypes.POINTER(wintypes.DWORD),
                                           wintypes.DWORD]  # fmt: skip
    psapi.GetModuleFileNameExW.argtypes = [wintypes.HANDLE, wintypes.HMODULE, wintypes.LPWSTR,
                                           wintypes.DWORD]  # fmt: skip
    if pid is None:
        handle, close = k32.GetCurrentProcess(), False
    else:
        handle, close = k32.OpenProcess(0x0410, False, pid), True  # QUERY_INFORMATION | VM_READ
        if not handle:
            return []
    try:
        mods = (wintypes.HMODULE * 4096)()
        need = wintypes.DWORD()
        if not psapi.EnumProcessModulesEx(handle, mods, ctypes.sizeof(mods), ctypes.byref(need), 3):
            return []
        count = min(need.value // ctypes.sizeof(wintypes.HMODULE), 4096)
        out = []
        for i in range(count):
            buf = ctypes.create_unicode_buffer(1024)
            if psapi.GetModuleFileNameExW(handle, mods[i], buf, 1024):
                out.append(buf.value)
        return sorted(set(out), key=str.lower)
    finally:
        if close:
            k32.CloseHandle(handle)


def _child(config_path: str) -> int:
    """Run one step (in the audited process)."""
    with open(config_path, encoding="utf-8") as fh:
        cfg = json.load(fh)
    for p in reversed(cfg.get("sys_path", [])):
        sys.path.insert(0, p)
    _patch_webbrowser()
    install_hook(cfg["log"], cfg["programs"], cfg.get("commands", []))
    try:
        return _run_child(cfg)
    finally:
        if cfg.get("modules"):
            with open(cfg["modules"], "w", encoding="utf-8") as fh:
                json.dump(loaded_modules(), fh)


def _run_child(cfg: dict[str, Any]) -> int:
    kind = cfg["kind"]
    if kind == "script":
        import runpy

        sys.argv = [cfg["script"], *cfg.get("argv", [])]
        try:
            runpy.run_path(cfg["script"], run_name="__main__")
        except SystemExit as exc:
            return exc.code if isinstance(exc.code, int) else (0 if exc.code is None else 1)
        return 0
    if kind == "cli":
        from hds.cli import main

        return int(main(cfg["argv"]) or 0)
    if kind == "gui":
        return _gui(cfg)
    raise SystemExit(f"unknown step kind {kind}")


def _gui(cfg: dict[str, Any]) -> int:
    """Start the Workbench offscreen, close it after a while (an import error of Qt itself = 3)."""
    try:
        from PySide6.QtCore import QCoreApplication, QTimer
        from PySide6.QtGui import QDesktopServices
        from PySide6.QtWidgets import QApplication
    except ImportError as exc:
        print(f"skip: PySide6 is not installed ({exc})")
        return 3
    try:
        import hds.gui.app as app
    except ModuleNotFoundError as exc:
        if exc.name in ("hds.gui.app", "hds.gui"):
            print(f"skip: {exc}")
            return 3
        raise

    def open_url(url: Any) -> bool:  # Qt's call does not go through Python's audit hooks
        sys.audit("webbrowser.open", str(url.toString() if hasattr(url, "toString") else url))
        return False

    QDesktopServices.openUrl = staticmethod(open_url)  # type: ignore[method-assign]
    original_exec = QApplication.exec
    ms = int(float(cfg.get("seconds", 3)) * 1000)

    def exec_with_timeout(*_args: Any) -> int:
        QTimer.singleShot(ms, QCoreApplication.quit)
        return int(original_exec())

    QApplication.exec = exec_with_timeout  # type: ignore[method-assign]
    QCoreApplication.exec = exec_with_timeout  # type: ignore[method-assign]
    return int(app.main(cfg["argv"]) or 0)


# ---- the parent side -----------------------------------------------------------------------------
@dataclass
class StepResult:
    name: str
    command: list[str]
    exit_code: int | None
    status: str  # "ok", "network", "failed", "skipped"
    events: list[dict[str, Any]] = field(default_factory=list)
    output: str = ""
    modules: list[str] = field(default_factory=list)
    trace: dict[str, Any] | None = None  # the strace summary of the step

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "name": self.name,
            "command": self.command,
            "exit_code": self.exit_code,
            "status": self.status,
            "events": self.events,
            "output_tail": self.output[-2000:] if self.status != "ok" else "",
            "modules": self.modules,
            "network_modules": [m for m in self.modules if NETWORK_LIBRARY.search(_base(m))],
        }
        if self.trace is not None:
            out["strace"] = {
                "files_opened": len(self.trace["opened"]),
                "files_not_opened": self.trace["failed_opens"],
                "programs": self.trace["programs"],
                "sockets": self.trace["sockets"],
                "network_calls": self.trace["network"],
            }
        return out


@dataclass
class Step:
    name: str
    kind: str  # cli, gui, script
    argv: list[str]
    expected: tuple[int, ...] = (0,)
    script: str = ""
    seconds: float = 3.0


def _base(path: str) -> str:
    return path.replace("\\", "/").rsplit("/", 1)[-1]


# ---- the allow-list ------------------------------------------------------------------------------
# kind -> the keys an entry of that kind needs (besides its reason)
ALLOW_KEYS = {
    "program": ("name",),
    "command": ("line",),
    "path": ("pattern", "access"),
    "canary": ("pattern",),
}


def _allow_entries(path: Path) -> list[dict[str, Any]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    entries = list(data.get("allow", []))
    for entry in entries:
        keys = ALLOW_KEYS.get(str(entry.get("kind")))
        if keys is None or any(not entry.get(k) for k in keys) or not entry.get("reason"):
            raise ValueError(
                f"{path}: every entry needs kind 'program' (with a name), 'command' (with a "
                f"line), 'path' (with a pattern and an access) or 'canary' (with a pattern), and "
                f"a reason: {entry}"
            )
        if entry["kind"] == "path" and entry["access"] not in ("read", "write"):
            raise ValueError(f"{path}: the access of a path entry is 'read' or 'write': {entry}")
    return entries


def load_allow(path: Path = ALLOW_FILE) -> list[str]:
    """The programs a step may start (the `kind: program` entries, each with a reason)."""
    return [str(e["name"]) for e in _allow_entries(path) if e["kind"] == "program"]


def load_allow_commands(path: Path = ALLOW_FILE) -> list[str]:
    """The exact command lines a step may start (the `kind: command` entries, each with a reason),
    written as `<program> <arguments>`, for example `cmd /c "ver"`. Only that line is allowed, not
    the program with other arguments."""
    return [str(e["line"]) for e in _allow_entries(path) if e["kind"] == "command"]


def load_allow_paths(path: Path = ALLOW_FILE) -> list[dict[str, Any]]:
    """The files outside the work folder that a step may open (strace lane): `kind: path`, a glob
    `pattern` (`*` also matches `/`), `access` `read` or `write` (write includes read), a reason."""
    return [e for e in _allow_entries(path) if e["kind"] == "path"]


def load_allow_canaries(path: Path = ALLOW_FILE) -> list[dict[str, Any]]:
    """The places outside the project where a canary may be found: `kind: canary`, a glob
    `pattern` on `<ROOT LABEL>/<path in the root>` (for example `HOME/.cache/*`), a reason."""
    return [e for e in _allow_entries(path) if e["kind"] == "canary"]


def _netns_prefix() -> list[str]:
    """`unshare -rn`, if it works here (Linux only)."""
    if not sys.platform.startswith("linux") or not shutil.which("unshare"):
        raise SystemExit("--netns needs `unshare` (util-linux) on Linux")
    probe = subprocess.run(
        ["unshare", "-rn", "true"], capture_output=True, text=True, check=False, timeout=30
    )
    if probe.returncode != 0:
        raise SystemExit(f"--netns: unshare -rn does not work here: {probe.stderr.strip()}")
    return ["unshare", "-rn"]


# ---- the strace lane -----------------------------------------------------------------------------
_CALL = re.compile(
    r"^(?P<call>\w+)\((?P<args>.*)\)\s+=\s+(?P<ret>-?\d+|\?|0x[0-9a-f]+)(?P<deco><.*?>+)?"
    r"(?:\s+(?P<err>E[A-Z0-9]+)\b.*)?$"
)
_STRING = re.compile(r'"((?:[^"\\]|\\.)*)"')
_ESCAPE = re.compile(rb"\\(x[0-9a-fA-F]{2}|[0-7]{1,3}|.)")
_FAMILY = re.compile(r"sa_family=(AF_\w+)([^{}]*)")
_SOCKET_FD = re.compile(r"<(TCP|UDP|TCPv6|UDPv6|UDPLITE|UDPLITEv6|SCTP|SCTPv6):\[([^\]]*)\]>")
NET_CALLS = ("connect", "sendto", "sendmsg", "sendmmsg", "bind")
WRITE_FLAGS = ("O_WRONLY", "O_RDWR", "O_CREAT", "O_TRUNC", "O_APPEND")


def strace_prefix(log: Path) -> list[str]:
    """strace of a step and of every process it starts, one log file per process."""
    exe = shutil.which("strace")
    if not exe:
        raise SystemExit("--strace needs strace (sudo apt-get install strace)")
    return [exe, "-f", "-ff", "-qq", "-yy", "-s", "256", "-e", "signal=none",
            "-e", f"trace={STRACE_CALLS}", "-o", str(log), "--"]  # fmt: skip


def _unescape(text: str) -> str:
    """A string as strace prints it (C escapes) -> the text."""

    def one(m: re.Match[bytes]) -> bytes:
        s = m.group(1)
        if s[:1] == b"x":
            return bytes([int(s[1:], 16)])
        if s[:1].isdigit():
            return bytes([int(s, 8) & 0xFF])
        return {b"n": b"\n", b"t": b"\t", b"r": b"\r", b"v": b"\v", b"f": b"\f"}.get(s, s)

    raw = _ESCAPE.sub(one, text.encode("utf-8", "surrogateescape"))
    return raw.decode("utf-8", "surrogateescape")


def _deco_path(deco: str | None) -> str | None:
    """The path of `-yy` decoration `<\\/usr/lib/x.so>` (also `</dev/null<char 1:3>>`)."""
    if not deco or not deco.startswith("</"):
        return None
    inner = deco[1:-1]
    inner = re.sub(r"<(char|block) [^>]*>$", "", inner)
    return _unescape(inner)


def _addresses(call: str, args: str) -> list[dict[str, Any]]:
    """The socket addresses of a network call (from the sockaddr and from the -yy decoration of
    a connected socket)."""
    out: list[dict[str, Any]] = []
    for fam, body in _FAMILY.findall(args):
        host, port = "", None
        if fam == "AF_INET":
            m = re.search(r'sin_addr=inet_addr\("([^"]+)"\)', body)
            host = m.group(1) if m else ""
            p = re.search(r"sin_port=htons\((\d+)\)", body)
            port = int(p.group(1)) if p else None
        elif fam == "AF_INET6":
            m = re.search(r'inet_pton\(AF_INET6, "([^"]+)"', body)
            host = m.group(1) if m else ""
            p = re.search(r"sin6_port=htons\((\d+)\)", body)
            port = int(p.group(1)) if p else None
        elif fam == "AF_UNIX":
            m = re.search(r'sun_path=(@?)"((?:[^"\\]|\\.)*)"', body)
            host = (m.group(1) + _unescape(m.group(2))) if m else ""
        out.append({"call": call, "family": fam, "address": host, "port": port})
    if call != "bind":
        for proto, ends in _SOCKET_FD.findall(args.split(",", 1)[0]):
            if "->" not in ends:
                continue
            peer = ends.split("->", 1)[1]
            host, _, port = peer.rpartition(":")
            fam = "AF_INET6" if proto.endswith("v6") else "AF_INET"
            out.append({"call": call, "family": fam, "address": host.strip("[]"),
                        "port": int(port) if port.isdigit() else None})  # fmt: skip
    return out


def network_verdict(call: str, family: str, address: str, port: int | None) -> str:
    """`local` or `network`: a call to an address that is not on this computer, or DNS."""
    if family not in ("AF_INET", "AF_INET6"):
        return "local"  # AF_UNIX, AF_NETLINK, AF_UNSPEC: this computer only
    if port == 53:
        return "network"  # a name look-up, also through the local resolver (127.0.0.53)
    try:
        ip = ipaddress.ip_address(address.split("%", 1)[0])
    except ValueError:
        return "network"
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    if ip.is_loopback:
        return "local"
    return "network"  # also bind to 0.0.0.0 (all interfaces): a server


def parse_strace(lines: list[str], cwd: str) -> dict[str, Any]:
    """What one process did, from its strace log: files opened (path -> read or write), the
    number of opens that failed, programs started, sockets made and network calls."""
    opened: dict[str, str] = {}
    failed = 0
    programs: list[str] = []
    sockets: list[str] = []
    network: list[dict[str, Any]] = []
    for line in lines:
        m = _CALL.match(line.strip())
        if not m:
            continue
        call, args, ret = m.group("call"), m.group("args"), m.group("ret")
        ok = ret not in ("?",) and not ret.startswith("-")
        if call in ("open", "openat", "openat2", "creat"):
            if not ok:
                failed += 1
                continue
            path = _deco_path(m.group("deco"))
            if path is None:
                s = _STRING.search(args)
                path = _unescape(s.group(1)) if s else ""
                if path and not path.startswith("/"):
                    d = re.match(r"(?:\d+|AT_FDCWD)<(/[^>]*)>", args)
                    path = os.path.join(_unescape(d.group(1)) if d else cwd, path)
            first = _STRING.search(args)
            flags = args[first.end() :] if first else args
            write = call == "creat" or any(f in flags for f in WRITE_FLAGS)
            if write or path not in opened:
                opened[path] = "write" if write or opened.get(path) == "write" else "read"
        elif call in ("execve", "execveat") and ok:
            s = _STRING.search(args)
            if s:
                programs.append(_unescape(s.group(1)))
        elif call == "socket":
            fam = args.split(",", 1)[0].strip()
            sockets.append(fam)
        elif call in NET_CALLS:
            for addr in _addresses(call, args):
                addr["result"] = "ok" if ok else (m.group("err") or ret)
                addr["verdict"] = network_verdict(call, addr["family"], addr["address"],
                                                  addr["port"])  # fmt: skip
                network.append(addr)
    return {"opened": opened, "failed_opens": failed, "programs": programs, "sockets": sockets,
            "network": network}  # fmt: skip


def read_strace(log: Path, cwd: str) -> dict[str, Any]:
    """The summary of all processes of a step (the files log.<pid>)."""
    total: dict[str, Any] = {"opened": {}, "failed_opens": 0, "programs": [], "sockets": [],
                             "network": []}  # fmt: skip
    for path in sorted(log.parent.glob(log.name + ".*")):
        one = parse_strace(path.read_text(encoding="utf-8", errors="replace").splitlines(), cwd)
        for p, how in one["opened"].items():
            if how == "write" or p not in total["opened"]:
                total["opened"][p] = how
        total["failed_opens"] += one["failed_opens"]
        total["programs"] += one["programs"]
        total["network"] += one["network"]
        total["sockets"] += one["sockets"]
    total["sockets"] = sorted(set(total["sockets"]))
    return total


def path_matches(path: str, pattern: str) -> bool:
    """A glob of the allow-list on a path; `/folder/*` also names the folder itself."""
    if pattern.endswith("/*") and path == pattern[:-2]:
        return True
    return fnmatch.fnmatchcase(path, pattern)


def _under(path: str, roots: list[str]) -> bool:
    return any(path == r or path.startswith(r.rstrip("/") + "/") for r in roots)


def judge_trace(
    steps: list[StepResult],
    *,
    inside: list[str],
    program_roots: list[str],
    own_programs: list[str],
    programs: list[str],
    allow_paths: list[dict[str, Any]],
) -> dict[str, Any]:
    """The strace lane of the whole audit: the files outside the work folder by allow entry, the
    libraries, the programs, the network calls, and the findings."""
    findings: list[str] = []
    network: list[str] = []
    by_entry: dict[int, dict[str, Any]] = {}
    program_files = 0
    inside_read, inside_written = 0, set()
    libraries: set[str] = set()
    started: set[str] = set()
    calls: list[dict[str, Any]] = []
    own = {os.path.realpath(p) for p in own_programs}
    for step in steps:
        tr = step.trace
        if tr is None:
            continue
        for path, how in sorted(tr["opened"].items()):
            name = _base(path)
            if re.search(r"\.so(\.\d+)*$", name):
                libraries.add(path)
            if _under(path, inside):
                if how == "write":
                    inside_written.add(path)
                else:
                    inside_read += 1
                continue
            if how == "read" and _under(path, program_roots):
                program_files += 1
                continue
            for i, entry in enumerate(allow_paths):
                if path_matches(path, entry["pattern"]) and (
                    how == "read" or entry["access"] == "write"
                ):
                    slot = by_entry.setdefault(i, {**entry, "count": 0, "examples": []})
                    slot["count"] += 1
                    if len(slot["examples"]) < 5:
                        slot["examples"].append(path)
                    break
            else:
                findings.append(f"{step.name}: {how} outside the work folder: {path}")
        for prog in tr["programs"]:
            started.add(prog)
            if os.path.realpath(prog) in own or _base(prog).lower() in programs:
                continue
            findings.append(f"{step.name}: started a program that is not allowed: {prog}")
        for call in tr["network"]:
            calls.append({"step": step.name, **call})
            if call["verdict"] == "network":
                network.append(
                    f"{step.name}: network: {call['call']} {call['family']} "
                    f"{call['address']}:{call['port']} ({call['result']})"
                )
    root = os.path.commonpath(inside) if inside else ""
    return {
        "files_outside": [by_entry[i] for i in sorted(by_entry)],
        "program_files_read": program_files,
        "program_roots": program_roots,
        "work_folder": {"files_read": inside_read,
                        "files_written": sorted(os.path.relpath(p, root) for p in inside_written)},
        "libraries": sorted(libraries),
        "programs": sorted(started),
        "network_calls": calls,
        "network_findings": network,
        "findings": findings,
    }  # fmt: skip


# ---- canaries ------------------------------------------------------------------------------------
def make_canaries() -> dict[str, str]:
    """Unique strings for one run; each holds the token (the scan looks for the token)."""
    token = f"{CANARY_PREFIX}{uuid.uuid4().hex[:12]}"
    return {
        "token": token,
        "harness name (file name)": f"{token}h",
        "harness title": f"{token}t",
        "signal name (pin label)": f"{token}s",
        "sidecar note (wire note)": f"{token}n",
        "sidecar note (waiver reason)": f"{token}w",
        "team picture link (refused)": f"{token}p",
    }


def _replace(text: str, old: str, new: str, what: str) -> str:
    if old not in text:
        raise SystemExit(f"the fixture changed: {what} {old!r} not found (plant_canaries)")
    return text.replace(old, new)


def plant_canaries(case: Path, canaries: dict[str, str]) -> Path:
    """A copy of the fixture (harness and sidecar) in `case` with the canaries in its design
    data. Plain text edits, so the file stays a WireViz file."""
    yml = FIXTURE.read_text(encoding="utf-8")
    yml = _replace(
        yml,
        "title: Bench lead (EXAMPLE)",
        f"title: Bench lead {canaries['harness title']} (EXAMPLE)",
        "title",
    )
    yml = _replace(yml, "CAN_H,", f"CAN_H_{canaries['signal name (pin label)']},", "pin label")
    meta = FIXTURE.with_name(FIXTURE.stem + ".meta.yaml").read_text(encoding="utf-8")
    meta = _replace(
        meta, "label: W1-1}", f"label: W1-1, note: {canaries['sidecar note (wire note)']}}}", "wire"
    )
    meta = _replace(
        meta,
        'reason: "Bench lead for a test only (EXAMPLE)."',
        f'reason: "Bench lead for a test only '
        f'{canaries["sidecar note (waiver reason)"]} (EXAMPLE)."',
        "waiver",
    )
    stem = f"bench-{canaries['harness name (file name)']}"
    case.mkdir(parents=True, exist_ok=True)
    path = case / f"{stem}.yml"
    path.write_text(yml, encoding="utf-8", newline="\n")
    (case / f"{stem}.meta.yaml").write_text(meta, encoding="utf-8", newline="\n")
    return path


def picture_case(folder: Path, token: str | None) -> Path:
    """A project folder with a block diagram whose block types have pictures (R36): a shipped
    picture, a team SVG file, and a team SVG file that refers to a URL (refused by the tool, and
    never fetched: the URL holds the canary `token`)."""
    icons = folder / "config" / "icons"
    icons.mkdir(parents=True, exist_ok=True)
    host = f"{token or 'nohost'}.invalid"
    svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16">{}</svg>\n'
    (icons / "team.svg").write_text(svg.format('<rect x="2" y="2" width="12" height="12"/>'))
    (icons / "outside.svg").write_text(
        svg.format(f'<image href="https://{host}/picture.png"/><path d="M1 1L15 15"/>')
    )
    (folder / "config" / "types.json").write_text(
        '{"block_types": {"flight": {"icon": "computer"}, "egse": {"icon": "team.svg"}, '
        '"lab": {"icon": "outside.svg"}}}\n'
    )
    (folder / "system.blocks.yaml").write_text(
        "format: 1\nblocks:\n  OBC: {type: flight, models: [FM]}\n  SCOE: {type: egse}\n"
        "  SCOPE: {type: lab}\ninterfaces:\n- {id: IF-1, from: SCOE, to: OBC, type: data}\n"
        "- {id: IF-2, from: SCOPE, to: OBC, type: data}\n"
    )
    return folder


@dataclass
class ScanRoot:
    label: str
    path: Path
    since: float | None = None  # a shared folder: only files changed since then


def canary_roots(work: Path, since: float, env: dict[str, str] | None = None) -> list[ScanRoot]:
    """The folders outside the project that the scan reads: the HOME and temp folder of the
    steps (all files), and the folders of the computer (files changed during the run)."""
    env = dict(os.environ if env is None else env)
    roots = [ScanRoot("HOME", work / "home"), ScanRoot("TMP", work / "tmp")]
    shared: list[tuple[str, str | None]]
    if sys.platform == "win32":
        shared = [("APPDATA", env.get("APPDATA")), ("LOCALAPPDATA", env.get("LOCALAPPDATA")),
                  ("TEMP", env.get("TEMP") or env.get("TMP"))]  # fmt: skip
    else:
        shared = [("SYSTEM-TMP", tempfile.gettempdir()), ("VAR-TMP", "/var/tmp"),
                  ("SHM", "/dev/shm"), ("RUNTIME", env.get("XDG_RUNTIME_DIR")),
                  ("REAL-HOME", env.get("HOME"))]  # fmt: skip
    for label, folder in shared:
        if folder and Path(folder).is_dir():
            roots.append(ScanRoot(label, Path(folder), since))
    return roots


def _needles(token: str) -> tuple[bytes, ...]:
    t = token.lower()
    return (t.encode("utf-8"), t.encode("utf-16-le"))


IO_REPARSE_TAG_MOUNT_POINT = 0xA0000003  # winnt.h: a junction (os.lstat().st_reparse_tag)


def _linked_folder(path: str) -> bool:
    """A symbolic link or a Windows junction (a mount point reparse point) to a folder. R14:
    AppData\\Local holds the junction "Application Data" that points back to Local. Python under
    PowerShell may not list it, but a process started from Git Bash may (the MSYS2 runtime turns
    on the backup privilege of an administrator), and os.walk follows a junction: the scan went
    round that loop for minutes."""
    try:
        st = os.lstat(path)
    except OSError:
        return False
    if stat.S_ISLNK(st.st_mode):
        return True
    return getattr(st, "st_reparse_tag", 0) == IO_REPARSE_TAG_MOUNT_POINT


def scan_canaries(
    roots: list[ScanRoot], token: str, prune: list[Path], max_bytes: int = 64 << 20
) -> tuple[list[dict[str, str]], int]:
    """The files under the roots that hold the token (in their content, UTF-8 or UTF-16, any
    case, or in their name), and the number of files read. Folders in `prune` are skipped, and
    so are symbolic links and Windows junctions to folders."""
    needles = _needles(token)
    pruned = {os.path.normcase(os.path.realpath(p)) for p in prune}
    hits: list[dict[str, str]] = []
    seen: set[str] = set()
    count = 0
    for root in roots:
        top = os.path.realpath(root.path)
        if not os.path.isdir(top):
            continue
        for folder, dirs, files in os.walk(top, onerror=None):
            dirs[:] = [d for d in dirs if not _linked_folder(os.path.join(folder, d))
                       and os.path.normcase(os.path.join(folder, d)) not in pruned
                       and os.path.normcase(os.path.realpath(os.path.join(folder, d)))
                       not in pruned]  # fmt: skip
            for name in files:
                full = os.path.join(folder, name)
                if os.path.normcase(full) in seen:  # a root inside another root
                    continue
                seen.add(os.path.normcase(full))
                try:
                    st = os.stat(full, follow_symlinks=False)
                except OSError:
                    continue
                if root.since is not None and max(st.st_mtime, st.st_ctime) < root.since:
                    continue
                if not os.path.isfile(full) or os.path.islink(full):
                    continue
                count += 1
                found = token.lower() in name.lower()
                if not found and st.st_size <= max_bytes:
                    try:
                        with open(full, "rb") as fh:
                            data = fh.read().lower()
                    except OSError:
                        continue
                    found = any(n in data for n in needles)
                if found:
                    rel = os.path.relpath(full, top).replace("\\", "/")
                    hits.append({"place": f"{root.label}/{rel}", "path": full})
    return hits, count


def scan_registry(token: str, since: float) -> tuple[list[dict[str, str]], int]:
    """Windows: the keys of HKCU\\Software changed since `since` whose name or values hold the
    token (QSettings of Qt writes there). Nothing on other systems."""
    if sys.platform != "win32":
        return [], 0
    import winreg  # Windows only

    since_ft = int((since + 11644473600) * 10**7)  # FILETIME: 100 ns since 1601
    needles = _needles(token)
    hits: list[dict[str, str]] = []
    count = 0

    def walk(key: Any, path: str) -> None:
        nonlocal count
        try:
            subkeys, values, changed = winreg.QueryInfoKey(key)
        except OSError:
            return
        if changed >= since_ft:
            count += 1
            texts = [path]
            for i in range(values):
                try:
                    name, data, _kind = winreg.EnumValue(key, i)
                except OSError:
                    continue
                texts.append(str(name))
                if isinstance(data, bytes):
                    if any(n in data.lower() for n in needles):
                        texts.append(token)
                else:
                    texts.append(str(data))
            if any(token.lower() in t.lower() for t in texts):
                hits.append({"place": f"HKCU/{path}", "path": f"HKEY_CURRENT_USER\\{path}"})
        for i in range(subkeys):
            try:
                name = winreg.EnumKey(key, i)
                with winreg.OpenKey(key, name) as sub:
                    walk(sub, f"{path}\\{name}")
            except OSError:
                continue

    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Software") as software:
        walk(software, "Software")
    return hits, count


def judge_canaries(
    hits: list[dict[str, str]], allow: list[dict[str, Any]]
) -> tuple[list[dict[str, str]], list[str]]:
    """(allowed hits with their reason, findings)."""
    allowed, findings = [], []
    for hit in hits:
        place = hit["place"].replace("\\", "/")
        entry = next((e for e in allow if fnmatch.fnmatchcase(place, e["pattern"])), None)
        if entry:
            allowed.append({**hit, "pattern": entry["pattern"], "reason": entry["reason"]})
        else:
            findings.append(f"canary outside the project: {hit['place']}")
    return allowed, findings


# ---- the steps -----------------------------------------------------------------------------------
def _step_env(work: Path, installed: bool) -> dict[str, str]:
    env = dict(os.environ)
    home = work / "home"
    for sub in ("config", "cache", "data", "state", "runtime"):
        (home / sub).mkdir(parents=True, exist_ok=True)
    (home / "runtime").chmod(0o700)
    (work / "tmp").mkdir(exist_ok=True)
    env.update(
        QT_QPA_PLATFORM="offscreen",
        PYTHONUTF8="1",
        PYTHONDONTWRITEBYTECODE="1",
        XDG_CONFIG_HOME=str(home / "config"),
        XDG_CACHE_HOME=str(home / "cache"),
        XDG_DATA_HOME=str(home / "data"),
        XDG_STATE_HOME=str(home / "state"),
        XDG_RUNTIME_DIR=str(home / "runtime"),
        TMPDIR=str(work / "tmp"),
        TEMP=str(work / "tmp"),
        TMP=str(work / "tmp"),
    )
    if sys.platform == "win32":
        env.update(APPDATA=str(home / "AppData"), LOCALAPPDATA=str(home / "LocalAppData"))
    else:
        env["HOME"] = str(home)
    for proxy in ("http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"):
        env.pop(proxy, None)  # nothing to reach: a proxy setting must not hide an attempt
    if installed:  # as a user starts the program: no Python of this computer, a short PATH
        for name in ("PYTHONPATH", "PYTHONHOME", "PYTHONSTARTUP", "LD_LIBRARY_PATH", "LD_PRELOAD"):
            env.pop(name, None)
        if sys.platform == "win32":
            sysroot = env.get("SystemRoot", r"C:\Windows")
            env["PATH"] = f"{sysroot}\\System32;{sysroot}"
        else:
            env["PATH"] = "/usr/bin:/bin"
    return env


def _command(step: Step, program: str | None, cfg_path: Path) -> list[str]:
    if program is None:
        return [sys.executable, str(Path(__file__).resolve()), "--child", str(cfg_path)]
    if step.kind == "cli":
        return [program, *step.argv]
    if step.kind == "gui":
        if sys.platform == "win32":
            return [program, "gui", *step.argv]
        # it shows a window and waits: `timeout` ends it (exit code 124) after the time
        timeout = shutil.which("timeout") or "timeout"
        return [timeout, "-s", "TERM", "-k", "5", f"{step.seconds:g}", program, "gui", *step.argv]
    raise SystemExit(f"--installed runs the hds steps only, not a {step.kind} step")


def _run(
    cmd: list[str], work: Path, env: dict[str, str], timeout: float, keep_running: float | None
) -> tuple[int | None, str, list[str], bool]:
    """(exit code, output, modules, kept running). With keep_running, a program that is still
    running after that many seconds is ended (the Workbench on Windows), and its modules read."""
    proc = subprocess.Popen(cmd, cwd=work, env=env, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                            errors="replace")  # fmt: skip
    modules: list[str] = []
    try:
        out, _ = proc.communicate(timeout=keep_running or timeout)
        return proc.returncode, out, modules, False
    except subprocess.TimeoutExpired:
        if keep_running is None:
            proc.kill()
            out, _ = proc.communicate()
            return None, (out or "") + f"\ntimed out after {timeout} s", modules, False
        modules = loaded_modules(proc.pid)
        proc.kill()
        out, _ = proc.communicate()
        return proc.returncode, out or "", modules, True


def run_step(
    step: Step,
    work: Path,
    programs: list[str],
    prefix: list[str],
    commands: list[str] | None = None,
    *,
    program: str | None = None,
    trace: bool = False,
) -> StepResult:
    log = work / f"{step.name}.events.jsonl"
    modules_file = work / f"{step.name}.modules.json"
    cfg = {
        "kind": step.kind,
        "argv": step.argv,
        "script": step.script,
        "seconds": step.seconds,
        "log": str(log),
        "modules": str(modules_file),
        "programs": programs,
        "commands": commands or [],
        "sys_path": [str(ROOT / "src")] if (ROOT / "src" / "hds").is_dir() else [],
    }
    cfg_path = work / f"{step.name}.json"
    cfg_path.write_text(json.dumps(cfg), encoding="utf-8")
    env = _step_env(work, installed=program is not None)
    strace_log = work / f"{step.name}.strace"
    cmd = [*prefix, *(strace_prefix(strace_log) if trace else []),
           *_command(step, program, cfg_path)]  # fmt: skip
    shown = ["hds", *step.argv] if step.kind == "cli" else [step.kind, *step.argv]
    if step.kind == "script":
        shown = ["python", step.script, *step.argv]
    if program is not None:
        shown = [program, *(["gui"] if step.kind == "gui" else []), *step.argv]
    keep = step.seconds if (program is not None and step.kind == "gui" and not trace
                            and sys.platform == "win32") else None  # fmt: skip
    code, output, modules, kept = _run(cmd, work, env, STEP_TIMEOUT_S + step.seconds, keep)
    events = []
    if log.is_file():
        events = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines() if line]
    if modules_file.is_file():
        modules = json.loads(modules_file.read_text(encoding="utf-8"))
    summary = read_strace(strace_log, str(work)) if trace else None
    if summary is not None and not modules:
        modules = sorted(p for p in summary["opened"] if re.search(r"\.so(\.\d+)*$", _base(p)))
    if program is not None and step.kind == "gui":
        expected: tuple[int, ...] = (124,) if sys.platform != "win32" else ()
        ok_run = kept or code in expected  # the Workbench kept running until it was ended
    else:
        ok_run = code is not None and (step.kind == "script" or code in step.expected)
    if any(e["blocked"] for e in events):
        status = "network"
    elif step.kind == "gui" and code == 3 and "skip:" in output:
        status = "skipped"
    elif not ok_run:
        status = "failed"
    else:
        status = "ok"
    return StepResult(step.name, shown, code, status, events, output, modules, summary)


def default_steps(
    work: Path, gui_seconds: float, canaries: dict[str, str] | None = None
) -> list[Step]:
    """The hds workflow on a copy of the fixture (with the canaries in its design data)."""
    case = work / "case"
    case.mkdir(parents=True, exist_ok=True)
    if canaries:
        yml = plant_canaries(case, canaries)
    else:
        yml = case / FIXTURE.name
        shutil.copyfile(FIXTURE, yml)
        meta = FIXTURE.with_name(FIXTURE.stem + ".meta.yaml")
        if meta.is_file():
            shutil.copyfile(meta, case / meta.name)
    steps = [
        Step("export", "cli", ["export", str(yml), "-o", str(case / "export")]),
        Step("drc", "cli", ["drc", str(yml), "--json"], expected=(0, 1)),  # findings are fine
        Step("plan", "cli", ["plan", str(yml), "-o", str(case / "plan.ods")]),
    ]
    # R36: a block diagram whose block types have pictures: a shipped one, a team SVG file, and
    # a team SVG file that refers to a URL (refused, never fetched; the URL holds a canary)
    system = picture_case(case / "system", (canaries or {}).get("team picture link (refused)"))
    steps.append(
        Step("pictures", "cli", ["blocks", "export", str(system), "-o", str(system / "out")])
    )
    # AUD-73: `diff --rev` starts the local `git show` (src/hds/git_show.py): the harness in a
    # Git repository of the work folder, compared with its committed version
    if _git_repository(case, yml):
        steps.append(Step("diff", "cli", ["diff", "--rev", "HEAD", str(yml)], expected=(0, 1)))
        # R19: `wires --project --since` lists the folder of the revision with the same call
        since = ["wires", "--project", str(case), "--since", "HEAD"]
        steps.append(Step("since", "cli", since, expected=(0, 1)))
    steps.append(Step("gui", "gui", [str(yml)], seconds=gui_seconds))
    return steps


def _git_repository(case: Path, yml: Path) -> bool:
    """Make `case` a Git repository with `yml` committed, then change `yml` (one more line), so
    that `diff --rev HEAD` has a revision to read. False without Git (the step is left out)."""
    git = shutil.which("git")
    if git is None:
        return False
    who = {f"GIT_{role}_{key}": value for role in ("AUTHOR", "COMMITTER")
           for key, value in (("NAME", "audit"), ("EMAIL", "audit@example.invalid"))}  # fmt: skip
    env = {**os.environ, "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull, **who}
    for args in (["init", "-q"], ["add", "-A"], ["commit", "-q", "-m", "audit"]):
        done = subprocess.run([git, "-C", str(case), *args], env=env, capture_output=True,
                              check=False)  # fmt: skip
        if done.returncode != 0:
            return False
    with yml.open("a", encoding="utf-8") as fh:
        fh.write("# changed after the commit\n")
    return True


def static_scan(roots: list[Path] | None = None) -> list[str]:
    """Imports of network modules and URL-opening calls in src/hds and src/wireviz; `subprocess`
    in hds outside dot_limit.py (Graphviz `dot` with a time limit: the drawings and `dot -V`) and
    git_show.py (the local `git show` of `harness-design-studio diff`, with every Git transport
    off)."""
    roots = roots or [ROOT / "src" / "hds", ROOT / "src" / "wireviz"]
    found = []
    for root in roots:
        for path in sorted(root.rglob("*.py")):
            rel = path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else str(path)
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                mods: list[str] = []
                if isinstance(node, ast.Import):
                    mods = [a.name for a in node.names]
                elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                    mods = [node.module, *(f"{node.module}.{a.name}" for a in node.names)]
                elif isinstance(node, ast.Attribute) and node.attr in NETWORK_CALLS:
                    found.append(f"{rel}:{getattr(node, 'lineno', 0)}: calls {node.attr}")
                for mod in mods:
                    if any(mod == n or mod.startswith(n + ".") for n in NETWORK_MODULES):
                        found.append(f"{rel}:{getattr(node, 'lineno', 0)}: imports {mod}")
                    if (
                        mod == "subprocess"
                        and root.name == "hds"
                        and path.name not in ("git_show.py", "dot_limit.py")
                    ):
                        found.append(f"{rel}:{getattr(node, 'lineno', 0)}: imports subprocess")
    return sorted(set(found))


class Evidence:
    """Evidence of the operating system around the steps (tools/offline_audit_windows.py:
    firewall rules and event log). `start` before the first step, `stop` after the last; the
    dict of `stop` goes into the report (with `findings` and `network_findings`)."""

    def start(self, programs: list[str]) -> None:  # pragma: no cover - an interface
        raise NotImplementedError

    def stop(self) -> dict[str, Any]:  # pragma: no cover - an interface
        raise NotImplementedError


def _program_roots(program: str | None) -> list[str]:
    """The folders of the program under test: it reads its own files there."""
    if program is not None:
        return [os.path.dirname(os.path.realpath(program))]
    found = [sys.prefix, sys.base_prefix, sys.exec_prefix, str(ROOT)]
    found += [p for p in sys.path if p and os.path.isdir(p)]
    out: list[str] = []
    for p in found:
        real = os.path.realpath(p)
        if real not in out and real != "/":
            out.append(real)
    return out


def _own_programs(program: str | None) -> list[str]:
    """The programs that the audit itself starts for a step."""
    if program is None:
        return [sys.executable]
    return [program, *([shutil.which("timeout") or "timeout"] if sys.platform != "win32" else [])]


def firewall_programs(program: str | None) -> list[str]:
    """The programs that the Windows firewall blocks during the audit: the program under test
    (or the Python of the source run) and the Graphviz `dot` that it starts."""
    if program is None:
        dot = shutil.which("dot")
        return [os.path.realpath(sys.executable), *([os.path.realpath(dot)] if dot else [])]
    home = Path(os.path.realpath(program)).parent
    found = [str(home / _base(program))] + [
        str(p) for p in (home / "graphviz" / "bin").glob("dot*") if p.suffix in ("", ".exe")
    ]
    return list(dict.fromkeys(found))


def audit(
    steps: list[Step],
    work: Path,
    *,
    programs: list[str],
    commands: list[str] | None = None,
    netns: bool = False,
    scan: bool = True,
    require_gui: bool = False,
    program: str | None = None,
    trace: bool = False,
    canaries: dict[str, str] | None = None,
    allow: Path = ALLOW_FILE,
    evidence: Evidence | None = None,
) -> dict[str, Any]:
    prefix = _netns_prefix() if netns else []
    since = time.time() - 2  # the file times of some systems have a coarse step
    if evidence is not None:
        evidence.start(firewall_programs(program))
    try:
        results = [
            run_step(s, work, programs, prefix, commands, program=program, trace=trace)
            for s in steps
        ]
    finally:
        windows = evidence.stop() if evidence is not None else None
    static = static_scan() if scan else []
    network = [f"{r.name}: blocked by the audit hook" for r in results if r.status == "network"]
    network += static
    findings: list[str] = []
    traced = None
    if trace:
        traced = judge_trace(
            results,
            inside=[os.path.realpath(work)],
            program_roots=_program_roots(program)
            + [os.path.dirname(os.path.realpath(s.script)) for s in steps if s.script],
            own_programs=_own_programs(program),
            programs=[p.lower() for p in programs],
            allow_paths=load_allow_paths(allow),
        )
        network += traced["network_findings"]
        findings += traced["findings"]
    canary_report = None
    if canaries:
        roots = canary_roots(work, since)
        hits, count = scan_canaries(roots, canaries["token"], prune=[work, ROOT])
        reg_hits, keys = scan_registry(canaries["token"], since)
        allowed, canary_findings = judge_canaries(hits + reg_hits, load_allow_canaries(allow))
        findings += canary_findings
        canary_report = {
            "token": canaries["token"],
            "planted": {k: v for k, v in canaries.items() if k != "token"},
            "project_folder": str(work / "case"),
            "roots": [
                {
                    "label": r.label,
                    "path": str(r.path),
                    "files": "all" if r.since is None else "changed during the run",
                }
                for r in roots
            ],  # fmt: skip
            "files_read": count,
            "registry_keys_read": keys,
            "allowed": allowed,
            "findings": canary_findings,
        }
    if windows is not None:
        network += windows.get("network_findings", [])
        findings += windows.get("findings", [])
    failed = [r for r in results if r.status == "failed"]
    if require_gui:
        failed += [r for r in results if r.status == "skipped"]
    if network:
        verdict, code = "network attempt", 1
    elif findings:
        verdict, code = "finding", 1
    elif failed:
        verdict, code = "incomplete", 2
    else:
        verdict, code = "clean", 0
    lanes = ["installed program" if program else "audit hook"]
    lanes += ["strace"] if trace else []
    lanes += ["network namespace (unshare -rn)"] if prefix else []
    lanes += ["canaries"] if canaries else []
    lanes += ["Windows firewall and event log"] if windows is not None else []
    return {
        "format": "hds-offline-audit",
        "version": REPORT_VERSION,
        "platform": sys.platform,
        "python": sys.version.split()[0],
        "target": f"installed program {program}" if program else "source (this checkout)",
        "isolation": " + ".join(lanes),
        "lanes": lanes,
        "allowed_programs": programs,
        "allowed_commands": commands or [],
        "verdict": verdict,
        "exit_code": code,
        "findings": network + findings,
        "steps": [r.to_dict() for r in results],
        "static_findings": static,
        "strace": traced,
        "canaries": canary_report,
        "windows": windows,
    }


def report_text(rep: dict[str, Any]) -> str:
    lines = [f"Offline audit ({rep['isolation']}, {rep['platform']}): {rep['verdict'].upper()}"]
    lines.append(f"  target: {rep.get('target', 'source')}")
    for s in rep["steps"]:
        lines.append(f"  {s['status']:<8} {' '.join(s['command'])} (exit {s['exit_code']})")
        for e in s["events"]:
            mark = "BLOCKED" if e["blocked"] else e["kind"]
            lines.append(f"      {mark}: {e['event']} {e['detail'][:160]}")
        if s.get("network_modules"):
            lines.append(f"      network-capable libraries: {', '.join(s['network_modules'])}")
        if s["status"] in ("failed", "skipped") and s["output_tail"]:
            tail = s["output_tail"].strip().splitlines()[-6:]
            lines += [f"      | {t}" for t in tail]
    if rep["static_findings"]:
        lines.append("  static scan:")
        lines += [f"      {f}" for f in rep["static_findings"]]
    elif rep.get("target", "").startswith("source"):
        lines.append("  static scan: no network module, no URL call")
    tr = rep.get("strace")
    if tr:
        lines.append(
            f"  strace: {len(tr['libraries'])} libraries, programs: "
            f"{', '.join(_base(p) for p in tr['programs']) or 'none'}, "
            f"{len(tr['network_calls'])} socket address calls"
        )
        for entry in tr["files_outside"]:
            lines.append(f"      {entry['access']:<5} {entry['pattern']} ({entry['count']} files)")
    can = rep.get("canaries")
    if can:
        lines.append(
            f"  canaries: token {can['token']}, {can['files_read']} files read in "
            f"{', '.join(r['label'] for r in can['roots'])}; found outside the project: "
            f"{len(can['findings']) + len(can['allowed'])} ({len(can['allowed'])} allowed)"
        )
    win = rep.get("windows")
    if win:
        for part, info in win.get("parts", {}).items():
            lines.append(f"  windows {part}: {info.get('status')}")
    for f in rep.get("findings", []):
        lines.append(f"  FINDING: {f}")
    lines.append(f"  allowed programs: {', '.join(rep['allowed_programs']) or 'none'}")
    lines.append(f"  allowed command lines: {'; '.join(rep.get('allowed_commands', [])) or 'none'}")
    return "\n".join(lines)


def _md(text: Any) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ")


def report_markdown(rep: dict[str, Any]) -> str:
    """The Markdown summary of a report (written next to the JSON report)."""
    out = [
        f"# Offline audit: {rep['verdict']}",
        "",
        f"- Target: {rep.get('target', 'source')}",
        f"- Platform: {rep['platform']}, Python {rep['python']}",
        f"- Lanes: {', '.join(rep.get('lanes', [rep['isolation']]))}",
        f"- Exit code: {rep['exit_code']} (0 clean, 1 a network attempt or a finding, "
        "2 incomplete)",
        "",
        "## Findings",
        "",
    ]
    out += [f"- {_md(f)}" for f in rep.get("findings", [])] or ["None."]
    out += ["", "## Steps", "", "| Step | Command | Exit code | Status | Hook events | "
            "Network-capable libraries |", "| --- | --- | --- | --- | --- | --- |"]  # fmt: skip
    for s in rep["steps"]:
        events = ", ".join(f"{e['kind']} {e['event']}" for e in s["events"]) or "none"
        nets = ", ".join(_base(m) for m in s.get("network_modules", [])) or "none"
        out.append(f"| {s['name']} | `{_md(' '.join(s['command']))}` | {s['exit_code']} | "
                   f"{s['status']} | {_md(events)} | {_md(nets)} |")  # fmt: skip
    if rep.get("target", "").startswith("source"):
        out += ["", "## Static scan", ""]
        out += [f"- {_md(f)}" for f in rep["static_findings"]] or [
            "No network module and no URL call in src/hds and src/wireviz."
        ]
    tr = rep.get("strace")
    if tr:
        out += ["", "## strace", "",
                f"- Files read in the program folders ({', '.join(tr['program_roots'])}): "
                f"{tr['program_files_read']}",
                f"- Files read in the work folder: {tr['work_folder']['files_read']}; written: "
                f"{len(tr['work_folder']['files_written'])}",
                f"- Programs started: {', '.join(f'`{p}`' for p in tr['programs']) or 'none'}",
                f"- Libraries loaded: {len(tr['libraries'])}", "",
                "Files outside the work folder, by allow-list entry:", "",
                "| Pattern | Access | Files | Reason |", "| --- | --- | --- | --- |"]  # fmt: skip
        for e in tr["files_outside"]:
            out.append(f"| `{_md(e['pattern'])}` | {e['access']} | {e['count']} | "
                       f"{_md(e['reason'])} |")  # fmt: skip
        out += ["", "Socket calls with an address:", ""]
        out += [
            f"- {c['step']}: {c['call']} {c['family']} `{_md(c['address'])}` port {c['port']}"
            f": {c['verdict']} ({c['result']})"
            for c in tr["network_calls"]
        ] or ["None."]
        out += ["", "<details><summary>Libraries</summary>", ""]
        out += [f"- `{p}`" for p in tr["libraries"]]
        out += ["", "</details>"]
    can = rep.get("canaries")
    if can:
        out += ["", "## Canaries", "", f"Token: `{can['token']}`. Planted in:", ""]
        out += [f"- {k}: `{v}`" for k, v in can["planted"].items()]
        out += ["", f"Scanned ({can['files_read']} files, {can['registry_keys_read']} registry "
                "keys):", ""]  # fmt: skip
        out += [f"- {r['label']}: `{r['path']}` ({r['files']})" for r in can["roots"]]
        out += ["", "Found outside the project:", ""]
        out += [f"- allowed: `{a['place']}`: {_md(a['reason'])}" for a in can["allowed"]]
        out += [f"- {_md(f)}" for f in can["findings"]]
        if not can["allowed"] and not can["findings"]:
            out.append("Nowhere.")
    win = rep.get("windows")
    if win:
        out += ["", "## Windows evidence", ""]
        for part, info in win.get("parts", {}).items():
            out.append(f"- {part}: {_md(info.get('status'))}")
            for line in info.get("details", []):
                out.append(f"  - {_md(line)}")
    if rep["steps"] and any(s.get("modules") for s in rep["steps"]):
        out += ["", "## Loaded libraries per step", ""]
        for s in rep["steps"]:
            out += [f"<details><summary>{s['name']}: {len(s['modules'])}</summary>", ""]
            out += [f"- `{m}`" for m in s["modules"]]
            out += ["", "</details>", ""]
    out += ["", "## Allow-list", "",
            f"- Programs: {', '.join(rep['allowed_programs']) or 'none'}",
            f"- Command lines: {'; '.join(rep.get('allowed_commands', [])) or 'none'}",
            "- The paths, the canary places and the reason of each entry: "
            "tools/offline_audit_allow.json", ""]  # fmt: skip
    return "\n".join(out)


def write_report(rep: dict[str, Any], out: Path) -> tuple[Path, Path]:
    """The JSON report at `out` and the Markdown summary next to it (same name, .md)."""
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(rep, indent=2) + "\n", encoding="utf-8")
    md = out.with_suffix(".md")
    md.write_text(report_markdown(rep), encoding="utf-8")
    return out, md


def parse_args(argv: list[str] | None, *, windows: bool = False) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0] if __doc__ else None)
    ap.add_argument("--json", action="store_true", help="print the report as JSON")
    ap.add_argument("--script", action="append", default=[], help="audit this script instead")
    ap.add_argument("--gui-seconds", type=float, default=3.0, help="how long the GUI stays open")
    ap.add_argument("--require-gui", action="store_true", help="a skipped GUI step fails")
    ap.add_argument("--no-static", action="store_true", help="skip the static scan")
    ap.add_argument("--allow", type=Path, default=ALLOW_FILE, help="the allow-list file")
    ap.add_argument("--keep", action="store_true", help="keep the work folder")
    ap.add_argument("--out", type=Path, help="write the JSON report here and FILE.md next to it")
    ap.add_argument(
        "--installed",
        metavar="PROGRAM",
        help="audit this installed program (the .deb, .tar.gz or .zip one)",
    )
    if not windows:
        ap.add_argument(
            "--netns", action="store_true", help="also run each step without a network (Linux)"
        )
        ap.add_argument("--strace", action="store_true", help="add the strace lane (Linux)")
    else:
        ap.add_argument(
            "--windows-evidence",
            action="store_true",
            help="firewall block rules and the event log of the run (as admin)",
        )
    return ap.parse_args(argv)


def main(
    argv: list[str] | None = None,
    *,
    windows: bool = False,
    evidence: Callable[[], Evidence] | None = None,
) -> int:
    args = parse_args(argv, windows=windows)
    programs = load_allow(args.allow)
    commands = load_allow_commands(args.allow)
    program = None
    if args.installed:
        found = shutil.which(args.installed) or (args.installed if Path(args.installed).is_file()
                                                 else None)  # fmt: skip
        if not found or args.script:
            raise SystemExit(f"--installed: {args.installed} is not a program (or with --script)")
        program = os.path.abspath(found)
    trace = bool(getattr(args, "strace", False)) or (
        program is not None and sys.platform.startswith("linux")
    )
    work = Path(tempfile.mkdtemp(prefix="hds-offline-audit-"))
    try:
        canaries = None
        if args.script:
            steps = [
                Step(f"script{i}", "script", [], script=str(Path(s).resolve()))
                for i, s in enumerate(args.script)
            ]
        else:
            canaries = make_canaries()
            steps = default_steps(work, args.gui_seconds, canaries)
        rep = audit(
            steps,
            work,
            programs=programs,
            commands=commands,
            netns=bool(getattr(args, "netns", False)),
            scan=not (args.no_static or args.script or program),
            require_gui=args.require_gui,
            program=program,
            trace=trace,
            canaries=canaries,
            allow=args.allow,
            evidence=evidence() if evidence is not None else None,
        )
    finally:
        if not args.keep:
            shutil.rmtree(work, ignore_errors=True)
    if args.keep:
        rep["work_folder"] = str(work)
    if args.out:
        for path in write_report(rep, args.out):
            print(f"wrote {path}", file=sys.stderr)
    print(json.dumps(rep, indent=2) if args.json else report_text(rep))
    return int(rep["exit_code"])


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--child":
        sys.exit(_child(sys.argv[2]))
    sys.exit(main())
