# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The code side of the documentation audit (roadmap R150, DOCS-nn of the audit report): the
behaviour that the manual promises and the code did not keep, and the texts that said something
else than the code does. The devices and harnesses are EXAMPLE data."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

from hds import cli, config, schema, types_edit
from hds.adapter import load_harness
from hds.block_harness import batch_rows, folder_kinds, next_harness_name, taken_names
from hds.blocks import FILE_NAME
from hds.config import RULE_IDS, ConfigError, check_file
from hds.drc import RULES, release_check, run_drc
from hds.meta import MetaError, meta_from_text
from hds.reqs import RequirementsError, load_requirements
from hds.tool_import import merge_sidecar
from hds.vocabulary import Types
from hds.yaml_writer import HarnessDoc

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"

needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="Git is not installed")


def _harness(tmp_path: Path, meta: str | None = None, name: str = "h") -> Path:
    yml = tmp_path / f"{name}.yml"
    shutil.copy(FIXTURES / "bench.yml", yml)
    if meta is not None:
        (tmp_path / f"{name}.meta.yaml").write_text(meta, encoding="utf-8")
    return yml


# ---- DOCS-04 (D2): pin key 1 and "1" ----------------------------------------------------------
def test_a_pin_key_written_as_number_and_as_text_is_refused() -> None:
    text = 'pins:\n  J1:\n    1:\n      level: 28V\n    "1":\n      role: power\n'
    with pytest.raises(MetaError) as exc:
        meta_from_text(Path("h.meta.yaml"), text)
    assert str(exc.value) == (
        "h.meta.yaml, line 5, column 5: pins.J1.1: the pin 1 is written twice in pins.J1 (as 1 "
        'on line 3 and as "1"; the keys are text, so both name the pin 1). Keep one of the two '
        "keys and put all fields of the pin under it."
    )


@pytest.mark.parametrize(
    ("text", "start"),
    [
        ('wires:\n  W1:\n    1: {part_id: A}\n    "1": {part_id: B}\n', "wires.W1.1: the wire 1"),
        ('connectors:\n  1: {depth_mm: 2}\n  "1": {depth_mm: 3}\n', "connectors.1: the connector"),
        ('pins:\n  1: {}\n  "1": {}\n', "pins.1: the connector 1"),
        ('wires:\n  1: {}\n  "1": {}\n', "wires.1: the cable 1"),
    ],
)
def test_every_mapping_of_names_refuses_a_name_twice(text: str, start: str) -> None:
    with pytest.raises(MetaError, match="is written twice") as exc:
        meta_from_text(Path("h.meta.yaml"), text)
    assert start in str(exc.value)


