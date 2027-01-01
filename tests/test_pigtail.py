# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Pigtail colour codes by pin (roadmap R94, R-PIG-01 to R-PIG-08): the shipped MIL-STD-681 code
in `config/types.json` `colour_codes` (renamable, editable, hideable, extendable), the sidecar
`connectors.<c>.pigtail`, the colour of a wire on a pigtail pin (filled in, applied), the rule
pigtail-colour, the table of the code on the Notes sheet of the plan and the rename through the
sidecars. All names are EXAMPLE names."""

from __future__ import annotations

import itertools
import json
import re
from pathlib import Path

import pytest
import yaml
from test_ods_plan import sheets_of

from hds import schema
from hds.adapter import load_harness
from hds.cli import main
from hds.colours import COLOUR_HEX
from hds.drc import run_drc
from hds.meta import PART_FIELDS, ConnectorMeta, MetaError
from hds.ods import verify_plan, write_plan
from hds.ods.layout53 import front_sheets
from hds.ods.plan import plan_bytes
from hds.pigtail import (
    apply_pigtail,
    code_rows,
    colour_words,
    expected,
    fill_wire,
    pin_number,
    recolour_wire,
)
from hds.types_edit import apply, plan_remove, plan_rename, uses
from hds.vocabulary import (
    MIL_STD_681,
    SHIPPED,
    ColourCode,
    TypesError,
    colours_from_text,
    dump_types,
    from_dict,
    load_types,
    own_entries,
    remove,
    rename,
    with_colours,
)
from hds.wires_io import WireRow, apply_rows
from hds.yaml_writer import HarnessDoc

HARNESS = """\
# EXAMPLE: a micro-D with a factory pigtail to a D-sub. Not a real design.
connectors:
  J1:
    type: Micro-D 9 EXAMPLE
    subtype: female
    pins: [1, 2, 3, 4, 5, 6, 7, 8, 9]
  J2:
    type: D-sub 9 EXAMPLE
    pins: [1, 2, 3, 4, 5, 6, 7, 8, 9]
    pinlabels: [GND, '', '', '', '', '', '', '', '']
  P3:
    type: Test plug EXAMPLE
    pins: [A, B, '1']
cables:
  W1:
    wirecount: 3
    colors: [BK, RD, GN]
connections:
  - - J1: [1, 2, 3]
    - W1: [1, 2, 3]
    - J2: [1, 2, 3]
"""
SIDECAR = """\
# EXAMPLE data only
connectors:
  J1: {pigtail: MIL-STD-681}   # the factory pigtail
