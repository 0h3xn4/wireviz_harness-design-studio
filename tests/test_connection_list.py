# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""`harness-design-studio wires --project DIR`: the connection list of a folder of harnesses
(roadmap R5, REQ-OUT-09 and REQ-CC-09 in part). Each box pin that a harness reaches is one row
(device, box connector, pin, harness, connector, wire, far end, signal); a box pin that two
harness connectors reach is flagged. The harnesses are read through the adapter and nothing is
written next to them."""

from __future__ import annotations

import csv
import io
import shutil
import zipfile
from pathlib import Path

import pytest
import yaml

from hds import cli
from hds.connection_list import (
    COLUMNS,
    ProjectError,
    read_project,
    write_connection_list,
)
from hds.library import add_device, find_device, import_device, load_library
from hds.yaml_writer import HarnessDoc

FIX = Path(__file__).parent / "fixtures"

# W001: OBC J5 to PCDU J1, pin 3 through a splice to two pins of the PCDU.
W001 = """\
connectors:
  J1: {pins: [1, 2, 3], pinlabels: [+28V, RTN, CAN_H]}
  J2: {pins: [1, 2, 3, 4], pinlabels: [+28V, RTN, CAN_H, CAN_H2]}
  S1: {style: simple, type: Splice}
cables:
  W1: {wirecount: 2, colors: [RD, BK], wirelabels: [PWR, ""]}
  W2: {wirecount: 3, colors: [WH, WH, WH]}
connections:
  - - J1: [1, 2]
    - W1: [1, 2]
    - J2: [1, 2]
  - - J1: [3]
    - W2: [1]
    - S1: [1]
  - - S1: [1, 1]
    - W2: [2, 3]
    - J2: [3, 4]
"""
W001_META = """\
connectors:
  J1: {mates_device: OBC, mates_connector: J5}
  J2: {mates_device: PCDU, mates_connector: J1}
"""

# W002: OBC J5 again (pin 3 is claimed twice) to a camera whose connector is not named.
W002 = """\
connectors:
  P1: {pins: [3, 4]}
  P2: {pins: [1, 2]}
cables:
  C1: {wirecount: 2, colors: [GN, YE], wirelabels: [SYNC, ""]}
connections:
  - - P1: [3, 4]
    - C1: [1, 2]
    - P2: [1, 2]
"""
W002_META = """\
connectors:
  P1: {mates_device: OBC, mates_connector: J5}
  P2: {mates_device: Camera}
pins:
  P1:
    "4": {function: CAM_PWR}
"""


def write(folder: Path, name: str, yml: str, meta: str | None = None) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{name}.yml"
    path.write_text(yml, encoding="utf-8")
    if meta is not None:
        (folder / f"{name}.meta.yaml").write_text(meta, encoding="utf-8")
    return path


@pytest.fixture
def project(tmp_path: Path) -> Path:
    folder = tmp_path / "project"
    write(folder, "W001", W001, W001_META)
    write(folder, "W002", W002, W002_META)
    return folder


def table(rows: object) -> list[dict[str, str]]:
    return [dict(zip(COLUMNS, r.cells(), strict=True)) for r in rows]  # type: ignore[attr-defined]


def snapshot(folder: Path) -> dict[str, bytes]:
    return {p.name: p.read_bytes() for p in sorted(folder.iterdir()) if p.is_file()}


# ---- the rows -----------------------------------------------------------------------------------
def test_each_box_pin_that_a_harness_reaches_is_one_row(project: Path) -> None:
    result = read_project(project)
    assert result.harnesses == ("W001.yml", "W002.yml")
    got = [(r["Device"], r["Box connector"], r["Pin"], r["Harness"]) for r in table(result.rows)]
    assert got == [
        ("Camera", "", "1", "W002.yml"),
        ("Camera", "", "2", "W002.yml"),
        ("OBC", "J5", "1", "W001.yml"),
        ("OBC", "J5", "2", "W001.yml"),
        ("OBC", "J5", "3", "W001.yml"),
        ("OBC", "J5", "3", "W002.yml"),
        ("OBC", "J5", "4", "W002.yml"),
        ("PCDU", "J1", "1", "W001.yml"),
        ("PCDU", "J1", "2", "W001.yml"),
        ("PCDU", "J1", "3", "W001.yml"),
        ("PCDU", "J1", "4", "W001.yml"),
    ]


def test_a_row_gives_the_connector_wire_far_end_and_signal(project: Path) -> None:
    rows = {(r["Device"], r["Pin"], r["Harness"]): r for r in table(read_project(project).rows)}
    power = rows[("OBC", "1", "W001.yml")]
    assert power["Connector"] == "J1"
    assert power["Wire"] == "W1:1"
    assert power["Far end"] == "J2:1 (PCDU J1)"
    assert power["Signal"] == "+28V"  # the pin label
    # through the splice: the far ends are the pins of the net on the other side of it, with the
    # splice named; the wire is the one on the pin (R104 TPL-19)
    can = rows[("OBC", "3", "W001.yml")]
    assert can["Wire"] == "W2:1"
    assert can["Far end"] == "J2:3 (PCDU J1) via S1, J2:4 (PCDU J1) via S1"
    pcdu = rows[("PCDU", "4", "W001.yml")]
    assert pcdu["Far end"] == "J1:3 (OBC J5) via S1"
    # no pin label: the sidecar function of the pin, then the wire label
    assert rows[("OBC", "4", "W002.yml")]["Signal"] == "CAM_PWR"
    assert rows[("Camera", "1", "W002.yml")]["Signal"] == "SYNC"
    assert rows[("Camera", "2", "W002.yml")]["Signal"] == ""
    assert rows[("OBC", "4", "W002.yml")]["Far end"] == "P2:2 (Camera)"


def test_a_box_pin_reached_by_two_harnesses_is_flagged(project: Path) -> None:
    result = read_project(project)
    rows = {(r["Device"], r["Pin"], r["Harness"]): r for r in table(result.rows)}
    assert rows[("OBC", "3", "W001.yml")]["Also claimed by"] == "W002.yml P1"
    assert rows[("OBC", "3", "W002.yml")]["Also claimed by"] == "W001.yml J1"
    assert rows[("OBC", "1", "W001.yml")]["Also claimed by"] == ""
    assert [c.text() for c in result.claims] == [
        "OBC J5:3 is reached by W001.yml J1 and W002.yml P1"
    ]
    assert not result.ok


def test_two_connectors_of_one_harness_on_one_box_pin_are_flagged(tmp_path: Path) -> None:
    yml = """\
