# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Human factors audit 9, batch P2 (rules and types): a check that a setting switched off is
shown as not checked, not as passed, and a change of the types says what it changes.

- HF9-03 (D1): a kind whose *Takes a box connector alone* is unticked gives `box-connector-shared`
  as `not checked` with the reason (rule report and `blocks verify`), not a silent `pass`; the
  change list of the untick names the effect.
- HF9-04 (D2): a connector or wire with a typed manufacturer part number (WireViz `mpn`) that is
  in no record of `parts.json` and has no part ID is judged by `part-unapproved` (a release
  blocker); `parts replace` says when the typed number is not in the parts list.
- HF9-07: a kind renamed onto another kind that differs in the tick says so.
- HF9-18: a change of `config/types.json` names the entries it changes.
- HF9-19: `alone_on_box` put on a model says where it goes.

EXAMPLE data only (a copy of the flatsat example, invented part numbers)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from hds import types_edit
from hds.adapter import load_harness
from hds.block_verify import verify
from hds.blocks import FILE_NAME, load_blocks
from hds.cli import main
from hds.connection_list import load_views
from hds.drc import run_drc
from hds.drc.release import release_check
from hds.part_replace import Replacement, plan_replace
from hds.vocabulary import TypesError, from_dict, load_types, with_alone_on_box

ROOT = Path(__file__).resolve().parents[1]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"
SHARED = "box-connector-shared"
UNAPPROVED = "part-unapproved"
TYPED = "part-number-unapproved"  # the typed numbers, review list entry 3 of 6.38.0


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)
    return folder


def _move(folder: Path, name: str, old: str, new: str) -> None:
    meta = folder / f"{name}.meta.yaml"
    text = meta.read_text(encoding="utf-8")
    assert text.count(old) == 1, f"{old!r} in {meta.name}"
    meta.write_text(text.replace(old, new), "utf-8")


@pytest.fixture
def two_on_j2(flatsat: Path) -> Path:
    """W102 (Flatsat) moved onto PCDU J2, where W101 (Flatsat) is (AIT-01)."""
    _move(
        flatsat,
        "W102",
        "mates_device: PCDU\n    mates_connector: J3",
        "mates_device: PCDU\n    mates_connector: J2",
    )
    return flatsat


def _report(path: Path) -> object:
    return run_drc(load_harness(path, config_dir=path.parent / "config"))


def _status(report: object, rule: str) -> str | None:
    return report.status(rule)  # type: ignore[attr-defined]


def _untick(folder: Path, kind: str) -> types_edit.Plan:
    config = folder / "config"
    plan = types_edit.plan_change(config, with_alone_on_box(load_types(config), kind, False))
    types_edit.apply(plan)
    return plan


# ---- HF9-03 (D1): an unticked kind is not checked, not passed --------------------------------
def test_an_unticked_kind_gives_not_checked_with_the_reason(two_on_j2: Path) -> None:
    report = _report(two_on_j2 / "W102.yml")
    assert [f.rule_id for f in report.findings].count(SHARED) == 1  # type: ignore[attr-defined]
    _untick(two_on_j2, "Flatsat")
    report = _report(two_on_j2 / "W102.yml")
    assert SHARED not in [f.rule_id for f in report.findings]  # type: ignore[attr-defined]
    assert _status(report, SHARED) == "not_checked"
    [reason] = [n.reason for n in report.not_checked if n.rule_id == SHARED]  # type: ignore[attr-defined]
    assert "Flatsat" in reason and "Takes a box connector alone" in reason
    assert "PCDU J2 is also named by W101" in reason


def test_an_unticked_kind_without_a_second_harness_is_still_not_checked(flatsat: Path) -> None:
    _untick(flatsat, "Flatsat")
    report = _report(flatsat / "W101.yml")
    [reason] = [n.reason for n in report.not_checked if n.rule_id == SHARED]  # type: ignore[attr-defined]
    assert "also named" not in reason


