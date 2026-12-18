# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Cables in the connector library (`hds.library`): an entry file may hold cables; each entry
file parses and renders with upstream WireViz (CLAUDE.md rule 3); `add_cable` with the next free
name W<n>, `save_cable`, `search_library` by name or part number, and the command `library` for
cables. All entries are EXAMPLE data."""

from __future__ import annotations

import io
import shutil
from contextlib import redirect_stdout
from pathlib import Path
from typing import Any

import pytest
import yaml

from hds.cli import main
from hds.library import (
    CABLE_PLACE_ATTRS,
    KINDS,
    LibraryError,
    add_cable,
    load_library,
    save_cable,
    search_library,
)
from hds.meta import dump_meta
from hds.yaml_writer import DocError, HarnessDoc
from wireviz import wireviz

FIX = Path(__file__).parent / "fixtures"
needs_dot = pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz dot is missing")

CABLE: dict[str, Any] = {  # a cable entry with one set for each wire, so WireViz draws it
    "cables": {
        "W1": {
            "type": "Twisted pair (EXAMPLE)",
            "wirecount": 2,
            "colors": ["WH", "BU"],
            "gauge": "0.25 mm2",
            "pn": "CBL-EX-01",
            "mpn": "EX-TP-025",
        },
    },  # fmt: skip
    "connections": [[{"W1": [1]}], [{"W1": [2]}]],
}
CABLE_META: dict[str, Any] = {
    "wires": {"W1": {"1": {"part_id": "WIRE-EX-07", "twisted_group": "TP1"},
                     "2": {"part_id": "WIRE-EX-07", "twisted_group": "TP1"}}},
}  # fmt: skip
MIXED: dict[str, Any] = {  # a connector and a cable in one file
    "connectors": {"X1": {"type": "Terminal block (EXAMPLE)", "pins": [1, 2]}},
    "cables": {"L1": {"wirecount": 1, "colors": ["RD"], "gauge": "0.5 mm2"}},
    "connections": [[{"X1": [1]}, {"L1": [1]}]],
}


def write(path: Path, data: dict[str, Any], meta: dict[str, Any] | None = None) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    if meta is not None:
        path.with_name(path.stem + ".meta.yaml").write_text(yaml.safe_dump(meta), "utf-8")
    return path


@pytest.fixture
def lib(tmp_path: Path) -> Path:
    folder = tmp_path / "lib"
    write(folder / "tp025.yml", CABLE, CABLE_META)
    write(folder / "mixed.yml", MIXED)
    shutil.copy(FIX / "library" / "dsub9_female.yml", folder / "dsub9_female.yml")
    shutil.copy(FIX / "library" / "dsub9_female.meta.yaml", folder / "dsub9_female.meta.yaml")
    return folder


@pytest.fixture
def bench(tmp_path: Path) -> Path:
    for name in ("bench.yml", "bench.meta.yaml"):
        shutil.copy(FIX / name, tmp_path / name)
    return tmp_path / "bench.yml"


def upstream(path: Path) -> tuple[set[str], set[str]]:
    """The connectors and cables that standard upstream WireViz makes of the file `path`."""
    with redirect_stdout(io.StringIO()):
        harness = wireviz.parse(path, return_types="harness")
    return set(harness.connectors), set(harness.cables)


# ---- entry files with cables --------------------------------------------------------------------
def test_a_cable_entry_and_a_mixed_entry_parse_upstream(lib: Path) -> None:
    assert upstream(lib / "tp025.yml") == (set(), {"W1"})
    assert upstream(lib / "mixed.yml") == ({"X1"}, {"L1"})


@needs_dot
@pytest.mark.parametrize("stem", ["tp025", "mixed"])
def test_a_cable_entry_renders_with_wireviz(lib: Path, tmp_path: Path, stem: str) -> None:
    out = tmp_path / "out"
    assert main(["render", str(lib / f"{stem}.yml"), "-o", str(out), "--format", "svg"]) == 0
    assert "<svg" in (out / f"{stem}.svg").read_text(encoding="utf-8")


def test_the_library_reads_cables_with_their_wire_data(lib: Path) -> None:
    library = load_library(lib)
    assert library.cable_names() == ["mixed:L1", "tp025"]
    assert library.names() == ["dsub9_female", "mixed:X1"]  # the connectors stay as they were
    tp = library.find_cable("tp025")
    assert (tp.cable, tp.type, tp.wirecount, tp.gauge) == ("W1", "Twisted pair (EXAMPLE)", 2,
                                                           "0.25 mm2")  # fmt: skip
    assert tp.part_numbers() == ["CBL-EX-01", "EX-TP-025", "WIRE-EX-07"]
    assert library.find_any("tp025") is tp
    with pytest.raises(LibraryError, match="is a cable, not a connector"):
        library.find("tp025")


def test_a_file_with_no_connector_and_no_cable_is_a_device_with_no_ports(tmp_path: Path) -> None:
    """HF2-21 (R54): the last port removed on the System tab leaves such a file."""
    write(tmp_path / "empty.yml", {"connectors": {}, "connections": []})
    library = load_library(tmp_path)
    assert library.problems == [] and library.empty == [tmp_path / "empty.yml"]
    assert library.entries == [] and library.cables == []


# ---- add ----------------------------------------------------------------------------------------
def test_add_cable_uses_the_next_free_name_and_copies_the_wire_data(lib: Path, bench: Path) -> None:
    doc = HarnessDoc.load(bench)  # the bench has W1, W2 and W3
    entry = load_library(lib).find_cable("tp025")
    assert add_cable(doc, entry) == "W4"
    assert doc.cables["W4"] == CABLE["cables"]["W1"]
    assert {w: r.to_dict() for w, r in doc.meta.wires["W4"].items()} == {
        "1": {"part_id": "WIRE-EX-07", "twisted_group": "TP1"},
        "2": {"part_id": "WIRE-EX-07", "twisted_group": "TP1"},
    }
    assert add_cable(doc, entry, "TP9") == "TP9"
    doc.save(bench)
    upstream(bench)  # the harness stays pure WireViz (it draws a cable once a wire uses it)
    assert {"W4", "TP9"} <= set(yaml.safe_load(bench.read_text(encoding="utf-8"))["cables"])


def test_add_cable_is_all_or_nothing(lib: Path, bench: Path) -> None:
    doc = HarnessDoc.load(bench)
    entry = load_library(lib).find_cable("tp025")
    before = (dict(doc.cables), dump_meta(doc.meta))
    for name, message in (("W1", "is taken"), ("J1", "is taken"), ("a b", "cannot be a name")):
        with pytest.raises(DocError, match=message):
            add_cable(doc, entry, name)
    assert (dict(doc.cables), dump_meta(doc.meta)) == before


# ---- save ---------------------------------------------------------------------------------------
def test_save_cable_writes_pure_wireviz_without_the_place_attributes(
    bench: Path, tmp_path: Path
) -> None:
    doc = HarnessDoc.load(bench)
    yml, meta = save_cable(doc, "W1", tmp_path / "out", "red05")
    assert yml == tmp_path / "out" / "red05.yml" and meta is not None
    assert yml.read_text(encoding="utf-8").startswith("# Cable red05 of the connector library.")
    data = yaml.safe_load(yml.read_text(encoding="utf-8"))
    assert data["cables"] == {"W1": {"wirecount": 1, "colors": ["RD"], "gauge": "0.5 mm2"}}
    assert not set(CABLE_PLACE_ATTRS) & set(data["cables"]["W1"])
    assert data["connections"] == [[{"W1": [1]}]]
    assert upstream(yml) == (set(), {"W1"})
    side = yaml.safe_load(meta.read_text(encoding="utf-8"))
    assert side == {"wires": {"W1": {"1": {"part_id": "WIRE-EX-01"}}}}  # not its label


def test_save_cable_round_trip(bench: Path, tmp_path: Path) -> None:
    doc = HarnessDoc.load(bench)
    save_cable(doc, "C1", tmp_path / "out")
    entry = load_library(tmp_path / "out").find_cable("C1")
    again = HarnessDoc.load(bench)
    cid = add_cable(again, entry)
    assert cid == "W4"
    want = {k: v for k, v in doc.cables["C1"].items() if k not in CABLE_PLACE_ATTRS}
    assert again.cables[cid] == want
    assert again.meta.wires[cid]["1"].twisted_group == "TP1"
    with pytest.raises(LibraryError, match="has an entry C1"):
        save_cable(doc, "C1", tmp_path / "out")
    save_cable(doc, "C1", tmp_path / "out", replace_entry=True)
    with pytest.raises(DocError, match="There is no cable J1"):
        save_cable(doc, "J1", tmp_path / "out")


# ---- search -------------------------------------------------------------------------------------
def test_search_by_name_or_part_number(lib: Path) -> None:
    library = load_library(lib)

    def found(text: str) -> list[tuple[str, str]]:
        return [(i.kind, i.name) for i in search_library(library, text)]

    assert set(KINDS) == {"device", "connector", "cable"}
    assert found("") == [
        ("connector", "dsub9_female"),
        ("connector", "mixed:X1"),  # no device row: the file holds one connector
        ("cable", "mixed:L1"),
        ("cable", "tp025"),
    ]
    assert found("cbl-ex-01") == [("cable", "tp025")]  # pn, case ignored
    assert found("EX-TP-025") == [("cable", "tp025")]  # mpn
    assert found("WIRE-EX-07") == [("cable", "tp025")]  # part_id of a wire in the sidecar
    assert found("tp025") == [("cable", "tp025")]
    assert found("nothing") == []
    assert library.search("tp025") == []  # the connector search of the Workbench is unchanged


def test_search_finds_a_connector_by_its_part_numbers(tmp_path: Path) -> None:
    data = {"connectors": {"J1": {"pins": [1], "pn": "CONN-EX-PN", "mpn": "EX-MPN-9"}},
            "connections": [["J1"]]}  # fmt: skip
    write(tmp_path / "pn.yml", data, {"connectors": {"J1": {"part_id": "CONN-EX-ID"}}})
    library = load_library(tmp_path)
    for text in ("conn-ex-pn", "EX-MPN-9", "CONN-EX-ID"):
        assert [i.name for i in search_library(library, text)] == ["pn"], text


# ---- the command line ---------------------------------------------------------------------------
def test_cli_list_shows_the_kind_and_searches(
    lib: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["library", "list", "--dir", str(lib)]) == 0
    out = capsys.readouterr().out.splitlines()
    assert "cable     tp025: Twisted pair (EXAMPLE); 2 wires; gauge 0.25 mm2; part CBL-EX-01, "\
           "EX-TP-025, WIRE-EX-07" in out  # fmt: skip
    assert "device    mixed: 1 connector" not in out  # a device needs more than one item
    assert "cable     mixed:L1: no type; 1 wire; gauge 0.5 mm2" in out
    assert main(["library", "list", "--dir", str(lib), "--search", "WIRE-EX-07"]) == 0
    assert capsys.readouterr().out.splitlines() == [
        "cable     tp025: Twisted pair (EXAMPLE); 2 wires; gauge 0.25 mm2; part CBL-EX-01, "
        "EX-TP-025, WIRE-EX-07"
    ]
    assert main(["library", "list", "X", "--dir", str(lib), "--search", "Y"]) == 2


def test_cli_add_and_save_a_cable(
    lib: Path, bench: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["library", "add", "tp025", str(bench), "--dir", str(lib)]) == 0
    assert "added the cable W4 from the library entry tp025" in capsys.readouterr().out
    assert HarnessDoc.load(bench).cables["W4"]["pn"] == "CBL-EX-01"
    out = tmp_path / "saved"
    assert main(["library", "save", str(bench), "W4", "--dir", str(out), "--name", "tp"]) == 0
    assert upstream(out / "tp.yml") == (set(), {"W4"})
    assert main(["library", "save", str(bench), "J2", "--dir", str(out), "--name", "j2"]) == 0
    assert upstream(out / "j2.yml") == ({"J2"}, set())
    assert main(["library", "add", "nothing", str(bench), "--dir", str(lib)]) == 1
