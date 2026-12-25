# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The review rules part-number-missing, level-missing and wire-colour, and the strict optional
`config/colours.json`. The colour codes and signal patterns are EXAMPLE values for the tests; no
mapping is shipped."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from test_drc_support import check, hits, reviewed, skipped, targets

from hds import config, schema
from hds.adapter import load_harness
from hds.cli import main
from hds.config import ConfigError, load_config, plan_edits, signal_colours
from hds.drc import rule as rule_of
from hds.drc import run_drc
from hds.drc.review_rules import REVIEW_RULES

REVIEW = (
    "part-number-missing", "part-generic", "level-missing", "wire-colour", "pigtail-colour",
    "plan-ends", "part-unused", "length-missing",
    "gauge-unit-missing", "yaml-reads-as", "wireviz-warning",
)  # fmt: skip
COLOURS = {"+28V": ["RD"], "RTN": ["BK"], "UART_*": ["YE", "BU"]}  # EXAMPLE colour code


def test_the_review_rules_are_warnings_with_a_reason_and_a_fix() -> None:
    assert [r.id for r in REVIEW_RULES] == list(REVIEW)
    for rule in REVIEW_RULES:
        assert rule.severity == "warning" and not rule.requirements
        assert rule.why and rule.fix and rule.basis
        assert rule_of(rule.id) is rule


# ---- part-number-missing ------------------------------------------------------------------------
def test_a_connector_or_cable_without_a_part_number_is_found(tmp_path: Path) -> None:
    report = check(tmp_path)
    assert targets(report, "part-number-missing") == ["C1", "J1", "J2", "J3", "P3", "W1"]
    by_target = {f.target: f.message for f in hits(report, "part-number-missing")}
    assert by_target["J1"] == (
        "J1 has no part number: no WireViz pn or mpn, and no part_id in the sidecar"
    )
    assert by_target["W1"] == (
        "The cable W1 has no part number: no WireViz pn or mpn; the wires W1:1 and W1:2 have "
        "no part_id in the sidecar"
    )


def test_pn_mpn_or_a_sidecar_part_id_is_a_part_number(tmp_path: Path) -> None:
    """J1 and W1 of the bench lead name a part in the sidecar (W1 for its only wire)."""
    report = check(tmp_path, "bench.yml")
    assert targets(report, "part-number-missing") == ["C1", "J2", "W2", "W3"]
    data = {"connectors": {"J2": {"part_id": "CONN-EX-02"}},
            "wires": {"C1": {"1": {"part_id": "WIRE-EX-02"}, "2": {"part_id": "WIRE-EX-02"}},
                      "W2": {"1": {"part_id": "WIRE-EX-01"}}}}  # fmt: skip
    assert targets(check(tmp_path, "bench.yml", meta=data), "part-number-missing") == [
        "J1",  # without the bench sidecar, J1 has no part_id
        "W1",
        "W3",
    ]


def test_a_wireviz_pn_or_mpn_passes(tmp_path: Path) -> None:
    yml = (Path(__file__).parent / "fixtures" / "drc" / "lead.yml").read_text(encoding="utf-8")
    yml = yml.replace("    subtype: female\n", "    subtype: female\n    pn: EX-PN-1\n", 1)
    yml = yml.replace("    gauge: 20 AWG\n", "    gauge: 20 AWG\n    mpn: EX-MPN-1\n", 1)
    path = tmp_path / "lead.yml"
    path.write_text(yml, encoding="utf-8")
    found = targets(run_drc(load_harness(path)), "part-number-missing")
    assert "J1" not in found and "W1" not in found and "J2" in found and "C1" in found


# ---- level-missing ------------------------------------------------------------------------------
def test_a_wired_pin_without_a_level_is_found_once_per_connector(tmp_path: Path) -> None:
    report = check(tmp_path, "bench.yml")
    by_target = {f.target: f.message for f in hits(report, "level-missing")}
    assert by_target == {
        "J1": "J1: pins 2, 3 and 4 have a wire but no level in the sidecar (pins.J1.<pin>.level)",
        "J2": "J2: pins 2, 3, 4 and 5 have a wire but no level in the sidecar "
        "(pins.J2.<pin>.level)",
    }  # S1 is a splice; a pin with a level (J1:1, J2:1) passes


def test_each_wired_pin_with_a_level_passes(tmp_path: Path) -> None:
    levels: dict[str, Any] = {
        cid: {str(p): {"level": "EXAMPLE"} for p in range(1, 7)} for cid in ("J1", "J2")
    }
    report = check(tmp_path, meta={"pins": levels})
    assert hits(report, "level-missing") == []


