# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The rules on the build data of the sidecar: depth-missing (WIRE-09), the shield ends
shield-place-not-stated, shield-pin-missing and shield-pin-wired (OUT-17), and the check of a
connector against its ICD, connector-check-stale (LIB-08). Names and days are EXAMPLE data."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml
from test_drc_support import check, hits, skipped

from hds.adapter import load_harness, view_of
from hds.cli import main
from hds.drc import DrcReport, connector_hash, run_drc
from hds.meta import Meta, MetaError

# ---- depth-missing (WIRE-09) ---------------------------------------------------------------------


def conns(**records: dict[str, Any]) -> dict[str, Any]:
    return {"connectors": records}


def test_a_face_end_without_a_depth_is_reported(tmp_path: Path) -> None:
    r = check(tmp_path, "power.yml", meta=conns(J1={"length_to": "face"}, J2={"length_to": "rear"}))
    [f] = hits(r, "depth-missing")
    assert f.target == "J1" and f.severity == "warning"
    assert f.message == (
        "The lengths at J1 are measured to the face of the connector (length_to: face), but the "
        "sidecar gives no depth_mm: the length of the wire inside the connector is not known"
    )
    assert skipped(r, "depth-missing") == []


def test_a_face_end_with_a_depth_and_a_rear_end_pass(tmp_path: Path) -> None:
    meta = conns(J1={"length_to": "face", "depth_mm": 12.5}, J2={"length_to": "rear"})
    r = check(tmp_path, "power.yml", meta=meta)
    assert hits(r, "depth-missing") == [] and r.status("depth-missing") == "pass"


def test_a_connector_without_length_to_is_not_checked(tmp_path: Path) -> None:
    r = check(tmp_path, "power.yml", meta=conns(J1={"length_to": "face", "depth_mm": 10}))
    assert hits(r, "depth-missing") == []
    assert skipped(r, "depth-missing") == [
        "The sidecar does not say where the lengths at J2 are measured to "
        "(connectors.<connector>.length_to), so a missing depth was not looked for"
    ]
    assert r.status("depth-missing") == "not_checked"


# ---- shield ends (OUT-17) ------------------------------------------------------------------------

SHIELDED = {
    "metadata": {"title": "Shielded lead (EXAMPLE)"},
    "connectors": {"J1": {"pins": [1, 2, 3, 4]}, "J2": {"pins": [1, 2, 3, 4]}},
    "cables": {"C1": {"wirecount": 2, "colors": ["WH", "BU"], "shield": True}},
    "connections": [[{"J1": [1, 2]}, {"C1": [1, 2]}, {"J2": [1, 2]}]],
}


def run(tmp_path: Path, meta: dict[str, Any], harness: dict[str, Any] = SHIELDED) -> DrcReport:
    yml = tmp_path / "shielded.yml"
    yml.write_text(yaml.safe_dump(harness, sort_keys=False), encoding="utf-8")
    side = tmp_path / "shielded.meta.yaml"
    side.write_text(yaml.safe_dump(meta), encoding="utf-8")
    return run_drc(load_harness(yml, meta_path=side))


def shield(**fields: Any) -> dict[str, Any]:
    return {"wires": {"C1": {"s": fields}}}


def test_a_pigtail_without_its_pin_is_reported(tmp_path: Path) -> None:
    r = run(tmp_path, shield(shield_end_a="pigtail", shield_end_b="backshell_360"))
    [f] = hits(r, "shield-place-not-stated")
    assert f.target == "C1:s/a" and f.severity == "warning"
    assert f.message == (
        "The shield of C1 ends in a pigtail at end a at J1, but the sidecar does not say on "
        "which pin it lands (shield_pin_a)"
    )


def test_a_pigtail_on_a_free_pin_passes_every_shield_check(tmp_path: Path) -> None:
    r = run(tmp_path, shield(shield_end_a="pigtail", shield_pin_a="3", shield_end_b="floating"))
    for rule in ("shield-place-not-stated", "shield-pin-missing", "shield-pin-wired"):
        assert hits(r, rule) == [] and r.status(rule) == "pass", rule


def test_a_shield_pin_the_connector_lacks_is_reported(tmp_path: Path) -> None:
    r = run(tmp_path, shield(shield_end_a="pigtail", shield_end_b="pigtail", shield_pin_b="9"))
    [f] = hits(r, "shield-pin-missing")
    assert f.target == "C1:s/b"
    assert f.message == (
        "The shield of C1 lands at end b on pin 9 of J2 (shield_pin_b), but J2 has no pin 9"
    )
    assert [x.target for x in hits(r, "shield-place-not-stated")] == ["C1:s/a"]


def test_a_shield_pin_with_a_wire_is_reported(tmp_path: Path) -> None:
    r = run(tmp_path, shield(shield_end_a="pigtail", shield_pin_a="2"))
    [f] = hits(r, "shield-pin-wired")
    assert f.target == "C1:s/a"
    assert (
        f.message == "The shield of C1 lands at end a on pin J1:2, where the wire C1:2 ends as well"
    )


