# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The line check of a link after the human factors audit HF4 (batch H6):
- HF4-04: one wire counts for at most one line of the interface type. A return wire named
  `+28V_RTN` is the line `RTN`, not also `+28V`, so a harness that has only the return wire gives
  `link-line-missing` for `+28V`; a line found by a part of a name only is named.
Each test fails on 6.31.0. All values are EXAMPLE data."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from hds.block_verify import verify
from hds.blocks import FILE_NAME, load_blocks
from hds.connection_list import load_views
from hds.signal_names import BUILT_IN, assign_lines

FLATSAT = Path(__file__).resolve().parents[1] / "src" / "hds" / "examples" / "flatsat"
POWER = ["+28V", "RTN"]


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    out = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, out)
    path = out / "config" / "types.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["interface_types"]["power"]["lines"] = POWER
    path.write_text(json.dumps(data), encoding="utf-8")
    return out


def _only_return_wire(folder: Path, name: str) -> None:
    """W103 (PCDU to camera, IF-5) with the supply wire forgotten: only pin 3, named `name`."""
    path = folder / "W103.yml"
    text = path.read_text(encoding="utf-8").replace("RTN_CAM", name)
    old = "- - PCDU_J4: [1, 3]\n  - W1: [1, 2]\n  - CAMERA_J1: [1, 3]\n"
    assert old in text
    path.write_text(
        text.replace(old, "- - PCDU_J4: [3]\n  - W1: [2]\n  - CAMERA_J1: [3]\n"), encoding="utf-8"
    )


def _if5(folder: Path):  # type: ignore[no-untyped-def]
    result = verify(load_blocks(folder / FILE_NAME), load_views(folder))
    found = [f for f in result.findings if f.code == "link-line-missing" and f.target == "IF-5"]
    p = result.planned_of("IF-5")
    assert p is not None and len(p.line_checks) == 1
    return found, p.line_checks[0]


@pytest.mark.parametrize(
    ("signals", "given"),
    [
        (["+28V_RTN"], {"RTN": "+28V_RTN"}),  # the return only: +28V has no wire
        (["+28V_RTN_CAM"], {"RTN": "+28V_RTN_CAM"}),  # not the supply either
        (["+28V", "RTN"], {"+28V": "+28V", "RTN": "RTN"}),
        (["+28V_CAM", "RTN_CAM"], {"+28V": "+28V_CAM", "RTN": "RTN_CAM"}),
        (["+28V_RTN", "+28V_CAM"], {"+28V": "+28V_CAM", "RTN": "+28V_RTN"}),
        (["RTN"], {"RTN": "RTN"}),
    ],
)
def test_one_wire_carries_one_line(signals: list[str], given: dict[str, str]) -> None:
    got = {w.line: w.signal for w in assign_lines(POWER, signals, BUILT_IN)}
    assert got == given


def test_one_name_never_satisfies_two_lines() -> None:
    assert [w.line for w in assign_lines(["GND", "GND_SHIELD"], ["GND_SHIELD"])] == ["GND_SHIELD"]
    assert len(assign_lines(["TX+", "TX-"], ["TX+"])) == 1


def test_the_return_wire_alone_leaves_the_supply_missing(flatsat: Path) -> None:
    """Fails on 6.31.0: `+28V_RTN` counted for +28V and RTN, IF-5 showed all found."""
    _only_return_wire(flatsat, "+28V_RTN")
    found, check = _if5(flatsat)
    assert check.missing == ("+28V",)
    assert check.parts == (("RTN", "+28V_RTN"),)  # named in the side panel
    assert len(found) == 1 and "no wire for +28V in W103" in found[0].message


def test_the_warning_names_the_line_that_is_really_missing(flatsat: Path) -> None:
    """Fails on 6.31.0: `+28V_RTN_CAM` was taken for +28V and the warning named RTN."""
    _only_return_wire(flatsat, "+28V_RTN_CAM")
    found, check = _if5(flatsat)
    assert check.missing == ("+28V",)
    assert "no wire for +28V in W103" in found[0].message


def test_both_wires_still_carry_both_lines(flatsat: Path) -> None:
    found, check = _if5(flatsat)
    assert not found and check.missing == ()
    assert check.parts == (("+28V", "+28V_CAM"), ("RTN", "RTN_CAM"))


def test_the_shipped_flatsat_stays_clean() -> None:
    result = verify(load_blocks(FLATSAT / FILE_NAME), load_views(FLATSAT))
    assert not [f for f in result.findings if f.code == "link-line-missing"]
