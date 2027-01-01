# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The DRC report: the contract (`run_drc`, `DrcReport`, `Finding`, `NotChecked`), waivers, the
not-checked list and the rule registry."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from test_drc_support import check, reviewed, skipped

from hds.adapter import load_harness
from hds.drc import ANALYSES, RULES, Finding, NotChecked, run_drc
from hds.drc.context import ASSESSMENT_IDS
from hds.meta import Meta, MetaError

FIX = Path(__file__).parent / "fixtures"

RULE_IDS = [
    "pin-shared", "pin-shared-mark", "mate-mismatch", "pair-untwisted", "signal-unshielded",
    "level-conflict", "power-return-short", "joint-unmarked",
    "wire-direction", "wire-signal-mismatch", "wire-end-open", "current-over-contact",
    "current-over-wire", "voltage-drop",
    "current-unbalanced", "shield-wrong-end",
    "shield-place-not-stated", "shield-pin-missing", "shield-pin-wired", "category-mixed",
    "emc-mixed", "connector-lookalike", "part-unapproved", "part-number-unapproved",
    "depth-missing",
    "termination-unknown", "splice-undefined", "joint-wire-count", "shield-splice-count",
    "text-not-drawable", "bom-text-markup", "pdf-text-size",
    "connector-check-stale", "library-drift", "interface-tie",
    "box-connector-shared",
    "box-connector-unknown",
    "interface-shield-missing",
    "part-number-missing", "part-generic",
    "level-missing", "wire-colour", "pigtail-colour",
    "plan-ends", "part-unused", "length-missing", "gauge-unit-missing", "yaml-reads-as",
    "wireviz-warning",
    "connector-voltage", "wire-voltage", "temperature-margin",
    "mating-cycles", "connector-manufacturer", "wire-specification", "shield-bonding",
    "shield-parts", "emc-class-split", "power-return-adjacent", "bundle-current",
    "link-unpaired", "link-direction", "link-signal-mismatch", "link-power-return",
    "req-unknown",
]  # fmt: skip

REQUIREMENTS = {
    "mate-mismatch": "ECSS-Q-ST-30-11_0140054",
    "connector-lookalike": "ECSS-Q-ST-30-11_0140054",
    "part-unapproved": "ESCC3901-4.4",
    "part-number-unapproved": "ESCC3901-4.4",
    "current-over-contact": "ECSS-Q-ST-30-11_0140050",
    "current-over-wire": "ECSS-Q-ST-30-11_0140217",
    "shield-wrong-end": "ECSS-E-ST-20-07_0080041, ECSS-E-ST-20-07_0080042",
    "category-mixed": "ECSS-E-ST-20-07_0080034",
    "emc-mixed": "ECSS-E-ST-20-07_0080034",
    "connector-voltage": "ECSS-Q-ST-30-11_0140051, ECSS-Q-ST-30-11_0140058",
    "wire-voltage": "ECSS-Q-ST-30-11_0140213",
    "temperature-margin": "ECSS-Q-ST-30-11_0140051, ECSS-Q-ST-30-11_0140213",
    "mating-cycles": "ECSS-Q-ST-30-11_0140056, ECSS-Q-ST-30-11_0140061",
    "connector-manufacturer": "ECSS-Q-ST-30-11_0140055",
    "wire-specification": "ESCC3901-4.4",
    "shield-bonding": "ECSS-E-ST-20-07_0080041, ECSS-E-ST-20-07_0080042",
    "shield-parts": "ECSS-E-ST-20-07_0080039, ECSS-E-ST-20-07_0080040",
    "emc-class-split": "ECSS-E-ST-20-07_0080035",
    "power-return-adjacent": "ECSS-Q-ST-30-11_0140052",
    "bundle-current": "ECSS-Q-ST-30-11_0140217, ECSS-Q-ST-30-11_0140218",
}


def test_the_rules_keep_the_archive_ids_and_requirements() -> None:
    assert [r.id for r in RULES] == RULE_IDS
    for r in RULES:
        assert r.requirement == REQUIREMENTS.get(r.id, ""), r.id
        for req in r.requirements:
            assert re.fullmatch(r"ECSS-[QE]-ST-\d\d-\d\d_\d{7}|ESCC3901-4\.\d", req), req


def test_each_rule_names_only_ids_of_the_design_assessment_or_gives_a_reason() -> None:
    """STD-01: a rule names requirement IDs of the design assessment only; a rule that names none
    gives a written reason why it is a rule. The analyses name assessment IDs too."""
    allowed = set(ASSESSMENT_IDS)
    assert len(ASSESSMENT_IDS) == len(allowed) == 41
    for r in RULES:
        assert set(r.requirements) <= allowed, r.id
        if r.requirements:
            assert r.basis == "", f"{r.id}: names IDs and needs no other reason"
        else:
            assert len(r.basis.split()) >= 5, f"{r.id}: no written reason for a rule without an ID"
    for n in ANALYSES:
        assert set(n.requirement.split(", ")) <= allowed, n.rule_id


def test_each_rule_says_why_and_how_to_fix() -> None:
    """CHECK-01, DRC-02: each rule has a 'how to fix' text for a person; the tool fixes nothing."""
    for r in RULES:
        assert r.why.endswith(".") and r.fix.endswith("."), r.id
        assert r.fix[0].isupper() and len(r.fix.split()) >= 4, r.id


