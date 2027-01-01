# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Validation part 1 of 6.45.0, findings VAL1-01 to VAL1-14 (R-VAL1-01 to R-VAL1-14): rule logic,
standard values and references, checked against established references
(/validation/FINDINGS-part1.md of the project).

- VAL1-01: the 3 A of the profile mil-dtl-83513 named the MIL specification, which gives no
  contact rating; it names the maker's catalogue page now.
- VAL1-02: text-not-drawable passed a link in a pin label or wire label, which upstream WireViz
  draws as written and Graphviz stops on.
- VAL1-03: a connector or cable named 12, 1:20 or ON stopped with a raw Python error.
- VAL1-04: voltage-drop and bundle-current were always `not_checked` for their method notes.
- VAL1-05: the shipped MIL-STD-681 code is Table I in order; MIL-DTL-83513/3 note 5 repeats
  every 10 pins: a second shipped code.
- VAL1-06: wire-signal-mismatch read CLK+ and CLKP as two lines.
- VAL1-07 to VAL1-10, VAL1-13: editions and clauses of the references.
- VAL1-11: the mass budget did not convert in and ft; voltage-drop did.
- VAL1-12: a waiver with a misspelt rule ID only said "matches no finding".
- VAL1-14: one overloaded wire gave two errors.

Each test fails before the fix. All values are EXAMPLE data."""

from __future__ import annotations

import io
import json
from contextlib import redirect_stderr
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
import yaml
from test_drc_currents import drop
from test_drc_standard import BUNDLE
from test_drc_support import check, hits, pins, reviewed, skipped

from hds.adapter import HarnessError, load_harness, load_harness_text, view_of
from hds.budget import MM_PER_UNIT, cable_mm
from hds.config import PROFILE_SETTINGS, write_profile
from hds.drawn_texts import text_problems
from hds.drc import run_drc
from hds.drc.numbers import METRES
from hds.signal_names import relation
from hds.vocabulary import MIL_DTL_83513_3, MIL_STD_681, SHIPPED_COLOUR_CODES, Types
from wireviz import wireviz

ROOT = Path(__file__).resolve().parents[1]
RULES_MD = ROOT / "docs" / "ECSS_RULES.md"
Q = "ECSS-Q-ST-30-11_"


def _draws(data: dict[str, Any]) -> bool:
    """Whether upstream WireViz draws `data` (an SVG through Graphviz `dot`)."""
    try:
        with redirect_stderr(io.StringIO()):
            wireviz.parse(data, return_types="svg")
    except Exception:
        return False
    return True


def _harness(x1: dict[str, Any] | None = None, w1: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "connectors": {"X1": {"pincount": 1, **(x1 or {})}, "X2": {"pincount": 1}},
        "cables": {"W1": {"wirecount": 1, **(w1 or {})}},
        "connections": [[{"X1": [1]}, {"W1": [1]}, {"X2": [1]}]],
    }


LINK = '<a href="https://example.com">PWR</a>'


# ---- VAL1-01 -----------------------------------------------------------------------------------


def test_the_micro_d_rating_names_the_maker_not_the_specification(tmp_path: Path) -> None:
    [setting] = PROFILE_SETTINGS["mil-dtl-83513"]
    assert setting.value == {"match": ["M83513/*"], "ratings": {"contact_current_a": 3}}
    assert setting.source.startswith("Glenair, Inc., Micro-D Performance Specifications")
    assert "Rev. 12.07.20" in setting.source and "3.1.5" in setting.source
    assert "gives no contact current rating" in setting.source
    assert "-55 degC to +150 degC" in setting.note and "EIA-364-70" in setting.note
    write_profile(tmp_path, "mil-dtl-83513")
    parts = json.loads((tmp_path / "parts.json").read_text(encoding="utf-8"))
    assert "Glenair" in json.dumps(parts["_sources"])


# ---- VAL1-02 -----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("x1", "w1", "field"),
    [
        ({"pinlabels": [LINK]}, None, "pinlabels 1"),
        (None, {"wirelabels": [LINK]}, "wirelabels 1"),
        ({"pins": [LINK], "pincount": None}, None, "pins 1"),
    ],
)
def test_a_link_where_wireviz_keeps_it_is_a_finding(
    x1: dict[str, Any] | None, w1: dict[str, Any] | None, field: str
) -> None:
    data = _harness(x1, w1)
    if x1 and "pins" in x1:
        data["connectors"]["X1"].pop("pincount")
        data["connections"] = [[{"X1": [LINK]}, {"W1": [1]}, {"X2": [1]}]]
    assert not _draws(data)  # upstream WireViz with Graphviz stops on it
    [p] = text_problems(data)
    assert p.field == field and p.char == "<" and p.link
    assert "link" in p.message() and "plain text" in p.message()


@pytest.mark.parametrize(
    "x1", [{"manufacturer": LINK}, {"notes": LINK}, {"type": LINK}, {"mpn": LINK}]
)
def test_a_link_that_wireviz_takes_out_is_still_no_finding(x1: dict[str, Any]) -> None:
    data = _harness(x1)
    assert _draws(data)
    assert text_problems(data) == []


def test_check_reports_a_link_in_a_pin_label() -> None:
    report = run_drc(view_of(_harness({"pinlabels": [LINK]})))
    [f] = [f for f in report.findings if f.rule_id == "text-not-drawable"]
    assert f.target == "X1" and "pinlabels 1" in f.message


# ---- VAL1-03 -----------------------------------------------------------------------------------

NUMBER_CABLE = """\
connectors:
  X1:
    pincount: 2
  X2:
    pincount: 2
