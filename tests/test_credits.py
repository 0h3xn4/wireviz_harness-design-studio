# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The credits of every source and the disclaimer: CREDITS.md and DISCLAIMER.md, the README, the
About window of the Workbench and LICENSES/SOURCES.txt of the release packages name the same
works. A new runtime dependency, bundled work or Windows Graphviz library fails here until it is
credited."""

from __future__ import annotations

import importlib
import re
import sys
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
CREDITS = ROOT / "CREDITS.md"
DISCLAIMER = ROOT / "DISCLAIMER.md"
# The standards that the rules and the manuals name (docs/ECSS_RULES.md, hds.config)
STANDARDS = (
    "ECSS-Q-ST-30-11C",
    "ECSS-E-ST-20-07C",
    "ESCC 3901",
    "NASA-STD-8739.4A",
    "MIL-STD-681",
    "MIL-DTL-83513",
)
# How CREDITS.md writes a distribution whose name differs from the words of the page
WRITTEN = {"pyside6-essentials": "PySide6", "shiboken6": "shiboken6", "et-xmlfile": "et-xmlfile"}


def _tool(name: str) -> ModuleType:
    if str(TOOLS) not in sys.path:
        sys.path.insert(0, str(TOOLS))
    return importlib.import_module(name)


def _credits() -> str:
    return CREDITS.read_text(encoding="utf-8")


def _section(text: str, heading: str) -> str:
    m = re.search(rf"^## {re.escape(heading)}\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    assert m, heading
    return m.group(1)


def test_the_pages_exist_and_the_readme_points_to_them() -> None:
    assert _credits().startswith("# Credits and sources\n")
    disclaimer = DISCLAIMER.read_text(encoding="utf-8")
    assert disclaimer.startswith("# Disclaimer\n")
    for words in ("No warranty", "Not certified", "Not endorsed", "trademarks", "Example data"):
        assert words.lower() in disclaimer.lower(), words
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    head = readme.split("## Contents", 1)[0]
    assert "(CREDITS.md)" in head and "(DISCLAIMER.md)" in head  # the links under the badges
    status = _section(readme, "Status and licence")
    assert "**Credits.**" in status and "(CREDITS.md)" in status
    assert "**Disclaimer.**" in status and "(DISCLAIMER.md)" in status
    assert "Daniel Rojas and the WireViz contributors" in status


def test_every_runtime_dependency_is_credited() -> None:
    rd = _tool("runtime_deps")
    text = _credits().lower()
    closure = rd.runtime_closure()
    for key in closure.names():
        if key == "harness-design-studio":
            continue
        word = WRITTEN.get(key, closure.dists[key].metadata["Name"]).lower()
        assert word in text, f"{key} is not named on CREDITS.md"
    # click 8.2 and later neither needs nor imports colorama, so no package holds it: credited, it
    # did not match the packages (LIC-10)
    assert "colorama" not in closure.names()
    assert "colorama" not in text


def test_every_bundled_work_and_windows_library_is_credited() -> None:
    text = _credits()
    for name, _lic, _path in _tool("collect_licences").BUNDLED:
        for word in re.findall(r"Inter|JetBrains Mono|Lucide|Feather", name):
            assert word in text, name
    fz = _tool("freeze")
    windows = _section(text, "What the release packages also hold")
    for _pattern, part, _spdx, _texts in fz.WINDOWS_GV_LICENCES:
        assert part.split(" (")[0] in windows, part
        assert part in fz.WINDOWS_SOURCES, part
    # the FreeType licence asks for this sentence in the documentation of a binary package
    assert "based in part on the work of the FreeType Team" in windows


def test_the_standards_of_the_rules_are_credited() -> None:
    table = _section(_credits(), "Standards and documents that the program refers to")
    for name in STANDARDS:
        assert name in table, name


def test_the_about_window_names_the_sources_and_the_disclaimer() -> None:
    from hds.gui import strings as S

    about = S.ABOUT
    text = _credits()
    for work in (
        "WireViz",
        "Daniel Rojas",
        "Graphviz",
        "Python",
        "Qt for Python",
        "PySide6",
        "click",
        "PyYAML",
        "Pillow",
        "openpyxl",
        "et-xmlfile",
        "defusedxml",
        "Inter",
        "JetBrains Mono",
        "Lucide",
        "Feather",
        *STANDARDS[:5],
    ):
        assert work in about, work
        assert work in text, work
    for words in ("no warranty", "not certified", "endorsed", "belong to their owners"):
        assert words in about, words
    assert "CREDITS.md" in about and "DISCLAIMER.md" in about
    assert "http" not in about  # names only (rule 6)


def _pkgs() -> list[tuple[str, str]]:
    return [
        ("harness-design-studio", "9.9.9"),
        ("click", "8.5.1"),
        ("PySide6_Essentials", "6.12.1"),
        ("shiboken6", "6.12.1"),
    ]


def test_sources_txt_names_the_version_and_the_source_of_each_part() -> None:
    fz = _tool("freeze")
    linux = {
        "platform": "linux",
        "distro": "ubuntu-24.04",
        "components": [
            {"kind": "generic", "name": "CPython", "version": "3.13.1"},
            {"kind": "deb", "name": "libgvc6", "version": "2.42.2-9ubuntu0.1",
             "source": "graphviz", "source_version": "2.42.2-9ubuntu0.1"},
        ],
    }  # fmt: skip
    text = fz.sources_text("9.9.9", "3.13.1", _pkgs(), linux, "6.22.3")
    assert "(the tag v9.9.9)" in text
    assert "- click 8.5.1: https://pypi.org/project/click/8.5.1/#files" in text
    assert "qt-everywhere-src-6.12.1" in text and "pyside-setup-everywhere-src-6.12.1" in text
    assert "PySide6_Essentials" not in text and "harness-design-studio 9.9.9:" not in text
    assert "https://launchpad.net/ubuntu/+source/graphviz/2.42.2-9ubuntu0.1" in text
    assert "PyInstaller 6.22.3" in text
    windows = {
        "platform": "windows",
        "components": [
            {"kind": "generic", "name": "CPython", "version": "3.13.1"},
            {"kind": "generic", "name": "Graphviz", "version": "16.1.2"},
            {"kind": "generic", "name": "cairo", "version": ""},
        ],
    }
    text = fz.sources_text("9.9.9", "3.13.1", _pkgs(), windows)
    assert "- Graphviz 16.1.2: https://gitlab.com/graphviz/graphviz" in text
    assert "- cairo version not recorded in the file: https://cairographics.org/snapshots/" in text
    windows["components"].append({"kind": "generic", "name": "NewLib", "version": "1"})
    with pytest.raises(SystemExit, match="NewLib"):
        fz.sources_text("9.9.9", "3.13.1", _pkgs(), windows)


def test_qt_is_used_under_the_lgpl_and_the_commercial_qt_notice_is_not_shipped() -> None:
    cl = _tool("collect_licences")
    ns = "pyside6_essentials-6.12.1.dist-info/licenses"
    assert not cl.shipped_licence_file(f"{ns}/LicenseRef-Qt-Commercial.txt")
    assert not cl.shipped_licence_file(
        "shiboken6-6.12.1.dist-info/licenses/LicenseRef-Qt-Commercial.txt"
    )
    assert cl.shipped_licence_file(f"{ns}/LICENSE.LGPL3")
    assert cl.shipped_licence_file("pillow-13.0.0.dist-info/licenses/LICENSE")
    assert not cl.shipped_licence_file("PySide6/QtCore.pyi")
    freeze = (ROOT / "tools" / "freeze.py").read_text(encoding="utf-8")
    assert "uses it under the LGPL-3.0-only and holds no" in freeze
    qt = _section(_credits(), "What the release packages also hold")
    assert "use them under the LGPL-3.0-only" in qt and "hold no commercial Qt licence" in qt


def test_the_wheel_and_the_sdist_carry_the_credits_and_the_disclaimer() -> None:
    """LIC-07: a pip user has neither the User Manual PDF nor the LICENSES folder of a package,
    so the licence files of the distribution hold the credits and the disclaimer too (setuptools
    puts them into .dist-info/licenses/ and the sdist; tools/release_check.py checks the
    installed wheel)."""
    import tomllib

    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert project["license"] == "GPL-3.0-only"
    assert {"LICENSE", "CREDITS.md", "DISCLAIMER.md"} <= set(project["license-files"])
    check = (TOOLS / "release_check.py").read_text(encoding="utf-8")
    assert "'CREDITS.md'" in check and "'DISCLAIMER.md'" in check
