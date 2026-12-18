# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The how-to pages keep up with the Workbench (roadmap R79): every picture of docs/images is
shown on a page, the start card picture names the buttons the card has, Getting started walks
through the actions of the System tab and lists each sheet of the project report, and the security
page describes the user manual as it is built."""

from __future__ import annotations

import re
from pathlib import Path

from hds.gui import strings as S
from hds.project_report import SHEETS

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
GETTING_STARTED = DOCS / "GETTING_STARTED.md"
IMAGE = re.compile(r"!\[([^\]]*)\]\(\s*<?([^)\s>]+)")

#: The pages of this tool (not the upstream WireViz pages, not the generated help copies).
PAGES = [
    ROOT / "README.md",
    ROOT / "CONTRIBUTING.md",
    ROOT / ".github" / "SECURITY.md",
    *(
        DOCS / name
        for name in (
            "QUICK_START.md",
            "GETTING_STARTED.md",
            "BLOCKS_FORMAT.md",
            "META_FORMAT.md",
            "CLI.md",
            "EXAMPLES.md",
            "INDEX.md",
        )
    ),
]


def _text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _section(text: str, heading: str) -> str:
    """The text under the heading `heading` up to the next heading of the same or a higher level."""
    match = re.search(rf"^(#+) {re.escape(heading)}\n", text, re.M)
    assert match, heading
    level = len(match.group(1))
    rest = text[match.end() :]
    end = re.search(rf"^#{{1,{level}}} ", rest, re.M)
    return rest[: end.start()] if end else rest


def test_every_picture_of_docs_images_is_shown_on_a_page() -> None:
    shown = {
        Path(target).name
        for page in PAGES
        for _alt, target in IMAGE.findall(_text(page))
        if "images/" in target
    }
    pictures = {p.name for p in (DOCS / "images").iterdir() if p.suffix in {".png", ".svg"}}
    assert pictures - shown == set(), "pictures that no page shows"


def test_each_picture_has_a_text_that_says_what_it_shows() -> None:
    for page in PAGES:
        for alt, target in IMAGE.findall(_text(page)):
            if "images/" in target and not target.endswith(".svg"):
                assert len(alt.split()) >= 8, (page.name, target, alt)


def test_the_start_card_picture_names_the_buttons_of_the_card() -> None:
    alts = [a for a, t in IMAGE.findall(_text(GETTING_STARTED)) if t.endswith("home-screen.png")]
    assert len(alts) == 1
    assert f"{S.START_HELP} (F1)" in alts[0]
    assert "config folder, connector library and block diagram" in alts[0]  # the setup line
    for page in PAGES:
        assert "Getting started (F1)" not in _text(page), page.name  # the button before 6.30


def test_getting_started_walks_through_the_actions_of_the_system_tab() -> None:
    part_c = _section(_text(GETTING_STARTED), "Part C: the block diagram, for systems engineers")
    actions = S.BLK_ACTIONS
    names = [
        S.BLK_HL,
        actions["fold"][0],
        actions["unfold"][0],
        actions["redundant_pair"][0],
        actions["new_harnesses"][0],
        actions["import_list"][0],
        actions["export_list"][0],
        actions["export_changes"][0],
        actions["copies"][0],
        actions["insert_subsystem"][0],
        actions["implement"][0],
        S.BLK_TIE,
        S.MULTI_REQ_ADD,
        S.MULTI_REQ_REMOVE,
        S.MULTI_CLEAR_ALL,
        S.ACTIONS["go_to"][0],
    ]
    missing = [n for n in names if f"**{n}**" not in part_c and f"> {n}**" not in part_c]
    assert missing == []


def test_getting_started_lists_each_sheet_of_the_project_report() -> None:
    section = _section(_text(GETTING_STARTED), "Write the project report")
    missing = [name for name, _what in SHEETS if f"*{name}*" not in section]
    assert missing == []


def test_getting_started_shows_the_own_fields_of_harnesses() -> None:
    part_d = _section(_text(GETTING_STARTED), "Part D: make the tool fit your team")
    section = _section(part_d, "Give harnesses your team's own fields")
    assert "harness.fields" in section and "META_FORMAT.md#own-fields-of-a-harness" in section


def test_the_security_page_describes_the_user_manual() -> None:
    text = _text(ROOT / ".github" / "SECURITY.md")
    assert f"**Help > {S.ACTIONS['help'][0]}**" in text
    assert "tests/gui/test_help_offline.py" in text
    assert (ROOT / "tests" / "gui" / "test_help_offline.py").is_file()
    assert "clipboard" in text
