# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""`init_config` and the opt-in standard profile: placeholders, values a person set are kept,
nothing is reviewed by the tool, and nothing is invented."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from test_drc_support import DRC

from hds.adapter import load_harness
from hds.config import (
    BUNDLE_K,
    CONFIG_FILES,
    OPTIONAL_FILES,
    PARTIAL_L,
    PROFILE_SETTINGS,
    PROFILES,
    init_config,
    load_config,
    profile_kept,
    write_profile,
)
from hds.drc import run_drc

NAME = "ecss-q-st-30-11c"


def read(path: Path) -> dict[str, object]:
    data = json.loads(path.read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return data


def test_the_profiles() -> None:
    assert PROFILES == (NAME, "mil-dtl-83513", "nasa-std-8739.4a")
    assert set(PROFILE_SETTINGS) == set(PROFILES)
    for s in PROFILE_SETTINGS[NAME]:
        assert s.source.startswith("ECSS-Q-ST-30-11_") and s.note
    for s in PROFILE_SETTINGS["mil-dtl-83513"]:
        assert s.source.startswith("Glenair, Inc.") and "MIL-DTL-83513H" in s.source and s.note


def test_table_6_41_and_6_42_values() -> None:
    assert [BUNDLE_K[str(n)] for n in (1, 2, 3, 10, 300)] == [1, 0.9, 0.81, 0.57, 0.12]
    assert PARTIAL_L == {"below_25_percent": 1.2, "25_to_50_percent": 1.1, "above_50_percent": 1}


def test_init_config_writes_empty_placeholders_once(tmp_path: Path) -> None:
    d = tmp_path / "config"
    written = init_config(d)
    wanted = [f"{n}.json" for n in CONFIG_FILES if n not in OPTIONAL_FILES]  # R97: no placeholder
    assert [p.name for p in written] == wanted
    assert all(read(p) == {"placeholder": True} for p in written)
    (d / "emc.json").write_text('{"placeholder": false, "shield_bonding": "both_ends_backshell"}')
    assert init_config(d) == []
    assert read(d / "emc.json")["shield_bonding"] == "both_ends_backshell"
    cfg = load_config(d)
    assert not cfg.file("derating").usable and cfg.file("emc").usable


def test_a_profile_writes_its_values_as_placeholders_with_their_sources(tmp_path: Path) -> None:
    written = write_profile(tmp_path, NAME)
    assert [p.name for p in written] == ["derating.json", "segregation.json"]
    d = read(tmp_path / "derating.json")
    assert d["placeholder"] is True
    assert d["contact_current_factor"] == 0.5 and d["bundle_factor_by_count"] == BUNDLE_K
    sources = d["_sources"]
    assert isinstance(sources, dict)
    assert sources["wire_voltage_factor"].startswith("ECSS-Q-ST-30-11_0140213")
    s = read(tmp_path / "segregation.json")
    assert s["power_return_gap_pins"] == 1 and s["placeholder"] is True
    assert write_profile(tmp_path, NAME) == []  # a second run changes nothing


def test_a_value_set_by_a_person_is_kept(tmp_path: Path) -> None:
    (tmp_path / "derating.json").write_text(
        json.dumps({"placeholder": False, "wire_voltage_factor": 0.4})
    )
    write_profile(tmp_path, NAME)
    d = read(tmp_path / "derating.json")
    assert d["wire_voltage_factor"] == 0.4
    assert d["placeholder"] is True  # values were added: the file is not reviewed any more
    kept = profile_kept(tmp_path, NAME)
    assert [(s.key, v) for s, v in kept] == [("wire_voltage_factor", 0.4)]


def test_reviewed_flips_only_files_that_exist_and_carry_values(tmp_path: Path) -> None:
    assert write_profile(tmp_path, NAME, reviewed=True) == []  # nothing to review
    assert not (tmp_path / "derating.json").exists()
    (tmp_path / "segregation.json").write_text('{"placeholder": true}')
    write_profile(tmp_path, NAME, reviewed=True)
    assert read(tmp_path / "segregation.json") == {"placeholder": True}  # carries no value
    write_profile(tmp_path, NAME)
    flipped = write_profile(tmp_path, NAME, reviewed=True)
    assert [p.name for p in flipped] == ["derating.json", "segregation.json"]
    d = read(tmp_path / "derating.json")
    assert d["placeholder"] is False and d["contact_current_factor"] == 0.5
    assert write_profile(tmp_path, NAME, reviewed=True) == []


def test_an_unknown_profile_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="unknown profile"):
        write_profile(tmp_path, "ecss-x")
    with pytest.raises(ValueError, match="unknown profile"):
        profile_kept(tmp_path, "ecss-x")


def test_profile_values_reach_the_rules_only_after_review(tmp_path: Path) -> None:
    meta = tmp_path / "lead.meta.yaml"
    meta.write_text("pins:\n  J1:\n    '1': {current_a: 5, role: power}\n    '2': {role: return}\n")
    config = tmp_path / "config"
    write_profile(config, NAME)
    r = run_drc(load_harness(DRC / "lead.yml", meta_path=meta, config_dir=config))
    assert r.status("power-return-adjacent") == "not_checked"
    write_profile(config, NAME, reviewed=True)
    r = run_drc(load_harness(DRC / "lead.yml", meta_path=meta, config_dir=config))
    assert [f.target for f in r.findings if f.rule_id == "power-return-adjacent"] == ["J1:1+J1:2"]
    # the profile gives no ampacity table: bundle current stays not checked
    assert r.status("bundle-current") == "not_checked"
