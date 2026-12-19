# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The plan leftovers of the team template (roadmap R111, R-PLAN-50 to R-PLAN-57).

- the sidecar `pigtail_length` of a connector (the length the bench cuts the factory leads to,
  typed with its unit), printed after each lead colour and in the pigtail table of Notes;
- the sheet Notes with the pigtail tables in B and C and the team notes beside them in E, the
  legend under both (`plan.json` `notes_layout`, default `beside`; `stacked` as before);
- the head of each far connector over its far pin column;
- the line "Reference Pinout Sorted from Source" over the reference pinout of a far box;
- the splice name prefix (`config/types.json` `splice_prefix`).

Every plan here is checked again by the independent check (`verify_plan`). All names and values
are invented EXAMPLE data."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from test_plan53 import cells_of

from hds import types_edit
from hds.adapter import load_harness
from hds.cli import main
from hds.meta import ConnectorMeta, MetaError, lead_length
from hds.ods import lead_rows, verify_plan, write_plan
from hds.ods.layout53 import front_sheets
from hds.schema import schemas
from hds.vocabulary import (
    SHIPPED,
    TypesError,
    dump_types,
    from_dict,
    load_types,
    own_entries,
    with_splice_prefix,
)
from hds.yaml_writer import HarnessDoc

HARNESS = """\
# EXAMPLE: a micro-D with a factory pigtail spliced to the harness wires. Not a real design.
connectors:
  J1:
    type: Micro-D 9 EXAMPLE
    pins: [1, 2, 3, 4, 5, 6, 7, 8, 9]
  J2:
    type: Test plug EXAMPLE
    pins: [1, 2, 3, 4]
cables:
  W1:
    wirecount: 3
    colors: [BK, RD, GN]
    length: 1
connections:
  - - J1: [1, 2, 3]
    - W1: [1, 2, 3]
    - J2: [3, 2, 1]
"""
SIDECAR = """\
# EXAMPLE data only
connectors:
  J1: {pigtail: MIL-STD-681, pigtail_splice: true, plan_side: near, pigtail_length: 150 mm}
  J2: {plan_side: far, mates_device: EX_UNIT, mates_connector: J5}
"""
NOTES = {
    "placeholder": False,
    "notes": ["Labels name each line left open on purpose (EXAMPLE).",
              {"heading": "Levels (EXAMPLE)", "lines": ["28V power", "3V3 data"]}],
}  # fmt: skip


@pytest.fixture
def harness(tmp_path: Path) -> Path:
    yml = tmp_path / "W9.yml"
    yml.write_text(HARNESS, encoding="utf-8")
    (tmp_path / "W9.meta.yaml").write_text(SIDECAR, encoding="utf-8")
    (tmp_path / "config").mkdir()
    return yml


def _view(yml: Path):  # type: ignore[no-untyped-def]
    return load_harness(yml, None, yml.parent / "config")


def _plan(yml: Path) -> tuple[bytes, list[str]]:
    """The plan of `yml` and what the independent check finds in it."""
    view = _view(yml)
    out = write_plan(view, yml.parent / "W9.ods")
    return out.read_bytes(), verify_plan(out, view)


def _rows(yml: Path, sheet: str) -> list[list[object]]:
    found = next(s for s, _o in front_sheets(_view(yml)) if s.name == sheet)
    return [[c.value if c is not None else "" for c in row] for row in found.rows]


def _opened(yml: Path, sheet: str) -> list[tuple[str, str, str]]:
    return next(o for s, o in front_sheets(_view(yml)) if s.name == sheet)


def _sidecar(yml: Path, text: str) -> None:
    (yml.parent / "W9.meta.yaml").write_text(text, encoding="utf-8")


def _plan_json(yml: Path, data: dict[str, object]) -> None:
    (yml.parent / "config" / "plan.json").write_text(json.dumps(data), encoding="utf-8")


# ---- R-PLAN-50: the sidecar key pigtail_length -----------------------------------------------
def test_the_lead_length_is_a_number_with_its_unit() -> None:
    """Fails before R111: the sidecar had no pigtail_length."""
    rec = ConnectorMeta.read("connectors.J1", {"pigtail": "MIL-STD-681", "pigtail_length": "150mm"})
    assert rec.pigtail_length == "150 mm"  # kept as a person reads it
    assert rec.to_dict()["pigtail_length"] == "150 mm"
    assert [lead_length(v) for v in ("18 in", "0.45 m", " 12 cm ")] == ["18 in", "0.45 m", "12 cm"]
    for bad in ("150", 150, "0 mm", "18 inch", "-5 mm", "150 mm long"):
        with pytest.raises(MetaError, match=r"connectors\.J1\.pigtail_length: .*150 mm or 18 in"):
            ConnectorMeta.read("connectors.J1", {"pigtail_length": bad})
    schema = schemas()["hds-meta.schema.json"]
    assert "pigtail_length" in json.dumps(schema)


