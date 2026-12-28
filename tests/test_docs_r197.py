# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The docs pass of the R194 fixes (roadmap R197, R-DOC-92 to R-DOC-97): the pages quote the
progress lines of the project report and of Changes in the project since… (PERF-01, PERF-02) and
the counting head of the System tab (PERF-04) in the words of the Workbench, say that `parts used`
has no quantity column (decision R182), describe the YAML word note as it is after VIS8-10 and
WALK-09, and name the Check window of the System tab with its read-only report (A11Y-100)."""

from __future__ import annotations

import re
from pathlib import Path

from hds.gui import strings as S

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
GETTING_STARTED = DOCS / "GETTING_STARTED.md"
IMAGE = re.compile(r"!\[([^\]]*)\]\(\s*<?([^)\s>]+)")


def _text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _section(text: str, heading: str) -> str:
    """The text of the `###` or `####` section `heading`, up to the next heading of a part,
    a section or a subsection."""
    start = re.search(rf"^#{{3,4}} {re.escape(heading)}\n", text, re.MULTILINE)
    assert start, heading
    rest = text[start.end() :]
    end = re.search(r"^#{2,4} ", rest, re.MULTILINE)
    return rest[: end.start()] if end else rest


def test_the_project_report_section_quotes_its_progress_lines() -> None:
    """R-DOC-92 (PERF-01): Write the project report quotes the progress lines and the busy
    button as the window writes them."""
    report = _section(_text(GETTING_STARTED), "Write the project report")
    assert f"*{S.REPORT_STEPS['status'].format(k=12, n=150)}*" in report
    assert f"*{S.REPORT_STEPS['to fill in'].format(k=40, n=150)}*" in report
    assert f"*{S.REPORT_STEPS['write']}*" in report
    assert f"*{S.REPORT_BUSY}*" in report
    assert "*" + S.REPORT_RUNNING.format(folder="…").rstrip("…").rstrip() in report
    assert "A screen reader says the first line once, not each harness." in report


def test_the_project_changes_section_quotes_its_progress_lines() -> None:
    """R-DOC-93 (PERF-02, VIS8-11): See what changed since a baseline names the background
    list with the progress lines of the window, and that the list greys when the fields change."""
    changes = _section(_text(GETTING_STARTED), "See what changed since a baseline")
    assert f"*{S.PDIFF_STEPS['now'].format(k=12, n=150)}*" in changes
    assert f"*{S.PDIFF_STEPS['then'].format(rev='REV-A')}*" in changes
    assert f"*{S.PDIFF_STEPS['compare']}*" in changes
    assert "stay greyed until the list is there" in changes
    assert "the list greys until you list again" in changes


def test_the_pages_name_the_counting_head_of_the_system_tab() -> None:
    """R-DOC-94 (PERF-04, VIS8-01): Getting started, the Quick start and the block diagram
    format quote the head while it counts the values to fill in, and the block diagram format
    says which part of the head gives way first."""
    counting = S.BLK_TO_FILL_COUNTING
    report = _section(_text(GETTING_STARTED), "Write the project report")
    assert f"`{counting.format(k=40, n=150)}`" in report
    assert f"*{counting.format(k=5, n=14)}*" in _text(DOCS / "QUICK_START.md")
    blocks = _text(DOCS / "BLOCKS_FORMAT.md")
    assert f"`{counting.format(k=40, n=150)}`" in blocks
    assert "the highlight gives way first, then the open harness" in blocks  # HF10-05
    assert "then the values to fill in; the tooltip has the whole line" in blocks


def test_the_pages_say_that_parts_used_has_no_quantity_column() -> None:
    """R-DOC-95 (decision R182, checks R184): the command line reference, Find where a part is
    used (Part A) and List the items that use a part (Part B) say that a row is one item and send
    a count of pieces to the parts list."""
    cli = _text(DOCS / "CLI.md")
    where = cli[cli.index("### Where a part is used") :]
    where = where[: where.index("\n## ")]
    assert "There is no quantity column" in where and "column *Qty*" in where
    text = _text(GETTING_STARTED)
    assert "the sheet *Parts* of the project report has the quantities" in _section(
        text, "Find where a part is used"
    )
    part_b = _section(text, "List the items that use a part")
    assert "There is no quantity column" in part_b and "column *Qty*" in part_b


def test_the_yaml_word_note_is_described_as_it_is() -> None:
    """R-DOC-96 (VIS8-10, WALK-09): the editable note lists each word with its line and what
    YAML reads; how to write it is in Check and in the read-only note; the retaken picture says
    what Quote them writes."""
    section = _section(_text(GETTING_STARTED), "Words that YAML reads as something else")
    assert "what YAML reads and how to write it" not in section
    assert "**Check** and the note of a read-only file also say how to write each word" in section
    alts = {Path(t).name: a for a, t in IMAGE.findall(section)}
    assert "a number without its leading zeros" in alts["yaml-words.png"]
    assert S.QUOTE_THEM.replace("&", "") in alts["yaml-words.png"]


def test_the_screen_reader_part_names_the_check_window_of_the_system_tab() -> None:
    """R-DOC-97 (A11Y-100): Work by keyboard and with a screen reader says that the Check window
    of the System tab says its first line when it opens and holds the report in a read-only field
    read line by line, as the block diagram format says."""
    keys = _section(_text(GETTING_STARTED), "Work by keyboard and with a screen reader")
    assert "The **Check** window of the System tab says its first line" in keys
    assert "read-only field below it, read line by line with the arrow keys" in keys
    assert "the whole report in a read-only field below it" in _text(DOCS / "BLOCKS_FORMAT.md")
