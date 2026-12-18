# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Sums over the links of a block (roadmap R60).

A number field of an interface type with `sum: true` is added up over the links of each block:
the interfaces of the block whose type has the field, apart for the links drawn from the block
and those drawn to it (HF4-11: the power a PCDU receives is not added to the power it delivers),
"at least ..." while a link has no value, "to fill in" with none. The block list
(text, `.ods` sheet *Link sums*, JSON `link_sums`), the project report and the side panel of a
block show it; no limit is checked (rule 5).

Every test here fails on 6.28.0: `sum` was refused on the fields of an interface type. All values
are EXAMPLE data, not a real design."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import jsonschema
import pytest
import yaml
from test_block_verify import PLAN
from test_interfaces import sheets

from hds import schema
from hds.block_outputs import (
    link_sum_columns,
    link_sum_rows,
    link_sums_lines,
    list_data,
    list_ods,
    list_text,
)
from hds.blocks import FILE_NAME, Diagram, load_blocks
from hds.cli import main
from hds.project_report import SHEETS, read_report
from hds.vocabulary import FieldDef, dump_types, from_dict, load_types, with_fields

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "tests" / "fixtures" / "project"

TYPES = {
    "block_types": {"flight": {"fields": [{"name": "Power", "unit": "W", "kind": "number"}]}},
    "interface_types": {
        "power": {"fields": [{"name": "Power", "unit": "W", "kind": "number", "sum": True}]},
        "data": {
            "fields": [
                {"name": "Data rate", "unit": "Mbit/s", "kind": "number", "sum": True},
                {"name": "Protocol"},
            ]
        },
        "spacewire": {
            "fields": [{"name": "Data rate", "unit": "Mbit/s", "kind": "number", "sum": True}]
        },
        "can": {"fields": [{"name": "Bit rate", "unit": "kbit/s", "kind": "number"}]},
    },
}
DIAGRAM = """\
format: 1
title: Link sums (EXAMPLE)
subsystems:
  Avionics: {}
blocks:
  PCDU: {type: flight, models: [FM], subsystem: Avionics}
  OBC: {type: flight, models: [FM], subsystem: Avionics}
  TRX: {type: flight, models: [FM]}
  CAM: {type: flight, models: [FM]}
  SAS: {type: egse}
  Lone: {type: flight, models: [FM]}
interfaces:
- {id: IF-1, from: PCDU, to: OBC, name: 28 V OBC, type: power, fields: {Power: 12.5}}
- {id: IF-2, from: PCDU, to: TRX, name: 28 V TRX, type: power, fields: {Power: 20}}
- {id: IF-3, from: PCDU, to: CAM, name: 28 V CAM, type: power}
- {id: IF-4, from: SAS, to: PCDU, name: solar array, type: power, fields: {Power: 80}}
- {id: IF-5, from: OBC, to: TRX, name: TM/TC, type: data, fields: {Data rate: 2, Protocol: UART}}
- {id: IF-6, from: CAM, to: OBC, name: images, type: spacewire, fields: {Data rate: 100}}
- {id: IF-7, from: OBC, to: PCDU, name: CAN, type: can, fields: {Bit rate: 1000}}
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


# ---- the types --------------------------------------------------------------------------------
def test_an_interface_type_field_may_be_added_up() -> None:
    t = from_dict(TYPES)
    assert t.interface_fields("power") == (FieldDef("Power", "W", number=True, sum=True),)
    again = from_dict(json.loads(dump_types(t)))
    assert again.interface_fields("power") == t.interface_fields("power")
    t2 = with_fields(t, "interface_types", "can", [FieldDef("Bit rate", "kbit/s", True, True)])
    assert t2.interface_fields("can")[0].sum
    s = schema.schemas()["hds-config-types.schema.json"]
    jsonschema.validate(TYPES, s)
    sub = s["properties"]["interface_types"]["additionalProperties"]["properties"]["fields"]
    assert "over the links" in sub["items"]["properties"]["sum"]["description"]


# ---- the sums -----------------------------------------------------------------------------------
def test_the_sum_is_split_by_the_drawn_direction(folder: Path) -> None:
    """Fails on 6.31.0 (HF4-11): one sum of both directions, `at least 112.5 W over 4 links`."""
    d = _diagram(folder)
    out, into = d.link_sums("PCDU")  # IF-1, IF-2, IF-3 out and IF-4 in; the CAN link has no sum
    assert (out.name, out.unit, out.total, out.given, out.missing, out.direction) == (
        "Power",
        "W",
        32.5,
        2,
        1,
        "from",
    )
    assert out.count == 3 and out.text == "at least 32.5 W"
    assert (into.total, into.count, into.text, into.direction) == (80.0, 1, "80 W", "to")
    assert [(s.name, s.text, s.direction) for s in d.link_sums("TRX")] == [
        ("Data rate", "2 Mbit/s", "to"),
        ("Power", "20 W", "to"),
    ]


def test_a_field_name_of_two_types_is_one_sum(folder: Path) -> None:
    d = _diagram(folder)
    got = [(s.name, s.unit, s.direction, s.total, s.count) for s in d.link_sums("OBC")]
    # data IF-5 (from OBC) and spacewire IF-6 (to OBC) both have Data rate [Mbit/s]; power IF-1
    # in the order of the interface types (the shipped data before power)
    assert got == [
        ("Data rate", "Mbit/s", "from", 2.0, 1),
        ("Data rate", "Mbit/s", "to", 100.0, 1),
        ("Power", "W", "to", 12.5, 1),
    ]


def test_no_value_reads_to_fill_in_and_no_link_no_sum(folder: Path) -> None:
    d = _diagram(folder)
    cam = {s.name: s.text for s in d.link_sums("CAM")}
    assert cam == {"Power": "to fill in", "Data rate": "100 Mbit/s"}
    assert d.link_sums("Lone") == ()
    assert link_sums_lines(d, "CAM") == [  # power is shipped, spacewire a type of the project
        "Power: to CAM to fill in over 1 link",
        "Data rate: from CAM 100 Mbit/s over 1 link",
    ]
    assert link_sums_lines(d, "PCDU") == [
        "Power: from PCDU at least 32.5 W over 3 links; to PCDU 80 W over 1 link"
    ]


def test_a_text_in_a_number_field_counts_as_missing(folder: Path) -> None:
    text = DIAGRAM.replace("fields: {Power: 20}", "fields: {Power: about 20}")
    (folder / FILE_NAME).write_text(text, encoding="utf-8")
    d = _diagram(folder)
    assert {s.name: s.text for s in d.link_sums("TRX")}["Power"] == "to fill in"
    assert d.link_sums("PCDU")[0].missing == 2  # IF-2 and IF-3, both drawn from the PCDU


# ---- the outputs --------------------------------------------------------------------------------
def test_the_list_shows_the_link_sums(folder: Path) -> None:
    d = _diagram(folder)
    text = list_text(d)
    assert "link sums Power: from PCDU at least 32.5 W over 3 links; to PCDU 80 W over 1 link" in (
        text
    )
    assert "Lone (flight unit; FM; 0 interfaces" in text
    data = list_data(d)
    pcdu = next(b for b in data["blocks"] if b["name"] == "PCDU")
    assert pcdu["link_sums"] == [
        {
            "name": "Power",
            "unit": "W",
            "total": 32.5,
            "given": 2,
            "missing": 1,
            "text": "at least 32.5 W",
            "links": 3,
            "direction": "from",
        },
        {
            "name": "Power",
            "unit": "W",
            "total": 80,
            "given": 1,
            "missing": 0,
            "text": "80 W",
            "links": 1,
            "direction": "to",
        },
    ]
    assert next(b for b in data["blocks"] if b["name"] == "Lone")["link_sums"] == []


def test_the_ods_list_has_the_link_sums_sheet(folder: Path) -> None:
    d = _diagram(folder)
    assert link_sum_columns(d) == (
        "Block",
        "Type",
        "Subsystem",
        "Power [W]",
        "Data rate [Mbit/s]",
    )
    rows = link_sum_rows(d)
    assert [r[0] for r in rows] == ["PCDU", "OBC", "TRX", "CAM", "SAS"]  # not Lone
    assert rows[0] == (
        "PCDU",
        "flight unit",
        "Avionics",
        "from PCDU at least 32.5 W over 3 links; to PCDU 80 W over 1 link",
        "",
    )
    got = sheets(list_ods(d))
    assert "Link sums" in got
    assert [
        "OBC",
        "flight unit",
        "Avionics",
        "to OBC 12.5 W over 1 link",
        "from OBC 2 Mbit/s over 1 link; to OBC 100 Mbit/s over 1 link",
    ] in got["Link sums"]


def test_a_diagram_without_link_sums_has_no_sheet(folder: Path) -> None:
    plain = json.loads(json.dumps(TYPES))
    for entry in plain["interface_types"].values():
        for f in entry["fields"]:
            f.pop("sum", None)
    (folder / "config" / "types.json").write_text(json.dumps(plain), encoding="utf-8")
    d = _diagram(folder)
    assert link_sum_rows(d) == [] and "Link sums" not in sheets(list_ods(d))
    assert "link sums" not in list_text(d)


def test_the_project_report_has_the_link_sums_sheet(tmp_path: Path) -> None:
    folder = tmp_path / "report"
    shutil.copytree(PROJECT, folder)
    (folder / "config").mkdir()
    (folder / "config" / "types.json").write_text(json.dumps(TYPES), encoding="utf-8")
    raw = yaml.safe_load(PLAN)
    raw["interfaces"][0]["fields"] = {"Power": 4}  # IF-1 OBC - PCDU, power
    (folder / FILE_NAME).write_text(yaml.safe_dump(raw), encoding="utf-8")
    report = read_report(folder)
    assert "Link sums" in report.sheet_names()
    got = sheets(report.ods())
    rows = {r[0]: r for r in got["Link sums"]}
    assert "from OBC 4 W over 1 link" in rows["OBC"]
    assert any(c.startswith("to PCDU ") and "4 W over" in c for c in rows["PCDU"])
    assert any(r[0] == "Sheet Link sums" for r in got["Report"])
    assert "Link sums" in dict(SHEETS)


def test_blocks_list_json_on_the_command_line(
    folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["blocks", "list", str(folder), "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    trx = next(b for b in data["blocks"] if b["name"] == "TRX")
    assert [(s["name"], s["text"], s["links"]) for s in trx["link_sums"]] == [
        ("Data rate", "2 Mbit/s", 1),
        ("Power", "20 W", 1),
    ]


def test_the_command_line_adds_an_interface_field_that_is_added_up(folder: Path) -> None:
    f = str(folder)
    assert main(["types", "field", "interface_types", "can", "Bit rate", f, "--sum"]) == 0
    assert load_types(folder / "config").interface_fields("can") == (
        FieldDef("Bit rate", "kbit/s", True, True),
    )
    d = _diagram(folder)
    assert {s.name: s.text for s in d.link_sums("PCDU")}["Bit rate"] == "1000 kbit/s"
    assert main(["types", "field", "interface_types", "can", "Bit rate", f, "--no-sum"]) == 0
    assert not load_types(folder / "config").interface_fields("can")[0].sum


def test_the_flatsat_example_adds_up_the_power_links_of_the_pcdu() -> None:
    flatsat = ROOT / "src" / "hds" / "examples" / "flatsat"
    d = load_blocks(flatsat / FILE_NAME)
    assert d.check() == []
    out, into = d.link_sums("PCDU")
    # IF-1..IF-4 have values, the camera link IF-5 has none; the EGSE links IF-12 and IF-14
    # are drawn to the PCDU (its inputs) and have none
    assert (out.text, out.count, out.direction) == ("at least 30.7 W", 5, "from")
    assert (into.text, into.count, into.direction) == ("to fill in", 2, "to")
    assert d.link_sums("CAMERA")[0].text == "to fill in"
    assert d.types.interface_fields("power")[0].sum
