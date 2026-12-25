# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The interfaces between the devices of a project (`wires --project DIR`, roadmap R16, for
systems engineers; REQ-OUT-09 and REQ-IO-02 in intent). The sheet *Interfaces* has one row for
each pair of devices and interface name ("OBC, Payload, RS422 data, W003.yml"). The sheet
*Devices* (for AIT) gives each box pin that a harness reaches with its pin data, the interface
fields of its connector and its far ends, traced to device : box connector : pin where the far end
is a box connector and marked `inline, not traced` elsewhere. Both are in the project `.ods` (the
sheet *Connections* stays as it was) and in the JSON, which has a schema. The example project
has one device (the OBC) on five connectors in four harnesses with four partners, a GSE among
them, and two interfaces between the same pair."""

from __future__ import annotations

import io
import json
import re
import shutil
import zipfile
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

import pytest

from hds import cli, schema
from hds.connection_list import COLUMNS, connection_list_ods, read_project
from hds.interfaces import (
    DEVICE_COLUMNS,
    INLINE,
    INTERFACE_COLUMNS,
    NOT_GIVEN,
    BoxEnd,
    ProjectError,
    box_links,
    project_ods,
    read_interfaces,
    write_project,
)

FIX = Path(__file__).parent / "fixtures" / "project"
TABLE = "urn:oasis:names:tc:opendocument:xmlns:table:1.0"
TEXT = "urn:oasis:names:tc:opendocument:xmlns:text:1.0"

# OBC J5 pin 3 through a splice to two pins of the PCDU; P3 is an inline connector.
SPLICE = """\
connectors:
  J1: {pins: [1, 3]}
  J2: {pins: [3, 4]}
  P3: {pins: [1]}
  S1: {style: simple, type: Splice}
cables:
  W2: {wirecount: 4, colors: [WH, WH, WH, GN]}
connections:
  - - J1: [3]
    - W2: [1]
    - S1: [1]
  - - S1: [1, 1]
    - W2: [2, 3]
    - J2: [3, 4]
  - - J1: [1]
    - W2: [4]
    - P3: [1]
"""
SPLICE_META = """\
connectors:
  J1: {mates_device: OBC, mates_connector: J5}
  J2: {mates_device: PCDU}