def test_the_drc_names_the_key_written_twice(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    yml = _harness(
        tmp_path, 'pins:\n  J1:\n    1:\n      level: 28V\n    "1":\n      role: power\n'
    )
    assert cli.main(["drc", str(yml), "--config", "none"]) != 0
    assert "pins.J1.1: the pin 1 is written twice" in capsys.readouterr().err


# ---- DOCS-51 (D4): icd_order with a pin the connector does not have ---------------------------
def test_an_icd_order_with_a_pin_the_connector_lacks_is_refused(tmp_path: Path) -> None:
    yml = _harness(tmp_path, "connectors:\n  J1:\n    icd_order: [4, 99]\n")
    with pytest.raises(MetaError) as exc:
        load_harness(yml)
    assert str(exc.value) == (
        "h.meta.yaml, line 3, column 20: connectors.J1.icd_order[1]: connector J1 has no pin 99 "
        "in h.yml. Name only pins of the connector in icd_order, or add the pin to the .yml."
    )


def test_a_rename_or_removal_of_a_pin_keeps_the_icd_order(tmp_path: Path) -> None:
    yml = _harness(tmp_path, "connectors:\n  J1:\n    icd_order: [4, 3, 2, 1]\n")
    doc = HarnessDoc.load(yml)
    doc.rename_pin("J1", "4", "40")
    assert doc.meta.connector("J1").icd_order == ("40", "3", "2", "1")
    doc.add_pin("J1", "9")
    doc.remove_pin("J1", "9")
    doc.remove_pin("J1", "40", with_wires=True)
    assert doc.meta.connector("J1").icd_order == ("3", "2", "1")
    doc.save(yml)
    assert load_harness(yml).meta.connector("J1").icd_order == ("3", "2", "1")


def test_a_reimport_drops_an_icd_order_whose_pins_are_gone(tmp_path: Path) -> None:
    yml = _harness(tmp_path, "connectors:\n  J1:\n    icd_order: [4, 3]\n")
    old = load_harness(yml).meta
    merged, _kept, _replaced, dropped = merge_sidecar(old, type(old)(), {"J1": {"1", "2", "3"}}, {})
    assert merged.connector("J1").icd_order is None
    assert "connectors.J1.icd_order: connector J1 has no longer all its pins" in dropped


# ---- DOCS-52, DOCS-53: the pigtail messages and schema ---------------------------------------
def test_the_pigtail_length_message_quotes_no_value() -> None:
    with pytest.raises(MetaError) as exc:
        meta_from_text(Path("h.meta.yaml"), 'connectors:\n  J1:\n    pigtail_length: "150"\n')
    assert "'150'" not in str(exc.value) and "150 mm or 18 in (mm, cm, m, in)." in str(exc.value)
    with pytest.raises(MetaError, match=r"\(mm, cm, m, in\), not a number\."):
        meta_from_text(Path("h.meta.yaml"), "connectors:\n  J1:\n    pigtail_length: 150\n")


def test_the_schema_describes_the_pigtail_as_a_colour_code() -> None:
    meta = schema.meta_schema()
    connector = meta["properties"]["connectors"]["additionalProperties"]["properties"]
    text = json.dumps(connector["pigtail"])
    assert "The pigtail colour code of the leads" in text and "termination" not in text


# ---- DOCS-05 (D3): release_blockers names only rules -------------------------------------------
def test_the_rule_ids_of_the_config_are_the_rules() -> None:
    assert set(RULE_IDS) == {r.id for r in RULES}


def test_a_misspelt_release_blocker_names_the_closest_rule() -> None:
    with pytest.raises(ConfigError) as exc:
        check_file("plan", {"placeholder": False, "release_blockers": ["part-generc"]})
    assert str(exc.value) == (
        "plan.json: release_blockers[0]: there is no rule part-generc; did you mean "
        "part-generic? Write the rule ID as the rule report shows it."
    )


def test_an_unknown_release_blocker_lists_the_rules() -> None:
    with pytest.raises(ConfigError) as exc:
        check_file("plan", {"placeholder": False, "release_blockers": ["part-generic", "zzzz"]})
    text = str(exc.value)
    assert text.startswith(
        "plan.json: release_blockers[1]: there is no rule zzzz. Write a rule ID as the rule "
        "report shows it: bom-text-markup, box-connector-shared, "
    )
    assert text.endswith(", wireviz-warning, yaml-reads-as.")
    check_file("plan", {"placeholder": False, "release_blockers": ["part-generic"]})


def test_config_refuses_an_unknown_release_blocker_on_set_and_warns_on_read(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Review list entry 1 of 6.38.0 (Burki: "yes", a warning): a misspelt release blocker is
    refused where it is typed, but a file that holds one still opens; the folder check, the
    rule report and the release check warn about it, and it blocks nothing. Fails before: the
    read stopped drc, plan and export of the whole project."""
    folder = tmp_path / "cfg"
    folder.mkdir()
    (folder / "plan.json").write_text('{"placeholder": false}', encoding="utf-8")
    code = cli.main(["config", str(folder), "--set", "plan.release_blockers", '["part-generc"]'])
    assert code != 0
    assert "did you mean part-generic?" in capsys.readouterr().err
    (folder / "plan.json").write_text(
        '{"placeholder": false, "release_blockers": ["part-generc", "wire-colour"]}',
        encoding="utf-8",
    )
    cfg = config.load_config(folder)  # opens
    assert config.release_blockers(cfg) == ("wire-colour",)  # the misspelt one blocks nothing
    (warning,) = config.release_blocker_problems(cfg)
    assert warning.startswith(
        "config/plan.json: release_blockers[0]: there is no rule part-generc; did you mean "
        "part-generic?"
    )
    assert warning.endswith("This entry blocks nothing until it is corrected.")
    assert cli.main(["config", str(folder)]) == 0
    assert f"warning: {warning}" in capsys.readouterr().out
    # another key of the file can still be set
    assert cli.main(["config", str(folder), "--set", "plan.pdf_min_text_mm", "2"]) == 0


def test_a_misspelt_release_blocker_is_a_warning_of_drc_and_the_release_check(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    shutil.copy(FIXTURES / "bench.yml", tmp_path / "bench.yml")
    shutil.copy(FIXTURES / "bench.meta.yaml", tmp_path / "bench.meta.yaml")
    folder = tmp_path / "config"
    folder.mkdir()
    (folder / "plan.json").write_text(
        '{"placeholder": false, "release_blockers": ["part-generc"]}', encoding="utf-8"
    )
    view = load_harness(tmp_path / "bench.yml", config_dir=folder)
    report = run_drc(view)
    (line,) = [n for n in report.not_checked if n.rule_id == "release-blockers"]
    assert "there is no rule part-generc" in line.reason
    rc = release_check(view, report)
    assert rc.warnings == [line.reason]
    assert rc.to_dict()["warnings"] == [line.reason]
    assert f"  WARNING {line.reason}" in rc.to_text()
    assert all(b.rule_id != "part-generic" for b in rc.blockers)
    cli.main(["drc", str(tmp_path / "bench.yml"), "--release"])
    out = capsys.readouterr().out
    assert "Warnings (they block nothing):" in out and "part-generc" in out


def test_the_schema_of_release_blockers_lists_the_rules() -> None:
    plan = schema.config_schema("plan")
    assert {"enum": list(RULE_IDS)} in [
        x.get("items") for x in plan["properties"]["release_blockers"]["anyOf"]
    ]


# ---- DOCS-61 (D5): one finding per WireViz warning ---------------------------------------------
def _with_unused(tmp_path: Path, names: list[str]) -> Path:
    data = yaml.safe_load((FIXTURES / "bench.yml").read_text(encoding="utf-8"))
    for n in names:
        data["connectors"][n] = {"type": "EXAMPLE", "pins": [1]}
    yml = tmp_path / "u.yml"
    yml.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return yml


def test_a_template_that_no_connection_set_uses_is_one_finding_on_it(tmp_path: Path) -> None:
    view = load_harness(_with_unused(tmp_path, ["J9"]))
    found = [f for f in run_drc(view).findings if f.rule_id == "wireviz-warning"]
    assert [(f.target, f.message) for f in found] == [
        ("J9", "WireViz: The following components are not referenced in any connection set: J9")
    ]
    assert "a connection set for each connector and cable" in found[0].fix


def test_a_warning_that_names_several_templates_is_one_finding_on_the_harness(
    tmp_path: Path,
) -> None:
    view = load_harness(_with_unused(tmp_path, ["J9", "J8"]))
    found = [f for f in run_drc(view).findings if f.rule_id == "wireviz-warning"]
    assert [f.target for f in found] == ["u"]
    assert found[0].message.endswith("not referenced in any connection set: J9, J8")


# ---- DOCS-06 (D1): --mark-changes writes its own file name -------------------------------------
PLAN = """\
format: 1
title: Marks test (EXAMPLE)
blocks:
  OBC: {type: flight, models: [FM]}
  PCDU: {type: flight, models: [FM]}
interfaces:
- {id: IF-1, from: PCDU, to: OBC, name: 28 V power, type: power}
"""


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=EXAMPLE", "-c", "user.email=example@example.invalid", *args],
        cwd=repo,
        check=True,
        capture_output=True,
    )


@needs_git
def test_mark_changes_keeps_the_plain_picture(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = tmp_path / "project"
    folder.mkdir()
    (folder / FILE_NAME).write_text(PLAN, encoding="utf-8")
    _git(folder, "init", "-q")
    _git(folder, "add", ".")
    _git(folder, "commit", "-q", "-m", "baseline")
    _git(folder, "tag", "v1")
    (folder / FILE_NAME).write_text(PLAN.replace("28 V power", "28 V main"), encoding="utf-8")
    assert cli.main(["blocks", "export", str(folder), "--svg"]) == 0
    plain = (folder / "system.blocks.svg").read_bytes()
    assert (
        cli.main(["blocks", "export", str(folder), "--svg", "--pdf", "--mark-changes", "v1"]) == 0
    )
    out = capsys.readouterr().out
    assert "system.blocks.changes-since-v1.svg" in out
    assert (folder / "system.blocks.svg").read_bytes() == plain
    assert b"Outlined" in (folder / "system.blocks.changes-since-v1.svg").read_bytes()
    assert (folder / "system.blocks.changes-since-v1.pdf").is_file()
    assert not (folder / "system.blocks.pdf").exists()


def test_blocks_export_help_names_the_file_of_mark_changes_and_changed_rev(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("COLUMNS", "1000")  # argparse breaks lines at a hyphen
    assert cli.main(["blocks", "export", "--help"]) == 0
    text = " ".join(capsys.readouterr().out.split())
    assert "system.blocks.changes-since-REV.svg" in text  # DOCS-06
    assert "req:ID, changed:REV, kind:KIND" in text  # DOCS-45, R156
    assert "or boundary:NAME" in text  # R170


# ---- DOCS-44, DOCS-46, DOCS-31: texts of the command line ------------------------------------
def test_drc_help_gives_the_default_of_outputs(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["drc", "--help"]) == 0
    text = " ".join(capsys.readouterr().out.split())
    assert "(default: for each harness, the folder of its last export)" in text
    assert "outputs (default: DIR)" not in text


def test_new_harness_without_ids_names_the_mistake(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / FILE_NAME).write_text(PLAN, encoding="utf-8")
    assert cli.main(["blocks", "new-harness", str(tmp_path)]) == 2
    err = capsys.readouterr().err
    assert "give the interface ids (IF-1 IF-2 ...) or --not-built (one of them)." in err
    assert "not both" not in err
    assert cli.main(["blocks", "new-harness", "IF-1", str(tmp_path), "--not-built"]) == 2
    assert "not both" in capsys.readouterr().err


def test_a_dry_run_of_types_says_the_file_would_be_written() -> None:
    plan = types_edit.Plan(Types())
    plan.lines.append("config/types.json: written")
    assert list(types_edit.lines_of(plan)) == ["config/types.json: written"]
    assert list(types_edit.lines_of(plan, dry_run=True)) == ["config/types.json: would be written"]


# ---- DOCS-40: the message names the real config folder ----------------------------------------
def test_a_requirements_message_names_its_own_config_folder(tmp_path: Path) -> None:
    folder = tmp_path / "rq"
    folder.mkdir()
    (folder / "requirements.csv").write_text("id\nREQ-1\nREQ-1\n", encoding="utf-8")
    with pytest.raises(RequirementsError) as exc:
        load_requirements(folder)
    assert str(exc.value) == "rq/requirements.csv, line 3: the requirement ID is in the file twice."
    (folder / "requirements.csv").write_bytes(b"id\n\xff\n")
    with pytest.raises(RequirementsError, match=r"^rq/requirements.csv, line 2: .* not UTF-8"):
        load_requirements(folder)


# ---- DOCS-66: one rule for the next free harness name ----------------------------------------
def test_the_next_harness_name_follows_the_series_of_its_kind(tmp_path: Path) -> None:
    for name, kind in (("W101", "Flatsat"), ("W102", "Flatsat"), ("W201", "Bench")):
        shutil.copy(FIXTURES / "bench.yml", tmp_path / f"{name}.yml")
        (tmp_path / f"{name}.meta.yaml").write_text(f"harness:\n  kind: {kind}\n", encoding="utf-8")
    (tmp_path / "W103.meta.yaml").write_text("harness:\n  kind: Flatsat\n", encoding="utf-8")
    names = folder_kinds(tmp_path)
    assert names == {"W101": "Flatsat", "W102": "Flatsat", "W201": "Bench"}
    taken = taken_names(tmp_path)
    assert next_harness_name(names, "Flatsat", taken) == "W104"  # W103 has a sidecar
    assert next_harness_name(names, "Bench", taken) == "W202"
    assert next_harness_name(names, "FM", taken) == "W202"  # no FM harness: the whole folder
    assert next_harness_name(names, None, taken) == "W202"


def test_new_harnesses_uses_the_same_rule(tmp_path: Path) -> None:
    from hds.blocks import load_blocks

    (tmp_path / FILE_NAME).write_text(PLAN, encoding="utf-8")
    names = {"W101": "FM", "W201": "EM"}
    rows = batch_rows(load_blocks(tmp_path / FILE_NAME), None, names, set(), model="FM")
    assert [r.name for r in rows] == [next_harness_name(names, "FM", set())] == ["W102"]
