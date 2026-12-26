# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""hds works offline: no module of `src/hds` imports a network module or opens a URL. The
local Graphviz `dot` call of WireViz (`subprocess`) is permitted."""

from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HDS = ROOT / "src" / "hds"
NETWORK = {
    "socket",
    "ssl",
    "http",
    "urllib",
    "urllib3",
    "requests",
    "httpx",
    "aiohttp",
    "ftplib",
    "smtplib",
    "poplib",
    "imaplib",
    "telnetlib",
    "xmlrpc",
    "webbrowser",
    "websocket",
    "websockets",
    "asyncio",
    "PySide6.QtNetwork",
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets",
}
NETWORK_CALLS = {"openUrl", "urlopen"}


def _modules(tree: ast.AST) -> set[str]:
    out: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            out |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            out.add(node.module)
            out |= {f"{node.module}.{a.name}" for a in node.names}
    return out


def test_no_hds_module_imports_a_network_module() -> None:
    bad = []
    for path in sorted(HDS.rglob("*.py")):
        for mod in _modules(ast.parse(path.read_text(encoding="utf-8"))):
            top = mod.split(".")[0]
            if top in NETWORK or mod in NETWORK or any(mod.startswith(n + ".") for n in NETWORK):
                bad.append(f"{path.relative_to(ROOT)}: {mod}")
    assert not bad, bad


def test_no_hds_module_opens_a_url() -> None:
    bad = []
    for path in sorted(HDS.rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Attribute) and node.attr in NETWORK_CALLS:
                bad.append(f"{path.relative_to(ROOT)}:{node.lineno}: {node.attr}")
    assert not bad, bad


# The modules that may start a process, and the one function in each that does it:
# - `dot -V`, to tell whether Graphviz is installed;
# - the local `git show` of `harness-design-studio diff --rev` (REQ-CC-03): it reads one file of a
#   revision from the repository on disk, with every Git transport off (`protocol.allow=never`),
#   so it cannot reach a network (rule 6).
# git_show.py: `git_show` and `git_revision` (the title line of a block diagram PDF) both start
# git through its one function `_run`
# - dot_limit.py: the `dot` call of WireViz (through the `graphviz` package) with a time limit
#   (R200): the same local `dot` command that the package would start, in its one function `_run`
SUBPROCESS_ALLOWED = {
    "git_show.py": "_run",
    "dot_limit.py": "_run",
}


def test_subprocess_is_only_the_graphviz_and_the_git_call() -> None:
    """hds starts no process itself except Graphviz `dot` (its drawings and `dot -V`, with a time
    limit, CHKH-13) and the local `git` (`git show`, and the revision of a file), each in one
    function."""
    for path in sorted(HDS.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        if "subprocess" not in _modules(tree):
            continue
        assert path.name in SUBPROCESS_ALLOWED, path
        name = SUBPROCESS_ALLOWED[path.name]
        fns = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name]
        assert len(fns) == 1, f"{path}: no function {name}"
        inside = {id(n) for n in ast.walk(fns[0])}
        for node in ast.walk(tree):
            if isinstance(node, ast.Name) and node.id == "subprocess":
                assert id(node) in inside, f"{path}:{node.lineno}: subprocess outside {name}"


def test_the_git_call_turns_every_transport_off() -> None:
    text = (HDS / "git_show.py").read_text(encoding="utf-8")
    assert '"protocol.allow=never"' in text and '"GIT_NO_LAZY_FETCH": "1"' in text


def test_wireviz_itself_needs_no_network() -> None:
    wv = ROOT / "src" / "wireviz"
    for path in sorted(wv.rglob("*.py")):
        mods = _modules(ast.parse(path.read_text(encoding="utf-8")))
        assert not {m.split(".")[0] for m in mods} & (NETWORK - {"asyncio"}), path


def test_importing_hds_loads_no_network_module() -> None:
    """The import of the command line and the plan writer loads no network module (a stdlib
    module such as xml.sax.saxutils can load urllib, http, socket and ssl)."""
    import subprocess
    import sys

    # The baseline is what the standard library loads itself: pathlib loads urllib.parse before
    # Python 3.12, and platform.system() (the graphviz package calls it) loads socket on Windows
    # to read the computer name.
    code = (
        "import sys, pathlib, platform; platform.system(); base = set(sys.modules); "
        "import hds.cli, hds.ods, hds.ods.odf, hds.adapter, hds.drc, hds.export, hds.provenance; "
        "hds.provenance.environment(); "
        "print(sorted(m for m in set(sys.modules) - base if m.split('.')[0] in "
        "{'urllib','http','socket','ssl','ftplib','smtplib','requests','urllib3'}))"
    )
    out = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    ).stdout.strip()
    assert out == "[]", out
