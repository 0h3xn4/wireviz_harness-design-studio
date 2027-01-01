# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""VAL2-06: wires of equal length written in other units group into one cable.

Two wires of 1500 mm and 1.5 m were refused ("The wires have different lengths ... A cable has
one length"), though the lengths are equal (validation part 2, W-03). Now the lengths are
compared in metres; the cable takes the first wire's form. Lengths that differ, or that are in a
unit WireViz holds but HDS does not convert (ft), are refused as before. EXAMPLE values."""

from __future__ import annotations

from pathlib import Path

import pytest

from hds.yaml_writer import DocError, HarnessDoc

FIX = Path(__file__).parent / "fixtures"


def _doc(second: dict[str, object]) -> HarnessDoc:
    doc = HarnessDoc.load(FIX / "bench.yml")
    doc.cables["W1"].update({"length": 1500, "length_unit": "mm"})
    doc.cables["W2"].pop("length_unit", None)
    doc.cables["W2"].update(second)
    return doc


@pytest.mark.parametrize(
    "second",
    [{"length": 1.5, "length_unit": "m"}, {"length": 1.5}, {"length": 150, "length_unit": "cm"}],
)
def test_equal_lengths_in_other_units_group(second: dict[str, object]) -> None:
    doc = _doc(second)
    name = doc.group_wires([("W1", 1), ("W2", 1)])
    assert (doc.cables[name]["length"], doc.cables[name]["length_unit"]) == (1500, "mm")


@pytest.mark.parametrize(
    "second", [{"length": 1.2, "length_unit": "m"}, {"length": 4.92, "length_unit": "ft"}]
)
def test_other_lengths_are_still_refused(second: dict[str, object]) -> None:
    doc = _doc(second)
    before = doc.to_yaml()
    with pytest.raises(DocError, match="different lengths"):
        doc.group_wires([("W1", 1), ("W2", 1)])
    assert doc.to_yaml() == before
