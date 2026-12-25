# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The shield of an interface type (roadmap R145, GEN-04 check form).

An interface type of `config/types.json` may say the shield that every link of the type must
have: `shield: overall` (each cable of the wires of the link has a shield) or `shield: pairs`
(each twisted group of the link runs in a shielded cable). The rule `interface-shield-missing`
(a warning) names a harness that builds such a link without it. No type ships with a shield: a
type without the key is not checked (rule 5). The names of the types are the team's own; the
rule reads only the key.

The devices and connectors are EXAMPLE data (the flatsat example), not a real design."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from hds import types_edit
from hds.adapter import load_harness
from hds.cli import main
from hds.drc import RULES, run_drc
from hds.project_status import read_status
from hds.vocabulary import (
    SHIPPED,
    TypesError,
    dump_types,
    from_dict,
    load_types,
    types_json_schema,
    with_shield,
)

ROOT = Path(__file__).resolve().parents[1]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"
CODE = "interface-shield-missing"


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)
    return folder


def _set(folder: Path, shields: dict[str, str | None]) -> None:
    """Set (or, with None, remove) the shield of interface types of the project."""
    path = folder / "config" / "types.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    types = data.setdefault("interface_types", {})
    for key, shield in shields.items():
        entry = types.setdefault(key, {})
        if shield is None:
            entry.pop("shield", None)
        else:
            entry["shield"] = shield
    path.write_text(json.dumps(data), encoding="utf-8")


