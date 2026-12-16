# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The core wire model and its units (audit batch B1): a wire written in two WireViz connection
sets is one wire with two ends (AUD-01); a length keeps its unit and an entry may give mm, cm or
m (AUD-03); a gauge entry needs a unit (AUD-04); one wire's colour does not recolour the cable
(AUD-05); a dash typo in a pin list is refused, with one range rule for Add connector and
Connect pins (AUD-09); the wire list names its columns as the plan does (AUD-22).
All harnesses here are EXAMPLE data."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
import yaml

from hds.adapter import HarnessError, load_harness, parse_harness
from hds.drc import run_drc
from hds.ods import verify_plan, write_plan
from hds.pins import PinSpecError, parse_pins
from hds.tool_import import import_tool_harness
from hds.wires_io import (
    COLUMNS,
    HEADERS,
    READ_ONLY_COLUMNS,
    WireRow,
    apply_rows,
    doc_to_rows,
    export_wires,
    parse_list,
    parse_wire_text,
    read_wires,
    wires_text,
)
from hds.yaml_writer import DocError, HarnessDoc, check_gauge

FIX = Path(__file__).parent / "fixtures"

PINS = (
    "connectors:\n"
    "  J1: {pins: [1, 2], pinlabels: [PWR, RTN]}\n"
    "  J2: {pins: [1, 2], pinlabels: [PWR, RTN]}\n"
)
CABLE = "cables:\n  W1: {wirecount: 2, colors: [RD, BK], gauge: 0.5 mm2, length: 1}\n"
JOINED = PINS + CABLE + "connections:\n  - - J1: [1, 2]\n    - W1: [1, 2]\n    - J2: [1, 2]\n"
SPLIT = (
    PINS
    + CABLE
    + "connections:\n  - - J1: [1, 2]\n    - W1: [1, 2]\n  - - W1: [1, 2]\n    - J2: [1, 2]\n"
)
LEVELS = {
    "pins": {
        "J1": {"1": {"level": "28V", "direction": "out"}, "2": {"level": "28V"}},
        "J2": {"1": {"level": "5V", "direction": "out"}, "2": {"level": "5V"}},
    }
}


def write(tmp_path: Path, name: str, text: str, meta: dict[str, object] | None = None) -> Path:
    path = tmp_path / f"{name}.yml"
    path.write_text(text, encoding="utf-8")
    if meta is not None:
        (tmp_path / f"{name}.meta.yaml").write_text(yaml.safe_dump(meta), encoding="utf-8")
    return path


def ends(path: Path) -> list[tuple[str, str, str | None, str | None, str | None, str | None]]:
    return [
        (w.cable, w.wire, w.from_connector, w.from_pin, w.to_connector, w.to_pin)
        for w in load_harness(path).wires()
    ]


def doc_of(text: str) -> HarnessDoc:
    return HarnessDoc.from_yaml(text)


def cells(doc: HarnessDoc) -> list[list[str]]:
    return [r.cells() for r in doc_to_rows(doc)]


# ---- AUD-01: split connection sets ------------------------------------------------------------
def test_split_sets_are_one_wire_with_two_ends(tmp_path: Path) -> None:
    split, joined = write(tmp_path, "split", SPLIT), write(tmp_path, "joined", JOINED)
    assert (
        ends(split)
        == ends(joined)
        == [
            ("W1", "1", "J1", "1", "J2", "1"),
            ("W1", "2", "J1", "2", "J2", "2"),
        ]
    )


def test_split_sets_give_the_same_check_as_one_set(tmp_path: Path) -> None:
    config = tmp_path / "config"
    config.mkdir()
    (config / "segregation.json").write_text(
        json.dumps({"placeholder": False, "level_pairs_to_separate": [["28V", "5V"]]}),
        encoding="utf-8",
    )
    reports = []
    for name, text in (("split", SPLIT), ("joined", JOINED)):
        path = write(tmp_path, name, text, LEVELS)
        report = run_drc(load_harness(path, config_dir=config))
        reports.append(sorted((f.rule_id, f.target, f.severity) for f in report.findings))
    assert reports[0] == reports[1]
    assert any(rule == "level-conflict" for rule, _, _ in reports[0])


