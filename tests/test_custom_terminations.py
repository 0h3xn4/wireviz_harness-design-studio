# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Your own pin terminations and label pattern: the shipped `crimp` and `solder` are defaults,
not a closed list (`config/types.json` `terminations`, with whether each is crimped), a rename
goes through the pins of every sidecar, the rule termination-unknown warns about a name the
project does not know, and `plan.json` `label_format` may be a pattern of the team."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
import yaml
from test_ods_plan import sheets_of

from hds import schema, vocabulary
from hds.adapter import load_harness
from hds.cli import main
from hds.config import ConfigError, label_format, label_pattern_fields, load_config
from hds.drc import run_drc
from hds.meta import Meta, MetaError
from hds.ods import TO_FILL, verify_plan, write_plan
from hds.ods.plan import plan_bytes
from hds.types_edit import apply, plan_remove, plan_rename, retermination_text, uses
from hds.vocabulary import SHIPPED, TypesError, dump_types, from_dict, load_types
from hds.yaml_writer import HarnessDoc

FIX = Path(__file__).parent / "fixtures"

SIDECAR = """\
# the bench lead (EXAMPLE): pins of new terminations
connectors:
  J1: {mates_device: OBC (EXAMPLE), mates_connector: J5}
pins:
  J1:
    "1": {termination: IDC, contact_part: C-EX-01}   # insulation displacement
    "2": {termination: weld, contact_part: C-EX-01}
    "3": {termination: solder, contact_part: C-EX-02}
    "4": {termination: crmp, contact_part: C-EX-01}  # a typing mistake
"""
PARTS = {
    "placeholder": False,
    "parts": {
        "C-EX-01": {"crimp_tool": "TOOL-EX-01 (EXAMPLE)"},
        "C-EX-02": {"crimp_tool": "TOOL-EX-02 (EXAMPLE)"},
    },
}
TYPES = {
    "terminations": {
        "IDC": {"name": "insulation displacement", "crimped": False},
        "weld": {"name": "resistance weld", "crimped": False},
    }
}


@pytest.fixture
def bench(tmp_path: Path) -> Path:
    shutil.copy(FIX / "bench.yml", tmp_path / "bench.yml")
    (tmp_path / "bench.meta.yaml").write_text(SIDECAR, encoding="utf-8")
    config = tmp_path / "config"
    config.mkdir()
    (config / "parts.json").write_text(json.dumps(PARTS), encoding="utf-8")
    (config / "types.json").write_text(json.dumps(TYPES), encoding="utf-8")
    return tmp_path / "bench.yml"


def view(bench: Path):  # type: ignore[no-untyped-def]
    return load_harness(bench, None, bench.parent / "config")


def pinout(bench: Path) -> list[list[str | float]]:
    rows = sheets_of(plan_bytes(view(bench)))["Pinout"]
    start = next(i for i, r in enumerate(rows) if r and str(r[0]).startswith("J1 · "))
    out = []
    for r in rows[start + 1 :]:
        if len(r) == 1 and " · " in str(r[0]):
            break
        out.append(r)
    return out


# ---- the names ----------------------------------------------------------------------------------


def test_a_pin_may_have_a_termination_of_the_project() -> None:
    meta = Meta.from_dict({"pins": {"J1": {"1": {"termination": "IDC"}}}})
    assert meta.pin("J1", "1").termination == "IDC"
    for bad in (" IDC", "a,b", 3, ""):
        with pytest.raises(MetaError, match="pins.J1.1.termination"):
            Meta.from_dict({"pins": {"J1": {"1": {"termination": bad}}}})


def test_the_terminations_of_the_project_and_whether_they_are_crimped(bench: Path) -> None:
    types = load_types(bench.parent / "config")
    assert types.termination_keys() == ("crimp", "solder", "IDC", "weld")
    assert [types.crimped(k) for k in ("crimp", "solder", "IDC", "crmp", None)] == [
        True,
        False,
        False,
        None,
        None,
    ]
    assert SHIPPED.termination_keys() == ("crimp", "solder")
    assert from_dict({"terminations": {"IDC": {}}}).crimped("IDC") is True  # the default
    assert json.loads(dump_types(types)) == TYPES  # reads back the same
    hidden = from_dict({"terminations": {"crimp": {"hidden": True}}})
    assert hidden.offered_terminations() == ("solder",)
    assert hidden.offered_terminations(["crimp"]) == ("crimp", "solder")


