# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Export the pins of a device (roadmap R171): the rows of Pins of OBC… as `.ods`, `.csv` or
`.tsv` with a title line that names a filter, and `wires --project DIR --device OBC`. All values
are EXAMPLE data."""

from __future__ import annotations

import csv
import io
import shutil
import zipfile
from pathlib import Path
from xml.etree import ElementTree

import pytest

from hds import cli
from hds.device_pins import (
    EXPORT_COLUMNS,
    SPARE_WIRE,
    WIRED_WORD,
    device_pins_ods,
    device_pins_text,
    device_pins_title,
    read_project_pins,
    write_device_pins,
)

FLATSAT = Path(__file__).resolve().parents[1] / "src" / "hds" / "examples" / "flatsat"
TABLE = "urn:oasis:names:tc:opendocument:xmlns:table:1.0"
TEXT = "urn:oasis:names:tc:opendocument:xmlns:text:1.0"


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)
    return folder


def _files(folder: Path) -> dict[str, bytes]:
    return {
        p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()
    }


def ods_rows(data: bytes) -> tuple[str, list[list[str]]]:
    """The name of the one sheet and its rows of text."""
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        root = ElementTree.fromstring(z.read("content.xml"))
    table = next(root.iter(f"{{{TABLE}}}table"))
    rows = [
        ["".join("".join(p.itertext()) for p in c.iter(f"{{{TEXT}}}p")) for c in r]
        for r in table.iter(f"{{{TABLE}}}table-row")
    ]
    return str(table.get(f"{{{TABLE}}}name")), rows


def test_a_row_in_the_file_gives_the_harness_its_connector_and_the_state_apart() -> None:
    rows = read_project_pins(FLATSAT).of("OBC")
    j1 = [r for r in rows if r.box_connector == "J1"]
    wired = next(r for r in j1 if r.pin == "1")
    assert wired.export_cells() == (
        "J1",
        "1",
        "+28V_OBC",
        "W101.yml (Flatsat)",
        "OBC_J1",
        "W1:1",
        "PCDU_J2:1 (PCDU J2)",
        WIRED_WORD,
        "",
    )
    free = next(r for r in j1 if r.pin == "2")
    assert free.export_cells()[3:8] == ("", "", "", "", "free")
    assert len(EXPORT_COLUMNS) == len(wired.export_cells())


def test_the_title_line_names_the_filter_and_how_many_rows() -> None:
    """Human factors (R171): a filtered list handed to the unit supplier must not read as the
    whole pin-out."""
    assert device_pins_title("OBC", "flatsat", 66, 66) == "Pins of OBC (flatsat): all 66 rows"
    assert device_pins_title("OBC", "flatsat", 9, 66, " J4 ") == (
        'Pins of OBC (flatsat): 9 of 66 rows, only those with "J4" (the filter of the window)'
    )
    assert device_pins_title("OBC", "flatsat", 1, 1) == "Pins of OBC (flatsat): all 1 row"


def test_csv_and_tsv_begin_with_the_heading() -> None:
    """No title line above the heading row (R175, CHKF-10): a tool that reads the first row as
    the headings gets them; the file name and the outcome line name the filter."""
    rows = read_project_pins(FLATSAT).of("OBC")
    text = device_pins_text(rows, ",")
    lines = list(csv.reader(io.StringIO(text)))
    assert lines[0] == list(EXPORT_COLUMNS)
    assert len(lines) == 1 + len(rows)
    tsv = device_pins_text(rows[:1]).splitlines()
    assert tsv[0] == "\t".join(EXPORT_COLUMNS)


def test_the_ods_has_the_title_line_above_the_heading_and_the_same_bytes_each_time() -> None:
    rows = read_project_pins(FLATSAT).of("OBC")
    title = device_pins_title("OBC", "flatsat", 9, len(rows), "J4")
    data = device_pins_ods(rows[:9], title, "OBC")
    assert data == device_pins_ods(rows[:9], title, "OBC")
    name, cells = ods_rows(data)
    assert name == "Pins of OBC"
    assert cells[0][0] == title
    assert cells[1][: len(EXPORT_COLUMNS)] == list(EXPORT_COLUMNS)
    assert len(cells) == 2 + 9


def test_write_refuses_another_suffix(tmp_path: Path) -> None:
    rows = read_project_pins(FLATSAT).of("OBC")
    with pytest.raises(ValueError, match="ods, .csv or .tsv"):
        write_device_pins(rows, "t", "OBC", tmp_path / "pins.xlsx")
    out = write_device_pins(rows, "t", "OBC", tmp_path / "sub" / "pins.CSV")
    assert out.read_text(encoding="utf-8").startswith("Connector,Pin,")


def test_wires_device_prints_every_pin_and_writes_nothing(
    flatsat: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    before = _files(flatsat)
    assert cli.main(["wires", "--project", str(flatsat), "--device", "OBC"]) == 0
    out = capsys.readouterr()
    lines = out.out.splitlines()
    assert lines[0] == "\t".join(EXPORT_COLUMNS)
    assert len(lines) == 1 + 66
    assert out.err.startswith("OBC: 6 connectors, 66 pins: 33 wired, 33 free.")
    assert _files(flatsat) == before


def test_wires_device_export_writes_the_file(
    flatsat: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "OBC-pins.ods"
    argv = ["wires", "--project", str(flatsat), "--device", "OBC", "--export", str(out)]
    assert cli.main(argv) == 0
    said = capsys.readouterr().out
    assert f"wrote {out}" in said and "OBC: 6 connectors" in said
    name, cells = ods_rows(out.read_bytes())
    assert name == "Pins of OBC" and cells[0][0] == "Pins of OBC (flatsat): all 66 rows"


def test_wires_device_names_a_spare_wire(flatsat: Path, capsys: pytest.CaptureFixture[str]) -> None:
    meta = flatsat / "W107.meta.yaml"
    text = meta.read_text(encoding="utf-8")
    old = "    '7': {direction: in, level: LVDS, current_a: 0.004, role: signal,"
    assert old in text
    meta.write_text(text.replace(old, old.replace("role: signal", "role: spare")), "utf-8")
    assert cli.main(["wires", "--project", str(flatsat), "--device", "OBC"]) == 0
    rows = list(csv.reader(io.StringIO(capsys.readouterr().out), delimiter="\t"))
    j4 = next(r for r in rows if r[:2] == ["J4", "7"])
    assert j4[7] == SPARE_WIRE and j4[3] == "W107.yml (Flatsat)"


def test_wires_device_says_which_devices_the_folder_knows(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert cli.main(["wires", "--project", str(FLATSAT), "--device", "nope"]) == 2
    err = capsys.readouterr().err
    assert "knows no device 'nope'" in err and "OBC" in err


@pytest.mark.parametrize(
    ("extra", "said"),
    [
        (["--export", "x.xlsx"], "writes an .ods, .csv or .tsv file"),
        (["--format", "json"], "does not go with --format"),
        (["--mate", "OBC"], "does not go with --mate"),
    ],
)
def test_wires_device_refuses_what_does_not_go_with_it(
    extra: list[str], said: str, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["wires", "--project", str(FLATSAT), "--device", "OBC", *extra]) == 2
    assert said in capsys.readouterr().err
