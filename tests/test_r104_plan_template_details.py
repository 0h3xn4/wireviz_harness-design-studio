# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The low findings of the rebuild of two team plans (R104 TPL-23, TPL-24, TPL-26, TPL-27,
TPL-30): the CON sheet as the ICD gives it (sidecar icd_order, box_name, icd_note), the cover
title and plan line of plan.json, team notes with headings before the legend, the blocks named by
the connector names (plan.json block_names), the VERSION as typed and the cable type numbers of
parts.json plan_no. Each value is checked by the writer and by the independent check
(`hds.ods.verify53`). Every harness here is invented (EXAMPLE)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from test_ods_verify import rewrite, sub
from test_plan53 import cells_of, formula, text

from hds.adapter import HarnessView, load_harness
from hds.config import ConfigError, check_file
from hds.drc.parts import PartsImportError, import_parts
from hds.meta import Meta, MetaError
from hds.ods import TO_FILL, verify_plan, write_plan
from hds.ods.plan import plan_bytes

YML = """\
metadata:
  title: EX-SUB (EXAMPLE)
  revisions:
    v1.0.0: {date: 2026-12-01, name: EXAMPLE, changelog: first issue}
connectors:
  EX_PWR: {pins: [1, 2, 3, 4, 5], pinlabels: [+28V, RTN, SPARE, TM, SGND]}
  EX_LOAD: {pins: [1, 2, 3], pinlabels: [+28V, RTN, TM]}
cables:
  W1: {category: bundle, wirecount: 3, colors: [RD, BK, WH], gauge: 0.5 mm2, length: 1,
       length_unit: m}
connections:
  - [{EX_PWR: [1, 2, 4]}, {W1: [1, 2, 3]}, {EX_LOAD: [1, 2, 3]}]
"""
META = """\
connectors:
  EX_PWR: {mates_device: PSU (EXAMPLE), mates_connector: J1, plan_side: near,
           box_type: D-sub 9 (EXAMPLE), box_gender: female, icd_order: [4, 1, 2], length_to: rear,
           box_name: EX-DS09-F (EXAMPLE), icd_note: no connector ID in the ICD (EXAMPLE)}
  EX_LOAD: {mates_device: LOAD (EXAMPLE), mates_connector: J2, plan_side: far, length_to: rear}
wires:
  W1:
    '1': {part_id: WIRE-EX-RD}
    '2': {part_id: WIRE-EX-BK}
    '3': {part_id: WIRE-EX-WH}
"""
NOTES: list[Any] = [
    "General: every value is an EXAMPLE.",
    {"heading": "Labelling", "lines": ["Labels name open lines (EXAMPLE).", "Second line."]},
    {"heading": "Level", "lines": ["28V power (EXAMPLE)."]},
]
PLAN: dict[str, Any] = {
    "placeholder": False,
    "notes": NOTES,
    "cover_title": "PROJECT EXAMPLE",
    "cover_plan_line": "EX-100-{title}-{harness}",
}
# WIRE-EX-BK carries the hand number 5 of the team; the other two keep the order of their IDs
PARTS = {
    "placeholder": False,
    "parts": {"WIRE-EX-BK": {"description": "Wire black (EXAMPLE)", "plan_no": 1},
              "WIRE-EX-RD": {"description": "Wire red (EXAMPLE)", "plan_no": 5},
              "WIRE-EX-WH": {"description": "Wire white (EXAMPLE)"}},
}  # fmt: skip


