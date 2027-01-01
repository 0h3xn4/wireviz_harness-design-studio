# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Which side changed each line of a library drift (roadmap R147, the rest of HF3-24): the add
records a hash per section of the entry (`library_sections`: the part, the interface fields, the
pin names and each pin), each line of a drift then says `library changed`, `changed here` or
`changed on both sides`, and `merge_entry` / `library update --merge` takes the library's lines
and keeps the harness's own. A sidecar with `library_hash` alone works as before."""

from __future__ import annotations

import io
import json
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
from pathlib import Path

import pytest
import yaml

from hds.adapter import load_harness
from hds.cli import main
from hds.drc import run_drc
from hds.library import (
    LibraryError,
    add_device,
    add_entry,
    entry_hash,
    entry_sections,
    find_device,
    load_library,
    merge_entry,
    mergeable,
    save_entry,
    update_entry,
)
from hds.library.writing import record_saved_entry
from hds.meta import Meta, MetaError, load_meta, meta_path_for
from hds.schema import meta_schema
from hds.yaml_writer import DocError, HarnessDoc
from wireviz import wireviz

RULE = "library-drift"

ENTRY_YML = """\
connectors:
  J1:
    type: D38999 (EXAMPLE)
    subtype: female
    pn: P-123
    pins: [1, 2, 3]
    pinlabels: [PWR, RTN, '']
connections:
- [J1]
"""
ENTRY_META = """\
connectors:
  J1: {part_id: CONN-001, depth_mm: 12, interface: PWR-IF}
pins:
  J1:
    "1": {level: 28V, direction: out}
"""
DEVICE_YML = """\
connectors:
  J101:
    type: Micro-D (EXAMPLE)
    pins: [1, 2]
    pinlabels: [TX, RX]
  J102:
    type: Micro-D (EXAMPLE)
    pins: [1, 2]
connections:
- [J101]
- [J102]
"""


@pytest.fixture
def lib(tmp_path: Path) -> Path:
    folder = tmp_path / "lib"
    folder.mkdir()
    (folder / "D38.yml").write_text(ENTRY_YML, encoding="utf-8")
    (folder / "D38.meta.yaml").write_text(ENTRY_META, encoding="utf-8")
    (folder / "OBC.yml").write_text(DEVICE_YML, encoding="utf-8")
    return folder


@pytest.fixture
def config(tmp_path: Path, lib: Path) -> Path:
    folder = tmp_path / "config"
    folder.mkdir()
    (folder / "library.json").write_text(json.dumps({"folder": "../lib"}), encoding="utf-8")
    return folder


@pytest.fixture
def harness(tmp_path: Path, lib: Path) -> Path:
    """A harness with J1 from the library entry D38, wired to a plain connector X1."""
    doc = HarnessDoc()
    doc.add_connector("X1", "3")
    assert add_entry(doc, load_library(lib).find("D38")) == "J1"
    doc.add_wire(("X1", "1"), ("J1", "1"))
    doc.add_wire(("X1", "2"), ("J1", "2"))
    path = tmp_path / "h.yml"
    doc.save(path)
    return path


def edit_entry(lib: Path, old: str, new: str) -> None:
    path = lib / "D38.yml"
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new), encoding="utf-8")


def edit_entry_meta(lib: Path, old: str, new: str) -> None:
    path = lib / "D38.meta.yaml"
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new), encoding="utf-8")


def findings(path: Path, config: Path) -> list[str]:
    report = run_drc(load_harness(path, config_dir=config))
    return [f.message for f in report.findings if f.rule_id == RULE]


def entry(lib: Path, name: str = "D38"):  # type: ignore[no-untyped-def]
    return load_library(lib).find(name)


