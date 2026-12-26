# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""R161 check pass, batch G5, the rule part: CHK-A02 and CHK-A04 on a copy of the flatsat.

CHK-A02: a connector whose part ID is an approved part but whose BOM number (`mpn`) is the
number of a lab-use-only part got one finding, "the BOM and the Production sheet name two
different parts", that never said the BOM part was not approved; a waiver of that finding then
left the unapproved part in the BOM with no finding at all. The finding now says what the BOM
number is, and the BOM number is judged by itself (its own target), so the waiver of the
mismatch does not waive its approval.

CHK-A04: Save as device… named every harness that uses the device as showing library-drift;
`device_drift` names only those whose connector of the device differs from the library."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from hds.cli import main
from hds.library import load_library
from hds.library_users import device_drift
from hds.yaml_writer import HarnessDoc

FLATSAT = Path(__file__).resolve().parents[1] / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def fs(tmp_path: Path) -> Path:
    folder = tmp_path / "fs"
    shutil.copytree(FLATSAT, folder)
    return folder


def _bom_number(fs: Path, mpn: str) -> Path:
    w101 = fs / "W101.yml"
    doc = HarnessDoc.load(w101)
    doc.set_connector("OBC_J1", mpn=mpn)  # the part ID stays FS-DS09-F (approved)
    doc.save(w101)
    return w101


def _drc(w101: Path, capsys: pytest.CaptureFixture[str]) -> tuple[int, str]:
    code = main(["drc", str(w101), "--release"])
    return code, capsys.readouterr().out


def test_the_two_part_finding_says_what_the_bom_part_is(
    fs: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    w101 = _bom_number(fs, "EX-RIB28-W")  # the part number of FS-RIB28, lab use only
    code, out = _drc(w101, capsys)
    assert code == 1
    assert (
        "its part number in the BOM is EX-RIB28-W (the part FS-RIB28, which is 'lab use only', "
        "not approved): the BOM and the Production sheet name two different parts"
    ) in out
    assert "Part number EX-RIB28-W in the BOM (part FS-RIB28) is 'lab use only'" in out


def test_a_waiver_of_the_mismatch_does_not_waive_the_bom_part(
    fs: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    w101 = _bom_number(fs, "EX-RIB28-W")
    meta = fs / "W101.meta.yaml"
    meta.write_text(
        meta.read_text(encoding="utf-8")
        + "waivers:\n  - {rule_id: part-unapproved, target: OBC_J1, reason: typed wrong}\n",
        encoding="utf-8",
    )
    _code, out = _drc(w101, capsys)
    open_part, waived = out.split("Waived (a person accepted these warnings):")
    # a rule of its own that blocks no release (review list entry 3 of 6.38.0)
    assert (
        "WARNING part-number-unapproved EX-RIB28-W: Part number EX-RIB28-W in the BOM" in open_part
    )
    assert "part-unapproved OBC_J1: OBC_J1 names the part FS-DS09-F" in waived


def test_a_bom_number_in_no_record_is_named(fs: Path, capsys: pytest.CaptureFixture[str]) -> None:
    w101 = _bom_number(fs, "INV-DS09S-X")
    _, out = _drc(w101, capsys)
    assert "its part number in the BOM is INV-DS09S-X (in no record of config/parts.json)" in out
    assert "Part number INV-DS09S-X is in the BOM (1 place(s): OBC_J1) but in no record" in out


def test_an_approved_bom_number_is_one_finding(
    fs: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # the BOM names another approved part: the mismatch only, no second finding
    import json

    parts = json.loads((fs / "config" / "parts.json").read_text(encoding="utf-8"))["parts"]
    other = next(
        (k, v["part_number"])
        for k, v in parts.items()
        if v.get("approval") == "approved"
        and v.get("category") == "connector"
        and v.get("part_number") != "EX-DS09S-BS"
        and not v.get("unverified")
    )
    w101 = _bom_number(fs, other[1])
    _, out = _drc(w101, capsys)
    assert f"({'the approved part ' + other[0]})" in out
    assert f"Part number {other[1]} in the BOM" not in out


# ---- CHK-A04 -------------------------------------------------------------------------------------
def test_device_drift_names_only_the_harnesses_that_differ(fs: Path) -> None:
    lib = load_library(fs / "library")
    assert device_drift(fs, lib, "OBC") == []  # every harness matches the library
    w104 = fs / "W104.yml"
    doc = HarnessDoc.load(w104)
    cid = next(c for c in doc.connectors if (doc.meta.connector(c).library or "").startswith("OBC"))
    doc.set_connector(cid, subtype="EXAMPLE changed here")
    doc.save(w104)
    assert device_drift(fs, lib, "OBC") == ["W104"]
    assert device_drift(fs, lib, "NO_SUCH_EXAMPLE") == []