"""


@pytest.fixture
def project(tmp_path: Path) -> Path:
    folder = tmp_path / "project"
    shutil.copytree(FIX, folder)
    return folder


def rows_of(result: Any) -> dict[tuple[str, str, str], dict[str, str]]:
    return {
        (p.device, p.box_connector or "", p.pin): dict(zip(DEVICE_COLUMNS, p.cells(), strict=True))
        for p in result.pins
    }


def sheets(data: bytes) -> dict[str, list[list[str]]]:
    """The text of each sheet of an `.ods`, row by row (repeats are not expanded: none here)."""
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        root = ElementTree.fromstring(z.read("content.xml"))
    out: dict[str, list[list[str]]] = {}
    for t in root.iter(f"{{{TABLE}}}table"):
        rows = []
        for r in t.iter(f"{{{TABLE}}}table-row"):
            cells = []
            for c in r.iter(f"{{{TABLE}}}table-cell"):
                n = int(c.get(f"{{{TABLE}}}number-columns-repeated", "1"))
                text = "".join("".join(p.itertext()) for p in c.iter(f"{{{TEXT}}}p"))
                cells += [text] * n
            rows.append(cells)
        out[t.get(f"{{{TABLE}}}name", "")] = rows
    return out


def snapshot(folder: Path) -> dict[str, bytes]:
    return {p.name: p.read_bytes() for p in sorted(folder.iterdir()) if p.is_file()}


# ---- the interfaces (device to device) ---------------------------------------------------------
def test_each_pair_of_devices_and_interface_is_one_row(project: Path) -> None:
    result = read_interfaces(project)
    assert [i.cells() for i in result.interfaces] == [
        ("EGSE", "P1", "OBC", "J8", "Test UART", "W004.yml", "1"),
        ("OBC", "J7", "Payload", "J1", "RS422 data", "W003.yml", "1"),
        ("OBC", "J5", "PCDU", "J1", "28V power", "W001.yml", "1"),
        ("OBC", "J4", "PCDU", "J3", "CAN bus", "W001.yml", "1"),
        ("OBC", "J6", INLINE, "X4", "HK_UART", "W002.yml", "1"),
        ("Payload", "J2", "PCDU", "J2", "28V power", "W003.yml", "1"),
    ]


def test_one_device_on_many_connectors_reaches_many_partners(project: Path) -> None:
    """The OBC has five connectors in four harnesses, to the PCDU (two interfaces), the payload,
    a GSE and an inline connector; the PCDU has three connectors to two partners."""
    result = read_interfaces(project)
    obc = {(p.box_connector, p.harness) for p in result.pins if p.device == "OBC"}
    assert obc == {
        ("J4", "W001.yml"),
        ("J5", "W001.yml"),
        ("J6", "W002.yml"),
        ("J7", "W003.yml"),
        ("J8", "W004.yml"),
    }
    partners = {
        (i.device_b if i.device_a == "OBC" else i.device_a)
        for i in result.interfaces
        if "OBC" in (i.device_a, i.device_b)
    }
    assert partners == {"EGSE", "Payload", "PCDU", None}
    pcdu = sorted({p.box_connector for p in result.pins if p.device == "PCDU"})
    assert pcdu == ["J1", "J2", "J3"]


def test_the_harnesses_of_one_interface_are_listed_together(tmp_path: Path) -> None:
    folder = tmp_path / "p"
    shutil.copytree(FIX, folder)
    # a second, redundant power harness between OBC and PCDU, on other connectors
    yml = (folder / "W001.yml").read_text(encoding="utf-8")
    (folder / "W011.yml").write_text(yml, encoding="utf-8")
    meta = (folder / "W001.meta.yaml").read_text(encoding="utf-8")
    meta = meta.replace("J5,", "J15,").replace("J1,", "J11,").replace("J4,", "J14,")
    meta = meta.replace("J3,", "J13,").replace("CAN bus", "CAN bus redundant")
    (folder / "W011.meta.yaml").write_text(meta, encoding="utf-8")
    rows = {(i.device_a, i.device_b, i.interface): i for i in read_interfaces(folder).interfaces}
    power = rows[("OBC", "PCDU", "28V power")]
    assert power.harnesses == ("W001.yml", "W011.yml")
    assert power.cells() == (
        "OBC",
        "J5, J15",
        "PCDU",
        "J1, J11",
        "28V power",
        "W001.yml, W011.yml",
        "2",
    )  # one name over two connector pairs: counted
    assert rows[("OBC", "PCDU", "CAN bus")].harnesses == ("W001.yml",)
    assert rows[("OBC", "PCDU", "CAN bus")].count == 1
    assert rows[("OBC", "PCDU", "CAN bus redundant")].harnesses == ("W011.yml",)


def test_one_name_on_two_connector_pairs_of_one_harness_is_counted(tmp_path: Path) -> None:
    folder = tmp_path / "p"
    shutil.copytree(FIX, folder)
    meta = (folder / "W001.meta.yaml").read_text(encoding="utf-8")
    (folder / "W001.meta.yaml").write_text(meta.replace("CAN bus", "28V power"), encoding="utf-8")
    rows = [i for i in read_interfaces(folder).interfaces if i.device_b == "PCDU"]
    obc = next(i for i in rows if i.device_a == "OBC")
    assert (obc.connectors_a, obc.connectors_b, obc.count) == (("J4", "J5"), ("J1", "J3"), 2)
    assert obc.harnesses == ("W001.yml",)


def test_an_interface_without_a_name_reads_not_given(tmp_path: Path) -> None:
    (tmp_path / "W005.yml").write_text(SPLICE, encoding="utf-8")
    (tmp_path / "W005.meta.yaml").write_text(SPLICE_META, encoding="utf-8")
    rows = read_interfaces(tmp_path).interfaces
    assert [i.cells() for i in rows] == [
        ("OBC", "J5", "PCDU", "to fill in", NOT_GIVEN, "W005.yml via S1", "1"),
        ("OBC", "J5", INLINE, "P3", NOT_GIVEN, "W005.yml", "1"),
        # the two PCDU pins on the far side of the splice are no interface of the PCDU with
        # itself (R104 TPL-19)
    ]
    assert rows[0].interface is None and rows[1].device_b is None
    assert rows[0].joints == ("S1",) and rows[0].data()["joints"] == ["S1"]
    assert "joints" not in rows[1].data()


def test_two_names_of_one_link_show_both(tmp_path: Path) -> None:
    (tmp_path / "W005.yml").write_text(SPLICE, encoding="utf-8")
    meta = SPLICE_META.replace("J5}", "J5, interface: CAN}").replace(
        "PCDU}", "PCDU, interface: CAN bus}"
    )
    (tmp_path / "W005.meta.yaml").write_text(meta, encoding="utf-8")
    names = [i.interface for i in read_interfaces(tmp_path).interfaces]
    assert names == ["CAN / CAN bus", "CAN"]


# ---- the box pins (AIT) -------------------------------------------------------------------------
def test_each_box_pin_gives_its_pin_and_interface_data(project: Path) -> None:
    result = read_interfaces(project)
    assert result.devices == ("EGSE", "OBC", "Payload", "PCDU")
    rows = rows_of(result)
    assert len(rows) == 22
    assert list(rows)[:4] == [
        ("EGSE", "P1", "1"),
        ("EGSE", "P1", "2"),
        ("OBC", "J4", "1"),
        ("OBC", "J4", "2"),
    ]
    power = rows[("OBC", "J5", "1")]
    assert power["Signal"] == "+28V"
    assert power["Direction"] == "in"
    assert power["Level"] == "28V"
    assert power["Current (A)"] == "1.5"
    assert power["Function"] == "Main power"
    assert power["Interface"] == "28V power"
    assert power["ICD document"] == "ICD-OBC-001"
    assert power["ICD version"] == "B"
    assert power["Harness"] == "W001.yml"
    assert power["Connector"] == "X1"
    assert power["Wire"] == "W1:1"
    assert rows[("PCDU", "J1", "1")]["Direction"] == "out"
    assert rows[("PCDU", "J1", "1")]["ICD document"] == "ICD-PCDU-002"


def test_a_far_end_on_a_box_connector_is_traced_to_its_device(project: Path) -> None:
    rows = rows_of(read_interfaces(project))
    assert rows[("OBC", "J5", "1")]["Far end"] == "PCDU : J1 : 1"
    assert rows[("OBC", "J8", "1")]["Far end"] == "EGSE : P1 : 2"  # crossed in the GSE cable
    (pin,) = [p for p in read_interfaces(project).pins if (p.device, p.pin) == ("PCDU", "2")][:1]
    (far,) = pin.far_ends
    assert far.traced
    assert (far.device, far.box_connector, far.pin, far.harness_connector) == (
        "OBC",
        "J5",
        "2",
        "X1",
    )
    assert far.interface == "28V power"


def test_a_far_end_on_an_inline_connector_is_marked_not_traced(project: Path) -> None:
    result = read_interfaces(project)
    rows = rows_of(result)
    assert rows[("OBC", "J6", "1")]["Far end"] == f"X4:1 ({INLINE})"
    (pin,) = [p for p in result.pins if (p.box_connector, p.pin) == ("J6", "2")]
    assert [(f.traced, f.device, f.harness_connector, f.pin) for f in pin.far_ends] == [
        (False, None, "X4", "2")
    ]


def test_far_ends_follow_the_net_through_a_splice(tmp_path: Path) -> None:
    (tmp_path / "W005.yml").write_text(SPLICE, encoding="utf-8")
    (tmp_path / "W005.meta.yaml").write_text(SPLICE_META, encoding="utf-8")
    rows = rows_of(read_interfaces(tmp_path))
    # the PCDU connector is not named: its far ends read "to fill in" for the box connector
    assert rows[("OBC", "J5", "3")]["Far end"] == (
        "PCDU : to fill in : 3 via S1, PCDU : to fill in : 4 via S1"
    )
    assert rows[("OBC", "J5", "3")]["Wire"] == "W2:1"
    # the other PCDU pin is on the same side of the splice: no far end (R104 TPL-19)
    assert rows[("PCDU", "", "4")]["Far end"] == "OBC : J5 : 3 via S1"
    assert rows[("PCDU", "", "4")]["Box connector"] == "to fill in"
    assert rows[("OBC", "J5", "1")]["Far end"] == f"P3:1 ({INLINE})"


def test_a_missing_interface_value_reads_to_fill_in(project: Path) -> None:
    rows = rows_of(read_interfaces(project))
    hk = rows[("OBC", "J6", "1")]
    assert hk["Interface"] == "HK_UART"
    assert hk["ICD document"] == "to fill in"
    assert hk["ICD version"] == "to fill in"
    assert hk["Current (A)"] == ""  # optional: not every pin carries a current
    assert hk["Function"] == ""
    assert rows[("PCDU", "J3", "1")]["Direction"] == "to fill in"
    assert rows[("PCDU", "J3", "1")]["Level"] == "to fill in"


def test_box_links_join_each_pair_of_box_pins_once(tmp_path: Path) -> None:
    (tmp_path / "W005.yml").write_text(SPLICE, encoding="utf-8")
    (tmp_path / "W005.meta.yaml").write_text(SPLICE_META, encoding="utf-8")
    links = box_links(read_interfaces(tmp_path).pins)
    got = [(k.a, k.b, k.harness) for k in links]
    assert got == [
        (BoxEnd("OBC", "J5", "3"), BoxEnd("PCDU", "", "3"), "W005.yml"),
        (BoxEnd("OBC", "J5", "3"), BoxEnd("PCDU", "", "4"), "W005.yml"),
    ]  # the inline end P3:1 gives no link; the PCDU pins on one side of S1 none either
    assert links[0].a.text() == "OBC : J5 : 3"


def test_the_connection_list_is_the_same_as_before(project: Path) -> None:
    assert read_interfaces(project).connections == read_project(project)


# ---- the files ----------------------------------------------------------------------------------
def test_the_ods_holds_connections_interfaces_and_devices_the_same_each_time(
    project: Path, tmp_path: Path
) -> None:
    first = write_project(read_interfaces(project), tmp_path / "a.ods").read_bytes()
    second = write_project(read_interfaces(project), tmp_path / "b.ods").read_bytes()
    assert first == second
    got = sheets(first)
    assert list(got) == ["Connections", "Interfaces", "Devices", "Mate", "Chain test", "Free pins"]
    assert got["Interfaces"][0] == list(INTERFACE_COLUMNS)
    assert got["Interfaces"][3] == ["OBC", "J5", "PCDU", "J1", "28V power", "W001.yml", "1"]
    assert got["Interfaces"][5] == ["OBC", "J6", INLINE, "X4", "HK_UART", "W002.yml", "1"]
    assert got["Devices"][0] == list(DEVICE_COLUMNS)
    assert got["Devices"][1][:3] == ["EGSE", "P1", "1"]
    assert "OBC : J8 : 2" in got["Devices"][1]
    assert got["Connections"][0] == list(COLUMNS)


def test_the_connections_sheet_is_byte_identical_to_the_connection_list(project: Path) -> None:
    result = read_interfaces(project)
    pattern = re.compile(r'<table:table table:name="Connections".*?</table:table>', re.S)

    def sheet(data: bytes) -> str:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            m = pattern.search(z.read("content.xml").decode("utf-8"))
        assert m is not None
        return m.group(0)

    assert sheet(project_ods(result)) == sheet(connection_list_ods(result.connections))


def test_the_tsv_and_csv_stay_the_connection_list(project: Path, tmp_path: Path) -> None:
    result = read_interfaces(project)
    tsv = write_project(result, tmp_path / "c.tsv").read_text(encoding="utf-8")
    assert tsv == result.connections.tsv()
    csv = write_project(result, tmp_path / "c.csv").read_text(encoding="utf-8")
    assert csv.splitlines()[0] == ",".join(COLUMNS)


def test_the_json_holds_the_table_and_follows_its_schema(project: Path, tmp_path: Path) -> None:
    result = read_interfaces(project)
    path = write_project(result, tmp_path / "interfaces.json")
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["format"] == "hds-interfaces" and data["version"] == 1
    assert data["folder"] == "project"
    assert data["harnesses"] == ["W001.yml", "W002.yml", "W003.yml", "W004.yml"]
    assert data["devices"] == ["EGSE", "OBC", "Payload", "PCDU"]
    assert len(data["interfaces"]) == 6
    assert data["interfaces"][2] == {
        "device_a": "OBC",
        "connectors_a": ["J5"],
        "device_b": "PCDU",
        "connectors_b": ["J1"],
        "interface": "28V power",
        "harnesses": ["W001.yml"],
        "count": 1,
        "traced": True,
    }
    assert data["interfaces"][4]["device_b"] is None
    assert data["interfaces"][4]["traced"] is False
    assert len(data["pins"]) == 22
    first = next(p for p in data["pins"] if p["box_connector"] == "J5")
    assert first["current_a"] == 1.5
    assert first["far_ends"] == [
        {
            "device": "PCDU",
            "box_connector": "J1",
            "pin": "1",
            "harness_connector": "X2",
            "interface": "28V power",
            "traced": True,
        }
    ]
    hk = next(p for p in data["pins"] if p["box_connector"] == "J6")
    assert hk["icd_doc"] is None and hk["current_a"] is None
    assert hk["far_ends"][0]["traced"] is False and hk["far_ends"][0]["device"] is None
    assert data["claims"] == [] and data["unchecked"] == []
    s = schema.schemas()[schema.INTERFACES_FILE]
    assert set(s["required"]) == set(data)
    interface_schema = s["properties"]["interfaces"]["items"]
    assert set(interface_schema["required"]) == set(data["interfaces"][0])
    pin_schema = s["properties"]["pins"]["items"]
    assert set(pin_schema["required"]) == set(first)
    assert set(pin_schema["properties"]["far_ends"]["items"]["required"]) == set(
        first["far_ends"][0]
    )
    jsonschema = pytest.importorskip("jsonschema")  # not a dependency: checked where present
    jsonschema.validate(data, s)


def test_the_json_lists_claims_and_unchecked_connectors(tmp_path: Path) -> None:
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
  J2: {mates_device: Camera}
"""
    (tmp_path / "W009.yml").write_text(yml, encoding="utf-8")
    (tmp_path / "W009.meta.yaml").write_text(meta, encoding="utf-8")
    data = read_interfaces(tmp_path).data()
    assert data["claims"] == [
        {
            "device": "OBC",
            "box_connector": "J5",
            "pin": "1",
            "claimants": ["W009.yml J1", "W009.yml J3"],
        }
    ]
    assert data["unchecked"] == ["W009.yml J2 (Camera)"]


