# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""R175 batch K4: the R174 check pass findings CHKF-08 to CHKF-10 on the command line
(R-CHKF-08 to R-CHKF-10).

CHKF-08: `wires --signal +28V` said that no wire carries the signal while 5 wires carry
`+28V_*`, and printed an empty heading row. CHKF-09: `--device obc` was refused while signals
ignore case. CHKF-10: the device pins CSV and TSV started with a title line, which a tool that
reads the first row as the headings takes for the column names. EXAMPLE data only."""

from __future__ import annotations

from pathlib import Path

import pytest

from hds import cli
from hds.device_pins import EXPORT_COLUMNS, device_pins_file_name
from hds.gui.go_to import SIGNAL, Target, go_to_matches

FLATSAT = Path(__file__).resolve().parents[1] / "src" / "hds" / "examples" / "flatsat"


def test_a_name_part_says_which_signals_contain_it(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["wires", "--project", str(FLATSAT), "--signal", "+28V"]) == 1
    out = capsys.readouterr()
    assert out.out == ""  # no heading row without a row under it
    assert out.err.strip() == (
        "+28V: no wire carries exactly this signal; 5 names contain it (+28V_ADCS, +28V_CAM, "
        "+28V_OBC, +28V_RW1, …): try '+28V*' (case is ignored; * stands for any text, ? for one "
        "character)."
    )
    assert cli.main(["wires", "--project", str(FLATSAT), "--signal", "+28V*"]) == 0


def test_a_device_in_other_case_is_taken_with_a_note(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["wires", "--project", str(FLATSAT), "--device", "obc"]) == 0
    out = capsys.readouterr()
    assert "note: obc is taken as the device OBC" in out.err
    assert out.out.splitlines()[0] == "\t".join(EXPORT_COLUMNS)


def test_the_device_csv_starts_with_its_heading(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "obc.csv"
    argv = ["wires", "--project", str(FLATSAT), "--device", "OBC", "--export", str(out)]
    assert cli.main(argv) == 0
    assert out.read_text(encoding="utf-8").splitlines()[0] == ",".join(EXPORT_COLUMNS)
    capsys.readouterr()


def test_the_file_name_names_the_filter() -> None:
    assert device_pins_file_name("OBC") == "OBC-pins.ods"
    assert device_pins_file_name("OBC", "J4") == "OBC-J4-pins.ods"
    assert device_pins_file_name("OBC", " J4 / pwr ", ".csv") == "OBC-J4_pwr-pins.csv"
    assert device_pins_file_name("OBC", " ** ") == "OBC-pins.ods"


def _target(name: str, words: str) -> Target:
    return Target(SIGNAL, name, name, "W101.yml", words.casefold())


def test_go_to_reads_star_and_question_mark_as_on_the_command_line() -> None:
    rows = [
        _target("+28V_OBC", "+28V_OBC W101.yml flatsat"),
        _target("+28V_TRX", "+28V_TRX W101.yml flatsat"),
        _target("RTN_BAT", "RTN_BAT W202.yml bench"),
        _target("CAN_[H]", "CAN_[H] W103.yml"),
    ]
    assert [t.name for t in go_to_matches(rows, "+28V*")] == ["+28V_OBC", "+28V_TRX"]
    assert [t.name for t in go_to_matches(rows, "+28v_?bc")] == ["+28V_OBC"]
    assert [t.name for t in go_to_matches(rows, "*BAT bench")] == ["RTN_BAT"]
    assert [t.name for t in go_to_matches(rows, "can_[h]*")] == ["CAN_[H]"]  # [ is a letter
    assert [t.name for t in go_to_matches(rows, "+28V")] == ["+28V_OBC", "+28V_TRX"]  # a part
