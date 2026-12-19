# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The harness plan after the December 2026 audit (fix batch B5): the cable summary of the 5.3
layout, parts without a wire, cables without a length, the Test sheet per net, the direction as
the device sees it, one length unit (mm) with the unit in every length heading, fewer
`to fill in` items, one word for a pin without a wire, and a verifier that reads the shown text
of a number cell. Each test failed before its fix."""

from __future__ import annotations

import re
from pathlib import Path

from test_ods_plan import sheets_of
from test_ods_verify import rewrite, sub

from hds.adapter import load_harness
from hds.ods import verify_plan, write_plan
from hds.ods.verify.checking import _check

ROOT = Path(__file__).resolve().parents[1]
BENCH = ROOT / "tests" / "fixtures" / "bench.yml"


# ---- AUD-85: the verifier reads the shown text of a number cell ----------------------------------


def test_a_changed_shown_text_of_a_number_is_found(tmp_path: Path) -> None:
    view = load_harness(BENCH)
    plan = write_plan(view, tmp_path / "bench.ods")
    rewrite(
        plan,
        "content.xml",
        sub(
            r'(office:value-type="float" office:value="(\d+)"><text:p>)\2<',
            r"\g<1>\g<2>X<",
            count=0,
        ),
    )
    problems = _check(plan, view)  # all of them, not the first 50
    for sheet in ("bench ", "Start here ", "Production ", "Test "):  # 5.3 layout and work sheets
        assert any(p.startswith(sheet) and "shows" in p and "X'" in p for p in problems), sheet


def _write(tmp_path: Path, name: str, yml: str, meta: str = "") -> Path:
    path = tmp_path / f"{name}.yml"
    path.write_text(yml, encoding="utf-8")
    if meta:
        (tmp_path / f"{name}.meta.yaml").write_text(meta, encoding="utf-8")
    return path


Sheets = dict[str, list[list[str | float]]]


def _plan(tmp_path: Path, name: str, yml: str, meta: str = "") -> Sheets:
    """The sheets of the plan of a harness written to `tmp_path`; the plan passes the check."""
    view = load_harness(_write(tmp_path, name, yml, meta))
    plan = write_plan(view, tmp_path / f"{name}.ods")
    assert verify_plan(plan, view) == []
    return sheets_of(plan.read_bytes())


# ---- AUD-81: the plan takes the Pin matrix helpers from hds.pin_matrix ---------------------------


def test_the_plan_uses_the_pin_matrix_helpers() -> None:
    from hds import pin_matrix
    from hds.ods.plan import base, part_sheets

    assert base.colour_name is pin_matrix.colour_name
    assert part_sheets.matrix_blocks is pin_matrix.blocks


# ---- AUD-54: one word for a pin without a wire ---------------------------------------------------

UNWIRED = """\
connectors:
  J1: {pins: [1, 2, 3, 4], pinlabels: [A, B, C]}
  J2: {pins: [1, 2]}
cables:
  W1: {wirecount: 2, length: 1, length_unit: m}
connections:
  - - J1: [1, 2]
    - W1: [1, 2]
    - J2: [1, 2]
"""


def test_a_pin_without_a_wire_reads_not_connected_on_every_sheet(tmp_path: Path) -> None:
    sheets = _plan(tmp_path, "unwired", UNWIRED)
    words = {
        str(v)
        for name in ("Production", "Pinout", "Pin matrix")
        for row in sheets[name]
        for v in row
    }
    assert "not connected" in words
    assert not words & {"(spare)", "(no wire)"}
    production = sheets["Production"]
    assert ["3", "C", "not connected"] in production  # a pin with a signal and no wire
    assert ["4", "", "not connected"] in production  # a spare pin


# ---- AUD-11 and AUD-18: parts without a wire, cables without a length ----------------------------

DECLARED = """\
connectors:
  J1: {pins: [1, 2], type: D-sub}
  J2: {pins: [1, 2], type: D-sub}
  J3: {pins: [1, 2, 3], type: Micro-D, pinlabels: [CAN_H, CAN_L, GND]}
  T: {pins: [1, 2], type: Test}