"""


@pytest.fixture
def harness(tmp_path: Path) -> Path:
    yml = tmp_path / "W9.yml"
    yml.write_text(HARNESS, encoding="utf-8")
    (tmp_path / "W9.meta.yaml").write_text(SIDECAR, encoding="utf-8")
    (tmp_path / "config").mkdir()
    return yml


def drc_hits(yml: Path, rule: str) -> list[str]:
    report = run_drc(load_harness(yml, None, yml.parent / "config"))
    return [f.message for f in report.findings if f.rule_id == rule]


def skips(yml: Path, rule: str) -> list[str]:
    report = run_drc(load_harness(yml, None, yml.parent / "config"))
    return [n.reason for n in report.not_checked if n.rule_id == rule]


# ---- R-PIG-01: the shipped code and config/types.json -------------------------------------------
def test_mil_std_681_is_shipped_for_pins_1_to_100_with_its_source() -> None:
    code = SHIPPED.colour_code("MIL-STD-681")
    assert code is not None and code.shipped and not code.hidden
    assert code.colours == MIL_STD_681 and len(code.colours) == 100
    # the chart: 10 plain colours, then white with one, two and three stripes in order
    base = ["BK", "BN", "RD", "OG", "YE", "GN", "BU", "VT", "GY"]
    pattern = [*base, "WH", *("WH" + a for a in base)]
    pattern += ["WH" + "".join(c) for c in itertools.combinations(base, 2)]
    pattern += ["WH" + "".join(c) for c in itertools.combinations(base, 3)]
    assert list(code.colours) == pattern[:100]
    assert (code.colour(1), code.colour(10), code.colour(11)) == ("BK", "WH", "WHBK")
    assert (code.colour(20), code.colour(37), code.colour(56)) == ("WHBKBN", "WHRDGN", "WHBKBNRD")
    assert (code.colour(100), code.colour(0), code.colour(101)) == ("WHBNGNVT", None, None)
    assert all(c[i : i + 2] in COLOUR_HEX for c in code.colours for i in range(0, len(c), 2))
    assert "Glenair" in code.source and "MIL-STD-681" in code.source


def test_wireviz_draws_three_and_four_colour_wires(tmp_path: Path) -> None:
    """A lead of three or four colours is a plain WireViz colour code (WHBKBN): WireViz knows it
    and draws a striped wire, so the .yml stays pure (rule 3)."""
    from wireviz.wireviz import parse

    yml = tmp_path / "stripes.yml"
    yml.write_text(
        "connectors:\n  X1: {pincount: 2}\n  X2: {pincount: 2}\n"
        "cables:\n  W1: {wirecount: 2, colors: [WHBKBN, WHBKBNRD]}\n"
        "connections:\n  - - X1: [1-2]\n    - W1: [1-2]\n    - X2: [1-2]\n",
        encoding="utf-8",
    )
    parse(yml, output_formats=("svg",), output_dir=tmp_path, output_name="stripes")
    svg = (tmp_path / "stripes.svg").read_text(encoding="utf-8")
    assert COLOUR_HEX["BN"] in svg and COLOUR_HEX["RD"] in svg  # the stripes are drawn
    assert "WHBKBNRD" in svg


def test_a_project_adds_changes_hides_and_renames_codes() -> None:
    types = from_dict(
        {
            "colour_codes": {
                "EX-4": {"name": "EXAMPLE 4-way", "colours": ["BK", "BN", "RD", "WHBK"]},
                "MIL-STD-681": {"hidden": True},
            }
        }
    )
    own = types.colour_code("EX-4")
    assert own is not None and own.colours == ("BK", "BN", "RD", "WHBK") and not own.shipped
    assert types.offered_colour_codes() == ("MIL-DTL-83513/3", "EX-4")  # the hidden one is not
    assert types.offered_colour_codes(["MIL-STD-681"]) == ("MIL-STD-681", "MIL-DTL-83513/3", "EX-4")
    assert own_entries(types) == {
        "colour_codes": {
            "MIL-STD-681": {"hidden": True},
            "EX-4": {"name": "EXAMPLE 4-way", "colours": ["BK", "BN", "RD", "WHBK"]},
        }
    }
    assert from_dict(json.loads(dump_types(types))) == types
    renamed = rename(SHIPPED, "colour_codes", "MIL-STD-681", "MIL-681-EX")
    assert renamed.colour_code("MIL-681-EX").colours == MIL_STD_681  # type: ignore[union-attr]
    assert renamed.colour_code("MIL-STD-681").hidden  # type: ignore[union-attr]
    assert remove(SHIPPED, "colour_codes", "MIL-STD-681").colour_code("MIL-STD-681").hidden  # type: ignore[union-attr]
    edited = with_colours(SHIPPED, "MIL-STD-681", MIL_STD_681[:37], "EXAMPLE: pins 1 to 37")
    assert own_entries(edited)["colour_codes"]["MIL-STD-681"]["source"] == "EXAMPLE: pins 1 to 37"
    assert colours_from_text("bk, bn  RD;WHBK") == ("BK", "BN", "RD", "WHBK")


@pytest.mark.parametrize(
    ("raw", "words"),
    [
        ({"EX": {"colours": ["BK", "XX"]}}, "colour_codes.EX.colours[1] (pin 2)"),
        ({"EX": {"colours": []}}, "colour_codes.EX.colours"),
        ({"EX": {"colours": ["bk"]}}, "(pin 1)"),
        ({"EX": {"name": "no colours"}}, "colour_codes.EX.colours"),
        ({"EX": {"colours": ["BK"], "stripes": 1}}, "unknown key"),
    ],
)
def test_a_wrong_code_is_refused_with_its_place(raw: object, words: str) -> None:
    with pytest.raises(TypesError, match=re.escape(words)):
        from_dict({"colour_codes": raw})


def test_the_schema_of_types_json_has_colour_codes() -> None:
    props = schema.schemas()["hds-config-types.schema.json"]["properties"]
    assert set(props["colour_codes"]["additionalProperties"]["properties"]) == {
        "name",
        "colours",
        "source",
        "hidden",
    }


# ---- R-PIG-02: the sidecar and the library ------------------------------------------------------
def test_a_connector_names_its_code_in_the_sidecar() -> None:
    assert ConnectorMeta.read("connectors.J1", {"pigtail": "MIL-STD-681"}).pigtail == "MIL-STD-681"
    with pytest.raises(MetaError, match="connectors.J1.pigtail"):
        ConnectorMeta.read("connectors.J1", {"pigtail": " MIL "})
    # a field of the part: a save to the library keeps it, an add from the library brings it
    assert "pigtail" in PART_FIELDS


# ---- R-PIG-03: the place of a pin in the code ---------------------------------------------------
@pytest.mark.parametrize(
    ("pin", "n"),
    [("1", 1), ("7", 7), ("07", 7), ("100", 100), ("0", None), ("A", None), ("S1", None),
     ("-1", None), ("1.5", None), ("²", None)],
)  # fmt: skip
def test_the_pin_name_read_as_a_whole_number_is_its_place(pin: str, n: int | None) -> None:
    assert pin_number(pin) == n


def test_colour_words_and_the_rows_of_a_code() -> None:
    assert colour_words("WHBKBN") == "White/Black/Brown"
    assert colour_words("BK") == "Black"
    code = ColourCode("EX", "EX", ("BK", "WHRD"))
    assert code_rows(code, 5) == [(1, "Black"), (2, "White/Red")]
    assert code_rows(code, 1) == [(1, "Black")]


# ---- R-PIG-04: fill and apply ---------------------------------------------------------------
def test_a_new_wire_on_a_pigtail_pin_gets_its_colour(harness: Path) -> None:
    doc = HarnessDoc.load(harness)
    assert expected(SHIPPED, doc.meta, "J1", "7") == "BU"
    assert expected(SHIPPED, doc.meta, "J2", "7") is None  # no pigtail
    cable, wire = doc.add_wire(("J1", "7"), ("J2", "7"))
    assert fill_wire(doc, SHIPPED, cable, wire) == "BU"
    assert doc.wire_fields(cable, wire)["colour"] == "BU"
    typed = doc.add_wire(("J1", "8"), ("J2", "8"), colour="GY")
    assert fill_wire(doc, SHIPPED, *typed) is None  # a typed colour stays
    assert doc.wire_fields(*typed)["colour"] == "GY"
    assert recolour_wire(doc, SHIPPED, *typed) == "VT"  # an end moved onto the pin: its colour


def test_apply_pigtail_colours_recolours_every_wire_on_the_connector(harness: Path) -> None:
    doc = HarnessDoc.load(harness)
    doc.add_wire(("J1", "9"), ("P3", "A"))
    done = apply_pigtail(doc, SHIPPED, "J1")
    assert done.code == "MIL-STD-681"
    assert [c.text for c in done.changed] == ["W1:2 RD -> BN", "W1:3 GN -> RD", "W2:1 none -> GY"]
    assert doc.wire_colours("W1") == ["BK", "BN", "RD"]
    assert apply_pigtail(doc, SHIPPED, "J1").changed == ()  # nothing left to change
    with pytest.raises(ValueError, match="J2 has no pigtail colour code"):
        apply_pigtail(doc, SHIPPED, "J2")
    yaml.safe_load(doc.to_yaml())  # pure WireViz: only colors changed
    assert "pigtail:" not in doc.to_yaml()


# ---- R-PIG-05: the wires import --------------------------------------------------------------
def test_the_wires_import_fills_missing_colours_from_the_pigtail_code(harness: Path) -> None:
    doc = HarnessDoc.load(harness)
    rows = [
        WireRow(from_end="J1:4", to_end="J2:4", line=1),  # no Colour column: filled
        WireRow(from_end="J1:5", to_end="J2:5", colour="", line=2),  # an empty cell: filled
        WireRow(from_end="J1:6", to_end="J2:6", colour="WH", line=3),  # typed: kept
    ]
    result = apply_rows(doc, rows, SHIPPED)
    assert result.ok and result.added == 3 and result.filled == 2
    colours = {(w.from_pin): doc.wire_fields(w.cable, w.wire)["colour"] for w in doc.wires()}
    assert (colours["4"], colours["5"], colours["6"]) == ("OG", "YE", "WH")
    plain = HarnessDoc.load(harness)
    assert apply_rows(plain, rows[:1]).filled == 0  # without the types nothing is filled in


def test_the_wires_command_says_how_many_colours_it_filled(
    harness: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    rows = tmp_path / "rows.csv"
    rows.write_text("From,To\nJ1:4,J2:4\nJ1:5,J2:5\n", encoding="utf-8")
    assert main(["wires", str(harness), "--import", str(rows)]) == 0
    assert "2 wire colours filled in from the pigtail colour codes" in capsys.readouterr().out
    doc = HarnessDoc.load(harness)
    by_pin = {w.from_pin: doc.wire_fields(w.cable, w.wire)["colour"] for w in doc.wires()}
    assert (by_pin["4"], by_pin["5"]) == ("OG", "YE")


# ---- R-PIG-06: the rule pigtail-colour ---------------------------------------------------------
def test_pigtail_colour_names_connector_pin_expected_and_found_colour(harness: Path) -> None:
    assert drc_hits(harness, "pigtail-colour") == [
        "W1:2 on J1:2 is RD; the pigtail colour code MIL-STD-681 gives pin 2 the colour BN (Brown)",
        "W1:3 on J1:3 is GN; the pigtail colour code MIL-STD-681 gives pin 3 the colour RD (Red)",
    ]
    doc = HarnessDoc.load(harness)
    apply_pigtail(doc, SHIPPED, "J1")
    doc.save(harness)
    assert drc_hits(harness, "pigtail-colour") == []


def test_two_pigtails_that_ask_for_two_colours_are_one_finding(harness: Path) -> None:
    (harness.parent / "W9.meta.yaml").write_text(
        "connectors:\n  J1: {pigtail: MIL-STD-681}\n  J2: {pigtail: EX-REV}\n", encoding="utf-8"
    )
    codes = {"colour_codes": {"EX-REV": {"colours": ["BK", "RD", "BN"], "source": "EXAMPLE"}}}
    (harness.parent / "config" / "types.json").write_text(json.dumps(codes), encoding="utf-8")
    hits = drc_hits(harness, "pigtail-colour")
    assert hits == [
        "W1:2 joins J1:2 (pigtail colour code MIL-STD-681: BN) and J2:2 (pigtail colour code "
        "EX-REV: RD): the two codes ask for different colours; the wire is RD",
        "W1:3 joins J1:3 (pigtail colour code MIL-STD-681: RD) and J2:3 (pigtail colour code "
        "EX-REV: BN): the two codes ask for different colours; the wire is GN",
    ]


def test_an_unknown_code_and_a_pin_without_a_number_are_reported(harness: Path) -> None:
    (harness.parent / "W9.meta.yaml").write_text(
        "connectors:\n  J1: {pigtail: MIL-STD-68}\n  P3: {pigtail: MIL-STD-681}\n",
        encoding="utf-8",
    )
    doc = HarnessDoc.load(harness)
    doc.add_wire(("P3", "A"), ("J2", "9"))
    doc.save(harness)
    hits = drc_hits(harness, "pigtail-colour")
    assert hits == [
        "J1: the pigtail colour code MIL-STD-68 is not a code of the project (config/types.json "
        "colour_codes: MIL-STD-681 and MIL-DTL-83513/3); its wires are not checked"
    ]
    assert skips(harness, "pigtail-colour") == [
        "The colour of the wire on P3:A was not checked against the pigtail colour code "
        "MIL-STD-681: its name is not a whole number"
    ]


def test_wire_colour_leaves_a_pigtail_lead_to_pigtail_colour(harness: Path) -> None:
    colours = {"placeholder": False, "signal_colours": {"GND": ["GY"]}}
    (harness.parent / "config" / "colours.json").write_text(json.dumps(colours), encoding="utf-8")
    assert drc_hits(harness, "wire-colour") == []  # J2:1 GND is on the pigtail lead J1:1


# ---- R-PIG-07: the Notes sheet of the plan ---------------------------------------------------
def test_the_notes_sheet_prints_the_table_of_each_code_used(harness: Path, tmp_path: Path) -> None:
    view = load_harness(harness, None, harness.parent / "config")
    notes = next(s for s, _o in front_sheets(view) if s.name == "Notes")
    cells = [[c.value if c is not None else "" for c in row] for row in notes.rows]
    flat = [r for r in cells if any(v != "" for v in r)]
    at = next(i for i, r in enumerate(flat) if r[1:2] == ["MIL-STD-681 pigtail colour code"])
    # the connectors that use it with their lead length (R111: J1 is not spliced)
    assert flat[at + 1][1:3] == ["Used by", "Lead length"]
    assert flat[at + 2][1:3] == ["J1", "not spliced"]
    assert flat[at + 3][1:3] == ["Pin", "Color"]
    assert flat[at + 4][1:3] == [1, "Black"]
    assert flat[at + 12][1:3] == [9, "Grey"]  # pins 1 to 9: the highest pin of J1
    assert "Glenair" in str(flat[at + 13][1])  # the source under the table
    assert flat[at + 14][1] == "Legend of Harness Design Studio"  # under the table (R111)
    sheets = sheets_of(plan_bytes(view))
    assert any("MIL-STD-681 pigtail colour code" in map(str, r) for r in sheets["Notes"])
    out = write_plan(view, tmp_path / "W9.ods")
    assert verify_plan(out, view) == []


def test_a_code_the_project_lacks_reads_to_fill_in(harness: Path, tmp_path: Path) -> None:
    (harness.parent / "W9.meta.yaml").write_text(
        "connectors:\n  J1: {pigtail: EX-NONE}\n", encoding="utf-8"
    )
    view = load_harness(harness, None, harness.parent / "config")
    notes, opened = next((s, o) for s, o in front_sheets(view) if s.name == "Notes")
    assert any("EX-NONE" in what for _s, _c, what in opened)
    assert verify_plan(write_plan(view, tmp_path / "W9.ods"), view) == []
    assert notes.name == "Notes"


# ---- R-PIG-08: rename, remove and the command line --------------------------------------------
def test_a_rename_of_a_code_goes_through_the_sidecars(harness: Path) -> None:
    folder, config = harness.parent, harness.parent / "config"
    assert uses(folder, config, "colour_codes", "MIL-STD-681") == ["W9.meta.yaml: pigtail of J1"]
    plan = plan_rename(folder, config, "colour_codes", "MIL-STD-681", "MIL-681-EX")
    assert "W9.meta.yaml: pigtail MIL-STD-681 -> MIL-681-EX (1 connector)" in plan.lines
    apply(plan)
    text = (folder / "W9.meta.yaml").read_text(encoding="utf-8")
    assert "J1: {pigtail: MIL-681-EX}   # the factory pigtail" in text  # the comment stays
    types = load_types(config)
    assert types.colour_code("MIL-681-EX").colours == MIL_STD_681  # type: ignore[union-attr]
    assert drc_hits(harness, "pigtail-colour")  # still checked under the new name
    with pytest.raises(ValueError, match="still used"):
        plan_remove(folder, config, "colour_codes", "MIL-681-EX")


def test_the_types_command_lists_adds_and_sets_codes(
    harness: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = str(harness.parent)
    assert main(["types", "list", folder]) == 0
    listed_text = capsys.readouterr().out
    table_i = "MIL-STD-681: MIL-STD-681 Table I order, as printed by Glenair (no repeat); 100 pins"
    assert table_i in listed_text
    assert "MIL-DTL-83513/3: MIL-DTL-83513/3 note 5 (cavity number minus 1, repeats every 10)" in (
        listed_text
    )
    assert main(["types", "add", "colour_codes", "EX-3", folder, "--colours", "BK BN RD",
                 "--source", "EXAMPLE"]) == 0  # fmt: skip
    assert main(["types", "code", "EX-3", "BK, BN, WHRD", folder]) == 0
    code = load_types(harness.parent / "config").colour_code("EX-3")
    assert code is not None and code.colours == ("BK", "BN", "WHRD") and code.source == "EXAMPLE"
    capsys.readouterr()
    assert main(["types", "list", folder, "--json"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert [c["key"] for c in listed["colour_codes"]] == ["MIL-STD-681", "MIL-DTL-83513/3", "EX-3"]
    assert listed["own"]["colour_codes"]["EX-3"]["colours"] == ["BK", "BN", "WHRD"]
