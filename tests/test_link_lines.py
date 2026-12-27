# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The lines that a link of an interface type must carry (roadmap R71): `lines` of an interface
type in `config/types.json`, the warning `link-line-missing` of `blocks verify` and `drc
--project`, and the command `types lines`. The lines are only compared: no wire is written."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from hds.block_verify import link_lines, verify
from hds.blocks import FILE_NAME, load_blocks
from hds.cli import main
from hds.connection_list import load_views
from hds.project_status import read_status
from hds.schema import TYPES, config_file, schemas
from hds.signal_names import BUILT_IN, carries_line, naming_of
from hds.vocabulary import (
    SHIPPED,
    TypesError,
    dump_types,
    from_dict,
    lines_from_text,
    load_types,
    with_lines,
)

FLATSAT = Path(__file__).resolve().parents[1] / "src" / "hds" / "examples" / "flatsat"
RS422 = ["TX+", "TX-", "RX+", "RX-", "GND"]


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    out = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, out)
    return out


def _set_lines(folder: Path, key: str, lines: list[str] | None) -> None:
    path = folder / "config" / "types.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    entry = data["interface_types"].setdefault(key, {})
    if lines is None:
        entry.pop("lines", None)
    else:
        entry["lines"] = lines
    path.write_text(json.dumps(data), encoding="utf-8")


def _verify(folder: Path):  # type: ignore[no-untyped-def]
    return verify(load_blocks(folder / FILE_NAME), load_views(folder))


# ---- config/types.json ----------------------------------------------------------------------


def test_an_interface_type_lists_its_lines_and_writes_them_back() -> None:
    t = from_dict({"interface_types": {"data": {"lines": RS422}, "optical": {"lines": ["FIBRE"]}}})
    assert t.interface_lines("data") == tuple(RS422)
    assert t.interface_lines("optical") == ("FIBRE",)
    assert t.interface_lines("power") == ()  # no lines: not checked
    assert SHIPPED.interface_lines("data") == ()  # no line is built in
    again = from_dict(json.loads(dump_types(t)))
    assert again.interface_lines("data") == tuple(RS422)
    assert "data" not in json.loads(dump_types(with_lines(t, "data", [])))["interface_types"]


@pytest.mark.parametrize(
    ("value", "says"),
    [
        ("TX+", "give a list of line names"),
        (["TX+", "tx+"], "has a line tx+ already"),
        (["TX+", " GND"], "lines[1]: give a name"),
        (["A,B"], "no comma"),
        ([3], "give a name as a text"),
    ],
)
def test_wrong_lines_are_refused_with_their_place(value: object, says: str) -> None:
    with pytest.raises(TypesError, match="interface_types.data.lines") as err:
        from_dict({"interface_types": {"data": {"lines": value}}})
    assert says in str(err.value)


def test_lines_typed_in_one_box_are_split_at_the_commas() -> None:
    assert lines_from_text(" TX+, TX- ,GND, ") == ("TX+", "TX-", "GND")
    assert lines_from_text("   ") == ()
    with pytest.raises(TypesError, match="already"):
        lines_from_text("GND, gnd")


def test_the_schema_of_types_json_knows_lines() -> None:
    schema = schemas()[config_file(TYPES)]
    line = schema["properties"]["interface_types"]["additionalProperties"]
    assert line["properties"]["lines"]["items"]["type"] == "string"
    assert "lines" not in schema["properties"]["block_types"]["additionalProperties"]["properties"]


# ---- the comparison ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("line", "signal"),
    [
        ("TX+", "TX+"),
        ("TX+", "tx_p"),  # an ending
        ("TX+", "TC_TX+"),  # a word in front: the name of the link
        ("RTN", "RTN_OBC"),  # a word after it: the device
        ("+28V", "+28V_ADCS"),
        ("CAN_H", "can-h"),
        ("GND", "GND"),
    ],
)
def test_a_signal_name_carries_the_line(line: str, signal: str) -> None:
    assert carries_line(line, signal)


