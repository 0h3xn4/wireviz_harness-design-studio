# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""LIC-09 and LIC-11 (R237): About showed no copyright line, and the copyright file of the .deb
named no holder ("the WireViz and Harness Design Studio contributors"). Burki chose the line on
2026-12-28: "2020-2026 Daniel Rojas and the WireViz contributors; 2026 0h3xn4"."""

from __future__ import annotations

import importlib
import sys
from pathlib import Path

import pytest

from hds.gui import strings as S

ROOT = Path(__file__).resolve().parents[1]
LINE = "2020-2026 Daniel Rojas and the WireViz contributors; 2026 0h3xn4"


def _build_installer():  # type: ignore[no-untyped-def]  # noqa: ANN202
    tools = str(ROOT / "tools")
    if tools not in sys.path:
        sys.path.insert(0, tools)
    return importlib.import_module("build_installer")


def test_lic09_about_has_the_copyright_line() -> None:
    assert f"\nCopyright {LINE}\n" in S.ABOUT
    licence = S.ABOUT.index("Licence: GNU General Public License")
    assert licence < S.ABOUT.index(LINE) < S.ABOUT.index("Built on the work of others")


def test_lic11_the_deb_and_about_name_the_same_holders() -> None:
    assert _build_installer().COPYRIGHT == LINE


@pytest.mark.skipif(sys.platform == "win32", reason="the .deb is built on Linux")
def test_lic11_the_deb_copyright_file_names_the_holders(tmp_path: Path) -> None:
    bi = _build_installer()
    app = bi.fake_frozen(tmp_path / "app", False)
    root = bi.stage_deb(app, tmp_path / "deb", "1.2.3")
    text = (root / "usr" / "share" / "doc" / "harness-design-studio" / "copyright").read_text(
        encoding="utf-8"
    )
    head = text.split("\n\n")[1]  # the paragraph of the program (Files: *)
    assert head.startswith("Files: *\n")
    assert f"\nCopyright: {LINE}\n" in head
    assert "License: GPL-3.0-only" in head
