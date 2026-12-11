# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Connect pins with lists and ranges (`hds.wires_io.parse_list`, `plan_links`, `add_links`,
`HarnessDoc.add_wire_at`): the parser is a pure function, the plan does not change the
document, the counts must match (or one pin on a side), and the result is pure WireViz that
upstream WireViz reads. EXAMPLE data only."""

from __future__ import annotations

import copy
import shutil
from pathlib import Path

import pytest
import yaml

from hds.wires_io import MAX_ITEMS, add_links, parse_list, parse_wire_numbers, plan_links
from hds.yaml_writer import DocError, HarnessDoc
from wireviz import wireviz


# ---- the parser ---------------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("text", "items"),
    [
        ("1,2,5", ["1", "2", "5"]),
        ("1-4", ["1", "2", "3", "4"]),
        ("24-19", ["24", "23", "22", "21", "20", "19"]),
        ("1-3,7", ["1", "2", "3", "7"]),
        ("1-3; 7 9", ["1", "2", "3", "7", "9"]),
        ("A1-A3", ["A1", "A2", "A3"]),
        ("A3-1", ["A3", "A2", "A1"]),
        ("01-03", ["01", "02", "03"]),
        ("GND, 4", ["GND", "4"]),
        ("5-5", ["5"]),
        ("", []),
        ("  ", []),
    ],
)
def test_lists_and_ranges(text: str, items: list[str]) -> None:
    assert parse_list(text) == items


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("A1-B3", "different prefixes"),
        ("1 - 3", "write it as 1-3"),  # one range rule with Add connector (AUD-09)
        ("1–3", "write it as 1-3"),
        ("1,x?", "not a name"),
        ("1-3,2", "twice"),
        (f"1-{MAX_ITEMS + 1}", "more than"),
        (f"1-{MAX_ITEMS}, X", "more than"),
    ],
)
def test_a_bad_list_is_refused_with_the_reason(text: str, message: str) -> None:
    with pytest.raises(DocError, match=message):
        parse_list(text)


def test_wire_numbers_are_whole_numbers_from_1() -> None:
    assert parse_wire_numbers("3-1, 7") == [3, 2, 1, 7]
    for text in ("A1", "0", "1, 01"):
        with pytest.raises(DocError):
            parse_wire_numbers(text)


# ---- the plan and the wires ---------------------------------------------------------------------
def _doc() -> HarnessDoc:
    d = HarnessDoc()
    d.add_connector("J1", "1-24", type="EXAMPLE plug")
    d.add_connector("J2", "1-24", type="EXAMPLE socket")
    d.add_connector("P1", "A1-A4")
    d.add_wire(("J1", "20"), ("J2", "20"), cable="C1")  # wire 1 of C1
    return d


def _ends(links: list) -> list[tuple[str, str, int, str]]:  # type: ignore[type-arg]
    return [(":".join(k.from_end), k.cable, k.wire, ":".join(k.to_end)) for k in links]


def test_the_plan_pairs_the_lists_in_order_and_changes_nothing() -> None:
    d = _doc()
    before = d.to_yaml()
    links = plan_links(d, "J1", "1-4", "", "", "J2", "24-21")
    assert _ends(links) == [
        ("J1:1", "W1", 1, "J2:24"),
        ("J1:2", "W2", 1, "J2:23"),
        ("J1:3", "W3", 1, "J2:22"),
        ("J1:4", "W4", 1, "J2:21"),
    ]
    assert all(k.new_cable for k in links)
    assert d.to_yaml() == before


def test_wires_of_a_cable_the_first_free_ones_or_the_ones_given() -> None:
    d = _doc()
    free = plan_links(d, "J1", "1-3", "C1", "", "P1", "A1-A3")
    assert [k.wire for k in free] == [2, 3, 4] and not free[0].new_cable
    given = plan_links(d, "J1", "1-3,7", "C1", "9,5,2,3", "J2", "1-4")
    assert [k.wire for k in given] == [9, 5, 2, 3]
    new = plan_links(d, "J1", "1,2", "C9", "", "J2", "1,2")
    assert [(k.cable, k.wire, k.new_cable) for k in new] == [("C9", 1, True), ("C9", 2, True)]


def test_one_pin_on_a_side_takes_all_the_wires() -> None:
    d = _doc()
    fan_in = plan_links(d, "J1", "1-3", "", "", "J2", "24")
    assert [k.to_end for k in fan_in] == [("J2", "24")] * 3
    fan_out = plan_links(d, "J1", "5", "C1", "", "J2", "5-6")
    assert [k.from_end for k in fan_out] == [("J1", "5")] * 2


@pytest.mark.parametrize(
    ("args", "message"),
    [
        (("J1", "1-3", "", "", "J2", "1-2"), "3 From pins and 2 To pins"),
        (("J1", "1,99", "", "", "J2", "1-2"), "From: J1 has no pin 99"),
        (("J1", "1", "", "", "J2", "A1"), "To: J2 has no pin A1"),
        (("J7", "1", "", "", "J2", "1"), "From: there is no connector J7"),
        (("", "1", "", "", "J2", "1"), "From: choose a connector"),
        (("J1", "", "", "", "J2", "1"), "From: type the pins"),
        (("J1", "1-2", "C1", "1,2", "J2", "1-2"), "Wire 1 of C1 is in use"),
        (("J1", "1-2", "C1", "2", "J2", "1-2"), "2 wires and 1 wire numbers"),
        (("J1", "1-2", "", "1,2", "J2", "1-2"), "need a cable"),
        (("J1", "1", "J2", "", "J2", "1"), "J2 is a connector"),
        (("J1", "1", "C 2", "", "J2", "1"), "cannot be a name"),
        (("J1", "1", "", "", "J1", "1"), "same pin"),
    ],
)
def test_the_plan_refuses_with_a_clear_message(args: tuple[str, ...], message: str) -> None:
    with pytest.raises(DocError, match=message):
        plan_links(_doc(), *args)


def test_add_links_writes_pure_wireviz_that_upstream_reads(tmp_path: Path) -> None:
    d = _doc()
    made = add_links(d, plan_links(d, "J1", "1-3", "C1", "5,2,9", "J2", "24-22"))
    made += add_links(d, plan_links(d, "J1", "10-11", "", "", "P1", "A4-A3"))
    assert made == [("C1", 5), ("C1", 2), ("C1", 9), ("W1", 1), ("W2", 1)]
    assert d.cables["C1"]["wirecount"] == 9  # the cable grows to the highest wire
    ends = {(w.cable, w.wire): (w.from_pin, w.to_connector, w.to_pin) for w in d.wires()}
    assert ends[("C1", 2)] == ("2", "J2", "23") and ends[("W2", 1)] == ("11", "P1", "A3")
    d.check()
    path = tmp_path / "connect.yml"
    d.save(path)
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert set(data) <= {"connectors", "cables", "connections", "metadata"}
    harness = wireviz.parse(copy.deepcopy(data), return_types="harness")  # upstream, no hds
    assert len(harness.cables["C1"].connections) == 4
    if shutil.which("dot"):
        wireviz.parse(path, output_formats=("svg",), output_dir=tmp_path)
        assert (tmp_path / "connect.svg").is_file()


def test_add_links_refuses_what_wireviz_refuses() -> None:
    d = HarnessDoc.from_yaml(
        "connectors:\n  J1: {pins: [1, 2, 3]}\n  J2: {pins: [1, 2, 3]}\n"
        "cables:\n  C1: {wirecount: 2, category: bundle, pn: [EX-A, EX-B]}\n"
        "connections:\n  - [{J1: [1]}, {C1: [1]}, {J2: [1]}]\n"
    )
    with pytest.raises(DocError, match="WireViz refuses cable C1"):
        add_links(d, plan_links(d, "J1", "2-3", "C1", "", "J2", "2-3"))


def test_add_wire_at_refuses_a_used_or_bad_number() -> None:
    d = _doc()
    with pytest.raises(DocError, match="in use"):
        d.add_wire_at(("J1", "1"), ("J2", "1"), "C1", 1)
    with pytest.raises(DocError, match="not a wire number"):
        d.add_wire_at(("J1", "1"), ("J2", "1"), "C1", 0)
    with pytest.raises(DocError, match="has no pin"):
        d.add_wire_at(("J1", "99"), ("J2", "1"), "C1", 2)
    assert d.add_wire_at(("J1", "1"), None, "C1", 3) == ("C1", 3)  # one end only: a stub
    assert d.cables["C1"]["wirecount"] == 3
