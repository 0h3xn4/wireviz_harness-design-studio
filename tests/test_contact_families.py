# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""R95: contact ratings by connector family (`parts.json` `families`), the two levels of
`current-over-contact` (error above the rating, warning above the derated limit) and the opt-in
profile `mil-dtl-83513`. All part numbers, patterns and numbers here are EXAMPLE values, except
the profile's, which come from the cited specification."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from test_drc_support import check_text, hits, reviewed, skipped

from hds.config import (
    PROFILE_SETTINGS,
    PROFILES,
    ConfigError,
    check_file,
    load_config,
    plan_edits,
    profile_kept,
    settable,
    write_profile,
)

MICRO = "mil-dtl-83513"
FAMILY = "Micro-D (MIL-DTL-83513)"

YML = """\
connectors:
  J1:
    type: EXAMPLE-MICRO-9
    mpn: M83513/EX-A01
    pins: [1, 2, 3]
  J2:
    type: EXAMPLE-MICRO-9
    pins: [1, 2, 3]
cables:
  W1:
    wirecount: 3
    colors: [RD, BK, WH]
connections:
  - - J1: [1, 2, 3]
    - W1: [1, 2, 3]
    - J2: [1, 2, 3]
"""
FAMILIES = {
    "EXAMPLE micro": {
        "match": ["m83513/*"],  # the case of a pattern does not matter
        "ratings": {"contact_current_a": 3},
        "description": "EXAMPLE family for the tests",
    },
    "EXAMPLE type": {"match": ["EXAMPLE-MICRO-*"], "ratings": {"contact_current_a": 2}},
}


def _pins(**currents: float) -> dict[str, Any]:
    return {"pins": {"J1": {p: {"current_a": a} for p, a in currents.items()}}}


def _run(
    tmp_path: Path,
    meta: dict[str, Any],
    factor: float | None = 0.5,
    parts: dict[str, Any] | None = None,
) -> Any:
    derating: dict[str, Any] = {} if factor is None else {"contact_current_factor": factor}
    parts_file = {"families": FAMILIES} if parts is None else parts
    return check_text(tmp_path, YML, meta, reviewed(derating=derating, parts=parts_file))


# ---- where the rating comes from -------------------------------------------------------------


def test_the_family_rating_is_used_when_the_part_has_none(tmp_path: Path) -> None:
    r = _run(tmp_path, _pins(**{"1": 1.4, "2": 2}))
    [f] = hits(r, "current-over-contact")
    assert f.target == "J1:2" and f.severity == "warning"
    assert "family EXAMPLE micro" in f.message  # matched on the WireViz mpn, first in the file
    assert "2 A" in f.message and "1.5 A" in f.message and "3 A" in f.message
    assert "0.5" in f.message
    assert r.status("current-over-contact") == "fail"


def test_a_family_matches_the_wireviz_type_and_the_part_id(tmp_path: Path) -> None:
    meta = {"pins": {"J2": {"1": {"current_a": 2.5}}}}
    [f] = hits(_run(tmp_path, meta), "current-over-contact")
    assert f.target == "J2:1" and f.severity == "error" and "family EXAMPLE type" in f.message
    families = {"EXAMPLE id": {"match": ["EX-CONN-*"], "ratings": {"contact_current_a": 1}}}
    meta = {"connectors": {"J2": {"part_id": "EX-CONN-9"}}, **meta}
    [f] = hits(_run(tmp_path, meta, parts={"families": families}), "current-over-contact")
    assert "family EXAMPLE id" in f.message


def test_the_part_rating_wins_over_the_family(tmp_path: Path) -> None:
    parts = {
        "families": FAMILIES,
        "parts": {"EX-CONN-A": {"ratings": {"contact_current_a": 10}}},
    }
    meta = {"connectors": {"J1": {"part_id": "EX-CONN-A"}}, **_pins(**{"1": 4})}
    r = _run(tmp_path, meta, parts=parts)
    assert hits(r, "current-over-contact") == []
    assert r.status("current-over-contact") == "pass"
    meta = {"connectors": {"J1": {"part_id": "EX-CONN-A"}}, **_pins(**{"1": 6})}
    [f] = hits(_run(tmp_path, meta, parts=parts), "current-over-contact")
    assert f.severity == "warning" and "part EX-CONN-A" in f.message


def test_without_a_part_or_family_the_pin_is_not_checked(tmp_path: Path) -> None:
    meta = {"pins": {"J2": {"1": {"current_a": 9}}}}
    r = _run(tmp_path, meta, parts={"parts": {}})
    assert hits(r, "current-over-contact") == []
    [reason] = skipped(r, "current-over-contact")
    assert "J2:1" in reason and "families" in reason


# ---- the two levels ---------------------------------------------------------------------------


def test_above_the_rating_is_an_error(tmp_path: Path) -> None:
    [f] = hits(_run(tmp_path, _pins(**{"3": 3.5})), "current-over-contact")
    assert f.target == "J1:3" and f.severity == "error"
    assert "3.5 A" in f.message and "rating" in f.message and "family EXAMPLE micro" in f.message
    assert "Pin 3 of J1" in f.message


