# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""A whole library device can be made, saved and edited in the tool (example gap G4): the box
side, the ICD, the part fields, and the pin signal, colour, role and current, not only the
interface and the pin function. "Save as device…" (`device_from_harness`) writes several
connectors of a harness as one device; `device_connectors` gives a device back for an edit, and
`save_device` writes it again with nothing lost. A device table takes the same columns. Each
file written parses with upstream WireViz (rule 3).

The flatsat devices and all values here are EXAMPLE data, not a real design."""

from __future__ import annotations

import copy
import io
from contextlib import redirect_stdout
from pathlib import Path

import pytest
import yaml

from hds.library import (
    DEVICE_COLUMNS,
    DeviceConnector,
    DevicePin,
    DeviceTableError,
    LibraryError,
    add_device,
    device_connectors,
    device_from_harness,
    find_device,
    load_library,
    read_device_table,
    save_device,
)
from hds.yaml_writer import HarnessDoc
from wireviz import wireviz

FLATSAT_LIB = (
    Path(__file__).resolve().parents[1] / "src" / "hds" / "examples" / "flatsat" / "library"
)


def _upstream(path: Path) -> set[str]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    with redirect_stdout(io.StringIO()):
        harness = wireviz.parse(copy.deepcopy(data), return_types="harness")
    return set(harness.connectors)


def _same_device(a: Path, b: Path, name_a: str, name_b: str) -> None:
    """The devices `name_a` of the library `a` and `name_b` of `b` hold the same data."""
    da = find_device(load_library(a), name_a)
    db = find_device(load_library(b), name_b)
    assert da.connectors == db.connectors
    for ea, eb in zip(da.entries, db.entries, strict=True):
        assert ea.attrs == eb.attrs, ea.connector
        assert ea.connector_meta == eb.connector_meta, ea.connector
        assert ea.pin_meta == eb.pin_meta, ea.connector


@pytest.mark.parametrize("name", ["OBC", "PCDU", "CAMERA"])
def test_a_flatsat_device_is_given_back_and_saved_again_unchanged(
    name: str, tmp_path: Path
) -> None:
    device = find_device(load_library(FLATSAT_LIB), name)
    connectors = device_connectors(device)
    obc_j1 = connectors[0]
    assert obc_j1.fields.get("box_type") and obc_j1.fields.get("icd_doc")
    assert any(p.role for p in obc_j1.pins) and any(p.signal for p in obc_j1.pins)
    path, _ = save_device(tmp_path, name, connectors)
    assert _upstream(path) == set(device.connectors)
    _same_device(FLATSAT_LIB, tmp_path, name, name)


def test_save_as_device_takes_several_harness_connectors(tmp_path: Path) -> None:
    doc = HarnessDoc()
    obc = find_device(load_library(FLATSAT_LIB), "OBC")
    add_device(doc, obc)  # OBC_J1 ... OBC_J6, each with mates_device and library
    doc.meta.connectors["OBC_J1"] = doc.meta.connector("OBC_J1").__class__.read(
        "connectors.OBC_J1",
        {**doc.meta.connector("OBC_J1").to_dict(), "label": "W101-P1", "reqs": ["REQ-1"]},
    )
    name, connectors = device_from_harness(doc, ["OBC_J3", "OBC_J1"])
    assert name == "OBC"
    assert [c.id for c in connectors] == ["J1", "J3"]  # the order of the harness
    for c in connectors:  # the fields of the place in the harness stay there
        assert not {"mates_device", "mates_connector", "library", "label", "reqs"} & set(c.fields)
    path, _ = save_device(tmp_path, "OBC", connectors)
    assert _upstream(path) == {"J1", "J3"}
    again = find_device(load_library(tmp_path), "OBC")
    for e in again.entries:
        orig = obc.entry(e.connector)
        assert e.attrs == orig.attrs and e.connector_meta == orig.connector_meta
        assert e.pin_meta == orig.pin_meta


def test_save_as_device_of_connectors_made_by_hand(tmp_path: Path) -> None:
    doc = HarnessDoc()
    doc.insert_connector_as("X1", {"type": "D-sub 9 (EXAMPLE)", "pins": [1, 2]})
    doc.insert_connector_as(
        "X2", {"type": "D-sub 15 (EXAMPLE)", "pins": [1, 2, 3], "pinlabels": ["A", "B", "C"]}
    )
    name, connectors = device_from_harness(doc, ["X1", "X2"])
    assert name == "" and [c.id for c in connectors] == ["X1", "X2"]
    assert [p.signal for p in connectors[1].pins] == ["A", "B", "C"]
    with pytest.raises(LibraryError, match="Select the connectors"):
        device_from_harness(doc, [])
    with pytest.raises(LibraryError, match="no connector X9"):
        device_from_harness(doc, ["X9"])


def test_a_device_with_every_field_typed_as_text(tmp_path: Path) -> None:
    made = [
        DeviceConnector(
            "J1",
            "28 V power (EXAMPLE)",
            "D-sub 9 (EXAMPLE)",
            (
                DevicePin(
                    "1",
                    function="28 V in",
                    direction="in",
                    level="28V",
                    signal="+28V",
                    colour="RD",
                    role="power",
                    current_a="1.5",
                    contact_part="CT-1 (EXAMPLE)",
                    notes="EXAMPLE",
                ),
                DevicePin("2", signal="RTN", role="return", current_a="1.5"),
            ),
            pn="PN-1 (EXAMPLE)",
            subtype="female",
            manufacturer="EXAMPLE",
            mpn="MPN-1",
            fields={
                "box_type": "D-sub 9",
                "box_gender": "male",
                "part_id": "FS-DS09-F",
                "icd_doc": "ICD-1 (EXAMPLE)",
                "icd_version": "3",
                "icd_link": "icd/ICD-1.pdf",
                "depth_mm": "9.5",
                "length_to": "rear",
                "max_mating_cycles": "500",
                "rows": "1:2",
                "manufacturer": "EXAMPLE",
            },
        )
    ]
    path, side = save_device(tmp_path, "PSU", made)
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert data["connectors"]["J1"] == {
        "type": "D-sub 9 (EXAMPLE)",
        "subtype": "female",
        "pn": "PN-1 (EXAMPLE)",
        "manufacturer": "EXAMPLE",
        "mpn": "MPN-1",
        "pins": [1, 2],
        "pinlabels": ["+28V", "RTN"],
        "pincolors": ["RD", ""],
    }
    assert side is not None
    meta = yaml.safe_load(side.read_text(encoding="utf-8"))
    j1 = meta["connectors"]["J1"]
    assert j1["depth_mm"] == 9.5 and j1["max_mating_cycles"] == 500 and j1["rows"] == "1:2"
    assert j1["box_type"] == "D-sub 9" and j1["icd_version"] == "3"
    assert (
        meta["pins"]["J1"]["1"]["current_a"] == 1.5 and meta["pins"]["J1"]["2"]["role"] == "return"
    )
    assert _upstream(path) == {"J1"}


@pytest.mark.parametrize(
    ("connector", "message"),
    [
        (
            DeviceConnector("J1", pins=(DevicePin("1"),), fields={"depth_mm": "deep"}),
            "depth_mm: give a number",
        ),
        (
            DeviceConnector("J1", pins=(DevicePin("1"),), fields={"max_mating_cycles": "1.5"}),
            "max_mating_cycles: give a whole number",
        ),
        (
            DeviceConnector("J1", pins=(DevicePin("1", current_a="lots"),)),
            "current_a: give a number",
        ),
        (DeviceConnector("J1", pins=(DevicePin("1", colour="XX"),)), "not a colour code"),
        (DeviceConnector("J1", pins=(DevicePin("1"),), fields={"rows": "1:3"}), "pin rows"),
        (
            DeviceConnector("J1", pins=(DevicePin("1"),), fields={"length_to": "middle"}),
            "length_to",
        ),
    ],
)
def test_a_value_the_sidecar_refuses_writes_nothing(
    tmp_path: Path, connector: DeviceConnector, message: str
) -> None:
    with pytest.raises(LibraryError, match=message):
        save_device(tmp_path / "lib", "DEV", [connector])
    assert not (tmp_path / "lib").exists()


def test_a_device_table_takes_the_new_columns(tmp_path: Path) -> None:
    table = tmp_path / "psu.csv"
    table.write_text(
        "connector,pin,signal,role,current_a,box_type,box_gender,icd_doc,depth_mm,rows,pn\n"
        "J1,1,+28V,power,1.5,D-sub 9,male,ICD-1 (EXAMPLE),9.5,1:2,PN-1\n"
        ",2,RTN,return,1.5,,,,,,\n",
        encoding="utf-8",
    )
    [j1] = read_device_table(table)
    assert j1.pn == "PN-1" and j1.fields["box_type"] == "D-sub 9" and j1.fields["rows"] == "1:2"
    assert [p.signal for p in j1.pins] == ["+28V", "RTN"] and j1.pins[0].current_a == "1.5"
    path, side = save_device(tmp_path / "lib", "PSU", [j1])
    assert side is not None
    meta = yaml.safe_load(side.read_text(encoding="utf-8"))
    assert meta["connectors"]["J1"]["depth_mm"] == 9.5
    for column in ("box_type", "icd_doc", "role", "current_a", "signal", "part_id", "rows"):
        assert column in DEVICE_COLUMNS
    bad = tmp_path / "bad.csv"
    bad.write_text("connector,pin,current_a\nJ1,1,lots\n", encoding="utf-8")
    with pytest.raises(DeviceTableError, match="bad.csv, row 2: .*current_a"):
        read_device_table(bad)
    twice = tmp_path / "twice.csv"
    twice.write_text("connector,pin,box_type\nJ1,1,D-sub 9\nJ1,2,D-sub 15\n", encoding="utf-8")
    with pytest.raises(DeviceTableError, match="row 3: connector J1 has the box_type"):
        read_device_table(twice)
