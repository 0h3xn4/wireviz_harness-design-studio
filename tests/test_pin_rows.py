# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""REQ-PIN-05 and REQ-PIN-06: the sidecar field `connectors.<c>.rows` (the rows of pins on the
face of a connector), its checks, and the rule `power-return-adjacent` on the face.

All connectors, pins and numbers are EXAMPLE values for the tests, not a real design."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
import yaml

from hds.adapter import load_harness
from hds.drc import DrcReport, run_drc
from hds.meta import Meta, MetaError, load_meta
from hds.pin_rows import (
    MAX_ROWS,
    RowLayout,
    RowsError,
    face_gap,
    layout_text,
    parse_rows,
)
from hds.yaml_writer import HarnessDoc

RULE = "power-return-adjacent"

# ---- the text form ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "rows", "rings"),
    [
        ("1:11 / 12:21", [list(range(1, 12)), list(range(12, 22))], False),
        ("1–5 / 6–9", [[1, 2, 3, 4, 5], [6, 7, 8, 9]], False),
        ("5:1", [[5, 4, 3, 2, 1]], False),
        ("1 3 5, 7 / 2,4 6", [[1, 3, 5, 7], [2, 4, 6]], False),
        ("1 : 4 / 5:8 (rings)", [[1, 2, 3, 4], [5, 6, 7, 8]], True),
        ("A B C / D E", [["A", "B", "C"], ["D", "E"]], False),
    ],
)
def test_the_text_form_gives_the_rows(text: str, rows: list[list[Any]], rings: bool) -> None:
    layout = parse_rows(text)
    assert layout.rows == tuple(tuple(str(n) for n in r) for r in rows)
    assert layout.rings is rings
    assert layout.text == text  # kept as written
    assert parse_rows(layout_text(layout)) == layout


def test_a_hyphen_is_part_of_a_pin_name() -> None:
    assert parse_rows("1-11 / A-1").rows == (("1-11",), ("A-1",))


def test_the_written_form_uses_runs() -> None:
    layout = RowLayout((("1", "2", "3", "4"), ("7", "6", "5"), ("8", "9"), ("A", "B")), True)
    assert layout_text(layout) == "1:4 / 7:5 / 8 9 / A B (rings)"
    assert str(layout) == layout.text == "1:4 / 7:5 / 8 9 / A B (rings)"


@pytest.mark.parametrize(
    ("text", "words"),
    [
        ("", "give at least one row"),
        ("(rings)", "give at least one row"),
        ("1 2 / / 3", "row 2 is empty"),
        ("1 2 /", "row 2 is empty"),
        ("1:3 / 3 4", "pin 3 is in rows 1 and 2"),
        ("1 2 1", "pin 1 is two times in row 1"),
        ("A:C", "a run of pins is two whole numbers"),
        ("01:3", "a run of pins is two whole numbers"),
        ("1:2:3", "one range mark"),
        ("1 (rings) / 2", "goes at the end"),
        ("1:5000", "more than 1000 pins"),
        (" / ".join(str(n) for n in range(MAX_ROWS + 1)), f"at most {MAX_ROWS} rows"),
    ],
)
def test_a_text_that_is_not_a_layout_is_refused(text: str, words: str) -> None:
    with pytest.raises(RowsError, match=words):
        parse_rows(text)


def test_row_of_and_a_renamed_pin() -> None:
    layout = parse_rows("1:3 / 4 5")
    assert [layout.row_of(p) for p in ("1", 3, "5", "9")] == [1, 1, 2, None]
    assert layout.missing({"1", "2", "3", "4"}) == ["5"]
    moved = layout.renamed("4", "A4")
    assert moved.rows == (("1", "2", "3"), ("A4", "5")) and moved.text == "1:3 / A4 5"
    assert layout.renamed("9", "X") is layout


# ---- the face ----------------------------------------------------------------------------------


def _free(_: str) -> bool:
    return True


MICRO_D_21 = parse_rows("1:11 / 12:21")