def test_between_the_derated_limit_and_the_rating_is_a_warning(tmp_path: Path) -> None:
    r = _run(tmp_path, _pins(**{"1": 1.5, "2": 3}))  # at the limit and at the rating: pass/warn
    [f] = hits(r, "current-over-contact")
    assert f.target == "J1:2" and f.severity == "warning"
    assert "derated" in f.message


def test_the_warning_can_be_waived_the_error_not(tmp_path: Path) -> None:
    meta = {
        **_pins(**{"1": 2, "2": 4}),
        "waivers": [
            {"rule_id": "current-over-contact", "target": "J1:1", "reason": "EXAMPLE"},
            {"rule_id": "current-over-contact", "target": "J1:2", "reason": "EXAMPLE"},
        ],
    }
    r = _run(tmp_path, meta)
    assert [f.target for f in r.waived] == ["J1:1"]
    assert [f.target for f in hits(r, "current-over-contact")] == ["J1:2"]


def test_without_a_factor_the_rating_is_checked_and_derating_is_not(tmp_path: Path) -> None:
    r = _run(tmp_path, _pins(**{"1": 2.5, "2": 3.5}), factor=None)
    [f] = hits(r, "current-over-contact")
    assert f.target == "J1:2" and f.severity == "error"
    [reason] = skipped(r, "current-over-contact")
    assert "contact_current_factor" in reason and "config/derating.json" in reason
    assert "derat" in reason


def test_without_a_derating_file_the_rating_is_still_checked(tmp_path: Path) -> None:
    config = {"parts": {"placeholder": False, "families": FAMILIES}}
    r = check_text(tmp_path, YML, _pins(**{"1": 4}), config)
    [f] = hits(r, "current-over-contact")
    assert f.severity == "error"
    assert any("contact_current_factor" in s for s in skipped(r, "current-over-contact"))


# ---- the families in parts.json ---------------------------------------------------------------


def test_families_is_a_key_of_parts_json_that_a_person_can_set(tmp_path: Path) -> None:
    assert "families" in settable("parts")
    plan = plan_edits(tmp_path, [("parts.families", json.dumps(FAMILIES))])
    plan.write()
    data = json.loads((tmp_path / "parts.json").read_text(encoding="utf-8"))
    assert data["families"] == FAMILIES
    load_config(tmp_path)  # the loader takes it


@pytest.mark.parametrize(
    ("families", "message"),
    [
        ([], "families: give a mapping"),
        ({" ": {"match": ["A*"], "ratings": {"contact_current_a": 1}}}, "name"),
        ({"F": {"match": "A*", "ratings": {"contact_current_a": 1}}}, "families.F.match"),
        ({"F": {"match": [], "ratings": {"contact_current_a": 1}}}, "families.F.match"),
        ({"F": {"match": [""], "ratings": {"contact_current_a": 1}}}, "families.F.match"),
        ({"F": {"match": ["A*"]}}, "families.F.ratings"),
        ({"F": {"match": ["A*"], "ratings": {}}}, "families.F.ratings"),
        ({"F": {"match": ["A*"], "ratings": {"contact_current_a": "3"}}}, "contact_current_a"),
        ({"F": {"match": ["A*"], "ratings": {"contact_current_a": -1}}}, "contact_current_a"),
        ({"F": {"match": ["A*"], "ratings": {"contact_current_a": True}}}, "contact_current_a"),
        ({"F": {"match": ["A*"], "ratings": {"x": 1}, "maker": "EX"}}, "families.F.maker"),
        ({"F": {"match": ["A*"], "ratings": {"x": 1}, "description": ""}}, "description"),
    ],
)
def test_an_invalid_family_is_refused_with_a_clear_message(families: Any, message: str) -> None:
    with pytest.raises(ConfigError, match="parts.json") as err:
        check_file("parts", {"families": families})
    assert message in str(err.value)


def test_a_bad_family_is_refused_by_config_set(tmp_path: Path) -> None:
    bad = json.dumps({"F": {"match": "A*", "ratings": {"contact_current_a": 1}}})
    with pytest.raises(ConfigError, match="parts.families"):
        plan_edits(tmp_path, [("parts.families", bad)])
    assert not (tmp_path / "parts.json").exists()


# ---- the opt-in profile mil-dtl-83513 ---------------------------------------------------------


def test_the_profile_is_listed_and_cites_its_source() -> None:
    assert MICRO in PROFILES
    [s] = PROFILE_SETTINGS[MICRO]
    assert s.file == "parts" and s.key == f"families.{FAMILY}"
    assert s.value == {"match": ["M83513/*"], "ratings": {"contact_current_a": 3}}
    assert f"{s.source}: {s.note}" == (
        "Glenair, Inc., Micro-D Performance Specifications (High Performance Micro-D Connectors "
        "and Cables), page A-12, Rev. 12.07.20, 3.1.5 Current rating; not a value of "
        "MIL-DTL-83513H, which gives no contact current rating: current rating 3.0 A per "
        "contact, continuous duty from -55 degC to +150 degC, tested to EIA-364-70 (maker's "
        "rating; check the rating of your maker)"
    )