@pytest.mark.parametrize(
    ("raw", "message"),
    [
        ({"terminations": {"IDC": {"crimped": "no"}}}, "terminations.IDC.crimped: give true"),
        ({"terminations": {"IDC": {"tool": "x"}}}, "terminations.IDC.tool: unknown key"),
        ({"terminations": {" IDC": {}}}, "terminations. IDC: give a name"),
    ],
)
def test_the_terminations_section_is_strict(raw: object, message: str) -> None:
    with pytest.raises(TypesError, match=message):
        from_dict(raw)


def test_the_schemas_take_a_termination_of_the_project() -> None:
    jsonschema = pytest.importorskip("jsonschema")
    types = jsonschema.Draft202012Validator(vocabulary.types_json_schema())
    assert list(types.iter_errors(TYPES)) == []
    assert list(types.iter_errors({"terminations": {"IDC": {"crimped": 1}}}))
    meta = jsonschema.Draft202012Validator(schema.meta_schema())
    assert list(meta.iter_errors({"pins": {"J1": {"1": {"termination": "IDC"}}}})) == []
    assert list(meta.iter_errors({"pins": {"J1": {"1": {"termination": " IDC"}}}}))


# ---- the plan and the rules ---------------------------------------------------------------------


def test_the_plan_gives_a_crimp_tool_only_to_a_crimped_termination(bench: Path) -> None:
    rows = pinout(bench)
    assert [r[6:9] for r in rows] == [
        ["IDC", "C-EX-01", ""],  # crimped: false in config/types.json
        ["weld", "C-EX-01", ""],
        ["solder", "C-EX-02", ""],
        ["crmp", "C-EX-01", "TOOL-EX-01 (EXAMPLE)"],  # unknown: the tool of the contact part
    ]


def test_the_plan_of_new_terminations_verifies(bench: Path, tmp_path: Path) -> None:
    v = view(bench)
    out = write_plan(v, tmp_path / "bench.ods")
    assert verify_plan(out, v) == []


def test_a_termination_the_project_does_not_know_is_a_warning(bench: Path) -> None:
    hits = [f for f in run_drc(view(bench)).findings if f.rule_id == "termination-unknown"]
    assert [(f.severity, f.target) for f in hits] == [("warning", "J1:4")]
    assert "crmp" in hits[0].message and "crimp, solder, IDC and weld" in hits[0].message
    (bench.parent / "config" / "types.json").unlink()
    hits = [f for f in run_drc(view(bench)).findings if f.rule_id == "termination-unknown"]
    assert [f.target for f in hits] == ["J1:1", "J1:2", "J1:4"]


def test_without_a_termination_the_rule_passes(tmp_path: Path) -> None:
    shutil.copy(FIX / "bench.yml", tmp_path / "bench.yml")  # no sidecar: nothing to judge
    report = run_drc(load_harness(tmp_path / "bench.yml"))
    status = {r.rule_id: r.status for r in report.rules}
    assert status["termination-unknown"] == "pass"


def test_a_joint_and_a_splice_take_a_termination_of_the_project(tmp_path: Path) -> None:
    doc = HarnessDoc()
    cid = doc.add_splice()
    doc.set_splice_termination(cid, "ultrasonic weld")
    assert doc.meta.pin(cid, "1").termination == "ultrasonic weld"
    joint = doc.add_solder_joint(2)
    assert doc.meta.pin(joint, "IN1").termination == "solder"


# ---- rename and remove carry through ------------------------------------------------------------


