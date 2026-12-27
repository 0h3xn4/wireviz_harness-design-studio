"""The category of an interface type (decision D5 of the harness proposer): `category` in
`config/types.json` names the category of the links of a type, as `config/segregation.json`
names it, and Propose harnesses keeps the categories apart by it.

The devices and connectors are EXAMPLE data (the flatsat example), not a real design."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from hds import types_edit
from hds.cli import main
from hds.vocabulary import (
    SHIPPED,
    TypesError,
    dump_types,
    from_dict,
    load_types,
    types_json_schema,
    with_category,
)

ROOT = Path(__file__).resolve().parents[1]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    out = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, out)
    return out


def test_no_type_ships_with_a_category_and_a_file_without_it_reads_as_before() -> None:
    assert all(t.category is None for t in SHIPPED.interface_types)
    assert SHIPPED.interface_category("power") is None
    t = from_dict({"interface_types": {"data": {"shield": "pairs"}}})
    assert t.interface_category("data") is None
    assert json.loads(dump_types(t))["interface_types"]["data"] == {"shield": "pairs"}


def test_a_type_of_any_name_takes_the_key() -> None:
    t = from_dict(
        {"interface_types": {"power": {"category": " power "}, "fibre": {"category": "signal"}}}
    )
    assert t.interface_category("power") == "power"
    assert t.interface_category("fibre") == "signal"
    written = json.loads(dump_types(t))["interface_types"]
    assert written["power"] == {"category": "power"}
    assert from_dict(json.loads(dump_types(t))).interface_category("fibre") == "signal"
    assert (
        from_dict({"interface_types": {"rf": {"category": None}}}).interface_category("rf") is None
    )


def test_a_wrong_value_is_refused_with_its_path() -> None:
    with pytest.raises(TypesError, match=r"interface_types\.data\.category: give the name"):
        from_dict({"interface_types": {"data": {"category": "power, signal"}}})
    with pytest.raises(TypesError, match="category"):
        from_dict({"interface_types": {"data": {"category": 3}}})


def test_the_schema_knows_the_key() -> None:
    entry = types_json_schema()["properties"]["interface_types"]["additionalProperties"]
    assert entry["properties"]["category"]["type"] == "string"


def test_the_setter_sets_and_clears_it_and_a_rename_carries_it(tmp_path: Path) -> None:
    t = with_category(SHIPPED, "data", "signal")
    assert t.interface_category("data") == "signal"
    assert with_category(t, "data", None).interface_category("data") is None
    assert with_category(t, "data", "").interface_category("data") is None
    assert "category" not in dump_types(with_category(t, "data", None))
    with pytest.raises(TypesError, match="no entry"):
        with_category(SHIPPED, "nothing", "power")
    config = tmp_path / "config"
    config.mkdir()
    (config / "types.json").write_text(dump_types(t), encoding="utf-8")
    plan = types_edit.plan_rename(tmp_path, config, "interface_types", "data", "serial")
    types_edit.apply(plan)
    assert load_types(config).interface_category("serial") == "signal"


def test_types_category_sets_lists_and_clears_it(
    flatsat: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["types", "category", "rf", "signal", str(flatsat)]) == 0
    assert 'interface_types.rf.category: (not set) -> "signal"' in capsys.readouterr().out
    assert load_types(flatsat / "config").interface_category("rf") == "signal"
    main(["types", "list", str(flatsat)])
    assert "lines RTN; category power" in capsys.readouterr().out
    main(["types", "list", "--json", str(flatsat)])
    listed = json.loads(capsys.readouterr().out)["interface_types"]
    assert {i["key"]: i["category"] for i in listed}["power"] == "power"
    assert {i["key"]: i["category"] for i in listed}["debug"] is None
    assert main(["types", "category", "rf", "none", str(flatsat)]) == 0
    assert load_types(flatsat / "config").interface_category("rf") is None
    assert main(["types", "category", "nothing", "power", str(flatsat)]) == 2
    assert "no interface type of that name" in capsys.readouterr().err
    assert main(["types", "category", "rf", "a,b", str(flatsat)]) == 2