cables:
  12:
    wirecount: 2
connections:
  - - X1: [1, 2]
    - 12: [1, 2]
    - X2: [1, 2]
"""


@pytest.mark.parametrize(
    ("old", "new", "read", "line"),
    [
        ("12", "12", "the number 12", 7),
        ("12", "1:20", "the number 80", 7),
        ("X1", "ON", "true", 2),
        ("X1", "NO", "false", 2),
    ],
)
def test_a_name_read_as_no_text_gets_the_yaml_reads_as_message(
    tmp_path: Path, old: str, new: str, read: str, line: int
) -> None:
    text = NUMBER_CABLE.replace(f"  {old}:", f"  {new}:").replace(f"- {old}:", f"- {new}:")
    path = tmp_path / "h.yml"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(HarnessError) as exc:
        load_harness(path)
    said = str(exc.value)
    assert "is not iterable" not in said
    assert f"h.yml, line {line}, column 3:" in said
    assert f"{new}: YAML reads this name as {read}, not as a text" in said
    assert f"write the name in quotes ('{new}')" in said and "(yaml-reads-as)" in said
    with pytest.raises(HarnessError, match="yaml-reads-as"):
        load_harness_text(text, label="h.yml")


def test_a_name_quoted_in_one_place_only_is_named_where_it_is_not(tmp_path: Path) -> None:
    path = tmp_path / "h.yml"
    path.write_text(NUMBER_CABLE.replace("  12:", "  '12':"), encoding="utf-8")
    with pytest.raises(HarnessError) as exc:
        load_harness(path)
    assert "line 11, column 7: The connection set names 12" in str(exc.value)
    path.write_text(NUMBER_CABLE.replace("12:", "'12':"), encoding="utf-8")
    assert "12" in load_harness(path).harness.cables


def test_a_name_read_as_a_number_in_memory_is_named_too() -> None:
    data = _harness()
    data["cables"] = {12: {"wirecount": 1}}
    data["connections"] = [[{"X1": [1]}, {12: [1]}, {"X2": [1]}]]
    with pytest.raises(HarnessError, match=r"Cable 12: YAML read this name as 12, not as a text"):
        view_of(data)


# ---- VAL1-04 -----------------------------------------------------------------------------------


def test_a_passing_drop_is_a_pass_with_a_note_in_every_output(tmp_path: Path) -> None:
    r = drop(tmp_path, 1)
    assert r.status("voltage-drop") == "pass" and skipped(r, "voltage-drop") == []
    [note] = r.notes
    assert note.rule_id == "voltage-drop" and "carries the current back" in note.text
    text = r.to_text()
    assert "Notes on the method" in text and "judged alone" in text.split("Notes on the method")[1]
    d = r.to_dict()
    assert d["notes"] == [note.to_dict()] and d["counts"]["not_checked"] == len(r.not_checked)


def test_a_missing_value_stays_not_checked_beside_the_note(tmp_path: Path) -> None:
    lead = {
        "connectors": {"J1": {"pins": [1, 2]}, "J2": {"pins": [1, 2]}},
        "cables": {"W1": {"wirecount": 2, "length": 3, "length_unit": "m"}},
        "connections": [[{"J1": [1, 2]}, {"W1": [1, 2]}, {"J2": [1, 2]}]],
    }
    meta = {"pins": {"J1": {"1": {"current_a": 0.1}}}, "wires": {"W1": {"2": {"part_id": "X"}}}}
    r = drop(tmp_path, 1, harness=lead, meta=meta)
    assert r.status("voltage-drop") == "not_checked"
    assert any("W1:1" in s for s in skipped(r, "voltage-drop"))
    assert [n.rule_id for n in r.notes] == ["voltage-drop"]


def test_a_report_without_notes_keeps_the_keys_of_before(tmp_path: Path) -> None:
    r = check(tmp_path)
    assert r.notes == [] and "notes" not in r.to_dict()
    assert "Notes on the method" not in r.to_text()


def test_the_plan_review_sheet_lists_the_notes_and_passes_its_check(tmp_path: Path) -> None:
    from hds.ods import verify_plan, write_plan
    from hds.ods.plan.workbook import review_body

    r = drop(tmp_path, 1)
    view = load_harness(tmp_path / "lead.yml", tmp_path / "lead.meta.yaml", tmp_path / "config")
    rows = [tuple(c.value for c in row) for row in review_body(view, r, [])]
    assert ("note on the method", "", "voltage-drop", "", r.notes[0].text) in rows
    out = tmp_path / "plan.ods"
    write_plan(view, out)
    assert verify_plan(out, view) == []


# ---- VAL1-05 -----------------------------------------------------------------------------------


def test_the_note_5_code_repeats_every_ten_pins() -> None:
    # MIL-DTL-83513/3K w/Amendment 1, note 5: cavity number minus 1 (the examples of the note)
    examples = {4: "OG", 9: "GY", 21: "BK", 31: "BK", 77: "BU", 100: "WH", 11: "BK"}
    code = Types().colour_code("MIL-DTL-83513/3")
    assert code is not None and code.shipped and len(code.colours) == 100
    assert {pin: code.colour(pin) for pin in examples} == examples
    assert code.colours == MIL_DTL_83513_3 and "note 5" in code.source


def test_the_table_i_code_is_kept_for_the_files_that_use_it_and_says_what_it_is() -> None:
    code = Types().colour_code("MIL-STD-681")
    assert code is not None and code.colours == MIL_STD_681
    assert code.colour(11) == "WHBK" and code.colours[:10] == MIL_DTL_83513_3[:10]
    assert "Table I order" in code.name and "no repeat" in code.name
    assert "MIL-DTL-83513/3" in code.source
    assert [c.key for c in SHIPPED_COLOUR_CODES] == ["MIL-STD-681", "MIL-DTL-83513/3"]


def test_a_blank_project_offers_both_codes() -> None:
    assert Types().offered_colour_codes() == ("MIL-STD-681", "MIL-DTL-83513/3")


def test_a_black_lead_on_pin_11_passes_with_the_note_5_code(tmp_path: Path) -> None:
    yml = """\
