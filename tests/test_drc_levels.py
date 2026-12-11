# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""level-conflict compares levels by voltage where both are plain voltages, and lists the levels it
cannot compare as not checked (audit 2026-12, AUD-06, decision D6). EXAMPLE values only."""

from __future__ import annotations

from pathlib import Path

import pytest
from test_drc_support import check_text, hits, pins, reviewed, skipped

from hds.drc.context import Voltage, level_voltage, level_volts

YML = """
connectors:
  J1: {pins: [1, 2]}
  J2: {pins: [1, 2]}
cables:
  W1: {wirecount: 2, gauge: 24 AWG, length: 1}
connections:
  - - J1: [1, 2]
    - W1: [1, 2]
    - J2: [1, 2]
"""
SEG = reviewed(segregation={"level_pairs_to_separate": [["28V", "5V"]]})


def _levels(a: str, b: str) -> dict[str, object]:
    return pins(J1={"1": {"level": a}}, J2={"1": {"level": b}})


@pytest.mark.parametrize("level", ["+28 V", "28VDC", "28 Vdc", "28.0V", " 28v "])
def test_another_spelling_of_a_level_is_compared_by_its_voltage(tmp_path: Path, level: str) -> None:
    r = check_text(tmp_path, YML, meta=_levels(level, "5V"), config=SEG)
    [f] = hits(r, "level-conflict")
    assert f.target == "W1:1" and f.severity == "error"
    assert f"(level {level.strip()})" in f.message


def test_the_spelling_of_the_lower_level_is_compared_too(tmp_path: Path) -> None:
    r = check_text(tmp_path, YML, meta=_levels("28V", "+5 VDC"), config=SEG)
    assert [f.target for f in hits(r, "level-conflict")] == ["W1:1"]


def test_levels_that_may_meet_pass(tmp_path: Path) -> None:
    r = check_text(tmp_path, YML, meta=_levels("+28 V", "28V"), config=SEG)
    assert hits(r, "level-conflict") == []
    r = check_text(tmp_path, YML, meta=_levels("12V", "5V"), config=SEG)
    assert hits(r, "level-conflict") == []
    assert not any("not compared" in s for s in skipped(r, "level-conflict"))


def test_a_negative_voltage_is_not_its_positive_twin(tmp_path: Path) -> None:
    seg = reviewed(segregation={"level_pairs_to_separate": [["-15V", "5V"]]})
    r = check_text(tmp_path, YML, meta=_levels("15V", "5V"), config=seg)
    assert hits(r, "level-conflict") == []
    r = check_text(tmp_path, YML, meta=_levels("-15 VDC", "5V"), config=seg)
    assert [f.target for f in hits(r, "level-conflict")] == ["W1:1"]


def test_a_level_word_still_matches_as_a_word(tmp_path: Path) -> None:
    seg = reviewed(segregation={"level_pairs_to_separate": [["LVDS", "28V"]]})
    r = check_text(tmp_path, YML, meta=_levels(" lvds", "+28 V"), config=seg)
    assert [f.target for f in hits(r, "level-conflict")] == ["W1:1"]


def test_a_level_that_cannot_be_compared_is_not_checked(tmp_path: Path) -> None:
    meta = pins(J1={"1": {"level": "28 Volt"}, "2": {"level": "3V3"}}, J2={"1": {"level": "5V"},
                "2": {"level": "5V"}})  # fmt: skip
    r = check_text(tmp_path, YML, meta=meta, config=SEG)
    assert hits(r, "level-conflict") == []
    assert skipped(r, "level-conflict") == [
        "Signal levels were not compared for 2 pin(s) (J1:1 (28 Volt), J1:2 (3V3)): the level is "
        "no word of config/segregation.json level_pairs_to_separate and no plain voltage such as "
        "28V, +28 V or 5VDC"
    ]
    assert r.status("level-conflict") == "not_checked"


def test_a_mate_compares_levels_by_voltage_too(tmp_path: Path) -> None:
    yml = """
connectors:
  J1: {pins: [1], subtype: male}
  P1: {pins: [1], subtype: female}
connections:
  - - J1: [1]
    - -->
    - P1: [1]
"""
    meta = pins(J1={"1": {"level": "+28 V"}}, P1={"1": {"level": "5VDC"}})
    r = check_text(tmp_path, yml, meta=meta, config=SEG)
    assert [f.target for f in hits(r, "level-conflict")] == ["J1:1+P1:1"]


def test_level_voltage_reads_plain_voltages_only() -> None:
    assert level_voltage("+28 V") == Voltage(28.0, "+")
    assert level_voltage("-15V") == Voltage(15.0, "-")
    for word in ("3V3", "±15V", "1kV", "LVTTL", "28VAC", "", None):
        assert level_voltage(word) is None, word
    assert level_volts("-15V") == 15.0  # the size, for the rating rules (unchanged)