def _project(d: Path, plan: dict[str, Any], parts: dict[str, Any] | None = PARTS) -> HarnessView:
    (d / "ex.yml").write_text(YML, encoding="utf-8")
    (d / "ex.meta.yaml").write_text(META, encoding="utf-8")
    (d / "config").mkdir(exist_ok=True)
    (d / "config" / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
    if parts is not None:
        (d / "config" / "parts.json").write_text(json.dumps(parts), encoding="utf-8")
    return load_harness(d / "ex.yml", config_dir=d / "config")


@pytest.fixture(scope="module")
def view(tmp_path_factory: pytest.TempPathFactory) -> HarnessView:
    return _project(tmp_path_factory.mktemp("tpl"), PLAN)


@pytest.fixture(scope="module")
def data(view: HarnessView) -> bytes:
    return plan_bytes(view)


def _column(c: dict[str, tuple[str, str]], col: str, first: int, last: int) -> list[str]:
    return [text(c, f"{col}{r}") for r in range(first, last + 1)]


def _row_of(c: dict[str, tuple[str, str]], col: str, value: str) -> int:
    return min(int(a[1:]) for a, (t, _f) in c.items() if a[0] == col and t == value)


# ---- TPL-23: the CON sheet as the ICD gives it --------------------------------------------------


def test_the_con_sheet_lists_the_pins_in_the_icd_order(data: bytes) -> None:
    c = cells_of(data, "CON_PSU (EXAMPLE)-J1")
    assert _column(c, "A", 19, 23) == ["4", "1", "2", "3", "5"]  # then the pins it leaves out
    assert _column(c, "B", 19, 21) == ["TM", "+28V", "RTN"]


def test_the_near_block_follows_the_icd_order(data: bytes) -> None:
    c = cells_of(data, "ex")
    head = _row_of(c, "O", "Solder / Connection")
    assert _column(c, "B", head + 1, head + 5) == ["4", "1", "2", "3", "5"]
    assert formula(c, f"B{head + 1}") == "[$'CON_PSU (EXAMPLE)-J1'.A19]"


def test_the_typed_box_name_and_the_note_stand_on_the_con_sheet(data: bytes) -> None:
    c = cells_of(data, "CON_PSU (EXAMPLE)-J1")
    assert (text(c, "B9"), formula(c, "B9")) == ("EX-DS09-F (EXAMPLE)", "")  # no formula
    assert text(c, "B11").endswith("; EX-DS09-F (EXAMPLE)")
    assert text(c, "C2") == "no connector ID in the ICD (EXAMPLE)"
    far = cells_of(data, "CON_LOAD (EXAMPLE)-J2")
    assert formula(far, "B9") == '[.B6]&" "&[.B7]&" "&[.B8]'  # without box_name: the formula
    assert text(far, "C2") == ""


def test_the_new_connector_keys_are_checked() -> None:
    m = Meta.from_dict({"connectors": {"J1": {"icd_order": [8, "9", 11]}}})
    assert m.connector("J1").icd_order == ("8", "9", "11")
    with pytest.raises(MetaError, match=r"connectors\.J1\.icd_order\[1\]: the pin 8"):
        Meta.from_dict({"connectors": {"J1": {"icd_order": [8, 8]}}})
    with pytest.raises(MetaError, match=r"connectors\.J1\.icd_order"):
        Meta.from_dict({"connectors": {"J1": {"icd_order": "8, 9"}}})
    with pytest.raises(MetaError, match=r"connectors\.J1\.box_name"):
        Meta.from_dict({"connectors": {"J1": {"box_name": ["EX"]}}})


# ---- TPL-24: the cover title and the plan line ---------------------------------------------------


def test_the_cover_takes_its_title_and_plan_line_from_plan_json(data: bytes) -> None:
    c = cells_of(data, "Cover")
    assert text(c, "A17") == "PROJECT EXAMPLE"
    assert text(c, "A19") == "EX-100-EX-SUB (EXAMPLE)-ex"
    assert text(cells_of(data, "ex"), "H6") == "EX-SUB (EXAMPLE)"  # the harness sheet keeps it


def test_a_cover_field_without_a_value_asks_for_it(tmp_path: Path) -> None:
    view = _project(tmp_path, {**PLAN, "cover_plan_line": "EX-{pn}-{harness}"})
    c = cells_of(plan_bytes(view), "Cover")
    assert text(c, "A19") == TO_FILL  # the harness has no part number
    assert verify_plan(write_plan(view, tmp_path / "ex.ods"), view) == []


def test_without_the_keys_the_cover_is_as_before(tmp_path: Path) -> None:
    view = _project(tmp_path, {"placeholder": False})
    c = cells_of(plan_bytes(view), "Cover")
    assert (text(c, "A17"), text(c, "A19")) == ("EX-SUB (EXAMPLE)", "ex Harness Plan")


# ---- TPL-26: team notes with headings before the legend -----------------------------------------


def test_the_team_notes_with_headings_come_before_the_legend(data: bytes) -> None:
    c = cells_of(data, "Notes")
    rows = sorted((int(a[1:]), t) for a, (t, _f) in c.items() if a[0] == "B")
    texts = [t for _r, t in rows]
    assert texts[1:9] == [
        "Team notes",
        "General: every value is an EXAMPLE.",
        "Labelling",
        "Labels name open lines (EXAMPLE).",
        "Second line.",
        "Level",
        "28V power (EXAMPLE).",
        "Legend of Harness Design Studio",
    ]
    assert text(c, "B5") == "Team notes"
    # an empty row before each heading but the first entry, and before the legend
    at = {t: r for r, t in rows}
    assert at["Labelling"] == at["General: every value is an EXAMPLE."] + 2
    assert at["Legend of Harness Design Studio"] == at["28V power (EXAMPLE)."] + 2


@pytest.mark.parametrize(
    "bad",
    [
        [{"heading": "Levels"}],
        [{"heading": "", "lines": ["x"]}],
        [{"heading": "Levels", "lines": []}],
        [{"heading": "Levels", "lines": ["x"], "colour": "red"}],
        [""],
    ],
)
def test_a_notes_entry_of_another_form_is_refused(bad: list[Any]) -> None:
    with pytest.raises(ConfigError, match="notes"):
        check_file("plan", {"placeholder": False, "notes": bad})


# ---- TPL-27: the block names and the VERSION as typed -------------------------------------------


def test_the_blocks_are_named_by_the_connector_names(data: bytes) -> None:
    c = cells_of(data, "ex")
    assert text(c, "H8") == "Harness EX-SUB (EXAMPLE)-ex: EX_PWR <–> EX_LOAD"
    assert formula(c, "H8") == ""  # a text in the heading rows (VIS4-02)
    head = _row_of(c, "O", "Solder / Connection")
    assert text(c, f"B{head - 5}") == "EX_PWR"  # the title of the near block
    far_titles = {t for a, (t, _f) in c.items() if t in ("EX_LOAD", "LOAD (EXAMPLE)-J2")}
    assert far_titles == {"EX_LOAD"}  # the far device side and its reference pinout


def test_block_names_device_names_the_devices(tmp_path: Path) -> None:
    view = _project(tmp_path, {**PLAN, "block_names": "device"})
    data = plan_bytes(view)
    c = cells_of(data, "ex")
    assert text(c, "H8") == "Harness EX-SUB (EXAMPLE)-ex: PSU (EXAMPLE) <–> LOAD (EXAMPLE)"
    assert formula(c, "H8") == ""  # a text in the heading rows (VIS4-02)
    head = _row_of(c, "O", "Solder / Connection")
    assert text(c, f"B{head - 5}") == "PSU (EXAMPLE)-J1"
    assert verify_plan(write_plan(view, tmp_path / "ex.ods"), view) == []


def test_the_version_is_written_as_typed(data: bytes) -> None:
    assert text(cells_of(data, "ex"), "V6") == "VERSION: v1.0.0"
    assert text(cells_of(data, "Cover"), "F3") == "v1.0.0"


# ---- TPL-30: the cable type numbers of parts.json plan_no ---------------------------------------


def test_the_cable_types_carry_the_plan_no_of_their_part(data: bytes) -> None:
    c = cells_of(data, "ex")
    top = _row_of(c, "H", "used Cable Types") + 2
    assert [(text(c, f"H{r}"), text(c, f"I{r}")) for r in range(top, top + 3)] == [
        ("1", "WIRE-EX-BK"),
        ("2", "WIRE-EX-WH"),  # no plan_no: the first number that no part takes
        ("5", "WIRE-EX-RD"),
    ]
    head = _row_of(c, "O", "Solder / Connection")
    red = head + 2  # pin 1 (+28V) is the second row in the ICD order
    assert (text(c, f"H{red}"), text(c, f"L{red}")) == ("1", "5")
    sums = _row_of(c, "H", "Total length of each cable type") + 2
    assert [text(c, f"H{r}") for r in range(sums, sums + 3)] == ["1", "2", "5"]
    assert text(c, f"N{sums + 2}") == "1000"  # the red wire, 1 m, by its number 5


def test_without_plan_no_the_numbers_follow_the_part_ids(tmp_path: Path) -> None:
    view = _project(tmp_path, PLAN, parts=None)
    c = cells_of(plan_bytes(view), "ex")
    top = _row_of(c, "H", "used Cable Types") + 2
    assert [text(c, f"I{r}") for r in range(top, top + 3)] == [
        "WIRE-EX-BK",
        "WIRE-EX-RD",
        "WIRE-EX-WH",
    ]
    assert [text(c, f"H{r}") for r in range(top, top + 3)] == ["1", "2", "3"]


def test_a_plan_no_is_a_whole_number_and_each_once() -> None:
    with pytest.raises(ConfigError, match=r"parts\.A\.plan_no: give a whole number"):
        check_file("parts", {"parts": {"A": {"plan_no": 0}}})
    with pytest.raises(ConfigError, match=r"parts\.B\.plan_no: 3 is the plan_no of A"):
        check_file("parts", {"parts": {"A": {"plan_no": 3}, "B": {"plan_no": 3}}})


def test_the_import_reads_the_column_plan_no(tmp_path: Path) -> None:
    src = tmp_path / "parts.csv"
    src.write_text("Part,Description,Plan No.\nWIRE-EX-A,Wire (EXAMPLE),4\n", encoding="utf-8")
    result = import_parts(src, tmp_path / "config")
    assert result.ok and ("Plan No.", "plan_no") in result.columns
    parts = json.loads((tmp_path / "config" / "parts.json").read_text(encoding="utf-8"))
    assert parts["parts"]["WIRE-EX-A"]["plan_no"] == 4
    twice = tmp_path / "twice.csv"
    twice.write_text("Part,Plan No.\nWIRE-EX-B,4\n", encoding="utf-8")
    with pytest.raises(PartsImportError, match="plan_no"):
        import_parts(twice, tmp_path / "config")


# ---- the independent check ----------------------------------------------------------------------


def test_the_check_passes_the_plan(view: HarnessView, tmp_path: Path) -> None:
    assert verify_plan(write_plan(view, tmp_path / "ex.ods"), view) == []


@pytest.mark.parametrize(
    ("change", "found"),
    [
        (sub(r">EX-DS09-F \(EXAMPLE\)<", ">EX-DS09-M (EXAMPLE)<"), "CON_PSU (EXAMPLE)-J1 B9"),
        (sub(r">PROJECT EXAMPLE<", ">PROJECT OTHER<"), "Cover A17"),
        (sub(r">Labelling<", ">Labels<"), "Notes B"),
    ],
    ids=["box-name", "cover-title", "notes-heading"],
)
def test_the_check_finds_a_wrong_cell(
    view: HarnessView, tmp_path: Path, change: object, found: str
) -> None:
    path = write_plan(view, tmp_path / "ex.ods")
    rewrite(path, "content.xml", change)  # type: ignore[arg-type]
    problems = verify_plan(path, view)
    assert any(p.startswith(found) for p in problems), problems
