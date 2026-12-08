# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The offline audit: run hds with the network blocked and report every attempt to use it.

Each step runs in its own Python process. Before the step's code is imported, the process installs
an audit hook (`sys.addaudithook`, PEP 578). The hook records and BLOCKS (raises PermissionError):

- sockets: socket.__new__ of a network family, socket.connect, socket.bind, socket.sendto,
  socket.sendmsg, and the name look-ups (getaddrinfo, gethostbyname, gethostbyaddr, getnameinfo);
- the network clients of the standard library: urllib.Request, http.client, ftplib, smtplib,
  poplib, imaplib, nntplib, telnetlib;
- webbrowser.open, os.startfile, Qt's QDesktopServices.openUrl (replaced by a recorder);
- programs: subprocess.Popen, os.system, os.exec*, os.spawn*, os.posix_spawn, except the programs
  in tools/offline_audit_allow.json (only Graphviz `dot`) and the exact command lines in it (only
  the Windows version probe `cmd /c "ver"` of the standard library `platform` module);
- the import of Qt's network modules (QtNetwork, QtWebEngine*, QtWebSockets).

The steps (the fixture tests/fixtures/bench.yml is copied to a temporary folder first):
`hds export`, `hds drc`, `hds plan` and the Workbench (`hds.gui.app.main` with the fixture, under
QT_QPA_PLATFORM=offscreen, closed after --gui-seconds). A static scan of src/hds and src/wireviz
looks for imports of network modules and for calls that open a URL.

