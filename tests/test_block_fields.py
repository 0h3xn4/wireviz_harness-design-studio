# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Your own fields on blocks and interfaces (roadmap R48).

A block type or an interface type of `config/types.json` lists its own fields (name, unit, text
or number; a number field of a block type may be added up per subsystem); a block or interface of
that type holds their values under `fields:` in `system.blocks.yaml`. The check warns about a
value that its type does not list and about a text in a number field; the block list (text, CSV,
`.ods`, JSON), the project report, `blocks diff` and Find show them; a rename or removal of a
field goes through the diagram. No field is built in and no value is judged (rule 5).

Every test here fails on 6.27.0: the key `fields` was refused in both files. All values are
EXAMPLE data, not a real design."""

from __future__ import annotations

import csv
import io
import json
import shutil
from dataclasses import replace
from pathlib import Path

import pytest
import yaml
from test_block_verify import PLAN
from test_interfaces import sheets

from hds import schema
from hds.block_changes import compare
from hds.block_outputs import (
    LIST_COLUMNS,
    block_field_rows,
    list_columns,
    list_csv,
    list_data,
    list_ods,
    list_rows,
    list_text,
    sum_rows,
)
from hds.blocks import (
    FILE_NAME,
    BlocksError,
    Diagram,
    dump_blocks,
    load_blocks,
    number_text,
    with_field,
)
from hds.cli import main
from hds.project_report import read_report
from hds.types_edit import (
    TypesEditError,
    apply,
    field_uses,
    plan_field_remove,
    plan_field_rename,
)
from hds.vocabulary import (
    FieldDef,
    TypesError,
    dump_types,
    from_dict,
    load_types,
    rename_field,
    with_fields,
)

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "tests" / "fixtures" / "project"

TYPES = {
    "block_types": {
        "flight": {
            "fields": [
                {"name": "Part number"},
                {"name": "Power", "unit": "W", "kind": "number", "sum": True},
            ]
        },
        "lab": {"name": "lab instrument", "fields": [{"name": "Supplier"}]},
    },
    "interface_types": {
        "data": {"fields": [{"name": "Data rate", "unit": "Mbit/s", "kind": "number"}]}
    },
}
DIAGRAM = """\
format: 1
title: Own fields (EXAMPLE)
subsystems:
  Platform: {}
  Avionics: {parent: Platform}
blocks:
  OBC: {type: flight, models: [FM], subsystem: Avionics, fields: {Part number: OBC-1, Power: 12.5}}
  PCDU: {type: flight, models: [FM], subsystem: Platform, fields: {Power: 0.1}}
  TRX: {type: flight, models: [FM], subsystem: Avionics, fields: {Part number: TRX-1}}
  Scope: {type: lab, fields: {Supplier: Example Labs}}
