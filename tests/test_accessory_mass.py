# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The accessories in the mass budget (roadmap R146): the WireViz `additional_components` of a
connector or a cable (backshells, sleeving, ties, labels) may get a `part_id` in the sidecar
(`accessories.<owner>.<row>`), and the budget adds a line for each: a length (multiplier
`length` or `total_length`, or the unit mm, cm or m) times `mass_g_per_m`, else the BOM quantity
(qty times the multiplier) times `mass_g`. No mass is invented: a line without a part or a mass
says why and makes the total incomplete. The `.yml` stays pure WireViz. All parts and values are
EXAMPLE data, not real masses."""

from __future__ import annotations

import json
import re
import zipfile
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
import yaml
from test_budget import budget_of, budget_rows, harness
from test_ods_verify import rewrite

from hds.adapter import load_harness
from hds.budget import NOT_COUNTED, harness_budget, number_text
from hds.clipboard import copy_items, paste_items
from hds.meta import Meta, MetaError
from hds.ods import TO_FILL, verify_plan
from hds.project_status import read_status
from hds.schema import meta_schema
from hds.yaml_writer import DocError, HarnessDoc
from wireviz import wireviz
from wireviz.wv_bom import generate_bom

YML = """\
connectors:
  J1:
    pins: [1, 2, 3]
    additional_components:
      - {type: Backshell, mpn: BS-EX}
      - {type: Boot, qty_multiplier: pincount}
  J2: {pins: [1, 2, 3]}
cables:
  W1:
    wirecount: 3
    length: 1.5
    additional_components:
      - {type: Sleeving, qty_multiplier: length, unit: m}
      - {type: Heat shrink, qty: 30, unit: mm, qty_multiplier: wirecount}
      - {type: Tie, qty: 4}
      - {type: Lacing, qty: 1.1, qty_multiplier: total_length}
connections:
  - - J1: [1, 2, 3]
    - W1: [1, 2, 3]
    - J2: [1, 2, 3]