Limits: the hook sees Python code only. Native code (Qt's own C++ code, Graphviz) is not seen;
that is why the static scan also refuses QtNetwork and QtWebEngine. On Linux, --netns adds a second
barrier: every step runs in a new network namespace without a network (`unshare -rn`).

Exit code: 0 clean, 1 a network attempt (or a static finding), 2 the audit is incomplete (a step
failed for another reason, so the code it should have exercised did not run).

Usage:
  python tools/offline_audit.py [--json] [--netns] [--gui-seconds S] [--require-gui]
  python tools/offline_audit.py --script some_script.py     # audit a script instead of the steps
"""

from __future__ import annotations

import argparse
import ast
import importlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
ALLOW_FILE = Path(__file__).resolve().with_name("offline_audit_allow.json")
FIXTURE = ROOT / "tests" / "fixtures" / "bench.yml"
STEP_TIMEOUT_S = 600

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


# ---- the child side: the audit hook --------------------------------------------------------------
# This function runs in the audited process. It uses only `sys`, `os` and `json`, which are imported
# before the hook is installed.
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
        if isinstance(args, (str, bytes)):
            return args.split()[0] if args.split() else ""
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
            rest = argv.split(None, 1)[1] if len(argv.split(None, 1)) > 1 else ""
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


def _child(config_path: str) -> int:
    """Run one step (in the audited process)."""
    with open(config_path, encoding="utf-8") as fh:
        cfg = json.load(fh)
    for p in reversed(cfg.get("sys_path", [])):
        sys.path.insert(0, p)
    _patch_webbrowser()
    install_hook(cfg["log"], cfg["programs"], cfg.get("commands", []))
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

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "command": self.command,
            "exit_code": self.exit_code,
            "status": self.status,
            "events": self.events,
            "output_tail": self.output[-2000:] if self.status != "ok" else "",
        }


@dataclass
class Step:
    name: str
    kind: str  # cli, gui, script
    argv: list[str]
    expected: tuple[int, ...] = (0,)
    script: str = ""
    seconds: float = 3.0


def _allow_entries(path: Path) -> list[dict[str, Any]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    entries = list(data.get("allow", []))
    for entry in entries:
        kind = entry.get("kind")
        key = {"program": "name", "command": "line"}.get(str(kind))
        if key is None or not entry.get(key) or not entry.get("reason"):
            raise ValueError(
                f"{path}: every entry needs kind 'program' (with a name) or 'command' (with a "
                f"line), and a reason: {entry}"
            )
    return entries


def load_allow(path: Path = ALLOW_FILE) -> list[str]:
    """The programs a step may start (the `kind: program` entries, each with a reason)."""
    return [str(e["name"]) for e in _allow_entries(path) if e["kind"] == "program"]


def load_allow_commands(path: Path = ALLOW_FILE) -> list[str]:
    """The exact command lines a step may start (the `kind: command` entries, each with a reason),
    written as `<program> <arguments>`, for example `cmd /c "ver"`. Only that line is allowed, not
    the program with other arguments."""
    return [str(e["line"]) for e in _allow_entries(path) if e["kind"] == "command"]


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


def run_step(
    step: Step,
    work: Path,
    programs: list[str],
    prefix: list[str],
    commands: list[str] | None = None,
) -> StepResult:
    log = work / f"{step.name}.events.jsonl"
    cfg = {
        "kind": step.kind,
        "argv": step.argv,
        "script": step.script,
        "seconds": step.seconds,
        "log": str(log),
        "programs": programs,
        "commands": commands or [],
        "sys_path": [str(ROOT / "src")] if (ROOT / "src" / "hds").is_dir() else [],
    }
    cfg_path = work / f"{step.name}.json"
    cfg_path.write_text(json.dumps(cfg), encoding="utf-8")
    env = dict(os.environ)
    home = work / "home"
    home.mkdir(exist_ok=True)
    env.update(
        QT_QPA_PLATFORM="offscreen",
        PYTHONUTF8="1",
        PYTHONDONTWRITEBYTECODE="1",
        XDG_CONFIG_HOME=str(home / "config"),
        XDG_CACHE_HOME=str(home / "cache"),
        XDG_DATA_HOME=str(home / "data"),
    )
    if sys.platform == "win32":
        env.update(APPDATA=str(home / "AppData"), LOCALAPPDATA=str(home / "LocalAppData"))
    else:
        env["HOME"] = str(home)
    for proxy in ("http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"):
        env.pop(proxy, None)  # nothing to reach: a proxy setting must not hide an attempt
    cmd = [*prefix, sys.executable, str(Path(__file__).resolve()), "--child", str(cfg_path)]
    shown = ["hds", *step.argv] if step.kind == "cli" else [step.kind, *step.argv]
    if step.kind == "script":
        shown = ["python", step.script, *step.argv]
    try:
        proc = subprocess.run(
            cmd,
            cwd=work,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=STEP_TIMEOUT_S + step.seconds,
            check=False,
        )
        code: int | None = proc.returncode
        output = proc.stdout + proc.stderr
    except subprocess.TimeoutExpired as exc:
        code, output = None, f"timed out after {exc.timeout} s"
    events = []
    if log.is_file():
        events = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines() if line]
    if any(e["blocked"] for e in events):
        status = "network"
    elif step.kind == "gui" and code == 3 and "skip:" in output:
        status = "skipped"
    elif code is None or (step.kind != "script" and code not in step.expected):
        status = "failed"
    else:
        status = "ok"
    return StepResult(step.name, shown, code, status, events, output)


def default_steps(work: Path, gui_seconds: float) -> list[Step]:
    """The hds workflow on a copy of the fixture."""
    case = work / "case"
    case.mkdir(parents=True, exist_ok=True)
    yml = case / FIXTURE.name
    shutil.copyfile(FIXTURE, yml)
    meta = FIXTURE.with_name(FIXTURE.stem + ".meta.yaml")
    if meta.is_file():
        shutil.copyfile(meta, case / meta.name)
    return [
        Step("export", "cli", ["export", str(yml), "-o", str(case / "export")]),
        Step("drc", "cli", ["drc", str(yml), "--json"], expected=(0, 1)),  # findings are fine
        Step("plan", "cli", ["plan", str(yml), "-o", str(case / "plan.ods")]),
        Step("gui", "gui", [str(yml)], seconds=gui_seconds),
    ]


def static_scan(roots: list[Path] | None = None) -> list[str]:
    """Imports of network modules and URL-opening calls in src/hds and src/wireviz; `subprocess`
    in hds outside graphviz_check.py (`dot -V`) and git_show.py (the local `git show` of
    `harness-design-studio diff`, with every Git transport off)."""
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
                        and path.name not in ("graphviz_check.py", "git_show.py")
                    ):
                        found.append(f"{rel}:{getattr(node, 'lineno', 0)}: imports subprocess")
    return sorted(set(found))


def audit(
    steps: list[Step],
    work: Path,
    *,
    programs: list[str],
    commands: list[str] | None = None,
    netns: bool = False,
    scan: bool = True,
    require_gui: bool = False,
) -> dict[str, Any]:
    prefix = _netns_prefix() if netns else []
    results = [run_step(s, work, programs, prefix, commands) for s in steps]
    static = static_scan() if scan else []
    network = [r for r in results if r.status == "network"]
    failed = [r for r in results if r.status == "failed"]
    if require_gui:
        failed += [r for r in results if r.status == "skipped"]
    if network or static:
        verdict, code = "network attempt", 1
    elif failed:
        verdict, code = "incomplete", 2
    else:
        verdict, code = "clean", 0
    return {
        "format": "hds-offline-audit",
        "version": 1,
        "platform": sys.platform,
        "python": sys.version.split()[0],
        "isolation": "audit hook" + (" + network namespace (unshare -rn)" if prefix else ""),
        "allowed_programs": programs,
        "allowed_commands": commands or [],
        "verdict": verdict,
        "exit_code": code,
        "steps": [r.to_dict() for r in results],
        "static_findings": static,
    }


def report_text(rep: dict[str, Any]) -> str:
    lines = [f"Offline audit ({rep['isolation']}, {rep['platform']}): {rep['verdict'].upper()}"]
    for s in rep["steps"]:
        lines.append(f"  {s['status']:<8} {' '.join(s['command'])} (exit {s['exit_code']})")
        for e in s["events"]:
            mark = "BLOCKED" if e["blocked"] else e["kind"]
            lines.append(f"      {mark}: {e['event']} {e['detail'][:160]}")
        if s["status"] in ("failed", "skipped") and s["output_tail"]:
            tail = s["output_tail"].strip().splitlines()[-6:]
            lines += [f"      | {t}" for t in tail]
    if rep["static_findings"]:
        lines.append("  static scan:")
        lines += [f"      {f}" for f in rep["static_findings"]]
    else:
        lines.append("  static scan: no network module, no URL call")
    lines.append(f"  allowed programs: {', '.join(rep['allowed_programs']) or 'none'}")
    lines.append(f"  allowed command lines: {'; '.join(rep.get('allowed_commands', [])) or 'none'}")
    return "\n".join(lines)


def parse_args(argv: list[str] | None, *, windows: bool = False) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0] if __doc__ else None)
    ap.add_argument("--json", action="store_true", help="print the report as JSON")
    ap.add_argument("--script", action="append", default=[], help="audit this script instead")
    ap.add_argument("--gui-seconds", type=float, default=3.0, help="how long the GUI stays open")
    ap.add_argument("--require-gui", action="store_true", help="a skipped GUI step fails")
    ap.add_argument("--no-static", action="store_true", help="skip the static scan")
    ap.add_argument("--allow", type=Path, default=ALLOW_FILE, help="the allow-list file")
    ap.add_argument("--keep", action="store_true", help="keep the work folder")
    if not windows:
        ap.add_argument(
            "--netns", action="store_true", help="also run each step without a network (Linux)"
        )
    return ap.parse_args(argv)


def main(argv: list[str] | None = None, *, windows: bool = False) -> int:
    args = parse_args(argv, windows=windows)
    programs = load_allow(args.allow)
    commands = load_allow_commands(args.allow)
    work = Path(tempfile.mkdtemp(prefix="hds-offline-audit-"))
    try:
        if args.script:
            steps = [
                Step(f"script{i}", "script", [], script=str(Path(s).resolve()))
                for i, s in enumerate(args.script)
            ]
        else:
            steps = default_steps(work, args.gui_seconds)
        rep = audit(
            steps,
            work,
            programs=programs,
            commands=commands,
            netns=bool(getattr(args, "netns", False)),
            scan=not (args.no_static or args.script),
            require_gui=args.require_gui,
        )
    finally:
        if not args.keep:
            shutil.rmtree(work, ignore_errors=True)
    if args.keep:
        rep["work_folder"] = str(work)
    print(json.dumps(rep, indent=2) if args.json else report_text(rep))
    return int(rep["exit_code"])


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--child":
        sys.exit(_child(sys.argv[2]))
    sys.exit(main())