def run(*argv: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main(list(argv))
    return code, out.getvalue(), err.getvalue()


def both_edits(harness: Path, lib: Path) -> None:
    """The ICD update changes the part number and the level of pin 1; the harness fixed the
    label of pin 2 on purpose and the level of pin 1 too."""
    doc = HarnessDoc.load(harness)
    doc.set_signal("J1", "2", "RTN_FIXED")
    pins = dict(doc.meta.pins["J1"])
    pins["1"] = replace(pins["1"], level="27V")
    doc.meta.pins["J1"] = pins
    doc.save(harness)
    edit_entry(lib, "pn: P-123", "pn: P-124")
    edit_entry_meta(lib, "level: 28V", "level: 29V")


# ---- the sidecar field -------------------------------------------------------------------------
def test_the_add_records_the_hash_of_each_section(harness: Path, lib: Path) -> None:
    rec = load_meta(meta_path_for(harness)).connector("J1")
    sections = rec.sections()
    assert sections is not None
    # pin 3 has no label and no pin data in the entry: it adds nothing to the sidecar
    assert list(sections) == ["part", "fields", "pins", "pin 1", "pin 2"]
    assert all(len(h) == 8 for h in sections.values())
    assert rec.library_sections == entry_sections(entry(lib))
    text = meta_path_for(harness).read_text(encoding="utf-8")
    assert text.index("library_hash") < text.index("library_sections")
    assert "library_sections" not in harness.read_text(encoding="utf-8")  # the .yml stays pure
    wireviz.parse(harness.read_text(encoding="utf-8"), return_types="html")


def test_the_sections_field_reads_writes_and_is_strict() -> None:
    raw = {"part": "0123ABCD", "fields": "00000000", "pins": "11111111", "pin A 1": "22222222"}
    m = Meta.from_dict({"connectors": {"J1": {"library": "D38", "library_sections": raw}}})
    rec = m.connector("J1")
    assert rec.sections() == {
        "part": "0123abcd",
        "fields": "00000000",
        "pins": "11111111",
        "pin A 1": "22222222",
    }
    assert m.to_dict()["connectors"]["J1"]["library_sections"]["part"] == "0123abcd"
    for bad in (["part"], {"wires": "00000000"}, {"pin ": "00000000"}, {"part": "0123"}):
        with pytest.raises(MetaError, match="library_sections"):
            Meta.from_dict({"connectors": {"J1": {"library_sections": bad}}})
    prop = meta_schema()["properties"]["connectors"]["additionalProperties"]["properties"]
    assert prop["library_sections"]["anyOf"][0]["type"] == "object"


def test_a_device_add_and_a_save_under_the_entry_name_record_the_sections(
    tmp_path: Path, lib: Path
) -> None:
    doc = HarnessDoc()
    device = find_device(load_library(lib), "OBC")
    add_device(doc, device, ["J101"])
    (cid,) = doc.connectors
    assert doc.meta.connector(cid).library_sections == entry_sections(device.entry("J101"))
    # a save under the own entry name (correcting the library from the harness) records it too
    doc.set_signal(cid, "1", "TX_FIXED")
    doc.meta.connectors[cid] = replace(doc.meta.connector(cid), library="OBC_J101")
    path, _ = save_entry(doc, cid, lib, "OBC_J101")
    assert record_saved_entry(doc, cid, path)
    saved = entry(lib, "OBC_J101")
    assert doc.meta.connector(cid).library_sections == entry_sections(saved)
    assert doc.meta.connector(cid).library_hash == entry_hash(saved)


# ---- each line says its side -------------------------------------------------------------------
def test_each_line_of_a_drift_names_the_side_that_changed_it(
    harness: Path, config: Path, lib: Path
) -> None:
    both_edits(harness, lib)
    (found,) = findings(harness, config)
    assert "pn: P-123 in the harness, P-124 in the library (library changed)" in found
    assert "pin label of pin 2: RTN_FIXED in the harness, RTN in the library (changed here)" in (
        found
    )
    assert (
        "level of pin 1: 27V in the harness, 29V in the library (pin 1 changed on both sides)"
        in (found)
    )
    doc = HarnessDoc.load(harness)
    with pytest.raises(Exception, match=r"\(changed here\)"):
        update_entry(doc, "J1", entry(lib))


def test_a_line_in_a_section_changed_on_both_sides_names_the_section(
    harness: Path, config: Path, lib: Path
) -> None:
    """E2E-H-14: the hashes are kept per section, so a line changed only in the library, in a
    section that the harness changed in another line, cannot be told apart. It named the line as
    changed on both sides, which was not true; now it names the section (here pin 1)."""
    doc = HarnessDoc.load(harness)
    pins = dict(doc.meta.pins["J1"])
    pins["1"] = replace(pins["1"], level="27V")  # changed here: the level of pin 1
    doc.meta.pins["J1"] = pins
    doc.save(harness)
    edit_entry(lib, "[PWR, RTN, '']", "[PWR_28V, RTN, '']")  # the library: the label of pin 1
    (found,) = findings(harness, config)
    assert "pin label of pin 1: PWR in the harness, PWR_28V in the library (pin 1 changed on " in (
        found
    )
    assert "(changed on both sides)" not in found
    doc = HarnessDoc.load(harness)
    doc.meta.connectors["J1"] = replace(doc.meta.connector("J1"), part_id="CONN-009")
    doc.save(harness)
    edit_entry(lib, "pn: P-123", "pn: P-124")  # the part changed on both sides
    (found,) = findings(harness, config)
    assert "pn: P-123 in the harness, P-124 in the library (the part changed on both sides)" in (
        found
    )


def test_an_own_label_where_the_entry_gives_none_is_no_change_here(
    harness: Path, config: Path, lib: Path
) -> None:
    doc = HarnessDoc.load(harness)
    doc.set_signal("J1", "3", "SPARE_3")  # the entry gives no label for pin 3: the harness's own
    doc.save(harness)
    edit_entry(lib, "[PWR, RTN, '']", "[PWR_28V, RTN, '']")
    (found,) = findings(harness, config)
    assert found.endswith("pin label of pin 1: PWR in the harness, PWR_28V in the library "
                          "(library changed)")  # fmt: skip


def test_a_sidecar_without_sections_has_no_side_per_line(
    harness: Path, config: Path, lib: Path
) -> None:
    doc = HarnessDoc.load(harness)
    doc.meta.connectors["J1"] = replace(doc.meta.connector("J1"), library_sections=())
    doc.save(harness)
    both_edits(harness, lib)
    (found,) = findings(harness, config)
    assert "changed on both sides)" not in found and "(library changed)" not in found
    assert "pn: P-123 in the harness, P-124 in the library;" in found
    doc = HarnessDoc.load(harness)
    assert not mergeable(doc, "J1")
    with pytest.raises(LibraryError, match="no library_sections"):
        merge_entry(doc, "J1", entry(lib))
    # the update (with --force) records them, so the next drift can tell
    update_entry(doc, "J1", entry(lib), force=True)
    assert doc.meta.connector("J1").library_sections == entry_sections(entry(lib))


# ---- take the library's lines, keep the harness's own ---------------------------------------
def test_merge_takes_the_library_lines_and_keeps_the_own(
    harness: Path, config: Path, lib: Path
) -> None:
    both_edits(harness, lib)
    doc = HarnessDoc.load(harness)
    assert mergeable(doc, "J1")
    taken, kept = merge_entry(doc, "J1", entry(lib))
    assert taken == ["pn: P-123 in the harness, P-124 in the library (library changed)"]
    assert kept == [
        "pin label of pin 2: RTN_FIXED in the harness, RTN in the library (changed here)",
        "level of pin 1: 27V in the harness, 29V in the library (pin 1 changed on both sides)",
    ]
    assert doc.connectors["J1"]["pn"] == "P-124"
    assert doc.signals("J1")["2"] == "RTN_FIXED"
    assert doc.meta.pins["J1"]["1"].level == "27V"
    rec = doc.meta.connector("J1")
    assert rec.library_hash == entry_hash(entry(lib))
    assert rec.library_sections == entry_sections(entry(lib))
    doc.save(harness)
    wireviz.parse(harness.read_text(encoding="utf-8"), return_types="html")
    # the kept lines now read as changed here, against the entry as it is
    (found,) = findings(harness, config)
    assert "pn:" not in found
    assert found.count("(changed here)") == 2


def test_merge_takes_a_pin_that_the_library_added(harness: Path, lib: Path) -> None:
    doc = HarnessDoc.load(harness)
    doc.set_signal("J1", "2", "RTN_FIXED")
    edit_entry(lib, "pins: [1, 2, 3]", "pins: [1, 2, 3, 4]")
    edit_entry(lib, "[PWR, RTN, '']", "[PWR, RTN, '', SENSE]")
    taken, kept = merge_entry(doc, "J1", entry(lib))
    assert doc.pins("J1") == ["1", "2", "3", "4"]
    assert doc.signals("J1")["4"] == "SENSE"
    assert doc.signals("J1")["2"] == "RTN_FIXED"
    assert any(line.startswith("pins:") for line in taken)
    assert kept == [
        "pin label of pin 2: RTN_FIXED in the harness, RTN in the library (changed here)"
    ]


def test_merge_leaves_a_wired_pin_that_the_library_removed(harness: Path, lib: Path) -> None:
    doc = HarnessDoc.load(harness)
    doc.set_signal("J1", "3", "SPARE")
    edit_entry(lib, "pins: [1, 2, 3]", "pins: [1, 3]")
    edit_entry(lib, "[PWR, RTN, '']", "[PWR, '']")
    before = (doc.to_yaml(), doc.to_meta())
    with pytest.raises(DocError, match="pin 2 of J1 has 1 wire"):
        merge_entry(doc, "J1", entry(lib))
    assert (doc.to_yaml(), doc.to_meta()) == before


def test_merge_that_takes_nothing_records_the_entry(harness: Path, lib: Path) -> None:
    doc = HarnessDoc.load(harness)
    doc.set_signal("J1", "1", "PWR_FIX")
    edit_entry(lib, "[PWR, RTN, '']", "[PWR_28V, RTN, '']")
    taken, kept = merge_entry(doc, "J1", entry(lib))
    assert taken == []
    assert kept == [
        "pin label of pin 1: PWR_FIX in the harness, PWR_28V in the library (pin 1 changed on both "
        "sides)"
    ]
    assert doc.signals("J1")["1"] == "PWR_FIX"
    assert doc.meta.connector("J1").library_sections == entry_sections(entry(lib))


# ---- the command -------------------------------------------------------------------------------
def test_the_command_merge_takes_the_library_lines(harness: Path, lib: Path) -> None:
    both_edits(harness, lib)
    code, out, _ = run("library", "update", str(harness), "J1", "--merge", "--dir", str(lib))
    assert code == 0
    lines = out.splitlines()
    assert lines[0] == "updated J1 from the library entry D38:"
    assert lines[1] == "  pn: P-123 in the harness, P-124 in the library (library changed)"
    assert lines[2] == "kept the lines of J1 that were changed here:"
    assert any(line.startswith("wrote ") for line in lines)
    doc = HarnessDoc.load(harness)
    assert doc.connectors["J1"]["pn"] == "P-124"
    assert doc.signals("J1")["2"] == "RTN_FIXED"
    assert yaml.safe_load(harness.read_text(encoding="utf-8"))  # pure WireViz, as before
    code, _, err = run(
        "library", "update", str(harness), "J1", "--merge", "--force", "--dir", str(lib)
    )
    assert code == 2 and "--merge" in err