interfaces:
- {id: IF-1, from: OBC, to: TRX, name: RS422, type: data, fields: {Data rate: 2}}
- {id: IF-2, from: PCDU, to: OBC, name: 28 V, type: power}
- {id: IF-3, from: Scope, to: OBC, name: probe, type: data}
"""


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    out = tmp_path / "project"
    (out / "config").mkdir(parents=True)
    (out / "config" / "types.json").write_text(json.dumps(TYPES), encoding="utf-8")
    (out / FILE_NAME).write_text(DIAGRAM, encoding="utf-8")
    return out


def _diagram(folder: Path) -> Diagram:
    return load_blocks(folder / FILE_NAME)


# ---- the types: field definitions -------------------------------------------------------------
def test_types_read_and_write_the_fields_of_a_type() -> None:
    t = from_dict(TYPES)
    assert t.block_fields("flight") == (
        FieldDef("Part number"),
        FieldDef("Power", "W", number=True, sum=True),
    )
    assert t.interface_fields("data") == (FieldDef("Data rate", "Mbit/s", number=True),)
    assert t.block_fields("egse") == () and t.block_fields("unknown") == ()
    assert FieldDef("Power", "W").label == "Power [W]" and FieldDef("PN").label == "PN"
    again = from_dict(json.loads(dump_types(t)))
    assert again == t and json.loads(dump_types(t)) == TYPES


@pytest.mark.parametrize(
    ("entry", "said"),
    [
        ({"block_types": {"x": {"fields": {"name": "A"}}}}, "give a list of fields"),
        ({"block_types": {"x": {"fields": [{"unit": "W"}]}}}, "give the name of the field"),
        ({"block_types": {"x": {"fields": [{"name": "A,B"}]}}}, "no comma"),
        ({"block_types": {"x": {"fields": [{"name": "A", "kind": "date"}]}}}, "text or number"),
        ({"block_types": {"x": {"fields": [{"name": "A", "sum": True}]}}}, "only a number field"),
        ({"block_types": {"x": {"fields": [{"name": "A"}, {"name": "A"}]}}}, "already"),
        ({"block_types": {"x": {"fields": [{"name": "A", "max": 3}]}}}, "unknown key"),
        (
            {"interface_types": {"x": {"fields": [{"name": "A", "sum": True}]}}},
            "only a number field",
        ),
    ],
)
def test_a_wrong_field_definition_names_its_path(entry: dict[str, object], said: str) -> None:
    with pytest.raises(TypesError, match=said) as err:
        from_dict(entry)
    assert "types.json:" in str(err.value) and ".fields" in str(err.value)


def test_field_edits_of_the_types_are_checked() -> None:
    t = from_dict(TYPES)
    t2 = rename_field(t, "block_types", "flight", "Power", "Power draw")
    assert [f.name for f in t2.block_fields("flight")] == ["Part number", "Power draw"]
    with pytest.raises(TypesError, match="already"):
        rename_field(t, "block_types", "flight", "Power", "Part number")
    with pytest.raises(TypesError, match="twice"):
        with_fields(t, "block_types", "flight", [FieldDef("A"), FieldDef("A")])
    with pytest.raises(TypesError, match="only a number field"):
        with_fields(t, "interface_types", "data", [FieldDef("A", sum=True)])
    with pytest.raises(TypesError, match="only block types and interface types"):
        with_fields(t, "models", "FM", [FieldDef("A")])


# ---- the diagram: field values ----------------------------------------------------------------
def test_the_diagram_reads_and_writes_field_values(folder: Path) -> None:
    d = _diagram(folder)
    obc = d.block("OBC")
    assert obc is not None and obc.fields == (("Part number", "OBC-1"), ("Power", 12.5))
    iface = d.interface("IF-1")
    assert iface is not None and iface.fields == (("Data rate", 2),)
    text = dump_blocks(d)
    assert "fields: {Part number: OBC-1, Power: 12.5}" in text
    assert Diagram.from_dict(yaml.safe_load(text)).to_dict() == d.to_dict()
    # a text that looks like a number stays a text (a part number "0042")
    b = replace(obc, fields=with_field(obc.fields, "Part number", "0042"))
    again = Diagram.from_dict(yaml.safe_load(dump_blocks(d.update_block(b))))
    assert again.block("OBC").fields[0] == ("Part number", "0042")  # type: ignore[union-attr]
    assert with_field(b.fields, "Power", None) == (("Part number", "0042"),)


@pytest.mark.parametrize(
    ("value", "said"),
    [
        ("true", "give a text or a number"),
        ("[1, 2]", "give a text or a number"),
        ("''", "not empty"),
        ("~", "give a text or a number"),
        (".inf", "finite"),
    ],
)
def test_a_wrong_field_value_names_its_path(tmp_path: Path, value: str, said: str) -> None:
    path = tmp_path / FILE_NAME
    path.write_text(f"format: 1\nblocks:\n  A: {{type: flight, fields: {{X: {value}}}}}\n", "utf-8")
    with pytest.raises(BlocksError, match=said) as err:
        load_blocks(path)
    assert "blocks.A.fields.X" in str(err.value) and "line 3" in str(err.value)


def test_the_check_warns_about_unknown_fields_and_texts_in_number_fields(folder: Path) -> None:
    d = _diagram(folder)
    assert not [p for p in d.check() if p.code.startswith(("unknown-field", "field-"))]
    raw = yaml.safe_load(DIAGRAM)
    raw["blocks"]["PCDU"]["fields"] = {"Power": "about 3", "Colour": "red"}
    raw["interfaces"][1]["fields"] = {"Voltage": 28}
    bad = replace(Diagram.from_dict(raw), types=load_types(folder / "config"))
    found = {(p.code, p.target): p for p in bad.check()}
    assert found[("unknown-field", "PCDU")].severity == "warning"
    assert "Colour" in found[("unknown-field", "PCDU")].message
    assert "power does not list" in found[("unknown-field", "IF-2")].message
    assert found[("field-not-number", "PCDU")].severity == "warning"


def test_sums_per_subsystem_say_at_least_while_a_value_is_missing(folder: Path) -> None:
    d = _diagram(folder)
    (avionics,) = d.field_sums("Avionics")
    assert (avionics.total, avionics.given, avionics.missing) == (12.5, 1, 1)
    assert avionics.text == "at least 12.5 W"
    (platform,) = d.field_sums("Platform")  # the blocks of Avionics count too
    assert platform.text == "at least 12.6 W" and platform.label == "Power [W]"
    obc = d.block("OBC")
    trx = d.block("TRX")
    assert obc is not None and trx is not None
    full = d.update_block(replace(trx, fields=with_field(trx.fields, "Power", 3)))
    assert full.field_sums("Platform")[0].text == "15.6 W"
    empty = d.update_block(replace(obc, fields=()))
    assert empty.field_sums("Avionics")[0].text == "to fill in"
    assert d.field_sums() == d.field_sums(None) and len(d.field_sums()) == 1
    assert number_text(0.1 + 0.2) == "0.3" and number_text(3.0) == "3"


# ---- the outputs ------------------------------------------------------------------------------
def test_the_list_shows_the_fields_and_the_sums(folder: Path) -> None:
    d = _diagram(folder)
    text = list_text(d)
    assert "[Avionics] (Power at least 12.5 W)" in text
    assert "OBC (flight unit; FM; Part number OBC-1, Power 12.5 W;" in text
    assert "RS422 (data; harness per model: FM; Data rate 2 Mbit/s)" in text
    assert text.rstrip().endswith("Sums of the whole diagram: Power at least 12.6 W")
    cols = list_columns(d)
    assert cols == (*LIST_COLUMNS, "Data rate [Mbit/s]")
    table = list(csv.reader(io.StringIO(list_csv(d))))
    assert tuple(table[0]) == cols and all(len(r) == len(cols) for r in table)
    rows = {r[0]: r for r in list_rows(d)}
    assert rows["IF-1"][-1] == "2 Mbit/s" and rows["IF-3"][-1] == ""
    assert block_field_rows(d)[0] == ("OBC", "flight unit", "Platform > Avionics", "OBC-1",
                                      "12.5 W", "")  # fmt: skip
    assert sum_rows(d) == [
        ("Platform", "at least 12.6 W"),
        ("Platform > Avionics", "at least 12.5 W"),
        ("whole diagram", "at least 12.6 W"),
    ]
    got = sheets(list_ods(d))
    assert list(got) == ["Interfaces", "Block fields", "Interface fields", "Field sums"]
    assert got["Block fields"][0] == ["Block", "Type", "Subsystem", "Part number", "Power [W]",
                                      "Supplier"]  # fmt: skip
    data = list_data(d)
    assert data["blocks"][0]["fields"] == {"Part number": "OBC-1", "Power": 12.5}
    assert data["interfaces"][0]["fields"] == {"Data rate": 2}
    assert data["interfaces"][1]["fields"] == {}
    assert data["subsystems"][1]["sums"][0]["text"] == "at least 12.5 W"
    assert data["sums"] == [
        {"name": "Power", "unit": "W", "total": 12.6, "given": 2, "missing": 1,
         "text": "at least 12.6 W"}
    ]  # fmt: skip
    assert data["fields"]["interfaces"] == [{"name": "Data rate", "unit": "Mbit/s",
                                             "kind": "number"}]  # fmt: skip


def test_a_diagram_without_fields_keeps_its_columns_and_sheets(folder: Path) -> None:
    d = Diagram.from_dict(yaml.safe_load(PLAN))
    assert list_columns(d) == LIST_COLUMNS
    assert list(sheets(list_ods(d))) == ["Interfaces"]
    assert "Sums" not in list_text(d) and list_data(d)["sums"] == []


def test_the_schemas_hold_the_fields(folder: Path) -> None:
    jsonschema = pytest.importorskip("jsonschema")
    s = schema.schemas()
    jsonschema.validate(yaml.safe_load(DIAGRAM), s[schema.BLOCKS_FILE])
    jsonschema.validate(TYPES, s["hds-config-types.schema.json"])
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate({"blocks": {"A": {"type": "x", "fields": {"X": [1]}}}, "format": 1},
                            s[schema.BLOCKS_FILE])  # fmt: skip


def test_the_project_report_has_the_field_sheets(tmp_path: Path) -> None:
    folder = tmp_path / "report"
    shutil.copytree(PROJECT, folder)
    (folder / "config").mkdir()
    (folder / "config" / "types.json").write_text(json.dumps(TYPES), encoding="utf-8")
    raw = yaml.safe_load(PLAN)
    raw["blocks"]["OBC"]["fields"] = {"Power": 4}
    (folder / FILE_NAME).write_text(yaml.safe_dump(raw), encoding="utf-8")
    report = read_report(folder)
    names = report.sheet_names()
    assert {"Block fields", "Interface fields", "Field sums"} <= set(names)
    got = sheets(report.ods())
    assert ["whole diagram", "at least 4 W"] in got["Field sums"]
    assert any(r[0] == "Sheet Field sums" for r in got["Report"])


def test_blocks_diff_names_each_changed_field(folder: Path) -> None:
    old = _diagram(folder)
    obc = old.block("OBC")
    assert obc is not None
    new = old.update_block(replace(obc, fields=with_field(obc.fields, "Power", 13)))
    (change,) = compare(folder, "HEAD", old, new).items
    assert change.fields == (("fields.Power", "12.5", "13"),)


# ---- a rename or a removal goes through the diagram --------------------------------------------
def test_a_field_rename_takes_the_values_of_its_type_along(folder: Path) -> None:
    plan = plan_field_rename(folder, folder / "config", "block_types", "flight", "Power", "Draw")
    assert plan.lines == ["config/types.json: written", f"{FILE_NAME}: 2 values of Power renamed"]
    apply(plan)
    d = _diagram(folder)
    assert d.block("OBC").fields == (("Part number", "OBC-1"), ("Draw", 12.5))  # type: ignore[union-attr]
    assert (folder / f"{FILE_NAME}.bak").is_file()
    assert not [p for p in d.check() if p.code == "unknown-field"]


def test_a_field_with_values_goes_only_when_its_values_go_too(folder: Path) -> None:
    used = field_uses(folder, folder / "config", "block_types", "flight", "Part number")
    assert used == [f"{FILE_NAME}: block OBC", f"{FILE_NAME}: block TRX"]
    with pytest.raises(TypesEditError, match="holds values"):
        plan_field_remove(folder, folder / "config", "block_types", "flight", "Part number")
    plan = plan_field_remove(
        folder, folder / "config", "block_types", "flight", "Part number", drop_values=True
    )
    apply(plan)
    d = _diagram(folder)
    assert d.block("OBC").fields == (("Power", 12.5),)  # type: ignore[union-attr]
    assert [f.name for f in d.types.block_fields("flight")] == ["Power"]
    # a field without values goes at once
    apply(plan_field_remove(folder, folder / "config", "block_types", "lab", "Supplier", True))
    apply(plan_field_remove(folder, folder / "config", "interface_types", "data", "Data rate",
                            True))  # fmt: skip
    assert _diagram(folder).interface("IF-1").fields == ()  # type: ignore[union-attr]


def test_the_command_line_adds_renames_and_removes_fields(
    folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    f = str(folder)
    assert (
        main(["types", "field", "block_types", "flight", "Mass", f, "--unit", "kg", "--sum"]) == 0
    )
    assert FieldDef("Mass", "kg", True, True) in load_types(folder / "config").block_fields(
        "flight"
    )
    assert main(["types", "field", "block_types", "flight", "Mass", f, "--no-sum"]) == 0
    assert FieldDef("Mass", "kg", True, False) in load_types(folder / "config").block_fields(
        "flight"
    )
    assert main(["types", "field", "interface_types", "data", "X", f, "--sum"]) == 0  # R60
    assert FieldDef("X", "", True, True) in load_types(folder / "config").interface_fields("data")
    assert main(["types", "field-remove", "interface_types", "data", "X", f]) == 0
    assert main(["types", "field", "block_types", "nothing", "X", f]) == 2
    capsys.readouterr()
    assert main(["types", "list", f]) == 0
    assert (
        "fields Part number, Power [W] (number, sum), Mass [kg] (number)" in capsys.readouterr().out
    )
    assert main(["types", "list", f, "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["interface_types"][0]["fields"] == [{"name": "Data rate", "unit": "Mbit/s",
                                                     "kind": "number"}]  # fmt: skip
    assert main(["types", "field-rename", "block_types", "flight", "Power", "Draw", f]) == 0
    assert "2 values of Power renamed" in capsys.readouterr().out
    assert main(["types", "field-remove", "block_types", "flight", "Draw", f]) == 1
    assert main(["types", "field-remove", "block_types", "flight", "Draw", f, "--drop-values"]) == 0
    assert "Draw" not in (folder / FILE_NAME).read_text(encoding="utf-8")
    capsys.readouterr()
    assert main(["blocks", "list", f]) == 0
    assert "Part number OBC-1" in capsys.readouterr().out


def test_the_flatsat_example_shows_fields_and_sums() -> None:
    flatsat = ROOT / "src" / "hds" / "examples" / "flatsat"
    d = load_blocks(flatsat / FILE_NAME)
    assert d.check() == []  # clean: every value is a field of its type
    assert d.field_sums("Payload")[0].text == "to fill in"  # the camera has no power yet
    assert d.field_sums("Flatsat table")[0].text == "at least 37.2 W"
    assert d.field_sums("AOCS")[0].text == "13.2 W"
    assert d.interface("IF-10").fields == (("Data rate", 100),)  # type: ignore[union-attr]
