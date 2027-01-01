# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The mass and length budget (roadmap R21): the length per gauge and per cable, a mass line per
connector, contact part, cable part and shield from the `mass_g` and `mass_g_per_m` of
`config/parts.json`, and the total, per harness (sheet *Budget* of the plan) and per project
(`drc --project`). No mass is invented: a line without one reads `to fill in`, says why, and
makes the total incomplete. All parts and values are EXAMPLE data, not real masses."""

from __future__ import annotations

import io
import json
import re
import zipfile
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
import yaml
from test_ods_plan import sheets_of
from test_ods_verify import rewrite

from hds.adapter import load_harness
from hds.budget import harness_budget, mass_text, number_text
from hds.cli import main
from hds.config import ConfigError, check_file
from hds.drc.parts import import_parts
from hds.ods import TO_FILL, verify_plan, write_plan
from hds.project_status import COLUMNS, read_status, status_ods
from hds.schema import config_schema

YML = """\
connectors:
  J1: {type: D-Sub, subtype: female, pins: [1, 2, 3]}
  J2: {type: D-Sub, subtype: female, pins: [1, 2, 3]}
cables:
  W1: {wirecount: 3, gauge: 0.5 mm2, length: 1.5, shield: true, colors: [RD, BK, WH]}
  W2: {wirecount: 1, gauge: 0.25 mm2, length: 200, length_unit: mm, colors: [BU]}
connections:
  - - J1: [1, 2]
    - W1: [1, 2]
    - J2: [1, 2]
  - - J1: [3]
    - W2: [1]
    - J2: [3]
