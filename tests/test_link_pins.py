# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Pins of a link (roadmap R202): the as-built pin table of one interface of the block diagram,
per model, with the lines of its type that no wire carries, its file and `wires --project DIR
--link IF-5`. All values are EXAMPLE data."""

from __future__ import annotations

import csv
import io
import json
import re
import shutil
import zipfile
from pathlib import Path
from xml.etree import ElementTree

import pytest

from hds import cli
from hds.block_verify import NO_WIRE_YET, OPEN, verify
from hds.connection_list import ProjectError, load_views
from hds.link_pins import (
    EXPORT_COLUMNS,
    MISSING,
    NO_LINE,
    link_export_columns,
    link_id,
    link_pins,
    link_pins_file_name,
    link_pins_ods,
    link_pins_text,
    link_pins_title,
    read_diagram,
    read_link_pins,
    write_link_pins,
)

FLATSAT = Path(__file__).resolve().parents[1] / "src" / "hds" / "examples" / "flatsat"
TABLE = "urn:oasis:names:tc:opendocument:xmlns:table:1.0"
TEXT = "urn:oasis:names:tc:opendocument:xmlns:text:1.0"
W103_WIRES = "- - PCDU_J4: [1, 3]\n  - W1: [1, 2]\n  - CAMERA_J1: [1, 3]"


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)
    return folder


def em_fm(folder: Path, fm: str | None = "short") -> Path:
    """The flatsat with PCDU and CAMERA as EM and FM units: W103 is the EM harness of IF-5,
    and W113 the FM one (`short`: only the 28 V wire, so RTN is missing; `full`: both wires;
    `unwired`: its end connectors but no wire; None: no FM harness)."""
    b = folder / "system.blocks.yaml"
    text = b.read_text(encoding="utf-8")
    for name in ("PCDU", "CAMERA"):
        text = re.sub(
            rf"(  {name}: \{{type: \w+, )models: \[Flatsat\]", r"\1models: [EM, FM]", text
        )
    b.write_text(text, encoding="utf-8")
    meta = folder / "W103.meta.yaml"
    meta.write_text(meta.read_text(encoding="utf-8").replace("kind: Flatsat", "kind: EM"), "utf-8")
    if fm is None:
        return folder
    yml = (folder / "W103.yml").read_text(encoding="utf-8")
    assert W103_WIRES in yml
    if fm == "short":
        yml = yml.replace(W103_WIRES, "- - PCDU_J4: [1]\n  - W1: [1]\n  - CAMERA_J1: [1]")
    elif fm == "unwired":
        yml = yml.replace(W103_WIRES, "- - PCDU_J4: [1]\n  - W1: [1]")
    (folder / "W113.yml").write_text(yml.replace("W103", "W113"), encoding="utf-8")
    fm_meta = meta.read_text(encoding="utf-8").replace("kind: EM", "kind: FM")
    (folder / "W113.meta.yaml").write_text(fm_meta.replace("W103", "W113"), encoding="utf-8")
    return folder


def _files(folder: Path) -> dict[str, bytes]:
    return {
        p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()
    }


def ods_rows(data: bytes) -> tuple[str, list[list[str]]]:
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        root = ElementTree.fromstring(z.read("content.xml"))
    table = next(root.iter(f"{{{TABLE}}}table"))
    rows = [
        ["".join("".join(p.itertext()) for p in c.iter(f"{{{TEXT}}}p")) for c in r]
        for r in table.iter(f"{{{TABLE}}}table-row")
    ]
    return str(table.get(f"{{{TABLE}}}name")), rows


# ---- the table ----------------------------------------------------------------------------------
def test_a_link_lists_the_box_pins_at_both_blocks_with_signal_line_harness_and_wire() -> None:
    pins = read_link_pins(FLATSAT, "IF-5")
    assert [s.model for s in pins.sections] == ["Flatsat"]
    assert [r.cells() for r in pins.rows] == [
        ("J4", "1", "+28V_CAM", NO_LINE, "J1", "1", "W103.yml (Flatsat)", "W1:1", ""),
        ("J4", "3", "RTN_CAM", "RTN", "J1", "3", "W103.yml (Flatsat)", "W1:2", ""),
    ]
    assert pins.lines == ("RTN",)
    assert pins.summary() == (
        "IF-5 (PCDU ↔ CAMERA, 28 V power camera), type power: Flatsat: 2 pin pairs, 2 wires in "
        "W103, every line of the type carried."
    )


def test_each_line_of_the_type_names_the_wire_that_carries_it_from_either_end() -> None:
    """IF-9: the ADCS end names the pins TX+, the wheel end RS422_RXA: both names are shown,
    and the line is found whichever end holds it."""
    pins = read_link_pins(FLATSAT, "IF-9")
    got = {r.from_pin: (r.signal, r.line) for r in pins.rows}
    assert got["1"] == ("TX+ / RS422_RXA", "TX+")
    assert got["3"] == ("RX+ / RS422_TXA", "RX+")
    assert {r.line for r in pins.rows} == {"TX+", "TX-", "RX+", "RX-", "GND"}


def test_a_link_over_an_inline_pair_names_every_harness_and_the_wires_at_both_ends() -> None:
    pins = read_link_pins(FLATSAT, "IF-15")
    first = pins.rows[0]
    assert first.harnesses == ("W204.yml", "W205.yml")
    assert first.wire_text() == "C1:1; W205.yml C1:1"
    assert first.line == ""  # the type umbilical lists no lines: not checked
    assert pins.summary().endswith("Lines not checked: the type umbilical lists none.")
    assert first.items() == ("wire:C1:1",)  # opens the harness at the from block


def test_a_net_through_a_splice_gives_each_pair_of_pins_and_names_the_splice() -> None:
    pins = read_link_pins(FLATSAT, "IF-12")
    pairs = [(r.from_pin, r.to_pin) for r in pins.rows]
    assert ("1", "1") in pairs and ("1", "5") in pairs
    assert all(r.notes == ("via S1",) for r in pins.rows if r.from_pin in ("1", "2"))
    assert "3 wires" in pins.summary()


def test_each_model_is_a_section_and_a_line_that_no_wire_carries_is_missing(
    flatsat: Path,
) -> None:
    pins = read_link_pins(em_fm(flatsat), "IF-5")
    by = {s.model: s for s in pins.sections}
    assert set(by) == {"EM", "FM"}
    assert [r.state for r in by["EM"].rows] == ["", ""]
    fm = by["FM"].rows
    assert [(r.from_pin, r.state, r.line) for r in fm] == [("1", "", NO_LINE), ("", MISSING, "RTN")]
    assert fm[1].harnesses == ("W113.yml",) and fm[1].kind == "FM"
    assert fm[1].sentence(pins.interface, True) == "FM: line RTN missing: no wire in W113.yml (FM)."
    assert "FM: 1 pin pair, 1 wire in W113, missing RTN" in pins.summary()
    assert [s.model for s in pins.of_model("fm").sections] == ["FM"]


def test_a_model_without_a_harness_is_open_and_a_harness_without_a_wire_says_so(
    flatsat: Path, tmp_path: Path
) -> None:
    pins = read_link_pins(em_fm(flatsat, None), "IF-5")
    fm = next(s for s in pins.sections if s.model == "FM")
    assert [(r.state, r.notes) for r in fm.rows] == [(OPEN, ("no harness builds it yet",))]
    assert "FM: open, no harness yet" in pins.summary()
    other = tmp_path / "other"
    shutil.copytree(FLATSAT, other / "flatsat")
    started = read_link_pins(em_fm(other / "flatsat", "unwired"), "IF-5")
    fm = next(s for s in started.sections if s.model == "FM")
    assert [(r.state, r.harnesses) for r in fm.rows] == [(NO_WIRE_YET, ("W113.yml",))]


def test_the_table_reads_only(flatsat: Path) -> None:
    before = _files(flatsat)
    read_link_pins(flatsat, "IF-15")
    assert _files(flatsat) == before


def test_an_unknown_link_and_a_folder_without_a_diagram_are_refused(tmp_path: Path) -> None:
    diagram = read_diagram(FLATSAT)
    views = load_views(FLATSAT)
    with pytest.raises(ProjectError, match="no link 'IF-99'"):
        link_pins(diagram, verify(diagram, views), views, "IF-99")
    assert link_id(diagram, "if-5") == "IF-5" and link_id(diagram, "IF-99") is None
    with pytest.raises(ProjectError, match="has no system.blocks.yaml"):
        read_diagram(tmp_path)


# ---- the file -----------------------------------------------------------------------------------
def test_the_csv_starts_with_the_heading_row_and_names_both_blocks_in_each_row() -> None:
    pins = read_link_pins(FLATSAT, "IF-5")
    rows = list(csv.reader(io.StringIO(link_pins_text(pins, pins.rows, ","))))
    assert tuple(rows[0]) == link_export_columns(pins.interface)
    assert rows[0][4] == "Signal (PCDU / CAMERA)"  # whose name is whose (CHKH-08)
    assert rows[1] == [
        "Flatsat", "PCDU", "J4", "1", "+28V_CAM", NO_LINE, "CAMERA", "J1", "1",
        "W103.yml (Flatsat)", "W1:1", "wired", "",
    ]  # fmt: skip


def test_the_ods_has_the_title_above_the_heading_and_the_same_bytes_each_time() -> None:
    pins = read_link_pins(FLATSAT, "IF-5")
    title = link_pins_title(pins, "flatsat", 2, 2)
    assert title == "Pins of IF-5 (PCDU ↔ CAMERA, 28 V power camera) (flatsat): all 2 rows"
    data = link_pins_ods(pins, pins.rows, title)
    assert data == link_pins_ods(pins, pins.rows, title)
    name, rows = ods_rows(data)
    assert name == "Pins of IF-5"
    assert rows[0][0] == title and tuple(rows[1][: len(EXPORT_COLUMNS)]) == link_export_columns(
        pins.interface
    )
    assert rows[2][:4] == ["Flatsat", "PCDU", "J4", "1"]


def test_a_filtered_table_says_so_in_its_title_and_file_name(tmp_path: Path) -> None:
    pins = read_link_pins(FLATSAT, "IF-5")
    rows = [r for r in pins.rows if "rtn" in r.words()]
    title = link_pins_title(pins, "flatsat", len(rows), len(pins.rows), "RTN")
    assert title.endswith(': 1 of 2 rows, only those with "RTN" (the filter of the window)')
    assert link_pins_file_name("IF-5", "RTN") == "IF-5-RTN-pins.ods"
    assert link_pins_file_name("IF:5", "", ".csv") == "IF_5-pins.csv"
    out = write_link_pins(pins, rows, title, tmp_path / "x.tsv")
    assert out.read_text(encoding="utf-8").count("\n") == 2
    with pytest.raises(ProjectError, match=r"\.ods, \.csv or \.tsv"):
        write_link_pins(pins, rows, title, tmp_path / "x.txt")


# ---- the command line ---------------------------------------------------------------------------
def test_wires_link_prints_tsv_and_the_summary(capsys: pytest.CaptureFixture[str]) -> None:
    code = cli.main(["wires", "--project", str(FLATSAT), "--link", "if-5"])
    out, err = capsys.readouterr()
    assert code == 0
    assert out.splitlines()[0].split("\t") == list(
        link_export_columns(read_link_pins(FLATSAT, "IF-5").interface)
    )
    assert len(out.splitlines()) == 3
    assert "is taken as the link IF-5" in err and "2 pin pairs" in err


def test_wires_link_json_and_one_model(flatsat: Path, capsys: pytest.CaptureFixture[str]) -> None:
    folder = em_fm(flatsat)
    code = cli.main(
        ["wires", "--project", str(folder), "--link", "IF-5", "--format", "json", "--model", "FM"]
    )
    data = json.loads(capsys.readouterr().out)
    assert code == 0
    assert data["format"] == "hds-link-pins" and data["lines"] == ["RTN"]
    assert [m["model"] for m in data["models"]] == ["FM"]
    assert data["models"][0]["state"] == "lines-missing"
    assert [r["state"] for r in data["models"][0]["rows"]] == ["wired", MISSING]


def test_wires_link_export_writes_the_file(
    flatsat: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    target = tmp_path / "out" / "IF-5-pins.ods"
    code = cli.main(["wires", "--project", str(flatsat), "--link", "IF-5", "--export", str(target)])
    out = capsys.readouterr().out
    assert code == 0 and target.is_file()
    assert f"wrote {target}" in out
    assert ods_rows(target.read_bytes())[1][0][0].endswith("(flatsat): all 2 rows")


@pytest.mark.parametrize(
    ("extra", "message"),
    [
        (["--link", "IF-99"], "no link 'IF-99'"),
        (["--link", "IF-5", "--export", "x.txt"], ".ods, .csv or .tsv"),
        (["--link", "IF-5", "--mate", "OBC"], "--link does not go with --mate"),
        (["--link", "IF-5", "--export", "x.csv", "--format", "json"], "--format goes with no"),
    ],
)
def test_wires_link_refuses_a_wrong_call(
    extra: list[str], message: str, capsys: pytest.CaptureFixture[str]
) -> None:
    code = cli.main(["wires", "--project", str(FLATSAT), *extra])
    assert code == 2
    assert message in capsys.readouterr().err


def test_wires_link_without_project_is_refused(capsys: pytest.CaptureFixture[str]) -> None:
    code = cli.main(["wires", str(FLATSAT / "W103.yml"), "--link", "IF-5"])
    assert code == 2
    assert "--link goes with --project only" in capsys.readouterr().err


# ---- R206 J4: the findings of R205 --------------------------------------------------------------
def test_a_crossed_power_and_return_pair_names_the_rule_findings(flatsat: Path) -> None:
    """CHKH-05: the CAMERA end of the two wires of IF-5 swapped read as two clean rows, "every
    line of the type carried", like the normal TX/RX name pair of a data link. Each row now
    names the rules with a finding on its wire, and the line of the model counts them."""
    yml = flatsat / "W103.yml"
    text = yml.read_text(encoding="utf-8")
    yml.write_text(text.replace("  - CAMERA_J1: [1, 3]", "  - CAMERA_J1: [3, 1]"), "utf-8")
    pins = read_link_pins(flatsat, "IF-5")
    first, second = pins.rows
    assert "power-return-short" in first.findings and "power-return-short" in second.findings
    assert any(n.startswith("Check: power-return-short") for n in first.notes)
    assert "Check: " in first.notes_text() and "Check: " in first.export_cells(pins.interface)[12]
    # the line at the from block: the +28V wire is no return because its far end names RTN
    assert (first.signal, first.line) == ("+28V_CAM / RTN_CAM", NO_LINE)
    assert (second.signal, second.line) == ("RTN_CAM / +28V_CAM", "RTN")
    summary = pins.summary()
    assert "2 rows with rule findings (see Check)" in summary, summary
    assert "power-return-short" in first.sentence(pins.interface)


def test_a_clean_link_names_no_finding(flatsat: Path) -> None:
    for iid in ("IF-5", "IF-8", "IF-12"):
        pins = read_link_pins(flatsat, iid)
        assert all(not r.findings for r in pins.rows), iid
        assert "rule findings" not in pins.summary()


def test_the_supply_wire_reads_other_not_no_line(flatsat: Path) -> None:
    """CHKH-07: `no line` on the 28 V wire of every power link read as "the wire is missing"."""
    pins = read_link_pins(flatsat, "IF-5")
    assert NO_LINE == "other" and pins.rows[0].line == "other"
    assert "+28V_CAM, not a line of the type:" in pins.rows[0].sentence(pins.interface)


def test_a_harness_that_mates_a_block_in_another_case_is_a_problem_row(flatsat: Path) -> None:
    """CHKH-09: `mates_device: camera` said "open: no harness builds it yet" and "in  (" with
    an empty list: the person started a second harness for the link."""
    meta = flatsat / "W103.meta.yaml"
    text = meta.read_text(encoding="utf-8")
    meta.write_text(text.replace("mates_device: CAMERA", "mates_device: camera"), "utf-8")
    pins = read_link_pins(flatsat, "IF-5")
    (row,) = pins.rows
    assert row.state == "problem" and row.harness == "W103.yml"
    notes = "; ".join(row.notes)
    assert "W103.yml implements IF-5" in notes and "did you mean CAMERA?" in notes
    summary = pins.summary()
    assert "in  (" not in summary and "0 wires (problem: see Check)" in summary
    assert "no harness builds it yet" not in summary


def test_an_unreadable_harness_is_named_and_the_others_listed(
    flatsat: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """CHKH-10: one unreadable harness anywhere emptied Pins of every link (code 1, no rows)."""
    with (flatsat / "W103.yml").open("a", encoding="utf-8") as f:
        f.write("connections:\n- - [\n")
    pins = read_link_pins(flatsat, "IF-1")  # W101's link: its rows are there
    assert len(pins.rows) == 2 and pins.unread and pins.unread[0].startswith("W103.yml")
    assert "Not counted, it cannot be read: W103.yml" in pins.summary()
    assert "W103.yml: W103.yml" not in pins.summary()  # the name once
    assert link_pins_title(pins, "fs", 2, 2).endswith("; not counted, cannot be read: W103.yml")
    own = read_link_pins(flatsat, "IF-5")  # W103's own link: it may build it
    assert "W103.yml cannot be" in own.rows[0].notes[0]
    code = cli.main(["wires", "--project", str(flatsat), "--link", "IF-1"])
    out, err = capsys.readouterr()
    assert code == 1 and len(out.splitlines()) == 3 and "Not counted" in err
