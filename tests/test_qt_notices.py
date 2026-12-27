# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The notices of the third-party code inside the Qt libraries of the packages
(packaging/licences/qt/, tools/qt_notices.py) and the check of tools/freeze.py that they belong to
the Qt version of the build. The notices are written from the Qt sources with network; these
tests read the committed texts and download nothing."""

from __future__ import annotations

import importlib
import re
import sys
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
QT_DIR = ROOT / "packaging" / "licences" / "qt"


def _tool(name: str) -> ModuleType:
    if str(TOOLS) not in sys.path:
        sys.path.insert(0, str(TOOLS))
    return importlib.import_module(name)


N = _tool("qt_notices")
F = _tool("freeze")


def _pinned_qt() -> str:
    text = (ROOT / "packaging" / "constraints.txt").read_text(encoding="utf-8")
    m = re.search(r"^pyside6-essentials==(\S+)", text, re.M)
    assert m
    return m.group(1)


def _entry(id_: str, folder: str = "src/3rdparty/x") -> dict[str, object]:
    return {"Id": id_, "Name": id_.title(), "module": "qtbase", "folder": folder,
            "License": "MIT License", "LicenseId": "MIT", "Copyright": ["(C) Someone"],
            "QtUsage": "Used in Qt GUI.", "texts": [("LICENSE", "the licence text")]}  # fmt: skip


def test_the_notice_keeps_what_the_platform_holds_and_names_what_it_leaves_out() -> None:
    found = [_entry("zlib"), _entry("sqlite"), _entry("wintab"), _entry("forkfd"),
             _entry("xdg", "src/3rdparty/wayland/protocols/xdg-shell")]  # fmt: skip
    other = [("linux", "ICU", "73.2", "Unicode-DFS-2016", "repo", "file", "ICU TEXT")]
    win = N.notice("6.12.1", "windows", found, other)
    lin = N.notice("6.12.1", "linux", found, other)
    assert win.startswith("Qt 6.12.1: the third-party code inside the Qt libraries")
    for text in (win, lin):
        assert "Zlib (Id zlib)" in text and "(C) Someone" in text and "the licence text" in text
        assert "Sqlite (Id sqlite)" not in text and "sqlite (Qt SQL (not in the packages))" in text
        assert "LGPL-3.0-only" in text and "not checked by a lawyer" in text
    assert "Id wintab" in win and "Id wintab" not in lin
    assert "Id forkfd" in lin and "Id xdg" in lin and "Id forkfd" not in win
    assert "ICU TEXT" in lin and "ICU TEXT" not in win


@pytest.mark.parametrize("platform", ["linux", "windows"])
def test_the_committed_notices_are_for_the_pinned_qt(platform: str) -> None:
    text = (QT_DIR / f"qt-third-party-{platform}.txt").read_text(encoding="utf-8")
    assert text.startswith(f"Qt {_pinned_qt()}: ")
    for id_ in N.NOT_SHIPPED:
        assert f"(Id {id_})" not in text, id_
    for id_ in ("zlib", "harfbuzz-ng", "pcre2", "libjpeg", "libpng", "unicode-cldr", "libtiff",
                "libwebp", "doubleconversion"):  # fmt: skip
        assert f"(Id {id_})" in text, id_
    if platform == "linux":
        assert "(Id wayland-xdg-shell-protocol)" in text and "(Id wintab)" not in text
        assert re.search(r"^ICU \(International Components for Unicode\) 73\.2$", text, re.M)
    else:
        assert "(Id wintab)" in text and "(Id forkfd)" not in text
        assert "LLVM, in the Mesa llvmpipe software OpenGL (opengl32sw.dll) 3.6.2\n" in text
        assert "University of Illinois/NCSA" in text
        assert "Mesa, the llvmpipe software OpenGL (opengl32sw.dll) 11.2.2\n" in text
        assert "Copyright (C) 1999-2007  Brian Paul" in text


def _app(tmp: Path, files: dict[str, bytes]) -> Path:
    for name, data in files.items():
        (tmp / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp / name).write_bytes(data)
    return tmp


def test_freeze_takes_the_notice_of_the_qt_of_the_build(tmp_path: Path) -> None:
    qt = _pinned_qt()
    app = _app(tmp_path / "l", {"_internal/PySide6/Qt/lib/libicuuc.so.73": b""})
    assert F.qt_notice(app, False, qt).startswith(f"Qt {qt}:")
    with pytest.raises(SystemExit, match=r"not for Qt 9\.9\.9: type python tools/qt_notices"):
        F.qt_notice(app, False, "9.9.9")
    other_icu = _app(tmp_path / "l2", {"_internal/PySide6/Qt/lib/libicuuc.so.74": b""})
    with pytest.raises(SystemExit, match="its ICU is not the one"):
        F.qt_notice(other_icu, False, qt)
    win = _app(
        tmp_path / "w", {"_internal/PySide6/opengl32sw.dll": b"Mesa 11.2.2 x based on LLVM 3.6.2 x"}
    )
    assert "(opengl32sw.dll) 3.6.2" in F.qt_notice(win, True, qt)
    newer = _app(
        tmp_path / "w2", {"_internal/PySide6/opengl32sw.dll": b"Mesa 11.2.2 based on LLVM 4.0.1"}
    )
    with pytest.raises(SystemExit, match="its LLVM is not the one"):
        F.qt_notice(newer, True, qt)
    mesa = _app(
        tmp_path / "w3", {"_internal/PySide6/opengl32sw.dll": b"Mesa 20.0.0 based on LLVM 3.6.2"}
    )
    with pytest.raises(SystemExit, match="its Mesa is not the one"):
        F.qt_notice(mesa, True, qt)


def test_the_packages_and_the_credits_point_to_the_qt_notices() -> None:
    freeze = (TOOLS / "freeze.py").read_text(encoding="utf-8")
    assert '(lic / "qt-third-party.txt").write_text(qt_notice(' in freeze
    credits = (ROOT / "CREDITS.md").read_text(encoding="utf-8")
    assert "LICENSES/qt-third-party.txt" in credits