"""
# W1:3 is in the cable but no connection uses it: it still weighs.
META: dict[str, Any] = {
    "connectors": {"J1": {"part_id": "CONN-EX"}, "J2": {"part_id": "CONN-EX"}},
    "pins": {
        "J1": {str(p): {"contact_part": "C-EX"} for p in (1, 2, 3)},
        "J2": {"1": {"contact_part": "C-EX"}},
    },
    "wires": {
        "W1": {"1": {"part_id": "WIRE-EX-05"}, "2": {"part_id": "WIRE-EX-05"},
               "3": {"part_id": "WIRE-EX-05"}, "s": {"part_id": "SHIELD-EX"}},
        "W2": {"1": {"part_id": "WIRE-EX-025"}},
    },
}  # fmt: skip
PARTS: dict[str, Any] = {
    "placeholder": False,
    "parts": {
        "CONN-EX": {"mass_g": 12.5},
        "C-EX": {"mass_g": 0.1},
        "WIRE-EX-05": {"mass_g_per_m": 6.2},
        "SHIELD-EX": {"mass_g_per_m": 3},
        "WIRE-EX-025": {"mass_g_per_m": 2.1},
    },
}
# 2 x 12.5 + 4 x 0.1 + 3 x 1.5 m x 6.2 + 1.5 m x 3 + 0.2 m x 2.1, exactly
TOTAL = Decimal("58.22")


def harness(
    folder: Path,
    parts: dict[str, Any] | None = PARTS,
    yml: str = YML,
    meta: dict[str, Any] = META,
    name: str = "W001",
) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{name}.yml"
    path.write_text(yml, encoding="utf-8")
    (folder / f"{name}.meta.yaml").write_text(yaml.safe_dump(meta), encoding="utf-8")
    if parts is not None:
        (folder / "config").mkdir(exist_ok=True)
        (folder / "config" / "parts.json").write_text(json.dumps(parts), encoding="utf-8")
    return path


def budget_of(path: Path) -> Any:
    config = path.parent / "config"
    return harness_budget(load_harness(path, None, config if config.is_dir() else None))


def lines(budget: Any) -> list[tuple[str, str, str | None, int, str | None]]:
    return [
        (m.kind, m.item, m.part, m.count, None if m.mass_g is None else number_text(m.mass_g))
        for m in budget.masses
    ]


# ---- the budget of a harness --------------------------------------------------------------------


def test_the_mass_of_every_part_adds_up_exactly(tmp_path: Path) -> None:
    b = budget_of(harness(tmp_path))
    assert lines(b) == [
        ("connector", "J1", "CONN-EX", 1, "12.5"),
        ("connector", "J2", "CONN-EX", 1, "12.5"),
        ("contact", "J1, J2", "C-EX", 4, "0.4"),
        ("wire", "W1", "WIRE-EX-05", 3, "27.9"),  # 3 wires x 1500 mm, also the unused W1:3
        ("shield", "W1:s", "SHIELD-EX", 1, "4.5"),
        ("wire", "W2", "WIRE-EX-025", 1, "0.42"),
    ]
    assert b.total_g == TOTAL and b.missing == 0 and b.complete
    assert mass_text(b.total_g, b.missing) == "58.22"


def test_the_length_per_gauge_and_per_cable(tmp_path: Path) -> None:
    b = budget_of(harness(tmp_path))
    gauges = [(g.name, g.wires, g.wires_mm) for g in b.gauges]
    assert [n for n, _, _ in gauges][0].startswith("0.25")  # by number: 0.25 before 0.5
    assert [(w, mm) for _, w, mm in gauges] == [(1, Decimal(200)), (3, Decimal(4500))]
    assert [(c.name, c.wires, c.cable_mm) for c in b.cables] == [
        ("W1", 3, Decimal(1500)),
        ("W2", 1, Decimal(200)),
    ]


@pytest.mark.parametrize(
    ("change", "item", "why"),
    [
        (lambda p, m: p["parts"]["WIRE-EX-05"].pop("mass_g_per_m"), "W1",
         "config/parts.json gives no mass_g_per_m for WIRE-EX-05"),
        (lambda p, m: p["parts"].pop("C-EX"), "J1, J2", "C-EX is not in config/parts.json"),
        (lambda p, m: m["connectors"]["J2"].pop("part_id"), "J2",
         "no part_id of the connector in the sidecar"),
        (lambda p, m: m["wires"]["W1"].pop("s"), "W1:s",
         "no part_id of the shield in the sidecar"),
    ],
)  # fmt: skip
def test_a_missing_mass_is_never_invented(tmp_path: Path, change: Any, item: str, why: str) -> None:
    parts, meta = json.loads(json.dumps(PARTS)), json.loads(json.dumps(META))
    change(parts, meta)
    b = budget_of(harness(tmp_path, parts, meta=meta))
    gone = [m for m in b.masses if m.mass_g is None]
    assert [(m.item, m.note) for m in gone] == [(item, why)]
    assert b.missing == 1 and not b.complete and b.total_g < TOTAL
    assert mass_text(b.total_g, 1).startswith("at least ")
    assert mass_text(b.total_g, 1).endswith(" (1 line without a mass)")


def test_without_reviewed_parts_no_line_has_a_mass(tmp_path: Path) -> None:
    b = budget_of(harness(tmp_path, {**PARTS, "placeholder": True}))
    assert b.missing == 6 and b.total_g == 0
    assert {m.note for m in b.masses} == {
        "config/parts.json is a placeholder (not reviewed by a person yet)"
    }
    assert mass_text(b.total_g, b.missing) == "to fill in (6 lines without a mass)"
    b = budget_of(harness(tmp_path / "none", None))
    assert {m.note for m in b.masses} == {"config/parts.json does not exist"}


def test_a_length_that_is_not_in_mm_is_not_added(tmp_path: Path) -> None:
    yml = YML.replace("length: 200, length_unit: mm", "length: 2, length_unit: yd")
    b = budget_of(harness(tmp_path, yml=yml))
    w2 = next(m for m in b.masses if m.item == "W2")
    assert w2.mass_g is None
    assert w2.note == "the length unit of W2 (yd) is not mm, cm, m, km, in or ft"  # VAL1-11
    assert [(g.wires_mm, g.missing) for g in b.gauges] == [(None, 1), (Decimal(4500), 0)]
    yml = YML.replace("length: 200, length_unit: mm, ", "")
    w2 = next(m for m in budget_of(harness(tmp_path / "b", yml=yml)).masses if m.item == "W2")
    assert w2.note == "the cable W2 has no length"


def test_a_solder_joint_is_no_part(tmp_path: Path) -> None:
    yml = YML.replace(
        "  J2: {type: D-Sub, subtype: female, pins: [1, 2, 3]}\n",
        "  J2: {type: D-Sub, subtype: female, pins: [1, 2, 3]}\n"
        "  S1: {type: Solder joint, pins: [IN1, OUT]}\n",
    )
    meta = json.loads(json.dumps(META))
    meta["connectors"]["S1"] = {"joint": True}
    b = budget_of(harness(tmp_path, yml=yml, meta=meta))
    assert "S1" not in [m.item for m in b.masses] and b.complete


# ---- the plan -----------------------------------------------------------------------------------


def budget_rows(path: Path, tmp: Path) -> tuple[Path, list[list[Any]]]:
    view = load_harness(path, None, path.parent / "config")
    out = write_plan(view, tmp / "W001_plan.ods")
    assert verify_plan(out, view) == []
    return out, sheets_of(out.read_bytes())["Budget"]


def test_the_plan_has_the_budget_sheet(tmp_path: Path) -> None:
    _, rows = budget_rows(harness(tmp_path / "h"), tmp_path)
    assert rows[3] == [
        "Line", "Item", "Part", "Count", "Length [mm]", "Mass per piece [g]",
        "Mass per metre [g/m]", "Mass [g]", "Note",
    ]  # fmt: skip
    data = [r for r in rows[4:] if len(r) > 1]
    assert [r[:2] for r in data if r[0] == "cable"] == [["cable", "W1"], ["cable", "W2"]]
    assert ["connector", "J1", "CONN-EX", 1.0, "", 12.5, "", 12.5] in data
    assert ["wire", "W1", "WIRE-EX-05", 3.0, 4500.0, "", 6.2, 27.9] in data
    assert data[-1] == ["total", "", "", "", "", "", "", 58.22, "complete"]


def test_an_incomplete_total_says_how_many_lines_lack_a_mass(tmp_path: Path) -> None:
    parts = json.loads(json.dumps(PARTS))
    del parts["parts"]["CONN-EX"]["mass_g"]
    _, rows = budget_rows(harness(tmp_path / "h", parts), tmp_path)
    j1 = next(r for r in rows if r[:2] == ["connector", "J1"])
    assert j1[5] == TO_FILL and j1[7] == TO_FILL
    assert j1[8] == "config/parts.json gives no mass_g for CONN-EX"
    assert rows[-1][-2:] == [33.22, "incomplete: 2 lines without a mass"]
    start = sheets_of((tmp_path / "W001_plan.ods").read_bytes())["Start here"]
    other = next(r for r in start if r and r[0] == "Other values to fill in")
    assert "Budget 4" in str(other[2])  # 2 x (mass per piece, mass)


def test_the_check_of_the_plan_finds_a_changed_mass(tmp_path: Path) -> None:
    path = harness(tmp_path / "h")
    out, _ = budget_rows(path, tmp_path)
    with zipfile.ZipFile(out) as z:
        assert 'office:value="58.22"' in z.read("content.xml").decode()
    rewrite(out, "content.xml", lambda t: re.sub(r"58\.22", "58.2", t))
    problems = verify_plan(out, load_harness(path, None, path.parent / "config"))
    assert any("Budget" in p for p in problems)


# ---- parts.json ---------------------------------------------------------------------------------


@pytest.mark.parametrize("bad", [-1, True, "12 g", float("inf")])
def test_a_mass_is_a_number_of_0_or_more(bad: object) -> None:
    with pytest.raises(ConfigError, match=r"parts\.P1\.mass_g: give a number of 0 or more"):
        check_file("parts", {"placeholder": False, "parts": {"P1": {"mass_g": bad}}})
    check_file("parts", {"placeholder": False, "parts": {"P1": {"mass_g": 0, "mass_g_per_m": 1.5}}})
    record = config_schema("parts")["properties"]["parts"]["additionalProperties"]
    assert set(record["properties"]) >= {"mass_g", "mass_g_per_m"}


def test_import_parts_reads_a_mass_only_with_its_unit(tmp_path: Path) -> None:
    src = tmp_path / "parts.csv"
    src.write_text(
        "Part ID,Mass [g],Weight [g/m],Mass\nCONN-EX,12.5,,7\nWIRE-EX,,6.2,7\n", encoding="utf-8"
    )
    result = import_parts(src, tmp_path / "config")
    assert result.ok
    parts = json.loads((tmp_path / "config" / "parts.json").read_text(encoding="utf-8"))["parts"]
    assert parts == {"CONN-EX": {"mass_g": 12.5}, "WIRE-EX": {"mass_g_per_m": 6.2}}
    src.write_text("Part ID,mass_g\nCONN-EX,12 g\n", encoding="utf-8")
    assert import_parts(src, tmp_path / "config").problems == [
        "row 2: mass_g '12 g' is not a plain number"
    ]


# ---- drc --project ------------------------------------------------------------------------------


def project(tmp_path: Path) -> Path:
    folder = tmp_path / "project"
    harness(folder)
    meta = json.loads(json.dumps(META))
    del meta["wires"]["W1"]["s"]
    harness(folder, meta=meta, name="W002")
    return folder


def test_the_project_status_has_the_mass_of_each_harness_and_the_total(tmp_path: Path) -> None:
    status = read_status(project(tmp_path))
    cells = {r.file: dict(zip(COLUMNS, r.cells(), strict=True)) for r in status.rows}
    assert cells["W001.yml"]["Mass [g]"] == "58.22"
    assert cells["W002.yml"]["Mass [g]"] == "at least 53.72 (1 line without a mass)"
    assert status.mass() == (Decimal("111.94"), 1, 0)
    assert status.summary().endswith("Mass: at least 111.94 g, incomplete (1 line without a mass).")
    doc = status.to_dict()
    assert doc["mass"] == {
        "mass_g": "111.94", "complete": False, "lines_without_mass": 1, "harnesses_not_counted": 0,
    }  # fmt: skip
    assert doc["harnesses"][0]["mass"] == {"mass_g": "58.22", "complete": True,
                                           "lines_without_mass": 0}  # fmt: skip
    with zipfile.ZipFile(io.BytesIO(status_ods(status))) as z:
        assert b"at least 53.72" in z.read("content.xml")


def test_a_harness_that_cannot_be_read_makes_the_project_mass_incomplete(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = tmp_path / "project"
    harness(folder)
    (folder / "W009.yml").write_text("connectors: [", encoding="utf-8")
    assert main(["drc", "--project", str(folder)]) == 1
    out = capsys.readouterr().out
    assert "Mass [g]" in out and "58.22" in out
    assert "Mass: at least 58.22 g, incomplete (1 harness not counted)." in out
    folder2 = tmp_path / "complete"
    harness(folder2)
    assert main(["drc", "--project", str(folder2)]) in (0, 1)
    assert "Mass: 58.22 g." in capsys.readouterr().out
