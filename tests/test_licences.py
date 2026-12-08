# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Every runtime dependency has a licence that may be combined with GPL-3.0-only. The licences
are read from the metadata of the installed distributions (tools/collect_licences.py); an
unknown or empty licence fails."""

from __future__ import annotations

import importlib
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
# The runtime closure on Linux without the `gui` extra (Windows adds colorama through click)
BASE = {
    "harness-design-studio",
    "click",
    "pyyaml",
    "pillow",
    "graphviz",
    "openpyxl",
    "et-xmlfile",
    "defusedxml",
}
GUI = {"pyside6-essentials", "shiboken6"}


def _tool(name: str) -> ModuleType:
    if str(TOOLS) not in sys.path:
        sys.path.insert(0, str(TOOLS))
    return importlib.import_module(name)


def test_every_runtime_dependency_has_an_allowed_licence() -> None:
    cl = _tool("collect_licences")
    rows, missing = cl.collect()
    names = {_tool("runtime_deps").norm(r["name"]) for r in rows}
    assert BASE <= names, names
    try:
        importlib.import_module("PySide6")
    except ImportError:
        pass
    else:
        assert GUI <= names
    assert not {"pytest", "ruff", "mypy", "pytest-qt"} & names  # dev tools are not shipped
    assert missing == [] or set(missing) <= {"PySide6-Essentials"}, missing
    rejected = [r for r in rows if r["verdict"] != "allowed"]
    assert not rejected, rejected


def test_this_program_is_gpl_3_only() -> None:
    cl = _tool("collect_licences")
    rows, _ = cl.collect()
    own = next(r for r in rows if r["name"] == "harness-design-studio")
    assert own["licence"] == "GPL-3.0-only"


def test_the_tool_exits_0() -> None:
    proc = subprocess.run(
        [sys.executable, str(TOOLS / "collect_licences.py")],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "0 rejected" in proc.stdout


@pytest.mark.parametrize(
    "lic",
    [
        "MIT", "MIT-CMU", "BSD-3-Clause", "BSD-2-Clause", "BSD License", "PSFL", "PSF-2.0",
        "Apache-2.0", "Apache Software License", "ISC", "HPND", "MPL-2.0", "LGPL-3.0-only",
        "LGPL-3.0-or-later", "GPL-3.0-only", "GPL-3.0-or-later", "MIT License",
        "LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only",  # PySide6 and shiboken6
        "Apache-2.0 OR BSD-2-Clause", "(MIT AND BSD-3-Clause)", "mit",
    ],
)  # fmt: skip
def test_allowed(lic: str) -> None:
    assert _tool("collect_licences").classify(lic) == "allowed"


@pytest.mark.parametrize(
    "lic",
    [
        "", "UNKNOWN", "Proprietary", "GPL-2.0-only", "AGPL-3.0-only", "SSPL-1.0",
        "MIT AND GPL-2.0-only", "GPL-2.0-only OR AGPL-3.0-only", "GPL-3.0-only WITH Foo-exception",
        "MIT OR", "(MIT", "Mozilla Public License 1.1", "EPL-2.0", "CC-BY-NC-4.0",
    ],
)  # fmt: skip
def test_rejected(lic: str) -> None:
    assert _tool("collect_licences").classify(lic) == "rejected"
