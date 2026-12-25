# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The check that a plan is of the harness it is compared with (CHKF-06) with a team's own plan
line on the Cover (`plan.json` `cover_plan_line`, R104 TPL-24), found while building R180.

The check read the harness from the Cover line `<name> Harness Plan`. A team that writes its own
line, such as the flatsat bench kind's `FS-EGSE-{harness} Harness Plan`, got its own plan refused
(`W204.ods is the plan of FS-EGSE-W204, not of W204`), so `plan W204.yml --retest`, File > Retest
list… and the project retest failed for every harness of that kind. The plan names its harness
file on the sheet *Provenance* (`Harness file`): that is read first. EXAMPLE data only."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from test_plan_results import edit_test_sheet

from hds.adapter import load_harness
from hds.odf_read import OdsError
from hds.ods import plan_harness, read_project_retest, read_retest, write_plan

THREE = """\
connectors:
  J1: {pins: [1, 2, 3, 4], pinlabels: [PWR, RTN, SIG, SPARE]}
  J2: {pins: [1, 2, 3, 4], pinlabels: [PWR, RTN, SIG, SPARE]}
cables:
  W1: {wirecount: 3, colors: [RD, BK, WH], gauge: 0.5 mm2, length: 1, length_unit: m}
connections:
  - - J1: [1-3]
    - W1: [1-3]
    - J2: [1-3]
"""


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """W001 and W002 with the plan line `FS-EGSE-{harness} Harness Plan`, each plan filled in."""
    root = tmp_path / "project"
    (root / "config").mkdir(parents=True)
    plan = {"placeholder": False, "cover_plan_line": "FS-EGSE-{harness} Harness Plan"}
    (root / "config" / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
    for stem in ("W001", "W002"):
        (root / f"{stem}.yml").write_text(THREE, encoding="utf-8")
        write_plan(load_harness(root / f"{stem}.yml", None, root / "config"), root / f"{stem}.ods")
        edit_test_sheet(root / f"{stem}.ods", ["PASS"] * 6)
    return root


def test_the_own_plan_of_a_team_plan_line_is_compared(project: Path) -> None:
    view = load_harness(project / "W001.yml", None, project / "config")
    assert plan_harness(project / "W001.ods") == "W001"
    found = read_retest(view, project / "W001.ods")
    assert found.counts_text() == "0 new, 0 changed, 0 gone, 6 unchanged tests"
    rows = read_project_retest(project).rows
    assert [r.state_text() for r in rows] == ["plan up to date (6 unchanged tests)"] * 2


def test_the_plan_of_another_harness_is_still_refused(project: Path) -> None:
    view = load_harness(project / "W001.yml", None, project / "config")
    with pytest.raises(OdsError, match=r"W002\.ods is the plan of W002, not of W001"):
        read_retest(view, project / "W002.ods")
    shutil.copy(project / "W002.ods", project / "W001.ods")
    assert read_project_retest(project).rows[0].state == "cannot be read"
