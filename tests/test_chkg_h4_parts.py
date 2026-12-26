# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""R185 batch H4 (CHKG-11, CHKG-12 of the R184 check pass) on `parts used` (R182): the pattern
to try matches each number it names and never doubles a `*`; a pattern is worded as a pattern;
the line that finds nothing says that only part numbers are searched. EXAMPLE data."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from hds import cli
from hds.part_uses import part_summary, part_try

FLATSAT = Path(__file__).resolve().parents[1] / "src" / "hds" / "examples" / "flatsat"
ONLY = "Only part numbers are searched; Go to also finds descriptions."


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    folder = tmp_path / "fs"
    shutil.copytree(FLATSAT, folder)
    return folder


def test_the_pattern_to_try_matches_the_numbers_it_names() -> None:
    near = ["EX-M-RG316", "EX-RG316", "FS-RG316"]
    assert part_try("RG316", near) == "*RG316*"
    assert part_try("RG316*", near) == "*RG316*"  # never RG316**
    assert part_try("*RG316*", near) == ""  # that is the pattern already
    assert part_try("EX-", ["EX-RG316", "EX-DS09"]) == "EX-*"  # each starts with it
    assert part_try("EX-RG3", ["EX-RG316"]) == "EX-RG316"  # the one number


def test_a_pattern_is_worded_as_a_pattern_and_the_line_says_what_is_searched() -> None:
    line = part_summary("RG316*", [], ["EX-RG316", "FS-RG316"])
    assert line.startswith("RG316*: no part number matches this pattern; 2 numbers contain it")
    assert "try '*RG316*'" in line and "RG316**" not in line and line.endswith(ONLY)
    none = part_summary("Heat*", [])
    assert none.startswith("Heat*: no part number of the harnesses of the folder matches")
    assert none.endswith(ONLY)
    assert part_summary("EX-NONE", []).startswith("EX-NONE: no item of the harnesses")


def test_parts_used_follows_its_own_hint(flatsat: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Human factors: following the hint must find the numbers it named."""
    assert cli.main(["parts", "used", "RG316", "--project", str(flatsat)]) == 1
    err = capsys.readouterr().err
    hint = err.split("try '", 1)[1].split("'", 1)[0]
    assert cli.main(["parts", "used", hint, "--project", str(flatsat)]) == 0
    assert "W207" in capsys.readouterr().err