def test_split_sets_give_the_same_wire_list_and_plan(tmp_path: Path) -> None:
    split, joined = write(tmp_path, "split", SPLIT), write(tmp_path, "joined", JOINED)
    assert cells(HarnessDoc.load(split)) == cells(HarnessDoc.load(joined))
    assert [r[:2] for r in cells(HarnessDoc.load(split))] == [["J1:1", "J2:1"], ["J1:2", "J2:2"]]
    view = load_harness(split)
    assert verify_plan(write_plan(view, tmp_path / "plan.ods"), view) == []


def test_the_wire_list_of_a_split_file_applies_to_it_without_a_change(tmp_path: Path) -> None:
    doc = HarnessDoc.load(write(tmp_path, "split", SPLIT))
    before = doc.to_yaml()
    out = export_wires(doc, tmp_path / "w.csv")
    result = apply_rows(doc, read_wires(out))
    assert result.ok and (result.added, result.updated) == (0, 0)
    result = apply_rows(doc, parse_wire_text("From,To,Colour\nJ1:1,J2:1,GN\n"))
    assert result.ok and (result.added, result.updated) == (0, 1)
    assert doc.cables["W1"]["colors"] == ["GN", "BK"]
    assert doc.to_yaml().count("W1:") == before.count("W1:")  # the sets stay as written (D1)


def test_the_file_keeps_its_split_sets(tmp_path: Path) -> None:
    doc = HarnessDoc.load(write(tmp_path, "split", SPLIT))
    saved = yaml.safe_load(doc.to_yaml())
    assert len(saved["connections"]) == 4  # D1: joined read-only, not rewritten
    assert [(w.from_connector, w.to_connector) for w in doc.joined_wires()] == [
        ("J1", "J2"),
        ("J1", "J2"),
    ]


def test_a_wire_with_more_than_two_ends_is_an_error(tmp_path: Path) -> None:
    three = (
        "connectors:\n  J1: {pins: [1]}\n  J2: {pins: [1]}\n  J3: {pins: [1]}\n"
        "cables:\n  W1: {wirecount: 1}\n"
        "connections:\n  - - J1: [1]\n    - W1: [1]\n  - - W1: [1]\n    - J2: [1]\n"
        "  - - J3: [1]\n    - W1: [1]\n"
    )
    with pytest.raises(HarnessError, match="W1:1 has 3 ends"):
        load_harness(write(tmp_path, "three", three)).wires()


def test_an_open_end_stays_open(tmp_path: Path) -> None:
    text = PINS + CABLE + "connections:\n  - - J1: [1, 2]\n    - W1: [1, 2]\n"
    assert ends(write(tmp_path, "open", text)) == [
        ("W1", "1", "J1", "1", None, None),
        ("W1", "2", "J1", "2", None, None),
    ]


# ---- AUD-03: lengths and their units ----------------------------------------------------------
MM = PINS + (
    "cables:\n  W1: {wirecount: 2, colors: [RD, BK], gauge: 0.5 mm2, length: 1500, "
    "length_unit: mm}\nconnections:\n  - - J1: [1, 2]\n    - W1: [1, 2]\n    - J2: [1, 2]\n"
)


def length(doc: HarnessDoc) -> tuple[object, object]:
    c = doc.cables["W1"]
    return c.get("length"), c.get("length_unit")


@pytest.mark.parametrize(
    ("entry", "stored"),
    [
        ("250", (250, "mm")),  # no unit: the unit of the cable
        (250, (250, "mm")),
        ("1.6 m", (1600, "mm")),
        ("45 cm", (450, "mm")),
        ("1600mm", (1600, "mm")),
        ("0.5 M", (500, "mm")),
    ],
)
def test_a_length_entry_keeps_the_unit_of_the_cable(entry: object, stored: tuple) -> None:
    doc = doc_of(MM)
    doc.set_wire("W1", 1, length=entry)
    assert length(doc) == stored
    assert parse_harness(doc.data).cables["W1"].length_unit == "mm"


def test_a_length_entry_on_a_cable_in_metres() -> None:
    doc = doc_of(JOINED)
    doc.set_wire("W1", 1, length="450 mm")
    assert length(doc) == (0.45, "m")
    doc.set_wire("W1", 1, length="2")
    assert length(doc) == (2, "m")