def test_a_shield_pin_wired_can_be_waived(tmp_path: Path) -> None:
    meta = shield(shield_end_a="pigtail", shield_pin_a="2")
    meta["waivers"] = [{"rule_id": "shield-pin-wired", "target": "C1:s/a", "reason": "EXAMPLE"}]
    r = run(tmp_path, meta)
    assert hits(r, "shield-pin-wired") == [] and [f.target for f in r.waived] == ["C1:s/a"]


def test_wires_that_disagree_on_the_shield_pin_are_not_checked(tmp_path: Path) -> None:
    meta = {"wires": {"C1": {"1": {"shield_pin_a": "3"}, "s": {"shield_pin_a": "4"}}}}
    r = run(tmp_path, meta)
    assert hits(r, "shield-pin-missing") == []
    assert skipped(r, "shield-pin-missing") == [
        "Shield of C1 not checked: the wires of C1 state different shield pins at end a"
    ]


def test_a_shield_pin_at_an_end_with_two_connectors_is_not_checked(tmp_path: Path) -> None:
    harness = {
        **SHIELDED,
        "connectors": {**SHIELDED["connectors"], "J3": {"pins": [1]}},
        "connections": [
            [{"J1": [1]}, {"C1": [1]}, {"J2": [1]}],
            [{"J3": [1]}, {"C1": [2]}, {"J2": [2]}],
        ],
    }
    r = run(tmp_path, shield(shield_end_a="pigtail", shield_pin_a="3"), harness)
    assert skipped(r, "shield-pin-wired") == [
        "The shield pin of C1 at end a was not checked: the end is at J1 and J3"
    ]


def test_a_cable_without_a_shield_has_no_shield_findings(tmp_path: Path) -> None:
    r = check(tmp_path, "power.yml", meta={"wires": {"W1": {"1": {"shield_pin_a": "9"}}}})
    for rule in ("shield-place-not-stated", "shield-pin-missing", "shield-pin-wired"):
        assert hits(r, rule) == [] and skipped(r, rule) == []


# ---- connector-check-stale (LIB-08) --------------------------------------------------------------

LEAD = {
    "metadata": {"title": "Checked lead (EXAMPLE)"},
    "connectors": {
        "J1": {"type": "D-sub", "subtype": "female", "pins": [1, 2], "pinlabels": ["+28V", "RTN"]},
        "J2": {"pins": [1, 2], "pinlabels": ["+28V", "RTN"]},
    },
    "cables": {"W1": {"wirecount": 2, "colors": ["RD", "BK"]}},
    "connections": [[{"J1": [1, 2]}, {"W1": [1, 2]}, {"J2": [1, 2]}]],
}
ICD = {"icd_doc": "ICD-EXAMPLE-001", "icd_version": "2"}


def checked(data: dict[str, Any] = LEAD, meta: dict[str, Any] | None = None) -> dict[str, Any]:
    """A sidecar in which a person recorded a check of J1 (EXAMPLE) with the hash of now."""
    side = Meta.from_dict({"connectors": {"J1": ICD}, **(meta or {})})
    digest = connector_hash(view_of(data, side), "J1")
    record = {**ICD, "checked_by": "EXAMPLE", "checked_on": "2026-12-01", "checked_sha256": digest}
    return {**(meta or {}), "connectors": {"J1": record}}


def drc(data: dict[str, Any], meta: dict[str, Any]) -> DrcReport:
    return run_drc(view_of(data, Meta.from_dict(meta)))


def test_a_check_that_still_matches_passes(tmp_path: Path) -> None:
    r = drc(LEAD, checked())
    assert hits(r, "connector-check-stale") == [] and r.status("connector-check-stale") == "pass"


def test_a_changed_pin_label_or_pin_data_makes_the_check_stale() -> None:
    meta = checked()
    renamed = yaml.safe_load(yaml.safe_dump(LEAD))
    renamed["connectors"]["J1"]["pinlabels"] = ["+28V", "GND"]
    [f] = hits(drc(renamed, meta), "connector-check-stale")
    assert f.target == "J1" and f.severity == "warning"
    assert f.message.startswith(
        "J1 was checked by EXAMPLE on 2026-12-01 against ICD-EXAMPLE-001 version 2, but it "
        "changed since: the recorded hash is "
    )
    with_level = {**meta, "pins": {"J1": {"1": {"level": "28V"}}}}
    assert [x.target for x in hits(drc(LEAD, with_level), "connector-check-stale")] == ["J1"]


