# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Saving in a deep folder (R217, PATHS-05 of the real-paths audit R216).

With Windows long paths off (the default), a full path takes at most 259 characters. The
temporary file of a safe write was `.<name>.<hex>.tmp`, 14 characters longer than the file: in a
folder of about 225 characters the Workbench opened a harness but could not save it, and said
"The folder of W101.yml does not exist", which was false. The temporary name is now the same
14 characters whatever the file, and a path that Windows refuses for its length is named as such.
"""

from __future__ import annotations

import errno
import os
import sys
from pathlib import Path

import pytest

from hds import files
from hds.files import MAX_PATH, atomic_write, disk_message, output_message, temporary_name


def test_the_temporary_name_does_not_grow_with_the_file_name(tmp_path: Path) -> None:
    """Fails before the fix: the temporary file held the file name (`.W101 ... .yml.<hex>.tmp`)."""
    seen: list[Path] = []
    real = files._temporary

    def spy(path: Path, data: bytes) -> Path:
        tmp = real(path, data)
        seen.append(tmp)
        return tmp

    long = tmp_path / ("W101 Stecker " + "Ä" * 60 + ".yml")
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(files, "_temporary", spy)
        assert atomic_write(long, "connectors: {}\n")
    assert long.read_text(encoding="utf-8") == "connectors: {}\n"
    [tmp] = seen
    assert len(tmp.name) == len(temporary_name()) == 14
    assert tmp.parent == long.parent and not tmp.exists()
    assert long.name not in tmp.name


def test_a_path_too_long_for_windows_says_so(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Fails before the fix: "The folder of W101.yml does not exist. Choose another folder."
    while the folder was there."""
    monkeypatch.setattr(files, "WINDOWS", True)
    deep = tmp_path / ("d" * (MAX_PATH - len(str(tmp_path)) - 10))
    deep.mkdir()
    harness = deep / "W101.yml"
    tmp = harness.with_name(temporary_name())
    assert len(str(tmp)) > MAX_PATH >= len(str(harness)) - 4
    exc = FileNotFoundError(errno.ENOENT, "No such file or directory", str(tmp))
    words = disk_message(exc, harness)
    assert words.startswith("Windows refused the path of W101.yml: it has ")
    assert f"at most {MAX_PATH} while long paths are off" in words
    assert "turn on long paths in Windows" in words and "does not exist" not in words
    # an export names the output, not the temporary file
    words = output_message(exc, deep)
    assert words.startswith("Windows refused the path of ") and ".tmp" not in words


def test_a_short_path_on_windows_is_not_called_too_long(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(files, "WINDOWS", True)
    exc = FileNotFoundError(errno.ENOENT, "No such file or directory", str(tmp_path / "x.tmp"))
    assert disk_message(exc, tmp_path / "missing" / "W101.yml") == (
        "The folder of W101.yml does not exist. Choose another folder."
    )


def test_a_missing_file_in_a_folder_that_exists_is_not_a_missing_folder(tmp_path: Path) -> None:
    missing = FileNotFoundError(errno.ENOENT, "No such file or directory", "x")
    words = disk_message(missing, tmp_path / "W101.yml")
    assert words == "The computer cannot write W101.yml: No such file or directory."
    assert disk_message(missing, tmp_path / "gone" / "W101.yml").startswith(
        "The folder of W101.yml does not exist."
    )


def test_off_windows_a_long_path_is_not_blamed(tmp_path: Path) -> None:
    if sys.platform == "win32":
        pytest.skip("off Windows only")
    exc = FileNotFoundError(errno.ENOENT, "No such file or directory", "a" * 400)
    assert not files.path_too_long(exc, tmp_path / "W101.yml")


def test_output_message_names_the_file_of_a_temporary_file(tmp_path: Path) -> None:
    exc = PermissionError(errno.EACCES, "Permission denied", str(tmp_path / ".~0123abcd.tmp"))
    exc.target = tmp_path / "W101.ods"  # type: ignore[attr-defined]
    assert output_message(exc, tmp_path).startswith("You have no permission to write W101.ods.")
    moved = PermissionError(
        errno.EACCES, "Permission denied", str(tmp_path / ".~0123abcd.tmp"), None,
        str(tmp_path / "W101.svg"),
    )  # fmt: skip
    assert output_message(moved, tmp_path).startswith("You have no permission to write W101.svg.")


@pytest.mark.skipif(sys.platform != "win32", reason="the 259-character limit is Windows only")
def test_a_harness_saves_in_a_folder_of_230_characters(tmp_path: Path) -> None:
    """On Windows: the file fits in 259 characters, and so does the temporary file now (with
    long paths off the old name passed the limit; with long paths on both worked)."""
    room = 236 - len(str(tmp_path)) - 1
    if room < 10:
        pytest.skip("the temporary folder is too deep for this check")
    deep = tmp_path / ("Kabelbäume " * 30)[:room].rstrip()
    os.makedirs(deep)
    harness = deep / "W101 Stecker.yml"
    assert len(str(harness)) <= MAX_PATH
    assert atomic_write(harness, "connectors: {}\n", backup=False)
    assert harness.read_text(encoding="utf-8") == "connectors: {}\n"
