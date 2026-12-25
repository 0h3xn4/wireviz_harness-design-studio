# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""R175 batch K3: the R174 check pass finding CHKF-06 (R-CHKF-06).

`plan W001.yml --retest --plan W002.ods` compared W001 with the plan of another harness of the
same connectors and passed as "0 changed, 6 unchanged" with W002's results. The plan names its
harness on its Cover (`W002 Harness Plan`): now the retest refuses it and says whose plan it
is. EXAMPLE data only."""

from __future__ import annotations

from pathlib import Path

import pytest

from hds.adapter import load_harness
from hds.cli import main
from hds.odf_read import OdsError
from hds.ods import plan_harness, read_retest, write_plan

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


def _two(tmp_path: Path) -> tuple[Path, Path]:
    w1, w2 = tmp_path / "W001.yml", tmp_path / "W002.yml"
    w1.write_text(THREE, encoding="utf-8")
    w2.write_text(THREE.replace("gauge: 0.5", "gauge: 0.25"), encoding="utf-8")
    write_plan(load_harness(w1), tmp_path / "W001.ods")
    write_plan(load_harness(w2), tmp_path / "W002.ods")
    return w1, w2


def test_the_plan_names_its_harness(tmp_path: Path) -> None:
    _two(tmp_path)
    assert plan_harness(tmp_path / "W001.ods") == "W001"
    assert plan_harness(tmp_path / "W002.ods") == "W002"


def test_a_plan_of_another_harness_is_refused(tmp_path: Path) -> None:
    w1, _ = _two(tmp_path)
    with pytest.raises(OdsError, match=r"W002\.ods is the plan of W002, not of W001"):
        read_retest(load_harness(w1), tmp_path / "W002.ods")
    read_retest(load_harness(w1), tmp_path / "W001.ods")  # its own plan is read


def test_the_command_line_refuses_it_and_writes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    w1, _ = _two(tmp_path)
    code = main(["plan", str(w1), "--retest", "--plan", str(tmp_path / "W002.ods")])
    assert code != 0
    assert "W002.ods is the plan of W002, not of W001" in capsys.readouterr().err
    assert not list(tmp_path.glob("*.retest-*"))
