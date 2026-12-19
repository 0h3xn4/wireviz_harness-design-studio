# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Devices of the connector library (`hds.library`): an entry file with the connectors of one
device. Import from a table, save (a device made by hand), list, and add to a harness as
`<DEVICE>_<CONNECTOR>` with the sidecar mates, without the excluded (interdeck) connectors of
`config/library.json`. Each device file parses with upstream `wireviz.parse()` (rule 3).

The device `OBC` and all its values are EXAMPLE data, not a real design."""

from __future__ import annotations

import io
import json
import shutil
from contextlib import redirect_stdout
from pathlib import Path

import pytest
import yaml

from hds.cli import main
from hds.config import ConfigError, library_exclude, library_folder
from hds.library import (
    DEVICE_COLUMNS,
    DeviceConnector,
    DevicePin,
    DeviceTableError,
    LibraryError,
    add_device,
    devices,
    find_device,
    import_device,
    is_excluded,
    load_library,
    read_device_table,
    save_device,
)
from hds.meta import DIRECTIONS
from hds.yaml_writer import DocError, HarnessDoc
from wireviz import wireviz

FIX = Path(__file__).parent / "fixtures"
TABLE = FIX / "devices" / "obc_example.csv"
HEAD = ",".join(DEVICE_COLUMNS)
needs_dot = pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz dot is missing")


@pytest.fixture
def lib(tmp_path: Path) -> Path:
    folder = tmp_path / "lib"
    import_device(TABLE, folder, "OBC")
    return folder


@pytest.fixture
def bench(tmp_path: Path) -> Path:
    for name in ("bench.yml", "bench.meta.yaml"):
        shutil.copy(FIX / name, tmp_path / name)
    return tmp_path / "bench.yml"


def upstream_connectors(path: Path) -> set[str]:
    with redirect_stdout(io.StringIO()):
        harness = wireviz.parse(path, return_types="harness")
    return set(harness.connectors)


# ---- import and save ----------------------------------------------------------------------------


def test_import_device_writes_a_pure_wireviz_entry_and_its_sidecar(lib: Path) -> None:
    yml, side = lib / "OBC.yml", lib / "OBC.meta.yaml"
    data = yaml.safe_load(yml.read_text(encoding="utf-8"))
    assert set(data) == {"connectors", "connections"}
    assert data["connectors"]["J101"] == {"type": "D-sub 9 female (EXAMPLE)", "pins": [1, 2, 5]}
    assert data["connections"] == [["J1"], ["J101"], ["J102"]]
    assert upstream_connectors(yml) == {"J1", "J101", "J102"}
    meta = yaml.safe_load(side.read_text(encoding="utf-8"))
    assert meta["connectors"]["J101"] == {"interface": "UART1 (EXAMPLE)"}
    assert meta["pins"]["J101"]["1"] == {
        "direction": "out",
        "level": "3V3",
        "function": "UART1_TX",
        "description": "Transmit (EXAMPLE)",
    }
    assert meta["pins"]["J1"]["2"] == {"function": "PWR_RTN", "description": "Return (EXAMPLE)"}


def test_a_table_gives_values_on_each_row_or_on_the_first_row(tmp_path: Path) -> None:
    rows = read_device_table(TABLE)
    assert [c.id for c in rows] == ["J1", "J101", "J102"]
    assert rows[0].interface == "Interdeck (EXAMPLE)"
    assert [p.pin for p in rows[0].pins] == ["1", "2"]
    assert rows[2].type == "D-sub 9 male (EXAMPLE)" and rows[2].pins[1] == DevicePin(
        "7", function="CAN_H", direction="bidir"
    )
    # case and spaces of the header do not matter; a byte order mark is read; columns are optional
    path = tmp_path / "t.csv"
    path.write_bytes("﻿ Pin ,CONNECTOR\n1,J5\n2,\n".encode())
    [only] = read_device_table(path)
    assert only == DeviceConnector("J5", None, None, (DevicePin("1"), DevicePin("2")))


@pytest.mark.parametrize(
    ("text", "message"),
    [
        (f"{HEAD},shade\n", "row 1: unknown column 'shade'"),
        ("connector,pin,pin\n", "row 1: the column pin is there twice"),
        ("connector,function\nJ1,X\n", "row 1: the column pin is missing"),
        (f"{HEAD}\nJ1,,,1,,output,,\n", "row 2: direction: output is not a direction word"),
        (f"{HEAD}\nJ1,,,1,,,,\nJ1,,,1,,,,\n", "row 3: connector J1 has the pin 1 on row 2"),
        (f"{HEAD}\nJ1,,,,,,,\n", "row 2: give the pin"),
        (f"{HEAD}\n,,,1,,,,\n", "row 2: give the connector"),
        (f"{HEAD}\nJ1,A,,1,,,,\n,B,,2,,,,\n", "row 3: connector J1 has the interface 'A'"),
        ("connector,pin\nJ1,1,extra\n", "row 2: the row has more cells than the header"),
        (f"{HEAD}\n", "the file has no pin rows"),
        ("\n\n", "the file has no header row"),
    ],
)
def test_a_bad_table_says_why_with_the_row_and_writes_nothing(
    tmp_path: Path, text: str, message: str
) -> None:
    path = tmp_path / "bad.csv"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(DeviceTableError, match=message):
        import_device(path, tmp_path / "lib", "BAD")
    assert not (tmp_path / "lib").exists()
    assert set(DIRECTIONS) == {"in", "out", "bidir", "passive"}


def test_a_table_must_be_csv_in_utf8(tmp_path: Path) -> None:
    with pytest.raises(DeviceTableError, match=r"give a \.csv file \(UTF-8\) or an \.ods file"):
        read_device_table(tmp_path / "t.xlsx")
    path = tmp_path / "t.csv"
    path.write_bytes(b"connector,pin\nJ\xe91,1\n")
    with pytest.raises(DeviceTableError, match="not UTF-8"):
        read_device_table(path)


def test_save_device_round_trip(tmp_path: Path) -> None:
    made = [
        DeviceConnector(
            "J5",
            "SpaceWire (EXAMPLE)",
            "Micro-D 9 (EXAMPLE)",
            (DevicePin("1", "DIN+", "in", "LVDS", "Data in (EXAMPLE)"), DevicePin("A2")),
        ),
        DeviceConnector("TP1", None, None, (DevicePin("1", description="Test point (EXAMPLE)"),)),
    ]
    yml, side = save_device(tmp_path / "lib", "PCDU-EX", made)
    assert yml.name == "PCDU-EX.yml" and side is not None
    assert upstream_connectors(yml) == {"J5", "TP1"}
    [device] = devices(load_library(tmp_path / "lib"))
    assert device.name == "PCDU-EX" and device.connectors == ["J5", "TP1"]
    j5 = device.entry("J5")
    assert j5.connector_meta.interface == "SpaceWire (EXAMPLE)" and j5.type == "Micro-D 9 (EXAMPLE)"
    assert j5.pins == ("1", "A2") and j5.pin("1").direction == "in"
    assert j5.pin("1").description == "Data in (EXAMPLE)" and j5.pin("A2").to_dict() == {}
    again = [DeviceConnector(c.id, c.interface, c.type, c.pins) for c in made]
    with pytest.raises(LibraryError, match="has an entry PCDU-EX"):
        save_device(tmp_path / "lib", "PCDU-EX", again)
    save_device(tmp_path / "lib", "PCDU-EX", again[:1], replace_device=True)
    assert devices(load_library(tmp_path / "lib"))[0].connectors == ["J5"]


@pytest.mark.parametrize(
    ("connectors", "message"),
    [
        ([], "at least one connector"),
        ([DeviceConnector("J1")], "Connector J1 has no pin"),
        ([DeviceConnector("J 1", pins=(DevicePin("1"),))], "cannot be a name"),
        ([DeviceConnector("J1", pins=(DevicePin("1"), DevicePin("1")))], "the pin 1 twice"),
        ([DeviceConnector("J1", pins=(DevicePin(" 1"),))], "no spaces at the ends"),
        ([DeviceConnector("J1", pins=(DevicePin("1", direction="up"),))], "give one of in"),
        (
            [DeviceConnector("J1", pins=(DevicePin("1"),)), DeviceConnector("J1", pins=())],
            "Connector J1 has no pin",
        ),
        (
            [DeviceConnector("J1", pins=(DevicePin("1"),))] * 2,
            "The name J1 is taken",
        ),
    ],
)
def test_save_device_refuses_bad_input(
    tmp_path: Path, connectors: list[DeviceConnector], message: str
) -> None:
    with pytest.raises(LibraryError, match=message):
        save_device(tmp_path / "lib", "DEV", connectors)
    assert not (tmp_path / "lib").exists()
    with pytest.raises(LibraryError, match="cannot be an entry name"):
        save_device(tmp_path / "lib", "a b", [DeviceConnector("J1", pins=(DevicePin("1"),))])


# ---- list and add -------------------------------------------------------------------------------


def test_each_entry_file_is_a_device() -> None:
    found = devices(load_library(FIX / "library"))
    assert [(d.name, d.connectors) for d in found] == [
        ("dsub9_female", ["J1"]),
        ("terminal_pair", ["X1", "TP"]),
    ]


def test_add_device_names_each_connector_with_the_device(lib: Path, bench: Path) -> None:
    doc = HarnessDoc.load(bench)
    device = find_device(load_library(lib), "OBC")
    assert add_device(doc, device) == ["OBC_J1", "OBC_J101", "OBC_J102"]  # no exclude: all
    assert doc.connectors["OBC_J101"] == {"type": "D-sub 9 female (EXAMPLE)", "pins": [1, 2, 5]}
    m = doc.meta.connector("OBC_J101")
    assert (m.mates_device, m.mates_connector, m.interface) == ("OBC", "J101", "UART1 (EXAMPLE)")
    assert doc.meta.pin("OBC_J101", "1").function == "UART1_TX"
    doc.save(bench)
    assert {"OBC_J1", "OBC_J101", "OBC_J102"} <= set(
        yaml.safe_load(bench.read_text(encoding="utf-8"))["connectors"]
    )
    HarnessDoc.load(bench)  # the sidecar keys name the new connectors


def test_add_device_leaves_out_the_excluded_connectors(lib: Path, bench: Path) -> None:
    lib_ = load_library(lib)
    device = find_device(lib_, "OBC", exclude=["J1", "J9*"])
    assert device.excluded == {"J1"} and device.default() == ["J101", "J102"]
    assert is_excluded("J10", ["J1?"]) and not is_excluded("j1", ["J1"])  # with case
    doc = HarnessDoc.load(bench)
    assert add_device(doc, device) == ["OBC_J101", "OBC_J102"]
    doc = HarnessDoc.load(bench)
    assert add_device(doc, device, ["J1"]) == ["OBC_J1"]  # an excluded one when it is named
    doc = HarnessDoc.load(bench)
    assert add_device(doc, device, ["J102", "J1", "J102"]) == ["OBC_J1", "OBC_J102"]
    only_j1 = find_device(lib_, "OBC", exclude=["J*"])
    with pytest.raises(LibraryError, match="all are excluded"):
        add_device(doc, only_j1)


def test_add_device_changes_nothing_on_a_taken_name_or_an_unknown_connector(
    lib: Path, bench: Path
) -> None:
    doc = HarnessDoc.load(bench)
    device = find_device(load_library(lib), "OBC")
    doc.add_connector("OBC_J102", "1")
    before = doc.to_yaml(), doc.to_meta()
    with pytest.raises(DocError, match="The name OBC_J102 is taken"):
        add_device(doc, device)
    assert (doc.to_yaml(), doc.to_meta()) == before
    with pytest.raises(LibraryError, match="has no connector J9; it has J1, J101, J102"):
        add_device(doc, device, ["J101", "J9"])
    assert (doc.to_yaml(), doc.to_meta()) == before
    with pytest.raises(LibraryError, match="has no device NONE"):
        find_device(load_library(lib), "NONE")


def test_library_json_exclude_is_strict(tmp_path: Path) -> None:
    path = tmp_path / "library.json"
    assert library_exclude(None) == () and library_exclude(tmp_path) == ()
    path.write_text(json.dumps({"folder": "lib", "exclude": ["J1", "J2*"]}), encoding="utf-8")
    assert library_exclude(tmp_path) == ("J1", "J2*")
    assert library_folder(tmp_path) == tmp_path / "lib"
    path.write_text(json.dumps({"placeholder": True, "exclude": ["J1"]}), encoding="utf-8")
    assert library_exclude(tmp_path) == ()
    for bad in ("J1", [""], [" J1"], [1], {"J1": True}):
        path.write_text(json.dumps({"exclude": bad}), encoding="utf-8")
        with pytest.raises(ConfigError, match="exclude: give a list of connector names"):
            library_exclude(tmp_path)


# ---- the command --------------------------------------------------------------------------------


def test_cli_import_list_and_add_a_device(
    tmp_path: Path, bench: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    cfg = tmp_path / "config"
    cfg.mkdir()
    (cfg / "library.json").write_text(
        json.dumps({"folder": "../lib", "exclude": ["J1"]}), encoding="utf-8"
    )
    argv = ["library", "import-device", str(TABLE), "--name", "OBC", "--config", str(cfg)]
    assert main(argv) == 0
    assert "OBC.yml" in capsys.readouterr().out
    assert main(argv) == 1  # the name is taken
    assert "has an entry OBC" in capsys.readouterr().err
    assert main([*argv, "--replace"]) == 0
    capsys.readouterr()
    assert main(["library", "devices", "--config", str(cfg)]) == 0
    out = capsys.readouterr().out
    assert "OBC: 3 connectors" in out
    assert "  J1: Board-to-board (EXAMPLE); 2 pins; interface Interdeck (EXAMPLE) (excluded)" in out
    assert "  J101: D-sub 9 female (EXAMPLE); 3 pins; interface UART1 (EXAMPLE)\n" in out
    assert main(["library", "add-device", str(bench), "OBC", "--config", str(cfg)]) == 0
    out = capsys.readouterr().out
    assert "added OBC_J101, OBC_J102 from the device OBC" in out
    assert "left out (exclude of library.json): J1" in out
    assert main(["library", "add-device", str(bench), "OBC", "--config", str(cfg)]) == 1
    assert "The name OBC_J101 is taken" in capsys.readouterr().err
    add = ["library", "add-device", str(bench), "OBC", "--dir", str(tmp_path / "lib")]
    assert main([*add, "--connector", "J1"]) == 0
    assert main([*add, "--all", "--connector", "J1"]) == 2
    assert set(HarnessDoc.load(bench).connectors) >= {"OBC_J1", "OBC_J101", "OBC_J102"}
    assert upstream_connectors(bench) >= {"J1", "J2"}  # the harness stays pure WireViz


@needs_dot
def test_a_device_renders_with_wireviz(lib: Path, tmp_path: Path) -> None:
    out = tmp_path / "out"
    assert main(["render", str(lib / "OBC.yml"), "-o", str(out), "--format", "svg"]) == 0
    assert "J101" in (out / "OBC.svg").read_text(encoding="utf-8")