def test_a_cable_without_a_length_takes_the_unit_given() -> None:
    doc = doc_of(
        PINS
        + "cables:\n  W1: {wirecount: 1}\n"
        + "connections:\n  - - J1: [1]\n    - W1: [1]\n    - J2: [1]\n"
    )
    doc.set_wire("W1", 1, length="45 cm")
    assert length(doc) == (45, "cm")


@pytest.mark.parametrize("entry", ["abc", "450 mmm", "1.2 ft", "-3 mm", "1,5 m"])
def test_a_bad_length_entry_quotes_the_text(entry: str) -> None:
    doc = doc_of(MM)
    with pytest.raises(DocError) as exc:
        doc.set_wire("W1", 1, length=entry)
    assert f"'{entry}'" in str(exc.value) or "below 0" in str(exc.value)
    assert length(doc) == (1500, "mm")


def test_the_wire_list_writes_every_length_with_its_unit() -> None:
    assert {r[6] for r in cells(doc_of(MM))} == {"1500 mm"}
    assert {r[6] for r in cells(doc_of(JOINED))} == {"1 m"}


def test_an_import_with_a_unit_is_converted_into_the_cable_unit() -> None:
    doc = doc_of(MM)
    result = apply_rows(doc, parse_wire_text("From,To,Length\nJ1:1,J2:1,1.6 m\n"))
    assert result.ok and result.updated == 1
    assert length(doc) == (1600, "mm")


def test_an_import_without_a_unit_for_a_cable_not_in_metres_is_refused() -> None:
    doc = doc_of(MM)
    result = apply_rows(doc, parse_wire_text("From,To,Length\nJ1:1,J2:1,1600\n"))
    assert not result.ok and "'1600' has no unit" in result.problems[0]
    assert "mm" in result.problems[0]
    assert length(doc) == (1500, "mm")


def test_an_import_of_the_same_length_in_another_unit_changes_nothing() -> None:
    doc = doc_of(MM)
    result = apply_rows(doc, parse_wire_text("From,To,Length\nJ1:1,J2:1,1.5 m\nJ1:2,J2:2,150 cm\n"))
    assert result.ok and (result.added, result.updated) == (0, 0)


def test_a_new_wire_from_a_list_takes_the_unit_given() -> None:
    doc = doc_of(PINS + "cables: {}\nconnections: []\n")
    result = apply_rows(doc, parse_wire_text("From,To,Length\nJ1:1,J2:1,300 mm\n"))
    assert result.ok and result.added == 1
    (cable,) = doc.cables.values()
    assert (cable["length"], cable["length_unit"]) == (300, "mm")


# ---- AUD-04: a gauge entry needs a unit -------------------------------------------------------
@pytest.mark.parametrize("entry", ["24", "0.5", 24, " 1 "])
def test_a_gauge_entry_without_a_unit_is_refused(entry: object) -> None:
    with pytest.raises(DocError, match="has no unit"):
        check_gauge(entry)
    doc = doc_of(JOINED)
    with pytest.raises(DocError, match="has no unit"):
        doc.set_wire("W1", 1, gauge=entry)
    assert doc.cables["W1"]["gauge"] == "0.5 mm2"


@pytest.mark.parametrize(
    ("entry", "gauge"),
    [("24 AWG", "24 AWG"), ("24awg", "24 AWG"), ("0.5 mm2", "0.5 mm2"), ("0.5mm²", "0.5 mm2")],
)
def test_a_gauge_entry_with_a_unit(entry: str, gauge: str) -> None:
    assert check_gauge(entry) == gauge


def test_an_import_of_a_bare_gauge_is_refused() -> None:
    doc = doc_of(JOINED)
    result = apply_rows(doc, parse_wire_text("From,To,Gauge\nJ1:1,J2:1,24\n"))
    assert not result.ok and "'24' has no unit" in result.problems[0]
    assert doc.cables["W1"]["gauge"] == "0.5 mm2"


def test_a_file_with_a_bare_gauge_is_read_as_wireviz_reads_it() -> None:
    text = JOINED.replace("gauge: 0.5 mm2", "gauge: 0.5")
    doc = doc_of(text)
    assert {r[5] for r in cells(doc)} == {"0.5 mm2"}
    export = wires_text(doc)
    result = apply_rows(doc, parse_wire_text(export))
    assert result.ok and result.updated == 0
    assert doc.cables["W1"]["gauge"] == 0.5  # not rewritten


