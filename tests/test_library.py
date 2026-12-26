# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The connector library (`hds.library`, REQ-LIB-03): a folder of pure WireViz entry files with
their sidecar pin data; list, add with the next free name, save; the command `library`; the
optional `config/library.json`. Each entry file that a test writes parses with upstream
`wireviz.parse()` (CLAUDE.md rule 3)."""

from __future__ import annotations

import io
import json
import shutil
from contextlib import redirect_stdout
from pathlib import Path

import pytest
import yaml

from hds.adapter import HarnessError
from hds.cli import main
from hds.config import ConfigError, library_folder
from hds.library import (
    LibraryError,
    add_entry,
    check_name,
    load_library,
    prefix_of,
    save_entry,
)
from hds.meta import PART_FIELDS, ConnectorMeta
from hds.yaml_writer import HarnessDoc
from wireviz import wireviz

FIX = Path(__file__).parent / "fixtures"
EXAMPLE_LIBRARY = FIX / "library"
needs_dot = pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz dot is missing")


@pytest.fixture
def bench(tmp_path: Path) -> Path:
    for name in ("bench.yml", "bench.meta.yaml"):
        shutil.copy(FIX / name, tmp_path / name)
    return tmp_path / "bench.yml"


def upstream_connectors(path: Path) -> set[str]:
    """The connectors that standard upstream WireViz makes of the file `path`."""
    with redirect_stdout(io.StringIO()):
        harness = wireviz.parse(path, return_types="harness")
    return set(harness.connectors)


# ---- save -------------------------------------------------------------------------------------
def test_a_saved_entry_is_pure_wireviz_and_parses_upstream(bench: Path, tmp_path: Path) -> None:
    doc = HarnessDoc.load(bench)
    yml, meta = save_entry(doc, "J2", tmp_path / "lib", "dsub5")
    assert yml == tmp_path / "lib" / "dsub5.yml" and meta is not None
    data = yaml.safe_load(yml.read_text(encoding="utf-8"))
    assert set(data) == {"connectors", "connections"}
    assert data["connectors"] == {"J2": doc.connectors["J2"]}
    assert data["connections"] == [["J2"]]
    assert upstream_connectors(yml) == {"J2"}


def test_a_saved_entry_keeps_the_pin_data_and_the_part_fields_only(
    bench: Path, tmp_path: Path
) -> None:
    doc = HarnessDoc.load(bench)
    _, meta = save_entry(doc, "J1", tmp_path)
    assert meta is not None
    side = yaml.safe_load(meta.read_text(encoding="utf-8"))
    # bench J1 has mates_device, mates_connector, icd_doc, icd_version: they stay in the harness
    assert side["connectors"] == {"J1": {"length_to": "rear", "part_id": "CONN-EX-01"}}
    assert set(side["pins"]["J1"]) == {"1", "2"}
    assert side["pins"]["J1"]["1"]["direction"] == "out"
    assert set(PART_FIELDS) <= set(ConnectorMeta.CHECKS)


def test_an_entry_without_data_has_no_sidecar(bench: Path, tmp_path: Path) -> None:
    yml, meta = save_entry(HarnessDoc.load(bench), "S1", tmp_path, "splice")
    assert meta is None and not (tmp_path / "splice.meta.yaml").exists()
    assert upstream_connectors(yml) == {"S1"}


def test_a_taken_name_is_replaced_only_on_request(bench: Path, tmp_path: Path) -> None:
    doc = HarnessDoc.load(bench)
    save_entry(doc, "J1", tmp_path, "dsub")
    with pytest.raises(LibraryError, match="has an entry dsub"):
        save_entry(doc, "J2", tmp_path, "dsub")
    save_entry(doc, "J2", tmp_path, "dsub", replace_entry=True)
    assert load_library(tmp_path).find("dsub").pins == ("1", "2", "3", "4", "5")
    assert upstream_connectors(tmp_path / "dsub.yml") == {"J2"}


@pytest.mark.parametrize("name", ["", "a/b", "..", "x.meta", "a b", "-", ".hidden", "end."])
def test_a_bad_entry_name_is_refused(name: str) -> None:
    if name == "-":
        assert check_name(name) == "-"
        return
    with pytest.raises(LibraryError, match="cannot be an entry name"):
        check_name(name)


def test_saving_an_unknown_connector_is_an_error(bench: Path, tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="no connector J9"):
        save_entry(HarnessDoc.load(bench), "J9", tmp_path)
    assert not list(tmp_path.glob("J9*"))


# ---- list ---------------------------------------------------------------------------------------
def test_the_example_library_lists_one_entry_per_connector() -> None:
    lib = load_library(EXAMPLE_LIBRARY)
    assert lib.names() == ["dsub9_female", "terminal_pair:X1", "terminal_pair:TP"]
    assert not lib.problems
    dsub = lib.find("dsub9_female")
    assert dsub.signals["3"] == "CAN_H" and "5" not in dsub.signals
    assert dsub.pin("1").function == "Power out (EXAMPLE)"
    assert dsub.connector_meta.part_id == "EX-CONN-09"
    for path in EXAMPLE_LIBRARY.glob("*.yml"):
        assert upstream_connectors(path)


def test_search_matches_each_word_in_name_type_part_and_pin_labels() -> None:
    lib = load_library(EXAMPLE_LIBRARY)
    assert [e.name for e in lib.search("can_h")] == ["dsub9_female"]
    assert [e.name for e in lib.search("example block")] == ["terminal_pair:X1"]
    assert [e.name for e in lib.search("EX-CONN-09")] == ["dsub9_female"]
    assert len(lib.search("")) == 3 and lib.search("nothing like this") == []


def test_find_names_the_reason(tmp_path: Path) -> None:
    shutil.copytree(EXAMPLE_LIBRARY, tmp_path, dirs_exist_ok=True)
    (tmp_path / "bad.yml").write_text("connectors:\n  J1: {pins: [1, 1]}\n", encoding="utf-8")
    (tmp_path / "bad_meta.yml").write_text("connectors:\n  J1: {pins: [1]}\n", encoding="utf-8")
    (tmp_path / "bad_meta.meta.yaml").write_text("pins: {J1: {'7': {}}}\n", encoding="utf-8")
    (tmp_path / "empty.yml").write_text("metadata: {title: EXAMPLE}\n", encoding="utf-8")
    lib = load_library(tmp_path)
    assert sorted(p.name for p, _ in lib.problems) == ["bad.yml", "bad_meta.yml", "empty.yml"]
    assert len(lib.entries) == 3
    with pytest.raises(LibraryError, match="holds more connectors; give one of terminal_pair:X1"):
        lib.find("terminal_pair")
    with pytest.raises(LibraryError, match="bad_meta cannot be read: .*no pin 7"):
        lib.find("bad_meta")
    with pytest.raises(LibraryError, match="has no entry nothing"):
        lib.find("nothing")
    with pytest.raises(LibraryError, match="There is no library folder"):
        load_library(tmp_path / "missing")


# ---- add ----------------------------------------------------------------------------------------
def test_add_uses_the_next_free_name_and_keeps_the_pin_data(bench: Path) -> None:
    doc = HarnessDoc.load(bench)
    entry = load_library(EXAMPLE_LIBRARY).find("dsub9_female")
    assert add_entry(doc, entry) == "J3"  # bench has J1 and J2
    assert add_entry(doc, entry) == "J4"
    assert doc.connectors["J3"] == entry.attrs and doc.connectors["J3"] is not entry.attrs
    assert doc.meta.pin("J3", "1").function == "Power out (EXAMPLE)"
    assert doc.meta.connector("J3").part_id == "EX-CONN-09"
    tp = load_library(EXAMPLE_LIBRARY).find("terminal_pair:TP")
    assert prefix_of("TP") == "TP"
    assert add_entry(doc, tp) == "terminal_pair_TP"  # a connector of a device file (HF4-05)
    assert prefix_of("12") == "J" and prefix_of("X_3") == "X_"
    path, _ = doc.save(bench)
    assert {"J3", "J4"} <= set(HarnessDoc.load(path).connectors)
    assert upstream_connectors(path) >= {"J1", "J2"}  # the new ones have no wire yet


def test_an_entry_that_wireviz_refuses_changes_nothing(bench: Path) -> None:
    doc = HarnessDoc.load(bench)
    before = doc.to_yaml()
    with pytest.raises(HarnessError):
        doc.insert_connector({"pins": [1, 1]}, "J")
    with pytest.raises(ValueError, match="no pin 3|does not have"):
        doc.insert_connector({"pins": [1, 2]}, "J", pin_meta={"3": doc.meta.pin("J1", "1")})
    assert doc.to_yaml() == before


# ---- the config key -----------------------------------------------------------------------------
def test_the_library_folder_comes_from_library_json(tmp_path: Path) -> None:
    cfg = tmp_path / "config"
    cfg.mkdir()
    assert library_folder(None) is None and library_folder(cfg) is None
    path = cfg / "library.json"
    path.write_text(json.dumps({"placeholder": False, "folder": "../lib"}), encoding="utf-8")
    assert library_folder(cfg) == cfg / ".." / "lib"
    path.write_text(json.dumps({"folder": str(tmp_path / "abs")}), encoding="utf-8")
    assert library_folder(cfg) == tmp_path / "abs"
    path.write_text(json.dumps({"placeholder": True, "folder": "lib"}), encoding="utf-8")
    assert library_folder(cfg) is None


def test_the_entry_files_of_a_library_folder_are_the_files_of_the_library(tmp_path: Path) -> None:
    """R-PERF-50: `library_entry_files` lists the folder once (with the kind of each entry) and
    gives the files that `hds.library.entry_files` gives, in the same order: `.yml` and `.yaml`
    of any case, no sidecar, no hidden file, no folder; within `listing_once` a second call gives
    the same list without listing again, a file added afterwards is seen by the next call."""
    from hds.config import library_entry_files, listing_once
    from hds.library import entry_files

    for name in ("b.yml", "A.YAML", "a2.yml", "c.meta.yaml", ".hidden.yml", "notes.txt"):
        (tmp_path / name).write_text("connectors: {}\n", encoding="utf-8")
    (tmp_path / "folder.yml").mkdir()
    got = library_entry_files(tmp_path)
    assert [p.name for p in got] == ["A.YAML", "a2.yml", "b.yml"]
    assert got == entry_files(tmp_path)
    with listing_once():
        first = library_entry_files(tmp_path)
        (tmp_path / "d.yml").write_text("connectors: {}\n", encoding="utf-8")
        assert library_entry_files(tmp_path) == first  # one listing within one check
    assert [p.name for p in library_entry_files(tmp_path)][-1] == "d.yml"


@pytest.mark.parametrize(
    ("data", "message"),
    [
        ({"folder": "lib", "path": "x"}, "path: unknown key"),
        ({"folder": 3}, "folder: give the folder"),
        ({"folder": " "}, "folder: give the folder"),
        ({"placeholder": "no"}, "placeholder is true or false"),
        ([], "one JSON object"),
    ],
)
def test_library_json_is_strict(tmp_path: Path, data: object, message: str) -> None:
    (tmp_path / "library.json").write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ConfigError, match=message):
        library_folder(tmp_path)


# ---- the command --------------------------------------------------------------------------------
def test_cli_save_list_and_add(
    bench: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    lib = tmp_path / "lib"
    assert main(["library", "save", str(bench), "J2", "--dir", str(lib), "--name", "dsub5"]) == 0
    assert "dsub5.yml" in capsys.readouterr().out
    assert upstream_connectors(lib / "dsub5.yml") == {"J2"}
    assert main(["library", "save", str(bench), "J2", "--dir", str(lib), "--name", "dsub5"]) == 1
    assert "has an entry dsub5" in capsys.readouterr().err
    assert main(["library", "save", str(bench), "J2", "--dir", str(lib), "--name", "dsub5",
                 "--replace"]) == 0  # fmt: skip
    capsys.readouterr()
    assert main(["library", "list", "--dir", str(lib)]) == 0
    assert capsys.readouterr().out == "connector dsub5: D-sub, male; 5 pins, pin data\n"
    assert main(["library", "list", "SHLD", "--dir", str(lib)]) == 0
    assert "dsub5" in capsys.readouterr().out
    assert main(["library", "add", "dsub5", str(bench), "--dir", str(lib)]) == 0
    assert "added J3 from the library entry dsub5" in capsys.readouterr().out
    doc = HarnessDoc.load(bench)
    assert doc.connectors["J3"] == doc.connectors["J2"]
    assert doc.meta.pin("J3", "1") == doc.meta.pin("J2", "1")
    assert main(["library", "add", "nothing", str(bench), "--dir", str(lib)]) == 1
    assert "has no entry nothing" in capsys.readouterr().err


def test_cli_library_folder_from_config(
    bench: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    cfg = tmp_path / "config"
    cfg.mkdir()
    assert main(["library", "list", "--config", str(cfg)]) == 2
    assert "gives no library folder" in capsys.readouterr().err
    (cfg / "library.json").write_text(json.dumps({"folder": str(EXAMPLE_LIBRARY)}), "utf-8")
    assert main(["library", "list", "--config", str(cfg)]) == 0
    assert "connector terminal_pair:TP: Test point (EXAMPLE); 1 pin\n" in capsys.readouterr().out
    assert main(["library", "list"]) == 2  # no folder is invented
    assert main(["library", "list", "--dir", "x", "--config", str(cfg)]) == 2


def test_cli_list_reports_a_file_that_cannot_be_read(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "bad.yml").write_text("connectors: [1]\n", encoding="utf-8")
    assert main(["library", "list", "--dir", str(tmp_path)]) == 1
    captured = capsys.readouterr()
    assert "has no entries" in captured.out and "bad.yml: cannot be read" in captured.err
    assert main(["library", "list", "--dir", str(tmp_path / "missing")]) == 1


@needs_dot
def test_an_entry_renders_with_wireviz(tmp_path: Path) -> None:
    out = tmp_path / "out"
    assert main(["render", str(EXAMPLE_LIBRARY / "dsub9_female.yml"), "-o", str(out),
                 "--format", "svg"]) == 0  # fmt: skip
    assert "CAN_H" in (out / "dsub9_female.svg").read_text(encoding="utf-8")