cables:
  W1: {wirecount: 2, length: 1, length_unit: m}
  W2: {wirecount: 3, length: 2, length_unit: m}
connections:
  - - J1: [1, 2]
    - W1: [1, 2]
    - J2: [1, 2]
  - - T.X9: [1]
"""


def test_a_part_without_a_wire_is_on_start_here_and_under_the_bom(tmp_path: Path) -> None:
    sheets = _plan(tmp_path, "declared", DECLARED, "connectors:\n  J3: {part_id: X-MICROD}\n")
    start = {row[0]: row[1:] for row in sheets["Start here"][3:]}
    assert start["Parts without a wire"] == [2.0, "J3 (connector), W2 (cable)"]
    bom = sheets["BOM"]
    head = bom[2]
    band = next(i for i, r in enumerate(bom) if r and "without a wire" in str(r[0]))
    lines = [dict(zip(head, r, strict=False)) for r in bom[band + 1 : band + 3]]
    assert [(x["Description"], x["Qty"], x["Designators"]) for x in lines] == [
        ("Connector without a wire", 1.0, "J3"),
        ("Cable without a wire", 1.0, "W2"),
    ]


def test_a_harness_with_every_part_wired_says_so(tmp_path: Path) -> None:
    sheets = _plan(tmp_path, "wired", UNWIRED)
    start = {row[0]: row[1:] for row in sheets["Start here"][3:]}
    assert start["Parts without a wire"] == [0.0]
    assert not any("without a wire" in str(r[0]) for r in sheets["BOM"][3:] if r)


NO_LENGTH = """\
connectors:
  J1: {pins: [1, 2]}
  J2: {pins: [1, 2]}
cables:
  W1: {wirecount: 1, gauge: 24 AWG}
  W2: {wirecount: 1, gauge: 22 AWG, length: -3}
connections:
  - - J1: [1]
    - W1: [1]
    - J2: [1]
  - - J1: [2]
    - W2: [1]
    - J2: [2]
"""


def test_the_bom_asks_for_the_quantity_of_a_cable_without_a_length(tmp_path: Path) -> None:
    sheets = _plan(tmp_path, "nolength", NO_LENGTH)
    bom = sheets["BOM"]
    head = bom[2]
    rows = [dict(zip(head, r, strict=False)) for r in bom[3:] if len(r) > 1]
    cables = [r for r in rows if str(r["Designators"]).startswith("W")]
    assert [r["Qty"] for r in cables] == ["to fill in", "to fill in"]
    assert all(isinstance(r["Qty"], float) and r["Qty"] > 0 for r in rows if r not in cables)


# ---- AUD-21: one length unit (mm) with the unit in every length heading --------------------------

UNITS = """\
connectors:
  J1: {pins: [1, 2, 3]}
  J2: {pins: [1, 2, 3]}
cables:
  W1: {wirecount: 1, gauge: 0.5 mm2, length: 1.2, length_unit: m}
  W2: {wirecount: 1, gauge: 0.5 mm2, length: 45, length_unit: cm}
  W3: {wirecount: 1, gauge: 0.5 mm2, length: 3, length_unit: ft}
connections:
  - - J1: [1]
    - W1: [1]
    - J2: [1]
  - - J1: [2]
    - W2: [1]
    - J2: [2]
  - - J1: [3]
    - W3: [1]
    - J2: [3]