@pytest.mark.parametrize(
    ("a", "b", "near"),
    [("1", "12", True), ("11", "12", False), ("12", "2", True), ("21", "10", True),
     ("21", "11", True), ("21", "9", False), ("12", "3", False), ("13", "2", True),
     ("13", "3", True), ("13", "4", False)],
)  # fmt: skip
def test_neighbours_across_the_staggered_rows_of_a_21_way_face(a: str, b: str, near: bool) -> None:
    """Pin 12 is at x = 0.5, between pins 1 and 2; pin 21 at x = 9.5, between pins 10 and 11."""
    g = face_gap(MICRO_D_21, a, b, 1, _free)
    assert g is not None
    assert (g.way == "across") is near, g
    assert g.rows == (MICRO_D_21.row_of(a), MICRO_D_21.row_of(b))


@pytest.mark.parametrize(
    ("a", "b", "near"),
    [("5", "2", True), ("5", "1", True), ("5", "3", True), ("1", "6", False), ("1", "7", False),
     ("4", "8", True), ("4", "9", False)],
)  # fmt: skip
def test_rows_of_equal_length_take_the_pin_across_and_the_diagonals(
    a: str, b: str, near: bool
) -> None:
    g = face_gap(parse_rows("1:3 / 4:6 / 7:9"), a, b, 1, _free)
    assert g is not None and (g.way == "across") is near and (g.free == 0) is near


def test_along_a_row_and_round_a_ring() -> None:
    row = parse_rows("1:6")
    g = face_gap(row, "1", "3", 2, lambda p: p != "9")
    assert g is not None and (g.way, g.free) == ("row", 1)
    assert face_gap(row, "1", "5", 2, _free) == face_gap(row, "1", "6", 2, _free)
    assert face_gap(row, "1", "5", 2, _free).way == "apart"  # type: ignore[union-attr]
    ring = parse_rows("1:6 (rings)")
    g = face_gap(ring, "1", "6", 1, _free)  # next to each other round the ring
    assert g is not None and (g.way, g.free) == ("ring", 0)
    assert face_gap(parse_rows("1:4 / 5:8 (rings)"), "1", "5", 1, _free).way == "rings"  # type: ignore[union-attr]
    assert face_gap(row, "1", "9", 1, _free) is None  # a pin in no row


# ---- the sidecar field and its checks ------------------------------------------------------------

HARNESS = """\
connectors:
  J1: {pins: [1, 2, 3, 4, 5, 6], pinlabels: [PWR, "", "", "", "", RTN]}
  J2: {pins: [1, 2], pinlabels: [PWR, RTN]}
cables:
  W1: {wirecount: 2}
connections:
  - - J1: [1, 6]
    - W1: [1, 2]
    - J2: [1, 2]
"""


@pytest.fixture
def lead(tmp_path: Path) -> Path:
    path = tmp_path / "h.yml"
    path.write_text(HARNESS, encoding="utf-8")
    return path


def _sidecar(lead: Path, text: str) -> Path:
    mp = lead.with_name("h.meta.yaml")
    mp.write_text(text, encoding="utf-8")
    return mp


def test_rows_are_read_and_written_back_unchanged(lead: Path, tmp_path: Path) -> None:
    _sidecar(lead, 'connectors:\n  J1: {part_id: EX-1, rows: "1:3 / 4–6"}\n')
    view = load_harness(lead)
    j1 = view.connector("J1")
    assert j1 is not None and j1.meta.rows == parse_rows("1 2 3 / 4 5 6")
    doc = HarnessDoc.load(lead)
    assert doc.to_meta() == "connectors:\n  J1:\n    part_id: EX-1\n    rows: 1:3 / 4–6\n"
    doc.save(lead)
    assert load_meta(lead.with_name("h.meta.yaml")).connector("J1").rows == j1.meta.rows