@pytest.mark.parametrize(
    ("line", "signal"),
    [
        ("TX+", "TX-"),
        ("TX+", "RX+"),
        ("RX-", "TM_RX+"),
        ("GND", ""),
        ("", "GND"),
        ("RTN", "SENSE_RTN_X"),  # neither at the start nor at the end
    ],
)
def test_a_signal_name_does_not_carry_another_line(line: str, signal: str) -> None:
    assert not carries_line(line, signal)


def test_the_naming_of_the_project_and_its_devices_counts() -> None:
    naming = naming_of({"devices": {"RW1": {"same_endings": [["A", "P"]], "prefixes": ["RS422"]}}})
    assert not carries_line("TX+", "RS422_TXA", BUILT_IN)
    assert carries_line("TX+", "RS422_TXA", naming.at("ADCS", "RW1"))
    assert not carries_line("TX+", "RS422_TXA", naming.at("ADCS", "OBC"))


# ---- blocks verify ----------------------------------------------------------------------------


def test_the_flatsat_carries_every_line_of_its_types() -> None:
    result = _verify(FLATSAT)
    assert not [f for f in result.findings if f.code == "link-line-missing"]
    data = {p.interface.id: p for p in result.planned}
    assert data["IF-8"].lines == tuple(RS422)
    assert [c.harness for c in data["IF-8"].line_checks] == ["W105.yml"]
    assert data["IF-6"].lines == ("CAN_H", "CAN_L", "GND")
    assert data["IF-1"].lines == ("RTN",)
    assert data["IF-10"].lines == () and data["IF-10"].line_checks == ()  # spacewire: none


def test_a_missing_line_is_a_warning_that_names_the_wires_it_saw(flatsat: Path) -> None:
    """Fails before R71: a link counted as built whatever wires it carried."""
    _set_lines(flatsat, "data", [*RS422, "SYNC"])
    result = _verify(flatsat)
    found = [f for f in result.findings if f.code == "link-line-missing"]
    assert [(f.target, f.severity) for f in found] == [("IF-8", "warning"), ("IF-9", "warning")]
    assert found[0].message.startswith("RS422 TM/TC (data): no wire for SYNC in W105 (")
    assert "TC_TX+" in found[0].message and "Add the wire" in found[0].message
    assert not result.errors  # a warning, not an error
    p = result.planned_of("IF-8")
    # built without a line: not done, but counted with a problem (HF6-06)
    assert p is not None and [s.state for s in p.states] == ["lines-missing"]
    assert p.line_checks[0].missing == ("SYNC",)
    assert p.line_checks[0].found == tuple(RS422)
    data = json.loads(result.json())
    lines = next(i for i in data["interfaces"] if i["id"] == "IF-8")["lines"]
    assert lines["wanted"] == [*RS422, "SYNC"]
    assert lines["harnesses"][0]["harness"] == "W105.yml"
    assert lines["harnesses"][0]["missing"] == ["SYNC"]
    assert "lines" not in next(i for i in data["interfaces"] if i["id"] == "IF-10")


def test_a_pin_renamed_away_from_the_line_is_reported(flatsat: Path) -> None:
    """A return line forgotten in W101: the human error of the roadmap item."""
    path = flatsat / "W101.yml"
    text = path.read_text(encoding="utf-8")
    assert text.count("RTN_TRX") == 2
    path.write_text(text.replace("RTN_TRX", "SPARE_TRX"), encoding="utf-8")
    found = [f for f in _verify(flatsat).findings if f.code == "link-line-missing"]
    assert [f.target for f in found] == ["IF-2"]
    assert "no wire for RTN in W101" in found[0].message
    assert "+28V_TRX, SPARE_TRX" in found[0].message


def test_a_type_without_lines_is_not_checked(flatsat: Path) -> None:
    _set_lines(flatsat, "data", None)
    result = _verify(flatsat)
    p = result.planned_of("IF-8")
    assert p is not None and p.lines == () and p.line_checks == ()