# ---- wire-colour --------------------------------------------------------------------------------
def test_without_colours_json_the_colours_are_not_checked(tmp_path: Path) -> None:
    assert skipped(check(tmp_path), "wire-colour") == ["config/colours.json does not exist"]
    placeholder = check(tmp_path, config={"colours": {"placeholder": True}})
    assert skipped(placeholder, "wire-colour") == [
        "config/colours.json is a placeholder (not reviewed by a person yet)"
    ]
    assert hits(placeholder, "wire-colour") == []


def test_a_wire_of_a_colour_not_allowed_for_its_signal_is_found(tmp_path: Path) -> None:
    report = check(tmp_path, config=reviewed(colours={"signal_colours": COLOURS}))
    assert skipped(report, "wire-colour") == []
    assert [(f.target, f.message) for f in hits(report, "wire-colour")] == [
        ("C1:1", "C1:1 (signal UART_TX at J1:3) is WH; colours.json allows YE and BU for UART_*"),
        ("C1:2", "C1:2 (signal UART_RX at J1:4) is GN; colours.json allows YE and BU for UART_*"),
    ]  # W1:1 is RD (+28V) and W1:2 is BK (RTN); CLK+ and CLK- match no pattern


def test_a_colour_must_be_in_each_matching_pattern(tmp_path: Path) -> None:
    table = {"+28V": ["RD"], "*": ["RD", "BK", "WH", "GN", "YE", "BU"]}
    assert targets(check(tmp_path, config=reviewed(colours={"signal_colours": table})),
                   "wire-colour") == []  # fmt: skip
    table = {"+28V": ["RD"], "*": ["BK", "WH", "GN", "YE", "BU"]}
    report = check(tmp_path, config=reviewed(colours={"signal_colours": table}))
    assert [f.message for f in hits(report, "wire-colour")] == [
        "W1:1 (signal +28V at J1:1) is RD; colours.json allows BK, WH, GN, YE and BU for *"
    ]


# ---- colours.json is strict ---------------------------------------------------------------------
@pytest.mark.parametrize(
    "table",
    [
        {},
        {"+28V": []},
        {"+28V": ["red"]},
        {"+28V": ["XX"]},
        {"+28V": ["RD", "RD"]},
        {" +28V": ["RD"]},
        ["RD"],
    ],
)
def test_colours_json_is_strict(tmp_path: Path, table: object) -> None:
    data = {"placeholder": False, "signal_colours": table}
    (tmp_path / "colours.json").write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ConfigError, match="signal_colours: give a mapping"):
        load_config(tmp_path)


def test_colours_json_has_no_other_key_and_no_default(tmp_path: Path) -> None:
    (tmp_path / "colours.json").write_text('{"placeholder": false, "colors": {}}')
    with pytest.raises(ConfigError, match="colors: unknown key"):
        load_config(tmp_path)
    assert signal_colours(load_config(tmp_path / "none")) is None
    assert "colours" in config.CONFIG_FILES and "colours" in config.STRICT_FILES
    shipped = Path(__file__).resolve().parents[1] / "src" / "hds" / "examples" / "config"
    assert json.loads((shipped / "colours.json").read_text(encoding="utf-8")) == {
        "placeholder": True
    }


def test_config_set_writes_a_checked_colour_table(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    cfg = tmp_path / "cfg"
    value = json.dumps({"CAN_*": ["WH", "GN"]})
    assert main(["config", str(cfg), "--set", "colours.signal_colours", value]) == 0
    assert signal_colours(load_config(cfg)) is None  # the file is still a placeholder
    plan_edits(cfg, [("colours.placeholder", "false")]).write()
    assert signal_colours(load_config(cfg)) == {"CAN_*": ["WH", "GN"]}
    bad = json.dumps({"CAN_*": ["WHITE"]})
    assert main(["config", str(cfg), "--set", "colours.signal_colours", bad]) == 1
    assert "WireViz colour codes" in capsys.readouterr().err


def test_a_kind_folder_can_hold_its_own_colours(tmp_path: Path) -> None:
    cfg = tmp_path / "config"
    (cfg / "kinds" / "FM").mkdir(parents=True)
    base = {"placeholder": False, "signal_colours": {"+28V": ["RD"]}}
    fm = {"placeholder": False, "signal_colours": {"+28V": ["OG"]}}
    (cfg / "colours.json").write_text(json.dumps(base), encoding="utf-8")
    (cfg / "kinds" / "FM" / "colours.json").write_text(json.dumps(fm), encoding="utf-8")
    assert signal_colours(load_config(cfg)) == {"+28V": ["RD"]}
    assert signal_colours(load_config(cfg, "FM")) == {"+28V": ["OG"]}


def test_the_schema_of_colours_json() -> None:
    data = schema.config_schema("colours")
    prop = data["properties"]["signal_colours"]["anyOf"][0]
    assert prop["additionalProperties"]["items"]["pattern"] == "^([A-Z]{2})+$"
    assert prop["additionalProperties"]["uniqueItems"] is True
