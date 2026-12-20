# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The how-to pages keep up with the Workbench (roadmap R79): every picture of docs/images is
shown on a page, the start card picture names the buttons the card has, Getting started walks
through the actions of the System tab and lists each sheet of the project report, and the security
page describes the user manual as it is built.

The docs pass of 6.34 (roadmap R114, R-DOC-40 to R-DOC-44): the new pictures stand in the part of
their feature, the README names the features since 6.30 by the words of the Workbench, Getting
started has a part on the keyboard and the screen reader with the menu keys that the menus have,
the System tab keys say that Tab moves on, and the Quick start names the new steps of a harness.

The Windows text size (roadmap R123, R-A11Y-21): Qt 6.12 does not pass it on, so Getting started
sends a Windows user who wants larger text to the display scaling."""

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


#: the pictures of 6.34 and the part of Getting started that shows each one (R-DOC-40)
NEW_PICTURES = {
    "connection-overview.png": "See the connection overview",
    "pin-face.png": "See the pin face of a connector",
    "arrange-blocks.png": "Edit pins, cables and shields",
    "harness-pdf.png": "Export",
}


def test_the_pictures_of_6_34_stand_in_the_part_of_their_feature() -> None:
    text = _text(GETTING_STARTED)
    part_a = _section(text, "Part A: the Workbench")
    for picture, heading in NEW_PICTURES.items():
        assert (DOCS / "images" / picture).is_file(), picture
        targets = [t for _alt, t in IMAGE.findall(_section(part_a, heading))]
        assert f"images/{picture}" in targets, (picture, heading)
    alts = {Path(t).name: a for a, t in IMAGE.findall(text)}
    assert "flatsat" in alts["harness-pdf.png"] and "logo" in alts["harness-pdf.png"]
    assert S.ACTIONS["arrange"][0] in alts["arrange-blocks.png"]


def test_the_readme_names_the_features_since_6_30_by_their_workbench_words() -> None:
    text = _text(ROOT / "README.md")
    section = _section(text, "What you can do")
    words = [
        S.ACTIONS["connection_overview"][0],
        S.ACTIONS["arrange"][0],
        S.ACTIONS["change_register"][0],
        S.ACTIONS["project_parts"][0],
        S.CHG_SUGGEST,
        S.EXPORT_PDF,
        "export --pdf",
        "export --overview-pdf",
        "parts replace",
        "nasa-std-8739.4a",
    ]
    missing = [w for w in words if w not in section]
    assert missing == []
    for anchor in (
        "GETTING_STARTED.md#see-the-connection-overview",
        "GETTING_STARTED.md#see-the-pin-face-of-a-connector",
        "GETTING_STARTED.md#record-what-changed",
        "GETTING_STARTED.md#work-by-keyboard-and-with-a-screen-reader",
        "CLI.md#the-pdf-for-print",
    ):
        assert anchor in section, anchor


def _menu_key(title: str) -> str:
    """`Alt+G` for `Dia&gram`: the key that opens the menu."""
    return f"Alt+{title[title.index('&') + 1].upper()}"


def test_getting_started_gives_the_keys_of_the_menus_and_the_tables() -> None:
    part_a = _section(_text(GETTING_STARTED), "Part A: the Workbench")
    section = _section(part_a, "Work by keyboard and with a screen reader")
    for title in (
        S.MENU_FILE,
        S.MENU_EDIT,
        S.MENU_INSERT,
        S.MENU_VIEW,
        S.MENU_DESIGN,
        S.MENU_DIAGRAM,
        S.MENU_HELP,
    ):
        assert f"**{title.replace('&', '')}** `{_menu_key(title)}`" in section, title
    for words in ("Ctrl+Tab", "Enter presses the button that has the focus", "screen reader"):
        assert words in section, words
    for submenu in (S.BLK_SHOW, S.BLK_LINK_TYPE):
        assert f"**Diagram > {submenu}**" in section, submenu


def test_the_system_tab_keys_say_that_tab_moves_on_after_the_last_block() -> None:
    text = _text(DOCS / "BLOCKS_FORMAT.md")
    row = next(line for line in text.splitlines() if line.startswith("| Work with the keyboard |"))
    # Tab walks the links after the blocks, Ctrl+Space keeps the walked item (HF7-11)
    assert "After the last link, Tab moves on from the canvas" in row
    assert f"**Ctrl+Space** (**Diagram > {S.BLK_ACTIONS['keep_selected'][0]}**)" in row
    assert f"**Diagram > {S.BLK_SHOW}**" in row and f"**Diagram > {S.BLK_LINK_TYPE}**" in row
    assert _menu_key(S.MENU_DIAGRAM) in row


def test_the_quick_start_names_the_new_steps_of_a_harness() -> None:
    text = _text(DOCS / "QUICK_START.md")
    section = _section(text, "Build a harness")
    for words in (
        f"**View > {S.ACTIONS['connection_overview'][0]}**",
        f"**View > {S.ACTIONS['arrange'][0]}**",
        f"**Design > {S.ACTIONS['change_register'][0]}**",
        f"**{S.EXPORT_PDF}**",
        f"**{S.EXPORT_OVERVIEW}**",
    ):
        assert words in section, words
    assert "GETTING_STARTED.md#work-by-keyboard-and-with-a-screen-reader" in text


def test_the_text_size_line_sends_windows_users_to_the_display_scaling() -> None:
    """Checked on the windows-2022 and windows-2025 runners (R123): at a Windows text size of 125,
    150, 175 and 225 %, Qt reported Segoe UI 9 pt as before; the display scaling reaches it."""
    section = _section(_text(GETTING_STARTED), "Work by keyboard and with a screen reader")
    line = next(x for x in section.splitlines() if x.startswith("- **Text size.**"))
    assert "**Settings > System > Display > Scale**" in line
    assert "**Settings > Accessibility > Text size**" in line
    assert "does not reach the Workbench" in line
