# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""R107 (R-BLD-41): no test writes, and the repository holds no file whose name is a device
name of Windows (CON, PRN, AUX, NUL, COM1 to COM9, LPT1 to LPT9, also with an extension:
`con.csv`). On Windows 10 and Server 2022 such a name is the device, not a file: a test that
wrote `tmp_path / "con.csv"` wrote to the console of its pytest worker and read the table back
from it, two workers crashed and a third test found no file `con.csv` (CI run 50453457535,
`test (windows-2022)`, 2026-12-19). Windows 11 and Server 2025 take the name with an extension
as a file, so the same test passed there."""

from __future__ import annotations

import ast
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# The device names of Windows (Microsoft, "Naming Files, Paths, and Namespaces"); the superscript
# digits count as digits there.
DEVICE = re.compile(r"con|prn|aux|nul|com[1-9¹²³]|lpt[1-9¹²³]", re.IGNORECASE)


# The tests that give device names on purpose, to see them refused before anything is written
ON_PURPOSE = {
    "tests/test_windows_names.py",  # the examples of the check below
    "tests/test_device_names.py",
    "tests/gui/test_device_names_gui.py",
}


def is_device_name(name: str) -> bool:
    """True when the file name `name` (one part of a path) is a Windows device name: the part
    before the first dot, without trailing spaces, is one of them."""
    return DEVICE.fullmatch(name.split(".")[0].rstrip(" ")) is not None


def _path_parts(text: str) -> list[str]:
    return [p for p in re.split(r"[\\/]", text) if p]


def device_names_in(source: str) -> list[tuple[int, str]]:
    """(line, text) of each file name in Python `source` that is a Windows device name: a string
    on the right of `/` (`tmp_path / "con.csv"`), and any string with a file extension
    (`"nul.txt"`). A bare word ("AUX", a signal or a connector) is not a file name."""
    found: list[tuple[int, str]] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
            right = node.right
            if isinstance(right, ast.Constant) and isinstance(right.value, str):
                if any(is_device_name(p) for p in _path_parts(right.value)):
                    found.append((right.lineno, right.value))
                continue
        if (
            isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and "\n" not in node.value
        ):
            if any("." in p and is_device_name(p) for p in _path_parts(node.value)):
                found.append((node.lineno, node.value))
    return sorted(set(found))


def test_the_check_finds_the_name_that_crashed_the_workers() -> None:
    assert device_names_in('path = tmp_path / "con.csv"\n') == [(1, "con.csv")]
    assert device_names_in('p = d / "out" / "NUL"\nq = "x/lpt1.txt"\n') == [
        (1, "NUL"),
        (2, "x/lpt1.txt"),
    ]
    assert device_names_in('p = tmp_path / "team-pins.csv"\nsignal = "AUX"\nc = "EX_AUX"\n') == []
    assert device_names_in('p = tmp_path / "console.csv" / "com10.txt" / "aux_box.yml"\n') == []
    assert is_device_name("COM¹.log") and is_device_name("con .txt") and not is_device_name("com0")


def test_no_test_or_tool_writes_a_file_with_a_windows_device_name() -> None:
    found = []
    for folder in ("tests", "tools", "src/hds", "packaging"):
        for path in sorted((ROOT / folder).rglob("*.py")):
            if path.relative_to(ROOT).as_posix() in ON_PURPOSE:
                continue
            text = path.read_text(encoding="utf-8")
            found += [f"{path.relative_to(ROOT)}:{n}: {s}" for n, s in device_names_in(text)]
    assert not found, "Windows device names (a file of that name is the device):\n" + "\n".join(
        found
    )


def test_no_file_of_the_repository_has_a_windows_device_name() -> None:
    files = subprocess.run(
        ["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True
    ).stdout.decode("utf-8")
    bad = [f for f in files.split("\0") if f and any(is_device_name(p) for p in f.split("/"))]
    assert not bad, bad
