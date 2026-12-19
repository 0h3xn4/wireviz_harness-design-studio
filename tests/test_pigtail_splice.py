# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Spliced pigtail leads and colour words in the 5.3 sheets (R104 TPL-04, TPL-25; R-TPLFIX-60 to
R-TPLFIX-66): the sidecar `pigtail_splice: true` of a connector with a factory pigtail, the rule
pigtail-colour that leaves the wire colour at a spliced end free (and wire-colour that checks it
then), Apply pigtail colours that changes no wire of a spliced connector, the columns Pigtail lead
of the harness sheet (written and checked again), and colour words with the code in brackets.
All names are EXAMPLE names."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from test_ods_verify import rewrite, sub
from test_plan53 import cells_of, text

from hds.adapter import load_harness
from hds.drc import run_drc
from hds.meta import PART_FIELDS, ConnectorMeta, MetaError
from hds.ods import verify_plan, write_plan
from hds.ods.layout53 import front_sheets
from hds.pigtail import apply_pigtail, colour_text, expected, fill_wire, lead_colour
from hds.vocabulary import load_types
from hds.yaml_writer import HarnessDoc

HARNESS = """\
# EXAMPLE: two micro-Ds with factory pigtails spliced to the harness wires. Not a real design.
connectors:
  J1:
    type: Micro-D 9 EXAMPLE
    pins: [1, 2, 3, 4, 5, 6, 7, 8, 9]
  J2:
    type: Micro-D 9 EXAMPLE B
    pins: [1, 2, 3, 4, 5, 6, 7, 8, 9]
    pinlabels: [GND, '', '', '', '', '', '', '', '']
  P3:
    type: Test plug EXAMPLE
    pins: [A, B]
cables:
  W1:
    wirecount: 4
    colors: [BK, RD, GN, YE]
  W2:
    wirecount: 1
    colors: [WH]
connections:
  - - J1: [1, 2, 3, 4]
    - W1: [1, 2, 3, 4]
    - J2: [1, 2, 3, 4]
  - - P3: [A]
    - W2: [1]
    - J1: [9]
"""
SPLICED = """\
# EXAMPLE data only
connectors:
  J1: {pigtail: MIL-STD-681, pigtail_splice: true, plan_side: near}
  J2: {pigtail: EX-REV, pigtail_splice: true, plan_side: far}
  P3: {plan_side: near}
"""
NOT_SPLICED = SPLICED.replace(", pigtail_splice: true", "")
TYPES = {"colour_codes": {"EX-REV": {"colours": ["BK", "RD", "BN"], "source": "EXAMPLE"}}}


@pytest.fixture
def harness(tmp_path: Path) -> Path:
    yml = tmp_path / "W9.yml"
    yml.write_text(HARNESS, encoding="utf-8")
    (tmp_path / "W9.meta.yaml").write_text(SPLICED, encoding="utf-8")
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "types.json").write_text(json.dumps(TYPES), encoding="utf-8")
    return yml


def _sidecar(yml: Path, text: str) -> None:
    (yml.parent / "W9.meta.yaml").write_text(text, encoding="utf-8")


def _report(yml: Path):  # type: ignore[no-untyped-def]
    return run_drc(load_harness(yml, None, yml.parent / "config"))


def _hits(yml: Path, rule: str) -> list[str]:
    return [f.message for f in _report(yml).findings if f.rule_id == rule]


# ---- R-TPLFIX-60: the sidecar key --------------------------------------------------------------
def test_pigtail_splice_is_a_strict_true_or_false_of_the_connector() -> None:
    rec = ConnectorMeta.read("connectors.J1", {"pigtail": "MIL-STD-681", "pigtail_splice": True})
    assert rec.pigtail_splice is True
    assert rec.to_dict() == {"pigtail": "MIL-STD-681", "pigtail_splice": True}
    with pytest.raises(MetaError, match="connectors.J1.pigtail_splice"):
        ConnectorMeta.read("connectors.J1", {"pigtail_splice": "yes"})
    # the splice is how this harness is built, not a field of the part
    assert "pigtail_splice" not in PART_FIELDS


# ---- R-TPLFIX-61: the rule pigtail-colour ------------------------------------------------------
def test_a_spliced_end_leaves_the_wire_colour_free(harness: Path) -> None:
    _sidecar(harness, NOT_SPLICED)
    assert len(_hits(harness, "pigtail-colour")) == 4  # every wire: no colour fits both codes
    _sidecar(harness, SPLICED)
    assert _hits(harness, "pigtail-colour") == []
    assert [n.reason for n in _report(harness).not_checked if n.rule_id == "pigtail-colour"] == [
        "The colour of the lead on J2:4 is not in the pigtail colour code EX-REV (the code gives "
        "pins 1 to 3 only): the plan reads to fill in for it"
    ]


def test_only_the_end_that_is_not_spliced_is_compared(harness: Path) -> None:
    _sidecar(harness, SPLICED.replace("EX-REV, pigtail_splice: true", "EX-REV"))
    assert _hits(harness, "pigtail-colour") == [
        "W1:3 on J2:3 is GN; the pigtail colour code EX-REV gives pin 3 the colour BN (Brown)",
    ]


def test_a_splice_without_a_pigtail_code_is_a_finding(harness: Path) -> None:
    _sidecar(harness, "connectors:\n  P3: {pigtail_splice: true}\n")
    assert _hits(harness, "pigtail-colour") == [
        "P3: pigtail_splice is set but the connector has no pigtail colour code (sidecar "
        "pigtail): the plan cannot print the colours of its leads"
    ]


