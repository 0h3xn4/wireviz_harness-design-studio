# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Packaging texts and records that the documentation pass of 6.47.0 found out of date: the .deb
copyright file named no SIL Open Font License although the program and its PDF documents embed
Inter and JetBrains Mono; INSTALL.txt and the Information page of the Windows setup named only
the licence, with no word of CREDITS.md, DISCLAIMER.md or the missing warranty; and comments and
records that no longer held (the Git uses in the offline audit allow list, the modules that start
a process, the tutorial videos kept off master, colorama in the constraints of the freeze)."""

from __future__ import annotations

import importlib
import json
import re
import sys
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _build_installer() -> ModuleType:
    tools = str(ROOT / "tools")
    if tools not in sys.path:
        sys.path.insert(0, tools)
    return importlib.import_module("build_installer")


def _paragraphs(text: str) -> list[dict[str, str]]:
    """The paragraphs of a Debian copyright file, each field with its text (continuation lines
    joined)."""
    out = []
    for block in text.strip("\n").split("\n\n"):
        fields: dict[str, str] = {}
        last = ""
        for line in block.splitlines():
            if line.startswith(" "):
                fields[last] += "\n" + line
            else:
                last, _sep, value = line.partition(":")
                fields[last] = value.strip()
        out.append(fields)
    return out


# ---- the OFL in the .deb copyright file -------------------------------------------------------
@pytest.mark.skipif(sys.platform == "win32", reason="the .deb is built on Linux")
def test_the_deb_copyright_file_credits_the_fonts_under_the_ofl(tmp_path: Path) -> None:
    bi = _build_installer()
    app = bi.fake_frozen(tmp_path / "app", False)
    root = bi.stage_deb(app, tmp_path / "deb", "6.47.0")
    text = (root / "usr/share/doc/harness-design-studio/copyright").read_text(encoding="utf-8")
    paragraphs = _paragraphs(text)
    fonts = {p["Files"]: p for p in paragraphs if "Files" in p and "/hds/fonts/" in p["Files"]}
    inter = fonts["opt/harness-design-studio/_internal/hds/fonts/Inter-*.ttf"]
    mono = fonts["opt/harness-design-studio/_internal/hds/fonts/JetBrainsMono-*.ttf"]
    assert inter["Copyright"].startswith("2016 The Inter Project Authors")
    assert mono["Copyright"].startswith("2020 The JetBrains Mono Project Authors")
    for p in (inter, mono):
        assert p["License"] == "OFL-1.1"
        assert "PDF documents in /usr/share/doc/harness-design-studio" in p["Comment"]
    # the fonts come after the paragraph of the bundled parts: the last match counts
    order = [p.get("Files", "") for p in paragraphs]
    assert order.index(inter["Files"]) > order.index(next(f for f in order if "/_internal/*" in f))
    # OFL-1.1 is not in /usr/share/common-licenses: its full text is a paragraph of its own
    standalone = [p for p in paragraphs if "Files" not in p and "License" in p]
    (licence,) = [p for p in standalone if p["License"].startswith("OFL-1.1")]
    body = licence["License"]
    assert body.startswith("OFL-1.1\n SIL OPEN FONT LICENSE Version 1.1")
    assert "\n .\n" in body  # empty lines as " ."
    assert body.endswith(" OTHER DEALINGS IN THE FONT SOFTWARE.")
    assert all(not line.strip() == "" for line in body.splitlines())


# ---- credits and disclaimer next to the licence -----------------------------------------------
@pytest.mark.parametrize("windows", [False, True])
def test_install_txt_points_to_credits_and_disclaimer(windows: bool) -> None:
    text = _build_installer().install_text("6.47.0", windows, docs=True)
    assert "CREDITS.md" in text and "DISCLAIMER.md" in text
    assert "no warranty" in text
    assert text.index("Licence:") < text.index("CREDITS.md")
    assert all(len(line) <= 90 for line in text.splitlines())


def test_the_windows_setup_page_points_to_credits_and_disclaimer() -> None:
    text = _build_installer().setup_info_text("6.47.0", docs=True)
    assert "LICENSE, CREDITS.md and\nDISCLAIMER.md are in the program folder" in text
    assert "no warranty" in text


# ---- comments and records -----------------------------------------------------------------------
def test_the_offline_audit_names_every_use_of_git() -> None:
    allow = json.loads((ROOT / "tools" / "offline_audit_allow.json").read_text(encoding="utf-8"))
    (git,) = [e for e in allow["allow"] if e.get("name") == "git"]
    for use in ("diff --rev", "diff --project --rev", "drc --release --since", "blocks diff",
                "Change register", "block diagram PDF", "connection overview PDF"):  # fmt: skip
        assert use in git["reason"], use
    # each Git subcommand of hds.git_show is named
    calls = set(re.findall(r'_run\(\s*exe,\s*[^,]+,\s*"([a-z-]+)"', _text("src/hds/git_show.py")))
    assert calls >= {"show", "ls-tree", "cat-file", "rev-parse", "status", "for-each-ref"}
    for call in calls:
        assert f"`git {call}" in git["reason"], call


def _text(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def test_the_comments_say_what_holds() -> None:
    assert "second hds module that starts a" not in _text("src/hds/git_show.py")
    assert "`hds.dot_limit`" in _text("src/hds/git_show.py")
    release = _text(".github/workflows/release.yml")
    assert "outside the history of master" not in release
    assert "docs/videos/ of master" in release
    # click 8.2 and later needs no colorama (tests/test_credits.py): the freeze pins none
    names = [line.split("==")[0] for line in _text("packaging/constraints.txt").splitlines()]
    assert "colorama" not in names
    assert "colorama" not in _text("tools/collect_licences.py")
