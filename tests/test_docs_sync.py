# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The documents match the code: each CLI command and option is in `docs/CLI.md`, each sidecar
field and config key in `docs/META_FORMAT.md`, each rule and requirement ID in
`docs/ECSS_RULES.md`. The examples in the documents are valid. The upstream WireViz README in the
root `README.md` is unchanged, and no document points to the removed standalone folder."""

from __future__ import annotations

import argparse
import codecs
import dataclasses
import json
import re
from pathlib import Path

import pytest
import yaml

from hds import cli, config, meta
from hds.adapter import parse_harness, view_of
from hds.drc import ANALYSES, RULES, run_drc
from hds.drc.context import ASSESSMENT_IDS, CHECKS
from hds.drc.parts import FIELDS as PART_FIELDS
from hds.drc.parts import RATING_KEYS

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
README = ROOT / "README.md"
MARKER = "\n# Original WireViz README\n"
BEGIN, END = "<!-- BEGIN UPSTREAM README -->\n", "<!-- END UPSTREAM README -->"
# The removed standalone folder, and the branch that holds it now.
OLD_FOLDER, ARCHIVE_BRANCH = "HarnessDesignStudio", "archive/standalone-hds-5.3"

# The documents of hds (the WireViz documents stay as upstream wrote them).
HDS_DOCS = (
    DOCS / "GETTING_STARTED.md",
    DOCS / "CLI.md",
    DOCS / "META_FORMAT.md",
    DOCS / "BLOCKS_FORMAT.md",
    DOCS / "ECSS_RULES.md",
    DOCS / "INDEX.md",
    DOCS / "WIREVIZ_IN_THIS_REPOSITORY.md",
    DOCS / "EXAMPLES.md",
    DOCS / "FAMILY_GROUPS.md",
    DOCS / "TRACEABILITY.md",
    DOCS / "COMPONENTS.md",
    ROOT / "CHANGELOG.md",
    ROOT / "CONTRIBUTING.md",
    ROOT / ".github" / "SECURITY.md",
    ROOT / ".github" / "SUPPORT.md",
    ROOT / ".github" / "pull_request_template.md",
)

LINK = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)\)")
FENCE = re.compile(r"^```(\w*)\n(.*?)^```", re.MULTILINE | re.DOTALL)


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def readme_head() -> str:
    """The hds part of the root README: the text above the WireViz marker."""
    text = read(README)
    assert MARKER in text, "README.md has lost the line '# Original WireViz README'"
    return text.split(MARKER, 1)[0]


def outside_fences(text: str) -> list[str]:
    lines, fenced = [], False
    for line in text.splitlines():
        if line.startswith("```"):
            fenced = not fenced
            continue
        if not fenced:
            lines.append(line)
    return lines


def section(text: str, heading: str) -> str:
    """The text under `heading` (a full heading line) up to the next heading of the same level or
    higher. Fails when the heading is not there exactly once."""
    lines = text.splitlines()
    hits = [i for i, line in enumerate(lines) if line == heading]
    assert len(hits) == 1, f"heading {heading!r} is there {len(hits)} times"
    level = len(heading) - len(heading.lstrip("#"))
    out, fenced = [], False
    for line in lines[hits[0] + 1 :]:
        if line.startswith("```"):
            fenced = not fenced
        elif not fenced and re.match(rf"#{{1,{level}}} ", line):
            break
        out.append(line)
    return "\n".join(out)


def row(text: str, key: str) -> list[str]:
    """The cells of the one table row whose first cell is `key` in backticks."""
    rows = [line for line in text.splitlines() if line.startswith(f"| `{key}` |")]
    assert len(rows) == 1, f"the table has {len(rows)} rows for {key!r}"
    return [c.strip() for c in rows[0].strip().strip("|").split("|")]


def first_cells(text: str) -> set[str]:
    """The keys in backticks in the first cell of each table row of `text`."""
    return set(re.findall(r"^\| `([^`]+)` \|", text, re.MULTILINE))


def slug(heading: str) -> str:
    """The anchor that GitHub makes for a heading."""
    text = re.sub(r"[^\w\- ]", "", heading.strip().lower())
    return text.replace(" ", "-")


def anchors(path: Path) -> set[str]:
    out: set[str] = set()
    for line in outside_fences(read(path)):
        m = re.match(r"#{1,6} (.+)", line)
        if m:
            base = slug(m.group(1))
            name, n = base, 0
            while name in out:
                n += 1
                name = f"{base}-{n}"
            out.add(name)
    return out


# ---- the command line ---------------------------------------------------------------------------


def subcommands() -> dict[str, argparse.ArgumentParser]:
    parser = cli.build_parser()
    action = next(a for a in parser._actions if isinstance(a, argparse._SubParsersAction))
    return dict(action.choices)


CLI_MD = DOCS / "CLI.md"


def test_cli_doc_has_a_section_for_each_command() -> None:
    text = read(CLI_MD)
    commands = subcommands()
    assert commands, "the parser has no subcommands"
    documented = set(re.findall(r"^## harness-design-studio (\S+)$", text, re.MULTILINE))
    assert documented == set(commands)


@pytest.mark.parametrize("name", sorted(subcommands()))
def test_cli_doc_names_each_option_and_argument(name: str) -> None:
    part = section(read(CLI_MD), f"## harness-design-studio {name}")
    shared = section(read(CLI_MD), "## Options that many commands share")
    for action in subcommands()[name]._actions:
        if isinstance(action, argparse._HelpAction):
            continue
        if action.option_strings:
            for opt in action.option_strings:
                assert re.search(rf"`{re.escape(opt)}[` ]", part), (
                    f"harness-design-studio {name}: {opt} is missing"
                )
                if opt in ("--meta", "--config"):
                    assert re.search(rf"\| `{re.escape(opt)} [A-Z]+` \|", shared)
        else:
            assert f"`{action.dest}`" in part, (
                f"harness-design-studio {name}: argument {action.dest} is missing"
            )


def test_cli_doc_top_options_and_exit_codes() -> None:
    text = read(CLI_MD)
    assert "`harness-design-studio --version`" in text and "`harness-design-studio --help`" in text
    codes = section(text, "## Exit codes")
    assert (cli.OK, cli.FAIL, cli.USAGE) == (0, 1, 2)
    for code in (cli.OK, cli.FAIL, cli.USAGE):
        assert f"| `{code}` |" in codes


def test_cli_doc_render_formats_and_profiles() -> None:
    text = read(CLI_MD)
    render = section(text, "## harness-design-studio render")
    assert f"`{','.join(cli.DEFAULT_FORMATS)}`" in render
    for fmt, suffix in cli.RENDER_FORMATS.items():
        assert f"| `{fmt}` | `<stem>{suffix}`" in render
    export = section(text, "## harness-design-studio export")
    for suffix in (".svg", ".png", ".html", ".bom.tsv", ".ods", ".drc.txt", ".drc.json"):
        assert f"`<stem>{suffix}`" in export
    for name in config.PROFILES:
        assert f"`{name}`" in section(text, "## harness-design-studio config")
    for name in config.CONFIG_FILES:
        assert f"`{name}.json`" in section(text, "## harness-design-studio config")
    for key in RATING_KEYS:
        assert f"`{key}`" in section(text, "## harness-design-studio import-parts")


# ---- the sidecar and the config folder ----------------------------------------------------------

META_MD = DOCS / "META_FORMAT.md"
RECORDS = {
    "### connectors": meta.ConnectorMeta,
    "### pins": meta.PinMeta,
    "### wires": meta.WireMeta,
    "### waivers": meta.Waiver,
    "### layout": meta.Point,
}


def test_meta_doc_lists_each_top_key() -> None:
    top = section(read(META_MD), "## The sidecar file")
    assert first_cells(top) >= set(meta.TOP_KEYS)
    for key in meta.TOP_KEYS:
        assert f"### {key}" in top


@pytest.mark.parametrize("heading", sorted(RECORDS))
def test_meta_doc_lists_each_field_of_a_record(heading: str) -> None:
    part = section(read(META_MD), heading)
    names = {f.name for f in dataclasses.fields(RECORDS[heading])}
    assert first_cells(part) == names, f"{heading}: the table does not match the dataclass"


def test_meta_doc_lists_the_allowed_choices() -> None:
    text = read(META_MD)
    for key, choices in (
        ("direction", meta.DIRECTIONS),
        ("length_to", meta.LENGTH_TO),
        ("termination", meta.TERMINATIONS),
    ):
        part = section(text, "### pins" if key != "length_to" else "### connectors")
        cells = row(part, key)
        for choice in choices:
            assert f"`{choice}`" in cells[2], f"{key}: {choice} is missing"


def test_meta_doc_lists_each_config_file_and_key() -> None:
    text = read(META_MD)
    folder = section(text, "## The config folder")
    assert '`"placeholder": true`' in folder
    assert "`_sources`" in folder
    for name in config.CONFIG_FILES:
        assert f"### {name}.json" in folder
    wanted: dict[str, set[str]] = {name: set() for name in config.CONFIG_FILES}
    for file, key in CHECKS:
        wanted[file].add(key)
    for settings in config.PROFILE_SETTINGS.values():
        for s in settings:
            wanted[s.file].add(s.key)
    for file in ("derating", "emc", "segregation"):
        documented = first_cells(section(text, f"### {file}.json"))
        assert documented == wanted[file], f"{file}.json: the table does not match the code"
    parts = section(text, "### parts.json")
    assert first_cells(parts) >= {*PART_FIELDS, "unverified", "ratings"}
    for key in RATING_KEYS:
        assert f"`{key}`" in row(parts, "ratings")[2]


def yaml_blocks(path: Path) -> list[object]:
    return [yaml.safe_load(m.group(2)) for m in FENCE.finditer(read(path)) if m.group(1) == "yaml"]


def json_blocks(path: Path) -> list[object]:
    return [json.loads(m.group(2)) for m in FENCE.finditer(read(path)) if m.group(1) == "json"]


@pytest.mark.parametrize("path", [META_MD, DOCS / "GETTING_STARTED.md"], ids=lambda p: p.name)
def test_doc_examples_are_valid(path: Path) -> None:
    """Each YAML example is a valid sidecar or a WireViz harness; each JSON example is a config
    object. Each example is marked EXAMPLE."""
    rule_ids = {r.id for r in RULES}
    blocks = yaml_blocks(path)
    assert blocks
    for data in blocks:
        assert isinstance(data, dict)
        if set(data) <= set(meta.TOP_KEYS):
            m = meta.Meta.from_dict(data)
            assert {w.rule_id for w in m.waivers} <= rule_ids
        else:
            parse_harness(data)
        assert "EXAMPLE" in yaml.safe_dump(data) or "EXAMPLE" in read(path)
    for data in json_blocks(path):
        assert isinstance(data, dict) and isinstance(data.get("placeholder"), bool)


def test_getting_started_waiver_example_works() -> None:
    """The harness and the waiver of the guide give the warning and the waived finding that the
    guide shows."""
    harness, sidecar = [b for b in yaml_blocks(DOCS / "GETTING_STARTED.md") if isinstance(b, dict)]
    assert isinstance(harness, dict) and isinstance(sidecar, dict)
    before = run_drc(view_of(harness))
    hit = [f for f in before.findings if (f.rule_id, f.target) == ("pair-untwisted", "W1:1+W1:2")]
    assert len(hit) == 1 and hit[0].severity == "warning"
    line = f"WARNING pair-untwisted W1:1+W1:2: {hit[0].message}"
    assert line in read(DOCS / "GETTING_STARTED.md")
    after = run_drc(view_of(harness, meta.Meta.from_dict(sidecar)))
    assert [(f.rule_id, f.target) for f in after.waived] == [("pair-untwisted", "W1:1+W1:2")]
    assert not after.ignored_waivers


# ---- the rules ----------------------------------------------------------------------------------

RULES_MD = DOCS / "ECSS_RULES.md"


def test_rules_doc_lists_each_rule_with_its_requirements() -> None:
    table = section(read(RULES_MD), "## The rules")
    assert first_cells(table) == {r.id for r in RULES}
    for r in RULES:
        cells = row(table, r.id)
        assert len(cells) == 6, f"{r.id}: the row has {len(cells)} cells"
        if r.requirements:
            for req in r.requirements:
                assert req in cells[1], f"{r.id}: {req} is missing"
        else:
            assert cells[1] == "—"
        assert cells[2].startswith(r.severity), f"{r.id}: the severity is {r.severity}"
        if r.severity == "warning":
            assert cells[5] == "yes"
        else:
            assert cells[5] in ("no", "only the warning")


def test_rules_doc_gives_how_to_fix_each_rule() -> None:
    table = section(read(RULES_MD), "## How to fix a finding")
    assert first_cells(table) == {r.id for r in RULES}
    for r in RULES:
        assert row(table, r.id)[1] == r.fix, f"{r.id}: the text is not the text of the rule"


def test_rules_doc_lists_the_allowed_requirement_ids_and_the_rules_without_one() -> None:
    part = section(read(RULES_MD), "## Requirement IDs of the rules")
    listed = re.findall(r"^- `([^`]+)`$", part, re.MULTILINE)
    assert listed == list(ASSESSMENT_IDS)
    without = section(read(RULES_MD), "### Rules without a requirement ID")
    assert first_cells(without) == {r.id for r in RULES if not r.requirements}
    for r in RULES:
        if not r.requirements:
            assert row(without, r.id)[1] == r.basis, f"{r.id}: the reason is not the rule's"


def test_rules_doc_lists_each_analysis() -> None:
    table = section(read(RULES_MD), "## Checks that are never done by the tool")
    assert first_cells(table) == {a.rule_id for a in ANALYSES}
    for a in ANALYSES:
        cells = row(table, a.rule_id)
        for req in a.requirement.split(", "):
            assert req in cells[1]


def test_rules_doc_lists_the_profile() -> None:
    whole = section(read(RULES_MD), "## The opt-in profile")
    for name, settings in config.PROFILE_SETTINGS.items():
        assert f"`{name}`" in whole
        part = whole.split(f"### `{name}`\n", 1)[1].split("\n### ", 1)[0]
        table = {
            cells[1].strip("`"): cells
            for line in part.splitlines()
            if line.startswith("| `")
            and len(cells := [c.strip() for c in line.strip().strip("|").split("|")]) == 5
        }
        assert set(table) == {s.key for s in settings}
        for s in settings:
            cells = table[s.key]
            assert cells[0] == f"`{s.file}.json`" and s.source in cells[3]
            if isinstance(s.value, (int, float)):
                assert cells[2] == f"{s.value:g}", f"{s.key}: the value is {s.value}"
            elif s.key == "partial_load_factor":
                for k, v in s.value.items():  # type: ignore[attr-defined]
                    assert f"`{k}`: {v:g}" in cells[2]
            elif s.key.startswith("families."):  # a family: its patterns and ratings
                assert isinstance(s.value, dict)
                assert json.dumps(s.value["match"]) in cells[2]
                for k, v in s.value["ratings"].items():
                    assert f"`{k}`: {v:g}" in cells[2]
    k_rows = [line for line in whole.splitlines() if line.startswith(("| Wires |", "| K |"))]
    counts, factors = ([c.strip() for c in line.strip("|").split("|")][1:] for line in k_rows)
    assert counts == list(config.BUNDLE_K)
    assert factors == [f"{v:g}" for v in config.BUNDLE_K.values()]


# ---- the README ---------------------------------------------------------------------------------


def _relative(target: str) -> bool:
    return not re.match(r"[a-z]+:|#", target)


def _as_upstream(line: str) -> str:
    """A line of the embedded README as the upstream file writes it: one `#` less on a heading,
    and links relative to `docs/` again."""

    def fix(m: re.Match[str]) -> str:
        target = m.group(2)
        if _relative(target):
            target = target[5:] if target.startswith("docs/") else f"../{target}"
        return f"{m.group(1)}({target})"

    line = re.sub(r"(!?\[[^\]]*\])\(([^)\s]+)\)", fix, line)
    return line[1:] if line.startswith("##") else line


def test_readme_keeps_the_upstream_wireviz_readme() -> None:
    text = read(README)
    assert MARKER in text
    after = text.split(MARKER, 1)[1]
    assert BEGIN in after and END in after
    embedded = after.split(BEGIN, 1)[1].split(END, 1)[0]
    upstream = read(DOCS / "upstream" / "README.upstream.md")
    assert upstream == read(DOCS / "README.md"), "docs/README.md is the upstream file, unchanged"
    got = [_as_upstream(line).rstrip() for line in embedded.splitlines() if line.strip()]
    want = [line.rstrip() for line in upstream.splitlines() if line.strip()]
    assert got == want


def test_readme_head_describes_hds_and_links_the_docs() -> None:
    head = readme_head()
    for words in (
        "wireviz.parse()",
        "harness-design-studio-gui",
        "harness-design-studio gui",
        "`hds`",
        ".meta.yaml",
        "GPL-3.0",
        "never invents",
    ):
        assert words in head, f"README.md: {words!r} is missing"
    for doc in ("GETTING_STARTED.md", "CLI.md", "META_FORMAT.md", "ECSS_RULES.md"):
        assert f"(docs/{doc})" in head


def test_getting_started_tells_package_users_not_to_install_again() -> None:
    """AUD-74: the guide (a PDF in each package) does not tell every user to pip-install: the
    first step tells a package install from a source install, and Part B does not repeat the
    Workbench sections of Part A."""
    guide = read(DOCS / "GETTING_STARTED.md")
    start = section(guide, "## Before you start")
    assert "From a release package" in start and "nothing more to install" in start
    assert "From the source or the wheel" in start
    assert start.index("From a release package") < start.index("pip install")
    part_a, part_b = guide.split("## Part B: the command line", 1)
    workbench = {h for h in re.findall(r"^### (.+)$", part_a, flags=re.MULTILINE)}
    repeated = [h for h in re.findall(r"^### (.+)$", part_b, flags=re.MULTILINE) if h in workbench]
    assert repeated == ["Check the rules", "Export"], repeated  # the CLI steps of the same task


def test_getting_started_pins_text_matches_the_parser() -> None:
    """AUD-09: each Pins range that the guide calls refused is refused by `parse_pins`, each one
    it calls accepted is accepted, and the guide no longer says that an empty field is allowed."""
    from hds.pins import PinSpecError, parse_pins

    guide = read(DOCS / "GETTING_STARTED.md")
    para = next(p for p in guide.split("\n\n") if p.startswith("The field **Pins** accepts"))
    accepted = para.split("The field must not be empty.")[0]
    refused = para.split("The dialog refuses", 1)[1].split("A word that", 1)[0]
    for item in re.findall(r"`([^`]+)`", accepted):
        assert parse_pins(item)[0], item
    for item in re.findall(r"`([^`]+)`", refused):
        with pytest.raises(PinSpecError):
            parse_pins(item)
    with pytest.raises(PinSpecError):
        parse_pins("")
    assert "An empty field means" not in guide


def test_readme_names_the_install_traps() -> None:
    """AUD-47, AUD-66, AUD-68, AUD-75: the README tells about the unsigned Windows programs, the
    PyPI `wireviz` clash and Python 3.11 for development, and marks the upstream install text."""
    head = readme_head()
    install = section(head, "## Install")
    for words in ("not signed", "SmartScreen", "SHA256SUMS", "PyPI package `wireviz`", "3.11"):
        assert words in install, words
    intro = read(README).split(MARKER, 1)[1].split(BEGIN, 1)[0]
    assert "pip3 install wireviz" in intro and "(#install)" in intro
    assert not (ROOT / "requirements.txt").exists(), "pyproject.toml is the only dependency list"


# The files that tell a user or a contributor which Python the program needs (R-BLD-20).
PYTHON_TEXTS = (
    README,
    ROOT / "CONTRIBUTING.md",
    DOCS / "GETTING_STARTED.md",
    ROOT / "CLAUDE.md",
    ROOT / "tools" / "build_pdfs.py",
    ROOT / ".github" / "workflows" / "release.yml",
    ROOT / ".github" / "workflows" / "release-check.yml",
)


@pytest.mark.parametrize("path", PYTHON_TEXTS, ids=lambda p: p.name)
def test_the_documents_name_the_lowest_python_of_the_wheel(path: Path) -> None:
    """R-BLD-20: Python 3.10 is end of life; each text names 3.11, the lowest version of
    requires-python, and none still says that the program runs on 3.10."""
    import tomllib

    project = tomllib.loads(read(ROOT / "pyproject.toml"))["project"]
    assert project["requires-python"] == ">=3.11"
    text = readme_head() if path == README else read(path)
    assert "3.11" in text, f"{path.name} does not name Python 3.11"
    assert not re.search(r"Python 3\.10|3\.10 or later|needs 3\.10|\"3\.10\"", text), (
        f"{path.name} still names Python 3.10"
    )


# ---- links, the removed folder and names --------------------------------------------------------


def _all_markdown() -> list[Path]:
    files = [*ROOT.glob("*.md"), *DOCS.rglob("*.md"), *(ROOT / ".github").rglob("*.md")]
    return sorted(set(files))


@pytest.mark.parametrize("path", [README, *HDS_DOCS], ids=lambda p: p.name)
def test_relative_links_resolve(path: Path) -> None:
    text = readme_head() if path == README else read(path)
    for line in outside_fences(text):
        for target in LINK.findall(line):
            if not _relative(target) and not target.startswith("#"):
                continue
            file, _, anchor = target.partition("#")
            dest = (path.parent / file).resolve() if file else path
            assert dest.exists(), f"{path.name}: the link {target} goes nowhere"
            if anchor and dest.suffix == ".md":
                assert anchor in anchors(dest), f"{path.name}: no heading for {target}"


def test_no_document_points_to_the_removed_folder() -> None:
    for path in _all_markdown():
        for n, line in enumerate(read(path).splitlines(), start=1):
            if OLD_FOLDER in line:
                where = f"{path.relative_to(ROOT)}:{n}"
                assert ARCHIVE_BRANCH in line, f"{where} names {OLD_FOLDER}/ without the branch"
                assert not any(OLD_FOLDER in t for t in LINK.findall(line)), f"{where} links it"


# Names that must not be in the documents (stored as ROT13 so that this file names nobody). From
# 6.1.0 the program has the names of 5.3.0 again (`harness-design-studio`), on the owner's request.
FORBIDDEN = tuple(codecs.decode(n, "rot13") for n in ("Nagubcvp", "Pynhqr"))
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")


@pytest.mark.parametrize("path", [README, *HDS_DOCS], ids=lambda p: p.name)
def test_no_forbidden_names(path: Path) -> None:
    text = readme_head() if path == README else read(path)
    for name in FORBIDDEN:
        assert name not in text, f"{path.name} names {name.strip()!r}"
    assert not EMAIL.search(text), f"{path.name} holds an e-mail address"