def test_the_check_writes_nothing(flatsat: Path) -> None:
    before = {p: p.read_bytes() for p in flatsat.rglob("*") if p.is_file()}
    _set_lines(flatsat, "data", [*RS422, "SYNC"])
    types = flatsat / "config" / "types.json"
    before[types] = types.read_bytes()
    _verify(flatsat)
    main(["blocks", "verify", str(flatsat)])
    assert {p: p.read_bytes() for p in flatsat.rglob("*") if p.is_file()} == before


def test_blocks_verify_prints_the_warning_and_exits_0(
    flatsat: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _set_lines(flatsat, "can", ["CAN_H", "CAN_L", "GND", "CAN_SHIELD"])
    assert main(["blocks", "verify", str(flatsat)]) == 0
    out = capsys.readouterr().out
    assert "WARNING link-line-missing IF-6: CAN bus (can): no wire for CAN_SHIELD in W104" in out
    assert "WARNING link-line-missing IF-7:" in out


# ---- drc --project ----------------------------------------------------------------------------


def test_drc_project_lists_the_links_that_miss_a_line(flatsat: Path) -> None:
    clean = read_status(flatsat, link_lines=link_lines)
    assert clean.lines == () and "link_lines" not in clean.to_dict()
    _set_lines(flatsat, "data", [*RS422, "SYNC"])
    status = read_status(flatsat, link_lines=link_lines)
    assert [(f.harness, f.interface, f.missing) for f in status.lines] == [
        ("W105.yml", "IF-8", ("SYNC",)),
        ("W106.yml", "IF-9", ("SYNC",)),
    ]
    before = {r.file: r.warnings for r in clean.rows}
    after = {r.file: r.warnings for r in status.rows}
    assert after["W105.yml"] == (before["W105.yml"] or 0) + 1
    assert after["W101.yml"] == before["W101.yml"]
    text = status.to_text()
    assert "Link lines (warnings):" in text
    assert "W105.yml: WARNING link-line-missing IF-8: RS422 TM/TC (data): no wire for SYNC" in text
    assert "2 links miss a line." in status.summary()
    data = status.to_dict()
    assert [f["interface"] for f in data["link_lines"]] == ["IF-8", "IF-9"]
    assert status.ready == clean.ready  # not a release blocker


def test_drc_project_without_a_block_diagram_has_no_line_check(flatsat: Path) -> None:
    _set_lines(flatsat, "data", [*RS422, "SYNC"])
    (flatsat / FILE_NAME).unlink()
    assert read_status(flatsat, link_lines=link_lines).lines == ()


# ---- types lines ------------------------------------------------------------------------------


def test_types_lines_sets_lists_and_clears_the_lines(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["types", "lines", "data", "TX+, TX-, GND", str(tmp_path)]) == 0
    assert load_types(tmp_path / "config").interface_lines("data") == ("TX+", "TX-", "GND")
    capsys.readouterr()
    assert main(["types", "list", str(tmp_path)]) == 0
    out = capsys.readouterr().out  # a shipped type with lines of the project (PRW-22)
    assert "  data: data; lines TX+, TX-, GND (shipped, changed in config/types.json)" in out
    assert main(["types", "list", str(tmp_path), "--json"]) == 0
    listed = json.loads(capsys.readouterr().out)["interface_types"]
    assert next(i for i in listed if i["key"] == "data")["lines"] == ["TX+", "TX-", "GND"]
    assert main(["types", "lines", "data", "", str(tmp_path)]) == 0
    assert load_types(tmp_path / "config").interface_lines("data") == ()


def test_types_lines_refuses_an_unknown_type_and_a_line_twice(tmp_path: Path) -> None:
    assert main(["types", "lines", "nope", "A", str(tmp_path)]) == 2
    assert main(["types", "lines", "data", "A, a", str(tmp_path)]) == 2
    assert main(["types", "lines", "data", "A", str(tmp_path), "--dry-run"]) == 0
    assert not (tmp_path / "config" / "types.json").exists()
