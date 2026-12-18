# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Human factors audit 3, batch G2 (library drift and harness editing), the parts below the GUI:

- HF3-02: the harness's own pin labels and pin data, where the library entry gives none, are not
  "changed in this harness": an ICD update of the entry is side "library", `library update`
  takes it without --force, and Save to library records the hash of the saved entry.
- HF3-25: `library update` takes several connectors, or --all.
- HF3-10: Ungroup keeps the part data of each wire of a bundle and names what it cannot keep.
- HF3-15: Find searches the part data of the harness (part numbers, MPNs, manufacturer, part ID,
  interface, ICD document, colours, gauges, notes) and the ports and notes of the block diagram.

All values are EXAMPLE values for the tests, not a real design."""

from __future__ import annotations

import io
import json
import shutil
from contextlib import redirect_stdout
from dataclasses import replace
from pathlib import Path

import pytest

from hds.adapter import load_harness
from hds.block_ports import Port
from hds.blocks import load_blocks
from hds.cli import main
from hds.drc import run_drc
from hds.gui.lookup import find_in_diagram, find_items
from hds.library import (
    add_entry,
    changed,
    entry_hash,
    load_library,
    record_saved_entry,
    save_entry,
    update_entry,
)
from hds.meta import meta_path_for
from hds.yaml_writer import HarnessDoc, ungrouped_part_data

RULE = "library-drift"
FLATSAT = Path(__file__).resolve().parents[1] / "src" / "hds" / "examples" / "flatsat"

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


@pytest.fixture
def lib(tmp_path: Path) -> Path:
    folder = tmp_path / "lib"
    folder.mkdir()
    (folder / "D38.yml").write_text(ENTRY_YML, encoding="utf-8")
    (folder / "D38.meta.yaml").write_text(ENTRY_META, encoding="utf-8")
    return folder


@pytest.fixture
def config(tmp_path: Path, lib: Path) -> Path:
    folder = tmp_path / "config"
    folder.mkdir()
    (folder / "library.json").write_text(json.dumps({"folder": "../lib"}), encoding="utf-8")
    return folder


@pytest.fixture
def harness(tmp_path: Path, lib: Path) -> Path:
    """J1 and J2 from the library entry D38, wired to a plain connector X1."""
    doc = HarnessDoc()
    doc.add_connector("X1", "3")
    assert add_entry(doc, load_library(lib).find("D38")) == "J1"
    assert add_entry(doc, load_library(lib).find("D38")) == "J2"
    doc.add_wire(("X1", "1"), ("J1", "1"))
    doc.add_wire(("X1", "2"), ("J2", "1"))
    path = tmp_path / "h.yml"
    doc.save(path)
    return path


def drift(path: Path, config: Path) -> list[str]:
    report = run_drc(load_harness(path, config_dir=config))
    return [f.message for f in report.findings if f.rule_id == RULE]


def run(*argv: str) -> tuple[int, str]:
    out = io.StringIO()
    with redirect_stdout(out):
        code = main(list(argv))
    return code, out.getvalue()


def name_spare_pin(path: Path) -> None:
    """The normal workflow: the harness names pin 3 (the entry gives no label there) and gives
    pin 2 a level (the entry gives none)."""
    doc = HarnessDoc.load(path)
    for cid in ("J1", "J2"):
        doc.set_signal(cid, "3", "SPARE_3")
        pins = dict(doc.meta.pins.get(cid, {}))
        pins["2"] = replace(doc.meta.pin(cid, "2"), level="0V")
        doc.meta.pins[cid] = pins
    doc.save(path)


def icd_update(lib: Path) -> None:
    path = lib / "D38.yml"
    path.write_text(path.read_text(encoding="utf-8").replace("P-123", "P-124"), encoding="utf-8")


# ---- HF3-02: own pin labels are not an edit ------------------------------------------------------
def test_own_pin_labels_and_pin_data_do_not_count_as_changed_here(
    harness: Path, config: Path, lib: Path
) -> None:
    name_spare_pin(harness)
    assert drift(harness, config) == []
    icd_update(lib)
    found = drift(harness, config)
    assert len(found) == 2
    assert all("the library entry changed since the add; the connector was not edited" in f
               for f in found)  # fmt: skip
    doc = HarnessDoc.load(harness)
    entry = load_library(lib).find("D38")
    assert changed(doc, "J1", entry) == "library"
    assert update_entry(doc, "J1", entry)  # no ChangedHere: nothing of the harness is lost
    assert doc.connectors["J1"]["pn"] == "P-124"
    assert doc.signals("J1")["3"] == "SPARE_3"


def test_a_real_edit_of_what_the_entry_gives_still_counts(
    harness: Path, config: Path, lib: Path
) -> None:
    name_spare_pin(harness)
    doc = HarnessDoc.load(harness)
    doc.set_signal("J1", "2", "RTN_FIXED")  # the entry gives RTN: a deliberate edit
    doc.save(harness)
    icd_update(lib)
    assert changed(HarnessDoc.load(harness), "J1", load_library(lib).find("D38")) == "both"
    assert changed(HarnessDoc.load(harness), "J2", load_library(lib).find("D38")) == "library"


def test_the_command_takes_an_icd_update_without_force(
    harness: Path, config: Path, lib: Path
) -> None:
    name_spare_pin(harness)
    icd_update(lib)
    code, out = run("library", "update", str(harness), "J1", "--config", str(config))
    assert code == 0, out
    assert out.startswith("updated J1 from the library entry D38:")


def test_save_to_library_records_the_hash_of_the_saved_entry(
    harness: Path, config: Path, lib: Path
) -> None:
    """Update J1 in the library from the harness: the harness then matches the entry, and the
    next ICD update is side "library" again."""
    doc = HarnessDoc.load(harness)
    doc.set_signal("J1", "2", "RTN_NEW")
    save_entry(doc, "J1", lib, "D38", replace_entry=True)
    assert record_saved_entry(doc, "J1", lib / "D38.yml")
    assert doc.meta.connector("J1").library_hash == entry_hash(load_library(lib).find("D38"))
    assert not record_saved_entry(doc, "X1", lib / "D38.yml")  # X1 names no entry
    doc.save(harness)
    assert all("J1 differs" not in f for f in drift(harness, config))


def test_the_save_command_records_the_hash_in_the_harness(
    harness: Path, config: Path, lib: Path
) -> None:
    doc = HarnessDoc.load(harness)
    doc.set_signal("J1", "2", "RTN_NEW")
    doc.save(harness)
    code, out = run(
        "library", "save", str(harness), "J1", "--name", "D38", "--replace",
        "--config", str(config),
    )  # fmt: skip
    assert code == 0, out
    assert f"wrote {meta_path_for(harness)}" in out
    assert all("J1 differs" not in f for f in drift(harness, config))


# ---- HF3-25: several connectors in one update ----------------------------------------------------
def test_the_command_updates_several_connectors_or_all(
    harness: Path, config: Path, lib: Path
) -> None:
    icd_update(lib)
    code, out = run("library", "update", str(harness), "J1", "J2", "--config", str(config))
    assert code == 0, out
    assert "updated J1 from the library entry D38:" in out
    assert "updated J2 from the library entry D38:" in out
    assert drift(harness, config) == []
    path = lib / "D38.yml"
    path.write_text(path.read_text(encoding="utf-8").replace("P-124", "P-125"), encoding="utf-8")
    code, out = run("library", "update", str(harness), "--all", "--config", str(config))
    assert code == 0, out
    assert "J1" in out and "J2" in out and "X1" not in out
    assert drift(harness, config) == []


def test_several_connectors_are_all_or_nothing(harness: Path, config: Path, lib: Path) -> None:
    doc = HarnessDoc.load(harness)
    doc.set_signal("J2", "2", "RTN_FIXED")  # a deliberate edit of J2
    doc.save(harness)
    icd_update(lib)
    before = harness.read_text(encoding="utf-8")
    code, out = run("library", "update", str(harness), "J1", "J2", "--config", str(config))
    assert code == 1 and out == ""
    assert harness.read_text(encoding="utf-8") == before  # J1 was not written either


def test_the_command_needs_a_connector_or_all(harness: Path, config: Path) -> None:
    code, _ = run("library", "update", str(harness), "--config", str(config))
    assert code == 2


# ---- HF3-10: Ungroup keeps the part data ---------------------------------------------------------
def _flatsat(tmp_path: Path) -> Path:
    folder = tmp_path / "fs"
    shutil.copytree(FLATSAT, folder)
    return folder


def test_ungroup_of_a_bundle_keeps_each_wire_part(tmp_path: Path) -> None:
    doc = HarnessDoc.load(_flatsat(tmp_path) / "W101.yml")
    made = doc.ungroup_cable("W1")
    assert len(made) == 2
    for cable, _ in made:
        attrs = doc.cables[cable]
        assert attrs["category"] == "bundle"
        assert attrs["type"] == "Wire bundle"
        assert attrs["pn"] == ["FS-W22"]
        assert attrs["manufacturer"] == ["EXAMPLE"]
        assert attrs["mpn"] == ["EX-W22"]
    doc.check()
    again = doc.group_wires(made)  # Ctrl+G, Ungroup, Ctrl+G comes back to where it started
    assert doc.cables[again]["pn"] == ["FS-W22", "FS-W22"]
    assert doc.cables[again]["category"] == "bundle"


def test_ungroup_names_what_a_single_wire_cannot_keep() -> None:
    doc = HarnessDoc.from_yaml(
        """
