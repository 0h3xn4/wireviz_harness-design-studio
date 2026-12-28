# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The values that only the printed plan can take are counted apart (HF10-03): the flatsat,
"checked clean and ready for release", always counted 3 values to fill in (the Location of a
splice on Workmanship), which no field of the Workbench can take. The list keeps them; the
count, the summary and the JSON say them apart. And the pin data moves with a wire end only
when asked (`HarnessDoc.move_pin_data`, HF10-04). All values are EXAMPLE data."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from hds.adapter import load_harness
from hds.example_copy import EXAMPLES
from hds.ods import plan_value_count, plan_values
from hds.open_values import count_values, count_values_apart, read_open_values
from hds.yaml_writer import DocError, HarnessDoc

FLATSAT = EXAMPLES / "flatsat"


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    out = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, out)
    return out


def test_the_flatsat_counts_0_values_and_3_on_the_printed_plan(flatsat: Path) -> None:
    found = read_open_values(flatsat)
    assert (found.values, found.on_paper) == (0, 3)
    assert found.summary().startswith(
        "0 values to fill in; 3 values only on the printed plan (W104.yml 1, W201.yml 1, "
        "W206.yml 1); 0 rules are not checked"
    )
    w104 = next(h for h in found.harnesses if h.file == "W104.yml")
    assert [r.missing for r in w104.rows] == ["Location"]  # the list keeps the row
    assert "W104.yml: 0 values to fill in, 1 only on the printed plan, 0 rules" in found.to_text()
    data = json.loads(found.json())
    assert (data["values"], data["values_on_paper"]) == (0, 3)
    assert (
        data["harnesses"][[h["file"] for h in data["harnesses"]].index("W104.yml")][
            "values_on_paper"
        ]
        == 1
    )


def test_the_quick_count_splits_as_the_list_does(flatsat: Path) -> None:
    view = load_harness(flatsat / "W104.yml", None, flatsat / "config")
    assert count_values_apart(view) == (0, 1)
    assert count_values(view) == 0
    assert plan_value_count(view) == len(plan_values(view)) == 1  # Start here counts both


def test_move_pin_data_takes_the_signal_and_the_sidecar_data(flatsat: Path) -> None:
    doc = HarnessDoc.load(flatsat / "W203.yml")
    assert doc.pin_has_data("PCDU_J8", "3") and not doc.pin_has_data("PCDU_J8", "2")
    doc.move_pin_data("PCDU_J8", "3", "2")
    assert doc.signals("PCDU_J8") == {"1": "+BAT", "2": "RTN_BAT"}
    assert doc.meta.pins["PCDU_J8"]["2"].role == "return" and "3" not in doc.meta.pins["PCDU_J8"]
    with pytest.raises(DocError):
        doc.move_pin_data("PCDU_J8", "2", "1")  # +BAT has data of its own: never written over
    doc.save(flatsat / "W203.yml")
    view = load_harness(flatsat / "W203.yml")  # still pure WireViz
    assert view.harness is not None
