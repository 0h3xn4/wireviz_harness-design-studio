# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Workmanship references (roadmap R97, R-WKM-01..12): the optional `config/workmanship.json`,
the opt-in profile `nasa-std-8739.4a`, the sheet *Workmanship* of the harness plan and its
independent check, and the rules `splice-undefined`, `joint-wire-count` and
`shield-splice-count`.

All values are EXAMPLE values for the tests, not a real design."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
import yaml
from test_ods_plan import sheets_of

from hds import config
from hds.adapter import load_harness
from hds.cli import main
from hds.drc import RULES, release_check, run_drc
from hds.ods import verify_plan, write_plan
from hds.ods.plan import plan_bytes
from hds.provenance import input_files

NASA = "nasa-std-8739.4a"
EDITION = "NASA-STD-8739.4A with Change 2"

HARNESS: dict[str, Any] = {
    "metadata": {"title": "Workmanship lead (EXAMPLE)"},
    "connectors": {
        "J1": {"type": "EX-D9", "subtype": "female", "pins": [1, 2, 3, 4, 5]},
        "J2": {"type": "EX-D9", "subtype": "male", "pins": [1, 2, 3, 4, 5]},
        "J3": {"type": "EX-D3", "pins": [1, 2, 3]},
        "SP1": {"style": "simple", "type": "Crimp splice"},
        "SP2": {"style": "simple", "type": "Shield splice"},
        "S1": {"type": "Solder joint", "pins": ["IN1", "IN2", "OUT"]},
    },
    "cables": {
        **{f"W{n}": {"wirecount": 1, "colors": ["RD"], "gauge": "0.5 mm2", "length": 1}
           for n in (1, 2, 3, 6, 7, 8, 9)},
        "W4": {"wirecount": 2, "colors": ["WH", "BN"], "gauge": "0.25 mm2", "length": 1,
               "shield": True},
        "W5": {"wirecount": 1, "colors": ["BU"], "gauge": "0.25 mm2", "length": 1,
               "shield": True},
    },
    "connections": [
        [{"J1": [1]}, {"W1": [1]}, {"SP1": [1]}],
        [{"SP1": [1]}, {"W2": [1]}, {"J2": [1]}],
        [{"SP1": [1]}, {"W3": [1]}, {"J2": [2]}],
        [{"J1": [2, 3]}, {"W4": [1, 2]}, {"J2": [3, 4]}],
        [{"J1": [4]}, {"W5": [1]}, {"J2": [5]}],
        [{"SP2": [1]}, {"W4": ["s"]}],
        [{"SP2": [1]}, {"W5": ["s"]}],
        [{"SP2": [1]}, {"W6": [1]}, {"J1": [5]}],
        [{"J3": [1]}, {"W7": [1]}, {"S1": ["IN1"]}],
        [{"J3": [2]}, {"W8": [1]}, {"S1": ["IN2"]}],
        [{"S1": ["OUT"]}, {"W9": [1]}, {"J3": [3]}],
    ],
}  # fmt: skip
SIDECAR: dict[str, Any] = {
    "connectors": {"S1": {"joint": True}},
    "pins": {
        "J1": {str(p): {"termination": "crimp"} for p in range(1, 6)},
        "J2": {str(p): {"termination": "solder"} for p in range(1, 6)},
        "J3": {str(p): {"termination": "crimp"} for p in range(1, 4)},
        "SP1": {"1": {"termination": "crimp"}},
        "SP2": {"1": {"termination": "crimp"}},
    },
}
WORK: dict[str, Any] = {
    "placeholder": False,
    "references": {
        "crimp": "EX-WI-1 crimping",
        "splice": "EX-WI-2 splices",
        "test": "EX-WI-9 test",
        "lacing": "EX-WI-5 lacing",
    },
    "splice_checks": ["EXAMPLE check A", "EXAMPLE check B"],
    "max_wires_per_joint": 2,
    "max_shield_wires_per_splice": 1,
}


