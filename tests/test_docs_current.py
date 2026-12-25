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

The docs pass of 6.38 (roadmap R126, R-DOC-50 to R-DOC-55): the two new pictures (the change
register, Export project) stand in the part of their feature, the README and the Quick start name
the features of 6.35 to 6.38, Part B of Getting started has the `changes` command and the export of
a folder, the text on the PDF for print says how it shrinks and splits, and the Diagram menu of the
block diagram format lists its submenus as the Workbench builds them.

The docs pass of the 6.38 features (roadmap R152, R-DOC-60 to R-DOC-65): the retaken pictures say
what they show now (the Label list tick of Export project, the order of the link Properties), the
README and the Quick start name the label list, the highlighted picture, the team's Result words,
the unwired Mate rows, the shield of an interface type, kinds alone on a box connector and the
accessories in the mass budget, and Part D names the Lines and Shield of an interface type; the
README names the side of each line of a library drift and Take library changes only (R147).

The docs pass of R154 to R163 (roadmap R164, R-DOC-70 to R-DOC-75): two new pictures (the free pins
in the side panel with the harness kind Bench highlighted, the Pins of OBC window), the README and
the Quick start name the free pins, Pins of a device, the harness kind highlight and the values
still to fill in, Part B has `--to-fill-in`, and the status table says what its `outputs:` line
names.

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


#: the pictures of 6.38 and the part of Getting started that shows each one (R-DOC-50)
PICTURES_6_38 = {
    "change-register.png": ("Part A: the Workbench", "Record what changed"),
    "export-project.png": (
        "Part C: the block diagram, for systems engineers",
        "Export every harness of the project",
    ),
}


def test_the_pictures_of_6_38_stand_in_the_part_of_their_feature() -> None:
    text = _text(GETTING_STARTED)
    for picture, (part, heading) in PICTURES_6_38.items():
        assert (DOCS / "images" / picture).is_file(), picture
        targets = [t for _alt, t in IMAGE.findall(_section(_section(text, part), heading))]
        assert f"images/{picture}" in targets, (picture, heading)
    alts = {Path(t).name: a for a, t in IMAGE.findall(text)}
    register = alts["change-register.png"]
    for words in (S.CHG_ADD, S.CHG_SUGGEST, S.CHG_REMOVE, "flatsat", "A new row gets"):
        assert words in register, words
    project = alts["export-project.png"]
    for words in (S.EXPORT_PDF, S.EXPORT_OVERVIEW, "its last export wrote no connection overview"):
        assert words in project, words


def test_the_readme_names_the_features_since_6_35_by_their_workbench_words() -> None:
    section = _section(_text(ROOT / "README.md"), "What you can do")
    words = [
        "the command `changes`",
        "has no new row",
        f"**File > {S.ACTIONS['export_project'][0]}**",
        "`export --project`",
        "Sub-Version",
        "`renamed: OBC -> OBC-B`",
        "**Ctrl+Space** keeps",
        "typing in an open menu",
        "Orca",
        "can be searched and copied",
    ]
    missing = [w for w in words if w not in section]
    assert missing == []
    for anchor in (
        "CLI.md#harness-design-studio-changes",
        "GETTING_STARTED.md#export-every-harness-of-the-project",
        "CLI.md#export-every-harness-of-a-folder",
    ):
        assert anchor in section, anchor


def test_part_b_has_the_changes_command_and_the_export_of_a_folder() -> None:
    text = _text(GETTING_STARTED)
    # up to Part C: a `# ...` comment line in a YAML block of Part B ends `_section` early
    part_b = text[text.index("## Part B: the command line") : text.index("## Part C:")]
    changes = _section(part_b, "Record what changed from a script")
    for words in (
        "harness-design-studio changes demo.yml",
        "--suggest v1",
        "--add --text",
        "code `1`",
        "code `2`",
        "has no new row",
        "CLI.md#harness-design-studio-changes",
    ):
        assert words in changes, words
    folder = _section(part_b, "Export every harness of a folder")
    for words in ("export --project harnesses --check", "--overview-pdf", "--force"):
        assert words in folder, words
    assert f"**File > {S.ACTIONS['export_project'][0]}**" in folder