def test_the_tool_import_does_not_write_a_bare_gauge(tmp_path: Path) -> None:
    root = tmp_path / "tool"
    shutil.copytree(FIX / "tool_format", root)
    (root / "templates" / "resources").mkdir()
    harness = root / "EXAMPLE_harness.yaml"
    text = harness.read_text(encoding="utf-8")
    bare = text.replace("    gauge: 24 AWG\n    length: 100.0", "    gauge: 24\n    length: 100.0")
    assert bare != text
    harness.write_text(bare, encoding="utf-8")
    doc, notes = import_tool_harness(harness, [root / "templates"])
    red = "EXAMPLE wire, 24 AWG, red"
    assert "gauge" not in doc.cables[red]
    assert any(n.startswith(f'"{red}"') and "the gauge 24 has no unit" in n for n in notes)


# ---- AUD-05: one wire's colour ----------------------------------------------------------------
DIN = PINS.replace("[1, 2]", "[1, 2, 3]").replace("[PWR, RTN]", "[A, B, C]") + (
    "cables:\n  W1: {wirecount: 3, color_code: DIN, length: 1}\n"
    "connections:\n  - - J1: [1, 2, 3]\n    - W1: [1, 2, 3]\n    - J2: [1, 2, 3]\n"
)


def colours(doc: HarnessDoc) -> list[str]:
    return [str(c) for c in parse_harness(doc.data).cables["W1"].colors]


def test_one_colour_in_a_colour_code_cable_keeps_the_others() -> None:
    doc = doc_of(DIN)
    assert [r[4] for r in cells(doc)] == ["WH", "BN", "GN"]  # the colours WireViz draws
    doc.set_wire("W1", 1, colour="RD")
    assert colours(doc) == ["RD", "BN", "GN"]
    assert doc.cables["W1"]["colors"] == ["RD", "BN", "GN"]
    assert "color_code" not in doc.cables["W1"]


def test_one_colour_in_a_cable_without_colours_colours_one_wire() -> None:
    doc = doc_of(DIN.replace(", color_code: DIN", ""))
    doc.set_wire("W1", 3, colour="RD")  # no "colour the wires before it first"
    assert colours(doc) == ["", "", "RD"]
    doc.set_wire("W1", 1, colour="BK")
    assert colours(doc) == ["BK", "", "RD"]
    assert [r[4] for r in cells(doc)] == ["BK", "", "RD"]
    doc.set_wire("W1", 3, colour="")
    assert colours(doc) == ["BK", "", ""]
    doc.set_wire("W1", 1, colour=None)
    assert "colors" not in doc.cables["W1"] and colours(doc) == ["", "", ""]


def test_a_short_colour_list_is_expanded_as_wireviz_reads_it() -> None:
    doc = doc_of(DIN.replace("color_code: DIN", "colors: [BK]"))
    assert [r[4] for r in cells(doc)] == ["BK", "BK", "BK"]
    doc.set_wire("W1", 2, colour="RD")
    assert colours(doc) == ["BK", "RD", "BK"]


def test_the_wire_list_import_of_one_colour_matches_the_plan() -> None:
    doc = doc_of(DIN)
    result = apply_rows(doc, parse_wire_text("From,To,Colour\nJ1:1,J2:1,RD\n"))
    assert result.ok and result.updated == 1
    assert colours(doc) == ["RD", "BN", "GN"]
    assert [r[4] for r in cells(doc)] == ["RD", "BN", "GN"]
    again = apply_rows(doc, parse_wire_text(wires_text(doc)))
    assert again.ok and again.updated == 0


def test_a_new_wire_in_a_cable_with_colours_gets_no_colour_of_another_wire() -> None:
    two = (
        "connectors:\n  J1: {pins: [1, 2, 3]}\n  J2: {pins: [1, 2, 3]}\n"
        "cables:\n  W1: {wirecount: 2, colors: [RD, BK]}\n"
        "connections:\n  - - J1: [1, 2]\n    - W1: [1, 2]\n    - J2: [1, 2]\n"
    )
    doc = doc_of(two)
    doc.add_wire(("J1", "3"), ("J2", "3"), cable="W1")
    assert colours(doc) == ["RD", "BK", ""]