# ---- R-PLAN-51: the length after each lead colour --------------------------------------------
def test_each_lead_cell_names_the_length_the_leads_are_cut_to(harness: Path) -> None:
    data, problems = _plan(harness)
    assert problems == []
    c = cells_of(data, "W9")
    leads = [v for (v, _f) in c.values() if isinstance(v, str) and v.endswith(", 150 mm")]
    assert leads == ["Black (BK), 150 mm", "Brown (BN), 150 mm", "Red (RD), 150 mm"]
    production = cells_of(data, "Production")
    assert any(v == "Brown (BN), 150 mm" for v, _f in production.values())
    cut = cells_of(data, "Cut list")
    assert any(v == "J1.2: Brown (BN), 150 mm" for v, _f in cut.values())
    # the table of spliced leads of the PDF for print
    assert [r[2] for r in lead_rows(_view(harness))] == [
        "Black (BK), 150 mm",
        "Brown (BN), 150 mm",
        "Red (RD), 150 mm",
    ]


def test_without_a_length_the_lead_shows_its_colour_only(harness: Path) -> None:
    _sidecar(harness, SIDECAR.replace(", pigtail_length: 150 mm", ""))
    data, problems = _plan(harness)
    assert problems == []
    c = cells_of(data, "W9")
    assert any(v == "Brown (BN)" for v, _f in c.values())
    assert not any(isinstance(v, str) and " mm" in v and "(BN)" in v for v, _f in c.values())


# ---- R-PLAN-52: the pigtail table names each connector with its lead length -------------------
def test_the_pigtail_table_lists_the_lead_length_of_each_connector(harness: Path) -> None:
    rows = _rows(harness, "Notes")
    at = next(i for i, r in enumerate(rows) if r[1:2] == ["MIL-STD-681 pigtail colour code"])
    assert rows[at + 1][1:3] == ["Used by", "Lead length"]
    assert rows[at + 2][1:3] == ["J1", "150 mm"]
    assert rows[at + 3][1:3] == ["Pin", "Color"]
    assert rows[at + 4][1:3] == [1, "Black"]
    assert _opened(harness, "Notes") == []


def test_spliced_leads_without_a_length_read_to_fill_in(harness: Path) -> None:
    """Rule 5: nothing is invented; the bench is told that the length is missing."""
    _sidecar(harness, SIDECAR.replace(", pigtail_length: 150 mm", ""))
    rows = _rows(harness, "Notes")
    at = next(i for i, r in enumerate(rows) if r[1:2] == ["J1"])
    assert rows[at][2] == "to fill in"
    assert _opened(harness, "Notes") == [
        ("Notes", f"C{at + 1}", "the length of the pigtail leads of J1 (sidecar pigtail_length)")
    ]
    assert _plan(harness)[1] == []
    # leads that are the harness wires themselves need no length of their own
    _sidecar(harness, SIDECAR.replace(" pigtail_splice: true,", "").replace(
        ", pigtail_length: 150 mm", ""))  # fmt: skip
    rows = _rows(harness, "Notes")
    assert rows[at][1:3] == ["J1", "not spliced"]
    assert _plan(harness)[1] == []


# ---- R-PLAN-53: Notes beside (the default) and stacked ----------------------------------------
def test_the_team_notes_stand_beside_the_pigtail_table(harness: Path) -> None:
    """Fails before R111: the team notes, the legend and the tables were one under the other in
    column B, and the sheet printed the table on a page of its own (VIS4-18)."""
    _plan_json(harness, NOTES)
    rows = _rows(harness, "Notes")
    assert rows[4][1] == "MIL-STD-681 pigtail colour code"  # B5
    assert rows[4][4] == "Team notes"  # E5, beside it
    assert rows[5][4] == "Labels name each line left open on purpose (EXAMPLE)."
    assert rows[7][4] == "Levels (EXAMPLE)"
    legend = next(i for i, r in enumerate(rows) if r[1:2] == ["Legend of Harness Design Studio"])
    table_end = next(i for i, r in enumerate(rows) if r[1:3] == [9, "Grey"])
    assert legend > table_end + 1  # the legend under the table and its source line
    assert str(rows[legend + 1][1]).startswith("Direction: PWR-IN")
    sheet = next(s for s, _o in front_sheets(_view(harness)) if s.name == "Notes")
    # one A4 portrait page wide, a little smaller to fit one page tall (R116, VIS4-18)
    assert 80 <= sheet.page.scale <= 100 and not sheet.page.landscape
    assert sum(sheet.widths) <= 190
    assert sheet.rows[legend + 1][1].span == 4  # type: ignore[union-attr]  # across B to E
    assert _plan(harness)[1] == []


def test_a_team_keeps_the_stacked_notes(harness: Path) -> None:
    _plan_json(harness, {**NOTES, "notes_layout": "stacked"})
    rows = _rows(harness, "Notes")
    assert rows[4][1] == "Team notes"  # B5, as before
    assert all(len(r) < 5 or r[4] == "" for r in rows)  # nothing in column E
    legend = next(i for i, r in enumerate(rows) if r[1:2] == ["Legend of Harness Design Studio"])
    table = next(i for i, r in enumerate(rows) if r[1:2] == ["MIL-STD-681 pigtail colour code"])
    assert table > legend  # the tables after the legend
    assert _plan(harness)[1] == []
    with pytest.raises(Exception, match="notes_layout"):
        _plan_json(harness, {**NOTES, "notes_layout": "side"})
        _view(harness)