def test_the_quick_start_names_the_steps_since_6_35() -> None:
    text = _text(DOCS / "QUICK_START.md")
    build = _section(text, "Build a harness")
    assert "the command `changes`" in build and "no new row" in build
    assert f"**File > {S.ACTIONS['export_project'][0]}**" in build
    plan = _section(text, "Plan the system")
    assert "**Ctrl+Space**" in plan and "`Shift+F10`" in plan


def test_the_pdf_for_print_text_says_how_the_drawing_shrinks_and_splits() -> None:
    part_a = _section(_text(GETTING_STARTED), "Part A: the Workbench")
    section = _section(part_a, "Export")
    assert "lower title frame" in section
    assert "never below 3 mm of text" in section
    alt = next(a for a, t in IMAGE.findall(section) if t.endswith("harness-pdf.png"))
    assert "natural size" not in alt and "%" in alt  # W201 on A3 is shrunk since 6.37
    readme = _section(_text(ROOT / "README.md"), "Outputs")
    assert "never below 3 mm of text" in readme


def test_the_diagram_menu_of_the_block_diagram_format_lists_its_submenus() -> None:
    text = _text(DOCS / "BLOCKS_FORMAT.md")
    line = next(x for x in text.splitlines() if "The **Diagram** menu of the Workbench holds" in x)
    submenus = {
        S.BLK_MENU_FOLD: ("fold", "unfold", "unfold_all"),
        S.BLK_MENU_PORT: ("add_port", "edit_port", "remove_port"),
        S.BLK_MENU_LINK: ("straighten", "redundant_pair", "unpair"),
    }
    for title, keys in submenus.items():
        assert f"the **{title.replace('&', '')}** submenu" in line, title
        for key in keys:
            assert f"**{S.BLK_ACTIONS[key][0]}**" in line, key
    assert f"**{S.BLK_ACTIONS['keep_selected'][0]}**" in line
    for title in (S.BLK_SHOW, S.BLK_LINK_TYPE):
        assert f"**{title}**" in line, title


def test_the_retaken_pictures_name_what_the_windows_show_now() -> None:
    alts = {Path(t).name: a for a, t in IMAGE.findall(_text(GETTING_STARTED))}
    project = alts["export-project.png"]
    for words in (S.EXPORT_PDF, S.EXPORT_OVERVIEW, S.EXPORT_LABELS):
        assert words in project, words
    status = alts["block-diagram-status.png"]
    for words in (S.BLK_REDUNDANT, S.BLK_FROM_TO, S.BLK_SWAP):
        assert words in status, words
    assert status.index(S.BLK_REDUNDANT) < status.index(S.BLK_SWAP)  # Swap ends after the fields


def test_the_readme_names_the_features_of_6_38_by_their_workbench_words() -> None:
    section = _section(_text(ROOT / "README.md"), "What you can do")
    words = [
        "`export --labels`",
        f"**{S.EXPORT_LABELS}**",
        "`blocks export harnesses --highlight power`",
        "`result_words`",
        "no wire reaches",
        "the shield the type asks for",
        "take a box connector alone",
        "sidecar `accessories`",
    ]
    missing = [w for w in words if w not in section]
    assert missing == []
    for anchor in (
        "CLI.md#the-label-list",
        "BLOCKS_FORMAT.md#a-picture-of-a-highlight",
        "BLOCKS_FORMAT.md#a-shield-a-link-must-have",
        "META_FORMAT.md#accessories",
    ):
        assert anchor in section, anchor


def test_the_quick_start_names_the_label_list_and_the_highlighted_picture() -> None:
    text = _text(DOCS / "QUICK_START.md")
    assert f"**{S.EXPORT_LABELS}**" in _section(text, "Build a harness")
    assert "**Diagram > Export picture…**" in _section(text, "Plan the system")


