# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""REQ-REACH-03, the command half: one planner for a setting (5.2.0, pull request 2;
`docs/ait/DESIGN_5.2_EVERY_FEATURE_REACHABLE.md` sections 4.1, 4.2 and 4.4).

`configcheck.plan_set_value` takes every key of `settings.SETTINGS` and `settings.PLAN_SETTINGS`:
a good value, a value of the wrong kind or out of range (refused, nothing changes), empty text (the
tool's default again), a value a release froze, a read-only project, the flag of a new file by its
kind. The name patterns are refused when they are set and give a warning from `validate` when a
file holds one already. `settings --set` takes every kind, `@FILE`, `@@` and `--unset`, the three
keys of the harness plans, and prints the section and the `--json` key `plan`."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from harness_design_studio import api
from harness_design_studio.cli.main import main
from harness_design_studio.core import configcheck, settings, templates
from harness_design_studio.core.clone import clone_with
from harness_design_studio.core.commands import History, SetConfig
from harness_design_studio.core.io.loader import load_project
from harness_design_studio.core.model import Project
from harness_design_studio.core.validation import validate_folder
from tests.test_change_control import do_release, exported, full, releasable

# A good value for each setting that has no default of the tool (a setting with a default takes
# its default). The test fails when a setting without a default has no entry here.
GOOD: dict[str, object] = {
    "segregation.category_pairs_to_separate": "power + analog",
    "segregation.level_pairs_to_separate": "28V + 3V3",
    "derating.ampacity_a_by_awg": "20: 5, 22: 3.5",
    "derating.bundle_derating": 0.8,
    "derating.bundle_factor_by_count": "1: 1.0, 10: 0.57",
    "derating.temperature_derating": "0,9",
    "derating.contact_current_factor": 0.75,
    "derating.max_voltage_drop_v": "0.5 V",
    "derating.spare_pin_fraction": 0.1,
    "derating.max_ambient_temperature_c": 60,
    "derating.connector_temperature_margin_c": 30,
    "derating.wire_temperature_margin_c": 50,
    "derating.connector_voltage_factor_withstand": 0.25,
    "derating.connector_voltage_factor_rated": 0.75,
    "derating.wire_voltage_factor": 0.5,
    "derating.rf_power_factor": 0.75,
    "derating.partial_load_factor": "below_25_percent: 1.2, 25_to_50_percent: 1.1, above_50_percent: 1",
    "derating.max_mating_cycles": 50,
    "generation.wire_part_by_construction": "single: EX-WIRE-SINGLE",
    "generation.default_gauge_awg": 22,
    "generation.service_loop_m": 0.1,
    "generation.conductor_resistivity_ohm_m": 1.7e-8,
    "generation.power_signal_gap_pins": 1,
    "generation.power_return_gap_pins": 1,
    "generation.mass_margin_fraction": 0.2,
    "generation.shield_end_a": "backshell_360",
    "generation.shield_end_b": "pigtail",
    "generation.wire_colour_by_signal": "TX: Red, RX: Green",
    "generation.test_continuity_max_ohm": 1,
    "generation.test_isolation_min_mohm": 100,
    "generation.test_isolation_voltage_v": 500,
    "generation.asbuilt_cut_tolerance_mm": 5,
    "generation.asbuilt_strip_tolerance_mm": 1,
    "emc.classes": "A, B",
    "emc.conflicting_class_pairs": "A + B",
    "emc.shield_bonding": "both_ends_backshell",
    "emc.same_class_one_bundle": "yes",
    "naming.signal_counterparts": "TX=RX, MOSI=MISO",
    "naming.review_checklist": "Pins checked\nLengths checked, both ends",
    "naming.signal_map": "TXP: TX+, TXN: TX-",
    "titleblock.fields": "project, harness_id, title",
    "model.label_wire_template": "{wire} to {to}",
    "model.label_connector_template": "{connector} at {device}",
}

# A value each kind refuses, as a person might type it.
WRONG_KIND = {
    "number": "lots",
    "whole": "2.5",
    "choice": "bogus",
    "flag": "maybe",
}

# Values the checks refuse, with words the refusal holds.
REFUSED = [
    (
        "model.service_loops_per_wire",
        9,
        "service_loops_per_wire must be a whole number from 0 to 4",
    ),
    ("model.cut_allowance_m", -1, "cut_allowance_m must be a number from 0 to 10"),
    ("naming.pair_suffixes", [["A", "A"]], "one ending twice"),
    ("titleblock.fields", "bogus", "names a field that does not exist ('bogus')"),
    ("derating.bundle_derating", 1.5, "must be a number above 0 and at most 1"),
    ("generation.default_gauge_awg", 50, "a whole number from 0 to 40"),
    ("model.label_wire_template", "{nothing}", "nothing"),
    ("naming.signal_map", "TXP: TXP", "signal_map"),
    ("naming.signal_counterparts", "TX", "is not a pair of words"),
    ("harness_plan.colour_rule", "red", "The colour rule is one of wire, pin_code"),
    ("harness_plan.colour_codes", "not json", "write the codes as JSON"),
]


def fresh(tmp_path: Path, template: str = "first-steps") -> Project:
    folder = tmp_path / template
    templates.create_project(folder, template)
    return load_project(folder).project


def flag(plan: configcheck.ValuePlan) -> bool:
    """The review flag of the file that the one op of `plan` writes."""
    (op,) = plan.ops
    assert isinstance(op, SetConfig)
    return op.config.placeholder


def every_setting() -> list[settings.Setting]:
    return [*settings.SETTINGS, *settings.PLAN_SETTINGS]


def good(s: settings.Setting) -> object:
    if s.id in GOOD:
        return GOOD[s.id]
    if s.file == settings.PLAN_FILE:
        return {"colour_rule": "pin_code", "notes": ["A note"]}.get(s.key, [])
    assert s.default is not None, f"{s.id} needs a good value in GOOD"
    return list(s.default) if isinstance(s.default, tuple) else s.default


def test_every_setting_takes_a_good_value_as_one_op_and_reads_back(tmp_path: Path) -> None:
    p = fresh(tmp_path)
    for s in every_setting():
        if s.id == "harness_plan.colour_codes":
            continue  # a code names parts of the library: its own test below
        plan = configcheck.plan_set_value(p, s.file, s.key, good(s))
        assert plan.ok, (s.id, plan.error)
        if plan.ops:
            History(p).execute(f"Set {s.id}", plan.ops)
        again = configcheck.plan_set_value(p, s.file, s.key, good(s))
        assert again.ok and again.ops == [], s.id  # set already: nothing to do
    assert not [i for i in configcheck.validate(p) if i.severity == "error"]


def test_every_setting_refuses_a_value_of_the_wrong_kind_and_changes_nothing(
    tmp_path: Path,
) -> None:
    p = fresh(tmp_path)
    for s in every_setting():
        wrong = WRONG_KIND.get(s.kind)
        if wrong is None:
            continue
        plan = configcheck.plan_set_value(p, s.file, s.key, wrong)
        assert not plan.ok and plan.ops == [], (s.id, plan)
        assert plan.error, s.id


@pytest.mark.parametrize(("key", "value", "words"), REFUSED)
def test_a_value_out_of_range_is_refused_with_the_words_of_its_check(
    tmp_path: Path, key: str, value: object, words: str
) -> None:
    p = fresh(tmp_path)
    file, _, name = key.partition(".")
    plan = configcheck.plan_set_value(p, file, name, value)
    assert not plan.ok and plan.ops == [] and words in (plan.error or ""), plan.error


def test_empty_text_and_none_give_the_default_again(tmp_path: Path) -> None:
    p = fresh(tmp_path)
    for s in every_setting():
        if s.id == "harness_plan.colour_codes":
            continue
        plan = configcheck.plan_set_value(p, s.file, s.key, good(s))
        if plan.ops:
            History(p).execute(f"Set {s.id}", plan.ops)
        for empty in ("", "  ", None):
            cleared = configcheck.plan_set_value(p, s.file, s.key, empty)
            assert cleared.ok, (s.id, cleared.error)
            trial = clone_with(p, cleared.ops) if cleared.ops else p
            if s.file == settings.PLAN_FILE:
                row = next(r for r in settings.plan_rows(trial) if r.setting is s)
                assert row.origin == "default", s.id
            else:
                assert settings.effective(trial, s.file, s.key).origin != "project", s.id


def test_a_new_file_takes_the_flag_of_its_kind_and_an_old_file_keeps_its_flag(
    tmp_path: Path,
) -> None:
    p = fresh(tmp_path)
    for name in ("model", "emc", "titleblock"):
        p.config.pop(name, None)
    model = configcheck.plan_set_value(p, "model", "pin_fit_strategy", "spread")
    emc = configcheck.plan_set_value(p, "emc", "classes", "A, B")
    block = configcheck.plan_set_value(p, "titleblock", "fields", "project, title")
    assert flag(model) is False
    assert flag(block) is False
    assert flag(emc) is True
    assert p.config["generation"].placeholder is True
    gauge = configcheck.plan_set_value(p, "generation", "default_gauge_awg", 22)
    assert flag(gauge) is True
    p.config["naming"] = p.config["naming"].model_copy(update={"placeholder": True})
    pattern = configcheck.plan_set_value(p, "naming", "harness", "H{n:03d}")
    assert flag(pattern) is True


def test_a_frozen_value_and_a_read_only_project_are_refused(tmp_path: Path) -> None:
    p = full()
    hid = releasable(p)
    do_release(p, hid, exported(p, tmp_path))
    frozen = configcheck.plan_set_value(p, "segregation", "forbid_pyro_with_other", False)
    assert not frozen.ok and frozen.ops == [], frozen
    assert hid in (frozen.error or "") and "new version" in (frozen.error or "")
    assert configcheck.plan_set_value(p, "model", "pin_fit_strategy", "spread").ok  # not frozen
    assert configcheck.plan_set_value(p, "harness_plan", "colour_rule", "pin_code").ok
    p.read_only = True
    for key in ("model.pin_fit_strategy", "naming.harness", "harness_plan.colour_rule"):
        file, _, name = key.partition(".")
        value = {"naming": "H{n:03d}", "harness_plan": "pin_code"}.get(file, "spread")
        plan = configcheck.plan_set_value(p, file, name, value)
        assert not plan.ok and "read-only" in (plan.error or ""), key


def test_a_name_pattern_generate_would_not_use_is_refused_with_the_reason(
    tmp_path: Path,
) -> None:
    p = fresh(tmp_path)
    for key, pattern, words in (
        ("harness", "H", "gives the same ID for two numbers; put {n} in it, for example W{n:03d}"),
        ("wire", "{harness}", "gives the same ID for two numbers"),
        ("harness", "{n}", "which is not a valid ID"),
        ("shield", "{unit}-{n}", "it may use {harness} and {n} only"),
        ("harness", "H{n:0999d}", "hundreds of digits"),
    ):
        plan = configcheck.plan_set_value(p, "naming", key, pattern)
        assert not plan.ok and words in (plan.error or ""), (key, pattern, plan.error)
    assert configcheck.plan_set_value(p, "naming", "harness", "H{n:03d}").ok
    assert configcheck.plan_set_value(p, "naming", "box_connector", "anything").ok  # not read


def test_a_pattern_already_in_a_file_is_a_warning_of_validate(tmp_path: Path) -> None:
    folder = tmp_path / "fs"
    templates.create_project(folder, "first-steps")
    naming = folder / "config" / "naming.json"
    doc = json.loads(naming.read_text(encoding="utf-8"))
    doc["values"]["harness"] = "H"
    naming.write_text(json.dumps(doc, indent=2), encoding="utf-8")
    _result, found = validate_folder(folder)
    issues = [i for i in found if i.code == "naming_pattern"]
    assert [i.severity for i in issues] == ["warning"]
    assert "Generate uses the default W{n:03d}" in issues[0].message
    p = load_project(folder).project
    assert not [i for i in configcheck.validate(p) if i.code == "naming_pattern"]


def test_the_colour_codes_of_the_harness_plans_are_set_and_refused(tmp_path: Path) -> None:
    p = fresh(tmp_path)
    part = next(iter(p.parts))
    code = {"name": "C1", "parts": [part], "pins": {"1": "Black", "2": "Brown"}}
    plan = configcheck.plan_set_value(p, "harness_plan", "colour_codes", json.dumps([code]))
    assert plan.ok and [c["name"] for c in plan.value] == ["C1"]  # type: ignore[attr-defined]
    History(p).execute("codes", plan.ops)
    twice = configcheck.plan_set_value(p, "harness_plan", "colour_codes", [code, code])
    assert not twice.ok and twice.ops == []
    gone = configcheck.plan_set_value(p, "harness_plan", "colour_codes", None)
    assert gone.ok
    History(p).execute("no codes", gone.ops)
    assert "harness_plan" not in p.config  # every value is the default again: the file goes


def test_api_set_config_takes_every_kind_of_setting(tmp_path: Path) -> None:
    folder = tmp_path / "fs"
    api.create_project(folder, template="first-steps")
    v = api.set_config(folder, "model", "pin_fit_strategy", "spread")
    assert (v.value, v.display, v.missing) == ("spread", "spread", False)
    v = api.set_config(folder, "harness_plan", "notes", "One\nTwo")
    assert v.value == ["One", "Two"] and v.display == "2 line(s)"
    with pytest.raises(api.ConfigValueError, match="put \\{n\\} in it"):
        api.set_config(folder, "naming", "harness", "H")
    v = api.set_config(folder, "model", "pin_fit_strategy", None)
    assert v.value is None and v.missing


# ---- the command ------------------------------------------------------------------------------


def run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, str, str]:
    code = main(list(argv))
    out = capsys.readouterr()
    return code, out.out, out.err