# ---- R-PLAN-54: the far heads over the far pin columns ----------------------------------------
def test_each_far_connector_has_its_head_over_its_pin_column(harness: Path) -> None:
    """Fails before R111: only the near connector had a head; the far pin column had none."""
    data, problems = _plan(harness)
    assert problems == []
    c = cells_of(data, "W9")
    heads = {a: v for a, (v, _f) in c.items() if v == "Harness Side"}
    assert len(heads) == 2  # over the harness side and over the far pin column
    far_head = next(v for v, _f in c.values() if isinstance(v, str) and v.endswith(":EX_UNIT:J5]"))
    assert far_head == "to fill in [W9:EX_UNIT:J5]"  # the default label: MPN [H:D:C] (R100)
    assert "Device Side" in [v for v, _f in c.values()]
    assert sum(1 for v, _f in c.values() if v == "Device Side") == 1  # the far device side


# ---- R-PLAN-55: the line over the reference pinout --------------------------------------------
def test_the_reference_pinout_says_its_pin_order(harness: Path) -> None:
    rows = _rows(harness, "W9")
    lines = [v for r in rows for v in r if "Reference Pinout Sorted from Source" in str(v)]
    assert lines == [
        "EX_UNIT Reference Pinout Sorted from Source: the pin order of the harness (no ICD pin "
        "order given, sidecar icd_order)"
    ]
    _sidecar(harness, SIDECAR.replace("mates_connector: J5}", "mates_connector: J5, "
                                      "icd_order: ['4', '3', '2', '1']}"))  # fmt: skip
    rows = _rows(harness, "W9")
    at = next((r, c) for r, row in enumerate(rows) for c, v in enumerate(row)
              if "Reference Pinout" in str(v))  # fmt: skip
    assert str(rows[at[0]][at[1]]).endswith("the pin order of the ICD (sidecar icd_order)")
    assert rows[at[0] + 1][at[1]] == "Data from CON_EX_UNIT-J5"
    assert [rows[at[0] + 3 + n][at[1]] for n in range(4)] == [4, 3, 2, 1]  # the ICD order
    assert _plan(harness)[1] == []


# ---- R-PLAN-56: the splice name prefix --------------------------------------------------------
def test_the_shipped_splice_prefix_names_splices_as_before() -> None:
    assert SHIPPED.splice_prefix == "S"
    assert "splice_prefix" not in own_entries(SHIPPED)
    assert HarnessDoc().add_splice() == "S1"


def test_a_new_splice_takes_the_prefix_of_the_project(harness: Path) -> None:
    """Fails before R111: every new splice was S<n>, whatever the team writes."""
    d = HarnessDoc.load(harness)
    d.add_splice("S1")  # a splice of before keeps its name
    assert d.add_splice(prefix="SP") == "SP1"
    sid, _new = d.split_wire("W1", 1, prefix="SP")  # Split wire at a splice
    assert sid == "SP2"
    assert d.add_splice("EX_S9") == "EX_S9"  # a name of a wire list is kept as it is


def test_the_splice_prefix_is_read_written_and_checked() -> None:
    t = from_dict({"splice_prefix": "SP", "joint_prefix": "SJ"})
    assert (t.splice_prefix, t.joint_prefix) == ("SP", "SJ")
    assert json.loads(dump_types(t)) == {"joint_prefix": "SJ", "splice_prefix": "SP"}
    assert from_dict(json.loads(dump_types(t))) == t
    for bad in ("", "1S", "SP1", "S P", 5, None):
        with pytest.raises(TypesError, match="splice_prefix: give the first letters of a splice"):
            from_dict({"splice_prefix": bad})
    with pytest.raises(TypesError):
        with_splice_prefix(SHIPPED, "S 1")
    schema = schemas()["hds-config-types.schema.json"]
    assert schema["properties"]["splice_prefix"]["type"] == "string"


def test_the_types_command_sets_the_splice_prefix(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "config").mkdir()
    assert main(["types", "splice-prefix", "SP", str(tmp_path)]) == 0
    assert "New splices are named SP1, SP2" in capsys.readouterr().out
    assert load_types(tmp_path / "config").splice_prefix == "SP"
    assert main(["types", "list", str(tmp_path)]) == 0
    assert "Splice name prefix: SP" in capsys.readouterr().out
    assert main(["types", "list", "--json", str(tmp_path)]) == 0
    assert json.loads(capsys.readouterr().out)["splice_prefix"] == "SP"
    assert main(["types", "splice-prefix", "SP9", str(tmp_path)]) == 2
    plan = types_edit.plan_change(tmp_path / "config", with_splice_prefix(SHIPPED, "XS"))
    assert any("New splices are named XS1, XS2" in line for line in plan.lines)