# ---- AUD-09: dash typos in pin lists, one range rule -------------------------------------------
@pytest.mark.parametrize(
    ("text", "hint"),
    [
        ("1–8", "1-8"),  # en dash
        ("1—8", "1-8"),  # em dash
        ("1−8", "1-8"),  # minus sign
        ("1 - 8", "1-8"),
        ("1 -8", "1-8"),
        ("1- 8", "1-8"),
        ("A1 – A8", "A1-A8"),
        ("-3", "range"),
        ("1-", "range"),
        ("A1-B3", "prefix"),
        ("5.5", "not a pin name"),
    ],
)
def test_a_dash_typo_in_pins_is_refused_with_the_reason(text: str, hint: str) -> None:
    with pytest.raises(PinSpecError) as exc:
        parse_pins(text)
    assert hint in str(exc.value)


@pytest.mark.parametrize("text", ["1–8", "1 - 8", "-3", "A1-B3"])
def test_connect_pins_refuses_the_same_typos(text: str) -> None:
    with pytest.raises(DocError):
        parse_list(text)


def test_one_range_rule_from_high_to_low() -> None:
    assert [r.id for r in parse_pins("8-5")[0]] == ["8", "7", "6", "5"]
    assert parse_list("8-5") == ["8", "7", "6", "5"]
    assert [r.id for r in parse_pins("A01-A03")[0]] == ["A01", "A02", "A03"]
    assert parse_list("A01-A03") == ["A01", "A02", "A03"]


def test_signals_with_a_sign_or_a_dash_stay_signals() -> None:
    rows, notes = parse_pins("1, 2, +5V, -12V, CAN-H, GND")
    assert [(r.id, r.signal) for r in rows] == [
        ("1", None),
        ("2", None),
        ("3", "+5V"),
        ("4", "-12V"),
        ("5", "CAN-H"),
        ("GND", None),
    ]
    assert len(notes) == 3


# ---- AUD-22: the columns of the wire list -----------------------------------------------------
def test_the_signal_column_is_the_wire_label() -> None:
    assert HEADERS["Signal"] == "Wire label"
    doc = doc_of(JOINED)
    assert wires_text(doc).splitlines()[0].split("\t")[3] == "Wire label"
    rows = parse_wire_text("From,To,Signal\nJ1:1,J2:1,PWR_A\n")  # the old name: an alias
    assert rows[0].signal == "PWR_A"


def test_the_export_has_the_pin_signals_and_the_printed_label(tmp_path: Path) -> None:
    doc = doc_of(JOINED)
    doc.set_wire("W1", 1, label="W1-1")
    out = export_wires(doc, tmp_path / "w.csv")
    header, first, second = out.read_text(encoding="utf-8").splitlines()
    names = header.split(",")
    assert names[: len(COLUMNS)] == [HEADERS.get(c, c) for c in COLUMNS]
    assert set(READ_ONLY_COLUMNS) <= set(names)
    row = dict(zip(names, first.split(","), strict=True))
    assert (row["From signal"], row["To signal"], row["Printed label"]) == ("PWR", "PWR", "W1-1")
    assert dict(zip(names, second.split(","), strict=True))["From signal"] == "RTN"
    result = apply_rows(doc, read_wires(out))
    assert result.ok and (result.added, result.updated) == (0, 0)


def test_a_pin_signal_cell_that_does_not_match_is_a_problem() -> None:
    doc = doc_of(JOINED)
    result = apply_rows(doc, parse_wire_text("From,To,From signal\nJ1:1,J2:1,RTN\n"))
    assert not result.ok and "J1:1 has the signal PWR, not RTN" in result.problems[0]
    ok = apply_rows(doc, parse_wire_text("From,To,From signal,To signal\nJ1:1,J2:1,,PWR\n"))
    assert ok.ok


def test_a_printed_label_cell_is_read_only() -> None:
    doc = doc_of(JOINED)
    result = apply_rows(doc, [WireRow("J1:1", "J2:1", printed_label="X", line=2)])
    assert not result.ok and "Printed label" in result.problems[0]