def test_settings_set_takes_each_kind_as_one_step(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = tmp_path / "fs"
    api.create_project(folder, template="first-steps")
    capsys.readouterr()
    code, out, _ = run(
        capsys, "settings", str(folder),
        "--set", "model.pin_fit_strategy=spread",
        "--set", "model.service_loops_per_wire=1",
        "--set", "segregation.forbid_pyro_with_other=no",
        "--set", "naming.pair_suffixes=+ -, P N",
        "--set", "model.readiness_blocking=Wires without a length, Wires without a gauge",
        "--set", "generation.wire_colour_by_signal=TX: Red",
        "--set", "naming.harness=H{n:03d}",
        "--set", "harness_plan.colour_rule=pin_code",
    )  # fmt: skip
    assert code == 0, out
    assert "model.pin_fit_strategy = spread" in out and "naming.pair_suffixes = + -, P N" in out
    assert out.rstrip().endswith("8 value(s) set.")
    p = load_project(folder).project
    assert p.config["naming"].values["pair_suffixes"] == [["+", "-"], ["P", "N"]]
    assert p.config["segregation"].values["forbid_pyro_with_other"] is False
    assert p.config["harness_plan"].values == {"colour_rule": "pin_code"}
    code, out, _ = run(capsys, "settings", str(folder), "--set", "model.pin_fit_strategy=spread")
    assert code == 0 and "(already set)" in out and "0 value(s) set." in out


def test_settings_set_refuses_one_and_changes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = tmp_path / "fs"
    api.create_project(folder, template="first-steps")
    before = {p.name: p.read_bytes() for p in (folder / "config").iterdir()}
    capsys.readouterr()
    code, _, err = run(
        capsys, "settings", str(folder), "--set", "model.pin_fit_strategy=spread",
        "--set", "model.pin_fit_strategy=bogus",
    )  # fmt: skip
    assert code == 1
    assert "error: config/model.json: pin_fit_strategy must be one of" not in err  # the kind first
    assert "How a run of pins is picked must be one of first_fit, last_fit, spread." in err
    assert "Nothing was changed." in err
    code, _, err = run(capsys, "settings", str(folder), "--set", 'naming.harness="H"')
    assert code == 1 and "put {n} in it" in err
    assert {p.name: p.read_bytes() for p in (folder / "config").iterdir()} == before
    code, _, err = run(capsys, "settings", str(folder), "--set", "harness_plan.colour=wire")
    assert code == 2 and "is not FILE.KEY=VALUE of a setting" in err
    code, _, err = run(capsys, "settings", str(folder), "--unset", "model.nothing")
    assert code == 2 and "is not FILE.KEY of a setting" in err


def test_settings_set_reads_a_file_with_at_and_takes_at_at_as_text(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = tmp_path / "fs"
    api.create_project(folder, template="first-steps")
    table = tmp_path / "map.json"
    table.write_text(json.dumps({"TXP": "TX+", "TXN": "TX-"}), encoding="utf-8")
    capsys.readouterr()
    code, out, _ = run(capsys, "settings", str(folder), "--set", f"naming.signal_map=@{table}")
    assert code == 0 and "naming.signal_map = TXP: TX+, TXN: TX-" in out
    code, out, _ = run(
        capsys, "settings", str(folder), "--set", "derating.contact_rating_key=@@rating"
    )
    assert code == 0 and "derating.contact_rating_key = @rating" in out
    code, _, err = run(
        capsys, "settings", str(folder), "--set", f"naming.signal_map=@{tmp_path / 'no.json'}"
    )
    assert code == 2 and "cannot read" in err
    bad = tmp_path / "bad.json"
    bad.write_text("TXP TX+", encoding="utf-8")
    code, _, err = run(capsys, "settings", str(folder), "--set", f"naming.signal_map=@{bad}")
    assert code == 2 and "does not hold a JSON value" in err


def test_settings_unset_gives_the_default_and_removes_the_harness_plan_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = tmp_path / "fs"
    api.create_project(folder, template="first-steps")
    assert main(["settings", str(folder), "--set", "harness_plan.notes=[\"One\"]",
                 "--set", "model.pin_fit_strategy=spread"]) == 0  # fmt: skip
    assert (folder / "config" / "harness_plan.json").exists()
    capsys.readouterr()
    code, out, _ = run(
        capsys, "settings", str(folder), "--unset", "harness_plan.notes",
        "--unset", "model.pin_fit_strategy",
    )  # fmt: skip
    assert code == 0 and "model.pin_fit_strategy = not set (the tool's default: first_fit)" in out
    assert not (folder / "config" / "harness_plan.json").exists()
    assert "pin_fit_strategy" not in load_project(folder).project.config["model"].values


def test_settings_lists_the_harness_plans_in_a_section_and_under_the_key_plan(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = tmp_path / "fs"
    api.create_project(folder, template="first-steps")
    assert main(["settings", str(folder), "--set", "harness_plan.colour_rule=pin_code"]) == 0
    capsys.readouterr()
    code, out, _ = run(capsys, "settings", str(folder))
    assert code == 0
    assert "config/harness_plan.json (the harness plans)" in out
    assert "  colour_rule = pin_code   [set by the project]" in out
    assert "  notes = none   [the tool's own default]" in out
    code, out, _ = run(capsys, "settings", str(folder), "--json")
    doc = json.loads(out)
    assert [r["id"] for r in doc["plan"]] == [s.id for s in settings.PLAN_SETTINGS]
    assert doc["plan"][0]["value"] == "pin_code" and doc["plan"][0]["origin"] == "project"
    assert not any(r["id"].startswith("harness_plan.") for r in doc["settings"])


def test_the_text_of_a_row_reads_back_to_the_same_value(tmp_path: Path) -> None:
    """*Settings > All settings* (pull request 3) shows `settings.edit_text` of the stored value; the
    planner reads that text back to the same value, so leaving a field unchanged changes nothing.
    The settings whose row edits them are those with no other place (`features.ROW_ONLY`)."""
    from harness_design_studio.core import features

    p = fresh(tmp_path)
    for s in settings.SETTINGS:
        if s.id not in features.ROW_ONLY:
            continue
        plan = configcheck.plan_set_value(p, s.file, s.key, good(s))
        assert plan.ok, (s.id, plan.error)
        if plan.ops:
            History(p).execute(f"Set {s.id}", plan.ops)
        stored = p.config[s.file].values.get(s.key)  # a flag that is off is not stored
        again = configcheck.plan_set_value(p, s.file, s.key, settings.edit_text(s, stored))
        assert again.ok and again.ops == [], (s.id, settings.edit_text(s, stored), again)
