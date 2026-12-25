# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""R175 batch K1: the R174 check pass findings CHKF-01 to CHKF-03 of R167 (R-CHKF-01 to -03).

CHKF-01: the part numbers of a harness file were not judged: `mpn: 0123` reached the BOM as 83,
`pn: 1.10` as 1.1, and nothing warned. CHKF-02: the own fields of a block, an interface and a
harness were not judged: a block's Part number 0123 was listed as 83. CHKF-03: pins written 01
to 10 stopped the file with "X1:8 not found" and no word about 08, which YAML reads as a text
while 07 is the number 7. EXAMPLE data only."""

from __future__ import annotations

import shutil
from pathlib import Path

from hds.adapter import HarnessError, load_harness
from hds.blocks import FILE_NAME
from hds.cli import main
from hds.drc import run_drc
from hds.yaml_words import blocks_words, harness_words, quoted, sidecar_words

EXAMPLES = Path(__file__).resolve().parents[1] / "src" / "hds" / "examples"

PARTS = """\
connectors:
  X1: {pins: [1, 2], mpn: 0123, pn: 1.10, manufacturer: NO, notes: ON}
  X2:
    pins: [1, 2]
    additional_components:
      - {type: Backshell, mpn: 0042, qty: 1}
cables:
  W1: {wirecount: 2, gauge: 0.50, length: 1.50, length_unit: m, pn: 0777}
connections:
  - - X1: [1-2]
    - W1: [1-2]
    - X2: [1-2]
additional_bom_items:
  - {description: Label, pn: 1.20, qty: 2}
"""

ZEROS = """\
connectors:
  X1: {pins: [01, 02, 03, 04, 05, 06, 07, 08, 09, 10]}
  X2: {pins: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]}
cables:
  W1: {wirecount: 10, gauge: 0.5 mm2, length: 1, length_unit: m}
connections:
  - - X1: [1-10]
    - W1: [1-10]
    - X2: [1-10]
"""


def _write(tmp_path: Path, name: str, text: str) -> Path:
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


# ---- CHKF-01: the texts of a part ----------------------------------------------------------
def test_part_numbers_manufacturer_and_notes_of_a_harness_are_judged() -> None:
    words = {(w.place, w.written, w.read) for w in harness_words(PARTS, "P.yml")}
    assert ("X1 mpn", "0123", "83") in words
    assert ("X1 pn", "1.10", "1.1") in words
    assert ("X1 manufacturer", "NO", "false") in words
    assert ("X1 notes", "ON", "true") in words
    assert ("W1 pn", "0777", "511") in words
    assert ("X2 additional_components[0] mpn", "0042", "34") in words
    assert ("additional_bom_items[0] pn", "1.20", "1.2") in words
    # the numbers of a part are meant as numbers: never judged (1.50 m is 1.5 m)
    assert not any(w.place.endswith((" gauge", " length", " qty")) for w in harness_words(PARTS))
    assert len(words) == 7


def test_the_rule_names_the_part_number_and_the_quoted_bom_keeps_it(tmp_path: Path) -> None:
    path = _write(tmp_path, "P.yml", PARTS)
    report = run_drc(load_harness(path))
    texts = [f.message for f in report.findings if f.rule_id == "yaml-reads-as"]
    assert any("X1 mpn: 0123 is read as 83; write '0123' (in quotes)" in t for t in texts)
    words = harness_words(PARTS, "P.yml")
    fixed = _write(tmp_path, "Q.yml", quoted(PARTS, words))
    view = load_harness(fixed)
    assert harness_words(fixed.read_text(encoding="utf-8")) == ()
    assert view.yaml_data["connectors"]["X1"]["mpn"] == "0123"
    assert view.yaml_data["connectors"]["X1"]["pn"] == "1.10"
    assert view.yaml_data["connectors"]["X1"]["manufacturer"] == "NO"
    assert view.yaml_data["cables"]["W1"]["pn"] == "0777"
    assert view.yaml_data["cables"]["W1"]["length"] == 1.5  # untouched
    assert main(["export", str(fixed)]) == 0
    bom = (tmp_path / "Q.bom.tsv").read_text(encoding="utf-8")
    assert "0123" in bom and "1.10" in bom and "0777" in bom


def test_a_part_number_is_not_named_in_the_hint_of_a_wireviz_error(tmp_path: Path) -> None:
    text = PARTS.replace("X1: [1-2]", "X1: [1-3]")
    path = _write(tmp_path, "E.yml", text)
    try:
        load_harness(path)
    except HarnessError as exc:
        assert "mpn" not in str(exc) and "0123" not in str(exc)
    else:  # pragma: no cover - the file must not open
        raise AssertionError("X1:3 does not exist")


# ---- CHKF-02: own fields -------------------------------------------------------------------
def test_own_fields_of_blocks_and_interfaces_are_judged_but_not_number_fields() -> None:
    text = """\
