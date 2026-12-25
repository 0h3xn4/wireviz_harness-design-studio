# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Find a signal in the whole project (roadmap R169): one row per wire of every harness of a
folder with the names it is found by, `wires --project DIR --signal NAME` (case ignored, `*` and
`?`), TSV and JSON. All values are EXAMPLE data."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from hds import cli
from hds.connection_list import load_views
from hds.signal_rows import (
    COLUMNS,
    SignalRow,
    find_signal,
    signal_json,
    signal_matches,
    signal_rows,
    signal_summary,
    signal_text,
)

FLATSAT = Path(__file__).resolve().parents[1] / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)
    return folder


def _files(folder: Path) -> dict[str, bytes]:
    return {
        p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()
    }


def _rows(folder: Path = FLATSAT) -> list[SignalRow]:
    return signal_rows(load_views(folder))


def test_every_wire_of_every_harness_is_one_row_named_by_its_pins() -> None:
    rows = _rows()
    wires = sum(len(list(v.wires())) for _n, v in load_views(FLATSAT))
    assert len(rows) == wires  # a shield with two ends counts as a wire too
    row = next(r for r in rows if (r.harness, r.wire) == ("W101.yml", "W1:1"))
    assert row.text() == "+28V_OBC · W101 (Flatsat) W1:1 · PCDU J2 1 → OBC J1 1"
    assert row.cells() == ("+28V_OBC", "W101.yml", "Flatsat", "W1:1", "PCDU J2 1", "OBC J1 1")
    assert row.items() == ("wire:W1:1",)
    assert len(COLUMNS) == len(row.cells())


def test_a_pattern_ignores_case_and_takes_star_and_question_mark() -> None:
    """Human factors (R169): a supply named in each harness on its own (`+28V_OBC`, `+28V_TRX`)
    is found in every harness by one pattern."""
    rows = _rows()
    found = find_signal(rows, "+28v*")
    assert [r.signal for r in found] == [
        "+28V_ADCS",
        "+28V_CAM",
        "+28V_OBC",
        "+28V_RW1",
        "+28V_TRX",
    ]
    assert {r.harness for r in found} == {"W101.yml", "W102.yml", "W103.yml"}
    assert [r.signal for r in find_signal(rows, "+28V_RW?")] == ["+28V_RW1"]
    assert find_signal(rows, "+28V") == []  # no pattern sign: the whole name
    assert find_signal(rows, "") == [] and find_signal(rows, "  ") == []


def test_a_bracket_is_a_letter_not_a_pattern_sign() -> None:
    row = SignalRow("D[0]", ("D[0]",), "W1.yml", None, "W1:1", "J1:1", "J2:1")
    assert signal_matches(row, "d[0]") and not signal_matches(row, "D0")
    assert signal_matches(row, "D[*")


def test_a_wire_into_a_joint_takes_the_names_of_its_net() -> None:
    """The wires behind a joint carry no pin label of their own; they are found by the name of
    the supply, so that no branch of it is missed."""
    found = find_signal(_rows(), "+sa")
    assert [r.text() for r in found] == [
        "+SA · W201 (Bench) W1:1 · SAS OUT 1 → S1",
        "+SA · W201 (Bench) W2:1 · S1 → PCDU J7 1",
        "+SA · W201 (Bench) W2:2 · S1 → PCDU J7 5",
        "SENSE_SA · W201 (Bench) W1:2 · SAS OUT 2 → S1",  # the sense line meets it at S1
    ]
    assert "SENSE_SA" in found[1].names


def test_an_end_on_an_inline_connector_is_followed_into_the_next_harness() -> None:
    found = [r for r in find_signal(_rows(), "GND") if r.harness in ("W204.yml", "W205.yml")]
    assert [r.text() for r in found] == [
        "GND · W204 (Bench) C1:5 · SCOE J1 7 → OBC J5 7 via W205.yml",
        "GND · W204 (Bench) C1:6 · SCOE J1 7 → OBC J5 8 via W205.yml",
        "GND · W205 (Bench) C1:5 · SCOE J1 7 via W204.yml → OBC J5 7",
        "GND · W205 (Bench) C1:6 · SCOE J1 7 via W204.yml → OBC J5 8",
    ]