def test_a_kind_that_is_no_model_by_default_still_passes(flatsat: Path) -> None:
    """TVAC, a kind that never took a box connector alone, is no setting that was switched off."""
    _move(flatsat, "W203", "kind: Bench", "kind: TVAC")
    report = _report(flatsat / "W203.yml")
    assert _status(report, SHARED) == "pass"


def test_blocks_verify_lists_the_unticked_box_connector(
    two_on_j2: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _untick(two_on_j2, "Flatsat")
    result = verify(load_blocks(two_on_j2 / FILE_NAME), load_views(two_on_j2))
    assert not [f for f in result.findings if f.code == SHARED]
    [n] = result.unchecked
    assert (n.code, n.target) == (SHARED, "PCDU J2")
    assert "W101 and W102" in n.message and "Takes a box connector alone" in n.message
    assert f"NOT CHECKED {SHARED} PCDU J2: " in result.text()
    assert result.data()["not_checked"] == [n.to_dict()]
    assert main(["blocks", "verify", str(two_on_j2)]) == 0
    assert f"NOT CHECKED {SHARED} PCDU J2" in capsys.readouterr().out


def test_the_untick_names_its_effect_in_the_change_list(flatsat: Path) -> None:
    plan = _untick(flatsat, "Flatsat")
    assert any(
        line.startswith("Flatsat: two Flatsat harnesses on one box connector no longer give")
        and SHARED in line
        for line in plan.lines
    ), plan.lines
    config = flatsat / "config"
    plan = types_edit.plan_change(config, with_alone_on_box(load_types(config), "Flatsat", True))
    assert any("now give" in line and SHARED in line for line in plan.lines), plan.lines


# ---- HF9-04 (D2): a typed part number that is in no record ------------------------------------
def test_a_typed_part_number_in_no_record_is_unapproved_and_blocks_no_release(
    flatsat: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Review list entry 3 of 6.38.0 (Burki: "no blocking, warning at best"): the typed number
    is a warning of the rule part-number-unapproved, which blocks no release, unless the team
    lists it in plan.json release_blockers. Fails before: it was part-unapproved, a blocker."""
    args = ["parts", "replace", "EX-DS09S-BS", "INV-DS09S-X", "--project", str(flatsat)]
    assert main([*args, "--manufacturer", "INVENT-CO"]) == 0
    out = capsys.readouterr().out
    assert "INV-DS09S-X is in no record of the parts list" in out
    assert TYPED in out and "blocks" not in out
    path = flatsat / "W102.yml"
    view = load_harness(path, config_dir=flatsat / "config")
    report = run_drc(view)
    assert not [f for f in report.findings if f.rule_id == UNAPPROVED]
    hits = [f for f in report.findings if f.rule_id == TYPED]
    assert [(f.target, f.severity) for f in hits] == [("INV-DS09S-X", "warning")]
    assert "ADCS_J1" in hits[0].message and "RW1_J1" in hits[0].message
    assert "parts.json" in hits[0].message
    assert TYPED not in [b.rule_id for b in release_check(view, report).blockers]
    # the team can make it a blocker again
    assert main(["config", str(flatsat / "config"), "--set", "plan.release_blockers",
                 f'["{TYPED}"]']) == 0  # fmt: skip
    view = load_harness(path, config_dir=flatsat / "config")
    report = run_drc(view)
    assert TYPED in [b.rule_id for b in release_check(view, report).blockers]
    assert main(["drc", str(path), "--release"]) == 1


def test_a_typed_part_number_of_an_approved_record_passes(flatsat: Path) -> None:
    """The mpn of an approved record of parts.json (by its part number) is approved."""
    assert main(["parts", "replace", "FS-DS09-F", "EX-DS09S-BS", "--project", str(flatsat)]) == 0
    view = load_harness(flatsat / "W102.yml", config_dir=flatsat / "config")
    assert view.meta.connector("ADCS_J1").part_id is None  # the item names no part ID now
    report = run_drc(view)
    assert not [f for f in report.findings if f.rule_id in (UNAPPROVED, TYPED)]


def test_the_plan_names_the_harnesses_where_the_number_is_unlisted(flatsat: Path) -> None:
    plan = plan_replace(flatsat, Replacement("EX-DS09S-BS", "INV-DS09S-X"))
    assert plan.new_unlisted == ["W101", "W102", "W103"]
    plan = plan_replace(flatsat, Replacement("EX-DS09S-BS", "FS-DS15-F"))  # a part ID
    assert plan.new_unlisted == []


def test_the_shipped_flatsat_gains_no_finding() -> None:
    for name, view in load_views(FLATSAT):
        cfg = load_harness(FLATSAT / name, config_dir=FLATSAT / "config")
        found = [f for f in run_drc(cfg).findings if f.rule_id in (UNAPPROVED, TYPED)]
        assert not found, (name, view)


# ---- HF9-07: a merge of two kinds that differ in the tick -------------------------------------
def test_a_merge_onto_a_kind_without_the_tick_says_so(flatsat: Path) -> None:
    plan = types_edit.plan_rename(flatsat, flatsat / "config", "harness_kinds", "Bench", "TVAC")
    n = sum(
        1 for p in flatsat.glob("*.meta.yaml") if "kind: Bench" in p.read_text(encoding="utf-8")
    )
    want = (
        f"Bench took a box connector alone and TVAC does not: {SHARED} no longer counts its {n} "
        "harnesses (tick Takes a box connector alone on TVAC to keep it)"
    )
    assert want in plan.lines, plan.lines


def test_a_merge_onto_a_kind_with_the_tick_says_so(flatsat: Path) -> None:
    plan = types_edit.plan_rename(flatsat, flatsat / "config", "harness_kinds", "TVAC", "Bench")
    assert any(
        line.startswith("Bench takes a box connector alone and TVAC did not") for line in plan.lines
    ), plan.lines


def test_a_plain_rename_carries_the_tick_with_no_line(flatsat: Path) -> None:
    plan = types_edit.plan_rename(flatsat, flatsat / "config", "harness_kinds", "Bench", "Rig")
    assert not [line for line in plan.lines if "box connector alone" in line]


# ---- HF9-18: the change list names the changed entries ---------------------------------------
def test_a_types_change_names_the_entries_it_changes(flatsat: Path) -> None:
    plan = _untick(flatsat, "Bench")
    assert "config/types.json: harness_kinds.Bench.alone_on_box: true -> (not set)" in plan.lines
    plan = _untick(flatsat, "Flatsat")
    assert "config/types.json: harness_kinds.Flatsat.alone_on_box: (not set) -> false" in (
        plan.lines
    )


def test_a_rewrite_in_the_standard_layout_is_named(flatsat: Path) -> None:
    plan = _untick(flatsat, "Bench")
    assert any("standard layout" in line for line in plan.lines), plan.lines
    plan = _untick(flatsat, "Flatsat")  # the file is in the standard layout now
    assert not any("standard layout" in line for line in plan.lines), plan.lines


def test_kind_alone_on_the_command_line_names_the_entry(
    flatsat: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["types", "kind-alone", "Bench", "no", str(flatsat)]) == 0
    out = capsys.readouterr().out
    assert "harness_kinds.Bench.alone_on_box: true -> (not set)" in out


# ---- HF9-19: alone_on_box on a model ----------------------------------------------------------
def test_alone_on_box_on_a_model_says_where_it_goes() -> None:
    with pytest.raises(TypesError) as got:
        from_dict({"models": {"Flatsat": {"name": "flatsat", "alone_on_box": False}}})
    text = str(got.value)
    assert "models.Flatsat.alone_on_box" in text and "harness_kinds.Flatsat" in text


def test_the_place_it_goes_is_read(tmp_path: Path) -> None:
    data = {"models": {"Flatsat": {}}, "harness_kinds": {"Flatsat": {"alone_on_box": False}}}
    (tmp_path / "types.json").write_text(json.dumps(data), encoding="utf-8")
    assert not load_types(tmp_path).alone_on_box("Flatsat")