def test_another_suffix_is_an_error(project: Path, tmp_path: Path) -> None:
    with pytest.raises(ProjectError, match=r"\.tsv, \.csv, \.ods or \.json"):
        write_project(read_interfaces(project), tmp_path / "out.xlsx")


def test_the_schema_command_writes_the_interfaces_schema(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    assert cli.main(["schema", "--out", "s"]) == 0
    data = json.loads((tmp_path / "s" / schema.INTERFACES_FILE).read_text(encoding="utf-8"))
    assert data == schema.interfaces_schema()
    assert data["properties"]["format"] == {"const": "hds-interfaces"}


# ---- the command --------------------------------------------------------------------------------
def test_the_command_prints_the_json(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["wires", "--project", str(project), "--format", "json"]) == 0
    out, err = capsys.readouterr()
    assert json.loads(out) == read_interfaces(project).data()
    assert "22 connections to box pins in 4 harnesses" in err


def test_the_command_still_prints_the_tsv_by_default(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["wires", "--project", str(project)]) == 0
    assert capsys.readouterr().out == read_project(project).tsv()
    assert cli.main(["wires", "--project", str(project), "--format", "tsv"]) == 0
    assert capsys.readouterr().out == read_project(project).tsv()


@pytest.mark.parametrize("name", ["p.ods", "p.json"])
def test_the_command_writes_the_ods_and_the_json(
    project: Path, tmp_path: Path, name: str, capsys: pytest.CaptureFixture[str]
) -> None:
    before = snapshot(project)
    out = tmp_path / "out" / name
    assert cli.main(["wires", "--project", str(project), "--export", str(out)]) == 0
    assert f"wrote {out}" in capsys.readouterr().out
    result = read_interfaces(project)
    want = project_ods(result) if name.endswith(".ods") else result.json().encode("utf-8")
    assert out.read_bytes().replace(b"\r\n", b"\n") == want
    assert snapshot(project) == before  # the harness files and sidecars are not written


def test_the_command_gives_1_for_a_claim_with_json(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    shutil.copytree(FIX, tmp_path / "p")
    meta = (tmp_path / "p" / "W002.meta.yaml").read_text(encoding="utf-8")
    meta = meta.replace("mates_connector: J6", "mates_connector: J5")
    (tmp_path / "p" / "W002.meta.yaml").write_text(meta, encoding="utf-8")
    assert cli.main(["wires", "--project", str(tmp_path / "p"), "--format", "json"]) == 1
    out, err = capsys.readouterr()
    assert len(json.loads(out)["claims"]) == 2
    assert "claimed: OBC J5:1 is reached by W001.yml X1 and W002.yml X3" in err


@pytest.mark.parametrize(
    "extra",
    [
        ["--format", "json", "--export", "out.tsv"],
        ["--format", "tsv", "--export", "out.json"],
        ["--format", "tsv", "--export", "out.ods"],
    ],
)
def test_a_format_that_does_not_match_the_export_gives_2(
    project: Path, tmp_path: Path, extra: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    assert cli.main(["wires", "--project", str(project), *extra]) == 2
    assert not list(tmp_path.glob("out.*"))


def test_format_without_project_gives_2(project: Path, tmp_path: Path) -> None:
    out = str(tmp_path / "w.tsv")
    args = ["wires", str(project / "W001.yml"), "--export", out, "--format", "json"]
    assert cli.main(args) == 2


def test_the_example_project_renders_with_upstream_wireviz(tmp_path: Path) -> None:
    """The example project is pure WireViz (rule 3): each `.yml` parses with `wireviz.parse()`."""
    from wireviz import wireviz

    for path in sorted(FIX.glob("*.yml")):
        harness = wireviz.parse(path, return_types="harness")
        assert harness.connectors, path.name
