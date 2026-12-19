# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""tools/offline_audit.py: the hds workflow on the fixture runs with the network blocked and is
clean; a script that tries the network (or starts a program other than `dot`) is caught."""

from __future__ import annotations

import ast
import importlib
import json
import shutil
import subprocess
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
AUDIT = TOOLS / "offline_audit.py"
AUDIT_WINDOWS = TOOLS / "offline_audit_windows.py"


def _tool(name: str) -> ModuleType:
    if str(TOOLS) not in sys.path:
        sys.path.insert(0, str(TOOLS))
    return importlib.import_module(name)


def _audit(*args: str, tool: Path = AUDIT) -> tuple[int, dict[str, Any]]:
    proc = subprocess.run(
        [sys.executable, str(tool), "--json", *args],
        capture_output=True,
        text=True,
        timeout=900,
        check=False,
    )
    return proc.returncode, json.loads(proc.stdout)


def _script(tmp_path: Path, name: str, body: str) -> str:
    path = tmp_path / name
    path.write_text(body, encoding="utf-8")
    return str(path)


def _version_probe(event: dict[str, Any]) -> bool:
    """R107 (R-BLD-42): the event is the Windows version probe of the standard library, exactly
    one of the `cmd /c "ver"` lines of the allow list (`platform.system()` starts it when its WMI
    query fails, which on a busy Windows runner happens now and then; the graphviz package that
    WireViz imports calls it). A probe is not git, so before, the git steps failed on it. The
    detail is `<program> <command line>` (`offline_audit.judge`), the command line in quotes."""
    if event["kind"] != "allowed" or event["event"] != "subprocess.Popen":
        return False
    program, _, argv = event["detail"].partition(" ")
    try:
        line = ast.literal_eval(argv)  # the repr of the command line
    except (ValueError, SyntaxError):
        return False
    if not isinstance(line, str):  # a list of arguments: not the probe of the standard library
        return False
    name = program.replace("\\", "/").rsplit("/", 1)[-1].lower().removesuffix(".exe")
    rest = line.split(" ", 1)[1:]  # the command line without its program
    words = f"{name} {rest[0] if rest else ''}".strip().lower()
    return words in {c.lower() for c in _tool("offline_audit").load_allow_commands()}


def _popen(program: str, argv: object) -> dict[str, Any]:
    """An event of the audit hook as `offline_audit.judge` writes an allowed program start."""
    return {"kind": "allowed", "event": "subprocess.Popen", "detail": f"{program} {argv!r}"}


def test_the_windows_version_probe_is_told_from_other_programs() -> None:
    """R107 (R-BLD-42): the probe as Python starts it on Windows (shell=True: ComSpec and
    `/c "ver"`) is the probe; cmd.exe with any other command, git and dot are not."""
    cmd = "C:\\Windows\\system32\\cmd.exe"
    assert _version_probe(_popen(cmd, f'{cmd} /c "ver"'))
    assert _version_probe(_popen(cmd, f'{cmd} /c "cmd /c ver"'))
    assert not _version_probe(_popen(cmd, f'{cmd} /c "dir"'))
    assert not _version_probe(_popen(cmd, f'{cmd} /c "ver" & curl example.invalid'))
    git = "C:\\Program Files\\Git\\cmd\\git.EXE"
    assert not _version_probe(_popen(git, [git, "rev-parse", "HEAD"]))
    assert not _version_probe({**_popen(cmd, f'{cmd} /c "ver"'), "kind": "program"})


def _blocked(rep: dict[str, Any]) -> list[str]:
    return [e["event"] for s in rep["steps"] for e in s["events"] if e["blocked"]]


@pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz `dot` is not installed")
def test_the_hds_workflow_on_the_fixture_is_clean() -> None:
    code, rep = _audit("--gui-seconds", "2")
    steps = {s["name"]: s for s in rep["steps"]}
    # AUD-73: `diff --rev` starts the local `git show` (only where Git is installed); so does
    # `wires --project --since` (R19)
    git = shutil.which("git") is not None
    # R36: `blocks export` of a diagram with pictures (one team SVG refers to a URL)
    assert set(steps) == {"export", "drc", "plan", "pictures", "gui"} | (
        {"diff", "since"} if git else set()
    )
    assert code == 0, json.dumps(rep, indent=2)
    assert rep["verdict"] == "clean"
    assert not _blocked(rep)
    assert rep["static_findings"] == []
    for name in ("export", "drc", "plan", "pictures"):
        assert steps[name]["status"] == "ok", steps[name]
    assert steps["gui"]["status"] in ("ok", "skipped")
    # the diagram really was drawn: the only program started is Graphviz `dot`
    started = [e for e in steps["export"]["events"] if e["event"] == "subprocess.Popen"]
    assert started and all(e["kind"] == "allowed" for e in started)
    for name in ("diff", "since") if git else ():  # each starts git, and only git
        assert steps[name]["status"] == "ok", steps[name]
        started = [e for e in steps[name]["events"] if e["event"] == "subprocess.Popen"]
        gits = [e for e in started if e["kind"] == "allowed" and "git" in e["detail"]]
        others = [e for e in started if e not in gits]
        assert gits and all(_version_probe(e) for e in others), others
    # REQ-OFFLINE-03: the canaries were in the design data and nowhere outside the project
    can = rep["canaries"]
    assert "canaries" in rep["lanes"] and can["token"].startswith("hdscanary")
    assert len(can["planted"]) == 6 and can["findings"] == []
    # only the recent-files list of the Workbench settings may name the harness file (GUI-29)
    assert all(a["pattern"] == "*/harness-design-studio/Workbench.ini" for a in can["allowed"])
    labels = {r["label"] for r in can["roots"]}
    assert {"HOME", "TMP"} <= labels
    assert (
        {"APPDATA", "LOCALAPPDATA", "TEMP"} if sys.platform == "win32" else {"SYSTEM-TMP"}
    ) <= labels
    # the DLLs / shared libraries of each step
    if sys.platform in ("win32", "linux"):
        assert steps["export"]["modules"]
    if sys.platform == "linux":
        assert steps["export"]["network_modules"] == []


NETWORK_SCRIPT = """\
import socket
try:
    socket.create_connection(("192.0.2.1", 80), timeout=1)
