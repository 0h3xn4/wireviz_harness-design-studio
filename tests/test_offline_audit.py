# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""tools/offline_audit.py: the hds workflow on the fixture runs with the network blocked and is
clean; a script that tries the network (or starts a program other than `dot`) is caught."""

from __future__ import annotations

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


def _blocked(rep: dict[str, Any]) -> list[str]:
    return [e["event"] for s in rep["steps"] for e in s["events"] if e["blocked"]]


@pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz `dot` is not installed")
def test_the_hds_workflow_on_the_fixture_is_clean() -> None:
    code, rep = _audit("--gui-seconds", "2")
    steps = {s["name"]: s for s in rep["steps"]}
    assert set(steps) == {"export", "drc", "plan", "gui"}
    assert code == 0, json.dumps(rep, indent=2)
    assert rep["verdict"] == "clean"
    assert not _blocked(rep)
    assert rep["static_findings"] == []
    for name in ("export", "drc", "plan"):
        assert steps[name]["status"] == "ok", steps[name]
    assert steps["gui"]["status"] in ("ok", "skipped")
    # the diagram really was drawn: the only program started is Graphviz `dot`
    started = [e for e in steps["export"]["events"] if e["event"] == "subprocess.Popen"]
    assert started and all(e["kind"] == "allowed" for e in started)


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


def test_the_allow_list_holds_only_dot_and_the_windows_version_probe() -> None:
    oa = _tool("offline_audit")
    assert oa.load_allow() == ["dot"]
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