def test_what_the_hash_does_not_cover_keeps_the_check() -> None:
    meta = checked()
    other = yaml.safe_load(yaml.safe_dump(LEAD))
    other["cables"]["W1"]["colors"] = ["WH", "BU"]  # the wires are not in the hash
    meta["connectors"]["J1"]["depth_mm"] = 7.5  # nor the build data
    meta["layout"] = {"J1": {"x": 10, "y": 20}}
    assert hits(drc(other, meta), "connector-check-stale") == []
    assert (
        hits(drc(LEAD, {**meta, "pins": {"J2": {"1": {"level": "28V"}}}}), "connector-check-stale")
        == []
    )


def test_the_hash_is_the_sha256_of_the_documented_record() -> None:
    import hashlib
    import json

    from hds.drc.build_rules import connector_record

    view = view_of(LEAD, Meta.from_dict({"connectors": {"J1": ICD}}))
    c = view.connector("J1")
    assert c is not None
    record = connector_record(c)
    assert record == {
        "type": "D-sub",
        "subtype": "female",
        "pins": [["1", "+28V"], ["2", "RTN"]],
        "pin_data": {},
        "icd_doc": "ICD-EXAMPLE-001",
        "icd_version": "2",
        "part_id": None,
        "mates_device": None,
        "mates_connector": None,
        "rows": None,
    }
    text = json.dumps(record, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    assert connector_hash(view, "J1") == hashlib.sha256(text.encode()).hexdigest()
    with pytest.raises(KeyError):
        connector_hash(view, "J9")


def test_an_incomplete_check_record_is_reported() -> None:
    meta = {"connectors": {"J1": {**ICD, "checked_by": "EXAMPLE"}}}
    [f] = hits(drc(LEAD, meta), "connector-check-stale")
    assert f.message.startswith(
        "The check record of J1 is not complete: checked_on and checked_sha256 are missing."
    )


def test_without_a_check_record_the_rule_is_not_checked() -> None:
    r = drc(LEAD, {"connectors": {"J1": ICD}})
    assert skipped(r, "connector-check-stale") == [
        "No connector records a check against its ICD (sidecar checked_by, checked_on and "
        "checked_sha256)"
    ]


def test_the_check_fields_are_strict() -> None:
    good = Meta.from_dict(yaml.safe_load("connectors: {J1: {checked_on: 2026-12-01}}"))
    assert good.connectors["J1"].checked_on == "2026-12-01"  # a YAML date is kept as text
    assert good.to_dict() == {"connectors": {"J1": {"checked_on": "2026-12-01"}}}
    upper = Meta.from_dict({"connectors": {"J1": {"checked_sha256": "AB" * 32}}})
    assert upper.connectors["J1"].checked_sha256 == "ab" * 32
    for field, value, words in (
        ("checked_on", "2026-13-01", "give a day in the form 2026-12-31"),
        ("checked_on", "1 December 2026", "give a day in the form 2026-12-31"),
        ("checked_sha256", "abc", "give a SHA-256 hash of 64 hexadecimal characters"),
        ("checked_sha256", "g" * 64, "give a SHA-256 hash of 64 hexadecimal characters"),
        ("checked_by", ["a"], "give a text"),
    ):
        with pytest.raises(MetaError, match=words):
            Meta.from_dict({"connectors": {"J1": {field: value}}})


def test_the_command_prints_the_hash_to_record(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    yml = tmp_path / "lead.yml"
    yml.write_text(yaml.safe_dump(LEAD, sort_keys=False), encoding="utf-8")
    side = tmp_path / "lead.meta.yaml"
    side.write_text(yaml.safe_dump({"connectors": {"J1": ICD}}), encoding="utf-8")
    assert main(["drc", str(yml), "--connector-hash", "J1"]) == 0
    digest = connector_hash(load_harness(yml), "J1")
    assert capsys.readouterr().out == f"connectors.J1.checked_sha256: {digest}\n"
    assert main(["drc", str(yml), "--connector-hash", "J9"]) == 2
    assert "There is no connector J9 in lead." in capsys.readouterr().err


def test_no_tool_writes_the_check_fields() -> None:
    """Only a person sets checked_by, checked_on and checked_sha256: no module of hds names
    them except the sidecar schema, the rule that reads them, the Workbench labels (a person
    types the values; the texts are in gui/strings.py) and the command that prints the hash (it
    writes no file)."""
    src = Path(__file__).resolve().parents[1] / "src" / "hds"
    # the Inspector names the hash where it offers to copy it (inspector_sections.py, R132); the
    # sidecar schema is the package hds.meta (R160): its records and its docstring
    allowed = {
        "meta/__init__.py",
        "meta/records.py",
        "build_rules.py",
        "inspector_sections.py",
        "strings.py",
        "harness_commands.py",
    }
    for path in src.rglob("*.py"):
        if path.name in allowed or path.relative_to(src).as_posix() in allowed:
            continue
        text = path.read_text(encoding="utf-8")
        for field in ("checked_by", "checked_on", "checked_sha256"):
            assert field not in text, f"{path.relative_to(src)} names {field}"
