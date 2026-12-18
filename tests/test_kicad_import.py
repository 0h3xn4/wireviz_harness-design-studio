# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""A device of the connector library from a KiCad netlist (`hds.library`): the S-expression
reader (`hds.sexpr`), the netlist versions "E" (KiCad 6 to 9) and "D" (KiCad 5), the connector
parts and their pins, the pre-set ticks, the mapping of a pin, the strict `kicad` settings of
`config/library.json`, the command `library import-kicad`, and a pure WireViz device file that
upstream `wireviz.parse()` reads (rule 3). Only the local file is read (rule 6); no value is
invented (rule 5): `level` stays empty and `direction` comes only from the pin type.

The boards EXAMPLE_OBC and EXAMPLE_OBC_V5 and all their values are EXAMPLE data, not a real
design."""

from __future__ import annotations

import io
import json
import shutil
from contextlib import redirect_stdout
from pathlib import Path

import pytest
import yaml

import hds.library.device_import as device_import
from hds.cli import main
from hds.config import (
    LIBRARY_KEYS,
    ConfigError,
    KicadSettings,
    library_json_schema,
    library_kicad,
)
from hds.library import (
    NOT_CONNECTED,
    DeviceConnector,
    DevicePin,
    KicadError,
    KicadPin,
    LibraryError,
    device_doc,
    import_kicad,
    kicad_default_selection,
    kicad_device_connectors,
    kicad_unticked_reason,
    load_library,
    net_function,
    read_kicad_netlist,
    save_device,
)
from hds.pin_rows import natural_key
from hds.sexpr import MAX_DEPTH, SexprError, read_sexpr
from wireviz import wireviz

FIX = Path(__file__).parent / "fixtures" / "kicad"
V6 = FIX / "example_obc_v6.net"
V5 = FIX / "example_obc_v5.net"
SETTINGS = KicadSettings(interface_field="Interface", pn_field="PN")
needs_dot = pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz dot is missing")


def write(tmp_path: Path, text: str, name: str = "board.net") -> Path:
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def library_json(folder: Path, data: dict[str, object]) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "library.json").write_text(json.dumps(data), encoding="utf-8")
    return folder


# ---- the S-expression reader --------------------------------------------------------------------


def test_the_reader_reads_strings_atoms_lists_and_lines() -> None:
    tree = read_sexpr('(export (version "E")\n  (a "x \\"y\\" \\\\ z" b-1 ~)\n  (c))\n')
    assert tree == ["export", ["version", "E"], ["a", 'x "y" \\ z', "b-1", "~"], ["c"]]
    assert tree.head == "export" and tree.text("version") == "E"
    a = tree.first("a")
    assert a is not None and a.line == 2 and tree.lists("c")[0].line == 3
    assert tree.first("none") is None and tree.text("c") is None


@pytest.mark.parametrize(
    ("text", "line", "message"),
    [
        ("(a\n(b)", 2, "a list does not close"),
        ("(a))", 1, "there is text after the end"),
        ("(a)\n(b)", 2, "there is text after the end"),
        ('(a\n "b)', 2, "a string does not end"),
        ("a (b)", 1, "does not start with"),
        (")", 1, "closes no list"),
        ("  \n", 1, "holds no expression"),
    ],
)
def test_the_reader_names_the_line_of_a_problem(text: str, line: int, message: str) -> None:
    with pytest.raises(SexprError, match=message) as info:
        read_sexpr(text)
    assert info.value.line == line


def test_the_reader_has_a_depth_limit_and_no_recursion() -> None:
    assert len(read_sexpr("(" * MAX_DEPTH + ")" * MAX_DEPTH)) == 1
    with pytest.raises(SexprError, match="nested deeper than 64"):
        read_sexpr("(" * 100_000 + ")" * 100_000)  # no RecursionError


# ---- reading a netlist --------------------------------------------------------------------------


def test_a_version_e_netlist_gives_only_the_connector_parts() -> None:
    board = read_kicad_netlist(V6)
    assert board.title == "EXAMPLE_OBC" and board.source == V6
    assert [c.ref for c in board.connectors] == ["J1", "J2", "J101", "J102"]  # no R1, no U1
    j1, _j2, j101, j102 = board.connectors
    assert j1.fields == {"Interface": "Interdeck (EXAMPLE)", "Offboard": "no"}  # no Footprint
    assert j101.value == "D-sub 9 female (EXAMPLE)" and j101.footprint == "EXAMPLE:DSUB-9_Female"
    assert [p.num for p in j101.pins] == [str(n) for n in range(1, 11)]  # natural order
    pins = {p.num: p for p in j101.pins}
    assert pins["7"] == KicadPin("7", "CANH", "/CAN_H", "bidirectional")
    assert pins["1"] == KicadPin("1", None, None, "passive")  # "~", no net
    assert pins["4"] == KicadPin("4", None, "unconnected-(J101-Pad4)", "passive")  # +no_connect
    assert pins["6"].net == "/Power/VBAT" and pins["10"].name == "SHIELD"
    assert j102.pins[-1] == KicadPin("MP", "MOUNT", "/CHASSIS", "passive")  # not in its symbol
    assert j102.fields["Interface"] == 'Debug "UART" (EXAMPLE)'


def test_a_version_d_netlist_of_kicad_5_reads_the_same_way() -> None:
    board = read_kicad_netlist(V5)
    assert board.title == "EXAMPLE_OBC_V5"
    assert [c.ref for c in board.connectors] == ["J1", "J101"]
    j101 = board.connectors[1]
    assert j101.fields == {"Interface": "CAN (EXAMPLE)", "PN": "EX-DSUB9-F"}
    # the symbol is an alias (DB9_Female of DB9); KiCad 5 nodes have no pin type
    assert [(p.num, p.name, p.net, p.pintype) for p in j101.pins] == [
        ("1", None, "Net-(J101-Pad1)", "passive"),
        ("2", "RXD", "/RX", "input"),
        ("3", "TXD", "unconnected-(J101-Pad3)", "output"),
        ("5", "GND", "GND", "power_in"),
        ("7", "CANH", "/CAN_H", "BiDi"),
    ]
    [con] = kicad_device_connectors(board, ["J101"], SETTINGS)
    assert con.pins[4].direction == "bidir"  # BiDi: the KiCad 5 name of bidirectional


def test_the_reference_patterns_choose_the_candidates() -> None:
    board = read_kicad_netlist(V6, KicadSettings(references=("J1*", "R*")))
    assert [c.ref for c in board.connectors] == ["J1", "J101", "J102", "R1"]
    assert read_kicad_netlist(V6, KicadSettings(references=("j*",))).connectors == ()  # case


def test_a_part_without_a_symbol_takes_the_pins_of_its_nodes(tmp_path: Path) -> None:
    path = write(
        tmp_path,
        '(export (version "E") (components (comp (ref "P3") (value "X") '
        '(libsource (lib "L") (part "none"))))\n'
        '(nets (net (code "1") (name "/S") (node (ref "P3") (pin "10") (pintype "output")))\n'
        '(net (code "2") (name "/T") (node (ref "P3") (pin "2")))))',
    )
    board = read_kicad_netlist(path)
    assert board.title is None
    assert board.connectors[0].pins == (
        KicadPin("2", None, "/T", None),
        KicadPin("10", None, "/S", "output"),
    )


def test_natural_order() -> None:
    names = ["A10", "10", "B1", "2", "A2", "1", "SH", "a1"]
    assert sorted(names, key=natural_key) == ["1", "2", "10", "a1", "A2", "A10", "B1", "SH"]


# ---- what is not a netlist ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ('(kicad_sch (version 20231120) (generator "eeschema"))', "a KiCad schematic, not a"),
        ('<?xml version="1.0"?>\n<export version="E"></export>', "an XML netlist"),
        ("( { EXAMPLE netlist of another tool }\n ( J1 DB9 \n", "line 3: a list does not"),
        ("# EXAMPLE\nJ1 1 /CAN_H\n", "not a KiCad netlist"),
        ('(export (version "F"))', "line 1: the netlist version is F"),
        ("(export (design))", "the netlist version is not given"),
        ("(netlist (version E))", "not a KiCad netlist"),
    ],
)
def test_another_file_is_refused_and_tells_how_to_export(
    tmp_path: Path, text: str, message: str
) -> None:
    path = write(tmp_path, text)
    with pytest.raises(KicadError, match=message) as info:
        read_kicad_netlist(path)
    assert str(info.value).startswith("board.net")
    if "line 3" not in message:
        assert "File > Export > Netlist" in str(info.value) or "version" in message
        assert "kicad-cli sch export netlist" in str(info.value) or "version" in message


def test_a_large_deep_or_binary_file_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    deep = write(tmp_path, "(export " + "(a " * 70 + ")" * 71)
    with pytest.raises(
        KicadError, match=r"board\.net, line 1: the lists are nested deeper than 64"
    ):
        read_kicad_netlist(deep)
    binary = tmp_path / "bin.net"
    binary.write_bytes(b"(export \xff\xfe)")
    with pytest.raises(KicadError, match="not UTF-8"):
        read_kicad_netlist(binary)
    monkeypatch.setattr(device_import, "MAX_NETLIST_BYTES", 100)
    with pytest.raises(KicadError, match="larger than 50 MB"):
        read_kicad_netlist(V6)
    assert isinstance(KicadError("x"), LibraryError)


def test_a_reference_twice_or_a_pin_in_two_nets_is_an_error(tmp_path: Path) -> None:
    twice = write(
        tmp_path,
        '(export (version "E")\n(components\n(comp (ref "J?"))\n(comp (ref "J?"))))',
    )
    with pytest.raises(KicadError, match=r"line 4: the reference J\? is there twice"):
        read_kicad_netlist(twice)
    two = write(
        tmp_path,
        '(export (version "E") (components (comp (ref "J1")))\n(nets\n'
        '(net (name "/A") (node (ref "J1") (pin "1")))\n'
        '(net (name "/B") (node (ref "J1") (pin "1")))))',
        "two.net",
    )
    with pytest.raises(KicadError, match=r"two\.net, line 4: the pin J1\.1 is in two nets"):
        read_kicad_netlist(two)


# ---- the ticks ----------------------------------------------------------------------------------


def test_the_default_selection_uses_only_the_settings() -> None:
    board = read_kicad_netlist(V6)
    assert kicad_default_selection(board, KicadSettings()) == ["J1", "J2", "J101", "J102"]
    assert kicad_default_selection(board, KicadSettings(), ["J1", "J2"]) == ["J101", "J102"]
    assert kicad_default_selection(board, KicadSettings(), ["J?"]) == ["J101", "J102"]
    fp = KicadSettings(exclude_footprints=("EXAMPLE:TestPoint*",))
    assert kicad_default_selection(board, fp, ["J1"]) == ["J2", "J101"]
    # select_field: "Yes" is set; "no", "" and a missing field are not
    sel = KicadSettings(select_field="Offboard")
    assert kicad_default_selection(board, sel) == ["J101"]
    reasons = {c.ref: kicad_unticked_reason(c, fp, ["J1"]) for c in board.connectors}
    assert reasons == {
        "J1": "exclude of library.json",
        "J2": None,
        "J101": None,
        "J102": "exclude_footprints of library.json",
    }
    assert kicad_unticked_reason(board.connectors[1], sel) == "the field Offboard is not set"


# ---- the mapping of a pin -----------------------------------------------------------------------


def test_net_function() -> None:
    assert net_function("/CAN_H") == "CAN_H"
    assert net_function("/Power/VBAT") == "VBAT"
    assert net_function("GND") == "GND"
    assert net_function("/A{slash}B") == "A/B"
    for auto in (None, "", "Net-(J101-Pad9)", "/Sub/Net-(R1-Pad1)", "unconnected-(J1-Pad4)"):
        assert net_function(auto) is None


def test_the_pins_map_to_device_pins_without_invented_values() -> None:
    board = read_kicad_netlist(V6)
    j101, j102 = kicad_device_connectors(board, ["J102", "J101", "J101"], SETTINGS)  # board order
    assert (j101.id, j101.interface, j101.type, j101.pn) == (
        "J101",
        "CAN and UART (EXAMPLE)",
        "D-sub 9 female (EXAMPLE)",
        "EX-DSUB9-F",
    )
    pins = {p.pin: p for p in j101.pins}
    assert pins["2"] == DevicePin("2", function="UART_RX", direction="in", description="RXD")
    assert pins["3"] == DevicePin("3", function="UART_TX", direction="out", description="TXD")
    assert pins["7"] == DevicePin("7", function="CAN_H", direction="bidir", description="CANH")
    assert pins["5"] == DevicePin("5", function="GND", description="GND")  # power_in: none
    assert pins["6"] == DevicePin("6", function="VBAT")  # sheet path dropped
    assert pins["1"] == DevicePin("1", description=NOT_CONNECTED)  # no net
    assert pins["4"] == DevicePin("4", description=NOT_CONNECTED)  # unconnected-(...)
    assert pins["9"] == DevicePin("9")  # an automatic net; the name is the number
    assert pins["10"] == DevicePin("10", function="CHASSIS", description="SHIELD")  # the shield
    assert all(p.level is None for p in j101.pins)
    assert j102.pn is None and j102.interface == 'Debug "UART" (EXAMPLE)'
    j1 = kicad_device_connectors(board, ["J1"], SETTINGS)[0]
    assert j1.pins[3] == DevicePin("4", description=f"Pin_4; {NOT_CONNECTED}")


def test_type_field_chooses_the_wireviz_type() -> None:
    board = read_kicad_netlist(V6)

    def first_type(settings: KicadSettings) -> str | None:
        return kicad_device_connectors(board, ["J101"], settings)[0].type

    assert first_type(KicadSettings()) == "D-sub 9 female (EXAMPLE)"
    assert first_type(KicadSettings(type_field="Footprint")) == "EXAMPLE:DSUB-9_Female"
    assert first_type(KicadSettings(type_field="PN")) == "EX-DSUB9-F"
    assert first_type(KicadSettings(type_field="Missing")) is None
    plain = kicad_device_connectors(board, ["J101"], KicadSettings())[0]
    assert plain.interface is None and plain.pn is None


def test_no_ref_or_an_unknown_ref_is_an_error() -> None:
    board = read_kicad_netlist(V6)
    with pytest.raises(KicadError, match="choose at least one connector"):
        kicad_device_connectors(board, [], SETTINGS)
    with pytest.raises(KicadError, match="no connector part R1; the connector parts are J1, J2"):
        kicad_device_connectors(board, ["J101", "R1"], SETTINGS)


# ---- the device file ----------------------------------------------------------------------------


def test_import_kicad_writes_a_pure_wireviz_device(tmp_path: Path) -> None:
    lib = tmp_path / "lib"
    yml, side = import_kicad(V6, lib, "OBC", settings=SETTINGS, exclude=["J1", "J2"])
    assert side is not None
    data = yaml.safe_load(yml.read_text(encoding="utf-8"))
    assert set(data) == {"connectors", "connections"}
    assert data["connectors"]["J101"] == {
        "type": "D-sub 9 female (EXAMPLE)",
        "pn": "EX-DSUB9-F",
        "pins": list(range(1, 11)),
    }
    assert data["connectors"]["J102"]["pins"] == [1, 2, 3, 4, "MP"]
    assert data["connections"] == [["J101"], ["J102"]]
    with redirect_stdout(io.StringIO()):
        harness = wireviz.parse(yml, return_types="harness")
    assert set(harness.connectors) == {"J101", "J102"}
    meta = yaml.safe_load(side.read_text(encoding="utf-8"))
    assert meta["connectors"]["J101"] == {"interface": "CAN and UART (EXAMPLE)"}
    assert meta["pins"]["J101"]["7"] == {
        "function": "CAN_H",
        "direction": "bidir",
        "description": "CANH",
    }
    entry = load_library(lib).find("OBC:J101")
    assert entry.part_numbers() == ["EX-DSUB9-F"] and entry.pin("2").direction == "in"


def test_import_kicad_with_refs_and_errors_write_nothing(tmp_path: Path) -> None:
    yml, _side = import_kicad(V5, tmp_path / "a", "OBC5", refs=["J1"])
    assert list(yaml.safe_load(yml.read_text(encoding="utf-8"))["connectors"]) == ["J1"]
    lib = tmp_path / "b"
    with pytest.raises(KicadError, match="no connector part starts ticked"):
        import_kicad(V6, lib, "OBC", exclude=["J*"])
    with pytest.raises(KicadError, match="no connector part U1"):
        import_kicad(V6, lib, "OBC", refs=["U1"])
    with pytest.raises(LibraryError, match="cannot be an entry name"):
        import_kicad(V6, lib, "bad name")
    assert not lib.exists()
    import_kicad(V6, lib, "OBC")
    with pytest.raises(LibraryError, match="The library has an entry OBC"):
        import_kicad(V6, lib, "OBC")
    import_kicad(V6, lib, "OBC", refs=["J101"], replace_device=True)
    assert [e.connector for e in load_library(lib).entries] == ["J101"]


def test_device_doc_writes_pn_only_when_given() -> None:
    doc = device_doc([DeviceConnector("J1", pins=(DevicePin("1"),), pn="EX-1")])
    assert doc.connectors["J1"] == {"pn": "EX-1", "pins": [1]}
    assert "pn" not in device_doc([DeviceConnector("J1", pins=(DevicePin("1"),))]).connectors["J1"]


@needs_dot
def test_a_kicad_device_renders_with_wireviz(tmp_path: Path) -> None:
    yml, _side = save_device(
        tmp_path, "OBC", kicad_device_connectors(read_kicad_netlist(V6), ["J101"], SETTINGS)
    )
    with redirect_stdout(io.StringIO()):
        wireviz.parse(yml, output_formats=("svg",), output_dir=tmp_path)
    assert (tmp_path / "OBC.svg").stat().st_size > 0


# ---- config/library.json "kicad" -----------------------------------------------------------------


def test_library_kicad_reads_the_settings(tmp_path: Path) -> None:
    assert library_kicad(None) == KicadSettings() and library_kicad(tmp_path) == KicadSettings()
    assert (
        KicadSettings().references == ("J*", "P*", "X*") and KicadSettings().type_field == "Value"
    )
    library_json(tmp_path, {"placeholder": True, "kicad": {"select_field": "Offboard"}})
    assert library_kicad(tmp_path) == KicadSettings()
    library_json(
        tmp_path,
        {
            "kicad": {
                "references": ["J*", "CN*"],
                "exclude_footprints": [],
                "select_field": "Offboard",
                "interface_field": "Interface",
                "type_field": "Footprint",
                "pn_field": "PN",
            }
        },
    )
    assert library_kicad(tmp_path) == KicadSettings(
        ("J*", "CN*"), (), "Offboard", "Interface", "Footprint", "PN"
    )
    library_json(tmp_path, {"exclude": ["J1"], "kicad": {}})
    assert library_kicad(tmp_path) == KicadSettings()


@pytest.mark.parametrize(
    ("kicad", "message"),
    [
        ([], "kicad: give an object"),
        ({"refs": ["J*"]}, "kicad.refs: unknown key"),
        ({"references": []}, "kicad.references: give a list"),
        ({"references": "J*"}, "kicad.references: give a list"),
        ({"exclude_footprints": [" X"]}, "kicad.exclude_footprints: give a list"),
        ({"select_field": ""}, "kicad.select_field: give a field name"),
        ({"type_field": None}, "kicad.type_field: give a field name"),
        ({"pn_field": 3}, "kicad.pn_field: give a field name"),
    ],
)
def test_library_json_kicad_is_strict(tmp_path: Path, kicad: object, message: str) -> None:
    library_json(tmp_path, {"folder": "lib", "kicad": kicad})
    with pytest.raises(ConfigError, match=message):
        library_kicad(tmp_path)
    assert main(["config", str(tmp_path)]) == 1


def test_the_schema_has_the_kicad_settings() -> None:
    schema = library_json_schema()
    assert (
        "kicad" in LIBRARY_KEYS and schema["properties"]["kicad"]["additionalProperties"] is False
    )
    assert sorted(schema["properties"]["kicad"]["properties"]) == sorted(
        KicadSettings.__dataclass_fields__
    )


def test_config_dir_checks_library_json(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    library_json(tmp_path, {"folder": "lib", "kicad": {"interface_field": "Interface"}})
    assert main(["config", str(tmp_path)]) == 0
    assert "checked library.json" in capsys.readouterr().out


# ---- the command line ---------------------------------------------------------------------------


def run(args: list[str], capsys: pytest.CaptureFixture[str]) -> tuple[int, str, str]:
    code = main(args)
    out, err = capsys.readouterr()
    return code, out, err


def test_cli_list_writes_nothing(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    config = library_json(
        tmp_path / "config",
        {"folder": "../lib", "exclude": ["J1", "J2"], "kicad": {"select_field": "Offboard"}},
    )
    code, out, _ = run(
        ["library", "import-kicad", str(V6), "--list", "--config", str(config)], capsys
    )
    assert code == 0
    lines = out.splitlines()
    assert lines[0] == "example_obc_v6.net: EXAMPLE_OBC; 4 connector parts"
    assert lines[1] == (
        "  J1: ticked no (exclude of library.json); value Interdeck 2x02 (EXAMPLE); "
        "footprint EXAMPLE:Interdeck_2x02; 4 pins"
    )
    assert lines[3].startswith("  J101: ticked yes; value D-sub 9 female (EXAMPLE);")
    assert lines[4].startswith("  J102: ticked no (the field Offboard is not set);")
    assert not (tmp_path / "lib").exists()


def test_cli_import_kicad(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    config = library_json(
        tmp_path / "config",
        {"folder": "../lib", "exclude": ["J1", "J2"], "kicad": {"pn_field": "PN"}},
    )
    code, out, _ = run(
        ["library", "import-kicad", str(V6), "--name", "OBC", "--config", str(config)], capsys
    )
    assert code == 0, out
    assert out.splitlines()[:2] == [
        "imported J101, J102 from example_obc_v6.net as the device OBC",
        "left out: J1, J2",
    ]
    assert "pn: EX-DSUB9-F" in (tmp_path / "lib" / "OBC.yml").read_text(encoding="utf-8")
    lib = tmp_path / "other"
    code, out, _ = run(
        ["library", "import-kicad", str(V6), "--name", "ALL", "--library", str(lib), "--all"],
        capsys,
    )
    assert code == 0 and "left out" not in out
    assert [e.connector for e in load_library(lib).entries] == ["J1", "J2", "J101", "J102"]
    code, out, _ = run(
        [
            "library", "import-kicad", str(V5), "--name", "ONE", "--dir", str(lib),
            "--connector", "J101",
        ],
        capsys,
    )  # fmt: skip
    assert code == 0 and "left out: J1" in out


@pytest.mark.parametrize(
    ("args", "code", "message"),
    [
        (["--name", "X", "--dir", "L", "--all", "--connector", "J1"], 2, "not both"),
        (["--dir", "L"], 2, "give the device name"),
        (["--name", "X"], 2, "give the library folder"),
        (["--name", "X", "--dir", "L", "--connector", "R1"], 1, "no connector part R1"),
    ],
)
def test_cli_import_kicad_errors(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], args: list[str], code: int, message: str
) -> None:
    args = [str(tmp_path / a) if a == "L" else a for a in args]
    got, _out, err = run(["library", "import-kicad", str(V6), *args], capsys)
    assert got == code and message in err
    assert not (tmp_path / "L").exists()
    bad = write(tmp_path, "(kicad_sch)", "board.kicad_sch")
    got, _out, err = run(["library", "import-kicad", str(bad), "--list"], capsys)
    assert got == 1 and "not a netlist" in err