except OSError as exc:  # the program hides the error: the audit must still see the attempt
    print("no network:", exc)
"""


def test_socket_create_connection_is_caught(tmp_path: Path) -> None:
    code, rep = _audit("--script", _script(tmp_path, "net.py", NETWORK_SCRIPT))
    assert code == 1
    assert rep["verdict"] == "network attempt"
    step = rep["steps"][0]
    assert step["status"] == "network"
    assert step["exit_code"] == 0  # the script went on: it was recorded anyway
    assert set(_blocked(rep)) & {"socket.getaddrinfo", "socket.connect"}


def test_the_windows_audit_catches_the_same(tmp_path: Path) -> None:
    code, rep = _audit("--script", _script(tmp_path, "net.py", NETWORK_SCRIPT), tool=AUDIT_WINDOWS)
    assert code == 1
    assert _blocked(rep)


def test_a_program_other_than_dot_is_blocked(tmp_path: Path) -> None:
    body = "import subprocess, sys\nsubprocess.run([sys.executable, '-c', 'pass'])\n"
    code, rep = _audit("--script", _script(tmp_path, "prog.py", body))
    assert code == 1
    assert _blocked(rep) == ["subprocess.Popen"]


def test_os_system_is_blocked(tmp_path: Path) -> None:
    code, rep = _audit("--script", _script(tmp_path, "sys.py", "import os\nos.system('true')\n"))
    assert code == 1
    assert _blocked(rep) == ["os.system"]


def test_opening_a_browser_is_caught(tmp_path: Path) -> None:
    body = "import webbrowser\nwebbrowser.open('https://example.invalid/')\n"
    code, rep = _audit("--script", _script(tmp_path, "web.py", body))
    assert code == 1
    assert _blocked(rep) == ["webbrowser.open"]


def test_urllib_is_caught(tmp_path: Path) -> None:
    body = (
        "import urllib.request\n"
        "try:\n    urllib.request.urlopen('http://192.0.2.1/', timeout=1)\n"
        "except Exception:\n    pass\n"
    )
    code, rep = _audit("--script", _script(tmp_path, "url.py", body))
    assert code == 1
    assert "urllib.Request" in _blocked(rep)


@pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz `dot` is not installed")
def test_graphviz_dot_is_allowed(tmp_path: Path) -> None:
    body = "import subprocess\nsubprocess.run(['dot', '-V'], capture_output=True, check=True)\n"
    code, rep = _audit("--script", _script(tmp_path, "dot.py", body))
    assert code == 0, rep
    assert [e["kind"] for e in rep["steps"][0]["events"]] == ["allowed"]


def test_a_clean_script_passes(tmp_path: Path) -> None:
    code, rep = _audit("--script", _script(tmp_path, "ok.py", "print(sum(range(10)))\n"))
    assert code == 0
    assert rep["steps"][0]["status"] == "ok"


def test_the_allow_list_holds_only_dot_git_and_the_windows_version_probe() -> None:
    oa = _tool("offline_audit")
    # dot draws the diagram; git reads a file of a revision for `diff --rev` (AUD-73)
    assert oa.load_allow() == ["dot", "git"]
    # platform._syscmd_ver of the standard library, in the three forms that it tries
    assert oa.load_allow_commands() == [
        'cmd /c "ver"',
        'cmd /c "command /c ver"',
        'cmd /c "cmd /c ver"',
    ]
    data = json.loads((TOOLS / "offline_audit_allow.json").read_text(encoding="utf-8"))
    assert all(e["reason"] for e in data["allow"])


_POPEN = (
    "import sys\n"
    "try:\n"
    "    sys.audit('subprocess.Popen', r'C:\\Windows\\system32\\cmd.exe', {argv!r}, None, None)\n"
    "except PermissionError:\n"
    "    pass\n"
)


def test_the_windows_version_probe_is_allowed(tmp_path: Path) -> None:
    """The command line that platform.uname() starts on Windows when its WMI query fails
    (subprocess with shell=True: the executable is %COMSPEC%)."""
    argv = 'C:\\Windows\\system32\\cmd.exe /c "ver"'
    code, rep = _audit("--script", _script(tmp_path, "ver.py", _POPEN.format(argv=argv)))
    assert code == 0, rep
    assert [e["kind"] for e in rep["steps"][0]["events"]] == ["allowed"]


def test_cmd_with_other_arguments_is_blocked(tmp_path: Path) -> None:
    argv = 'C:\\Windows\\system32\\cmd.exe /c "curl example.invalid"'
    code, rep = _audit("--script", _script(tmp_path, "cmd.py", _POPEN.format(argv=argv)))
    assert code == 1
    assert [e["kind"] for e in rep["steps"][0]["events"]] == ["program"]


def test_an_allowed_command_needs_its_line(tmp_path: Path) -> None:
    oa = _tool("offline_audit")
    bad = tmp_path / "allow.json"
    entry = {"kind": "command", "reason": "no line"}
    bad.write_text(json.dumps({"allow": [entry]}), encoding="utf-8")
    with pytest.raises(ValueError):
        oa.load_allow_commands(bad)


def test_an_allow_entry_without_a_reason_is_refused(tmp_path: Path) -> None:
    oa = _tool("offline_audit")
    bad = tmp_path / "allow.json"
    bad.write_text(json.dumps({"allow": [{"kind": "program", "name": "curl"}]}), encoding="utf-8")
    with pytest.raises(ValueError):
        oa.load_allow(bad)


def test_the_static_scan(tmp_path: Path) -> None:
    oa = _tool("offline_audit")
    assert oa.static_scan() == []  # src/hds and src/wireviz
    pkg = tmp_path / "hds"
    pkg.mkdir()
    (pkg / "bad.py").write_text(
        "import ssl\nfrom PySide6 import QtNetwork\nimport subprocess\nx.openUrl(1)\n",
        encoding="utf-8",
    )
    (pkg / "good.py").write_text("import json\n", encoding="utf-8")
    found = oa.static_scan([pkg])
    assert len(found) == 4, found
    assert all("bad.py" in f for f in found)


# ---- REQ-OFFLINE-02: the strace lane and the installed program ---------------------------------
needs_strace = pytest.mark.skipif(
    not sys.platform.startswith("linux") or shutil.which("strace") is None,
    reason="the strace lane needs Linux and strace",
)

# EXAMPLE strace lines (strace -f -ff -qq -yy, as the strace lane runs it)
STRACE_LINES = (
    (ROOT / "tests" / "fixtures" / "offline_audit_strace.log")
    .read_text(encoding="utf-8")
    .splitlines()
)


def test_the_strace_parser_reads_files_programs_and_network_calls() -> None:
    oa = _tool("offline_audit")
    got = oa.parse_strace(STRACE_LINES, "/w")
    assert got["opened"] == {
        "/usr/lib/x86_64-linux-gnu/libc.so.6": "read",
        "/w/out.svg": "write",
        "/dev/null": "write",
        "/etc/resolv.conf": "read",
    }
    assert got["failed_opens"] == 1
    assert got["programs"] == ["/usr/bin/dot"]  # the execve that failed started nothing
    assert got["sockets"] == ["AF_INET"]
    verdicts = [(c["call"], c["address"], c["port"], c["verdict"]) for c in got["network"]]
    assert verdicts == [
        ("connect", "127.0.0.53", 53, "network"),  # DNS, also through the local resolver
        ("connect", "192.0.2.1", 443, "network"),  # failed, but tried
        ("connect", "/run/dbus/system_bus_socket", None, "local"),
        ("connect", "::1", 8080, "local"),
        ("sendto", "198.51.100.7", 123, "network"),  # the peer of a connected socket
        ("sendto", "", None, "local"),  # netlink: the kernel
        ("bind", "0.0.0.0", 5900, "network"),  # a server on every interface
    ]


def test_the_strace_judgement_uses_the_allow_list(tmp_path: Path) -> None:
    oa = _tool("offline_audit")
    trace = oa.parse_strace(STRACE_LINES, "/w")
    step = oa.StepResult("export", ["hds"], 0, "ok", trace=trace)
    allow = [e for e in oa.load_allow_paths() if e["pattern"] in ("/usr/lib/*", "/dev/null")]
    judged = oa.judge_trace([step], inside=["/w"], program_roots=["/opt/x"], own_programs=[],
                            programs=["dot"], allow_paths=allow)  # fmt: skip
    assert judged["findings"] == ["export: read outside the work folder: /etc/resolv.conf"]
    assert len(judged["network_findings"]) == 4
    assert judged["libraries"] == ["/usr/lib/x86_64-linux-gnu/libc.so.6"]
    assert judged["work_folder"]["files_written"] == ["out.svg"]
    assert [e["pattern"] for e in judged["files_outside"]] == ["/usr/lib/*", "/dev/null"]
    # a name look-up reads /etc/resolv.conf: the allow-list does not name it on purpose
    every = oa.load_allow_paths()
    assert not any(oa.path_matches("/etc/resolv.conf", e["pattern"]) for e in every)
    assert not any(oa.path_matches("/etc/hosts", e["pattern"]) for e in every)
    assert all(e["access"] == "read" for e in every if e["pattern"] != "/dev/null")


def test_the_audit_s_own_timeout_may_read_the_coreutils_messages_of_ubuntu_26_04() -> None:
    """R1: Ubuntu 26.04 ships the Rust coreutils (uutils). Its `timeout`, the audit's own tool
    that ends the Workbench step, reads its message catalogue at start. Only that folder is
    allowed, only for reading; the rest of /usr/share stays a finding."""
    oa = _tool("offline_audit")
    every = oa.load_allow_paths()
    ftl = "/usr/share/coreutils/locales/uucore/en-US.ftl"
    entry = next(e for e in every if oa.path_matches(ftl, e["pattern"]))
    assert entry["pattern"] == "/usr/share/coreutils/*" and entry["access"] == "read"
    assert "timeout" in entry["reason"]
    assert not any(oa.path_matches("/usr/share/misc/magic", e["pattern"]) for e in every)
    trace = {"opened": {ftl: "read"}, "programs": [], "network": [], "sockets": []}
    step = oa.StepResult("gui", ["hds"], 124, "ok", trace=trace)
    judged = oa.judge_trace([step], inside=["/w"], program_roots=["/opt/x"], own_programs=[],
                            programs=["dot"], allow_paths=every)  # fmt: skip
    assert judged["findings"] == []


def test_a_path_or_canary_entry_needs_its_keys(tmp_path: Path) -> None:
    oa = _tool("offline_audit")
    bad = tmp_path / "allow.json"
    for entry in (
        {"kind": "path", "pattern": "/usr/*", "reason": "no access"},
        {"kind": "path", "pattern": "/usr/*", "access": "all", "reason": "bad access"},
        {"kind": "path", "pattern": "/usr/*", "access": "read"},
        {"kind": "canary", "reason": "no pattern"},
    ):
        bad.write_text(json.dumps({"allow": [entry]}), encoding="utf-8")
        with pytest.raises(ValueError):
            oa.load_allow_paths(bad)


NATIVE_CONNECT = """\
import ctypes, struct
libc = ctypes.CDLL(None)
fd = libc.socket(2, 2, 0)  # AF_INET, SOCK_DGRAM: a native call, the audit hook does not see it
addr = struct.pack("=H", 2) + struct.pack("!H4s8x", 9, bytes([192, 0, 2, 1]))  # 192.0.2.1:9
libc.connect(fd, addr, len(addr))  # UDP: sets the peer only, sends no packet
"""


@needs_strace
def test_the_strace_lane_sees_a_native_connect(tmp_path: Path) -> None:
    code, rep = _audit("--strace", "--script", _script(tmp_path, "native.py", NATIVE_CONNECT))
    assert code == 1 and rep["verdict"] == "network attempt"
    assert not _blocked(rep)  # the hook saw nothing
    calls = rep["strace"]["network_calls"]
    assert [(c["call"], c["address"], c["port"]) for c in calls] == [("connect", "192.0.2.1", 9)]
    assert rep["findings"] == ["script0: network: connect AF_INET 192.0.2.1:9 (ok)"]


@needs_strace
@pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz `dot` is not installed")
def test_the_strace_lane_of_the_hds_workflow_is_clean(tmp_path: Path) -> None:
    out = tmp_path / "report" / "offline-audit-linux.json"
    code, rep = _audit("--strace", "--gui-seconds", "2", "--out", str(out))
    assert code == 0, rep["findings"]
    assert rep["lanes"][:2] == ["audit hook", "strace"]
    tr = rep["strace"]
    assert {Path(p).name for p in tr["programs"]} <= {"dot", "git", Path(sys.executable).name}
    assert any(Path(p).name == "dot" for p in tr["programs"])
    assert tr["libraries"] and tr["network_calls"] == [] and tr["findings"] == []
    assert any(f.endswith(".svg") for f in tr["work_folder"]["files_written"])
    # the JSON report and the Markdown summary next to it
    assert json.loads(out.read_text(encoding="utf-8"))["verdict"] == "clean"
    md = out.with_suffix(".md").read_text(encoding="utf-8")
    assert md.startswith("# Offline audit: clean") and "## strace" in md and "## Canaries" in md


# A stand-in for an installed program: shell built-ins only (no other program). It copies the
# harness file (with the canaries) into the HOME of the user: a leak that the scan must find.
FAKE_PROGRAM = """\
#!/bin/sh
if [ "$1" = gui ]; then while :; do :; done; fi
while IFS= read -r line; do printf '%s\\n' "$line"; done < "$2" > "$HOME/recent.txt"
exit 0
"""


def _fake_program(tmp_path: Path) -> str:
    prog = tmp_path / "bin" / "harness-design-studio"
    prog.parent.mkdir()
    prog.write_text(FAKE_PROGRAM, encoding="utf-8")
    prog.chmod(0o755)
    return str(prog)


@needs_strace
def test_the_installed_program_lane_finds_a_canary_outside_the_project(tmp_path: Path) -> None:
    """REQ-OFFLINE-03: a canary of the design data in the HOME of the user is a finding, unless
    a `canary` entry of the allow-list names that place with a reason."""
    prog = _fake_program(tmp_path)
    code, rep = _audit("--installed", prog, "--gui-seconds", "1")
    assert rep["target"] == f"installed program {prog}"
    assert rep["lanes"][:2] == ["installed program", "strace"]
    assert [s["status"] for s in rep["steps"]] == ["ok"] * len(rep["steps"]), rep["steps"]
    assert rep["steps"][-1]["name"] == "gui"
    assert rep["steps"][-1]["exit_code"] == 124  # the Workbench kept running until it was ended
    assert rep["static_findings"] == []  # no static scan of an installed program
    assert code == 1 and rep["verdict"] == "finding"
    assert rep["findings"] == ["canary outside the project: HOME/recent.txt"]
    allow = json.loads((TOOLS / "offline_audit_allow.json").read_text(encoding="utf-8"))
    allow["allow"].append({"kind": "canary", "pattern": "HOME/recent.txt",
                           "reason": "EXAMPLE: the list of recent files"})  # fmt: skip
    custom = tmp_path / "allow.json"
    custom.write_text(json.dumps(allow), encoding="utf-8")
    code, rep = _audit("--installed", prog, "--gui-seconds", "1", "--allow", str(custom))
    assert code == 0, rep["findings"]
    assert [a["place"] for a in rep["canaries"]["allowed"]] == ["HOME/recent.txt"]


# ---- REQ-OFFLINE-03: the canaries --------------------------------------------------------------
def test_the_canaries_go_into_the_design_data_of_a_pure_wireviz_file(tmp_path: Path) -> None:
    oa = _tool("offline_audit")
    can = oa.make_canaries()
    yml = oa.plant_canaries(tmp_path, can)
    assert can["harness name (file name)"] in yml.name
    text = yml.read_text(encoding="utf-8")
    meta = yml.with_name(yml.stem + ".meta.yaml").read_text(encoding="utf-8")
    for key in ("harness title", "signal name (pin label)"):
        assert can[key] in text
    for key in ("sidecar note (wire note)", "sidecar note (waiver reason)"):
        assert can[key] in meta
    assert oa.make_canaries()["token"] != can["token"]  # unique for each run
    from hds.meta import load_meta
    from wireviz import wireviz

    harness = wireviz.parse(yml, return_types="harness")  # rule 3: upstream WireViz reads it
    assert harness.metadata["title"].startswith("Bench lead")
    assert load_meta(yml.with_name(yml.stem + ".meta.yaml")).wire("W1", 1).note


def test_the_canary_scan(tmp_path: Path) -> None:
    import os
    import time

    oa = _tool("offline_audit")
    token = "hdscanary0123456789ab"
    home, shared, work = tmp_path / "home", tmp_path / "shared", tmp_path / "shared" / "work"
    (home / ".config").mkdir(parents=True)
    work.mkdir(parents=True)
    (home / ".config" / "app.conf").write_text(f"last={token}s\n", encoding="utf-8")
    (home / "wide.ini").write_bytes(f"x={token.upper()}".encode("utf-16-le"))
    (home / f"{token}h.svg").write_text("no token inside", encoding="utf-8")
    (home / "clean.txt").write_text("nothing", encoding="utf-8")
    (work / "project.yml").write_text(token, encoding="utf-8")  # pruned: the audit folder
    old = shared / "old.txt"
    old.write_text(token, encoding="utf-8")
    os.utime(old, (time.time() - 3600, time.time() - 3600))
    # R9: the start of the run comes from the file times, not from the clock and a sleep (a file
    # system with a coarse time step made the order of the two flaky). old.txt was not changed
    # after it (its change time on Linux is when utime ran), new.txt was.
    st = old.stat()
    since = max(st.st_mtime, st.st_ctime) + 1
    new = shared / "new.txt"
    new.write_text(token, encoding="utf-8")
    os.utime(new, (since + 10, since + 10))
    roots = [oa.ScanRoot("HOME", home), oa.ScanRoot("SYSTEM-TMP", shared, since)]
    hits, count = oa.scan_canaries(roots, token, prune=[work])
    assert sorted(h["place"] for h in hits) == [
        "HOME/.config/app.conf", f"HOME/{token}h.svg", "HOME/wide.ini", "SYSTEM-TMP/new.txt",
    ]  # fmt: skip
    assert count == 5
    allow = [{"kind": "canary", "pattern": "HOME/.config/*", "reason": "EXAMPLE"}]
    allowed, findings = oa.judge_canaries(hits, allow)
    assert [a["place"] for a in allowed] == ["HOME/.config/app.conf"]
    assert len(findings) == 3


def test_the_canary_scan_does_not_follow_a_junction_or_a_link(tmp_path: Path) -> None:
    """R14: AppData\\Local holds the junction "Application Data" that points back to Local. A
    process started from Git Bash may list it (Python under PowerShell is refused), and the scan
    followed it in a loop for minutes: the pytest timeout ended the worker. The scan follows no
    junction and no link."""
    oa = _tool("offline_audit")
    token = "hdscanary0123456789ab"
    local = tmp_path / "home" / "Local"
    local.mkdir(parents=True)
    (local / "leak.txt").write_text(token, encoding="utf-8")
    loop = local / "Application Data"
    if sys.platform == "win32":
        import _winapi  # Windows only

        _winapi.CreateJunction(str(local), str(loop))
    else:
        loop.symlink_to(local, target_is_directory=True)
    hits, count = oa.scan_canaries([oa.ScanRoot("HOME", tmp_path / "home")], token, prune=[])
    assert [h["place"] for h in hits] == ["HOME/Local/leak.txt"]
    assert count == 1


def test_the_canary_roots_of_each_platform(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    oa = _tool("offline_audit")
    for name in ("appdata", "local", "temp", "home", "run"):
        (tmp_path / name).mkdir()
    env = {"APPDATA": str(tmp_path / "appdata"), "LOCALAPPDATA": str(tmp_path / "local"),
           "TEMP": str(tmp_path / "temp"), "HOME": str(tmp_path / "home"),
           "XDG_RUNTIME_DIR": str(tmp_path / "run")}  # fmt: skip
    monkeypatch.setattr(oa.sys, "platform", "win32")
    win = {r.label: r for r in oa.canary_roots(tmp_path / "w", 1.0, env)}
    assert set(win) == {"HOME", "TMP", "APPDATA", "LOCALAPPDATA", "TEMP"}
    assert win["HOME"].since is None and win["APPDATA"].since == 1.0
    monkeypatch.setattr(oa.sys, "platform", "linux")
    lin = {r.label for r in oa.canary_roots(tmp_path / "w", 1.0, env)}
    assert {"HOME", "TMP", "SYSTEM-TMP", "RUNTIME", "REAL-HOME"} <= lin


# ---- REQ-OFFLINE-06: the Windows evidence ------------------------------------------------------
PY = r"C:\hostedtoolcache\windows\Python\3.14.0\x64\python.exe"
DOT = r"C:\Program Files\Graphviz\bin\dot.exe"


def _events() -> list[dict[str, Any]]:
    """EXAMPLE Security events of a run (the fields of Get-WinEvent's EventData)."""
    vol = r"\device\harddiskvolume4"
    return [
        {"Id": 5157, "Application": vol + PY[2:].lower(), "Direction": "%%14593",
         "SourceAddress": "10.1.0.4", "SourcePort": "50000", "DestAddress": "192.0.2.1",
         "DestPort": "443", "ProcessID": "4000"},
        {"Id": 5156, "Application": vol + DOT[2:].lower(), "Direction": "%%14593",
         "SourceAddress": "127.0.0.1", "SourcePort": "50001", "DestAddress": "127.0.0.1",
         "DestPort": "50002", "ProcessID": "4100"},
        {"Id": 5156, "Application": vol + r"\actions-runner\bin\runner.worker.exe",
         "Direction": "%%14593", "SourceAddress": "10.1.0.4", "SourcePort": "50003",
         "DestAddress": "140.82.112.3", "DestPort": "443", "ProcessID": "900"},
        {"Id": 4688, "ProcessId": "0x3e8", "NewProcessId": "0xfa0", "NewProcessName": PY,
         "ParentProcessName": PY, "CommandLine": "python offline_audit.py --child x.json"},
        {"Id": 4688, "ProcessId": "0x3e8", "NewProcessId": "0x10", "ParentProcessName": PY,
         "NewProcessName": r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe",
         "CommandLine": "powershell -Command Get-WinEvent"},
        {"Id": 4688, "ProcessId": "0xfa0", "NewProcessId": "0x1004", "NewProcessName": DOT,
         "ParentProcessName": PY, "CommandLine": "dot -Tsvg"},
        {"Id": 4688, "ProcessId": "0xfa0", "NewProcessId": "0x1005",
         "NewProcessName": r"C:\Windows\System32\conhost.exe", "ParentProcessName": PY,
         "CommandLine": "conhost.exe 0xffffffff -ForceV1"},
        {"Id": 4688, "ProcessId": "0xfa0", "NewProcessId": "0x1006",
         "NewProcessName": r"C:\Windows\System32\curl.exe", "ParentProcessName": PY,
         "CommandLine": "curl https://example.invalid/"},
    ]  # fmt: skip


def test_the_windows_events_of_the_audited_programs() -> None:
    ow = _tool("offline_audit_windows")
    judged = ow.judge_events(_events(), [PY, DOT], audit_pid=0x3E8, allowed=["dot"])
    assert [c["event"] for c in judged["connections"]] == [5157, 5156]  # not the runner's own
    assert judged["network_findings"] == [
        "Windows event 5157 (blocked, out): python.exe 10.1.0.4:50000 -> 192.0.2.1:443"
    ]  # a loopback connection of dot.exe is local
    assert judged["steps"] == 1  # the audit's own PowerShell is not a step
    assert [Path(p["program"].replace("\\", "/")).name for p in judged["processes"]] == [
        "python.exe", "dot.exe", "conhost.exe", "curl.exe",
    ]  # fmt: skip
    assert judged["findings"] == [
        r"Windows event 4688: a step started C:\Windows\System32\curl.exe "
        "(curl https://example.invalid/)"
    ]


def test_a_reused_process_id_does_not_loop_the_process_tree() -> None:
    """Windows reuses process IDs: a later 4688 event can name as creator a PID that an
    ancestor had. The tree walk takes each event once, so it ends (a run on CI went on for
    23 minutes and stopped with a MemoryError)."""
    ow = _tool("offline_audit_windows")
    events = _events() + [
        {"Id": 4688, "ProcessId": "0x1004", "NewProcessId": "0xfa0", "NewProcessName": DOT,
         "ParentProcessName": DOT, "CommandLine": "dot -V"},
    ]  # fmt: skip
    judged = ow.judge_events(events, [PY, DOT], audit_pid=0x3E8, allowed=["dot"])
    names = [Path(p["program"].replace("\\", "/")).name for p in judged["processes"]]
    assert names == ["python.exe", "dot.exe", "conhost.exe", "curl.exe", "dot.exe"]


UPDATER = r"C:\Program Files (x86)\Google\GoogleUpdater\updater.exe"


def _reuse_events(*, with_end: bool) -> list[dict[str, Any]]:
    """EXAMPLE events of a run in which Windows gives the PID 0xfa0 of an ended hds step to a
    runner program, which then starts updater.exe (as on the 6.23.0 pull request run)."""
    t = "2026-12-18T10:00:{:02d}.0000000Z".format
    events = [
        {"Id": 4688, "Record": "1", "Time": t(1), "ProcessId": "0x3e8", "NewProcessId": "0xfa0",
         "NewProcessName": PY, "ParentProcessName": PY, "CommandLine": "python -c step"},
        {"Id": 4688, "Record": "2", "Time": t(2), "ProcessId": "0xfa0", "NewProcessId": "0x1004",
         "NewProcessName": DOT, "ParentProcessName": PY, "CommandLine": "dot -Tsvg"},
        {"Id": 4689, "Record": "3", "Time": t(3), "ProcessId": "0x1004", "ProcessName": DOT},
        {"Id": 4689, "Record": "4", "Time": t(4), "ProcessId": "0xfa0", "ProcessName": PY},
        {"Id": 4688, "Record": "5", "Time": t(5), "ProcessId": "0x200", "NewProcessId": "0xfa0",
         "NewProcessName": UPDATER, "ParentProcessName": r"C:\Windows\System32\svchost.exe",
         "CommandLine": "updater.exe --wake"},
        {"Id": 4688, "Record": "6", "Time": t(6), "ProcessId": "0xfa0", "NewProcessId": "0x2000",
         "NewProcessName": UPDATER, "ParentProcessName": UPDATER,
         "CommandLine": "updater.exe --crash-handler"},
    ]  # fmt: skip
    events = [e for e in events if with_end or e["Id"] != 4689]
    return events[::-1]  # Get-WinEvent gives the newest event first


@pytest.mark.parametrize("with_end", [True, False])
def test_a_reused_process_id_does_not_blame_hds_for_a_runner_program(with_end: bool) -> None:
    """A program that a runner program starts under the PID of an ended hds step is not a
    step's program (R-OFF-10..12): the parent is found by PID and time. With the 4689 event or
    without it (the next 4688 event at the PID ends the life of the step)."""
    ow = _tool("offline_audit_windows")
    judged = ow.judge_events(_reuse_events(with_end=with_end), [PY, DOT], audit_pid=0x3E8,
                             allowed=["dot"])  # fmt: skip
    assert judged["findings"] == []
    assert [Path(p["program"].replace("\\", "/")).name for p in judged["processes"]] == [
        "python.exe", "dot.exe",
    ]  # fmt: skip
    assert [(r["pid"], r["program"], r["command_line"]) for r in judged["reused"]] == [
        (0xFA0, UPDATER, "updater.exe --crash-handler")
    ]
    assert judged["reused"][0]["was"] == PY
    ended = "2026-12-18T10:00:04.0000000Z" if with_end else "before 2026-12-18T10:00:05.0000000Z"
    assert judged["reused"][0]["ended"] == ended


def test_a_real_child_at_a_reused_pid_is_still_a_finding() -> None:
    """A program that a step starts while it runs is a finding, also when its PID is reused
    later, and a second step that gets the same PID is followed again (R-OFF-13)."""
    ow = _tool("offline_audit_windows")
    t = "2026-12-18T10:01:{:02d}.0000000Z".format
    curl = r"C:\Windows\System32\curl.exe"
    events = _reuse_events(with_end=True) + [
        {"Id": 4688, "Record": "7", "Time": t(1), "ProcessId": "0x3e8", "NewProcessId": "0xfa0",
         "NewProcessName": PY, "ParentProcessName": PY, "CommandLine": "python -c step2"},
        {"Id": 4688, "Record": "8", "Time": t(2), "ProcessId": "0xfa0", "NewProcessId": "0x3000",
         "NewProcessName": curl, "ParentProcessName": PY, "CommandLine": "curl x"},
        # the same time as the next start: the record number keeps the order
        {"Id": 4689, "Record": "9", "Time": t(3), "ProcessId": "0xfa0", "ProcessName": PY},
        {"Id": 4688, "Record": "10", "Time": t(3), "ProcessId": "0x200", "NewProcessId": "0xfa0",
         "NewProcessName": UPDATER, "ParentProcessName": UPDATER, "CommandLine": "updater.exe"},
        {"Id": 4688, "Record": "11", "Time": t(4), "ProcessId": "0x3000",
         "NewProcessId": "0x3004", "NewProcessName": UPDATER, "ParentProcessName": curl,
         "CommandLine": "updater.exe --by-curl"},
    ]  # fmt: skip
    judged = ow.judge_events(events, [PY, DOT], audit_pid=0x3E8, allowed=["dot"])
    assert judged["steps"] == 2
    assert judged["findings"] == [
        f"Windows event 4688: a step started {curl} (curl x)",
        f"Windows event 4688: a step started {UPDATER} (updater.exe --by-curl)",
    ]  # curl still runs when it starts updater.exe: its PID is not reused
    assert [p["depth"] for p in judged["processes"]] == [0, 1, 0, 1, 2]


def test_the_windows_settings_scripts() -> None:
    ow = _tool("offline_audit_windows")
    fw = ow.firewall_script([PY, DOT])
    assert fw.count("New-NetFirewallRule") == 4 and "-Action Block" in fw
    assert "-Direction Outbound" in fw and "-Direction Inbound" in fw
    assert "Set-NetFirewallProfile -Name $off -Enabled True" in fw
    assert f"-Program '{DOT}'" in fw
    assert "Remove-NetFirewallRule -Group 'hds-offline-audit'" in ow.firewall_undo_script([])
    policy = ow.audit_policy_script()
    for guid in ow.SUBCATEGORIES.values():
        assert f"/subcategory:'{guid}' /success:enable /failure:enable" in policy
    assert "{0CCE922C-69AE-11D9-BED3-505054503030}" in policy  # Process Termination (4689)
    assert "ProcessCreationIncludeCmdLine_Enabled" in policy
    csv_text = (
        "Machine Name,Policy Target,Subcategory,Subcategory GUID,Inclusion Setting,"
        "Exclusion Setting\n"
        "RUNNER,System,Process Creation,{0CCE922B-69AE-11D9-BED3-505054503030},No Auditing,\n"
        "RUNNER,System,Filtering Platform Connection,{0CCE9226-69AE-11D9-BED3-505054503030},"
        "Success,\n"
    )
    before = ow.parse_auditpol(csv_text)
    assert before == {"{0CCE922B-69AE-11D9-BED3-505054503030}": "No Auditing",
                      "{0CCE9226-69AE-11D9-BED3-505054503030}": "Success"}  # fmt: skip
    undo = ow.audit_policy_undo_script(before, None)
    assert "{0CCE9226-69AE-11D9-BED3-505054503030}' /success:enable /failure:disable" in undo
    assert "Remove-ItemProperty" in undo
    events = ow.events_script(1767225600.0, 1767225700.0)
    assert "Id=5156,5157,5152,4688,4689" in events and "2026-01-01T00:00:00Z" in events
    assert "Record = $e.RecordId" in events


def test_the_windows_evidence_around_the_steps() -> None:
    """The rules and the audit policy go on before the steps, the events are read and judged
    after them, and the settings are put back; what cannot be collected is named."""
    ow = _tool("offline_audit_windows")
    scripts: list[str] = []
    events = [e for e in _events() if e["Id"] == 5156]

    def fake(script: str) -> tuple[int, str, str]:
        scripts.append(script)
        if "New-NetFirewallRule" in script:
            rules = [f"{d} Block {p}" for p in (PY, DOT) for d in ("Outbound", "Inbound")]
            return 0, json.dumps({"off": ["Public"], "rules": rules}), ""
        if "auditpol /get" in script:
            # auditpol prints lines before the JSON; its CSV has blank lines between the rows
            said = "The command was successfully executed.\r\n" * 3
            return 0, said + json.dumps({"before": "\nMachine Name,Subcategory GUID,Inclusion "
                                                   "Setting\n\nX,{0CCE922B-69AE-11D9-BED3-"
                                                   "505054503030},Success\n",
                                         "cmdline": None}), ""  # fmt: skip
        if "Get-WinEvent" in script:
            return 0, json.dumps(events), ""
        return 0, "", ""

    ev = ow.WindowsEvidence(run=fake, allowed=["dot"])
    ev.start([PY, DOT])
    result = ev.stop()
    parts = result["parts"]
    assert parts["firewall"]["status"].startswith("block rules active (4 of 4")
    assert "Public" in parts["firewall"]["status"]
    assert parts["audit policy"]["status"].startswith("on for the run")
    assert parts["network events (5156, 5157, 5152)"]["status"].startswith("1 events")
    assert parts["process events (4688, 4689)"]["status"].startswith("not collected")
    assert result["network_findings"] == [] and result["findings"] == []
    undo = scripts[-1]
    assert "Remove-NetFirewallRule" in undo and "Set-NetFirewallProfile -Name 'Public'" in undo
    assert "/subcategory:'{0CCE922B-69AE-11D9-BED3-505054503030}' /success:enable" in undo

    def refused(script: str) -> tuple[int, str, str]:
        return 1, "", "Access is denied."

    ev = ow.WindowsEvidence(run=refused, allowed=["dot"])
    ev.start([PY])
    parts = ev.stop()["parts"]
    assert parts["firewall"]["status"] == "not collected: Access is denied."
    assert all(p["status"].startswith("not collected") for p in parts.values())


def test_the_markdown_summary_of_a_report(tmp_path: Path) -> None:
    oa = _tool("offline_audit")
    code, rep = _audit("--script", _script(tmp_path, "ok.py", "print(1)\n"))
    md = oa.report_markdown(rep)
    assert md.startswith("# Offline audit: clean") and "## Steps" in md and "| script0 |" in md
    rep["windows"] = {"parts": {"firewall": {"status": "not collected: EXAMPLE",
                                             "details": ["Outbound Block x.exe"]}}}  # fmt: skip
    assert "- firewall: not collected: EXAMPLE" in oa.report_markdown(rep)


def test_the_hook_names_a_program_in_a_quoted_windows_path() -> None:
    """On Windows the Popen audit event carries one command line; git lives in a folder with a
    space (C:\\Program Files\\Git), so the program name comes from the quoted first word."""
    oa = _tool("offline_audit")
    line = '"C:\\Program Files\\Git\\bin\\git.EXE" -c protocol.allow=never -C "C:\\x y" show HEAD'
    assert oa._split_command(line) == (
        "C:\\Program Files\\Git\\bin\\git.EXE",
        '-c protocol.allow=never -C "C:\\x y" show HEAD',
    )
    assert oa._split_command('dot -Kdot -Tsvg -O "a b.tmp"') == (
        "dot",
        '-Kdot -Tsvg -O "a b.tmp"',
    )
    assert oa._split_command('  cmd /c "ver"') == ("cmd", '/c "ver"')
    assert oa._split_command("") == ("", "")
    assert oa._split_command('"C:\\no end') == ("C:\\no end", "")