"""
UNITS_META = "connectors:\n  J1: {length_to: face, depth_mm: 12.5}\n  J2: {length_to: rear}\n"


def _table(rows: list[list[str | float]], first: str) -> list[dict[str | float, str | float]]:
    """The body rows of a sheet as dicts by heading; `first`: the first heading."""
    at = next(i for i, r in enumerate(rows) if r and r[0] == first)
    head = rows[at]
    return [dict(zip(head, r, strict=False)) for r in rows[at + 1 :] if len(r) > 2]


def test_every_length_heading_names_its_unit_and_the_work_sheets_are_in_mm(
    tmp_path: Path,
) -> None:
    sheets = _plan(tmp_path, "units", UNITS, UNITS_META)
    for name in ("Production", "Pin matrix", "Cut list"):
        head = next(r for r in sheets[name] if r and r[0] in ("Pin", "Wire"))
        assert "Unit" not in head, name
        lengths = [h for h in head if "ength" in str(h) and "to (" not in str(h)]
        assert lengths and all("[mm]" in str(h) for h in lengths), (name, lengths)
    cut = {r["Wire"]: r for r in _table(sheets["Cut list"], "Wire")}
    assert cut["W1:1"]["Length [mm] (end to end)"] == 1200.0
    assert cut["W2:1"]["Length [mm] (end to end)"] == 450.0
    assert cut["W1:1"]["Cut length [mm] (rear to rear)"] == 1187.5  # less the depth at J1
    assert cut["W3:1"]["Length [mm] (end to end)"] == "3 ft"  # no mm for a foot: as written
    assert cut["W3:1"]["Cut length [mm] (rear to rear)"] == "to fill in"
    assert cut["W1:1"]["Strip A [mm]"] == "to fill in"
    matrix = [r for r in _table(sheets["Pin matrix"], "Pin") if r.get("Wire") == "W2:1"]
    assert matrix[0]["Length [mm] (end to end)"] == 450.0


def test_the_cable_types_of_the_5_3_sheet_are_headed_gauge(tmp_path: Path) -> None:
    sheets = _plan(tmp_path, "units", UNITS, UNITS_META)
    words = {str(v) for row in sheets["units"] for v in row}
    assert "Gauge" in words and "AWG" not in words


def test_the_workbench_pin_matrix_is_in_mm() -> None:
    from hds.pin_matrix import pin_matrix

    m = pin_matrix(load_harness(BENCH))
    assert "Unit" not in m.head and "Length [mm] (end to end)" in m.head
    at = m.head.index("Length [mm] (end to end)")
    assert {r.cells[at] for r in m.rows if r.wire and r.wire[0] == "W1"} == {"1200"}


# ---- AUD-20: the direction as the device sees its pin, on every sheet ----------------------------

DIRECTIONS = """\
connectors:
  J1: {pins: [1, 2], pinlabels: [TX, RX]}
  J2: {pins: [1, 2], pinlabels: [RX, TX]}
  J3: {pins: [1, 2], pinlabels: [RX, TX]}
cables:
  W1: {wirecount: 2, length: 1, length_unit: m}
  W2: {wirecount: 2, length: 1, length_unit: m}
connections:
  - - J1: [1, 2]
    - W1: [1, 2]
    - J2: [1, 2]
  - - J3: [1, 2]
    - W2: [1, 2]
    - J2: [1, 2]
"""
DIRECTIONS_META = """\
connectors:
  J1: {mates_device: OBC, mates_connector: J5}
pins:
  J1:
    "1": {direction: out}
    "2": {direction: in}
  J2:
    "1": {direction: in}
    "2": {direction: out}
  J3:
    "1": {direction: in}
    "2": {direction: out}
"""


def test_the_harness_sheet_shows_the_direction_of_the_device(tmp_path: Path) -> None:
    sheets = _plan(tmp_path, "dirs", DIRECTIONS, DIRECTIONS_META)
    rows = sheets["dirs"]
    head = next(r for r in rows if len(r) > 8 and r[7] == "Pinout")
    assert head[9] == "Direction (device view)" and head[22] == "Direction (device view)"
    assert head[3] == "Direction"  # the device side, from the CON_ sheet
    tx = next(r for r in rows if len(r) > 9 and r[7] == 1.0 and r[8] == "TX")
    assert tx[3] == "OUT" and tx[9] == "OUT"  # J1.1 is an output of its device, as in Pinout
    pinout = {(r[0], r[1]): r[2] for r in sheets["Pinout"] if len(r) > 2}
    assert pinout["1", "TX"] == "OUT".lower()
    notes = " ".join(str(v) for r in sheets["Notes"] for v in r)
    assert "IN and OUT are swapped" not in notes and "device view" in notes


# ---- AUD-10: the cable summary of the 5.3 harness sheet ------------------------------------------

MIXED = """\
connectors:
  J1: {pins: [1, 2, 3, 4, 5, 6, 7]}
  J2: {pins: [1, 2, 3, 4, 5, 6, 7]}
