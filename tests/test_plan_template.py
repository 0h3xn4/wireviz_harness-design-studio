# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The 5.3 sheets of the harness plan closer to the team template (roadmap R103, R-TPL-01 to
R-TPL-12): the Solder / Connection column and the segment after a joint, the used Cable Types,
the header of the CON sheets, the team notes on Notes and the not-connected marks in the head of
the harness sheet. Every harness here is invented (EXAMPLE)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from test_ods_verify import rewrite, sub
from test_plan53 import cells_of, formula, text

from hds.adapter import HarnessView, load_harness
from hds.meta import Meta, MetaError
from hds.ods import TO_FILL, verify_plan, write_plan
from hds.ods.plan import plan_bytes

# A near box with 3 pins that meet at a solder joint, and 2 wires from the joint to a far box.
JOINT_YML = """\
connectors:
  A1: {pins: [1, 2, 3, 4], pinlabels: [+28V_A, +28V_B, +28V_C, SPARE]}
  SJ1: {type: Solder joint, pins: [IN1, IN2, IN3, OUT1, OUT2]}
  B1: {pins: [1, 2, 3], pinlabels: [+28V, +28V, RTN]}
cables:
  W1: {category: bundle, wirecount: 3, colors: [RD, RD, RD], gauge: 0.5 mm2, length: 1,
       length_unit: m}
  W2: {category: bundle, wirecount: 2, colors: [OG, OG], gauge: 0.25 mm2, length: 0.2,
       length_unit: m}
connections:
  - [{A1: [1, 2, 3]}, {W1: [1, 2, 3]}, {SJ1: [IN1, IN2, IN3]}]
  - [{SJ1: [OUT1, OUT2]}, {W2: [1, 2]}, {B1: [1, 2]}]
"""
JOINT_META = """\
connectors:
  A1: {mates_device: PSU (EXAMPLE), mates_connector: J1, interface: Power out (EXAMPLE),
       box_type: D-sub 9 (EXAMPLE), box_gender: female, length_to: rear,
       icd_doc: ICD-EX-0100, icd_version: "2", icd_copied_from: PLAN-EX-0007 (EXAMPLE),
       icd_updated: 2026-12-01}
  SJ1: {joint: true, length_to: rear}
  B1: {mates_device: LOAD (EXAMPLE), mates_connector: J2, length_to: rear}
pins:
  A1:
    '1': {role: power, level: 28V}
    '2': {role: power, level: 28V}
    '3': {role: power, level: 28V}
  B1:
    '1': {role: power, level: 28V}
    '2': {role: power, level: 28V}
wires:
  W1:
    '1': {part_id: WIRE-EX-05}
    '2': {part_id: WIRE-EX-05}
    '3': {part_id: WIRE-EX-05}
  W2:
    '1': {part_id: WIRE-EX-03, twisted_group: TP1}
    '2': {part_id: WIRE-EX-03, twisted_group: TP1}
"""
NOTES = [
    "Labelling: a label says when a line is left open on purpose, for example no SPARE (EXAMPLE).",
    "Levels: 28V power, RS422 data (EXAMPLE).",
]