def _edit(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    assert text.count(old) == 1, old
    path.write_text(text.replace(old, new), encoding="utf-8")


def _report(path: Path) -> tuple[list[tuple[str, str]], list[str]]:
    report = run_drc(load_harness(path))
    hits = [(f.target, f.message) for f in report.findings if f.rule_id == CODE]
    skips = [n.reason for n in report.not_checked if n.rule_id == CODE]
    return hits, skips


# ---- the key ----------------------------------------------------------------------------------
def test_no_type_ships_with_a_shield() -> None:
    assert all(t.shield is None for t in SHIPPED.interface_types)
    assert SHIPPED.interface_shield("data") is None
    assert SHIPPED.interface_shield("any name of the team") is None


def test_a_type_of_any_name_takes_the_key() -> None:
    t = from_dict(
        {
            "interface_types": {
                "data": {"shield": "pairs"},
                "fibre feed": {"name": "optical", "shield": "overall", "lines": ["A"]},
            }
        }
    )
    assert t.interface_shield("data") == "pairs"
    assert t.interface_shield("fibre feed") == "overall"
    written = json.loads(dump_types(t))["interface_types"]
    assert written["data"] == {"shield": "pairs"}
    assert written["fibre feed"]["shield"] == "overall"
    assert from_dict(json.loads(dump_types(t))).interface_shield("data") == "pairs"


def test_a_wrong_value_is_refused_with_its_path() -> None:
    with pytest.raises(TypesError, match=r"interface_types\.data\.shield: give \"overall\""):
        from_dict({"interface_types": {"data": {"shield": "braid"}}})
    with pytest.raises(TypesError, match="shield"):
        from_dict({"interface_types": {"data": {"shield": True}}})


def test_the_schema_knows_the_key() -> None:
    entry = types_json_schema()["properties"]["interface_types"]["additionalProperties"]
    assert entry["properties"]["shield"]["enum"] == ["overall", "pairs"]


def test_the_setter_sets_and_clears_it_and_a_rename_carries_it(tmp_path: Path) -> None:
    t = with_shield(SHIPPED, "data", "overall")
    assert t.interface_shield("data") == "overall"
    assert with_shield(t, "data", None).interface_shield("data") is None
    assert "shield" not in dump_types(with_shield(t, "data", None))
    with pytest.raises(TypesError, match="no entry"):
        with_shield(SHIPPED, "nothing", "pairs")
    with pytest.raises(TypesError):
        with_shield(SHIPPED, "data", "braid")
    config = tmp_path / "config"
    config.mkdir()
    (config / "types.json").write_text(dump_types(t), encoding="utf-8")
    plan = types_edit.plan_rename(tmp_path, config, "interface_types", "data", "serial")
    types_edit.apply(plan)
    assert load_types(config).interface_shield("serial") == "overall"


# ---- the rule ---------------------------------------------------------------------------------
def test_without_the_key_the_rule_is_not_checked_and_says_so(flatsat: Path) -> None:
    _set(flatsat, {"data": None, "can": None})
    hits, skips = _report(flatsat / "W101.yml")
    assert hits == []
    assert skips == [
        "No interface type of the project asks for a shield (shield in config/types.json, "
        "Types of the project: Shield it must have)"
    ]


def test_the_flatsat_example_asks_for_shields_and_stays_clean() -> None:
    types = load_types(FLATSAT / "config")
    assert types.interface_shield("data") == "pairs"
    assert types.interface_shield("can") == "overall"
    for path in sorted(FLATSAT.glob("W*.yml")):
        hits, skips = _report(path)
        assert hits == [] and skips == [], path.name


def test_overall_names_each_cable_without_a_shield(flatsat: Path) -> None:
    _set(flatsat, {"power": "overall"})
    hits, _ = _report(flatsat / "W101.yml")
    assert hits == [
        (
            "W1",
            "Cable W1 has no shield, but it carries IF-1 (PCDU - OBC, 28 V power OBC), whose "
            "interface type power asks for an overall shield (wires W1:1 and W1:2).",
        ),
        (
            "W2",
            "Cable W2 has no shield, but it carries IF-2 (PCDU - TRX, 28 V power TRX), whose "
            "interface type power asks for an overall shield (wires W2:1 and W2:2).",
        ),
    ]


def test_a_shielded_cable_passes(flatsat: Path) -> None:
    _set(flatsat, {"power": "overall"})
    _edit(flatsat / "W103.yml", "  W1:\n", "  W1:\n    shield: true\n")
    assert _report(flatsat / "W103.yml") == ([], [])


def test_pairs_wants_the_twisted_groups_in_a_shielded_cable(flatsat: Path) -> None:
    _set(flatsat, {"power": "pairs"})
    hits, _ = _report(flatsat / "W103.yml")
    assert hits == [
        (
            "W1",
            "Cable W1 has no shield, but it carries IF-5 (PCDU - CAMERA, 28 V power camera), "
            "whose interface type power asks for shielded twisted pairs (wires W1:1 and W1:2).",
        )
    ]


def test_pairs_without_a_twisted_group_is_named_on_the_link(flatsat: Path) -> None:
    _set(flatsat, {"debug": "pairs"})
    hits, _ = _report(flatsat / "W206.yml")
    assert hits == [
        (
            "IF-16",
            "The harness builds IF-16 (JTAG-PROBE - OBC, JTAG debug), whose interface type debug "
            "asks for shielded twisted pairs, but no wire of it in this harness is in a twisted "
            "group (twisted_group).",
        )
    ]


def test_a_harness_without_implements_is_tied_by_the_interface_name(flatsat: Path) -> None:
    _set(flatsat, {"power": "overall"})
    _edit(flatsat / "W101.meta.yaml", "  implements: [IF-1, IF-2]\n", "")
    hits, _ = _report(flatsat / "W101.yml")
    assert [t for t, _ in hits] == ["W1", "W2"]


def test_a_link_of_a_type_without_the_key_passes(flatsat: Path) -> None:
    assert load_types(flatsat / "config").interface_shield("power") is None
    assert _report(flatsat / "W101.yml") == ([], [])


def test_both_harnesses_of_an_inline_chain_are_checked(flatsat: Path) -> None:
    """IF-15 (SCOE - OBC) is built by W204 and W205, joined at an inline pair: each harness is
    checked for its own part (its far end is the connector to the other harness)."""
    _set(flatsat, {"umbilical": "overall"})
    assert _report(flatsat / "W204.yml") == ([], [])  # both cables have a shield
    assert _report(flatsat / "W205.yml") == ([], [])
    _set(flatsat, {"umbilical": "pairs"})  # and their pairs are twisted
    assert _report(flatsat / "W204.yml") == ([], [])
    meta = flatsat / "W205.meta.yaml"
    meta.write_text(
        meta.read_text(encoding="utf-8").replace(", twisted_group: TP1}", "}"), encoding="utf-8"
    )
    meta.write_text(
        meta.read_text(encoding="utf-8").replace(", twisted_group: TP2}", "}"), encoding="utf-8"
    )
    hits, _ = _report(flatsat / "W205.yml")
    assert [t for t, _ in hits] == ["IF-15"]
    assert "IF-15 (SCOE - OBC, Umbilical)" in hits[0][1]
    assert _report(flatsat / "W204.yml") == ([], [])


def test_a_waiver_accepts_it(flatsat: Path) -> None:
    _set(flatsat, {"power": "overall"})
    with (flatsat / "W103.meta.yaml").open("a", encoding="utf-8") as f:
        f.write(
            "waivers:\n- {rule_id: interface-shield-missing, target: W1, "
            "reason: shielded by the overall braid of the bundle (EXAMPLE)}\n"
        )
    report = run_drc(load_harness(flatsat / "W103.yml"))
    assert not [f for f in report.findings if f.rule_id == CODE]
    assert [f.target for f in report.waived if f.rule_id == CODE] == ["W1"]


def test_not_checked_without_a_folder_or_a_block_diagram(flatsat: Path, tmp_path: Path) -> None:
    _set(flatsat, {"power": "overall"})
    alone = tmp_path / "alone"
    alone.mkdir()
    for name in ("W101.yml", "W101.meta.yaml"):
        shutil.copy(flatsat / name, alone / name)
    shutil.copytree(flatsat / "config", alone / "config")
    hits, skips = _report(alone / "W101.yml")
    assert hits == [] and skips == [
        "Its folder has no block diagram system.blocks.yaml: no link asks for a shield"
    ]


def test_drc_project_counts_it_with_the_warnings(flatsat: Path) -> None:
    def warnings() -> dict[str, int | None]:
        return {r.file: r.warnings for r in read_status(flatsat).rows}

    before = warnings()
    _set(flatsat, {"power": "overall"})
    after = warnings()
    assert after["W101.yml"] == before["W101.yml"] + 2  # type: ignore[operator]
    assert after["W105.yml"] == before["W105.yml"]


def test_the_rule_text_names_the_setting() -> None:
    rule = next(r for r in RULES if r.id == CODE)
    assert rule.severity == "warning" and rule.requirements == ()
    assert "Shield it must have" in rule.fix and "shield in config/types.json" in rule.why
    assert "team rule" in rule.basis.casefold()


# ---- the command line -------------------------------------------------------------------------
def test_types_shield_sets_lists_and_clears_it(
    flatsat: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["types", "shield", "power", "overall", str(flatsat)]) == 0
    out = capsys.readouterr().out
    assert 'interface_types.power.shield: (not set) -> "overall"' in out
    assert load_types(flatsat / "config").interface_shield("power") == "overall"
    main(["types", "list", str(flatsat)])
    assert "power: power; fields Power [W] (number, sum); lines RTN; shield overall" in (
        capsys.readouterr().out
    )
    main(["types", "list", "--json", str(flatsat)])
    listed = json.loads(capsys.readouterr().out)["interface_types"]
    assert {i["key"]: i["shield"] for i in listed}["power"] == "overall"
    assert {i["key"]: i["shield"] for i in listed}["rf"] is None
    assert main(["types", "shield", "power", "none", str(flatsat)]) == 0
    assert load_types(flatsat / "config").interface_shield("power") is None


def test_types_shield_refuses_an_unknown_type(
    flatsat: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["types", "shield", "nothing", "pairs", str(flatsat)]) == 2
    assert "no interface type of that name" in capsys.readouterr().err
