# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The user manual inside the program (roadmap R75, `hds.manual`): its chapters are the user pages
of docs/, shipped as package data in src/hds/help/ with the pictures they show; a section is found
by the anchor GitHub gives its heading; a link is a place in the manual, a file that is not in it,
or a web address (copied by the Workbench, never opened)."""

from __future__ import annotations

import re
import sys
import tomllib
from pathlib import Path

import pytest

from hds import manual

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
_LINK = re.compile(r"\]\(\s*<?([^)\s>]+)")


def _links(markdown: str) -> list[str]:
    text = re.sub(r"^```.*?^```", "", markdown, flags=re.S | re.M)
    return [m.group(1) for m in _LINK.finditer(text)]


def test_the_chapters_are_user_pages_of_docs_and_quick_start_comes_first() -> None:
    assert manual.CHAPTERS[0] == manual.Chapter("QUICK_START.md", "Quick start")
    names = [c.file for c in manual.CHAPTERS]
    assert len(set(names)) == len(names)
    for c in manual.CHAPTERS:
        page = DOCS / c.file
        assert page.is_file(), c.file
        first = page.read_text(encoding="utf-8").splitlines()[0]
        assert first == f"# {c.title}", (c.file, first)  # the title of the page


def test_slug_is_the_anchor_github_gives_a_heading() -> None:
    cases = {
        "Part A: the Workbench": "part-a-the-workbench",
        "Copy, cut and paste connectors": "copy-cut-and-paste-connectors",
        "Build the harnesses from the diagram (AIT)": "build-the-harnesses-from-the-diagram-ait",
        "Give the connector labels your team's form": "give-the-connector-labels-your-teams-form",
        "requirements.csv": "requirementscsv",
        "`harness-design-studio drc`": "harness-design-studio-drc",
        "Connect the dots: status and new harnesses": "connect-the-dots-status-and-new-harnesses",
        "Insert subsystem…": "insert-subsystem",
    }
    for heading, anchor in cases.items():
        assert manual.slug(heading) == anchor, heading


def test_a_second_heading_of_the_same_text_gets_a_number_and_code_is_no_heading() -> None:
    page = "# Title\n\n## Export\n\ntext\n\n```\n# not a heading\n```\n\n## Export\n\n### Export\n"
    found = manual.sections("X.md", page)
    assert [s.anchor for s in found] == ["title", "export", "export-1", "export-2"]
    assert "# not a heading" in found[1].text


def test_every_link_of_the_chapters_to_a_section_of_the_manual_finds_it() -> None:
    """A heading renamed in docs/ without its links shows here (the manual and GitHub use the
    same anchors)."""
    anchors = {
        c.file: manual.anchors(c.file, (DOCS / c.file).read_text(encoding="utf-8"))
        for c in manual.CHAPTERS
    }
    broken = []
    for c in manual.CHAPTERS:
        for href in _links((DOCS / c.file).read_text(encoding="utf-8")):
            target = manual.link_target(c.file, href)
            if (
                target.kind == "page"
                and target.anchor
                and target.anchor not in anchors[target.file]
            ):
                broken.append(f"{c.file}: {href}")
    assert not broken, broken


def test_where_a_link_goes() -> None:
    assert manual.link_target("CLI.md", "#exit-codes") == manual.Target(
        "page", "CLI.md", "exit-codes"
    )
    assert manual.link_target("CLI.md", "GETTING_STARTED.md#export") == manual.Target(
        "page", "GETTING_STARTED.md", "export"
    )
    assert manual.link_target("CLI.md", "./EXAMPLES.md") == manual.Target("page", "EXAMPLES.md")
    for address in ("https://github.com/wireviz/WireViz", "mailto:a@b.c", "HTTP://x.y"):
        assert manual.link_target("CLI.md", address) == manual.Target("outside", address=address)
    for path in ("../README.md", "../src/hds/examples", "example_coverage.csv", "file:///etc"):
        target = manual.link_target("CLI.md", path)
        assert target.kind == "missing", path


def test_search_needs_every_word_and_puts_headings_first() -> None:
    found = manual.index(DOCS)
    assert {s.file for s in found} == {c.file for c in manual.CHAPTERS}
    hits = manual.search("Library  CONNECTOR", found)
    assert hits and hits[0].in_title
    assert hits[0].section.anchor == "add-a-connector-from-the-library"
    # the headings that hold every word as a whole word come first (HF5-30)
    whole = [
        all(w in h.section.title.lower().split() for w in ("library", "connector")) for h in hits
    ]
    assert whole == sorted(whole, reverse=True)
    for hit in hits:
        text = f"{hit.section.title}\n{hit.section.text}".lower()
        assert "library" in text and "connector" in text
    assert manual.search("   ", found) == []
    assert manual.search("zzqx-no-such-word", found) == []
    assert all(h.section.title.lower() != "contents" for h in manual.search("the", found))


def test_quick_start_offers_two_ways_in() -> None:
    """The newcomer section of HF4: plan the system, build a harness, and the start card."""
    page = (DOCS / "QUICK_START.md").read_text(encoding="utf-8")
    anchors = manual.anchors("QUICK_START.md", page)
    assert {"plan-the-system", "build-a-harness", "the-start-card"} <= anchors
    for words in ("**Block diagram…**", "**Create diagram**", "**Diagram > New harness…**",
                  "**Diagram > Types of the project…**", "**From library**", "`F1`",
                  "**Set library…**", "**Config…**"):  # fmt: skip
        assert words in page, words


def test_the_package_ships_the_pages_and_their_pictures() -> None:
    data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    globs = data["tool"]["setuptools"]["package-data"]["hds"]
    assert "help/*.md" in globs and "help/images/*.png" in globs
    for c in manual.CHAPTERS:
        assert (manual.HELP_DIR / c.file).is_file(), c.file
        for src in manual.pictures(manual.read_page(c.file)):
            assert src.startswith(f"{manual.IMAGES}/") and src.endswith(".png"), src
            assert (manual.HELP_DIR / src).is_file(), src
    shipped = {p.relative_to(manual.HELP_DIR).as_posix() for p in manual.HELP_DIR.rglob("*")}
    assert all(
        Path(p).match("*.md") or Path(p).match("images/*.png") or p == "images" for p in shipped
    )


def test_pictures_are_local_only() -> None:
    page = "![a](images/a.png)\n![b](https://x.y/b.png)\n```\n![c](images/c.png)\n```\n![a](images/a.png)"
    assert manual.pictures(page) == ["images/a.png"]


@pytest.mark.generated  # the release PR makes them again (python tools/components.py)
def test_the_shipped_pages_are_the_pages_of_docs() -> None:
    tools = str(ROOT / "tools")
    if tools not in sys.path:
        sys.path.insert(0, tools)
    import components

    pages, pictures = components.help_files()
    assert {p.name for p, _ in pages} == {c.file for c in manual.CHAPTERS}
    for path, text in pages:
        assert path.read_text(encoding="utf-8") == text, f"{path.name}: python tools/components.py"
    for path, data in pictures:
        assert path.read_bytes() == data, f"{path.name}: python tools/components.py"
    wanted = {p for p, _ in pages} | {p for p, _ in pictures}
    extra = [p for p in manual.HELP_DIR.rglob("*") if p.is_file() and p not in wanted]
    assert not extra, extra