def test_a_wire_without_any_name_is_never_found(tmp_path: Path) -> None:
    (tmp_path / "W1.yml").write_text(
        "connectors:\n  X1: {pincount: 2}\n  X2: {pincount: 2}\n"
        "cables:\n  C1: {wirecount: 1}\n"
        "connections:\n  - - X1: [1]\n    - C1: [1]\n    - X2: [1]\n",
        encoding="utf-8",
    )
    rows = _rows(tmp_path)
    assert [(r.wire, r.names, r.start, r.end) for r in rows] == [("C1:1", (), "X1:1", "X2:1")]
    assert find_signal(rows, "*") == []


def test_the_summary_names_every_harness_or_says_none_carries_it() -> None:
    found = find_signal(_rows(), "+28V*")
    assert signal_summary("+28V*", found) == "+28V*: 5 wires in 3 harnesses (W101, W102, W103)."
    assert signal_summary("NOPE", []).startswith("NOPE: no wire of the folder carries this signal")


def test_the_rows_as_tsv_and_json() -> None:
    found = find_signal(_rows(), "+28V_OBC")
    assert signal_text(found).splitlines() == [
        "\t".join(COLUMNS),
        "+28V_OBC\tW101.yml\tFlatsat\tW1:1\tPCDU J2 1\tOBC J1 1",
    ]
    data = json.loads(signal_json("+28V_OBC", found))
    assert data == {
        "signal": "+28V_OBC",
        "wires": [
            {
                "signal": "+28V_OBC",
                "names": ["+28V_OBC"],
                "harness": "W101.yml",
                "kind": "Flatsat",
                "wire": "W1:1",
                "from": "PCDU J2 1",
                "to": "OBC J1 1",
            }
        ],
    }


def test_wires_signal_prints_the_rows_and_writes_nothing(
    flatsat: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    before = _files(flatsat)
    assert cli.main(["wires", "--project", str(flatsat), "--signal", "rtn_*"]) == 0
    out = capsys.readouterr()
    lines = out.out.splitlines()
    assert lines[0] == "\t".join(COLUMNS) and len(lines) == 9
    assert "RTN_OBC\tW101.yml\tFlatsat\tW1:2\tPCDU J2 3\tOBC J1 3" in lines
    assert out.err.startswith("rtn_*: 8 wires in 6 harnesses (W101, W102, W103, W201,")
    assert _files(flatsat) == before


def test_wires_signal_json_and_the_code_when_no_wire_carries_it(
    capsys: pytest.CaptureFixture[str],
) -> None:
    argv = ["wires", "--project", str(FLATSAT), "--signal", "CAN*", "--format", "json"]
    assert cli.main(argv) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["signal"] == "CAN*" and len(data["wires"]) == 4
    assert cli.main(["wires", "--project", str(FLATSAT), "--signal", "NOPE"]) == 1
    out = capsys.readouterr()
    assert out.out == ""  # the heading row only above a row (R175, CHKF-08)
    assert "no wire of the folder carries this signal" in out.err


@pytest.mark.parametrize(
    "extra",
    [["--mate", "OBC"], ["--export", "x.tsv"], ["--device", "OBC"], ["--since", "v1"]],
)
def test_wires_signal_refuses_what_does_not_go_with_it(
    extra: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    argv = ["wires", "--project", str(FLATSAT), "--signal", "GND", *extra]
    assert cli.main(argv) == 2
    assert "does not go with" in capsys.readouterr().err


def test_signal_goes_with_project_only(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["wires", str(FLATSAT / "W101.yml"), "--signal", "GND"]) == 2
    assert "--signal goes with --project only" in capsys.readouterr().err