def test_a_rename_of_a_termination_goes_through_the_pins(bench: Path) -> None:
    folder, config = bench.parent, bench.parent / "config"
    assert uses(folder, config, "terminations", "IDC") == ["bench.meta.yaml: termination of J1:1"]
    plan = plan_rename(folder, config, "terminations", "IDC", "IDC-press")
    assert plan.lines == [
        "config/types.json: written",
        "bench.meta.yaml: termination IDC -> IDC-press (1 pin)",
    ]
    apply(plan)
    text = (folder / "bench.meta.yaml").read_text(encoding="utf-8")
    assert "# insulation displacement" in text and "# a typing mistake" in text
    assert text.count("IDC-press") == 1
    assert load_types(config).crimped("IDC-press") is False
    assert yaml.safe_load(text)["pins"]["J1"]["1"]["termination"] == "IDC-press"


def test_a_rename_of_a_typing_mistake_onto_a_shipped_name(bench: Path) -> None:
    folder, config = bench.parent, bench.parent / "config"
    apply(plan_remove(folder, config, "terminations", "weld", "crimp"))
    text = (folder / "bench.meta.yaml").read_text(encoding="utf-8")
    assert yaml.safe_load(text)["pins"]["J1"]["2"]["termination"] == "crimp"
    assert load_types(config).termination("weld") is None


def test_the_termination_rewrite_keeps_flow_and_block_style() -> None:
    text = (
        "pins:\n  J1:\n    '1': {termination: old, level: 5V}\n    '2':\n      termination: old\n"
    )
    out, n = retermination_text(text, "old", "new, with comma")
    assert n == 2
    data = yaml.safe_load(out)
    assert {p: v["termination"] for p, v in data["pins"]["J1"].items()} == {
        "1": "new, with comma",
        "2": "new, with comma",
    }
    assert data["pins"]["J1"]["1"]["level"] == "5V"


def test_the_command_adds_and_lists_terminations(
    bench: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = str(bench.parent)
    assert main(["types", "add", "terminations", "ferrule", folder, "--not-crimped"]) == 0
    assert load_types(bench.parent / "config").crimped("ferrule") is False
    capsys.readouterr()
    assert main(["types", "list", folder]) == 0
    out = capsys.readouterr().out
    assert "Pin terminations:" in out and "  ferrule: ferrule; not crimped" in out
    assert main(["types", "list", folder, "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["terminations"][0] == {
        "key": "crimp",
        "name": "crimp",
        "crimped": True,
        "shipped": True,
        "hidden": False,
    }
    assert main(["types", "add", "models", "PFM", folder, "--not-crimped"]) == 2


# ---- the label pattern of the team --------------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "fields"),
    [
        ("{harness}-{device}/{connector}", ("harness", "device", "connector")),
        ("{type} ({harness}.{id})", ("type", "harness", "id")),
        ("{{x}} {label}", ("label",)),
        ("sidecar", None),
        ("plain text", None),
        ("{harness:>4}", None),
        ("{name}", None),
        ("{harness", None),
    ],
)
def test_a_label_pattern_names_known_fields(value: str, fields: tuple[str, ...] | None) -> None:
    assert label_pattern_fields(value) == fields


def test_a_label_pattern_gives_the_connector_labels(bench: Path, tmp_path: Path) -> None:
    plan = {"placeholder": False, "label_format": "{harness}-{device}/{connector} ({id})"}
    (bench.parent / "config" / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
    v = view(bench)
    assert label_format(v.config) == plan["label_format"]
    out = write_plan(v, tmp_path / "bench.ods")
    labels = sheets_of(out.read_bytes())["Labels"]
    connectors = {r[0]: r[4] for r in labels[3:] if len(r) > 4 and r[1] == "connector"}
    assert connectors["J1"] == "bench-OBC (EXAMPLE)/J5 (J1)"
    assert connectors["J2"] == f"bench-{TO_FILL}/{TO_FILL} (J2)"
    assert verify_plan(out, v) == []


def test_a_label_pattern_with_an_unknown_field_is_refused(tmp_path: Path) -> None:
    plan = {"placeholder": False, "label_format": "{harness}-{plug}"}
    (tmp_path / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
    with pytest.raises(ConfigError, match=r"label_format: give one of sidecar.*\{harness\}"):
        load_config(tmp_path)
