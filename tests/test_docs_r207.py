# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The docs pass of R200 to R206 (roadmap R207, R-DOC-98 to R-DOC-103): Getting started has a
user page for the window Pins of a link (R202) with its picture, and F1 of the window opens the
part that holds it; Part B and the README name `wires --project --link`; Rename signal quotes
the progress lines of its background run (R203); If the Workbench stopped says what a sign-out or
a setup does to unsaved work (INST-02, INST-03); the screen reader part says that the counts come
once typing pauses (R-A11Y-96); and Export and the Preview point at Troubleshooting (R200)."""

from __future__ import annotations

import re
from pathlib import Path

from hds import dot_limit
from hds.gui import strings as S
from hds.gui.manual_window import WINDOW_TOPICS

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
GETTING_STARTED = DOCS / "GETTING_STARTED.md"
IMAGE = re.compile(r"!\[([^\]]*)\]\(\s*<?([^)\s>]+)")


def _text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _section(text: str, heading: str, level: str = "{3,4}") -> str:
    """The text of the section `heading` (`###` or `####`), up to the next heading of a part,
    a section or a subsection."""
    start = re.search(rf"^#{level} {re.escape(heading)}\n", text, re.MULTILINE)
    assert start, heading
    rest = text[start.end() :]
    end = re.search(r"^#{2,4} ", rest, re.MULTILINE)
    return rest[: end.start()] if end else rest


def _part(text: str, heading: str) -> str:
    """A `##` part of Getting started, sliced by index (a `# comment` in a YAML block of Part B
    would end a section search)."""
    start = text.index(f"\n## {heading}")
    end = text.find("\n## ", start + 1)
    return text[start : end if end != -1 else len(text)]


def test_part_c_has_a_user_page_for_the_pins_of_a_link() -> None:
    """R-DOC-98 (R202): See the pins of one link walks through the window: where it opens, the
    first line, the states, the filter, Enter and Export…, with the picture of the flatsat IF-8;
    F1 of the window opens the part that holds it."""
    text = _text(GETTING_STARTED)
    part_c = _part(text, "Part C: the block diagram, for systems engineers")
    pins = _section(part_c, "See the pins of one link", "{4}")
    assert f"**Diagram > Link > {S.BLK_ACTIONS['link_pins'][0]}**" in pins
    assert f"**{S.LINKPINS_BUTTON.format(iid='IF-8')}**" in pins
    assert "**Edit > Go to…** (`Ctrl+P`)" in pins and "`IF-8 pins`" in pins
    for state in ("`missing`", "`other`", "`no wire yet`", "`problem`", "`open`"):
        assert state in pins, state
    assert "`IF-8-GND-pins.ods`" in pins and "**Export…**" in pins
    shown = {Path(t).name: a for a, t in IMAGE.findall(pins)}
    assert "link-pins.png" in shown and (DOCS / "images" / "link-pins.png").is_file()
    for button in ("Open harness", "Export…", "Close"):
        assert button in shown["link-pins.png"], button
    # the window's F1 opens the section that holds the subsection, right above it
    implement = text.index("\n### See what the harnesses implement\n")
    assert implement < text.index("\n#### See the pins of one link\n")
    assert text.index("\n#### See the pins of one link\n") < text.index(
        "\n### Rename a signal of the project\n"
    )
    topic = ("GETTING_STARTED.md", "see-what-the-harnesses-implement")
    assert WINDOW_TOPICS["LinkPinsWindow"] == topic


def test_part_b_and_the_readme_name_the_pins_of_a_link() -> None:
    """R-DOC-99 (R202): Part B lists the pins of a link with `wires --project --link`, the
    README has a row for it, and the command line reference links the user page."""
    part_b = _part(_text(GETTING_STARTED), "Part B: the command line")
    link = _section(part_b, "List the pins of a link")
    assert "harness-design-studio wires --project harnesses --link IF-8 --export IF-8-pins.ods" in (
        link
    )
    assert "(CLI.md#the-pins-of-a-link)" in link
    readme = _text(ROOT / "README.md")
    assert "`wires --project --link IF-8 --export IF-8-pins.ods`" in readme
    assert "(docs/GETTING_STARTED.md#see-the-pins-of-one-link)" in readme
    assert "(GETTING_STARTED.md#see-the-pins-of-one-link)" in _text(DOCS / "CLI.md")


def test_rename_signal_quotes_the_lines_of_its_background_run() -> None:
    """R-DOC-100 (R203, R-PERF-31 to -33): the Workbench steps of Rename a signal of the project
    quote the outcome and progress lines of the list and the rename in the window's words, and
    say that the window can be closed while it renames."""
    rename = _section(_text(GETTING_STARTED), "Rename a signal of the project")
    assert f"*{S.SIGREN_LISTING.format(old='+BAT')}*" in rename
    assert f"*{S.SIGREN_STEPS['read'].format(k=12, n=150)}*" in rename
    assert f"*{S.SIGREN_STEPS['plans']}*" in rename
    assert f"*{S.SIGREN_STEPS['write'].format(k=12, n=150)}*" in rename
    assert f"*{S.SIGREN_RELIST}*" in rename
    assert f"*{S.SIGREN_RENAMING.format(old='+BAT', new='+28V_BAT')}*" in rename
    assert f"*{S.SIGREN_CHANGED}*" in rename
    done = S.SIGREN_DONE.format(old="+BAT", new="+28V_BAT", names="W101.yml, W201.yml")
    assert f"*{done}*" in rename
    assert "status bar" in rename


def test_the_workbench_stopped_part_says_what_a_session_end_does() -> None:
    """R-DOC-101 (INST-02, INST-03, review list entry 4 of 6.38.0): If the Workbench stopped
    says that a sign-out, a restart or a setup first puts the work into the autosave copy and
    then asks as at every close, and that without an answer the file is unchanged and the copy
    is offered."""
    stopped = _section(_text(GETTING_STARTED), "If the Workbench stopped")
    assert "the setup of a new version closes it" in stopped
    assert "first puts the unsaved changes into the autosave copy" in stopped
    assert "asks as at every close" in stopped
    assert "**Cancel** calls the sign-out off" in stopped
    assert "your file is not changed" in stopped
    assert "*unsaved changes kept*" in stopped


def test_the_screen_reader_part_says_the_counts_wait_for_a_pause() -> None:
    """R-DOC-102 (R-A11Y-96): the counts of Go to, Find command, Find and the Pins windows are
    said once typing pauses, not after each key."""
    keys = _section(_text(GETTING_STARTED), "Work by keyboard and with a screen reader")
    assert "once you stop typing for a moment" in keys
    assert f"`{S.N_FOUND.format(n=3)}`" in keys
    for window in ("**Go to**", "**Find command**", "**Find**", "**Pins of OBC…**"):
        assert window in keys, window
    assert f"**{S.LINKPINS_BUTTON.format(iid='IF-8')}**" in keys


def test_export_and_the_preview_point_at_troubleshooting() -> None:
    """R-DOC-103 (R200): Export (Part A) names Try again and the Preview quotes its line, both
    link Troubleshooting, and the README links it under Where to go next."""
    text = _text(GETTING_STARTED)
    part_a = _part(text, "Part A: the Workbench")
    export = _section(part_a, "Export")
    assert f"**{S.EXPORT_TRY_AGAIN}**" in export
    preview = (
        S.PREVIEW_DOT_STOPPED.format(seconds=int(dot_limit.FLOOR_S)).split(". The next")[0] + "."
    )
    assert f"*{preview}*" in export
    assert export.count("(#graphviz-dot-did-not-finish)") == 2
    assert dot_limit.DOT_STOPPED.format(seconds=int(dot_limit.FLOOR_S)) in _section(
        text, "Graphviz dot did not finish"
    )
    assert "(docs/GETTING_STARTED.md#troubleshooting)" in _text(ROOT / "README.md")
