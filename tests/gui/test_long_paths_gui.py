# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Projects in deep folders and on mapped drives (R217, PATHS-06 and PATHS-07 of the real-paths
audit R216).

PATHS-06: Windows resolves a mapped drive (`P:`) to its share (`\\\\server\\share`); the recent
list and the status line named the share, which the person did not recognise as their `P:`.
PATHS-07: the status lines after an open named the whole folder; in a folder of 300 characters a
screen reader read the path and the person lost the hint at the end of the line.
"""

from __future__ import annotations

import shutil
from pathlib import Path, PureWindowsPath

import pytest

from hds.gui import strings as S
from hds.gui.main_window import MainWindow
from hds.gui.recent import RecentFiles, kept_path, on_drive, short_folder

ROOT = Path(__file__).resolve().parents[2]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"
DEEP = ("OneDrive - Firma GmbH", "Projekte Raumfahrt", "Prüfstand Kabelbäume " * 6, "Flatsat")


@pytest.fixture
def deep(tmp_path: Path) -> Path:
    folder = tmp_path.joinpath(*(p.strip() for p in DEEP))
    shutil.copytree(FLATSAT, folder)
    return folder


def test_a_mapped_drive_keeps_its_letter() -> None:
    w = PureWindowsPath
    share = w("\\\\localhost\\r216\\")
    opened = w("P:\\P Prüfstand\\W101.yml")
    assert on_drive(opened, w("\\\\localhost\\r216\\P Prüfstand\\W101.yml"), share) == opened
    # a drive mapped below the root of the share
    below = w("\\\\srv\\projekte\\raumfahrt")
    got = on_drive(w("P:\\x\\W1.yml"), w("\\\\SRV\\Projekte\\Raumfahrt\\x\\W1.yml"), below)
    assert got == w("P:\\x\\W1.yml")
    # a link on the drive that leads to another share, and a local drive: as resolved
    other = w("\\\\other\\s\\x\\W1.yml")
    assert on_drive(w("P:\\x\\W1.yml"), other, share) == other
    assert on_drive(w("C:\\x\\W1.yml"), w("C:\\x\\W1.yml"), w("C:\\")) == w("C:\\x\\W1.yml")


def test_kept_path_is_resolve_off_a_mapped_drive(tmp_path: Path) -> None:
    (tmp_path / "W1.yml").write_text("connectors: {}\n", encoding="utf-8")
    assert kept_path(tmp_path / "a" / ".." / "W1.yml") == (tmp_path / "W1.yml").resolve()


def test_short_folder_names_the_last_two_folders() -> None:
    assert short_folder(PureWindowsPath("P:\\R216\\P Prüfstand")) == "R216\\P Prüfstand"
    assert short_folder(PureWindowsPath("P:\\Projekt")) == "Projekt"
    assert short_folder(PureWindowsPath("\\\\srv\\share\\a\\b\\c")) == "b\\c"


def test_the_recent_list_keeps_the_path_as_opened(
    window: MainWindow, deep: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from hds.gui import recent

    seen: list[object] = []
    monkeypatch.setattr(recent, "kept_path", lambda p: seen.append(p) or Path(p))
    RecentFiles().add(deep / "W101.yml")
    assert seen == [deep / "W101.yml"]
    assert RecentFiles().files()[0] == deep / "W101.yml"


def test_the_status_lines_name_a_deep_folder_by_its_last_two_folders(
    window: MainWindow, deep: Path
) -> None:
    """Fails before the fix: both lines read the whole folder (here about 230 characters)."""
    assert len(str(deep)) > 200
    assert window.open_file(deep / "W101.yml")
    line = window.statusBar().currentMessage()
    assert f"Config: {S.CONFIG_NEXT_TO} (kind" in line, line
    assert str(deep) not in line and len(line) < 200, line
    assert window.open_project(deep)
    line = window.statusBar().currentMessage()
    assert S.SYS_OPENED.format(folder=short_folder(deep)) in line, line
    assert str(deep) not in line