def _write(folder: Path, work: dict[str, Any] | None = WORK) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    yml = folder / "wk.yml"
    yml.write_text(yaml.safe_dump(HARNESS, sort_keys=False), encoding="utf-8")
    (folder / "wk.meta.yaml").write_text(yaml.safe_dump(SIDECAR), encoding="utf-8")
    cfg = folder / "config"
    config.init_config(cfg)
    if work is not None:
        config.write_json(cfg / "workmanship.json", work)
    return yml


@pytest.fixture
def wk(tmp_path: Path) -> Path:
    return _write(tmp_path)


def _view(yml: Path) -> Any:
    return load_harness(yml, None, yml.parent / "config")


# ---- the config file ---------------------------------------------------------------------------


def test_the_file_is_an_optional_strict_output_file() -> None:
    assert "workmanship" in config.CONFIG_FILES and "workmanship" in config.OUTPUT_FILES
    assert config.OPTIONAL_FILES == ("workmanship",)
    assert "workmanship" in config.STRICT_FILES
    assert set(config.file_keys("workmanship")) == {
        "placeholder", "_sources", "references", "splice_checks", "max_wires_per_joint",
        "max_shield_wires_per_splice",
    }  # fmt: skip
    config.check_file("workmanship", WORK)
    for bad in (
        {"other": 1},
        {"references": {}},
        {"references": {"crimp": ""}},
        {"references": {" crimp": "x"}},
        {"references": ["crimp"]},
        {"splice_checks": ["a", "a"]},
        {"splice_checks": "a"},
        {"max_wires_per_joint": 0},
        {"max_wires_per_joint": 2.5},
        {"max_wires_per_joint": True},
        {"max_shield_wires_per_splice": -1},
    ):
        with pytest.raises(config.ConfigError, match=r"workmanship\.json"):
            config.check_file("workmanship", bad)


def test_a_missing_file_changes_nothing(tmp_path: Path) -> None:
    """No placeholder from init, no input of an export, no release blocker, no sheet."""
    yml = _write(tmp_path, None)
    cfg = tmp_path / "config"
    assert not (cfg / "workmanship.json").exists()
    view = _view(yml)
    assert all(f.file != "config/workmanship.json" for f in input_files(yml, None, view.config))
    blockers = release_check(view, run_drc(view)).blockers
    assert all("workmanship" not in b.target for b in blockers)
    assert "Workmanship" not in sheets_of(plan_bytes(view))
    record = config.config_record(view.config)
    assert record is not None and "workmanship.json" not in record["files"]


def test_a_placeholder_gives_no_sheet_and_blocks_the_release(tmp_path: Path) -> None:
    yml = _write(tmp_path, {**WORK, "placeholder": True})
    view = _view(yml)
    assert "Workmanship" not in sheets_of(plan_bytes(view))
    targets = [b.target for b in release_check(view, run_drc(view)).blockers]
    assert "config/workmanship.json" in targets
    files = input_files(yml, None, view.config)
    assert any(f.file == "config/workmanship.json" and f.placeholder for f in files)


# ---- the profile -------------------------------------------------------------------------------


