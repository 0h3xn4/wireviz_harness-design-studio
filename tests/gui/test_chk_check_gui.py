# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""R161 check pass, batch G5, CHK-A01: the open Check window kept the old rule report after a
change in Types of the project… (a false "0 warnings" after a re-tick of *Takes a box connector
alone*), after a team standard and after the Config window wrote a file that the rules read.
It is now greyed and checked again, as after an edit."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from hds.gui.check_dialog import CheckDialog
from hds.gui.main_window import MainWindow

FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def fs(tmp_path: Path) -> Path:
    folder = tmp_path / "fs"
    shutil.copytree(FLATSAT, folder)
    return folder


def _checked(window: MainWindow, fs: Path) -> CheckDialog:
    assert window.open_file(fs / "W101.yml")
    check = window.show_check()
    assert isinstance(check, CheckDialog) and check.isVisible()
    assert check.checked and not check.stale
    return check


def test_a_change_of_the_types_checks_the_open_window_again(
    window: MainWindow, fs: Path, qtbot: object
) -> None:
    check = _checked(window, fs)
    greyed: list[bool] = []
    stale = check._stale

    def spy() -> None:
        stale()
        greyed.append(check.stale)

    check._stale = spy  # type: ignore[method-assign]
    check.recheck.seconds = 0.0  # a slow runner: the first check may pass the slow limit
    window.types_written()  # what Types of the project… and a team standard call
    assert greyed == [True]  # old until checked again, as after an edit
    qtbot.waitUntil(lambda: not check.stale, timeout=10000)  # type: ignore[attr-defined]


def test_a_config_file_written_checks_the_open_window_again(
    window: MainWindow, fs: Path, qtbot: object
) -> None:
    check = _checked(window, fs)
    seen: list[bool] = []
    check.config_changed = lambda: seen.append(True)  # type: ignore[method-assign]
    window._config_written(fs / "elsewhere")  # another config folder: not the rules' one
    assert seen == []
    window._config_written(window.config_dir)
    assert seen == [True]