connectors:
  J1: {pins: [1, 2]}
  J2: {pins: [1, 2]}
cables:
  C1: {wirecount: 2, colors: [RD, BK], type: LiYCY 2x0.25, pn: CAB-2, mpn: M-2}
connections:
  - [{J1: [1]}, {C1: [1]}, {J2: [1]}]
  - [{J1: [2]}, {C1: [2]}, {J2: [2]}]
"""
    )
    part = ungrouped_part_data(doc, "C1")
    assert part.dropped == ("type", "pn", "mpn")  # they name the whole 2-wire cable
    assert part.wires == ({}, {})
    made = doc.ungroup_cable("C1")
    assert all(not {"pn", "mpn", "type"} & set(doc.cables[c]) for c, _ in made)
    doc.check()


# ---- HF3-15: Find searches the part data -----------------------------------------------------------
def test_find_searches_the_part_data_of_the_harness(tmp_path: Path) -> None:
    doc = HarnessDoc.load(_flatsat(tmp_path) / "W101.yml")

    def texts(text: str) -> list[str]:
        return [f.text for f in find_items(doc, text)]

    assert any(t.startswith("Connector OBC_J1") and "FS-DS09-F" in t for t in texts("FS-DS09-F"))
    assert any("OBC_J1" in t and "EX-DS09S-BS" in t for t in texts("EX-DS09S"))
    assert any("28 V power" in t for t in texts("28 V power"))
    assert any("ICD-FS-PCDU" in t for t in texts("ICD-FS-PCDU"))
    assert any(t.startswith("Wire W1:1") and "RD" in t for t in texts("RD"))
    assert any(t.startswith("Wire W1:") for t in texts("22 AWG"))
    assert any(t.startswith("Wire W1:") and "FS-W22" in t for t in texts("FS-W22"))
    assert any("OBC_J1" in t for t in texts("OBC"))  # names as before


def test_find_in_the_diagram_searches_ports_notes_and_typed_numbers(tmp_path: Path) -> None:
    folder = _flatsat(tmp_path)
    diagram = load_blocks(folder / "system.blocks.yaml")
    ports = {"PCDU": (Port("PCDU", "J2", harnesses=("W101.yml",)),)}
    found = find_in_diagram(diagram, "J2", ports=ports)
    assert any(f.item == "block:PCDU" and "Port J2 of PCDU" in f.text for f in found)
    assert any("W101.yml" in f.text for f in found)
    assert any(f.item == "block:PCDU" for f in find_in_diagram(diagram, "PCDU_J2", ports=ports))
    found = find_in_diagram(diagram, "Power conditioning")  # the notes of PCDU
    assert [f.item for f in found] == ["block:PCDU"]
    assert "Power conditioning" in found[0].text
    assert [f.item for f in find_in_diagram(diagram, "6,5")] == ["block:PCDU"]  # stored 6.5