def test_the_profile_writes_chapters_and_the_one_number_of_the_standard(tmp_path: Path) -> None:
    assert NASA in config.PROFILES
    settings = config.PROFILE_SETTINGS[NASA]
    assert {s.file for s in settings} == {"workmanship"}
    keys = {s.key for s in settings}
    assert "max_wires_per_joint" not in keys  # the standard gives no general count
    for p in ("crimp", "solder", *config.WORKMANSHIP_PROCESSES):
        assert f"references.{p}" in keys, p
    written = config.write_profile(tmp_path, NASA)
    assert written == [tmp_path / "workmanship.json"]
    data = json.loads((tmp_path / "workmanship.json").read_text(encoding="utf-8"))
    assert data["placeholder"] is True
    assert data["max_shield_wires_per_splice"] == 4
    assert "max_wires_per_joint" not in data
    refs = data["references"]
    assert refs["crimp"].startswith(EDITION) and "chapter 12" in refs["crimp"]
    for process, chapter in (
        ("splice", "chapter 19"), ("shield", "chapter 11"), ("stripping", "chapter 10"),
        ("forming", "chapter 9"), ("harness_identification", "chapter 14"),
        ("connector_mating", "chapter 17"), ("test", "chapter 18"), ("solder", "13.3"),
        ("sleeving", "9.8"),
    ):  # fmt: skip
        assert chapter in refs[process], process
    assert [c.split(":")[0] for c in data["splice_checks"]] == [f"7.2.{n}" for n in range(32, 42)]
    sources = data["_sources"]
    assert set(sources) == keys
    assert all(v.startswith(EDITION) for v in sources.values())
    assert "11.3.2" in sources["max_shield_wires_per_splice"]
    assert "drain" in sources["max_shield_wires_per_splice"]
    config.check_file("workmanship", data)


