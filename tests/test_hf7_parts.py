# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Human factors audit 7, batch L3 (HF7-03): replacing a part by its listed number (the WireViz
`mpn`) also takes away the own part number (WireViz `pn`) and the sidecar `part_id` that name
the old part through its `parts.json` record, and the change list names them; with `--pn` the
given number is written instead. The rule `part-unapproved` warns when a `part_id`'s record has
another part number than the WireViz `mpn` of the item, so one wire is never two parts on the
BOM and the Production sheet. The flatsat parts and the invented ones are EXAMPLE data."""

from __future__ import annotations

import shutil
from dataclasses import replace
from pathlib import Path

import pytest
import yaml

from hds import part_replace
from hds.adapter import load_harness
from hds.cli import main
from hds.drc import run_drc
from hds.part_replace import Replacement, plan_replace, write_replace
from hds.yaml_writer import HarnessDoc

FLATSAT = Path(__file__).resolve().parents[1] / "src" / "hds" / "examples" / "flatsat"
OLD_PART = {"category": "wire", "manufacturer": "EXAMPLE", "part_number": "EX-W075"}


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    out = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, out)
    return out


def _cables(folder: Path) -> dict:
    return yaml.safe_load((folder / "W201.yml").read_text(encoding="utf-8"))["cables"]


def _wire_parts(folder: Path) -> list[str | None]:
    meta = load_harness(folder / "W201.yml").meta
    return [meta.wire(c, w).part_id for c, n in (("W1", 3), ("W2", 2)) for w in range(1, n + 1)]


def _unapproved(view_path: Path) -> list[tuple[str, str]]:
    report = run_drc(load_harness(view_path, None, view_path.parent / "config"))
    assert report.status("part-unapproved") != "not_checked", report.not_checked
    # the typed numbers are part-number-unapproved since review entry 3 of 6.38.0
    rules = ("part-unapproved", "part-number-unapproved")
    return [(f.target, f.message) for f in report.findings if f.rule_id in rules]


# ---- the replacement ---------------------------------------------------------------------------
def test_replacing_the_mpn_takes_away_the_own_number_and_the_part_id(flatsat: Path) -> None:
    """Fails before the fix: pn [FS-W075 x3] and five part_id FS-W075 stayed."""
    rep = Replacement("EX-W075", "EX-W075-NEW", manufacturer="ACME-INV")
    plan = plan_replace(flatsat, rep)
    assert [c.harness for c in plan.changes] == ["W201"]
    lines = plan.changes[0].lines
    assert "cable W1: pn FS-W075, FS-W075, FS-W075 -> (removed)" in lines
    assert "cable W2: pn FS-W075, FS-W075 -> (removed)" in lines
    assert "wire W1:1: sidecar part_id FS-W075 -> (removed)" in lines
    assert "wire W2:2: sidecar part_id FS-W075 -> (removed)" in lines
    assert plan.changes[0].refused == []
    write_replace(plan)
    cables = _cables(flatsat)
    for cid, n in (("W1", 3), ("W2", 2)):
        assert "pn" not in cables[cid]
        assert cables[cid]["mpn"] == ["EX-W075-NEW"] * n
        assert cables[cid]["manufacturer"] == ["ACME-INV"] * n
    assert _wire_parts(flatsat) == [None] * 5
    assert "FS-W075" not in (flatsat / "W201.meta.yaml").read_text(encoding="utf-8")
    # the replaced harness is no longer two parts; the typed number is in no record of
    # parts.json, so part-number-unapproved names it (HF9-04, D2; entry 3 of 6.38.0)
    found = _unapproved(flatsat / "W201.yml")
    assert [t for t, _ in found] == ["EX-W075-NEW"]
    assert "two different parts" not in found[0][1] and "no record" in found[0][1]


def test_a_given_own_number_is_written_in_place_of_the_old_one(flatsat: Path) -> None:
    rep = Replacement("EX-W075", "EX-W075-NEW", manufacturer="ACME-INV", pn="INV-075")
    write_replace(plan_replace(flatsat, rep))
    cables = _cables(flatsat)
    assert cables["W1"]["pn"] == ["INV-075"] * 3 and cables["W2"]["pn"] == ["INV-075"] * 2
    assert _wire_parts(flatsat) == [None] * 5


def test_replacing_by_a_part_of_parts_json_gives_every_wire_the_new_part_id() -> None:
    doc = HarnessDoc(
        {
            "connectors": {"J1": {"pins": [1, 2]}, "J2": {"pins": [1, 2]}},
            "cables": {
                "W1": {
                    "category": "bundle",
                    "wirecount": 2,
                    "length": 1,
                    "pn": ["FS-W075", "FS-W075"],
                    "mpn": ["EX-W075", "EX-W075"],
                }
            },
            "connections": [
                [{"J1": [n]}, {"W1": [n]}, {"J2": [n]}] for n in (1, 2)
            ],  # one wire per set, as the Workbench writes
        },
    )
    doc.set_wire("W1", 1, part_id="FS-W075")
    doc.set_wire("W1", 2, part_id="FS-W075")
    new = {"category": "wire", "manufacturer": "ACME", "part_number": "EX-W075-NEW"}
    lines = part_replace.apply_replace(
        doc, Replacement("EX-W075", "FS-W075B"), {"FS-W075": OLD_PART, "FS-W075B": new}
    )
    assert doc.cables["W1"]["pn"] == ["FS-W075B", "FS-W075B"]
    assert doc.cables["W1"]["mpn"] == ["EX-W075-NEW", "EX-W075-NEW"]
    assert [doc.meta.wire("W1", w).part_id for w in ("1", "2")] == ["FS-W075B", "FS-W075B"]
    assert "wire W1:2: sidecar part_id FS-W075 -> FS-W075B" in lines


def test_a_connector_named_by_its_mpn_loses_the_old_own_number_and_part_id() -> None:
    rec = {"category": "connector", "part_number": "EX-MD9S-01"}
    doc = HarnessDoc(
        {
            "connectors": {
                "J1": {"pins": [1], "pn": "FS-MD09-F", "mpn": "EX-MD9S-01"},
                "J2": {"pins": [1], "pn": "FS-MD09-F", "mpn": "EX-OTHER"},  # another part
            },
            "connections": [],
        }
    )
    doc.meta.connectors["J1"] = replace(doc.meta.connector("J1"), part_id="FS-MD09-F")
    lines = part_replace.apply_replace(
        doc, Replacement("EX-MD9S-01", "EX-MD9S-02"), {"FS-MD09-F": rec}
    )
    assert doc.connectors["J1"]["mpn"] == "EX-MD9S-02" and "pn" not in doc.connectors["J1"]
    assert doc.meta.connector("J1").part_id is None
    assert "connector J1: pn FS-MD09-F -> (removed)" in lines
    assert "connector J1: sidecar part_id FS-MD09-F -> (removed)" in lines
    # an item that does not use the old part number keeps its fields
    assert doc.connectors["J2"] == {"pins": [1], "pn": "FS-MD09-F", "mpn": "EX-OTHER"}


def test_a_bundle_element_of_another_part_keeps_its_own_number() -> None:
    """HF6-07 still holds: only the wires that were the old part change."""
    doc = HarnessDoc(
        {
            "connectors": {"J1": {"pins": [1, 2]}, "J2": {"pins": [1, 2]}},
            "cables": {
                "W1": {
                    "category": "bundle",
                    "wirecount": 2,
                    "length": 1,
                    "pn": ["FS-W075", "FS-W050"],
                    "mpn": ["EX-W075", "EX-W050"],
                }
            },
            "connections": [[{"J1": [1, 2]}, {"W1": [1, 2]}, {"J2": [1, 2]}]],
        }
    )
    part_replace.apply_replace(doc, Replacement("EX-W075", "EX-W075-NEW"), {"FS-W075": OLD_PART})
    assert doc.cables["W1"]["pn"] == ["", "FS-W050"]
    assert doc.cables["W1"]["mpn"] == ["EX-W075-NEW", "EX-W050"]


def test_the_command_lists_the_own_number_and_part_id_lines(
    flatsat: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    before = (flatsat / "W201.meta.yaml").read_bytes()
    code = main(
        [
            "parts",
            "replace",
            "EX-W075",
            "EX-W075-NEW",
            "--manufacturer",
            "ACME-INV",
            "--project",
            str(flatsat),
            "--dry-run",
        ]
    )
    out = capsys.readouterr().out
    assert code == 0
    assert "cable W1: pn FS-W075, FS-W075, FS-W075 -> (removed)" in out
    assert "wire W1:3: sidecar part_id FS-W075 -> (removed)" in out
    assert (flatsat / "W201.meta.yaml").read_bytes() == before


# ---- part-unapproved ---------------------------------------------------------------------------
def test_part_unapproved_warns_when_the_part_id_names_another_number(flatsat: Path) -> None:
    """Fails before the fix: the rule read only the part ID and passed."""
    assert _unapproved(flatsat / "W201.yml") == []
    # a coax: the one mpn of the cable names the conductor and its shield, not the wire part
    assert _unapproved(flatsat / "W207.yml") == []
    path = flatsat / "W201.yml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    data["cables"]["W1"]["mpn"] = ["EX-W075-NEW", "EX-W075", "EX-W075-NEW"]
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    found = _unapproved(path)
    # the BOM number is judged by itself too (CHK-A02): it is in no record of parts.json
    assert sorted(t for t, _m in found) == ["EX-W075-NEW", "W1"]
    message = dict(found)["W1"]
    assert "W1:1 and W1:3" in message and "FS-W075" in message
    assert "EX-W075" in message and "EX-W075-NEW" in message


def test_part_unapproved_warns_for_a_connector_with_another_number(tmp_path: Path) -> None:
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "parts.json").write_text(
        '{"placeholder": false, "parts": {"FS-MD09-F": {"category": "connector", '
        '"part_number": "EX-MD9S-01", "approval": "approved"}}}',
        encoding="utf-8",
    )
    path = tmp_path / "A.yml"
    path.write_text(
        "connectors:\n  J1:\n    mpn: EX-MD9S-02\n    pins: [1]\n"
        "  J2:\n    mpn: EX-MD9S-01\n    pins: [1]\n"
        "  J3:\n    pins: [1]\n"  # no mpn: nothing to compare
        "  X1:\n    pins: [1, 2, 3]\n"
        "cables:\n  W1:\n    wirecount: 3\n    length: 1\n"
        "connections:\n"
        "  - - J1: [1]\n    - W1: [1]\n    - X1: [1]\n"
        "  - - J2: [1]\n    - W1: [2]\n    - X1: [2]\n"
        "  - - J3: [1]\n    - W1: [3]\n    - X1: [3]\n",
        encoding="utf-8",
    )
    (tmp_path / "A.meta.yaml").write_text(
        "connectors:\n  J1:\n    part_id: FS-MD09-F\n  J2:\n    part_id: FS-MD09-F\n"
        "  J3:\n    part_id: FS-MD09-F\n",
        encoding="utf-8",
    )
    found = _unapproved(path)
    # the BOM number is judged by itself too (CHK-A02): it is in no record of parts.json
    assert sorted(t for t, _m in found) == ["EX-MD9S-02", "J1"]
    message = dict(found)["J1"]
    assert "EX-MD9S-01" in message and "EX-MD9S-02" in message
