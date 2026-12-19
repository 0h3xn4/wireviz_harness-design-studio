# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""R104 TPL-05 and TPL-13: a team's pin table reads as it is. Its headings (`Pinout` for the pin)
and its direction words (`PWR-IN`, `I/O`, `-`) are read through built-in defaults that the team
changes and extends in `config/naming.json` (`pin_columns`, `direction_words`); the team's word
is kept in the pin notes; a word that the table does not hold is refused with the words it
holds. `library import-device` reads such a table, with `--connector` for a table of one
connector, and says what each word became. Every name here is EXAMPLE data."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from hds.cli import main
from hds.config import ConfigError, load_config, pin_table_words, plan_edits
from hds.library import read_device_table
from hds.library.device_import import DeviceTableError
from hds.meta import DIRECTIONS
from hds.pin_words import (
    BUILT_IN_WORDS,
    DirectionWord,
    WordError,
    column_aliases,
    column_key,
    direction_words,
    note_with_word,
    read_direction,
)

# A pin table as a team keeps it on the sheet of one connector (EXAMPLE values)
TEAM_TABLE = (
    "Pinout,Function,Direction,Level,Description\n"
    "8,EX_PWR_A,PWR-IN,28V,EXAMPLE supply in\n"
    "9,EX_RTN_A,PWR-RET,0V,EXAMPLE return\n"
    "11,EX_TM,OUT,5V,EXAMPLE telemetry\n"
    "12,EX_BUS,I/O,3V3,EXAMPLE bus\n"
    "28,EX_SPARE,-,,EXAMPLE spare\n"
    "2,EX_SHLD,SHIELD,,EXAMPLE shield\n"
)


def test_the_built_in_words_give_direction_and_role() -> None:
    words = direction_words()
    assert read_direction("PWR-IN", words) == DirectionWord("PWR-IN", "in", "power")
    assert read_direction("pwr", words) == DirectionWord("pwr", None, "power")
    assert read_direction(" IO ", words) == DirectionWord("IO", "bidir")
    assert read_direction("IN-OUT", words).direction == "bidir"
    assert read_direction("SGND", words).role == "signal_ground"
    assert read_direction("-", words) == DirectionWord("-")
    assert read_direction("", words) is None
    assert read_direction("bidir", words).direction == "bidir"
    assert DIRECTIONS == ("in", "out", "bidir", "passive")  # passive: R104 TPL-14
    with pytest.raises(WordError, match=r"UP is not a direction word \(.*PWR-IN.*\)"):
        read_direction("UP", words)


def test_the_team_adds_words_and_renames_a_built_in_one() -> None:
    words = direction_words({"STBY": {"direction": "in"}, "PWR": {"direction": "out"}})
    assert read_direction("stby", words).direction == "in"
    assert read_direction("PWR", words) == DirectionWord("PWR", "out", None)
    assert "PWR" in BUILT_IN_WORDS  # the built-in table itself does not change
    assert read_direction("PWR", direction_words()).role == "power"


def test_the_team_word_is_kept_in_the_notes() -> None:
    assert note_with_word(None, "PWR-IN") == "direction word: PWR-IN"
    assert note_with_word("EXAMPLE note", "I/O") == "EXAMPLE note; direction word: I/O"
    assert note_with_word("EXAMPLE note; direction word: I/O", "PWR") == (
        "EXAMPLE note; direction word: PWR"
    )
    assert note_with_word("direction word: I/O", "in") is None  # a plain word keeps nothing
    assert note_with_word(None, "-") is None


def test_headings_read_through_the_aliases() -> None:
    keys = ("pin", "signal", "function", "direction")
    aliases = column_aliases({"Pin No.": "pin", "Name": "signal"})
    assert column_key("Pinout", keys, column_aliases()) == "pin"
    assert column_key(" FUNCTION ", keys, aliases) == "function"
    assert column_key("Pin No.", keys, aliases) == "pin"
    assert column_key("Name", keys, aliases) == "signal"
    assert column_key("Remarks", keys, aliases) is None


def _naming(config: Path, values: dict) -> None:
    config.mkdir(parents=True, exist_ok=True)
    data = {"placeholder": False, **values}
    (config / "naming.json").write_text(json.dumps(data), encoding="utf-8")