def test_the_profile_writes_the_family_with_its_source(tmp_path: Path) -> None:
    (tmp_path / "parts.json").write_text(
        json.dumps(
            {
                "placeholder": False,
                "parts": {"EX-1": {"approval": "approved"}},
                "families": {"EXAMPLE own": {"match": ["MDM-*"], "ratings": {"x": 1}}},
            }
        ),
        encoding="utf-8",
    )
    written = write_profile(tmp_path, MICRO)
    assert [p.name for p in written] == ["parts.json"]
    data = json.loads((tmp_path / "parts.json").read_text(encoding="utf-8"))
    assert data["parts"] == {"EX-1": {"approval": "approved"}}  # the parts are not touched
    assert list(data["families"]) == ["EXAMPLE own", FAMILY]  # the team's family stays first
    assert data["families"][FAMILY] == {"match": ["M83513/*"], "ratings": {"contact_current_a": 3}}
    assert data["_sources"][f"families.{FAMILY}"] == (
        "Glenair, Inc., Micro-D Performance Specifications (High Performance Micro-D Connectors "
        "and Cables), page A-12, Rev. 12.07.20, 3.1.5 Current rating; not a value of "
        "MIL-DTL-83513H, which gives no contact current rating: current rating 3.0 A per "
        "contact, continuous duty from -55 degC to +150 degC, tested to EIA-364-70 (maker's "
        "rating; check the rating of your maker)"
    )
    assert data["placeholder"] is True  # not reviewed: the rules do not use it yet
    assert write_profile(tmp_path, MICRO) == []  # a second run changes nothing
    load_config(tmp_path)
    flipped = write_profile(tmp_path, MICRO, reviewed=True)
    assert [p.name for p in flipped] == ["parts.json"]


def test_the_profile_keeps_a_family_of_the_same_name(tmp_path: Path) -> None:
    own = {"match": ["M83513/*", "EX-MICRO-*"], "ratings": {"contact_current_a": 1}}
    (tmp_path / "parts.json").write_text(
        json.dumps({"placeholder": False, "families": {FAMILY: own}}), encoding="utf-8"
    )
    assert write_profile(tmp_path, MICRO) == []
    data = json.loads((tmp_path / "parts.json").read_text(encoding="utf-8"))
    assert data == {"placeholder": False, "families": {FAMILY: own}}
    [(s, value)] = profile_kept(tmp_path, MICRO)
    assert s.key == f"families.{FAMILY}" and value == own


def test_the_profile_family_reaches_the_rule_after_review(tmp_path: Path) -> None:
    from hds.adapter import load_harness
    from hds.drc import run_drc

    yml = tmp_path / "h.yml"
    yml.write_text(YML, encoding="utf-8")
    meta = tmp_path / "h.meta.yaml"
    meta.write_text("pins:\n  J1:\n    '1': {current_a: 3.2}\n", encoding="utf-8")
    config = tmp_path / "config"
    write_profile(config, MICRO)
    r = run_drc(load_harness(yml, meta_path=meta, config_dir=config))
    assert hits(r, "current-over-contact") == []  # placeholder: not used
    write_profile(config, MICRO, reviewed=True)
    r = run_drc(load_harness(yml, meta_path=meta, config_dir=config))
    [f] = hits(r, "current-over-contact")
    assert f.severity == "error" and f"family {FAMILY}" in f.message


def test_the_flatsat_micro_d_contacts_take_the_rating_of_its_family(tmp_path: Path) -> None:
    """The flatsat example: the contact part of the Micro-D pins has no current rating, so the
    family `Micro-D (EXAMPLE)` of its parts.json gives it; the example's currents pass."""
    import yaml

    from hds.adapter import load_harness
    from hds.drc import run_drc
    from hds.example_copy import EXAMPLES

    flatsat = EXAMPLES / "flatsat"
    families = json.loads((flatsat / "config" / "parts.json").read_text(encoding="utf-8"))
    assert "Micro-D (EXAMPLE)" in families["families"]
    r = run_drc(load_harness(flatsat / "W104.yml", config_dir=flatsat / "config"))
    assert r.status("current-over-contact") == "pass"
    meta = yaml.safe_load((flatsat / "W104.meta.yaml").read_text(encoding="utf-8"))
    connector = next(iter(meta["pins"]))
    pin = next(iter(meta["pins"][connector]))
    meta["pins"][connector][pin]["current_a"] = 2  # EXAMPLE: above 3 A x 0.5, not above 3 A
    path = tmp_path / "W104.meta.yaml"
    path.write_text(yaml.safe_dump(meta), encoding="utf-8")
    harness = load_harness(flatsat / "W104.yml", meta_path=path, config_dir=flatsat / "config")
    [f] = hits(run_drc(harness), "current-over-contact")
    assert f.severity == "warning" and "family Micro-D (EXAMPLE)" in f.message
