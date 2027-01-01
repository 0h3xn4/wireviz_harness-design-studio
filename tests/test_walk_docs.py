# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The steps of Getting started that a first-time user followed word by word and that led them
wrong (R189 walk): Use folder after Write profile (WALK-05), the example without the source
(WALK-06) and Part B in a folder of its own (WALK-07)."""

from __future__ import annotations

import re
from pathlib import Path

GUIDE = Path(__file__).resolve().parents[1] / "docs" / "GETTING_STARTED.md"


def _section(title: str) -> str:
    text = GUIDE.read_text(encoding="utf-8")
    start = text.index(title)
    end = re.search(r"^## ", text[start + len(title) :], re.M)
    return text[start : start + len(title) + (end.start() if end else len(text))]


def test_write_profile_is_followed_by_use_folder() -> None:
    step = _section("### Give the config folder")
    three = next(line for line in step.splitlines() if line.startswith("3. "))
    assert "Write profile" in three
    # REC-03: with no config folder in use, the folder written is used at once; Use folder is
    # for a folder filled in before
    assert three.index("they use the folder just written at once") > three.index("Write profile")
    assert three.index("click **Use folder**") > three.index("Write profile")


def test_the_example_is_found_without_the_source() -> None:
    text = GUIDE.read_text(encoding="utf-8")
    assert "of the source" not in text
    para = next(p for p in text.split("\n\n") if "copy the flatsat example into a folder" in p)
    for where in (
        "/opt/harness-design-studio/_internal/hds/examples/flatsat",
        "~/.local/opt/harness-design-studio/_internal/hds/examples/flatsat",
        "site-packages",
    ):
        assert where in para


def test_part_b_works_in_a_folder_of_its_own() -> None:
    part_b = _section("## Part B: the command line")
    first = part_b.split("Write `demo.yml` with a text editor")[0]
    assert "new folder" in first and "demo-cli" in first
