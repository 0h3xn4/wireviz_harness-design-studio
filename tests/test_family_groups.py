# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The family-group worksheet (docs/FAMILY_GROUPS.md) cites only requirement IDs that a rule, a
check that is never done or the opt-in profile serves, names only rules that exist, and leaves the
family-group code of a project's parts to a person ("to fill in")."""

from __future__ import annotations

import re
from pathlib import Path

from hds import config
from hds.drc import ANALYSES, RULES

PAGE = Path(__file__).resolve().parents[1] / "docs" / "FAMILY_GROUPS.md"
REQ_ID = re.compile(r"\b(?:ECSS-[A-Z]-ST-\d\d-\d\d_\d{7}|ESCC\d{4}-[\d.]+\d)\b")


def _known_ids() -> set[str]:
    known = {req for r in RULES for req in r.requirements}
    known |= {req for a in ANALYSES for req in a.requirement.split(", ")}
    known |= {s.source for settings in config.PROFILE_SETTINGS.values() for s in settings}
    return known


def _rows() -> list[list[str]]:
    table = PAGE.read_text(encoding="utf-8").split("## The worksheet\n", 1)[1].split("\n## ", 1)[0]
    rows = [
        [c.strip() for c in line.strip().strip("|").split("|")]
        for line in table.splitlines()
        if line.startswith("| ") and not line.startswith("| ---")
    ]
    return rows[1:]


def test_the_worksheet_cites_only_known_requirement_ids() -> None:
    cited = set(REQ_ID.findall(PAGE.read_text(encoding="utf-8")))
    assert cited, "the worksheet cites no requirement ID"
    assert cited <= _known_ids(), sorted(cited - _known_ids())


def test_each_row_has_its_codes_and_leaves_the_part_code_to_a_person() -> None:
    rows = _rows()
    assert len(rows) >= 4
    for r in rows:
        assert len(r) == 6, r[0]
        codes = r[1]
        assert codes == "none" or re.fullmatch(r"\d\d-\d\d((, | to )\d\d-\d\d)*", codes), codes
        assert r[2] == "—" or REQ_ID.search(r[2]), r[0]
        assert r[5] == "to fill in", f"{r[0]}: the code of a part is for a person to fill in"


def test_the_worksheet_names_only_rules_that_exist() -> None:
    names = {r.id for r in RULES} | {a.rule_id for a in ANALYSES}
    for r in _rows():
        for word in re.findall(r"`([a-z]+(?:-[a-z]+)+)`", r[4]):
            assert word in names, f"{r[0]}: no rule {word}"
