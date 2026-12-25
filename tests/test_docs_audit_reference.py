# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The reference pages agree with the code where the manuals audit (R150) found them behind:
the file table of `schema`, the optional sheets of the plan, the own fields of the status
table, the check codes and the contents list of the block diagram format, the contents list
and the written order of the sidecar format, the examples of `import-kicad` and
`rename-connector`, the block count of the example diagram and the commands of one install."""

from __future__ import annotations

import ast
import dataclasses
import re
import tomllib
from pathlib import Path

import yaml

from hds import meta, schema
from hds.blocks import load_blocks
from hds.gui import strings as S
from hds.ods import plan
from hds.project_status import HarnessStatus

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
EXAMPLES = ROOT / "src" / "hds" / "examples"


def read(name: str) -> str:
    return (DOCS / name).read_text(encoding="utf-8")


def part(text: str, start: str, end: str) -> str:
    """The text from the line `start` up to the line `end` (both full heading lines)."""
    i = text.index(f"\n{start}\n")
    return text[i : text.index(f"\n{end}\n", i)]


def slug(heading: str) -> str:
    """The anchor that GitHub (and the manual window) makes for a heading."""
    return re.sub(r"[^\w\- ]", "", heading.strip().lower()).replace(" ", "-")


def contents_links(text: str) -> list[str]:
    start = text.index("\n## Contents\n") + 1
    block = text[start : text.index("\n## ", start)]
    return re.findall(r"^- \[[^\]]+\]\(#([^)]+)\)", block, re.MULTILINE)


def headings(text: str, level: int) -> list[str]:
    out, fenced = [], False
    for line in text.splitlines():
        if line.startswith("```"):
            fenced = not fenced
        elif not fenced and line.startswith("#" * level + " "):
            out.append(line[level + 1 :])
    return out


# ---- CLI.md -------------------------------------------------------------------------------------


def test_the_schema_table_names_every_file_that_schema_writes() -> None:
    """DOCS-10: `schema` writes the schemas of workmanship.json and types.json too."""
    table = part(
        read("CLI.md"), "## harness-design-studio schema", "## harness-design-studio library"
    )
    first = set(re.findall(r"^\| `([^`]+)` \|", table, re.MULTILINE))
    row = next(line for line in table.splitlines() if line.startswith("| `hds-config-<name>"))
    for name in [*schema.schemas(), schema.SETTINGS_FILE]:
        m = re.fullmatch(r"hds-config-(\w+)\.schema\.json", name)
        if m:
            assert f"`{m[1]}`" in row or f"`{m[1]}.json`" in row, name
        else:
            assert name in first, name
    settings = next(line for line in table.splitlines() if line.startswith("| `vscode-settings"))
    assert "`library.json` and `types.json` are not files of a harness kind" in settings


def test_the_plan_names_its_optional_sheets() -> None:
    """DOCS-11: the plan has *Workmanship* and *Requirements* when they are used."""
    text = part(read("CLI.md"), "## harness-design-studio plan", "## harness-design-studio export")
    for name in (plan.WORKMANSHIP, plan.REQUIREMENTS):
        assert f"| `{name}` | Only when" in text, name
    assert "Two more come after `Test` only when they are used" in text


def test_the_status_table_names_the_own_fields_and_each_json_key() -> None:
    """DOCS-12: one column per own field of the harnesses, and the JSON key `fields`."""
    text = part(
        read("CLI.md"), "### The status table of a project", "## harness-design-studio plan"
    )
    assert "| Own fields | One column for each own field of the harnesses" in text
    assert "META_FORMAT.md#own-fields-of-a-harness" in text
    keys = text[text.index("Each harness has `file`") :].split("\n", 1)[0]
    row = HarnessStatus("W1.yml", fields=(("Serial number", "SN-1"),))
    for key in (*row.to_dict(), "problem", "tests"):
        assert f"`{key}`" in keys, key


def test_the_import_kicad_examples_fit_the_shipped_netlist() -> None:
    """DOCS-43: the examples run on the netlist of the flatsat example."""
    text = read("CLI.md")
    lines = [
        x
        for x in text.splitlines()
        if x.startswith("harness-design-studio library import-kicad") and ".net " in x
    ]
    assert len(lines) >= 3
    for line in lines:
        words = line.split()
        netlist = EXAMPLES / "flatsat" / words[3]
        assert netlist.is_file(), line
        refs = set(re.findall(r'\(ref "?([^")\s]+)"?\)', netlist.read_text(encoding="utf-8")))
        for i, w in enumerate(words):
            if w == "--connector":
                assert words[i + 1] in refs, line


def test_mark_changes_names_its_own_files() -> None:
    """DOCS-06 (decision D1): the marked picture has its own name on both pages."""
    cli = read("CLI.md")
    row = next(x for x in cli.splitlines() if x.startswith("| `--mark-changes REV` |"))
    assert "`system.blocks.changes-since-REV.svg`" in row and "never replaced" in row
    blocks = read("BLOCKS_FORMAT.md")
    assert "The command writes `system.blocks.changes-since-REV.svg`" in blocks


# ---- BLOCKS_FORMAT.md ---------------------------------------------------------------------------


def _check_codes() -> set[str]:
    """The codes of every `Problem(severity, code, ...)` that the check of a diagram makes."""
    codes: set[str] = set()
    for path in (ROOT / "src" / "hds" / "blocks").glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "Problem"
                and len(node.args) >= 2
                and isinstance(node.args[1], ast.Constant)
            ):
                codes.add(str(node.args[1].value))
    return codes


def test_the_check_table_lists_every_code_of_the_check() -> None:
    """DOCS-14: `redundant-unknown` was missing from the table."""
    table = part(read("BLOCKS_FORMAT.md"), "## The check", "## Draw and edit on the System tab")
    listed = set(re.findall(r"^\| `([a-z-]+)` \| (?:error|warning) \|", table, re.MULTILINE))
    codes = _check_codes()
    assert "redundant-unknown" in codes
    assert listed == codes


def test_the_contents_lists_name_every_section() -> None:
    """DOCS-55, DOCS-59: each `##` section (and each config file of the sidecar format) is in
    the contents list of its page."""
    for name in ("BLOCKS_FORMAT.md", "META_FORMAT.md"):
        text = read(name)
        links = set(contents_links(text))
        wanted = [h for h in headings(text, 2) if h != "Contents"]
        if name == "META_FORMAT.md":
            wanted += [h for h in headings(text, 3) if re.fullmatch(r"[a-z]+\.(json|csv)", h)]
        missing = [h for h in wanted if slug(h) not in links]
        assert not missing, f"{name}: {missing}"


def test_the_types_row_names_every_section_of_the_types_window() -> None:
    """DOCS-60: the pigtail colour codes and the prefixes of the box Harness."""
    row = next(
        x for x in read("BLOCKS_FORMAT.md").splitlines() if x.startswith("| Add or change a type |")
    )
    for title in S.TYPES_SECTIONS.values():
        assert title.lower() in row, title
    assert f"**{S.TYPES_HARNESS_BOX}**" in row and f"**{S.TYPES_JOINT_PREFIX_SET}**" in row


# ---- META_FORMAT.md -----------------------------------------------------------------------------


def test_the_record_tables_follow_the_written_order() -> None:
    """DOCS-57: the sidecar is written with the fields of a record in the order of the tables."""
    text = read("META_FORMAT.md")
    for heading, cls in (
        ("### harness", meta.HarnessMeta),
        ("### connectors", meta.ConnectorMeta),
        ("### pins", meta.PinMeta),
        ("### wires", meta.WireMeta),
    ):
        start = text.index(f"\n{heading}\n")
        table = text[start : text.index("\n### ", start + 1)]
        documented = re.findall(r"^\| `([^`]+)` \|", table, re.MULTILINE)
        written = [f.name for f in dataclasses.fields(cls)]
        assert [k for k in documented if k in written] == [k for k in written if k in documented]
    assert "the fields of a record in the order of the tables below" in text


def test_the_duplicate_pin_key_says_where_and_how_to_fix() -> None:
    """DOCS-04 (decision D2): `1` and `"1"` in one mapping are written twice."""
    text = read("META_FORMAT.md")
    line = next(x for x in text.splitlines() if x.startswith("- Pin keys and wire keys are text."))
    assert "written twice" in line and "Cannot open" in line and "Keep one of the two" in line


# ---- EXAMPLES.md, the other pages ---------------------------------------------------------------


def test_the_rename_connector_example_has_an_inline_pair() -> None:
    """DOCS-48: the example of `rename-connector` is a harness that another sidecar mates."""
    row = next(
        x for x in read("EXAMPLES.md").splitlines() if x.startswith("| `rename-connector` |")
    )
    example = re.findall(r"`([^`]+)`", row.rsplit("|", 2)[1])[0]
    harness = EXAMPLES / example
    assert harness.suffix == ".yml" and harness.is_file(), example
    mated = []
    for side in harness.parent.glob("*.meta.yaml"):
        data = yaml.safe_load(side.read_text(encoding="utf-8")) or {}
        for c in (data.get("connectors") or {}).values():
            if (c or {}).get("mates_harness") == harness.stem:
                mated.append(side.name)
    assert mated, example


def test_the_example_diagram_block_count() -> None:
    """DOCS-49: the page counts every block of the example diagram (the battery charger too)."""
    diagram = load_blocks(EXAMPLES / "system.blocks.yaml")
    text = read("EXAMPLES.md")
    assert f"with {len(diagram.blocks)} blocks and {len(diagram.interfaces)} interfaces" in text
    assert "battery charger (GSE)" in text


def test_the_wireviz_page_names_every_command_of_the_install() -> None:
    """DOCS-63: one install gives five commands, not two."""
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    names = [*project["scripts"], *project["gui-scripts"]]
    line = next(
        x for x in read("WIREVIZ_IN_THIS_REPOSITORY.md").splitlines() if "One install gives" in x
    )
    for name in names:
        assert f"`{name}`" in line, name


def test_the_family_group_page_tells_the_families_of_parts_json_apart() -> None:
    """DOCS-62: the contact rating falls back to the families of parts.json."""
    text = read("FAMILY_GROUPS.md")
    assert "The `families` of `parts.json` are something else" in text
    assert "else the connector `part_id`), else of a matching entry of `families`" in text
