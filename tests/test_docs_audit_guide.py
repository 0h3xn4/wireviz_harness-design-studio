# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Getting started, the Quick start and the README say what the app does (the docs audit of the
manuals against the app, R150, findings DOCS-01 to DOCS-38 of the guide pages). Each test reads
the words of the page and the code they describe, so a later change of one shows here.

- The Check window: the guide names every group the window can show (DOCS-17); the first rule
  report of Part B is the one that `drc` prints for the harness of Part B (DOCS-24).
- The Config window offers every profile the guide names, and the guide names every profile
  (DOCS-18); the PDF paper sizes are those of the paper box (DOCS-19).
- Part B gives a new user what the steps need: the tag `v1`, an ICD file, the project folder
  `harnesses` (DOCS-01); and its `blocks` command lines name the project folder (DOCS-28).
- The Types window: the guide names the harness kind tick, the two name prefixes and Fields…
  (DOCS-30); the picture of the System tab quotes its head and status as the app writes them
  (DOCS-33).
- Export project: its count line is under the list (DOCS-09); Next steps follow Part B, not
  Part C (DOCS-34); the README and the Quick start (DOCS-35 to DOCS-38)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from hds.config.base import PROFILES
from hds.gui import strings as S
from hds.print_sheet import DEFAULT_SHEET, SHEETS

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
GUIDE = DOCS / "GETTING_STARTED.md"
IMAGE = re.compile(r"!\[([^\]]*)\]\(\s*<?([^)\s>]+)")


def _text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _section(text: str, heading: str) -> str:
    """The text under `heading` up to the next heading of the same or a higher level."""
    match = re.search(rf"^(#+) {re.escape(heading)}\n", text, re.M)
    assert match, heading
    level = len(match.group(1))
    rest = text[match.end() :]
    end = re.search(rf"^#{{1,{level}}} ", rest, re.M)
    return rest[: end.start()] if end else rest


def _part(name: str) -> str:
    """One part of the guide (a `# comment` line in a YAML block of Part B ends `_section`)."""
    text = _text(GUIDE)
    start = text.index(f"## {name}")
    end = text.find("\n## ", start + 1)
    return text[start:] if end < 0 else text[start:end]


def _plain_group(title: str) -> str:
    return title.replace(" ({n})", "")


def test_the_check_section_names_every_group_of_the_window() -> None:
    section = _section(_part("Part A: the Workbench"), "Check the rules")
    groups = (
        S.GROUP_FINDINGS,
        S.GROUP_WAIVED,
        S.GROUP_NOT_CHECKED,
        S.GROUP_NO_LONGER,
        S.GROUP_CONFIG_BLOCKERS,
    )
    missing = [g for g in groups if f"**{_plain_group(g)}**" not in section]
    assert missing == []
    assert "three groups" not in section
    # the harness of Part A has no config folder yet: the release line says so
    assert f"*not ready ({S.RELEASE_KINDS['config-missing']}: 1)*" in section


def test_the_first_rule_report_of_part_b_is_the_report_of_its_harness(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from hds.cli import main

    part_b = _part("Part B: the command line")
    harness = _section(part_b, "Write the harness").split("```yaml\n", 1)[1].split("```", 1)[0]
    (tmp_path / "demo.yml").write_text(harness, encoding="utf-8")
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.chdir(tmp_path)
    main(["drc", "demo.yml"])
    first = capsys.readouterr().out.splitlines()[0]
    rules = _section(part_b, "Check the rules")
    assert first in rules.splitlines()


def test_the_config_window_profiles_and_the_pdf_papers_are_those_of_the_app() -> None:
    part_a = _part("Part A: the Workbench")
    config = _section(part_a, "Give the config folder")
    step = next(line for line in config.splitlines() if "**Write profile**" in line)
    named = set(re.findall(r"`([a-z0-9.-]+)` \(", step))
    assert named == set(PROFILES)
    export = _section(part_a, "Export")
    papers = list(SHEETS)
    assert f"({DEFAULT_SHEET} unless you choose another size from {papers[0]} to {papers[-1]})" in (
        export
    )


def test_part_b_gives_what_its_steps_need() -> None:
    part_b = _part("Part B: the command line")
    assert "git tag v1" in _section(part_b, "Compare with a baseline")
    assert "wires demo.yml --export icd.csv" in _section(part_b, "Check against the ICD wire list")
    pins = _section(part_b, "List the box pins of all harnesses")
    assert "flatsat" in pins and "`harnesses`" in pins and "`PCDU`" in pins
    assert pins.index("flatsat") < pins.index("wires --project harnesses")
    assert "33 not checked" in _section(part_b, "Check the rules")


def test_the_blocks_command_lines_name_the_project_folder() -> None:
    bare = re.compile(r"blocks (?:export|verify|diff) --|harness-design-studio blocks \w+`")
    for page in (GUIDE, ROOT / "README.md"):
        assert bare.findall(_text(page)) == [], page.name


def test_the_types_window_options_are_in_part_d() -> None:
    section = _section(_part("Part D: make the tool fit your team"), "Add your own types")
    for words in (
        S.TYPES_ALONE,
        S.TYPES_JOINT_PREFIX,
        S.TYPES_SPLICE_PREFIX,
        S.TYPES_JOINT_PREFIX_SET,
        S.TYPES_FIELDS,
    ):
        assert f"**{words}**" in section, words
    alt = next(a for a, t in IMAGE.findall(section) if t.endswith("types.png"))
    for column in S.TYPES_COLUMNS:
        assert column in alt, column


def test_the_system_tab_picture_quotes_the_head_and_the_status_of_the_app() -> None:
    alt = next(a for a, t in IMAGE.findall(_text(GUIDE)) if t.endswith("block-diagram-status.png"))
    head = S.BLK_PROBLEMS_DIAGRAM.format(
        errors=S.BLK_ERRORS_COUNT[1].format(n=0), warnings=S.BLK_WARNINGS_COUNT[1].format(n=0)
    )
    assert head in alt
    harness = S.BLK_HARNESS_FINDINGS.format(what=S.BLK_HARNESS_ERRORS[0].format(n=1))
    assert harness in alt
    assert "the models that PCDU and OBC both have are FM and EM" in alt


def test_export_project_next_steps_and_the_save_backups() -> None:
    guide = _text(GUIDE)
    assert "line above the list" not in guide
    assert guide.index("## Next steps") < guide.index("## Part C:")
    assert "`demo.yml`" in _section(guide, "Next steps")
    save = _section(_part("Part A: the Workbench"), "Save the harness")
    assert "A file that did not change is not written" in save
    several = _section(_part("Part A: the Workbench"), "Add several connectors of one kind")
    assert "`<DEVICE>_<CONNECTOR>`" in several


def test_the_readme_and_the_quick_start_say_what_the_app_does() -> None:
    readme = _section(_text(ROOT / "README.md"), "Your first harness")
    assert "empty harness" not in readme.split("2.", 1)[0]
    assert "QUICK_START.md#the-start-card" in readme
    assert "next to `demo.yml`" in readme
    first_diagram = _section(_text(ROOT / "README.md"), "Your first block diagram")
    assert "**Diagram > Types…**" not in first_diagram
    assert "When\n   you open a diagram that exists" in first_diagram
    quick = _text(DOCS / "QUICK_START.md")
    assert "/usr/share/doc/harness-design-studio/" in quick
    assert "have none to tick" not in quick