def test_wire_colour_checks_the_harness_wire_at_a_spliced_end(harness: Path) -> None:
    colours = {"placeholder": False, "signal_colours": {"GND": ["GY"]}}
    (harness.parent / "config" / "colours.json").write_text(json.dumps(colours), encoding="utf-8")
    _sidecar(harness, NOT_SPLICED)
    assert _hits(harness, "wire-colour") == []  # a factory lead: pigtail-colour checks it
    _sidecar(harness, SPLICED)
    assert _hits(harness, "wire-colour") == [
        "W1:1 (signal GND at J2:1) is BK; colours.json allows GY for GND"
    ]


# ---- R-TPLFIX-62: fill and apply ---------------------------------------------------------------
def test_new_wires_and_apply_keep_the_colours_of_a_spliced_connector(harness: Path) -> None:
    doc = HarnessDoc.load(harness)
    types = load_types(harness.parent / "config")
    assert expected(types, doc.meta, "J1", "7") is None  # the wire colour is free
    assert lead_colour(types, doc.meta, "J1", "7") == "BU"  # the lead keeps its colour
    cable, wire = doc.add_wire(("J1", "7"), ("P3", "B"))
    assert fill_wire(doc, types, cable, wire) is None
    before = doc.to_yaml()
    done = apply_pigtail(doc, types, "J1")
    assert done.spliced and done.changed == () and doc.to_yaml() == before


# ---- R-TPLFIX-63, R-TPLFIX-64: the columns Pigtail lead of the harness sheet --------------------
def test_the_harness_sheet_prints_each_lead_colour_next_to_the_wire_colour(
    harness: Path, tmp_path: Path
) -> None:
    view = load_harness(harness, None, harness.parent / "config")
    out = write_plan(view, tmp_path / "W9.ods")
    assert verify_plan(out, view) == []
    c = cells_of(out.read_bytes(), "W9")
    assert [text(c, f"{x}28") for x in "KLM"] == ["Color", "Pigtail lead", "Cable / Type"]
    assert [text(c, f"{x}28") for x in "WXY"] == [
        "Color",
        "Pigtail lead",
        "Direction (device view)",
    ]
    # pin 2: the harness wire is red, the lead of J1 brown (MIL-STD-681), of J2 red (EX-REV)
    assert [text(c, f"{x}30") for x in "HKLWX"] == [
        "2", "Red (RD)", "Brown (BN)", "Red (RD)", "Red (RD)",
    ]  # fmt: skip
    assert text(c, "X32") == "to fill in"  # EX-REV has no pin 4
    assert text(c, "L50") == "J1.9: Grey (GY)"  # a further wire names its spliced end
    # the columns after them moved, with the references to them and the search box
    assert c["V29"] == ("to fill in", "[.M29]")
    assert text(c, "N3") == "#" and text(c, "M3") == ""
    notes = next(s for s, _o in front_sheets(view) if s.name == "Notes")
    lines = [str(row[1].value) for row in notes.rows if len(row) > 1 and row[1] is not None]
    assert any(line.startswith("Pigtail lead: the colour of the factory lead") for line in lines)
    assert any("N3 (Shielding)" in line for line in lines)


def test_without_a_splice_the_harness_sheet_keeps_its_columns(
    harness: Path, tmp_path: Path
) -> None:
    _sidecar(harness, NOT_SPLICED)
    view = load_harness(harness, None, harness.parent / "config")
    out = write_plan(view, tmp_path / "W9.ods")
    assert verify_plan(out, view) == []
    c = cells_of(out.read_bytes(), "W9")
    assert [text(c, f"{x}28") for x in "KLM"] == ["Color", "Cable / Type", "Shielding / (Grouping)"]
    assert "Pigtail lead" not in {v for v, _f in c.values()}
    assert text(c, "M3") == "#"


def test_the_check_of_the_plan_finds_a_wrong_lead_colour(harness: Path, tmp_path: Path) -> None:
    view = load_harness(harness, None, harness.parent / "config")
    out = write_plan(view, tmp_path / "W9.ods")
    rewrite(out, "content.xml", sub(r">Brown \(BN\)<", ">Red (RD)<"))
    assert any("W9 L30" in p for p in verify_plan(out, view))


# ---- R-TPLFIX-65: colour words with the code in brackets ---------------------------------------
@pytest.mark.parametrize(
    ("code", "shown"),
    [("RD", "Red (RD)"), ("WHBK", "White/Black (WHBK)"), ("GNYE", "Green/Yellow (GNYE)"),
     ("#ff0000", "#ff0000"), ("XX", "XX"), ("RDX", "RDX"), (None, ""), ("", "")],
)  # fmt: skip
def test_a_colour_is_written_in_words_with_its_code(code: str | None, shown: str) -> None:
    assert colour_text(code) == shown


def test_the_5_3_sheets_write_colour_words(harness: Path, tmp_path: Path) -> None:
    _sidecar(harness, NOT_SPLICED)
    view = load_harness(harness, None, harness.parent / "config")
    out = write_plan(view, tmp_path / "W9.ods")
    c = cells_of(out.read_bytes(), "W9")
    assert text(c, "P16") == "Black (BK), Green (GN), Red (RD), Yellow (YE)"  # used Cable Types
    row = next(int(a[1:]) for a, (v, _f) in c.items() if a.startswith("H") and v == "Further wires")
    assert text(c, f"K{row + 2}") == "White (WH)"
    assert all(not re.fullmatch(r"[A-Z]{2}", v) for v, _f in c.values() if v != "#")
