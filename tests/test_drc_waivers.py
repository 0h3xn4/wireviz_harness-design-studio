# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The record of a waiver (audit 2026-12, AUD-14, decision D13): the text of the finding it
accepted, who accepted it and when. A waiver whose finding changed leaves the finding open and is
listed as changed since waived. EXAMPLE values only."""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import pytest
from test_drc_support import check, hits, pins
from test_schema import validate

from hds import schema
from hds.drc.report import CHANGED, waiver_for
from hds.meta import Meta, MetaError, Waiver

# lead.yml: J1:1, J1:2 (and others) have a wire; a level on some pins leaves the rest without
LEVELS = {"J1": {"1": {"level": "28V"}, "2": {"level": "28V"}, "3": {"level": "3V3"},
                 "4": {"level": "3V3"}, "5": {"level": "LVDS"}}}  # fmt: skip
MESSAGE = "J1: pin 6 has a wire but no level in the sidecar (pins.J1.<pin>.level)"


def _meta(**waiver: Any) -> dict[str, Any]:
    w = {"rule_id": "level-missing", "target": "J1", "reason": "EXAMPLE reason", **waiver}
    return {**pins(**copy.deepcopy(LEVELS)), "waivers": [w]}


def test_the_finding_text_is_the_one_of_the_fixture(tmp_path: Path) -> None:
    r = check(tmp_path, meta=pins(**LEVELS))
    assert [f.message for f in hits(r, "level-missing") if f.target == "J1"] == [MESSAGE]


def test_a_waiver_with_its_record_waives_the_finding_it_names(tmp_path: Path) -> None:
    r = check(tmp_path, meta=_meta(finding=MESSAGE, waived_by="A. Person", waived_on="2026-12-11"))
    assert [f.target for f in hits(r, "level-missing")] == ["J2"]
    [w] = [f for f in r.waived if f.target == "J1"]
    assert (w.waived_by, w.waived_on, w.waiver_recorded) == ("A. Person", "2026-12-11", True)
    d = w.to_dict()
    assert d["waived_by"] == "A. Person" and d["waived_on"] == "2026-12-11"
    assert d["waiver_records_finding"] is True
    assert "waived by A. Person on 2026-12-11 because: EXAMPLE reason" in r.to_text()
    assert r.ignored_waivers == []


def test_a_new_problem_on_the_waived_target_opens_the_finding_again(tmp_path: Path) -> None:
    """HF-05: a level is waived for pin 6; later pin 5 loses its level too."""
    meta = _meta(finding=MESSAGE, waived_by="A. Person", waived_on="2026-12-11")
    del meta["pins"]["J1"]["5"]
    r = check(tmp_path, meta=meta)
    [f] = [f for f in hits(r, "level-missing") if f.target == "J1"]
    assert "pins 5 and 6" in f.message
    assert [f.target for f in r.waived] == []
    [ig] = r.ignored_waivers
    assert ig.why == f"{CHANGED} (waived: {MESSAGE})"
    assert "the finding changed since it was waived, so it is open again" in r.to_text()


def test_a_waiver_without_a_record_still_works_and_says_so(tmp_path: Path) -> None:
    r = check(tmp_path, meta=_meta())
    [w] = [f for f in r.waived if f.target == "J1"]
    assert w.waiver_recorded is False and w.to_dict()["waiver_records_finding"] is False
    assert "the waiver does not record the finding it accepted" in r.to_text()


def test_a_waiver_on_an_error_stays_without_effect_with_a_record(tmp_path: Path) -> None:
    meta = {
        "pins": {"J1": {"3": {"direction": "out"}}, "J2": {"3": {"direction": "out"}}},
        "waivers": [{"rule_id": "wire-direction", "target": "C1:1", "reason": "EXAMPLE",
                     "finding": "anything"}],
    }  # fmt: skip
    r = check(tmp_path, meta=meta)
    assert "C1:1" in [f.target for f in hits(r, "wire-direction") if f.severity == "error"]
    [ig] = r.ignored_waivers
    assert ig.why == "an error cannot be waived; the finding stays open"


def test_waiver_for_records_the_finding_and_reads_back(tmp_path: Path) -> None:
    r = check(tmp_path, meta=pins(**LEVELS))
    [f] = [f for f in hits(r, "level-missing") if f.target == "J1"]
    w = waiver_for(f, "EXAMPLE reason", "A. Person", "2026-12-11")
    assert w == Waiver("level-missing", "J1", "EXAMPLE reason", MESSAGE, "A. Person", "2026-12-11")
    back = Meta.from_dict({"waivers": [w.to_dict()]})
    assert back.waivers == [w]
    assert Meta.from_dict({"waivers": [Waiver("a", "b", "c").to_dict()]}).waivers[0].to_dict() == {
        "rule_id": "a", "target": "b", "reason": "c"}  # fmt: skip


@pytest.mark.parametrize(
    ("extra", "error"),
    [
        ({"waived_on": "11.12.2026"}, "waivers[0].waived_on: give a day in the form 2026-12-31."),
        ({"waived_by": " "}, "waivers[0].waived_by: give a name that is not empty"),
        ({"finding": ["x"]}, "waivers[0].finding: give a text, not a list."),
        ({"by": "A. Person"}, "waivers[0]: a waiver has rule_id, target and reason, and may have"),
    ],
)
def test_the_waiver_record_is_strict(extra: dict[str, Any], error: str) -> None:
    raw = {"rule_id": "level-missing", "target": "J1", "reason": "EXAMPLE", **extra}
    with pytest.raises(MetaError, match=error.replace("[", r"\[").replace("]", r"\]")):
        Meta.from_dict({"waivers": [raw]})


def test_the_sidecar_schema_knows_the_waiver_record() -> None:
    s = schema.meta_schema()
    good = {"waivers": [{"rule_id": "x", "target": "J1", "reason": "EXAMPLE", "finding": "text",
                         "waived_by": "A. Person", "waived_on": "2026-12-11"}]}  # fmt: skip
    assert validate(good, s) == []
    assert validate({"waivers": [{"rule_id": "x", "target": "J1", "reason": "r"}]}, s) == []
    assert validate({"waivers": [{"rule_id": "x", "target": "J1", "reason": "r",
                                  "waived_on": "11.12.2026"}]}, s)  # fmt: skip