connectors:
  J1: {pincount: 11}
  J2: {pincount: 11}
cables:
  W1: {wirecount: 1, colors: [BK]}
connections:
  - - J1: [11]
    - W1: [1]
    - J2: [11]
"""
    from test_drc_support import check_text

    def warned(code: str) -> list[str]:
        r = check_text(tmp_path, yml, meta={"connectors": {"J1": {"pigtail": code}}})
        return [f.target for f in r.findings if f.rule_id == "pigtail-colour"]

    assert warned("MIL-STD-681") == ["W1:1"]
    assert warned("MIL-DTL-83513/3") == []


# ---- VAL1-06 -----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("a", "b", "rel"),
    [
        ("CLK+", "CLKP", "equal"),
        ("DATA+", "DATAP", "equal"),
        ("DATA-", "DATAN", "equal"),
        ("CLKP", "CLK_P", "equal"),
        ("TX+", "RXP", "counterpart"),
        # a real crossed pair never passes
        ("CLK+", "CLKN", ""),
        ("CLKN", "CLK+", ""),
        ("CLKP", "CLKN", ""),
        ("CLK-", "CLKP", ""),
        ("DATA+", "DATA_N", ""),
    ],
)
def test_an_ending_glued_to_the_name_is_read_as_the_ending(a: str, b: str, rel: str) -> None:
    assert relation(a, b) == rel
    assert relation(b, a) == rel


def test_wire_signal_mismatch_passes_clk_plus_and_clkp_and_keeps_a_crossed_pair(
    tmp_path: Path,
) -> None:
    from test_drc_support import check_text

    def mismatch(a: str, b: str) -> list[str]:
        data = _harness()
        data["connectors"]["X1"]["pinlabels"] = [a]
        data["connectors"]["X2"]["pinlabels"] = [b]
        r = check_text(tmp_path, yaml.safe_dump(data, sort_keys=False))
        return [f.target for f in hits(r, "wire-signal-mismatch")]

    assert mismatch("CLK+", "CLKP") == []
    assert mismatch("CLK+", "CLKN") != []


# ---- VAL1-07 to VAL1-10, VAL1-13 -----------------------------------------------------------------


def test_the_references_name_the_editions_and_clauses_that_hold_them() -> None:
    from hds.drc import ANALYSES

    doc = RULES_MD.read_text(encoding="utf-8")
    assert "NASA-STD-8739.4A with Change 2" not in doc
    assert "ECSS-Q-ST-30-11C Rev.2" in doc and "ECSS-E-ST-20-07C Rev.2" in doc
    by_rule = {a.rule_id: a for a in ANALYSES}
    assert "6.32.4 c, 6.32.6 a" in by_rule["thermal-analysis"].reason
    assert "6.32.4 b" not in by_rule["thermal-analysis"].reason
    separation = by_rule["bundle-separation"]
    assert "4.2.12.2 a" in separation.reason and "4.2.13.2 a" not in separation.reason
    assert "ECSS-E-ST-20-07_0080033" in separation.requirement
    assert "serves ECSS-Q-ST-30-11_0140054 only in part" in doc
    assert "lists the nets through it as not checked" in doc
    nasa = {s.key: s for s in PROFILE_SETTINGS["nasa-std-8739.4a"]}
    assert all("with Change 4" in s.source for s in nasa.values())


# ---- VAL1-11 -----------------------------------------------------------------------------------


def test_the_budget_and_voltage_drop_read_the_same_units() -> None:
    assert set(MM_PER_UNIT) == set(METRES)
    assert all(MM_PER_UNIT[u] == METRES[u] * 1000 for u in METRES)


@pytest.mark.parametrize(("length", "unit", "mm"), [(10, "in", "254"), (2, "ft", "609.6")])
def test_a_cable_in_inches_or_feet_has_a_length_in_the_budget(
    length: int, unit: str, mm: str
) -> None:
    data = _harness(w1={"length": length, "length_unit": unit})
    [cable] = view_of(data).cables()
    assert cable_mm(cable) == Decimal(mm)


# ---- VAL1-12 -----------------------------------------------------------------------------------


def test_a_waiver_with_a_misspelt_rule_id_says_no_rule_has_it(tmp_path: Path) -> None:
    meta = {"waivers": [{"rule_id": "lenght-missing", "target": "W1", "reason": "EXAMPLE"}]}
    r = check(tmp_path, meta=meta)
    [w] = r.ignored_waivers
    assert w.why.startswith("no rule is called lenght-missing (did you mean length-missing?)")
    meta = {"waivers": [{"rule_id": "length-missing", "target": "NOPE", "reason": "EXAMPLE"}]}
    [w] = check(tmp_path, meta=meta).ignored_waivers
    assert w.why == "the waiver matches no finding"


# ---- VAL1-14 -----------------------------------------------------------------------------------


def test_one_overloaded_wire_gives_one_finding_with_both_references(tmp_path: Path) -> None:
    meta = pins(J1={"1": {"current_a": 5}})  # over K x ampacity
    r = check(tmp_path, meta=meta, config=reviewed(derating=BUNDLE))
    overloads = [f for f in r.findings if f.target == "W1:1" and "carries" in f.message]
    [f] = overloads
    assert f.rule_id == "current-over-wire" and f.severity == "error"
    assert f.requirement == f"{Q}0140217, {Q}0140218"
    assert "Table 6-41" in f.message and "bundle-current" in f.message
    assert r.status("current-over-wire") == "fail" and r.status("bundle-current") == "fail"


def test_without_the_k_table_current_over_wire_keeps_its_own_reference(tmp_path: Path) -> None:
    derating = {"ampacity_a_by_awg": {"20": 7.5}, "bundle_derating": 0.5}
    derating["temperature_derating"] = 1.0
    r = check(tmp_path, meta=pins(J1={"1": {"current_a": 5}}), config=reviewed(derating=derating))
    [f] = hits(r, "current-over-wire")
    assert f.requirement == f"{Q}0140217" and "bundle-current" not in f.message


def test_the_fixture_is_pure_wireviz() -> None:
    assert yaml.safe_load(NUMBER_CABLE.replace("12:", "'12':"))["cables"]["12"]