@pytest.fixture(scope="module")
def joint_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    d = tmp_path_factory.mktemp("joint")
    (d / "jt.yml").write_text(JOINT_YML, encoding="utf-8")
    (d / "jt.meta.yaml").write_text(JOINT_META, encoding="utf-8")
    (d / "config").mkdir()
    plan = {"placeholder": False, "notes": NOTES, "label_not_connected": ["SPARE"]}
    (d / "config" / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
    return d


@pytest.fixture(scope="module")
def joint(joint_dir: Path) -> HarnessView:
    return load_harness(joint_dir / "jt.yml", config_dir=joint_dir / "config")


@pytest.fixture(scope="module")
def joint_plan(joint: HarnessView) -> bytes:
    return plan_bytes(joint)


def _head_row(c: dict[str, tuple[str, str]]) -> int:
    """The 1-based row of the column heads of the first near block."""
    return min(int(a[1:]) for a, (t, _f) in c.items() if a[0] == "O" and t == "Solder / Connection")


# ---- the joint column and the segment after the joint (R-TPL-01 to R-TPL-04) -----------------


def test_the_harness_side_has_the_columns_of_the_team_template(joint_plan: bytes) -> None:
    c = cells_of(joint_plan, "jt")
    h = _head_row(c)
    heads = [text(c, f"{col}{h}") for col in "HIJKLMNOPQRSTUVWX"]
    assert heads == [
        "Pinout", "Function", "Direction (device view)", "Color", "Cable / Type",
        "Shielding / (Grouping)", "Length [mm] rear to rear", "Solder / Connection", "Color",
        "Cable / Type", "Length [mm] rear to rear", "Shielding / (Grouping)", "Level",
        "Cable / Type", "Color", "Direction (device view)", "Function",
    ]  # fmt: skip
    assert text(c, f"Y{h}") == "Pinout (of LOAD (EXAMPLE))"  # the far pins follow


def test_a_joint_is_named_and_each_wire_after_it_has_its_own_row(joint_plan: bytes) -> None:
    c = cells_of(joint_plan, "jt")
    r1, r2, r3, r4 = (_head_row(c) + n for n in (1, 2, 3, 4))
    # pin 1: the segment to the joint, the joint, the segment after it, the far pin
    assert [text(c, f"{col}{r1}") for col in "HKLN"] == ["1", "Red (RD)", "2", "1000"]
    assert text(c, f"O{r1}") == "SJ1"
    assert [text(c, f"{col}{r1}") for col in "PQRS"] == ["Orange (OG)", "1", "200", "twisted TP1"]
    assert text(c, f"T{r1}") == "28V"
    assert (text(c, f"U{r1}"), formula(c, f"U{r1}")) == ("1", f"[.Q{r1}]")
    assert (text(c, f"V{r1}"), text(c, f"Y{r1}")) == ("Orange (OG)", "1")
    # pin 2: the same joint, named on the first row of the run only
    assert text(c, f"O{r2}") == ""
    assert [text(c, f"{col}{r2}") for col in "NPQRY"] == ["1000", "Orange (OG)", "1", "200", "2"]
    # pin 3: no wire after the joint is left: the row names the joint, with no far end
    assert text(c, f"O{r3}") == "SJ1"
    assert [text(c, f"{col}{r3}") for col in "PQRUVY"] == [""] * 6
    assert text(c, f"N{r3}") == "1000"
    # pin 4 has no wire: a yellow row
    assert text(c, f"H{r4}") == ""


def test_the_wires_after_a_joint_are_no_further_wires_and_count_in_the_sums(
    joint_plan: bytes,
) -> None:
    c = cells_of(joint_plan, "jt")
    assert "Further wires" not in {t for t, _f in c.values()}
    h = _head_row(c)
    first, last = h + 1, h + 4
    row = next(int(a[1:]) for a, (t, _f) in c.items() if t == "Total length of each cable type")
    type_row = min(int(a[1:]) for a, (t, _f) in c.items() if a[0] == "I" and t == "WIRE-EX-03")
    # type 1 (WIRE-EX-03): the two wires after the joint, 200 mm each
    assert (text(c, f"I{row + 2}"), text(c, f"N{row + 2}")) == ("WIRE-EX-03", "400")
    assert formula(c, f"N{row + 2}") == (
        f"(SUMIF([.L{first}:.L{last}];[.H{row + 2}];[.N{first}:.N{last}])"
        f"+SUMIF([.Q{first}:.Q{last}];[.H{row + 2}];[.R{first}:.R{last}]))/[.R{type_row}]"
    )
    assert (text(c, f"I{row + 3}"), text(c, f"N{row + 3}")) == ("WIRE-EX-05", "3000")


def test_a_wire_after_the_joint_that_no_row_takes_stays_a_further_wire(tmp_path: Path) -> None:
    yml = tmp_path / "fan.yml"
    yml.write_text(
        "connectors:\n"
        "  A1: {pins: [1]}\n"
        "  SJ1: {pins: [IN1, OUT1, OUT2]}\n"
        "  B1: {pins: [1, 2]}\n"
        "cables:\n"
        "  W1: {wirecount: 1, colors: [RD], length: 0.5, length_unit: m}\n"
        "  W2: {wirecount: 2, colors: [RD, OG], length: 0.1, length_unit: m}\n"
        "connections:\n"
        "  - [{A1: [1]}, {W1: [1]}, {SJ1: [IN1]}]\n"
        "  - [{SJ1: [OUT1, OUT2]}, {W2: [1, 2]}, {B1: [1, 2]}]\n",
        encoding="utf-8",
    )
    (tmp_path / "fan.meta.yaml").write_text("connectors:\n  SJ1: {joint: true}\n", encoding="utf-8")
    view = load_harness(yml)
    c = cells_of(plan_bytes(view), "fan")
    h = _head_row(c)
    assert [text(c, f"{col}{h + 1}") for col in "HOPY"] == ["1", "SJ1", "Red (RD)", "1"]
    further = [a for a, (t, _f) in c.items() if t == "W2:2"]
    assert len(further) == 1 and further[0].startswith("H")
    assert verify_plan(write_plan(view, tmp_path / "fan.ods"), view) == []


# ---- used Cable Types (R-TPL-05) --------------------------------------------------------------


def test_used_cable_types_give_gauge_conductors_colours_wires_and_total(joint_plan: bytes) -> None:
    c = cells_of(joint_plan, "jt")
    row = next(int(a[1:]) for a, (t, _f) in c.items() if t == "used Cable Types")
    heads = {col: text(c, f"{col}{row + 1}") for col in "HIMNOPQRT"}
    assert heads == {
        "H": "No.", "I": "Part No.", "M": "Gauge", "N": "Remark", "O": "Conductors per cable",
        "P": "Colours", "Q": "Wires of the type in this harness",
        "R": "Wires of the type per cable (1 in a bundle)", "T": "Total length [mm] rear to rear",
    }  # fmt: skip
    one, two = row + 2, row + 3
    assert [text(c, f"{col}{one}") for col in "IMOPQRT"] == [
        "WIRE-EX-03", "0.25 mm²", "1", "Orange (OG)", "2", "1", "400",
    ]  # fmt: skip
    assert [text(c, f"{col}{two}") for col in "IMOPQRT"] == [
        "WIRE-EX-05", "0.5 mm²", "1", "Red (RD)", "3", "1", "3000",
    ]  # fmt: skip
    # used Connectors: Quantity and Remark in the columns of the template
    top = next(int(a[1:]) for a, (t, _f) in c.items() if t == "used Connectors")
    assert (text(c, f"O{top + 1}"), text(c, f"P{top + 1}")) == ("Quantity", "Remark")


# ---- the CON sheet header (R-TPL-06, R-TPL-07) -------------------------------------------------


def test_the_con_sheet_has_the_header_fields_of_the_template(joint_plan: bytes) -> None:
    c = cells_of(joint_plan, "CON_PSU (EXAMPLE)-J1")
    assert [text(c, f"A{r}") for r in (13, 14, 15, 16)] == [
        "Link to ICD",
        "ICD version",
        "CON sheet copied from",
        "This subsheet entry's last update",
    ]
    assert [text(c, f"B{r}") for r in (13, 14, 15, 16)] == [
        "ICD-EX-0100",
        "2",
        "PLAN-EX-0007 (EXAMPLE)",
        "2026-12-01",
    ]
    assert text(c, "B11") == ("PSU (EXAMPLE) [J1]: Power out (EXAMPLE); D-sub 9 (EXAMPLE) 4 female")
    far = cells_of(joint_plan, "CON_LOAD (EXAMPLE)-J2")
    assert (text(far, "B15"), text(far, "B16")) == (TO_FILL, TO_FILL)


@pytest.mark.parametrize("key", ["icd_copied_from", "icd_updated"])
def test_the_new_connector_keys_are_checked(key: str) -> None:
    good = {"icd_copied_from": "PLAN-EX-1 (EXAMPLE)", "icd_updated": "2026-12-31"}[key]
    m = Meta.from_dict({"connectors": {"J1": {key: good}}})
    assert getattr(m.connector("J1"), key) == good
    bad = {"icd_copied_from": ["PLAN-EX-1"], "icd_updated": "31.12.2026"}[key]
    with pytest.raises(MetaError, match=rf"connectors\.J1\.{key}"):
        Meta.from_dict({"connectors": {"J1": {key: bad}}})


# ---- Notes and the head of the harness sheet (R-TPL-08, R-TPL-09) -----------------------------


def test_the_team_notes_come_before_the_legend(joint_plan: bytes) -> None:
    c = cells_of(joint_plan, "Notes")
    lines = sorted(((int(a[1:]), t) for a, (t, _f) in c.items() if a[0] == "B"), key=lambda x: x[0])
    texts = [t for _r, t in lines]
    at = texts.index(NOTES[0])
    assert texts[at - 1] == "Team notes"
    assert texts[at + 1] == NOTES[1]
    legend_start = texts.index("Legend of Harness Design Studio")
    assert at < legend_start  # the team's own notes first (R104 TPL-26)


def test_the_head_marks_the_signals_left_open_on_purpose(joint_plan: bytes) -> None:
    c = cells_of(joint_plan, "jt")
    assert text(c, "V6").startswith("VERSION: ")
    assert text(c, "Y6") == "[no SPARE]"  # A1 pin 4 carries SPARE and has no wire


# ---- the independent check (R-TPL-10) ---------------------------------------------------------


def test_the_check_passes_the_plan_with_a_joint(joint: HarnessView, tmp_path: Path) -> None:
    assert verify_plan(write_plan(joint, tmp_path / "jt.ods"), joint) == []


@pytest.mark.parametrize(
    ("change", "found"),
    [
        (sub(r">SJ1<", ">SJ9<"), "jt O"),
        (sub(r'office:value="200"', 'office:value="250"'), "jt R"),
        (
            sub(r">PLAN-EX-0007 \(EXAMPLE\)<", ">PLAN-EX-0008 (EXAMPLE)<"),
            "CON_PSU (EXAMPLE)-J1 B15",
        ),
        (sub(r">Levels: 28V power", ">Levels: 24V power"), "Notes B"),
    ],
    ids=["joint", "second-length", "copied-from", "notes"],
)
def test_the_check_finds_a_wrong_cell(
    joint: HarnessView, tmp_path: Path, change: object, found: str
) -> None:
    path = write_plan(joint, tmp_path / "jt.ods")
    rewrite(path, "content.xml", change)  # type: ignore[arg-type]
    problems = verify_plan(path, joint)
    assert any(p.startswith(found) for p in problems), problems
