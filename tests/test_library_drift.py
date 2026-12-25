# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Library drift (roadmap R4, decision D-R4; serves REQ-LIB-07 and REQ-LIB-09 for connectors):
a connector added from the library remembers its entry in the sidecar (`connectors.<c>.library`),
the waivable warning `library-drift` lists what differs from the entry now, and
`library update` / `hds.library.update_entry` takes the library version. The `.yml` stays pure
WireViz (CLAUDE.md rule 3)."""

from __future__ import annotations

import io
import json
from contextlib import redirect_stdout
from dataclasses import replace
from pathlib import Path

import pytest
import yaml

from hds.adapter import load_harness
from hds.cli import main
from hds.drc import run_drc
from hds.library import (
    ChangedHere,
    add_device,
    add_entry,
    entry_hash,
    find_device,
    load_library,
    save_entry,
    update_entry,
)
from hds.meta import ConnectorMeta, Meta, MetaError, Waiver, load_meta, meta_path_for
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
    cid = add_entry(doc, load_library(lib).find("D38"))
    assert cid == "J1"
    doc.add_wire(("X1", "1"), ("J1", "1"))
    doc.add_wire(("X1", "2"), ("J1", "2"))
    path = tmp_path / "h.yml"
    doc.save(path)
    return path


def drift(path: Path, config: Path | None) -> tuple[list[str], list[str], str]:
    """The texts of the open library-drift findings, the not-checked reasons and the status."""
    report = run_drc(load_harness(path, config_dir=config))
    found = [f.message for f in report.findings if f.rule_id == RULE]
    skips = [n.reason for n in report.not_checked if n.rule_id == RULE]
    status = next(r.status for r in report.rules if r.rule_id == RULE)
    return found, skips, status


def edit_entry(lib: Path, old: str, new: str, name: str = "D38.yml") -> None:
    path = lib / name
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new), encoding="utf-8")


def run(*argv: str) -> tuple[int, str]:
    out = io.StringIO()
    with redirect_stdout(out):
        code = main(list(argv))
    return code, out.getvalue()


# ---- the sidecar field -------------------------------------------------------------------------
def test_the_sidecar_field_reads_writes_and_is_strict() -> None:
    m = Meta.from_dict({"connectors": {"J1": {"library": "OBC:J101"}}})
    assert m.connector("J1").library == "OBC:J101"
    assert m.to_dict() == {"connectors": {"J1": {"library": "OBC:J101"}}}
    for bad in ("", " D38", ["D38"], True):
        with pytest.raises(MetaError, match=r"connectors\.J1\.library"):
            Meta.from_dict({"connectors": {"J1": {"library": bad}}})
    schema = meta_schema()
    props = schema["properties"]["connectors"]["additionalProperties"]["properties"]
    assert "library" in props


def test_add_from_the_library_records_the_entry_and_the_yml_stays_pure(
    harness: Path, lib: Path
) -> None:
    meta = load_meta(meta_path_for(harness))
    assert meta.connector("J1").library == "D38"
    assert meta.connector("X1").library is None
    data = yaml.safe_load(harness.read_text(encoding="utf-8"))
    assert set(data) <= {"connectors", "cables", "connections"}
    assert "library" not in json.dumps(data)
    with redirect_stdout(io.StringIO()):
        parsed = wireviz.parse(harness, return_types="harness")
    assert set(parsed.connectors) == {"X1", "J1"}


def test_add_device_records_the_entry_of_each_connector(lib: Path) -> None:
    doc = HarnessDoc()
    names = add_device(doc, find_device(load_library(lib), "OBC"))
    assert names == ["OBC_J101", "OBC_J102"]
    assert doc.meta.connector("OBC_J101").library == "OBC:J101"
    assert doc.meta.connector("OBC_J102").library == "OBC:J102"
    assert doc.meta.connector("OBC_J101").mates_device == "OBC"


def test_a_saved_entry_does_not_carry_the_field(harness: Path, tmp_path: Path) -> None:
    doc = HarnessDoc.load(harness)
    _, meta = save_entry(doc, "J1", tmp_path / "lib2", "copy")
    assert meta is not None
    assert "library" not in meta.read_text(encoding="utf-8")


# ---- the rule ----------------------------------------------------------------------------------
def test_a_connector_that_matches_its_entry_passes(harness: Path, config: Path) -> None:
    assert drift(harness, config) == ([], [], "pass")


def test_without_the_field_or_the_library_folder_the_rule_is_not_checked(
    harness: Path, config: Path, tmp_path: Path
) -> None:
    found, skips, status = drift(harness, None)
    assert found == [] and status == "not_checked"
    assert "no library folder" in skips[0] and "J1" in skips[0]
    plain = HarnessDoc()
    plain.add_connector("X1", "2")
    plain.save(tmp_path / "plain.yml")
    found, skips, status = drift(tmp_path / "plain.yml", config)
    assert found == [] and status == "not_checked"
    assert "No connector names a library entry" in skips[0]


def test_a_changed_pin_label_part_field_and_pin_level_are_listed(
    harness: Path, config: Path, lib: Path
) -> None:
    edit_entry(lib, "pinlabels: [PWR, RTN, '']", "pinlabels: [PWR_28V, RTN, '']")
    edit_entry(lib, "part_id: CONN-001", "part_id: CONN-002", "D38.meta.yaml")
    edit_entry(lib, "level: 28V", "level: 50V", "D38.meta.yaml")
    found, _, status = drift(harness, config)
    assert status == "fail" and len(found) == 1
    text = found[0]
    assert text.startswith("J1 differs from its library entry D38")
    assert "pin label of pin 1: PWR in the harness, PWR_28V in the library" in text
    assert "part_id: CONN-001 in the harness, CONN-002 in the library" in text
    assert "level of pin 1: 28V in the harness, 50V in the library" in text


def test_a_new_icd_issue_alone_is_drift_and_update_takes_it(
    harness: Path, config: Path, lib: Path
) -> None:
    """REQ-LIB-09 of 5.3: an entry whose only change is its ICD (document, issue) or the level
    of a pin is listed, and `library update` takes it, so a connector whose ICD moved to a new
    issue no longer looks current."""
    edit_entry(lib, "interface: PWR-IF}", "interface: PWR-IF, icd_doc: ICD-1, icd_version: '2'}",
               "D38.meta.yaml")  # fmt: skip
    (found,), _, status = drift(harness, config)
    assert status == "fail"
    assert "icd_doc: none in the harness, ICD-1 in the library" in found
    assert "icd_version: none in the harness, 2 in the library" in found
    doc = HarnessDoc.load(harness)
    taken = update_entry(doc, "J1", load_library(lib).find("D38"))
    assert any("icd_version" in t for t in taken)
    m = doc.meta.connector("J1")
    assert (m.icd_doc, m.icd_version) == ("ICD-1", "2")
    doc.save(harness)
    assert drift(harness, config) == ([], [], "pass")
    edit_entry(lib, "level: 28V", "level: 50V", "D38.meta.yaml")  # the pin level alone
    (found,), _, _ = drift(harness, config)
    assert "level of pin 1: 28V in the harness, 50V in the library" in found


def test_a_changed_pin_count_and_type_are_listed(harness: Path, config: Path, lib: Path) -> None:
    edit_entry(lib, "pins: [1, 2, 3]", "pins: [1, 2, 3, 4]")
    edit_entry(lib, "type: D38999 (EXAMPLE)", "type: D38999 III (EXAMPLE)")
    (found,), _, _ = drift(harness, config)
    assert "pins: 3 in the harness (1 to 3), 4 in the library (pin 4 is new)" in found
    assert "type: D38999 (EXAMPLE) in the harness, D38999 III (EXAMPLE) in the library" in found


def test_harness_data_where_the_library_gives_none_is_no_drift(harness: Path, config: Path) -> None:
    doc = HarnessDoc.load(harness)
    doc.set_signal("J1", "3", "SPARE")  # the library gives no label for pin 3
    pins = dict(doc.meta.pins["J1"])
    pins["2"] = replace(doc.meta.pin("J1", "2"), level="0V")  # nor a level for pin 2
    doc.meta.pins["J1"] = pins
    doc.meta.connectors["J1"] = replace(
        doc.meta.connector("J1"), mates_device="PCDU", label="J1 PCDU"
    )
    doc.save(harness)
    assert drift(harness, config) == ([], [], "pass")


def test_a_part_field_dropped_from_the_harness_is_drift(harness: Path, config: Path) -> None:
    doc = HarnessDoc.load(harness)
    doc.meta.connectors["J1"] = replace(doc.meta.connector("J1"), depth_mm=None)
    doc.save(harness)
    (found,), _, _ = drift(harness, config)
    assert "depth_mm: none in the harness, 12 in the library" in found


def test_an_entry_that_is_gone_is_a_finding(harness: Path, config: Path, lib: Path) -> None:
    (lib / "D38.yml").unlink()
    (lib / "D38.meta.yaml").unlink()
    (found,), _, _ = drift(harness, config)
    assert found == "J1 names the library entry D38, which the library does not have"


def test_an_entry_that_cannot_be_read_is_not_checked(
    harness: Path, config: Path, lib: Path
) -> None:
    (lib / "D38.yml").write_text("connectors: [", encoding="utf-8")
    found, skips, status = drift(harness, config)
    assert found == [] and status == "not_checked"
    assert skips[0].startswith("J1: the library entry D38 cannot be read:")


def test_a_waiver_clears_the_warning(harness: Path, config: Path, lib: Path) -> None:
    edit_entry(lib, "pn: P-123", "pn: P-124")
    doc = HarnessDoc.load(harness)
    doc.meta.waivers.append(Waiver(RULE, "J1", "Old part kept until the next build"))
    doc.save(harness)
    report = run_drc(load_harness(harness, config_dir=config))
    assert not [f for f in report.findings if f.rule_id == RULE]
    assert [f.rule_id for f in report.waived] == [RULE]


# ---- update ------------------------------------------------------------------------------------
def test_update_takes_the_library_version_and_keeps_the_place(
    harness: Path, config: Path, lib: Path
) -> None:
    edit_entry(lib, "pinlabels: [PWR, RTN, '']", "pinlabels: [PWR_28V, RTN, '']")
    edit_entry(lib, "pins: [1, 2, 3]", "pins: [1, 2, 3, 4]")
    edit_entry(lib, "part_id: CONN-001", "part_id: CONN-002", "D38.meta.yaml")
    doc = HarnessDoc.load(harness)
    doc.set_signal("J1", "3", "SPARE")
    doc.meta.connectors["J1"] = replace(
        doc.meta.connector("J1"), mates_device="PCDU", checked_by="EXAMPLE"
    )
    # SPARE names a pin that the entry leaves empty: the harness's own label, no edit of the
    # part, so the update does not ask (HF3-02) and keeps it
    taken = update_entry(doc, "J1", load_library(lib).find("D38"))
    assert taken and any("pin label of pin 1" in t for t in taken)
    assert doc.pins("J1") == ["1", "2", "3", "4"]
    assert doc.signals("J1") == {"1": "PWR_28V", "2": "RTN", "3": "SPARE"}
    m = doc.meta.connector("J1")
    assert (m.part_id, m.mates_device, m.checked_by, m.library) == (
        "CONN-002",
        "PCDU",
        "EXAMPLE",
        "D38",
    )
    assert len(doc.wires()) == 2
    doc.save(harness)
    assert drift(harness, config) == ([], [], "pass")
    assert update_entry(doc, "J1", load_library(lib).find("D38")) == []


def test_update_refuses_to_drop_a_pin_with_a_wire(harness: Path, lib: Path) -> None:
    edit_entry(lib, "pins: [1, 2, 3]", "pins: [1, 3]")
    edit_entry(lib, "pinlabels: [PWR, RTN, '']", "pinlabels: [PWR, '']")
    doc = HarnessDoc.load(harness)
    before = (doc.to_yaml(), doc.to_meta())
    with pytest.raises(DocError, match="pin 2 of J1 has 1 wire"):
        update_entry(doc, "J1", load_library(lib).find("D38"))
    assert (doc.to_yaml(), doc.to_meta()) == before


def test_update_of_a_connector_without_the_field_is_an_error(harness: Path, lib: Path) -> None:
    doc = HarnessDoc.load(harness)
    with pytest.raises(DocError, match="X1 names no library entry"):
        update_entry(doc, "X1", load_library(lib).find("D38"))


def test_the_command_updates_and_says_what_it_took(harness: Path, config: Path, lib: Path) -> None:
    code, out = run("library", "update", str(harness), "J1", "--config", str(config))
    assert code == 0 and out == "J1 matches the library entry D38; nothing to update\n"
    edit_entry(lib, "pn: P-123", "pn: P-124")
    code, out = run("library", "update", str(harness), "J1", "--dir", str(lib))
    assert code == 0
    lines = out.splitlines()
    assert lines[0] == "updated J1 from the library entry D38:"
    assert "  pn: P-123 in the harness, P-124 in the library (library changed)" in lines
    assert lines[-1] == f"wrote {harness}" or f"wrote {harness}" in lines
    assert drift(harness, config) == ([], [], "pass")
    assert ConnectorMeta.read("x", {"library": "D38"}).library == "D38"


# ---- which side changed: library_hash (roadmap R47, 5.3 REQ-LIB-07) ------------------------------
LIBRARY_SIDE = "the library entry changed since the add; the connector was not edited here"
HERE_SIDE = "the connector was changed in this harness; the library entry is as it was at the add"
BOTH_SIDES = (
    "the library entry changed since the add, and the connector was changed in this harness"
)


def test_the_hash_field_reads_writes_and_is_strict() -> None:
    m = Meta.from_dict(
        {"connectors": {"J1": {"library": "D38", "library_hash": "ABCDEF0123456789"}}}
    )
    assert m.connector("J1").library_hash == "abcdef0123456789"
    for bad in ("", "abc", "x" * 16, "a" * 64, 12, True):
        with pytest.raises(MetaError, match=r"connectors\.J1\.library_hash"):
            Meta.from_dict({"connectors": {"J1": {"library_hash": bad}}})
    props = meta_schema()["properties"]["connectors"]["additionalProperties"]["properties"]
    assert props["library_hash"]["anyOf"][0]["pattern"] == r"^\s*[0-9a-fA-F]{16}\s*$"


def test_an_add_records_the_hash_of_the_entry(harness: Path, lib: Path) -> None:
    recorded = load_meta(meta_path_for(harness)).connector("J1").library_hash
    assert recorded == entry_hash(load_library(lib).find("D38"))
    assert recorded is not None and len(recorded) == 16
    doc = HarnessDoc()
    add_device(doc, find_device(load_library(lib), "OBC"))
    for c in ("J101", "J102"):
        assert doc.meta.connector(f"OBC_{c}").library_hash == entry_hash(
            load_library(lib).find(f"OBC:{c}")
        )
    assert "library_hash" not in harness.read_text(encoding="utf-8")  # the .yml stays pure


def test_a_changed_library_is_named_and_the_update_takes_it_without_asking(
    harness: Path, config: Path, lib: Path
) -> None:
    edit_entry(lib, "pn: P-123", "pn: P-124")
    (found,), _, _ = drift(harness, config)
    assert found.startswith(f"J1 differs from its library entry D38 ({LIBRARY_SIDE}): pn:")
    doc = HarnessDoc.load(harness)
    assert update_entry(doc, "J1", load_library(lib).find("D38"))
    assert doc.meta.connector("J1").library_hash == entry_hash(load_library(lib).find("D38"))
    doc.save(harness)
    assert drift(harness, config) == ([], [], "pass")


def test_a_change_made_here_is_named_and_the_update_asks_first(
    harness: Path, config: Path, lib: Path
) -> None:
    """The human error of R47: `library update` on a connector whose pin fix was made in the
    harness on purpose. The update lists what it would overwrite and changes nothing."""
    doc = HarnessDoc.load(harness)
    doc.set_signal("J1", "2", "RTN_FIXED")  # a deliberate fix in the harness
    doc.save(harness)
    (found,), _, _ = drift(harness, config)
    assert found == (
        f"J1 differs from its library entry D38 ({HERE_SIDE}): pin label of pin 2: RTN_FIXED in "
        "the harness, RTN in the library (changed here)"
    )
    doc = HarnessDoc.load(harness)
    before = (doc.to_yaml(), doc.to_meta())
    with pytest.raises(ChangedHere) as caught:
        update_entry(doc, "J1", load_library(lib).find("D38"))
    assert caught.value.side == "here"
    assert caught.value.found == [
        "pin label of pin 2: RTN_FIXED in the harness, RTN in the library (changed here)"
    ]
    assert "--force" in str(caught.value)
    assert (doc.to_yaml(), doc.to_meta()) == before
    assert update_entry(doc, "J1", load_library(lib).find("D38"), force=True)
    assert doc.signals("J1")["2"] == "RTN"


def test_both_sides_changed_is_named(harness: Path, config: Path, lib: Path) -> None:
    doc = HarnessDoc.load(harness)
    doc.meta.connectors["J1"] = replace(doc.meta.connector("J1"), part_id="CONN-LOCAL")
    doc.save(harness)
    edit_entry(lib, "pn: P-123", "pn: P-124")
    (found,), _, _ = drift(harness, config)
    assert f"({BOTH_SIDES}):" in found
    assert "part_id: CONN-LOCAL in the harness, CONN-001 in the library" in found
    with pytest.raises(ChangedHere, match="part_id: CONN-LOCAL"):
        update_entry(HarnessDoc.load(harness), "J1", load_library(lib).find("D38"))


def test_a_sidecar_without_the_hash_works_as_before(harness: Path, config: Path, lib: Path) -> None:
    doc = HarnessDoc.load(harness)
    doc.meta.connectors["J1"] = replace(
        doc.meta.connector("J1"), library_hash=None, library_sections=()
    )
    doc.set_signal("J1", "2", "RTN_FIXED")
    doc.save(harness)
    (found,), _, _ = drift(harness, config)
    assert "the sidecar has no library_hash to tell which" in found
    assert found.endswith("RTN_FIXED in the harness, RTN in the library")  # no side per line
    doc = HarnessDoc.load(harness)
    assert update_entry(doc, "J1", load_library(lib).find("D38"))  # no question, as before
    assert doc.meta.connector("J1").library_hash == entry_hash(load_library(lib).find("D38"))


def test_the_command_needs_force_for_a_change_made_here(
    harness: Path, config: Path, lib: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    doc = HarnessDoc.load(harness)
    doc.set_signal("J1", "2", "RTN_FIXED")
    doc.save(harness)
    before = harness.read_text(encoding="utf-8"), meta_path_for(harness).read_text(encoding="utf-8")
    code, out = run("library", "update", str(harness), "J1", "--config", str(config))
    err = capsys.readouterr().err
    assert code == 1 and out == ""
    assert "pin label of pin 2: RTN_FIXED in the harness, RTN in the library" in err
    assert "--force" in err and "nothing was changed" in err
    after = harness.read_text(encoding="utf-8"), meta_path_for(harness).read_text(encoding="utf-8")
    assert after == before
    code, out = run("library", "update", str(harness), "J1", "--config", str(config), "--force")
    assert code == 0 and out.startswith("updated J1 from the library entry D38:")
    assert drift(harness, config) == ([], [], "pass")