connectors:
  J1: {pins: [1]}
  J3: {pins: [1]}
  J2: {pins: [1, 2]}
cables:
  W1: {wirecount: 2, colors: [RD, BK]}
connections:
  - - J1: [1]
    - W1: [1]
    - J2: [1]
  - - J3: [1]
    - W1: [2]
    - J2: [2]
"""
    meta = """\
connectors:
  J1: {mates_device: OBC, mates_connector: J5}
  J3: {mates_device: OBC, mates_connector: J5}
"""
    write(tmp_path, "W009", yml, meta)
    result = read_project(tmp_path)
    assert [c.text() for c in result.claims] == [
        "OBC J5:1 is reached by W009.yml J1 and W009.yml J3"
    ]


def test_two_wires_on_one_pin_of_one_connector_are_no_claim(tmp_path: Path) -> None:
    yml = """\
connectors:
  J1: {pins: [1]}
  J2: {pins: [1, 2]}
cables:
  W1: {wirecount: 2, colors: [RD, RD]}
connections:
  - - J1: [1, 1]
    - W1: [1, 2]
    - J2: [1, 2]
"""
    write(tmp_path, "W010", yml, "connectors:\n  J1: {mates_device: PCDU, mates_connector: J2}\n")
    result = read_project(tmp_path)
    assert result.ok
    (row,) = table(result.rows)
    assert (row["Wire"], row["Far end"]) == ("W1:1, W1:2", "J2:1, J2:2")


def test_a_device_without_its_connector_name_is_listed_but_not_checked(project: Path) -> None:
    result = read_project(project)
    assert result.unchecked == ("W002.yml P2 (Camera)",)
    assert "not checked" in result.summary()


def test_a_harness_without_box_connectors_gives_no_rows(tmp_path: Path) -> None:
    shutil.copy(FIX / "bench.yml", tmp_path / "bench.yml")  # no sidecar: no mates_device
    result = read_project(tmp_path)
    assert result.harnesses == ("bench.yml",) and result.rows == () and result.ok


def test_the_connectors_that_add_device_writes_are_box_connectors(tmp_path: Path) -> None:
    lib = tmp_path / "lib"
    import_device(FIX / "devices" / "obc_example.csv", lib, "OBC")
    folder = tmp_path / "project"
    folder.mkdir()
    for name in ("bench.yml", "bench.meta.yaml"):
        shutil.copy(FIX / name, folder / name)
    doc = HarnessDoc.load(folder / "bench.yml")
    add_device(doc, find_device(load_library(lib), "OBC"), ["J101"])
    cable, _ = doc.add_wire(("OBC_J101", "1"), ("J2", "5"))
    doc.save(folder / "bench.yml")
    rows = {(r["Connector"], r["Pin"]): r for r in table(read_project(folder).rows)}
    # the bench sidecar names OBC (EXAMPLE) J5 for J1; add-device adds OBC_J101 (mates OBC J101)
    assert sorted(rows) == [("J1", "1"), ("J1", "2"), ("J1", "3"), ("J1", "4"), ("OBC_J101", "1")]
    added = rows[("OBC_J101", "1")]
    assert (added["Device"], added["Box connector"], added["Signal"]) == ("OBC", "J101", "UART1_TX")
    assert added["Wire"] == f"{cable}:1"
    assert added["Far end"] == "J2:5"  # through the splice S1, which joins no other pin


# ---- reading the folder -------------------------------------------------------------------------
def test_a_folder_without_a_harness_is_an_error(tmp_path: Path) -> None:
    with pytest.raises(ProjectError, match="no .yml file"):
        read_project(tmp_path)
    with pytest.raises(ProjectError, match="no folder"):
        read_project(tmp_path / "missing")


def test_a_harness_that_cannot_be_read_stops_the_list(project: Path) -> None:
    (project / "W003.yml").write_text("connectors: [\n", encoding="utf-8")
    with pytest.raises(ProjectError, match="W003.yml"):
        read_project(project)


def test_only_the_yml_files_of_the_folder_itself_are_read(project: Path) -> None:
    write(project / "old", "W001", W002, W002_META)  # a subfolder is not read
    (project / "notes.yaml").write_text("not: a harness\n", encoding="utf-8")
    assert read_project(project).harnesses == ("W001.yml", "W002.yml")


def test_the_harness_files_are_not_written(project: Path) -> None:
    before = snapshot(project)
    read_project(project)
    assert snapshot(project) == before


# ---- the files ----------------------------------------------------------------------------------
def test_the_tsv_and_csv_hold_the_header_and_the_rows(project: Path, tmp_path: Path) -> None:
    result = read_project(project)
    tsv = write_connection_list(result, tmp_path / "out" / "connections.tsv")
    got = list(csv.reader(io.StringIO(tsv.read_text(encoding="utf-8")), delimiter="\t"))
    assert tuple(got[0]) == COLUMNS
    assert got[1:] == [list(r.cells()) for r in result.rows]
    out = write_connection_list(result, tmp_path / "connections.csv")
    assert list(csv.reader(io.StringIO(out.read_text(encoding="utf-8"))))[0] == list(COLUMNS)


def test_the_ods_holds_the_rows_and_is_the_same_each_time(project: Path, tmp_path: Path) -> None:
    result = read_project(project)
    first = write_connection_list(result, tmp_path / "a.ods").read_bytes()
    second = write_connection_list(read_project(project), tmp_path / "b.ods").read_bytes()
    assert first == second
    with zipfile.ZipFile(io.BytesIO(first)) as z:
        assert z.read("mimetype") == b"application/vnd.oasis.opendocument.spreadsheet"
        content = z.read("content.xml").decode("utf-8")
    for text in (
        *COLUMNS,
        "W002.yml P1",
        "J2:3 (PCDU J1) via S1, J2:4 (PCDU J1) via S1",
        "to fill in",
    ):
        assert text in content, text


def test_another_suffix_is_an_error(project: Path, tmp_path: Path) -> None:
    with pytest.raises(ProjectError, match=r"\.tsv, \.csv or \.ods"):
        write_connection_list(read_project(project), tmp_path / "out.xlsx")


# ---- the command --------------------------------------------------------------------------------
def test_the_command_prints_the_tsv_and_flags_the_claim(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["wires", "--project", str(project)]) == 1
    out, err = capsys.readouterr()
    assert out.splitlines()[0] == "\t".join(COLUMNS)
    assert "OBC\tJ5\t3\tW001.yml\tJ1\tW2:1" in out
    assert "claimed: OBC J5:3 is reached by W001.yml J1 and W002.yml P1" in err
    assert "11 connections to box pins in 2 harnesses" in err


def test_the_command_writes_the_file(
    project: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (project / "W002.meta.yaml").write_text(
        W002_META.replace("mates_connector: J5", "mates_connector: J6"), encoding="utf-8"
    )
    before = snapshot(project)
    out = tmp_path / "connections.ods"
    assert cli.main(["wires", "--project", str(project), "--export", str(out)]) == 0
    assert out.is_file() and snapshot(project) == before
    text = capsys.readouterr().out
    assert f"wrote {out}" in text and "11 connections to box pins in 2 harnesses" in text


@pytest.mark.parametrize(
    "extra",
    [
        ["W001.yml"],  # a file and a folder
        ["--import", "rows.csv"],
        ["--config", "config"],
    ],
)
def test_wrong_use_of_project_gives_2(project: Path, extra: list[str]) -> None:
    assert cli.main(["wires", "--project", str(project), *extra]) == 2


def test_wires_without_a_file_or_a_folder_gives_2() -> None:
    assert cli.main(["wires", "--export", "out.tsv"]) == 2


def test_a_folder_that_cannot_be_read_gives_1(project: Path) -> None:
    (project / "W003.yml").write_text("connectors: [\n", encoding="utf-8")
    assert cli.main(["wires", "--project", str(project)]) == 1


def test_every_harness_of_the_tests_is_pure_wireviz(project: Path) -> None:
    for path in project.glob("*.yml"):
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        assert set(data) <= {"connectors", "cables", "connections"}
