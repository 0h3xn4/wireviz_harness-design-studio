# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The rule report groups its findings (R104 TPL-06): by severity, rule and part or connector,
errors first, then the design rules, then the review of the plan data. A large group of warnings
is one line of the text report with its count and first targets; the JSON report keeps each
finding and lists the groups with all their targets; a waiver still names one target. EXAMPLE
names and values only."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from test_drc_support import check_text, hits, reviewed

from hds.drc.report import FIRST_TARGETS, SHOW_EACH

N = 8  # one-wire cables, each from J1 to J2, none with a length


def harness(n: int = N) -> str:
    pins = list(range(1, n + 1))
    cables = "".join(f"  W{i}: {{wirecount: 1, colors: [WH]}}\n" for i in pins)
    conns = "".join(f"  - [{{J1: [{i}]}}, {{W{i}: [1]}}, {{J2: [{i}]}}]\n" for i in pins)
    return (
        "connectors:\n"
        f"  J1: {{pins: {pins}, pinlabels: [{', '.join(f'S{i}' for i in pins)}]}}\n"
        f"  J2: {{pins: {pins}, pinlabels: [{', '.join(f'S{i}' for i in pins)}]}}\n"
        f"cables:\n{cables}connections:\n{conns}"
    )


def generic_meta(n: int = N) -> dict[str, Any]:
    """Wires 1 to n-1 of the generic part EX-WIRE-A, the last one of EX-WIRE-B."""
    wires = {f"W{i}": {"1": {"part_id": "EX-WIRE-A" if i < n else "EX-WIRE-B"}} for i in
             range(1, n + 1)}  # fmt: skip
    return {"wires": wires}


PARTS = reviewed(parts={"parts": {"EX-WIRE-A": {"generic": True}, "EX-WIRE-B": {"generic": True}}})


def test_a_large_group_of_warnings_is_one_line_of_the_text_report(tmp_path: Path) -> None:
    r = check_text(tmp_path, harness())
    assert len(hits(r, "length-missing")) == N  # each finding stays in the report
    text = r.to_text()
    lines = [x for x in text.splitlines() if "length-missing" in x and "WARNING" in x]
    assert lines == [
        f"  WARNING length-missing: {N} findings on W1, W2, W3 and {N - FIRST_TARGETS} more; the "
        "first: Cable W1 has no length: the BOM orders 0 m of it and the cut list has no length "
        "to cut"
    ]
    assert "drc --json and the Check window list each" in text and "\nFindings:\n" in text


def test_a_small_group_and_errors_are_listed_one_by_one(tmp_path: Path) -> None:
    r = check_text(tmp_path, harness(SHOW_EACH))
    lines = [x for x in r.to_text().splitlines() if x.startswith("  WARNING length-missing")]
    assert len(lines) == SHOW_EACH
    [g] = [g for g in r.groups() if g.rule_id == "length-missing"]
    assert not g.folded


def test_generic_parts_are_grouped_by_part(tmp_path: Path) -> None:
    r = check_text(tmp_path, harness(), generic_meta(), PARTS)
    groups = {g.group: g for g in r.groups() if g.rule_id == "part-generic"}
    assert set(groups) == {"EX-WIRE-A", "EX-WIRE-B"}
    assert groups["EX-WIRE-A"].targets == [f"W{i}" for i in range(1, N)]
    assert groups["EX-WIRE-A"].folded and not groups["EX-WIRE-B"].folded
    text = r.to_text()
    assert f"WARNING part-generic EX-WIRE-A: {N - 1} findings on W1, W2, W3 and" in text
    assert f"WARNING part-generic W{N}: The wires W{N}:1 (EX-WIRE-B)" in text


def test_the_json_report_keeps_each_finding_and_lists_the_groups(tmp_path: Path) -> None:
    r = check_text(tmp_path, harness(), generic_meta(), PARTS)
    data = json.loads(json.dumps(r.to_dict()))
    assert len([f for f in data["findings"] if f["rule_id"] == "length-missing"]) == N
    [g] = [g for g in data["groups"] if g["rule_id"] == "length-missing"]
    assert g == {
        "severity": "warning",
        "rule_id": "length-missing",
        "group": "",
        "count": N,
        "targets": [f"W{i}" for i in range(1, N + 1)],
    }
    generic = [f for f in data["findings"] if f["rule_id"] == "part-generic"]
    assert {f["group"] for f in generic} == {"EX-WIRE-A", "EX-WIRE-B"}


def test_errors_come_first_then_design_rules_then_the_review_of_the_data(tmp_path: Path) -> None:
    yml = harness().replace("pinlabels: [S1,", "pinlabels: [X1,", 1)  # W1: S1 to X1 by name
    meta = {"pins": {"J1": {"2": {"role": "power"}}, "J2": {"2": {"role": "return"}}}}
    r = check_text(tmp_path, yml, meta)
    rules = [g.rule_id for g in r.groups()]
    assert rules[0] == "power-return-short"
    assert rules.index("wire-signal-mismatch") < rules.index("length-missing")
    assert r.review_rules and "length-missing" in r.review_rules


def test_a_waiver_still_names_one_target_of_a_group(tmp_path: Path) -> None:
    meta = {"waivers": [{"rule_id": "length-missing", "target": "W2", "reason": "EXAMPLE"}]}
    r = check_text(tmp_path, harness(), meta)
    assert [f.target for f in r.waived] == ["W2"]
    [g] = [g for g in r.groups() if g.rule_id == "length-missing"]
    assert "W2" not in g.targets and len(g.targets) == N - 1
