# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The examples of hds (src/hds/examples, package data): each one is a pure WireViz file that
upstream WireViz parses, with a sidecar; all data is marked EXAMPLE. The rules give the result that
docs/EXAMPLES.md states (no open error), the harness plan verifies, and two exports are byte for
byte the same.
The page docs/EXAMPLES.md names every example and maps every command to a Workbench entry."""

from __future__ import annotations

import copy
import json
import re
import shutil
from pathlib import Path

import pytest
import yaml

from hds import cli, config
from hds.adapter import load_harness
from hds.drc import run_drc
from hds.ods import verify_plan, write_plan
from hds.yaml_writer import HarnessDoc
from wireviz import wireviz

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "src" / "hds" / "examples"
CONFIG = FOLDER / "config"
PAGE = ROOT / "docs" / "EXAMPLES.md"
EXAMPLES = sorted(FOLDER.glob("*.yml"))
WIREVIZ_KEYS = {
    "metadata",
    "options",
    "tweak",
    "connectors",
    "cables",
    "connections",
    "additional_bom_items",
}

# The open findings and the waived findings of each example (rule ID, target): see EXAMPLES.md.
# The review rules part-number-missing and level-missing show what the example data leaves out.
LEVELS = {("level-missing", "J1"), ("level-missing", "J2")}
NUMBERS = {("part-number-missing", "J1"), ("part-number-missing", "J2")}
EXPECTED: dict[str, tuple[set[tuple[str, str]], set[tuple[str, str]]]] = {
    "power_lead": (
        {("part-unapproved", "EX-CONN-F"), ("part-unapproved", "EX-WIRE-20"), *LEVELS},
        set(),
    ),
    "signal_pair": ({*LEVELS, *NUMBERS, ("part-number-missing", "C1")}, set()),
    "splice_ground": (
        {*LEVELS, *NUMBERS, ("part-number-missing", "W1"), ("part-number-missing", "W2")},
        set(),
    ),
    "waived_lead": (
        {*LEVELS, *NUMBERS, ("part-number-missing", "W1")},
        {("pair-untwisted", "W1:1+W1:2")},
    ),
}

needs_dot = pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz dot is missing")


def _id(p: Path) -> str:
    return p.stem


def test_the_examples_are_there() -> None:
    assert {p.stem for p in EXAMPLES} == set(EXPECTED)


@pytest.mark.parametrize("path", EXAMPLES, ids=_id)
def test_an_example_is_pure_wireviz(path: Path) -> None:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert set(data) <= WIREVIZ_KEYS
    harness = wireviz.parse(copy.deepcopy(data), return_types="harness")  # upstream, no hds
    assert harness.connectors and harness.cables


@pytest.mark.parametrize("path", EXAMPLES, ids=_id)
def test_an_example_and_its_sidecar_are_marked_example(path: Path) -> None:
    sidecar = path.with_suffix(".meta.yaml")
    assert sidecar.is_file(), f"{path.name} has no sidecar"
    assert "EXAMPLE" in path.read_text(encoding="utf-8")
    assert "EXAMPLE" in sidecar.read_text(encoding="utf-8")
    title = yaml.safe_load(path.read_text(encoding="utf-8"))["metadata"]["title"]
    assert title.endswith("(EXAMPLE)")


@pytest.mark.parametrize("path", EXAMPLES, ids=_id)
def test_an_example_opens_in_the_editor(path: Path) -> None:
    doc = HarnessDoc.load(path)
    assert doc.connectors
    doc.check()


def test_the_config_values_come_from_the_profile_or_are_marked_example() -> None:
    """No engineering value is invented: derating.json and segregation.json hold exactly the values
    of the profile, the grounding concept says EXAMPLE, every part is unverified EXAMPLE data."""
    profile: dict[str, dict[str, object]] = {}
    for s in config.PROFILE_SETTINGS["ecss-q-st-30-11c"]:
        profile.setdefault(s.file, {})[s.key] = s.value
    for name, values in profile.items():
        data = json.loads((CONFIG / f"{name}.json").read_text(encoding="utf-8"))
        assert data["placeholder"] is False
        got = {k: v for k, v in data.items() if k not in ("placeholder", "_sources")}
        want = json.loads(json.dumps(values))  # the keys of a JSON file are text
        assert got == want, name
    emc = json.loads((CONFIG / "emc.json").read_text(encoding="utf-8"))
    assert all("EXAMPLE" in emc["_sources"][k] for k in emc if k not in ("placeholder", "_sources"))
    parts = json.loads((CONFIG / "parts.json").read_text(encoding="utf-8"))["parts"]
    assert parts
    for pid, part in parts.items():
        assert pid.startswith("EX-") and part["unverified"] is True
        assert "EXAMPLE" in part["description"] and part["manufacturer"] == "EXAMPLE"
    assert sorted(p.name for p in CONFIG.iterdir()) == sorted(
        f"{n}.json" for n in config.CONFIG_FILES if n not in config.OPTIONAL_FILES
    )


@pytest.mark.parametrize("path", EXAMPLES, ids=_id)
def test_the_rules_give_the_stated_result(path: Path) -> None:
    report = run_drc(load_harness(path, None, CONFIG))
    findings, waived = EXPECTED[path.stem]
    assert report.ok
    assert not [f for f in report.findings if f.severity == "error"]
    assert {(f.rule_id, f.target) for f in report.findings} == findings
    assert {(f.rule_id, f.target) for f in report.waived} == waived
    assert not report.ignored_waivers


@pytest.mark.parametrize("path", EXAMPLES, ids=_id)
def test_the_plan_of_an_example_verifies(path: Path, tmp_path: Path) -> None:
    view = load_harness(path, None, CONFIG)
    out = write_plan(view, tmp_path / f"{path.stem}.ods")
    assert list(verify_plan(out, view)) == []


@needs_dot
@pytest.mark.parametrize("path", EXAMPLES, ids=_id)
def test_two_exports_of_an_example_are_byte_identical(
    path: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    before = sorted(FOLDER.rglob("*"))
    outputs = []
    for name in ("a", "b"):
        out = tmp_path / name
        assert cli.main(["export", str(path), "--config", str(CONFIG), "-o", str(out)]) == 0
        outputs.append({p.name: p.read_bytes() for p in sorted(out.iterdir())})
    capsys.readouterr()
    suffixes = (".svg", ".png", ".html", ".bom.tsv", ".ods", ".drc.txt", ".drc.json")
    suffixes += (".provenance.json",)
    assert sorted(outputs[0]) == sorted(path.stem + s for s in suffixes)
    assert outputs[0] == outputs[1]
    check = ["export", "--check", str(path), "--config", str(CONFIG), "-o", str(tmp_path / "a")]
    assert cli.main(check) == 0, "export --check finds the outputs of the export not current"
    assert sorted(FOLDER.rglob("*")) == before, "an export wrote into src/hds/examples"


# ---- the page docs/EXAMPLES.md ------------------------------------------------------------------


def _section(heading: str) -> str:
    text = PAGE.read_text(encoding="utf-8")
    return text.split(f"\n{heading}\n", 1)[1].split("\n## ", 1)[0]


def _rows(heading: str) -> list[list[str]]:
    return [
        [c.strip() for c in line.strip().strip("|").split("|")]
        for line in _section(heading).splitlines()
        if line.startswith("| ") and not line.startswith("| ---")
    ][1:]


def test_the_page_names_every_example() -> None:
    names = [r[0].strip("`") for r in _rows("## The examples") if r[0].endswith(".yml`")]
    assert names == [p.name for p in EXAMPLES]


def _commands() -> list[str]:
    parser = cli.build_parser()
    sub = next(a for a in parser._actions if a.__class__.__name__ == "_SubParsersAction")
    return list(sub.choices)  # type: ignore[attr-defined]


def test_each_command_is_in_the_feature_table() -> None:
    rows = _rows("## Every command and its Workbench entry")
    assert [r[0].strip("`") for r in rows] == _commands()
    for r in rows:
        assert len(r) == 4 and r[2], r[0]
        for name in re.findall(r"`([^`]+)`", r[3]):
            assert (FOLDER / name).is_file(), f"{r[0]}: no example {name}"


def test_each_command_named_for_a_workbench_entry_exists() -> None:
    commands = set(_commands())
    for entry, cmd in _rows("## Every Workbench entry and its command"):
        assert re.fullmatch(r"\*\*[A-Z][a-z]+ > [^*]+\*\*", entry), entry
        if cmd.startswith("No command: "):
            continue
        named = re.findall(r"`([^`]+)`", cmd)
        assert named, entry
        for n in named:
            word = n.split()[0]
            assert word in commands or word == "--version", f"{entry}: {n}"