def test_a_finding_carries_how_to_fix_into_the_text_and_the_json(tmp_path: Path) -> None:
    meta = {"pins": {"J1": {"3": {"direction": "out"}}, "J2": {"3": {"direction": "out"}}}}
    r = check(tmp_path, meta=meta)
    f = next(f for f in r.findings if f.rule_id == "wire-direction")
    fix = next(x.fix for x in RULES if x.id == "wire-direction")
    assert f.fix == fix and f.to_dict()["fix"] == fix
    text = r.to_text()
    assert "How to fix (the tool changes nothing; a person makes the change):" in text
    assert f"  wire-direction: {fix}" in text
    assert text.count(f"  wire-direction: {fix}") == 1  # once for each rule, not for each finding


def test_the_bench_lead_runs_and_lists_what_was_not_checked() -> None:
    r = run_drc(load_harness(FIX / "bench.yml"))
    assert r.ok and r.errors == []
    # the bench lead names no part numbers and few levels: only the review rules warn, and
    # its splice S1 has no termination type (R97)
    assert {f.rule_id for f in r.warnings} == {
        "part-number-missing",
        "level-missing",
        "splice-undefined",
    }
    for n in ANALYSES:
        assert n in r.not_checked
    assert {n.rule_id for n in r.not_checked} >= {
        "thermal-analysis",
        "bundle-separation",
        "multipactor",
    }
    # the bench sidecar waives a wire-direction finding that does not occur
    [ig] = r.ignored_waivers
    assert ig.waiver.target == "C1:1" and ig.why == "the waiver matches no finding"


def test_the_report_is_json_ready_and_stable(tmp_path: Path) -> None:
    a = check(tmp_path).to_dict()
    b = check(tmp_path).to_dict()
    assert a == b
    assert json.loads(json.dumps(a)) == a
    assert list(a) == [
        "harness",
        "ok",
        "counts",
        "findings",
        "groups",
        "waived",
        "ignored_waivers",
        "not_checked",
        "rules",
        "provenance",
    ]
    assert a["counts"]["warnings"] == len(a["findings"])
    assert [x["rule_id"] for x in a["rules"]] == RULE_IDS


def test_findings_come_errors_first_then_in_rule_order(tmp_path: Path) -> None:
    meta = {"pins": {"J1": {"3": {"direction": "out"}}, "J2": {"3": {"direction": "out"}}}}
    r = check(tmp_path, meta=meta)
    sev = [f.severity for f in r.findings]
    assert sev == sorted(sev, key=lambda s: s != "error")
    assert r.findings[0].rule_id == "wire-direction" and r.findings[0].severity == "error"
    assert not r.ok


def test_the_text_report_lists_findings_waivers_and_not_checked(tmp_path: Path) -> None:
    meta = {
        "waivers": [
            {"rule_id": "pair-untwisted", "target": "C1:3+C1:4", "reason": "Short run (EXAMPLE)"}
        ]
    }
    text = check(tmp_path, meta=meta).to_text()
    assert text.startswith("Design rule check of lead:")
    assert "Findings:" in text and "WARNING wire-direction C1:1" in text
    assert "Waived (a person accepted these warnings):" in text
    assert "waived because: Short run (EXAMPLE)" in text
    assert "Not checked (silence here is not a pass):" in text
    assert "thermal-analysis [ECSS-Q-ST-30-11_0140215, ECSS-Q-ST-30-11_0140221]" in text


def test_a_waiver_needs_a_written_reason() -> None:
    with pytest.raises(MetaError, match="written reason"):
        Meta.from_dict(
            {"waivers": [{"rule_id": "pair-untwisted", "target": "C1:3+C1:4", "reason": " "}]}
        )


def test_a_waiver_for_another_target_waives_nothing(tmp_path: Path) -> None:
    meta = {"waivers": [{"rule_id": "pair-untwisted", "target": "C1:1+C1:2", "reason": "EXAMPLE"}]}
    r = check(tmp_path, meta=meta)
    assert r.waived == [] and any(f.rule_id == "pair-untwisted" for f in r.findings)
    assert r.ignored_waivers[0].why == "the waiver matches no finding"


def test_placeholder_and_invalid_config_values_are_not_checked(tmp_path: Path) -> None:
    meta = {"pins": {"J1": {"1": {"current_a": 1}}}}
    r = check(
        tmp_path,
        meta=meta,
        config={"derating": {"placeholder": True, "contact_current_factor": 0.5}},
    )
    assert any("placeholder" in s for s in skipped(r, "current-over-contact"))
    r = check(tmp_path, meta=meta, config=reviewed(derating={"contact_current_factor": 5}))
    assert any(
        "contact_current_factor must be a number above 0 and at most 1, not 5" in s
        for s in skipped(r, "current-over-contact")
    )


def test_a_rule_status_is_pass_fail_or_not_checked(tmp_path: Path) -> None:
    r = check(tmp_path)
    assert r.status("pair-untwisted") == "fail"
    assert r.status("mate-mismatch") == "pass"
    assert r.status("bundle-current") == "not_checked"
    assert r.status("no-such-rule") is None


def test_finding_and_not_checked_records() -> None:
    f = Finding("pair-untwisted", "warning", "C1:3+C1:4", "text", "")
    assert f.to_dict() == {
        "rule_id": "pair-untwisted", "severity": "warning", "target": "C1:3+C1:4",
        "message": "text", "requirement": "",
    }  # fmt: skip
    n = NotChecked("multipactor", "ECSS-Q-ST-30-11_0140060", "why")
    assert n.to_dict()["requirement"] == "ECSS-Q-ST-30-11_0140060"