"""
META: dict[str, Any] = {
    "accessories": {
        "J1": {"1": {"part_id": "BS-EX"}, "2": {"part_id": "BOOT-EX"}},
        "W1": {"1": {"part_id": "SLV-EX"}, "2": {"part_id": "HS-EX"}, "3": {"part_id": "TIE-EX"},
               "4": {"part_id": "LACE-EX"}},
    }
}  # fmt: skip
PARTS: dict[str, Any] = {
    "placeholder": False,
    "parts": {
        "BS-EX": {"mass_g": 8.5},
        "BOOT-EX": {"mass_g": 0.2},
        "SLV-EX": {"mass_g_per_m": 4},
        "HS-EX": {"mass_g_per_m": 1.1},
        "TIE-EX": {"mass_g": 0.15},
        "LACE-EX": {"mass_g_per_m": 0.5},
    },
}
# 8.5 + 3 x 0.2 + 1.5 m x 4 + 3 x 30 mm x 1.1 + 4 x 0.15 + 1.1 x 3 x 1.5 m x 0.5, exactly
TOTAL = Decimal("8.5") + Decimal("0.6") + 6 + Decimal("0.099") + Decimal("0.6") + Decimal("2.475")


def accessory_lines(b: Any) -> list[tuple[str, str | None, str, str | None, str | None]]:
    return [
        (
            m.item,
            m.part,
            number_text(Decimal(m.count)),
            None if m.length_mm is None else number_text(m.length_mm),
            None if m.mass_g is None else number_text(m.mass_g),
        )
        for m in b.masses
        if m.kind == "accessory"
    ]


def accessories(tmp_path: Path, **kw: Any) -> Path:
    kw.setdefault("yml", YML)
    kw.setdefault("meta", META)
    kw.setdefault("parts", PARTS)
    return harness(tmp_path, **kw)


# ---- the budget ---------------------------------------------------------------------------------


def test_each_accessory_counts_by_its_pieces_or_its_length(tmp_path: Path) -> None:
    b = budget_of(accessories(tmp_path))
    assert accessory_lines(b) == [
        ("J1 accessory 1: Backshell", "BS-EX", "1", None, "8.5"),
        ("J1 accessory 2: Boot", "BOOT-EX", "3", None, "0.6"),  # qty 1 x pincount 3
        ("W1 accessory 1: Sleeving", "SLV-EX", "1.5", "1500", "6"),  # the cable's length
        ("W1 accessory 2: Heat shrink", "HS-EX", "90", "90", "0.099"),  # 30 mm x 3 wires
        ("W1 accessory 3: Tie", "TIE-EX", "4", None, "0.6"),
        ("W1 accessory 4: Lacing", "LACE-EX", "4.95", "4950", "2.475"),  # 1.1 x 3 x 1.5 m
    ]
    assert [m.unit for m in b.masses if m.kind == "accessory"] == [
        "g",
        "g",
        "g/m",
        "g/m",
        "g",
        "g/m",
    ]
    assert b.total_g == TOTAL  # the connectors and the wires have no part here:
    assert b.missing == 3  # J1, J2 and the wires of W1 count as lines without a mass


def test_the_bom_quantity_is_the_one_of_wireviz(tmp_path: Path) -> None:
    """The Count of an accessory line is the quantity of its row in the WireViz BOM."""
    path = accessories(tmp_path)
    view = load_harness(path, None, path.parent / "config")
    counts = {m.item.split(": ")[1]: Decimal(m.count) for m in harness_budget(view).masses
              if m.kind == "accessory"}  # fmt: skip
    bom = {str(row["description"]): Decimal(str(row["qty"])) for row in generate_bom(view.harness)}
    assert {name: bom[name] for name in counts} == counts


@pytest.mark.parametrize(
    ("change", "item", "why"),
    [
        (lambda p, m: m["accessories"]["J1"].pop("1"), "J1 accessory 1: Backshell",
         "no part_id of the accessory in the sidecar"),
        (lambda p, m: p["parts"].pop("SLV-EX"), "W1 accessory 1: Sleeving",
         "SLV-EX is not in config/parts.json"),
        (lambda p, m: p["parts"]["TIE-EX"].update({"mass_g_per_m": 2}) or
         p["parts"]["TIE-EX"].pop("mass_g"), "W1 accessory 3: Tie",
         "config/parts.json gives no mass_g for TIE-EX (it gives mass_g_per_m: the accessory is "
         "counted in pieces; give it the unit mm, cm, m, km, in or ft to count its length)"),
        (lambda p, m: p["parts"]["HS-EX"].update({"mass_g": 1}) or
         p["parts"]["HS-EX"].pop("mass_g_per_m"), "W1 accessory 2: Heat shrink",
         "config/parts.json gives no mass_g_per_m for HS-EX (it gives mass_g: the accessory is "
         "counted by its length; give it no length unit and no length multiplier to count it in "
         "pieces)"),
    ],
)  # fmt: skip
def test_an_accessory_without_a_mass_says_why(
    tmp_path: Path, change: Any, item: str, why: str
) -> None:
    parts, meta = json.loads(json.dumps(PARTS)), json.loads(json.dumps(META))
    change(parts, meta)
    b = budget_of(accessories(tmp_path, parts=parts, meta=meta))
    gone = [m for m in b.masses if m.kind == "accessory" and m.mass_g is None]
    assert [(m.item, m.note) for m in gone] == [(item, why)]
    assert b.missing == 4 and b.total_g < TOTAL


def test_a_length_accessory_of_a_cable_without_a_length_has_no_mass(tmp_path: Path) -> None:
    b = budget_of(accessories(tmp_path, yml=YML.replace("    length: 1.5\n", "")))
    sleeve = next(m for m in b.masses if m.item == "W1 accessory 1: Sleeving")
    assert sleeve.mass_g is None and sleeve.length_mm is None
    assert sleeve.note == "the cable W1 has no length"


def test_the_plan_lists_the_accessories_and_its_check_works_them_out_again(
    tmp_path: Path,
) -> None:
    path = accessories(tmp_path / "h")
    out, rows = budget_rows(path, tmp_path)  # verify_plan finds nothing
    data = [r for r in rows[4:] if len(r) > 1]
    assert ["accessory", "J1 accessory 2: Boot", "BOOT-EX", 3.0, "", 0.2, "", 0.6] in data
    assert ["accessory", "W1 accessory 1: Sleeving", "SLV-EX", 1.5, 1500.0, "", 4.0, 6.0] in data
    assert NOT_COUNTED in rows[1][0] and "sleeving, ties, labels" not in rows[1][0]
    with zipfile.ZipFile(out) as z:
        assert 'office:value="2.475"' in z.read("content.xml").decode()
    rewrite(out, "content.xml", lambda t: re.sub(r"2\.475", "2.47", t, count=1))
    problems = verify_plan(out, load_harness(path, None, path.parent / "config"))
    assert any("Budget" in p for p in problems)


def test_an_accessory_without_a_part_reads_to_fill_in_on_the_plan(tmp_path: Path) -> None:
    meta = json.loads(json.dumps(META))
    del meta["accessories"]["W1"]["3"]
    _, rows = budget_rows(accessories(tmp_path / "h", meta=meta), tmp_path)
    tie = next(r for r in rows if r[:2] == ["accessory", "W1 accessory 3: Tie"])
    assert tie[2] == TO_FILL and tie[7] == TO_FILL
    assert tie[8] == "no part_id of the accessory in the sidecar"


def test_the_project_mass_counts_the_accessories(tmp_path: Path) -> None:
    folder = tmp_path / "project"
    accessories(folder)
    status = read_status(folder)
    assert status.mass()[0] == TOTAL


# ---- the sidecar --------------------------------------------------------------------------------


def test_the_sidecar_key_is_strict_and_named_in_the_schema(tmp_path: Path) -> None:
    m = Meta.from_dict(META)
    assert m.accessory("W1", 2).part_id == "HS-EX" and m.accessory("W1", 9).part_id is None
    assert list(m.to_dict()) == ["accessories"]
    assert list(m.to_dict()["accessories"]["W1"]) == ["1", "2", "3", "4"]
    with pytest.raises(MetaError, match=r"accessories\.J1\.0: give the row"):
        Meta.from_dict({"accessories": {"J1": {"0": {"part_id": "X"}}}})
    with pytest.raises(MetaError, match=r"accessories\.J1\.first: give the row"):
        Meta.from_dict({"accessories": {"J1": {"first": {"part_id": "X"}}}})
    with pytest.raises(MetaError, match=r"accessories\.J1\.1\.mass: unknown field"):
        Meta.from_dict({"accessories": {"J1": {"1": {"mass": 3}}}})
    props = meta_schema()["properties"]
    assert list(props).index("accessories") == list(props).index("wires") + 1
    rows = props["accessories"]["additionalProperties"]
    assert rows["propertyNames"] == {"pattern": "^[1-9][0-9]*$"}
    assert set(rows["additionalProperties"]["properties"]) == {"part_id"}


@pytest.mark.parametrize(
    ("meta", "message"),
    [
        ({"accessories": {"J2": {"1": {"part_id": "X"}}}}, r"accessories\.J2\.1: J2 has no "),
        ({"accessories": {"W1": {"5": {"part_id": "X"}}}}, r"accessories\.W1\.5: W1 has only 4"),
        ({"accessories": {"J9": {"1": {"part_id": "X"}}}}, r"accessories\.J9: there is no conn"),
    ],
)  # fmt: skip
def test_a_key_that_names_no_accessory_is_an_error(
    tmp_path: Path, meta: dict[str, Any], message: str
) -> None:
    path = accessories(tmp_path, meta=meta)
    with pytest.raises(MetaError, match=message):
        load_harness(path)


def test_the_yml_stays_pure_wireviz(tmp_path: Path) -> None:
    d = HarnessDoc.from_yaml(YML)
    d.set_accessory("cable", "W1", 2, "part_id", "TIE-EX")
    out = tmp_path / "W001.yml"
    d.save(out)
    assert "part_id" not in out.read_text(encoding="utf-8")
    assert yaml.safe_load(out.with_name("W001.meta.yaml").read_text(encoding="utf-8")) == {
        "accessories": {"W1": {"3": {"part_id": "TIE-EX"}}}
    }
    harness = wireviz.parse(out, return_types="harness")  # upstream WireViz reads it as it is
    assert len(harness.cables["W1"].additional_components) == 4


# ---- the edits of the document ------------------------------------------------------------------


def doc() -> HarnessDoc:
    d = HarnessDoc.from_yaml(YML)
    d.meta = Meta.from_dict(META)
    return d


def test_the_part_of_an_accessory_is_set_and_cleared() -> None:
    d = doc()
    assert d.accessory_part("cable", "W1", 0) == "SLV-EX"
    d.set_accessory("cable", "W1", 0, "part_id", " SLV-2 ")
    assert d.accessory_part("cable", "W1", 0) == "SLV-2"
    d.set_accessory("cable", "W1", 0, "part_id", "")
    assert d.accessory_part("cable", "W1", 0) is None and "1" not in d.meta.accessories["W1"]
    with pytest.raises(DocError, match="type of a new accessory first"):
        d.set_accessory("connector", "J2", 0, "part_id", "BS-EX")
    d.check()


def test_a_removed_accessory_takes_its_part_and_the_rows_after_it_move_up() -> None:
    d = doc()
    d.set_accessory("cable", "W1", 1, "type", "")  # remove Heat shrink, row 2
    assert [a["type"] for a in d.accessories("cable", "W1")] == ["Sleeving", "Tie", "Lacing"]
    assert [d.accessory_part("cable", "W1", i) for i in range(3)] == ["SLV-EX", "TIE-EX", "LACE-EX"]
    d.check()


def test_a_paste_of_cells_sets_the_part_column_too() -> None:
    d = doc()
    d.set_accessory_cells("connector", "J2", 0, 0, [["Label", "", "2", *[""] * 7, "LBL-EX"]])
    assert d.accessories("connector", "J2") == [{"type": "Label", "qty": 2}]
    assert d.accessory_part("connector", "J2", 0) == "LBL-EX"


def test_a_rename_or_removal_of_the_owner_carries_the_records() -> None:
    d = doc()
    d.ungroup_cable("W1")  # the cable is gone, and its accessories with it
    assert "W1" not in d.cables and "W1" not in d.meta.accessories
    d.rename_connector("J1", "P1")
    assert d.accessory_part("connector", "P1", 0) == "BS-EX" and "J1" not in d.meta.accessories
    d.remove_connector("P1")
    assert "P1" not in d.meta.accessories
    d.check()


def test_a_save_drops_the_records_of_accessories_that_are_gone(tmp_path: Path) -> None:
    d = doc()
    del d.cables["W1"]["additional_components"][2:]  # an edit outside the accessories table
    d.save(tmp_path / "W001.yml")
    assert sorted(d.meta.accessories["W1"]) == ["1", "2"]
    load_harness(tmp_path / "W001.yml")  # opens again


def test_copy_and_paste_keep_the_parts_of_the_accessories() -> None:
    d = doc()
    text = copy_items(d, ["J1", "J2"])
    assert "accessories" in text
    new = paste_items(d, text)
    assert new[:2] == ["J3", "J4"]
    assert d.accessory_part("connector", "J3", 1) == "BOOT-EX"
    assert d.accessory_part("cable", new[2], 3) == "LACE-EX"
    d.check()