format: 1
blocks:
  OBC: {type: obc, fields: {Part number: 0123, Revision: 1.10, Power: 5.50}}
  PCDU: {type: pcdu}
interfaces:
- {id: IF-1, from: PCDU, to: OBC, type: power, fields: {Cable: 0777, Power: 1.10}}
"""

    def numbers(kind: str, key: str) -> set[str]:
        return {"Power"}

    words = {(w.place, w.written) for w in blocks_words(text, numbers=numbers)}
    assert words == {
        ("blocks.OBC.fields.Part number", "0123"),
        ("blocks.OBC.fields.Revision", "1.10"),
        ("interfaces[0].fields.Cable", "0777"),
    }
    # with no types known, a field is judged as a text
    assert ("blocks.OBC.fields.Power", "5.50") in {(w.place, w.written) for w in blocks_words(text)}


def test_blocks_check_warns_about_a_part_number_and_not_about_power(
    tmp_path: Path, capsys: object
) -> None:
    folder = tmp_path / "fs"
    shutil.copytree(EXAMPLES / "flatsat", folder)
    path = folder / FILE_NAME
    text = path.read_text(encoding="utf-8")
    old = "fields: {Part number: FS-OBC-EM, Supplier: Example Avionics SAS (EXAMPLE), Power: 5.5}"
    assert old in text
    path.write_text(text.replace(old, "fields: {Part number: 0123, Power: 5.50}"), "utf-8")
    main(["blocks", "check", str(folder)])
    out = capsys.readouterr().out  # type: ignore[attr-defined]
    assert "blocks.OBC.fields.Part number: 0123 is read as 83" in out
    assert "Power: 5.50" not in out  # a field of the kind number in the flatsat types


def test_harness_fields_are_judged_except_number_kinds() -> None:
    text = """\
harness:
  fields: {Serial number: 0123, Mass measured: 412.50}
connectors:
  X1: {part_id: 0123}
"""
    places = {w.place for w in sidecar_words(text)}
    assert places == {
        "harness.fields.Serial number",
        "harness.fields.Mass measured",
        "connectors.X1.part_id",
    }
    places = {w.place for w in sidecar_words(text, numbers={"Mass measured"})}
    assert "harness.fields.Mass measured" not in places
    assert "harness.fields.Serial number" in places


# ---- CHKF-03: 08 and 09 --------------------------------------------------------------------
def test_pins_08_and_09_are_named_and_quote_them_writes_the_number(tmp_path: Path) -> None:
    words = harness_words(ZEROS, "A.yml")
    assert [w.message for w in words] == [
        "X1 pins: 08 is read as the text '08', while 07 is the number 7; write 8",
        "X1 pins: 09 is read as the text '09', while 07 is the number 7; write 9",
    ]
    path = _write(tmp_path, "A.yml", ZEROS)
    try:
        load_harness(path)
    except HarnessError as exc:
        message = str(exc)
    else:  # pragma: no cover
        raise AssertionError("X1:8 is not a pin of the file as read")
    assert "X1:8 not found" in message
    assert "08 in X1 pins as the text '08'" in message and "07 is the number 7" in message
    fixed = _write(tmp_path, "B.yml", quoted(ZEROS, words))
    load_harness(fixed)  # opens now
    assert harness_words(fixed.read_text(encoding="utf-8")) == ()


def test_a_zero_pin_of_a_connection_or_a_label_is_not_named() -> None:
    # WireViz reads 08 of a connection set as the pin 8 (expand), and a label is a text
    pins = "[01, 02, 03, 04, 05, 06, 07, 08, 09, 10]"
    text = ZEROS.replace(f"X1: {{pins: {pins}}}", "X1: {pins: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]}")
    text = text.replace("X1: [1-10]", "X1: [08, 09]").replace("W1: [1-10]", "W1: [1, 2]")
    text = text.replace("X2: [1-10]", "X2: [1, 2]")
    text = text.replace("X2: {pins:", "X2: {pinlabels: [08, 09], pins:")
    assert [w.written for w in harness_words(text) if w.read.startswith("the text")] == []


def test_a_zero_pin_key_of_the_sidecar_is_named_with_the_harness_pin() -> None:
    text = "pins:\n  X1:\n    08: {level: 28V}\n    7: {level: GND}\n"
    words = sidecar_words(text)
    assert [(w.place, w.written, w.replacement) for w in words] == [("pins.X1", "08", "8")]
