# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The interface import reads the current and the voltage (5.3.0, fast and easy, audit finding 3.6,
top 10 number 7).

Before, `Max current (A)` and `Voltage (V)` were "not read", so power wires imported from a table
kept a pending gauge. Now an optional column read by its heading only (never by its position)
gives the interface its `max_current_a` (`Max current (A)`, `Current`, or `Max current (mA)` in
milliamperes; a cell may name its unit, `2 A` or `500 mA`) and its `voltage_v` (`Voltage (V)`,
`28` or `28 V`). The numbers are the ones the file states, never a guess; a value that is not a
number above 0 refuses its row with the reason. A file without these headings reads as before.

Every device and number here is EXAMPLE data."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from harness_design_studio.cli.main import main
from harness_design_studio.core import templates
from harness_design_studio.core.imports import guess_mapping, heading_mapping
from harness_design_studio.core.io.loader import load_project

TABLE = """ID,Type,From,To,Max current (A),Voltage (V)
IF-010,RS-422,OBC1,PCDU1,,
IF-011,Primary power,PCDU1,OBC1,2.5,28 V
"""


def _project(tmp_path: Path) -> Path:
    folder = tmp_path / "fs"
    templates.create_project(folder, "first-steps")
    return folder


def _write(tmp_path: Path, text: str) -> Path:
    f = tmp_path / "interfaces.csv"
    f.write_text(text, encoding="utf-8")
    return f


def test_the_columns_are_found_by_their_headings_only() -> None:
    header = ["ID", "Type", "From", "To", "Max current (A)", "Voltage (V)"]
    found, missing = heading_mapping(header)
    assert found["current"] == 4 and found["voltage"] == 5 and not missing
    assert "current" not in guess_mapping(["ID", "Type", "From", "To", "Notes"])  # not by position


def test_current_and_voltage_are_read_as_written(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = _project(tmp_path)
    assert main(["import-interfaces", str(folder), str(_write(tmp_path, TABLE))]) == 0
    out = capsys.readouterr().out
    assert "is not read" not in out
    interfaces = load_project(folder).project.interfaces
    assert interfaces["IF-010"].max_current_a is None and interfaces["IF-010"].voltage_v is None
    assert interfaces["IF-011"].max_current_a == 2.5 and interfaces["IF-011"].voltage_v == 28.0


@pytest.mark.parametrize(
    ("heading", "cell"), [("Max current (mA)", "750"), ("Max current (A)", "750 mA")]
)
def test_a_current_in_milliamperes_is_listed_as_converted(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], heading: str, cell: str
) -> None:
    folder = _project(tmp_path)
    table = f"ID,Type,From,To,{heading}\nIF-011,Primary power,PCDU1,OBC1,{cell}\n"
    assert main(["import-interfaces", str(folder), str(_write(tmp_path, table)), "--json"]) == 0
    doc = json.loads(capsys.readouterr().out)
    assert load_project(folder).project.interfaces["IF-011"].max_current_a == 0.75
    converted = doc["import"]["rows_converted"]
    assert [(c["read"], c["unit"], c["stored"], c["item"]) for c in converted] == [
        ("750", "mA", "0.75 A", "IF-011")
    ]  # the number as written, without its unit, as the pinout import lists it


@pytest.mark.parametrize(
    ("current", "voltage", "reason"),
    [
        ("lots", "", "Max current: The current 'lots' is not a number of amperes"),
        ("0", "", "Max current: A current is above 0 A"),
        ("", "-5", "Voltage '-5' is not a number of volts"),
        ("", "0", "Voltage '0' must be above 0 V"),
    ],
)
def test_a_bad_value_refuses_its_row_and_changes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], current: str, voltage: str, reason: str
) -> None:
    folder = _project(tmp_path)
    table = f"ID,Type,From,To,Max current (A),Voltage (V)\nIF-011,Primary power,PCDU1,OBC1,{current},{voltage}\n"
    assert main(["import-interfaces", str(folder), str(_write(tmp_path, table))]) == 1
    assert reason in capsys.readouterr().out
    assert "IF-011" not in load_project(folder).project.interfaces


def test_a_file_without_the_columns_reads_as_before(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = _project(tmp_path)
    table = "id,type,from,to,redundancy\nIF-011,Primary power,PCDU1,OBC1,nominal\n"
    assert main(["import-interfaces", str(folder), str(_write(tmp_path, table))]) == 0
    assert load_project(folder).project.interfaces["IF-011"].max_current_a is None