@pytest.mark.parametrize(
    ("text", "where", "words"),
    [
        ('connectors:\n  J1:\n    rows: "1 3 / 3"\n', "line 3, column 11", "pin 3 is in rows 1"),
        ('connectors:\n  J1:\n    rows: "1 / / 2"\n', "line 3, column 11", "row 2 is empty"),
        ("connectors:\n  J1:\n    rows: 1:5\n", "line 3, column 11", "give the rows as a text"),
        ("connectors:\n  J1: {rows: [1, 2]}\n", "line 2, column 14", "not a list"),
    ],
)
def test_a_bad_rows_text_gives_file_line_and_column(
    lead: Path, text: str, where: str, words: str
) -> None:
    _sidecar(lead, text)
    for load in (load_harness, HarnessDoc.load):
        with pytest.raises(MetaError) as err:
            load(lead)
        message = str(err.value)
        assert message.startswith(f"h.meta.yaml, {where}: connectors.J1.rows: "), message
        assert words in message


def test_rows_that_name_a_pin_the_connector_lacks_are_an_error(lead: Path) -> None:
    _sidecar(lead, 'connectors:\n  J1:\n    rows: "1:6 / 7 8"\n')
    for load in (load_harness, HarnessDoc.load):
        with pytest.raises(MetaError) as err:
            load(lead)
        assert str(err.value) == (
            "h.meta.yaml, line 3, column 11: connectors.J1.rows: connector J1 has no pin 7 (and 1 "
            "more name) in h.yml. Name only pins of the connector in rows, or add the pin to the "
            ".yml."
        )
    _sidecar(lead, 'connectors:\n  J1: {rows: "1-6"}\n')
    with pytest.raises(MetaError, match="a hyphen is part of a pin name; write a run"):
        load_harness(lead)


def test_save_refuses_rows_with_a_missing_pin(lead: Path) -> None:
    doc = HarnessDoc.load(lead)
    doc.meta = Meta.from_dict({"connectors": {"J2": {"rows": "1 2 3"}}})
    with pytest.raises(MetaError, match="connectors.J2.rows: connector J2 has no pin 3"):
        doc.save(lead)
    assert not lead.with_name("h.meta.yaml").exists()


def test_a_renamed_pin_keeps_its_place_in_the_rows(lead: Path) -> None:
    _sidecar(lead, 'connectors:\n  J1: {rows: "1:3 / 4:6"}\n')
    doc = HarnessDoc.load(lead)
    doc.rename_pin("J1", "5", "A5")
    assert doc.meta.connector("J1").rows == parse_rows("1:3 / 4 A5 6")
    doc.check()
    doc.rename_connector("J1", "J9")
    assert doc.meta.connector("J9").rows == parse_rows("1:3 / 4 A5 6")


# ---- the rule power-return-adjacent on the face ------------------------------------------------


def faced(
    tmp_path: Path,
    power: dict[str, str],
    rows: str | None,
    *,
    pins: int = 21,
    used: tuple[str, ...] = (),
    gap: int = 1,
) -> DrcReport:
    """J1 of `pins` pins: `power` gives pins a signal and the role power, `used` gives pins a
    signal (not free), `rows` is the sidecar `rows` of J1 (None: no rows). The first power pin
    has a wire to J2, so that WireViz keeps the connector."""
    names = [str(n) for n in range(1, pins + 1)]
    labels = [power.get(n) or (f"SIG{n}" if n in used else "") for n in names]
    first = next(iter(power))
    data = {
        "connectors": {"J1": {"pins": [int(n) for n in names], "pinlabels": labels},
                       "J2": {"pins": [1]}},
        "cables": {"W1": {"wirecount": 1}},
        "connections": [[{"J1": [int(first)]}, {"W1": [1]}, {"J2": [1]}]],
    }  # fmt: skip
    path = tmp_path / "f.yml"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    meta: dict[str, Any] = {"pins": {"J1": {p: {"role": "power"} for p in power}}}
    if rows is not None:
        meta["connectors"] = {"J1": {"rows": rows}}
    path.with_name("f.meta.yaml").write_text(yaml.safe_dump(meta), encoding="utf-8")
    config = tmp_path / "config"
    config.mkdir(exist_ok=True)
    seg = {"placeholder": False, "power_return_gap_pins": gap}
    (config / "segregation.json").write_text(json.dumps(seg), encoding="utf-8")
    return run_drc(load_harness(path, config_dir=config))


