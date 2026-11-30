# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""5.2.0, pull request 6 (design section 5.1): `waive` lists the waivers, waives an open warning
with a reason, and takes a waiver back, with the exit codes of `deviation` (2 for an unknown
finding or a missing reason, 1 for a refusal) and `--json`; the scripting interface has `waive`,
`remove_waiver` and `list_waivers`. Run on a copy of `overrides-and-deviations`, which has one
waiver, two deviations and open warnings."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from harness_design_studio import api
from harness_design_studio.cli.main import main
from harness_design_studio.core import templates
from harness_design_studio.core.io.loader import load_project

WAIVED = "connector-lookalike.PCDU1-J01"
OPEN = "part-unapproved.EX-MICROD-15-F"
DEVIATION = "current-over-wire.W002-001"
REASON = "EXAMPLE: the part is approved on the programme list"


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    f = tmp_path / "od"
    templates.create_project(f, "overrides-and-deviations")
    return f


def run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, str, str]:
    code = main(list(argv))
    out = capsys.readouterr()
    return code, out.out, out.err


def test_waive_lists_the_waivers_and_not_the_deviations(
    folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, out, _ = run(capsys, "waive", str(folder))
    assert code == 0
    assert f"WAIVED {WAIVED} (connector-lookalike)" in out and "reason: EXAMPLE" in out
    assert DEVIATION not in out
    code, out, _ = run(capsys, "waive", str(folder), "--json")
    doc = json.loads(out)
    assert doc["action"] == "list" and doc["count"] == 1
    assert doc["waivers"][0]["id"] == WAIVED and doc["waivers"][0]["fits"] is True


def test_waive_records_a_waiver_and_remove_takes_it_back(
    folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, out, _ = run(capsys, "waive", str(folder), OPEN, "--reason", REASON)
    assert code == 0 and f"WAIVED {OPEN}" in out
    waiver = load_project(folder).project.waivers[OPEN]
    assert waiver.justification == REASON
    code, out, _ = run(capsys, "waive", str(folder), OPEN, "--remove", "--json")
    doc = json.loads(out)
    assert code == 0 and doc["action"] == "remove" and doc["finding"] == OPEN
    assert OPEN not in load_project(folder).project.waivers


def test_the_exit_codes_of_waive(folder: Path, capsys: pytest.CaptureFixture[str]) -> None:
    before = (folder / "logical").stat().st_mtime_ns
    code, _, err = run(capsys, "waive", str(folder), "no-such.finding", "--reason", REASON)
    assert code == 2 and "there is no finding" in err
    code, _, err = run(capsys, "waive", str(folder), OPEN)
    assert code == 2 and "needs a reason" in err
    code, _, err = run(capsys, "waive", str(folder), OPEN, "--reason", "short")
    assert code == 1 and "at least 10 characters" in err
    code, _, err = run(capsys, "waive", str(folder), DEVIATION, "--reason", REASON)
    assert code == 1 and "deviation" in err
    code, _, err = run(capsys, "waive", str(folder), DEVIATION, "--remove")
    assert code == 1 and "deviation --remove" in err
    code, _, err = run(capsys, "waive", str(folder), "nothing.here", "--remove")
    assert code == 2 and "there is no waiver" in err
    assert OPEN not in load_project(folder).project.waivers
    assert (folder / "logical").stat().st_mtime_ns == before


def test_a_waiver_that_no_longer_fits_is_listed_and_replaced(
    folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    project = load_project(folder).project
    old = project.waivers[WAIVED]
    project.waivers[WAIVED] = old.model_copy(update={"finding_hash": "0" * 12})
    api.save_project(project, folder)
    code, out, _ = run(capsys, "waive", str(folder))
    assert "no longer fits" in out
    code, out, _ = run(capsys, "waive", str(folder), WAIVED, "--reason", REASON)
    assert code == 0
    code, out, _ = run(capsys, "waive", str(folder), "--json")
    (w,) = json.loads(out)["waivers"]
    assert w["fits"] is True and w["reason"] == REASON


def test_the_scripting_interface_waives_lists_and_takes_back(folder: Path) -> None:
    report = api.waive(folder, OPEN, REASON, author="Test Person")
    assert report.action == "record" and report.waivers[0].id == OPEN
    assert report.waivers[0].reason == REASON  # (`by` needs a journal; this project keeps none)
    assert {w.id for w in api.list_waivers(folder)} == {WAIVED, OPEN}
    assert api.remove_waiver(folder, OPEN).action == "remove"
    assert {w.id for w in api.list_waivers(folder)} == {WAIVED}
    with pytest.raises(api.EditError, match="deviation"):
        api.waive(folder, DEVIATION, REASON)