def test_part_d_names_the_lines_and_the_shield_of_an_interface_type() -> None:
    section = _section(_text(GETTING_STARTED), "Add your own types")
    for words in (S.TYPES_LINES, S.TYPES_SHIELD, S.TYPES_ALONE):
        assert f"**{words}**" in section, words
    rows = _text(DOCS / "BLOCKS_FORMAT.md").splitlines()
    row = next(x for x in rows if x.startswith("| Edit an interface"))
    for words in (S.BLK_REDUNDANT, S.BLK_FROM_TO, S.BLK_CARRIES, S.BLK_SHIELD):
        assert f"**{words}**" in row, words


def test_the_readme_names_the_sides_of_a_library_drift() -> None:
    section = _section(_text(ROOT / "README.md"), "What you can do")
    for words in (f"**{S.UPDATE_TAKE_CHANGES}**", "`library update --merge`", "`changed here`"):
        assert words in section, words
    assert "CLI.md#library-drift" in section


def test_the_pictures_of_r164_stand_in_the_part_of_their_feature() -> None:
    text = _text(GETTING_STARTED)
    part_c = _section(text, "Part C: the block diagram, for systems engineers")
    section = _section(part_c, "Redundant pairs, lines and link sums")
    alts = {Path(t).name: a for a, t in IMAGE.findall(section)}
    free = alts["system-free-pins.png"]
    for words in (S.BLK_FREE_PINS, S.BLK_DEVICE_PINS_BUTTON.format(device="OBC"), "Bench"):
        assert words in free, words
    pins = alts["device-pins.png"]
    for words in (S.DEVPINS_WINDOW.format(device="OBC"), "Far end", "free", "Open harness"):
        assert words in pins, words
    shown = {Path(t).name: a for a, t in IMAGE.findall(text)}
    for picture in ("block-diagram-status.png", "system-highlight.png"):
        assert "values to fill in (Project report)" in shown[picture], picture


def test_the_readme_and_the_quick_start_name_the_features_of_r154_to_r157() -> None:
    section = _section(_text(ROOT / "README.md"), "What you can do")
    for words in (
        f"**{S.BLK_FREE_PINS}**",
        f"**{S.BLK_DEVICE_PINS_BUTTON.format(device='OBC')}**",
        "**Diagram > Port > Pins of device…**",
        "what one harness kind builds",
        "`drc --project harnesses --to-fill-in`",
    ):
        assert words in section, words
    for anchor in ("CLI.md#free-pins-of-each-box-connector", "CLI.md#the-values-still-to-fill-in"):
        assert anchor in section, anchor
    text = _text(DOCS / "QUICK_START.md")
    plan = _section(text, "Plan the system")
    assert f"**{S.BLK_FREE_PINS}**" in plan and "harness kind" in plan
    assert "--to-fill-in" in _section(text, "Build a harness")


def test_part_b_lists_the_values_to_fill_in_and_names_the_outputs_line() -> None:
    text = _text(GETTING_STARTED)
    part_b = text[text.index("## Part B: the command line") : text.index("## Part C:")]
    fill = _section(part_b, "List what is still to fill in")
    for words in (
        "drc --project harnesses --to-fill-in",
        "*To fill in*",
        "CLI.md#the-values-still-to-fill-in",
    ):
        assert words in fill, words
    assert "`outputs: harnesses`" in _section(part_b, "Check a whole project before release")
    status = _section(_text(DOCS / "CLI.md"), "The status table of a project")
    assert "(config: harnesses/config; outputs: harnesses)" in status
    assert "Without `--outputs`, `outputs:` names the folder of the harnesses" in status


def test_the_block_diagram_format_names_the_free_pins_and_the_pins_of_a_device() -> None:
    rows = _text(DOCS / "BLOCKS_FORMAT.md").splitlines()
    free = next(x for x in rows if x.startswith("| See the free pins of a unit"))
    assert f"**{S.BLK_FREE_PINS}**" in free
    pins = next(x for x in rows if x.startswith("| See where every pin of a unit goes"))
    assert f"**{S.BLK_DEVICE_PINS_BUTTON.format(device='OBC')}**" in pins
    assert f"**Diagram > Port > {S.BLK_ACTIONS['device_pins'][0]}**" in pins