def test_the_profile_keeps_a_reference_of_the_team(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    config.write_json(
        tmp_path / "workmanship.json",
        {"placeholder": False, "references": {"crimp": "EX-WI-1", "ferrule": "EX-WI-7"}},
    )
    assert main(["config", str(tmp_path), "--apply-profile", NASA]) == 0
    out = capsys.readouterr().out
    assert "kept workmanship.references.crimp = 'EX-WI-1'" in out
    data = json.loads((tmp_path / "workmanship.json").read_text(encoding="utf-8"))
    assert data["references"]["crimp"] == "EX-WI-1"
    assert data["references"]["ferrule"] == "EX-WI-7"
    assert "chapter 19" in data["references"]["splice"]
    assert "references.crimp" not in data["_sources"]
    assert data["placeholder"] is True
    assert main(["config", str(tmp_path), "--apply-profile", NASA, "--reviewed"]) == 0
    assert json.loads((tmp_path / "workmanship.json").read_text())["placeholder"] is False


def test_one_reference_is_set_with_its_source(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    argv = ["config", str(tmp_path), "--set", "workmanship.references.ferrule", "EX-WI-7"]
    argv += ["--set", "workmanship._sources.references.ferrule", "EXAMPLE: team instruction"]
    assert main(argv) == 0
    data = json.loads((tmp_path / "workmanship.json").read_text(encoding="utf-8"))
    assert data["references"] == {"ferrule": "EX-WI-7"}
    assert data["_sources"] == {"references.ferrule": "EXAMPLE: team instruction"}
    assert config.source_target("workmanship.references.ferrule") == (
        "workmanship._sources.references.ferrule"
    )
    assert config.current_value(tmp_path, "workmanship.references.ferrule") == "EX-WI-7"
    assert main(["config", str(tmp_path), "--set", "workmanship.max_wires_per_joint", "0"]) == 1
    assert "from 1 to 10000" in capsys.readouterr().err
    assert main(["config", str(tmp_path), "--unset", "workmanship.references.ferrule"]) == 0
    assert "references" not in json.loads((tmp_path / "workmanship.json").read_text())


def test_init_writes_no_placeholder_of_the_optional_file(tmp_path: Path) -> None:
    written = config.init_config(tmp_path)
    assert tmp_path / "workmanship.json" not in written
    assert len(written) == len(config.CONFIG_FILES) - len(config.OPTIONAL_FILES)


# ---- the rules ---------------------------------------------------------------------------------


def _hits(view: Any, rule: str) -> list[tuple[str, str]]:
    return [(f.target, f.message) for f in run_drc(view).findings if f.rule_id == rule]


def test_the_rules_are_registered_as_warnings() -> None:
    ids = {r.id: r for r in RULES}
    for name in ("splice-undefined", "joint-wire-count", "shield-splice-count"):
        assert ids[name].severity == "warning" and ids[name].basis


def test_a_joint_without_termination_is_undefined(wk: Path) -> None:
    hits = _hits(_view(wk), "splice-undefined")
    assert [t for t, _ in hits] == ["S1"]
    assert "joint S1 has no termination type" in hits[0][1]


def test_wires_and_shields_over_the_limit(wk: Path) -> None:
    view = _view(wk)
    hits = _hits(view, "joint-wire-count")
    assert [t for t, _ in hits] == ["S1", "SP1", "SP2"]
    assert "3 wires end on the splice SP1 (W1:1, W2:1, W3:1)" in dict(hits)["SP1"]
    assert "max_wires_per_joint is 2" in dict(hits)["SP1"]
    shields = _hits(view, "shield-splice-count")
    assert [t for t, _ in shields] == ["SP2"]
    assert "2 cable shields end on the splice SP2 (W4:s, W5:s)" in shields[0][1]
    assert "drain wire is not counted" in shields[0][1]


def test_the_limits_are_not_checked_without_the_file(tmp_path: Path) -> None:
    view = _view(_write(tmp_path, None))
    report = run_drc(view)
    assert not [f for f in report.findings if f.rule_id.endswith("-count")]
    reasons = {n.rule_id: n.reason for n in report.not_checked}
    assert reasons["joint-wire-count"] == "config/workmanship.json does not exist"
    assert reasons["shield-splice-count"] == "config/workmanship.json does not exist"
    assert [t for t, _ in _hits(view, "splice-undefined")] == ["S1"]  # it needs no config


def test_a_harness_without_splices_is_not_listed(tmp_path: Path) -> None:
    from hds.adapter import view_of

    data = {
        "connectors": {"J1": {"pins": [1]}, "J2": {"pins": [1]}},
        "cables": {"W1": {"wirecount": 1}},
        "connections": [[{"J1": [1]}, {"W1": [1]}, {"J2": [1]}]],
    }
    rules = {n.rule_id for n in run_drc(view_of(data)).not_checked}
    assert not rules & {"joint-wire-count", "shield-splice-count"}


# ---- the sheet ---------------------------------------------------------------------------------


def test_the_sheet_lists_the_processes_and_a_review_per_splice(wk: Path, tmp_path: Path) -> None:
    view = _view(wk)
    sheets = sheets_of(plan_bytes(view))
    names = list(sheets)
    assert names.index("Workmanship") == names.index("Test") + 1
    rows = sheets["Workmanship"]
    assert rows[0] == ["wk · Workmanship"]
    assert rows[1][0].startswith("The processes of this harness")
    assert rows[3] == ["Item", "Process or check", "Reference", "Location", "Done"]
    body = rows[4:]
    assert body[0] == ["Processes of the harness and their references"]
    T = "to fill in"
    assert body[1:12] == [
        ["J1, J3", "crimp", "EX-WI-1 crimping"],
        ["J2", "solder", T],
        ["SP1, SP2", "splice", "EX-WI-2 splices"],
        ["S1", "joint", T],
        ["W4, W5", "shield", T],
        ["S1, SP1, SP2", "sleeving", T],
        ["harness", "stripping", T],
        ["harness", "harness_identification", T],
        ["J1, J2, J3", "connector_mating", T],
        ["harness", "test", "EX-WI-9 test"],
        ["harness", "lacing", "EX-WI-5 lacing"],
    ]
    # each splice and joint: its band with the limit of the team and its location row; the
    # review list once, naming them all (R104 TPL-29)
    assert body[12:14] == [
        ["S1 · joint · termination: to fill in · wires: 3 (max_wires_per_joint 2)"],
        ["S1", "joint", T, T],
    ]
    assert body[14] == ["SP1 · splice · termination: crimp · wires: 3 (max_wires_per_joint 2)"]
    assert body[15] == ["SP1", "splice", "EX-WI-2 splices", T]
    assert body[16] == ["SP2 · splice · termination: crimp · wires: 3 (max_wires_per_joint 2)"]
    assert body[18:] == [
        ["Review list of each splice and joint: S1, SP1, SP2"],
        ["S1, SP1, SP2", "EXAMPLE check A"],
        ["S1, SP1, SP2", "EXAMPLE check B"],
    ]
    # the locations count for manufacture, the missing references with the other values
    start = {r[0]: r for r in sheets["Start here"][3:] if r}
    assert "Workmanship 3" in str(start["Values to fill in for manufacture"][2])
    assert "Workmanship 8" in str(start["Other values to fill in"][2])
    review = [r for r in sheets["Review"] if r and r[0] == "values to fill in"]
    work = [r for r in review if str(r[1]).startswith("Workmanship ")]
    assert sum(int(str(r[4]).rsplit(": ", 1)[1].split()[0]) for r in work) == 11
    out = write_plan(view, tmp_path / "wk.ods")
    assert verify_plan(out, view) == []


def test_the_check_finds_a_sheet_that_does_not_match(wk: Path, tmp_path: Path) -> None:
    out = write_plan(_view(wk), tmp_path / "wk.ods")
    cfg = wk.parent / "config"
    changed = {**WORK, "references": {**WORK["references"], "crimp": "EX-WI-1 changed"}}
    config.write_json(cfg / "workmanship.json", changed)
    problems = verify_plan(out, _view(wk))
    assert any(p.startswith("Workmanship") and "EX-WI-1 changed" in p for p in problems)
    config.write_json(cfg / "workmanship.json", {**WORK, "placeholder": True})
    problems = verify_plan(out, _view(wk))
    assert any("the sheets are" in p and "Workmanship" in p for p in problems)


def test_a_sheet_without_splice_checks_has_the_location_rows(tmp_path: Path) -> None:
    work = {"placeholder": False, "references": {"splice": "EX-WI-2"}}
    view = _view(_write(tmp_path, work))
    rows = sheets_of(plan_bytes(view))["Workmanship"][4:]
    assert ["SP1", "splice", "EX-WI-2", "to fill in"] in rows
    assert not any(len(r) > 1 and r[1].startswith("EXAMPLE check") for r in rows)
    out = write_plan(view, tmp_path / "wk.ods")
    assert verify_plan(out, view) == []


def test_connectors_without_termination_and_an_unset_joint_limit(tmp_path: Path) -> None:
    """R104 TPL-29: a connector whose wired pins have no termination gets the row `connector
    termination` with `to fill in` (counted on Start here); without max_wires_per_joint the band
    of a joint says that the count is not checked, with the count."""
    sidecar = {**SIDECAR, "pins": {k: v for k, v in SIDECAR["pins"].items() if k != "J2"}}
    yml = _write(tmp_path, {k: v for k, v in WORK.items() if k != "max_wires_per_joint"})
    (tmp_path / "wk.meta.yaml").write_text(yaml.safe_dump(sidecar), encoding="utf-8")
    view = _view(yml)
    sheets = sheets_of(plan_bytes(view))
    body = sheets["Workmanship"][4:]
    assert ["J2", "connector termination", "to fill in"] in body
    assert ["J2", "solder", "to fill in"] not in body
    assert [
        "S1 · joint · termination: to fill in · wires: 3 (joint-wire-count not checked: no "
        "max_wires_per_joint)"
    ] in body
    opened = sum(c == "to fill in" for r in body for c in r)
    start = {r[0]: r for r in sheets["Start here"][3:] if r}
    counted = str(start["Values to fill in for manufacture"][2])
    counted += str(start["Other values to fill in"][2])
    assert opened == 11 and "Workmanship 3" in counted and "Workmanship 8" in counted
    assert verify_plan(write_plan(view, tmp_path / "wk.ods"), view) == []