def test_naming_json_holds_the_team_words_and_headings(tmp_path: Path) -> None:
    config = tmp_path / "config"
    _naming(config, {})
    plan_edits(
        config,
        [
            ("naming.direction_words", '{"STBY": {"direction": "in", "role": "standby"}}'),
            ("naming.pin_columns", '{"Pin No": "pin"}'),
        ],
    ).write()
    words, aliases = pin_table_words(load_config(config))
    assert read_direction("STBY", words) == DirectionWord("STBY", "in", "standby")
    assert read_direction("PWR-IN", words).role == "power"  # the built-in words stay
    assert aliases["pin no"] == "pin" and aliases["pinout"] == "pin"
    for bad in ('{"X": {"direction": "up"}}', '{"X": {"colour": "RD"}}', '{" X": {}}'):
        with pytest.raises(ConfigError):
            plan_edits(config, [("naming.direction_words", bad)])


def test_a_placeholder_naming_json_gives_the_built_in_words_only(tmp_path: Path) -> None:
    config = tmp_path / "config"
    config.mkdir()
    data = {"placeholder": True, "direction_words": {"STBY": {"direction": "in"}}}
    (config / "naming.json").write_text(json.dumps(data), encoding="utf-8")
    words, _aliases = pin_table_words(load_config(config))
    with pytest.raises(WordError):
        read_direction("STBY", words)


def test_a_team_table_reads_with_its_headings_and_words(tmp_path: Path) -> None:
    path = tmp_path / "team-pins.csv"
    path.write_text(TEAM_TABLE, encoding="utf-8")
    with pytest.raises(DeviceTableError, match="column connector is missing.*--connector"):
        read_device_table(path)
    report: list[str] = []
    [j2] = read_device_table(path, connector="J2", report=report)
    pins = {p.pin: p for p in j2.pins}
    assert list(pins) == ["8", "9", "11", "12", "28", "2"]  # the order of the table
    assert (pins["8"].direction, pins["8"].role) == ("in", "power")
    assert pins["8"].function == "EX_PWR_A" and pins["8"].level == "28V"
    assert pins["8"].notes == "direction word: PWR-IN"
    assert (pins["9"].direction, pins["9"].role) == (None, "return")
    assert pins["11"].direction == "out" and pins["11"].notes is None
    assert pins["12"].direction == "bidir" and pins["12"].notes == "direction word: I/O"
    assert pins["28"].direction is None and pins["28"].notes is None
    assert pins["2"].role == "shield"
    assert "PWR-IN -> direction in, role power: 1 pin" in report
    assert "- -> nothing: 1 pin" in report
    assert not [r for r in report if r.startswith("OUT")]


def test_a_role_cell_comes_before_the_role_of_the_word(tmp_path: Path) -> None:
    path = tmp_path / "team-pins.csv"
    path.write_text("Pinout,Direction,Role\n1,PWR-IN,return\n", encoding="utf-8")
    [c] = read_device_table(path, connector="J1")
    assert (c.pins[0].direction, c.pins[0].role) == ("in", "return")


def test_the_command_imports_a_team_table(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "team-pins.csv"
    path.write_text(TEAM_TABLE.replace("SHIELD", "STBY"), encoding="utf-8")
    lib = tmp_path / "library"
    lib.mkdir()
    args = ["library", "import-device", str(path), "--name", "EXDEV", "--connector", "J2"]
    assert main([*args, "--dir", str(lib)]) != 0  # STBY is no word of the built-in table
    assert "STBY is not a direction word" in capsys.readouterr().err
    config = tmp_path / "config"
    _naming(config, {"direction_words": {"STBY": {"direction": "in"}}})
    (config / "library.json").write_text(
        json.dumps({"placeholder": False, "folder": str(lib)}), encoding="utf-8"
    )
    assert main([*args, "--config", str(config)]) == 0
    out = capsys.readouterr().out
    assert "direction word PWR-IN -> direction in, role power: 1 pin" in out
    assert "direction word STBY -> direction in: 1 pin" in out
    side = yaml.safe_load((lib / "EXDEV.meta.yaml").read_text(encoding="utf-8"))
    assert side["pins"]["J2"]["8"]["role"] == "power"