cables:
  W1: {category: bundle, wirecount: 4, colors: [RD, BK, WH, GN], length: 2}
  C1: {wirecount: 2, colors: [WH, BU], length: 1.5, shield: true}
  W9: {wirecount: 1, colors: [YE], gauge: 0.25 mm2}
connections:
  - - J1: [1, 2, 3, 4]
    - W1: [1, 2, 3, 4]
    - J2: [1, 2, 3, 4]
  - - J1: [5, 6]
    - C1: [1, 2]
    - J2: [5, 6]
  - - J1: [7]
    - W9: [1]
    - J2: [7]
"""
MIXED_META = """\
connectors:
  J1: {length_to: rear}
  J2: {length_to: rear}
wires:
  W1:
    "1": {part_id: WIRE-20AWG}
    "2": {part_id: WIRE-20AWG}
    "3": {part_id: WIRE-24AWG}
    "4": {part_id: WIRE-24AWG}
  C1:
    "1": {part_id: CABLE-STP}
    "2": {part_id: CABLE-STP}
"""


def _cable_types(rows: list[list[str | float]]) -> dict[str, dict[str, str | float]]:
    """The rows of *used Cable Types* by part number (or by remark for a row without one)."""
    at = next(i for i, r in enumerate(rows) if r[7:8] == ["used Cable Types"])
    head = rows[at + 1]
    out = {}
    for r in rows[at + 2 :]:
        if len(r) < 9:
            break
        cells = {str(h): r[c] if c < len(r) else "" for c, h in enumerate(head) if h}
        part = cells["Part No."]
        out[str(part if part != "to fill in" else cells["Remark"])] = cells
    return out


def test_the_cable_types_give_the_length_to_order(tmp_path: Path) -> None:
    rows = _plan(tmp_path, "mixed", MIXED, MIXED_META)["mixed"]
    types = _cable_types(rows)
    per, total = "Wires of the type per cable (1 in a bundle)", "Total length [mm] rear to rear"
    # a WireViz bundle: each wire is a part of its own, 2 wires of 2000 mm each
    assert (types["WIRE-20AWG"][per], types["WIRE-20AWG"][total]) == (1.0, 4000.0)
    assert (types["WIRE-24AWG"][per], types["WIRE-24AWG"][total]) == (1.0, 4000.0)
    # a cable of 2 wires of one type: 1500 mm of that cable
    assert (types["CABLE-STP"][per], types["CABLE-STP"][total]) == (2.0, 1500.0)
    # wires without a part number: a row that asks for it, not a silent gap
    untyped = types["W9: W9:1 without part_id"]
    assert untyped["Part No."] == "to fill in" and untyped["Gauge"] == "0.25 mm²"
    sums = next(i for i, r in enumerate(rows) if r[7:8] == ["Total length of each cable type"])
    assert rows[sums + 1][7:14] == ["No.", "Part No.", "", "", "", "", "Total length [mm]"]


def test_a_cable_type_with_a_wire_without_a_length_has_no_total(tmp_path: Path) -> None:
    meta = MIXED_META + '  W9:\n    "1": {part_id: WIRE-20AWG}\n'
    rows = _plan(tmp_path, "short", MIXED, meta)["short"]
    wire = _cable_types(rows)["WIRE-20AWG"]
    assert wire["Total length [mm] rear to rear"] == "to fill in"  # not a sum of the others
    sums = next(i for i, r in enumerate(rows) if r[7:8] == ["Total length of each cable type"])
    line = next(r for r in rows[sums + 2 :] if r[8] == "WIRE-20AWG")
    assert line[13:15] == ["to fill in", "1 wire without a length"]


# ---- AUD-19: the Test sheet tests each net between connector pins, and their isolation -----------


def _tests(rows: list[list[str | float]]) -> list[dict[str, str | float]]:
    return _table(rows, "Test")


def test_the_test_sheet_tests_through_a_splice_between_connector_pins(tmp_path: Path) -> None:
    yml = (ROOT / "src" / "hds" / "examples" / "splice_ground.yml").read_text(encoding="utf-8")
    rows = _tests(_plan(tmp_path, "ground", yml)["Test"])
    assert [(r["Net"], r["From"], r["To"], r["Wires"], r["Expected"]) for r in rows] == [
        ("N1", "J1.1", "J1.2", "W1:1, W1:2", "continuity"),  # J1.1 - S1 - J1.2
        ("N1", "J1.1", "J2.1", "W1:1, W2:1", "continuity"),  # no probe on the splice itself
    ]
    assert [r["Test"] for r in rows] == [1.0, 2.0]
    assert not any("S1" in str(r["From"]) + str(r["To"]) for r in rows)


def test_each_net_has_an_isolation_test_against_the_others(tmp_path: Path) -> None:
    rows = _tests(_plan(tmp_path, "bench", BENCH.read_text(encoding="utf-8"))["Test"])
    continuity = [r for r in rows if r["Expected"] == "continuity"]
    assert [(r["From"], r["To"]) for r in continuity] == [
        ("J1.1", "J2.1"), ("J1.2", "J2.2"), ("J1.3", "J2.3"), ("J1.4", "J2.4"),
    ]  # fmt: skip
    one_pin = next(r for r in rows if r["From"] == "J2.5")  # W3 ends on the splice S1 only
    assert (one_pin["To"], one_pin["Expected"]) == ("S1 (splice)", "no continuity test (one pin)")
    isolation = [r for r in rows if r["Expected"] == "isolation"]
    assert [(r["Net"], r["From"], r["To"]) for r in isolation] == [
        (f"N{n}", pin, "every other net")
        for n, pin in enumerate(("J1.1", "J1.2", "J1.3", "J1.4", "J2.5"), 1)
    ]
    assert [r["Test"] for r in rows] == [float(n) for n in range(1, len(rows) + 1)]
    assert all(r.get("Result", "") == "" for r in rows)


# ---- AUD-35: fewer and sorted open items ---------------------------------------------------------


def test_a_pin_without_a_wire_asks_for_nothing_on_pinout(tmp_path: Path) -> None:
    rows = _table(_plan(tmp_path, "unwired", UNWIRED)["Pinout"], "Pin")
    spare = [r for r in rows if r["Wires"] == "not connected"]
    assert [r["Pin"] for r in spare] == ["3", "4"]
    assert not any(v == "to fill in" for r in spare for v in r.values())
    wired = next(r for r in rows if r["Pin"] == "1")
    assert wired["Termination"] == "to fill in"  # a wired pin still asks


def test_start_here_puts_the_values_for_manufacture_first(tmp_path: Path) -> None:
    from test_ods_plan import to_fill_count

    view = load_harness(_write(tmp_path, "bench", BENCH.read_text(encoding="utf-8")))
    plan = write_plan(view, tmp_path / "bench.ods")
    assert verify_plan(plan, view) == []
    data = plan.read_bytes()
    start = {r[0]: r[1:] for r in sheets_of(data)["Start here"][3:]}
    make, other = start["Values to fill in for manufacture"], start["Other values to fill in"]
    assert make[0] + other[0] == to_fill_count(data, skip=("Start here",))
    assert make[0] > 0 and other[0] > 0
    assert "Cut list" in str(make[1]) and "Labels" in str(make[1])
    assert "Cover" in str(other[1]) and "Cut list" not in str(other[1])


def test_not_checked_is_grouped_by_what_would_check_it(tmp_path: Path) -> None:
    sheets = _plan(tmp_path, "unwired", UNWIRED)
    start = {r[0]: r[1:] for r in sheets["Start here"][3:]}
    count, where = start["Not checked"]
    assert re.search(r"config/segregation.json: \d+", str(where))
    assert "sidecar data:" in str(where) and str(where).endswith("; see the sheet Review")
    numbers = [int(x) for x in re.findall(r": (\d+)", str(where))]
    assert sum(numbers) == count