def found(report: DrcReport) -> dict[str, str]:
    return {f.target: f.message for f in report.findings if f.rule_id == RULE}


def notes(report: DrcReport) -> list[str]:
    return [n.reason for n in report.not_checked if n.rule_id == RULE]


def test_neighbours_across_two_rows_are_found_with_rows(tmp_path: Path) -> None:
    r = faced(tmp_path, {"1": "PWR", "12": "RTN"}, "1:11 / 12:21")
    assert found(r) == {
        "J1:1+J1:12": "J1: PWR (pin 1) and RTN (pin 12) are neighbours on the face of the "
        "connector (rows 1 and 2), with no unassigned contact between them"
    }
    assert notes(r) == []


def test_without_rows_the_rule_reads_the_pin_list_and_says_what_it_did_not_check(
    tmp_path: Path,
) -> None:
    r = faced(tmp_path, {"1": "PWR", "12": "RTN"}, None)
    assert found(r) == {}  # ten free contacts between them in the list
    assert notes(r) == [
        "Neighbours across the rows of the face of J1 were not checked: the sidecar gives no rows "
        "of the face (connectors.<connector>.rows), so only the order of the pin list was used"
    ]
    r = faced(tmp_path, {"11": "PWR", "12": "RTN"}, None)
    assert found(r) == {
        "J1:11+J1:12": "J1: PWR (pin 11) and RTN (pin 12) have 0 unassigned contact(s) between "
        "them, fewer than the 1 required"
    }


def test_far_apart_on_the_face_passes_although_next_in_the_list(tmp_path: Path) -> None:
    r = faced(tmp_path, {"11": "PWR", "12": "RTN"}, "1:11 / 12:21")
    assert found(r) == {} and notes(r) == []
    assert r.status(RULE) == "pass"


def test_the_gap_is_counted_along_a_row_of_the_face(tmp_path: Path) -> None:
    r = faced(tmp_path, {"1": "PWR", "3": "RTN"}, "1:11 / 12:21", gap=2)
    assert found(r) == {
        "J1:1+J1:3": "J1: PWR (pin 1) and RTN (pin 3) have 1 unassigned contact(s) between them "
        "along row 1 of the face, fewer than the 2 required"
    }
    r = faced(tmp_path, {"1": "PWR", "3": "RTN"}, "1 3 5 / 2 4", pins=5, used=("2",), gap=1)
    assert list(found(r)) == ["J1:1+J1:3"]  # neighbours in row 1 of the face


def test_a_ring_is_closed_and_two_rings_are_not_checked(tmp_path: Path) -> None:
    r = faced(tmp_path, {"1": "PWR", "6": "RTN"}, "1:6 / 7:9 (rings)", pins=9)
    assert "along ring 1 of the face" in found(r)["J1:1+J1:6"]
    r = faced(tmp_path, {"1": "PWR", "7": "RTN"}, "1:6 / 7:9 (rings)", pins=9)
    assert found(r) == {}
    assert notes(r) == [
        "J1: pins 1 and 7 are in different rings of the face; the rows do not say which contacts "
        "of two rings face each other, so these pairs were not checked"
    ]


def test_a_pin_in_no_row_is_compared_in_the_pin_list_and_noted(tmp_path: Path) -> None:
    r = faced(tmp_path, {"1": "PWR", "2": "RTN"}, "1 3 4 5 6", pins=6)
    assert list(found(r)) == ["J1:1+J1:2"]
    assert notes(r) == [
        "J1: pin(s) 2 are in no row of connectors.J1.rows; their neighbours on the face were not "
        "checked, only the order of the pin list"
    ]
